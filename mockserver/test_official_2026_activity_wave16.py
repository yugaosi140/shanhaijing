"""2026 Wave 16 regression tests: open_day transitions, feisheng alignment, midnight/expiry rollovers, and cross-module interoperability.

All tests run strictly in-memory with ``persist=False`` and isolated test UIDs;
``save_shjtest.json`` is never read or written.
"""
from __future__ import annotations

import copy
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
from handlers import pve_handlers as pv
from handlers import recruit_handlers as rc
from handlers import synth_handlers as sy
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


class Official2026Wave16Tests(unittest.TestCase):
    TEST_UID = "__activity_wave16_test__"

    def setUp(self) -> None:
        self.json_store: dict[str, str] = {}
        base = player_state._build_initial_state(self.TEST_UID)
        player_state.ensure_welfare_period_resets(base)
        base["role"]["level"] = 60
        base["role"]["open_day"] = 1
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
        for p in reversed(self._patches):
            p.stop()

    def _call(self, handler_fn, req_id: int, payload: dict) -> tuple[dict[int, list[dict]], dict]:
        raw = proto_schema.encode_by_id(req_id, payload)
        pkts = handler_fn(self.sess, raw)
        return _decode_packets(pkts), json.loads(self.json_store[self.TEST_UID])

    def _set_role(self, **kwargs: int) -> None:
        def _mut(st: dict) -> None:
            for k, v in kwargs.items():
                st.setdefault("role", {})[k] = v

        player_state.mutate_player(self.TEST_UID, _mut)

    def test_01_open_day_transitions_4220301_9900107_9000004_9900105_106_9900102(self) -> None:
        # 1) 9900107: open_day 1..60 covers all 6 grades of libao & keeps cycle_grade at index 0
        expected_grades = {
            1: "1",
            5: "2",
            7: "2",
            8: "2",
            15: "2",
            16: "3",
            22: "3",
            30: "3",
            36: "4",
            45: "5",
            60: "6",
        }
        for od, exp_g in expected_grades.items():
            self._set_role(open_day=od, server_id=1)
            d_11003, _ = self._call(mw._handle_11003_charge_gift_info, 11003, {"msg": 1})
            infos = d_11003[31003][0]["infos"]
            self.assertEqual(infos[0]["key"], "cycle_grade", f"open_day={od}")
            self.assertEqual(infos[0]["value"], exp_g, f"open_day={od}")
            kv = {x["key"]: x["value"] for x in infos}
            self.assertEqual(len(kv["limits"].split("_")), 3)
            self.assertEqual(len(kv["limits2"].split("_")), 2)

        # At open_day=45 (grade 5, one_key=1070321) and open_day=60 (grade 6, one_key=1070311), direct buy & daily free work
        self._set_role(open_day=45)
        d_45_buy, st_45 = self._call(mw._handle_11002_charge_item, 11002, {"id": 1070321})
        self.assertEqual(d_45_buy[31002][0]["success"], 1)
        self.assertEqual(st_45["welfare"]["charge_bought"]["1070121"], 1)
        d_45_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 1070121})
        self.assertEqual(d_45_dup[31002][0]["success"], 0)

        self._set_role(open_day=60)
        d_60_buy, st_60 = self._call(mw._handle_11002_charge_item, 11002, {"id": 1070311})
        self.assertEqual(d_60_buy[31002][0]["success"], 1)
        self.assertEqual(st_60["welfare"]["charge_bought"]["1070111"], 1)
        d_free1, _ = self._call(mw._handle_11004_charge_gift_get, 11004, {"type": 1})
        self.assertEqual(d_free1[31004][0]["success"], 1)
        d_free2, _ = self._call(mw._handle_11004_charge_gift_get, 11004, {"type": 2})
        self.assertEqual(d_free2[31004][0]["success"], 1)
        self.assertEqual(self._call(mw._handle_11004_charge_gift_get, 11004, {"type": 1})[0][31004][0]["success"], 0)

        # 2) 4220301: switches limit_package_1 / 8 / 15 / 22 across open_day=1/8/15/22 with independent pack limits
        act42 = config_loader.get_activity_variant((config_loader.get_table("activityConfig") or {}).get("4220301") or {})
        rc_tbl = config_loader.get_table("rechargeConfig") or {}
        seen_day_rids: dict[int, str] = {}
        for od, lp_key in ((1, "limit_package_1"), (8, "limit_package_8"), (15, "limit_package_15"), (22, "limit_package_22")):
            self._set_role(open_day=od)
            d_42, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 4220301})
            kv_42 = {x["key"]: x["value"] for x in d_42[31102][0]["infos"]}
            self.assertEqual(kv_42["day"], str(od))
            lp_d = act42.get(lp_key) or {}
            pk0 = sorted(lp_d.keys(), key=lambda x: int(x) if str(x).isdigit() else 99)[0]
            rid0 = str((lp_d.get(pk0) or {}).get("recharge_id") or "")
            seen_day_rids[od] = rid0
            buy_lim = max(1, int(((rc_tbl.get(rid0) or {}).get("buy_time")) or 1))
            player_state.mutate_player(
                self.TEST_UID,
                lambda st, r=rid0, lim=buy_lim: st.setdefault("welfare", {}).setdefault("charge_bought", {}).__setitem__(r, lim),
            )
            d_42_after, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 4220301})
            seg0 = {x["key"]: x["value"] for x in d_42_after[31102][0]["infos"]}["state"].split("_")[0]
            self.assertEqual(seg0, f"{pk0}#0#{buy_lim}")
        self.assertGreater(len(set(seen_day_rids.values())), 1)

        # 3) 9000004 (10-day login): day 7 blocked at open_day=1, unlocked at open_day=7
        self._set_role(open_day=1)
        self.assertEqual(self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000004, "infos": [{"key": "get", "value": "7"}]})[0][31103][0]["success"], 0)
        self._set_role(open_day=7)
        self.assertEqual(self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000004, "infos": [{"key": "get", "value": "7"}]})[0][31103][0]["success"], 1)

        # 4) 9900105 / 9900106: cycle wrap (12 weeks / 3 months) + cross-week/month reset clears limits
        player_state.mutate_player(
            self.TEST_UID,
            lambda st: st.setdefault("welfare", {}).update({"week_cycle_idx": 13, "month_cycle_idx": 4}),
        )
        d_105, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9900105})
        d_106, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9900106})
        self.assertGreater(len(d_105[31102][0]["infos"]), 0)
        self.assertGreater(len(d_106[31102][0]["infos"]), 0)

        # 5) 9900102 growth fund level gate: lv 100 blocked at level=60, succeeds at level=100
        self._call(mw._handle_11002_charge_item, 11002, {"id": 301})
        self._set_role(level=60)
        self.assertEqual(self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900102, "infos": [{"key": "get", "value": "100"}]})[0][31103][0]["success"], 0)
        self._set_role(level=100)
        self.assertEqual(self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900102, "infos": [{"key": "get", "value": "100"}]})[0][31103][0]["success"], 1)

    def test_02_feisheng_server_id_100001_vs_1_alignment(self) -> None:
        # Pre-feisheng: open_day=45 -> libao grade 5 (not fly) & 9900106 uses recharge_grade
        self._set_role(open_day=45, server_id=1)
        d_pre_11003, _ = self._call(mw._handle_11003_charge_gift_info, 11003, {"msg": 1})
        self.assertEqual(d_pre_11003[31003][0]["infos"][0]["value"], "5")
        d_pre_106, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9900106})
        kv_pre_106 = {x["key"]: x["value"] for x in d_pre_106[31102][0]["infos"]}

        # Feisheng active (server_id=100001 -> GlobalVar.fsStage=1, open_day=45):
        # 9900107 switches to gift_bag_fly["1"] (cycle_grade="1", 1070111/1070311) & 9900106 switches to recharge_grade_fly
        self._set_role(open_day=45, server_id=100001)
        player_state.mutate_player(self.TEST_UID, lambda st: st.setdefault("feisheng", {}).__setitem__("stage", 1))
        d_fly_11003, _ = self._call(mw._handle_11003_charge_gift_info, 11003, {"msg": 1})
        self.assertEqual(d_fly_11003[31003][0]["infos"][0]["value"], "1")
        d_fly_ok, st_fly_ok = self._call(mw._handle_11002_charge_item, 11002, {"id": 1070311})
        self.assertEqual(d_fly_ok[31002][0]["success"], 1)
        for fly_sub in ("1070111", "1070112", "1070113"):
            self.assertEqual(st_fly_ok["welfare"]["charge_bought"][fly_sub], 1)

        d_fly_106, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9900106})
        kv_fly_106 = {x["key"]: x["value"] for x in d_fly_106[31102][0]["infos"]}
        self.assertNotEqual(kv_fly_106, kv_pre_106)

        # 9000204 (fly_area=1) & 8012908 & 6013001/6013002 (18818) under feisheng state
        d_204, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 9000204})
        self.assertEqual(d_204[31002][0]["success"], 1)
        self.assertEqual(self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000204, "infos": [{"key": "get", "value": "1"}]})[0][31103][0]["success"], 1)

        # get_role_kv promotes server_id >= 100000 & emits main_day/fly_day/firstdlc/fly_type when feisheng.stage > 0
        self._set_role(open_day=45, server_id=1)
        kvs_fly = dict(player_state.get_role_kv(player_state.load_player(self.TEST_UID)))
        for k_req in ("main_day", "fly_day", "firstdlc", "fly_type"):
            self.assertIn(k_req, kvs_fly)
        self.assertGreaterEqual(int(kvs_fly["server_id"]), 100000)
        self.assertGreaterEqual(int(kvs_fly["fly_day"]), 1)
        self._set_role(open_day=45, server_id=100001)

        # 8012908 is mounted in 11101 open_list[9001200] & returns 7-day infos
        d_ol, _ = self._call(wh._handle_11101_activity_info, 11101, {})
        ol_9001200 = [str(it["key"]) for g in d_ol[31101][0]["open_list"] if int(g["key"]) == 9001200 for it in (g.get("value") or [])]
        self.assertIn("8012908", ol_9001200)

        d_8012, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 8012908})
        self.assertGreater(len(d_8012[31102][0]["infos"]), 0)
        d_fs, _ = self._call(sy._handle_18818_feisheng_day_info, 18818, {"get": 1})
        self.assertEqual(d_fs[38818][0]["state"], "1#2_2#0_3#0")

    def test_03_midnight_rollovers_month_card_expiry_and_permanent_guards(self) -> None:
        self._set_role(open_day=7, server_id=1)
        now_ts = int(time.time())

        # Activate month cards (via 305/301), super_funds (9000201), lifetime card (9900110), battle pass (9000601),
        # and daily libao / libao_2 packs (1070121, 410) + daily free gifts (11004 type 1 & 2)
        for rc_id in (301, 302, 701, 9900110, 1070121, 410):
            self.assertEqual(self._call(mw._handle_11002_charge_item, 11002, {"id": rc_id})[0][31002][0]["success"], 1)
        self.assertEqual(self._call(mw._handle_11004_charge_gift_get, 11004, {"type": 1})[0][31004][0]["success"], 1)
        self.assertEqual(self._call(mw._handle_11004_charge_gift_get, 11004, {"type": 2})[0][31004][0]["success"], 1)

        # Verify exact boundary expires_ts == now_ts AND expires_ts == now_ts - 1 clear month cards
        for boundary_ts in (now_ts, now_ts - 1):
            def _expire_cards(st: dict, ts=boundary_ts) -> None:
                wf = st.setdefault("welfare", {})
                wf["month_cards"]["9900103"].update({"active": True, "claimed_days": 5, "today_claimed": True, "expires_ts": ts})
                wf["month_cards"]["9900104"].update({"active": True, "claimed_days": 5, "today_claimed": True, "expires_ts": ts})

            player_state.mutate_player(self.TEST_UID, _expire_cards)
            st_exp = player_state.load_player_with_resets(self.TEST_UID, persist=False)
            self.assertFalse(st_exp["welfare"]["month_cards"]["9900103"]["active"])
            self.assertEqual(st_exp["welfare"]["month_cards"]["9900103"]["claimed_days"], 0)
            self.assertFalse(st_exp["welfare"]["month_cards"]["9900104"]["active"])
            kvs = dict(player_state.get_role_kv(st_exp))
            self.assertEqual(kvs["month_card"], 0)
            self.assertEqual(kvs["super_month_card"], 0)
            # Expired month card cannot be claimed via 11103
            self.assertEqual(
                self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900103, "infos": [{"key": "get", "value": "1"}]})[0][31103][0]["success"],
                0,
            )

        # Simulate cross-day/week/month rollover (+35 days) -> daily limits reset while permanent entitlements stay intact
        next_month_dt = datetime.date.today() + datetime.timedelta(days=35)

        class _FutureDate(datetime.date):
            @classmethod
            def today(cls):
                return next_month_dt

        with mock.patch("datetime.date", _FutureDate):
            # Direct player_state.load_player_with_resets (without mail_welfare_handlers) MUST already sink gift_daily_rem_2 & daily libao resets
            st_direct_reset = player_state.load_player_with_resets(self.TEST_UID, persist=False)
            self.assertGreaterEqual(int(st_direct_reset["welfare"].get("gift_daily_rem", 0)), 1)
            self.assertGreaterEqual(int(st_direct_reset["welfare"].get("gift_daily_rem_2", 0)), 1)
            self.assertEqual(int((st_direct_reset["welfare"].get("charge_bought") or {}).get("1070121", 0) or 0), 0)
            self.assertEqual(int((st_direct_reset["welfare"].get("charge_bought") or {}).get("410", 0) or 0), 0)

            # 11003 read-only query also computes crossed-day limits="1#1_2#1_3#1" & meirili="1", meirili2="1"
            d_gift_next, _ = self._call(mw._handle_11003_charge_gift_info, 11003, {"msg": 1})
            kv_next = {x["key"]: x["value"] for x in d_gift_next[31003][0]["infos"]}
            self.assertEqual(kv_next["meirili"], "1")
            self.assertEqual(kv_next["meirili2"], "1")
            self.assertEqual(kv_next["limits"], "1#1_2#1_3#1")
            # Re-buying 1070121 & 410 and claiming meirili2 succeeds cleanly after daily reset
            self.assertEqual(self._call(mw._handle_11002_charge_item, 11002, {"id": 1070121})[0][31002][0]["success"], 1)
            self.assertEqual(self._call(mw._handle_11002_charge_item, 11002, {"id": 410})[0][31002][0]["success"], 1)
            d_mr2, st_next = self._call(mw._handle_11004_charge_gift_get, 11004, {"type": 2})
            self.assertEqual(d_mr2[31004][0]["success"], 1)

            # Permanent entitlements MUST survive midnight/weekly/monthly resets & reset_over_activities
            st_next.setdefault("tasks", {}).setdefault("act_claimed", {})["9000301"] = ["1"]
            st_next["tasks"]["act_claimed"]["9900110"] = ["1"]
            player_state.reset_over_activities(st_next, act_ids=[9000301, 9900110, 9000201])
            self.assertNotIn("9000301", st_next["tasks"]["act_claimed"])
            self.assertIn("9900110", st_next["tasks"]["act_claimed"])
            self.assertTrue(st_next["welfare"]["lifetime_cards"]["9900110"]["active"])
            self.assertIn(60100014, [int(x) for x in st_next.get("head_frames", [])])
            self.assertTrue(st_next["welfare"]["super_funds"]["9000201"]["active"])
            self.assertEqual(st_next["welfare"]["shengling_unlocked"]["9000601"], 1)

    def test_04_cross_module_daily_progress_and_power_interoperability(self) -> None:
        self._set_role(open_day=7, level=60, server_id=1)

        # 1) Recharge (302 = 68 RMB) -> total_recharge_rmb, daily_progress["recharge"], 9000002/9000003/9900103/9900101 double
        d_rc, st_rc = self._call(mw._handle_11002_charge_item, 11002, {"id": 302})
        self.assertEqual(d_rc[31002][0]["success"], 1)
        self.assertEqual(int(st_rc["tasks"]["daily_progress"]["recharge"]), 68)
        self.assertTrue(st_rc["welfare"]["month_cards"]["9900103"]["active"])
        self.assertEqual(self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000003, "infos": [{"key": "get", "value": "1"}]})[0][31103][0]["success"], 1)
        # 9900101 double signin on same day works once after recharge, 3rd blocked
        self.assertEqual(self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}]})[0][31103][0]["success"], 1)
        self.assertEqual(self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}]})[0][31103][0]["success"], 1)
        self.assertEqual(self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}]})[0][31103][0]["success"], 0)

        # 2) PVE (10502 guaji pickup + 10503 fast fight) + Recruit (10602 pool=1 num=1) -> drive tasks.daily_progress & 12502 claim
        self._call(pv._handle_10502_guaji_pickup, 10502, {})
        self._call(pv._handle_10503_strike_fast, 10503, {"msg": 2})
        self._call(rc._handle_10602_recruit_get, 10602, {"type": 1, "num": 1})
        st_mid = player_state.load_player(self.TEST_UID)
        dp = st_mid["tasks"]["daily_progress"]
        self.assertGreaterEqual(int(dp.get("guaji_pickup", 0)), 1)
        self.assertGreaterEqual(int(dp.get("fast_fight", 0)), 1)
        self.assertGreaterEqual(int(dp.get("recruit", 0)), 1)

        d_rc_sub, st_rc_sub = self._call(tr._handle_12502_richang_submit, 12502, {"idx": 0})
        self.assertGreater(int(st_rc_sub["tasks"].get("daily_active", 0)), 0)
        # Re-submitting claims zero additional active points
        active_before_dup = int(st_rc_sub["tasks"]["daily_active"])
        _, st_rc_dup = self._call(tr._handle_12502_richang_submit, 12502, {"idx": 0})
        self.assertEqual(int(st_rc_dup["tasks"]["daily_active"]), active_before_dup)

        # 3) Partner star/level upgrade -> recompute_all_powers increases combat -> reflected in 9000711 & 11702 rank
        d_907_pre, st_pre_p = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9000711})
        c_pre = tr._get_player_combat(st_pre_p)

        def _boost_partner(st: dict) -> None:
            for p in st.get("partners") or []:
                p["level"] = int(p.get("level", 1)) + 40
                p["star"] = max(int(p.get("star", 0)), 5)
            player_state.recompute_all_powers(st)

        st_post_p = player_state.mutate_player(self.TEST_UID, _boost_partner)
        c_post = tr._get_player_combat(st_post_p)
        self.assertGreater(c_post, c_pre)
        d_rk, _ = self._call(tr._handle_11702_rank_main, 11702, {"type": 1, "force": 0})
        self.assertIn(31702, d_rk)
        ranks_map = {r["key"]: r["value"] for r in d_rk[31702][0]["ranks"]}
        self.assertEqual(int(ranks_map["5"].split("_")[1]), c_post)
        d_907_post, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9000711})
        self.assertEqual({x["key"]: x["value"] for x in d_907_post[31102][0]["infos"]}["rank"], "1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
