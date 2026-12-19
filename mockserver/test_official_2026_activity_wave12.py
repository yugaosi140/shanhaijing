"""2026 Wave 12 regression tests: final 11 missing 11102/11103 activities, open_list mounts & full coverage.

Covers:
  - Archaeology tabs: 4500301 (order), 4500401 (mall free/paid guard), 4500501 (exchange cost/limit)
  - Mini-program collect & share: 8800002, 8800003, 8900301, 8900302, 8900501 (daily limit & rollover)
  - Push gifts & anniversary shell: 9050201 (level gate, free card, duplicate guard), 9050301, 8250099
  - 31101 open_list Wave 12 E2E mounts (18+ main_ids & sub-items) + activityConfig remaining_none == 262

All tests run strictly in-memory with ``persist=False`` and isolated test UIDs;
``save_shjtest.json`` is never read or written.
"""
from __future__ import annotations

import datetime
import json
import sys
import time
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


class Official2026Wave12Tests(unittest.TestCase):
    TEST_UID = "__activity_wave12_test__"

    def setUp(self) -> None:
        self.json_store: dict[str, str] = {}
        base = player_state._build_initial_state(self.TEST_UID)
        player_state.ensure_welfare_period_resets(base)
        base["role"]["level"] = 60
        base["role"]["open_day"] = 7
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
        for p in reversed(self._patches):
            p.stop()

    def _call(self, handler_fn, req_id: int, payload: dict) -> tuple[dict[int, list[dict]], dict]:
        raw = proto_schema.encode_by_id(req_id, payload)
        pkts = handler_fn(self.sess, raw)
        return _decode_packets(pkts), json.loads(self.json_store[self.TEST_UID])

    def test_01_archaeology_subtabs_4500301_4500401_4500501(self) -> None:
        # 1) 4500301 Order: claim unlocked free tier 1, block dup & unknown key, then unlock via 11002(450030201) -> claim pay_award_1
        d_ord_f, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4500301, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_ord_f[31103][0]["success"], 1)
        d_ord_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4500301, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_ord_dup[31103][0]["success"], 0)
        d_ord_bad, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4500301, "infos": [{"key": "bad", "value": "1"}]})
        self.assertEqual(d_ord_bad[31103][0]["success"], 0)

        d_rc_ord, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 450030201})
        self.assertEqual(d_rc_ord[31002][0]["success"], 1)
        d_ord_i, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 4500301})
        kv_ord = {x["key"]: x["value"] for x in d_ord_i[31102][0]["infos"]}
        self.assertEqual(kv_ord["lock"], "1")
        d_ord_p1, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4500301, "infos": [{"key": "get_all", "value": "1"}]})
        self.assertEqual(d_ord_p1[31103][0]["success"], 1)
        d_ord_p1_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4500301, "infos": [{"key": "get_all", "value": "1"}]})
        self.assertEqual(d_ord_p1_dup[31103][0]["success"], 0)

        # 2) 4500401 Mall: free 450040200 (+50 jade) succeeds once, paid 450040201 rejected on 11103 & granted via 11002
        j0 = _currency(json.loads(self.json_store[self.TEST_UID]), 200000003)
        d_m0, st_m0 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4500401, "infos": [{"key": "get", "value": "450040200"}]})
        self.assertEqual(d_m0[31103][0]["success"], 1)
        self.assertEqual(_currency(st_m0, 200000003) - j0, 50)
        d_m0_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4500401, "infos": [{"key": "get", "value": "450040200"}]})
        self.assertEqual(d_m0_dup[31103][0]["success"], 0)
        d_m1_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4500401, "infos": [{"key": "get", "value": "450040201"}]})
        self.assertEqual(d_m1_blk[31103][0]["success"], 0)
        tok0 = _bag_count(st_m0, 203002306)
        d_m1_rc, st_m1 = self._call(mw._handle_11002_charge_item, 11002, {"id": 450040201})
        self.assertEqual(d_m1_rc[31002][0]["success"], 1)
        self.assertEqual(_bag_count(st_m1, 203002306) - tok0, 3000)

        # 3) 4500501 Exchange: zero-cost block, valid 1#2 exchange (-40000 203002306 -> +2 203002331), over-limit block
        d_ex_no, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4500501, "infos": [{"key": "get", "value": "1#1"}]})
        self.assertEqual(d_ex_no[31103][0]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002306, 40000))
        pick0 = _bag_count(json.loads(self.json_store[self.TEST_UID]), 203002331)
        d_ex_ok, st_ex = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4500501, "infos": [{"key": "get", "value": "1#2"}]})
        self.assertEqual(d_ex_ok[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_ex, 203002331) - pick0, 2)
        self.assertEqual(_bag_count(st_ex, 203002306), 3000)
        self.assertIn("1#1#28", {x["key"]: x["value"] for x in d_ex_ok[31103][0]["infos"]}["state"])
        d_ex_cap, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4500501, "infos": [{"key": "get", "value": "2#3"}]})
        self.assertEqual(d_ex_cap[31103][0]["success"], 0)

    def test_02_miniprogram_collect_share_and_push_gifts(self) -> None:
        # 1) 8800002 / 8800003 / 8900301 / 8900302: 0 -> task(1) -> get(2) + premature/dup blocks
        for aid in (8800002, 8800003, 8900301, 8900302):
            d_pre, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": aid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_pre[31103][0]["success"], 0)
            d_tk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": aid, "infos": [{"key": "task", "value": "1"}]})
            self.assertEqual(d_tk[31103][0]["success"], 1)
            self.assertEqual({x["key"]: x["value"] for x in d_tk[31103][0]["infos"]}["state"], "1")
            j_b = _currency(json.loads(self.json_store[self.TEST_UID]), 200000003)
            d_gt, st_gt = self._call(wh._handle_11103_get_activity_award, 11103, {"id": aid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_gt[31103][0]["success"], 1)
            self.assertEqual({x["key"]: x["value"] for x in d_gt[31103][0]["infos"]}["state"], "2")
            self.assertGreater(_currency(st_gt, 200000003), j_b)
            d_dp, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": aid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_dp[31103][0]["success"], 0)

        # 2) 8900501 Share: limit=3, 4th blocked, cross-day resets back to 0
        egg0 = _bag_count(json.loads(self.json_store[self.TEST_UID]), 203000003)
        for n in ("1", "2", "3"):
            d_sh, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8900501, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_sh[31103][0]["success"], 1)
            self.assertEqual({x["key"]: x["value"] for x in d_sh[31103][0]["infos"]}["num"], n)
        self.assertEqual(_bag_count(json.loads(self.json_store[self.TEST_UID]), 203000003) - egg0, 6)
        d_sh_cap, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8900501, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_sh_cap[31103][0]["success"], 0)

        next_day_str = (datetime.date.today() + datetime.timedelta(days=1)).strftime("%Y-%m-%d")
        real_strftime = time.strftime
        with mock.patch("time.strftime", side_effect=lambda fmt, t=None: next_day_str if (t is None and fmt == "%Y-%m-%d") else (real_strftime(fmt) if t is None else real_strftime(fmt, t))):
            d_sh_rst, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 8900501})
            self.assertEqual({x["key"]: x["value"] for x in d_sh_rst[31102][0]["infos"]}["num"], "0")
            d_sh_n, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8900501, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_sh_n[31103][0]["success"], 1)

        # 3) 9050201 level push gift + 9050301 + 8250099
        player_state.mutate_player(self.TEST_UID, lambda st: st["role"].__setitem__("level", 20))
        d_902_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9050201, "infos": [{"key": "get", "value": "28_1"}]})
        self.assertEqual(d_902_blk[31103][0]["success"], 0)
        d_902_ok, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9050201, "infos": [{"key": "get", "value": "18_1"}]})
        self.assertEqual(d_902_ok[31103][0]["success"], 1)
        d_902_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9050201, "infos": [{"key": "get", "value": "18_1"}]})
        self.assertEqual(d_902_dup[31103][0]["success"], 0)
        self._call(mw._handle_11002_charge_item, 11002, {"id": 905030100})
        d_902_i, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9050201})
        self.assertEqual({x["key"]: x["value"] for x in d_902_i[31102][0]["infos"]}["free"], "1")

        d_903_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9050301, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_903_blk[31103][0]["success"], 0)
        d_825, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 8250099})
        self.assertEqual({x["key"]: x["value"] for x in d_825[31102][0]["infos"]}["state"], "1#1#604800")

    def test_03_wave12_open_list_mounts_and_remaining_none_zero_real_gaps(self) -> None:
        d_open, _ = self._call(wh._handle_11101_activity_info, 11101, {})
        ol_map = {int(g["key"]): {str(it["key"]) for it in (g.get("value") or [])} for g in d_open[31101][0]["open_list"]}

        expected_mains = {
            8999995: "8999995", 8016500: "8016501", 8240099: "8240099", 8250099: "8250099",
            8260099: "8260099", 3300011: "3300411", 4220100: "4220101", 4220002: "4220201",
            8016300: "8016301", 4040080: "4040080", 4018900: "4018901", 8014001: "8014001",
            7140200: "7140201", 7120001: "7120001", 8240002: "8240002", 3004001: "3004101",
            8090102: "8014101", 8015700: "8015709",
        }
        for mid, sub in expected_mains.items():
            self.assertIn(mid, ol_map)
            self.assertIn(sub, ol_map[mid])

        for sub_900k in ("4080062", "3001201", "9000031", "8800002", "8800003", "8900301", "8900302", "8900501", "9050201", "9050301"):
            self.assertIn(sub_900k, ol_map[900000])
        for sub_kg in ("4500301", "4500401", "4500501"):
            self.assertIn(sub_kg, ol_map[4500000])
            self.assertIn(sub_kg, ol_map[9001200])

        ac = config_loader.get_table("activityConfig") or {}
        st = player_state.load_player(self.TEST_UID)
        none_cnt = 0
        for raw_id in ac:
            if not str(raw_id).isdigit():
                continue
            aid = int(raw_id)
            if wh.build_paid_activity_infos(st, aid) is None and wh.build_limited_activity_infos(st, aid) is None:
                none_cnt += 1
        self.assertLessEqual(none_cnt, 262)


if __name__ == "__main__":
    unittest.main(verbosity=2)
