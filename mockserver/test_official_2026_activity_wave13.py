"""2026 Wave 13 regression tests: 11559 anti-exploit, 11003/11004/11002 2026 libao, and Wave 13 20-UI open_list.

All tests run strictly in-memory with ``persist=False`` and isolated test UIDs;
``save_shjtest.json`` is never read or written.
"""
from __future__ import annotations

import datetime
import json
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
from handlers import late_systems_handlers as ls
from handlers import mail_welfare_handlers as mw
from handlers import pve_handlers as pv
from handlers import shop_bag_handlers as sb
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


class Official2026Wave13Tests(unittest.TestCase):
    TEST_UID = "__activity_wave13_test__"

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

    def test_01_11559_anti_exploit_blocks_999999_and_paid_recharge(self) -> None:
        st0 = json.loads(self.json_store[self.TEST_UID])
        j0 = _currency(st0, 200000003)

        # 1) 999999 ('非法充值', money=1) and paid rechargeConfig IDs (1070121 money=1, 301 money=98) MUST be rejected
        for paid_id in (999999, 1070121, 301):
            d_blk, st_blk = self._call(sb._handle_11559_common_get_gift_bag, 11559, {"id": paid_id})
            self.assertEqual(d_blk, {}, f"11559 must reject paid/invalid id={paid_id}")
            self.assertEqual(_currency(st_blk, 200000003), j0)

        # 2) Genuine money==0 rechargeConfig pack (450040200, props=[[200000003, 50]]) grants once & blocks dup
        d_free, st_free = self._call(sb._handle_11559_common_get_gift_bag, 11559, {"id": 450040200})
        self.assertIn(50006, d_free)
        self.assertEqual(_currency(st_free, 200000003) - j0, 50)
        d_free_dup, _ = self._call(sb._handle_11559_common_get_gift_bag, 11559, {"id": 450040200})
        self.assertEqual(d_free_dup, {})

        # 3) GiftPromoteConfig id=3 (has 'award' table) grants once & blocks dup
        d_gp, _ = self._call(sb._handle_11559_common_get_gift_bag, 11559, {"id": 3})
        self.assertIn(50006, d_gp)
        d_gp_dup, _ = self._call(sb._handle_11559_common_get_gift_bag, 11559, {"id": 3})
        self.assertEqual(d_gp_dup, {})

    def test_02_11003_11004_11002_2026_libao_cycle_meirili_onekey_and_reset(self) -> None:
        # 1) 11003 query exposes cycle_grade=1, meirili=1, meirili2=1, limits, limits2
        d_i0, _ = self._call(mw._handle_11003_charge_gift_info, 11003, {"msg": 1})
        kv0 = {x["key"]: x["value"] for x in d_i0[31003][0]["infos"]}
        self.assertEqual(kv0["cycle_grade"], "1")
        self.assertEqual(kv0["meirili"], "1")
        self.assertEqual(kv0["meirili2"], "1")
        self.assertEqual(kv0["limits"], "1#1_2#1_3#1")
        self.assertEqual(kv0["limits2"], "1#1_2#1")

        # 2) 11004 type=1 (meirili) & type=2 (meirili_2) claim daily free gifts & block same-day duplicates
        egg0 = _bag_count(json.loads(self.json_store[self.TEST_UID]), 203000004)
        d_g1, st_g1 = self._call(mw._handle_11004_charge_gift_get, 11004, {"msg": 1, "type": 1})
        self.assertEqual(d_g1[31004][0]["success"], 1)
        self.assertEqual(_bag_count(st_g1, 203000004) - egg0, 1)
        self.assertEqual({x["key"]: x["value"] for x in d_g1[31003][0]["infos"]}["meirili"], "0")
        d_g1_dup, _ = self._call(mw._handle_11004_charge_gift_get, 11004, {"msg": 1, "type": 1})
        self.assertEqual(d_g1_dup[31004][0]["success"], 0)

        d_g2, st_g2 = self._call(mw._handle_11004_charge_gift_get, 11004, {"msg": 1, "type": 2})
        self.assertEqual(d_g2[31004][0]["success"], 1)
        self.assertEqual(_bag_count(st_g2, 203000004) - egg0, 2)
        self.assertEqual({x["key"]: x["value"] for x in d_g2[31003][0]["infos"]}["meirili2"], "0")
        d_g2_dup, _ = self._call(mw._handle_11004_charge_gift_get, 11004, {"msg": 1, "type": 2})
        self.assertEqual(d_g2_dup[31004][0]["success"], 0)

        # 3) 11002(1070121) grants 200000003*20 + cycle_bag type_1.1 award (201000002*100, 203000003*3); one_key 1070321 grants remaining tiers 2 & 3 without re-granting tier 1
        m0 = _bag_count(st_g2, 201000002)
        e3_0 = _bag_count(st_g2, 203000003)
        d_b1, st_b1 = self._call(mw._handle_11002_charge_item, 11002, {"id": 1070121})
        self.assertEqual(d_b1[31002][0]["success"], 1)
        self.assertEqual(_bag_count(st_b1, 201000002) - m0, 100)
        self.assertEqual(_bag_count(st_b1, 203000003) - e3_0, 3)
        self.assertEqual({x["key"]: x["value"] for x in d_b1[31003][0]["infos"]}["limits"], "1#0_2#1_3#1")
        d_b1_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 1070121})
        self.assertEqual(d_b1_dup[31002][0]["success"], 0)

        d_ok, st_ok = self._call(mw._handle_11002_charge_item, 11002, {"id": 1070321})
        self.assertEqual(d_ok[31002][0]["success"], 1)
        self.assertEqual(_bag_count(st_ok, 201000002) - _bag_count(st_b1, 201000002), 200)
        self.assertEqual({x["key"]: x["value"] for x in d_ok[31003][0]["infos"]}["limits"], "1#0_2#0_3#0")
        d_t2_dup, _ = self._call(mw._handle_11002_charge_item, 11002, {"id": 1070122})
        self.assertEqual(d_t2_dup[31002][0]["success"], 0)

        # 4) Cross-day rollover resets meirili, meirili2, and daily 1070121 limit + open_day=5 selects cycle_grade=2
        player_state.mutate_player(self.TEST_UID, lambda st: st["role"].__setitem__("open_day", 5))
        next_day_dt = datetime.date.today() + datetime.timedelta(days=1)

        class _NextDayDate(datetime.date):
            @classmethod
            def today(cls):
                return next_day_dt

        with mock.patch("datetime.date", _NextDayDate):
            d_i_next, _ = self._call(mw._handle_11003_charge_gift_info, 11003, {"msg": 1})
            kv_n = {x["key"]: x["value"] for x in d_i_next[31003][0]["infos"]}
            self.assertEqual(kv_n["cycle_grade"], "2")
            self.assertEqual(kv_n["meirili"], "1")
            self.assertEqual(kv_n["meirili2"], "1")
            self.assertEqual(kv_n["limits"], "1#1_2#1_3#1")

    def test_03_wave13_open_list_20_new_mounts_and_single_infos(self) -> None:
        d_open, _ = self._call(wh._handle_11101_activity_info, 11101, {})
        raw_list = d_open[31101][0]["open_list"]
        main_ids = [int(g["key"]) for g in raw_list]
        self.assertEqual(len(main_ids), len(set(main_ids)))

        ol_map = {int(g["key"]): {str(it["key"]) for it in (g.get("value") or [])} for g in raw_list}
        for mid, sub_list in raw_list and [(int(g["key"]), [str(it["key"]) for it in (g.get("value") or [])]) for g in raw_list]:
            self.assertEqual(len(sub_list), len(set(sub_list)), f"Duplicate child in main_id={mid}")

        expected_mounts = {
            9001200: ["4097762", "4090867", "6020101", "7130201", "7160101", "8014302", "3300101", "5200101", "4310601", "4108561"],
            900000: ["8017001", "9000011", "9000015", "9000032", "9000055", "9008001", "9014001", "3004501", "8240701", "8899996"],
            9000200: ["9000203"],
            3004501: ["3004501"],
            8240700: ["8240701"],
        }
        all_wave13_ids: list[int] = []
        for mid, subs in expected_mounts.items():
            self.assertIn(mid, ol_map)
            for s in subs:
                self.assertIn(s, ol_map[mid])
                all_wave13_ids.append(int(s))

        for aid in sorted(set(all_wave13_ids)):
            d_info, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": aid})
            self.assertGreater(len(d_info[31102][0]["infos"]), 0, f"11102 infos empty for {aid}")

    def test_04_9000203_30301_recharge_pushes_31102_and_31103_for_live_ui(self) -> None:
        for aid, rc_id in ((9000203, 30301), (4210201, 421020100)):
            d_pre, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": aid})
            self.assertEqual({x["key"]: x["value"] for x in d_pre[31102][0]["infos"]}["state"], "0")

            d_rc, st_rc = self._call(mw._handle_11002_charge_item, 11002, {"id": rc_id})
            self.assertEqual(d_rc[31002][0]["success"], 1)
            self.assertTrue(st_rc["welfare"]["super_funds"][str(aid)]["active"])

            p31102 = [p for p in d_rc.get(31102, []) if p.get("id") == aid]
            p31103 = [p for p in d_rc.get(31103, []) if p.get("id") == aid]
            self.assertEqual(len(p31102), 1)
            self.assertEqual({x["key"]: x["value"] for x in p31102[0]["infos"]}["state"], "1")
            self.assertEqual(len(p31103), 1)
            self.assertEqual(p31103[0]["success"], 1)
            self.assertEqual({x["key"]: x["value"] for x in p31103[0]["infos"]}["state"], "1")

            # Claim day 1 -> state advances to "2" & blocks same-day duplicate
            d_clm, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": aid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_clm[31103][0]["success"], 1)
            self.assertEqual({x["key"]: x["value"] for x in d_clm[31103][0]["infos"]}["state"], "2")
            d_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": aid, "infos": [{"key": "get", "value": "1"}]})
            self.assertEqual(d_dup[31103][0]["success"], 0)

    def test_05_wave13_7_fixed_contracts_4500101_to_7130201(self) -> None:
        # 1) 4500101 in open_list[4500000] alongside 4500301/401/501
        d_open, _ = self._call(wh._handle_11101_activity_info, 11101, {})
        ol_45m = [str(it["key"]) for g in d_open[31101][0]["open_list"] if int(g["key"]) == 4500000 for it in (g.get("value") or [])]
        self.assertEqual(ol_45m, ["4500101", "4500301", "4500401", "4500501"])

        # 2) 8014302: 25-slot all_point bingo state & 11103 "get" values strictly present in state s[2]
        d_tg_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8014302, "infos": [{"key": "recruit", "value": "1"}]})
        self.assertEqual(d_tg_blk[31103][0]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203001057, 1))
        d_tg, st_tg = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8014302, "infos": [{"key": "recruit", "value": "1"}]})
        self.assertEqual(d_tg[31103][0]["success"], 1)
        self.assertEqual(_bag_count(st_tg, 203001057), 0)
        kv_tg = {x["key"]: x["value"] for x in d_tg[31103][0]["infos"]}
        valid_s2 = {seg.split("#")[2] for seg in kv_tg["state"].split("_") if len(seg.split("#")) >= 3}
        self.assertEqual(len(kv_tg["state"].split("_")), 25)
        self.assertEqual(kv_tg["times"], "1")
        if kv_tg.get("get"):
            for g_tok in kv_tg["get"].split("_"):
                self.assertIn(g_tok, valid_s2)

        # 3) 9008001: 31103 puts 11-entry lv#stage list directly at infos[0] + level & dup guards
        d_98, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9008001, "infos": [{"key": "0-100", "value": "30"}]})
        self.assertEqual(d_98[31103][0]["success"], 1)
        self.assertEqual(len(d_98[31103][0]["infos"]), 1)
        self.assertEqual(d_98[31103][0]["infos"][0]["key"], "state")
        self.assertIn("30#2", d_98[31103][0]["infos"][0]["value"])
        self.assertEqual(len(d_98[31103][0]["infos"][0]["value"].split("_")), 11)
        d_98_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9008001, "infos": [{"key": "0-100", "value": "30"}]})
        self.assertEqual(d_98_dup[31103][0]["success"], 0)
        d_98_lv, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9008001, "infos": [{"key": "0-100", "value": "75"}]})
        self.assertEqual(d_98_lv[31103][0]["success"], 0)

        # 4) 5200101: 6 layers (27 7-field entries), crit=-1, get="1#0#1" advances to state=3
        d_52_i, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 5200101})
        kv_52 = {x["key"]: x["value"] for x in d_52_i[31102][0]["infos"]}
        segs_52 = kv_52["state"].split("_")
        self.assertEqual(len(segs_52), 27)
        self.assertTrue(all(len(s.split("#")) == 7 for s in segs_52))
        self.assertEqual(kv_52["crit"], "-1")
        d_52_g, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 5200101, "infos": [{"key": "state", "value": "1#0#1"}]})
        self.assertEqual(d_52_g[31103][0]["success"], 1)
        self.assertIn("1#0#1#0#200000003#100#3", {x["key"]: x["value"] for x in d_52_g[31103][0]["infos"]}["state"])

        # 5) 4310601: list_1..3 numeric keys only (tid#stage_k#prog#target#state) + get="1#1#1" stage advance
        d_43_i, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 4310601})
        kv_43 = {x["key"]: x["value"] for x in d_43_i[31102][0]["infos"]}
        for lk in ("list_1", "list_2", "list_3"):
            self.assertNotIn("name", kv_43[lk])
            for seg in kv_43[lk].split("_"):
                self.assertTrue(seg.split("#")[0].isdigit())
        d_43_g, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4310601, "infos": [{"key": "get", "value": "1#1#1"}]})
        self.assertEqual(d_43_g[31103][0]["success"], 1)
        kv_43_a = {x["key"]: x["value"] for x in d_43_g[31103][0]["infos"]}
        self.assertEqual(kv_43_a["exp"], "20")
        self.assertTrue(kv_43_a["list_1"].startswith("1#2#"))
        d_43_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4310601, "infos": [{"key": "get", "value": "1#1#1"}]})
        self.assertEqual(d_43_dup[31103][0]["success"], 0)

        # 6) 3300101: 18307 -> 38307 small_id=50100 (special=1 center_role_small_id)
        d_sg, _ = self._call(pv._handle_18307_shanggu_act, 18307, {"key": 1})
        self.assertEqual(d_sg[38307][0]["small_id"], 50100)
        self.assertEqual(d_sg[38307][0]["is_open"], 1)

        # 7) 7130201: ten-draw returns '_' delimited PartnerConfig CIDs (zero ',')
        d_71, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 7130201, "infos": [{"key": "ten", "value": "1"}]})
        self.assertEqual(d_71[31103][0]["success"], 1)
        kv_71 = {x["key"]: x["value"] for x in d_71[31103][0]["infos"]}
        self.assertEqual(kv_71["get_num"], "10")
        self.assertNotIn(",", kv_71["get_award"])
        cids_71 = kv_71["get_award"].split("_")
        self.assertEqual(len(cids_71), 10)
        pc = config_loader.get_table("partnerConfig") or {}
        for cid_s in cids_71:
            self.assertIn(cid_s, pc)

    def test_06_kaogu_21702_returns_18_slots_across_3_matches(self) -> None:
        d_a, _ = self._call(ls._handle_21701_kaogu_area_info, 21701, {"act_id": 4500702})
        self.assertIn(41703, d_a)
        self.assertGreaterEqual(int(d_a[41703][0]["level"]), 1)
        self.assertEqual(int(d_a[41703][0]["ct_id"]), 1)

        d_m, _ = self._call(ls._handle_21702_kaogu_match_info, 21702, {"act_id": 4500702})
        self.assertIn(41703, d_m)
        self.assertGreaterEqual(int(d_m[41703][0]["level"]), 1)
        info_list = d_m[41701][0]["info"]
        self.assertEqual(len(info_list), 18)
        by_key = {it["key"]: it["value"] for it in info_list}
        seen_pos: set[int] = set()
        for match in (1, 2, 3):
            for slot in range(1, 7):
                pos = (match - 1) * 6 + slot
                k = f"1_1_{match}_{pos}"
                self.assertIn(k, by_key)
                self.assertNotIn(pos, seen_pos)
                seen_pos.add(pos)
                self.assertEqual(len(by_key[k].split("#")), 9)

        d_occ, _ = self._call(ls._handle_21708_kaogu_occupy, 21708, {"act_id": 4500702, "area": 1, "match": 2})
        self.assertEqual(d_occ[41704][0]["pos"], 7)
        occ_map = {it["key"]: it["value"] for it in d_occ[41701][0]["info"]}
        self.assertEqual(len(occ_map), 18)
        self.assertEqual(occ_map["1_1_2_7"].split("#")[2], "100001")
        self.assertEqual(occ_map["1_1_2_8"], "0#0######0#0")

    def test_07_wave13_4220301_3seg_and_7140201_underscore_get_award(self) -> None:
        # 1) 4220301: 3-segment "key#can_buy#bought_cnt" + purchase/free claim limit update
        d_42_i, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 4220301})
        kv_42 = {x["key"]: x["value"] for x in d_42_i[31102][0]["infos"]}
        segs_42 = [s for s in kv_42["state"].split("_") if s]
        self.assertGreaterEqual(len(segs_42), 1)
        for seg in segs_42:
            parts = seg.split("#")
            self.assertEqual(len(parts), 3, f"expected 3-segment 4220301 entry, got {seg}")
            self.assertTrue(parts[0].isdigit())
            self.assertIn(parts[1], ("0", "1"))
            self.assertEqual(parts[2], "0")

        act_42 = config_loader.get_activity_variant((config_loader.get_table("activityConfig") or {}).get("4220301") or {})
        lp_1 = act_42.get("limit_package_1") or {}
        rc_tbl = config_loader.get_table("rechargeConfig") or {}
        pk_first = sorted(lp_1.keys(), key=lambda x: int(x) if str(x).isdigit() else 999)[0]
        rid_first = str((lp_1.get(pk_first) or {}).get("recharge_id") or "")
        buy_lim = max(1, int(((rc_tbl.get(rid_first) or {}).get("buy_time")) or 1))
        player_state.mutate_player(
            self.TEST_UID,
            lambda st: st.setdefault("welfare", {}).setdefault("charge_bought", {}).__setitem__(rid_first, buy_lim),
        )
        d_42_after, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 4220301})
        kv_42_a = {x["key"]: x["value"] for x in d_42_after[31102][0]["infos"]}
        seg_map = {s.split("#")[0]: s for s in kv_42_a["state"].split("_") if s}
        self.assertEqual(seg_map[str(pk_first)], f"{pk_first}#0#{buy_lim}")

        # 2) 7140201: 11103(ten=1) + 11102 both return '_' delimited PartnerConfig CIDs in get_award
        d_714_g, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 7140201, "infos": [{"key": "ten", "value": "1"}]})
        self.assertEqual(d_714_g[31103][0]["success"], 1)
        pc = config_loader.get_table("partnerConfig") or {}
        for proto_id, act_fn, args in (
            (31103, None, None),
            (31102, wh._handle_11102_single_activity_info, {"id": 7140201}),
        ):
            pkt = d_714_g if act_fn is None else self._call(act_fn, 11102, args)[0]
            kv_714 = {x["key"]: x["value"] for x in pkt[proto_id][0]["infos"]}
            ga = kv_714["get_award"]
            self.assertTrue(ga)
            self.assertNotIn("#", ga)
            self.assertNotIn(",", ga)
            cids = ga.split("_")
            self.assertEqual(len(cids), 10)
            for cid_s in cids:
                self.assertIn(cid_s, pc)


if __name__ == "__main__":
    unittest.main(verbosity=2)
