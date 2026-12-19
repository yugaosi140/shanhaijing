"""2026 Wave 9A dedicated activity & artifact rank protocol tests.

Covers all 11 Wave 9A IDs strictly in-memory (``persist=False``, isolated UID):
- 4017101 XingZhen draw (`50003` `award_type=4017101`, item/jade quota & limit)
- 4017201 XingZhen target (linked directly to 4017101 draw counter)
- 4017301 StarGift (`ActivityStarGiftView`: free claim + `11002` unlock + max formation offset)
- 4017501 Inaugurate (`InaugurateConfig`: select wish, draw, pity/cost, task claim)
- 4017601 Scrape (`ScrapingConfig`: `dlc` strictly before `big`, `start` -> `award`, `get`)
- 4017803 Travel (`TravelConfig`: select up, free draw, free gift `401780301`, prize milestones)
- 4017901 + 11701(type=999) ShenQi artifact rank (`_artifact_total_score` consistency)
- 4105013 QiaoQiao/Compose wish draw (`item` `i0_i1`, `get` `3_1` cost & duplicate/invalid checks)
- 4105102 QiXiOrder 7-day order (`get_award` tabs 1/2/3 & `11002` `410510201` unlock)
- 4105172 Gashapon (`4105172_round`, free draw -> 12th draw `egg=="3"` silver award)
- 4105300 Seven-Day Continuous Recharge (`410530000..410530006` -> `fin_award` `202002403`)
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

import player_state
import proto_schema
from handlers import mail_welfare_handlers as mw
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


def _info_map(infos: list[dict]) -> dict[str, str]:
    return {str(it.get("key", "")): str(it.get("value", "")) for it in infos if isinstance(it, dict)}


class Official2026Wave9ATests(unittest.TestCase):
    TEST_UID = "__activity_wave9a_test__"

    def setUp(self) -> None:
        self.store: dict[str, dict] = {}
        base = player_state._build_initial_state(self.TEST_UID)
        player_state.ensure_welfare_period_resets(base)
        base["role"]["level"] = 100
        base["role"]["open_day"] = 7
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

    def _info_11143(self, act_id: int) -> tuple[list[dict], dict[str, str]]:
        d, _ = self._call(mw._handle_11143_activity_info, 11143, {"id": act_id, "main_id": act_id, "params": 0})
        infos = d[31143][0]["infos"]
        return infos, _info_map(infos)

    def _award_11103(self, act_id: int, key: str, value: str) -> tuple[dict, dict, dict]:
        d, st = self._call(
            wh._handle_11103_get_activity_award,
            11103,
            {"id": act_id, "infos": [{"key": key, "value": value}]},
        )
        return d, d[31103][0], st

    def test_01_4017101_4017201_4017301_xingzhen_and_stargift(self) -> None:
        # 4017201 target "1" (needs 10 draws of 4017101) must fail before drawing
        _, r_pre, _ = self._award_11103(4017201, "get", "1")
        self.assertEqual(r_pre["success"], 0)

        # 4017101 initial state + draw blocked before selecting item
        _, m0 = self._info_11143(4017101)
        self.assertEqual(m0["item"], "0")
        self.assertEqual(m0["times"], "10")
        _, r_nosel, _ = self._award_11103(4017101, "get", "1")
        self.assertEqual(r_nosel["success"], 0)

        _, r_sel, _ = self._award_11103(4017101, "item", "201600401")
        self.assertEqual(r_sel["success"], 1)
        self.assertEqual(_info_map(r_sel["infos"])["item"], "201600401")

        # 10-pull with ticket 203001049 consumes tickets, emits 50003 award_type=4017101, keeps times=10
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001049, 10))
        d_item, r_item, st_item = self._award_11103(4017101, "get", "10")
        self.assertEqual(r_item["success"], 1)
        self.assertEqual(_bag_count(st_item, 203001049), 0)
        self.assertEqual(_info_map(r_item["infos"])["times"], "10")
        self.assertIn(50006, d_item)
        self.assertEqual(d_item[50006][0]["type"], 4017101)
        self.assertGreater(len(d_item[50006][0]["cid_list"]), 0)

        # 10-pull with jade consumes 5000 jade, drains times=0, then extra draw fails
        self.store[self.TEST_UID]["currencies"]["200000003"] = 6000
        _, r_jade, st_jade = self._award_11103(4017101, "get", "10")
        self.assertEqual(r_jade["success"], 1)
        self.assertEqual(_currency(st_jade, 200000003), 1000)
        self.assertEqual(_info_map(r_jade["infos"])["times"], "0")
        _, r_over, _ = self._award_11103(4017101, "get", "1")
        self.assertEqual(r_over["success"], 0)

        # Now 4017201 has 20 >= 10 draws -> claim tier "1" (202000310 x2) & block duplicate
        b0 = _bag_count(self.store[self.TEST_UID], 202000310)
        _, r_t1, st_t1 = self._award_11103(4017201, "get", "1")
        self.assertEqual(r_t1["success"], 1)
        self.assertEqual(_bag_count(st_t1, 202000310) - b0, 2)
        self.assertIn("1#2#10", _info_map(r_t1["infos"])["state"])
        _, r_t1_dup, _ = self._award_11103(4017201, "get", "1")
        self.assertEqual(r_t1_dup["success"], 0)

        # 4017301 StarGift: initial tier 1 free ready, tier 2 blocked; claim free + 11002 + max offset
        _, m3 = self._info_11143(4017301)
        self.assertEqual(m3["cid"], "15050001")
        self.assertTrue(m3["state"].startswith("1#1#1_2#0#0"))
        _, r_3_hi, _ = self._award_11103(4017301, "get_free", "2")
        self.assertEqual(r_3_hi["success"], 0)

        b3_0 = _bag_count(self.store[self.TEST_UID], 201000051)
        _, r_3_f1, st_3_f1 = self._award_11103(4017301, "get_free", "1")
        self.assertEqual(r_3_f1["success"], 1)
        self.assertEqual(_bag_count(st_3_f1, 201000051) - b3_0, 10)
        self.assertTrue(_info_map(r_3_f1["infos"])["state"].startswith("1#2#1"))
        self.assertEqual(self._award_11103(4017301, "get_free", "1")[1]["success"], 0)

        d_rc, st_rc = self._call(mw._handle_11002_charge_item, 11002, {"id": 401730101})
        self.assertIn(50006, d_rc)
        self.assertEqual(_bag_count(st_rc, 201000051) - _bag_count(st_3_f1, 201000051), 50)
        _, m3_rc = self._info_11143(4017301)
        self.assertTrue(m3_rc["state"].startswith("1#2#2"))

        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 15050002, 1))
        _, m3_max = self._info_11143(4017301)
        self.assertEqual(m3_max["max"], "1")
        self.assertIn("_2#1#", m3_max["state"])
        self.assertEqual(self._award_11103(4017301, "get_free", "2")[1]["success"], 1)

    def test_02_4017501_4017601_4017803_inaugurate_scrape_travel(self) -> None:
        # 4017501 InaugurateConfig
        _, m5 = self._info_11143(4017501)
        self.assertEqual(m5["select"], "0")
        self.assertEqual(self._award_11103(4017501, "recruit", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(4017501, "select", "1")[1]["success"], 1)

        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001134, 3))
        _, r5_d, st5_d = self._award_11103(4017501, "recruit", "1")
        self.assertEqual(r5_d["success"], 1)
        self.assertEqual(_bag_count(st5_d, 203001134), 2)
        self.assertEqual(_info_map(r5_d["infos"])["cont"], "1")
        self.assertEqual(self._award_11103(4017501, "get", "8")[1]["success"], 0)

        # Unlock task 8 (sort=6: donate_total >= 15) and claim once
        self.store[self.TEST_UID].setdefault("guild", {})["donate_total"] = 15
        _, r5_t, st5_t = self._award_11103(4017501, "get", "8")
        self.assertEqual(r5_t["success"], 1)
        self.assertEqual(_bag_count(st5_t, 203001134), 5)
        self.assertEqual(self._award_11103(4017501, "get", "8")[1]["success"], 0)

        # 4017601 ScrapingConfig: `dlc` MUST appear strictly before `big`
        raw6, m6 = self._info_11143(4017601)
        keys6 = [it["key"] for it in raw6]
        self.assertLess(keys6.index("dlc"), keys6.index("big"))
        self.assertEqual(m6["big"], "-1")
        self.assertEqual(self._award_11103(4017601, "start", "1")[1]["success"], 0)

        self.assertEqual(self._award_11103(4017601, "big", "0")[1]["success"], 1)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001133, 2))
        _, r6_s, st6_s = self._award_11103(4017601, "start", "1")
        self.assertEqual(r6_s["success"], 1)
        self.assertEqual(_bag_count(st6_s, 203001133), 1)
        self.assertEqual(_info_map(r6_s["infos"])["start"], "1")

        _, r6_a, st6_a = self._award_11103(4017601, "award", "1")
        self.assertEqual(r6_a["success"], 1)
        self.assertEqual(_bag_count(st6_a, 203001133), 1)
        m6_a = _info_map(r6_a["infos"])
        self.assertEqual(m6_a["start"], "0")
        self.assertIn("award", m6_a)
        self.assertIn("award_print", m6_a)

        # 4017601 #130 pending settlement check: after start (consumes 1), calling get settles pending without double-charging
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001133, 2))
        _, r6_s2, st6_s2 = self._award_11103(4017601, "start", "1")
        self.assertEqual(r6_s2["success"], 1)
        self.assertEqual(_bag_count(st6_s2, 203001133), 2)
        _, r6_g, st6_g = self._award_11103(4017601, "get", "1")
        self.assertEqual(r6_g["success"], 1)
        self.assertEqual(_bag_count(st6_g, 203001133), 2)
        self.assertEqual(_info_map(r6_g["infos"])["start"], "0")
        self.assertIn("award", _info_map(r6_g["infos"]))
        self.assertEqual(_info_map(r6_g["infos"])["cost"], "5")

        # 4017803 TravelConfig
        _, m8 = self._info_11143(4017803)
        self.assertEqual(m8["free"], "1")
        self.assertEqual(self._award_11103(4017803, "recruit", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(4017803, "select", "1")[1]["success"], 1)

        _, r8_f, _ = self._award_11103(4017803, "recruit", "1")
        self.assertEqual(r8_f["success"], 1)
        m8_f = _info_map(r8_f["infos"])
        self.assertEqual(m8_f["free"], "0")
        self.assertEqual(m8_f["cont"], "1")
        self.assertEqual(m8_f["last_big"], "99")

        j8_0 = _currency(self.store[self.TEST_UID], 200000003)
        _, r8_g, st8_g = self._award_11103(4017803, "gift", "0")
        self.assertEqual(r8_g["success"], 1)
        self.assertEqual(_currency(st8_g, 200000003) - j8_0, 50)
        self.assertTrue(_info_map(r8_g["infos"])["shop_state"].startswith("0#1#2"))
        self.assertEqual(self._award_11103(4017803, "gift", "0")[1]["success"], 0)

        # Milestone 20 blocked at draws=1, succeeds once draws=20
        self.assertEqual(self._award_11103(4017803, "get", "20")[1]["success"], 0)
        self.store[self.TEST_UID].setdefault("tasks", {}).setdefault("wave6", {}).setdefault("4017803", {})["draws"] = 20
        _, r8_p, _ = self._award_11103(4017803, "get", "20")
        self.assertEqual(r8_p["success"], 1)
        self.assertTrue(_info_map(r8_p["infos"])["label_state"].startswith("20#2"))
        self.assertEqual(self._award_11103(4017803, "get", "20")[1]["success"], 0)

    def test_03_4017901_artifact_rank_11701(self) -> None:
        # 4017901 + 11701(type=999) shenqi artifact rank sync
        init_sq = tr._artifact_total_score(self.store[self.TEST_UID])
        self.assertEqual(init_sq, 16000)
        _, m9_init = self._info_11143(4017901)
        d_rk_init, _ = self._call(tr._handle_11701_rank_list, 11701, {"type": 999, "same_id": 0, "force": 0})
        self.assertEqual(m9_init["score"], str(init_sq))
        self.assertEqual(int(d_rk_init[31701][0]["my_rank"]["params"]), init_sq)

        self.store[self.TEST_UID]["shenqi"] = {}
        _, m9_0 = self._info_11143(4017901)
        d_rk0, _ = self._call(tr._handle_11701_rank_list, 11701, {"type": 999, "same_id": 0, "force": 0})
        self.assertEqual(m9_0["score"], "0")
        self.assertEqual(int(d_rk0[31701][0]["my_rank"]["params"]), 0)

        self.store[self.TEST_UID]["shenqi"] = {
            "unlocked": ["1"],
            "levels": {"1": 2},
            "stars": {"1": 1},
            "awakes": {"1": 1},
        }
        expected_sq = 15000 + 2 * 1000 + 1 * 2500 + 1 * 3000
        _, m9_1 = self._info_11143(4017901)
        d_rk1, _ = self._call(tr._handle_11701_rank_list, 11701, {"type": 999, "same_id": 0, "force": 0})
        self.assertEqual(m9_1["score"], str(expected_sq))
        self.assertEqual(int(d_rk1[31701][0]["my_rank"]["params"]), expected_sq)

    def test_04_4105013_4105102_4105172_4105300(self) -> None:
        # 4105013 Compose wish draw
        _, m13 = self._info_11143(4105013)
        self.assertEqual(m13["big"], "-1_-1")
        self.assertEqual(self._award_11103(4105013, "get", "3_1")[1]["success"], 0)
        self.assertEqual(self._award_11103(4105013, "item", "0_1")[1]["success"], 1)
        self.assertEqual(self._award_11103(4105013, "get", "3_1")[1]["success"], 0)

        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002215, 5))
        d13, r13, st13 = self._award_11103(4105013, "get", "3_1")
        self.assertEqual(r13["success"], 1)
        self.assertEqual(_bag_count(st13, 203002215), 0)
        self.assertIn(50003, d13)

        # 4105102 QiXiOrder 7-day order
        _, m02 = self._info_11143(4105102)
        self.assertEqual(m02["buy"], "0#0")
        self.assertEqual(self._award_11103(4105102, "get_award", "2")[1]["success"], 0)
        f_0 = _bag_count(self.store[self.TEST_UID], 202001150)
        _, r02_1, st02_1 = self._award_11103(4105102, "get_award", "1")
        self.assertEqual(r02_1["success"], 1)
        self.assertGreater(_bag_count(st02_1, 202001150), f_0)
        self.assertEqual(self._award_11103(4105102, "get_award", "1")[1]["success"], 0)

        self._call(mw._handle_11002_charge_item, 11002, {"id": 410510201})
        self.assertTrue(_info_map(self._info_11143(4105102)[0])["buy"].startswith("1#"))
        h_0 = _bag_count(self.store[self.TEST_UID], 202000321)
        _, r02_2, st02_2 = self._award_11103(4105102, "get_award", "2")
        self.assertEqual(r02_2["success"], 1)
        self.assertGreater(_bag_count(st02_2, 202000321), h_0)
        self.assertEqual(self._award_11103(4105102, "get_award", "2")[1]["success"], 0)

        # 4105172 Gashapon: free draw + silver egg at 12th draw
        _, m72 = self._info_11143(4105172)
        self.assertEqual(m72["num"], "20")
        self.assertEqual(m72["free"], "1")
        self.assertEqual(self._award_11103(4105172, "big", "1#0")[1]["success"], 1)
        _, r72_1, _ = self._award_11103(4105172, "draw", "1")
        self.assertEqual(r72_1["success"], 1)
        self.assertEqual(_info_map(r72_1["infos"])["free"], "0")
        self.assertEqual(_info_map(r72_1["infos"])["num"], "19")

        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002275, 11))
        with mock.patch.object(wh.random, "random", return_value=0.99):
            self.assertEqual(self._award_11103(4105172, "draw", "10")[1]["success"], 1)
            _, r72_12, st72_12 = self._award_11103(4105172, "draw", "1")
        self.assertEqual(r72_12["success"], 1)
        self.assertEqual(_info_map(r72_12["infos"])["egg"], "3")
        # 11 spent + 4 granted back from silver_award on draw #12
        self.assertEqual(_bag_count(st72_12, 203002275), 4)

        # 4105300 Seven-Day Continuous Recharge -> fin_award 202002403 x25
        _, m30 = self._info_11143(4105300)
        self.assertEqual(m30["award_state"], "0")
        self.assertEqual(self._award_11103(4105300, "get", "0")[1]["success"], 0)

        for rc in range(410530000, 410530007):
            d_b, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": rc})
            self.assertIn(50006, d_b)
        _, m30_ready = self._info_11143(4105300)
        self.assertEqual(m30_ready["award_state"], "1")

        f30_0 = _bag_count(self.store[self.TEST_UID], 202002403)
        _, r30_fin, st30_fin = self._award_11103(4105300, "get", "0")
        self.assertEqual(r30_fin["success"], 1)
        self.assertEqual(_bag_count(st30_fin, 202002403) - f30_0, 25)
        self.assertEqual(_info_map(r30_fin["infos"])["award_state"], "2")
        self.assertEqual(self._award_11103(4105300, "get", "0")[1]["success"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
