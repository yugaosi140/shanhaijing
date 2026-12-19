"""2026 Wave 7 full-chain end-to-end activity & recharge regression suite.

Verifies the complete lifecycle across waves:
  recharge -> linked progression (first charge / cumulative / funds / battle pass / month cards)
  -> reward claiming & bag/currency delivery -> cost & purchase limit checks
  -> duplicate claim/buy rejection -> cross-day/week/month resets -> JSON reload persistence.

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

import player_state
import proto_schema
from handlers import mail_welfare_handlers as mw
from handlers import recruit_handlers as rh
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


class Official2026Wave7E2ETests(unittest.TestCase):
    TEST_UID = "__activity_wave7_e2e__"

    def setUp(self) -> None:
        self.json_store: dict[str, str] = {}
        base = player_state._build_initial_state(self.TEST_UID)
        player_state.ensure_welfare_period_resets(base)
        base["role"]["level"] = 60
        base["role"]["open_day"] = 1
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

    def test_01_wave1_full_chain_recharge_claim_reset_and_reload(self) -> None:
        # Step 1: Recharge chain (9900102 growth fund 301 [98 RMB] + 9900105 pack 305 [30 RMB] + 9900106 pack 1050112 [12 RMB])
        # Total RMB = 140 >= 30 and >= 98 -> auto-activates 9900103 (荣耀订阅) & 9900104 (至尊订阅)
        st0 = json.loads(self.json_store[self.TEST_UID])
        jade0 = _currency(st0, 200000003)
        d301, st_301 = self._call(mw._handle_11002_charge_item, 11002, {"id": 301})
        self.assertEqual(d301[31002][0]["success"], 1)
        self.assertTrue(st_301["welfare"]["month_cards"]["9900103"]["active"])
        self.assertTrue(st_301["welfare"]["month_cards"]["9900104"]["active"])
        self.assertEqual(st_301["welfare"]["growth_fund_bought"]["9900102"], 1)
        self.assertEqual(_currency(st_301, 200000003) - jade0, 3600 + 6000)

        d305, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 305})
        self.assertEqual(d305[31002][0]["success"], 1)
        d112, st_rc = self._call(mw._handle_11002_charge_item, 11002, {"id": 1050112})
        self.assertEqual(d112[31002][0]["success"], 1)
        self.assertEqual(st_rc["welfare"]["total_recharge_rmb"], 140)
        self.assertGreater(int(st_rc["role"]["vip_exp"]), 0)

        # Step 2: Claim across Wave 1 activities & verify exact deliveries + duplicate blocking
        # 9900101 Sign-in Day 1 + Recharge Double
        d_s1, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}]})
        self.assertEqual(d_s1[31103][0]["success"], 1)
        d_s1_dbl, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}]})
        self.assertEqual(d_s1_dbl[31103][0]["success"], 1)
        d_s1_3rd, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}]})
        self.assertEqual(d_s1_3rd[31103][0]["success"], 0)

        # 9900102 lv10 claim + duplicate block
        d_gf, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900102, "infos": [{"key": "get", "value": "10"}]})
        self.assertEqual(d_gf[31103][0]["success"], 1)
        d_gf_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900102, "infos": [{"key": "get", "value": "10"}]})
        self.assertEqual(d_gf_dup[31103][0]["success"], 0)

        # 9900103 & 9900104 daily claim + duplicate block
        for mcid in (9900103, 9900104):
            d_mc, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": mcid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_mc[31103][0]["success"], 1)
            d_mc_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": mcid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_mc_dup[31103][0]["success"], 0)

        # 9900105 & 9900106 free tier "0" claim + duplicate block
        for wpid in (9900105, 9900106):
            d_wp, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": wpid, "infos": [{"key": "get", "value": "0"}]})
            self.assertEqual(d_wp[31103][0]["success"], 1)
            d_wp_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": wpid, "infos": [{"key": "get", "value": "0"}]})
            self.assertEqual(d_wp_dup[31103][0]["success"], 0)

        # Step 3: Simulate JSON reload consistency before and after cross-day / cross-week / cross-month rollover
        reloaded = player_state.load_player_with_resets(self.TEST_UID, persist=False)
        self.assertEqual(reloaded["welfare"]["total_recharge_rmb"], 140)
        self.assertEqual(reloaded["welfare"]["month_cards"]["9900104"]["claimed_days"], 1)
        self.assertIn("10", reloaded["welfare"]["growth_fund_claimed"]["9900102"])

        next_month_dt = datetime.date.today() + datetime.timedelta(days=35)

        class _NextMonthDate(datetime.date):
            @classmethod
            def today(cls):
                return next_month_dt

        with mock.patch("datetime.date", _NextMonthDate):
            # Month cards daily reset -> Day 2 claim succeeds; 9900105/9900106 limits reset -> 1050112 buyable again!
            d_mc2, st_m2 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9900103, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_mc2[31103][0]["success"], 1)
            self.assertEqual(st_m2["welfare"]["month_cards"]["9900103"]["claimed_days"], 2)
            d_112_ren, st_ren = self._call(mw._handle_11002_charge_item, 11002, {"id": 1050112})
            self.assertEqual(d_112_ren[31002][0]["success"], 1)
            self.assertEqual(st_ren["welfare"]["welfare_pack_bought"]["9900106"]["1"], 1)
            # One-time Growth Fund 301 remains blocked after rollover
            d_301_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 301})
            self.assertEqual(d_301_dup[31002][0]["success"], 0)

    def test_02_wave2_to_wave5_linked_recharge_shop_and_persistence(self) -> None:
        # Linked recharge 501 (3000401) pushes 3000301/3000501/9000401/9000501 & sets total_rmb=30
        d_501, st1 = self._call(mw._handle_11002_charge_item, 11002, {"id": 501})
        self.assertEqual(d_501[31002][0]["success"], 1)
        pushed = {p["id"] for p in d_501.get(31102, [])}
        self.assertTrue({3000401, 3000301, 3000501, 9000401, 9000501}.issubset(pushed))
        self.assertEqual(st1["welfare"]["total_recharge_rmb"], 30)

        # Shop 9101 (3000201) currency deduction + bag delivery + limit guard
        def _seed_200000101(st: dict) -> None:
            st.setdefault("currencies", {})["200000101"] = 120

        player_state.mutate_player(self.TEST_UID, _seed_200000101)
        d_shop, st_s = self._call(sb._handle_11402_buyshop, 11402, {"id": 9101001, "num": 1, "type": 2})
        self.assertEqual(d_shop[31402][0]["success"], 1)
        self.assertEqual(_currency(st_s, 200000101), 20)
        self.assertGreaterEqual(_bag_count(st_s, 203000007), 1)

        # Battle pass 9000641 (741) + 9000201 (302) unlock & reload persistence
        d_741, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 741})
        self.assertEqual(d_741[31002][0]["success"], 1)
        d_302, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 302})
        self.assertEqual(d_302[31002][0]["success"], 1)
        reloaded = player_state.load_player(self.TEST_UID)
        self.assertEqual(reloaded["welfare"]["shengling_unlocked"]["9000641"], 1)
        self.assertTrue(reloaded["welfare"]["super_funds"]["9000201"]["active"])

    def test_03_wave6_to_wave9_chain_recharge_rank_and_reload(self) -> None:
        # 1) Wave 6: 4017101 draws (cost 203001049) unlock cross-act 4017201 + 4105172 gashapon free/paid & rotation
        d_4171_sel, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4017101, "infos": [{"key": "item", "value": "0"}]})
        self.assertEqual(d_4171_sel[31103][0]["success"], 1)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001049, 10))
        d_4171, st_4171 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4017101, "infos": [{"key": "get", "value": "10"}]})
        self.assertEqual(d_4171[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_4171, 203001049), 0)
        m310_0 = _bag_count(st_4171, 202000310)
        d_4172_ok, st_4172 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4017201, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_4172_ok[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_4172, 202000310) - m310_0, 2)
        d_4172_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4017201, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_4172_dup[31103][0]["success"], 0)

        self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4105172, "infos": [{"key": "select", "value": "200000003#100"}]})
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002275, 1))
        d_g1, st_g1 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4105172, "infos": [{"key": "draw", "value": "1"}]})
        self.assertEqual(d_g1[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_g1, 203002275), 1)
        d_g2, st_g2 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4105172, "infos": [{"key": "draw", "value": "1"}]})
        self.assertEqual(d_g2[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_g2, 203002275), 0)

        # 2) Wave 8: ZhuChuang 11138 PK / 11139 vote + 11142 boss anti-replay
        d_zc, _ = self._call(rh._handle_11138_zhuchuang_pk, 11138, {"act_id": 4070064, "main_id": 4070064})
        self.assertIn(31138, d_zc)
        self.assertIn("_", d_zc[31138][0]["team_info"])
        self.assertIn("#", d_zc[31138][0]["team_info"])
        d_vt, _ = self._call(rh._handle_11139_zhuchuang_vote, 11139, {"act_id": 4070064, "main_id": 4070064, "team_id": "86", "type": 1})
        self.assertIn(31139, d_vt)
        self.assertIn("86#81#", d_vt[31139][0]["team_info"])
        d_zc_vt, _ = self._call(rh._handle_11138_zhuchuang_pk, 11138, {"act_id": 4070064, "main_id": 4070064})
        self.assertEqual(d_zc_vt[31138][0]["vs_id"], "85_86")

        zc_j0 = _currency(json.loads(self.json_store[self.TEST_UID]), 200000003)
        d_bf1, st_bf1 = self._call(rh._handle_11142_zhuchuang_award, 11142, {"act_id": 4070064})
        self.assertIn(50006, d_bf1)
        self.assertEqual(_currency(st_bf1, 200000003) - zc_j0, 300)
        d_bf2, _ = self._call(rh._handle_11142_zhuchuang_award, 11142, {"act_id": 4070065})
        self.assertEqual(d_bf2, {})

        # 3) Wave 9A: 4017601 big -> start (pays 203001133) -> get (consumes pending without extra cost) -> zero-balance block + 11701(type=999)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001133, 1))
        d_76b, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4017601, "infos": [{"key": "big", "value": "0"}]})
        self.assertEqual(d_76b[31103][0]["success"], 1)
        d_76s, st_76s = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4017601, "infos": [{"key": "start", "value": "1"}]})
        self.assertEqual(d_76s[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_76s, 203001133), 0)
        d_76i, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 4017601})
        self.assertEqual({x["key"]: x["value"] for x in d_76i[31102][0]["infos"]}["start"], "1")
        j_76_pre = _currency(st_76s, 200000003)
        d_76g, st_76g = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4017601, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_76g[31103][0]["success"], 1)
        self.assertGreaterEqual(_currency(st_76g, 200000003), j_76_pre)
        self.assertEqual({x["key"]: x["value"] for x in d_76g[31103][0]["infos"]}["start"], "0")
        player_state.mutate_player(self.TEST_UID, lambda st: st["currencies"].__setitem__("200000003", 0))
        d_76g_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4017601, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_76g_blk[31103][0]["success"], 0)

        d_rk999, _ = self._call(tr._handle_11701_rank_list, 11701, {"type": 999, "same_id": 0, "force": 0})
        self.assertIn(31701, d_rk999)
        self.assertEqual(d_rk999[31701][0]["my_rank"]["params"], "16000")

        # 4) Wave 9B & 9C: 10006 act_fight limit (4020503 limit=2) + 11002(9003101) single-pack recharge & reload
        for rem in ("1", "0"):
            d_af, _ = self._call(wh._handle_10006_act_fight, 10006, {"act_id": "4020503", "fight_type": 401})
            self.assertIn(50001, d_af)
            self.assertIn(50006, d_af)
            self.assertEqual({x["key"]: x["value"] for x in d_af[31102][0]["infos"]}["limit"], rem)
        d_af_cap, _ = self._call(wh._handle_10006_act_fight, 10006, {"act_id": "4020503", "fight_type": 401})
        self.assertNotIn(50001, d_af_cap)
        self.assertNotIn(50006, d_af_cap)

        jade0 = _currency(json.loads(self.json_store[self.TEST_UID]), 200000003)
        d_931, st_931 = self._call(mw._handle_11002_charge_item, 11002, {"id": 9003101})
        self.assertEqual(d_931[31002][0]["success"], 1)
        self.assertEqual(st_931["welfare"]["total_recharge_rmb"], 328)
        self.assertGreaterEqual(_currency(st_931, 200000003) - jade0, 3280)
        self.assertGreaterEqual(_bag_count(st_931, 201811521), 1)
        d_931_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 9003101})
        self.assertEqual(d_931_dup[31002][0]["success"], 0)

        reloaded = player_state.load_player_with_resets(self.TEST_UID, persist=False)
        self.assertEqual(reloaded["welfare"]["total_recharge_rmb"], 328)
        d_zc_re, _ = self._call(rh._handle_11138_zhuchuang_pk, 11138, {"act_id": 4070064, "main_id": 4070064})
        self.assertEqual(d_zc_re[31138][0]["vs_id"], "85_86")
        self.assertIn("86#81#", d_zc_re[31138][0]["team_info"])

    def test_04_wave10_to_wave11b_chain_resets_guards_and_reload(self) -> None:
        # 1) Wave 10: 11701(type=59) 3-col params, 11002(9800201) single pack, 11002(421020200) XilaFundWindow bulk get
        d_rk59, _ = self._call(tr._handle_11701_rank_list, 11701, {"type": 59, "same_id": 0, "force": 0})
        self.assertIn(31701, d_rk59)
        self.assertEqual(len(str(d_rk59[31701][0]["my_rank"]["params"]).split("_")), 3)

        d_980, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 9800201})
        self.assertEqual(d_980[31002][0]["success"], 1)
        d_980_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 9800201})
        self.assertEqual(d_980_dup[31002][0]["success"], 0)

        d_422_rc, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 421020200})
        self.assertEqual(d_422_rc[31002][0]["success"], 1)
        d_422_i, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 4210202})
        kv_422 = {x["key"]: x["value"] for x in d_422_i[31102][0]["infos"]}
        self.assertEqual(kv_422["isRecharge"], "1")
        d_422_g, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4210202, "infos": [{"key": "get", "value": ""}]})
        self.assertEqual(d_422_g[31103][0]["success"], 1)
        d_422_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4210202, "infos": [{"key": "get", "value": ""}]})
        self.assertEqual(d_422_dup[31103][0]["success"], 0)

        # 2) Wave 11A: 9900110 Lifetime Card (60100014 in head_frames only, NOT in 50006/bag + daily mail) + 4210201 + 9000055 + 4018393
        d_lt, st_lt = self._call(mw._handle_11002_charge_item, 11002, {"id": 9900110})
        self.assertEqual(d_lt[31002][0]["success"], 1)
        self.assertTrue(st_lt["welfare"]["lifetime_cards"]["9900110"]["active"])
        self.assertIn(60100014, [int(x) for x in st_lt.get("head_frames", [])])
        self.assertEqual(_bag_count(st_lt, 60100014), 0)
        award_cids_lt = {str(e["key"]) for pkt in d_lt.get(50006, []) for e in pkt.get("cid_list", [])}
        self.assertNotIn("60100014", award_cids_lt)
        today_str = time.strftime("%Y-%m-%d")
        self.assertTrue(any(m.get("id") == f"lifetime_9900110_{today_str}" for m in st_lt.get("mails", [])))
        d_lt_i, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9900110})
        kv_lt = {x["key"]: x["value"] for x in d_lt_i[31102][0]["infos"]}
        self.assertEqual(kv_lt["state"], "1")
        self.assertEqual(kv_lt["isPayM"], "1")
        d_lt_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 9900110})
        self.assertEqual(d_lt_dup[31002][0]["success"], 0)

        self._call(mw._handle_11002_charge_item, 11002, {"id": 421020100})
        d_421_g, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4210201, "infos": [{"key": "get", "value": ""}]})
        self.assertEqual(d_421_g[31103][0]["success"], 1)
        self._call(mw._handle_11002_charge_item, 11002, {"id": 900001105})
        d_55_ok, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000055, "infos": [{"key": "get", "value": "1_1"}]})
        self.assertEqual(d_55_ok[31103][0]["success"], 1)
        d_55_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000055, "infos": [{"key": "get", "value": "1_2"}]})
        self.assertEqual(d_55_blk[31103][0]["success"], 0)

        # 4018393 free + paid day 1 + duplicate blocks
        egg0 = _bag_count(json.loads(self.json_store[self.TEST_UID]), 203000004)
        d_yx_f, st_yx_f = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4018393, "infos": [{"key": "free", "value": "1"}]})
        self.assertEqual(d_yx_f[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_yx_f, 203000004) - egg0, 1)
        d_yx_fdup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4018393, "infos": [{"key": "free", "value": "1"}]})
        self.assertEqual(d_yx_fdup[31103][0]["success"], 0)
        self._call(mw._handle_11002_charge_item, 11002, {"id": 4018393})
        d_yx_p1, st_yx_p1 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4018393, "infos": [{"key": "state", "value": "1"}]})
        self.assertEqual(d_yx_p1[31103][0]["success"], 1)
        self.assertGreaterEqual(_bag_count(st_yx_p1, 203001092), 1)
        d_yx_pdup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4018393, "infos": [{"key": "state", "value": "1"}]})
        self.assertEqual(d_yx_pdup[31103][0]["success"], 0)

        # 3) Wave 11B: 9000018 daily card, 9000032 first recharge, 8020101 ticket int, 4220301/8013801 anti-exploit guards
        self._call(mw._handle_11002_charge_item, 11002, {"id": 900001801})
        j_18 = _currency(json.loads(self.json_store[self.TEST_UID]), 200000003)
        d_18_g, st_18 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000018, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_18_g[31103][0]["success"], 1)
        self.assertEqual(_currency(st_18, 200000003) - j_18, 50)
        d_18_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000018, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_18_dup[31103][0]["success"], 0)

        self._call(mw._handle_11002_charge_item, 11002, {"id": 9000032})
        d_32_d1, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000032, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_32_d1[31103][0]["success"], 1)
        d_32_d2blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000032, "infos": [{"key": "get", "value": "2"}]})
        self.assertEqual(d_32_d2blk[31103][0]["success"], 0)

        d_802, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 8020101})
        self.assertIn("free", {x["key"]: x["value"] for x in d_802[31102][0]["infos"]})
        d_42203_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4220301, "infos": [{"key": "get", "value": "1_1"}]})
        self.assertEqual(d_42203_blk[31103][0]["success"], 0)
        d_80138_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8013801, "infos": [{"key": "get", "value": "101"}]})
        self.assertEqual(d_80138_blk[31103][0]["success"], 0)
        d_90031_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000031, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_90031_blk[31103][0]["success"], 0)

        # 4) Cross-day (+1 day, open_day=2) & cross-month (+35 days) rollover + JSON reload consistency
        def _bump_open_day(st: dict) -> None:
            st["role"]["open_day"] = 2

        player_state.mutate_player(self.TEST_UID, _bump_open_day)
        next_day_dt = datetime.date.today() + datetime.timedelta(days=1)
        next_day_str = next_day_dt.strftime("%Y-%m-%d")
        real_strftime = time.strftime

        def _next_day_strftime(fmt: str, t=None) -> str:
            if t is None and fmt == "%Y-%m-%d":
                return next_day_str
            return real_strftime(fmt) if t is None else real_strftime(fmt, t)

        class _NextDayDate(datetime.date):
            @classmethod
            def today(cls):
                return next_day_dt

        with mock.patch("datetime.date", _NextDayDate), mock.patch("time.strftime", side_effect=_next_day_strftime):
            d_yx_f2, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4018393, "infos": [{"key": "free", "value": "1"}]})
            self.assertEqual(d_yx_f2[31103][0]["success"], 1)
            d_yx_p2, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4018393, "infos": [{"key": "state", "value": "1"}]})
            self.assertEqual(d_yx_p2[31103][0]["success"], 1)
            d_18_g2, st_18_d2 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000018, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_18_g2[31103][0]["success"], 1)
            self.assertEqual({x["key"]: x["value"] for x in d_18_g2[31103][0]["infos"]}["state"], "1_1")
            d_32_d2, st_32_d2 = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000032, "infos": [{"key": "get", "value": "2"}]})
            self.assertEqual(d_32_d2[31103][0]["success"], 1)
            self.assertGreaterEqual(_bag_count(st_32_d2, 206115100), 1)
            self.assertTrue(st_18_d2["welfare"]["lifetime_cards"]["9900110"]["active"])

        next_month_dt = datetime.date.today() + datetime.timedelta(days=35)

        class _NextMonthDate(datetime.date):
            @classmethod
            def today(cls):
                return next_month_dt

        with mock.patch("datetime.date", _NextMonthDate):
            reloaded = player_state.load_player_with_resets(self.TEST_UID, persist=False)
            self.assertTrue(reloaded["welfare"]["lifetime_cards"]["9900110"]["active"])
            self.assertIn(60100014, [int(x) for x in reloaded.get("head_frames", [])])
            d_lt_m2, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 9900110})
            self.assertEqual(d_lt_m2[31002][0]["success"], 0)



if __name__ == "__main__":
    unittest.main(verbosity=2)
