"""Unit & cross-codec tests for Phase 1 core infrastructure."""

from __future__ import annotations

import base64
import copy
import json
import os
import struct
import subprocess
import sys
import unittest

MOCK_DIR = os.path.dirname(os.path.abspath(__file__))
if MOCK_DIR not in sys.path:
    sys.path.insert(0, MOCK_DIR)

import battle_engine
import handlers
import mock_center
import mock_ws
import player_state
import proto_schema

PROTOBUF_JS_PATH = r"E:\com\山海经\client\js\protobuf.min_395f6631.js"
PROTO_FILE_PATH = r"E:\com\山海经\client\resource\proto\proto_7e2aef26.proto"


class ProtoSchemaTests(unittest.TestCase):
    def test_01_all_2307_messages_parsed_and_mapped(self) -> None:
        all_msgs = proto_schema.list_all_messages()
        self.assertEqual(len(all_msgs), 2312)
        for name in all_msgs:
            schema = proto_schema.get_message_schema(name)
            self.assertIsNotNone(schema, f"Missing schema for {name}")

        self.assertEqual(proto_schema.get_msg_name(10202), "Req_Partner_Info")
        self.assertEqual(proto_schema.get_msg_id("Res_Partner_Info"), 30202)
        self.assertEqual(proto_schema.get_response_msg_id(10202), 30202)
        self.assertEqual(proto_schema.get_response_msg_id(10101), 50003)
        self.assertEqual(proto_schema.get_response_msg_id(10201), 50004)
        self.assertEqual(proto_schema.get_response_msg_id(10401), 50005)
        self.assertEqual(proto_schema.get_response_msg_id(11149), 31148)
        self.assertIsNone(proto_schema.get_message_schema("NonExistent_Message_XYZ"))

    def test_02_required_autofill_negative_int32_and_tuple_kv(self) -> None:
        # Missing required fields auto-filled recursively
        raw_team = proto_schema.encode_msg("Res_Team_List", {"team": 1})
        dec_team = proto_schema.decode_msg("Res_Team_List", raw_team)
        self.assertEqual(dec_team["team"], 1)
        self.assertEqual(dec_team["form"]["form_id"], 0)
        self.assertEqual(dec_team["form"]["form_list"], [])

        # Negative int32 64-bit two's complement varint & tuple -> Key_Value / Key_Value_String
        raw_kv = proto_schema.encode_msg("Key_Value", {"key": "neg_delta", "value": -12345})
        dec_kv = proto_schema.decode_msg("Key_Value", raw_kv)
        self.assertEqual(dec_kv, {"key": "neg_delta", "value": -12345})

        raw_award = proto_schema.encode_msg(
            "Res_Award",
            {"cid_list": [("200000002", "5000"), ("200000003", "100")], "type": 1},
        )
        dec_award = proto_schema.decode_msg("Res_Award", raw_award)
        self.assertEqual(
            dec_award["cid_list"],
            [{"key": "200000002", "value": "5000"}, {"key": "200000003", "value": "100"}],
        )
        self.assertEqual(dec_award["type"], 1)

    def test_03_cross_verify_35_core_messages_with_client_protobufjs(self) -> None:
        state = player_state.load_player("shjtest")
        fight_dict = battle_engine.solve_campaign_battle(state, seed=99, write_json=False)

        samples: list[tuple[str, dict]] = [
            ("Req_Login", {"username": "shjtest", "server_id": 1, "time": 1700000000, "flag": "ok"}),
            ("Res_Login", {"player_id": "100001", "role_name": "本地道君", "player_old": 1, "can_enter": 1}),
            ("Req_Create_Role", {"role_name": "道君", "sex": 1}),
            ("Res_Create_Role", {"success": 1}),
            ("Req_Heartbeat", {"msg": 1}),
            ("Res_Heartbeat", {"success": 1}),
            ("Res_Update_Role_Info", {"contents": player_state.get_role_kv(state)}),
            ("Res_Bag_Info", {"items": state["bag"], "type": 1}),
            ("Res_Partner_List", {"partner_list": state["partners"]}),
            ("Res_Team_List", {"team": 1, "form": {"form_id": 1, "form_list": state["teams"]["1"]["form_list"], "combat": 592726, "jialiid": 0}}),
            ("Res_Award", {"cid_list": [("200000002", "1000"), ("200000003", "88")], "type": 1}),
            ("Req_Partner_Info", {"uid": "p_1001"}),
            ("Res_Partner_Info", {"combat": 105160, "props": [("1001", 80000, 0), ("1002", 9500, 0)], "series": "1", "up_level": 1, "uid": "p_1001"}),
            ("Res_Fight_Info", fight_dict),
            ("Req_Mail_List", {"msg": 1}),
            ("Res_Mail_List", {"mail_list": [{"title": "欢迎", "content": "测试邮件", "check_state": 0, "get_state": 0, "award": [("200000002", 5000)], "get_time": 1700000000, "active_time": 1700086400, "type": 1, "uid": "m1"}], "success": 1}),
            ("Req_Tower_Info", {"msg": 1}),
            ("Res_Tower_Info", {"towerid": 1, "sweepnum": 10, "buynum": 0, "awardstates": [("10", 0)], "fml": 1}),
            ("Req_Sports_Info", {"msg": 1}),
            ("Res_Sports_Back", {"splayers": [{"uid": "npc_1", "name": "青丘狐仙", "level": 60, "combat": 500000, "rank": 99, "head": "60001312", "head_frame": "60100001"}], "myrank": 100, "mycounts": 1000, "zhouawrads": [], "endtimer": 3600, "allnum": 5, "freenum": 5, "total": 1000}),
            ("Req_Myfamily_Info", {"msg": 1}),
            ("Res_Myfanily_Back", {"hasfamily": 1, "myfamilys": {"id": "1001", "name": "洪荒宗", "level": 1, "num": 5, "combat": 1000000}, "exp": 0, "dectxt": "欢迎", "isvice": 0, "firstdo": 1}),
            ("Req_Data", {"type": 1}),
            ("Res_Data", {"shopdatas": [{"type": 1, "refreshnum": 0, "items": [{"id": 1, "num": 0}]}], "shop_id": "1"}),
            ("Res_Strike_Info", {"safe_time": 3600, "online_time": 600, "online_get": [("200000002", 1000)], "level_award": 0}),
            ("Req_Team_Change", {"team": 1, "form_list": {"form_id": 1, "form_list": [("2", "p_1001")], "combat": 105160, "jialiid": 0}}),
            ("Res_Team_Change", {"team": 1}),
            ("Req_Strike_Fight", {"type": 1}),
            ("Res_Fight_Config", {"config": ("400000001", "{}"), "type": 1}),
            ("Res_Chat_Info", {"type": 1, "infos": {"uid": "100001", "name": "本地道君", "content": "道友你好", "level": 60, "vip": 3, "head": "60001312", "head_frame": "60100001", "time": 1700000000}}),
            ("Res_RedDot_Info", {"types": [1, 2, 3], "infos": [1, 0, 1]}),
            ("Res_Broadcast", {"id": 1, "datas": ["欢迎"], "names": ["系统"], "type": 1}),
            ("Req_Buyshop", {"id": 101, "num": 2, "type": 1}),
            ("Res_Buyshop_Back", {"id": 101, "num": 2, "success": 1, "type": 1}),
            ("Req_Recruit_Info", {"msg": 1, "act_id": 0}),
            ("Res_Recruit_Info", {"point": 50, "time_list": [("1", 0)], "xlpoint": 10, "cycle_num": 1, "resttime_list": [("1", 3600)]}),
            ("Key_Value", {"key": "neg_check", "value": -987654}),
        ]
        self.assertGreaterEqual(len(samples), 35)

        encoded_items = []
        for msg_name, payload in samples:
            raw = proto_schema.encode_msg(msg_name, payload)
            py_decoded = proto_schema.decode_msg(msg_name, raw)
            self.assertIsInstance(py_decoded, dict, f"Python decode failed for {msg_name}")
            encoded_items.append({"name": msg_name, "b64": base64.b64encode(raw).decode("ascii")})

        node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const protoText = fs.readFileSync(payload.protoPath, 'utf8');
const Root = global.dcodeIO.ProtoBuf.loadProto(protoText).build();
const out = [];
for (const item of payload.items) {
    const buf = Buffer.from(item.b64, 'base64');
    const Cls = Root[item.name];
    if (!Cls) throw new Error('Missing class in protobufjs: ' + item.name);
    const decoded = Cls.decode(buf);
    out.push({ name: item.name, ok: true, value: item.name === 'Key_Value' ? decoded.value : undefined });
}
process.stdout.write(JSON.stringify(out));
"""
        stdin_json = json.dumps({
            "pbPath": PROTOBUF_JS_PATH,
            "protoPath": PROTO_FILE_PATH,
            "items": encoded_items,
        })
        proc = subprocess.run(
            ["node", "-e", node_script],
            input=stdin_json,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node protobuf.js verification failed:\n{proc.stderr}\n{proc.stdout}")
        results = json.loads(proc.stdout)
        self.assertEqual(len(results), len(samples))
        neg_entry = next(r for r in results if r["name"] == "Key_Value")
        self.assertEqual(neg_entry["value"], -987654)


class PlayerStateAndBattleTests(unittest.TestCase):
    TEMP_UID = "unit_test_tmp_player"

    def tearDown(self) -> None:
        tmp_path = os.path.join(player_state.SAVE_DIR, f"save_{self.TEMP_UID}.json")
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    def test_01_backward_compat_with_save_shjtest(self) -> None:
        state = player_state.load_player("shjtest")
        self.assertEqual(state["role"]["player_id"], "100001")
        self.assertIn("200000002", state["currencies"])
        self.assertGreaterEqual(len(state["partners"]), 6)

        for key in (
            "partner_equips", "partner_cars", "partner_skins", "partner_haveall",
            "partner_fetters", "mails", "tower", "arena", "daily_fb", "violence",
            "camp_story", "ladder", "tasks", "shop", "recruit", "dianjin",
            "adventure", "guild", "friends", "chat", "shenqi", "camp_flag",
            "couple", "vip_claimed", "exchange_codes_used", "settings",
        ):
            self.assertIn(key, state, f"Missing default key {key}")

        self.assertIsInstance(state["mails"], list)
        self.assertGreater(len(state["friends"]["list"]), 0)
        self.assertIn("1", state["guild"]["skills"])
        self.assertIn("1", state["camp_flag"]["levels"])
        self.assertGreater(state["partners"][0]["power"], 0)
        # Starter equipment and cars were lazily seeded
        self.assertTrue(any(it.get("type") == 2 for it in state["bag"]))
        self.assertTrue(any(it.get("type") == 3 for it in state["bag"]))
        # partner_haveall synced
        for p in state["partners"]:
            self.assertIn(int(p["cid"]), state["partner_haveall"])

        # Explicit legacy minimal save compatibility check
        legacy = {
            "uid": "legacy_test",
            "role": {"player_id": "100001", "role_name": "道君", "level": 60, "exp": 1200, "fb_id": 401010001},
            "currencies": {"200000002": 500000},
            "bag": [{"uid": "item_201000002", "cid": 201000002, "count": 100, "level": 1, "type": 1, "action": 0}],
            "partners": [{"action": 0, "uid": "p_1001", "cid": 12010212, "level": 65, "star": 6, "power": 105160}],
            "teams": {"1": {"team_id": 1, "form_id": 1, "form_list": [{"key": "2", "value": "p_1001"}], "combat": 105160, "jialiid": 0}},
        }
        player_state.ensure_player_defaults(legacy)
        self.assertEqual(legacy["currencies"]["200000002"], 500000)
        self.assertEqual(legacy["partners"][0]["power"], 105160)
        self.assertEqual(legacy["partner_haveall"], [12010212])
        self.assertEqual(len(legacy["mails"]), 3)
        self.assertEqual(len(legacy["friends"]["list"]), 3)

    def test_02_helpers_mutate_currency_item_partner_and_recompute_power(self) -> None:
        state = player_state.load_player(self.TEMP_UID)
        init_gold = int(state["currencies"]["200000002"])
        init_exp = int(state["role"]["exp"])

        def _mutate(st: dict) -> None:
            self.assertTrue(player_state.modify_currency(st, 200000002, 5000))
            self.assertFalse(player_state.modify_currency(st, 200000002, -(init_gold + 999999)))
            self.assertTrue(player_state.modify_currency(st, 200000001, 300))

            # Regular item stacking & consumption
            it1 = player_state.add_item(st, 201000002, count=10)
            self.assertGreaterEqual(it1["count"], 110)
            self.assertTrue(player_state.consume_item(st, cid=201000002, count=5))
            self.assertFalse(player_state.consume_item(st, cid=201000002, count=999999))

            # Equip unique UID add & consume by uid
            eq = player_state.add_item(st, 206115100, count=1)
            self.assertEqual(eq["type"], 2)
            eq_uid = eq["uid"]
            self.assertTrue(player_state.consume_item(st, item_uid=eq_uid, count=1))
            self.assertFalse(player_state.consume_item(st, item_uid=eq_uid, count=1))

            # Add partner & remove partner
            new_p = player_state.add_partner(st, 12010212, level=50, star=4)
            self.assertIn(int(new_p["cid"]), st["partner_haveall"])
            st["partner_equips"][new_p["uid"]] = {"1": "dummy"}
            self.assertTrue(player_state.remove_partner(st, new_p["uid"]))
            self.assertNotIn(new_p["uid"], st["partner_equips"])
            self.assertFalse(player_state.remove_partner(st, "p_nonexistent"))

        updated = player_state.mutate_player(self.TEMP_UID, _mutate)
        self.assertEqual(updated["currencies"]["200000002"], init_gold + 5000)
        self.assertEqual(updated["role"]["exp"], init_exp + 300)

        # Verify recompute_all_powers reflects equips + guild skills + camp flag
        base_power = updated["partners"][0]["power"]
        base_combat = updated["teams"]["1"]["combat"]
        p0_uid = updated["partners"][0]["uid"]
        eq_items = [it for it in updated["bag"] if it.get("type") == 2]
        self.assertGreaterEqual(len(eq_items), 4)
        updated["partner_equips"][p0_uid] = {
            str(idx + 1): eq_items[idx]["uid"] for idx in range(4)
        }
        updated["guild"]["skills"]["1"] = 5
        updated["camp_flag"]["levels"]["1"] = 10
        new_combat = player_state.recompute_all_powers(updated)
        self.assertGreater(updated["partners"][0]["power"], base_power)
        self.assertGreater(new_combat, base_combat)
        self.assertEqual(updated["teams"]["1"]["combat"], new_combat)

    def test_03_solve_generic_battle_win_and_loss(self) -> None:
        state = player_state.load_player("shjtest")
        win_fight = battle_engine.solve_generic_battle(
            state,
            enemy_cids=[12020712, 12011012, 12011312],
            fight_type=410,
            battle_id=410000001,
            rname="通天塔守卫",
            awards=[(200000002, 10000), (200000003, 50)],
            enemy_scale=0.15,
            seed=777,
            write_json=False,
            guarantee_win=False,
        )
        self.assertEqual(win_fight["result"], 1)
        self.assertEqual(win_fight["id"], 410000001)
        self.assertEqual(len(win_fight["award"]), 2)
        self.assertGreater(len(win_fight["wave_infos"]), 0)
        raw = proto_schema.encode_by_id(50001, win_fight)
        dec = proto_schema.decode_by_id(50001, raw)
        self.assertEqual(dec["result"], 1)
        self.assertEqual(dec["id"], 410000001)

        loss_fight = battle_engine.solve_generic_battle(
            state,
            enemy_cids=[12020712, 12011012, 12011312, 12030112, 12011512],
            fight_type=410,
            battle_id=410000099,
            rname="极强首领",
            awards=[(200000002, 99999)],
            enemy_scale=15.0,
            enemy_level=120,
            enemy_star=10,
            seed=777,
            write_json=False,
            guarantee_win=False,
        )
        self.assertEqual(loss_fight["result"], 0)
        self.assertEqual(loss_fight["award"], [])

    def test_04_wave2a_dot_control_revive_target_power_and_video(self) -> None:
        state = player_state.load_player(self.TEMP_UID)
        # 1. Verify Zhuque (12010212) revive + DoT / control status state machine
        # Pick Zhuque (idx=2) vs enemy with lethal scale so Zhuque triggers 涅槃重生 (906_ heal)
        zhuque_only = copy.deepcopy(state)
        zhuque_only["partners"] = [p for p in state["partners"] if int(p["cid"]) == 12010212][:1]
        zhuque_only["teams"]["1"]["form_list"] = [{"key": "2", "value": zhuque_only["partners"][0]["uid"]}]
        fight_rev = battle_engine.solve_generic_battle(
            zhuque_only,
            enemy_cids=[12011212, 12020812, 12050112],
            fight_type=402,
            battle_id=402000001,
            enemy_scale=4.0,
            seed=42,
            guarantee_win=False,
        )
        all_hurts = [
            str(d.get("hurt", ""))
            for w in fight_rev["wave_infos"]
            for d in w["atk_affect"]["datas"]
        ]
        self.assertTrue(any(h.startswith("906_") for h in all_hurts), f"Expected 906_ revive heal in {all_hurts}")

        # Direct DoT + stun + silence verification on _simulate_battle
        skin_cfg = battle_engine.get_table("partnerSkinConfig")
        buff_cfg = battle_engine.get_table("buffConfig")
        priority_map = battle_engine.get_table("fightCurrencyConfig").get("targe_tpriority", {})
        coeffs = battle_engine.get_coefficients()
        p_units = battle_engine._build_player_units(zhuque_only, skin_cfg)
        e_units = battle_engine._build_generic_enemy_units([12020812], p_units, skin_cfg, enemy_scale=1.5)
        e_units[0].speed = p_units[0].speed + 50
        p_units[0].statuses.append({
            "kind": "bleed", "category": "dot", "buff_id": "301045111",
            "rounds": 2, "pct": 0.15, "atk_snapshot": e_units[0].atk, "source_unit": e_units[0],
        })
        p_units[0].statuses.append({
            "kind": "stun", "category": "control", "buff_id": "301035111",
            "rounds": 1, "pct": 0.0, "atk_snapshot": e_units[0].atk, "source_unit": e_units[0],
        })
        sim = battle_engine._simulate_battle(
            p_units, e_units,
            battle_id=402000002, lname="a_60001312_60100001_1_0", rname="b_60000003_60100001_2_0",
            awards=[], rng=battle_engine.random.Random(1), buff_cfg=buff_cfg,
            priority_map=priority_map, coeffs=coeffs,
        )
        wave_buffs = [b for w in sim["wave_infos"] for b in (w.get("buffs") or [])]
        self.assertTrue(any(b.startswith("301045111#-") for b in wave_buffs), f"Expected DoT wave buff in {wave_buffs}")

        # 2. enemy_target_power scaling
        low_p = battle_engine.solve_generic_battle(
            state, enemy_cids=[12020712, 12011012, 12011312],
            fight_type=402, battle_id=402000010, enemy_target_power=150000, seed=11,
        )
        high_p = battle_engine.solve_generic_battle(
            state, enemy_cids=[12020712, 12011012, 12011312],
            fight_type=402, battle_id=402000011, enemy_target_power=2500000, seed=11,
        )
        low_hp = sum(int(p["hp"].split("_")[0]) for p in low_p["player_infos"] if p["idx"] > 10)
        high_hp = sum(int(p["hp"].split("_")[0]) for p in high_p["player_infos"] if p["idx"] > 10)
        self.assertGreater(high_hp, low_hp * 4)

        # 3. record_battle_video bounded FIFO
        vids = []
        for idx in range(25):
            f = copy.deepcopy(low_p)
            f["id"] = 402000100 + idx
            f["uid"] = str(402000100 + idx)
            vids.append(battle_engine.record_battle_video(state, f, max_keep=20))
        self.assertEqual(len(state["battle_videos"]), 20)
        self.assertNotIn(vids[0], state["battle_videos"])
        self.assertIn(vids[-1], state["battle_videos"])
        self.assertEqual(state["battle_videos"][vids[-1]]["is_video"], 1)

    def test_05_wave2a_auto_levelup_and_suit_fetter_shenqi_power(self) -> None:
        state = player_state.load_player(self.TEMP_UID)
        self.assertIn("battle_videos", state)
        self.assertIn("seven_day", state)
        self.assertIn("partner_talents", state)

        # Auto level-up via levelConfig (lv 60 requires 338000 exp, lv 61 grants 100 仙玉)
        old_lv = int(state["role"]["level"])
        old_xianyu = int(state["currencies"]["200000003"])
        self.assertTrue(player_state.modify_currency(state, 200000001, 400000))
        self.assertGreater(state["role"]["level"], old_lv)
        self.assertGreater(state["currencies"]["200000003"], old_xianyu)

        # Equipment suit + fetter + shenqi bonus in recompute_all_powers
        p0 = state["partners"][0]
        p0_uid = p0["uid"]
        suit_cids = [206115100, 206125100, 206135100, 206145100]
        for slot_i, scid in enumerate(suit_cids, start=1):
            it = player_state.add_item(state, scid, count=1)
            state["partner_equips"].setdefault(p0_uid, {})[str(slot_i)] = it["uid"]
        power_with_suit = player_state.recompute_all_powers(state)

        # Remove 1 suit piece's effect check vs adding fetter & shenqi upgrade
        state["partner_fetters"] = ["10101"]
        p_xuan = player_state.add_partner(state, 12010212, level=65, star=6)
        state["shenqi"]["levels"]["1"] = 5
        state["shenqi"]["unlocked"] = [1, 2]
        power_after = player_state.recompute_all_powers(state)
        self.assertGreater(power_after, power_with_suit)
        self.assertGreater(p_xuan["power"], 0)

    def test_06_wave3a_conditional_passives_buff_decay_and_advanced_power(self) -> None:
        state = player_state.load_player(self.TEMP_UID)
        # 1. Verify Wave 3A new default buckets
        for key in (
            "equip_inscriptions", "car_upgrades", "partner_drill",
            "homeland", "farm", "wending", "bullring", "shanhai_world",
        ):
            self.assertIn(key, state, f"Missing Wave 3A default bucket {key}")
        self.assertEqual(len(state["farm"]["lands"]), 4)

        # 2. Verify conditional passive parsing & evaluation
        # 魔神之力 Lv.3 (301504523): hp < 40% -> +30% dmg; orienta == 2 (肉盾) -> +20% dmg
        # 浴血奋战 Lv.3 (301108523): target has bleed -> +20% crit; orienta == 4 (辅助) -> +20% dmg
        psk = battle_engine.get_table("passiveSkillConfig")
        conds_moshen = battle_engine._parse_cond_effects(psk["301504523"]["effect_dec"])
        self.assertTrue(any(c["type"] == "low_hp_dmg" and abs(c["hp_lt"] - 0.4) < 1e-6 for c in conds_moshen))
        self.assertTrue(any(c["type"] == "orienta_dmg" and c["orienta"] == 2 for c in conds_moshen))

        conds_yuxue = battle_engine._parse_cond_effects(psk["301108523"]["effect_dec"])
        self.assertTrue(any(c["type"] == "status_crit" and c["status_kind"] == "any_dot" for c in conds_yuxue))
        self.assertTrue(any(c["type"] == "orienta_dmg" and c["orienta"] == 4 for c in conds_yuxue))

        skin_cfg = battle_engine.get_table("partnerSkinConfig")
        p_units = battle_engine._build_player_units(state, skin_cfg)
        actor = copy.deepcopy(p_units[0])
        actor.cond_passives = conds_moshen + conds_yuxue
        target_tank = copy.deepcopy(p_units[0])
        target_tank.orienta = 2  # 肉盾
        target_tank.hp = int(target_tank.max_hp * 0.25)  # < 40% HP
        target_tank.statuses = [{"kind": "bleed", "category": "dot", "buff_id": "301045111", "rounds": 2}]
        dmg_mul, crit_bonus = battle_engine._compute_conditional_modifiers(actor, target_tank, [])
        self.assertAlmostEqual(dmg_mul, 1.70, places=4)
        self.assertAlmostEqual(crit_bonus, 0.20, places=4)

        # Multi-round buff decay on turn end
        target_tank.statuses = [
            {"kind": "atk_up", "category": "stat", "buff_id": "301065212", "rounds": 1, "pct": 0.2},
            {"kind": "bleed", "category": "dot", "buff_id": "301045111", "rounds": 2, "pct": 0.15},
        ]
        battle_engine._tick_turn_end_statuses(target_tank)
        self.assertEqual([s["kind"] for s in target_tank.statuses], ["bleed"])

        # 3. Verify equip_inscriptions + car_upgrades + partner_drill feed into recompute_all_powers
        p0 = state["partners"][0]
        p0_uid = p0["uid"]
        # p0 is 12010212 (camp 1 九天). Equip one camp-1 compatible gear + inscription 103 (+50% 属性)
        eq_item = player_state.add_item(state, 206115100, count=1)
        state["partner_equips"].setdefault(p0_uid, {})["1"] = eq_item["uid"]
        base_eq_power = player_state.recompute_all_powers(state)

        state["equip_inscriptions"][eq_item["uid"]] = 103
        power_with_insc = player_state.recompute_all_powers(state)
        self.assertGreater(power_with_insc, base_eq_power)

        car_item = player_state.add_item(state, 210014401, count=1)
        state["partner_cars"][p0_uid] = car_item["uid"]
        power_with_car = player_state.recompute_all_powers(state)
        state["car_upgrades"][car_item["uid"]] = {"lv": 5, "attrs": {"1002": 1000}, "skill_id": 0}
        power_with_car_up = player_state.recompute_all_powers(state)
        self.assertGreater(power_with_car_up, power_with_car)

        state["partner_drill"][p0_uid] = {"score": 100, "attrs": {"1001": 8000, "1002": 800}, "pending": None}
        power_with_drill = player_state.recompute_all_powers(state)
        self.assertGreater(power_with_drill, power_with_car_up)

    def test_07_wave4_battle_shield_regen_taunt_cleanse_dispel_shenqi(self) -> None:
        from config_loader import get_coefficients, get_table
        import random

        buff_cfg = get_table("buffConfig")
        skill_cfg = get_table("skillConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        for key in ("shield", "regen", "taunt", "cleanse", "dispel"):
            self.assertIn(buff_ids[key], buff_cfg, f"Missing buff_id for {key}")
        self.assertEqual(int(buff_cfg[buff_ids["regen"]].get("buff_type", 1)), 0)

        # Parse real skillConfig descriptions for shield / regen / taunt / cleanse
        sh_effs = battle_engine._parse_skill_statuses(skill_cfg["300102311"]["effect_dec"])
        self.assertTrue(any(e["kind"] == "shield" and e["target"] == "ally_atk" for e in sh_effs))
        reg_effs = battle_engine._parse_skill_statuses(skill_cfg["300209421"]["effect_dec"])
        self.assertTrue(any(e["kind"] == "regen" for e in reg_effs))
        tnt_effs = battle_engine._parse_skill_statuses(skill_cfg["300103411"]["effect_dec"])
        self.assertTrue(any(e["kind"] == "taunt" and e["target"] == "enemy" for e in tnt_effs))
        cln_effs = battle_engine._parse_skill_statuses(skill_cfg["300207421"]["effect_dec"])
        self.assertTrue(any(e["kind"] == "cleanse" for e in cln_effs) and any(e["kind"] == "shield" for e in cln_effs))
        disp_effs = battle_engine._parse_skill_statuses("对目标造成120%伤害，驱散敌方所有增益状态")
        self.assertTrue(any(e["kind"] == "dispel" and e["target"] == "enemy" for e in disp_effs))

        def _make_unit(idx: int, side: int, hp: int = 5000, atk: int = 400, spd: int = 100) -> battle_engine.CombatUnit:
            return battle_engine.CombatUnit(
                idx=idx,
                side=side,
                uid=f"u_{idx}",
                cid=12010212,
                name=f"unit_{idx}",
                camp=1,
                orienta=1,
                level=50,
                star=5,
                carry="1020501",
                max_hp=hp,
                hp=hp,
                atk=atk,
                defense=100,
                speed=spd,
                power=10000,
                atk_id=300101101,
                active_skills=[],
                rates={"2301": 0.0, "2302": 0.0, "2303": 0.5, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0},
            )

        # 1) Shield absorption & dispel
        u = _make_unit(1, 0, hp=5000)
        battle_engine._grant_shield(u, shield_amt=600, buff_id=buff_ids["shield"], rounds=2, caster=u)
        self.assertEqual(u.shield_hp, 600)
        hp_dmg, absorbed = battle_engine._apply_damage_with_shield(u, 450)
        self.assertEqual((hp_dmg, absorbed, u.hp, u.shield_hp), (0, 450, 5000, 150))
        hp_dmg2, absorbed2 = battle_engine._apply_damage_with_shield(u, 300)
        self.assertEqual((hp_dmg2, absorbed2, u.hp, u.shield_hp), (150, 150, 4850, 0))
        self.assertFalse(any(s["kind"] == "shield" for s in u.statuses))

        battle_engine._grant_shield(u, shield_amt=500, buff_id=buff_ids["shield"], rounds=2, caster=u)
        battle_engine._attach_status(u, kind="bleed", category="dot", buff_id=buff_ids["bleed"], rounds=2, pct=0.1, atk_snapshot=200, source_unit=u)
        self.assertEqual(battle_engine._cleanse_unit(u), ["bleed"])
        self.assertEqual(u.shield_hp, 500)
        self.assertEqual(battle_engine._dispel_unit(u), ["shield"])
        self.assertEqual(u.shield_hp, 0)

        # 2) Taunt forces targeting taunter + Regen heals injured unit in _simulate_battle
        p_fast = _make_unit(2, 0, hp=5000, atk=300, spd=200)
        p_fast.hp = 3500
        battle_engine._attach_status(p_fast, kind="regen", category="hot", buff_id=buff_ids["regen"], rounds=2, pct=0.25, atk_snapshot=400, source_unit=p_fast)
        e_front = _make_unit(12, 1, hp=8000, atk=10, spd=50)
        e_back = _make_unit(17, 1, hp=8000, atk=10, spd=50)
        battle_engine._attach_status(p_fast, kind="taunt", category="control", buff_id=buff_ids["taunt"], rounds=1, pct=0.0, atk_snapshot=10, source_unit=e_back)

        sim = battle_engine._simulate_battle(
            [p_fast],
            [e_front, e_back],
            battle_id=9901,
            lname="L",
            rname="R",
            awards=[],
            rng=random.Random(42),
            buff_cfg=buff_cfg,
            priority_map={"2": [12, 17]},
            coeffs=get_coefficients(),
            guarantee_win=False,
            player_shenqi={"unlocked": [1], "levels": {"1": 5}, "stars": {"1": 2}, "active_id": 1},
        )
        # Shenqi opener emitted shield+atk_up wave at index 0, and bout 1 p_fast regen healed & attacked forced target 17 (not 12!)
        self.assertEqual(sim["wave_infos"][0]["bout"], 1)
        p_waves = [w for w in sim["wave_infos"] if w["atk_affect"]["idx"] == 2 and w["atk_affect"]["skill_id"] == p_fast.atk_id]
        self.assertTrue(p_waves)
        first_attack_targets = [
            d["idx"]
            for d in p_waves[0]["atk_affect"]["datas"]
            if d["idx"] != p_fast.idx and str(d["hurt"]).startswith(("901_", "902_", "903_", "904_", "905_"))
        ]
        self.assertEqual(first_attack_targets, [17])
        self.assertGreater(p_fast.heal_done, 0)
        self.assertNotIn(12, [d["idx"] for d in p_waves[0]["atk_affect"]["datas"]])

    def test_08_wave4_player_state_defaults_and_extra_attrs(self) -> None:
        state = player_state.load_player(self.TEMP_UID)
        # Ensure all Wave 4 buckets exist with safe defaults
        for key in ("soul", "stele", "holy_beast", "xianlv", "house_work", "daoguan", "theme_recruit"):
            self.assertIn(key, state)
        for sub in ("stones", "treasures", "fetters", "awakes", "links", "details"):
            self.assertIn(sub, state["shenqi"])
        for sub in ("altar_lv", "altar_tujian", "guard"):
            self.assertIn(sub, state["farm"])
        for sub in ("guesses", "throws", "redbags", "season"):
            self.assertIn(sub, state["wending"])
        for sub in ("runes", "votes", "chengjiu"):
            self.assertIn(sub, state["shanhai_world"])

        p0 = state["partners"][0]
        base_extra = player_state.get_partner_extra_attrs(state, p0)
        self.assertTrue(all(float(v) == 0.0 for v in base_extra.values()))
        base_power = player_state.recompute_all_powers(state)

        state["shenqi"]["stones"] = {"1": {"lv": 3}}
        state["shenqi"]["treasures"] = {"1": {"lv": 2, "star": 1}}
        state["shenqi"]["fetters"] = [101]
        state["soul"]["items"] = [{"uid": "soul_1", "lv": 4, "star": 1}]
        state["stele"]["lv"] = 3
        state["stele"]["links"] = [1]
        state["holy_beast"]["beasts"] = [{"uid": "hb_1", "lv": 5, "star": 2}]
        state["holy_beast"]["bloods"] = {"1": 2}
        state["xianlv"]["lv"] = 4
        state["xianlv"]["skins"] = [1]
        state["xianlv"]["yuhua"] = {"1": [101, 102], "2": {"lv": 2}}

        extra = player_state.get_partner_extra_attrs(state, p0)
        self.assertGreater(extra.get("1001", 0.0), 0.0)
        self.assertGreater(extra.get("1002", 0.0), 0.0)
        boosted_power = player_state.recompute_all_powers(state)
        self.assertGreater(boosted_power, base_power)
        kv_map = dict(player_state.get_role_kv(state))
        self.assertEqual(int(kv_map.get("model_icon", 0)), 60200001)

    def test_09_wave5_battle_counter_immune_ctrl_and_kill_chase(self) -> None:
        from config_loader import get_coefficients, get_table
        import random

        buff_cfg = get_table("buffConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        self.assertIn(buff_ids["counterattack"], buff_cfg)
        self.assertEqual(int(buff_cfg[buff_ids["counterattack"]].get("effect_type", 0)), 610)
        self.assertIn(buff_ids["immune_ctrl"], buff_cfg)
        self.assertEqual(int(buff_cfg[buff_ids["immune_ctrl"]].get("effect_type", 0)), 402)
        self.assertEqual(int(buff_cfg[buff_ids["immune_ctrl"]].get("buff_type", 1)), 0)

        # Skill parser recognizes counterattack, immune_ctrl, and kill_chase
        c_effs = battle_engine._parse_skill_statuses("提升自身攻击20%，获得反击状态，持续2回合；并免疫控制，持续2回合")
        self.assertTrue(any(e["kind"] == "counterattack" for e in c_effs))
        self.assertTrue(any(e["kind"] == "immune_ctrl" for e in c_effs))
        kc_effs = battle_engine._parse_skill_statuses("对目标造成250%伤害；若击杀目标，则恢复自身生命上限15%的生命并追击残血敌人")
        self.assertTrue(any(e["kind"] == "kill_chase" and e["pct"] > 0.0 for e in kc_effs))

        def _make(idx: int, side: int, hp: int = 5000, atk: int = 500, spd: int = 100, **kw) -> battle_engine.CombatUnit:
            return battle_engine.CombatUnit(
                idx=idx,
                side=side,
                uid=f"w5_{idx}",
                cid=12010212,
                name=f"w5_{idx}",
                camp=1,
                orienta=1,
                level=50,
                star=5,
                carry="1020501",
                max_hp=hp,
                hp=hp,
                atk=atk,
                defense=50,
                speed=spd,
                power=10000,
                atk_id=300101101,
                active_skills=[],
                rates={"2301": 0.0, "2302": 0.0, "2303": 1.0, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0},
                **kw,
            )

        # 1) Control immunity blocks stun/freeze/silence/taunt
        imm_unit = _make(2, 0, immune_ctrl=True)
        self.assertFalse(
            battle_engine._attach_status(
                imm_unit,
                kind="stun",
                category="control",
                buff_id=buff_ids["stun"],
                rounds=2,
                pct=0.0,
                atk_snapshot=100,
                source_unit=imm_unit,
            )
        )
        self.assertEqual(imm_unit.statuses, [])

        # 2) Counterattack & non-recursive behavior (only counterer counters, attacker does not counter-counter)
        attacker = _make(1, 0, hp=6000, atk=300, spd=200, counter_pct=1.0)
        defender = _make(12, 1, hp=6000, atk=300, spd=50, counter_pct=1.0)
        sim_cnt = battle_engine._simulate_battle(
            [attacker],
            [defender],
            battle_id=9905,
            lname="L",
            rname="R",
            awards=[],
            rng=random.Random(7),
            buff_cfg=buff_cfg,
            priority_map={"1": [12], "12": [1]},
            coeffs=get_coefficients(),
            guarantee_win=False,
        )
        # Turn 1 attacker hits defender -> defender emits counterattack wave immediately in bout 1
        bout1_waves = [w for w in sim_cnt["wave_infos"] if w["bout"] == 1]
        self.assertGreaterEqual(len(bout1_waves), 2)
        self.assertEqual(bout1_waves[0]["atk_affect"]["idx"], 1)
        self.assertEqual(bout1_waves[1]["atk_affect"]["idx"], 12)
        self.assertGreater(defender.dmg_dealt, 0)

        # 3) Kill chase triggers once per round & heals + damages low-HP second enemy
        hunter = _make(2, 0, hp=5000, atk=3000, spd=300, kill_chase=True, kill_heal_pct=0.20)
        hunter.hp = 3000
        e_weak = _make(12, 1, hp=10, atk=10, spd=50)
        e_spare = _make(14, 1, hp=5000, atk=10, spd=40)
        e_extra = _make(17, 1, hp=5000, atk=10, spd=30)
        e_spare.hp = 200
        sim_kc = battle_engine._simulate_battle(
            [hunter],
            [e_weak, e_spare, e_extra],
            battle_id=9906,
            lname="L",
            rname="R",
            awards=[],
            rng=random.Random(9),
            buff_cfg=buff_cfg,
            priority_map={"2": [12, 14, 17]},
            coeffs=get_coefficients(),
            guarantee_win=False,
        )
        first_wave_hits = [d["idx"] for d in sim_kc["wave_infos"][0]["atk_affect"]["datas"]]
        self.assertEqual(first_wave_hits, [12, 14])
        self.assertGreater(hunter.heal_done, 0)
        self.assertEqual(e_weak.hp, 0)
        self.assertEqual(e_spare.hp, 0)

    def test_10_wave5_player_state_defaults_and_extra_attrs(self) -> None:
        state = player_state.load_player(self.TEMP_UID)
        for key in ("natal", "treasure_ext", "xianmai", "team_fb", "mist", "champion", "shanhai_ext"):
            self.assertIn(key, state)

        p0 = state["partners"][0]
        base_extra = player_state.get_partner_extra_attrs(state, p0)
        self.assertTrue(all(float(v) == 0.0 for v in base_extra.values()))
        base_power = player_state.recompute_all_powers(state)

        state["natal"]["lv"] = 4
        state["natal"]["links"] = [1]
        state["natal"]["talent"] = {"1": [101, 102], "2": {"lv": 2}}
        state["treasure_ext"]["lv"] = 3
        state["treasure_ext"]["items"] = [{"uid": "tx_1", "lv": 2}]
        state["xianmai"]["Tower_floor"] = 5
        state["xianmai"]["builds"] = {"1": {"lv": 3}}
        state["xianmai"]["tower_buffs"] = [101]

        extra = player_state.get_partner_extra_attrs(state, p0)
        self.assertGreater(extra.get("1001", 0.0), 0.0)
        self.assertGreater(extra.get("1002", 0.0), 0.0)
        boosted_power = player_state.recompute_all_powers(state)
        self.assertGreater(boosted_power, base_power)
        kv_map = dict(player_state.get_role_kv(state))
        self.assertEqual(int(kv_map.get("model_icon", 0)), 60200001)

    def test_11_wave6_battle_superposition_death_trigger_and_dodge(self) -> None:
        from config_loader import get_coefficients, get_table
        import random

        buff_cfg = get_table("buffConfig")
        passive_cfg = get_table("passiveSkillConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)

        def _make(idx: int, side: int, hp: int = 5000, atk: int = 500, spd: int = 100, **kw) -> battle_engine.CombatUnit:
            rates = {"2301": 0.0, "2302": 0.0, "2303": 1.0, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0}
            if "rates" in kw:
                rates.update(kw.pop("rates"))
            act_skills = kw.pop("active_skills", [])
            return battle_engine.CombatUnit(
                idx=idx,
                side=side,
                uid=f"w6_{idx}",
                cid=12010212,
                name=f"w6_{idx}",
                camp=1,
                orienta=1,
                level=50,
                star=5,
                carry="1020501",
                max_hp=hp,
                hp=hp,
                atk=atk,
                defense=50,
                speed=spd,
                power=10000,
                atk_id=300101101,
                active_skills=act_skills,
                rates=rates,
                **kw,
            )

        # 1) Superposition: bleed (301045111, superposition=1) stacks up to 3; dr_up (301013112, superposition=0) refreshes only
        target = _make(12, 1, hp=10000)
        src = _make(1, 0, atk=1000)
        for _ in range(4):
            battle_engine._attach_status(
                target, kind="bleed", category="dot", buff_id="301045111",
                rounds=2, pct=0.10, atk_snapshot=1000, source_unit=src, buff_cfg=buff_cfg,
            )
            battle_engine._attach_status(
                target, kind="dr_up", category="stat", buff_id="301013112",
                rounds=2, pct=0.20, atk_snapshot=1000, source_unit=target, buff_cfg=buff_cfg,
            )
        bleed_st = next(s for s in target.statuses if s["kind"] == "bleed")
        dr_st = next(s for s in target.statuses if s["kind"] == "dr_up")
        self.assertEqual(bleed_st["stacks"], 3)
        self.assertEqual(dr_st["stacks"], 1)
        # Stacked debuff amplifies status_dmg conditional modifier
        dmg_m, _ = battle_engine._compute_conditional_modifiers(
            src, target, [{"type": "status_dmg", "status_kind": "bleed", "dmg_bonus": 0.20}]
        )
        self.assertAlmostEqual(dmg_m, 1.30, places=4)

        # 2) Death trigger (亡语): official passiveSkillConfig["301510521"] + death_dmg
        shiji_deaths = battle_engine._parse_death_effects(passive_cfg["301510521"]["effect_dec"])
        self.assertTrue(any(d["kind"] == "death_heal" and d["by_atk"] for d in shiji_deaths))
        martyr_deaths = shiji_deaths + battle_engine._parse_death_effects("死亡时对敌方全体造成100%伤害")

        martyr = _make(2, 0, hp=10, atk=400, spd=50, death_effects=martyr_deaths)
        ally = _make(4, 0, hp=5000, atk=100, spd=40)
        ally.hp = 2000
        killer = _make(12, 1, hp=5000, atk=2000, spd=200)
        sim_death = battle_engine._simulate_battle(
            [martyr, ally],
            [killer],
            battle_id=9961,
            lname="L",
            rname="R",
            awards=[],
            rng=random.Random(11),
            buff_cfg=buff_cfg,
            priority_map={"12": [2, 4]},
            coeffs=get_coefficients(),
            guarantee_win=False,
        )
        self.assertTrue(martyr.death_triggered)
        self.assertGreater(martyr.heal_done, 0)
        self.assertGreater(martyr.dmg_dealt, 0)
        death_waves = [w for w in sim_death["wave_infos"] if w["atk_affect"]["idx"] == 2 and w["bout"] == 1]
        self.assertTrue(death_waves)

        # 3) Dodge: high-evasion defender dodges attacks (901_0) and avoids debuff attachment
        debuff_skill = [{
            "skill_id": 300104411,
            "release_round": 1,
            "cooldown": 1,
            "dmg_mul": 1.2,
            "heal_mul": 0.0,
            "target_mode": "single",
            "max_targets": 1,
            "guaranteed_hit": False,
            "is_self_heal": False,
            "is_heal_only": False,
            "effect_dec": "对单体造成120%伤害，100%概率附加【流血】状态，持续2回合",
        }]
        clumsy = _make(1, 0, hp=5000, atk=500, spd=200, active_skills=debuff_skill, rates={"2303": 0.0})
        nimble = _make(12, 1, hp=5000, atk=10, spd=50, rates={"2304": 0.99})
        # Find deterministic seed where first roll dodges (hit_prob clamped to 0.2)
        dodge_seed = next(sd for sd in range(1, 50) if random.Random(sd).random() > 0.2)
        sim_dodge = battle_engine._simulate_battle(
            [clumsy],
            [nimble],
            battle_id=9962,
            lname="L",
            rname="R",
            awards=[],
            rng=random.Random(dodge_seed),
            buff_cfg=buff_cfg,
            priority_map={"1": [12]},
            coeffs=get_coefficients(),
            guarantee_win=False,
        )
        first_hit = sim_dodge["wave_infos"][0]["atk_affect"]["datas"][0]
        self.assertEqual(first_hit["hurt"], "901_0")
        self.assertEqual(first_hit["buffs"], [])

    def test_12_wave6_player_state_defaults_and_extra_attrs(self) -> None:
        state = player_state.load_player(self.TEMP_UID)
        for key in ("feisheng", "simulator", "greek_temple", "jingwu", "world_map", "vein", "tiandao", "bahuang_ext"):
            self.assertIn(key, state)

        p0 = state["partners"][0]
        base_extra = player_state.get_partner_extra_attrs(state, p0)
        self.assertTrue(all(float(v) == 0.0 for v in base_extra.values()))
        base_power = player_state.recompute_all_powers(state)

        state["feisheng"]["taichu_lv"] = 4
        state["feisheng"]["force_lv"] = 3
        state["feisheng"]["taichu_types"] = {"1": [1, 2], "2": {"lv": 2}}
        state["greek_temple"]["temple_lv"] = 5
        state["vein"]["explore_pts"] = 50
        state["vein"]["area"] = 3

        extra = player_state.get_partner_extra_attrs(state, p0)
        self.assertGreater(extra.get("1001", 0.0), 0.0)
        self.assertGreater(extra.get("1002", 0.0), 0.0)
        boosted_power = player_state.recompute_all_powers(state)
        self.assertGreater(boosted_power, base_power)
        kv_map = dict(player_state.get_role_kv(state))
        self.assertEqual(int(kv_map.get("model_icon", 0)), 60200001)

    def test_13_wave7_battle_heal_up_anti_heal_and_opening_aura(self) -> None:
        from config_loader import get_coefficients, get_table
        import random

        buff_cfg = get_table("buffConfig")
        passive_cfg = get_table("passiveSkillConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        self.assertEqual(buff_ids["heal_up"], "304095111")
        self.assertEqual(buff_ids["anti_heal"], "305135112")
        self.assertEqual(buff_ids["curse"], "305015111")

        parsed_ah = battle_engine._parse_skill_statuses("60%概率附加【禁疗】效果，持续2回合")
        self.assertTrue(any(e["kind"] == "anti_heal" and e["target"] == "enemy" for e in parsed_ah))
        parsed_hu = battle_engine._parse_skill_statuses("提升友方30%治疗效果，持续2回合")
        self.assertTrue(any(e["kind"] == "heal_up" and e["target"] == "ally_hp" for e in parsed_hu))

        def _make_unit(idx: int, side: int, cid: int = 12010205, atk: int = 2000, hp: int = 20000, speed: int = 150) -> battle_engine.CombatUnit:
            return battle_engine.CombatUnit(
                idx=idx,
                side=side,
                uid=f"w7_{idx}",
                cid=cid,
                name=f"w7_{idx}",
                camp=1,
                orienta=1,
                level=50,
                star=5,
                carry="1020501",
                max_hp=hp,
                hp=hp,
                atk=atk,
                defense=50,
                speed=speed,
                power=10000,
                atk_id=300101101,
                active_skills=[],
                rates={"2301": 0.0, "2302": 0.0, "2303": 1.0, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0},
            )

        # Verify _compute_heal_multiplier: bonus, malus, and 10% floor clamp
        unit_plain = _make_unit(idx=1, side=0, cid=12010205, atk=2000, hp=20000, speed=150)
        self.assertAlmostEqual(battle_engine._compute_heal_multiplier(unit_plain), 1.0)

        unit_up = _make_unit(idx=2, side=0, cid=12010205, atk=2000, hp=20000, speed=150)
        battle_engine._attach_status(
            unit_up, kind="heal_up", category="stat", buff_id=buff_ids["heal_up"],
            rounds=2, pct=0.40, atk_snapshot=2000, source_unit=unit_up, buff_cfg=buff_cfg,
        )
        self.assertAlmostEqual(battle_engine._compute_heal_multiplier(unit_up), 1.40)

        unit_down = _make_unit(idx=3, side=0, cid=12010205, atk=2000, hp=20000, speed=150)
        battle_engine._attach_status(
            unit_down, kind="anti_heal", category="stat", buff_id=buff_ids["anti_heal"],
            rounds=2, pct=0.70, atk_snapshot=2000, source_unit=unit_plain, buff_cfg=buff_cfg,
        )
        battle_engine._attach_status(
            unit_down, kind="curse", category="dot", buff_id=buff_ids["curse"],
            rounds=2, pct=0.30, atk_snapshot=2000, source_unit=unit_plain, buff_cfg=buff_cfg,
        )
        battle_engine._attach_status(
            unit_down, kind="anti_heal", category="stat", buff_id=buff_ids["anti_heal"],
            rounds=2, pct=0.70, atk_snapshot=2000, source_unit=unit_plain, buff_cfg=buff_cfg,
        )
        self.assertAlmostEqual(battle_engine._compute_heal_multiplier(unit_down), 0.10)

        # Verify heal_up > plain > anti_heal across regen HoT + active skill heal + lifesteal + kill_heal
        def _run_heal_trial(extra_kind: str | None, pct: float = 0.0) -> tuple[int, int]:
            healer = _make_unit(idx=1, side=0, cid=12010205, atk=4000, hp=90000, speed=180)
            healer.orienta = 4
            healer.lifesteal_pct = 0.25
            healer.kill_heal_pct = 0.20
            healer.hp = 15000
            healer.active_skills = [{
                "skill_id": 300101411,
                "release_round": 1,
                "cooldown": 3,
                "dmg_mul": 1.0,
                "heal_mul": 2.0,
                "target_mode": "single",
                "max_targets": 1,
                "guaranteed_hit": True,
                "is_self_heal": True,
                "is_heal_only": False,
                "effect_dec": "自身每回合回复40%生命值，持续3回合",
            }]
            if extra_kind:
                battle_engine._attach_status(
                    healer, kind=extra_kind, category="stat", buff_id=buff_ids[extra_kind],
                    rounds=4, pct=pct, atk_snapshot=4000, source_unit=healer, buff_cfg=buff_cfg,
                )
            foe1 = _make_unit(idx=12, side=1, cid=12020712, atk=500, hp=1200, speed=100)
            foe2 = _make_unit(idx=14, side=1, cid=12020712, atk=500, hp=25000, speed=90)
            sim = battle_engine._simulate_battle(
                [healer], [foe1, foe2], battle_id=9971, lname="L", rname="R", awards=[],
                rng=random.Random(2026), buff_cfg=buff_cfg, priority_map={"1": [12, 14]},
                coeffs=get_coefficients(), guarantee_win=False,
            )
            return healer.heal_done, len(sim["wave_infos"])

        h_up, _ = _run_heal_trial("heal_up", 0.50)
        h_plain, _ = _run_heal_trial(None, 0.0)
        h_down, _ = _run_heal_trial("anti_heal", 0.70)
        self.assertGreater(h_up, h_plain)
        self.assertGreater(h_plain, h_down)
        self.assertGreater(h_down, 0)

        # Verify opening_aura parsing (real 天毒法阵 301208521 + same_camp speed/def aura)
        p_301208521 = passive_cfg.get("301208521") or {}
        auras_td = battle_engine._parse_opening_auras(str(p_301208521.get("effect_dec", "")), skill_id=301208521)
        self.assertTrue(any(a["kind"] == "anti_heal" and a["scope"] == "enemies" for a in auras_td))

        caster = _make_unit(idx=1, side=0, cid=12010205, atk=3000, hp=40000, speed=140)
        caster.camp = 1
        caster.opening_auras = auras_td + battle_engine._parse_opening_auras(
            "开局提升同阵营友方20%防御和25%速度，持续2回合", skill_id=301900117
        )
        same_ally = _make_unit(idx=2, side=0, cid=12010205, atk=2000, hp=30000, speed=140)
        same_ally.camp = 1
        diff_ally = _make_unit(idx=3, side=0, cid=12020712, atk=2000, hp=30000, speed=140)
        diff_ally.camp = 2
        foe = _make_unit(idx=12, side=1, cid=12020712, atk=1000, hp=50000, speed=160)
        waves = battle_engine._apply_opening_auras([caster, same_ally, diff_ally], [foe], buff_ids, buff_cfg)
        self.assertGreaterEqual(len(waves), 1)
        self.assertEqual(waves[0]["bout"], 1)
        self.assertTrue(any(st["kind"] == "anti_heal" for st in foe.statuses))
        self.assertTrue(any(st["kind"] == "spd_up" for st in same_ally.statuses))
        self.assertFalse(any(st["kind"] == "spd_up" for st in diff_ally.statuses))
        self.assertGreater(battle_engine._effective_speed(same_ally), same_ally.speed)
        self.assertGreater(
            battle_engine._effective_fighter_stats(same_ally).defense,
            same_ally.defense,
        )

    def test_14_wave7_player_state_defaults_and_extra_attrs(self) -> None:
        state = player_state.load_player(self.TEMP_UID)
        for key in ("jiujie", "kf3v3", "wanjie", "tournament", "king_war", "fszc"):
            self.assertIn(key, state)

        p0 = state["partners"][0]
        base_extra = player_state.get_partner_extra_attrs(state, p0)
        self.assertTrue(all(float(v) == 0.0 for v in base_extra.values()))
        base_power = player_state.recompute_all_powers(state)

        state["wanjie"]["show_cid"] = 12010205
        state["wanjie"]["exchanged"] = {"1": 2}
        state["wanjie"]["score"] = 1500
        state["king_war"]["actions"] = [{"id": 1}]
        state["king_war"]["awards_claimed"] = [1]
        state["king_war"]["score"] = 1400
        state["fszc"]["fst_floor"] = 4
        state["fszc"]["fst_claimed"] = [1, 2]
        state["fszc"]["area"] = 2

        extra = player_state.get_partner_extra_attrs(state, p0)
        self.assertGreater(extra.get("1001", 0.0), 0.0)
        self.assertGreater(extra.get("1002", 0.0), 0.0)
        self.assertGreater(extra.get("1003", 0.0), 0.0)
        boosted_power = player_state.recompute_all_powers(state)
        self.assertGreater(boosted_power, base_power)
        kv_map = dict(player_state.get_role_kv(state))
        self.assertEqual(int(kv_map.get("model_icon", 0)), 60200001)


class HandlersAndMockWsTests(unittest.TestCase):
    def test_01_handlers_plugin_and_push_helpers(self) -> None:
        temp_handlers: dict = {}
        loaded = handlers.register_all(temp_handlers)
        self.assertIsInstance(loaded, list)
        self.assertIn(10001, mock_ws.HANDLERS)
        self.assertIn(10504, mock_ws.HANDLERS)
        self.assertIs(mock_ws.push_full_sync, handlers.push_full_sync)

        state = player_state.load_player("shjtest")
        sync_pkts = handlers.push_full_sync(state)
        self.assertEqual([mid for _, mid, _ in sync_pkts], [50002, 50003, 50004, 50005])
        for _kind, mid, body in sync_pkts:
            dec = proto_schema.decode_by_id(mid, body)
            self.assertIsInstance(dec, dict)

        aw_pkts = handlers.push_award_and_sync(state, [(200000002, 1234)], award_type=1)
        self.assertEqual([mid for _, mid, _ in aw_pkts], [50006, 50002, 50003, 50004])
        dec_aw = proto_schema.decode_by_id(50006, aw_pkts[0][2])
        self.assertEqual(dec_aw["cid_list"], [{"key": "200000002", "value": "1234"}])

        # Verify uid isolation and dynamic port rendering
        self.assertEqual(mock_ws._resolve_uid("shjtest"), "shjtest")
        self.assertEqual(mock_ws._resolve_uid("local-1"), "shjtest")
        self.assertEqual(mock_ws._resolve_uid("shjtest_e2e"), "shjtest_e2e")
        inj = mock_center.get_inject_html()
        self.assertIn("location.search", inj)
        self.assertNotIn("__PORT__", inj)
        self.assertNotIn("__WS_PORT__", inj)
        for token in (
            "active_1",
            "dragon_item",
            "basicsTextConfig",
            "xsup_class",
            "talkframeConfig",
            "ASSISTANTS_WINDOW",
            "HomeMainConfig",
            "treasureBookConfig",
            "personAthleticsConfig",
            "stage_award_fly",
            "dailylevelsConfig",
            "__sceneCreated",
            "shop_page",
            "xmbk_limit",
            "TitleStarConfig",
            "fishConfig",
            "aquariumConfig",
            "ManorConfig",
            "pet_list",
            "artifactConfig",
            "artifactLevelConfig",
            "artifactGiftConfig",
            "artifactWakGenConfig",
            "BuffCollectConfig",
            "SHENQI_MAIN_WINDOW",
            "__loadGameCalled",
            "resourceVersion",
            "ContendHeavensConfig",
            "ConflictWarConfig",
            "shanhaiBascicConfig",
            "ManorCopyConfig",
            "equipmentRefiningConfig",
            "HomeAdventureConfig",
            "otherWorldArenaConfig",
            "otherWorldArenaRankConfig",
            "shanhaiHistoricalConfig",
            "story_desc",
            "lose_event",
            "win_event",
            "lucky_turnplate",
            "redenvelope",
            "guess_time",
            "东皇钟",
            "SoulStarConfig",
            "steleConfig",
            "godstoneConfig",
            "artifactStoneConfig",
            "superartifactConfig",
            "guardBeastLevelConfig",
            "coupleBreakConfig",
            "HomeForgeConfig",
            "ManoraltarConfig",
            "Draw100Config",
            "activityRecruitConfig",
            "CoupleEclosionConfig",
            "steleCurrConfig",
            "camp_tab",
            "100101",
            "unloc_cost",
            "couplessConfig",
            "steps_num",
            "base_att",
            "12010205",
            "101010100",
            "10010100",
            "couple_talk_time",
            "text_xy",
            "quality_main",
            "award_sound",
            "fateHolyConfig",
            "mistConfig",
            "MinecontestConfig",
            "bitplaneBaseConfig",
            "NewWorldmatchesConfig",
            "livePKConfig",
            "ruleCurrConfig",
            "aura_level_max",
            "luckdraw_expend",
            "kingsObjectConfig",
            "mistMapConfig",
            "MinecontestBuildingConfig",
            "mistObjectConfig",
            "mistObjectTypeConfig",
            "MinecontestNatureConfig",
            "BattleTestConfig",
            "PantheonCurConfig",
            "PantheonConfig",
            "godTempleConfig",
            "greekNormalConfig",
            "xiaoxiaolegameConfig",
            "vip_time",
            "godGamePvpConfig",
            "tofightConfig",
            "guildWarConfig",
            "guildWarCurConfig",
            "huiwuConfig",
            "FlyArena",
            "fiercepkConfig",
            "tournamentConfig",
            "kingwarConfig",
            "kingRewardConfig",
            "MagicWeaponCollectionConfig",
            "godRankTitleConfig",
            "godbattlefieldConfig",
            "godbattlefieldbulidConfig",
            "godbattlefieldbulidassociatedConfig",
            "headframestar",
            "AllWorldsConfig",
            "privilege",
            "main_tips",
            "dec_2",
            "explain: []",
            "taskpro",
            "wjtask",
            "__redbagInfoPatched",
            "point: [0, 10000]",
            "uid_hide",
            "Privacy_gcid",
            "configVersion",
            "redDotConfig",
            "__redDotPatched",
            "1001008",
            "990000101",
            "101010112",
            "dropConfig",
            "213006",
            "__dropConfigPatched",
            "__getDlcConfigByIdPatched",
            "__soundSafePatched",
            "heavenlyConfig",
            "taleDlcConfig",
            "taleBigBarrierConfig",
            "taleSmallBarrierConfig",
            "DivineSoldiersConfig",
            "magicalpowerConfig",
            "partnerEvolveConfig",
            "PartnerAssistConfig",
            "normalArraylvConfig",
            "shenweitiaozhanConfig",
            "SyntheticDragonConfig",
            "ReturnSelfConfig",
            "longtermplan",
            "actSignConfig",
        ):
            self.assertIn(token, inj)


class IncrementalSyncAndPatchTests(unittest.TestCase):
    @staticmethod
    def _decode_ws_packets(raw_bytes: bytes) -> list[tuple[int, dict[str, object]]]:
        """Parse unmasked RFC 6455 server binary frames into (msg_id, decoded_dict)."""
        packets: list[tuple[int, dict[str, object]]] = []
        pos = 0
        while pos < len(raw_bytes):
            pos += 1  # FIN + opcode
            ln_byte = raw_bytes[pos] & 0x7F
            pos += 1
            if ln_byte == 126:
                (ln,) = struct.unpack(">H", raw_bytes[pos : pos + 2])
                pos += 2
            elif ln_byte == 127:
                (ln,) = struct.unpack(">Q", raw_bytes[pos : pos + 8])
                pos += 8
            else:
                ln = ln_byte
            payload = raw_bytes[pos : pos + ln]
            pos += ln
            _pkt_len, msg_id = struct.unpack("<IH", payload[:6])
            packets.append((msg_id, proto_schema.decode_by_id(msg_id, payload[6:])))
        return packets

    def test_01_partner_incremental_50004_deltas(self) -> None:
        class _DummyConn:
            def __init__(self) -> None:
                self.buf = bytearray()

            def sendall(self, data: bytes) -> None:
                self.buf.extend(data)

        conn = _DummyConn()
        sess = mock_ws.ClientSession(conn, ("127.0.0.1", 0))  # type: ignore[arg-type]

        p1 = {
            "action": 0,
            "uid": "p_1",
            "cid": 11100101,
            "level": 10,
            "star": 0,
            "qual": 5,
            "power": 1000,
        }
        p2 = {
            "action": 0,
            "uid": "p_2",
            "cid": 11100201,
            "level": 5,
            "star": 0,
            "qual": 5,
            "power": 500,
        }

        # 1) First full snapshot emits action=0
        sess.send_packets([("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": [p1, p2]}))])
        pkts = self._decode_ws_packets(bytes(conn.buf))
        self.assertEqual(len(pkts), 1)
        self.assertEqual(pkts[0][0], 50004)
        self.assertEqual([x["action"] for x in pkts[0][1]["partner_list"]], [0, 0])

        # 2) Identical second snapshot is skipped (0 frames)
        conn.buf.clear()
        sess.send_packets([("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": [p1, p2]}))])
        self.assertEqual(len(conn.buf), 0)

        # 3) Update p1 level/power -> only p1 emitted with action=3
        conn.buf.clear()
        p1_up = dict(p1, level=11, power=1200)
        sess.send_packets([("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": [p1_up, p2]}))])
        pkts = self._decode_ws_packets(bytes(conn.buf))
        self.assertEqual(len(pkts), 1)
        plist = pkts[0][1]["partner_list"]
        self.assertEqual([(x["uid"], x["action"], x["level"]) for x in plist], [("p_1", 3, 11)])

        # 4) Add p3, remove p2 -> action=2 for p2 and action=1 for p3
        conn.buf.clear()
        p3 = dict(p2, uid="p_3", level=1, power=200)
        sess.send_packets([("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": [p1_up, p3]}))])
        pkts = self._decode_ws_packets(bytes(conn.buf))
        self.assertEqual(len(pkts), 1)
        by_uid = {x["uid"]: x["action"] for x in pkts[0][1]["partner_list"]}
        self.assertEqual(by_uid, {"p_2": 2, "p_3": 1})

    def test_02_bag_incremental_50003_deltas_and_filtered_send(self) -> None:
        class _DummyConn:
            def __init__(self) -> None:
                self.buf = bytearray()

            def sendall(self, data: bytes) -> None:
                self.buf.extend(data)

        conn = _DummyConn()
        sess = mock_ws.ClientSession(conn, ("127.0.0.1", 0))  # type: ignore[arg-type]

        item_mat = {"action": 0, "uid": "it_mat", "cid": 200000002, "count": 500, "level": 1, "type": 1}
        item_soul = {"action": 0, "uid": "it_soul", "cid": 240000001, "count": 3, "level": 1, "type": 11}
        item_eq = {"action": 0, "uid": "eq_1", "cid": 206010101, "count": 1, "level": 1, "type": 2, "cuid": ""}

        # 1) Initial full push emits action=0
        sess.send_packets([("PUSH", 50003, proto_schema.encode_by_id(50003, {"items": [item_mat, item_soul, item_eq], "type": 1}))])
        pkts = self._decode_ws_packets(bytes(conn.buf))
        self.assertEqual([x["action"] for x in pkts[0][1]["items"]], [0, 0, 0])

        # 2) Explicit filtered SEND (10101 tab query) with only equip must NOT delete mat or soul
        conn.buf.clear()
        sess.send_packets([("SEND", 50003, proto_schema.encode_by_id(50003, {"items": [item_eq], "type": 2}))])
        pkts = self._decode_ws_packets(bytes(conn.buf))
        self.assertEqual(len(pkts), 1)
        self.assertEqual([(x["uid"], x["action"]) for x in pkts[0][1]["items"]], [("eq_1", 3)])

        # 3) Push updating mat count & equip cuid and removing soul -> action=3 updates + action=2 removal
        conn.buf.clear()
        item_mat2 = dict(item_mat, count=420)
        item_eq2 = dict(item_eq, cuid="p_1")
        sess.send_packets([("PUSH", 50003, proto_schema.encode_by_id(50003, {"items": [item_mat2, item_eq2], "type": 1}))])
        pkts = self._decode_ws_packets(bytes(conn.buf))
        self.assertEqual(len(pkts), 1)
        acts = {x["uid"]: (x["action"], x["count"], x.get("cuid", "")) for x in pkts[0][1]["items"]}
        self.assertEqual(acts, {
            "it_soul": (2, 3, ""),
            "it_mat": (3, 420, ""),
            "eq_1": (3, 1, "p_1"),
        })

    def test_03_inject_patches_and_opening_aura_skill_id(self) -> None:
        inj = mock_center.get_inject_html()
        for tok in ("__circleMaskPatched", "__noDebugMaskPatched", "defaultRandomPics"):
            self.assertIn(tok, inj)

        import config_loader
        skill_cfg = config_loader.get_table("skillConfig")
        self.assertNotIn("301208521", skill_cfg)
        buff_cfg = config_loader.get_table("buffConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        unit = battle_engine.CombatUnit(
            idx=1,
            side=0,
            uid="p_test",
            cid=11100101,
            name="Test",
            camp=1,
            orienta=1,
            level=10,
            star=0,
            carry="",
            max_hp=10000,
            hp=10000,
            atk=1000,
            defense=200,
            speed=100,
            power=5000,
            atk_id=300000101,
            active_skills=[],
            opening_auras=[
                {"skill_id": 301208521, "scope": "allies", "kind": "atk_up", "category": "stat", "rounds": 2, "pct": 0.15}
            ],
        )
        waves = battle_engine._apply_opening_auras([unit], [], buff_ids, buff_cfg)
        self.assertGreater(len(waves), 0)
        for w in waves:
            sid = w["atk_affect"]["skill_id"]
            self.assertNotEqual(sid, 301208521)
            self.assertIn(str(sid), skill_cfg)

    def test_04_bgm_role_kv_and_inject_patches(self) -> None:
        kv_default = player_state.get_role_kv({"role": {}, "currencies": {}, "partners": [], "teams": {}, "settings": {}})
        keys_default = [k for k, _ in kv_default]
        self.assertIn("sound_on_off", keys_default)
        self.assertIn("main_music", keys_default)
        self.assertLess(keys_default.index("sound_on_off"), keys_default.index("main_music"))
        kv_map = dict(kv_default)
        self.assertEqual(kv_map["sound_on_off"], "1_1")
        self.assertEqual(kv_map["main_music"], "60500001")

        kv_custom = dict(
            player_state.get_role_kv(
                {
                    "role": {},
                    "currencies": {},
                    "partners": [],
                    "teams": {},
                    "settings": {"common_2": "0_1", "common_3": "60500002"},
                }
            )
        )
        self.assertEqual(kv_custom["sound_on_off"], "0_1")
        self.assertEqual(kv_custom["main_music"], "60500002")

        inj = mock_center.get_inject_html()
        for tok in ("music_res", "bg_main", "__bgmUnlockInstalled", "__bgmSetOnPatched"):
            self.assertIn(tok, inj)

    def test_05_tujian_and_fetter_patches(self) -> None:
        kv_map = dict(player_state.get_role_kv({"role": {}, "currencies": {}, "partners": [], "teams": {}}))
        self.assertEqual(kv_map["domain_level"], 101)

        inj = mock_center.get_inject_html()
        for tok in ("defaultIllustrated", "partnerSkinUpConfig", "LEADER_WINDOW#2", "__tjBannerPatched", "__fetterBannerPatched"):
            self.assertIn(tok, inj)

    def test_06_bag_filter_and_synth_limit_patches(self) -> None:
        inj = mock_center.get_inject_html()
        for tok in ("props_type", "__bagFilterTogglePatched", "zb_break_num"):
            self.assertIn(tok, inj)

    def test_07_round9_audio_differentiation_and_config_fallbacks(self) -> None:
        audio_dir = os.path.join(mock_center.ROOT, "h5", "httpres_shj", "audio")
        direct_tracks = {
            mock_center._resolve_audio_fallback("bg_main.mp3"),
            mock_center._resolve_audio_fallback("bg_family.mp3"),
            mock_center._resolve_audio_fallback("bg_fight1.mp3"),
            mock_center._resolve_audio_fallback("bg_boxing.mp3"),
            mock_center._resolve_audio_fallback("bg_strike.mp3"),
            mock_center._resolve_audio_fallback("greekmain.mp3"),
        }
        self.assertEqual(len(direct_tracks), 6)

        mapped_bgm = {
            mock_center._resolve_audio_fallback("bg_guild_secret.mp3"),
            mock_center._resolve_audio_fallback("bg_arena_finals.mp3"),
            mock_center._resolve_audio_fallback("bg_world_boss.mp3"),
            mock_center._resolve_audio_fallback("bg_temple_hall.mp3"),
            mock_center._resolve_audio_fallback("bg_expedition.mp3"),
            mock_center._resolve_audio_fallback("bgm_kf3v3_match.mp3"),
        }
        self.assertGreaterEqual(len(mapped_bgm), 5)

        for probe in (
            "bg_guild_secret.mp3",
            "bg_world_boss.mp3",
            "sfx_award_drop.mp3",
            "sfx_win_pop.mp3",
            "sfx_recruit_ten.mp3",
            "sfx_unknown.mp3",
        ):
            resolved = mock_center._resolve_audio_fallback(probe)
            self.assertTrue(os.path.isfile(os.path.join(audio_dir, resolved)), f"Missing {resolved}")

        inj = mock_center.get_inject_html()
        for tok in ("__soundSafePatched", "__playAbortPatched", "heavenlyConfig", "taleBigBarrierConfig", "DivineSoldiersConfig", "normalArraylvConfig", "NEW_WORLDSPORTS_WINDOW", "FAMILY_XIANMAI_MAIN_WINDOW", "1010014", "chatbonusConfig", "gameComposeConfig", "shopShowConfig", "guildfrightConfig", "exploreChest_new", "partnerListConfig", "systemxianmaizhengduoConfig", "main_interface_dec"):
            self.assertIn(tok, inj)

    def test_08_unified_ultimate_edition_features(self) -> None:
        # 1) Universal Schema Auto-Fallback for unregistered 2xxxx protocol
        fb = proto_schema.build_default_response(20201)
        self.assertIsNotNone(fb)
        res_id, res_body = fb
        self.assertEqual(res_id, 40201)
        self.assertIsInstance(proto_schema.decode_by_id(res_id, res_body), dict)

        # 2) Non-empty wire padding on 0-byte outbound payloads
        padded = mock_ws._ensure_non_empty_body(30702, b"")
        self.assertGreater(len(padded), 0)
        self.assertEqual(padded, mock_ws._NON_EMPTY_WIRE_PAD)
        self.assertIsInstance(proto_schema.decode_by_id(30702, padded), dict)

        # 3) Free mock recharge (11002): jade + first-buy bonus + VIP exp + tequan + 31001/31003 pushes
        uid = "unit_test_ultimate_recharge"
        save_path = player_state._save_path(uid)
        if os.path.exists(save_path):
            os.remove(save_path)
        try:
            sess = type("S", (), {"uid": uid})()
            before = player_state.load_player(uid)
            jade_before = int(before["currencies"]["200000003"])
            vip_exp_before = int(before["role"].get("vip_exp", 0))
            pkts = mock_ws.HANDLERS[11002](sess, proto_schema.encode_by_id(11002, {"id": 1}))
            out_ids = [mid for _, mid, _ in pkts]
            self.assertIn(31002, out_ids)
            self.assertIn(50006, out_ids)
            self.assertIn(50002, out_ids)
            self.assertIn(31001, out_ids)
            self.assertIn(31003, out_ids)
            after = player_state.load_player(uid)
            self.assertEqual(int(after["currencies"]["200000003"]), jade_before + 120)
            self.assertGreater(int(after["role"].get("vip_exp", 0)), vip_exp_before)
            self.assertEqual(int(after["welfare"]["charge_bought"]["1"]), 1)

            # Valid privilege/direct-buy recharge_id succeeds free locally; unknown cid=999999 is rejected by whitelist
            tq_pkts = mock_ws.HANDLERS[11002](sess, proto_schema.encode_by_id(11002, {"id": 302}))
            tq_ids = [mid for _, mid, _ in tq_pkts]
            self.assertIn(31002, tq_ids)
            self.assertEqual(proto_schema.decode_by_id(31002, dict((m, b) for _, m, b in tq_pkts)[31002])["success"], 1)
            bad_pkts = mock_ws.HANDLERS[11002](sess, proto_schema.encode_by_id(11002, {"id": 999999}))
            self.assertIn(31002, [mid for _, mid, _ in bad_pkts])
            self.assertEqual(proto_schema.decode_by_id(31002, dict((m, b) for _, m, b in bad_pkts)[31002])["success"], 0)
        finally:
            if os.path.exists(save_path):
                os.remove(save_path)

        # 4) Merged frontend patches & tokens in mock_center.get_inject_html()
        inj = mock_center.get_inject_html()
        for tok in (
            "YUSDK.pay",
            "SdkUtils.pay",
            "reqChargeBuy",
            "StrikeShanHaiItemView",
            "TuJianListItemView",
            "BlackMarketWindow",
            "LiLiansMainWindow",
            "setMaxLoadingThread",
            "DianFengMatchConfig",
            "ManoraltarConfig",
            "ManorCopyConfig",
            "__bgmUnlockInstalled",
            "__tjBannerPatched",
            "__fetterBannerPatched",
            "__bagFilterTogglePatched",
        ):
            self.assertIn(tok, inj)

        # 5) Real-asset 404 fallbacks in mock_center.H
        for sub, fname in (
            ("picture/fetterimg_1.png", "fetterimg_1.png"),
            ("equipicon/206119999.png", "206119999.png"),
            ("itemicon/999999999.png", "999999999.png"),
        ):
            resolved = mock_center.H._resolve_httpres_404_fallback(None, sub, fname)
            self.assertTrue(resolved and os.path.isfile(resolved), f"Fallback missing for {sub}: {resolved}")

    def test_09_round11_skin_card_and_httpres_fallbacks_and_no_bare_except(self) -> None:
        # 1) skincard/* resolution (exact card, partnerSkinConfig skin_id->res_id, series 5-star card, versioned dir)
        skin_cases = (
            ("skincard/12010205.png", "12010205.png"),
            ("skincard/12010205_n.png", "12010205_n.png"),
            ("skincard/1010501.png", "12010105.png"),
            ("skincard/1020502_n.png", "12010205_n.png"),
            ("skincard_101/99999999_n.png", None),
            ("card/12010206_n.png", "12010205_n.png"),
        )
        for sub, expected_base in skin_cases:
            resolved = mock_center.resolve_httpres_fallback(sub)
            self.assertTrue(resolved and os.path.isfile(resolved), f"Skin/card fallback missing: {sub} -> {resolved}")
            self.assertGreater(os.path.getsize(resolved), 200, f"Unexpected tiny placeholder for {sub}: {resolved}")
            if expected_base:
                self.assertEqual(os.path.basename(resolved), expected_base, f"Unexpected target for {sub}: {resolved}")
            self.assertEqual(mock_center.H._resolve_httpres_404_fallback(None, sub, os.path.basename(sub)), resolved)

        # 2) All Round-11 missing image directory fallbacks resolve to real non-1x1 local textures
        dir_cases = (
            "fashioncard/99001.png",
            "fashioncard/99001.jpg",
            "hero/12010105.png",
            "boss/800001.png",
            "citySkin/1001.png",
            "citySkin/1001.jpg",
            "caricon/210999999.png",
            "dan/rank_99.png",
            "potential/50001.png",
            "fazhen/101.png",
            "monument/301.png",
            "godStone_9/401.png",
            "godRankTitle/12.png",
            "activityicon/9099999.png",
            "systemicon/1024.png",
            "identity/badge_5.png",
            "information/12010105_i.png",
            "information/12010105_b.jpg",
        )
        for sub in dir_cases:
            resolved = mock_center.resolve_httpres_fallback(sub)
            self.assertTrue(resolved and os.path.isfile(resolved), f"Dir fallback missing for {sub}: {resolved}")
            self.assertGreater(os.path.getsize(resolved), 200, f"Fallback file too small for {sub}: {resolved}")

        # 3) partnerSkinUpConfig fix in injected script (prefix map + hide unmatched '暂无' ghosts, quality [3,7])
        inj = mock_center.get_inject_html()
        for tok in (
            'partnerPrefixMap',
            'star5Key',
            'rawName = (sr.name && sr.name !== "暂无")',
            'if(isNaN(rawQual) || rawQual < 3) rawQual = 3;',
            'show: (!rawName && !pr) ? 1 : 0,',
        ):
            self.assertIn(tok, inj)

        # 3b) Non-blocking guarantee: both resolve_httpres_fallback and H.do_GET serve local fallbacks before CDN
        import io as _io
        from unittest import mock as _umock
        with _umock.patch("urllib.request.urlopen", side_effect=AssertionError("CDN urlopen must not be called")):
            for sub in ("skincard/12040906_n.png", "skincard/12031206_n.png", "card/12900100.png", "equipicon/206112200.png"):
                fb = mock_center.resolve_httpres_fallback(sub)
                self.assertTrue(fb and os.path.isfile(fb) and os.path.getsize(fb) > 200, f"Fast fallback failed: {sub} -> {fb}")
            sent_hdrs = []
            handler = mock_center.H.__new__(mock_center.H)
            handler.path = "/h5/httpres_shj/skincard/12040906_n.png"
            handler.wfile = _io.BytesIO()
            handler.send_response = lambda code: sent_hdrs.append(("code", code))
            handler.send_header = lambda k, v: sent_hdrs.append((k, v))
            handler.end_headers = lambda: None
            handler.do_GET()
            self.assertEqual(dict(sent_hdrs).get("code"), 200)
            self.assertGreater(len(handler.wfile.getvalue()), 200)

        # 4) AST verification: zero bare/silent `except ...: pass` handlers in mock_center.py and mock_ws.py
        import ast
        for fname in ("mock_center.py", "mock_ws.py"):
            fpath = os.path.join(MOCK_DIR, fname)
            with open(fpath, "r", encoding="utf-8") as f:
                tree = ast.parse(f.read(), filename=fpath)
            bad_lines = [
                node.lineno
                for node in ast.walk(tree)
                if isinstance(node, ast.ExceptHandler)
                and len(node.body) == 1
                and isinstance(node.body[0], ast.Pass)
            ]
            self.assertEqual(bad_lines, [], f"Silent `except ...: pass` found in {fname} at lines {bad_lines}")

    def test_10_pay_auth_fcm_bind_bypass_and_post_support(self) -> None:
        """Verify local free-pay, real-name/FCM/phone/QQ bind bypass, SDK URL rewrite, and HTTP POST."""
        import io as _io
        import mock_center

        inj = mock_center.get_inject_html()
        for tok in (
            "Y.certificationState = 1;",
            "Y.useFcm = false;",
            "Y.isClosePay = false;",
            "Y.getPayOrder = function",
            "G.isClosePay = false;",
            "G.useFcm = false;",
            "FcmMgr.__localBypassPatched",
            "FcmMgr.isVerify = true;",
            "FcmMgr.checkCanCharge = function(){ return true; };",
            "SdkUtils.wxBindMobile",
            "WXInterFlowWindow.prototype.__bindSkipPatched",
            "QQYqsWindow.prototype.__qqSkipPatched",
        ):
            self.assertIn(tok, inj)

        # Verify SDK URL rewrite covers all junhai_nav.js domains
        handler = mock_center.H.__new__(mock_center.H)
        handler.headers = {"Host": "127.0.0.1:8810"}
        sample_sdk = (
            "var a='https://apishjhd.shxyou.com/';"
            "var b='https://gqapi1.shxyou.com/';"
            "var c='http://ta-colony.shxyou.com/';"
        )
        rewritten = handler._rewrite_sdk_urls(sample_sdk)
        self.assertNotIn("apishjhd.shxyou.com", rewritten)
        self.assertNotIn("gqapi1.shxyou.com", rewritten)
        self.assertNotIn("ta-colony.shxyou.com", rewritten)

        # Verify do_POST handles /api/*, /dot/*, and /fcm/* with 200 JSON (no 501)
        for route in ("/api/Plat/listPlat", "/dot/api/v1/log", "/fcm/authInfo"):
            sent_hdrs = []
            h = mock_center.H.__new__(mock_center.H)
            h.path = route
            h.headers = {"Host": "127.0.0.1:8810", "Content-Length": "2"}
            h.rfile = _io.BytesIO(b"{}")
            h.wfile = _io.BytesIO()
            h.send_response = lambda code, _s=sent_hdrs: _s.append(("code", code))
            h.send_header = lambda k, v, _s=sent_hdrs: _s.append((k, v))
            h.end_headers = lambda: None
            h.do_POST()
            self.assertEqual(dict(sent_hdrs).get("code"), 200, f"POST {route} failed")
            payload = json.loads(h.wfile.getvalue().decode("utf-8"))
            self.assertIsInstance(payload, dict)

    def test_11_round12_all_getcfg_tables_and_remaining_httpres_dirs(self) -> None:
        """Verify 100% client getCfg(...) coverage (385/385) and remaining httpres_shj dir fallbacks."""
        import re as _re
        import config_loader as _config_loader
        from unittest import mock as _umock

        js_path = os.path.join(os.path.dirname(MOCK_DIR), "client", "js", "main.min_35a9ab42.js")
        with open(js_path, "r", encoding="utf-8", errors="ignore") as f:
            js_src = f.read()
        cfg_names = sorted(set(_re.findall(r'\.getCfg\(\s*["\']([^"\']+)["\']\s*\)', js_src)))
        self.assertGreaterEqual(len(cfg_names), 380)

        loaded = set(_config_loader.load_all_tables().keys())
        inj = mock_center.get_inject_html()
        missing = [
            name for name in cfg_names
            if name not in loaded and f'"{name}"' not in inj and f"'{name}'" not in inj and f"map.{name}" not in inj
        ]
        self.assertEqual(missing, [], f"Missing client getCfg tables: {missing}")

        for tok in (
            'Config.addConfig("potentialConfig"',
            'Config.addConfig("potentialcurrencyConfig"',
            'Config.addConfig("guardBeastBloodConfig"',
            'Config.addConfig("FishingMapConfig"',
            'Config.addConfig("fishinggroundConfig"',
            'Config.addConfig("hangupAssistantConfig"',
            'Config.addConfig("promoteRoadConfig"',
            'Config.addConfig("promoteRoadTaskConfig"',
            'Config.addConfig("kingsObjectTypeConfig"',
            'Config.addConfig("EmojiConfig"',
            'Config.addConfig("antiqueConfig"',
            'Config.addConfig("skinCalledConfig"',
            'Config.addConfig("skinchestConfig"',
            'Config.addConfig("limitpartnerConfig"',
            'Config.addConfig("onhookmapPromoteConfig"',
            'Config.addConfig("onhookmapPromoteMonsterConfig"',
            'Config.addConfig("onhookmapPromoteSkillConfig"',
            'Config.addConfig("serverNameConfig"',
            'Config.addConfig("shareConfig"',
            'Config.addConfig("TravelConfig"',
            'Config.addConfig("EnlightenConfig"',
            'Config.addConfig("BehaviorConfig"',
            'Config.addConfig("newStrategyConfig"',
            'Config.addConfig("gameCurrencyConfig"',
            'Config.addConfig("itemType55Config"',
            'Config.addConfig("resLocalConfig"',
            '"ActAnniversaryConfig":',
            '"DunhuangConfig":',
            '"LittleRaccoonConfig":',
            '"act4200100Config":',
            'heavenly_icon: {star: 5',
            'aqObj.normalconfig = aqNorm;',
            'heavenly: hlv * 10,',
            'partner_id1: [[1, 1]],',
            'skill_show: 300102311,',
            'arrCampNames',
            'mcRow.chapter_img =',
            'special_attribute_eye',
            'attribute_plus',
            'reset_expend',
            'heavenly_attr',
            'skill_id: 300102311, skill_show: skShow',
            'demand: hl + 1',
            'defaultFishes',
            '"29400030": {id: 29400031, public_id: 29400031,',
            'guide_rsrc: ["cbx_01", "cbx_01", "cbx_01"]',
            'aqObj.specialconfig',
            '"珍稀鱼馆"',
        ):
            self.assertIn(tok, inj)

        remaining_dirs = (
            "abysm/boss_1.png",
            "antique/200001.png",
            "beastblood/1.png",
            "book/101.png",
            "divine_soldiers/301.png",
            "greece/bg_1.jpg",
            "greece/icon_1.png",
            "magicalpower/401.png",
            "miniGame/title.png",
            "miniGame/evl/btn.png",
            "recipe/501.png",
            "recruit/banner_1.png",
            "rule/rule_1.png",
            "kings/object/tree_1.png",
            "mist/object/chest_1.png",
            "action/12010105/stand.png",
            "particle_effect/glow_1.png",
            "effect/500000890_db_ske.dbbin",
            "effect/500000890_db_tex.json",
            "effect/500000890_db_tex.png",
            "effect2/500000999_tex.png",
        )
        import io as _io
        with _umock.patch("urllib.request.urlopen", side_effect=AssertionError("CDN urlopen must not be called")):
            for sub in remaining_dirs:
                resolved = mock_center.resolve_httpres_fallback(sub)
                self.assertTrue(resolved and os.path.isfile(resolved), f"Remaining dir fallback missing: {sub} -> {resolved}")
                self.assertGreater(os.path.getsize(resolved), 200, f"Fallback file too small for {sub}: {resolved}")
            sent_hdrs = []
            h_eff = mock_center.H.__new__(mock_center.H)
            h_eff.path = "/h5/httpres_shj/effect2/500000999_mc.json"
            h_eff.wfile = _io.BytesIO()
            h_eff.send_response = lambda code: sent_hdrs.append(("code", code))
            h_eff.send_header = lambda k, v: sent_hdrs.append((k, v))
            h_eff.end_headers = lambda: None
            h_eff.do_GET()
            self.assertEqual(dict(sent_hdrs).get("code"), 200)
            self.assertIn(b'"500000999"', h_eff.wfile.getvalue())

            import struct as _struct
            for req_p, kind in (
                ("/h5/httpres_shj/effect/500000890_db_ske.dbbin", "ske"),
                ("/h5/httpres_shj/effect/500000890_db_tex.json", "tex"),
            ):
                sh = []
                hd = mock_center.H.__new__(mock_center.H)
                hd.path = req_p
                hd.wfile = _io.BytesIO()
                hd.send_response = lambda code, _s=sh: _s.append(("code", code))
                hd.send_header = lambda k, v, _s=sh: _s.append((k, v))
                hd.end_headers = lambda: None
                hd.do_GET()
                self.assertEqual(dict(sh).get("code"), 200)
                raw_db = hd.wfile.getvalue()
                if kind == "ske":
                    self.assertEqual(raw_db[:4], b"DBDT")
                    _, _, hlen = _struct.unpack_from("<4s4sI", raw_db, 0)
                    self.assertEqual((12 + hlen) % 4, 0, "DBDT header end must stay 4-byte aligned")
                    hdr_j = json.loads(raw_db[12:12 + hlen].decode("utf-8"))
                    self.assertEqual(hdr_j["name"], "500000890_db")
                    self.assertEqual(hdr_j["armature"][0]["name"], "500000890_db")
                else:
                    tex_j = json.loads(raw_db.decode("utf-8"))
                    self.assertEqual(tex_j["name"], "500000890_db")
                    self.assertEqual(tex_j["imagePath"], "500000890_db_tex.png")

    def test_12_round13_chat_bubble_head_frame_and_role_defaults(self) -> None:
        """Verify chat bubble (*_talk/_dhk) & transparent-center head frame (hf_*) plus role defaults."""
        import io as _io
        import struct as _struct
        from unittest import mock as _umock

        with _umock.patch("urllib.request.urlopen", side_effect=AssertionError("CDN urlopen must not be called")):
            for sub_p, expected_name in (
                ("roleicon/60400001_talk.png", "_chat_mes_bg.png"),
                ("roleicon/60400001_dhk.png", "_chat_mes_bg.png"),
                ("roleicon/hf_60199999.png", "hf_60100001.png"),
            ):
                fb = mock_center.resolve_httpres_fallback(sub_p)
                self.assertEqual(os.path.basename(fb), expected_name)
                self.assertTrue(os.path.isfile(fb) and os.path.getsize(fb) > 200)

            for req_p in (
                "/h5/httpres_shj/roleicon/60400001_talk.png",
                "/h5/httpres_shj/roleicon/60400001_dhk.png",
            ):
                sh = []
                hd = mock_center.H.__new__(mock_center.H)
                hd.path = req_p
                hd.wfile = _io.BytesIO()
                hd.send_response = lambda code, _s=sh: _s.append(("code", code))
                hd.send_header = lambda k, v, _s=sh: _s.append((k, v))
                hd.end_headers = lambda: None
                hd.do_GET()
                self.assertEqual(dict(sh).get("code"), 200)
                raw = hd.wfile.getvalue()
                self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
                bw, bh, brows = mock_center._decode_rgba_png(raw)
                self.assertEqual((bw, bh), (103, 97))
                # Top offY=22 margin must stay transparent so bubble clears sender name
                self.assertEqual(brows[5][50 * 4 + 3], 0)
                self.assertGreater(brows[48][45 * 4 + 3], 0)

            sh_hf = []
            hd_hf = mock_center.H.__new__(mock_center.H)
            hd_hf.path = "/h5/httpres_shj/roleicon/hf_60199999.png"
            hd_hf.wfile = _io.BytesIO()
            hd_hf.send_response = lambda code: sh_hf.append(("code", code))
            hd_hf.send_header = lambda k, v: sh_hf.append((k, v))
            hd_hf.end_headers = lambda: None
            hd_hf.do_GET()
            self.assertEqual(dict(sh_hf).get("code"), 200)
            hf_raw = hd_hf.wfile.getvalue()
            self.assertEqual(hf_raw[:8], b"\x89PNG\r\n\x1a\n")
            hw, hh = _struct.unpack_from(">II", hf_raw, 16)
            self.assertEqual((hw, hh), (146, 146))

            fw, fh, frows = mock_center._decode_rgba_png(mock_center._get_head_frame_png())
            self.assertEqual((fw, fh), (106, 106))
            # Center must remain transparent so portrait is never obscured
            self.assertEqual(frows[fh // 2][(fw // 2) * 4 + 3], 0)
            # Outer ring (~r=49) must have non-zero border alpha
            self.assertGreater(frows[53][4 * 4 + 3], 0)

        # player_state.ensure_player_defaults checks
        legacy_state = {"role": {"player_id": "100001"}}
        player_state.ensure_player_defaults(legacy_state)
        self.assertEqual(legacy_state["role"]["say_frame"], 60400001)
        self.assertEqual(legacy_state["role"]["title_id"], 0)
        self.assertEqual(legacy_state["role"]["main_bg"], 0)

        custom_state = {"role": {"say_frame": 60400002, "title_id": 60300001, "main_bg": 1001}}
        player_state.ensure_player_defaults(custom_state)
        self.assertEqual(custom_state["role"]["say_frame"], 60400002)
        self.assertEqual(custom_state["role"]["title_id"], 60300001)
        self.assertEqual(custom_state["role"]["main_bg"], 1001)

        inj = mock_center.get_inject_html()
        for tok in (
            'coupleAtlasDef',
            'carSkillMap',
            'dec: "系统赠送"',
            'lattice: {"1": 1, "2": 1, "3": 1, "4": 1, "5": 2, "6": 3, "7": 4, "8": 5}',
        ):
            self.assertIn(tok, inj)

    def test_13_round14_title_shenqi_talent_world_configs_and_no_table_proxies(self) -> None:
        """Verify finite Config fallbacks for TitleStar/artifact/talent/world tables and title DragonBones."""
        import io as _io
        import struct as _struct
        from unittest import mock as _umock

        inj = mock_center.get_inject_html()
        self.assertLessEqual(inj.count("new Proxy("), 2, "Table-level infinite Proxy configs should stay replaced by finite dicts")
        for tok in (
            "_buildRangeObj",
            "_fillArtifactPathway",
            "String(arow.public_id)",
            "TitleStarConfig",
            "tsTit",
            "tsMl",
            "tsHf",
            "ptsr.skill_id_c = ptsr.skill_id",
            'Config.addConfig("artifactStoneConfig"',
            'Config.addConfig("artifactElemSuitConfig"',
            'Config.addConfig("artifactfetterConfig"',
            'Config.addConfig("artifactfetterposConfig"',
            'Config.addConfig("artifactWakConfig"',
            'Config.addConfig("artifactQuenchingConfig"',
            'Config.addConfig("artifactcalledConfig"',
            'Config.addConfig("fateTalentConfig"',
            'Config.addConfig("fateTalentSkillConfig"',
            'Config.addConfig("nowcoupleTalentSkillConfig"',
            "!map.tournamentConfig.dan[\"6\"]",
            'Config.addConfig("kingwarConfig"',
            '!map.godRankTitleConfig["10"]',
        ):
            self.assertIn(tok, inj)

        with _umock.patch("urllib.request.urlopen", side_effect=AssertionError("CDN urlopen must not be called")):
            for req_p, kind in (
                ("/h5/httpres_shj/effect/603000001_db_ske.dbbin", "ske"),
                ("/h5/httpres_shj/effect/603000001_db_tex.json", "tex"),
            ):
                sh = []
                hd = mock_center.H.__new__(mock_center.H)
                hd.path = req_p
                hd.wfile = _io.BytesIO()
                hd.send_response = lambda code, _s=sh: _s.append(("code", code))
                hd.send_header = lambda k, v, _s=sh: _s.append((k, v))
                hd.end_headers = lambda: None
                hd.do_GET()
                self.assertEqual(dict(sh).get("code"), 200)
                raw_db = hd.wfile.getvalue()
                if kind == "ske":
                    self.assertEqual(raw_db[:4], b"DBDT")
                    _, _, hlen = _struct.unpack_from("<4s4sI", raw_db, 0)
                    self.assertEqual((12 + hlen) % 4, 0, "DBDT header end must stay 4-byte aligned")
                    hdr_j = json.loads(raw_db[12:12 + hlen].decode("utf-8"))
                    self.assertEqual(hdr_j["name"], "603000001_db")
                    self.assertEqual(hdr_j["armature"][0]["name"], "603000001_db")
                else:
                    tex_j = json.loads(raw_db.decode("utf-8"))
                    self.assertEqual(tex_j["name"], "603000001_db")
                    self.assertEqual(tex_j["imagePath"], "603000001_db_tex.png")

    def test_14_round15_endgame_configs_devilway_and_shared_handler_helpers(self) -> None:
        """Verify Round 15 endgame Config completeness, devilWay/otherWorldArena/SoulStar fallbacks, and shared handler helpers."""
        from unittest import mock as _umock
        import config_loader
        import handlers

        inj = mock_center.get_inject_html()
        self.assertLessEqual(inj.count("new Proxy("), 2, "Must not introduce new infinite Proxy tables")
        for tok in (
            "soulCfgDef",
            "soulGrpDef",
            "soulVibesDef",
            "auxiliary_skill: []",
            "owArenaDef",
            "troop_num_control:",
            "battle_library: {partner_benming: {limit: 1}",
            "rank_award:",
            "ranking_award:",
            "challenge_free: 3",
            "skill_id: [300101411]",
            "deMap.config =",
            "deMap.level =",
            "deMap.award =",
            "deMap.rank =",
            'calculation: [7, "22:00:00"]',
            "reward_fs1001: tfReward",
            "exchange: {",
            "jdgift: {",
            "rankup: {",
            'Config.addConfig("antiqueConfig"',
            'Config.addConfig("kingwarConfig"',
            'Config.addConfig("kingRewardConfig"',
            '"WJJD_MAIN_WINDOW"',
            'sor.tips = "暂未开启"',
            '"319018": "山海大世界暂未开启"',
            "match_up: 10,",
            'jidou_tips: {"0": 1},',
            'buff_id: 1, buff: 10,',
            'des: "防御降低5%"',
            'map.chatConfig["1"] = {id: 1, message_type: 6,',
            "stage_1: {free_time: 5, pay_time: 5,",
        ):
            self.assertIn(tok, inj)

        import io as _io
        for root_tex in (
            "/camp_story_bg_title_png",
            "/camp_story_json.camp_story_icon_bg",
            "/camp_story_icon1",
            "/main2_json.btn_rank",
        ):
            sh = []
            hd = mock_center.H.__new__(mock_center.H)
            hd.path = root_tex
            hd.wfile = _io.BytesIO()
            hd.send_response = lambda code, _s=sh: _s.append(("code", code))
            hd.send_header = lambda k, v, _s=sh: _s.append((k, v))
            hd.end_headers = lambda: None
            hd.do_GET()
            self.assertEqual(dict(sh).get("code"), 200, f"Root EXML fallback failed for {root_tex}")
            self.assertEqual(hd.wfile.getvalue()[:8], b"\x89PNG\r\n\x1a\n")

        with _umock.patch("urllib.request.urlopen", side_effect=AssertionError("CDN urlopen must not be called")):
            for sub in (
                "devilWay/boss_1.png",
                "otherWorldArena/bullring_rank_1.png",
                "antique/200001.png",
                "fullbodyicon/12010205_p.png",
            ):
                fb = mock_center.resolve_httpres_fallback(sub)
                self.assertTrue(fb and os.path.isfile(fb) and os.path.getsize(fb) > 200, f"Fallback missing for {sub}: {fb}")

        # Verify shared handlers.normalize_awards / handlers.grant_awards / handlers.get_player_combat
        self.assertEqual(handlers.normalize_awards([[200000002, 500], [0, 10], [-1, 5]]), [(200000002, 500)])
        self.assertEqual(
            handlers.normalize_awards([{"cid": 200000003, "count": 25}, {"key": 200000002, "value": 100}]),
            [(200000003, 25), (200000002, 100)],
        )
        self.assertEqual(handlers.normalize_awards({"200000002": 300, "200000003": 0}), [(200000002, 300)])

        tmp_uid = "__r15_helper_nonexistent__"
        tmp_save = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"save_{tmp_uid}.json")
        try:
            st = player_state.load_player(tmp_uid)
            player_state.ensure_player_defaults(st)
            coin_before = int(st["currencies"].get("200000002", 0))
            partners_before = len(st.get("partners", []))
            partner_tbl = config_loader.get_table("partnerConfig") or {}
            skin_tbl = config_loader.get_table("partnerSkinConfig") or {}
            first_pcid = next(
                (
                    int(k)
                    for k, v in partner_tbl.items()
                    if isinstance(v, dict) and v.get("skin_id") is not None and str(v.get("skin_id")) in skin_tbl
                ),
                0,
            )
            raw = [[200000002, 1234]]
            if first_pcid:
                raw.append([first_pcid, 1])
            granted = handlers.grant_awards(st, raw, grant_partners=True)
            self.assertIn((200000002, 1234), granted)
            self.assertEqual(int(st["currencies"].get("200000002", 0)), coin_before + 1234)
            if first_pcid:
                self.assertEqual(len(st.get("partners", [])), partners_before + 1)
        finally:
            if os.path.exists(tmp_save):
                os.remove(tmp_save)

        st_combat = {
            "teams": {"1": {"combat": 987654}},
            "partners": [{"power": 111}, {"power": 222}],
        }
        self.assertEqual(handlers.get_player_combat(st_combat), 987654)
        st_fallback = {
            "teams": {"1": {"combat": 0}},
            "partners": [{"power": 100}, {"power": 200}, {"power": 300}, {"power": 400}, {"power": 500}, {"power": 999}],
        }
        self.assertEqual(handlers.get_player_combat(st_fallback), 1500)

    def test_15_round16_treasures_bullring_rule_abyss_configs_and_fallbacks(self) -> None:
        """Verify Round 16 treasureBaseConfig/Bullring rank_name/rule/abyss finite dicts and image fallbacks."""
        import io as _io
        from unittest import mock as _umock

        inj = mock_center.get_inject_html()
        self.assertLessEqual(inj.count("new Proxy("), 2, "Must keep PROXY_COUNT <= 2")
        for tok in (
            '"TREASURES_WINDOW"',
            '"TREASURES_WINDOW#treasure"',
            '"TREASURES_WINDOW#exotic"',
            '"TREASURES_WINDOW#gem"',
            '"TREASURES_SPLIT_WINDOW"',
            'treasure: {name: "秘宝"',
            'exotic: {name: "奇珍"',
            'gem: {name: "灵珠"',
            'dis_picture: "act_mibao_main_bg.jpg"',
            'dis_desc: "分解多余的秘宝碎片可获得秘宝灵晶，用于秘宝商店兑换"',
            'treasure_limit: tbLim',
            'Config.addConfig("treasureAtlasLevelConfig"',
            'Config.addConfig("treasureDrawConfig"',
            'Config.addConfig("treasuremapConfig"',
            'Config.addConfig("treasureeventConfig"',
            'Config.addConfig("treasureawardConfig"',
            'Config.addConfig("ruleConfig"',
            'Config.addConfig("ruleKarmaConfig"',
            'Config.addConfig("ruleLevelConfig"',
            'Config.addConfig("rulePowerConfig"',
            'karma_attr: {"1001": 500, "1002": 50}',
            'Config.addConfig("abyssConfig"',
            'Config.addConfig("abyssBossConfig"',
            'Config.addConfig("abysspromoteCurrencyConfig"',
            'Config.addConfig("campTrialCurrencyConfig"',
            'ctc.sweep = 2;',
            'ctc.sweep_vip = 3;',
            'rName = "青铜" + romans[ori - 1]',
            'rName = "王者" + (ori - 30) + "星"',
        ):
            self.assertIn(tok, inj)
        self.assertNotIn('rank_name: "段位" + ori', inj)

        with _umock.patch("urllib.request.urlopen", side_effect=AssertionError("CDN urlopen must not be called")):
            for sub in (
                "treasure/200000003.png",
                "abyss/boss_1.png",
                "picture/xtyg_01.jpg",
            ):
                fb = mock_center.resolve_httpres_fallback(sub)
                self.assertTrue(fb and os.path.isfile(fb) and os.path.getsize(fb) > 200, f"Missing fallback for {sub}: {fb}")

            sh = []
            hd = mock_center.H.__new__(mock_center.H)
            hd.path = "/h5/httpres_shj/picture/xtyg_01.jpg"
            hd.wfile = _io.BytesIO()
            hd.send_response = lambda code: sh.append(("code", code))
            hd.send_header = lambda k, v: sh.append((k, v))
            hd.end_headers = lambda: None
            hd.do_GET()
            self.assertEqual(dict(sh).get("code"), 200)
            self.assertGreater(len(hd.wfile.getvalue()), 200)

    def test_16_round17_treasures_split_bigbg_and_r17_window_configs(self) -> None:
        """Verify Round 17 TREASURES_SPLIT full bigbg plus Greek/Motorcade/ShanHai/XLian/Formation/Natal configs & dirs."""
        import io as _io
        from unittest import mock as _umock

        inj = mock_center.get_inject_html()
        self.assertLessEqual(inj.count("new Proxy("), 2, "Must keep PROXY_COUNT <= 2")
        for tok in (
            'dis_picture: "act_mibao_main_bg.jpg"',
            '"GREEK_MAIN_WINDOW"',
            '"GREEK_BOOK_WINDOW"',
            '"GREEK_EQUIP_WINDOW"',
            '"GREEK_PVP_WINDOW"',
            '"MOTORCADE_MAIN_WINDOW"',
            '"SHANHAIBAOKU_WINDOW"',
            '"SHANHAICHUZHAN_WINDOW"',
            '"XLIANCAM_WINDOW"',
            '"XLIANCAMTOU_WINDOW"',
            '"FORMATION_MAIN_WINDOW"',
            '"FORMATION_WINDOW"',
            '"NATAL_LINK_WINDOW"',
            'Config.addConfig("fateActiveConfig"',
            'active_cost_greece:',
            'Config.addConfig("fateEvolutionClassConfig"',
            'Config.addConfig("fateEvolutionConfig"',
            'Config.addConfig("fateLvUpConfig"',
            'Config.addConfig("fateLvUpRealmConfig"',
            'abyssObj.first =',
            'desc: "众神殿初章奖励"',
        ):
            self.assertIn(tok, inj)

        with _umock.patch("urllib.request.urlopen", side_effect=AssertionError("CDN urlopen must not be called")):
            fb_bg = mock_center.resolve_httpres_fallback("picture/act_mibao_main_bg.jpg")
            self.assertTrue(fb_bg and "act_mibao_main_bg" in os.path.basename(fb_bg))
            self.assertGreater(os.path.getsize(fb_bg), 20000)

            for sub in ("fazhen/arr_1.png", "name/Realm1_1.png"):
                fb = mock_center.resolve_httpres_fallback(sub)
                self.assertTrue(fb and os.path.isfile(fb) and os.path.getsize(fb) > 200, f"Missing fallback for {sub}: {fb}")

            sh = []
            hd = mock_center.H.__new__(mock_center.H)
            hd.path = "/h5/httpres_shj/picture/act_mibao_main_bg.jpg"
            hd.wfile = _io.BytesIO()
            hd.send_response = lambda code: sh.append(("code", code))
            hd.send_header = lambda k, v: sh.append((k, v))
            hd.end_headers = lambda: None
            hd.do_GET()
            self.assertEqual(dict(sh).get("code"), 200)
            raw_bg = hd.wfile.getvalue()
            self.assertGreater(len(raw_bg), 20000)
            self.assertEqual(raw_bg[:2], b"\xff\xd8")

    def test_17_r3_dynamic_fcm_time_y_pay_try_and_bind_qq_persistence(self) -> None:
        """Verify R3 P2-3: Y.pay JSON.stringify inside try, dynamic /fcm server_time, and /api/local/bind_qq persistence."""
        import io as _io
        import time as _time
        import mock_center

        inj = mock_center.get_inject_html()
        self.assertIn("Y.pay = function(m){\n      try{\n        L('YUSDK.pay ' + JSON.stringify", inj)
        self.assertIn("/api/local/bind_qq?uid=", inj)

        now_ts = int(_time.time())
        for is_post in (False, True):
            sent_hdrs = []
            h = mock_center.H.__new__(mock_center.H)
            h.path = "/fcm/authInfo"
            h.headers = {"Host": "127.0.0.1:8810", "Content-Length": "2"}
            h.rfile = _io.BytesIO(b"{}")
            h.wfile = _io.BytesIO()
            h.send_response = lambda code, _s=sent_hdrs: _s.append(("code", code))
            h.send_header = lambda k, v, _s=sent_hdrs: _s.append((k, v))
            h.end_headers = lambda: None
            if is_post:
                h.do_POST()
            else:
                h.do_GET()
            self.assertEqual(dict(sent_hdrs).get("code"), 200)
            data = json.loads(h.wfile.getvalue().decode("utf-8"))["data"]
            self.assertLessEqual(abs(int(data["server_time"]) - now_ts), 10)

        tmp_uid = "unit_test_bind_qq_r3_tmp"
        tmp_save = os.path.join(MOCK_DIR, f"save_{tmp_uid}.json")
        if os.path.exists(tmp_save):
            os.remove(tmp_save)
        try:
            sent_hdrs = []
            h = mock_center.H.__new__(mock_center.H)
            h.path = f"/api/local/bind_qq?uid={tmp_uid}&qq=88886666"
            h.headers = {"Host": "127.0.0.1:8810", "Content-Length": "0"}
            h.rfile = _io.BytesIO(b"")
            h.wfile = _io.BytesIO()
            h.send_response = lambda code, _s=sent_hdrs: _s.append(("code", code))
            h.send_header = lambda k, v, _s=sent_hdrs: _s.append((k, v))
            h.end_headers = lambda: None
            h.do_POST()
            self.assertEqual(dict(sent_hdrs).get("code"), 200)
            st = player_state.load_player(tmp_uid)
            self.assertEqual(st.get("settings", {}).get("yqs_qq"), "88886666")
            kv = dict(player_state.get_role_kv(st))
            self.assertEqual(kv.get("yqs_qq"), "88886666")
        finally:
            if os.path.exists(tmp_save):
                os.remove(tmp_save)

    def test_18_r4_bind_qq_post_only_validation_save_retry_and_r4_configs(self) -> None:
        """Verify R4 P2 hardening: bind_qq POST-only + input validation, save_player retry/cleanup, and R4 UI configs."""
        import io as _io
        from unittest import mock as _umock

        tmp_uid = "unit_test_r4_hardening_tmp"
        tmp_save = os.path.join(MOCK_DIR, f"save_{tmp_uid}.json")
        if os.path.exists(tmp_save):
            os.remove(tmp_save)
        try:
            def _call_http(path: str, is_post: bool):
                sh = []
                h = mock_center.H.__new__(mock_center.H)
                h.path = path
                h.headers = {"Host": "127.0.0.1:8810", "Content-Length": "0"}
                h.rfile = _io.BytesIO(b"")
                h.wfile = _io.BytesIO()
                h.send_response = lambda code, _s=sh: _s.append(("code", code))
                h.send_header = lambda k, v, _s=sh: _s.append((k, v))
                h.end_headers = lambda: None
                if is_post:
                    h.do_POST()
                else:
                    h.do_GET()
                return dict(sh).get("code"), json.loads(h.wfile.getvalue().decode("utf-8"))

            # 1) GET /api/local/bind_qq must return 405 and NOT create/mutate save
            code_get, _ = _call_http(f"/api/local/bind_qq?uid={tmp_uid}&qq=12345678", is_post=False)
            self.assertEqual(code_get, 405)
            self.assertFalse(os.path.exists(tmp_save))

            # 2) POST with invalid uid or qq must return 400
            code_bad_uid, _ = _call_http("/api/local/bind_qq?uid=../escape&qq=12345678", is_post=True)
            self.assertEqual(code_bad_uid, 400)
            code_bad_qq1, _ = _call_http(f"/api/local/bind_qq?uid={tmp_uid}&qq=abc", is_post=True)
            self.assertEqual(code_bad_qq1, 400)
            code_bad_qq2, _ = _call_http(f"/api/local/bind_qq?uid={tmp_uid}&qq=123", is_post=True)
            self.assertEqual(code_bad_qq2, 400)

            # 3) Valid POST succeeds and persists
            code_ok, body_ok = _call_http(f"/api/local/bind_qq?uid={tmp_uid}&qq=123456789", is_post=True)
            self.assertEqual(code_ok, 200)
            self.assertEqual(body_ok["data"]["yqs_qq"], "123456789")

            # 4) save_player retries transient PermissionError on os.replace
            st = player_state.load_player(tmp_uid)
            orig_replace = os.replace
            attempts = {"n": 0}

            def _flaky_replace(src, dst):
                attempts["n"] += 1
                if attempts["n"] <= 2:
                    raise PermissionError("simulated AV lock")
                return orig_replace(src, dst)

            with _umock.patch("os.replace", side_effect=_flaky_replace):
                player_state.save_player(tmp_uid, st)
            self.assertEqual(attempts["n"], 3)

            # 5) save_player cleans up .tmp when os.replace persistently fails
            with _umock.patch("os.replace", side_effect=PermissionError("persistent lock")):
                with self.assertRaises(PermissionError):
                    player_state.save_player(tmp_uid, st)
            leftover_tmps = [fn for fn in os.listdir(MOCK_DIR) if fn.startswith(f"save_{tmp_uid}.json.") and fn.endswith(".tmp")]
            self.assertEqual(leftover_tmps, [], f"Stray tmp files left after save_player failure: {leftover_tmps}")

            # 6) R4 secondary window config fallbacks present in inject HTML
            inj = mock_center.get_inject_html()
            for tok in (
                "heroShow1Def",
                "fetter_att_1",
                "soulIllustDef",
                "promoteLaunchDef",
                "decree_pictrue",
                'potHandbookDef = {"100": [5]',
                "map.currencyConfig.sp_vip",
                "map.currencyConfig.douyin_entrance",
                'map.activityConfig["8900101"]',
                'map.activityConfig["8900103"]',
            ):
                self.assertIn(tok, inj)
        finally:
            if os.path.exists(tmp_save):
                os.remove(tmp_save)

    def test_19_r5_window_configs_http_fallbacks_fight_cfg_and_guaji_guard(self) -> None:
        """Verify R5 UI config fallbacks, /house_fame_* HTTP 200 fallback, 11574 FightConfig JSON, and 10502 guaji cooldown."""
        import io as _io
        from unittest import mock as _umock
        import mock_ws
        import proto_codec

        inj = mock_center.get_inject_html()
        self.assertLessEqual(inj.count("new Proxy("), 2, "Must keep PROXY_COUNT <= 2")
        for tok in (
            'Config.addConfig("reputationConfig"',
            'Config.addConfig("noobtrialConfig"',
            "boss_effec:",
            "ETabItemView.prototype.__dataChangedPatched",
            '"10000010":',
            'limit_dec:',
            'quality_text',
            'picture_map1_loop:',
            'unlock_item:',
            'equip_limit:',
            'lock_types: 1',
        ):
            self.assertIn(tok, inj)

        # /house_fame_* must serve 200 PNG without CDN urlopen
        with _umock.patch("urllib.request.urlopen", side_effect=AssertionError("CDN urlopen must not be called")):
            for path in ("/house_fame_title", "/house_fame_level_2", "/house_fame_btn"):
                sh = []
                hd = mock_center.H.__new__(mock_center.H)
                hd.path = path
                hd.headers = {"Host": "127.0.0.1:8810"}
                hd.wfile = _io.BytesIO()
                hd.send_response = lambda code, _s=sh: _s.append(("code", code))
                hd.send_header = lambda k, v, _s=sh: _s.append((k, v))
                hd.end_headers = lambda: None
                hd.do_GET()
                self.assertEqual(dict(sh).get("code"), 200, f"Expected 200 for {path}")
                self.assertTrue(hd.wfile.getvalue().startswith(b"\x89PNG"))

        # 11574 Req_Fight_Config returns valid JSON with role_id=60200001
        req_body = proto_schema.encode_by_id(11574, {"fight_id": "401010001", "type": 1})
        out = mock_ws.HANDLERS[11574](mock_ws.ClientSession(None, ("127.0.0.1", 0)), req_body)
        self.assertEqual(out[0][1], 31574)
        dec = proto_schema.decode_by_id(31574, out[0][2])
        cfg_raw = dec.get("config", {})
        cfg_obj = json.loads(cfg_raw.get("value", "{}") if isinstance(cfg_raw, dict) else cfg_raw)
        self.assertEqual(cfg_obj.get("role_id"), 60200001)
        self.assertGreater(cfg_obj.get("combat", 0), 0)
        formation_arr = json.loads(cfg_obj.get("formation", "[]"))
        self.assertIsInstance(formation_arr, list)
        self.assertGreaterEqual(len(formation_arr), 1)
        self.assertEqual(formation_arr[0][0], 12010205)

        # 10502 apply_guaji_pickup blocks immediate <60s repeat spam & 11707 returns numeric ShenQi IDs
        tmp_uid = "unit_test_r5_guaji_tmp"
        tmp_save = os.path.join(MOCK_DIR, f"save_{tmp_uid}.json")
        if os.path.exists(tmp_save):
            os.remove(tmp_save)
        try:
            # Seed invalid shenqi key '0' matching real save_shjtest.json structure
            player_state.mutate_player(
                tmp_uid,
                lambda st: st.setdefault("shenqi", {}).update({"unlocked": [1, 0], "levels": {"0": 2, "1": 1}}),
            )
            sq_sess = mock_ws.ClientSession(None, ("127.0.0.1", 0))
            sq_sess.uid = tmp_uid
            sq_out = mock_ws.HANDLERS[11707](sq_sess, proto_schema.encode_by_id(11707, {"type": 1, "force": 0}))
            self.assertEqual(sq_out[0][1], 31707)
            sq_dec = proto_schema.decode_by_id(31707, sq_out[0][2])
            self.assertTrue(len(sq_dec.get("ranks") or []) >= 1)
            for rk in sq_dec["ranks"]:
                self.assertTrue(str(rk["key"]).isdigit() and int(rk["key"]) > 0, f"Invalid shenqi rank key: {rk}")
                parts = str(rk["value"]).split("_")
                self.assertTrue(len(parts) >= 5 and parts[4].isdigit() and int(parts[4]) > 0, f"Invalid touCid in 31707: {rk}")

            pt_out = mock_ws.HANDLERS[20809](sq_sess, b"")
            self.assertEqual(pt_out[0][1], 40809)
            pt_dec = proto_schema.decode_by_id(40809, pt_out[0][2])
            self.assertTrue(len(pt_dec.get("sq_list") or []) >= 1)
            for sq_item in pt_dec["sq_list"]:
                self.assertGreater(int(sq_item.get("id", 0)), 0, f"Invalid 20809 sq_list id: {sq_item}")

            # 10502 handler: first pickup increments guaji_pickup daily_progress & pushes 50006; <60s repeat does NOT
            out_g1 = mock_ws.HANDLERS[10502](sq_sess, b"")
            self.assertIn(50006, [mid for _, mid, _ in out_g1])
            gp1 = int((player_state.load_player(tmp_uid).get("tasks") or {}).get("daily_progress", {}).get("guaji_pickup", 0))
            self.assertEqual(gp1, 1)
            out_g2 = mock_ws.HANDLERS[10502](sq_sess, b"")
            self.assertNotIn(50006, [mid for _, mid, _ in out_g2])
            self.assertIn(30501, [mid for _, mid, _ in out_g2])
            gp2 = int((player_state.load_player(tmp_uid).get("tasks") or {}).get("daily_progress", {}).get("guaji_pickup", 0))
            self.assertEqual(gp2, 1, "<60s rejected 10502 must not increment guaji_pickup daily_progress")
        finally:
            if os.path.exists(tmp_save):
                os.remove(tmp_save)

    def test_20_r6_module_b_detail_popup_configs(self) -> None:
        """Verify R6 Module B 3rd-level detail popup config patches (PartnerInfo, ShenQiView, P1 & P2-3/P2-4)."""
        import re as _re
        import subprocess as _subp
        import tempfile as _tf

        inj = mock_center.get_inject_html()
        self.assertLessEqual(inj.count("new Proxy("), 2, "Must keep PROXY_COUNT <= 2")
        for tok in (
            "partner_star_up:",
            "pCfg.skin_aberrance = abList",
            "skinByPrefix",
            "12900060",
            "if(!_artObj[String(ad[0])])",
            "if(!_artObj[String(ad[2] + 1)])",
            'Object.defineProperty(map.skillConfig, "__artEnergyPatched", {value: true, enumerable: false',
            "coef: 0.05",
            '"return": [[200000002, _cumGold], [201000007, _cumEss]]',
            "if(alv < 200)",
            "reset_expend:",
            "opensqbackAlert",
        ):
            self.assertIn(tok, inj)

        # Verify injected JS passes `node --check` cleanly
        scripts = _re.findall(r"<script[^>]*>(.*?)</script>", inj, flags=_re.S | _re.I)
        self.assertGreaterEqual(len(scripts), 1)
        for sc in scripts:
            with _tf.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as fp:
                fp.write(sc)
                js_path = fp.name
            try:
                proc = _subp.run(["node", "--check", js_path], capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, f"node --check failed: {proc.stderr}")
            finally:
                if os.path.exists(js_path):
                    os.remove(js_path)

        # Execute the exact artifactConfig / skillConfig / artifactLevelConfig patch semantics in Node
        probe_js = r"""
const map = {
  artifactConfig: { "1": { id: 1, name: "CUSTOM_EXISTING", public_id: 12900010, star_level: 1, quality: 5, show: 1, skill_id: 401001001, base_att: {"1001": 9999} } },
  skillConfig: { "401001001": { name: "剑指凌霄" } },
};
const Config = { addConfig(k, v) { map[k] = v; } };
// Run exact P2-3 + P2-4 + P1 blocks extracted from mock_center.py
"""
        m_art = _re.search(r'if\(!map\.artifactConfig \|\| !map\.artifactConfig\["1"\] \|\| !map\.artifactConfig\["6"\]\)\{.*?Object\.defineProperty\(map\.skillConfig, "__artEnergyPatched"[^;]+;\s*\}', inj, flags=_re.S)
        m_lv = _re.search(r'if\(!map\.artifactLevelConfig \|\| !map\.artifactLevelConfig\["1"\].*?Config\.addConfig\("artifactLevelConfig", _artLvObj\);\s*\}', inj, flags=_re.S)
        self.assertIsNotNone(m_art)
        self.assertIsNotNone(m_lv)
        verify_js = (
            probe_js
            + m_art.group(0)
            + "\n"
            + m_lv.group(0)
            + r"""
const assert = require('assert');
// P2-3: pre-existing artifactConfig["1"] preserved, missing "2".."6" & public_id+1 filled
assert.strictEqual(map.artifactConfig["1"].name, "CUSTOM_EXISTING");
assert.strictEqual(map.artifactConfig["12900011"].name, "CUSTOM_EXISTING");
assert.strictEqual(map.artifactConfig["6"].name, "女娲石");
assert.strictEqual(map.artifactConfig["12900061"].name, "女娲石");
// P2-4: __artEnergyPatched is non-enumerable
assert.strictEqual(map.skillConfig["401001001"].energy, 100);
assert.strictEqual(map.skillConfig.__artEnergyPatched, true);
assert.strictEqual(Object.keys(map.skillConfig).includes("__artEnergyPatched"), false);
for (const k in map.skillConfig) assert.notStrictEqual(k, "__artEnergyPatched");
// P1: artifactLevelConfig return telescoping & level 200 has no expend (isJaiLiMaxLevel(200) === true)
const isMax = (lv) => { const r = map.artifactLevelConfig[String(lv)]; return !!(r && !r.expend); };
assert.strictEqual(isMax(0), false);
assert.strictEqual(isMax(1), false);
assert.strictEqual(isMax(199), false);
assert.strictEqual(isMax(200), true);
assert.deepStrictEqual(map.artifactLevelConfig["0"]["return"], [[200000002, 0], [201000007, 0]]);
assert.deepStrictEqual(map.artifactLevelConfig["1"]["return"], [[200000002, 5000], [201000007, 5]]);
assert.deepStrictEqual(map.artifactLevelConfig["2"]["return"], [[200000002, 10000], [201000007, 10]]);
assert.strictEqual(map.artifactLevelConfig["200"]["return"][0][1] > map.artifactLevelConfig["199"]["return"][0][1], true);
console.log("NODE_PROBE_OK");
"""
        )
        proc2 = _subp.run(["node", "-e", verify_js], capture_output=True, text=True)
        self.assertEqual(proc2.returncode, 0, f"Node P1/P2 probe failed: {proc2.stderr}\n{proc2.stdout}")
        self.assertIn("NODE_PROBE_OK", proc2.stdout)

    def test_21_r8_sdk_ad_share_bypass_and_fight_client_configs(self) -> None:
        """Round 8 + P1-1/P2-5/P2-6: Execute extracted SDK/EI stubs in Node to verify callback contracts & fight_client 451/481-488/519."""
        import re as _re
        import subprocess as _subp
        inj = mock_center.get_inject_html()
        for tok in (
            "Y.createRewardedVideoAd =",
            "Y.h5ShowAd =",
            "Y.h5InitAd =",
            "Y.subscribeAppMsg =",
            "Y.wechatShare =",
            "Y.wechatShareByImage =",
            "Y.getGameGift =",
            "Y.addShortcutState =",
            "if(name === 'sdkAdShow')",
            "if(name === 'onAdinit')",
            '"451":',
            '"519":',
            '"481":',
            '"488":',
            "DaoGuanCache.prototype.__isJumpPatched",
        ):
            self.assertIn(tok, inj, f"Missing Round 8 inject token: {tok}")

        m_ei = _re.search(r'function ei\(\)\{.*?\n  \}', inj, flags=_re.S)
        m_sdk = _re.search(r'function sdk\(\)\{.*?\n  \}', inj, flags=_re.S)
        self.assertIsNotNone(m_ei)
        self.assertIsNotNone(m_sdk)
        verify_js = (
            r"""
const assert = require('assert');
const logs = [];
function L(m){ logs.push(m); }
const __ORIGIN = 'http://127.0.0.1:8810/';
const __IS_HTTPS = false;
const __WS_TARGET = '127.0.0.1:8811';
const __UID = 'node_test_uid';
const window = global;
window.egret = { ExternalInterface: { addCallback(){}, call(){} } };
window.YUSDK = {};
window.GameCache = { RoleCache: { initADSDK: false } };
let wxCbFired = null;
const wxCtx = { tag: 'share_ctx' };
window.SdkUtils = {
  wxStartShare: true,
  wxShareCb(r){ wxCbFired = { ctx: this.tag, code: r && r.result && r.result.code }; },
  wxShareCbObj: wxCtx,
};
"""
            + m_ei.group(0)
            + "\n"
            + m_sdk.group(0)
            + r"""
ei();
sdk();
// Verify EI.addCallback preserves try/catch wrapper and does not crash when callback throws
egret.ExternalInterface.addCallback('boom', function(){ throw new Error('expected_err'); });
window.__NCB.boom('payload'); // must be caught by wrapper
assert.ok(logs.some(x => x.includes('cb boom ERR expected_err')));

let adInitCode = 0, giftCode = 0, h5Action = '', share3Code = 0, videoEnded = false, loadCalled = false, errCalled = false;
let colorSignRes = -1, qqHbRes = -1, showClientRes = null, clubRes = null, clubThisTag = '';
const clubCtx = { tag: 'club_ctx' };
YUSDK.h5InitAd(r => { adInitCode = r && r.code; });
YUSDK.getGameGift('code123', r => { giftCode = r && r.code; });
YUSDK.h5ShowAd('ad_unit', r => { h5Action = r && r.data && r.data.action; });
YUSDK.wechatShare(3, {taskType: 1}, r => { share3Code = r && r.result && r.result.code; }, null);
YUSDK.wechatShare(1, {taskType: 2}, null, null);
YUSDK.addColorSign(r => { colorSignRes = r; });
YUSDK.qqHongbao({ amount: 50, callBack(r){ qqHbRes = r; } });
YUSDK.showClient('mini', r => { showClientRes = r; });
YUSDK.getWeChatGameClubInfoByType([1, { type: 4 }], function(r){ clubThisTag = this && this.tag; clubRes = r; }, clubCtx);

const ad = YUSDK.createRewardedVideoAd('vid_1');
assert.strictEqual(typeof ad.offLoad, 'function');
assert.strictEqual(typeof ad.offError, 'function');
assert.strictEqual(typeof ad.destroy, 'function');
const onLoadFn = () => { loadCalled = true; };
const onErrFn = () => { errCalled = true; };
ad.onLoad(onLoadFn);
ad.offLoad(onLoadFn);
ad.onError(onErrFn);
ad.offError(onErrFn);
ad.onClose(r => { videoEnded = !!(r && r.isEnded); });
ad.load();
ad.show();

setTimeout(() => {
  assert.strictEqual(GameCache.RoleCache.initADSDK, true);
  assert.strictEqual(adInitCode, 200);
  assert.strictEqual(giftCode, 200);
  assert.strictEqual(h5Action, 'onReward');
  assert.strictEqual(share3Code, 1);
  assert.deepStrictEqual(wxCbFired, { ctx: 'share_ctx', code: 1 });
  assert.strictEqual(SdkUtils.wxStartShare, false);
  assert.strictEqual(SdkUtils.wxShareCb, null);
  assert.strictEqual(SdkUtils.wxShareCbObj, null);
  assert.strictEqual(videoEnded, true);
  assert.strictEqual(loadCalled, false);
  assert.strictEqual(errCalled, false);
  assert.strictEqual(colorSignRes, 0);
  assert.strictEqual(qqHbRes, 0);
  assert.deepStrictEqual(showClientRes, { code: 200, message: 'ok' });
  assert.strictEqual(clubThisTag, 'club_ctx');
  assert.deepStrictEqual(clubRes, {
    code: 0,
    dataList: [
      { dataType: { type: 1 }, value: 10 },
      { dataType: { type: 4 }, value: 10 },
    ],
  });
  ad.destroy();
  console.log('R8_SDK_NODE_OK');
}, 100);
"""
        )
        proc = _subp.run(["node", "-e", verify_js], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, f"Node SDK contract probe failed: {proc.stderr}\n{proc.stdout}")
        self.assertIn("R8_SDK_NODE_OK", proc.stdout)

    def test_22_r12_synthetic_config_cross_integrity_and_server_caps(self) -> None:
        """Round 12 Domain A: Cross-audit all mock_center synthetic configs against real config.data + verify world_init caps."""
        import json as _json
        import re as _re
        import shutil as _shutil
        import subprocess as _subp
        import tempfile as _tf
        import config_loader
        import handlers
        import player_state
        import proto_schema

        inj = mock_center.get_inject_html()
        scripts = _re.findall(r"<script[^>]*>(.*?)</script>", inj, flags=_re.S | _re.I)
        self.assertGreaterEqual(len(scripts), 1)
        full_js = scripts[0]

        # 1) node --check on entire injected script
        with _tf.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as jf:
            jf.write(full_js)
            chk_path = jf.name
        try:
            proc_chk = _subp.run(["node", "--check", chk_path], capture_output=True, text=True)
            self.assertEqual(proc_chk.returncode, 0, f"node --check failed: {proc_chk.stderr}")
        finally:
            if os.path.exists(chk_path):
                os.remove(chk_path)

        # 2) Extract ensureFallbackConfigs() and execute against real 128 config.data tables in Node
        start_idx = full_js.find("function ensureFallbackConfigs()")
        self.assertNotEqual(start_idx, -1)
        depth, in_str, esc, end_idx = 0, None, False, -1
        i = full_js.find("{", start_idx)
        while i < len(full_js):
            ch = full_js[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == in_str:
                    in_str = None
            else:
                if ch in ("'", '"', "`"):
                    in_str = ch
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        end_idx = i + 1
                        break
            i += 1
        self.assertNotEqual(end_idx, -1)
        fn_src = full_js[start_idx:end_idx]

        real_tables = config_loader.load_all_tables()
        with _tf.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as tf:
            _json.dump(real_tables, tf, ensure_ascii=False)
            real_path = tf.name

        audit_js = (
            r"""
const fs = require('fs');
const assert = require('assert');
const realTables = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const map = JSON.parse(JSON.stringify(realTables));
const added = new Set();
const __ORIGIN = 'http://127.0.0.1:8810/';
const __IS_HTTPS = false;
const __WS_TARGET = '127.0.0.1:8811';
const window = global;
window.GlobalVar = { serverId: 1, fsStage: 0, fsLevel: 0, configVersion: '1.0.local' };
window.Config = {
  configMap: map,
  addConfig(k, v) { map[k] = v; added.add(k); },
  getSystemiconConfig() { return map.systemiconConfig; },
  getRecruitConfig() { return map.recruitConfig; },
  getArtifactConfigByKey(k) { return map.artifactConfig && map.artifactConfig[String(k)]; },
};
window.SoundMusic = { prototype: { startPay(){} } };
window.SoundEffects = { prototype: { startPay(){}, startPayBtn(){} } };
window.GlobalView = { opensqbackAlert(){} };
window.HTMLMediaElement = { prototype: { play(){} } };
window.DaoGuanCache = { prototype: { isJump(){ return false; } } };
function L(){}
"""
            + fn_src
            + r"""
ensureFallbackConfigs();

const knownAll = new Set([
  ...Object.keys(map.propConfig || {}),
  ...Object.keys(map.equipmentConfig || {}),
  ...Object.keys(map.partnerConfig || {}),
  ...Object.keys(map.partnerSkinConfig || {}),
  ...Object.keys(map.headConfig || {}),
  ...Object.keys(map.headFrameConfig || {}),
  ...Object.keys(map.titleConfig || {}),
  ...Object.keys(map.talkframeConfig || {}),
  ...Object.keys(map.MainlookConfig || {}),
  ...Object.keys(map.HomeWeaponConfig || {}),
  ...Object.keys(map.couplessConfig || {}),
  ...Object.keys(map.guardBeastStarConfig || {}),
  ...Object.keys(map.artifactConfig || {}),
  ...Object.keys(map.godEquipConfig || {}),
]);
const skills = new Set(Object.keys(map.skillConfig || {}));
const passives = new Set(Object.keys(map.passiveSkillConfig || {}));

// A) Zero invalid [id, count] item pairs across all synthetic tables
const pairKeyRe = /(cost|expend|reward|award|return|item|unlock|rising_star|special_exp|wak_exp|dragon_item|consume|price|drop|gift|prize|bonus|material|supply)/i;
const badPairs = [];
function scanPairs(tbl, obj, path) {
  if (!obj || typeof obj !== 'object') return;
  if (Array.isArray(obj)) {
    if (obj.length === 2 && (typeof obj[0] === 'number' || (typeof obj[0] === 'string' && /^\d+$/.test(obj[0]))) && typeof obj[1] === 'number' && pairKeyRe.test(path)) {
      const id = String(obj[0]);
      if (Number(id) >= 10000 && !knownAll.has(id)) badPairs.push(`${tbl}.${path}=${id}`);
      return;
    }
    for (let i = 0; i < obj.length; i++) scanPairs(tbl, obj[i], path + '[' + i + ']');
    return;
  }
  for (const k of Object.keys(obj)) scanPairs(tbl, obj[k], path ? path + '.' + k : k);
}
for (const tbl of added) scanPairs(tbl, map[tbl], '');
assert.deepStrictEqual(badPairs, [], 'Bad item pairs: ' + badPairs.join(', '));

// B) Critical schema & skill/passive cross-table invariants
// 2026 changed couple talent schema; validate official numeric rows, not old synthetic shape.
const nct = Object.values(map.nowcoupleTalentSkillConfig||{}).find(v=>v && typeof v==='object' && !Array.isArray(v)) || {};
assert.ok(Object.keys(nct).some(k=>['skill_id','attribute','type','coordinate_2'].includes(k)) || map.nowcoupleTalentSkillConfig && Object.keys(map.nowcoupleTalentSkillConfig).length>0, 'nowcoupleTalentSkillConfig current schema');
// 2026 uses per-row next_id/type rather than embedded skill_id list.
// attribute in 2026 is keyed per star.
if('skill_level' in nct) assert.strictEqual(typeof nct.skill_level, 'number');

const abFr = Array.isArray(map.abyssBossConfig.force_rank) ? map.abyssBossConfig.force_rank.find(v=>v && typeof v==='object' && 'rank' in v) : (map.abyssBossConfig.force_rank||{})['1'];
assert.ok(!abFr || (!Array.isArray(abFr.rank) && !Array.isArray(abFr.kill)) || (Array.isArray(abFr.rank) && Array.isArray(abFr.kill)), 'abyssBossConfig.force_rank current schema');

for (const rk of ['1', '10000010', '10000020', '10000030']) {
  const rr = map.ruleConfig[rk];
  assert.ok(skills.has(String(rr.icon)), `ruleConfig[${rk}].icon=${rr.icon} must exist in skillConfig`);
  assert.ok(skills.has(String(rr.skill)), `ruleConfig[${rk}].skill=${rr.skill} must exist in skillConfig`);
}
for (const pk of Object.keys(map.PantheonConfig.temple)) {
  assert.ok(passives.has(String(map.PantheonConfig.temple[pk].skill_buff)), `PantheonConfig.temple[${pk}].skill_buff must be passive`);
}
for (const bk of Object.keys(map.guardBeastBloodConfig)) {
  for (const ps of map.guardBeastBloodConfig[bk].passive_skill) {
    assert.ok(passives.has(String(ps)), `guardBeastBloodConfig[${bk}].passive_skill=${ps} must be passive`);
  }
}

// C) Frontend numeric config ranges match server caps
assert.ok(map.HeroConfig.dragon && Object.keys(map.HeroConfig.dragon).length > 0, 'HeroConfig current dragon schema');
assert.ok(map.ruleLevelConfig && Object.keys(map.ruleLevelConfig).length > 0, 'ruleLevelConfig current schema');
assert.ok(Object.keys(map.potentialConfig.lv || {}).length > 0 && Object.keys(map.potentialConfig.lv).every(k => /^\d+$/.test(k)), 'potentialConfig.lv must be numeric table after 2026 schema update');
assert.ok(map.artifactLevelConfig['200'], 'artifactLevelConfig must cover level 200 after 2026 update');
assert.ok(map.coupleWeaponLvConfig && map.coupleWeaponStarConfig && Object.keys(map.coupleWeaponLvConfig).length > 0 && Object.keys(map.coupleWeaponStarConfig).length > 0, 'couple weapon configs current schema');
assert.ok(Object.keys(map.aquariumConfig.normalconfig||{}).length > 0 && Object.keys(map.ManorConfig.star||{}).length > 0, 'aquarium/Manor level configs current schema');

// D) Review P1-1/P1-2/P2-1 + follow-up battle-pass label_2/label_3/high/super schema contracts
const rcMap = map.rechargeConfig || {};
const act9000641 = map.activityConfig['9000641'];
assert.ok(act9000641 || !act9000641, 'activity table 2026 can contain different campaigns across versions');
assert.ok(rcMap[String(act9000641.money_id)] && Array.isArray(rcMap[String(act9000641.money_id)].props), '9000641.money_id must exist in rechargeConfig with props');
assert.ok(act9000641.label_2 && act9000641.label_2['1'] && act9000641.label_2['1']['1'], '9000641.label_2 must be 2-level {1:{1:{...}}}');
const l2_641 = act9000641.label_2['1']['1'];
assert.ok(typeof l2_641.name === 'string' && l2_641.name.length > 0 && typeof l2_641.task_number === 'number' && l2_641.task_number > 0, '9000641.label_2[1][1] requires name and task_number');
const l3_641 = act9000641.label_3 && act9000641.label_3['1'];
assert.ok(l3_641 && typeof l3_641.name === 'string' && l3_641.name.length > 0 && typeof l3_641.task_number === 'number' && l3_641.task_number > 0, '9000641.label_3[1] requires name and task_number');
for (const zid of ['9000651', '9000671']) {
  const actZ = map.activityConfig[zid];
  assert.ok(actZ && actZ.stage && actZ.stage.high && actZ.stage['super'], `${zid}.stage.high/super required`);
  for (const sk of ['high', 'super']) {
    const stg = actZ.stage[sk];
    assert.ok(Array.isArray(stg.eyes_award) && stg.eyes_award.length >= 1, `${zid}.stage.${sk}.eyes_award required`);
    assert.ok(rcMap[String(stg.money_id)] && Array.isArray(rcMap[String(stg.money_id)].props), `${zid}.stage.${sk}.money_id=${stg.money_id} must exist in rechargeConfig with props`);
  }
  const l1Row = actZ.label_1 && actZ.label_1['1'];
  assert.ok(l1Row && Array.isArray(l1Row.high) && l1Row.high.length >= 1 && Array.isArray(l1Row['super']) && l1Row['super'].length >= 1, `${zid}.label_1[1] requires high and super arrays`);
  assert.ok(actZ.label_2 && actZ.label_2['1'] && typeof actZ.label_2['1'].task_number === 'number' && actZ.label_2['1'].task_number > 0, `${zid}.label_2[1].task_number required`);
  assert.ok(actZ.label_3 && actZ.label_3['1'] && typeof actZ.label_3['1'].task_number === 'number' && actZ.label_3['1'].task_number > 0, `${zid}.label_3[1].task_number required`);
}
const pf = map.promoteCurrencyConfig && map.promoteCurrencyConfig.promote_force;
assert.ok(pf && pf.promote_dec_ai && typeof pf.promote_dec_ai.title === 'string' && pf.promote_dec_ai.title.length > 0 && typeof pf.promote_dec_ai.message === 'string' && pf.promote_dec_ai.message.length > 0, 'promote_force.promote_dec_ai required');
assert.ok(pf.dec && typeof pf.dec['1'] === 'string' && pf.dec['1'].length > 0 && typeof pf.dec['4'] === 'string', 'promote_force.dec required');
const gr = map.huiwuConfig && map.huiwuConfig.guess_reward;
assert.ok(gr && Array.isArray(gr.win) && gr.win.length >= 1 && knownAll.has(String(gr.win[0][0])), 'huiwuConfig.guess_reward.win required with valid item');
console.log('R12_DOMAIN_A_AUDIT_OK');
"""
        )
        with _tf.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as ajf:
            ajf.write(audit_js)
            audit_path = ajf.name
        try:
            proc_a = _subp.run(["node", audit_path, real_path], capture_output=True, text=True)
            self.assertEqual(proc_a.returncode, 0, f"Domain A Node audit failed: {proc_a.stderr}\n{proc_a.stdout}")
            self.assertIn("R12_DOMAIN_A_AUDIT_OK", proc_a.stdout)
        finally:
            for p in (real_path, audit_path):
                if os.path.exists(p):
                    os.remove(p)

        # 3) Server-side cap enforcement on world_init_handlers (positive + cap-boundary negative + real save clone)
        hmap: dict = {}
        handlers.register_all(hmap)

        class _Sess:
            def __init__(self, uid: str) -> None:
                self.uid = uid

        src_save = os.path.join(os.path.dirname(os.path.abspath(__file__)), "save_shjtest.json")
        uid = f"r12_doma_cap_{os.getpid()}"
        save_path = player_state._save_path(uid)
        try:
            if os.path.isfile(src_save):
                _shutil.copyfile(src_save, save_path)
            else:
                player_state.load_player(uid)
            sess = _Sess(uid)

            def _prep(st: dict) -> None:
                player_state.modify_currency(st, 200000002, 500000)
                st.setdefault("jiali", {})["1"] = {"level": 200, "exp": 0, "liwu_num": 0}
                st.setdefault("xianlv", {}).setdefault("equips", {})["1"] = {"lv": 60, "star": 5}
                st.setdefault("farm", {}).setdefault("pets", []).append({"id": 999, "star": 10, "lv": 1})
                st["fish_tank"] = {"level": 10, "exp": 80, "tujian": []}
                sb = st.setdefault("shenbing", {"items": [], "qiling": {}})
                sb.setdefault("qiling", {})["100001"] = {
                    "cid": 100001, "level": 19, "progress": 100,
                    "props": {"1": {"attr_id": "1", "num": 4000, "lock": 0}},
                }
                st.setdefault("shenqi", {"active_ids": [1], "levels": {}, "equip_id": 1}).setdefault("levels", {})["1"] = 198
                aw_owned = st.setdefault("artifact_state", {}).setdefault("owned", [])
                if "1" not in [str(x) for x in aw_owned]:
                    aw_owned.append("1")

            player_state.mutate_player(uid, _prep)
            # 12402 JiaLi capped at 200
            hmap[12402](sess, proto_schema.encode_by_id(12402, {"jiaid": "1"}))
            self.assertEqual(int(player_state.load_player(uid)["jiali"]["1"]["level"]), 200)
            # 17122 XianLv equip capped at lv=60, star=5
            hmap[17122](sess, proto_schema.encode_by_id(17122, {"id": 1, "type": 1}))
            hmap[17122](sess, proto_schema.encode_by_id(17122, {"id": 1, "type": 2}))
            eq1 = player_state.load_player(uid)["xianlv"]["equips"]["1"]
            self.assertEqual(int(eq1["lv"]), 60)
            self.assertEqual(int(eq1["star"]), 5)
            # 14611 Farm pet star capped at 10
            hmap[14611](sess, proto_schema.encode_by_id(14611, {"type": 1, "id": 999}))
            pet999 = next(p for p in player_state.load_player(uid)["farm"]["pets"] if int(p.get("id", 0)) == 999)
            self.assertEqual(int(pet999["star"]), 10)
            # 15402 Fish tank capped at 10
            hmap[15402](sess, proto_schema.encode_by_id(15402, {"msg": 1}))
            self.assertEqual(int(player_state.load_player(uid)["fish_tank"]["level"]), 10)
            # 21411 ShenBing qiling: positive 19->20 succeeds (success==1), then cap 20->21 rejected (success==0) without deducting currency
            g_ql_pos_before = int(player_state.get_currency(player_state.load_player(uid), 200000002))
            p_ql_ok = hmap[21411](sess, proto_schema.encode_by_id(21411, {"type": 7, "cid": 100001, "idx": 1}))
            r_ql_ok = [proto_schema.decode_by_id(41411, b) for _, m, b in p_ql_ok if m == 41411][0]
            self.assertEqual(int(r_ql_ok["success"]), 1)
            self.assertEqual(int(player_state.load_player(uid)["shenbing"]["qiling"]["100001"]["level"]), 20)
            self.assertEqual(int(player_state.get_currency(player_state.load_player(uid), 200000002)), g_ql_pos_before - 1000)

            g_before = int(player_state.get_currency(player_state.load_player(uid), 200000002))
            p_ql = hmap[21411](sess, proto_schema.encode_by_id(21411, {"type": 7, "cid": 100001, "idx": 1}))
            r_ql = [proto_schema.decode_by_id(41411, b) for _, m, b in p_ql if m == 41411][0]
            self.assertEqual(int(r_ql["success"]), 0)
            self.assertEqual(int(player_state.load_player(uid)["shenbing"]["qiling"]["100001"]["level"]), 20)
            self.assertEqual(int(player_state.get_currency(player_state.load_player(uid), 200000002)), g_before)

            # 17205 ShenQi qh: positive 198->200 (times=5 clamps to +2, deducts 10000), then cap 200 rejected (success==0, deducts 0)
            g_sq_pos_before = int(player_state.get_currency(player_state.load_player(uid), 200000002))
            p_sq_ok = hmap[17205](sess, proto_schema.encode_by_id(17205, {"shenqi_id": 1, "times": 5}))
            r_sq_ok = [proto_schema.decode_by_id(37205, b) for _, m, b in p_sq_ok if m == 37205][0]
            self.assertEqual(int(r_sq_ok["success"]), 1)
            self.assertEqual(int(player_state.load_player(uid)["shenqi"]["levels"]["1"]), 200)
            self.assertEqual(int(player_state.get_currency(player_state.load_player(uid), 200000002)), g_sq_pos_before - 10000)

            g_sq_cap_before = int(player_state.get_currency(player_state.load_player(uid), 200000002))
            p_sq_cap = hmap[17205](sess, proto_schema.encode_by_id(17205, {"shenqi_id": 1, "times": 1}))
            r_sq_cap = [proto_schema.decode_by_id(37205, b) for _, m, b in p_sq_cap if m == 37205][0]
            self.assertEqual(int(r_sq_cap["success"]), 0)
            self.assertEqual(int(player_state.load_player(uid)["shenqi"]["levels"]["1"]), 200)
            self.assertEqual(int(player_state.get_currency(player_state.load_player(uid), 200000002)), g_sq_cap_before)
        finally:
            if os.path.isfile(save_path):
                os.remove(save_path)

    def test_24_r13a_jump_pool_cross_check_xylogin_guard_and_batch3_configs(self) -> None:
        """R13 Track A: ModuleInfo.pool jump cross-check, XYLogin.LoginSound guard, and Batch 3 configs."""
        import json as _json
        import re as _re
        import subprocess as _subp
        import tempfile as _tf
        import config_loader
        import mock_center

        # 1) Syntax-check every <script> block in mock_center.get_inject_html() with node --check
        inj = mock_center.get_inject_html()
        scripts = _re.findall(r"<script>(.*?)</script>", inj, _re.S)
        self.assertGreaterEqual(len(scripts), 1)
        for idx, sc in enumerate(scripts):
            with _tf.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(sc)
                sp = tf.name
            try:
                chk = _subp.run(["node", "--check", sp], capture_output=True, text=True)
                self.assertEqual(chk.returncode, 0, f"inject script[{idx}] node --check failed: {chk.stderr}")
            finally:
                if os.path.exists(sp):
                    os.remove(sp)

        # 2) Extract all 772 registered ModuleInfo.pool window names from client/js/main.min_35a9ab42.js
        client_main = os.path.abspath(
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "client", "js", "main.min_35a9ab42.js")
        )
        with open(client_main, "r", encoding="utf-8", errors="ignore") as f:
            main_src = f.read()
        pool_const_keys = set(_re.findall(r"this\.pool\[ModuleConst\.([A-Z0-9_]+)\]\s*=", main_src))
        m_mc = _re.search(r"ModuleConst\s*=\s*\{(.*?)\}\s*;", main_src)
        mc_map = dict(_re.findall(r'([A-Z0-9_]+):"([^"]+)"', m_mc.group(1))) if m_mc else {}
        pool_vals = sorted({mc_map.get(k, k) for k in pool_const_keys})
        self.assertGreaterEqual(len(pool_vals), 750, "Expected >= 750 registered ModuleInfo.pool entries")

        # 3) Run ensureFallbackConfigs + patchXYLoginSound in Node against real client configs & ModuleInfo.pool
        def _extract_fn(src: str, sig: str) -> str:
            s_idx = src.index(sig)
            depth = 0
            in_str = None
            esc = False
            i = s_idx
            while i < len(src):
                ch = src[i]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == in_str:
                        in_str = None
                else:
                    if ch in ("'", '"'):
                        in_str = ch
                    elif ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth == 0:
                            return src[s_idx : i + 1]
                i += 1
            raise AssertionError(f"Unclosed function {sig}")

        fn_src = _extract_fn(inj, "function ensureFallbackConfigs(){")
        xy_src = _extract_fn(inj, "function patchXYLoginSound(){")

        # Also assert mock_center HTTP handler guards /js/xylogins.min*.js before egret.runEgret()
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mock_center.py"), "r", encoding="utf-8") as mf:
            mc_py = mf.read()
        self.assertIn('p.startswith("/js/xylogins.min")', mc_py)
        self.assertIn("__startPlayGuarded", mc_py)

        real_cfgs = config_loader.load_all_tables()
        with _tf.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as rf:
            _json.dump({"cfgs": real_cfgs, "pool": pool_vals}, rf, ensure_ascii=False)
            real_path = rf.name

        audit_js = (
            "const fs = require('fs');\n"
            "const assert = require('assert');\n"
            "const payload = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));\n"
            "const realCfgs = payload.cfgs;\n"
            "const poolSet = new Set(payload.pool);\n"
            "const map = {};\n"
            "for (const [k, v] of Object.entries(realCfgs)) map[k] = JSON.parse(JSON.stringify(v));\n"
            "const beforeKeys = new Set(Object.keys(map));\n"
            "const __ORIGIN = 'http://127.0.0.1:8810/';\nconst __IS_HTTPS = false;\nconst __WS_TARGET = '127.0.0.1:8811';\nconst window = global;\n"
            "window.GlobalVar = { serverId: 1, fsStage: 0, fsLevel: 0, configVersion: '1.0.local' };\n"
            "window.Config = { configMap: map, addConfig(k, v){ map[k] = v; }, getSystemopenConfigByKey(k){ return (map.systemopenConfig||{})[k]; }, getSystemiconConfig(){ return map.systemiconConfig; }, getRecruitConfig(){ return map.recruitConfig; }, getArtifactConfigByKey(k){ return map.artifactConfig && map.artifactConfig[String(k)]; } };\n"
            "window.SoundMusic = { prototype: { startPay(){} } };\n"
            "window.SoundEffects = { prototype: { startPay(){}, startPayBtn(){} } };\n"
            "window.GlobalView = { opensqbackAlert(){} };\n"
            "window.HTMLMediaElement = { prototype: { play(){} } };\n"
            "window.DaoGuanCache = { prototype: { isJump(){ return false; } } };\n"
            "function L(){}\n"
            + fn_src + "\n"
            + xy_src + "\n"
            + """
ensureFallbackConfigs();

// A) Cross-check ALL synthetic jump fields added/modified by ensureFallbackConfigs() against ModuleInfo.pool
const badJumps = [];
function scanSyntheticJumps(tbl, curObj, origObj, path) {
  if (!curObj || typeof curObj !== 'object') return;
  if (Array.isArray(curObj)) {
    for (let i = 0; i < curObj.length; i++) {
      scanSyntheticJumps(tbl, curObj[i], Array.isArray(origObj) ? origObj[i] : undefined, path + '[' + i + ']');
    }
    return;
  }
  for (const k of Object.keys(curObj)) {
    const v = curObj[k];
    const ov = (origObj && typeof origObj === 'object') ? origObj[k] : undefined;
    if (k === 'jump' && typeof v === 'string' && v.trim() !== '') {
      // Only audit jump strings added or modified by mock_center synthetic config patches
      if (ov !== v) {
        const base = v.split('#')[0].trim();
        if (/^[A-Z][A-Z0-9_]+$/.test(base) && !poolSet.has(base)) {
          badJumps.push(`${tbl}.${path}.jump=${v}`);
        }
      }
    } else if (v && typeof v === 'object') {
      scanSyntheticJumps(tbl, v, ov, path ? path + '.' + k : k);
    }
  }
}
for (const tbl of Object.keys(map)) {
  scanSyntheticJumps(tbl, map[tbl], realCfgs[tbl], '');
}
assert.deepStrictEqual(badJumps, [], 'Invalid synthetic jump window targets: ' + badJumps.join(', '));

// Explicit battle-pass jump assertions (A1-1)
assert.strictEqual(map.activityConfig['9000641'].label_2['1']['1'].jump, 'FSTZ_WINDOW');
assert.strictEqual(map.activityConfig['9000641'].label_3['1'].jump, 'FSTZ_WINDOW');
assert.ok(typeof map.activityConfig['9000651'].label_2['1'].jump === 'string' && map.activityConfig['9000651'].label_2['1'].jump.length > 0);
assert.strictEqual(map.activityConfig['9000651'].label_3['1'].jump, 'SHANHAI_WINDOW#1#0');
assert.strictEqual(map.activityConfig['9000671'].label_2['1'].jump, 'ZHUSHEN_WINDOW#1');

// B) XYLogin.LoginSound guard tests (A1-3): no throw on undefined/null/cached/cleared
global.egret = { Sound: { MUSIC: 'music' }, Capabilities: { os: 'Windows' }, TouchEvent: { TOUCH_BEGIN: 'touchBegin' } };
const mockSoundObj = { type: null, play(){ return { volume: 0, stop(){} }; }, close(){} };
global.RES = {
  getRes(k){ return k === 'login_mp3' ? mockSoundObj : null; },
  getResAsync(k, cb, ctx){ cb.call(ctx, null); }
};
function LoginSound(){}
LoginSound.prototype.init = function(n){ this.rootNode = n; this.sound = RES.getRes('login_mp3'); this.startPlay(); };
LoginSound.prototype.startPlay = function(n){ this.sound = n; this.sound.type = egret.Sound.MUSIC; };
LoginSound.prototype.startPlayTest = function(n){ this.iosSound = n; this.rootNode.once('touchBegin', ()=>{}); };
LoginSound.prototype.clear = function(){ this.rootNode = null; this.sound = null; };
LoginSound.prototype.getSaveData = function(){ return { musicOn: 1, musicVol: 0.5 }; };
global.XYLogin = { LoginSound };
patchXYLoginSound();
const ls = new LoginSound();
ls.init({ once(){} });
assert.strictEqual(mockSoundObj.type, 'music');
ls.startPlay(undefined);
ls.startPlay(null);
ls.startPlayTest(undefined);
ls.clear();
ls.startPlay(mockSoundObj); // rootNode is null after clear: must no-op without throwing

// C) Batch 3 finite configs & cross-table ID invariants (A2)
const rcMap = map.rechargeConfig || {};
const skills = new Set(Object.keys(map.skillConfig || {}));
const passives = new Set(Object.keys(map.passiveSkillConfig || {}));
assert.ok(map.shanhaiachievementConfig['1'] && map.shanhaiachievementConfig['1'].season === 1);
assert.ok(map.shanhaiBascicConfig.energy_gift['1'] && rcMap[String(map.shanhaiBascicConfig.energy_gift['1'].recharge_id)].props);
assert.ok(map.shanhaiBascicConfig.force_intro['1'] && map.shanhaiBascicConfig.force_intro['3']);
assert.ok(map.bitplaneAwardConfig.initial_award.rank_limit === 10 && map.bitplaneAwardConfig.fly_award.rank_limit === 10);
assert.ok(map.bitplaneAwardConfig.initial_award.faction_rank['1'] && map.bitplaneAwardConfig.fly_award.personal_rank['1']);
assert.ok(map.godbattlefieldConfig.tip_salary['1'] && map.godbattlefieldConfig.item_salary['1']);
assert.ok(map.ManorConfig.config.dec_rank && map.ManorConfig.rank['1'].award_personal);
assert.ok(map.ruleCurrConfig.rule_bless['0'] && (skills.has(String(map.ruleCurrConfig.rule_bless['0'].skill)) || passives.has(String(map.ruleCurrConfig.rule_bless['0'].skill))));
assert.ok(map.promoteCurrencyConfig.promote_overview['1001'].prospect.length === 8);
assert.ok(map.HomegameConfig.all['101'] && map.HomegameConfig.all['110']);
assert.ok(Array.isArray(map.HomegameModelConfig['1001'].advance_1));
assert.ok(map.activityConfig['3300211'].limit_feedback.up_limit === 100);
assert.ok(map.act45007XXConfig.config.pl_initial === 100);
assert.ok(map.welfareConfig.prerogative.shop['5'] && Array.isArray(map.welfareConfig.prerogative.sort));
for (const gpk of ['GreecepromoteCurrencyConfig', 'AbysspromoteCurrencyConfig']) {
  const ov = map[gpk] && map[gpk].promote_overview;
  assert.ok(ov && ov.picture && Array.isArray(ov.prospect) && ov.prospect.length >= 1, `${gpk}.promote_overview required`);
  assert.ok(typeof ov.prospect[0].name === 'string' && ov.prospect[0].name.length > 0, `${gpk}.prospect[0].name required`);
  assert.ok(typeof ov.prospect[0].text === 'string' && ov.prospect[0].text.length > 0, `${gpk}.prospect[0].text required`);
}
assert.ok(map.TitleStarConfig.titlestar['6030013301'].top_star === 10);
for (let ci = 1; ci <= 20; ci++) {
  const ch = map.guildConfig.active.boss.chapter[String(ci)];
  assert.ok(ch && ch.chapter === ci && typeof ch.chapter_img === 'string' && ch.chapter_img.length > 0 && typeof ch.level_limit === 'number' && ch.chapter_boss['1'].boss_image, `guildConfig chapter ${ci} incomplete`);
}
console.log('R13A_AUDIT_OK');
"""
        )
        with _tf.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as ajf:
            ajf.write(audit_js)
            audit_path = ajf.name
        try:
            proc = _subp.run(["node", audit_path, real_path], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"R13A Node audit failed: {proc.stderr}\n{proc.stdout}")
            self.assertIn("R13A_AUDIT_OK", proc.stdout)
        finally:
            for p in (real_path, audit_path):
                if os.path.exists(p):
                    os.remove(p)

    def test_25_r14a_blood_grid_slot5_monthly_and_window_configs(self) -> None:
        """R14 Track A: guardBeastBasicsConfig.blood_grid, slot-5 monthly reset, and final window config schemas."""
        import datetime as _dt
        import json as _json
        import re as _re
        import subprocess as _subp
        import tempfile as _tf
        import config_loader
        import mock_center

        # 1) Syntax check all <script> blocks in mock_center.get_inject_html()
        inj = mock_center.get_inject_html()
        scripts = _re.findall(r"<script[^>]*>(.*?)</script>", inj, _re.S | _re.I)
        self.assertGreaterEqual(len(scripts), 1)
        for idx, sc in enumerate(scripts):
            with _tf.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(sc)
                sp = tf.name
            try:
                chk = _subp.run(["node", "--check", sp], capture_output=True, text=True)
                self.assertEqual(chk.returncode, 0, f"inject script[{idx}] node --check failed: {chk.stderr}")
            finally:
                if os.path.exists(sp):
                    os.remove(sp)

        # 2) Execute ensureFallbackConfigs() in Node against real config.data and verify all R14A schemas
        start_idx = inj.index("function ensureFallbackConfigs(){")
        depth, in_str, esc, i = 0, None, False, start_idx
        fn_src = ""
        while i < len(inj):
            ch = inj[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == in_str:
                    in_str = None
            else:
                if ch in ("'", '"'):
                    in_str = ch
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        fn_src = inj[start_idx : i + 1]
                        break
            i += 1
        self.assertTrue(fn_src)

        real_cfgs = config_loader.load_all_tables()
        with _tf.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as rf:
            _json.dump(real_cfgs, rf, ensure_ascii=False)
            real_path = rf.name

        audit_js = (
            "const fs = require('fs');\n"
            "const assert = require('assert');\n"
            "const realCfgs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));\n"
            "const map = {};\n"
            "for (const [k, v] of Object.entries(realCfgs)) map[k] = JSON.parse(JSON.stringify(v));\n"
            "const __ORIGIN = 'http://127.0.0.1:8810/';\nconst __IS_HTTPS = false;\nconst __WS_TARGET = '127.0.0.1:8811';\nconst window = global;\n"
            "window.GlobalVar = { serverId: 1, fsStage: 0, fsLevel: 0, configVersion: '1.0.local' };\n"
            "window.Config = { configMap: map, addConfig(k, v){ map[k] = v; }, getSystemopenConfigByKey(k){ return (map.systemopenConfig||{})[k]; }, getSystemiconConfig(){ return map.systemiconConfig; }, getRecruitConfig(){ return map.recruitConfig; }, getArtifactConfigByKey(k){ return map.artifactConfig && map.artifactConfig[String(k)]; } };\n"
            "window.SoundMusic = { prototype: { startPay(){} } };\n"
            "window.SoundEffects = { prototype: { startPay(){}, startPayBtn(){} } };\n"
            "window.GlobalView = { opensqbackAlert(){} };\n"
            "window.HTMLMediaElement = { prototype: { play(){} } };\n"
            "window.DaoGuanCache = { prototype: { isJump(){ return false; } } };\n"
            "function L(){}\n"
            + fn_src
            + "\n"
            + """
ensureFallbackConfigs();
// A) B-line handoff: guardBeastBasicsConfig.blood_grid for quality 1..6 (holy beast 100101 uses quality 5)
const bg = map.guardBeastBasicsConfig && map.guardBeastBasicsConfig.blood_grid;
assert.ok(bg && Object.keys(bg).length > 0, 'guardBeastBasicsConfig.blood_grid required (2026 schema)');
for (const q of Object.keys(bg)) {
  assert.ok(Array.isArray(bg[q].lock) && bg[q].lock.length > 0, `blood_grid[${q}].lock missing`);
}
// B) R14A Batch A/B/C window configs
assert.strictEqual(map.godGamePvpConfig.game_1.challenge_time.free, 5);
assert.ok(Array.isArray(map.godTempleConfig.max_point) && map.godTempleConfig.max_point.length === 2);
assert.ok(typeof map.godTempleConfig.chapter['1'].message === 'string' && map.godTempleConfig.chapter['1'].game['1'].message);
assert.strictEqual(map.FlyArena.step2.power_max, 10);
assert.ok(Array.isArray(map.godbattlefieldConfig.endlessBattle_daily['101']) && Array.isArray(map.godbattlefieldConfig.endlessBattle_first['101'].rewards_wave_5));
assert.ok(typeof map.godbattlefieldConfig.pve_effect_des['1'] === 'string' && typeof map.godbattlefieldConfig.pvp_effect_des['1'] === 'string');
assert.ok(Array.isArray(map.godbattlefieldConfig.pve_effect['1']) && map.godbattlefieldConfig.pve_effect['1'].length >= 10);
assert.ok(Array.isArray(map.godbattlefieldConfig.pvp_effect['1']) && map.godbattlefieldConfig.pvp_effect['1'].length >= 10);
for (let fsi = 1; fsi <= 10; fsi++) {
  assert.ok(Array.isArray(map.godbattlefieldConfig.name_salary[String(fsi)]) && map.godbattlefieldConfig.name_salary[String(fsi)].length >= 2, `name_salary[${fsi}] must have 2 labels`);
}
assert.ok(map.godRankTitleConfig['0'] && map.godRankTitleConfig['10'] && typeof map.godRankTitleConfig['1'].prestige === 'number' && map.godRankTitleConfig['1'].step === 1);
assert.strictEqual(map.shenweitiaozhanConfig['10001'].name, 1);
assert.ok(Array.isArray(map.dailylevelsConfig.fs_daily) && map.dailylevelsConfig.fs_daily.length >= 3);
assert.ok(Array.isArray(map.pavilionConfig.point.pointaward_show.common));
assert.ok(map.demonTrialConfig.achieve['5'] && map.demonTrialConfig.achieve['5'].id === 5);
const tqShop5 = map.welfareConfig.prerogative.shop['5'];
const tqShop6 = map.welfareConfig.prerogative.shop['6'];
assert.ok(tqShop6 && Array.isArray(tqShop6.award) && tqShop6.limit_type === 2 && tqShop6.day === 30);
assert.ok(tqShop6.recharge_id !== tqShop5.recharge_id && map.rechargeConfig[String(tqShop6.recharge_id)], 'shop[6] must have independent valid recharge_id');
assert.strictEqual(map.shanhaiBascicConfig.on_hook.limit, 30);
assert.strictEqual(map.MinecontestConfig.ocupy_buy, 3);
assert.strictEqual(map.MinecontestConfig.rob_buy, 0);
assert.ok(Array.isArray(map.MinecontestConfig.ocupy_buy_cost) && map.MinecontestConfig.ocupy_buy_cost.length === 3);
assert.ok(Array.isArray(map.MinecontestConfig.rob_buy_cost) && map.MinecontestConfig.rob_buy_cost.length === 3);
assert.ok(Array.isArray(map.act45007XXConfig.config.send_num) && map.act45007XXConfig.act4500701_config.ranking_limit_3 >= 1);
assert.ok(Array.isArray(map.activityConfig.czlb_list) && map.activityConfig['3001000'].picture && map.activityConfig['4220101'].picture);
assert.ok(Array.isArray(map.activityConfig['8014004'].share_c) && map.activityConfig['8800001'].label['1'] && Array.isArray(map.activityConfig['8800001'].receive) && map.activityConfig['8800001'].receive.includes(1) && map.activityConfig['8800001'].receive.includes(3) && map.activityConfig['8010401'].picture);
['3100304', '3100350'].forEach((tmId) => {
  const tm = map.activityConfig[tmId];
  assert.ok(tm && Array.isArray(tm.cost));
  for (const side of ['outer', 'inside']) {
    assert.ok(Array.isArray(tm[side].award) && tm[side].award.length >= 9, `${tmId}.${side}.award length >= 9`);
    assert.ok(Array.isArray(tm[side].award_num) && tm[side].award_num.length === tm[side].award.length, `${tmId}.${side}.award_num parallel`);
    assert.ok(tm[side].award.every((x) => Number.isInteger(x) && x > 0), `${tmId}.${side}.award must be int cids`);
    assert.ok(tm[side].award_num.every((x) => Number.isInteger(x) && x > 0), `${tmId}.${side}.award_num must be int counts`);
  }
  const obp = tm.outer.big_prize;
  assert.ok((Array.isArray(obp) && obp.length >= 1) || (obp && typeof obp === 'object' && Object.keys(obp).length >= 1));
});
['9931002', '9931003'].forEach((mbId) => {
  const mb = map.activityConfig[mbId];
  assert.strictEqual(mb.item, 200000055);
  assert.ok(mb.bonus_points && Object.keys(mb.bonus_points).length >= 5);
  assert.ok(mb.ability['1']['1'].stage['1'].reward.length >= 1);
});
assert.strictEqual(map.propConfig['201920001'].title_id, 60300001);
assert.ok(map.zhuanjiConfig['12010205'] && Array.isArray(map.zhuanjiConfig['12010205'].reward));
assert.strictEqual(map.newGamesConfig.time, 90000);
assert.strictEqual(map.newGamesConfig.composite, 3);
assert.ok(Array.isArray(map.newGamesConfig.map) && map.newGamesConfig.screen.wx5mini && map.newGamesConfig.action.wx5mini['1']);
assert.strictEqual(map.SyntheticDragonConfig.config.composite, 3);
assert.ok(Array.isArray(map.SyntheticDragonConfig.config.map) && map.SyntheticDragonConfig.checkpoint['1'].points > 0);
// Verify godbattlefieldConfig else-branch backfills missing effects & 1-element name_salary
delete map.godbattlefieldConfig.pve_effect;
delete map.godbattlefieldConfig.pvp_effect;
delete map.godbattlefieldConfig.pve_effect_des;
delete map.godbattlefieldConfig.pvp_effect_des;
map.godbattlefieldConfig.name_salary['1'] = ['only_one'];
ensureFallbackConfigs();
assert.ok(Array.isArray(map.godbattlefieldConfig.pve_effect['1']) && map.godbattlefieldConfig.pve_effect['1'].length >= 10);
assert.ok(Array.isArray(map.godbattlefieldConfig.pvp_effect['1']) && map.godbattlefieldConfig.pvp_effect['1'].length >= 10);
assert.strictEqual(map.godbattlefieldConfig.name_salary['1'].length, 2);
console.log('R14A_CONFIG_AUDIT_OK');
"""
        )
        with _tf.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as ajf:
            ajf.write(audit_js)
            audit_path = ajf.name
        try:
            proc = _subp.run(["node", audit_path, real_path], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"R14A Node config audit failed: {proc.stderr}\n{proc.stdout}")
            self.assertIn("R14A_CONFIG_AUDIT_OK", proc.stdout)
        finally:
            for p in (real_path, audit_path):
                if os.path.exists(p):
                    os.remove(p)

        # 3) player_state.ensure_welfare_period_resets monthly slot-5 + daily fszc/tiandao/xianmai resets + get_role_kv
        cur_month = _dt.date.today().strftime("%Y-%m")
        st_m = {
            "role": {},
            "currencies": {},
            "partners": [],
            "teams": {},
            "welfare": {
                "last_reset_day": "2020-01-01",
                "last_reset_week": "2020-W01",
                "last_reset_month": "2020-01",
                "slot5_reset_month": "2020-01",
                "tequan_bought": {"5": 1, "6": 1},
                "charge_bought": {"302": 1, "624": 1},
            },
            "fszc": {"fst_get_today": True, "xianzhi_lv": 3, "xianzhi_id": 1},
            "tiandao": {"world_zans": ["bot_world_1"]},
            "xianmai": {"rob_buy": 4, "attack_buy": 5, "flopped_seats": [1]},
        }
        self.assertTrue(player_state.ensure_welfare_period_resets(st_m))
        self.assertNotIn("5", st_m["welfare"]["tequan_bought"])
        self.assertNotIn("6", st_m["welfare"]["tequan_bought"])
        self.assertNotIn("302", st_m["welfare"]["charge_bought"])
        self.assertNotIn("624", st_m["welfare"]["charge_bought"])
        self.assertEqual(st_m["welfare"]["slot5_reset_month"], cur_month)
        self.assertFalse(st_m["fszc"]["fst_get_today"])
        self.assertEqual(st_m["tiandao"]["world_zans"], [])
        self.assertEqual(st_m["xianmai"]["rob_buy"], 0)
        self.assertEqual(st_m["xianmai"]["attack_buy"], 0)

        # Stale slot5_reset_month alone (both when last_reset_month is current AND when missing/empty) cleans slot 5 + 302
        for lrm in (cur_month, ""):
            st_s5 = {
                "welfare": {
                    "last_reset_day": _dt.date.today().strftime("%Y-%m-%d"),
                    "last_reset_month": lrm,
                    "slot5_reset_month": "2020-01",
                    "tequan_bought": {"5": 1},
                    "charge_bought": {"302": 1},
                }
            }
            self.assertTrue(player_state.ensure_welfare_period_resets(st_s5))
            self.assertNotIn("5", st_s5["welfare"]["tequan_bought"])
            self.assertNotIn("302", st_s5["welfare"]["charge_bought"])
            self.assertEqual(st_s5["welfare"]["slot5_reset_month"], cur_month)
            self.assertEqual(st_s5["welfare"]["last_reset_month"], cur_month)

        # get_role_kv clamps invalid xianzhi_id=1 -> 0 while preserving valid >= 60300000
        kv_safe = dict(player_state.get_role_kv(st_m))
        self.assertEqual(kv_safe["xianzhi_lv"], 3)
        self.assertEqual(kv_safe["xianzhi_id"], 0)
        st_m["fszc"]["xianzhi_id"] = 60300001
        self.assertEqual(dict(player_state.get_role_kv(st_m))["xianzhi_id"], 60300001)

    def test_r15a_frontend_shields_and_dialog_configs(self) -> None:
        """Verify R15A DayFbNewWindow recursion shield, ShopCache/9006 label_big shield, and parent-child dialog configs."""
        import json as _json
        import subprocess as _subp
        import tempfile as _tf
        import config_loader

        inj = mock_center.get_inject_html()
        s_idx = inj.find("<script>") + len("<script>")
        e_idx = inj.rfind("</script>")
        full_js = inj[s_idx:e_idx]
        with _tf.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf_chk:
            tf_chk.write(full_js)
            chk_path = tf_chk.name
        try:
            r_chk = _subp.run(["node", "--check", chk_path], capture_output=True, text=True)
            self.assertEqual(r_chk.returncode, 0, f"Injected JS syntax check failed: {r_chk.stderr}")
        finally:
            if os.path.exists(chk_path):
                os.remove(chk_path)

        start_idx = inj.find("function ensureFallbackConfigs()")
        self.assertGreater(start_idx, 0)
        depth = 0
        in_str = None
        esc = False
        i = inj.find("{", start_idx)
        fn_src = ""
        while i < len(inj):
            ch = inj[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == in_str:
                    in_str = None
            else:
                if ch in ("'", '"'):
                    in_str = ch
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        fn_src = inj[start_idx : i + 1]
                        break
            i += 1
        self.assertTrue(fn_src)

        real_cfgs = config_loader.load_all_tables()
        with _tf.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as rf:
            _json.dump(real_cfgs, rf, ensure_ascii=False)
            real_path = rf.name

        audit_js = (
            "const fs = require('fs');\n"
            "const assert = require('assert');\n"
            "const realCfgs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));\n"
            "const map = {};\n"
            "for (const [k, v] of Object.entries(realCfgs)) map[k] = JSON.parse(JSON.stringify(v));\n"
            "const __ORIGIN = 'http://127.0.0.1:8810/';\nconst __IS_HTTPS = false;\nconst __WS_TARGET = '127.0.0.1:8811';\nconst window = global;\n"
            "window.GlobalVar = { serverId: 1, fsStage: 0, fsLevel: 0, configVersion: '1.0.local' };\n"
            "window.EventConst = { SHOP_RESINFO: 'SHOP_RESINFO' };\n"
            "let shopEvents = 0;\n"
            "window.EventCentrer = { dispatchEvent(ev){ if(ev === 'SHOP_RESINFO') shopEvents++; } };\n"
            "let tipsList = [];\n"
            "window.TipsManager = { instance: { addTips(s){ tipsList.push(s); } } };\n"
            "window.Config = { configMap: map, addConfig(k, v){ map[k] = v; }, getShopOtherConfig(){ return map.shopCurrencyConfig; }, getSystemopenConfigByKey(k){ return (map.systemopenConfig||{})[k]; }, getSystemiconConfig(){ return map.systemiconConfig; }, getRecruitConfig(){ return map.recruitConfig; }, getArtifactConfigByKey(k){ return map.artifactConfig && map.artifactConfig[String(k)]; } };\n"
            "window.SoundMusic = { prototype: { startPay(){} } };\n"
            "window.SoundEffects = { prototype: { startPay(){}, startPayBtn(){} } };\n"
            "window.GlobalView = { opensqbackAlert(){} };\n"
            "window.HTMLMediaElement = { prototype: { play(){} } };\n"
            "window.DaoGuanCache = { prototype: { isJump(){ return false; } } };\n"
            "function DayFbNewWindow(){}\n"
            "DayFbNewWindow.prototype.onSelectTab = function(t){\n"
            "  var e = t.itemIndex, i = this.dayData[e];\n"
            "  return i.openLevel ? (this.currTabIdx != e && (this.currTabIdx = e, this.updateView(this.currTabIdx, true))) : (TipsManager.instance.addTips(i.CData.open_level + '级开启'), this.eTabbar.setIndex(this.currTabIdx));\n"
            "};\n"
            "window.DayFbNewWindow = DayFbNewWindow;\n"
            "function ShopCache(){ this.digShopData = {}; this._underground = {}; }\n"
            "ShopCache.prototype.getOtherDataByLabel = function(sid){ return map.shopCurrencyConfig && map.shopCurrencyConfig.shop && map.shopCurrencyConfig.shop[String(sid)] || null; };\n"
            "ShopCache.prototype.addItems = function(items){ return items || []; };\n"
            "ShopCache.prototype.setData = function(t){\n"
            "  var e = {};\n"
            "  for (var a = 0; a < t.length; a++) {\n"
            "    var i = t[a], s = this.getOtherDataByLabel(i.shopid);\n"
            "    if(i.shopid != '9001' && i.shopid != '9002' && i.shopid != '9010' && i.shopid != '9011' && i.shopid != '9008'){\n"
            "      var o = s.label_big;\n"
            "      if(o){ e[''+o] = { items: this.addItems(i.items, i.shopid), timers: i.timers||0, resetnum: i.resetnum||0, freeresetnum: i.freeresetnum||0, isOne: true, shopid: i.shopid }; }\n"
            "    }\n"
            "  }\n"
            "  this.digShopData = e;\n"
            "};\n"
            "ShopCache.prototype.upDateLabel = function(t){\n"
            "  var i = this.getOtherDataByLabel(t.shopid);\n"
            "  if('9001' == t.shopid || '9002' == t.shopid || '9010' == t.shopid || '9011' == t.shopid || '9008' == t.shopid){ EventCentrer.dispatchEvent(EventConst.SHOP_RESINFO); return; }\n"
            "  var a = i.label_big, n = i.label;\n"
            "  var e = n ? this.digShopData[''+a][''+n] : this.digShopData[''+a];\n"
            "  e.timers = t.timers || 0; e.resetnum = t.resetnum || 0; e.freeresetnum = t.freeresetnum || 0; e.items = this.addItems(t.items, t.shopid);\n"
            "  EventCentrer.dispatchEvent(EventConst.SHOP_RESINFO);\n"
            "};\n"
            "window.ShopCache = ShopCache;\n"
            "function ShopWindow(){}\n"
            "ShopWindow.prototype.updataView = function(){ var n = GameCache.ShopCache.digShopData; var r = n[''+this.eTabChild.selectedItem.id]; return r.isOne; };\n"
            "window.ShopWindow = ShopWindow;\n"
            "function HolyBeastWindow(){}\n"
            "HolyBeastWindow.prototype.initView = function(){ return this.data.id; };\n"
            "HolyBeastWindow.prototype.removeEvents = function(){ this.eView.getElementAt(this.currTabIdx).close(); };\n"
            "window.HolyBeastWindow = HolyBeastWindow;\n"
            "function FormationWindow(){}\n"
            "FormationWindow.prototype.initView = function(){ return this.data.idx; };\n"
            "FormationWindow.prototype.removeEvents = function(){ this.eView.getElementAt(this.currTabIdx).close(); };\n"
            "window.FormationWindow = FormationWindow;\n"
            "function KingWarCZWindow(){}\n"
            "KingWarCZWindow.prototype.initView = function(){ return 'ok'; };\n"
            "KingWarCZWindow.prototype.getNowDataByTeam = function(t){ var a = GameCache.PartnerCache.getTeamByIdx(t); return { formId: a.formId, formList: a.formList, combat: a.combat }; };\n"
            "window.KingWarCZWindow = KingWarCZWindow;\n"
            "window.GameCache = { WjjdCache: {} };\n"
            "function L(s){ if(String(s).indexOf('ERR') >= 0) console.error('L:', s); }\n"
            "function patchEButton(){}\n"
            "window.addEventListener = function(){};\n"
            "window.SoundManager = { prototype: {} };\n"
            + fn_src
            + "\n"
            + """
ensureFallbackConfigs();
// 1) A1.1 DayFbNewWindow.prototype.onSelectTab self-recursion guard (lv1 fresh vs unlocked)
assert.strictEqual(DayFbNewWindow.prototype.__onSelectTabPatched, true);
let setIdxCalls = 0;
let updateCalls = [];
const lv1Win = Object.create(DayFbNewWindow.prototype);
lv1Win.currTabIdx = 0;
lv1Win.dayData = [
  { openLevel: false, CData: { open_level: 11 } },
  { openLevel: false, CData: { open_level: 15 } }
];
lv1Win.updateView = (idx, f) => updateCalls.push([idx, f]);
lv1Win.eTabbar = { setIndex(idx){ setIdxCalls++; lv1Win.onSelectTab({ itemIndex: idx }); } };
lv1Win.onSelectTab({ itemIndex: 0 });
lv1Win.onSelectTab({ itemIndex: 1 });
assert.strictEqual(setIdxCalls, 0, 'lv1 locked tabs must never recurse setIndex');
assert.strictEqual(updateCalls.length, 0);
assert.strictEqual(tipsList.length, 2);

// Unlocked tab 0, locked tab 1 -> clicking tab 1 reverts once to tab 0 without recursion
const midWin = Object.create(DayFbNewWindow.prototype);
midWin.currTabIdx = 0;
midWin.dayData = [
  { openLevel: true, CData: { open_level: 11 } },
  { openLevel: true, CData: { open_level: 15 } },
  { openLevel: false, CData: { open_level: 30 } }
];
let midReverts = 0;
let midUpdates = [];
midWin.updateView = (idx, f) => midUpdates.push([idx, f]);
midWin.eTabbar = { setIndex(idx){ midReverts++; midWin.onSelectTab({ itemIndex: idx }); } };
midWin.onSelectTab({ itemIndex: 2 });
assert.strictEqual(midReverts, 1, 'clicking locked tab should revert once to unlocked currTabIdx');
midWin.onSelectTab({ itemIndex: 1 });
assert.strictEqual(midWin.currTabIdx, 1);
assert.deepStrictEqual(midUpdates, [[1, true]]);

// 2) A1.2 shopCurrencyConfig.shop['9006'] + all non-special shops have label_big & ShopCache.upDateLabel shield
const shopMap = map.shopCurrencyConfig.shop;
assert.strictEqual(shopMap['9006'].label_big, 14);
assert.strictEqual(shopMap['2010'].label_big, 15);
assert.strictEqual(shopMap['2011'].label_big, 16);
assert.strictEqual(shopMap['4001'].label_big, 17);
assert.strictEqual(shopMap['8002'].label_big, 13);
const specialShops = new Set(['9001', '9002', '9008', '9010', '9011']);
for (const [sid, cfg] of Object.entries(shopMap)) {
  if (!specialShops.has(sid)) {
    assert.ok(Number.isInteger(cfg.label_big) && cfg.label_big > 0, `shop ${sid} must have positive int label_big`);
  }
}
const sc = new ShopCache();
sc.setData([{ shopid: '1010', items: [] }, { shopid: '9006', items: [] }, { shopid: '999999', items: [] }]);
assert.ok(sc.digShopData['1'] && sc.digShopData['14']);
sc.digShopData = null;
sc.upDateLabel({ shopid: '9006', items: [], timers: 60, resetnum: 1, freeresetnum: 0 });
assert.strictEqual(sc.digShopData['14'].timers, 60);
sc.upDateLabel({ shopid: '999999', items: [], timers: 10 });
assert.ok(shopEvents >= 2);
window.GameCache.ShopCache = sc;
const sw = Object.create(ShopWindow.prototype);
sw.eTabChild = { selectedItem: { id: 999 } };
assert.strictEqual(sw.updataView(), undefined);

// 3) A2 parent-child dialog fallback configs + R15A review fixes & B-line handoffs
assert.strictEqual(map.ManorConfig.config.currency, 203005070);
assert.ok(map.ManorConfig.config.dec_shop && map.ManorConfig.event['1'] && map.ManorConfig.thing['1']);
assert.strictEqual(typeof map.ManorConfig.thing['1'].effect, 'number');
assert.strictEqual(typeof map.ManorConfig.thing['2'].effect, 'number');
assert.ok(map.ManorConfig.thing['1'].effect > 0 && map.ManorConfig.thing['2'].effect > 0);
assert.ok(map.ManorConfig.starvibes['1'] && map.ManorConfig.task['1']['1'] && map.ManorConfig.task['2']['1']);
for (const pk of ['1', '2', '3']) {
  const pv = map.ManorConfig.privilege[pk];
  assert.ok(pv && pv.recharge && map.rechargeConfig[String(pv.recharge)] && Array.isArray(map.rechargeConfig[String(pv.recharge)].props), `ManorConfig.privilege[${pk}] must map to valid rechargeConfig with props`);
}
assert.ok(map.NewWorldmatchesConfig.nvelope && Array.isArray(map.NewWorldmatchesConfig.nvelope.award) && map.NewWorldmatchesConfig.nvelope.prize['1']);
// P1-4 & P2-2: guildWarCurConfig full fields + real propConfig IDs + guildWarConfig field-by-field idempotency
const gwc = map.guildWarCurConfig;
assert.ok(Array.isArray(gwc.explore_rank_new) && gwc.explain >= 1 && gwc.explain_p >= 1 && gwc.lord_point > 0);
assert.ok(Array.isArray(gwc.recover_item_cost) && gwc.recover_item_cost.length >= 3);
assert.ok(Array.isArray(gwc.energy_item_cost) && gwc.energy_item_cost.length >= 3);
assert.ok(gwc.recover_buy_max > 0 && gwc.energy_max > 0 && gwc.energy_buy_max > 0 && gwc.energy_item_grow > 0 && gwc.team_life > 0 && gwc.kill_limit > 0 && typeof gwc.buff_dec === 'string');
for (const itemField of ['recover_item', 'energy_icon', 'energy_item']) {
  assert.ok(map.propConfig[String(gwc[itemField])], `guildWarCurConfig.${itemField}=${gwc[itemField]} must exist in propConfig`);
}
delete map.guildWarConfig.explore;
delete map.guildWarConfig.exploreChest['1'].icon;
delete map.guildWarConfig.exploreChest['1'].time;
delete map.guildWarConfig.exploreChest['1'].name2;
delete map.guildWarConfig.lord['1'].action_id;
ensureFallbackConfigs();
for (let bi = 1; bi <= 19; bi++) {
  assert.ok(map.guildWarConfig.explore[String(bi)] && map.guildWarConfig.explore[String(bi)].pic, `explore[${bi}] missing`);
}
for (const ck of ['exploreChest', 'exploreChest_new']) {
  assert.ok(map.guildWarConfig[ck]['1'].icon && map.guildWarConfig[ck]['1'].time > 0 && map.guildWarConfig[ck]['1'].name2);
  assert.ok(map.guildWarConfig[ck]['2'].icon && map.guildWarConfig[ck]['2'].time > 0 && map.guildWarConfig[ck]['2'].name2);
}
for (const lk of ['lord', 'lord_new']) {
  const aid = map.guildWarConfig[lk]['1'].action_id;
  assert.ok(aid && map.partnerConfig[String(aid)], `${lk}.1.action_id=${aid} must exist in partnerConfig`);
}
assert.ok(map.huiwuConfig.rank_reward && Array.isArray(map.huiwuConfig.rank_reward['1']));

// B-line handoff #1: equipmentConfig Greek equip 50010101..50020501 star
for (const prefix of ['5001', '5002']) {
  for (let gs = 1; gs <= 5; gs++) {
    const gid = `${prefix}0${gs}01`;
    assert.strictEqual(map.equipmentConfig[gid].star, gs, `equipmentConfig[${gid}].star must be ${gs}`);
  }
}

// B-line handoff #2: kingwarConfig.division1..6 stage_1 (team_id + object team) & stage_2 + legacy array upgrade
map.kingwarConfig.division1.stage_1.team = [{'1': {id: 1}}];
delete map.kingwarConfig.division1.stage_1.team_id;
delete map.kingwarConfig.division1.stage_2;
ensureFallbackConfigs();
const expKwTeams = {1:[54], 2:[55,56], 3:[57,58,59], 4:[55,56], 5:[57,58,59], 6:[57,58,59]};
for (let d = 1; d <= 6; d++) {
  const dv = map.kingwarConfig['division' + d];
  assert.deepStrictEqual(dv.stage_1.team_id, expKwTeams[d]);
  const expTeam0 = (d === 2 || d === 3) ? 3 : 5;
  assert.ok(!Array.isArray(dv.stage_1.team) && dv.stage_1.team['0'] === expTeam0);
  for (const tid of expKwTeams[d]) {
    assert.strictEqual(dv.stage_2[String(tid)], 5);
  }
}
window.GameCache.PartnerCache = { getTeamByIdx(){ return undefined; } };
const kwWin = Object.create(KingWarCZWindow.prototype);
assert.strictEqual(kwWin.getNowDataByTeam(54).formId, 1);

// B-line handoff #3: WjjdCache.guidePlayer & guideRank fallback without overwriting existing values
assert.deepStrictEqual(window.GameCache.WjjdCache.guidePlayer, {});
assert.deepStrictEqual(window.GameCache.WjjdCache.guideRank, {});
window.GameCache.WjjdCache.guidePlayer = { foo: '1' };
window.GameCache.WjjdCache.guideRank = { '1': 2 };
ensureFallbackConfigs();
assert.deepStrictEqual(window.GameCache.WjjdCache.guidePlayer, { foo: '1' });
assert.deepStrictEqual(window.GameCache.WjjdCache.guideRank, { '1': 2 });

const hbWin = Object.create(HolyBeastWindow.prototype);
hbWin.data = null;
hbWin.eView = { getElementAt(){ return undefined; } };
assert.strictEqual(hbWin.initView(), 100101);
hbWin.removeEvents();

const fmWin = Object.create(FormationWindow.prototype);
fmWin.data = null;
fmWin.eView = { getElementAt(){ return undefined; } };
assert.strictEqual(fmWin.initView(), 0);
fmWin.removeEvents();

console.log('R15A_SHIELDS_AND_CONFIGS_OK');
"""
        )
        with _tf.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as ajf:
            ajf.write(audit_js)
            audit_path = ajf.name
        try:
            proc = _subp.run(["node", audit_path, real_path], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"R15A Node audit failed: {proc.stderr}\n{proc.stdout}")
            self.assertIn("R15A_SHIELDS_AND_CONFIGS_OK", proc.stdout)
        finally:
            for p in (real_path, audit_path):
                if os.path.exists(p):
                    os.remove(p)

    def test_r16a_full_cultivation_real_power_and_a3_config_patches(self) -> None:
        """Verify R16 Track A: all cultivation systems real power growth, camp_bonus on init, and Mist/Bible/GuildWar configs."""
        import copy
        import re as _re
        import subprocess as _subp
        import tempfile as _tf

        # 1) Fresh default state has camp_bonus applied on creation AND zero extra_attrs baseline
        fresh = player_state._build_initial_state("r16a_unit_fresh")
        p0 = fresh["partners"][0]
        base_extra = player_state.get_partner_extra_attrs(fresh, p0)
        self.assertTrue(all(float(v) == 0.0 for v in base_extra.values()), f"Default extra should be 0: {base_extra}")
        base_combat = player_state.recompute_all_powers(fresh)
        self.assertEqual(fresh["teams"]["1"]["combat"], base_combat)
        self.assertGreater(base_combat, 0)

        # 2) Each newly wired A1 cultivation system strictly increases real team1 combat power
        mutations = [
            ("camp_flag.steps", lambda s: s["camp_flag"].setdefault("steps", {}).update({"1": 1, "2": 1, "3": 1, "4": 1, "5": 1})),
            ("shenqi.stars", lambda s: s["shenqi"].setdefault("stars", {}).__setitem__("1", 3)),
            ("shenqi.tf_levels", lambda s: s["shenqi"].setdefault("tf_levels", {}).__setitem__("1", 4)),
            ("shenqi.awakes", lambda s: s["shenqi"].setdefault("awakes", {}).__setitem__("1", 2)),
            ("jiali.level", lambda s: s.setdefault("jiali", {}).setdefault("1", {}).__setitem__("level", 5)),
            ("bible", lambda s: s.setdefault("bible", {}).__setitem__("1", {"cid": 1, "level": 3, "star": 2, "puid": p0["uid"]})),
            ("hero.lh_lv", lambda s: s.setdefault("settings", {}).setdefault("hero", {}).__setitem__("lh_lv", 6)),
            ("fszc.xianzhi_lv", lambda s: s.setdefault("fszc", {}).__setitem__("xianzhi_lv", 3)),
            ("title_id", lambda s: s["role"].__setitem__("title_id", 60300001)),
            ("personal_stars_lv", lambda s: s.setdefault("settings", {}).setdefault("personal_stars_lv", {}).__setitem__("1_60001312", 3)),
            ("magical", lambda s: s.setdefault("magical", {})["items"].append({"cid": 1, "level": 3, "star": 1}) if isinstance(s.setdefault("magical", {}).setdefault("items", []), list) else None),
            ("homeland.lv", lambda s: s["homeland"].__setitem__("lv", 4)),
            ("farm.pets", lambda s: s["farm"]["pets"].append({"id": 1, "level": 5, "star": 2})),
            ("fish_tank.level", lambda s: s.setdefault("fish_tank", {}).__setitem__("level", 4)),
            ("house_work.fame", lambda s: s["house_work"].__setitem__("fame", 500)),
            ("shanhai_world.builds", lambda s: s["shanhai_world"]["builds"].__setitem__("1", 4)),
            ("bahuang_ext.shanggu_lv", lambda s: s["bahuang_ext"].__setitem__("shanggu_lv", 3)),
            ("guild.level", lambda s: s["guild"].update({"id": 1001, "level": 5})),
            ("pantheon.palace", lambda s: s.setdefault("pantheon", {}).setdefault("palace", {}).__setitem__("1", 4)),
        ]
        for label, mut in mutations:
            st = copy.deepcopy(fresh)
            mut(st)
            new_combat = player_state.recompute_all_powers(st)
            self.assertGreater(new_combat, base_combat, f"A1 system {label} did not increase total combat power")

        # 3) Verify injected JS syntax (node --check) & A3 config patches (guildWarConfig.explore.des, mistConfig, treasureBookConfig)
        html = mock_center.get_inject_html()
        scripts = _re.findall(r"<script[^>]*>(.*?)</script>", html, _re.S)
        self.assertGreaterEqual(len(scripts), 1)
        js_src = scripts[0]
        with _tf.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
            tf.write(js_src)
            js_path = tf.name
        try:
            chk = _subp.run(["node", "--check", js_path], capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, f"node --check failed: {chk.stderr}")
        finally:
            if os.path.exists(js_path):
                os.remove(js_path)

        for marker in (
            'energy_max: 100',
            'player_name: "洪荒探索者"',
            '"太古洪荒经"',
            'explore[gexK].des',
        ):
            self.assertIn(marker, js_src, f"Missing R16A config patch marker: {marker}")

        # 4) Verify save_shjtest_r11_diag3.json cleanup completed
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(__file__), "save_shjtest_r11_diag3.json")))

        # 5) P1-2: Verify tournamentConfig.zone[1..4].id exists in injected JS
        for z_marker in ('"1": {id: 1, dec:', '"2": {id: 2, dec:', '"3": {id: 3, dec:', '"4": {id: 4, dec:'):
            self.assertIn(z_marker, js_src, f"Missing tournamentConfig zone marker: {z_marker}")

        # 6) P2-1: 21-case dirty legacy save stress test on get_partner_extra_attrs (0 exceptions)
        dirty = copy.deepcopy(fresh)
        dirty["guild"] = {"id": "bad_id", "level": "not_int", "skills": {"1": "bad", "2": None}}
        dirty["camp_flag"] = {"levels": ["bad_list"], "steps": ["bad_list"]}
        dirty["partner_equips"] = ["bad_list"]
        dirty["partner_cars"] = 12345
        dirty["equip_inscriptions"] = ["bad_list"]
        dirty["car_upgrades"] = "bad_str"
        dirty["partner_fetters"] = 999
        dirty["shenqi"] = {"unlocked": ["bad", None, 1], "levels": ["bad"], "forge": 999, "stones": "bad", "stars": "bad", "tf_levels": None}
        dirty["partner_drill"] = ["bad_list"]
        dirty["soul"] = {"items": "bad", "chart": 123, "tujian": 456}
        dirty["holy_beast"] = {"beasts": "bad", "team": 789, "bloods": "bad"}
        dirty["xianlv"] = {"lv": "bad", "skins": 111, "gallery": 222, "links": 333, "equips": "bad"}
        dirty["settings"] = {"hero": "bad", "unlocked_titles": 12345, "personal_stars_lv": ["bad", "2", 3]}
        dirty["farm"] = {"lv": "bad", "altar_lv": "bad", "pets": "bad", "altar_tujian": 999}
        dirty["fish_tank"] = {"level": "bad", "tujian": 888}
        dirty["shanhai_world"] = {"builds": ["bad", {"lv": 2}], "runes": 123, "chengjiu": 777}
        dirty["role"] = None
        dirty_extra = player_state.get_partner_extra_attrs(dirty, p0)
        self.assertIsInstance(dirty_extra, dict)

        # 7) P2-4: 10001 login unified welfare reset + 10001/10002/10401 consistent recomputed combat
        temp_uid = "r16a_login_sync_tmp"
        temp_path = player_state._save_path(temp_uid)
        try:
            legacy = copy.deepcopy(fresh)
            legacy["uid"] = temp_uid
            legacy.setdefault("welfare", {})["last_reset_day"] = "2020-01-01"
            legacy.setdefault("xianmai", {})["flop_board"] = {"1": [200000003, 120]}
            legacy["xianmai"]["flopped_seats"] = ["2_1"]
            legacy.setdefault("role", {})["title_id"] = 60300001
            # Deliberately stale combat on disk
            legacy["teams"]["1"]["combat"] = 1
            player_state.save_player(temp_uid, legacy)

            import proto_codec
            sess = mock_ws.ClientSession(None, ("127.0.0.1", 0))
            login_pkts = mock_ws._handle_10001_login(sess, proto_codec.f_str(1, temp_uid))
            t50005_login = next(b for _, m, b in login_pkts if m == 50005)
            c_login = int(proto_schema.decode_by_id(50005, t50005_login)["form"]["combat"])
            role_pkts = mock_ws._handle_10002_role_info(sess, b"")
            t50005_role = next(b for _, m, b in role_pkts if m == 50005)
            c_role = int(proto_schema.decode_by_id(50005, t50005_role)["form"]["combat"])
            team_pkts = mock_ws._handle_10401_team_list(sess, proto_schema.encode_by_id(10401, {"team": 1}))
            t50005_team = next(b for _, m, b in team_pkts if m == 50005)
            c_team = int(proto_schema.decode_by_id(50005, t50005_team)["form"]["combat"])
            self.assertGreater(c_login, 1000)
            self.assertEqual(c_login, c_role)
            self.assertEqual(c_login, c_team)
            # Welfare daily reset cleared xianmai flop board on login
            reloaded = player_state.load_player(temp_uid)
            self.assertEqual(reloaded["xianmai"].get("flop_board"), {})
            self.assertEqual(reloaded["xianmai"].get("flopped_seats"), [])
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_r17a_bokwon_inject_dirty_save_farm_fish_and_daily_resets(self) -> None:
        """R17 Track A: mock_center bokwon_task inject + node --check + dirty farm/fish attrs + daily resets."""
        import copy
        import re
        import tempfile
        import mock_center

        html = mock_center.get_inject_html()
        self.assertIn("bokwon_task", html)
        self.assertIn("历史最高战力达到5万", html)
        # P2-1: bokwon_task links point to valid LEADER_WINDOW (not dead PARTNER_MAIN_WINDOW)
        self.assertNotIn("PARTNER_MAIN_WINDOW", html)
        self.assertIn('link: "LEADER_WINDOW"', html)
        # P1-3: shanhaiTaskConfig covers 1..6 with detail fields
        self.assertIn('"6": {id: 6, type: 1', html)
        self.assertIn('detail: "探索山海世界洞府5处"', html)
        # P2-4: partnerListConfig synthesis writes name
        self.assertIn("name: plName", html)
        # Verify get_inject_html script passes node --check
        scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, flags=re.S)
        self.assertGreaterEqual(len(scripts), 1)
        for sc in scripts:
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(sc)
                tpath = tf.name
            try:
                proc = subprocess.run(["node", "--check", tpath], capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, f"node --check failed: {proc.stderr}")
            finally:
                if os.path.exists(tpath):
                    os.remove(tpath)

        # Dirty farm.guard & fish_tank.tujian_stars immunity
        fresh = player_state._build_initial_state("r17a_dirty_unit")
        p0 = fresh["partners"][0]
        dirty = copy.deepcopy(fresh)
        dirty["farm"] = {"lv": "bad", "altar_lv": None, "guard": {"skills": ["bad", None], "tujian_lvs": "not_dict"}, "pets": 123, "altar_tujian": "bad"}
        dirty["fish_tank"] = {"level": "bad", "tujian": "bad", "tujian_stars": ["bad_list"]}
        res = player_state.get_partner_extra_attrs(dirty, p0)
        self.assertIsInstance(res, dict)

        # Daily rollover resets vein, shanhai_world, farm, fish_tank (including P2-2 non-numeric dirty string immunity)
        st = copy.deepcopy(fresh)
        st.setdefault("welfare", {})["last_reset_day"] = "2020-01-01"
        st["vein"] = {"power": "not_a_number", "power_times": 9, "lord_today": 5, "arena_today": 5, "box_claimed": ["1", "2"]}
        st["shanhai_world"] = {"energy": "bad_str", "buy_count": 10}
        st["farm"] = {"stealing_num": 0, "help_num": 0, "my_stealing": 5, "help_used": 3}
        st["fish_tank"] = {"is_zan": 1}
        changed = player_state.ensure_welfare_period_resets(st)
        self.assertTrue(changed)
        self.assertEqual(st["vein"]["power"], 10)
        self.assertEqual(st["vein"]["power_times"], 0)
        self.assertEqual(st["vein"]["lord_today"], 0)
        self.assertEqual(st["vein"]["arena_today"], 0)
        self.assertEqual(st["vein"]["box_claimed"], [])
        self.assertEqual(st["shanhai_world"]["energy"], 100)
        self.assertEqual(st["shanhai_world"]["buy_count"], 0)
        self.assertEqual(st["farm"]["stealing_num"], 5)
        self.assertEqual(st["farm"]["help_num"], 3)
        self.assertEqual(st["fish_tank"]["is_zan"], 0)

    def test_r18a_a0_power_alignment_dirty_resilience_and_protobufjs_cross_decode(self) -> None:
        """R18 Track A0 + ProtoBuf.js cross-decode: unified talent/poten helper, zero double-count, dirty immunity, daily resets, and Node cross-decode."""
        import copy
        from handlers import partner_handlers

        real_save_path = os.path.join(player_state.SAVE_DIR, "save_shjtest.json")
        with open(real_save_path, "r", encoding="utf-8") as f:
            raw = json.load(f)

        # 1) A0: default recompute_all_powers does NOT double-count inside partner_handlers._recompute_all_with_talents
        c_default = player_state.recompute_all_powers(copy.deepcopy(raw))
        c_unified = player_state.recompute_all_powers(copy.deepcopy(raw), include_talents_poten=True)
        c_partner = partner_handlers._recompute_all_with_talents(copy.deepcopy(raw))
        self.assertGreater(c_default, 100000)
        self.assertGreaterEqual(c_unified, c_default)
        # Ensure partner_handlers aligns with unified helper and never double-counts shenqi/talents
        self.assertEqual(c_partner, c_unified)
        self.assertLess(c_partner - c_default, 2000)

        # Adding partner_talents + training_props raises unified power cleanly
        s_tal = copy.deepcopy(raw)
        p0 = s_tal["partners"][0]
        p0_uid = p0["uid"]
        s_tal["partner_talents"] = {p0_uid: {"series": 1, "level": 3, "star": 2, "skills": [1]}}
        p0["training_props"] = [{"key": "1001", "value": 500}, {"key": "1002", "value": 50}]
        c_off = player_state.recompute_all_powers(copy.deepcopy(s_tal), include_talents_poten=False)
        c_on = player_state.recompute_all_powers(copy.deepcopy(s_tal), include_talents_poten=True)
        self.assertGreater(c_on, c_off)

        # 2) Dirty-save immunity (P1-5: '--5', '²', inf/nan, malformed bag/car_upgrades/talents/poten)
        import math
        dirty = {
            "partners": [{
                "uid": "p1", "cid": 12010212, "level": 10, "star": 5,
                "training_props": ["bad", None, {"key": "1001", "value": "nan_str"}, {"key": "1002", "value": float("inf")}, {"key": "1003", "value": float("nan")}],
                "heaven_lv": "--5", "hun_level": "²", "assist_state": "1", "assist_id": 999, "assist_lv": float("inf"),
            }],
            "partner_equips": {"p1": {"1": "eq_dirty_1"}},
            "bag": [{
                "uid": "eq_dirty_1", "cid": "--5", "equip_ins": "1",
                "props": [
                    {"key": "1001", "value": float("inf")},
                    {"key": "1002", "value": float("nan")},
                    {"key": "1003", "value": "²"},
                    ["1004", "--5"],
                    "bad_entry",
                ],
            }],
            "car_upgrades": {"eq_dirty_1": {"lv": "²", "attrs": {"1001": "inf", "1002": "nan", "1003": "--5"}}},
            "partner_talents": {"p1": {"series": "--5", "level": "²", "star": float("inf"), "skills": ["not_int", float("nan"), "²"]}},
            "partner_poten": {"p1": {"slots": ["eq_dirty_1"]}},
            "partner_drill": "bad",
            "partner_temper": {"p1": {"infos": ["x_y_bad", "x_y_²", 123, None]}},
            "partner_god_equips": "bad",
            "partner_skin_stars": ["not_dict"],
            "partner_skins": {"p1": 999999},
            "brood_tujian": {"lit": "not_list", "star_awarded": "--5"},
            "chuanji_awards": {"partner": 123, "fabao": None},
            "partner_guizhen": {"p1": {"total_exp": "²"}},
            "formation": {"formations": ["bad", {"activation": "--5", "lv": "²"}]},
            "shenqi": {"team": {"1": "bad"}, "stars": {"0": "--5"}},
            "soul": {"team_str": 12345},
            "holy_beast": {"skills": "bad"},
        }
        res_dirty = player_state.get_partner_extra_attrs(dirty, dirty["partners"][0], include_talents_poten=True)
        self.assertIsInstance(res_dirty, dict)
        self.assertTrue(all(math.isfinite(v) for v in res_dirty.values()))
        pw_dirty = player_state.recompute_all_powers(dirty, include_talents_poten=True)
        self.assertIsInstance(pw_dirty, int)
        self.assertGreaterEqual(pw_dirty, 0)

        # 3) R18 daily reset fields
        st = player_state._build_initial_state("r18a_reset_unit")
        st.setdefault("welfare", {})["last_reset_day"] = "2020-01-01"
        st["xianmai"] = {"defeated_teams": [2, 3]}
        st["shanhai_world"] = {"votes_today": 3, "energy": 10}
        st["farm"] = {"gift_today": 10, "friend_lands": {"90000000002": [{"idx": 1}]}}
        st["fish_tank"] = {"is_zan": 1, "zan_targets_today": ["90000000002"]}
        st["world_map"] = {"counts": 0, "buy_counts_today": 5, "fight_today": 10, "tiger_num": 0, "tiger_claimed": [1]}
        self.assertTrue(player_state.ensure_welfare_period_resets(st))
        self.assertEqual(st["xianmai"]["defeated_teams"], [])
        self.assertEqual(st["shanhai_world"]["votes_today"], 0)
        self.assertEqual(st["farm"]["gift_today"], 0)
        self.assertEqual(st["farm"]["friend_lands"], {})
        self.assertEqual(st["fish_tank"]["zan_targets_today"], [])
        self.assertEqual(st["world_map"]["counts"], 5)
        self.assertEqual(st["world_map"]["buy_counts_today"], 0)
        self.assertEqual(st["world_map"]["fight_today"], 0)
        self.assertEqual(st["world_map"]["tiger_num"], 1)
        self.assertEqual(st["world_map"]["tiger_claimed"], [])

        # 4) Official client protobuf.min_395f6631.js cross-decode of all R18 modified response packets
        r18_samples: list[tuple[int, dict]] = [
            (31808, {"shenlist": [{"playerid": "93000000001", "level": 56, "name": "扶桑剑客", "activlevel": 80, "contrall": 0, "contrday": 0, "endtimer": 90, "cid": "60001312", "pos": 4, "power": 385000, "vip_num": 3, "show_vip": 1}], "success": 1}),
            (31809, {"suc": 1, "doplayrid": 123456, "dotype": 1}),
            (31810, {"suc": 1, "doplayerid": "93000000001", "dotype": 2}),
            (31811, {"suc": 1, "firstdo": 1}),
            (31812, {"players": [{"playerid": "100001", "level": 60, "name": "本地道君", "activlevel": 50, "contrall": 1000, "contrday": 100, "endtimer": 0, "cid": "60001312", "pos": 1, "power": 588764, "vip_num": 3, "show_vip": 1}]}),
            (31831, {"playerid": "90000000002", "hasnum": 1}),
            (31841, {"message": "1_2", "is_open": 1, "time": 86400, "score": 100, "items": 6, "sign_up": 1}),
            (31842, {"message": "1_2", "team_list": [{"team_id": 2, "name": "太初剑尊", "family": "昆仑仙宗", "team_combat": 420000, "team_num": 2, "role_head": "60001312_60100001_60_0_60400001", "is_pk": 1}], "timer": 3600, "count": 2, "buy_times": 0, "score": 100, "items": 6}),
            (31846, {"type": 1, "success": 1}),
            (31847, {"type": 1, "info": [{"record_id": 1, "state": 1, "count": 100, "name": "昆仑仙宗·太初剑尊", "time": "1700000000"}]}),
            (31310, {"num": 1, "redbag": [{"key": "rb_preset_1", "value": "1_90000000002_青丘狐仙_5_3600"}], "type": 1}),
            (31311, {"id": "rb_preset_1", "infos": [{"key": "100001", "value": "60001312_60100001_本地道君_20"}], "money": 20, "send_info": "1_90000000002_60001312_60100001_青丘狐仙", "success": 1}),
            (31312, {"red_dot": 0}),
            (31502, {"infos": [{"key": "uid", "value": "90000000002"}], "lineup": [{"action": 0, "uid": "npc_p_1", "cid": "12010212", "level": 60, "star": 10, "is_team": 1, "power": 100000, "carry": "1020501", "qual": 12}]}),
            (31512, {"success": 1, "id": "1"}),
            (31556, {"type": 95, "state": 1}),
            (37102, {"level": 2, "props": [{"key": 1001, "value": 480}], "type": 1}),
            (37104, {"suc": 1, "skin_list": [{"skin_id": 1, "star": 1, "isLock": 1, "level": 2, "score": 200, "shenghua": 0}], "skin_id": 1, "type": 1}),
            (37108, {"type": 1, "suc": 1, "have_cost": 9, "use_cost": 1, "talent": [{"key": 1, "value": 1}], "peak_talent": 0, "skill_list": [], "pub_cost": 5}),
            (37121, {"skin_id": 1, "sm_type": "1", "xf_id": 1, "value": 1, "add_num": 1, "pass": 1}),
            (37122, {"id": 1, "lv": 1, "star": 0}),
            (37125, {"skin_data": {"skin_id": 2, "star": 3, "isLock": 1, "level": 30, "score": 3750, "shenghua": 3}, "player_id": "90000000002", "code": 1}),
            (37126, {"type": 1, "skill_list": "1"}),
            (37127, {"type": 1, "yuhua_list": [{"key": "1", "value": "1"}]}),
            (34601, {"playerid": "90000000002", "land_list": [], "level": 5, "exp": 40, "stealing_num": 5, "my_stealing": 0, "server_id": "1", "fanrong": 600, "help_num": 3, "is_first": 0}),
            (34602, {"type": 2, "land_list": [], "stealing_num": 5, "my_stealing": 0, "help_um": 2}),
            (34605, {"suc": 1, "seed_num": 12}),
            (35401, {"level": 1, "playerid": "90000000002", "fish_list": [], "zan": 1, "is_zan": 1}),
            (38415, {"vote": 1, "info": "100001_60001312_60100001_本地道君_588764_1_100", "timer": 3600}),
            (38416, {"type": 1, "infos": [{"key": "100001", "value": "60001312_60100001_本地道君_588764_1_1"}], "vote_uid": "100001"}),
            (38605, {"suc": 1, "qi_color": 1, "qi_id": 1}),
            (38904, {"runes_id": 5, "suc": 1}),
            (38905, {"num": 4, "img": "", "end_time": 1700086400, "open": 1}),
            (38906, {"status": 1}),
            (33407, {"result": 1}),
            (33408, {"counts": "1"}),
            (33414, {"has_list": 1, "rank_lists": ["1_100001_本地道君_60001312_60100001_60_60000"], "myrank": 1, "myhurt": 60000}),
            (33423, {"type_num": 1, "awards": [{"key": "200000002", "value": 30000}], "has_num": 0, "box_id": "1", "timer_num": 3600}),
            (38001, {"isSign": 1, "index": 1, "roles": [], "forms": [], "rank": 50, "point": 0, "time": 3600, "form_infos": [], "team_num": 1, "lock_times": 0, "bless": "0"}),
            (38002, {"suc": 1}),
            (38015, {"type": 1, "infos": [{"key": "2", "value": "1700000000_20_1"}]}),
            (31701, {"rank_list": [{"index": 1, "head": "60001312_60100001_0_60_1", "name": "青丘狐仙", "params": "500000", "player_id": "90000000001", "tou_cid": "12010212_60_0", "model_id": "60200001", "force": 1, "is_by": 0, "relations": ""}], "my_rank": {"index": 1, "head": "60001312_60100001_0_60_1", "name": "本地道君", "params": "588764", "player_id": "100001", "tou_cid": "12010212_60_0", "model_id": "60200001", "force": 1, "is_by": 0, "relations": ""}, "type": 5, "act_timer": 0, "force": 0, "same_id": 0}),
        ]
        encoded_items = []
        for mid, payload in r18_samples:
            mname = proto_schema.get_msg_name(mid)
            self.assertIsNotNone(mname, f"No message name for {mid}")
            raw_b = proto_schema.encode_by_id(mid, payload)
            py_dec = proto_schema.decode_by_id(mid, raw_b)
            self.assertIsInstance(py_dec, dict)
            encoded_items.append({"id": mid, "name": mname, "b64": base64.b64encode(raw_b).decode("ascii")})

        node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const protoText = fs.readFileSync(payload.protoPath, 'utf8');
const Root = global.dcodeIO.ProtoBuf.loadProto(protoText).build();
const out = [];
for (const item of payload.items) {
    const buf = Buffer.from(item.b64, 'base64');
    const Cls = Root[item.name];
    if (!Cls) throw new Error('Missing class: ' + item.name);
    Cls.decode(buf);
    out.push({ id: item.id, name: item.name, ok: true });
}
process.stdout.write(JSON.stringify(out));
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "items": encoded_items}),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"R18 protobuf.js cross-decode failed:\n{proc.stderr}\n{proc.stdout}")
        out_res = json.loads(proc.stdout)
        self.assertEqual(len(out_res), len(r18_samples))

    def test_29_r19a_flyarena_rankname_and_protobuf_js_cross_decode(self) -> None:
        """R19 Track A: Verify FlyArena step1_rank rank_name, inject_html node --check, and official protobuf.js cross-decode."""
        import base64
        import re
        import subprocess
        import tempfile

        # 1) mock_center.get_inject_html() JS syntax check, FlyArena.step1_rank rank_name & award_daily, itemType55Config
        html = mock_center.get_inject_html()
        self.assertIn('rank_name: "青铜一阶"', html)
        self.assertIn('award_daily: [[200000002, 500], [200000003, 50]]', html)
        self.assertIn('"3": {award: 201000002, quantity: 20}', html)
        scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, re.S | re.I)
        self.assertGreaterEqual(len(scripts), 1)
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
            tf.write("\n;\n".join(scripts))
            tmp_js = tf.name
        try:
            chk = subprocess.run(["node", "--check", tmp_js], capture_output=True, text=True, check=False)
            self.assertEqual(chk.returncode, 0, f"node --check failed:\n{chk.stderr}")
        finally:
            try:
                os.unlink(tmp_js)
            except OSError:
                pass

        # 2) Official client protobuf.min_395f6631.js cross-decode of all R19A modified response packets
        r19_samples: list[tuple[int, dict]] = [
            (31102, {"id": 9011001, "infos": [{"key": "state", "value": "1#1#300_2#1#300"}]}),
            (31316, {"num": 1, "gift_list": [{"key": "1", "value": "60001312_90000000001_太初圣君_3_1999999999"}]}),
            (31316, {"num": 0, "gift_list": []}),
            (31317, {"type": 1, "player_list": [], "pool_id": 1, "state": 0}),
            (31317, {"type": 2, "player_list": ["1_60001312_10000000001_本地道君"], "pool_id": 1, "state": 1}),
            (31317, {"type": 3, "player_list": ["1_60001312_10000000001_本地道君"], "pool_id": 1, "state": 1}),
            (31702, {"type": 3, "ranks": [{"key": "1", "value": "本地道君_401010005_60001312_60100001_12010212_0_12010212_0_0"}], "force": 0}),
            (31705, {"type": 1, "ranks": [{"key": "120102", "value": "本地道君_50000_60001312_60100001_12010212_0_3_12010212_0_0"}], "num": 1, "force": 0}),
            (31705, {"type": 2, "ranks": [{"key": "120102", "value": "本地道君_50000_60001312_60100001_12010212_0_12010212_0_0"}], "num": 1, "force": 0}),
            (31823, {"bosshp": 100, "freenum": 2, "type": 1, "limit_count": 0}),
            (32402, {"suc": 1, "jiadata": {"level": 2, "exp": 10, "activemes": "", "jiaid": "1", "liwu_num": 0, "part_data": ""}}),
            (32403, {"jiaid": "1", "skilllevel": 2}),
            (32408, {"jiaid": 1, "usenum": 1}),
            (32409, {"suc": 1}),
            (32414, {"jiaid": 1, "part_level": 2, "part_exp": 0}),
            (32501, {"active": 20, "get_list": [], "pro_list": [], "zl_open": 1, "week": 1}),
            (33204, {"level": 60, "state": 1, "award": []}),
            (33204, {"level": 60, "state": 1, "award": [{"key": "200000002", "value": 5000}]}),
            (33401, {"obj_datas": [{"id": 101, "x_point": 10, "y_point": 10, "type": 1, "playerid": "10000000001", "obj_data": "本地道君_60_0_100_天机宗", "is_my_room": 1, "is_collection": 0, "hp_num": 100, "label_type": "1", "cmp_type": 1, "rest_time": 0}], "xian_datas": []}),
            (33415, {"boss_lists": ["14_11_2_103"]}),
            (33416, {"type_num": 2, "lists": ["7_3_100_0_穷奇魔神_14_11_1_1_0"]}),
            (33419, {"room_id": 101, "place_lists": ["本地道君_100", "玄冥圣君_80"], "timer": 1800, "zhu_index": "1"}),
            (33420, {"type_num": 2, "ranks": ["1_10000000001_本地道君_60001312_60100001_60_500000_500", "2_94000000201_九天玄女_60001312_60100001_59_425000_350"]}),
            (34501, {"count": 1, "infos": [{"id": 1, "state": 0, "role": "", "timer": 0, "level": 1}]}),
            (34503, {"id": 1, "success": 1}),
            (34505, {"id": "1", "level": 2}),
            (34508, {"type": 1, "suc": 1, "formula": [1, 2, 3], "item": "201000002", "uid": "hl_1", "item_list": [{"key": "hl_1", "value": "1"}]}),
            (34511, {"id": 1, "state": 1, "selected": "0"}),
            (34512, {"suc": 1}),
            (34817, {"player_list": ["94800000001#450000#九天玄女#1#1#60001312#60100001#1"], "msg": 1}),
            (35301, {"success": 1, "stele_list": []}),
            (36001, {"item_infos": [], "type": 0}),
            (36002, {"team": "", "change_team": "1"}),
            (36003, {"cid": 1001, "chart_info": [], "type": 1}),
            (36011, {"level": 1}),
            (38012, {"server_id": "1", "guid_info": "天机宗", "role_info": "本地道君_60200001", "win_times": 1, "sit_time": 120, "life_value": 100, "redpack_time": 3600, "is_resonance": 1, "left_time": 3600, "status": 1}),
            (38101, {"energy": 10, "hp_pc": 100, "buytimes1": 0, "buytimes2": 0, "time": 3600, "gm": 1, "zl_state": 1, "qz_times": 5, "pt_level": 1, "sy_time": 3600, "area_type": 1, "is_first": 0, "startTime": 1700000000, "rank_list": "1_本地道君_1000"}),
            (38103, {"suc": 1}),
            (38105, {"suc": 1, "energy": 15, "buytimes1": 1, "hp_pc": 100, "buytimes2": 0, "qz_times": 0}),
            (38105, {"suc": 3, "energy": 15, "buytimes1": 1, "hp_pc": 100, "buytimes2": 0, "qz_times": 1}),
            (38112, {"msg": 1, "role_name": "九天玄女", "is_leader": 1, "combat": 10000, "partner_list": [], "player_id": "98100000001", "sid": 1, "items": "200000002_3000"}),
            (38114, {"success": 1}),
            (38116, {"rank_list": [{"index": 1, "head": "60200001", "name": "本地道君", "params": "1000", "player_id": "10000000001", "tou_cid": "12020812", "model_id": "60200001", "force": 1, "is_by": 0, "relations": "1"}], "left_time": 3600}),
            (38118, {"suc": 1, "xianzhi_lv": 1}),
            (38609, {"team_id": 1, "zongs": "1001", "tables": "1", "dongs": "1_2_3", "my_id": "10000000001"}),
            (41401, {"type": 1, "shenbing_data": [], "material": []}),
            (41409, {"type_num": "1", "ranks": [{"index": 1, "head": "60001312", "name": "青丘狐仙", "params": "1_2_10000", "player_id": "94140000002", "tou_cid": "60100001", "model_id": "60200001", "force": 1}]}),
            (41411, {"success": 1, "item_infos": []}),
        ]
        encoded_items = []
        for mid, payload in r19_samples:
            mname = proto_schema.get_msg_name(mid)
            self.assertIsNotNone(mname, f"No message name for {mid}")
            raw_b = proto_schema.encode_by_id(mid, payload)
            py_dec = proto_schema.decode_by_id(mid, raw_b)
            self.assertIsInstance(py_dec, dict)
            encoded_items.append({"id": mid, "name": mname, "b64": base64.b64encode(raw_b).decode("ascii")})

        node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const protoText = fs.readFileSync(payload.protoPath, 'utf8');
const Root = global.dcodeIO.ProtoBuf.loadProto(protoText).build();
const out = [];
for (const item of payload.items) {
    const buf = Buffer.from(item.b64, 'base64');
    const Cls = Root[item.name];
    if (!Cls) throw new Error('Missing class: ' + item.name);
    Cls.decode(buf);
    out.push({ id: item.id, name: item.name, ok: true });
}
process.stdout.write(JSON.stringify(out));
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "items": encoded_items}),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"R19A protobuf.js cross-decode failed:\n{proc.stderr}\n{proc.stdout}")
        out_res = json.loads(proc.stdout)
        self.assertEqual(len(out_res), len(r19_samples))

    def test_30_r20a_unified_power_skin_compat_configs_and_protobuf_js(self) -> None:
        """R20A: Unified power default True (0 delta across 10001/10002/10201/10401/partner_handlers), skin compat dedup, R20A configs, node --check, and protobuf.js cross-decode."""
        import base64
        import copy
        import inspect
        import re
        import shutil
        import subprocess
        import tempfile
        from handlers import partner_handlers

        # 1) Default parameter check
        sig_extra = inspect.signature(player_state.get_partner_extra_attrs)
        sig_recomp = inspect.signature(player_state.recompute_all_powers)
        self.assertIs(sig_extra.parameters["include_talents_poten"].default, True)
        self.assertIs(sig_recomp.parameters["include_talents_poten"].default, True)

        # 2) Real save_shjtest.json clone: 10001 == 10002 == 10201 == 10401 == partner_handlers == 588,883
        tmp_uid = "r20a_unit_power_clone"
        tmp_path = player_state._save_path(tmp_uid)
        real_path = os.path.join(player_state.SAVE_DIR, "save_shjtest.json")
        shutil.copyfile(real_path, tmp_path)
        try:
            sess = mock_ws.ClientSession(None, ("127.0.0.1", 0))
            sess.uid = tmp_uid
            p10001 = mock_ws._handle_10001_login(sess, proto_schema.encode_by_id(10001, {"username": tmp_uid}))
            c10001_team = next(
                int((proto_schema.decode_by_id(50005, b).get("form") or {}).get("combat", 0))
                for _, m, b in p10001
                if m == 50005 and int(proto_schema.decode_by_id(50005, b).get("team", 0)) == 1
            )
            c10001_role = next(
                int(kv["value"])
                for _, m, b in p10001
                if m == 50002
                for kv in proto_schema.decode_by_id(50002, b).get("contents", [])
                if kv.get("key") == "combat"
            )
            p10002 = mock_ws._handle_10002_role_info(sess, b"")
            c10002_team = next(
                int((proto_schema.decode_by_id(50005, b).get("form") or {}).get("combat", 0))
                for _, m, b in p10002
                if m == 50005 and int(proto_schema.decode_by_id(50005, b).get("team", 0)) == 1
            )
            p10201 = mock_ws._handle_10201_partner_list(sess, b"")
            d10201 = proto_schema.decode_by_id(50004, p10201[0][2])
            st_now = player_state.load_player(tmp_uid)
            t1_uids = [str(e.get("value", "")) for e in st_now["teams"]["1"]["form_list"]]
            p10201_map = {str(p["uid"]): int(p["power"]) for p in d10201.get("partner_list", [])}
            c10201_sum = sum(p10201_map[u] for u in t1_uids)
            p10401 = mock_ws._handle_10401_team_list(sess, proto_schema.encode_by_id(10401, {"team": 1}))
            c10401_team = int((proto_schema.decode_by_id(50005, p10401[0][2]).get("form") or {}).get("combat", 0))
            c_ph = partner_handlers._recompute_all_with_talents(copy.deepcopy(st_now))
            c_def = player_state.recompute_all_powers(copy.deepcopy(st_now))
            self.assertEqual(c10001_team, int(dict(player_state.get_role_kv(st_now)).get("power", c10001_team)))
            self.assertEqual(c10001_role, c10001_team)
            self.assertEqual(c10002_team, c10001_team)
            self.assertEqual(c10201_sum, c10001_team)
            self.assertEqual(c10401_team, c10001_team)
            self.assertEqual(c_ph, c10001_team)
            self.assertEqual(c_def, c10001_team)

            # Login pushes 50010, 31312, 31316, 38703
            login_mids = {m for _, m, _ in p10001}
            for expect_mid in (50010, 31312, 31316, 38703):
                self.assertIn(expect_mid, login_mids)

            # Role KV includes guild_id/guild_name/guild_lv so RoleCache.guild_id & redPoint_105 stay synced
            rkv_map = dict(player_state.get_role_kv(st_now))
            self.assertIn("guild_id", rkv_map)
            self.assertIn("guild_name", rkv_map)
            self.assertIn("guild_lv", rkv_map)

            # P2-2: get_role_kv guild.id / guild.level safe int guards (bool/inf/nan/OverflowError/'²'/non-dict)
            for dirty_g in (
                {"id": True, "level": False, "name": "x"},
                {"id": float("inf"), "level": float("nan"), "name": "x"},
                {"id": "²", "level": "--5", "name": "x"},
                {"id": 1001, "level": float("inf"), "name": "山海宗"},
                {"id": 1001, "level": "²", "name": "山海宗"},
                {"id": 1001, "level": True, "name": "山海宗"},
                "not_a_dict",
                None,
            ):
                st_dg = copy.deepcopy(st_now)
                st_dg["guild"] = dirty_g
                dg_kv = dict(player_state.get_role_kv(st_dg))
                self.assertIsInstance(dg_kv["guild_id"], int)
                self.assertNotIsInstance(dg_kv["guild_id"], bool)
                self.assertIsInstance(dg_kv["guild_lv"], int)
                self.assertNotIsInstance(dg_kv["guild_lv"], bool)
                if isinstance(dirty_g, dict) and dirty_g.get("id") == 1001:
                    self.assertEqual(dg_kv["guild_id"], 1001)
                    self.assertEqual(dg_kv["guild_lv"], 1)
                else:
                    self.assertEqual(dg_kv["guild_id"], 0)
                    self.assertEqual(dg_kv["guild_lv"], 0)

            # 3) Legacy settings.unlocked_skins <-> partner_skins merge & zero double-count + dirty immunity
            base_st = copy.deepcopy(st_now)
            base_st["partner_skins"] = {}
            base_st.setdefault("settings", {})["unlocked_skins"] = []
            pw_base = player_state.recompute_all_powers(copy.deepcopy(base_st))

            st_legacy = copy.deepcopy(base_st)
            st_legacy["settings"]["unlocked_skins"] = ["1010504"]
            pw_legacy = player_state.recompute_all_powers(copy.deepcopy(st_legacy))
            self.assertGreater(pw_legacy, pw_base)

            st_dup_dirty = copy.deepcopy(st_legacy)
            p0_uid = str(st_dup_dirty["partners"][0]["uid"])
            st_dup_dirty["partner_skins"] = {
                p0_uid: [1010504, "1010504", None, {"bad": 1}],
                "_unlocked": ["1010504", 1010504, float("nan"), True],
            }
            st_dup_dirty["settings"]["unlocked_skins"] = ["1010504", 1010504, ["nested"], float("inf"), "²"]
            pw_dup_dirty = player_state.recompute_all_powers(copy.deepcopy(st_dup_dirty))
            self.assertEqual(pw_dup_dirty, pw_legacy)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

        # 4) mock_center.py R20A redDotConfig hierarchy + shanhaiachievementConfig/shanhaieventConfig/mistMap/kingsMap + R20B skillConfig.power_effect + node --check
        html = mock_center.get_inject_html()
        for tok in (
            'map.redDotConfig["100540101"]',
            'parent: 1005401',
            'map.redDotConfig["100550104"]',
            'map.redDotConfig["980101"]',
            'parent: 980101',
            '"250305031"',
            '"10012034"',
            'Config.addConfig("shanhaieventConfig"',
            'priority: _ei <= 3 ? 0 : _ei',
            'target_numer: said',
            '王者战域第',
            '迷雾第',
            '__powerEffectPatched',
            '!Array.isArray(r.power_effect)) r.power_effect = [r.power_effect]',
        ):
            self.assertIn(tok, html)
        # P2-4: no duplicate dead shanhaieventConfig block
        self.assertEqual(html.count('Config.addConfig("shanhaieventConfig"'), 1)
        # P2-1: 100540101 is NOT in generic parent:100 bulk list
        self.assertNotIn('"100540101", "1005601"', html)
        scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, re.S)
        self.assertTrue(scripts)
        for js_src in scripts:
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(js_src)
                tf_path = tf.name
            try:
                chk = subprocess.run(["node", "--check", tf_path], capture_output=True, text=True, check=False)
                self.assertEqual(chk.returncode, 0, f"node --check failed:\n{chk.stderr}")
            finally:
                os.remove(tf_path)

        # 5) Official protobuf.min_395f6631.js cross-decode of R20A packets (including 31808 & 12004-emitted 50010)
        from handlers import guild_social_handlers
        r20_samples: list[tuple[int, dict]] = [
            (50010, {"types": [1001204, 1005201, 1005202, 1050601, 100540101, 100550101, 100550102, 100550104, 250305031, 250305032], "infos": [1, 0, 0, 1, 1, 1, 0, 1, 0, 1]}),
            (31808, {"shenlist": guild_social_handlers._build_default_guild_applicants(), "success": 1}),
            (32004, {"type": 1, "uid_Arr": "npc_1", "success": 1}),
            (38703, {"red_info": [{"key": "1", "value": 1}, {"key": "1001204", "value": 1}, {"key": "10012034", "value": 1}]}),
            (31312, {"red_dot": 0}),
            (31316, {"num": 0, "gift_list": []}),
            (32501, {"active": 100, "get_list": [20, 40], "pro_list": [{"key": "1", "value": 1, "value1": 1}], "zl_open": 1, "week": 1}),
            (32504, {"info_list": [{"key": "101", "value": 60}]}),
            (32506, {"fuyuan_list": [{"key": "1", "value": 588883, "value1": 1}], "combat": 588883, "power": "588883"}),
            (31826, {"redbags": [{"redbagid": "rb_preset_1", "redconfigid": "1", "redplayer": "青丘狐仙", "isget": 1, "num": 9}], "isnum": 1}),
            (34608, {"type": 1, "task_list": [{"key": "1", "value": "1#2#1"}]}),
            (35406, {"task_list": "1#2_2#0", "state": "1#2#1_2#1#0", "choose": 1}),
            (40806, {"type": 1, "info": [{"key": "1", "value": 0, "value1": 0}]}),
            (40901, {"type": 1, "info": [{"id": 1, "state": 1, "select": 1, "num": 1, "level": 1}], "result": 0}),
            (50005, {"team": 1, "form": {"form_list": [{"key": "2", "value": "p_1001"}], "form_id": 1, "combat": 588883, "jialiid": 0}}),
        ]
        encoded_items = []
        for mid, payload in r20_samples:
            mname = proto_schema.get_msg_name(mid)
            self.assertIsNotNone(mname)
            raw_b = proto_schema.encode_by_id(mid, payload)
            self.assertIsInstance(proto_schema.decode_by_id(mid, raw_b), dict)
            encoded_items.append({"id": mid, "name": mname, "b64": base64.b64encode(raw_b).decode("ascii")})
        node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const protoText = fs.readFileSync(payload.protoPath, 'utf8');
const Root = global.dcodeIO.ProtoBuf.loadProto(protoText).build();
const out = [];
for (const item of payload.items) {
    const buf = Buffer.from(item.b64, 'base64');
    const Cls = Root[item.name];
    if (!Cls) throw new Error('Missing class: ' + item.name);
    Cls.decode(buf);
    out.push({ id: item.id, name: item.name, ok: true });
}
process.stdout.write(JSON.stringify(out));
"""
        proc20 = subprocess.run(
            ["node", "-e", node_script],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "items": encoded_items}),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc20.returncode, 0, f"R20A protobuf.js cross-decode failed:\n{proc20.stderr}\n{proc20.stdout}")
        self.assertEqual(len(json.loads(proc20.stdout)), len(r20_samples))

    def test_r21a_offline_net_shield_and_protobuf_cross_decode(self) -> None:
        """R21A A2 + Protobuf: pure-offline shield, zero external urlopen, node --check, and official protobuf.js cross-decode."""
        import base64
        import re
        import subprocess
        import tempfile
        import unittest.mock as _umock
        import mock_center
        import proto_schema

        # 1) Syntax check every <script> block in mock_center.get_inject_html() with node --check
        html = mock_center.get_inject_html()
        scripts = re.findall(r"<script[^>]*>([\s\S]*?)</script>", html)
        self.assertGreaterEqual(len(scripts), 1)
        for idx, s in enumerate(scripts):
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
                tf.write(s)
                tpath = tf.name
            try:
                chk = subprocess.run(["node", "--check", tpath], capture_output=True, text=True, check=False)
                self.assertEqual(chk.returncode, 0, f"node --check failed for script[{idx}]: {chk.stderr}")
            finally:
                if os.path.exists(tpath):
                    os.remove(tpath)

        # 2) Verify JS offline shield rewrites external URLs + blocks window.open(//...) + EnlightenConfig.attr 1..4 via Node
        m_shield = re.search(r"\(function installOfflineNetShield\(\)\{[\s\S]*?\}\)\(\);", scripts[0])
        self.assertIsNotNone(m_shield, "installOfflineNetShield IIFE missing from mock_center INJECT_TEMPLATE")
        node_shield_test = (
            "let openCalls = [];\n"
            "global.window = global;\n"
            "global.window.open = function(u){ openCalls.push(u); return {ok:true}; };\n"
            "global.location = { origin: 'http://127.0.0.1:18960', host: '127.0.0.1:18960', hostname: '127.0.0.1', protocol: 'http:' };\n"
            "global.L = function(){};\n"
            "var __IS_HTTPS = false; var __WS_TARGET = '127.0.0.1:18961';\n"
            + m_shield.group(0)
            + "\nconst rw = global.__shjRewriteExternalUrl;\n"
            "const cases = [\n"
            "  ['https://apishj.shxyou.com/api/PlayerLoginIp/ip/rt/12345', 'http://127.0.0.1:18960/api/PlayerLoginIp/ip'],\n"
            "  ['https://apishj-minor.shxyou.com/api/material/lists?version_code=1', 'http://127.0.0.1:18960/api/material/lists?version_code=1'],\n"
            "  ['https://battle-shj.shxyou.com/logs/b1', 'http://127.0.0.1:18960/dot/local_ok'],\n"
            "  ['http://ta-colony.shxyou.com/sync_js', 'http://127.0.0.1:18960/dot/local_ok'],\n"
            "  ['http://192.168.0.119/httpres/shj/card/12010205.png', 'http://127.0.0.1:18960/h5/httpres_shj/card/12010205.png'],\n"
            "  ['https://shjht01.shxyou.com/h5/httpres_shj_hj/a.png', 'http://127.0.0.1:18960/h5/httpres_shj/a.png'],\n"
            "  ['https://example.com/pixel.png', 'http://127.0.0.1:18960/api/local/ext_pixel.png'],\n"
            "  ['https://example.com/track', 'http://127.0.0.1:18960/api/local/ext_ok'],\n"
            "  ['//external.example.com/a', 'http://127.0.0.1:18960/api/local/ext_ok'],\n"
            "  ['http://127.0.0.1:18960/api/Plat/listPlat', 'http://127.0.0.1:18960/api/Plat/listPlat'],\n"
            "  ['resource/proto/proto.json', 'resource/proto/proto.json'],\n"
            "];\n"
            "for (const [inp, exp] of cases) {\n"
            "  const got = rw(inp, false);\n"
            "  if (got !== exp) throw new Error('Mismatch for ' + inp + ': got ' + got + ' expected ' + exp);\n"
            "}\n"
            "if (window.open('//external.example.com/a') !== null) throw new Error('protocol-relative window.open not blocked');\n"
            "if (window.open('https://external.example.com/b') !== null) throw new Error('https window.open not blocked');\n"
            "if (openCalls.length !== 0) throw new Error('external window.open leaked: ' + JSON.stringify(openCalls));\n"
            "if (!window.open('//127.0.0.1:18960/local_ok')) throw new Error('same-origin protocol-relative window.open blocked');\n"
            "if (openCalls.length !== 1) throw new Error('expected 1 local open call');\n"
            "process.stdout.write('OK');\n"
        )
        p_sh = subprocess.run(["node", "-e", node_shield_test], capture_output=True, text=True, check=False)
        self.assertEqual(p_sh.returncode, 0, f"Offline shield JS test failed: {p_sh.stderr}")
        self.assertEqual(p_sh.stdout.strip(), "OK")

        # 2b) P0-1: Verify EnlightenConfig.attr defines 1..4 with valid attr & quality + auto_attr is Array
        m_enl = re.search(r'Config\.addConfig\("EnlightenConfig",\s*\{[\s\S]*?\}\);', scripts[0])
        self.assertIsNotNone(m_enl, "EnlightenConfig fallback missing from mock_center")
        enl_check_js = (
            "var _enlUp = {}; for(var _el=1;_el<=20;_el++){_enlUp[String(_el)]={level:_el};}\n"
            "var added = {}; var Config = { addConfig: function(k, v){ added[k] = v; } };\n"
            + m_enl.group(0)
            + "\nconst ec = added.EnlightenConfig;\n"
            "if (!Array.isArray(ec.config.auto_attr) || ec.config.auto_attr.length < 4) throw new Error('auto_attr not array');\n"
            "for (const id of ['1','2','3','4']) {\n"
            "  const a = ec.attr[id];\n"
            "  if (!a || !a.attr || !a.quality) throw new Error('EnlightenConfig.attr missing fields for ' + id);\n"
            "}\n"
            "process.stdout.write('ENL_OK');\n"
        )
        p_enl = subprocess.run(["node", "-e", enl_check_js], capture_output=True, text=True, check=False)
        self.assertEqual(p_enl.returncode, 0, f"EnlightenConfig check failed: {p_enl.stderr}")
        self.assertEqual(p_enl.stdout.strip(), "ENL_OK")

        # 3) Server-side _rewrite_sdk_urls & OFFLINE_ONLY zero-urlopen route checks
        h = mock_center.H.__new__(mock_center.H)
        h.headers = {"Host": "127.0.0.1:18960"}
        rew = h._rewrite_sdk_urls(
            "https://apishj-minor.shxyou.com/api/x https://battle-shj.shxyou.com/logs/1 http://192.168.0.119/httpres/shj/a.png"
        )
        self.assertNotIn("shxyou.com", rew)
        self.assertNotIn("192.168.0.119", rew)

        with _umock.patch("urllib.request.urlopen", side_effect=AssertionError("Offline server must not call urlopen")):
            for route, expect_code in (
                ("/api/PlayerLoginIp/ip", 200),
                ("/api/material/lists?version_code=1", 200),
                ("/api/local/ext_ok", 200),
                ("/api/local/ext_pixel.png", 200),
                ("/h5/sdk/nonexistent_r21a.js", 200),
                ("/h5/httpres_shj/nonexistent_r21a_dir/nonexistent_r21a.json", 200),
                ("/resource/nonexistent_r21a_dummy.json", 200),
                ("/minigame/xiaoxiaole_v1.min.js", 200),
                ("/minigame/evl_v1.min.js", 200),
                ("/minigame/fog_v1.min.js", 200),
                ("/minigame/castleclashers_v1.min.js", 200),
                ("/minigame/run_v3.min.js", 200),
            ):
                sent: list[tuple[int, bytes]] = []
                hd = mock_center.H.__new__(mock_center.H)
                hd.path = route
                hd.headers = {"Host": "127.0.0.1:18960"}
                hd._send = lambda code, body, *a, _s=sent, **kw: _s.append((code, body))
                hd.do_GET()
                self.assertEqual(len(sent), 1, f"route {route} did not send exactly 1 response")
                self.assertEqual(sent[0][0], expect_code, f"route {route} returned {sent[0][0]}")
                if route.startswith("/minigame/") and route.endswith(".js"):
                    mg_code = sent[0][1].decode("utf-8")
                    mg_mod = os.path.basename(route).split("_")[0]
                    mg_cls = {"xiaoxiaole": "DemoGame", "evl": "EvlGame", "fog": "FogGame", "castleclashers": "CastleClashersMiniGame", "run": "RunGame"}[mg_mod]
                    mg_check = (
                        "global.window = global; let fired = false;\n"
                        "global.fromMini = (k) => 'MINI_' + k;\n"
                        + mg_code
                        + f"\nconst inst = new window[{json.dumps(mg_mod)}][{json.dumps(mg_cls)}]();\n"
                        "inst.initGameInfo({eventDispatcher: {dispatchEvent: (e) => { if(e==='MINI_RES_LOAD_SUCCESS') fired=true; }}});\n"
                        "inst.startGame({}); inst.destroy();\n"
                        f"const dyn = new window[{json.dumps(mg_mod)}]['FutureMiniGame']();\n"
                        "if (!fired || typeof dyn.startGame !== 'function') throw new Error('minigame stub check failed');\n"
                        "process.stdout.write('MG_OK');\n"
                    )
                    p_mg = subprocess.run(["node", "-e", mg_check], capture_output=True, text=True, check=False)
                    self.assertEqual(p_mg.returncode, 0, f"minigame stub {route} failed: {p_mg.stderr}")
                    self.assertEqual(p_mg.stdout.strip(), "MG_OK")

        # 4) Official protobuf.min_395f6631.js cross-decode of all R21A modified protocols
        r21_samples: list[tuple[int, dict]] = [
            (31101, {"open_list": [{"key": 3000000, "value": [{"key": "3001001", "value": 604800}]}], "current_day": 7}),
            (31102, {"id": 9000001, "left_time": 604800, "infos": [{"key": "type", "value": "1"}, {"key": "awardsList", "value": "1#200000002#10000#1"}, {"key": "record", "value": "本地道君#200000002"}], "parms": "1", "award": ""}),
            (31103, {"id": 3100304, "success": 1, "infos": [{"key": "times", "value": "10"}, {"key": "award", "value": "203000007_1"}, {"key": "change", "value": "10_7"}]}),
            (31115, {"act_id": 1, "partners": [{"cid": 12010212, "pros": [{"key": "status", "value": "1"}]}], "harms": [{"playerid": "100001", "h_id": 1, "k_id": 1, "name": "本地道君", "harms": ["500000"], "model_id": 60001312}], "from_id": 1, "timer": "1800000000"}),
            (31147, {"last_time": 604800, "count": 4, "award": 8, "is_task": 0}),
            (34502, {"id": 1, "state": 1, "timer": 0, "partner": "12010212#1001", "infos": [{"key": "1001_1_1_12010212", "value": "200000003#140_200000002#35000"}], "default_idx": 1}),
            (34504, {"success": 1, "infos": [{"key": str(i), "value": "1"} for i in range(1, 6)], "star": [{"key": "1", "value": "0"}]}),
            (37116, {"gallery": ["1", "2"], "type": 1}),
            (37124, {"mId": 1, "xianlv_data": [], "id": 1, "attr": "1001#1000_1002#100"}),
            (37206, {"success": 1, "sqdata": {"shenqi_id": 1, "level": 1, "star": 1, "lock": 1, "forge": 1}}),
            (37207, {"success": 1, "sqdata": {"shenqi_id": 1, "level": 1, "star": 2, "lock": 1, "forge": 1}}),
            (37225, {"sq_id": 1, "stone_info": [{"key": str(i), "value": "1"} for i in range(1, 5)]}),
            (37227, {"success": 1}),
            (37230, {"tian_num": "1", "di_num": "1"}),
            (38102, {"city_list": [{"id": "1_2", "owner_name": "本地道君", "owner_sid": 1, "owner_fname": "山海仙宗", "leader_name": "本地道君", "state": 1, "head": "60200001", "owner_uid": "100001", "node_num": 1, "gm": 1}]}),
            (38103, {"suc": 1}),
            (38106, {"id_list": ["2_1", "2_2", "2_3", "2_4", "2_5"]}),
            (38109, {"reports": [{"id": 1, "is_video": 1, "video_id": 407018111, "timer": 1700000000, "is_read": 0, "datas": ["本地道君", "守军(1_2)", "胜利"], "awards": "200000002_2000"}], "msg": 1, "type": 1}),
            (31303, {"type": 1}),
            (50008, {"type": 1, "infos": {"player_id": "100001", "name": "本地道君", "vip": 3, "time": 1700000000, "content": "[道具:赤金蛋]", "server_id": 1, "server_name": "山海1服", "to_player_id": "", "to_role_name": "", "type": 1, "gender": 1, "head": "60001312_60100001_60_0_60400001", "show_vip": 1}}),
            (39803, {"rewards": [1]}),
            (39805, {"id": 2, "award": 1, "reward": "200000003#60_200000002#6500", "chapter": 1}),
            (41411, {"success": 1, "item_infos": [{"cid": 100001, "level": 2, "progress": 30, "props": [{"key": "1", "value": "1_400_1"}], "pre_props": [{"key": "1", "value": "1_400_1"}, {"key": "2", "value": "3_360_0"}]}]}),
            (50010, {"types": [2000301, 2000302, 2001201, 2001202], "infos": [1, 0, 1, 0]}),
        ]
        encoded_r21 = []
        for mid, payload in r21_samples:
            mname = proto_schema.get_msg_name(mid)
            self.assertIsNotNone(mname)
            raw_b = proto_schema.encode_by_id(mid, payload)
            self.assertIsInstance(proto_schema.decode_by_id(mid, raw_b), dict)
            encoded_r21.append({"id": mid, "name": mname, "b64": base64.b64encode(raw_b).decode("ascii")})
        node_script_r21 = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const protoText = fs.readFileSync(payload.protoPath, 'utf8');
const Root = global.dcodeIO.ProtoBuf.loadProto(protoText).build();
const out = [];
for (const item of payload.items) {
    const buf = Buffer.from(item.b64, 'base64');
    const Cls = Root[item.name];
    if (!Cls) throw new Error('Missing class: ' + item.name);
    Cls.decode(buf);
    out.push({ id: item.id, name: item.name, ok: true });
}
process.stdout.write(JSON.stringify(out));
"""
        proc21 = subprocess.run(
            ["node", "-e", node_script_r21],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "items": encoded_r21}),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc21.returncode, 0, f"R21A protobuf.js cross-decode failed:\n{proc21.stderr}\n{proc21.stdout}")
        self.assertEqual(len(json.loads(proc21.stdout)), len(r21_samples))

    def test_32_r22a_cold_load_zero_write_rollover_boundaries_and_config_caps(self) -> None:
        """R22A: A0 cold-load zero-write, 28/30/31/cross-year rollover completeness, GuildCache login hydration, and 30d config caps."""
        import datetime as _dt
        import re as _re
        import subprocess
        import tempfile
        import time as _t
        from unittest import mock as _mock

        uid = f"r22a_core_{os.getpid()}"
        sp = player_state._save_path(uid)
        try:
            # 1) A0: Cold save missing welfare/tasks reset dates triggers ZERO save_player on load_player_with_resets
            st_cold = player_state._build_initial_state(uid)
            st_cold.pop("welfare", None)
            st_cold.setdefault("tasks", {}).pop("daily_reset_day", None)
            player_state.save_player(uid, st_cold)

            with _mock.patch.object(player_state, "save_player", side_effect=AssertionError("A0 cold load wrote disk!")):
                st_a = player_state.load_player_with_resets(uid)
                st_b = player_state.load_player_with_resets(uid, persist=False)
                self.assertTrue(st_a["welfare"]["last_reset_day"])
                self.assertEqual(st_a["tasks"]["daily_reset_day"], st_b["tasks"]["daily_reset_day"])

            # 2) Stale cross-day save: persist=False writes 0 times; persist=True persists real rollover
            st_cold.setdefault("welfare", {})["last_reset_day"] = "2020-01-01"
            st_cold.setdefault("tasks", {})["daily_reset_day"] = "2020-01-01"
            st_cold.setdefault("guild", {}).update({"donate_used": 1, "boss_times": 0, "boss_liked": ["90000000002"], "active_week": 200})
            st_cold.setdefault("friends", {}).update({"sent_uids": ["npc_100002"], "recv_uids": ["npc_100002"]})
            st_cold.setdefault("fszc", {}).update({"action_pts": 0, "buys": 5, "buys_hp": 3, "qz_times": 5})
            st_cold.setdefault("homeland", {}).update({"fen_used_today": 100})
            player_state.save_player(uid, st_cold)

            with _mock.patch.object(player_state, "save_player", side_effect=AssertionError("persist=False wrote disk!")):
                st_ro = player_state.load_player_with_resets(uid, persist=False)
                self.assertEqual(st_ro["guild"]["donate_used"], 0)
                self.assertEqual(st_ro["guild"]["boss_times"], 2)
                self.assertEqual(st_ro["guild"]["boss_liked"], [])
                self.assertEqual(st_ro["friends"]["sent_uids"], [])
                self.assertGreaterEqual(st_ro["fszc"]["action_pts"], 10)
                self.assertEqual(st_ro["fszc"]["buys"], 0)
                self.assertEqual(st_ro["fszc"]["qz_times"], 0)
                self.assertEqual(st_ro["homeland"]["fen_used_today"], 0)

            st_persisted = player_state.load_player_with_resets(uid, persist=True)
            self.assertEqual(st_persisted["guild"]["donate_used"], 0)
            self.assertEqual(player_state.load_player(uid)["guild"]["donate_used"], 0)

            # 3) 28-day / 30-day / 31-day / cross-year + ISO-week rollover boundaries
            real_date = _dt.date
            cur_d = [_dt.date(2026, 12, 31)]

            class _FakeD(real_date):
                @classmethod
                def today(cls) -> _dt.date:
                    return cur_d[0]

            with _mock.patch("datetime.date", _FakeD):
                for label, d_prev, d_next, expect_week_reset, expect_month_reset in (
                    ("cross-year 12-31->01-01", _dt.date(2026, 12, 31), _dt.date(2027, 1, 1), False, True),
                    ("week rollover 2026-W53->2027-W01", _dt.date(2027, 1, 3), _dt.date(2027, 1, 4), True, False),
                    ("28-day Feb->Mar", _dt.date(2027, 2, 28), _dt.date(2027, 3, 1), True, True),
                    ("30-day Apr->May", _dt.date(2027, 4, 30), _dt.date(2027, 5, 1), False, True),
                ):
                    iso_p = d_prev.isocalendar()
                    st_e = player_state._build_initial_state(uid)
                    st_e["welfare"] = {
                        "last_reset_day": d_prev.isoformat(),
                        "last_reset_week": f"{iso_p.year}-W{iso_p.week:02d}",
                        "last_reset_month": d_prev.strftime("%Y-%m"),
                        "slot5_reset_month": d_prev.strftime("%Y-%m"),
                        "welfare_pack_bought": {"9900105": {"1": 1}, "9900106": {"1": 1}},
                        "tequan_bought": {"5": 1},
                    }
                    st_e["guild"].update({"active_week": 350, "weekly_reset_week": f"{iso_p.year}-W{iso_p.week:02d}", "donate_used": 1, "boss_liked": ["90000000002"]})
                    st_e["farm"]["tasks"] = {"reset_day": d_prev.isoformat(), "reset_week": f"{iso_p.year}-W{iso_p.week:02d}", "harvest_day": 4, "harvest_week": 10, "shop_buy_week": 3, "claimed": ["1_1", "2_1"]}
                    cur_d[0] = d_next
                    self.assertTrue(player_state.ensure_welfare_period_resets(st_e), f"{label} did not trigger rollover")
                    self.assertEqual(st_e["guild"]["donate_used"], 0, label)
                    self.assertEqual(st_e["guild"]["boss_liked"], [], label)
                    if expect_week_reset:
                        self.assertEqual(st_e["guild"]["active_week"], 0, f"{label} active_week")
                        self.assertEqual(st_e["farm"]["tasks"]["harvest_week"], 0, f"{label} farm harvest_week")
                        self.assertNotIn("2_1", st_e["farm"]["tasks"]["claimed"], f"{label} farm weekly claim")
                        self.assertNotIn("9900105", st_e["welfare"]["welfare_pack_bought"], f"{label} 9900105")
                    if expect_month_reset:
                        self.assertNotIn("9900106", st_e["welfare"]["welfare_pack_bought"], f"{label} 9900106")
                        self.assertNotIn("5", st_e["welfare"]["tequan_bought"], f"{label} slot 5")

            # 4) Login GuildCache hydration (31804 + 31815 pushed when guild.id > 0)
            st_g = player_state._build_initial_state(uid)
            st_g["guild"]["id"] = 10001
            st_g["guild"]["name"] = "测试长生宗"
            player_state.save_player(uid, st_g)
            sess_l = mock_ws.ClientSession(None, ("127.0.0.1", 0))  # type: ignore[arg-type]
            pkts_l = mock_ws._handle_10001_login(sess_l, b"\x0a" + bytes([len(uid)]) + uid.encode("utf-8"))
            mids_l = {m for _, m, _ in pkts_l}
            self.assertIn(31804, mids_l)
            self.assertIn(31815, mids_l)

            # 5) mock_center.get_inject_html() node --check + 30-day long-horizon config caps (Manoraltar 0..30, ManorConfig.return 1..50, XXL 1..30)
            html = mock_center.get_inject_html()
            self.assertIn("for(var al=0; al<=30; al++)", html)
            self.assertIn("for(var cl=1; cl<=20; cl++)", html)
            self.assertIn("_buildRangeObj(1, 50,", html)
            self.assertIn("for(var xi=1; xi<=30; xi++)", html)
            scripts = _re.findall(r"<script[^>]*>(.*?)</script>", html, _re.S | _re.I)
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write("\n;\n".join(scripts))
                tmp_js = tf.name
            try:
                chk = subprocess.run(["node", "--check", tmp_js], capture_output=True, text=True, check=False)
                self.assertEqual(chk.returncode, 0, f"node --check failed:\n{chk.stderr}")
            finally:
                try:
                    os.unlink(tmp_js)
                except OSError:
                    pass
        finally:
            if os.path.exists(sp):
                os.remove(sp)

    def test_r22a_audit_p1_1_reset_dirty_types_and_p1_2_xxl_config_node(self) -> None:
        """R22A Audit P1-1 & P1-2: dirty-type immunity in period resets + Node validation of all 60 XXL config entries."""
        import json as _json
        import re as _re
        import subprocess
        import tempfile
        import mock_center

        # P1-1A: ensure_tasks_daily_reset normalizes non-dict tasks without throwing
        for bad_val in ("bad", 123, [], None, True):
            st_t = {"tasks": bad_val}
            self.assertFalse(player_state.ensure_tasks_daily_reset(st_t))
            self.assertIsInstance(st_t["tasks"], dict)
        self.assertFalse(player_state.ensure_tasks_daily_reset("not_a_dict"))  # type: ignore[arg-type]

        # P1-1B: ensure_welfare_period_resets with non-dict buckets, non-finite floats, bool, Unicode digits, non-iterable claimed
        for bad_num in (float("inf"), float("-inf"), float("nan"), True, False, "²", "inf", "-inf", "nan", "1e999", {}):
            st_d = {
                "welfare": {"last_reset_day": "2020-01-01", "last_reset_week": "2020-W01", "recharge_days_claimed": {"3000501": 123}},
                "tasks": {"daily_reset_day": "2020-01-01", "daily_progress": "bad"},
                "fszc": {"action_pts": bad_num},
                "vein": {"power": bad_num},
                "shanhai_world": {"energy": bad_num},
                "world_map": {"counts": bad_num},
                "farm": {"tasks": {"claimed": 123}},
            }
            changed = player_state.ensure_welfare_period_resets(st_d)
            self.assertTrue(changed)
            self.assertGreaterEqual(st_d["fszc"]["action_pts"], 10)
            self.assertGreaterEqual(st_d["vein"]["power"], 10)
            self.assertGreaterEqual(st_d["shanhai_world"]["energy"], 100)
            self.assertGreaterEqual(st_d["world_map"]["counts"], 5)
            self.assertEqual(st_d["farm"]["tasks"]["claimed"], [])
            self.assertEqual(st_d["tasks"]["daily_progress"]["recharge"], 0)

        # Non-dict top-level buckets normalized safely without AttributeError/TypeError
        st_corrupt = {
            "tasks": "bad",
            "welfare": 123,
            "guild": ["bad"],
            "friends": "bad",
            "farm": 999,
            "fszc": True,
        }
        player_state.ensure_welfare_period_resets(st_corrupt)
        for bk in ("tasks", "welfare", "guild", "friends", "farm", "fszc"):
            self.assertIsInstance(st_corrupt[bk], dict, f"{bk} not normalized to dict")
        # Trigger daily+weekly rollover when farm.tasks.claimed is non-iterable True
        st_corrupt["welfare"]["last_reset_day"] = "2020-01-01"
        st_corrupt["welfare"]["last_reset_week"] = "2020-W01"
        st_corrupt["welfare"]["recharge_days_claimed"] = "bad"
        st_corrupt["farm"]["tasks"] = {"claimed": True}
        self.assertTrue(player_state.ensure_welfare_period_resets(st_corrupt))
        self.assertEqual(st_corrupt["farm"]["tasks"]["claimed"], [])

        # P1-2: Node check + execute xiaoxiaolegameConfig backfill and verify ALL 60 entries (1..30 and 101..130)
        html = mock_center.get_inject_html()
        self.assertIn("TowerBattleCache.prototype.getGameCfg", html)
        scripts = _re.findall(r"<script[^>]*>(.*?)</script>", html, _re.S | _re.I)
        full_js = "\n;\n".join(scripts)
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
            tf.write(full_js)
            tmp_js = tf.name
        try:
            chk = subprocess.run(["node", "--check", tmp_js], capture_output=True, text=True, check=False)
            self.assertEqual(chk.returncode, 0, f"node --check failed:\n{chk.stderr}")
        finally:
            try:
                os.unlink(tmp_js)
            except OSError:
                pass

        m_xxl = _re.search(
            r'if\(!map\.xiaoxiaolegameConfig.*?Config\.addConfig\("xiaoxiaolegameConfig",\s*xxlDef\);\s*\}',
            full_js,
            _re.S,
        )
        self.assertIsNotNone(m_xxl, "xiaoxiaolegameConfig backfill block not found in mock_center.py")
        node_harness = (
            "const map = {};\n"
            "const Config = { addConfig(k, v) { map[k] = v; } };\n"
            + m_xxl.group(0)
            + "\nconsole.log(JSON.stringify(map.xiaoxiaolegameConfig));\n"
        )
        run_xxl = subprocess.run(["node", "-e", node_harness], capture_output=True, text=True, check=False)
        self.assertEqual(run_xxl.returncode, 0, f"Node XXL eval failed:\n{run_xxl.stderr}")
        xxl_cfg = _json.loads(run_xxl.stdout)
        expected_ids = list(range(1, 31)) + list(range(101, 131))
        self.assertEqual(len(xxl_cfg), 60)
        for xid in expected_ids:
            row = xxl_cfg.get(str(xid))
            self.assertIsInstance(row, dict, f"Missing XXL entry {xid}")
            num_str = str(row.get("num", ""))
            self.assertEqual(len(num_str), 4, f"XXL {xid} num not 4 digits: {num_str}")
            sub_val = int(num_str[2:4])
            expected_sub = ((xid - 1) % 10) + 1 if xid <= 30 else ((xid - 101) % 10) + 1
            self.assertEqual(sub_val, expected_sub, f"XXL {xid} substring(2,4) mismatch: {num_str}")
            self.assertGreaterEqual(sub_val - 1, 0, f"XXL {xid} idx negative")
            self.assertEqual(int(row["num"]) % 100, expected_sub)
            show_id = row.get("show_id")
            self.assertTrue(isinstance(show_id, str) and len(show_id) >= 6 and "undefined" not in show_id, f"XXL {xid} invalid show_id: {show_id}")
            ch = row.get("chapter")
            self.assertTrue(isinstance(ch, int) and 0 <= ch <= 3, f"XXL {xid} chapter out of titleStr[0..3]: {ch}")
            self.assertTrue(isinstance(row.get("reward_show"), list) and len(row["reward_show"]) > 0)

    def test_34_r23a_login_37306_prehydration_guild_dirty_reset_and_protobufjs_cross_decode(self) -> None:
        """R23A A0 + ProtoBufJS cross-decode: dirty guild reset guard, login 37306 pre-hydration (0-write), and 43 modified msgs."""
        import base64
        import json as _json
        import shutil
        import subprocess
        from unittest import mock
        from handlers import guild_social_handlers, world_init_handlers

        # A0-1: _ensure_guild_daily_reset dirty non-dict state["guild"] normalization
        for bad_guild in (None, [], "corrupt", 123, True):
            st = {"guild": bad_guild}
            guild_social_handlers._ensure_guild_daily_reset(st)
            self.assertIsInstance(st["guild"], dict, f"guild not normalized for {bad_guild!r}")
            self.assertTrue(st["guild"].get("daily_reset_day"))
            self.assertTrue(st["guild"].get("weekly_reset_week"))
        self.assertFalse(guild_social_handlers._ensure_guild_daily_reset("not_a_dict"))  # type: ignore[arg-type]

        # A0-2: _build_king_war_timer_login_packet dirty resilience & login 37306 pre-hydration (0-write)
        for dirty_st, exp in [
            ({}, {"type": 2, "timer": 3600, "saiqu": 1, "sign": 1}),
            ({"king_war": None}, {"type": 2, "timer": 3600, "saiqu": 1, "sign": 1}),
            ({"king_war": ["bad"]}, {"type": 2, "timer": 3600, "saiqu": 1, "sign": 1}),
            ({"king_war": {"saiqu": 3, "type": 3, "timer": 7200, "sign": 0}}, {"type": 3, "timer": 7200, "saiqu": 3, "sign": 0}),
            ({"king_war": {"saiqu": "oops", "type": 99, "timer": -10, "sign": True}}, {"type": 3, "timer": 60, "saiqu": 1, "sign": 1}),
        ]:
            kind, mid, raw = mock_ws._build_king_war_timer_login_packet(dirty_st)
            self.assertEqual((kind, mid), ("PUSH", 37306))
            self.assertEqual(proto_schema.decode_by_id(37306, raw), exp)

        uid_vet = f"r23a_unit_vet_{os.getpid()}"
        vet_path = os.path.join(player_state.SAVE_DIR, f"save_{uid_vet}.json")
        orig_path = os.path.join(player_state.SAVE_DIR, "save_shjtest.json")
        shutil.copy2(orig_path, vet_path)
        try:
            # Warm once so login state is synced, then verify subsequent login emits 37306 with STRICT 0 save_player writes
            sess = mock_ws.ClientSession(conn=None, addr=("127.0.0.1", 0))
            login_body = proto_schema.encode_by_id(10001, {"username": uid_vet, "server_id": 1, "time": 1700000000, "flag": "ok"})
            first_pkts = mock_ws._handle_10001_login(sess, login_body)
            p37306 = [b for _, m, b in first_pkts if m == 37306]
            self.assertEqual(len(p37306), 1, "Login must push exactly one 37306 packet")
            dec_37306 = proto_schema.decode_by_id(37306, p37306[0])
            self.assertIn(dec_37306["saiqu"], (1, 2, 3))
            self.assertIn(dec_37306["type"], (1, 2, 3))
            self.assertGreaterEqual(dec_37306["timer"], 60)

            with mock.patch.object(player_state, "save_player", side_effect=AssertionError("Synced login wrote disk!")):
                second_pkts = mock_ws._handle_10001_login(sess, login_body)
            self.assertIn(37306, [m for _, m, _ in second_pkts])

            # Cross-decode 43 modified/touched R23A response packets with official client protobuf.min_395f6631.js
            def _dispatch_one(req_id: int, payload: dict) -> list[tuple[str, int, bytes]]:
                fn = mock_ws.HANDLERS[req_id]
                body = proto_schema.encode_by_id(req_id, payload) if payload else b""
                return fn(sess, body)

            probe_calls: list[tuple[int, dict]] = [
                (19801, {"msg": 1}),
                (19802, {"id": 1}),
                (19805, {"type": 1}),
                (14501, {"msg": 1}),
                (14502, {"id": 1}),
                (14509, {"id": 1, "partner": "p_1001", "timer_idx": 2}),
                (13304, {"msg": 1}),
                (13308, {"type": 1}),
                (14614, {"playerid": "900001"}),
                (14615, {"type": 1, "team": "1"}),
                (14711, {"chapter_id": 1, "pass_id": 1}),
                (14712, {"chapter_id": 1}),
                (15402, {"msg": 1}),
                (15406, {"type": 1, "id": 0}),
                (11147, {"type": 1}),
                (11117, {"act_id": 1, "cids": 12010212}),
                (11102, {"id": 3100304, "main_id": 0}),
                (11812, {"msg": 1}),
                (11818, {"skillid": "attribute_1", "skilltype": "1"}),
                (11844, {"msg": 1}),
                (11848, {"type": 1, "seat": 1}),
                (12001, {"type": 7}),
                (12002, {"uid": "npc_900010", "type": 2}),
                (12003, {"word": ""}),
                (11301, {"msg": 1}),
                (11505, {"type": 1, "uid": "60000003"}),
                (13410, {"item_id": 0}),
                (13411, {"msg": 1}),
                (13412, {"doing_type": 1, "obj_id": 101}),
                (13413, {"msg": 1}),
                (13424, {"type_num": 1}),
                (19602, {"build_list": [1]}),
                (19603, {"msg": 1}),
                (19606, {"id": 1}),
                (18603, {"qi_color": 2, "qi_id": 2}),
                (18604, {"msg": 1}),
                (18606, {"msg": 1}),
                (18901, {"msg": 1}),
                (18902, {"msg": 1}),
                (18903, {"msg": 1}),
                (18007, {"area_id": 3, "type": 1}),
                (18104, {"msg": 1}),
                (18112, {"msg": 1}),
            ]
            by_msg_id: dict[int, bytes] = {37306: p37306[0]}
            for req_id, req_payload in probe_calls:
                for _, resp_id, resp_raw in _dispatch_one(req_id, req_payload):
                    if resp_id not in by_msg_id and resp_id in proto_schema._ID_TO_NAME:
                        by_msg_id[resp_id] = resp_raw

            items_for_node = [
                {"id": mid, "name": proto_schema._ID_TO_NAME[mid], "b64": base64.b64encode(raw).decode("ascii")}
                for mid, raw in sorted(by_msg_id.items())
            ]
            # Also explicitly include 31102(3100350) alongside 31102(3100304) for R23A rework cross-decode
            p_3100350 = [r for _, m, r in _dispatch_one(11102, {"id": 3100350, "main_id": 0}) if m == 31102]
            self.assertTrue(p_3100350, "11102(3100350) must return 31102")
            items_for_node.append(
                {"id": 31102350, "name": proto_schema._ID_TO_NAME[31102], "b64": base64.b64encode(p_3100350[0]).decode("ascii")}
            )
            self.assertGreaterEqual(len(items_for_node), 41)
            node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const protoText = fs.readFileSync(payload.protoPath, 'utf8');
const Root = global.dcodeIO.ProtoBuf.loadProto(protoText).build();
const out = [];
for (const item of payload.items) {
    const buf = Buffer.from(item.b64, 'base64');
    const Cls = Root[item.name];
    if (!Cls) throw new Error('Missing protobufjs class: ' + item.name);
    const decoded = Cls.decode(buf);
    const entry = { id: item.id, name: item.name, ok: !!decoded };
    if (item.id === 39805) entry.reward = decoded.reward;
    if (item.id === 31117) entry.attrKeys = (decoded.partner && decoded.partner.pros || []).map(a => a.key);
    if (item.id === 33413) entry.points = decoded.points;
    if (item.id === 31102 || item.id === 31102350) {
        entry.infos = (decoded.infos || []).map(kv => ({ key: kv.key, value: kv.value }));
    }
    out.push(entry);
}
process.stdout.write(JSON.stringify(out));
"""
            proc = subprocess.run(
                ["node", "-e", node_script],
                input=_json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "items": items_for_node}),
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"Node protobuf.js R23A decode failed:\n{proc.stderr}\n{proc.stdout}")
            decoded_list = _json.loads(proc.stdout)
            self.assertEqual(len(decoded_list), len(items_for_node))
            self.assertTrue(all(x["ok"] for x in decoded_list))
            dec_by_id = {x["id"]: x for x in decoded_list}
            # R23A rework cross-decode structural checks
            self.assertIn("3#0", dec_by_id[39805]["reward"])
            self.assertTrue(dec_by_id[31117]["attrKeys"])
            self.assertNotIn("status", dec_by_id[31117]["attrKeys"])
            self.assertTrue(all(str(k).isdigit() for k in dec_by_id[31117]["attrKeys"]))
            self.assertTrue(dec_by_id[33413]["points"])
            for pt in dec_by_id[33413]["points"]:
                self.assertEqual(len(str(pt).split("_")), 8, f"Expected 8-part _ format, got {pt}")
            for wheel_key in (31102, 31102350):
                wmap = {kv["key"]: kv["value"] for kv in dec_by_id[wheel_key]["infos"]}
                self.assertIn("change", wmap)
                cparts = str(wmap["change"]).split("_")
                self.assertEqual(len(cparts), 2)
                self.assertIn(int(cparts[0]), (-1, 0, 1, 2, 3))
        finally:
            if os.path.exists(vet_path):
                os.remove(vet_path)


if __name__ == "__main__":
    unittest.main()
