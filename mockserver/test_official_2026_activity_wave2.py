"""2026 Wave 2 full 13-activity protocol, direct-buy & state-machine regression tests.

Covers all 13 Wave 2 items:
  9000002 (超值首充), 9000003 (每日首充), 9000004 (十天登录), 9000005 (重明现世),
  9000006 (冲榜礼包), 9000007 (1元礼包), 9000008 (66连抽), 9000301 (七天目标),
  9000401 (仙灵奇遇), 9000501 (上古秘宝), 9000601 (荣誉圣令),
  9000641/9000651/9000671 (战令扩展), 9000201/9000202 (超值基金68/198).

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


class Official2026Wave2Tests(unittest.TestCase):
    TEST_UID = "__activity_wave2_test__"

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

    def test_01_9000002_first_charge_per_day_and_9000003_strict_2_tiers(self) -> None:
        # 9000002 server_tag_default money_id=900000961 (6 RMB): unlocks tier "6" day 1, day 2 locked until day advances
        d_fc, st1 = self._call(mw._handle_11002_charge_item, 11002, {"id": 900000961})
        self.assertEqual(d_fc[31002][0]["success"], 1)
        self.assertEqual(st1["welfare"]["total_recharge_rmb"], 6)
        d_2_info, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9000002})
        kv2 = {x["key"]: x["value"] for x in d_2_info[31102][0]["infos"]}
        self.assertEqual(set(kv2.keys()), {"6", "30", "100", "200", "all_count"})
        self.assertTrue(kv2["6"].startswith("1#1_2#0_3#0"))
        # Claim day 1 succeeds, grants partner 12050205 into partners (grant_partners=True), same-day 2nd claim blocked!
        p_cnt0 = sum(1 for p in st1.get("partners") or [] if int(p.get("cid", 0) or 0) == 12050205)
        d_2_c1, st_2_c1 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000002, "infos": [{"key": "get", "value": "6"}]})
        self.assertEqual(d_2_c1[31103][0]["success"], 1)
        p_cnt1 = sum(1 for p in st_2_c1.get("partners") or [] if int(p.get("cid", 0) or 0) == 12050205)
        self.assertEqual(p_cnt1 - p_cnt0, 1)
        d_2_c2, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000002, "infos": [{"key": "get", "value": "6"}]})
        self.assertEqual(d_2_c2[31103][0]["success"], 0)

        # 9000003 Daily Charge: strict 2 tiers (12, 56), gift=20 jade + 80 items, cross-day resets 317
        d_317, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 317})
        self.assertEqual(d_317[31002][0]["success"], 1)
        d_3_info, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9000003})
        kv3 = {x["key"]: x["value"] for x in d_3_info[31102][0]["infos"]}
        self.assertEqual(len(kv3["again"].split("_")), 2)
        j0 = _currency(self.store[self.TEST_UID], 200000003)
        d_3_g, st_3g = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000003, "infos": [{"key": "gift", "value": "1"}]})
        self.assertEqual(d_3_g[31103][0]["success"], 1)
        self.assertEqual(_currency(st_3g, 200000003) - j0, 20)
        d_3_t1, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000003, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_3_t1[31103][0]["success"], 1)
        d_3_t1_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000003, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_3_t1_dup[31103][0]["success"], 0)

        day2_dt = datetime.date.today() + datetime.timedelta(days=1)

        class _Day2Date(datetime.date):
            @classmethod
            def today(cls):
                return day2_dt

        with mock.patch("datetime.date", _Day2Date):
            # 9000002 Day 2 unlocked, 9000003 317 re-buyable
            d_2_d2, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000002, "infos": [{"key": "get", "value": "6"}]})
            self.assertEqual(d_2_d2[31103][0]["success"], 1)
            d_317_d2, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 317})
            self.assertEqual(d_317_d2[31002][0]["success"], 1)

    def test_02_9000004_10day_9000005_superman_9000006_9000007_9000008(self) -> None:
        # 9000004 (十天登录, server_tag_default): day 1 claim succeeds, duplicate & unreached day 5 blocked
        d_4_c1, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000004, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_4_c1[31103][0]["success"], 1)
        d_4_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000004, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_4_dup[31103][0]["success"], 0)
        d_4_fut, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000004, "infos": [{"key": "get", "value": "5"}]})
        self.assertEqual(d_4_fut[31103][0]["success"], 0)

        # 9000005 (重明现世): task 1 blocked before stage 70, succeeds when fb_id>=401040010, finish returns "finish#2"
        d_5_pre, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000005, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_5_pre[31103][0]["success"], 0)
        self.store[self.TEST_UID].setdefault("role", {})["fb_id"] = 401040010
        self.store[self.TEST_UID].setdefault("seven_day", {})["day"] = 2
        self.store[self.TEST_UID].setdefault("welfare", {}).setdefault("month_cards", {})["9900104"] = {"active": True}
        for tk in ("1", "2", "3"):
            d_5_tk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000005, "infos": [{"key": "get", "value": tk}]})
            self.assertEqual(d_5_tk[31103][0]["success"], 1)
        cm_cnt0 = sum(1 for p in self.store[self.TEST_UID].get("partners") or [] if int(p.get("cid", 0) or 0) == 12011305)
        d_5_fin, st_5_fin = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000005, "infos": [{"key": "finish", "value": "1"}]})
        self.assertEqual(d_5_fin[31103][0]["success"], 1)
        self.assertEqual(d_5_fin[31103][0]["infos"][0]["value"], "finish#2")
        cm_cnt1 = sum(1 for p in st_5_fin.get("partners") or [] if int(p.get("cid", 0) or 0) == 12011305)
        self.assertEqual(cm_cnt1 - cm_cnt0, 1)

        # 9000006 (gift_n topup=8021, buy_time=2)
        for _ in range(2):
            d_6, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 8021})
            self.assertEqual(d_6[31002][0]["success"], 1)
        d_6_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 8021})
        self.assertEqual(d_6_dup[31002][0]["success"], 0)

        # 9000007 (1元礼包): 11103 checks combat power task=17 (>=100000), 11002 buys 9000007 (200 jade)
        self.store[self.TEST_UID]["role"]["combat"] = 50000
        d_7_pre, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000007, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_7_pre[31103][0]["success"], 0)
        d_7_buy, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 9000007})
        self.assertEqual(d_7_buy[31002][0]["success"], 1)
        self.store[self.TEST_UID]["role"]["combat"] = 250000
        d_7_ok, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000007, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_7_ok[31103][0]["success"], 1)

        # 9000008 (66连抽)
        d_8_get, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000008, "infos": [{"key": "state", "value": "1"}]})
        self.assertEqual(d_8_get[31103][0]["success"], 1)
        d_8_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000008, "infos": [{"key": "state", "value": "1"}]})
        self.assertEqual(d_8_dup[31103][0]["success"], 0)

    def test_03_9000301_seven_goal_and_9000401_9000501_single_task_reply(self) -> None:
        # 9000301 SevenGoal: 11103 returns "{val}#2" (e.g. "10101#2"), and schedule box claim works
        sdt = config_loader.get_table("sevenDayTargetConfig") or {}
        day1_tids = [k for k, v in sdt.items() if isinstance(v, dict) and int(v.get("days", 1) or 1) == 1 and not v.get("price")]
        tid = day1_tids[0]
        # Force condition satisfied (level=60)
        d_sg, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000301, "infos": [{"key": "get", "value": str(tid)}]})
        self.assertEqual(d_sg[31103][0]["success"], 1)
        self.assertEqual(d_sg[31103][0]["infos"][0]["value"], f"{tid}#2")
        d_sg_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000301, "infos": [{"key": "get", "value": str(tid)}]})
        self.assertEqual(d_sg_dup[31103][0]["success"], 0)
        # Verify #47 seven-day progress conditions 233 (xiuluo), 46 (camp_story), 34 (adventure.dispatch_tasks)
        self.store[self.TEST_UID].setdefault("team_fb", {})["xiuluo_used"] = 3
        self.store[self.TEST_UID].setdefault("camp_story", {})["passed"] = {"1": [1, 2, 3]}
        self.store[self.TEST_UID].setdefault("adventure", {})["dispatch_tasks"] = [{"id": 1}, {"id": 2}]
        self.assertGreaterEqual(wh._compute_seven_day_progress(self.store[self.TEST_UID], 233), 3)
        self.assertGreaterEqual(wh._compute_seven_day_progress(self.store[self.TEST_UID], 46), 3)
        self.assertGreaterEqual(wh._compute_seven_day_progress(self.store[self.TEST_UID], 34), 2)

        # 9000401 (仙灵奇遇, exp=[0,70,140,...], not target=1..8) & 9000501: task=234 + repeat claim preserves "#2"
        self.store[self.TEST_UID]["currencies"]["200000015"] = 10
        d_401_info, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9000401})
        kv401 = {x["key"]: x["value"] for x in d_401_info[31102][0]["infos"]}
        self.assertEqual(kv401["level"], "1")  # exp=10 < 70 (lv 2), NOT level 8!
        self.store[self.TEST_UID].setdefault("tasks", {}).setdefault("daily_progress", {})["234"] = 3
        d_401_task, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000401, "infos": [{"key": "task", "value": "70005"}]})
        self.assertEqual(d_401_task[31103][0]["success"], 1)
        t_val = next(x["value"] for x in d_401_task[31103][0]["infos"] if x["key"] == "task")
        self.assertEqual(t_val, "70005#3#2")
        # Duplicate claim on 70005 fails (success=0) while keeping state="2" (never downgrading to "0")
        d_401_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000401, "infos": [{"key": "task", "value": "70005"}]})
        self.assertEqual(d_401_dup[31103][0]["success"], 0)
        t_dup = next(x["value"] for x in d_401_dup[31103][0]["infos"] if x["key"] == "task")
        self.assertEqual(t_dup, "70005#3#2")

        # 9000501 info + recharge push
        d_501_info, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9000501})
        self.assertTrue(any(x["key"] == "addUp" for x in d_501_info[31102][0]["infos"]))

    def test_04_9000201_9000202_date_30d_and_battle_passes_9000601_641_651_671(self) -> None:
        # 9000201 (302) & 9000202 (303): 11102 includes "date" and 11103 caps at 30 days
        for sf_id, rc_id in (("9000201", 302), ("9000202", 303)):
            d_sf, st_sf = self._call(mw._handle_11002_charge_item, 11002, {"id": rc_id})
            self.assertEqual(d_sf[31002][0]["success"], 1)
            self.assertTrue(st_sf["welfare"]["super_funds"][sf_id]["active"])
            d_sf_info, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": int(sf_id)})
            kv_sf = {x["key"]: x["value"] for x in d_sf_info[31102][0]["infos"]}
            self.assertIn("#", kv_sf["date"])
            d_sf_claim, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": int(sf_id), "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_sf_claim[31103][0]["success"], 1)
            d_sf_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": int(sf_id), "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_sf_dup[31103][0]["success"], 0)
            # Cap at 30 claimed days
            self.store[self.TEST_UID]["welfare"]["super_funds"][sf_id]["claimed_days"] = 30
            self.store[self.TEST_UID]["welfare"]["super_funds"][sf_id]["today_claimed"] = False
            d_sf_cap, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": int(sf_id), "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_sf_cap[31103][0]["success"], 0)
        # #47 cross-month reset on 302 preserves super_funds["9000201"]["active"] == True
        st_m = copy.deepcopy(self.store[self.TEST_UID])
        st_m["welfare"]["last_reset_month"] = "2020-01"
        player_state.ensure_welfare_period_resets(st_m)
        self.assertTrue(st_m["welfare"]["super_funds"]["9000201"]["active"])
        self.assertNotIn("302", st_m["welfare"].get("charge_bought") or {})

        # Battle passes: 9000601 (701), 9000641 (741), 9000651 (751/752), 9000671 (755/756)
        for rc_id in (701, 741, 751, 752, 755, 756):
            d_bp, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": rc_id})
            self.assertEqual(d_bp[31002][0]["success"], 1)
            d_bp_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": rc_id})
            self.assertEqual(d_bp_dup[31002][0]["success"], 0)

        for aid in (9000601, 9000641, 9000651, 9000671):
            d_bp_info, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": aid})
            kv_bp = {x["key"]: x["value"] for x in d_bp_info[31102][0]["infos"]}
            self.assertIn("lock", kv_bp)
            d_bp_claim, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": aid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_bp_claim[31103][0]["success"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
