"""End-to-end bidirectional codec & state tests for PvE and PvP handlers."""

from __future__ import annotations

import os
import sys
import unittest
from typing import Any

MOCK_DIR = os.path.dirname(os.path.abspath(__file__))
if MOCK_DIR not in sys.path:
    sys.path.insert(0, MOCK_DIR)

import battle_engine
import handlers
import mock_ws
import player_state
import proto_schema


class _DummySession:
    def __init__(self, uid: str) -> None:
        self.uid = uid


class GameplaySysTests(unittest.TestCase):
    TEMP_UID = f"test_gameplay_sys_tmp_{os.getpid()}"

    def setUp(self) -> None:
        self._cleanup_save()
        self.sess = _DummySession(self.TEMP_UID)
        self.handlers: dict[int, Any] = dict(mock_ws.HANDLERS)
        handlers.register_all(self.handlers)

    def tearDown(self) -> None:
        self._cleanup_save()

    def _cleanup_save(self) -> None:
        path = player_state._save_path(self.TEMP_UID)
        if os.path.exists(path):
            os.remove(path)

    def _call(self, msg_id: int, payload: dict[str, Any] | None = None) -> dict[int, list[dict[str, Any]]]:
        handler = self.handlers.get(msg_id)
        self.assertIsNotNone(handler, f"Missing handler for msg_id={msg_id}")
        raw_req = proto_schema.encode_by_id(msg_id, payload or {})
        packets = handler(self.sess, raw_req)
        decoded: dict[int, list[dict[str, Any]]] = {}
        for _kind, out_id, out_bytes in packets:
            msg = proto_schema.decode_by_id(out_id, out_bytes)
            self.assertIsInstance(msg, dict, f"Failed to decode response {out_id} from {msg_id}")
            decoded.setdefault(out_id, []).append(msg)
        return decoded

    def test_01_adventure_extensions(self) -> None:
        st0 = player_state.load_player(self.TEMP_UID)
        gold0 = int(st0["currencies"]["200000002"])

        # 10503 query info (msg=1)
        r_info = self._call(10503, {"msg": 1})
        self.assertIn(30503, r_info)
        self.assertEqual(r_info[30503][0]["free_times"], 1)
        self.assertEqual(r_info[30503][0]["surplus_times"], 4)

        # 10503 claim fast guaji (msg=2) -> grants 120 min idle rewards
        r_claim = self._call(10503, {"msg": 2})
        self.assertIn(30503, r_claim)
        self.assertIn(50006, r_claim)
        self.assertEqual(r_claim[30503][0]["free_times"], 0)
        self.assertEqual(r_claim[30503][0]["surplus_times"], 3)
        st1 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(st1["adventure"]["fast_used"], 1)
        self.assertGreater(int(st1["currencies"]["200000002"]), gold0)

        # 10504 type=2 also executes fast guaji (uses diamond since free_times==0)
        r_fast2 = self._call(10504, {"type": 2})
        self.assertIn(30503, r_fast2)
        self.assertEqual(r_fast2[30503][0]["surplus_times"], 2)

        # 10506/10507/10508/10509/10516/10517 dispatch tasks
        r_send_info = self._call(10506, {"msg": 1})
        tasks = r_send_info[30506][0]["task_list"]
        self.assertEqual(len(tasks), 6)
        tid, tuid = tasks[0]["key"].split("_", 1)
        p_uid = st1["partners"][5]["uid"]

        r_accept = self._call(10507, {"task_id": tid, "task_uid": tuid, "uids": [p_uid]})
        self.assertEqual(r_accept[30507][0]["task_id"], tid)
        st2 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(next(p for p in st2["partners"] if p["uid"] == p_uid)["is_task"], 1)

        r_get = self._call(10508, {"task_id": tid, "task_uid": tuid})
        self.assertEqual(r_get[30508][0]["task_uid"], tuid)
        self.assertIn(50006, r_get)

        r_ref = self._call(10509, {"msg": 1})
        self.assertEqual(r_ref[30506][0]["refresh_num"], 1)
        tid2, tuid2 = r_ref[30506][0]["task_list"][0]["key"].split("_", 1)
        self._call(10507, {"task_id": tid2, "task_uid": tuid2, "uids": [p_uid]})
        r_all = self._call(10516, {"msg": 1})
        self.assertEqual(r_all[30516][0]["suc"], 1)
        self.assertIn(50006, r_all)

        r_auto_set = self._call(10517, {"msg": 2, "info": "22_23_24"})
        self.assertEqual(r_auto_set[30517][0]["task_info"], "22_23_24")
        r_auto_get = self._call(10517, {"msg": 1})
        self.assertEqual(r_auto_get[30517][0]["task_info"], "22_23_24")

        # 10510 passvideo & 10512/10513 passaward & 10514/10515 online/level award
        r_vid = self._call(10510, {"id": "401010001"})
        self.assertEqual(len(r_vid[30510][0]["video_list"]), 3)

        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st["role"].__setitem__("fb_id", 401010002),
        )
        r_pa = self._call(10512, {"msg": 1})
        self.assertIn("401010001_1", r_pa[30512][0]["award_list"])
        r_pa_get = self._call(10513, {"id": 401010001})
        self.assertIn(50006, r_pa_get)
        r_pa_after = self._call(10512, {"msg": 1})
        self.assertIn("401010001_2", r_pa_after[30512][0]["award_list"])

        r_onl = self._call(10514, {"type": 2, "index": [90, 180]})
        self.assertIn(50006, r_onl)
        self.assertTrue(any(kv["key"] == "90" and kv["value"] == 2 for kv in r_onl[30514][0]["online_get"]))
        r_lv = self._call(10515, {"msg": 1})
        self.assertEqual(r_lv[30515][0]["success"], 1)
        self.assertIn(50006, r_lv)

    def test_02_tower_climb_battle_sweep_buy_and_milestone(self) -> None:
        r_info = self._call(11601, {"msg": 1})
        self.assertEqual(r_info[31601][0]["towerid"], 10001)
        self.assertEqual(r_info[31601][0]["sweepnum"], 2)

        r_rank = self._call(11602, {"msg": 1, "force": 0})
        self.assertGreater(len(r_rank[31602][0]["ranks"]), 1)

        r_bylevel = self._call(11603, {"towerid": 10001})
        self.assertEqual(r_bylevel[31603][0]["towerid"], 10001)

        # Challenge next floor 2 -> FIGHT_TYPE_TOWER = 402 -> battle_id = 402000002 (2026 GoTowerCache: floor=1 cleared, next is floor+1)
        r_chal = self._call(11604, {"towerid": 10002, "challengetype": 1})
        self.assertIn(50001, r_chal)
        fight = r_chal[50001][0]
        self.assertEqual(fight["id"], 402000002)
        self.assertEqual(fight["result"], 1)
        self.assertGreater(len(fight["wave_infos"]), 0)
        self.assertEqual(r_chal[31604][0]["towerid"], 10002)

        # Sweep floor 1
        r_sweep = self._call(11604, {"towerid": 10001, "challengetype": 2})
        self.assertIn(50006, r_sweep)
        self.assertEqual(r_sweep[31604][0]["sweepnum"], 1)

        # Buy count
        r_buy = self._call(11605, {"msg": 1})
        self.assertEqual(r_buy[31605][0]["sweepnum"], 2)
        self.assertEqual(r_buy[31605][0]["buynum"], 1)

        # Milestone award at floor 10
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st["tower"].__setitem__("max_floor", 11),
        )
        r_aw = self._call(11606, {"strid": "10"})
        self.assertIn(50006, r_aw)
        self.assertTrue(any(kv["key"] == "10" and kv["value"] == 1 for kv in r_aw[31606][0]["awardstates"]))

    def test_03_daily_fb_violence_and_camp_story(self) -> None:
        # Daily FB (109xx)
        r_fb = self._call(10901, {"msg": 1})
        self.assertEqual(len(r_fb[30901][0]["dayfblist"]), 5)
        self.assertIn("#", r_fb[30901][0]["dayfblist"][0]["stage_award"])
        gold0 = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"])

        r_fb_chal = self._call(10902, {"keyname": 1, "indexname": "1"})
        self.assertIn(50001, r_fb_chal)
        self.assertEqual(r_fb_chal[50001][0]["id"], 403001001)
        self.assertEqual(r_fb_chal[50001][0]["result"], 1)
        self.assertEqual(r_fb_chal[30902][0]["success"], 1)
        self.assertGreater(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"]), gold0)

        r_fs = self._call(10903, {"msg": 1})
        self.assertEqual(len(r_fs[30903][0]["dayfblist"]), 5)
        r_fs_chal = self._call(10904, {"keyname": 2})
        self.assertIn(50001, r_fs_chal)
        self.assertEqual(r_fs_chal[30904][0]["success"], 1)

        r_batch = self._call(10905, {"s_list": [{"key": "1", "value": 1}]})
        self.assertEqual(r_batch[30905][0]["suc"], 1)
        self.assertIn(50006, r_batch)
        # Invalid key / unreached milestone must return suc=0
        r_st_bad = self._call(10906, {"get_award": "100"})
        self.assertEqual(r_st_bad[30906][0]["suc"], 0)
        r_st_unreached = self._call(10906, {"get_award": "1#2"})
        self.assertEqual(r_st_unreached[30906][0]["suc"], 0)

        # Violence (121xx)
        r_vinfo = self._call(12101, {"msg": 1})
        self.assertEqual(r_vinfo[32101][0]["baoid"], 1)
        self._call(12102, {"msg": 1})
        r_vnew = self._call(12109, {"msg": 1})
        self.assertEqual(r_vnew[32109][0]["curr_id"], 10101)
        r_vchal = self._call(12110, {"id_num": 10101})
        self.assertIn(50001, r_vchal)
        self.assertEqual(r_vchal[50001][0]["id"], 405000001)
        self.assertEqual(r_vchal[50001][0]["result"], 1)
        self.assertEqual(r_vchal[32109][0]["curr_id"], 10102)
        # Sweep stage 10101
        r_vsweep = self._call(12110, {"id_num": 10101})
        self.assertIn(50006, r_vsweep)
        self.assertEqual(r_vsweep[32109][0]["power"], 110)

        # Camp story (129xx)
        r_cs = self._call(12901, {"msg": 1})
        self.assertEqual(len(r_cs[32901][0]["open_types"]), 5)
        self._call(12902, {"msg": 1})
        r_cs_buy = self._call(12903, {"count": 1})
        self.assertEqual(r_cs_buy[32903][0]["success"], 1)
        r_cs_det = self._call(12904, {"type": 1})
        self.assertEqual(r_cs_det[32904][0]["challenge"], [])
        r_cs_chal = self._call(12905, {"type": 1, "get_id": 1})
        self.assertIn(50001, r_cs_chal)
        self.assertEqual(r_cs_chal[50001][0]["id"], 408000001)
        self.assertIn("1", r_cs_chal[32904][0]["challenge"])

    def test_04_arena_challenge_refresh_and_awards(self) -> None:
        r_info = self._call(11901, {"msg": 1})
        splayers = r_info[31901][0]["splayers"]
        self.assertEqual(len(splayers), 3)
        opp_id = splayers[0]["playid"]
        self.assertTrue(opp_id.startswith("rob_"))
        self.assertTrue(str(splayers[0]["cid"]).startswith("6000"))

        # Refresh opponents
        r_ref = self._call(11904, {"msg": 1})
        self.assertEqual(len(r_ref[31904][0]["emylist"]), 3)
        opp_id2 = r_ref[31904][0]["emylist"][0]["playid"]

        # Challenge opponent -> 50001 battle + score/rank/records updated
        r_chal = self._call(11907, {"counts": 1, "playid": opp_id2})
        self.assertIn(50001, r_chal)
        fight = r_chal[50001][0]
        self.assertTrue(str(fight["id"]).startswith("404"))
        self.assertGreater(len(fight["wave_infos"]), 0)
        self.assertEqual(r_chal[31901][0]["freenum"], 4)

        # Reports, Ranks, Addlove, Times Award, Score Award
        r_rep = self._call(11906, {"msg": 1})
        self.assertEqual(len(r_rep[31906][0]["reports"]), 1)

        r_ranks = self._call(11902, {"msg": 1})
        self.assertGreaterEqual(len(r_ranks[31902][0]["ranks"]), 5)

        r_love = self._call(11903, {"playid": opp_id2})
        self.assertEqual(r_love[31903][0]["playerdata"]["state"], 1)
        self.assertIn(50006, r_love)

        # Unreached times award (total_fights=1 < 10) must NOT grant
        r_box_unreached = self._call(11905, {"awradid": "10"})
        self.assertNotIn(50006, r_box_unreached)
        # Reach 10 fights -> claim succeeds once and rejects duplicate
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("arena", {}).__setitem__("total_fights", 10))
        r_box = self._call(11905, {"awradid": "10"})
        self.assertIn(50006, r_box)
        self.assertTrue(any(kv["key"] == "10" and kv["value"] == 1 for kv in r_box[31905][0]["zhouawrad"]))
        self.assertNotIn(50006, self._call(11905, {"awradid": "10"}))

        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("arena", {}).__setitem__("score", max(1100, int(st.get("arena", {}).get("score", 0)))))
        r_sc = self._call(11908, {"key": "1100"})
        self.assertIn("1100", r_sc[31908][0]["score_awards"])
        self.assertIn(50006, r_sc)
        # Bogus / unreached score award rejected
        self.assertNotIn(50006, self._call(11908, {"key": "999999"}))

    def test_05_ladder_and_daoguan(self) -> None:
        # Ladder (131xx)
        r_ld = self._call(13101, {"msg": 1})
        self.assertEqual(r_ld[33101][0]["my_rank"], 100)
        self.assertEqual(len(r_ld[33101][0]["items"]), 5)

        r_ld_ref = self._call(13102, {"msg": 1})
        self.assertEqual(r_ld_ref[33102][0]["success"], 1)
        opp = r_ld_ref[33102][0]["items"][0]

        r_ld_chal = self._call(13103, {"type": 1, "playerid": opp["playerid"], "rank": opp["rank"]})
        self.assertIn(50001, r_ld_chal)
        self.assertTrue(str(r_ld_chal[50001][0]["id"]).startswith("409"))
        self.assertEqual(r_ld_chal[33101][0]["challenge"], 4)

        r_glory = self._call(13104, {"msg": 1})
        self.assertEqual(len(r_glory[33104][0]["infos"]), 3)
        r_rec = self._call(13105, {"msg": 1})
        self.assertEqual(len(r_rec[33105][0]["infos"]), 1)
        r_rep = self._call(13106, {"msg": 1})
        self.assertEqual(len(r_rep[33106][0]["report"]), 1)
        r_zan = self._call(13107, {"playerid": opp["playerid"]})
        self.assertEqual(r_zan[33107][0]["playerid"], opp["playerid"])
        r_buy = self._call(13108, {"msg": 1})
        self.assertEqual(r_buy[33108][0]["success"], 1)

        # DaoGuan (126xx)
        r_dg = self._call(12601, {"msg": 1})
        self.assertEqual(r_dg[32601][0]["challgetype"], "1")
        self._call(12606, {"pointid": "1"})
        r_dg_chal = self._call(12602, {"challgetype": "1", "pointid": "1"})
        self.assertIn(50001, r_dg_chal)
        self.assertEqual(r_dg_chal[50001][0]["id"], 406000001)
        self.assertEqual(r_dg_chal[50001][0]["result"], 1)
        self.assertEqual(r_dg_chal[32602][0]["pointid"], "1")
        self.assertTrue(any(kv["key"] == "1" and kv["value"] == 1 for kv in r_dg_chal[32601][0]["points"]))
        r_dg_x = self._call(12605, {"challgetype": "2"})
        self.assertEqual(r_dg_x[32605][0]["challgetype"], "2")
        r_dg_j = self._call(12609, {"jump": 1})
        self.assertEqual(r_dg_j[32609][0]["jump"], 1)

    def test_06_wave2b_scaling_videos_and_dispatch_flow(self) -> None:
        import config_loader

        # 1. 封魔塔高/低层战力梯度缩放 + 真实 model cid 领衔
        ct = config_loader.get_table("climbtowerConfig")
        r_low = self._call(11604, {"towerid": 10001, "challengetype": 1})
        f_low = r_low[50001][0]
        enemies_low = [p for p in f_low["player_infos"] if int(p["idx"]) > 10]
        self.assertEqual(int(enemies_low[0]["cid"]), int(ct["10001"]["model"]))
        hp_low = sum(int(str(p["hp"]).split("_")[0]) for p in enemies_low)

        r_high = self._call(11604, {"towerid": 10500, "challengetype": 1})
        f_high = r_high[50001][0]
        enemies_high = [p for p in f_high["player_infos"] if int(p["idx"]) > 10]
        self.assertEqual(int(enemies_high[0]["cid"]), int(ct["10500"]["model"]))
        hp_high = sum(int(str(p["hp"]).split("_")[0]) for p in enemies_high)
        self.assertGreater(hp_high, hp_low * 5)
        self.assertEqual(f_high["result"], 0)

        # 2. 竞技场 & 天梯战报保存至 battle_videos 并同步 daily_progress
        r_ar_info = self._call(11901, {"msg": 1})
        ar_opp = r_ar_info[31901][0]["splayers"][0]
        self._call(11907, {"counts": 1, "playid": ar_opp["playid"]})
        r_ar_rep = self._call(11906, {"msg": 1})
        ar_vid = r_ar_rep[31906][0]["reports"][0]["mvid"]

        r_ld_info = self._call(13101, {"msg": 1})
        ld_opp = r_ld_info[33101][0]["items"][0]
        self._call(13103, {"type": 1, "playerid": ld_opp["playerid"], "rank": ld_opp["rank"]})
        r_ld_rep = self._call(13106, {"msg": 1})
        ld_vid = r_ld_rep[33106][0]["report"][0]["videoid"]

        st = player_state.load_player(self.TEMP_UID)
        self.assertIn(ar_vid, st["battle_videos"])
        self.assertEqual(st["battle_videos"][ar_vid]["is_video"], 1)
        self.assertIn(ld_vid, st["battle_videos"])
        self.assertEqual(st["battle_videos"][ld_vid]["is_video"], 1)
        self.assertGreaterEqual(st["tasks"]["daily_progress"].get("tower", 0), 2)
        self.assertGreaterEqual(st["tasks"]["daily_progress"].get("arena", 0), 1)
        self.assertGreaterEqual(st["tasks"]["daily_progress"].get("ladder", 0), 1)

        # 3. 奇遇派遣完整状态流转 (-1 -> 接取计时 >0 -> 付费刷新扣费保底 -> 加速领奖释放伙伴)
        send_cfg = config_loader.get_table("sendConfig")
        r_si = self._call(10506, {"msg": 1})
        tlist = r_si[30506][0]["task_list"]
        self.assertTrue(all(it["value"] == -1 for it in tlist))
        tid, tuid = tlist[0]["key"].split("_", 1)
        p_uid = st["partners"][5]["uid"]

        self._call(10507, {"task_id": tid, "task_uid": tuid, "uids": [p_uid]})
        r_si2 = self._call(10506, {"msg": 1})
        accepted_entry = next(it for it in r_si2[30506][0]["task_list"] if it["key"] == f"{tid}_{tuid}")
        self.assertGreater(accepted_entry["value"], 0)
        self.assertIn(f"{tid}_{tuid}#{p_uid}", r_si2[30506][0]["panters"])

        # 2 次免费刷新 + 第 3 次（首次付费刷新）扣费且必出 >=4 星品质任务
        self._call(10509, {"msg": 1})
        self._call(10509, {"msg": 1})
        dia_before = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"])
        r_paid = self._call(10509, {"msg": 1})
        dia_after = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"])
        self.assertLess(dia_after, dia_before)
        unaccepted_ids = [
            it["key"].split("_", 1)[0]
            for it in r_paid[30506][0]["task_list"]
            if it["value"] == -1
        ]
        self.assertTrue(
            any(int(send_cfg["task"][x]["quality"]) >= 4 for x in unaccepted_ids)
        )

        # 加速领奖并释放伙伴 is_task=0
        r_get = self._call(10508, {"task_id": tid, "task_uid": tuid})
        self.assertIn(50006, r_get)
        st_end = player_state.load_player(self.TEMP_UID)
        self.assertEqual(next(p for p in st_end["partners"] if p["uid"] == p_uid)["is_task"], 0)
        self.assertGreaterEqual(st_end["tasks"]["daily_progress"].get("dispatch", 0), 1)

    def test_07_wave3b_wending_bullring_multiteam_dianfeng_and_violence_buffs(self) -> None:
        # 0. Verify no handler key overlap between pvp_handlers and world_init_handlers on 179xx
        from handlers import pve_handlers, pvp_handlers, world_init_handlers

        pvp_keys: dict[int, Any] = {}
        world_keys: dict[int, Any] = {}
        pve_keys: dict[int, Any] = {}
        pvp_handlers.register(pvp_keys)
        world_init_handlers.register(world_keys)
        pve_handlers.register(pve_keys)
        self.assertEqual(set(pvp_keys) & set(world_keys), set())
        self.assertEqual(set(pvp_keys) & set(pve_keys), set())

        # 1. Wending (15000~15006)
        r_wd_open = self._call(15000, {"msg": 1})
        self.assertEqual(r_wd_open[35000][0]["state"], 1)
        r_wd_fi = self._call(15001, {"msg": 1})
        self.assertEqual(len(r_wd_fi[35001][0]["match"]), 3)
        r_wd_wm = self._call(15002, {"group": 1})
        self.assertGreaterEqual(len(r_wd_wm[35002][0]["infos"]), 2)
        r_wd_task = self._call(15003, {"msg": 2, "task_id": 1})
        self.assertEqual(r_wd_task[35003][0]["success"], 1)
        self.assertIn(50006, r_wd_task)
        r_wd_det = self._call(15004, {"play_id": "1", "type": 1})
        self.assertEqual(r_wd_det[35004][0]["play_id"], 1)
        r_wd_rep = self._call(15005, {"play_id": 1})
        hurt_id = r_wd_rep[35005][0]["hurt_list"]
        r_wd_hurt = self._call(15006, {"hurt_id": hurt_id})
        self.assertEqual(r_wd_hurt[35006][0]["hurt_id"], hurt_id)
        self.assertGreater(len(r_wd_hurt[35006][0]["player_infos"]), 0)

        # 2. Bullring (17901~17914 excluding 17903/17915)
        r_br_p = self._call(17901, {"type": 1})
        self.assertGreaterEqual(len(r_br_p[37901][0]["vo_list"]), 6)
        r_br_sq = self._call(17902, {"msg": 1})
        self.assertEqual(r_br_sq[37902][0]["success"], 1)
        r_br_f = self._call(17904, {"msg": 1})
        self.assertIn(50001, r_br_f)
        self.assertIn(37903, r_br_f)
        self._call(17905, {"msg": 1})
        self._call(17906, {"msg": 1})
        r_br_send = self._call(17907, {"msg": "稳赢"})
        self.assertEqual(r_br_send[37907][0]["success"], 1)
        self._call(17908, {"info": "star_1"})
        r_br_rec = self._call(17909, {"msg": 1})
        self.assertEqual(len(r_br_rec[37909][0]["infos"]), 1)
        r_br_buy = self._call(17910, {"msg": 1})
        self.assertEqual(r_br_buy[37910][0]["buy_num"], 1)
        r_br_get = self._call(17911, {"msg": 1})
        self.assertIn(50006, r_br_get)
        self._call(17912, {"msg": 1})
        self._call(17913, {"cid": "12010212", "link_cid": "12020212"})
        r_br_tm = self._call(17914, {"msg": 1, "form_list": [{"form_id": 1, "form_list": [("2", "p_1001")], "type": 1}]})
        self.assertEqual(r_br_tm[37914][0]["success"], 1)

        # 3. Multi-team (10403~10406) & Dianfeng (12201~12203)
        r_trec = self._call(10403, {"type": 1})
        self.assertGreater(len(r_trec[30403][0]["team_list"]), 0)
        r_taw = self._call(10404, {"type": 1, "index": 1, "cid": "12010212"})
        self.assertEqual(r_taw[30404][0]["state"], 1)
        r_mt = self._call(
            10405,
            {
                "form_list": [{"form_id": 1, "form_list": [("2", "p_1001")]}, {"form_id": 2, "form_list": [("4", "p_1002")]}],
                "id_list": [2, 3],
            },
        )
        self.assertIn(30402, r_mt)
        r_kf = self._call(10406, {"team": 4, "form_list": {"form_id": 1, "form_list": [("6", "p_1003")]}})
        self.assertEqual(r_kf[30402][0]["team"], 4)

        import config_loader

        partner_cfg = config_loader.get_table("partnerConfig")
        st_df0 = player_state.load_player(self.TEMP_UID)
        p_cnt0 = len(st_df0["partners"])
        r_df_buy = self._call(12201, {"dianid": "camp_1", "type_num": 1})
        self.assertEqual(r_df_buy[32201][0]["suc"], 1)
        res_1 = r_df_buy[32201][0]["result_list"]
        self.assertEqual(len(res_1), 1)
        st_df1 = player_state.load_player(self.TEMP_UID)
        drawn_cid = res_1[0].split("#", 1)[0]
        if drawn_cid in partner_cfg:
            self.assertEqual(len(st_df1["partners"]), p_cnt0 + 1)
        else:
            cid_int = int(drawn_cid)
            cnt0 = sum(int(it.get("count", 0)) for it in st_df0.get("bag", []) if int(it.get("cid", 0)) == cid_int)
            cnt1 = sum(int(it.get("count", 0)) for it in st_df1.get("bag", []) if int(it.get("cid", 0)) == cid_int)
            self.assertGreater(cnt1, cnt0)

        # 10-draw grants [203000008, 300] bonus; type_num=3 conversion deterministically adds 1 5-star partner
        r_df_10 = self._call(12201, {"dianid": "camp_1", "type_num": 10})
        self.assertEqual(r_df_10[32201][0]["suc"], 1)
        self.assertEqual(len(r_df_10[32201][0]["result_list"]), 10)
        p_cnt_before_conv = len(player_state.load_player(self.TEMP_UID)["partners"])
        r_df_conv = self._call(12201, {"dianid": "camp_1", "type_num": 3})
        self.assertEqual(r_df_conv[32201][0]["suc"], 1)
        self.assertEqual(len(player_state.load_player(self.TEMP_UID)["partners"]), p_cnt_before_conv + 1)
        p_uid = player_state.load_player(self.TEMP_UID)["partners"][-1]["uid"]
        r_df_z = self._call(12202, {"uid": p_uid})
        self.assertEqual(r_df_z[32202][0]["suc"], 1)
        r_df_s = self._call(12203, {"lastuid": p_uid})
        self.assertEqual(r_df_s[32203][0]["suc"], 1)

        # 4. Violence Buff & Support & Buy (12104~12108, 12111)
        r_zy = self._call(12104, {"msg": 1})
        self.assertGreater(len(r_zy[32104][0]["friendpets"]), 0)
        r_zyd = self._call(12105, {"tyepnum": 0, "playerid": "npc_100002", "uid": "fp_1"})
        self.assertEqual(r_zyd[32105][0]["petdata"]["uid"], "fp_1")
        r_faw = self._call(12106, {"dianid": 1})
        self.assertIn(50006, r_faw)
        r_buf = self._call(12107, {"msg": 1})
        self.assertEqual(len(r_buf[32107][0]["buffs"]), 3)
        chosen_buff = r_buf[32107][0]["buffs"][0]
        r_sel = self._call(12108, {"buffid": chosen_buff})
        self.assertEqual(r_sel[32108][0]["buffid"], chosen_buff)
        self.assertIn(chosen_buff, player_state.load_player(self.TEMP_UID)["violence"]["buffs"])
        r_vbuy = self._call(12111, {"msg": 1})
        self.assertEqual(r_vbuy[32109][0]["power"], 140)

    def test_08_wave4b_wending_video_daoguan_shenqi_and_holybeast(self) -> None:
        from handlers import pve_handlers, pvp_handlers, world_init_handlers

        pvp_keys: dict[int, Any] = {}
        world_keys: dict[int, Any] = {}
        pve_keys: dict[int, Any] = {}
        pvp_handlers.register(pvp_keys)
        world_init_handlers.register(world_keys)
        pve_handlers.register(pve_keys)
        self.assertEqual(set(pvp_keys) & set(world_keys), set())
        self.assertEqual(set(pve_keys) & set(world_keys), set())
        self.assertEqual(set(pvp_keys) & set(pve_keys), set())

        # 1. Wending deep (15007~15012) & Bullring star zan (17916) & Video like/share (12302, 12304)
        r_g = self._call(15007, {"msg": 1})
        self.assertIn(35007, r_g)
        self.assertTrue(r_g[35007][0]["leftmultis"])
        r_th = self._call(15008, {"player_id": "100001", "num": 50})
        self.assertEqual(r_th[35008][0]["success"], 1)
        r_rb = self._call(15009, {"type": 2})
        self.assertIn(50006, r_rb)
        r_rbr = self._call(15010, {"msg": 1})
        self.assertGreater(len(r_rbr[35010][0]["record"]), 0)
        r_myg = self._call(15011, {"msg": 1})
        self.assertEqual(len(r_myg[35011][0]["infos"]), 1)
        r_sea = self._call(15012, {"season": 1})
        self.assertEqual(len(r_sea[35012][0]["infos"]), 3)

        r_sz = self._call(17916, {"player_id": "rob_1"})
        self.assertTrue(r_sz[37916][0]["infos"].startswith("rob_1_1_"))

        r_vt1 = self._call(12302, {"fight_uid": "1"})
        r_vt2 = self._call(12302, {"fight_uid": "1"})
        self.assertEqual(r_vt2[32302][0]["video_zan_num"], r_vt1[32302][0]["video_zan_num"] + 1)
        r_vs = self._call(12304, {"channel": "world", "videoid": 1, "videotype": 1, "leftname": "A", "rigthname": 2})
        self.assertEqual(r_vs[32304][0]["suc"], 1)

        # 2. DaoGuan friend hire/dispatch & shop (12603, 12604, 12608)
        r_dgh = self._call(12603, {"msg": 1})
        self.assertGreater(len(r_dgh[32603][0]["friendpets"]), 0)
        fp0 = r_dgh[32603][0]["friendpets"][0]
        r_dgd0 = self._call(12604, {"tyepnum": 0, "playerid": fp0["playerid"], "uid": fp0["uid"]})
        self.assertEqual(r_dgd0[32604][0]["petdata"]["uid"], fp0["uid"])
        r_dgd1 = self._call(12604, {"tyepnum": 1, "playerid": "100001", "uid": "p_1001"})
        self.assertIn(50006, r_dgd1)
        r_dgshop = self._call(12608, {"pointid": "1", "shopid": 2, "num": 3})
        self.assertIn("2#3", r_dgshop[32608][0]["shops"])
        self.assertIn(50006, r_dgshop)
        st_dg = player_state.load_player(self.TEMP_UID)["daoguan"]
        self.assertEqual(st_dg["shop_bought"].get("2"), 3)
        self.assertEqual(len(st_dg["otherpet"]), 1)

        # 3. Shenqi full progression (17210~17224, 17226, 17228, 17229, 17231~17233)
        p_pow0 = int(player_state.load_player(self.TEMP_UID)["partners"][0]["power"])
        self.assertEqual(self._call(17210, {"team": 1, "form_id": 1})[37210][0]["suc"], 1)
        r_tr = self._call(17212, {"msg": 1, "function_type": 1})
        self.assertIn(37212, r_tr)
        r_trg = self._call(17213, {"type": 1, "num": 2, "function_type": 1})
        self.assertEqual(len(r_trg[37213][0]["result_list"]), 2)
        self.assertIn(50006, r_trg)

        self.assertIn(37214, self._call(17214, {"msg": 1}))
        # Unowned sq_id rejected by 17215/17216; owned unlocks fetter/bless/link progression
        self.assertEqual(self._call(17215, {"sqid_arr": [1, 2]})[37215][0].get("sqfetter", []), [])
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: [
                st.setdefault("artifact_state", {}).setdefault("owned", []).append(sid)
                for sid in ("1", "2")
                if sid not in [str(x) for x in (st.get("artifact_state") or {}).get("owned", [])]
            ],
        )
        r_fa = self._call(17215, {"sqid_arr": [1, 2]})
        self.assertGreater(len(r_fa[37215][0]["sqfetter"]), 0)
        self.assertEqual(self._call(17216, {"sqitem_id": 2})[37216][0]["sqitem_id"], 2)

        self.assertEqual(self._call(17217, {"shenqi_id": 1})[37217][0]["success"], 1)
        self.assertEqual(self._call(17217, {"shenqi_id": 99})[37217][0]["success"], 0)
        r_ql = self._call(17218, {"type": 2, "shenqi_id": 1, "lock_id": "1"})
        self.assertEqual(len(r_ql[37218][0]["skills"]), 3)
        self.assertEqual(self._call(17218, {"type": 3, "shenqi_id": 1})[37218][0]["type"], 3)
        self.assertEqual(self._call(17219, {"shenqi_id": 1})[37219][0]["success"], 1)
        self.assertEqual(self._call(17220, {"player_id": "100001", "shenqi": 1, "type": 0})[37220][0]["sqdatas"]["id"], 1)
        self.assertEqual(self._call(17221, {"shenqi_id": 1})[37221][0]["success"], 1)

        self.assertEqual(self._call(17222, {"sq_id": 1})[37222][0]["sq_id"], 1)
        r_mk = self._call(17226, {"sq_id": 1, "idx": 1, "stone_uid": "st_101", "type": 1})
        self.assertGreater(r_mk[37226][0]["score"], 0)
        r_allup = self._call(17228, {"sq_id": 1, "uid_list": "2#st_102_3#st_103"})
        self.assertIn(37225, r_allup)
        self.assertIn(37226, r_allup)
        r_sup = self._call(17223, {"sq_id": 1, "idx": "1#st_101", "type": 1, "level": 2})
        self.assertIn(37222, r_sup)
        r_scui = self._call(17224, {"sq_id": 1, "cui_id": 2, "type": 1})
        self.assertEqual(r_scui[37222][0]["cui_id"], 2)
        self.assertEqual(self._call(17229, {"uid": "st_101", "type": 1})[37229][0]["success"], 1)

        r_attr = self._call(17231, {"sq_id": "1"})
        self.assertEqual(r_attr[37231][0]["success"], 1)
        r_sj_up = self._call(17232, {"shenqi_id": 1, "type": 1, "opt": 101})
        self.assertGreater(r_sj_up[37232][0]["id"], 0)
        r_sj_rst = self._call(17232, {"shenqi_id": 1, "type": 2, "opt": 0})
        self.assertIn("#", r_sj_rst[37232][0]["award"])
        r_lk = self._call(17233, {"super_code": 1, "position": 1, "link_code": 2})
        self.assertEqual(len(r_lk[37201][0]["sqdatas"]), 1)
        self.assertEqual(r_lk[37201][0]["sqdatas"][0]["link_main"], 2)

        r_bk = self._call(17211, {"shenqi_id": 1})
        self.assertEqual(r_bk[37211][0]["sqdata"]["level"], 1)

        p_pow_after_sq = int(player_state.load_player(self.TEMP_UID)["partners"][0]["power"])
        self.assertGreater(p_pow_after_sq, p_pow0)

        # 4. Holy Beast & Bloodline (19901~19906)
        r_hb_act = self._call(19901, {"type": 1, "id": 1, "num": 1})
        self.assertEqual(r_hb_act[39901][0]["infos"][0]["activation"], 1)
        r_hb_up = self._call(19901, {"type": 2, "id": 1, "num": 3})
        self.assertEqual(r_hb_up[39901][0]["infos"][0]["lv"], 4)
        self.assertEqual(self._call(19901, {"type": 3, "id": 1, "num": 1})[39901][0]["infos"][0]["stage"], 1)
        r_hb_tm = self._call(19902, {"team": "1#0#0", "type": 1, "change_team": "1"})
        self.assertEqual(r_hb_tm[39902][0]["suc"], 1)
        r_hb_bld = self._call(19903, {"type": 1, "id": 1, "item": [{"key": "1", "value": "bl_1"}]})
        self.assertEqual(r_hb_bld[39903][0]["id"], 1)
        self.assertEqual(self._call(19904, {"uid": "bl_1", "skill": 401001001})[39904][0]["result"], 1)
        self.assertEqual(self._call(19905, {"uid": "bl_1", "type": 1})[39905][0]["result"], 1)
        r_hb_ok = self._call(19906, {"type": 1})
        self.assertGreater(len(r_hb_ok[39906][0]["equips"]), 0)

        p_pow_after_hb = int(player_state.load_player(self.TEMP_UID)["partners"][0]["power"])
        self.assertGreater(p_pow_after_hb, p_pow_after_sq)

    def test_09_wave5b_team_fb_trials_champion_zhulu_weimian_and_contest(self) -> None:
        from handlers import pve_handlers, pvp_handlers, world_init_handlers

        pvp_keys: dict[int, Any] = {}
        world_keys: dict[int, Any] = {}
        pve_keys: dict[int, Any] = {}
        pvp_handlers.register(pvp_keys)
        world_init_handlers.register(world_keys)
        pve_handlers.register(pve_keys)
        self.assertEqual(set(pvp_keys) & set(world_keys), set())
        self.assertEqual(set(pve_keys) & set(world_keys), set())
        self.assertEqual(set(pvp_keys) & set(pve_keys), set())

        # 1. Team FB (13701~13708) & Team Tower (13801~13808)
        self.assertIn(33701, self._call(13701, {"msg": 1}))
        self.assertEqual(self._call(13702, {"level": "30"})[33702][0]["level"], "30")
        self.assertEqual(self._call(13703, {"type": 1, "team_id": "tfb_1"})[33703][0]["type"], 1)
        r_tfb_f = self._call(13704, {"type": 1, "level": "30"})
        self.assertIn(50001, r_tfb_f)
        self.assertEqual(r_tfb_f[50001][0]["id"], 414000001)
        self.assertEqual(self._call(13705, {"team_id": "tfb_1"})[33705][0]["success"], 1)
        self.assertIn(33706, self._call(13706, {"content": "开打"}))
        self.assertIn("#", self._call(13707, {"type": 1})[33707][0]["pass"])
        self.assertIn("2#1", self._call(13708, {"type": 1, "id": 2})[33708][0]["infos"])

        self.assertIn(33801, self._call(13801, {"msg": 1}))
        self.assertEqual(self._call(13802, {"layer": 1})[33802][0]["layer"], 1)
        self.assertEqual(self._call(13803, {"layer": 1, "pass": 1})[33803][0]["layer"], 1)
        self.assertEqual(self._call(13804, {"layer": 1, "type": 1})[33804][0]["layer"], 1)
        r_pt_f = self._call(13805, {"layer": 1, "type": 1, "pass": 1})
        self.assertIn(50001, r_pt_f)
        self.assertEqual(player_state.load_player(self.TEMP_UID)["team_fb"]["pt_pass"], 2)
        self._call(13805, {"layer": 1, "type": 1, "pass": 10})
        self.assertGreaterEqual(player_state.load_player(self.TEMP_UID)["team_fb"]["pt_layer"], 2)
        self.assertEqual(self._call(13806, {"layer": 1, "team_id": "tpt_1"})[33806][0]["layer"], 1)
        self.assertIn(33807, self._call(13807, {"content": "冲层", "layer": 1}))
        r_pt_buy = self._call(13808, {"msg": 1})
        self.assertEqual(r_pt_buy[33801][0]["buy"], 1)

        # 2. Train (140xx), Camp Trail (143xx), Trial Camp (152xx), ShenWei (161xx)
        self.assertIn(34001, self._call(14001, {"msg": 1}))
        r_tr = self._call(14002, {"type": 1, "pass": 1, "form": {"form_id": 1, "form_list": []}})
        self.assertIn(50001, r_tr)
        self.assertGreaterEqual(r_tr[34001][0]["infos"][0]["value"], 1)

        self.assertEqual(len(self._call(14301, {"msg": 1})[34301][0]["open"]), 5)
        self.assertEqual(self._call(14302, {"type": 2})[34302][0]["type"], 2)
        self.assertIn(34303, self._call(14303, {"type": 2}))
        self.assertGreater(len(self._call(14305, {"layer": 1})[34305][0]["infos"]), 0)
        r_ctc = self._call(14306, {"layer": 1, "is_sweep": 0})
        self.assertIn(50001, r_ctc)
        self.assertIn(34301, r_ctc)
        # Reach milestone 5 before claiming 14304
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("team_fb", {}).setdefault("trials", {}).setdefault("camp_trail", {}).__setitem__("2", 5),
        )
        r_ctg = self._call(14304, {"key": 5, "type": 2})
        self.assertIn(50006, r_ctg)

        self.assertIn(35201, self._call(15201, {"msg": 1}))
        self._call(15202, {"type_num": 1, "tou_id": "p_1001", "index_num": 0})
        r_xc = self._call(15202, {"type_num": 2, "tou_id": "p_1001", "index_num": 0})
        self.assertEqual(r_xc[35202][0]["suc"], 1)
        self.assertEqual(r_xc[35201][0]["downs_list"][0]["type_num"], 1)
        self.assertGreater(r_xc[35201][0]["downs_list"][0]["time_num"], 0)
        self.assertEqual(self._call(15203, {"type_num": 1, "index_num": 2})[35203][0]["suc"], 1)

        self.assertEqual(self._call(16101, {"msg": 1})[36101][0]["towIndex"], -1)
        r_sw = self._call(16102, {"towIndex": 10001})
        self.assertIn(50001, r_sw)
        self.assertEqual(r_sw[36101][0]["towIndex"], 10001)

        # 3. Champion (135xx), Zhulu (165xx), WeiMian (195xx), Contest (197xx)
        self.assertGreater(len(self._call(13501, {"msg": 1})[33501][0]["roles"]), 0)
        self.assertEqual(len(self._call(13502, {"msg": 1})[33502][0]["roles"]), 2)
        self.assertIn(33503, self._call(13503, {"msg": 1}))
        self.assertEqual(self._call(13504, {"msg": 1})[33504][0]["is_data"], 1)
        self.assertEqual(self._call(13505, {"player_id": "rob_1"})[33505][0]["player_id"], "rob_1")
        self.assertIn(33506, self._call(13506, {"type": 1}))
        self.assertEqual(self._call(13507, {"msg": 1})[33507][0]["have"], 1)
        self.assertEqual(self._call(13508, {"txt": "加油"})[33508][0]["txt"], "加油")
        r_ch_bet = self._call(13511, {"player_id": "100001", "num": 50})
        self.assertEqual(r_ch_bet[33511][0]["success"], 1)
        self.assertIn(33509, r_ch_bet)

        self.assertEqual(self._call(16500, {"msg": 1})[36500][0]["our"], 1)
        self.assertIn(50001, self._call(16501, {"msg": 2}))
        self.assertGreater(len(self._call(16502, {"type": 1})[36502][0]["role_list"]), 0)
        self.assertEqual(self._call(16503, {"player_id": "rob_1"})[36503][0]["player_id"], "rob_1")
        self.assertIn(50006, self._call(16505, {"msg": 1}))
        self.assertEqual(self._call(16506, {"gift_id": "gift_1"})[36506][0]["gift_id"], "gift_1")

        self.assertIn(39501, self._call(19501, {"msg": 1}))
        self.assertEqual(self._call(19502, {"msg": 1})[39502][0]["suc"], 1)
        r_wm_c = self._call(19503, {"id": "rob_1"})
        self.assertIn(50001, r_wm_c)
        self.assertLess(player_state.load_player(self.TEMP_UID)["champion"]["weimian_rank"], 50)
        self.assertIn(39505, self._call(19505, {"type": 1}))
        self.assertIn(39506, self._call(19506, {"times": 1}))
        self.assertIn(39507, self._call(19507, {"type": 1}))
        self.assertGreater(len(self._call(19508, {"type": 1, "page": 1})[39508][0]["video"]), 0)

        self.assertIn(39701, self._call(19701, {"type": 1}))
        self.assertIn(39702, self._call(19702, {"type": 1}))
        self.assertIn(39703, self._call(19703, {"index": 1}))
        self.assertEqual(self._call(19704, {"index": 1, "team_list": ["p_1001", "p_1002"]})[39704][0]["suc"], 1)
        self.assertIn(39705, self._call(19705, {"type": 1}))
        self.assertGreater(len(self._call(19706, {"type": 1})[39706][0]["ranks"]), 0)
        self.assertIn(50001, self._call(19707, {"video_id": "1"}))

    def test_10_wave6b_mist_jingwu_boss_blackhand_jidao_bahuang_shanggu(self) -> None:
        from handlers import pve_handlers, pvp_handlers, world_init_handlers

        pvp_keys: dict[int, Any] = {}
        world_keys: dict[int, Any] = {}
        pve_keys: dict[int, Any] = {}
        pvp_handlers.register(pvp_keys)
        world_init_handlers.register(world_keys)
        pve_handlers.register(pve_keys)
        self.assertEqual(set(pvp_keys) & set(world_keys), set())
        self.assertEqual(set(pve_keys) & set(world_keys), set())
        self.assertEqual(set(pvp_keys) & set(pve_keys), set())

        # 1. Team PT test (13813) & Mist OneKey (16614~16615)
        self.assertIn(33801, self._call(13813, {"type": 1}))
        r_ms = self._call(16614, {"times": 2})
        self.assertEqual(r_ms[36614][0]["times"], 2)
        self.assertIn(50006, r_ms)
        r_mw = self._call(16615, {"type": 1})
        self.assertIn(50006, r_mw)
        self.assertGreaterEqual(len(player_state.load_player(self.TEMP_UID)["mist"]["fog_cleared"]), 2)

        # 2. JingWu & DaoGuan Bulk (13901~13911)
        self.assertGreater(len(self._call(13901, {"tou_list": ["p_1001"]})[33901][0]["tou_list"]), 0)
        self.assertEqual(self._call(13902, {"msg": 1})[33902][0]["challgen_id"], 1000001)
        self.assertEqual(self._call(13903, {"msg": 1})[33903][0]["has_tous"], 1)
        r_jwc = self._call(13904, {"challge_id": 1000001, "challge_type": 1, "uid": "p_1001", "is_tiao": 0})
        self.assertIn(50001, r_jwc)
        self.assertEqual(r_jwc[33904][0]["is_scu"], 1)
        self.assertEqual(len(r_jwc[33904][0]["shen_shops"][0].split("_")), 7)
        self.assertIn(33905, self._call(13905, {"msg": 1}))
        self.assertGreater(len(self._call(13906, {"msg": 1})[33906][0]["ranks"]), 0)
        self.assertIn(33907, self._call(13907, {"y_type": "1", "uid": "p_1001"}))
        self.assertEqual(self._call(13908, {"uid": "p_1001"})[33908][0]["uid"], "p_1001")
        r_jwb = self._call(13909, {"j_id": 101})
        self.assertIn(50006, r_jwb)
        # 101 already bought via 13909 -> 13910 skips 101 and buys only 102 (count=1)
        self.assertEqual(self._call(13910, {"shop_ids": "101_102"})[33910][0]["count"], 1)
        self.assertEqual(self._call(13911, {"choose_list": "101_102"})[33911][0]["suc"], 1)
        self.assertGreaterEqual(player_state.load_player(self.TEMP_UID)["jingwu"]["duanguan"], 2)

        # 3. Boss Attack (14101~14103) & Black Hand (14201~14207)
        r_ba = self._call(14101, {"msg": 1})
        self.assertEqual(r_ba[34101][0]["type"], 1)
        self.assertEqual(r_ba[34101][0]["boss"], "0")
        self.assertGreater(len(self._call(14102, {"msg": 1})[34102][0]["robs"]), 0)
        self.assertIn(50001, self._call(14103, {"type": 1, "target_id": "rob_1"}))

        self.assertIn(34201, self._call(14201, {"msg": 1}))
        r_bh2 = self._call(14202, {"chapter": 1})
        self.assertEqual(r_bh2[34202][0]["chapter"], 1)
        self.assertEqual(len(r_bh2[34202][0]["infos"][0]["key"]), 6)
        self.assertEqual(self._call(14203, {"msg": 1})[34203][0]["buy"], 1)
        self.assertEqual(self._call(14204, {"chapter": 1})[34204][0]["chapter"], 1)
        # Unreached 10-star box is blocked; reaching 10 stars grants award
        self.assertNotIn(50006, self._call(14205, {"chapter": 1, "key": "10"}))
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("jingwu", {}).setdefault("black_hand_stars", {}).setdefault("1", {}).update(
                {f"10010{i}": "1_1_1" for i in range(1, 5)}
            ),
        )
        self.assertIn(50006, self._call(14205, {"chapter": 1, "key": "10"}))
        r_bh6 = self._call(14206, {"pass": 100101})
        self.assertIn(50001, r_bh6)
        self.assertEqual(r_bh6[34201][0]["chapter"], 1)
        self.assertEqual(self._call(14207, {"msg": 1})[34207][0]["success"], 1)

        # 4. JiDao (14401~14415)
        self.assertEqual(self._call(14401, {"type": 1})[34401][0]["type"], 1)
        self.assertIn(34402, self._call(14402, {"type": 1}))
        self.assertGreater(len(self._call(14403, {"legend": 1})[34403][0]["infos"]), 0)
        self.assertGreater(len(self._call(14404, {"type": 1})[34404][0]["infos"]), 0)
        self.assertIn(34405, self._call(14405, {"record_id": 1}))
        self.assertIn(34406, self._call(14406, {"hurt_id": "1"}))
        self.assertEqual(self._call(14407, {"msg": 1})[34407][0]["buy"], 1)
        self.assertIn(50006, self._call(14408, {"key": "1"}))
        self.assertIn(34409, self._call(14409, {"type": 1}))
        self.assertIn(34410, self._call(14410, {"type": 1}))
        r_jdf = self._call(14411, {"type": 1})
        self.assertIn(50001, r_jdf)
        self.assertGreater(player_state.load_player(self.TEMP_UID)["jingwu"]["jidao_hurt"], 0)
        self.assertEqual(self._call(14412, {"opt": 1})[34412][0]["opt"], 1)
        self.assertGreater(len(self._call(14413, {"msg": 1})[34413][0]["infos"]), 0)
        self.assertIn(34413, self._call(14414, {"playerid": "100001"}))
        self.assertGreater(len(self._call(14415, {"msg": 1})[34415][0]["rank_list"]), 0)

        # 5. BaHuang (18201~18211) & ShangGu (18301~18311)
        r_bh = self._call(18201, {"msg": 1})
        self.assertEqual(len(r_bh[38201][0]["splayers"]), 3)
        opp_id = r_bh[38201][0]["splayers"][0]["playid"]
        self.assertIn(38202, self._call(18202, {"msg": 1}))
        self.assertIn(38203, self._call(18203, {"msg": 1}))
        self.assertIn(50006, self._call(18204, {"playid": opp_id}))
        r_bhi = self._call(18205, {"type": 1})
        self.assertEqual([kv["key"] for kv in r_bhi[38205][0]["is_invis"]], ["34", "35", "36"])
        self.assertEqual(self._call(18206, {"type": 1, "is_invis": [{"key": "34", "value": 1}]})[38206][0]["suc"], 1)
        self.assertEqual(len(self._call(18207, {"msg": 1})[38207][0]["emylist"]), 3)
        # Unreached BaHuang award before fighting must NOT grant
        self.assertNotIn(50006, self._call(18208, {"awradid": "1"}))
        self.assertIn(38209, self._call(18209, {"playid": opp_id, "rank": 1}))
        r_bh_f = self._call(18210, {"playid": opp_id, "my_teamId": [], "is_tiao": 0, "rank": 1})
        self.assertIn(50001, r_bh_f)
        self.assertTrue(str(r_bh_f[50001][0]["id"]).startswith("450"))
        # After 1 fight, awradid="1" succeeds once
        self.assertIn(50006, self._call(18208, {"awradid": "1"}))
        self.assertNotIn(50006, self._call(18208, {"awradid": "1"}))
        self.assertEqual(self._call(18211, {"change_1": 1, "change_2": 2})[38211][0]["suc"], 1)

        self.assertIn(38301, self._call(18301, {"msg": 1}))
        self.assertEqual(self._call(18302, {"small_id": 10100, "story_id": 1})[38302][0]["suc"], 1)
        # Unreached / invalid small_id must NOT grant awards before clearing
        self.assertNotIn(50006, self._call(18303, {"small_id": 10100}))
        # Clear all 5 nodes of 10100 (node_count=5) and all 6 nodes of 50100 (node_count=6)
        for b_idx in range(1, 6):
            r_sg_f = self._call(18304, {"small_id": 10100, "battle_index": b_idx, "from": {"form_id": 1, "form_list": []}})
            self.assertIn(50001, r_sg_f)
            self.assertTrue(str(r_sg_f[50001][0]["id"]).startswith("451"))
        self.assertIn(50006, self._call(18303, {"small_id": 10100}))
        self.assertIn(38305, self._call(18305, {"type": 1}))
        self.assertIn(38306, self._call(18306, {"small_id": 10100, "battle_id": 1}))
        self.assertIn(38307, self._call(18307, {"key": 1}))
        self.assertEqual(self._call(18308, {"small_id": 50100, "story_id": 1})[38308][0]["suc"], 1)
        for b_idx in range(1, 7):
            r_sga_f = self._call(18310, {"small_id": 50100, "battle_index": b_idx, "from": {"form_id": 1, "form_list": []}})
            self.assertIn(50001, r_sga_f)
            self.assertTrue(str(r_sga_f[50001][0]["id"]).startswith("519"))
        self.assertIn(50006, self._call(18309, {"small_id": 50100}))
        self.assertIn(38311, self._call(18311, {"small_id": 1001, "battle_id": 1}))

    def test_11_wave7b_kf3v3_and_king_war(self) -> None:
        # 1. Confirm zero overlap between pve, pvp, and world_init
        pve_map: dict = {}
        pvp_map: dict = {}
        wi_map: dict = {}
        from handlers import pve_handlers, pvp_handlers, world_init_handlers

        pve_handlers.register(pve_map)
        pvp_handlers.register(pvp_map)
        world_init_handlers.register(wi_map)
        self.assertFalse(set(pve_map) & set(pvp_map))
        self.assertFalse(set(pvp_map) & set(wi_map))

        # 2. KF3v3 (15101~15117)
        r_init0 = self._call(15101, {"msg": 1})
        self.assertIn(35101, r_init0)
        self.assertIn(35102, self._call(15102, {"msg": 1}))
        self.assertIn(35103, self._call(15103, {"send_type": 1}))
        r_do = self._call(15104, {"do_type": 2, "team_id": 1008})
        self.assertEqual(r_do[35104][0]["team_ids"], [1008])
        self.assertEqual(self._call(15105, {"msg": 1})[35105][0]["suc"], 1)
        self.assertEqual(self._call(15108, {"name_txt": "星海战队", "level": 5, "power": 1000, "ne_shen": 1, "ne_fight": 0})[35108][0]["suc"], 1)
        r_init1 = self._call(15101, {"msg": 1})
        self.assertEqual(r_init1[35101][0]["is_baoming"], 1)
        self.assertEqual(r_init1[35101][0]["is_createam"], 1)
        self.assertEqual(r_init1[35101][0]["myteams"]["team_name"], "星海战队")
        self.assertIn(35109, self._call(15109, {"send_type": 1}))
        self.assertEqual(self._call(15110, {"do_type": 1, "playerid": "rob_1"})[35110][0]["suc"], 1)
        self.assertEqual(self._call(15111, {"do_type": 1, "playerids": [str(self.TEMP_UID), "rob_1"]})[35111][0]["suc"], 1)
        self.assertEqual(self._call(15107, {"do_type": 1, "player_id": "rob_1"})[35107][0]["suc"], 1)

        r_chal = self._call(15112, {"team_id": 2001, "is_tiao": 1})
        self.assertIn(50001, r_chal)
        self.assertIn(35112, r_chal)
        self.assertIn(50006, r_chal)
        self.assertTrue(str(r_chal[50001][0]["id"]).startswith("420"))

        r_co = self._call(15113, {"msg": 1})
        self.assertGreaterEqual(r_co[35113][0]["challge_num"], 1)
        self.assertEqual(self._call(15114, {"key_str": "1"})[35114][0]["suc"], 1)

        r_jl = self._call(15115, {"msg": 1})
        self.assertGreaterEqual(len(r_jl[35115][0]["lists"]), 1)
        jl_id = int(r_jl[35115][0]["lists"][0]["jl_id"])
        r_lx = self._call(15116, {"ji_id": jl_id})
        self.assertGreaterEqual(len(r_lx[35116][0]["lists"]), 1)
        vid_kf = str(r_lx[35116][0]["lists"][0]["vo_id"])
        r_v1 = self._call(15117, {"video_id": vid_kf})
        self.assertIn(50001, r_v1)
        self.assertTrue(str(r_v1[50001][0]["id"]).startswith("420"))

        self.assertEqual(self._call(15106, {"msg": 1})[35106][0]["suc"], 1)
        self.assertEqual(self._call(15101, {"msg": 1})[35101][0]["is_baoming"], 0)
        st_kf = player_state.load_player(self.TEMP_UID)
        self.assertGreater(int(st_kf["kf3v3"]["score"]), 1000)
        self.assertIn("1", st_kf["kf3v3"]["awards_claimed"])

        # 3. KingWar (17301~17315)
        st_before = player_state.load_player(self.TEMP_UID)
        p0_before = int(st_before["partners"][0]["power"])

        r_kw = self._call(17301, {"msg": 1})
        self.assertIn(37301, r_kw)
        self.assertGreaterEqual(len(r_kw[37301][0]["rank_list"]), 3)
        whole0 = r_kw[37301][0]["whole_list"][0]["value"].split("_")
        self.assertEqual(len(whole0), 5)
        self.assertIn(whole0[3], ("60200001", "60200002", "60200003"))
        self.assertIn(37302, self._call(17302, {"msg": 1}))
        self.assertIn(37303, self._call(17303, {"msg": 1}))

        r_act = self._call(17304, {"type": 1, "player_id": "rob1"})
        self.assertIn(37302, r_act)
        self.assertIn(50004, r_act)
        self.assertIn(37305, self._call(17305, {"msg": 1}))
        self.assertIn(37306, self._call(17306, {"msg": 1}))
        self.assertIn(37308, self._call(17308, {"msg": 1}))
        self.assertIn(37309, self._call(17309, {"player_id": "rob1", "type": 1}))

        r_buy = self._call(17310, {"count": 2})
        self.assertGreaterEqual(r_buy[37310][0]["buy_num"], 2)

        # type=1 is query only; type=2 claims reward once
        r_awd_q = self._call(17311, {"type": 1})
        self.assertEqual(r_awd_q[37311][0]["is_get"], 0)
        self.assertNotIn(50006, r_awd_q)
        r_awd = self._call(17311, {"type": 2})
        self.assertEqual(r_awd[37311][0]["is_get"], 1)
        self.assertIn(50006, r_awd)
        self.assertIn(50004, r_awd)
        self.assertNotIn(50006, self._call(17311, {"type": 2}))

        r_f = self._call(17312, {"msg": 1})
        self.assertIn(50001, r_f)
        self.assertIn(37312, r_f)
        self.assertIn(50006, r_f)
        self.assertTrue(str(r_f[50001][0]["id"]).startswith("457"))
        self.assertGreater(int(r_f[37312][0]["score"]), 1000)
        f_infos = r_f[37312][0]["infos"].split("_")
        self.assertEqual(len(f_infos), 5)
        self.assertIn(f_infos[3], ("60200001", "60200002", "60200003"))

        r_rec = self._call(17307, {"msg": 1})
        self.assertGreaterEqual(len(r_rec[37307][0]["records"]), 1)

        self.assertEqual(self._call(17314, {"dec": "王者无敌"})[37314][0]["success"], 1)
        r_dec = self._call(17313, {"msg": 1})
        self.assertTrue(any("王者无敌" in kv["value"] for kv in r_dec[37313][0]["dec_list"]))

        r_vid = self._call(17315, {"video_id": str(r_f[50001][0]["uid"]), "type": 1})
        self.assertIn(50001, r_vid)
        self.assertTrue(str(r_vid[50001][0]["id"]).startswith("457"))

        st_after = player_state.load_player(self.TEMP_UID)
        self.assertGreater(int(st_after["partners"][0]["power"]), p0_before)
        self.assertGreater(int(st_after["king_war"]["score"]), 1000)
        self.assertEqual(st_after["king_war"]["declare"], "王者无敌")

    def test_12_trial_and_dongtian_audit(self) -> None:
        import battle_engine

        # 1. Tower (11604) & DailyFB (10902/10906) reward sync & pre-deduction check
        r_tw = self._call(11604, {"towerid": 10002, "challengetype": 1})
        self.assertIn(50001, r_tw)
        self.assertIn(50006, r_tw)

        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st["daily_fb"]["used"].__setitem__("1", 2),
                st["currencies"].__setitem__("200000003", 0),
            ),
        )
        r_fb_fail = self._call(10902, {"keyname": 1, "indexname": "1"})
        self.assertEqual(r_fb_fail[30902][0]["success"], 0)
        self.assertNotIn(50001, r_fb_fail)

        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st["daily_fb"]["max_stage"].__setitem__("1", 5),
                st["currencies"].__setitem__("200000003", 50000),
            ),
        )
        r_fb_ms = self._call(10906, {"get_award": "1#4"})
        self.assertIn("4#2", r_fb_ms[30906][0]["stage_award"])
        self.assertIn(50006, r_fb_ms)

        # 2. CampTrail (143xx) 6-element pass array, 10000*camp+rel_layer, real milestones
        r_ct1 = self._call(14301, {"msg": 1})
        self.assertEqual(len(r_ct1[34301][0]["pass"]), 6)
        r_ct2_pre = self._call(14302, {"type": 2})
        self.assertEqual(r_ct2_pre[34302][0]["layer"], 0)
        r_ct_fight = self._call(14306, {"layer": 20001, "is_sweep": 0})
        self.assertEqual(r_ct_fight[34301][0]["pass"][2], 1)
        self.assertEqual(r_ct_fight[34302][0]["layer"], 20001)
        self.assertIn(50006, r_ct_fight)
        r_ct_aw = self._call(14303, {"type": 2})
        self.assertGreaterEqual(len(r_ct_aw[34303][0]["infos"]), 10)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("team_fb", {}).setdefault("trials", {}).setdefault("camp_trail", {}).__setitem__("2", 5),
        )
        r_ct_get = self._call(14304, {"key": 5, "type": 2})
        self.assertIn(50006, r_ct_get)
        self.assertTrue(any(kv["key"] == "5" and kv["value"] == 2 for kv in r_ct_get[34303][0]["infos"]))

        # 3. TeamFB (13704 count=2, 13708 achieve claim) & XLianCam (152xx numeric level) & Mist (16615 -> 36614)
        gold_before_tfb = int(player_state.load_player(self.TEMP_UID)["currencies"].get("200000009", 0))
        r_tfb2 = self._call(13704, {"type": 1, "level": "30", "count": 2})
        self.assertEqual(r_tfb2[33701][0]["award"], 8)
        self.assertGreater(int(player_state.load_player(self.TEMP_UID)["currencies"].get("200000009", 0)), gold_before_tfb)
        r_xlt = self._call(13708, {"type": 2, "id": 1})
        self.assertIn("1#2", r_xlt[33708][0]["infos"])
        self.assertIn(50006, r_xlt)

        r_xc1 = self._call(15201, {"msg": 1})
        tops = r_xc1[35201][0]["tops_list"]
        self.assertEqual(len(tops), 5)
        for t_str in tops:
            parts = t_str.split("_")
            self.assertEqual(len(parts), 2)
            self.assertTrue(parts[1].isdigit())
        r_xc_put = self._call(15202, {"type_num": 1, "tou_id": "p_1001", "index_num": 0})
        self.assertEqual(r_xc_put[35201][0]["downs_list"][0]["type_num"], 2)

        r_mw = self._call(16615, {"type": 1})
        self.assertIn(36614, r_mw)
        self.assertIn(50006, r_mw)

        # 4. BossAttack (14102 lineup & 14103 rob 418000000) & BlackHand (142xx 6-digit pass & 34204 '#')
        r_robs = self._call(14102, {"msg": 1})
        self.assertGreater(len(r_robs[34102][0]["robs"][1]["lineup"]), 0)
        r_rob_f = self._call(14103, {"type": 2, "target_id": "rob_1"})
        self.assertEqual(r_rob_f[50001][0]["id"], 418000000)

        r_bha = self._call(14204, {"chapter": 1})
        self.assertIn("#", r_bha[34204][0]["awards"][0]["value"])
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                [p.__setitem__("level", 140) for p in st.get("partners", [])],
                [p.__setitem__("star", 12) for p in st.get("partners", [])],
                player_state.recompute_all_powers(st),
            ),
        )
        r_bh_boss = self._call(14206, {"pass": 100110})
        self.assertEqual(r_bh_boss[34201][0]["chapter"], 2)
        self.assertIn(1, r_bh_boss[34201][0]["finish"])

        # 5. battle_engine underscore sanitization + empty partners guard
        st_empty = player_state.load_player(self.TEMP_UID)
        st_empty["partners"] = []
        f_guard = battle_engine.solve_generic_battle(
            st_empty,
            enemy_cids=[12010105],
            fight_type=402,
            battle_id=402000099,
            rname="boss_test_1",
            guarantee_win=True,
        )
        self.assertEqual(len(f_guard["rname"].split("_")), 5)
        self.assertEqual(len(f_guard["lname"].split("_")), 5)

    def test_13_round9_adventure_dongtian_and_trial_audit(self) -> None:
        """Verify Round 9 adventure 105xx loop, Dongtian (183xx/152xx), Trial shops/boundary checks, and battle_engine safety."""
        # 1. Adventure 10501 real online_get/safe_time, 10502 pickup + 30501 refresh, 10505 chapter boundary, 10513 partner grant
        r_s1 = self._call(10501, {"msg": 1})
        self.assertIn(30501, r_s1)
        self.assertGreater(len(r_s1[30501][0]["online_get"]), 0)
        self.assertGreater(r_s1[30501][0]["safe_time"], 0)
        self.assertEqual(r_s1[30501][0]["level_award"], 0)

        r_pk = self._call(10502, {"msg": 1})
        self.assertIn(50006, r_pk)
        self.assertIn(30501, r_pk)
        self.assertLessEqual(r_pk[30501][0]["safe_time"], 5)

        # 10505 on chapter boundary sentinel 401020000 advances cleanly to 401020001 without battle error
        player_state.mutate_player(self.TEMP_UID, lambda st: st["role"].__setitem__("fb_id", 401020000))
        r_nxt = self._call(10505, {"msg": 1})
        self.assertNotIn(50001, r_nxt)
        self.assertEqual(player_state.load_player(self.TEMP_UID)["role"]["fb_id"], 401020001)

        # 10513 pass_award 401010001 grants partner 12021604 into state["partners"] (and 50004)
        partners_before = len(player_state.load_player(self.TEMP_UID)["partners"])
        r_pa = self._call(10513, {"id": 401010001})
        self.assertIn(50004, r_pa)
        partners_after = player_state.load_player(self.TEMP_UID)["partners"]
        self.assertEqual(len(partners_after), partners_before + 1)
        self.assertTrue(any(int(p.get("cid", 0)) == 12021604 for p in partners_after))

        # 2. ShangGu (183xx) defaults to small_id=10100, tracks node_count, no '_' in emy_playerid, multi-entry 38305
        r_sg1 = self._call(18301, {"msg": 1})
        self.assertEqual(r_sg1[38301][0]["small_id"], 10100)
        r_sgi = self._call(18306, {"small_id": 10100, "battle_id": 1})
        self.assertNotIn("_", r_sgi[38306][0]["emy_playerid"])
        r_sgb = self._call(18305, {"type": 1, "dlc_id": 101})
        self.assertGreater(len(r_sgb[38305][0]["datas"]), 1)
        r_sgf = self._call(18304, {"small_id": 10100, "battle_index": 1, "from": {"form_id": 1, "form_list": []}})
        self.assertEqual(r_sgf[38301][0]["small_index"], 1)

        # 3. XLianCam (15202/15203) place -> remove into cooldown -> clear cooldown (type_num=2)
        self._call(15202, {"type_num": 1, "tou_id": "p_1001", "index_num": 0})
        r_rm = self._call(15202, {"type_num": 2, "tou_id": "p_1001", "index_num": 0})
        self.assertEqual(r_rm[35201][0]["downs_list"][0]["type_num"], 1)
        self.assertGreater(r_rm[35201][0]["downs_list"][0]["time_num"], 0)
        r_clr = self._call(15203, {"type_num": 2, "index_num": 0})
        self.assertEqual(r_clr[35203][0]["suc"], 1)
        self.assertEqual(r_clr[35201][0]["downs_list"][0]["type_num"], 0)
        self.assertEqual(r_clr[35201][0]["downs_list"][0]["time_num"], 0)

        # 4. XLTrial (13707) partner cid#lv#carry format, JingWu (13909/13910) currency gate & bulk buy, 13808/14203 currency gate
        r_xli = self._call(13707, {"type": 1})
        p_parts = r_xli[33707][0]["partner"].split("_")[0].split("#")
        self.assertEqual(len(p_parts), 3)
        self.assertTrue(all(tok.isdigit() for tok in p_parts))
        self.assertGreater(r_xli[33707][0]["reset_times"], 100)

        r_bulk = self._call(13910, {"shop_ids": "101_102"})
        self.assertEqual(r_bulk[33910][0]["count"], 2)
        self.assertIn(50006, r_bulk)

        # Zero diamonds blocks paid buys cleanly (13808 / 14203)
        player_state.mutate_player(self.TEMP_UID, lambda st: st["currencies"].__setitem__("200000003", 0))
        pt_buy_before = int(player_state.load_player(self.TEMP_UID).get("team_fb", {}).get("pt_buy", 0))
        self._call(13808, {"msg": 1})
        self.assertEqual(int(player_state.load_player(self.TEMP_UID).get("team_fb", {}).get("pt_buy", 0)), pt_buy_before)
        bh_buy_before = int(player_state.load_player(self.TEMP_UID).get("jingwu", {}).get("black_hand_buy", 0))
        self._call(14203, {"msg": 1})
        self.assertEqual(int(player_state.load_player(self.TEMP_UID).get("jingwu", {}).get("black_hand_buy", 0)), bh_buy_before)

        # 5. battle_engine empty partners guarantee_win returns result=0 safely
        st_empty = player_state.load_player(self.TEMP_UID)
        st_empty["partners"] = []
        f_empty = battle_engine.solve_generic_battle(
            st_empty,
            enemy_cids=[12010105],
            fight_type=402,
            battle_id=402000100,
            rname="empty_guard",
            guarantee_win=True,
        )
        self.assertEqual(f_empty["result"], 0)

    def test_14_round10_c2s_params_and_battle_engine_polish(self) -> None:
        """Verify Round 10 C2S params (11602/12103/13705/13707/20601) and battle_engine polish."""
        # 1. 11602 force=1 updates tower rank cache & echoes force
        r_trk0 = self._call(11602, {"msg": 1, "force": 0})
        self.assertEqual(r_trk0[31602][0]["ranks"][0]["force"], 0)
        r_trk1 = self._call(11602, {"msg": 1, "force": 2})
        self.assertTrue(any(int(e.get("force", 0)) == 2 for e in r_trk1[31602][0]["ranks"]))
        st_tw = player_state.load_player(self.TEMP_UID).get("tower", {})
        self.assertGreater(int(st_tw.get("rank_refresh_ts", 0)), 0)

        # 2. 12103 uses Req_Baoli_Challge.from formation for battle & saves last_from
        r_bl = self._call(
            12103,
            {
                "from": {
                    "form_id": 2,
                    "form_list": [{"key": 1, "value": "p_1001"}],
                    "combat": 50000,
                    "jialiid": 3,
                }
            },
        )
        self.assertIn(50001, r_bl)
        left_idxs = [p["idx"] for p in r_bl[50001][0]["player_infos"] if int(p["idx"]) < 10]
        self.assertEqual(left_idxs, [1])
        self.assertEqual(player_state.load_player(self.TEMP_UID)["violence"]["last_from"]["form_id"], 2)

        # 3. 13705 persists team_id lineup & 13707 supports type=0/1/2/3
        r_lu = self._call(13705, {"team_id": "tfb_custom"})
        self.assertEqual(r_lu[33705][0]["success"], 1)
        st_tfb = player_state.load_player(self.TEMP_UID)["team_fb"]
        self.assertEqual(st_tfb["fb_team_id"], "tfb_custom")
        self.assertIn("tfb_custom", st_tfb.get("team_lineups", {}))

        r_xl0 = self._call(13707, {"type": 0})
        self.assertIn("1#1", r_xl0[33707][0]["pass"])
        r_xl3 = self._call(13707, {"type": 3})
        self.assertEqual(r_xl3[33707][0]["is_jump"], 1)
        r_xl1 = self._call(13707, {"type": 1})
        self.assertIn(50001, r_xl1)
        self.assertIn("1#2_2#1", r_xl1[33707][0]["pass"])
        r_xl2 = self._call(13707, {"type": 2})
        self.assertIn(50006, r_xl2)
        self.assertIn("1#3", r_xl2[33707][0]["pass"])

        # 4. 20601 type=1 vs type=2 records tab_type and returns 2026 devilWay boss 1000/2000/3000 states
        self._call(20603, {"pass": 1001, "type": 1})
        self._call(20603, {"pass": 1002, "type": 1})
        r_sm1 = self._call(20601, {"type": 1})
        r_sm2 = self._call(20601, {"type": 2})
        self.assertTrue(r_sm1[40601][0]["state"].startswith("1000#0#"))
        self.assertTrue(r_sm2[40601][0]["state"].startswith("1000#0#"))
        self.assertEqual(player_state.load_player(self.TEMP_UID)["shenmodao"]["tab_type"], 2)

        # 5. battle_engine: duplicate slot dedup, DR cap <= 0.80, shield cap <= 2x max_hp, holy_beast + car openers
        st = player_state.load_player(self.TEMP_UID)
        st["teams"]["1"]["form_list"] = [
            {"key": 2, "value": "p_1001"},
            {"key": 2, "value": "p_1002"},
            {"key": 4, "value": "p_1002"},
        ]
        st["holy_beast"] = {"beasts": [{"id": 1, "lv": 10, "star": 3, "activation": 1}], "team": ["1"]}
        st["partner_cars"] = {"p_1001": "car_1"}
        skin_cfg = battle_engine.get_table("partnerSkinConfig")
        p_units = battle_engine._build_player_units(st, skin_cfg)
        self.assertEqual([u.idx for u in p_units], [2, 4])

        # DR cap & shield cap edge bounds
        u0 = p_units[0]
        battle_engine._attach_status(
            u0, kind="dr_up", category="stat", buff_id="301013112", rounds=2, pct=0.50, atk_snapshot=100, source_unit=u0
        )
        battle_engine._attach_status(
            u0, kind="dr_up", category="stat", buff_id="301013112", rounds=2, pct=0.50, atk_snapshot=100, source_unit=u0, stackable=True
        )
        eff = battle_engine._effective_fighter_stats(u0)
        self.assertLessEqual(eff.rates.get("2208", 0.0), 0.80)
        battle_engine._grant_shield(u0, shield_amt=u0.max_hp * 5, buff_id="301013113", rounds=2, caster=u0)
        self.assertEqual(u0.shield_hp, u0.max_hp * 2)

        f_full = battle_engine.solve_generic_battle(
            st,
            enemy_cids=[12010105, 12020105],
            fight_type=402,
            battle_id=402000101,
            rname="holy_car_test",
        )
        self.assertGreaterEqual(len(f_full["wave_infos"]), 2)
        for hv in f_full["hurt_value"]:
            vals = [int(x) for x in hv["value"].split("_")]
            self.assertEqual(len(vals), 3)
            self.assertTrue(all(v >= 0 for v in vals))

    def test_15_round11_pve_closure_and_battle_dot_combo_stats(self) -> None:
        """Verify Round 11 multi-round PvE attempt gating (206xx/14306/13805/14103/14206/11604) and DOT/combo/counter hurt_value accuracy."""
        # 1. ShenMoDao (20603): 3 challenges exhaust num -> 4th blocked; max_hurt uses real hurt_value
        for p_id in (1001, 1002, 1003):
            r_sm = self._call(20603, {"pass": p_id, "type": 1})
            self.assertIn(50001, r_sm)
        st_sm = player_state.load_player(self.TEMP_UID)["shenmodao"]
        self.assertEqual(st_sm["num"], 0)
        self.assertGreater(int(st_sm["max_hurt"]["1000"]), 0)
        r_sm_blocked = self._call(20603, {"pass": 1004, "type": 1})
        self.assertNotIn(50001, r_sm_blocked)
        self.assertNotIn(50006, r_sm_blocked)

        # 2. CampTrail (14306): uncleared sweep blocked; after clearing layer 1, exhaust sweep_1 (10->0) then block extra sweep
        self.assertNotIn(50006, self._call(14306, {"layer": 10001, "is_sweep": 1}))
        self._call(14306, {"layer": 10001, "is_sweep": 0})
        for _ in range(10):
            r_ct_sw = self._call(14306, {"layer": 10001, "is_sweep": 1})
            self.assertIn(50006, r_ct_sw)
        r_ct_blk = self._call(14306, {"layer": 10001, "is_sweep": 1})
        self.assertNotIn(50006, r_ct_blk)

        # 3. BossAttack (14103) & BlackHand (14206): 0 count blocks battle/awards
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.setdefault("jingwu", {}).setdefault("boss_attack_rob", {}).__setitem__("count", 0),
                st.setdefault("jingwu", {}).__setitem__("black_hand_count", 0),
            ),
        )
        self.assertNotIn(50001, self._call(14103, {"type": 1, "target_id": "rob1"}))
        self.assertNotIn(50001, self._call(14206, {"pass": 100101}))

        # 4. battle_engine: DOT (burn/poison) through shield + combo (连击) + counterattack hurt_value invariant
        prob_s, max_s = battle_engine._parse_combo_spec("有65%概率额外触发一次相同伤害的连击，最多触发2次")
        self.assertAlmostEqual(prob_s, 0.65)
        self.assertEqual(max_s, 2)

        buff_cfg = battle_engine.get_table("buffConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        priority_map = battle_engine.get_table("fightCurrencyConfig").get("targe_tpriority", {})
        coeffs = battle_engine.get_coefficients()

        p_dot = battle_engine.CombatUnit(
            idx=2, side=0, uid="p_dot", cid=12010212, name="火神", camp=1, orienta=1,
            level=80, star=8, carry="1020501", max_hp=50000, hp=50000, atk=3000,
            defense=500, speed=140, power=80000, atk_id=300101101, active_skills=[],
            combo_prob=1.0, combo_max=2,
        )
        e_tank = battle_engine.CombatUnit(
            idx=12, side=1, uid="e_tank", cid=12020812, name="玄武", camp=2, orienta=2,
            level=80, star=8, carry="1020501", max_hp=80000, hp=80000, atk=1800,
            defense=500, speed=110, power=80000, atk_id=300101101, active_skills=[],
            counter_pct=1.0, reflect_pct=0.10,
        )
        battle_engine._grant_shield(e_tank, shield_amt=4000, buff_id=buff_ids["shield"], rounds=3, caster=e_tank)
        battle_engine._attach_status(
            e_tank, kind="burn", category="dot", buff_id=buff_ids["burn"],
            rounds=2, pct=0.25, atk_snapshot=p_dot.atk, source_unit=p_dot, buff_cfg=buff_cfg,
        )
        battle_engine._attach_status(
            e_tank, kind="poison", category="dot", buff_id=buff_ids["poison"],
            rounds=2, pct=0.20, atk_snapshot=p_dot.atk, source_unit=p_dot, buff_cfg=buff_cfg,
        )
        sim = battle_engine._simulate_battle(
            [p_dot], [e_tank],
            battle_id=402999001, lname="测试_60001312_60100001_1_0", rname="对手_60000003_60100001_2_0",
            awards=[], rng=battle_engine.random.Random(42),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs,
        )
        self.assertGreater(p_dot.dmg_dealt, 5000)
        self.assertGreater(e_tank.dmg_dealt, 0)  # counterattack + reflect accumulated
        total_dealt = sum(int(h["value"].split("_")[0]) for h in sim["hurt_value"])
        total_taken = sum(int(h["value"].split("_")[2]) for h in sim["hurt_value"])
        self.assertEqual(total_dealt, total_taken)

    def test_16_round12_pve_closure_and_battle_ctrl_aoe(self) -> None:
        """Verify Round 12 PvE state closures (129/166/152/139/141/142/143) and battle control/AOE/speed boundaries."""
        # 1. CampStory (12901/12903): VIP-aware limits, remain <= 86400, is_buy flips 0 -> 1
        cs0 = self._call(12901, {"msg": 1})[32901][0]
        self.assertEqual(cs0["is_buy"], 0)
        self.assertTrue(60 <= cs0["remain"] <= 86400)
        self._call(12903, {"count": 1})
        self.assertEqual(self._call(12901, {"msg": 1})[32901][0]["is_buy"], 1)

        # 2. Mist (16614/16615): pushes 36606 fog_info and syncs fog_map + events
        r_ms = self._call(16614, {"times": 2})
        self.assertIn(36606, r_ms)
        self.assertTrue(r_ms[36606][0]["fog_info"])
        r_mw = self._call(16615, {"type": 1})
        self.assertIn(36606, r_mw)
        mist_st = player_state.load_player(self.TEMP_UID)["mist"]
        self.assertEqual(set(mist_st["events"]), {1, 2, 3})
        self.assertIn("1", mist_st.get("fog_map", {}))

        # 3. XLianCam (15201~15203): rejects locked slot & duplicate partner, updates has_num on unlock
        xc0 = self._call(15201, {"msg": 1})[35201][0]
        locked_idx = next(i for i, d in enumerate(xc0["downs_list"]) if d["type_num"] == 3)
        self.assertEqual(self._call(15202, {"type_num": 1, "tou_id": "p_1001", "index_num": locked_idx})[35202][0]["suc"], 0)
        self.assertEqual(self._call(15202, {"type_num": 1, "tou_id": "p_1001", "index_num": 0})[35202][0]["suc"], 1)
        self.assertEqual(self._call(15202, {"type_num": 1, "tou_id": "p_1001", "index_num": 1})[35202][0]["suc"], 0)
        xc_unlock = self._call(15203, {"type_num": 1, "index_num": locked_idx})
        self.assertEqual(xc_unlock[35203][0]["suc"], 1)
        self.assertGreater(xc_unlock[35201][0]["has_num"], xc0["has_num"])

        # 4. JingWu (13902/13904/13907): dynamic duffs, getaward_max, and percentage potion restore
        jw0 = self._call(13902, {"msg": 1})[33902][0]
        self.assertEqual({d["key"]: d["value"] for d in jw0["duffs"]}, {"1": 1, "2": 1, "3": 1})
        r_jw_win = self._call(13904, {"challge_id": 1000001, "challge_type": 1, "uid": "p_1001", "is_tiao": 0})
        jw1 = r_jw_win[33902][0]
        self.assertEqual(jw1["getaward_max"], 1000001)
        self.assertEqual(next(d["value"] for d in jw1["duffs"] if d["key"] == "1"), 2)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("jingwu", {}).update({"toubao": ["p_1001"], "hp_baxs": [{"key": "1", "value": 45}]}),
        )
        r_jw_pot = self._call(13907, {"y_type": "1", "uid": "p_1001"})
        self.assertEqual(r_jw_pot[33902][0]["hp_baxs"][0]["value"], 65)

        # 5. BossAttack (14102/14103): clean rob IDs and per-target score transfer
        robs_pre = self._call(14102, {"msg": 1})[34102][0]["robs"]
        tgt_rob = next(r for r in robs_pre if r["player_id"].startswith("rob"))
        self.assertNotIn("_", tgt_rob["player_id"])
        r_ba_rob = self._call(14103, {"type": 2, "target_id": tgt_rob["player_id"]})
        robs_post = r_ba_rob[34102][0]["robs"]
        tgt_after = next(r for r in robs_post if r["player_id"] == tgt_rob["player_id"])
        self.assertLess(tgt_after["score"], tgt_rob["score"])

        # 6. BlackHand (14202/14206/14207) & CampTrail (14305): chapter >= 6, star eval, red dot, clean playid
        self.assertEqual(self._call(14202, {"chapter": 6})[34202][0]["chapter"], 6)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                [p.__setitem__("level", 140) for p in st.get("partners", [])],
                [p.__setitem__("star", 12) for p in st.get("partners", [])],
                player_state.recompute_all_powers(st),
                st.setdefault("jingwu", {}).setdefault("black_hand_stars", {}).setdefault("1", {}).update(
                    {f"10010{i}": "1_1_1" for i in range(1, 5)}
                ),
            ),
        )
        self.assertIn(1, self._call(14207, {"msg": 1})[34207][0]["awards"])
        ct_layer = self._call(14305, {"layer": 20003})[34305][0]
        self.assertGreater(len(ct_layer["infos"]), 0)
        self.assertNotIn("_", ct_layer["infos"][0]["playid"])
        self.assertEqual(ct_layer["infos"][0]["force"], 2)

        # 7. battle_engine: control parsing/immunity, spd_down, dynamic turn order, and AOE target guards
        self.assertEqual(battle_engine._parse_skill_statuses("对处于【冰冻】状态的目标伤害提升30%"), [])
        self.assertEqual(battle_engine._parse_skill_statuses("免控并提升攻击20%，持续2回合")[0]["kind"], "immune_ctrl")
        petrify_eff = battle_engine._parse_skill_statuses("有60%几率使目标石化，持续2回合")
        self.assertEqual(petrify_eff[0]["kind"], "petrify")
        spd_dn_eff = battle_engine._parse_skill_statuses("降低目标20%速度，持续2回合")
        self.assertEqual(spd_dn_eff[0]["kind"], "spd_down")

        buff_cfg = battle_engine.get_table("buffConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        priority_map = battle_engine.get_table("fightCurrencyConfig").get("targe_tpriority", {})
        coeffs = battle_engine.get_coefficients()

        u_fast = battle_engine.CombatUnit(
            idx=1, side=0, uid="u1", cid=12010212, name="快攻", camp=1, orienta=1,
            level=80, star=8, carry="1020501", max_hp=40000, hp=40000, atk=4500,
            defense=400, speed=150, power=90000, atk_id=300101101,
            active_skills=[{
                "skill_id": 300101102, "release_round": 1, "cooldown": 1,
                "dmg_mul": 1.6, "heal_mul": 0.0, "target_mode": "all", "max_targets": 5,
                "guaranteed_hit": True, "is_self_heal": False, "is_heal_only": False,
                "effect_dec": "对全体敌方造成伤害，降低目标25%速度，持续2回合；且100%概率使目标眩晕，持续1回合",
            }],
            kill_chase=True,
        )
        u_imm = battle_engine.CombatUnit(
            idx=12, side=1, uid="e1", cid=12020812, name="免控盾", camp=2, orienta=2,
            level=80, star=8, carry="1020501", max_hp=35000, hp=35000, atk=1200,
            defense=500, speed=120, power=70000, atk_id=300101101, active_skills=[],
            immune_ctrl=True,
        )
        u_fragile = battle_engine.CombatUnit(
            idx=14, side=1, uid="e2", cid=12020812, name="脆皮", camp=2, orienta=2,
            level=40, star=5, carry="1020501", max_hp=1500, hp=1500, atk=800,
            defense=100, speed=130, power=20000, atk_id=300101101, active_skills=[],
        )
        # Slowing u_imm keeps speed positive (>= 1)
        battle_engine._attach_status(
            u_imm, kind="spd_down", category="stat", buff_id=buff_ids["spd_down"],
            rounds=2, pct=0.90, atk_snapshot=u_fast.atk, source_unit=u_fast, buff_cfg=buff_cfg,
        )
        self.assertGreaterEqual(battle_engine._effective_speed(u_imm), 1)
        # immune_ctrl blocks stun/freeze
        self.assertFalse(
            battle_engine._attach_status(
                u_imm, kind="stun", category="control", buff_id=buff_ids["stun"],
                rounds=2, pct=0.0, atk_snapshot=u_fast.atk, source_unit=u_fast, buff_cfg=buff_cfg,
            )
        )
        sim_aoe = battle_engine._simulate_battle(
            [u_fast], [u_imm, u_fragile],
            battle_id=402999002, lname="测试_60001312_60100001_1_0", rname="对手_60000003_60100001_2_0",
            awards=[], rng=battle_engine.random.Random(7),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs,
        )
        self.assertEqual(sim_aoe["result"], 1)
        dealt = sum(int(h["value"].split("_")[0]) for h in sim_aoe["hurt_value"])
        taken = sum(int(h["value"].split("_")[2]) for h in sim_aoe["hurt_value"])
        self.assertEqual(dealt, taken)

    def test_17_round13_mainline_daily_reset_tower_shenmodao_and_battle_limits(self) -> None:
        """Verify Round 13 mainline 105xx progression, cross-day trial resets, tower/shenmodao sweep, and battle heal/bout caps."""
        # 1. Mainline 10505 sentinel -> 401020001, 10504 chapter stage win, 10513 returns 30512, 10515 returns 30501
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st["role"].__setitem__("fb_id", 401020000),
                st["role"].__setitem__("level", 30),
            ),
        )
        r_next = self._call(10505, {"msg": 1})
        self.assertEqual(player_state.load_player(self.TEMP_UID)["role"]["fb_id"], 401020001)
        self.assertIn(30501, r_next)
        self.assertIn(30512, r_next)

        r_fight = self._call(10504, {"type": 1})
        self.assertIn(50001, r_fight)
        self.assertGreater(player_state.load_player(self.TEMP_UID)["role"]["fb_id"], 401020001)

        r_pa = self._call(10513, {"id": 401010010})
        self.assertIn(30512, r_pa)
        self.assertIn("401010010_2", r_pa[30512][0]["award_list"])

        r_lv = self._call(10515, {"msg": 1})
        self.assertEqual(r_lv[30515][0]["success"], 1)
        self.assertEqual(r_lv[30501][0]["level_award"], 1)

        # 2. Tower 11604 sweep clamps to cleared floors & pushes 31601; ShenMoDao 20603 type=2 consumes endless_num & pushes 40601
        self._call(11604, {"towerid": 10001, "challengetype": 1})
        r_tw_sw = self._call(11604, {"towerid": 10800, "challengetype": 2})
        self.assertIn(31601, r_tw_sw)
        self.assertIn(50006, r_tw_sw)

        r_sm2 = self._call(20603, {"pass": 101, "type": 2})
        self.assertIn(40601, r_sm2)
        self.assertEqual(r_sm2[40602][0]["endless_num"], 2)
        self.assertGreater(r_sm2[40602][0]["award"], 0)
        self.assertGreater(r_sm2[40602][0]["left_time"], 0)

        # 3. Cross-day daily reset restores daily counters while keeping permanent clears
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.__setitem__("pve_reset_date", "2000-01-01"),
                st["adventure"].__setitem__("fast_used", 3),
                st["tower"].__setitem__("today_counts", 0),
                st["tower"].__setitem__("buy_counts", 2),
                st["daily_fb"].__setitem__("used", {"1": 2}),
                st["violence"].__setitem__("counts", 5),
                st["camp_story"].__setitem__("times", 0),
                st["camp_story"].__setitem__("passed", {"1": ["1"]}),
                st["jingwu"].__setitem__("black_hand_count", 0),
                st["shenmodao"].__setitem__("num", 0),
                st["shenmodao"].__setitem__("endless_num", 0),
            ),
        )
        tw_after = self._call(11601, {"msg": 1})[31601][0]
        self.assertEqual(tw_after["sweepnum"], 2)
        self.assertEqual(tw_after["buynum"], 0)
        st_after = player_state.load_player(self.TEMP_UID)
        self.assertEqual(st_after["adventure"]["fast_used"], 0)
        self.assertTrue(all(int(v) == 0 for v in st_after["daily_fb"]["used"].values()))
        self.assertEqual(st_after["violence"]["counts"], 0)
        self.assertGreater(st_after["camp_story"]["times"], 0)
        self.assertEqual(st_after["camp_story"]["passed"], {"1": ["1"]})
        self.assertGreater(st_after["jingwu"]["black_hand_count"], 0)
        self.assertEqual(st_after["shenmodao"]["num"], 3)
        self.assertEqual(st_after["shenmodao"]["endless_num"], 3)

        # 4. battle_engine: official round_max resolution, heal multiplier bounds, and overflow/dead-unit safety
        self.assertEqual(battle_engine._resolve_max_bouts(401), 5)
        self.assertEqual(battle_engine._resolve_max_bouts(403), 10)
        self.assertEqual(battle_engine._resolve_max_bouts(404), 30)

        buff_cfg = battle_engine.get_table("buffConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        priority_map = battle_engine.get_table("fightCurrencyConfig").get("targe_tpriority", {})
        coeffs = battle_engine.get_coefficients()

        healer = battle_engine.CombatUnit(
            idx=1, side=0, uid="h1", cid=12010212, name="医圣", camp=1, orienta=4,
            level=80, star=8, carry="1020501", max_hp=50000, hp=10000, atk=3000,
            defense=400, speed=140, power=80000, atk_id=300101101, active_skills=[],
        )
        dead_ally = battle_engine.CombatUnit(
            idx=2, side=0, uid="d1", cid=12010212, name="倒下", camp=1, orienta=1,
            level=80, star=8, carry="1020501", max_hp=20000, hp=0, atk=1000,
            defense=200, speed=100, power=50000, atk_id=300101101, active_skills=[],
        )
        # Dead unit rejects healing; overflow capped at 2*max_hp
        self.assertEqual(battle_engine._apply_heal(healer, dead_ally, 5000), 0)
        applied_cap = battle_engine._apply_heal(healer, healer, 999_999_999)
        self.assertEqual(applied_cap, healer.max_hp * 2)
        self.assertEqual(healer.hp, healer.max_hp)

        # Heal multiplier clamped to [0.10, 2.50]
        battle_engine._attach_status(
            healer, kind="heal_up", category="stat", buff_id=buff_ids["heal_up"],
            rounds=3, pct=0.90, atk_snapshot=3000, source_unit=healer, buff_cfg=buff_cfg, max_stacks=5,
        )
        battle_engine._attach_status(
            healer, kind="heal_up", category="stat", buff_id=buff_ids["heal_up"],
            rounds=3, pct=0.90, atk_snapshot=3000, source_unit=healer, buff_cfg=buff_cfg, max_stacks=5,
        )
        battle_engine._attach_status(
            healer, kind="heal_up", category="stat", buff_id=buff_ids["heal_up"],
            rounds=3, pct=0.90, atk_snapshot=3000, source_unit=healer, buff_cfg=buff_cfg, max_stacks=5,
        )
        self.assertAlmostEqual(battle_engine._compute_heal_multiplier(healer), 2.50)

        t1 = battle_engine.CombatUnit(
            idx=1, side=0, uid="t1", cid=12010212, name="肉1", camp=1, orienta=2,
            level=80, star=8, carry="1020501", max_hp=500000, hp=500000, atk=100,
            defense=5000, speed=120, power=50000, atk_id=300101101, active_skills=[],
        )
        t2 = battle_engine.CombatUnit(
            idx=12, side=1, uid="t2", cid=12020812, name="肉2", camp=2, orienta=2,
            level=80, star=8, carry="1020501", max_hp=500000, hp=500000, atk=100,
            defense=5000, speed=110, power=50000, atk_id=300101101, active_skills=[],
        )
        sim_cap = battle_engine._simulate_battle(
            [t1], [t2],
            battle_id=401999001, lname="测试_60001312_60100001_1_0", rname="对手_60000003_60100001_2_0",
            awards=[], rng=battle_engine.random.Random(1),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs,
            max_bouts=3,
        )
        self.assertLessEqual(max(w["bout"] for w in sim_cap["wave_infos"]), 3)

    def test_18_round14_countdowns_and_battle_target_selectors(self) -> None:
        """Verify Round 14 PvE relative countdowns (no epoch leaks) and battle_engine target selection."""
        # 1. PvE countdowns never leak Unix epoch timestamps (even with online_start_ts=0)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("adventure", {}).__setitem__("online_start_ts", 0),
        )
        st_30501 = self._call(10501, {"msg": 1})[30501][0]
        self.assertTrue(90 <= st_30501["online_time"] <= 86400)
        self.assertTrue(0 <= st_30501["safe_time"] <= 86400)

        cs_32901 = self._call(12901, {"msg": 1})[32901][0]
        self.assertTrue(60 <= cs_32901["remain"] <= 86400)
        jw_33902 = self._call(13902, {"msg": 1})[33902][0]
        jw_33903 = self._call(13903, {"msg": 1})[33903][0]
        self.assertTrue(60 <= jw_33902["timer"] <= 86400)
        self.assertTrue(60 <= jw_33903["act_timer"] <= 86400)
        ba_34101 = self._call(14101, {"msg": 1})[34101][0]
        self.assertTrue(60 <= ba_34101["timer"] <= 86400)
        sm_40602 = self._call(20602, {"list": 1})[40602][0]
        self.assertTrue(60 <= sm_40602["left_time"] <= 86400)

        # XLianCam cooldown counts down via cooldown_end_ts and auto-readies when expired
        self._call(15202, {"type_num": 1, "tou_id": "p_1001", "index_num": 0})
        xc_cd = self._call(15202, {"type_num": 2, "tou_id": "p_1001", "index_num": 0})[35201][0]
        self.assertEqual(xc_cd["downs_list"][0]["type_num"], 1)
        self.assertTrue(1 <= xc_cd["downs_list"][0]["time_num"] <= 86400)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st["team_fb"]["trials"]["xliancam"]["downs"][0].__setitem__("cooldown_end_ts", 1),
        )
        xc_ready = self._call(15201, {"msg": 1})[35201][0]
        self.assertEqual(xc_ready["downs_list"][0]["type_num"], 0)
        self.assertEqual(xc_ready["downs_list"][0]["time_num"], 0)

        # 2. battle_engine: enemy row/stat target selection, active atk_up highest_atk, multi-ally heal & opening aura scopes
        buff_cfg = battle_engine.get_table("buffConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        priority_map = battle_engine.get_table("fightCurrencyConfig").get("targe_tpriority", {})
        coeffs = battle_engine.get_coefficients()
        rng = battle_engine.random.Random(14)

        def _mk(idx: int, side: int, hp: int, max_hp: int, atk: int) -> battle_engine.CombatUnit:
            return battle_engine.CombatUnit(
                idx=idx, side=side, uid=f"u_{idx}", cid=12010212, name=f"U{idx}", camp=1, orienta=1,
                level=80, star=8, carry="1020501", max_hp=max_hp, hp=hp, atk=atk,
                defense=300, speed=120, power=50000, atk_id=300101101, active_skills=[],
            )

        actor = _mk(2, 0, 50000, 50000, 3000)
        e_front = _mk(12, 1, 20000, 20000, 1500)
        e_mid = _mk(15, 1, 5000, 20000, 1800)
        e_back = _mk(18, 1, 18000, 20000, 1600)
        # back_row selects back unit; when back dead, falls back to mid (15) before front (12)
        self.assertEqual([u.idx for u in battle_engine._select_targets(actor, [e_front, e_mid, e_back], priority_map, "back_row", 1, rng)], [18])
        self.assertEqual([u.idx for u in battle_engine._select_targets(actor, [e_front, e_mid], priority_map, "back_row", 1, rng)], [15])
        # lowest_hp selects lowest HP% (e_mid 25%)
        self.assertEqual([u.idx for u in battle_engine._select_targets(actor, [e_front, e_mid, e_back], priority_map, "lowest_hp", 1, rng)], [15])
        # highest_atk reflects active atk_up buff
        battle_engine._attach_status(
            e_front, kind="atk_up", category="stat", buff_id=buff_ids["atk_up"],
            rounds=2, pct=0.50, atk_snapshot=1500, source_unit=e_front, buff_cfg=buff_cfg,
        )
        self.assertEqual([u.idx for u in battle_engine._select_targets(actor, [e_front, e_mid, e_back], priority_map, "highest_atk", 1, rng)], [12])

        # Multi-target healing ("为生命最低的3个己方单位回复...") heals 3 injured allies
        em, emax, amode, amax = battle_engine._refine_skill_targeting(
            "为生命最低的3个己方单位回复攻击力80%的生命值", "single", 1
        )
        self.assertEqual((amode, amax), ("lowest_hp", 3))
        healer = battle_engine.CombatUnit(
            idx=1, side=0, uid="heal3", cid=12010212, name="多奶", camp=1, orienta=4,
            level=80, star=8, carry="1020501", max_hp=40000, hp=40000, atk=3000,
            defense=300, speed=200, power=70000, atk_id=300101101,
            active_skills=[{
                "skill_id": 300209421, "release_round": 1, "cooldown": 1,
                "dmg_mul": 0.0, "heal_mul": 0.80, "target_mode": "single", "max_targets": 1,
                "guaranteed_hit": False, "is_self_heal": False, "is_heal_only": True,
                "effect_dec": "为生命最低的3个己方单位回复攻击力80%的生命值",
            }],
        )
        a1 = _mk(2, 0, 5000, 30000, 1000)
        a2 = _mk(4, 0, 6000, 30000, 1000)
        a3 = _mk(7, 0, 7000, 30000, 1000)
        a4 = _mk(9, 0, 29000, 30000, 1000)
        foe_dummy = _mk(12, 1, 200000, 200000, 10)
        sim_heal = battle_engine._simulate_battle(
            [healer, a1, a2, a3, a4], [foe_dummy],
            battle_id=402999014, lname="测试_60001312_60100001_1_0", rname="对手_60000003_60100001_2_0",
            awards=[], rng=battle_engine.random.Random(9),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs,
            max_bouts=1,
        )
        healed_idxs = {
            d["idx"] for d in sim_heal["wave_infos"][0]["atk_affect"]["datas"]
            if str(d.get("hurt", "")).startswith(("906_", "907_"))
        }
        self.assertEqual(healed_idxs, {2, 4, 7})

        # Opening aura row/stat scopes
        auras = battle_engine._parse_opening_auras(
            "开局降低敌方前排15%速度，持续2回合；战斗开始时提升友方后排20%防御，持续2回合", skill_id=301900117
        )
        self.assertEqual({a["scope"] for a in auras}, {"front_row_enemies", "back_row_allies"})
        owner = _mk(1, 0, 30000, 30000, 2000)
        owner.opening_auras = auras
        ally_b = _mk(8, 0, 30000, 30000, 1500)
        foe_f = _mk(11, 1, 30000, 30000, 1500)
        foe_b = _mk(18, 1, 30000, 30000, 1500)
        battle_engine._apply_opening_auras([owner, ally_b], [foe_f, foe_b], buff_ids, buff_cfg)
        self.assertTrue(any(st["kind"] == "spd_down" for st in foe_f.statuses))
        self.assertFalse(any(st["kind"] == "spd_down" for st in foe_b.statuses))
        self.assertTrue(any(st["kind"] == "def_up" for st in ally_b.statuses))

    def test_19_round15_shared_awards_trials_and_full_battle_chain(self) -> None:
        """Verify Round 15 handlers.grant_awards dedup, trial closures (139/143/129/141/206), and full battle chain conservation."""
        import handlers as h_mod
        from handlers import pve_handlers

        # 1. Shared award/combat helpers reuse handlers.* without duplication
        self.assertEqual(pve_handlers._normalize_awards([{"cid": 200000002, "count": 50}]), [(200000002, 50)])
        st_grant = player_state.load_player(self.TEMP_UID)
        before_p = len(st_grant.get("partners", []))
        pve_handlers._grant_awards(st_grant, [[12010105, 1], [200000002, 100]])
        self.assertEqual(len(st_grant.get("partners", [])), before_p + 1)
        self.assertEqual(pve_handlers._role_combat(st_grant), max(1, h_mod.get_player_combat(st_grant)))

        # 2. JingWu (13901/13904/13909) + CampTrail sweep clamp (14306) + BossAttack (14103) + 12902/20603
        r_tb = self._call(13901, {"tou_list": ["p_1001"]})
        self.assertGreater(len(r_tb[33901][0]["tou_list"]), 0)
        r_jwc = self._call(13904, {"challge_id": 1000001, "challge_type": 1, "uid": "p_1001", "is_tiao": 1})
        self.assertEqual(player_state.load_player(self.TEMP_UID)["jingwu"]["last_skip"], 1)
        r_jwb = self._call(13909, {"j_id": 101})
        self.assertIn(33905, r_jwb)
        rem_shops = r_jwb[33905][0]["shen_shops"]
        self.assertEqual(len(rem_shops), 2)
        self.assertTrue(all(s.startswith("203000006_") and "_101_" not in s for s in rem_shops))
        self.assertEqual(r_jwb[33909][0]["num_shen"], 2)

        self._call(14306, {"layer": 10001, "is_sweep": 0})
        r_ct_sw = self._call(14306, {"layer": 10500, "is_sweep": 1})
        self.assertIn(50006, r_ct_sw)
        self.assertEqual(r_ct_sw[34302][0]["sweep_num"], 9)

        r_ba_boss = self._call(14103, {"type": 1, "target_id": "rob1"})
        self.assertIn(50001, r_ba_boss)
        self.assertGreater(player_state.load_player(self.TEMP_UID)["jingwu"]["boss_attack_rob"]["boss_dmg"], 0)
        self.assertGreater(len(self._call(12902, {"msg": 1})[32902][0]["ranks"]), 0)
        self.assertIn(40601, self._call(20603, {"pass": 1001, "type": 1}))

        # 3. Full-chain battle stress: opening auras + shenqi/holy_beast/cars + control + combo + counter + kill_chase + DOT + revive + death_dmg
        buff_cfg = battle_engine.get_table("buffConfig")
        priority_map = battle_engine.get_table("fightCurrencyConfig").get("targe_tpriority", {})
        coeffs = battle_engine.get_coefficients()

        p_hero = battle_engine.CombatUnit(
            idx=2, side=0, uid="hero", cid=12010212, name="主将", camp=1, orienta=1,
            level=90, star=9, carry="1020501", max_hp=70000, hp=70000, atk=4200,
            defense=600, speed=160, power=120000, atk_id=300101101,
            active_skills=[{
                "skill_id": 300101102, "release_round": 1, "cooldown": 1,
                "dmg_mul": 1.5, "heal_mul": 0.0, "target_mode": "all", "max_targets": 5,
                "guaranteed_hit": True, "is_self_heal": False, "is_heal_only": False,
                "effect_dec": "对全体敌方造成150%伤害，50%概率附加【灼烧】，持续2回合；40%概率使目标眩晕，持续1回合",
            }],
            opening_auras=battle_engine._parse_opening_auras("开局提升友方20%攻击并降低敌方10%速度，持续2回合", 301900116),
            combo_prob=0.8, combo_max=2, kill_chase=True, lifesteal_pct=0.15, revive_pct=0.35,
            death_effects=[{"kind": "death_dmg", "pct": 0.40}],
        )
        p_sup = battle_engine.CombatUnit(
            idx=7, side=0, uid="sup", cid=12010212, name="辅将", camp=1, orienta=4,
            level=85, star=8, carry="1020501", max_hp=55000, hp=55000, atk=2500,
            defense=500, speed=145, power=90000, atk_id=300101101, active_skills=[],
            immune_ctrl=True, counter_pct=0.8,
        )
        e_boss = battle_engine.CombatUnit(
            idx=12, side=1, uid="boss", cid=12020812, name="魔尊", camp=2, orienta=2,
            level=85, star=8, carry="1020501", max_hp=32000, hp=32000, atk=2200,
            defense=450, speed=130, power=95000, atk_id=300101101, active_skills=[],
            reflect_pct=0.12, counter_pct=0.9, revive_pct=0.30,
            death_effects=[{"kind": "death_dmg", "pct": 0.35}],
        )
        e_min = battle_engine.CombatUnit(
            idx=18, side=1, uid="min", cid=12020812, name="魔卒", camp=2, orienta=1,
            level=70, star=6, carry="1020501", max_hp=8000, hp=8000, atk=1800,
            defense=250, speed=115, power=40000, atk_id=300101101, active_skills=[],
            death_effects=[{"kind": "death_dmg", "pct": 0.50}],
        )
        sim_full = battle_engine._simulate_battle(
            [p_hero, p_sup], [e_boss, e_min],
            battle_id=402999015, lname="测试_60001312_60100001_1_0", rname="对手_60000003_60100001_2_0",
            awards=[], rng=battle_engine.random.Random(15),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs,
            player_shenqi={"unlocked": [1], "levels": {"1": 8}, "stars": {"1": 3}, "active_id": 1},
            player_holy_beast={"active_id": 1, "list": [{"id": 1, "lv": 10, "star": 2}]},
            player_cars={"active_id": 1, "list": [{"id": 1, "lv": 10, "star": 2}]},
        )
        self.assertGreater(len(sim_full["wave_infos"]), 2)
        dealt = sum(int(h["value"].split("_")[0]) for h in sim_full["hurt_value"])
        taken = sum(int(h["value"].split("_")[2]) for h in sim_full["hurt_value"])
        self.assertGreater(dealt, 0)
        self.assertEqual(dealt, taken)

    def test_20_round16_camp_trail_ui_contracts_and_battle_shield_lifesteal_revive(self) -> None:
        """Verify Round 16 CampTrail 14301..14306 Lv.100 UI contracts and battle shield/lifesteal/revive boundaries."""
        # 1. CampTrail (14301..14306) at Lv.100: count tracks used attempts (0->1->2), sweep_num decrements, cross-day resets used
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("role", {}).__setitem__("level", 100),
        )
        ct_info = self._call(14301, {"msg": 1})[34301][0]
        self.assertEqual(ct_info["open"], [1, 2, 3, 4, 5])
        self.assertEqual(len(ct_info["pass"]), 6)

        ct_c1 = self._call(14302, {"type": 1})[34302][0]
        self.assertEqual(ct_c1["count"], 0)  # used_1 starts at 0 so GoTowerWindow campAutoLimitCount > 0
        self.assertGreater(ct_c1["sweep_num"], 0)
        self.assertIn("is_buy", ct_c1)

        r_c1_fight = self._call(14306, {"layer": 10001, "is_sweep": 0})
        self.assertEqual(r_c1_fight[34301][0]["pass"][1], 1)
        self.assertEqual(r_c1_fight[34302][0]["layer"], 10001)
        self.assertEqual(r_c1_fight[34302][0]["count"], 1)

        r_c1_layer = self._call(14305, {"layer": 10001})[34305][0]
        self.assertEqual(r_c1_layer["layer"], 10001)
        self.assertGreater(len(r_c1_layer["infos"]), 0)
        self.assertEqual(r_c1_layer["infos"][0]["force"], 1)

        # Month-card privilege unlocks is_buy=1 and increases max limit (10 -> 12)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("role", {}).__setitem__("month_card", 1),
        )
        self.assertEqual(self._call(14302, {"type": 1})[34302][0]["is_buy"], 1)

        # Exhausting limit (12) blocks 14306
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st["team_fb"]["trials"]["camp_trail"].__setitem__("used_1", 12),
        )
        r_c1_blk = self._call(14306, {"layer": 10002, "is_sweep": 0})
        self.assertNotIn(50001, r_c1_blk)
        self.assertEqual(r_c1_blk[34302][0]["count"], 12)

        # Cross-day reset restores used_1=0 and sweep_1
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.__setitem__("pve_reset_date", "2000-01-01"),
        )
        self.assertEqual(self._call(14302, {"type": 1})[34302][0]["count"], 0)

        # 2. battle_engine: dead shield guard, revive debuff cleanse, and follow-strike lifesteal
        buff_cfg = battle_engine.get_table("buffConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        priority_map = battle_engine.get_table("fightCurrencyConfig").get("targe_tpriority", {})
        coeffs = battle_engine.get_coefficients()

        dead_u = battle_engine.CombatUnit(
            idx=1, side=0, uid="d", cid=12010212, name="阵亡", camp=1, orienta=1,
            level=80, star=8, carry="1020501", max_hp=10000, hp=0, atk=1000,
            defense=100, speed=100, power=30000, atk_id=300101101, active_skills=[],
        )
        self.assertEqual(battle_engine._grant_shield(dead_u, shield_amt=5000, buff_id=buff_ids["shield"], rounds=2, caster=dead_u), 0)

        phoenix = battle_engine.CombatUnit(
            idx=2, side=0, uid="phx", cid=12010212, name="朱雀", camp=1, orienta=3,
            level=80, star=8, carry="1020501", max_hp=20000, hp=0, atk=2000,
            defense=200, speed=120, power=60000, atk_id=300101101, active_skills=[],
            revive_pct=0.40,
        )
        battle_engine._attach_status(
            phoenix, kind="burn", category="dot", buff_id=buff_ids["burn"],
            rounds=2, pct=0.15, atk_snapshot=2000, source_unit=dead_u, buff_cfg=buff_cfg,
        )
        battle_engine._attach_status(
            phoenix, kind="stun", category="control", buff_id=buff_ids["stun"],
            rounds=2, pct=0.0, atk_snapshot=2000, source_unit=dead_u, buff_cfg=buff_cfg,
        )
        rev_amt = battle_engine._try_trigger_revive(phoenix, buff_ids)
        self.assertEqual(rev_amt, 8000)
        self.assertFalse(any(st["kind"] in ("burn", "stun") for st in phoenix.statuses))
        self.assertTrue(any(st["kind"] == "dr_up" for st in phoenix.statuses))

        vamp = battle_engine.CombatUnit(
            idx=2, side=0, uid="vamp", cid=12010212, name="吸血", camp=1, orienta=5,
            level=90, star=9, carry="1020501", max_hp=50000, hp=10000, atk=4000,
            defense=500, speed=150, power=100000, atk_id=300101101, active_skills=[],
            combo_prob=1.0, combo_max=2, lifesteal_pct=0.25,
        )
        boss_dummy = battle_engine.CombatUnit(
            idx=12, side=1, uid="boss", cid=12020812, name="多波Boss", camp=2, orienta=2,
            level=90, star=9, carry="1020501", max_hp=60000, hp=60000, atk=500,
            defense=300, speed=100, power=90000, atk_id=300101101, active_skills=[],
            revive_pct=0.25,
        )
        battle_engine._grant_shield(boss_dummy, shield_amt=10000, buff_id=buff_ids["shield"], rounds=3, caster=boss_dummy)
        sim_v = battle_engine._simulate_battle(
            [vamp], [boss_dummy],
            battle_id=402999016, lname="测试_60001312_60100001_1_0", rname="对手_60000003_60100001_2_0",
            awards=[], rng=battle_engine.random.Random(16),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs,
        )
        self.assertEqual(sim_v["result"], 1)
        self.assertGreater(vamp.heal_done, 0)
        dealt = sum(int(h["value"].split("_")[0]) for h in sim_v["hurt_value"])
        taken = sum(int(h["value"].split("_")[2]) for h in sim_v["hurt_value"])
        self.assertEqual(dealt, taken)

    def test_21_round17_tower_sweep_cap_xliancam_and_battle_cleanup(self) -> None:
        """Verify Round 17 tower sweep bounds, 152xx dynamic level/slot guards, and battle_engine cleanup."""
        # 1. Tower sweep cap: clamps legacy 10/11 counts to climbtowergeneralConfig.sweep + buy_counts
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st["tower"].__setitem__("floor", 2),
                st["tower"].__setitem__("max_floor", 2),
                st["tower"].__setitem__("today_counts", 11),
                st["tower"].__setitem__("buy_counts", 1),
            ),
        )
        tw1 = self._call(11601, {"msg": 1})[31601][0]
        self.assertEqual(tw1["sweepnum"], 3)
        self.assertEqual(tw1["buynum"], 1)
        for expected_rem in (2, 1, 0):
            r_sw = self._call(11604, {"towerid": 10001, "challengetype": 2})
            self.assertIn(50006, r_sw)
            self.assertEqual(r_sw[31604][0]["sweepnum"], expected_rem)
        r_empty = self._call(11604, {"towerid": 10001, "challengetype": 2})
        self.assertNotIn(50006, r_empty)
        self.assertEqual(r_empty[31604][0]["sweepnum"], 0)

        # 2. XLianCam (152xx): dynamic top-5 min level sync + strict slot state/index guards
        self._call(15202, {"type_num": 1, "tou_id": "p_1001", "index_num": 0})
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: [p.__setitem__("level", max(int(p.get("level", 1)), 120)) for p in st.get("partners", [])],
        )
        xc_sync = self._call(15201, {"msg": 1})[35201][0]
        self.assertEqual(xc_sync["downs_list"][0]["type_num"], 2)
        self.assertEqual(xc_sync["downs_list"][0]["tous"], "p1001_120")

        jade_before = int(player_state.load_player(self.TEMP_UID)["currencies"].get("200000003", 0))
        self.assertEqual(self._call(15203, {"type_num": 2, "index_num": 0})[35203][0]["suc"], 0)
        self.assertEqual(self._call(15203, {"type_num": 1, "index_num": 0})[35203][0]["suc"], 0)
        self.assertEqual(self._call(15202, {"type_num": 1, "tou_id": "p_1002", "index_num": 99})[35202][0]["suc"], 0)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"].get("200000003", 0)), jade_before)

        # 3. battle_engine: undispellable statuses survive cleanse/dispel, DoT-revive preserves cleanse, bout bounds
        buff_cfg = battle_engine.get_table("buffConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        priority_map = battle_engine.get_table("fightCurrencyConfig").get("targe_tpriority", {})
        coeffs = battle_engine.get_coefficients()

        auras = battle_engine._parse_opening_auras(
            "战斗开始时，降低敌方全体30%被治疗效果，持续3回合；第4回合开始则降低敌方全体10%治疗效果，持续到战斗结束；该效果无法驱散",
            skill_id=301208521,
        )
        self.assertTrue(any(a["kind"] == "anti_heal" and a["rounds"] == 3 and a["undispellable"] for a in auras))
        full_auras = battle_engine._parse_opening_auras(
            "开局提升友方全体15%攻击，持续到战斗结束；该效果无法驱散",
            skill_id=301208522,
        )
        self.assertTrue(any(a["kind"] == "atk_up" and a["rounds"] == 99 and a["undispellable"] for a in full_auras))

        caster = battle_engine.CombatUnit(
            idx=11, side=1, uid="c", cid=12020812, name="施法", camp=2, orienta=2,
            level=80, star=8, carry="1020501", max_hp=10000, hp=10000, atk=2000,
            defense=100, speed=100, power=30000, atk_id=300101101, active_skills=[],
        )
        victim = battle_engine.CombatUnit(
            idx=1, side=0, uid="v", cid=12010212, name="受试", camp=1, orienta=3,
            level=80, star=8, carry="1020501", max_hp=10000, hp=500, atk=1000,
            defense=100, speed=150, power=30000, atk_id=300101101, active_skills=[],
            revive_pct=0.50,
        )
        battle_engine._attach_status(
            victim, kind="anti_heal", category="stat", buff_id=buff_ids["anti_heal"],
            rounds=3, pct=0.30, atk_snapshot=2000, source_unit=caster, buff_cfg=buff_cfg, undispellable=True,
        )
        battle_engine._attach_status(
            victim, kind="poison", category="dot", buff_id=buff_ids["poison"],
            rounds=2, pct=0.50, atk_snapshot=2000, source_unit=caster, buff_cfg=buff_cfg,
        )
        battle_engine._attach_status(
            victim, kind="stun", category="control", buff_id=buff_ids["stun"],
            rounds=2, pct=0.0, atk_snapshot=2000, source_unit=caster, buff_cfg=buff_cfg,
        )
        cleaned = battle_engine._cleanse_unit(victim)
        self.assertIn("poison", cleaned)
        self.assertIn("stun", cleaned)
        self.assertTrue(any(st["kind"] == "anti_heal" for st in victim.statuses))

        # Re-attach lethal DoT + stun and verify DoT->revive cleanses stun inside _simulate_battle
        battle_engine._attach_status(
            victim, kind="poison", category="dot", buff_id=buff_ids["poison"],
            rounds=2, pct=0.50, atk_snapshot=2000, source_unit=caster, buff_cfg=buff_cfg,
        )
        battle_engine._attach_status(
            victim, kind="stun", category="control", buff_id=buff_ids["stun"],
            rounds=2, pct=0.0, atk_snapshot=2000, source_unit=caster, buff_cfg=buff_cfg,
        )
        sim_dot = battle_engine._simulate_battle(
            [victim], [caster],
            battle_id=402999017, lname="测试_60001312_60100001_1_0", rname="对手_60000003_60100001_2_0",
            awards=[], rng=battle_engine.random.Random(17),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs,
            max_bouts=1,
        )
        self.assertEqual(sim_dot["round"], 1)
        self.assertTrue(victim.revive_used)
        self.assertFalse(any(st["kind"] in ("poison", "stun") for st in victim.statuses))

    def test_round6_module_a_battle_playback_ext_and_guild_boss(self) -> None:
        """Verify Round 6 Module A battle playback fixes across all 6 battle modes."""
        # 1) Arena PVP (11907): must emit 2 ext Key_Value_String entries for FightJJCWinView/LoseView
        r_sp = self._call(11901, {"msg": 1})
        opp_pid = r_sp[31901][0]["splayers"][0]["playid"]
        r_arena = self._call(11907, {"counts": 1, "playid": opp_pid})
        self.assertIn(50001, r_arena)
        f_arena = r_arena[50001][0]
        self.assertTrue(str(f_arena["id"]).startswith("404"))
        ext_arena = f_arena.get("ext") or []
        self.assertEqual(len(ext_arena), 2)
        for row in ext_arena:
            parts = str(row["value"]).split("_")
            self.assertEqual(len(parts), 5, f"Arena ext row must have 5 underscore parts: {row}")
            self.assertTrue(parts[3].lstrip("-").isdigit())
            self.assertTrue(parts[4].lstrip("-").isdigit())

        # 2) World Boss / Boss Attack (14103): must emit dmg_score in ext for FightWinView
        r_ba = self._call(14103, {"type": 1, "target_id": "rob1"})
        self.assertIn(50001, r_ba)
        f_ba = r_ba[50001][0]
        ext_ba = f_ba.get("ext") or []
        self.assertGreaterEqual(len(ext_ba), 1)
        ba_parts = str(ext_ba[0]["value"]).split("_")
        self.assertEqual(len(ba_parts), 2)
        self.assertGreater(int(ba_parts[0]), 0)
        self.assertGreater(int(ba_parts[1]), 0)

        # 3) Guild Boss (11823): must push 31820 before 31823 (so myFamFuBenData is never null)
        #    and accumulate actual player-side hurt_value[].value damage (not fallback combat)
        st_pre = player_state.load_player(self.TEMP_UID)
        old_hurt_pre = int((st_pre.get("guild") or {}).get("old_hurt", 0))
        raw_req = proto_schema.encode_by_id(11823, {"fubenid": "1", "type": 1})
        raw_pkts = self.handlers[11823](self.sess, raw_req)
        pkt_ids = [mid for _k, mid, _b in raw_pkts]
        self.assertIn(50001, pkt_ids)
        self.assertIn(31820, pkt_ids)
        self.assertIn(31823, pkt_ids)
        self.assertLess(pkt_ids.index(31820), pkt_ids.index(31823))
        f_gb = proto_schema.decode_by_id(50001, [b for _k, m, b in raw_pkts if m == 50001][0])
        expected_dmg = sum(
            int(str(hv.get("value", "0_0_0")).split("_")[0])
            for hv in (f_gb.get("hurt_value") or [])
            if str(hv.get("key", "")).isdigit() and int(hv["key"]) < 10
        )
        self.assertGreater(expected_dmg, 0)
        st_post = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_post["guild"]["old_hurt"]) - old_hurt_pre, expected_dmg)

        # 4) Main (10504), Tower (11604), Violence (12103), DailyFB (10902) all emit valid 50001
        for mid, payload, prefix in [
            (10504, {"type": 1}, "400"),
            (11604, {"towerid": 10001, "challengetype": 1}, "402"),
            (12103, {"from": {"form_id": 1, "form_list": []}}, "405"),
            (10902, {"keyname": 1, "indexname": "1"}, "403"),
        ]:
            res = self._call(mid, payload)
            self.assertIn(50001, res, f"msg {mid} missing 50001")
            fvo = res[50001][0]
            self.assertTrue(str(fvo["id"]).startswith(prefix), f"msg {mid} id={fvo['id']} expected prefix {prefix}")
            self.assertGreater(len(fvo.get("player_infos") or []), 0)
            self.assertGreater(len(fvo.get("wave_infos") or []), 0)

        # 5) P2-1 & P2-2: malformed / non-digit / negative hurt_value entries must not crash 14103 or 11823
        from unittest import mock as _umock

        malformed_fight = {
            "id": 418000001,
            "uid": "mal_1",
            "result": 1,
            "batch": 0,
            "lname": "测试_60001312_60100001_1_0",
            "rname": "凶兽_60000003_60100001_2_0",
            "award": [],
            "ext": [],
            "player_infos": [],
            "wave_infos": [],
            "after_buffs": [],
            "bout_position": [],
            "hurt_value": [
                {"key": "bad_key", "value": "99999_0_0"},
                {"key": "-1", "value": "88888_0_0"},
                {"key": "12", "value": "77777_0_0"},
                {"key": "1", "value": "-500_0_0"},
                {"key": "2", "value": "NaN_0_0"},
                {"key": "3", "value": "1234_0_0"},
                {"key": "4", "value": ""},
            ],
        }
        with _umock.patch.object(battle_engine, "solve_generic_battle", return_value=dict(malformed_fight)):
            r_ba_mal = self._call(14103, {"type": 1, "target_id": "rob1"})
            self.assertEqual(str(r_ba_mal[50001][0]["ext"][0]["value"]).split("_")[0], "1234")

        st_gb_pre = player_state.load_player(self.TEMP_UID)
        old_hurt_mal_pre = int((st_gb_pre.get("guild") or {}).get("old_hurt", 0))
        with _umock.patch.object(battle_engine, "solve_generic_battle", return_value=dict(malformed_fight, id=401000001)):
            self._call(11823, {"fubenid": "1", "type": 1})
        st_gb_post = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_gb_post["guild"]["old_hurt"]) - old_hurt_mal_pre, 1234)

    def test_round8_domain_a_pve_dungeons_and_towers(self) -> None:
        """Round 8 Domain A: DailyFb, Tower, BlackHand, CampTrial, BossAttack, Mist, ShangGu, ShenMoDao guards & resets."""
        # A1: DailyFb (109xx) invalid keyname, buy cap, uncleared sweep block, milestone award table & suc=0, dirty key cleanup
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("daily_fb", {}).setdefault("used", {}).__setitem__("0", 2),
        )
        r_bad_k = self._call(10902, {"keyname": 0, "indexname": "1"})
        self.assertEqual(r_bad_k[30902][0]["success"], 0)
        self.assertNotIn(50001, r_bad_k)
        # Uncleared dungeon ("2" max_stage==1) cannot be all-swept
        r_sw_uncleared = self._call(10905, {"s_list": [{"key": "2", "value": 1}]})
        self.assertEqual(r_sw_uncleared[30905][0]["suc"], 0)
        # Valid stage 1 clears dirty "0" key
        r_ok1 = self._call(10902, {"keyname": 1, "indexname": "1"})
        self.assertEqual(r_ok1[30902][0]["success"], 1)
        self.assertNotIn("0", player_state.load_player(self.TEMP_UID)["daily_fb"]["used"])
        # Exhaust free (2) + max buy (9) -> next challenge & sweep MUST fail (buy cap enforced)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st["daily_fb"]["used"].__setitem__("1", 2),
                st["daily_fb"]["buy"].__setitem__("1", 11),
                st["currencies"].__setitem__("200000003", 50000),
            ),
        )
        dm_pre = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"])
        self.assertEqual(self._call(10902, {"keyname": 1, "indexname": "1"})[30902][0]["success"], 0)
        self.assertEqual(self._call(10905, {"s_list": [{"key": "1", "value": 1}]})[30905][0]["suc"], 0)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"]), dm_pre)
        # Milestone 6 grants 50 diamonds (not 50000 gold), duplicate returns suc=0
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st["daily_fb"]["max_stage"].__setitem__("1", 7),
        )
        r_m6 = self._call(10906, {"get_award": "1#6"})
        self.assertEqual(r_m6[30906][0]["suc"], 1)
        dm_after_m6 = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"])
        self.assertGreaterEqual(dm_after_m6, dm_pre + 50)
        r_m6_dup = self._call(10906, {"get_award": "1#6"})
        self.assertEqual(r_m6_dup[30906][0]["suc"], 0)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"]), dm_after_m6)

        # A2: BlackHand (142xx) buy cap (max 2) + star box threshold/invalid key + cross-day reset
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.setdefault("jingwu", {}).update({"black_hand_buy": 0, "black_hand_count": 2, "black_hand_stars": {}, "black_hand_boxes": {}}),
                st["currencies"].__setitem__("200000003", 50000),
            ),
        )
        self.assertEqual(self._call(14203, {"msg": 1})[34203][0]["buy"], 1)
        self.assertEqual(self._call(14203, {"msg": 1})[34203][0]["buy"], 2)
        dm_bh_cap = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"])
        self.assertEqual(self._call(14203, {"msg": 1})[34203][0]["buy"], 2)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"]), dm_bh_cap)
        # Unreached star box & invalid key rejected
        self.assertNotIn(50006, self._call(14205, {"chapter": 1, "key": "10"}))
        self.assertNotIn(50006, self._call(14205, {"chapter": 1, "key": "999"}))

        # A2: CampTrial (143xx) invalid/unreached milestone rejected + uncleared sweep blocked
        self.assertNotIn(50006, self._call(14304, {"key": 5, "type": 3}))
        self.assertNotIn(50006, self._call(14304, {"key": 999, "type": 3}))
        self.assertNotIn(50006, self._call(14306, {"layer": 30001, "is_sweep": 1}))
        # Cross-day reset restores black_hand_buy=0 & black_hand_count=2
        player_state.mutate_player(self.TEMP_UID, lambda st: st.__setitem__("pve_reset_date", "2020-01-01"))
        bh_rst = self._call(14201, {"msg": 1})[34201][0]
        self.assertEqual(bh_rst["buy"], 0)
        self.assertEqual(bh_rst["count"], 2)

        # A3: BlackHand 14206 emits ext (pass_key + stars) for FightView post-battle reopen
        r_bh_f = self._call(14206, {"pass": 100101})
        bh_ext = r_bh_f[50001][0]["ext"]
        self.assertTrue(bh_ext and str(bh_ext[0]["value"]).startswith("100101_"))

        # A3: Mist (16614/16615) power deduction, 0-power block, and cross-day reset
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("mist", {}).__setitem__("power", 20))
        r_ms_ok = self._call(16614, {"times": 5})  # clamped to 2 searches (20 power)
        self.assertIn(50006, r_ms_ok)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["mist"]["power"]), 0)
        # 0 power blocks both 16614 and 16615
        self.assertNotIn(50006, self._call(16614, {"times": 1}))
        self.assertNotIn(50006, self._call(16615, {"type": 1}))
        # Cross-day reset restores mist power=100
        player_state.mutate_player(self.TEMP_UID, lambda st: st.__setitem__("pve_reset_date", "2020-01-01"))
        r_sw_next = self._call(16615, {"type": 1})
        self.assertIn(50006, r_sw_next)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["mist"]["power"]), 80)

        # A3: ShangGu (18303) rejects invalid/uncleared small_id & grants cleared small_id once
        self.assertNotIn(50006, self._call(18303, {"small_id": 999999}))
        self.assertNotIn(50006, self._call(18303, {"small_id": 10100}))
        for b_idx in range(1, 6):
            self._call(18304, {"small_id": 10100, "battle_index": b_idx, "from": {"form_id": 1, "form_list": []}})
        self.assertIn(50006, self._call(18303, {"small_id": 10100}))
        self.assertNotIn(50006, self._call(18303, {"small_id": 10100}))

        # A4: ShenMoDao (20603) emits real fight_type 481..483 / 488 (not 406 DaoGuan)
        r_sm_n = self._call(20603, {"pass": 1001, "type": 1})
        self.assertTrue(str(r_sm_n[50001][0]["id"]).startswith("481"))
        r_sm_e = self._call(20603, {"pass": 1001, "type": 2})
        self.assertTrue(str(r_sm_e[50001][0]["id"]).startswith("488"))

        # A4: CampStory (12904/12905) rejects invalid camp/stage (0,0) and cleans legacy dirty '0' key
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("camp_story", {}).setdefault("passed", {}).__setitem__("0", ["0"]),
        )
        t_cs0 = int(player_state.load_player(self.TEMP_UID).get("camp_story", {}).get("times", 5))
        r_cs_bad = self._call(12905, {"type": 0, "get_id": 0})
        self.assertNotIn(50001, r_cs_bad)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID).get("camp_story", {}).get("times", 5)), t_cs0)
        r_cs_ok = self._call(12905, {"type": 1, "get_id": 1})
        self.assertIn(50001, r_cs_ok)
        self.assertNotIn("0", player_state.load_player(self.TEMP_UID)["camp_story"]["passed"])

        # P1-4: CampStory 12904(type=0) with dirty passed['0']=['0'] must return challenge=[]
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("camp_story", {}).setdefault("passed", {}).__setitem__("0", ["0"]),
        )
        self.assertEqual(self._call(12904, {"type": 0})[32904][0]["challenge"], [])

        # P2-1: CampTrail 14306 separates sweep_num from used_{camp} (exhausted used_1 still allows sweep, sweep doesn't increment used_1)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("team_fb", {}).setdefault("trials", {}).setdefault("camp_trail", {}).update(
                {"1": 3, "used_1": 12, "sweep_1": 2}
            ),
        )
        self.assertNotIn(50001, self._call(14306, {"layer": 10004, "is_sweep": 0}))
        r_sw_sep = self._call(14306, {"layer": 10003, "is_sweep": 1})
        self.assertIn(50006, r_sw_sep)
        self.assertEqual(r_sw_sep[34302][0]["sweep_num"], 1)
        self.assertEqual(r_sw_sep[34302][0]["count"], 12)

        # P2-2: JingWu 13910 bulk buy rejects unknown sid / non-shop stage key / empty list without deducting currency
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st["currencies"].__setitem__("200000002", 500000),
                st.setdefault("jingwu", {}).__setitem__("shop_bought", {}),
            ),
        )
        self.assertEqual(self._call(13910, {"shop_ids": "999999"})[33910][0]["count"], 0)
        self.assertEqual(self._call(13910, {"shop_ids": "1000001"})[33910][0]["count"], 0)
        self.assertEqual(self._call(13910, {"shop_ids": ""})[33910][0]["count"], 0)
        # Non-shop stage key & empty list must NOT deduct any currency
        self.assertEqual(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"], 500000)
        # 13909 single buy also rejects non-shop stage key without deducting currency
        r_13909_bad = self._call(13909, {"j_id": 1000001})
        self.assertNotIn(50006, r_13909_bad)
        self.assertEqual(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"], 500000)
        # Valid shop purchase succeeds once, updates jw.shen_num (P2-5), and rejects duplicate
        from handlers import pve_handlers
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("jingwu", {}).__setitem__("shen_num", 99))
        self.assertEqual(self._call(13910, {"shop_ids": "101_101"})[33910][0]["count"], 1)
        st_jw_after = player_state.load_player(self.TEMP_UID)
        self.assertEqual(st_jw_after["jingwu"]["shen_num"], len(pve_handlers._jingwu_shop_items(st_jw_after)))
        self.assertEqual(self._call(13910, {"shop_ids": "101"})[33910][0]["count"], 0)

        # P2-6a: DailyFb 10902 cleans dirty max_stage['0'] too
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.setdefault("daily_fb", {}).setdefault("max_stage", {}).__setitem__("0", 1),
                st["daily_fb"].setdefault("used", {}).__setitem__("1", 0),
            ),
        )
        self._call(10902, {"keyname": 1, "indexname": "1"})
        self.assertNotIn("0", player_state.load_player(self.TEMP_UID)["daily_fb"]["max_stage"])

    def test_r10_domain_a_pvp_guards_and_daily_reset(self) -> None:
        # 1. Arena 11907 blocks when free_times=0 and ticket=0 (no 50001 push)
        def _zero_arena(st: dict) -> None:
            st.setdefault("arena", {})["free_times"] = 0
            st["bag"] = [it for it in st.get("bag", []) if int(it.get("cid", 0)) != 203000006]
            st.setdefault("welfare", {})["last_reset_day"] = "2099-01-01"
        player_state.mutate_player(self.TEMP_UID, _zero_arena)
        # Keep last_reset_day as today to test 0-count rejection first
        import time as _t
        today = _t.strftime("%Y-%m-%d")
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", today))
        r_ar_block = self._call(11907, {"counts": 1, "playid": "rob_1"})
        self.assertNotIn(50001, r_ar_block)

        # 2. Ladder 13103 blocks when times=0; 13108 enforces VIP buy cap
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("ladder", {}).update({"times": 0, "buy_used": 15}))
        self.assertNotIn(50001, self._call(13103, {"type": 1, "playerid": "rob_1001", "rank": 90}))
        self.assertNotIn(50001, self._call(13103, {"type": 4, "playerid": "rob_1001", "rank": 90}))
        self.assertEqual(self._call(13108, {"msg": 1})[33108][0]["success"], 0)

        # 3. Bullring 17904 uses FIGHT_TYPE 463, populates 7-field ext for FightBullringView, and blocks at times=0
        r_br_ok = self._call(17904, {"msg": 1})
        self.assertTrue(str(r_br_ok[50001][0]["id"]).startswith("463"))
        br_ext = r_br_ok[50001][0].get("ext") or []
        self.assertEqual(len(br_ext), 2)
        p_parts = br_ext[0]["value"].split("_")
        self.assertEqual(len(p_parts), 7)
        self.assertTrue(0 <= int(p_parts[6]) <= 50)
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("bullring", {}).__setitem__("times", 0))
        self.assertNotIn(50001, self._call(17904, {"msg": 1}))

        # 3b. JiDao 14411 populates 6-entry ext for FightJiDaoView (updateShow + goto); BaHuang 18210 emits 3 batches (best-of-3)
        r_jd_ok = self._call(14411, {"type": 1})
        jd_ext = r_jd_ok[50001][0].get("ext") or []
        self.assertEqual(len(jd_ext), 6)
        self.assertEqual(jd_ext[0]["value"], "1")
        self.assertEqual(jd_ext[5]["value"], "-1")
        r_bh_ok = self._call(18210, {"playid": "rob_1", "my_teamId": [], "is_tiao": 0, "rank": 1})
        self.assertEqual(len(r_bh_ok[50001]), 3)
        self.assertEqual([int(x.get("batch", -1)) for x in r_bh_ok[50001]], [0, 1, 2])

        # 4. Wending 15005 uses FIGHT_TYPE 474 & Weimian 19503 uses FIGHT_TYPE 473
        r_wm = self._call(19503, {"id": "rob_1"})
        self.assertTrue(str(r_wm[50001][0]["id"]).startswith("473"))
        r_wd_rep = self._call(15005, {"play_id": 1})
        wd_vid = str(r_wd_rep[35005][0]["hurt_list"])
        saved_wd = (player_state.load_player(self.TEMP_UID).get("battle_videos") or {}).get(wd_vid) or {}
        self.assertTrue(str(saved_wd.get("id", "")).startswith("474"))

        # 5. JiDao 14411 blocks at count=0; 14407 rejects with 0 diamonds; 14408 rejects unreached tier
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.setdefault("jingwu", {}).update({"jidao_count": 0, "jidao_buy": 0, "jidao_progress": 1}),
                st.setdefault("currencies", {}).__setitem__("200000003", 0),
            ),
        )
        self.assertNotIn(50001, self._call(14411, {"type": 1}))
        r_jd_buy_fail = self._call(14407, {"msg": 1})
        self.assertEqual(r_jd_buy_fail[34407][0]["count"], 0)
        self.assertEqual(r_jd_buy_fail[34407][0]["buy"], 0)
        self.assertNotIn(50006, self._call(14408, {"key": "99"}))

        # 6. BaHuang 18210 blocks at bahuang_free=0; KingWar 17312 blocks at fight_num=0; 17310 rejects 0 diamonds
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.setdefault("bahuang_ext", {}).__setitem__("bahuang_free", 0),
                st.setdefault("king_war", {}).update({"used_today": 5, "buys": 0}),
                st.setdefault("kf3v3", {}).__setitem__("challge_count", 10),
                st.setdefault("xianmai", {}).__setitem__("count", 0),
            ),
        )
        self.assertNotIn(50001, self._call(18210, {"playid": "rob_1", "my_teamId": [], "is_tiao": 0, "rank": 1}))
        self.assertNotIn(50001, self._call(17312, {"msg": 1}))
        r_kw_buy_fail = self._call(17310, {"count": 1})
        self.assertEqual(r_kw_buy_fail[37310][0]["buy_num"], 0)
        self.assertEqual(self._call(15112, {"team_id": 2001, "is_tiao": 1})[35112][0]["suc"], 0)
        self.assertEqual(self._call(15114, {"key_str": "bogus_key"})[35114][0]["suc"], 0)
        self.assertNotIn(50001, self._call(11845, {"team_id": 1}))

        # 7. Unified cross-day reset via query entrypoint restores ALL PVP daily counters!
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2000-01-01"),
        )
        r_ar_q = self._call(11901, {"msg": 1})
        self.assertGreaterEqual(r_ar_q[31901][0]["freenum"], 3)
        self.assertGreaterEqual(self._call(13101, {"msg": 1})[33101][0]["challenge"], 5)
        self.assertEqual(self._call(17903, {"msg": 1})[37903][0]["change_num"], 5)
        self.assertEqual(self._call(14401, {"type": 1})[34401][0]["count"], 5)
        self.assertEqual(self._call(18201, {"msg": 1})[38201][0]["freenum"], 5)
        self.assertEqual(self._call(17301, {"msg": 1})[37301][0]["fight_num"], 5)
        self.assertEqual(self._call(15101, {"msg": 1})[35101][0]["challge_num"], 10)
        self.assertEqual(self._call(11842, {"type": 1})[31842][0]["count"], 3)

        # 8. P1-8: 15113 coawards reflects daily reset challge_count=0 even with historical records; 13104/17908/17302 trigger resets
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.setdefault("kf3v3", {}).update({"challge_count": 5, "records": [{"jl_id": 1}, {"jl_id": 2}, {"jl_id": 3}]}),
                st.setdefault("ladder", {})["liked_ids"].append("rob_1001") if isinstance(st.setdefault("ladder", {}).get("liked_ids"), list) else st.setdefault("ladder", {}).__setitem__("liked_ids", ["rob_1001"]),
                st.setdefault("king_war", {}).__setitem__("cheers", ["rob_1"]),
                st.setdefault("welfare", {}).__setitem__("last_reset_day", "2000-01-01"),
            ),
        )
        r_kf_co = self._call(15113, {"msg": 1})[35113][0]
        self.assertEqual(r_kf_co["challge_num"], 0)
        # Fresh stale day check via 13104 & 17302
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.setdefault("ladder", {}).__setitem__("liked_ids", ["rob_1001"]),
                st.setdefault("king_war", {}).__setitem__("cheers", ["rob_1"]),
                st.setdefault("welfare", {}).__setitem__("last_reset_day", "2000-01-01"),
            ),
        )
        self._call(13104, {"msg": 1})
        self.assertEqual(player_state.load_player(self.TEMP_UID)["ladder"]["liked_ids"], [])
        self.assertEqual(player_state.load_player(self.TEMP_UID)["king_war"]["cheers"], [])

        # 9. P1-2 & P2-3: Tournament 16803 preserves challenge_num=0 (no 0-or-5 bug), and 16806 defeat persists -10 score
        from handlers import recruit_handlers
        rec_h: dict[int, Any] = {}
        recruit_handlers.register(rec_h)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("tournament", {}).update({"challenge_num": 0, "score": 1000}),
        )
        r_tr0 = proto_schema.decode_by_id(36803, rec_h[16803](self.sess, b"")[0][2])
        self.assertEqual(r_tr0["challenge_num"], 0)
        # Force a defeat on 16806 by seeding tiny partner power against strong opponent via monkeypatch
        orig_solve = battle_engine.solve_generic_battle
        try:
            def _lose_solve(*args: Any, **kwargs: Any) -> dict[str, Any]:
                d = orig_solve(*args, **kwargs)
                d["result"] = 0
                return d
            battle_engine.solve_generic_battle = _lose_solve
            player_state.mutate_player(
                self.TEMP_UID,
                lambda st: st.setdefault("tournament", {}).update({"challenge_num": 2, "score": 50}),
            )
            rec_h[16806](self.sess, proto_schema.encode_by_id(16806, {"player_id": "100002"}))
            self.assertEqual(player_state.load_player(self.TEMP_UID)["tournament"]["score"], 40)
            # P2-2: Ladder defeat swaps i[2]=rank, i[3]=name for FightLadderLoseView
            player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("ladder", {}).update({"times": 2, "rank": 88}))
            r_ld_lose = self._call(13103, {"type": 1, "playerid": "rob_1001", "rank": 50})
            ld_lose_ext0 = r_ld_lose[50001][0]["ext"][0]["value"].split("_")
            self.assertEqual(ld_lose_ext0[2], "88")
        finally:
            battle_engine.solve_generic_battle = orig_solve

    def test_r11_battle_ext_pantheon_wending_wmrank_and_resets(self) -> None:
        """R11 regression: 50001 fight_type/ext/is_video, Pantheon 20803-20807, WenDing/WMRank formats, WeimianTower limits & cross-day reset, plus real save_shjtest.json clone."""
        import json as _json
        import shutil as _shutil
        import mock_center

        # 1. Domain A: Friend PK (12002 op=9) -> fight_type=433 (no FightJJCWinView crash)
        r_fpk = self._call(12002, {"uid": "npc_f_1", "type": 9})
        self.assertIn(50001, r_fpk)
        self.assertTrue(str(r_fpk[50001][0]["id"]).startswith("433"))

        # 2. Domain A: Holiday Boss (11116) -> fight_type=435 with numeric damage ext
        r_jb = self._call(11116, {"act_id": 1})
        self.assertIn(50001, r_jb)
        self.assertTrue(str(r_jb[50001][0]["id"]).startswith("435"))
        self.assertTrue(r_jb[50001][0]["ext"])
        self.assertGreater(int(r_jb[50001][0]["ext"][0]["value"]), 0)

        # 3. Domain A: Camp Trial (14306) -> ext carries camp_type for GOTO jump
        r_ct = self._call(14306, {"layer": 20001, "is_sweep": 0})
        self.assertIn(50001, r_ct)
        self.assertTrue(str(r_ct[50001][0]["id"]).startswith("422"))
        self.assertEqual(r_ct[50001][0]["ext"][0]["value"], "2")

        # 4. Domain A: All 8 video replay handlers set is_video=1, and 19707 fallback sets 6-item 426 ext
        r_cv = self._call(19707, {"video_id": "999991"})
        self.assertEqual(r_cv[50001][0]["is_video"], 1)
        self.assertEqual(len(r_cv[50001][0]["ext"]), 6)
        for mid, payload in (
            (15117, {"video_id": "999992"}),
            (17315, {"video_id": "999993", "type": 1}),
            (11503, {"video_id": "missing_vid"}),
            (16823, {"video_id": "999994"}),
            (13202, {"video_id": "999995"}),
            (13409, {"video_id": "999996"}),
            (18111, {"video_id": "999997"}),
        ):
            rv = self._call(mid, payload)
            self.assertIn(50001, rv, f"msgId {mid} must push 50001")
            self.assertEqual(rv[50001][0]["is_video"], 1, f"msgId {mid} must set is_video=1")

        # 5. Domain A: Taichu (18806 -> 452), Vein Lord/Arena (18011 -> 471, 18013 -> 472) + defeat negative check
        r_tc = self._call(18806, {"type": 1, "boss_id": 1})
        self.assertTrue(str(r_tc[50001][0]["id"]).startswith("452"))
        r_vl = self._call(18011, {"team": 1})
        self.assertTrue(str(r_vl[50001][0]["id"]).startswith("471"))
        orig_solve = battle_engine.solve_generic_battle
        try:
            def _force_lose(*args: Any, **kwargs: Any) -> dict[str, Any]:
                d = orig_solve(*args, **kwargs)
                d["result"] = 0
                return d
            battle_engine.solve_generic_battle = _force_lose
            player_state.mutate_player(
                self.TEMP_UID,
                lambda st: st.setdefault("vein", {}).update({"win_times": 3, "arena_rank": 40}),
            )
            r_va_lose = self._call(18013, {"team": 1})
            self.assertTrue(str(r_va_lose[50001][0]["id"]).startswith("472"))
            vn_after = player_state.load_player(self.TEMP_UID)["vein"]
            self.assertEqual(vn_after["win_times"], 3)
            self.assertEqual(vn_after["arena_rank"], 40)
            self._call(14806, {"type": 1})
            jj_recs = player_state.load_player(self.TEMP_UID)["jiujie"]["records"]
            self.assertEqual(jj_recs[-1]["result"], 0)
        finally:
            battle_engine.solve_generic_battle = orig_solve

        # 6. Domain B: WenDing 15000 season_date has "-", 15012 has 5-part values without underscore in pid, WMRank 11702 type=3/4 has 9-part valid cid
        r_wd_open = self._call(15000, {"msg": 1})[35000][0]
        self.assertIn("-", r_wd_open["season_date"])
        sd_parts = r_wd_open["season_date"].split("-")
        self.assertTrue(len(sd_parts) == 2 and sd_parts[0].isdigit() and sd_parts[1].isdigit())
        r_wd_s = self._call(15012, {"season": 1})[35012][0]
        for row in r_wd_s["infos"]:
            parts = row["value"].split("_")
            self.assertEqual(len(parts), 5, f"WenDing season value malformed: {row['value']}")
            self.assertTrue(parts[4].isdigit(), f"WenDing season cid must be numeric: {row['value']}")
        r_wm3 = self._call(11702, {"type": 3, "force": 0})[31702][0]
        for row in r_wm3["ranks"]:
            parts = row["value"].split("_")
            self.assertEqual(len(parts), 9)
            self.assertTrue(parts[6].isdigit() and int(parts[6]) > 0)
        r_wm4 = self._call(11702, {"type": 4, "force": 0})[31702][0]
        self.assertIn("99", {r["key"] for r in r_wm4["ranks"]})
        r_rk1 = self._call(11702, {"type": 1, "force": 0})[31702][0]
        self.assertEqual(len(r_rk1["ranks"][0]["value"].split("_")), 10)

        # 7. Domain C: Pantheon 20803-20807 & Shenbing auto 21412 (positive + negative)
        r_pb = self._call(20803, {"type": 1, "pass": 1, "boss": 1})
        self.assertIn(50001, r_pb)
        self.assertTrue(str(r_pb[50001][0]["id"]).startswith("484"))
        self.assertEqual(r_pb[40803][0]["infos"][0]["value"], 1)
        r_pba = self._call(20804, {"pass": 1})[40804][0]
        self.assertEqual(r_pba["pass"], 1)
        self.assertTrue(len(r_pba["player"]) > 0)
        r_pp0 = self._call(20805, {"type": 0})[40805][0]
        self.assertEqual(len(r_pp0["infos"]), 5)
        player_state.mutate_player(self.TEMP_UID, lambda st: player_state.modify_currency(st, 200000002, 5000))
        r_pp1 = self._call(20805, {"type": 1, "id": 1})[40805][0]
        lv1 = next(int(x["value"]) for x in r_pp1["infos"] if str(x["key"]) == "1")
        self.assertEqual(lv1, 2)
        # Negative: out-of-range statue id=6 does not mutate
        r_pp_bad = self._call(20805, {"type": 1, "id": 6})[40805][0]
        self.assertEqual(len(r_pp_bad["infos"]), 5)
        # Task claim + duplicate anti-replay
        r_pt1 = self._call(20806, {"type": 1, "id": 1})
        self.assertIn(50006, r_pt1)
        self.assertGreaterEqual(r_pt1[40806][0]["info"][0]["value1"], 1)
        r_pt1_dup = self._call(20806, {"type": 1, "id": 1})
        self.assertNotIn(50006, r_pt1_dup)
        # Onhook claim + immediate repeat blocked
        r_po1 = self._call(20807, {"type": 1})
        self.assertIn(50006, r_po1)
        r_po2 = self._call(20807, {"type": 1})
        self.assertNotIn(50006, r_po2)
        # Shenbing auto toggle persists
        self._call(21412, {"type": 1})
        self.assertEqual(player_state.load_player(self.TEMP_UID)["shenbing"]["qiling_auto"], 1)

        # 8. Domain D: Weimian Tower (11851/11853/11854) limits, fight_type=456, currency deduction & cross-day reset
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.setdefault("xianmai", {}).update({"tower_free": 1, "tower_buy": 0}),
                st.setdefault("role", {}).__setitem__("diamond", 100),
            ),
        )
        r_wt1 = self._call(11854, {"fubenid": "1_1", "type": 1})
        self.assertIn(50001, r_wt1)
        self.assertTrue(str(r_wt1[50001][0]["id"]).startswith("456"))
        self.assertEqual(r_wt1[31854][0]["freenum"], 0)
        # Negative: 0 free attempts blocks fighting (no 50001)
        r_wt_blocked = self._call(11854, {"fubenid": "1_1", "type": 1})
        self.assertNotIn(50001, r_wt_blocked)
        # Buy restores 1 attempt and deducts 50 diamond
        r_wt_buy = self._call(11853, {"msg": 1})
        self.assertEqual(r_wt_buy[31853][0]["suc"], 1)
        self.assertEqual(r_wt_buy[31853][0]["freenum"], 1)
        # Cross-day reset via 11851 restores tower_free=2, tower_buy=0
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.setdefault("xianmai", {}).update({"tower_free": 0, "tower_buy": 3, "tower_liked": ["p1"]}),
                st.setdefault("welfare", {}).__setitem__("last_reset_day", "2000-01-01"),
            ),
        )
        r_wb_reset = self._call(11851, {"chapter": 1, "boss": 1})[31851][0]
        self.assertEqual(r_wb_reset["freenum"], 2)
        self.assertEqual(r_wb_reset["buynum"], 0)

        # 9. mock_center injected JS config & YUSDK bypass presence checks
        inj = mock_center.get_inject_html()
        for token in (
            '"433": _mkFc(', '"435": _mkFc(', '"456": _mkFc(', '"463": _mkFc(', '"468": _mkFc(',
            '"471": _mkFc(', '"484": _mkFc(', "fight_id: 468016806", "godEquipConfig",
            "godEquipLevelConfig", "formula_tag", "skill: 300000101", "gift_skill_show: 0",
            "PantheonCurConfig", "pet: []", "Y.openQQActivity", "Y.jumpWeChatMiniProgram",
        ):
            self.assertIn(token, inj, f"mock_center inject missing expected patch token: {token}")

        # 10. Real save_shjtest.json read-only clone smoke verification
        src_save = os.path.join(MOCK_DIR, "save_shjtest.json")
        if os.path.isfile(src_save):
            clone_uid = f"r11_unit_realclone_{os.getpid()}"
            clone_path = os.path.join(MOCK_DIR, f"save_{clone_uid}.json")
            try:
                _shutil.copyfile(src_save, clone_path)
                clone_sess = _DummySession(clone_uid)
                p_fpk = self.handlers[12002](clone_sess, proto_schema.encode_by_id(12002, {"uid": "npc_f_1", "type": 9}))
                f50001 = [proto_schema.decode_by_id(50001, b) for _, m, b in p_fpk if m == 50001]
                self.assertEqual(len(f50001), 1)
                self.assertTrue(str(f50001[0]["id"]).startswith("433"))
                p_pp = self.handlers[20805](clone_sess, proto_schema.encode_by_id(20805, {"type": 0}))
                r40805 = [proto_schema.decode_by_id(40805, b) for _, m, b in p_pp if m == 40805]
                self.assertEqual(len(r40805[0]["infos"]), 5)
            finally:
                if os.path.isfile(clone_path):
                    os.remove(clone_path)

    def test_r12_late_systems_and_window_configs(self) -> None:
        """Verify R12 70 newly implemented late-system handlers (202xx-219xx),
        negative/anti-abuse guards, cross-day resets, mock_center window configs, and real save clone."""
        import shutil as _shutil
        import mock_center

        # 1. 202xx & 203xx Law + Karma
        r_law = self._call(20201, {"type": 1, "id": 1001001, "num": 1})[40201][0]
        self.assertEqual(r_law["data"][0]["lv"], 1)
        r_law2 = self._call(20201, {"type": 2, "id": 1001001, "num": 3})[40201][0]
        self.assertEqual(r_law2["data"][0]["lv"], 4)
        r_fuse = self._call(20203, {"id": 1001001, "quality": 5, "is_all": 0})
        self.assertEqual(r_fuse[40203][0]["type"], 1)
        self.assertIn(50006, r_fuse)
        self.assertIn("1_", self._call(20204, {"type": 1})[40204][0]["info"])
        r_back = self._call(20205, {"id": 1001001, "type": 1})
        self.assertIn(50006, r_back)
        self.assertEqual(r_back[40201][0]["data"][0]["lv"], 1)
        self.assertEqual(self._call(20301, {"cid": 12010205})[40301][0]["cid"], 12010205)
        r_ku1 = self._call(20303, {"cid": 12010205, "law_id": 1001001})[40303][0]
        self.assertEqual(r_ku1["info"]["value"], "0")  # activate -> 0
        r_ku2 = self._call(20303, {"cid": 12010205, "law_id": 1001001})[40303][0]
        self.assertEqual(r_ku2["info"]["value"], "1")  # star up -> 1
        self.assertEqual(len(self._call(20302, {"cid": 12010205})[40302][0]["infos"]), 1)

        # 3. 205xx FriendFighting + 20514 battle (fight_type=433)
        self.assertEqual(self._call(20502, {"type": 1})[40502][0]["room"], 1001)
        self.assertEqual(self._call(20503, {"room": 1001})[40503][0]["room"], 1001)
        self.assertEqual(self._call(20506, {"room": 1001, "type": 1, "landlord": 1})[40506][0]["type"], 1)
        self.assertIn("12010205", self._call(20511, {"id": "12010205", "room": 1001, "landlord": 1})[40511][0]["roleMy"])
        r_ff = self._call(20514, {"type": 1, "room": 1001})
        self.assertIn(50001, r_ff)
        self.assertTrue(str(r_ff[50001][0]["id"]).startswith("433"))

        # 4. 210xx & 211xx Magical (positive + negative self-inherit & double first-award)
        r_m1 = self._call(21001, {"uid": "mg1", "type_num": 1})[41001][0]
        self.assertEqual(r_m1["combat"], 2000)
        self.assertEqual(self._call(21003, {"uid": "mg1", "type": 1, "uids1": "", "uids2": ""})[41003][0]["suc"], 1)
        self.assertEqual(self._call(21004, {"main_uid": "mg1", "child_uid": "mg1"})[41004][0]["suc"], 0)
        self.assertEqual(self._call(21004, {"main_uid": "mg1", "child_uid": "mg2"})[41004][0]["suc"], 1)
        self.assertEqual(self._call(21102, {"uid": "p1", "suit_id": 2})[41101][0]["suit_id"], "2")
        self.assertIn("1_mg1", self._call(21103, {"uid": "p1", "magical_uid": "mg1", "hole": 1, "type": 1})[41101][0]["magical_list"])
        r_fa1 = self._call(21104, {"msg": 1})
        self.assertIn(50006, r_fa1)
        r_fa2 = self._call(21104, {"msg": 1})
        self.assertNotIn(50006, r_fa2)
        self.assertEqual(r_fa2[50022][0]["success"], 0)

        # 5. 213xx NewWorldSports (positive, negative over-bet/self-like/double-claim, cross-day reset)
        self.assertEqual(self._call(21303, {"msg": 1})[41303][0]["hasmsg"], 1)
        r_guess = self._call(21304, {"msg": 1})[41304][0]
        self.assertEqual(r_guess["itemnum"], 1000)
        # Positive bet
        r_bet1 = self._call(21306, {"playerid": "nws_rob_2", "num": 200})[41306][0]
        self.assertEqual(r_bet1["suc"], 1)
        self.assertEqual(r_bet1["itemnum"], 800)
        # Negative: over-bet rejected
        r_bet_bad = self._call(21306, {"playerid": "nws_rob_2", "num": 99999})[41306][0]
        self.assertEqual(r_bet_bad["suc"], 0)
        self.assertEqual(r_bet_bad["itemnum"], 800)
        # Like positive + negative self-like + negative double-like
        my_pid = str(player_state.load_player(self.TEMP_UID)["role"]["player_id"])
        self.assertEqual(self._call(21312, {"playerid": my_pid})[41312][0]["suc"], 0)
        self.assertEqual(self._call(21312, {"playerid": "nws_rob_2"})[41312][0]["suc"], 1)
        self.assertEqual(self._call(21312, {"playerid": "nws_rob_2"})[41312][0]["suc"], 0)
        # Task claim positive + negative double-claim + invalid task_id
        r_nt1 = self._call(21313, {"type": 2, "task_id": "1"})
        self.assertEqual(r_nt1[41313][0]["success"], 1)
        self.assertIn(50006, r_nt1)
        r_nt2 = self._call(21313, {"type": 2, "task_id": "1"})
        self.assertEqual(r_nt2[41313][0]["success"], 0)
        self.assertNotIn(50006, r_nt2)
        self.assertEqual(self._call(21313, {"type": 2, "task_id": "999"})[41313][0]["success"], 0)
        # Cross-day reset restores liked & claimed_tasks
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("new_world_sports", {}).__setitem__("last_day", "2000-01-01"),
        )
        self.assertEqual(self._call(21312, {"playerid": "nws_rob_2"})[41312][0]["suc"], 1)
        self.assertEqual(self._call(21313, {"type": 2, "task_id": "1"})[41313][0]["success"], 1)

        # 6. 215xx Kings (10 chapters, battle 21504, task anti-double-claim)
        r_kch = self._call(21506, {"chapter": 0, "remove": 0})[41506][0]
        self.assertEqual(len(r_kch["chapter"]), 10)
        self.assertEqual(r_kch["type"], 1)
        self.assertEqual(self._call(21506, {"chapter": 2, "remove": 0})[41506][0]["type"], 2)
        r_kf = self._call(21504, {"fight_id": "1", "form_list": {"form_id": 1, "form_list": [], "combat": 0, "jialiid": 0}, "thing": 1001})
        self.assertIn(50001, r_kf)
        self.assertIn(41504, r_kf)
        r_kt1 = self._call(21512, {"task_id": 1})
        self.assertEqual(r_kt1[41512][0]["suc"], 1)
        self.assertIn(50006, r_kt1)
        r_kt2 = self._call(21512, {"task_id": 1})
        self.assertEqual(r_kt2[41512][0]["suc"], 0)
        self.assertNotIn(50006, r_kt2)

        # 7. 216xx Gubao (valid curio dress/vail + bogus code rejected)
        r_gb_bad = self._call(21601, {"code": 99999999, "hole": 1})[41601][0]
        self.assertEqual(len(r_gb_bad["gb_list"]), 0)
        r_gb1 = self._call(21601, {"code": 175000100, "hole": 1})[41601][0]
        self.assertEqual(r_gb1["gb_list"][0]["hole"], 1)
        r_gb2 = self._call(21602, {"code": 175000100, "hole": 1})[41601][0]
        self.assertEqual(r_gb2["gb_list"][0]["hole"], 0)

        # 8. 217xx KaoGu (area KV format, dispatch gain uses real 175000100 Gubao CID)
        r_ka = self._call(21701, {"msg": 1, "act_id": 1})[41701][0]
        self.assertEqual(len(r_ka["info"]), 18)
        r_kd = self._call(21705, {"act_id": 1, "code": 12010205, "area": 1, "match": 1, "type": 1})
        self.assertEqual(r_kd[41705][0]["gain"][0]["key"], "175000100")

        # 9. 218xx Fashion (unlock, equip, up-star cid progression, reset refund & star-1 guard)
        r_f1 = self._call(21801, {"same_id": 12010200})
        self.assertEqual(r_f1[50022][0]["success"], 1)
        self.assertEqual(r_f1[41801][0]["items"][0]["cid"], 12010201)
        # Negative: reset at star 1 fails cleanly with no refund
        r_f_rst0 = self._call(21806, {"code": 12010201})
        self.assertEqual(r_f_rst0[50022][0]["success"], 0)
        self.assertNotIn(50006, r_f_rst0)
        # Up-star 1 -> 2 shifts cid 12010201 -> 12010202, then reset refunds & restores 12010201
        r_f_up = self._call(21804, {"code": 12010201})
        self.assertEqual(r_f_up[41801][0]["items"][0]["cid"], 12010202)
        r_f_rst1 = self._call(21806, {"code": 12010202})
        self.assertEqual(r_f_rst1[50022][0]["success"], 1)
        self.assertEqual(r_f_rst1[41801][0]["items"][0]["cid"], 12010201)
        self.assertIn(50006, r_f_rst1)

        # 10. 219xx YuShe (repeated info list save + apply)
        r_ys1 = self._call(21901, {"index": 2, "info": [{"uid": "p1", "equip_list": [], "card_list": [], "beast_list": []}]})[41901][0]
        self.assertEqual(r_ys1["index"], 2)
        self.assertEqual(len(r_ys1["yushe_info"]), 1)
        r_ys2 = self._call(21902, {"index": 2})
        self.assertEqual(r_ys2[50022][0]["msg_id"], 21902)
        self.assertEqual(r_ys2[50022][0]["success"], 1)

        # 11. mock_center R12 window config tokens present
        inj = mock_center.get_inject_html()
        for token in (
            "score_modulus", "open_entrance: [1, 1]", "award_rank: [[200000002, 1000]]",
            "enroll_open: [1, 0]", "__shjSbIdTypeWrapped", "175000100", "color_1",
            "山海王者第", "shop_item: 200000003",
        ):
            self.assertIn(token, inj, f"mock_center inject missing R12 token: {token}")

        # 12. Real save_shjtest.json read-only clone check on R12 handlers
        src_save = os.path.join(MOCK_DIR, "save_shjtest.json")
        if os.path.isfile(src_save):
            clone_uid = f"r12_unit_realclone_{os.getpid()}"
            clone_path = os.path.join(MOCK_DIR, f"save_{clone_uid}.json")
            try:
                _shutil.copyfile(src_save, clone_path)
                clone_sess = _DummySession(clone_uid)
                p_k = self.handlers[21506](clone_sess, proto_schema.encode_by_id(21506, {"chapter": 0, "remove": 0}))
                r41506 = [proto_schema.decode_by_id(41506, b) for _, m, b in p_k if m == 41506]
                self.assertEqual(len(r41506[0]["chapter"]), 10)
                p_n = self.handlers[21304](clone_sess, proto_schema.encode_by_id(21304, {"msg": 1}))
                r41304 = [proto_schema.decode_by_id(41304, b) for _, m, b in p_n if m == 41304]
                self.assertEqual(r41304[0]["hasmes"], 1)
            finally:
                if os.path.isfile(clone_path):
                    os.remove(clone_path)

    def test_r11_review_p0_p1_p2_fixes(self) -> None:
        """Verify all 1 P0 + 5 P1 + 5 P2 review fixes (positive, negative, cross-day, real save clone)."""
        import shutil as _shutil
        from unittest import mock as _mock
        import mock_center

        # P0-1: Pantheon 20805 exact cur_lv*1000 cost & cap at level 10
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                player_state.modify_currency(st, 200000002, 50000),
                st.setdefault("pantheon", {}).update({"palace": {"1": 1, "2": 1, "3": 1, "4": 1, "5": 1}, "cleared": [], "boss_cleared": {}, "tasks_claimed": {}, "pray_count": 0, "free": 1}),
            ),
        )
        g0 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002))
        r_u1 = self._call(20805, {"type": 1, "id": 1})[40805][0]
        self.assertEqual(next(int(x["value"]) for x in r_u1["infos"] if str(x["key"]) == "1"), 2)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), g0 - 1000)
        r_u2 = self._call(20805, {"type": 1, "id": 1})[40805][0]
        self.assertEqual(next(int(x["value"]) for x in r_u2["infos"] if str(x["key"]) == "1"), 3)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), g0 - 3000)
        # Level 10 cap: 10->11 must be rejected without charging currency
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st["pantheon"]["palace"].__setitem__("1", 10),
        )
        g_cap = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002))
        r_cap = self._call(20805, {"type": 1, "id": 1})[40805][0]
        self.assertEqual(next(int(x["value"]) for x in r_cap["infos"] if str(x["key"]) == "1"), 10)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), g_cap)

        # P1-4: 20806 rejects invalid req_type & rejects claiming with 0 progress
        r_tbad = self._call(20806, {"type": 9, "id": 1})
        self.assertEqual(r_tbad[40806][0]["info"], [])
        self.assertNotIn(50006, r_tbad)
        r_t0 = self._call(20806, {"type": 1, "id": 1})
        self.assertNotIn(50006, r_t0)
        self.assertEqual(r_t0[40806][0]["info"][0]["value"], 0)
        self.assertEqual(r_t0[40806][0]["info"][0]["value1"], 0)
        r_t2_0 = self._call(20806, {"type": 2, "id": 1})
        self.assertNotIn(50006, r_t2_0)
        self.assertEqual(r_t2_0[40806][0]["info"][0]["value"], 0)

        # P1-3: 20803 whitelist, no duplicate awards, pass cleared only after both bosses (1 & 2)
        r_bad_p = self._call(20803, {"type": 1, "pass": 99, "boss": 1})
        self.assertNotIn(50001, r_bad_p)
        self.assertNotIn(50006, r_bad_p)
        r_bad_b = self._call(20803, {"type": 1, "pass": 1, "boss": 9})
        self.assertNotIn(50001, r_bad_b)
        self.assertNotIn(50006, r_bad_b)
        # Clear boss 1 of pass 1 -> boss1=1, boss2=0, pass 1 NOT yet cleared in 20802
        r_b1 = self._call(20803, {"type": 1, "pass": 1, "boss": 1})
        self.assertIn(50001, r_b1)
        self.assertIn(50006, r_b1)
        b_map = {int(x["key"]): int(x["value"]) for x in r_b1[40803][0]["infos"]}
        self.assertEqual(b_map, {1: 1, 2: 0})
        self.assertEqual(self._call(20802, {"msg": 1})[40802][0]["infos"][0]["value"], 0)
        # Repeat boss 1 rejected (no duplicate battle/awards)
        r_b1_dup = self._call(20803, {"type": 1, "pass": 1, "boss": 1})
        self.assertNotIn(50001, r_b1_dup)
        self.assertNotIn(50006, r_b1_dup)
        # Now task type=1 id=1 is claimable, id=2 still locked
        r_t1_ok = self._call(20806, {"type": 1, "id": 1})
        self.assertIn(50006, r_t1_ok)
        self.assertNotIn(50006, self._call(20806, {"type": 1, "id": 2}))
        # Clear boss 2 -> pass 1 now cleared in 20802
        r_b2 = self._call(20803, {"type": 1, "pass": 1, "boss": 2})
        self.assertIn(50001, r_b2)
        self.assertIn(50006, r_b2)
        self.assertEqual(self._call(20802, {"msg": 1})[40802][0]["infos"][0]["value"], 2)
        # Pray once (20808) -> task type=2 id=1 unlocked, id=2 locked
        self._call(20808, {"type": 1})
        self.assertIn(50006, self._call(20806, {"type": 2, "id": 1}))
        self.assertNotIn(50006, self._call(20806, {"type": 2, "id": 2}))
        # Cross-day reset clears pantheon tasks_claimed, pray_count, cleared, boss_cleared, free=1
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2000-01-01"),
        )
        self.assertEqual(self._call(20802, {"msg": 1})[40802][0]["infos"][0]["value"], 0)
        r_t_after = self._call(20806, {"type": 1, "id": 0})[40806][0]
        self.assertEqual(r_t_after["info"][0]["value"], 0)
        self.assertEqual(r_t_after["info"][0]["value1"], 0)

        # P1-5 & P2-4: Weimian Tower 11854 fubenid validation & 11853 buy daily cap
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                player_state.modify_currency(st, 200000003, 5000),
                st.setdefault("xianmai", {}).update({"Tower_floor": 1, "tower_free": 2, "tower_buy": 0}),
            ),
        )
        # Over-floor & malformed fubenid rejected without deducting attempts
        for bad_fb in ("20_1", "2_1", "0_1", "1_9", "", "abc"):
            r_bad_tw = self._call(11854, {"fubenid": bad_fb, "type": 1})
            self.assertNotIn(50001, r_bad_tw, f"Expected reject for fubenid={bad_fb!r}")
            self.assertEqual(r_bad_tw[31854][0]["freenum"], 2)
        # Valid floor 1 succeeds
        r_ok_tw = self._call(11854, {"fubenid": "1_1", "type": 1})
        self.assertIn(50001, r_ok_tw)
        self.assertEqual(r_ok_tw[31854][0]["freenum"], 1)
        # P2-4: 4 tiered purchases succeed (20+30+40+60=150 diamond), 5th rejected
        d0 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003))
        for step in range(4):
            rb = self._call(11853, {"msg": 1})[31853][0]
            self.assertEqual(rb["suc"], 1, f"Buy step {step+1} should succeed")
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), d0 - 150)
        rb5 = self._call(11853, {"msg": 1})[31853][0]
        self.assertEqual(rb5["suc"], 0)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), d0 - 150)

        # P2-3: Vein Arena 18013 report uses 9-segment '_' protocol string with win=="0" on loss
        fake_lose = {"id": 472018013, "result": 0, "wave_infos": [], "hurt_value": [], "lname": "a", "rname": "b", "award": [], "ext": []}
        with _mock.patch.object(battle_engine, "solve_generic_battle", return_value=fake_lose):
            self._call(18013, {"team": 1})
        reps = (player_state.load_player(self.TEMP_UID).get("vein") or {}).get("reports") or []
        self.assertTrue(reps, "Expected vein arena report entry")
        rep_parts = str(reps[-1]["value"]).split("_")
        self.assertEqual(len(rep_parts), 9, f"Expected 9-segment vein report, got {reps[-1]['value']!r}")
        self.assertEqual(rep_parts[0], "1")
        self.assertEqual(rep_parts[4], "1")
        self.assertEqual(rep_parts[5], "0")
        self.assertEqual(rep_parts[7], "灵脉守卫")

        # P0-1, P1-1, P2-1, P2-2, P2-5: mock_center config tokens
        inj = mock_center.get_inject_html()
        for tok in (
            'building_up: "500000060"', "skill_buff: 301101311", 'dec: "提升对应职业全体异兽属性"',
            '"456": _mkFc("位面妖塔", ["FAMILY_TOWER_CHAPTER"]',
            '"474": _mkFc("问鼎中原", ["WENDING_WEIMIAN_WINDOW"]',
            '"590": _mkFc("深渊首领", ["ABYSM_MAIN_WINDOW"]',
            "passive_skill: [301101311]", "array: [], soulstar: []",
        ):
            self.assertIn(tok, inj, f"mock_center inject missing review fix token: {tok}")
        fc_blk = inj[inj.find("var _fcPatch ="):inj.find("var _fcPatch =") + 3800]
        self.assertNotIn("FAMILY_TOWER_WINDOW", fc_blk)
        self.assertNotIn("MAIN_ACTIVITY_WINDOW", fc_blk)
        self.assertNotIn("passive_skill: [300000001]", inj)

        # Real save_shjtest.json read-only clone check
        src_save = os.path.join(MOCK_DIR, "save_shjtest.json")
        if os.path.isfile(src_save):
            clone_uid = f"r11_review_realclone_{os.getpid()}"
            clone_path = os.path.join(MOCK_DIR, f"save_{clone_uid}.json")
            try:
                _shutil.copyfile(src_save, clone_path)
                csess = _DummySession(clone_uid)
                # Over-floor 20_1 must be rejected on real save clone
                p_bad = self.handlers[11854](csess, proto_schema.encode_by_id(11854, {"fubenid": "20_1", "type": 1}))
                self.assertEqual([m for _, m, _ in p_bad if m == 50001], [])
                # Pantheon 20806 invalid type=9 rejected on real save clone
                p_t9 = self.handlers[20806](csess, proto_schema.encode_by_id(20806, {"type": 9, "id": 1}))
                r40806 = [proto_schema.decode_by_id(40806, b) for _, m, b in p_t9 if m == 40806][0]
                self.assertEqual(r40806["info"], [])
            finally:
                if os.path.isfile(clone_path):
                    os.remove(clone_path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
