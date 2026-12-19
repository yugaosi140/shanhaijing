"""2026 Wave 3 (3000101~3000501) & Wave 4 (9010101/9010301/9010401) protocol tests.

All tests run strictly in-memory with ``persist=False`` and isolated test UIDs;
``save_shjtest.json`` is never read or written.
"""
from __future__ import annotations

import copy
import datetime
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
from handlers import mail_welfare_handlers as mw
from handlers import shop_bag_handlers as sb
from handlers import task_rank_handlers as tr
from handlers import world_init_handlers as wh


def _bag_count(state: dict, cid: int) -> int:
    return sum(int(it.get("count", 0) or 0) for it in (state.get("bag") or []) if int(it.get("cid", 0) or 0) == cid)


def _currency(state: dict, cid: int) -> int:
    return int((state.get("currencies") or {}).get(str(cid), 0) or 0)


def _decode_packets(packets: list[tuple[str, int, bytes]]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for _kind, mid, body in packets:
        out.setdefault(mid, []).append(proto_schema.decode_by_id(mid, body) if body else {})
    return out


class Official2026Wave34Tests(unittest.TestCase):
    TEST_UID = "__activity_wave34_test__"

    def setUp(self) -> None:
        self.store: dict[str, dict] = {}
        base = player_state._build_initial_state(self.TEST_UID)
        player_state.ensure_welfare_period_resets(base)
        base["role"]["level"] = 60
        base["role"]["open_day"] = 1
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

    def test_01_3000101_upgrade_gift_and_3000201_shop_9101(self) -> None:
        # 3000101 升级有礼 (variant)
        d_101, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 3000101})
        self.assertEqual(d_101[31102][0]["infos"][0]["key"], "state")
        j0 = _currency(self.store[self.TEST_UID], 200000003)
        d_claim, st1 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 3000101, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_claim[31103][0]["success"], 1)
        self.assertGreaterEqual(_currency(st1, 200000003), j0)
        d_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 3000101, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_dup[31103][0]["success"], 0)

        # 3000201 限时兑换 -> 11102 + 11405/11402 shop_id=9101
        d_201, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 3000201})
        self.assertEqual(d_201[31102][0]["infos"][0]["key"], "shop")
        d_sinfo, _ = self._call(sb._handle_11405_activity_shop_info, 11405, {"shop_id": "9101"})
        self.assertTrue(len(d_sinfo[31405][0]["shop_data"]["items"]) >= 1)

        # Seed currency 200000101 (九天神元) = 150; item 9101001 costs 100, limit=1
        self.store[self.TEST_UID]["currencies"]["200000101"] = 150
        eggs0 = _bag_count(self.store[self.TEST_UID], 203000007)
        d_buy, st2 = self._call(sb._handle_11402_buyshop, 11402, {"id": 9101001, "num": 1, "type": 2})
        self.assertEqual(d_buy[31402][0]["success"], 1)
        self.assertEqual(_currency(st2, 200000101), 50)
        self.assertEqual(_bag_count(st2, 203000007) - eggs0, 1)
        # 2nd buy blocked by limit=1 and insufficient currency
        d_buy2, _ = self._call(sb._handle_11402_buyshop, 11402, {"id": 9101001, "num": 1, "type": 2})
        self.assertEqual(d_buy2[31402][0]["success"], 0)

    def test_02_3000401_limit_and_3000501_jitian_haoli_and_3000301(self) -> None:
        # 3000401 pack 501 has rc.buy_time=3 -> 3 buys succeed, 4th blocked; also pushes 3000301 & 3000501
        for _ in range(3):
            d_501, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 501})
            self.assertEqual(d_501[31002][0]["success"], 1)
            pushed = {p["id"] for p in d_501.get(31102, [])}
            self.assertIn(3000401, pushed)
            self.assertIn(3000301, pushed)
            self.assertIn(3000501, pushed)
        d_501_4th, st_501 = self._call(mw._handle_11002_charge_item, 11002, {"id": 501})
        self.assertEqual(d_501_4th[31002][0]["success"], 0)
        self.assertEqual(len(st_501["welfare"]["recharge_days"]), 1)

        # Claim 3000301 tier 1 (90 >= 50) & 3000501 tier 1 (1 day >= 1 day) + duplicate block
        d_301, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 3000301, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_301[31103][0]["success"], 1)
        d_301_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 3000301, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_301_dup[31103][0]["success"], 0)

        d_501_g, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 3000501, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_501_g[31103][0]["success"], 1)
        d_501_g2, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 3000501, "infos": [{"key": "get", "value": "2"}]})
        self.assertEqual(d_501_g2[31103][0]["success"], 0)

    def test_03_9010301_9010401_direct_buy_and_9010101_recruit(self) -> None:
        # 9010301 (recharge_id=911, award[0]=[200000003, 120], limit=1)
        j0 = _currency(self.store[self.TEST_UID], 200000003)
        d_911, st1 = self._call(mw._handle_11002_charge_item, 11002, {"id": 911})
        self.assertEqual(d_911[31002][0]["success"], 1)
        self.assertEqual(_currency(st1, 200000003) - j0, 120)
        self.assertIn(9010301, {p["id"] for p in d_911.get(31102, [])})
        d_911_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 911})
        self.assertEqual(d_911_dup[31002][0]["success"], 0)

        # 9010401 (recharge_id=901, current_price=198, award[0]=[200000003, 1980], limit=1)
        # Real 198 RMB also auto-activates 9900103 (+3600) & 9900104 (+6000) -> 1980 + 3600 + 6000 = 11580 jade!
        j1 = _currency(self.store[self.TEST_UID], 200000003)
        d_901, st2 = self._call(mw._handle_11002_charge_item, 11002, {"id": 901})
        self.assertEqual(d_901[31002][0]["success"], 1)
        self.assertEqual(st2["welfare"]["total_recharge_rmb"], 6 + 198)
        self.assertEqual(_currency(st2, 200000003) - j1, 1980 + 3600 + 6000)
        self.assertIn(9010401, {p["id"] for p in d_901.get(31102, [])})
        d_901_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 901})
        self.assertEqual(d_901_dup[31002][0]["success"], 0)

        # 9010101 限时孵化: 1st draw uses freeTime, 2nd draw consumes item 203001001
        d_rinfo, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9010101})
        self.assertTrue(any(kv["key"] == "awardPro" for kv in d_rinfo[31102][0]["infos"]))
        p0 = len(self.store[self.TEST_UID].get("partners") or [])
        c0 = _bag_count(self.store[self.TEST_UID], 203001001)
        d_rec1, st3 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010101, "infos": [{"key": "recruit", "value": "1"}]})
        self.assertEqual(d_rec1[31103][0]["success"], 1)
        self.assertEqual(len(st3.get("partners") or []) - p0, 1)
        d_rec2, st4 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010101, "infos": [{"key": "recruit", "value": "1"}]})
        self.assertEqual(d_rec2[31103][0]["success"], 1)
        self.assertEqual(len(st4.get("partners") or []) - p0, 2)
        if c0 >= 1:
            self.assertEqual(_bag_count(st4, 203001001), c0 - 1)

    def test_04_wave3_rank_types_7_8_9_and_rank_list_scores(self) -> None:
        st = self.store[self.TEST_UID]
        st.setdefault("dianjin", {})["used_free"] = 2
        st["dianjin"]["used_diamond"] = 3
        st.setdefault("adventure", {})["dispatch_tasks"] = [{"id": i} for i in range(4)]
        st.setdefault("camp_story", {})["passed"] = {"1": [1, 2, 3]}

        for rtype, expected_score in ((7, "5"), (8, "4"), (9, "3")):
            d_rank, _ = self._call(tr._handle_11701_rank_list, 11701, {"type": rtype, "same_id": 0, "force": 0})
            res = d_rank[31701][0]
            self.assertEqual(str(res["my_rank"]["params"]), expected_score)
            self.assertGreaterEqual(len(res["rank_list"]), 5)
            # Robot scores must be rank-specific integer counts, not player combat power
            self.assertTrue(all(int(it["params"]) < 1000 for it in res["rank_list"] if it["player_id"] != res["my_rank"]["player_id"]))

    def test_05_wave4_9010101_showHero_9010201_multistage_9010301_open_day_9010401_rem_9010501_star(self) -> None:
        # 9010401 remaining count format rem = max(0, lim - bought)
        d_904_0, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9010401})
        st_parts0 = dict((p.split("#")[0], p) for p in d_904_0[31102][0]["infos"][0]["value"].split("_"))
        self.assertEqual(st_parts0["1"], "1#1#1")
        self.assertEqual(st_parts0["2"], "2#1#6")
        self._call(mw._handle_11002_charge_item, 11002, {"id": 901})
        d_904_1, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9010401})
        st_parts1 = dict((p.split("#")[0], p) for p in d_904_1[31102][0]["infos"][0]["value"].split("_"))
        self.assertEqual(st_parts1["1"], "1#2#0")

        # 9010101 mustbe_number=150 & showHero unlocks 9010201 task 3 (9000102)
        d_901_info, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9010101})
        kv_901 = {x["key"]: x["value"] for x in d_901_info[31102][0]["infos"]}
        self.assertEqual(kv_901["upNum"], "150")
        d_902_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010201, "infos": [{"key": "get", "value": "3"}]})
        self.assertEqual(d_902_blk[31103][0]["success"], 0)
        d_show, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010101, "infos": [{"key": "showHero", "value": "1"}]})
        self.assertEqual(d_show[31103][0]["success"], 1)
        j0 = _currency(self.store[self.TEST_UID], 200000003)
        d_t3, st_t3 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010201, "infos": [{"key": "get", "value": "3"}]})
        self.assertEqual(d_t3[31103][0]["success"], 1)
        self.assertEqual(_currency(st_t3, 200000003) - j0, 50)
        d_t3_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010201, "infos": [{"key": "get", "value": "3"}]})
        self.assertEqual(d_t3_dup[31103][0]["success"], 0)

        # 9010201 multi-stage task 5 ([100, 145, 165, 185, 205, 255]) with partner 12050405 at Lv 150
        player_state.add_partner(self.store[self.TEST_UID], 12050405, level=150, star=5)
        d_902_i0, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9010201})
        parts_902_0 = dict((p.split("#")[0], p) for p in d_902_i0[31102][0]["infos"][0]["value"].split("_"))
        self.assertEqual(parts_902_0["5"], "5#1#150#0#604800")
        mat0 = _bag_count(self.store[self.TEST_UID], 201000002)
        d_s0, st_s0 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010201, "infos": [{"key": "get", "value": "5"}]})
        self.assertEqual(d_s0[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_s0, 201000002) - mat0, 500)
        d_s1, st_s1 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010201, "infos": [{"key": "get", "value": "5"}]})
        self.assertEqual(d_s1[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_s1, 201000002) - mat0, 1000)
        d_s2_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010201, "infos": [{"key": "get", "value": "5"}]})
        self.assertEqual(d_s2_blk[31103][0]["success"], 0)
        parts_902_1 = dict((p.split("#")[0], p) for p in d_s2_blk[31103][0]["infos"][0]["value"].split("_"))
        self.assertEqual(parts_902_1["5"], "5#0#150#2#604800")

        # 9010301 open_day tiering (open_day=1 -> tier "1", open_day=2 -> tier "2")
        d_903_1, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9010301})
        self.assertEqual(d_903_1[31102][0]["infos"][0]["value"], "1#0#0")
        self.store[self.TEST_UID]["role"]["open_day"] = 2
        d_903_2, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9010301})
        self.assertEqual(d_903_2[31102][0]["infos"][0]["value"], "2#0#0")

        # 9010501 star target_code prefix matching (tc=23 -> 9★ 12050409, tc=24 -> 10★ 12050410)
        d_905_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010501, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_905_blk[31103][0]["success"], 0)
        player_state.add_partner(self.store[self.TEST_UID], 12050409, level=1, star=9)
        eq0 = _bag_count(self.store[self.TEST_UID], 206116100)
        d_905_1, st_905_1 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010501, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_905_1[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_905_1, 206116100) - eq0, 1)
        d_905_1_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010501, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_905_1_dup[31103][0]["success"], 0)
        d_905_2_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010501, "infos": [{"key": "get", "value": "2"}]})
        self.assertEqual(d_905_2_blk[31103][0]["success"], 0)
        player_state.add_partner(self.store[self.TEST_UID], 12050410, level=1, star=10)
        d_905_2, st_905_2 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9010501, "infos": [{"key": "get", "value": "2"}]})
        self.assertEqual(d_905_2[31103][0]["success"], 1)
        self.assertGreaterEqual(_bag_count(st_905_2, 210015501), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
