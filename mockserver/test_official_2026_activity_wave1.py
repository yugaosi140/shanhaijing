"""2026 Wave 1 welfare hall (9900101~9900106) & variant recharge protocol unit tests.

All tests run strictly in-memory with ``persist=False`` and isolated test UIDs;
``save_shjtest.json`` is never read or written.
"""
from __future__ import annotations

import copy
import datetime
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


class Official2026Wave1Tests(unittest.TestCase):
    TEST_UID = "__activity_wave1_test__"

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

    def test_01_variant_activity_recharge_index_and_extract_rewards(self) -> None:
        # Reset cache to verify fresh variant-only indexing
        mw._ACT_RECHARGE_PACK_INDEX = None
        mw._ACT_RECHARGE_IDS_CACHE = None
        idx = mw._get_activity_recharge_pack_index()
        valid_ids = mw._valid_activity_recharge_ids()

        # 9000002 uses server_tag_default money_id=900000961 (not legacy top-level 1)
        self.assertIn(900000961, valid_ids)
        # 9000006 server_tag_default gift_n uses topup=8011, while server_tag_1 801 must NOT be indexed under 9000006
        self.assertIn(8011, valid_ids)
        self.assertNotIn(9000006, [aid for aid, _lim, _aw in idx.get(801, [])])
        # 9900105 / 9900106 nested cycle & fly recharge_ids are indexed with authoritative limits
        self.assertEqual(mw._activity_pack_limit(305), 3)
        self.assertEqual(mw._activity_pack_limit(1050118), 3)  # ac.limit=3 overrides rc.buy_time=6
        self.assertEqual(mw._activity_pack_limit(1050412), 3)
        self.assertIsInstance(idx, dict)

        # Direct-buy 8011 (9000006 server_tag_default) succeeds up to buy_time=2 and blocks 3rd
        d1, st1 = self._call(mw._handle_11002_charge_item, 11002, {"id": 8011})
        self.assertEqual(d1[31002][0]["success"], 1)
        self.assertGreater(_bag_count(st1, 203000002), 0)
        d2, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 8011})
        self.assertEqual(d2[31002][0]["success"], 1)
        d3, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 8011})
        self.assertEqual(d3[31002][0]["success"], 0)

        # _extract_activity_rewards resolves 2026 variant (9000004 server_tag_default sign_day)
        aw_9000004 = mw._extract_activity_rewards(9000004)
        self.assertTrue(aw_9000004)

    def test_02_9900101_signin_and_resign_idempotency(self) -> None:
        ac = config_loader.get_table("activityConfig")
        day1_aw = config_loader.get_activity_variant(ac["9900101"])["sign_day"]["1"]["award"]
        cid1, qty1 = int(day1_aw[0]), int(day1_aw[1])

        d_info, st0 = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9900101})
        self.assertEqual(d_info[31102][0]["id"], 9900101)
        slist = d_info[31102][0]["infos"][0]["value"].split("_")
        self.assertEqual(len(slist), len(config_loader.get_activity_variant(ac["9900101"])["sign_day"]))
        self.assertEqual(slist[0], "1#1#0")

        before_qty = _bag_count(st0, cid1)
        d_sign, st1 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}]})
        self.assertEqual(d_sign[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st1, cid1) - before_qty, qty1)

        # Duplicate day 1 rejected
        d_dup, st_dup = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}]})
        self.assertEqual(d_dup[31103][0]["success"], 0)
        self.assertEqual(_bag_count(st_dup, cid1), _bag_count(st1, cid1))

        # Normal claim on future day 2 rejected, resign consumes retro_count and succeeds
        d_fut, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "2"}]})
        self.assertEqual(d_fut[31103][0]["success"], 0)
        d_resign, st2 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "resign", "value": "2"}]})
        self.assertEqual(d_resign[31103][0]["success"], 1)
        self.assertEqual(st2["seven_day"]["retro_count"], 2)

        # Daily recharge unlocks 2nd double award (isBuy=1) for already signed day 1, and blocks 3rd claim
        d_chg, st_chg = self._call(mw._handle_11002_charge_item, 11002, {"id": 304})
        self.assertEqual(d_chg[31002][0]["success"], 1)
        d_info_rc, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9900101})
        self.assertEqual(d_info_rc[31102][0]["infos"][0]["value"].split("_")[0], "1#2#1")
        qty_pre_dbl = _bag_count(st_chg, cid1)
        d_dbl, st_dbl = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}]})
        self.assertEqual(d_dbl[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_dbl, cid1) - qty_pre_dbl, qty1)
        self.assertIn("1", st_dbl["seven_day"]["sign_recharge_claimed"])
        d_dbl_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}]})
        self.assertEqual(d_dbl_dup[31103][0]["success"], 0)

        # Cross-day advances sign_days (1 -> 2) and clears sign_recharge_claimed
        day2_dt = datetime.date.today() + datetime.timedelta(days=1)

        class _Day2Date(datetime.date):
            @classmethod
            def today(cls):
                return day2_dt

        with mock.patch("datetime.date", _Day2Date):
            st_day2 = player_state.load_player_with_resets(self.TEST_UID, persist=False)
            self.assertEqual(st_day2["seven_day"]["sign_days"], 2)
            self.assertEqual(st_day2["seven_day"]["sign_recharge_claimed"], [])

    def test_03_9900102_growth_fund_buy_claim_and_next_act(self) -> None:
        ac = config_loader.get_table("activityConfig")
        gf_cfg = config_loader.get_activity_variant(ac["9900102"])
        lv10_aw = gf_cfg["level_award"]["10"]
        expected_jade_lv10 = sum(int(a[1]) for a in lv10_aw if int(a[0]) == 200000003)

        # Claim before buying must fail
        d_pre, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900102, "infos": [{"key": "get", "value": "10"}]})
        self.assertEqual(d_pre[31103][0]["success"], 0)

        # Buy 301 via 11002 -> unlocks 9900102 and pushes 31102
        d_buy, st1 = self._call(mw._handle_11002_charge_item, 11002, {"id": 301})
        self.assertEqual(d_buy[31002][0]["success"], 1)
        self.assertEqual(st1["welfare"]["growth_fund_bought"]["9900102"], 1)
        push_9900102 = [p for p in d_buy.get(31102, []) if p["id"] == 9900102]
        self.assertTrue(push_9900102)
        self.assertIn("10#1#1", push_9900102[0]["infos"][0]["value"])

        # Duplicate 301 purchase blocked
        d_buy_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 301})
        self.assertEqual(d_buy_dup[31002][0]["success"], 0)

        # Claim lv10 -> exact jade added; duplicate & unreached lv100 blocked
        jade_before = _currency(st1, 200000003)
        d_lv10, st2 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900102, "infos": [{"key": "get", "value": "10"}]})
        self.assertEqual(d_lv10[31103][0]["success"], 1)
        self.assertEqual(_currency(st2, 200000003) - jade_before, expected_jade_lv10)
        d_lv10_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900102, "infos": [{"key": "get", "value": "10"}]})
        self.assertEqual(d_lv10_dup[31103][0]["success"], 0)
        d_lv100, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900102, "infos": [{"key": "get", "value": "100"}]})
        self.assertEqual(d_lv100[31103][0]["success"], 0)

        # next_act=9900108 (recharge_id=30101) activates cleanly, and claiming all 9900102 tiers emits 31101 + 31104
        self.store[self.TEST_UID]["role"]["level"] = 200
        last_pkt = {}
        for lv_k in sorted(gf_cfg["level_award"].keys(), key=lambda x: int(x) if str(x).isdigit() else 9999):
            if lv_k == "10":
                continue
            d_lv, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900102, "infos": [{"key": "get", "value": str(lv_k)}]})
            self.assertEqual(d_lv[31103][0]["success"], 1)
            last_pkt = d_lv
        self.assertIn(31101, last_pkt)
        self.assertIn(31104, last_pkt)
        self.assertEqual(last_pkt[31104][0]["act_id"], 9900102)
        next_id = int(gf_cfg["next_act"])
        next_rc = int(config_loader.get_activity_variant(ac[str(next_id)])["recharge_id"])
        d_next, st3 = self._call(mw._handle_11002_charge_item, 11002, {"id": next_rc})
        self.assertEqual(d_next[31002][0]["success"], 1)
        self.assertEqual(st3["welfare"]["growth_fund_bought"][str(next_id)], 1)

    def test_04_9900103_9900104_month_cards_threshold_daily_and_expiry(self) -> None:
        # 68 RMB cumulative (e.g. cid=302 超值基金68) activates 9900103 (>=30) but NOT 9900104 (2026 recharge=98)
        d_68, st_68 = self._call(mw._handle_11002_charge_item, 11002, {"id": 302})
        self.assertEqual(d_68[31002][0]["success"], 1)
        self.assertTrue(st_68["welfare"]["month_cards"]["9900103"]["active"])
        self.assertFalse(st_68["welfare"]["month_cards"].get("9900104", {}).get("active", False))

        # Additional 30 RMB (cid=305) brings total to 98 RMB -> activates 9900104 and grants return_gold (6000 jade)
        jade_before_98 = _currency(st_68, 200000003)
        d_30, st_98 = self._call(mw._handle_11002_charge_item, 11002, {"id": 305})
        self.assertEqual(d_30[31002][0]["success"], 1)
        self.assertTrue(st_98["welfare"]["month_cards"]["9900104"]["active"])
        self.assertGreaterEqual(_currency(st_98, 200000003) - jade_before_98, 6000)

        # 9900104 get_day 3rd column is "1" before first 11103, grants activate["1"] (203000002 x10), then becomes "0"
        d_104_pre, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9900104})
        kv_104_pre = {x["key"]: x["value"] for x in d_104_pre[31102][0]["infos"]}
        self.assertEqual(kv_104_pre["get_day"], "0#1#1")

        # Daily 11103 claim for 9900103 (120 jade) and 9900104 (200 jade + 10 eggs), duplicate blocked
        for mcid, exp_daily in ((9900103, 120), (9900104, 200)):
            st_cur = self.store[self.TEST_UID]
            j0 = _currency(st_cur, 200000003)
            e0 = _bag_count(st_cur, 203000002)
            d_c1, st_after = self._call(wh._handle_11103_get_activity_award, 11103, {"id": mcid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_c1[31103][0]["success"], 1)
            self.assertEqual(_currency(st_after, 200000003) - j0, exp_daily)
            if mcid == 9900104:
                self.assertEqual(_bag_count(st_after, 203000002) - e0, 10)
            d_c2, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": mcid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_c2[31103][0]["success"], 0)
        d_104_post, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9900104})
        kv_104_post = {x["key"]: x["value"] for x in d_104_post[31102][0]["infos"]}
        self.assertEqual(kv_104_post["get_day"], "1#2#0")

        # Cross-day reset -> Day 2 claimable again
        real_today = datetime.date.today()
        day2_dt = real_today + datetime.timedelta(days=1)

        class _Day2Date(datetime.date):
            @classmethod
            def today(cls):
                return day2_dt

        with mock.patch("datetime.date", _Day2Date):
            for mcid in (9900103, 9900104):
                d_d2, st_d2 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": mcid, "infos": [{"key": "get", "value": "1"}]})
                self.assertEqual(d_d2[31103][0]["success"], 1)
                self.assertEqual(st_d2["welfare"]["month_cards"][str(mcid)]["claimed_days"], 2)

        # After 30 days expiry, direct recharge 102 renews 9900103 (and 9900104 if also expired since total_rmb>=98)
        future_ts = time.time() + 31 * 86400
        self.store[self.TEST_UID]["welfare"]["charge_bought"].pop("102", None)
        with mock.patch("time.time", return_value=future_ts):
            st_pre = self.store[self.TEST_UID]
            j_pre = _currency(st_pre, 200000003)
            d_ren, st_ren = self._call(mw._handle_11002_charge_item, 11002, {"id": 102})
            self.assertEqual(d_ren[31002][0]["success"], 1)
            self.assertEqual(st_ren["welfare"]["month_cards"]["9900103"]["claimed_days"], 0)
            self.assertEqual(_currency(st_ren, 200000003) - j_pre, 300 + 3600 + 6000)

    def test_05_9900105_9900106_welfare_packs_limits_and_period_resets(self) -> None:
        # 1) 9900105 free tier 0 (cid=326, money=0, limit=1): no total_recharge_rmb added, props granted, 2nd buy blocked
        d_326, st_326 = self._call(mw._handle_11002_charge_item, 11002, {"id": 326})
        self.assertEqual(d_326[31002][0]["success"], 1)
        self.assertEqual(st_326["welfare"].get("total_recharge_rmb", 0), 0)
        self.assertGreater(_bag_count(st_326, 203001013), 0)
        self.assertEqual(st_326["welfare"]["welfare_pack_bought"]["9900105"]["0"], 1)
        d_326_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 326})
        self.assertEqual(d_326_dup[31002][0]["success"], 0)

        # 2) 9900105 cycle 1 tier 2 (cid=305, limit=3): 3 buys succeed, 4th blocked
        for _ in range(3):
            d_305, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 305})
            self.assertEqual(d_305[31002][0]["success"], 1)
        d_305_4th, st_305 = self._call(mw._handle_11002_charge_item, 11002, {"id": 305})
        self.assertEqual(d_305_4th[31002][0]["success"], 0)
        self.assertEqual(st_305["welfare"]["welfare_pack_bought"]["9900105"]["2"], 3)

        # 3) 9900106 tier 7 (cid=1050118, ac.limit=3 vs rc.buy_time=6): ac.limit=3 is authoritative!
        for _ in range(3):
            d_118, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 1050118})
            self.assertEqual(d_118[31002][0]["success"], 1)
        d_118_4th, st_118 = self._call(mw._handle_11002_charge_item, 11002, {"id": 1050118})
        self.assertEqual(d_118_4th[31002][0]["success"], 0)
        self.assertEqual(st_118["welfare"]["welfare_pack_bought"]["9900106"]["7"], 3)

        # 4) 9900106 recharge_grade_fly shared tier 1 (cid=1050412, limit=3 across 3 fly cycles):
        # Buying once must increment welfare_pack_bought["9900106"]["1"] by 1 (not 3), allowing 3 buys total!
        for i in range(1, 4):
            d_fly, st_fly = self._call(mw._handle_11002_charge_item, 11002, {"id": 1050412})
            self.assertEqual(d_fly[31002][0]["success"], 1)
            self.assertEqual(st_fly["welfare"]["welfare_pack_bought"]["9900106"]["1"], i)
        d_fly_4th, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 1050412})
        self.assertEqual(d_fly_4th[31002][0]["success"], 0)

        # 5) 11102 3-column limit string & 11103 free tier "0" claim (paid tier rejected via 11103)
        d_info_105, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9900105})
        lim_105 = d_info_105[31102][0]["infos"][0]["value"]
        self.assertEqual(d_info_105[31102][0]["infos"][0]["key"], "limit")
        self.assertIn("0#0#1", lim_105)
        self.assertIn("2#0#1", lim_105)
        # Paid tier "1" via 11103 must be blocked
        d_paid_block, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900105, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_paid_block[31103][0]["success"], 0)

        # Free tier "0" of 9900106 via 11103 grants rechargeConfig["1050111"].props and blocks 2nd claim
        j0_106 = _currency(self.store[self.TEST_UID], 200000003)
        d_free_106, st_free_106 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900106, "infos": [{"key": "get", "value": "0"}]})
        self.assertEqual(d_free_106[31103][0]["success"], 1)
        self.assertEqual(_currency(st_free_106, 200000003) - j0_106, 50)
        d_free_106_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900106, "infos": [{"key": "get", "value": "0"}]})
        self.assertEqual(d_free_106_dup[31103][0]["success"], 0)

        # Feisheng (stage=1) switches 9900106 11102 to recharge_grade_fly
        self.store[self.TEST_UID].setdefault("feisheng", {})["stage"] = 1
        d_fly_info, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9900106})
        self.assertIn("1#0#1", d_fly_info[31102][0]["infos"][0]["value"])

        # Cross-week + cross-month rollover resets welfare_pack_bought, charge_bought & advances cycle_idx
        next_month_dt = datetime.date.today() + datetime.timedelta(days=35)

        class _NextMonthDate(datetime.date):
            @classmethod
            def today(cls):
                return next_month_dt

        with mock.patch("datetime.date", _NextMonthDate):
            st_after_rst = player_state.load_player_with_resets(self.TEST_UID, persist=False)
            self.assertNotIn("9900105", st_after_rst["welfare"].get("welfare_pack_bought") or {})
            self.assertNotIn("9900106", st_after_rst["welfare"].get("welfare_pack_bought") or {})
            self.assertNotIn("305", st_after_rst["welfare"].get("charge_bought") or {})
            self.assertNotIn("1050118", st_after_rst["welfare"].get("charge_bought") or {})
            self.assertNotIn("1050412", st_after_rst["welfare"].get("charge_bought") or {})
            self.assertGreaterEqual(int(st_after_rst["welfare"].get("week_cycle_idx", 1)), 2)
            self.assertGreaterEqual(int(st_after_rst["welfare"].get("month_cycle_idx", 1)), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
