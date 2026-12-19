"""Partner subsystem protocol handlers (10202..10250) for 山海经 mock server."""

from __future__ import annotations

import math
import os
import random
import re
import sys
import time
import zlib
from typing import Any, Callable


def _safe_int(val: Any, default: int = 0) -> int:
    """Safely coerce arbitrary/corrupt save values to int (guards None/bool/inf/nan/Unicode '²')."""
    if val is None or isinstance(val, bool):
        return default
    if isinstance(val, int):
        return val
    if isinstance(val, float):
        return int(val) if math.isfinite(val) else default
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return default
        try:
            return int(s)
        except ValueError:
            try:
                fv = float(s)
                return int(fv) if math.isfinite(fv) else default
            except ValueError:
                return default
    try:
        return int(val)
    except (TypeError, ValueError, OverflowError):
        return default


def _is_ascii_digits(val: Any) -> bool:
    """Return True only for non-empty pure ASCII digit strings (rejects Unicode '²')."""
    return isinstance(val, str) and bool(val) and val.isascii() and val.isdigit()

_HANDLERS_DIR = os.path.dirname(os.path.abspath(__file__))
_MOCK_DIR = os.path.dirname(_HANDLERS_DIR)
if _MOCK_DIR not in sys.path:
    sys.path.insert(0, _MOCK_DIR)

import config_loader
import handlers
import player_state
import proto_schema

_CORE_STAT_KEYS = ("1001", "1002", "1003", "1004")


def _find_partner(state: dict[str, Any], p_uid: str) -> dict[str, Any] | None:
    target = str(p_uid or "")
    for partner in state.get("partners", []):
        if str(partner.get("uid", "")) == target:
            return partner
    return None


def _find_bag_item(state: dict[str, Any], item_uid: str) -> dict[str, Any] | None:
    target = str(item_uid or "")
    for item in state.get("bag", []):
        if str(item.get("uid", "")) == target:
            return item
    return None


def _is_free_bag_item(item: dict[str, Any] | None, *, allowed_owner: str = "") -> bool:
    """Return True if bag item exists, is unlocked, and not equipped on another partner."""
    if item is None or int(item.get("is_lock", 0) or 0) != 0:
        return False
    cuid = str(item.get("cuid", "") or "")
    return cuid in ("", "0") or (bool(allowed_owner) and cuid == allowed_owner)


_MATERIAL_PREFIXES = ("200", "201", "202", "203", "205", "207", "220")


def _is_normal_equip_item(item: dict[str, Any] | None, eq_cfg: dict[str, Any]) -> bool:
    if item is None:
        return False
    itype = int(item.get("type", 0) or 0)
    cid_str = str(int(item.get("cid", 0) or 0))
    if itype in (1, 3, 4, 5, 6) or cid_str.startswith(_MATERIAL_PREFIXES + ("210", "215", "250")):
        return False
    if int(item.get("category", 0) or 0) == 5:
        return False
    row = eq_cfg.get(cid_str)
    if isinstance(row, dict):
        cat = int(row.get("category", 0) or 0)
        return cat in (1, 2, 3, 4)
    return cid_str.startswith("206")


def _is_car_item(item: dict[str, Any] | None) -> bool:
    if item is None:
        return False
    itype = int(item.get("type", 0) or 0)
    cid_str = str(int(item.get("cid", 0) or 0))
    if itype in (1, 4, 5, 6) or cid_str.startswith(_MATERIAL_PREFIXES + ("206", "215", "250")):
        return False
    return itype == 3 or cid_str.startswith("210")


def _is_poten_item(item: dict[str, Any] | None) -> bool:
    if item is None:
        return False
    itype = int(item.get("type", 0) or 0)
    cid_str = str(int(item.get("cid", 0) or 0))
    if itype == 6 and len(cid_str) == 6 and cid_str.startswith("207"):
        return True
    if itype in (1, 3, 4, 5) or cid_str.startswith(_MATERIAL_PREFIXES + ("206", "210", "250")):
        return False
    return itype == 6 or cid_str.startswith("215")


def _is_god_equip_item(item: dict[str, Any] | None) -> bool:
    if item is None:
        return False
    itype = int(item.get("type", 0) or 0)
    cid_str = str(int(item.get("cid", 0) or 0))
    if itype in (1, 3, 4, 6) or cid_str.startswith(_MATERIAL_PREFIXES + ("206", "210", "215", "230")):
        return False
    return cid_str.startswith("250") or int(item.get("category", 0) or 0) == 5 or itype == 5


def _deployed_partner_uids(state: dict[str, Any]) -> set[str]:
    """Return every partner UID currently deployed in any saved formation/team."""
    deployed: set[str] = set()
    for team in (state.get("teams") or {}).values():
        if not isinstance(team, dict):
            continue
        for entry in team.get("form_list") or []:
            p_uid = str(
                entry.get("value", "")
                if isinstance(entry, dict)
                else (entry[1] if isinstance(entry, (list, tuple)) and len(entry) > 1 else "")
            )
            if p_uid and p_uid != "0":
                deployed.add(p_uid)
    return deployed


def _is_consumable_fodder_partner(
    partner: dict[str, Any] | None,
    *,
    exclude_uid: str = "",
    state: dict[str, Any] | None = None,
) -> bool:
    """Return True if partner exists and is neither locked nor deployed on any team (main or sub)."""
    if partner is None:
        return False
    p_uid = str(partner.get("uid", ""))
    if exclude_uid and p_uid == exclude_uid:
        return False
    if int(partner.get("is_team", 0) or 0) != 0 or int(partner.get("is_lock", 0) or 0) != 0:
        return False
    if state is not None and p_uid in _deployed_partner_uids(state):
        return False
    return True


_DECOMPOSE_FORBIDDEN_PREFIXES = ("200", "201", "202", "203", "204", "205", "206", "210", "215", "250", "5001", "5002")


def _is_blood_decompose_item(item: dict[str, Any] | None) -> bool:
    """Strict whitelist for 10291 blood decompose: BAG_TYPE.BLOOD (7) / ID_TYPE.BLOOD (216*)."""
    if item is None or not _is_free_bag_item(item):
        return False
    itype = int(item.get("type", 0) or 0)
    cid_str = str(int(item.get("cid", 0) or 0))
    if itype == 1 or cid_str.startswith(_DECOMPOSE_FORBIDDEN_PREFIXES):
        return False
    if _is_car_item(item) or _is_poten_item(item) or _is_god_equip_item(item):
        return False
    return itype == 7 or cid_str.startswith("216")


def _is_shentong_decompose_item(item: dict[str, Any] | None) -> bool:
    """Strict whitelist for 19410 benming shentong decompose: BAG_TYPE.SHEN_TONG (5) / ID_TYPE.SHENTONG_ITEM (230*)."""
    if item is None or not _is_free_bag_item(item):
        return False
    itype = int(item.get("type", 0) or 0)
    cid_str = str(int(item.get("cid", 0) or 0))
    if itype == 1 or cid_str.startswith(_DECOMPOSE_FORBIDDEN_PREFIXES):
        return False
    if _is_car_item(item) or _is_poten_item(item):
        return False
    if cid_str.startswith("230"):
        return True
    return itype == 5 and int(item.get("category", 0) or 0) != 5


def _is_yuanshen_decompose_item(item: dict[str, Any] | None) -> bool:
    """Strict whitelist for 10259 yuanshen decompose: BAG_TYPE.SOUL (11) / ID_TYPE.SOUL (295*), rejecting 201000002."""
    if item is None or not _is_free_bag_item(item):
        return False
    itype = int(item.get("type", 0) or 0)
    cid = int(item.get("cid", 0) or 0)
    cid_str = str(cid)
    if cid == 201000017:
        return True
    if itype == 1 or cid_str.startswith(_DECOMPOSE_FORBIDDEN_PREFIXES):
        return False
    if _is_car_item(item) or _is_poten_item(item) or _is_god_equip_item(item):
        return False
    return itype == 11 or cid_str.startswith("295")


def _is_non_equipment_decompose_item(item: dict[str, Any] | None) -> bool:
    """Strict whitelist of blood/shentong/soul decompose items (rejects type=1 and 200*-205* materials)."""
    return _is_blood_decompose_item(item) or _is_shentong_decompose_item(item) or (
        item is not None
        and _is_free_bag_item(item)
        and int(item.get("type", 0) or 0) != 1
        and not str(int(item.get("cid", 0) or 0)).startswith(_DECOMPOSE_FORBIDDEN_PREFIXES)
        and (int(item.get("type", 0) or 0) == 11 or str(int(item.get("cid", 0) or 0)).startswith("295"))
    )


def _can_afford_cost(state: dict[str, Any], cid: int, count: int) -> bool:
    if count <= 0:
        return True
    cid_int = int(cid)
    if cid_int == 200000001:
        return int((state.get("role") or {}).get("exp", 0)) >= count
    if str(cid_int).startswith("200"):
        return int((state.get("currencies") or {}).get(str(cid_int), 0)) >= count
    total = sum(
        int(it.get("count", 0))
        for it in state.get("bag", [])
        if int(it.get("cid", 0)) == cid_int
        and int(it.get("is_lock", 0) or 0) == 0
        and str(it.get("cuid", "") or "") in ("", "0")
    )
    return total >= count


def _can_afford_all(state: dict[str, Any], costs: list[list[int]] | tuple[Any, ...]) -> bool:
    agg: dict[int, int] = {}
    for entry in costs:
        if not entry or len(entry) < 2:
            continue
        cid_int = int(entry[0])
        amt = int(entry[1])
        if cid_int > 0 and amt > 0:
            agg[cid_int] = agg.get(cid_int, 0) + amt
    return all(_can_afford_cost(state, cid_int, amt) for cid_int, amt in agg.items())


def _deduct_costs(state: dict[str, Any], costs: list[list[int]] | tuple[Any, ...]) -> bool:
    if not _can_afford_all(state, costs):
        return False
    for entry in costs:
        if not entry or len(entry) < 2:
            continue
        cid_int = int(entry[0])
        amt = int(entry[1])
        if cid_int <= 0 or amt <= 0:
            continue
        if cid_int == 200000001 or str(cid_int).startswith("200"):
            if not player_state.modify_currency(state, cid_int, -amt):
                return False
        elif not player_state.consume_item(state, cid=cid_int, count=amt):
            return False
    return True


def _parse_attr_pct_or_num(val: Any) -> float:
    if isinstance(val, str) and val.endswith("%"):
        try:
            return float(val[:-1]) / 100.0
        except ValueError:
            return 0.0
    try:
        return float(val)
    except (TypeError, ValueError):
        return 0.0


def _talent_and_poten_extra_attrs(
    state: dict[str, Any],
    partner: dict[str, Any],
) -> dict[str, float]:
    """Delegate to unified player_state.get_partner_talent_poten_extra_attrs."""
    return player_state.get_partner_talent_poten_extra_attrs(state, partner)


def _team1_camp_bonus_context(state: dict[str, Any]) -> tuple[set[str], dict[str, float] | None]:
    """Compute (team1_uids, camp_bonus) matching player_state.recompute_all_powers."""
    import formula_engine

    teams = state.get("teams") or {}
    team1 = teams.get("1") if isinstance(teams.get("1"), dict) else {}
    partner_cfg = config_loader.get_table("partnerConfig") or {}
    by_uid = {str(p.get("uid", "")): p for p in state.get("partners", []) if p.get("uid")}
    team1_uids: set[str] = set()
    team1_camps: list[int] = []
    for entry in (team1.get("form_list") or []):
        uid = str(entry.get("value", "") if isinstance(entry, dict) else (entry[1] if len(entry) > 1 else ""))
        p_t = by_uid.get(uid)
        if p_t:
            team1_uids.add(uid)
            c_val = int((partner_cfg.get(str(int(p_t.get("cid", 0))), {}) or {}).get("camp", 1))
            team1_camps.append(c_val)
    camp_bonus = (
        formula_engine.compute_camp_bonuses(team1_camps, config_loader.get_table("campCombinationConfig"))
        if team1_camps
        else None
    )
    return team1_uids, camp_bonus


def _recompute_all_with_talents(state: dict[str, Any]) -> int:
    """Delegate directly to unified player_state.recompute_all_powers(include_talents_poten=True)."""
    return player_state.recompute_all_powers(state, include_talents_poten=True)


def _partner_spec_and_props(
    state: dict[str, Any],
    partner: dict[str, Any],
) -> tuple[int, list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute partner combat power, Key_Value_Value props, and Key_Value props."""
    cid = int(partner.get("cid", 0))
    level = int(partner.get("level", 1))
    star = int(partner.get("star", 0))
    extra = player_state.get_partner_extra_attrs(state, partner, include_talents_poten=True)

    team1_uids, camp_bonus = _team1_camp_bonus_context(state)
    p_camp_bonus = camp_bonus if str(partner.get("uid", "")) in team1_uids else None
    spec = config_loader.get_partner_combat_spec(
        cid, level=level, star=star, camp_bonus=p_camp_bonus, extra_attrs=extra or None
    )
    combat = int(spec["power"])

    kvv_props: list[dict[str, Any]] = []
    kv_props: list[dict[str, Any]] = []

    stat_map = {
        "1001": int(spec["hp"]),
        "1002": int(spec["atk"]),
        "1003": int(spec["defense"]),
        "1004": int(spec["speed"]),
    }
    for k in _CORE_STAT_KEYS:
        val = stat_map[k]
        kvv_props.append({"key": k, "value": val, "value1": 0})
        kv_props.append({"key": k, "value": val})

    for rk, rval in (spec.get("ratings") or {}).items():
        iv = int(round(float(rval)))
        if iv:
            kvv_props.append({"key": str(rk), "value": iv, "value1": 0})
            kv_props.append({"key": str(rk), "value": iv})

    for rk, rval in (spec.get("rates") or {}).items():
        iv = int(round(float(rval) * 1000))
        if iv:
            kvv_props.append({"key": str(rk), "value": iv, "value1": 0})
            kv_props.append({"key": str(rk), "value": iv})

    return combat, kvv_props, kv_props


def _partner_level_cap(partner: dict[str, Any]) -> tuple[int, int]:
    """Return (current_break_cap, max_possible_break_tier) from currencyConfig.quality_star_lv."""
    partner_cfg = config_loader.get_table("partnerConfig")
    currency_cfg = config_loader.get_table("currencyConfig")
    cid_str = str(int(partner.get("cid", 0)))
    raw_p = partner_cfg.get(cid_str, {})
    qual = int(raw_p.get("quality", partner.get("qual", 5)))
    star = int(partner.get("star", 0))
    qsl = currency_cfg.get("quality_star_lv") or {}
    caps = qsl.get(str(qual)) or [30, 40, 50, 60, 80, 100, 110, 120, 130, 145]
    idx = max(0, min(star, len(caps) - 1))
    return int(caps[idx]), len(caps) - 1


def _compute_onekey_up_level(state: dict[str, Any], partner: dict[str, Any]) -> int:
    """Return max affordable level >= cur_lv + 2 up to current break cap, else 0."""
    cur_lv = int(partner.get("level", 1))
    cap, _ = _partner_level_cap(partner)
    if cur_lv >= cap:
        return 0
    lvup_cfg = config_loader.get_table("partnerLvUpConfig")
    agg_costs: list[list[int]] = []
    max_lv = cur_lv
    for lv in range(cur_lv, cap):
        row = lvup_cfg.get(str(lv))
        if not isinstance(row, dict):
            break
        step_costs = row.get("materials_cost") or []
        candidate = agg_costs + list(step_costs)
        if not _can_afford_all(state, candidate):
            break
        agg_costs = candidate
        max_lv = lv + 1
    return max_lv if max_lv >= cur_lv + 2 else 0


def _get_equip_slots(state: dict[str, Any], p_uid: str) -> list[str]:
    slots_map = (state.get("partner_equips") or {}).get(p_uid) or {}
    return [str(slots_map.get(str(slot), "") or "") for slot in range(1, 5)]


def _get_car_slots(state: dict[str, Any], p_uid: str) -> list[str]:
    """Return [slot1_cuid, slot2_cuid], reconciling bag item cuid and partner_cars."""
    slot_map = dict((state.get("partner_car_slots") or {}).get(p_uid) or {})
    primary = str((state.get("partner_cars") or {}).get(p_uid) or "")
    if primary and not slot_map.get("1"):
        slot_map["1"] = primary

    slots = [str(slot_map.get("1", "") or ""), str(slot_map.get("2", "") or "")]
    bag_cars = [
        str(it.get("uid", ""))
        for it in state.get("bag", [])
        if str(it.get("cuid", "")) == p_uid
        and (int(it.get("type", 0)) == 3 or str(it.get("cid", "")).startswith("210"))
    ]
    for cuid in bag_cars:
        if cuid not in slots:
            if not slots[0]:
                slots[0] = cuid
            elif not slots[1]:
                slots[1] = cuid
    return slots


def _sync_car_state(state: dict[str, Any], p_uid: str, slots: list[str]) -> None:
    car_slots = state.setdefault("partner_car_slots", {})
    car_map = state.setdefault("partner_cars", {})
    cleaned = {"1": slots[0] if len(slots) > 0 else "", "2": slots[1] if len(slots) > 1 else ""}
    if cleaned["1"] or cleaned["2"]:
        car_slots[p_uid] = cleaned
    else:
        car_slots.pop(p_uid, None)
    if cleaned["1"]:
        car_map[p_uid] = cleaned["1"]
    elif cleaned["2"]:
        car_map[p_uid] = cleaned["2"]
    else:
        car_map.pop(p_uid, None)


def _with_locked_state(
    uid: str,
    fn: Callable[[dict[str, Any]], tuple[bool, Any]],
) -> tuple[dict[str, Any], Any]:
    with player_state._STATE_LOCK:
        state = player_state.load_player(uid)
        dirty, result = fn(state)
        if dirty:
            player_state.save_player(uid, state)
        return state, result


def _with_locked_sync_state(
    uid: str,
    fn: Callable[[dict[str, Any]], tuple[bool, Any]],
) -> tuple[dict[str, Any], bool, Any]:
    with player_state._STATE_LOCK:
        state = player_state.load_player(uid)
        dirty, result = fn(state)
        if dirty:
            player_state.save_player(uid, state)
        return state, bool(dirty), result


def _handle_10201_partner_list(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    player_state.recompute_all_powers(state, include_talents_poten=True)
    return [("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": state.get("partners", [])}))]


def _handle_10202_partner_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10202, body) if body else {}
    p_uid = str(req.get("uid", ""))
    state = player_state.load_player(sess.uid)
    partner = _find_partner(state, p_uid)
    if partner is None:
        return [
            (
                "SEND",
                30202,
                proto_schema.encode_by_id(
                    30202,
                    {"combat": 0, "props": [], "series": "", "training_props": [], "up_level": 0, "uid": p_uid},
                ),
            )
        ]

    combat, kvv_props, _ = _partner_spec_and_props(state, partner)
    partner["power"] = combat
    return [
        (
            "SEND",
            30202,
            proto_schema.encode_by_id(
                30202,
                {
                    "combat": combat,
                    "props": kvv_props,
                    "series": "",
                    "training_props": partner.get("training_props", []),
                    "up_level": _compute_onekey_up_level(state, partner),
                    "uid": p_uid,
                },
            ),
        )
    ]


def _handle_10206_partner_upgrade(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10206, body) if body else {}
    p_uid = str(req.get("uid", ""))
    req_levels = max(1, int(req.get("level", 1) or 1))
    lvup_cfg = config_loader.get_table("partnerLvUpConfig")
    break_cfg = config_loader.get_table("partnerBreakConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, {"success": 0, "combat": 0, "props": [], "up_level": 0}

        cur_lv = int(partner.get("level", 1))
        cur_star = int(partner.get("star", 0))
        cap, max_star = _partner_level_cap(partner)

        # Breakthrough when at current tier cap and higher break tier exists
        if cur_lv >= cap and cur_star < max_star and str(cur_star + 1) in break_cfg:
            next_star = cur_star + 1
            b_row = break_cfg[str(next_star)]
            costs = b_row.get("materials_cost") or []
            if not _deduct_costs(state, costs):
                combat, kvv_props, _ = _partner_spec_and_props(state, partner)
                return False, {"success": 0, "combat": combat, "props": kvv_props, "up_level": 0}
            partner["star"] = next_star
            _recompute_all_with_talents(state)
            combat, kvv_props, _ = _partner_spec_and_props(state, partner)
            return True, {
                "success": 1,
                "combat": combat,
                "props": kvv_props,
                "up_level": _compute_onekey_up_level(state, partner),
            }

        if cur_lv >= cap:
            combat, kvv_props, _ = _partner_spec_and_props(state, partner)
            return False, {"success": 0, "combat": combat, "props": kvv_props, "up_level": 0}

        target_lv = min(cap, cur_lv + req_levels)
        agg_costs: list[list[int]] = []
        actual_lv = cur_lv
        for lv in range(cur_lv, target_lv):
            row = lvup_cfg.get(str(lv))
            if not isinstance(row, dict):
                break
            step_costs = row.get("materials_cost") or []
            candidate = agg_costs + list(step_costs)
            if not _can_afford_all(state, candidate):
                break
            agg_costs = candidate
            actual_lv = lv + 1

        if actual_lv <= cur_lv or not _deduct_costs(state, agg_costs):
            combat, kvv_props, _ = _partner_spec_and_props(state, partner)
            return False, {"success": 0, "combat": combat, "props": kvv_props, "up_level": 0}

        partner["level"] = actual_lv
        _recompute_all_with_talents(state)
        combat, kvv_props, _ = _partner_spec_and_props(state, partner)
        return True, {
            "success": 1,
            "combat": combat,
            "props": kvv_props,
            "up_level": _compute_onekey_up_level(state, partner),
        }

    state, res = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if res.get("success") == 1:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30206, proto_schema.encode_by_id(30206, res)))
    return packets


def _cleanup_consumed_partner_aux(state: dict[str, Any], f_uid: str) -> None:
    target = str(f_uid)
    for key in (
        "partner_equips",
        "partner_cars",
        "partner_car_slots",
        "partner_drill",
        "partner_talents",
        "partner_poten",
        "partner_jinhua",
        "partner_pj",
        "partner_guizhen",
        "partner_god_equips",
        "partner_gods",
        "partner_training",
        "partner_temper",
        "partner_skins",
        "partner_skin_stars",
        "partner_assists",
    ):
        mapping = state.get(key)
        if isinstance(mapping, dict):
            mapping.pop(target, None)
    holy_shown = state.get("partner_holy_shown")
    if isinstance(holy_shown, list) and target in holy_shown:
        state["partner_holy_shown"] = [x for x in holy_shown if str(x) != target]


def _do_partner_up_star(
    uid: str,
    p_uid: str,
    req_cid: int,
    fodder_uids: list[str],
    *,
    allow_multistep: bool = False,
) -> list[tuple[str, int, bytes]]:
    star_cfg = config_loader.get_table("partnerStarUpConfig")
    partner_cfg = config_loader.get_table("partnerConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, {"success": 0, "props": [], "tool": []}

        old_cid = int(partner.get("cid", 0))
        cfg = star_cfg.get(str(old_cid), {})
        step_next = int(cfg.get("next_id", 0) or 0) if isinstance(cfg, dict) else 0
        next_cid = req_cid if req_cid > 0 else step_next
        if next_cid <= 0 or next_cid == old_cid or str(next_cid) not in partner_cfg:
            _, _, kv_props = _partner_spec_and_props(state, partner)
            return False, {"success": 0, "props": kv_props, "tool": []}

        # Walk evolution chain along partnerStarUpConfig.next_id (1 step for 10216, multi-step for 10269)
        chain_rows: list[dict[str, Any]] = []
        if isinstance(cfg, dict) and step_next > 0:
            if not allow_multistep:
                if next_cid != step_next:
                    _, _, kv_props = _partner_spec_and_props(state, partner)
                    return False, {"success": 0, "props": kv_props, "tool": []}
                chain_rows.append(cfg)
            else:
                cur_cid = old_cid
                visited: set[int] = set()
                reached = False
                for _ in range(12):
                    if cur_cid in visited:
                        break
                    visited.add(cur_cid)
                    row = star_cfg.get(str(cur_cid))
                    if not isinstance(row, dict):
                        break
                    hop_next = int(row.get("next_id", 0) or 0)
                    if hop_next <= 0:
                        break
                    chain_rows.append(row)
                    if hop_next == next_cid:
                        reached = True
                        break
                    cur_cid = hop_next
                if not reached:
                    _, _, kv_props = _partner_spec_and_props(state, partner)
                    return False, {"success": 0, "props": kv_props, "tool": []}
        elif req_cid <= 0:
            _, _, kv_props = _partner_spec_and_props(state, partner)
            return False, {"success": 0, "props": kv_props, "tool": []}

        old_row = partner_cfg.get(str(old_cid))
        new_row = partner_cfg[str(next_cid)]
        if (
            isinstance(old_row, dict)
            and old_row.get("same_id") is not None
            and new_row.get("same_id") is not None
            and int(old_row["same_id"]) != int(new_row["same_id"])
        ):
            _, _, kv_props = _partner_spec_and_props(state, partner)
            return False, {"success": 0, "props": kv_props, "tool": []}
        if not chain_rows and isinstance(old_row, dict):
            if int(new_row.get("quality", 0) or 0) <= int(old_row.get("quality", 0) or 0):
                _, _, kv_props = _partner_spec_and_props(state, partner)
                return False, {"success": 0, "props": kv_props, "tool": []}

        # Verify all fodder UIDs exist and are neither self, duplicate, active team, nor locked partners
        seen_fodder: set[str] = set()
        for f_uid in fodder_uids:
            f_partner = _find_partner(state, f_uid)
            if (
                not f_uid
                or f_uid in seen_fodder
                or not _is_consumable_fodder_partner(f_partner, exclude_uid=p_uid, state=state)
            ):
                _, _, kv_props = _partner_spec_and_props(state, partner)
                return False, {"success": 0, "props": kv_props, "tool": []}
            seen_fodder.add(f_uid)

        costs: list[list[int]] = []
        for step_row in chain_rows:
            if isinstance(step_row.get("materials_cost"), (list, tuple)) and len(step_row["materials_cost"]) >= 2:
                costs.append([int(step_row["materials_cost"][0]), int(step_row["materials_cost"][1])])
            if isinstance(step_row.get("materials_spe_cost"), (list, tuple)) and len(step_row["materials_spe_cost"]) >= 2:
                costs.append([int(step_row["materials_spe_cost"][0]), int(step_row["materials_spe_cost"][1])])

        if not _deduct_costs(state, costs):
            _, _, kv_props = _partner_spec_and_props(state, partner)
            return False, {"success": 0, "props": kv_props, "tool": []}

        for f_uid in fodder_uids:
            player_state.remove_partner(state, f_uid)
            _cleanup_consumed_partner_aux(state, f_uid)

        new_row = partner_cfg[str(next_cid)]
        partner["cid"] = next_cid
        partner["qual"] = int(new_row.get("quality", partner.get("qual", 5)))
        if new_row.get("skin_id") is not None:
            partner["carry"] = str(new_row["skin_id"])

        player_state.sync_partner_haveall(state)
        _recompute_all_with_talents(state)
        _, _, kv_props = _partner_spec_and_props(state, partner)
        return True, {"success": 1, "props": kv_props, "tool": []}

    state, res = _with_locked_state(uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if res.get("success") == 1:
        push_fetter = {
            "partnerInfo": [str(c) for c in state.get("partner_haveall", [])],
            "fetter_id": [str(f) for f in state.get("partner_fetters", [])],
        }
        packets.append(("PUSH", 50013, proto_schema.encode_by_id(50013, push_fetter)))
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30216, proto_schema.encode_by_id(30216, res)))
    return packets


def _handle_10216_partner_up_star(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10216, body) if body else {}
    p_uid = str(req.get("puid", ""))
    req_cid = int(req.get("cid", 0) or 0)
    fodder_uids = [str(u) for u in (req.get("uids") or []) if str(u)]
    return _do_partner_up_star(sess.uid, p_uid, req_cid, fodder_uids, allow_multistep=False)


def _equip_response_packet(state: dict[str, Any], p_uid: str) -> tuple[str, int, bytes]:
    partner = _find_partner(state, p_uid)
    combat = int(partner.get("power", 0)) if partner else 0
    slots = _get_equip_slots(state, p_uid)
    return (
        "SEND",
        30204,
        proto_schema.encode_by_id(30204, {"equip": slots, "combat": combat, "god": 0}),
    )


def _handle_10204_partner_equip(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10204, body) if body else {}
    p_uid = str(req.get("uid", ""))
    state = player_state.load_player(sess.uid)
    return [_equip_response_packet(state, p_uid)]


def _equip_score(item: dict[str, Any], eq_cfg: dict[str, Any]) -> tuple[int, int, int]:
    row = eq_cfg.get(str(int(item.get("cid", 0))), {})
    qual = int(row.get("quality", 0))
    star = int(row.get("star", 0))
    attr_sum = sum(int(v) for v in (row.get("attribute") or {}).values())
    return (qual, star, attr_sum)


def _equip_best_slots(
    state: dict[str, Any],
    p_uid: str,
    eq_cfg: dict[str, Any],
    target_slots: tuple[int, ...] = (1, 2, 3, 4),
) -> bool:
    p_equips = state.setdefault("partner_equips", {}).setdefault(p_uid, {})
    changed = False
    for slot in target_slots:
        slot_key = str(slot)
        cur_uid = str(p_equips.get(slot_key, "") or "")
        cur_item = _find_bag_item(state, cur_uid) if cur_uid else None

        candidates = [
            it for it in state.get("bag", [])
            if (int(it.get("type", 0)) == 2 or str(it.get("cid", "")).startswith("206"))
            and int((eq_cfg.get(str(int(it.get("cid", 0))), {})).get("category", 0)) == slot
            and str(it.get("cuid", "") or "") in ("", "0", p_uid)
        ]
        if not candidates:
            continue
        best = max(candidates, key=lambda it: _equip_score(it, eq_cfg))
        best_uid = str(best.get("uid", ""))
        if cur_item is not None and _equip_score(cur_item, eq_cfg) >= _equip_score(best, eq_cfg):
            continue
        if cur_item is not None:
            cur_item["cuid"] = ""
        for k, v in list(p_equips.items()):
            if str(v) == best_uid and k != slot_key:
                p_equips.pop(k, None)
        best["cuid"] = p_uid
        p_equips[slot_key] = best_uid
        changed = True
    if changed:
        _recompute_all_with_talents(state)
    return changed


def _handle_10209_partner_equip_up(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10209, body) if body else {}
    p_uid = str(req.get("uid", ""))
    e_uid = str(req.get("euid", ""))
    req_index = int(req.get("index", 0) or 0)
    eq_cfg = config_loader.get_table("equipmentConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        partner = _find_partner(state, p_uid)
        if partner is None or req_index < 0 or req_index > 4:
            return False, None

        # Client PartnerInfoPage "一键穿戴" sends 10209 with euid="0" (or "") and index=0
        if e_uid in ("", "0"):
            slots = (req_index,) if 1 <= req_index <= 4 else (1, 2, 3, 4)
            return _equip_best_slots(state, p_uid, eq_cfg, target_slots=slots), None

        item = _find_bag_item(state, e_uid)
        if not _is_normal_equip_item(item, eq_cfg):
            return False, None
        cid_str = str(int(item.get("cid", 0) or 0))
        row = eq_cfg.get(cid_str, {})
        cat = int(row.get("category", 0) or 0)
        if 1 <= cat <= 4:
            if 1 <= req_index <= 4 and req_index != cat:
                return False, None
            slot = cat
        else:
            slot = req_index if 1 <= req_index <= 4 else 1
        if slot < 1 or slot > 4:
            return False, None
        slot_key = str(slot)

        old_owner = str(item.get("cuid", "") or "")
        if old_owner and old_owner != p_uid:
            if int(item.get("is_lock", 0) or 0) != 0:
                return False, None
            owner_map = (state.get("partner_equips") or {}).get(old_owner)
            if isinstance(owner_map, dict):
                for k, v in list(owner_map.items()):
                    if str(v) == e_uid:
                        owner_map.pop(k, None)

        p_equips = state.setdefault("partner_equips", {}).setdefault(p_uid, {})
        for k, v in list(p_equips.items()):
            if str(v) == e_uid and k != slot_key:
                p_equips.pop(k, None)
        prev_euid = str(p_equips.get(slot_key, "") or "")
        if prev_euid and prev_euid != e_uid:
            prev_item = _find_bag_item(state, prev_euid)
            if prev_item is not None and str(prev_item.get("cuid", "")) == p_uid:
                prev_item["cuid"] = ""

        p_equips[slot_key] = e_uid
        item["cuid"] = p_uid
        _recompute_all_with_talents(state)
        return True, None

    state, changed, _ = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(_equip_response_packet(state, p_uid))
    return packets


def _handle_10210_partner_equip_down(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10210, body) if body else {}
    p_uid = str(req.get("uid", ""))
    e_uid = str(req.get("euid", ""))
    req_index = int(req.get("index", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        p_equips = (state.get("partner_equips") or {}).get(p_uid)
        if not isinstance(p_equips, dict):
            return False, None

        removed_uids: list[str] = []
        if 1 <= req_index <= 4 and str(req_index) in p_equips:
            removed_uids.append(str(p_equips.pop(str(req_index))))
        elif e_uid and e_uid != "0":
            for k, v in list(p_equips.items()):
                if str(v) == e_uid:
                    removed_uids.append(str(p_equips.pop(k)))
        else:
            removed_uids.extend(str(v) for v in p_equips.values() if v)
            p_equips.clear()

        if not removed_uids:
            return False, None

        for r_uid in removed_uids:
            it = _find_bag_item(state, r_uid)
            if it is not None and str(it.get("cuid", "")) == p_uid:
                it["cuid"] = ""

        _recompute_all_with_talents(state)
        return True, None

    state, changed, _ = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(_equip_response_packet(state, p_uid))
    return packets


def _handle_10215_partner_equip_one(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10215, body) if body else {}
    p_uid = str(req.get("uid", ""))
    eq_cfg = config_loader.get_table("equipmentConfig")

    def _mutate(st: dict[str, Any]) -> tuple[bool, bool]:
        if _find_partner(st, p_uid) is None:
            return False, False
        ok = _equip_best_slots(st, p_uid, eq_cfg)
        return ok, ok

    state, changed = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(_equip_response_packet(state, p_uid))
    return packets


def _car_response_packet(state: dict[str, Any], p_uid: str) -> tuple[str, int, bytes]:
    partner = _find_partner(state, p_uid)
    combat = int(partner.get("power", 0)) if partner else 0
    slots = _get_car_slots(state, p_uid)
    return ("SEND", 30205, proto_schema.encode_by_id(30205, {"uid": slots, "combat": combat}))


def _handle_10205_partner_car(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10205, body) if body else {}
    p_uid = str(req.get("uid", ""))
    state = player_state.load_player(sess.uid)
    return [_car_response_packet(state, p_uid)]


def _handle_10212_car_up(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10212, body) if body else {}
    p_uid = str(req.get("uid", ""))
    c_uid = str(req.get("cuid", ""))
    raw_index = int(req.get("index", 1) or 1)

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        if raw_index not in (1, 2):
            return False, None
        slot_idx = 1 if raw_index == 2 else 0
        partner = _find_partner(state, p_uid)
        item = _find_bag_item(state, c_uid)
        if partner is None or not _is_car_item(item):
            return False, None

        old_owner = str(item.get("cuid", "") or "")
        if old_owner and old_owner != p_uid:
            if int(item.get("is_lock", 0) or 0) != 0:
                return False, None
            old_slots = _get_car_slots(state, old_owner)
            old_slots = ["" if s == c_uid else s for s in old_slots]
            _sync_car_state(state, old_owner, old_slots)

        slots = _get_car_slots(state, p_uid)
        prev_cuid = slots[slot_idx]
        if prev_cuid and prev_cuid != c_uid:
            prev_item = _find_bag_item(state, prev_cuid)
            if prev_item is not None and str(prev_item.get("cuid", "")) == p_uid:
                prev_item["cuid"] = ""

        # Ensure same car isn't duplicated across both slots
        other_idx = 1 - slot_idx
        if slots[other_idx] == c_uid:
            slots[other_idx] = ""

        slots[slot_idx] = c_uid
        item["cuid"] = p_uid
        _sync_car_state(state, p_uid, slots)
        _recompute_all_with_talents(state)
        return True, None

    state, changed, _ = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(_car_response_packet(state, p_uid))
    return packets


def _handle_10213_car_down(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10213, body) if body else {}
    p_uid = str(req.get("uid", ""))
    req_index = int(req.get("index", 0) or 0)
    c_uid = str(req.get("cuid", ""))

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        slots = _get_car_slots(state, p_uid)
        removed: list[str] = []
        if req_index in (1, 2):
            idx = req_index - 1
            if slots[idx]:
                removed.append(slots[idx])
                slots[idx] = ""
        elif c_uid and c_uid != "0":
            for i in range(2):
                if slots[i] == c_uid:
                    removed.append(slots[i])
                    slots[i] = ""
        else:
            removed.extend(s for s in slots if s)
            slots = ["", ""]

        if not removed:
            return False, None

        for r_uid in removed:
            it = _find_bag_item(state, r_uid)
            if it is not None and str(it.get("cuid", "")) == p_uid:
                it["cuid"] = ""
        _sync_car_state(state, p_uid, slots)
        _recompute_all_with_talents(state)
        return True, None

    state, changed, _ = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(_car_response_packet(state, p_uid))
    return packets


def _car_props_as_kv(item: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    props = item.get("props") or []
    if isinstance(props, dict):
        for k, v in props.items():
            out.append({"key": str(k), "value": int(v)})
    elif isinstance(props, list):
        for entry in props:
            if isinstance(entry, dict):
                out.append({"key": str(entry.get("key", "")), "value": int(entry.get("value", 0))})
            elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
                out.append({"key": str(entry[0]), "value": int(entry[1])})
    return out


def _weighted_choice_int(rate_map: dict[str, Any]) -> int:
    choices: list[int] = []
    weights: list[float] = []
    for k, w in (rate_map or {}).items():
        if str(k).lstrip("-").isdigit():
            wt = float(w or 0)
            if wt > 0:
                choices.append(int(k))
                weights.append(wt)
    if not choices:
        return 0
    return int(random.choices(choices, weights=weights, k=1)[0])


def _handle_10222_car_recast(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10222, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    c_uid = str(req.get("uid", ""))
    eq_cfg = config_loader.get_table("equipmentConfig")
    car_cur = config_loader.get_table("carCurrencyConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, bool, dict[str, Any]]:
        item = _find_bag_item(state, c_uid)
        if item is None:
            return False, False, {"type": 1, "props": [], "skills": [], "recast_num": 0, "skill_ids": []}

        cid_str = str(int(item.get("cid", 0)))
        eq_row = eq_cfg.get(cid_str, {}) if isinstance(eq_cfg.get(cid_str), dict) else {}
        pending = state.setdefault("car_recast_pending", {})
        wish_map = state.get("car_wish_skills") or {}
        car_same_id_str = str(eq_row.get("car_same_id") or eq_row.get("same_id") or "")
        wished_raw = wish_map.get(car_same_id_str) or state.get("car_xuan_skills") or []
        wished_list = [int(s) for s in wished_raw if int(s) > 0]
        cur_recast_num = int(item.get("recast_num", 0) or 0)

        if req_type == 1:
            preview = pending.get(c_uid)
            if preview:
                return False, False, {
                    "type": 1,
                    "props": preview["props"],
                    "skills": preview["skills"],
                    "recast_num": cur_recast_num,
                    "skill_ids": wished_list,
                }
            return False, False, {
                "type": 1,
                "props": [],
                "skills": [],
                "recast_num": cur_recast_num,
                "skill_ids": wished_list,
            }

        if req_type == 5:
            had_pending = pending.pop(c_uid, None) is not None
            return had_pending, False, {
                "type": 5,
                "props": [],
                "skills": [],
                "recast_num": cur_recast_num,
                "skill_ids": wished_list,
            }

        if int(item.get("is_lock", 0) or 0) != 0:
            return False, False, {
                "type": 1,
                "props": [],
                "skills": [],
                "recast_num": cur_recast_num,
                "skill_ids": wished_list,
            }

        if req_type in (2, 4):
            raw_refit = eq_row.get("refit_id") or eq_row.get("initial_id")
            refit_ids = (
                list(raw_refit)
                if isinstance(raw_refit, (list, tuple))
                else ([raw_refit] if raw_refit is not None and raw_refit != "" else [])
            )
            if not refit_ids:
                return False, False, {
                    "type": 1,
                    "props": [],
                    "skills": [],
                    "recast_num": cur_recast_num,
                    "skill_ids": wished_list,
                }
            costs = [
                [int(c[0]), int(c[1])]
                for c in (eq_row.get("cost") or (car_cur.get("reforge") or {}).get("cost") or [])
                if isinstance(c, (list, tuple)) and len(c) >= 2
            ]
            refit_luck_cfg = car_cur.get("refit_luck") or {}
            qual_str = str(int(eq_row.get("quality", 5) or 5))
            luck_row = refit_luck_cfg.get(qual_str) if isinstance(refit_luck_cfg.get(qual_str), dict) else {}
            if req_type == 4:
                luck_item = refit_luck_cfg.get("luck_item") or (luck_row or {}).get("luck_item")
                if isinstance(luck_item, (list, tuple)) and len(luck_item) >= 2:
                    costs.append([int(luck_item[0]), int(luck_item[1])])

            if costs and not _deduct_costs(state, costs):
                return False, False, {
                    "type": 1,
                    "props": [],
                    "skills": [],
                    "recast_num": cur_recast_num,
                    "skill_ids": wished_list,
                }

            refit_tbl = car_cur.get("refit") or car_cur.get("initial") or {}
            new_props: list[dict[str, Any]] = []
            rcfg = refit_tbl.get(str(refit_ids[0]), {}) if isinstance(refit_tbl.get(str(refit_ids[0])), dict) else {}
            attr_list = rcfg.get("attribute_list") or {}
            for ak, bounds in attr_list.items():
                val: int | None = None
                if isinstance(bounds, (list, tuple)) and bounds:
                    if isinstance(bounds[0], dict):
                        nks = [int(k) for d in bounds if isinstance(d, dict) for k in d.keys() if str(k).lstrip("-").isdigit()]
                        val = random.choice(nks) if nks else 0
                    elif len(bounds) >= 2 and isinstance(bounds[0], (int, float)) and isinstance(bounds[1], (int, float)):
                        lo, hi = int(bounds[0]), int(bounds[1])
                        val = random.randint(min(lo, hi), max(lo, hi))
                    elif isinstance(bounds[0], (int, float)):
                        val = int(bounds[0])
                elif isinstance(bounds, dict) and bounds:
                    nks = [int(k) for k in bounds.keys() if str(k).lstrip("-").isdigit()]
                    val = random.choice(nks) if nks else 0
                elif isinstance(bounds, (int, float)):
                    val = int(bounds)
                if val is not None:
                    new_props.append({"key": str(ak), "value": int(val)})
            if not new_props:
                new_props = _car_props_as_kv(item)

            skill_pool: list[int] = []
            raw_sk = car_cur.get("skill_list") or []
            groups = raw_sk.values() if isinstance(raw_sk, dict) else raw_sk
            for group in groups:
                if isinstance(group, list):
                    skill_pool.extend(int(s) for s in group if str(s).lstrip("-").isdigit())
                elif isinstance(group, dict):
                    skill_pool.extend(int(s) for s in group.keys() if str(s).lstrip("-").isdigit())
                    for v in group.values():
                        if isinstance(v, list):
                            skill_pool.extend(int(s) for s in v if str(s).lstrip("-").isdigit())
                        elif isinstance(v, (int, str)) and str(v).lstrip("-").isdigit():
                            skill_pool.append(int(v))
            wished = [s for s in wished_list if not skill_pool or s in skill_pool]
            luck_limit = int((luck_row or {}).get("luck_limit", 0) or 0)
            luck_rates = (luck_row or {}).get("skill_rate") or {}

            next_recast_num = cur_recast_num + 1
            is_lucky = req_type == 4 or (luck_limit > 0 and next_recast_num >= luck_limit)
            new_skills: list[int] = []
            skill_slots = list(refit_ids[1:])
            if not skill_slots and (wished or skill_pool):
                q_val = int(eq_row.get("quality", 1) or 1)
                default_cnt = max(len(item.get("skills") or []), 2 if q_val >= 5 else (1 if q_val >= 4 else 0))
                skill_slots = [0] * default_cnt
            for slot_idx, rid in enumerate(skill_slots):
                slot_cfg = refit_tbl.get(str(rid), {}) if isinstance(refit_tbl.get(str(rid)), dict) else {}
                s_rate = dict(slot_cfg.get("skill_rate") or {})
                for used_s in new_skills:
                    s_rate.pop(str(used_s), None)
                chosen = 0
                if slot_idx == 0 and wished:
                    avail_w = [s for s in wished if s not in new_skills]
                    if avail_w:
                        chosen = random.choice(avail_w)
                if chosen <= 0 and is_lucky and luck_rates:
                    filtered_lr = {k: v for k, v in luck_rates.items() if int(k) not in new_skills}
                    chosen = _weighted_choice_int(filtered_lr or luck_rates)
                if chosen <= 0 and s_rate:
                    chosen = _weighted_choice_int(s_rate)
                if chosen <= 0 and skill_pool:
                    avail_pool = [s for s in skill_pool if s not in new_skills] or skill_pool
                    chosen = random.choice(avail_pool)
                if chosen > 0:
                    new_skills.append(chosen)

            item["recast_num"] = 0 if (req_type == 4 and luck_limit > 0 and cur_recast_num >= luck_limit) else next_recast_num
            pending[c_uid] = {"props": new_props, "skills": new_skills}
            return True, True, {
                "type": req_type,
                "props": new_props,
                "skills": new_skills,
                "recast_num": int(item["recast_num"]),
                "skill_ids": wished_list,
            }

        if req_type == 3:
            preview = pending.pop(c_uid, None)
            if not preview:
                return False, False, {
                    "type": 3,
                    "props": [],
                    "skills": [],
                    "recast_num": cur_recast_num,
                    "skill_ids": wished_list,
                }
            item["props"] = preview["props"]
            item["skills"] = preview["skills"]
            _recompute_all_with_talents(state)
            return True, True, {
                "type": 3,
                "props": [],
                "skills": [],
                "recast_num": cur_recast_num,
                "skill_ids": wished_list,
            }

        return False, False, {
            "type": 1,
            "props": [],
            "skills": [],
            "recast_num": cur_recast_num,
            "skill_ids": wished_list,
        }

    meta_push = {"val": False}

    def _mutate_wrap(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        dirty, should_push, out = _mutate(state)
        meta_push["val"] = should_push
        return dirty, out

    state, res = _with_locked_state(sess.uid, _mutate_wrap)
    packets: list[tuple[str, int, bytes]] = []
    if meta_push["val"]:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30222, proto_schema.encode_by_id(30222, res)))
    return packets


def _fetter_qualifying_count(state: dict[str, Any], f_row: dict[str, Any], partner_cfg: dict[str, Any]) -> int:
    best_qual_by_sid: dict[int, int] = {}
    raw_haveall = state.get("partner_haveall")
    if isinstance(raw_haveall, (list, tuple, set)):
        for c in raw_haveall:
            ci = _safe_int(c, 0)
            if ci <= 0:
                continue
            p_row = partner_cfg.get(str(ci)) if isinstance(partner_cfg.get(str(ci)), dict) else {}
            sid = _safe_int(p_row.get("same_id"), ci) or ci
            qual = _safe_int(p_row.get("quality"), ci % 100)
            if qual > best_qual_by_sid.get(sid, 0):
                best_qual_by_sid[sid] = qual
    raw_partners = state.get("partners")
    if isinstance(raw_partners, list):
        for p in raw_partners:
            if not isinstance(p, dict):
                continue
            ci = _safe_int(p.get("cid"), 0)
            if ci <= 0:
                continue
            p_row = partner_cfg.get(str(ci)) if isinstance(partner_cfg.get(str(ci)), dict) else {}
            sid = _safe_int(p_row.get("same_id"), ci) or ci
            qual = max(_safe_int(p.get("qual"), 0), _safe_int(p_row.get("quality"), 0))
            if qual > best_qual_by_sid.get(sid, 0):
                best_qual_by_sid[sid] = qual

    cnt = 0
    seen_sids: set[int] = set()
    default_qual = _safe_int(f_row.get("quality"), 5) or 5
    raw_fetter_cids = f_row.get("fetter")
    if isinstance(raw_fetter_cids, (list, tuple)):
        for req_c in raw_fetter_cids:
            rc = _safe_int(req_c, 0)
            if rc <= 0:
                continue
            r_row = partner_cfg.get(str(rc)) if isinstance(partner_cfg.get(str(rc)), dict) else {}
            sid = _safe_int(r_row.get("same_id"), rc) or rc
            if sid in seen_sids:
                continue
            seen_sids.add(sid)
            req_qual = _safe_int(r_row.get("quality"), default_qual) or default_qual
            if best_qual_by_sid.get(sid, 0) >= req_qual:
                cnt += 1
    return cnt


def _fetter_info_payload(state: dict[str, Any], cid_raw: str) -> dict[str, Any]:
    fetter_cfg = config_loader.get_table("partnerFetterConfig") or {}
    partner_cfg = config_loader.get_table("partnerConfig") or {}
    raw_fetters = state.get("partner_fetters")
    active_ids = (
        {_safe_int(f, 0) for f in raw_fetters if _safe_int(f, 0) > 0}
        if isinstance(raw_fetters, (list, tuple, set))
        else set()
    )

    if _is_ascii_digits(str(cid_raw)):
        cid_num = int(str(cid_raw))
        if 1 <= cid_num <= 20:
            serial_num = cid_num
        else:
            serial_num = 1
            for fid_str, frow in sorted(fetter_cfg.items()):
                if not _is_ascii_digits(fid_str) or not isinstance(frow, dict):
                    continue
                f_cids = [_safe_int(x, 0) for x in (frow.get("fetter") or []) if _safe_int(x, 0) > 0]
                if cid_num in f_cids:
                    serial_num = ((int(fid_str) % 100) // 10) + 1
                    break
    else:
        serial_num = 1
    fetter_kv: list[dict[str, str]] = []
    pre_list: list[int] = []

    groups: dict[int, list[int]] = {}
    for fid_str in fetter_cfg:
        if _is_ascii_digits(fid_str):
            fid = int(fid_str)
            groups.setdefault(fid - (fid % 10), []).append(fid)

    for _grp, fids in sorted(groups.items()):
        fids.sort()
        active_in_grp = [f for f in fids if f in active_ids]
        cur_fid = max(active_in_grp) if active_in_grp else fids[0]
        row = fetter_cfg.get(str(cur_fid)) if isinstance(fetter_cfg.get(str(cur_fid)), dict) else {}
        req_num = _safe_int(row.get("num"), 1) or 1
        owned_cnt = _fetter_qualifying_count(state, row, partner_cfg)
        if cur_fid in active_ids:
            next_id = _safe_int(row.get("fetter_next"), 0)
            if next_id and next_id not in active_ids and isinstance(fetter_cfg.get(str(next_id)), dict):
                next_row = fetter_cfg[str(next_id)]
                next_req = _safe_int(next_row.get("num"), 1) or 1
                next_cnt = _fetter_qualifying_count(state, next_row, partner_cfg)
                st_code = 1 if next_cnt >= next_req else 2
                fetter_kv.append({"key": str(next_id), "value": f"{st_code}_{next_cnt}"})
                pre_list.append(cur_fid)
            else:
                fetter_kv.append({"key": str(cur_fid), "value": f"0_{owned_cnt}"})
        else:
            state_code = 1 if owned_cnt >= req_num else 2
            fetter_kv.append({"key": str(cur_fid), "value": f"{state_code}_{owned_cnt}"})

    return {"fetter": fetter_kv, "serial_number": serial_num, "pre_fetterid": pre_list}


def _handle_10207_fetter_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10207, body) if body else {}
    state = player_state.load_player(sess.uid)
    payload = _fetter_info_payload(state, str(req.get("cid", "1")))
    return [("SEND", 30207, proto_schema.encode_by_id(30207, payload))]


def _handle_10208_fetter_active(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10208, body) if body else {}
    fetter_id = _safe_int(req.get("fetter_id"), 0)
    fetter_cfg = config_loader.get_table("partnerFetterConfig") or {}

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        if fetter_id <= 0 or (fetter_cfg and not isinstance(fetter_cfg.get(str(fetter_id)), dict)):
            return False, -1
        grp = fetter_id - (fetter_id % 10)
        raw_fetters = state.get("partner_fetters")
        fetters = (
            [_safe_int(f, 0) for f in raw_fetters if _safe_int(f, 0) > 0]
            if isinstance(raw_fetters, (list, tuple, set))
            else []
        )
        if fetter_id in fetters:
            return False, -1
        prev_id = 0
        kept: list[int] = []
        for f in fetters:
            if (f - (f % 10)) == grp:
                if f > fetter_id:
                    return False, -1
                prev_id = max(prev_id, f)
            else:
                kept.append(f)
        kept.append(fetter_id)
        state["partner_fetters"] = sorted(set(kept))
        _recompute_all_with_talents(state)
        return True, prev_id

    state, prev_id = _with_locked_state(sess.uid, _mutate)
    if prev_id < 0:
        return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10208, "success": 0}))]
    serial_num = ((fetter_id % 100) // 10) + 1 if fetter_id > 0 else 1
    res_payload = {
        "fetter": str(fetter_id),
        "serial_number": serial_num,
        "fetter_id": fetter_id,
        "pre_fetterid": prev_id,
    }
    raw_have = state.get("partner_haveall")
    push_fetter = {
        "partnerInfo": [str(c) for c in (raw_have if isinstance(raw_have, (list, tuple)) else [])],
        "fetter_id": [str(f) for f in (state.get("partner_fetters") or [])],
    }
    return [
        ("PUSH", 50013, proto_schema.encode_by_id(50013, push_fetter)),
        *handlers.push_full_sync(state, kind="PUSH"),
        ("SEND", 30208, proto_schema.encode_by_id(30208, res_payload)),
    ]


def _handle_10211_partner_haveall(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    def _mutate(state: dict[str, Any]) -> tuple[bool, list[int]]:
        before = list(state.get("partner_haveall") or [])
        haveall = player_state.sync_partner_haveall(state)
        raw_ids = [int(c) for c in haveall]

        partner_cfg = config_loader.get_table("partnerConfig")
        by_same_atlas: dict[int, list[int]] = {}
        for k, row in partner_cfg.items():
            if not isinstance(row, dict):
                continue
            if int(row.get("show", 1) or 1) != 1 and row.get("same_id") is not None:
                sid = int(row.get("same_id", 0) or 0)
                if sid > 0:
                    try:
                        by_same_atlas.setdefault(sid, []).append(int(k))
                    except ValueError:
                        continue  # skip non-numeric partner config key

        seen: set[int] = set(raw_ids)
        out_ids = list(raw_ids)
        for cid in raw_ids:
            row = partner_cfg.get(str(cid))
            if not isinstance(row, dict):
                continue
            sid = int(row.get("same_id", 0) or 0)
            for ac in by_same_atlas.get(sid, ()):
                if ac not in seen:
                    seen.add(ac)
                    out_ids.append(ac)
        return haveall != before, out_ids

    _state, id_list = _with_locked_state(sess.uid, _mutate)
    return [("SEND", 30211, proto_schema.encode_by_id(30211, {"id_list": id_list}))]


def _collect_partner_skins(state: dict[str, Any], partner: dict[str, Any]) -> list[str]:
    partner_cfg = config_loader.get_table("partnerConfig")
    skin_cfg = config_loader.get_table("partnerSkinConfig") or {}
    cid_str = str(int(partner.get("cid", 0)))
    cid_prefix = cid_str[:6]
    raw_p = partner_cfg.get(cid_str, {})
    skins: list[str] = []
    seen: set[str] = set()
    skins_map = state.get("partner_skins") if isinstance(state.get("partner_skins"), dict) else {}
    settings_obj = state.get("settings") if isinstance(state.get("settings"), dict) else {}
    global_unlocked: list[Any] = []
    for src in (skins_map.get("_unlocked"), settings_obj.get("unlocked_skins")):
        if isinstance(src, (list, tuple, set)):
            for cand in src:
                cs = str(cand).strip()
                res_id = str((skin_cfg.get(cs) or {}).get("res_id", "") or "")
                if cs and (not res_id or res_id[:6] == cid_prefix):
                    global_unlocked.append(cs)
    for candidate in (
        list(raw_p.get("skin_group") or [])
        + [raw_p.get("skin_id"), partner.get("carry")]
        + list(skins_map.get(str(partner.get("uid", "")), []) or [])
        + global_unlocked
    ):
        if candidate is None:
            continue
        s = str(candidate).strip()
        if s and s != "0" and s not in seen:
            seen.add(s)
            skins.append(s)
    return skins


def _handle_10250_partner_skin_haveall(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    seen: set[str] = set()
    id_list: list[str] = []
    for p in state.get("partners", []):
        for s in _collect_partner_skins(state, p):
            if s not in seen:
                seen.add(s)
                id_list.append(s)
    skins_map = state.get("partner_skins") if isinstance(state.get("partner_skins"), dict) else {}
    for skin_vals in skins_map.values():
        if isinstance(skin_vals, list):
            for s in skin_vals:
                ss = str(s)
                if ss and ss not in seen:
                    seen.add(ss)
                    id_list.append(ss)
    settings_obj = state.get("settings") if isinstance(state.get("settings"), dict) else {}
    u_skins = settings_obj.get("unlocked_skins")
    if isinstance(u_skins, list):
        for s in u_skins:
            ss = str(s)
            if ss and ss not in seen:
                seen.add(ss)
                id_list.append(ss)
    return [("SEND", 30250, proto_schema.encode_by_id(30250, {"id_list": id_list}))]


def _handle_10223_partner_skin(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10223, body) if body else {}
    p_uid = str(req.get("uid", ""))
    state = player_state.load_player(sess.uid)
    partner = _find_partner(state, p_uid)
    skins = _collect_partner_skins(state, partner) if partner else []
    return [("SEND", 30223, proto_schema.encode_by_id(30223, {"skins": skins}))]


def _handle_10224_partner_skin_change(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10224, body) if body else {}
    p_uid = str(req.get("uid", ""))
    skin_id = int(req.get("skin_id", 0) or 0)
    skin_cfg = config_loader.get_table("partnerSkinConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        partner = _find_partner(state, p_uid)
        if partner is None or skin_id <= 0 or (skin_cfg and str(skin_id) not in skin_cfg):
            return False, 0
        partner["carry"] = str(skin_id)
        skins_map = state.setdefault("partner_skins", {})
        unlocked = skins_map.setdefault(p_uid, [])
        if str(skin_id) not in [str(x) for x in unlocked]:
            unlocked.append(str(skin_id))
        u_skins = state.setdefault("settings", {}).setdefault("unlocked_skins", [])
        if str(skin_id) not in [str(x) for x in u_skins]:
            u_skins.append(str(skin_id))
        _recompute_all_with_talents(state)
        return True, 1

    state, success = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if success:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30224, proto_schema.encode_by_id(30224, {"success": success, "skin_id": skin_id})))
    return packets


def _handle_10221_partner_lock(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10221, body) if body else {}
    p_uid = str(req.get("uid", ""))
    lock_flag = 1 if int(req.get("type", 0) or 0) else 0

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, 0
        if int(partner.get("is_lock", 0) or 0) == lock_flag:
            return False, 1
        partner["is_lock"] = lock_flag
        return True, 1

    state, success = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if success:
        packets.append(("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": state.get("partners", [])})))
    packets.append(("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10221, "success": success})))
    return packets


def _handle_10225_partner_pj(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10225, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    req_type = int(req.get("type", 1) or 1)
    index = int(req.get("index", 1) or 1)
    cid = int(req.get("cid", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        pj_map = state.setdefault("partner_pj", {})
        entry = pj_map.setdefault(p_uid or "_global", {"pj_skill": [0, 0], "expansion_lv": [0, 0]})
        slot = 1 if index == 2 else 0
        changed = False
        if req_type == 2 and cid > 0:
            entry["pj_skill"][slot] = cid
            changed = True
        elif req_type == 3:
            entry["pj_skill"][slot] = 0
            changed = True
        elif req_type in (4, 5, 7):
            entry["expansion_lv"][slot] = int(entry["expansion_lv"][slot]) + 1
            changed = True
        return changed, {"pj_skill": list(entry["pj_skill"]), "expansion_lv": list(entry["expansion_lv"])}

    state, changed, res = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30225, proto_schema.encode_by_id(30225, res)))
    return packets


def _drill_score(attrs: dict[str, float]) -> int:
    drill_cfg = config_loader.get_table("partnerDrillCurrencyConfig")
    conv = drill_cfg.get("conversion") or {"1001": 1, "1002": 8, "1003": 40, "1004": 200}
    total = 0.0
    for k, v in attrs.items():
        total += float(v) * float(conv.get(str(k), 1))
    return max(0, int(round(total)))


def _handle_10203_partner_training(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10203, body) if body else {}
    p_uid = str(req.get("uid", ""))
    req_type = int(req.get("type", 0) or 0)
    drill_cfg = config_loader.get_table("partnerDrillCurrencyConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, {
                "props": [],
                "type": req_type,
                "combat": 0,
                "property": [],
                "desc": "",
                "addProperty": [],
                "cid": 0,
                "uid": p_uid,
            }

        t_map = state.setdefault("partner_training", {})
        rec = t_map.setdefault(
            p_uid,
            {"property": [{"key": "1001", "value": 0}, {"key": "1002", "value": 0}], "addProperty": []},
        )
        drill_map = state.setdefault("partner_drill", {})
        d_rec = drill_map.setdefault(p_uid, {"score": 0, "attrs": {}, "pending": None})
        changed = False
        if req_type == 1:
            # Roll all 4 drill deltas guided by partnerDrillCurrencyConfig.value & attribute_step
            val_weights = drill_cfg.get("value") or {"1001": 40, "1002": 5, "1003": 1, "1004": 0.2}
            cur_score = int(d_rec.get("score", 0) or 0)
            tier_mul = 1.0 + min(1.5, cur_score / 2000.0)
            rolled = [
                {"key": "1001", "value": max(20, int(round(float(val_weights.get("1001", 40)) * random.randint(2, 5) * tier_mul)))},
                {"key": "1002", "value": max(4, int(round(float(val_weights.get("1002", 5)) * random.randint(2, 6) * tier_mul)))},
                {"key": "1003", "value": max(2, int(round(float(val_weights.get("1003", 1)) * random.randint(2, 5) * tier_mul)))},
                {"key": "1004", "value": max(1, int(round(float(val_weights.get("1004", 0.2)) * random.randint(5, 12) * tier_mul)))},
            ]
            rec["addProperty"] = rolled
            d_rec["pending"] = {kv["key"]: kv["value"] for kv in rolled}
            changed = True
        elif req_type == 2 and rec.get("addProperty"):
            cur_dict = {str(p["key"]): int(p["value"]) for p in rec.get("property", [])}
            d_attrs = dict(d_rec.get("attrs") or {})
            for add_p in rec["addProperty"]:
                k = str(add_p["key"])
                cur_dict[k] = cur_dict.get(k, 0) + int(add_p["value"])
                d_attrs[k] = float(cur_dict[k])
            rec["property"] = [{"key": k, "value": v} for k, v in cur_dict.items()]
            rec["addProperty"] = []
            d_rec["attrs"] = d_attrs
            d_rec["pending"] = None
            d_rec["score"] = _drill_score(d_attrs)
            partner["training_props"] = [{"key": k, "value": v, "value1": 0} for k, v in cur_dict.items()]
            _recompute_all_with_talents(state)
            changed = True

        combat, kvv_props, _ = _partner_spec_and_props(state, partner)
        return changed, {
            "props": kvv_props,
            "type": req_type,
            "combat": combat,
            "property": rec.get("property", []),
            "desc": "",
            "addProperty": rec.get("addProperty", []),
            "cid": int(partner.get("cid", 0)),
            "uid": p_uid,
        }

    state, changed, res = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed and req_type == 2:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30203, proto_schema.encode_by_id(30203, res)))
    return packets


def _handle_10217_comment_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10217, body) if body else {}
    cid = str(int(req.get("cid", 0) or 0))
    state = player_state.load_player(sess.uid)
    c_data = (state.get("partner_comments") or {}).get(cid) or {}
    comments = list(c_data.get("comments") or [])
    if not comments:
        comments = [
            {
                "comment_id": f"c_{cid}_0",
                "name": "山海攻略组",
                "content": "推荐优先培养核心属性与羁绊",
                "zan_num": 3,
                "cai_num": 0,
                "state": 0,
            }
        ]
    return [
        (
            "SEND",
            30217,
            proto_schema.encode_by_id(
                30217,
                {
                    "like_num": int(c_data.get("like_num", 10)),
                    "comment_list": comments,
                    "is_comment": int(c_data.get("is_comment", 0)),
                    "is_have": 1 if int(cid) in (state.get("partner_haveall") or []) else 0,
                    "is_like": int(c_data.get("is_like", 0)),
                },
            ),
        )
    ]


def _handle_10218_comment_like(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10218, body) if body else {}
    cid = str(int(req.get("cid", 0) or 0))

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        c_map = state.setdefault("partner_comments", {})
        c_data = c_map.setdefault(cid, {"like_num": 10, "is_like": 0, "comments": []})
        if not c_data.get("is_like"):
            c_data["is_like"] = 1
            c_data["like_num"] = int(c_data.get("like_num", 10)) + 1
            return True, int(c_data["like_num"])
        return False, int(c_data.get("like_num", 10))

    _state, like_num = _with_locked_state(sess.uid, _mutate)
    return [("SEND", 30218, proto_schema.encode_by_id(30218, {"like_num": like_num}))]


def _handle_10219_comment_zan(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10219, body) if body else {}
    comment_id = str(req.get("comment_id", ""))
    zan_state = int(req["state"]) if "state" in req and req.get("state") is not None else 1

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        if zan_state not in (0, 1, 2):
            rec0 = ((state.get("partner_comments") or {}).get("_zans") or {}).get(
                comment_id or "default", {"zan_num": 0, "cai_num": 0, "state": 0}
            )
            return False, dict(rec0)
        z_map = state.setdefault("partner_comments", {}).setdefault("_zans", {})
        rec = z_map.setdefault(comment_id or "default", {"zan_num": 0, "cai_num": 0, "state": 0})
        prev_st = int(rec.get("state", 0) or 0)
        if prev_st != zan_state:
            if prev_st == 1 and int(rec.get("zan_num", 0)) > 0:
                rec["zan_num"] = int(rec["zan_num"]) - 1
            elif prev_st == 2 and int(rec.get("cai_num", 0)) > 0:
                rec["cai_num"] = int(rec["cai_num"]) - 1
            if zan_state == 1:
                rec["zan_num"] = int(rec.get("zan_num", 0)) + 1
            elif zan_state == 2:
                rec["cai_num"] = int(rec.get("cai_num", 0)) + 1
            rec["state"] = zan_state
            return True, dict(rec)
        return False, dict(rec)

    _state, rec = _with_locked_state(sess.uid, _mutate)
    return [
        (
            "SEND",
            30219,
            proto_schema.encode_by_id(
                30219,
                {
                    "comment_id": comment_id,
                    "zan_num": int(rec.get("zan_num", 0)),
                    "cai_num": int(rec.get("cai_num", 0)),
                    "state": int(rec.get("state", zan_state)),
                },
            ),
        )
    ]


def _handle_10220_comment_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10220, body) if body else {}
    cid = str(int(req.get("cid", 0) or 0))
    content = str(req.get("content", "")).strip()

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        if not content:
            return False, None
        c_map = state.setdefault("partner_comments", {})
        c_data = c_map.setdefault(cid, {"like_num": 10, "is_like": 0, "comments": []})
        comments = c_data.setdefault("comments", [])
        comments.append(
            {
                "comment_id": f"c_{cid}_{len(comments) + 1}",
                "name": str((state.get("role") or {}).get("role_name", "本地道君")),
                "content": content,
                "zan_num": 0,
                "cai_num": 0,
                "state": 0,
            }
        )
        c_data["is_comment"] = 1
        return True, None

    _with_locked_state(sess.uid, _mutate)
    return _handle_10217_comment_info(sess, proto_schema.encode_by_id(10217, {"cid": int(cid)}))


def _talent_response_payload(state: dict[str, Any], p_uid: str, req_type: int) -> dict[str, Any]:
    t_map = state.get("partner_talents") if isinstance(state.get("partner_talents"), dict) else {}
    raw_talent = t_map.get(p_uid)
    talent = raw_talent if isinstance(raw_talent, dict) else {}
    series = _safe_int(talent.get("series"), 0)
    t_lv = _safe_int(talent.get("level"), 0)
    t_star = _safe_int(talent.get("star"), 0)
    raw_skills = talent.get("skills")
    skills = [_safe_int(x, 0) for x in raw_skills][:3] if isinstance(raw_skills, list) else []
    while len(skills) < 3:
        skills.append(0)
    lock_skill = str(talent.get("lock_skill") or "0_0_0")

    props: list[dict[str, Any]] = []
    partner = _find_partner(state, p_uid)
    if partner is not None:
        for k, v in _talent_and_poten_extra_attrs(state, partner).items():
            iv = int(round(v * 1000)) if k.startswith(("2", "3", "9")) else int(round(v))
            if iv:
                props.append({"key": str(k), "value": iv})

    return {
        "level": t_lv,
        "star": t_star,
        "props": props,
        "series": series,
        "skills": skills,
        "type": req_type,
        "lock_skill": lock_skill,
    }


def _default_talent_skill(series: int, slot_idx: int) -> int:
    t_cur = config_loader.get_table("partnerTalenCurrencyConfig").get("talent") or {}
    s_cfg = t_cur.get(str(series)) if isinstance(t_cur, dict) and isinstance(t_cur.get(str(series)), dict) else {}
    ts_list = (s_cfg.get("talent_skill_list") or {}).get(str(slot_idx)) or {}
    if not isinstance(ts_list, dict):
        return 0
    for _req_lv, ids in sorted(ts_list.items(), key=lambda x: int(x[0]) if _is_ascii_digits(str(x[0])) else 999):
        if isinstance(ids, list) and ids:
            return _safe_int(ids[0], 0)
    return 0


def _normalize_talent_skills(rec: dict[str, Any]) -> list[int]:
    raw_skills = rec.get("skills")
    skills = [_safe_int(x, 0) for x in raw_skills][:3] if isinstance(raw_skills, list) else []
    while len(skills) < 3:
        skills.append(0)
    rec["skills"] = skills
    return skills


def _handle_10226_partner_talent(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10226, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    req_type = _safe_int(req.get("type"), 0)
    raw_mats = req.get("material_uids")
    mat_uids = [str(u) for u in raw_mats if str(u) and str(u) != p_uid] if isinstance(raw_mats, list) else []

    lvup_cfg = config_loader.get_table("partnerTalentLvUpConfig")
    star_cfg = config_loader.get_table("partnerTalenStarUpConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, _talent_response_payload(state, p_uid, req_type)

        t_map = state.get("partner_talents")
        if not isinstance(t_map, dict):
            t_map = {}
            state["partner_talents"] = t_map
        rec = t_map.get(p_uid)
        if not isinstance(rec, dict):
            rec = {"series": 0, "level": 0, "star": 0, "skills": [0, 0, 0], "lock_skill": "0_0_0"}
            t_map[p_uid] = rec
        if req_type == 0:
            return False, _talent_response_payload(state, p_uid, 0)

        if req_type == 1:
            if _safe_int(rec.get("series"), 0) <= 0:
                rec["series"] = 1
                rec["lock_skill"] = "1_0_0"
            cur_lv = _safe_int(rec.get("level"), 0)
            next_lv = cur_lv + 1
            row = lvup_cfg.get(str(next_lv)) if isinstance(lvup_cfg, dict) else None
            if not isinstance(row, dict):
                return False, _talent_response_payload(state, p_uid, 1)
            costs = row.get("materials_cost") or []
            if costs and not _deduct_costs(state, costs):
                return False, _talent_response_payload(state, p_uid, 1)
            rec["level"] = next_lv
            _recompute_all_with_talents(state)
            return True, _talent_response_payload(state, p_uid, 1)

        if req_type == 2:
            cur_star = _safe_int(rec.get("star"), 0)
            s_row = star_cfg.get(str(cur_star)) if isinstance(star_cfg, dict) else None
            if not isinstance(s_row, dict) or str(cur_star + 1) not in star_cfg:
                return False, _talent_response_payload(state, p_uid, 2)
            seen_mat: set[str] = set()
            for f_uid in mat_uids:
                if f_uid in seen_mat or not _is_consumable_fodder_partner(_find_partner(state, f_uid), exclude_uid=p_uid, state=state):
                    return False, _talent_response_payload(state, p_uid, 2)
                seen_mat.add(f_uid)
            cost_mat = s_row.get("cost_materials")
            if isinstance(cost_mat, (list, tuple)) and len(cost_mat) >= 2:
                if not _deduct_costs(state, [[_safe_int(cost_mat[0], 0), _safe_int(cost_mat[1], 0)]]):
                    return False, _talent_response_payload(state, p_uid, 2)
            for f_uid in mat_uids:
                player_state.remove_partner(state, f_uid)

            new_star = cur_star + 1
            rec["star"] = new_star
            if _safe_int(rec.get("series"), 0) <= 0:
                rec["series"] = 1
            locks = [_safe_int(x, 0) if _is_ascii_digits(x) else 0 for x in str(rec.get("lock_skill", "0_0_0") or "0_0_0").split("_")]
            while len(locks) < 3:
                locks.append(0)
            if 1 <= new_star <= 3:
                locks[new_star - 1] = 1
                skills = _normalize_talent_skills(rec)
                if skills[new_star - 1] == 0:
                    skills[new_star - 1] = _default_talent_skill(_safe_int(rec.get("series"), 1), new_star)
            rec["lock_skill"] = "_".join(str(x) for x in locks[:3])
            _recompute_all_with_talents(state)
            return True, _talent_response_payload(state, p_uid, 2)

        return False, _talent_response_payload(state, p_uid, req_type)

    meta_changed = {"val": False}

    def _mutate_wrap(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        changed, out = _mutate(state)
        meta_changed["val"] = changed
        return changed, out

    state, payload = _with_locked_state(sess.uid, _mutate_wrap)
    packets: list[tuple[str, int, bytes]] = []
    if meta_changed["val"]:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30226, proto_schema.encode_by_id(30226, payload)))
    return packets


def _handle_10227_talent_unlock(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10227, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    p_uid = str(req.get("uid", "") or "")
    series_or_skill = _safe_int(req.get("id"), 1) or 1
    slot_index = _safe_int(req.get("index"), 0)
    raw_fodder = req.get("uids")
    fodder_uids = [str(u) for u in raw_fodder if str(u) and str(u) != p_uid] if isinstance(raw_fodder, list) else []

    t_cur = config_loader.get_table("partnerTalenCurrencyConfig")
    star_cfg = config_loader.get_table("partnerTalenStarUpConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, _talent_response_payload(state, p_uid, req_type)

        t_map_s = state.get("partner_talents")
        if not isinstance(t_map_s, dict):
            t_map_s = {}
            state["partner_talents"] = t_map_s
        rec = t_map_s.get(p_uid)
        if not isinstance(rec, dict):
            rec = {"series": 0, "level": 0, "star": 0, "skills": [0, 0, 0], "lock_skill": "0_0_0"}
            t_map_s[p_uid] = rec
        if slot_index > 0:
            if slot_index not in (1, 2, 3):
                return False, _talent_response_payload(state, p_uid, req_type)
            locks = [_safe_int(x, 0) if _is_ascii_digits(x) else 0 for x in str(rec.get("lock_skill", "0_0_0") or "0_0_0").split("_")]
            while len(locks) < 3:
                locks.append(0)
            if locks[slot_index - 1] == 1 and series_or_skill <= 100:
                return False, _talent_response_payload(state, p_uid, req_type)
            # Unlock skill slot (1..3)
            unlock_tbl = t_cur.get("talent_skill_unlock") if isinstance(t_cur, dict) and isinstance(t_cur.get("talent_skill_unlock"), dict) else {}
            cost = unlock_tbl.get(str(slot_index))
            if isinstance(cost, (list, tuple)) and len(cost) >= 2:
                if not _deduct_costs(state, [[_safe_int(cost[0], 0), _safe_int(cost[1], 0)]]):
                    return False, _talent_response_payload(state, p_uid, req_type)
            locks[slot_index - 1] = 1
            skills = _normalize_talent_skills(rec)
            if series_or_skill > 100:
                skills[slot_index - 1] = series_or_skill
            elif skills[slot_index - 1] == 0:
                skills[slot_index - 1] = _default_talent_skill(max(1, _safe_int(rec.get("series"), 1)), slot_index)
            rec["lock_skill"] = "_".join(str(x) for x in locks[:3])
        else:
            # Unlock talent soul series (1/2/3)
            if _safe_int(rec.get("series"), 0) > 0 or series_or_skill not in (1, 2, 3):
                return False, _talent_response_payload(state, p_uid, req_type)
            seen_fod: set[str] = set()
            for f_uid in fodder_uids:
                if f_uid in seen_fod or not _is_consumable_fodder_partner(_find_partner(state, f_uid), exclude_uid=p_uid, state=state):
                    return False, _talent_response_payload(state, p_uid, req_type)
                seen_fod.add(f_uid)
            s0 = star_cfg.get("0") if isinstance(star_cfg, dict) and isinstance(star_cfg.get("0"), dict) else {}
            cost = s0.get("cost_materials")
            if isinstance(cost, (list, tuple)) and len(cost) >= 2:
                if not _deduct_costs(state, [[_safe_int(cost[0], 0), _safe_int(cost[1], 0)]]):
                    return False, _talent_response_payload(state, p_uid, req_type)
            for f_uid in fodder_uids:
                player_state.remove_partner(state, f_uid)

            series = series_or_skill
            rec["series"] = series
            rec["level"] = max(1, _safe_int(rec.get("level"), 0))
            rec["star"] = max(1, _safe_int(rec.get("star"), 0))
            rec["lock_skill"] = "1_0_0"
            skills = _normalize_talent_skills(rec)
            if skills[0] == 0:
                skills[0] = _default_talent_skill(series, 1)

        _recompute_all_with_talents(state)
        return True, _talent_response_payload(state, p_uid, req_type)

    meta_changed = {"val": False}

    def _mutate_wrap(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        changed, out = _mutate(state)
        meta_changed["val"] = changed
        return changed, out

    state, payload = _with_locked_state(sess.uid, _mutate_wrap)
    packets: list[tuple[str, int, bytes]] = []
    if meta_changed["val"]:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30226, proto_schema.encode_by_id(30226, payload)))
    return packets


def _handle_10228_talent_change(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10228, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    p_uid = str(req.get("uid", "") or "")
    target_id = _safe_int(req.get("id"), 1) or 1
    slot_index = _safe_int(req.get("index"), 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, _talent_response_payload(state, p_uid, req_type)
        t_map_c = state.get("partner_talents")
        if not isinstance(t_map_c, dict):
            t_map_c = {}
            state["partner_talents"] = t_map_c
        rec = t_map_c.get(p_uid)
        if not isinstance(rec, dict):
            rec = {"series": 1, "level": 1, "star": 1, "skills": [0, 0, 0], "lock_skill": "1_0_0"}
            t_map_c[p_uid] = rec
        locks = [_safe_int(x, 0) if _is_ascii_digits(x) else 0 for x in str(rec.get("lock_skill", "1_0_0") or "1_0_0").split("_")]
        while len(locks) < 3:
            locks.append(0)
        skills = _normalize_talent_skills(rec)
        if slot_index in (1, 2, 3):
            if locks[slot_index - 1] == 0 and _safe_int(rec.get("star"), 0) < slot_index:
                return False, _talent_response_payload(state, p_uid, req_type)
            skills[slot_index - 1] = target_id
        elif target_id in (1, 2, 3):
            rec["series"] = target_id
            for idx_i in range(3):
                if locks[idx_i] == 1 or idx_i == 0:
                    skills[idx_i] = _default_talent_skill(target_id, idx_i + 1)
        else:
            return False, _talent_response_payload(state, p_uid, req_type)
        _recompute_all_with_talents(state)
        return True, _talent_response_payload(state, p_uid, req_type)

    meta_changed = {"val": False}

    def _mutate_wrap(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        changed, out = _mutate(state)
        meta_changed["val"] = changed
        return changed, out

    state, payload = _with_locked_state(sess.uid, _mutate_wrap)
    packets: list[tuple[str, int, bytes]] = []
    if meta_changed["val"]:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30226, proto_schema.encode_by_id(30226, payload)))
    return packets


def _handle_10288_talent_back(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10288, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    p_uid = str(req.get("uid", "") or "")

    lvup_cfg = config_loader.get_table("partnerTalentLvUpConfig")
    star_cfg = config_loader.get_table("partnerTalenStarUpConfig")

    def _compute_return(rec: dict[str, Any]) -> dict[int, int]:
        out: dict[int, int] = {}
        t_lv = _safe_int(rec.get("level"), 0)
        t_star = _safe_int(rec.get("star"), 0)
        if t_lv > 0:
            row = lvup_cfg.get(str(t_lv)) if isinstance(lvup_cfg, dict) else None
            if isinstance(row, dict):
                raw_ret = row.get("return")
                for entry in raw_ret if isinstance(raw_ret, list) else []:
                    if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                        k_cid = _safe_int(entry[0], 0)
                        k_cnt = _safe_int(entry[1], 0)
                        if k_cid > 0 and k_cnt > 0:
                            out[k_cid] = out.get(k_cid, 0) + k_cnt
        if t_star > 0:
            s_row = star_cfg.get(str(t_star)) if isinstance(star_cfg, dict) else None
            if isinstance(s_row, dict):
                raw_ret_m = s_row.get("return_materials")
                for entry in raw_ret_m if isinstance(raw_ret_m, list) else []:
                    if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                        k_cid = _safe_int(entry[0], 0)
                        k_cnt = _safe_int(entry[1], 0)
                        if k_cid > 0 and k_cnt > 0:
                            out[k_cid] = out.get(k_cid, 0) + k_cnt
        return out

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[list[dict[str, str]], list[tuple[int, int]]]]:
        if _find_partner(state, p_uid) is None:
            return False, ([], [])
        t_map = state.get("partner_talents") if isinstance(state.get("partner_talents"), dict) else {}
        raw_rec = t_map.get(p_uid)
        rec = raw_rec if isinstance(raw_rec, dict) else {}
        ret_map = _compute_return(rec)
        awards_list = [(cid, cnt) for cid, cnt in sorted(ret_map.items()) if cid > 0 and cnt > 0]
        kv_str = [{"key": str(cid), "value": str(cnt)} for cid, cnt in awards_list]
        if req_type != 2 or not awards_list:
            return False, (kv_str, awards_list)

        handlers.grant_awards(state, awards_list)
        t_map_b = state.get("partner_talents")
        if not isinstance(t_map_b, dict):
            t_map_b = {}
            state["partner_talents"] = t_map_b
        t_map_b[p_uid] = {
            "series": 0,
            "level": 0,
            "star": 0,
            "skills": [0, 0, 0],
            "lock_skill": "0_0_0",
        }
        _recompute_all_with_talents(state)
        return True, (kv_str, awards_list)

    state, (kv_str, awards_list) = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if req_type == 2 and awards_list:
        packets.extend(handlers.push_award_and_sync(state, awards_list, award_type=1, kind="PUSH"))
        packets.append(("PUSH", 50005, handlers.encode_team_packet(state, team_id=1)))
    packets.append(("SEND", 30288, proto_schema.encode_by_id(30288, {"type": req_type, "material": kv_str})))
    return packets


def _handle_10269_partner_onekey_star(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10269, body) if body else {}
    p_uid = str(req.get("puid", ""))
    req_cid = int(req.get("cid", 0) or 0)
    fodder_uids = [str(u) for u in (req.get("uids") or []) if str(u)]
    return _do_partner_up_star(sess.uid, p_uid, req_cid, fodder_uids, allow_multistep=True)


def _handle_10249_partner_show_star(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10249, body) if body else {}
    p_uid = str(req.get("puid", ""))
    uids = [str(u) for u in (req.get("uids") or []) if str(u)]

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        if not p_uid or _find_partner(state, p_uid) is None:
            return False, 0
        stars = state.setdefault("partner_skin_stars", {})
        cur_star = int(stars.get(p_uid, 0) or 0)
        if cur_star >= 10:
            return False, 0
        seen_u: set[str] = set()
        bag_consume: list[str] = []
        partner_consume: list[str] = []
        for u in uids:
            if u in seen_u or u == p_uid:
                return False, 0
            seen_u.add(u)
            it = _find_bag_item(state, u)
            if it is not None:
                if not _is_free_bag_item(it):
                    return False, 0
                bag_consume.append(u)
                continue
            fp = _find_partner(state, u)
            if fp is not None:
                if not _is_consumable_fodder_partner(fp, exclude_uid=p_uid, state=state):
                    return False, 0
                partner_consume.append(u)
                continue
            return False, 0
        if not bag_consume and not partner_consume:
            gold_cost = 5000 * (cur_star + 1)
            if not player_state.modify_currency(state, 200000002, -gold_cost):
                return False, 0
        for u in bag_consume:
            player_state.consume_item(state, item_uid=u, count=1)
        for u in partner_consume:
            player_state.remove_partner(state, u)
            _cleanup_consumed_partner_aux(state, u)
        stars[p_uid] = cur_star + 1
        _recompute_all_with_talents(state)
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30249, proto_schema.encode_by_id(30249, {"suc": suc})))
    return packets


def _poten_slots(state: dict[str, Any], p_uid: str) -> list[str]:
    pmap = state.get("partner_poten")
    poten = pmap.get(p_uid) if isinstance(pmap, dict) else None
    raw_slots = poten.get("slots") if isinstance(poten, dict) else None
    slots = [str(s or "") for s in (raw_slots if isinstance(raw_slots, list) else [])][:6]
    while len(slots) < 6:
        slots.append("")
    return slots


def _poten_response_packet(state: dict[str, Any], p_uid: str) -> tuple[str, int, bytes]:
    partner = _find_partner(state, p_uid)
    combat = int(partner.get("power", 0)) if partner else 0
    return (
        "SEND",
        30274,
        proto_schema.encode_by_id(30274, {"poten": _poten_slots(state, p_uid), "combat": combat}),
    )


def _handle_10274_partner_poten(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10274, body) if body else {}
    p_uid = str(req.get("uid", ""))
    state = player_state.load_player(sess.uid)
    return [_poten_response_packet(state, p_uid)]


def _handle_10275_poten_up(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10275, body) if body else {}
    p_uid = str(req.get("uid", ""))
    e_uid = str(req.get("euid", ""))
    raw_idx = int(req.get("index", 1) or 1)

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        if raw_idx < 1 or raw_idx > 6:
            return False, None
        idx = raw_idx - 1
        partner = _find_partner(state, p_uid)
        item = _find_bag_item(state, e_uid)
        if partner is None or not _is_poten_item(item):
            return False, None
        old_owner = str(item.get("cuid", "") or "")
        if old_owner and old_owner != p_uid:
            if int(item.get("is_lock", 0) or 0) != 0:
                return False, None
            pmap_ro = state.get("partner_poten")
            other_poten = pmap_ro.get(old_owner) if isinstance(pmap_ro, dict) else None
            if isinstance(other_poten, dict) and isinstance(other_poten.get("slots"), list):
                other_poten["slots"] = ["" if str(s) == e_uid else str(s) for s in other_poten["slots"]]
        pmap = state.get("partner_poten")
        if not isinstance(pmap, dict):
            pmap = {}
            state["partner_poten"] = pmap
        poten = pmap.get(p_uid)
        if not isinstance(poten, dict):
            poten = {"slots": [""] * 6, "locked": 0}
            pmap[p_uid] = poten
        slots = _poten_slots(state, p_uid)
        for i in range(6):
            if i != idx and slots[i] == e_uid:
                slots[i] = ""
        prev = slots[idx]
        if prev and prev != e_uid:
            prev_it = _find_bag_item(state, prev)
            if prev_it is not None and str(prev_it.get("cuid", "")) == p_uid:
                prev_it["cuid"] = ""
        slots[idx] = e_uid
        poten["slots"] = slots
        item["cuid"] = p_uid
        _recompute_all_with_talents(state)
        return True, None

    state, changed, _ = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(_poten_response_packet(state, p_uid))
    return packets


def _handle_10276_poten_down(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10276, body) if body else {}
    p_uid = str(req.get("uid", ""))
    e_uid = str(req.get("euid", ""))
    req_idx = int(req.get("index", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        poten = (state.get("partner_poten") or {}).get(p_uid)
        if not isinstance(poten, dict):
            return False, None
        slots = _poten_slots(state, p_uid)
        removed: list[str] = []
        if 1 <= req_idx <= 6 and slots[req_idx - 1]:
            removed.append(slots[req_idx - 1])
            slots[req_idx - 1] = ""
        elif e_uid:
            for i in range(6):
                if slots[i] == e_uid:
                    removed.append(slots[i])
                    slots[i] = ""
        if not removed:
            return False, None
        for r_uid in removed:
            it = _find_bag_item(state, r_uid)
            if it is not None and str(it.get("cuid", "")) == p_uid:
                it["cuid"] = ""
        poten["slots"] = slots
        _recompute_all_with_talents(state)
        return True, None

    state, changed, _ = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(_poten_response_packet(state, p_uid))
    return packets


def _handle_10277_poten_lock(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10277, body) if body else {}
    uid = str(req.get("uid", ""))
    lock_flag = 1 if int(req.get("type", 0) or 0) else 0

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        it = _find_bag_item(state, uid)
        if it is not None:
            it["is_lock"] = lock_flag
            return True, 1
        return False, 0

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10277, "success": suc})))
    return packets


_POTEN_RECAST_COST = [[200000002, 10000]]
_POTEN_RECAST_MAX_TIER = 5


def _handle_10273_poten_recast(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10273, body) if body else {}
    uid = str(req.get("uid", ""))
    req_type = int(req.get("type", 1) or 1)

    def _mutate(state: dict[str, Any]) -> tuple[bool, bool]:
        item = _find_bag_item(state, uid)
        if not _is_poten_item(item):
            return False, False
        pending = state.setdefault("poten_recast_pending", {})
        eq_row = (config_loader.get_table("equipmentConfig") or {}).get(str(int(item.get("cid", 0) or 0))) or {}
        q_scale = max(1, min(6, int(eq_row.get("quality", item.get("quality", 4)) or 4)))
        m_lv = max(1, min(100, int(item.get("mythLv", 1) or 1)))

        def _roll_poten_attrs(c_idx: int) -> list[dict[str, Any]]:
            # Strictly bounded by quality & mythLv (no unbounded inflation across repeated recasts)
            tier = min(_POTEN_RECAST_MAX_TIER, max(1, int(c_idx)))
            q_mul = 0.7 + 0.2 * q_scale
            hp_v = int(round((220 + tier * 40 + m_lv * 25) * q_mul))
            atk_v = int(round((26 + tier * 5 + m_lv * 3) * q_mul))
            def_v = int(round((12 + tier * 3 + m_lv * 2) * q_mul))
            spd_v = max(2, min(40, int(round((2 + min(4, tier) + m_lv // 5) * (0.7 + 0.12 * q_scale)))))
            return [
                {"key": "1001", "value": hp_v},
                {"key": "1002", "value": atk_v},
                {"key": "1003", "value": def_v},
                {"key": "1004", "value": spd_v},
            ]

        if req_type == 1:
            if not _deduct_costs(state, _POTEN_RECAST_COST):
                return False, False
            cnt = min(_POTEN_RECAST_MAX_TIER, int(item.get("recast_cnt", 0) or 0) + 1)
            rolled = _roll_poten_attrs(cnt)
            pending[uid] = rolled
            item["recast_cnt"] = cnt
            item["fl_props"] = rolled
            return True, True
        if req_type == 2:
            rolled = pending.pop(uid, None)
            if not isinstance(rolled, list) or not rolled:
                if not _deduct_costs(state, _POTEN_RECAST_COST):
                    return False, False
                cnt = min(_POTEN_RECAST_MAX_TIER, int(item.get("recast_cnt", 0) or 0) + 1)
                rolled = _roll_poten_attrs(cnt)
                item["recast_cnt"] = cnt
            item["fl_props"] = rolled
            item["props"] = rolled
            _recompute_all_with_talents(state)
            return True, True
        # req_type == 3: keep original attributes, clear pending roll
        pending.pop(uid, None)
        return True, False

    state, should_sync = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if should_sync:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30273, proto_schema.encode_by_id(30273, {"uid": uid, "type": req_type})))
    return packets


def _handle_10278_poten_up_lv(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10278, body) if body else {}
    uid = str(req.get("uid", ""))
    potens = [str(u) for u in (req.get("potens") or []) if str(u) and str(u) != uid]
    raw_items = req.get("items") or []

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        it = _find_bag_item(state, uid)
        if it is None:
            return False, 0
        cur_lv = int(it.get("mythLv", 1) or 1)
        if cur_lv >= 100:
            return False, 0
        seen_p: set[str] = set()
        for p_item_uid in potens:
            if p_item_uid in seen_p or not _is_free_bag_item(_find_bag_item(state, p_item_uid)):
                return False, 0
            seen_p.add(p_item_uid)
        item_costs: list[list[int]] = []
        for kv in raw_items:
            k_cid = int(kv.get("key", 0) or 0) if isinstance(kv, dict) else int(kv[0])
            k_cnt = int(kv.get("value", 0) or 0) if isinstance(kv, dict) else int(kv[1])
            if k_cid > 0 and k_cnt > 0:
                item_costs.append([k_cid, k_cnt])
        if not potens and not item_costs:
            return False, 0
        if item_costs and not _can_afford_all(state, item_costs):
            return False, 0
        for p_item_uid in potens:
            player_state.consume_item(state, item_uid=p_item_uid, count=1)
        if item_costs and not _deduct_costs(state, item_costs):
            return False, 0
        lingshi_spent = sum(cnt for cid, cnt in item_costs if int(cid) == 200000002)
        if lingshi_spent > 0:
            it["invested_lingshi"] = int(it.get("invested_lingshi", 0) or 0) + lingshi_spent
        it["mythLv"] = cur_lv + 1
        it["level"] = int(it.get("level", 1) or 1) + 1
        _recompute_all_with_talents(state)
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30278, proto_schema.encode_by_id(30278, {"suc": suc})))
    return packets


def _handle_10282_poten_onekey(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10282, body) if body else {}
    p_uid = str(req.get("uid", ""))
    req_type = int(req.get("type", 1) or 1)
    flist = str(req.get("fatality_list", "") or "")

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        if _find_partner(state, p_uid) is None:
            return False, None
        pmap_ok = state.get("partner_poten")
        if not isinstance(pmap_ok, dict):
            pmap_ok = {}
            state["partner_poten"] = pmap_ok
        poten = pmap_ok.get(p_uid)
        if not isinstance(poten, dict):
            poten = {"slots": [""] * 6, "locked": 0}
            pmap_ok[p_uid] = poten
        slots = _poten_slots(state, p_uid)
        if req_type == 2:
            had_any = any(bool(s) for s in slots)
            if not had_any:
                return False, None
            for i in range(6):
                if slots[i]:
                    it = _find_bag_item(state, slots[i])
                    if it is not None and str(it.get("cuid", "")) == p_uid:
                        it["cuid"] = ""
                    slots[i] = ""
            poten["slots"] = slots
            _recompute_all_with_talents(state)
            return True, None
        changed_any = False
        for pair in re.split(r"_(?=\d+#)", flist):
            if "#" not in pair:
                continue
            hole_s, euid = pair.split("#", 1)
            if not (hole_s.isdigit() and 1 <= int(hole_s) <= 6):
                continue
            target_it = _find_bag_item(state, euid)
            if not _is_free_bag_item(target_it, allowed_owner=p_uid) or not _is_poten_item(target_it):
                continue
            slot_i = int(hole_s) - 1
            for j in range(6):
                if j != slot_i and slots[j] == euid:
                    slots[j] = ""
            prev_uid = slots[slot_i]
            if prev_uid and prev_uid != euid:
                prev_it = _find_bag_item(state, prev_uid)
                if prev_it is not None and str(prev_it.get("cuid", "")) == p_uid:
                    prev_it["cuid"] = ""
            slots[slot_i] = euid
            target_it["cuid"] = p_uid
            changed_any = True
        if not changed_any:
            return False, None
        poten["slots"] = slots
        _recompute_all_with_talents(state)
        return True, None

    state, changed, _ = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(_poten_response_packet(state, p_uid))
    return packets


def _handle_10229_car_upgrade(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10229, body) if body else {}
    old_uid = str(req.get("old_uid", ""))
    add_uid = str(req.get("add_uid", ""))
    car_up_cfg = config_loader.get_table("carUpgradeConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        item = _find_bag_item(state, old_uid)
        if not _is_car_item(item):
            return False, 0
        if not add_uid or add_uid == old_uid:
            return False, 0
        fodder_car = _find_bag_item(state, add_uid)
        if not _is_free_bag_item(fodder_car) or not _is_car_item(fodder_car):
            return False, 0
        base_list = (car_up_cfg.get("attibute_base") or {}).get("list") or {}
        max_lv = max((int(k) for k in base_list.keys() if str(k).isdigit()), default=5)
        upgrades = state.get("car_upgrades")
        if not isinstance(upgrades, dict):
            upgrades = {}
            state["car_upgrades"] = upgrades
        cur = upgrades.get(old_uid)
        if not isinstance(cur, dict):
            cur = {"lv": 1, "attrs": {}, "skill_id": 0}
            upgrades[old_uid] = cur
        cur_lv = _safe_int(cur.get("lv"), 1) or 1
        if cur_lv >= max_lv:
            return False, 0
        player_state.consume_item(state, item_uid=add_uid, count=1)
        state.get("car_upgrades", {}).pop(add_uid, None)

        new_lv = min(max_lv, cur_lv + 1)
        cur["lv"] = new_lv
        item["grade"] = new_lv
        _recompute_all_with_talents(state)
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30229, proto_schema.encode_by_id(30229, {"suc": suc})))
    return packets


def _car_kind_attr_value(kind_k: str, ratio: float) -> float | int:
    """Convert carUpgradeConfig.attibute_kind ratio to canonical extra_attrs units (decimal for 2xxx, flat for 1xxx)."""
    r = max(0.005, float(ratio or 0.05))
    if str(kind_k).startswith("2"):
        # player_state.get_partner_extra_attrs adds 2xxx keys directly as decimal ratios (e.g. 0.05 = +5%)
        return round(min(0.25, r), 4)
    if str(kind_k) == "1004":
        return max(5, int(round(r * 150)))
    if str(kind_k) == "1003":
        return max(20, int(round(r * 400)))
    if str(kind_k) == "1002":
        return max(40, int(round(r * 800)))
    return max(120, int(round(r * 2500)))


def _handle_10230_car_purging(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10230, body) if body else {}
    c_uid = str(req.get("uid", ""))
    type_num = _safe_int(req.get("type_num"), 1) or 1
    car_up_cfg = config_loader.get_table("carUpgradeConfig") or {}

    def _mutate(state: dict[str, Any]) -> tuple[bool, str]:
        item = _find_bag_item(state, c_uid)
        if not _is_car_item(item) or type_num not in (1, 2):
            return False, "1_1001"
        pending = state.get("car_purging_pending")
        if not isinstance(pending, dict):
            pending = {}
            state["car_purging_pending"] = pending
        base_list = (car_up_cfg.get("attibute_base") or {}).get("list") or {"1": 0.1, "2": 0.2}
        kind_list = (car_up_cfg.get("attibute_kind") or {}).get("list") or {"1001": 0.05, "1002": 0.03}

        if type_num == 1:
            baptize_cost = (car_up_cfg.get("baptize") or {}).get("cost") or []
            if baptize_cost and not _deduct_costs(state, baptize_cost):
                return False, str(pending.get(c_uid) or item.get("tpye_props") or "1_1001")
            b_keys = [k for k in base_list if str(k).isdigit()] or ["1"]
            k_keys = [k for k in kind_list if str(k).isdigit()] or ["1001"]
            pros = f"{random.choice(b_keys)}_{random.choice(k_keys)}"
            pending[c_uid] = pros
            return True, pros

        # type_num == 2: save pending purging roll onto car_upgrades
        pros = str(pending.pop(c_uid, "") or item.get("tpye_props") or "1_1001")
        parts = pros.split("_", 1)
        lv = int(parts[0]) if parts and parts[0].isdigit() else 1
        kind_k = parts[1] if len(parts) > 1 and parts[1].isdigit() else "1001"
        kind_ratio = float(kind_list.get(kind_k, 0.05) or 0.05)
        kind_val = _car_kind_attr_value(kind_k, kind_ratio)

        upgrades = state.get("car_upgrades")
        if not isinstance(upgrades, dict):
            upgrades = {}
            state["car_upgrades"] = upgrades
        cur = upgrades.get(c_uid)
        if not isinstance(cur, dict):
            cur = {"lv": lv, "attrs": {}, "skill_id": 0}
            upgrades[c_uid] = cur
        cur["lv"] = lv
        cur["attrs"] = {kind_k: kind_val}
        item["tpye_props"] = pros
        item["grade"] = lv
        _recompute_all_with_talents(state)
        return True, pros

    state, changed, pros = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed and type_num == 2:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30230, proto_schema.encode_by_id(30230, {"type_num": type_num, "pros": pros})))
    return packets


def _handle_10239_car_appraisal(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10239, body) if body else {}
    c_uid = str(req.get("uid", ""))

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        item = _find_bag_item(state, c_uid)
        if not _is_car_item(item):
            return False, 0
        if _safe_int(item.get("assess"), 0) == 1:
            return False, 0
        car_up_cfg = config_loader.get_table("carUpgradeConfig") or {}
        kind_list = (car_up_cfg.get("attibute_kind") or {}).get("list") or {"1001": 0.08, "1002": 0.06}
        k_keys = sorted(str(k) for k in kind_list if _is_ascii_digits(str(k))) or ["1001", "1002"]
        chosen_k = k_keys[zlib.crc32(c_uid.encode("utf-8")) % len(k_keys)]
        ratio = float(kind_list.get(chosen_k, 0.06) or 0.06)
        bonus_v = _car_kind_attr_value(chosen_k, ratio)
        upgrades = state.get("car_upgrades")
        if not isinstance(upgrades, dict):
            upgrades = {}
            state["car_upgrades"] = upgrades
        cur = upgrades.get(c_uid)
        if not isinstance(cur, dict):
            cur = {"lv": max(1, _safe_int(item.get("grade"), 1)), "attrs": {}, "skill_id": 0}
            upgrades[c_uid] = cur
        cur_attrs = dict(cur.get("attrs") or {})
        prev_v = float(cur_attrs.get(chosen_k, 0) or 0)
        cur_attrs[chosen_k] = bonus_v if float(bonus_v) >= prev_v else cur_attrs[chosen_k]
        cur["attrs"] = cur_attrs
        item["assess"] = 1
        item["tpye_props"] = f"{cur.get('lv', 1)}_{chosen_k}"
        _recompute_all_with_talents(state)
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30239, proto_schema.encode_by_id(30239, {"suc": suc})))
    return packets


def _handle_10240_car_choose_attr(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10240, body) if body else {}
    car_same_id = str(req.get("car_same_id", "") or "").strip()
    raw_sids = req.get("skill_ids")
    skill_ids = [
        sid for sid in (_safe_int(s, 0) for s in (raw_sids if isinstance(raw_sids, (list, tuple)) else []))
        if sid > 0
    ][:20]
    if not car_same_id:
        return [("SEND", 30240, proto_schema.encode_by_id(30240, {"suc": 0, "skill_ids": []}))]

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[int]]:
        wish = state.get("car_wish_skills")
        if not isinstance(wish, dict):
            wish = {}
            state["car_wish_skills"] = wish
        if wish.get(car_same_id) == skill_ids:
            return False, skill_ids
        wish[car_same_id] = skill_ids
        return True, skill_ids

    _state, saved = _with_locked_state(sess.uid, _mutate)
    return [("SEND", 30240, proto_schema.encode_by_id(30240, {"suc": 1, "skill_ids": saved}))]


def _handle_10241_car_fuling(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10241, body) if body else {}
    c_uid = str(req.get("uid", ""))
    raw_num = _safe_int(req["num"], 1) if "num" in req and req.get("num") is not None else 1
    if raw_num <= 0:
        return [("SEND", 30241, proto_schema.encode_by_id(30241, {"suc": 0, "fl_props": []}))]
    num = min(50, raw_num)

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[int, list[dict[str, Any]]]]:
        item = _find_bag_item(state, c_uid)
        if not _is_car_item(item):
            return False, (0, [])
        cur_fl = _safe_int(item.get("fl_num"), 0)
        if cur_fl >= 50:
            return False, (0, list(item.get("fl_props") or []) if isinstance(item.get("fl_props"), list) else [])
        step = min(num, 50 - cur_fl)
        if not player_state.modify_currency(state, 200000002, -1000 * step):
            return False, (0, list(item.get("fl_props") or []) if isinstance(item.get("fl_props"), list) else [])
        new_fl = cur_fl + step
        fl_props = [{"key": "1001", "value": 500 * new_fl}, {"key": "1002", "value": 50 * new_fl}]
        item["fl_props"] = fl_props
        item["fl_num"] = new_fl
        upgrades = state.get("car_upgrades")
        if not isinstance(upgrades, dict):
            upgrades = {}
            state["car_upgrades"] = upgrades
        cur = upgrades.get(c_uid)
        if not isinstance(cur, dict):
            cur = {"lv": 1, "attrs": {}, "skill_id": 0}
            upgrades[c_uid] = cur
        attrs = dict(cur.get("attrs") or {})
        attrs["1001"] = float(attrs.get("1001", 0)) + 500 * step
        attrs["1002"] = float(attrs.get("1002", 0)) + 50 * step
        cur["attrs"] = attrs
        _recompute_all_with_talents(state)
        return True, (1, fl_props)

    state, (suc, fl_props) = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30241, proto_schema.encode_by_id(30241, {"suc": suc, "fl_props": fl_props})))
    return packets


def _handle_10289_car_lock(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10289, body) if body else {}
    c_uid = str(req.get("uid", ""))
    lock_flag = 1 if int(req.get("type", 0) or 0) else 0

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        item = _find_bag_item(state, c_uid)
        if item is None:
            return False, 0
        item["is_lock"] = lock_flag
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10289, "success": suc})))
    return packets


def _handle_10290_car_fenjie(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10290, body) if body else {}
    equips = [str(u) for u in (req.get("equips") or []) if str(u)]
    eq_cfg = config_loader.get_table("equipmentConfig")
    car_cur = config_loader.get_table("carCurrencyConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[tuple[int, int]]]:
        rewards: dict[int, int] = {}
        dis_back = car_cur.get("disassembly_back") or {}
        removed_any = False
        for u in set(equips):
            it = _find_bag_item(state, u)
            if not _is_free_bag_item(it) or not (int(it.get("type", 0) or 0) == 3 or _is_car_item(it)):
                continue
            row = eq_cfg.get(str(int(it.get("cid", 0))), {})
            qual = int(row.get("quality", 2))
            if player_state.consume_item(state, item_uid=u, count=1):
                removed_any = True
                entries = dis_back.get(str(qual)) or [[201000007, 100 * qual]]
                for cid_cnt in entries:
                    if len(cid_cnt) >= 2:
                        c_id, c_amt = int(cid_cnt[0]), int(cid_cnt[1])
                        rewards[c_id] = rewards.get(c_id, 0) + c_amt
                state.get("car_upgrades", {}).pop(u, None)
        if not removed_any:
            return False, []
        awards_list = [(k, v) for k, v in sorted(rewards.items()) if k > 0 and v > 0]
        handlers.grant_awards(state, awards_list)
        _recompute_all_with_talents(state)
        return True, awards_list

    state, awards_list = _with_locked_state(sess.uid, _mutate)
    if not awards_list:
        return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10290, "success": 0}))]
    return [
        *handlers.push_award_and_sync(state, awards_list, award_type=1, kind="PUSH"),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10290, "success": 1})),
    ]


def _handle_10231_equip_ins(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10231, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    e_uid = str(req.get("uid", ""))
    insc_cfg = config_loader.get_table("equipmentInscriptionConfig")

    camp_ids = sorted(int(k) for k, v in insc_cfg.items() if str(k).isdigit() and "camp" in v)
    orienta_ids = sorted(int(k) for k, v in insc_cfg.items() if str(k).isdigit() and "orienta" in v)

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, int]]:
        item = _find_bag_item(state, e_uid)
        if item is None or req_type not in (1, 2, 3):
            return False, {"type": req_type, "ins_camp": 0, "ins_orienta": 0}
        if int(item.get("type", 0) or 0) != 2 and not str(item.get("cid", "")).startswith("206"):
            return False, {"type": req_type, "ins_camp": 0, "ins_orienta": 0}

        pending = state.setdefault("equip_ins_pending", {})
        saved_camp = int((state.get("equip_inscriptions") or {}).get(e_uid, 0) or 0)
        saved_ori = int(item.get("ins_orienta", 0) or 0)

        if req_type == 1:
            p_rec = pending.get(e_uid) or {}
            return False, {
                "type": 1,
                "ins_camp": int(p_rec.get("ins_camp", saved_camp)),
                "ins_orienta": int(p_rec.get("ins_orienta", saved_ori)),
            }

        if req_type == 2:
            # Roll an inscription matching partner camp if equipped, else random camp inscription
            owner_uid = str(item.get("cuid", "") or "")
            owner = _find_partner(state, owner_uid) if owner_uid else None
            partner_camp = 0
            if owner is not None:
                p_row = config_loader.get_table("partnerConfig").get(str(int(owner.get("cid", 0))), {})
                partner_camp = int(p_row.get("camp", 0) or 0)
            matching_camp = [
                int(k) for k, v in insc_cfg.items()
                if str(k).isdigit() and "camp" in v and (partner_camp == 0 or int(v.get("camp", 0)) == partner_camp)
            ]
            chosen_camp = random.choice(matching_camp or camp_ids) if (matching_camp or camp_ids) else 101
            chosen_ori = random.choice(orienta_ids) if orienta_ids else 0
            pending[e_uid] = {"ins_camp": chosen_camp, "ins_orienta": chosen_ori}
            return True, {"type": 2, "ins_camp": chosen_camp, "ins_orienta": chosen_ori}

        # type == 3: confirm/save inscription into state["equip_inscriptions"]
        p_rec = pending.pop(e_uid, None)
        new_camp = int((p_rec or {}).get("ins_camp", saved_camp or (camp_ids[0] if camp_ids else 101)))
        new_ori = int((p_rec or {}).get("ins_orienta", saved_ori))
        state.setdefault("equip_inscriptions", {})[e_uid] = new_camp
        item["ins_orienta"] = new_ori
        item["equip_ins"] = f"{new_camp}_{new_ori}"
        _recompute_all_with_talents(state)
        return True, {"type": 3, "ins_camp": new_camp, "ins_orienta": new_ori}

    state, changed, res = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed and req_type in (2, 3):
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30231, proto_schema.encode_by_id(30231, res)))
    return packets


def _handle_10232_equip_dem_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10232, body) if body else {}
    equips = [str(u) for u in (req.get("equips") or []) if str(u)]
    eq_cfg = config_loader.get_table("equipmentConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[tuple[int, int]]]:
        rewards: dict[int, int] = {}
        removed_any = False
        for u in set(equips):
            it = _find_bag_item(state, u)
            if not _is_free_bag_item(it) or not _is_normal_equip_item(it, eq_cfg):
                continue
            row = eq_cfg.get(str(int(it.get("cid", 0))), {})
            if player_state.consume_item(state, item_uid=u, count=1):
                removed_any = True
                state.get("equip_inscriptions", {}).pop(u, None)
                dis = row.get("disintegrate") or [[200000002, 200]]
                for cid_cnt in dis:
                    if len(cid_cnt) >= 2:
                        c_id, c_amt = int(cid_cnt[0]), int(cid_cnt[1])
                        rewards[c_id] = rewards.get(c_id, 0) + c_amt
                rewards[201000002] = rewards.get(201000002, 0) + max(1, int(row.get("quality", 2)))
        if not removed_any:
            return False, []
        awards_list = [(k, v) for k, v in sorted(rewards.items()) if k > 0 and v > 0]
        handlers.grant_awards(state, awards_list)
        _recompute_all_with_talents(state)
        return True, awards_list

    state, awards_list = _with_locked_state(sess.uid, _mutate)
    if not awards_list:
        return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10232, "success": 0}))]
    return [
        *handlers.push_award_and_sync(state, awards_list, award_type=1, kind="PUSH"),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10232, "success": 1})),
    ]


def _handle_10233_equip_dem_type(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10233, body) if body else {}
    types = [int(t) for t in (req.get("types") or [])]

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        state["equip_dem_types"] = types
        return True, None

    _with_locked_state(sess.uid, _mutate)
    return [("SEND", 30233, proto_schema.encode_by_id(30233, {"suc": 1}))]


def _handle_10234_equip_dem_get_type(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    xuans = [int(t) for t in (state.get("equip_dem_types") or [])]
    return [("SEND", 30234, proto_schema.encode_by_id(30234, {"xuans": xuans}))]


def _handle_10252_partner_training_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10252, body) if body else {}
    p_uid = str(req.get("uid", ""))
    state = player_state.load_player(sess.uid)
    d_rec = (state.get("partner_drill") or {}).get(p_uid) or {}
    attrs = d_rec.get("attrs") or {}
    pending = d_rec.get("pending") or {}
    keys = sorted(set(list(attrs.keys()) + list(pending.keys()) + ["1001", "1002", "1003", "1004"]))
    props = [
        {"key": str(k), "value": int(round(float(attrs.get(k, 0)))), "value1": int(round(float(pending.get(k, 0))))}
        for k in keys
    ]
    return [("SEND", 30252, proto_schema.encode_by_id(30252, {"props": props}))]


def _sync_partner_training_props(state: dict[str, Any], partner: dict[str, Any], attrs: dict[str, Any]) -> None:
    p_uid = str(partner.get("uid", ""))
    partner["training_props"] = [
        {"key": str(k), "value": int(round(float(v))), "value1": 0}
        for k, v in sorted(attrs.items())
    ]
    t_rec = state.setdefault("partner_training", {}).setdefault(
        p_uid, {"property": [], "addProperty": []}
    )
    t_rec["property"] = [{"key": str(k), "value": int(round(float(v)))} for k, v in sorted(attrs.items())]


def _handle_10251_partner_training_jicheng(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10251, body) if body else {}
    dst_uid = str(req.get("uid", ""))
    src_uid = str(req.get("cuid", ""))

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        dst_p = _find_partner(state, dst_uid)
        src_p = _find_partner(state, src_uid)
        if dst_p is None or src_p is None:
            return False, 0
        drill_map = state.setdefault("partner_drill", {})
        src_rec = drill_map.get(src_uid) or {"score": 0, "attrs": {}, "pending": None}
        dst_rec = drill_map.get(dst_uid) or {"score": 0, "attrs": {}, "pending": None}
        new_dst_attrs = dict(src_rec.get("attrs") or {})
        new_src_attrs = dict(dst_rec.get("attrs") or {})
        drill_map[dst_uid] = {"score": int(src_rec.get("score", 0)), "attrs": new_dst_attrs, "pending": None}
        drill_map[src_uid] = {"score": int(dst_rec.get("score", 0)), "attrs": new_src_attrs, "pending": None}
        _sync_partner_training_props(state, dst_p, new_dst_attrs)
        _sync_partner_training_props(state, src_p, new_src_attrs)
        _recompute_all_with_talents(state)
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30251, proto_schema.encode_by_id(30251, {"suc": suc})))
    return packets


def _handle_10254_lianti_tilian(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10254, body) if body else {}
    p_uid = str(req.get("uid", ""))
    drill_cfg = config_loader.get_table("partnerDrillCurrencyConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, 0
        d_map = state.setdefault("partner_drill", {})
        rec = d_map.setdefault(p_uid, {"score": 0, "attrs": {}, "pending": None})
        stages = drill_cfg.get("overall_stage") or [34999]
        max_stage = int(stages[-1]) if stages else 34999
        if int(rec.get("score", 0) or 0) >= max_stage:
            return False, 0
        if not player_state.modify_currency(state, 200000002, -1000):
            return False, 0
        attrs = dict(rec.get("attrs") or {})
        val_weights = drill_cfg.get("value") or {"1001": 40, "1002": 5, "1003": 1, "1004": 0.2}
        for k, w in val_weights.items():
            attrs[str(k)] = float(attrs.get(str(k), 0.0)) + float(w) * 2.0
        rec["attrs"] = attrs
        rec["score"] = min(max_stage, _drill_score(attrs))
        _sync_partner_training_props(state, partner, attrs)
        _recompute_all_with_talents(state)
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30254, proto_schema.encode_by_id(30254, {"suc": suc})))
    return packets


def _handle_10255_lianti_jc(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10255, body) if body else {}
    p_uid = str(req.get("uid", ""))
    st_uid = str(req.get("st_uid", ""))

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        dst_p = _find_partner(state, p_uid)
        src_p = _find_partner(state, st_uid) if st_uid else None
        if dst_p is None or src_p is None or st_uid == p_uid:
            return False, 0
        d_map = state.setdefault("partner_drill", {})
        src_rec = dict(d_map.get(st_uid) or {"score": 0, "attrs": {}, "pending": None})
        dst_rec = dict(d_map.get(p_uid) or {"score": 0, "attrs": {}, "pending": None})
        src_attrs = dict(src_rec.get("attrs") or {})
        dst_attrs = dict(dst_rec.get("attrs") or {})
        src_rec["attrs"] = src_attrs
        dst_rec["attrs"] = dst_attrs
        d_map[p_uid] = src_rec
        d_map[st_uid] = dst_rec
        _sync_partner_training_props(state, dst_p, src_attrs)
        _sync_partner_training_props(state, src_p, dst_attrs)
        _recompute_all_with_talents(state)
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30255, proto_schema.encode_by_id(30255, {"suc": suc})))
    return packets


def _handle_10256_lianti_trans(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10256, body) if body else {}
    p_uid = str(req.get("partner_uid", ""))
    item_uid = str(req.get("item_uid", "") or "")

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, 0
        d_map = state.setdefault("partner_drill", {})
        rec = d_map.setdefault(p_uid, {"score": 0, "attrs": {}, "pending": None})
        attrs = dict(rec.get("attrs") or {})
        updated = False

        if item_uid:
            it = _find_bag_item(state, item_uid)
            if not _is_free_bag_item(it) or not player_state.consume_item(state, item_uid=item_uid, count=1):
                return False, 0
            item_props = it.get("props")
            if isinstance(item_props, dict) and item_props:
                for k, v in item_props.items():
                    attrs[str(k)] = float(attrs.get(str(k), 0.0)) + float(v)
            elif isinstance(item_props, list) and item_props:
                for entry in item_props:
                    k = str(entry.get("key", "") if isinstance(entry, dict) else entry[0])
                    v = float(entry.get("value", 0) if isinstance(entry, dict) else entry[1])
                    if k:
                        attrs[k] = float(attrs.get(k, 0.0)) + v
            else:
                attrs["1001"] = float(attrs.get("1001", 0.0)) + 120.0
                attrs["1002"] = float(attrs.get("1002", 0.0)) + 15.0
            updated = True

        pending = rec.get("pending")
        if isinstance(pending, dict) and pending:
            for k, v in pending.items():
                attrs[str(k)] = float(attrs.get(str(k), 0.0)) + float(v)
            rec["pending"] = None
            updated = True

        if updated:
            rec["attrs"] = attrs
            rec["score"] = _drill_score(attrs)
            _sync_partner_training_props(state, partner, attrs)
            _recompute_all_with_talents(state)
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30256, proto_schema.encode_by_id(30256, {"suc": suc})))
    return packets


def _handle_10257_partner_upz(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10257, body) if body else {}
    p_uid = str(req.get("uid", ""))
    cost_uids = [str(u) for u in (req.get("costuids") or []) if str(u)]
    lab_cfg = config_loader.get_table("laboratoryConfig")
    partner_cfg = config_loader.get_table("partnerConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, str]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, p_uid
        old_cid = int(partner.get("cid", 0))
        lab_row = lab_cfg.get(str(old_cid), {})
        next_cid = int(lab_row.get("next_id", 0) or 0)
        if next_cid <= 0 or str(next_cid) not in partner_cfg:
            return False, p_uid
        seen_cu: set[str] = set()
        for cu in cost_uids:
            if cu in seen_cu or not _is_consumable_fodder_partner(_find_partner(state, cu), exclude_uid=p_uid, state=state):
                return False, p_uid
            seen_cu.add(cu)
        for cu in cost_uids:
            player_state.remove_partner(state, cu)
            _cleanup_consumed_partner_aux(state, cu)
        p_row = partner_cfg[str(next_cid)]
        partner["cid"] = next_cid
        partner["qual"] = int(p_row.get("quality", partner.get("qual", 5)))
        if p_row.get("skin_id") is not None:
            partner["carry"] = str(p_row["skin_id"])
        player_state.sync_partner_haveall(state)
        _recompute_all_with_talents(state)
        return True, p_uid

    state, changed, out_uid = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30257, proto_schema.encode_by_id(30257, {"puid": out_uid})))
    return packets


def _handle_10258_partner_up_hunqi(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10258, body) if body else {}
    p_uid = str(req.get("uid", ""))

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, 0
        cur_hun = int(partner.get("hun_level", 0) or 0)
        if cur_hun >= 50 or not player_state.modify_currency(state, 200000002, -1000):
            return False, 0
        partner["hun_level"] = cur_hun + 1
        _recompute_all_with_talents(state)
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30258, proto_schema.encode_by_id(30258, {"suc": suc})))
    return packets


def _handle_10259_yuanshen_fenjie(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10259, body) if body else {}
    uids = [str(u) for u in (req.get("uid") or []) if str(u)]

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[tuple[int, int]]]:
        count = 0
        for u in set(uids):
            it = _find_bag_item(state, u)
            if _is_yuanshen_decompose_item(it) and player_state.consume_item(state, item_uid=u, count=1):
                count += 1
        if count <= 0:
            return False, []
        awards_list = [(201000002, 50 * count), (200000002, 5000 * count)]
        for k, v in awards_list:
            player_state._add_award_to_state(state, k, v)
        return True, awards_list

    state, awards_list = _with_locked_state(sess.uid, _mutate)
    if not awards_list:
        return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10259, "success": 0}))]
    return [
        *handlers.push_award_and_sync(state, awards_list, award_type=1, kind="PUSH"),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10259, "success": 1})),
    ]


def _handle_10260_temper_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10260, body) if body else {}
    p_uid = str(req.get("uid", ""))
    state = player_state.load_player(sess.uid)
    t_map = state.get("partner_temper")
    t_rec = t_map.get(p_uid) if isinstance(t_map, dict) else None
    if not isinstance(t_rec, dict):
        t_rec = {}
    return [
        (
            "SEND",
            30260,
            proto_schema.encode_by_id(
                30260,
                {
                    "stage": int(t_rec.get("stage", 1) or 1),
                    "infos": list(t_rec.get("infos") or []) if isinstance(t_rec.get("infos"), list) else [],
                    "lock": int(t_rec.get("lock", 0) or 0),
                },
            ),
        )
    ]


def _handle_10235_car_xuan_skill(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10235, body) if body else {}
    raw_skills = req.get("skill_ids")
    skill_ids = list(
        dict.fromkeys(
            sid for sid in (_safe_int(s, 0) for s in (raw_skills if isinstance(raw_skills, (list, tuple)) else []))
            if sid > 0
        )
    )[:20]

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[int]]:
        state["car_xuan_skills"] = skill_ids
        _recompute_all_with_talents(state)
        return True, skill_ids

    state, saved = _with_locked_state(sess.uid, _mutate)
    return [
        *handlers.push_full_sync(state, kind="PUSH"),
        ("SEND", 30235, proto_schema.encode_by_id(30235, {"suc": 1, "skill_ids": saved})),
    ]


def _handle_10236_car_player_skills(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    raw = state.get("car_xuan_skills")
    skills = (
        [sid for sid in (_safe_int(s, 0) for s in raw) if sid > 0][:20]
        if isinstance(raw, list)
        else []
    )
    if not skills:
        skills = [301900101, 301900102]
    return [("SEND", 30236, proto_schema.encode_by_id(30236, {"skill_ids": skills}))]


def _handle_10237_get_stronger(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10237, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    state = player_state.load_player(sess.uid)
    raw_partners = state.get("partners") if isinstance(state.get("partners"), list) else []
    first_partner = next((p for p in raw_partners if isinstance(p, dict)), {})
    partner = _find_partner(state, p_uid) or first_partner
    uid_out = str(partner.get("uid", p_uid) or "p_1001")
    lv = max(1, _safe_int(partner.get("level"), 1))
    pe_map = state.get("partner_equips") if isinstance(state.get("partner_equips"), dict) else {}
    eq_entry = pe_map.get(uid_out)
    eq_cnt = len(eq_entry) if isinstance(eq_entry, (dict, list)) else 0
    datas = [
        f"0_{min(1000, lv * 10 + eq_cnt * 50)}_1000",
        f"1_{min(500, lv * 5)}_500",
        f"2_{min(500, eq_cnt * 125)}_500",
    ]
    return [
        (
            "SEND",
            30237,
            proto_schema.encode_by_id(
                30237, {"tou_data": {"pet_uid": uid_out, "datas": datas}}
            ),
        )
    ]


def _handle_10238_new_zhen_send(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    tous = [str(x) for x in (state.get("new_zhen_tous") or [])]
    return [("SEND", 30238, proto_schema.encode_by_id(30238, {"tous": tous}))]


def _handle_10246_new_zhen_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    tous = [str(x) for x in (state.get("new_zhen_tous") or [])]
    return [("SEND", 30246, proto_schema.encode_by_id(30246, {"tous": tous}))]


def _handle_10242_change_skin_show(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10242, body) if body else {}
    p_uid = str(req.get("uid", ""))
    skin_id = int(req.get("skinid", 0) or 0)
    color_id = int(req.get("colorid", 0) or 0)
    skin_cfg = config_loader.get_table("partnerSkinConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, None
        if skin_id > 0:
            if skin_cfg and str(skin_id) not in skin_cfg:
                return False, None
            partner["carry"] = str(skin_id)
            partner["fashion_code"] = color_id
            skins_list = state.setdefault("partner_skins", {}).setdefault(p_uid, [])
            if str(skin_id) not in [str(x) for x in skins_list]:
                skins_list.append(str(skin_id))
            u_skins = state.setdefault("settings", {}).setdefault("unlocked_skins", [])
            if str(skin_id) not in [str(x) for x in u_skins]:
                u_skins.append(str(skin_id))
        shows = state.setdefault("partner_skin_shows", {})
        shows[p_uid] = {"skinid": skin_id, "colorid": color_id}
        _recompute_all_with_talents(state)
        return True, None

    state, changed, _ = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(
        (
            "SEND",
            30242,
            proto_schema.encode_by_id(
                30242, {"uid": p_uid, "skinid": skin_id, "colorid": color_id}
            ),
        )
    )
    return packets


def _handle_10243_is_used_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10243, body) if body else {}
    cid = str(int(req.get("cid", 0) or 0))
    state = player_state.load_player(sess.uid)
    used_set: set[str] = set()
    for p in state.get("partners", []):
        if p.get("carry"):
            used_set.add(str(p["carry"]))
    for vals in (state.get("partner_skins") or {}).values():
        if isinstance(vals, list):
            for v in vals:
                used_set.add(str(v))
    settings_obj = state.get("settings") if isinstance(state.get("settings"), dict) else {}
    for v in (settings_obj.get("unlocked_skins") or []):
        used_set.add(str(v))
    for v in state.get("used_skin_cids") or []:
        used_set.add(str(v))
    return [("SEND", 30243, proto_schema.encode_by_id(30243, {"state": "1" if cid in used_set else "0"}))]


def _handle_10244_color_skin_viewed_list(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    viewed = [str(x) for x in (state.get("color_skin_viewed") or []) if str(x)]
    s_list = "#".join(viewed) if viewed else "#"
    return [("SEND", 30244, proto_schema.encode_by_id(30244, {"skinid_list": s_list}))]


def _handle_10245_has_view_color_skin_list(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10245, body) if body else {}
    raw_list = str(req.get("skinid_list", "") or "")
    new_ids = [s for s in raw_list.split("#") if s]

    def _mutate(state: dict[str, Any]) -> tuple[bool, str]:
        viewed = [str(x) for x in (state.get("color_skin_viewed") or []) if str(x)]
        added = False
        for s in new_ids:
            if s not in viewed:
                viewed.append(s)
                added = True
        if added:
            state["color_skin_viewed"] = viewed
        return added, "#".join(viewed) if viewed else "#"

    _state, s_list = _with_locked_state(sess.uid, _mutate)
    return [("SEND", 30245, proto_schema.encode_by_id(30245, {"skinid_list": s_list}))]


def _handle_10268_partner_show_skin(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10268, body) if body else {}
    p_uid = str(req.get("uid", ""))
    skin_id = int(req.get("skin_id", 0) or 0)
    skin_cfg = config_loader.get_table("partnerSkinConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, bool]:
        partner = _find_partner(state, p_uid)
        if partner is None or skin_id <= 0:
            return False, False
        if skin_cfg and str(skin_id) not in skin_cfg:
            return False, False
        partner["carry"] = str(skin_id)
        skins_list = state.setdefault("partner_skins", {}).setdefault(p_uid, [])
        if str(skin_id) not in [str(x) for x in skins_list]:
            skins_list.append(str(skin_id))
        u_skins = state.setdefault("settings", {}).setdefault("unlocked_skins", [])
        if str(skin_id) not in [str(x) for x in u_skins]:
            u_skins.append(str(skin_id))
        _recompute_all_with_talents(state)
        return True, True

    state, did_change = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if did_change:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30268, proto_schema.encode_by_id(30268, {"uid": p_uid, "skin_id": skin_id})))
    return packets


def _owned_chuanji_same_ids(state: dict[str, Any], partner_cfg: dict[str, Any]) -> list[int]:
    out: list[int] = []
    seen: set[int] = set()
    for c in state.get("partner_haveall") or []:
        ci = int(c)
        row = partner_cfg.get(str(ci))
        sid = int(row.get("same_id", ci) or ci) if isinstance(row, dict) else ci
        if sid > 0 and sid not in seen:
            seen.add(sid)
            out.append(sid)
    return out


def _chuanji_states_list(state: dict[str, Any]) -> list[str]:
    partner_cfg = config_loader.get_table("partnerConfig")
    owned_sids = _owned_chuanji_same_ids(state, partner_cfg)
    claimed_p = {
        int((partner_cfg.get(str(int(c))) or {}).get("same_id", int(c)) or int(c))
        for c in ((state.get("chuanji_awards") or {}).get("partner") or [])
    }
    claimed_f = {
        int((partner_cfg.get(str(int(c))) or {}).get("same_id", int(c)) or int(c))
        for c in ((state.get("chuanji_awards") or {}).get("fabao") or [])
    }
    states: list[str] = []
    for sid in owned_sids:
        p_st = 2 if sid in claimed_p else 1
        f_st = 2 if sid in claimed_f else 1
        states.append(f"{sid}_{p_st}_{f_st}")
    return states


def _handle_10247_partner_chuanji_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10247, body) if body else {}
    cid = int(req.get("cid", 0) or 0)
    req_type = int(req.get("type", 0) or 0)
    partner_cfg = config_loader.get_table("partnerConfig")
    known_sids = {
        int(row["same_id"])
        for row in partner_cfg.values()
        if isinstance(row, dict) and row.get("same_id") is not None
    }

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[int, list[tuple[int, int]]]]:
        cj = state.setdefault("chuanji_awards", {"partner": [], "fabao": []})
        p_list = cj.setdefault("partner", [])
        f_list = cj.setdefault("fabao", [])
        owned_sids = _owned_chuanji_same_ids(state, partner_cfg)
        owned_set = set(owned_sids)
        awards_count = 0

        if cid == 0 and req_type == 0:
            for sid in owned_sids:
                if sid not in p_list:
                    p_list.append(sid)
                    awards_count += 1
                if sid not in f_list:
                    f_list.append(sid)
                    awards_count += 1
        elif cid > 0:
            row = partner_cfg.get(str(cid))
            target_sid = int(row.get("same_id", cid) or cid) if isinstance(row, dict) else cid
            if target_sid not in owned_set:
                return False, (0, [])
            target = f_list if req_type == 2 else p_list
            if target_sid not in target:
                target.append(target_sid)
                awards_count += 1

        if awards_count <= 0:
            return False, (0, [])
        awards = [(200000003, 50 * awards_count)]
        handlers.grant_awards(state, awards)
        _recompute_all_with_talents(state)
        return True, (1, awards)

    state, (suc, awards) = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc and awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    packets.append(
        (
            "SEND",
            30247,
            proto_schema.encode_by_id(
                30247, {"cid": cid, "suc": suc, "type": req_type, "state": 2 if suc else 0}
            ),
        )
    )
    return packets


def _handle_10248_partners_award(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 30248, proto_schema.encode_by_id(30248, {"states": _chuanji_states_list(state)}))]


def _handle_10262_yn_lock_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    yn_state = int(state.get("yn_lock_state", 1) or 1)
    return [("SEND", 30262, proto_schema.encode_by_id(30262, {"state": yn_state}))]


def _handle_10263_back_genshin(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10263, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    target_id = str(req.get("id", "") or "")

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[bool, str]]:
        if req_type != 2 or not target_id:
            return False, (False, "200000002#10000")
        claimed = state.setdefault("back_genshin_claimed", [])
        if target_id in claimed or len(claimed) >= 50:
            return False, (False, "")
        target_p = _find_partner(state, target_id)
        target_it = _find_bag_item(state, target_id)
        if target_p is not None and int(target_p.get("is_lock", target_p.get("lock", 0)) or 0) != 0:
            return False, (False, "")
        if target_p is None and (target_it is None or int(target_it.get("is_lock", 0) or 0) != 0):
            return False, (False, "")
        claimed.append(target_id)
        player_state._add_award_to_state(state, 200000002, 10000)
        return True, (True, "200000002#10000")

    state, (did_claim, infos) = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if did_claim:
        packets.extend(handlers.push_award_and_sync(state, [(200000002, 10000)], award_type=1, kind="PUSH"))
    packets.append(("SEND", 30263, proto_schema.encode_by_id(30263, {"infos": infos})))
    return packets


def _handle_10266_partner_change(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10266, body) if body else {}
    p_uid = str(req.get("uid", ""))
    target_cid = int(req.get("cid", 0) or 0)
    partner_cfg = config_loader.get_table("partnerConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        partner = _find_partner(state, p_uid)
        if partner is None or int(partner.get("is_lock", partner.get("lock", 0)) or 0) != 0:
            return False, 0
        if target_cid > 0 and str(target_cid) in partner_cfg:
            row = partner_cfg[str(target_cid)]
            src_qual = int(partner.get("qual", 5) or 5)
            tgt_qual = int(row.get("quality", src_qual) or src_qual)
            if tgt_qual != src_qual:
                return False, 0
            partner["cid"] = target_cid
            partner["qual"] = tgt_qual
            if row.get("skin_id") is not None:
                partner["carry"] = str(row["skin_id"])
            player_state.sync_partner_haveall(state)
            _recompute_all_with_talents(state)
            return True, 1
        return False, 0

    state, changed, res_type = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30266, proto_schema.encode_by_id(30266, {"type": res_type, "cd": 0})))
    return packets


def _handle_10267_partner_heaven(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10267, body) if body else {}
    p_uid = str(req.get("uid", ""))
    req_lv = int(req.get("lv", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, req_lv
        cur_lv = int(partner.get("heaven_lv", 0) or 0)
        if cur_lv >= 20 or not player_state.modify_currency(state, 200000002, -2000):
            return False, cur_lv
        new_lv = min(20, cur_lv + 1)
        partner["heaven_lv"] = new_lv
        _recompute_all_with_talents(state)
        return True, new_lv

    state, changed, new_lv = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30267, proto_schema.encode_by_id(30267, {"uid": p_uid, "lv": new_lv})))
    return packets


def _handle_10287_partner_team_down(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10287, body) if body else {}
    p_uid = str(req.get("uid", ""))

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, 0
        active_uids: set[str] = {
            str(p.get("uid", ""))
            for p in state.get("partners", [])
            if p.get("uid") and int(p.get("is_team", 0) or 0) != 0
        }
        team1 = (state.get("teams") or {}).get("1") or {}
        if isinstance(team1, dict):
            for entry in team1.get("form_list") or []:
                val = str(entry.get("value", "") if isinstance(entry, dict) else (entry[1] if len(entry) >= 2 else ""))
                if val and val != "0":
                    active_uids.add(val)
        if p_uid in active_uids and len(active_uids - {p_uid}) < 1:
            return False, 0
        partner["is_team"] = 0
        for team in (state.get("teams") or {}).values():
            if isinstance(team, dict) and isinstance(team.get("form_list"), list):
                team["form_list"] = [
                    e for e in team["form_list"]
                    if str(e.get("value", "") if isinstance(e, dict) else e[1]) != p_uid
                ]
        _recompute_all_with_talents(state)
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30287, proto_schema.encode_by_id(30287, {"success": suc})))
    return packets


def _parse_partner_uid_list(state: dict[str, Any], raw: str) -> list[str]:
    """Parse single or '_'/','/'#'-joined partner UIDs without splitting real 'p_xxxx' UIDs."""
    text = str(raw or "").strip()
    if not text:
        return []
    known_uids = [str(p.get("uid", "")) for p in state.get("partners", []) if p.get("uid")]
    known_set = set(known_uids)
    if text in known_set:
        return [text]
    if "," in text or "#" in text:
        return [tok.strip() for tok in re.split(r"[,#]+", text) if tok.strip()]
    # Greedy longest-match scan against known partner UIDs separated by '_'
    known_sorted = sorted(known_set, key=len, reverse=True)
    matched: list[str] = []
    pos = 0
    n = len(text)
    while pos < n:
        if text[pos] == "_":
            pos += 1
            continue
        hit = None
        for uid in known_sorted:
            end = pos + len(uid)
            if text.startswith(uid, pos) and (end == n or text[end] == "_"):
                hit = uid
                break
        if hit is not None:
            matched.append(hit)
            pos += len(hit)
            continue
        # Fallback: extract standard p_<digits> token at current position, else skip to next '_'
        m_std = re.match(r"p_\d+", text[pos:])
        if m_std and (pos + m_std.end() == n or text[pos + m_std.end()] == "_"):
            matched.append(m_std.group(0))
            pos += m_std.end()
        else:
            nxt = text.find("_", pos)
            if nxt < 0:
                matched.append(text[pos:])
                break
            matched.append(text[pos:nxt])
            pos = nxt + 1
    return matched


def _handle_10292_partner_return_self(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10292, body) if body else {}
    req_type = int(req["type"]) if "type" in req and req.get("type") is not None else 0
    p_uid = str(req.get("partner", ""))
    cost_uid = str(req.get("cost_partner", "") or "")

    if req_type == 0:
        state = player_state.load_player(sess.uid)
        today = time.strftime("%Y-%m-%d")
        rec = ((state.get("partner_guizhen") or {}).get(p_uid)) or {}
        day_exp = int(rec.get("day_exp", 0) or 0) if rec.get("day") == today else 0
        total_exp = int(rec.get("total_exp", 0) or 0)
        return [
            (
                "SEND",
                30292,
                proto_schema.encode_by_id(
                    30292,
                    {
                        "type": 0,
                        "partner": p_uid,
                        "total_exp": total_exp,
                        "day_exp": day_exp,
                        "add_exp": 0,
                    },
                ),
            )
        ]

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, int]]:
        player_state.ensure_welfare_period_resets(state)
        target_p = _find_partner(state, p_uid) if p_uid else None
        if not p_uid or target_p is None:
            return False, {"total_exp": 0, "day_exp": 0, "add_exp": 0}
        guizhen = state.setdefault("partner_guizhen", {})
        today = time.strftime("%Y-%m-%d")
        rec = guizhen.setdefault(p_uid, {"total_exp": 0, "day_exp": 0, "day": today})
        if rec.get("day") != today:
            rec["day"] = today
            rec["day_exp"] = 0
        rs_cfg = (config_loader.get_table("ReturnSelfConfig") or {}).get("config") or {}
        max_exp = max(100, int(rs_cfg.get("max", 51200) or 51200))
        day_limit = max(1, int(rs_cfg.get("limit", 100) or 100))
        cur_total = int(rec.get("total_exp", 0) or 0)
        cur_day = int(rec.get("day_exp", 0) or 0)
        partner_cfg = config_loader.get_table("partnerConfig") or {}

        def _qual_of(p_obj: dict[str, Any]) -> str:
            pc_row = partner_cfg.get(str(p_obj.get("cid", ""))) or {}
            return str(pc_row.get("qualification") or p_obj.get("qual") or 0)

        def _fanpu_roll_exp() -> int:
            rng = rs_cfg.get("fanpu_range") or [10, 20, 30]
            probs = rs_cfg.get("fanpu_prob") or [75, 20, 5]
            if isinstance(rng, list) and rng and isinstance(probs, list) and len(probs) == len(rng):
                return max(1, int(random.choices(rng, weights=[max(1, int(w)) for w in probs], k=1)[0]))
            return 20

        def _fodder_exp(fodder_p: dict[str, Any]) -> int:
            gen_cost = rs_cfg.get("general_cost") or {}
            t_q = _qual_of(target_p)
            f_q = _qual_of(fodder_p)
            mapped = (gen_cost.get(t_q) or {}).get(f_q) if isinstance(gen_cost.get(t_q), dict) else None
            if mapped is not None and int(mapped) > 0:
                return int(mapped)
            return 100

        add_exp = 0
        if req_type == 1:
            if cur_total >= max_exp or cur_day >= day_limit:
                return False, {"total_exp": cur_total, "day_exp": cur_day, "add_exp": 0}
            if not cost_uid:
                cid_s = str(target_p.get("cid", "") or "")
                shard_cid = int(f"2050{cid_s[3:6]}05") if len(cid_s) >= 6 and cid_s[3:6].isdigit() else 0
                fanpu_cost = max(1, int(rs_cfg.get("fanpu_cost", 10) or 10))
                if shard_cid <= 0 or not player_state.consume_item(state, cid=shard_cid, count=fanpu_cost):
                    return False, {"total_exp": cur_total, "day_exp": cur_day, "add_exp": 0}
                raw_add = _fanpu_roll_exp()
                add_exp = min(raw_add, max(0, max_exp - cur_total), max(0, day_limit - cur_day))
                rec["total_exp"] = cur_total + add_exp
                rec["day_exp"] = cur_day + add_exp
                _recompute_all_with_talents(state)
                return True, {"total_exp": rec["total_exp"], "day_exp": rec["day_exp"], "add_exp": add_exp}
            cost_p = _find_partner(state, cost_uid)
            if _is_consumable_fodder_partner(cost_p, exclude_uid=p_uid, state=state):
                raw_add = _fodder_exp(cost_p)
                add_exp = min(raw_add, max(0, max_exp - cur_total), max(0, day_limit - cur_day))
                player_state.remove_partner(state, cost_uid)
                _cleanup_consumed_partner_aux(state, cost_uid)
                rec["total_exp"] = cur_total + add_exp
                rec["day_exp"] = cur_day + add_exp
                _recompute_all_with_talents(state)
                return True, {"total_exp": rec["total_exp"], "day_exp": rec["day_exp"], "add_exp": add_exp}
        if req_type == 2 and cost_uid:
            if cur_total >= max_exp or cur_day >= day_limit:
                return False, {"total_exp": cur_total, "day_exp": cur_day, "add_exp": 0}
            cost_p = _find_partner(state, cost_uid)
            if _is_consumable_fodder_partner(cost_p, exclude_uid=p_uid, state=state):
                raw_add = _fodder_exp(cost_p)
                add_exp = min(raw_add, max(0, max_exp - cur_total), max(0, day_limit - cur_day))
                player_state.remove_partner(state, cost_uid)
                _cleanup_consumed_partner_aux(state, cost_uid)
                rec["total_exp"] = cur_total + add_exp
                rec["day_exp"] = cur_day + add_exp
                _recompute_all_with_talents(state)
                return True, {"total_exp": rec["total_exp"], "day_exp": rec["day_exp"], "add_exp": add_exp}
        if req_type == 3:
            if cost_uid:
                if cur_total >= max_exp:
                    return False, {"total_exp": cur_total, "day_exp": int(rec.get("day_exp", 0) or 0), "add_exp": 0}
                cand_uids = _parse_partner_uid_list(state, cost_uid)
                seen_u: set[str] = set()
                valid_fodders: list[tuple[str, dict[str, Any]]] = []
                for cu in cand_uids:
                    if cu in seen_u:
                        continue
                    seen_u.add(cu)
                    fp = _find_partner(state, cu)
                    if _is_consumable_fodder_partner(fp, exclude_uid=p_uid, state=state):
                        valid_fodders.append((cu, fp))
                if valid_fodders:
                    raw_total_add = 0
                    consumed_uids: list[str] = []
                    for cu, fp in valid_fodders:
                        if cur_total + raw_total_add >= max_exp:
                            break
                        raw_total_add += _fodder_exp(fp)
                        consumed_uids.append(cu)
                    for cu in consumed_uids:
                        player_state.remove_partner(state, cu)
                        _cleanup_consumed_partner_aux(state, cu)
                    add_exp = min(raw_total_add, max(0, max_exp - cur_total))
                    rec["total_exp"] = cur_total + add_exp
                    rec["day_exp"] = int(rec.get("day_exp", 0) or 0) + add_exp
                    _recompute_all_with_talents(state)
                    return True, {"total_exp": rec["total_exp"], "day_exp": rec["day_exp"], "add_exp": add_exp}
                return False, {"total_exp": cur_total, "day_exp": int(rec.get("day_exp", 0) or 0), "add_exp": 0}
            total_exp = int(rec.get("total_exp", 0) or 0)
            claimed_exp = int(rec.get("claimed_exp", 0) or 0)
            if total_exp > claimed_exp:
                delta_exp = total_exp - claimed_exp
                rec["claimed_exp"] = total_exp
                handlers.grant_awards(state, [(200000009, delta_exp * 10)])
                return True, {"total_exp": total_exp, "day_exp": int(rec.get("day_exp", 0)), "add_exp": 0}
        return False, {"total_exp": int(rec.get("total_exp", 0)), "day_exp": int(rec.get("day_exp", 0)), "add_exp": 0}

    meta_changed = {"val": False}

    def _mutate_wrap(state: dict[str, Any]) -> tuple[bool, dict[str, int]]:
        changed, out = _mutate(state)
        meta_changed["val"] = changed
        return changed, out

    state, exp_info = _with_locked_state(sess.uid, _mutate_wrap)
    packets: list[tuple[str, int, bytes]] = []
    if meta_changed["val"]:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(
        (
            "SEND",
            30292,
            proto_schema.encode_by_id(
                30292,
                {
                    "type": req_type,
                    "partner": p_uid,
                    "total_exp": exp_info["total_exp"],
                    "day_exp": exp_info["day_exp"],
                    "add_exp": exp_info["add_exp"],
                },
            ),
        )
    )
    return packets


def _handle_10279_brood_tujian(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    bt = state.get("brood_tujian") or {}
    lit = {int(c) for c in (bt.get("lit") or [])}
    for c in state.get("partner_haveall") or []:
        lit.add(int(c))
    tj_list = [{"key": str(c), "value": "1"} for c in sorted(lit)]
    return [("SEND", 30279, proto_schema.encode_by_id(30279, {"tj_list": tj_list, "success": 1}))]


def _handle_10280_brood_tujian_light(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10280, body) if body else {}
    cid = int(req.get("cid", 0) or 0)
    partner_cfg = config_loader.get_table("partnerConfig") or {}

    def _mutate(state: dict[str, Any]) -> tuple[bool, bool]:
        if cid <= 0 or (partner_cfg and str(cid) not in partner_cfg):
            return False, False
        bt = state.setdefault("brood_tujian", {"lit": [], "star_awarded": 0})
        lit = bt.setdefault("lit", [])
        if cid not in lit:
            lit.append(cid)
            _recompute_all_with_talents(state)
            return True, True
        return False, False

    state, did_light = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if did_light:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30280, proto_schema.encode_by_id(30280, {"cid": cid})))
    return packets


def _handle_10281_brood_tujian_award(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[int, list[tuple[int, int]]]]:
        bt = state.setdefault("brood_tujian", {"lit": [], "star_awarded": 0})
        all_lit = {int(c) for c in (bt.get("lit") or [])} | {int(c) for c in (state.get("partner_haveall") or [])}
        lit_cnt = len(all_lit)
        prev_awarded = int(bt.get("star_awarded", 0) or 0)
        if lit_cnt <= prev_awarded:
            return False, (lit_cnt, [])
        delta = lit_cnt - prev_awarded
        bt["star_awarded"] = lit_cnt
        awards = [(200000003, 100 * delta)]
        handlers.grant_awards(state, awards)
        _recompute_all_with_talents(state)
        return True, (lit_cnt, awards)

    state, (star_cnt, awards) = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    packets.append(
        ("SEND", 30281, proto_schema.encode_by_id(30281, {"star": star_cnt, "state": "1" if awards else "0"}))
    )
    return packets


def _handle_10284_fatality_upstar(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10284, body) if body else {}
    f_uid = str(req.get("uid", ""))
    item_list = [str(u) for u in (req.get("item_list") or []) if str(u) and str(u) != f_uid]

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        item = _find_bag_item(state, f_uid)
        if item is None:
            return False, 0
        cur_star = int(item.get("star", 0) or 0)
        if cur_star >= 15 or not item_list:
            return False, 0
        seen_u: set[str] = set()
        for u in item_list:
            if u in seen_u or not _is_free_bag_item(_find_bag_item(state, u)):
                return False, 0
            seen_u.add(u)
        for u in item_list:
            player_state.consume_item(state, item_uid=u, count=1)
        item["star"] = cur_star + 1
        _recompute_all_with_talents(state)
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30284, proto_schema.encode_by_id(30284, {"success": suc})))
    return packets


# ---------------------------------------------------------------------------
# Wave 5B: 102xx tail + 192xx (Natal) + 194xx (BenMing)
# ---------------------------------------------------------------------------


def _ensure_natal(state: dict[str, Any]) -> dict[str, Any]:
    natal = state.get("natal")
    if not isinstance(natal, dict):
        natal = {}
        state["natal"] = natal
    if not isinstance(natal.get("links"), list):
        natal["links"] = []
    if not isinstance(natal.get("huaxing"), list):
        natal["huaxing"] = []
    if not isinstance(natal.get("jiban"), list):
        natal["jiban"] = []
    if not isinstance(natal.get("jinhua"), dict):
        natal["jinhua"] = {}
    if not isinstance(natal.get("talent"), dict):
        natal["talent"] = {}
    if not isinstance(natal.get("st"), dict):
        natal["st"] = {}
    if "lv" not in natal:
        natal["lv"] = 1
    return natal


def _handle_10253_partner_skill_check(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10253, body) if body else {}
    p_uid = str(req.get("uid", ""))
    choose = int(req.get("choose", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, bool]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, False
        partner["yuanshen_skill_check"] = choose
        return True, True

    state, ok = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if ok:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10253, "success": 1 if ok else 0})))
    return packets


def _handle_10261_temper_pos(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10261, body) if body else {}
    op_type = int(req.get("type", 0) or 0)
    p_uid = str(req.get("uid", ""))
    infos_str = str(req.get("infos", "") or "")
    add_id = str(req.get("addId", "") or "")

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, {"stage": 0, "infos": [], "lock": 0}
        target_uid = str(partner.get("uid", p_uid))
        t_map = state.get("partner_temper")
        if not isinstance(t_map, dict):
            t_map = {}
            state["partner_temper"] = t_map
        rec = t_map.get(target_uid)
        if not isinstance(rec, dict):
            rec = {"stage": 0, "infos": ["1_1_0", "1_2_0", "1_3_0"], "lock": 0}
            t_map[target_uid] = rec
        if not isinstance(rec.get("infos"), list) or not rec.get("infos"):
            rec["infos"] = ["1_1_0", "1_2_0", "1_3_0"]

        if op_type == 3:
            rec["stage"] = max(1, int(rec.get("stage", 0) or 0))
            rec["lock"] = max(1, int(rec.get("lock", 0) or 0))
        elif op_type == 1:
            req_parts = infos_str.split("_") if "_" in infos_str else ["1", "1", "0"]
            st_key = req_parts[0]
            slot_key = req_parts[1] if len(req_parts) >= 2 else "1"
            if not (st_key.isdigit() and 1 <= int(st_key) <= 10 and slot_key.isdigit() and 1 <= int(slot_key) <= 6):
                return False, {
                    "stage": int(rec.get("stage", 1) or 1),
                    "infos": list(rec.get("infos") or []),
                    "lock": int(rec.get("lock", 0) or 0),
                }
            rec["stage"] = max(1, int(rec.get("stage", 0) or 0))
            attr_val = add_id if add_id.isdigit() and int(add_id) > 0 else "1001"
            if add_id and not add_id.isdigit():
                fodder = _find_partner(state, add_id)
                if not _is_consumable_fodder_partner(fodder, exclude_uid=target_uid, state=state):
                    return False, {
                        "stage": int(rec.get("stage", 1) or 1),
                        "infos": list(rec.get("infos") or []),
                        "lock": int(rec.get("lock", 0) or 0),
                    }
                player_state.remove_partner(state, fodder["uid"])  # type: ignore[index]
                _cleanup_consumed_partner_aux(state, str(fodder["uid"]))  # type: ignore[index]
                attr_val = "1002"
            replaced = False
            new_infos: list[str] = []
            for entry in rec["infos"]:
                ep = str(entry).split("_")
                if len(ep) >= 3 and ep[0] == st_key and ep[1] == slot_key:
                    new_infos.append(f"{st_key}_{slot_key}_{attr_val}")
                    replaced = True
                else:
                    new_infos.append(str(entry))
            if not replaced:
                new_infos.append(f"{st_key}_{slot_key}_{attr_val}")
            rec["infos"] = new_infos
            rec["lock"] = min(3, max(1, int(rec.get("lock", 0) or 0) + 1))
        elif op_type == 2:
            req_parts = infos_str.split("_") if "_" in infos_str else ["1", "1", "0"]
            st_key = req_parts[0]
            slot_key = req_parts[1] if len(req_parts) >= 2 else "1"
            if not (st_key.isdigit() and 1 <= int(st_key) <= 10 and slot_key.isdigit() and 1 <= int(slot_key) <= 6):
                return False, {
                    "stage": int(rec.get("stage", 1) or 1),
                    "infos": list(rec.get("infos") or []),
                    "lock": int(rec.get("lock", 0) or 0),
                }
            rec["infos"] = [
                f"{st_key}_{slot_key}_0"
                if (len(str(e).split("_")) >= 3 and str(e).split("_")[0] == st_key and str(e).split("_")[1] == slot_key)
                else str(e)
                for e in rec["infos"]
            ]
        else:
            return False, {
                "stage": int(rec.get("stage", 0) or 0),
                "infos": list(rec.get("infos") or []),
                "lock": int(rec.get("lock", 0) or 0),
            }

        _recompute_all_with_talents(state)
        return True, {
            "stage": int(rec.get("stage", 1) or 1),
            "infos": list(rec.get("infos") or []),
            "lock": int(rec.get("lock", 1) or 1),
        }

    state, changed, t_out = _with_locked_sync_state(sess.uid, _mutate)
    if not changed:
        return [
            ("SEND", 30260, proto_schema.encode_by_id(30260, t_out)),
            ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10261, "success": 0})),
        ]
    return [
        *handlers.push_full_sync(state, kind="PUSH"),
        ("SEND", 30260, proto_schema.encode_by_id(30260, t_out)),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10261, "success": 1})),
    ]


def _handle_10264_partner_god_up(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10264, body) if body else {}
    p_uid = str(req.get("uid", ""))
    e_uid = str(req.get("euid", ""))
    req_index = int(req.get("index", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, bool]:
        if req_index < 0 or req_index > 6:
            return False, False
        partner = _find_partner(state, p_uid)
        item = _find_bag_item(state, e_uid)
        if partner is None or not _is_god_equip_item(item) or int(item.get("is_lock", 0) or 0) != 0:
            return False, False
        slot_key = str(req_index if req_index > 0 else 1)
        god_map = state.setdefault("partner_god_equips", {})
        # Clear from any previous partner slot (unlocked cross-partner transfer supported cleanly)
        for other_p, slots in list(god_map.items()):
            if isinstance(slots, dict):
                for sk, sv in list(slots.items()):
                    if str(sv) == e_uid:
                        del slots[sk]
        p_god = god_map.setdefault(p_uid, {})
        old_uid = str(p_god.get(slot_key, "") or "")
        if old_uid and old_uid != e_uid:
            old_it = _find_bag_item(state, old_uid)
            if old_it is not None:
                old_it["cuid"] = ""
        p_god[slot_key] = e_uid
        item["cuid"] = p_uid
        _recompute_all_with_talents(state)
        return True, True

    state, ok = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if ok:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10264, "success": 1 if ok else 0})))
    return packets


def _handle_10265_partner_god_down(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10265, body) if body else {}
    p_uid = str(req.get("uid", ""))
    e_uid = str(req.get("euid", ""))
    req_index = int(req.get("index", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, bool]:
        p_god = (state.get("partner_god_equips") or {}).get(p_uid)
        if not isinstance(p_god, dict) or not p_god:
            return False, False
        removed: list[str] = []
        if req_index > 0 and str(req_index) in p_god:
            removed.append(str(p_god.pop(str(req_index))))
        elif e_uid and e_uid != "0":
            for sk, sv in list(p_god.items()):
                if str(sv) == e_uid:
                    removed.append(str(p_god.pop(sk)))
        else:
            removed.extend(str(v) for v in p_god.values() if v)
            p_god.clear()
        if not removed:
            return False, False
        for r_uid in removed:
            it = _find_bag_item(state, r_uid)
            if it is not None and str(it.get("cuid", "")) == p_uid:
                it["cuid"] = ""
        _recompute_all_with_talents(state)
        return True, True

    state, ok = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if ok:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10265, "success": 1 if ok else 0})))
    return packets


def _handle_10283_friend_holy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10283, body) if body else {}
    p_uid = str(req.get("uid", ""))

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, 0
        partner["holy_state"] = 1
        shown = state.setdefault("partner_holy_shown", [])
        if p_uid not in shown:
            shown.append(p_uid)
        return True, 1

    _state, st_val = _with_locked_state(sess.uid, _mutate)
    return [("SEND", 30283, proto_schema.encode_by_id(30283, {"uid": p_uid, "state": st_val}))]


def _handle_10286_partner_assist_event(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10286, body) if body else {}
    op_type = int(req.get("type", 0) or 0)
    kv_map = {str(kv.get("key", "")): str(kv.get("value", "")) for kv in (req.get("infos") or [])}
    m_uid = kv_map.get("mID", "")
    u_uid = kv_map.get("uID", "")

    def _clear_partner_assist(state: dict[str, Any], target_uid: str) -> None:
        if not target_uid:
            return
        tp = _find_partner(state, target_uid)
        if tp is not None:
            other_uid = str(tp.get("assist_id", "") or "")
            if other_uid and other_uid != "remove":
                op = _find_partner(state, other_uid)
                if op is not None and str(op.get("assist_id", "")) == target_uid:
                    op["assist_id"] = ""
                    op["assist_state"] = 0
            tp["assist_id"] = ""
            tp["assist_state"] = 0
        state.setdefault("partner_assists", {}).pop(target_uid, None)

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[bool, list[tuple[int, int]]]]:
        m_p = _find_partner(state, m_uid)
        if m_p is None:
            return False, (False, [])
        assists = state.setdefault("partner_assists", {})
        refund_awards: list[tuple[int, int]] = []
        if op_type == 1:
            u_p = _find_partner(state, u_uid)
            if u_p is None or u_uid == m_uid:
                return False, (False, [])
            _clear_partner_assist(state, m_uid)
            _clear_partner_assist(state, u_uid)
            lv = max(1, int(m_p.get("assist_lv", 1) or 1))
            m_p["assist_id"] = u_uid
            m_p["assist_state"] = 1
            m_p["assist_lv"] = lv
            u_p["assist_id"] = m_uid
            u_p["assist_state"] = 2
            assists[m_uid] = {"u_uid": u_uid, "lv": lv}
        elif op_type == 0:
            _clear_partner_assist(state, m_uid)
        elif op_type == 2:
            cur_lv = max(1, int(m_p.get("assist_lv", 1) or 1))
            if int(m_p.get("assist_state", 0) or 0) != 1 or cur_lv >= 100:
                return False, (False, [])
            if not player_state.modify_currency(state, 200000002, -500):
                return False, (False, [])
            new_lv = cur_lv + 1
            m_p["assist_lv"] = new_lv
            if m_uid in assists and isinstance(assists[m_uid], dict):
                assists[m_uid]["lv"] = new_lv
        elif op_type == 3:
            cur_lv = max(1, int(m_p.get("assist_lv", 1) or 1))
            if cur_lv <= 1:
                return False, (False, [])
            m_p["assist_lv"] = 1
            if m_uid in assists and isinstance(assists[m_uid], dict):
                assists[m_uid]["lv"] = 1
            refund_awards = [(200000002, (cur_lv - 1) * 500)]
            handlers.grant_awards(state, refund_awards)
        else:
            return False, (False, [])
        _recompute_all_with_talents(state)
        return True, (True, refund_awards)

    state, (ok, refund_awards) = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if ok:
        if refund_awards:
            packets.extend(handlers.push_award_and_sync(state, refund_awards, award_type=1, kind="PUSH"))
        else:
            packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30286, proto_schema.encode_by_id(30286, {"msg": 1 if ok else 0})))
    return packets


def _handle_10291_blood_fen_jie(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10291, body) if body else {}
    equips = [str(u) for u in (req.get("equips") or []) if str(u)]
    eq_cfg = config_loader.get_table("equipmentConfig") or {}
    prop_cfg = config_loader.get_table("propConfig") or {}

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[tuple[int, int]]]:
        cnt = 0
        total_silver = 0
        total_stone = 0
        hb_bloods = (state.get("holy_beast") or {}).get("bloods")
        for u in set(equips):
            it = _find_bag_item(state, u)
            if _is_blood_decompose_item(it):
                cid_s = str(int(it.get("cid", 0) or 0))
                row = eq_cfg.get(cid_s) or prop_cfg.get(cid_s) or {}
                qual = max(1, int(row.get("quality", it.get("quality", 3)) or 3))
                if player_state.consume_item(state, item_uid=u, count=1):
                    cnt += 1
                    total_silver += 1000 * qual
                    total_stone += 10 * qual
            elif isinstance(hb_bloods, dict) and u in hb_bloods:
                b_entry = hb_bloods.get(u)
                if not isinstance(b_entry, dict) or _is_free_bag_item(b_entry):
                    qual = max(1, int((b_entry or {}).get("quality", 3) or 3)) if isinstance(b_entry, dict) else 3
                    hb_bloods.pop(u, None)
                    cnt += 1
                    total_silver += 1000 * qual
                    total_stone += 10 * qual
        if cnt <= 0:
            return False, []
        awards = [(200000002, max(2000 * cnt, total_silver)), (201000002, max(20 * cnt, total_stone))]
        handlers.grant_awards(state, awards)
        _recompute_all_with_talents(state)
        return True, awards

    state, awards = _with_locked_state(sess.uid, _mutate)
    if not awards:
        return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10291, "success": 0}))]
    return [
        *handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10291, "success": 1})),
    ]


# --- 192xx: Natal (本命链接 / 化形 / 羁绊) ---


def _handle_19201_natal_link(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19201, body) if body else {}
    natal_id = str(req.get("natal_id", "") or "")
    partner_uid = str(req.get("partner_uid", "") or "")
    position = str(req.get("position", "") or "")
    uid_field = str(req.get("uid", "") or "")
    partner_cfg = config_loader.get_table("partnerConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[int, str]]:
        natal = _ensure_natal(state)
        natal_p = _find_partner(state, uid_field) or _find_partner(state, natal_id)
        linked_p = _find_partner(state, partner_uid) if partner_uid else None

        if natal_p is None:
            # Real UI NATAL_LINK_WINDOW sends natal_id=<natal_partner_cid>, partner_uid=<ordinary_uid>, uid=""
            if uid_field or not _is_ascii_digits(natal_id) or natal_id not in partner_cfg:
                return False, (0, "")
            if partner_uid and linked_p is None:
                return False, (0, "")
            target_cid = _safe_int(natal_id, 0)
            target_sid = _safe_int((partner_cfg[natal_id] or {}).get("same_id"), target_cid) or target_cid
            for p in (state.get("partners") if isinstance(state.get("partners"), list) else []):
                if not isinstance(p, dict):
                    continue
                p_cid = _safe_int(p.get("cid"), 0)
                p_sid = _safe_int((partner_cfg.get(str(p_cid)) or {}).get("same_id"), p_cid) or p_cid
                if p_cid == target_cid or (target_sid > 0 and p_sid == target_sid):
                    natal_p = p
                    break
            if natal_p is None:
                if int((partner_cfg[natal_id] or {}).get("quality", 0) or 0) > 5:
                    return False, (0, "")
                natal_p = player_state.add_partner(state, target_cid, level=1, star=0)
            player_state.sync_partner_haveall(state)
        elif partner_uid and linked_p is None and partner_uid != str(natal_p.get("uid", "")):
            return False, (0, "")

        target_uid = str(natal_p.get("uid", ""))
        if not target_uid:
            return False, (0, "")
        links = natal["links"]
        existing = next((x for x in links if isinstance(x, dict) and x.get("uid") == target_uid), None)
        link_val = partner_uid or natal_id or target_uid
        if existing is None:
            deposit: list[list[int]] = []
            if player_state.modify_currency(state, 200000002, -1000):
                deposit.append([200000002, 1000])
                if player_state.consume_item(state, cid=201000002, count=10):
                    deposit.append([201000002, 10])
            else:
                return False, (0, "")
            links.append({"uid": target_uid, "natal_id": natal_id or target_uid, "partner_uid": link_val, "position": position, "deposit": deposit})
        else:
            existing["natal_id"] = natal_id or existing.get("natal_id", target_uid)
            existing["partner_uid"] = link_val
            if position:
                existing["position"] = position
        natal_p["link_id"] = link_val
        natal_p["jinh_level"] = max(1, int(natal_p.get("jinh_level", 1) or 1))
        natal_p["jj_level"] = max(1, int(natal_p.get("jj_level", 1) or 1))
        if linked_p is not None and str(linked_p.get("uid", "")) != target_uid:
            linked_p["link_id"] = target_uid
        _recompute_all_with_talents(state)
        return True, (1, target_uid)

    state, (suc, out_uid) = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 39201, proto_schema.encode_by_id(39201, {"success": suc, "uid": out_uid})))
    return packets


def _handle_19202_natal_unlink(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19202, body) if body else {}
    op_type = _safe_int(req.get("type"), 1) or 1
    p_uid = str(req.get("uid", "") or "")
    award_str = "200000002#1000_201000002#10"

    if op_type == 1:
        return [
            ("SEND", 39202, proto_schema.encode_by_id(39202, {"type": 1, "uid": p_uid, "award": award_str}))
        ]

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[tuple[int, int]]]:
        natal = _ensure_natal(state)
        before_len = len(natal["links"])
        removed_entries = [
            x for x in natal["links"]
            if isinstance(x, dict) and (x.get("uid") == p_uid or x.get("partner_uid") == p_uid)
        ]
        natal["links"] = [
            x for x in natal["links"]
            if not (isinstance(x, dict) and (x.get("uid") == p_uid or x.get("partner_uid") == p_uid))
        ]
        partner = _find_partner(state, p_uid)
        had_partner_link = False
        if partner is not None:
            old_link = str(partner.get("link_id", "-1") or "-1")
            if old_link not in ("", "-1"):
                had_partner_link = True
                other_p = _find_partner(state, old_link)
                if other_p is not None and str(other_p.get("link_id", "")) == p_uid:
                    other_p["link_id"] = "-1"
            partner["link_id"] = "-1"
        for p in state.get("partners", []):
            if str(p.get("link_id", "")) == p_uid:
                p["link_id"] = "-1"
                had_partner_link = True
        removed = len(natal["links"]) < before_len or had_partner_link
        awards: list[tuple[int, int]] = []
        if removed:
            agg_refund: dict[int, int] = {}
            for rem_e in removed_entries:
                for dep in rem_e.get("deposit") or []:
                    if isinstance(dep, (list, tuple)) and len(dep) >= 2:
                        dc, dq = int(dep[0]), int(dep[1])
                        if dc > 0 and dq > 0:
                            agg_refund[dc] = agg_refund.get(dc, 0) + dq
            if agg_refund:
                awards = sorted(agg_refund.items())
            elif not removed_entries:
                awards = [(200000002, 1000)]
        handlers.grant_awards(state, awards)
        if removed:
            _recompute_all_with_talents(state)
        return removed, awards

    state, awards = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    packets.append(
        ("SEND", 39202, proto_schema.encode_by_id(39202, {"type": op_type, "uid": p_uid, "award": award_str}))
    )
    return packets


def _handle_19203_natal_huaxing_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19203, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    state = player_state.load_player(sess.uid)
    natal = state.get("natal") if isinstance(state.get("natal"), dict) else {}
    raw_hx = natal.get("huaxing") if isinstance(natal.get("huaxing"), list) else []
    skins = [
        str(x.get("hx_id"))
        for x in raw_hx
        if isinstance(x, dict) and (not p_uid or x.get("uid") == p_uid) and x.get("hx_id")
    ]
    skins_str = "_".join(skins) if skins else "0"
    return [("SEND", 39203, proto_schema.encode_by_id(39203, {"skins": skins_str}))]


def _handle_19204_natal_huaxing_change(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19204, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    hx_id = _safe_int(req.get("hx_id"), 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        partner = _find_partner(state, p_uid)
        if not p_uid or partner is None or hx_id <= 0:
            return False, 0
        natal = _ensure_natal(state)
        exists = any(
            isinstance(x, dict) and x.get("uid") == p_uid and _safe_int(x.get("hx_id"), 0) == hx_id
            for x in natal["huaxing"]
        )
        if not exists:
            if len(natal["huaxing"]) >= 30:
                return False, 0
            natal["huaxing"].append({"uid": p_uid, "hx_id": hx_id})
        natal.setdefault("active_hx", {})[p_uid] = hx_id
        if partner is not None:
            partner["fashion_code"] = hx_id
        _recompute_all_with_talents(state)
        return True, hx_id

    state, changed, saved_hx = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 39204, proto_schema.encode_by_id(39204, {"success": 1 if changed else 0, "hx_id": saved_hx})))
    return packets


def _build_natal_jiban_infos(state: dict[str, Any], p_uid: str) -> list[dict[str, Any]]:
    natal = state.get("natal") if isinstance(state.get("natal"), dict) else {}
    partner = _find_partner(state, p_uid)
    cid_str = str(_safe_int((partner or {}).get("cid"), 12010205) or 12010205)
    partner_tbl = config_loader.get_table("partnerConfig") or {}
    p_row = partner_tbl.get(cid_str) if isinstance(partner_tbl.get(cid_str), dict) else {}
    same_id = str(p_row.get("same_id", cid_str) or cid_str)
    comb_cfg = (config_loader.get_table("fateFetterCombinConfig") or {}).get(same_id)

    unlocked_map: dict[tuple[str, int], int] = {}
    extra_grouped: dict[str, list[dict[str, str]]] = {}
    raw_jiban = natal.get("jiban") if isinstance(natal.get("jiban"), list) else []
    for entry in raw_jiban:
        if not isinstance(entry, dict):
            continue
        if p_uid and entry.get("uid") and entry.get("uid") != p_uid:
            continue
        g_key = str(entry.get("key", "1") or "1")
        f_id = _safe_int(entry.get("fetter"), 1) or 1
        star = _safe_int(entry.get("star"), 1) or 1
        unlocked_map[(g_key, f_id)] = max(unlocked_map.get((g_key, f_id), 0), star)
        extra_grouped.setdefault(g_key, []).append({"key": str(f_id), "value": f"{star}#1"})

    if isinstance(comb_cfg, dict) and comb_cfg:
        grouped: dict[str, list[dict[str, str]]] = {}
        for g_key in sorted(comb_cfg.keys(), key=lambda x: _safe_int(x, 0) if _is_ascii_digits(str(x)) else 0):
            grp_val = comb_cfg[g_key]
            raw_fids = grp_val.get("fetter") if isinstance(grp_val, dict) else None
            f_ids = raw_fids if isinstance(raw_fids, (list, tuple)) and raw_fids else [1]
            flist: list[dict[str, str]] = []
            for fid in f_ids:
                fi = _safe_int(fid, 0)
                if fi <= 0:
                    continue
                star = unlocked_map.get((str(g_key), fi), 0)
                flist.append({"key": str(fi), "value": f"{star}#1" if star > 0 else "1#0"})
            grouped[str(g_key)] = flist
        return [{"key": gk, "fetter": flist} for gk, flist in grouped.items()]

    if extra_grouped:
        return [{"key": gk, "fetter": flist} for gk, flist in extra_grouped.items()]
    return [{"key": "1", "fetter": [{"key": "1", "value": "1#0"}]}]


def _handle_19205_natal_jiban_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19205, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    state = player_state.load_player(sess.uid)
    infos = _build_natal_jiban_infos(state, p_uid)
    return [("SEND", 39205, proto_schema.encode_by_id(39205, {"uid": p_uid, "infos": infos}))]


def _handle_19206_natal_jiban_unlock(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19206, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    fetter_id = _safe_int(req.get("fetter"), 1) or 1
    g_key = str(req.get("key", "1") or "1")

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        if not p_uid or _find_partner(state, p_uid) is None:
            return False, 0
        natal = _ensure_natal(state)
        existing = next(
            (
                x for x in natal["jiban"]
                if isinstance(x, dict)
                and x.get("uid") == p_uid
                and str(x.get("key", "")) == g_key
                and _safe_int(x.get("fetter"), 0) == fetter_id
            ),
            None,
        )
        if existing is None:
            if len(natal["jiban"]) >= 30 or not player_state.modify_currency(state, 200000002, -1000):
                return False, 0
            natal["jiban"].append({"uid": p_uid, "fetter": fetter_id, "key": g_key, "star": 1})
            star = 1
        else:
            cur_s = _safe_int(existing.get("star"), 1) or 1
            if cur_s >= 10 or not player_state.modify_currency(state, 200000002, -1000):
                return False, cur_s
            star = cur_s + 1
            existing["star"] = star
        _recompute_all_with_talents(state)
        return True, star

    state, changed, star = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(
        (
            "SEND",
            39206,
            proto_schema.encode_by_id(
                39206,
                {
                    "uid": p_uid,
                    "info": {"key": str(fetter_id), "value": f"{star}#1"} if star > 0 else {"key": str(fetter_id), "value": "0#0"},
                    "key": g_key,
                },
            ),
        )
    )
    return packets


def _handle_19207_natal_fetter_red(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    natal = state.get("natal") if isinstance(state.get("natal"), dict) else {}
    partner_cfg = config_loader.get_table("partnerConfig") or {}
    comb_cfg = config_loader.get_table("fateFetterCombinConfig") or {}
    raw_jiban = natal.get("jiban") if isinstance(natal.get("jiban"), list) else []
    activated_pairs = {
        (str(x.get("uid", "")), _safe_int(x.get("fetter"), 0))
        for x in raw_jiban
        if isinstance(x, dict)
    }
    infos: list[dict[str, Any]] = []
    raw_partners = state.get("partners") if isinstance(state.get("partners"), list) else []
    for p in raw_partners:
        if not isinstance(p, dict):
            continue
        p_uid = str(p.get("uid", "") or "")
        if not p_uid:
            continue
        link_id = str(p.get("link_id", "") or "")
        red_val = 0
        if link_id and link_id != "-1":
            cid_str = str(_safe_int(p.get("cid"), 0))
            p_cfg_row = partner_cfg.get(cid_str) if isinstance(partner_cfg.get(cid_str), dict) else {}
            same_id = str(p_cfg_row.get("same_id", cid_str) or cid_str)
            p_comb = comb_cfg.get(same_id) or comb_cfg.get(cid_str)
            if isinstance(p_comb, dict) and p_comb:
                for grp_val in p_comb.values():
                    if isinstance(grp_val, dict):
                        for fid in (grp_val.get("fetter") if isinstance(grp_val.get("fetter"), (list, tuple)) else []):
                            if (p_uid, _safe_int(fid, 0)) not in activated_pairs:
                                red_val = 1
                                break
                    if red_val:
                        break
            elif (p_uid, 1) not in activated_pairs:
                red_val = 1
        infos.append({"key": p_uid, "value": red_val})
    return [("SEND", 39207, proto_schema.encode_by_id(39207, {"success": 1, "infos": infos}))]


# --- 194xx: BenMing (本命进化 / 境界 / 天赋 / 剧情 / 境界点 / 神通) ---


def _handle_19401_benm_jinhua_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19401, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    state = player_state.load_player(sess.uid)
    natal = state.get("natal") or {}
    partner = _find_partner(state, p_uid)
    lv = int((natal.get("jinhua") or {}).get(p_uid, (partner or {}).get("jinh_level", 1)) or 1)
    return [("SEND", 39401, proto_schema.encode_by_id(39401, {"uid": p_uid, "level": max(1, lv)}))]


def _handle_19402_benm_jinhua_add(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19402, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    cost_partners = [str(u) for u in (req.get("cost_partners") or []) if str(u)]

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, 1
        natal = _ensure_natal(state)
        seen_cu: set[str] = set()
        for cu in cost_partners:
            if cu in seen_cu or not _is_consumable_fodder_partner(_find_partner(state, cu), exclude_uid=p_uid, state=state):
                return False, int(natal["jinhua"].get(p_uid, 1) or 1)
            seen_cu.add(cu)
        cur_lv = int(natal["jinhua"].get(p_uid, 1) or 1)
        if cur_lv >= 20:
            return False, cur_lv
        if not cost_partners and not player_state.modify_currency(state, 200000002, -2000):
            return False, cur_lv
        for cu in cost_partners:
            player_state.remove_partner(state, cu)
            _cleanup_consumed_partner_aux(state, cu)
        new_lv = cur_lv + 1
        natal["jinhua"][p_uid] = new_lv
        partner["jinh_level"] = new_lv
        _recompute_all_with_talents(state)
        return True, new_lv

    state, changed, new_lv = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 39402, proto_schema.encode_by_id(39402, {"uid": p_uid, "level": new_lv})))
    return packets


def _handle_19403_benm_jilevel_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19403, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    state = player_state.load_player(sess.uid)
    natal = state.get("natal") or {}
    partner = _find_partner(state, p_uid)
    lv = int((natal.get("jilevel") or {}).get(p_uid, (partner or {}).get("jj_level", natal.get("lv", 1))) or 1)
    return [("SEND", 39403, proto_schema.encode_by_id(39403, {"uid": p_uid, "level": max(1, lv)}))]


def _handle_19404_benm_jilevel_add(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19404, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    cost_partners = [str(u) for u in (req.get("cost_partners") or []) if str(u)]

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        partner = _find_partner(state, p_uid)
        if partner is None:
            return False, 1
        natal = _ensure_natal(state)
        jilevel_map = natal.setdefault("jilevel", {})
        cur_lv = int(jilevel_map.get(p_uid, natal.get("lv", 1)) or 1)
        if cur_lv >= 20:
            return False, cur_lv
        seen_cu: set[str] = set()
        for cu in cost_partners:
            if cu in seen_cu or not _is_consumable_fodder_partner(_find_partner(state, cu), exclude_uid=p_uid, state=state):
                return False, cur_lv
            seen_cu.add(cu)
        if not cost_partners and not player_state.modify_currency(state, 200000002, -2000):
            return False, cur_lv
        for cu in cost_partners:
            player_state.remove_partner(state, cu)
            _cleanup_consumed_partner_aux(state, cu)
        new_lv = cur_lv + 1
        jilevel_map[p_uid] = new_lv
        natal["lv"] = min(20, max(int(natal.get("lv", 1) or 1) + 1, new_lv))
        partner["jj_level"] = new_lv
        _recompute_all_with_talents(state)
        return True, new_lv

    state, changed, new_lv = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 39404, proto_schema.encode_by_id(39404, {"uid": p_uid, "level": new_lv})))
    return packets


def _format_benm_talent_payload(state: dict[str, Any], p_uid: str) -> dict[str, str]:
    natal = state.get("natal") if isinstance(state.get("natal"), dict) else {}
    t_map = natal.get("talent") if isinstance(natal.get("talent"), dict) else {}
    t_rec = t_map.get(p_uid)
    slots = (t_rec.get("slots") if isinstance(t_rec, dict) else None)
    if not isinstance(slots, dict):
        slots = {}
    if not slots:
        infos_str = "1#1#1#-1#0_2#0#1#-1#0_3#0#1#-1#0"
    else:
        parts = []
        for idx, k_str in enumerate(sorted(slots.keys(), key=lambda x: int(x) if str(x).isdigit() else 0)):
            s = slots[k_str]
            unlocked = int(s.get("unlocked", 1) or 0)
            stage = int(s.get("stage", 1) or 1)
            s_idx = int(s.get("idx", idx) or 0)
            eff = int(s.get("eff", 0) or 0)
            parts.append(f"{k_str}#{unlocked}#{stage}#{s_idx}#{eff}")
        infos_str = "_".join(parts)
    partner = _find_partner(state, p_uid)
    cid_str = str((partner or {}).get("cid", 12010205))
    same_id = str((config_loader.get_table("partnerConfig").get(cid_str) or {}).get("same_id", cid_str))
    return {"infos": infos_str, "sameId": same_id}


def _handle_19405_benm_talent(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19405, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    state = player_state.load_player(sess.uid)
    payload = _format_benm_talent_payload(state, p_uid)
    return [("SEND", 39405, proto_schema.encode_by_id(39405, payload))]


def _handle_19406_benm_talent_choose(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19406, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    key = int(req.get("key", 1) or 1)
    op_type = _safe_int(req.get("type"), 1) or 1
    t_id = int(req.get("id", 0) or 0)
    stage = int(req.get("stage", 1) or 1)

    def _mutate(state: dict[str, Any]) -> tuple[bool, bool]:
        if not p_uid or _find_partner(state, p_uid) is None:
            return False, False
        if not (1 <= key <= 3) or not (1 <= stage <= 10):
            return False, False
        natal = _ensure_natal(state)
        t_rec = natal["talent"].setdefault(
            p_uid,
            {
                "lv": 0,
                "slots": {
                    "1": {"unlocked": 1, "stage": 1, "idx": -1, "eff": 0},
                    "2": {"unlocked": 0, "stage": 1, "idx": -1, "eff": 0},
                    "3": {"unlocked": 0, "stage": 1, "idx": -1, "eff": 0},
                },
            },
        )
        slots = t_rec.setdefault("slots", {})
        slot = slots.setdefault(str(key), {"unlocked": 1, "stage": stage, "idx": -1, "eff": 0})
        slot["unlocked"] = 1
        slot["stage"] = stage
        if "id" in req and 0 <= t_id <= 5:
            slot["idx"] = t_id
        elif t_id > 5:
            slot["id"] = t_id
            slot["idx"] = max(0, int(slot.get("idx", 0) or 0))
        slot["eff"] = 1
        t_rec["lv"] = max(1, sum(1 for s in slots.values() if int(s.get("unlocked", 0) or 0) > 0))
        _recompute_all_with_talents(state)
        return True, True

    state, ok = _with_locked_state(sess.uid, _mutate)
    if not ok:
        return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 19406, "success": 0}))]
    return [
        *handlers.push_full_sync(state, kind="PUSH"),
        ("SEND", 39405, proto_schema.encode_by_id(39405, _format_benm_talent_payload(state, p_uid))),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 19406, "success": 1})),
    ]


def _handle_19407_benm_jq_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19407, body) if body else {}
    op_type = _safe_int(req.get("type"), 1) or 1
    com_id = int(req.get("com_id", 0) or 0)
    if com_id <= 0 and op_type == 1:
        state = player_state.load_player(sess.uid)
        cur_id = int((state.get("natal") or {}).get("story_com_id", 100) or 100)
        return [("SEND", 39407, proto_schema.encode_by_id(39407, {"com_id": cur_id}))]

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        natal = _ensure_natal(state)
        prev_id = int(natal.get("story_com_id", 100) or 100)
        if com_id > 0:
            if prev_id == com_id:
                return False, prev_id
            natal["story_com_id"] = com_id
        elif op_type != 1:
            natal["story_com_id"] = prev_id + 1
        cur_id = int(natal.get("story_com_id", 100) or 100)
        return cur_id != prev_id, cur_id

    _state, out_id = _with_locked_state(sess.uid, _mutate)
    return [("SEND", 39407, proto_schema.encode_by_id(39407, {"com_id": out_id}))]


def _handle_19408_benm_jh_point_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19408, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    target_lv = int(req.get("level", 1) or 1)

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        partner = _find_partner(state, p_uid)
        if not p_uid or partner is None:
            return False, 0
        if target_lv <= 0 or target_lv > 20:
            return False, int((state.get("natal") or {}).get("jinhua", {}).get(p_uid, 1) or 1)
        natal = _ensure_natal(state)
        cur_lv = int(natal["jinhua"].get(p_uid, 1) or 1)
        new_lv = min(20, max(cur_lv, target_lv, 1))
        if new_lv > cur_lv and not player_state.modify_currency(state, 200000002, -1000 * (new_lv - cur_lv)):
            return False, cur_lv
        natal["jinhua"][p_uid] = new_lv
        partner["jinh_level"] = new_lv
        _recompute_all_with_talents(state)
        return True, new_lv

    state, changed, out_lv = _with_locked_sync_state(sess.uid, _mutate)
    uid_digits = "".join(ch for ch in p_uid if ch.isdigit())
    uid_int = int(uid_digits[:9]) if uid_digits else 1
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(
        (
            "SEND",
            39408,
            proto_schema.encode_by_id(
                39408,
                {"uid": uid_int, "attr": f"1001#{200 * out_lv}_1002#{20 * out_lv}" if out_lv > 0 else "", "level": out_lv},
            ),
        )
    )
    return packets


def _handle_19409_benm_st(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19409, body) if body else {}
    op_type = int(req.get("type", 0) or 0)
    p_uid = str(req.get("uid", "") or "")

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[int, list[dict[str, int]]]]:
        natal = _ensure_natal(state)
        st_rec = natal["st"].get(p_uid)
        cur_id = int(st_rec.get("id", 0) or 0) if isinstance(st_rec, dict) else 0
        if op_type == 1:
            if not p_uid or _find_partner(state, p_uid) is None:
                return False, (max(1, cur_id), [])
            if cur_id >= 20 or not player_state.modify_currency(state, 200000002, -1000):
                return False, (max(1, cur_id), [])
            new_id = cur_id + 1
            attrs = {"1001": 200 * new_id, "1002": 20 * new_id}
            natal["st"][p_uid] = {"id": new_id, "lv": new_id, "attrs": attrs}
            _recompute_all_with_talents(state)
            did_mut = True
        else:
            new_id = max(1, cur_id)
            attrs = (
                st_rec.get("attrs") if isinstance(st_rec, dict) and isinstance(st_rec.get("attrs"), dict)
                else {"1001": 200 * new_id, "1002": 20 * new_id}
            )
            did_mut = False
        props = [{"key": str(k), "value": int(v)} for k, v in attrs.items()]
        return did_mut, (new_id, props)

    state, changed, (st_id, props) = _with_locked_sync_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if changed:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 39409, proto_schema.encode_by_id(39409, {"id": st_id, "uid": p_uid, "props": props})))
    return packets


def _handle_19410_benm_st_fen(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19410, body) if body else {}
    equips = [str(u) for u in (req.get("equips") or []) if str(u)]
    eq_cfg = config_loader.get_table("equipmentConfig") or {}
    prop_cfg = config_loader.get_table("propConfig") or {}

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[tuple[int, int]]]:
        cnt = 0
        total_silver = 0
        total_stone = 0
        for u in set(equips):
            it = _find_bag_item(state, u)
            if _is_shentong_decompose_item(it):
                cid_s = str(int(it.get("cid", 0) or 0))
                row = eq_cfg.get(cid_s) or prop_cfg.get(cid_s) or {}
                qual = max(1, int(row.get("quality", it.get("quality", 3)) or 3))
                if player_state.consume_item(state, item_uid=u, count=1):
                    cnt += 1
                    total_silver += 600 * qual
                    total_stone += 10 * qual
        if cnt <= 0:
            return False, []
        awards = [(200000002, max(1000 * cnt, total_silver)), (201000002, max(20 * cnt, total_stone))]
        handlers.grant_awards(state, awards)
        _recompute_all_with_talents(state)
        return True, awards

    state, awards = _with_locked_state(sess.uid, _mutate)
    if not awards:
        return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 19410, "success": 0}))]
    return [
        *handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 19410, "success": 1})),
    ]


def _handle_10285_fatality_reset(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10285, body) if body else {}
    f_uid = str(req.get("uid", ""))

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[tuple[int, int]]]:
        item = _find_bag_item(state, f_uid)
        if item is None or int(item.get("is_lock", 0) or 0) != 0:
            return False, []
        lv = int(item.get("mythLv", item.get("level", 1)) or 1)
        st = int(item.get("star", 0) or 0)
        if lv <= 1 and st <= 0:
            return False, []
        item["star"] = 0
        item["level"] = 1
        item["mythLv"] = 1
        invested = int(item.pop("invested_lingshi", 0) or 0)
        if invested > 0:
            awards = [(200000002, invested)]
        else:
            awards = [(201000002, max(1, (lv - 1) + st))]
        handlers.grant_awards(state, awards)
        _recompute_all_with_talents(state)
        return True, awards

    state, awards = _with_locked_state(sess.uid, _mutate)
    if not awards:
        return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10285, "success": 0}))]
    return [
        *handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"),
        ("PUSH", 50005, handlers.encode_team_packet(state, team_id=1)),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10285, "success": 1})),
    ]


_FORMATION_ORB_CID = 201000017
_FORMATION_RUNE_CID = 201000018
_FORMATION_LINGSHI_CID = 200000002
_FORMATION_MAX_LV = 20
_FORMATION_MAX_STAR = 5
_FORMATION_MAX_STAGE = 9


def _formation_cfg() -> dict[str, Any]:
    return config_loader.get_table("formationConfig") or {}


def _formation_cfg_entry(fid: int) -> dict[str, Any] | None:
    cfg = _formation_cfg()
    row = cfg.get(str(fid))
    return row if isinstance(row, dict) else None


def _formation_state(state: dict[str, Any]) -> dict[str, Any]:
    formation = state.setdefault("formation", {})
    cfg = _formation_cfg()
    cfg_ids = sorted(int(k) for k in cfg.keys() if str(k).isdigit()) or [1, 2]
    if not isinstance(formation.get("formations"), list):
        formation["formations"] = [
            {
                "id": cid,
                "lv": 1,
                "star": 1,
                "exp": 0,
                "is_team": 1 if cid == cfg_ids[0] else 0,
                "stage": 0,
                "activation": 1 if cid in (1, 2) else 0,
            }
            for cid in cfg_ids
        ]
    else:
        existing_ids = {int(f.get("id", 0) or 0) for f in formation["formations"] if isinstance(f, dict)}
        for cid in cfg_ids:
            if cid not in existing_ids:
                formation["formations"].append(
                    {"id": cid, "lv": 1, "star": 1, "exp": 0, "is_team": 0, "stage": 0, "activation": 0}
                )
    if not isinstance(formation.get("teams"), dict):
        formation["teams"] = {"1": "1#0#0#0#0"}
    return formation


def _formation_to_proto(entry: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": int(entry.get("id", 1) or 1),
        "lv": int(entry.get("lv", 1) or 1),
        "star": int(entry.get("star", 1) or 1),
        "stage": int(entry.get("stage", 0) or 0),
        "activation": int(entry.get("activation", 0) or 0),
    }


def _find_existing_formation(formations: list[dict[str, Any]], fid: int) -> dict[str, Any] | None:
    if fid <= 0:
        return None
    fid_str = str(fid)
    prefix = fid_str[:6] if fid >= 1000000 else ""
    for entry in formations:
        eid = int(entry.get("id", 0) or 0)
        if eid == fid or (prefix and str(eid).startswith(prefix)):
            return entry
    return None


def _find_or_create_formation(formations: list[dict[str, Any]], fid: int) -> dict[str, Any]:
    existing = _find_existing_formation(formations, fid)
    if existing is not None:
        return existing
    norm_id = _advance_formation_id_star(fid, 1) if fid >= 1000000 else fid
    created = {
        "id": norm_id,
        "lv": 1,
        "star": 1,
        "exp": 0,
        "is_team": 0,
        "stage": 0,
        "activation": 0,
    }
    formations.append(created)
    return created


def _advance_formation_id_star(fid: int, new_star: int) -> int:
    s = str(fid)
    if fid >= 1000000 and len(s) >= 8 and s[6:8].isdigit():
        return int(f"{s[:6]}{new_star:02d}{s[8:]}")
    return fid


def _seed_legacy_formation_spent(entry: dict[str, Any]) -> None:
    """Backfill baseline spent ledger for legacy formations upgraded before ledger tracking."""
    if isinstance(entry.get("spent"), dict):
        return
    lv = int(entry.get("lv", 1) or 1)
    star = int(entry.get("star", 1) or 1)
    stage = int(entry.get("stage", 0) or 0)
    lv_steps = max(0, lv - 1)
    stage_steps = max(0, (star - 1) * 10 + stage)
    if lv_steps <= 0 and stage_steps <= 0:
        return
    refund_lingshi = 500 * lv_steps + 2000 * stage_steps
    if refund_lingshi > 0:
        entry["spent"] = {str(_FORMATION_LINGSHI_CID): refund_lingshi}


def _consume_formation_cost(
    state: dict[str, Any],
    item_cid: int,
    item_cost: int,
    lingshi_fallback: int,
    entry: dict[str, Any] | None = None,
) -> bool:
    if item_cost > 0 and player_state.consume_item(state, cid=item_cid, count=item_cost):
        if entry is not None:
            spent = entry.setdefault("spent", {})
            spent[str(item_cid)] = int(spent.get(str(item_cid), 0) or 0) + int(item_cost)
        return True
    if lingshi_fallback > 0 and player_state.modify_currency(state, _FORMATION_LINGSHI_CID, -lingshi_fallback):
        if entry is not None:
            spent = entry.setdefault("spent", {})
            spent[str(_FORMATION_LINGSHI_CID)] = int(spent.get(str(_FORMATION_LINGSHI_CID), 0) or 0) + int(lingshi_fallback)
        return True
    return item_cost <= 0 and lingshi_fallback <= 0


def _handle_20101_formation_operate(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20101, body) if body else {}
    op_type = int(req.get("type", 0) or 0)
    fid = int(req.get("id", 0) or 0)
    num = max(1, int(req.get("num", 1) or 1))
    req_add = str(req.get("add", "") or "")
    meta: dict[str, Any] = {"ok": True, "entry": None, "query_only": False}

    def _mutate(state: dict[str, Any]) -> tuple[bool, Any]:
        f_state = _formation_state(state)
        formations = f_state["formations"]
        if op_type == 0 or fid <= 0:
            meta["query_only"] = True
            meta["infos"] = [_formation_to_proto(f) for f in formations]
            return False, None
        if op_type not in (1, 2, 3, 4):
            meta["ok"] = False
            return False, None

        if op_type == 1:
            # Activation fee is NOT refundable on break (break keeps activation=1), so omit entry ledger.
            entry = _find_or_create_formation(formations, fid)
            cfg_row = _formation_cfg_entry(fid)
            if cfg_row is not None and int(entry.get("activation", 0) or 0) == 0:
                unlock_lv = int(cfg_row.get("unlock_lv", 0) or 0)
                role_lv = int((state.get("role") or {}).get("level", 1) or 1)
                if role_lv < unlock_lv:
                    meta["ok"] = False
                    return False, None
            if not _consume_formation_cost(state, _FORMATION_ORB_CID, 5, 1000):
                meta["ok"] = False
                return False, None
            entry["activation"] = 1
            entry["lv"] = max(1, min(_FORMATION_MAX_LV, int(entry.get("lv", 1) or 1)))
            entry["star"] = max(1, min(_FORMATION_MAX_STAR, int(entry.get("star", 1) or 1)))
        else:
            entry = _find_existing_formation(formations, fid)
            if entry is None or int(entry.get("activation", 0) or 0) != 1:
                meta["ok"] = False
                return False, None
            if op_type == 2:
                cur_lv = int(entry.get("lv", 1) or 1)
                if cur_lv >= _FORMATION_MAX_LV:
                    meta["ok"] = False
                    return False, None
                delta = min(num, _FORMATION_MAX_LV - cur_lv)
                _seed_legacy_formation_spent(entry)
                if not _consume_formation_cost(state, _FORMATION_ORB_CID, 2 * delta, 500 * delta, entry=entry):
                    meta["ok"] = False
                    return False, None
                entry["activation"] = 1
                entry["lv"] = cur_lv + delta
            elif op_type == 3:
                _ = req_add
                cur_star = int(entry.get("star", 1) or 1)
                cur_stage = int(entry.get("stage", 0) or 0)
                if cur_star >= _FORMATION_MAX_STAR and cur_stage >= _FORMATION_MAX_STAGE:
                    meta["ok"] = False
                    return False, None
                _seed_legacy_formation_spent(entry)
                if not _consume_formation_cost(state, _FORMATION_RUNE_CID, 5, 2000, entry=entry):
                    meta["ok"] = False
                    return False, None
                entry["activation"] = 1
                if cur_stage < _FORMATION_MAX_STAGE:
                    entry["stage"] = cur_stage + 1
                else:
                    entry["stage"] = 0
                    new_star = cur_star + 1
                    entry["star"] = new_star
                    entry["id"] = _advance_formation_id_star(int(entry.get("id", fid) or fid), new_star)
            else:
                cur_stage = int(entry.get("stage", 0) or 0)
                if cur_stage >= _FORMATION_MAX_STAGE:
                    meta["ok"] = False
                    return False, None
                delta = min(num, _FORMATION_MAX_STAGE - cur_stage)
                _seed_legacy_formation_spent(entry)
                if not _consume_formation_cost(state, _FORMATION_RUNE_CID, 2 * delta, 1000 * delta, entry=entry):
                    meta["ok"] = False
                    return False, None
                entry["activation"] = 1
                entry["stage"] = cur_stage + delta

        cfg_row = _formation_cfg_entry(int(entry.get("id", fid) or fid))
        camp_slots = len([c for c in ((cfg_row or {}).get("camp") or []) if int(c or 0) > 0])
        combat_gain = max(1500, camp_slots * 300) if camp_slots else 1500
        state.setdefault("role", {})["combat"] = int(state.get("role", {}).get("combat", 0) or 0) + combat_gain
        _recompute_all_with_talents(state)
        meta["entry"] = _formation_to_proto(entry)
        return True, meta["entry"]

    state, _ = _with_locked_state(sess.uid, _mutate)
    if meta["query_only"]:
        return [("SEND", 40101, proto_schema.encode_by_id(40101, {"infos": meta["infos"]}))]
    if not meta["ok"]:
        return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 20101, "success": 0}))]
    return [
        *handlers.push_full_sync(state, kind="PUSH"),
        ("SEND", 40101, proto_schema.encode_by_id(40101, {"infos": [meta["entry"]]})),
    ]


def _handle_20102_formation_team(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20102, body) if body else {}
    req_team = str(req.get("team", "") or "").strip()
    team_type = int(req.get("type", 1) or 1)
    change_team = str(req.get("change_team", "") or "").strip()
    _ = change_team
    meta: dict[str, Any] = {"team_str": "1#0#0#0#0", "suc": 1}

    def _mutate(state: dict[str, Any]) -> tuple[bool, Any]:
        if team_type <= 0:
            meta["suc"] = 0
            meta["team_str"] = "0#0#0#0#0"
            return False, False
        f_state = _formation_state(state)
        teams = f_state["teams"]
        dirty = False
        if req_team:
            head_id = req_team.split("#", 1)[0]
            if not head_id.isdigit():
                meta["suc"] = 0
                meta["team_str"] = str(teams.get(str(team_type), "0#0#0#0#0") or "0#0#0#0#0")
                return False, False
            hid = int(head_id)
            if hid > 0:
                matched = any(
                    int(f.get("id", 0) or 0) == hid or (hid >= 1000000 and str(f.get("id", "")).startswith(str(hid)[:6]))
                    for f in f_state["formations"]
                )
                if not matched:
                    meta["suc"] = 0
                    meta["team_str"] = str(teams.get(str(team_type), "0#0#0#0#0") or "0#0#0#0#0")
                    return False, False
            teams[str(team_type)] = req_team
            for f in f_state["formations"]:
                f["is_team"] = 1 if (hid > 0 and int(f.get("id", 0) or 0) == hid) else 0
            meta["team_str"] = req_team
            _recompute_all_with_talents(state)
            dirty = True
        else:
            raw = str(teams.get(str(team_type), "") or "")
            if raw and "#" not in raw:
                meta["team_str"] = f"{raw}#0#0#0#0"
            elif raw:
                meta["team_str"] = raw
            elif team_type == 1:
                first_id = str(f_state["formations"][0]["id"]) if f_state["formations"] else "0"
                meta["team_str"] = f"{first_id}#0#0#0#0"
            else:
                meta["team_str"] = "0#0#0#0#0"
        return dirty, dirty

    state, did_update = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if did_update:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 40102, proto_schema.encode_by_id(40102, {"suc": meta["suc"], "team": meta["team_str"], "type": team_type})))
    return packets


def _handle_20103_formation_feijie(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20103, body) if body else {}
    p_uid = str(req.get("uid", "") or "")
    skill = int(req.get("skill", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, bool]:
        if not p_uid or _find_partner(state, p_uid) is None:
            return False, False
        f_state = _formation_state(state)
        feijie = f_state.setdefault("feijie", {})
        feijie[p_uid] = skill
        partner = _find_partner(state, p_uid)
        if partner is not None:
            partner["feijie_skill"] = skill
        _recompute_all_with_talents(state)
        return True, True

    state, did_update = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if did_update:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 40103, proto_schema.encode_by_id(40103, {"suc": 1 if did_update else 0})))
    return packets


def _handle_20104_formation_break(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20104, body) if body else {}
    fid = int(req.get("id", 0) or 0)
    meta: dict[str, Any] = {"entry": None, "awards": []}

    def _mutate(state: dict[str, Any]) -> tuple[bool, bool]:
        f_state = _formation_state(state)
        formations = f_state["formations"]
        if fid > 0:
            entry = _find_existing_formation(formations, fid)
        else:
            entry = formations[0] if formations else None
        if entry is None or int(entry.get("activation", 0) or 0) != 1:
            return False, False
        lv = int(entry.get("lv", 1) or 1)
        star = int(entry.get("star", 1) or 1)
        stage = int(entry.get("stage", 0) or 0)
        if lv <= 1 and star <= 1 and stage <= 0:
            return False, False
        entry["lv"] = 1
        entry["star"] = 1
        entry["stage"] = 0
        cur_id = int(entry.get("id", 1) or 1)
        if cur_id >= 1000000:
            entry["id"] = _advance_formation_id_star(cur_id, 1)
        spent_ledger = entry.pop("spent", None)
        awards: list[tuple[int, int]] = []
        if isinstance(spent_ledger, dict) and spent_ledger:
            for k, v in sorted(spent_ledger.items()):
                if str(k).isdigit() and int(v or 0) > 0:
                    awards.append((int(k), int(v)))
        else:
            lv_steps = max(0, lv - 1)
            stage_steps = max(0, (star - 1) * 10 + stage)
            refund_lingshi = 500 * lv_steps + 2000 * stage_steps
            if refund_lingshi > 0:
                awards.append((_FORMATION_LINGSHI_CID, refund_lingshi))
        handlers.grant_awards(state, awards)
        _recompute_all_with_talents(state)
        meta["entry"] = _formation_to_proto(entry)
        meta["awards"] = awards
        return True, True

    state, ok = _with_locked_state(sess.uid, _mutate)
    if not ok:
        return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 20104, "success": 0}))]
    return [
        *handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"),
        ("SEND", 40101, proto_schema.encode_by_id(40101, {"infos": [meta["entry"]]})),
    ]


def register(handlers_dict: dict[int, Any]) -> None:
    """Register all Partner subsystem handlers into ``handlers_dict``."""
    handlers_dict.update(
        {
            10201: _handle_10201_partner_list,
            10202: _handle_10202_partner_info,
            10203: _handle_10203_partner_training,
            10204: _handle_10204_partner_equip,
            10205: _handle_10205_partner_car,
            10206: _handle_10206_partner_upgrade,
            10207: _handle_10207_fetter_info,
            10208: _handle_10208_fetter_active,
            10209: _handle_10209_partner_equip_up,
            10210: _handle_10210_partner_equip_down,
            10211: _handle_10211_partner_haveall,
            10212: _handle_10212_car_up,
            10213: _handle_10213_car_down,
            10215: _handle_10215_partner_equip_one,
            10216: _handle_10216_partner_up_star,
            10217: _handle_10217_comment_info,
            10218: _handle_10218_comment_like,
            10219: _handle_10219_comment_zan,
            10220: _handle_10220_comment_send,
            10221: _handle_10221_partner_lock,
            10222: _handle_10222_car_recast,
            10223: _handle_10223_partner_skin,
            10224: _handle_10224_partner_skin_change,
            10225: _handle_10225_partner_pj,
            10226: _handle_10226_partner_talent,
            10227: _handle_10227_talent_unlock,
            10228: _handle_10228_talent_change,
            10229: _handle_10229_car_upgrade,
            10230: _handle_10230_car_purging,
            10231: _handle_10231_equip_ins,
            10232: _handle_10232_equip_dem_send,
            10233: _handle_10233_equip_dem_type,
            10234: _handle_10234_equip_dem_get_type,
            10235: _handle_10235_car_xuan_skill,
            10236: _handle_10236_car_player_skills,
            10237: _handle_10237_get_stronger,
            10238: _handle_10238_new_zhen_send,
            10239: _handle_10239_car_appraisal,
            10240: _handle_10240_car_choose_attr,
            10241: _handle_10241_car_fuling,
            10242: _handle_10242_change_skin_show,
            10243: _handle_10243_is_used_info,
            10244: _handle_10244_color_skin_viewed_list,
            10245: _handle_10245_has_view_color_skin_list,
            10246: _handle_10246_new_zhen_info,
            10247: _handle_10247_partner_chuanji_award,
            10248: _handle_10248_partners_award,
            10249: _handle_10249_partner_show_star,
            10250: _handle_10250_partner_skin_haveall,
            10251: _handle_10251_partner_training_jicheng,
            10252: _handle_10252_partner_training_info,
            10253: _handle_10253_partner_skill_check,
            10254: _handle_10254_lianti_tilian,
            10255: _handle_10255_lianti_jc,
            10256: _handle_10256_lianti_trans,
            10257: _handle_10257_partner_upz,
            10258: _handle_10258_partner_up_hunqi,
            10259: _handle_10259_yuanshen_fenjie,
            10260: _handle_10260_temper_info,
            10261: _handle_10261_temper_pos,
            10262: _handle_10262_yn_lock_info,
            10263: _handle_10263_back_genshin,
            10264: _handle_10264_partner_god_up,
            10265: _handle_10265_partner_god_down,
            10266: _handle_10266_partner_change,
            10267: _handle_10267_partner_heaven,
            10268: _handle_10268_partner_show_skin,
            10269: _handle_10269_partner_onekey_star,
            10273: _handle_10273_poten_recast,
            10274: _handle_10274_partner_poten,
            10275: _handle_10275_poten_up,
            10276: _handle_10276_poten_down,
            10277: _handle_10277_poten_lock,
            10278: _handle_10278_poten_up_lv,
            10279: _handle_10279_brood_tujian,
            10280: _handle_10280_brood_tujian_light,
            10281: _handle_10281_brood_tujian_award,
            10282: _handle_10282_poten_onekey,
            10283: _handle_10283_friend_holy,
            10284: _handle_10284_fatality_upstar,
            10285: _handle_10285_fatality_reset,
            10286: _handle_10286_partner_assist_event,
            10287: _handle_10287_partner_team_down,
            10288: _handle_10288_talent_back,
            10289: _handle_10289_car_lock,
            10290: _handle_10290_car_fenjie,
            10291: _handle_10291_blood_fen_jie,
            10292: _handle_10292_partner_return_self,
            19201: _handle_19201_natal_link,
            19202: _handle_19202_natal_unlink,
            19203: _handle_19203_natal_huaxing_info,
            19204: _handle_19204_natal_huaxing_change,
            19205: _handle_19205_natal_jiban_info,
            19206: _handle_19206_natal_jiban_unlock,
            19207: _handle_19207_natal_fetter_red,
            19401: _handle_19401_benm_jinhua_send,
            19402: _handle_19402_benm_jinhua_add,
            19403: _handle_19403_benm_jilevel_send,
            19404: _handle_19404_benm_jilevel_add,
            19405: _handle_19405_benm_talent,
            19406: _handle_19406_benm_talent_choose,
            19407: _handle_19407_benm_jq_send,
            19408: _handle_19408_benm_jh_point_send,
            19409: _handle_19409_benm_st,
            19410: _handle_19410_benm_st_fen,
            20101: _handle_20101_formation_operate,
            20102: _handle_20102_formation_team,
            20103: _handle_20103_formation_feijie,
            20104: _handle_20104_formation_break,
        }
    )
