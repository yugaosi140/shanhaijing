"""山海夜行 · 本地 mock WebSocket（完整业务版）
零外部依赖，仅使用 Python 标准库及 mockserver 本地模块：
  config_loader / player_state / battle_engine / proto_codec / proto_schema / handlers

帧格式：
  收: [u16 LE msgId][protobuf body]
  发: [u32 LE len(body)+4][u16 LE msgId][protobuf body]
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import socket
import struct
import sys
import threading
import time
from typing import Any, Callable

MOCK_DIR = os.path.dirname(os.path.abspath(__file__))
if MOCK_DIR not in sys.path:
    sys.path.insert(0, MOCK_DIR)

import battle_engine
import handlers
import player_state
import proto_codec
import proto_schema

HOST = "127.0.0.1"
PORT = 8811
DEFAULT_UID = "shjtest"
LOG_PATH = r"E:\com\山海经\mockserver\ws.log"
PROTO_JSON_PATH = r"E:\com\山海经\client\resource\proto\proto_86e0e50b.json"

_LOG_LOCK = threading.Lock()


def load_msg_names(path: str = PROTO_JSON_PATH) -> dict[int, str]:
    """Load msgId -> message name mapping from proto_86e0e50b.json."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return {int(k): str(v) for k, v in raw.items() if str(k).isdigit()}
    except Exception as exc:
        print(f"[WARN] Failed to load proto names from {path}: {exc}", flush=True)
        return {}


MSG_NAMES: dict[int, str] = load_msg_names()


def msg_name(msg_id: int) -> str:
    """Return human-readable protocol name for msg_id."""
    return proto_schema.get_msg_name(msg_id) or MSG_NAMES.get(msg_id, f"UNKNOWN_{msg_id}")


def log(msg: str) -> None:
    """Thread-safe logging to stdout and ws.log."""
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    with _LOG_LOCK:
        print(line, flush=True)
        try:
            os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
            with open(LOG_PATH, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError as exc:
            print(f"LOG ERR: {exc}", file=sys.stderr)


# ---------- WebSocket & framing primitives ----------

def recv_exact(sock: socket.socket, n: int) -> bytes | None:
    """Read exactly n bytes from socket; return None if EOF reached early."""
    if n <= 0:
        return b""
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf.extend(chunk)
    return bytes(buf)


def read_http_handshake(sock: socket.socket, max_bytes: int = 65536) -> bytes | None:
    """Read HTTP upgrade request up to \\r\\n\\r\\n without over-reading WS bytes."""
    buf = bytearray()
    while len(buf) < max_bytes:
        try:
            peek = sock.recv(4096, socket.MSG_PEEK)
        except OSError:
            peek = b""
        if peek:
            idx = peek.find(b"\r\n\r\n")
            if idx != -1:
                take = recv_exact(sock, idx + 4)
                if take is None:
                    return None
                buf.extend(take)
                return bytes(buf)
            combined = bytes(buf[-3:]) + peek
            cidx = combined.find(b"\r\n\r\n")
            if cidx != -1:
                need = (cidx + 4) - len(buf[-3:])
                take = recv_exact(sock, max(0, need))
                if take is None:
                    return None
                buf.extend(take)
                return bytes(buf)
            take = recv_exact(sock, len(peek))
            if take is None:
                return None
            buf.extend(take)
            continue

        ch = sock.recv(1)
        if not ch:
            return None
        buf.extend(ch)
        if buf.endswith(b"\r\n\r\n"):
            return bytes(buf)
    return None


def read_frame(sock: socket.socket) -> tuple[bool, int, bytes] | None:
    """Read one WebSocket frame; returns (fin, opcode, payload) or None on EOF."""
    hdr = recv_exact(sock, 2)
    if hdr is None:
        return None
    b1, b2 = hdr[0], hdr[1]
    fin = (b1 & 0x80) != 0
    opcode = b1 & 0x0F
    masked = (b2 & 0x80) != 0
    ln = b2 & 0x7F
    if ln == 126:
        ext = recv_exact(sock, 2)
        if ext is None:
            return None
        ln = struct.unpack(">H", ext)[0]
    elif ln == 127:
        ext = recv_exact(sock, 8)
        if ext is None:
            return None
        ln = struct.unpack(">Q", ext)[0]
    mask = recv_exact(sock, 4) if masked else None
    if masked and mask is None:
        return None
    data = recv_exact(sock, ln)
    if data is None:
        return None
    if masked and mask and ln > 0:
        data = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
    return fin, opcode, data


def send_ws_frame(sock: socket.socket, payload: bytes, opcode: int = 0x2) -> None:
    """Send a single unmasked server WebSocket frame."""
    n = len(payload)
    hdr = bytearray([0x80 | (opcode & 0x0F)])
    if n < 126:
        hdr.append(n)
    elif n < 65536:
        hdr.append(126)
        hdr.extend(struct.pack(">H", n))
    else:
        hdr.append(127)
        hdr.extend(struct.pack(">Q", n))
    sock.sendall(bytes(hdr) + payload)


def build_packet(msg_id: int, body: bytes) -> bytes:
    """Build outbound game frame: [u32 LE len(body)+4][u16 LE msgId][protobuf]."""
    return struct.pack("<IH", len(body) + 4, msg_id) + body


def handshake(conn: socket.socket, req_text: str) -> bool:
    """Complete RFC 6455 WebSocket upgrade handshake."""
    key = ""
    for line in req_text.split("\r\n"):
        if line.lower().startswith("sec-websocket-key:"):
            key = line.split(":", 1)[1].strip()
            break
    if not key:
        conn.sendall(b"HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n")
        return False
    accept = base64.b64encode(
        hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
    ).decode("ascii")
    conn.sendall(
        (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
        ).encode("ascii")
    )
    return True


# ---------- Session & protocol business handlers ----------

_NON_EMPTY_WIRE_PAD = proto_codec.f_int(999, 0)


def _ensure_non_empty_body(msg_id: int, body: bytes) -> bytes:
    """Pad 0-byte outbound protobuf payloads with field 999 varint 0 so client NetSocket.decode never returns undefined."""
    if body:
        return body
    log(f"WIRE_PAD msgId={msg_id} ({msg_name(msg_id)}) 0B -> {len(_NON_EMPTY_WIRE_PAD)}B")
    return _NON_EMPTY_WIRE_PAD


def _item_sync_key(item: dict[str, Any]) -> str:
    """Return stable client cache key matching BagCache.doToItem / doToEquip / doToCar."""
    itype = int(item.get("type", 1) or 1)
    if itype in (1, 4, 11):
        return f"item:{itype}:{int(item.get('cid', 0) or 0)}"
    uid = str(item.get("uid", "") or "")
    if uid:
        return f"uid:{uid}"
    return f"item:{itype}:{int(item.get('cid', 0) or 0)}"


class ClientSession:
    """Per-connection state and synchronized packet sender."""

    def __init__(self, conn: socket.socket, addr: Any) -> None:
        self.conn = conn
        self.addr = addr
        self.uid = DEFAULT_UID
        self._send_lock = threading.Lock()
        self._synced_partners: dict[str, dict[str, Any]] | None = None
        self._synced_bag: dict[str, dict[str, Any]] | None = None

    def _transform_outbound(self, kind: str, msg_id: int, body: bytes) -> bytes | None:
        """Convert repeated full-sync 50004/50003 snapshots into client incremental action=1/2/3 deltas.

        Returns ``None`` when there are zero changes to emit.
        """
        if msg_id == 50004:
            decoded = proto_schema.decode_by_id(50004, body)
            plist = decoded.get("partner_list") or []
            if any(int(p.get("action", 0) or 0) != 0 for p in plist):
                # Explicit delta emitted by a caller; keep synced snapshot up to date.
                if self._synced_partners is None:
                    self._synced_partners = {}
                for p in plist:
                    uid = str(p.get("uid", ""))
                    act = int(p.get("action", 0) or 0)
                    if act == 2:
                        self._synced_partners.pop(uid, None)
                    else:
                        self._synced_partners[uid] = dict(p, action=0)
                return body

            cur_map = {str(p.get("uid", "")): dict(p, action=0) for p in plist}
            prev_map = self._synced_partners
            self._synced_partners = cur_map
            if prev_map is None:
                return body

            deltas: list[dict[str, Any]] = []
            for uid, prev in prev_map.items():
                if uid not in cur_map:
                    deleted = dict(prev)
                    deleted["action"] = 2
                    deltas.append(deleted)
            for uid, cur in cur_map.items():
                prev = prev_map.get(uid)
                if prev is None:
                    added = dict(cur)
                    added["action"] = 1
                    deltas.append(added)
                elif cur != prev:
                    updated = dict(cur)
                    updated["action"] = 3
                    deltas.append(updated)
            if not deltas:
                return None
            return proto_schema.encode_by_id(50004, {"partner_list": deltas})

        if msg_id == 50003:
            decoded = proto_schema.decode_by_id(50003, body)
            items = decoded.get("items") or []
            if any(int(it.get("action", 0) or 0) != 0 for it in items):
                if self._synced_bag is None:
                    self._synced_bag = {}
                for it in items:
                    k = _item_sync_key(it)
                    act = int(it.get("action", 0) or 0)
                    if act == 2:
                        self._synced_bag.pop(k, None)
                    else:
                        self._synced_bag[k] = dict(it, action=0)
                return body

            cur_map: dict[str, dict[str, Any]] = {}
            for it in items:
                k = _item_sync_key(it)
                norm = dict(it, action=0)
                if k in cur_map and int(it.get("type", 1) or 1) in (1, 4, 11):
                    cur_map[k]["count"] = int(cur_map[k].get("count", 0)) + int(norm.get("count", 0))
                else:
                    cur_map[k] = norm

            prev_map = self._synced_bag
            if kind == "SEND":
                if prev_map is None:
                    return body
                out_items: list[dict[str, Any]] = []
                for k, cur in cur_map.items():
                    self._synced_bag[k] = dict(cur)
                    itype = int(cur.get("type", 1) or 1)
                    entry = dict(cur)
                    entry["action"] = 3 if (k in prev_map or itype in (1, 4, 11)) else 1
                    out_items.append(entry)
                return proto_schema.encode_by_id(
                    50003,
                    {"items": out_items, "type": int(decoded.get("type", 1) or 1)},
                )

            self._synced_bag = cur_map
            if prev_map is None:
                return body

            deltas = []
            for k, prev in prev_map.items():
                if k not in cur_map:
                    deleted = dict(prev)
                    deleted["action"] = 2
                    deltas.append(deleted)
            for k, cur in cur_map.items():
                prev = prev_map.get(k)
                if prev is None:
                    added = dict(cur)
                    itype = int(added.get("type", 1) or 1)
                    # For stackable items/chips/souls, action=3 sets exact count cleanly via insertItem.
                    added["action"] = 3 if itype in (1, 4, 11) else 1
                    deltas.append(added)
                elif cur != prev:
                    updated = dict(cur)
                    updated["action"] = 3
                    deltas.append(updated)
            if not deltas:
                return None
            return proto_schema.encode_by_id(
                50003,
                {"items": deltas, "type": int(decoded.get("type", 1) or 1)},
            )

        return body

    def send_packets(self, packets: list[tuple[str, int, bytes]]) -> None:
        """Send one or more (kind, msg_id, body) packets sequentially under lock."""
        with self._send_lock:
            for kind, msg_id, body in packets:
                out_body = self._transform_outbound(kind, msg_id, body)
                if out_body is None:
                    continue
                out_body = _ensure_non_empty_body(msg_id, out_body)
                frame_payload = build_packet(msg_id, out_body)
                send_ws_frame(self.conn, frame_payload, opcode=0x2)
                log(f"{kind} msgId={msg_id} ({msg_name(msg_id)}) body={len(out_body)}B frame={len(frame_payload)}B")


push_full_sync = handlers.push_full_sync
push_award_and_sync = handlers.push_award_and_sync


def _encode_team_packet(state: dict[str, Any], team_id: int = 1) -> bytes:
    return handlers.encode_team_packet(state, team_id=team_id)


def _full_state_packets(state: dict[str, Any], kind: str = "PUSH") -> list[tuple[str, int, bytes]]:
    return push_full_sync(state, kind=kind)


def _decode_first_str(data: bytes, target_field: int = 1) -> str:
    for fnum, wtype, val in proto_codec.decode_fields(data):
        if fnum == target_field and wtype == 2:
            return val.decode("utf-8", errors="replace")
    return ""


def _resolve_uid(raw_username: str) -> str:
    cleaned = raw_username.strip()
    if not cleaned or cleaned == DEFAULT_UID or cleaned == "local-1":
        return DEFAULT_UID
    return cleaned


def _build_king_war_timer_login_packet(state: dict[str, Any]) -> tuple[str, int, bytes]:
    """Build pure read-only 37306 (Res_King_War_Timer) pre-hydration packet for login."""
    kw = state.get("king_war") if isinstance(state, dict) else None
    if not isinstance(kw, dict):
        kw = {}

    def _safe_int(val: Any, default: int) -> int:
        try:
            if val is None or isinstance(val, bool):
                return default
            return int(val)
        except (TypeError, ValueError):
            return default

    saiqu = max(1, min(3, _safe_int(kw.get("saiqu"), 1) or 1))
    kw_type = max(1, min(3, _safe_int(kw.get("type"), 2) or 2))
    timer = max(60, _safe_int(kw.get("timer"), 3600) or 3600)
    sign = _safe_int(kw.get("sign"), 1)
    return (
        "PUSH",
        37306,
        proto_schema.encode_by_id(
            37306,
            {"type": kw_type, "timer": timer, "saiqu": saiqu, "sign": sign},
        ),
    )


def _handle_10001_login(sess: ClientSession, body: bytes) -> list[tuple[str, int, bytes]]:
    username = _decode_first_str(body, target_field=1) if body else ""
    sess.uid = _resolve_uid(username)
    sess._synced_partners = None
    sess._synced_bag = None
    state = player_state.load_player(sess.uid)
    prev_combat = int(((state.get("teams") or {}).get("1") or {}).get("combat", 0) or 0)
    prev_powers = [int(p.get("power", 0) or 0) for p in (state.get("partners") or []) if isinstance(p, dict)]
    reset_changed = player_state.ensure_welfare_period_resets(state)
    new_combat = player_state.recompute_all_powers(state)
    new_powers = [int(p.get("power", 0) or 0) for p in (state.get("partners") or []) if isinstance(p, dict)]
    if reset_changed or new_combat != prev_combat or new_powers != prev_powers:
        def _sync_login_state(st: dict[str, Any]) -> None:
            player_state.ensure_welfare_period_resets(st)
            player_state.recompute_all_powers(st)

        state = player_state.mutate_player(sess.uid, _sync_login_state)
    log(f"LOGIN uid={sess.uid} (raw_username={username!r})")
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 30001, proto_codec.encode_res_login(state)),
    ]
    packets.extend(push_full_sync(state, kind="PUSH"))
    from handlers import guild_social_handlers, world_init_handlers
    packets.extend(world_init_handlers.build_farm_altar_guard_login_packets(state))
    packets.extend(world_init_handlers.build_open_main_act_list_packets(state, kind="PUSH"))
    packets.extend(world_init_handlers.build_soul_login_packets(state))
    packets.extend(world_init_handlers.build_shenbing_login_packets(state))
    packets.extend(world_init_handlers.build_fish_tank_login_packets(state))
    packets.extend(world_init_handlers.build_shanhai_login_packets(state))
    packets.append(("PUSH", 38703, proto_schema.encode_by_id(38703, {"red_info": world_init_handlers._build_shanhai_red_info(state)})))
    packets.extend(guild_social_handlers.build_chat_reddot_login_packets(state))
    packets.append(_build_king_war_timer_login_packet(state))
    guild_obj = state.get("guild")
    if isinstance(guild_obj, dict) and int(guild_obj.get("id", 0) or 0) > 0:
        packets.append(("PUSH", 31804, proto_schema.encode_by_id(31804, guild_social_handlers._build_res_myfamily_back(state))))
        packets.append(("PUSH", 31815, proto_schema.encode_by_id(31815, guild_social_handlers._build_res_familyjuanx(state))))
    packets.append(world_init_handlers.build_reddot_info_packet(state, kind="PUSH"))
    bible_map = state.get("bible") or {}
    if isinstance(bible_map, dict) and bible_map:
        packets.append(
            (
                "PUSH",
                36200,
                proto_schema.encode_by_id(
                    36200,
                    {"item_infos": world_init_handlers._serialize_bible_items(bible_map), "success": 1},
                ),
            )
        )
    return packets


def _handle_10002_role_info(sess: ClientSession, _body: bytes) -> list[tuple[str, int, bytes]]:
    sess._synced_partners = None
    sess._synced_bag = None
    state = player_state.load_player(sess.uid)
    player_state.recompute_all_powers(state)
    return push_full_sync(state, kind="PUSH")


def _handle_10003_create_role(sess: ClientSession, body: bytes) -> list[tuple[str, int, bytes]]:
    sess._synced_partners = None
    sess._synced_bag = None
    state = player_state.load_player(sess.uid)
    if body:
        role_name = ""
        sex = None
        for fnum, wtype, val in proto_codec.decode_fields(body):
            if fnum == 1 and wtype == 2:
                role_name = val.decode("utf-8", errors="replace").strip()
            elif fnum == 2 and wtype == 0:
                sex = int(val)
        changed = False
        if role_name:
            state.setdefault("role", {})["role_name"] = role_name
            changed = True
        if sex is not None:
            state.setdefault("role", {})["sex"] = sex
            changed = True
        if changed:
            player_state.save_player(sess.uid, state)

    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 30003, proto_codec.encode_res_create_role(1)),
    ]
    packets.extend(push_full_sync(state, kind="PUSH"))
    return packets


def _handle_10004_heartbeat(_sess: ClientSession, _body: bytes) -> list[tuple[str, int, bytes]]:
    return [("SEND", 30004, proto_codec.encode_res_heartbeat(1))]


def _handle_10201_partner_list(sess: ClientSession, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    player_state.recompute_all_powers(state)
    return [("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": state.get("partners", [])}))]


def _handle_10401_team_list(sess: ClientSession, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_codec.decode_req_team_list(body) if body else {"team": 1}
    team_id = int(req.get("team", 1))
    state = player_state.load_player(sess.uid)
    player_state.recompute_all_powers(state)
    return [("PUSH", 50005, _encode_team_packet(state, team_id=team_id))]


def _handle_10402_team_change(sess: ClientSession, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_codec.decode_req_team_change(body)
    team_id = int(req.get("team", 1))
    state = player_state.update_team(
        sess.uid,
        team_id=team_id,
        form_id=int(req.get("form_id", 1)),
        form_list=req.get("form_list", []),
        jialiid=int(req.get("jialiid", 0)),
    )
    return [
        ("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": state.get("partners", [])})),
        ("PUSH", 50005, _encode_team_packet(state, team_id=team_id)),
        ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(state)})),
        ("SEND", 30402, proto_codec.encode_res_team_change(team_id)),
    ]


def _handle_10501_strike_info(sess: ClientSession, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    now = int(time.time())
    last_ts = int(state.get("last_guaji_time", now - 600))
    online_time = max(60, min(43200, now - last_ts))
    return [
        (
            "SEND",
            30501,
            proto_codec.encode_res_strike_info(
                safe_time=3600,
                online_time=online_time,
                online_get=None,
                level_award=0,
            ),
        )
    ]


def _handle_10502_guaji_pickup(sess: ClientSession, _body: bytes) -> list[tuple[str, int, bytes]]:
    state, awards = player_state.apply_guaji_pickup(sess.uid)
    return push_award_and_sync(state, awards, award_type=1)


def _run_campaign_battle(sess: ClientSession) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    fb_id = int(state.get("role", {}).get("fb_id", 401010001))
    fight_dict = battle_engine.solve_campaign_battle(state)
    if int(fight_dict.get("result", 0)) == 1:
        state = player_state.apply_battle_victory(sess.uid, fb_id, fight_dict.get("award", []))
    new_fb_id = int(state.get("role", {}).get("fb_id", fb_id))
    log(
        f"BATTLE uid={sess.uid} fb_id={fb_id}->{new_fb_id} "
        f"result={fight_dict.get('result')} round={fight_dict.get('round')}"
    )
    return [
        ("PUSH", 50001, proto_codec.encode_res_fight_info(fight_dict)),
        ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(state)})),
        (
            "PUSH",
            50003,
            proto_schema.encode_by_id(
                50003,
                {"items": handlers._normalize_bag_items_for_proto(state.get("bag", [])), "type": 1},
            ),
        ),
    ]


def _handle_10504_strike_fight(sess: ClientSession, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        _ = proto_codec.decode_req_strike_fight(body)
    return _run_campaign_battle(sess)


def _handle_10505_strike_next(sess: ClientSession, _body: bytes) -> list[tuple[str, int, bytes]]:
    return _run_campaign_battle(sess)


def _handle_11574_fight_config(_sess: ClientSession, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_codec.decode_req_fight_config(body) if body else {"fight_id": "", "type": 1}
    fid = str(req.get("fight_id", "") or "401010001")
    cfg_payload = json.dumps(
        {
            "id": int(fid) if fid.isdigit() else 401010001,
            "name": "洪荒魔尊",
            "role_id": 60200001,
            "combat": 500000,
            "boss_id": 12010205,
            "monsters": [12010205, 12010105, 12010305],
            "formation": json.dumps([[12010205, 1], [12010105, 2], [12010305, 3]]),
        },
        ensure_ascii=False,
    )
    return [
        (
            "SEND",
            31574,
            proto_codec.encode_res_fight_config(
                fight_id=fid,
                cfg_json=cfg_payload,
                req_type=int(req.get("type", 1)),
            ),
        )
    ]


HandlerFn = Callable[[ClientSession, bytes], list[tuple[str, int, bytes]]]

HANDLERS: dict[int, HandlerFn] = {
    10001: _handle_10001_login,
    10002: _handle_10002_role_info,
    10003: _handle_10003_create_role,
    10004: _handle_10004_heartbeat,
    10201: _handle_10201_partner_list,
    10401: _handle_10401_team_list,
    10402: _handle_10402_team_change,
    10501: _handle_10501_strike_info,
    10502: _handle_10502_guaji_pickup,
    10504: _handle_10504_strike_fight,
    10505: _handle_10505_strike_next,
    11574: _handle_11574_fight_config,
}

LOADED_SUBSYSTEMS: list[str] = handlers.register_all(HANDLERS)


def serve_conn(conn: socket.socket, addr: Any) -> None:
    """Handle one client WebSocket connection lifecycle."""
    try:
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError as exc:
        log(f"TCP_NODELAY SKIP {addr}: {exc}")

    try:
        raw_hdr = read_http_handshake(conn)
        if not raw_hdr:
            return
        if not handshake(conn, raw_hdr.decode("latin1")):
            return
        log(f"CLIENT CONNECTED {addr}")

        sess = ClientSession(conn, addr)
        frag_opcode: int | None = None
        frag_buf = bytearray()

        while True:
            fr = read_frame(conn)
            if fr is None:
                log(f"CLIENT GONE {addr}")
                return
            fin, opcode, data = fr

            if opcode == 0x8:
                try:
                    send_ws_frame(conn, b"", opcode=0x8)
                except OSError as exc:
                    log(f"CLOSE FRAME ERR {addr}: {exc}")
                log(f"CLOSE {addr}")
                return
            if opcode == 0x9:
                send_ws_frame(conn, data, opcode=0xA)
                continue
            if opcode == 0xA:
                continue

            if opcode in (0x1, 0x2):
                if fin:
                    message_bytes = data
                    frag_opcode = None
                    frag_buf.clear()
                else:
                    frag_opcode = opcode
                    frag_buf = bytearray(data)
                    continue
            elif opcode == 0x0:
                if frag_opcode is None:
                    log(f"WARN unexpected continuation frame from {addr}")
                    continue
                frag_buf.extend(data)
                if not fin:
                    continue
                message_bytes = bytes(frag_buf)
                frag_opcode = None
                frag_buf.clear()
            else:
                continue

            if len(message_bytes) < 2:
                log(f"WARN short packet len={len(message_bytes)} from {addr}")
                continue

            msg_id = struct.unpack("<H", message_bytes[:2])[0]
            body = message_bytes[2:]
            handler = HANDLERS.get(msg_id)
            if handler is None:
                fallback = proto_schema.build_default_response(msg_id)
                if fallback is not None:
                    res_id, res_body = fallback
                    log(
                        f"AUTO_FALLBACK req={msg_id} ({msg_name(msg_id)}) len={len(body)} "
                        f"-> res={res_id} ({msg_name(res_id)})"
                    )
                    sess.send_packets([("AUTO_FALLBACK", res_id, res_body)])
                    continue
                log(f"RECV msgId={msg_id} ({msg_name(msg_id)}) len={len(body)} -> NO_HANDLER")
                continue

            log(f"RECV msgId={msg_id} ({msg_name(msg_id)}) len={len(body)}")
            try:
                out_packets = handler(sess, body)
                if out_packets:
                    sess.send_packets(out_packets)
            except Exception as exc:
                log(f"ERROR handling msgId={msg_id} ({msg_name(msg_id)}): {exc!r}")
    except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError) as exc:
        log(f"DISCONNECT {addr}: {exc}")
    finally:
        try:
            conn.close()
        except OSError as exc:
            log(f"SOCKET CLOSE ERR {addr}: {exc}")


def create_server_socket(host: str = HOST, port: int = PORT) -> socket.socket:
    """Create and bind listening TCP socket."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(32)
    return srv


def main() -> None:
    parser = argparse.ArgumentParser(description="山海经 Mock WebSocket Server")
    parser.add_argument("--host", default=HOST, help="Bind host (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=PORT, help="Bind port (default 8811)")
    args = parser.parse_args()

    loaded = handlers.register_all(HANDLERS)
    LOADED_SUBSYSTEMS[:] = loaded

    srv = create_server_socket(args.host, args.port)
    log(
        f"MOCK WS LISTENING on {args.host}:{args.port} "
        f"(loaded {len(MSG_NAMES)} proto msg names, {len(HANDLERS)} handlers, subsystems={loaded})"
    )
    try:
        while True:
            conn, addr = srv.accept()
            threading.Thread(target=serve_conn, args=(conn, addr), daemon=True).start()
    except KeyboardInterrupt:
        log("MOCK WS STOPPED")
    finally:
        srv.close()


if __name__ == "__main__":
    main()
