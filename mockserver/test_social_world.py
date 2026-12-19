"""Comprehensive unit & integration tests for task_rank, guild_social, and world_init handlers."""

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
from handlers import guild_social_handlers, task_rank_handlers, world_init_handlers
import player_state
import proto_schema


class _DummySession:
    def __init__(self, uid: str) -> None:
        self.uid = uid


class TestSocialAndWorldHandlers(unittest.TestCase):
    def setUp(self) -> None:
        self.uid = f"test_sw_{os.getpid()}"
        self.save_path = player_state._save_path(self.uid)
        if os.path.exists(self.save_path):
            os.remove(self.save_path)
        player_state.load_player(self.uid)
        self.sess = _DummySession(self.uid)
        self.h: dict[int, Any] = {}
        task_rank_handlers.register(self.h)
        guild_social_handlers.register(self.h)
        world_init_handlers.register(self.h)

    def tearDown(self) -> None:
        if os.path.exists(self.save_path):
            os.remove(self.save_path)

    def _call(self, req_id: int, req_data: dict[str, Any] | None = None) -> list[tuple[str, int, dict[str, Any]]]:
        fn = self.h[req_id]
        raw = proto_schema.encode_by_id(req_id, req_data or {})
        packets = fn(self.sess, raw)
        decoded: list[tuple[str, int, dict[str, Any]]] = []
        for kind, res_id, body in packets:
            decoded.append((kind, res_id, proto_schema.decode_by_id(res_id, body)))
        return decoded

    # ---------- 1. Task, Achievement, Ranking ----------

    def test_main_task_and_brood_task(self) -> None:
        # Advance stage so main task 10001 ("通关第5关") is completable
        def _prep(st: dict[str, Any]) -> None:
            st["role"]["fb_id"] = 401010006
            st["recruit"]["total_pulls"] = 5

        player_state.mutate_player(self.uid, _prep)

        pkts = self._call(13001, {"msg": 1})
        self.assertEqual(pkts[0][1], 33001)
        self.assertEqual(pkts[0][2]["taskid"], 10001)
        self.assertGreaterEqual(pkts[0][2]["comnum"], 5)

        before_jade = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        pkts = self._call(13002, {"taskid": 10001})
        by_id = {mid: data for _, mid, data in pkts}
        self.assertEqual(by_id[33002]["suc"], 1)
        self.assertEqual(by_id[33001]["taskid"], 10002)
        after_jade = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        self.assertGreater(after_jade, before_jade)

        pkts = self._call(13003, {"msg": 1})
        self.assertEqual(pkts[0][1], 33003)
        self.assertEqual(pkts[0][2]["count"], 5)

        pkts = self._call(13004, {"task_id": 1})
        self.assertIn(33003, {mid for _, mid, _ in pkts})

    def test_daily_achievement_and_fuyuan(self) -> None:
        pkts = self._call(12501, {"msg": 1})
        self.assertEqual(pkts[0][1], 32501)
        pro_map = {e["key"]: e for e in pkts[0][2]["pro_list"]}
        self.assertIn("1", pro_map)
        self.assertGreaterEqual(pro_map["1"]["value"], 1)

        # Claim daily task 1 ("日常登录1次")
        pkts = self._call(12502, {"idx": 1})
        by_id = {mid: data for _, mid, data in pkts}
        self.assertGreaterEqual(by_id[32501]["active"], 5)
        self.assertIn(50006, by_id)

        # Boost daily active to 25 and claim box 25
        def _boost_active(st: dict[str, Any]) -> None:
            st["tasks"]["daily_active"] = 30

        player_state.mutate_player(self.uid, _boost_active)
        pkts = self._call(12503, {"idx": 25})
        by_id = {mid: data for _, mid, data in pkts}
        self.assertIn(25, by_id[32501]["get_list"])
        self.assertIn(50006, by_id)

        # Achievements: default role level is 60, so 101001 ("角色达到10级") is claimable
        pkts = self._call(12504, {"msg": 1})
        ach_map = {e["key"]: e["value"] for e in pkts[0][2]["info_list"]}
        self.assertIn("101001", ach_map)
        self.assertGreaterEqual(ach_map["101001"], 60)

        before_jade = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        pkts = self._call(12505, {"cid": 101001})
        by_id = {mid: data for _, mid, data in pkts}
        self.assertIn(50006, by_id)
        after_jade = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        self.assertEqual(after_jade, before_jade + 50)
        # Next achievement in type 1 chain should now be 101002
        ach_map2 = {e["key"]: e["value"] for e in by_id[32504]["info_list"]}
        self.assertIn("101002", ach_map2)

        # FuYuan info & submit
        pkts = self._call(12506, {"msg": 1})
        self.assertEqual(pkts[0][1], 32506)
        self.assertGreater(pkts[0][2]["combat"], 0)
        pkts = self._call(12507, {"cid": 1})
        self.assertEqual(pkts[0][1], 32506)

    def test_rankings(self) -> None:
        for rtype in (1, 2, 5, 6, 36):
            pkts = self._call(11701, {"type": rtype, "same_id": 0, "act_id": 0, "force": 1})
            self.assertEqual(pkts[0][1], 31701)
            self.assertEqual(len(pkts[0][2]["rank_list"]), 20)
            self.assertEqual(pkts[0][2]["my_rank"]["player_id"], "100001")

        pkts = self._call(11702, {"type": 1, "force": 0})
        self.assertEqual(pkts[0][1], 31702)
        self.assertGreaterEqual(len(pkts[0][2]["ranks"]), 5)

        pkts = self._call(11703, {"type_num": 1, "rank_type": 5})
        self.assertEqual(pkts[0][1], 31703)
        self.assertTrue(len(pkts[0][2]["tasks"]) > 0)

        pkts = self._call(11704, {"type_num": 1, "rank_type": 5, "task_id": "1"})
        by_id = {mid: data for _, mid, data in pkts}
        self.assertEqual(by_id[31704]["suc"], 1)
        self.assertIn(50006, by_id)

        self.assertEqual(self._call(11705, {"type": 1, "num": 1})[0][1], 31705)
        self.assertEqual(self._call(11706, {"team": 1})[0][1], 31706)
        self.assertEqual(self._call(11707, {"type": 1})[0][1], 31707)
        self.assertEqual(self._call(11708, {"type": 1})[0][1], 31708)

    # ---------- 2. Guild, Skills, Boss, Friends, Chat, Personal ----------

    def test_guild_lifecycle_skills_and_boss(self) -> None:
        # List guilds includes preset local guilds
        pkts = self._call(11801, {"msg": 1})
        self.assertEqual(pkts[0][1], 31801)
        self.assertGreaterEqual(len(pkts[0][2]["familys"]), 1)

        # Join preset guild
        pkts = self._call(11803, {"homeid": "1001", "jointype": 1})
        self.assertEqual(pkts[0][1], 31803)
        self.assertEqual(player_state.load_player(self.uid)["guild"]["id"], 1001)

        # Dissolve / leave
        self.assertEqual(self._call(11807, {"outype": 1})[0][2]["suc"], 1)
        self.assertEqual(player_state.load_player(self.uid)["guild"]["id"], 0)

        # Create own guild (deducts 100 仙玉)
        before_jade = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        pkts = self._call(11802, {"guildname": "洪荒神宗", "intype": 0, "demand": 1, "declaration": "本地测试宗族"})
        self.assertEqual(pkts[0][2]["success"], 1)
        self.assertEqual(player_state.load_player(self.uid)["currencies"]["200000003"], before_jade - 100)
        self.assertEqual(player_state.load_player(self.uid)["guild"]["name"], "洪荒神宗")

        # Donate to earn guild contribution 200000007
        pkts = self._call(11815, {"msg": 1})
        self.assertEqual(pkts[0][1], 31815)
        pkts = self._call(11816, {"juanid": "1"})
        self.assertEqual(pkts[0][2]["suc"], 1)
        self.assertGreaterEqual(int(player_state.load_player(self.uid)["currencies"]["200000007"]), 100)

        # Upgrade guild skill attribute_1 & verify recompute_all_powers increases combat
        before_combat = player_state.recompute_all_powers(player_state.load_player(self.uid))
        pkts = self._call(11817, {"msg": 1})
        self.assertEqual(pkts[0][1], 31817)
        self.assertEqual(pkts[0][2]["skillarray"][0]["skills"][0]["key"], "attribute_1")
        pkts = self._call(11818, {"skillid": "attribute_1", "skilltype": "1"})
        by_id = {mid: data for _, mid, data in pkts}
        self.assertEqual(by_id[31818]["suc"], 1)
        self.assertEqual(by_id[31818]["skillid"], "attribute_1")
        self.assertEqual(by_id[31818]["skilllevel"], 1)
        self.assertIn(50004, by_id)
        self.assertIn(50005, by_id)
        self.assertIn(50002, by_id)
        after_combat = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self.assertGreater(after_combat, before_combat)

        # Reset guild skills
        pkts = self._call(11819, {"skilltype": "1"})
        self.assertEqual(pkts[0][2]["suc"], 1)
        self.assertEqual(player_state.load_player(self.uid)["guild"]["skills"]["1"], 0)

        # Guild Boss info, buy, and real battle challenge
        self.assertEqual(self._call(11820, {"msg": 1})[0][1], 31820)
        self.assertEqual(self._call(11821, {"fubenid": "1"})[0][1], 31821)
        self.assertEqual(self._call(11822, {"msg": 1})[0][2]["suc"], 1)
        pkts = self._call(11823, {"fubenid": "1", "type": 1})
        by_id = {mid: data for _, mid, data in pkts}
        self.assertIn(50001, by_id)
        self.assertIn(31823, by_id)
        self.assertIn(50006, by_id)

        # Misc guild protocols
        for rid, payload in [
            (11804, {"msg": 1}),
            (11805, {"typenum": 1, "decstr": "新公告", "jointype": 0, "joinlevel": 1}),
            (11806, {"msg": 1}),
            (11812, {"msg": 1}),
            (11813, {"msg": 1}),
            (11814, {"awardid": "1"}),
            (11824, {"msg": 1}),
            (11825, {"redid": "1"}),
            (11826, {"msg": 1}),
            (11827, {"redid": "1"}),
            (11828, {"msg": 1}),
            (11829, {"msg": 1}),
            (11832, {"awardid": "500"}),
        ]:
            res = self._call(rid, payload)
            self.assertTrue(len(res) >= 1)

    def test_friends_chat_and_personal_center(self) -> None:
        # Friends: list, recommend, find, add, batch gift
        pkts = self._call(12001, {"type": 1})
        self.assertEqual(pkts[0][1], 32001)
        self.assertGreaterEqual(len(pkts[0][2]["infos"]), 3)

        rec = self._call(12001, {"type": 7})
        self.assertTrue(len(rec[0][2]["infos"]) > 0)
        new_npc_uid = rec[0][2]["infos"][0]["uid"]

        find_res = self._call(12003, {"word": ""})
        self.assertEqual(find_res[0][1], 32003)

        add_res = self._call(12002, {"uid": new_npc_uid, "type": 2})
        self.assertEqual(add_res[0][2]["success"], 1)

        batch_res = self._call(12004, {"type": 1})
        by_id = {mid: data for _, mid, data in batch_res}
        self.assertEqual(by_id[32004]["success"], 1)
        self.assertIn(50006, by_id)
        self.assertGreater(int(player_state.load_player(self.uid)["currencies"]["200000005"]), 0)

        # Chat: history, send world + private, showcase
        hist = self._call(11301, {"msg": 1})
        self.assertEqual(hist[0][1], 31301)
        self.assertGreaterEqual(len(hist[0][2]["chats"]), 1)

        send_world = self._call(11303, {"type": 1, "content": "山海单机测试发言"})
        self.assertEqual(send_world[0][1], 50008)
        self.assertEqual(send_world[0][2]["infos"]["content"], "山海单机测试发言")
        saved_world = player_state.load_player(self.uid)["chat"]["world"]
        self.assertEqual(saved_world[-1]["content"], "山海单机测试发言")

        send_priv = self._call(11303, {"type": 4, "content": "私聊你好", "to_player_id": "npc_100002"})
        self.assertEqual(send_priv[0][1], 50008)
        self.assertIn("npc_100002", player_state.load_player(self.uid)["chat"]["private"])

        # Personal center: info, head, set, rename, exchange code, notice, common settings
        pinfo = self._call(11502, {"uid": "100001", "type_num": 0})
        self.assertEqual(pinfo[0][1], 31502)
        self.assertTrue(any(kv["key"] == "name" for kv in pinfo[0][2]["infos"]))

        self.assertEqual(self._call(11504, {"type": 1})[0][1], 31504)
        bgm_list = self._call(11504, {"type": 6})[0][2]["head_list"]
        self.assertEqual(len(bgm_list), 6)
        self.assertEqual(bgm_list[0], {"key": "60500001", "value": "60500001#2"})
        self._call(11521, {"msg": 1, "key": 3, "value": "60500002"})
        bgm_list2 = {x["key"]: x["value"] for x in self._call(11504, {"type": 6})[0][2]["head_list"]}
        self.assertEqual(bgm_list2["60500001"], "60500001#1")
        self.assertEqual(bgm_list2["60500002"], "60500002#2")
        self.assertEqual(self._call(11505, {"type": 1, "uid": "60000003"})[0][2]["success"], 1)
        self.assertEqual(player_state.load_player(self.uid)["role"]["head"], 60000003)

        self._call(11506, {"name": "太乙道尊", "gender": 2})
        self.assertEqual(player_state.load_player(self.uid)["role"]["role_name"], "太乙道尊")

        before_jade = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        code1 = self._call(11507, {"gift_code": "SHJ666"})
        self.assertEqual(code1[0][2]["success"], 1)
        self.assertEqual(player_state.load_player(self.uid)["currencies"]["200000003"], before_jade + 666)
        code2 = self._call(11507, {"gift_code": "SHJ666"})
        self.assertEqual(code2[0][2]["success"], 0)

        self.assertEqual(self._call(11511, {"msg": 1})[0][1], 31511)
        self.assertEqual(self._call(11512, {"id": "1"})[0][2]["success"], 1)
        self._call(11521, {"msg": 1, "key": 1, "value": "3"})
        self.assertEqual(player_state.load_player(self.uid)["settings"]["fight_speed"], 3)

    # ---------- 3. World Init, CampFlag, ShenQi, Couple, LeadRole, Activity ----------

    def test_camp_flag_and_shenqi_upgrades(self) -> None:
        # Camp flag info + upgrade increases power
        self.assertEqual(self._call(12801, {"camp": 1})[0][1], 32801)
        self.assertEqual(self._call(12803, {"camp": 1})[0][1], 32803)

        before_combat = player_state.recompute_all_powers(player_state.load_player(self.uid))
        pkts = self._call(12802, {"camp": 1, "type": 1, "uids": [], "level": 1})
        by_id = {mid: data for _, mid, data in pkts}
        self.assertEqual(by_id[32801]["level"], 2)
        self.assertIn(50004, by_id)
        self.assertIn(50002, by_id)
        after_flag_combat = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self.assertGreater(after_flag_combat, before_combat)

        # ShenQi info, team, QH/SD/SX/TF upgrades
        sq_info = self._call(17201, {"msg": 1})
        self.assertEqual(sq_info[0][1], 37201)
        self.assertGreaterEqual(len(sq_info[0][2]["sqdatas"]), 1)
        self.assertEqual(self._call(17203, {"msg": 1})[0][1], 37203)
        self.assertEqual(self._call(17230, {"msg": 1})[0][1], 37230)

        # Unowned sq_id=1 rejected by 17205/17208 before ownership; owned unlocks 17205/17204/17206/17207/17208
        self.assertEqual(self._call(17205, {"shenqi_id": 1, "times": 1})[0][2]["success"], 0)
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("artifact_state", {}).setdefault("owned", []).append("1")
            if "1" not in [str(x) for x in (st.get("artifact_state") or {}).get("owned", [])]
            else None,
        )
        pkts = self._call(17205, {"shenqi_id": 1, "times": 1})
        self.assertEqual(pkts[0][2]["success"], 1)
        self.assertEqual(pkts[0][2]["sqdata"]["level"], 2)
        pkts_team = self._call(
            17204,
            {"form": 1, "form_list": {"form_id": 1, "form_list": [{"key": "1", "value": "1"}]}},
        )
        self.assertEqual(pkts_team[0][1], 37204)
        self.assertEqual(pkts_team[0][2]["form"], 1)
        self.assertEqual(self._call(17206, {"shenqi_id": 1, "count": 1})[0][2]["success"], 1)
        self.assertEqual(self._call(17207, {"shenqi_id": 1})[0][2]["success"], 1)
        self.assertEqual(self._call(17208, {"type": 1, "shenqi_id": 1, "count": 2})[0][1], 37208)

    def test_all_registered_handlers_default_payload_roundtrip(self) -> None:
        self.assertGreaterEqual(len(self.h), 162)
        for req_id in sorted(self.h.keys()):
            with self.subTest(req_id=req_id):
                raw = proto_schema.encode_by_id(req_id, {})
                pkts = self.h[req_id](self.sess, raw)
                for _kind, res_id, body in pkts:
                    self.assertGreater(len(body), 0, f"0-byte response for {req_id} -> {res_id}")
                    decoded = proto_schema.decode_by_id(res_id, body)
                    self.assertIsInstance(decoded, dict)

    def test_all_world_init_bidirectional_codecs(self) -> None:
        cases = [
            (12401, {"msg": 1}, 32401),
            (12402, {"jiaid": "1"}, 32402),
            (12411, {"jiaid": 1, "form_id": 1}, 32411),
            (17110, {"type": 1}, 37110),
            (17113, {"type": 1}, 37113),
            (17117, {"type": 1}, 37116),
            (16401, {"msg": 1}, 36401),
            (16403, {"type": 1}, 36403),
            (11101, {"msg": 1}, 31101),
            (11102, {"id": 9900101, "main_id": 990000}, 31102),
            (11103, {"id": 9900101, "infos": [{"key": "day", "value": "1"}], "main_id": 990000}, 31103),
            (11113, {"msg": 1}, 31113),
            (11122, {"msg": 1}, 31122),
            (11127, {"type": 0}, 31127),
            (11133, {"msg": 1}, 31133),
            (11146, {"msg": 1}, 31146),
            (11149, {"msg": 1}, 31148),
            (12301, {"videotype": 1}, 32301),
            (13201, {"uid": "100001"}, 33201),
            (13203, {"type": 1}, 33203),
            (14504, {"msg": 1}, 34504),
            (14615, {"type": 1, "team": "1"}, 34615),
            (15403, {"cid": 1}, 35403),
            (17915, {"msg": 1}, 37915),
            (18420, {"msg": 1}, 38420),
            (18809, {"msg": 1}, 38809),
            (21301, {"msg": 1}, 41301),
        ]
        for req_id, payload, expected_res_id in cases:
            with self.subTest(req_id=req_id):
                pkts = self._call(req_id, payload)
                res_ids = {mid for _, mid, _ in pkts}
                self.assertIn(expected_res_id, res_ids)

        # Ensure 11127 returns type=1 to avoid 60s timer loop
        self.assertEqual(self._call(11127, {"type": 0})[0][2]["type"], 1)

    def test_wave2b_semantic_progress_seven_day_shenqi_replay_and_codes(self) -> None:
        # 1. Semantic daily progress keys feed 12501 / 12504 / 13001
        def _seed_progress(state: dict[str, Any]) -> None:
            dp = state.setdefault("tasks", {}).setdefault("daily_progress", {})
            dp["recruit"] = 10
            dp["tower"] = 15
            dp["arena"] = 5
            dp["dispatch"] = 4
            dp["daily_fb"] = 3
            state.setdefault("recruit", {})["total_pulls"] = 10
            state.setdefault("tower", {})["max_floor"] = 15
            state.setdefault("seven_day", {})["day"] = 3

        player_state.mutate_player(self.uid, _seed_progress)
        daily_info = self._call(12501, {"msg": 1})[0][2]
        pro_map = {str(item["key"]): int(item["value"]) for item in daily_info["pro_list"]}
        self.assertGreaterEqual(pro_map.get("3", 0), 4)
        self.assertGreaterEqual(pro_map.get("4", 0), 10)
        self.assertGreaterEqual(pro_map.get("5", 0), 5)
        self.assertGreaterEqual(pro_map.get("7", 0), 15)
        self.assertGreaterEqual(pro_map.get("11", 0), 3)
        main_info = self._call(13001, {"msg": 1})[0][2]
        self.assertGreater(int(main_info["taskid"]), 0)

        # 2. Seven-Day Target (9000301), Signin (9900101), TenAward (11106), Quanmin (11108/11109)
        sd_info = self._call(11102, {"id": 9000301, "main_id": 9000300})[0][2]
        sd_kv = {kv["key"]: kv["value"] for kv in sd_info["infos"]}
        self.assertIn("schedule", sd_kv)
        self.assertIn("done", sd_kv)
        self.assertIn("day", sd_kv)
        self.assertIn("1", sd_kv)

        claim_sd = self._call(11103, {"id": 9000301, "infos": [{"key": "get", "value": "10101"}], "main_id": 9000300})
        self.assertEqual(claim_sd[0][2]["success"], 1)
        self.assertEqual(claim_sd[0][2]["infos"][0]["value"], "10101#2")
        self.assertIn("10101", player_state.load_player(self.uid)["seven_day"]["claimed"])

        sign_info = self._call(11102, {"id": 9900101, "main_id": 990000})[0][2]
        self.assertEqual(sign_info["infos"][0]["key"], "signin_list")
        sign_claim = self._call(11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}], "main_id": 990000})
        self.assertEqual(sign_claim[0][2]["success"], 1)
        self.assertEqual(sign_claim[0][2]["infos"][0]["key"], "signin_list")
        self.assertIn("1", player_state.load_player(self.uid)["seven_day"]["sign_claimed"])

        ten_res = self._call(11106, {"round": 1, "index": 1})
        self.assertEqual(ten_res[0][1], 31106)
        self.assertEqual(len(ten_res[0][2]["result_list"]), 10)

        qm_info = self._call(11108, {"type": 4220101, "main_id": 4220100})[0][2]
        self.assertEqual(qm_info["type"], 4220101)
        self.assertEqual(qm_info["left_time"], 604800)
        # 2026 4220101 group_buy.initial=6 < group_award['1'].people=10; reach 10 via recharges before claiming
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("welfare", {}).setdefault("charge_bought", {}).update(
                {"qm_w2b_1": 1, "qm_w2b_2": 1, "qm_w2b_3": 1, "qm_w2b_4": 1}
            ),
        )
        qm_aw = self._call(11109, {"type": 4220101, "infos": [{"key": "idx", "value": "1"}], "main_id": 4220100})
        self.assertEqual(qm_aw[0][1], 31109)
        self.assertEqual(qm_aw[0][2]["success"], 1)

        # 3. ShenQi unlock (17202 uses 2026 artifactConfig id=12900201) + SD (17206 uses slot 1..20 forge) recomputes combat power cleanly
        player_state.mutate_player(self.uid, lambda st: player_state.add_item(st, 201000102, 50))
        c_before = player_state.recompute_all_powers(player_state.load_player(self.uid))
        pkts_unlock = self._call(17202, {"shenqi_id": 12900201})
        self.assertEqual(pkts_unlock[0][1], 37202)
        self.assertTrue(any(mid == 50004 for _, mid, _ in pkts_unlock))
        self._call(17206, {"shenqi_id": 2, "count": 2})
        c_after = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self.assertGreater(c_after, c_before)

        # 4. Battle replay 11503: saved battle_videos + fallback solve_campaign_battle
        def _save_video(state: dict[str, Any]) -> None:
            fight = battle_engine.solve_campaign_battle(state, fight_type=400, seed=77, write_json=False)
            battle_engine.record_battle_video(state, fight)

        player_state.mutate_player(self.uid, _save_video)
        saved_vid = next(iter(player_state.load_player(self.uid)["battle_videos"].keys()))
        replay_pkts = self._call(11503, {"video_id": saved_vid, "type": 1})
        self.assertEqual(replay_pkts[0][1], 50001)
        self.assertIn("player_infos", replay_pkts[0][2])
        self.assertIn("wave_infos", replay_pkts[0][2])

        fallback_pkts = self._call(11503, {"video_id": "nonexistent_vid", "type": 1})
        self.assertEqual(fallback_pkts[0][1], 50001)

        # 5. Expanded exchange codes: SHJ2026 & EGG10 grant jade/eggs/q4-5 equip & prevent duplicate
        before_bag = len(player_state.load_player(self.uid)["bag"])
        c2026 = self._call(11507, {"gift_code": "SHJ2026"})
        self.assertEqual(c2026[0][2]["success"], 1)
        st_after = player_state.load_player(self.uid)
        self.assertGreater(len(st_after["bag"]), before_bag)
        self.assertTrue(any(int(it.get("cid", 0)) == 203000007 for it in st_after["bag"]))
        self.assertTrue(any(str(it.get("cid", "")).startswith("206") for it in st_after["bag"]))
        self.assertEqual(self._call(11507, {"gift_code": "SHJ2026"})[0][2]["success"], 0)
        c_egg = self._call(11507, {"gift_code": "EGG10"})
        self.assertEqual(c_egg[0][2]["success"], 1)

        # 6. 14610 / 14615 pushes 34610 pet_list before 34615, and 15209 is handled cleanly
        self.assertEqual(self._call(14610, {"type": 1})[0][1], 34610)
        fpt = self._call(14615, {"type": 1, "team": "1"})
        self.assertEqual([mid for _, mid, _ in fpt], [34610, 34615])
        self.assertEqual(self._call(15209, {"msg": 1}), [])

    def test_wave3b_homeland_farm_shanhai_turning_jieriboss_and_redbags(self) -> None:
        # 1. Homeland 14501~14513
        hl_fields = self._call(14501, {"msg": 1})[0][2]
        self.assertGreaterEqual(hl_fields["count"], 3)
        adv = self._call(14502, {"id": 1})[0][2]
        self.assertEqual(adv["state"], 1)
        self.assertEqual(len(adv["infos"][0]["key"].split("_")), 4)
        self.assertEqual(self._call(14503, {"id": 1})[0][2]["success"], 1)
        self.assertEqual(self._call(14505, {"id": "1"})[0][2]["level"], 2)
        self.assertEqual(self._call(14506, {"id": "1", "infos": "x=1"})[0][2]["success"], 1)
        self.assertIn(1, self._call(14507, {"type": 1})[0][2]["formula"])
        mk = self._call(14508, {"type": 2, "item_list": [], "num": 1})
        self.assertEqual(mk[0][2]["suc"], 1)
        crafted_uid = mk[0][2]["uid"]
        self.assertEqual(self._call(14509, {"id": 1, "partner": "p_1001"})[0][2]["success"], 1)
        self.assertEqual(self._call(14510, {"type": 1, "cuid": "1", "uid": "p_1001"}), [])
        self.assertEqual(self._call(14511, {"id": 1, "index": 2})[0][2]["selected"], "2")
        self.assertEqual(self._call(14512, {"count": 1, "cid": "1"})[0][2]["suc"], 1)
        self.assertEqual(self._call(14513, {"uids": [crafted_uid], "type": 1})[0][2]["suc"], 1)
        self.assertGreaterEqual(player_state.load_player(self.uid)["homeland"]["lv"], 2)

        # 2. Farm 14601~14616
        finfo_pkts = self._call(14601, {"playerid": "100001"})
        self.assertEqual([mid for _, mid, _ in finfo_pkts], [34610, 34601])
        finfo = finfo_pkts[1][2]
        self.assertEqual(len(finfo["land_list"]), 4)
        planted = self._call(14602, {"type": 1, "land_list": "1_2", "playerid": "100001", "seed_id": "2"})[0][2]
        self.assertEqual(planted["land_list"][0]["seed_id"], 2)
        harvested = self._call(14602, {"type": 2, "land_list": "1_2", "playerid": "100001"})[0][2]
        self.assertEqual(harvested["land_list"][0]["seed_id"], 0)
        self.assertGreater(player_state.load_player(self.uid)["farm"]["exp"], 0)
        self.assertEqual(len(self._call(14606, {"type": 1})[0][2]["items"]), 4)
        self.assertEqual(self._call(14607, {"id": 1, "num": 2})[0][2]["success"], 1)
        self.assertGreaterEqual(len(self._call(14608, {"type": 1})[0][2]["task_list"]), 3)
        self.assertEqual(self._call(14609, {"id": 1, "cid": 1})[0][2]["suc"], 1)
        self.assertEqual(self._call(14611, {"type": 1, "id": 101})[0][2]["pet_data"]["star"], 2)
        self.assertGreater(self._call(14612, {"type": 1, "id": 101, "cid": 1, "count": 2})[0][2]["pet_data"]["level"], 1)
        self.assertGreaterEqual(len(self._call(14613, {"type": 1})[0][2]["farm_ranks"]), 1)
        self.assertEqual(self._call(14614, {"playerid": "npc_900001"})[0][2]["playerid"], "npc_900001")
        self.assertEqual(self._call(14616, {"type": 1})[0][1], 34616)

        # 3. ShanHai World 18401~18421
        self.assertGreaterEqual(len(self._call(18401, {"build_list": [1, 2], "type": 0})[0][2]["build_Infos"]), 2)
        self.assertEqual(self._call(18402, {"msg": 1, "build_id": 1})[0][2]["success"], 1)
        self.assertGreaterEqual(self._call(18403, {"msg": 1})[0][2]["energy"], 100)
        bought_en = self._call(18404, {"msg": 1})[0][2]
        self.assertEqual(bought_en["energy"], 120)
        cave_pkts = self._call(18406, {"type": 2, "id": 5})
        self.assertIn(38406, {mid for _, mid, _ in cave_pkts})
        self.assertIn(50001, {mid for _, mid, _ in cave_pkts})
        self.assertEqual(self._call(18408, {"type": 1, "action": 1, "build_id": 1})[0][1], 38408)
        self.assertEqual(self._call(18419, {"msg": 1})[0][2]["success"], 1)
        self.assertEqual(self._call(18421, {"msg": 1})[0][1], 38421)

        # 4. Activities: ChangeLQ, JieRiBoss, AnnounceGift, Calendar, LuckyTurning
        self.assertEqual(self._call(11110, {"actId": 1001})[0][2]["success"], 1)
        self.assertEqual(self._call(11117, {"act_id": 1001, "cids": 12020212})[0][2]["partner"]["cid"], 12020212)
        jb_pkts = self._call(11116, {"act_id": 1001, "from": {"form_id": 1, "form_list": []}})
        self.assertIn(50001, {mid for _, mid, _ in jb_pkts})
        self.assertIn(31115, {mid for _, mid, _ in jb_pkts})
        self.assertEqual(self._call(11124, {"main_id": 1, "id_arr": [], "type": 1})[0][2]["award_state"], 1)
        self.assertEqual(self._call(11125, {"main_id": 1, "day": 1})[0][2]["state"], 1)
        self.assertNotEqual(self._call(11126, {"type": 1})[0][2]["infos"], "")
        self.assertEqual(self._call(11146, {"msg": 1})[0][2]["is_open"], 1)
        spin = self._call(11147, {"type": 2})[0][2]
        self.assertGreater(spin["award"], 0)
        self.assertEqual(self._call(11148, {"qq": "123", "wx": "abc", "phone": "138"})[0][2]["is_task"], 1)

        # 5. Guild redbag buy/list/grab/ranks/check + 11830 + 11510 + 11516
        self.assertEqual(self._call(11824, {"msg": 1})[0][1], 31824)
        self.assertEqual(self._call(11825, {"redid": "1"})[0][2]["suc"], 1)
        rlist = self._call(11826, {"msg": 1})[0][2]
        self.assertGreaterEqual(rlist["isnum"], 2)
        rb_id = rlist["redbags"][0]["redbagid"]
        grab1 = self._call(11827, {"redid": rb_id})[0][2]
        self.assertEqual(grab1["suc"], 1)
        grab2 = self._call(11827, {"redid": rb_id})[0][2]
        self.assertEqual(grab2["suc"], 0)
        self.assertGreaterEqual(self._call(11828, {"msg": 1})[0][2]["isnum"], 1)
        self.assertEqual(self._call(11830, {"msg": 1}), [])
        self.assertEqual(self._call(11833, {"redbagid": rb_id})[0][1], 31833)
        self.assertEqual(self._call(11510, {"uid": "100001", "card_uid": ""})[0][1], 31510)
        self.assertGreater(len(self._call(11516, {"type": 1, "fight_id": 1})), 0)
        self.assertEqual(self._call(15402, {"msg": 1})[0][1], 35402)
        self.assertEqual(self._call(16002, {"change_team": "", "team": "1", "type": 1})[0][2]["team"], "")

    def test_wave4b_soul_stele_housework_farmguard_shanhai_motorcade_and_xianlv(self) -> None:
        # 1. JiaLi 12405/12406/12409/12414
        self.assertEqual(len(self._call(12405, {"jiaid": "1"})[0][2]["taskdatas"]), 1)
        self.assertEqual(len(self._call(12406, {"jiaid": "1"})[0][2]["lockshiid"]), 1)
        self.assertEqual(self._call(12414, {"up_type": 1, "jiaid": 1, "use_num": 5})[0][2]["part_level"], 2)
        self._call(12402, {"jiaid": "1"})
        self.assertEqual(self._call(12409, {"jiaid": "1"})[0][2]["suc"], 1)

        # 2. Soul (16001/16003/16011), Stele (15301..15304), FishTank (15404/15406) + power increase
        c0 = player_state.recompute_all_powers(player_state.load_player(self.uid))
        self.assertEqual(len(self._call(16001, {"type": 2, "cid": 101})[0][2]["item_infos"]), 1)
        self.assertEqual(self._call(16003, {"cid": 101, "type": 2, "chart_id": 1})[0][1], 36003)
        self.assertGreaterEqual(self._call(16011, {"type": 2, "target": 101})[0][2]["level"], 2)

        st_res = self._call(15301, {"type": 2, "id": 1})[0][2]
        self.assertEqual(len(st_res["stele_list"]), 1)
        self._call(15301, {"type": 3, "id": 1})
        self.assertEqual(self._call(15302, {"type": 1, "uid": "p_1001", "stele_uid": "sb_1"})[0][1], 35301)
        self.assertEqual(self._call(15303, {"uid": "sb_1"})[0][1], 35303)
        c1 = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self.assertGreater(c1, c0)
        self.assertEqual(self._call(15304, {"uid": "sb_1"})[0][1], 35301)

        self.assertEqual(self._call(15404, {"type": 1, "cid": 101})[0][2]["cid"], 101)
        self.assertEqual(self._call(15406, {"type": 2, "id": 1})[0][1], 35406)

        # 3. HouseWork & Box Rob (13301..13310)
        self.assertEqual(self._call(13301, {"msg": 1})[0][1], 33301)
        self.assertEqual(self._call(13302, {"type": 2})[0][1], 33301)
        self.assertEqual(self._call(13303, {"msg": 1})[0][2]["fame"], 20)
        self.assertEqual(self._call(13304, {"msg": 1})[0][2]["success"], 1)
        self.assertEqual(self._call(13305, {"msg": 1})[0][1], 33304)
        self.assertEqual(self._call(13306, {"house_id": 1, "type": 1})[0][1], 33306)
        self.assertEqual(self._call(13307, {"house_id": "1"})[0][1], 33307)
        rob_pkts = self._call(13308, {"type": 1})
        self.assertIn(50001, {mid for _, mid, _ in rob_pkts})
        self.assertIn(33308, {mid for _, mid, _ in rob_pkts})
        self.assertEqual(self._call(13309, {"house_id": 1})[0][1], 33309)
        self.assertEqual(self._call(13310, {"msg": 1})[0][2]["success"], 1)

        # 4. Farm Altar & Guard (14701/14703/14711..14714)
        self.assertEqual(self._call(14701, {"skill_id": "1", "type": 1})[0][2]["level"], 1)
        self.assertEqual(self._call(14703, {"id": 1})[0][2]["level"], 1)
        self.assertEqual(self._call(14713, {"pet_id": 101})[0][1], 34610)
        fg_pkts = self._call(14714, {"chapter_id": 1, "pass_id": 1})
        self.assertIn(50001, {mid for _, mid, _ in fg_pkts})
        self.assertIn(34711, {mid for _, mid, _ in fg_pkts})
        self.assertEqual(self._call(14711, {"chapter_id": 1, "pass_id": 2})[0][2]["result"], 1)
        self.assertGreater(len(self._call(14712, {"chapter_id": 1})), 0)

        # 5. ShanHai World Extensions & Chengjiu (18413..18418, 18701..18703)
        self.assertEqual(self._call(18413, {"type": "1"})[0][1], 38413)
        self.assertEqual(self._call(18414, {"id": 1})[0][1], 38414)
        self.assertEqual(self._call(18415, {"msg": 1})[0][1], 38415)
        self.assertEqual(self._call(18416, {"type": 1, "uid": "100001"})[0][2]["vote_uid"], "100001")
        self.assertEqual(self._call(18417, {"msg": 1})[0][2]["show"], 1)
        self.assertEqual(self._call(18418, {"msg": 1})[0][2]["open"], 1)
        self.assertEqual(self._call(18701, {"msg": 1})[0][1], 38701)
        self.assertIn(38701, {mid for _, mid, _ in self._call(18702, {"cid": 1})})
        self.assertEqual(self._call(18703, {"msg": 1})[0][2]["red_info"][0]["value"], 0)

        # 6. Guild ShenQi/Gonggao & Motorcade (11808, 11811, 11834..11840)
        self.assertEqual(self._call(11808, {"msg": 1})[0][2]["success"], 1)
        self.assertEqual(self._call(11811, {"msg": 1})[0][2]["firstdo"], 1)
        self.assertEqual(self._call(11811, {"msg": 1})[0][2]["firstdo"], 1)
        self.assertEqual(self._call(11834, {"msg": 1})[0][2]["is_open"], 1)
        self.assertEqual(self._call(11835, {"index": 1})[0][1], 31835)
        self.assertEqual(self._call(11836, {"type": 1})[0][1], 31836)
        self.assertEqual(self._call(11837, {"type": 1, "team_id": 2})[0][2]["my_team_id"], 2)
        self.assertEqual(self._call(11838, {"type": 1, "team_id": 2, "operate_type": 1, "is_auto": 1})[0][1], 31837)
        self.assertEqual(self._call(11839, {"event": 1})[0][2]["event"], 1)
        self.assertEqual(self._call(11840, {"xuan_num": 1})[0][2]["xuan_num"], 1)

        # 7. XianLv Full Suite (17102..17127) & power boost
        cinfo0 = self._call(17110, {"type": 1})[0][2]
        self.assertGreaterEqual(len(cinfo0["xianlv_data"]), 1)
        self.assertEqual(cinfo0["xianlv_data"][0]["skin_id"], 1)
        c_xl0 = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self.assertEqual(self._call(17102, {"type": 1, "uid_list": ["1"]})[0][2]["level"], 2)
        self.assertEqual(self._call(17104, {"type": 1, "skin_id": 1})[0][2]["suc"], 1)
        self.assertEqual(self._call(17105, {"type": 1, "skin_id": 1})[0][1], 37105)
        self.assertEqual(self._call(17108, {"type": 1, "talent": 1, "skin_id": 1})[0][2]["suc"], 1)
        self.assertEqual(self._call(17106, {"skill_list": ["101"], "skin_id": 1})[0][2]["suc"], 1)
        self.assertEqual(self._call(17107, {"type": 1, "skin_id": 1})[0][2]["suc"], 1)
        self.assertEqual(self._call(17111, {"type": 1, "skin_id": 1, "uid_list": ["1"]})[0][1], 37111)
        self.assertEqual(self._call(17112, {"type": 2, "skin_id": 1})[0][2]["suc"], 1)
        self.assertEqual(self._call(17115, {"type": 1, "main_skin_id": 1, "child_skin_id": 2})[0][2]["suc"], 1)
        self.assertEqual(self._call(17116, {"place": 1, "id": 1, "type": 1})[0][1], 37116)
        self.assertEqual(self._call(17118, {"skin_id": 1, "sm_type": "1", "type": 1})[0][1], 37118)
        self.assertEqual(self._call(17119, {"skin_id": 1, "sm_type": "1", "solt": 1, "type": 1, "xf_key": "1"})[0][1], 37119)
        self.assertEqual(self._call(17121, {"skin_id": 1, "sm_type": "1", "xf_id": 1, "type": 1})[0][2]["pass"], 1)
        self.assertEqual(self._call(17122, {"id": 1, "num": 1, "type": 1})[0][2]["lv"], 1)
        self.assertGreater(self._call(17123, {"skin_id": "1"})[0][2]["score"], 0)
        self.assertEqual(self._call(17124, {"type": 1, "mId": 1, "id": 1})[0][2]["id"], 1)
        self.assertEqual(self._call(17125, {"player_id": "100001", "code": 1})[0][1], 37125)
        self.assertEqual(self._call(17126, {"type": 1, "skill_id": 1, "idx": 1})[0][1], 37126)
        self.assertEqual(self._call(17127, {"type": 1, "skin_id": 1, "item_list": "1"})[0][1], 37127)
        c_xl1 = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self.assertGreater(c_xl1, c_xl0)

    def test_wave5b_guides_bible_xianmai_mist_threelife_and_shanhai_ext(self) -> None:
        # 1. Guides & ActFight & Bible (10005~10007, 16201~16202)
        self.assertEqual(self._call(10005, {"point_id": 101}), [])
        self.assertEqual(self._call(10007, {"id": 501}), [])
        self.assertIn(501, player_state.load_player(self.uid)["shanhai_ext"]["guides_done"])
        af_pkts = self._call(10006, {"fight_type": "401", "act_id": "1"})
        self.assertIn(50001, {mid for _, mid, _ in af_pkts})
        b1 = self._call(16201, {"cid": 1001, "action": 1, "count": 2})
        self.assertEqual(b1[0][1], 36200)
        self.assertEqual(b1[0][2]["item_infos"][0]["level"], 3)
        b2 = self._call(16202, {"cid": 1001, "puid": "p_1001", "type": 1, "index": 1})
        self.assertEqual(b2[0][2]["item_infos"][0]["puid"], "p_1001")

        # 2. Guild XianMai & WeiMian Boss Tower & New XianMai (11841~11855, 19601~19607)
        c0 = player_state.recompute_all_powers(player_state.load_player(self.uid))
        self.assertEqual(self._call(11841, {"msg": 1})[0][2]["is_open"], 1)
        self.assertEqual(self._call(11842, {"type": 1})[0][1], 31842)
        self.assertEqual(self._call(11843, {"type": 1})[0][1], 31843)
        self.assertEqual(self._call(11844, {"msg": 1})[0][2]["buy_times"], 1)
        xm_fight = self._call(11845, {"team_id": 1})
        self.assertIn(50001, {mid for _, mid, _ in xm_fight})
        self.assertIn(31842, {mid for _, mid, _ in xm_fight})
        self.assertEqual(self._call(11846, {"type": 1})[0][2]["success"], 1)
        self.assertGreaterEqual(len(self._call(11847, {"type": 1})[0][2]["info"]), 1)
        self.assertNotIn(50006, [m for _, m, _ in self._call(11848, {"type": 1, "seat": 2})])
        self.assertEqual(self._call(11848, {"type": 2, "seat": 2})[0][2]["items"], 5)
        self.assertEqual(self._call(11849, {"type": 1})[0][1], 31849)
        self.assertEqual(self._call(11850, {"id": 1})[0][1], 31850)
        self.assertEqual(self._call(11851, {"chapter": 1, "boss": 1})[0][1], 31851)
        self.assertEqual(self._call(11852, {"type": 1})[0][2]["buffnum"], 2)
        self.assertEqual(self._call(11853, {"msg": 1})[0][2]["suc"], 1)
        tw_pkts = self._call(11854, {"fubenid": "1_1", "type": 1})
        self.assertIn(50001, {mid for _, mid, _ in tw_pkts})
        self.assertIn(31854, {mid for _, mid, _ in tw_pkts})
        self.assertIn(31826, {mid for _, mid, _ in self._call(11855, {"red_id": "9"})})

        self.assertEqual(self._call(19601, {"msg": 1})[0][1], 39601)
        self.assertEqual(self._call(19602, {"build_list": [1, 2]})[0][2]["success"], 1)
        self.assertEqual(self._call(19603, {"msg": 1})[0][1], 39603)
        nxm_buy = self._call(19604, {"type": 1})
        self.assertEqual(nxm_buy[0][2]["buy"], 9)
        self.assertIn(50002, {mid for _, mid, _ in nxm_buy})
        self.assertEqual(self._call(19605, {"id": 1})[0][1], 39605)
        self.assertEqual(self._call(19606, {"id": 1})[0][1], 39606)
        nxm_pkts = self._call(19607, {"id": 1, "type": "1", "attack": 1})
        self.assertIn(50001, {mid for _, mid, _ in nxm_pkts})
        self.assertIn(39601, {mid for _, mid, _ in nxm_pkts})
        c1 = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self.assertGreater(c1, c0)

        # 3. Mist Exploration & Three-Life Awakening (16601~16613, 16701~16705)
        self.assertEqual(self._call(16601, {"msg": 1})[0][1], 36601)
        self.assertEqual(self._call(16602, {"id": 1, "action": 1})[0][2]["suc"], 1)
        self.assertEqual(self._call(16603, {"x": 3, "y": 4})[0][2]["x"], 3)
        self.assertEqual(self._call(16604, {"fog_info": "1,1", "map_id": 1})[0][1], 36604)
        self.assertEqual(self._call(16606, {"map_id": 1})[0][2]["fog_info"], "1,1")
        self.assertEqual(self._call(16608, {"id": 2, "type": 1})[0][2]["suc"], 1)
        self.assertIn(1, self._call(16609, {"land": 1})[0][2]["maps"])
        self.assertEqual(self._call(16610, {"map_id": 2})[0][2]["suc"], 1)
        self.assertGreaterEqual(len(self._call(16611, {"msg": 1})[0][2]["tasks"]), 3)
        self.assertEqual(self._call(16612, {"task_id": 1})[0][2]["suc"], 1)
        self.assertEqual(self._call(16613, {"id": 1})[0][1], 36613)

        self.assertEqual(self._call(16701, {"cid": 12010212})[0][1], 36701)
        self.assertEqual(self._call(16702, {"uid": "tl_12010212", "link_uid": "p_1001", "type": 1})[0][1], 36702)
        self.assertEqual(self._call(16703, {"opt": 1, "type": 1, "uid": "tl_12010212"})[0][2]["count"], 1)
        self.assertEqual(self._call(16704, {"uid": "tl_12010212", "type": 1})[0][2]["astrology"], 1)
        self.assertEqual(self._call(16705, {"uid": "tl_12010212", "type": 1})[0][2]["astrology"], 2)

        # 4. ShanHai BaoKu/Qi/GJ/Chronicle/TowerBattle/XXL (18601~18610, 18901~18906, 19801~19805)
        player_state.mutate_player(self.uid, lambda st: player_state.add_item(st, 203001018, 500))
        self.assertEqual(self._call(18601, {"msg": 1})[0][1], 38601)
        self.assertTrue(any(str(x).startswith("2#") for x in self._call(18602, {"type": 2})[0][2]["get_boxs"]))
        self.assertEqual(self._call(18603, {"qi_color": 2, "qi_id": 3})[0][2]["suc"], 1)
        self.assertEqual(self._call(18604, {"msg": 1})[0][2]["qi_color"], 2)
        self.assertEqual(self._call(18605, {"qi_color": 2})[0][2]["suc"], 1)
        self.assertEqual(self._call(18606, {"msg": 1})[0][1], 38606)
        self.assertEqual(self._call(18607, {"teams": [], "type": 1})[0][1], 38607)
        self.assertEqual(self._call(18608, {"zong_id": [], "data_id": [], "dong_id": [1], "team_id": 1})[0][2]["team_id"], 1)
        self.assertEqual(self._call(18609, {"team_id": 1})[0][1], 38609)
        self.assertEqual(self._call(18610, {"msg": 1})[0][1], 38610)

        self.assertEqual(self._call(18901, {"msg": 1})[0][1], 38901)
        self.assertEqual(self._call(18902, {"msg": 1})[0][1], 38902)
        self.assertEqual(self._call(18903, {"msg": 1})[0][1], 38903)
        self.assertEqual(self._call(18904, {"room_id": 1, "runes_id": 5})[0][2]["suc"], 1)
        self.assertEqual(self._call(18905, {"msg": 1})[0][2]["open"], 1)
        self.assertEqual(self._call(18906, {"code": "SHJ_WORLD"})[0][2]["status"], 1)

        self.assertEqual(self._call(19801, {"msg": 1})[0][2]["level_id"], 1)
        self.assertEqual(self._call(19802, {"id": 1})[0][2]["level_id"], 2)
        self.assertIn(1, self._call(19803, {"id": 1})[0][2]["rewards"])
        self.assertEqual(self._call(19804, {"msg": 1})[0][2]["level_id"], 3)
        self.assertEqual(self._call(19805, {"type": 2, "id": 1})[0][2]["id"], 2)

    def test_wave6b_worldsports_worldmap_vein_and_tiandao(self) -> None:
        # 1) World Sports & Cross-server & ShanHai Fight (127xx, 13202/04/05, 185xx)
        self.assertEqual(self._call(12701, {"msg": 1})[0][2]["worldopen"], 1)
        self.assertGreaterEqual(len(self._call(12702, {"msg": 1})[0][2]["worldranks"]), 1)
        self.assertEqual(self._call(12703, {"msg": 1})[0][2]["hasmsg"], 1)
        self.assertEqual(self._call(12704, {"msg": 1})[0][2]["hasmes"], 1)
        self.assertEqual(self._call(12706, {"playerid": "bot_world_1", "num": 5})[0][2]["suc"], 1)
        self.assertGreaterEqual(len(self._call(12705, {"typenum": 1})[0][2]["jimes"]), 2)
        self.assertEqual(self._call(12707, {"msg": 1})[0][2]["hasmes"], 1)
        self.assertEqual(self._call(12710, {"context": "加油必胜"})[0][2]["newmes"], "加油必胜")
        self.assertIn("加油必胜", self._call(12708, {"msg": 1})[0][2]["barrages"])
        self.assertGreaterEqual(len(self._call(12711, {"dvdid": 1001})[0][2]["onehurts"]), 1)
        self.assertEqual(self._call(12712, {"playerid": "bot_world_1"})[0][2]["suc"], 1)

        kf_replay = self._call(13202, {"video_id": "1001", "type": 1})
        self.assertEqual(kf_replay[0][1], 50001)
        self.assertIn(str(kf_replay[0][2]["id"])[:3], ("401", "407"))
        self.assertEqual(self._call(13204, {"type": 1})[0][2]["state"], 1)
        self.assertEqual(self._call(13205, {"sid": 1})[0][2]["server_day"], 15)

        self.assertEqual(self._call(18501, {"id": 1, "type": 1})[0][2]["id"], 1)
        self.assertEqual(self._call(18502, {"id": 1, "team_list": [1, 2], "type": 1})[0][2]["suc"], 1)
        self.assertGreaterEqual(len(self._call(18503, {"type": 1})[0][2]["stage"]), 2)

        # 2) God-Domain World Map (13401..13434)
        self.assertGreaterEqual(len(self._call(13401, {"stage_w": "720", "stage_h": 1280})[0][2]["obj_list"]), 3)
        self.assertGreaterEqual(len(self._call(13402, {"x_point": 12, "y_point": 15, "stage_w": 720, "stage_h": 1280})[0][2]["obj_list"]), 3)
        self.assertEqual(self._call(13403, {"obj_id": 102})[0][2]["has_xuan"], 1)
        wm_fight = self._call(13404, {"obj_id": 102, "type": 1})
        self.assertEqual(wm_fight[0][1], 50001)
        self.assertEqual(str(wm_fight[0][2]["id"])[:3], "401")
        self.assertGreaterEqual(len(self._call(13405, {"msg": 1})[0][2]["history"]), 1)
        self.assertEqual(self._call(13406, {"id": 1, "type": 1})[0][2]["id"], 1)
        guai_pkts = self._call(13407, {"id": 1})
        self.assertEqual(guai_pkts[0][1], 33407)
        self.assertIn(50001, [c for _, c, _ in guai_pkts])
        self.assertEqual(self._call(13408, {"id": 1})[0][1], 33408)
        self.assertEqual(self._call(13409, {"video_id": 13409, "type_num": 1})[0][1], 50001)
        self.assertEqual(self._call(13410, {"item_id": 1})[0][2]["time"], 0)
        self.assertEqual(self._call(13411, {"msg": 1})[0][2]["is_ok"], 1)
        self.assertEqual(self._call(13412, {"doing_type": 2, "obj_id": 101})[0][2]["is_ok"], 1)
        self.assertEqual(self._call(13413, {"msg": 1})[0][2]["has_data"], 1)
        self.assertEqual(self._call(13414, {"boss_id": 103})[0][2]["myrank"], 1)
        self.assertGreaterEqual(len(self._call(13415, {"msg": 1})[0][2]["boss_lists"]), 1)
        self.assertEqual(self._call(13416, {"type_num": 1})[0][2]["type_num"], 1)
        self.assertEqual(self._call(13417, {"cor_x": "20", "cor_y": "25"})[0][2]["suc"], 1)
        self.assertEqual(self._call(13418, {"room_id": 202})[0][2]["suc"], 1)
        self.assertEqual(self._call(13419, {"room_id": 202})[0][2]["room_id"], 202)
        self.assertEqual(self._call(13420, {"type_num": 1, "room_id": 202})[0][2]["type_num"], 1)
        self.assertGreaterEqual(len(self._call(13421, {"type_num": 1})[0][2]["reports"]), 1)
        self.assertEqual(self._call(13422, {"msg": 1})[0][1], 33422)
        self.assertEqual(self._call(13423, {"type_num": 1})[0][2]["box_id"], "1")
        self.assertEqual(self._call(13424, {"type_num": 1})[0][1], 33424)
        self.assertEqual(self._call(13425, {"type_num": 1})[0][2]["suc"], 1)
        self.assertEqual(self._call(13426, {"type_num": 1, "id": 1}), [])
        self.assertEqual(self._call(13427, {"room_id": 202}), [])
        self.assertEqual(self._call(13428, {"house_id": 101, "team_type": 1})[0][1], 33428)
        self.assertEqual(self._call(13429, {"is_send": 0})[0][1], 33429)
        self.assertEqual(self._call(13430, {"is_send": 0})[0][1], 33430)
        self.assertEqual(self._call(13431, {"uid": ["1"]})[0][1], 33431)
        self.assertEqual(self._call(13432, {"world_id": 1, "room_id": "101"})[0][2]["suc"], 1)
        self.assertEqual(self._call(13433, {"uid": ["1"]})[0][1], 33433)
        self.assertEqual(self._call(13434, {"level": 1})[0][2]["x_num"], 20)

        # 3) Vein Exploration (18001..18016) & combat power boost
        combat_before = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self.assertEqual(self._call(18002, {"msg": 1})[0][2]["suc"], 1)
        vein_main = self._call(18001, {"msg": 1})[0][2]
        self.assertEqual(vein_main["isSign"], 1)
        self.assertEqual(vein_main["roles"][0]["modelid"], "60200001")
        self.assertEqual(vein_main["roles"][1]["modelid"], "60200002")
        self.assertEqual(vein_main["roles"][1]["cid"], "12020812")
        self.assertEqual(self._call(18003, {"msg": 1})[0][1], 38003)
        self.assertEqual(self._call(18004, {"type": 1})[0][1], 38003)
        self.assertEqual(self._call(18005, {"msg": 1})[0][1], 38003)
        self.assertEqual(self._call(18006, {"box_id": "1", "type": 1})[0][1], 38003)
        self.assertEqual(self._call(18007, {"area_id": 3, "type": 1})[0][2]["area"], "3")
        combat_after = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self.assertGreater(combat_after, combat_before)
        self.assertEqual(self._call(18008, {"type": 1, "operate": 1})[0][1], 38008)
        self.assertGreater(self._call(18009, {"times": 2})[0][2]["power"], 0)
        self.assertEqual(self._call(18010, {"msg": 1})[0][2]["life_total"], 100000)
        lord_pkts = self._call(18011, {"msg": 1})
        self.assertIn(50001, [c for _, c, _ in lord_pkts])
        lord_fight = [d for _, c, d in lord_pkts if c == 50001][0]
        self.assertEqual(str(lord_fight["id"])[:3], "471")
        self.assertEqual(self._call(18012, {"msg": 1})[0][2]["status"], 1)
        arena_pkts = self._call(18013, {"msg": 1})
        self.assertIn(50001, [c for _, c, _ in arena_pkts])
        arena_fight = [d for _, c, d in arena_pkts if c == 50001][0]
        self.assertEqual(str(arena_fight["id"])[:3], "472")
        self.assertEqual(self._call(18014, {"msg": 1})[0][1], 38012)
        self.assertGreaterEqual(len(self._call(18015, {"type": 1})[0][2]["infos"]), 2)
        self.assertGreaterEqual(len(self._call(18016, {"msg": 1})[0][2]["infos"]), 1)

        # 4) TianDao Hui (19101..19110)
        self.assertEqual(self._call(19102, {"type": 1})[0][2]["suc"], 1)
        self.assertEqual(self._call(19101, {"type": 1})[0][2]["isSign"], 1)
        self.assertEqual(self._call(19103, {"type": 1})[0][1], 39103)
        self.assertEqual(self._call(19104, {"playerid": self.uid})[0][2]["success"], self.uid)
        self.assertEqual(self._call(19105, {"type": 1})[0][2]["rank"], 1)
        self.assertEqual(self._call(19106, {"type": 1})[0][1], 39106)
        self.assertEqual(len(self._call(19107, {"fightId": "td_101"})[0][2]["fightData"]), 9)
        self.assertEqual(self._call(19108, {"dvdid": "td_101"})[0][2]["suc"], 1)
        self.assertGreaterEqual(len(self._call(19109, {"uid": self.uid})[0][2]["infos"]), 2)
        self.assertEqual(self._call(19110, {"type": 1})[0][2]["formId"], "1")

    def test_wave7b_jiujie_and_fszc(self) -> None:
        # 1) Jiujie (14800..14806, 14808..14818 — 18 protocols)
        j0 = self._call(14800, {"msg": 1})[0][2]
        self.assertEqual(j0["saiji"], 1)
        self.assertEqual(len(j0["saiji_date"].split("_")), 4)
        self.assertEqual(self._call(14801, {"msg": 1})[0][1], 34801)
        self.assertEqual(self._call(14802, {"msg": 1, "sidhe_id": "1"})[0][2]["sidhe_id"], 1)
        jm = self._call(14803, {"msg": 1})[0][2]
        self.assertEqual(jm["head"], 60200002)
        self.assertEqual(self._call(14804, {"msg": 1})[0][1], 34804)
        self.assertEqual(self._call(14805, {"duan_small": 1, "duan_big": 1})[0][2]["people"], 16)
        jj_fight = self._call(14806, {"msg": 1})
        self.assertIn(50001, [c for _, c, _ in jj_fight])
        self.assertEqual(str([d for _, c, d in jj_fight if c == 50001][0]["id"])[:3], "407")
        self.assertEqual(self._call(14808, {"msg": 1})[0][1], 34808)
        self.assertEqual(self._call(14809, {"type": 1, "id": 1})[0][1], 34809)
        self.assertEqual(self._call(14811, {"sidhe_id": 1, "uid": self.uid})[0][1], 34811)
        self.assertEqual(self._call(14810, {"msg": 1})[0][2]["is_open"], 1)
        self.assertEqual(self._call(14812, {"type": 2, "sidhe_id": 1})[0][1], 34812)
        jr = self._call(14813, {"msg": 1})[0][2]
        self.assertEqual(jr["record_list"][0]["emydata"]["modelid"], "60200002")
        self.assertEqual(jr["record_list"][0]["emydata"]["cid"], "12020812")
        self.assertEqual(self._call(14814, {"type": 2, "cid": 1})[0][2]["task_list"][0]["value"], "1")
        self.assertEqual(self._call(14815, {"type": 2, "cid": 1})[0][2]["gift_list"][0]["value"], "1")
        rb_init = self._call(14816, {"msg": 0})[0][2]
        self.assertEqual(rb_init["redbag_1"][0]["value"], "")
        rb_res = self._call(14816, {"msg": 1, "redbag_id": "1"})[0][2]
        self.assertEqual(rb_res["redbag_1"][0]["key"], "1")
        self.assertEqual(len(rb_res["redbag_1"][0]["value"].split("_")), 8)
        self.assertEqual(rb_res["redbag_2"][0]["key"], "2")
        self.assertEqual(len(rb_res["redbag_2"][0]["value"].split("_")), 5)
        self.assertGreaterEqual(len(self._call(14817, {"msg": 1})[0][2]["player_list"]), 1)
        qc = self._call(14818, {"player_id": "bot_jiujie_1"})
        self.assertEqual(qc[0][1], 50001)
        self.assertEqual(str(qc[0][2]["id"])[:3], "407")

        # 2) Fszc / Tbfyz / Fst (18101..18106, 18108..18120 — 19 protocols) + power boost
        self.assertEqual(self._call(18101, {"msg": 1})[0][2]["zl_state"], 1)
        self.assertEqual(self._call(18102, {"id_list": ["1_1", "1_2"]})[0][2]["city_list"][0]["head"], "60200001")
        self.assertEqual(self._call(18103, {"id": "1_1", "type": 1})[0][2]["suc"], 1)
        self.assertEqual(self._call(18104, {"type": 1})[0][2]["msg"], 1)
        self.assertEqual(self._call(18105, {"type": 1})[0][2]["buytimes1"], 1)
        self.assertGreaterEqual(len(self._call(18106, {"area": 2})[0][2]["id_list"]), 5)
        self.assertEqual(self._call(18108, {"msg": 1})[0][2]["city_list"][0]["gm"], 1)
        self.assertGreaterEqual(len(self._call(18109, {"msg": 1, "type": 1})[0][2]["reports"]), 1)
        self.assertEqual(self._call(18110, {"player_id": self.uid, "sid": 1})[0][2]["id"], "1_1")
        fv = self._call(18111, {"video_id": 407018111})
        self.assertEqual(fv[0][1], 50001)
        self.assertEqual(str(fv[0][2]["id"])[:3], "407")
        self.assertEqual(self._call(18112, {"id": "1_1"})[0][2]["is_leader"], 1)
        self.assertEqual(self._call(18113, {"msg": 1})[0][2]["fs_close"], 0)
        self.assertEqual(self._call(18114, {"msg": 1})[0][2]["success"], 1)
        self.assertEqual(self._call(18115, {"msg": 1})[0][2]["last_time"], 3600)
        fw = self._call(18116, {"msg": 1})[0][2]
        self.assertEqual(fw["rank_list"][0]["head"], "60200001")
        tb_pkts = self._call(18117, {"pass": 1})
        self.assertIn(50001, [c for _, c, _ in tb_pkts])
        self.assertEqual(str([d for _, c, d in tb_pkts if c == 50001][0]["id"])[:3], "407")
        combat_before = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self.assertEqual(self._call(18118, {"type": 2})[0][2]["xianzhi_lv"], 2)
        self.assertEqual(self._call(18119, {"type": 1})[0][2]["xianzhi_lv"], 2)
        self.assertEqual(self._call(18120, {"type": 1})[0][2]["suc"], 1)
        combat_after = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self.assertGreater(combat_after, combat_before)

    def test_round8_tiandibang_silhouette_and_social_mail_rank_polish(self) -> None:
        from handlers import mail_welfare_handlers, pvp_handlers

        extra_h: dict[int, Any] = {}
        pvp_handlers.register(extra_h)
        mail_welfare_handlers.register(extra_h)

        def call_extra(req_id: int, data: dict[str, Any] | None = None) -> list[tuple[str, int, dict[str, Any]]]:
            pkts = extra_h[req_id](self.sess, proto_schema.encode_by_id(req_id, data or {}))
            return [(k, mid, proto_schema.decode_by_id(mid, body)) for k, mid, body in pkts]

        # 1) 天地榜 (11901..11908): top-3 playid length >= 11 so no imgNull silhouette + distinct visualizeConfig modelids
        import config_loader
        vis_cfg = config_loader.get_table("visualizeConfig") or {}
        sp_info = call_extra(11901, {"msg": 1})[0][2]
        self.assertGreaterEqual(len(sp_info["splayers"]), 3)
        for opp in sp_info["splayers"]:
            self.assertGreaterEqual(len(opp["playid"]), 11)
            self.assertTrue(str(opp["cid"]).startswith("6000"))

        ranks_res = call_extra(11902, {"msg": 1})[0][2]
        top3 = ranks_res["ranks"][:3]
        self.assertEqual(len(top3), 3)
        for entry in top3:
            self.assertGreaterEqual(len(entry["playid"]), 11)
            self.assertIn(entry["modelid"], vis_cfg)
        self.assertGreaterEqual(len({e["modelid"] for e in top3}), 2)

        love_res = call_extra(11903, {"playid": top3[0]["playid"]})
        love_ids = [mid for _, mid, _ in love_res]
        self.assertIn(31903, love_ids)
        if 50006 in love_ids:
            self.assertLess(love_ids.index(50006), love_ids.index(31903))
        love_data = [d for _, mid, d in love_res if mid == 31903][0]["playerdata"]
        self.assertEqual(love_data["state"], 1)
        self.assertTrue(str(love_data["cid"]).startswith("6000"))

        chal_res = call_extra(11907, {"counts": 1, "playid": sp_info["splayers"][0]["playid"]})
        chal_ids = [mid for _, mid, _ in chal_res]
        self.assertIn(50001, chal_ids)
        self.assertIn(31901, chal_ids)
        self.assertIn(31902, chal_ids)

        # 2) 世界赛事 (12702) & 天榜 (21302 -> 41302) 均有 3 名榜单位，避免剪影
        ws_ranks = self._call(12702, {"msg": 1})[0][2]["worldranks"]
        self.assertGreaterEqual(len(ws_ranks), 3)
        for wr in ws_ranks[:3]:
            self.assertIn(wr["modelid"], vis_cfg)
        nw_ranks = self._call(21302, {"msg": 1})[0][2]["worldranks"]
        self.assertGreaterEqual(len(nw_ranks), 3)
        for wr in nw_ranks[:3]:
            self.assertIn(wr["modelid"], vis_cfg)

        # 3) 排行榜 (11701, 11707, 11708) & 日常同步顺序
        rl = self._call(11701, {"type": 5, "force": 0})[0][2]["rank_list"]
        self.assertGreaterEqual(len(rl), 5)
        self.assertIn(rl[0]["model_id"], vis_cfg)
        self.assertTrue(rl[0]["head"].startswith("6000"))
        self.assertGreaterEqual(len(self._call(11707, {"type": 1})[0][2]["ranks"]), 1)
        self.assertGreaterEqual(len(self._call(11708, {"type": 1})[0][2]["ranks"]), 1)

        # 4) 宗族捐献 & Boss 推进日常任务 8/9 且推送 31804/31813/50006
        self._call(11802, {"guildname": "测试宗", "intype": 1, "demand": 1, "declaration": "hi"})
        don_pkts = self._call(11816, {"juanid": "1"})
        don_ids = [mid for _, mid, _ in don_pkts]
        self.assertEqual(don_ids[0], 31816)
        self.assertIn(31804, don_ids)
        self.assertIn(31813, don_ids)
        self.assertIn(50006, don_ids)
        self._call(11823, {"fubenid": "1", "type": 1})
        daily_pro = {e["key"]: e["value"] for e in self._call(12501, {"msg": 1})[0][2]["pro_list"]}
        self.assertGreaterEqual(daily_pro.get("9", 0), 1)
        self.assertGreaterEqual(daily_pro.get("8", 0), 1)

        # 5) 邮件一键领取 (10803): 50006/50002 先同步，后 30803 响应并推送刷新 30801
        mail_pkts = call_extra(10803, {"msg": 1, "type": 0})
        mail_ids = [mid for _, mid, _ in mail_pkts]
        self.assertIn(30803, mail_ids)
        self.assertIn(30801, mail_ids)
        if 50006 in mail_ids:
            self.assertLess(mail_ids.index(50006), mail_ids.index(30803))

    def test_round9_stateless_upgrades_and_social_persistence(self) -> None:
        from handlers import pvp_handlers

        extra_h: dict[int, Any] = {}
        pvp_handlers.register(extra_h)

        def call_extra(req_id: int, data: dict[str, Any] | None = None) -> list[tuple[str, int, dict[str, Any]]]:
            pkts = extra_h[req_id](self.sess, proto_schema.encode_by_id(req_id, data or {}))
            return [(k, mid, proto_schema.decode_by_id(mid, body)) for k, mid, body in pkts]

        # 1) pvp_handlers upgraded handlers: 10404, 17912, 19507, 17306
        p10404 = call_extra(10404, {"type": 1, "index": 1, "cid": "12010101"})
        self.assertIn(30404, [mid for _, mid, _ in p10404])
        self.assertIn("1_1_12010101", (player_state.load_player(self.uid).get("teams") or {}).get("awards_claimed", []))
        r17912 = call_extra(17912, {"msg": 1})[0][2]
        self.assertGreaterEqual(r17912["addition"], 0)
        self.assertIn("本地道君", str(call_extra(19507, {"type": 1})[0][2]["infos"]))
        self.assertEqual(call_extra(17306, {"msg": 1})[0][1], 37306)

        # 2) task_rank_handlers: 11705 reads real partner ranks
        r11705 = self._call(11705, {"type": 1, "num": 1, "force": 0})[0][2]
        self.assertGreaterEqual(len(r11705["ranks"]), 1)

        # 3) guild_social_handlers: 118xx, 113xx, 115xx persistence & awards
        self._call(11802, {"guildname": "长生宗", "intype": 1, "demand": 1, "declaration": "dao"})
        self._call(11809, {"dotype": 1, "shenqiid": "1"})
        self.assertEqual(self._call(11810, {"dotype": 1, "playerid": "100001"})[0][2]["suc"], 1)
        self.assertIn(31831, [mid for _, mid, _ in self._call(11831, {"playerid": "100001"})])
        self.assertEqual(self._call(11834, {"msg": 1})[0][2]["is_open"], 1)

        self._call(11306, {"type_num": 1, "player_id": "bot_1"})
        self.assertIn("star_1", self._call(11305, {"type_num": 1})[0][2]["datas"])
        self.assertEqual(self._call(11307, {"type_num": 1})[0][1], 31307)
        rb_info = self._call(11310, {"type": 1})[0][2]
        self.assertGreaterEqual(len(rb_info["redbag"]), 1)
        rb_id = rb_info["redbag"][0]["key"]
        rb_get = self._call(11311, {"id": rb_id, "is_look": 0})
        self.assertIn(31311, [mid for _, mid, _ in rb_get])
        self.assertIn(self._call(11312, {"msg": 1})[0][2]["red_dot"], (0, 1))
        self._call(11314, {"type": 1, "player_id": "100001", "time": 0, "cid": 12010101, "server": 1})
        self.assertEqual(self._call(11316, {"msg": 1})[0][1], 31316)
        # 11317 type=1 is read-only preview (no 50006); type=2 claims gift "1" with pool_id=1 and grants 50006
        g_prev = self._call(11317, {"type": 1, "cid": "1"})
        self.assertEqual(g_prev[0][2]["state"], 0)
        self.assertNotIn(50006, [mid for _, mid, _ in g_prev])
        g_claim = self._call(11317, {"type": 2, "cid": "1"})
        self.assertEqual(g_claim[0][2]["pool_id"], 1)
        self.assertEqual(g_claim[0][2]["state"], 1)
        self.assertIn(50006, [mid for _, mid, _ in g_claim])
        self.assertIn("1", (player_state.load_player(self.uid).get("chat") or {}).get("item_gifts_claimed", []))

        self._call(11517, {"type": 1, "ext": "feedback_ok"})
        self.assertEqual(self._call(11518, {"msg": 1, "type": 1, "app_id": "wx1"})[0][1], 31518)
        star_res = self._call(11528, {"type": 1, "cid": "101"})[0][2]
        self.assertEqual(star_res["info"]["key"], "101")
        self.assertEqual(self._call(11561, {"msg": 1})[0][1], 31561)
        self.assertIn(31562, [mid for _, mid, _ in self._call(11562, {"type": 2, "channel": 1})])
        self.assertEqual(self._call(11563, {"msg": 2})[0][1], 31563)

        # 4) world_init_handlers Part 1 & Part 2 persistence
        self._call(12404, {"unlocktype": 1, "taskid": "2", "jiaid": "1", "shiid": ""})
        self._call(17227, {"uid_list": ["stone_1"], "type": 1})
        self.assertEqual(self._call(17225, {"sq_id": 1})[0][2]["sq_id"], 1)
        self.assertEqual(self._call(17230, {"msg": 1})[0][2]["tian_num"], "1")
        self._call(16404, {"type": 1, "cid": 60100002})
        self.assertEqual(self._call(16405, {"msg": 1})[0][2]["skin_list"], "")

        for pid, payload in [
            (11113, {"msg": 1}), (11122, {"msg": 1}), (11123, {"id": 1, "main_id": 1}),
            (11127, {"type": 1}), (11133, {"msg": 1}), (11146, {"msg": 1}), (11149, {"msg": 1}),
            (12301, {"videotype": 1}), (13203, {"type": 1}), (13309, {"house_id": 1}),
            (14604, {"msg": 1}), (14616, {"type": 1, "cid": 2}),
        ]:
            self.assertGreaterEqual(len(self._call(pid, payload)), 1)
        act_time_val = self._call(11113, {"msg": 1})[0][2]["infos"][0]["value"]
        for seg in act_time_val.split("_"):
            self.assertIn(seg.split("#")[0], {"0", "1", "2", "3"})

        self._call(14510, {"type": 1, "cuid": "p1", "uid": "lq1"})
        self._call(15209, {"msg": 1})
        ft_up = self._call(15402, {"msg": 1})[0][2]
        self.assertGreaterEqual(ft_up["exp"], 20)
        tj_res = self._call(15403, {"cid": 29400001})[0][2]
        self.assertIn(29400001, tj_res["fish_list"])
        self.assertIn(29400001, self._call(15401, {"playerid": "100001"})[0][2]["fish_list"])

        st_res = self._call(16002, {"change_team": "c1", "team": "1_2", "type": 2})[0][2]
        self.assertEqual(st_res["team"], "1_2")
        self.assertEqual(self._call(17903, {"msg": 1})[0][2]["score"], 1000)
        self.assertEqual(self._call(17915, {"msg": 1})[0][1], 37915)

        for pid, payload in [
            (18402, {"msg": 1, "build_id": 1}), (18407, {"type": 1}), (18409, {"season": 1, "type": 0}),
            (18411, {"type": 1, "player_id": "p_x"}), (18417, {"msg": 1}), (18418, {"msg": 1}),
            (18420, {"msg": 1}), (18421, {"msg": 1}), (21301, {"msg": 1}), (16609, {"land": 1}),
            (18610, {"msg": 1}), (18903, {"msg": 1}), (18905, {"msg": 1}), (19605, {"id": 1}),
            (12701, {"msg": 1}), (13410, {"item_id": 1}), (13411, {"msg": 1}), (13416, {"type_num": 1}),
            (13431, {"uid": ["1"]}), (13433, {"uid": ["1"]}), (18008, {"type": 1, "operate": 2, "team_id": "t9"}),
            (18016, {"msg": 1}), (14817, {"msg": 1}), (18110, {"player_id": "p2", "sid": 3}), (18113, {"msg": 1}),
        ]:
            self.assertGreaterEqual(len(self._call(pid, payload)), 1)

        fs_get = self._call(18810, {"award_key": "101"})
        self.assertIn(50006, [mid for _, mid, _ in fs_get])
        fs_list = {kv["key"]: kv["value"] for kv in self._call(18809, {"msg": 1})[0][2]["infos"]}
        self.assertEqual(fs_list.get("1"), "101#2#1_102#1#1")

    def test_round10_c2s_params_and_secondary_windows(self) -> None:
        from handlers import pvp_handlers

        extra_h: dict[int, Any] = {}
        pvp_handlers.register(extra_h)

        def call_extra(req_id: int, data: dict[str, Any] | None = None) -> list[tuple[str, int, dict[str, Any]]]:
            pkts = extra_h[req_id](self.sess, proto_schema.encode_by_id(req_id, data or {}))
            return [(k, mid, proto_schema.decode_by_id(mid, body)) for k, mid, body in pkts]

        # 1) guild_social_handlers (7 handlers + 11851 ranks)
        self._call(11802, {"guildname": "太虚宗", "intype": 1, "demand": 1, "declaration": "dao"})
        r11806 = self._call(11806, {"msg": 1, "force": 1})[0][2]
        self.assertGreaterEqual(len(r11806["familys"]), 1)
        self._call(11842, {"type": 2})
        t11849_seg = self._call(11849, {"type": 2})[0][2]["infos"].split("_")[0].split("#")
        self.assertEqual(len(t11849_seg), 5)
        self.assertEqual(t11849_seg[3], "-1")
        self.assertEqual(t11849_seg[4], "1")
        self.assertGreaterEqual(len(self._call(11851, {"chapter": 1, "boss": 1})[0][2]["ranks"]), 1)
        self.assertGreaterEqual(len(self._call(11307, {"type_num": 2})[0][2]["names"]), 1)
        r11518 = self._call(11518, {"msg": 1, "type": 2, "app_id": "wx_test"})[0][2]
        self.assertEqual(r11518["channel"], "wx_test")
        self.assertEqual(r11518["vip_type"], 2)
        dy_pkts = self._call(11562, {"type": 2, "channel": 9})
        self.assertIn(50006, [mid for _, mid, _ in dy_pkts])
        self.assertEqual(self._call(11562, {"type": 1, "channel": 9})[0][2]["state"], 1)
        self.assertEqual(self._call(11807, {"outype": 2})[0][2]["suc"], 1)
        self.assertEqual(player_state.load_player(self.uid)["guild"]["last_outype"], 2)

        # 2) pvp_handlers (4 handlers + 17901 infos)
        r19505 = call_extra(19505, {"type": 2})[0][2]
        self.assertEqual(r19505["times"], ["2"])
        self.assertIn("#120", call_extra(19506, {"times": 2})[0][2]["infos"])
        self.assertGreaterEqual(len(call_extra(19701, {"type": 2})[0][2]["team_info"]), 1)
        self.assertEqual(call_extra(14410, {"type": 2})[0][2]["formid"], 2)
        bp = call_extra(17901, {"type": 1})[0][2]["vo_list"]
        self.assertGreaterEqual(len(bp), 1)
        self.assertGreaterEqual(len(bp[0]["infos"]), 1)

        # 3) world_init_handlers (10 handlers + 13306/13307 lineup)
        self.assertIn("level", self._call(17101, {"type": 2})[0][2])
        self._call(17104, {"type": 1, "skin_id": 1})
        self.assertGreaterEqual(len(self._call(17103, {"type": 2})[0][2]["skin_list"]), 1)
        self.assertEqual(self._call(17117, {"type": 2})[0][2]["type"], 2)
        self.assertEqual(self._call(11126, {"type": 2, "infos": "7#1_8#1"})[0][2]["infos"], "7#1_8#1")
        self.assertEqual(self._call(11127, {"type": 1})[0][2]["type"], 1)
        r13306 = self._call(13306, {"house_id": 2, "type": 3, "place_id": "pl_1"})[0][2]
        self.assertEqual(r13306["team"], 3)
        self.assertEqual(r13306["ext_data"], "pl_1")
        self.assertGreaterEqual(len(r13306["lineup"]), 1)
        r13307 = self._call(13307, {"house_id": "2", "team_type": 2})[0][2]
        self.assertGreaterEqual(len(r13307["lineup"]), 1)
        self.assertIn("赛程说明", self._call(18407, {"type": 2})[0][2]["info"])
        self.assertEqual(self._call(16609, {"land": 2})[0][2]["maps"], [4, 5, 6])
        r20902 = self._call(20902, {"type": 2})
        self.assertIn(50006, [mid for _, mid, _ in r20902])

    def test_round11_guild_welfare_codes_and_guessing_guards(self) -> None:
        # 1) Guild full building loop: hall announcement + skill power + boss multi-round + attempt guard + redbag cap & grab
        self._call(11802, {"guildname": "凌霄宗", "intype": 1, "demand": 1, "declaration": "init"})
        hall_pkts = self._call(11805, {"typenum": 1, "decstr": "新宗规", "jointype": 0, "joinlevel": 1})
        self.assertEqual([mid for _, mid, _ in hall_pkts], [31805, 31804])

        self._call(11816, {"juanid": "2"})
        p_before = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        sk_pkts = self._call(11818, {"skillid": "attribute_1", "skilltype": "1"})
        self.assertIn(50004, [mid for _, mid, _ in sk_pkts])
        self.assertGreater(int(player_state.load_player(self.uid)["teams"]["1"]["combat"]), p_before)

        b1 = self._call(11823, {"fubenid": "1", "type": 1})
        self.assertIn(50001, [mid for _, mid, _ in b1])
        hurt1 = int(player_state.load_player(self.uid)["guild"]["old_hurt"])
        b2 = self._call(11823, {"fubenid": "1", "type": 1})
        self.assertIn(50001, [mid for _, mid, _ in b2])
        hurt2 = int(player_state.load_player(self.uid)["guild"]["old_hurt"])
        self.assertGreater(hurt2, hurt1)
        b3 = self._call(11823, {"fubenid": "1", "type": 1})
        self.assertEqual([mid for _, mid, _ in b3], [31823])
        self.assertEqual(b3[0][2]["freenum"], 0)

        rb_send = self._call(11825, {"redid": "1"})
        self.assertEqual(rb_send[0][2]["suc"], 1)
        rb_look = self._call(11826, {"msg": 1})[0][2]["redbags"]
        self.assertGreaterEqual(len(rb_look), 1)
        rb_grab1 = self._call(11827, {"redid": rb_look[-1]["redbagid"]})
        self.assertEqual(rb_grab1[0][2]["suc"], 1)
        self.assertEqual(self._call(11827, {"redid": rb_look[-1]["redbagid"]})[0][2]["suc"], 0)

        # Daily redbag limit guard (tier 3 sendout_day=10)
        def _cap_rb(st: dict[str, Any]) -> None:
            st.setdefault("guild", {}).setdefault("redbags_bought", {})["3"] = 10

        player_state.mutate_player(self.uid, _cap_rb)
        rb_capped = self._call(11825, {"redid": "3"})
        self.assertEqual(rb_capped[0][2]["suc"], 0)
        self.assertNotIn(50006, [mid for _, mid, _ in rb_capped])

        # 2) Welfare/Seven-day/Sign-in duplicate claim guards & exchange code validation
        sign1 = self._call(11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}], "main_id": 990000})
        self.assertEqual(sign1[0][2]["success"], 1)
        self.assertIn(50006, [mid for _, mid, _ in sign1])
        sign2 = self._call(11103, {"id": 9900101, "infos": [{"key": "signin", "value": "1"}], "main_id": 990000})
        self.assertEqual(sign2[0][2]["success"], 0)
        self.assertNotIn(50006, [mid for _, mid, _ in sign2])

        s7_1 = self._call(11103, {"id": 9000004, "infos": [{"key": "signin", "value": "1"}], "main_id": 900000})
        self.assertEqual(s7_1[0][2]["success"], 1)
        s7_2 = self._call(11103, {"id": 9000004, "infos": [{"key": "signin", "value": "1"}], "main_id": 900000})
        self.assertEqual(s7_2[0][2]["success"], 0)

        self.assertEqual(self._call(11507, {"gift_code": "INVALID_CODE_999"})[0][2]["success"], 0)
        self.assertEqual(self._call(11507, {"gift_code": "SHJ666"})[0][2]["success"], 1)
        self.assertEqual(self._call(11507, {"gift_code": "SHJ666"})[0][2]["success"], 0)

        # 3) Cross-server betting & Jiujie guessing persistence
        jade_before = int(player_state.load_player(self.uid)["currencies"].get("200000003", 0))
        bet_ok = self._call(12706, {"playerid": "bot_world_1", "num": 10})
        self.assertEqual(bet_ok[0][2]["suc"], 1)
        self.assertIn(50002, [mid for _, mid, _ in bet_ok])
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"].get("200000003", 0)), jade_before - 10)
        bet_fail = self._call(12706, {"playerid": "bot_world_1", "num": 999999999})
        self.assertEqual(bet_fail[0][2]["suc"], 0)

        self._call(14811, {"sidhe_id": 2, "uid": "bot_jiujie_1"})
        gmap = {kv["key"]: kv["value"] for kv in self._call(14810, {"msg": 1})[0][2]["guess_list"]}
        self.assertEqual(gmap.get("2"), "1")

        # 4) Dongtian secondary windows: Domain 13203 & Turntable 9000001 (11102/11103)
        dom_infos = self._call(13203, {"type": 1})[0][2]["infos"]
        self.assertGreaterEqual(len(dom_infos), 1)
        self.assertTrue(dom_infos[0]["key"].isdigit())
        self.assertIn("_", dom_infos[0]["value"])

        tt_info = {kv["key"]: kv["value"] for kv in self._call(11102, {"id": 9000001, "main_id": 900000, "params": "1"})[0][2]["infos"]}
        self.assertEqual(tt_info.get("type"), "1")
        self.assertEqual(len(tt_info.get("awardsList", "").split("_")), 8)
        self.assertIn("#", tt_info.get("scheduleList", ""))
        tt_ref = {kv["key"]: kv["value"] for kv in self._call(11103, {"id": 9000001, "main_id": 900000, "infos": [{"key": "refresh", "value": "1"}]})[0][2]["infos"]}
        self.assertEqual(tt_ref.get("refreshNum"), "0")
        # Grant 203000004 token and spin once
        def _give_star_token(st: dict[str, Any]) -> None:
            player_state.add_item(st, 203000004, 5)

        player_state.mutate_player(self.uid, _give_star_token)
        tt_roll = self._call(11103, {"id": 9000001, "main_id": 900000, "infos": [{"key": "roll", "value": "1#1"}]})
        self.assertEqual(tt_roll[0][2]["success"], 1)
        self.assertIn(50006, [mid for _, mid, _ in tt_roll])
        tt_roll_map = {kv["key"]: kv["value"] for kv in tt_roll[0][2]["infos"]}
        self.assertEqual(tt_roll_map.get("curRaffleVal"), "10")

    def test_round12_farm_fish_chat_guild_pvp_placeholders(self) -> None:
        from handlers import pvp_handlers

        extra_h: dict[int, Any] = {}
        pvp_handlers.register(extra_h)

        def call_extra(req_id: int, data: dict[str, Any] | None = None) -> list[tuple[str, int, dict[str, Any]]]:
            pkts = extra_h[req_id](self.sess, proto_schema.encode_by_id(req_id, data or {}))
            return [(k, mid, proto_schema.decode_by_id(mid, body)) for k, mid, body in pkts]

        # 1) pvp_handlers: tou_lists & form_info populated
        r11902 = call_extra(11902, {"msg": 1})[0][2]["ranks"]
        self.assertGreaterEqual(len(r11902[0]["tou_lists"]), 1)
        r11903 = call_extra(11903, {"playerid": r11902[0]["playid"]})[0][2]["playerdata"]
        self.assertGreaterEqual(len(r11903["tou_lists"]), 1)
        r17905 = call_extra(17905, {"msg": 1})[0][2]["glory_list"]
        self.assertGreaterEqual(len(r17905[0]["form_info"]), 1)
        r17906 = call_extra(17906, {"msg": 1})[0][2]
        self.assertGreaterEqual(len(r17906["form_info"]), 1)
        self.assertGreaterEqual(len(r17906["form_info_2"]), 1)
        self.assertGreaterEqual(len(r17906["form_info_3"]), 1)

        # 2) guild_social_handlers: chat private/emoji/cross, boss likes, redbag ranks
        self._call(11302, {"player_id": "bot_friend_1"})
        p_chat = self._call(11303, {"type": 4, "content": "#01#你好道友", "to_player_id": "bot_friend_1"})[0][2]["infos"]
        self.assertTrue(len(p_chat["to_role_name"]) > 0)
        hist4 = self._call(11301, {"msg": 4})[0][2]["chats"]
        self.assertTrue(any("#01#" in c["content"] for c in hist4))
        self._call(11303, {"type": 6, "content": "跨服问候#02#"})
        hist6 = self._call(11301, {"msg": 6})[0][2]["chats"]
        self.assertTrue(any("跨服问候" in c["content"] for c in hist6))

        self._call(11802, {"guildname": "云梦宗", "intype": 1, "demand": 1, "declaration": "hi"})
        self._call(11823, {"fubenid": "1", "type": 1})
        my_pid = str(player_state.load_player(self.uid)["role"]["player_id"])
        self._call(11831, {"playerid": my_pid})
        r11821 = self._call(11821, {"fubenid": "1"})[0][2]
        self.assertIn(my_pid, r11821["playerlove"])
        self.assertIn(my_pid, self._call(11851, {"chapter": 1, "boss": 1})[0][2]["playerlove"])
        rb_ranks = self._call(11828, {"msg": 1})[0][2]["ranks"]
        self.assertGreaterEqual(len(rb_ranks[0]["redconfigids"]), 1)

        # 3) world_init_handlers: farm empty-harvest guard, titlename, fish tank 35405 + zan, 18001 tou_lists, 18116 relations
        empty_harv = self._call(14602, {"type": 2, "land_list": "3", "playerid": "100001", "seed_id": "1"})
        self.assertNotIn(50006, [mid for _, mid, _ in empty_harv])
        self._call(14602, {"type": 1, "land_list": "3", "playerid": "100001", "seed_id": "1"})
        real_harv = self._call(14602, {"type": 2, "land_list": "3", "playerid": "100001", "seed_id": "1"})
        self.assertIn(50006, [mid for _, mid, _ in real_harv])
        farm_ranks = self._call(14613, {"type": 1})[0][2]["farm_ranks"]
        self.assertTrue(len(farm_ranks[0]["titlename"]) > 0)

        ft_chg = self._call(15404, {"type": 1, "cid": 3008})
        self.assertIn(35405, [mid for _, mid, _ in ft_chg])
        ft_zan = self._call(15401, {"playerid": my_pid, "type": 2})[0][2]
        self.assertEqual(ft_zan["is_zan"], 1)
        self.assertGreaterEqual(ft_zan["zan"], 1)

        vein_roles = self._call(18001, {"msg": 1})[0][2]["roles"]
        self.assertGreaterEqual(len(vein_roles[0]["tou_lists"]), 1)
        fswf_ranks = self._call(18116, {"msg": 1})[0][2]["rank_list"]
        self.assertEqual(fswf_ranks[0]["relations"], "1")

    def test_round13_chat_head5_appearance_farm_xianlv_and_kf3v3(self) -> None:
        from handlers import pvp_handlers

        extra_h: dict[int, Any] = {}
        pvp_handlers.register(extra_h)

        def call_extra(req_id: int, data: dict[str, Any] | None = None) -> list[tuple[str, int, dict[str, Any]]]:
            pkts = extra_h[req_id](self.sess, proto_schema.encode_by_id(req_id, data or {}))
            return [(k, mid, proto_schema.decode_by_id(mid, body)) for k, mid, body in pkts]

        # 1) Personal appearance (11504/11505/11510/11520) + 5-segment chat head
        bad_set = self._call(11505, {"type": 1, "uid": "invalid_head"})
        self.assertEqual(bad_set[0][2]["success"], 0)
        h1 = {kv["key"]: kv["value"] for kv in self._call(11504, {"type": 1})[0][2]["head_list"]}
        self.assertIn("60000003", h1)
        self.assertIn(h1["60000003"], ("1", "2"))
        h2 = {kv["key"]: kv["value"] for kv in self._call(11504, {"type": 2})[0][2]["head_list"]}
        self.assertEqual(h2["60100001"], "2#0#0")
        ok_vis = self._call(11505, {"type": 3, "uid": "60200002"})
        self.assertEqual(ok_vis[0][2]["success"], 1)
        h3 = {kv["key"]: kv["value"] for kv in self._call(11504, {"type": 3})[0][2]["head_list"]}
        self.assertTrue(h3["60200002"].startswith("2#-1#0"))
        ok_title = self._call(11505, {"type": 4, "uid": "60300001"})
        self.assertEqual(ok_title[0][2]["success"], 1)
        h4 = {kv["key"]: kv["value"] for kv in self._call(11504, {"type": 4})[0][2]["head_list"]}
        self.assertTrue(h4["60300001"].startswith("2#-1#0"))
        ok_say = self._call(11505, {"type": 5, "uid": "60400002"})
        self.assertEqual(ok_say[0][2]["success"], 1)
        self.assertIn(50002, [mid for _, mid, _ in ok_say])
        h5 = {kv["key"]: kv["value"] for kv in self._call(11504, {"type": 5})[0][2]["head_list"]}
        self.assertTrue(h5["60400002"].startswith("2#-1#0"))

        bg_ok = self._call(11520, {"type": "60500003"})
        self.assertEqual(bg_ok[0][2]["suc"], 1)
        self.assertIn(50002, [mid for _, mid, _ in bg_ok])
        self.assertEqual(self._call(11520, {"type": "invalid_bg"})[0][2]["suc"], 0)

        p11510_bad = self._call(11510, {"uid": "100001", "card_uid": "non_existent_999"})[0][2]
        self.assertEqual(p11510_bad["combat"], 0)
        self.assertGreater(self._call(11510, {"uid": "100001", "card_uid": ""})[0][2]["combat"], 0)

        # Seed a legacy 2-part chat item and also send a fresh message -> both output 5-segment head
        def _seed_legacy_chat(st: dict[str, Any]) -> None:
            st.setdefault("chat", {}).setdefault("world", []).append({"player_id": "100002", "name": "系统", "head": 60001312, "head_frame": 60100001, "content": "legacy", "time": 1})

        player_state.mutate_player(self.uid, _seed_legacy_chat)
        sent = self._call(11303, {"type": 1, "content": "气泡测试"})[0][2]["infos"]
        parts = sent["head"].split("_")
        self.assertEqual(len(parts), 5)
        self.assertEqual(parts[3], "0")
        self.assertEqual(parts[4], "60400002")
        hist = self._call(11301, {"msg": 1})[0][2]["chats"]
        self.assertTrue(all(len(c["head"].split("_")) == 5 for c in hist))

        # Guild 11803 -> 11801 homeids populated
        self._call(11803, {"homeid": "1001"})
        self.assertIn("1001", self._call(11801, {"msg": 1})[0][2]["homeids"])

        # 2) Farm 14602 full 5-op cycle (plant # format, care event, harvest type=3, steal type=4, uproot type=5)
        self._call(14602, {"type": 1, "land_list": "1#2", "playerid": "100001", "seed_id": "2#3"})
        def _add_bug_event(st: dict[str, Any]) -> None:
            st["farm"]["lands"][0]["event_id"] = "1"

        player_state.mutate_player(self.uid, _add_bug_event)
        care_res = self._call(14602, {"type": 2, "land_list": "1", "playerid": "100001"})
        self.assertIn(50006, [mid for _, mid, _ in care_res])
        self.assertEqual(care_res[0][2]["land_list"][0]["event_list"], "")

        steal_res = self._call(14602, {"type": 4, "land_list": "2", "playerid": "npc_900001"})
        self.assertIn(50006, [mid for _, mid, _ in steal_res])
        self.assertEqual(steal_res[0][2]["stealing_num"], 4)

        harv_res = self._call(14602, {"type": 3, "land_list": "1", "playerid": "100001"})
        self.assertIn(50006, [mid for _, mid, _ in harv_res])
        self.assertEqual(harv_res[0][2]["land_list"][0]["seed_id"], 0)

        uproot_res = self._call(14602, {"type": 5, "land_list": "2", "playerid": "100001"})
        self.assertNotIn(50006, [mid for _, mid, _ in uproot_res])
        self.assertEqual(uproot_res[0][2]["land_list"][1]["seed_id"], 0)

        # 3) XianLv 17104 equip skin + 17101 sync, and ShanHai GJ 18608 -> 18609/18610
        self._call(17104, {"type": 3, "skin_id": 2})
        self.assertEqual(self._call(17101, {"type": 1})[0][2]["skin_id"], "2")
        self._call(18608, {"team_id": 2, "dong_id": [3]})
        self.assertEqual(self._call(18609, {"team_id": 2})[0][2]["dongs"], "3")
        self.assertEqual(self._call(18610, {"msg": 1})[0][2]["teams_state"], "2#1")

        # 4) Cross-server 3v3 (151xx) eligibility & duplicate award guards + 10/10 attempt guard
        self.assertEqual(call_extra(15114, {"key_str": "10"})[0][2]["suc"], 0)
        call_extra(15112, {"team_id": 2001, "is_tiao": 1})
        self.assertEqual(call_extra(15114, {"key_str": "1"})[0][2]["suc"], 1)
        self.assertEqual(call_extra(15114, {"key_str": "1"})[0][2]["suc"], 0)
        def _exhaust_3v3(st: dict[str, Any]) -> None:
            st.setdefault("kf3v3", {})["challge_count"] = 10

        player_state.mutate_player(self.uid, _exhaust_3v3)
        self.assertEqual(call_extra(15112, {"team_id": 2001, "is_tiao": 1})[0][2]["suc"], 0)

    def test_round14_frame_permanent_and_countdown_seconds(self) -> None:
        from handlers import pvp_handlers

        extra: dict[int, Any] = {}
        pvp_handlers.register(extra)

        def call_extra(mid: int, payload: dict[str, Any] | None = None) -> list[tuple[str, int, dict[str, Any]]]:
            raw = proto_schema.encode_by_id(mid, payload or {}) if payload is not None else b""
            out: list[tuple[str, int, dict[str, Any]]] = []
            for kind, rmid, rbytes in extra[mid](self.sess, raw):
                out.append((kind, rmid, proto_schema.decode_by_id(rmid, rbytes)))
            return out

        # 1) Avatar frame (11504 type=2) uses state#0#0 so PersonalFrameItem renders "永久" instead of "-1天-1小时"
        frames = self._call(11504, {"type": 2})[0][2]["head_list"]
        self.assertTrue(frames)
        self.assertTrue(all(item["value"].endswith("#0#0") for item in frames))

        # 2) KF3V3 (15101) & BaHuang (18201) countdowns must be remaining seconds (never Unix timestamps ~1.7e9)
        kf_init = call_extra(15101, {"type": 1})[0][2]
        self.assertEqual(kf_init["op_act_time"], 0)
        self.assertEqual(kf_init["op_challge_time"], 0)
        self.assertLessEqual(kf_init["end_act_time"], 86400 * 7)

        bh_init = call_extra(18201, {})[0][2]
        self.assertEqual(bh_init["opentime"], 0)
        self.assertLessEqual(bh_init["endtimer"], 86400)
        self.assertLessEqual(bh_init["endtime"], 86400)

        # 3) NewWorldSports (21301 -> 41301) & WorldSports (12701 -> 32701) startime <= 46800
        nw = self._call(21301, {"type": 1})[0][2]
        self.assertEqual(nw["startime"], 0)
        ws = self._call(12701, {"msg": 1})[0][2]
        self.assertEqual(ws["startime"], 0)

        # 4) Guild Boss / Tower bufftimer, Motorcade team_time, HouseWork/Detect timer are remaining seconds <= 3600
        buff_res = self._call(11829, {})[0][2]
        self.assertGreater(buff_res["bufftimer"], 0)
        self.assertLessEqual(buff_res["bufftimer"], 3600)
        fboss = self._call(11820, {"msg": 1})[0][2]
        self.assertLessEqual(fboss["bufftimer"], 3600)
        tbuff = self._call(11852, {"type": 1})[0][2]
        self.assertLessEqual(tbuff["bufftimer"], 3600)
        tboss = self._call(11851, {"chapter_id": 1, "boss_id": 1})[0][2]
        self.assertLessEqual(tboss["bufftimer"], 3600)

        mc = self._call(11836, {"type": 1})[0][2]
        self.assertLessEqual(mc["car_list"][0]["team_time"], 3600)

        hw = self._call(13302, {"type": 1})[0][2]
        self.assertLessEqual(hw["timer"], 3600)
        hfame = self._call(13303, {"msg": 1})[0][2]
        self.assertLessEqual(hfame["timer"], 3600)
        hdetect = self._call(13307, {"house_id": 1, "type": 1})[0][2]
        self.assertLessEqual(int(hdetect["timer"]), 3600)

    def test_round15_shared_helpers_and_endgame_pvp_flows(self) -> None:
        from handlers import guild_social_handlers, pvp_handlers, task_rank_handlers, world_init_handlers

        # 1) Shared helper deduplication checks
        self.assertIs(guild_social_handlers._grant_awards, handlers.grant_awards)
        self.assertIs(task_rank_handlers._grant_awards, handlers.grant_awards)
        self.assertIs(world_init_handlers._grant_awards, handlers.grant_awards)
        self.assertIs(pvp_handlers._grant_awards, handlers.grant_awards)
        self.assertIs(pvp_handlers._normalize_awards, handlers.normalize_awards)
        self.assertIs(guild_social_handlers._get_player_combat, handlers.get_player_combat)
        self.assertIs(task_rank_handlers._get_player_combat, handlers.get_player_combat)
        self.assertIs(world_init_handlers._get_player_combat, handlers.get_player_combat)

        extra: dict[int, Any] = {}
        pvp_handlers.register(extra)

        def call_extra(mid: int, payload: dict[str, Any] | None = None) -> list[tuple[str, int, dict[str, Any]]]:
            raw = proto_schema.encode_by_id(mid, payload or {}) if payload is not None else b""
            out: list[tuple[str, int, dict[str, Any]]] = []
            for kind, rmid, rbytes in extra[mid](self.sess, raw):
                out.append((kind, rmid, proto_schema.decode_by_id(rmid, rbytes)))
            return out

        # 2) Bullring (179xx): 17915 open, 17903 change_num=5/status=1, 17904 fight+sync, 17910 buy, 17911 award
        b_open = self._call(17915, {"msg": 1})[0][2]
        self.assertEqual(b_open["open"], 1)
        self.assertGreater(b_open["timer"], 0)
        b_info = self._call(17903, {"msg": 1})[0][2]
        self.assertEqual(b_info["change_num"], 5)
        self.assertEqual(b_info["status"], 1)
        b_fight = call_extra(17904, {"msg": 1})
        b_mids = [mid for _, mid, _ in b_fight]
        self.assertIn(50001, b_mids)
        self.assertIn(37903, b_mids)
        b_push_info = next(d for _, mid, d in b_fight if mid == 37903)
        self.assertEqual(b_push_info["change_num"], 4)
        self.assertEqual(call_extra(17910, {"msg": 1})[0][2]["change_num"], 5)
        b_awd = call_extra(17911, {"msg": 1})
        self.assertIn(50006, [mid for _, mid, _ in b_awd])
        self.assertIn(37903, [mid for _, mid, _ in b_awd])
        while b_awd[0][2]["is_get"].endswith("_1"):
            b_awd = call_extra(17911, {"msg": 1})
        self.assertTrue(b_awd[0][2]["is_get"].endswith("_0"))
        self.assertNotIn(50006, [mid for _, mid, _ in call_extra(17911, {"msg": 1})])

        # 3) BaHuang (182xx): info, addlove, battle + record, then idempotent award
        bh = call_extra(18201, {"msg": 1})[0][2]
        opp_pid = bh["splayers"][0]["playid"]
        self.assertIn(50006, [mid for _, mid, _ in call_extra(18204, {"playid": opp_pid})])
        self.assertNotIn(50006, [mid for _, mid, _ in call_extra(18208, {"awradid": "1"})])
        bh_fight = call_extra(18210, {"playid": opp_pid, "my_teamId": [], "is_tiao": 0, "rank": 1})
        self.assertIn(50001, [mid for _, mid, _ in bh_fight])
        self.assertEqual(next(d for _, mid, d in bh_fight if mid == 38201)["freenum"], 4)
        self.assertIn(50006, [mid for _, mid, _ in call_extra(18208, {"awradid": "1"})])
        self.assertNotIn(50006, [mid for _, mid, _ in call_extra(18208, {"awradid": "1"})])
        self.assertGreaterEqual(len(call_extra(18202, {"msg": 1})[0][2]["report_list"]), 1)

        # 4) KingWar (173xx): info, cheer/guess action, query vs claim award, fight + record
        kw_pkts = call_extra(17301, {"msg": 1})
        kw_info = next(d for _, mid, d in kw_pkts if mid == 37301)
        self.assertEqual(kw_info["timer"], 3600)
        self.assertEqual(kw_info["fight_num"], 5)
        self.assertEqual(call_extra(17304, {"type": 1, "player_id": "rob1"})[0][1], 37302)
        self.assertEqual(call_extra(17304, {"type": 2, "player_id": "rob1"})[0][1], 37303)
        self.assertNotIn(50006, [mid for _, mid, _ in call_extra(17311, {"type": 1})])
        self.assertIn(50006, [mid for _, mid, _ in call_extra(17311, {"type": 2})])
        self.assertNotIn(50006, [mid for _, mid, _ in call_extra(17311, {"type": 2})])
        kw_fight = call_extra(17312, {"msg": 1})
        self.assertIn(50001, [mid for _, mid, _ in kw_fight])
        self.assertIn(50006, [mid for _, mid, _ in kw_fight])
        self.assertGreater(next(d for _, mid, d in kw_fight if mid == 37312)["score"], 1000)
        self.assertGreaterEqual(len(call_extra(17307, {"msg": 1})[0][2]["records"]), 1)

        # 5) 36002 per-change_team grouping + login 36002 push & 38420 all_worlds=1 timer=0
        r36002_11 = self._call(16002, {"change_team": "11", "team": "", "type": 1})[0][2]
        self.assertEqual(r36002_11["change_team"], "11")
        self.assertEqual(r36002_11["team"], "")
        r36002_1 = self._call(16002, {"change_team": "", "team": "", "type": 1})[0][2]
        self.assertEqual(r36002_1["change_team"], "1")
        login_pkts = world_init_handlers.build_farm_altar_guard_login_packets(player_state.load_player(self.uid))
        self.assertIn(36002, [mid for _, mid, _ in login_pkts])
        r38420 = self._call(18420, {"msg": 1})[0][2]
        self.assertEqual(r38420["all_worlds"], 1)
        self.assertEqual(r38420["timer"], 0)

        # 6) 11701 rank 5-segment head & WJJD (110/111) params f"{sc}_{combat}"
        rk110 = self._call(11701, {"type": 110, "same_id": 0, "force": 0})[0][2]
        self.assertEqual(len(rk110["rank_list"][0]["head"].split("_")), 5)
        self.assertEqual(len(rk110["rank_list"][0]["params"].split("_")), 2)

    def test_round16_bullring_two_part_is_get_house_jidao_and_xianmai(self) -> None:
        from handlers import pvp_handlers

        extra: dict[int, Any] = {}
        pvp_handlers.register(extra)

        def call_extra(mid: int, payload: dict[str, Any] | None = None) -> list[tuple[str, int, dict[str, Any]]]:
            raw = proto_schema.encode_by_id(mid, payload or {}) if payload is not None else b""
            out: list[tuple[str, int, dict[str, Any]]] = []
            for kind, rmid, rbytes in extra[mid](self.sess, raw):
                out.append((kind, rmid, proto_schema.decode_by_id(rmid, rbytes)))
            return out

        # 1) Bullring two-part is_get: initial "1_0" blocked -> earn star=1 -> "1_1" -> claim -> "2_0" -> unclaimable -> star=50 -> "50_1" -> "50_2"
        b_init = self._call(17903, {"msg": 1})[0][2]
        self.assertEqual(b_init["is_get"], "1_0")
        claim0 = call_extra(17911, {"msg": 1})
        self.assertEqual(claim0[0][2]["is_get"], "1_0")
        self.assertNotIn(50006, [mid for _, mid, _ in claim0])

        player_state.mutate_player(self.uid, lambda st: st.setdefault("bullring", {}).__setitem__("star", 1))
        b0 = self._call(17903, {"msg": 1})[0][2]
        self.assertEqual(b0["is_get"], "1_1")
        claim1 = call_extra(17911, {"msg": 1})
        self.assertEqual(claim1[0][2]["is_get"], "2_0")
        self.assertIn(50006, [mid for _, mid, _ in claim1])
        self.assertIn(37903, [mid for _, mid, _ in claim1])
        claim_blocked = call_extra(17911, {"msg": 1})
        self.assertEqual(claim_blocked[0][2]["is_get"], "2_0")
        self.assertNotIn(50006, [mid for _, mid, _ in claim_blocked])

        def _set_star50(st: dict[str, Any]) -> None:
            st.setdefault("bullring", {}).update({"star": 50, "claimed_tier": 49})

        player_state.mutate_player(self.uid, _set_star50)
        self.assertEqual(self._call(17903, {"msg": 1})[0][2]["is_get"], "50_1")
        self.assertEqual(call_extra(17911, {"msg": 1})[0][2]["is_get"], "50_2")

        # 2) House 13306 head (5-seg) & family (name_boom)
        h33306 = self._call(13306, {"house_id": "1", "type": 1, "place_id": "1"})[0][2]
        self.assertGreaterEqual(len(h33306["head"].split("_")), 5)
        self.assertEqual(len(h33306["family"].split("_")), 2)

        # 3) JiDao 14401 open (4-seg), season (2-seg + >0 leftTime), valid tier icon
        jd1 = call_extra(14401, {"type": 1})[0][2]
        self.assertEqual(len(jd1["open"].split("_")), 4)
        self.assertEqual(len(jd1["season"].split("_")), 2)
        self.assertEqual(jd1["icon"], "1")
        self.assertGreater(int(jd1["season"].split("_")[1]), 0)

        # 4) Guild XianMai 11841/11842 message "1_2", relative time=86400, role_head 5-seg
        xm_open = self._call(11841, {"msg": 1})[0][2]
        self.assertEqual(xm_open["message"], "1_2")
        self.assertEqual(xm_open["time"], 86400)
        xm_info = self._call(11842, {"type": 1})[0][2]
        self.assertEqual(xm_info["message"], "1_2")
        self.assertGreaterEqual(len(xm_info["team_list"][0]["role_head"].split("_")), 3)

        # 5) Camp trial ranks (11701 type=31..35) return layer count (1..30) instead of combat//2
        rk31 = self._call(11701, {"type": 31, "same_id": 0, "force": 0})[0][2]
        self.assertLessEqual(int(rk31["rank_list"][0]["params"].split("_")[0]), 100)
        self.assertEqual(rk31["rank_list"][0]["params"].split("_")[1], "1")

    def test_round17_motorcade_baoku_and_shanhai_chuzhan(self) -> None:
        # 1) Motorcade 11839(event=999) query returns event=-1 with zero mutation; 11836/11837 5-seg role_head
        before_score = self._call(11836, {"type": 1})[0][2]["family_score"]
        q999 = self._call(11839, {"event": 999})
        self.assertEqual(len(q999), 1)
        self.assertEqual(q999[0][2]["event"], -1)
        mc_after = self._call(11836, {"type": 1})[0][2]
        self.assertEqual(mc_after["family_score"], before_score)
        self.assertEqual(len(mc_after["car_list"][0]["role_head"].split("_")), 5)
        self.assertIn(mc_after["car_list"][0]["team_type"], (0, 1, 2))
        mc_cr = self._call(11837, {"type": 1, "team_id": 2})[0][2]
        self.assertEqual(len(mc_cr["team_list"][0]["role_head"].split("_")), 5)

        # 2) ShanHai BaoKu 18601/18602: relative time=86400, next_point="12_0", box#count format
        player_state.mutate_player(self.uid, lambda st: player_state.add_item(st, 203001018, 500))
        bk = self._call(18601, {"msg": 1})[0][2]
        self.assertEqual(bk["time"], 86400)
        self.assertEqual(bk["next_point"], "12_0")
        self.assertTrue(all("#" in str(b) for b in bk["baokus"]))
        bk2 = self._call(18602, {"type": 2})
        self.assertIn(50006, [mid for _, mid, _ in bk2])
        self.assertTrue(all("#" in str(b) for b in bk2[0][2]["get_boxs"]))

        # 3) ShanHai ChuZhan 18503: emits TEAM_TYPE.SHANHAI_TEAM_1..3 (41, 42, 43) with matching revive
        cz = self._call(18503, {"type": 1})[0][2]
        self.assertEqual([s["key"] for s in cz["stage"]], ["41", "42", "43"])
        self.assertEqual([r["key"] for r in cz["revive"]], ["41", "42", "43"])
        self.assertTrue(all(s["value"] == 0 for s in cz["stage"]))

    def test_round18_rank_partner_same_id_key(self) -> None:
        """11705 must emit partnerConfig.same_id as key so RankMainWindow partnerListConfig lookup never crashes."""
        import config_loader

        pcfg = config_loader.get_table("partnerConfig") or {}
        res = self._call(11705, {"type": 1, "num": 1, "force": 0})[0][2]
        ranks = res.get("ranks") or []
        self.assertGreater(len(ranks), 0)
        valid_same_ids = {str(v.get("same_id")) for v in pcfg.values() if isinstance(v, dict) and v.get("same_id")}
        for row in ranks:
            self.assertIn(str(row["key"]), valid_same_ids, f"11705 key {row['key']} is not a valid partner same_id")

    def test_no_overlap_with_reserved_or_other_domains(self) -> None:
        reserved = {
            10001, 10002, 10003, 10004,
            10201, 10401, 10402,
            10501, 10502, 10504, 10505,
            11509, 11514, 11525, 11530, 11574,
        }
        self.assertEqual(set(self.h.keys()) & reserved, set())
        # Verify handlers.register_all loads our three modules cleanly
        reg: dict[int, Any] = {}
        loaded = handlers.register_all(reg)
        self.assertIn("task_rank_handlers", loaded)
        self.assertIn("guild_social_handlers", loaded)
        self.assertIn("world_init_handlers", loaded)

    def test_round19_r5_2xxxx_handlers_formats_and_idempotency(self) -> None:
        """Verify R5 2xxxx handlers (20202/20801..20809/21201), 13303/11849 formats, and world/guild idempotency."""
        # 1) New 2xxxx real handlers
        self.assertEqual(self._call(20202, {})[0][1], 40202)
        self.assertEqual(self._call(20801, {})[0][1], 40801)
        p_pass = self._call(20802, {})[0][2]
        self.assertGreaterEqual(len(p_pass.get("infos") or []), 2)
        self.assertEqual(self._call(20803, {"pass": 1})[0][1], 40803)
        p_pray0 = self._call(20808, {"type": 0})[0][2]
        self.assertEqual(p_pray0["lv"], 1)
        self.assertEqual(p_pray0["free"], 1)
        yb_before_pray = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        p_pray1 = self._call(20808, {"type": 1})[0][2]
        self.assertEqual(p_pray1["free"], 0)
        self.assertEqual(p_pray1["exp"], 50)
        for _ in range(5):
            p_pray_max = self._call(20808, {"type": 1})[0][2]
        self.assertEqual(p_pray_max["lv"], 3)
        self.assertEqual(p_pray_max["exp"], 0)
        yb_at_max = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        self.assertEqual(yb_before_pray - yb_at_max, 250)  # 1 free + 5 * 50 XianYu
        # Extra pray at max Lv3 must NOT deduct XianYu or raise lv
        p_pray_over = self._call(20808, {"type": 1})[0][2]
        self.assertEqual(p_pray_over["lv"], 3)
        self.assertEqual(p_pray_over["exp"], 0)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000003"]), yb_at_max)
        # Cross-day rollover resets pantheon.free back to 1
        player_state.mutate_player(self.uid, lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2020-01-01"))
        self.assertEqual(self._call(20808, {"type": 0})[0][2]["free"], 1)
        self.assertEqual(self._call(20809, {})[0][1], 40809)
        ab = self._call(21201, {})[0][2]
        self.assertEqual(ab["index"], 1)
        self.assertEqual(ab["fight_num"], 3)

        # 2) 13303 returns valid reputationConfig id >= 10000; 11849 returns 5-field chapter format
        fame = self._call(13303, {})[0][2]
        self.assertGreaterEqual(int(fame["id"]), 10000)
        tower_str = self._call(11849, {"type": 2})[0][2]["infos"]
        first_seg = tower_str.split("_")[0].split("#")
        self.assertEqual(len(first_seg), 5)
        self.assertEqual(first_seg[3], "-1")
        self.assertEqual(first_seg[4], "1")

        # 3) Idempotency guards: 13305 (max 3/day, keeps success=1 so openHouseErrorView is never triggered)
        for _ in range(3):
            pkts_box = self._call(13305, {})
            self.assertEqual(pkts_box[0][2]["success"], 1)
            self.assertIn(50006, [m for _, m, _ in pkts_box])
        pkts_box4 = self._call(13305, {})
        self.assertEqual(pkts_box4[0][2]["success"], 1)
        self.assertEqual(pkts_box4[0][2]["info"].split("_")[1], "0")
        self.assertNotIn(50006, [m for _, m, _ in pkts_box4])

        self.assertNotIn(50006, [m for _, m, _ in self._call(11848, {"type": 1, "seat": 3})])
        self.assertIn(50006, [m for _, m, _ in self._call(11848, {"type": 2, "seat": 3})])
        self.assertNotIn(50006, [m for _, m, _ in self._call(11848, {"type": 2, "seat": 3})])

        self.assertIn(50006, [m for _, m, _ in self._call(11855, {"red_id": "pkt_r5"})])
        self.assertNotIn(50006, [m for _, m, _ in self._call(11855, {"red_id": "pkt_r5"})])

        self.assertEqual(self._call(14513, {"uids": ["nonexistent_uid"], "type": 1})[0][2]["suc"], 0)
        # 14513 supports both homeland.crafted AND family_bag items (with 50015 push & idempotent removal)
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st.setdefault("homeland", {}).setdefault("crafted", []).append({"uid": "hl_c1", "cid": 1}),
                st.setdefault("family_bag", []).append({"uid": "fbag_1", "cid": 200000002, "count": 1}),
            ),
        )
        fen_hl = self._call(14513, {"uids": ["hl_c1"], "type": 1})
        self.assertEqual(fen_hl[0][2]["suc"], 1)
        self.assertIn(50006, [m for _, m, _ in fen_hl])
        self.assertEqual(self._call(14513, {"uids": ["hl_c1"], "type": 1})[0][2]["suc"], 0)
        fen_fb = self._call(14513, {"uids": ["fbag_1"], "type": 1})
        self.assertEqual(fen_fb[0][2]["suc"], 1)
        self.assertIn(50015, [m for _, m, _ in fen_fb])
        self.assertIn(50006, [m for _, m, _ in fen_fb])
        self.assertEqual(self._call(14513, {"uids": ["fbag_1"], "type": 1})[0][2]["suc"], 0)

        # 4) 18004 (max 5/day), 18014 (once/day), 18408 (60s cd), 18602 (per-box), 19603 (60s cd)
        for _ in range(5):
            self.assertIn(50006, [m for _, m, _ in self._call(18004, {"type": 1})])
        self.assertNotIn(50006, [m for _, m, _ in self._call(18004, {"type": 1})])

        self.assertIn(50006, [m for _, m, _ in self._call(18014, {"msg": 1})])
        self.assertNotIn(50006, [m for _, m, _ in self._call(18014, {"msg": 1})])

        self.assertIn(50006, [m for _, m, _ in self._call(18408, {"type": 1})])
        self.assertNotIn(50006, [m for _, m, _ in self._call(18408, {"type": 1})])

        # 18602 ShanHai Baoku: repeatable 1/10/100 draws with 2026 luckdraw_expend (203001018*20/draw) + insufficient balance rejection
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st.__setitem__("bag", [it for it in st.get("bag", []) if int(it.get("cid", 0)) != 203001018]),
                player_state.add_item(st, 203001018, 240),
            ),
        )
        d1 = self._call(18602, {"type": 1})
        self.assertIn(50006, [m for _, m, _ in d1])
        self.assertEqual(d1[0][2]["get_boxs"], ["1#1"])
        self.assertEqual(int(player_state.get_item_count(player_state.load_player(self.uid), 203001018)), 220)
        # Repeat same type=1 must succeed again and deduct another 20
        d2 = self._call(18602, {"type": 1})
        self.assertIn(50006, [m for _, m, _ in d2])
        self.assertEqual(int(player_state.get_item_count(player_state.load_player(self.uid), 203001018)), 200)
        # 10-pull (type=2) costs 200 -> leaves 0
        d10 = self._call(18602, {"type": 2})
        self.assertIn(50006, [m for _, m, _ in d10])
        self.assertEqual(d10[0][2]["get_boxs"], ["2#10"])
        self.assertEqual(int(player_state.get_item_count(player_state.load_player(self.uid), 203001018)), 0)
        # Insufficient balance -> rejected cleanly with no awards and 0 deduction
        d_fail = self._call(18602, {"type": 1})
        self.assertNotIn(50006, [m for _, m, _ in d_fail])
        self.assertEqual(d_fail[0][2]["get_boxs"], [])
        self.assertEqual(d_fail[0][2]["awards"], [])
        self.assertEqual(int(player_state.get_item_count(player_state.load_player(self.uid), 203001018)), 0)
        player_state.mutate_player(self.uid, lambda st: st["currencies"].__setitem__("200000003", 18888))

        self.assertIn(50006, [m for _, m, _ in self._call(19603, {"msg": 1})])
        self.assertNotIn(50006, [m for _, m, _ in self._call(19603, {"msg": 1})])

        # 5) Cross-day rollover resets daily locks
        player_state.mutate_player(self.uid, lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2020-01-01"))
        self.assertIn(50006, [m for _, m, _ in self._call(13305, {})])
        self.assertIn(50006, [m for _, m, _ in self._call(11848, {"type": 2, "seat": 3})])
        self.assertIn(50006, [m for _, m, _ in self._call(11855, {"red_id": "pkt_r5"})])
        self.assertIn(50006, [m for _, m, _ in self._call(18004, {"type": 1})])
        self.assertIn(50006, [m for _, m, _ in self._call(18014, {"msg": 1})])

    def test_r7_closed_loop_regressions(self) -> None:
        """Round 7 regression suite: A1 Soul/StarMap, A2 XianLv, A3 ShenBing 21401~21412, A4/C4 9006/8002 Shops, B1 HouseWork, B2 FishTank, B4 npc_ Friend, C3 ShanHai login/intro."""
        from handlers import world_init_handlers

        # Ensure ample currencies for regression assertions
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st["currencies"].__setitem__("200000002", 500000),
                st["currencies"].__setitem__("200000003", 50000),
            ),
        )

        # A1: Soul activate/levelup/starup/reset + chart onekey + tujian multi-upgrade + login push
        st0 = player_state.load_player(self.uid)
        g0 = int(st0["currencies"]["200000002"])
        self._call(16001, {"type": 1, "cid": 1001})
        st1 = player_state.load_player(self.uid)
        self.assertEqual(int(st1["currencies"]["200000002"]), g0 - 1000)
        c_act = int(st1["teams"]["1"]["combat"])
        self._call(16001, {"type": 2, "cid": 1001})
        st2 = player_state.load_player(self.uid)
        self.assertGreater(int(st2["teams"]["1"]["combat"]), c_act)
        self._call(16001, {"type": 3, "cid": 1001})
        st3 = player_state.load_player(self.uid)
        self.assertIn(1002, [int(it["cid"]) for it in (st3["soul"].get("items") or [])])
        self._call(16003, {"type": 4, "cid": 1002, "chart_id": 0})
        st4 = player_state.load_player(self.uid)
        self.assertGreaterEqual(len(st4["soul"].get("chart") or {}), 3)
        self._call(16011, {"type": 2, "target": 1})
        self._call(16011, {"type": 2, "target": 1})
        self.assertGreaterEqual(len(player_state.load_player(self.uid)["soul"].get("tujian") or []), 2)
        soul_login = world_init_handlers.build_soul_login_packets(player_state.load_player(self.uid))
        self.assertEqual({m for _, m, _ in soul_login}, {36001, 36011})

        # A2: XianLv unlock (star=1, idempotent) + levelup + starup (star 1->2, power increase)
        g_xl = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        self.assertEqual(self._call(17112, {"type": 1, "skin_id": 1})[0][2]["suc"], 1)
        st_xl1 = player_state.load_player(self.uid)
        xl1 = next(s for s in st_xl1["xianlv"]["skins"] if int(s.get("skin_id", 0)) == 1)
        self.assertEqual(int(xl1["star"]), 1)
        self.assertEqual(int(st_xl1["currencies"]["200000002"]), g_xl - 1000)
        c_xl1 = int(st_xl1["teams"]["1"]["combat"])
        self._call(17111, {"type": 1, "skin_id": 1, "uid_list": ["1"]})
        self.assertEqual(self._call(17112, {"type": 2, "skin_id": 1})[0][2]["suc"], 1)
        st_xl2 = player_state.load_player(self.uid)
        xl2 = next(s for s in st_xl2["xianlv"]["skins"] if int(s.get("skin_id", 0)) == 1)
        self.assertEqual(int(xl2["star"]), 2)
        self.assertEqual(int(xl2["level"]), 2)
        self.assertGreater(int(st_xl2["teams"]["1"]["combat"]), c_xl1)

        # A3: ShenBing 21401~21412 full lifecycle + login packets + combat gain
        sb_info = self._call(21401, {"type": 1})
        self.assertEqual(sb_info[0][1], 41401)
        sb_list = sb_info[0][2]["shenbing_data"]
        self.assertGreaterEqual(len(sb_list), 1)
        first_uid = sb_list[0]["uid"]
        c_sb0 = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        first_pid = str(player_state.load_player(self.uid)["partners"][0]["uid"])
        self._call(21404, {"cuid": first_pid, "uid": first_uid, "type": 1})
        self._call(21402, {"uid": first_uid, "type": 1, "cont": 1})
        self._call(21403, {"uid": first_uid})
        self._call(21407, {"msg": 1})
        st_sb = player_state.load_player(self.uid)
        self.assertGreater(int(st_sb["teams"]["1"]["combat"]), c_sb0)
        self.assertGreaterEqual(int(st_sb["shenbing"].get("tujian_level", 0)), 1)
        sb_login = world_init_handlers.build_shenbing_login_packets(st_sb)
        self.assertEqual({m for _, m, _ in sb_login}, {41401, 41406})

        # A4 & C4: FeiSheng shop 9006 + ShanHai BaoKu shop 8002 limit enforcement + 18601 box award keys
        from handlers import shop_bag_handlers
        shop_h: dict[int, Any] = {}
        shop_bag_handlers.register(shop_h)

        def _call_shop(req_id: int, payload: dict[str, Any]) -> list[tuple[str, int, dict[str, Any]]]:
            body = proto_schema.encode_by_id(req_id, payload)
            pkts = shop_h[req_id](self.sess, body)
            return [(k, m, proto_schema.decode_by_id(m, b) if b else {}) for k, m, b in pkts]

        player_state.mutate_player(
            self.uid,
            lambda st: (
                st["currencies"].__setitem__("200000037", 200000),
                st["currencies"].__setitem__("200000031", 20000),
            ),
        )
        for shop_id, item_id, cid_key, cost_amt, lim in (
            ("9006", 9006001, "200000037", 60000, 1),
            ("8002", 8002002, "200000031", 2500, 5),
        ):
            sdata = _call_shop(11401, {"shop_id": shop_id})[0][2]["shopdatas"]
            self.assertTrue(any(str(sd["shopid"]) == shop_id for sd in sdata))
            c0 = int(player_state.load_player(self.uid)["currencies"][cid_key])
            for _ in range(lim + 1):
                _call_shop(11402, {"id": item_id, "num": 1, "type": int(shop_id)})
            st_s = player_state.load_player(self.uid)
            self.assertEqual(int(st_s["currencies"][cid_key]), c0 - cost_amt * lim)
            self.assertEqual(int(st_s["shop"]["bought"][str(item_id)]), lim)
        bk1 = self._call(18601, {"msg": 1})[0][2]
        self.assertTrue(all(int(a["key"]) in (1, 2, 3) for a in bk1["awards"]))

        # B1: HouseWork 13301/13302 single-task rotation & count decrement
        hw1 = self._call(13301, {"msg": 1})[0][2]
        cnt0 = int(hw1["count"])
        self.assertNotIn("_", str(hw1["task"]))
        hw2 = self._call(13302, {"type": 1})[0][2]
        self.assertEqual(int(hw2["count"]), max(0, cnt0 - 1))
        self.assertNotIn("_", str(hw2["task"]))

        # B2: FishTank 15404 filters legacy cid < 100000 out of 35405 + login packets
        player_state.mutate_player(self.uid, lambda st: st.setdefault("fish_tank", {}).setdefault("tujian", []).append(1))
        self._call(15403, {"cid": 29400011})
        ft_pkts = self._call(15404, {"type": 1, "cid": 29400001, "ccid": 0})
        tujian_pkt = [d for _, m, d in ft_pkts if m == 35405]
        self.assertTrue(tujian_pkt)
        self.assertTrue(all(int(c) >= 100000 for c in tujian_pkt[0]["cid_list"]))
        ft_login = world_init_handlers.build_fish_tank_login_packets(player_state.load_player(self.uid))
        self.assertEqual({m for _, m, _ in ft_login}, {35402, 35405})

        # B4: Friend 12002 preserves npc_<id> UIDs (no underscore split) & enforces gift idempotency
        self._call(12002, {"type": 2, "uid": "npc_900010"})
        st_f1 = player_state.load_player(self.uid)
        f_uids = [f["uid"] for f in st_f1["friends"]["list"]]
        self.assertIn("npc_900010", f_uids)
        self.assertNotIn("npc", f_uids)
        self.assertNotIn("900010", f_uids)
        pts_bf = int(st_f1["currencies"].get("200000005", 0))
        self._call(12002, {"type": 3, "uid": "npc_900010"})
        self._call(12002, {"type": 3, "uid": "npc_900010"})
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"].get("200000005", 0)), pts_bf + 40)

        # C3: ShanHai intro (18407), announce (18113), info->38405 push, and login packets
        intro = self._call(18407, {"type": 1})[0][2]["info"]
        self.assertEqual(int(intro.split("_")[2].split("#")[3]), 2)
        ann = self._call(18113, {"msg": 1})[0][2]["infos"]
        self.assertEqual(int(ann.split("_")[2].split("#")[3]), 2)
        sh_info_pkts = self._call(18403, {"msg": 1})
        self.assertEqual(sh_info_pkts[0][1], 38403)
        self.assertIn(38405, {m for _, m, _ in sh_info_pkts})
        sh_login = world_init_handlers.build_shanhai_login_packets(player_state.load_player(self.uid))
        self.assertEqual({m for _, m, _ in sh_login}, {38407, 38113, 38418})

    def test_r7_review_fixes_negatives_resets_and_real_save(self) -> None:
        """Verify all Round-7 code review fixes: P1-1..P1-4 & P2-1..P2-2 negative/reset/real-save assertions."""
        import json
        import re
        from handlers import shop_bag_handlers, world_init_handlers

        # --- P1-1: Real save_shjtest.json fish_tank + legacy dirty tujian=[1] filtered in 15401/15403/15404 & login ---
        real_save_path = os.path.join(os.path.dirname(__file__), "save_shjtest.json")
        with open(real_save_path, "r", encoding="utf-8") as f:
            real_ft = dict((json.load(f).get("fish_tank") or {}))
        dirty_tujian = list(real_ft.get("tujian") or [])
        if 1 not in dirty_tujian:
            dirty_tujian.append(1)
        player_state.mutate_player(
            self.uid,
            lambda st: st.__setitem__("fish_tank", {"level": int(real_ft.get("level", 1)), "exp": int(real_ft.get("exp", 0)), "tujian": dirty_tujian, "active_cid": 1}),
        )
        # Login push omits 35405 when only invalid cid exists
        ft_login_dirty = world_init_handlers.build_fish_tank_login_packets(player_state.load_player(self.uid))
        self.assertEqual({m for _, m, _ in ft_login_dirty}, {35402})
        # 15401, 15403(cid=1), 15404(cid=1) NEVER leak cid < 100000
        self.assertEqual(self._call(15401, {"playerid": "100001"})[0][2]["fish_list"], [])
        self.assertEqual(self._call(15403, {"cid": 1})[0][2]["fish_list"], [0])
        ft_15404_bad = self._call(15404, {"type": 1, "cid": 1, "ccid": 0})
        t35405_bad = [d for _, m, d in ft_15404_bad if m == 35405][0]
        self.assertEqual(t35405_bad["cid_list"], [])
        # Valid fish 29400001 works cleanly
        ft_15404_ok = self._call(15404, {"type": 1, "cid": 29400001, "ccid": 0})
        t35405_ok = [d for _, m, d in ft_15404_ok if m == 35405][0]
        self.assertEqual(t35405_ok["cid_list"], [29400001])

        # --- P1-2: 11401("") includes 8002 & 9006 + cross-day reset clears both limits ---
        shop_h: dict[int, Any] = {}
        shop_bag_handlers.register(shop_h)

        def _call_shop(req_id: int, payload: dict[str, Any]) -> list[tuple[str, int, dict[str, Any]]]:
            body = proto_schema.encode_by_id(req_id, payload)
            pkts = shop_h[req_id](self.sess, body)
            return [(k, m, proto_schema.decode_by_id(m, b) if b else {}) for k, m, b in pkts]

        player_state.mutate_player(
            self.uid,
            lambda st: (
                st["currencies"].__setitem__("200000003", 50000),
                st["currencies"].__setitem__("200000031", 20000),
                st["currencies"].__setitem__("200000037", 200000),
            ),
        )
        all_shops = _call_shop(11401, {"shop_id": ""})[0][2]["shopdatas"]
        all_sids = {str(sd["shopid"]) for sd in all_shops}
        self.assertIn("8002", all_sids)
        self.assertIn("9006", all_sids)
        for sid, eid, exp_bought in (("8002", 8002002, 3), ("9006", 9006003, 3)):
            _call_shop(11402, {"id": eid, "num": 1, "type": int(sid)})
            _call_shop(11402, {"id": eid, "num": 1, "type": int(sid)})
            _call_shop(11402, {"id": eid, "num": 1, "type": int(sid)})
            self.assertEqual(int(player_state.load_player(self.uid)["shop"]["bought"][str(eid)]), exp_bought)
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st["shop"].__setitem__("last_reset_day", "2020-01-01"),
                st["shop"].__setitem__("last_reset_week", "2020-W01"),
            ),
        )
        _call_shop(11401, {"shop_id": ""})
        bought_after = player_state.load_player(self.uid)["shop"].get("bought") or {}
        self.assertNotIn("8002002", bought_after)
        self.assertNotIn("9006003", bought_after)
        _call_shop(11402, {"id": 8002002, "num": 1, "type": 8002})
        self.assertEqual(int(player_state.load_player(self.uid)["shop"]["bought"]["8002002"]), 1)

        # --- P1-3: ShenBing 21411 attrId_num_lock + 0-gold reject + idempotency + 21408 split zero ---
        self._call(21401, {"type": 1})
        player_state.mutate_player(self.uid, lambda st: st["currencies"].__setitem__("200000002", 0))
        q_fail = self._call(21411, {"type": 1, "cid": 1, "idx": 1})[0][2]
        self.assertEqual(q_fail["success"], 0)
        self.assertEqual(q_fail["item_infos"], [])
        player_state.mutate_player(self.uid, lambda st: st["currencies"].__setitem__("200000002", 50000))
        q_ok = self._call(21411, {"type": 1, "cid": 1, "idx": 1})[0][2]
        self.assertEqual(q_ok["success"], 1)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), 48000)
        prop_val = q_ok["item_infos"][0]["props"][0]["value"]
        self.assertIsNotNone(re.match(r"^\d+_\d+_[01]$", prop_val), f"Invalid qiling prop format: {prop_val}")
        # Repeat activate MUST be rejected (idempotent)
        q_dup = self._call(21411, {"type": 1, "cid": 1, "idx": 1})[0][2]
        self.assertEqual(q_dup["success"], 0)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), 48000)
        # Login push includes 41411 when qiling active
        sb_login_q = world_init_handlers.build_shenbing_login_packets(player_state.load_player(self.uid))
        self.assertIn(41411, {m for _, m, _ in sb_login_q})
        # 21408 split clearing material '100001' (5->0) MUST explicitly emit value=0
        sp_res = self._call(21408, {"type": 1, "material": [{"key": "100001", "value": 5}]})[0][2]
        mat_map = {str(kv["key"]): int(kv["value"]) for kv in sp_res["material"]}
        self.assertIn("100001", mat_map)
        self.assertEqual(mat_map["100001"], 0)

        # --- P1-4: Soul 16001 & XianLv 17111/17112 0-gold rejection + 17112 suc=0 on failure ---
        player_state.mutate_player(self.uid, lambda st: st["currencies"].__setitem__("200000002", 0))
        self._call(16001, {"type": 1, "cid": 1101, "num": 1})
        self._call(16001, {"type": 2, "cid": 1101, "num": 1})
        self._call(16001, {"type": 3, "cid": 1101, "num": 1})
        self.assertNotIn(1101, [int(it["cid"]) for it in (player_state.load_player(self.uid).get("soul") or {}).get("items", [])])
        self._call(17111, {"type": 1, "skin_id": 2, "uid_list": ["1"]})
        xl_u0 = self._call(17112, {"type": 1, "skin_id": 2})[0][2]
        xl_s0 = self._call(17112, {"type": 2, "skin_id": 2})[0][2]
        self.assertEqual(xl_u0["suc"], 0)
        self.assertEqual(xl_s0["suc"], 0)
        self.assertNotIn(2, [int(s["skin_id"]) for s in (player_state.load_player(self.uid).get("xianlv") or {}).get("skins", [])])
        # Restore gold -> unlock succeeds (suc=1), repeat fails (suc=0)
        player_state.mutate_player(self.uid, lambda st: st["currencies"].__setitem__("200000002", 50000))
        self.assertEqual(self._call(17112, {"type": 1, "skin_id": 2})[0][2]["suc"], 1)
        self.assertEqual(self._call(17112, {"type": 1, "skin_id": 2})[0][2]["suc"], 0)

        # --- P2-1: ShenBing invalid uid & empty uid_list defense ---
        self._call(21402, {"uid": "sb_100001", "type": 1, "cont": 1})
        st_b = player_state.load_player(self.uid)
        g_b = int(st_b["currencies"]["200000002"])
        lv_b = int(st_b["shenbing"]["items"][0]["level"])
        star_b = int(st_b["shenbing"]["items"][0]["star"])
        self.assertEqual(self._call(21402, {"uid": "sb_invalid", "type": 1, "cont": 1})[0][2]["cont"], 0)
        self.assertEqual(self._call(21403, {"uid": "sb_invalid"})[0][2]["suc"], 0)
        eq_bad = self._call(21404, {"cuid": "p_1001", "uid": "sb_invalid", "type": 1})[0][2]
        self.assertEqual(eq_bad["suc"], 0)
        self.assertEqual(eq_bad["shenbing_data"], [])
        ht_empty = self._call(21410, {"type": 1, "uid_list": []})[0][2]
        self.assertEqual(ht_empty["shenbing_data"], [])
        st_a = player_state.load_player(self.uid)
        self.assertEqual(int(st_a["currencies"]["200000002"]), g_b)
        self.assertEqual(int(st_a["shenbing"]["items"][0]["level"]), lv_b)
        self.assertEqual(int(st_a["shenbing"]["items"][0]["star"]), star_b)

        # --- P2-2: HouseWork 13302 count<=0 block & cross-day reset ---
        player_state.mutate_player(self.uid, lambda st: st.__setitem__("house_work", {"works": [], "fame": 0, "boxes": [], "rob_logs": [], "count": 3, "current_task": "1"}))
        for _ in range(3):
            self._call(13302, {"type": 1})
        hw_zero = player_state.load_player(self.uid)["house_work"]
        self.assertEqual(int(hw_zero["count"]), 0)
        self.assertEqual(int(hw_zero["fame"]), 60)
        task_zero = hw_zero["current_task"]
        # 4th call at count==0 MUST NOT add fame or rotate task
        self._call(13302, {"type": 1})
        hw_blocked = player_state.load_player(self.uid)["house_work"]
        self.assertEqual(int(hw_blocked["count"]), 0)
        self.assertEqual(int(hw_blocked["fame"]), 60)
        self.assertEqual(hw_blocked["current_task"], task_zero)
        # Cross-day rollover resets count back to 3
        player_state.mutate_player(self.uid, lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2020-01-01"))
        hw_reset = self._call(13301, {"msg": 1})[0][2]
        self.assertEqual(int(hw_reset["count"]), 3)
        self._call(13302, {"type": 1})
        hw_next = player_state.load_player(self.uid)["house_work"]
        self.assertEqual(int(hw_next["count"]), 2)
        self.assertEqual(int(hw_next["fame"]), 80)

    def test_r8_domain_b_activity_rank_brood_guards(self) -> None:
        """Round 8 Domain B: Quanmin 11109, RankAward 11704, BroodTask 13004, Mist 16602/16612 negative/idempotency."""
        # 1) Quanmin 11109 rejects invalid tier '999' & insufficient group count; unlocks at people>=10 & blocks duplicate '1'
        r_qm_bad = self._call(11109, {"type": 4220101, "infos": [{"key": "idx", "value": "999"}], "main_id": 4220100})
        self.assertEqual(r_qm_bad[0][2]["success"], 0)
        self.assertNotIn(50006, [m for _, m, _ in r_qm_bad])
        r_qm_low = self._call(11109, {"type": 4220101, "infos": [{"key": "idx", "value": "1"}], "main_id": 4220100})
        self.assertEqual(r_qm_low[0][2]["success"], 0)
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("welfare", {}).setdefault("charge_bought", {}).update(
                {"qm_r8_1": 1, "qm_r8_2": 1, "qm_r8_3": 1, "qm_r8_4": 1}
            ),
        )
        r_qm_ok = self._call(11109, {"type": 4220101, "infos": [{"key": "idx", "value": "1"}], "main_id": 4220100})
        self.assertEqual(r_qm_ok[0][2]["success"], 1)
        self.assertIn(50006, [m for _, m, _ in r_qm_ok])
        r_qm_dup = self._call(11109, {"type": 4220101, "infos": [{"key": "idx", "value": "1"}], "main_id": 4220100})
        self.assertEqual(r_qm_dup[0][2]["success"], 0)
        self.assertNotIn(50006, [m for _, m, _ in r_qm_dup])

        # 2) RankAward 11704 rejects invalid rank_type=999, invalid task_id, and unreached task_reach
        r_rk_bad = self._call(11704, {"type_num": 1, "rank_type": 5, "task_id": "99999"})
        self.assertEqual(r_rk_bad[0][2]["suc"], 0)
        self.assertNotIn(50006, [m for _, m, _ in r_rk_bad])
        r_rk_badtype = self._call(11704, {"type_num": 1, "rank_type": 999, "task_id": "1"})
        self.assertEqual(r_rk_badtype[0][2]["suc"], 0)
        self.assertNotIn(50006, [m for _, m, _ in r_rk_badtype])
        # Tower floor=1 (< 50 -> 10001 < 10050) MUST be blocked with suc=0
        r_rk_unreached = self._call(11704, {"type_num": 1, "rank_type": 2, "task_id": "1"})
        self.assertEqual(r_rk_unreached[0][2]["suc"], 0)
        self.assertNotIn(50006, [m for _, m, _ in r_rk_unreached])

        # 3) BroodTask 13004 rejects 0 pulls, out-of-order task_id, and over-cap task_id (>10)
        r_bt_bad = self._call(13004, {"task_id": 999})
        self.assertNotIn(50006, [m for _, m, _ in r_bt_bad])
        # With total_pulls=0, task_id=1 MUST be rejected and brood_task_id stays 1
        r_bt_0 = self._call(13004, {"task_id": 1})
        self.assertNotIn(50006, [m for _, m, _ in r_bt_0])
        self.assertEqual(int(player_state.load_player(self.uid).get("tasks", {}).get("brood_task_id", 1)), 1)
        # With total_pulls=1, task_id=1 succeeds, task_id=2 (needs 5) blocked
        player_state.mutate_player(self.uid, lambda st: st.setdefault("recruit", {}).__setitem__("total_pulls", 1))
        r_bt_ok = self._call(13004, {"task_id": 1})
        self.assertIn(50006, [m for _, m, _ in r_bt_ok])
        self.assertNotIn(50006, [m for _, m, _ in self._call(13004, {"task_id": 1})])
        self.assertNotIn(50006, [m for _, m, _ in self._call(13004, {"task_id": 2})])
        # Exceeding milestone cap (>10) is blocked even with huge total_pulls
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st.setdefault("recruit", {}).__setitem__("total_pulls", 9999),
                st.setdefault("tasks", {}).__setitem__("brood_task_id", 11),
            ),
        )
        self.assertNotIn(50006, [m for _, m, _ in self._call(13004, {"task_id": 11})])

        # 4) Mist 16602 invalid event id rejected, valid (1..3) duplicate returns suc=0; 16612 rejects invalid task_id=999 with empty awards
        self.assertEqual(self._call(16602, {"id": 999, "action": 1})[0][2]["suc"], 0)
        self.assertEqual(self._call(16602, {"id": 2, "action": 1})[0][2]["suc"], 1)
        self.assertEqual(self._call(16602, {"id": 2, "action": 1})[0][2]["suc"], 0)
        # P1-3: Mist 16601 resets power=100 on cross-day rollover
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st.setdefault("mist", {}).__setitem__("power", 0),
                st.__setitem__("pve_reset_date", "2020-01-01"),
            ),
        )
        self.assertEqual(self._call(16601, {"msg": 1})[0][2]["power"], 100)
        r_mt_bad = self._call(16612, {"task_id": 999})
        self.assertEqual(r_mt_bad[0][2]["suc"], 0)
        self.assertEqual(r_mt_bad[0][2]["awards"], [])

        # 5) P1-7: ThemeRecruit 9010101 stage award threshold/cap/idempotency & 9000401/9000501 whitelist/threshold
        r_tr0 = self._call(11103, {"id": 9010101, "infos": [{"key": "get", "value": "30"}], "main_id": 9010100})
        self.assertEqual(r_tr0[0][2]["success"], 0)
        self.assertNotIn(50006, [m for _, m, _ in r_tr0])
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("tasks", {}).setdefault("theme_recruit", {}).setdefault("9010101", {}).update(
                {"award_pro": 30, "award_step": 0, "claimed_steps": []}
            ),
        )
        r_tr1 = self._call(11103, {"id": 9010101, "infos": [{"key": "get", "value": "30"}], "main_id": 9010100})
        self.assertEqual(r_tr1[0][2]["success"], 1)
        self.assertIn(50006, [m for _, m, _ in r_tr1])
        # Repeat or unreached next milestone (50) blocked
        self.assertEqual(self._call(11103, {"id": 9010101, "infos": [{"key": "get", "value": "30"}], "main_id": 9010100})[0][2]["success"], 0)
        self.assertEqual(self._call(11103, {"id": 9010101, "infos": [{"key": "get", "value": "50"}], "main_id": 9010100})[0][2]["success"], 0)

        # 9000401 / 9000501: forged key/val and unreached addUp/extra/task rejected; reached addUp grants once
        for aid in (9000401, 9000501):
            self.assertEqual(self._call(11103, {"id": aid, "infos": [{"key": "forged", "value": "1"}], "main_id": aid})[0][2]["success"], 0)
            self.assertEqual(self._call(11103, {"id": aid, "infos": [{"key": "addUp", "value": "1"}], "main_id": aid})[0][2]["success"], 0)
            self.assertEqual(self._call(11103, {"id": aid, "infos": [{"key": "extra", "value": "2"}], "main_id": aid})[0][2]["success"], 0)
            self.assertEqual(self._call(11103, {"id": aid, "infos": [{"key": "task", "value": "999999"}], "main_id": aid})[0][2]["success"], 0)
        player_state.mutate_player(self.uid, lambda st: st.setdefault("welfare", {}).__setitem__("total_recharge_rmb", 50))
        r_90004_ok = self._call(11103, {"id": 9000401, "infos": [{"key": "addUp", "value": "1"}], "main_id": 9000401})
        self.assertEqual(r_90004_ok[0][2]["success"], 1)
        self.assertIn(50006, [m for _, m, _ in r_90004_ok])
        self.assertEqual(self._call(11103, {"id": 9000401, "infos": [{"key": "addUp", "value": "1"}], "main_id": 9000401})[0][2]["success"], 0)

    def test_r8_domain_c_and_d_growth_guards_and_real_save(self) -> None:
        """Round 8 Domain C & D: Stele 15301/15304, CampFlag 12802, Bible 16201, LeadRole 16402 cost/cap guards + real save_shjtest.json."""
        import json

        # 1) Stele 15301/15304: 0 gold blocks upgrade (suc=0), valid upgrade deducts 1000g so reset cannot farm infinite gold
        player_state.mutate_player(self.uid, lambda st: st["currencies"].__setitem__("200000002", 0))
        self.assertEqual(self._call(15301, {"type": 2, "id": 101})[0][2]["success"], 0)
        player_state.mutate_player(self.uid, lambda st: st["currencies"].__setitem__("200000002", 5000))
        self.assertEqual(self._call(15301, {"type": 2, "id": 101})[0][2]["success"], 1)
        self.assertEqual(self._call(15301, {"type": 3, "id": 101})[0][2]["success"], 1)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), 3000)
        # Reset returns (lv-1)*1000 = 1000 (net <= initial 5000, zero infinite gold loop!)
        self._call(15304, {"uid": "sb_101"})
        self.assertLessEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), 5000)
        # P2-3: Stele 15303 at lv==1 previews "0" matching 15304 actual refund
        self.assertEqual(self._call(15303, {"uid": "sb_101"})[0][2]["material"][0]["value"], "0")

        # 2) CampFlag 12802: invalid camp=99 rejected; type=2 step requires cost (0 gold blocks)
        self._call(12802, {"camp": 99, "type": 1})
        self.assertNotIn("99", (player_state.load_player(self.uid).get("camp_flag") or {}).get("levels", {}))
        player_state.mutate_player(self.uid, lambda st: st["currencies"].__setitem__("200000002", 0))
        step_pre = int((player_state.load_player(self.uid).get("camp_flag") or {}).get("steps", {}).get("1", 0))
        self._call(12802, {"camp": 1, "type": 2})
        self.assertEqual(int((player_state.load_player(self.uid).get("camp_flag") or {}).get("steps", {}).get("1", 0)), step_pre)

        # 3) Bible 16201 & LeadRole 16402: 0 gold blocks upgrade & does NOT unlock bible entry; max level 200 does not deduct gold
        self.assertEqual(self._call(16201, {"cid": 1001, "action": 1, "count": 1})[0][2]["success"], 0)
        self.assertNotIn("1001", player_state.load_player(self.uid).get("bible") or {})
        self.assertEqual(self._call(16201, {"cid": 0, "action": 1, "count": 1})[0][2]["success"], 0)
        self._call(16402, {"cont": 2})
        self.assertEqual(int(((player_state.load_player(self.uid).get("settings") or {}).get("hero") or {}).get("lh_exp", 0)), 0)
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st["currencies"].__setitem__("200000002", 10000),
                st.setdefault("bible", {}).__setitem__("1001", {"cid": 1001, "level": 200, "star": 20, "score": 24000, "puid": "", "index": 1}),
                st.setdefault("settings", {}).setdefault("hero", {}).__setitem__("lh_lv", 200),
            ),
        )
        self.assertEqual(self._call(16201, {"cid": 1001, "action": 1, "count": 1})[0][2]["success"], 0)
        self.assertEqual(self._call(16201, {"cid": 1001, "action": 2, "count": 1})[0][2]["success"], 0)
        self._call(16402, {"cont": 1})
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), 10000)

        # 4) Domain D: Real save_shjtest.json compatibility check (daily_fb['0'], camp_story['0'], bag items, dianjin)
        real_save_path = os.path.join(os.path.dirname(__file__), "save_shjtest.json")
        with open(real_save_path, "r", encoding="utf-8") as f:
            real_data = json.load(f)
        # Seed legacy dirty keys into the cloned copy (never touching save_shjtest.json) in case live session cleaned them
        real_data.setdefault("daily_fb", {}).setdefault("used", {}).setdefault("0", 2)
        real_data.setdefault("daily_fb", {}).setdefault("max_stage", {}).setdefault("0", 3)
        real_data.setdefault("camp_story", {}).setdefault("passed", {}).setdefault("0", ["0"])
        real_data["uid"] = self.uid
        player_state.save_player(self.uid, real_data)
        from handlers import pve_handlers
        pve_h: dict[int, Any] = {}
        pve_handlers.register(pve_h)
        # P1-4: 12904(type=0) must NOT leak dirty ['0'] when valid_stages is empty
        pkts_12904 = pve_h[12904](self.sess, proto_schema.encode_by_id(12904, {"type": 0}))
        dec_12904 = proto_schema.decode_by_id(32904, pkts_12904[0][2])
        self.assertEqual(dec_12904.get("challenge") or [], [])
        # P2-6: 10902 valid stage cleans dirty daily_fb.used['0'] AND daily_fb.max_stage['0']
        pve_h[10902](self.sess, proto_schema.encode_by_id(10902, {"keyname": 1, "indexname": "1"}))
        st_df_clean = player_state.load_player(self.uid)["daily_fb"]
        self.assertNotIn("0", st_df_clean.get("used", {}))
        self.assertNotIn("0", st_df_clean.get("max_stage", {}))
        # 12905 rejects (0,0), valid (1,1) cleans dirty camp_story.passed['0']
        pve_h[12905](self.sess, proto_schema.encode_by_id(12905, {"type": 0, "get_id": 0}))
        pve_h[12905](self.sess, proto_schema.encode_by_id(12905, {"type": 1, "get_id": 1}))
        self.assertNotIn("0", player_state.load_player(self.uid)["camp_story"]["passed"])

    def test_r9_domain_b_guild_friends_mail_guards(self) -> None:
        """Verify R9 Domain B: guild whitelist/threshold/daily reset/skill anti-farm, friend blacklist/one-key/reset, mail delete guard."""
        # 1) Guild active chest (11814): invalid id / below threshold / duplicate -> suc=0
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("guild", {}).update({
                "active": 70,
                "active_claimed": [],
                "donate_used": 0,
                "donate_exp": 0,
                "juan_id": "0",
                "juanx_claimed": [],
                "skills": {str(i): 0 for i in range(1, 12)},
                "skills_peak": {},
                "daily_reset_day": "2020-01-01",
            }),
        )
        # Invalid chest id & level 2 (needs 110 > 70) rejected with suc=0
        self.assertEqual(self._call(11814, {"awardid": "999"})[0][2]["suc"], 0)
        self.assertEqual(self._call(11814, {"awardid": "2"})[0][2]["suc"], 0)
        # Level 1 (needs 50 <= 70) succeeds once, duplicate returns suc=0
        r_ac1 = {m: d for _, m, d in self._call(11814, {"awardid": "1"})}
        self.assertEqual(r_ac1[31814]["suc"], 1)
        self.assertEqual(self._call(11814, {"awardid": "1"})[0][2]["suc"], 0)

        # 2) Guild donate (11816) daily limit + rollover + cumulative chest (11832) threshold/whitelist
        self.assertEqual(self._call(11816, {"juanid": "1"})[0][2]["suc"], 1)
        self.assertEqual(self._call(11816, {"juanid": "1"})[0][2]["suc"], 0)  # second donate same day blocked
        # Cumulative donate chest 500 blocked when donate_exp=50; invalid key "99999" blocked
        self.assertEqual(self._call(11832, {"awardid": "99999"})[0][2]["awardstate"]["value"], 0)
        self.assertEqual(self._call(11832, {"awardid": "500"})[0][2]["awardstate"]["value"], 0)
        player_state.mutate_player(self.uid, lambda st: st["guild"].__setitem__("donate_exp", 500))
        r_jx = {m: d for _, m, d in self._call(11832, {"awardid": "500"})}
        self.assertEqual(r_jx[31832]["awardstate"]["value"], 1)
        self.assertIn(50006, r_jx)
        # Simulate cross-day rollover -> donate_used resets and donate succeeds again
        player_state.mutate_player(self.uid, lambda st: st["guild"].__setitem__("daily_reset_day", "2020-01-01"))
        self.assertEqual(self._call(11816, {"juanid": "1"})[0][2]["suc"], 1)

        # 3) Guild skill (11818/11819): whitelist + invalid skilltype (P2-2) + anti-active-farm & legacy peak backfill (P1-4)
        self.assertEqual({m: d for _, m, d in self._call(11818, {"skillid": "attribute_999", "skilltype": "1"})}[31818]["suc"], 0)
        self.assertEqual({m: d for _, m, d in self._call(11818, {"skillid": "attribute_1", "skilltype": "999"})}[31818]["suc"], 0)
        self.assertEqual(self._call(11819, {"skilltype": "999"})[0][2]["suc"], 0)
        self.assertEqual(self._call(11819, {"skilltype": "1"})[0][2]["suc"], 0)
        act_before = int(player_state.load_player(self.uid)["guild"]["active"])
        r_sk1 = {m: d for _, m, d in self._call(11818, {"skillid": "attribute_1", "skilltype": "1"})}
        self.assertEqual(r_sk1[31818]["suc"], 1)
        act_after1 = int(player_state.load_player(self.uid)["guild"]["active"])
        self.assertEqual(act_after1, act_before + 10)
        # P1-4: Simulate legacy save without skills_peak -> 11819 must backfill peak before zeroing
        player_state.mutate_player(self.uid, lambda st: st["guild"].pop("skills_peak", None))
        self.assertEqual(self._call(11819, {"skilltype": "1"})[0][2]["suc"], 1)
        self.assertEqual(int(player_state.load_player(self.uid)["guild"]["skills_peak"]["1"]), 1)
        # Re-leveling attribute_1 to lv 1 must NOT grant another +10 active
        self.assertEqual({m: d for _, m, d in self._call(11818, {"skillid": "attribute_1", "skilltype": "1"})}[31818]["suc"], 1)
        self.assertEqual(int(player_state.load_player(self.uid)["guild"]["active"]), act_after1)

        # P1-5: Guild boss daily reset works on direct 11820 / 11823 query/challenge
        player_state.mutate_player(self.uid, lambda st: st["guild"].update({"boss_times": 0, "boss_buy_num": 2, "daily_reset_day": "2020-01-01"}))
        r_boss_rst = self._call(11820, {})[0][2]
        self.assertEqual(r_boss_rst["freenum"], 2)
        self.assertEqual(r_boss_rst["buynum"], 0)
        player_state.mutate_player(self.uid, lambda st: st["guild"].update({"boss_times": 0, "daily_reset_day": "2020-01-01"}))
        r_boss_ch = {m: d for _, m, d in self._call(11823, {"fubenid": "1", "type": 1})}[31823]
        self.assertEqual(r_boss_ch["freenum"], 1)

        # 4) Guild redbag (11825): rejects invalid/meta keys ("max", "fake999")
        self.assertEqual(self._call(11825, {"redid": "max"})[0][2]["suc"], 0)
        self.assertEqual(self._call(11825, {"redid": "fake999"})[0][2]["suc"], 0)

        # 5) Friends (12001/12002): non-friend gift blocked, daily reset works, one-key 12001(5)/(6), blacklist 12002(7)/(8) + 12001(4)
        fp0 = int(player_state.load_player(self.uid)["currencies"].get("200000005", 0))
        r_fake_gift = {m: d for _, m, d in self._call(12002, {"uid": "nonexistent_stranger_1", "type": 3})}
        self.assertEqual(r_fake_gift[32002]["success"], 0)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"].get("200000005", 0)), fp0)

        # One-key send (12001 type=5) and claim (12001 type=6) + duplicate blocked + cross-day rollover resets
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("friends", {}).update({"sent_uids": [], "recv_uids": [], "daily_reset_day": "2020-01-01"}),
        )
        r_ok5 = {m: d for _, m, d in self._call(12001, {"type": 5})}
        self.assertIn(50006, r_ok5)
        # P1-2: After sending hearts via 12001(type=5), gift list 12001(type=2) must show heart_state=1 (claimable)
        r_gifts_after_send = self._call(12001, {"type": 2})[0][2]["infos"]
        self.assertTrue(len(r_gifts_after_send) > 0 and all(int(x["heart_state"]) == 1 for x in r_gifts_after_send))
        r_ok5_dup = {m: d for _, m, d in self._call(12001, {"type": 5})}
        self.assertNotIn(50006, r_ok5_dup)
        r_ok6 = {m: d for _, m, d in self._call(12001, {"type": 6})}
        self.assertIn(50006, r_ok6)
        player_state.mutate_player(self.uid, lambda st: st["friends"].__setitem__("daily_reset_day", "2020-01-01"))
        r_ok5_nextday = {m: d for _, m, d in self._call(12001, {"type": 5})}
        self.assertIn(50006, r_ok5_nextday)

        # Blacklist add (12002 type=7), query (12001 type=4), remove (12002 type=8)
        f0_uid = player_state.load_player(self.uid)["friends"]["list"][0]["uid"]
        self._call(12002, {"uid": f0_uid, "type": 7})
        bl_list = self._call(12001, {"type": 4})[0][2]["infos"]
        self.assertIn(f0_uid, [x["uid"] for x in bl_list])
        self._call(12002, {"uid": f0_uid, "type": 8})
        bl_list2 = self._call(12001, {"type": 4})[0][2]["infos"]
        self.assertNotIn(f0_uid, [x["uid"] for x in bl_list2])

        # 6) Mail 10805: cannot delete mail with unclaimed attachments; allowed once claimed
        from handlers import mail_welfare_handlers
        mw_h: dict[int, Any] = {}
        mail_welfare_handlers.register(mw_h)
        player_state.mutate_player(
            self.uid,
            lambda st: st.__setitem__(
                "mails",
                [{"id": "m_r9_unclaimed", "title": "测试", "content": "有附件", "read": 1, "got": 0, "awards": [{"cid": 200000003, "count": 50}]}],
            ),
        )
        pkts_del_blk = mw_h[10805](self.sess, proto_schema.encode_by_id(10805, {"uid": "m_r9_unclaimed"}))
        # P2-6: Do not send 30805 when deletion is blocked; only push 30801 to keep mail intact
        self.assertNotIn(30805, [m for _, m, _ in pkts_del_blk])
        self.assertIn(30801, [m for _, m, _ in pkts_del_blk])
        self.assertEqual(len(player_state.load_player(self.uid)["mails"]), 1)
        # Claim attachment -> then delete succeeds
        mw_h[10804](self.sess, proto_schema.encode_by_id(10804, {"uid": "m_r9_unclaimed"}))
        pkts_del_ok = mw_h[10805](self.sess, proto_schema.encode_by_id(10805, {"uid": "m_r9_unclaimed"}))
        self.assertEqual(proto_schema.decode_by_id(30805, pkts_del_ok[0][2])["uid"], "m_r9_unclaimed")
        self.assertEqual(len(player_state.load_player(self.uid)["mails"]), 0)

    def test_r9_domain_c_mainline_fast_signin_tasks_appearance(self) -> None:
        """Verify R9 Domain C: guaji VIP cap, daily tasks rollover, 9000301/9900101/9000004 whitelist+threshold, title unequip."""
        import time
        import config_loader
        from handlers import pve_handlers
        pve_h: dict[int, Any] = {}
        pve_handlers.register(pve_h)

        # 1) Guaji VIP level cap reads role['vip_level']
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st["role"].__setitem__("vip_level", 6),
                st.__setitem__("last_guaji_time", int(time.time()) - 100000),
            ),
        )
        eg = config_loader.get_table("exploregeneralConfig")
        vip_times = (eg.get("hang") or {}).get("vip_time") or [43200]
        expected_v6 = int(vip_times[min(6, len(vip_times) - 1)])
        r_st = proto_schema.decode_by_id(30501, pve_h[10501](self.sess, b"")[0][2])
        self.assertEqual(r_st["safe_time"], expected_v6)
        # P2-1: apply_guaji_pickup (10502) also honors VIP6 cap (>720 min)
        st_pick, aw_pick = player_state.apply_guaji_pickup(self.uid)
        stage_info = player_state.get_stage_info(int(st_pick["role"]["fb_id"]))
        self.assertEqual(dict(aw_pick)[200000001], int(stage_info["drop_resources"][0]) * (expected_v6 // 60))

        # 2) Daily tasks (12501/12502): claim task 1, dup blocked, cross-day rollover + unified P1-3 reset before daily_progress write
        r_d1 = {m: d for _, m, d in self._call(12502, {"idx": 1})}
        self.assertIn(50006, r_d1)
        r_d1_dup = {m: d for _, m, d in self._call(12502, {"idx": 1})}
        self.assertNotIn(50006, r_d1_dup)
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st["tasks"].update({"daily_reset_day": "2020-01-01", "daily_progress": {"tower": 50}}),
                st.setdefault("guild", {}).update({"daily_reset_day": "2020-01-01", "donate_used": 0}),
            ),
        )
        # Donate BEFORE opening 12501 -> clears yesterday's tower=50 & preserves today's guild_donate=1 after 12501
        self._call(11816, {"juanid": "1"})
        self._call(12501, {})
        st_p13 = player_state.load_player(self.uid)
        self.assertEqual(st_p13["tasks"]["daily_progress"].get("tower", 0), 0)
        self.assertEqual(st_p13["tasks"]["daily_progress"].get("guild_donate", 0), 1)
        r_d2 = {m: d for _, m, d in self._call(12502, {"idx": 1})}
        self.assertIn(50006, r_d2)

        # 3) Seven-day target (9000301): P1-1 free gift 10401 succeeds, day>cur_day 20101 & noble 10403 blocked with empty infos
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st.__setitem__("seven_day", {"day": 1, "claimed": [], "active_claimed": [], "sign_days": 1, "sign_claimed": [], "seven_sign_claimed": [], "retro_count": 2}),
                st["role"].__setitem__("vip_level", 0),
                st["role"].__setitem__("open_day", 1),
            ),
        )
        r_fake = self._call(11103, {"id": 9000301, "infos": [{"key": "get", "value": "999999"}], "main_id": 9000300})[0][2]
        self.assertEqual(r_fake["success"], 0)
        self.assertFalse(any(kv.get("key") in ("get", "cost") for kv in (r_fake.get("infos") or [])))
        self.assertEqual(self._call(11103, {"id": 9000301, "infos": [{"key": "schedule", "value": "20"}], "main_id": 9000300})[0][2]["success"], 0)
        # Day=2 task 20101 blocked on day=1 without get/cost res_infos (no active inflation or client Log.error)
        r_d2_blk = self._call(11103, {"id": 9000301, "infos": [{"key": "get", "value": "20101"}], "main_id": 9000300})[0][2]
        self.assertEqual(r_d2_blk["success"], 0)
        self.assertFalse(any(kv.get("key") in ("get", "cost") for kv in (r_d2_blk.get("infos") or [])))
        # Noble=1 gift 10403 blocked when vip_level=0
        r_nob_blk = self._call(11103, {"id": 9000301, "infos": [{"key": "cost", "value": "10403"}], "main_id": 9000300})[0][2]
        self.assertEqual(r_nob_blk["success"], 0)
        self.assertFalse(any(kv.get("key") in ("get", "cost") for kv in (r_nob_blk.get("infos") or [])))
        # Free gift 10401 (price=[200000003, 0]) succeeds on day=1
        r_free_ok = self._call(11103, {"id": 9000301, "infos": [{"key": "cost", "value": "10401"}], "main_id": 9000300})[0][2]
        self.assertEqual(r_free_ok["success"], 1)
        # Valid met task 10101 (login 1) succeeds once, dup returns 0 without get/cost res_infos
        self.assertEqual(self._call(11103, {"id": 9000301, "infos": [{"key": "get", "value": "10101"}], "main_id": 9000300})[0][2]["success"], 1)
        r_dup101 = self._call(11103, {"id": 9000301, "infos": [{"key": "get", "value": "10101"}], "main_id": 9000300})[0][2]
        self.assertEqual(r_dup101["success"], 0)
        self.assertFalse(any(kv.get("key") in ("get", "cost") for kv in (r_dup101.get("infos") or [])))

        # 4) Monthly sign-in (9900101): fake day 999 & future day 5 (normal) rejected; retroactive resign consumes retro_count
        self.assertEqual(self._call(11103, {"id": 9900101, "infos": [{"key": "signin", "value": "999"}], "main_id": 990000})[0][2]["success"], 0)
        self.assertEqual(self._call(11103, {"id": 9900101, "infos": [{"key": "signin", "value": "5"}], "main_id": 990000})[0][2]["success"], 0)
        self.assertEqual(self._call(11103, {"id": 9900101, "infos": [{"key": "resign", "value": "2"}], "main_id": 990000})[0][2]["success"], 1)
        self.assertEqual(int(player_state.load_player(self.uid)["seven_day"]["retro_count"]), 1)

        # 5) Seven-day login (9000004): fake day 99 & future day 5 rejected; day 1 succeeds once
        self.assertEqual(self._call(11103, {"id": 9000004, "infos": [{"key": "signin", "value": "99"}], "main_id": 900000})[0][2]["success"], 0)
        self.assertEqual(self._call(11103, {"id": 9000004, "infos": [{"key": "signin", "value": "5"}], "main_id": 900000})[0][2]["success"], 0)
        self.assertEqual(self._call(11103, {"id": 9000004, "infos": [{"key": "signin", "value": "1"}], "main_id": 900000})[0][2]["success"], 1)
        self.assertEqual(self._call(11103, {"id": 9000004, "infos": [{"key": "signin", "value": "1"}], "main_id": 900000})[0][2]["success"], 0)

        # 6) Title equip & unequip (11505 type=4 uid="0")
        self.assertEqual(self._call(11505, {"type": 4, "uid": "60300001"})[0][2]["success"], 1)
        self.assertEqual(int(player_state.load_player(self.uid)["role"]["title_id"]), 60300001)
        self.assertEqual(self._call(11505, {"type": 4, "uid": "0"})[0][2]["success"], 1)
        self.assertEqual(int(player_state.load_player(self.uid)["role"]["title_id"]), 0)

    def test_r9_domain_d_real_save_replay(self) -> None:
        """Read-only clone replay of real save_shjtest.json across R9 Domains A/B/C/D without touching original file."""
        import json
        from handlers import pve_handlers, synth_handlers

        real_save_path = os.path.join(os.path.dirname(__file__), "save_shjtest.json")
        with open(real_save_path, "r", encoding="utf-8") as f:
            real_data = json.load(f)
        real_data["uid"] = self.uid
        player_state.save_player(self.uid, real_data)

        # 1) Legacy teams['0'] self-heals on valid update_team while preserving team 1
        st_clone = player_state.load_player(self.uid)
        team1_fl = list(((st_clone.get("teams") or {}).get("1") or {}).get("form_list") or [])
        if team1_fl:
            player_state.update_team(self.uid, team_id=1, form_id=1, form_list=team1_fl)
            self.assertNotIn("0", player_state.load_player(self.uid).get("teams", {}))

        # 2) Deployed partner p_1001 & sub-team partner p_1006 cannot be sacrificed/reborn on real save
        player_state.update_team(self.uid, team_id=2, form_id=1, form_list=[{"key": "1", "value": "p_1006"}])
        syn_h: dict[int, Any] = {}
        synth_handlers.register(syn_h)
        for uid_p in ("p_1001", "p_1006"):
            if any(str(p.get("uid")) == uid_p for p in player_state.load_player(self.uid).get("partners", [])):
                pkts_sac = syn_h[10701](self.sess, proto_schema.encode_by_id(10701, {"type": 4, "uid_list": [uid_p], "impress": ""}))
                self.assertEqual(proto_schema.decode_by_id(30701, pkts_sac[0][2]).get("cid_list") or [], [])
                pkts_reb = syn_h[10703](self.sess, proto_schema.encode_by_id(10703, {"type": 3, "id": uid_p}))
                self.assertEqual(proto_schema.decode_by_id(50022, pkts_reb[0][2])["success"], 0)

        # 3) JingWu 13905 returns 7-part client format & 13910 rejects non-shop 1000001 without deducting gold
        pve_h: dict[int, Any] = {}
        pve_handlers.register(pve_h)
        gold_pre = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        pkts_jw5 = pve_h[13905](self.sess, b"")
        shops_5 = proto_schema.decode_by_id(33905, pkts_jw5[0][2]).get("shen_shops") or []
        self.assertTrue(all(len(s.split("_")) == 7 and s.startswith("203000006_") for s in shops_5))
        pkts_jw10 = pve_h[13910](self.sess, proto_schema.encode_by_id(13910, {"shop_ids": "1000001"}))
        self.assertEqual(proto_schema.decode_by_id(33910, pkts_jw10[0][2])["count"], 0)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), gold_pre)

        # 4) Guild skill 11818 whitelist & active chest 11814 threshold on real save
        self.assertEqual({m: d for _, m, d in self._call(11818, {"skillid": "attribute_999", "skilltype": "1"})}[31818]["suc"], 0)
        self.assertEqual(self._call(11814, {"awardid": "999"})[0][2]["suc"], 0)

    def test_r10_domain_c_activities_free_bypass_and_period_resets(self) -> None:
        """Verify Domain C activity eligibility, free local pay bypass, anti-exploit guards, and unified daily/weekly resets."""
        from handlers import mail_welfare_handlers

        mw_h: dict[int, Any] = {}
        mail_welfare_handlers.register(mw_h)

        def call_mw(mid: int, payload: dict[str, Any]) -> list[tuple[str, int, dict[str, Any]]]:
            raw = proto_schema.encode_by_id(mid, payload)
            return [(k, rmid, proto_schema.decode_by_id(rmid, rb)) for k, rmid, rb in mw_h[mid](self.sess, raw)]

        # 1) Bogus act_id / bogus tier rejected cleanly
        self.assertEqual(self._call(11103, {"id": 99999999, "infos": [{"key": "get", "value": "1"}], "main_id": 900000})[0][2]["success"], 0)
        self.assertEqual(self._call(11103, {"id": 9900105, "infos": [{"key": "get", "value": "999"}], "main_id": 990000})[0][2]["success"], 0)
        self.assertEqual(self._call(11103, {"id": 3000101, "infos": [{"key": "get", "value": "999"}], "main_id": 3000000})[0][2]["success"], 0)

        # 2) Level/day/prerequisite checks enforced on 3000101, 9000008, 9010701, 9000005, 9000007
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("role", {}).update({"level": 5, "open_day": 1}),
        )
        self.assertEqual(self._call(11103, {"id": 3000101, "infos": [{"key": "get", "value": "1"}], "main_id": 3000000})[0][2]["success"], 0)
        self.assertEqual(self._call(11103, {"id": 9000008, "infos": [{"key": "get", "value": "1"}], "main_id": 900000})[0][2]["success"], 0)
        self.assertEqual(self._call(11103, {"id": 9010701, "infos": [{"key": "get", "value": "2"}], "main_id": 9910001})[0][2]["success"], 0)
        # 9000005 tasks 1..3 & final reward ("4") enforce prerequisites before unlocking
        self.assertEqual(self._call(11103, {"id": 9000005, "infos": [{"key": "get", "value": "1"}], "main_id": 900000})[0][2]["success"], 0)
        self.assertEqual(self._call(11103, {"id": 9000005, "infos": [{"key": "get", "value": "4"}], "main_id": 900000})[0][2]["success"], 0)
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st.setdefault("role", {}).update({"open_day": 2, "fb_id": 401010070}),
                st.setdefault("tasks", {}).setdefault("daily_progress", {}).__setitem__("fb_pass", 70),
            ),
        )
        self.assertEqual(call_mw(11002, {"id": 199})[0][2]["success"], 1)
        for k in ("1", "2", "3"):
            self.assertEqual(self._call(11103, {"id": 9000005, "infos": [{"key": "get", "value": k}], "main_id": 900000})[0][2]["success"], 1)
        self.assertEqual(self._call(11103, {"id": 9000005, "infos": [{"key": "get", "value": "4"}], "main_id": 900000})[0][2]["success"], 1)
        self.assertEqual(self._call(11103, {"id": 9000005, "infos": [{"key": "get", "value": "4"}], "main_id": 900000})[0][2]["success"], 0)

        # 3) Free local pay bypass via 11002 unlocks 9000007 (1-yuan pack, grants 200 jade award) & pushes 31102 for 3000401 (501);
        # P1-6: 11103 generic label rejects paid direct-buy tiers (recharge_id > 0) like 3000401 while allowing free packs
        self.assertEqual(self._call(11103, {"id": 3000401, "infos": [{"key": "get", "value": "1"}], "main_id": 3000000})[0][2]["success"], 0)
        self.assertEqual(self._call(11103, {"id": 9000007, "infos": [{"key": "get", "value": "1"}], "main_id": 900000})[0][2]["success"], 0)
        pkts_501 = call_mw(11002, {"id": 501})
        self.assertEqual(pkts_501[0][2]["success"], 1)
        self.assertTrue(any(m == 31102 and d.get("id") == 3000401 for _, m, d in pkts_501))
        jade_b4_907 = int(player_state.load_player(self.uid)["currencies"].get("200000003", 0))
        pkts_907 = call_mw(11002, {"id": 9000007})
        self.assertEqual(pkts_907[0][2]["success"], 1)
        self.assertGreaterEqual(int(player_state.load_player(self.uid)["currencies"].get("200000003", 0)), jade_b4_907 + 200)
        self.assertEqual(self._call(11103, {"id": 9000007, "infos": [{"key": "get", "value": "1"}], "main_id": 900000})[0][2]["success"], 1)

        # 4) Phone-bind local bypass 8900201 succeeds once, rejects duplicate
        self.assertEqual(self._call(11103, {"id": 8900201, "infos": [{"key": "get", "value": "1"}], "main_id": 10000})[0][2]["success"], 1)
        self.assertEqual(self._call(11103, {"id": 8900201, "infos": [{"key": "get", "value": "1"}], "main_id": 10000})[0][2]["success"], 0)

        # 5) 11116 JieriBoss uses FIGHT_TYPE 435 and caps at 5/day; 11125 blocks future day; 19805 blocks replay & bogus stage_id
        for _ in range(5):
            r_jb = self._call(11116, {"act_id": 1001, "from": {"form_id": 1, "form_list": []}})
            f_pkt = next(d for _, m, d in r_jb if m == 50001)
            self.assertTrue(str(f_pkt["id"]).startswith("435"))
        r_jb_cap = self._call(11116, {"act_id": 1001, "from": {"form_id": 1, "form_list": []}})
        self.assertFalse(any(m == 50001 for _, m, _ in r_jb_cap))
        self.assertEqual(self._call(11125, {"main_id": 1, "day": 99})[0][2]["state"], 0)
        r_x1 = self._call(19805, {"type": 2, "id": 1})
        self.assertEqual(r_x1[0][2]["id"], 2)
        self.assertEqual(r_x1[0][2]["award"], 0)  # advanced to uncleared stage 2 (does not lock next stage)
        self.assertIn(50006, [m for _, m, _ in r_x1])
        r_x1_dup = self._call(19805, {"type": 2, "id": 1})
        self.assertEqual(r_x1_dup[0][2]["id"], 2)
        self.assertNotIn(50006, [m for _, m, _ in r_x1_dup])
        r_x_bad = self._call(19805, {"type": 2, "id": 99999})
        self.assertEqual(r_x_bad[0][2]["award"], 0)
        self.assertNotIn(50006, [m for _, m, _ in r_x_bad])

        # 6) 11144 validates activityConfig membership & real 3000101 level=15 tier=1 eligibility; 11152 / 11145 reject invalid <=0 IDs
        self.assertEqual(call_mw(11144, {"id": 0, "infos": []})[0][2]["success"], 0)
        self.assertEqual(call_mw(11144, {"id": 99999999, "infos": []})[0][2]["success"], 0)
        player_state.mutate_player(self.uid, lambda st: st.setdefault("role", {}).__setitem__("level", 15))
        self.assertEqual(call_mw(11144, {"id": 3000101, "main_id": 3000000, "infos": [{"key": "get", "value": "1"}]})[0][2]["success"], 1)
        self.assertEqual(call_mw(11152, {"playerid": "10001", "type": 0, "num": 1})[0][2]["success"], 0)
        self.assertEqual(call_mw(11152, {"playerid": "10001", "type": 1, "num": 99})[0][2]["success"], 0)
        self.assertFalse(any(m == 50006 for _, m, _ in call_mw(11145, {"code": 0, "address": "", "user_name": "", "tel": ""})))

        # 7) Weekly (limit_type==1, slot 1) & Monthly (limit_type==2, slot 11) privilege pack resets + 11115 daily reset (P2-5)
        self.assertEqual(call_mw(11006, {"key": "1"})[0][2]["success"], 1)
        self.assertEqual(call_mw(11006, {"key": "1"})[0][2]["success"], 0)
        self.assertEqual(call_mw(11006, {"key": "11"})[0][2]["success"], 1)
        self.assertEqual(call_mw(11006, {"key": "11"})[0][2]["success"], 0)
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("welfare", {}).update({
                "last_reset_day": "2000-01-01",
                "last_reset_week": "2000-W01",
                "last_reset_month": "2000-01",
            }),
        )
        # 11115 query previews cross-day reset in memory (R21A P1-1: pure read-only, 0 disk writes); 11116 persists reset on fight
        jb_q = self._call(11115, {"act_id": 1001})[0][2]
        self.assertEqual(jb_q["act_id"], 1001)
        self.assertEqual(call_mw(11006, {"key": "1"})[0][2]["success"], 1)
        self.assertEqual(call_mw(11006, {"key": "11"})[0][2]["success"], 1)
        self.assertTrue(any(m == 50001 for _, m, _ in self._call(11116, {"act_id": 1001, "from": {"form_id": 1, "form_list": []}})))
        self.assertEqual(int((((player_state.load_player(self.uid).get("tasks") or {}).get("jieri_boss") or {}).get("1001") or {}).get("count", -1)), 1)

    def test_r10_domain_d_real_save_replay(self) -> None:
        """Read-only clone replay of real save_shjtest.json across R10 Domains A/B/C without modifying original save."""
        import json
        from handlers import mail_welfare_handlers, partner_handlers, pvp_handlers

        real_save_path = os.path.join(os.path.dirname(__file__), "save_shjtest.json")
        with open(real_save_path, "r", encoding="utf-8") as f:
            real_data = json.load(f)
        real_data["uid"] = self.uid
        player_state.save_player(self.uid, real_data)

        pvp_h: dict[int, Any] = {}
        pvp_handlers.register(pvp_h)
        part_h: dict[int, Any] = {}
        partner_handlers.register(part_h)
        mw_h: dict[int, Any] = {}
        mail_welfare_handlers.register(mw_h)

        # A) PVP daily reset on query + official FIGHT_TYPE + Ladder ext + KingWar teams
        player_state.mutate_player(self.uid, lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2000-01-01"))
        pkts_ar = pvp_h[11901](self.sess, b"")
        self.assertGreaterEqual(proto_schema.decode_by_id(31901, pkts_ar[0][2])["freenum"], 3)
        pkts_ld = pvp_h[13103](self.sess, proto_schema.encode_by_id(13103, {"type": 1, "playerid": "rob_1001", "rank": 90}))
        ld_fight = proto_schema.decode_by_id(50001, next(b for _, m, b in pkts_ld if m == 50001))
        self.assertTrue(str(ld_fight["id"]).startswith("409"))
        self.assertEqual(len(ld_fight.get("ext") or []), 2)
        pkts_kw = pvp_h[17312](self.sess, b"")
        kw_teams = {proto_schema.decode_by_id(50005, b)["team"] for _, m, b in pkts_kw if m == 50005}
        self.assertTrue({54, 55, 56, 57, 58, 59}.issubset(kw_teams))

        # B) Partner growth guards on real save (nonexistent p_uid rejected, real p_uid works)
        pkts_tb = part_h[10261](self.sess, proto_schema.encode_by_id(10261, {"type": 1, "infos": "1_1_0", "uid": "no_such_pet", "addId": "1001"}))
        self.assertEqual(proto_schema.decode_by_id(50022, next(b for _, m, b in pkts_tb if m == 50022))["success"], 0)
        first_p = str(player_state.load_player(self.uid)["partners"][0]["uid"])
        pkts_tok = part_h[10261](self.sess, proto_schema.encode_by_id(10261, {"type": 1, "infos": "1_1_0", "uid": first_p, "addId": "1001"}))
        self.assertEqual(proto_schema.decode_by_id(50022, next(b for _, m, b in pkts_tok if m == 50022))["success"], 1)

        # C) Free local pay bypass & bogus activity rejection on real save
        pkts_buy = mw_h[11002](self.sess, proto_schema.encode_by_id(11002, {"id": 501}))
        self.assertEqual(proto_schema.decode_by_id(31002, pkts_buy[0][2])["success"], 1)
        self.assertEqual(self._call(11103, {"id": 99999999, "infos": [{"key": "get", "value": "1"}], "main_id": 900000})[0][2]["success"], 0)

    def test_r12_domain_bc_window_configs_and_protocols(self) -> None:
        """Round 12 Domains B/C: Fame rank visualize params, WorldTiger lists/level clamp, HHMW publicity & mock_center configs."""
        import json
        import config_loader
        import mock_center

        vis_cfg = config_loader.get_table("visualizeConfig") or {}
        prop_cfg = config_loader.get_table("propConfig") or {}

        # 1) HouseFameRankWindow: 11701 type=12/14 must return valid visualizeConfig IDs in params
        for rtype in (12, 14):
            res_rk = self._call(11701, {"type": rtype, "same_id": 0, "force": 0})[0][2]
            self.assertGreater(len(res_rk["rank_list"]), 0)
            for row in res_rk["rank_list"][:5]:
                self.assertIn(str(row["params"]), vis_cfg, f"rank_type={rtype} params={row['params']} missing in visualizeConfig")

        # 2) WorldTigerWindow: 13422 lists must be 'name_cid' with valid propConfig cid, and level_num clamped to 1..27
        player_state.mutate_player(self.uid, lambda st: st.setdefault("role", {}).__setitem__("level", 250))
        res_tg = self._call(13422, {})[0][2]
        self.assertGreaterEqual(int(res_tg["level_num"]), 1)
        self.assertLessEqual(int(res_tg["level_num"]), 27)
        self.assertGreaterEqual(len(res_tg["lists"]), 1)
        for entry in res_tg["lists"]:
            parts = str(entry).split("_")
            self.assertEqual(len(parts), 2, f"WorldTiger list entry must be name_cid, got {entry!r}")
            self.assertIn(parts[1], prop_cfg, f"WorldTiger cid {parts[1]} missing in propConfig")

        # 3) HHMW_PUBLICITY_WINDOW: 11102 for act_id=8999998 returns underscore-free local image path
        res_hh = self._call(11102, {"id": 8999998, "main_id": 8999998})[0][2]
        self.assertGreaterEqual(len(res_hh["infos"]), 1)
        img_val = str(res_hh["infos"][0]["value"])
        self.assertEqual(img_val, "hhmw-pub.png")
        self.assertNotIn("_", img_val)

        # 3b) Battle-pass 11102 structured infos for 9000641 / 9000651 / 9000671 (locked -> unlocked via 11002)
        def _act_map(aid: int) -> dict:
            r = self._call(11102, {"id": aid, "main_id": aid})[0][2]
            return {kv["key"]: kv["value"] for kv in r.get("infos", [])}

        bp641_0 = _act_map(9000641)
        for req_k in ("level", "progress", "lock", "list_1", "list_2", "list_3"):
            self.assertIn(req_k, bp641_0)
        self.assertEqual(bp641_0["lock"], "0")
        for aid in (9000651, 9000671):
            bp_z0 = _act_map(aid)
            for req_k in ("level", "progress", "lock", "list_1", "list_2", "list_3"):
                self.assertIn(req_k, bp_z0)
            self.assertEqual(bp_z0["lock"], "0_0")
        # Buy 741 (9000641) + 751/755 (high) then 752/756 (super) via 11002 and verify lock state updates
        from handlers import mail_welfare_handlers
        mw_h: dict = {}
        mail_welfare_handlers.register(mw_h)
        for cid_hi in (741, 751, 755):
            pkts_hi = mw_h[11002](self.sess, proto_schema.encode_by_id(11002, {"id": cid_hi}))
            self.assertEqual(proto_schema.decode_by_id(31002, pkts_hi[0][2])["success"], 1)
        self.assertEqual(_act_map(9000641)["lock"], "1")
        self.assertEqual(_act_map(9000651)["lock"], "1_0")
        for cid_su in (752, 756):
            pkts_su = mw_h[11002](self.sess, proto_schema.encode_by_id(11002, {"id": cid_su}))
            self.assertEqual(proto_schema.decode_by_id(31002, pkts_su[0][2])["success"], 1)
        self.assertEqual(_act_map(9000651)["lock"], "1_1")
        self.assertEqual(_act_map(9000671)["lock"], "1_1")

        # 4) Verify all Round 12 Domain B/C synthetic config patches exist in mock_center.get_inject_html()
        inj = mock_center.get_inject_html()
        for tok in (
            'unlock: {"1": 1, "2": 1, "3": 1, "4": 1, "5": 1, "6": 1}',
            'effect_2: ["500000001", "500000001"]',
            'Config.addConfig("newStrategyConfig"',
            'Config.addConfig("dianFenaskConfig"',
            'promote_force: promoteForceDef',
            'sign: [1, "08:00:00"], pre_fight: [6, "20:00:00"]',
            'name_salary: fsNameSal',
            'map.activityConfig["9000641"]',
            '["9000651", "9000671"]',
            'map.activityConfig["8900201"]',
            'map.currencyConfig.girl_guide',
        ):
            self.assertIn(tok, inj, f"Missing R12 Domain B/C config token: {tok}")

        # 5) Real save_shjtest.json read-only clone replay
        real_save_path = os.path.join(os.path.dirname(__file__), "save_shjtest.json")
        with open(real_save_path, "r", encoding="utf-8") as f:
            real_data = json.load(f)
        real_data["uid"] = self.uid
        player_state.save_player(self.uid, real_data)
        rk12 = self._call(11701, {"type": 12, "same_id": 0, "force": 0})[0][2]
        self.assertIn(str(rk12["rank_list"][0]["params"]), vis_cfg)
        tg_real = self._call(13422, {})[0][2]
        self.assertLessEqual(int(tg_real["level_num"]), 27)
        self.assertIn(str(tg_real["lists"][0]).split("_")[1], prop_cfg)
        hh_real = self._call(11102, {"id": 8999998, "main_id": 8999998})[0][2]
        self.assertEqual(hh_real["infos"][0]["value"], "hhmw-pub.png")
        for aid in (9000641, 9000651, 9000671):
            bp_real = {kv["key"]: kv["value"] for kv in self._call(11102, {"id": aid, "main_id": aid})[0][2].get("infos", [])}
            self.assertIn("list_1", bp_real)
            self.assertIn("lock", bp_real)

    def test_r13a_guild_caps_vein_protect_jiujie_treasure_target_and_real_save(self) -> None:
        """R13 Track A: 11502/11852/11829/11822/11528/11850 caps, 18016 worship, 14801/14802, 3300211, 14613 + real save."""
        import json
        import re
        import config_loader

        head_cfg = config_loader.get_table("headConfig") or {}
        frame_cfg = config_loader.get_table("headFrameConfig") or {}
        vis_cfg = config_loader.get_table("visualizeConfig") or {}

        # 1) 11502 Personal info: valid positive + config clamping + negative out-of-range type_num
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st.setdefault("role", {}).update({"head": 99999999, "head_frame": 99999999, "level": 999}),
                st.setdefault("friends", {}).setdefault("blacklist", []).append("blk_901"),
            ),
        )
        p_self = self._call(11502, {"uid": "100001", "type_num": 0})[0][2]
        pmap = {kv["key"]: kv["value"] for kv in p_self["infos"]}
        self.assertIn(pmap["head"], head_cfg)
        self.assertEqual(pmap["icon"], pmap["head"])
        self.assertIn(pmap["head_frame"], frame_cfg)
        self.assertLessEqual(int(pmap["level"]), 300)
        p_blk = {kv["key"]: kv["value"] for kv in self._call(11502, {"uid": "blk_901", "type_num": 0})[0][2]["infos"]}
        self.assertEqual(p_blk["is_blacklist"], "1")
        # Negative: out-of-range type_num rejected cleanly
        self.assertEqual(self._call(11502, {"uid": "100001", "type_num": 99})[0][2]["infos"], [])

        # 2) 11852 Weimian Tower Buff & 11850 5-field boss format: +2% per stack, 20 jade, capped at 20%
        player_state.mutate_player(
            self.uid,
            lambda st: (
                player_state.modify_currency(st, 200000003, 5000),
                st.setdefault("xianmai", {})["tower_buffs"].clear() if isinstance(st.get("xianmai", {}).get("tower_buffs"), list) else st.setdefault("xianmai", {}).__setitem__("tower_buffs", []),
            ),
        )
        # Negative: invalid btype rejected with 0 deduction
        j_b4 = int(player_state.get_currency(player_state.load_player(self.uid), 200000003))
        r_bad_tb = self._call(11852, {"type": 99})[0][2]
        self.assertEqual(r_bad_tb["buffnum"], 0)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000003)), j_b4)
        # Positive: 10 stacks reach 20% cap (deducts 10 * 20 = 200 jade)
        for step in range(1, 11):
            rb = self._call(11852, {"type": 1})[0][2]
            self.assertEqual(rb["buffnum"], step * 2)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000003)), j_b4 - 200)
        # Negative: 11th call at 20% cap rejected with 0 jade deducted
        j_cap = int(player_state.get_currency(player_state.load_player(self.uid), 200000003))
        rb_cap = self._call(11852, {"type": 1})[0][2]
        self.assertEqual(rb_cap["buffnum"], 20)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000003)), j_cap)
        # 11851 echoes capped buffnum=20; 11850 returns 5 five-field bosses
        self.assertEqual(self._call(11851, {"chapter": 1, "boss": 1})[0][2]["buffnum"], 20)
        b50_parts = self._call(11850, {"id": 1})[0][2]["infos"].split("_")
        self.assertEqual(len(b50_parts), 5)
        self.assertEqual(len(b50_parts[0].split("#")), 5)

        # 3) 11829 Guild Boss Buff (cap 20%) & 11822 Guild Boss Buy (cap buy_num=4 + daily reset)
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("guild", {}).update({"buff_num": 18, "boss_buy_num": 0}),
        )
        j_g0 = int(player_state.get_currency(player_state.load_player(self.uid), 200000003))
        self.assertEqual(self._call(11829, {})[0][2]["buffnum"], 20)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000003)), j_g0 - 20)
        # At 20% cap: no further deduction
        self.assertEqual(self._call(11829, {})[0][2]["buffnum"], 20)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000003)), j_g0 - 20)
        # 11822 buys 4 times (20+30+40+60=150 jade), 5th rejected (suc=0)
        j_b0 = int(player_state.get_currency(player_state.load_player(self.uid), 200000003))
        for _ in range(4):
            self.assertEqual(self._call(11822, {})[0][2]["suc"], 1)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000003)), j_b0 - 150)
        self.assertEqual(self._call(11822, {})[0][2]["suc"], 0)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000003)), j_b0 - 150)

        # 4) 11528 Personal Star (P1-2): 3-segment equip#timer#star, 1->2..->5 cap, + 11504 readback for types 2/4/6
        player_state.mutate_player(self.uid, lambda st: player_state.modify_currency(st, 200000002, 500000))
        self.assertEqual(self._call(11528, {"type": 99, "cid": "60300001"})[0][2]["info"]["value"], "0#0#0")
        self.assertEqual(self._call(11528, {"type": 1, "cid": "bad_id"})[0][2]["info"]["value"], "0#0#0")
        for st_lv in range(2, 6):
            rs = self._call(11528, {"type": 4, "cid": "60300001"})[0][2]
            parts_s = rs["info"]["value"].split("#")
            self.assertEqual(len(parts_s), 3)
            self.assertIn(parts_s[0], ("1", "2"))
            self.assertEqual(parts_s[1], "-1")
            self.assertEqual(parts_s[2], str(st_lv))
        g_star_cap = int(player_state.get_currency(player_state.load_player(self.uid), 200000002))
        rs_cap = self._call(11528, {"type": 4, "cid": "60300001"})[0][2]
        self.assertEqual(rs_cap["info"]["value"].split("#")[2], "5")
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000002)), g_star_cap)
        # 11504 readback for type=4 (title), type=2 (headframe), type=6 (mainlook)
        h4_after = {kv["key"]: kv["value"] for kv in self._call(11504, {"type": 4})[0][2]["head_list"]}
        self.assertEqual(h4_after["60300001"].split("#")[2], "5")
        # Equip 60100001 first so equip_state == "2", then verify 11528 + 11504 readback
        self._call(11505, {"type": 2, "uid": "60100001"})
        rs_f2 = self._call(11528, {"type": 2, "cid": "60100001"})[0][2]
        self.assertEqual(rs_f2["info"]["value"], "2#0#2")
        h2_after = {kv["key"]: kv["value"] for kv in self._call(11504, {"type": 2})[0][2]["head_list"]}
        self.assertEqual(h2_after["60100001"], "2#0#2")
        rs_m6 = self._call(11528, {"type": 6, "cid": "60500001"})[0][2]
        self.assertEqual(rs_m6["info"]["value"], "2#-1#2")
        h6_after = {kv["key"]: kv["value"] for kv in self._call(11504, {"type": 6})[0][2]["head_list"]}
        self.assertEqual(h6_after["60500001"], "60500001#2#2")

        # 5) 18016 Vein Protect Worship (P1-1): real client "<slot>_<uid>" positive + mismatch negative + daily reset
        vp0 = self._call(18016, {"msg": 1})[0][2]
        self.assertEqual(len(vp0["infos"]), 3)
        for row in vp0["infos"]:
            parts = row["value"].split("_")
            self.assertEqual(len(parts), 5)
            self.assertIn(parts[2], vis_cfg)
            self.assertEqual(parts[3], "1")
        my_pid = str((player_state.load_player(self.uid).get("role") or {}).get("player_id", "100001")).replace("_", "")
        j_v0 = int(player_state.get_currency(player_state.load_player(self.uid), 200000003))
        # Negative: mismatched "<slot>_<wronguid>" rejected with 0 reward and canZan unchanged
        self._call(18016, {"msg": 2, "uid": "0_wronguid"})
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000003)), j_v0)
        self.assertEqual(self._call(18016, {"msg": 1})[0][2]["infos"][0]["value"].split("_")[3], "1")
        # Positive: real client "<slot>_<uid>" ("0_<my_uid>" and "1_900001") succeeds once each
        vp_ok = self._call(18016, {"msg": 2, "uid": f"0_{my_pid}"})
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000003)), j_v0 + 20)
        self.assertEqual(vp_ok[0][2]["infos"][0]["value"].split("_")[3], "0")
        vp_ok1 = self._call(18016, {"msg": 2, "uid": "1_900001"})
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000003)), j_v0 + 40)
        self.assertEqual(vp_ok1[0][2]["infos"][0]["value"].split("_")[3], "0")
        # Duplicate same-day worship rejected (no extra jade) + invalid slot rejected
        self._call(18016, {"msg": 2, "uid": f"0_{my_pid}"})
        self._call(18016, {"msg": 2, "uid": "99"})
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000003)), j_v0 + 40)
        # Daily rollover resets worship eligibility
        player_state.mutate_player(self.uid, lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2000-01-01"))
        vp_reset = self._call(18016, {"msg": 1})[0][2]
        self.assertEqual(vp_reset["infos"][0]["value"].split("_")[3], "1")
        self.assertEqual(vp_reset["infos"][1]["value"].split("_")[3], "1")

        # 6) 14801/14802 Jiujie saiji_info format + 3300211 Treasure Target (P2-3) + 14613 FarmScoreRank (P2-2)
        self.assertRegex(self._call(14801, {"msg": 1})[0][2]["saiji_info"], r"^\d+_[^_]+_[^_]+$")
        self.assertRegex(self._call(14802, {"msg": 1, "sidhe_id": "1"})[0][2]["saiji_info"], r"^\d+_[^_]+_[^_]+$")
        tt_info = {kv["key"]: kv["value"] for kv in self._call(11102, {"id": 3300211, "main_id": 3300010})[0][2]["infos"]}
        self.assertEqual(tt_info["left"], "10#10#5#1")
        self.assertEqual(len(tt_info["right"].split("#")), 3)
        self.assertEqual(self._call(11103, {"id": 3300211, "infos": [{"key": "get", "value": "1"}], "main_id": 3300010})[0][2]["success"], 1)
        tt_after = {kv["key"]: kv["value"] for kv in self._call(11102, {"id": 3300211, "main_id": 3300010})[0][2]["infos"]}
        self.assertEqual(tt_after["left"], "0#10#4#0")
        self.assertEqual(self._call(11103, {"id": 3300211, "infos": [{"key": "get", "value": "1"}], "main_id": 3300010})[0][2]["success"], 0)
        self.assertEqual(self._call(11103, {"id": 3300211, "infos": [{"key": "get", "value": "2"}], "main_id": 3300010})[0][2]["success"], 1)
        self.assertEqual(self._call(11103, {"id": 3300211, "infos": [{"key": "get", "value": "99"}], "main_id": 3300010})[0][2]["success"], 0)
        fr3 = self._call(14613, {"type": 3})[0][2]["farm_ranks"]
        self.assertEqual(fr3[0]["rank"], 0)
        for row in fr3:
            self.assertRegex(row["name"], r"^[^_]+_\d+$")

        # 7) Read-only clone replay of real save_shjtest.json
        real_save_path = os.path.join(os.path.dirname(__file__), "save_shjtest.json")
        with open(real_save_path, "r", encoding="utf-8") as f:
            real_data = json.load(f)
        real_data["uid"] = self.uid
        player_state.save_player(self.uid, real_data)
        self.assertIn({kv["key"]: kv["value"] for kv in self._call(11502, {"uid": "100001", "type_num": 0})[0][2]["infos"]}["head"], head_cfg)
        self.assertEqual(len(self._call(18016, {"msg": 1})[0][2]["infos"]), 3)
        self.assertRegex(self._call(14801, {"msg": 1})[0][2]["saiji_info"], r"^\d+_[^_]+_[^_]+$")
        self.assertEqual(len(self._call(11850, {"id": 1})[0][2]["infos"].split("_")), 5)
        self.assertEqual(self._call(14613, {"type": 3})[0][2]["farm_ranks"][0]["rank"], 0)

    def test_r14a_protocol_formats_idempotency_caps_resets_and_real_save(self) -> None:
        """R14 Track A: 11835/11843 _ format, 11701 Pantheon params, 18809/18810 3-field & onekey, 18115/18118-18120, 12712/19108/11839/19604 guards + real save."""
        import json

        # 1) 11835 MotorcadeRank & 11843 XianMaiRank: underscore-delimited rank_name_score
        r11835 = self._call(11835, {"index": 0})[0][2]
        self.assertEqual(len(r11835["my_rank"].split("_")), 3)
        self.assertEqual(len(r11835["ranks"][0].split("_")), 3)
        r11843_p = self._call(11843, {"type": 1})[0][2]
        r11843_g = self._call(11843, {"type": 2})[0][2]
        self.assertEqual(len(r11843_p["my_rank"].split("_")), 3)
        self.assertEqual(len(r11843_g["my_rank"].split("_")), 3)

        # 2) 11701 Pantheon rank (103/104): params == "<ts>_<chap>_<node>" with valid epoch ts
        for rtype in (103, 104):
            rl = self._call(11701, {"type": rtype, "same_id": 0, "force": 0})[0][2]["rank_list"]
            self.assertGreater(len(rl), 0)
            parts = str(rl[0]["params"]).split("_")
            self.assertEqual(len(parts), 3)
            self.assertGreater(int(parts[0]), 1_700_000_000)
            self.assertGreaterEqual(int(parts[1]), 1)
            self.assertGreaterEqual(int(parts[2]), 1)

        # 3) 18809 / 18810 FeiSheng Task: 3-field taskId#state#count, real "<chap>#<tid>", cross-chapter rejected, dup rejected, one-key "0" claims rest
        fs0 = {kv["key"]: kv["value"] for kv in self._call(18809, {"msg": 1})[0][2]["infos"]}
        self.assertEqual(fs0["1"], "101#1#1_102#1#1")
        self.assertNotIn(50006, [m for _, m, _ in self._call(18810, {"award_key": "999"})])
        self.assertNotIn(50006, [m for _, m, _ in self._call(18810, {"award_key": "2#101"})])
        self.assertIn(50006, [m for _, m, _ in self._call(18810, {"award_key": "1#101"})])
        self.assertNotIn(50006, [m for _, m, _ in self._call(18810, {"award_key": "1#101"})])
        self.assertNotIn(50006, [m for _, m, _ in self._call(18810, {"award_key": "101"})])
        self.assertIn(50006, [m for _, m, _ in self._call(18810, {"award_key": "102"})])
        # One-key claim "0" claims remaining 2 tasks (201, 301) once, then idempotent
        self.assertIn(50006, [m for _, m, _ in self._call(18810, {"award_key": "0"})])
        self.assertNotIn(50006, [m for _, m, _ in self._call(18810, {"award_key": "0"})])
        fs1 = {kv["key"]: kv["value"] for kv in self._call(18809, {"msg": 1})[0][2]["infos"]}
        self.assertEqual(fs1["1"], "101#2#1_102#2#1")
        self.assertEqual(fs1["2"], "201#2#1")
        self.assertEqual(fs1["3"], "301#2#1")

        # 4) 18115 Tbfyz guan_wave format, 18118 type=1/2 upgrade + cap at 10, 18119 safe xianzhi_id, 18120 daily guard without floor mutation + rollover
        tb15 = self._call(18115, {"msg": 1})[0][2]
        self.assertRegex(tb15["record"], r"^\d+_\d+$")
        player_state.mutate_player(self.uid, lambda st: st.setdefault("fszc", {}).update({"fst_floor": 1, "xianzhi_lv": 1, "fst_get_today": False, "xianzhi_id": 1}))
        f19 = self._call(18119, {"type": 1})[0][2]
        self.assertEqual(f19["xianzhi_id"], 0)
        self.assertEqual(f19["day_gift"], 1)
        g20_1 = self._call(18120, {"type": 1})
        self.assertEqual(g20_1[0][2]["suc"], 1)
        self.assertIn(50006, [m for _, m, _ in g20_1])
        # Daily salary claim must NOT tamper with fst_floor/xianzhi_lv
        self.assertEqual(self._call(18119, {"type": 1})[0][2]["xianzhi_lv"], 1)
        g20_2 = self._call(18120, {"type": 1})
        self.assertEqual(g20_2[0][2]["suc"], 0)
        self.assertNotIn(50006, [m for _, m, _ in g20_2])
        self.assertEqual(self._call(18119, {"type": 1})[0][2]["day_gift"], 0)
        # Real client 18118 type=1 upgrades xianzhi_lv and pushes power sync; cap at 10 returns suc=0 for both type=1 and type=2
        up18 = self._call(18118, {"type": 1})
        self.assertEqual(up18[0][2]["suc"], 1)
        self.assertEqual(up18[0][2]["xianzhi_lv"], 2)
        self.assertIn(50002, [m for _, m, _ in up18])
        player_state.mutate_player(self.uid, lambda st: st.setdefault("fszc", {}).update({"fst_floor": 10, "xianzhi_lv": 10}))
        self.assertEqual(self._call(18118, {"type": 1})[0][2]["suc"], 0)
        self.assertEqual(self._call(18118, {"type": 2})[0][2]["suc"], 0)
        player_state.mutate_player(self.uid, lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2000-01-01"))
        self.assertEqual(self._call(18119, {"type": 1})[0][2]["day_gift"], 1)
        self.assertEqual(self._call(18120, {"type": 1})[0][2]["suc"], 1)

        # 5) 12712 World Dianzhan & 19108 TianDao Get: duplicate/empty rejected with suc=0 + 12712 daily reset
        self.assertEqual(self._call(12712, {"playerid": ""})[0][2]["suc"], 0)
        self.assertEqual(self._call(12712, {"playerid": "bot_world_r14"})[0][2]["suc"], 1)
        self.assertEqual(self._call(12712, {"playerid": "bot_world_r14"})[0][2]["suc"], 0)
        player_state.mutate_player(self.uid, lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2000-01-01"))
        self.assertEqual(self._call(12712, {"playerid": "bot_world_r14"})[0][2]["suc"], 1)

        self.assertEqual(self._call(19108, {"dvdid": ""})[0][2]["suc"], 0)
        self.assertEqual(self._call(19108, {"dvdid": "td_r14_1"})[0][2]["suc"], 1)
        self.assertEqual(self._call(19108, {"dvdid": "td_r14_1"})[0][2]["suc"], 0)

        # 6) 11839 Motorcade Event daily cap (5/day) + guild rollover, 19604 New XianMai Buy cap (10/day) + rollover
        self.assertEqual(self._call(11839, {"event": 0})[0][2]["event"], -1)
        for _ in range(5):
            self.assertEqual(self._call(11839, {"event": 1})[0][2]["event"], 1)
        r_mc_cap = self._call(11839, {"event": 1})
        self.assertEqual(r_mc_cap[0][2]["event"], -1)
        self.assertNotIn(50006, [m for _, m, _ in r_mc_cap])
        player_state.mutate_player(self.uid, lambda st: st.setdefault("guild", {}).__setitem__("daily_reset_day", "2000-01-01"))
        self.assertEqual(self._call(11839, {"event": 1})[0][2]["event"], 1)

        player_state.mutate_player(self.uid, lambda st: (player_state.modify_currency(st, 200000003, 5000), st.setdefault("xianmai", {}).update({"attack_buy": 10, "rob_buy": 0})))
        self.assertEqual(self._call(19601, {"msg": 1})[0][2]["attack_buy"], 0)
        self.assertEqual(self._call(19601, {"msg": 1})[0][2]["rob_buy"], 10)
        j_pre = int(player_state.get_currency(player_state.load_player(self.uid), 200000003))
        r_cap = self._call(19604, {"type": 1})
        self.assertEqual(r_cap[0][2]["buy"], 0)
        self.assertNotIn(50002, [m for _, m, _ in r_cap])
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000003)), j_pre)
        player_state.mutate_player(self.uid, lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2000-01-01"))
        self.assertEqual(self._call(19601, {"msg": 1})[0][2]["attack_buy"], 10)
        r_ok = self._call(19604, {"type": 1})
        self.assertEqual(r_ok[0][2]["buy"], 9)
        self.assertIn(50002, [m for _, m, _ in r_ok])
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.uid), 200000003)), j_pre - 50)

        # 7) 11102 structured infos (9931002/3100304/8800001) & 18606 6-field team format
        mb_map = {kv["key"]: kv["value"] for kv in self._call(11102, {"id": 9931002, "main_id": 900000})[0][2]["infos"]}
        self.assertIn("exp", mb_map)
        self.assertTrue(mb_map["exp"].isdigit())
        self.assertIn("bonus", mb_map)
        self.assertEqual(len(mb_map["bonus"].split("_")), 5)
        self.assertIn("list_1", mb_map)
        self.assertEqual(len(mb_map["list_1"].split("#")), 5)
        tm_map = {kv["key"]: kv["value"] for kv in self._call(11102, {"id": 3100304, "main_id": 900000})[0][2]["infos"]}
        self.assertIn("times", tm_map)
        self.assertIn("change", tm_map)
        rb_infos = self._call(11102, {"id": 8800001, "main_id": 900000})[0][2]["infos"]
        self.assertEqual(len(rb_infos), 2)
        gj_teams = self._call(18606, {"msg": 1})[0][2]["team"]
        self.assertGreaterEqual(len(gj_teams), 1)
        self.assertGreaterEqual(len(str(gj_teams[0]).split("#")), 6)

        # 8) Read-only clone replay of real save_shjtest.json
        real_save_path = os.path.join(os.path.dirname(__file__), "save_shjtest.json")
        with open(real_save_path, "r", encoding="utf-8") as f:
            real_data = json.load(f)
        real_data["uid"] = self.uid
        player_state.save_player(self.uid, real_data)
        self.assertEqual(len(self._call(11835, {"index": 0})[0][2]["my_rank"].split("_")), 3)
        self.assertEqual(len(self._call(11843, {"type": 1})[0][2]["my_rank"].split("_")), 3)
        self.assertEqual(len(self._call(11701, {"type": 103, "same_id": 0, "force": 0})[0][2]["rank_list"][0]["params"].split("_")), 3)
        self.assertRegex(self._call(18115, {"msg": 1})[0][2]["record"], r"^\d+_\d+$")
        self.assertEqual(len(self._call(18809, {"msg": 1})[0][2]["infos"][0]["value"].split("_")[0].split("#")), 3)
        self.assertGreaterEqual(len(str(self._call(18606, {"msg": 1})[0][2]["team"][0]).split("#")), 6)

    def test_r15a_parent_child_dialog_protocols_lv1_and_real_save(self) -> None:
        """Verify R15A Farm/Xianmai/KingWar/TDHW child dialog protocols (positive/negative, lv1, read-only real save)."""
        import hashlib
        import json
        import config_loader

        # 1) Farm events (14604): invalid event IDs, non-digit timestamps, and legacy plain text are filtered out (P2-1)
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("farm", {}).__setitem__(
                "events",
                [
                    "今日灵田风调雨顺",
                    "99_0_道友_1_201000002_5_1700000000",
                    "1_0_道友_1_201000002_5_not_a_ts",
                ],
            ),
        )
        ev_res = self._call(14604, {"msg": 1})[0][2]
        self.assertGreaterEqual(len(ev_res["events_list"]), 1)
        parts = ev_res["events_list"][0].split("_")
        self.assertGreaterEqual(len(parts), 7)
        self.assertIn(parts[0], {"1", "2", "3", "4"})
        self.assertTrue(parts[-1].isdigit())

        # 2) Farm tasks (14608 / 14609): whitelist, progress gate, real failure state, legacy idempotency, daily/weekly reset (P1-1 & P1-2)
        t_res = self._call(14608, {"type": 1})[0][2]
        tabs_seen = set()
        for kv in t_res["task_list"]:
            tabs_seen.add(kv["key"])
            segs = kv["value"].split("#")
            self.assertEqual(len(segs), 3, f"Farm task value must have 3 '#'-parts: {kv}")
            self.assertTrue(all(s.isdigit() for s in segs))
        self.assertEqual(tabs_seen, {"1", "2"})

        # Negative: out-of-whitelist & incomplete task must fail with real state=0 (never fake state=2)
        bad_wl = self._call(14609, {"id": 99, "cid": 1})[0][2]
        self.assertEqual(bad_wl["suc"], 0)
        self.assertEqual(bad_wl["task_item"]["value"], "1#0#0")
        incomplete = self._call(14609, {"id": 1, "cid": 1})[0][2]
        self.assertEqual(incomplete["suc"], 0)
        self.assertEqual(incomplete["task_item"]["value"], "1#0#0")

        # Complete daily harvest task (1, 1) via real 14602 plant + harvest, then claim once
        self._call(14602, {"type": 1, "land_list": "1", "playerid": "100001", "seed_id": "1"})
        self._call(14602, {"type": 2, "land_list": "1", "playerid": "100001"})
        t_ready = {
            (kv["key"], kv["value"].split("#")[0]): kv["value"]
            for kv in self._call(14608, {"type": 1})[0][2]["task_list"]
        }
        self.assertEqual(t_ready[("1", "1")], "1#1#1")
        com1 = self._call(14609, {"id": 1, "cid": 1})[0][2]
        self.assertEqual(com1["suc"], 1)
        self.assertEqual(com1["task_item"]["value"], "1#2#1")
        # Duplicate claim rejected with real claimed state=2
        com2 = self._call(14609, {"id": 1, "cid": 1})[0][2]
        self.assertEqual(com2["suc"], 0)
        self.assertEqual(com2["task_item"]["value"], "1#2#1")

        # Legacy save bare claimed id ("2") idempotency
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st["farm"]["tasks"].setdefault("claimed", []).append("2"),
                st["farm"]["tasks"].__setitem__("plant_day", 2),
            ),
        )
        com_leg = self._call(14609, {"id": 1, "cid": 2})[0][2]
        self.assertEqual(com_leg["suc"], 0)
        self.assertEqual(com_leg["task_item"]["value"], "2#2#2")

        # Complete weekly shop task (2, 2) via 14607 (3 buys), then verify daily vs weekly rollover
        self._call(14607, {"id": 1, "num": 3})
        com_wk = self._call(14609, {"id": 2, "cid": 2})[0][2]
        self.assertEqual(com_wk["suc"], 1)
        self.assertEqual(com_wk["task_item"]["value"], "2#2#3")

        # Daily rollover resets tab 1 (including legacy bare "2") & daily counts, keeps weekly tab 2 claimed
        player_state.mutate_player(self.uid, lambda st: st["farm"]["tasks"].__setitem__("reset_day", "2000-01-01"))
        after_day = {
            (kv["key"], kv["value"].split("#")[0]): kv["value"]
            for kv in self._call(14608, {"type": 1})[0][2]["task_list"]
        }
        self.assertEqual(after_day[("1", "1")], "1#0#0")
        self.assertEqual(after_day[("1", "2")], "2#0#0")
        self.assertEqual(after_day[("2", "2")], "2#2#3")

        # Weekly rollover resets tab 2 & weekly counts
        player_state.mutate_player(self.uid, lambda st: st["farm"]["tasks"].__setitem__("reset_week", "2000-W01"))
        after_wk = {
            (kv["key"], kv["value"].split("#")[0]): kv["value"]
            for kv in self._call(14608, {"type": 1})[0][2]["task_list"]
        }
        self.assertEqual(after_wk[("2", "2")], "2#0#0")

        # Vein explore (18003) 4-field area & 3-field boxes format (0 undefined in VeinExploreView)
        ve_res = self._call(18003, {"msg": 1})[0][2]
        self.assertEqual(len(ve_res["area"].split("_")), 4)
        self.assertEqual(ve_res["event"], "")
        self.assertGreaterEqual(len(ve_res["boxes"]), 1)
        self.assertEqual(len(ve_res["boxes"][0]["value"].split("_")), 3)

        # 3) Rank formats for TDHW (63), NewXianmai (66/67), KingWar (69/70)
        for rtype, expected_parts in ((63, 2), (66, 2), (69, 5), (70, 5)):
            r_data = self._call(11701, {"type": rtype, "same_id": 0, "force": 0})[0][2]
            self.assertGreaterEqual(len(r_data["rank_list"]), 5)
            for row in r_data["rank_list"][:3]:
                segs = row["params"].split("_")
                self.assertEqual(len(segs), expected_parts, f"rank_type={rtype} params={row['params']}")
                self.assertNotIn("NaN", row["params"])
            self.assertEqual(len(r_data["my_rank"]["params"].split("_")), expected_parts)

        # NewXianmai guild tab (67): name="<guild>_<leader>_<combat>" & "_"-delimited "k#v" params
        r67 = self._call(11701, {"type": 67, "same_id": 0, "force": 0})[0][2]
        for row in [r67["my_rank"], r67["rank_list"][0]]:
            name_segs = row["name"].split("_")
            self.assertEqual(len(name_segs), 3)
            self.assertTrue(name_segs[2].isdigit())
            pair_segs = row["params"].split("_")
            self.assertGreaterEqual(len(pair_segs), 2)
            for pair in pair_segs:
                self.assertEqual(len(pair.split("#")), 2)

        # 4) TDHW Guess (19103): all head IDs exist in headConfig (not visualizeConfig 602xxxxx)
        head_cfg = config_loader.get_table("headConfig") or {}
        g_res = self._call(19103, {"msg": 1})[0][2]
        self.assertGreaterEqual(len(g_res["infos"]), 2)
        for ent in g_res["infos"]:
            self.assertIn(str(ent["head"]), head_cfg, f"TDHW guess head {ent['head']} missing from headConfig")

        # 5) Level-1 fresh account boundary
        player_state.mutate_player(
            self.uid,
            lambda st: st["role"].update({"level": 1, "exp": 0, "vip_level": 0, "fs_stage": 0}),
        )
        for rtype in (63, 66, 67, 69, 70):
            r_lv1 = self._call(11701, {"type": rtype, "same_id": 0, "force": 0})[0][2]
            self.assertGreaterEqual(len(r_lv1["rank_list"]), 1)
        self.assertGreaterEqual(len(self._call(14604, {"msg": 1})[0][2]["events_list"]), 1)
        self.assertGreaterEqual(len(self._call(14608, {"type": 1})[0][2]["task_list"]), 5)

        # 6) Read-only replay of real save_shjtest.json (without modifying save_shjtest.json)
        real_save_path = os.path.join(os.path.dirname(__file__), "save_shjtest.json")
        with open(real_save_path, "rb") as _rf:
            before_bytes = _rf.read()
        before_sha = hashlib.sha256(before_bytes).hexdigest()
        real_data = json.loads(before_bytes.decode("utf-8"))
        real_data["uid"] = self.uid
        player_state.save_player(self.uid, real_data)
        self.assertEqual(len(self._call(11701, {"type": 66, "same_id": 0, "force": 0})[0][2]["my_rank"]["params"].split("_")), 2)
        self.assertEqual(len(self._call(11701, {"type": 67, "same_id": 0, "force": 0})[0][2]["my_rank"]["name"].split("_")), 3)
        self.assertEqual(len(self._call(11701, {"type": 69, "same_id": 0, "force": 0})[0][2]["my_rank"]["params"].split("_")), 5)
        self.assertEqual(len(self._call(14604, {"msg": 1})[0][2]["events_list"][0].split("_")), 7)
        with open(real_save_path, "rb") as _rf2:
            after_sha = hashlib.sha256(_rf2.read()).hexdigest()
        self.assertEqual(before_sha, after_sha, "save_shjtest.json must never be modified")

    def test_r16a_live_power_sync_and_config_driven_a2_a3_handlers(self) -> None:
        """Verify R16 Track A: A1 live 50002/50004/50005 power sync, A2 config-driven rewards, and A3 UI fixes."""
        # Ensure ample currencies & owned artifact '1' for shenqi upgrade tests
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st.setdefault("currencies", {}).update(
                    {"200000002": 50_000_000, "200000003": 500_000, "200000007": 500_000}
                ),
                st.setdefault("artifact_state", {}).setdefault("owned", []).append("1")
                if "1" not in [str(x) for x in (st.get("artifact_state") or {}).get("owned", [])]
                else None,
            ),
        )

        # 1) A1: Every cultivation handler must recompute power AND push 50002 + 50004 + 50005
        a1_calls = [
            (12402, {"jiaid": "1"}),
            (12408, {"jiaid": "1", "counts": 2}),
            (12414, {"jiaid": 1, "up_type": 1, "use_num": 5}),
            (12802, {"camp": 1, "type": 2}),
            (16201, {"cid": 1, "action": 1, "count": 1}),
            (16402, {"cont": 10}),
            (17207, {"shenqi_id": 1}),
            (17208, {"shenqi_id": 1, "type": 1, "count": 10}),
            (18118, {"type": 1}),
            (20805, {"type": 1, "id": 1}),
            (11505, {"type": 4, "uid": "60300001"}),
            (11528, {"type": 1, "cid": "60001312"}),
            (14505, {"id": "1"}),
            (14612, {"type": 1, "id": 1, "cid": 1, "count": 2}),
            (15402, {"msg": 5}),
        ]
        prev_combat = player_state.recompute_all_powers(player_state.load_player(self.uid))
        for mid, payload in a1_calls:
            pkts = self._call(mid, payload)
            res_ids = {p[1] for p in pkts}
            self.assertTrue({50002, 50004, 50005}.issubset(res_ids), f"Handler {mid} missing 50002/50004/50005 sync: {res_ids}")
            new_combat = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
            self.assertGreater(new_combat, prev_combat, f"Handler {mid} did not raise combat power ({prev_combat} -> {new_combat})")
            prev_combat = new_combat

        # 2) A2: Real config-driven / multi-item rewards & non-empty leaderboards
        # 11839 motorcade event reads guildRallyingConfig
        p_11839 = self._call(11839, {"event": 1})
        aw_11839 = next((p[2]["cid_list"] for p in p_11839 if p[1] == 50006), [])
        self.assertGreaterEqual(len(aw_11839), 2, "11839 should grant guildRallyingConfig multi-item rewards")

        # 11116 jieriboss reads bossstrikeConfig
        p_11116 = self._call(11116, {"act_id": 1})
        aw_11116 = next((p[2]["cid_list"] for p in p_11116 if p[1] == 50006), [])
        self.assertGreaterEqual(len(aw_11116), 3, "11116 should grant bossstrikeConfig rewards + jade")

        # 13305 house box reads workConfig & increments fame + power
        p_13305 = self._call(13305, {})
        aw_13305 = next((p[2]["cid_list"] for p in p_13305 if p[1] == 50006), [])
        self.assertGreaterEqual(len(aw_13305), 4, "13305 should grant workConfig level-scaled rewards")

        # 18119 / 18120封神台 multi-player peers (len(playerid) >= 11 + real role_name) + scaled daily reward
        r_18119 = self._call(18119, {"type": 1})[0][2]
        self.assertGreaterEqual(len(r_18119["player"]), 3)
        for p_row in r_18119["player"]:
            self.assertGreaterEqual(len(str(p_row["playerid"])), 11, f"18119 playerid < 11: {p_row}")
        self.assertEqual(r_18119["player"][0]["name"], player_state.load_player(self.uid)["role"]["role_name"])
        p_18120 = self._call(18120, {})
        aw_18120 = next((p[2]["cid_list"] for p in p_18120 if p[1] == 50006), [])
        self.assertGreaterEqual(len(aw_18120), 4)

        # 21409神兵排行: pure numeric type_num, all season-1 index==1, params "<sid>_<zone>_<combat>"
        r_21409 = self._call(21409, {})[0][2]
        self.assertEqual(r_21409["type_num"], "1")
        self.assertGreaterEqual(len(r_21409["ranks"]), 4)
        zones_seen = set()
        for rk in r_21409["ranks"]:
            self.assertEqual(rk["index"], 1)
            segs = rk["params"].split("_")
            self.assertEqual(len(segs), 3)
            self.assertTrue(all(s.isdigit() and int(s) > 0 for s in segs))
            zones_seen.add(int(segs[1]))
        self.assertEqual(zones_seen, {1, 2, 3, 4})

        # 11526挂机角色列表: 4-part "<head>_<name>_<guild>_<combat>"
        r_11526 = self._call(11526, {})[0][2]
        self.assertGreaterEqual(len(r_11526["roles"]), 3)
        for role_str in [r_11526["mine"], *r_11526["roles"]]:
            segs = role_str.split("_")
            self.assertEqual(len(segs), 4, f"11526 role string must have 4 parts: {role_str}")
            self.assertTrue(segs[0].isdigit() and int(segs[0]) > 0)
            self.assertTrue(segs[3].isdigit() and int(segs[3]) > 0)

        # 11707神器榜 & 11708仙侣榜 multi-peer + unique keys even when skin_id==2 or non-list skins
        self._call(17102, {"type": 1, "uid_list": []})
        r_11707 = self._call(11707, {"type": 1})[0][2]
        self.assertGreaterEqual(len(r_11707["ranks"]), 4)
        player_state.mutate_player(self.uid, lambda st: st["xianlv"].__setitem__("skins", [{"skin_id": 2}]))
        r_11708 = self._call(11708, {"type": 1})[0][2]
        self.assertEqual(len(r_11708["ranks"]), 4)
        self.assertEqual(len({rk["key"] for rk in r_11708["ranks"]}), 4)
        self.assertGreaterEqual(int(r_11708["ranks"][0]["value"].split("_")[1]), 2000)
        player_state.mutate_player(self.uid, lambda st: st["xianlv"].__setitem__("skins", "corrupt_non_list"))
        r_11708_dirty = self._call(11708, {"type": 1})[0][2]
        self.assertEqual(len({rk["key"] for rk in r_11708_dirty["ranks"]}), 4)

        # P1-1: 11103 across ALL 717 activityConfig entries must never raise TypeError; 9000006 paid gift returns suc=0
        import config_loader
        act_cfg = config_loader.get_table("activityConfig") or {}
        r_9000006 = self._call(11103, {"id": 9000006, "value": "1"})
        self.assertEqual(r_9000006[0][2]["success"], 0)
        self.assertNotIn(50006, {p[1] for p in r_9000006})
        for act_k in sorted(act_cfg.keys()):
            if str(act_k).isdigit():
                pkts_a = self._call(11103, {"id": int(act_k), "value": "1"})
                self.assertIn(31103, [p[1] for p in pkts_a])

        # P1-5: 14711 farm guard awards separated by '_' (never ',')
        r_14711 = self._call(14711, {"chapter_id": 1, "pass_id": 1})[0][2]
        self.assertNotIn(",", r_14711["awards"])
        for seg in r_14711["awards"].split("_"):
            k_a, v_a = seg.split("#")
            self.assertTrue(k_a.isdigit() and v_a.isdigit())

        # P1-6: 12803 camp flag props must fold 2001/2002 into 1001/1002 and emit only [1001, 1002, 1004]
        r_12803 = self._call(12803, {"camp": 1})[0][2]
        prop_keys = [str(kv["key"]) for kv in r_12803["props"]]
        self.assertEqual(prop_keys, ["1001", "1002", "1004"])
        self.assertNotIn("2001", prop_keys)
        self.assertNotIn("2002", prop_keys)
        self.assertGreater(int(r_12803["props"][2]["value"]), 0)

        # P1-7: 11505 unequip title (uid="0") & 10402 update_team recompute combat accurately (diff == 0)
        c_with_title = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        pkts_untitle = self._call(11505, {"type": 4, "uid": "0"})
        self.assertTrue({50002, 50004, 50005}.issubset({p[1] for p in pkts_untitle}))
        st_untitle = player_state.load_player(self.uid)
        c_after_untitle = int(st_untitle["teams"]["1"]["combat"])
        self.assertLess(c_after_untitle, c_with_title)
        self.assertEqual(c_after_untitle, player_state.recompute_all_powers(st_untitle))

        # 10402 change team 1 to single partner -> breaks camp combination aura & recomputes combat (diff == 0)
        import mock_ws
        p_first = st_untitle["partners"][0]["uid"]
        p_first_power_before = int(st_untitle["partners"][0]["power"])
        raw_10402 = proto_schema.encode_by_id(
            10402,
            {"team": 1, "form_list": {"form_id": 1, "form_list": [{"key": "1", "value": p_first}], "jialiid": 0}},
        )
        pkts_team = mock_ws._handle_10402_team_change(self.sess, raw_10402)
        self.assertTrue({50002, 50004, 50005, 30402}.issubset({p[1] for p in pkts_team}))
        st_team = player_state.load_player(self.uid)
        self.assertEqual(len(st_team["teams"]["1"]["form_list"]), 1)
        p_first_power_after = int(next(p["power"] for p in st_team["partners"] if p["uid"] == p_first))
        self.assertLess(p_first_power_after, p_first_power_before)
        self.assertEqual(int(st_team["teams"]["1"]["combat"]), p_first_power_after)
        self.assertEqual(int(st_team["teams"]["1"]["combat"]), player_state.recompute_all_powers(st_team))
        # Also verify the pushed 50005 carries the exact recomputed combat
        p50005_body = next(b for _, m, b in pkts_team if m == 50005)
        self.assertEqual(int(proto_schema.decode_by_id(50005, p50005_body)["form"]["combat"]), int(st_team["teams"]["1"]["combat"]))

        # P2-3: 11848 type=1 query (6-tile board, no award), type=2 single-seat flip + idempotency, type=3 refresh
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("xianmai", {}).update({"flop_board": {}, "flopped_seats": [], "flop_refresh_today": 0, "items": 6}),
        )
        q_flop = self._call(11848, {"type": 1, "seat": 1})
        self.assertNotIn(50006, {p[1] for p in q_flop})
        self.assertEqual(q_flop[0][2]["info"], "1#0#0_2#0#0_3#0#0_4#0#0_5#0#0_6#0#0")
        f_flop = self._call(11848, {"type": 2, "seat": 2})
        self.assertIn(50006, {p[1] for p in f_flop})
        self.assertEqual(len(f_flop[0][2]["info"].split("_")), 6)
        self.assertNotEqual(f_flop[0][2]["info"].split("_")[1], "2#0#0")
        f_dup = self._call(11848, {"type": 2, "seat": 2})
        self.assertNotIn(50006, {p[1] for p in f_dup})
        f_ref = self._call(11848, {"type": 3, "seat": 1})
        self.assertNotIn(50006, {p[1] for p in f_ref})
        self.assertEqual(f_ref[0][2]["info"], "1#0#0_2#0#0_3#0#0_4#0#0_5#0#0_6#0#0")

        # 3) A3: Vein 18001 roles[].name includes "_<server_id>" so VeinMainWindow never renders "Sundefined"
        r_18001 = self._call(18001, {})[0][2]
        self.assertGreaterEqual(len(r_18001["roles"]), 2)
        for role_row in r_18001["roles"]:
            parts = str(role_row["name"]).split("_")
            self.assertEqual(len(parts), 2, f"Vein role name must be <name>_<sid>: {role_row['name']}")
            self.assertTrue(parts[1].isdigit())

    def test_r17a_shanhai_vein_farm_fish_guild_activities_ranks_and_tasks(self) -> None:
        """R17 Track A: Shanhai/Vein/Xianmai, Farm/Fish, Guild ecosystem, Activities, Ranks/Tasks/FuYuan depth & guards."""
        # 1) Shanhai World (18404/18406/18408/18410/18413/18701..18703)
        p0 = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        r18410 = self._call(18410, {"type": 1})[0][2]
        self.assertGreaterEqual(len(r18410["player_info"]), 8)
        self.assertGreaterEqual(len(self._call(18413, {"type": "1"})[0][2]["infos"]), 8)
        self._call(18702, {"cid": 1})
        self.assertEqual(self._call(18703, {"msg": 1})[0][2]["red_info"][0]["value"], 0)
        jade_bad = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        self._call(18702, {"cid": 6})  # unreached -> rejected
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000003"]), jade_bad)
        pkts_cave = self._call(18406, {"type": 1, "id": 1})
        self.assertTrue({38406, 38403, 50004, 50005}.issubset({m for _, m, _ in pkts_cave}))
        self.assertGreater(int(player_state.load_player(self.uid)["teams"]["1"]["combat"]), p0)
        self.assertEqual(self._call(18703, {"msg": 1})[0][2]["red_info"][0]["value"], 1)  # cid=2 unlocked

        # 2) Vein (18001/18005/18006/18009/18011/18013) & Xianmai (11843/11848/11849)
        self.assertGreaterEqual(len(self._call(18001, {"msg": 1})[0][2]["roles"]), 8)
        player_state.mutate_player(self.uid, lambda s: s.setdefault("vein", {}).update({"power": 0}))
        g0 = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        self._call(18005, {"msg": 1})
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), g0)
        j0 = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        self._call(18006, {"box_id": "999", "type": 1})
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000003"]), j0)
        pkts_18009 = self._call(18009, {"times": 2})
        self.assertIn(50002, {m for _, m, _ in pkts_18009})
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000003"]), j0 - 100)
        self.assertEqual(len(self._call(11843, {"type": 1})[0][2]["rank_list"]), 10)
        player_state.mutate_player(self.uid, lambda s: s.setdefault("xianmai", {}).update({"items": 0, "flop_board": {}, "flopped_seats": []}))
        g_xm = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        self._call(11848, {"type": 2, "seat": 1})
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), g_xm)

        # 3) Farm Altar & Fishpond power sync + 15406 strict validation
        pf0 = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self._call(14701, {"skill_id": "1", "type": 1})
        pf1 = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self._call(14701, {"skill_id": "2", "type": 1})
        pf2 = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self._call(14703, {"id": 1})
        pf3 = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self._call(14703, {"id": 1})
        pf4 = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self.assertTrue(pf0 < pf1 < pf2 < pf3 < pf4)
        self._call(15403, {"cid": 29400001})
        pf5 = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self._call(15403, {"cid": 29400001})  # star 1 -> 2
        pf6 = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        self.assertTrue(pf4 < pf5 < pf6)
        j_ft = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        self._call(15406, {"type": 2, "id": 999})
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000003"]), j_ft)

        # 4) Guild Ecosystem: 10 members, boss rank, active tasks, 3-tier redbags & 6-entry rank
        self._call(11802, {"guildname": "山海仙宗", "intype": 1, "demand": 1, "declaration": "hi"})
        pl = self._call(11812, {})[0][2]["players"]
        self.assertEqual(len(pl), 10)
        self.assertTrue(all(int(p["playerid"]) >= 11 for p in pl))
        self.assertGreaterEqual(len(self._call(11821, {"fubenid": "1"})[0][2]["ranks"]), 6)
        self._call(11829, {})
        self._call(11823, {"fubenid": "1", "type": 1})
        self._call(11816, {"juanid": "1"})
        self._call(11825, {"redid": "1"})
        tmap = {t["key"]: t["value"] for t in self._call(11813, {})[0][2]["tasks"]}
        self.assertGreaterEqual(tmap.get("2", 0), 1)
        self.assertGreaterEqual(tmap.get("4", 0), 1)
        self.assertGreaterEqual(tmap.get("7", 0), 1)
        self.assertGreaterEqual(tmap.get("8", 0), 1)
        self.assertEqual(self._call(11827, {"redid": "rb_preset_2"})[0][2]["suc"], 1)
        self.assertEqual(self._call(11827, {"redid": "rb_preset_2"})[0][2]["suc"], 0)
        self.assertEqual(len(self._call(11828, {})[0][2]["ranks"]), 6)

        # 5) Activities: all open_list non-fallback, real 9010201 & 9000401 & 3100304 & 9931002 & 10004 & 9900107
        p11101 = self._call(11101, {})[0][2]
        for grp in p11101["open_list"]:
            for sub in grp["value"]:
                aid = int(sub["key"])
                pkt_11102 = next(d for _, m, d in self._call(11102, {"id": aid, "main_id": int(grp["key"])}) if m == 31102)
                keys = [kv["key"] for kv in pkt_11102["infos"]]
                self.assertTrue(len(keys) > 0 and keys != ["day", "claimed"], f"fallback on {aid}")
        self.assertEqual(self._call(11103, {"id": 9010201, "infos": [{"key": "get", "value": "2"}], "main_id": 9910001})[0][2]["success"], 0)
        self._call(11103, {"id": 9010101, "infos": [{"key": "recruit", "value": "1"}], "main_id": 9910001})
        self.assertEqual(self._call(11103, {"id": 9010201, "infos": [{"key": "get", "value": "2"}], "main_id": 9910001})[0][2]["success"], 1)
        self.assertEqual(self._call(11103, {"id": 3100304, "infos": [{"key": "roll", "value": "1"}], "main_id": 900000})[0][2]["success"], 1)
        self.assertEqual(self._call(11103, {"id": 10004, "infos": [{"key": "get", "value": "1"}], "main_id": 10000})[0][2]["success"], 1)
        self.assertEqual(self._call(11103, {"id": 10004, "infos": [{"key": "get", "value": "1"}], "main_id": 10000})[0][2]["success"], 0)

        # 6) Ranks, Tasks, Achievements, FuYuan (P1-1: filter by num=campId, verify partnerConfig.camp == camp)
        import config_loader
        pc = config_loader.get_table("partnerConfig")
        for camp in (1, 2, 3, 4, 5):
            r5 = self._call(11705, {"type": 1, "num": camp, "force": 0})[0][2]["ranks"]
            self.assertGreaterEqual(len(r5), 6)
            self.assertEqual(len({x["key"] for x in r5}), len(r5))
            for ent in r5:
                cid_tok = ent["value"].split("_")[4]
                self.assertEqual(int(pc[cid_tok]["camp"]), camp)
        rl67 = self._call(11701, {"type": 67, "same_id": 0, "force": 1})[0][2]["rank_list"]
        self.assertTrue(all(not e["name"].startswith("山海宗") for e in rl67))
        player_state.mutate_player(self.uid, lambda s: s.setdefault("tasks", {}).update({"daily_claimed": [], "daily_active": 0, "daily_progress": {"2": 5, "9": 1}}))
        pkts_d0 = self._call(12502, {"idx": 0})
        d32501 = next(d for _, m, d in pkts_d0 if m == 32501)
        self.assertGreaterEqual(sum(1 for p in d32501["pro_list"] if p["value1"] == 1), 3)
        player_state.mutate_player(self.uid, lambda s: s.setdefault("tasks", {}).update({"fuyuan_claimed": [], "max_combat": 100000}))
        fy_aw0 = int(player_state.get_item_count(player_state.load_player(self.uid), 203001010))
        self._call(12507, {"cid": 999})
        self._call(12507, {"cid": 8})
        self.assertEqual(int(player_state.get_item_count(player_state.load_player(self.uid), 203001010)), fy_aw0)
        self._call(12507, {"cid": 1})
        self.assertEqual(int(player_state.get_item_count(player_state.load_player(self.uid), 203001010)), fy_aw0 + 1)

        # 7) R17 Rework: P0-1 (31849 unlocked -1#1), P0-2 (11103 paid & forged val=999999 blocked),
        #    P1-2 (endtimer relative seconds), P1-3 (38703 key 1001204), P1-4 (35406 3-seg grounds), P2-3 (11-digit NPC IDs)
        player_state.mutate_player(self.uid, lambda s: s.setdefault("xianmai", {}).update({"Tower_floor": 2, "tower_killed": ["1_1", "1_2"]}))
        t_segs = self._call(11849, {"type": 1})[0][2]["infos"].split("_")
        self.assertEqual(t_segs[0], "1#2#山海仙宗#-1#1")
        self.assertEqual(t_segs[-1], "3#0#暂无#-1#0")

        player_state.mutate_player(self.uid, lambda s: (
            s.setdefault("welfare", {}).update({"total_recharge_rmb": 0, "charge_bought": {}, "recharge_days": [], "month_cards": {}, "super_funds": {}, "growth_fund_bought": {}}),
            s.setdefault("tasks", {}).update({"act_claimed": {}}),
        ))
        for paid_aid in (9002011, 9100181, 9010901, 9000006):
            pkts_paid = self._call(11103, {"id": paid_aid, "infos": [{"key": "get", "value": "1"}], "main_id": paid_aid})
            self.assertEqual(pkts_paid[0][2]["success"], 0, f"paid aid {paid_aid} should fail")
            self.assertNotIn(50006, {m for _, m, _ in pkts_paid})
        pkts_3000201 = self._call(11103, {"id": 3000201, "infos": [{"key": "get", "value": "999999"}], "main_id": 3000000})
        self.assertEqual(pkts_3000201[0][2]["success"], 0)
        self.assertNotIn(50006, {m for _, m, _ in pkts_3000201})
        pkts_3000601 = self._call(11103, {"id": 3000601, "infos": [{"key": "get", "value": "1"}], "main_id": 3000000})
        self.assertEqual(pkts_3000601[0][2]["success"], 1)
        self.assertEqual(self._call(11103, {"id": 3000601, "infos": [{"key": "get", "value": "999999"}], "main_id": 3000000})[0][2]["success"], 0)

        # P1-2 & P2-3: endtimer == 0 for self, 0 < endtimer < 30d for NPCs, and 11-digit NPC IDs
        g_pl = self._call(11812, {})[0][2]["players"]
        self.assertEqual(g_pl[0]["endtimer"], 0)
        for npc in g_pl[1:]:
            self.assertTrue(0 < npc["endtimer"] < 86400 * 30)
            self.assertTrue(len(npc["playerid"]) >= 11 and npc["playerid"].isdigit())
        sh_pl = self._call(18413, {"type": "1"})[0][2]["infos"]
        self.assertEqual(sh_pl[0]["endtimer"], 0)
        for npc in sh_pl[1:]:
            self.assertTrue(0 < npc["endtimer"] < 86400 * 30)
            self.assertTrue(len(npc["playerid"]) >= 11 and npc["playerid"].isdigit())
        v_roles = self._call(18001, {"msg": 1})[0][2]["roles"]
        for npc in v_roles[1:]:
            self.assertTrue(len(npc["playid"]) >= 11 and npc["playid"].isdigit())

        # P1-3: 38703 red_info contains both "1" and "1001204"
        r38703_map = {kv["key"]: kv["value"] for kv in self._call(18703, {"msg": 1})[0][2]["red_info"]}
        self.assertIn("1", r38703_map)
        self.assertIn("1001204", r38703_map)

        # P1-4: 35406 3-segment multi-ground state & ground choose
        r35406 = self._call(15406, {"type": 1, "id": 0})[0][2]
        g_segs = r35406["state"].split("_")
        self.assertEqual(len(g_segs), 2)
        self.assertTrue(all(len(s.split("#")) == 3 for s in g_segs))
        self.assertTrue(g_segs[0].startswith("1#2#"))
        self.assertEqual(self._call(15406, {"type": 3, "id": 2})[0][2]["choose"], 2)

    def test_r18a_deep_social_guild_xianlv_farm_fish_shanhai_worldmap_and_guards(self) -> None:
        """R18 Track A1: Guild manage/applicants/xianmai, friend spar/chat reply/redbag, xianlv costs/talents, friend farm/fish, shanhai/worldmap/vein & guards."""
        import config_loader

        # 1) Guild applicants (11808/11809) + member appoint/kick/self-kick-guard (11810/11812) + boss like cap (11831)
        self._call(11802, {"familyname": "太初R18宗", "dectxt": "R18测试"})
        ap = self._call(11808, {"msg": 1})[0][2]
        self.assertEqual(len(ap["shenlist"]), 3)
        for a in ap["shenlist"]:
            self.assertGreaterEqual(len(str(a["playerid"])), 11)
            self.assertTrue(0 < int(a["endtimer"]) < 86400)
        ap_id = str(ap["shenlist"][0]["playerid"])
        res_app = self._call(11809, {"dotype": 1, "shenqiid": ap_id})
        self.assertEqual(res_app[0][2]["suc"], 1)
        self.assertIn(31812, {m for _, m, _ in res_app})
        self.assertEqual(len(self._call(11808, {"msg": 1})[0][2]["shenlist"]), 2)
        my_pid = str(player_state.load_player(self.uid)["role"]["player_id"])
        self.assertEqual(self._call(11810, {"dotype": 0, "playerid": my_pid})[0][2]["suc"], 0)
        self.assertEqual(self._call(11810, {"dotype": 2, "playerid": ap_id})[0][2]["suc"], 1)
        pl_after_vice = self._call(11812, {"msg": 1})[0][2]["players"]
        self.assertEqual(next(p for p in pl_after_vice if str(p["playerid"]) == ap_id)["pos"], 2)
        self.assertEqual(self._call(11810, {"dotype": 0, "playerid": ap_id})[0][2]["suc"], 1)
        pl_after_kick = self._call(11812, {"msg": 1})[0][2]["players"]
        self.assertFalse(any(str(p["playerid"]) == ap_id for p in pl_after_kick))
        self.assertGreaterEqual(len((player_state.load_player(self.uid).get("guild") or {}).get("logs") or []), 3)

        # 11831 boss like daily cap (5)
        for i in range(6):
            pk_lk = self._call(11831, {"playerid": f"9300000010{i}"})
            if i < 5:
                self.assertIn(50006, {m for _, m, _ in pk_lk})
            else:
                self.assertNotIn(50006, {m for _, m, _ in pk_lk})

        # 2) Guild Xianmai multi-team (11842), signup push (11846->31841), rival fight (11845->is_pk=1), records (11847 real score 100/30, P2-1), 11811 monotonic firstdo (P2-2)
        xm = self._call(11842, {"type": 1})[0][2]
        self.assertEqual(len(xm["team_list"]), 6)
        su = self._call(11846, {"type": 1})
        self.assertTrue(any(m == 31841 and d["sign_up"] == 1 for _, m, d in su))
        ft = self._call(11845, {"team_id": 2})
        self.assertIn(50001, {m for _, m, _ in ft})
        xm2 = self._call(11842, {"type": 1})[0][2]
        self.assertEqual(next(t for t in xm2["team_list"] if t["team_id"] == 2)["is_pk"], 1)
        xm_recs = self._call(11847, {"type": 1})[0][2]["info"]
        self.assertGreaterEqual(len(xm_recs), 1)
        self.assertIn(int(xm_recs[-1]["count"]), (30, 100))
        self.assertEqual(self._call(11811, {"msg": 1})[0][2]["firstdo"], 1)
        self.assertEqual(self._call(11811, {"msg": 1})[0][2]["firstdo"], 1)

        # 3) Friend spar + private chat NPC reply + chat redbag 5-field/4-field format, unknown rb_id reject (P1-1/P2-4) + 11502 NPC lineup
        sp = self._call(12002, {"uid": "npc_900001", "type": 9})
        self.assertIn(50001, {m for _, m, _ in sp})
        pc = self._call(11303, {"type": 4, "content": "R18道友好", "to_player_id": "90000000002"})
        self.assertEqual(len([m for _, m, _ in pc if m == 50008]), 2)
        rbs = self._call(11310, {"type": 1})[0][2]["redbag"]
        self.assertGreaterEqual(len(rbs), 1)
        rb_parts = rbs[0]["value"].split("_")
        self.assertEqual(len(rb_parts), 5)
        self.assertIn(rb_parts[0], ("1", "2"))
        rb_id = rbs[0]["key"]
        g_unk = self._call(11311, {"id": "fake_unknown_rb_999", "is_look": 0})[0][2]
        self.assertEqual(g_unk["success"], 0)
        self.assertEqual(g_unk["infos"], [])
        self.assertEqual(g_unk["send_info"], "")
        g1 = self._call(11311, {"id": rb_id, "is_look": 0})
        self.assertEqual(g1[0][2]["success"], 1)
        self.assertEqual(len(g1[0][2]["send_info"].split("_")), 5)
        self.assertEqual(len(g1[0][2]["infos"]), 1)
        self.assertEqual(len(g1[0][2]["infos"][0]["value"].split("_")), 4)
        self.assertIn(31312, {m for _, m, _ in g1})
        g2 = self._call(11311, {"id": rb_id, "is_look": 0})
        self.assertEqual(g2[0][2]["success"], 0)
        self.assertEqual(g2[0][2]["money"], 0)
        p_npc = self._call(11502, {"uid": "90000000002", "type_num": 1})[0][2]
        self.assertEqual(len(p_npc["lineup"]), 5)

        # 4) System forecast level gate (11512), P0-1 real 9-digit 11516 timegift whitelist, P0-2 real 11519 (93/95/97), rank 11-digit NPC IDs (11701)
        rl5 = self._call(11701, {"type": 5, "same_id": 0, "force": 0})[0][2]["rank_list"]
        for row in rl5:
            if row["player_id"] != my_pid:
                self.assertGreaterEqual(len(str(row["player_id"])), 11)
        player_state.mutate_player(self.uid, lambda s: s["role"].update({"level": 1}))
        sf = (config_loader.get_table("systemForecastConfig") or {}).get("list") or {}
        hi_nid = next((k for k, v in sf.items() if isinstance(v, dict) and int(v.get("lv", 1)) > 10), None)
        if hi_nid:
            self.assertEqual(self._call(11512, {"id": hi_nid})[0][2]["success"], 0)
        player_state.mutate_player(self.uid, lambda s: s["role"].update({"level": 60}))
        self.assertIn(50006, {m for _, m, _ in self._call(11516, {"type": 1, "fight_id": 402000100})})
        self.assertEqual(self._call(11516, {"type": 1, "fight_id": 402000100}), [])
        self.assertIn(50006, {m for _, m, _ in self._call(11516, {"type": 2, "fight_id": 421000030})})
        self.assertEqual(self._call(11516, {"type": 1, "fight_id": 9999}), [])
        self.assertEqual(self._call(11516, {"type": 1, "fight_id": 499999999}), [])
        for real_aw in (93, 95, 97):
            ca1 = self._call(11519, {"type": real_aw})
            self.assertEqual(ca1[0][2]["state"], 1)
            self.assertIn(50006, {m for _, m, _ in ca1})
            ca2 = self._call(11519, {"type": real_aw})
            self.assertNotIn(50006, {m for _, m, _ in ca2})
        self.assertEqual(self._call(11519, {"type": 9999})[0][2]["state"], 0)

        # 5) Xianlv costs/caps, P0-3 0-gold 17104 no skin/power leak, P2-3 17126 no sk_* leak into 37127, talent have_cost depletion & reset, peer 17125
        g_pre = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        self.assertEqual(self._call(17102, {"type": 1, "uid_list": ["1"]})[0][2]["level"], 2)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), g_pre - 1000)
        self._call(17126, {"type": 1, "skill_id": 1, "idx": 1})
        yh37127 = self._call(17127, {"type": 1, "skin_id": 1, "item_list": "1"})[0][2]["yuhua_list"]
        self.assertTrue(all(str(kv["key"]).isdigit() and not str(kv["key"]).startswith("sk_") for kv in yh37127))
        saved_g = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        player_state.mutate_player(self.uid, lambda s: (s["currencies"].update({"200000002": 0}), s.setdefault("xianlv", {}).update({"skins": []}), player_state.recompute_all_powers(s)))
        c_zero = int(player_state.load_player(self.uid)["teams"]["1"]["combat"])
        for rt in (1, 2, 3):
            self.assertEqual(self._call(17104, {"type": rt, "skin_id": 9})[0][2]["suc"], 0)
            st_z = player_state.load_player(self.uid)
            self.assertEqual(st_z["xianlv"]["skins"], [])
            self.assertEqual(int(st_z["teams"]["1"]["combat"]), c_zero)
        player_state.mutate_player(self.uid, lambda s: s["currencies"].update({"200000002": saved_g}))
        for _ in range(15):
            self._call(17108, {"type": 1, "talent": 1, "skin_id": 1})
        t_dep = self._call(17108, {"type": 1, "talent": 1, "skin_id": 1})[0][2]
        self.assertEqual(t_dep["suc"], 0)
        self.assertEqual(t_dep["have_cost"], 0)
        self.assertGreaterEqual(self._call(17107, {"type": 1, "skin_id": 1})[0][2]["have_cost"], 10)
        p_cp = self._call(17125, {"player_id": "90000000002", "code": 1})[0][2]
        self.assertEqual(p_cp["player_id"], "90000000002")
        self.assertGreaterEqual(p_cp["skin_data"]["level"], 10)

        # 6) Friend farm visit/help/steal-once/gift-cap (14601/14602/14605) & Fish tank like reward idempotency (15401)
        f34601 = next(d for _, m, d in self._call(14601, {"playerid": "90000000002", "server_id": "1"}) if m == 34601)
        self.assertEqual(f34601["playerid"], "90000000002")
        self.assertEqual(len(f34601["land_list"]), 4)
        self.assertEqual(self._call(14602, {"type": 2, "land_list": "1", "playerid": "90000000002", "seed_id": ""})[0][2]["help_um"], 2)
        self.assertEqual(self._call(14602, {"type": 4, "land_list": "3", "playerid": "90000000002", "seed_id": ""})[0][2]["stealing_num"], 4)
        self.assertEqual(self._call(14602, {"type": 4, "land_list": "3", "playerid": "90000000002", "seed_id": ""})[0][2]["stealing_num"], 4)
        self.assertEqual(self._call(14605, {"cid": 1, "count": 10, "playerid": "90000000002"})[0][2]["suc"], 1)
        self.assertEqual(self._call(14605, {"cid": 1, "count": 1, "playerid": "90000000002"})[0][2]["suc"], 0)
        ft1 = self._call(15401, {"playerid": "90000000002", "type": 2})
        self.assertEqual(ft1[0][2]["is_zan"], 1)
        self.assertIn(50006, {m for _, m, _ in ft1})
        ft2 = self._call(15401, {"playerid": "90000000002", "type": 2})
        self.assertNotIn(50006, {m for _, m, _ in ft2})

        # 7) P1-3 Shanhai leader 7-seg 38415 & 6-seg 38416 vote cap, qi_sui bounds (18605), runes power sync (18904), code dedupe (18906)
        r38415 = self._call(18415, {"msg": 1})[0][2]
        self.assertEqual(len(r38415["info"].split("_")), 7)
        self.assertLessEqual(int(r38415["timer"]), 86400)
        for _ in range(3):
            r38416 = self._call(18416, {"type": 1, "uid": "100001"})[0][2]
            self.assertTrue(all(len(inf["value"].split("_")) == 6 for inf in r38416["infos"]))
        self.assertNotIn(50006, {m for _, m, _ in self._call(18416, {"type": 1, "uid": "100001"})})
        self.assertEqual(self._call(18605, {"qi_color": 99})[0][2]["suc"], 0)
        rn = self._call(18904, {"room_id": 1, "runes_id": 5})
        self.assertEqual(rn[0][2]["suc"], 1)
        self.assertIn(50004, {m for _, m, _ in rn})
        c1 = self._call(18906, {"code": "SHJ_R18_UNIT"})
        self.assertEqual(c1[0][2]["status"], 1)
        self.assertTrue(any(m == 38905 and d["num"] == 4 for _, m, d in c1))
        self.assertEqual(self._call(18906, {"code": "SHJ_R18_UNIT"})[0][2]["status"], 0)

        # 8) World map guai strict count (13407), buy diamond cost & cap (13408), P1-2 boss ranks 7-seg "_" (13414), tiger guard (13423), P1-4 Vein 18002/18015 "_" keys
        for _ in range(5):
            self.assertIn(50001, {m for _, m, _ in self._call(13407, {"id": 1})})
        self.assertEqual(self._call(13407, {"id": 1})[0][2]["result"], 0)
        d_pre = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        self.assertEqual(int(self._call(13408, {"id": 1})[0][2]["counts"]), 1)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000003"]), d_pre - 50)
        wb_ranks = self._call(13414, {"boss_id": 103})[0][2]["rank_lists"]
        self.assertEqual(len(wb_ranks), 10)
        for row in wb_ranks:
            self.assertNotIn("|", row)
            self.assertEqual(len(row.split("_")), 7)
        self.assertGreater(len(self._call(13423, {"type_num": 1})[0][2]["awards"]), 0)
        self.assertEqual(len(self._call(13423, {"type_num": 2})[0][2]["awards"]), 0)
        self.assertTrue(any(m == 38001 and d["isSign"] == 1 for _, m, d in self._call(18002, {"msg": 1})))
        self._call(18011, {"msg": 1})
        self._call(18013, {"msg": 1})
        for v_type in (1, 2, 3):
            v_reps = self._call(18015, {"type": v_type})[0][2]["infos"]
            self.assertGreaterEqual(len(v_reps), 1)
            for rep in v_reps:
                self.assertIn(rep["key"], ("1", "2", "3"))
                self.assertNotIn("|", rep["value"])
                self.assertIn("_", rep["value"])

    def test_r19a_a0_protocols_economy_readonly_fresh_and_real_save(self) -> None:
        """R19 Track A: A0 chijin_pulls*20, A1 delimiters/11-digit NPCs/economy guards/RO zero-write, A2 fresh lv1 & real save clone."""
        import mock_ws
        import shutil
        from unittest import mock

        # 1) A0: 9011001 洪荒降世 includes chijin_pulls * 20 even after points spent, plus dirty-type safety
        def _set_a0(st: dict) -> None:
            st["recruit"] = {"total_pulls": 1, "points": 0, "chijin_pulls": 15}
            st.setdefault("tasks", {})["daily_progress"] = {"recruit": 0}
            st["tasks"]["theme_recruit"] = {"9010101": {"award_pro": 0}}
        player_state.mutate_player(self.uid, _set_a0)
        act_info = self._call(11102, {"id": 9011001})[0][2]
        st_kv = next((x["value"] for x in act_info.get("infos") or [] if x.get("key") == "state"), "")
        first_tier = st_kv.split("_")[0].split("#")
        self.assertEqual(int(first_tier[2]), 300, "9011001 progress must reflect chijin_pulls(15)*20=300 even when points=0")
        self.assertEqual(first_tier[1], "1")
        # Dirty types must never crash
        def _set_a0_dirty(st: dict) -> None:
            st["recruit"] = {"total_pulls": "bad", "points": None, "chijin_pulls": ["x"]}
            st.setdefault("tasks", {})["daily_progress"] = {"recruit": True}
            st["tasks"]["theme_recruit"] = {"9010101": {"award_pro": -5}}
        player_state.mutate_player(self.uid, _set_a0_dirty)
        act_dirty = self._call(11102, {"id": 9011001})[0][2]
        self.assertTrue(act_dirty.get("infos"))

        # 2) A1 Delimiters, field counts & 11-digit NPC IDs (WorldMap, Vein, ShanhaiGuaji, Jiujie, FSZC, Rank, ShenBing, ChatGift)
        wm = self._call(13401, {"width": 450, "height": 844})[0][2]
        for obj in wm.get("obj_datas") or []:
            self.assertNotIn("|", obj["obj_data"])
            self.assertEqual(len(obj["obj_data"].split("_")), 5)
            self.assertTrue(str(obj["playerid"]).isdigit())
            if obj["is_my_room"] == 0:
                self.assertEqual(len(str(obj["playerid"])), 11)
        small = self._call(13415, {"msg": 1})[0][2]
        self.assertNotIn("|", small["boss_lists"][0])
        self.assertEqual(len(small["boss_lists"][0].split("_")), 4)
        self.assertEqual(small["boss_lists"][0].split("_")[2], "2")
        act1 = self._call(13416, {"type_num": 1})[0][2]
        self.assertTrue(all("|" not in s and len(s.split("_")) == 8 for s in act1["lists"]))
        act2 = self._call(13416, {"type_num": 2})[0][2]
        self.assertTrue(all("|" not in s and s.startswith("7_") and len(s.split("_")) == 10 for s in act2["lists"]))
        sq = self._call(13419, {"room_id": 101})[0][2]
        self.assertTrue(all("|" not in s and len(s.split("_")) == 2 for s in sq["place_lists"]))
        r1 = self._call(13420, {"type_num": 1, "room_id": 101})[0][2]
        self.assertTrue(all("|" not in s and len(s.split("_")) == 3 for s in r1["ranks"]))
        r2 = self._call(13420, {"type_num": 2, "room_id": 101})[0][2]
        self.assertTrue(all("|" not in s and len(s.split("_")) == 8 for s in r2["ranks"]))
        self.assertEqual(len(r2["ranks"][1].split("_")[1]), 11)

        va = self._call(18012, {"msg": 1})[0][2]
        self.assertNotIn("|", va["role_info"])
        va_parts = va["role_info"].split("_")
        self.assertEqual(len(va_parts), 2)
        self.assertTrue(va_parts[1].startswith("602"))

        self._call(18608, {"team_id": 1, "dong_id": [1, 2, 3]})
        gj = self._call(18609, {"team_id": 1})[0][2]
        self.assertEqual(gj["dongs"], "1_2_3")
        self.assertNotIn(",", gj["dongs"])

        jj = self._call(14817, {"msg": 1})[0][2]
        self.assertGreaterEqual(len(jj["player_list"]), 2)
        for row in jj["player_list"]:
            self.assertNotIn("|", row)
            parts = row.split("#")
            self.assertEqual(len(parts), 8)
            self.assertTrue(parts[0].isdigit() and len(parts[0]) == 11)

        fs1 = self._call(18101, {"msg": 1})[0][2]
        self.assertNotIn("|", fs1["rank_list"])
        self.assertEqual(len(fs1["rank_list"].split("_")), 3)
        self.assertEqual(fs1["is_first"], 1)
        fs_enemy = self._call(18112, {"id": "1_2"})[0][2]
        self.assertTrue(fs_enemy["player_id"].isdigit() and len(fs_enemy["player_id"]) == 11)
        fs_wf = self._call(18116, {"msg": 1})[0][2]
        self.assertTrue(fs_wf["rank_list"][1]["player_id"].isdigit() and len(fs_wf["rank_list"][1]["player_id"]) == 11)

        # Rank 11702 / 11705 jj_lv == 0 (never passes role.level=60 into fate-beast realm slot!) & 21409 11-digit NPC IDs
        # P1-4: 11705 type=1 (RankMainWindow) emits 10 segments; type=2 (WMRankMainWindow) emits 9 segments (no vip!)
        rk_main = self._call(11702, {"type": 3, "force": 0})[0][2]
        for row in rk_main["ranks"]:
            segs = row["value"].split("_")
            self.assertEqual(len(segs), 9)
            self.assertEqual(segs[7], "0")
        rk_partner_t1 = self._call(11705, {"type": 1, "num": 1, "force": 0})[0][2]
        self.assertGreaterEqual(len(rk_partner_t1["ranks"]), 1)
        for row in rk_partner_t1["ranks"]:
            segs = row["value"].split("_")
            self.assertEqual(len(segs), 10)
            self.assertEqual(segs[4], segs[7], "type=1 link_id[7] must match touCid[4]")
            self.assertEqual(segs[8], "0")
        rk_partner_t2 = self._call(11705, {"type": 2, "num": 1, "force": 0})[0][2]
        self.assertGreaterEqual(len(rk_partner_t2["ranks"]), 1)
        for row in rk_partner_t2["ranks"]:
            segs = row["value"].split("_")
            self.assertEqual(len(segs), 9, "type=2 WMRankMainWindow must emit 9 segments without vip")
            self.assertEqual(segs[4], segs[6], "type=2 link_id[6] must match touCid[4]")
            self.assertEqual(segs[7], "0")
        sb_rk = self._call(21409, {"msg": 1})[0][2]["ranks"]
        for row in sb_rk[1:]:
            self.assertTrue(row["player_id"].isdigit() and len(row["player_id"]) == 11)

        # P0-1: Chat item gift 11316 (5 '_' fields) & 11317 (type=1 read-only preview, type=2/3 claim with pool_id=1, no infinite loop)
        ginfo = self._call(11316, {"msg": 1})[0][2]
        self.assertEqual(ginfo["num"], 1)
        self.assertEqual(len(ginfo["gift_list"]), 1)
        gval_parts = ginfo["gift_list"][0]["value"].split("_")
        self.assertEqual(len(gval_parts), 5)
        self.assertEqual(len(gval_parts[1]), 11)
        self.assertEqual(self._call(11317, {"type": 99, "cid": "1"})[0][2]["state"], 0)
        self.assertEqual(self._call(11317, {"type": 0, "cid": "1"})[0][2]["state"], 0)
        self.assertEqual(self._call(11317, {"type": 2, "cid": "999"})[0][2]["state"], 0)
        # Preview (type=1) MUST be read-only and never grant awards
        with mock.patch.object(player_state, "mutate_player", wraps=player_state.mutate_player) as spy_p0:
            g_prev = self._call(11317, {"type": 1, "cid": "1"})
            self.assertEqual(spy_p0.call_count, 0, "11317 type=1 preview must not call mutate_player")
        self.assertEqual(g_prev[0][2]["state"], 0)
        self.assertEqual(g_prev[0][2]["pool_id"], 1)
        self.assertEqual(g_prev[0][2]["player_list"], [])
        self.assertNotIn(50006, [m for _, m, _ in g_prev])
        # Real claim (type=2) sets pool_id=1, state=1, grants 50006, and pushes updated empty 31316
        g_ok = self._call(11317, {"type": 2, "cid": "1"})
        self.assertEqual(g_ok[0][2]["state"], 1)
        self.assertEqual(g_ok[0][2]["pool_id"], 1)
        self.assertEqual(len(g_ok[0][2]["player_list"][0].split("_")), 4)
        self.assertIn(50006, [m for _, m, _ in g_ok])
        self.assertIn(31316, [m for _, m, _ in g_ok])
        # Subsequent 11316 MUST return num=0 and empty gift_list (breaks auto-open loop!)
        ginfo_after = self._call(11316, {"msg": 1})[0][2]
        self.assertEqual(ginfo_after["num"], 0)
        self.assertEqual(ginfo_after["gift_list"], [])
        # Preview after claim reflects state=1 without awards; duplicate claim (type=2/3) is idempotent
        g_prev_after = self._call(11317, {"type": 1, "cid": "1"})
        self.assertEqual(g_prev_after[0][2]["state"], 1)
        self.assertNotIn(50006, [m for _, m, _ in g_prev_after])
        self.assertNotIn(50006, [m for _, m, _ in self._call(11317, {"type": 2, "cid": "1"})])
        self.assertNotIn(50006, [m for _, m, _ in self._call(11317, {"type": 3, "cid": "1"})])
        # Cross-day reset restores gift pool and allows type=3 claim-all with pool_id=1
        player_state.mutate_player(self.uid, lambda st: st["chat"].__setitem__("item_gifts_date", "2020-01-01"))
        self.assertEqual(len(self._call(11316, {"msg": 1})[0][2]["gift_list"]), 1)
        g_all = self._call(11317, {"type": 3, "cid": "1"})
        self.assertEqual(g_all[0][2]["pool_id"], 1)
        self.assertEqual(g_all[0][2]["state"], 1)
        self.assertIn(50006, [m for _, m, _ in g_all])

        # 3) A1 Economic safety & anti-exploit guards
        # JiaLi 12402 + 12409: no infinite gold loop, whitelist + zero-gold guard + counts<=0 guard
        self.assertEqual(self._call(12402, {"jiaid": "999"})[0][2]["suc"], 0)
        gold_before = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        self.assertEqual(self._call(12402, {"jiaid": "1"})[0][2]["suc"], 1)
        gold_mid = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        self.assertEqual(gold_mid, gold_before - 1000)
        self.assertEqual(self._call(12409, {"jiaid": "1"})[0][2]["suc"], 1)
        gold_after = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        self.assertLessEqual(gold_after, gold_before, "12402+12409 must never net positive gold")
        self.assertEqual(self._call(12409, {"jiaid": "1"})[0][2]["suc"], 0, "Repeat reset at lv 1 must fail")
        liwu_before = int(((player_state.load_player(self.uid).get("jiali") or {}).get("1") or {}).get("liwu_num", 0))
        self._call(12408, {"jiaid": "1", "counts": 0})
        self._call(12408, {"jiaid": "1", "counts": -5})
        self.assertEqual(int(((player_state.load_player(self.uid).get("jiali") or {}).get("1") or {}).get("liwu_num", 0)), liwu_before)
        plv_before = int(((player_state.load_player(self.uid).get("jiali") or {}).get("1") or {}).get("part_level", 1))
        self._call(12414, {"jiaid": 1, "up_type": 1, "use_num": 0})
        self.assertEqual(int(((player_state.load_player(self.uid).get("jiali") or {}).get("1") or {}).get("part_level", 1)), plv_before)

        # Homeland 14503/14508/14511/14512 guards (P1-3 0-based index=0 & P1-5 count=30..200 / daily cap 500)
        self.assertEqual(self._call(14503, {"id": 0})[0][2]["success"], 0)
        self.assertEqual(self._call(14503, {"id": 999})[0][2]["success"], 0)
        self.assertEqual(self._call(14508, {"type": 1, "num": 0})[0][2]["suc"], 0)
        self.assertEqual(self._call(14508, {"type": 1, "num": 999})[0][2]["suc"], 0)
        self.assertEqual(self._call(14511, {"id": 0, "index": 0})[0][2]["state"], 0)
        self.assertEqual(self._call(14511, {"id": 1, "index": -1})[0][2]["state"], 0)
        self.assertEqual(self._call(14511, {"id": 1, "index": 20})[0][2]["state"], 0)
        r_idx0 = self._call(14511, {"id": 1, "index": 0})[0][2]
        self.assertEqual(r_idx0["state"], 1, "P1-3: 14511 must allow 0-based first choice index=0")
        self.assertEqual(r_idx0["selected"], "0")
        self.assertEqual(self._call(14511, {"id": 1, "index": 0})[0][2]["state"], 0, "14511 index=0 must be idempotent")
        self.assertEqual(self._call(14511, {"id": 2, "index": 3})[0][2]["state"], 1)
        self.assertEqual(self._call(14512, {"count": 0, "cid": "1"})[0][2]["suc"], 0)
        self.assertEqual(self._call(14512, {"count": -5, "cid": "1"})[0][2]["suc"], 0)
        self.assertEqual(self._call(14512, {"count": 201, "cid": "1"})[0][2]["suc"], 0)
        self.assertEqual(self._call(14512, {"count": 30, "cid": "1"})[0][2]["suc"], 1, "P1-5: 14512 must allow client 10*currCount>=30")
        self.assertEqual(self._call(14512, {"count": 200, "cid": "1"})[0][2]["suc"], 1)
        self.assertEqual(self._call(14512, {"count": 200, "cid": "1"})[0][2]["suc"], 1)
        self.assertEqual(self._call(14512, {"count": 100, "cid": "1"})[0][2]["suc"], 0, "14512 daily cap 500 enforced")
        # Cross-day rollover resets 14512 daily quota
        player_state.mutate_player(self.uid, lambda st: st["homeland"].__setitem__("fen_date", "2020-01-01"))
        self.assertEqual(self._call(14512, {"count": 30, "cid": "1"})[0][2]["suc"], 1)

        # FSZC 18103/18105(type=1/2/3)/18114 + Kuafu 13204(type=0/1) + GuildBoss 11823 guards
        player_state.mutate_player(self.uid, lambda st: st.setdefault("fszc", {}).__setitem__("action_pts", 0))
        self.assertEqual(self._call(18103, {"id": "1_1", "type": 1})[0][2]["suc"], 0)
        self.assertEqual(self._call(18101, {"msg": 1})[0][2]["is_first"], 0, "is_first flips to 0 after interaction")
        self.assertEqual(self._call(18105, {"type": 99})[0][2]["suc"], 0)
        jade_pre = int(player_state.load_player(self.uid)["currencies"]["200000003"])
        b_ok = self._call(18105, {"type": 1})[0][2]
        self.assertEqual(b_ok["suc"], 1)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000003"]), jade_pre - 50)
        self.assertEqual(self._call(18105, {"type": 2})[0][2]["buytimes2"], 1)
        # P1-2: 18105 type=3 强征 (costs 50 jade, suc=3, qz_times++ up to cap 5, cross-day reset)
        qz_res = self._call(18105, {"type": 3})
        self.assertEqual(qz_res[0][2]["suc"], 3)
        self.assertEqual(qz_res[0][2]["qz_times"], 1)
        self.assertIn(50006, [m for _, m, _ in qz_res])
        for _ in range(4):
            self.assertEqual(self._call(18105, {"type": 3})[0][2]["suc"], 3)
        self.assertEqual(self._call(18105, {"type": 3})[0][2]["suc"], 0, "18105 type=3 daily cap 5 enforced")
        player_state.mutate_player(self.uid, lambda st: st["fszc"].__setitem__("buys_date", "2020-01-01"))
        self.assertEqual(self._call(18105, {"type": 3})[0][2]["qz_times"], 1, "18105 type=3 resets across days")
        self.assertEqual(self._call(18114, {"msg": 99})[0][2]["success"], 0)
        self.assertEqual(self._call(18114, {"msg": 2})[0][2]["success"], 1)
        self.assertEqual(self._call(18114, {"msg": 2})[0][2]["success"], 0, "18114 duplicate must return success=0")
        # P1-1: 13204 type=0 read-only query (state=1, award=[]), type=1 claim once, type=99 rejected
        with mock.patch.object(player_state, "mutate_player", wraps=player_state.mutate_player) as spy_13204:
            q0 = self._call(13204, {"type": 0})
            self.assertEqual(spy_13204.call_count, 0, "13204 type=0 initData query must be read-only")
        self.assertEqual(q0[0][2]["state"], 1)
        self.assertEqual(q0[0][2]["award"], [])
        c1_13204 = self._call(13204, {"type": 1})
        self.assertEqual(c1_13204[0][2]["state"], 1)
        self.assertGreater(len(c1_13204[0][2]["award"]), 0)
        self.assertIn(50006, [m for _, m, _ in c1_13204])
        self.assertEqual(self._call(13204, {"type": 0})[0][2]["state"], 2)
        self.assertNotIn(50006, [m for _, m, _ in self._call(13204, {"type": 1})])
        self.assertEqual(self._call(13204, {"type": 99})[0][2]["state"], 0)
        self.assertEqual(self._call(11823, {"fubenid": "999999", "type": 1})[0][1], 31823)
        self.assertEqual(len(self._call(11823, {"fubenid": "999999", "type": 1})), 1, "Invalid guild boss must not trigger battle")

        # P2-1: Unicode superscript digits ('²', '³'), '--5', inf, nan resilience in _safe_pos_int & _safe_nonneg_int
        for bad_val in ("²", "³", "--5", float("inf"), float("-inf"), float("nan"), True, None, [], {}):
            self.assertEqual(world_init_handlers._safe_pos_int(bad_val), 0)
            self.assertEqual(task_rank_handlers._safe_nonneg_int(bad_val), 0)
        self.assertEqual(world_init_handlers._safe_pos_int("42"), 42)
        self.assertEqual(task_rank_handlers._safe_nonneg_int("0"), 0)
        player_state.mutate_player(
            self.uid,
            lambda st: st.__setitem__("recruit", {"total_pulls": "²", "points": "³", "chijin_pulls": "²"}),
        )
        self.assertTrue(self._call(11102, {"id": 9011001})[0][2].get("infos"))
        self.assertEqual(self._call(12501, {"msg": 1})[0][1], 32501)

        # 4) A1 Read-only query zero-write audit on initialized save
        # Prime once so sub-buckets exist for today
        self._call(12501, {"msg": 1})
        self._call(14501, {"msg": 1})
        self._call(14601, {"playerid": "90000000002"})
        self._call(21401, {"type": 1})
        ro_calls = [
            (12501, {"msg": 1}),
            (14501, {"msg": 1}),
            (14601, {"playerid": ""}),
            (14601, {"playerid": "90000000002"}),
            (15301, {"type": 1, "id": 0}),
            (16001, {"type": 0, "cid": 1001}),
            (16002, {"type": 1, "team": "", "change_team": ""}),
            (16003, {"type": 1, "cid": 1001}),
            (16011, {"type": 1}),
            (18118, {"type": 0}),
            (21401, {"type": 1}),
            (21411, {"type": 0, "cid": 100001}),
        ]
        with mock.patch.object(player_state, "mutate_player", wraps=player_state.mutate_player) as spy_mut:
            for mid, payload in ro_calls:
                self._call(mid, payload)
            self.assertEqual(spy_mut.call_count, 0, f"Read-only queries must not call mutate_player (got {spy_mut.call_count})")

        # 5) A2 Fresh Level-1 blank save & read-only real save_shjtest.json clone replay
        fresh_uid = "r19a_unit_fresh_lv1"
        fresh_path = player_state._save_path(fresh_uid)
        real_path = os.path.join(MOCK_DIR, "save_shjtest.json")
        clone_uid = "r19a_unit_real_clone"
        clone_path = player_state._save_path(clone_uid)
        try:
            if os.path.exists(fresh_path):
                os.remove(fresh_path)
            st_fresh = player_state.load_player(fresh_uid)
            st_fresh["role"]["level"] = 1
            st_fresh["role"]["open_day"] = 1
            st_fresh["currencies"] = {"200000002": 500, "200000003": 10}
            for k in ("guild", "friends", "chat", "homeland", "farm", "stele", "soul", "shenbing", "jiali", "world_map", "vein", "fszc", "jiujie"):
                st_fresh.pop(k, None)
            if isinstance(st_fresh.get("welfare"), dict):
                st_fresh["welfare"].pop("last_reset_day", None)
            player_state.save_player(fresh_uid, st_fresh)
            fsess = _DummySession(fresh_uid)
            # P2-2: Fresh lv1 cold-start read-only queries (14501/14601/21401) MUST NOT write disk (0 save_player calls!)
            with mock.patch.object(player_state, "save_player", side_effect=AssertionError("Cold-start RO query must not save_player")):
                r_hl = proto_schema.decode_by_id(34501, self.h[14501](fsess, proto_schema.encode_by_id(14501, {}))[0][2])
                self.assertEqual(r_hl["count"], 3)
                r_fm_self = self.h[14601](fsess, proto_schema.encode_by_id(14601, {"playerid": ""}))
                self.assertEqual(len(proto_schema.decode_by_id(34601, r_fm_self[1][2])["land_list"]), 4)
                r_fm_fr = self.h[14601](fsess, proto_schema.encode_by_id(14601, {"playerid": "90000000002"}))
                self.assertEqual(len(proto_schema.decode_by_id(34601, r_fm_fr[1][2])["land_list"]), 4)
                r_sb = proto_schema.decode_by_id(41401, self.h[21401](fsess, proto_schema.encode_by_id(21401, {"type": 1}))[0][2])
                self.assertGreaterEqual(len(r_sb["shenbing_data"]), 1)
                self.assertGreaterEqual(len(r_sb["material"]), 4)
            for mid, body in [(11102, {"id": 9011001}), (11316, {"msg": 1}), (11702, {"type": 1}), (11705, {"type": 1, "num": 1}), (11705, {"type": 2, "num": 1}), (12501, {"msg": 1}), (13204, {"type": 0}), (13401, {}), (13416, {"type_num": 2}), (14501, {}), (14817, {"msg": 1}), (18012, {"msg": 1}), (18101, {"msg": 1}), (21401, {"type": 1}), (21409, {"msg": 1})]:
                fn = self.h.get(mid)
                self.assertIsNotNone(fn)
                out = fn(fsess, proto_schema.encode_by_id(mid, body))
                self.assertGreaterEqual(len(out), 1)
            # Low gold fresh account rejected safely on 12402 / 18105
            r_low_jl = proto_schema.decode_by_id(32402, self.h[12402](fsess, proto_schema.encode_by_id(12402, {"jiaid": "1"}))[0][2])
            self.assertEqual(r_low_jl["suc"], 0)
            r_low_fs = proto_schema.decode_by_id(38105, self.h[18105](fsess, proto_schema.encode_by_id(18105, {"type": 1}))[0][2])
            self.assertEqual(r_low_fs["suc"], 0)

            if os.path.exists(real_path):
                shutil.copyfile(real_path, clone_path)
                csess = _DummySession(clone_uid)
                for mid, body in [(11102, {"id": 9011001}), (11316, {"msg": 1}), (11702, {"type": 3}), (11705, {"type": 1, "num": 1}), (13415, {}), (13416, {"type_num": 2}), (13419, {"room_id": 101}), (13420, {"type_num": 2}), (14817, {"msg": 1}), (18012, {"msg": 1}), (18101, {"msg": 1}), (21409, {"msg": 1})]:
                    fn = self.h.get(mid)
                    self.assertIsNotNone(fn)
                    out = fn(csess, proto_schema.encode_by_id(mid, body))
                    self.assertGreaterEqual(len(out), 1)
        finally:
            for p in (fresh_path, clone_path):
                if os.path.exists(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

    def test_r20a_reddot_precision_readonly_zero_write_and_unicode_guards(self) -> None:
        """R20A: Precision red-dot lifecycle (light->clear->persist), 48 cold-start RO zero-write calls, and Unicode/dirty immunity."""
        import datetime
        import shutil
        import time
        from unittest import mock
        import mock_ws
        from handlers import world_init_handlers

        # 1) Cold-start Read-Only Zero-Write across 49 pure queries (incl. 11808) + compute_server_reddots on BOTH real clone & Lv1 fresh save
        ro_queries = [
            (12501, {}), (12504, {}), (12506, {}),
            (11801, {}), (11804, {}), (11806, {"type": 1}), (11808, {}), (11812, {}), (11813, {}), (11815, {}),
            (11820, {}), (11824, {}), (11826, {}), (11828, {}),
            (12001, {"type": 1}), (12001, {"type": 2}), (12001, {"type": 3}),
            (11310, {}), (11312, {"msg": 1}), (11316, {}), (11317, {"type": 1, "cid": "1"}),
            (11101, {}), (11102, {"id": 9900101}), (11102, {"id": 9000301}), (11108, {"type": 4220101}),
            (13301, {}), (14601, {}), (14608, {"type": 1}),
            (15401, {"type": 1}), (15403, {"cid": 0}), (15406, {"type": 1}),
            (16001, {"type": 0}), (16601, {}),
            (13402, {"x_point": 1, "y_point": 1}), (13421, {"type_num": 1}),
            (18001, {}), (18016, {"msg": 1}),
            (18701, {}), (18703, {}), (18809, {}), (18906, {"code": ""}), (19601, {}),
            (20802, {}), (20804, {"pass": 1}), (20805, {"type": 0}), (20806, {"type": 1, "id": 0}),
            (20901, {"type": 1}), (20902, {"type": 1}), (21411, {"type": 0}),
        ]
        real_path = os.path.join(MOCK_DIR, "save_shjtest.json")
        for mode in ("real_cold", "fresh_lv1"):
            uid = f"r20a_unit_ro_{mode}"
            spath = player_state._save_path(uid)
            try:
                if mode == "real_cold" and os.path.exists(real_path):
                    shutil.copyfile(real_path, spath)
                else:
                    player_state.save_player(uid, player_state._build_initial_state(uid))
                rsess = _DummySession(uid)
                with mock.patch.object(player_state, "save_player", side_effect=AssertionError(f"RO write leak ({mode})")):
                    for mid, payload in ro_queries:
                        fn = self.h.get(mid)
                        self.assertIsNotNone(fn, f"Missing handler {mid}")
                        out = fn(rsess, proto_schema.encode_by_id(mid, payload) if payload else b"")
                        self.assertGreaterEqual(len(out), 1)
                    st_cold = player_state.load_player(uid)
                    rd_cold = world_init_handlers.compute_server_reddots(st_cold)
                    self.assertGreaterEqual(len(rd_cold), 12)
            finally:
                if os.path.exists(spath):
                    os.remove(spath)

        # 2) Precision Red-Dot Lifecycle (claimable -> 1 -> claim all -> immediate 50010/31312/38703 == 0 -> reload == 0)
        uid_life = "r20a_unit_rd_life"
        spath_life = player_state._save_path(uid_life)
        try:
            today = datetime.date.today().strftime("%Y-%m-%d")
            iso = datetime.date.today().isocalendar()
            wk = f"{iso.year}-W{iso.week:02d}"
            st0 = player_state._build_initial_state(uid_life)
            st0["guild"]["id"] = 1001
            st0["guild"]["name"] = "山海仙宗"
            st0["guild"]["donate_used"] = 0
            st0["guild"]["boss_times"] = 1
            st0["currencies"]["200000002"] = 500000
            st0["currencies"]["200000003"] = 50000
            st0["farm"] = {
                "lv": 1, "exp": 0,
                "lands": [{"idx": 1, "seed": 1, "end_time": int(time.time()) - 10}],
                "tasks": {"reset_day": today, "reset_week": wk, "plant_day": 2, "claimed": []},
            }
            player_state.save_player(uid_life, st0)

            lsess = _DummySession(uid_life)
            login1 = mock_ws._handle_10001_login(lsess, proto_schema.encode_by_id(10001, {"username": uid_life}))
            rd1 = dict(zip(*[proto_schema.decode_by_id(50010, b)[k] for _, m, b in login1 if m == 50010 for k in ("types", "infos")]))
            self.assertEqual(rd1[1050601], 1)
            self.assertEqual(rd1[250305031], 1)
            self.assertEqual(rd1[250305032], 1)
            self.assertEqual(rd1[1001204], 1)
            self.assertEqual(rd1[10012034], 1)

            # Donate -> 1050601 clears
            pk_don = self.h[11816](lsess, proto_schema.encode_by_id(11816, {"juanid": "1"}))
            rd_don = dict(zip(*[proto_schema.decode_by_id(50010, b)[k] for _, m, b in pk_don if m == 50010 for k in ("types", "infos")]))
            self.assertEqual(rd_don[1050601], 0)

            # Farm harvest + claim tasks -> 250305031 & 250305032 clear
            pk_harv = self.h[14602](lsess, proto_schema.encode_by_id(14602, {"type": 2, "land_list": "1"}))
            rd_harv = dict(zip(*[proto_schema.decode_by_id(50010, b)[k] for _, m, b in pk_harv if m == 50010 for k in ("types", "infos")]))
            self.assertEqual(rd_harv[250305031], 0)
            self.h[14609](lsess, proto_schema.encode_by_id(14609, {"id": 1, "cid": 1}))
            pk_ft = self.h[14609](lsess, proto_schema.encode_by_id(14609, {"id": 1, "cid": 2}))
            rd_ft = dict(zip(*[proto_schema.decode_by_id(50010, b)[k] for _, m, b in pk_ft if m == 50010 for k in ("types", "infos")]))
            self.assertEqual(rd_ft[250305032], 0)

            # ShanHai achieve #1 -> 1001204 & 10012034 clear
            pk_sh = self.h[18702](lsess, proto_schema.encode_by_id(18702, {"cid": 1}))
            rd_sh = dict(zip(*[proto_schema.decode_by_id(50010, b)[k] for _, m, b in pk_sh if m == 50010 for k in ("types", "infos")]))
            self.assertEqual(rd_sh[1001204], 0)
            self.assertEqual(rd_sh[10012034], 0)

            # Guild/Chat redbags + Chat Haoli -> 31312, 1050501, 31316 clear
            for rb_id in ("rb_preset_1", "rb_preset_2", "rb_preset_3"):
                pk_rb = self.h[11827](lsess, proto_schema.encode_by_id(11827, {"redid": rb_id}))
            r31312 = [proto_schema.decode_by_id(31312, b) for _, m, b in pk_rb if m == 31312][-1]
            rd_rb = dict(zip(*[proto_schema.decode_by_id(50010, b)[k] for _, m, b in pk_rb if m == 50010 for k in ("types", "infos")]))
            self.assertEqual(r31312["red_dot"], 0)
            self.assertEqual(rd_rb[1050501], 0)
            pk_hl = self.h[11317](lsess, proto_schema.encode_by_id(11317, {"type": 3, "cid": ""}))
            r31316 = [proto_schema.decode_by_id(31316, b) for _, m, b in pk_hl if m == 31316][-1]
            self.assertEqual(r31316["num"], 0)
            self.assertEqual(r31316["gift_list"], [])

            # P1-2: 12004 batch friend operation pushes 50010 clearing 1005201 & 1005202 immediately
            player_state.mutate_player(
                uid_life,
                lambda st: st.setdefault("friends", {}).update({
                    "requests": [{"uid": "npc_req_99", "name": "求道友", "level": 20, "power": 50000, "head": 60001312}],
                    "sent_uids": [],
                    "recv_uids": [],
                }),
            )
            rd_pre_fr = world_init_handlers.compute_server_reddots(player_state.load_player(uid_life))
            self.assertEqual(rd_pre_fr[1005201], 1)
            self.assertEqual(rd_pre_fr[1005202], 1)
            pk_fr_ref = self.h[12004](lsess, proto_schema.encode_by_id(12004, {"type": 11}))
            rd_fr_ref = dict(zip(*[proto_schema.decode_by_id(50010, b)[k] for _, m, b in pk_fr_ref if m == 50010 for k in ("types", "infos")]))
            self.assertEqual(rd_fr_ref[1005202], 0)
            pk_fr_all = self.h[12004](lsess, proto_schema.encode_by_id(12004, {"type": 1}))
            rd_fr_all = dict(zip(*[proto_schema.decode_by_id(50010, b)[k] for _, m, b in pk_fr_all if m == 50010 for k in ("types", "infos")]))
            self.assertEqual(rd_fr_all[1005201], 0)
            self.assertEqual(rd_fr_all[1005202], 0)

            # Reload login -> stays 0!
            login2 = mock_ws._handle_10001_login(lsess, proto_schema.encode_by_id(10001, {"username": uid_life}))
            rd2 = dict(zip(*[proto_schema.decode_by_id(50010, b)[k] for _, m, b in login2 if m == 50010 for k in ("types", "infos")]))
            self.assertEqual(rd2[1050601], 0)
            self.assertEqual(rd2[1050501], 0)
            self.assertEqual(rd2[250305031], 0)
            self.assertEqual(rd2[250305032], 0)
            self.assertEqual(rd2[1001204], 0)
            self.assertEqual(rd2[10012034], 0)
            self.assertEqual(rd2[1005201], 0)
            self.assertEqual(rd2[1005202], 0)
        finally:
            if os.path.exists(spath_life):
                os.remove(spath_life)

        # 3) Unicode/dirty-type safety on _safe_int_val & compute_server_reddots
        self.assertEqual(world_init_handlers._safe_int_val("²", -7), -7)
        self.assertEqual(world_init_handlers._safe_int_val("--5", -7), -7)
        self.assertEqual(world_init_handlers._safe_int_val(float("inf"), -7), -7)
        self.assertEqual(world_init_handlers._safe_int_val(float("nan"), -7), -7)
        self.assertFalse(world_init_handlers._is_ascii_digits("²"))
        dirty_rd = world_init_handlers.compute_server_reddots({
            "guild": {"id": "²", "donate_used": "--5", "boss_times": float("inf")},
            "farm": {"lands": [{"seed": "²", "end_time": float("nan")}], "tasks": "bad"},
            "world_map": {"tiger_num": "--5"},
            "friends": {"list": ["bad"], "requests": "bad"},
        })
        self.assertIsInstance(dirty_rd, dict)
        self.assertTrue(all(v in (0, 1) for v in dirty_rd.values()))

        # P1-1: Top-level non-dict dirty buckets on compute_server_reddots (0 exceptions, 0 disk writes)
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("compute_server_reddots must not write")):
            non_dict_rd = world_init_handlers.compute_server_reddots({
                "welfare": "not_a_dict",
                "tasks": 12345,
                "guild": ["not", "a", "dict"],
                "friends": None,
                "farm": 0,
                "shanhai_world": "bad",
                "world_map": False,
                "vein": 3.14,
                "seven_day": "bad",
                "role": "bad",
                "teams": ["bad"],
                "partners": "not_a_list",
                "bag": 999,
            })
            self.assertIsInstance(non_dict_rd, dict)
            self.assertGreaterEqual(len(non_dict_rd), 12)
            self.assertTrue(all(v in (0, 1) for v in non_dict_rd.values()))

    def test_r21a_activities_subwindows_readonly_zerowrite_and_dirty_guards(self) -> None:
        """R21A A1: Special activities, mini-games, secondary sub-windows, RO zero-write, and dirty-save guards."""
        import json
        import shutil
        import unittest.mock as mock
        import config_loader
        import player_state
        from handlers import world_init_handlers

        # 1) 9000001 Turntable weighted roll + pool rotation + red-dot 2000301 + 9011201 progress
        player_state.mutate_player(
            self.uid,
            lambda st: (
                st.setdefault("bag", []).append({"uid": "r21_tt_tok", "cid": 203000004, "count": 50}),
                st.setdefault("currencies", {}).update({"200000003": 50000, "200000002": 5000000}),
            ),
        )
        res_ref = self._call(11103, {"id": 9000001, "main_id": 900000, "infos": [{"key": "refresh", "value": "1"}]})
        self.assertEqual(res_ref[0][2]["success"], 1)
        res_roll10 = self._call(11103, {"id": 9000001, "main_id": 900000, "infos": [{"key": "roll", "value": "1#2"}]})
        self.assertEqual(res_roll10[0][2]["success"], 1)
        roll_map = {kv["key"]: kv["value"] for kv in res_roll10[0][2]["infos"]}
        self.assertGreaterEqual(int(roll_map["curRaffleVal"]), 100)
        self.assertIn("#", roll_map["record"])
        # Red-dot 2000301 lights when raffle_val >= 100, then clears after claiming 100 schedule box
        rd_before = world_init_handlers.compute_server_reddots(player_state.load_player(self.uid))
        self.assertEqual(rd_before[2000301], 1)
        res_sched = self._call(11103, {"id": 9000001, "main_id": 900000, "infos": [{"key": "schedule", "value": "1#100"}]})
        self.assertEqual(res_sched[0][2]["success"], 1)
        rd_after = world_init_handlers.compute_server_reddots(player_state.load_player(self.uid))
        self.assertEqual(rd_after[2000301], 0)
        # Replay claim rejected
        self.assertEqual(self._call(11103, {"id": 9000001, "main_id": 900000, "infos": [{"key": "schedule", "value": "1#100"}]})[0][2]["success"], 0)
        # P1-2: Verify 9000001 turntable uses group_rate weights (common slots 4/6 weight=65 >> rare slot 1 weight=5) & valid CIDs
        import random as _rnd
        player_state.mutate_player(
            self.uid,
            lambda st: st.setdefault("bag", []).append({"uid": "r21_tt_tok_bulk", "cid": 203000004, "count": 200}),
        )
        _rnd_state = _rnd.getstate()
        try:
            _rnd.seed(20261218)
            slot_hits: dict[int, int] = {i: 0 for i in range(1, 9)}
            for _ in range(15):
                rr = self._call(11103, {"id": 9000001, "main_id": 900000, "infos": [{"key": "roll", "value": "1#2"}]})
                self.assertEqual(rr[0][2]["success"], 1)
                amap = {kv["key"]: kv["value"] for kv in rr[0][2]["infos"]}
                for seg in amap.get("award", "").split("_"):
                    ps = seg.split("#")
                    if len(ps) >= 3:
                        s_i, c_i = int(ps[0]), int(ps[1])
                        slot_hits[s_i] = slot_hits.get(s_i, 0) + 1
                        self.assertTrue(world_init_handlers._is_valid_prop_or_currency_cid(c_i), f"invalid turntable cid {c_i}")
            self.assertGreater(slot_hits[4] + slot_hits[6], slot_hits[1] * 4, f"group_rate distribution inverted: {slot_hits}")
        finally:
            _rnd.setstate(_rnd_state)

        # 2) 3001001 速战达人, 9011201 观星日, 9011301 战力狂澜, 9000701/9000821 排行活动 (11103 mail-only blocked)
        for aid in (3001001, 9011201, 9011301, 9000701, 9000711, 9000801, 9000821):
            infos_q = self._call(11102, {"id": aid, "main_id": 3000000})[0][2]["infos"]
            self.assertNotEqual([kv["key"] for kv in infos_q], ["day", "claimed"], f"{aid} fell back to generic")
        # 3001001 blocked before fast_used >= 1, succeeds after fast_used = 5
        self.assertEqual(self._call(11103, {"id": 3001001, "main_id": 3000000, "infos": [{"key": "get", "value": "1"}]})[0][2]["success"], 0)
        player_state.mutate_player(self.uid, lambda st: st.setdefault("adventure", {}).update({"fast_used": 5}))
        self.assertEqual(self._call(11103, {"id": 3001001, "main_id": 3000000, "infos": [{"key": "get", "value": "1"}]})[0][2]["success"], 1)
        self.assertEqual(self._call(11103, {"id": 3001001, "main_id": 3000000, "infos": [{"key": "get", "value": "1"}]})[0][2]["success"], 0)
        # Rank activities cannot be direct-claimed via 11103
        for raid in (9000701, 9000711, 9000801, 9000821):
            self.assertEqual(self._call(11103, {"id": raid, "main_id": 900000, "infos": [{"key": "get", "value": "1"}]})[0][2]["success"], 0)

        # 3) 3100304 主题转盘: 1st free + 10x pull hits guaranteed rare pity (203000007) + insufficient diamond rejected
        self.assertEqual(self._call(11103, {"id": 3100304, "main_id": 900000, "infos": [{"key": "roll", "value": "1"}]})[0][2]["success"], 1)
        r_ten = self._call(11103, {"id": 3100304, "main_id": 900000, "infos": [{"key": "roll", "value": "10"}]})
        self.assertEqual(r_ten[0][2]["success"], 1)
        tmap_ten = {kv["key"]: kv["value"] for kv in r_ten[0][2]["infos"]}
        self.assertEqual(int(tmap_ten["times"]), 11)
        # Verify insufficient diamond rejection
        player_state.mutate_player(self.uid, lambda st: st.setdefault("currencies", {}).update({"200000003": 0}))
        self.assertEqual(self._call(11103, {"id": 3100304, "main_id": 900000, "infos": [{"key": "roll", "value": "10"}]})[0][2]["success"], 0)
        player_state.mutate_player(self.uid, lambda st: st.setdefault("currencies", {}).update({"200000003": 50000}))

        # 4) 11147 Lucky Turning 5-spin config-driven weighted slot + 11115 JieriBoss 6-entry rival ranking
        import config_loader as _cl_lt
        lt_cfg = (_cl_lt.get_table("currencyConfig") or {}).get("lucky_turnplate") or {}
        lt_probs = [int(x) for x in (lt_cfg.get("prob") or [])]
        for i in range(5):
            lt_pkts = self._call(11147, {"type": 2})
            lt_res = lt_pkts[0][2]
            self.assertIn(50006, [m for _, m, _ in lt_pkts])
            self.assertGreaterEqual(int(lt_res["award"]), 0)
            if lt_probs:
                self.assertGreater(lt_probs[int(lt_res["award"])], 0)
        jb_res = self._call(11115, {"act_id": 1})[0][2]
        self.assertGreaterEqual(len(jb_res["harms"]), 6)

        # 5) 19803 blocks unclaimed stage & 19805 P1-5 anti-skip + 5-stage milestone + independent type=3 chest idempotency
        self.assertNotIn(99, self._call(19803, {"id": 99})[0][2]["rewards"])
        # P1-5: Skipping ahead (id=5 while at lv=1) and claiming box before clearing are rejected with 0 disk writes
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("19805 skip wrote disk!")):
            skip_res = self._call(19805, {"type": 2, "id": 5})[0][2]
            self.assertEqual(skip_res["award"], 0)
            self.assertEqual(skip_res["id"], 1)
            early_box = self._call(19805, {"type": 3, "id": 1})[0][2]
            self.assertEqual(early_box["award"], 0)
        for s_id in range(1, 6):
            x_pkts = self._call(19805, {"type": 2, "id": s_id})
            x_res = x_pkts[0][2]
            self.assertEqual(x_res["id"], s_id + 1)
            self.assertEqual(x_res["award"], 0)  # advanced to uncleared stage s_id+1
            self.assertIn(50006, [m for _, m, _ in x_pkts])
            if s_id == 5:
                aw5 = next(d for _, m, d in x_pkts if m == 50006)
                self.assertIn("203000002", {kv["key"] for kv in aw5["cid_list"]})
        # P1-5: Independent type=3 chest claim succeeds without clobbering xxl_lv and is strictly idempotent
        lv_before_box = player_state.load_player(self.uid)["shanhai_ext"]["xxl_lv"]
        box1_pkts = self._call(19805, {"type": 3, "id": 1})
        box1 = box1_pkts[0][2]
        self.assertIn(50006, [m for _, m, _ in box1_pkts])
        self.assertIn("1#1", box1["reward"])
        self.assertEqual(box1["award"], 0)  # current stage (6) remains playable!
        self.assertEqual(player_state.load_player(self.uid)["shanhai_ext"]["xxl_lv"], lv_before_box)
        self.assertIn(1, player_state.load_player(self.uid)["shanhai_ext"].get("xxl_box_claimed", []))
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("19805 duplicate box wrote disk!")):
            box1_dup_pkts = self._call(19805, {"type": 3, "id": 1})
            self.assertNotIn(50006, [m for _, m, _ in box1_dup_pkts])
            self.assertEqual(box1_dup_pkts[0][2]["award"], 0)

        # 6) 21411 P0-1 & P1-4: Multi-qiling item_infos length==1, strict negative cid & invalid idx guards (0 disk writes)
        self.assertEqual(self._call(21411, {"type": 1, "cid": 100001, "idx": 1})[0][2]["success"], 1)
        # Reject negative/zero cid and out-of-range/missing idx with 0 disk writes
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("21411 invalid input wrote disk!")):
            self.assertEqual(self._call(21411, {"type": 1, "cid": -5})[0][2]["success"], 0)
            self.assertEqual(self._call(21411, {"type": 2, "cid": 0})[0][2]["success"], 0)
            self.assertEqual(self._call(21411, {"type": 0, "cid": -5})[0][2]["success"], 0)
            self.assertEqual(self._call(21411, {"type": 5, "cid": 100001, "idx": 99})[0][2]["success"], 0)
            self.assertEqual(self._call(21411, {"type": 5, "cid": 100001, "idx": 0})[0][2]["success"], 0)
            self.assertEqual(self._call(21411, {"type": 6, "cid": 100001})[0][2]["success"], 0)
            self.assertEqual(self._call(21411, {"type": 99, "cid": 100001})[0][2]["success"], 0)
        # Reject replace when no pre_props exist
        self.assertEqual(self._call(21411, {"type": 3, "cid": 100001, "idx": 1})[0][2]["success"], 0)
        # Lock slot 1
        self.assertEqual(self._call(21411, {"type": 5, "cid": 100001, "idx": 1})[0][2]["success"], 1)
        wash_res = self._call(21411, {"type": 2, "cid": 100001, "idx": 1})[0][2]
        self.assertEqual(wash_res["success"], 1)
        self.assertEqual(len(wash_res["item_infos"]), 1)
        ql_item = wash_res["item_infos"][0]
        self.assertEqual(len(ql_item["props"]), 4)
        self.assertEqual(len(ql_item["pre_props"]), 4)
        # Locked slot 1 stays identical in pre_props
        p1 = next(x["value"] for x in ql_item["props"] if x["key"] == "1")
        pre1 = next(x["value"] for x in ql_item["pre_props"] if x["key"] == "1")
        self.assertEqual(p1, pre1)
        self.assertTrue(p1.endswith("_1"))
        # Replace (type=3) applies pre_props and clears pre_props
        rep_res = self._call(21411, {"type": 3, "cid": 100001, "idx": 1})[0][2]
        self.assertEqual(rep_res["success"], 1)
        self.assertEqual(rep_res["item_infos"][0]["pre_props"], [])
        # Wash again & discard (type=4)
        self._call(21411, {"type": 2, "cid": 100001, "idx": 1})
        disc_res = self._call(21411, {"type": 4, "cid": 100001, "idx": 1})[0][2]
        self.assertEqual(disc_res["success"], 1)
        self.assertEqual(disc_res["item_infos"][0]["pre_props"], [])
        # P0-1: With 2nd qiling activated, mutating ops MUST return len(item_infos)==1 (for client updataQiling) while query returns 2!
        act2 = self._call(21411, {"type": 1, "cid": 200001})[0][2]
        self.assertEqual(act2["success"], 1)
        self.assertEqual(len(act2["item_infos"]), 1)
        self.assertEqual(act2["item_infos"][0]["cid"], 200001)
        w2 = self._call(21411, {"type": 2, "cid": 200001})[0][2]
        self.assertEqual(w2["success"], 1)
        self.assertEqual(len(w2["item_infos"]), 1)
        self.assertEqual(w2["item_infos"][0]["cid"], 200001)
        q_all = self._call(21411, {"type": 0, "cid": 100001})[0][2]
        self.assertEqual(len(q_all["item_infos"]), 2)

        # 7) 17206/17207/17225/17227/17230 P1-3: unowned sq_id returns []/0 (no forged slots), owned unlocks 4-slot 17225 & 17227, 0-gold zero-unlock/zero-power/zero-write & 17227 max-Lv.50 zero-gold-deduct
        ms_unowned = self._call(17225, {"sq_id": 1})[0][2]
        self.assertEqual(ms_unowned["stone_info"], [])
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("17227 unowned wrote disk!")):
            self.assertEqual(self._call(17227, {"uid_list": ["1_1"], "type": 1})[0][2]["success"], 0)
        def _own_sq1(st: dict) -> None:
            aw = st.setdefault("artifact_state", {})
            owned = aw.setdefault("owned", [])
            if "1" not in [str(x) for x in owned]:
                owned.append("1")
        player_state.mutate_player(self.uid, _own_sq1)
        ms_info = self._call(17225, {"sq_id": 1})[0][2]
        self.assertEqual(len(ms_info["stone_info"]), 4)
        self.assertEqual(self._call(17227, {"uid_list": ["1_1"], "type": 1})[0][2]["success"], 1)
        # Max-level 17227 must NOT deduct gold
        player_state.mutate_player(self.uid, lambda st: st.setdefault("shenqi", {}).setdefault("stone_levels", {}).__setitem__("1_1", 50))
        gold_before_max = int(player_state.load_player(self.uid)["currencies"]["200000002"])
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("17227 max-lv wrote disk!")):
            self.assertEqual(self._call(17227, {"uid_list": ["1_1"], "type": 1})[0][2]["success"], 0)
        self.assertEqual(int(player_state.load_player(self.uid)["currencies"]["200000002"]), gold_before_max)
        # 0-gold 17206/17207 on locked shenqi_id=5 must NOT unlock, boost power, or write disk
        player_state.mutate_player(self.uid, lambda st: st.setdefault("currencies", {}).update({"200000002": 0}))
        combat_before_broke = int(player_state.load_player(self.uid)["role"].get("combat", 0))
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("0-gold 17206/17207 wrote disk!")):
            self.assertEqual(self._call(17206, {"shenqi_id": 5, "count": 1})[0][2]["success"], 0)
            self.assertEqual(self._call(17207, {"shenqi_id": 5})[0][2]["success"], 0)
            self.assertEqual(self._call(17206, {"shenqi_id": -3, "count": 1})[0][2]["success"], 0)
        st_after_broke = player_state.load_player(self.uid)
        self.assertNotIn(5, (st_after_broke.get("shenqi") or {}).get("unlocked") or [])
        self.assertEqual(int(st_after_broke["role"].get("combat", 0)), combat_before_broke)
        player_state.mutate_player(self.uid, lambda st: st.setdefault("currencies", {}).update({"200000002": 5000000}))

        # 8) 14502/14504/14506 Homeland 5 buildings (exact HomelandWindowSkin slots) + adv cid#uid + layout validation
        hl_info = self._call(14504, {})[0][2]
        self.assertEqual(len(hl_info["infos"]), 5)
        adv2 = self._call(14502, {"id": 2})[0][2]
        self.assertIn("200000003#160", adv2["infos"][0]["value"])
        self.assertTrue(adv2["partner"] == "" or str(adv2["partner"]).split("#")[0].isdigit())
        self.assertEqual(self._call(14506, {"id": "999", "infos": "bad"})[0][2]["success"], 0)
        self.assertEqual(self._call(14506, {"id": "1", "infos": "1_2_3"})[0][2]["success"], 1)

        # 9) 18102/18103/18106/18109 FSZC city capture + P2-3 cid validation & daily energy cross-day reset
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("18103 invalid cid wrote disk!")):
            for bad_cid in ("", "bad", "-1_1", "0_1", "1_0", "999_999"):
                self.assertEqual(self._call(18103, {"id": bad_cid, "type": 1})[0][2]["suc"], 0)
        self.assertEqual(self._call(18103, {"id": "1_2", "type": 1})[0][2]["suc"], 1)
        # P2-3: Cross-day energy reset restores action_pts from 0 -> 10
        player_state.mutate_player(self.uid, lambda st: st.setdefault("fszc", {}).update({"action_pts": 0, "energy_date": "2020-01-01"}))
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("18101 RO wrote disk!")):
            self.assertGreaterEqual(self._call(18101, {"msg": 1})[0][2]["energy"], 10)
        self.assertEqual(self._call(18103, {"id": "1_3", "type": 1})[0][2]["suc"], 1)
        self.assertEqual(player_state.load_player(self.uid)["fszc"]["action_pts"], 9)
        area_res = self._call(18102, {"id_list": ["1_1", "1_2"]})[0][2]
        city_12 = next(c for c in area_res["city_list"] if c["id"] == "1_2")
        self.assertNotEqual(city_12["owner_uid"], "98100000001")
        self.assertEqual(self._call(18106, {"area": 2})[0][2]["id_list"], ["2_1", "2_2", "2_3", "2_4", "2_5"])
        rep_fszc = self._call(18109, {"msg": 1, "type": 1})[0][2]
        self.assertTrue(any("1_2" in str(r["datas"]) for r in rep_fszc["reports"]))

        # 10) 11304 Chat show persistence with real config name resolution + P2-1 parms length cap
        self._call(11304, {"type": 1, "show_type": 1, "parms": "203000002"})
        self._call(11304, {"type": 1, "show_type": 1, "parms": "X" * 4000})
        hist = self._call(11301, {"msg": 1})[0][2]["chats"]
        self.assertTrue(any("高级异兽蛋" in str(c.get("content", "")) for c in hist))
        self.assertTrue(all(len(str(c.get("content", ""))) <= 280 for c in hist))

        # 11) Cold-start RO zero-write verification on BOTH fresh Lv.1 AND stale cross-day (2020-01-01) real save_shjtest.json clone (P1-1: incl. 11115 & 18106)
        ro_calls = [
            (11115, {"act_id": 1}),
            (11126, {"type": 1}),
            (11146, {}),
            (11147, {"type": 1}),
            (19805, {"type": 1, "id": 1}),
            (17225, {"sq_id": 1}),
            (17230, {"msg": 0}),
            (17903, {}),
            (18403, {}),
            (18003, {}),
            (18010, {}),
            (18012, {}),
            (18101, {"msg": 1}),
            (18106, {"area": 3}),
            (18119, {"type": 1}),
            (11851, {"chapter": 1, "boss": 1}),
            (14502, {"id": 1}),
            (14504, {}),
            (21411, {"type": 0, "cid": 100001}),
            (11102, {"id": 3001001, "main_id": 3000000}),
            (11102, {"id": 9011201, "main_id": 9920001}),
            (11102, {"id": 9011301, "main_id": 9920001}),
            (11102, {"id": 9000701, "main_id": 900000}),
        ]
        real_save_src = os.path.join(MOCK_DIR, "save_shjtest.json")
        for tag, clone_real in (("r21a_ro_fresh", False), ("r21a_ro_vet", True)):
            sp = player_state._save_path(tag)
            if os.path.exists(sp):
                os.remove(sp)
            try:
                if clone_real and os.path.exists(real_save_src):
                    with open(real_save_src, "r", encoding="utf-8") as rf:
                        cold_data = json.load(rf)
                else:
                    cold_data = player_state._build_initial_state(tag)
                    cold_data["role"]["level"] = 1
                # Inject stale cross-day last_reset_day/daily_reset_day="2020-01-01" + stale jieri_boss count directly on disk (un-warmed!)
                cold_data.setdefault("welfare", {})["last_reset_day"] = "2020-01-01"
                cold_data.setdefault("welfare", {})["daily_reset_day"] = "2020-01-01"
                cold_data.setdefault("tasks", {})["daily_reset_day"] = "2020-01-01"
                cold_data["tasks"].setdefault("jieri_boss", {})["1"] = {"harm": 99999, "count": 4, "cid": 12010212}
                with open(sp, "w", encoding="utf-8") as wf:
                    json.dump(cold_data, wf, ensure_ascii=False)
                rsess = _DummySession(tag)
                with mock.patch.object(player_state, "save_player", side_effect=AssertionError("RO call wrote disk!")):
                    for mid, pl in ro_calls:
                        body = proto_schema.encode_by_id(mid, pl) if pl else b""
                        pkts = self.h[mid](rsess, body)
                        self.assertGreaterEqual(len(pkts), 1, f"{tag} RO {mid} returned empty")
                # Also verify 11116 daily-cap rejection (count==5 today) writes 0 disk
                today_iso = __import__("datetime").date.today().isoformat()
                cold_data["welfare"]["last_reset_day"] = today_iso
                cold_data["welfare"]["daily_reset_day"] = today_iso
                cold_data["tasks"]["daily_reset_day"] = today_iso
                cold_data["tasks"]["jieri_boss"]["1"] = {"harm": 99999, "count": 5, "cid": 12010212}
                with open(sp, "w", encoding="utf-8") as wf:
                    json.dump(cold_data, wf, ensure_ascii=False)
                with mock.patch.object(player_state, "save_player", side_effect=AssertionError("11116 cap-reached wrote disk!")):
                    pkts_cap = self.h[11116](rsess, proto_schema.encode_by_id(11116, {"act_id": 1}))
                    self.assertGreaterEqual(len(pkts_cap), 1)
            finally:
                if os.path.exists(sp):
                    os.remove(sp)

        # 12) Dirty-save & Unicode numeral immunity on newly upgraded handlers
        dirty_uid = "r21a_dirty_guard"
        dirty_sp = player_state._save_path(dirty_uid)
        try:
            d_st = player_state._build_initial_state(dirty_uid)
            d_st["tasks"] = {
                "turntable": {"1": {"raffle_val": "²", "refresh_num": float("nan"), "pool": "bad", "records": 123}},
                "lucky_turning": "not_a_dict",
                "theme_wheel": "not_a_dict",
                "jieri_boss": {"1": {"cid": "²", "harm": float("inf")}},
            }
            d_st["shanhai_ext"] = "not_a_dict"
            d_st["homeland"] = "not_a_dict"
            d_st["shenqi"] = "not_a_dict"
            d_st["shenbing"] = {"items": [], "qiling": "not_a_dict"}
            player_state.save_player(dirty_uid, d_st)
            dsess = _DummySession(dirty_uid)
            for mid, pl in (
                (11102, {"id": 9000001, "main_id": 900000, "params": "1"}),
                (11115, {"act_id": 1}),
                (11147, {"type": 1}),
                (19805, {"type": 1}),
                (14504, {}),
                (17225, {"sq_id": 1}),
                (21411, {"type": 0, "cid": 100001}),
            ):
                pkts = self.h[mid](dsess, proto_schema.encode_by_id(mid, pl) if pl else b"")
                self.assertGreaterEqual(len(pkts), 1)
        finally:
            if os.path.exists(dirty_sp):
                os.remove(dirty_sp)

    def test_r22a_31day_continuous_ecosystem_simulation_and_bloat_guards(self) -> None:
        """R22A A1: Continuous Day 1 -> Day 31 Track A simulation (4 week rollovers, cross-year 12-31->01-01, RO zero-write, list caps, 0 drift, 0 dead reddots)."""
        import datetime as _dt
        import json
        import time as _t
        from unittest import mock
        import config_loader
        import mock_ws
        from handlers import guild_social_handlers, task_rank_handlers, world_init_handlers

        sim_uid = f"r22a_unit_31d_{os.getpid()}"
        sim_sp = player_state._save_path(sim_uid)
        try:
            st0 = player_state._build_initial_state(sim_uid)
            st0["role"]["level"] = 1
            st0["role"]["exp"] = 0
            st0["role"]["open_day"] = 1
            st0["seven_day"] = {"day": 1, "claimed": [], "active_claimed": [], "sign_days": 1, "sign_claimed": [], "seven_sign_claimed": []}
            st0.pop("welfare", None)
            st0["tasks"].pop("daily_reset_day", None)
            st0["guild"].pop("daily_reset_day", None)
            st0["guild"].pop("weekly_reset_week", None)
            st0["friends"].pop("daily_reset_day", None)
            player_state.add_item(st0, 203000004, count=100)
            player_state.modify_currency(st0, 200000003, 500000)
            player_state.modify_currency(st0, 200000002, 5000000)
            player_state.recompute_all_powers(st0)
            player_state.save_player(sim_uid, st0)

            sess = _DummySession(sim_uid)
            start_date = _dt.date(2026, 12, 8)  # 31 days -> 2027-01-07
            real_date = _dt.date
            real_strftime = _t.strftime
            real_localtime = _t.localtime
            cur_dt = [start_date]

            class _FakeDate(real_date):
                @classmethod
                def today(cls) -> _dt.date:
                    return cur_dt[0]

            def _fake_time() -> float:
                d = cur_dt[0]
                return float(int(_dt.datetime(d.year, d.month, d.day, 12, 0, 0).timestamp()))

            def _fake_localtime(secs: float | None = None) -> _t.struct_time:
                return cur_dt[0].timetuple() if secs is None else real_localtime(secs)

            def _fake_strftime(fmt: str, t: Any = None) -> str:
                return real_strftime(fmt, cur_dt[0].timetuple()) if t is None else real_strftime(fmt, t)

            def _call_s(mid: int, payload: dict[str, Any] | None = None) -> list[tuple[str, int, dict[str, Any]]]:
                body = proto_schema.encode_by_id(mid, payload) if payload else b""
                return [(k, m, proto_schema.decode_by_id(m, b) if b else {}) for k, m, b in self.h[mid](sess, body)]

            def _find_s(pkts: list[tuple[str, int, dict[str, Any]]], rmid: int) -> dict[str, Any]:
                return next((d for _, m, d in pkts if m == rmid), {})

            gc = config_loader.get_table("guildConfig") or {}
            guild_act_levels = ((gc.get("active") or {}).get("level")) or {}
            ach_cfg = config_loader.get_table("achievementConfig") or {}
            tt_cfg = (config_loader.get_table("activityConfig") or {}).get("9000001") or {}
            dc_act = (config_loader.get_table("dailyConfig") or {}).get("active") or []
            rc_tbl = config_loader.get_table("rankingConfig") or {}
            bokwon_tbl = task_rank_handlers._get_fuyuan_table()

            prev_week = ""
            prev_month = ""
            week_rollovers = 0
            month_rollovers = 0
            heavy_days = {1, 7, 14, 21, 24, 25, 28, 30, 31}

            with (
                mock.patch("datetime.date", _FakeDate),
                mock.patch("time.time", side_effect=_fake_time),
                mock.patch("time.localtime", side_effect=_fake_localtime),
                mock.patch("time.strftime", side_effect=_fake_strftime),
            ):
                for day_idx in range(1, 32):
                    d = start_date + _dt.timedelta(days=day_idx - 1)
                    cur_dt[0] = d
                    iso_c = d.isocalendar()
                    iso_w = f"{iso_c.year}-W{iso_c.week:02d}"
                    m_str = d.strftime("%Y-%m")
                    is_new_week = bool(prev_week and prev_week != iso_w)
                    is_new_month = bool(prev_month and prev_month != m_str)
                    if is_new_week:
                        week_rollovers += 1
                    if is_new_month:
                        month_rollovers += 1

                    # 1) Cold / cross-day RO zero-write + reset visibility
                    with mock.patch.object(player_state, "save_player", side_effect=AssertionError(f"Day{day_idx} RO write leak!")):
                        if day_idx == 1:
                            player_state.load_player_with_resets(sim_uid)
                        st_ro = player_state.load_player_with_resets(sim_uid, persist=False)
                        r18101 = _find_s(_call_s(18101, {"msg": 1}), 38101)
                        r15401 = _find_s(_call_s(15401, {"type": 0}), 35401)
                        r11842 = _find_s(_call_s(11842, {"type": 1}), 31842)
                        r11848 = _find_s(_call_s(11848, {"type": 1}), 31848)
                        r12501 = _find_s(_call_s(12501, None), 32501)
                        r14608 = _find_s(_call_s(14608, {"type": 1}), 34608)
                        r11316 = _find_s(_call_s(11316, None), 31316)
                        _call_s(11115, {"act_id": 1})
                        _call_s(18415, None)
                        _call_s(18416, {"type": 0})
                        _call_s(12001, {"type": 1})
                        _call_s(11312, None)
                        _call_s(19805, {"type": 1})

                    if day_idx >= 2:
                        self.assertGreaterEqual(int(r18101.get("energy", 0)), 10, f"Day{day_idx} 18101 energy")
                        self.assertEqual(int(r18101.get("buytimes1", -1)), 0, f"Day{day_idx} 18101 buytimes1")
                        self.assertEqual(int(r18101.get("qz_times", -1)), 0, f"Day{day_idx} 18101 qz_times")
                        self.assertEqual(int(r15401.get("is_zan", -1)), 0, f"Day{day_idx} 15401 is_zan")
                        self.assertEqual(int(r11842.get("count", 0)), 3, f"Day{day_idx} 11842 count")
                        self.assertEqual(int(r11848.get("items", 0)), 6, f"Day{day_idx} 11848 items")
                        self.assertEqual(int(r12501.get("active", -1)), 0, f"Day{day_idx} 12501 active")
                        self.assertGreater(int(r11316.get("num", 0)), 0, f"Day{day_idx} 11316 haoli")
                        self.assertEqual(int((st_ro.get("farm") or {}).get("gift_today", -1)), 0)
                        self.assertEqual(int((st_ro.get("shanhai_world") or {}).get("votes_today", -1)), 0)
                        self.assertEqual(int((st_ro.get("homeland") or {}).get("fen_used_today", -1)), 0)
                        self.assertEqual((st_ro.get("guild") or {}).get("boss_liked") or [], [])
                        if is_new_week:
                            self.assertEqual(int((st_ro.get("guild") or {}).get("active_week", -1)), 0, f"Day{day_idx} active_week")
                            for kv in (r14608.get("task_list") or []):
                                if str(kv.get("key")) == "2":
                                    self.assertTrue(str(kv.get("value", "")).endswith("#0#0"), f"Day{day_idx} farm weekly {kv}")

                    # 2) Login & day advance
                    mock_ws._handle_10001_login(sess, b"\x0a" + bytes([len(sim_uid)]) + sim_uid.encode("utf-8"))
                    st_l = player_state.load_player(sim_uid)
                    if is_new_week:
                        self.assertNotIn("9900105", (st_l.get("welfare") or {}).get("welfare_pack_bought") or {})
                    if is_new_month:
                        self.assertNotIn("9900106", (st_l.get("welfare") or {}).get("welfare_pack_bought") or {})
                        self.assertNotIn("5", (st_l.get("welfare") or {}).get("tequan_bought") or {})

                    def _step_meta(st: dict[str, Any]) -> None:
                        st["role"]["open_day"] = day_idx
                        if day_idx <= 7:
                            st["seven_day"]["day"] = day_idx
                        st["seven_day"]["sign_days"] = min(30, day_idx)
                        if day_idx in (1, 8, 15, 22, 29):
                            wf = st.setdefault("welfare", {})
                            wf.setdefault("welfare_pack_bought", {})["9900105"] = {"1": 1}
                            wf.setdefault("welfare_pack_bought", {})["9900106"] = {"1": 1}
                            wf.setdefault("tequan_bought", {})["5"] = 1
                    player_state.mutate_player(sim_uid, _step_meta)

                    # 3) Core daily Track A ecosystem mutations (every single day, 31x!)
                    if day_idx == 1:
                        _call_s(11802, {"guildname": "三十天压测宗", "intype": 0, "demand": 1, "declaration": "ok"})
                        _call_s(11846, {"type": 1})
                        _call_s(18002, {"msg": 1})
                    _call_s(11816, {"juanid": "1"})
                    _call_s(11831, {"playerid": "90000000002"})
                    _call_s(11848, {"type": 2, "seat": 1})
                    _call_s(11848, {"type": 3})
                    _call_s(11825, {"redid": "1"})
                    _call_s(11855, {"red_id": "1"})
                    for rb in (_find_s(_call_s(11826, None), 31826).get("redbags") or []):
                        if int(rb.get("isget", 0)) == 0 and int(rb.get("num", 0)) > 0:
                            _call_s(11827, {"redid": str(rb.get("redbagid", ""))})
                    for crb in (_find_s(_call_s(11310, {"type": 1}), 31310).get("redbag") or []):
                        _call_s(11311, {"id": str(crb.get("key", "")), "is_look": 0})
                    _call_s(11317, {"type": 3, "cid": ""})
                    _call_s(12001, {"type": 5})
                    _call_s(12001, {"type": 6})
                    _call_s(11303, {"type": 1, "content": f"D{day_idx}世界"})
                    _call_s(11303, {"type": 2, "content": f"D{day_idx}宗族"})
                    _call_s(11303, {"type": 4, "to_player_id": "npc_100002", "content": f"D{day_idx}私聊"})
                    _call_s(11304, {"type": 1, "show_type": 1, "parms": "12010212"})
                    _call_s(14512, {"count": 10, "cid": ""})
                    _call_s(14605, {"count": 2})
                    _call_s(14607, {"id": 1, "num": 1})
                    _call_s(14602, {"type": 1, "land_list": "1,2,3,4", "seed_id": "1"})
                    _call_s(14602, {"type": 3, "land_list": "1,2,3,4"})
                    _call_s(14602, {"type": 4, "playerid": "npc_100002", "land_list": "1"})
                    for kv in (_find_s(_call_s(14608, {"type": 1}), 34608).get("task_list") or []):
                        parts = str(kv.get("value", "")).split("#")
                        if len(parts) >= 2 and parts[1] == "1":
                            _call_s(14609, {"id": int(kv.get("key", 1)), "cid": int(parts[0])})
                    _call_s(14701, {"skill_id": "1", "type": 1})
                    _call_s(14703, {"id": 1})
                    _call_s(15401, {"type": 2, "playerid": ""})
                    _call_s(18006, {"box_id": "1", "type": 1})
                    _call_s(18006, {"box_id": "2", "type": 1})
                    _call_s(18416, {"type": 1, "uid": "100001"})
                    _call_s(18103, {"id": "1_1", "type": 1})
                    _call_s(18103, {"id": "1_2", "type": 1})
                    _call_s(18105, {"type": 1})
                    _call_s(18105, {"type": 3})
                    _call_s(13423, {"type_num": 1})
                    xxl_cur = int(((player_state.load_player(sim_uid).get("shanhai_ext") or {}).get("xxl_lv", 1)))
                    _call_s(19805, {"type": 2, "id": xxl_cur})
                    _call_s(19805, {"type": 3, "id": xxl_cur})
                    _call_s(11147, {"type": 2})
                    _call_s(11103, {"id": 3100304, "infos": [{"key": "one", "value": "1"}], "main_id": 0})
                    _call_s(11103, {"id": 9000001, "infos": [{"key": "refresh", "value": "1"}], "main_id": 0})
                    _call_s(11103, {"id": 9000001, "infos": [{"key": "roll", "value": "1#1"}], "main_id": 0})
                    _call_s(12706, {"playerid": "90000000002", "num": 10})
                    _call_s(18502, {"id": 1, "team_list": [1], "type": 1})

                    # Heavy battle/video days (covers battle_videos cap=20, guild boss, xianmai, house_work, shanhai, world_map, fszc fst, jieri_boss, jiujie)
                    if day_idx in heavy_days:
                        _call_s(11823, {"fubenid": "1", "type": 1})
                        _call_s(11823, {"fubenid": "1", "type": 1})
                        _call_s(11845, {"team_id": 2})
                        _call_s(13308, {"type": 1})
                        _call_s(18406, {"type": 2, "id": ((day_idx - 1) % 10) + 1})
                        _call_s(18408, {"type": 1})
                        _call_s(18117, {"pass": min(10, day_idx)})
                        _call_s(13404, {"obj_id": 102, "type": 1, "room_id": ""})
                        _call_s(11116, {"act_id": 1})
                        if 14807 in self.h:
                            _call_s(14807, None)

                    # Claim all guild active awards, turntable schedule, signin, daily tasks, achievements, fuyuan, rank awards
                    st_g = player_state.load_player(sim_uid)
                    g_clm = {str(x) for x in ((st_g.get("guild") or {}).get("active_claimed") or [])}
                    g_act = int((st_g.get("guild") or {}).get("active", 0) or 0)
                    for lv_k, lv_row in guild_act_levels.items():
                        if str(lv_k).isdigit() and isinstance(lv_row, dict) and lv_row.get("award") and str(lv_k) not in g_clm:
                            if g_act >= guild_social_handlers._guild_active_req_exp(guild_act_levels, int(lv_k)):
                                _call_s(11814, {"awardid": str(lv_k)})
                    tt_st = ((st_g.get("tasks") or {}).get("turntable")) or {}
                    for tk, sec_n in (("1", "common"), ("2", "advanced")):
                        bkt = tt_st.get(tk) or {}
                        rv = int(bkt.get("raffle_val", 0) or 0)
                        clm = {str(x) for x in (bkt.get("sched_claimed") or [])}
                        for sk in ((tt_cfg.get(sec_n) or {}).get("schedule_award") or {}):
                            if str(sk).isdigit() and str(sk) not in clm and rv >= int(sk):
                                _call_s(11103, {"id": 9000001, "infos": [{"key": "schedule", "value": f"{tk}#{sk}"}], "main_id": 0})
                    for seg in world_init_handlers._build_signin_list_str(player_state.load_player(sim_uid)).split("_"):
                        pts = seg.split("#")
                        if len(pts) >= 2 and pts[1] == "1":
                            _call_s(11103, {"id": 9900101, "infos": [{"key": "sign", "value": pts[0]}], "main_id": 0})
                    _call_s(12502, {"idx": 0})
                    rc_after = task_rank_handlers._build_res_richang_info(player_state.load_player(sim_uid))
                    for box in dc_act:
                        if isinstance(box, dict) and box.get("value"):
                            bv = int(box["value"])
                            if bv not in (rc_after.get("get_list") or []) and int(rc_after.get("active", 0)) >= bv:
                                _call_s(12503, {"idx": bv})
                    if day_idx in heavy_days:
                        for _ in range(30):
                            cj_info = task_rank_handlers._build_res_chengjiu_info(player_state.load_player(sim_uid))
                            cids = [
                                int(e["key"]) for e in (cj_info.get("info_list") or [])
                                if isinstance(ach_cfg.get(str(e["key"])), dict)
                                and (
                                    (int(ach_cfg[str(e["key"])].get("type", 0)) == 23 and 0 < int(e["value"]) <= int(ach_cfg[str(e["key"])].get("maximum", 0)))
                                    or (int(ach_cfg[str(e["key"])].get("type", 0)) != 23 and int(e["value"]) >= int(ach_cfg[str(e["key"])].get("maximum", 0)))
                                )
                            ]
                            if not cids:
                                break
                            for cid_i in cids:
                                _call_s(12505, {"cid": cid_i})
                        st_fy = player_state.load_player(sim_uid)
                        fy_clm = {str(x) for x in ((st_fy.get("tasks") or {}).get("fuyuan_claimed") or [])}
                        max_cb = int(task_rank_handlers._build_res_fuyuan_info(st_fy).get("power", 0))
                        for k, row in bokwon_tbl.items():
                            if isinstance(row, dict) and str(k) not in fy_clm and max_cb >= int(row.get("maximum", row.get("combat", row.get("target", 0))) or 0):
                                _call_s(12507, {"cid": int(k)})
                        st_rk = player_state.load_player(sim_uid)
                        for rt_str, grp in rc_tbl.items():
                            if str(rt_str).isdigit() and isinstance(grp, dict):
                                cv = task_rank_handlers._rank_current_value(st_rk, int(rt_str))
                                crt = {str(x) for x in (((st_rk.get("tasks") or {}).get("rank_claimed") or {}).get(rt_str) or [])}
                                for tk, row in grp.items():
                                    if str(tk).isdigit() and isinstance(row, dict) and str(tk) not in crt and cv >= int(row.get("task_reach", 0) or 0):
                                        _call_s(11704, {"type_num": 1, "rank_type": int(rt_str), "task_id": str(tk)})
                        if world_init_handlers._shanhai_chengjiu_red_val(player_state.load_player(sim_uid)):
                            for ent in (_find_s(_call_s(18701, None), 38701).get("info_list") or []):
                                _call_s(18702, {"cid": int(ent.get("key", 0))})

                    # 4) End-of-day invariants: 0 power drift, 0 stuck reddots on heavy days, bounded lists
                    st_end = player_state.load_player(sim_uid)
                    saved_cb = int(((st_end.get("teams") or {}).get("1") or {}).get("combat", 0))
                    recomp_cb = player_state.recompute_all_powers(json.loads(json.dumps(st_end)))
                    self.assertEqual(saved_cb, recomp_cb, f"Day{day_idx} power drift!")

                    if day_idx in heavy_days:
                        rd = world_init_handlers.compute_server_reddots(st_end)
                        for r_id in (100550101, 100550102, 100550104, 100540101, 1050601, 1050501, 1050401, 1050201, 1005201, 250305031, 250305032, 1001204, 1060401, 2001202, 2000301, 2000302):
                            self.assertEqual(rd.get(r_id), 0, f"Day{day_idx} dead 50010 reddot {r_id}={rd.get(r_id)}")
                        self.assertFalse(any(int(x.get("value", 0)) != 0 for x in world_init_handlers._build_shanhai_red_info(st_end)))
                        self.assertFalse(guild_social_handlers._chat_redbag_has_unclaimed(st_end))
                        self.assertEqual(int(guild_social_handlers._build_item_gift_info_payload(st_end).get("num", 0)), 0)

                    prev_week = iso_w
                    prev_month = m_str

                # Final Day-31 health assertions (4 week rollovers, 1 month/year rollover, list caps, xxl/farm/altar caps, bounded save size)
                self.assertEqual(week_rollovers, 4)
                self.assertEqual(month_rollovers, 1)
                st_final = player_state.load_player(sim_uid)
                self.assertLessEqual(len((st_final.get("guild") or {}).get("logs") or []), 40)
                self.assertLessEqual(len((st_final.get("guild") or {}).get("redbag_pool") or []), 30)
                self.assertLessEqual(len((st_final.get("chat") or {}).get("world") or []), 50)
                self.assertLessEqual(len((st_final.get("chat") or {}).get("guild") or []), 50)
                self.assertLessEqual(len(((st_final.get("chat") or {}).get("private") or {}).get("npc_100002") or []), 50)
                self.assertLessEqual(len((st_final.get("farm") or {}).get("events") or []), 20)
                self.assertLessEqual(len((st_final.get("house_work") or {}).get("rob_logs") or []), 30)
                self.assertLessEqual(len((st_final.get("vein") or {}).get("reports") or []), 30)
                self.assertLessEqual(len((st_final.get("fszc") or {}).get("records") or []), 30)
                self.assertLessEqual(len((st_final.get("world_map") or {}).get("history") or []), 30)
                self.assertLessEqual(len((st_final.get("world_map") or {}).get("reports") or []), 30)
                self.assertLessEqual(len((st_final.get("xianmai") or {}).get("records") or []), 30)
                self.assertLessEqual(len((st_final.get("jiujie") or {}).get("records") or []), 30)
                self.assertLessEqual(len((st_final.get("tiandao") or {}).get("world_bets") or []), 50)
                self.assertLessEqual(len((st_final.get("tiandao") or {}).get("shanhai_fight_votes") or []), 50)
                self.assertLessEqual(len(st_final.get("battle_videos") or {}), 20)
                # Long-horizon level caps match 2026 client config bounds (38 xiaoxiaole levels)!
                self.assertLessEqual(int(((st_final.get("shanhai_ext") or {}).get("xxl_lv", 1))), 38)
                self.assertLessEqual(int(((st_final.get("farm") or {}).get("lv", 1))), 50)
                self.assertLessEqual(int((((st_final.get("farm") or {}).get("guard") or {}).get("skills") or {}).get("1", 0)), 30)
                self.assertLessEqual(int((((st_final.get("farm") or {}).get("guard") or {}).get("tujian_lvs") or {}).get("1", 0)), 20)
                self.assertLess(os.path.getsize(sim_sp), 800 * 1024, f"Day-31 save bloated: {os.path.getsize(sim_sp)}B")
        finally:
            if os.path.exists(sim_sp):
                os.remove(sim_sp)

    def test_r22a_audit_p1_3_dirty_lists_p2_1_xxl_clamp_p2_2_private_evict(self) -> None:
        """R22A Audit P1-3, P2-1, P2-2: dirty-type immunity across all 6+ bounded lists, legacy xxl_lv>30 clamp, private chat eviction skipping to_pid."""
        uid = "r22a_audit_fix_u"
        sp = player_state._save_path(uid)
        if os.path.exists(sp):
            os.remove(sp)
        try:
            sess = _DummySession(uid)

            def _call_u(mid: int, payload: dict | None = None):
                body = proto_schema.encode_by_id(mid, payload or {}) if payload is not None else b""
                pkts = self.h[mid](sess, body)
                return [(t, m, proto_schema.decode_by_id(m, b) if b else {}) for t, m, b in pkts]

            st = player_state.load_player(uid)
            st["currencies"]["200000003"] = 50000
            st["currencies"]["200000002"] = 500000
            player_state.save_player(uid, st)

            # --- P1-3: Dirty-type immunity across all 6+ bounded append/truncation sites ---
            # 1) guild.redbag_pool / redbags_bought / redbag_packets_claimed
            def _corrupt_guild(s):
                s["guild"] = {"id": 10001, "name": "长生宗", "redbag_pool": "corrupt", "redbags_bought": 123, "redbag_packets_claimed": "bad"}
            player_state.mutate_player(uid, _corrupt_guild)
            _call_u(11825, {"redid": "1"})
            _call_u(11855, {"red_id": "1"})
            st_g = player_state.load_player(uid)
            self.assertIsInstance(st_g["guild"]["redbag_pool"], list)
            self.assertLessEqual(len(st_g["guild"]["redbag_pool"]), 30)

            # 2) chat / chat.private / chat.private[peer] / chat.world / chat.guild
            player_state.mutate_player(uid, lambda s: s.__setitem__("chat", "corrupt"))
            _call_u(11303, {"type": 4, "to_player_id": "npc_100002", "content": "hi"})
            player_state.mutate_player(uid, lambda s: s["chat"].update({"private": "bad", "world": 123, "guild": "bad"}))
            _call_u(11303, {"type": 4, "to_player_id": "npc_100002", "content": "hi2"})
            _call_u(11303, {"type": 1, "content": "w1"})
            _call_u(11303, {"type": 2, "content": "g1"})
            player_state.mutate_player(uid, lambda s: s["chat"]["private"].__setitem__("npc_100002", 999))
            _call_u(11303, {"type": 4, "to_player_id": "npc_100002", "content": "hi3"})
            st_c = player_state.load_player(uid)
            self.assertIsInstance(st_c["chat"]["private"], dict)
            self.assertIsInstance(st_c["chat"]["private"]["npc_100002"], list)
            self.assertIsInstance(st_c["chat"]["world"], list)
            self.assertIsInstance(st_c["chat"]["guild"], list)

            # 3) house_work.rob_logs
            player_state.mutate_player(uid, lambda s: s.__setitem__("house_work", {"rob_logs": 123}))
            _call_u(13308, {"type": 1})
            self.assertIsInstance(player_state.load_player(uid)["house_work"]["rob_logs"], list)

            # 4) fszc.records (18103 & 18117)
            player_state.mutate_player(uid, lambda s: s.__setitem__("fszc", {"action_pts": 10, "records": "bad", "captured": 123}))
            _call_u(18103, {"id": "1_1", "type": 1})
            self.assertIsInstance(player_state.load_player(uid)["fszc"]["records"], list)
            player_state.mutate_player(uid, lambda s: s["fszc"].__setitem__("records", 456))
            _call_u(18117, {"pass": 1})
            self.assertIsInstance(player_state.load_player(uid)["fszc"]["records"], list)

            # 5) jiujie.records (14806)
            player_state.mutate_player(uid, lambda s: s.__setitem__("jiujie", {"records": 123}))
            _call_u(14806, {})
            self.assertIsInstance(player_state.load_player(uid)["jiujie"]["records"], list)

            # 6) tiandao.world_bets (12706) & shanhai_fight_votes (18502) & shanhai_ext.chronicle (18906)
            player_state.mutate_player(uid, lambda s: s.__setitem__("tiandao", {"world_bets": "bad", "shanhai_fight_votes": 123}))
            _call_u(12706, {"playerid": "9001", "num": 10})
            _call_u(18502, {"id": 1, "team_list": [1], "type": 1})
            st_td = player_state.load_player(uid)
            self.assertIsInstance(st_td["tiandao"]["world_bets"], list)
            self.assertIsInstance(st_td["tiandao"]["shanhai_fight_votes"], list)
            player_state.mutate_player(uid, lambda s: s.__setitem__("shanhai_ext", {"chronicle": 123, "codes": 999}))
            _call_u(18906, {"code": "R22ATEST"})
            self.assertIsInstance(player_state.load_player(uid)["shanhai_ext"]["chronicle"], list)

            # --- P2-1: Legacy xxl_lv > 38 (2026 xiaoxiaolegameConfig max=38) clamped safely on read & update ---
            def _seed_legacy_xxl_39(s):
                s["shanhai_ext"] = {"xxl_lv": 39, "xxl_claimed": list(range(1, 38)), "xxl_box_claimed": []}
            player_state.mutate_player(uid, _seed_legacy_xxl_39)
            r_read = _call_u(19805, {"type": 1})[0][2]
            self.assertEqual(r_read["id"], 38)
            self.assertEqual(r_read["chapter"], 4)
            r_clr = _call_u(19805, {"type": 2, "id": 38})[0][2]
            self.assertEqual(r_clr["award"], 1)
            self.assertEqual(r_clr["id"], 38)
            self.assertEqual(r_clr["chapter"], 4)
            self.assertEqual(player_state.load_player(uid)["shanhai_ext"]["xxl_lv"], 38)

            def _seed_legacy_xxl_45(s):
                s["shanhai_ext"] = {"xxl_lv": 45, "xxl_claimed": list(range(1, 39)), "xxl_box_claimed": []}
            player_state.mutate_player(uid, _seed_legacy_xxl_45)
            r_dup_pkts = _call_u(19805, {"type": 2, "id": 45})
            r_dup = r_dup_pkts[0][2]
            self.assertNotIn(50006, [m for _, m, _ in r_dup_pkts])
            self.assertEqual(r_dup["award"], 1)  # stage 38 itself is already cleared
            self.assertEqual(r_dup["id"], 38)
            self.assertEqual(r_dup["chapter"], 4)
            r_box_pkts = _call_u(19805, {"type": 3, "id": 38})
            r_box = r_box_pkts[0][2]
            self.assertIn(50006, [m for _, m, _ in r_box_pkts])
            self.assertIn("38#1", r_box["reward"])
            self.assertEqual(r_box["award"], 1)
            self.assertEqual(r_box["id"], 38)
            self.assertEqual(player_state.load_player(uid)["shanhai_ext"]["xxl_lv"], 38)

            # --- P2-2: chat.private eviction skips to_pid when to_pid is the oldest key ---
            def _seed_51_peers(s):
                priv = {}
                for i in range(51):
                    priv[f"peer_{i:03d}"] = [{"id": i, "content": f"m{i}"}]
                s["chat"] = {"world": [], "private": priv}
            player_state.mutate_player(uid, _seed_51_peers)
            _call_u(11303, {"type": 4, "to_player_id": "peer_000", "content": "oldest_peer_msg"})
            priv_after = player_state.load_player(uid)["chat"]["private"]
            self.assertEqual(len(priv_after), 50)
            self.assertIn("peer_000", priv_after)
            self.assertNotIn("peer_001", priv_after)
            self.assertTrue(any(m.get("content") == "oldest_peer_msg" for m in priv_after["peer_000"]))
        finally:
            if os.path.exists(sp):
                os.remove(sp)

    def test_r23a_official_polish_14_subsystems_guards_zerowrite_and_real_save(self) -> None:
        """R23A A1: 14 official-server-grade subsystem upgrades, negative/cap guards, cold cross-day RO 0-write, and real-save replay."""
        import mock_ws
        import shutil
        from unittest import mock

        # 1) XXL 19805 preserves rewardArr box flags on clear/claim/reject; TowerBattle 19802 blocks skip & caps at 100
        self.assertEqual(self._call(19802, {"id": 9999})[0][2]["level_id"], 1)
        self.assertEqual(self._call(19802, {"id": 1})[0][2]["level_id"], 2)
        r_x1_pkts = self._call(19805, {"type": 2, "id": 1})
        r_x1 = r_x1_pkts[0][2]
        self.assertEqual(r_x1["id"], 2)
        self.assertEqual(r_x1["award"], 0)  # next stage (2) is uncleared & playable
        self.assertIn(50006, [m for _, m, _ in r_x1_pkts])
        self.assertIn("1#0", r_x1["reward"])  # unclaimed box explicitly emitted as <id>#0
        r_b1_pkts = self._call(19805, {"type": 3, "id": 1})
        r_b1 = r_b1_pkts[0][2]
        self.assertIn(50006, [m for _, m, _ in r_b1_pkts])
        self.assertEqual(r_b1["award"], 0)
        self.assertIn("1#1", r_b1["reward"])
        r_x2_pkts = self._call(19805, {"type": 2, "id": 2})
        r_x2 = r_x2_pkts[0][2]
        self.assertEqual(r_x2["id"], 3)
        self.assertEqual(r_x2["award"], 0)
        self.assertIn(50006, [m for _, m, _ in r_x2_pkts])
        self.assertIn("1#1", r_x2["reward"])  # claimed box flag preserved across subsequent clears!
        r_x_rej_pkts = self._call(19805, {"type": 2, "id": 99})
        r_x_rej = r_x_rej_pkts[0][2]
        self.assertEqual(r_x_rej["award"], 0)
        self.assertNotIn(50006, [m for _, m, _ in r_x_rej_pkts])
        self.assertIn("1#1", r_x_rej["reward"])

        # 2) Homeland 14509/14502/14503 dispatch timer_idx & reward scaling + 14512 unowned bag CID guard
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("14509 bad fid wrote disk!")):
            self.assertEqual(self._call(14509, {"id": 99, "partner": "p_1001", "timer_idx": 2})[0][2]["success"], 0)
        p_pull = self._call(14509, {"id": 2, "partner": "p_1001", "timer_idx": 3})
        self.assertEqual(p_pull[0][2]["success"], 1)
        self.assertIn(34501, [m for _, m, _ in p_pull])
        adv2 = self._call(14502, {"id": 2})[0][2]
        self.assertGreater(adv2["timer"], 3600)
        self.assertEqual(adv2["default_idx"], 3)
        self.assertEqual(self._call(14503, {"id": 2})[0][2]["success"], 1)
        self.assertEqual(self._call(14502, {"id": 2})[0][2]["timer"], 0)
        # 14512 blocks decomposing an unowned bag CID (>=200000000)
        self.assertEqual(self._call(14512, {"count": 10, "cid": "209999999"})[0][2]["suc"], 0)

        # 3) House 13304 cold cross-day RO 0-write + 13308 daily cap 5
        player_state.mutate_player(self.uid, lambda s: s.setdefault("welfare", {}).__setitem__("last_reset_day", "2020-01-01"))
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("13304 RO wrote disk on cross-day!")):
            self.assertEqual(self._call(13304, {"msg": 1})[0][2]["success"], 1)
        for _ in range(5):
            self.assertIn(50001, [m for _, m, _ in self._call(13308, {"type": 1})])
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("13308 capped wrote disk!")):
            capped_rob = self._call(13308, {"type": 1})
            self.assertNotIn(50001, [m for _, m, _ in capped_rob])

        # 4) Farm pet team 14615 persistence, 14614 daily cap 10, 14711 sweep cap, 14712 uncleared chapter guard
        self.assertEqual(self._call(14615, {"type": 2, "team": "1", "change_team": "101_0_0"})[1][2]["change_team"], "101_0_0")
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("14615 RO query wrote disk!")):
            self.assertEqual(self._call(14615, {"type": 1, "team": "1"})[1][2]["change_team"], "101_0_0")
        self.assertEqual(self._call(14615, {"type": 3, "team": "1"})[1][2]["change_team"], "0_0_0")
        for i in range(10):
            self._call(14614, {"playerid": f"9001{i:02d}"})
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("14614 capped wrote disk!")):
            self.assertNotIn(50006, [m for _, m, _ in self._call(14614, {"playerid": "900199"})])
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("14712 uncleared chap wrote disk!")):
            self.assertNotIn(50006, [m for _, m, _ in self._call(14712, {"chapter_id": 9})])
        self.assertEqual(self._call(14711, {"chapter_id": 99, "pass_id": 1})[0][2]["result"], 0)
        self.assertEqual(self._call(14711, {"chapter_id": 1, "pass_id": 1})[0][2]["result"], 1)
        self.assertIn(50006, [m for _, m, _ in self._call(14712, {"chapter_id": 1})])

        # 5) Fish tank 15402 op<=0 zero-write + 15406 invalid ground zero-write
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("15402 op=0 wrote disk!")):
            self._call(15402, {"msg": 0})
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("15406 invalid ground wrote disk!")):
            self._call(15406, {"type": 3, "id": 99})

        # 6) Lucky turning 11147 cap zero-write + theme wheel 3100304 pity info
        tw_infos = {kv["key"]: kv["value"] for kv in self._call(11102, {"id": 3100304, "main_id": 0})[0][2]["infos"]}
        self.assertIn("pity", tw_infos)
        player_state.mutate_player(self.uid, lambda s: s.setdefault("tasks", {}).__setitem__("lucky_turning", {"count": 0, "spins": 100, "is_task": 0}))
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("11147 capped wrote disk!")):
            self.assertEqual(self._call(11147, {"type": 2})[0][2]["award"], -1)

        # 7) Appearance 11505/11506 live sync to chat history 11301 & guild roster 31812 + rank 11701
        self._call(11802, {"guildname": "灵霄宗", "declaration": "欢迎"})
        self._call(11303, {"type": 1, "content": "换装前发言"})
        p_set = self._call(11505, {"type": 1, "uid": "60000003"})
        self.assertEqual(p_set[0][2]["success"], 1)
        self.assertIn(31812, [m for _, m, _ in p_set])
        p_rename = self._call(11506, {"name": "太初真君"})
        self.assertIn(31812, [m for _, m, _ in p_rename])
        hist = self._call(11301, {"msg": 1})[0][2]["chats"]
        my_msgs = [c for c in hist if c.get("content") == "换装前发言"]
        self.assertTrue(my_msgs and my_msgs[-1]["name"] == "太初真君" and my_msgs[-1]["head"].startswith("60000003_"))

        # 8) Friends 12002 self-blacklist & empty uid guard + 12003 excludes blacklist + 12001(7) rotation
        my_pid = str(player_state.load_player(self.uid)["role"]["player_id"])
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("12002 empty uid wrote disk!")):
            self.assertEqual(self._call(12002, {"uid": "", "type": 2})[0][2]["success"], 0)
        self.assertEqual(self._call(12002, {"uid": my_pid, "type": 7})[0][2]["success"], 0)
        recs1 = [x["uid"] for x in self._call(12001, {"type": 7})[0][2]["infos"]]
        recs2 = [x["uid"] for x in self._call(12001, {"type": 7})[0][2]["infos"]]
        self.assertTrue(recs1 and recs2 and recs1 != recs2)
        target_blk = recs1[0]
        self._call(12002, {"uid": target_blk, "type": 7})
        found_uids = [x["uid"] for x in self._call(12003, {"word": ""})[0][2]["infos"]]
        self.assertNotIn(target_blk, found_uids)

        # 9) Guild 11818 pushes 31817+31813 & rejects invalid with 0 write; 11848 duplicate seat 0 write
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("11818 invalid skill wrote disk!")):
            self.assertEqual(self._call(11818, {"skillid": "attribute_999", "skilltype": "1"})[0][2]["suc"], 0)
        player_state.mutate_player(self.uid, lambda s: (player_state.modify_currency(s, 200000007, 50000), player_state.modify_currency(s, 200000002, 500000)))
        sk_up = self._call(11818, {"skillid": "attribute_1", "skilltype": "1"})
        self.assertIn(31817, [m for _, m, _ in sk_up])
        self.assertIn(31813, [m for _, m, _ in sk_up])
        self._call(11848, {"type": 2, "seat": 4})
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("11848 dup seat wrote disk!")):
            self._call(11848, {"type": 2, "seat": 4})

        # 10) WorldMap 13412/13413 bookmark add/remove + 13409 cached replay 0-write
        self._call(13412, {"doing_type": 1, "obj_id": 105})
        pts_added = self._call(13413, {"msg": 1})[0][2]["points"]
        self.assertEqual(len(pts_added), 1)
        added_pt = pts_added[0]
        self._call(13412, {"doing_type": 2, "obj_id": 105})
        pts_removed = self._call(13413, {"msg": 1})[0][2]["points"]
        self.assertNotIn(added_pt, pts_removed)
        self._call(13409, {"video_id": "401134090"})
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("13409 cached replay wrote disk!")):
            self.assertEqual(self._call(13409, {"video_id": "401134090"})[0][1], 50001)

        # 11) NewXianmai 19606 real lineup + 19607 attack_num==0 guard + 19602 pure RO viewport query & bounds
        form_r = self._call(19606, {"id": 1})[0][2]
        self.assertGreater(len(form_r["lineup"]), 0)
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("19602 RO viewport query wrote disk!")):
            self.assertEqual(self._call(19602, {"build_list": []})[0][2]["success"], 1)
            self.assertEqual(self._call(19602, {"build_list": [1, 2]})[0][2]["success"], 1)
        self.assertEqual(self._call(19602, {"build_list": [999]})[0][2]["success"], 0)
        player_state.mutate_player(self.uid, lambda s: s.setdefault("xianmai", {}).__setitem__("attack_num", 0))
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("19607 0-atk wrote disk!")):
            r_no_atk = self._call(19607, {"id": 1, "type": "1", "attack": 1})
            self.assertNotIn(50001, [m for _, m, _ in r_no_atk])

        # 12) ShanHai 18603/18604 guild name + 18607 valid 6-field team + 18901 dynamic chronicle
        self.assertEqual(self._call(18603, {"qi_color": 3, "qi_id": 4})[0][2]["name"], "灵霄宗")
        self._call(18607, {"teams": [], "type": 2})
        sh_teams = self._call(18606, {"msg": 1})[0][2]["team"]
        self.assertTrue(any(t.startswith("42#") and len(t.split("#")) >= 6 for t in sh_teams))
        self.assertGreaterEqual(len(self._call(18901, {"msg": 1})[0][2]["infos"]), 2)

        # 13) Vein 18007 area_id clamped to 10 (exploit guard) + FSZC 18104/18111/18112
        self.assertEqual(self._call(18007, {"area_id": 999999, "type": 1})[0][2]["area"], "10")
        self._call(18103, {"id": "2_3", "type": 1})
        self.assertGreaterEqual(self._call(18104, {"msg": 1})[0][2]["resist_num"], 2)
        self._call(18111, {"video_id": "407018111"})
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("18111 cached replay wrote disk!")):
            self.assertEqual(self._call(18111, {"video_id": "407018111"})[0][1], 50001)
        en18112 = self._call(18112, {"msg": 1})[0][2]
        self.assertEqual(len(en18112["partner_list"]), 5)
        self.assertTrue(all(str(p.get("uid", "")).startswith("fszc_guard_") for p in en18112["partner_list"]))

        # 14) Real save save_shjtest.json read-only clone replay: exact 530,355 combat & 0 RO writes
        vet_uid = f"r23a_social_vet_{os.getpid()}"
        vet_path = os.path.join(player_state.SAVE_DIR, f"save_{vet_uid}.json")
        orig_path = os.path.join(player_state.SAVE_DIR, "save_shjtest.json")
        shutil.copy2(orig_path, vet_path)
        try:
            vet_st = player_state.load_player(vet_uid)
            self.assertEqual(player_state.recompute_all_powers(vet_st), 530355)
            vet_sess = mock_ws.ClientSession(conn=None, addr=("127.0.0.1", 0))
            vet_sess.uid = vet_uid
            with mock.patch.object(player_state, "save_player", side_effect=AssertionError("Vet RO call wrote disk!")):
                for mid, pl in [
                    (13304, {"msg": 1}),
                    (11147, {"type": 1}),
                    (14502, {"id": 1}),
                    (14615, {"type": 1, "team": "1"}),
                    (19606, {"id": 1}),
                    (12001, {"type": 7}),
                    (18901, {"msg": 1}),
                    (18104, {"msg": 1}),
                    (18112, {"msg": 1}),
                ]:
                    raw = proto_schema.encode_by_id(mid, pl) if pl else b""
                    out = mock_ws.HANDLERS[mid](vet_sess, raw)
                    self.assertTrue(len(out) >= 1)
        finally:
            if os.path.exists(vet_path):
                os.remove(vet_path)

    def test_r23a_rework_6_audit_items_regression(self) -> None:
        """R23A Rework: P1-1 (19805), P1-2 (11117), P1-3 (13412/13413), P1-4 (12001/11844/11848 dirty), P2-1 (0-write), P2-2 (3100304/3100350)."""
        from unittest import mock

        # --- P1-1: 19805 XXL closed loop (clear -> claim box -> advance & keep playing) ---
        q0 = self._call(19805, {"type": 1})[0][2]
        self.assertEqual(q0["id"], 1)
        self.assertEqual(q0["award"], 0)
        self.assertIn("3#0", q0["reward"])
        self.assertIn("6#0", q0["reward"])
        self.assertIn("10#0", q0["reward"])
        for stg in (1, 2, 3):
            p_clr = self._call(19805, {"type": 2, "id": stg})
            self.assertIn(50006, [m for _, m, _ in p_clr])
            self.assertEqual(p_clr[0][2]["id"], stg + 1)
            self.assertEqual(p_clr[0][2]["award"], 0)  # next stage MUST remain unlocked!
        # Milestone box 3 is unlocked and explicitly marked 3#0 before claim
        q3 = self._call(19805, {"type": 1})[0][2]
        self.assertIn("3#0", q3["reward"])
        # Claim box 3 -> flips to 3#1, emits 50006, and keeps stage 4 unlocked (award=0)
        p_box3 = self._call(19805, {"type": 3, "id": 3})
        self.assertIn(50006, [m for _, m, _ in p_box3])
        self.assertIn("3#1", p_box3[0][2]["reward"])
        self.assertEqual(p_box3[0][2]["id"], 4)
        self.assertEqual(p_box3[0][2]["award"], 0)
        # Continue clearing stage 4 freely
        p_clr4 = self._call(19805, {"type": 2, "id": 4})
        self.assertIn(50006, [m for _, m, _ in p_clr4])
        self.assertEqual(p_clr4[0][2]["id"], 5)
        self.assertEqual(p_clr4[0][2]["award"], 0)
        self.assertIn("3#1", p_clr4[0][2]["reward"])
        self.assertIn("6#0", p_clr4[0][2]["reward"])

        # --- P1-2: 11117 JieriBoss returns only valid numeric attributeListConfig keys, never 'status' ---
        r_11117 = self._call(11117, {"act_id": 1001, "cids": 12010212})[0][2]
        pros = r_11117["partner"]["pros"]
        pro_keys = [kv["key"] for kv in pros]
        self.assertTrue(pro_keys, "11117 must return non-empty numeric attribute pros")
        self.assertNotIn("status", pro_keys)
        self.assertTrue(all(str(k).isascii() and str(k).isdigit() for k in pro_keys))
        self.assertTrue({"1001", "1002", "1003", "1004"}.issubset(set(pro_keys)))

        # --- P1-3: 13412/13413 WorldMyPointItem 8-part _ format + legacy comma normalization ---
        def _seed_legacy_comma_pt(s):
            s.setdefault("world_map", {})["bookmarks"] = ["22,33", "bad_raw"]
        player_state.mutate_player(self.uid, _seed_legacy_comma_pt)
        pts_norm = self._call(13413, {"msg": 1})[0][2]["points"]
        self.assertGreaterEqual(len(pts_norm), 1)
        for pt in pts_norm:
            parts = str(pt).split("_")
            self.assertEqual(len(parts), 8, f"Expected 8-part _ bookmark, got {pt}")
            px_x = int(parts[1])
            px_y = int(parts[2])
            self.assertEqual(px_x % 240, 0)
            self.assertEqual(px_y % 120, 0)
            self.assertGreater(int(parts[7]), 0)
        self.assertTrue(any(p.split("_")[1] == str(22 * 240) and p.split("_")[2] == str(33 * 120) for p in pts_norm))
        # Add and remove bookmark via 13412
        self.assertEqual(self._call(13412, {"doing_type": 1, "obj_id": 305})[0][2]["is_ok"], 1)
        pts_with_305 = self._call(13413, {"msg": 1})[0][2]["points"]
        self.assertTrue(any(p.startswith("305_") and len(p.split("_")) == 8 for p in pts_with_305))
        self.assertEqual(self._call(13412, {"doing_type": 2, "obj_id": 305})[0][2]["is_ok"], 1)
        pts_without_305 = self._call(13413, {"msg": 1})[0][2]["points"]
        self.assertFalse(any(p.startswith("305_") for p in pts_without_305))

        # --- P2-1: Zero save_player on ALL rejection / no-op paths of 11818, 11505, 14512 ---
        # 11818: invalid skillid, Unicode '²', invalid skilltype, max level, insufficient currency
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("11818 invalid wrote disk!")):
            self.assertEqual(self._call(11818, {"skillid": "attribute_999", "skilltype": "1"})[0][2]["suc"], 0)
            self.assertEqual(self._call(11818, {"skillid": "attribute_²", "skilltype": "1"})[0][2]["suc"], 0)
            self.assertEqual(self._call(11818, {"skillid": "attribute_1", "skilltype": "999"})[0][2]["suc"], 0)
        player_state.mutate_player(self.uid, lambda s: s.setdefault("guild", {}).setdefault("skills", {}).__setitem__("1", 9999))
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("11818 max-level wrote disk!")):
            r_max = self._call(11818, {"skillid": "attribute_1", "skilltype": "1"})[0][2]
            self.assertEqual(r_max["suc"], 0)
            self.assertEqual(r_max["skilllevel"], 9999)
        def _zero_skill_cost_curr(s):
            s.setdefault("guild", {}).setdefault("skills", {})["1"] = 0
            s.setdefault("currencies", {})["200000002"] = 0
            s.setdefault("currencies", {})["200000007"] = 0
        player_state.mutate_player(self.uid, _zero_skill_cost_curr)
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("11818 broke wrote disk!")):
            self.assertEqual(self._call(11818, {"skillid": "attribute_1", "skilltype": "1"})[0][2]["suc"], 0)

        # 11505: invalid type, empty/unowned/Unicode uid, AND already-equipped no-op -> 0 writes
        self.assertEqual(self._call(11505, {"type": 1, "uid": "60000003"})[0][2]["success"], 1)
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("11505 reject/noop wrote disk!")):
            self.assertEqual(self._call(11505, {"type": 0, "uid": "60000003"})[0][2]["success"], 0)
            self.assertEqual(self._call(11505, {"type": 99, "uid": "60000003"})[0][2]["success"], 0)
            self.assertEqual(self._call(11505, {"type": 1, "uid": ""})[0][2]["success"], 0)
            self.assertEqual(self._call(11505, {"type": 1, "uid": "99999999"})[0][2]["success"], 0)
            self.assertEqual(self._call(11505, {"type": 1, "uid": "²"})[0][2]["success"], 0)
            # Re-equipping exact same head is an idempotent no-op with 0 writes
            r_noop = self._call(11505, {"type": 1, "uid": "60000003"})
            self.assertEqual(r_noop[0][2]["success"], 1)

        # 14512: invalid count, daily cap exceeded, unowned bag CID -> 0 writes
        import datetime as _dt
        def _seed_fen_cap(s):
            hl = s.setdefault("homeland", {})
            hl["fen_date"] = _dt.date.today().isoformat()
            hl["fen_used_today"] = 450
        player_state.mutate_player(self.uid, _seed_fen_cap)
        with mock.patch.object(player_state, "save_player", side_effect=AssertionError("14512 reject wrote disk!")):
            self.assertEqual(self._call(14512, {"count": 0, "cid": "1"})[0][2]["suc"], 0)
            self.assertEqual(self._call(14512, {"count": -3, "cid": "1"})[0][2]["suc"], 0)
            self.assertEqual(self._call(14512, {"count": 201, "cid": "1"})[0][2]["suc"], 0)
            self.assertEqual(self._call(14512, {"count": 60, "cid": "1"})[0][2]["suc"], 0)
            self.assertEqual(self._call(14512, {"count": 10, "cid": "209999999"})[0][2]["suc"], 0)

        # --- P2-2: 3100304 & 3100350 change[0] stays in valid big-prize index (-1..3), never spin count ---
        player_state.mutate_player(self.uid, lambda s: player_state.modify_currency(s, 200000003, 50000))
        for aid in (3100304, 3100350):
            self.assertEqual(self._call(11103, {"id": aid, "main_id": 900000, "infos": [{"key": "roll", "value": "1"}]})[0][2]["success"], 1)
            self.assertEqual(self._call(11103, {"id": aid, "main_id": 900000, "infos": [{"key": "roll", "value": "10"}]})[0][2]["success"], 1)
            info_map = {kv["key"]: kv["value"] for kv in self._call(11102, {"id": aid, "main_id": 900000})[0][2]["infos"]}
            self.assertEqual(info_map["times"], "11")
            cparts = str(info_map["change"]).split("_")
            self.assertEqual(len(cparts), 2)
            self.assertIn(int(cparts[0]), (0, 1, 2, 3), f"change[0] must stay big-prize idx, got {info_map['change']}")
            self.assertIn("pity", info_map)
        # Legacy out-of-range change="25_99" auto-normalized on read
        def _seed_dirty_tw(s):
            s.setdefault("tasks", {}).setdefault("theme_wheel", {})["3100304"] = {"times": 25, "award": "1", "change": "25_99"}
        player_state.mutate_player(self.uid, _seed_dirty_tw)
        tw_clean = {kv["key"]: kv["value"] for kv in self._call(11102, {"id": 3100304, "main_id": 900000})[0][2]["infos"]}
        self.assertIn(int(str(tw_clean["change"]).split("_")[0]), (-1, 0, 1, 2, 3))

        # --- P1-4: Dirty-save stress test on 12001, 11844, 11848 (0 AttributeError/ValueError/TypeError) ---
        dirty_disk_cases = [
            {"friends": None, "xianmai": None, "currencies": None, "guild": None},
            {"friends": ["bad"], "xianmai": "bad", "currencies": ["bad"], "guild": True},
        ]
        dirty_mem_cases = [
            {"friends": None, "xianmai": None, "currencies": None, "bag": None, "role": None, "guild": None},
            {"friends": ["bad"], "xianmai": "bad", "currencies": ["bad"], "bag": {"not": "list"}, "role": 123, "guild": True},
            {
                "friends": {
                    "list": [None, "bad", {"uid": "u1", "head": "²", "head_frame": float("nan"), "power": float("inf"), "level": "abc", "offline_secs": True}],
                    "sent_uids": 123,
                    "recv_uids": None,
                    "requests": "bad",
                    "blacklist": [123, {"uid": "b1", "power": "²"}],
                    "daily_reset_day": 999,
                },
                "xianmai": {
                    "buy_times": "²",
                    "count": float("nan"),
                    "items": float("inf"),
                    "flop_refresh_today": "bad",
                    "flop_board": {"1": ["²", "bad"], "2": [None, float("nan")], "3": "bad"},
                    "flopped_seats": 123,
                },
                "currencies": {"200000003": "²", "200000005": float("inf")},
                "bag": "not_a_list",
                "guild": {"id": "²", "logs": "bad"},
            },
        ]
        for patch_d in dirty_disk_cases:
            def _apply_dirty(st, _p=patch_d):
                for k, v in _p.items():
                    st[k] = v
            player_state.mutate_player(self.uid, _apply_dirty)
            for ft in (1, 2, 3, 4, 5, 6, 7):
                self.assertTrue(len(self._call(12001, {"type": ft})) >= 1)
            self.assertTrue(len(self._call(11844, {"msg": 1})) >= 1)
            for flt in (1, 2, 3):
                self.assertTrue(len(self._call(11848, {"type": flt, "seat": 2})) >= 1)
        for patch_m in dirty_mem_cases:
            st_dirty = player_state.load_player(self.uid)
            for k, v in patch_m.items():
                st_dirty[k] = v
            with mock.patch.object(player_state, "load_player", return_value=st_dirty), \
                 mock.patch.object(player_state, "load_player_with_resets", return_value=st_dirty), \
                 mock.patch.object(player_state, "mutate_player", side_effect=lambda _u, fn: (fn(st_dirty), st_dirty)[1]):
                for ft in (1, 2, 3, 4, 5, 6, 7):
                    self.assertTrue(len(self._call(12001, {"type": ft})) >= 1)
                self.assertTrue(len(self._call(11844, {"msg": 1})) >= 1)
                for flt in (1, 2, 3):
                    self.assertTrue(len(self._call(11848, {"type": flt, "seat": 2})) >= 1)


if __name__ == "__main__":
    unittest.main()
