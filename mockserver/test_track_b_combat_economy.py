"""Track B (Combat/PVE-PVP, Economy/Shop/Recruit/Welfare, Partner/Synth Batch Ops) unit tests.

Strictly isolated from Track A files and uses only `r12b_*` temporary save clones.
"""

from __future__ import annotations

import base64
import copy
import json
import os
import random
import subprocess
import sys
import unittest
from typing import Any

MOCK_DIR = os.path.dirname(os.path.abspath(__file__))
if MOCK_DIR not in sys.path:
    sys.path.insert(0, MOCK_DIR)

import battle_engine
import config_loader
import handlers
import player_state
import proto_schema

REAL_SAVE_PATH = os.path.join(MOCK_DIR, "save_shjtest.json")
PROTOBUF_JS_PATH = r"E:\com\山海经\client\js\protobuf.min_395f6631.js"
PROTO_FILE_PATH = r"E:\com\山海经\client\resource\proto\proto_7e2aef26.proto"


class _DummySession:
    def __init__(self, uid: str) -> None:
        self.uid = uid


class TrackBTestBase(unittest.TestCase):
    """Base fixture cloning save_shjtest.json into an isolated save_r12b_*.json file."""

    TEMP_UID: str = "r12b_unit_base"

    @classmethod
    def setUpClass(cls) -> None:
        cls.dispatch: dict[int, Any] = {}
        handlers.register_all(cls.dispatch)
        with open(REAL_SAVE_PATH, "r", encoding="utf-8") as f:
            cls._real_save_snapshot = json.load(f)

    def setUp(self) -> None:
        self._cleanup_save()
        cloned = copy.deepcopy(self._real_save_snapshot)
        cloned["uid"] = self.TEMP_UID
        path = player_state._save_path(self.TEMP_UID)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cloned, f, ensure_ascii=False, indent=2)
        self.sess = _DummySession(self.TEMP_UID)

    def tearDown(self) -> None:
        self._cleanup_save()

    def _cleanup_save(self) -> None:
        path = player_state._save_path(self.TEMP_UID)
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass

    def _call(self, msg_id: int, payload: dict[str, Any] | None = None) -> dict[int, list[dict[str, Any]]]:
        handler = self.dispatch[msg_id]
        body = proto_schema.encode_by_id(msg_id, payload) if payload is not None else b""
        packets = handler(self.sess, body) or []
        out: dict[int, list[dict[str, Any]]] = {}
        for _kind, res_id, res_body in packets:
            name = proto_schema.get_msg_name(res_id)
            decoded = proto_schema.decode_msg(name, res_body) if name else {}
            out.setdefault(res_id, []).append(decoded)
        return out


class TestB1CombatAndPvePvp(TrackBTestBase):
    """B1: Battle engine client-replay fidelity + PVE/PVP real-save verification."""

    TEMP_UID = "r12b_unit_b1"

    def test_01_battle_engine_buff_ids_and_shenqi_skill_ids_valid(self) -> None:
        buff_cfg = config_loader.get_table("buffConfig")
        skill_cfg = config_loader.get_table("skillConfig")
        resolved = battle_engine._resolve_buff_ids(buff_cfg)

        # Real client BUFF_CONST.EFFECT_TYPE.SHIELD = [609, 613, 623, 625, 626]
        self.assertIn(int(buff_cfg[resolved["shield"]]["effect_type"]), (609, 613, 623, 625, 626))
        # Real client BUFF_CONST.EFFECT_TYPE.DOT = [702, 704, 706, 710]
        self.assertIn(int(buff_cfg[resolved["poison"]]["effect_type"]), (702, 704, 706, 710))
        # Real client BUFF_CONST.EFFECT_TYPE.RESURGENCE = [605, 620, 622, 994]
        self.assertIn(int(buff_cfg[resolved["nirvana"]]["effect_type"]), (605, 620, 622, 994))

        # Every shenqi active_id (including 5, 7, 9, 15 where 300101411+(id-1)*1000 is missing) must emit valid skillConfig ID and atk>=1
        st = player_state.load_player(self.TEMP_UID)
        skin_cfg = config_loader.get_table("partnerSkinConfig")
        p_units = battle_engine._build_player_units(st, skin_cfg)
        for sq_id in (1, 2, 5, 7, 9, 15):
            wave = battle_engine._apply_shenqi_opener(
                copy.deepcopy(p_units),
                [],
                {"unlocked": [sq_id], "active_id": sq_id, "levels": {str(sq_id): 5}, "stars": {str(sq_id): 2}},
                resolved,
            )
            self.assertIsNotNone(wave)
            sid = str(wave["atk_affect"]["skill_id"])
            self.assertIn(sid, skill_cfg, f"shenqi {sq_id} emitted invalid skill_id {sid}")
            for d in wave["atk_affect"]["datas"]:
                self.assertEqual(d["atk"], 1)
                self.assertFalse(str(d["hurt"]).startswith("906_"), "shield opener must not emit 906 heal")
                self.assertTrue(any(b.startswith(f"{resolved['shield']}#") and not b.startswith(f"{resolved['shield']}#0#") for b in d["buffs"]))

    def test_02_real_save_campaign_and_mechanics_never_emit_atk_zero_or_dead_actor(self) -> None:
        st = player_state.load_player(self.TEMP_UID)
        skill_cfg = config_loader.get_table("skillConfig")
        fight = battle_engine.solve_campaign_battle(st, seed=2026, write_json=False)
        self.assertEqual(fight["result"], 1)
        self.assertGreater(len(fight["wave_infos"]), 5)

        for w in fight["wave_infos"]:
            aff = w["atk_affect"]
            self.assertIn(str(aff["skill_id"]), skill_cfg)
            for d in aff["datas"]:
                self.assertGreaterEqual(int(d["atk"]), 1, f"atk=0 is skipped by client FightControl: {d}")
                self.assertGreaterEqual(int(d["hp"]), 0)

        # Verify revive (atk=2), reflect (914), lifesteal (906), self-buff, and death-rattle (NULL_SKILL_ID=300999991)
        buff_cfg = config_loader.get_table("buffConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        priority_map = config_loader.get_table("fightCurrencyConfig").get("targe_tpriority", {})
        coeffs = battle_engine.get_coefficients()

        attacker = battle_engine.CombatUnit(
            idx=2, side=0, uid="p_vamp", cid=12010212, name="吸血战", camp=1, orienta=1,
            level=80, star=8, carry="1020501", max_hp=20000, hp=15000, atk=12000,
            defense=400, speed=200, power=90000, atk_id=300101101,
            active_skills=[{
                "skill_id": 300101101, "release_round": 1, "cooldown": 1,
                "dmg_mul": 1.8, "heal_mul": 0.0, "target_mode": "single", "max_targets": 1,
                "effect_dec": "对敌方造成伤害，提升自身20%攻击持续2回合",
            }],
            lifesteal_pct=0.25,
        )
        defender = battle_engine.CombatUnit(
            idx=12, side=1, uid="e_phx", cid=12020812, name="涅槃盾", camp=2, orienta=2,
            level=80, star=8, carry="1020501", max_hp=6000, hp=6000, atk=2500,
            defense=200, speed=100, power=70000, atk_id=300101101, active_skills=[],
            revive_pct=0.40, reflect_pct=0.20,
            death_effects=[{"kind": "death_dmg", "pct": 0.50}],
        )
        sim = battle_engine._simulate_battle(
            [attacker], [defender],
            battle_id=402999010,
            lname="玩家_60001312_60100001_1_0",
            rname="敌方_60000003_60100001_2_0",
            awards=[],
            rng=random.Random(7),
            buff_cfg=buff_cfg,
            priority_map=priority_map,
            coeffs=coeffs,
        )
        self.assertTrue(defender.revive_used)
        self.assertTrue(defender.death_triggered)
        saw_revive_atk2 = False
        saw_self_buff = False
        saw_death_null_skill = False
        for w in sim["wave_infos"]:
            aff = w["atk_affect"]
            self.assertIn(str(aff["skill_id"]), skill_cfg)
            if int(aff["idx"]) == 12 and int(aff["skill_id"]) == 300999991:
                saw_death_null_skill = True
            for d in aff["datas"]:
                self.assertGreaterEqual(int(d["atk"]), 1)
                if int(d["idx"]) == 12 and int(d["atk"]) == 2 and str(d["hurt"]).startswith("906_"):
                    saw_revive_atk2 = True
                if int(d["idx"]) == 2 and any(b.startswith(f"{buff_ids['atk_up']}#") for b in d.get("buffs") or []):
                    saw_self_buff = True
        self.assertTrue(saw_revive_atk2, "Revive must emit atk=2 so client plays it after fatal atk=1")
        self.assertTrue(saw_self_buff, "Non-healer self-buff tags must be emitted in datas")
        self.assertTrue(saw_death_null_skill, "Death trigger wave must use NULL_SKILL_ID=300999991")

    def test_03_bahuang_three_distinct_batches_and_kf3v3_kingwar_real_profile(self) -> None:
        # Configure team 34, 35, 36 with different subsets of real save partners
        def _setup_teams(st: dict[str, Any]) -> None:
            ps = st["partners"]
            st["teams"]["34"] = {"form_id": 1, "form_list": [{"key": 2, "value": ps[0]["uid"]}, {"key": 4, "value": ps[1]["uid"]}]}
            st["teams"]["35"] = {"form_id": 1, "form_list": [{"key": 2, "value": ps[2]["uid"]}, {"key": 4, "value": ps[3]["uid"]}]}
            st["teams"]["36"] = {"form_id": 1, "form_list": [{"key": 2, "value": ps[4]["uid"]}, {"key": 4, "value": ps[5]["uid"]}]}
            st.setdefault("bahuang_ext", {})["bahuang_free"] = 5

        player_state.mutate_player(self.TEMP_UID, _setup_teams)
        res_bh = self._call(18210, {"playid": "rob_1", "my_teamId": [34, 35, 36], "is_tiao": 0, "rank": 10})
        self.assertEqual(len(res_bh.get(50001, [])), 3)
        batch_ids = [b["batch"] for b in res_bh[50001]]
        self.assertEqual(batch_ids, [0, 1, 2])
        # Distinct team compositions across the 3 batches (not identical deep copies)
        left_cids = [
            tuple(p["cid"] for p in b["player_infos"] if int(p["idx"]) < 10)
            for b in res_bh[50001]
        ]
        self.assertEqual(len(set(left_cids)), 3)

        # KF3v3 (ranks) and KingWar use real save role_name, head, vip_level
        st_real_prof = player_state.load_player(self.TEMP_UID)
        real_name = str((st_real_prof.get("role") or {}).get("role_name", "本地道君"))
        real_head = str((st_real_prof.get("role") or {}).get("head", 60001312))
        real_vip = int((st_real_prof.get("role") or {}).get("vip_level", 0) or 0)
        kf_ranks = self._call(15102, {"msg": 1})[35102][0]
        self.assertIn(real_name, kf_ranks["my_rank"]["team_name"])
        self.assertIn(real_head, kf_ranks["my_rank"]["teams"][0]["players"])
        self.assertIn(f"_{real_vip}_", kf_ranks["my_rank"]["teams"][0]["players"])

        # KF3v3 lxdata respects loss record (suc=0 -> my_suc=0, blood="0")
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("kf3v3", {}).setdefault("records", []).insert(
                0, {"jl_id": 99, "enemy_team_id": 2001, "suc": 0, "video_id": "missing_vid", "time": 1700000000}
            ),
        )
        lx = self._call(15116, {"ji_id": 99})[35116][0]
        self.assertEqual(lx["my_suc"], 0)
        self.assertEqual(lx["lists"][0]["suc_num"], 0)
        self.assertEqual(lx["lists"][0]["blood"], "0")

        kw_player = self._call(17309, {"player_id": "100001", "type": 1})[37309][0]
        self.assertIn("本地道君", kw_player["infos"])
        self.assertIn("60001312", kw_player["infos"])
        self.assertIn(f"_{real_vip}_", kw_player["infos"])

        # PVE TeamFB chat & Xliancam VIP 6 recognition
        chat_res = self._call(13706, {"content": "开打"})[33706][0]
        self.assertEqual(chat_res["info"]["vip"], real_vip)
        st_now = player_state.load_player(self.TEMP_UID)
        st_now["role"]["level"] = 180
        st_now["role"]["vip_level"] = 6
        from handlers import pve_handlers
        downs = pve_handlers._default_xliancam_downs(st_now)
        # 2 base + 12 lv_unlock (85..175) = 14 open slots at lv=180 (2026 trainroomConfig lv_unlock[12]=185)
        self.assertEqual(sum(1 for d in downs if d["type_num"] == 0), 14)

    def test_04_post_attack_and_counter_settlement_waves_and_chain_death_order(self) -> None:
        """P0-1, P1-1, P2-1, P2-2, P2-3: settlement waves (never ext), counter lifesteal, chained death order, PVE vip_level & PVP dict teams."""
        buff_cfg = config_loader.get_table("buffConfig")
        coeffs = config_loader.get_coefficients()
        rates0 = {"2301": 0.0, "2302": 0.0, "2303": 1.0, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0}

        # 1. P0-1 & P1-1: kill_heal, lifesteal, reflect & counterattack lifesteal emit dedicated 300999991 waves and keep ext=[]
        hunter = battle_engine.CombatUnit(
            idx=2, side=0, uid="b1_h", cid=12010212, name="hunter", camp=1, orienta=1,
            level=80, star=6, carry="1020501", max_hp=5000, hp=3000, atk=3000, defense=50,
            speed=300, power=50000, atk_id=300101101, active_skills=[], rates=dict(rates0),
            kill_chase=True, kill_heal_pct=0.20, lifesteal_pct=0.25,
        )
        e_weak = battle_engine.CombatUnit(
            idx=12, side=1, uid="b1_w", cid=12010212, name="weak", camp=2, orienta=1,
            level=10, star=1, carry="1020501", max_hp=10, hp=10, atk=10, defense=10,
            speed=50, power=100, atk_id=300101101, active_skills=[], rates=dict(rates0),
        )
        e_tank = battle_engine.CombatUnit(
            idx=14, side=1, uid="b1_t", cid=12010212, name="tank", camp=2, orienta=2,
            level=50, star=5, carry="1020501", max_hp=10000, hp=9000, atk=400, defense=50,
            speed=40, power=10000, atk_id=300101101, active_skills=[], rates=dict(rates0),
            reflect_pct=0.10, counter_pct=1.0, lifesteal_pct=0.50,
        )
        sim = battle_engine._simulate_battle(
            [hunter],
            [e_weak, e_tank],
            battle_id=9907,
            lname="L",
            rname="R",
            awards=[],
            rng=random.Random(11),
            buff_cfg=buff_cfg,
            priority_map={"2": [12, 14], "14": [2]},
            coeffs=coeffs,
            guarantee_win=False,
        )
        # Never emit atk_affect.ext (client FightControl.dealAtkHurt misapplies ext to hit target)
        for w in sim["wave_infos"]:
            self.assertEqual(w["atk_affect"]["ext"], [])
        # Main attack wave 0 keeps target datas clean ([12, 14]); post-attack wave 1 settles hunter's heal via 300999991
        w0 = sim["wave_infos"][0]["atk_affect"]
        self.assertEqual([d["idx"] for d in w0["datas"]], [12, 14])
        w1 = sim["wave_infos"][1]["atk_affect"]
        self.assertEqual(int(w1["skill_id"]), 300999991)
        self.assertEqual(int(w1["idx"]), 2)
        self.assertTrue(any(int(d["idx"]) == 2 and str(d["hurt"]).startswith("906_") for d in w1["datas"]))
        # Later waves against reflect+counter+lifesteal tank emit hunter reflect wave AND tank counter lifesteal wave
        saw_reflect_wave = any(
            int(w["atk_affect"]["skill_id"]) == 300999991
            and int(w["atk_affect"]["idx"]) == 2
            and any(int(d["idx"]) == 2 and str(d["hurt"]).startswith("903_-") for d in w["atk_affect"]["datas"])
            for w in sim["wave_infos"]
        )
        saw_counter_ls_wave = any(
            int(w["atk_affect"]["skill_id"]) == 300999991
            and int(w["atk_affect"]["idx"]) == 14
            and any(int(d["idx"]) == 14 and str(d["hurt"]).startswith("906_") for d in w["atk_affect"]["datas"])
            for w in sim["wave_infos"]
        )
        self.assertTrue(saw_reflect_wave, "Reflect damage must settle on actor via 300999991 wave")
        self.assertTrue(saw_counter_ls_wave, "Counterattack lifesteal must settle on counterer via 300999991 wave")
        self.assertGreater(e_tank.heal_done, 0)

        # 2. P2-1: Chained death trigger wave ordering (parent martyr A emits wave BEFORE chained victim B)
        killer = battle_engine.CombatUnit(
            idx=2, side=0, uid="cd_k", cid=12010212, name="killer", camp=1, orienta=1,
            level=50, star=5, carry="1020501", max_hp=5000, hp=5000, atk=2000, defense=10,
            speed=300, power=20000, atk_id=300101101, active_skills=[], rates=dict(rates0),
        )
        ally_bomb = battle_engine.CombatUnit(
            idx=4, side=0, uid="cd_b", cid=12010212, name="ally_bomb", camp=1, orienta=1,
            level=50, star=5, carry="1020501", max_hp=100, hp=10, atk=500, defense=10,
            speed=50, power=5000, atk_id=300101101, active_skills=[], rates=dict(rates0),
            death_effects=[{"kind": "death_dmg", "pct": 1.0}],
        )
        enemy_bomb = battle_engine.CombatUnit(
            idx=12, side=1, uid="cd_a", cid=12010212, name="enemy_bomb", camp=2, orienta=1,
            level=50, star=5, carry="1020501", max_hp=10, hp=10, atk=500, defense=10,
            speed=40, power=5000, atk_id=300101101, active_skills=[], rates=dict(rates0),
            death_effects=[{"kind": "death_dmg", "pct": 1.0}],
        )
        enemy_spare = battle_engine.CombatUnit(
            idx=14, side=1, uid="cd_s", cid=12010212, name="spare", camp=2, orienta=1,
            level=50, star=5, carry="1020501", max_hp=5000, hp=5000, atk=10, defense=10,
            speed=20, power=5000, atk_id=300101101, active_skills=[], rates=dict(rates0),
        )
        sim_cd = battle_engine._simulate_battle(
            [killer, ally_bomb],
            [enemy_bomb, enemy_spare],
            battle_id=9908,
            lname="L",
            rname="R",
            awards=[],
            rng=random.Random(13),
            buff_cfg=buff_cfg,
            priority_map={"2": [12, 14]},
            coeffs=coeffs,
            guarantee_win=False,
        )
        dr_order = [
            int(w["atk_affect"]["idx"])
            for w in sim_cd["wave_infos"]
            if int(w["atk_affect"]["skill_id"]) == 300999991 and int(w["atk_affect"]["idx"]) in (12, 4)
        ]
        self.assertEqual(dr_order[:2], [12, 4], "Parent death trigger (12) must appear BEFORE chained death trigger (4)")

        # 3. P2-2: PVE daily reset reads role.vip_level (6 on real save) for camp_story vip_free
        from handlers import pve_handlers, pvp_handlers
        st_pve = player_state.load_player(self.TEMP_UID)
        st_pve["role"].pop("vip", None)
        st_pve["role"]["vip_level"] = 6
        st_pve["pve_reset_date"] = "1999-01-01"
        pve_handlers._ensure_pve_daily_reset(st_pve)
        cb_cfg = config_loader.get_table("campbiographyConfig") or {}
        expected_vip_times = int(cb_cfg.get("vip_free", 10) or 10)
        self.assertEqual(int(st_pve["camp_story"]["times"]), expected_vip_times)

        # 4. P2-3: PVP _my_partner_infos parses dict-shaped teams["1"]["form_list"] accurately
        st_pvp = player_state.load_player(self.TEMP_UID)
        p_tail = st_pvp["partners"][-2:]
        st_pvp["teams"]["1"] = {
            "form_id": 1,
            "form_list": [{"key": 2, "value": p_tail[0]["uid"]}, {"key": 4, "value": p_tail[1]["uid"]}],
        }
        picked = pvp_handlers._my_partner_infos(st_pvp, limit=5)
        self.assertEqual([p["uid"] for p in picked], [p_tail[0]["uid"], p_tail[1]["uid"]])

    def test_05_aoe_lifesteal_reflect_monotonic_hp_order_and_node_decode(self) -> None:
        """R13 B0: multi-target AOE lifesteal/reflect/self-heal HP transitions stay strictly chronological & monotonic."""
        buff_cfg = config_loader.get_table("buffConfig")
        coeffs = config_loader.get_coefficients()
        rates0 = {"2301": 0.0, "2302": 0.0, "2303": 1.0, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0}

        # Scenario 1: AOE caster hits 3 targets: T1 (reflect 35%), T2 (no reflect), T3 (reflect 20%)
        # Plus active skill grants self-buff AND self-heal!
        caster = battle_engine.CombatUnit(
            idx=2, side=0, uid="b0_caster", cid=12010212, name="aoe_vamp", camp=1, orienta=1,
            level=80, star=8, carry="1020501", max_hp=10000, hp=6000, atk=3000, defense=50,
            speed=300, power=80000, atk_id=300101101,
            active_skills=[{
                "skill_id": 300101101, "release_round": 1, "cooldown": 5,
                "dmg_mul": 1.0, "heal_mul": 0.15, "is_self_heal": True,
                "target_mode": "all", "max_targets": 5, "guaranteed_hit": True,
                "effect_dec": "对敌方全体造成伤害，提升自身20%攻击持续2回合",
            }],
            rates=dict(rates0),
            lifesteal_pct=0.10,
        )
        e1 = battle_engine.CombatUnit(
            idx=12, side=1, uid="b0_e1", cid=12010212, name="ref1", camp=2, orienta=2,
            level=50, star=5, carry="1020501", max_hp=50000, hp=50000, atk=50, defense=50,
            speed=10, power=10000, atk_id=300101101, active_skills=[], rates=dict(rates0),
            reflect_pct=0.35,
        )
        e2 = battle_engine.CombatUnit(
            idx=14, side=1, uid="b0_e2", cid=12010212, name="plain2", camp=2, orienta=1,
            level=50, star=5, carry="1020501", max_hp=50000, hp=50000, atk=50, defense=50,
            speed=10, power=10000, atk_id=300101101, active_skills=[], rates=dict(rates0),
            reflect_pct=0.0,
        )
        e3 = battle_engine.CombatUnit(
            idx=16, side=1, uid="b0_e3", cid=12010212, name="ref3", camp=2, orienta=2,
            level=50, star=5, carry="1020501", max_hp=50000, hp=50000, atk=50, defense=50,
            speed=10, power=10000, atk_id=300101101, active_skills=[], rates=dict(rates0),
            reflect_pct=0.20,
        )
        sim = battle_engine._simulate_battle(
            [caster], [e1, e2, e3],
            battle_id=99130, lname="L", rname="R", awards=[],
            rng=random.Random(13), buff_cfg=buff_cfg,
            priority_map={"2": [12, 14, 16]}, coeffs=coeffs,
            guarantee_win=False, max_bouts=1,
        )

        # Trace EVERY wave affecting caster (idx=2) in bout 1 before enemies act
        cur_hp = 6000
        caster_events: list[tuple[str, int]] = []
        for w in sim["wave_infos"]:
            aff = w["atk_affect"]
            if int(aff["idx"]) != 2:
                break
            self.assertEqual(aff["ext"], [])
            for d in aff["datas"]:
                if int(d["idx"]) != 2:
                    continue
                hurt = str(d["hurt"])
                hp_val = int(d["hp"])
                caster_events.append((hurt, hp_val))
                if hurt.startswith("906_"):
                    amt = int(hurt.split("_", 1)[1])
                    self.assertGreaterEqual(hp_val, cur_hp, f"Heal wave must not drop HP: {cur_hp} -> {hp_val} ({hurt})")
                    self.assertEqual(hp_val, min(caster.max_hp, cur_hp + amt))
                elif hurt.startswith("903_-"):
                    amt = int(hurt.split("_-", 1)[1])
                    self.assertLess(hp_val, cur_hp, f"Reflect wave must decrease HP: {cur_hp} -> {hp_val} ({hurt})")
                    self.assertEqual(hp_val, max(0, cur_hp - amt))
                elif hurt == "903_0":
                    self.assertEqual(hp_val, cur_hp, f"Zero-hurt self-buff must keep pre-attack HP: {cur_hp} vs {hp_val}")
                cur_hp = hp_val

        # Expect alternating heal/reflect/heal/reflect/heal segments:
        # main wave self-buff(903_0) -> T1 heal -> T1 reflect -> T2+T3 coalesced heal -> T3 reflect -> active self-heal
        kinds = ["heal" if h.startswith("906_") else ("reflect" if h.startswith("903_-") else "buff") for h, _ in caster_events]
        self.assertIn("buff", kinds)
        self.assertGreaterEqual(kinds.count("heal"), 3, f"Expected chronological heal segments, got {caster_events}")
        self.assertEqual(kinds.count("reflect"), 2, f"Expected 2 separate reflect segments, got {caster_events}")
        self.assertEqual(kinds[-1], "heal", "Trailing active self-heal must settle last so final HP is authoritative")

        # Scenario 2: AOE where last target has NO reflect (T1 reflect -> T2 heal only) -> final wave HP must equal exact caster.hp!
        caster2 = battle_engine.CombatUnit(
            idx=2, side=0, uid="b0_c2", cid=12010212, name="aoe_tail_heal", camp=1, orienta=1,
            level=80, star=8, carry="1020501", max_hp=10000, hp=6000, atk=2000, defense=50,
            speed=300, power=80000, atk_id=300101101,
            active_skills=[{
                "skill_id": 300101101, "release_round": 1, "cooldown": 5,
                "dmg_mul": 1.0, "heal_mul": 0.0, "target_mode": "all", "max_targets": 5,
                "guaranteed_hit": True, "effect_dec": "对敌方全体造成伤害",
            }],
            rates=dict(rates0), lifesteal_pct=0.10,
        )
        t_ref = battle_engine.CombatUnit(
            idx=12, side=1, uid="b0_t1", cid=12010212, name="t1", camp=2, orienta=2,
            level=50, star=5, carry="1020501", max_hp=50000, hp=50000, atk=1, defense=50,
            speed=10, power=10000, atk_id=300101101, active_skills=[], rates=dict(rates0),
            reflect_pct=0.40,
        )
        t_no_ref = battle_engine.CombatUnit(
            idx=14, side=1, uid="b0_t2", cid=12010212, name="t2", camp=2, orienta=1,
            level=50, star=5, carry="1020501", max_hp=50000, hp=50000, atk=1, defense=50,
            speed=10, power=10000, atk_id=300101101, active_skills=[], rates=dict(rates0),
            reflect_pct=0.0,
        )
        sim2 = battle_engine._simulate_battle(
            [caster2], [t_ref, t_no_ref],
            battle_id=99131, lname="L", rname="R", awards=[],
            rng=random.Random(17), buff_cfg=buff_cfg,
            priority_map={"2": [12, 14]}, coeffs=coeffs,
            guarantee_win=False, max_bouts=1,
        )
        c2_waves = [
            (str(d["hurt"]), int(d["hp"]))
            for w in sim2["wave_infos"]
            if int(w["atk_affect"]["idx"]) == 2
            for d in w["atk_affect"]["datas"]
            if int(d["idx"]) == 2
        ]
        # Must be [heal(T1), reflect(T1), heal(T2)] so HP goes up -> down -> up, ending on exact live hp!
        self.assertEqual(len(c2_waves), 3, f"Expected 3 chronological segments, got {c2_waves}")
        self.assertTrue(c2_waves[0][0].startswith("906_") and c2_waves[0][1] > 6000)
        self.assertTrue(c2_waves[1][0].startswith("903_-") and c2_waves[1][1] < c2_waves[0][1])
        self.assertTrue(c2_waves[2][0].startswith("906_") and c2_waves[2][1] > c2_waves[1][1])

        # Node protobuf.min.js cross-decode verification on both 50001 battle reports
        encoded_items = []
        for idx_s, s_rep in enumerate((sim, sim2)):
            raw = proto_schema.encode_by_id(50001, s_rep)
            encoded_items.append({"name": proto_schema.get_msg_name(50001), "b64": base64.b64encode(raw).decode("ascii"), "tag": idx_s})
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
    const decoded = Cls.decode(buf);
    out.push({ tag: item.tag, waves: decoded.wave_infos.length, result: decoded.result });
}
process.stdout.write(JSON.stringify(out));
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "items": encoded_items}),
            text=True, capture_output=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node protobuf.min.js decode failed:\n{proc.stderr}\n{proc.stdout}")
        decoded_res = json.loads(proc.stdout)
        self.assertEqual(decoded_res[0]["waves"], len(sim["wave_infos"]))
        self.assertEqual(decoded_res[1]["waves"], len(sim2["wave_infos"]))

    def test_06_r13_b1_pve_and_pvp_longtail_guards(self) -> None:
        """R13 B1: PVE/PVP mid-tail & long-tail anti-exploit, cap, idempotency & cross-day guards."""
        # 1. PVE 10507 rejects fabricated task_uid & insufficient currency; 10516 blocks free speedup when 0 jade
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("adventure", {}).pop("dispatch_tasks", None),
        )
        r_fake_task = self._call(10507, {"task_id": "1", "task_uid": "fake_999", "uids": []})[30507][0]
        self.assertEqual(r_fake_task["task_uid"], "")
        tasks_now = self._call(10506, {"msg": 1})[30506][0]["task_list"]
        tid, tuid = tasks_now[0]["key"].split("_", 1)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (st["currencies"].__setitem__("200000006", 100000), st["currencies"].__setitem__("200000003", 0)),
        )
        r_start = self._call(10507, {"task_id": tid, "task_uid": tuid, "uids": []})[30507][0]
        self.assertEqual(r_start["task_uid"], tuid)
        r_free_all = self._call(10516, {"msg": 1})[30516][0]
        self.assertEqual(r_free_all["suc"], 0, "10516 must not bypass speedup cost when jade == 0")

        # 2. PVE 12106 blocks alternating dianid=1/2/1/2 infinite farm
        self.assertEqual(self._call(12106, {"dianid": 1})[32106][0]["suc"], 1)
        self.assertEqual(self._call(12106, {"dianid": 2})[32106][0]["suc"], 1)
        self.assertEqual(self._call(12106, {"dianid": 1})[32106][0]["suc"], 0, "12106 must remember all claimed dianids")
        self.assertEqual(self._call(12106, {"dianid": 0})[32106][0]["suc"], 0)

        # 3. PVE 12901/12903 VIP 6 recognition (role.vip_level=6 -> vip_buy & vip_free)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (st["role"].pop("vip", None), st["role"].__setitem__("vip_level", 6)),
        )
        from handlers import pve_handlers
        cb_cfg = config_loader.get_table("campbiographyConfig") or {}
        st_cs = player_state.load_player(self.TEMP_UID)
        self.assertEqual(pve_handlers._camp_story_free_times(cb_cfg, st_cs), int(cb_cfg.get("vip_free", 12)))
        self.assertEqual(len(pve_handlers._camp_story_buy_list(cb_cfg, st_cs)), len(cb_cfg.get("vip_buy") or []))

        # 4. PVE 13707 type=2 & 13708 type=2 no infinite claim / no fabricated tid
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("team_fb", {}).setdefault("trials", {}).__setitem__("xl_pass", "1#3_2#3_3#3"),
        )
        jade_pre = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003))
        self._call(13707, {"type": 2})
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), jade_pre)
        self._call(13708, {"type": 2, "id": 999})
        self._call(13708, {"type": 2, "id": 3})  # unearned status 0
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), jade_pre)

        # 5. PVE 14002 blocks pass=999999 & repeat farm; 16102 blocks bogus towIndex; 18304 blocks bogus small_id
        self.assertNotIn(50001, self._call(14002, {"type": 1, "pass": 999999}))
        self.assertNotIn(50001, self._call(16102, {"towIndex": 999999}))
        self.assertNotIn(50001, self._call(18304, {"small_id": 999999, "battle_index": 1}))

        # 6. PVE 19901 rejects bid=999999 & clamps lv <= 100
        self._call(19901, {"type": 2, "id": 999999, "num": 50})
        self.assertFalse(any(int(b.get("id", 0)) == 999999 for b in (player_state.load_player(self.TEMP_UID).get("holy_beast") or {}).get("beasts") or []))

        # 7. PVP zero-balance guards: 12608, 15008, 13511, 17213 all block at 0 currency
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st["currencies"].__setitem__("200000002", 0),
                st["currencies"].__setitem__("200000003", 0),
                st["currencies"].__setitem__("200000012", 0),
            ),
        )
        self.assertNotIn(50006, self._call(12608, {"pointid": "1", "shopid": 1, "num": 5}))
        self.assertEqual(self._call(15008, {"player_id": "100001", "num": 100})[35008][0]["success"], 0)
        self.assertEqual(self._call(13511, {"player_id": "100001", "num": 100})[33511][0]["success"], 0)
        self.assertEqual(self._call(17213, {"type": 1, "num": 5, "function_type": 1})[37213][0]["result_list"], [])

        # 8. PVP 15003 rejects fabricated task_id=99; 15009 caps daily redbag at 3; 17232 op=3 no refund when shenjue_id==0
        self.assertEqual(self._call(15003, {"msg": 2, "task_id": 99})[35003][0]["success"], 0)
        for _ in range(3):
            self._call(15009, {"type": 2})
        self.assertNotIn(50006, self._call(15009, {"type": 2}), "15009 4th redbag in same day must be capped")
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("shenqi", {}).setdefault("details", {}).setdefault("1", {}).__setitem__("shenjue_id", 0))
        self.assertNotIn(50006, self._call(17232, {"shenqi_id": 1, "type": 3, "opt": 0}), "17232 reset at 0 must not print gold")

        # 9. PVP 10404 rejects out-of-range index=999; 12602 rejects bogus pointid=999; 18204 caps at 5/day
        self.assertEqual(self._call(10404, {"type": 1, "index": 999, "cid": "12010212"})[30404][0]["state"], 0)
        self.assertNotIn(50001, self._call(12602, {"challgetype": "1", "pointid": "999"}))
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("bahuang_ext", {}).__setitem__("loved_today", []))
        for i in range(5):
            self.assertIn(50006, self._call(18204, {"playid": f"rob_{i + 1}"}))
        self.assertNotIn(50006, self._call(18204, {"playid": "rob_999"}), "18204 must cap daily worships at 5")

        # 10. PVP 12202 blocks locked/deployed partner & 12203 blocks mismatched lastuid != pending_uid
        def _prep_12202_guard(st: dict[str, Any]) -> None:
            st["partners"][0]["is_lock"] = 1
            player_state.add_partner(st, 12010105, level=1, star=0)
            st["partners"][-1]["is_lock"] = 0
            player_state._add_award_to_state(st, 203000008, 100)

        player_state.mutate_player(self.TEMP_UID, _prep_12202_guard)
        st_12202 = player_state.load_player(self.TEMP_UID)
        p0_uid = st_12202["partners"][0]["uid"]
        p1_uid = st_12202["partners"][-1]["uid"]
        self.assertEqual(self._call(12202, {"uid": p0_uid})[32202][0]["suc"], 0)
        self.assertEqual(self._call(12202, {"uid": p1_uid})[32202][0]["suc"], 1)
        self.assertEqual(self._call(12203, {"lastuid": p0_uid})[32203][0]["suc"], 0, "12203 must reject mismatched lastuid")


class TestB2ShopRecruitWelfare(TrackBTestBase):
    """B2: All-shop refresh/limits/0-balance, recruit 1/10/100/pity/proportional cost, and free direct-buy welfare."""

    TEMP_UID = "r12b_unit_b2"

    def test_01_all_shops_refresh_limits_and_zero_balance(self) -> None:
        all_shops = self._call(11401, {"msg": 1, "shop_id": ""})[31401][0]["shopdatas"]
        sids = {sd["shopid"] for sd in all_shops}
        for req_sid in ("1010", "1021", "1033", "1034", "2001", "3001", "5001", "6001", "7001", "8001", "9001", "9002", "9006"):
            self.assertIn(req_sid, sids, f"Missing shop_id {req_sid} in 11401 all-shops list")
        # Activity/exchange shops (e.g. 9003, 9101) remain queryable on demand via 11405
        self.assertGreater(len(self._call(11405, {"shop_id": "9003"})[31405][0]["shop_data"]["items"]), 0)

        # Invalid/unknown shop refresh must NOT mutate refresh_count
        self._call(11403, {"shopid": "999999", "typenum": 1})
        self.assertNotIn("999999", (player_state.load_player(self.TEMP_UID).get("shop") or {}).get("refresh_count", {}))

        # Shop 9006 item 9006003 (cost=[200000037, 2500], limit=3) buy to limit -> blocked -> 11403 refresh restores limit
        player_state.mutate_player(self.TEMP_UID, lambda st: st["currencies"].__setitem__("200000037", 20000))
        r_buy = self._call(11402, {"id": 9006003, "num": 3, "type": 1})[31402][0]
        self.assertEqual(r_buy["success"], 1)
        self.assertEqual(r_buy["num"], 0)
        r_over = self._call(11402, {"id": 9006003, "num": 1, "type": 1})[31402][0]
        self.assertEqual(r_over["success"], 0)
        r_ref = self._call(11403, {"shopid": "9006", "typenum": 1})[31403][0]["shopdata"]
        it_9006003 = next(it for it in r_ref["items"] if it["id"] == 9006003)
        self.assertEqual(it_9006003["num"], 3)

        # P1-2: Non-refreshable shops (e.g. 1010, 1031, 9002) reject 11403 without clearing bought limits
        player_state.mutate_player(self.TEMP_UID, lambda st: st["currencies"].__setitem__("200000003", 5000))
        self._call(11402, {"id": 1010010, "num": 2, "type": 1})
        r_nonref = self._call(11403, {"shopid": "1010", "typenum": 1})[31403][0]["shopdata"]
        it_1010010 = next(it for it in r_nonref["items"] if it["id"] == 1010010)
        self.assertEqual(it_1010010["num"], 3, "Non-refreshable shop 1010 must NOT reset bought count")
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["shop"].get("refresh_count", {}).get("1010", 0)), 0)

        # Zero balance blocks paid shop purchase, paid shop refresh & 19302 treasure draw (P1-3)
        def _zero_jade(st: dict[str, Any]) -> None:
            st["currencies"]["200000003"] = 0
            st.setdefault("shop", {}).setdefault("refresh_count", {})["9001"] = 5  # free=5 exhausted

        player_state.mutate_player(self.TEMP_UID, _zero_jade)
        r_zero_buy = self._call(11402, {"id": 1010010, "num": 1, "type": 1})[31402][0]
        self.assertEqual(r_zero_buy["success"], 0)
        self._call(11403, {"shopid": "9001", "typenum": 1})
        st_after = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_after["currencies"]["200000003"]), 0)
        self.assertEqual(int(st_after["shop"]["refresh_count"]["9001"]), 5)

        # P1-3 negative: 19302 draw blocked at 0 jade (empty result_list, no mutation)
        r_tr_zero = self._call(19302, {"type": 1, "num": 1})[39302][0]
        self.assertEqual(r_tr_zero["result_list"], [])
        # P1-3 positive: fund jade -> 19302 deducts 100*num, clamps level/lv <= 20, records real role_name
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st["currencies"].__setitem__("200000003", 500),
                st.setdefault("treasure_ext", {}).__setitem__("lv", 20),
                st["treasure_ext"].__setitem__("items", [{"id": "1010101", "cid": "1010101", "level": 20, "score": 2000, "activation": 1, "special": 0, "power": 10000}]),
            ),
        )
        r_tr_ok = self._call(19302, {"type": 1, "num": 2})[39302][0]
        self.assertEqual(len(r_tr_ok["result_list"]), 2)
        st_tr_post = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_tr_post["currencies"]["200000003"]), 300)
        self.assertEqual(int(st_tr_post["treasure_ext"]["lv"]), 20)
        self.assertEqual(int(st_tr_post["treasure_ext"]["items"][0]["level"]), 20)
        news = self._call(19303, {"msg": 1})[39303][0]["news"]
        self.assertTrue(any("本地道君" in str(n.get("value", "")) for n in news))

    def test_02_recruit_single_10_100_pity_and_proportional_cost(self) -> None:
        # Exhaust free pull on pool 1, then verify 15-pull charges 15 eggs (not 10!)
        def _prep_eggs(st: dict[str, Any]) -> None:
            st.setdefault("recruit", {}).setdefault("free_ts", {})["1"] = 9999999999
            st["recruit"]["pity_5"] = 27  # 1 pull away from guaranteed_5 (28)
            st["recruit"]["first_pool1_done"] = True
            # Normalize 203000002 count to exact 120
            st["bag"] = [it for it in st.get("bag", []) if int(it.get("cid", 0)) != 203000002]
            player_state.add_item(st, 203000002, count=120)

        player_state.mutate_player(self.TEMP_UID, _prep_eggs)

        # 1-pull triggers 28-pull guaranteed 5-star pity
        r1 = self._call(10602, {"type": 1, "num": 1, "check": 0})[30602][0]
        self.assertEqual(len(r1["result_list"]), 1)
        partner_cfg = config_loader.get_table("partnerConfig")
        self.assertGreaterEqual(int(partner_cfg[str(r1["result_list"][0])]["quality"]), 5)
        self.assertEqual(player_state.load_player(self.TEMP_UID)["recruit"]["pity_5"], 0)

        # Non-multiple 15-pull must deduct 15 eggs (119 -> 104), NOT 10
        r15 = self._call(10602, {"type": 1, "num": 15, "check": 0})[30602][0]
        self.assertEqual(len(r15["result_list"]), 15)
        eggs_after_15 = sum(int(it.get("count", 0)) for it in player_state.load_player(self.TEMP_UID)["bag"] if int(it.get("cid", 0)) == 203000002)
        self.assertEqual(eggs_after_15, 104)

        # 100-pull (百连) deducts exact 100 eggs (104 -> 4), grants 100 partners & 2000 points
        pts_before_100 = int(player_state.load_player(self.TEMP_UID)["recruit"]["points"])
        r100 = self._call(10602, {"type": 1, "num": 100, "check": 0})[30602][0]
        self.assertEqual(len(r100["result_list"]), 100)
        st_post = player_state.load_player(self.TEMP_UID)
        eggs_after_100 = sum(int(it.get("count", 0)) for it in st_post["bag"] if int(it.get("cid", 0)) == 203000002)
        self.assertEqual(eggs_after_100, 4)
        self.assertEqual(int(st_post["recruit"]["points"]), pts_before_100 + 2000)

        # Pool 4 points summon consumes 1000 points and yields 1 partner
        r_p4 = self._call(10602, {"type": 4, "num": 1})[30602][0]
        self.assertEqual(len(r_p4["result_list"]), 1)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["recruit"]["points"]), pts_before_100 + 1000)

        # Real player name in Fire/Tournament/Zhuchuang
        fire = self._call(17801, {"msg": 1})[37801][0]
        self.assertEqual(fire["roles"][0]["name"], "本地道君")

    def test_03_free_direct_buy_and_welfare_red_dot_clear(self) -> None:
        # Reset daily flags on cloned save so fresh claims can be verified cleanly
        def _reset_daily(st: dict[str, Any]) -> None:
            wf = st.setdefault("welfare", {})
            wf["gift_daily_rem"] = 1
            wf["tequan_daily_rem"] = 1
            wf["vip_card_claimed"] = False
            wf["charge_bought"] = {}
            wf["tequan_bought"] = {}

        player_state.mutate_player(self.TEMP_UID, _reset_daily)

        # 1. Free direct-buy (11002): Month card 102, Privilege 120, Growth Fund 301, Battle Pass 701
        for cid in (102, 120, 301, 701):
            res = self._call(11002, {"id": cid})
            self.assertEqual(res[31002][0]["success"], 1, f"Direct buy {cid} should succeed without real payment")
            # Duplicate one-time purchase is blocked (no farming!)
            res_dup = self._call(11002, {"id": cid})
            self.assertEqual(res_dup[31002][0]["success"], 0, f"Duplicate buy {cid} must be blocked")

        # 2. 11004 daily free gift pushes 31003 with meirili="0" so red dot clears immediately
        r_gift = self._call(11004, {"type": 1})
        self.assertEqual(r_gift[31004][0]["success"], 1)
        self.assertIn(31003, r_gift)
        kv3 = {x["key"]: x["value"] for x in r_gift[31003][0]["infos"]}
        self.assertEqual(kv3.get("meirili"), "0")
        self.assertEqual(self._call(11004, {"type": 1})[31004][0]["success"], 0)

        # 3. 11011 privilege daily gift pushes 31005 with meirili="0"
        r_tq = self._call(11011, {"msg": 1})
        self.assertEqual(r_tq[31011][0]["success"], 1)
        self.assertIn(31005, r_tq)
        kv5 = {x["key"]: x["value"] for x in r_tq[31005][0]["infos"]}
        self.assertEqual(kv5.get("meirili"), "0")
        self.assertEqual(self._call(11011, {"msg": 1})[31011][0]["success"], 0)

        # 4. 11009 VIP daily welfare: first claim state=2, duplicate claim MUST STILL return state=2 (NOT 1!)
        r_vc1 = self._call(11009, {"msg": 1})[31009][0]
        self.assertEqual(r_vc1["success"], 1)
        self.assertEqual(r_vc1["state"], 2)
        r_vc2 = self._call(11009, {"msg": 1})[31009][0]
        self.assertEqual(r_vc2["success"], 0)
        self.assertEqual(r_vc2["state"], 2)

        # 5. Customer chat / KTV use real role_name ("本地道君") & live vip_level (upgraded from 6 -> 7 after direct buys)
        c_res = self._call(11308, {"infos": "你好", "to_player_id": ""})[31308][0]["infos"]
        self.assertEqual(c_res["name"], "本地道君")
        live_vip = int(player_state.load_player(self.TEMP_UID)["role"]["vip_level"])
        self.assertGreaterEqual(live_vip, 6)
        self.assertEqual(c_res["vip"], live_vip)

    def test_04_greek_temple_and_treasure_config_caps(self) -> None:
        """Verify config-consistent upper bounds on 17503 (godEquip 20/5), 17704/17705 (templeConfig 30), and 19301 (20/5)."""
        # 1. 17503 Greek godEquip level <= 20 (godEquipLevelConfig 0..20) & star <= 5 (godEquipConfig 1..5)
        eq_uid_box: list[str] = []

        def _seed_geq(st: dict[str, Any]) -> None:
            it = player_state.add_item(st, 50010101, count=1, item_type=2)
            it["level"] = 18
            it["star"] = 4
            eq_uid_box.append(str(it["uid"]))

        player_state.mutate_player(self.TEMP_UID, _seed_geq)
        g_uid = eq_uid_box[0]

        # Positive: +5 clamps cleanly at level=20, star 4 -> 5
        self._call(17503, {"type": 1, "uid": g_uid, "num": 5})
        self._call(17503, {"type": 2, "uid": g_uid, "num": 1})
        eq_cap = next(it for it in player_state.load_player(self.TEMP_UID)["bag"] if str(it.get("uid")) == g_uid)
        self.assertEqual(int(eq_cap["level"]), 20)
        self.assertEqual(int(eq_cap["star"]), 5)

        # Negative: at cap (20/5), further op 1 and op 2 must no-op (no 50003 sync, no overflow)
        res_lv_over = self._call(17503, {"type": 1, "uid": g_uid, "num": 3})
        res_st_over = self._call(17503, {"type": 2, "uid": g_uid, "num": 1})
        self.assertEqual(res_lv_over, {})
        self.assertEqual(res_st_over, {})
        eq_after = next(it for it in player_state.load_player(self.TEMP_UID)["bag"] if str(it.get("uid")) == g_uid)
        self.assertEqual((int(eq_after["level"]), int(eq_after["star"])), (20, 5))

        # 2. 17704 & 17705 GodsTemple temple_lv <= 30 (templeConfig 1..30)
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("greek_temple", {}).__setitem__("temple_lv", 29))
        # Positive: 29 -> 30 succeeds and awards currency
        r_tp_ok = self._call(17704, {"chapter": "1", "node": "2"})
        self.assertEqual(r_tp_ok[37704][0]["props"], "200000003#50")
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["greek_temple"]["temple_lv"]), 30)

        # Negative: at cap 30, both 17704 and 17705 refuse to exceed 30 or grant extra currency
        jade_cap = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003))
        gold_cap = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002))
        r_tp_cap = self._call(17704, {"chapter": "1", "node": "3"})
        r_ta_cap = self._call(17705, {"chapter": "1", "node": "3", "dot": "dot_cap"})
        self.assertEqual(r_tp_cap[37704][0]["props"], "")
        self.assertEqual(r_ta_cap[37705][0]["props"], "")
        self.assertEqual(int(r_ta_cap[37705][0]["state"]), 0)
        st_gt = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_gt["greek_temple"]["temple_lv"]), 30)
        self.assertEqual(int(player_state.get_currency(st_gt, 200000003)), jade_cap)
        self.assertEqual(int(player_state.get_currency(st_gt, 200000002)), gold_cap)

        # 3. 19301 Treasure level <= 20 & special <= 5
        self._call(19301, {"id": "1010101", "type": 1, "up_num": 19})
        self._call(19301, {"id": "1010101", "type": 1, "up_num": 5})  # clamps at 20
        for _ in range(7):
            self._call(19301, {"id": "1010101", "type": 3, "up_num": 1})  # caps at 5
        tr_item = next(
            x for x in player_state.load_player(self.TEMP_UID)["treasure_ext"]["items"] if str(x["id"]) == "1010101"
        )
        self.assertEqual(int(tr_item["level"]), 20)
        self.assertEqual(int(tr_item["special"]), 5)

        # 4. P2-5: 17503 with nonexistent uid / empty untie must NOT fall through to free 50 jade
        jade_pre_g = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003))
        for bad_payload in (
            {"type": 1, "uid": "fake_uid_999", "num": 1, "untie": []},
            {"type": 2, "uid": "fake_uid_999", "num": 1, "untie": []},
            {"type": 3, "uid": "", "num": 0, "untie": ["fake_uid_999"]},
        ):
            self.assertEqual(self._call(17503, bad_payload), {})
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), jade_pre_g)

        # 5. P2-4: 11002 on money==0 free rechargeConfig tier (901141101) must NOT add RMB or VIP exp
        st_pre_free = player_state.load_player(self.TEMP_UID)
        rmb_pre = int(st_pre_free.get("welfare", {}).get("total_recharge_rmb", 0) or 0)
        vexp_pre = int(st_pre_free.get("role", {}).get("vip_exp", 0) or 0)
        r_free_tier = self._call(11002, {"id": 901141101})[31002][0]
        self.assertEqual(r_free_tier["success"], 1)
        st_post_free = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_post_free.get("welfare", {}).get("total_recharge_rmb", 0) or 0), rmb_pre)
        self.assertEqual(int(st_post_free.get("role", {}).get("vip_exp", 0) or 0), vexp_pre)

        # 6. P2-6: 10604 jinhua protects sub-team deployed partner and refuses to delete last partner
        jh_uids: dict[str, str] = {}

        def _seed_jh(st: dict[str, Any]) -> None:
            p_main = st["partners"][0]["uid"]
            p_sub = player_state.add_partner(st, 12010203, level=1, star=0)
            st.setdefault("teams", {})["6"] = {"form_id": 1, "form_list": [[2, p_sub["uid"]]]}
            jh_uids["main"] = p_main
            jh_uids["sub"] = p_sub["uid"]

        player_state.mutate_player(self.TEMP_UID, _seed_jh)
        self._call(10604, {"uid": jh_uids["main"], "point_id": 1, "uids": jh_uids["sub"]})
        self.assertIn(jh_uids["sub"], {p["uid"] for p in player_state.load_player(self.TEMP_UID)["partners"]})

    def test_05_r13_b2_shop_welfare_recruit_longtail_guards_and_slot5(self) -> None:
        """R13 B2: Guard unknown 11002/11010 IDs, 0-RMB VIP exp, 11005 slot 5, 16809/16816/19301/17503/11558 caps."""
        # 1) 11005 _tequan_strings emits real 2026 prerogative slots (excludes dropped slot '5') & updates slot 6 on 11002(125)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.setdefault("welfare", {}).setdefault("tequan_bought", {}).pop("6", None),
                st["welfare"].setdefault("charge_bought", {}).pop("125", None),
                st["welfare"].setdefault("charge_bought", {}).pop("624", None),
                st["welfare"].setdefault("charge_bought", {}).pop("901141101", None),
            ),
        )
        r_tq6_pre = self._call(11005, {"msg": 1})[31005][0]
        self.assertIn("6#1#0", r_tq6_pre["get_count"].split("_"))
        self.assertNotIn("5#1#0", r_tq6_pre["get_count"].split("_"))
        r_buy125 = self._call(11002, {"id": 125})
        self.assertEqual(r_buy125[31002][0]["success"], 1)
        self.assertIn(31005, r_buy125)
        self.assertIn("6#0#30", r_buy125[31005][0]["get_count"].split("_"))

        # 2) 11002 & 11010 reject fabricated IDs; 11010 0-RMB tier (901141101) adds 0 VIP exp & respects buy_time
        jade_pre = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003))
        vexp_pre = int(player_state.load_player(self.TEMP_UID)["role"].get("vip_exp", 0) or 0)
        self.assertEqual(self._call(11002, {"id": 99999999})[31002][0]["success"], 0)
        self.assertEqual(self._call(11010, {"itemid": 99999999})[31010][0]["success"], 0)
        self.assertEqual(self._call(11010, {"itemid": -5})[31010][0]["success"], 0)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), jade_pre)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["role"].get("vip_exp", 0) or 0), vexp_pre)

        r_tb_free = self._call(11010, {"itemid": 901141101})[31010][0]
        self.assertEqual(r_tb_free["success"], 1)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["role"].get("vip_exp", 0) or 0), vexp_pre)
        self.assertEqual(self._call(11010, {"itemid": 901141101})[31010][0]["success"], 0)

        # 3) 11114 / 11135 / 11315 caps (with 11315 daily reset)
        for i in range(1, 13):
            res_wj = self._call(11114, {"main_id": 1, "act_id": 5000 + i, "cons": []})
            if i <= 10:
                self.assertIn(50006, res_wj)
            else:
                self.assertEqual(res_wj, {})
        for i in range(1, 13):
            res_wa = self._call(11135, {"wj_id": f"r13_wj_{i}"})
            if i <= 10:
                self.assertIn(50006, res_wa)
            else:
                self.assertNotIn(50006, res_wa)
        for i in range(1, 7):
            res_rb = self._call(11315, {"id": f"r13_rb_{i}"})
            self.assertEqual(res_rb[31315][0]["success"], 1 if i <= 5 else 0)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("welfare", {}).__setitem__("chat_redbag_date", "2020-01-01"),
        )
        self.assertEqual(self._call(11315, {"id": "r13_rb_nextday"})[31315][0]["success"], 1)

        # 4) 11558 daily cap, 19301 fake tid + 0-balance block, 17503 unknown op_type block & 17505 real role_name
        for i in range(6):
            res_cf = self._call(11558, {"fight_ids": "10101001,10201001"})
            self.assertIn(50001, res_cf)
            if i < 5:
                self.assertIn(50006, res_cf)
            else:
                self.assertNotIn(50006, res_cf)

        self._call(19301, {"id": "fake_tid_999", "type": 1, "up_num": 5})
        self.assertFalse(
            any(str(it.get("id")) == "fake_tid_999" for it in (player_state.load_player(self.TEMP_UID).get("treasure_ext") or {}).get("items", []))
        )
        player_state.mutate_player(self.TEMP_UID, lambda st: st["currencies"].__setitem__("200000002", 0))
        res_tr_poor = self._call(19301, {"id": "1010501", "type": 1, "up_num": 1})
        self.assertNotIn(50004, res_tr_poor)
        self.assertEqual(self._call(17503, {"type": 99, "uid": "fake_op", "num": 1}), {})
        pvp_info = self._call(17505, {"type": 1, "stage": 1})[37505][0]["arr"]
        self.assertTrue(any("本地道君" in str(kv.get("value", "")) for kv in pvp_info))

        # 5) 16809 zero-jade / over-count block, 16816 zero-point & no-reset-to-10 bug, 16808/16814/16819/17804/11119/11130/11131/11142 caps
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st["currencies"].__setitem__("200000003", 0),
                st.setdefault("tournament", {}).__setitem__("guess_points", 3),
            ),
        )
        self.assertEqual(self._call(16809, {"msg": 2, "shop_id": "s_r13", "count": 1})[36809][0]["success"], 0)
        player_state.mutate_player(self.TEMP_UID, lambda st: st["currencies"].__setitem__("200000003", 5000))
        self.assertEqual(self._call(16809, {"msg": 2, "shop_id": "s_r13", "count": 999})[36809][0]["success"], 0)
        r_tshop_ok = self._call(16809, {"msg": 2, "shop_id": "s_r13", "count": 2})[36809][0]
        self.assertEqual(r_tshop_ok["success"], 1)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), 4900)

        # 16816: bet all 3 points -> itemnum becomes 0 (NOT 10!), then next bet fails with suc=0
        r_bet1 = self._call(16816, {"playerid": "100002", "num": 3})[36816][0]
        self.assertEqual(r_bet1["suc"], 1)
        self.assertEqual(r_bet1["itemnum"], 0)
        self.assertEqual(self._call(16815, {"msg": 1})[36815][0]["itemnum"], 0)
        r_bet2 = self._call(16816, {"playerid": "100002", "num": 1})[36816][0]
        self.assertEqual(r_bet2["suc"], 0)
        self.assertEqual(r_bet2["itemnum"], 0)

        # 16819 redbag out-of-range type=99 rejected; 11130/11131 out-of-range rejected; 11119/11142 capped at 5
        self.assertNotIn(50006, self._call(16819, {"type": 99}))
        self.assertNotIn(50006, self._call(11130, {"type": 1, "id": 999}))
        self.assertNotIn(50006, self._call(11131, {"game_id": 99, "level": 1}))
        # 11142 blocks unvoted/duplicate award_claimed; after voting (11139), first claim grants 50006 and repeat is blocked
        self.assertEqual(self._call(11142, {"act_id": 9001}), {})
        self._call(11139, {"main_id": 900000, "act_id": 9001, "team_id": "1", "type": 1, "cost_id": "200000003"})
        for i in range(1, 7):
            r_wf = self._call(11119, {"id": 8000 + i})[31119][0]
            self.assertEqual(r_wf["success"], 1 if i <= 5 else 0)
            r_zc = self._call(11142, {"act_id": 9000 + i})
            if i == 1:
                self.assertIn(50006, r_zc)
            else:
                self.assertEqual(r_zc, {})
        for i in range(1, 7):
            r_fz = self._call(17804, {"player_id": f"fz_{i}"})
            r_tz = self._call(16814, {"player_id": f"tz_{i}", "type": 1})
            if i <= 5:
                self.assertIn(50006, r_fz)
                self.assertIn(50006, r_tz)
            else:
                self.assertNotIn(50006, r_fz)
                self.assertNotIn(50006, r_tz)


class TestB3PartnerAndSynthBatchOps(TrackBTestBase):
    """B3: One-key partner growth, equip/car batch ops, lock/team protection, and rebirth/rollback return accuracy."""

    TEMP_UID = "r12b_unit_b3"

    def test_01_onekey_upgrade_breakthrough_max_cap_and_equip_car(self) -> None:
        # Add a fresh Lv1 partner for clean one-key upgrade -> breakthrough -> max-cap verification
        p_uid_holder: list[str] = []

        def _seed(st: dict[str, Any]) -> None:
            p = player_state.add_partner(st, 12010205, level=1, star=0)
            p_uid_holder.append(p["uid"])
            st["currencies"]["200000002"] = 50_000_000
            st["currencies"]["200000009"] = 50_000_000
            player_state.add_item(st, 201000002, count=50000)

        player_state.mutate_player(self.TEMP_UID, _seed)
        p_uid = p_uid_holder[0]

        # One-key upgrade 10 levels (1 -> 11)
        r_up = self._call(10206, {"uid": p_uid, "level": 10, "type": 1})[30206][0]
        self.assertEqual(r_up["success"], 1)
        p_after = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == p_uid)
        self.assertEqual(int(p_after["level"]), 11)

        # Jump to cap (lv 30 for 5-star star=0) -> breakthrough (star 0 -> 1)
        self._call(10206, {"uid": p_uid, "level": 25, "type": 1})
        p_cap = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == p_uid)
        self.assertEqual(int(p_cap["level"]), 30)
        r_brk = self._call(10206, {"uid": p_uid, "level": 1, "type": 1})[30206][0]
        self.assertEqual(r_brk["success"], 1)
        p_brk = next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == p_uid)
        self.assertEqual(int(p_brk["star"]), 1)

        # At absolute max level & max break tier: 10206 must fail cleanly with ZERO resource deduction
        from handlers import partner_handlers
        cap_max, max_star = partner_handlers._partner_level_cap(p_brk)
        def _set_max(st: dict[str, Any]) -> None:
            p = next(x for x in st["partners"] if x["uid"] == p_uid)
            p["star"] = max_star
            max_lv, _ = partner_handlers._partner_level_cap(p)
            p["level"] = max_lv
        player_state.mutate_player(self.TEMP_UID, _set_max)
        st_pre_max = player_state.load_player(self.TEMP_UID)
        stone_pre = int(st_pre_max["currencies"]["200000002"])
        pill_pre = int(st_pre_max["currencies"]["200000009"])
        r_max = self._call(10206, {"uid": p_uid, "level": 10, "type": 1})[30206][0]
        self.assertEqual(r_max["success"], 0)
        st_post_max = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_post_max["currencies"]["200000002"]), stone_pre)
        self.assertEqual(int(st_post_max["currencies"]["200000009"]), pill_pre)

        # One-key equip (10215) & one-key unequip (10210) & car equip/unequip (10212/10213)
        st_bag = player_state.load_player(self.TEMP_UID)
        free_cars = [it["uid"] for it in st_bag["bag"] if int(it.get("type", 0)) == 3 and not it.get("cuid")]
        self.assertGreaterEqual(len(free_cars), 1)
        self._call(10215, {"uid": p_uid})
        self._call(10212, {"uid": p_uid, "cuid": free_cars[0], "index": 1})
        st_eq = player_state.load_player(self.TEMP_UID)
        self.assertEqual(st_eq["partner_cars"].get(p_uid), free_cars[0])
        # Lock equipped car -> another partner cannot steal it
        self._call(10289, {"uid": free_cars[0], "type": 1})
        other_uid = st_eq["partners"][0]["uid"]
        self._call(10212, {"uid": other_uid, "cuid": free_cars[0], "index": 1})
        self.assertEqual(player_state.load_player(self.TEMP_UID)["partner_cars"].get(p_uid), free_cars[0])
        # One-key unequip equip + car
        self._call(10210, {"uid": p_uid, "euid": "", "index": 0})
        self._call(10213, {"uid": p_uid, "cuid": "", "index": 0})
        st_un = player_state.load_player(self.TEMP_UID)
        self.assertFalse(st_un.get("partner_equips", {}).get(p_uid))
        self.assertNotIn(p_uid, st_un.get("partner_cars", {}))

    def test_02_locked_equip_and_type_safe_batch_synth_decompose_myth(self) -> None:
        uids: dict[str, str] = {}

        def _seed_items(st: dict[str, Any]) -> None:
            st["currencies"]["200000002"] = 5_000_000
            for idx in range(1, 4):
                it = player_state.add_item(st, 206112100, count=1, item_type=2)
                uids[f"eq{idx}"] = it["uid"]
            # Lock eq1!
            next(x for x in st["bag"] if x["uid"] == uids["eq1"])["is_lock"] = 1
            car_it = player_state.add_item(st, 210013301, count=1, item_type=3)
            uids["car"] = car_it["uid"]

        player_state.mutate_player(self.TEMP_UID, _seed_items)

        # 1. Manual 3-in-1 equip synth (10701 type=2) MUST reject locked eq1
        r_m = self._call(10701, {"type": 2, "uid_list": [uids["eq1"], uids["eq2"], uids["eq3"]], "impress": ""})[30701][0]
        self.assertEqual(r_m["cid_list"], [])
        self.assertTrue(any(it["uid"] == uids["eq1"] for it in player_state.load_player(self.TEMP_UID)["bag"]))

        # 2. One-key batch equip synth (10702) MUST skip locked eq1 (never consume it!)
        self._call(10702, {"type": 3, "pz_list": 1, "show": 0})
        self.assertTrue(any(it["uid"] == uids["eq1"] for it in player_state.load_player(self.TEMP_UID)["bag"]))

        # 3. Myth up (10711) MUST reject locked fodder eq1, equipped fodder, and maxed mythLv>=100
        fod_holder: list[str] = []
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                uids.__setitem__("target", player_state.add_item(st, 206115100, count=1, item_type=2)["uid"]),
                fod_holder.append(player_state.add_item(st, 206113100, count=1, item_type=2)["uid"]),
            ),
        )
        uids["fod"] = fod_holder[0]
        r_lock_fod = self._call(10711, {"uid": uids["target"], "idList": [uids["eq1"]], "cost": []})[50022][0]
        self.assertEqual(r_lock_fod["success"], 0)
        self.assertTrue(any(it["uid"] == uids["eq1"] for it in player_state.load_player(self.TEMP_UID)["bag"]))

        # Max mythLv=100 must NOT consume unlocked fodder
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: next(x for x in st["bag"] if x["uid"] == uids["target"]).__setitem__("mythLv", 100),
        )
        r_max_myth = self._call(10711, {"uid": uids["target"], "idList": [uids["fod"]], "cost": []})[50022][0]
        self.assertEqual(r_max_myth["success"], 0)
        self.assertTrue(any(it["uid"] == uids["fod"] for it in player_state.load_player(self.TEMP_UID)["bag"]))

        # 4. Type-safe & lock-safe batch decompose: 10232 rejects car & locked eq1; 10290 rejects normal equip fod
        r_eq_bad = self._call(10232, {"equips": [uids["eq1"], uids["car"]]})[50022][0]
        self.assertEqual(r_eq_bad["success"], 0)
        r_car_bad = self._call(10290, {"equips": [uids["fod"]]})[50022][0]
        self.assertEqual(r_car_bad["success"], 0)
        # Valid unlocked equip decomposes cleanly
        r_eq_ok = self._call(10232, {"equips": [uids["fod"]]})[50022][0]
        self.assertEqual(r_eq_ok["success"], 1)
        bag_uids = {it["uid"] for it in player_state.load_player(self.TEMP_UID)["bag"]}
        self.assertNotIn(uids["fod"], bag_uids)
        self.assertIn(uids["eq1"], bag_uids)
        self.assertIn(uids["car"], bag_uids)

    def test_03_onekey_sacrifice_and_rebirth_rollback_accuracy_and_protection(self) -> None:
        # 1. One-key sacrifice (10712) respects main/sub teams + locks AND never leaves 0 partners
        uids: dict[str, str] = {}

        def _seed_partners(st: dict[str, Any]) -> None:
            p_sub = player_state.add_partner(st, 12010203, level=1, star=0)
            p_lock = player_state.add_partner(st, 12010203, level=1, star=0)
            p_lock["is_lock"] = 1
            p_free = player_state.add_partner(st, 12010203, level=10, star=0)
            # Put p_sub into sub-team "5" (not team 1!)
            st.setdefault("teams", {})["5"] = {"form_id": 1, "form_list": [[2, p_sub["uid"]]]}
            uids["sub"] = p_sub["uid"]
            uids["lock"] = p_lock["uid"]
            uids["free"] = p_free["uid"]

        player_state.mutate_player(self.TEMP_UID, _seed_partners)
        self._call(10712, {"type": 2})
        rem_uids = {p["uid"] for p in player_state.load_player(self.TEMP_UID)["partners"]}
        self.assertIn(uids["sub"], rem_uids, "Sub-team partner must NEVER be sacrificed")
        self.assertIn(uids["lock"], rem_uids, "Locked partner must NEVER be sacrificed")
        self.assertNotIn(uids["free"], rem_uids, "Unlocked undeployed 3-star fodder should be sacrificed")

        # Edge case: account containing ONLY 2 unlocked 3-star partners -> 10712 keeps at least 1 partner!
        def _only_two_fodder(st: dict[str, Any]) -> None:
            st["teams"] = {}
            st["partners"] = []
            player_state.add_partner(st, 12010203, level=1, star=0)
            player_state.add_partner(st, 12010203, level=5, star=0)

        player_state.mutate_player(self.TEMP_UID, _only_two_fodder)
        self._call(10712, {"type": 2})
        self.assertEqual(len(player_state.load_player(self.TEMP_UID)["partners"]), 1)

        # 2. Rebirth (10703 type=3) & Rollback (10703 type=4): exact official return ratio + protected block
        def _seed_rebirth(st: dict[str, Any]) -> None:
            st["currencies"]["200000003"] = 10000
            p_r = player_state.add_partner(st, 12010205, level=10, star=2)
            p_rb = player_state.add_partner(st, 12010206, level=10, star=1)
            p_prot = player_state.add_partner(st, 12010205, level=10, star=1)
            p_prot["is_lock"] = 1
            uids["reb"] = p_r["uid"]
            uids["rbk"] = p_rb["uid"]
            uids["prot"] = p_prot["uid"]

        player_state.mutate_player(self.TEMP_UID, _seed_rebirth)

        # Locked partner cannot be rebirthed
        r_prot = self._call(10703, {"type": 3, "id": uids["prot"]})[50022][0]
        self.assertEqual(r_prot["success"], 0)

        # Verify exact 100% official return from partnerLvUpConfig["10"]["return"] + partnerBreakConfig["2"]["return"]
        lv_ret = config_loader.get_table("partnerLvUpConfig")["10"]["return"]
        br_ret = config_loader.get_table("partnerBreakConfig")["2"]["return"]
        expected_pills = sum(c[1] for c in lv_ret + br_ret if c[0] == 200000009)
        expected_stone = sum(c[1] for c in lv_ret + br_ret if c[0] == 200000002)
        expected_adv = sum(c[1] for c in lv_ret + br_ret if c[0] == 201000002)

        st_pre = player_state.load_player(self.TEMP_UID)
        pills_pre = int(st_pre["currencies"].get("200000009", 0))
        stone_pre = int(st_pre["currencies"].get("200000002", 0))
        adv_pre = sum(int(it.get("count", 0)) for it in st_pre["bag"] if int(it.get("cid", 0)) == 201000002)

        r_reb = self._call(10703, {"type": 3, "id": uids["reb"]})[50022][0]
        self.assertEqual(r_reb["success"], 1)
        st_post = player_state.load_player(self.TEMP_UID)
        p_reb_after = next(p for p in st_post["partners"] if p["uid"] == uids["reb"])
        self.assertEqual((int(p_reb_after["level"]), int(p_reb_after["star"])), (1, 0))
        self.assertEqual(int(st_post["currencies"]["200000009"]) - pills_pre, expected_pills)
        self.assertEqual(int(st_post["currencies"]["200000002"]) - stone_pre, expected_stone)
        adv_post = sum(int(it.get("count", 0)) for it in st_post["bag"] if int(it.get("cid", 0)) == 201000002)
        self.assertEqual(adv_post - adv_pre, expected_adv)

        # Rollback (10703 type=4): blocked without rollback item 203000010; succeeds once funded -> 5-star base + 1 copy
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.__setitem__("bag", [it for it in st.get("bag", []) if int(it.get("cid", 0)) != 203000010]),
        )
        r_rbk_no_item = self._call(10703, {"type": 4, "id": uids["rbk"]})[50022][0]
        self.assertEqual(r_rbk_no_item["success"], 0)
        player_state.mutate_player(self.TEMP_UID, lambda st: player_state.add_item(st, 203000010, count=2))
        cnt_before_rbk = len(player_state.load_player(self.TEMP_UID)["partners"])
        r_rbk = self._call(10703, {"type": 4, "id": uids["rbk"]})[50022][0]
        self.assertEqual(r_rbk["success"], 1)
        st_rbk = player_state.load_player(self.TEMP_UID)
        p_rbk_after = next(p for p in st_rbk["partners"] if p["uid"] == uids["rbk"])
        self.assertEqual(int(p_rbk_after["cid"]), 12010205)
        self.assertEqual((int(p_rbk_after["level"]), int(p_rbk_after["star"])), (1, 0))
        self.assertEqual(len(st_rbk["partners"]), cnt_before_rbk + 1)

    def test_04_formation_20101_config_caps_op2_and_op4(self) -> None:
        """Verify 20101 op=2 caps lv at 20 (normalArraylvConfig 1..20) and op=4 caps stage at 9 (normalArraystarConfig 0..9) without overcharging."""
        def _prep_form(st: dict[str, Any]) -> None:
            st["currencies"]["200000002"] = 100000
            st["bag"] = [it for it in st.get("bag", []) if int(it.get("cid", 0)) not in (201000017, 201000018)]
            st["formation"] = {
                "formations": [{"id": 1, "lv": 18, "star": 1, "exp": 0, "is_team": 1, "stage": 7, "activation": 1}],
                "teams": {"1": "1#0#0#0#0"},
            }

        player_state.mutate_player(self.TEMP_UID, _prep_form)

        # Positive op=2: requesting num=5 from lv=18 clamps delta=2 -> lv=20 and charges only 500*2 = 1000 lingshi
        r_lv_ok = self._call(20101, {"type": 2, "id": 1, "num": 5, "add": ""})
        self.assertIn(40101, r_lv_ok)
        self.assertEqual(int(r_lv_ok[40101][0]["infos"][0]["lv"]), 20)
        st1 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st1["currencies"]["200000002"]), 99000)

        # Negative op=2 at cap lv=20: rejected with 50022 success=0 and 0 currency deducted
        r_lv_cap = self._call(20101, {"type": 2, "id": 1, "num": 1, "add": ""})
        self.assertEqual(int(r_lv_cap[50022][0]["success"]), 0)
        st2 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st2["formation"]["formations"][0]["lv"]), 20)
        self.assertEqual(int(st2["currencies"]["200000002"]), 99000)

        # Positive op=4: requesting num=5 from stage=7 clamps delta=2 -> stage=9 and charges only 1000*2 = 2000 lingshi
        r_st_ok = self._call(20101, {"type": 4, "id": 1, "num": 5, "add": ""})
        self.assertIn(40101, r_st_ok)
        self.assertEqual(int(r_st_ok[40101][0]["infos"][0]["stage"]), 9)
        st3 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st3["currencies"]["200000002"]), 97000)

        # Negative op=4 at cap stage=9: rejected with 50022 success=0 and 0 currency deducted
        r_st_cap = self._call(20101, {"type": 4, "id": 1, "num": 1, "add": ""})
        self.assertEqual(int(r_st_cap[50022][0]["success"]), 0)
        st4 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st4["formation"]["formations"][0]["stage"]), 9)
        self.assertEqual(int(st4["currencies"]["200000002"]), 97000)

    def test_05_review_p0_p1_p2_security_guards(self) -> None:
        """P0-2 (20104 spoof), P1-4 (10701/10711 empty/type), P1-5 (10282/10209/10215 dup/cat), P2-6 (10259/10291/_can_afford_cost)."""
        # 1. P0-2: 20104 spoofed 8-digit high-star fid rejected with 0 lingshi; 20101 op=2 on unactivated fid rejected
        ls_pre = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"])
        r_spoof = self._call(20104, {"id": 99999999})[50022][0]
        self.assertEqual(r_spoof["success"], 0)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"]), ls_pre)
        r_unact = self._call(20101, {"type": 2, "id": 88888899, "num": 1, "add": ""})[50022][0]
        self.assertEqual(r_unact["success"], 0)
        # Activating an 8-digit fid normalizes star to 1 (never 99!)
        r_act = self._call(20101, {"type": 1, "id": 10000199, "num": 1, "add": ""})
        self.assertEqual(int(r_act[40101][0]["infos"][0]["star"]), 1)

        # 2. P1-4: 10701 type=1 empty/equipped blocked, type=3 wrong count/type blocked, 10711 empty/non-equip blocked
        uids: dict[str, Any] = {}

        def _seed_p14(st: dict[str, Any]) -> None:
            st["currencies"]["200000002"] = 5_000_000
            eq_worn = player_state.add_item(st, 206112100, count=1, item_type=2)
            eq_worn["cuid"] = st["partners"][0]["uid"]
            eq_free = player_state.add_item(st, 206112100, count=1, item_type=2)
            mat_it = player_state.add_item(st, 201000017, count=5, item_type=1)
            cars = [player_state.add_item(st, 210012201, count=1, item_type=3)["uid"] for _ in range(3)]
            p_fod = player_state.add_partner(st, 12010204, level=1, star=0)
            uids.update({"eq_worn": eq_worn["uid"], "eq_free": eq_free["uid"], "mat": mat_it["uid"], "cars": cars, "p_fod": p_fod["uid"]})

        player_state.mutate_player(self.TEMP_UID, _seed_p14)
        self.assertEqual(self._call(10701, {"type": 1, "uid_list": [], "impress": "4"})[30701][0]["cid_list"], [])
        self.assertEqual(self._call(10701, {"type": 1, "uid_list": [uids["eq_worn"]], "impress": "4"})[30701][0]["cid_list"], [])
        self.assertEqual(len(self._call(10701, {"type": 1, "uid_list": [uids["p_fod"]], "impress": "4"})[30701][0]["cid_list"]), 1)
        # Mount synth rejects 1 car or non-car items; succeeds on 3 cars
        self.assertEqual(self._call(10701, {"type": 3, "uid_list": [uids["cars"][0]], "impress": ""})[30701][0]["cid_list"], [])
        self.assertEqual(self._call(10701, {"type": 3, "uid_list": [uids["eq_free"], uids["cars"][0], uids["cars"][1]], "impress": ""})[30701][0]["cid_list"], [])
        self.assertEqual(len(self._call(10701, {"type": 3, "uid_list": uids["cars"], "impress": ""})[30701][0]["cid_list"]), 1)
        # 10711 rejects empty fodder+cost AND rejects non-equip target uid
        self.assertEqual(self._call(10711, {"idList": [], "uid": uids["eq_free"], "cost": []})[50022][0]["success"], 0)
        self.assertEqual(self._call(10711, {"idList": [], "uid": uids["mat"], "cost": ["201000002#1"]})[50022][0]["success"], 0)

        # 3. P1-5: 10282 no duplicate poten across slots; 10209 category check & 10215 cleanup
        p15_ids: dict[str, str] = {}

        def _seed_p15(st: dict[str, Any]) -> None:
            p = player_state.add_partner(st, 12010205, level=1, star=0)
            pot = player_state.add_item(st, 215010101, count=1, item_type=6)
            # Clear other unequipped normal equips so eq_cat1 is deterministically best for slot 1
            st["bag"] = [
                it for it in st.get("bag", [])
                if not ((int(it.get("type", 0) or 0) == 2 or str(it.get("cid", "")).startswith("206")) and str(it.get("cuid", "") or "") in ("", "0"))
            ]
            eq_cat1 = player_state.add_item(st, 206115100, count=1, item_type=2)  # category 1
            p15_ids.update({"p": p["uid"], "pot": pot["uid"], "eq1": eq_cat1["uid"]})

        player_state.mutate_player(self.TEMP_UID, _seed_p15)
        r_pot = self._call(10282, {"uid": p15_ids["p"], "type": 1, "fatality_list": f"1#{p15_ids['pot']}_2#{p15_ids['pot']}"})[30274][0]
        self.assertEqual(r_pot["poten"].count(p15_ids["pot"]), 1, "Same poten item must never occupy 2 slots")
        # 10209 refuses equipping category-1 item into slot 2
        self._call(10209, {"uid": p15_ids["p"], "euid": p15_ids["eq1"], "index": 2})
        self.assertNotIn("2", player_state.load_player(self.TEMP_UID).get("partner_equips", {}).get(p15_ids["p"], {}))
        # Seed corrupt duplicate reference in slot 2 and verify 10215 cleans it when equipping slot 1
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("partner_equips", {}).setdefault(p15_ids["p"], {}).__setitem__("2", p15_ids["eq1"]),
        )
        self._call(10215, {"uid": p15_ids["p"]})
        eq_slots = list(player_state.load_player(self.TEMP_UID)["partner_equips"][p15_ids["p"]].values())
        self.assertEqual(eq_slots.count(p15_ids["eq1"]), 1)

        # 4. P2-6: 10259/10291 reject equips/cars/poten; _can_afford_cost ignores locked/equipped bag items
        from handlers import partner_handlers
        self.assertEqual(self._call(10259, {"uid": [uids["eq_free"]]})[50022][0]["success"], 0)
        self.assertEqual(self._call(10291, {"equips": [uids["eq_free"]]})[50022][0]["success"], 0)
        st_aff = player_state.load_player(self.TEMP_UID)
        st_aff["bag"] = [
            {"uid": "lck_1", "cid": 299999001, "count": 5, "type": 1, "is_lock": 1, "cuid": ""},
            {"uid": "wrn_1", "cid": 299999001, "count": 5, "type": 1, "is_lock": 0, "cuid": "p_1001"},
        ]
        self.assertFalse(partner_handlers._can_afford_cost(st_aff, 299999001, 1))
        st_aff["bag"].append({"uid": "ok_1", "cid": 299999001, "count": 2, "type": 1, "is_lock": 0, "cuid": ""})
        self.assertTrue(partner_handlers._can_afford_cost(st_aff, 299999001, 2))
        self.assertFalse(partner_handlers._can_afford_cost(st_aff, 299999001, 3))

    def test_06_r13_b3_partner_and_synth_longtail_guards(self) -> None:
        """R13 B3: Partner/Synth long-tail morph, heaven, natal deposit, benming caps, dangling cuid & wanjie/taichu guards."""
        ids: dict[str, str] = {}

        def _seed(st: dict[str, Any]) -> None:
            st["currencies"]["200000002"] = 5_000_000
            p5 = player_state.add_partner(st, 12010205, level=1, star=0)
            p_other = player_state.add_partner(st, 12010105, level=10, star=0)
            p_lock = player_state.add_partner(st, 12010205, level=5, star=0)
            p_lock["is_lock"] = 1
            eq_free = player_state.add_item(st, 206115100, count=1, item_type=2)
            mat_it = player_state.add_item(st, 201000002, count=50, item_type=1)
            eq_on_fod = player_state.add_item(st, 206112100, count=1, item_type=2)
            eq_on_fod["cuid"] = p_other["uid"]
            ids.update({
                "p5": p5["uid"],
                "p_other": p_other["uid"],
                "p_lock": p_lock["uid"],
                "eq_free": eq_free["uid"],
                "mat_it": mat_it["uid"],
                "eq_on_fod": eq_on_fod["uid"],
            })

        player_state.mutate_player(self.TEMP_UID, _seed)

        # 1) 10266 blocks cross-quality free morph (5-star -> 12-star) & locked partner
        self.assertEqual(self._call(10266, {"uid": ids["p5"], "cid": 12010212})[30266][0]["type"], 0)
        self.assertEqual(self._call(10266, {"uid": ids["p_lock"], "cid": 12010105})[30266][0]["type"], 0)
        self.assertEqual(self._call(10266, {"uid": ids["p5"], "cid": 12010105})[30266][0]["type"], 1)

        # 2) 10267 heaven_lv cannot jump to 999999 & caps at 20; 19408 rejects level=999999
        r_hv = self._call(10267, {"uid": ids["p5"], "lv": 999999})[30267][0]
        self.assertEqual(r_hv["lv"], 1)
        r_19408_bad = self._call(19408, {"uid": ids["p5"], "level": 999999})[39408][0]
        self.assertEqual(r_19408_bad["level"], 1)

        # 3) 19201 refuses spawning unowned high-star (>5) natal partner; 19201->19202 loop has strictly 0 net profit
        partner_cfg = config_loader.get_table("partnerConfig")
        owned_sids = {
            int((partner_cfg.get(str(int(p.get("cid", 0) or 0))) or {}).get("same_id", int(p.get("cid", 0) or 0)) or 0)
            for p in player_state.load_player(self.TEMP_UID).get("partners", [])
        }
        unowned_hi_cid = next(
            k for k, v in partner_cfg.items()
            if str(k).isdigit()
            and int((v or {}).get("quality", 0) or 0) >= 10
            and int((v or {}).get("same_id", int(k)) or int(k)) not in owned_sids
        )
        r_nl_hi = self._call(19201, {"natal_id": unowned_hi_cid, "partner_uid": ids["p5"], "position": "1", "uid": ""})[39201][0]
        self.assertEqual(r_nl_hi["success"], 0)
        ls_pre_link = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002))
        stones_pre_link = sum(int(it.get("count", 0)) for it in player_state.load_player(self.TEMP_UID)["bag"] if int(it.get("cid", 0)) == 201000002)
        self.assertEqual(self._call(19201, {"natal_id": ids["p5"], "partner_uid": ids["p_other"], "position": "1", "uid": ids["p5"]})[39201][0]["success"], 1)
        self._call(19202, {"type": 2, "uid": ids["p5"]})
        st_post_unlink = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(player_state.get_currency(st_post_unlink, 200000002)), ls_pre_link)
        stones_post_unlink = sum(int(it.get("count", 0)) for it in st_post_unlink["bag"] if int(it.get("cid", 0)) == 201000002)
        self.assertEqual(stones_post_unlink, stones_pre_link)

        # 4) 10249 rejects missing partner & caps at 10; 10241/10230/10239/10231/19410 reject wrong item types
        self.assertEqual(self._call(10249, {"puid": "nonexistent_p", "uids": []})[30249][0]["suc"], 0)
        self.assertEqual(self._call(10241, {"uid": ids["mat_it"], "num": 1})[30241][0]["suc"], 0)
        self.assertEqual(self._call(10239, {"uid": ids["mat_it"]})[30239][0]["suc"], 0)
        self.assertEqual(self._call(19410, {"equips": [ids["eq_free"]]})[50022][0]["success"], 0)

        # 5) 10709 rejects locked partner; 10710 rejects non-equip & 0 lingshi; 10701 clears dangling cuid
        self.assertEqual(self._call(10709, {"cuid": ids["p5"], "ocuid": ids["p_lock"]})[30709][0]["suc"], 0)
        self.assertEqual(self._call(10710, {"uid": ids["mat_it"]})[50022][0]["success"], 0)
        self._call(10701, {"type": 4, "uid_list": [ids["p_other"]], "impress": ""})
        eq_fod_after = next(it for it in player_state.load_player(self.TEMP_UID)["bag"] if str(it.get("uid")) == ids["eq_on_fod"])
        self.assertEqual(str(eq_fod_after.get("cuid", "")), "", "Sacrificing partner must clear dangling cuid on bag items")

        # 6) 18806 daily 5-fight cap, 18808 key/type cap, 18818 day 1..7 cap, 16307/16312 fight cap, 16316 consume_item check, 16308/16309/16310 guards
        for i in range(6):
            res_tc = self._call(18806, {"type_num": 1, "boss_id": 1})
            self.assertEqual(res_tc[50022][0]["success"], 1 if i < 5 else 0)
        self.assertEqual(self._call(18808, {"type": 99, "key": "1"})[50022][0]["success"], 0)
        self.assertNotIn(50006, self._call(18818, {"type": 1, "get": 99}))
        self.assertNotIn(50006, self._call(16308, {"msg": 1, "id": 999, "type": 1}))
        self.assertNotIn(50006, self._call(16310, {"msg": 1, "id": 999}))
        self.assertEqual(self._call(16316, {"cid": 299999999, "num": 1})[36316][0]["suc"], 0)
        for i in range(6):
            res_wj = self._call(16307, {"type": 1, "playerid": "wj_npc_2"})
            if i < 5:
                self.assertIn(50001, res_wj)
            else:
                self.assertNotIn(50001, res_wj)
        self.assertEqual(self._call(16312, {"guild_id": "g_2002"})[50022][0]["success"], 0)
        # Real role_name in 18814
        self.assertIn("本地道君", self._call(18814, {"type": 1})[38814][0]["infos"])


class TestR13ReviewFixes(TrackBTestBase):
    """R13 Track B review fixes: 3 P1 + 3 P2 positive, negative & cross-month regressions."""

    TEMP_UID = "r13b_unit_review_fixes"

    def test_01_p1_holy_beast_19901_real_ids_and_invalid_reject(self) -> None:
        """P1-1: 19901 allows real 6/8-digit holy beast IDs (100101, 10010100) and rejects invalid IDs."""
        r_act = self._call(19901, {"type": 1, "id": 100101, "num": 1})[39901][0]
        self.assertTrue(any(int(x["id"]) == 100101 and int(x["activation"]) == 1 for x in r_act["infos"]))
        r_up = self._call(19901, {"type": 2, "id": 100101, "num": 2})[39901][0]
        self.assertTrue(any(int(x["id"]) == 100101 and int(x["lv"]) == 3 for x in r_up["infos"]))
        r_act8 = self._call(19901, {"type": 1, "id": 10010100, "num": 1})[39901][0]
        self.assertTrue(any(int(x["id"]) == 10010100 and int(x["activation"]) == 1 for x in r_act8["infos"]))

        for bad_bid in (0, -1, 999, 999999):
            self._call(19901, {"type": 1, "id": bad_bid, "num": 1})
        beasts = (player_state.load_player(self.TEMP_UID).get("holy_beast") or {}).get("beasts") or []
        beast_ids = {int(b.get("id", 0) or 0) for b in beasts}
        self.assertIn(100101, beast_ids)
        self.assertIn(10010100, beast_ids)
        for bad_bid in (0, -1, 999, 999999):
            self.assertNotIn(bad_bid, beast_ids)

    def test_02_p1_tequan_slot5_award_11006_guard_and_monthly_reset(self) -> None:
        """P1-2: 11002(302) grants 50k lingshi, 11006 blocks slot 5 & 11002<->11006 double-claim, monthly resets slot 5."""
        # Reset test-specific purchase flags on the isolated clone so test is independent of live save progress
        def _clear_tq(st: dict[str, Any]) -> None:
            wf = st.setdefault("welfare", {})
            for k in ("302", "120", "123", "125", "624"):
                (wf.get("charge_bought") or {}).pop(k, None)
            for k in ("1", "4", "5", "6"):
                (wf.get("tequan_bought") or {}).pop(k, None)

        player_state.mutate_player(self.TEMP_UID, _clear_tq)
        # 1) 11006 must strictly reject legacy slot 5 & cost_type==0 slot 6 bypass
        ls0 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002))
        jade0 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003))
        for blk_k in ("5", "6"):
            r_s_bypass = self._call(11006, {"key": blk_k})
            self.assertEqual(r_s_bypass[31006][0]["success"], 0)
            self.assertNotIn(50006, r_s_bypass)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), ls0)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), jade0)

        # 2) 11002(302) grants 680 jade + 50k lingshi & blocks repeats; 11002(125) buys 2026 slot 6, pushes 31005 6#0#30, and blocks repeats
        r_302 = self._call(11002, {"id": 302})
        self.assertEqual(r_302[31002][0]["success"], 1)
        st_302 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(player_state.get_currency(st_302, 200000002)), ls0 + 50000)
        self.assertEqual(int(player_state.get_currency(st_302, 200000003)), jade0 + 680)
        self.assertEqual(self._call(11002, {"id": 302})[31002][0]["success"], 0)
        self.assertEqual(self._call(11006, {"key": "5"})[31006][0]["success"], 0)

        r_125 = self._call(11002, {"id": 125})
        self.assertEqual(r_125[31002][0]["success"], 1)
        self.assertIn(31005, r_125)
        self.assertIn("6#0#30", r_125[31005][0]["get_count"].split("_"))
        self.assertNotIn("5#1#0", r_125[31005][0]["get_count"].split("_"))
        self.assertEqual(self._call(11002, {"id": 125})[31002][0]["success"], 0)
        self.assertEqual(self._call(11006, {"key": "6"})[31006][0]["success"], 0)

        # 3) Bidirectional 11002 <-> 11006 anti-double-claim on 2026 cost_type==0 slots 1 (rc=120) & 4 (rc=123)
        self.assertEqual(self._call(11002, {"id": 120})[31002][0]["success"], 1)
        r_tq1_dup = self._call(11006, {"key": "1"})
        self.assertEqual(r_tq1_dup[31006][0]["success"], 0)
        self.assertNotIn(50006, r_tq1_dup)

        self.assertEqual(self._call(11006, {"key": "4"})[31006][0]["success"], 1)
        r_123_dup = self._call(11002, {"id": 123})
        self.assertEqual(r_123_dup[31002][0]["success"], 0)
        self.assertNotIn(50006, r_123_dup)

        # 4) Cross-month reset of slot 6 via shared mail_welfare_handlers self-check (no player_state edit)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("welfare", {}).__setitem__("slot6_reset_month", "2020-01"),
        )
        r_11005_reset = self._call(11005, {"msg": 1})[31005][0]
        self.assertIn("6#1#0", r_11005_reset["get_count"].split("_"))
        r_125_rebuy = self._call(11002, {"id": 125})
        self.assertEqual(r_125_rebuy[31002][0]["success"], 1)
        self.assertIn("6#0#30", r_125_rebuy[31005][0]["get_count"].split("_"))

    def test_03_p1_shenqi_17232_spent_ledger_no_gold_loop(self) -> None:
        """P1-3: 17232 requires owned artifact, charges on op=1, tracks shenjue_spent, and refunds only actual spend on op=3."""
        # Unowned artifact '1' rejected by 17232; then grant ownership of '1'
        self.assertEqual(int(self._call(17232, {"shenqi_id": 1, "type": 1, "opt": 101})[37232][0]["id"]), 0)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("artifact_state", {}).setdefault("owned", []).append("1")
            if "1" not in [str(x) for x in (st.get("artifact_state") or {}).get("owned", [])]
            else None,
        )
        # Zero balance blocks op=1 upgrade
        player_state.mutate_player(self.TEMP_UID, lambda st: st["currencies"].__setitem__("200000002", 0))
        r_no_ls = self._call(17232, {"shenqi_id": 1, "type": 1, "opt": 101})[37232][0]
        self.assertEqual(int(r_no_ls["id"]), 0)

        # Fund 10,000 lingshi -> op=1 deducts 5,000 -> op=2 previews 5,000 -> op=3 refunds 5,000 (0 net profit)
        player_state.mutate_player(self.TEMP_UID, lambda st: st["currencies"].__setitem__("200000002", 10000))
        r_up = self._call(17232, {"shenqi_id": 1, "type": 1, "opt": 101})[37232][0]
        self.assertEqual(int(r_up["id"]), 1)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), 5000)
        r_pre = self._call(17232, {"shenqi_id": 1, "type": 2, "opt": 0})[37232][0]
        self.assertEqual(r_pre["award"], "200000002#5000")
        r_rst = self._call(17232, {"shenqi_id": 1, "type": 3, "opt": 0})
        self.assertIn(50006, r_rst)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), 10000)

        # Free/legacy shenjue_id > 0 with 0 spent must refund 0 on op=3
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("shenqi", {}).setdefault("details", {}).setdefault("1", {}).update(
                {"shenjue_id": 3, "shenjue_spent": 0}
            ),
        )
        r_rst_zero = self._call(17232, {"shenqi_id": 1, "type": 3, "opt": 0})
        self.assertNotIn(50006, r_rst_zero)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), 10000)

    def test_04_p2_16310_free_recharge_17503_equip_type_11010_activity_parity(self) -> None:
        """P2-1 (16310 free recharge ID), P2-2 (17503 op=3 type==2), P2-3 (11010 activity recharge ID parity)."""
        # P2-1: 16310 accepts free rechargeConfig IDs (money==0) and rejects paid/unknown IDs
        jade0 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003))
        r_wj_free = self._call(16310, {"msg": 1, "id": 901141101})
        self.assertIn(50006, r_wj_free)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), jade0 + 100)
        # Idempotent repeat claim
        self.assertNotIn(50006, self._call(16310, {"msg": 1, "id": 901141101}))
        # msg=2 energy_gift free recharge ID
        r_wj_e2 = self._call(16310, {"msg": 2, "id": 901141201})
        self.assertIn(50006, r_wj_e2)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), jade0 + 200)
        # Paid recharge ID (120, money=30) & unknown ID (999999) rejected
        self.assertNotIn(50006, self._call(16310, {"msg": 1, "id": 120}))
        self.assertNotIn(50006, self._call(16310, {"msg": 1, "id": 999999}))
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), jade0 + 200)

        # P2-2: 17503 op=3 strictly requires item type==2 (equipment)
        seeded: dict[str, str] = {}

        def _seed_items(st: dict[str, Any]) -> None:
            m_it = player_state.add_item(st, cid=201000002, count=5, item_type=1)
            e_it = player_state.add_item(st, cid=206112100, count=1, item_type=2)
            seeded["mat_uid"] = str(m_it["uid"])
            seeded["eq_uid"] = str(e_it["uid"])

        player_state.mutate_player(self.TEMP_UID, _seed_items)
        r_bad_untie = self._call(17503, {"type": 3, "uid": "", "num": 0, "untie": [seeded["mat_uid"]]})
        self.assertNotIn(50006, r_bad_untie)
        self.assertTrue(any(str(it.get("uid")) == seeded["mat_uid"] for it in player_state.load_player(self.TEMP_UID)["bag"]))
        r_ok_untie = self._call(17503, {"type": 3, "uid": "", "num": 0, "untie": [seeded["eq_uid"]]})
        self.assertIn(50006, r_ok_untie)
        self.assertFalse(any(str(it.get("uid")) == seeded["eq_uid"] for it in player_state.load_player(self.TEMP_UID)["bag"]))

        # P2-3: 11010 accepts activity/limit_gifts recharge IDs in parity with 11002 & enforces buy_time=1
        from handlers import mail_welfare_handlers
        rc_tbl = config_loader.get_table("rechargeConfig") or {}
        act_only_ids = [aid for aid in sorted(mail_welfare_handlers._valid_activity_recharge_ids()) if str(aid) not in rc_tbl and aid not in mail_welfare_handlers._SYNTHETIC_RECHARGE_ROWS]
        if act_only_ids:
            target_aid = act_only_ids[0]
            self.assertEqual(self._call(11010, {"itemid": target_aid})[31010][0]["success"], 1)
            self.assertEqual(self._call(11010, {"itemid": target_aid})[31010][0]["success"], 0)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("tasks", {}).setdefault("limit_gifts", {}).__setitem__("9888801", {"expire": 9999999999}),
        )
        self.assertEqual(self._call(11010, {"itemid": 9888801})[31010][0]["success"], 1)
        self.assertEqual(self._call(11010, {"itemid": 9888801})[31010][0]["success"], 0)
        self.assertEqual(self._call(11010, {"itemid": 99999999})[31010][0]["success"], 0)


def _node_cross_decode_50001(test_case: unittest.TestCase, raw_packets: list[tuple[str, bytes]]) -> None:
    """Verify raw 50001 (Res_Fight_Info) frames decode cleanly with client protobuf.min_395f6631.js."""
    test_case.assertGreater(len(raw_packets), 0)
    encoded_items = [
        {"name": proto_schema.get_msg_name(50001), "b64": base64.b64encode(raw).decode("ascii"), "tag": tag}
        for tag, raw in raw_packets
    ]
    node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const protoText = fs.readFileSync(payload.protoPath, 'utf8');
const Root = global.dcodeIO.ProtoBuf.loadProto(protoText).build();
for (const it of payload.items) {
  const buf = Buffer.from(it.b64, 'base64');
  const dec = Root[it.name].decode(buf);
  if (!dec || !Array.isArray(dec.player_infos) || dec.player_infos.length === 0) {
    throw new Error('Invalid player_infos for ' + it.tag);
  }
  for (const w of (dec.wave_infos || [])) {
    const af = w && w.atk_affect;
    if (af && Array.isArray(af.datas)) {
      for (const d of af.datas) {
        if (Number(d.atk || 0) === 0) {
          throw new Error('atk==0 in wave for ' + it.tag);
        }
      }
    }
  }
}
console.log('NODE_DECODE_OK:' + payload.items.length);
"""
    proc = subprocess.run(
        ["node", "-e", node_script],
        input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "items": encoded_items}),
        text=True,
        capture_output=True,
        check=False,
    )
    test_case.assertEqual(proc.returncode, 0, f"Node protobuf cross-decode failed: {proc.stderr}\n{proc.stdout}")
    test_case.assertIn(f"NODE_DECODE_OK:{len(raw_packets)}", proc.stdout)


class TestR14FreshLv1Journey(TrackBTestBase):
    """R14 B1: Level-1 / VIP-0 / 0-resource / empty-arrays fresh account full onboarding regression."""

    TEMP_UID = "r14b_unit_fresh_lv1"

    def setUp(self) -> None:
        self._cleanup_save()
        blank_state = {
            "uid": self.TEMP_UID,
            "role": {
                "player_id": "109914",
                "role_name": "萌新道友",
                "sex": 1,
                "career": 1,
                "level": 1,
                "exp": 0,
                "vip_level": 0,
                "vip_exp": 0,
                "head": 60001312,
                "head_frame": 60100001,
                "say_frame": 60400001,
                "title_id": 0,
                "main_bg": 0,
                "fb_id": 401010001,
                "first_rolecamp": 1,
                "open_day": 1,
                "world_level": 1,
                "server_id": 1,
            },
            "currencies": {"200000002": 0, "200000003": 0, "200000009": 0, "200000006": 0},
            "bag": [],
            "partners": [],
            "teams": {"1": {"team_id": 1, "form_id": 1, "form_list": [], "combat": 0, "jialiid": 0}},
            "partner_equips": {},
            "partner_cars": {},
            "partner_skins": {},
            "partner_haveall": [],
            "partner_fetters": [],
            "mails": [],
            "recruit": {},
            "shop": {},
            "welfare": {},
            "tower": {"floor": 1, "max_floor": 1, "today_counts": 10, "buy_counts": 0, "claimed_awards": []},
            "arena": {"score": 1000, "rank": 100, "free_times": 5, "buy_times": 0, "opponents": [], "records": [], "claimed_scores": [], "liked_ids": []},
            "daily_fb": {"used": {}, "buy": {}, "max_stage": {}},
            "last_guaji_time": 1000,
        }
        with open(player_state._save_path(self.TEMP_UID), "w", encoding="utf-8") as f:
            json.dump(blank_state, f, ensure_ascii=False, indent=2)
        self.sess = _DummySession(self.TEMP_UID)

    def _call_raw(self, msg_id: int, payload: dict[str, Any] | None = None) -> tuple[dict[int, list[dict[str, Any]]], list[tuple[int, bytes]]]:
        handler = self.dispatch[msg_id]
        body = proto_schema.encode_by_id(msg_id, payload) if payload is not None else b""
        packets = handler(self.sess, body) or []
        out: dict[int, list[dict[str, Any]]] = {}
        raws: list[tuple[int, bytes]] = []
        for _kind, res_id, res_body in packets:
            raws.append((res_id, res_body))
            name = proto_schema.get_msg_name(res_id)
            decoded = proto_schema.decode_msg(name, res_body) if name else {}
            out.setdefault(res_id, []).append(decoded)
        return out, raws

    def test_01_lv1_cold_start_guards_and_full_onboarding_loop(self) -> None:
        """Cold-start Lv1/VIP0/0-res guards, DailyFB open_level gate, Shop vip_limit gate, full loop & Node decode."""
        # 1) Cold-start info queries never throw on empty arrays / missing keys
        for mid, pl, exp in (
            (10101, {"type": 1}, 50003),
            (10501, {"msg": 1}, 30501),
            (10601, {"msg": 1, "act_id": 0}, 30601),
            (10801, {"msg": 1}, 30801),
            (10901, {"msg": 1}, 30901),
            (11001, {"msg": 1}, 31001),
            (11005, {"msg": 1}, 31005),
            (11007, {"msg": 1}, 31007),
            (11201, {"msg": [1]}, 31201),
            (11401, {"msg": 1, "shop_id": "1010"}, 31401),
            (11601, {"msg": 1}, 31601),
            (11901, {"msg": 1}, 31901),
        ):
            self.assertIn(exp, self._call(mid, pl))

        # 2) B1-1 regression: Lv1 (< open_level=11) Daily FB challenge & all-sweep cleanly blocked (no 50001 / no DayFuBenView crash)
        r_dfb_lv1 = self._call(10902, {"keyname": 1, "indexname": "1"})
        self.assertEqual(r_dfb_lv1[30902][0]["success"], 0)
        self.assertNotIn(50001, r_dfb_lv1)
        self.assertEqual(int((player_state.load_player(self.TEMP_UID).get("daily_fb") or {}).get("used", {}).get("1", 0)), 0)
        self.assertEqual(self._call(10905, {"s_list": [{"key": "1", "value": 1}]})[30905][0]["suc"], 0)

        # 3) B1-2 regression: VIP0 sees isopen=0 for VIP2 shop item 1010008 and cannot buy it even with jade;
        #    legacy role["vip"]=5 without vip_level must still report isopen=1 and allow buying 1010008!
        s1010_vip0 = self._call(11401, {"msg": 1, "shop_id": "1010"})[31401][0]["shopdatas"][0]["items"]
        item_1010008 = next(it for it in s1010_vip0 if int(it["id"]) == 1010008)
        self.assertEqual(int(item_1010008["isopen"]), 0)
        player_state.mutate_player(self.TEMP_UID, lambda st: st["currencies"].__setitem__("200000003", 100))
        self.assertEqual(self._call(11402, {"id": 1010008, "num": 1, "type": 1})[31402][0]["success"], 0)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"]), 100)

        def _set_legacy_vip5(st: dict[str, Any]) -> None:
            st["role"].pop("vip_level", None)
            st["role"]["vip"] = 5

        player_state.mutate_player(self.TEMP_UID, _set_legacy_vip5)
        s1010_leg = self._call(11401, {"msg": 1, "shop_id": "1010"})[31401][0]["shopdatas"][0]["items"]
        self.assertEqual(int(next(it for it in s1010_leg if int(it["id"]) == 1010008)["isopen"]), 1)
        self.assertEqual(self._call(11402, {"id": 1010008, "num": 1, "type": 1})[31402][0]["success"], 1)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"]), 75)

        def _restore_vip0(st: dict[str, Any]) -> None:
            st["role"].pop("vip", None)
            st["role"]["vip_level"] = 0
            st["currencies"]["200000003"] = 0
            st.setdefault("shop", {}).setdefault("bought", {}).pop("1010008", None)

        player_state.mutate_player(self.TEMP_UID, _restore_vip0)

        # 4) 0-partner fight returns clean loss; 0-resource 10-pull & shop buy rejected without negative currency
        r_ef = self._call(10504, {"type": 1})
        self.assertEqual(int(r_ef[50001][0]["result"]), 0)
        self._call(10602, {"type": 1, "num": 10})
        self.assertEqual(len(player_state.load_player(self.TEMP_UID)["partners"]), 0)
        self.assertEqual(self._call(11402, {"id": 1010011, "num": 1, "type": 1})[31402][0]["success"], 0)
        for cv in player_state.load_player(self.TEMP_UID)["currencies"].values():
            self.assertGreaterEqual(int(cv), 0)

        # 5) Free first pull with 0 resources succeeds -> 1 partner
        self._call(10602, {"type": 1, "num": 1})
        self.assertEqual(len(player_state.load_player(self.TEMP_UID)["partners"]), 1)

        # 6) Payment-free direct purchases from VIP0 (First Charge, Monthly Cards, Privilege Cards, Growth Fund)
        for cid in (1, 317, 102, 199, 120, 121, 302, 301):
            self.assertEqual(self._call(11002, {"id": cid})[31002][0]["success"], 1)
        st_pay = player_state.load_player(self.TEMP_UID)
        self.assertGreaterEqual(int(st_pay["role"]["vip_level"]), 4)
        self.assertGreater(int(st_pay["currencies"]["200000003"]), 5000)
        self.assertTrue((st_pay.get("welfare") or {}).get("growth_fund_bought", {}).get("9900102"))
        # Duplicate one-time purchase rejected
        self.assertEqual(self._call(11002, {"id": 302})[31002][0]["success"], 0)
        # Now VIP >= 2 unlocks 1010008 in shop!
        s1010_vip4 = self._call(11401, {"msg": 1, "shop_id": "1010"})[31401][0]["shopdatas"][0]["items"]
        self.assertEqual(int(next(it for it in s1010_vip4 if int(it["id"]) == 1010008)["isopen"]), 1)
        self.assertEqual(self._call(11402, {"id": 1010008, "num": 1, "type": 1})[31402][0]["success"], 1)

        # 7) 10-pull -> team formation -> campaign stages 1..5 -> guaji + fast battle -> upgrade + one-key equip
        self._call(10602, {"type": 1, "num": 10})
        st_rec = player_state.load_player(self.TEMP_UID)
        self.assertEqual(len(st_rec["partners"]), 11)
        top5 = st_rec["partners"][:5]
        form_entries = [{"key": str(i + 1), "value": str(p["uid"])} for i, p in enumerate(top5)]
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("teams", {}).setdefault("1", {"team_id": 1, "form_id": 1}).__setitem__("form_list", form_entries),
        )
        raw_50001s: list[tuple[str, bytes]] = []
        for idx_st in range(5):
            dec_f, raw_f = self._call_raw(10504, {"type": 1})
            self.assertEqual(int(dec_f[50001][0]["result"]), 1)
            raw_50001s.extend((f"lv1_stage_{idx_st + 1}", rb) for rid, rb in raw_f if rid == 50001)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["role"]["fb_id"]), 401010006)
        self.assertIn(50006, self._call(10502, {"msg": 1}))
        self.assertIn(30503, self._call(10503, {"msg": 2}))

        lead_uid = str(top5[0]["uid"])
        self._call(10206, {"uid": lead_uid, "level": 1})
        self.assertGreaterEqual(int(next(p for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == lead_uid)["level"]), 2)
        self.assertIn(30204, self._call(10215, {"uid": lead_uid}))

        # 8) Tower, Arena & unlocked Daily FB (at level 11) + Node protobuf cross-decode
        dec_tw, raw_tw = self._call_raw(11604, {"towerid": 10001, "challengetype": 1})
        self.assertIn(50001, dec_tw)
        raw_50001s.extend(("lv1_tower", rb) for rid, rb in raw_tw if rid == 50001)
        dec_ar, raw_ar = self._call_raw(11907, {"counts": 1, "playid": "npc_arena_1"})
        self.assertIn(50001, dec_ar)
        raw_50001s.extend(("lv1_arena", rb) for rid, rb in raw_ar if rid == 50001)

        player_state.mutate_player(self.TEMP_UID, lambda st: st["role"].__setitem__("level", 11))
        dec_dfb, raw_dfb = self._call_raw(10902, {"keyname": 1, "indexname": "1"})
        self.assertIn(50001, dec_dfb, "Lv11 must unlock Daily FB key 1 and emit 50001 battle")
        self.assertEqual(int(dec_dfb[50001][0]["id"]), 403001001)
        raw_50001s.extend(("lv11_daily_fb", rb) for rid, rb in raw_dfb if rid == 50001)

        _node_cross_decode_50001(self, raw_50001s)


class TestR14VeteranDailyAndCrossCycle(TrackBTestBase):
    """R14 B2: Veteran real-save 20-step daily loop + KingWar 37306 fix + cross-day/week/month recovery."""

    TEMP_UID = "r14b_unit_vet_daily"

    def _call_raw(self, msg_id: int, payload: dict[str, Any] | None = None) -> tuple[dict[int, list[dict[str, Any]]], list[tuple[int, bytes]]]:
        handler = self.dispatch[msg_id]
        body = proto_schema.encode_by_id(msg_id, payload) if payload is not None else b""
        packets = handler(self.sess, body) or []
        out: dict[int, list[dict[str, Any]]] = {}
        raws: list[tuple[int, bytes]] = []
        for _kind, res_id, res_body in packets:
            raws.append((res_id, res_body))
            name = proto_schema.get_msg_name(res_id)
            decoded = proto_schema.decode_msg(name, res_body) if name else {}
            out.setdefault(res_id, []).append(decoded)
        return out, raws

    def test_01_veteran_20step_daily_cycle_kingwar_37306_and_cross_period_recovery(self) -> None:
        """Full PVE/PVP/Economy/Partner/Welfare daily loop + cross-day/week/month reset + Node 50001 decode."""
        raw_50001s: list[tuple[str, bytes]] = []

        # 1) Guaji + Fast battle + Daily FB + Tower + Mist + ShenMoDao + HolyBeast
        player_state.mutate_player(self.TEMP_UID, lambda st: st.__setitem__("last_guaji_time", 1000))
        self.assertIn(50006, self._call(10502, {"msg": 1}))
        self.assertIn(30503, self._call(10503, {"msg": 2}))
        dec_dfb, raw_dfb = self._call_raw(10902, {"keyname": 1, "indexname": "1"})
        self.assertEqual(dec_dfb[30902][0]["success"], 1)
        raw_50001s.extend(("vet_daily_fb", rb) for rid, rb in raw_dfb if rid == 50001)
        self.assertEqual(self._call(10905, {"s_list": [{"key": "1", "value": 1}]})[30905][0]["suc"], 1)

        tw_floor = int((player_state.load_player(self.TEMP_UID).get("tower") or {}).get("floor", 1) or 1)
        dec_tw, raw_tw = self._call_raw(11604, {"towerid": 10000 + tw_floor, "challengetype": 1})
        self.assertIn(50001, dec_tw)
        raw_50001s.extend(("vet_tower", rb) for rid, rb in raw_tw if rid == 50001)
        self.assertIn(36614, self._call(16614, {"times": 1}))
        self.assertIn(50001, self._call(20603, {"pass": 1, "type": 1}))
        self.assertIn(39901, self._call(19901, {"type": 1, "id": 100101, "num": 1}))

        # 2) PVP loop: Arena, Ladder, Bullring, JiDao, BaHuang, KF3v3, KingWar (B2-1 37306 regression!)
        dec_ar, raw_ar = self._call_raw(11907, {"counts": 1, "playid": "npc_arena_1"})
        self.assertIn(50001, dec_ar)
        raw_50001s.extend(("vet_arena", rb) for rid, rb in raw_ar if rid == 50001)
        dec_ld, raw_ld = self._call_raw(13103, {"playerid": "npc_ladder_1", "type": 1})
        self.assertIn(50001, dec_ld)
        raw_50001s.extend(("vet_ladder", rb) for rid, rb in raw_ld if rid == 50001)
        self.assertIn(50001, self._call(17904, {"msg": 1}))
        self.assertIn(50001, self._call(14411, {"type": 1}))
        self.assertIn(50001, self._call(18210, {"playid": "bh_npc_1", "my_teamId": [1, 2, 3], "is_tiao": 0, "rank": 50}))
        self.assertIn(50001, self._call(15112, {"team_id": 1, "is_tiao": 0}))

        # B2-1 regression: both 17301 and 17312 MUST emit 37306 (saiqu=1) BEFORE 37301/37312
        dec_kw_info, raw_kw_info = self._call_raw(17301, {"msg": 1})
        self.assertIn(37306, dec_kw_info)
        self.assertEqual(int(dec_kw_info[37306][0]["saiqu"]), 1)
        self.assertEqual(raw_kw_info[0][0], 37306)
        dec_kw_f, raw_kw_f = self._call_raw(17312, {"msg": 1})
        self.assertIn(37306, dec_kw_f)
        self.assertEqual(raw_kw_f[0][0], 37306)
        self.assertIn(50001, dec_kw_f)
        raw_50001s.extend(("vet_kingwar", rb) for rid, rb in raw_kw_f if rid == 50001)

        # 3) Economy, Shop limit & refresh, Partner ops, Welfare & duplicate guards
        p_pre = len(player_state.load_player(self.TEMP_UID)["partners"])
        self._call(10602, {"type": 1, "num": 10})
        self.assertEqual(len(player_state.load_player(self.TEMP_UID)["partners"]), p_pre + 10)
        # Reset clone-only daily/monthly flags for deterministic fresh-day -> dup-block -> cross-period test
        def _clear_vet_flags(st: dict[str, Any]) -> None:
            wf = st.setdefault("welfare", {})
            (wf.get("charge_bought") or {}).pop("302", None)
            (wf.get("tequan_bought") or {}).pop("5", None)
            wf["gift_daily_rem"] = 1
            wf["vip_card_claimed"] = False
            st.setdefault("shop", {}).setdefault("bought", {}).pop("1010011", None)
            st.setdefault("dianjin", {}).setdefault("used_gears", {})["1"] = 0
            st["dianjin"]["used_free"] = 0

        player_state.mutate_player(self.TEMP_UID, _clear_vet_flags)
        self.assertEqual(self._call(11402, {"id": 1010011, "num": 5, "type": 1})[31402][0]["success"], 1)
        self.assertEqual(self._call(11402, {"id": 1010011, "num": 1, "type": 1})[31402][0]["success"], 0)
        self.assertIn(31403, self._call(11403, {"shopid": "9001", "typenum": 1}))

        self.assertEqual(self._call(11002, {"id": 302})[31002][0]["success"], 1)
        self.assertEqual(self._call(11002, {"id": 302})[31002][0]["success"], 0)
        self.assertEqual(self._call(11004, {"msg": 1, "type": 1})[31004][0]["success"], 1)
        self.assertEqual(self._call(11004, {"msg": 1, "type": 1})[31004][0]["success"], 0)
        self.assertEqual(self._call(11009, {"msg": 1})[31009][0]["success"], 1)
        self.assertEqual(self._call(11009, {"msg": 1})[31009][0]["success"], 0)
        self.assertIn(50006, self._call(11202, {"uid": "1"}))

        # 4) Cross-day / cross-week / cross-month clock jump & recovery check
        def _jump_clock(st: dict[str, Any]) -> None:
            st["pve_reset_date"] = "2020-01-01"
            st["pvp_reset_date"] = "2020-01-01"
            st.setdefault("shop", {}).update({"last_reset_day": "2020-01-01", "last_reset_week": "2020-W01", "last_reset_month": "2020-01"})
            st.setdefault("welfare", {}).update({
                "last_reset_day": "2020-01-01",
                "last_reset_week": "2020-W01",
                "last_reset_month": "2020-01",
                "slot5_reset_month": "2020-01",
                "slot6_reset_month": "2020-01",
            })
            st.setdefault("tasks", {})["last_reset_day"] = "2020-01-01"
            st.setdefault("dianjin", {})["last_reset_day"] = "2020-01-01"

        player_state.mutate_player(self.TEMP_UID, _jump_clock)
        self._call(10503, {"msg": 1})
        self._call(10901, {"msg": 1})
        self._call(11401, {"msg": 1, "shop_id": ""})
        r_tq_m2 = self._call(11005, {"msg": 1})[31005][0]
        self.assertIn("6#1#0", r_tq_m2["get_count"].split("_"))
        self.assertNotIn("5#1#0", r_tq_m2["get_count"].split("_"))

        st_after_jump = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int((st_after_jump.get("adventure") or {}).get("fast_used", 99)), 0)
        self.assertEqual(int((st_after_jump.get("daily_fb") or {}).get("used", {}).get("1", 99)), 0)
        self.assertEqual(int((st_after_jump.get("shop") or {}).get("bought", {}).get("1010011", 0)), 0)
        # Re-execute after cross-period jump
        self.assertEqual(self._call(11402, {"id": 1010011, "num": 1, "type": 1})[31402][0]["success"], 1)
        self.assertEqual(self._call(11002, {"id": 302})[31002][0]["success"], 1)
        self.assertEqual(self._call(11004, {"msg": 1, "type": 1})[31004][0]["success"], 1)
        self.assertEqual(self._call(11009, {"msg": 1})[31009][0]["success"], 1)
        self.assertIn(50006, self._call(11202, {"uid": "1"}))
        self.assertEqual(self._call(10902, {"keyname": 1, "indexname": "1"})[30902][0]["success"], 1)

        for ck, cv in (player_state.load_player(self.TEMP_UID).get("currencies") or {}).items():
            self.assertGreaterEqual(int(cv), 0, f"Negative currency {ck}={cv}")

        _node_cross_decode_50001(self, raw_50001s)


class TestR15TrackBFinal9Windows(TrackBTestBase):
    """R15 Track B final 9 backend format fixes + real save_shjtest.json clone & cross-period regression."""

    TEMP_UID = "r15b_unit_final9"

    def _call_raw(
        self, msg_id: int, payload: dict[str, Any] | None = None
    ) -> tuple[dict[int, list[dict[str, Any]]], list[tuple[int, bytes]]]:
        handler = self.dispatch[msg_id]
        body = proto_schema.encode_by_id(msg_id, payload) if payload is not None else b""
        packets = handler(self.sess, body) or []
        out: dict[int, list[dict[str, Any]]] = {}
        raw_list: list[tuple[int, bytes]] = []
        for _kind, res_id, res_body in packets:
            raw_list.append((res_id, res_body))
            name = proto_schema.get_msg_name(res_id)
            decoded = proto_schema.decode_msg(name, res_body) if name else {}
            out.setdefault(res_id, []).append(decoded)
        return out, raw_list

    def test_01_champion_17801_and_tournament_record_16807(self) -> None:
        """Items 1 & 2: 17801 rank 2-seg & all_time 4-seg timestamps; 16807 7-seg record & legacy normalization."""
        # 1) CHAMPION_WINDOW (17801)
        r_fire = self._call(17801, {"msg": 1})[37801][0]
        rank_parts = str(r_fire["rank"]).split("_")
        self.assertEqual(len(rank_parts), 2, f"Expected 2-seg rank, got {r_fire['rank']}")
        self.assertTrue(all(p.isdigit() for p in rank_parts))
        time_parts = str(r_fire["all_time"]).split("_")
        self.assertEqual(len(time_parts), 4, f"Expected 4-seg all_time, got {r_fire['all_time']}")
        self.assertTrue(all(p.isdigit() for p in time_parts))
        self.assertGreater(int(time_parts[1]), 1_600_000_000)
        self.assertGreater(int(time_parts[2]), int(time_parts[1]))
        self.assertGreater(int(time_parts[3]), 0)

        # 2) TOURNAMENT_RECORD_WINDOW (16807) - default empty records & legacy 1-seg normalization
        r_tr = self._call(16807, {"msg": 1})[36807][0]
        self.assertEqual(int(r_tr["success"]), 1)
        self.assertGreaterEqual(len(r_tr["infos"]), 1)
        for rec in r_tr["infos"]:
            for side in ("leftmes", "rigthmes"):
                segs = str(rec[side]).split("_")
                self.assertEqual(len(segs), 7, f"Expected 7-seg {side}, got {rec[side]}")
                self.assertTrue(segs[1].isdigit() and segs[2] != "" and segs[5].isdigit() and segs[6].isdigit())

        # Legacy 1-segment record stored in old save must be normalized to 7 segments
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("tournament", {}).__setitem__(
                "records",
                [{"leftmes": "旧存档玩家", "rigthmes": "旧对手", "time": "bad", "result": 1, "dvdid": "1", "itemnum": 1, "video_id": "1"}],
            ),
        )
        r_tr_leg = self._call(16807, {"msg": 1})[36807][0]
        rec0 = r_tr_leg["infos"][0]
        self.assertEqual(len(str(rec0["leftmes"]).split("_")), 7)
        self.assertEqual(len(str(rec0["rigthmes"]).split("_")), 7)
        self.assertEqual(str(rec0["leftmes"]).split("_")[2], "旧存档玩家")
        self.assertTrue(str(rec0["time"]).isdigit())

        # Fresh fight (16806) appends valid 7-segment record
        r_f = self._call(16806, {"player_id": "npc_tr_9"})
        self.assertIn(50001, r_f)
        r_tr_after = self._call(16807, {"msg": 1})[36807][0]
        last_rec = r_tr_after["infos"][-1]
        self.assertEqual(len(str(last_rec["leftmes"]).split("_")), 7)
        self.assertEqual(len(str(last_rec["rigthmes"]).split("_")), 7)

    def test_02_taichu_18804_and_weimian_record_19505_19506(self) -> None:
        """Items 3 & 4: 18804 6-seg format + cross-day reset; 19505 9-seg camp & 19506 6-seg rank."""
        # 3) TAICHU_MAIN_WINDOW (18804)
        r_tc = self._call(18804, {"msg": 1})[38804][0]
        self.assertGreaterEqual(len(r_tc["data_type"]), 3)
        for entry in r_tc["data_type"][:3]:
            segs = str(entry).split("#")
            self.assertEqual(len(segs), 6, f"Expected 6-seg taichu data_type, got {entry}")
            self.assertTrue(all(s.isdigit() for s in segs))
            self.assertEqual(segs[5], "1")
            self.assertEqual(int(segs[3]), 5)

        # Spend 1 challenge via 18806 -> remaining drops 5 -> 4, cleared count increments
        r_tc_fight = self._call(18806, {"type_num": 1, "boss_id": 1})
        self.assertIn(50001, r_tc_fight)
        r_tc2 = self._call(18804, {"msg": 1})[38804][0]
        d0 = r_tc2["data_type"][0].split("#")
        self.assertGreaterEqual(int(d0[2]), 1)
        self.assertEqual(int(d0[3]), 4)

        # Cross-day reset restores daily challenge count to 5
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("feisheng", {}).__setitem__("taichu_date", "2020-01-01"),
        )
        r_tc_next = self._call(18804, {"msg": 1})[38804][0]
        self.assertEqual(int(r_tc_next["data_type"][0].split("#")[3]), 5)

        # 4) WEIMIAN_BATTLE_RECORD_WINDOW (19505 / 19506)
        r_wm = self._call(19505, {"type": 1})[39505][0]
        self.assertGreaterEqual(len(r_wm["camp1"]), 1)
        self.assertGreaterEqual(len(r_wm["camp2"]), 1)
        self.assertGreaterEqual(len(r_wm["times"]), 1)
        for camp_key in ("camp1", "camp2"):
            segs = str(r_wm[camp_key][0]).split("#")
            self.assertEqual(len(segs), 9, f"Expected 9-seg {camp_key}, got {r_wm[camp_key][0]}")
            self.assertTrue(segs[1].isdigit() and segs[4].isdigit())
        t_segs = str(r_wm["times"][0]).split("#")
        self.assertEqual(len(t_segs), 2)
        self.assertTrue(t_segs[0].isdigit() and len(t_segs[1]) >= 8)

        # Compatibility for type=2 query
        r_wm2 = self._call(19505, {"type": 2})[39505][0]
        self.assertEqual(r_wm2["times"], ["2"])
        self.assertEqual(len(str(r_wm2["camp1"][0]).split("#")), 9)

        # 19506 rank 6-segment format
        r_wmr = self._call(19506, {"times": 2})[39506][0]
        rank_rows = str(r_wmr["infos"]).split("_")
        self.assertGreaterEqual(len(rank_rows), 1)
        for row in rank_rows:
            cols = row.split("#")
            self.assertEqual(len(cols), 6, f"Expected 6-seg rank row, got {row}")
            self.assertTrue(cols[0].isdigit() and cols[3].isdigit() and cols[5].isdigit())
        self.assertIn("#120", r_wmr["infos"])

    def test_03_gettreasure_17212_kingwar_17301_wjjd_16307_greek_17503(self) -> None:
        """Items 5, 6, 7, 8: 17212 default keys 1/2/3; 17301 saiqu init; 16307 query/fight; 17503 star field."""
        # 5) GETTREASURE_WINDOW (17212) with empty counts={}
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("shenqi", {}).setdefault("treasures", {}).__setitem__("counts", {}),
        )
        r_gt = self._call(17212, {"msg": 1, "function_type": 1})[37212][0]
        tkeys = {str(kv["key"]) for kv in r_gt["time_list"]}
        self.assertTrue({"1", "2", "3"}.issubset(tkeys), f"Missing default time_list keys: {tkeys}")

        # 6) KINGWAR_CZ_WINDOW (17301 / 17306)
        player_state.mutate_player(self.TEMP_UID, lambda st: st.pop("king_war", None))
        dec_kw, raw_kw = self._call_raw(17301, {"msg": 1})
        self.assertEqual(raw_kw[0][0], 37306)
        self.assertEqual(int(dec_kw[37306][0]["saiqu"]), 1)
        self.assertEqual(int(dec_kw[37306][0]["type"]), 2)
        self.assertGreater(int(dec_kw[37306][0]["timer"]), 0)
        self.assertEqual(int(dec_kw[37301][0]["saiqu"]), 1)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["king_war"]["saiqu"]), 1)

        # 7) WJJD_FIGHT_WINDOW (16307 query vs fight)
        r_wj_q = self._call(16307, {"type": 1, "playerid": ""})
        self.assertNotIn(50001, r_wj_q)
        wj_payload = r_wj_q[36307][0]
        self.assertEqual(len(wj_payload["players"]), 3)
        pids = {p["playerid"] for p in wj_payload["players"]}
        self.assertIn("wj_npc_2", pids)
        self.assertNotEqual(wj_payload["name"], "wj_npc_2")

        r_wj_f = self._call(16307, {"type": 2, "playerid": "wj_npc_2"})
        self.assertIn(50001, r_wj_f)
        self.assertIn(36307, r_wj_f)

        # 8) GREEK_EQUIP_WINDOW (17503) preserves integer star field on legacy equips without star
        eq_uid: list[str] = []

        def _seed_legacy_eq(st: dict[str, Any]) -> None:
            it = player_state.add_item(st, 50010101, count=1, item_type=2)
            it.pop("star", None)
            eq_uid.append(str(it["uid"]))

        player_state.mutate_player(self.TEMP_UID, _seed_legacy_eq)
        r_up = self._call(17503, {"type": 1, "uid": eq_uid[0], "num": 1})
        self.assertIn(50003, r_up)
        eq_after_up = next(it for it in player_state.load_player(self.TEMP_UID)["bag"] if str(it.get("uid")) == eq_uid[0])
        self.assertIn("star", eq_after_up)
        self.assertIsInstance(eq_after_up["star"], int)
        r_st = self._call(17503, {"type": 2, "uid": eq_uid[0], "num": 1})
        self.assertIn(50003, r_st)
        eq_after_st = next(it for it in player_state.load_player(self.TEMP_UID)["bag"] if str(it.get("uid")) == eq_uid[0])
        self.assertEqual(int(eq_after_st["star"]), 1)

    def test_04_xl_trial_13708_and_zhenbao_slot6_11005_11002_11006(self) -> None:
        """Item 9: 13708 3-seg id#state#progress + idempotency; slot 6 (rc=624) 11005/11002/11006 & cross-month."""
        # 9a) XL_TRIAL_TARGET_WINDOW (13708)
        r_xl_q = self._call(13708, {"type": 1, "id": 0})[33708][0]
        segs = str(r_xl_q["infos"]).split("_")
        self.assertEqual(len(segs), 5)
        for seg in segs:
            cols = seg.split("#")
            self.assertEqual(len(cols), 3, f"Expected 3-seg id#state#progress, got {seg}")
            self.assertTrue(all(c.isdigit() for c in cols))

        # Whitelist + idempotent claim
        jade0 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003))
        r_bad = self._call(13708, {"type": 2, "id": 999})
        self.assertNotIn(50006, r_bad)
        r_unearned = self._call(13708, {"type": 2, "id": 5})
        self.assertNotIn(50006, r_unearned)
        r_ok = self._call(13708, {"type": 2, "id": 1})
        self.assertIn(50006, r_ok)
        self.assertIn("1#2#1", str(r_ok[33708][0]["infos"]).split("_"))
        self.assertGreater(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), jade0)
        # Repeat claim is blocked
        self.assertNotIn(50006, self._call(13708, {"type": 2, "id": 1}))

        # 9b) ZHENBAO_TQGIFT_WINDOW slot 6 (recharge_id=624)
        def _clear_slot6(st: dict[str, Any]) -> None:
            wf = st.setdefault("welfare", {})
            (wf.get("charge_bought") or {}).pop("624", None)
            (wf.get("tequan_bought") or {}).pop("6", None)

        player_state.mutate_player(self.TEMP_UID, _clear_slot6)
        r_info0 = self._call(11005, {"msg": 1})[31005][0]
        self.assertIn("6#1#0", str(r_info0["get_count"]).split("_"))

        # 11006 strictly blocks slot 6 bypass
        ls0 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002))
        jade_s6 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003))
        r_bypass = self._call(11006, {"key": "6"})
        self.assertEqual(r_bypass[31006][0]["success"], 0)
        self.assertNotIn(50006, r_bypass)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), ls0)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), jade_s6)

        # 11002(624) succeeds, grants awards, emits 6#0#30, and blocks repeat 11002 & 11006
        r_624 = self._call(11002, {"id": 624})
        self.assertEqual(r_624[31002][0]["success"], 1)
        self.assertIn(31005, r_624)
        self.assertIn("6#0#30", str(r_624[31005][0]["get_count"]).split("_"))
        st_624 = player_state.load_player(self.TEMP_UID)
        self.assertGreater(int(player_state.get_currency(st_624, 200000002)), ls0)
        self.assertGreater(int(player_state.get_currency(st_624, 200000003)), jade_s6)
        self.assertEqual(self._call(11002, {"id": 624})[31002][0]["success"], 0)
        self.assertEqual(self._call(11006, {"key": "6"})[31006][0]["success"], 0)

        # Cross-month self-check reset unlocks slot 6 again
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("welfare", {}).__setitem__("slot6_reset_month", "2020-01"),
        )
        r_info_reset = self._call(11005, {"msg": 1})[31005][0]
        self.assertIn("6#1#0", str(r_info_reset["get_count"]).split("_"))
        self.assertEqual(self._call(11002, {"id": 624})[31002][0]["success"], 1)

        # Node protobuf.min_395f6631.js cross-decode check on all modified responses
        _, raw_17801 = self._call_raw(17801, {"msg": 1})
        _, raw_16807 = self._call_raw(16807, {"msg": 1})
        _, raw_18804 = self._call_raw(18804, {"msg": 1})
        _, raw_19505 = self._call_raw(19505, {"type": 1})
        _, raw_19506 = self._call_raw(19506, {"times": 1})
        _, raw_17212 = self._call_raw(17212, {"msg": 1, "function_type": 1})
        _, raw_17301 = self._call_raw(17301, {"msg": 1})
        _, raw_16307 = self._call_raw(16307, {"type": 1, "playerid": ""})
        _, raw_13708 = self._call_raw(13708, {"type": 1, "id": 0})
        _, raw_11005 = self._call_raw(11005, {"msg": 1})
        samples: list[dict[str, str]] = []
        for raw_list in (raw_17801, raw_16807, raw_18804, raw_19505, raw_19506, raw_17212, raw_17301, raw_16307, raw_13708, raw_11005):
            for res_id, res_body in raw_list:
                nm = proto_schema.get_msg_name(res_id)
                if nm:
                    samples.append({"name": nm, "b64": base64.b64encode(res_body).decode("ascii")})
        node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const protoText = fs.readFileSync(payload.protoPath, 'utf8');
const Root = global.dcodeIO.ProtoBuf.loadProto(protoText).build();
let ok = 0;
for (const s of payload.samples) {
  const T = Root[s.name];
  if (!T) throw new Error('missing proto type ' + s.name);
  const obj = T.decode(Buffer.from(s.b64, 'base64'));
  if (!obj || typeof obj !== 'object') throw new Error('bad decode ' + s.name);
  ok++;
}
console.log('NODE_CROSS_OK:' + ok);
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": samples}),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node protobuf cross-decode failed: {proc.stderr}")
        self.assertIn(f"NODE_CROSS_OK:{len(samples)}", proc.stdout)

    def test_05_r15b_review_p1_and_p2_fixes(self) -> None:
        """Review fixes: P1 (13708 query must not unlock id=5 or overwrite xl_pass), P2-1 (18806 list taichu_types), P2-2 (16307 query cross-day reset), P2-3 (11005 charge_bought 302/624 fallback)."""
        # P1: 13708(1, 5) -> 13708(2, 5) must NOT unlock unearned id=5 or mutate xl_pass
        def _seed_xl(st: dict[str, Any]) -> None:
            tr = st.setdefault("team_fb", {}).setdefault("trials", {})
            tr["xl_pass"] = "1#2_2#1_3#0"
            tr["xl_achieve"] = {"1": 1, "2": 1, "3": 0, "4": 0, "5": 0}

        player_state.mutate_player(self.TEMP_UID, _seed_xl)
        jade0 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003))
        r_q5 = self._call(13708, {"type": 1, "id": 5})
        self.assertIn("5#0#", str(r_q5[33708][0]["infos"]))
        st_after_q5 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(st_after_q5["team_fb"]["trials"]["xl_pass"], "1#2_2#1_3#0")
        self.assertEqual(int(st_after_q5["team_fb"]["trials"]["xl_achieve"]["5"]), 0)
        r_claim5 = self._call(13708, {"type": 2, "id": 5})
        self.assertNotIn(50006, r_claim5)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000003)), jade0)

        # P2-1: 18806 handles legacy list taichu_types without TypeError
        def _seed_legacy_taichu(st: dict[str, Any]) -> None:
            fs = st.setdefault("feisheng", {})
            fs["taichu_date"] = "2020-01-01"
            fs["taichu_used"] = 0
            fs["taichu_types"] = {"1": [1, 2]}

        player_state.mutate_player(self.TEMP_UID, _seed_legacy_taichu)
        r_18806 = self._call(18806, {"type_num": 1, "boss_id": 1})
        self.assertIn(50001, r_18806)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["feisheng"]["taichu_types"]["1"]["lv"]), 3)

        # P2-2: 16307 query entry triggers cross-day reset so skill_num does not return yesterday's count
        def _seed_stale_wj(st: dict[str, Any]) -> None:
            wj = st.setdefault("wanjie", {})
            wj["fight_date"] = "2020-01-01"
            wj["fights_used"] = 4

        player_state.mutate_player(self.TEMP_UID, _seed_stale_wj)
        r_wj_q = self._call(16307, {"type": 1, "playerid": ""})
        self.assertNotIn(50001, r_wj_q)
        self.assertEqual(int(r_wj_q[36307][0]["skill_num"]), 0)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["wanjie"]["fights_used"]), 0)

        # P2-3: _tequan_strings falls back to charge_bought(302/624) when tequan_bought lacks slots 5/6
        def _seed_cb_only(st: dict[str, Any]) -> None:
            wf = st.setdefault("welfare", {})
            tq = wf.setdefault("tequan_bought", {})
            tq.pop("5", None)
            tq.pop("6", None)
            cb = wf.setdefault("charge_bought", {})
            cb["302"] = 1
            cb["624"] = 1

        player_state.mutate_player(self.TEMP_UID, _seed_cb_only)
        r_11005 = self._call(11005, {"msg": 1})[31005][0]
        gc_parts = str(r_11005["get_count"]).split("_")
        self.assertNotIn("5#0#30", gc_parts)
        self.assertIn("6#0#30", gc_parts)

    def test_06_r16b_deep_completion_b1_b2_b3_and_node_decode(self) -> None:
        """R16B deep completion: real campaign/PVE/PVP drops & varied squads, new battle skills, gacha wishlist UP & 525-pack 11002/11010, bag self-drop guard, and deep B3 cultivation + Node protobuf decode."""
        # --- B1: Campaign varied enemies + exploreConfig drop_show drops + new battle_engine skill parsers ---
        st_s1 = copy.deepcopy(player_state.load_player(self.TEMP_UID))
        st_s1["role"]["fb_id"] = 401010001
        f1 = battle_engine.solve_campaign_battle(st_s1, seed=101, write_json=False)
        st_s5 = copy.deepcopy(st_s1)
        st_s5["role"]["fb_id"] = 401010005
        f5 = battle_engine.solve_campaign_battle(st_s5, seed=105, write_json=False)
        st_s20 = copy.deepcopy(st_s1)
        st_s20["role"]["fb_id"] = 401020010
        f20 = battle_engine.solve_campaign_battle(st_s20, seed=120, write_json=False)

        e1_cids = [int(p["cid"]) for p in f1["player_infos"] if int(p["idx"]) > 10]
        e5_cids = [int(p["cid"]) for p in f5["player_infos"] if int(p["idx"]) > 10]
        e20_cids = [int(p["cid"]) for p in f20["player_infos"] if int(p["idx"]) > 10]
        self.assertEqual(len(e1_cids), 3)
        self.assertEqual(len(e20_cids), 5)
        self.assertNotEqual(e1_cids, e20_cids)
        # Boss stage (pass 5) includes real exploreConfig drop_show 仙玉 (200000003) & 进阶石 (201000002)
        f5_award_keys = {str(a["key"]) for a in f5["award"]}
        self.assertIn("200000003", f5_award_keys)
        self.assertIn("201000002", f5_award_keys)

        # Verify new battle_engine skill parsers: crit_up, atk_down, vuln, invincible, steal_atk, ignore_def, hp_pct_dmg, skill_lifesteal, ally_revive
        st_effs = battle_engine._parse_skill_statuses(
            "提升自身20%暴击率，降低目标15%攻击并附加易伤25%，偷取目标12%攻击，使己方无敌1回合，持续2回合"
        )
        kinds = {e["kind"] for e in st_effs}
        self.assertTrue({"crit_up", "atk_down", "vuln", "invincible", "atk_up"}.issubset(kinds))
        extras = battle_engine._parse_skill_combat_extras(
            "无视目标40%防御，额外造成目标最大生命值10%的伤害，回复自身相当于本次造成伤害30%的生命，复活1名阵亡友方并回复40%生命"
        )
        self.assertAlmostEqual(extras["ignore_def_pct"], 0.40, places=2)
        self.assertAlmostEqual(extras["hp_pct_dmg"], 0.10, places=2)
        self.assertEqual(extras["hp_pct_mode"], "max")
        self.assertAlmostEqual(extras["skill_lifesteal_pct"], 0.30, places=2)
        self.assertAlmostEqual(extras["ally_revive_pct"], 0.40, places=2)
        # Buff IDs for all new kinds must resolve to valid real buffConfig entries
        buff_cfg = config_loader.get_table("buffConfig")
        resolved_bids = battle_engine._resolve_buff_ids(buff_cfg)
        for bk in ("crit_up", "atk_down", "vuln", "invincible"):
            self.assertIn(resolved_bids[bk], buff_cfg)

        # PVE real config drops & varied squads: BossAttack (14103 -> 公会币 200000007), Train (14002 -> noobtrialConfig), Violence (12106 -> violencepassConfig)
        def _prep_b1_pve(st: dict[str, Any]) -> None:
            st.setdefault("jingwu", {}).setdefault("boss_attack_rob", {})["count"] = 3
            st.setdefault("team_fb", {}).setdefault("trials", {})["train"] = {"1": 0, "2": 0}
            st.setdefault("violence", {})["friaward_claimed"] = []
            st.setdefault("violence", {})["friaward_got"] = 0
            st.setdefault("kf3v3", {})["challge_count"] = 0
            st.setdefault("bullring", {})["times"] = 5

        player_state.mutate_player(self.TEMP_UID, _prep_b1_pve)
        gh_coin_0 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000007))
        r_boss, raw_boss = self._call_raw(14103, {"type": 1, "target_id": "rob1"})
        self.assertIn(50001, r_boss)
        self.assertGreater(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000007)), gh_coin_0)

        r_train, raw_train = self._call_raw(14002, {"type": 1, "pass": 1})
        self.assertIn(50001, r_train)
        vio_coin_0 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000020))
        r_vio_fri, _ = self._call_raw(12106, {"dianid": 1})
        self.assertEqual(r_vio_fri[32106][0]["suc"], 1)
        self.assertGreater(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000020)), vio_coin_0)

        # PVP real config drops & diverse squads: Bullring (17904 -> 拳赛币 200000022), KF3v3 (15112 -> 3v3币 200000024)
        bm_coin_0 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000022))
        r_br, raw_br = self._call_raw(17904, {})
        self.assertIn(50001, r_br)
        self.assertGreaterEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000022)), bm_coin_0)
        kf_coin_0 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000024))
        r_kf, raw_kf = self._call_raw(15112, {"team_id": 2001, "is_tiao": 1})
        self.assertIn(50001, r_kf)
        self.assertGreater(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000024)), kf_coin_0)

        # --- B2: Recruit wishlist real UP boost + Prophet 12202 actual beast swap + 11002 extended activity pack + 11509 box no-self-drop ---
        from handlers import recruit_handlers, shop_bag_handlers

        # Wishlist UP check on 5-star pool
        partner_cfg = config_loader.get_table("partnerConfig")
        rec_cfg = (config_loader.get_table("recruitConfig").get("101") or {}).get("1", {}).get("1", {})
        g5_pool = [int(x) for x in (rec_cfg.get("guaranteed_5_award") or [])]
        g5_prob = rec_cfg.get("guaranteed_5_prob") or []
        target_wish = g5_pool[-1]
        hits_with_wish = sum(
            1
            for _ in range(200)
            if recruit_handlers._weighted_choice(g5_pool, g5_prob, partner_cfg, {target_wish}, is_five_star_pool=True) == target_wish
        )
        self.assertGreater(hits_with_wish, 55, f"Expected ~45% wishlist UP hit rate, got {hits_with_wish}/200")

        # Prophet 12202 swaps an undeployed unlocked beast to a DIFFERENT same-camp same-quality beast
        def _seed_prophet_swap(st: dict[str, Any]) -> None:
            player_state.add_partner(st, 12010105, level=1, star=0)
            player_state._add_award_to_state(st, 203000008, 100)

        player_state.mutate_player(self.TEMP_UID, _seed_prophet_swap)
        st_p = player_state.load_player(self.TEMP_UID)
        swap_p = st_p["partners"][-1]
        r_swap, raw_swap = self._call_raw(12202, {"uid": str(swap_p["uid"])})
        self.assertEqual(r_swap[32202][0]["suc"], 1)
        self.assertNotEqual(str(r_swap[32202][0]["cid"]), str(swap_p["cid"]))

        # 11002 extended activity pack (e.g. 9022501 -> recharge_id 902250101 grants 205000506x50 + 203000002x24 + 202000042x3!)
        shards_0 = shop_bag_handlers._bag_item_count(player_state.load_player(self.TEMP_UID), 205000506)
        eggs_0 = shop_bag_handlers._bag_item_count(player_state.load_player(self.TEMP_UID), 203000002)
        r_pack, raw_pack = self._call_raw(11002, {"id": 902250101})
        self.assertEqual(r_pack[31002][0]["success"], 1)
        st_after_pack = player_state.load_player(self.TEMP_UID)
        self.assertGreaterEqual(shop_bag_handlers._bag_item_count(st_after_pack, 205000506), shards_0 + 50)
        self.assertGreaterEqual(shop_bag_handlers._bag_item_count(st_after_pack, 203000002), eggs_0 + 24)
        # Duplicate purchase of one-time extended pack rejected cleanly
        r_pack_dup = self._call(11002, {"id": 902250101})
        self.assertEqual(r_pack_dup[31002][0]["success"], 0)

        # 11509 bag box 202000002 NEVER drops itself (202000002), and 202000009 syncs partner_haveall
        def _seed_boxes(st: dict[str, Any]) -> None:
            player_state._add_award_to_state(st, 202000002, 5)
            player_state._add_award_to_state(st, 202000009, 1)

        player_state.mutate_player(self.TEMP_UID, _seed_boxes)
        r_box2, _ = self._call_raw(11509, {"cid": 202000002, "count": 5, "ext": "", "value": ""})
        self.assertEqual(r_box2[31509][0]["success"], 1)
        self.assertEqual(shop_bag_handlers._bag_item_count(player_state.load_player(self.TEMP_UID), 202000002), 0)
        r_sel, raw_sel = self._call_raw(11509, {"cid": 202000009, "count": 0, "ext": "", "value": "1"})
        self.assertEqual(r_sel[31509][0]["success"], 1)
        sel_cid = int(config_loader.get_table("propConfig")["202000009"]["sue_value"][0])
        self.assertIn(sel_cid, [int(x) for x in (player_state.load_player(self.TEMP_UID).get("partner_haveall") or [])])

        # --- B3: 10203 4-stat training, 10273 quality-scaled poten recast, 10239 car appraisal, 10709 deep inherit, 10710 myth props ---
        p_uid = str(player_state.load_player(self.TEMP_UID)["partners"][0]["uid"])
        r_tr1, raw_tr1 = self._call_raw(10203, {"uid": p_uid, "type": 1})
        add_keys = {str(kv["key"]) for kv in r_tr1[30203][0].get("addProperty") or []}
        self.assertEqual(add_keys, {"1001", "1002", "1003", "1004"})
        p_pwr_before_tr = next(p["power"] for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == p_uid)
        self._call(10203, {"uid": p_uid, "type": 2})
        p_pwr_after_tr = next(p["power"] for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == p_uid)
        self.assertGreater(p_pwr_after_tr, p_pwr_before_tr)

        # 10239 car appraisal attaches real car_upgrades attrs & updates assess=1
        def _seed_car_and_eq(st: dict[str, Any]) -> None:
            st["currencies"]["200000002"] = max(int(st["currencies"].get("200000002", 0)), 500000)
            st.setdefault("bag", []).append({"uid": "r16_car_1", "cid": 210012201, "type": 3, "count": 1, "cuid": p_uid, "assess": 0})
            st["bag"].append({"uid": "r16_eq_1", "cid": 206115200, "type": 2, "count": 1, "cuid": p_uid, "mythLv": 0})
            st["bag"].append({"uid": "r16_pot_1", "cid": 2150101, "type": 6, "count": 1, "cuid": p_uid, "mythLv": 3})

        player_state.mutate_player(self.TEMP_UID, _seed_car_and_eq)
        r_app, _ = self._call_raw(10239, {"uid": "r16_car_1"})
        self.assertEqual(r_app[30239][0]["suc"], 1)
        st_app = player_state.load_player(self.TEMP_UID)
        self.assertTrue(bool((st_app.get("car_upgrades") or {}).get("r16_car_1", {}).get("attrs")))

        # 10273 poten recast rolls all 4 core stats
        self._call(10273, {"uid": "r16_pot_1", "type": 1})
        self._call(10273, {"uid": "r16_pot_1", "type": 2})
        pot_it = next(it for it in player_state.load_player(self.TEMP_UID)["bag"] if it.get("uid") == "r16_pot_1")
        self.assertEqual({str(kv["key"]) for kv in pot_it.get("props") or []}, {"1001", "1002", "1003", "1004"})

        # 10710 myth upgrade attaches scaled props & boosts partner power
        pwr_b4_myth = next(p["power"] for p in player_state.load_player(self.TEMP_UID)["partners"] if p["uid"] == p_uid)
        r_myth, raw_myth = self._call_raw(10710, {"uid": "r16_eq_1"})
        self.assertEqual(r_myth[50022][0]["success"], 1)
        st_myth = player_state.load_player(self.TEMP_UID)
        eq_it = next(it for it in st_myth["bag"] if it.get("uid") == "r16_eq_1")
        self.assertEqual(int(eq_it["mythLv"]), 1)
        self.assertEqual({str(kv["key"]) for kv in eq_it.get("props") or []}, {"1001", "1002", "1003"})
        self.assertGreater(next(p["power"] for p in st_myth["partners"] if p["uid"] == p_uid), pwr_b4_myth)

        # 10709 deep inheritance swaps break_lv and partner_training cleanly
        def _seed_inherit_pair(st: dict[str, Any]) -> None:
            player_state.add_partner(st, 12010105, level=80, star=6)
            player_state.add_partner(st, 12020105, level=1, star=0)
            p_src = st["partners"][-2]
            p_dst = st["partners"][-1]
            p_src["break_lv"] = 4
            p_dst["break_lv"] = 0
            st.setdefault("partner_training", {})[p_src["uid"]] = {"property": [{"key": "1001", "value": 888}], "addProperty": []}

        player_state.mutate_player(self.TEMP_UID, _seed_inherit_pair)
        st_inh = player_state.load_player(self.TEMP_UID)
        src_u = str(st_inh["partners"][-2]["uid"])
        dst_u = str(st_inh["partners"][-1]["uid"])
        r_inh, _ = self._call_raw(10709, {"cuid": dst_u, "ocuid": src_u})
        self.assertEqual(r_inh[30709][0]["suc"], 1)
        st_inh2 = player_state.load_player(self.TEMP_UID)
        dst_p2 = next(p for p in st_inh2["partners"] if p["uid"] == dst_u)
        self.assertEqual(int(dst_p2["level"]), 80)
        self.assertEqual(int(dst_p2.get("break_lv", 0)), 4)
        self.assertIn(dst_u, st_inh2.get("partner_training") or {})

        # Node protobuf.min_395f6631.js cross-decode over all R16B responses
        samples: list[dict[str, str]] = []
        for raw_list in (raw_boss, raw_train, raw_br, raw_kf, raw_swap, raw_pack, raw_sel, raw_tr1, raw_myth):
            for res_id, res_body in raw_list:
                nm = proto_schema.get_msg_name(res_id)
                if nm:
                    samples.append({"name": nm, "b64": base64.b64encode(res_body).decode("ascii")})
        # Also include our upgraded campaign fight packet
        samples.append({"name": proto_schema.get_msg_name(50001), "b64": base64.b64encode(proto_schema.encode_by_id(50001, f20)).decode("ascii")})
        node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const protoText = fs.readFileSync(payload.protoPath, 'utf8');
const Root = global.dcodeIO.ProtoBuf.loadProto(protoText).build();
let ok = 0;
for (const s of payload.samples) {
  const T = Root[s.name];
  if (!T) throw new Error('missing proto type ' + s.name);
  const obj = T.decode(Buffer.from(s.b64, 'base64'));
  if (!obj || typeof obj !== 'object') throw new Error('bad decode ' + s.name);
  ok++;
}
console.log('NODE_R16B_OK:' + ok);
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": samples}),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node protobuf cross-decode failed: {proc.stderr}")
        self.assertIn(f"NODE_R16B_OK:{len(samples)}", proc.stdout)

    def test_07_r16b_review_2p0_5p1_3p2_rework(self) -> None:
        """R16B review rework: verify all 2 P0 + 5 P1 + 3 P2 fixes (positive, negative, cross-day, real-save clone, Node protobuf decode)."""
        import zlib
        from handlers import shop_bag_handlers

        # --- P0-1: Cross-day reset / fresh welfare + 11002 0-RMB free tier (901141101) never raises KeyError ---
        def _simulate_cross_day(st: dict[str, Any]) -> None:
            st.setdefault("tasks", {})["daily_progress"] = {}
            st["welfare"] = {}

        player_state.mutate_player(self.TEMP_UID, _simulate_cross_day)
        st_cd0 = player_state.load_player(self.TEMP_UID)
        vip_exp_0 = int(st_cd0["role"].get("vip_exp", 0) or 0)
        r_free = self._call(11002, {"id": 901141101})
        self.assertEqual(r_free[31002][0]["success"], 1)
        st_cd1 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_cd1["welfare"].get("total_recharge_rmb", 0) or 0), 0)
        self.assertEqual(int(st_cd1["role"].get("vip_exp", 0) or 0), vip_exp_0)
        # Second claim of one-time 0-RMB tier blocked
        self.assertEqual(self._call(11002, {"id": 901141101})[31002][0]["success"], 0)

        # --- P2-1: activityConfig limit > 1 (901140102 has limit=3, not in rechargeConfig) ---
        for idx in range(3):
            r_lim = self._call(11002, {"id": 901140102})
            self.assertEqual(r_lim[31002][0]["success"], 1, f"901140102 buy #{idx + 1} should succeed")
        self.assertEqual(self._call(11002, {"id": 901140102})[31002][0]["success"], 0)

        # --- P1-1: 11010 shares privilege slot cap & bidirectional tequan_bought guard with 11002/11006 ---
        self.assertEqual(self._call(11010, {"itemid": 624})[31010][0]["success"], 1)
        self.assertEqual(self._call(11010, {"itemid": 624})[31010][0]["success"], 0)
        # 11006(key="1") -> 11010(itemid=120) blocked
        self.assertEqual(self._call(11006, {"key": "1"})[31006][0]["success"], 1)
        self.assertEqual(self._call(11010, {"itemid": 120})[31010][0]["success"], 0)
        # 11010(itemid=121) -> 11006(key="2") blocked
        self.assertEqual(self._call(11010, {"itemid": 121})[31010][0]["success"], 1)
        self.assertEqual(self._call(11006, {"key": "2"})[31006][0]["success"], 0)

        # --- P0-2: 10239 car appraisal & 10230 car purging store 2xxx ratios as decimal (NOT *1200), deterministic crc32, no duplicate appraisal ---
        car_cfg = config_loader.get_table("carUpgradeConfig")
        kind_list = (car_cfg.get("attibute_kind") or {}).get("list") or {}
        k_keys = sorted(kind_list.keys())
        # Deterministically pick a c_uid whose zlib.crc32 maps to a 2xxx ratio key
        car_uid_2xxx = next(
            f"r16_car_ratio_{i}"
            for i in range(100)
            if str(k_keys[zlib.crc32(f"r16_car_ratio_{i}".encode("utf-8")) % len(k_keys)]).startswith("2")
        )
        p0_uid = str(player_state.load_player(self.TEMP_UID)["partners"][0]["uid"])

        def _seed_car_rework(st: dict[str, Any]) -> None:
            st["currencies"]["200000002"] = max(int(st["currencies"].get("200000002", 0)), 2_000_000)
            st.setdefault("bag", []).append(
                {"uid": car_uid_2xxx, "cid": 210012201, "type": 3, "count": 1, "cuid": p0_uid, "assess": 0}
            )
            player_state.recompute_all_powers(st)

        player_state.mutate_player(self.TEMP_UID, _seed_car_rework)
        st_b4_car = player_state.load_player(self.TEMP_UID)
        p0_b4_car = next(p for p in st_b4_car["partners"] if p["uid"] == p0_uid)
        pwr_b4_car = int(p0_b4_car["power"])

        r_app1 = self._call(10239, {"uid": car_uid_2xxx})
        self.assertEqual(r_app1[30239][0]["suc"], 1)
        st_af_car = player_state.load_player(self.TEMP_UID)
        car_attrs = (st_af_car.get("car_upgrades") or {}).get(car_uid_2xxx, {}).get("attrs") or {}
        self.assertTrue(any(str(k).startswith("2") for k in car_attrs))
        for ak, av in car_attrs.items():
            if str(ak).startswith("2"):
                self.assertGreater(float(av), 0.0)
                self.assertLessEqual(float(av), 0.25, f"2xxx car attr {ak}={av} exploded!")
        p0_af_car = next(p for p in st_af_car["partners"] if p["uid"] == p0_uid)
        self.assertLess(int(p0_af_car["power"]), int(pwr_b4_car * 1.5), "Car appraisal caused power explosion!")
        # Repeat 10239 blocked & attrs unchanged
        attrs_snapshot = dict(car_attrs)
        r_app2 = self._call(10239, {"uid": car_uid_2xxx})
        self.assertEqual(r_app2[30239][0]["suc"], 0)
        self.assertEqual(
            (player_state.load_player(self.TEMP_UID).get("car_upgrades") or {}).get(car_uid_2xxx, {}).get("attrs"),
            attrs_snapshot,
        )
        # 10230 car purging on a 2xxx key also stays decimal <= 0.25
        key_2xxx = next(str(k) for k in car_attrs if str(k).startswith("2"))
        self._call(10230, {"uid": car_uid_2xxx, "type": 1, "key": key_2xxx})
        car_attrs_purged = (player_state.load_player(self.TEMP_UID).get("car_upgrades") or {}).get(car_uid_2xxx, {}).get("attrs") or {}
        self.assertLessEqual(float(car_attrs_purged.get(key_2xxx, 0.0)), 0.25)

        # --- P1-3: 10203 training must NOT double-count with partner_drill (exact power parity with player_state.recompute_all_powers) ---
        from handlers import partner_handlers as _ph

        st_b4_tr = copy.deepcopy(player_state.load_player(self.TEMP_UID))
        _ph._recompute_all_with_talents(st_b4_tr)
        pwr_b4_tal = int(next(p["power"] for p in st_b4_tr["partners"] if p["uid"] == p0_uid))
        st_b4_ps = copy.deepcopy(player_state.load_player(self.TEMP_UID))
        player_state.recompute_all_powers(st_b4_ps)
        pwr_b4_ps = int(next(p["power"] for p in st_b4_ps["partners"] if p["uid"] == p0_uid))

        self._call(10203, {"uid": p0_uid, "type": 1})
        self._call(10203, {"uid": p0_uid, "type": 2})
        st_tr = copy.deepcopy(player_state.load_player(self.TEMP_UID))
        pwr_after_10203 = int(next(p["power"] for p in st_tr["partners"] if p["uid"] == p0_uid))
        player_state.recompute_all_powers(st_tr)
        pwr_recomputed = int(next(p["power"] for p in st_tr["partners"] if p["uid"] == p0_uid))
        # Delta from 10203 in _recompute_all_with_talents must match delta in player_state.recompute_all_powers (within 1pt rounding, never 2x)
        self.assertGreater(pwr_recomputed, pwr_b4_ps)
        self.assertLessEqual(
            abs((pwr_after_10203 - pwr_b4_tal) - (pwr_recomputed - pwr_b4_ps)),
            2,
            f"10203 training double-counted: {pwr_after_10203 - pwr_b4_tal} != {pwr_recomputed - pwr_b4_ps}",
        )
        # And when t_extra is empty (no shenqi/heaven extras), absolute power matches player_state.recompute_all_powers with delta == 0
        st_clean_tr = copy.deepcopy(player_state.load_player(self.TEMP_UID))
        st_clean_tr["shenqi"] = {}
        st_clean_tr["chuanji"] = {}
        st_clean_tr["formation"] = None
        st_clean_tr["holy_beast"] = {}
        st_clean_tr["soul"] = {}
        st_clean_tr["partner_talents"] = {}
        st_clean_tr["partner_guizhen"] = {}
        for _pp in st_clean_tr["partners"]:
            _pp["heaven_lv"] = 0
            _pp["hun_level"] = 0
        _ph._recompute_all_with_talents(st_clean_tr)
        pwr_clean_tal = int(next(p["power"] for p in st_clean_tr["partners"] if p["uid"] == p0_uid))
        player_state.recompute_all_powers(st_clean_tr)
        pwr_clean_ps = int(next(p["power"] for p in st_clean_tr["partners"] if p["uid"] == p0_uid))
        self.assertEqual(pwr_clean_tal, pwr_clean_ps, f"Clean 10203 power drift: {pwr_clean_tal} != {pwr_clean_ps}")

        # --- P1-4: Deployed partner protection in 12202/12203 & 10709 + 12202 cost + 12203 skin cleanup ---
        r_dep_12202 = self._call(12202, {"uid": p0_uid})
        self.assertEqual(r_dep_12202[32202][0]["suc"], 0)
        # Deployed partner rejected by 10709
        def _seed_p14_partners(st: dict[str, Any]) -> None:
            player_state.add_partner(st, 12010105, level=1, star=0)
            p_free = st["partners"][-1]
            st.setdefault("partner_skins", {})[str(p_free["uid"])] = [999001]
            # Zero out 203000008 and xlpoint to test insufficient-cost rejection
            st["bag"] = [it for it in st.get("bag", []) if int(it.get("cid", 0) or 0) != 203000008]
            st.setdefault("prophet", {})["xlpoint"] = 0

        player_state.mutate_player(self.TEMP_UID, _seed_p14_partners)
        free_uid = str(player_state.load_player(self.TEMP_UID)["partners"][-1]["uid"])
        free_cid_0 = int(player_state.load_player(self.TEMP_UID)["partners"][-1]["cid"])
        # 10709 rejects deployed p0_uid as either source or destination
        self.assertEqual(self._call(10709, {"cuid": p0_uid, "ocuid": free_uid})[30709][0]["suc"], 0)
        self.assertEqual(self._call(10709, {"cuid": free_uid, "ocuid": p0_uid})[30709][0]["suc"], 0)
        # 12202 rejects when 203000008 & xlpoint are 0
        self.assertEqual(self._call(12202, {"uid": free_uid})[32202][0]["suc"], 0)
        # Grant 203000008 x100 -> 12202 succeeds, deducts 100, and 12203 saves new cid & clears old skin
        player_state.mutate_player(self.TEMP_UID, lambda st: player_state._add_award_to_state(st, 203000008, 100))
        r_sw_ok = self._call(12202, {"uid": free_uid})
        self.assertEqual(r_sw_ok[32202][0]["suc"], 1)
        new_cid = int(r_sw_ok[32202][0]["cid"])
        self.assertNotEqual(new_cid, free_cid_0)
        self.assertEqual(shop_bag_handlers._bag_item_count(player_state.load_player(self.TEMP_UID), 203000008), 0)
        r_save = self._call(12203, {"type": 1})
        self.assertEqual(r_save[32203][0]["suc"], 1)
        st_after_sw = player_state.load_player(self.TEMP_UID)
        swapped_p = next(p for p in st_after_sw["partners"] if p["uid"] == free_uid)
        self.assertEqual(int(swapped_p["cid"]), new_cid)
        self.assertNotIn(free_uid, st_after_sw.get("partner_skins") or {})

        # --- P1-5: 10273 poten recast rejects non-poten equip (zero mutation), enforces cost & cap ---
        def _seed_p15(st: dict[str, Any]) -> None:
            st.setdefault("bag", []).append({"uid": "r16_non_poten_eq", "cid": 206115200, "type": 2, "count": 1, "cuid": ""})
            st["bag"].append({"uid": "r16_valid_poten", "cid": 2150101, "type": 6, "count": 1, "cuid": "", "mythLv": 2})

        player_state.mutate_player(self.TEMP_UID, _seed_p15)
        st_b4_np = copy.deepcopy(player_state.load_player(self.TEMP_UID))
        r_np = self._call(10273, {"uid": "r16_non_poten_eq", "type": 1})
        self.assertIn(30273, r_np)
        st_af_np = player_state.load_player(self.TEMP_UID)
        self.assertEqual(
            next(it for it in st_af_np["bag"] if it.get("uid") == "r16_non_poten_eq"),
            next(it for it in st_b4_np["bag"] if it.get("uid") == "r16_non_poten_eq"),
        )
        self.assertNotIn("r16_non_poten_eq", st_af_np.get("poten_recast_pending") or {})
        # Insufficient gold rejects poten recast cleanly
        player_state.mutate_player(self.TEMP_UID, lambda st: st["currencies"].__setitem__("200000002", 0))
        self._call(10273, {"uid": "r16_valid_poten", "type": 1})
        self.assertNotIn("r16_valid_poten", player_state.load_player(self.TEMP_UID).get("poten_recast_pending") or {})
        # Sufficient gold allows recast, deducts gold, and caps recast_cnt <= 5
        player_state.mutate_player(self.TEMP_UID, lambda st: st["currencies"].__setitem__("200000002", 500_000))
        for _ in range(8):
            self._call(10273, {"uid": "r16_valid_poten", "type": 1})
            self._call(10273, {"uid": "r16_valid_poten", "type": 2})
        st_pot_cap = player_state.load_player(self.TEMP_UID)
        pot_it_cap = next(it for it in st_pot_cap["bag"] if it.get("uid") == "r16_valid_poten")
        self.assertLessEqual(int(pot_it_cap.get("recast_cnt", 0) or 0), 5)
        self.assertLess(int(st_pot_cap["currencies"]["200000002"]), 500_000)

        # --- P2-2: 11509 use_type=13 self_cid guard & 11524 sync_partner_haveall ---
        prop_cfg = config_loader.get_table("propConfig")
        parsed_no_self, _ = shop_bag_handlers._parse_effect_dec_awards(prop_cfg["202000002"], prop_cfg, self_cid=202000002)
        self.assertNotIn(202000002, [c for c, _ in parsed_no_self])
        # 11524 partner-granting select box syncs partner_haveall (pick valid partnerConfig entry sue_value[2] = 12011305)
        sel_cid_24 = int(prop_cfg["202000009"]["sue_value"][2])
        def _prep_11524(st: dict[str, Any]) -> None:
            player_state._add_award_to_state(st, 202000009, 1)
            st["partner_haveall"] = [int(x) for x in (st.get("partner_haveall") or []) if int(x) != sel_cid_24]

        player_state.mutate_player(self.TEMP_UID, _prep_11524)
        r_1524 = self._call(11524, {"cid": 202000009, "count": 1, "ext": "3"})
        self.assertEqual(r_1524[31524][0]["success"], 1)
        self.assertIn(sel_cid_24, [int(x) for x in (player_state.load_player(self.TEMP_UID).get("partner_haveall") or [])])

        # --- P1-2 & P2-3: invincible blocks follow-strike & death_dmg; dead caster skips ally_revive; revive+heal no duplicate atk:1 ---
        import random as _random

        buff_cfg = config_loader.get_table("buffConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        priority_map = (config_loader.get_table("fightCurrencyConfig") or {}).get("targe_tpriority") or {}
        coeffs = config_loader.get_coefficients()

        def _mk_unit(idx: int, side: int, hp: int, max_hp: int, atk: int, speed: int, **kw: Any) -> battle_engine.CombatUnit:
            return battle_engine.CombatUnit(
                idx=idx,
                side=side,
                uid=f"u_{idx}",
                cid=12010105 if side == 0 else 12020105,
                name=f"unit_{idx}",
                camp=1 if side == 0 else 2,
                orienta=1,
                level=50,
                star=5,
                carry="",
                max_hp=max_hp,
                hp=hp,
                atk=atk,
                defense=1000,
                speed=speed,
                power=10000,
                atk_id=300999991,
                active_skills=kw.pop("active_skills", []),
                **kw,
            )

        # Case 1 (P1-2): invincible target takes 0 dmg from main attack, combo, chase, counter, AND death_dmg
        inv_status = {
            "kind": "invincible",
            "category": "stat",
            "buff_id": buff_ids["invincible"],
            "rounds": 2,
            "pct": 0.0,
            "atk_snapshot": 0,
            "source_unit": None,
            "stacks": 1,
        }
        u_combo = _mk_unit(1, 0, 50000, 50000, 30000, 300, combo_prob=1.0, combo_max=2, kill_chase=True)
        u_combo.statuses.append(dict(inv_status))
        u_inv_def = _mk_unit(11, 1, 50000, 50000, 30000, 200, counter_pct=1.0)
        u_inv_def.statuses.append(dict(inv_status))
        # Also include a fragile bomber with death_dmg that dies to u_combo's teammate so death_dmg hits invincible u_inv_def
        u_bomber = _mk_unit(
            2, 0, 100, 20000, 40000, 50,
            death_effects=[{"kind": "death_dmg", "pct": 2.0, "max_targets": 2}],
        )
        u_killer = _mk_unit(12, 1, 50000, 50000, 50000, 250)
        u_killer.statuses.append(dict(inv_status))
        fight_inv = battle_engine._simulate_battle(
            [u_combo, u_bomber],
            [u_inv_def, u_killer],
            battle_id=99001,
            lname="L",
            rname="R",
            awards=[],
            rng=_random.Random(7),
            buff_cfg=buff_cfg,
            priority_map=priority_map,
            coeffs=coeffs,
            guarantee_win=False,
            write_json=False,
            max_bouts=1,
        )
        self.assertEqual(u_inv_def.hp, 50000, "Invincible defender took damage from combo/chase/death_dmg!")
        self.assertEqual(u_combo.hp, 50000, "Invincible attacker took damage from counter!")
        self.assertEqual(u_killer.hp, 50000, "Invincible killer took damage from death_dmg!")

        # Shared active skill with both ally_revive_pct (parsed from real effect_dec) AND heal_mul
        base_revive_skill = {
            "skill_id": 999901,
            "release_round": 1,
            "cooldown": 1,
            "dmg_mul": 1.2,
            "heal_mul": 1.5,
            "is_self_heal": False,
            "is_heal_only": False,
            "max_targets": 1,
            "target_mode": "single",
            "effect_dec": "对敌方造成120%伤害，复活1名阵亡友方并回复40%生命，同时治疗己方全体",
        }

        # Case 2 (P1-2): reflect-killed caster must NOT trigger ally_revive
        c_dead_ally = _mk_unit(2, 0, 0, 30000, 5000, 90)
        c_caster_fragile = _mk_unit(1, 0, 100, 100, 50000, 300, active_skills=[dict(base_revive_skill)])
        c_reflect_def = _mk_unit(11, 1, 999999, 999999, 1000, 50, reflect_pct=2.0)
        fight_reflect = battle_engine._simulate_battle(
            [c_caster_fragile, c_dead_ally],
            [c_reflect_def],
            battle_id=99002,
            lname="L",
            rname="R",
            awards=[],
            rng=_random.Random(11),
            buff_cfg=buff_cfg,
            priority_map=priority_map,
            coeffs=coeffs,
            guarantee_win=False,
            write_json=False,
            max_bouts=1,
        )
        self.assertEqual(c_caster_fragile.hp, 0)
        self.assertEqual(c_dead_ally.hp, 0, "Reflect-killed caster must NOT trigger ally_revive!")

        # Case 3 (P2-3): surviving caster casts revive + heal -> newly revived ally idx=2 has AT MOST ONE atk==1 entry in that wave
        c_dead_ally2 = _mk_unit(2, 0, 0, 30000, 5000, 90)
        c_caster_ok = _mk_unit(1, 0, 100000, 100000, 15000, 300, active_skills=[dict(base_revive_skill)])
        c_dummy = _mk_unit(11, 1, 500000, 500000, 100, 50)
        fight_rev_heal = battle_engine._simulate_battle(
            [c_caster_ok, c_dead_ally2],
            [c_dummy],
            battle_id=99003,
            lname="L",
            rname="R",
            awards=[],
            rng=_random.Random(12),
            buff_cfg=buff_cfg,
            priority_map=priority_map,
            coeffs=coeffs,
            guarantee_win=False,
            write_json=False,
            max_bouts=1,
        )
        self.assertGreater(c_dead_ally2.hp, 0)
        revive_waves = [
            w
            for w in fight_rev_heal["wave_infos"]
            if int((w.get("atk_affect") or {}).get("skill_id", 0)) == 999901
        ]
        self.assertTrue(revive_waves)
        atk1_for_revived = [
            d
            for d in (revive_waves[0]["atk_affect"].get("datas") or [])
            if int(d["idx"]) == 2 and int(d["atk"]) == 1
        ]
        self.assertEqual(len(atk1_for_revived), 1, f"Duplicate atk:1 for revived ally in same wave: {revive_waves[0]['atk_affect']['datas']}")

        # Node protobuf.min_395f6631.js cross-decode + strict 0 negative HP / 0 NaN check across all 3 battle packets
        pb_samples = [
            {
                "name": proto_schema.get_msg_name(50001),
                "b64": base64.b64encode(proto_schema.encode_by_id(50001, pkt)).decode("ascii"),
            }
            for pkt in (fight_inv, fight_reflect, fight_rev_heal)
        ]
        node_check = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global;
global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const protoText = fs.readFileSync(payload.protoPath, 'utf8');
const Root = global.dcodeIO.ProtoBuf.loadProto(protoText).build();
let ok = 0;
for (const s of payload.samples) {
  const obj = Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  for (const w of (obj.wave_infos || [])) {
    const aff = w.atk_affect;
    if (aff && aff.datas) {
      for (const d of aff.datas) {
        const hp = Number(d.hp);
        if (Number.isNaN(hp) || hp < 0) throw new Error('Invalid hp: ' + d.hp);
      }
    }
  }
  ok++;
}
console.log('NODE_R16B_REWORK_OK:' + ok);
"""
        proc2 = subprocess.run(
            ["node", "-e", node_check],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": pb_samples}),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc2.returncode, 0, f"Node rework decode failed: {proc2.stderr}")
        self.assertIn(f"NODE_R16B_REWORK_OK:{len(pb_samples)}", proc2.stdout)


class TestR17TrackBDepth(TrackBTestBase):
    """Round 17 Track B depth upgrades: B0 power sync, B1 combat depth, B2 PVE/PVP real config, B3 economy/growth."""

    TEMP_UID = "r17b_unit_depth"

    def _call_ws(self, msg_id: int, payload: dict[str, Any] | None = None) -> dict[int, list[dict[str, Any]]]:
        import mock_ws

        handler = mock_ws.HANDLERS[msg_id]
        body = proto_schema.encode_by_id(msg_id, payload) if payload is not None else b""
        packets = handler(self.sess, body) or []
        out: dict[int, list[dict[str, Any]]] = {}
        for _, pid, raw in packets:
            out.setdefault(pid, []).append(proto_schema.decode_by_id(pid, raw))
        return out

    def test_01_b0_partner_list_10201_readonly_power_sync(self) -> None:
        """B0: handlers.partner_handlers._handle_10201_partner_list syncs powers in-memory without writing disk."""
        import mock_ws
        from handlers import partner_handlers

        self.assertIs(self.dispatch[10201], partner_handlers._handle_10201_partner_list)
        self.assertIs(mock_ws.HANDLERS[10201], partner_handlers._handle_10201_partner_list)

        # Corrupt stored power values on disk to simulate stale save before recompute
        st = player_state.load_player(self.TEMP_UID)
        for p in st.get("partners", []):
            p["power"] = 1
        if "1" in (st.get("teams") or {}):
            st["teams"]["1"]["combat"] = 1
        player_state.save_player(self.TEMP_UID, st)

        save_path = player_state._save_path(self.TEMP_UID)
        with open(save_path, "rb") as f:
            raw_before = f.read()

        dec_10201 = self._call(10201, {"msg": 1})
        self.assertIn(50004, dec_10201)
        plist_10201 = {str(p["uid"]): int(p["power"]) for p in dec_10201[50004][0].get("partner_list") or []}
        self.assertTrue(plist_10201)
        self.assertTrue(all(pw > 1 for pw in plist_10201.values()), f"Stale power leaked: {plist_10201}")

        # Must remain strictly read-only on disk
        with open(save_path, "rb") as f:
            raw_after = f.read()
        self.assertEqual(raw_before, raw_after, "10201 must NOT mutate save file on disk")

        # 10201 must match 10202 and unified recompute_all_powers(include_talents_poten=True) 100%
        st_uni = player_state.load_player(self.TEMP_UID)
        expected_uni_combat = player_state.recompute_all_powers(st_uni, include_talents_poten=True)
        dec_10401 = self._call_ws(10401, {"team": 1})
        self.assertIn(50005, dec_10401)
        form = dec_10401[50005][0]["form"]
        team1_uids = [
            str(e.get("value", ""))
            for e in (form.get("form_list") or [])
            if str(e.get("value", "")) not in ("", "0")
        ]
        team1_sum_10201 = sum(plist_10201[u] for u in team1_uids if u in plist_10201)
        self.assertEqual(team1_sum_10201, expected_uni_combat)
        if team1_uids:
            dec_10202 = self._call(10202, {"uid": team1_uids[0]})[30202][0]
            self.assertEqual(plist_10201[team1_uids[0]], int(dec_10202["combat"]))

        dec_10001 = self._call_ws(10001, {"username": self.TEMP_UID})
        plist_10001 = {str(p["uid"]): int(p["power"]) for p in dec_10001[50004][0].get("partner_list") or []}
        self.assertEqual(set(plist_10201.keys()), set(plist_10001.keys()))
        st_def = player_state.load_player(self.TEMP_UID)
        expected_def_combat = player_state.recompute_all_powers(st_def)
        self.assertEqual(int(form["combat"]), expected_def_combat)

    def test_02_b1_combat_depth_control_shield_invincible_camp_shenqi(self) -> None:
        """B1: Real control/petrify/DoT/cleanse, shield+true_dmg+invincible across all 6 channels, camp restraint, shenqi."""
        buff_cfg = config_loader.get_table("buffConfig")
        skill_cfg = config_loader.get_table("skillConfig")
        priority_map = (config_loader.get_table("fightCurrencyConfig") or {}).get("targe_tpriority") or {}
        coeffs = battle_engine.get_coefficients()
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)

        # 1) Official client effect_type alignment: stun/freeze/petrify=601, silence=602, taunt=606, burn/bleed/poison in DOT
        for k in ("stun", "freeze", "petrify"):
            self.assertEqual(int(buff_cfg[buff_ids[k]]["effect_type"]), 601, f"{k} must use NOT_ACTION(601)")
        self.assertEqual(int(buff_cfg[buff_ids["silence"]]["effect_type"]), 602)
        self.assertEqual(int(buff_cfg[buff_ids["taunt"]]["effect_type"]), 606)
        for k in ("bleed", "poison", "burn"):
            self.assertIn(int(buff_cfg[buff_ids[k]]["effect_type"]), (702, 704, 706, 710))

        # Tooltip DoT % parsing & petrify parsing from real skillConfig
        eff_pet = battle_engine._parse_skill_statuses("对前方单体造成200%伤害，100%概率对目标附加【石化】效果，持续2回合")
        self.assertTrue(any(e["kind"] == "petrify" and e["category"] == "control" for e in eff_pet))
        eff_dot = battle_engine._parse_skill_statuses(
            "对全体造成100%伤害，100%概率附加【灼烧】状态，持续2回合\n<font color=#42ba3c>灼烧：每回合损失施法者攻击力22%的生命值</font>"
        )
        burn_e = [e for e in eff_dot if e["kind"] == "burn"]
        self.assertTrue(burn_e and abs(burn_e[0]["pct"] - 0.22) < 1e-6)
        extras_true = battle_engine._parse_skill_combat_extras("对单体造成150%真实伤害并无视护盾")
        self.assertTrue(extras_true["true_dmg"] and extras_true["ignore_shield"])

        def _mk(idx: int, side: int, camp: int = 1, hp: int = 100000, atk: int = 10000, defense: int = 1000, spd: int = 150, **kw: Any):
            return battle_engine.CombatUnit(
                idx=idx, side=side, uid=f"u_{idx}", cid=12010212, name=f"U{idx}", camp=camp, orienta=1,
                level=80, star=8, carry="1020501", max_hp=hp, hp=hp, atk=atk, defense=defense, speed=spd,
                power=50000, atk_id=300101101, active_skills=kw.pop("active_skills", []), **kw,
            )

        # 2) Petrify skips turn & blocks counterattack while active; Cleanse removes control/DoT while keeping shield
        u_pet = _mk(2, 0, spd=100, counter_pct=1.0)
        u_foe = _mk(12, 1, spd=200, atk=1000)
        battle_engine._attach_status(u_pet, kind="petrify", category="control", buff_id=buff_ids["petrify"], rounds=1, pct=0.0, atk_snapshot=1000, source_unit=u_foe)
        fight_pet = battle_engine._simulate_battle(
            [u_pet], [u_foe], battle_id=97001, lname="L", rname="R", awards=[], rng=random.Random(1),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs, guarantee_win=False, max_bouts=1,
        )
        self.assertEqual(u_pet.dmg_dealt, 0, "Petrified unit must neither act nor counterattack")

        # Cleanse removes petrify + burn while preserving shield
        u_cln = _mk(2, 0, spd=100)
        battle_engine._grant_shield(u_cln, shield_amt=4000, buff_id=buff_ids["shield"], rounds=2, caster=u_cln)
        battle_engine._attach_status(u_cln, kind="petrify", category="control", buff_id=buff_ids["petrify"], rounds=2, pct=0.0, atk_snapshot=1000, source_unit=u_foe)
        battle_engine._attach_status(u_cln, kind="burn", category="dot", buff_id=buff_ids["burn"], rounds=2, pct=0.20, atk_snapshot=1000, source_unit=u_foe)
        removed = battle_engine._cleanse_unit(u_cln)
        self.assertIn("petrify", removed)
        self.assertIn("burn", removed)
        self.assertEqual(u_cln.shield_hp, 4000, "Cleanse must preserve positive shield")

        # 3) Invincible takes 0 HP & 0 shield loss across DoT, reflect, main hit, combo, counter, and death_dmg
        u_inv = _mk(2, 0, hp=50000, atk=20000, spd=200, combo_prob=1.0, combo_max=1)
        u_ref = _mk(12, 1, hp=5000, atk=15000, spd=100, reflect_pct=0.50, counter_pct=1.0, death_effects=[{"kind": "death_dmg", "pct": 1.0}])
        battle_engine._grant_shield(u_inv, shield_amt=5000, buff_id=buff_ids["shield"], rounds=3, caster=u_inv)
        battle_engine._attach_status(u_inv, kind="invincible", category="stat", buff_id=buff_ids["invincible"], rounds=2, pct=1.0, atk_snapshot=1, source_unit=u_inv)
        battle_engine._attach_status(u_inv, kind="burn", category="dot", buff_id=buff_ids["burn"], rounds=2, pct=0.50, atk_snapshot=20000, source_unit=u_ref)
        fight_inv = battle_engine._simulate_battle(
            [u_inv], [u_ref], battle_id=97002, lname="L", rname="R", awards=[], rng=random.Random(2),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs, guarantee_win=False, max_bouts=1,
        )
        self.assertEqual(u_inv.hp, 50000, "Invincible unit must take 0 HP damage from DoT + reflect + death_dmg")
        self.assertEqual(u_inv.shield_hp, 5000, "Invincible unit must lose 0 shield")

        # 4) Shield absorption & spill-over + True damage bypassing high defense & shield
        u_atk_td = _mk(2, 0, hp=50000, atk=10000, spd=200, active_skills=[{
            "skill_id": 300101101, "release_round": 1, "cooldown": 2, "dmg_mul": 1.0, "heal_mul": 0.0,
            "target_mode": "single", "max_targets": 1, "effect_dec": "对单体造成100%真实伤害并无视护盾",
        }])
        u_tank = _mk(12, 1, hp=50000, atk=100, defense=50000, spd=50, rates={"2208": 0.70})
        battle_engine._grant_shield(u_tank, shield_amt=8000, buff_id=buff_ids["shield"], rounds=2, caster=u_tank)
        fight_td = battle_engine._simulate_battle(
            [u_atk_td], [u_tank], battle_id=97003, lname="L", rname="R", awards=[], rng=random.Random(3),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs, guarantee_win=False, max_bouts=1,
        )
        self.assertEqual(u_tank.hp, 40000, "True damage 100% of 10000 ATK must bypass 50000 DEF, 70% DR, and shield")
        self.assertEqual(u_tank.shield_hp, 8000, "ignore_shield true damage bypasses shield without touching shield")

        # Normal damage hits shield first then spills remaining damage to HP
        u_atk_n = _mk(2, 0, hp=50000, atk=10000, spd=200)
        u_sh = _mk(12, 1, hp=50000, atk=100, defense=0, spd=50)
        battle_engine._grant_shield(u_sh, shield_amt=3000, buff_id=buff_ids["shield"], rounds=2, caster=u_sh)
        fight_sh = battle_engine._simulate_battle(
            [u_atk_n], [u_sh], battle_id=97004, lname="L", rname="R", awards=[], rng=random.Random(4),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs, guarantee_win=False, max_bouts=1,
        )
        self.assertEqual(u_sh.shield_hp, 0, "Shield must break once absorbed")
        self.assertGreater(u_sh.dmg_taken, 3000)
        self.assertEqual(50000 - u_sh.hp, u_sh.dmg_taken - 3000)

        # 5) Camp restraint (1->2, 2->3, 3->1, 4<->5 = 1.25x) increases real battle damage
        self.assertAlmostEqual(battle_engine._camp_restraint_multiplier(1, 2), 1.25)
        self.assertAlmostEqual(battle_engine._camp_restraint_multiplier(2, 3), 1.25)
        self.assertAlmostEqual(battle_engine._camp_restraint_multiplier(3, 1), 1.25)
        self.assertAlmostEqual(battle_engine._camp_restraint_multiplier(4, 5), 1.25)
        self.assertAlmostEqual(battle_engine._camp_restraint_multiplier(5, 4), 1.25)
        self.assertAlmostEqual(battle_engine._camp_restraint_multiplier(1, 1), 1.0)

        a_neutral, d_neutral = _mk(2, 0, camp=1, atk=10000, spd=200), _mk(12, 1, camp=1, hp=100000, atk=100, defense=1000, spd=50)
        a_counter, d_counter = _mk(2, 0, camp=1, atk=10000, spd=200), _mk(12, 1, camp=2, hp=100000, atk=100, defense=1000, spd=50)
        battle_engine._simulate_battle(
            [a_neutral], [d_neutral], battle_id=97005, lname="L", rname="R", awards=[], rng=random.Random(42),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs, guarantee_win=False, max_bouts=1,
        )
        battle_engine._simulate_battle(
            [a_counter], [d_counter], battle_id=97006, lname="L", rname="R", awards=[], rng=random.Random(42),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs, guarantee_win=False, max_bouts=1,
        )
        self.assertGreater(a_counter.dmg_dealt, int(a_neutral.dmg_dealt * 1.15), "Camp restraint must increase battle damage by ~25%")

        # 6) Shenqi opener archetypes (1=offense crit_up, 2=defense dr_up+higher shield, 3=support spd_up)
        p_base = [_mk(2, 0, hp=20000, atk=5000)]
        w1 = battle_engine._apply_shenqi_opener(copy.deepcopy(p_base), [], {"unlocked": [1], "active_id": 1, "levels": {"1": 5}, "stars": {"1": 2}}, buff_ids)
        w2 = battle_engine._apply_shenqi_opener(copy.deepcopy(p_base), [], {"unlocked": [2], "active_id": 2, "levels": {"2": 5}, "stars": {"2": 2}}, buff_ids)
        w3 = battle_engine._apply_shenqi_opener(copy.deepcopy(p_base), [], {"unlocked": [3], "active_id": 3, "levels": {"3": 5}, "stars": {"3": 2}}, buff_ids)
        for w in (w1, w2, w3):
            self.assertIsNotNone(w)
            self.assertIn(str(w["atk_affect"]["skill_id"]), skill_cfg)
            self.assertEqual(w["atk_affect"]["ext"], [])
        sh1 = int(w1["atk_affect"]["datas"][0]["buffs"][0].split("#")[1])
        sh2 = int(w2["atk_affect"]["datas"][0]["buffs"][0].split("#")[1])
        self.assertGreater(sh2, sh1, "Defense artifact archetype must grant larger shield than offense archetype")

        # 7) Node protobuf.min_395f6631.js cross-decode + 0 NaN + 0 negative HP + 0 atk_affect.ext
        pb_samples = [
            {"name": proto_schema.get_msg_name(50001), "b64": base64.b64encode(proto_schema.encode_by_id(50001, pkt)).decode("ascii")}
            for pkt in (fight_pet, fight_inv, fight_td, fight_sh)
        ]
        node_check = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const code = fs.readFileSync(payload.pbPath, 'utf8');
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', code))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
let ok = 0;
for (const s of payload.samples) {
  const obj = Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  for (const w of (obj.wave_infos || [])) {
    const aff = w.atk_affect;
    if (aff && aff.ext && aff.ext.length > 0) throw new Error('Non-empty atk_affect.ext');
    if (aff && aff.datas) {
      for (const d of aff.datas) {
        const hp = Number(d.hp);
        if (Number.isNaN(hp) || hp < 0) throw new Error('Invalid hp: ' + d.hp);
        if (Number(d.atk) < 1) throw new Error('Invalid atk: ' + d.atk);
      }
    }
  }
  ok++;
}
console.log('NODE_R17B_B1_OK:' + ok);
"""
        proc = subprocess.run(
            ["node", "-e", node_check],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": pb_samples}),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node B1 decode failed: {proc.stderr}")
        self.assertIn(f"NODE_R17B_B1_OK:{len(pb_samples)}", proc.stdout)

    def test_03_b2_pve_pvp_config_driven_ranks_guess_replays(self) -> None:
        """B2: Config-driven PVE/PVP trials, mist, ranks, guessing settlement, replays, and cross-day resets."""
        # 1) XL Trial (13707/13708) driven by mafiatrialpassConfig + battle video recorded
        r_xl_f = self._call(13707, {"type": 1})
        self.assertIn(50001, r_xl_f)
        self.assertIn(50006, r_xl_f)
        self.assertIn(33707, r_xl_f)
        r_xl_box = self._call(13707, {"type": 2})
        self.assertIn(50006, r_xl_box)
        r_xl_t = self._call(13708, {"type": 2, "id": 1})
        self.assertIn(50006, r_xl_t)
        # Idempotent 2nd claim gives no extra award
        self.assertNotIn(50006, self._call(13708, {"type": 2, "id": 1}))

        # 2) Mist one-key search/sweep (16614/16615) config-driven + stamina cap + cross-day reset
        r_m1 = self._call(16614, {"times": 2})
        self.assertIn(50006, r_m1)
        r_m2 = self._call(16615, {"type": 1})
        self.assertIn(50006, r_m2)
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("mist", {}).__setitem__("power", 0))
        self.assertNotIn(50006, self._call(16615, {"type": 1}), "0 power must block mist sweep")
        # Cross-day reset restores mist power to 100
        player_state.mutate_player(self.TEMP_UID, lambda st: st.__setitem__("pve_reset_date", "2020-01-01"))
        self.assertIn(50006, self._call(16615, {"type": 1}), "Cross-day reset must restore mist power")

        # 3) Wending (15003/15005/15006/15007/15008) real squad + replay cache + guess settlement payout
        r_wd_rep = self._call(15005, {"play_id": 2})
        vid_wd = str(r_wd_rep[35005][0]["hurt_list"])
        r_wd_h1 = self._call(15006, {"hurt_id": vid_wd})
        r_wd_h2 = self._call(15006, {"hurt_id": vid_wd})
        self.assertEqual(r_wd_h1[35006][0]["hurt"], r_wd_h2[35006][0]["hurt"], "Cached wending replay must be deterministic")
        r_wd_th = self._call(15008, {"player_id": "100001", "num": 50})
        self.assertEqual(r_wd_th[35008][0]["success"], 1)
        self.assertIn(50006, r_wd_th, "Winning wending guess must settle and grant payout")
        r_wd_g = self._call(15007, {})
        self.assertEqual(r_wd_g[35007][0]["is_get"], 1)

        # 4) Champion bet (13511) settles payout & blocks 0-silver
        r_ch = self._call(13511, {"player_id": "100001", "num": 50})
        self.assertEqual(r_ch[33511][0]["success"], 1)
        self.assertIn(50006, r_ch)

        # 5) Zhulu (16500/16501/16505) real squad + cumulative damage reflected in 16500/16501
        r_zl_f = self._call(16501, {"msg": 2})
        self.assertIn(50001, r_zl_f)
        self.assertIn(50006, r_zl_f)
        hurt_after = int(r_zl_f[36501][0]["hurt1"])
        self.assertGreaterEqual(hurt_after, 50000)
        r_zl_i = self._call(16500, {})
        self.assertGreaterEqual(int(r_zl_i[36500][0]["num1"]), 10000)

        # 6) Contest (19701/19702/19706/19707) non-empty multi-entry ranks, bracket, and deterministic replay
        r_c1 = self._call(19701, {"type": 1})[39701][0]
        self.assertGreaterEqual(len(r_c1["team_info"]), 3)
        r_c2 = self._call(19702, {"type": 1})[39702][0]
        self.assertGreaterEqual(len(r_c2["infos"]), 2)
        r_c6 = self._call(19706, {"type": 1})[39706][0]
        self.assertGreaterEqual(len(r_c6["ranks"]), 4)
        r_cv1 = self._call(19707, {"video_id": "cv_r17b"})[50001][0]
        r_cv2 = self._call(19707, {"video_id": "cv_r17b"})[50001][0]
        self.assertEqual(r_cv1["hurt_value"], r_cv2["hurt_value"])

        # 7) KingWar (17304 cheer + guess settlement/idempotency + 17312 + 17315 replay) & KF3v3 (15112 + 15117)
        r_kw_cheer = self._call(17304, {"type": 1, "player_id": "rob1"})
        self.assertEqual(r_kw_cheer[37302][0]["success"], 1)
        self.assertIn(50006, r_kw_cheer)
        r_kw_guess = self._call(17304, {"type": 2, "player_id": "rob2"})
        self.assertEqual(r_kw_guess[37303][0]["success"], 1)
        self.assertIn(50006, r_kw_guess)
        # Duplicate guess on same player_id blocked cleanly
        r_kw_dup = self._call(17304, {"type": 2, "player_id": "rob2"})
        self.assertEqual(r_kw_dup[37303][0]["success"], 0)
        self.assertNotIn(50006, r_kw_dup)

        r_kw_v1 = self._call(17315, {"video_id": "kw_r17b", "type": 1})[50001][0]
        r_kw_v2 = self._call(17315, {"video_id": "kw_r17b", "type": 1})[50001][0]
        self.assertEqual(r_kw_v1["hurt_value"], r_kw_v2["hurt_value"])

        r_kf_c = self._call(15112, {"team_id": 2001, "is_tiao": 1})
        self.assertIn(50001, r_kf_c)
        self.assertIn(50006, r_kf_c)
        r_kf_v1 = self._call(15117, {"video_id": "kf_r17b"})[50001][0]
        r_kf_v2 = self._call(15117, {"video_id": "kf_r17b"})[50001][0]
        self.assertEqual(r_kf_v1["hurt_value"], r_kf_v2["hurt_value"])

        # 8) Bullring (17904->17911/17913), JiDao (14408), BaHuang (18204/18210)
        self._call(17904, {})
        self.assertIn(50006, self._call(17911, {"msg": 1}))
        r_br_l = self._call(17913, {"cid": "99999999", "link_cid": "12020212"})[37913][0]
        self.assertTrue(r_br_l["partner_vo"].get("infos"))
        self.assertIn(50006, self._call(14408, {"key": "1"}))
        self.assertIn(50006, self._call(18204, {"playid": "rob_b1"}))

        # 9) Node protobuf cross-decode of key upgraded B2 packets (0 errors)
        samples_b2: list[dict[str, str]] = []
        for req_id, req_body in (
            (13707, {"type": 1}),
            (15005, {"play_id": 3}),
            (16500, {}),
            (19701, {"type": 1}),
            (19706, {"type": 1}),
            (17315, {"video_id": "kw_r17b", "type": 1}),
        ):
            raw_pkts = self.dispatch[req_id](self.sess, proto_schema.encode_by_id(req_id, req_body))
            for _, pid, raw in raw_pkts:
                mname = proto_schema.get_msg_name(pid)
                if mname:
                    samples_b2.append({"name": mname, "b64": base64.b64encode(raw).decode("ascii")})
        node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', fs.readFileSync(payload.pbPath, 'utf8')))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
let n = 0;
for (const s of payload.samples) {
  Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  n++;
}
console.log('NODE_R17B_B2_OK:' + n);
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": samples_b2}),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node B2 decode failed: {proc.stderr}")
        self.assertIn(f"NODE_R17B_B2_OK:{len(samples_b2)}", proc.stdout)

    def test_04_b3_shop_bag_welfare_recruit_partner_synth_depth(self) -> None:
        """B3: Shop/bag use_type+power sync, free direct-buy welfare, recruit config pity, partner/synth guards & power=0 delta."""
        # 1) 11558 common_fight uses real partnerConfig CIDs even when given non-existent IDs
        pc = config_loader.get_table("partnerConfig")
        r_cf = self._call(11558, {"fight_ids": "10101001,99999999"})
        self.assertIn(50001, r_cf)
        enemy_infos = [p for p in r_cf[50001][0]["player_infos"] if int(p["idx"]) > 10]
        self.assertTrue(enemy_infos)
        for ei in enemy_infos:
            self.assertIn(str(ei["cid"]), pc, f"11558 leaked invalid enemy cid {ei['cid']}")

        # 2) Bag use_type=10 skin shard activation + power sync
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: player_state.add_item(st, 212000001, 20),
        )
        r_use_skin = self._call(11509, {"cid": 212000001, "count": 1, "ext": "", "value": ""})
        self.assertEqual(r_use_skin[31509][0]["success"], 1)
        st_skin = player_state.load_player(self.TEMP_UID)
        self.assertTrue(st_skin.get("partner_skins"), "use_type=10 must unlock partner skin")

        # 3) Free direct-buy welfare (11002/11010/11011/11152) 0 payment/realname blockers + idempotency + cross-day
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (st.setdefault("welfare", {}).setdefault("charge_bought", {}).pop("102", None)),
        )
        r_chg = self._call(11002, {"id": 102})  # month card free direct-buy
        self.assertEqual(r_chg[31002][0]["success"], 1)
        self.assertIn(50006, r_chg)
        st_chg = player_state.load_player(self.TEMP_UID)
        self.assertTrue((st_chg.get("welfare") or {}).get("month_cards", {}).get("9900103", {}).get("active"))

        r_tq = self._call(11011, {})
        self.assertEqual(r_tq[31011][0]["success"], 1)
        self.assertIn(50006, r_tq)
        # Idempotent 2nd daily claim blocked
        self.assertEqual(self._call(11011, {})[31011][0]["success"], 0)
        # Cross-day restores 11011 daily claim
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("welfare", {}).__setitem__("last_reset_day", "2020-01-01"))
        self.assertEqual(self._call(11011, {})[31011][0]["success"], 1)

        # 11152 reads real activityConfig when act_type exists in activityConfig & blocks duplicate
        ac = config_loader.get_table("activityConfig") or {}
        real_act_id = next((int(k) for k in ac if str(k).isdigit() and int(k) > 0), 9000002)
        r_ca1 = self._call(11152, {"type": real_act_id, "num": 1})
        self.assertEqual(r_ca1[31152][0]["success"], 1)
        self.assertIn(50006, r_ca1)
        self.assertEqual(self._call(11152, {"type": real_act_id, "num": 1})[31152][0]["success"], 0)

        # 4) Recruit 10601/10602 config-driven pity display + wishlist persistence
        r_wish = self._call(11120, {"id": 9000101, "infos": [{"key": "wish", "value": "12010205"}]})
        self.assertIn(31120, r_wish)
        r_rec_info = self._call(10601, {"act_id": 0})[30601][0]
        self.assertGreaterEqual(int(r_rec_info["need_num"]), 1)

        # 5) Partner decompose quality scaling (10291/19410) + lock guard + exact recompute_all_powers delta == 0
        def _seed_items(st: dict[str, Any]) -> None:
            st["bag"].append({"uid": "r17b_bld_free", "cid": 216000001, "count": 1, "type": 7, "quality": 5, "is_lock": 0, "cuid": ""})
            st["bag"].append({"uid": "r17b_bld_lock", "cid": 216000001, "count": 1, "type": 7, "quality": 5, "is_lock": 1, "cuid": ""})
            st["bag"].append({"uid": "r17b_st_free", "cid": 230101001, "count": 1, "type": 5, "quality": 6, "is_lock": 0, "cuid": ""})

        player_state.mutate_player(self.TEMP_UID, _seed_items)
        # Locked item cannot be decomposed
        r_lock = self._call(10291, {"equips": ["r17b_bld_lock"]})
        self.assertEqual(r_lock[50022][0]["success"], 0)
        # Free quality-5 item decomposes with quality-scaled rewards (>= 5000 silver)
        r_bld = self._call(10291, {"equips": ["r17b_bld_free"]})
        self.assertEqual(r_bld[50022][0]["success"], 1)
        self.assertIn(50006, r_bld)
        silver_aw = next((int(x["value"]) for x in r_bld[50006][0]["cid_list"] if str(x["key"]) == "200000002"), 0)
        self.assertGreaterEqual(silver_aw, 5000)

        r_st = self._call(19410, {"equips": ["r17b_st_free"]})
        self.assertEqual(r_st[50022][0]["success"], 1)
        self.assertIn(50006, r_st)

        # Verify recompute_all_powers(include_talents_poten=True) delta == 0 on disk state
        st_check = player_state.load_player(self.TEMP_UID)
        team1_before = int(((st_check.get("teams") or {}).get("1") or {}).get("combat", 0) or 0)
        team1_recomputed = player_state.recompute_all_powers(st_check, include_talents_poten=True)
        self.assertEqual(team1_before, team1_recomputed, "Team1 combat must have 0 delta vs recompute_all_powers")

        # 6) Node protobuf cross-decode of key B3 packets
        samples_b3: list[dict[str, str]] = []
        for req_id, req_body in (
            (11401, {"msg": 1, "shop_id": ""}),
            (11001, {}),
            (11005, {}),
            (10601, {"act_id": 0}),
            (10712, {"type": 1}),
            (10713, {"state": 1, "type": 0, "quality": 0}),
        ):
            raw_pkts = self.dispatch[req_id](self.sess, proto_schema.encode_by_id(req_id, req_body))
            for _, pid, raw in raw_pkts:
                mname = proto_schema.get_msg_name(pid)
                if mname:
                    samples_b3.append({"name": mname, "b64": base64.b64encode(raw).decode("ascii")})
        node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', fs.readFileSync(payload.pbPath, 'utf8')))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
let n = 0;
for (const s of payload.samples) {
  Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  n++;
}
console.log('NODE_R17B_B3_OK:' + n);
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": samples_b3}),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node B3 decode failed: {proc.stderr}")
        self.assertIn(f"NODE_R17B_B3_OK:{len(samples_b3)}", proc.stdout)

    def test_05_r17b_rework_all_8_audit_fixes(self) -> None:
        """Regression suite covering all 8 Round 17B review fixes (3 P0 + 3 P1 + 2 P2) + Node protobuf cross-decode."""
        # --- P2-1: _merge_same_wave_atk1_datas supports both 906_/907_->903_0 and 903_0->906_/907_ ---
        m_a = battle_engine._merge_same_wave_atk1_datas([
            {"idx": 1, "atk": 1, "hurt": "906_1500", "hp": 8500, "buffs": [{"id": 1, "state": 1}]},
            {"idx": 1, "atk": 1, "hurt": "903_0", "hp": 8500, "buffs": [{"id": 2, "state": 1}]},
        ])
        self.assertEqual(len(m_a), 1)
        self.assertEqual(m_a[0]["hurt"], "906_1500")
        self.assertEqual(len(m_a[0]["buffs"]), 2)
        m_b = battle_engine._merge_same_wave_atk1_datas([
            {"idx": 2, "atk": 1, "hurt": "903_0", "hp": 7000, "buffs": [{"id": 3, "state": 1}]},
            {"idx": 2, "atk": 1, "hurt": "907_2000", "hp": 9000, "buffs": [{"id": 4, "state": 1}]},
        ])
        self.assertEqual(len(m_b), 1)
        self.assertEqual(m_b[0]["hurt"], "907_2000")
        self.assertEqual(m_b[0]["hp"], 9000)

        # --- P0-1 & P2-2: 15007 readonly 0-write, 15008/13511 participant validation + daily cap + cross-day ---
        r_wd_init = self._call(15007, {})[35007][0]
        m0 = r_wd_init["match"]
        lp_parts = m0["left_player"].split("_")
        rp_parts = m0["right_player"].split("_")
        self.assertEqual(len(lp_parts), 10)
        self.assertEqual(len(rp_parts), 10)
        left_pid, right_pid = lp_parts[0], rp_parts[0]
        self.assertNotEqual(right_pid, "rob")
        self.assertTrue(right_pid.startswith("rob"))
        self.assertGreaterEqual(int(rp_parts[6]), 60000000)

        # P2-2: subsequent 15007 on already-initialized save triggers 0 save_player calls
        orig_save = player_state.save_player
        save_calls = [0]

        def _counting_save(*args: Any, **kwargs: Any) -> Any:
            save_calls[0] += 1
            return orig_save(*args, **kwargs)

        player_state.save_player = _counting_save  # type: ignore[assignment]
        try:
            self._call(15007, {})
            self.assertEqual(save_calls[0], 0, "15007 must not write disk when wending.matches already initialized")
        finally:
            player_state.save_player = orig_save  # type: ignore[assignment]

        # P0-1 (15008): fabricated player_id rejected with 0 silver delta
        silver_pre = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002))
        r_bad_wd = self._call(15008, {"player_id": "fake_pid_999", "num": 50})
        self.assertEqual(r_bad_wd[35008][0]["success"], 0)
        self.assertNotIn(50006, r_bad_wd)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), silver_pre)

        # P0-1 (15008): valid right-side bet succeeds with xuanid == 2 (not truncated to 1)
        r_ok_right = self._call(15008, {"player_id": right_pid, "num": 50})
        self.assertEqual(r_ok_right[35008][0]["success"], 1)
        r_wd_after = self._call(15007, {})[35007][0]
        self.assertEqual(r_wd_after["xuanid"], 2)

        # P0-1 (15008): 2nd bet same day rejected (no infinite money loop)
        silver_after_1 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002))
        r_dup_wd = self._call(15008, {"player_id": left_pid, "num": 50})
        self.assertEqual(r_dup_wd[35008][0]["success"], 0)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), silver_after_1)

        # Cross-day restores 15008
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("wending", {}).__setitem__("guess_date", "2020-01-01"))
        r_next_day_wd = self._call(15008, {"player_id": left_pid, "num": 50})
        self.assertEqual(r_next_day_wd[35008][0]["success"], 1)
        self.assertEqual(self._call(15008, {"player_id": left_pid, "num": 50})[35008][0]["success"], 0)

        # P0-1 (13511): fabricated contestant rejected, valid bet once/day, cross-day restores
        silver_ch = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002))
        r_bad_ch = self._call(13511, {"player_id": "fake_champ_999", "num": 50})
        self.assertEqual(r_bad_ch[33511][0]["success"], 0)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), silver_ch)
        self.assertEqual(self._call(13511, {"player_id": left_pid, "num": 50})[33511][0]["success"], 1)
        self.assertEqual(self._call(13511, {"player_id": left_pid, "num": 50})[33511][0]["success"], 0)
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("champion", {}).__setitem__("bet_date", "2020-01-01"))
        self.assertEqual(self._call(13511, {"player_id": "rob1", "num": 50})[33511][0]["success"], 1)

        # --- P0-2: Real save clone item_201000002 rejected by 10291/19410/10259 with 0 balance change ---
        real_save_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "save_shjtest.json")
        clone_uid = "r17b_p02_realclone"
        clone_path = player_state._save_path(clone_uid)
        try:
            with open(real_save_path, "r", encoding="utf-8") as rf:
                real_data = json.load(rf)
            with open(clone_path, "w", encoding="utf-8") as wf:
                json.dump(real_data, wf, ensure_ascii=False)
            clone_sess = type(self.sess)(clone_uid)
            st_c0 = player_state.load_player(clone_uid)
            cnt_201_0 = sum(int(it.get("count", 0)) for it in st_c0["bag"] if str(it.get("uid")) == "item_201000002")
            sil_c0 = int(player_state.get_currency(st_c0, 200000002))
            self.assertGreater(cnt_201_0, 0, "Real save must contain item_201000002")
            for mid, req_p in (
                (10291, {"equips": ["item_201000002"]}),
                (19410, {"equips": ["item_201000002"]}),
                (10259, {"uid": ["item_201000002"]}),
            ):
                raw_out = self.dispatch[mid](clone_sess, proto_schema.encode_by_id(mid, req_p))
                dec_50022 = [proto_schema.decode_by_id(50022, b) for _, pid, b in raw_out if pid == 50022]
                self.assertEqual(dec_50022[0]["success"], 0, f"msg {mid} must reject type=1 item_201000002")
            st_c1 = player_state.load_player(clone_uid)
            cnt_201_1 = sum(int(it.get("count", 0)) for it in st_c1["bag"] if str(it.get("uid")) == "item_201000002")
            self.assertEqual(cnt_201_1, cnt_201_0)
            self.assertEqual(int(player_state.get_currency(st_c1, 200000002)), sil_c0)
        finally:
            if os.path.exists(clone_path):
                os.remove(clone_path)

        # --- P0-3: 10713 multi-quality string "2#3" and type=1..4 ---
        def _seed_cars(st: dict[str, Any]) -> None:
            st["currencies"]["200000002"] = max(int(st["currencies"].get("200000002", 0)), 5000000)
            for _ in range(3):
                player_state.add_item(st, 210012201, count=1, item_type=3)
                player_state.add_item(st, 210013301, count=1, item_type=3)

        player_state.mutate_player(self.TEMP_UID, _seed_cars)
        for req_t in (1, 2, 3, 4):
            r_ak1 = self._call(10713, {"state": 1, "type": req_t, "quality": "2#3"})[30713][0]
            self.assertEqual(r_ak1["state"], 1)
            self.assertGreaterEqual(len(r_ak1["equips"]), 6, f"10713 type={req_t} quality=2#3 must not be empty")
        r_ak2 = self._call(10713, {"state": 2, "type": 2, "quality": "2#3"})[30713][0]
        self.assertEqual(r_ak2["state"], 2)
        self.assertGreaterEqual(len(r_ak2["equips"]), 2)

        # --- P1-1: 11509 appearance cards pre-check, idempotency, settings.unlocked_*, power boost ---
        def _seed_app(st: dict[str, Any]) -> None:
            player_state.add_item(st, 201500001, count=2)
            player_state.add_item(st, 212000001, count=40)
            player_state.add_item(st, 201920001, count=2)
            player_state.add_item(st, 201900001, count=2)
            player_state.recompute_all_powers(st)

        st_app0 = player_state.mutate_player(self.TEMP_UID, _seed_app)
        pwr0 = sum(int(p["power"]) for p in st_app0["partners"])
        # 201500001 (use_type=10, sue_value=None) rejected with 0 consumption
        r_u0 = self._call(11509, {"cid": 201500001, "count": 1})[31509][0]
        self.assertEqual(r_u0["success"], 0)
        self.assertEqual(r_u0["left_count"], 2)
        # 212000001 forces times=1 (consumes 20 -> 20 left), duplicate rejected with 0 consumption
        r_u1 = self._call(11509, {"cid": 212000001, "count": 2})[31509][0]
        self.assertEqual(r_u1["success"], 1)
        self.assertEqual(r_u1["left_count"], 20)
        r_u1_dup = self._call(11509, {"cid": 212000001, "count": 1})[31509][0]
        self.assertEqual(r_u1_dup["success"], 0)
        self.assertEqual(r_u1_dup["left_count"], 20)
        # Title card 201920001 -> settings.unlocked_titles + immediate power boost + duplicate blocked
        r_ut = self._call(11509, {"cid": 201920001, "count": 2})[31509][0]
        self.assertEqual(r_ut["success"], 1)
        self.assertEqual(r_ut["left_count"], 1)
        st_ut = player_state.load_player(self.TEMP_UID)
        self.assertIn(60300001, st_ut["settings"]["unlocked_titles"])
        self.assertNotIn("titles", st_ut["role"])
        pwr1 = sum(int(p["power"]) for p in st_ut["partners"])
        self.assertGreater(pwr1, pwr0, "Unlocking title 60300001 must immediately increase combat power")
        r_ut_dup = self._call(11509, {"cid": 201920001, "count": 1})[31509][0]
        self.assertEqual(r_ut_dup["success"], 0)
        self.assertEqual(r_ut_dup["left_count"], 1)
        # HeadFrame card 201900001 -> settings.unlocked_frames + duplicate blocked
        r_uf = self._call(11509, {"cid": 201900001, "count": 1})[31509][0]
        self.assertEqual(r_uf["success"], 1)
        self.assertEqual(r_uf["left_count"], 1)
        self.assertIn(60100002, player_state.load_player(self.TEMP_UID)["settings"]["unlocked_frames"])
        self.assertEqual(self._call(11509, {"cid": 201900001, "count": 1})[31509][0]["success"], 0)

        # --- P1-2: 17304 KingWar fabricated ID + cap + invalid act_type; 13707 XL Trial no-fight chest + no 3->2 rollback ---
        r_kw_fake = self._call(17304, {"type": 2, "player_id": "fake_kw_999"})
        self.assertEqual(r_kw_fake[37303][0]["success"], 0)
        self.assertNotIn(50006, r_kw_fake)
        r_kw_badt = self._call(17304, {"type": 99, "player_id": "rob1"})
        self.assertEqual(r_kw_badt[37303][0]["success"], 0)
        self.assertNotIn(50006, r_kw_badt)
        for pid_ok in ("rob1", "rob2", "rob3"):
            self.assertEqual(self._call(17304, {"type": 2, "player_id": pid_ok})[37303][0]["success"], 1)
        self.assertEqual(self._call(17304, {"type": 2, "player_id": "rob4"})[37303][0]["success"], 0, "17304 daily cap=3")
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("king_war", {}).__setitem__("action_date", "2020-01-01"))
        self.assertEqual(self._call(17304, {"type": 2, "player_id": "rob4"})[37303][0]["success"], 1)

        # 13707: fresh 1#1_2#0_3#0 cannot claim chest without fighting
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("team_fb", {}).setdefault("trials", {}).__setitem__("xl_pass", "1#1_2#0_3#0"),
        )
        r_xl_nofight = self._call(13707, {"type": 2})
        self.assertNotIn(50006, r_xl_nofight)
        self.assertEqual(r_xl_nofight[33707][0]["pass"], "1#1_2#0_3#0")
        # Clear & claim all 3 stages -> 1#3_2#3_3#3, then type=1 must NOT rollback 3->2 or fight
        for _ in range(3):
            self.assertIn(50001, self._call(13707, {"type": 1}))
            self.assertIn(50006, self._call(13707, {"type": 2}))
        self.assertEqual(self._call(13707, {"type": 0})[33707][0]["pass"], "1#3_2#3_3#3")
        r_xl_done = self._call(13707, {"type": 1})
        self.assertNotIn(50001, r_xl_done)
        self.assertNotIn(50006, r_xl_done)
        self.assertEqual(r_xl_done[33707][0]["pass"], "1#3_2#3_3#3")
        # Cross-day reset restores 1#1_2#0_3#0
        player_state.mutate_player(self.TEMP_UID, lambda st: st.__setitem__("pve_reset_date", "2020-01-01"))
        self.assertEqual(self._call(13707, {"type": 0})[33707][0]["pass"], "1#1_2#0_3#0")

        # --- P1-3: Strict segment counts & slot value types across 39702, 35002, 35005, 35007, 35011, 36500 ---
        r_39702 = self._call(19702, {"type": 1})[39702][0]
        for row in r_39702["infos"]:
            for side in ("left_info", "right_info"):
                segs = row[side].split("_")
                self.assertEqual(len(segs), 6, f"39702 {side} must have 6 segments: {row[side]}")
                self.assertNotIn(segs[0], ("", "rob"))
                self.assertNotIn(segs[1], ("", "0", "1", "rob"))
                self.assertGreaterEqual(int(segs[2]), 60000000)
                self.assertGreaterEqual(int(segs[3]), 60100000)
                self.assertIn(segs[4], ("1", "2", "3"))

        r_35002 = self._call(15002, {"group": 1})[35002][0]
        for info in r_35002["infos"]:
            segs = info["value"].split("_")
            self.assertEqual(len(segs), 5, f"35002 entry must have 5 segments: {info['value']}")
            self.assertNotEqual(segs[0], "rob")
            self.assertNotIn(segs[2], ("", "0", "1"))

        r_35005 = self._call(15005, {"play_id": 1})[35005][0]
        for fld in ("left_msg", "right_msg"):
            segs = r_35005[fld].split("_")
            self.assertEqual(len(segs), 10, f"35005 {fld} must have 10 segments: {r_35005[fld]}")
            self.assertNotEqual(segs[0], "rob")
            self.assertGreaterEqual(int(segs[6]), 60000000)
            self.assertEqual(segs[7], "60100001")

        r_35011 = self._call(15011, {})[35011][0]
        self.assertGreater(len(r_35011["infos"]), 0)
        for gi in r_35011["infos"]:
            for fld in ("leftmes", "rigthmes"):
                segs = gi[fld].split("_")
                self.assertEqual(len(segs), 7, f"35011 {fld} must have 7 segments: {gi[fld]}")
                self.assertNotEqual(segs[0], "rob")
                self.assertNotIn(segs[3], ("", "0", "1", "rob"))
                self.assertGreater(int(segs[4]), 0)
                self.assertGreaterEqual(int(segs[5]), 60000000)
                self.assertEqual(segs[6], "60100001")

        r_36500 = self._call(16500, {})[36500][0]
        for entry in r_36500["show_list"]:
            segs = entry["value"].split("_")
            self.assertEqual(len(segs), 2, f"36500 show_list must have 2 segments: {entry['value']}")
            self.assertFalse(segs[0].isdigit(), f"36500 show_list[0] must be role name, got {segs[0]}")
            self.assertNotEqual(segs[0], "rob")
            self.assertGreater(int(segs[1]), 0)

        # --- Node protobuf.min_395f6631.js cross-decode for all fixed rework packets ---
        samples_rw: list[dict[str, str]] = []
        for req_id, req_body in (
            (10713, {"state": 1, "type": 2, "quality": "2#3"}),
            (11509, {"cid": 201500001, "count": 1}),
            (13707, {"type": 0}),
            (15002, {"group": 1}),
            (15005, {"play_id": 1}),
            (15007, {}),
            (15011, {}),
            (16500, {}),
            (17304, {"type": 2, "player_id": "fake_kw_999"}),
            (19702, {"type": 1}),
        ):
            raw_pkts = self.dispatch[req_id](self.sess, proto_schema.encode_by_id(req_id, req_body))
            for _, pid, raw in raw_pkts:
                mname = proto_schema.get_msg_name(pid)
                if mname:
                    samples_rw.append({"name": mname, "b64": base64.b64encode(raw).decode("ascii")})
        node_script_rw = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', fs.readFileSync(payload.pbPath, 'utf8')))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
let n = 0;
for (const s of payload.samples) {
  Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  n++;
}
console.log('NODE_R17B_RW_OK:' + n);
"""
        proc_rw = subprocess.run(
            ["node", "-e", node_script_rw],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": samples_rw}),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc_rw.returncode, 0, f"Node rework decode failed: {proc_rw.stderr}")
        self.assertIn(f"NODE_R17B_RW_OK:{len(samples_rw)}", proc_rw.stdout)


class TestR18TrackBDepthPhase3(TrackBTestBase):
    """Round 18 Track B depth phase 3: B0 handoff, B1 battle depth, B2 PVE/PVP, B3 cultivation/economy."""

    TEMP_UID = "r18b_unit_phase3"

    def test_01_b0_guild_shop_active_task3_and_chijin_recruit_points(self) -> None:
        """R18 B0: Guild shop 1033 increments guild.active_tasks['3'] (cap 2, +5 active each) & chijin recruit syncs points for 9011001."""
        from handlers import world_init_handlers

        # --- B0-1: Guild shop (1033) purchase links to guildConfig.active.task["3"] ---
        shop_cfg = config_loader.get_table("shopConfig") or {}
        g_entries = [k for k, v in shop_cfg.items() if isinstance(v, dict) and str(v.get("shop_id")) == "1033"]
        self.assertGreaterEqual(len(g_entries), 3, "Need at least 3 guild shop 1033 entries")
        non_guild_entry = next(
            k
            for k, v in shop_cfg.items()
            if isinstance(v, dict)
            and str(v.get("shop_id")) not in ("1033", "")
            and int(v.get("vip_limit", 0) or 0) == 0
            and isinstance(v.get("cost"), list)
            and len(v["cost"]) >= 2
            and int(v["cost"][0]) in (200000002, 200000003)
        )

        # Case A: Player WITH guild — 1st & 2nd buys bump task 3 (0->1->2) and +5 active each; 3rd buy capped at 2 (+0)
        def _prep_guild_shop(st: dict[str, Any]) -> None:
            st["guild"] = {"id": 1001, "name": "测试宗族", "level": 3, "active": 20, "active_day": 0, "active_week": 0}
            st.setdefault("shop", {})["bought"] = {}
            st.setdefault("currencies", {})["200000007"] = 100000
            st["currencies"]["200000003"] = 100000
            st["currencies"]["200000002"] = 10000000

        player_state.mutate_player(self.TEMP_UID, _prep_guild_shop)

        r_ng = self._call(11402, {"id": int(non_guild_entry), "num": 1, "type": 1})
        self.assertEqual(r_ng[31402][0]["success"], 1)
        st_ng = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int((st_ng["guild"].get("active_tasks") or {}).get("3", 0) or 0), 0, "Non-guild shop must not bump task 3")
        self.assertEqual(int(st_ng["guild"]["active"]), 20)

        r_g1 = self._call(11402, {"id": int(g_entries[0]), "num": 1, "type": 1})
        self.assertEqual(r_g1[31402][0]["success"], 1)
        st_g1 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_g1["guild"]["active_tasks"]["3"]), 1)
        self.assertEqual(int(st_g1["guild"]["active"]), 25)
        self.assertEqual(int(st_g1["guild"]["active_day"]), 5)

        r_g2 = self._call(11402, {"id": int(g_entries[1]), "num": 1, "type": 1})
        self.assertEqual(r_g2[31402][0]["success"], 1)
        st_g2 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_g2["guild"]["active_tasks"]["3"]), 2)
        self.assertEqual(int(st_g2["guild"]["active"]), 30)

        # 3rd guild shop buy must succeed for item purchase, but NOT exceed task 3 daily cap 2 or grant extra active
        r_g3 = self._call(11402, {"id": int(g_entries[2]), "num": 1, "type": 1})
        self.assertEqual(r_g3[31402][0]["success"], 1)
        st_g3 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_g3["guild"]["active_tasks"]["3"]), 2)
        self.assertEqual(int(st_g3["guild"]["active"]), 30)

        # Cross-day reset clears active_tasks["3"] so next day's purchase grants +5 again
        def _roll_day(st: dict[str, Any]) -> None:
            st["guild"]["daily_reset_day"] = "2020-01-01"
            st["shop"]["bought"] = {}

        player_state.mutate_player(self.TEMP_UID, _roll_day)
        r_g4 = self._call(11402, {"id": int(g_entries[0]), "num": 1, "type": 1})
        self.assertEqual(r_g4[31402][0]["success"], 1)
        st_g4 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_g4["guild"]["active_tasks"]["3"]), 1)
        self.assertEqual(int(st_g4["guild"]["active"]), 35)

        # Case B: Insufficient guild currency -> buy fails, active_tasks unchanged
        def _zero_guild_coin(st: dict[str, Any]) -> None:
            st["currencies"]["200000007"] = 0
            st["shop"]["bought"] = {}

        player_state.mutate_player(self.TEMP_UID, _zero_guild_coin)
        r_fail = self._call(11402, {"id": int(g_entries[0]), "num": 1, "type": 1})
        self.assertEqual(r_fail[31402][0]["success"], 0)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["guild"]["active"]), 35)

        # Case C: Player WITHOUT guild -> buy succeeds cleanly without crashing or creating guild
        def _clear_guild(st: dict[str, Any]) -> None:
            st.pop("guild", None)
            st["currencies"]["200000007"] = 50000
            st["shop"]["bought"] = {}

        player_state.mutate_player(self.TEMP_UID, _clear_guild)
        r_nog = self._call(11402, {"id": int(g_entries[0]), "num": 1, "type": 1})
        self.assertEqual(r_nog[31402][0]["success"], 1)
        st_nog = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int((st_nog.get("guild") or {}).get("id", 0) or 0), 0)
        self.assertEqual(int((st_nog.get("guild") or {}).get("active", 0) or 0), 0)
        self.assertEqual(int(((st_nog.get("guild") or {}).get("active_tasks") or {}).get("3", 0) or 0), 0)

        # --- B0-2: Chijin recruit (10602) points sync & 9011001 alignment ---
        import time as _time

        def _prep_recruit(st: dict[str, Any]) -> None:
            st["recruit"] = {"points": None, "total_pulls": 0, "pity_5": 0, "pity_4": 0, "free_ts": {"1": int(_time.time()) + 3600}}
            st.setdefault("tasks", {}).setdefault("daily_progress", {})["recruit"] = 0
            st["tasks"].setdefault("act_claimed", {}).pop("9011001", None)
            st["tasks"].setdefault("theme_recruit", {}).pop("9010101", None)
            st["bag"] = [it for it in st.get("bag", []) if int(it.get("cid", 0)) != 203000002]
            st["currencies"]["200000003"] = 0

        player_state.mutate_player(self.TEMP_UID, _prep_recruit)
        # Negative: insufficient cost fails and keeps points at 0 & 9011001 label 1 state=0
        r_rec_fail = self._call(10602, {"type": 1, "num": 1, "check": 0})[30602][0]
        self.assertEqual(r_rec_fail["result_list"], [])
        self.assertEqual(int(r_rec_fail["point"]), 0)
        infos_before = world_init_handlers.build_limited_activity_infos(player_state.load_player(self.TEMP_UID), 9011001)
        self.assertTrue(infos_before and infos_before[0]["value"].startswith("1#0#0_"))

        # Positive: 1 chijin egg pull adds 20 recruit points and unlocks 9011001 tier 1 (need 15)
        player_state.mutate_player(self.TEMP_UID, lambda st: player_state.add_item(st, 203000002, count=15))
        r_rec1 = self._call(10602, {"type": 1, "num": 1, "check": 0})[30602][0]
        self.assertEqual(len(r_rec1["result_list"]), 1)
        self.assertEqual(int(r_rec1["point"]), 20)
        st_rec1 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_rec1["recruit"]["points"]), 20)
        self.assertEqual(int(st_rec1["recruit"]["chijin_pulls"]), 1)
        infos_after1 = world_init_handlers.build_limited_activity_infos(st_rec1, 9011001)
        self.assertTrue(infos_after1 and infos_after1[0]["value"].startswith("1#1#20_"))

        # Positive: theme UP pool (9012111) 10-pull adds 200 points (20 -> 220)
        r_rec10 = self._call(10602, {"type": 9012111, "num": 10, "check": 0})[30602][0]
        self.assertEqual(len(r_rec10["result_list"]), 10)
        self.assertEqual(int(r_rec10["point"]), 220)
        st_rec10 = player_state.load_player(self.TEMP_UID)
        self.assertEqual(int(st_rec10["recruit"]["points"]), 220)
        self.assertEqual(int(st_rec10["recruit"]["chijin_pulls"]), 11)
        # Pool 4 points summon must NOT add points (consumes 1000 when available, fails when < 1000)
        r_p4_fail = self._call(10602, {"type": 4, "num": 1})[30602][0]
        self.assertEqual(r_p4_fail["result_list"], [])
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["recruit"]["points"]), 220)

    def test_02_b1_formation_targeting_and_high_tier_passives(self) -> None:
        """R18 B1: Formation panel bonuses, precise grid targeting, full heal-block vs anti-heal, death-lock cap, reflect/rage, ally-death revenge, kill-rage/chase cap + Node protobuf decode."""
        buff_cfg = config_loader.get_table("buffConfig")
        formation_cfg = config_loader.get_table("formationConfig")
        priority_map = (config_loader.get_table("fightCurrencyConfig") or {}).get("targe_tpriority") or {}
        coeffs = battle_engine.get_coefficients()
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        skin_cfg = config_loader.get_table("partnerSkinConfig")

        # 1) FormationConfig combat panel bonuses visibly differentiate formations (e.g. form 3 九曲 DEF vs form 4 诛仙 ATK vs form 5 神煞 SPD)
        st_f3 = copy.deepcopy(player_state.load_player(self.TEMP_UID))
        st_f4 = copy.deepcopy(st_f3)
        st_f5 = copy.deepcopy(st_f3)
        st_f3["teams"]["1"]["form_id"] = 3
        st_f4["teams"]["1"]["form_id"] = 4
        st_f5["teams"]["1"]["form_id"] = 5
        u_f3 = battle_engine._build_player_units(st_f3, skin_cfg, team_id=1)
        u_f4 = battle_engine._build_player_units(st_f4, skin_cfg, team_id=1)
        u_f5 = battle_engine._build_player_units(st_f5, skin_cfg, team_id=1)
        self.assertGreater(sum(u.defense for u in u_f3), sum(u.defense for u in u_f4))
        self.assertGreater(sum(u.atk for u in u_f4), sum(u.atk for u in u_f3))
        self.assertGreater(sum(u.speed for u in u_f5), sum(u.speed for u in u_f3))
        self.assertEqual(u_f4[0].formation_id, 4)

        # 2) Precise formation-position targeting: front_row / back_row / same-column line / lowest_hp / highest_atk + clause separation
        t_mode_sep, t_max_sep, a_mode_sep, _ = battle_engine._refine_skill_targeting(
            "对前方单体敌人造成177%伤害，为攻击最高的队友附加一个相当于自身攻击力80%的【护盾】", "highest_atk", 1
        )
        self.assertEqual((t_mode_sep, t_max_sep), ("single", 1), "Ally buff clause must not hijack enemy targeting")
        self.assertEqual(a_mode_sep, "highest_atk")

        def _mk(idx: int, side: int, hp: int = 50000, max_hp: int | None = None, atk: int = 8000, defense: int = 500, spd: int = 150, **kw: Any):
            mhp = max_hp if max_hp is not None else hp
            return battle_engine.CombatUnit(
                idx=idx, side=side, uid=f"r18_{idx}", cid=12010212, name=f"U{idx}", camp=1, orienta=kw.pop("orienta", 1),
                level=80, star=8, carry="1020501", max_hp=mhp, hp=hp, atk=atk, defense=defense, speed=spd,
                power=50000, atk_id=300101101, active_skills=kw.pop("active_skills", []),
                rates={"2301": 0.0, "2302": 0.0, "2303": 1.0, "2304": 0.0, "2305": 0.0, "2306": 0.0, "2307": 0.0, "2308": 0.0},
                **kw,
            )

        actor_col2 = _mk(2, 0)  # column 1 (slots 2/5/8 -> enemy col 12/15/18)
        e_f1 = _mk(11, 1, hp=40000, max_hp=50000, atk=12000)  # front col 0, highest atk
        e_f2 = _mk(12, 1, hp=45000, max_hp=50000, atk=6000)   # front col 1
        e_m2 = _mk(15, 1, hp=10000, max_hp=50000, atk=5000)   # mid col 1, lowest hp
        e_b2 = _mk(18, 1, hp=50000, max_hp=50000, atk=7000)   # back col 1
        e_b3 = _mk(19, 1, hp=48000, max_hp=50000, atk=9000)   # back col 2
        grid_enemies = [e_f1, e_f2, e_m2, e_b2, e_b3]
        rng_t = random.Random(7)
        self.assertEqual([u.idx for u in battle_engine._select_targets(actor_col2, grid_enemies, priority_map, "front_row", 3, rng_t)], [12, 11])
        self.assertEqual([u.idx for u in battle_engine._select_targets(actor_col2, grid_enemies, priority_map, "back_row", 3, rng_t)], [18, 19])
        self.assertEqual([u.idx for u in battle_engine._select_targets(actor_col2, grid_enemies, priority_map, "line", 3, rng_t)], [12, 15, 18])
        self.assertEqual([u.idx for u in battle_engine._select_targets(actor_col2, grid_enemies, priority_map, "lowest_hp", 1, rng_t)], [15])
        self.assertEqual([u.idx for u in battle_engine._select_targets(actor_col2, grid_enemies, priority_map, "highest_atk", 1, rng_t)], [11])
        # Actor in column 0 (slot 1) targeting line hits 11 first (actor's own column), NOT 12
        actor_col1 = _mk(1, 0)
        self.assertEqual([u.idx for u in battle_engine._select_targets(actor_col1, grid_enemies, priority_map, "line", 3, rng_t)], [11])

        # 3) Full 禁疗 (0.0 heal) vs partial 减疗 (0.10..0.90) + 禁止复活 blocks revive
        parsed_block = battle_engine._parse_skill_statuses("对单体造成178%伤害，100%概率附加【禁疗】效果，持续2回合")
        self.assertTrue(any(e["kind"] == "anti_heal" and e.get("full_block") for e in parsed_block))
        u_blk = _mk(2, 0, hp=10000, max_hp=50000, lifesteal_pct=0.5, orienta=4)
        battle_engine._attach_status(
            u_blk, kind="anti_heal", category="stat", buff_id=buff_ids["heal_block"],
            rounds=2, pct=1.0, atk_snapshot=5000, source_unit=e_f1, buff_cfg=buff_cfg, full_block=True,
        )
        self.assertEqual(battle_engine._compute_heal_multiplier(u_blk), 0.0)
        # Under full 禁疗, HoT regen, lifesteal, and active heal restore 0 HP
        u_blk_foe = _mk(12, 1, hp=500000, atk=100, spd=50)
        battle_engine._attach_status(
            u_blk, kind="regen", category="hot", buff_id=buff_ids["regen"],
            rounds=1, pct=0.50, atk_snapshot=8000, source_unit=u_blk, buff_cfg=buff_cfg,
        )
        fight_blk = battle_engine._simulate_battle(
            [u_blk], [u_blk_foe], battle_id=98101, lname="L", rname="R", awards=[], rng=random.Random(2),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs, guarantee_win=False, max_bouts=1,
        )
        self.assertEqual(u_blk.heal_done, 0, "Full 禁疗 must block all healing (HoT/lifesteal/active heal)")

        # 禁止复活 blocks passive revive
        u_nrv = _mk(2, 0, hp=100, max_hp=50000, revive_pct=0.40)
        battle_engine._attach_status(
            u_nrv, kind="no_revive", category="stat", buff_id=buff_ids["no_revive"],
            rounds=3, pct=1.0, atk_snapshot=5000, source_unit=e_f1, buff_cfg=buff_cfg,
        )
        u_nrv.hp = 0
        self.assertEqual(battle_engine._try_trigger_revive(u_nrv, buff_ids), 0, "禁止复活 must block passive revive")

        # 4) 濒死锁血免死 (death_lock): survives lethal hit at 1 HP once, dies on next lethal hit (no infinite loop)
        u_dl = _mk(2, 0, hp=5000, max_hp=50000, death_lock_max=1)
        hp_d1, _ = battle_engine._apply_damage_with_shield(u_dl, 99999)
        self.assertEqual(u_dl.hp, 1, "1st lethal hit must lock HP at 1")
        self.assertEqual(hp_d1, 4999)
        self.assertEqual(u_dl.death_lock_used, 1)
        hp_d2, _ = battle_engine._apply_damage_with_shield(u_dl, 99999)
        self.assertEqual(u_dl.hp, 0, "2nd lethal hit after cap reached must kill cleanly")
        self.assertGreaterEqual(hp_d2, 1)

        # 5) Invincible 0 HP & 0 shield loss vs reflect_shield + on-hit rage + rage burst + ally-death revenge + kill-rage & chase cap
        u_inv = _mk(2, 0, hp=50000, atk=10000, spd=200)
        battle_engine._grant_shield(u_inv, shield_amt=10000, buff_id=buff_ids["shield"], rounds=2, caster=u_inv)
        battle_engine._attach_status(
            u_inv, kind="invincible", category="stat", buff_id=buff_ids["invincible"],
            rounds=2, pct=1.0, atk_snapshot=10000, source_unit=u_inv, buff_cfg=buff_cfg,
        )
        e_ref = _mk(12, 1, hp=200000, atk=5000, spd=100)
        battle_engine._attach_status(
            e_ref, kind="reflect_shield", category="stat", buff_id=buff_ids["reflect_shield"],
            rounds=2, pct=0.35, atk_snapshot=5000, source_unit=e_ref, buff_cfg=buff_cfg,
        )
        fight_inv = battle_engine._simulate_battle(
            [u_inv], [e_ref], battle_id=98102, lname="L", rname="R", awards=[], rng=random.Random(3),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs, guarantee_win=False, max_bouts=1,
        )
        self.assertEqual(u_inv.hp, 50000, "Invincible attacker must take 0 reflect HP dmg")
        self.assertEqual(u_inv.shield_hp, 10000, "Invincible attacker must take 0 reflect shield dmg")
        self.assertGreater(e_ref.rage, 0, "Hit defender must gain on-hit rage")

        # Ally-death revenge + kill-rage + kill-chase cap (max 2 chases even against 4 weak enemies)
        revenge_effs = battle_engine._parse_ally_death_effects("友方阵亡时，提升自身15%攻击力与10%暴击率，持续3回合，最多可叠加4层")
        self.assertTrue(any(e["kind"] == "atk_up" for e in revenge_effs))
        p_killer = _mk(2, 0, hp=100000, atk=50000, spd=250, kill_chase=True, kill_chase_max=2)
        p_bait = _mk(4, 0, hp=10, max_hp=50000, atk=100, spd=50)
        p_revenger = _mk(7, 0, hp=100000, atk=10000, spd=80, ally_death_effects=revenge_effs)
        e_kill1 = _mk(12, 1, hp=100, max_hp=10000, atk=50000, spd=200)
        e_kill2 = _mk(14, 1, hp=100, max_hp=10000, atk=100, spd=60)
        e_kill3 = _mk(16, 1, hp=100, max_hp=10000, atk=100, spd=55)
        e_kill4 = _mk(17, 1, hp=100, max_hp=10000, atk=100, spd=50)
        fight_rev = battle_engine._simulate_battle(
            [p_killer, p_bait, p_revenger], [e_kill1, e_kill2, e_kill3, e_kill4],
            battle_id=98103, lname="L", rname="R", awards=[], rng=random.Random(4),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs, guarantee_win=False, max_bouts=1,
        )
        # In bout 1: p_killer kills e_kill1 + up to 2 chases (e_kill2, e_kill3) -> e_kill4 survives bout 1 (cap=2 enforced!)
        self.assertEqual(p_killer.chase_count_in_bout, 2, "Chain kill chase must cap at kill_chase_max=2")
        self.assertGreater(p_killer.rage, 0, "Kills must accumulate kill rage")
        # Also verify ally-death revenge triggers when p_bait dies
        p_bait2 = _mk(4, 0, hp=10, max_hp=50000, atk=100, spd=50)
        p_rev2 = _mk(7, 0, hp=100000, atk=10000, spd=40, ally_death_effects=revenge_effs)
        e_fast = _mk(12, 1, hp=200000, atk=50000, spd=300)
        fight_rev2 = battle_engine._simulate_battle(
            [p_bait2, p_rev2], [e_fast],
            battle_id=98104, lname="L", rname="R", awards=[], rng=random.Random(5),
            buff_cfg=buff_cfg, priority_map=priority_map, coeffs=coeffs, guarantee_win=False, max_bouts=1,
        )
        self.assertEqual(p_bait2.hp, 0)
        self.assertTrue(any(st["kind"] == "atk_up" for st in p_rev2.statuses), "Surviving ally must gain revenge atk_up on teammate death")
        self.assertGreater(p_rev2.rage, 0, "Surviving ally must gain revenge rage on teammate death")

        # 6) Strict battle invariants (ext==[], no negative HP, no NaN, same-wave atk==1 dedup) + Node protobuf.min_395f6631.js decode
        pb_samples: list[dict[str, str]] = []
        for fdict in (fight_blk, fight_inv, fight_rev, fight_rev2):
            for w in fdict["wave_infos"]:
                aa = w["atk_affect"]
                self.assertEqual(aa.get("ext"), [], "atk_affect.ext must always be empty")
                self.assertGreaterEqual(int(w.get("sp", 0)), 0)
                seen_non_dmg: set[int] = set()
                for d in aa["datas"]:
                    self.assertGreaterEqual(int(d["hp"]), 0, "HP must never be negative")
                    h_str = str(d["hurt"])
                    self.assertNotIn("nan", h_str.lower())
                    if int(d.get("atk", 1)) == 1 and h_str.startswith("903_0"):
                        self.assertNotIn(int(d["idx"]), seen_non_dmg, "Duplicate same-wave 903_0 must be merged")
                        seen_non_dmg.add(int(d["idx"]))
            raw_50001 = proto_schema.encode_by_id(50001, fdict)
            pb_samples.append({"name": proto_schema.get_msg_name(50001), "b64": base64.b64encode(raw_50001).decode("ascii")})

        node_script = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', fs.readFileSync(payload.pbPath, 'utf8')))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
let n = 0;
for (const s of payload.samples) {
  const dec = Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  if (!dec || !Array.isArray(dec.wave_infos)) throw new Error('Empty wave_infos');
  n++;
}
console.log('NODE_R18B_B1_OK:' + n);
"""
        proc = subprocess.run(
            ["node", "-e", node_script],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": pb_samples}),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node B1 decode failed: {proc.stderr}")
        self.assertIn(f"NODE_R18B_B1_OK:{len(pb_samples)}", proc.stdout)

    def test_03_b2_pve_pvp_protocols_videos_caps_and_readonly(self) -> None:
        """R18 B2: PVE battle video recording, PVP strict protocol segments (no rob_ shifts), JiDao real stats, ShenQi treasure daily cap, and read-only zero disk write."""
        save_path = player_state._save_path(self.TEMP_UID)

        # 1) PVE battles record real replay videos in state['battle_videos']
        player_state.mutate_player(self.TEMP_UID, lambda st: st.__setitem__("battle_videos", {}))
        r_tw = self._call(11604, {"towerid": 10001, "challengetype": 1})
        self.assertIn(50001, r_tw)
        vids_after_tw = len(player_state.load_player(self.TEMP_UID).get("battle_videos") or {})
        self.assertGreaterEqual(vids_after_tw, 1, "11604 tower battle must record battle_video")

        r_ct = self._call(14306, {"layer": 10001, "is_sweep": 0})
        self.assertIn(50001, r_ct)
        vids_after_ct = len(player_state.load_player(self.TEMP_UID).get("battle_videos") or {})
        self.assertGreater(vids_after_ct, vids_after_tw, "14306 camp trail battle must record battle_video")

        r_dg = self._call(12602, {"challgetype": "1", "pointid": "1"})
        self.assertIn(50001, r_dg)
        vids_after_dg = len(player_state.load_player(self.TEMP_UID).get("battle_videos") or {})
        self.assertGreater(vids_after_dg, vids_after_ct, "12602 daoguan battle must record battle_video")

        # 2) Strict client protocol segment counts & zero underscore robot IDs across 33106, 33506, 34402, 34404, 34410
        # Ladder challenge + report (33106): strict 6 segments, no rob_ shift
        self._call(13103, {"type": 1, "playerid": "rob1001", "rank": 80})
        r_33106 = self._call(13106, {})[33106][0]
        self.assertGreater(len(r_33106["report"]), 0)
        for rep in r_33106["report"]:
            lsegs = rep["lereports"].split("_")
            rsegs = rep["rireports"].split("_")
            self.assertEqual(len(lsegs), 6, f"33106 lereports must have 6 segments: {rep['lereports']}")
            self.assertEqual(len(rsegs), 6, f"33106 rireports must have 6 segments: {rep['rireports']}")
            self.assertNotEqual(rsegs[0], "rob", f"33106 rireports must not split rob_: {rep['rireports']}")
            self.assertEqual(rsegs[2], "60100001")

        # Champion record (33506): strict 4 segments [pid, head, head_frame, name] matching ChampionRecordItem
        r_33506 = self._call(13506, {"type": 1})[33506][0]
        self.assertGreater(len(r_33506["infos"]), 0)
        for ci in r_33506["infos"]:
            lsegs = ci["leftmes"].split("_")
            rsegs = ci["rigthmes"].split("_")
            self.assertEqual(len(lsegs), 4, f"33506 leftmes must have 4 segments: {ci['leftmes']}")
            self.assertEqual(len(rsegs), 4, f"33506 rigthmes must have 4 segments: {ci['rigthmes']}")
            self.assertNotEqual(rsegs[0], "rob")
            self.assertGreaterEqual(int(rsegs[1]), 60000000)
            self.assertEqual(rsegs[2], "60100001")

        # JiDao fight (14411) -> JiDao person (34402, 5+5 segs) -> JiDao record (34404, 8+8 segs) -> JiDao match (34410, 5 segs)
        tgr_gc = (config_loader.get_table("thegangraceConfig") or {}).get("grading_competition") or {}
        vis_cfg = config_loader.get_table("visualizeConfig") or {}
        self._call(14411, {"type": 1})
        r_34402 = self._call(14402, {"type": 1, "season": 1})[34402][0]
        l_34402 = r_34402["left_info"].split("_")
        r_34402_s = r_34402["right_info"].split("_")
        self.assertEqual(len(l_34402), 5, f"34402 left_info must have 5 segments: {r_34402['left_info']}")
        self.assertEqual(len(r_34402_s), 5, f"34402 right_info must have 5 segments: {r_34402['right_info']}")
        self.assertIn(l_34402[0], tgr_gc, f"34402 cur_tier must be in grading_competition: {l_34402[0]}")
        self.assertIn(l_34402[1], tgr_gc, f"34402 max_tier must be in grading_competition: {l_34402[1]}")
        self.assertGreater(int(l_34402[4]), 0, "14411 real hurt_value must populate max_hurt in 34402")

        r_34404 = self._call(14404, {"type": 1})[34404][0]
        self.assertGreater(len(r_34404["infos"]), 0)
        for jr in r_34404["infos"]:
            jl = jr["left_info"].split("_")
            jrr = jr["right_info"].split("_")
            self.assertEqual(len(jl), 8, f"34404 left_info must have 8 segments: {jr['left_info']}")
            self.assertEqual(len(jrr), 8, f"34404 right_info must have 8 segments: {jr['right_info']}")
            self.assertNotEqual(jrr[0], "rob")
            self.assertIn(jl[7], tgr_gc)
            self.assertIn(jrr[7], tgr_gc)

        r_34410 = self._call(14410, {"type": 1})[34410][0]
        m_segs = r_34410["infos"].split("_")
        self.assertEqual(len(m_segs), 5, f"34410 infos must have 5 segments: {r_34410['infos']}")
        self.assertNotEqual(m_segs[0], "rob")
        self.assertIn(m_segs[4], vis_cfg, f"34410 infos[4] must be valid visualizeConfig id: {m_segs[4]}")
        self.assertIn(str(r_34410["icon"]), tgr_gc, f"34410 icon must be valid grading_competition key: {r_34410['icon']}")

        # 3) ShenQi treasure (17213): daily cap 200 + invalid type reject + cross-day reset
        def _prep_sq_tr(st: dict[str, Any]) -> None:
            st.setdefault("currencies", {})["200000003"] = 50000
            st.setdefault("shenqi", {})["treasures"] = {"point": 0, "today_draws": 199, "treasures_date": time.strftime("%Y-%m-%d")}

        import time
        player_state.mutate_player(self.TEMP_UID, _prep_sq_tr)
        # Invalid req_type=99 rejected
        r_sq_bad = self._call(17213, {"type": 99, "num": 1, "function_type": 1})[37213][0]
        self.assertEqual(r_sq_bad["result_list"], [])
        # Exceeding daily cap 200 (199 + 2 > 200) rejected
        r_sq_cap = self._call(17213, {"type": 1, "num": 2, "function_type": 1})[37213][0]
        self.assertEqual(r_sq_cap["result_list"], [])
        # Exact 1 draw (199 -> 200) succeeds
        r_sq_ok = self._call(17213, {"type": 1, "num": 1, "function_type": 1})[37213][0]
        self.assertEqual(len(r_sq_ok["result_list"]), 1)
        # Next draw at 200 rejected; cross-day reset re-enables draws
        self.assertEqual(self._call(17213, {"type": 1, "num": 1, "function_type": 1})[37213][0]["result_list"], [])
        player_state.mutate_player(self.TEMP_UID, lambda st: st["shenqi"]["treasures"].__setitem__("treasures_date", "2020-01-01"))
        r_sq_day2 = self._call(17213, {"type": 1, "num": 2, "function_type": 1})[37213][0]
        self.assertEqual(len(r_sq_day2["result_list"]), 2)

        # 4) Read-only queries produce ZERO disk writes on populated state
        # Warm initializers once
        for req_id, payload in ((10506, None), (11901, None), (13101, None), (15000, None), (15001, None), (17301, {}), (17311, {"type": 1})):
            self._call(req_id, payload)
        with open(save_path, "rb") as f:
            raw_before = f.read()
        for req_id, payload in ((10506, None), (11901, None), (13101, None), (15000, None), (15001, None), (17301, {}), (17311, {"type": 1})):
            self._call(req_id, payload)
        with open(save_path, "rb") as f:
            raw_after = f.read()
        self.assertEqual(raw_before, raw_after, "Read-only PVE/PVP info queries must not write save file")

        # 5) Node protobuf.min_395f6631.js cross-decode for all upgraded B2 packets
        b2_samples: list[dict[str, str]] = []
        for req_id, req_body in (
            (10506, {}), (13106, {}), (13506, {"type": 1}), (14402, {"type": 1, "season": 1}),
            (14404, {"type": 1}), (14410, {"type": 1}), (15000, {}), (15001, {}),
            (17213, {"type": 1, "num": 1, "function_type": 1}), (17301, {}), (17311, {"type": 1}),
        ):
            raw_pkts = self.dispatch[req_id](self.sess, proto_schema.encode_by_id(req_id, req_body) if req_body else b"")
            for _, pid, raw in raw_pkts:
                mname = proto_schema.get_msg_name(pid)
                if mname:
                    b2_samples.append({"name": mname, "b64": base64.b64encode(raw).decode("ascii")})
        node_b2 = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', fs.readFileSync(payload.pbPath, 'utf8')))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
let n = 0;
for (const s of payload.samples) {
  Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  n++;
}
console.log('NODE_R18B_B2_OK:' + n);
"""
        proc_b2 = subprocess.run(
            ["node", "-e", node_b2],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": b2_samples}),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc_b2.returncode, 0, f"Node B2 decode failed: {proc_b2.stderr}")
        self.assertIn(f"NODE_R18B_B2_OK:{len(b2_samples)}", proc_b2.stdout)

    def test_04_b3_deep_cultivation_economy_whitelists_and_node_decode(self) -> None:
        """R18 B3: Partner skin validation & unlocked_skins + gold cost on 10249, Greek 5-beast & video & readonly, Tournament 5-beast/payout/cross-day redbag, 11152 & 19002 whitelists + Node decode."""
        save_path = player_state._save_path(self.TEMP_UID)
        st0 = player_state.load_player(self.TEMP_UID)
        p_uid = str(st0["partners"][0]["uid"])

        # 1) 10242 skin show validates partnerSkinConfig, updates settings.unlocked_skins, syncs power
        r_bad_skin = self._call(10242, {"uid": p_uid, "skinid": 99999999, "colorid": 1})
        self.assertNotIn(50004, r_bad_skin, "Invalid skinid must not mutate partner")
        skin_cfg = config_loader.get_table("partnerSkinConfig") or {}
        valid_skin = int(next(k for k in skin_cfg.keys() if str(k).isdigit()))
        r_ok_skin = self._call(10242, {"uid": p_uid, "skinid": valid_skin, "colorid": 2})
        self.assertIn(50004, r_ok_skin)
        st_sk = player_state.load_player(self.TEMP_UID)
        self.assertIn(str(valid_skin), (st_sk.get("settings") or {}).get("unlocked_skins") or [])
        self.assertNotIn(50006, r_ok_skin, "Skin activation must never push non-item skin ID to 50006")

        # 2) 10249 skin star-up charges real gold when uids=[] (blocks 0-gold free infinite star-up)
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("currencies", {}).__setitem__("200000002", 0))
        self.assertEqual(self._call(10249, {"puid": p_uid, "uids": []})[30249][0]["suc"], 0, "0-gold must block free 10249 star-up")
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("currencies", {}).__setitem__("200000002", 500000))
        r_st1 = self._call(10249, {"puid": p_uid, "uids": []})[30249][0]
        self.assertEqual(r_st1["suc"], 1)
        self.assertLess(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"]), 500000)

        # 3) 17507 Greek PVP real 5-beast enemy squad + real battle_video recorded + 17504 buy=0 read-only zero disk write
        player_state.mutate_player(self.TEMP_UID, lambda st: st.__setitem__("battle_videos", {}))
        r_gr = self._call(17507, {"id": 3})
        self.assertIn(50001, r_gr)
        enemies_gr = [u for u in r_gr[50001][0]["player_infos"] if int(u["idx"]) > 10]
        self.assertEqual(len(enemies_gr), 5, "17507 must fight real 5-beast partnerConfig squad")
        st_gr = player_state.load_player(self.TEMP_UID)
        last_rep_vid = st_gr["greek_temple"]["pvp_reports"][-1]["mvid"]
        self.assertIn(last_rep_vid, st_gr.get("battle_videos") or {}, "17507 report mvid must link real battle_video")

        # 17504 read-only (buy=0) must NOT write disk
        with open(save_path, "rb") as f:
            b_pre = f.read()
        self._call(17504, {"buy": 0})
        with open(save_path, "rb") as f:
            b_post = f.read()
        self.assertEqual(b_pre, b_post, "17504 buy=0 must be read-only zero disk write")

        # 4) 16806 Tournament real 5-beast squad & 16823 replay + 16816 payout settlement + 16819 cross-day reset
        r_tr = self._call(16806, {"player_id": "100002"})
        self.assertIn(50001, r_tr)
        enemies_tr = [u for u in r_tr[50001][0]["player_infos"] if int(u["idx"]) > 10]
        self.assertEqual(len(enemies_tr), 5, "16806 must fight real 5-beast partnerConfig squad")
        tr_vid = player_state.load_player(self.TEMP_UID)["tournament"]["records"][-1]["video_id"]
        r_tr_vid = self._call(16823, {"video_id": tr_vid})
        self.assertIn(50001, r_tr_vid)
        self.assertEqual(int(r_tr_vid[50001][0]["is_video"]), 1)

        # 16816 valid bet settles payout; empty playerid rejected
        self.assertEqual(self._call(16816, {"playerid": "", "num": 1})[36816][0]["suc"], 0)
        r_tz = self._call(16816, {"playerid": "100002", "num": 2})
        self.assertEqual(r_tz[36816][0]["suc"], 1)
        self.assertIn(50006, r_tz, "16816 valid bet must settle reward payout")

        # 16819 redbag idempotent same day, resets cross-day
        r_rb1 = self._call(16819, {"type": 1})
        self.assertIn(50006, r_rb1)
        self.assertNotIn(50006, self._call(16819, {"type": 1}), "Duplicate same-day redbag must be blocked")
        player_state.mutate_player(self.TEMP_UID, lambda st: st["tournament"].__setitem__("redbag_date", "2020-01-01"))
        self.assertIn(50006, self._call(16819, {"type": 1}), "Cross-day reset must re-enable tournament redbag")

        # 5) 11152 & 19002 strict whitelist guards (block bogus IDs & non-item IDs in 50006)
        self.assertEqual(self._call(11152, {"type": 99999999, "num": 1})[31152][0]["success"], 0, "11152 must reject unknown act_type > 10")
        r_tb_bad = self._call(19002, {"items": "60001312#1_99999999#5"})
        self.assertEqual(r_tb_bad[50022][0]["success"], 0, "19002 must reject appearance/bogus IDs")
        self.assertNotIn(50006, r_tb_bad)
        r_tb_ok = self._call(19002, {"items": "200000002#1234"})
        self.assertEqual(r_tb_ok[50022][0]["success"], 1)
        self.assertIn(50006, r_tb_ok)

        # 6) Node protobuf.min_395f6631.js cross-decode for B3 packets
        b3_samples: list[dict[str, str]] = []
        for req_id, req_body in (
            (10242, {"uid": p_uid, "skinid": valid_skin, "colorid": 2}),
            (17501, {"type": 1}),
            (17504, {"buy": 0}),
            (16816, {"playerid": "100002", "num": 1}),
            (16819, {"type": 2}),
            (11152, {"type": 1, "num": 1}),
            (19002, {"items": "200000002#500"}),
        ):
            raw_pkts = self.dispatch[req_id](self.sess, proto_schema.encode_by_id(req_id, req_body))
            for _, pid, raw in raw_pkts:
                mname = proto_schema.get_msg_name(pid)
                if mname:
                    b3_samples.append({"name": mname, "b64": base64.b64encode(raw).decode("ascii")})
        node_b3 = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', fs.readFileSync(payload.pbPath, 'utf8')))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
let n = 0;
for (const s of payload.samples) {
  Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  n++;
}
console.log('NODE_R18B_B3_OK:' + n);
"""
        proc_b3 = subprocess.run(
            ["node", "-e", node_b3],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": b3_samples}),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc_b3.returncode, 0, f"Node B3 decode failed: {proc_b3.stderr}")
        self.assertIn(f"NODE_R18B_B3_OK:{len(b3_samples)}", proc_b3.stdout)

    def test_05_r18b_rework_all_11_audit_fixes(self) -> None:
        """R18B Rework: Verify all 11 audit fixes (3 P0 + 5 P1 + 3 P2) + Node protobuf cross-decode."""
        import time
        from handlers import pvp_handlers as _pvp_h

        # --- P0-1: 14402/14404 preserve type=0, 34402 enemy 8-seg (no undefined), 34404 state 0=win / 1=loss ---
        r_p0 = self._call(14402, {"type": 0, "season": 1})
        self.assertIn(34402, r_p0)
        p0_msg = r_p0[34402][0]
        self.assertEqual(int(p0_msg.get("type", -1)), 0, "14402 must preserve type=0")
        enemy_segs = str(p0_msg.get("enemy", "")).split("_")
        self.assertEqual(len(enemy_segs), 8, f"34402 enemy must be 8 segments, got: {p0_msg.get('enemy')}")
        self.assertTrue(all(seg != "" and seg.lower() != "undefined" for seg in enemy_segs))

        # Default fallback record when empty: type=0 preserved & state=0 (left WIN)
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("jingwu", {}).__setitem__("jidao_records", []))
        r_rec0 = self._call(14404, {"type": 0})
        self.assertIn(34404, r_rec0)
        self.assertEqual(int(r_rec0[34404][0].get("type", -1)), 0, "14404 must preserve type=0")
        self.assertEqual(int(r_rec0[34404][0]["infos"][0].get("state", -1)), 0, "34404 fallback win must be state=0")

        # Real 14411 fight -> verify 34404 state aligns with win (0=left win, 1=left loss)
        r_jd_f = self._call(14411, {"type": 0})
        self.assertIn(50001, r_jd_f)
        jd_win = int(r_jd_f[50001][0]["result"]) == 1
        r_rec_after = self._call(14404, {"type": 0})[34404][0]
        self.assertEqual(int(r_rec_after.get("type", -1)), 0)
        self.assertEqual(
            int(r_rec_after["infos"][0].get("state", -1)),
            0 if jd_win else 1,
            "34404 state must be 0 for left WIN and 1 for left LOSS",
        )

        # --- P0-2: 16816 contestant whitelist, duplicate-bet anti-farm, cross-day reset ---
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("tournament", {}).update(
                {"guess_points": 10, "guess_date": "", "guesses_today": [], "guesses": []}
            ),
        )
        silver_before = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002))
        # Forged contestant rejected
        r_fake_bet = self._call(16816, {"playerid": "fake_evil_999", "num": 2})
        self.assertEqual(r_fake_bet[36816][0]["suc"], 0)
        self.assertNotIn(50006, r_fake_bet)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), silver_before)
        # Over-cap amount rejected
        self.assertEqual(self._call(16816, {"playerid": "100002", "num": 99})[36816][0]["suc"], 0)
        # First valid bet succeeds
        r_ok_bet = self._call(16816, {"playerid": "100002", "num": 2})
        self.assertEqual(r_ok_bet[36816][0]["suc"], 1)
        self.assertEqual(r_ok_bet[36816][0]["itemnum"], 8)
        self.assertIn(50006, r_ok_bet)
        silver_after_1 = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002))
        # Duplicate same-day bet on same contestant blocked
        r_dup_bet = self._call(16816, {"playerid": "100002", "num": 2})
        self.assertEqual(r_dup_bet[36816][0]["suc"], 0, "Duplicate same-day bet on same contestant must fail")
        self.assertNotIn(50006, r_dup_bet)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), silver_after_1)
        # Cross-day reset restores guess_points=10 and clears guesses_today
        player_state.mutate_player(self.TEMP_UID, lambda st: st["tournament"].__setitem__("guess_date", "2020-01-01"))
        r_next_day = self._call(16816, {"playerid": "100002", "num": 2})
        self.assertEqual(r_next_day[36816][0]["suc"], 1)
        self.assertEqual(r_next_day[36816][0]["itemnum"], 8)

        # --- P0-3: 19002 reject <=0, partner 50006 parity, per-request & daily anti-flood cap ---
        s_pre = int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002))
        for bad_items in ("200000002#0", "200000002#-5", "_".join(f"200000002#1" for _ in range(11))):
            r_bad = self._call(19002, {"items": bad_items})
            self.assertEqual(r_bad[50022][0]["success"], 0, f"19002 must reject {bad_items}")
            self.assertNotIn(50006, r_bad)
        self.assertEqual(int(player_state.get_currency(player_state.load_player(self.TEMP_UID), 200000002)), s_pre)

        # Partner count parity: request 500 -> cap 10 -> added == 10 AND 50006 value == "10"
        p_cfg = config_loader.get_table("partnerConfig") or {}
        sk_cfg_p = config_loader.get_table("partnerSkinConfig") or {}
        valid_p_cid = next(
            int(k)
            for k, r in p_cfg.items()
            if str(k).isdigit() and isinstance(r, dict) and r.get("skin_id") and str(r.get("skin_id")) in sk_cfg_p and r.get("gj_skill")
        )
        p_cnt_before = len(player_state.load_player(self.TEMP_UID).get("partners", []))
        r_p500 = self._call(19002, {"items": f"{valid_p_cid}#500"})
        self.assertEqual(r_p500[50022][0]["success"], 1)
        self.assertIn(50006, r_p500)
        p_cnt_after = len(player_state.load_player(self.TEMP_UID).get("partners", []))
        self.assertEqual(p_cnt_after - p_cnt_before, 10, "19002 partner cap must add exactly 10 partners")
        aw_50006 = {str(e["key"]): str(e["value"]) for e in r_p500[50006][0]["cid_list"]}
        self.assertEqual(aw_50006.get(str(valid_p_cid)), "10", "50006 must report exact 10 partners, not 500")

        # Daily cap enforcement & cross-day reset
        today_s = time.strftime("%Y-%m-%d", time.localtime())
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.__setitem__("test_bag_daily", {"date": today_s, "count": 50}),
        )
        r_cap_hit = self._call(19002, {"items": "200000002#100"})
        self.assertEqual(r_cap_hit[50022][0]["success"], 0, "19002 daily cap must block when count==50")
        self.assertNotIn(50006, r_cap_hit)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.__setitem__("test_bag_daily", {"date": "2020-01-01", "count": 50}),
        )
        self.assertEqual(self._call(19002, {"items": "200000002#100"})[50022][0]["success"], 1)

        # --- P1-1 & P2-1: battle_engine DoT lethal preserves no_revive & death wave d_datas dedup ---
        st_b = player_state.load_player(self.TEMP_UID)
        u_hero = battle_engine.CombatUnit(
            idx=1, side=0, uid="rw_hero", cid=12010212, name="灼烧测试", camp=1, orienta=1,
            level=60, star=5, carry="1020501", max_hp=8000, hp=8000, atk=1800,
            defense=200, speed=150, power=50000, atk_id=300101101, active_skills=[],
        )
        u_hero.revive_pct = 0.60
        u_hero.death_effects = [
            {"kind": "death_heal", "pct": 0.15},
            {"kind": "death_shield", "pct": 0.15},
            {"kind": "death_atk_up", "pct": 0.15},
        ]
        u_ally = battle_engine.CombatUnit(
            idx=2, side=0, uid="rw_ally", cid=12010105, name="复活辅助", camp=1, orienta=4,
            level=60, star=5, carry="1020501", max_hp=25000, hp=20000, atk=1200,
            defense=300, speed=110, power=50000, atk_id=300101101, active_skills=[],
        )
        # Ally healer with active revive skill to verify _no_revive_dead blocks ally resurrection after DoT lethal
        u_ally.rage_effects = [{"kind": "revive", "pct": 0.50}]
        u_ally.rage = 100
        u_foe = battle_engine.CombatUnit(
            idx=11, side=1, uid="rw_foe", cid=12020812, name="灼烧敌将", camp=2, orienta=1,
            level=60, star=5, carry="1020501", max_hp=20000, hp=20000, atk=2000,
            defense=250, speed=120, power=50000, atk_id=300101101, active_skills=[],
        )
        # Attach lethal burn DoT + no_revive directly onto u_hero BEFORE bout 1 ticks
        buff_cfg_rw = config_loader.get_table("buffConfig") or {}
        buff_ids_map = battle_engine._resolve_buff_ids(buff_cfg_rw)
        u_hero.statuses.append(
            {
                "kind": "burn",
                "category": "dot",
                "buff_id": buff_ids_map["burn"],
                "rounds": 2,
                "pct": 10.0,  # lethal DoT (> max_hp)
                "atk_snapshot": 3000,
                "stacks": 1,
                "source_unit": u_foe,
            }
        )
        u_hero.statuses.append(
            {
                "kind": "no_revive",
                "category": "control",
                "buff_id": buff_ids_map["no_revive"],
                "rounds": 3,
                "pct": 1.0,
                "atk_snapshot": 0,
                "stacks": 1,
                "source_unit": u_foe,
            }
        )
        dot_battle = battle_engine._simulate_battle(
            [u_hero, u_ally],
            [u_foe],
            battle_id=1018999,
            lname="本地道君_60001312_60100001_1_0",
            rname="禁复活灼烧检验_60000003_60100001_2_0",
            awards=[],
            rng=random.Random(18),
            buff_cfg=buff_cfg_rw,
            priority_map=config_loader.get_table("fightCurrencyConfig").get("targe_tpriority", {}),
            coeffs=battle_engine.get_coefficients(),
            guarantee_win=False,
        )
        self.assertTrue(
            getattr(u_hero, "_no_revive_dead", False),
            "DoT lethal with no_revive must preserve _no_revive_dead before clearing statuses",
        )
        self.assertFalse(u_hero.revive_used, "no_revive must block self-revive on DoT lethal")
        self.assertEqual(u_hero.hp, 0, "no_revive_dead must also block ally active revive")
        # P2-1: Check every 300999991 wave has NO duplicate (idx, atk==1) in atk_affect.datas
        for w in dot_battle.get("wave_infos", []):
            aa = w.get("atk_affect") or {}
            self.assertEqual(aa.get("ext", []), [])
            atk1_idxs = [d["idx"] for d in (aa.get("datas") or []) if int(d.get("atk", 1)) == 1]
            self.assertEqual(len(atk1_idxs), len(set(atk1_idxs)), f"Duplicate atk==1 idx in wave: {aa}")

        # --- P1-2: recruit_handlers dirty save (recruit=None & dirty non-numeric strings) ---
        player_state.mutate_player(self.TEMP_UID, lambda st: st.__setitem__("recruit", None))
        r_rinfo_none = self._call(10601, {"act_id": 0})
        self.assertIn(30601, r_rinfo_none)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.__setitem__("recruit", {"points": "corrupt", "chijin_pulls": "bad", "total_pulls": "nan", "pity_5": "x", "free_ts": "bad"}),
                st["currencies"].__setitem__("200000003", 50000),
            ),
        )
        r_rinfo_dirty = self._call(10601, {"act_id": 0})
        self.assertIn(30601, r_rinfo_dirty)
        r_rget_dirty = self._call(10602, {"type": 1, "num": 1, "check": 0})
        self.assertIn(30602, r_rget_dirty)
        self.assertGreater(int(r_rget_dirty[30602][0]["point"]), 0)

        # --- P1-3: 13106 no video_challge_re2 & real videoid; 13506 valid dvdid in battle_videos ---
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("ladder", {}).__setitem__("times", 5))
        self._call(13103, {"playerid": "", "rank": 50, "type": 1})
        r_lrep = self._call(13106, {})
        self.assertIn(33106, r_lrep)
        st_l = player_state.load_player(self.TEMP_UID)
        b_videos = st_l.get("battle_videos") or {}
        self.assertTrue(len(r_lrep[33106][0]["report"]) >= 1)
        for rep in r_lrep[33106][0]["report"]:
            l_segs = str(rep["lereports"]).split("_")
            r_segs = str(rep["rireports"]).split("_")
            self.assertIn(l_segs[5], ("0", "1"), f"13106 lereports must never emit re2: {rep['lereports']}")
            self.assertIn(r_segs[5], ("0", "1"), f"13106 rireports must never emit re2: {rep['rireports']}")
            self.assertIn(str(rep["videoid"]), b_videos, "13106 videoid must exist in battle_videos")

        # 13511 bet records real champion video & 13506 returns real dvdid == video_id in battle_videos
        my_pid = str(st_l["role"].get("player_id", "100001"))
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.setdefault("champion", {}).update({"bet_date": "", "bet_count_today": 0}),
                st["currencies"].__setitem__("200000002", 500000),
            ),
        )
        r_cbet = self._call(13511, {"player_id": my_pid, "num": 50})
        self.assertEqual(r_cbet[33511][0]["success"], 1)
        r_crec = self._call(13506, {"type": 1})
        self.assertIn(33506, r_crec)
        c_info0 = r_crec[33506][0]["infos"][0]
        c_dvdid = str(c_info0.get("dvdid", ""))
        self.assertTrue(c_dvdid, "33506 must populate dvdid")
        self.assertEqual(c_dvdid, str(c_info0.get("video_id", "")))
        self.assertIn(c_dvdid, player_state.load_player(self.TEMP_UID).get("battle_videos") or {})

        # --- P1-4: 17213 treasure pool excludes 201900103 and all 2019* cosmetic cards ---
        sq_pool = _pvp_h._get_shenqi_treasure_pool()
        self.assertTrue(len(sq_pool) >= 4)
        for cid, _qty in sq_pool:
            self.assertFalse(str(cid).startswith("2019"), f"17213 pool must never contain 2019* cosmetic: {cid}")
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st["currencies"].__setitem__("200000003", 50000),
                st.setdefault("shenqi", {}).setdefault("treasures", {}).update({"today_draws": 0, "treasures_date": today_s}),
            ),
        )
        r_sq10 = self._call(17213, {"type": 1, "num": 10, "function_type": 1})
        for kv in r_sq10[37213][0].get("info", []):
            self.assertFalse(str(kv.get("key", "")).startswith("2019"), f"17213 returned 2019* cosmetic: {kv}")

        # --- P1-5: partner_skins <-> settings.unlocked_skins bidirectional unification ---
        skin_cfg = config_loader.get_table("partnerSkinConfig") or {}
        st_sk = player_state.load_player(self.TEMP_UID)
        p0 = st_sk["partners"][0]
        p0_uid = str(p0["uid"])
        p0_cid6 = str(p0["cid"])[:6]
        matched_skin = next(
            (str(k) for k, r in skin_cfg.items() if str(k).isdigit() and str((r or {}).get("res_id", ""))[:6] == p0_cid6),
            next(str(k) for k in skin_cfg if str(k).isdigit()),
        )
        # Case A: unlock via 11509 use_type==10 skin card
        prop_cfg = config_loader.get_table("propConfig") or {}
        skin_card_cid = next(
            (int(k) for k, r in prop_cfg.items() if str(k).isdigit() and isinstance(r, dict) and int(r.get("use_type", 0) or 0) == 10 and str(r.get("effect", "")) in skin_cfg),
            None,
        )
        if skin_card_cid is not None:
            card_skin_id = str(prop_cfg[str(skin_card_cid)]["effect"])
            player_state.mutate_player(
                self.TEMP_UID,
                lambda st: (
                    player_state.add_item(st, skin_card_cid, 1),
                    st.setdefault("settings", {}).__setitem__("unlocked_skins", []),
                    st.__setitem__("partner_skins", {}),
                ),
            )
            self._call(11509, {"cid": skin_card_cid, "num": 1})
            st_after_card = player_state.load_player(self.TEMP_UID)
            self.assertIn(card_skin_id, [str(x) for x in st_after_card["settings"].get("unlocked_skins", [])])
            all_ps = [str(x) for v in st_after_card.get("partner_skins", {}).values() if isinstance(v, list) for x in v]
            self.assertIn(card_skin_id, all_ps)
            self.assertEqual(self._call(10243, {"cid": int(card_skin_id)})[30243][0]["state"], "1")
            self.assertIn(card_skin_id, self._call(10250, {})[30250][0]["id_list"])

        # Case B: unlock ONLY in settings.unlocked_skins -> 10250 & 10243 still see it
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.__setitem__("partner_skins", {}),
                st.setdefault("settings", {}).__setitem__("unlocked_skins", [matched_skin]),
            ),
        )
        self.assertIn(matched_skin, self._call(10250, {})[30250][0]["id_list"])
        self.assertEqual(self._call(10243, {"cid": int(matched_skin)})[30243][0]["state"], "1")

        # --- P2-2: shop_bag_handlers dirty guild active_tasks guard ---
        shop_cfg = config_loader.get_table("shopConfig") or {}
        g_entry_id = next(
            int(k) for k, r in shop_cfg.items() if str(k).isdigit() and isinstance(r, dict) and str(r.get("shop_id", "")) == "1033"
        )
        g_row = shop_cfg[str(g_entry_id)]
        g_cost_cid = int((g_row.get("price") or [200000007])[0] if isinstance(g_row.get("price"), list) else (g_row.get("cost_type") or 200000007))
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st["currencies"].__setitem__(str(g_cost_cid), 999999),
                st["currencies"].__setitem__("200000007", 999999),
                st.setdefault("shop", {}).__setitem__("bought", {}),
                st.__setitem__(
                    "guild",
                    {
                        "id": "1001",
                        "name": "脏数据宗族",
                        "active_tasks": "corrupt_not_dict",
                        "active": "bad_str",
                        "active_day": "bad_str",
                        "active_week": "bad_str",
                        "daily_date": today_s,
                    },
                ),
            ),
        )
        r_gshop = self._call(11402, {"id": g_entry_id, "num": 1, "type": 1})
        self.assertEqual(r_gshop[31402][0]["success"], 1)
        st_g = player_state.load_player(self.TEMP_UID)
        self.assertEqual(st_g["guild"]["active_tasks"].get("3"), 1)
        self.assertEqual(int(st_g["guild"]["active"]), 5)

        # --- P2-3: 10902, 18304, and 12602 defeat branches record battle_videos ---
        def _video_count() -> int:
            return len(player_state.load_player(self.TEMP_UID).get("battle_videos") or {})

        # 10902 daily FB
        player_state.mutate_player(self.TEMP_UID, lambda st: st.setdefault("daily_fb", {}).__setitem__("used", {}))
        vc0 = _video_count()
        self.assertIn(50001, self._call(10902, {"keyname": 1, "indexname": "1"}))
        self.assertGreater(_video_count(), vc0, "10902 must record battle video")

        # 18304 ShangGu (force defeat via patch to test defeat branch too)
        from handlers import pve_handlers as _pve_h
        sg_id = _pve_h._shanggu_small_ids()[0]
        vc1 = _video_count()
        orig_solve = battle_engine.solve_generic_battle
        try:
            def _lose_solve(*args: Any, **kwargs: Any) -> dict[str, Any]:
                res = orig_solve(*args, **kwargs)
                res["result"] = 0
                return res

            battle_engine.solve_generic_battle = _lose_solve  # type: ignore[assignment]
            self.assertIn(50001, self._call(18304, {"small_id": sg_id, "battle_index": 1}))
            vc2 = _video_count()
            self.assertGreater(vc2, vc1, "18304 defeat branch must record battle video")

            # 12602 Daoguan defeat branch
            dg_cfg = config_loader.get_table("daoguanConfig") or {}
            dg_pts = (dg_cfg.get("1") or {}).get("point") or {}
            dg_pt = str(next(iter(dg_pts.keys()), "1"))
            self.assertIn(50001, self._call(12602, {"pointid": dg_pt, "challgetype": 1}))
            self.assertGreater(_video_count(), vc2, "12602 defeat branch must record battle video")
        finally:
            battle_engine.solve_generic_battle = orig_solve  # type: ignore[assignment]

        # --- Node protobuf.min_395f6631.js cross-decode of all rework packets & DoT no_revive battle ---
        battle_msg_name = proto_schema.get_msg_name(50001)
        rework_samples: list[dict[str, str]] = [
            {"name": battle_msg_name, "b64": base64.b64encode(proto_schema.encode_by_id(50001, dot_battle)).decode("ascii")}
        ]
        for req_id, req_body in (
            (14402, {"type": 0, "season": 1}),
            (14404, {"type": 0}),
            (13106, {}),
            (13506, {"type": 1}),
            (16816, {"playerid": "100003", "num": 1}),
            (10601, {"act_id": 0}),
            (17213, {"type": 1, "num": 1, "function_type": 1}),
            (10250, {}),
            (10243, {"cid": int(matched_skin)}),
            (19002, {"items": "200000002#100"}),
        ):
            raw_pkts = self.dispatch[req_id](self.sess, proto_schema.encode_by_id(req_id, req_body))
            for _, pid, raw in raw_pkts:
                mname = proto_schema.get_msg_name(pid)
                if mname:
                    rework_samples.append({"name": mname, "b64": base64.b64encode(raw).decode("ascii")})
        node_rework = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', fs.readFileSync(payload.pbPath, 'utf8')))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
let n = 0;
for (const s of payload.samples) {
  const msg = Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  if (s.name === payload.battleMsgName) {
    for (const w of (msg.wave_infos || [])) {
      const ds = (w.atk_affect && w.atk_affect.datas) || [];
      for (const d of ds) {
        const hp = Number(d.hp);
        if (Number.isNaN(hp) || hp < 0) throw new Error('Invalid HP: ' + hp);
      }
    }
  }
  n++;
}
console.log('NODE_R18B_REWORK_OK:' + n);
"""
        proc_rw = subprocess.run(
            ["node", "-e", node_rework],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "battleMsgName": battle_msg_name, "samples": rework_samples}),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc_rw.returncode, 0, f"Node rework decode failed: {proc_rw.stderr}")
        self.assertIn(f"NODE_R18B_REWORK_OK:{len(rework_samples)}", proc_rw.stdout)


class R19BDepthClosureTests(unittest.TestCase):
    """R19 B-track closure: B0 power 0-diff & 16815 preview, B1 14 handler fixes, B2 extreme battles + Node decode."""

    TEMP_UID = f"r19b_unit_{os.getpid()}"

    @classmethod
    def setUpClass(cls) -> None:
        cls.dispatch: dict[int, Any] = {}
        handlers.register_all(cls.dispatch)

    def setUp(self) -> None:
        self._cleanup()
        self.sess = _DummySession(self.TEMP_UID)
        player_state.load_player(self.TEMP_UID)

    def tearDown(self) -> None:
        self._cleanup()

    def _cleanup(self) -> None:
        p = player_state._save_path(self.TEMP_UID)
        if os.path.exists(p):
            os.remove(p)

    def _call(self, msg_id: int, payload: dict[str, Any]) -> dict[int, list[dict[str, Any]]]:
        raw_in = proto_schema.encode_by_id(msg_id, payload)
        pkts = self.dispatch[msg_id](self.sess, raw_in)
        out: dict[int, list[dict[str, Any]]] = {}
        for _kind, pid, raw in pkts:
            out.setdefault(pid, []).append(proto_schema.decode_by_id(pid, raw))
        return out

    def test_01_b0_power_zero_diff_and_16815_crossday_preview(self) -> None:
        """B0-1 unified power 0-diff (including real save_shjtest clone) + B0-3 16815 cross-day read-only preview."""
        from handlers import partner_handlers

        src_save = os.path.join(MOCK_DIR, "save_shjtest.json")
        if os.path.isfile(src_save):
            with open(src_save, "r", encoding="utf-8") as f:
                raw_vet = json.load(f)
            s1 = copy.deepcopy(raw_vet)
            player_state.ensure_player_defaults(s1)
            s2 = copy.deepcopy(raw_vet)
            player_state.ensure_player_defaults(s2)
            p_ph = partner_handlers._recompute_all_with_talents(s1)
            p_ps = player_state.recompute_all_powers(s2, include_talents_poten=True)
            self.assertEqual(p_ph, p_ps, f"Unified power diff must be 0: {p_ph} vs {p_ps}")
            for pa, pb in zip(s1["partners"], s2["partners"]):
                c_spec, _, _ = partner_handlers._partner_spec_and_props(s1, pa)
                self.assertEqual(pa["power"], pb["power"])
                self.assertEqual(pa["power"], c_spec)

            # P1-4: 10201 and 10202 agree strictly (diff == 0) on real save_shjtest clone
            import shutil as _shutil

            vet_uid = f"r19b_vet_p14_{os.getpid()}"
            vet_path = player_state._save_path(vet_uid)
            try:
                _shutil.copyfile(src_save, vet_path)
                vsess = _DummySession(vet_uid)
                pk_201 = self.dispatch[10201](vsess, proto_schema.encode_by_id(10201, {"msg": 1}))
                plist_201 = {
                    str(p["uid"]): int(p["power"])
                    for p in proto_schema.decode_by_id(50004, pk_201[0][2]).get("partner_list") or []
                }
                t1_uids = [
                    str(e.get("value", ""))
                    for e in ((s1.get("teams") or {}).get("1") or {}).get("form_list") or []
                    if str(e.get("value", "")) not in ("", "0")
                ]
                self.assertEqual(sum(plist_201[u] for u in t1_uids), p_ps, "10201 team1 sum must equal unified power")
                for u in t1_uids:
                    pk_202 = self.dispatch[10202](vsess, proto_schema.encode_by_id(10202, {"uid": u}))
                    c_202 = int(proto_schema.decode_by_id(30202, pk_202[0][2])["combat"])
                    self.assertEqual(plist_201[u], c_202, f"10201 vs 10202 mismatch for {u}")
            finally:
                if os.path.exists(vet_path):
                    os.remove(vet_path)

        # B0-3: 16815 read-only cross-day preview returns itemnum=10 with 0 disk writes
        save_path = player_state._save_path(self.TEMP_UID)
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: st.setdefault("tournament", {}).update({"guess_date": "2020-01-01", "guess_points": 2}),
        )
        with open(save_path, "rb") as f:
            before_bytes = f.read()
        r16815 = self._call(16815, {"msg": 1})[36815][0]
        self.assertEqual(r16815["itemnum"], 10, "16815 must preview cross-day reset itemnum=10")
        with open(save_path, "rb") as f:
            after_bytes = f.read()
        self.assertEqual(before_bytes, after_bytes, "16815 must remain pure read-only zero disk write")

    def test_02_b1_zero_enums_readonly_antifarm_and_free_pay(self) -> None:
        """B1: Preserve type=0/state=0, read-only zero disk writes, YuanBox whitelist, <=0 count reject, free-pay Lv1."""
        save_path = player_state._save_path(self.TEMP_UID)
        st0 = player_state.load_player(self.TEMP_UID)
        p0_uid = str(st0["partners"][0]["uid"])

        # 1) B1-1: 18817 preserves type=0 (rejected) vs type=1 (accepted)
        self.assertEqual(self._call(18817, {"server_id": 1001, "type": 0})[38817][0]["type"], 0)
        self.assertEqual(self._call(18817, {"server_id": 1001, "type": 1})[38817][0]["type"], 1)

        # 2) B1-2: 10292 preserves type=0 as pure read-only query (0 disk writes)
        with open(save_path, "rb") as f:
            b0 = f.read()
        r_gz0 = self._call(10292, {"type": 0, "partner": p0_uid, "cost_partner": ""})[30292][0]
        self.assertEqual(r_gz0["type"], 0)
        with open(save_path, "rb") as f:
            self.assertEqual(b0, f.read(), "10292 type=0 must not write disk")

        # 3) B1-3: 10219 preserves state=0 (cancel like) & rejects invalid state=99
        r_z1 = self._call(10219, {"comment_id": "c_test", "state": 1})[30219][0]
        self.assertEqual(r_z1["state"], 1)
        r_z0 = self._call(10219, {"comment_id": "c_test", "state": 0})[30219][0]
        self.assertEqual(r_z0["state"], 0)
        self.assertEqual(r_z0["zan_num"], 0)
        with open(save_path, "rb") as f:
            b_zan = f.read()
        self._call(10219, {"comment_id": "c_test", "state": 99})
        with open(save_path, "rb") as f:
            self.assertEqual(b_zan, f.read(), "10219 invalid state=99 must not write disk")

        # 4) P1-3: Cold-state strict zero save_player check (NO warmup for 11012/20601/16804/17310/13704!)
        import shutil as _shutil
        from unittest import mock as _mock

        cold_uids: list[tuple[str, bool]] = [(f"r19b_cold_fresh_{os.getpid()}", False)]
        src_save = os.path.join(MOCK_DIR, "save_shjtest.json")
        if os.path.isfile(src_save):
            cold_uids.append((f"r19b_cold_vet_{os.getpid()}", True))
        for cuid, is_vet in cold_uids:
            cpath = player_state._save_path(cuid)
            if os.path.exists(cpath):
                os.remove(cpath)
            try:
                if is_vet:
                    _shutil.copyfile(src_save, cpath)
                else:
                    player_state.load_player(cuid)
                csess = _DummySession(cuid)
                with _mock.patch.object(
                    player_state,
                    "save_player",
                    side_effect=AssertionError(f"Cold-state read-only/invalid call wrote disk ({cuid})"),
                ):
                    for cmid, cpl in (
                        (20601, {"type": 1}),
                        (11012, {"msg": 1}),
                        (16804, {"count": 0}),
                        (16804, {"count": -3}),
                        (17310, {"count": 0}),
                        (17310, {"count": -2}),
                        (13704, {"type": 1, "level": "30", "count": -1}),
                        (11408, {"type": 1, "shop_id": "1001", "info": ""}),
                        (16809, {"msg": 1, "shop_id": "", "count": 1}),
                        (19301, {"id": "", "type": 0, "up_num": 0}),
                        (19407, {"type": 1, "com_id": 0}),
                        (17232, {"shenqi_id": 1, "type": 99, "opt": 0}),
                    ):
                        self.dispatch[cmid](csess, proto_schema.encode_by_id(cmid, cpl))
            finally:
                if os.path.exists(cpath):
                    os.remove(cpath)

        # Also verify repeated no-op calls on 10245/10706/18818 trigger 0 save_player
        self._call(10245, {"skinid_list": "2080501"})
        self._call(10706, {"select_state": 1})
        self._call(18818, {"get": 1})
        with _mock.patch.object(
            player_state, "save_player", side_effect=AssertionError("No-op repeat call wrote disk")
        ):
            for mid, pl in (
                (10245, {"skinid_list": "2080501"}),
                (10706, {"select_state": 1}),
                (18818, {"get": 1}),
            ):
                self._call(mid, pl)

        # 4b) P1-1: 10292(type=3) real 'p_xxxx' single & multi fodder UIDs (deployed/locked protected!)
        st_gz = player_state.load_player(self.TEMP_UID)
        t1_list = [
            str(e.get("value", ""))
            for e in ((st_gz.get("teams") or {}).get("1") or {}).get("form_list") or []
            if str(e.get("value", "")) not in ("", "0")
        ]
        gz_target = t1_list[0] if t1_list else p0_uid
        gz_deployed = t1_list[1] if len(t1_list) > 1 else gz_target

        def _seed_gz_fodder(st: dict[str, Any]) -> None:
            for fuid in ("p_9906", "p_9907", "p_9908"):
                st["partners"].append(
                    {"uid": fuid, "cid": 12010105, "level": 1, "star": 0, "qual": 5, "power": 1000, "is_team": 0, "is_lock": 0}
                )
            st["partners"].append(
                {"uid": "p_9909", "cid": 12010105, "level": 1, "star": 0, "qual": 5, "power": 1000, "is_team": 0, "is_lock": 1}
            )

        player_state.mutate_player(self.TEMP_UID, _seed_gz_fodder)
        r_gz_one = self._call(10292, {"type": 3, "partner": gz_target, "cost_partner": "p_9906"})[30292][0]
        self.assertEqual(r_gz_one["add_exp"], 100, "10292(3) must consume single real 'p_9906' UID")
        r_gz_multi = self._call(
            10292, {"type": 3, "partner": gz_target, "cost_partner": f"{gz_deployed}_p_9909_p_9907_p_9908"}
        )[30292][0]
        self.assertEqual(r_gz_multi["add_exp"], 200, "10292(3) must consume both p_9907 & p_9908 while skipping deployed/locked")
        rem_gz_uids = {str(p["uid"]) for p in player_state.load_player(self.TEMP_UID)["partners"]}
        self.assertIn(gz_deployed, rem_gz_uids, "Deployed partner must never be consumed by 10292(3)")
        self.assertIn("p_9909", rem_gz_uids, "Locked partner must never be consumed by 10292(3)")
        self.assertFalse({"p_9906", "p_9907", "p_9908"} & rem_gz_uids)

        # 5) P1-2: 11406 strictly rejects shards (205010101), consumables (203000009), fodder (201000002), currency, cheap boxes
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                player_state.add_item(st, 201000002, 50),
                player_state.add_item(st, 205010101, 20),
                player_state.add_item(st, 203000009, 20),
                player_state.add_item(st, 201000025, 2),
                st.setdefault("currencies", {}).__setitem__("200000003", 5000),
            ),
        )
        jade_before = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"])
        for bad_box in ("205010101", "203000009", "201000002", "200000002", "202000001"):
            with _mock.patch.object(
                player_state, "save_player", side_effect=AssertionError(f"11406 bad box {bad_box} wrote disk")
            ):
                r_bad_box = self._call(11406, {"type": 1, "box_id": bad_box})
                self.assertEqual(r_bad_box[31406][0]["awards"], [], f"11406 must reject non-yuan-box CID {bad_box}")
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"]), jade_before)
        r_bad_type = self._call(11406, {"type": 99, "box_id": "201000025"})
        self.assertEqual(r_bad_type[31406][0]["awards"], [], "11406 must reject invalid type=99")
        r_ok_box = self._call(11406, {"type": 1, "box_id": "201000025"})
        self.assertTrue(r_ok_box[31406][0]["awards"], "11406 must open legitimate Yuan Box 201000025")

        # 5b) P2-1: 17232 requires owned artifact, client reset preview (type=2, opt=1) & client reset exec (type=2, opt=2) + idempotency
        player_state.mutate_player(
            self.TEMP_UID,
            lambda st: (
                st.setdefault("currencies", {}).__setitem__("200000002", 50000),
                st.setdefault("artifact_state", {}).setdefault("owned", []).append("1")
                if "1" not in [str(x) for x in (st.get("artifact_state") or {}).get("owned", [])]
                else None,
            ),
        )
        self._call(17232, {"shenqi_id": 1, "type": 1, "opt": 1})
        self._call(17232, {"shenqi_id": 1, "type": 1, "opt": 1})
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"]), 40000)
        with _mock.patch.object(player_state, "save_player", side_effect=AssertionError("17232 preview wrote disk")):
            r_sj_prev = self._call(17232, {"shenqi_id": 1, "type": 2, "opt": 1})[37232][0]
            self.assertEqual(r_sj_prev["award"], "200000002#10000")
        r_sj_reset = self._call(17232, {"shenqi_id": 1, "type": 2, "opt": 2})[37232][0]
        self.assertEqual(r_sj_reset["id"], 0)
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"]), 50000)
        with _mock.patch.object(player_state, "save_player", side_effect=AssertionError("17232 repeat reset wrote disk")):
            self._call(17232, {"shenqi_id": 1, "type": 2, "opt": 2})
            self._call(17232, {"shenqi_id": 1, "type": 3, "opt": 0})
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000002"]), 50000)

        # 6) B1-10: Reject count/num/up_num <= 0 without deduction
        jade_before = int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"])
        self._call(16804, {"count": 0})
        self._call(16804, {"count": -3})
        self._call(17310, {"count": 0})
        self._call(17310, {"count": -2})
        self.assertEqual(int(player_state.load_player(self.TEMP_UID)["currencies"]["200000003"]), jade_before)
        self.assertEqual(self._call(10241, {"uid": "any_car", "num": 0})[30241][0]["suc"], 0)
        self.assertEqual(self._call(10241, {"uid": "any_car", "num": -5})[30241][0]["suc"], 0)
        self.assertEqual(self._call(17503, {"type": 1, "uid": "any_eq", "num": 0, "untie": []}), {})
        self.assertEqual(self._call(17503, {"type": 1, "uid": "any_eq", "num": -1, "untie": []}), {})
        r_tfb_neg = self._call(13704, {"type": 1, "level": "30", "count": -1})
        self.assertNotIn(50001, r_tfb_neg, "13704 must reject negative count")

        # 7) Free-payment & zero-realname on fresh account (11002 + 11010 + 11150)
        r_chg = self._call(11002, {"id": 102})
        self.assertEqual(r_chg[31002][0]["success"], 1, "Month-card 102 must pass through free on Lv1 account")
        r_ad = self._call(11150, {"params": "free_ad"})
        self.assertIn(50006, r_ad, "11150 must grant ad reward without real ad block")

        # 8) Node protobuf cross-decode of all R19B + rework responses
        b1_samples: list[dict[str, str]] = []
        for req_id, req_pl in (
            (10201, {"msg": 1}),
            (18817, {"server_id": 1001, "type": 0}),
            (10292, {"type": 0, "partner": p0_uid, "cost_partner": ""}),
            (10219, {"comment_id": "c_test", "state": 0}),
            (11406, {"type": 1, "box_id": "205010101"}),
            (11408, {"type": 1, "shop_id": "1001", "info": ""}),
            (20601, {"type": 1}),
            (11012, {"msg": 1}),
            (16804, {"count": 0}),
            (17310, {"count": 0}),
            (13704, {"type": 1, "level": "30", "count": -1}),
            (17232, {"shenqi_id": 1, "type": 2, "opt": 1}),
            (16809, {"msg": 1, "shop_id": "", "count": 1}),
            (16815, {"msg": 1}),
        ):
            for _, pid, raw in self.dispatch[req_id](self.sess, proto_schema.encode_by_id(req_id, req_pl)):
                mname = proto_schema.get_msg_name(pid)
                if mname:
                    b1_samples.append({"name": mname, "b64": base64.b64encode(raw).decode("ascii")})
        node_js = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', fs.readFileSync(payload.pbPath, 'utf8')))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
let n = 0;
for (const s of payload.samples) {
  Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  n++;
}
console.log('NODE_R19B_B1_OK:' + n);
"""
        proc = subprocess.run(
            ["node", "-e", node_js],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": b1_samples}),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node B1 decode failed: {proc.stderr}")
        self.assertIn(f"NODE_R19B_B1_OK:{len(b1_samples)}", proc.stdout)

    def test_03_b2_extreme_5v5_gauntlet_boss_stress_and_node_decode(self) -> None:
        """B2: 5v5 all-faction extreme skills, 3-team gauntlet, 500M/2B HP BOSS 15-round full battle + Node decode."""
        partner_cfg = config_loader.get_table("partnerConfig") or {}
        ps_cfg = config_loader.get_table("passiveSkillConfig") or {}
        buff_cfg = config_loader.get_table("buffConfig") or {}
        prio_map = (config_loader.get_table("fightCurrencyConfig") or {}).get("targe_tpriority", {})
        coeffs = config_loader.get_coefficients()
        shield_bid = battle_engine._resolve_buff_ids(buff_cfg).get("shield", "301023111")

        pool_a = [12020606, 12020506, 12011506, 12010405, 12010106]
        pool_b = [12020706, 12010206, 12020806, 12010207, 12020507]

        def _mk(idx: int, side: int, cid: int, hp: int, atk: int, defense: int, speed: int, **extra: Any) -> Any:
            sp = config_loader.get_partner_combat_spec(cid, level=250, star=12)
            u = battle_engine._make_combat_unit(
                idx=idx, side=side, uid=f"b2_{side}_{idx}", cid=cid, level=250, star=12, spec=sp,
                carry=sp["carry"], max_hp=hp, atk=atk, defense=defense, speed=speed, power=250000,
                partner_cfg=partner_cfg, passive_cfg=ps_cfg,
            )
            for k, v in extra.items():
                setattr(u, k, v)
            return u

        left_ext = [
            _mk(1, 0, pool_a[0], 120000, 18000, 4000, 350, reflect_pct=0.25, death_save_uses=1, death_save_hp_pct=0.2),
            _mk(2, 0, pool_a[1], 110000, 22000, 3500, 380, kill_chase=True, kill_chase_max=2, lifesteal_pct=0.2),
            _mk(3, 0, pool_a[2], 130000, 16000, 4500, 340, rage_on_hit=25, counter_pct=0.35),
            _mk(4, 0, pool_a[3], 100000, 20000, 3000, 360, revive_uses=1, revive_hp_pct=0.4),
            _mk(5, 0, pool_a[4], 115000, 19000, 3200, 370, death_save_uses=1, reflect_pct=0.15),
        ]
        right_ext = [
            _mk(11, 1, pool_b[0], 120000, 18000, 4000, 345, reflect_pct=0.25, death_save_uses=1, death_save_hp_pct=0.2),
            _mk(12, 1, pool_b[1], 110000, 21000, 3500, 375, kill_chase=True, kill_chase_max=2, lifesteal_pct=0.15),
            _mk(13, 1, pool_b[2], 125000, 17000, 4200, 335, rage_on_hit=25, counter_pct=0.35),
            _mk(14, 1, pool_b[3], 105000, 19500, 3100, 355, revive_uses=1, revive_hp_pct=0.4),
            _mk(15, 1, pool_b[4], 115000, 19000, 3300, 365, death_save_uses=1, reflect_pct=0.20),
        ]
        shenqi_cfg = {"activated": [1, 2, 3], "levels": {"1": 60, "2": 50}, "stars": {"1": 6, "2": 5}, "team": {"1": [1, 2, 3]}}

        battles: list[tuple[str, dict[str, Any]]] = []
        # 1) 5v5 all-faction extreme mechanics (seed 202604 specifically reproduces AoE + kill-chase same-target wave!)
        for sd in (202601, 202604, 202609):
            fd = battle_engine._simulate_battle(
                copy.deepcopy(left_ext), copy.deepcopy(right_ext),
                battle_id=999000 + sd % 100, lname="极境道君", rname="极境魔尊", awards=[],
                rng=random.Random(sd), buff_cfg=buff_cfg, priority_map=prio_map, coeffs=coeffs,
                player_shenqi=shenqi_cfg, max_bouts=15,
            )
            battles.append((f"extreme_{sd}", fd))

        # 2) 3-team gauntlet sequential battles
        st_base = player_state.load_player(self.TEMP_UID)
        for tid in (1, 2, 3):
            st_g = copy.deepcopy(st_base)
            cids_l = pool_a if tid != 2 else pool_b
            cids_r = pool_b if tid != 2 else pool_a
            st_g["partners"] = [
                {"uid": f"g_{tid}_{i}", "cid": cid, "level": 180 + tid * 10, "star": 9, "qual": 5, "power": 110000, "is_team": 1}
                for i, cid in enumerate(cids_l)
            ]
            st_g["teams"][str(tid)] = {
                "team_id": tid, "form_id": tid,
                "form_list": [{"key": str(i + 1), "value": f"g_{tid}_{i}"} for i in range(5)],
                "combat": 550000,
            }
            fd_g = battle_engine.solve_generic_battle(
                st_g, enemy_cids=cids_r, fight_type=463, battle_id=463000000 + tid,
                rname=f"八荒三队_{tid}", enemy_target_power=550000, seed=3000 + tid, team_id=tid, write_json=False,
            )
            battles.append((f"gauntlet_{tid}", fd_g))

        # 3) Extreme 500M & 2B HP World/Guild BOSS 15-round full battles
        for lbl, bhp in (("boss_500M", 500_000_000), ("boss_2B", 2_000_000_000)):
            lu = copy.deepcopy(left_ext)
            for u in lu:
                u.max_hp = 500_000
                u.hp = 500_000
                u.atk = 85_000
            boss_u = _mk(12, 1, pool_b[0], bhp, 12000, 4000, 400, reflect_pct=0.05)
            fd_b = battle_engine._simulate_battle(
                lu, [boss_u], battle_id=413999001, lname="讨伐道君", rname=f"混沌魔神_{bhp}",
                awards=[], rng=random.Random(413001), buff_cfg=buff_cfg, priority_map=prio_map, coeffs=coeffs,
                player_shenqi=shenqi_cfg, max_bouts=15,
            )
            tot_hurt = sum(
                int(str(h.get("value", "0")).split("_")[0] or 0)
                for h in (fd_b.get("hurt_value") or [])
                if str(h.get("key", "")).isdigit() and int(h["key"]) < 10
            )
            self.assertGreater(tot_hurt, 0)
            self.assertEqual(boss_u.hp, bhp - tot_hurt, f"{lbl} exact HP loss must equal total player damage")
            battles.append((lbl, fd_b))

        # Strict invariant check + official Node protobuf.min_395f6631.js cross-decode
        pb_samples: list[dict[str, str]] = []
        battle_msg_name = proto_schema.get_msg_name(50001)
        for lbl, fd in battles:
            hp_map: dict[int, int] = {}
            max_map: dict[int, int] = {}
            for u in fd["player_infos"]:
                uidx = int(u["idx"])
                hp_parts = str(u["hp"]).split("_")
                hp_map[uidx] = int(hp_parts[0])
                max_map[uidx] = int(hp_parts[1]) if len(hp_parts) > 1 else hp_map[uidx]
            for wi, w in enumerate(fd["wave_infos"]):
                aa = w["atk_affect"]
                self.assertEqual(aa.get("ext"), [], f"{lbl} W{wi}: non-empty ext")
                self.assertGreaterEqual(int(w.get("sp", 0)), 0)
                atk_idx = int(aa.get("idx", 0) or 0)
                if atk_idx in hp_map:
                    for bstr in (w.get("buffs") or []):
                        bp = str(bstr).split("#")
                        if len(bp) >= 2 and bp[0] != shield_bid:
                            bd = int(float(bp[1]))
                            if bd != 0:
                                hp_map[atk_idx] = max(0, min(max_map[atk_idx], hp_map[atk_idx] + bd))
                seen_atk1: set[int] = set()
                for d in aa["datas"]:
                    d_idx = int(d["idx"])
                    if int(d.get("atk", 1)) == 1:
                        self.assertNotIn(d_idx, seen_atk1, f"{lbl} W{wi}: duplicate atk==1 for idx={d_idx}")
                        seen_atk1.add(d_idx)
                    hp_i = int(d["hp"])
                    self.assertGreaterEqual(hp_i, 0, f"{lbl} W{wi}: negative hp")
                    h_str = str(d["hurt"])
                    self.assertNotIn("nan", h_str.lower())
                    if d_idx in hp_map and "_" in h_str:
                        delta = int(float(h_str.split("_", 1)[1]))
                        if delta < 0:
                            self.assertLessEqual(hp_i, hp_map[d_idx], f"{lbl} W{wi}: dmg increased hp")
                        elif delta > 0:
                            self.assertGreaterEqual(hp_i, hp_map[d_idx], f"{lbl} W{wi}: heal decreased hp")
                        else:
                            self.assertEqual(hp_i, hp_map[d_idx], f"{lbl} W{wi}: zero-delta changed hp")
                        hp_map[d_idx] = hp_i
            pb_samples.append({"name": battle_msg_name, "b64": base64.b64encode(proto_schema.encode_by_id(50001, fd)).decode("ascii")})

        node_b2 = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', fs.readFileSync(payload.pbPath, 'utf8')))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
let n = 0;
for (const s of payload.samples) {
  const m = Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  for (const w of (m.wave_infos || [])) {
    const aa = w.atk_affect || {};
    if ((aa.ext || []).length > 0) throw new Error('non-empty ext');
    const seen = new Set();
    for (const d of (aa.datas || [])) {
      if (Number(d.atk) === 1) {
        if (seen.has(Number(d.idx))) throw new Error('dup atk==1 idx=' + d.idx);
        seen.add(Number(d.idx));
      }
      if (Number.isNaN(Number(d.hp)) || Number(d.hp) < 0) throw new Error('bad hp');
    }
  }
  n++;
}
console.log('NODE_R19B_B2_OK:' + n);
"""
        proc = subprocess.run(
            ["node", "-e", node_b2],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": pb_samples}),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node B2 decode failed: {proc.stderr}")
        self.assertIn(f"NODE_R19B_B2_OK:{len(pb_samples)}", proc.stdout)

    def test_22_r20b_b1_god_beast_skills_and_b2_closure(self) -> None:
        """R20B: B1 god-beast skill parser coverage & 5v5 combat + B2 cold-state zero-disk-write & red-dot sync."""
        sc = config_loader.get_table("skillConfig")
        pc = config_loader.get_table("partnerConfig")
        psc = config_loader.get_table("passiveSkillConfig")

        # 1) B1 skill parser precision & new high-frequency mechanisms
        # 银灵子 天神斩: dispel enemy only (no false self-cleanse) + dispel_bonus_hp_pct
        st_ylz = battle_engine._parse_skill_statuses(sc["300412523"]["effect_dec"])
        self.assertEqual([e["kind"] for e in st_ylz], ["dispel"])
        ex_ylz = battle_engine._parse_skill_combat_extras(sc["300412523"]["effect_dec"])
        self.assertGreater(ex_ylz["dispel_bonus_hp_pct"], 0.0)

        # 羲和 旭日光芒: dr_up + heal_up on allies, no false atk_up
        st_xh = battle_engine._parse_skill_statuses(sc["300409513"]["effect_dec"])
        self.assertIn("dr_up", [e["kind"] for e in st_xh])
        self.assertIn("heal_up", [e["kind"] for e in st_xh])
        self.assertNotIn("atk_up", [e["kind"] for e in st_xh])

        # 玄武 & 九尾狐: spd_up parsed accurately
        st_xw = battle_engine._parse_skill_statuses(sc["300207513"]["effect_dec"])
        self.assertEqual({e["kind"] for e in st_xw}, {"dr_up", "spd_up"})
        st_jwh = battle_engine._parse_skill_statuses(sc["300215523"]["effect_dec"])
        self.assertIn(("spd_up", "ally_hp"), [(e["kind"], e["target"]) for e in st_jwh])
        self.assertIn(("atk_up", "ally_atk"), [(e["kind"], e["target"]) for e in st_jwh])

        # 后羿 射日箭法 (mark) + 封印神箭 (single seal, no duplicate)
        st_hy1 = battle_engine._parse_skill_statuses(sc["300407513"]["effect_dec"])
        self.assertEqual([e["kind"] for e in st_hy1], ["mark"])
        st_hy2 = battle_engine._parse_skill_statuses(sc["300407523"]["effect_dec"])
        self.assertEqual([e["kind"] for e in st_hy2], ["seal"])

        # 蚩尤 灭魂斩 & 旱魃 幽冥风暴: curse detonation (no false curse application)
        ex_cy = battle_engine._parse_skill_combat_extras(sc["300504523"]["effect_dec"])
        self.assertEqual(ex_cy["detonate_kind"], "curse")
        ex_hb = battle_engine._parse_skill_combat_extras(sc["300512523"]["effect_dec"])
        self.assertEqual(ex_hb["detonate_kind"], "curse")

        # 因陀罗 死亡收割 (execute <30%), 齐天大圣 乾坤一击 (split dmg cap), 祝融 熔岩喷射 (status extra hit)
        ex_ydl = battle_engine._parse_skill_combat_extras(sc["300502523"]["effect_dec"])
        self.assertAlmostEqual(ex_ydl["execute_hp_lt"], 0.30, places=2)
        ex_ds = battle_engine._parse_skill_combat_extras(sc["300410523"]["effect_dec"])
        self.assertAlmostEqual(ex_ds["split_dmg_cap"], 3.0, places=2)
        ex_zr = battle_engine._parse_skill_combat_extras(sc["300308523"]["effect_dec"])
        self.assertEqual(ex_zr["status_extra_hit_kind"], "burn")
        self.assertEqual(ex_zr["status_extra_hit_cnt"], 1)

        # 将臣 黑煞剑气 lifesteal + 邪神斩 anti_crit_up; 雨师 crit_down + high_hp_dmg
        ex_jc = battle_engine._parse_skill_combat_extras(sc["300511513"]["effect_dec"])
        self.assertAlmostEqual(ex_jc["skill_lifesteal_pct"], 0.50, places=2)
        st_jc2 = battle_engine._parse_skill_statuses(sc["300511523"]["effect_dec"])
        self.assertIn("anti_crit_up", [e["kind"] for e in st_jc2])
        st_ys = battle_engine._parse_skill_statuses(sc["300205523"]["effect_dec"])
        self.assertIn("crit_down", [e["kind"] for e in st_ys])
        cd_ys = battle_engine._parse_cond_effects(sc["300205523"]["effect_dec"])
        self.assertTrue(any(c["type"] == "high_hp_dmg" for c in cd_ys))

        # 2) Popular god-beast 5v5 battles: strict FightControl invariants + invincible 0-dmg/0-shield + Node protobuf decode
        by_name: dict[str, int] = {}
        for k, row in pc.items():
            if str(k).isdigit() and isinstance(row, dict) and int(row.get("quality", 0) or 0) >= 5 and row.get("skill_group"):
                nm = str(row.get("name", ""))
                if nm not in by_name or int(k) > by_name[nm]:
                    by_name[nm] = int(k)

        st_god = {"role": {"role_name": "道君", "head": 60001312, "head_frame": 60100001, "exp": 0}, "partners": [], "teams": {}}
        left_names = ["后羿", "伏羲", "银灵子", "齐天大圣", "羲和"]
        right_names = ["蚩尤", "因陀罗", "刑天", "旱魃", "骨鲲"]
        st_god["partners"] = [
            {"uid": f"r20_p_{i}", "cid": by_name[nm], "level": 180, "star": 12, "carry": ""}
            for i, nm in enumerate(left_names)
        ]
        st_god["teams"]["1"] = {
            "form_id": 1,
            "form_list": [{"key": sl, "value": f"r20_p_{i}"} for i, sl in enumerate((2, 4, 6, 7, 9))],
        }
        god_fight_1 = battle_engine.solve_generic_battle(
            st_god, [by_name[nm] for nm in right_names],
            fight_type=400, battle_id=40020001, rname="混沌神兽队", seed=20261, enemy_level=180, enemy_star=12,
        )
        god_fight_2 = battle_engine.solve_generic_battle(
            st_god, [by_name[nm] for nm in ["将臣", "石矶", "阎罗", "九尾狐", "玄武"]],
            fight_type=400, battle_id=40020002, rname="冥界四海队", seed=20262, enemy_level=180, enemy_star=12,
        )
        # Ensure emitted wave skill_ids never hit official config.data non-list power_effect entries (FightControl TypeError)
        for fd_chk in (god_fight_1, god_fight_2):
            for w_chk in fd_chk.get("wave_infos", []):
                s_row = sc.get(str(int(w_chk["atk_affect"]["skill_id"]))) or {}
                pe_chk = s_row.get("power_effect")
                self.assertTrue(pe_chk is None or pe_chk == 0 or isinstance(pe_chk, list), f"Unsafe power_effect on {w_chk['atk_affect']['skill_id']}")
        # Verify single_hit_cap_pct parser + cap clamp & invincible zero damage / zero shield loss
        cap_parsed = battle_engine._extract_unit_extended_passives(
            1, 17, {"1": {"skill_group": {"1": {"0": 999999}}}}, {"999999": {"effect_dec": "单次受到的伤害不超过自身生命上限的25%"}}
        )
        self.assertAlmostEqual(cap_parsed["single_hit_cap_pct"], 0.25, places=2)
        luwu_cid = by_name["陆吾"]
        luwu_spec = config_loader.get_partner_combat_spec(luwu_cid, level=150, star=17)
        luwu_unit = battle_engine._make_combat_unit(
            idx=2, side=0, uid="lw_1", cid=luwu_cid, level=150, star=17, spec=luwu_spec,
            carry=luwu_spec["carry"], max_hp=100000, atk=10000, defense=1000, speed=1000, power=50000,
            partner_cfg=pc, passive_cfg=psc,
        )
        luwu_unit.single_hit_cap_pct = float(cap_parsed["single_hit_cap_pct"])
        self.assertAlmostEqual(luwu_unit.single_hit_cap_pct, 0.25, places=2)
        hp_d, abs_d = battle_engine._apply_damage_with_shield(luwu_unit, 80000)
        self.assertEqual(hp_d, 25000)
        self.assertEqual(luwu_unit.hp, 75000)
        luwu_unit.shield_hp = 10000
        luwu_unit.statuses.append({"kind": "invincible", "category": "stat", "buff_id": "304135112", "rounds": 2, "pct": 1.0, "atk_snapshot": 1, "stacks": 1, "source_unit": luwu_unit})
        hp_i, abs_i = battle_engine._apply_damage_with_shield(luwu_unit, 999999)
        self.assertEqual((hp_i, abs_i, luwu_unit.hp, luwu_unit.shield_hp), (0, 0, 75000, 10000))

        # 2b) P1-3: Full-scan ALL passiveSkillConfig entries (esp. 301900117/217/317) -> 0 TypeError
        for ps_id, ps_row in psc.items():
            if not isinstance(ps_row, dict):
                continue
            ps_dec = str(ps_row.get("effect_dec", "") or "")
            ps_int = int(ps_id) if str(ps_id).isdigit() else 0
            battle_engine._parse_opening_auras(ps_dec, skill_id=ps_int)
            battle_engine._parse_cond_effects(ps_dec)
            battle_engine._parse_death_effects(ps_dec)
            battle_engine._parse_ally_death_effects(ps_dec)
            battle_engine._parse_turn_start_passives(ps_dec, skill_id=ps_int)
            battle_engine._parse_on_hit_passives(ps_dec)
            battle_engine._parse_basic_atk_override(ps_dec)
        for aura_id in ("301900117", "301900217", "301900317"):
            self.assertIn(aura_id, psc)
            auras_dr = battle_engine._parse_opening_auras(str(psc[aura_id].get("effect_dec", "")), skill_id=int(aura_id))
            self.assertTrue(any(a["kind"] == "dr_up" and a["pct"] > 0.0 for a in auras_dr), f"{aura_id} must parse dr_up opening aura")

        # Live battle with a unit carrying passive 301900117 opening aura for Node decode
        aura_unit_p = battle_engine._make_combat_unit(
            idx=2, side=0, uid="au_p1", cid=luwu_cid, level=120, star=10, spec=luwu_spec,
            carry=luwu_spec["carry"], max_hp=120000, atk=12000, defense=2000, speed=1100, power=60000,
            partner_cfg=pc, passive_cfg=psc,
        )
        aura_unit_p.opening_auras.extend(
            battle_engine._parse_opening_auras(str(psc["301900117"].get("effect_dec", "")), skill_id=301900117)
        )
        aura_unit_e = battle_engine._make_combat_unit(
            idx=12, side=1, uid="au_e1", cid=by_name["蚩尤"], level=120, star=10,
            spec=config_loader.get_partner_combat_spec(by_name["蚩尤"], level=120, star=10),
            carry=config_loader.get_partner_combat_spec(by_name["蚩尤"], level=120, star=10)["carry"],
            max_hp=90000, atk=10000, defense=1500, speed=950, power=50000,
            partner_cfg=pc, passive_cfg=psc,
        )
        fight_301900117 = battle_engine._simulate_battle(
            [aura_unit_p], [aura_unit_e],
            battle_id=40020117, lname="道君_60001312_60100001_1_0", rname="蚩尤_60000003_60100001_2_0",
            awards=[], rng=random.Random(301900117),
            buff_cfg=config_loader.get_table("buffConfig"),
            priority_map=(config_loader.get_table("fightCurrencyConfig") or {}).get("targe_tpriority", {}),
            coeffs=config_loader.get_coefficients(),
        )
        self.assertGreater(len(fight_301900117.get("wave_infos", [])), 0)

        # 3) P1-2 + P2-2 + P2-3: STRICT unwarmed blank-account 0 save_player verification
        import time
        import mock_ws
        ro_uid = f"r20b_ro_{int(time.time() * 1000) % 100000}"
        ro_path = player_state._save_path(ro_uid)
        mail_30801_raws: list[bytes] = []
        try:
            # Create completely unwarmed default blank account (NO ensure_welfare_period_resets warmup!)
            st_blank = player_state.load_player(ro_uid)
            st_blank.setdefault("welfare", {}).pop("last_reset_day", None)
            st_blank.setdefault("welfare", {}).pop("slot5_reset_month", None)
            st_blank.setdefault("welfare", {}).pop("slot6_reset_month", None)
            st_blank.pop("daily_reset_day", None)
            player_state.save_player(ro_uid, st_blank)
            with open(ro_path, "rb") as _fb:
                raw_before = _fb.read()

            ro_sess = _DummySession(ro_uid)
            h_map: dict[int, Any] = {}
            handlers.register_all(h_map)

            save_spy_calls: list[str] = []
            orig_save_fn = player_state.save_player
            def _spy_save(uid_arg: str, st_arg: dict[str, Any], *a: Any, **kw: Any) -> Any:
                if uid_arg == ro_uid:
                    save_spy_calls.append(uid_arg)
                return orig_save_fn(uid_arg, st_arg, *a, **kw)

            player_state.save_player = _spy_save  # type: ignore[assignment]
            try:
                for req_id, req_dict in (
                    # Pure read-only queries on completely unwarmed blank account
                    (11001, {}),
                    (11005, {}),
                    (11007, {}),
                    (11401, {}),
                    (11901, {}),
                    (15006, {"hurt_id": "ro_wending_1"}),
                    (15117, {"video_id": "ro_kf_1"}),
                    (17315, {"video_id": "ro_kw_1", "type": 1}),
                    (19707, {"video_id": "ro_ct_1"}),
                    # Rejected 0-qty AND unknown positive ID write requests (P2-2)
                    (10602, {"type": 1, "num": 0}),
                    (11402, {"id": 1001, "num": 0, "type": 0}),
                    (11402, {"id": 99999999, "num": 1, "type": 0}),
                    (11404, {"itemid": 200000002, "num": 0}),
                    (11404, {"itemid": 99999999, "num": 1}),
                    (11525, {"cid": 201000001, "item_num": 0}),
                    (11525, {"cid": 99999999, "item_num": 1}),
                    (11575, {"cid_list": ["99999999"]}),
                    (10240, {"car_same_id": "", "skill_ids": []}),
                ):
                    fn_h = h_map[req_id]
                    body = proto_schema.encode_by_id(req_id, req_dict) if req_dict else b""
                    fn_h(ro_sess, body)
            finally:
                player_state.save_player = orig_save_fn  # type: ignore[assignment]

            self.assertEqual(save_spy_calls, [], f"Unwarmed RO queries & unknown-ID/0-qty writes must call save_player 0 times, got {len(save_spy_calls)}")
            with open(ro_path, "rb") as _fa:
                raw_after = _fa.read()
            self.assertEqual(raw_before, raw_after, "Unwarmed RO queries & rejected writes must not touch disk")

            # 4) P2-1 + B2 red-dot instant push checks: 10806 & 10802 -> 30801 with success==1; 11009 -> 31007; 11202 -> 31201; 10602 -> 30601
            player_state.mutate_player(
                ro_uid,
                lambda s: s.setdefault("mails", []).append(
                    {"id": "m_r20b_1", "title": "测试邮件", "content": "hi", "read": 0, "got": 1, "awards": [], "time": int(time.time()), "type": 1}
                ),
            )
            pkts_10806 = h_map[10806](ro_sess, proto_schema.encode_by_id(10806, {"uid": "m_r20b_1"}))
            r_mread = {mid: proto_schema.decode_by_id(mid, b) for _, mid, b in pkts_10806}
            self.assertIn(30801, r_mread, "10806 mail_read must push 30801 to clear mail red dot")
            self.assertEqual(int(r_mread[30801].get("success", 0)), 1, "10806 pushed 30801 must carry success=1")
            mail_30801_raws.extend(b for _, mid, b in pkts_10806 if mid == 30801)

            pkts_10802 = h_map[10802](ro_sess, proto_schema.encode_by_id(10802, {"type": 0}))
            r_mdel = {mid: proto_schema.decode_by_id(mid, b) for _, mid, b in pkts_10802}
            self.assertIn(30801, r_mdel, "10802 mail_del_read must push 30801 when mails deleted")
            self.assertEqual(int(r_mdel[30801].get("success", 0)), 1, "10802 pushed 30801 must carry success=1")
            mail_30801_raws.extend(b for _, mid, b in pkts_10802 if mid == 30801)

            r_dj = {mid: proto_schema.decode_by_id(mid, b) for _, mid, b in h_map[11202](ro_sess, proto_schema.encode_by_id(11202, {"uid": "1"}))}
            self.assertIn(31201, r_dj, "11202 dianjin_get must push 31201 to clear red dot")
            r_card = {mid: proto_schema.decode_by_id(mid, b) for _, mid, b in h_map[11009](ro_sess, b"")}
            self.assertIn(31007, r_card, "11009 charge_card must push 31007 to clear VIP card red dot")
            player_state.mutate_player(ro_uid, lambda s: player_state.modify_currency(s, 200000003, 5000))
            r_rec_pkts = h_map[10602](ro_sess, proto_schema.encode_by_id(10602, {"type": 1, "num": 1}))
            self.assertIn(30601, [mid for _, mid, _ in r_rec_pkts], "10602 recruit_get must push 30601 to sync pity & red dot")

            # 4b) P1-1: Real mock_ws.HANDLERS[10504] delegation records battle_videos on campaign victory
            handlers.register_all(mock_ws.HANDLERS)
            vids_before = set((player_state.load_player(ro_uid).get("battle_videos") or {}).keys())
            pkts_10504 = mock_ws.HANDLERS[10504](ro_sess, proto_schema.encode_by_id(10504, {"type": 1}))
            self.assertIn(50001, [mid for _, mid, _ in pkts_10504])
            st_after_10504 = player_state.load_player(ro_uid)
            vids_after = st_after_10504.get("battle_videos") or {}
            new_vids = set(vids_after.keys()) - vids_before
            self.assertGreater(len(new_vids), 0, "Real mock_ws.HANDLERS[10504] victory must record battle video into battle_videos")
            rec_vid = vids_after[next(iter(new_vids))]
            self.assertEqual(int(rec_vid.get("is_video", 0)), 1)
            self.assertGreater(len(rec_vid.get("wave_infos") or []), 0)
        finally:
            if os.path.exists(ro_path):
                os.remove(ro_path)

        # 5) Node protobuf.min_395f6631.js cross-decode on god-beast battles + 301900117 battle + 30801 (success=1) + B2 pushed packets
        pb_samples_r20: list[dict[str, str]] = []
        battle_msg_name = proto_schema.get_msg_name(50001)
        for fd in (god_fight_1, god_fight_2, fight_301900117):
            pb_samples_r20.append({"name": battle_msg_name, "b64": base64.b64encode(proto_schema.encode_by_id(50001, fd)).decode("ascii")})
        mail_msg_name = proto_schema.get_msg_name(30801)
        for mb in mail_30801_raws:
            pb_samples_r20.append({"name": mail_msg_name, "b64": base64.b64encode(mb).decode("ascii")})
        for _, mid, raw_b in r_rec_pkts:
            nm = proto_schema.get_msg_name(mid)
            if nm:
                pb_samples_r20.append({"name": nm, "b64": base64.b64encode(raw_b).decode("ascii")})
        node_r20 = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', fs.readFileSync(payload.pbPath, 'utf8')))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
let n = 0;
for (const s of payload.samples) {
  const m = Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  if (s.name === 'Res_Fight_Info') {
    for (const w of (m.wave_infos || [])) {
      const aa = w.atk_affect || {};
      if ((aa.ext || []).length > 0) throw new Error('non-empty ext');
      const seen = new Set();
      for (const d of (aa.datas || [])) {
        if (Number(d.atk) === 1) {
          if (seen.has(Number(d.idx))) throw new Error('dup atk==1 idx=' + d.idx);
          seen.add(Number(d.idx));
        }
        if (Number.isNaN(Number(d.hp)) || Number(d.hp) < 0) throw new Error('bad hp');
      }
    }
  } else if (s.name === 'Res_Mail_List') {
    if (Number(m.success) !== 1) throw new Error('30801 success !== 1: ' + m.success);
  }
  n++;
}
console.log('NODE_R20B_OK:' + n);
"""
        proc20 = subprocess.run(
            ["node", "-e", node_r20],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": pb_samples_r20}),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc20.returncode, 0, f"Node R20B decode failed: {proc20.stderr}")
        self.assertIn(f"NODE_R20B_OK:{len(pb_samples_r20)}", proc20.stdout)

    def test_23_r21b_full_codex_skills_curves_and_cold_ro(self) -> None:
        """R21B: 100% full-codex (3*-12*, 3020*, 4010*, 3018*, 3019*) skills + Lv1-60 curve + cold RO 0-write + Node decode."""
        import re
        cfg = config_loader.load_all_tables()
        sc = cfg["skillConfig"]
        psc = cfg["passiveSkillConfig"]
        pc = cfg["partnerConfig"]
        skin_cfg = cfg["partnerSkinConfig"]

        # 1) 0 parser exceptions across ALL 2026 skillConfig & passiveSkillConfig + strict hit-count/regression gates
        sc_hits = 0
        sc_misses: list[tuple[str, str]] = []
        for sid, row in sc.items():
            dec = battle_engine._main_effect_clause((row or {}).get("effect_dec", ""))
            st = battle_engine._parse_skill_statuses(dec)
            cd = battle_engine._parse_cond_effects(dec)
            ex = battle_engine._parse_skill_combat_extras(dec)
            cp, _ = battle_engine._parse_combo_spec(dec)
            battle_engine._refine_skill_targeting(dec, "single", 1)
            if dec and dec != "0" and not dec.isdigit() and sid.startswith(("3001", "3002", "3003", "3004", "3005", "3020", "4010", "5000")):
                cleaned = re.sub(r"对[^，,。；;]*?造成[^，,。；;]*?(?:伤害|点伤害)", "", dec)
                cleaned = re.sub(r"(?:为|给)?[^，,。；;]*?(?:回复|恢复|治疗)[^，,。；;]*?(?:生命值?|血量)", "", cleaned)
                cleaned = re.sub(r"该技能必定命中目标?", "", cleaned)
                cleaned = re.sub(r"[，,。；;、\s]", "", cleaned)
                has_hit = bool(st or cd or cp > 0 or any(v for v in ex.values() if v) or not cleaned)
                if has_hit:
                    sc_hits += 1
                else:
                    sc_misses.append((sid, dec))
        self.assertGreaterEqual(sc_hits, 2320)
        self.assertLessEqual(len(sc_misses), 37, f"Unexpected active skill misses: {sc_misses[:10]}")

        psc_hits = 0
        for pid, row in psc.items():
            dec = battle_engine._main_effect_clause((row or {}).get("effect_dec", ""))
            if not dec or dec == "0":
                continue
            dummy_pc = {"1": {"skill_group": {"1": {"0": int(pid)}}}}
            ph, conds, deaths, adeaths, auras = battle_engine._extract_unit_passives(1, 99, dummy_pc, psc)
            ext = battle_engine._extract_unit_extended_passives(1, 99, dummy_pc, psc)
            hook_hit = any(v > 0 for k, v in ph.items() if k not in ("kill_chase_max", "combo_max"))
            ext_hit = any(bool(v) for v in ext.values())
            if pid.startswith(("3011", "3012", "3013", "3014", "3015", "3018", "3019")):
                has_attr = isinstance((row or {}).get("attribute"), dict) and len((row or {}).get("attribute")) > 0
                if hook_hit or conds or deaths or adeaths or auras or ext_hit or has_attr:
                    psc_hits += 1
        self.assertGreaterEqual(psc_hits, 1300)

        # 2) Full-spectrum mixed battle: 3*/4*/5*+ beasts + Artifact 4010* + GuardBeast 3020* + Talent 3018* + Car 3019*
        def _find_cid(name_sub: str, min_q: int = 3) -> int:
            for k, v in sorted(pc.items(), reverse=True):
                if str(k).isdigit() and name_sub in str(v.get("name", "")) and int(v.get("quality", 0) or 0) >= min_q and v.get("skill_group"):
                    return int(k)
            return 12020712

        cids_a = [_find_cid("乘黄", 3), _find_cid("林中仙女", 4), _find_cid("犀渠", 4), _find_cid("夔牛", 4), _find_cid("昊天", 4)]
        cids_b = [_find_cid("雷灵", 5), _find_cid("玄蜂", 5), _find_cid("朱雀", 5), _find_cid("因陀罗", 5), _find_cid("后羿", 5)]
        st_mix = {
            "role": {"role_name": "全谱实测", "level": 60, "exp": 1000, "head": 60001312, "head_frame": 60100001},
            "partners": [
                {"uid": f"m_{i}", "cid": cid, "level": 120, "star": 10, "is_team": 1}
                for i, cid in enumerate(cids_a)
            ],
            "teams": {"1": {"form_id": 2, "form_list": [{"key": s, "value": f"m_{i}"} for i, s in enumerate((2, 4, 6, 7, 9))]}},
            "partner_talents": {f"m_{i}": {"series": 1, "level": 10, "star": 2, "skills": [11112, 12112]} for i in range(5)},
            "partner_cars": {f"m_{i}": f"mc_{i}" for i in range(5)},
            "bag": [{"uid": f"mc_{i}", "cid": 207114100, "cuid": f"m_{i}", "skills": [301900113, 301900115, 301900118]} for i in range(5)],
            "shenqi": {"unlocked": [1, 2], "active_id": 1, "levels": {"1": 10}, "stars": {"1": 3}},
            "holy_beast": {"beasts": [{"id": hb, "lv": 30, "star": 5, "activation": 1} for hb in (1, 2, 5, 12)], "team": ["1", "2", "5", "12"]},
        }
        fd_mix = battle_engine.solve_generic_battle(
            st_mix, cids_b, fight_type=2, battle_id=98210, enemy_scale=1.45, enemy_level=130, enemy_star=10, seed=2121, guarantee_win=False
        )
        waves_mix = fd_mix.get("wave_infos") or []
        self.assertGreater(len(waves_mix), 10)
        self.assertTrue(any(401000000 <= int(w["atk_affect"]["skill_id"]) < 402000000 for w in waves_mix), "Artifact 4010* skill must fire on bout >= 3")

        # 3) B2 Smooth Campaign Stage 1..200 curve & DailyFB config open power
        p_u_sim = battle_engine._build_player_units(st_mix, skin_cfg)
        e_st1 = battle_engine._build_enemy_units(1, p_u_sim, skin_cfg, stage_lv=1)
        e_st100 = battle_engine._build_enemy_units(100, p_u_sim, skin_cfg, stage_lv=37)
        e_st200 = battle_engine._build_enemy_units(200, p_u_sim, skin_cfg, stage_lv=71)
        self.assertLess(e_st1[0].level, 15, "Stage 1 enemy must not be Lv55")
        self.assertLess(e_st1[0].level, e_st100[0].level)
        self.assertLess(e_st100[0].level, e_st200[0].level)
        self.assertLess(sum(u.power for u in e_st1), sum(u.power for u in e_st200))

        # 4) B2 Cold-state 0-disk-write verification across all newly hardened RO/empty-write handlers + 12604 video record
        h_map: dict[int, Any] = {}
        handlers.register_all(h_map)
        ro_uid = f"r21b_cold_{os.getpid()}"
        ro_path = player_state._save_path(ro_uid)
        cold_doc = {
            "uid": ro_uid,
            "role": {
                "player_id": "109921", "role_name": "冷态校验", "sex": 1, "career": 1,
                "level": 35, "exp": 0, "vip_level": 1, "vip_exp": 100,
                "head": 60001312, "head_frame": 60100001, "say_frame": 60400001,
                "title_id": 0, "main_bg": 0, "fb_id": 401010005,
                "first_rolecamp": 1, "open_day": 1, "world_level": 35, "server_id": 1,
            },
            "currencies": {"200000002": 100000, "200000003": 5000, "200000009": 50000},
            "bag": [],
            "partners": [{"uid": "p_1", "cid": 12010212, "level": 35, "star": 5, "is_team": 1, "power": 25000}],
            "teams": {"1": {"team_id": 1, "form_id": 1, "form_list": [{"key": "2", "value": "p_1"}], "combat": 25000, "jialiid": 0}},
            "tower": {"floor": 1, "max_floor": 1, "today_counts": 0, "buy_counts": 0},
        }
        try:
            with open(ro_path, "w", encoding="utf-8") as _f:
                json.dump(cold_doc, _f, ensure_ascii=False)
            with open(ro_path, "rb") as _fb:
                raw_before = _fb.read()
            ro_sess = _DummySession(ro_uid)
            save_calls: list[str] = []
            orig_save = player_state.save_player

            def _spy(uid_arg: str, st_arg: dict[str, Any], *a: Any, **kw: Any) -> Any:
                save_calls.append(uid_arg)
                return orig_save(uid_arg, st_arg, *a, **kw)

            player_state.save_player = _spy  # type: ignore[assignment]
            try:
                for mid, body_d in (
                    (10506, None),
                    (10513, {"id": 999999999}),
                    (11604, {"towerid": 10001, "challengetype": 2}),
                    (11902, None),
                    (12302, None),
                    (12304, None),
                    (13101, None),
                    (14401, None),
                    (14409, None),
                    (15001, None),
                    (17302, None),
                    (17303, None),
                    (18201, None),
                    (18203, None),
                ):
                    b_in = proto_schema.encode_by_id(mid, body_d) if body_d else b""
                    h_map[mid](ro_sess, b_in)
            finally:
                player_state.save_player = orig_save  # type: ignore[assignment]
            self.assertEqual(save_calls, [], f"R21B cold RO & noop handlers must never save to disk: {save_calls}")
            with open(ro_path, "rb") as _fa:
                self.assertEqual(raw_before, _fa.read())

            # 12604 daoguan friend spar records battle_videos
            h_map[12604](ro_sess, proto_schema.encode_by_id(12604, {"tyepnum": 0, "playerid": "npc_100002", "uid": "dg_fp_1"}))
            vids_12604 = player_state.load_player(ro_uid).get("battle_videos") or {}
            self.assertGreater(len(vids_12604), 0, "12604 must record playable battle video")
        finally:
            if os.path.exists(ro_path):
                os.remove(ro_path)

        # 5) Official Node protobuf.min_395f6631.js cross-decode of R21B mixed battle
        pb_samples_r21 = [
            {"name": proto_schema.get_msg_name(50001), "b64": base64.b64encode(proto_schema.encode_by_id(50001, fd_mix)).decode("ascii")}
        ]
        node_r21 = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', fs.readFileSync(payload.pbPath, 'utf8')))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
let n = 0;
for (const s of payload.samples) {
  const m = Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  for (const w of (m.wave_infos || [])) {
    const aa = w.atk_affect || {};
    if ((aa.ext || []).length > 0) throw new Error('non-empty ext');
    const seen = new Set();
    for (const d of (aa.datas || [])) {
      if (Number(d.atk) === 1) {
        if (seen.has(Number(d.idx))) throw new Error('dup atk==1');
        seen.add(Number(d.idx));
      }
      if (Number.isNaN(Number(d.hp)) || Number(d.hp) < 0) throw new Error('bad hp');
    }
  }
  n++;
}
console.log('NODE_R21B_OK:' + n);
"""
        proc21 = subprocess.run(
            ["node", "-e", node_r21],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": pb_samples_r21}),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc21.returncode, 0, f"Node R21B decode failed: {proc21.stderr}")
        self.assertIn("NODE_R21B_OK:1", proc21.stdout)

    def test_24_r21b_review_1p0_4p1_rework(self) -> None:
        """R21B review rework: P0-1 cross-day RO 0-save + P1-1 fb_id guard + P1-2 regen empty-wave + P1-3 skip_next_turn revive + P1-4 blood_burst shield/revive + Node decode."""
        import time as _t
        cfg = config_loader.load_all_tables()
        buff_cfg = cfg["buffConfig"]
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        prio = cfg["fightCurrencyConfig"].get("targe_tpriority", {})
        coeffs = config_loader.get_coefficients()
        h_map: dict[int, Any] = {}
        handlers.register_all(h_map)

        def _assert_exact_hp_ledger(fd: dict[str, Any], label: str) -> None:
            cur_hp: dict[int, int] = {}
            max_hp: dict[int, int] = {}
            for f in (fd.get("player_infos") or []):
                fidx = int(f["idx"])
                raw_hp = str(f.get("hp", f.get("max_hp", "0")))
                if "_" in raw_hp:
                    hp_parts = raw_hp.split("_")
                    cur_hp[fidx] = int(hp_parts[0])
                    max_hp[fidx] = int(hp_parts[1]) if len(hp_parts) > 1 and hp_parts[1].isdigit() else cur_hp[fidx]
                else:
                    cur_hp[fidx] = int(raw_hp)
                    max_hp[fidx] = int(f.get("max_hp", cur_hp[fidx]))
            shield_bid = str(buff_ids["shield"])
            for wi, w in enumerate(fd.get("wave_infos") or []):
                aa = w["atk_affect"]
                self.assertEqual(aa.get("ext"), [], f"{label} wave {wi} non-empty ext")
                a_idx = int(aa["idx"])
                for btag in (w.get("buffs") or []):
                    parts = str(btag).split("#")
                    if len(parts) >= 2 and parts[0] != shield_bid:
                        try:
                            dv = int(parts[1])
                        except ValueError:
                            dv = 0
                        if dv < 0:
                            cur_hp[a_idx] = max(0, cur_hp[a_idx] + dv)
                        elif dv > 0:
                            cur_hp[a_idx] = min(max_hp[a_idx], cur_hp[a_idx] + dv)
                seen_atk1: set[int] = set()
                for d in (aa.get("datas") or []):
                    uidx = int(d["idx"])
                    hp = int(d["hp"])
                    self.assertGreaterEqual(hp, 0, f"{label} wave {wi} negative hp")
                    self.assertLessEqual(hp, max_hp[uidx], f"{label} wave {wi} hp > max_hp")
                    if int(d["atk"]) == 1:
                        self.assertNotIn(uidx, seen_atk1, f"{label} wave {wi} dup atk==1 idx={uidx}")
                        seen_atk1.add(uidx)
                    hurt = str(d["hurt"])
                    if hurt.startswith(("903_-", "904_-", "905_-")):
                        dmg_v = int(hurt.split("_", 1)[1])
                        self.assertEqual(hp, max(0, cur_hp[uidx] + dmg_v), f"{label} wave {wi} dmg HP gap idx={uidx}: cur={cur_hp[uidx]} hurt={hurt} got={hp}")
                    elif hurt.startswith(("906_", "907_")):
                        heal_v = int(hurt.split("_", 1)[1])
                        self.assertEqual(hp, min(max_hp[uidx], cur_hp[uidx] + heal_v), f"{label} wave {wi} heal HP gap idx={uidx}: cur={cur_hp[uidx]} hurt={hurt} got={hp}")
                    elif hurt == "903_0" or hurt == "901_0":
                        self.assertEqual(hp, cur_hp[uidx], f"{label} wave {wi} 0-dmg HP jump idx={uidx}: cur={cur_hp[uidx]} got={hp}")
                    cur_hp[uidx] = hp

        # --- P0-1: Real save_shjtest.json clone with cross-day daily_reset_day="2020-01-01" & pve_reset_date="2020-01-01" -> 0 save_player calls ---
        p0_uid = f"r21b_p0_xday_{os.getpid()}"
        p0_path = player_state._save_path(p0_uid)
        with open(REAL_SAVE_PATH, "r", encoding="utf-8") as _rf:
            real_clone = json.load(_rf)
        real_clone["uid"] = p0_uid
        real_clone["daily_reset_day"] = "2020-01-01"
        real_clone["pve_reset_date"] = "2020-01-01"
        real_clone.setdefault("adventure", {}).setdefault("pass_awards_claimed", []).append("401010001")
        try:
            with open(p0_path, "w", encoding="utf-8") as _wf:
                json.dump(real_clone, _wf, ensure_ascii=False)
            with open(p0_path, "rb") as _rb:
                raw_xday_before = _rb.read()
            p0_sess = _DummySession(p0_uid)
            orig_save = player_state.save_player

            def _forbid_save(u: str, st: dict[str, Any], *a: Any, **kw: Any) -> Any:
                raise AssertionError(f"P0-1 violation: save_player called unexpectedly for {u}")

            player_state.save_player = _forbid_save  # type: ignore[assignment]
            try:
                # 10506 dispatch query on cross-day real save
                h_map[10506](p0_sess, b"")
                # 10513 invalid ID AND duplicate claimed ID on cross-day real save
                h_map[10513](p0_sess, proto_schema.encode_by_id(10513, {"id": 999999999}))
                h_map[10513](p0_sess, proto_schema.encode_by_id(10513, {"id": 401010001}))
            finally:
                player_state.save_player = orig_save  # type: ignore[assignment]
            with open(p0_path, "rb") as _ra:
                self.assertEqual(raw_xday_before, _ra.read(), "P0-1 cross-day 10506/10513 must not touch disk")

            # Also verify 11604 (0 sweeps) with daily_reset_day="2020-01-01" & pve_reset_date=today does 0 save_player calls
            real_clone["pve_reset_date"] = _t.strftime("%Y-%m-%d", _t.localtime())
            real_clone.setdefault("tower", {})["today_counts"] = 0
            with open(p0_path, "w", encoding="utf-8") as _wf2:
                json.dump(real_clone, _wf2, ensure_ascii=False)
            with open(p0_path, "rb") as _rb2:
                raw_tw_before = _rb2.read()
            player_state.save_player = _forbid_save  # type: ignore[assignment]
            try:
                h_map[11604](p0_sess, proto_schema.encode_by_id(11604, {"towerid": 10001, "challengetype": 2}))
            finally:
                player_state.save_player = orig_save  # type: ignore[assignment]
            with open(p0_path, "rb") as _ra2:
                self.assertEqual(raw_tw_before, _ra2.read(), "P0-1 11604 0-sweep reject must not touch disk")
        finally:
            if os.path.exists(p0_path):
                os.remove(p0_path)

        # --- P1-1: solve_campaign_battle never raises KeyError on invalid/negative/huge fb_id ---
        pb_rework_samples: list[dict[str, str]] = []
        msg_50001 = proto_schema.get_msg_name(50001)
        for bad_fb in (0, -1, 999999999):
            st_bad = copy.deepcopy(real_clone)
            st_bad["role"]["fb_id"] = bad_fb
            fd_bad = battle_engine.solve_campaign_battle(st_bad, write_json=False, seed=2110 + abs(bad_fb) % 97)
            self.assertGreater(len(fd_bad.get("wave_infos") or []), 0, f"bad fb_id={bad_fb} must produce waves")
            _assert_exact_hp_ledger(fd_bad, f"p1_1_fb_{bad_fb}")
            pb_rework_samples.append({"name": msg_50001, "b64": base64.b64encode(proto_schema.encode_by_id(50001, fd_bad)).decode("ascii")})

        def _mk_unit(idx: int, side: int, *, hp: int = 10000, max_hp: int = 10000, atk: int = 1000, spd: int = 200) -> battle_engine.CombatUnit:
            return battle_engine.CombatUnit(
                idx=idx, side=side, uid=f"u_{idx}", cid=12010212, name=f"U{idx}",
                camp=1, orienta=1, level=50, star=5, carry="1020501",
                max_hp=max_hp, hp=hp, atk=atk, defense=200, speed=spd, power=50000,
                atk_id=300101101, active_skills=[],
            )

        # --- P1-2: turn_end_regen_pct on stunned turn AND empty main wave emits exact 906_ wave with 0 HP gap ---
        # Case A: faster enemy hits & stuns player -> player is stunned on its turn and triggers turn_end_regen_pct=0.10
        u_stun = _mk_unit(2, 0, hp=10000, max_hp=10000, atk=100, spd=100)
        u_stun.turn_end_regen_pct = 0.10
        battle_engine._attach_status(u_stun, kind="stun", category="control", buff_id=buff_ids["stun"], rounds=1, pct=0.0, atk_snapshot=100, source_unit=u_stun, buff_cfg=buff_cfg)
        e_dummy = _mk_unit(12, 1, hp=50000, max_hp=50000, atk=2000, spd=300)
        fd_p12a = battle_engine._simulate_battle([u_stun], [e_dummy], battle_id=98241, lname="L", rname="R", awards=[], rng=random.Random(212), buff_cfg=buff_cfg, priority_map=prio, coeffs=coeffs, guarantee_win=False, max_bouts=1)
        _assert_exact_hp_ledger(fd_p12a, "p1_2_stun_regen")
        self.assertTrue(
            any(int(d["idx"]) == 2 and str(d["hurt"]).startswith("906_") for w in fd_p12a["wave_infos"] for d in w["atk_affect"]["datas"]),
            "P1-2: stunned actor with turn_end_regen_pct must emit 906_ heal wave",
        )
        pb_rework_samples.append({"name": msg_50001, "b64": base64.b64encode(proto_schema.encode_by_id(50001, fd_p12a)).decode("ascii")})

        # Case B: faster enemy injures player -> player uses 0-dmg/0-heal empty-main-wave skill and triggers turn_end_regen_pct=0.10
        u_empty = _mk_unit(2, 0, hp=10000, max_hp=10000, atk=500, spd=100)
        u_empty.turn_end_regen_pct = 0.10
        u_empty.active_skills = [{"skill_id": 300101101, "release_round": 1, "cooldown": 1, "dmg_mul": 0.0, "heal_mul": 0.0, "target_mode": "single", "max_targets": 1, "effect_dec": ""}]
        e_dummy2 = _mk_unit(12, 1, hp=50000, max_hp=50000, atk=2000, spd=300)
        fd_p12b = battle_engine._simulate_battle([u_empty], [e_dummy2], battle_id=98242, lname="L", rname="R", awards=[], rng=random.Random(213), buff_cfg=buff_cfg, priority_map=prio, coeffs=coeffs, guarantee_win=False, max_bouts=1)
        _assert_exact_hp_ledger(fd_p12b, "p1_2_empty_wave_regen")
        self.assertTrue(
            any(int(d["idx"]) == 2 and str(d["hurt"]).startswith("906_") for w in fd_p12b["wave_infos"] for d in w["atk_affect"]["datas"]),
            "P1-2: empty main wave with turn_end_regen_pct must still flush 906_ heal wave",
        )
        pb_rework_samples.append({"name": msg_50001, "b64": base64.b64encode(proto_schema.encode_by_id(50001, fd_p12b)).decode("ascii")})

        # --- P1-3: skip_next_turn + lethal DoT self-revive emits 605 nirvana buff + 906 heal with 0 HP gap ---
        u_skip = _mk_unit(2, 0, hp=2000, max_hp=2000, atk=500, spd=300)
        u_skip.skip_next_turn = True
        u_skip.revive_pct = 0.30
        e_burn = _mk_unit(12, 1, hp=50000, max_hp=50000, atk=8000, spd=100)
        battle_engine._attach_status(u_skip, kind="burn", category="dot", buff_id=buff_ids["burn"], rounds=2, pct=0.50, atk_snapshot=8000, source_unit=e_burn, buff_cfg=buff_cfg)
        fd_p13 = battle_engine._simulate_battle([u_skip], [e_burn], battle_id=98243, lname="L", rname="R", awards=[], rng=random.Random(214), buff_cfg=buff_cfg, priority_map=prio, coeffs=coeffs, guarantee_win=False, max_bouts=1)
        _assert_exact_hp_ledger(fd_p13, "p1_3_skip_dot_revive")
        nirv_bid = str(buff_ids["nirvana"])
        self.assertTrue(
            any(
                int(d["idx"]) == 2
                and str(d["hurt"]).startswith("906_")
                and any(str(b).startswith(f"{nirv_bid}#") for b in (d.get("buffs") or []))
                for w in fd_p13["wave_infos"]
                for d in w["atk_affect"]["datas"]
            ),
            "P1-3: skip_next_turn + lethal DoT revive must emit 906_ heal and nirvana (605) buff tag",
        )
        pb_rework_samples.append({"name": msg_50001, "b64": base64.b64encode(proto_schema.encode_by_id(50001, fd_p13)).decode("ascii")})

        # --- P1-4: blood_burst hits shielded enemy (shield tag), lethal reviver (atk=2 + 906 + 605), and invincible enemy (0 dmg) ---
        u_bb = _mk_unit(2, 0, hp=50000, max_hp=50000, atk=10, spd=300)
        u_bb.on_attack_passives = [{"action": "blood_burst", "prob": 1.0, "pct": 0.10}]  # 5000 dmg burst
        e_shield = _mk_unit(12, 1, hp=30000, max_hp=30000, atk=10, spd=100)
        battle_engine._grant_shield(e_shield, shield_amt=4000, buff_id=buff_ids["shield"], rounds=2, caster=e_shield)
        e_rev = _mk_unit(14, 1, hp=3000, max_hp=3000, atk=10, spd=90)
        e_rev.revive_pct = 0.35
        e_inv = _mk_unit(16, 1, hp=20000, max_hp=20000, atk=10, spd=80)
        battle_engine._attach_status(e_inv, kind="invincible", category="stat", buff_id=buff_ids["invincible"], rounds=2, pct=1.0, atk_snapshot=10, source_unit=e_inv, buff_cfg=buff_cfg)
        fd_p14 = battle_engine._simulate_battle([u_bb], [e_shield, e_rev, e_inv], battle_id=98244, lname="L", rname="R", awards=[], rng=random.Random(215), buff_cfg=buff_cfg, priority_map=prio, coeffs=coeffs, guarantee_win=False, max_bouts=1)
        _assert_exact_hp_ledger(fd_p14, "p1_4_blood_burst")
        shield_bid = str(buff_ids["shield"])
        all_datas_p14 = [d for w in fd_p14["wave_infos"] for d in w["atk_affect"]["datas"]]
        self.assertTrue(
            any(int(d["idx"]) == 12 and any(str(b).startswith(f"{shield_bid}#-") for b in (d.get("buffs") or [])) for d in all_datas_p14),
            "P1-4: blood_burst hitting shielded enemy must emit shield absorption tag",
        )
        self.assertTrue(
            any(int(d["idx"]) == 14 and int(d["atk"]) == 2 and str(d["hurt"]).startswith("906_") and any(str(b).startswith(f"{nirv_bid}#") for b in (d.get("buffs") or [])) for d in all_datas_p14),
            "P1-4: blood_burst lethal hit on reviver must trigger revive (atk=2, 906_, 605 nirvana)",
        )
        self.assertEqual(e_inv.hp, 20000, "P1-4: blood_burst must deal 0 damage to invincible enemy")
        pb_rework_samples.append({"name": msg_50001, "b64": base64.b64encode(proto_schema.encode_by_id(50001, fd_p14)).decode("ascii")})

        # --- Official Node protobuf.min_395f6631.js cross-decode of all 7 rework battle samples ---
        node_rw = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', fs.readFileSync(payload.pbPath, 'utf8')))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
let n = 0;
for (const s of payload.samples) {
  const m = Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  for (const w of (m.wave_infos || [])) {
    const aa = w.atk_affect || {};
    if ((aa.ext || []).length > 0) throw new Error('non-empty ext');
    const seen = new Set();
    for (const d of (aa.datas || [])) {
      if (Number(d.atk) === 1) {
        if (seen.has(Number(d.idx))) throw new Error('dup atk==1');
        seen.add(Number(d.idx));
      }
      if (Number.isNaN(Number(d.hp)) || Number(d.hp) < 0) throw new Error('bad hp');
    }
  }
  n++;
}
console.log('NODE_R21B_RW_OK:' + n);
"""
        proc_rw = subprocess.run(
            ["node", "-e", node_rw],
            input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": pb_rework_samples}),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc_rw.returncode, 0, f"Node R21B rework decode failed: {proc_rw.stderr}")
        self.assertIn(f"NODE_R21B_RW_OK:{len(pb_rework_samples)}", proc_rw.stdout)

    def test_25_r22b_b1_100_battle_full_598_codex_fuzz_and_node_decode(self) -> None:
        """R22B B1: 100-battle 5v5 fuzz covering all 598 partnerConfig cids + 6 artifacts + 12 holy beasts + 6 formations + talents/cars + HoT non-double-count + 20-battle Node decode."""
        import math
        import re as _re

        cfg = config_loader.load_all_tables()
        pc = cfg["partnerConfig"]
        psc = cfg["passiveSkillConfig"]
        ptsc = cfg["partnerTalentSkillConfig"]
        buff_cfg = cfg["buffConfig"]
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        prio = cfg["fightCurrencyConfig"].get("targe_tpriority", {})
        coeffs = config_loader.get_coefficients()

        all_cids = sorted(int(k) for k in pc.keys() if str(k).isdigit())
        self.assertEqual(len(all_cids), 2201)
        talent_ids = sorted(int(k) for k in ptsc.keys() if str(k).isdigit())
        car_skill_ids = sorted(int(k) for k in psc.keys() if str(k).startswith("3019"))
        shield_bid = str(buff_ids["shield"])
        hurt_re = _re.compile(r"^(90[1-7])_(-?\d+)$")

        def _assert_finite(obj: Any, path: str) -> None:
            if isinstance(obj, float):
                self.assertTrue(math.isfinite(obj), f"Non-finite float at {path}: {obj}")
            elif isinstance(obj, dict):
                for k, v in obj.items():
                    _assert_finite(v, f"{path}.{k}")
            elif isinstance(obj, list):
                for i, v in enumerate(obj):
                    _assert_finite(v, f"{path}[{i}]")

        def _assert_full_battle_ledger(fd: dict[str, Any], label: str) -> None:
            _assert_finite(fd, label)
            pinfos = fd.get("player_infos") or []
            self.assertGreater(len(pinfos), 0, f"{label}: empty player_infos")
            cur_hp: dict[int, int] = {}
            max_hp: dict[int, int] = {}
            for f in pinfos:
                fidx = int(f["idx"])
                raw_hp = str(f.get("hp", f.get("max_hp", "0")))
                if "_" in raw_hp:
                    parts = raw_hp.split("_")
                    cur_hp[fidx] = int(parts[0])
                    max_hp[fidx] = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else cur_hp[fidx]
                else:
                    cur_hp[fidx] = int(raw_hp)
                    max_hp[fidx] = int(f.get("max_hp", cur_hp[fidx]))
                self.assertGreaterEqual(cur_hp[fidx], 0)
                self.assertLessEqual(cur_hp[fidx], max_hp[fidx])
            waves = fd.get("wave_infos") or []
            self.assertGreater(len(waves), 0, f"{label}: empty wave_infos")
            for wi, w in enumerate(waves):
                aa = w["atk_affect"]
                self.assertEqual(aa.get("ext"), [], f"{label} w{wi} non-empty ext")
                a_idx = int(aa["idx"])
                for btag in (w.get("buffs") or []):
                    self.assertNotIn("#-0#", str(btag), f"{label} w{wi} ugly #-0# in {btag}")
                    parts = str(btag).split("#")
                    if len(parts) >= 2 and parts[0] != shield_bid:
                        try:
                            dv = int(parts[1])
                        except ValueError:
                            dv = 0
                        if dv < 0:
                            cur_hp[a_idx] = max(0, cur_hp[a_idx] + dv)
                        elif dv > 0:
                            cur_hp[a_idx] = min(max_hp[a_idx], cur_hp[a_idx] + dv)
                seen_atk1: set[int] = set()
                for di, d in enumerate(aa.get("datas") or []):
                    uidx = int(d["idx"])
                    atk_v = int(d.get("atk", 0))
                    self.assertGreaterEqual(atk_v, 1, f"{label} w{wi} d{di} atk<1")
                    if atk_v == 1:
                        self.assertNotIn(uidx, seen_atk1, f"{label} w{wi} d{di} dup atk==1 idx={uidx}")
                        seen_atk1.add(uidx)
                    hp = int(d["hp"])
                    self.assertGreaterEqual(hp, 0, f"{label} w{wi} d{di} negative hp")
                    self.assertLessEqual(hp, max_hp[uidx], f"{label} w{wi} d{di} hp>max_hp")
                    hurt = str(d["hurt"])
                    m = hurt_re.match(hurt)
                    self.assertIsNotNone(m, f"{label} w{wi} d{di} invalid hurt={hurt}")
                    assert m is not None
                    code, vs = m.group(1), m.group(2)
                    self.assertNotEqual(vs, "-0", f"{label} w{wi} d{di} ugly -0 in {hurt}")
                    val = int(vs)
                    if code in ("902", "903", "904", "905"):
                        self.assertEqual(hp, max(0, cur_hp[uidx] + val), f"{label} w{wi} d{di} DMG gap idx={uidx} cur={cur_hp[uidx]} hurt={hurt} got={hp}")
                    elif code in ("906", "907"):
                        self.assertEqual(hp, min(max_hp[uidx], cur_hp[uidx] + val), f"{label} w{wi} d{di} HEAL gap idx={uidx} cur={cur_hp[uidx]} hurt={hurt} got={hp}")
                    elif code == "901":
                        self.assertEqual(hp, cur_hp[uidx], f"{label} w{wi} d{di} DODGE gap")
                    cur_hp[uidx] = hp

        # Targeted unit regression for R22B HoT regen non-double-count (faster enemy injures u_hot first, then HoT ticks via wave.buffs without duplicate 906_ in datas)
        u_hot = battle_engine.CombatUnit(
            idx=2, side=0, uid="u_hot", cid=12010212, name="HoT",
            camp=1, orienta=1, level=50, star=5, carry="1020501",
            max_hp=20000, hp=20000, atk=1000, defense=200, speed=100, power=50000,
            atk_id=300101101, active_skills=[],
        )
        e_hot = battle_engine.CombatUnit(
            idx=12, side=1, uid="e_hot", cid=12010212, name="Dummy",
            camp=2, orienta=1, level=50, star=5, carry="1020501",
            max_hp=50000, hp=50000, atk=3000, defense=200, speed=300, power=50000,
            atk_id=300101101, active_skills=[],
        )
        battle_engine._attach_status(u_hot, kind="regen", category="hot", buff_id=buff_ids["regen"], rounds=2, pct=0.50, atk_snapshot=2000, source_unit=u_hot, buff_cfg=buff_cfg)
        fd_hot = battle_engine._simulate_battle([u_hot], [e_hot], battle_id=98251, lname="L", rname="R", awards=[], rng=random.Random(2251), buff_cfg=buff_cfg, priority_map=prio, coeffs=coeffs, guarantee_win=False, max_bouts=2)
        _assert_full_battle_ledger(fd_hot, "r22b_hot_non_double_count")
        self.assertGreater(u_hot.heal_done, 0)

        # Multi-battle 5v5 fuzzing guaranteeing 100% coverage of all 2201 partnerConfig cids + 6 artifacts + 12 holy beasts + 6 formations
        rng = random.Random(20262201)
        pool = list(all_cids)
        rng.shuffle(pool)
        n_battles = max(100, (len(all_cids) + 9) // 10)
        while len(pool) < n_battles * 10:
            pool.append(rng.choice(all_cids))

        seen_cids: set[int] = set()
        seen_arts: set[int] = set()
        seen_hbs: set[int] = set()
        seen_forms: set[int] = set()
        battle_records: list[tuple[int, str, dict[str, Any]]] = []

        for bi in range(n_battles):
            p_cids = pool[bi * 10 : bi * 10 + 5]
            e_cids = pool[bi * 10 + 5 : bi * 10 + 10]
            seen_cids.update(p_cids)
            seen_cids.update(e_cids)
            form_id = (bi % 6) + 1
            art_id = (bi % 6) + 1
            hb_ids = [((bi * 2 + j) % 12) + 1 for j in range(3)]
            seen_forms.add(form_id)
            seen_arts.add(art_id)
            seen_hbs.update(hb_ids)
            lv = rng.choice([20, 60, 120, 200])
            star = rng.choice([5, 8, 12])
            slots = rng.sample([1, 2, 3, 4, 5, 6, 7, 8, 9], 5)
            partners, talents, cars, bag = [], {}, {}, []
            for idx_i, cid in enumerate(p_cids):
                uid = f"f22_{bi}_{idx_i}"
                partners.append({"uid": uid, "cid": cid, "level": lv, "star": star, "is_team": 1})
                talents[uid] = {"series": rng.randint(1, 3), "level": 10, "star": 2, "skills": rng.sample(talent_ids, 3)}
                cu = f"fc22_{bi}_{idx_i}"
                cars[uid] = cu
                bag.append({"uid": cu, "cid": 207114100, "cuid": uid, "skills": rng.sample(car_skill_ids, 3)})
            st = {
                "role": {"role_name": f"压测{bi}", "level": lv, "exp": bi * 10, "head": 60001312, "head_frame": 60100001},
                "partners": partners,
                "teams": {"1": {"form_id": form_id, "form_list": [{"key": slots[i], "value": f"f22_{bi}_{i}"} for i in range(5)]}},
                "partner_talents": talents,
                "partner_cars": cars,
                "bag": bag,
                "shenqi": {"unlocked": [art_id], "active_id": art_id, "levels": {str(art_id): 10}, "stars": {str(art_id): 3}},
                "holy_beast": {"beasts": [{"id": hb, "lv": 30, "star": 4, "activation": 1} for hb in hb_ids], "team": [str(hb) for hb in hb_ids]},
            }
            fd = battle_engine.solve_generic_battle(
                st, e_cids, fight_type=2, battle_id=99200 + bi,
                enemy_scale=rng.uniform(0.85, 1.35), enemy_level=lv, enemy_star=star,
                seed=22200 + bi, guarantee_win=False,
            )
            _assert_full_battle_ledger(fd, f"r22b_fuzz_{bi}")
            battle_records.append((len(fd.get("wave_infos") or []), f"r22b_fuzz_{bi}", fd))

        self.assertEqual(len(seen_cids), 2201)
        self.assertEqual(len(seen_arts), 6)
        self.assertEqual(len(seen_hbs), 12)
        self.assertEqual(len(seen_forms), 6)

        # Official Node protobuf.min_395f6631.js cross-decode on top 20 most complex fuzz battles
        top20 = sorted(battle_records, key=lambda x: x[0], reverse=True)[:20]
        raw_pkts = [(tag, proto_schema.encode_by_id(50001, fd)) for _, tag, fd in top20]
        _node_cross_decode_50001(self, raw_pkts)

    def test_26_r22b_b2_30day_cross_period_simulation_and_storage_bounds(self) -> None:
        """R22B B2: Day 1->31 + Feb28/Mar1 + Apr30/May1 simulation verifying daily/weekly/monthly resets, cold RO 0-save, 0 power drift, and bounded videos/records/fog."""
        import datetime
        import time as _t
        from unittest import mock as _umock
        import mock_ws

        all_h: dict[int, Any] = dict(mock_ws.HANDLERS)
        handlers.register_all(all_h)
        sim_uid = f"r22b_unit_30d_{os.getpid()}"
        sim_path = player_state._save_path(sim_uid)
        if os.path.exists(sim_path):
            os.remove(sim_path)

        blank_state: dict[str, Any] = {
            "uid": sim_uid,
            "role": {
                "player_id": "109922", "role_name": "长周期单测", "sex": 1, "career": 1,
                "level": 1, "exp": 0, "vip_level": 0, "vip_exp": 0,
                "head": 60001312, "head_frame": 60100001, "say_frame": 60400001,
                "title_id": 0, "main_bg": 0, "fb_id": 401010001,
                "first_rolecamp": 1, "open_day": 1, "world_level": 1, "server_id": 1,
            },
            "currencies": {"200000002": 0, "200000003": 0, "200000009": 0, "200000006": 0, "200000007": 0},
            "bag": [], "partners": [],
            "teams": {"1": {"team_id": 1, "form_id": 1, "form_list": [], "combat": 0, "jialiid": 0}},
            "partner_equips": {}, "partner_cars": {}, "partner_skins": {},
            "partner_haveall": [], "partner_fetters": [], "mails": [],
            "recruit": {}, "shop": {}, "welfare": {},
            "tower": {"floor": 1, "max_floor": 1, "today_counts": 2, "buy_counts": 0, "claimed_awards": []},
            "arena": {"score": 1000, "rank": 100, "free_times": 5, "buy_times": 0, "opponents": [], "records": [], "claimed_scores": [], "liked_ids": []},
            "daily_fb": {"used": {}, "buy": {}, "max_stage": {}},
            "last_guaji_time": 1000,
        }
        sim_sess = _DummySession(sim_uid)

        def _call(mid: int, payload: dict[str, Any] | None = None) -> dict[int, list[dict[str, Any]]]:
            raw = proto_schema.encode_by_id(mid, payload or {}) if payload is not None else b""
            pkts = all_h[mid](sim_sess, raw) or []
            out: dict[int, list[dict[str, Any]]] = {}
            for _k, oid, ob in pkts:
                nm = proto_schema.get_msg_name(oid)
                out.setdefault(oid, []).append(proto_schema.decode_msg(nm, ob) if nm else {})
            return out

        real_localtime = _t.localtime
        real_strftime = _t.strftime
        sim_dates = [
            datetime.datetime(2026, 12, 15, 10, 0, 0) + datetime.timedelta(days=d) for d in range(31)
        ] + [
            datetime.datetime(2027, 2, 28, 10, 0, 0),
            datetime.datetime(2027, 3, 1, 10, 0, 0),
            datetime.datetime(2027, 4, 30, 10, 0, 0),
            datetime.datetime(2027, 5, 1, 10, 0, 0),
        ]
        cur_dt = [sim_dates[0]]

        class _FakeDate(datetime.date):
            @classmethod
            def today(cls) -> datetime.date:
                d = cur_dt[0]
                return cls(d.year, d.month, d.day)

        def _fake_time() -> float:
            return cur_dt[0].timestamp()

        def _fake_localtime(secs: float | None = None) -> _t.struct_time:
            return cur_dt[0].timetuple() if secs is None else real_localtime(secs)

        def _fake_strftime(fmt: str, t: Any = None) -> str:
            return real_strftime(fmt, cur_dt[0].timetuple()) if t is None else real_strftime(fmt, t)

        try:
            with open(sim_path, "w", encoding="utf-8") as _f:
                json.dump(blank_state, _f, ensure_ascii=False)

            prev_week = ""
            prev_month = ""
            weekly_done = False
            monthly_done = False

            with (
                _umock.patch("datetime.date", _FakeDate),
                _umock.patch("time.time", side_effect=_fake_time),
                _umock.patch("time.localtime", side_effect=_fake_localtime),
                _umock.patch("time.strftime", side_effect=_fake_strftime),
            ):
                for day_i, dt in enumerate(sim_dates, 1):
                    cur_dt[0] = dt
                    iso = dt.isocalendar()
                    wkey = f"{iso.year}-W{iso.week:02d}"
                    mkey = dt.strftime("%Y-%m")
                    new_week = bool(prev_week and wkey != prev_week)
                    new_month = bool(prev_month and mkey != prev_month)

                    # Cross-day cold RO zero-disk-write check every morning
                    if day_i >= 2:
                        orig_save = player_state.save_player
                        def _forbid(u: str, st: dict[str, Any], *a: Any, **kw: Any) -> Any:
                            raise AssertionError(f"Day {day_i} cold RO unexpectedly saved {u}")
                        player_state.save_player = _forbid  # type: ignore[assignment]
                        try:
                            for mid, pl in ((10506, None), (10513, {"id": 999999999}), (11902, None), (13101, None), (15001, None), (16815, None), (18201, None)):
                                _call(mid, pl)
                        finally:
                            player_state.save_player = orig_save  # type: ignore[assignment]

                    if day_i == 1:
                        _call(10602, {"type": 1, "num": 1})
                        for cid in (1, 317, 102, 199, 120, 121, 302, 301, 624):
                            self.assertEqual(int(_call(11002, {"id": cid})[31002][0]["success"]), 1)
                        self.assertEqual(int(_call(11002, {"id": 302})[31002][0]["success"]), 0)
                        self.assertEqual(int(_call(11002, {"id": 624})[31002][0]["success"]), 0)
                        player_state.mutate_player(
                            sim_uid,
                            lambda s: (
                                player_state.modify_currency(s, 200000007, 500000),
                                player_state.add_item(s, 203005202, 50000),
                            ),
                        )
                        _call(10602, {"type": 1, "num": 10})
                        st1 = player_state.load_player(sim_uid)
                        top5 = sorted(st1["partners"], key=lambda p: -int(p.get("power", 0)))[:5]
                        fl = [{"key": str(sl), "value": str(p["uid"])} for sl, p in zip((2, 4, 6, 7, 9), top5)]
                        player_state.mutate_player(sim_uid, lambda s: (s["teams"]["1"].__setitem__("form_list", fl), player_state.recompute_all_powers(s)))

                    if new_month:
                        gc = str(_call(11005, {"msg": 1})[31005][0]["get_count"]).split("_")
                        self.assertIn("6#1#0", gc)
                        self.assertEqual(int(_call(11002, {"id": 302})[31002][0]["success"]), 1)
                        self.assertEqual(int(_call(11002, {"id": 624})[31002][0]["success"]), 1)
                        self.assertEqual(int(_call(11002, {"id": 302})[31002][0]["success"]), 0)
                        monthly_done = False

                    if new_week:
                        weekly_done = False

                    # Daily welfare + duplicate blocks
                    self.assertEqual(int(_call(11004, {"msg": 1, "type": 1})[31004][0]["success"]), 1)
                    self.assertEqual(int(_call(11004, {"msg": 1, "type": 1})[31004][0]["success"]), 0)
                    self.assertEqual(int(_call(11009, {"msg": 1})[31009][0]["success"]), 1)
                    self.assertEqual(int(_call(11009, {"msg": 1})[31009][0]["success"]), 0)
                    self.assertIn(50006, _call(11202, {"uid": "1"}))

                    # Daily/Weekly/Monthly shop resets & limit blocks
                    self.assertEqual(int(_call(11402, {"id": 1010008, "num": 1, "type": 1})[31402][0]["success"]), 1)
                    self.assertEqual(int(_call(11402, {"id": 1010008, "num": 1, "type": 1})[31402][0]["success"]), 0)
                    if not weekly_done:
                        self.assertEqual(int(_call(11402, {"id": 1033014, "num": 1, "type": 1})[31402][0]["success"]), 1)
                        weekly_done = True
                    self.assertEqual(int(_call(11402, {"id": 1033014, "num": 1, "type": 1})[31402][0]["success"]), 0)
                    if not monthly_done:
                        self.assertEqual(int(_call(11402, {"id": 1041014, "num": 10, "type": 1})[31402][0]["success"]), 1)
                        monthly_done = True
                    self.assertEqual(int(_call(11402, {"id": 1041014, "num": 1, "type": 1})[31402][0]["success"]), 0)

                    # Combat + Mist + WanJie + Batch Sacrifice bounds
                    _call(16614, {"times": 2})
                    _call(16307, {"type": 2, "playerid": "wj_npc_2"})
                    if day_i in (1, 7, 15, 22, 30, 35):
                        self.assertIn(50001, _call(10504, {"type": 1}))
                        self.assertIn(50001, _call(11907, {"counts": 1, "playid": "npc_arena_1"}))
                        _call(10602, {"type": 1, "num": 10})
                        _call(10712, {"type": 2})

                    prev_week = wkey
                    prev_month = mkey

            # Verify final bounds, 0 negative currencies, 0 power drift
            st_fin = player_state.load_player(sim_uid)
            vids = st_fin.get("battle_videos") or {}
            self.assertLessEqual(len(vids), 20, f"battle_videos unbounded: {len(vids)}")
            self.assertTrue(all(int(v.get("is_video", 0)) == 1 for v in vids.values()))
            self.assertLessEqual(len((st_fin.get("wanjie") or {}).get("records") or []), 20)
            self.assertLessEqual(len((st_fin.get("mist") or {}).get("fog_cleared") or []), 50)
            for ck, cv in (st_fin.get("currencies") or {}).items():
                self.assertGreaterEqual(int(cv), 0, f"Negative currency {ck}={cv}")
            st_chk = copy.deepcopy(st_fin)
            player_state.recompute_all_powers(st_chk)
            self.assertEqual(int(st_fin["teams"]["1"]["combat"]), int(st_chk["teams"]["1"]["combat"]))
        finally:
            if os.path.exists(sim_path):
                os.remove(sim_path)

    def test_27_r22b_review_3p1_2p2_rework(self) -> None:
        """R22B review rework: P1-1 HoT single 906_ truth, P1-2 no backward merge across dmg, P1-3 dirty mist 16614/16615, P2-1 wanjie 50001.uid==mvid, P2-2 invalid player cid fallback + Node decode."""
        import re as _re
        import mock_ws

        cfg = config_loader.load_all_tables()
        pc = cfg["partnerConfig"]
        buff_cfg = cfg["buffConfig"]
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        prio = cfg["fightCurrencyConfig"].get("targe_tpriority", {})
        coeffs = config_loader.get_coefficients()
        shield_bid = str(buff_ids["shield"])
        regen_bid = str(buff_ids["regen"])
        hurt_re = _re.compile(r"^(90[1-7])_(-?\d+)$")

        def _assert_ledger(fd: dict[str, Any], label: str) -> None:
            cur_hp: dict[int, int] = {}
            max_hp: dict[int, int] = {}
            for f in (fd.get("player_infos") or []):
                fidx = int(f["idx"])
                raw_hp = str(f.get("hp", f.get("max_hp", "0")))
                parts = raw_hp.split("_")
                cur_hp[fidx] = int(parts[0])
                max_hp[fidx] = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else cur_hp[fidx]
            for wi, w in enumerate(fd.get("wave_infos") or []):
                aa = w["atk_affect"]
                self.assertEqual(aa.get("ext"), [], f"{label} w{wi} non-empty ext")
                a_idx = int(aa["idx"])
                for btag in (w.get("buffs") or []):
                    self.assertNotIn("#-0#", str(btag))
                    parts = str(btag).split("#")
                    if len(parts) >= 2 and parts[0] != shield_bid:
                        try:
                            dv = int(parts[1])
                        except ValueError:
                            dv = 0
                        if dv < 0:
                            cur_hp[a_idx] = max(0, cur_hp[a_idx] + dv)
                        elif dv > 0:
                            cur_hp[a_idx] = min(max_hp[a_idx], cur_hp[a_idx] + dv)
                seen_atk1: set[int] = set()
                for di, d in enumerate(aa.get("datas") or []):
                    uidx = int(d["idx"])
                    atk_v = int(d.get("atk", 0))
                    self.assertGreaterEqual(atk_v, 1)
                    if atk_v == 1:
                        self.assertNotIn(uidx, seen_atk1, f"{label} w{wi} dup atk==1 idx={uidx}")
                        seen_atk1.add(uidx)
                    hp = int(d["hp"])
                    self.assertGreaterEqual(hp, 0)
                    self.assertLessEqual(hp, max_hp[uidx])
                    hurt = str(d["hurt"])
                    m = hurt_re.match(hurt)
                    self.assertIsNotNone(m, f"{label} w{wi} d{di} bad hurt {hurt}")
                    assert m is not None
                    code, vs = m.group(1), m.group(2)
                    self.assertNotEqual(vs, "-0")
                    val = int(vs)
                    if code in ("902", "903", "904", "905"):
                        self.assertEqual(hp, max(0, cur_hp[uidx] + val), f"{label} w{wi} d{di} DMG gap idx={uidx} cur={cur_hp[uidx]} hurt={hurt} got={hp}")
                    elif code in ("906", "907"):
                        self.assertEqual(hp, min(max_hp[uidx], cur_hp[uidx] + val), f"{label} w{wi} d{di} HEAL gap idx={uidx} cur={cur_hp[uidx]} hurt={hurt} got={hp}")
                    elif code == "901":
                        self.assertEqual(hp, cur_hp[uidx])
                    cur_hp[uidx] = hp

        def _mk(idx: int, side: int, *, hp: int = 20000, atk: int = 1000, spd: int = 200) -> battle_engine.CombatUnit:
            return battle_engine.CombatUnit(
                idx=idx, side=side, uid=f"rw_{idx}", cid=12010212, name=f"RW{idx}",
                camp=1 if side == 0 else 2, orienta=1, level=50, star=5, carry="1020501",
                max_hp=hp, hp=hp, atk=atk, defense=200, speed=spd, power=50000,
                atk_id=300101101, active_skills=[],
            )

        node_pkts: list[tuple[str, bytes]] = []

        # --- P1-1: HoT regen emits single 906_ heal in datas (normal, stunned, and HoT+DoT order) and NEVER in wave.buffs ---
        # Case A: Normal turn HoT
        u_hot_n = _mk(2, 0, hp=20000, atk=1000, spd=100)
        e_fast_n = _mk(12, 1, hp=50000, atk=4000, spd=300)
        battle_engine._attach_status(u_hot_n, kind="regen", category="hot", buff_id=buff_ids["regen"], rounds=2, pct=0.50, atk_snapshot=2000, source_unit=u_hot_n, buff_cfg=buff_cfg)
        fd_hot_n = battle_engine._simulate_battle([u_hot_n], [e_fast_n], battle_id=98271, lname="L", rname="R", awards=[], rng=random.Random(2271), buff_cfg=buff_cfg, priority_map=prio, coeffs=coeffs, guarantee_win=False, max_bouts=2)
        _assert_ledger(fd_hot_n, "p1_1_hot_normal")
        self.assertTrue(any(int(d["idx"]) == 2 and str(d["hurt"]).startswith("906_") for w in fd_hot_n["wave_infos"] for d in w["atk_affect"]["datas"]), "P1-1: normal HoT must emit 906_ heal in datas")
        self.assertFalse(any(str(b).startswith(f"{regen_bid}#") for w in fd_hot_n["wave_infos"] for b in (w.get("buffs") or [])), "P1-1: HoT must NOT duplicate in wave.buffs")
        node_pkts.append(("p1_1_hot_normal", proto_schema.encode_by_id(50001, fd_hot_n)))

        # Case B: Stunned turn HoT
        u_hot_s = _mk(2, 0, hp=20000, atk=1000, spd=100)
        e_fast_s = _mk(12, 1, hp=50000, atk=4000, spd=300)
        battle_engine._attach_status(u_hot_s, kind="regen", category="hot", buff_id=buff_ids["regen"], rounds=2, pct=0.50, atk_snapshot=2000, source_unit=u_hot_s, buff_cfg=buff_cfg)
        battle_engine._attach_status(u_hot_s, kind="stun", category="control", buff_id=buff_ids["stun"], rounds=1, pct=0.0, atk_snapshot=100, source_unit=e_fast_s, buff_cfg=buff_cfg)
        fd_hot_s = battle_engine._simulate_battle([u_hot_s], [e_fast_s], battle_id=98272, lname="L", rname="R", awards=[], rng=random.Random(2272), buff_cfg=buff_cfg, priority_map=prio, coeffs=coeffs, guarantee_win=False, max_bouts=1)
        _assert_ledger(fd_hot_s, "p1_1_hot_stunned")
        self.assertTrue(any(int(d["idx"]) == 2 and str(d["hurt"]).startswith("906_") for w in fd_hot_s["wave_infos"] for d in w["atk_affect"]["datas"]), "P1-1: stunned HoT must emit 906_ heal in datas")
        self.assertFalse(any(str(b).startswith(f"{regen_bid}#") for w in fd_hot_s["wave_infos"] for b in (w.get("buffs") or [])), "P1-1: stunned HoT must NOT duplicate in wave.buffs")
        node_pkts.append(("p1_1_hot_stunned", proto_schema.encode_by_id(50001, fd_hot_s)))

        # Case C: HoT attached BEFORE DoT on full-HP actor -> DoT runs first (wave.buffs), HoT runs second (datas 906_), 0 HP gap
        u_hd = _mk(2, 0, hp=10000, atk=1000, spd=300)
        e_hd = _mk(12, 1, hp=50000, atk=5000, spd=100)
        battle_engine._attach_status(u_hd, kind="regen", category="hot", buff_id=buff_ids["regen"], rounds=2, pct=0.30, atk_snapshot=3000, source_unit=u_hd, buff_cfg=buff_cfg)
        battle_engine._attach_status(u_hd, kind="burn", category="dot", buff_id=buff_ids["burn"], rounds=2, pct=0.50, atk_snapshot=5000, source_unit=e_hd, buff_cfg=buff_cfg)
        fd_hd = battle_engine._simulate_battle([u_hd], [e_hd], battle_id=98273, lname="L", rname="R", awards=[], rng=random.Random(2273), buff_cfg=buff_cfg, priority_map=prio, coeffs=coeffs, guarantee_win=False, max_bouts=1)
        _assert_ledger(fd_hd, "p1_1_hot_plus_dot")
        node_pkts.append(("p1_1_hot_plus_dot", proto_schema.encode_by_id(50001, fd_hd)))

        # --- P1-2: _merge_same_wave_atk1_datas never merges backward across intervening damage ---
        seq_raw = [
            {"idx": 12, "hurt": "903_0", "buffs": [f"{shield_bid}#-2000#1#12"], "atk": 1, "hp": 5000},
            {"idx": 12, "hurt": "903_-4999", "buffs": [], "atk": 1, "hp": 1},
            {"idx": 12, "hurt": "903_0", "buffs": [f"{buff_ids['atk_down']}#0#2#2"], "atk": 1, "hp": 1},
        ]
        merged_seq = battle_engine._merge_same_wave_atk1_datas(seq_raw)
        self.assertEqual(len(merged_seq), 3, f"P1-2: trailing 903_0 must NOT merge backward across 903_-4999: {merged_seq}")
        self.assertEqual([int(r["hp"]) for r in merged_seq], [5000, 1, 1])
        self.assertEqual([int(r["atk"]) for r in merged_seq], [1, 2, 3])
        self.assertEqual([str(r["hurt"]) for r in merged_seq], ["903_0", "903_-4999", "903_0"])

        # Full multi-hit shield + death_lock battle verification
        u_multi = _mk(2, 0, hp=50000, atk=12000, spd=300)
        u_multi.combo_prob = 1.0
        u_multi.combo_max = 3
        e_dl = _mk(12, 1, hp=5000, atk=100, spd=100)
        e_dl.death_lock_max = 1
        battle_engine._grant_shield(e_dl, shield_amt=30000, buff_id=buff_ids["shield"], rounds=2, caster=e_dl)
        fd_p12 = battle_engine._simulate_battle([u_multi], [e_dl], battle_id=98274, lname="L", rname="R", awards=[], rng=random.Random(2274), buff_cfg=buff_cfg, priority_map=prio, coeffs=coeffs, guarantee_win=False, max_bouts=2)
        _assert_ledger(fd_p12, "p1_2_multihit_shield_deathlock")
        node_pkts.append(("p1_2_multihit_shield_deathlock", proto_schema.encode_by_id(50001, fd_p12)))

        # --- P1-3 & P2-1: Dirty mist 16614/16615 + 25x WanJie 16307 50001.uid == mvid in battle_videos ---
        all_h: dict[int, Any] = dict(mock_ws.HANDLERS)
        handlers.register_all(all_h)
        rw_uid = f"r22b_rw_{os.getpid()}"
        rw_path = player_state._save_path(rw_uid)
        rw_sess = _DummySession(rw_uid)
        with open(REAL_SAVE_PATH, "r", encoding="utf-8") as _rf:
            rw_doc = json.load(_rf)
        rw_doc["uid"] = rw_uid
        try:
            with open(rw_path, "w", encoding="utf-8") as _wf:
                json.dump(rw_doc, _wf, ensure_ascii=False)

            dirty_mists: list[Any] = [
                None,
                "corrupt_mist_string",
                12345,
                {
                    "power": "²",
                    "fog_cleared": 99999,
                    "search_count": "²",
                    "swept_count": "not_a_number",
                    "hunt_times": "²",
                    "fog_map": None,
                    "events": ["²", "bad", None, {}, 2],
                    "map_id": "bad",
                    "area": "²",
                },
                {
                    "power": 80,
                    "fog_cleared": "not_a_list",
                    "fog_map": ["not_a_dict"],
                    "events": "not_a_list",
                    "search_count": None,
                    "swept_count": "²",
                },
            ]
            for dm in dirty_mists:
                player_state.mutate_player(rw_uid, lambda s, m=dm: s.__setitem__("mist", copy.deepcopy(m)))
                p_16614 = all_h[16614](rw_sess, proto_schema.encode_by_id(16614, {"times": 2}))
                self.assertIn(36614, [oid for _, oid, _ in p_16614])
                st_m1 = player_state.load_player(rw_uid)["mist"]
                self.assertIsInstance(st_m1, dict)
                self.assertIsInstance(st_m1["fog_cleared"], list)
                self.assertLessEqual(len(st_m1["fog_cleared"]), 50)
                self.assertIsInstance(st_m1["fog_map"], dict)
                self.assertTrue(all(isinstance(x, int) for x in st_m1["events"]))

                player_state.mutate_player(rw_uid, lambda s, m=dm: s.__setitem__("mist", copy.deepcopy(m)))
                p_16615 = all_h[16615](rw_sess, proto_schema.encode_by_id(16615, {"type": 1}))
                self.assertIn(36614, [oid for _, oid, _ in p_16615])
                st_m2 = player_state.load_player(rw_uid)["mist"]
                self.assertIsInstance(st_m2, dict)
                self.assertIsInstance(st_m2["fog_cleared"], list)
                self.assertLessEqual(len(st_m2["fog_cleared"]), 50)
                self.assertIsInstance(st_m2["fog_map"], dict)

            # P2-1: 25 consecutive WanJie fights -> 50001.uid == wanjie.records[-1]["mvid"] & present in battle_videos
            player_state.mutate_player(rw_uid, lambda s: s.setdefault("wanjie", {}).__setitem__("uses", 50))
            last_50001_raw = b""
            for wi_cnt in range(25):
                pkts_wj = all_h[16307](rw_sess, proto_schema.encode_by_id(16307, {"type": 2, "playerid": "wj_npc_2"}))
                raw_50001 = next(ob for _, oid, ob in pkts_wj if oid == 50001)
                last_50001_raw = raw_50001
                dec_wj = proto_schema.decode_by_id(50001, raw_50001)
                st_wj = player_state.load_player(rw_uid)
                vids = st_wj.get("battle_videos") or {}
                recs = (st_wj.get("wanjie") or {}).get("records") or []
                self.assertLessEqual(len(vids), 20)
                self.assertLessEqual(len(recs), 20)
                self.assertEqual(str(dec_wj.get("uid", "")), str(recs[-1]["mvid"]), f"P2-1 mismatch on fight #{wi_cnt + 1}")
                self.assertIn(str(dec_wj.get("uid", "")), vids, f"P2-1 uid missing in battle_videos on fight #{wi_cnt + 1}")
                self.assertEqual(int(vids[str(dec_wj["uid"])].get("is_video", 0)), 1)
            node_pkts.append(("p2_1_wanjie_25th", last_50001_raw))
        finally:
            if os.path.exists(rw_path):
                os.remove(rw_path)

        # --- P2-2: Invalid player partner cid falls back to valid partnerConfig cid in player_infos ---
        st_bad_cid = {
            "role": {"role_name": "非法ID测试", "level": 30, "exp": 100, "head": 60001312, "head_frame": 60100001, "fb_id": 401010001},
            "partners": [
                {"uid": "bad_1", "cid": 99999999, "level": 30, "star": 5, "is_team": 1},
                {"uid": "bad_2", "cid": 0, "level": 30, "star": 5, "is_team": 1},
                {"uid": "bad_3", "cid": -5, "level": 30, "star": 5, "is_team": 1},
            ],
            "teams": {"1": {"form_id": 1, "form_list": [{"key": 2, "value": "bad_1"}, {"key": 4, "value": "bad_2"}, {"key": 6, "value": "bad_3"}]}},
        }
        fd_bad_cid = battle_engine.solve_generic_battle(st_bad_cid, [12020712, 12011012], fight_type=2, battle_id=98275, seed=2275, guarantee_win=False)
        _assert_ledger(fd_bad_cid, "p2_2_invalid_player_cid")
        for pinfo in fd_bad_cid["player_infos"]:
            self.assertIn(str(int(pinfo["cid"])), pc, f"P2-2: player_infos cid={pinfo['cid']} missing in partnerConfig!")
        node_pkts.append(("p2_2_invalid_player_cid", proto_schema.encode_by_id(50001, fd_bad_cid)))

        _node_cross_decode_50001(self, node_pkts)

    def test_29_r23b_b1_pve_pvp_config_squads_awards_videos_and_cold_zero_save(self) -> None:
        """R23B B1: Verify PVE/PVP dynamic squads, config awards, 50001 uid==vid, populated reports, dirty-save immunity, and cold cross-day 0-save."""
        import base64
        import copy
        import json
        import subprocess
        import time as _t
        import mock_ws

        all_h: dict[int, Any] = dict(mock_ws.HANDLERS)
        handlers.register_all(all_h)

        uid = f"r23b_b1_{os.getpid()}"
        path = player_state._save_path(uid)
        sess = _DummySession(uid)
        with open(REAL_SAVE_PATH, "r", encoding="utf-8") as rf:
            base_doc = json.load(rf)
        base_doc["uid"] = uid

        def _reset(mut=None) -> dict[str, Any]:
            doc = copy.deepcopy(base_doc)
            if mut:
                mut(doc)
            with open(path, "w", encoding="utf-8") as wf:
                json.dump(doc, wf, ensure_ascii=False)
            return doc

        def _assert_zero_save(mid: int, payload: dict[str, Any], label: str) -> list[tuple[str, int, bytes]]:
            orig_save = player_state.save_player
            saves = [0]

            def _trap(*a: Any, **kw: Any) -> Any:
                saves[0] += 1
                return orig_save(*a, **kw)

            player_state.save_player = _trap  # type: ignore[assignment]
            try:
                out = all_h[mid](sess, proto_schema.encode_by_id(mid, payload))
            finally:
                player_state.save_player = orig_save  # type: ignore[assignment]
            self.assertEqual(saves[0], 0, f"B1 cold 0-save violated for {label} ({mid})")
            return out

        proto_samples: list[dict[str, str]] = []
        try:
            # 1. Cold cross-day 0-save checks across B1 PVE & PVP read/reject handlers
            def _make_cold(d: dict[str, Any]) -> None:
                d["daily_reset_day"] = "2020-01-01"
                d["pve_reset_date"] = "2020-01-01"
                d.setdefault("welfare", {})["last_reset_day"] = "2020-01-01"
                d.setdefault("king_war", {}).update({"saiqu": 1, "type": 2, "sign": 1})
                d.setdefault("wending", {})["matches"] = []
                d.setdefault("team_fb", {}).setdefault("trials", {})["xl_pass"] = "1#1_2#0_3#0"
                d.setdefault("shenmodao", {})["tab_type"] = 1

            for mid, pl, lbl in (
                (11602, {"msg": 1, "force": 0}, "tower_rank_ro"),
                (12107, {"msg": 1}, "baoli_buff_ro"),
                (12106, {"dianid": 0}, "baoli_friaward_invalid"),
                (12108, {"buffid": 0}, "baoli_selbuff_invalid"),
                (13707, {"type": 2}, "xl_trial_claim_none"),
                (20601, {"type": 1}, "shenmodao_state_ro"),
                (15000, {"msg": 1}, "wending_open_ro"),
                (15003, {"msg": 1, "task_id": 0}, "wending_task_query"),
                (17301, {"msg": 1}, "king_war_info_ro"),
                (15101, {"msg": 1}, "kf3v3_init_ro"),
                (15113, {"msg": 1}, "kf3v3_coawards_ro"),
                (15114, {"key_str": "bogus"}, "kf3v3_getaward_invalid"),
                (17306, {"msg": 1}, "king_war_timer_ro"),
                (13107, {"playerid": ""}, "ladder_zan_empty"),
            ):
                _reset(_make_cold)
                _assert_zero_save(mid, pl, lbl)

            # 2. Campaign 10504: battle_pkt["uid"] == vid in battle_videos
            _reset()
            pkts_10504 = all_h[10504](sess, proto_schema.encode_by_id(10504, {"type": 1}))
            raw_50001_c = next(ob for _, oid, ob in pkts_10504 if oid == 50001)
            dec_10504 = proto_schema.decode_by_id(50001, raw_50001_c)
            st_c = player_state.load_player(uid)
            vids_c = st_c.get("battle_videos") or {}
            self.assertTrue(dec_10504.get("uid"), "10504 50001 uid must be populated")
            self.assertIn(str(dec_10504["uid"]), vids_c, "10504 50001 uid must match recorded battle_videos key")
            proto_samples.append({"name": proto_schema.get_msg_name(50001), "b64": base64.b64encode(raw_50001_c).decode("ascii")})

            # 3. DaoGuan 12602 & 12606: distinct 5-unit point/difficulty-varied squads matching between preview & battle
            _reset()
            pkts_dg1 = all_h[12606](sess, proto_schema.encode_by_id(12606, {"pointid": "1"}))
            pkts_dg2 = all_h[12606](sess, proto_schema.encode_by_id(12606, {"pointid": "2"}))
            raw_32606_1 = next(ob for _, oid, ob in pkts_dg1 if oid == 32606)
            dec_dg1 = proto_schema.decode_by_id(32606, raw_32606_1)
            dec_dg2 = proto_schema.decode_by_id(32606, next(ob for _, oid, ob in pkts_dg2 if oid == 32606))
            self.assertEqual(len(dec_dg1.get("emyteams") or []), 5)
            self.assertNotEqual(dec_dg1.get("emyteams"), dec_dg2.get("emyteams"), "DaoGuan point 1 and point 2 must have varied enemy squads")
            proto_samples.append({"name": proto_schema.get_msg_name(32606), "b64": base64.b64encode(raw_32606_1).decode("ascii")})

            pkts_dgc = all_h[12602](sess, proto_schema.encode_by_id(12602, {"challgetype": "1", "pointid": "1"}))
            dec_dgc = proto_schema.decode_by_id(50001, next(ob for _, oid, ob in pkts_dgc if oid == 50001))
            right_cids_dg = [str(p["cid"]) for p in (dec_dgc.get("player_infos") or []) if int(p["idx"]) >= 10]
            self.assertEqual(len(right_cids_dg), 5)
            self.assertEqual(set(right_cids_dg), set(dec_dg1.get("emyteams") or []), "12602 enemy squad must match 12606 preview squad")

            # 4. KF3v3 15112 + 15116: battle_pkt["uid"] == vid == records[0]["video_id"] & form_list populated
            _reset(lambda d: d.setdefault("kf3v3", {}).__setitem__("challge_count", 0))
            pkts_kf = all_h[15112](sess, proto_schema.encode_by_id(15112, {"team_id": 2001, "is_tiao": 1}))
            dec_kf = proto_schema.decode_by_id(50001, next(ob for _, oid, ob in pkts_kf if oid == 50001))
            st_kf = player_state.load_player(uid)
            kf_rec0 = (st_kf.get("kf3v3") or {}).get("records", [{}])[0]
            self.assertEqual(str(dec_kf.get("uid", "")), str(kf_rec0.get("video_id", "")), "15112 50001 uid must equal kf3v3 records[0].video_id")
            self.assertIn(str(dec_kf["uid"]), st_kf.get("battle_videos") or {})
            pkts_lx = all_h[15116](sess, proto_schema.encode_by_id(15116, {"ji_id": int(kf_rec0.get("jl_id", 1))}))
            raw_35116 = next(ob for _, oid, ob in pkts_lx if oid == 35116)
            dec_lx = proto_schema.decode_by_id(35116, raw_35116)
            self.assertGreater(len((dec_lx.get("lists") or [{}])[0].get("form_list") or []), 0, "15116 form_list must be populated")
            proto_samples.append({"name": proto_schema.get_msg_name(35116), "b64": base64.b64encode(raw_35116).decode("ascii")})

            # 5. Arena 11907 (config-driven awards + integral), JiDao 14411 (grading_competition robot + synced 50001 award),
            #    WeiMian 19501 (populated opp partner_Info), BaHuang 18209 (populated opp partner), Ladder 13106 (populated player_info)
            _reset(lambda d: (
                d.setdefault("arena", {}).__setitem__("free_times", 5),
                d.setdefault("jingwu", {}).__setitem__("jidao_count", 5),
                d.setdefault("ladder", {}).__setitem__("times", 5),
            ))
            pkts_ar = all_h[11907](sess, proto_schema.encode_by_id(11907, {"counts": 1, "playid": "rob_1"}))
            dec_ar = proto_schema.decode_by_id(50001, next(ob for _, oid, ob in pkts_ar if oid == 50001))
            self.assertGreater(len(dec_ar.get("award") or []), 0)
            self.assertIn(str(dec_ar.get("uid", "")), player_state.load_player(uid).get("battle_videos") or {})

            pkts_jd = all_h[14411](sess, proto_schema.encode_by_id(14411, {"type": 1}))
            dec_jd = proto_schema.decode_by_id(50001, next(ob for _, oid, ob in pkts_jd if oid == 50001))
            jd_rec0 = (player_state.load_player(uid).get("jingwu") or {}).get("jidao_records", [{}])[0]
            self.assertNotIn("rob1_1_极道对手", str(jd_rec0.get("right_info", "")), "14411 must use real grading_competition robot")
            self.assertEqual(str(dec_jd.get("uid", "")), str(jd_rec0.get("video_id", "")))

            pkts_wm = all_h[19501](sess, proto_schema.encode_by_id(19501, {"msg": 1}))
            raw_39501 = next(ob for _, oid, ob in pkts_wm if oid == 39501)
            dec_wm = proto_schema.decode_by_id(39501, raw_39501)
            self.assertEqual(len((dec_wm.get("df_weimain_mes") or [{}])[0].get("partner_Info") or []), 5)
            proto_samples.append({"name": proto_schema.get_msg_name(39501), "b64": base64.b64encode(raw_39501).decode("ascii")})

            pkts_bh = all_h[18209](sess, proto_schema.encode_by_id(18209, {"playid": "rob_1", "rank": 1}))
            raw_38209 = next(ob for _, oid, ob in pkts_bh if oid == 38209)
            dec_bh = proto_schema.decode_by_id(38209, raw_38209)
            self.assertEqual(len(((dec_bh.get("fight_data") or {}).get("teams") or [{}])[0].get("partner") or []), 5)
            proto_samples.append({"name": proto_schema.get_msg_name(38209), "b64": base64.b64encode(raw_38209).decode("ascii")})

            all_h[13103](sess, proto_schema.encode_by_id(13103, {"playerid": "rob_1", "rank": 50}))
            pkts_lr = all_h[13106](sess, proto_schema.encode_by_id(13106, {"msg": 1}))
            raw_33106 = next(ob for _, oid, ob in pkts_lr if oid == 33106)
            dec_lr = proto_schema.decode_by_id(33106, raw_33106)
            self.assertGreater(len((dec_lr.get("report") or [{}])[0].get("player_info") or []), 0, "13106 player_info must be populated from battle_videos")
            proto_samples.append({"name": proto_schema.get_msg_name(33106), "b64": base64.b64encode(raw_33106).decode("ascii")})

            # 6. Dirty-save resilience on shenmodao/tower/daily_fb/team_fb/camp_story
            _reset(lambda d: (
                d.__setitem__("shenmodao", "corrupt"),
                d.__setitem__("tower", "corrupt"),
                d.__setitem__("daily_fb", "corrupt"),
                d.__setitem__("team_fb", "corrupt"),
                d.__setitem__("camp_story", "corrupt"),
            ))
            self.assertIn(40601, [oid for _, oid, _ in all_h[20601](sess, proto_schema.encode_by_id(20601, {"type": 1}))])
            self.assertIn(31602, [oid for _, oid, _ in all_h[11602](sess, proto_schema.encode_by_id(11602, {"msg": 1, "force": 0}))])
            self.assertIn(33707, [oid for _, oid, _ in all_h[13707](sess, proto_schema.encode_by_id(13707, {"type": 0}))])

            # 7. Official Node protobuf.min_395f6631.js cross-decode of all upgraded protocol packets
            node_js = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
global.window = global; global.self = global;
(new Function('require', 'module', 'exports', fs.readFileSync(payload.pbPath, 'utf8')))(undefined, undefined, undefined);
const Root = global.dcodeIO.ProtoBuf.loadProto(fs.readFileSync(payload.protoPath, 'utf8')).build();
for (const s of payload.samples) {
  const m = Root[s.name].decode(Buffer.from(s.b64, 'base64'));
  if (!m) throw new Error('null decode for ' + s.name);
}
console.log('NODE_R23B_B1_OK:' + payload.samples.length);
"""
            proc = subprocess.run(
                ["node", "-e", node_js],
                input=json.dumps({"pbPath": PROTOBUF_JS_PATH, "protoPath": PROTO_FILE_PATH, "samples": proto_samples}),
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, f"Node R23B B1 decode failed: {proc.stderr}")
            self.assertIn(f"NODE_R23B_B1_OK:{len(proto_samples)}", proc.stdout)
        finally:
            if os.path.exists(path):
                os.remove(path)

    def test_30_r23b_b2_onekey_freepay_cold_zero_save_and_dirty_progression(self) -> None:
        """R23B B2: Verify one-click 0-power-diff, max-level 0-deduction, free-pay idempotency, cold 0-save, and dirty progression immunity."""
        import copy
        import json
        import mock_ws

        all_h: dict[int, Any] = dict(mock_ws.HANDLERS)
        handlers.register_all(all_h)

        uid = f"r23b_b2_{os.getpid()}"
        path = player_state._save_path(uid)
        sess = _DummySession(uid)
        with open(REAL_SAVE_PATH, "r", encoding="utf-8") as rf:
            base_doc = json.load(rf)
        base_doc["uid"] = uid

        def _reset(mut=None) -> dict[str, Any]:
            doc = copy.deepcopy(base_doc)
            if mut:
                mut(doc)
            with open(path, "w", encoding="utf-8") as wf:
                json.dump(doc, wf, ensure_ascii=False)
            return doc

        def _count_saves(mid: int, payload: dict[str, Any]) -> tuple[int, list[tuple[str, int, bytes]]]:
            orig_save = player_state.save_player
            n = [0]

            def _trap(*a: Any, **kw: Any) -> Any:
                n[0] += 1
                return orig_save(*a, **kw)

            player_state.save_player = _trap  # type: ignore[assignment]
            try:
                out = all_h[mid](sess, proto_schema.encode_by_id(mid, payload))
            finally:
                player_state.save_player = orig_save  # type: ignore[assignment]
            return n[0], out

        try:
            # 1. Cold cross-day 0-save across shop/bag/mail/welfare/recruit read & reject paths
            def _cold(d: dict[str, Any]) -> None:
                d["daily_reset_day"] = "2020-01-01"
                d.setdefault("welfare", {})["last_reset_day"] = "2020-01-01"
                d.setdefault("shop", {})["last_reset_day"] = "2020-01-01"
                d["mails"] = [{"uid": "m_keep", "title": "t", "content": "c", "read": 0, "got": 0, "type": 1, "awards": [[200000002, 100]]}]
                d.setdefault("treasure_ext", {})["items"] = [{"id": "1010101", "cid": "1010101", "level": 20, "score": 2000, "activation": 1, "special": 5, "power": 10000}]

            for mid, pl, lbl in (
                (11405, {"shop_id": "1001"}, "act_shop_info"),
                (11408, {"shop_id": "1001", "type": 3, "info": ""}, "shop_auto_empty"),
                (11201, {"msg": 1}, "dianjin_info"),
                (10802, {"msg": 1, "type": 0}, "mail_del_read_noop"),
                (10805, {"uid": "m_keep"}, "mail_del_unclaimed_blocked"),
                (10805, {"uid": "missing_uid"}, "mail_del_missing"),
                (17504, {"buy": 0}, "greek_pvp_open_ro"),
                (11002, {"id": 0}, "charge_item_zero"),
                (11002, {"id": 999999999}, "charge_item_invalid"),
                (11008, {"vip_id": 999}, "vip_buy_invalid"),
                (11509, {"cid": 203000002, "count": 0}, "use_item_zero"),
                (11509, {"cid": 203000002, "count": -2}, "use_item_neg"),
                (11560, {"uid_list": []}, "fatality_split_empty"),
                (19301, {"id": "1010101", "type": 1, "up_num": 1}, "treasure_max_lv_noop"),
                (19301, {"id": "1010101", "type": 3, "up_num": 1}, "treasure_max_special_noop"),
                (16803, {"msg": 1}, "tournament_shanhai_ro"),
                (16805, {"msg": 1}, "tournament_match_ro"),
            ):
                _reset(_cold)
                ns, _ = _count_saves(mid, pl)
                self.assertEqual(ns, 0, f"B2 cold 0-save failed on {lbl} ({mid})")

            # 2. Max-level 0-deduction for partner (10206 lv=310 star=20) & treasure (19301 lv=20 special=5)
            d_max = _reset(lambda d: (
                d["partners"][0].__setitem__("level", 310),
                d["partners"][0].__setitem__("star", 20),
                player_state.add_item(d, 200000002, 5_000_000),
                player_state.add_item(d, 200000009, 5_000_000),
                player_state.add_item(d, 201000002, 10_000),
                d.setdefault("treasure_ext", {}).__setitem__("items", [{"id": "1010101", "cid": "1010101", "level": 20, "score": 2000, "activation": 1, "special": 5, "power": 10000}]),
            ))
            st_b = player_state.load_player(uid)
            sil_b = player_state.get_item_count(st_b, 200000002)
            stone_b = player_state.get_item_count(st_b, 201000002)
            all_h[10206](sess, proto_schema.encode_by_id(10206, {"uid": d_max["partners"][0]["uid"], "level": 10}))
            all_h[19301](sess, proto_schema.encode_by_id(19301, {"id": "1010101", "type": 1, "up_num": 5}))
            all_h[19301](sess, proto_schema.encode_by_id(19301, {"id": "1010101", "type": 3, "up_num": 1}))
            st_a = player_state.load_player(uid)
            self.assertEqual(player_state.get_item_count(st_a, 200000002), sil_b, "Max-level partner/treasure must deduct 0 silver")
            self.assertEqual(player_state.get_item_count(st_a, 201000002), stone_b, "Max-level partner must deduct 0 stones")

            # 3. 11558 common_fight records battle video with 50001 uid == vid
            _reset()
            pkts_cf = all_h[11558](sess, proto_schema.encode_by_id(11558, {"fight_ids": "12010205,12020805"}))
            dec_cf = proto_schema.decode_by_id(50001, next(ob for _, oid, ob in pkts_cf if oid == 50001))
            self.assertIn(str(dec_cf.get("uid", "")), player_state.load_player(uid).get("battle_videos") or {})

            # 4. Dirty-save immunity across partner_talents / partner_poten / partner_temper / natal / treasure_ext / mails
            d_dirty = _reset(lambda d: (
                d.__setitem__("partner_talents", "corrupt"),
                d.__setitem__("partner_poten", None),
                d.__setitem__("partner_temper", "corrupt"),
                d.__setitem__("natal", "corrupt"),
                d.__setitem__("treasure_ext", "corrupt"),
                d.__setitem__("mails", "corrupt"),
            ))
            p0 = d_dirty["partners"][0]["uid"]
            self.assertIn(30260, [oid for _, oid, _ in all_h[10260](sess, proto_schema.encode_by_id(10260, {"uid": p0}))])
            self.assertIn(30260, [oid for _, oid, _ in all_h[10261](sess, proto_schema.encode_by_id(10261, {"uid": p0, "type": 1, "infos": "1_1_0", "addId": "1001"}))])
            self.assertIn(30274, [oid for _, oid, _ in all_h[10282](sess, proto_schema.encode_by_id(10282, {"uid": p0, "type": 2}))])
            self.assertIn(39405, [oid for _, oid, _ in all_h[19405](sess, proto_schema.encode_by_id(19405, {"uid": p0}))])
            self.assertIn(39405, [oid for _, oid, _ in all_h[19406](sess, proto_schema.encode_by_id(19406, {"uid": p0, "key": 1, "type": 1, "id": 1, "stage": 1}))])
            self.assertIn(39301, [oid for _, oid, _ in all_h[19301](sess, proto_schema.encode_by_id(19301, {"id": "1010101", "type": 1, "up_num": 1}))])
            self.assertIn(30802, [oid for _, oid, _ in all_h[10802](sess, proto_schema.encode_by_id(10802, {"msg": 1, "type": 0}))])
            self.assertIn(30803, [oid for _, oid, _ in all_h[10803](sess, proto_schema.encode_by_id(10803, {"msg": 1, "type": 0}))])

            # Verify exact 0 power diff after mutations
            st_chk = player_state.load_player(uid)
            snap_p = {p["uid"]: int(p.get("power", 0)) for p in st_chk.get("partners", [])}
            st_re = copy.deepcopy(st_chk)
            player_state.recompute_all_powers(st_re, include_talents_poten=True)
            re_p = {p["uid"]: int(p.get("power", 0)) for p in st_re.get("partners", [])}
            self.assertEqual(snap_p, re_p, "Partner powers must have 0 diff vs recompute_all_powers(include_talents_poten=True)")
        finally:
            if os.path.exists(path):
                os.remove(path)

    def test_31_r23b_b3_five_archetypes_hp_ledger_carry_repair_and_node_decode(self) -> None:
        """R23B B3: 5 high-tier 5v5 combat archetypes + mismatched-carry auto-repair + exact 0-gap HP ledger + official Node protobuf decode."""
        import copy
        import json
        import re

        pc = config_loader.get_table("partnerConfig")
        buff_cfg = config_loader.get_table("buffConfig")
        buff_ids = battle_engine._resolve_buff_ids(buff_cfg)
        shield_bid = str(buff_ids["shield"])
        hurt_re = re.compile(r"^(90[1-7])_(-?\d+)$")

        with open(REAL_SAVE_PATH, "r", encoding="utf-8") as rf:
            base_save = json.load(rf)

        def _assert_hp_ledger(fd: dict[str, Any], label: str) -> None:
            cur_hp: dict[int, int] = {}
            max_hp: dict[int, int] = {}
            for p in fd.get("player_infos") or []:
                idx = int(p["idx"])
                parts = str(p["hp"]).split("_")
                cur_hp[idx] = int(parts[0])
                max_hp[idx] = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else cur_hp[idx]
                self.assertGreater(max_hp[idx], 0)
            for wi, w in enumerate(fd.get("wave_infos") or []):
                aa = w["atk_affect"]
                self.assertEqual(aa.get("ext"), [], f"{label} w{wi} non-empty ext")
                aidx = int(aa["idx"])
                for btag in (w.get("buffs") or []):
                    self.assertNotIn("#-0#", str(btag))
                    bp = str(btag).split("#")
                    if len(bp) >= 2 and bp[0] != shield_bid:
                        try:
                            dv = int(bp[1])
                        except ValueError:
                            dv = 0
                        if dv < 0:
                            cur_hp[aidx] = max(0, cur_hp[aidx] + dv)
                        elif dv > 0:
                            cur_hp[aidx] = min(max_hp[aidx], cur_hp[aidx] + dv)
                seen_atk1: set[int] = set()
                for di, d in enumerate(aa.get("datas") or []):
                    uidx = int(d["idx"])
                    atk_v = int(d.get("atk", 0))
                    self.assertGreaterEqual(atk_v, 1)
                    if atk_v == 1:
                        self.assertNotIn(uidx, seen_atk1, f"{label} w{wi} dup atk==1")
                        seen_atk1.add(uidx)
                    hp = int(d["hp"])
                    self.assertGreaterEqual(hp, 0)
                    self.assertLessEqual(hp, max_hp[uidx])
                    hurt = str(d["hurt"])
                    m = hurt_re.match(hurt)
                    self.assertIsNotNone(m, f"{label} w{wi} d{di} bad hurt {hurt}")
                    assert m is not None
                    code, vs = m.group(1), m.group(2)
                    self.assertNotEqual(vs, "-0")
                    val = int(vs)
                    if code in ("902", "903", "904", "905"):
                        self.assertEqual(hp, max(0, cur_hp[uidx] + val), f"{label} w{wi} d{di} DMG gap")
                    elif code in ("906", "907"):
                        self.assertEqual(hp, min(max_hp[uidx], cur_hp[uidx] + val), f"{label} w{wi} d{di} HEAL gap")
                    elif code == "901":
                        self.assertEqual(hp, cur_hp[uidx])
                    cur_hp[uidx] = hp

        archetypes = [
            ("arch1_control",
             [12020512, 12010112, 12040712, 12010812, 12020812],
             [12011212, 12020112, 12030112, 12030612, 12041112],
             [301999901, 301900324], [301813111, 301812111, 301822111], 1, 1),
            ("arch2_dot_detonate",
             [12050412, 12051212, 12030812, 12020812, 12011012],
             [12031412, 12020512, 12010212, 12041012, 12050612],
             [301900319, 301900323], [301813211, 301813311, 301812111], 2, 2),
            ("arch3_shield_reflect_revive",
             [12020512, 12031412, 12041012, 12050612, 12020812],
             [12050412, 12041112, 12050112, 12050212, 12020212],
             [301900314, 301900315, 301900224], [301832211, 301822111, 301823311], 3, 3),
            ("arch4_chaos_burst_chain",
             [12050412, 12041012, 12041112, 12050212, 12020212],
             [12050112, 12050612, 12051012, 12051212, 12031412],
             [301900323, 301900318, 301911151], [301812111, 301813111, 301813311], 4, 4),
            ("arch5_full_synergy",
             [12041012, 12050412, 12020512, 12051212, 12041112],
             [12020812, 12050612, 12030812, 12010812, 12031412],
             [301900314, 301900315, 301900324], [301812111, 301813311, 301823311], 5, 5),
        ]
        node_pkts: list[tuple[str, bytes]] = []
        pos_slots = [2, 4, 6, 8, 9]
        for idx, (aname, my_cids, en_cids, csids, tsids, art_id, hb_id) in enumerate(archetypes, 1):
            st = copy.deepcopy(base_save)
            st["role"]["level"] = 120
            partners, form_list, ptal = [], [], {}
            for i, cid in enumerate(my_cids):
                puid = f"r23b_{aname}_{i + 1}"
                partners.append({
                    "uid": puid, "cid": cid, "level": 150, "star": 12,
                    "is_team": 1, "ind_num": i + 1, "action": 0,
                    "carry": str((pc.get(str(cid)) or {}).get("skin_id", "1010501")),
                })
                form_list.append({"key": pos_slots[i], "value": puid})
                ptal[puid] = {"series": 1, "level": 30, "star": 3, "skills": list(tsids), "lock_skill": "1_1_1"}
            st["partners"] = partners
            st["teams"] = {"1": {"form_id": 1, "form_list": form_list, "combat": 0, "jialiid": art_id}}
            st["partner_talents"] = ptal
            st["car_xuan_skills"] = list(csids)
            st["shenqi"] = {"unlocked": [art_id], "active_id": art_id, "levels": {str(art_id): 60}, "stars": {str(art_id): 5}}
            st["holy_beast"] = {"team": [str(hb_id)], "beasts": [{"id": hb_id, "activation": 1, "lv": 60, "star": 5, "blood": []}]}
            player_state.recompute_all_powers(st, include_talents_poten=True)
            my_pow = int(st["teams"]["1"].get("combat", 0) or sum(int(p.get("power", 0)) for p in st["partners"]))
            fd = battle_engine.solve_generic_battle(
                st, enemy_cids=en_cids, fight_type=404, battle_id=404930000 + idx,
                rname=f"流派_{aname}", enemy_level=150, enemy_star=12,
                enemy_target_power=int(my_pow * 0.96), seed=23300 + idx, guarantee_win=False,
            )
            self.assertGreaterEqual(int(fd.get("round", 0)), 3, f"{aname} must play >=3 rounds")
            _assert_hp_ledger(fd, aname)
            node_pkts.append((aname, proto_schema.encode_by_id(50001, fd)))

        # Verify mismatched-partner carry auto-repair (prevents FightControl 25s stall on missing skill2 animation!)
        st_carry = copy.deepcopy(base_save)
        st_carry["partners"] = [
            {"uid": "xl_bad_carry", "cid": 12020812, "level": 120, "star": 12, "is_team": 1, "carry": "1010501"},  # wrong partner skin
            {"uid": "zq_alt_skin", "cid": 12010212, "level": 120, "star": 12, "is_team": 1, "carry": "1020502"},  # valid same-family alt skin
        ]
        st_carry["teams"] = {"1": {"form_id": 1, "form_list": [{"key": 2, "value": "xl_bad_carry"}, {"key": 4, "value": "zq_alt_skin"}]}}
        fd_carry = battle_engine.solve_generic_battle(st_carry, [12020512, 12030812], fight_type=404, battle_id=404930099, seed=23399, guarantee_win=False)
        _assert_hp_ledger(fd_carry, "carry_repair")
        by_idx = {int(p["idx"]): p for p in fd_carry["player_infos"]}
        self.assertEqual(str(by_idx[2]["carry"]), "2080501", "Mismatched cross-partner carry must auto-repair to spec carry")
        self.assertEqual(str(by_idx[4]["carry"]), "1020502", "Valid same-family alternate skin carry must be preserved")
        node_pkts.append(("carry_repair", proto_schema.encode_by_id(50001, fd_carry)))

        _node_cross_decode_50001(self, node_pkts)


if __name__ == "__main__":
    unittest.main()
