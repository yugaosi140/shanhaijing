"""Comprehensive unit & protocol tests for partner_handlers and synth_handlers."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import unittest
from typing import Any

MOCK_DIR = os.path.dirname(os.path.abspath(__file__))
if MOCK_DIR not in sys.path:
    sys.path.insert(0, MOCK_DIR)

import config_loader
import mock_ws
import player_state
import proto_schema

PROTOBUF_JS_PATH = r"E:\com\山海经\client\js\protobuf.min_395f6631.js"
PROTO_FILE_PATH = r"E:\com\山海经\client\resource\proto\proto_7e2aef26.proto"


class _DummySession:
    def __init__(self, uid: str) -> None:
        self.uid = uid


class PartnerAndSynthTests(unittest.TestCase):
    TEMP_UID = f"unit_test_partner_sys_tmp_{os.getpid()}"

    def setUp(self) -> None:
        self._cleanup_save()
        player_state.load_player(self.TEMP_UID)
        self.sess = _DummySession(self.TEMP_UID)

    def tearDown(self) -> None:
        self._cleanup_save()

    def _cleanup_save(self) -> None:
        path = os.path.join(player_state.SAVE_DIR, f"save_{self.TEMP_UID}.json")
        if os.path.exists(path):
            os.remove(path)

    def _call(self, req_id: int, payload: dict[str, Any] | None = None) -> list[tuple[str, int, dict[str, Any]]]:
        handler = mock_ws.HANDLERS.get(req_id)
        self.assertIsNotNone(handler, f"Missing handler for req_id={req_id}")
        raw = proto_schema.encode_by_id(req_id, payload or {})
        packets = handler(self.sess, raw)
        decoded: list[tuple[str, int, dict[str, Any]]] = []
        for kind, msg_id, body in packets:
            dec = proto_schema.decode_by_id(msg_id, body)
            self.assertIsInstance(dec, dict, f"Failed decoding msg_id={msg_id}")
            decoded.append((kind, msg_id, dec))
        return decoded

    def _find_pkt(
        self,
        packets: list[tuple[str, int, dict[str, Any]]],
        msg_id: int,
    ) -> dict[str, Any]:
        for _kind, mid, dec in packets:
            if mid == msg_id:
                return dec
        self.fail(f"Expected msg_id={msg_id} in packets {[m for _, m, _ in packets]}")

    def test_01_all_subsystems_and_msg_ids_registered(self) -> None:
        self.assertIn("partner_handlers", mock_ws.LOADED_SUBSYSTEMS)
        self.assertIn("synth_handlers", mock_ws.LOADED_SUBSYSTEMS)
        expected_ids = (
            10202, 10203, 10204, 10205, 10206, 10207, 10208,
            10209, 10210, 10211, 10212, 10213, 10215, 10216,
            10217, 10218, 10219, 10220, 10221, 10222, 10223, 10224, 10225,
            10226, 10227, 10228, 10229, 10230, 10231, 10232, 10233, 10234,
            10235, 10236, 10237, 10238, 10239, 10240, 10241, 10242, 10243,
            10244, 10245, 10246, 10247, 10248, 10249, 10250, 10251, 10252, 10253,
            10254, 10255, 10256, 10257, 10258, 10259, 10260, 10261, 10262, 10263,
            10264, 10265, 10266, 10267, 10268, 10269,
            10273, 10274, 10275, 10276, 10277, 10278, 10279, 10280, 10281,
            10282, 10283, 10284, 10285, 10286, 10287, 10288, 10289, 10290, 10291, 10292,
            10701, 10702, 10703, 10704, 10705, 10706, 10707, 10708,
            10709, 10710, 10711, 10712, 10713,
            11564, 11565,
            16301, 16302, 16303, 16304, 16305, 16306, 16307, 16308, 16309, 16310,
            16311, 16312, 16313, 16314, 16316, 16317, 16318,
            17401, 17402, 17403, 17404, 17405,
            18801, 18802, 18804, 18805, 18806, 18807, 18808,
            18811, 18812, 18813, 18814, 18815, 18816, 18817, 18818, 18819,
            19001, 19002, 19003,
            19201, 19202, 19203, 19204, 19205, 19206, 19207,
            19401, 19402, 19403, 19404, 19405, 19406, 19407, 19408, 19409, 19410,
        )
        for mid in expected_ids:
            self.assertIn(mid, mock_ws.HANDLERS, f"Handler {mid} not registered")

    def test_02_partner_info_upgrade_breakthrough_and_upstar(self) -> None:
        # 10202 Req_Partner_Info
        before_st = player_state.load_player(self.TEMP_UID)
        p1_before = next(p for p in before_st["partners"] if p["uid"] == "p_1001")
        pkts = self._call(10202, {"uid": "p_1001"})
        res_info = self._find_pkt(pkts, 30202)
        self.assertEqual(res_info["uid"], "p_1001")
        self.assertGreaterEqual(res_info["combat"], int(p1_before["power"]))
        self.assertGreater(res_info["combat"], 0)
        prop_keys = {p["key"]: p["value"] for p in res_info["props"]}
        for k in ("1001", "1002", "1003", "1004"):
            self.assertGreater(prop_keys[k], 0)

        # 10206 level up (p_1001 starts at lv=65, star=6, cap=110)
        before_gold = int(before_st["currencies"]["200000002"])
        before_exp_pill = int(before_st["currencies"]["200000009"])
        pkts_up = self._call(10206, {"uid": "p_1001", "level": 1, "type": 0})
        res_up = self._find_pkt(pkts_up, 30206)
        self.assertEqual(res_up["success"], 1)
        self.assertGreater(res_up["combat"], res_info["combat"])
        self._find_pkt(pkts_up, 50002)
        self._find_pkt(pkts_up, 50004)

        after_st = player_state.load_player(self.TEMP_UID)
        p1 = next(p for p in after_st["partners"] if p["uid"] == "p_1001")
        self.assertEqual(p1["level"], 66)
        self.assertEqual(int(after_st["currencies"]["200000009"]), before_exp_pill - 63000)
        self.assertEqual(int(after_st["currencies"]["200000002"]), before_gold - 100000)

        # Insufficient currency check returns success=0 without mutation
        def _drain_and_add_cap_partner(st: dict[str, Any]) -> None:
            st["currencies"]["200000009"] = 0
            p_cap = player_state.add_partner(st, 12010105, level=30, star=0)
            st["_cap_uid"] = p_cap["uid"]

        st2 = player_state.mutate_player(self.TEMP_UID, _drain_and_add_cap_partner)
        cap_uid = st2["_cap_uid"]
        pkts_fail = self._call(10206, {"uid": "p_1001", "level": 1, "type": 0})
        self.assertEqual(self._find_pkt(pkts_fail, 30206)["success"], 0)

        # Breakthrough when level == cap (30 at star=0 -> star=1)
        pkts_brk = self._call(10206, {"uid": cap_uid, "level": 1, "type": 0})
        res_brk = self._find_pkt(pkts_brk, 30206)
        self.assertEqual(res_brk["success"], 1)
        st3 = player_state.load_player(self.TEMP_UID)
        p_cap_after = next(p for p in st3["partners"] if p["uid"] == cap_uid)
        self.assertEqual(p_cap_after["star"], 1)

        # 10216 Req_Partner_Up_Star (12010105 -> 12010106)
        def _add_fodder(st: dict[str, Any]) -> None:
            f1 = player_state.add_partner(st, 12010105, level=1, star=0)
            f2 = player_state.add_partner(st, 12011105, level=1, star=0)
            st["_fodder"] = [f1["uid"], f2["uid"]]

        st4 = player_state.mutate_player(self.TEMP_UID, _add_fodder)
        pkts_star = self._call(
            10216,
            {"uids": st4["_fodder"], "cid": 12010106, "puid": cap_uid, "isLab": 0, "isStair": 0},
        )
        res_star = self._find_pkt(pkts_star, 30216)
        self.assertEqual(res_star["success"], 1)
        self._find_pkt(pkts_star, 50004)
        st5 = player_state.load_player(self.TEMP_UID)
        p_upped = next(p for p in st5["partners"] if p["uid"] == cap_uid)
        self.assertEqual(int(p_upped["cid"]), 12010106)
        self.assertEqual(p_upped["qual"], 6)
        self.assertIn(12010106, st5["partner_haveall"])
        for f_uid in st4["_fodder"]:
            self.assertFalse(any(p["uid"] == f_uid for p in st5["partners"]))

    def test_03_equip_and_car_and_recast(self) -> None:
        st = player_state.load_player(self.TEMP_UID)
        eq_q4 = [it for it in st["bag"] if int(it.get("cid", 0)) == 206114100][0]
        eq_q5 = [it for it in st["bag"] if int(it.get("cid", 0)) == 206115100][0]

        # 10204 empty
        pkts_q = self._call(10204, {"uid": "p_1001"})
        res_q = self._find_pkt(pkts_q, 30204)
        self.assertEqual(res_q["equip"], ["", "", "", ""])
        base_combat = res_q["combat"]

        # 10209 equip q4 slot 1
        pkts_up = self._call(10209, {"uid": "p_1001", "euid": eq_q4["uid"], "index": 1})
        res_up = self._find_pkt(pkts_up, 30204)
        self.assertEqual(res_up["equip"][0], eq_q4["uid"])
        self.assertGreater(res_up["combat"], base_combat)

        # 10215 one-key equip best 4-piece q5 set
        pkts_one = self._call(10215, {"uid": "p_1001"})
        res_one = self._find_pkt(pkts_one, 30204)
        self.assertEqual(res_one["equip"][0], eq_q5["uid"])
        self.assertTrue(all(slot != "" for slot in res_one["equip"]))
        self.assertGreater(res_one["combat"], res_up["combat"])

        # 10210 unequip slot 1, then unequip all
        pkts_dn = self._call(10210, {"uid": "p_1001", "euid": eq_q5["uid"], "index": 1})
        self.assertEqual(self._find_pkt(pkts_dn, 30204)["equip"][0], "")
        pkts_dn_all = self._call(10210, {"uid": "p_1001", "euid": "", "index": 0})
        self.assertEqual(self._find_pkt(pkts_dn_all, 30204)["equip"], ["", "", "", ""])

        # 10209 with euid="0", index=0 (client "一键穿戴" button behavior)
        pkts_up_one = self._call(10209, {"uid": "p_1001", "euid": "0", "index": 0})
        res_up_one = self._find_pkt(pkts_up_one, 30204)
        self.assertEqual(res_up_one["equip"][0], eq_q5["uid"])
        self.assertTrue(all(slot != "" for slot in res_up_one["equip"]))
        self.assertGreater(res_up_one["combat"], base_combat)
        self._call(10210, {"uid": "p_1001", "euid": "0", "index": 0})

        # 10205 / 10212 / 10213 car equip & unequip
        cars = [it for it in st["bag"] if int(it.get("type", 0)) == 3]
        self.assertGreaterEqual(len(cars), 2)
        pkts_c0 = self._call(10205, {"uid": "p_1001"})
        self.assertEqual(self._find_pkt(pkts_c0, 30205)["uid"], ["", ""])

        pkts_cu1 = self._call(10212, {"uid": "p_1001", "cuid": cars[0]["uid"], "index": 1})
        res_cu1 = self._find_pkt(pkts_cu1, 30205)
        self.assertEqual(res_cu1["uid"][0], cars[0]["uid"])
        self.assertGreater(res_cu1["combat"], base_combat)

        pkts_cu2 = self._call(10212, {"uid": "p_1001", "cuid": cars[1]["uid"], "index": 2})
        self.assertEqual(self._find_pkt(pkts_cu2, 30205)["uid"], [cars[0]["uid"], cars[1]["uid"]])

        # 10222 Car Recast (seed 201000007)
        player_state.mutate_player(self.TEMP_UID, lambda s: player_state.add_item(s, 201000007, count=2000))
        pkts_cr1 = self._call(10222, {"type": 1, "uid": cars[0]["uid"]})
        self.assertEqual(self._find_pkt(pkts_cr1, 30222)["type"], 1)
        pkts_cr2 = self._call(10222, {"type": 2, "uid": cars[0]["uid"]})
        res_cr2 = self._find_pkt(pkts_cr2, 30222)
        self.assertEqual(res_cr2["type"], 2)
        self.assertGreaterEqual(res_cr2["recast_num"], 1)
        pkts_cr3 = self._call(10222, {"type": 3, "uid": cars[0]["uid"]})
        self.assertEqual(self._find_pkt(pkts_cr3, 30222)["type"], 3)

        # Car down
        pkts_cd = self._call(10213, {"uid": "p_1001", "index": 0, "cuid": ""})
        self.assertEqual(self._find_pkt(pkts_cd, 30205)["uid"], ["", ""])

    def test_04_fetter_skin_haveall_lock_pj_training_comments(self) -> None:
        # 10207 & 10208 Fetter
        pkts_fi = self._call(10207, {"cid": "1"})
        res_fi = self._find_pkt(pkts_fi, 30207)
        self.assertGreater(len(res_fi["fetter"]), 0)

        pkts_fa = self._call(10208, {"fetter_id": 10101})
        self.assertEqual(self._find_pkt(pkts_fa, 30208)["fetter_id"], 10101)
        push_50013 = self._find_pkt(pkts_fa, 50013)
        self.assertIn("10101", push_50013["fetter_id"])

        # 10211 & 10250 Haveall
        res_ha = self._find_pkt(self._call(10211, {"msg": 1}), 30211)
        self.assertIn(12010212, res_ha["id_list"])
        self.assertIn(12010205, res_ha["id_list"])
        res_sh = self._find_pkt(self._call(10250, {"msg": 1}), 30250)
        self.assertIn("1020501", res_sh["id_list"])

        # 10223 & 10224 Skin
        res_sk = self._find_pkt(self._call(10223, {"uid": "p_1001"}), 30223)
        self.assertIn("1020501", res_sk["skins"])
        pkts_sc = self._call(10224, {"uid": "p_1001", "skin_id": 1020501, "suid": "", "params": "0"})
        self.assertEqual(self._find_pkt(pkts_sc, 30224)["success"], 1)
        self._find_pkt(pkts_sc, 50004)

        # 10221 Lock / Unlock
        pkts_lk = self._call(10221, {"uid": "p_1001", "type": 1})
        self.assertEqual(self._find_pkt(pkts_lk, 50022)["success"], 1)
        st_lk = player_state.load_player(self.TEMP_UID)
        self.assertEqual(next(p for p in st_lk["partners"] if p["uid"] == "p_1001")["is_lock"], 1)
        self._call(10221, {"uid": "p_1001", "type": 0})

        # 10225 PJ
        pkts_pj = self._call(10225, {"uid": "p_1001", "type": 2, "index": 1, "cid": 301900101, "num": 1})
        self.assertEqual(self._find_pkt(pkts_pj, 30225)["pj_skill"][0], 301900101)

        # 10203 Training (query -> roll -> save)
        self._call(10203, {"uid": "p_1001", "type": 0})
        res_tr1 = self._find_pkt(self._call(10203, {"uid": "p_1001", "type": 1}), 30203)
        self.assertGreater(len(res_tr1["addProperty"]), 0)
        res_tr2 = self._find_pkt(self._call(10203, {"uid": "p_1001", "type": 2}), 30203)
        self.assertEqual(res_tr2["addProperty"], [])

        # 10217..10220 Comments
        self._find_pkt(self._call(10217, {"cid": 12010212}), 30217)
        res_cl = self._find_pkt(self._call(10218, {"cid": 12010212}), 30218)
        self.assertEqual(res_cl["like_num"], 11)
        self._find_pkt(self._call(10219, {"comment_id": "c_1", "state": 1}), 30219)
        res_cs = self._find_pkt(self._call(10220, {"cid": 12010212, "content": "强力肉盾"}), 30217)
        self.assertEqual(res_cs["is_comment"], 1)

    def test_05_synth_rebirth_rollback_change_and_sacrifice(self) -> None:
        # Prepare materials & test items/partners
        def _seed(st: dict[str, Any]) -> None:
            st["currencies"]["200000002"] = 5_000_000
            st["currencies"]["200000003"] = 50_000
            player_state.add_item(st, 203000010, count=20)
            eqs = [player_state.add_item(st, 206122100, count=1, item_type=2)["uid"] for _ in range(3)]
            cars = [player_state.add_item(st, 210012201, count=1, item_type=3)["uid"] for _ in range(5)]
            p_reb = player_state.add_partner(st, 12010105, level=25, star=0)
            p_rbk = player_state.add_partner(st, 12010106, level=30, star=1)
            p_sac = player_state.add_partner(st, 12010105, level=10, star=0)
            p_swp_src = player_state.add_partner(st, 12010105, level=15, star=0)
            p_swp_mat = player_state.add_partner(st, 12010205, level=1, star=0)
            st["_test_ids"] = {
                "eqs": eqs,
                "cars": cars,
                "p_reb": p_reb["uid"],
                "p_rbk": p_rbk["uid"],
                "p_sac": p_sac["uid"],
                "p_swp_src": p_swp_src["uid"],
                "p_swp_mat": p_swp_mat["uid"],
            }

        ids = player_state.mutate_player(self.TEMP_UID, _seed)["_test_ids"]

        # 10705 & 10706 Red state
        self.assertEqual(self._find_pkt(self._call(10705, {"msg": 1}), 30705)["select_state"], 1)
        self.assertEqual(self._find_pkt(self._call(10706, {"select_state": 0}), 30706)["select_state"], 0)
        self.assertEqual(self._find_pkt(self._call(10705, {"msg": 1}), 30705)["select_state"], 0)

        # 10702 Hecheng times (206122100 x 3 => count=1)
        res_tm = self._find_pkt(self._call(10702, {"type": 3, "pz_list": 1, "show": 1}), 30702)
        eq_map = {e["key"]: e["value"] for e in res_tm["equips"]}
        self.assertEqual(eq_map.get("206122100"), 1)

        # 10701 type=2 Equip Synth (3x 206122100 -> 206122200)
        pkts_eq = self._call(10701, {"type": 2, "uid_list": ids["eqs"], "impress": ""})
        res_eq = self._find_pkt(pkts_eq, 30701)
        self.assertEqual(res_eq["cid_list"][0]["key"], "206122200")
        self._find_pkt(pkts_eq, 50006)
        self._find_pkt(pkts_eq, 50003)

        # 10701 type=3 Mount Synth (5x 210012201 -> 210013301)
        pkts_mt = self._call(10701, {"type": 3, "uid_list": ids["cars"], "impress": ""})
        res_mt = self._find_pkt(pkts_mt, 30701)
        self.assertEqual(res_mt["cid_list"][0]["key"], "210013301")
        self.assertEqual(res_mt["car_up"], 1)

        # 10701 type=1 Card Synth: empty uid_list rejected, valid fodder succeeds
        pkts_cd_empty = self._call(10701, {"type": 1, "uid_list": [], "impress": "4"})
        self.assertEqual(self._find_pkt(pkts_cd_empty, 30701)["cid_list"], [])
        card_fod_uid: list[str] = []
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: card_fod_uid.append(player_state.add_partner(st, 12010104, level=1, star=0)["uid"]),
        )
        pkts_cd = self._call(10701, {"type": 1, "uid_list": [card_fod_uid[0]], "impress": "4"})
        self.assertEqual(len(self._find_pkt(pkts_cd, 30701)["cid_list"]), 1)

        # 10707 Material preview (type=1 Rebirth, type=3 Rollback) & 10708 Sacrifice preview
        res_m1 = self._find_pkt(self._call(10707, {"type": 1, "uid": ids["p_reb"]}), 30707)
        self.assertGreater(len(res_m1["material"]), 0)
        res_m3 = self._find_pkt(self._call(10707, {"type": 3, "uid": ids["p_rbk"]}), 30707)
        self.assertGreater(len(res_m3["material"]), 0)
        res_xj = self._find_pkt(self._call(10708, {"type": 1, "uids": [ids["p_sac"]]}), 30708)
        self.assertIn("200000023", {m["key"] for m in res_xj["material"]})

        # 10703 type=3 Rebirth (resets level->1, refunds 200000009, pushes 50006/50004/50003/50002)
        st_pre_reb = player_state.load_player(self.TEMP_UID)
        pre_pill = int(st_pre_reb["currencies"]["200000009"])
        pkts_reb = self._call(10703, {"type": 3, "id": ids["p_reb"]})
        self._find_pkt(pkts_reb, 50006)
        self._find_pkt(pkts_reb, 50002)
        self._find_pkt(pkts_reb, 50003)
        self._find_pkt(pkts_reb, 50004)
        self.assertEqual(self._find_pkt(pkts_reb, 50022)["success"], 1)
        st_post_reb = player_state.load_player(self.TEMP_UID)
        p_reb_after = next(p for p in st_post_reb["partners"] if p["uid"] == ids["p_reb"])
        self.assertEqual(p_reb_after["level"], 1)
        self.assertEqual(p_reb_after["star"], 0)
        self.assertGreater(int(st_post_reb["currencies"]["200000009"]), pre_pill)

        # 10703 type=4 Rollback (12010106 lv30 star1 -> 12010105 lv1 star0 + 1 fodder copy)
        pkts_rbk = self._call(10703, {"type": 4, "id": ids["p_rbk"]})
        self._find_pkt(pkts_rbk, 50006)
        self._find_pkt(pkts_rbk, 50004)
        self.assertEqual(self._find_pkt(pkts_rbk, 50022)["success"], 1)
        st_post_rbk = player_state.load_player(self.TEMP_UID)
        p_rbk_after = next(p for p in st_post_rbk["partners"] if p["uid"] == ids["p_rbk"])
        self.assertEqual(int(p_rbk_after["cid"]), 12010105)
        self.assertEqual(p_rbk_after["level"], 1)
        self.assertEqual(p_rbk_after["star"], 0)

        # 10704 Hecheng Change (swap p_swp_src -> 12020205 consuming p_swp_mat)
        pkts_chg = self._call(
            10704,
            {"source": ids["p_swp_src"], "material": [ids["p_swp_mat"]], "target": 12020205},
        )
        self.assertEqual(self._find_pkt(pkts_chg, 30704)["success"], 1)
        st_post_chg = player_state.load_player(self.TEMP_UID)
        p_swp_after = next(p for p in st_post_chg["partners"] if p["uid"] == ids["p_swp_src"])
        self.assertEqual(int(p_swp_after["cid"]), 12020205)
        self.assertEqual(p_swp_after["level"], 15)
        self.assertFalse(any(p["uid"] == ids["p_swp_mat"] for p in st_post_chg["partners"]))

        # 10701 type=4 Sacrifice (removes p_sac, grants materials + 200000023 points)
        pkts_sac = self._call(10701, {"type": 4, "uid_list": [ids["p_sac"]], "impress": ""})
        res_sac = self._find_pkt(pkts_sac, 30701)
        self.assertIn("200000023", {kv["key"] for kv in res_sac["cid_list"]})
        self._find_pkt(pkts_sac, 50006)
        self._find_pkt(pkts_sac, 50004)
        st_post_sac = player_state.load_player(self.TEMP_UID)
        self.assertFalse(any(p["uid"] == ids["p_sac"] for p in st_post_sac["partners"]))
        self.assertGreater(int(st_post_sac["currencies"].get("200000023", 0)), 0)

    def test_06_client_protobufjs_cross_decode(self) -> None:
        encoded_items: list[dict[str, str]] = []
        raw_calls = [
            (10202, {"uid": "p_1001"}),
            (10203, {"uid": "p_1001", "type": 1}),
            (10204, {"uid": "p_1001"}),
            (10205, {"uid": "p_1001"}),
            (10206, {"uid": "p_1001", "level": 1, "type": 0}),
            (10207, {"cid": "1"}),
            (10208, {"fetter_id": 10101}),
            (10211, {"msg": 1}),
            (10215, {"uid": "p_1001"}),
            (10217, {"cid": 12010212}),
            (10218, {"cid": 12010212}),
            (10219, {"comment_id": "c_1", "state": 1}),
            (10221, {"uid": "p_1001", "type": 1}),
            (10223, {"uid": "p_1001"}),
            (10224, {"uid": "p_1001", "skin_id": 1020501, "suid": "", "params": "0"}),
            (10225, {"uid": "p_1001", "type": 1, "index": 1, "cid": 0, "num": 0}),
            (10226, {"uid": "p_1001", "type": 0, "material_uids": []}),
            (10227, {"type": 1, "uids": [], "index": 0, "id": 1, "uid": "p_1001"}),
            (10228, {"type": 1, "index": 0, "id": 2, "uid": "p_1001"}),
            (10233, {"types": [2, 3]}),
            (10234, {"msg": 1}),
            (10235, {"skill_ids": [301900101, 301900102]}),
            (10236, {"msg": 1}),
            (10237, {"uid": "p_1001"}),
            (10240, {"car_same_id": "210013300", "skill_ids": [301900101]}),
            (10242, {"uid": "p_1001", "skinid": 1020501, "colorid": 1}),
            (10243, {"cid": 1020501}),
            (10244, {"msg": 1}),
            (10245, {"skinid_list": "1020501"}),
            (10247, {"cid": 12010212, "type": 0}),
            (10248, {"msg": 1}),
            (10249, {"uids": [], "puid": "p_1001"}),
            (10250, {"msg": 1}),
            (10252, {"uid": "p_1001"}),
            (10253, {"uid": "p_1001", "choose": 1}),
            (10260, {"uid": "p_1001"}),
            (10261, {"type": 3, "infos": "0", "uid": "p_1001", "addId": "0"}),
            (10262, {"msg": 1}),
            (10263, {"type": 1, "id": "p_1001"}),
            (10264, {"uid": "p_1001", "euid": "0", "index": 1}),
            (10265, {"uid": "p_1001", "euid": "0", "index": 1}),
            (10266, {"uid": "p_1001", "cid": 0}),
            (10267, {"uid": "p_1001", "lv": 1}),
            (10268, {"uid": "p_1001", "skin_id": 1020501}),
            (10273, {"uid": "item_201000002", "type": 1}),
            (10274, {"uid": "p_1001"}),
            (10279, {"msg": 1}),
            (10280, {"cid": 12010212}),
            (10281, {"msg": 1}),
            (10283, {"uid": "p_1001"}),
            (10286, {"type": 1, "infos": [{"key": "mID", "value": "p_1001"}, {"key": "uID", "value": "p_1002"}]}),
            (10287, {"uid": "p_1005"}),
            (10288, {"type": 1, "uid": "p_1001"}),
            (10291, {"equips": []}),
            (10292, {"type": 1, "partner": "p_1001", "cost_partner": ""}),
            (10702, {"type": 3, "pz_list": 1, "show": 1}),
            (10705, {"msg": 1}),
            (10706, {"select_state": 1}),
            (10707, {"type": 1, "uid": "p_1001"}),
            (10708, {"type": 1, "uids": ["p_1006"]}),
            (10712, {"type": 1}),
            (10713, {"state": 1, "type": 1, "quality": "5"}),
            (19201, {"natal_id": "p_1001", "partner_uid": "p_1002", "position": "1", "uid": "p_1001"}),
            (19202, {"type": 1, "uid": "p_1001"}),
            (19203, {"uid": "p_1001"}),
            (19204, {"uid": "p_1001", "hx_id": 1}),
            (19205, {"uid": "p_1001"}),
            (19206, {"uid": "p_1001", "fetter": 1, "key": "1"}),
            (19207, {"msg": 1}),
            (19401, {"uid": "p_1001"}),
            (19402, {"uid": "p_1001", "cost_partners": [], "type": 1}),
            (19403, {"uid": "p_1001"}),
            (19404, {"uid": "p_1001", "cost_partners": []}),
            (19405, {"uid": "p_1001"}),
            (19406, {"uid": "p_1001", "key": 1, "type": 1, "id": 1, "stage": 1}),
            (19407, {"type": 1, "com_id": 100}),
            (19408, {"uid": "p_1001", "level": 2}),
            (19409, {"type": 1, "uid": "p_1001"}),
            (19410, {"equips": []}),
            (11564, {"fight_id": 1}),
            (11565, {"type": 1}),
            (16301, {"type": 1}),
            (16302, {"msg": 1}),
            (16303, {"msg": 1}),
            (16304, {"msg": 1}),
            (16305, {"type": 1}),
            (16306, {"id": 12020812}),
            (16307, {"type": 1, "playerid": "wj_npc_2"}),
            (16308, {"msg": 1, "id": 1, "type": 1}),
            (16309, {"msg": 1, "exchange": {"key": "1", "value": 1}}),
            (16310, {"msg": 1, "id": 1}),
            (16311, {"type": 1, "family_name": ""}),
            (16312, {"guild_id": "g_2002"}),
            (16313, {"type": 1}),
            (16314, {"msg": 1}),
            (16316, {"cid": 201000002, "num": 1}),
            (16317, {"msg": 1}),
            (16318, {"type": 1, "guild_id": ""}),
            (19001, {"fight_id": 1}),
            (19002, {"items": "200000002#1000"}),
            (19003, {"type": 1, "command": "help"}),
            (17401, {"msg": 1}),
            (17402, {"form_list": [{"form_id": 1, "form_list": [{"key": "1", "value": "p_1001"}], "type": 1}]}),
            (17403, {"msg": 1}),
            (17404, {"msg": 1}),
            (17405, {"type": 1, "tz_info": [{"key": "k", "value": "v"}]}),
            (18801, {"msg": 1}),
            (18802, {"type": 1, "personal_choice": 2, "family_choice": 1, "follow": 0}),
            (18804, {"msg": 1}),
            (18805, {"type_num": 1}),
            (18806, {"type_num": 1, "boss_id": 1, "from_id": 0}),
            (18807, {"type": 1}),
            (18808, {"type": 1, "key": "1"}),
            (18811, {"msg": 1}),
            (18812, {"type": 1, "power": 2, "follow": 0}),
            (18813, {"msg": 1}),
            (18814, {"type": 1}),
            (18815, {"type": 1}),
            (18816, {"m_choose": 2}),
            (18817, {"type": 1, "server_id": 1001}),
            (18818, {"type": 1, "get": 1}),
            (18819, {"msg": 2}),
        ]
        seen_names: set[str] = set()
        for req_id, payload in raw_calls:
            handler = mock_ws.HANDLERS[req_id]
            raw = proto_schema.encode_by_id(req_id, payload)
            for _kind, msg_id, body in handler(self.sess, raw):
                self.assertGreater(len(body), 0, f"Empty 0B body for msg_id={msg_id} (req={req_id})")
                msg_name = proto_schema.get_msg_name(msg_id)
                self.assertIsNotNone(msg_name)
                if msg_name not in seen_names:
                    seen_names.add(msg_name)
                    encoded_items.append(
                        {"name": msg_name, "b64": base64.b64encode(body).decode("ascii")}
                    )

        node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const protoText = fs.readFileSync(payload.protoPath, 'utf8');
const Root = global.dcodeIO.ProtoBuf.loadProto(protoText).build();
for (const item of payload.items) {
    const Cls = Root[item.name];
    if (!Cls) throw new Error('Missing class: ' + item.name);
    Cls.decode(Buffer.from(item.b64, 'base64'));
}
process.stdout.write(String(payload.items.length));
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            input=json.dumps(
                {
                    "pbPath": PROTOBUF_JS_PATH,
                    "protoPath": PROTO_FILE_PATH,
                    "items": encoded_items,
                }
            ),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node protobuf.js decode failed:\n{proc.stderr}\n{proc.stdout}")
        self.assertEqual(int(proc.stdout.strip()), len(encoded_items))

    def test_07_wave2b_full_cultivation_chain(self) -> None:
        # Seed resources, talent stones (201000015), poten items, and a fresh 5-star partner at lv 29
        def _seed(st: dict[str, Any]) -> None:
            st["currencies"]["200000002"] = 10_000_000
            st["currencies"]["200000009"] = 1_000_000
            st["currencies"]["200000003"] = 50_000
            player_state.add_item(st, 201000002, count=500)
            player_state.add_item(st, 201000015, count=5000)
            poten1 = player_state.add_item(st, 215010101, count=1, item_type=6)
            poten_fod = player_state.add_item(st, 215010102, count=1, item_type=6)
            p = player_state.add_partner(st, 12010105, level=29, star=0)
            f1 = player_state.add_partner(st, 12010105, level=1, star=0)
            f2 = player_state.add_partner(st, 12011105, level=1, star=0)
            st["_w2b"] = {"p_uid": p["uid"], "poten_uid": poten1["uid"], "poten_fod": poten_fod["uid"], "fodder": [f1["uid"], f2["uid"]]}

        ids = player_state.mutate_player(self.TEMP_UID, _seed)["_w2b"]
        p_uid = ids["p_uid"]

        # 1. Upgrade lv 29 -> 30, then breakthrough star 0 -> 1
        r_lv = self._find_pkt(self._call(10206, {"uid": p_uid, "level": 1, "type": 0}), 30206)
        self.assertEqual(r_lv["success"], 1)
        r_brk = self._find_pkt(self._call(10206, {"uid": p_uid, "level": 1, "type": 0}), 30206)
        self.assertEqual(r_brk["success"], 1)
        combat_after_brk = r_brk["combat"]
        props_pre_suit = {kv["key"]: kv["value"] for kv in r_brk["props"]}

        # 2. One-key equip 4-piece 206115100..206145100 triggering equipmentSuitConfig["206102"]
        r_eq = self._find_pkt(self._call(10215, {"uid": p_uid}), 30204)
        self.assertTrue(all(slot != "" for slot in r_eq["equip"]))
        r_info_suit = self._find_pkt(self._call(10202, {"uid": p_uid}), 30202)
        props_post_suit = {kv["key"]: kv["value"] for kv in r_info_suit["props"]}
        self.assertGreater(props_post_suit["1001"], props_pre_suit["1001"])
        self.assertGreater(props_post_suit["1002"], props_pre_suit["1002"])
        self.assertGreater(r_info_suit["combat"], combat_after_brk)

        # 3. Talent unlock -> level up -> star up -> change series -> verify combat & 30202 sync -> reset
        r_tu = self._find_pkt(self._call(10227, {"type": 1, "uids": [], "index": 0, "id": 1, "uid": p_uid}), 30226)
        self.assertEqual(r_tu["series"], 1)
        self.assertGreaterEqual(r_tu["level"], 1)
        r_tl = self._find_pkt(self._call(10226, {"uid": p_uid, "type": 1, "material_uids": []}), 30226)
        self.assertEqual(r_tl["level"], 2)
        r_ts = self._find_pkt(self._call(10226, {"uid": p_uid, "type": 2, "material_uids": []}), 30226)
        self.assertEqual(r_ts["star"], 2)
        r_tc = self._find_pkt(self._call(10228, {"type": 1, "index": 0, "id": 2, "uid": p_uid}), 30226)
        self.assertEqual(r_tc["series"], 2)

        r_info_tal = self._find_pkt(self._call(10202, {"uid": p_uid}), 30202)
        self.assertGreater(r_info_tal["combat"], r_info_suit["combat"])
        st_tal = player_state.load_player(self.TEMP_UID)
        self.assertEqual(st_tal["partner_talents"][p_uid]["series"], 2)
        self.assertEqual(st_tal["partner_talents"][p_uid]["level"], 2)

        # Preview & reset talent (10288)
        r_tb1 = self._find_pkt(self._call(10288, {"type": 1, "uid": p_uid}), 30288)
        self.assertGreater(len(r_tb1["material"]), 0)
        r_tb2 = self._find_pkt(self._call(10288, {"type": 2, "uid": p_uid}), 30288)
        self.assertEqual(r_tb2["type"], 2)
        st_after_tb = player_state.load_player(self.TEMP_UID)
        self.assertEqual(st_after_tb["partner_talents"][p_uid]["level"], 0)

        # 4. Potential / Fatality lifecycle (10274/10275/10278/10273/10277/10282)
        self.assertEqual(self._find_pkt(self._call(10274, {"uid": p_uid}), 30274)["poten"], [""] * 6)
        r_pu = self._find_pkt(self._call(10275, {"uid": p_uid, "euid": ids["poten_uid"], "index": 1}), 30274)
        self.assertEqual(r_pu["poten"][0], ids["poten_uid"])
        self.assertEqual(self._find_pkt(self._call(10278, {"uid": ids["poten_uid"], "potens": [ids["poten_fod"]], "items": []}), 30278)["suc"], 1)
        self.assertEqual(self._find_pkt(self._call(10273, {"uid": ids["poten_uid"], "type": 2}), 30273)["type"], 2)
        self.assertEqual(self._find_pkt(self._call(10277, {"uid": ids["poten_uid"], "type": 1}), 50022)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(10282, {"uid": p_uid, "type": 2, "fatality_list": ""}), 30274)["poten"], [""] * 6)

        # 5. One-key star (10269) & Show star (10249)
        r_okstar = self._find_pkt(self._call(10269, {"uids": ids["fodder"], "cid": 12010106, "puid": p_uid}), 30216)
        self.assertEqual(r_okstar["success"], 1)
        self.assertEqual(self._find_pkt(self._call(10249, {"uids": [], "puid": p_uid}), 30249)["suc"], 1)

        # 6. Equip synthesis boundary check: duplicate UIDs rejected cleanly
        r_bad_eq = self._find_pkt(self._call(10701, {"type": 2, "uid_list": [ids["poten_uid"], ids["poten_uid"]], "impress": ""}), 30701)
        self.assertEqual(r_bad_eq["cid_list"], [])

        # 7. Rebirth (10703 type=3) resets level=1, star=0, refunds pills/stones, and blocks double rebirth
        pre_reb_st = player_state.load_player(self.TEMP_UID)
        pre_pill = int(pre_reb_st["currencies"]["200000009"])
        pkts_reb = self._call(10703, {"type": 3, "id": p_uid})
        self.assertEqual(self._find_pkt(pkts_reb, 50022)["success"], 1)
        self._find_pkt(pkts_reb, 50006)
        post_reb_st = player_state.load_player(self.TEMP_UID)
        p_final = next(p for p in post_reb_st["partners"] if p["uid"] == p_uid)
        self.assertEqual(p_final["level"], 1)
        self.assertEqual(p_final["star"], 0)
        self.assertGreater(int(post_reb_st["currencies"]["200000009"]), pre_pill)

        # Double rebirth on lv=1, star=0 returns success=0 without deducting jade
        jade_before = int(post_reb_st["currencies"]["200000003"])
        pkts_reb2 = self._call(10703, {"type": 3, "id": p_uid})
        self.assertEqual(self._find_pkt(pkts_reb2, 50022)["success"], 0)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"]), jade_before)

    def test_08_wave3b_car_upgrade_inscription_drill_bodyrefine_and_myth(self) -> None:
        def _seed(st: dict[str, Any]) -> None:
            st["currencies"]["200000002"] = 5_000_000
            player_state.add_item(st, 201000017, count=20)
            eq_un = player_state.add_item(st, 206114100, count=1, item_type=2)
            car_un = player_state.add_item(st, 210013301, count=1, item_type=3)
            car_fod = player_state.add_item(st, 210013301, count=1, item_type=3)
            p_evo = player_state.add_partner(st, 12010206, level=20, star=0)
            p_other = player_state.add_partner(st, 12010105, level=40, star=1)
            st["_w3b"] = {
                "eq_un": eq_un["uid"],
                "car_un": car_un["uid"],
                "car_fod": car_fod["uid"],
                "p_evo": p_evo["uid"],
                "p_other": p_other["uid"],
            }

        ids = player_state.mutate_player(self.TEMP_UID, _seed)["_w3b"]
        st0 = player_state.load_player(self.TEMP_UID)
        eq_p1 = [it for it in st0["bag"] if int(it.get("cid", 0)) == 206115100][0]
        car_p1 = [it for it in st0["bag"] if int(it.get("cid", 0)) == 210014401][0]

        # Equip gear & car onto p_1001
        self._call(10209, {"uid": "p_1001", "euid": eq_p1["uid"], "index": 1})
        self._call(10212, {"uid": "p_1001", "cuid": car_p1["uid"], "index": 1})
        base_power = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]

        # 1. Equip Inscription (10231 type 1/2/3 -> writes state["equip_inscriptions"], recomputes power)
        self.assertEqual(self._find_pkt(self._call(10231, {"type": 1, "uid": eq_p1["uid"]}), 30231)["type"], 1)
        self.assertEqual(self._find_pkt(self._call(10231, {"type": 2, "uid": eq_p1["uid"]}), 30231)["type"], 2)
        res_ins3 = self._find_pkt(self._call(10231, {"type": 3, "uid": eq_p1["uid"]}), 30231)
        self.assertGreater(res_ins3["ins_camp"], 0)
        st_ins = player_state.load_player(self.TEMP_UID)
        self.assertIn(eq_p1["uid"], st_ins["equip_inscriptions"])
        power_after_ins = next(p for p in st_ins["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(power_after_ins, base_power)

        # 2. Car upgrade, purging, appraisal, wish attr, fuLing, lock
        self.assertEqual(self._find_pkt(self._call(10229, {"old_uid": car_p1["uid"], "add_uid": ids["car_fod"], "sel_num": 1}), 30229)["suc"], 1)
        res_pg1 = self._find_pkt(self._call(10230, {"uid": car_p1["uid"], "type_num": 1}), 30230)
        self.assertIn("_", res_pg1["pros"])
        self._call(10230, {"uid": car_p1["uid"], "type_num": 2})
        self.assertEqual(self._find_pkt(self._call(10239, {"uid": car_p1["uid"]}), 30239)["suc"], 1)
        self.assertEqual(self._find_pkt(self._call(10240, {"car_same_id": "210014400", "skill_ids": [301900101]}), 30240)["suc"], 1)
        res_fl = self._find_pkt(self._call(10241, {"uid": car_p1["uid"], "num": 1}), 30241)
        self.assertEqual(res_fl["suc"], 1)
        st_car = player_state.load_player(self.TEMP_UID)
        self.assertIn(car_p1["uid"], st_car["car_upgrades"])
        power_after_car = next(p for p in st_car["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(power_after_car, power_after_ins)

        # Car lock & dismantle unequipped car / equip
        self.assertEqual(self._find_pkt(self._call(10289, {"type": 1, "uid": ids["car_un"]}), 50022)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(10290, {"equips": [ids["car_un"]]}), 50022)["success"], 0)
        self.assertEqual(self._find_pkt(self._call(10289, {"type": 0, "uid": ids["car_un"]}), 50022)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(10290, {"equips": [ids["car_un"]]}), 50022)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(10232, {"equips": [ids["eq_un"]]}), 50022)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(10233, {"types": [2, 3]}), 30233)["suc"], 1)
        self.assertEqual(self._find_pkt(self._call(10234, {"msg": 1}), 30234)["xuans"], [2, 3])

        # 3. Partner drill (10203 roll/save + 10252 info + 10254 lianti tilian + 10251/10255/10256/10258/10260 + 10257 lab evo)
        self._call(10203, {"uid": "p_1001", "type": 1})
        self._call(10203, {"uid": "p_1001", "type": 2})
        self.assertGreater(len(self._find_pkt(self._call(10252, {"uid": "p_1001"}), 30252)["props"]), 0)
        self.assertEqual(self._find_pkt(self._call(10254, {"uid": "p_1001"}), 30254)["suc"], 1)
        st_drill = player_state.load_player(self.TEMP_UID)
        self.assertGreater(st_drill["partner_drill"]["p_1001"]["score"], 0)
        self.assertGreater(next(p for p in st_drill["partners"] if p["uid"] == "p_1001")["power"], power_after_car)
        self.assertEqual(self._find_pkt(self._call(10258, {"uid": "p_1001"}), 30258)["suc"], 1)
        self.assertEqual(self._find_pkt(self._call(10260, {"uid": "p_1001"}), 30260)["stage"], 1)
        self.assertEqual(self._find_pkt(self._call(10251, {"uid": ids["p_evo"], "cuid": "p_1001"}), 30251)["suc"], 1)
        self.assertEqual(self._find_pkt(self._call(10255, {"uid": ids["p_evo"], "st_uid": "p_1001"}), 30255)["suc"], 1)
        self.assertEqual(self._find_pkt(self._call(10256, {"partner_uid": "p_1001", "item_uid": ""}), 30256)["suc"], 1)
        self.assertEqual(self._find_pkt(self._call(10257, {"uid": ids["p_evo"], "costuids": []}), 30257)["puid"], ids["p_evo"])
        self.assertEqual(next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == ids["p_evo"])["cid"], 12010207)

        # 4. Synth extensions (10709 inheritance, 10710 myth, 10712, 10713) + 10259 yuanshen fenjie
        self.assertEqual(self._find_pkt(self._call(10709, {"cuid": ids["p_evo"], "ocuid": ids["p_other"]}), 30709)["suc"], 1)
        self.assertEqual(next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == ids["p_evo"])["level"], 40)
        self.assertEqual(self._find_pkt(self._call(10710, {"uid": eq_p1["uid"]}), 50022)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(10712, {"type": 1}), 30712)["type"], 1)
        self.assertEqual(self._find_pkt(self._call(10713, {"state": 1, "type": 1, "quality": "5"}), 30713)["state"], 1)
        self.assertEqual(self._find_pkt(self._call(10259, {"uid": ["item_201000017"]}), 50022)["success"], 1)

    def test_09_wave4b_xuanskill_skins_chuanji_brood_fatality_and_mythup(self) -> None:
        def _seed(st: dict[str, Any]) -> None:
            eq = player_state.add_item(st, 206115100, count=1, item_type=2)
            eq_mat = player_state.add_item(st, 206114100, count=1, item_type=2)
            p_cost = player_state.add_partner(st, 12010105, level=1, star=0)
            st["_w4b"] = {"eq_uid": eq["uid"], "eq_mat": eq_mat["uid"], "p_cost": p_cost["uid"]}

        ids = player_state.mutate_player(self.TEMP_UID, _seed)["_w4b"]

        # 1. Car XuanSkill, PlayerSkills, GetStronger, NewZhen (10235, 10236, 10237, 10238, 10246)
        r_xs = self._find_pkt(self._call(10235, {"skill_ids": [301900201, 301900202]}), 30235)
        self.assertEqual(r_xs["suc"], 1)
        self.assertEqual(r_xs["skill_ids"], [301900201, 301900202])
        self.assertEqual(self._find_pkt(self._call(10236, {"msg": 1}), 30236)["skill_ids"], [301900201, 301900202])
        r_gs = self._find_pkt(self._call(10237, {"uid": "p_1001"}), 30237)
        self.assertEqual(r_gs["tou_data"]["pet_uid"], "p_1001")
        self.assertEqual(self._find_pkt(self._call(10238, {"msg": 1}), 30238)["tous"], [])
        self.assertEqual(self._find_pkt(self._call(10246, {"msg": 1}), 30246)["tous"], [])

        # 2. Skin show / used / viewed color skins (10242, 10243, 10244, 10245, 10268)
        r_css = self._find_pkt(self._call(10242, {"uid": "p_1001", "skinid": 1020501, "colorid": 2}), 30242)
        self.assertEqual(r_css["colorid"], 2)
        self.assertEqual(self._find_pkt(self._call(10243, {"cid": 1020501}), 30243)["state"], "1")
        self.assertEqual(self._find_pkt(self._call(10243, {"cid": 9999999}), 30243)["state"], "0")
        self.assertEqual(self._find_pkt(self._call(10244, {"msg": 1}), 30244)["skinid_list"], "#")
        self.assertIn("1020501", self._find_pkt(self._call(10245, {"skinid_list": "1020501#1080501"}), 30245)["skinid_list"])
        self.assertEqual(self._find_pkt(self._call(10268, {"uid": "p_1001", "skin_id": 1020501}), 30268)["skin_id"], 1020501)

        # 3. ChuanJi, YNLock, BackGenshin, Change, Heaven, TeamDown, ReturnSelf (10247, 10248, 10262, 10263, 10266, 10267, 10287, 10292)
        self.assertGreater(len(self._find_pkt(self._call(10248, {"msg": 1}), 30248)["states"]), 0)
        self.assertEqual(self._find_pkt(self._call(10247, {"cid": 12010212, "type": 0}), 30247)["suc"], 1)
        self.assertEqual(self._find_pkt(self._call(10262, {"msg": 1}), 30262)["state"], 1)
        self.assertIn("200000002", self._find_pkt(self._call(10263, {"type": 2, "id": "p_1001"}), 30263)["infos"])
        self.assertEqual(self._find_pkt(self._call(10266, {"uid": "p_1001", "cid": 12010212}), 30266)["type"], 1)
        self.assertGreaterEqual(self._find_pkt(self._call(10267, {"uid": "p_1001", "lv": 1}), 30267)["lv"], 1)
        self.assertEqual(self._find_pkt(self._call(10287, {"uid": "p_1005"}), 30287)["success"], 1)
        self.assertEqual(next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1005")["is_team"], 0)
        r_rs = self._find_pkt(self._call(10292, {"type": 1, "partner": "p_1001", "cost_partner": ids["p_cost"]}), 30292)
        self.assertEqual(r_rs["add_exp"], 100)

        # 4. Brood Tujian & Fatality upstar/reset & Myth_Up (10279, 10280, 10281, 10284, 10285, 10711)
        self.assertEqual(self._find_pkt(self._call(10279, {"msg": 1}), 30279)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(10280, {"cid": 12010212}), 30280)["cid"], 12010212)
        self.assertEqual(self._find_pkt(self._call(10281, {"msg": 1}), 30281)["state"], "1")
        self.assertEqual(self._find_pkt(self._call(10284, {"uid": ids["eq_uid"], "item_list": [ids["eq_mat"]], "cost": ""}), 30284)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(10285, {"uid": ids["eq_uid"]}), 50022)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(10711, {"idList": [], "uid": ids["eq_uid"], "cost": ["201000002#1"]}), 50022)["success"], 1)

    def test_10_wave5b_partner_tail_natal_and_benming(self) -> None:
        def _seed(st: dict[str, Any]) -> None:
            god_eq = player_state.add_item(st, 250010101, count=1, item_type=2)
            blood_it = player_state.add_item(st, 216000001, count=1, item_type=7)
            st_it = player_state.add_item(st, 230101001, count=1, item_type=5)
            p_assist = player_state.add_partner(st, 12010105, level=1, star=0)
            p_fodder = player_state.add_partner(st, 12010105, level=1, star=0)
            st["_w5b"] = {
                "god_eq": god_eq["uid"],
                "blood_it": blood_it["uid"],
                "st_it": st_it["uid"],
                "p_assist": p_assist["uid"],
                "p_fodder": p_fodder["uid"],
            }

        ids = player_state.mutate_player(self.TEMP_UID, _seed)["_w5b"]
        base_power = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]

        # 1. 102xx tail: SkillCheck, TemperPos, God Up/Down, Holy, Assist, Blood FenJie
        self.assertEqual(self._find_pkt(self._call(10253, {"uid": "p_1001", "choose": 1}), 50022)["success"], 1)
        self.assertEqual(
            next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["yuanshen_skill_check"],
            1,
        )

        self.assertEqual(self._find_pkt(self._call(10261, {"type": 3, "infos": "0", "uid": "p_1001", "addId": "0"}), 30260)["stage"], 1)
        r_tp1 = self._find_pkt(self._call(10261, {"type": 1, "infos": "1_1_0", "uid": "p_1001", "addId": "1001"}), 30260)
        self.assertIn("1_1_1001", r_tp1["infos"])
        p_after_tp = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_tp, base_power)
        r_tp2 = self._find_pkt(self._call(10261, {"type": 2, "infos": "1_1_1001", "uid": "p_1001", "addId": "0"}), 30260)
        self.assertIn("1_1_0", r_tp2["infos"])

        self.assertEqual(self._find_pkt(self._call(10264, {"uid": "p_1001", "euid": ids["god_eq"], "index": 1}), 50022)["success"], 1)
        st_god = player_state.load_player(self.TEMP_UID)
        self.assertEqual(st_god["partner_god_equips"]["p_1001"]["1"], ids["god_eq"])
        p_after_god = next(p for p in st_god["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_god, base_power)
        self.assertEqual(self._find_pkt(self._call(10265, {"uid": "p_1001", "euid": ids["god_eq"], "index": 1}), 50022)["success"], 1)

        self.assertEqual(self._find_pkt(self._call(10283, {"uid": "p_1001"}), 30283)["state"], 1)

        self.assertEqual(
            self._find_pkt(
                self._call(10286, {"type": 1, "infos": [{"key": "mID", "value": "p_1001"}, {"key": "uID", "value": ids["p_assist"]}]}),
                30286,
            )["msg"],
            1,
        )
        p_after_as1 = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_as1, base_power)
        self._call(10286, {"type": 2, "infos": [{"key": "mID", "value": "p_1001"}]})
        p_after_as2 = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_as2, p_after_as1)
        self._call(10286, {"type": 3, "infos": [{"key": "mID", "value": "p_1001"}]})
        self._call(10286, {"type": 0, "infos": [{"key": "mID", "value": "p_1001"}]})
        self.assertEqual(
            next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["assist_state"],
            0,
        )

        self.assertEqual(self._find_pkt(self._call(10291, {"equips": [ids["blood_it"]]}), 50022)["success"], 1)

        # 2. 192xx Natal (link, unlink preview, huaxing, jiban, red)
        p_pre_natal = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        r_nl = self._find_pkt(self._call(19201, {"natal_id": "p_1001", "partner_uid": "p_1002", "position": "1", "uid": "p_1001"}), 39201)
        self.assertEqual(r_nl["success"], 1)
        r_nu1 = self._find_pkt(self._call(19202, {"type": 1, "uid": "p_1001"}), 39202)
        self.assertEqual(r_nu1["type"], 1)
        self.assertEqual(self._find_pkt(self._call(19203, {"uid": "p_1001"}), 39203)["skins"], "0")
        self.assertEqual(self._find_pkt(self._call(19204, {"uid": "p_1001", "hx_id": 101}), 39204)["hx_id"], 101)
        self.assertEqual(self._find_pkt(self._call(19203, {"uid": "p_1001"}), 39203)["skins"], "101")
        self.assertGreater(len(self._find_pkt(self._call(19205, {"uid": "p_1001"}), 39205)["infos"]), 0)
        r_jb = self._find_pkt(self._call(19206, {"uid": "p_1001", "fetter": 1, "key": "1"}), 39206)
        self.assertEqual(r_jb["info"]["value"], "1#1")
        self.assertEqual(self._find_pkt(self._call(19207, {"msg": 1}), 39207)["success"], 1)
        st_natal = player_state.load_player(self.TEMP_UID)
        self.assertEqual(len(st_natal["natal"]["links"]), 1)
        self.assertEqual(len(st_natal["natal"]["huaxing"]), 1)
        self.assertEqual(len(st_natal["natal"]["jiban"]), 1)
        p_after_natal = next(p for p in st_natal["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_natal, p_pre_natal)

        # 3. 194xx BenMing (jinhua, jilevel, talent, story, jhpoint, st, st_fen)
        self.assertEqual(self._find_pkt(self._call(19401, {"uid": "p_1001"}), 39401)["level"], 1)
        self.assertEqual(self._find_pkt(self._call(19402, {"uid": "p_1001", "cost_partners": [ids["p_fodder"]], "type": 1}), 39402)["level"], 2)
        self.assertEqual(self._find_pkt(self._call(19403, {"uid": "p_1001"}), 39403)["level"], 1)
        self.assertEqual(self._find_pkt(self._call(19404, {"uid": "p_1001", "cost_partners": []}), 39404)["level"], 2)
        self.assertIn("#", self._find_pkt(self._call(19405, {"uid": "p_1001"}), 39405)["infos"])
        self.assertEqual(self._find_pkt(self._call(19406, {"uid": "p_1001", "key": 2, "type": 1, "id": 10, "stage": 1}), 50022)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(19407, {"type": 1, "com_id": 105}), 39407)["com_id"], 105)
        r_pt = self._find_pkt(self._call(19408, {"uid": "p_1001", "level": 3}), 39408)
        self.assertEqual(r_pt["level"], 3)
        self.assertEqual(r_pt["uid"], 1001)
        r_st = self._find_pkt(self._call(19409, {"type": 1, "uid": "p_1001"}), 39409)
        self.assertEqual(r_st["id"], 1)
        self.assertEqual(self._find_pkt(self._call(19410, {"equips": [ids["st_it"]]}), 50022)["success"], 1)

        st_bm = player_state.load_player(self.TEMP_UID)
        self.assertEqual(st_bm["natal"]["jinhua"]["p_1001"], 3)
        self.assertEqual(st_bm["natal"]["lv"], 2)
        self.assertEqual(st_bm["natal"]["st"]["p_1001"]["id"], 1)
        p_after_bm = next(p for p in st_bm["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_bm, p_after_natal)

        # Unlink confirm (19202 type=2)
        self.assertEqual(self._find_pkt(self._call(19202, {"type": 2, "uid": "p_1001"}), 39202)["type"], 2)
        self.assertEqual(len(player_state.load_player(self.TEMP_UID)["natal"]["links"]), 0)

    def test_11_wave6b_test_simulator_taichu_and_feisheng(self) -> None:
        base_st = player_state.load_player(self.TEMP_UID)
        base_power = next(p for p in base_st["partners"] if p["uid"] == "p_1001")["power"]
        base_gold = int(base_st["currencies"]["200000002"])

        # 1. Test / GM helpers (11564, 11565, 19001..19003)
        self.assertEqual(self._find_pkt(self._call(11564, {"fight_id": 101}), 50022)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(11565, {"type": 1}), 50022)["success"], 1)
        r_tf = self._find_pkt(self._call(19001, {"fight_id": 401010001}), 50001)
        self.assertEqual(r_tf["result"], 1)
        self._call(19002, {"items": "200000002#5000_201000002#5"})
        self.assertGreaterEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"]), base_gold + 5000)
        r_gm = self._find_pkt(self._call(19003, {"type": 1, "command": "gold 1000"}), 39003)
        self.assertIn("gold 1000", r_gm["commands"])

        # 2. Battle simulator (17401..17405)
        r_sinfo = self._find_pkt(self._call(17401, {"msg": 1}), 37401)
        self.assertGreater(len(r_sinfo["form_list"]), 0)
        self.assertIn("#", r_sinfo["form_list"][0]["fz_list"])
        pkts_sim = self._call(17402, {"form_list": [{"form_id": 1, "form_list": [{"key": "1", "value": "p_1001"}], "type": 1}]})
        r_sim_fight = self._find_pkt(pkts_sim, 50001)
        self.assertEqual(r_sim_fight["result"], 1)
        self.assertTrue(str(r_sim_fight["id"]).startswith("416"))
        r_sim_info2 = self._find_pkt(pkts_sim, 37401)
        self.assertEqual(r_sim_info2["count"], 1)
        self.assertIn("#", r_sim_info2["form_list"][0]["fz_list"])
        self.assertGreater(len(self._find_pkt(self._call(17403, {"msg": 1}), 37403)["item_list"]), 0)
        self.assertGreater(len(self._find_pkt(self._call(17404, {"msg": 1}), 37404)["sq_list"]), 0)
        r_tz = self._find_pkt(self._call(17405, {"type": 1, "tz_info": [{"key": "mode", "value": "auto"}]}), 37405)
        self.assertEqual(r_tz["tz_info"][0]["value"], "auto")
        st_sim = player_state.load_player(self.TEMP_UID)["simulator"]
        self.assertEqual(st_sim["selected_cids"], ["p_1001"])
        self.assertGreater(st_sim["best_score"], 0)

        # 3. TaiChu & Feisheng (18801..18802, 18804..18808, 18811..18819)
        self.assertEqual(self._find_pkt(self._call(18801, {"msg": 1}), 38801)["leader"], 1)
        self.assertEqual(self._find_pkt(self._call(18802, {"type": 1, "personal_choice": 2, "family_choice": 1, "follow": 0}), 38802)["success"], 1)
        self.assertGreater(len(self._find_pkt(self._call(18804, {"msg": 1}), 38804)["data_type"]), 0)
        self.assertEqual(self._find_pkt(self._call(18805, {"type_num": 1}), 38805)["type_num"], 1)

        pkts_tc = self._call(18806, {"type_num": 1, "boss_id": 1001, "from_id": 0})
        r_tc_fight = self._find_pkt(pkts_tc, 50001)
        self.assertEqual(r_tc_fight["result"], 1)
        self.assertTrue(str(r_tc_fight["id"]).startswith("452"))
        p_after_tc = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_tc, base_power)

        self.assertIn("#", self._find_pkt(self._call(18807, {"type": 1}), 38807)["infos"])
        self.assertIn("1#1#1", self._find_pkt(self._call(18808, {"type": 1, "key": "1"}), 38807)["infos"])
        self.assertEqual(self._find_pkt(self._call(18811, {"msg": 1}), 38811)["is_leader"], 1)
        self.assertEqual(self._find_pkt(self._call(18812, {"type": 1, "power": 3, "follow": 0}), 38812)["suc"], 1)
        self.assertGreater(len(self._find_pkt(self._call(18813, {"msg": 1}), 38813)["desc"]), 0)
        self.assertGreater(self._find_pkt(self._call(18814, {"type": 1}), 38814)["rank"], 0)
        self.assertEqual(len(self._find_pkt(self._call(18815, {"type": 1}), 38815)["power"]), 4)
        self.assertEqual(self._find_pkt(self._call(18816, {"m_choose": 4}), 38816)["m_choose"], 4)
        self.assertEqual(self._find_pkt(self._call(18817, {"type": 1, "server_id": 1001}), 38817)["m_choose"], 4)
        self.assertIn("2#2", self._find_pkt(self._call(18818, {"type": 1, "get": 2}), 38818)["state"])
        self.assertEqual(self._find_pkt(self._call(18819, {"msg": 2}), 38819)["info"][0]["value1"], "3")

        st_fs = player_state.load_player(self.TEMP_UID)
        self.assertEqual(st_fs["feisheng"]["taichu_lv"], 2)
        self.assertEqual(st_fs["feisheng"]["force_lv"], 3)
        p_after_fs = next(p for p in st_fs["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_fs, p_after_tc)

    def test_12_wave7b_wanjie_jidou(self) -> None:
        base_power = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]

        # Overview, cheer, show, zhuwei, fight info, mate, pipei
        self.assertEqual(self._find_pkt(self._call(16301, {"type": 2}), 36301)["is_zw"], 1)
        self.assertEqual(self._find_pkt(self._call(16302, {"msg": 1}), 36302)["fightnum"], 5)
        self.assertGreater(len(self._find_pkt(self._call(16303, {"msg": 1}), 36303)["players"]), 0)
        self.assertEqual(self._find_pkt(self._call(16304, {"msg": 1}), 36304)["type"], 1)
        r_mate = self._find_pkt(self._call(16305, {"type": 1}), 36305)
        self.assertEqual(r_mate["suc"], 1)
        self.assertEqual(r_mate["player"]["cid"], 12020812)
        self.assertEqual(r_mate["player"]["module_id"], 60200001)
        self.assertEqual(self._find_pkt(self._call(16318, {"type": 1, "guild_id": ""}), 36318)["suc"], 1)

        # Change show_cid -> recompute power
        r_chg = self._find_pkt(self._call(16306, {"id": 12020812}), 36306)
        self.assertEqual(r_chg["suc"], 1)
        p_after_chg = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_chg, base_power)

        # Personal fight (16307) & family fight (16312) -> 50001 with 407 prefix + score + power increase
        pkts_f1 = self._call(16307, {"type": 1, "playerid": "wj_npc_2"})
        r_b1 = self._find_pkt(pkts_f1, 50001)
        self.assertEqual(r_b1["result"], 1)
        self.assertTrue(str(r_b1["id"]).startswith("407"))
        self.assertEqual(self._find_pkt(pkts_f1, 36307)["domain"], 1)
        p_after_f1 = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_f1, p_after_chg)

        pkts_f2 = self._call(16312, {"guild_id": "g_2002"})
        r_b2 = self._find_pkt(pkts_f2, 50001)
        self.assertEqual(r_b2["result"], 1)
        self.assertTrue(str(r_b2["id"]).startswith("407"))
        self.assertEqual(self._find_pkt(pkts_f2, 50022)["success"], 1)

        # Task, exchange, gift
        pkts_tk = self._call(16308, {"msg": 1, "id": 1, "type": 1})
        self.assertIn("1#1#2", self._find_pkt(pkts_tk, 36308)["state"])
        self._find_pkt(pkts_tk, 50006)
        pkts_ex = self._call(16309, {"msg": 1, "exchange": {"key": "1", "value": 2}})
        self.assertIn("1#3", self._find_pkt(pkts_ex, 36309)["infos"])
        self._find_pkt(pkts_ex, 50006)
        pkts_gf = self._call(16310, {"msg": 1, "id": 1})
        self.assertIn("1#0", self._find_pkt(pkts_gf, 36310)["info"])
        self._find_pkt(pkts_gf, 50006)

        # Family, report, rank, use, jilu
        self.assertGreater(len(self._find_pkt(self._call(16311, {"type": 1, "family_name": ""}), 36311)["families"]), 0)
        self.assertGreater(len(self._find_pkt(self._call(16313, {"type": 1}), 36313)["families"]), 0)
        self.assertGreater(len(self._find_pkt(self._call(16314, {"msg": 1}), 36314)["players"]), 0)
        self.assertEqual(self._find_pkt(self._call(16316, {"cid": 201000002, "num": 2}), 36316)["fightnum"], 7)
        r_jl = self._find_pkt(self._call(16317, {"msg": 1}), 36317)
        self.assertEqual(r_jl["suc"], 1)
        self.assertGreaterEqual(len(r_jl["report_list"]), 2)

        st_wj = player_state.load_player(self.TEMP_UID)
        self.assertEqual(st_wj["wanjie"]["show_cid"], 12020812)
        self.assertEqual(st_wj["wanjie"]["exchanged"]["1"], 2)
        self.assertEqual(st_wj["wanjie"]["score"], 1400)
        self.assertIn(r_b1["uid"], st_wj["battle_videos"])
        p_after_wj = next(p for p in st_wj["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_wj, p_after_f1)

    def test_13_partner_up_level_and_push_order(self) -> None:
        st0 = player_state.load_player(self.TEMP_UID)
        p0 = next(p for p in st0["partners"] if p["uid"] == "p_1001")
        lv0 = int(p0["level"])

        # Ensure 10202 returns up_level == 0 or >= level + 2 (never bogus 1)
        r_info = self._find_pkt(self._call(10202, {"uid": "p_1001"}), 30202)
        up_lv = int(r_info.get("up_level", 0))
        self.assertTrue(up_lv == 0 or up_lv >= lv0 + 2, f"Invalid up_level={up_lv} for lv={lv0}")

        # 10206 pushes 50004/50003 BEFORE 30206 and returns valid up_level
        pkts_up = self._call(10206, {"uid": "p_1001", "type": 1})
        mids_up = [mid for _k, mid, _d in pkts_up]
        self.assertIn(50004, mids_up)
        self.assertIn(50003, mids_up)
        self.assertIn(30206, mids_up)
        self.assertLess(mids_up.index(50004), mids_up.index(30206))
        self.assertLess(mids_up.index(50003), mids_up.index(30206))
        r_up = self._find_pkt(pkts_up, 30206)
        st1 = player_state.load_player(self.TEMP_UID)
        lv1 = next(int(p["level"]) for p in st1["partners"] if p["uid"] == "p_1001")
        up_lv2 = int(r_up.get("up_level", 0))
        self.assertTrue(up_lv2 == 0 or up_lv2 >= lv1 + 2, f"Invalid up_level={up_lv2} for lv={lv1}")

        # 10209 one-key equip & 10210 unequip push 50004/50003 BEFORE 30204 (and empty 10210 skips push)
        pkts_eq = self._call(10209, {"uid": "p_1001", "euid": "0", "index": 0})
        mids_eq = [mid for _k, mid, _d in pkts_eq]
        self.assertIn(50004, mids_eq)
        self.assertIn(50003, mids_eq)
        self.assertIn(30204, mids_eq)
        self.assertLess(mids_eq.index(50004), mids_eq.index(30204))

        pkts_down = self._call(10210, {"uid": "p_1001", "euid": "0", "index": 0})
        mids_down = [mid for _k, mid, _d in pkts_down]
        self.assertIn(50004, mids_down)
        self.assertIn(50003, mids_down)
        self.assertIn(30204, mids_down)
        self.assertLess(mids_down.index(50004), mids_down.index(30204))

        pkts_down_empty = self._call(10210, {"uid": "p_1001", "euid": "0", "index": 0})
        self.assertEqual([mid for _k, mid, _d in pkts_down_empty], [30204])

    def test_14_round9_atlas_fetter_skin_stateless_and_push_order(self) -> None:
        def _assert_push_before_send(pkts: list[tuple[str, int, bytes]], send_mid: int) -> None:
            sends = [idx for idx, (k, m, _d) in enumerate(pkts) if k == "SEND" and m == send_mid]
            pushes = [idx for idx, (k, _m, _d) in enumerate(pkts) if k == "PUSH"]
            self.assertTrue(sends, f"Missing SEND {send_mid} in {[(k, m) for k, m, _ in pkts]}")
            self.assertTrue(pushes, f"Missing PUSH before SEND {send_mid} in {[(k, m) for k, m, _ in pkts]}")
            self.assertLess(max(pushes), min(sends), f"PUSH must precede SEND {send_mid}: {[(k, m) for k, m, _ in pkts]}")

        # 1. Comment zan (10219) persistence & toggle
        r_z1 = self._find_pkt(self._call(10219, {"comment_id": "cmt_r9_1", "state": 1}), 30219)
        self.assertEqual(r_z1["zan_num"], 1)
        self.assertEqual(r_z1["cai_num"], 0)
        r_z_dup = self._find_pkt(self._call(10219, {"comment_id": "cmt_r9_1", "state": 1}), 30219)
        self.assertEqual(r_z_dup["zan_num"], 1)  # no duplicate increment
        r_z2 = self._find_pkt(self._call(10219, {"comment_id": "cmt_r9_1", "state": 2}), 30219)
        self.assertEqual(r_z2["zan_num"], 0)
        self.assertEqual(r_z2["cai_num"], 1)

        # 2. Poten recast (10273) state persistence + equip power linkage + push order
        st_init = player_state.load_player(self.TEMP_UID)
        poten_uid = "item_r9_poten_1"
        st_init["bag"].append({"uid": poten_uid, "cid": 215010101, "type": 6, "num": 1, "level": 1, "mythLv": 1})
        st_init["partners"].append(
            {
                "uid": "p_r9_fodder",
                "cid": int(next(p["cid"] for p in st_init["partners"] if p["uid"] == "p_1001")),
                "level": 1,
                "star": 0,
                "qual": 5,
                "is_team": 0,
                "power": 100,
                "props": [],
            }
        )
        player_state.save_player(self.TEMP_UID, st_init)

        pkts_pu = self._call(10275, {"uid": "p_1001", "euid": poten_uid, "index": 1})
        _assert_push_before_send(pkts_pu, 30274)
        p_before_recast = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]

        pkts_rc1 = self._call(10273, {"uid": poten_uid, "type": 1})
        _assert_push_before_send(pkts_rc1, 30273)
        self.assertIn(poten_uid, player_state.load_player(self.TEMP_UID).get("poten_recast_pending", {}))
        self.assertEqual(self._find_pkt(self._call(10273, {"uid": poten_uid, "type": 3}), 30273)["type"], 3)
        self.assertNotIn(poten_uid, player_state.load_player(self.TEMP_UID).get("poten_recast_pending", {}))

        self._call(10273, {"uid": poten_uid, "type": 1})
        pkts_rc2 = self._call(10273, {"uid": poten_uid, "type": 2})
        _assert_push_before_send(pkts_rc2, 30273)
        p_after_recast = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_recast, p_before_recast)

        # 3. 10269 onekey star-up schema decode + active-team fodder rejection
        st_b4_star = player_state.load_player(self.TEMP_UID)
        team_uid = next(p["uid"] for p in st_b4_star["partners"] if int(p.get("is_team", 0) or 0) != 0 and p["uid"] != "p_1001")
        st_b4_star["partners"].append(
            {
                "uid": "p_r9_star_target",
                "cid": 12010205,
                "level": 1,
                "star": 0,
                "qual": 5,
                "is_team": 0,
                "power": 100,
                "props": [],
            }
        )
        player_state.save_player(self.TEMP_UID, st_b4_star)
        r_bad = self._find_pkt(self._call(10269, {"puid": "p_r9_star_target", "cid": 12010206, "uids": [team_uid]}), 30216)
        self.assertEqual(r_bad["success"], 0)
        self.assertIsNotNone(next((p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == team_uid), None))

        pkts_ok = self._call(10269, {"puid": "p_r9_star_target", "cid": 12010206, "uids": ["p_r9_fodder"]})
        _assert_push_before_send(pkts_ok, 30216)
        self.assertEqual(self._find_pkt(pkts_ok, 30216)["success"], 1)
        self.assertIsNone(next((p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_r9_fodder"), None))
        self.assertEqual(
            next(p["cid"] for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_r9_star_target"),
            12010206,
        )

        # 4. Atlas / Skin / Guizhen / Natal / BenMing push-before-send & power bonuses
        p_base = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]

        pkts_tj = self._call(10280, {"cid": 12010105})
        _assert_push_before_send(pkts_tj, 30280)
        p_tj = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_tj, p_base)

        pkts_skin = self._call(10268, {"uid": "p_1001", "skin_id": 1010504})
        _assert_push_before_send(pkts_skin, 30268)
        pkts_skin_dup = self._call(10268, {"uid": "p_1001", "skin_id": 1010504})
        _assert_push_before_send(pkts_skin_dup, 30268)
        skins_saved = player_state.load_player(self.TEMP_UID)["partner_skins"]["p_1001"]
        self.assertEqual(skins_saved.count("1010504"), 1)
        p_skin = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_skin, p_tj)

        pkts_ss = self._call(10249, {"puid": "p_1001", "uids": []})
        _assert_push_before_send(pkts_ss, 30249)
        p_ss = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_ss, p_skin)

        pkts_cj = self._call(10247, {"cid": 12010800, "type": 1})
        _assert_push_before_send(pkts_cj, 30247)
        p_cj = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_cj, p_ss)

        def _seed_talent_mats(st_t: dict[str, Any]) -> None:
            st_t["currencies"]["200000002"] = max(int(st_t["currencies"].get("200000002", 0)), 500_000)
            player_state.add_item(st_t, 201000015, count=500)

        player_state.mutate_player(self.TEMP_UID, _seed_talent_mats)
        pkts_tl = self._call(10226, {"type": 1, "uid": "p_1001", "id": 1})
        _assert_push_before_send(pkts_tl, 30226)
        pkts_hx = self._call(19204, {"uid": "p_1001", "hx_id": 501})
        _assert_push_before_send(pkts_hx, 39204)
        pkts_jb = self._call(19206, {"uid": "p_1001", "fetter": 2, "key": "1"})
        _assert_push_before_send(pkts_jb, 39206)
        pkts_jh = self._call(19408, {"uid": "p_1001", "level": 4})
        _assert_push_before_send(pkts_jh, 39408)
        pkts_st = self._call(19409, {"type": 1, "uid": "p_1001"})
        _assert_push_before_send(pkts_st, 39409)

    def test_15_round10_secondary_pages_full_chain(self) -> None:
        # 1. Atlas (10248 / 10247 same_id + type=1/2 + one-key + anti-duplicate & unowned guard)
        res_48 = self._find_pkt(self._call(10248, {"msg": 1}), 30248)
        states_map = {s.split("_")[0]: s.split("_")[1:] for s in res_48["states"]}
        self.assertIn("12010200", states_map)  # same_id of 12010212 / 12010205

        # Unowned partner same_id cannot be claimed
        self.assertEqual(self._find_pkt(self._call(10247, {"cid": 12010305, "type": 1}), 30247)["suc"], 0)

        # Claim partner (type=1) then fabao (type=2) for 12010200, each once only
        jade0 = int(player_state.load_player(self.TEMP_UID)["currencies"].get("200000003", 0))
        pkts_p1 = self._call(10247, {"cid": 12010200, "type": 1})
        self.assertEqual(self._find_pkt(pkts_p1, 30247)["suc"], 1)
        self.assertEqual(self._find_pkt(self._call(10247, {"cid": 12010200, "type": 1}), 30247)["suc"], 0)

        pkts_f1 = self._call(10247, {"cid": 12010200, "type": 2})
        self.assertEqual(self._find_pkt(pkts_f1, 30247)["suc"], 1)
        self.assertEqual(self._find_pkt(self._call(10247, {"cid": 12010200, "type": 2}), 30247)["suc"], 0)

        res_48_mid = self._find_pkt(self._call(10248, {"msg": 1}), 30248)
        self.assertIn("12010200_2_2", res_48_mid["states"])

        # One-key claims all remaining partner + fabao awards, and second call yields suc=0
        self.assertEqual(self._find_pkt(self._call(10247, {"cid": 0, "type": 0}), 30247)["suc"], 1)
        self.assertEqual(self._find_pkt(self._call(10247, {"cid": 0, "type": 0}), 30247)["suc"], 0)
        jade1 = int(player_state.load_player(self.TEMP_UID)["currencies"].get("200000003", 0))
        self.assertGreater(jade1, jade0 + 100)

        # 2. Brood Tujian (10280 / 10281): milestone anti-duplicate
        self._call(10280, {"cid": 12010106})
        r_bt1 = self._find_pkt(self._call(10281, {"msg": 1}), 30281)
        self.assertEqual(r_bt1["state"], "1")
        jade_bt1 = int(player_state.load_player(self.TEMP_UID)["currencies"].get("200000003", 0))
        r_bt2 = self._find_pkt(self._call(10281, {"msg": 1}), 30281)
        self.assertEqual(r_bt2["state"], "0")
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"].get("200000003", 0)), jade_bt1)

        # 3. Fetter (10207 / 10208 / 19207): quality gating, anti-duplicate/downgrade, & 50013 on star-up
        res_f0 = self._find_pkt(self._call(10207, {"cid": "1"}), 30207)
        f_map0 = {kv["key"]: kv["value"] for kv in res_f0["fetter"]}
        self.assertTrue(f_map0["10101"].startswith("2_"))  # only 2 of 120101..120105 at >=5 star initially

        # Duplicate 10101 or invalid fetter rejected with 50022 success=0; upgrade 10101 -> 10102 succeeds
        pkts_fa1 = self._call(10208, {"fetter_id": 10101})
        self.assertEqual(self._find_pkt(pkts_fa1, 30208)["fetter_id"], 10101)
        self.assertEqual(self._find_pkt(self._call(10208, {"fetter_id": 10101}), 50022)["success"], 0)
        p_before_fup = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        pkts_fa2 = self._call(10208, {"fetter_id": 10102})
        self.assertEqual(self._find_pkt(pkts_fa2, 30208)["pre_fetterid"], 10101)
        self.assertIn("10102", self._find_pkt(pkts_fa2, 50013)["fetter_id"])
        p_after_fup = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_fup, p_before_fup)
        # Downgrade 10102 -> 10101 rejected
        self.assertEqual(self._find_pkt(self._call(10208, {"fetter_id": 10101}), 50022)["success"], 0)

        # 19207 dynamic natal fetter red-dot & 10269/10216 locked fodder guard + 50013 push
        st_f = player_state.load_player(self.TEMP_UID)
        st_f["partners"].append(
            {"uid": "p_r10_star", "cid": 12010405, "level": 1, "star": 0, "qual": 5, "is_team": 0, "is_lock": 0, "power": 100, "props": []}
        )
        st_f["partners"].append(
            {"uid": "p_r10_locked", "cid": 12010405, "level": 1, "star": 0, "qual": 5, "is_team": 0, "is_lock": 1, "power": 100, "props": []}
        )
        st_f["bag"].append({"uid": "eq_r10_cuid0", "cid": 206112100, "type": 2, "num": 1, "cuid": "0"})
        for p in st_f["partners"]:
            if p["uid"] == "p_1001":
                p["link_id"] = "p_1002"
        player_state.save_player(self.TEMP_UID, st_f)

        # Locked fodder rejected by 10216, 10249, and 10261
        self.assertEqual(self._find_pkt(self._call(10216, {"puid": "p_r10_star", "cid": 12010406, "uids": ["p_r10_locked"], "isLab": 0}), 30216)["success"], 0)
        self.assertEqual(self._find_pkt(self._call(10249, {"puid": "p_1001", "uids": ["p_r10_locked"]}), 30249)["suc"], 0)
        self.assertIsNotNone(next((p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_r10_locked"), None))

        # Star-up unlocks 12010405/12010406 -> 10207 10101.. group now sees 3 qualifying partners and pushes 50013
        pkts_s10 = self._call(10216, {"puid": "p_r10_star", "cid": 12010406, "uids": [], "isLab": 0})
        self.assertEqual(self._find_pkt(pkts_s10, 30216)["success"], 1)
        self._find_pkt(pkts_s10, 50013)

        # 19207 reports red=1 for linked partner with unactivated jiban
        res_red = self._find_pkt(self._call(19207, {"msg": 1}), 39207)
        red_map = {kv["key"]: kv["value"] for kv in res_red["infos"]}
        self.assertEqual(red_map["p_1001"], 1)

        # 10215 one-key equip handles cuid="0" item cleanly and rejects invalid skin in 10268
        pkts_eq1 = self._call(10215, {"uid": "p_r10_star"})
        self._find_pkt(pkts_eq1, 30204)
        self._find_pkt(pkts_eq1, 50004)
        pkts_bad_skin = self._call(10268, {"uid": "p_1001", "skin_id": 99999999})
        self.assertEqual([k for k, _m, _d in pkts_bad_skin], ["SEND"])

    def test_16_round11_team_down_last_guard_locks_and_car_skills(self) -> None:
        # 1. Last active partner guard on 10287 (partner_team_down)
        st0 = player_state.load_player(self.TEMP_UID)
        active_uids = [p["uid"] for p in st0["partners"] if int(p.get("is_team", 0) or 0) != 0]
        self.assertGreaterEqual(len(active_uids), 1)
        for uid_drop in active_uids[1:]:
            res_drop = self._find_pkt(self._call(10287, {"uid": uid_drop}), 30287)
            self.assertEqual(res_drop["success"], 1)
        last_uid = active_uids[0]
        res_last = self._find_pkt(self._call(10287, {"uid": last_uid}), 30287)
        self.assertEqual(res_last["success"], 0)
        self.assertEqual(next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == last_uid)["is_team"], 1)

        # 2. Locked car / equip / yuanshen guards & cuid="0" car decomposition
        st1 = player_state.load_player(self.TEMP_UID)
        st1["bag"].extend(
            [
                {"uid": "car_r11_main", "cid": 207010101, "type": 3, "count": 1, "cuid": "0"},
                {"uid": "car_r11_lock", "cid": 207010101, "type": 3, "count": 1, "cuid": "0"},
                {"uid": "car_r11_cuid0", "cid": 207010101, "type": 3, "count": 1, "cuid": "0"},
                {"uid": "eq_r11_lock", "cid": 206112100, "type": 2, "count": 1, "is_lock": 1, "cuid": "0"},
                {"uid": "ys_r11_lock", "cid": 201000017, "type": 1, "count": 1, "is_lock": 1, "cuid": "0"},
            ]
        )
        st1["partners"].extend(
            [
                {"uid": "p_r11_fodder", "cid": 12010405, "level": 1, "star": 0, "qual": 5, "is_team": 0, "is_lock": 0, "power": 100, "props": []},
                {"uid": "p_r11_locked", "cid": 12010405, "level": 1, "star": 0, "qual": 5, "is_team": 0, "is_lock": 1, "power": 100, "props": []},
            ]
        )
        player_state.save_player(self.TEMP_UID, st1)

        self.assertEqual(self._find_pkt(self._call(10289, {"uid": "car_r11_lock", "type": 1}), 50022)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(10290, {"equips": ["car_r11_lock"]}), 50022)["success"], 0)
        self.assertEqual(self._find_pkt(self._call(10229, {"old_uid": "car_r11_main", "add_uid": "car_r11_lock", "sel_num": 1}), 30229)["suc"], 0)
        self.assertEqual(self._find_pkt(self._call(10290, {"equips": ["car_r11_cuid0"]}), 50022)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(10232, {"equips": ["eq_r11_lock"]}), 50022)["success"], 0)
        self.assertEqual(self._find_pkt(self._call(10259, {"uid": ["ys_r11_lock"]}), 50022)["success"], 0)

        # 3. 10292 anti-duplicate type=3 & locked fodder guard + 10235/10236 car skills
        self.assertEqual(self._find_pkt(self._call(10292, {"type": 1, "partner": "p_1001", "cost_partner": "p_r11_locked"}), 30292)["add_exp"], 0)
        self.assertEqual(self._find_pkt(self._call(10292, {"type": 1, "partner": "p_1001", "cost_partner": "p_r11_fodder"}), 30292)["add_exp"], 100)
        exp_b4 = int(player_state.load_player(self.TEMP_UID)["currencies"].get("200000009", 0))
        self._call(10292, {"type": 3, "partner": "p_1001", "cost_partner": ""})
        exp_after1 = int(player_state.load_player(self.TEMP_UID)["currencies"].get("200000009", 0))
        self.assertGreater(exp_after1, exp_b4)
        self._call(10292, {"type": 3, "partner": "p_1001", "cost_partner": ""})
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"].get("200000009", 0)), exp_after1)

        self.assertEqual(self._find_pkt(self._call(10235, {"skill_ids": [301900105, 301900106]}), 30235)["suc"], 1)
        self.assertEqual(self._find_pkt(self._call(10236, {"msg": 1}), 30236)["skill_ids"], [301900105, 301900106])

    def test_17_round12_poten_training_formation_and_comments(self) -> None:
        # 1. Non-empty default comment_list on 10217
        res_cmt = self._find_pkt(self._call(10217, {"cid": 12010812}), 30217)
        self.assertGreater(len(res_cmt["comment_list"]), 0)

        # 2. Poten lock/onekey/up_lv/fatality_upstar & power scaling
        st0 = player_state.load_player(self.TEMP_UID)
        st0["bag"].extend(
            [
                {"uid": "pot_r12_main", "cid": 215010101, "type": 6, "count": 1, "level": 1, "mythLv": 1, "star": 0},
                {"uid": "pot_r12_lock", "cid": 215010101, "type": 6, "count": 1, "is_lock": 1},
                {"uid": "pot_r12_fod", "cid": 215010101, "type": 6, "count": 1, "is_lock": 0},
                {"uid": "pot_r12_fod2", "cid": 215010101, "type": 6, "count": 1, "is_lock": 0},
                {"uid": "train_r12_it", "cid": 201000017, "type": 1, "count": 1, "props": [{"key": "1001", "value": 300}]},
                {"uid": "blood_r12_lock", "cid": 201000020, "type": 1, "count": 1, "is_lock": 1},
            ]
        )
        player_state.save_player(self.TEMP_UID, st0)

        self.assertEqual(self._find_pkt(self._call(10277, {"uid": "missing_poten_uid", "type": 1}), 50022)["success"], 0)
        self.assertEqual(self._find_pkt(self._call(10277, {"uid": "pot_r12_lock", "type": 1}), 50022)["success"], 1)

        # 10282 equips pot_r12_main in slot 2 and skips locked pot_r12_lock in slot 3
        pkts_ok2 = self._call(10282, {"uid": "p_1001", "type": 1, "fatality_list": "2#pot_r12_main_3#pot_r12_lock"})
        self.assertLess(
            max(i for i, (k, _, _) in enumerate(pkts_ok2) if k == "PUSH"),
            min(i for i, (k, m, _) in enumerate(pkts_ok2) if k == "SEND" and m == 30274),
        )
        slots_2 = self._find_pkt(pkts_ok2, 30274)["poten"]
        self.assertEqual(slots_2[1], "pot_r12_main")
        self.assertNotEqual(slots_2[2], "pot_r12_lock")

        p_b4_pot = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        # Locked fodder rejected by 10278 and 10284
        self.assertEqual(self._find_pkt(self._call(10278, {"uid": "pot_r12_main", "potens": ["pot_r12_lock"]}), 30278)["suc"], 0)
        self.assertEqual(self._find_pkt(self._call(10284, {"uid": "pot_r12_main", "item_list": ["pot_r12_lock"]}), 30284)["success"], 0)
        # Valid upgrade & star-up increase equipped power
        self.assertEqual(self._find_pkt(self._call(10278, {"uid": "pot_r12_main", "potens": ["pot_r12_fod"]}), 30278)["suc"], 1)
        p_after_lv = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_lv, p_b4_pot)
        self.assertEqual(self._find_pkt(self._call(10284, {"uid": "pot_r12_main", "item_list": ["pot_r12_fod2"]}), 30284)["success"], 1)
        p_after_st = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_st, p_after_lv)

        # 3. 10256 item_uid consumption + training_props sync & 10291 lock guard & 19408 dynamic attr
        self.assertEqual(self._find_pkt(self._call(10256, {"partner_uid": "p_1001", "item_uid": "train_r12_it"}), 30256)["suc"], 1)
        st_tr = player_state.load_player(self.TEMP_UID)
        p1_tr = next(p for p in st_tr["partners"] if p["uid"] == "p_1001")
        self.assertGreater(p1_tr["power"], p_after_st)
        self.assertTrue(any(e["key"] == "1001" and int(e["value"]) >= 300 for e in p1_tr.get("training_props", [])))
        self.assertEqual(self._find_pkt(self._call(10291, {"equips": ["blood_r12_lock"]}), 50022)["success"], 0)
        r_19408 = self._find_pkt(self._call(19408, {"uid": "p_1001", "level": 5}), 39408)
        self.assertEqual(r_19408["attr"], "1001#1000_1002#100")

        # 4. 20101..20104 formation push-before-send, power linkage & anti-duplicate break
        p_b4_fm = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        pkts_fm_up = self._call(20101, {"type": 2, "id": 1, "num": 1})
        self.assertLess(
            max(i for i, (k, _, _) in enumerate(pkts_fm_up) if k == "PUSH"),
            min(i for i, (k, m, _) in enumerate(pkts_fm_up) if k == "SEND" and m == 40101),
        )
        p_after_fm = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_after_fm, p_b4_fm)

        pkts_fm_t = self._call(20102, {"team": "1#0#0#0#0", "type": 1})
        self._find_pkt(pkts_fm_t, 50004)
        pkts_fm_f = self._call(20103, {"uid": "p_1001", "skill": 301900101})
        self._find_pkt(pkts_fm_f, 50004)

        pkts_brk1 = self._call(20104, {"id": 1})
        self.assertLess(
            max(i for i, (k, _, _) in enumerate(pkts_brk1) if k == "PUSH"),
            min(i for i, (k, m, _) in enumerate(pkts_brk1) if k == "SEND" and m == 40101),
        )
        # Second break on reset lv=1, star=1, stage=0 rejected
        self.assertEqual(self._find_pkt(self._call(20104, {"id": 1}), 50022)["success"], 0)

    def test_18_round13_assist_carskill_god_and_reset_guards(self) -> None:
        # 1. Partner Assist (10286): quality-scaled power + op_type=3 refund + anti-duplicate reset
        st0 = player_state.load_player(self.TEMP_UID)
        st0["partners"].extend(
            [
                {"uid": "p_r13_as_lo", "cid": 12010404, "level": 1, "star": 0, "qual": 4, "is_team": 0, "power": 100, "props": []},
                {"uid": "p_r13_as_hi", "cid": 12010212, "level": 60, "star": 5, "qual": 12, "is_team": 0, "power": 500, "props": []},
            ]
        )
        st0["bag"].extend(
            [
                {"uid": "god_r13_lock", "cid": 206112100, "type": 2, "count": 1, "is_lock": 1},
                {"uid": "fat_r13_base", "cid": 300001, "type": 4, "count": 1, "level": 1, "mythLv": 1, "star": 0},
                {"uid": "fat_r13_up", "cid": 300001, "type": 4, "count": 1, "level": 3, "mythLv": 3, "star": 2},
            ]
        )
        player_state.save_player(self.TEMP_UID, st0)

        self._call(10286, {"type": 1, "infos": [{"key": "mID", "value": "p_1001"}, {"key": "uID", "value": "p_r13_as_lo"}]})
        p_as_lo = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self._call(10286, {"type": 1, "infos": [{"key": "mID", "value": "p_1001"}, {"key": "uID", "value": "p_r13_as_hi"}]})
        p_as_hi = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_1001")["power"]
        self.assertGreater(p_as_hi, p_as_lo)

        self._call(10286, {"type": 2, "infos": [{"key": "mID", "value": "p_1001"}]})
        gold_b4_reset = int(player_state.load_player(self.TEMP_UID)["currencies"].get("200000002", 0))
        pkts_as3 = self._call(10286, {"type": 3, "infos": [{"key": "mID", "value": "p_1001"}]})
        self._find_pkt(pkts_as3, 50006)
        self.assertLess(
            max(i for i, (k, _, _) in enumerate(pkts_as3) if k == "PUSH"),
            min(i for i, (k, m, _) in enumerate(pkts_as3) if k == "SEND" and m == 30286),
        )
        self.assertGreater(int(player_state.load_player(self.TEMP_UID)["currencies"].get("200000002", 0)), gold_b4_reset)
        # Repeat type=3 at assist_lv=1 rejected
        self.assertEqual(self._find_pkt(self._call(10286, {"type": 3, "infos": [{"key": "mID", "value": "p_1001"}]}), 30286)["msg"], 0)
        self._call(10286, {"type": 0, "infos": [{"key": "mID", "value": "p_1001"}]})

        # 2. Car skill deduplication & push-before-send (10235)
        pkts_cs = self._call(10235, {"skill_ids": [301900105, 301900105, 301900106]})
        self.assertEqual(self._find_pkt(pkts_cs, 30235)["skill_ids"], [301900105, 301900106])
        self.assertLess(
            max(i for i, (k, _, _) in enumerate(pkts_cs) if k == "PUSH"),
            min(i for i, (k, m, _) in enumerate(pkts_cs) if k == "SEND" and m == 30235),
        )

        # 3. God equip lock guard (10264) & Rebirth/Reset guards (10263, 10285, 10288)
        self.assertEqual(self._find_pkt(self._call(10264, {"uid": "p_1001", "euid": "god_r13_lock", "index": 1}), 50022)["success"], 0)
        self.assertEqual(self._find_pkt(self._call(10263, {"type": 2, "id": "missing_id"}), 30263)["infos"], "")
        self.assertEqual(self._find_pkt(self._call(10263, {"type": 2, "id": "p_1002"}), 30263)["infos"], "200000002#10000")
        self.assertEqual(self._find_pkt(self._call(10263, {"type": 2, "id": "p_1002"}), 30263)["infos"], "")

        self.assertEqual(self._find_pkt(self._call(10285, {"uid": "fat_r13_base"}), 50022)["success"], 0)
        self.assertEqual(self._find_pkt(self._call(10285, {"uid": "fat_r13_up"}), 50022)["success"], 1)
        self.assertEqual(self._find_pkt(self._call(10285, {"uid": "fat_r13_up"}), 50022)["success"], 0)

        self._call(10288, {"type": 2, "uid": "p_1001"})
        pkts_tb_empty = self._call(10288, {"type": 2, "uid": "p_1001"})
        self.assertEqual([k for k, _m, _d in pkts_tb_empty], ["SEND"])

    def test_19_round14_talent_recast_wish_and_guizhen_guards(self) -> None:
        # 1. Talent fodder guards (10226 / 10227) & slot lock / series switch (10228)
        st0 = player_state.load_player(self.TEMP_UID)
        st0["partners"].extend(
            [
                {"uid": "p_r14_main", "cid": 12010212, "level": 50, "star": 5, "qual": 12, "is_team": 0, "power": 500, "props": []},
                {"uid": "p_r14_lock", "cid": 12010105, "level": 1, "star": 0, "qual": 5, "is_team": 0, "is_lock": 1, "power": 100, "props": []},
            ]
        )
        player_state.add_item(st0, 201000015, count=1000)
        team_uid = next(p["uid"] for p in st0["partners"] if int(p.get("is_team", 0) or 0) != 0)
        player_state.save_player(self.TEMP_UID, st0)

        stones_b4 = sum(int(it.get("count", 0)) for it in player_state.load_player(self.TEMP_UID)["bag"] if int(it.get("cid", 0)) == 201000015)
        pkts_tu_bad = self._call(10227, {"type": 1, "index": 0, "id": 1, "uid": "p_r14_main", "uids": [team_uid]})
        self.assertEqual([k for k, _m, _d in pkts_tu_bad], ["SEND"])
        stones_after_bad = sum(int(it.get("count", 0)) for it in player_state.load_player(self.TEMP_UID)["bag"] if int(it.get("cid", 0)) == 201000015)
        self.assertEqual(stones_after_bad, stones_b4)

        self._call(10227, {"type": 1, "index": 0, "id": 1, "uid": "p_r14_main", "uids": []})
        pkts_ts_bad = self._call(10226, {"type": 2, "uid": "p_r14_main", "material_uids": ["p_r14_lock"]})
        self.assertEqual([k for k, _m, _d in pkts_ts_bad], ["SEND"])
        self.assertEqual(self._find_pkt(pkts_ts_bad, 30226)["star"], 1)

        # Locked slot 3 cannot be changed before unlock; slot 1 works and series switch refreshes unlocked slots
        pkts_tc_locked = self._call(10228, {"type": 1, "index": 3, "id": 11112, "uid": "p_r14_main"})
        self.assertEqual([k for k, _m, _d in pkts_tc_locked], ["SEND"])
        self._call(10226, {"type": 2, "uid": "p_r14_main", "material_uids": []})
        pkts_tc_series = self._call(10228, {"type": 1, "index": 0, "id": 2, "uid": "p_r14_main"})
        res_tc_s = self._find_pkt(pkts_tc_series, 30226)
        self.assertEqual(res_tc_s["series"], 2)
        self.assertGreater(res_tc_s["skills"][1], 0)

        # 2. Car recast (10222) no-pending type=3 skips redundant PUSH & wish skill support
        car_uid = next((str(it["uid"]) for it in player_state.load_player(self.TEMP_UID)["bag"] if str(it.get("cid", "")).startswith("207")), "")
        if car_uid:
            pkts_c3_empty = self._call(10222, {"type": 3, "uid": car_uid})
            self.assertEqual([k for k, _m, _d in pkts_c3_empty], ["SEND"])

        # 3. 10292 cross-day day_exp reset & unknown partner guard
        self.assertEqual(self._find_pkt(self._call(10292, {"type": 1, "partner": "nonexistent_p", "cost_partner": "p_r14_lock"}), 30292)["add_exp"], 0)
        st_gz = player_state.load_player(self.TEMP_UID)
        st_gz.setdefault("partner_guizhen", {})["p_r14_main"] = {"total_exp": 200, "day_exp": 100, "day": "2020-01-01"}
        player_state.save_player(self.TEMP_UID, st_gz)
        r_gz = self._find_pkt(self._call(10292, {"type": 0, "partner": "p_r14_main", "cost_partner": ""}), 30292)
        self.assertEqual(r_gz["total_exp"], 200)
        self.assertEqual(r_gz["day_exp"], 0)

    def test_20_round15_soul_shenqi_recast_onekey_and_error_paths(self) -> None:
        # 1. Car recast (10222): car_same_id wish skills, 2-skill q5 roll, type=4 lucky, type=5 cancel, failure guards
        st = player_state.load_player(self.TEMP_UID)
        st["bag"].extend(
            [
                {"uid": "car_r15_q5", "cid": 210015501, "count": 1, "level": 1, "type": 3, "cuid": "", "action": 0, "props": [{"key": "1001", "value": 12000}]},
                {"uid": "car_r15_lock", "cid": 210014401, "count": 1, "level": 1, "type": 3, "cuid": "", "action": 0, "is_lock": 1, "props": [{"key": "1001", "value": 6000}]},
                {"uid": "eq_r15_noncar", "cid": 206115100, "count": 1, "level": 1, "type": 2, "cuid": "", "action": 0},
            ]
        )
        # Ensure insufficient 201000007 initially (only 100 < 1500 needed for 210015501)
        st["bag"] = [it for it in st["bag"] if int(it.get("cid", 0)) != 201000007]
        player_state.add_item(st, 201000007, count=100)
        st["currencies"]["200000002"] = 50000
        player_state.save_player(self.TEMP_UID, st)

        # Save wish skills for 210015500 (car_same_id of 210015501)
        self._call(10240, {"car_same_id": "210015500", "skill_ids": [301900101, 301900102]})
        r_q1 = self._find_pkt(self._call(10222, {"type": 1, "uid": "car_r15_q5"}), 30222)
        self.assertEqual(r_q1["skill_ids"], [301900101, 301900102])

        # Insufficient cost: returns type=1, props=[], 0 recast_num change, 0 currency deducted, 0 PUSH
        pkts_poor = self._call(10222, {"type": 2, "uid": "car_r15_q5"})
        self.assertEqual([k for k, _m, _d in pkts_poor], ["SEND"])
        r_poor = self._find_pkt(pkts_poor, 30222)
        self.assertEqual(r_poor["type"], 1)
        self.assertEqual(r_poor["props"], [])
        self.assertEqual(r_poor["recast_num"], 0)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"]), 50000)

        # Locked car & non-car & unknown UID & unknown type rejected cleanly without PUSH
        for bad_req in [
            {"type": 2, "uid": "car_r15_lock"},
            {"type": 2, "uid": "eq_r15_noncar"},
            {"type": 2, "uid": "missing_car"},
            {"type": 9, "uid": "car_r15_q5"},
        ]:
            pkts_bad = self._call(10222, bad_req)
            self.assertEqual([k for k, _m, _d in pkts_bad], ["SEND"])
            self.assertEqual(self._find_pkt(pkts_bad, 30222)["props"], [])

        # Grant materials -> type=2 rolls 2 skills (len(refit_id)==3) including wish skill, then type=5 cancels cleanly
        player_state.mutate_player(self.TEMP_UID, lambda s: player_state.add_item(s, 201000007, count=5000))
        r_r2 = self._find_pkt(self._call(10222, {"type": 2, "uid": "car_r15_q5"}), 30222)
        self.assertEqual(r_r2["type"], 2)
        self.assertEqual(len(r_r2["skills"]), 2)
        self.assertIn(r_r2["skills"][0], [301900101, 301900102])
        self.assertEqual(r_r2["recast_num"], 1)

        pkts_cancel = self._call(10222, {"type": 5, "uid": "car_r15_q5"})
        self.assertEqual([k for k, _m, _d in pkts_cancel], ["SEND"])
        r_cancel = self._find_pkt(pkts_cancel, 30222)
        self.assertEqual(r_cancel["type"], 5)
        self.assertEqual(r_cancel["props"], [])
        self.assertEqual([k for k, _m, _d in self._call(10222, {"type": 3, "uid": "car_r15_q5"})], ["SEND"])

        # type=4 lucky recast + type=3 confirm persists skills onto bag item
        import config_loader as _cl
        _luck_item = ((_cl.get_table("carCurrencyConfig").get("refit_luck") or {}).get("luck_item")) or []
        if isinstance(_luck_item, (list, tuple)) and len(_luck_item) >= 2:
            player_state.mutate_player(self.TEMP_UID, lambda s: player_state.add_item(s, int(_luck_item[0]), count=max(5, int(_luck_item[1]))))
        r_r4 = self._find_pkt(self._call(10222, {"type": 4, "uid": "car_r15_q5"}), 30222)
        self.assertEqual(r_r4["type"], 4)
        self.assertEqual(len(r_r4["skills"]), 2)
        r_r3 = self._find_pkt(self._call(10222, {"type": 3, "uid": "car_r15_q5"}), 30222)
        self.assertEqual(r_r3["type"], 3)
        self.assertEqual(r_r3["props"], [])
        self.assertEqual(r_r3["skills"], [])
        saved_car = next(it for it in player_state.load_player(self.TEMP_UID)["bag"] if it.get("uid") == "car_r15_q5")
        self.assertEqual(saved_car["skills"], r_r4["skills"])

        # 2. One-key star (10269): multi-step chain (12010205 -> 12010207) + full failure guards
        st2 = player_state.load_player(self.TEMP_UID)
        st2["partners"].extend(
            [
                {"uid": "p_r15_evo", "cid": 12010205, "level": 1, "star": 0, "qual": 5, "is_team": 0, "is_lock": 0, "power": 100, "props": []},
                {"uid": "p_r15_f1", "cid": 12010205, "level": 1, "star": 0, "qual": 5, "is_team": 0, "is_lock": 0, "power": 100, "props": []},
                {"uid": "p_r15_f2", "cid": 12010205, "level": 1, "star": 0, "qual": 5, "is_team": 0, "is_lock": 0, "power": 100, "props": []},
            ]
        )
        # Clear 201000002 stones so multi-step (needs 500) fails first, test self/dup/unreachable guards
        st2["bag"] = [it for it in st2["bag"] if int(it.get("cid", 0)) != 201000002]
        player_state.add_item(st2, 201000002, count=100)
        player_state.save_player(self.TEMP_UID, st2)

        for bad_star in [
            {"puid": "p_r15_evo", "cid": 12010206, "uids": ["p_r15_evo"]},  # self-fodder
            {"puid": "p_r15_evo", "cid": 12010206, "uids": ["p_r15_f1", "p_r15_f1"]},  # duplicate fodder
            {"puid": "p_r15_evo", "cid": 12010106, "uids": ["p_r15_f1"]},  # wrong same_id / unreachable
            {"puid": "p_r15_evo", "cid": 12010207, "uids": ["p_r15_f1", "p_r15_f2"]},  # insufficient stones for step2
        ]:
            pkts_bs = self._call(10269, bad_star)
            self.assertEqual([k for k, _m, _d in pkts_bs], ["SEND"])
            self.assertEqual(self._find_pkt(pkts_bs, 30216)["success"], 0)
        self.assertIsNotNone(next((p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == "p_r15_f1"), None))

        player_state.mutate_player(self.TEMP_UID, lambda s: player_state.add_item(s, 201000002, count=1000))
        pkts_ms = self._call(10269, {"puid": "p_r15_evo", "cid": 12010207, "uids": ["p_r15_f1", "p_r15_f2"]})
        self.assertEqual(self._find_pkt(pkts_ms, 30216)["success"], 1)
        st_ms = player_state.load_player(self.TEMP_UID)
        self.assertEqual(next(p["cid"] for p in st_ms["partners"] if p["uid"] == "p_r15_evo"), 12010207)
        stones_left = sum(int(it.get("count", 0)) for it in st_ms["bag"] if int(it.get("cid", 0)) == 201000002)
        self.assertEqual(stones_left, 600)

        # 3. Talent (10226/10227) duplicate/bounds guards + Soul/Shenqi/Hunqi/God-equip attributes in 10202
        player_state.mutate_player(self.TEMP_UID, lambda s: player_state.add_item(s, 201000015, count=500))
        st_b4_t = player_state.load_player(self.TEMP_UID)
        st_b4_t["partners"].append({"uid": "p_r15_tfod", "cid": 12010105, "level": 1, "star": 0, "qual": 5, "is_team": 0, "is_lock": 0, "power": 100, "props": []})
        player_state.save_player(self.TEMP_UID, st_b4_t)
        self.assertEqual([k for k, _m, _d in self._call(10227, {"type": 1, "index": 0, "id": 1, "uid": "p_r15_evo", "uids": ["p_r15_tfod", "p_r15_tfod"]})], ["SEND"])
        self.assertEqual([k for k, _m, _d in self._call(10227, {"type": 1, "index": 99, "id": 1, "uid": "p_r15_evo", "uids": []})], ["SEND"])
        self._call(10227, {"type": 1, "index": 0, "id": 1, "uid": "p_r15_evo", "uids": []})
        self.assertEqual([k for k, _m, _d in self._call(10227, {"type": 1, "index": 0, "id": 2, "uid": "p_r15_evo", "uids": []})], ["SEND"])
        self.assertEqual([k for k, _m, _d in self._call(10226, {"type": 2, "uid": "p_r15_evo", "material_uids": ["p_r15_tfod", "p_r15_tfod"]})], ["SEND"])

        base_combat = self._find_pkt(self._call(10202, {"uid": "p_1001"}), 30202)["combat"]
        def _boost_linked_systems(s: dict[str, Any]) -> None:
            s.setdefault("shenqi", {})["stars"] = {"1": 3}
            s["shenqi"]["tf_levels"] = {"1": 2}
            s["shenqi"]["team"] = {"1": [1, 0, 0]}
            s.setdefault("soul", {})["team_str"] = "1001#1002"
            s.setdefault("holy_beast", {})["skills"] = {"1": 5001}
        player_state.mutate_player(self.TEMP_UID, _boost_linked_systems)
        self._call(10258, {"uid": "p_1001"})
        boosted_combat = self._find_pkt(self._call(10202, {"uid": "p_1001"}), 30202)["combat"]
        self.assertGreater(boosted_combat, base_combat)

        # 4. All failure paths across partner_handlers return valid packets with zero dirty PUSH
        for bad_mid, bad_req in [
            (10209, {"uid": "bad_p", "euid": "bad_e", "index": 1}),
            (10210, {"uid": "bad_p", "euid": "bad_e", "index": 1}),
            (10212, {"uid": "bad_p", "cuid": "bad_c", "index": 1}),
            (10213, {"uid": "bad_p", "cuid": "bad_c", "index": 1}),
            (10225, {"uid": "p_1001", "type": 2, "index": 1, "cid": 0, "num": 0}),
            (10203, {"uid": "bad_p", "type": 2}),
            (10275, {"uid": "bad_p", "euid": "bad_e", "index": 1}),
            (10276, {"uid": "bad_p", "euid": "bad_e", "index": 1}),
            (10278, {"uid": "car_r15_q5", "potens": ["car_r15_lock"], "items": []}),
            (10282, {"uid": "bad_p", "type": 1, "fatality_list": "1#missing"}),
            (10229, {"old_uid": "car_r15_q5", "add_uid": "car_r15_q5", "sel_num": 1}),
            (10230, {"uid": "bad_c", "type_num": 2}),
            (10231, {"uid": "bad_e", "type": 2}),
            (10257, {"uid": "bad_p", "costuids": []}),
            (10266, {"uid": "p_1001", "cid": 99999999}),
            (10267, {"uid": "bad_p", "lv": 1}),
            (10261, {"type": 1, "uid": "p_1001", "infos": "1_1_0", "addId": "nonexistent_fodder"}),
            (10284, {"uid": "car_r15_q5", "item_list": ["eq_r15_noncar", "eq_r15_noncar"]}),
            (10242, {"uid": "bad_p", "skinid": 1010504, "colorid": 0}),
            (19204, {"uid": "bad_p", "hx_id": 1}),
            (19206, {"uid": "bad_p", "fetter": 1, "key": "1"}),
            (19402, {"uid": "bad_p", "cost_partners": [], "type": 1}),
            (19404, {"uid": "bad_p", "cost_partners": []}),
            (19406, {"uid": "bad_p", "key": 1, "type": 1, "id": 1, "stage": 1}),
            (19408, {"uid": "bad_p", "level": 2}),
            (20103, {"uid": "bad_p", "skill": 1}),
        ]:
            pkts_err = self._call(bad_mid, bad_req)
            self.assertGreater(len(pkts_err), 0, f"Empty packets for {bad_mid}")
            self.assertTrue(all(k == "SEND" for k, _m, _d in pkts_err), f"Unexpected PUSH on failure {bad_mid}: {pkts_err}")

    def test_21_round16_natal_benming_formation_car_client_contracts(self) -> None:
        # 1. CAR_RECAST_WINDOW (10222): initial type=1 without pending returns props=[]/skills=[] so UI shows "重铸" not "取消"
        st = player_state.load_player(self.TEMP_UID)
        car_uid = next(str(it["uid"]) for it in st["bag"] if int(it.get("type", 0)) == 3)
        r_init = self._find_pkt(self._call(10222, {"type": 1, "uid": car_uid}), 30222)
        self.assertEqual(r_init["type"], 1)
        self.assertEqual(r_init["props"], [])
        self.assertEqual(r_init["skills"], [])

        # 2. Natal (19201/19205/19207): nonexistent link rejected, 19205/19207 resolve same_id cleanly
        pkts_bad_link = self._call(19201, {"natal_id": "nonexistent", "partner_uid": "nonexistent", "position": "1", "uid": "nonexistent"})
        self.assertEqual([k for k, _m, _d in pkts_bad_link], ["SEND"])
        self.assertEqual(self._find_pkt(pkts_bad_link, 39201)["success"], 0)

        r_jb_init = self._find_pkt(self._call(19205, {"uid": "p_1001"}), 39205)
        self.assertGreater(len(r_jb_init["infos"]), 0)
        self.assertIn("#", r_jb_init["infos"][0]["fetter"][0]["value"])

        # 3. BenMing (19405/19406/19409): initial idx=-1, select/switch id=0..2 preserves idx & eff=1, 19409 guards unknown uid
        r_bt0 = self._find_pkt(self._call(19405, {"uid": "p_1001"}), 39405)
        self.assertEqual(r_bt0["infos"], "1#1#1#-1#0_2#0#1#-1#0_3#0#1#-1#0")

        pkts_bt1 = self._call(19406, {"uid": "p_1001", "key": 1, "type": 1, "id": 0, "stage": 1})
        r_bt1 = self._find_pkt(pkts_bt1, 39405)
        self.assertIn("1#1#1#0#1", r_bt1["infos"])

        pkts_bt2 = self._call(19406, {"uid": "p_1001", "key": 1, "type": 2, "id": 2, "stage": 1})
        r_bt2 = self._find_pkt(pkts_bt2, 39405)
        self.assertIn("1#1#1#2#1", r_bt2["infos"])

        pkts_st_bad = self._call(19409, {"type": 1, "uid": "nonexistent_p"})
        self.assertEqual([k for k, _m, _d in pkts_st_bad], ["SEND"])

        # 4. Formation (20102): team 1 defaults to 1#0#0#0#0, unassigned team 2 defaults to 0#0#0#0#0
        r_fm1 = self._find_pkt(self._call(20102, {"team": "", "type": 1}), 40102)
        self.assertEqual(r_fm1["team"], "1#0#0#0#0")
        r_fm2 = self._find_pkt(self._call(20102, {"team": "", "type": 2}), 40102)
        self.assertEqual(r_fm2["team"], "0#0#0#0#0")

    def test_22_round17_formation_and_natal_link_flows(self) -> None:
        # 1. Formation (20101): query all, stage->star progression on type=3, invalid type=99 guard, 20102 validation
        r_fq = self._find_pkt(self._call(20101, {"type": 0, "id": 0, "num": 1, "add": ""}), 40101)
        self.assertGreaterEqual(len(r_fq["infos"]), 2)
        self.assertEqual(r_fq["infos"][0]["id"], 1)

        # Stage advances 0..9 then star advances 1->2 with stage reset to 0
        for expected_stage in range(1, 10):
            r_st = self._find_pkt(self._call(20101, {"type": 3, "id": 1, "num": 1, "add": ""}), 40101)
            self.assertEqual(r_st["infos"][0]["stage"], expected_stage)
            self.assertEqual(r_st["infos"][0]["star"], 1)
        r_star = self._find_pkt(self._call(20101, {"type": 3, "id": 1, "num": 1, "add": ""}), 40101)
        self.assertEqual(r_star["infos"][0]["stage"], 0)
        self.assertEqual(r_star["infos"][0]["star"], 2)

        # Invalid op_type rejected cleanly
        pkts_bad_op = self._call(20101, {"type": 9, "id": 1, "num": 1, "add": ""})
        self.assertEqual([k for k, _m, _d in pkts_bad_op], ["SEND"])
        self.assertEqual(self._find_pkt(pkts_bad_op, 50022)["success"], 0)

        # 20102 invalid formation ID rejected, unequip "0#0#0" clears is_team without error
        pkts_bad_ft = self._call(20102, {"team": "999999#p_1001", "type": 1, "change_team": "1"})
        self.assertEqual([k for k, _m, _d in pkts_bad_ft], ["SEND"])
        self.assertEqual(self._find_pkt(pkts_bad_ft, 40102)["suc"], 0)

        r_uneq = self._find_pkt(self._call(20102, {"team": "0#0#0", "type": 1, "change_team": "1"}), 40102)
        self.assertEqual(r_uneq["suc"], 1)
        self.assertEqual(r_uneq["team"], "0#0#0")

        # 2. NatalLinkWindow real UI activation flow (19201 with natal_id=CID, partner_uid=ordinary_uid, uid="")
        st = player_state.load_player(self.TEMP_UID)
        natal_cid = next(
            (int(k) for k, v in config_loader.get_table("partnerConfig").items() if str(k).isdigit() and str(k).startswith("1205")),
            12010205,
        )
        pkts_nl = self._call(19201, {"natal_id": str(natal_cid), "partner_uid": "p_1001", "position": "1", "uid": ""})
        self._find_pkt(pkts_nl, 50004)
        r_nl = self._find_pkt(pkts_nl, 39201)
        self.assertEqual(r_nl["success"], 1)
        new_natal_uid = r_nl["uid"]
        self.assertTrue(bool(new_natal_uid))
        st_after = player_state.load_player(self.TEMP_UID)
        p_natal = next(p for p in st_after["partners"] if p["uid"] == new_natal_uid)
        p_ord = next(p for p in st_after["partners"] if p["uid"] == "p_1001")
        self.assertEqual(p_natal["link_id"], "p_1001")
        self.assertEqual(p_ord["link_id"], new_natal_uid)

        # Unlink clears reciprocal link_id and double unlink returns 0 awards without PUSH
        pkts_nu = self._call(19202, {"type": 2, "uid": new_natal_uid})
        self._find_pkt(pkts_nu, 50006)
        st_un = player_state.load_player(self.TEMP_UID)
        self.assertEqual(next(p for p in st_un["partners"] if p["uid"] == new_natal_uid)["link_id"], "-1")
        self.assertEqual(next(p for p in st_un["partners"] if p["uid"] == "p_1001")["link_id"], "-1")
        pkts_nu2 = self._call(19202, {"type": 2, "uid": new_natal_uid})
        self.assertEqual([k for k, _m, _d in pkts_nu2], ["SEND"])

    def test_22_round9_partner_rebirth_tujian_formation_team_guards(self) -> None:
        # 1. Deployed & locked partners cannot be sacrificed (10701 type=4), reborn (10703 type=3), rolled back (10703 type=4), or swapped (10704)
        def _seed(st: dict[str, Any]) -> None:
            st["currencies"]["200000002"] = 500_000
            st["currencies"]["200000003"] = 50_000
            p_sub = player_state.add_partner(st, 12010105, level=10, star=0)
            p_lock = player_state.add_partner(st, 12010105, level=10, star=0)
            p_lock["is_lock"] = 1
            p_free = player_state.add_partner(st, 12010404, level=1, star=0)
            st.setdefault("teams", {})["5"] = {
                "team_id": 5,
                "form_id": 1,
                "form_list": [{"key": "2", "value": p_sub["uid"]}],
                "combat": 100,
                "jialiid": 0,
            }
            st["_r9_a"] = {"sub": p_sub["uid"], "lock": p_lock["uid"], "free": p_free["uid"]}

        ids = player_state.mutate_player(self.TEMP_UID, _seed)["_r9_a"]
        for prot_uid in ("p_1001", ids["sub"], ids["lock"]):
            self.assertEqual(self._find_pkt(self._call(10701, {"type": 4, "uid_list": [prot_uid], "impress": ""}), 30701)["cid_list"], [])
            self.assertEqual(self._find_pkt(self._call(10703, {"type": 3, "id": prot_uid}), 50022)["success"], 0)
            self.assertEqual(self._find_pkt(self._call(10703, {"type": 4, "id": prot_uid}), 50022)["success"], 0)
            self.assertEqual(self._find_pkt(self._call(10704, {"source": prot_uid, "material": [], "target": 12020205}), 30704)["success"], 0)
        # 5-star non-deployed partner rollback rejected & cross-quality swap rejected
        player_state.mutate_player(self.TEMP_UID, lambda st: next(p for p in st["partners"] if p["uid"] == ids["lock"]).__setitem__("is_lock", 0))
        self.assertEqual(self._find_pkt(self._call(10703, {"type": 4, "id": ids["lock"]}), 50022)["success"], 0)
        self.assertEqual(self._find_pkt(self._call(10704, {"source": ids["lock"], "material": [], "target": 12010212}), 30704)["success"], 0)
        # Sacrificing free partner cleans up all auxiliary maps (including god_equips/training/temper/skins & assist_id)
        def _seed_p16(st: dict[str, Any]) -> None:
            st.setdefault("partner_talents", {})[ids["free"]] = {"series": 1, "level": 1}
            st.setdefault("partner_god_equips", {})[ids["free"]] = {"1": "eq_r9_1"}
            st.setdefault("partner_training", {})[ids["free"]] = {"attrs": {}}
            st.setdefault("partner_temper", {})[ids["free"]] = {"slots": []}
            st.setdefault("partner_skins", {})[ids["free"]] = ["1010504"]
            p1 = next(p for p in st["partners"] if p["uid"] == "p_1001")
            p1["assist_id"] = ids["free"]
            p1["assist_state"] = 1
            st.setdefault("partner_assists", {})["p_1001"] = {"u_uid": ids["free"], "lv": 1}

        player_state.mutate_player(self.TEMP_UID, _seed_p16)
        r_sac = self._find_pkt(self._call(10701, {"type": 4, "uid_list": [ids["free"]], "impress": ""}), 30701)
        self.assertGreater(len(r_sac["cid_list"]), 0)
        st_post = player_state.load_player(self.TEMP_UID)
        for pmap_k in ("partner_talents", "partner_god_equips", "partner_training", "partner_temper", "partner_skins"):
            self.assertNotIn(ids["free"], st_post.get(pmap_k, {}))
        p1_post = next(p for p in st_post["partners"] if p["uid"] == "p_1001")
        self.assertEqual(p1_post.get("assist_id", ""), "")
        self.assertEqual(int(p1_post.get("assist_state", 0) or 0), 0)
        self.assertNotIn("p_1001", st_post.get("partner_assists", {}))

        # P2-4: Sub-team deployed partner cannot be consumed as star-up fodder (10269 & 10216)
        r_10269_sub = self._find_pkt(self._call(10269, {"puid": ids["lock"], "cid": 12010106, "uids": [ids["sub"]]}), 30216)
        self.assertEqual(r_10269_sub["success"], 0)
        r_10216_sub = self._find_pkt(self._call(10216, {"uid": ids["lock"], "cid": 12010106, "uid_list": [ids["sub"]]}), 30216)
        self.assertEqual(r_10216_sub["success"], 0)
        self.assertIsNotNone(next((p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == ids["sub"]), None))

        # 2. Brood Tujian 10280 rejects non-partnerConfig CID (anti free-diamond farm)
        jade0 = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"])
        self._call(10281, {"msg": 1})
        jade1 = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"])
        self._call(10280, {"cid": 99999999})
        r_bt_bad = self._find_pkt(self._call(10281, {"msg": 1}), 30281)
        self.assertEqual(r_bt_bad["state"], "0")
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"]), jade1)
        self.assertGreaterEqual(jade1, jade0)

        # 3. Formation break 20104: activation fee not refunded, upgrade cost exact refund, legacy lv5->lv6 preserves baseline
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st["currencies"].__setitem__("200000002", 100_000),
                player_state.add_item(st, 201000017, count=30),
                st.setdefault("formation", {"formations": [], "teams": {}, "feijie": {}})["formations"].clear(),
            ),
        )
        orbs_before = sum(int(it.get("count", it.get("num", 0))) for it in player_state.load_player(self.TEMP_UID)["bag"] if int(it.get("cid", 0)) == 201000017)
        ls_before = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"])
        self._call(20101, {"type": 1, "id": 1, "num": 1})  # activation (-5 orbs, non-refundable)
        self._call(20101, {"type": 2, "id": 1, "num": 1})  # upgrade lv2 (-2 orbs, refundable)
        self._call(20104, {"id": 1})                      # refunds +2 orbs only
        orbs_after = sum(int(it.get("count", it.get("num", 0))) for it in player_state.load_player(self.TEMP_UID)["bag"] if int(it.get("cid", 0)) == 201000017)
        ls_after = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"])
        self.assertEqual(orbs_after, orbs_before - 5)
        self.assertEqual(ls_after, ls_before)

        # Legacy formation lv=5 (no spent ledger) upgraded to lv=6 then broken refunds baseline 4*500 lingshi + lv6 2 orbs
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st["formation"]["formations"].__setitem__(
                0, {"id": 1, "lv": 5, "star": 1, "exp": 0, "is_team": 0, "stage": 0, "activation": 1}
            ),
        )
        orbs_leg0 = sum(int(it.get("count", it.get("num", 0))) for it in player_state.load_player(self.TEMP_UID)["bag"] if int(it.get("cid", 0)) == 201000017)
        ls_leg0 = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"])
        self._call(20101, {"type": 2, "id": 1, "num": 1})
        self._call(20104, {"id": 1})
        orbs_leg1 = sum(int(it.get("count", it.get("num", 0))) for it in player_state.load_player(self.TEMP_UID)["bag"] if int(it.get("cid", 0)) == 201000017)
        ls_leg1 = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"])
        self.assertEqual(orbs_leg1, orbs_leg0)
        self.assertEqual(ls_leg1, ls_leg0 + 2000)

        # 4. Skin change 10224 rejects skin_id=0; team update 10402 rejects team_id=0 and pushes 50004
        self.assertEqual(self._find_pkt(self._call(10224, {"uid": "p_1001", "skin_id": 0, "suid": "", "params": "0"}), 30224)["success"], 0)
        player_state.update_team(self.TEMP_UID, team_id=0, form_id=1, form_list=[])
        self.assertNotIn("0", player_state.load_player(self.TEMP_UID).get("teams", {}))
        pkts_tc = self._call(
            10402,
            {
                "team": 1,
                "form_list": {"form_id": 1, "form_list": [{"key": "2", "value": "p_1001"}], "jialiid": 0},
            },
        )
        self._find_pkt(pkts_tc, 50004)

    def test_r10_domain_b_high_tier_partner_guards(self) -> None:
        # 1. Non-owned / nonexistent p_uid must be rejected cleanly by temper (10261), guizhen (10292), talent_back (10288)
        pre_p1_temper = dict((player_state.load_player(self.TEMP_UID).get("partner_temper") or {}).get("p_1001") or {})
        pkts_t_bad = self._call(10261, {"type": 1, "infos": "1_1_0", "uid": "nonexistent_999", "addId": "1001"})
        self.assertEqual(self._find_pkt(pkts_t_bad, 50022)["success"], 0)
        self.assertEqual((player_state.load_player(self.TEMP_UID).get("partner_temper") or {}).get("p_1001") or {}, pre_p1_temper)
        self.assertNotIn("nonexistent_999", player_state.load_player(self.TEMP_UID).get("partner_temper") or {})

        # Illegal temper slot index rejected
        pkts_t_slot = self._call(10261, {"type": 1, "infos": "99_99_0", "uid": "p_1001", "addId": "1001"})
        self.assertEqual(self._find_pkt(pkts_t_slot, 50022)["success"], 0)

        # Guizhen 10292 rejects nonexistent p_uid without polluting state
        self._call(10292, {"type": 3, "partner": "nonexistent_999", "cost_partner": ""})
        self.assertNotIn("nonexistent_999", player_state.load_player(self.TEMP_UID).get("partner_guizhen") or {})

        # Talent back 10288 rejects nonexistent p_uid
        r_tb_bad = self._find_pkt(self._call(10288, {"type": 2, "uid": "nonexistent_999"}), 30288)
        self.assertEqual(r_tb_bad["material"], [])

        # 2. Seed items for equip/car/poten/god/fodder tests
        def _seed(st: dict) -> dict:
            eq_it = player_state.add_item(st, 206010101, count=1, item_type=2)
            car_main = player_state.add_item(st, 210010101, count=1, item_type=3)
            car_fod = player_state.add_item(st, 210010101, count=1, item_type=3)
            poten_it = player_state.add_item(st, 215010101, count=1, item_type=6)
            god_it = player_state.add_item(st, 250010101, count=1, item_type=2)
            car_low = player_state.add_item(st, 210010101, count=1, item_type=3)
            mat_it = player_state.add_item(st, 201000002, count=10, item_type=1)
            st.setdefault("car_upgrades", {})[car_main["uid"]] = {"lv": 5, "attrs": {}, "skill_id": 0}
            st["currencies"]["200000002"] = 10000
            st["_r10b"] = {
                "eq": eq_it["uid"],
                "car_main": car_main["uid"],
                "car_fod": car_fod["uid"],
                "car_low": car_low["uid"],
                "poten": poten_it["uid"],
                "god": god_it["uid"],
                "mat": mat_it["uid"],
            }
            return st["_r10b"]

        ids = player_state.mutate_player(self.TEMP_UID, _seed)["_r10b"]

        # 3. Illegal slot indices rejected in equip_up (10209), car_up (10212), poten_up (10275), god_up (10264)
        self._call(10209, {"uid": "p_1001", "euid": ids["eq"], "index": 9})
        self.assertNotIn("9", (player_state.load_player(self.TEMP_UID).get("partner_equips") or {}).get("p_1001") or {})
        # Equipping car into equip slot rejected; equipping material into car slot rejected
        self._call(10209, {"uid": "p_1001", "euid": ids["car_main"], "index": 1})
        self.assertNotEqual(((player_state.load_player(self.TEMP_UID).get("partner_equips") or {}).get("p_1001") or {}).get("1"), ids["car_main"])
        self._call(10212, {"uid": "p_1001", "cuid": ids["mat"], "index": 1})
        self.assertNotIn(ids["mat"], (player_state.load_player(self.TEMP_UID).get("partner_car_slots") or {}).get("p_1001") or [])
        self._call(10212, {"uid": "p_1001", "cuid": ids["car_main"], "index": 5})
        self.assertNotIn(ids["car_main"], (player_state.load_player(self.TEMP_UID).get("partner_car_slots") or {}).get("p_1001") or [])
        self.assertEqual(self._find_pkt(self._call(10264, {"uid": "p_1001", "euid": ids["eq"], "index": 99}), 50022)["success"], 0)
        self._call(10275, {"uid": "p_1001", "euid": ids["poten"], "index": 99})
        self.assertNotIn(ids["poten"], ((player_state.load_player(self.TEMP_UID).get("partner_poten") or {}).get("p_1001") or {}).get("slots") or [])

        # 4. Poten transfer across partners clears old owner slot cleanly (no ghost duplicate)
        self._call(10275, {"uid": "p_1001", "euid": ids["poten"], "index": 1})
        self._call(10275, {"uid": "p_1002", "euid": ids["poten"], "index": 2})
        st_pt = player_state.load_player(self.TEMP_UID)
        self.assertEqual((st_pt["partner_poten"]["p_1001"]["slots"])[0], "")
        self.assertEqual((st_pt["partner_poten"]["p_1002"]["slots"])[1], ids["poten"])

        # 5. Max-level car upgrade (10229) must NOT consume fodder car
        r_cu_max = self._find_pkt(self._call(10229, {"old_uid": ids["car_main"], "add_uid": ids["car_fod"], "sel_uids": []}), 30229)
        self.assertEqual(r_cu_max["suc"], 0)
        self.assertTrue(any(it.get("uid") == ids["car_fod"] for it in player_state.load_player(self.TEMP_UID)["bag"]))

        # 6. Poten up_lv (10278) rejects insufficient item cost without upgrading
        r_plv_fail = self._find_pkt(
            self._call(10278, {"uid": ids["poten"], "potens": [], "items": [{"key": 201000002, "value": 999999}]}),
            30278,
        )
        self.assertEqual(r_plv_fail["suc"], 0)

        # 7. Assist upgrade (10286 type=2) requires active assist + deducts 500 lingshi (closes free-gold exploit)
        self.assertEqual(self._find_pkt(self._call(10286, {"type": 2, "infos": [{"key": "mID", "value": "p_1001"}]}), 30286)["msg"], 0)
        self._call(10286, {"type": 1, "infos": [{"key": "mID", "value": "p_1001"}, {"key": "uID", "value": "p_1002"}]})
        ls_before = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"])
        self.assertEqual(self._find_pkt(self._call(10286, {"type": 2, "infos": [{"key": "mID", "value": "p_1001"}]}), 30286)["msg"], 1)
        ls_after_up = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"])
        self.assertEqual(ls_after_up, ls_before - 500)
        # Refund (type=3) returns exact 500 lingshi -> net 0 profit
        self._call(10286, {"type": 3, "infos": [{"key": "mID", "value": "p_1001"}]})
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"]), ls_before)

        # 8. P1-3: Empty materials rejected in 10278 / 10284 / 10229; 10285 reset yields 0 net-gain lingshi
        self.assertEqual(self._find_pkt(self._call(10278, {"uid": ids["poten"], "potens": [], "items": []}), 30278)["suc"], 0)
        self.assertEqual(self._find_pkt(self._call(10284, {"uid": ids["poten"], "item_list": []}), 30284)["success"], 0)
        self.assertEqual(self._find_pkt(self._call(10229, {"old_uid": ids["car_low"], "add_uid": ""}), 30229)["suc"], 0)
        self.assertEqual(self._find_pkt(self._call(10229, {"old_uid": ids["car_low"], "add_uid": ids["mat"]}), 30229)["suc"], 0)
        ls_b4_fat = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"])
        self.assertEqual(
            self._find_pkt(self._call(10278, {"uid": ids["poten"], "potens": [], "items": [{"key": 200000002, "value": 500}]}), 30278)["suc"],
            1,
        )
        self.assertEqual(self._find_pkt(self._call(10285, {"uid": ids["poten"]}), 50022)["success"], 1)
        self.assertLessEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"]), ls_b4_fat)

        # 9. P1-4: Cross-slot item type exclusivity + locked cross-partner steal guard (10209/10212/10275/10264)
        self._call(10209, {"uid": "p_1001", "euid": ids["mat"], "index": 1})
        self.assertNotEqual(((player_state.load_player(self.TEMP_UID).get("partner_equips") or {}).get("p_1001") or {}).get("1"), ids["mat"])
        self._call(10275, {"uid": "p_1001", "euid": ids["mat"], "index": 1})
        self._call(10275, {"uid": "p_1001", "euid": ids["eq"], "index": 1})
        self.assertNotIn(ids["mat"], ((player_state.load_player(self.TEMP_UID).get("partner_poten") or {}).get("p_1001") or {}).get("slots") or [])
        self.assertNotIn(ids["eq"], ((player_state.load_player(self.TEMP_UID).get("partner_poten") or {}).get("p_1001") or {}).get("slots") or [])
        self.assertEqual(self._find_pkt(self._call(10264, {"uid": "p_1001", "euid": ids["mat"], "index": 1}), 50022)["success"], 0)
        self.assertEqual(self._find_pkt(self._call(10264, {"uid": "p_1001", "euid": ids["eq"], "index": 1}), 50022)["success"], 0)
        self.assertEqual(self._find_pkt(self._call(10264, {"uid": "p_1001", "euid": ids["god"], "index": 1}), 50022)["success"], 1)
        # Lock equip on p_1001 and verify p_1002 cannot steal via 10209/10212/10264
        self._call(10209, {"uid": "p_1001", "euid": ids["eq"], "index": 1})
        self._call(10212, {"uid": "p_1001", "cuid": ids["car_low"], "index": 1})
        def _lock_items(st: dict) -> None:
            for it in st["bag"]:
                if it.get("uid") in (ids["eq"], ids["car_low"], ids["god"]):
                    it["is_lock"] = 1
        player_state.mutate_player(self.TEMP_UID, _lock_items)
        self._call(10209, {"uid": "p_1002", "euid": ids["eq"], "index": 1})
        self.assertEqual((player_state.load_player(self.TEMP_UID).get("partner_equips") or {}).get("p_1001", {}).get("1"), ids["eq"])
        self._call(10212, {"uid": "p_1002", "cuid": ids["car_low"], "index": 1})
        self.assertIn(ids["car_low"], ((player_state.load_player(self.TEMP_UID).get("partner_car_slots") or {}).get("p_1001") or {}).values())
        self.assertEqual(self._find_pkt(self._call(10264, {"uid": "p_1002", "euid": ids["god"], "index": 1}), 50022)["success"], 0)

        # 10. P1-5: Guizhen rejects empty p_uid (no "_global"), and same-day period reset preserves today's day_exp
        self._call(10292, {"type": 1, "partner": "", "cost_partner": ""})
        self.assertNotIn("_global", player_state.load_player(self.TEMP_UID).get("partner_guizhen") or {})
        def _seed_gz_fod(st: dict) -> str:
            fp = player_state.add_partner(st, 12010105, level=1, star=0)
            st.setdefault("welfare", {})["last_reset_day"] = "2020-01-01"
            return fp["uid"]
        f_gz = player_state.mutate_player(self.TEMP_UID, lambda st: st.__setitem__("_fgz", _seed_gz_fod(st)))["_fgz"]
        self._call(10292, {"type": 1, "partner": "p_1001", "cost_partner": f_gz})
        day_exp_now = int((player_state.load_player(self.TEMP_UID).get("partner_guizhen") or {}).get("p_1001", {}).get("day_exp", 0))
        self.assertEqual(day_exp_now, 100)
        # Trigger daily reset from another entrypoint on stale day -> must NOT wipe today's guizhen day_exp
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2020-01-01"))
        st_gz_after = player_state.load_player_with_resets(self.TEMP_UID)
        self.assertEqual(int((st_gz_after.get("partner_guizhen") or {}).get("p_1001", {}).get("day_exp", 0)), 100)

        # 11. P2-4: 10241 cumulative fl_props + 10261/10286 reject illegal op_type
        self._call(10241, {"uid": ids["car_low"], "num": 1})
        self._call(10241, {"uid": ids["car_low"], "num": 2})
        st_fl = player_state.load_player(self.TEMP_UID)
        car_fl = next(it for it in st_fl["bag"] if it.get("uid") == ids["car_low"])
        self.assertEqual(int(car_fl["fl_num"]), 3)
        self.assertEqual(int(next(x["value"] for x in car_fl["fl_props"] if x["key"] == "1001")), 1500)
        self.assertEqual(self._find_pkt(self._call(10261, {"type": 99, "infos": "1_1_0", "uid": "p_1001", "addId": "0"}), 50022)["success"], 0)
        self.assertEqual(self._find_pkt(self._call(10286, {"type": 99, "infos": [{"key": "mID", "value": "p_1001"}]}), 30286)["msg"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
