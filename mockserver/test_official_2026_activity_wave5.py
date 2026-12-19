"""2026 Wave 5 independent activity protocol tests (11107/11111/11114/11134/11135/11143~11145/11150~11152).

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

import player_state
import proto_schema
from handlers import late_systems_handlers as ls
from handlers import mail_welfare_handlers as mw
from handlers import recruit_handlers as rh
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


class Official2026Wave5Tests(unittest.TestCase):
    TEST_UID = "__activity_wave5_test__"

    def setUp(self) -> None:
        self.store: dict[str, dict] = {}
        base = player_state._build_initial_state(self.TEST_UID)
        player_state.ensure_welfare_period_resets(base)
        base["role"]["level"] = 60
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

    def test_01_11107_act_end_and_11111_get_money(self) -> None:
        _, st_bad = self._call(mw._handle_11107_activity_end, 11107, {"id": 0})
        self.assertEqual(st_bad["welfare"].get("ended_acts", []), [])
        _, st_ok = self._call(mw._handle_11107_activity_end, 11107, {"id": 3000101})
        self.assertEqual(st_ok["welfare"]["ended_acts"], [3000101])

        self.store[self.TEST_UID]["currencies"]["200000003"] = 777
        d_m, _ = self._call(mw._handle_11111_get_money, 11111, {"money": "200000003"})
        self.assertEqual(d_m[31111][0]["money"], 777)

    def test_02_11114_11134_11135_wenjuan_and_idempotency(self) -> None:
        j0 = _currency(self.store[self.TEST_UID], 200000003)
        d_send, st1 = self._call(
            mw._handle_11114_wenjuan_send,
            11114,
            {"main_id": 10, "act_id": 101, "cons": [{"p_id": "1", "answers": [{"key": "1", "value": "A"}]}]},
        )
        self.assertIn(50006, d_send)
        self.assertEqual(_currency(st1, 200000003) - j0, 100)
        # Re-submitting same act_id does not re-grant
        d_send2, st2 = self._call(
            mw._handle_11114_wenjuan_send,
            11114,
            {"main_id": 10, "act_id": 101, "cons": []},
        )
        self.assertNotIn(50006, d_send2)
        self.assertEqual(_currency(st2, 200000003), _currency(st1, 200000003))

        d_det, _ = self._call(mw._handle_11134_wenjuan_detail, 11134, {"wj_id": "101"})
        self.assertEqual(d_det[31134][0]["award"], 2)
        d_nodup, st_nodup = self._call(mw._handle_11135_wenjuan_award, 11135, {"wj_id": "101"})
        self.assertEqual(d_nodup[31135][0]["state"], 2)
        self.assertNotIn(50006, d_nodup)
        self.assertEqual(_currency(st_nodup, 200000003), _currency(st2, 200000003))
        d_det_unsub, _ = self._call(mw._handle_11134_wenjuan_detail, 11134, {"wj_id": "wj_2026"})
        self.assertEqual(d_det_unsub[31134][0]["award"], 0)
        d_aw, st3 = self._call(mw._handle_11135_wenjuan_award, 11135, {"wj_id": "wj_2026"})
        self.assertEqual(d_aw[31135][0]["state"], 2)
        self.assertEqual(_currency(st3, 200000003) - _currency(st2, 200000003), 100)
        d_det_after, _ = self._call(mw._handle_11134_wenjuan_detail, 11134, {"wj_id": "wj_2026"})
        self.assertEqual(d_det_after[31134][0]["award"], 2)
        # Duplicate claim returns state=2 without double award
        d_aw2, st4 = self._call(mw._handle_11135_wenjuan_award, 11135, {"wj_id": "wj_2026"})
        self.assertEqual(d_aw2[31135][0]["state"], 2)
        self.assertNotIn(50006, d_aw2)
        self.assertEqual(_currency(st4, 200000003), _currency(st3, 200000003))
        d_empty, _ = self._call(mw._handle_11135_wenjuan_award, 11135, {"wj_id": ""})
        self.assertEqual(d_empty[31135][0]["state"], 0)
        # Reverse order: 11135(wj_id="202") then 11114(act_id=202) must NOT double-grant
        d_rev_aw, st_rev1 = self._call(mw._handle_11135_wenjuan_award, 11135, {"wj_id": "202"})
        self.assertEqual(d_rev_aw[31135][0]["state"], 2)
        self.assertEqual(_currency(st_rev1, 200000003) - _currency(st4, 200000003), 100)
        d_rev_send, st_rev2 = self._call(mw._handle_11114_wenjuan_send, 11114, {"main_id": 10, "act_id": 202, "cons": [{"p_id": "1", "answers": [{"key": "1", "value": "B"}]}]})
        self.assertNotIn(50006, d_rev_send)
        self.assertEqual(_currency(st_rev2, 200000003), _currency(st_rev1, 200000003))

    def test_03_11143_11144_11145_and_11151_11152(self) -> None:
        # 11143 delegates to real activity info when available (e.g. 3000101 returns state)
        d_43, _ = self._call(mw._handle_11143_activity_info, 11143, {"id": 3000101, "main_id": 3000000, "params": 0})
        self.assertEqual(d_43[31143][0]["id"], 3000101)
        self.assertEqual(d_43[31143][0]["infos"][0]["key"], "state")

        # 11144 rejects unknown act_id and blocks duplicate claim on real act_id
        d_44_bad, _ = self._call(mw._handle_11144_activity_award, 11144, {"id": 99999999, "infos": [{"key": "idx", "value": "1"}], "main_id": 3000000})
        self.assertEqual(d_44_bad[31144][0]["success"], 0)
        j0 = _currency(self.store[self.TEST_UID], 200000003)
        d_44, st1 = self._call(mw._handle_11144_activity_award, 11144, {"id": 3000101, "infos": [{"key": "idx", "value": "1"}], "main_id": 3000000})
        self.assertEqual(d_44[31144][0]["success"], 1)
        self.assertGreater(_currency(st1, 200000003), j0)
        d_44_dup, _ = self._call(mw._handle_11144_activity_award, 11144, {"id": 3000101, "infos": [{"key": "idx", "value": "1"}], "main_id": 3000000})
        self.assertEqual(d_44_dup[31144][0]["success"], 0)

        # 11145 manghe post: 1st grants 100 jade, 2nd idempotent, code<=0 ignored
        d_45, st2 = self._call(mw._handle_11145_manghe_post, 11145, {"code": 55, "address": "A", "user_name": "U", "tel": "123"})
        self.assertEqual(d_45[31145][0]["state"], "1#0")
        self.assertEqual(_currency(st2, 200000003) - _currency(st1, 200000003), 100)
        d_45_dup, st3 = self._call(mw._handle_11145_manghe_post, 11145, {"code": 55, "address": "A", "user_name": "U", "tel": "123"})
        self.assertNotIn(50006, d_45_dup)
        self.assertEqual(_currency(st3, 200000003), _currency(st2, 200000003))

        # 11151 / 11152 central activity whitelist + real variant reward + duplicate blocked
        d_51, _ = self._call(mw._handle_11151_central_activity_info, 11151, {"act_id": "central_main"})
        self.assertEqual(d_51[31151][0]["dlc"], "central_main")
        d_52_bad, _ = self._call(mw._handle_11152_central_activity_get, 11152, {"playerid": "10001", "type": 99999999, "num": 1})
        self.assertEqual(d_52_bad[31152][0]["success"], 0)
        d_52_badn, _ = self._call(mw._handle_11152_central_activity_get, 11152, {"playerid": "10001", "type": 1, "num": 11})
        self.assertEqual(d_52_badn[31152][0]["success"], 0)
        j_pre = _currency(self.store[self.TEST_UID], 200000003)
        d_52, st4 = self._call(mw._handle_11152_central_activity_get, 11152, {"playerid": "10001", "type": 9900102, "num": 1})
        self.assertEqual(d_52[31152][0]["success"], 1)
        self.assertGreater(_currency(st4, 200000003), j_pre)
        d_52_dup, _ = self._call(mw._handle_11152_central_activity_get, 11152, {"playerid": "10001", "type": 9900102, "num": 1})
        self.assertEqual(d_52_dup[31152][0]["success"], 0)

    def test_04_11150_ad_post_daily_cap_and_reset(self) -> None:
        j0 = _currency(self.store[self.TEST_UID], 200000003)
        for i in range(5):
            d_ad, _ = self._call(mw._handle_11150_ad_post, 11150, {"params": f"ad_{i}"})
            self.assertIn(50006, d_ad)
        self.assertEqual(_currency(self.store[self.TEST_UID], 200000003) - j0, 150)
        # 6th ad same day blocked
        d_ad6, _ = self._call(mw._handle_11150_ad_post, 11150, {"params": "ad_6"})
        self.assertNotIn(50006, d_ad6)
        self.assertEqual(_currency(self.store[self.TEST_UID], 200000003) - j0, 150)

        # Cross-day resets ad_views_today
        day2_dt = datetime.date.today() + datetime.timedelta(days=1)

        class _Day2Date(datetime.date):
            @classmethod
            def today(cls):
                return day2_dt

        with mock.patch("datetime.date", _Day2Date):
            d_ad_d2, st_d2 = self._call(mw._handle_11150_ad_post, 11150, {"params": "ad_d2"})
            self.assertIn(50006, d_ad_d2)
            self.assertEqual(_currency(st_d2, 200000003) - j0, 180)

    def test_05_21705_21708_21710_21711_kaogu_act4500200(self) -> None:
        # 21705 with real shovel 203002331 (gold pickaxe, exp=10 -> lv 1 -> 2)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, 203002331, 1))
        d_dig, st1 = self._call(ls._handle_21705_kaogu_dispatch, 21705, {"act_id": 4500702, "code": 12010205, "area": 1, "match": 1, "type": 1, "shovel": 203002331})
        self.assertEqual(_bag_count(st1, 203002331), 0)
        self.assertIn(41705, d_dig)
        self.assertIn(41703, d_dig)
        self.assertIn(41702, d_dig)
        self.assertGreaterEqual(int(d_dig[41703][0]["level"]), 2)
        self.assertEqual(int(d_dig[41703][0]["exp"]), 10)
        # Missing shovel rejected cleanly (no 41705)
        d_dig_fail, _ = self._call(ls._handle_21705_kaogu_dispatch, 21705, {"act_id": 4500702, "code": 12010205, "area": 1, "match": 1, "type": 1, "shovel": 203002331})
        self.assertNotIn(41705, d_dig_fail)

        # 21708 occupy, 21710 challenge, 21711 match list
        d_occ, _ = self._call(ls._handle_21708_kaogu_occupy, 21708, {"act_id": 4500702, "area": 1, "match": 2})
        self.assertIn(41704, d_occ)
        d_chl, _ = self._call(ls._handle_21710_kaogu_challenge, 21710, {"act_id": 4500702, "area": 1, "match": 2, "pos": 1})
        self.assertIn(50001, d_chl)
        d_ml, _ = self._call(ls._handle_21711_kaogu_match_list, 21711, {"act_id": 4500702, "area": 1})
        self.assertIn(41701, d_ml)
        self.assertIn(41703, d_ml)

    def test_06_wave5_quanmin_11108_11109_lq_11110_boss_11115_11116_timegift_announce_calendar_11147_11148(self) -> None:
        # 11108 / 11109 (group_buy): 4220101 (initial=6, tier 1 needs people=10, item=203002162)
        d_qm0, _ = self._call(wh._handle_11108_quanminfuli_info, 11108, {"type": 4220101})
        self.assertEqual(d_qm0[31108][0]["type"], 4220101)
        qm_kv = {x["key"]: x["value"] for x in d_qm0[31108][0]["infos"]}
        self.assertEqual(qm_kv["times"], "6")
        self.assertTrue(qm_kv["list"].startswith("1#0"))
        d_qm_blk, _ = self._call(wh._handle_11109_quanmin_award, 11109, {"type": 4220101, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_qm_blk[31109][0]["success"], 0)
        self.store[self.TEST_UID]["welfare"].setdefault("charge_bought", {})["qm_seed"] = 4
        b_2162_0 = _bag_count(self.store[self.TEST_UID], 203002162)
        d_qm_aw, st_qm = self._call(wh._handle_11109_quanmin_award, 11109, {"type": 4220101, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_qm_aw[31109][0]["success"], 1)
        self.assertEqual(_bag_count(st_qm, 203002162) - b_2162_0, 250)
        self.store[self.TEST_UID]["welfare"].setdefault("shengling_unlocked", {})["4220101"] = True
        d_qm_hi, st_qm2 = self._call(wh._handle_11109_quanmin_award, 11109, {"type": 4220101, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_qm_hi[31109][0]["success"], 1)
        self.assertEqual(_bag_count(st_qm2, 203002162) - b_2162_0, 750)
        self.assertEqual({x["key"]: x["value"] for x in d_qm_hi[31109][0]["infos"]}["list"].split("_")[0], "1#3")
        d_qm_dup, _ = self._call(wh._handle_11109_quanmin_award, 11109, {"type": 4220101, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_qm_dup[31109][0]["success"], 0)

        # 11110 change_lq_info
        d_lq, _ = self._call(wh._handle_11110_change_lq_info, 11110, {"actId": 4220101})
        self.assertEqual(d_lq[31110][0]["success"], 1)
        self.assertEqual({x["key"]: x["value"] for x in d_lq[31110][0]["infos"]}["state"], "1")

        # 11115 / 11116 jieri boss: numeric pros keys, timer "{stage}_86400", cap at 5
        d_jb0, _ = self._call(wh._handle_11115_jieriboss_send, 11115, {"act_id": 4230101})
        jb_res0 = d_jb0[31115][0]
        self.assertRegex(jb_res0["timer"], r"^\d+_\d+$")
        for p in jb_res0["partners"]:
            self.assertTrue(all(str(kv["key"]).isdigit() for kv in p["pros"]))
        for _ in range(5):
            d_pk, _ = self._call(wh._handle_11116_jieriboss_pk, 11116, {"act_id": 4230101})
            self.assertIn(50001, d_pk)
        d_pk6, _ = self._call(wh._handle_11116_jieriboss_pk, 11116, {"act_id": 4230101})
        self.assertNotIn(50001, d_pk6)

        # 11122 / 11123 timegift
        d_tg, _ = self._call(wh._handle_11122_giftlimit_send, 11122, {})
        self.assertGreaterEqual(len(d_tg[31122][0]["time_arr"]), 1)
        self.assertGreaterEqual(len(d_tg[31122][0]["open_arr"]), 1)
        self.assertIn("_", d_tg[31122][0]["time_arr"][0]["value"])
        d_lg, _ = self._call(wh._handle_11123_limitgift_info, 11123, {"id": 9100701})
        self.assertEqual(d_lg[31123][0]["infos"][0]["key"], "time")

        # 11124 / 11125 announce gift: left_time in days (<= 30), claim day=1 once, block future day
        self.store[self.TEST_UID]["role"]["open_day"] = 1
        d_ag_i, _ = self._call(wh._handle_11124_announce_gift_info, 11124, {"main_id": 8090001, "type": 1})
        self.assertGreaterEqual(d_ag_i[31124][0]["left_time"], 1)
        self.assertLessEqual(d_ag_i[31124][0]["left_time"], 30)
        d_ag_g, _ = self._call(wh._handle_11125_announce_gift_get, 11125, {"main_id": 8090001, "day": "1"})
        self.assertEqual(d_ag_g[31125][0]["state"], 1)
        d_ag_dup, _ = self._call(wh._handle_11125_announce_gift_get, 11125, {"main_id": 8090001, "day": "1"})
        self.assertEqual(d_ag_dup[31125][0]["state"], 0)
        d_ag_fut, _ = self._call(wh._handle_11125_announce_gift_get, 11125, {"main_id": 8090001, "day": "2"})
        self.assertEqual(d_ag_fut[31125][0]["state"], 0)

        # 11126 calendar '#' delimited IDs without '_'
        d_cal, _ = self._call(wh._handle_11126_calendar, 11126, {"type": 2, "infos": "3000101#9000301#9010101"})
        self.assertEqual(d_cal[31126][0]["infos"], "3000101#9000301#9010101")
        self.assertNotIn("_", d_cal[31126][0]["infos"])

        # 11147 / 11148 lucky turnplate: query returns award=-1 & count=3, 3 free spins, 4th deducts 100 jade
        d_lt_q, _ = self._call(wh._handle_11147_lucky_turning_award, 11147, {"type": 1})
        self.assertEqual(d_lt_q[31147][0]["award"], -1)
        self.assertEqual(d_lt_q[31147][0]["count"], 3)
        for rem_after in (2, 1, 0):
            d_sp, _ = self._call(wh._handle_11147_lucky_turning_award, 11147, {"type": 2})
            self.assertGreaterEqual(d_sp[31147][0]["award"], 0)
            self.assertLess(d_sp[31147][0]["award"], 10)
            self.assertEqual(d_sp[31147][0]["count"], rem_after)
        self.store[self.TEST_UID]["currencies"]["200000003"] = 500
        d_sp4, _ = self._call(wh._handle_11147_lucky_turning_award, 11147, {"type": 2})
        self.assertGreaterEqual(d_sp4[31147][0]["award"], 0)
        d_wj, st_wj = self._call(wh._handle_11148_lucky_turning_wj, 11148, {"qq": "123", "wx": "wx1", "phone": "138"})
        self.assertEqual(d_wj[31147][0]["award"], -1)
        self.assertEqual(st_wj["tasks"]["lucky_turning"]["is_task"], 1)

    def test_07_wave5_compose_11130_and_zhuchuang_11138_to_11142(self) -> None:
        # 11130 gameComposeConfig
        d_c1, _ = self._call(rh._handle_11130_compound_mini_game, 11130, {"type": 1, "id": 1})
        self.assertEqual(d_c1[31130][0]["award"], 1)
        d_c_dup, _ = self._call(rh._handle_11130_compound_mini_game, 11130, {"type": 1, "id": 1})
        self.assertEqual(d_c_dup[31130][0]["award"], 0)

        # 11138~11142 zhuchuang formatting & voting -> double award on team "2"
        d_pk, _ = self._call(rh._handle_11138_zhuchuang_pk, 11138, {"act_id": 4240101, "main_id": 4240000})
        pk = d_pk[31138][0]
        self.assertTrue(all(len(it["key"].split("_")) == 4 for it in pk["comments"]))
        self.assertTrue(all(len(seg.split("#")) == 5 for seg in pk["team_info"].split("_")))

        # 11142 blocks unvoted claim, 11139 blocks zero-balance vote and second vote (#50)
        d_unvoted, _ = self._call(rh._handle_11142_zhuchuang_award, 11142, {"act_id": 4240101})
        self.assertEqual(d_unvoted, {})
        self.store[self.TEST_UID]["currencies"]["200000003"] = 0
        d_broke, st_broke = self._call(rh._handle_11139_zhuchuang_vote, 11139, {"main_id": 4240000, "act_id": 4240101, "team_id": "2", "cost_id": 200000003})
        self.assertNotIn("voted_team", st_broke["welfare"].get("zhuchuang") or {})
        self.assertNotIn(50002, d_broke)

        self.store[self.TEST_UID]["currencies"]["200000003"] = 100
        d_vote, st_v = self._call(rh._handle_11139_zhuchuang_vote, 11139, {"main_id": 4240000, "act_id": 4240101, "team_id": "2", "cost_id": 200000003})
        self.assertEqual(_currency(st_v, 200000003), 99)
        self.assertEqual(st_v["welfare"]["zhuchuang"]["voted_team"], "86")
        self.assertTrue(all(len(seg.split("#")) == 5 for seg in d_vote[31139][0]["team_info"].split("_")))
        # 2nd vote blocked without charging currency
        d_vote2, st_v2 = self._call(rh._handle_11139_zhuchuang_vote, 11139, {"main_id": 4240000, "act_id": 4240101, "team_id": "1", "cost_id": 200000003})
        self.assertEqual(_currency(st_v2, 200000003), 99)
        self.assertNotIn(50002, d_vote2)

        d_msg, _ = self._call(rh._handle_11140_zhuchuang_send, 11140, {"msg": "支持2队"})
        self.assertEqual(d_msg[31140][0]["success"], 1)
        last_key = d_msg[31140][0]["comments"][-1]["key"]
        self.assertEqual(len(last_key.split("_")), 4)

        self._call(rh._handle_11141_zhuchuang_zan, 11141, {"info": "c_1"})
        j_pre = _currency(self.store[self.TEST_UID], 200000003)
        d_aw, st_aw = self._call(rh._handle_11142_zhuchuang_award, 11142, {"act_id": 4240101})
        self.assertIn(50006, d_aw)
        self.assertEqual(_currency(st_aw, 200000003) - j_pre, 300)
        d_aw_dup, _ = self._call(rh._handle_11142_zhuchuang_award, 11142, {"act_id": 4240101})
        self.assertEqual(d_aw_dup, {})

    def test_08_wave5_9013001_ten_award_3_rounds_and_pass_gate(self) -> None:
        # Initial 11102 returns [award, state, round] with state="1#0_2#0_3#0" & round="1"
        d_i0, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9013001})
        infos0 = d_i0[31102][0]["infos"]
        self.assertEqual(len(infos0), 3)
        self.assertEqual(infos0[1]["value"], "1#0_2#0_3#0")
        self.assertEqual(infos0[2]["value"], "1")

        # Draw all 3 slots in round 1 via 11106; duplicate 11106 returns empty result_list
        for idx in (1, 2, 3):
            d_106, _ = self._call(wh._handle_11106_ten_award, 11106, {"round": 1, "index": idx})
            self.assertEqual(len(d_106[31106][0]["result_list"]), 10)
        d_106_dup, _ = self._call(wh._handle_11106_ten_award, 11106, {"round": 1, "index": 1})
        self.assertEqual(d_106_dup[31106][0]["result_list"], [])

        d_i1, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9013001})
        self.assertEqual(d_i1[31102][0]["infos"][1]["value"], "1#2_2#2_3#2")

        # Stage-20 gate blocks claiming round 1 before reaching pass 20
        d_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9013001, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_blk[31103][0]["success"], 0)

        # Satisfy pass>=20 -> claim slot 1 advances to round 2; finish round 2 -> round 3; finish round 3 -> 1#1_2#1_3#1
        self.store[self.TEST_UID].setdefault("tasks", {}).setdefault("daily_progress", {})["fb_pass"] = 20
        d_c1, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9013001, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_c1[31103][0]["success"], 1)
        self.assertEqual({x["key"]: x["value"] for x in d_c1[31103][0]["infos"]}["round"], "2")

        for rnd, slot in ((2, 2), (3, 3)):
            for idx in (1, 2, 3):
                d_r, _ = self._call(wh._handle_11106_ten_award, 11106, {"round": rnd, "index": idx})
                self.assertEqual(len(d_r[31106][0]["result_list"]), 10)
            d_claim, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9013001, "infos": [{"key": "get", "value": str(slot)}]})
            self.assertEqual(d_claim[31103][0]["success"], 1)

        d_i3, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9013001})
        self.assertEqual(d_i3[31102][0]["infos"][1]["value"], "1#1_2#1_3#1")
        d_fin_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9013001, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_fin_dup[31103][0]["success"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
