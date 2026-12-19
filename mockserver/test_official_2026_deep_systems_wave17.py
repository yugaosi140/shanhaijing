"""2026 Wave 17 deep-system & protocol closure tests (`persist=False`, isolated UID).

Covers:
1. New protocols & client-compat fixes: 11508 (feedback), 11522 (bind YQS QQ), 16607 (mist catch info).
2. 2026 real-table integrations in late_systems_handlers:
   - FashionConfig (218xx unlock/star-up/reset + synthetic fallback)
   - magicalpowerConfig & MagicWeaponCollectionConfig (210xx / 211xx + backPower)
   - 10 kings*/king* tables (215xx events/fight/maps/tasks/story)
   - NewWorldmatchesConfig & kingrobotConfig (213xx / 205xx)
   - ruleConfig/Curr/Level/Power/KarmaConfig (202xx / 203xx)
3. Deep-system baseline flows in world_init_handlers: 166xx, 214xx, 208xx, 196xx.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config_loader
import handlers
import player_state
import proto_schema


def _bag_count(state: dict, cid: int) -> int:
    return sum(int(it.get("count", 0) or 0) for it in (state.get("bag") or []) if int(it.get("cid", 0) or 0) == cid)


def _currency(state: dict, cid: int) -> int:
    return int((state.get("currencies") or {}).get(str(cid), 0) or 0)


def _decode(packets: list[tuple[str, int, bytes]]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for _kind, mid, body in packets:
        out.setdefault(mid, []).append(proto_schema.decode_by_id(mid, body) if body else {})
    return out


class Official2026DeepSystemsWave17Tests(unittest.TestCase):
    TEST_UID = "__wave17_deep_systems_test__"

    def setUp(self) -> None:
        self.hmap: dict = {}
        handlers.register_all(self.hmap)
        self.json_store: dict[str, str] = {}
        base = player_state._build_initial_state(self.TEST_UID)
        player_state.ensure_welfare_period_resets(base)
        base["role"]["level"] = 120
        base["role"]["open_day"] = 60
        base["role"]["server_id"] = 1
        self.json_store[self.TEST_UID] = json.dumps(base, ensure_ascii=False)
        self.sess = SimpleNamespace(uid=self.TEST_UID)

        def _fake_load(uid: str) -> dict:
            if uid not in self.json_store:
                st = player_state._build_initial_state(uid)
                player_state.ensure_welfare_period_resets(st)
                self.json_store[uid] = json.dumps(st, ensure_ascii=False)
            return json.loads(self.json_store[uid])

        def _fake_save(uid: str, st: dict) -> None:
            self.json_store[uid] = json.dumps(st, ensure_ascii=False)

        def _fake_load_resets(uid: str, *, persist: bool = True) -> dict:
            st = _fake_load(uid)
            player_state.ensure_welfare_period_resets(st)
            return st

        self._patches = [
            mock.patch.object(player_state, "load_player", side_effect=_fake_load),
            mock.patch.object(player_state, "save_player", side_effect=_fake_save),
            mock.patch.object(player_state, "load_player_with_resets", side_effect=_fake_load_resets),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self) -> None:
        for p in self._patches:
            p.stop()
        self.json_store.clear()

    def _call(self, mid: int, payload: dict) -> dict[int, list[dict]]:
        fn = self.hmap[mid]
        raw = proto_schema.encode_by_id(mid, payload) if payload else b""
        return _decode(fn(self.sess, raw))

    def test_01_11508_11522_16607_new_protocols(self) -> None:
        # 11508 empty rejected, valid persisted
        r_bad_fb = self._call(11508, {"type": 1, "content": "   "})
        self.assertEqual(r_bad_fb[50022][0]["success"], 0)
        r_ok_fb = self._call(11508, {"type": 2, "content": "Wave17 意见反馈闭环测试"})
        self.assertEqual(r_ok_fb[50022][0]["msg_id"], 11508)
        self.assertEqual(r_ok_fb[50022][0]["success"], 1)
        st = player_state.load_player(self.TEST_UID)
        self.assertEqual(st["settings"]["feedbacks"][-1]["msg"], "Wave17 意见反馈闭环测试")

        # 11522 invalid QQ rejected, valid QQ persisted
        r_bad_qq = self._call(11522, {"qq": "abc"})
        self.assertEqual(r_bad_qq[31522][0]["suc"], 0)
        r_ok_qq = self._call(11522, {"qq": "100861234"})
        self.assertEqual(r_ok_qq[31522][0]["suc"], 1)
        st = player_state.load_player(self.TEST_UID)
        self.assertEqual(st["settings"]["yqs_qq"], "100861234")
        self.assertEqual(st["role"]["yqs_qq"], "100861234")

        # 16607 MistCatchInfo
        r_catch = self._call(16607, {"msg": 1})
        self.assertEqual(r_catch[36607][0]["suc"], 1)
        self.assertTrue(len(r_catch[36607][0]["infos"]) >= 1)

    def test_02_fashion_config_and_synthetic_compatibility(self) -> None:
        # Stock real unlock fragment [201180101, 50] for Fashion 1800101
        st = player_state.load_player(self.TEST_UID)
        player_state.add_item(st, 201180101, 60)
        player_state.save_player(self.TEST_UID, st)

        r_unlock = self._call(21801, {"same_id": 1800101})
        self.assertEqual(r_unlock[50022][0]["success"], 1)
        self.assertTrue(any(it["cid"] == 180010101 for it in r_unlock[41801][0]["items"]))
        st = player_state.load_player(self.TEST_UID)
        self.assertEqual(_bag_count(st, 201180101), 10)

        # Equip, star-up via fashion_up next_id -> 180010102, toggle, unequip, reset refund
        r_eq = self._call(21802, {"code": 180010101, "uid": "p_1001"})
        self.assertEqual(r_eq[50022][0]["success"], 1)
        r_up = self._call(21804, {"code": 180010101})
        self.assertEqual(r_up[50022][0]["success"], 1)
        self.assertTrue(any(it["cid"] == 180010102 and it["star"] == 2 for it in r_up[41801][0]["items"]))

        r_open = self._call(21805, {"code": 180010102, "is_open": 0})
        self.assertEqual(r_open[50022][0]["success"], 1)
        r_rst = self._call(21806, {"code": 180010102})
        self.assertEqual(r_rst[50022][0]["success"], 1)
        self.assertTrue(any(it["cid"] == 180010101 and it["star"] == 1 for it in r_rst[41801][0]["items"]))
        st = player_state.load_player(self.TEST_UID)
        # Rising star refund includes 201000024 (500) + silver 200000002
        self.assertGreaterEqual(_bag_count(st, 201000024), 500)

        # Legacy 8-digit synthetic ID preserved
        r_syn = self._call(21801, {"same_id": 12010200})
        self.assertTrue(any(it["cid"] == 12010201 for it in r_syn[41801][0]["items"]))

    def test_03_magicalpower_and_collection_configs(self) -> None:
        # Config-backed power entry 2805011 uses attribute_base (48300/6040)
        r_cfg = self._call(21001, {"uid": "2805011", "type_num": 1})
        self.assertGreater(r_cfg[41001][0]["combat"], 5000)

        # Synthetic fallback mg1 preserves lv * 1000 == 2000
        r_syn = self._call(21001, {"uid": "mg1", "type_num": 1})
        self.assertEqual(r_syn[41001][0]["combat"], 2000)

        # Star up + inherit
        r_star = self._call(21003, {"uid": "2805011"})
        self.assertEqual(r_star[41003][0]["suc"], 1)
        r_inh = self._call(21004, {"main_uid": "mg1", "child_uid": "2805011"})
        self.assertEqual(r_inh[41004][0]["suc"], 1)

        # Decompose hitting backPower 2805000 -> grants 2815001 + silver
        r_fen = self._call(21002, {"equips": "2805000", "type": 1})
        mat_keys = {kv["key"]: int(kv["value"]) for kv in r_fen[41002][0]["material"]}
        self.assertEqual(mat_keys.get("2815001"), 1)
        self.assertGreater(mat_keys.get("200000002", 0), 0)

        # Mount + suit + first_award + dup guard
        self._call(21103, {"uid": "p_1001", "magical_uid": "2805011", "hole": 1, "type": 1})
        r_suit = self._call(21102, {"uid": "p_1001", "suit_id": 1010})
        self.assertEqual(r_suit[41101][0]["suit_id"], "1010")
        r_fa1 = self._call(21104, {})
        self.assertEqual(r_fa1[50022][0]["success"], 1)
        r_fa2 = self._call(21104, {})
        self.assertEqual(r_fa2[50022][0]["success"], 0)

    def test_04_kings_ten_tables_integration(self) -> None:
        r_info = self._call(21501, {})
        self.assertEqual(r_info[41501][0]["mid"], 101)
        self.assertEqual(r_info[41501][0]["pos"], [7, 13])
        self.assertEqual(r_info[41501][0]["mod"], "15030107")
        thing_map = {t["id"]: t for t in r_info[41501][0]["things"]}
        thing_ids = set(thing_map.keys())
        # All emitted things exist in real kingsObjectConfig (never synthetic 1001/1002)
        self.assertNotIn(1001, thing_ids)
        self.assertIn(10201, thing_ids)
        self.assertIn(10501, thing_ids)
        self.assertTrue(all(t["ope_type"] == 1 for t in thing_map.values()))
        # Type==5 Monster objects (like 10501) must carry non-"0" ev_id with "#" for KingsTaskItemView.onDataChanged
        self.assertNotEqual(thing_map[10501]["ev_id"], "0")
        self.assertIn("#", thing_map[10501]["ev_id"])

        # Area maps cover all 10 lands from kingsMapConfig
        r_maps = self._call(21509, {})
        self.assertEqual(r_maps[41509][0]["maps"], list(range(1, 11)))

        # Jump map updates position using kingsMapConfig['102']['birth'] == [7, 3]
        self._call(21510, {"map_id": 102})
        st = player_state.load_player(self.TEST_UID)
        self.assertEqual(st["kings"]["pos"], [7, 3])

        # Task list uses client parseTaskMsg format ["<id>#<count>"] referencing real type==1 task (1001)
        r_tlist = self._call(21511, {})
        self.assertEqual(r_tlist[41511][0]["tasks"], ["1001#0"])
        r_tc1 = self._call(21512, {"task_id": 1001})
        self.assertEqual(r_tc1[41512][0]["suc"], 1)
        r_tc2 = self._call(21512, {"task_id": 1001})
        self.assertEqual(r_tc2[41512][0]["suc"], 0)
        # Task list advances to next unclaimed chapter task (1002#0)
        r_tlist2 = self._call(21511, {})
        self.assertEqual(r_tlist2[41511][0]["tasks"], ["1002#0"])

        # Story reads kingsplotConfig
        r_story = self._call(21513, {"chapter": 1})
        self.assertIn("曹贼", r_story[41513][0]["story"])

        # Event 10201 & fight 1001 grant awards and win battle
        r_ev = self._call(21502, {"id": 10201, "action": 1})
        self.assertEqual(r_ev[41502][0]["suc"], 1)
        r_fg = self._call(21504, {"thing": 1001})
        self.assertEqual(r_fg[50001][0]["result"], 1)

    def test_05_newworldmatches_friendfighting_and_law_karma(self) -> None:
        # 213xx NewWorldSports
        r_comp = self._call(21303, {})
        self.assertEqual(r_comp[41303][0]["emyteam"]["playerid"], "nws_rob_2")
        r_g = self._call(21308, {"type": 1})
        pids = {p["player_id"] for p in r_g[41308][0]["all_guess"]}
        self.assertIn("nws_rob_2", pids)

        st0 = player_state.load_player(self.TEST_UID)
        gold0 = _currency(st0, 200000002) + _bag_count(st0, 200000002)
        r_like = self._call(21312, {"playerid": "nws_rob_2"})
        self.assertEqual(r_like[41312][0]["suc"], 1)
        r_like_dup = self._call(21312, {"playerid": "nws_rob_2"})
        self.assertEqual(r_like_dup[41312][0]["suc"], 0)

        r_bet = self._call(21306, {"playerid": "nws_rob_2", "num": 100})
        self.assertEqual(r_bet[41306][0]["suc"], 1)
        r_guess = self._call(21304, {})
        self.assertEqual(r_guess[41304][0]["itemnum"], 1000 + 200 - 100)

        # Config task '1' award from NewWorldmatchesConfig.task ([200000013, 150])
        r_task1 = self._call(21313, {"type": 2, "task_id": "1"})
        self.assertEqual(r_task1[41313][0]["success"], 1)
        r_task1_dup = self._call(21313, {"type": 2, "task_id": "1"})
        self.assertEqual(r_task1_dup[41313][0]["success"], 0)

        # Barrage deducts bulletscreen cost [200000002, 500] when funded
        r_bar = self._call(21315, {"context": "Wave17 武道弹幕"})
        self.assertEqual(r_bar[41315][0]["newmes"], "Wave17 武道弹幕")
        st1 = player_state.load_player(self.TEST_UID)
        self.assertEqual(_currency(st1, 200000002) + _bag_count(st1, 200000002), gold0 + 5000 - 500)

        # 205xx FriendFighting
        r_flist = self._call(20507, {})
        self.assertIn("ff_rob_1", r_flist[40507][0]["player_info"])
        r_ffight = self._call(20514, {"room": 1001})
        self.assertTrue(str(r_ffight[50001][0]["id"]).startswith("433"))
        self.assertEqual(r_ffight[50001][0]["result"], 1)

        # 202xx/203xx Law & Karma backed by rule* tables
        r_law = self._call(20201, {"type": 2, "id": 170130100, "num": 3})
        self.assertEqual(r_law[40201][0]["data"][0]["lv"], 4)
        self.assertGreater(r_law[40201][0]["data"][0]["exp"], 0)

        r_back = self._call(20205, {"id": 170130100})
        self.assertTrue(len(r_back[40205][0]["awards"]) > 0)

        r_prop = self._call(20301, {"cid": 170130100})
        prop_map = {kv["key"]: kv["value"] for kv in r_prop[40301][0]["props"]}
        self.assertEqual(prop_map.get("1001"), "23760")

        r_k1 = self._call(20303, {"cid": 12010212, "law_id": 10101})
        self.assertEqual(r_k1[40303][0]["info"]["value"], "0")
        r_k2 = self._call(20303, {"cid": 12010212, "law_id": 10101})
        self.assertEqual(r_k2[40303][0]["info"]["value"], "1")

    def test_06_world_init_deep_systems_166_196_208_214(self) -> None:
        # 166xx Mist exploration + real mistMapConfig['101'] / mistObjectConfig / mistTaskConfig['3001..3016']
        mist_maps = config_loader.get_table("mistMapConfig") or {}
        mist_objs = config_loader.get_table("mistObjectConfig") or {}
        mist_tasks = config_loader.get_table("mistTaskConfig") or {}
        r_mist = self._call(16601, {"msg": 1})
        self.assertIn(36601, r_mist)
        self.assertEqual(r_mist[36601][0]["mid"], 101)
        self.assertIn("101", mist_maps)
        mist_thing_ids = {int(t["id"]) for t in r_mist[36601][0]["things"]}
        self.assertTrue(mist_thing_ids, "16601 must emit real mistObjectConfig items")
        self.assertNotIn(1, mist_thing_ids)
        self.assertTrue(all(str(tid) in mist_objs for tid in mist_thing_ids))

        r_mlist = self._call(16611, {})
        mt_strs = r_mlist[36611][0]["tasks"]
        self.assertTrue(any(s.startswith("3001#") for s in mt_strs))
        self.assertTrue(all(s.split("#")[0] in mist_tasks for s in mt_strs))
        r_mt1 = self._call(16612, {"task_id": 3001})
        self.assertEqual(r_mt1[36612][0]["suc"], 1)
        r_mt2 = self._call(16612, {"task_id": 3001})
        self.assertEqual(r_mt2[36612][0]["suc"], 0)

        # 214xx GodEquip / ShenBing backed by DivineSoldiersConfig['star'] (292010101.. with public_id)
        ds_star = (config_loader.get_table("DivineSoldiersConfig") or {}).get("star") or {}
        r_sb = self._call(21401, {"type": 1})
        sb_list = r_sb[41401][0]["shenbing_data"]
        self.assertTrue(len(sb_list) >= 4)
        self.assertTrue(any(it["cid"] == 292010101 for it in sb_list))
        for it in sb_list:
            row = ds_star.get(str(it["cid"]))
            self.assertIsInstance(row, dict, f"missing DivineSoldiersConfig.star row for {it['cid']}")
            self.assertIn("public_id", row)
        sb_uid = sb_list[0]["uid"]
        r_sb_up = self._call(21403, {"uid": sb_uid})
        self.assertIn(41403, r_sb_up)
        r_sb_rb = self._call(21410, {"type": 1, "uid_list": [sb_uid]})
        self.assertIn(41410, r_sb_rb)

        # 208xx Pantheon (PantheonCurConfig fight_time 46800 + pass=99 gate check)
        r_po = self._call(20801, {"type": 1})
        self.assertEqual(r_po[40801][0]["type"], 1)
        self.assertEqual(r_po[40801][0]["time"], 46800)
        r_pp = self._call(20802, {"type": 1})
        self.assertTrue(len(r_pp[40802][0]["infos"]) >= 1)
        r_p99 = self._call(20803, {"type": 1, "pass": 99, "boss": 1, "form_list": []})
        self.assertNotIn(50001, r_p99)
        r_oh = self._call(20807, {"type": 1})
        self.assertIn(40807, r_oh)

        # 196xx New Xianmai
        r_xm = self._call(19601, {"msg": 1})
        self.assertEqual(r_xm[39601][0]["state"], 1)
        r_xd = self._call(19605, {"id": 1})
        self.assertEqual(r_xd[39605][0]["id"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
