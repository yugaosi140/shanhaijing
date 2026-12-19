"""Tests for mobile external access (WS proxy, dynamic origin, gzip/ETag) and SHJPAK/SW cache."""

from __future__ import annotations

import gzip
import json
import os
import socket
import struct
import sys
import threading
import unittest
import urllib.error
import urllib.request

MOCK_DIR = os.path.dirname(os.path.abspath(__file__))
if MOCK_DIR not in sys.path:
    sys.path.insert(0, MOCK_DIR)

import mock_center
import mock_ws
import resource_cache


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _send_masked_ws_frame(sock: socket.socket, opcode: int, payload: bytes) -> None:
    mask = b"\x12\x34\x56\x78"
    n = len(payload)
    hdr = bytearray([0x80 | (opcode & 0x0F)])
    if n < 126:
        hdr.append(0x80 | n)
    elif n < 65536:
        hdr.append(0x80 | 126)
        hdr.extend(struct.pack(">H", n))
    else:
        hdr.append(0x80 | 127)
        hdr.extend(struct.pack(">Q", n))
    hdr.extend(mask)
    masked_payload = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
    sock.sendall(bytes(hdr) + masked_payload)


def _read_unmasked_ws_frame(sock: socket.socket) -> tuple[int, bytes]:
    def _recv_n(k: int) -> bytes:
        buf = bytearray()
        while len(buf) < k:
            chunk = sock.recv(k - len(buf))
            if not chunk:
                raise EOFError("WS EOF")
            buf.extend(chunk)
        return bytes(buf)

    b1, b2 = _recv_n(2)
    opcode = b1 & 0x0F
    ln = b2 & 0x7F
    if ln == 126:
        ln = struct.unpack(">H", _recv_n(2))[0]
    elif ln == 127:
        ln = struct.unpack(">Q", _recv_n(8))[0]
    data = _recv_n(ln)
    return opcode, data


class TestMobileAndResourceCache(unittest.TestCase):
    ws_srv: socket.socket | None = None
    http_srv: mock_center.S | None = None
    http_port: int = 0
    ws_port: int = 0
    _orig_vals: tuple[str, int, int, str] | None = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._orig_vals = (
            mock_center.HOST,
            mock_center.PORT,
            mock_center.WS_PORT,
            mock_center.WS_HOST,
        )
        cls.ws_srv = mock_ws.create_server_socket("127.0.0.1", 0)
        cls.ws_port = cls.ws_srv.getsockname()[1]

        def _ws_loop() -> None:
            assert cls.ws_srv is not None
            while True:
                try:
                    conn, addr = cls.ws_srv.accept()
                except OSError:
                    break
                threading.Thread(target=mock_ws.serve_conn, args=(conn, addr), daemon=True).start()

        threading.Thread(target=_ws_loop, daemon=True).start()

        mock_center.HOST = "127.0.0.1"
        mock_center.WS_HOST = "127.0.0.1"
        mock_center.WS_PORT = cls.ws_port
        cls.http_srv = mock_center.S(("127.0.0.1", 0), mock_center.H)
        cls.http_port = cls.http_srv.server_address[1]
        mock_center.PORT = cls.http_port
        threading.Thread(target=cls.http_srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.http_srv is not None:
            cls.http_srv.shutdown()
            cls.http_srv.server_close()
        if cls.ws_srv is not None:
            cls.ws_srv.close()
        if cls._orig_vals is not None:
            (
                mock_center.HOST,
                mock_center.PORT,
                mock_center.WS_PORT,
                mock_center.WS_HOST,
            ) = cls._orig_vals

    def _url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.http_port}{path}"

    def test_01_resource_cache_manifest_and_shjpak_roundtrip(self) -> None:
        mf = resource_cache.get_manifest()
        self.assertGreater(mf["total_files"], 4000)
        self.assertIn("core", mf["tiers"])
        self.assertIn("common", mf["tiers"])
        self.assertIn("full", mf["tiers"])
        self.assertGreater(mf["tiers"]["core"]["files"], 20)
        self.assertGreater(mf["tiers"]["common"]["files"], 100)
        self.assertGreater(mf["tiers"]["full"]["files"], 1000)

        # Verify excluded files are absent and chunk 0 round-trips byte-for-byte
        res = resource_cache.build_chunk_bytes("core", 0)
        self.assertIsNotNone(res)
        blob, compressible = res
        self.assertTrue(blob.startswith(b"SHJPAK01"))
        hdr_len = struct.unpack(">I", blob[8:12])[0]
        hdr = json.loads(blob[12 : 12 + hdr_len].decode("utf-8"))
        entries = hdr["entries"]
        self.assertGreater(len(entries), 0)
        off = 12 + hdr_len
        for ent in entries:
            p = ent["p"]
            self.assertFalse(p.startswith("/h5/client_config/config/unzip/"))
            self.assertNotIn(p, ("/index_nav.html", "/battle/fight.json"))
            disk_fp = os.path.join(mock_center.ROOT, p.lstrip("/").replace("/", os.sep))
            if not os.path.isfile(disk_fp):
                disk_fp = os.path.join(mock_center.CACHE_DIR, p.lstrip("/").replace("/", os.sep))
            with open(disk_fp, "rb") as f:
                expected = f.read()
            actual = blob[off : off + ent["s"]]
            self.assertEqual(actual, expected, f"Mismatch for {p}")
            off += ent["s"]
        self.assertEqual(off, len(blob))

        prep = resource_cache.prepare_download_stream("core")
        self.assertIsNotNone(prep)
        total_len, hdr_bytes, items = prep
        self.assertEqual(total_len, len(hdr_bytes) + sum(it["s"] for it in items))

    def test_02_root_redirect_and_dynamic_origin_https_rewriting(self) -> None:
        opener = urllib.request.build_opener(_NoRedirectHandler())
        try:
            opener.open(self._url("/"))
            self.fail("Expected 302 redirect from /")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 302)
            self.assertIn("/index_nav.html?", e.headers.get("Location", ""))

        req_idx = urllib.request.Request(
            self._url("/index_nav.html"),
            headers={"Host": "demo.trycloudflare.com", "X-Forwarded-Proto": "https"},
        )
        with urllib.request.urlopen(req_idx, timeout=5) as resp:
            html = resp.read().decode("utf-8")
        self.assertIn("/pwa.webmanifest", html)
        self.assertIn("/shj-cache-ui.js", html)
        self.assertIn("NetControl.prototype.initSocket", html)
        self.assertIn("__WS_TARGET", html)

        req_sdk = urllib.request.Request(
            self._url("/sdk/yueyuSDK_nav.js"),
            headers={"Host": "demo.trycloudflare.com", "X-Forwarded-Proto": "https"},
        )
        with urllib.request.urlopen(req_sdk, timeout=5) as resp:
            sdk_js = resp.read().decode("utf-8")
        self.assertIn("https://demo.trycloudflare.com/", sdk_js)
        self.assertIn("https://demo.trycloudflare.com/dot/", sdk_js)
        self.assertIn("https://demo.trycloudflare.com/h5/httpres_shj/", sdk_js)
        self.assertNotIn("127.0.0.1", sdk_js)
        self.assertNotIn("https://apishj.shxyou.com", sdk_js)
        self.assertNotIn("https://shjht01.shxyou.com", sdk_js)

        req_ip = urllib.request.Request(
            self._url("/api/Plat/getIpPort"),
            headers={"Host": "demo.trycloudflare.com", "X-Forwarded-Proto": "https"},
        )
        with urllib.request.urlopen(req_ip, timeout=5) as resp:
            ip_json = json.loads(resp.read().decode("utf-8"))
        self.assertEqual(ip_json["ip"], "demo.trycloudflare.com")
        self.assertEqual(ip_json["port"], "443/ws")
        self.assertEqual(ip_json["data"]["ip"], "demo.trycloudflare.com")
        self.assertEqual(ip_json["data"]["port"], "443/ws")

        with urllib.request.urlopen(self._url("/api/Plat/getPlatStatus/platform_identify/junhai/server_index/1"), timeout=5) as resp:
            ps_json = json.loads(resp.read().decode("utf-8"))
        self.assertEqual(ps_json["data"]["plat_status"], "2")

    def test_03_gzip_etag_304_and_pwa_cache_endpoints(self) -> None:
        req = urllib.request.Request(
            self._url("/js/main.min_35a9ab42.js"),
            headers={"Accept-Encoding": "gzip"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get("Content-Encoding"), "gzip")
            etag = resp.headers.get("ETag")
            self.assertTrue(etag)
            self.assertIn("max-age=31536000", resp.headers.get("Cache-Control", ""))
            gz_body = resp.read()
        self.assertLess(len(gz_body), 3_500_000)
        raw_body = gzip.decompress(gz_body)
        self.assertGreater(len(raw_body), 10_000_000)

        req_304 = urllib.request.Request(
            self._url("/js/main.min_35a9ab42.js"),
            headers={"If-None-Match": etag},
        )
        try:
            urllib.request.urlopen(req_304, timeout=5)
            self.fail("Expected 304 Not Modified")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 304)

        with urllib.request.urlopen(self._url("/sw.js"), timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get("Service-Worker-Allowed"), "/")
            sw_js = resp.read().decode("utf-8")
            self.assertIn("shj-assets-v6", sw_js)
            self.assertNotIn("cache.put(", sw_js)

        with urllib.request.urlopen(self._url("/pwa.webmanifest"), timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            pwa = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(pwa["display"], "standalone")

        with urllib.request.urlopen(self._url("/shj-cache-ui.js"), timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            ui_js = resp.read().decode("utf-8")
            self.assertIn("SHJPAK01", ui_js)
            self.assertIn("手动缓存模式", ui_js)
            self.assertIn("localStorage.removeItem('shj_auto_bg_cache_v1')", ui_js)
            self.assertNotIn("LS_AUTO_BG_KEY", ui_js)
            self.assertNotIn("isAutoBgEnabled", ui_js)
            self.assertNotIn("scheduleAutoBackgroundCache", ui_js)
            self.assertNotIn("后台边玩边下", ui_js)

        with urllib.request.urlopen(self._url("/api/cache/manifest.json"), timeout=5) as resp:
            mf = json.loads(resp.read().decode("utf-8"))
            self.assertGreater(mf["total_files"], 4000)

        req_pack = urllib.request.Request(
            self._url("/api/cache/pack/core/0.shjpak"),
            headers={"Accept-Encoding": "gzip"},
        )
        with urllib.request.urlopen(req_pack, timeout=10) as resp:
            data = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                data = gzip.decompress(data)
            self.assertTrue(data.startswith(b"SHJPAK01"))

        with urllib.request.urlopen(self._url("/api/cache/download/core.shjpak"), timeout=20) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("shj-core.shjpak", resp.headers.get("Content-Disposition", ""))
            clen = int(resp.headers.get("Content-Length", "0"))
            dl_bytes = resp.read()
            self.assertEqual(len(dl_bytes), clen)
            self.assertTrue(dl_bytes.startswith(b"SHJPAK01"))

    def test_04_ws_reverse_proxy_handshake_and_game_packet(self) -> None:
        sock = socket.create_connection(("127.0.0.1", self.http_port), timeout=5)
        try:
            upgrade_req = (
                "GET /ws HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{self.http_port}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            ).encode("ascii")
            sock.sendall(upgrade_req)

            buf = bytearray()
            while b"\r\n\r\n" not in buf:
                chunk = sock.recv(4096)
                self.assertTrue(chunk)
                buf.extend(chunk)
            hdr_text = buf.split(b"\r\n\r\n", 1)[0].decode("latin-1")
            self.assertIn("101 Switching Protocols", hdr_text)

            # 1) Ping/Pong through /ws proxy
            _send_masked_ws_frame(sock, 0x9, b"hi-shj")
            op, payload = _read_unmasked_ws_frame(sock)
            self.assertEqual(op, 0xA)
            self.assertEqual(payload, b"hi-shj")

            # 2) Heartbeat msgId=10004 through /ws proxy -> expects 30004 packet
            _send_masked_ws_frame(sock, 0x2, struct.pack("<H", 10004))
            op2, payload2 = _read_unmasked_ws_frame(sock)
            self.assertEqual(op2, 0x2)
            self.assertGreaterEqual(len(payload2), 6)
            pkt_len, msg_id = struct.unpack("<IH", payload2[:6])
            self.assertEqual(msg_id, 30004)
            self.assertEqual(pkt_len, len(payload2) - 2)
        finally:
            sock.close()

    def test_05_login_pushes_activities_and_limited_events(self) -> None:
        import player_state
        import proto_schema

        uid = "unit_test_act_login_tmp"
        sp = player_state._save_path(uid)
        if os.path.exists(sp):
            os.remove(sp)
        try:
            sess = mock_ws.ClientSession.__new__(mock_ws.ClientSession)
            sess.uid = uid
            sess._synced_partners = None
            sess._synced_bag = None
            pkts = mock_ws.HANDLERS[10001](sess, proto_schema.encode_by_id(10001, {"username": uid}))
            act_pkts = [body for _, mid, body in pkts if mid == 31101]
            self.assertEqual(len(act_pkts), 1, "10001 login must push 31101 Res_OpenMainActList")
            dec = proto_schema.decode_by_id(31101, act_pkts[0])
            open_map = {int(entry["key"]): entry["value"] for entry in (dec.get("open_list") or [])}
            for main_id in (990000, 3000000, 900000, 9000600, 9910001, 9920001):
                self.assertIn(main_id, open_map)
                self.assertGreater(len(open_map[main_id]), 0)
                for sub in open_map[main_id]:
                    self.assertGreaterEqual(int(sub["value"]), 86400)
            single_keys = {str(sub["key"]) for sub in open_map[900000]}
            for sid in ("9000301", "9000401", "9000501"):
                self.assertIn(sid, single_keys)

            for aid in (
                3000101, 3000301, 3000601,
                9000005, 9000006, 9000007, 9000008,
                9000201, 9000401, 9000501,
                9010101, 9010301, 9011001,
            ):
                res_pkts = mock_ws.HANDLERS[11102](sess, proto_schema.encode_by_id(11102, {"id": aid, "params": "1"}))
                body_31102 = next((b for _, m, b in res_pkts if m == 31102), None)
                self.assertIsNotNone(body_31102, f"Missing 31102 for act_id={aid}")
                d_act = proto_schema.decode_by_id(31102, body_31102)
                self.assertGreater(len(d_act.get("infos") or []), 0, f"Empty infos for act_id={aid}")

            # 9000005 task 1 requires mainline stage >= 70; fresh account is blocked first
            blk_pkts = mock_ws.HANDLERS[11103](sess, proto_schema.encode_by_id(11103, {"id": 9000005, "infos": [{"key": "get", "value": "1"}]}))
            blk_31103 = next((b for _, m, b in blk_pkts if m == 31103), None)
            self.assertIsNotNone(blk_31103)
            self.assertEqual(proto_schema.decode_by_id(31103, blk_31103)["success"], 0)

            # Advance test account mainline pass to 70, then claim upgrade gift tier 1, superman item 1, and theme free pull
            st_9005 = player_state.load_player(uid)
            st_9005.setdefault("tasks", {}).setdefault("daily_progress", {})["fb_pass"] = 70
            player_state.save_player(uid, st_9005)
            for aid, kv in ((3000101, {"key": "get", "value": "1"}), (9000005, {"key": "get", "value": "1"}), (9010101, {"key": "recruit", "value": "1"})):
                c_pkts = mock_ws.HANDLERS[11103](sess, proto_schema.encode_by_id(11103, {"id": aid, "infos": [kv]}))
                b_31103 = next((b for _, m, b in c_pkts if m == 31103), None)
                self.assertIsNotNone(b_31103)
                self.assertEqual(proto_schema.decode_by_id(31103, b_31103)["success"], 1)

            # Theme recruit 10-pull (9010101): valid partnerConfig CIDs + 50002/50004 state sync
            import config_loader
            partner_cfg = config_loader.get_table("partnerConfig")
            st_before = player_state.load_player(uid)
            diamond_before = int(st_before["currencies"].get("200000003", 0))
            partners_before = len(st_before["partners"])
            ten_pkts = mock_ws.HANDLERS[11103](
                sess,
                proto_schema.encode_by_id(11103, {"id": 9010101, "infos": [{"key": "recruit", "value": "10"}], "main_id": 9910001}),
            )
            ten_mids = [m for _, m, _ in ten_pkts]
            self.assertIn(31103, ten_mids)
            self.assertIn(50002, ten_mids)
            self.assertIn(50004, ten_mids)
            d_ten = proto_schema.decode_by_id(31103, next(b for _, m, b in ten_pkts if m == 31103))
            self.assertEqual(d_ten["success"], 1)
            res_map = {it["key"]: it["value"] for it in (d_ten.get("infos") or [])}
            self.assertIn("result", res_map)
            drawn_cids = [x for x in res_map["result"].split("#") if x]
            self.assertEqual(len(drawn_cids), 10)
            for cid in drawn_cids:
                self.assertIn(cid, partner_cfg)
            st_after = player_state.load_player(uid)
            self.assertEqual(int(st_after["currencies"].get("200000003", 0)), diamond_before - 2000)
            self.assertEqual(len(st_after["partners"]), partners_before + 10)
        finally:
            if os.path.exists(sp):
                os.remove(sp)


if __name__ == "__main__":
    unittest.main()
