"""Official-config-driven local formula engine for 山海经 (山海夜行 / 山海经异兽录).

Zero external dependencies (Python stdlib only). Driven directly by:
- ``coefficientConfig`` (10001..10045)
- ``currencyConfig["formula"]`` (official power formula string)
- ``partnerConfig``, ``partnerBreakConfig``, ``passiveSkillConfig``
- ``campCombinationConfig``, ``skillConfig``, ``wikiConfig`` rules
"""

from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass, field
from typing import Any

# Default official coefficients from coefficientConfig (10001..10058)
DEFAULT_COEFFICIENTS: dict[str, float] = {
    "10001": 0.2,     # 最低命中
    "10002": 0.1,     # 最小伤害
    "10003": 0.9,     # 随机数a
    "10004": 1.1,     # 随机数b
    "10005": 1.5,     # 暴击加成
    "10006": 2.0,     # 必杀加成
    "10007": 0.7,     # 格挡减免
    "10008": 0.9,     # 攻击系数
    "10009": 3.5,     # 防御系数a
    "10010": 1.5,     # 神器伤害治疗系数
    "10011": 2.0,     # 神器攻击系数
    "10012": 2.0,     # 仙侣攻击系数
    "10013": 1.0, "10014": 3.0, "10015": 60000.0,  # 躲闪 a, b, c
    "10016": 1.0, "10017": 3.0, "10018": 60000.0,  # 格挡 a, b, c
    "10019": 1.0, "10020": 3.0, "10021": 60000.0,  # 穿透 a, b, c
    "10022": 1.0, "10023": 3.0, "10024": 60000.0,  # 暴击 a, b, c
    "10025": 1.0, "10026": 3.0, "10027": 60000.0,  # 抗暴 a, b, c
    "10028": 1.0, "10029": 3.0, "10030": 60000.0,  # 必杀 a, b, c
    "10031": 1.0, "10032": 3.0, "10033": 60000.0,  # 坚韧 a, b, c
    "10034": 1.0, "10035": 3.0, "10036": 60000.0,  # 护甲 a, b, c
    "10037": 1.0, "10038": 3.0, "10039": 60000.0,  # 破甲 a, b, c
    "10040": 1.0,     # 治疗系数
    "10041": 1.5,     # 治疗暴击加成
    "10042": 0.9,     # 治疗随机数a
    "10043": 1.1,     # 治疗随机数b
    "10044": 5.0,     # 防御系数b
    "10045": 10000.0, # 防御系数c
    "10046": 1.0, "10047": 3.0, "10048": 60000.0,  # 命中 a, b, c (2026 coefficientConfig)
    "10049": 2.0,     # 元素系数
    "10050": 3.0, "10051": 3.0, "10052": 3.0,      # 元素抗性系数 a, b, c
    "10053": 0.5, "10054": 5.0,                    # 韧性值转化系数 a, b
    "10055": 0.7, "10056": 0.7,                    # 直接/间接伤害分割系数 a, b
    "10057": 0.8, "10058": 0.1,                    # 真伤转化防御穿透 min/max
}

DEFAULT_POWER_WEIGHTS: dict[str, float] = {
    "1001": 0.2625,
    "1002": 2.135,
    "1003": 10.5,
    "1004": 2.5,
}

# Maps percentage bonus IDs (base/aura/talent/suit) -> core stat ID
_PCT_TO_CORE_STAT: dict[str, str] = {
    "2001": "1001", "3001": "1001", "9001": "1001",
    "2002": "1002", "3002": "1002", "9002": "1002",
    "2003": "1003", "3003": "1003", "9003": "1003",
    "2004": "1004", "3004": "1004", "9004": "1004",
}

# Maps numeric rating ID -> (rate_id, coeff_a, coeff_b, coeff_c)
RATING_CONVERSION_MAP: dict[str, tuple[str, str, str, str]] = {
    "1101": ("2301", "10022", "10023", "10024"),  # 暴击
    "1102": ("2302", "10025", "10026", "10027"),  # 抗暴
    "1103": ("2303", "10046", "10047", "10048"),  # 命中
    "1104": ("2304", "10013", "10014", "10015"),  # 躲闪
    "1105": ("2305", "10028", "10029", "10030"),  # 必杀
    "1106": ("2306", "10031", "10032", "10033"),  # 坚韧
    "1107": ("2307", "10016", "10017", "10018"),  # 格挡
    "1108": ("2308", "10019", "10020", "10021"),  # 穿透
    "1201": ("2230", "10034", "10035", "10036"),  # 护甲
    "1202": ("2231", "10037", "10038", "10039"),  # 破甲
}

SECONDARY_RATE_KEYS: tuple[str, ...] = (
    "2203", "2204",  # 无视防御 / 减免无视
    "2207", "2208",  # 伤害加成 / 伤害减免
    "2213", "2214",  # 治疗提升 / 治疗降低
    "2215", "2216",  # 受疗提升 / 受疗降低
    "2217", "2240",  # 暴伤加成 / 暴伤减免
    "2230", "2231",  # 护甲转化率 / 破甲转化率
    "2301", "2302",  # 暴击 / 抗暴
    "2303", "2304",  # 命中 / 躲闪
    "2305", "2306",  # 必杀 / 坚韧
    "2307", "2308",  # 格挡 / 穿透
)

_POWER_TOKEN_RE = re.compile(r"%(\d+)\$d\*([0-9]+(?:\.[0-9]+)?)")
_DMG_PCT_RE = re.compile(r"造成[^。；\n]*?(\d+(?:\.\d+)?)%")
_HEAL_ATK_RE = re.compile(r"(?:回复|恢复|治疗)[^。；\n]*?攻击力\s*(\d+(?:\.\d+)?)%")
_HEAL_GEN_RE = re.compile(r"(?:回复|恢复|治疗)[^。；\n]*?(\d+(?:\.\d+)?)%")
_RAND_N_RE = re.compile(r"随机\s*(\d+)\s*个")
_MAX_N_RE = re.compile(r"最多\s*(\d+)\s*个")


@dataclass
class FighterStats:
    """Minimal stat container accepted by resolve_attack and resolve_heal."""

    atk: int
    defense: int
    rates: dict[str, float] = field(default_factory=dict)


def clamp(val: float, low: float, high: float) -> float:
    """Clamp ``val`` to ``[low, high]``, returning ``low`` when non-finite."""
    fval = float(val)
    if not math.isfinite(fval):
        return float(low)
    return max(low, min(high, fval))


def compute_effective_rates(
    merged_mods: dict[str, Any],
    coeffs: dict[str, float] | None = None,
) -> tuple[dict[str, float], dict[str, float]]:
    """Aggregate secondary ratings (1101..1202) and bounded combat rates (22xx/23xx)."""
    c_tbl = coeffs if coeffs is not None else DEFAULT_COEFFICIENTS
    ratings: dict[str, float] = {}
    rates: dict[str, float] = {rk: 0.0 for rk in SECONDARY_RATE_KEYS}
    for rk in SECONDARY_RATE_KEYS:
        if rk in merged_mods:
            rv = float(merged_mods[rk])
            if math.isfinite(rv):
                rates[rk] += rv

    for rating_id, (rate_id, ca, cb, cc) in RATING_CONVERSION_MAP.items():
        raw_val = float(merged_mods.get(rating_id, 0.0))
        raw_rating = raw_val if math.isfinite(raw_val) else 0.0
        ratings[rating_id] = raw_rating
        rates[rate_id] = rates.get(rate_id, 0.0) + rating_to_rate(
            raw_rating, c_tbl[ca], c_tbl[cb], c_tbl[cc]
        )
    return ratings, rates


def load_coefficients(coeff_table: dict[str, Any] | None) -> dict[str, float]:
    """Load all 58 coefficients (10001..10058) from coefficientConfig."""
    out = dict(DEFAULT_COEFFICIENTS)
    if not isinstance(coeff_table, dict):
        return out
    for k, dv in DEFAULT_COEFFICIENTS.items():
        row = coeff_table.get(k)
        if isinstance(row, dict) and "number" in row:
            out[k] = float(row["number"])
        elif isinstance(row, (int, float)):
            out[k] = float(row)
        else:
            out[k] = dv
    return out


def rating_to_rate(value: float, a: float, b: float, c: float) -> float:
    """Bounded hyperbolic conversion: (a * X) / (b * X + c), 0 when X <= 0."""
    if value <= 0.0:
        return 0.0
    denom = b * value + c
    if denom <= 0.0:
        return 0.0
    return (a * value) / denom


def compute_defense_reduction(
    defense: float,
    coeffs: dict[str, float],
    ignore_def_rate: float = 0.0,
    reignore_def_rate: float = 0.0,
) -> float:
    """Compute effective defense damage reduction using 10009 (a), 10044 (b), 10045 (c)."""
    eff_ignore = clamp(ignore_def_rate - reignore_def_rate, 0.0, 1.0)
    eff_def = max(0.0, float(defense) * (1.0 - eff_ignore))
    return rating_to_rate(eff_def, coeffs["10009"], coeffs["10044"], coeffs["10045"])


def parse_power_formula(formula_str: str | None) -> dict[str, float]:
    """Parse currencyConfig['formula'] into {attr_id: weight}."""
    if not formula_str or not isinstance(formula_str, str):
        return dict(DEFAULT_POWER_WEIGHTS)
    parsed: dict[str, float] = {}
    for attr_id, weight_str in _POWER_TOKEN_RE.findall(formula_str):
        parsed[attr_id] = float(weight_str)
    return parsed if parsed else dict(DEFAULT_POWER_WEIGHTS)


def compute_combat_power(
    attrs: dict[str, float],
    formula_str: str | None = None,
    base_power: int = 0,
    skill_power: int = 0,
) -> int:
    """Compute combat power from official currencyConfig['formula'] plus partner/skill power."""
    weights = parse_power_formula(formula_str)
    stat_score = sum(float(attrs.get(k, 0.0)) * w for k, w in weights.items())
    return max(1, int(round(stat_score + float(base_power) + float(skill_power))))


def compute_camp_bonuses(
    camps: list[int],
    camp_combo_table: dict[str, Any] | None,
) -> dict[str, float]:
    """Compute active camp combination bonuses from campCombinationConfig."""
    if not camps or not isinstance(camp_combo_table, dict):
        return {}

    counts: dict[int, int] = {}
    for c in camps:
        ci = int(c)
        if ci > 0:
            counts[ci] = counts.get(ci, 0) + 1

    has_all_five = all(counts.get(c, 0) >= 1 for c in (1, 2, 3, 4, 5))
    bonuses: dict[str, float] = {}

    if has_all_five and "9999999999" in camp_combo_table:
        row = camp_combo_table["9999999999"]
        for k, v in (row.get("attribute") or {}).items():
            bonuses[str(k)] = bonuses.get(str(k), 0.0) + float(v)
        # Table note: when 元神合一 is active, camp 4 (神道) and camp 5 (混沌) aura are excluded.
        excluded_camps = {4, 5}
    else:
        excluded_camps = set()

    best_by_camp: dict[int, tuple[int, dict[str, Any]]] = {}
    for key, row in camp_combo_table.items():
        if str(key) == "9999999999" or not isinstance(row, dict):
            continue
        ctype = int(row.get("type", 0))
        req_num = int(row.get("number", 0))
        if ctype in excluded_camps or ctype <= 0 or req_num <= 0:
            continue
        if counts.get(ctype, 0) >= req_num:
            prev = best_by_camp.get(ctype)
            if prev is None or req_num > prev[0]:
                best_by_camp[ctype] = (req_num, row)

    for _ctype, (_num, row) in best_by_camp.items():
        for k, v in (row.get("attribute") or {}).items():
            bonuses[str(k)] = bonuses.get(str(k), 0.0) + float(v)

    return bonuses


def parse_skill_effect(skill_row: dict[str, Any] | None, *, is_basic: bool = False) -> dict[str, Any]:
    """Extract multiplier, heal ratio, and targeting rules from skillConfig row."""
    if not isinstance(skill_row, dict):
        return {
            "dmg_mul": 1.0 if is_basic else 1.35,
            "heal_mul": 0.0,
            "target_mode": "single",
            "max_targets": 1,
            "guaranteed_hit": False,
            "is_self_heal": False,
            "is_heal_only": False,
        }

    raw_dec = str(skill_row.get("effect_dec", "") or "").strip()
    main_clause = raw_dec.split("<font", 1)[0].split("\n", 1)[0].strip()

    dmg_mul = 0.0
    m_dmg = _DMG_PCT_RE.search(main_clause)
    if m_dmg:
        dmg_mul = float(m_dmg.group(1)) / 100.0

    heal_mul = 0.0
    is_self_heal = ("回复自身" in main_clause) or ("恢复自身" in main_clause)
    m_heal = _HEAL_ATK_RE.search(main_clause)
    if m_heal:
        heal_mul = float(m_heal.group(1)) / 100.0
    elif any(tok in main_clause for tok in ("回复", "恢复", "治疗")) and "生命上限" not in main_clause and "伤害量" not in main_clause:
        m_heal2 = _HEAL_GEN_RE.search(main_clause)
        if m_heal2:
            heal_mul = float(m_heal2.group(1)) / 100.0

    is_heal_only = (dmg_mul <= 0.0 and heal_mul > 0.0)
    if dmg_mul <= 0.0 and not is_heal_only:
        if is_basic:
            dmg_mul = 1.0
        elif not main_clause or main_clause == "0":
            dmg_mul = 1.35
        elif any(tok in main_clause for tok in ("攻击", "暴怒", "免伤", "护盾", "提升", "复活")):
            dmg_mul = 0.0
        else:
            dmg_mul = 1.35

    # Target selection mode & count
    target_mode = "single"
    max_targets = 1
    if "全体" in main_clause or "所有敌人" in main_clause:
        if "前中排" in main_clause:
            target_mode, max_targets = "front_mid", 5
        elif "中后排" in main_clause:
            target_mode, max_targets = "mid_back", 5
        else:
            target_mode, max_targets = "all", 5
    elif "前中排" in main_clause:
        target_mode = "front_mid"
        m_max = _MAX_N_RE.search(main_clause) or _RAND_N_RE.search(main_clause)
        max_targets = int(m_max.group(1)) if m_max else 5
    elif "中后排" in main_clause:
        target_mode = "mid_back"
        m_max = _MAX_N_RE.search(main_clause) or _RAND_N_RE.search(main_clause)
        max_targets = int(m_max.group(1)) if m_max else 5
    elif "前排" in main_clause:
        target_mode, max_targets = "front_row", 3
    elif "后排" in main_clause:
        target_mode, max_targets = "back_row", 3
    elif "直线一列" in main_clause or "一列" in main_clause:
        target_mode, max_targets = "line", 3
    elif "攻击最高" in main_clause:
        target_mode, max_targets = "highest_atk", 1
    elif "生命最低" in main_clause or "血量最低" in main_clause:
        target_mode, max_targets = "lowest_hp", 1
    else:
        m_rand = _RAND_N_RE.search(main_clause)
        if m_rand:
            target_mode = "rand_n"
            max_targets = max(1, int(m_rand.group(1)))

    guaranteed_hit = ("必定命中" in main_clause) or ("无视闪避" in main_clause)

    return {
        "dmg_mul": dmg_mul,
        "heal_mul": heal_mul,
        "target_mode": target_mode,
        "max_targets": max_targets,
        "guaranteed_hit": guaranteed_hit,
        "is_self_heal": is_self_heal,
        "is_heal_only": is_heal_only,
    }


def _collect_skills_and_passives(
    skill_group: dict[str, Any],
    break_star: int,
    skill_cfg: dict[str, Any],
    passive_cfg: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, float], int]:
    """Extract unlocked active skills (9-digit skill_type==1) and all unlocked passive bonuses."""
    active_skills: list[dict[str, Any]] = []
    passive_attrs: dict[str, float] = {}
    passive_power = 0

    def _order(item: tuple[str, Any]) -> tuple[int, str]:
        return (int(item[0]) if str(item[0]).isdigit() else 999, str(item[0]))

    for _gk, tiers in sorted((skill_group or {}).items(), key=_order):
        if not isinstance(tiers, dict):
            continue
        chosen_id: int | None = None
        for lv_key, sid in sorted(tiers.items(), key=_order):
            unlock_break = int(lv_key) if str(lv_key).lstrip("-").isdigit() else 0
            if break_star >= unlock_break:
                chosen_id = int(sid)
        if chosen_id is None:
            continue

        sid_str = str(chosen_id)
        sc = skill_cfg.get(sid_str)
        if isinstance(sc, dict) and int(sc.get("skill_type", -1)) == 1 and 100_000_000 <= chosen_id <= 999_999_999:
            parsed = parse_skill_effect(sc, is_basic=False)
            active_skills.append(
                {
                    "skill_id": chosen_id,
                    "name": str(sc.get("name", "")),
                    "cooldown": int(sc.get("round_cooldown", 1)),
                    "release_round": int(sc.get("round_release", 1)),
                    "effect_dec": str(sc.get("effect_dec", "")),
                    "act_trigger": int(sc.get("act_trigger", 0)),
                    **parsed,
                }
            )
            continue

        psc = passive_cfg.get(sid_str)
        if isinstance(psc, dict):
            passive_power += int(psc.get("power", 0) or 0)
            attr_dict = psc.get("attribute")
            if isinstance(attr_dict, dict):
                for attr_key, val in attr_dict.items():
                    ak = str(attr_key)
                    passive_attrs[ak] = passive_attrs.get(ak, 0.0) + float(val)

    return active_skills, passive_attrs, passive_power


def compute_partner_stats(
    cid: int | str,
    level: int = 65,
    star: int = 6,
    tables: dict[str, Any] | None = None,
    camp_bonus: dict[str, float] | None = None,
    extra_attrs: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compute partner stats & power strictly from official config tables.

    Note: ``partnerConfig`` already separates star tiers by ``cid`` (e.g. ``12010105..12010112``),
    while ``star`` (Partner_Info.star / currStar) is the breakthrough tier ``0..17`` in
    ``partnerBreakConfig``.
    """
    if tables is None:
        from config_loader import load_all_tables
        tables = load_all_tables()

    partner_cfg = tables.get("partnerConfig", {})
    skin_cfg = tables.get("partnerSkinConfig", {})
    skill_cfg = tables.get("skillConfig", {})
    passive_cfg = tables.get("passiveSkillConfig", {})
    break_cfg = tables.get("partnerBreakConfig", {})
    currency_cfg = tables.get("currencyConfig", {})
    coeffs = load_coefficients(tables.get("coefficientConfig"))

    cid_int = int(cid)
    lv = max(1, int(level))
    break_star = max(0, min(17, int(star)))

    p = partner_cfg.get(str(cid_int))
    if not p:
        raise KeyError(f"Unknown partner cid: {cid_int}")

    skin_id_raw = p.get("skin_id")
    carry = str(skin_id_raw) if skin_id_raw is not None else ""
    fate_cfg = tables.get("fateTransformConfig", {})
    res_id: int | None = None
    if carry in skin_cfg:
        res_id = int(skin_cfg[carry].get("res_id") or p.get("res_id") or cid_int)
    else:
        for alt in p.get("skin_group", []) or []:
            if str(alt) in skin_cfg:
                carry = str(alt)
                res_id = int(skin_cfg[carry].get("res_id") or p.get("res_id") or cid_int)
                break
        if res_id is None and carry in fate_cfg:
            res_id = int(fate_cfg[carry].get("res_id") or p.get("res_id") or cid_int)
        if res_id is None:
            res_id = int(p.get("res_id") or p.get("icon") or cid_int)

    atk_raw = p.get("atk_id") or p.get("gj_skill")
    atk_id = int(atk_raw) if atk_raw else 0
    if not atk_id or str(atk_id) not in skill_cfg:
        for _tier in (p.get("skill_group") or {}).values():
            if isinstance(_tier, dict):
                for _sid in _tier.values():
                    if str(_sid) in skill_cfg:
                        atk_id = int(_sid)
                        break
                if atk_id and str(atk_id) in skill_cfg:
                    break
    if not atk_id or str(atk_id) not in skill_cfg:
        if "300101501" in skill_cfg:
            atk_id = 300101501
        else:
            raise KeyError(f"Partner {cid_int} atk_id={atk_raw!r} missing in skillConfig")

    active_skills, passive_attrs, passive_power = _collect_skills_and_passives(
        p.get("skill_group", {}), break_star, skill_cfg, passive_cfg
    )

    # Merge all attribute modifiers (passives + camp aura + extra_attrs)
    merged_mods: dict[str, float] = {}
    for src in (passive_attrs, camp_bonus or {}, extra_attrs or {}):
        for k, v in src.items():
            ks = str(k)
            merged_mods[ks] = merged_mods.get(ks, 0.0) + float(v)

    # Core 4 stats: base * (1 + (lv-1)*ratio + break_plus) * (1 + pct_sum) + flat_add
    attr = p.get("attribute", {})
    ratios = p.get("attribute_ratio", {})
    break_row = break_cfg.get(str(break_star), {})
    break_plus = break_row.get("attribute_plus", {}) if isinstance(break_row, dict) else {}

    pct_by_core: dict[str, float] = {"1001": 0.0, "1002": 0.0, "1003": 0.0, "1004": 0.0}
    for mod_k, mod_v in merged_mods.items():
        core_k = _PCT_TO_CORE_STAT.get(mod_k)
        if core_k is not None:
            pct_by_core[core_k] += mod_v

    default_bases = {"1001": 10000.0, "1002": 800.0, "1003": 200.0, "1004": 150.0}
    default_ratios = {"1001": 0.09, "1002": 0.09, "1003": 0.09, "1004": 0.009}

    core_stats: dict[str, int] = {}
    for k in ("1001", "1002", "1003", "1004"):
        base_val = float(attr.get(k, default_bases[k]))
        r_val = float(ratios.get(k, default_ratios[k]))
        bp_val = float(break_plus.get(k, 0.0))
        flat_val = float(merged_mods.get(k, 0.0))
        pct_val = pct_by_core[k]
        val = base_val * (1.0 + (lv - 1) * r_val + bp_val) * max(0.1, 1.0 + pct_val) + flat_val
        core_stats[k] = max(1, int(round(val)))

    # Secondary ratings (1101..1108, 1201..1202) and rates (22xx, 23xx)
    ratings, rates = compute_effective_rates(merged_mods, coeffs)

    formula_str = currency_cfg.get("formula")
    base_power = int(p.get("power", 0) or 0)
    power = compute_combat_power(
        {**core_stats, **ratings},
        formula_str=formula_str,
        base_power=base_power,
        skill_power=passive_power,
    )

    weights = parse_power_formula(formula_str)
    power_breakdown = {
        "stat_score": round(sum(core_stats[k] * weights.get(k, 0.0) for k in core_stats), 2),
        "base_power": base_power,
        "skill_power": passive_power,
        "total": power,
    }

    return {
        "cid": cid_int,
        "name": str(p.get("name", "")),
        "camp": int(p.get("camp") or 1),
        "orienta": int(p.get("orienta") or 1),
        "quality": int(p.get("quality") or 5),
        "level": lv,
        "star": break_star,
        "break_star": break_star,
        "carry": carry,
        "res_id": res_id,
        "hp": core_stats["1001"],
        "atk": core_stats["1002"],
        "defense": core_stats["1003"],
        "speed": core_stats["1004"],
        "power": power,
        "power_breakdown": power_breakdown,
        "rates": rates,
        "ratings": ratings,
        "atk_id": atk_id,
        "active_skills": active_skills,
    }


def resolve_attack(
    actor: FighterStats | Any,
    target: FighterStats | Any,
    skill_mul: float,
    rng: random.Random,
    coeffs: dict[str, float],
    *,
    guaranteed_hit: bool = False,
    round_dmg_mul: float = 1.0,
) -> tuple[str, int, str]:
    """Resolve one attack step strictly following wikiConfig 10101~10109 & coefficientConfig.

    Returns ``(hurt_str, damage_int, outcome)`` where outcome is one of
    ``'dodge' | 'block' | 'normal' | 'crit' | 'kill'`` and tag is in HURT_TYPE
    (``901 | 902 | 903 | 904 | 905``).
    """
    a_rates = getattr(actor, "rates", {}) or {}
    t_rates = getattr(target, "rates", {}) or {}

    # 1. Hit vs Dodge (wikiConfig 10103: hit - dodge >= 1 => guaranteed hit; min hit 10001)
    if guaranteed_hit:
        hit_prob = 1.0
    else:
        hit_diff = float(a_rates.get("2303", 0.0)) - float(t_rates.get("2304", 0.0))
        if hit_diff >= 1.0:
            hit_prob = 1.0
        else:
            hit_prob = clamp(1.0 + hit_diff, coeffs["10001"], 1.0)
    if rng.random() > hit_prob:
        return "901_0", 0, "dodge"

    # 2. Ignore defense & bounded fractional defense reduction (10009, 10044, 10045)
    def_dr = compute_defense_reduction(
        getattr(target, "defense", 0),
        coeffs,
        ignore_def_rate=float(a_rates.get("2203", 0.0)),
        reignore_def_rate=float(t_rates.get("2204", 0.0)),
    )

    # Armor vs Sunder Armor (1201/2230 vs 1202/2231)
    armor_diff = float(t_rates.get("2230", 0.0)) - float(a_rates.get("2231", 0.0))
    armor_mod = 1.0 - clamp(armor_diff, -0.5, 0.5)

    # 3. Block vs Penetrate (wikiConfig 10105: block reduces dmg by 30% [10007=0.7] and CANNOT crit)
    block_prob = clamp(float(t_rates.get("2307", 0.0)) - float(a_rates.get("2308", 0.0)), 0.0, 0.85)
    if rng.random() < block_prob:
        outcome = "block"
        tag = "902"
        outcome_mul = coeffs["10007"]
    else:
        # 4. Crit vs Decrit, then Kill vs Tenacity ONLY when Crit triggers (wikiConfig 10102, 10104)
        crit_prob = clamp(float(a_rates.get("2301", 0.0)) - float(t_rates.get("2302", 0.0)), 0.0, 1.0)
        if rng.random() < crit_prob:
            cdmg_delta = float(a_rates.get("2217", 0.0)) - float(t_rates.get("2240", 0.0))
            kill_prob = clamp(float(a_rates.get("2305", 0.0)) - float(t_rates.get("2306", 0.0)), 0.0, 1.0)
            if rng.random() < kill_prob:
                outcome = "kill"
                tag = "905"
                outcome_mul = clamp(coeffs["10006"] + cdmg_delta, 1.0, 5.0)
            else:
                outcome = "crit"
                tag = "904"
                outcome_mul = clamp(coeffs["10005"] + cdmg_delta, 1.0, 4.0)
        else:
            outcome = "normal"
            tag = "903"
            outcome_mul = 1.0

    # 5. Damage add/sub multiplier (wikiConfig 10107) & random roll (10003..10004)
    dmg_mod = clamp(1.0 + float(a_rates.get("2207", 0.0)) - float(t_rates.get("2208", 0.0)), 0.2, 3.5)
    rand_mul = rng.uniform(coeffs["10003"], coeffs["10004"])

    actor_atk = max(1.0, float(getattr(actor, "atk", 1)))
    raw = (
        actor_atk
        * coeffs["10008"]
        * float(skill_mul)
        * (1.0 - def_dr)
        * armor_mod
        * dmg_mod
        * outcome_mul
        * rand_mul
        * float(round_dmg_mul)
    )
    min_dmg = max(1, int(round(actor_atk * coeffs["10002"])))
    dmg = max(min_dmg, int(round(raw)))
    return f"{tag}_-{dmg}", dmg, outcome


def resolve_heal(
    actor: FighterStats | Any,
    target: FighterStats | Any,
    heal_mul: float,
    rng: random.Random,
    coeffs: dict[str, float],
) -> tuple[str, int, str]:
    """Resolve one heal step following wikiConfig 10107~10109 & coeffs 10040..10043.

    Note: damage add/sub (2207/2208) explicitly do NOT affect healing (wikiConfig 10107).
    Returns ``(hurt_str, heal_int, outcome)`` where tag is ``906`` or ``907``.
    """
    a_rates = getattr(actor, "rates", {}) or {}
    t_rates = getattr(target, "rates", {}) or {}

    heal_out_mod = clamp(1.0 + float(a_rates.get("2213", 0.0)) - float(a_rates.get("2214", 0.0)), 0.2, 3.0)
    heal_in_mod = clamp(1.0 + float(t_rates.get("2215", 0.0)) - float(t_rates.get("2216", 0.0)), 0.2, 3.0)
    rand_mul = rng.uniform(coeffs["10042"], coeffs["10043"])

    crit_prob = clamp(float(a_rates.get("2301", 0.0)), 0.0, 1.0)
    if rng.random() < crit_prob:
        outcome = "heal_crit"
        tag = "907"
        crit_mul = coeffs["10041"]
    else:
        outcome = "heal"
        tag = "906"
        crit_mul = 1.0

    actor_atk = max(1.0, float(getattr(actor, "atk", 1)))
    raw = actor_atk * coeffs["10040"] * float(heal_mul) * heal_out_mod * heal_in_mod * crit_mul * rand_mul
    amt = max(1, int(round(raw)))
    return f"{tag}_{amt}", amt, outcome
