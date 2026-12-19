"""Wave 23 official-2026 proxy coverage, dirty-guard, zero-write & Node protobuf roundtrip suite."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

MOCK_DIR = Path(__file__).resolve().parent
if str(MOCK_DIR) not in sys.path:
    sys.path.insert(0, str(MOCK_DIR))

import handlers
import mock_ws
import player_state
import proto_schema

PROTOBUF_JS_PATH = r"E:\com\山海经\client\js\protobuf.min_395f6631.js"
PROTO_FILE_PATH = r"E:\com\山海经\client\resource\proto\proto_7e2aef26.proto"


class _DummySession:
    def __init__(self, uid: str) -> None:
        self.uid = uid


class Wave23SecondarySystemsTests(unittest.TestCase):
    """Verify Wave 23 handlers (108xx/193xx/192xx/216xx/218xx + all 16 Proxy roundtrips) inside isolated tempdir."""

    def setUp(self) -> None:
        self._real_save_path = MOCK_DIR / "save_shjtest.json"
        self._real_stat = self._real_save_path.stat() if self._real_save_path.exists() else None
        self._tmpdir = tempfile.TemporaryDirectory(prefix="shj_wave23_")
        self._tmp_root = Path(self._tmpdir.name)
        self._save_patch = mock.patch.object(
            player_state,
            "_save_path",
            side_effect=lambda uid: str(self._tmp_root / f"save_{player_state._safe_uid(uid)}.json"),
        )
        self._save_patch.start()
        self.h: dict[int, Any] = dict(mock_ws.HANDLERS)
        handlers.register_all(self.h)

    def tearDown(self) -> None:
        self._save_patch.stop()
        self._tmpdir.cleanup()
        if self._real_stat is not None and self._real_save_path.exists():
            cur = self._real_save_path.stat()
            self.assertEqual(cur.st_size, self._real_stat.st_size, "save_shjtest.json size changed!")
            self.assertEqual(cur.st_mtime_ns, self._real_stat.st_mtime_ns, "save_shjtest.json mtime changed!")

    def _call(
        self,
        sess: _DummySession,
        req_id: int,
        payload: dict[str, Any] | None = None,
    ) -> list[tuple[str, int, dict[str, Any]]]:
        raw = proto_schema.encode_by_id(req_id, payload or {}) if payload is not None else b""
        return [
            (kind, mid, proto_schema.decode_by_id(mid, body) if body else {})
            for kind, mid, body in self.h[req_id](sess, raw)
        ]

    def test_01_welfare_wave23_cold_dirty_and_zero_write_guards(self) -> None:
        """10801..10807 / 19301..19305 / 19201..19207 / 21601..21602 / 21801..21805 cold, dirty & zero-write guards."""
        uid_dirty = "__wave23_dirty__"
        st = player_state._build_initial_state(uid_dirty)
        st["mails"] = "not_a_list"
        st["welfare"] = "not_a_dict"
        st["treasure_ext"] = "not_a_dict"
        st["natal"] = "not_a_dict"
        st["gubao"] = "not_a_dict"
        st["fashions"] = "not_a_dict"
        player_state.save_player(uid_dirty, st)
        sess = _DummySession(uid_dirty)

        # Read paths survive dirty containers
        self.assertEqual(self._call(sess, 10801, {})[0][2]["success"], 1)
        self.assertEqual(len(self._call(sess, 19303, {})[0][2]["news"]), 1)
        self.assertGreaterEqual(self._call(sess, 19304, {})[0][2]["lv"], 1)
        self.assertGreaterEqual(len(self._call(sess, 19205, {"uid": "p_1001"})[0][2]["infos"]), 1)
        self.assertEqual(self._call(sess, 19203, {"uid": "p_1001"})[0][2]["skins"], "0")
        self.assertGreaterEqual(len(self._call(sess, 19207, {"msg": 1})[0][2]["infos"]), 1)

        # Reset mails/treasure_ext/gubao/fashions cleanly to dicts/lists and verify rejected writes perform 0 disk I/O
        def _prep_ro(s: dict[str, Any]) -> None:
            s["mails"] = [{"uid": "m_r1", "type": 1, "read": 1, "got": 1, "awards": [], "title": "t", "content": "c", "ts": 1}]
            s["welfare"] = {}
            s["treasure_ext"] = {"lv": 1, "items": [], "news": [], "claimed": [], "point": 0, "times": 0, "broken": {}}
            s["natal"] = {}
            s["gubao"] = {}
            s["fashions"] = {}

        player_state.mutate_player(uid_dirty, _prep_ro)

        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("Rejected Wave23 op wrote disk!")):
            self.assertEqual(self._call(sess, 10806, {"uid": "m_r1"})[0][2]["uid"], "m_r1")
            self.assertEqual(self._call(sess, 10807, {"type": 1, "msg": "   ", "is_init": 0})[0][2]["cool"], 0)
            self.assertEqual(self._call(sess, 10807, {"type": 1, "msg": "hi", "is_init": 1})[0][2]["cool"], 0)
            self.assertEqual(self._call(sess, 19305, {"code_list": []})[0][2]["success"], 0)
            self.assertEqual(self._call(sess, 19305, {"code_list": ["not_owned_999"]})[0][2]["success"], 0)
            self.assertEqual(self._call(sess, 19204, {"uid": "missing", "hx_id": 1})[0][2]["success"], 0)
            self.assertEqual(self._call(sess, 19206, {"uid": "missing", "fetter": 1, "key": "1"})[0][2]["info"]["value"], "0#0")
            self.assertEqual(self._call(sess, 21601, {"code": 999999, "hole": 1})[0][2].get("gb_list", []), [])
            self.assertEqual(self._call(sess, 21602, {"code": 999999, "hole": 1})[0][2].get("gb_list", []), [])
            for mid_f, pl_f in (
                (21801, {"same_id": 0}),
                (21802, {"code": 0, "uid": "p_1001"}),
                (21803, {"code": 999999}),
                (21804, {"code": 0}),
                (21805, {"code": 0, "is_open": 1}),
            ):
                pkts_f = self._call(sess, mid_f, pl_f)
                m50022 = next(d for _, m, d in pkts_f if m == 50022)
                self.assertEqual(m50022["success"], 0, f"{mid_f} should fail without disk write")

    def test_02_welfare_wave23_functional_roundtrips(self) -> None:
        """Verify 108xx mail, 193xx treasure split, 192xx natal, 216xx gubao, 218xx fashion functional flows."""
        uid = "__wave23_func__"
        st = player_state._build_initial_state(uid)
        st["currencies"]["200000002"] = 500000
        player_state.add_item(st, 201000002, count=50)
        st["mails"] = [
            {"id": "m_gift_1", "uid": "m_gift_1", "type": 1, "read": 0, "got": 0, "awards": [{"cid": 200000003, "count": 50}], "title": "奖", "content": "c", "time": 100}
        ]
        player_state.save_player(uid, st)
        sess = _DummySession(uid)

        # Mail claim + read + delete
        self._call(sess, 10804, {"uid": "m_gift_1"})
        self.assertEqual(int(player_state.load_player(uid)["currencies"]["200000003"]), int(st["currencies"]["200000003"]) + 50)
        self.assertEqual(self._call(sess, 10805, {"uid": "m_gift_1"})[0][2]["uid"], "m_gift_1")

        # Treasure up -> split -> rewards
        r_up = self._call(sess, 19301, {"id": "1010101", "type": 1, "up_num": 1})
        self.assertTrue(any(m == 39301 and len(d["data"]) >= 1 for _, m, d in r_up))
        r_sp = self._call(sess, 19305, {"code_list": ["1010101"]})
        self.assertEqual(next(d for _, m, d in r_sp if m == 39305)["success"], 1)

        # Natal link -> jiban unlock -> unlink refund
        r_nl = self._call(sess, 19201, {"natal_id": "p_1001", "partner_uid": "p_1002", "position": "1", "uid": "p_1001"})
        self.assertEqual(next(d for _, m, d in r_nl if m == 39201)["success"], 1)
        r_jb = self._call(sess, 19206, {"uid": "p_1001", "fetter": 1, "key": "1"})
        self.assertEqual(next(d for _, m, d in r_jb if m == 39206)["info"]["value"], "1#1")
        r_ul = self._call(sess, 19202, {"type": 2, "uid": "p_1001"})
        self.assertTrue(any(m == 50006 for _, m, _ in r_ul))

        # Gubao dress -> vail
        gb_d = self._call(sess, 21601, {"code": 1, "hole": 2})[0][2]["gb_list"]
        self.assertEqual(next(x["hole"] for x in gb_d if x["code"] == 1), 2)
        gb_v = self._call(sess, 21602, {"code": 1})[0][2]["gb_list"]
        self.assertEqual(next(x["hole"] for x in gb_v if x["code"] == 1), 0)

        # Fashion lock -> upstar
        pkts_fs = self._call(sess, 21801, {"same_id": 1800101})
        self.assertEqual(next(d for _, m, d in pkts_fs if m == 50022)["success"], 1)
        self.assertEqual(next(d for _, m, d in self._call(sess, 21804, {"code": 1800101}) if m == 50022)["success"], 1)

    def test_03_wave23_16_proxies_bidirectional_node_protobuf_roundtrip(self) -> None:
        """All 16 Wave 23 Proxy groups pass Node protobufjs <-> Python bidirectional encode/decode."""
        if not (os.path.isfile(PROTOBUF_JS_PATH) and os.path.isfile(PROTO_FILE_PATH)):
            self.skipTest("Client protobuf assets missing")

        uid = "__wave23_proto__"
        st = player_state._build_initial_state(uid)
        st["currencies"]["200000002"] = 500000
        st["currencies"]["200000003"] = 50000
        player_state.save_player(uid, st)
        sess = _DummySession(uid)

        c2s_probes: list[tuple[int, dict[str, Any]]] = [
            # 154xx FishProxy
            (15401, {"playerid": "100001", "type": 1}),
            (15402, {"msg": 1}),
            (15403, {"cid": 1}),
            # 171xx XianLvProxy
            (17102, {"type": 1, "uid_list": []}),
            (17118, {"skin_id": 1, "sm_type": "1", "type": 1}),
            # 193xx TreasuresProxy
            (19301, {"id": "0", "type": 0, "up_num": 0}),
            (19303, {"type": 1}),
            (19304, {"type": 1}),
            # 144xx JiDaoProxy & 150xx WenDingProxy
            (14401, {"type": 1}),
            (15000, {"msg": 1}),
            (15001, {"msg": 1}),
            # 129xx CampStoryProxy
            (12901, {"msg": 1}),
            (12902, {"msg": [1]}),
            # 182xx BaHuang, 191xx TianDao, 192xx Natal, 195xx WeiMian, 214xx ShenBing
            (18201, {"msg": 1}),
            (19101, {"type": 1}),
            (19203, {"uid": "p_1001"}),
            (19205, {"uid": "p_1001"}),
            (19207, {"msg": 1}),
            (19501, {"msg": 1}),
            (21411, {"type": 0, "cid": 100001}),
            # 108xx Mail, 216xx Gubao, 218xx Fashion, 153xx Stele, 162xx Bible, 167xx Three, 145xx Homeland, 152xx XLianCam
            (10801, {"msg": 1}),
            (21601, {"code": 1, "hole": 1}),
            (21602, {"code": 1, "hole": 1}),
            (21801, {"same_id": 1800101}),
            (15301, {"type": 1}),
            (16201, {"cid": 1, "action": 1}),
            (16701, {"cid": 1}),
            (14504, {"msg": 1}),
            (15201, {"msg": 1}),
        ]

        # Node encodes C2S requests -> Python handler executes -> Node decodes every S2C packet
        req_items = []
        for req_id, payload in c2s_probes:
            req_name = proto_schema.get_msg_name(req_id)
            self.assertIsNotNone(req_name, f"Missing C2S schema for {req_id}")
            req_items.append({"reqId": req_id, "name": req_name, "payload": payload})

        encode_js = """
const fs = require('fs');
const data = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(data.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(data.protoPath, 'utf8')).build();
const out = {};
for (const item of data.reqs) {
    const Cls = Root[item.name];
    if (!Cls) throw new Error('Missing C2S class: ' + item.name);
    const msg = new Cls(item.payload || {});
    out[String(item.reqId)] = Buffer.from(msg.toArrayBuffer()).toString('base64');
}
process.stdout.write(JSON.stringify(out));
"""
        proc_enc = subprocess.run(
            ["node", "-e", encode_js],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "reqs": req_items}),
            text=True,
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(proc_enc.returncode, 0, f"Node encode failed: {proc_enc.stderr}")
        c2s_b64_map = json.loads(proc_enc.stdout)

        s2c_items: list[dict[str, Any]] = []
        for req_id, _ in c2s_probes:
            self.assertIn(req_id, self.h, f"Missing handler {req_id}")
            raw_c2s = base64.b64decode(c2s_b64_map[str(req_id)])
            pkts = self.h[req_id](sess, raw_c2s)
            self.assertGreaterEqual(len(pkts), 1, f"{req_id} returned empty packets")
            for _kind, rsp_id, rsp_body in pkts:
                rsp_name = proto_schema.get_msg_name(rsp_id)
                self.assertIsNotNone(rsp_name, f"Missing S2C schema for {rsp_id}")
                s2c_items.append(
                    {
                        "reqId": req_id,
                        "rspId": rsp_id,
                        "name": rsp_name,
                        "b64": base64.b64encode(rsp_body).decode("ascii"),
                    }
                )

        decode_js = """
const fs = require('fs');
const data = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(data.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(data.protoPath, 'utf8')).build();
let ok = 0;
for (const item of data.items) {
    const Cls = Root[item.name];
    if (!Cls) throw new Error('Missing S2C class: ' + item.name);
    const decoded = Cls.decode(Buffer.from(item.b64, 'base64'));
    if (!decoded || typeof decoded !== 'object') throw new Error('Bad decode for ' + item.name);
    ok++;
}
process.stdout.write(String(ok));
"""
        proc_dec = subprocess.run(
            ["node", "-e", decode_js],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "items": s2c_items}),
            text=True,
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(proc_dec.returncode, 0, f"Node decode failed: {proc_dec.stderr}")
        self.assertEqual(int(proc_dec.stdout.strip()), len(s2c_items))


if __name__ == "__main__":
    unittest.main()
