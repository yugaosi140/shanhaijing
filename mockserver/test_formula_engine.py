"""Comprehensive unit & roundtrip tests for official-config-driven local formula engine."""

from __future__ import annotations

import os
import random
import sys
import unittest

MOCK_DIR = os.path.dirname(os.path.abspath(__file__))
if MOCK_DIR not in sys.path:
    sys.path.insert(0, MOCK_DIR)

import battle_engine
import config_loader
import formula_engine
import player_state
import proto_codec


class FormulaEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tables = config_loader.load_all_tables()
        cls.coeffs = config_loader.get_coefficients()

    def test_01_all_45_coefficients_loaded(self) -> None:
        self.assertEqual(len(self.coeffs), 58)
        for idx in range(10001, 10059):
            self.assertIn(str(idx), self.coeffs)
        self.assertAlmostEqual(self.coeffs["10001"], 0.2)
        self.assertAlmostEqual(self.coeffs["10002"], 0.1)
        self.assertAlmostEqual(self.coeffs["10005"], 1.5)
        self.assertAlmostEqual(self.coeffs["10006"], 2.0)
        self.assertAlmostEqual(self.coeffs["10007"], 0.7)
        self.assertAlmostEqual(self.coeffs["10008"], 0.9)
        self.assertAlmostEqual(self.coeffs["10009"], 3.5)
        self.assertAlmostEqual(self.coeffs["10044"], 5.0)
        self.assertAlmostEqual(self.coeffs["10045"], 10000.0)
        self.assertAlmostEqual(self.coeffs["10046"], 1.0)
        self.assertAlmostEqual(self.coeffs["10047"], 3.0)
        self.assertAlmostEqual(self.coeffs["10048"], 60000.0)

    def test_02_bounded_defense_and_rating_curves(self) -> None:
        # Defense reduction: 3.5*D / (5*D + 10000) -> 0.35 at D=2000, <0.70 limit
        self.assertAlmostEqual(formula_engine.compute_defense_reduction(0, self.coeffs), 0.0)
        self.assertAlmostEqual(formula_engine.compute_defense_reduction(2000, self.coeffs), 0.35)
        prev = 0.0
        for d in (100, 500, 2000, 10000, 100000, 10**8):
            dr = formula_engine.compute_defense_reduction(d, self.coeffs)
            self.assertGreater(dr, prev)
            self.assertLess(dr, 0.70)
            prev = dr
        self.assertAlmostEqual(formula_engine.compute_defense_reduction(10**8, self.coeffs), 0.70, places=4)

        # 10 secondary ratings: X / (3*X + 60000) -> 1/6 at X=20000, <1/3 limit
        for rating_id, (_rate_id, ca, cb, cc) in formula_engine.RATING_CONVERSION_MAP.items():
            half = formula_engine.rating_to_rate(20000, self.coeffs[ca], self.coeffs[cb], self.coeffs[cc])
            asym = formula_engine.rating_to_rate(10**9, self.coeffs[ca], self.coeffs[cb], self.coeffs[cc])
            self.assertAlmostEqual(half, 1.0 / 6.0, msg=f"rating {rating_id} half-point mismatch")
            self.assertAlmostEqual(asym, 1.0 / 3.0, places=4, msg=f"rating {rating_id} limit mismatch")

    def test_03_official_power_formula_zero_error(self) -> None:
        formula_str = self.tables["currencyConfig"]["formula"]
        weights = formula_engine.parse_power_formula(formula_str)
        self.assertAlmostEqual(weights["1001"], 0.2625)
        self.assertAlmostEqual(weights["1002"], 2.135)
        self.assertAlmostEqual(weights["1003"], 10.5)
        self.assertAlmostEqual(weights["1004"], 2.5)

        spec = config_loader.get_partner_combat_spec(12050410, level=65, star=6)
        expected = round(
            spec["hp"] * 0.2625
            + spec["atk"] * 2.135
            + spec["defense"] * 10.5
            + spec["speed"] * 2.5
            + spec["power_breakdown"]["base_power"]
            + spec["power_breakdown"]["skill_power"]
        )
        self.assertEqual(spec["power"], expected)

    def test_04_partner_break_passives_and_camp_auras(self) -> None:
        # 12010212 朱雀 has 2026 passive 301102511 (star 6 unlocks @1): {'2001': 0.2, '2002': 0.1, '2215': 0.05}
        zhuque = config_loader.get_partner_combat_spec(12010212, level=65, star=6)
        self.assertAlmostEqual(zhuque["rates"].get("2208", 0.0), 0.0)
        self.assertAlmostEqual(zhuque["rates"]["2215"], 0.05)

        # Verify cid star differentiation works WITHOUT double-multiplying break star
        xuanfeng_5 = config_loader.get_partner_combat_spec(12010105, level=1, star=0)
        xuanfeng_10 = config_loader.get_partner_combat_spec(12010110, level=1, star=0)
        self.assertEqual(xuanfeng_5["hp"], 2681)
        self.assertEqual(xuanfeng_10["hp"], 11261)

        # Camp combinations: 2+3 vs 5-camp 元神合一
        camp_tbl = self.tables["campCombinationConfig"]
        aura_3_2 = formula_engine.compute_camp_bonuses([1, 1, 1, 2, 2], camp_tbl)
        self.assertAlmostEqual(aura_3_2["2001"], 0.11 + 0.07)
        self.assertAlmostEqual(aura_3_2["2002"], 0.08 + 0.05)

        aura_all_5 = formula_engine.compute_camp_bonuses([1, 2, 3, 4, 5], camp_tbl)
        self.assertAlmostEqual(aura_all_5["2001"], 0.17)
        self.assertAlmostEqual(aura_all_5["2002"], 0.12)

        zhuque_buffed = config_loader.get_partner_combat_spec(12010212, level=65, star=6, camp_bonus=aura_3_2)
        self.assertGreater(zhuque_buffed["hp"], zhuque["hp"])
        self.assertGreater(zhuque_buffed["atk"], zhuque["atk"])

    def test_05_wikiconfig_combat_rules_invariants(self) -> None:
        rng = random.Random(42)

        # 1) Guaranteed dodge when hit_diff <= -0.8 -> capped at min hit 0.2; test min hit floor
        attacker = formula_engine.FighterStats(atk=1000, defense=100, rates={"2303": 0.0})
        dodger = formula_engine.FighterStats(atk=500, defense=100, rates={"2304": 5.0})
        outcomes = [formula_engine.resolve_attack(attacker, dodger, 1.0, rng, self.coeffs)[2] for _ in range(500)]
        hit_ratio = sum(1 for o in outcomes if o != "dodge") / 500.0
        self.assertAlmostEqual(hit_ratio, 0.2, delta=0.06)

        # Hit - Dodge >= 1 => guaranteed hit even against dodge=0.5 if hit=1.5
        sniper = formula_engine.FighterStats(atk=1000, defense=100, rates={"2303": 1.5})
        evader = formula_engine.FighterStats(atk=500, defense=100, rates={"2304": 0.5})
        for _ in range(100):
            _s, dmg, out = formula_engine.resolve_attack(sniper, evader, 1.0, rng, self.coeffs)
            self.assertNotEqual(out, "dodge")
            self.assertGreater(dmg, 0)

        # 2) Block reduces damage by 30% (0.7x) and NEVER crits even with 100% crit
        crit_lord = formula_engine.FighterStats(atk=2000, defense=0, rates={"2301": 1.0, "2305": 1.0})
        blocker = formula_engine.FighterStats(atk=500, defense=0, rates={"2307": 1.0})
        # Note: block_prob is capped at 0.85, so filter blocked hits and verify 0.7x
        block_dmgs = []
        crit_or_kill_on_block = 0
        for _ in range(200):
            hstr, dmg, out = formula_engine.resolve_attack(crit_lord, blocker, 1.0, rng, self.coeffs)
            if out == "block":
                self.assertTrue(hstr.startswith("902_-"))
                block_dmgs.append(dmg)
            elif out in ("crit", "kill"):
                crit_or_kill_on_block += 1
        self.assertGreater(len(block_dmgs), 130)
        # Expected blocked damage = 2000 * 0.9 * 0.7 * (0.9..1.1) = 1134..1386
        self.assertTrue(all(1134 <= d <= 1386 for d in block_dmgs))

        # 3) Kill (905, 2.0x) requires Crit (904, 1.5x); if crit=0 & kill=1.0, NO kill triggers
        no_crit = formula_engine.FighterStats(atk=2000, defense=0, rates={"2301": 0.0, "2305": 1.0})
        dummy = formula_engine.FighterStats(atk=500, defense=0, rates={})
        for _ in range(100):
            hstr, _dmg, out = formula_engine.resolve_attack(no_crit, dummy, 1.0, rng, self.coeffs)
            self.assertEqual(out, "normal")
            self.assertTrue(hstr.startswith("903_-"))

        kill_lord = formula_engine.FighterStats(atk=2000, defense=0, rates={"2301": 1.0, "2305": 1.0})
        hstr_k, dmg_k, out_k = formula_engine.resolve_attack(kill_lord, dummy, 1.0, rng, self.coeffs)
        self.assertEqual(out_k, "kill")
        self.assertTrue(hstr_k.startswith("905_-"))
        self.assertGreaterEqual(dmg_k, int(2000 * 0.9 * 2.0 * 0.9) - 1)

        # 4) Ignore Defense 100% equals 0 defense; Re-ignore offsets it
        ign_atk = formula_engine.FighterStats(atk=2000, defense=0, rates={"2203": 1.0})
        tank = formula_engine.FighterStats(atk=500, defense=10000, rates={})
        zero_tank = formula_engine.FighterStats(atk=500, defense=0, rates={})
        _, d_ign, _ = formula_engine.resolve_attack(ign_atk, tank, 1.0, random.Random(7), self.coeffs)
        _, d_zero, _ = formula_engine.resolve_attack(ign_atk, zero_tank, 1.0, random.Random(7), self.coeffs)
        self.assertEqual(d_ign, d_zero)

        # 5) Minimum damage floor = max(1, round(atk * 0.1))
        weak = formula_engine.FighterStats(atk=1000, defense=0, rates={"2207": -0.9})
        mega_tank = formula_engine.FighterStats(atk=500, defense=10**7, rates={"2208": 0.9, "2230": 0.5})
        _, d_min, _ = formula_engine.resolve_attack(weak, mega_tank, 0.2, rng, self.coeffs)
        self.assertGreaterEqual(d_min, 100)

        # 6) Healing ignores 2207/2208 and obeys 2213~2216 + heal crit 907 (1.5x)
        healer_a = formula_engine.FighterStats(atk=1000, defense=0, rates={"2207": 2.0, "2301": 0.0})
        healer_b = formula_engine.FighterStats(atk=1000, defense=0, rates={"2207": -0.5, "2301": 0.0})
        ally = formula_engine.FighterStats(atk=500, defense=0, rates={"2208": 0.9})
        hs1, h1, ho1 = formula_engine.resolve_heal(healer_a, ally, 1.0, random.Random(9), self.coeffs)
        hs2, h2, ho2 = formula_engine.resolve_heal(healer_b, ally, 1.0, random.Random(9), self.coeffs)
        self.assertEqual(h1, h2)
        self.assertEqual(ho1, "heal")
        self.assertTrue(hs1.startswith("906_"))

        crit_healer = formula_engine.FighterStats(atk=1000, defense=0, rates={"2301": 1.0, "2213": 0.2})
        hs_c, h_c, ho_c = formula_engine.resolve_heal(crit_healer, ally, 1.0, random.Random(9), self.coeffs)
        self.assertEqual(ho_c, "heal_crit")
        self.assertTrue(hs_c.startswith("907_"))
        self.assertGreater(h_c, h1)

    def test_06_official_replay_anchors_and_skill_parsing(self) -> None:
        # 2026 fightDataConfig anchor ('fight_5'): validate non-empty wave_infos and hurt format <tag>_<int>
        fc = self.tables["fightDataConfig"]["fight_5"]
        waves = fc["wave_infos"]
        self.assertGreaterEqual(len(waves), 1)
        first_hurt = str(waves[0]["atk_affect"]["datas"][0]["hurt"]).split("_")
        self.assertEqual(len(first_hurt), 2)
        self.assertGreater(abs(int(first_hurt[1])), 0)

        # Verify all 11 campaign partners + enemies parse active skill multipliers properly
        cids = [12010212, 12010812, 12020212, 12021512, 12020812, 12050410, 12020712, 12011012, 12011312, 12030112, 12011512]
        for cid in cids:
            spec = config_loader.get_partner_combat_spec(cid, level=65, star=6)
            self.assertGreaterEqual(len(spec["active_skills"]), 1)
            for sk in spec["active_skills"]:
                self.assertTrue(sk["dmg_mul"] > 0.0 or sk["heal_mul"] > 0.0, f"Unparsed skill {sk}")

    def test_07_campaign_battle_end_to_end_and_proto_encode(self) -> None:
        state = player_state.load_player("shjtest")
        f1 = battle_engine.solve_campaign_battle(state, seed=12345, write_json=False)
        f2 = battle_engine.solve_campaign_battle(state, seed=12345, write_json=False)
        self.assertEqual(f1, f2)
        self.assertEqual(f1["result"], 1)
        self.assertEqual(f1["batch"], 0)
        self.assertGreaterEqual(f1["round"], 1)
        self.assertLessEqual(f1["round"], 15)
        self.assertGreater(len(f1["wave_infos"]), 0)

        legal_tags = {"901", "902", "903", "904", "905", "906", "907"}
        for w in f1["wave_infos"]:
            for d in w["atk_affect"]["datas"]:
                tag = str(d["hurt"]).split("_", 1)[0]
                self.assertIn(tag, legal_tags)

        # Encode via proto_codec and ensure non-empty valid binary payload
        raw_bytes = proto_codec.encode_res_fight_info(f1)
        self.assertGreater(len(raw_bytes), 200)

    def test_08_round10_high_order_rates_and_edge_clamps(self) -> None:
        self.assertEqual(formula_engine.clamp(float("nan"), 0.2, 3.5), 0.2)
        self.assertEqual(formula_engine.clamp(float("inf"), 0.2, 3.5), 0.2)

        ratings, rates = formula_engine.compute_effective_rates(
            {"1101": 20000, "1107": -500, "2301": 0.15, "2217": 0.35, "2240": 0.10},
            self.coeffs,
        )
        self.assertEqual(ratings["1101"], 20000.0)
        self.assertAlmostEqual(rates["2301"], 0.15 + 1.0 / 6.0, places=5)
        self.assertAlmostEqual(rates["2307"], 0.0)

        # Crit damage upper clamp (4.0x) and lower clamp (1.0x)
        high_crit = formula_engine.FighterStats(atk=1000, defense=0, rates={"2301": 1.0, "2217": 9.0, "2207": 9.0})
        low_def = formula_engine.FighterStats(atk=500, defense=0, rates={"2208": 0.0})
        _s, dmg_max, out_max = formula_engine.resolve_attack(high_crit, low_def, 1.0, random.Random(1), self.coeffs)
        self.assertEqual(out_max, "crit")
        # atk=1000 * 0.9 * dmg_mod(<=3.5) * crit_mul(<=4.0) * rand(<=1.1) <= 13860
        self.assertLessEqual(dmg_max, 13860)

        # Penetration offsets block (wikiConfig 10105)
        pen_atk = formula_engine.FighterStats(atk=1000, defense=0, rates={"2308": 1.0, "2301": 0.0})
        blk_def = formula_engine.FighterStats(atk=500, defense=0, rates={"2307": 1.0})
        for i in range(50):
            _, _, out_b = formula_engine.resolve_attack(pen_atk, blk_def, 1.0, random.Random(i), self.coeffs)
            self.assertEqual(out_b, "normal")

        # Heal out/in clamps [0.2, 3.0]
        healer_cap = formula_engine.FighterStats(atk=1000, defense=0, rates={"2213": 10.0, "2301": 0.0})
        ally_cap = formula_engine.FighterStats(atk=500, defense=0, rates={"2215": 10.0})
        _, heal_max, _ = formula_engine.resolve_heal(healer_cap, ally_cap, 1.0, random.Random(3), self.coeffs)
        # 1000 * 1.0 * 3.0 * 3.0 * 1.1 = 9900
        self.assertLessEqual(heal_max, 9900)


if __name__ == "__main__":
    unittest.main()
