"""2026 Wave 9C & Wave 10 single-pack unified template protocol tests.

Covers strictly in-memory (``persist=False``, isolated UID):
- 9001299 ActivityTarget entrance query (`1*<done>*604800*<sched>`)
- 9001201 / 9001501 New Seven-Day Target (`day`, `done`, `schedule`, `1..7`, `one_key`)
- 9001354 ActWishShop (2-col `#`, `disc=0.9` cost deduction & limit block)
- 9001454 ActWishXunbao (`item`, `get`, `task` daily_active gate)
- 9001701 ActLogInOrder (inverted `0=unclaimed/1=claimed`, `get_all`, `11002` tiers 1 & 2)
- 8030615 ActFatalityAltar (`select_key`, free draw, `50006` `type=8030615`)
- 9003201 XianShiGiftSec (`slot#rem` & `11002` limit)
- 9003401 YunYouChild (`wares_list` free + jade purchase + dup block)
- Wave 10 Single-Pack A/B/C/D templates (`3230001`, `9000007`, `9002011`, `9003101`/`4040015`)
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


class Official2026Wave9CTests(unittest.TestCase):
    TEST_UID = "__activity_wave9c_test__"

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

    def test_01_9001299_9001201_9001354_9001454_9001701(self) -> None:
        # 9001299 entrance query + 9001201 7-day target one_key & schedule
        _, m99 = self._info_11143(9001299)
        self.assertIn("9001201", m99)
        self.assertIn("*604800*", m99["9001201"])

        _, m20 = self._info_11143(9001201)
        self.assertEqual(m20["day"], "7")
        for dk in ("1", "2", "3", "4", "5", "6", "7"):
            self.assertIn(dk, m20)
        _, r20_one, _ = self._award_11103(9001201, "one_key", "1")
        self.assertEqual(r20_one["success"], 1)
        _, m20_after = self._info_11143(9001201)
        done_val = int(m20_after["done"])
        self.assertGreater(done_val, 0)
        first_mv = m20_after["schedule"].split("_")[0].split("#")[0]
        if done_val >= int(first_mv):
            _, r20_box, _ = self._award_11103(9001201, "schedule", first_mv)
            self.assertEqual(r20_box["success"], 1)
            self.assertEqual(self._award_11103(9001201, "schedule", first_mv)[1]["success"], 0)

        # 9001354 ActWishShop: discount=0.9 charges 90 instead of 100
        _, m35 = self._info_11143(9001354)
        self.assertEqual(m35["disc"], "0.9")
        self.assertTrue(m35["state"].startswith("1#10"))
        self.assertEqual(self._award_11103(9001354, "buy", "1#1")[1]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001099, 90))
        b500_0 = _bag_count(self.store[self.TEST_UID], 205000500)
        _, r35_b, st35_b = self._award_11103(9001354, "buy", "1#1")
        self.assertEqual(r35_b["success"], 1)
        self.assertEqual(_bag_count(st35_b, 203001099), 0)
        self.assertEqual(_bag_count(st35_b, 205000500) - b500_0, 5)
        self.assertTrue(_info_map(r35_b["infos"])["state"].startswith("1#9"))

        # 9001454 ActWishXunbao
        _, m45 = self._info_11143(9001454)
        self.assertEqual(m45["times"], "1")
        self.assertEqual(self._award_11103(9001454, "get", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(9001454, "task", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(9001454, "item", "203000002")[1]["success"], 1)
        self.store[self.TEST_UID].setdefault("tasks", {})["daily_active"] = 100
        _, r45_tk, st45_tk = self._award_11103(9001454, "task", "1")
        self.assertEqual(r45_tk["success"], 1)
        self.assertEqual(_bag_count(st45_tk, 203001098), 1)
        self.assertEqual(self._award_11103(9001454, "task", "1")[1]["success"], 0)
        _, r45_g, st45_g = self._award_11103(9001454, "get", "1")
        self.assertEqual(r45_g["success"], 1)
        self.assertEqual(_bag_count(st45_g, 203001098), 0)

        # 9001701 ActLogInOrder: inverted semantics (0=unclaimed, 1=claimed) & 11002 tiers
        _, m70 = self._info_11143(9001701)
        self.assertEqual(m70["lock"], "0#0")
        self.assertTrue(m70["state"].startswith("1#0#0#0"))
        _, r70_f, _ = self._award_11103(9001701, "get_all", "1")
        self.assertEqual(r70_f["success"], 1)
        self.assertTrue(_info_map(r70_f["infos"])["state"].startswith("1#1#0#0"))
        self.assertEqual(self._award_11103(9001701, "get_all", "1")[1]["success"], 0)

        self._call(mw._handle_11002_charge_item, 11002, {"id": 801640301})
        self.assertEqual(self._info_11143(9001701)[1]["lock"], "1#0")
        _, r70_h1, _ = self._award_11103(9001701, "get_all", "1")
        self.assertEqual(r70_h1["success"], 1)
        self.assertTrue(_info_map(r70_h1["infos"])["state"].startswith("1#1#1#0"))

        self._call(mw._handle_11002_charge_item, 11002, {"id": 801640302})
        self.assertEqual(self._info_11143(9001701)[1]["lock"], "1#1")
        _, r70_h2, _ = self._award_11103(9001701, "get_all", "1")
        self.assertEqual(r70_h2["success"], 1)
        self.assertTrue(_info_map(r70_h2["infos"])["state"].startswith("1#1#1#1"))
        self.assertEqual(self._award_11103(9001701, "get_all", "1")[1]["success"], 0)

    def test_02_8030615_9003201_9003401_and_wave10_single_packs(self) -> None:
        # 8030615 ActFatalityAltar: item selection + free draw emits 50006 type=8030615
        _, m85 = self._info_11143(8030615)
        self.assertEqual(m85["select_key"], "-1")
        self.assertEqual(self._award_11103(8030615, "get", "1")[1]["success"], 0)
        self.assertEqual(self._award_11103(8030615, "item", "203001199")[1]["success"], 1)
        d85, r85, _ = self._award_11103(8030615, "get", "1")
        self.assertEqual(r85["success"], 1)
        self.assertEqual(_info_map(r85["infos"])["free_time"], "1")
        self.assertEqual(d85[50006][0]["type"], 8030615)

        # 9003201 XianShiGiftSec: 11002 decrements slot rem 1->0 and blocks repeat
        _, m32 = self._info_11143(9003201)
        self.assertTrue(m32["state"].startswith("1#1"))
        d32_b, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 900320101})
        self.assertIn(50006, d32_b)
        self.assertTrue(self._info_11143(9003201)[1]["state"].startswith("1#0"))
        self.assertNotIn(50006, self._call(mw._handle_11002_charge_item, 11002, {"id": 900320101})[0])

        # 9003401 YunYouChild: free index 0 + jade 980 index 1 + dup block
        _, m34 = self._info_11143(9003401)
        self.assertTrue(m34["state"].startswith("0#1_1#1"))
        _, r34_0, _ = self._award_11103(9003401, "get", "0")
        self.assertEqual(r34_0["success"], 1)
        self.assertEqual(self._award_11103(9003401, "get", "0")[1]["success"], 0)
        self.store[self.TEST_UID]["currencies"]["200000003"] = 500
        self.assertEqual(self._award_11103(9003401, "get", "1")[1]["success"], 0)
        self.store[self.TEST_UID]["currencies"]["200000003"] = 1000
        _, r34_1, st34_1 = self._award_11103(9003401, "get", "1")
        self.assertEqual(r34_1["success"], 1)
        self.assertEqual(_currency(st34_1, 200000003), 20)
        self.assertTrue(_info_map(r34_1["infos"])["state"].startswith("0#2_1#2"))

        # Wave 10 Single-Pack A/B/C/D templates via 11143 + 11002 limit guard
        templates = [
            (3230001, 322000201, {"state": "0#0"}, {"state": "1#1"}),      # A: TianJiGe
            (9800201, 9800201, {"limit": "1"}, {"limit": "0"}),            # B: later_days LimitGift
            (9002011, 2011, {"num": "1", "state": "1"}, {"num": "0", "state": "2"}),  # C: topup
            (9003101, 9003101, {"state": "1"}, {"state": "2"}),            # D: single pack
        ]
        for aid, rcid, before_kv, after_kv in templates:
            _, m_pre = self._info_11143(aid)
            for k, v in before_kv.items():
                self.assertEqual(m_pre[k], v, f"aid={aid} key={k}")
            d_buy, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": rcid})
            self.assertIn(50006, d_buy, f"11002 failed for aid={aid} rc={rcid}")
            _, m_post = self._info_11143(aid)
            for k, v in after_kv.items():
                self.assertEqual(m_post[k], v, f"aid={aid} post key={k}")
            self.assertNotIn(50006, self._call(mw._handle_11002_charge_item, 11002, {"id": rcid})[0])

        # Verify unified single-pack builder hits >= 628 rows cleanly
        ac = config_loader.get_table("activityConfig") or {}
        rc_cfg = config_loader.get_table("rechargeConfig") or {}
        matched = sum(
            1
            for k, row in ac.items()
            if str(k).isdigit()
            and wh._build_wave10_single_pack_infos(int(k), config_loader.get_activity_variant(row) or {}, {}, rc_cfg) is not None
        )
        self.assertGreaterEqual(matched, 628)


if __name__ == "__main__":
    unittest.main(verbosity=2)
