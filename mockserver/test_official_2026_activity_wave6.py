"""2026 Wave 6 subtable systems: ReturnSelfConfig (10292/30292) & Act4500200Config (21701~21711).

All tests run strictly in-memory with ``persist=False`` and isolated test UIDs;
``save_shjtest.json`` is never read or written.
"""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config_loader
import player_state
import proto_schema
from handlers import late_systems_handlers as ls
from handlers import mail_welfare_handlers as mw
from handlers import partner_handlers as ph
from handlers import recruit_handlers as rh
from handlers import world_init_handlers as wh


def _bag_count(state: dict, cid: int) -> int:
    return sum(int(it.get("count", 0) or 0) for it in (state.get("bag") or []) if int(it.get("cid", 0) or 0) == cid)


def _decode_packets(packets: list[tuple[str, int, bytes]]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for _kind, mid, body in packets:
        out.setdefault(mid, []).append(proto_schema.decode_by_id(mid, body) if body else {})
    return out


class Official2026Wave6Tests(unittest.TestCase):
    TEST_UID = "__activity_wave6_test__"

    def setUp(self) -> None:
        self.store: dict[str, dict] = {}
        base = player_state._build_initial_state(self.TEST_UID)
        player_state.ensure_welfare_period_resets(base)
        base["role"]["level"] = 60
        self.store[self.TEST_UID] = copy.deepcopy(base)
        self.sess = SimpleNamespace(uid=self.TEST_UID)

        def _fake_load(uid: str) -> dict:
            if uid not in self.store:
                _st = player_state._build_initial_state(uid)
                player_state.ensure_welfare_period_resets(_st)
                self.store[uid] = _st
            return copy.deepcopy(self.store[uid])

        def _fake_save(uid: str, st: dict) -> None:
            self.store[uid] = copy.deepcopy(st)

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
        for p in reversed(self._patches):
            p.stop()

    def _call(self, handler_fn, req_id: int, payload: dict) -> tuple[dict[int, list[dict]], dict]:
        raw = proto_schema.encode_by_id(req_id, payload)
        pkts = handler_fn(self.sess, raw)
        return _decode_packets(pkts), copy.deepcopy(self.store[self.TEST_UID])

    def test_01_return_self_10292_config_exp_fanpu_and_max_cap(self) -> None:
        rs_cfg = (config_loader.get_table("ReturnSelfConfig") or {}).get("config") or {}
        max_exp = int(rs_cfg.get("max", 51200) or 51200)

        # Seed main partner (qual=17) and two fodder partners (qual=16 -> general_cost["17"]["16"] == 25)
        pc = config_loader.get_table("partnerConfig") or {}
        q17_cid = next(int(k) for k, v in pc.items() if isinstance(v, dict) and int(v.get("qualification") or 0) == 17)
        q16_cid = next(int(k) for k, v in pc.items() if isinstance(v, dict) and int(v.get("qualification") or 0) == 16)
        self.store[self.TEST_UID]["partners"] = [
            {"uid": "p_w6_main", "cid": q17_cid, "level": 1, "star": 0, "is_team": 1, "is_lock": 0, "power": 1000, "props": []},
            {"uid": "p_w6_f1", "cid": q16_cid, "level": 1, "star": 0, "is_team": 0, "is_lock": 0, "power": 500, "props": []},
            {"uid": "p_w6_f2", "cid": q16_cid, "level": 1, "star": 0, "is_team": 0, "is_lock": 0, "power": 500, "props": []},
            {"uid": "p_w6_f3", "cid": q16_cid, "level": 1, "star": 0, "is_team": 0, "is_lock": 0, "power": 500, "props": []},
        ]
        # type=1 with empty cost_partner consumes fanpu_cost=10 shards (2050{cid[3:6]}05) & rolls fanpu_range
        shard_cid = int(f"2050{str(q17_cid)[3:6]}05")
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, shard_cid, 10))
        d_fp, st_fp = self._call(ph._handle_10292_partner_return_self, 10292, {"type": 1, "partner": "p_w6_main", "cost_partner": ""})
        self.assertIn(d_fp[30292][0]["add_exp"], rs_cfg.get("fanpu_range", [10, 20, 30]))
        self.assertEqual(next((int(it["count"]) for it in st_fp["bag"] if int(it["cid"]) == shard_cid), 0), 0)
        # Missing shards fails cleanly
        d_fp_no, _ = self._call(ph._handle_10292_partner_return_self, 10292, {"type": 1, "partner": "p_w6_main", "cost_partner": ""})
        self.assertEqual(d_fp_no[30292][0]["add_exp"], 0)
        # type=2 (Baoyuan) uses general_cost["17"]["16"] == 25 (capped by day_limit=100)
        d_2, _ = self._call(ph._handle_10292_partner_return_self, 10292, {"type": 2, "partner": "p_w6_main", "cost_partner": "p_w6_f2"})
        self.assertEqual(d_2[30292][0]["add_exp"], 25)
        # Daily limit=100 blocks both type=1 and type=2 once day_exp reaches limit
        self.store[self.TEST_UID]["partner_guizhen"]["p_w6_main"]["day_exp"] = int(rs_cfg.get("limit", 100) or 100)
        d_dcap, st_dcap = self._call(ph._handle_10292_partner_return_self, 10292, {"type": 2, "partner": "p_w6_main", "cost_partner": "p_w6_f3"})
        self.assertEqual(d_dcap[30292][0]["add_exp"], 0)
        self.assertTrue(any(p["uid"] == "p_w6_f3" for p in st_dcap["partners"]))
        # Cap at max=51200 blocks further fodder consumption across days
        self.store[self.TEST_UID]["partner_guizhen"]["p_w6_main"]["day_exp"] = 0
        self.store[self.TEST_UID]["partner_guizhen"]["p_w6_main"]["total_exp"] = max_exp
        d_cap, st_cap = self._call(ph._handle_10292_partner_return_self, 10292, {"type": 1, "partner": "p_w6_main", "cost_partner": "p_w6_f1"})
        self.assertEqual(d_cap[30292][0]["add_exp"], 0)
        self.assertTrue(any(p["uid"] == "p_w6_f1" for p in st_cap["partners"]))

    def test_02_kaogu_21701_to_21711_act4500200(self) -> None:
        # act_id=4500702 rejects shovel=0 / invalid shovel (no free 175000100)
        d_no_sh, _ = self._call(ls._handle_21705_kaogu_dispatch, 21705, {"act_id": 4500702, "code": 12010205, "area": 1, "match": 1, "type": 1, "shovel": 0})
        self.assertNotIn(41705, d_no_sh)

        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002331, 2))
        d_dig, st1 = self._call(ls._handle_21705_kaogu_dispatch, 21705, {"act_id": 4500702, "code": 12010205, "area": 1, "match": 1, "type": 1, "shovel": 203002331})
        self.assertEqual(_bag_count(st1, 203002331), 1)
        self.assertEqual(d_dig[41703][0]["fatigue"], 90)
        self.assertIn(41705, d_dig)
        self.assertIn(41702, d_dig)

        # Insufficient fatigue blocks 21705 without consuming shovel
        self.store[self.TEST_UID]["kaogu"]["fatigue"] = 5
        d_low_f, st_low = self._call(ls._handle_21705_kaogu_dispatch, 21705, {"act_id": 4500702, "code": 12010205, "area": 1, "match": 1, "type": 1, "shovel": 203002331})
        self.assertNotIn(41705, d_low_f)
        self.assertEqual(_bag_count(st_low, 203002331), 1)

        # 21707 type=1 (free recover, use_fatigue_cnt 3->2) & type=2 (item 203002307) both push 41703
        d_rec1, _ = self._call(ls._handle_21707_kaogu_recover, 21707, {"type": 1})
        self.assertEqual(d_rec1[50022][0]["success"], 1)
        self.assertEqual(d_rec1[41703][0]["fatigue"], 105)
        self.assertEqual(d_rec1[41703][0]["use_fatigue_cnt"], 2)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002307, 1))
        d_rec2, st_r2 = self._call(ls._handle_21707_kaogu_recover, 21707, {"type": 2})
        self.assertEqual(d_rec2[50022][0]["success"], 1)
        self.assertEqual(d_rec2[41703][0]["fatigue"], 200)
        self.assertEqual(_bag_count(st_r2, 203002307), 0)

        d_occ, _ = self._call(ls._handle_21708_kaogu_occupy, 21708, {"act_id": 4500702, "area": 1, "match": 2})
        self.assertIn(41704, d_occ)
        d_chl, _ = self._call(ls._handle_21710_kaogu_challenge, 21710, {"act_id": 4500702, "area": 1, "match": 2, "pos": 1})
        self.assertIn(50001, d_chl)
        d_ml, _ = self._call(ls._handle_21711_kaogu_match_list, 21711, {"act_id": 4500702, "area": 1})
        self.assertIn(41701, d_ml)
        self.assertIn(41703, d_ml)

    def test_03_wave6_open_list_11101_and_representative_activities(self) -> None:
        # 1) 11101 open_list includes Wave 6 representative groups/IDs
        d_open, _ = self._call(wh._handle_11101_activity_info, 11101, {})
        open_all = {str(it["key"]) for grp in d_open[31101][0]["open_list"] for it in (grp.get("value") or [])}
        for wid in ("9003001", "3003101", "8030101", "4010511", "4105101", "8240009"):
            self.assertIn(wid, open_all)

        # 2) mapped_prefix activity 9001501 resolves act90012XXConfig without empty fallback
        d_915, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9001501})
        self.assertGreater(len(d_915[31102][0]["infos"]), 0)

        # 3) 3003901 DLC gift: blocked without matching partner, unlocks & claims get_free when owning 12040905
        self.store[self.TEST_UID]["partners"] = []
        d_39_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 3003901, "infos": [{"key": "get_free", "value": "1"}]})
        self.assertEqual(d_39_blk[31103][0]["success"], 0)
        player_state.add_partner(self.store[self.TEST_UID], 12040905, level=1, star=5)
        d_39_info, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 3003901})
        kv_39 = {x["key"]: x["value"] for x in d_39_info[31102][0]["infos"]}
        self.assertEqual(kv_39["cid"], "12040905")
        eggs0 = _bag_count(self.store[self.TEST_UID], 203000002)
        d_39_ok, st_39 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 3003901, "infos": [{"key": "get_free", "value": "1"}]})
        self.assertEqual(d_39_ok[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_39, 203000002) - eggs0, 3)
        d_39_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 3003901, "infos": [{"key": "get_free", "value": "1"}]})
        self.assertEqual(d_39_dup[31103][0]["success"], 0)

        # 4) 8240009 Monopoly: 11143/11102 emits PUSH 50003 BEFORE SEND 31143/31102 & seeds 25x 203001166 once; 11103 "normal" emits 50003 BEFORE 31103
        raw_11143 = proto_schema.encode_by_id(11143, {"id": 8240009, "main_id": 8240009, "params": 0})
        pkts_11143 = mw._handle_11143_activity_info(self.sess, raw_11143)
        self.assertEqual([m for _, m, _ in pkts_11143], [50003, 31143])
        d_m0 = _decode_packets(pkts_11143)
        st_m0 = copy.deepcopy(self.store[self.TEST_UID])
        kv_m0 = {x["key"]: x["value"] for x in d_m0[31143][0]["infos"]}
        self.assertEqual(kv_m0["layer"], "1_1")
        self.assertIn("&", kv_m0["camp"])
        self.assertEqual(kv_m0["card_cost"], "")
        self.assertEqual(kv_m0["state"], "0#1#3_1#1#3_2#1#9")
        self.assertNotIn("dice", kv_m0)
        self.assertEqual(_bag_count(st_m0, 203001166), 25)
        raw_roll = proto_schema.encode_by_id(11103, {"id": 8240009, "infos": [{"key": "normal", "value": "1"}]})
        pkts_roll = wh._handle_11103_get_activity_award(self.sess, raw_roll)
        mids_roll = [m for _, m, _ in pkts_roll]
        self.assertLess(mids_roll.index(50003), mids_roll.index(31103))
        d_roll = _decode_packets(pkts_roll)
        st_roll = copy.deepcopy(self.store[self.TEST_UID])
        self.assertEqual(d_roll[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_roll, 203001166), 24)
        kv_m1 = {x["key"]: x["value"] for x in d_roll[31103][0]["infos"]}
        self.assertEqual(kv_m1["layer"], "1_2")
        self.assertEqual(kv_m1["point"], "10")
        self.assertRegex(kv_m1["dice"], r"^1_[1-6]$")
        self.assertGreater(int(st_roll["currencies"].get("200000003", 0)), 0)

        # 5) 8030101 LawActHunt: wish sets big_index, 1 consumes cost item 203001078 & increments draws
        d_w, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8030101, "infos": [{"key": "wish", "value": "2"}]})
        self.assertEqual(d_w[31103][0]["success"], 1)
        self.assertEqual({x["key"]: x["value"] for x in d_w[31103][0]["infos"]}["index"], "2")
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001078, 1))
        d_dr, st_dr = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8030101, "infos": [{"key": "1", "value": "1"}]})
        self.assertEqual(d_dr[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_dr, 203001078), 0)
        self.assertEqual({x["key"]: x["value"] for x in d_dr[31103][0]["infos"]}["times"], "1")

        # 6) 4010511 Trial Boss ("limit" & "count") & 8999996 Anniversary
        d_b0, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 4010511})
        kv_b0 = {x["key"]: x["value"] for x in d_b0[31102][0]["infos"]}
        self.assertIn("limit", kv_b0)
        lim = int(kv_b0["limit"])
        self.assertGreaterEqual(lim, 1)
        for _ in range(lim):
            d_b_ok, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4010511, "infos": [{"key": "fight", "value": "1"}]})
            self.assertEqual(d_b_ok[31103][0]["success"], 1)
        d_b_cap, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4010511, "infos": [{"key": "fight", "value": "1"}]})
        self.assertEqual(d_b_cap[31103][0]["success"], 0)

        d_ann, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 8999996})
        kv_ann = {x["key"]: x["value"] for x in d_ann[31102][0]["infos"]}
        self.assertIn("level", kv_ann)
        self.assertIn("state", kv_ann)

    def test_04_wave6_68_subtables_stage_gashapon_and_strict_gates(self) -> None:
        # 1) 9001501 (w6_sub): blocks unknown ID & unmet task 4010101 (cond=16, val=8); passes once met & blocks dup
        d_915_unk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9001501, "infos": [{"key": "get", "value": "9999999"}]})
        self.assertEqual(d_915_unk[31103][0]["success"], 0)
        d_915_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9001501, "infos": [{"key": "get", "value": "4010101"}]})
        self.assertEqual(d_915_blk[31103][0]["success"], 0)
        self.store[self.TEST_UID].setdefault("tasks", {}).setdefault("daily_progress", {})["daily_fb"] = 8
        m4_0 = _bag_count(self.store[self.TEST_UID], 201000004)
        d_915_ok, st_915 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9001501, "infos": [{"key": "get", "value": "4010101"}]})
        self.assertEqual(d_915_ok[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_915, 201000004) - m4_0, 4)
        d_915_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9001501, "infos": [{"key": "get", "value": "4010101"}]})
        self.assertEqual(d_915_dup[31103][0]["success"], 0)
        # 9001501 free cost pack 4010201 (price=[200000003, 0], restriction_times=1)
        j0 = int(self.store[self.TEST_UID]["currencies"].get("200000003", 0))
        d_915_pk, st_915_pk = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9001501, "infos": [{"key": "get", "value": "4010201"}]})
        self.assertEqual(d_915_pk[31103][0]["success"], 1)
        self.assertEqual(int(st_915_pk["currencies"]["200000003"]) - j0, 100)
        d_915_pk_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9001501, "infos": [{"key": "get", "value": "4010201"}]})
        self.assertEqual(d_915_pk_dup[31103][0]["success"], 0)

        # 2) 8030101 -> 8030401 (stage linkage) & isolation from 3003201 (task=110)
        d_804_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8030401, "infos": [{"key": "get", "value": "0"}]})
        self.assertEqual(d_804_blk[31103][0]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001078, 10))
        d_801_10, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8030101, "infos": [{"key": "10", "value": "10"}]})
        self.assertEqual(d_801_10[31103][0]["success"], 1)
        # 8030101 draws must NOT unlock 3003201 (task=110 only counts 30031/30051!)
        d_320_iso, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 3003201, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_320_iso[31103][0]["success"], 0)
        # 8030401 tier 0 (target=10) now succeeds & blocks dup/tier 1 (target=30)
        m65_0 = _bag_count(self.store[self.TEST_UID], 201000065)
        d_804_ok, st_804 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8030401, "infos": [{"key": "get", "value": "0"}]})
        self.assertEqual(d_804_ok[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_804, 201000065) - m65_0, 10)
        d_804_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8030401, "infos": [{"key": "get", "value": "0"}]})
        self.assertEqual(d_804_dup[31103][0]["success"], 0)
        d_804_t1, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8030401, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_804_t1[31103][0]["success"], 0)

        # 3) 11120 -> 3003101 (xs_choose + recruit xs_10) -> 3003201 (task=110)
        d_ch, _ = self._call(rh._handle_11120_chose_theme, 11120, {"id": 3003101, "infos": [{"key": "theme", "value": "xs_001#205040905"}]})
        self.assertIn(31120, d_ch)
        d_310_i, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 3003101})
        kv_310 = {x["key"]: x["value"] for x in d_310_i[31102][0]["infos"]}
        self.assertEqual(kv_310["xs_choose"], "205040905")
        self.assertEqual(kv_310["change"], "1")
        self.store[self.TEST_UID]["currencies"]["200000003"] = 5000
        d_310_10, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 3003101, "infos": [{"key": "recruit", "value": "xs_10"}]})
        self.assertEqual(d_310_10[31103][0]["success"], 1)
        self.assertIn(50006, d_310_10)
        self.assertEqual({x["key"]: x["value"] for x in d_310_10[31103][0]["infos"]}["count_num"], "10")
        m504_0 = _bag_count(self.store[self.TEST_UID], 205000504)
        d_320_ok, st_320 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 3003201, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_320_ok[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_320, 205000504) - m504_0, 25)
        d_320_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 3003201, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_320_dup[31103][0]["success"], 0)

        # 4) 4017201 (task=4017101 cross-act draws)
        d_420_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4017201, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_420_blk[31103][0]["success"], 0)
        self.store[self.TEST_UID].setdefault("tasks", {}).setdefault("wave6", {}).setdefault("4017101", {})["draws"] = 10
        m310_0 = _bag_count(self.store[self.TEST_UID], 202000310)
        d_420_ok, st_420 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4017201, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_420_ok[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_420, 202000310) - m310_0, 2)
        d_420_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4017201, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_420_dup[31103][0]["success"], 0)

        # 5) 4105172 Gashapon: select big prize, 1st draw free (preserves item), 2nd draw consumes item 203002275, rotate round
        d_g_sel, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4105172, "infos": [{"key": "select", "value": "200000003#100"}]})
        self.assertEqual(d_g_sel[31103][0]["success"], 1)
        self.assertEqual({x["key"]: x["value"] for x in d_g_sel[31103][0]["infos"]}["big"], "200000003#100#0")
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002275, 1))
        d_g_free, st_gf = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4105172, "infos": [{"key": "draw", "value": "1"}]})
        self.assertEqual(d_g_free[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_gf, 203002275), 1)
        d_g_it, st_g1 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4105172, "infos": [{"key": "draw", "value": "1"}]})
        self.assertEqual(d_g_it[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_g1, 203002275), 0)
        kv_g1 = {x["key"]: x["value"] for x in d_g_it[31103][0]["infos"]}
        self.assertEqual(kv_g1["egg"], "1")
        self.assertIn("award", kv_g1)
        d_g_st, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4105172, "infos": [{"key": "state", "value": "1"}]})
        self.assertEqual(d_g_st[31103][0]["success"], 1)
        kv_g2 = {x["key"]: x["value"] for x in d_g_st[31103][0]["infos"]}
        self.assertEqual(kv_g2["egg"], "0")
        self.assertNotEqual(kv_g2["type"], kv_g1["type"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
