"""Wave 24 official-2026 proxy coverage, dirty-guard, zero-write, cap & Node protobuf roundtrip suite."""

from __future__ import annotations

import base64
import datetime
import json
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


class Wave24CompatAndGuardsTests(unittest.TestCase):
    """Verify Wave 24 exclusive handlers (205xx/101xx/175xx/113xx/120xx/10226-10288) inside isolated tempdir."""

    def setUp(self) -> None:
        self._real_save_path = MOCK_DIR / "save_shjtest.json"
        self._real_stat = self._real_save_path.stat() if self._real_save_path.exists() else None
        self._tmpdir = tempfile.TemporaryDirectory(prefix="shj_wave24_")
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

    def test_01_wave24_dirty_cold_and_unicode_guards(self) -> None:
        """Dirty containers + Unicode '²' never raise ValueError/TypeError/AttributeError."""
        uid = "__wave24_dirty__"
        st = player_state._build_initial_state(uid)
        p0_uid = str((st.get("partners") or [{}])[0].get("uid") or "p_1")
        st["friend_fighting"] = {
            "room": "²",
            "ready": "²",
            "landlord": "bad",
            "role_my": "not_a_list",
            "role_he": ["²", "12011405"],
            "treasure": 123,
        }
        st["bag"] = "not_a_list"
        st["family_bag"] = "not_a_list"
        st["equip_inscriptions"] = "not_a_dict"
        st["car_upgrades"] = "not_a_dict"
        st["greek_temple"] = "not_a_dict"
        st["chat"] = {
            "world": ["bad_entry", {"player_id": "1", "vip": "²", "time": "bad", "content": "hi"}],
            "private": {"peer_1": "not_a_list"},
            "stars": "not_a_list",
        }
        st["friends"] = {
            "daily_reset_day": "2099-01-01",
            "list": "not_a_list",
            "sent_uids": "not_a_list",
            "recv_uids": "not_a_list",
            "blacklist": "not_a_list",
            "requests": "not_a_list",
        }
        st["guild"] = "not_a_dict"
        st["partner_talents"] = {
            p0_uid: {
                "series": "²",
                "level": "bad",
                "star": "²",
                "skills": "not_a_list",
                "lock_skill": "²_1_0",
            }
        }
        player_state.save_player(uid, st)
        sess = _DummySession(uid)

        self.assertGreaterEqual(len(self._call(sess, 20503, {"room": 1001})), 1)
        self.assertGreaterEqual(len(self._call(sess, 20510, {"type": 1})), 1)
        self.assertGreaterEqual(len(self._call(sess, 20511, {"id": "12020805"})), 1)
        self.assertGreaterEqual(len(self._call(sess, 20514, {"room": 1001})), 1)

        self.assertEqual(self._call(sess, 10101, {"type": 0})[0][1], 50003)
        self.assertEqual(self._call(sess, 10102, {})[0][1], 50015)
        self.assertEqual(self._call(sess, 10110, {"item_id": 200000002})[0][1], 30110)

        self.assertEqual(self._call(sess, 17502, {"type": 1})[0][1], 37502)
        self.assertEqual(self._call(sess, 17505, {"type": 1, "stage": 1})[0][1], 37505)
        self.assertEqual(self._call(sess, 17506, {"type": 1})[0][1], 37506)

        self.assertEqual(self._call(sess, 11301, {"msg": 1})[0][1], 31301)
        self.assertEqual(self._call(sess, 11301, {"msg": 4})[0][1], 31301)
        self.assertEqual(self._call(sess, 11305, {"type_num": 1})[0][1], 31305)
        self.assertEqual(self._call(sess, 11307, {"type_num": 2})[0][1], 31307)

        self.assertGreaterEqual(len(self._call(sess, 12001, {"type": 1})), 1)
        self.assertGreaterEqual(len(self._call(sess, 12002, {"uid": "npc_900001", "type": 2})), 1)
        self.assertGreaterEqual(len(self._call(sess, 12004, {"type": 1})), 1)

        self.assertGreaterEqual(len(self._call(sess, 10226, {"uid": p0_uid, "type": 0})), 1)
        self.assertGreaterEqual(len(self._call(sess, 10228, {"uid": p0_uid, "type": 1, "id": 1, "index": 0})), 1)
        self.assertGreaterEqual(len(self._call(sess, 10288, {"uid": p0_uid, "type": 1})), 1)

    def test_02_wave24_zero_write_guards_caps_and_talent_happy_path(self) -> None:
        """Read-only & rejected ops write 0 disk; chat/friend lists stay capped; happy-path 17503 & talent work."""
        uid = "__wave24_cap__"
        st = player_state._build_initial_state(uid)
        my_pid = str((st.get("role") or {}).get("player_id") or "100001")
        p0_uid = str((st.get("partners") or [{}])[0].get("uid") or "p_1")
        player_state.modify_currency(st, 200000002, 500000)
        player_state.modify_currency(st, 200000003, 50000)
        player_state.add_item(st, 201000015, 200)
        player_state.add_item(st, 50010101, 1, item_type=2)
        eq_max = player_state.add_item(st, 50010102, 1, item_type=2)
        eq_max["level"] = 20
        eq_max["star"] = 5
        eq_untie = player_state.add_item(st, 50010103, 1, item_type=2)
        st["greek_temple"] = {
            "greek_type": 2,
            "temple_lv": 1,
            "temple_hp": 100,
            "pvp_rank": 50,
            "pvp_fight": 5,
            "pvp_buy": 0,
            "pvp_reports": [],
            "operates": [],
            "temple_chapter": "1",
            "temple_node": "1",
            "temple_records": [],
        }
        st["friends"] = {
            "daily_reset_day": datetime.date.today().strftime("%Y-%m-%d"),
            "list": [],
            "sent_uids": [],
            "recv_uids": [],
            "blacklist": [],
            "requests": [],
        }
        st["chat"] = {"world": [], "guild": [], "cross": [], "private": {}, "private_peers": ["peer_init"], "stars": ["star_1"]}
        player_state.save_player(uid, st)
        sess = _DummySession(uid)

        # 1) Pure read-only & no-op/rejected paths perform ZERO disk writes
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("Unexpected disk write!")):
            self._call(sess, 20503, {"room": 1001})
            self._call(sess, 20510, {"type": 1})
            self._call(sess, 20511, {"id": ""})
            self._call(sess, 20512, {"treasure": ""})
            self._call(sess, 20513, {"type": 1})
            self._call(sess, 20514, {"room": 1001})

            self._call(sess, 10101, {"type": 0})
            self._call(sess, 10102, {})
            self._call(sess, 10110, {"item_id": 50010101})

            self._call(sess, 17501, {"type": 2})  # same greek_type -> 0 write
            self._call(sess, 17502, {"type": 2})
            self.assertEqual(self._call(sess, 17503, {"type": 1, "uid": "", "num": 1}), [])
            self.assertEqual(self._call(sess, 17503, {"type": 1, "uid": "missing_eq", "num": 1}), [])
            self.assertEqual(self._call(sess, 17503, {"type": 1, "uid": str(eq_max["uid"]), "num": 1}), [])
            self.assertEqual(self._call(sess, 17503, {"type": 2, "uid": str(eq_max["uid"]), "num": 1}), [])
            self.assertEqual(self._call(sess, 17503, {"type": 3, "untie": []}), [])

            self._call(sess, 11301, {"msg": 1})
            self._call(sess, 11302, {"player_id": ""})
            self._call(sess, 11302, {"player_id": "peer_init"})
            self.assertEqual(self._call(sess, 11303, {"type": 1, "content": "   "}), [])
            self._call(sess, 11305, {"type_num": 1})
            self._call(sess, 11306, {"type_num": 1})  # star_1 already exists
            self._call(sess, 11313, {"playid": "nonexistent_peer"})

            self.assertEqual(self._call(sess, 12002, {"uid": "", "type": 2})[0][2]["success"], 0)
            self.assertEqual(self._call(sess, 12002, {"uid": my_pid, "type": 7})[0][2]["success"], 0)
            self.assertEqual(self._call(sess, 12002, {"uid": "not_friend", "type": 1})[0][2]["success"], 0)
            self._call(sess, 12004, {"type": 10})
            self._call(sess, 12004, {"type": 11})

        # 2) List caps <= 50 for private_peers, stars, friends batch accept (12004 op_type=10)
        for i in range(65):
            self._call(sess, 11302, {"player_id": f"p_{i}"})
            self._call(sess, 11306, {"type_num": 100 + i})
        st_reqs = player_state.load_player(uid)
        st_reqs["friends"]["requests"] = [
            {"uid": f"req_{i}", "name": f"道友{i}", "level": 30, "power": 10000, "head": 60001312, "head_frame": 60100001}
            for i in range(65)
        ]
        player_state.save_player(uid, st_reqs)
        self._call(sess, 12004, {"type": 10})
        st_after = player_state.load_player(uid)
        self.assertLessEqual(len(st_after["chat"]["private_peers"]), 50)
        self.assertLessEqual(len(st_after["chat"]["stars"]), 50)
        self.assertLessEqual(len(st_after["friends"]["list"]), 50)

        # 3) Happy path: 17503 untie removes eq & grants currency; 10227/10226/10228/10288 flow
        pkts_untie = self._call(sess, 17503, {"type": 3, "untie": [str(eq_untie["uid"])]})
        self.assertTrue(any(m == 50004 for _, m, _ in pkts_untie))
        st_u = player_state.load_player(uid)
        self.assertFalse(any(str(it.get("uid")) == str(eq_untie["uid"]) for it in st_u.get("bag") or []))

        self._call(sess, 10227, {"uid": p0_uid, "type": 1, "id": 1, "index": 0})
        pkts_up = self._call(sess, 10226, {"uid": p0_uid, "type": 1})
        t_rsp = next(d for _, m, d in pkts_up if m == 30226)
        self.assertGreaterEqual(int(t_rsp.get("level", 0)), 1)
        pkts_chg = self._call(sess, 10228, {"uid": p0_uid, "type": 1, "id": 2, "index": 0})
        self.assertEqual(next(d for _, m, d in pkts_chg if m == 30226).get("series"), 2)
        pkts_back = self._call(sess, 10288, {"uid": p0_uid, "type": 2})
        self.assertTrue(any(m == 30288 for _, m, _ in pkts_back))

    def test_03_wave24_node_protobuf_roundtrip(self) -> None:
        """All Wave 24 backend-welfare C2S/S2C packets encode & decode cleanly in official protobufjs."""
        uid = "__wave24_proto__"
        st = player_state._build_initial_state(uid)
        p0_uid = str((st.get("partners") or [{}])[0].get("uid") or "p_1")
        eq0 = player_state.add_item(st, 50010101, 1, item_type=2)
        player_state.modify_currency(st, 200000002, 50000)
        player_state.modify_currency(st, 200000003, 5000)
        player_state.save_player(uid, st)
        sess = _DummySession(uid)

        c2s_probes: list[tuple[int, dict[str, Any]]] = [
            (20502, {"type": 1}),
            (20503, {"room": 1001}),
            (20504, {"room": 1001, "type": 1}),
            (20505, {"room": 1001, "type": 1, "player_id": "100001"}),
            (20506, {"room": 1001, "type": 1, "landlord": 1}),
            (20507, {"type": 1}),
            (20508, {"room": 1001, "player_id": "100001"}),
            (20509, {"type": 1}),
            (20510, {"type": 1, "room": 1001, "landlord": 1}),
            (20511, {"id": "12010205", "room": 1001, "landlord": 1}),
            (20512, {"treasure": "0_0", "room": 1001, "landlord": 1}),
            (20513, {"type": 1, "form_list": [], "room": 1001, "landlord": 1}),
            (20514, {"type": 1, "room": 1001}),
            (10101, {"type": 0}),
            (10102, {"type": 1, "item_id": 0}),
            (10110, {"item_id": 200000002}),
            (17501, {"type": 1}),
            (17502, {"type": 1}),
            (17503, {"type": 1, "uid": str(eq0["uid"]), "num": 1}),
            (17504, {"open": 1, "buy": 0}),
            (17505, {"type": 1, "stage": 1}),
            (17506, {"type": 1}),
            (17507, {"id": 1}),
            (17508, {"type": 1, "id": 1}),
            (17509, {"type": 1}),
            (11301, {"msg": 1}),
            (11302, {"player_id": "npc_900001"}),
            (11303, {"type": 1, "content": "Wave24联动测试"}),
            (11304, {"type": 1, "show_type": 1, "parms": "12010205"}),
            (11305, {"type_num": 1}),
            (11306, {"type_num": 2, "player_id": "100001"}),
            (11307, {"type_num": 1}),
            (11314, {"type": 1, "player_id": "100001", "time": 1700000000, "cid": 12010205}),
            (11316, {"msg": 1}),
            (11317, {"type": 1, "cid": "1"}),
            (12001, {"type": 1}),
            (12002, {"uid": "npc_900001", "type": 2}),
            (12003, {"word": ""}),
            (12004, {"type": 1}),
            (10226, {"uid": p0_uid, "type": 0}),
            (10227, {"uid": p0_uid, "type": 1, "id": 1, "index": 0}),
            (10228, {"uid": p0_uid, "type": 1, "id": 2, "index": 0}),
            (10288, {"uid": p0_uid, "type": 1}),
        ]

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
