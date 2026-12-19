"""2026 Wave 11B P0 (10 families / 16 IDs) & P1 (22 IDs) protocol tests.

Strictly in-memory (``persist=False``, isolated UID ``__activity_wave11b_p0_p1_test__``):
- P0: 3000202, 3001501 (day 6/7 reserve -> day 1 get), 3004101, 3100001,
  4013911 (roll + schedule), 4014011 (refresh + discount buy), 4016901,
  4110101, 5000101, 5101101 (lock + get + get_big)
- P1: 7120001 & 7160101, 7140201, 7140801, 8014001, 8016501, 8017001,
  8020101, 9008001, 9900001 (waiquan + neiquan), 9000018, 9000203, 9000204, 9000035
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


class Official2026Wave11BP0P1Tests(unittest.TestCase):
    TEST_UID = "__activity_wave11b_p0_p1_test__"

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

    def test_01_wave11b_p0_10_families(self) -> None:
        # 1) 3000202 XianShiExcharge & 4) 3100001 ShenQiJiangFu
        self.assertIn("shop", self._info_11143(3000202)[1])
        self.assertEqual(self._info_11143(3100001)[1]["state"], "1")

        # 2) 3001501 XuyuanTreeView (day=6 reserve -> same day blocked -> day=1 get -> dup block)
        self.store[self.TEST_UID].setdefault("tasks", {}).setdefault("wave6", {}).setdefault("3001501", {})["day"] = 6
        _, r_xu_res, _ = self._award_11103(3001501, "reserve", "0")
        self.assertEqual(r_xu_res["success"], 1)
        self.assertEqual(self._award_11103(3001501, "reserve", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(3001501, "get", "1")[1]["success"], 0)
        self.store[self.TEST_UID]["tasks"]["wave6"]["3001501"]["day"] = 1
        _, r_xu_get, _ = self._award_11103(3001501, "get", "1")
        self.assertEqual(r_xu_get["success"], 1)
        self.assertTrue(_info_map(r_xu_get["infos"])["state"].startswith("0#2#"))
        self.assertEqual(self._award_11103(3001501, "get", "1")[1]["success"], 0)

        # 3) 3004101 XianlvRaffleView: free draw then broke blocked
        self.assertEqual(self._info_11143(3004101)[1]["free"], "0")
        _, r_xl_f, _ = self._award_11103(3004101, "draw", "1")
        self.assertEqual(r_xl_f["success"], 1)
        self.assertEqual(_info_map(r_xl_f["infos"])["free"], "43200")
        self.store[self.TEST_UID]["currencies"]["200000003"] = 0
        self.assertEqual(self._award_11103(3004101, "draw", "1")[1]["success"], 0)

        # 5) 4013911 TotalConsumeTurntableView: roll consumes 203001021, schedule "1000" unlocks at 1000
        self.assertEqual(self._award_11103(4013911, "roll", "1")[1]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001021, 1))
        _, r_tt, st_tt = self._award_11103(4013911, "roll", "1")
        self.assertEqual(r_tt["success"], 1)
        self.assertEqual(_bag_count(st_tt, 203001021), 0)
        self.assertIn("award", _info_map(r_tt["infos"]))
        self.assertEqual(self._award_11103(4013911, "get", "1000")[1]["success"], 0)
        self.store[self.TEST_UID].setdefault("welfare", {})["total_consume_diamond"] = 1000
        _, r_tts, _ = self._award_11103(4013911, "get", "1000")
        self.assertEqual(r_tts["success"], 1)
        self.assertGreater(_bag_count(self.store[self.TEST_UID], 203001021), 0)
        self.assertEqual(self._award_11103(4013911, "get", "1000")[1]["success"], 0)

        # 6) 4014011 XianYuDiscountGiftView: free refresh & paid buy
        _, r_dg_ref, _ = self._award_11103(4014011, "refresh", "1")
        self.assertEqual(r_dg_ref["success"], 1)
        self.assertEqual(_info_map(r_dg_ref["infos"])["freeCount"], "0")
        self.store[self.TEST_UID]["currencies"]["200000003"] = 50000
        _, r_dg_buy, st_dg_buy = self._award_11103(4014011, "get", "0")
        self.assertEqual(r_dg_buy["success"], 1)
        self.assertLess(_currency(st_dg_buy, 200000003), 50000)

        # 7) 4016901 ActivityFazhenView: free draw
        _, r_fz, _ = self._award_11103(4016901, "draw", "1")
        self.assertEqual(r_fz["success"], 1)
        self.assertEqual(_info_map(r_fz["infos"])["free"], "0")
        self.assertIn("get", _info_map(r_fz["infos"]))

        # 8) 4110101 ActGreekGetView: big("0"), cost_1 item draw
        self.assertEqual(self._award_11103(4110101, "big", "0")[1]["success"], 1)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001060, 1))
        _, r_gk, st_gk = self._award_11103(4110101, "get", "1")
        self.assertEqual(r_gk["success"], 1)
        self.assertEqual(_bag_count(st_gk, 203001060), 0)
        self.assertEqual(_info_map(r_gk["infos"])["num"], "1")

        # 9) 5000101 EliteRecruitView
        self.assertEqual(self._award_11103(5000101, "item", "0")[1]["success"], 1)
        _, r_50, _ = self._award_11103(5000101, "recruit", "1")
        self.assertEqual(r_50["success"], 1)
        self.assertEqual(_info_map(r_50["infos"])["awardPro"], "1")
        self.assertIn("recruit", _info_map(r_50["infos"]))

        # 10) 5101101 ActFormationWishGetView: get consumes 203001102
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001102, 1))
        _, r_51, st_51 = self._award_11103(5101101, "get", "1")
        self.assertEqual(r_51["success"], 1)
        self.assertEqual(_bag_count(st_51, 203001102), 0)
        self.assertIn("get", _info_map(r_51["infos"]))

    def test_02_wave11b_p1_topics_and_direct_buy_funds(self) -> None:
        # 7120001 & 7160101
        for aid_inv in (7120001, 7160101):
            self.assertEqual(self._award_11103(aid_inv, "invited", "1")[1]["success"], 1)
            self.assertEqual(self._award_11103(aid_inv, "invited", "1")[1]["success"], 0)
            self.assertEqual(self._award_11103(aid_inv, "one_key", "1")[1]["success"], 1)
            self.assertEqual(self._award_11103(aid_inv, "one_key", "1")[1]["success"], 0)

        # 7140201 CrazyThousand: ten -> get -> round 2
        self.assertEqual(self._award_11103(7140201, "ten", "1")[1]["success"], 1)
        p0 = len(self.store[self.TEST_UID].get("partners") or [])
        _, r_fk, st_fk = self._award_11103(7140201, "get", "1")
        self.assertEqual(r_fk["success"], 1)
        self.assertEqual(len(st_fk.get("partners") or []) - p0, 10)
        self.assertTrue(_info_map(r_fk["infos"])["round"].startswith("2_"))

        # 7140801 NeZha
        self.assertEqual(self._award_11103(7140801, "get_base", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(7140801, "get_base", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(7140801, "guess", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(7140801, "get", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(7140801, "get", "1")[1]["success"], 0)

        # 8014001, 8016501, 8017001, 8020101
        self.assertEqual(self._award_11103(8014001, "code", "NY8014001")[1]["success"], 1)
        self.assertEqual(self._award_11103(8016501, "camp", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(8016501, "camp", "2")[1]["success"], 0)
        self.assertEqual(self._award_11103(8016501, "get", "1")[1]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001144, 1))
        _, r_865, st_865 = self._award_11103(8016501, "get", "1")
        self.assertEqual(r_865["success"], 1)
        self.assertEqual(_bag_count(st_865, 203001144), 0)
        self.assertEqual(self._award_11103(8017001, "get", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(8017001, "get", "1")[1]["success"], 0)
        self.store[self.TEST_UID]["currencies"]["200000003"] = 1000
        _, r_82, st_82 = self._award_11103(8020101, "buycost", "1")
        self.assertEqual(r_82["success"], 1)
        self.assertEqual(_info_map(r_82["infos"])["buy"], "2")
        self.assertLess(_currency(st_82, 200000003), 1000)

        # 9008001 & 9900001 DunHuang
        self.assertEqual(self._award_11103(9008001, "0-100", "30")[1]["success"], 1)
        self.assertEqual(self._award_11103(9008001, "0-100", "30")[1]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001148, 1))
        self.assertEqual(self._award_11103(9900001, "big", "0")[1]["success"], 1)
        _, r_dh, st_dh = self._award_11103(9900001, "get", "1")
        self.assertEqual(r_dh["success"], 1)
        self.assertEqual(_bag_count(st_dh, 203001148), 0)
        self.assertEqual(_info_map(r_dh["infos"])["lucky"], "10_0")

        # 9000018, 9000203, 9000204, 9000035
        self.assertEqual(self._award_11103(9000018, "get", "1")[1]["success"], 0)
        self._call(mw._handle_11002_charge_item, 11002, {"id": 900001801})
        self.assertEqual(self._award_11103(9000018, "get", "1")[1]["success"], 1)
        self.assertEqual(self._award_11103(9000018, "get", "1")[1]["success"], 0)

        self.assertEqual(self._award_11103(9000203, "get", "1")[1]["success"], 0)
        self._call(mw._handle_11002_charge_item, 11002, {"id": 30301})
        self.assertEqual(self._info_11143(9000203)[1]["state"], "1")
        self.assertEqual(self._award_11103(9000203, "get", "1")[1]["success"], 1)

        self._call(mw._handle_11002_charge_item, 11002, {"id": 9000204})
        self.assertEqual(self._info_11143(9000204)[1]["state"], "1")
        self.assertIn("1#0#1#0#2#0#3#0", self._info_11143(9000035)[1]["state"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
