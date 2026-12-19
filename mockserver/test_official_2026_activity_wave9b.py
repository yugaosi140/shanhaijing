"""2026 Wave 9B dedicated activity & 10006 trial boss battle tests.

Covers all Wave 9B IDs strictly in-memory (``persist=False``, isolated UID):
- 4018001 GreepExplore (`round`, 30-tile board, `luck` dice + round transition)
- 4018601 SpringPVE (`#`-joined chapters, `pass`, `first`, `chapter` gate)
- 4018701 NewYearCiFu (`jump=4108638` draw linkage, `target`, `nums` feedback)
- 4018801 Puzzle (20-tile `#`-state, `state` light-up, `get`, `code` exchange)
- 4018901 RedBag (`11143` state/num)
- 4020503 `10006` ActFight trial boss (`50001` + `31102` + `50006`, limit=2 gate)
- 4023507 EliteRecruit (`code_key`, `freeTime`, `is_ten`, item/jade draw)
- 4023606 HeFuTigerNew (35-card board, `item`, `flop`, `next` turn)
- 4023701 DLCRecharge (per-tier `1..N` + trailing `money`, RMB gate, dup block)
- 4098767 QueqiaoShop (`lv`/`dlc` strictly before `item`/`award`, limit & cost check)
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


class Official2026Wave9BTests(unittest.TestCase):
    TEST_UID = "__activity_wave9b_test__"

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

    def test_01_4018001_4018601_4018701_4018801_4018901(self) -> None:
        # 4018001 GreepExplore: luck dice blocked without 203001090, succeeds & moves pos 1->6
        _, m80 = self._info_11143(4018001)
        self.assertEqual(m80["round"], "1")
        self.assertEqual(len(m80["list"].split("_")), 30)
        self.assertEqual(self._award_11103(4018001, "luck", "5")[1]["success"], 0)

        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001090, 1))
        _, r80, st80 = self._award_11103(4018001, "luck", "5")
        self.assertEqual(r80["success"], 1)
        self.assertEqual(_bag_count(st80, 203001090), 0)
        m80_1 = _info_map(r80["infos"])
        self.assertEqual(m80_1["start_num"], "6")
        self.assertEqual(m80_1["choose_num"], "5")
        self.assertIn("6#0", m80_1["list"])

        # 4018601 SpringPVE: #-separated chapter state, chapter gated until all 5 cleared
        _, m86 = self._info_11143(4018601)
        self.assertEqual(m86["state"], "1#0#0#0#0#0#0")
        self.assertEqual(m86["first"], "1")
        self.assertEqual(self._award_11103(4018601, "chapter", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(4018601, "first", "1")[1]["success"], 1)
        for lv in range(1, 6):
            self.assertEqual(self._award_11103(4018601, "pass", str(lv))[1]["success"], 1)
        self.assertEqual(self._award_11103(4018601, "pass", "1")[1]["success"], 0)
        _, r86_ch, _ = self._award_11103(4018601, "chapter", "1")
        self.assertEqual(r86_ch["success"], 1)
        m86_2 = _info_map(r86_ch["infos"])
        self.assertEqual(m86_2["state"], "2#1#0#0#0#0#0")
        self.assertEqual(m86_2["first"], "0")

        # 4018701 NewYearCiFu: linked to jump=4108638 draws
        self.assertEqual(self._award_11103(4018701, "target", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(4018701, "nums", "1")[1]["success"], 0)
        self.store[self.TEST_UID].setdefault("tasks", {}).setdefault("wave6", {}).setdefault("4108638", {})["draws"] = 48
        b37_0 = _bag_count(self.store[self.TEST_UID], 203001137)
        _, r87_t, st87_t = self._award_11103(4018701, "target", "1")
        self.assertEqual(r87_t["success"], 1)
        self.assertEqual(_bag_count(st87_t, 203001137) - b37_0, 8)
        self.assertEqual(self._award_11103(4018701, "target", "1")[1]["success"], 0)

        _, r87_n, st87_n = self._award_11103(4018701, "nums", "1")
        self.assertEqual(r87_n["success"], 1)
        self.assertEqual(_bag_count(st87_n, 203001137) - b37_0, 8 + 9)
        self.assertEqual(_info_map(r87_n["infos"])["nums"], "48#9")
        self.assertEqual(self._award_11103(4018701, "nums", "1")[1]["success"], 0)

        # 4018801 Puzzle: 20 tiles, light cell 0, get task 1, code exchange
        _, m88 = self._info_11143(4018801)
        self.assertEqual(len(m88["state"].split("#")), 20)
        self.assertEqual(self._award_11103(4018801, "state", "0")[1]["success"], 0)
        self.assertEqual(self._award_11103(4018801, "code", "SHORT")[1]["success"], 0)
        _, r88_cd, st88_cd = self._award_11103(4018801, "code", "SHJ2026A")
        self.assertEqual(r88_cd["success"], 1)
        self.assertEqual(_bag_count(st88_cd, 203004001), 1)
        self.assertEqual(self._award_11103(4018801, "code", "SHJ2026A")[1]["success"], 0)

        _, r88_lit, st88_lit = self._award_11103(4018801, "state", "0")
        self.assertEqual(r88_lit["success"], 1)
        self.assertEqual(_bag_count(st88_lit, 203004001), 0)
        self.assertTrue(_info_map(r88_lit["infos"])["state"].startswith("2#0#"))
        j88_0 = _currency(self.store[self.TEST_UID], 200000003)
        _, r88_tk, st88_tk = self._award_11103(4018801, "get", "1")
        self.assertEqual(r88_tk["success"], 1)
        self.assertEqual(_currency(st88_tk, 200000003) - j88_0, 200)
        self.assertEqual(self._award_11103(4018801, "get", "1")[1]["success"], 0)

        # 4018901 RedBag info
        _, m89 = self._info_11143(4018901)
        self.assertEqual(m89["state"], "1")
        self.assertEqual(m89["num"], "3")

    def test_02_4020503_10006_and_4023507_4023606_4023701_4098767(self) -> None:
        # 4020503 via 10006: 2 daily boss fights emit 50001+31102+50006, 3rd blocked (only 31102)
        d_f1, _ = self._call(wh._handle_10006_act_fight, 10006, {"act_id": "4020503", "fight_type": 401})
        self.assertIn(50001, d_f1)
        self.assertIn(31102, d_f1)
        self.assertIn(50006, d_f1)
        self.assertEqual(_info_map(d_f1[31102][0]["infos"])["count"], "1")
        d_f2, _ = self._call(wh._handle_10006_act_fight, 10006, {"act_id": "4020503", "fight_type": 401})
        self.assertEqual(_info_map(d_f2[31102][0]["infos"])["count"], "0")
        d_f3, _ = self._call(wh._handle_10006_act_fight, 10006, {"act_id": "4020503", "fight_type": 401})
        self.assertNotIn(50001, d_f3)
        self.assertIn(31102, d_f3)

        # 4023507 EliteRecruit
        _, m35 = self._info_11143(4023507)
        self.assertEqual(m35["freeTime"], "0")
        self.assertEqual(m35["is_ten"], "0")
        self.assertEqual(self._award_11103(4023507, "recruit", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(4023507, "item", "12056205")[1]["success"], 1)
        _, r35_f, _ = self._award_11103(4023507, "recruit", "1")
        self.assertEqual(r35_f["success"], 1)
        self.assertEqual(_info_map(r35_f["infos"])["freeTime"], "43200")
        self.store[self.TEST_UID]["currencies"]["200000003"] = 10000
        _, r35_10, st35_10 = self._award_11103(4023507, "recruit", "10")
        self.assertEqual(r35_10["success"], 1)
        self.assertLess(_currency(st35_10, 200000003), 10000)
        self.assertEqual(_info_map(r35_10["infos"])["is_ten"], "1")

        # 4023606 HeFuTigerNew: 35 cards, flop consumes 203002003, next advances turn
        _, m36 = self._info_11143(4023606)
        self.assertEqual(len(m36["state"].split("_")), 35)
        self.assertEqual(self._award_11103(4023606, "flop", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(4023606, "item", "1_1")[1]["success"], 1)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002003, 1))
        _, r36_fl, st36_fl = self._award_11103(4023606, "flop", "1")
        self.assertEqual(r36_fl["success"], 1)
        self.assertEqual(_bag_count(st36_fl, 203002003), 0)
        m36_fl = _info_map(r36_fl["infos"])
        self.assertEqual(m36_fl["times"], "1")
        self.assertTrue(m36_fl["state"].startswith("1#1#"))
        _, r36_nx, _ = self._award_11103(4023606, "next", "1")
        self.assertEqual(r36_nx["success"], 1)
        self.assertEqual(_info_map(r36_nx["infos"])["turn"], "2")

        # 4023701 DLCRecharge: trailing "money", RMB gate & dup block
        raw37, _ = self._info_11143(4023701)
        self.assertEqual(raw37[-1]["key"], "money")
        self.assertEqual(self._award_11103(4023701, "get", "1#101#1")[1]["success"], 0)
        self.store[self.TEST_UID].setdefault("welfare", {})["total_recharge_rmb"] = 100
        b61_0 = _bag_count(self.store[self.TEST_UID], 203001061)
        _, r37_ok, st37_ok = self._award_11103(4023701, "get", "1#101#1")
        self.assertEqual(r37_ok["success"], 1)
        self.assertEqual(_bag_count(st37_ok, 203001061) - b61_0, 1)
        self.assertEqual(_info_map(r37_ok["infos"])["1"], "101#1#2")
        self.assertEqual(self._award_11103(4023701, "get", "1#101#1")[1]["success"], 0)

        # 4098767 QueqiaoShop: `lv` & `dlc` strictly before `item` & `award`
        raw98, _ = self._info_11143(4098767)
        keys98 = [it["key"] for it in raw98]
        self.assertLess(max(keys98.index("lv"), keys98.index("dlc")), min(keys98.index("item"), keys98.index("award")))
        self.assertEqual(self._award_11103(4098767, "buy", "1#1#1")[1]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002202, 13))
        j98_0 = _currency(self.store[self.TEST_UID], 200000003)
        _, r98_b, st98_b = self._award_11103(4098767, "buy", "1#1#1")
        self.assertEqual(r98_b["success"], 1)
        self.assertEqual(_bag_count(st98_b, 203002202), 0)
        self.assertEqual(_currency(st98_b, 200000003) - j98_0, 1314)
        self.assertIn("1#1#0", _info_map(r98_b["infos"])["item"])
        self.assertEqual(self._award_11103(4098767, "buy", "1#1#1")[1]["success"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
