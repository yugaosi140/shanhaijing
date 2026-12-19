"""Bag, item-use, decomposition, and shop handlers for 山海经 mock server."""

from __future__ import annotations

import json
import math
import os
import random
import re
import sys
import time
from typing import Any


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

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_MOCK_DIR = os.path.dirname(_THIS_DIR)
if _MOCK_DIR not in sys.path:
    sys.path.insert(0, _MOCK_DIR)

import battle_engine
import config_loader
import handlers
import player_state
import proto_schema

_TAG_RE = re.compile(r"<[^>]+>")
_ITEM_QTY_RE = re.compile(r"([^\n×x，,]+?)[×x](\d+)(万)?")
_EQUIP_BOX_NAME_RE = re.compile(r"(绿|蓝|紫|橙|红)色?(\d+)星(套装|装备)礼盒")
_FABAO_BOX_NAME_RE = re.compile(r"(绿|蓝|紫|橙|红)色?法宝礼盒")
_EQUIP_QUALITY_MAP: dict[str, int] = {"绿": 2, "蓝": 3, "紫": 4, "橙": 5, "红": 6}


def _resolve_fabao_box_awards(prop_row: dict[str, Any]) -> list[int]:
    """Return matching car/fabao CIDs from ``equipmentConfig`` for 20206xxxx boxes."""
    name = str(prop_row.get("name", "") or "")
    m = _FABAO_BOX_NAME_RE.search(name)
    if not m:
        return []
    qual = _EQUIP_QUALITY_MAP.get(m.group(1), 4)
    eq_cfg = config_loader.get_table("equipmentConfig")
    pool = [
        int(k)
        for k, row in eq_cfg.items()
        if k.startswith("210") and not k.startswith("210216") and int(row.get("quality", 0) or 0) == qual
    ]
    return pool


def _resolve_equip_box_awards(prop_row: dict[str, Any]) -> tuple[list[int], bool]:
    """Return ``(equip_cids, grant_all)`` for 20221xxxx equip/set boxes, or ``([], False)``."""
    name = str(prop_row.get("name", "") or "")
    m = _EQUIP_BOX_NAME_RE.search(name)
    if not m:
        return [], False
    qual = _EQUIP_QUALITY_MAP.get(m.group(1), 4)
    star = int(m.group(2))
    is_set = m.group(3) == "套装"

    eq_cfg = config_loader.get_table("equipmentConfig")
    by_cat: dict[int, list[int]] = {}
    for k, row in eq_cfg.items():
        if not k.startswith("206") or k.startswith("206999"):
            continue
        if int(row.get("quality", 0) or 0) != qual:
            continue
        eq_star = int(k[-3]) if len(k) >= 3 and k[-3].isdigit() else 1
        if eq_star == star:
            cat = int(row.get("category", 0) or 0)
            by_cat.setdefault(cat, []).append(int(k))

    if not by_cat:
        return [], False
    if is_set:
        return [by_cat[cat][0] for cat in sorted(by_cat.keys()) if by_cat[cat]], True
    all_cids = [cid for cids in by_cat.values() for cid in cids]
    return all_cids, False


def _parse_effect_dec_awards(
    prop_row: dict[str, Any],
    prop_cfg: dict[str, Any],
    self_cid: int = 0,
) -> tuple[list[tuple[int, int]], bool]:
    """Parse box rewards and whether all items are granted (vs 1 random item) from ``effect_dec``."""
    dec = _TAG_RE.sub("", str(prop_row.get("effect_dec", "") or ""))
    if not dec:
        return [], False
    name_to_cid: dict[str, int] = {}
    suffix_to_cid: dict[str, tuple[int, int]] = {}
    totem_cids: list[int] = []
    star_prefix_re = re.compile(r"^(\d+)星")
    for k, r in prop_cfg.items():
        if not isinstance(r, dict):
            continue
        nm = str(r.get("name", "")).strip()
        if not nm:
            continue
        cid_int = int(k)
        if nm not in name_to_cid:
            name_to_cid[nm] = cid_int
        m_star = star_prefix_re.match(nm)
        if m_star:
            star_val = int(m_star.group(1))
            base_nm = nm[m_star.end():].strip()
            prev = suffix_to_cid.get(base_nm)
            if prev is None or star_val > prev[0]:
                suffix_to_cid[base_nm] = (star_val, cid_int)
        if ("图腾" in nm or "图腾" in str(r.get("type_name", ""))) and int(r.get("type", 0) or 0) != 2:
            totem_cids.append(cid_int)

    candidates: list[tuple[int, int]] = []
    for line in dec.splitlines():
        for m in _ITEM_QTY_RE.finditer(line):
            nm = m.group(1).strip()
            for prefix in ("开启后获得：", "开启后可获得：", "开启后可获得以下物品：", "开启后随机获得以下物品之一：", "开启后可以获得以下物品之一：", "包含以下物品："):
                if prefix in nm:
                    nm = nm.split(prefix, 1)[1].strip()
            qty = int(m.group(2)) * (10000 if m.group(3) else 1)
            matched_cid = 0
            if nm in name_to_cid:
                matched_cid = name_to_cid[nm]
            elif nm in suffix_to_cid:
                matched_cid = suffix_to_cid[nm][1]
            if matched_cid > 0 and matched_cid != self_cid:
                candidates.append((matched_cid, qty))
    if not candidates and "图腾碎片" in dec:
        pool_totem = [c for c in totem_cids if c != self_cid and str(c).startswith("205")] or [c for c in totem_cids if c != self_cid] or [201000008, 201000009, 201000010, 201000011, 201000012]
        candidates = [(c, 1) for c in pool_totem[:8]]
    is_random_one = ("之一" in dec) or ("随机" in dec and "随机精魄" not in dec and ("随机获得" in dec or "随机" in dec))
    return candidates, (not is_random_one)


def _bag_item_count(state: dict[str, Any], cid: int) -> int:
    cid_int = _safe_int(cid, 0)
    if str(cid_int).startswith("200"):
        if cid_int == 200000001:
            role = state.get("role") if isinstance(state.get("role"), dict) else {}
            return _safe_int(role.get("exp"), 0)
        currencies = state.get("currencies") if isinstance(state.get("currencies"), dict) else {}
        return _safe_int(currencies.get(str(cid_int)), 0)
    bag = state.get("bag") if isinstance(state.get("bag"), list) else []
    return sum(
        _safe_int(it.get("count"), 0)
        for it in bag
        if isinstance(it, dict) and _safe_int(it.get("cid"), 0) == cid_int
    )


def _grant_award(state: dict[str, Any], cid: int, count: int) -> bool:
    """Grant currency, bag item, or partner into ``state``. Returns True if partner added."""
    cid_int = int(cid)
    qty = max(1, int(count))
    partner_cfg = config_loader.get_table("partnerConfig")
    if str(cid_int) in partner_cfg:
        for _ in range(qty):
            player_state.add_partner(state, cid_int, level=1, star=0)
        return True
    player_state._add_award_to_state(state, cid_int, qty)
    return False


def _random_partner_pool(star: int, camps: set[int] | None = None) -> list[int]:
    partner_cfg = config_loader.get_table("partnerConfig")
    pool: list[int] = []
    for k, row in partner_cfg.items():
        if k.startswith("120000"):
            continue
        if int(row.get("quality", 0)) != int(star):
            continue
        if not row.get("atk_id") or not row.get("skin_id"):
            continue
        if camps and int(row.get("camp", 0)) not in camps:
            continue
        pool.append(int(k))
    return pool


def _camps_for_spirit_cid(cid: int) -> set[int] | None:
    s = str(cid)
    if not s.startswith("205000"):
        return None
    tail = cid % 10
    if 1 <= tail <= 5:
        return {tail}
    if tail == 6:
        return {4, 5}
    return None


def _grant_box_or_award(
    state: dict[str, Any],
    cid: int,
    count: int,
    prop_cfg: dict[str, Any],
    partner_cfg: dict[str, Any],
) -> tuple[list[tuple[int, int]], bool]:
    """Grant ``cid`` (expanding nested non-interactive boxes if applicable)."""
    row = prop_cfg.get(str(cid), {})
    if int(row.get("use_type", 0) or 0) == 4 and str(cid).startswith("20200010"):
        parsed, grant_all = _parse_effect_dec_awards(row, prop_cfg, self_cid=cid)
        if parsed:
            awards: list[tuple[int, int]] = []
            partner_added = False
            chosen = parsed if grant_all else [random.choice(parsed)]
            for aw_cid, aw_qty in chosen:
                if _grant_award(state, aw_cid, aw_qty * count):
                    partner_added = True
                awards.append((aw_cid, aw_qty * count))
            return awards, partner_added
    p_added = _grant_award(state, cid, count)
    return [(cid, count)], p_added


def _apply_single_use(
    state: dict[str, Any],
    cid: int,
    count: int,
    ext: str,
    value: str,
    prop_cfg: dict[str, Any],
    partner_cfg: dict[str, Any],
) -> tuple[bool, list[tuple[int, int]], bool]:
    """Use ``count`` times of item ``cid``. Returns (ok, awards, partner_added)."""
    row = prop_cfg.get(str(cid), {})
    if not row:
        return False, [], False

    use_type = int(row.get("use_type", 0) or 0)
    if use_type not in (11, 12) and int(count) <= 0:
        return False, [], False
    awards: list[tuple[int, int]] = []
    partner_added = False

    # Convert mode triggered via ItemConvertView ext == "3", value == target_cid
    if ext == "3":
        val_str = str(value).strip()
        if not val_str.isdigit() or int(val_str) <= 0:
            return False, [], False
        target_cid = int(val_str)
        qty = int(count)
        if qty <= 0:
            return False, [], False
        convert_map = row.get("convert")
        if not isinstance(convert_map, dict) or not convert_map:
            return False, [], False
        if str(target_cid) not in convert_map:
            return False, [], False
        limit_num = max(1, int(row.get("convert_limit", 1) or 1))
        if qty < limit_num:
            return False, [], False
        rate = max(1, int(convert_map[str(target_cid)] or 1))
        effective_qty = qty - (qty % limit_num)
        out_qty = effective_qty // rate
        if effective_qty <= 0 or out_qty <= 0:
            return False, [], False
        if not player_state.consume_item(state, cid=cid, count=effective_qty):
            return False, [], False
        if _grant_award(state, target_cid, out_qty):
            partner_added = True
        awards.append((target_cid, out_qty))
        return True, awards, partner_added
    # Decompose mode triggered via Use_Item ext == "2"
    if ext == "2":
        qty = max(1, count)
        if not player_state.consume_item(state, cid=cid, count=qty):
            return False, [], False
        stone_amt = max(100, int(row.get("quality", 3)) * 500) * qty
        _grant_award(state, 200000002, stone_amt)
        awards.append((200000002, stone_amt))
        return True, awards, False

    # Fixed partner/item shard synthesis (use_type == 1)
    if use_type == 1:
        synth_need = max(1, int(row.get("synthesis_number", 1) or 1))
        times = max(1, count)
        if not player_state.consume_item(state, cid=cid, count=synth_need * times):
            return False, [], False
        prop_id = row.get("prop_id") or []
        target_cid = int(prop_id[0]) if prop_id else 0
        target_qty = int(prop_id[1]) if len(prop_id) > 1 else 1
        if target_cid > 0:
            if _grant_award(state, target_cid, target_qty * times):
                partner_added = True
            awards.append((target_cid, target_qty * times))
        return True, awards, partner_added

    # Random star/camp spirit or egg (use_type == 2, e.g. 205000300)
    if use_type == 2:
        synth_need = max(1, int(row.get("synthesis_number", 1) or 1))
        times = max(1, count)
        if not player_state.consume_item(state, cid=cid, count=synth_need * times):
            return False, [], False
        star = max(1, int(row.get("quality", 3) or 3))
        camps = _camps_for_spirit_cid(cid)
        pool = _random_partner_pool(star, camps) or _random_partner_pool(star, None)
        if not pool:
            pool = _random_partner_pool(3, None) or [12010203]
        for _ in range(times):
            picked = random.choice(pool)
            player_state.add_partner(state, picked, level=1, star=0)
            awards.append((picked, 1))
            partner_added = True
        return True, awards, partner_added

    # Direct resource box (use_type == 3)
    if use_type == 3:
        times = max(1, count)
        if not player_state.consume_item(state, cid=cid, count=times):
            return False, [], False
        sue = row.get("sue_value") or row.get("sue_value_101") or []
        if len(sue) >= 2:
            aw_cid, aw_qty = int(sue[0]), int(sue[1]) * times
            if _grant_award(state, aw_cid, aw_qty):
                partner_added = True
            awards.append((aw_cid, aw_qty))
        else:
            _grant_award(state, 200000002, 10000 * times)
            awards.append((200000002, 10000 * times))
        return True, awards, partner_added

    # Random/equipment/material/drop box (use_type == 4)
    if use_type == 4:
        times = max(1, count)
        if not player_state.consume_item(state, cid=cid, count=times):
            return False, [], False
        sue = row.get("sue_value") or row.get("sue_value_101") or []
        eq_cids, eq_all = _resolve_equip_box_awards(row)
        if eq_cids:
            for _ in range(times):
                chosen_eqs = eq_cids if eq_all else [random.choice(eq_cids)]
                for eq_cid in chosen_eqs:
                    _grant_award(state, eq_cid, 1)
                    awards.append((eq_cid, 1))
            return True, awards, False
        fb_cids = _resolve_fabao_box_awards(row)
        if fb_cids:
            for _ in range(times):
                picked_fb = random.choice(fb_cids)
                _grant_award(state, picked_fb, 1)
                awards.append((picked_fb, 1))
            return True, awards, False
        if len(sue) >= 2 and (str(int(sue[0])) in prop_cfg or str(int(sue[0])) in partner_cfg):
            aw_cid, aw_qty = int(sue[0]), int(sue[1]) * times
            if _grant_award(state, aw_cid, aw_qty):
                partner_added = True
            awards.append((aw_cid, aw_qty))
            return True, awards, partner_added
        if sue:
            drop_row = (config_loader.get_table("dropConfig") or {}).get(str(int(sue[0])))
            if isinstance(drop_row, dict):
                d_list: list[Any] = []
                d_nums: list[Any] = []
                d_rates: list[Any] = []
                for sfx in ("_101", "", "_102", "_101_5"):
                    cand_list = drop_row.get(f"drop_list{sfx}")
                    if isinstance(cand_list, list) and cand_list:
                        d_list = cand_list
                        d_nums = drop_row.get(f"drop_num{sfx}") or []
                        d_rates = drop_row.get(f"drop_rate{sfx}") or []
                        break
                if d_list:
                    pool_entries: list[tuple[int, int]] = []
                    weights: list[int] = []
                    for idx, raw_cid in enumerate(d_list):
                        aw_cid = int(raw_cid or 0)
                        if aw_cid <= 0:
                            continue
                        aw_qty = max(1, int(d_nums[idx]) if idx < len(d_nums) else 1)
                        wt = max(1, int(d_rates[idx]) if idx < len(d_rates) else 1)
                        pool_entries.append((aw_cid, aw_qty))
                        weights.append(wt)
                    if pool_entries:
                        eff_dec = _TAG_RE.sub("", str(row.get("effect_dec", "") or ""))
                        is_random_one = ("之一" in eff_dec) or ("随机" in eff_dec)
                        for _ in range(times):
                            if is_random_one:
                                picked_drops = [random.choices(pool_entries, weights=weights, k=1)[0]]
                            else:
                                picked_drops = [
                                    pair
                                    for pair, wt in zip(pool_entries, weights)
                                    if wt >= 100000 or random.randint(1, 100000) <= wt
                                ] or [pool_entries[0]]
                            for aw_cid, aw_qty in picked_drops:
                                if _grant_award(state, aw_cid, aw_qty):
                                    partner_added = True
                                awards.append((aw_cid, aw_qty))
                        return True, awards, partner_added
        parsed, grant_all = _parse_effect_dec_awards(row, prop_cfg, self_cid=cid)
        for _ in range(times):
            if parsed:
                chosen = parsed if grant_all else [random.choice(parsed)]
            else:
                chosen = [(200000002, 50000)]
            for aw_cid, aw_qty in chosen:
                if _grant_award(state, aw_cid, aw_qty):
                    partner_added = True
                awards.append((aw_cid, aw_qty))
        return True, awards, partner_added

    # Self-select box (use_type in (11, 12)): count=0-based index, value=quantity
    if use_type in (11, 12):
        val_str = str(value).strip()
        if val_str:
            if not val_str.isdigit() or int(val_str) <= 0:
                return False, [], False
            qty = int(val_str)
        else:
            qty = 1
        sue = row.get("sue_value") or row.get("sue_value_101") or []
        idx = int(count)
        if not sue or idx < 0 or idx >= len(sue):
            return False, [], False
        if not player_state.consume_item(state, cid=cid, count=qty):
            return False, [], False
        target = int(sue[idx])
        sue_num = row.get("sue_num") or []
        unit_qty = int(sue_num[idx]) if idx < len(sue_num) and int(sue_num[idx] or 0) > 0 else 1
        aw_list, partner_added = _grant_box_or_award(state, target, qty * unit_qty, prop_cfg, partner_cfg)
        awards.extend(aw_list)
        return True, awards, partner_added

    def _find_appearance_kind(
        t_cid: int,
        skin_cfg: dict[str, Any],
        head_cfg: dict[str, Any],
        frame_cfg: dict[str, Any],
        title_cfg: dict[str, Any],
    ) -> str:
        t_str = str(t_cid)
        if t_str in skin_cfg:
            return "skin"
        if t_str in head_cfg:
            return "head"
        if t_str in frame_cfg:
            return "frame"
        if t_str in title_cfg:
            return "title"
        return ""

    def _is_appearance_unlocked(kind: str, t_cid: int) -> bool:
        t_str = str(t_cid)
        settings = state.get("settings")
        if kind == "skin":
            skins_map = state.get("partner_skins")
            if isinstance(skins_map, dict):
                if any(
                    t_str in [str(x) for x in lst]
                    for lst in skins_map.values()
                    if isinstance(lst, list)
                ):
                    return True
            if isinstance(settings, dict):
                u_skins = settings.get("unlocked_skins") or []
                if isinstance(u_skins, list) and (t_cid in u_skins or t_str in [str(x) for x in u_skins]):
                    return True
            return False
        if not isinstance(settings, dict):
            return False
        key_map = {
            "head": "unlocked_heads",
            "frame": "unlocked_frames",
            "title": "unlocked_titles",
        }
        lst = settings.get(key_map[kind]) or []
        return t_cid in lst or t_str in [str(x) for x in lst]

    def _grant_appearance_unlock(
        kind: str,
        t_cid: int,
        skin_cfg: dict[str, Any],
    ) -> None:
        t_str = str(t_cid)
        settings = state.get("settings")
        if not isinstance(settings, dict):
            settings = {}
            state["settings"] = settings
        if kind == "skin":
            skins_map = state.get("partner_skins")
            if not isinstance(skins_map, dict):
                skins_map = {}
                state["partner_skins"] = skins_map
            res_id = str((skin_cfg.get(t_str) or {}).get("res_id", "") or "")
            matched_uids = [
                str(p.get("uid", ""))
                for p in state.get("partners", [])
                if res_id and str(p.get("cid", ""))[:6] == res_id[:6]
            ]
            target_keys = matched_uids or ["_unlocked"]
            for tk in target_keys:
                lst = skins_map.get(tk)
                if not isinstance(lst, list):
                    lst = []
                    skins_map[tk] = lst
                if t_str not in [str(x) for x in lst]:
                    lst.append(t_str)
            u_skins = settings.get("unlocked_skins")
            if not isinstance(u_skins, list):
                u_skins = []
                settings["unlocked_skins"] = u_skins
            if t_str not in [str(x) for x in u_skins]:
                u_skins.append(t_str)
        else:
            key_map = {
                "head": "unlocked_heads",
                "frame": "unlocked_frames",
                "title": "unlocked_titles",
            }
            lst = settings.setdefault(key_map[kind], [])
            if t_cid not in lst and t_str not in [str(x) for x in lst]:
                lst.append(t_cid)
        player_state.recompute_all_powers(state, include_talents_poten=True)

    # Skin / avatar / frame / title activation (use_type == 10, e.g. 212000001 -> skin 1010504)
    if use_type == 10:
        sue = row.get("sue_value") or row.get("sue_value_101") or []
        if not sue:
            return False, [], False
        target_cid = int(sue[0] or 0)
        if target_cid <= 0:
            return False, [], False
        skin_cfg = config_loader.get_table("partnerSkinConfig") or {}
        head_cfg = config_loader.get_table("headConfig") or {}
        frame_cfg = config_loader.get_table("headFrameConfig") or {}
        title_cfg = config_loader.get_table("titleConfig") or {}
        kind = _find_appearance_kind(target_cid, skin_cfg, head_cfg, frame_cfg, title_cfg)
        if not kind:
            return False, [], False
        if _is_appearance_unlocked(kind, target_cid):
            return False, [], False
        synth_need = max(1, int(row.get("synthesis_number") or 1))
        if not player_state.consume_item(state, cid=cid, count=synth_need):
            return False, [], False
        _grant_appearance_unlock(kind, target_cid, skin_cfg)
        return True, [], False

    # Condition-linked title / headFrame / head activation cards (e.g. 201920001 -> title 60300001)
    if use_type == 0:
        title_cfg = config_loader.get_table("titleConfig") or {}
        frame_cfg = config_loader.get_table("headFrameConfig") or {}
        head_cfg = config_loader.get_table("headConfig") or {}
        cond_target: tuple[str, int] | None = None
        for cfg_kind, cfg_tbl in (("title", title_cfg), ("frame", frame_cfg), ("head", head_cfg)):
            for k_str, cfg_row in cfg_tbl.items():
                if isinstance(cfg_row, dict) and int(cfg_row.get("condition") or 0) == cid and str(k_str).isdigit():
                    cond_target = (cfg_kind, int(k_str))
                    break
            if cond_target is not None:
                break
        if cond_target is not None:
            c_kind, c_tid = cond_target
            if _is_appearance_unlocked(c_kind, c_tid):
                return False, [], False
            if not player_state.consume_item(state, cid=cid, count=1):
                return False, [], False
            _grant_appearance_unlock(c_kind, c_tid, {})
            return True, [], False

    # Affair / city buff consumables (use_type in (5, 6, 7, 8, 9))
    if use_type in (5, 6, 7, 8, 9):
        times = int(count)
        if not player_state.consume_item(state, cid=cid, count=times):
            return False, [], False
        if use_type == 5:
            aff = state.setdefault("affair", {})
            aff["extra_count"] = int(aff.get("extra_count", 0) or 0) + times
        else:
            buffs = state.setdefault("bag_buffs", {})
            buffs[str(cid)] = int(buffs.get(str(cid), 0) or 0) + times
        return True, awards, False

    # Red-packet / multi-reward box (use_type == 13) or direct egg open (203000001/002/007)
    if use_type == 13:
        times = max(1, count)
        if not player_state.consume_item(state, cid=cid, count=times):
            return False, [], False
        parsed, _ = _parse_effect_dec_awards(row, prop_cfg, self_cid=cid)
        for _ in range(times):
            for aw_cid, aw_qty in (parsed or [(200000003, 100)]):
                if _grant_award(state, aw_cid, aw_qty):
                    partner_added = True
                awards.append((aw_cid, aw_qty))
        return True, awards, partner_added

    if cid in (203000001, 203000002, 203000007):
        times = max(1, count)
        if not player_state.consume_item(state, cid=cid, count=times):
            return False, [], False
        star = 5 if cid == 203000007 else (random.choice((3, 4, 5)) if cid == 203000002 else random.choice((3, 4)))
        pool = _random_partner_pool(star, None) or [12010203]
        for _ in range(times):
            picked = random.choice(pool)
            player_state.add_partner(state, picked, level=1, star=0)
            awards.append((picked, 1))
            partner_added = True
        return True, awards, partner_added

    # Generic consumable fallback
    times = max(1, count)
    if not player_state.consume_item(state, cid=cid, count=times):
        return False, [], False
    sue = row.get("sue_value") or []
    if len(sue) >= 2:
        aw_cid, aw_qty = int(sue[0]), int(sue[1]) * times
        if _grant_award(state, aw_cid, aw_qty):
            partner_added = True
        awards.append((aw_cid, aw_qty))
    return True, awards, partner_added


def _attach_bag_metadata(state: dict[str, Any], items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ins_map = state.get("equip_inscriptions") if isinstance(state.get("equip_inscriptions"), dict) else {}
    car_up = state.get("car_upgrades") if isinstance(state.get("car_upgrades"), dict) else {}
    for it in items:
        if not isinstance(it, dict):
            continue
        uid = str(it.get("uid", ""))
        if uid in ins_map and not it.get("equip_ins"):
            it["equip_ins"] = str(ins_map[uid])
        if uid in car_up and not it.get("desc"):
            it["desc"] = json.dumps(car_up[uid], ensure_ascii=False)
    return items


def _handle_10101_bag_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10101, body) if body else {}
    req_type = _safe_int(req.get("type"), 0)
    state = player_state.load_player(sess.uid)
    raw_bag = state.get("bag") if isinstance(state.get("bag"), list) else []
    norm_items = _attach_bag_metadata(state, handlers._normalize_bag_items_for_proto(raw_bag))
    if req_type > 0:
        norm_items = [it for it in norm_items if _safe_int(it.get("type"), 1) == req_type]
    return [
        (
            "SEND",
            50003,
            proto_schema.encode_by_id(50003, {"items": norm_items, "type": req_type or 1}),
        )
    ]


def _handle_10102_family_bag_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(10102, body) if body else {}
    state = player_state.load_player(sess.uid)
    raw_fb = state.get("family_bag")
    items = [it for it in raw_fb if isinstance(it, dict)] if isinstance(raw_fb, list) else []
    return [("SEND", 50015, proto_schema.encode_by_id(50015, {"items": items}))]


def _handle_10110_bag_item_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10110, body) if body else {}
    item_id = _safe_int(req.get("item_id"), 0)
    state = player_state.load_player(sess.uid)
    val = _bag_item_count(state, item_id)
    raw_bag = [it for it in (state.get("bag") or []) if isinstance(it, dict)] if isinstance(state.get("bag"), list) else []
    ins_map = state.get("equip_inscriptions") if isinstance(state.get("equip_inscriptions"), dict) else {}
    car_up = state.get("car_upgrades") if isinstance(state.get("car_upgrades"), dict) else {}
    matched_ins = [
        {"uid": str(it.get("uid", "")), "equip_ins": str(ins_map[str(it.get("uid", ""))])}
        for it in raw_bag
        if _safe_int(it.get("cid"), 0) == item_id and str(it.get("uid", "")) in ins_map
    ]
    matched_car = [
        {"uid": str(it.get("uid", "")), "upgrade": car_up[str(it.get("uid", ""))]}
        for it in raw_bag
        if _safe_int(it.get("cid"), 0) == item_id and str(it.get("uid", "")) in car_up
    ]
    ext_payload: dict[str, Any] = {}
    if matched_ins:
        ext_payload["equip_inscriptions"] = matched_ins
    if matched_car:
        ext_payload["car_upgrades"] = matched_car
    ext_str = json.dumps(ext_payload, ensure_ascii=False) if ext_payload else ""
    return [
        (
            "SEND",
            30110,
            proto_schema.encode_by_id(
                30110, {"item_id": item_id, "item_val": val, "ext": ext_str}
            ),
        )
    ]


def _handle_11509_use_item(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11509, body) if body else {}
    cid = int(req.get("cid", 0) or 0)
    count = int(req.get("count", 1) or 0)
    ext = str(req.get("ext", "") or "")
    value = str(req.get("value", "") or "")
    cid_list_str = str(req.get("cid_list", "") or "").strip()

    if not cid_list_str and (cid <= 0 or count < 0 or (count == 0 and not value)):
        state = player_state.load_player(sess.uid)
        left_count = _bag_item_count(state, cid) if cid > 0 else 0
        res = proto_schema.encode_by_id(
            31509,
            {"success": 0, "left_count": left_count, "cid": cid},
        )
        return [("SEND", 31509, res)]

    prop_cfg = config_loader.get_table("propConfig")
    partner_cfg = config_loader.get_table("partnerConfig")
    meta: dict[str, Any] = {"ok": False, "awards": [], "partner_added": False}

    def _mutate(state: dict[str, Any]) -> None:
        if cid_list_str:
            any_ok = False
            for part in cid_list_str.split("_"):
                part = part.strip()
                if not part:
                    continue
                if "#" in part:
                    c_s, n_s = part.split("#", 1)
                    if not c_s.strip().isdigit() or not n_s.strip().isdigit():
                        continue
                    sub_cid, sub_cnt = int(c_s), int(n_s)
                else:
                    if not part.isdigit():
                        continue
                    sub_cid, sub_cnt = int(part), 1
                if sub_cid <= 0 or sub_cnt <= 0:
                    continue
                ok, aw, p_add = _apply_single_use(
                    state, sub_cid, sub_cnt, ext, value, prop_cfg, partner_cfg
                )
                if ok:
                    any_ok = True
                    meta["awards"].extend(aw)
                    if p_add:
                        meta["partner_added"] = True
            meta["ok"] = any_ok
            if meta["partner_added"]:
                player_state.sync_partner_haveall(state)
                player_state.recompute_all_powers(state, include_talents_poten=True)
            return

        ok, aw, p_add = _apply_single_use(
            state, cid, count, ext, value, prop_cfg, partner_cfg
        )
        meta["ok"] = ok
        meta["awards"] = aw
        meta["partner_added"] = p_add
        if meta["partner_added"]:
            player_state.sync_partner_haveall(state)
            player_state.recompute_all_powers(state, include_talents_poten=True)

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        _mutate(state)
        if meta["ok"]:
            player_state.save_player(sess.uid, state)
    left_count = _bag_item_count(state, cid) if cid > 0 else 0
    res = proto_schema.encode_by_id(
        31509,
        {"success": 1 if meta["ok"] else 0, "left_count": left_count, "cid": cid},
    )
    if not meta["ok"]:
        return [("SEND", 31509, res)]

    packets: list[tuple[str, int, bytes]] = []
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    else:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 31509, res))
    return packets


def _handle_11514_enough_materials(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11514, body) if body else {}
    cid = int(req.get("cid", 0) or 0)
    state = player_state.load_player(sess.uid)
    if str(cid).startswith("200"):
        return [("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(state)}))]
    return [
        (
            "PUSH",
            50003,
            proto_schema.encode_by_id(
                50003,
                {"items": handlers._normalize_bag_items_for_proto(state.get("bag", [])), "type": 1},
            ),
        )
    ]


def _handle_11525_item_fenjie(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11525, body) if body else {}
    cid = int(req.get("cid", 0) or 0)
    item_num = int(req.get("item_num", 1) if "item_num" in req and req.get("item_num") is not None else 1)
    if cid <= 0 or item_num <= 0 or item_num > 99999:
        return []
    prop_cfg = config_loader.get_table("propConfig")
    meta: dict[str, Any] = {"ok": False, "awards": []}

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        have = sum(
            int(it.get("count", 0) or 0)
            for it in state.get("bag", [])
            if int(it.get("cid", 0) or 0) == cid
            and int(it.get("is_lock", 0) or 0) == 0
            and str(it.get("cuid", "") or "") in ("", "0")
        )
        if have < item_num or not player_state.consume_item(state, cid=cid, count=item_num):
            return []
        row = prop_cfg.get(str(cid), {})
        qual = max(1, int(row.get("quality", 3) or 3))
        stone_amt = qual * 1000 * item_num
        _grant_award(state, 200000002, stone_amt)
        meta["awards"].append((200000002, stone_amt))
        meta["ok"] = True
        player_state.save_player(sess.uid, state)

    return handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH")


def _seconds_until_next_midnight() -> int:
    now = int(time.time())
    lt = time.localtime(now)
    elapsed_today = lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec
    return max(1, 86400 - elapsed_today)


def _seconds_until_next_week() -> int:
    now = int(time.time())
    lt = time.localtime(now)
    return max(1, (6 - lt.tm_wday) * 86400 + _seconds_until_next_midnight())


def _shop_period_keys() -> tuple[str, str, str]:
    import datetime

    today_dt = datetime.date.today()
    iso = today_dt.isocalendar()
    return (
        today_dt.strftime("%Y-%m-%d"),
        f"{iso.year}-W{iso.week:02d}",
        today_dt.strftime("%Y-%m"),
    )


def _ensure_shop_daily_reset(
    state: dict[str, Any],
    shop_cfg: dict[str, Any] | None = None,
    shop_cur: dict[str, Any] | None = None,
) -> bool:
    """Auto-reset daily/weekly/monthly shop purchase limits & refresh counts on date rollover."""
    today, week, month = _shop_period_keys()
    shop_state = state.setdefault("shop", {})
    prev_day = str(shop_state.get("last_reset_day", "") or "")
    prev_week = str(shop_state.get("last_reset_week", "") or "")
    prev_month = str(shop_state.get("last_reset_month", "") or "")
    if prev_day == today and prev_week == week and prev_month == month:
        return False

    if not prev_day:
        shop_state["last_reset_day"] = today
        shop_state["last_reset_week"] = week
        shop_state["last_reset_month"] = month
        return True

    day_changed = prev_day != today
    week_changed = bool(prev_week and prev_week != week)
    month_changed = bool(prev_month and prev_month != month)
    sc_cfg = shop_cfg if shop_cfg is not None else (config_loader.get_table("shopConfig") or {})
    sc_cur = (
        shop_cur
        if shop_cur is not None
        else ((config_loader.get_table("shopCurrencyConfig") or {}).get("shop", {}) or {})
    )

    refresh_map = shop_state.setdefault("refresh_count", {})
    for sid in list(refresh_map.keys()):
        meta = sc_cur.get(str(sid)) or {}
        rtype = int(meta.get("reset_type", 1) or 0)
        if day_changed and (rtype in (0, 1, 7) or str(sid) in ("9001", "9002")):
            refresh_map.pop(sid, None)
        elif week_changed and rtype == 2:
            refresh_map.pop(sid, None)
        elif month_changed and rtype in (3, 5):
            refresh_map.pop(sid, None)

    bought_map = shop_state.setdefault("bought", {})
    for eid in list(bought_map.keys()):
        row = sc_cfg.get(str(eid)) or _FALLBACK_SHOP_ENTRIES.get(str(eid))
        if not isinstance(row, dict):
            continue
        ltype = int(row.get("limit_type", 0) or 0)
        sid = str(row.get("shop_id", ""))
        meta = sc_cur.get(sid) or {}
        default_rtype = 1 if sid in ("8002", "9006") else 0
        rtype = int(meta.get("reset_type", default_rtype) or default_rtype)
        if day_changed and (ltype == 1 or (ltype == 0 and rtype in (1, 7))):
            bought_map.pop(eid, None)
        elif week_changed and (ltype == 2 or (ltype == 0 and rtype == 2)):
            bought_map.pop(eid, None)
        elif month_changed and (ltype in (3, 5) or (ltype == 0 and rtype in (3, 5))):
            bought_map.pop(eid, None)

    shop_state["last_reset_day"] = today
    shop_state["last_reset_week"] = week
    shop_state["last_reset_month"] = month
    return True


def _role_vip_level(state: dict[str, Any]) -> int:
    role = state.get("role") or {}
    raw = role.get("vip_level")
    if raw is None:
        raw = role.get("vip", 0)
    return int(raw or 0)


def _build_shop_data(state: dict[str, Any], shop_id: str) -> dict[str, Any]:
    shop_cfg = config_loader.get_table("shopConfig")
    shop_cur = (config_loader.get_table("shopCurrencyConfig") or {}).get("shop", {})
    _ensure_shop_daily_reset(state, shop_cfg, shop_cur)
    shop_meta = shop_cur.get(str(shop_id)) or {}
    bought_map = (state.get("shop") or {}).get("bought") or {}
    refresh_map = (state.get("shop") or {}).get("refresh_count") or {}
    vip_lv = _role_vip_level(state)

    items: list[dict[str, Any]] = []
    for k, row in shop_cfg.items():
        if not isinstance(row, dict):
            continue
        if str(row.get("shop_id", "")) != str(shop_id):
            continue
        limit = int(row.get("limit", 0) or 0)
        bought = int(bought_map.get(str(k), 0) or 0)
        rem = max(0, limit - bought) if limit > 0 else 99
        vip_lim = int(row.get("vip_limit", 0) or 0)
        items.append({"id": int(k), "num": rem, "isopen": 1 if vip_lv >= vip_lim else 0})

    for k, row in _FALLBACK_SHOP_ENTRIES.items():
        if str(row.get("shop_id", "")) != str(shop_id):
            continue
        if any(int(x.get("id", 0)) == int(k) for x in items):
            continue
        limit = int(row.get("limit", 0) or 0)
        bought = int(bought_map.get(str(k), 0) or 0)
        rem = max(0, limit - bought) if limit > 0 else 99
        vip_lim = int(row.get("vip_limit", 0) or 0)
        items.append({"id": int(k), "num": rem, "isopen": 1 if vip_lv >= vip_lim else 0})

    items.sort(key=lambda x: x["id"])
    if not items and isinstance(shop_meta.get("shop_item"), list):
        for raw_sid in shop_meta["shop_item"]:
            row = shop_cfg.get(str(raw_sid))
            if isinstance(row, dict):
                limit = int(row.get("limit", 0) or 0)
                bought = int(bought_map.get(str(raw_sid), 0) or 0)
                rem = max(0, limit - bought) if limit > 0 else 99
                vip_lim = int(row.get("vip_limit", 0) or 0)
                items.append({"id": int(raw_sid), "num": rem, "isopen": 1 if vip_lv >= vip_lim else 0})
    free_limit = int(shop_meta.get("reset_num_free", 0) or 0)
    used_refresh = int(refresh_map.get(str(shop_id), 0) or 0)
    reset_type = int(shop_meta.get("reset_type", 0) or 0)
    raw_timer = int(shop_meta.get("reset_time", 0) or 0)
    timers = (
        raw_timer
        if raw_timer > 0
        else (
            _seconds_until_next_midnight()
            if reset_type in (1, 7)
            else (_seconds_until_next_week() if reset_type == 2 else 0)
        )
    )
    return {
        "items": items,
        "timers": timers,
        "resetnum": used_refresh,
        "shopid": str(shop_id),
        "freeresetnum": max(0, free_limit - used_refresh),
        "limit_num": int(shop_meta.get("reset_num_limit", 20) or 20),
        "auto_tag": 0,
    }


_SPECIAL_SHOP_IDS: frozenset[str] = frozenset(("8002", "9001", "9002", "9006", "9008", "9010", "9011"))


def _all_shop_ids() -> list[str]:
    shop_cur = (config_loader.get_table("shopCurrencyConfig") or {}).get("shop", {})
    ids: set[str] = set()
    for k, meta in shop_cur.items():
        if not isinstance(meta, dict):
            continue
        sid = str(k)
        if meta.get("label_big") is not None or sid in _SPECIAL_SHOP_IDS:
            ids.add(sid)
    for row in _FALLBACK_SHOP_ENTRIES.values():
        sid = str(row.get("shop_id", "") or "")
        if sid and sid in _SPECIAL_SHOP_IDS:
            ids.add(sid)
    return sorted(ids)


def _handle_11401_shop_data(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11401, body) if body else {}
    req_shop_id = str(req.get("shop_id", "") or "").strip()
    today, week, month = _shop_period_keys()
    state = player_state.load_player(sess.uid)
    sh = state.get("shop") or {}
    prev_day = str(sh.get("last_reset_day", "") or "")
    prev_week = str(sh.get("last_reset_week", "") or "")
    prev_month = str(sh.get("last_reset_month", "") or "")
    if prev_day and (prev_day != today or (prev_week and prev_week != week) or (prev_month and prev_month != month)):
        state = player_state.mutate_player(sess.uid, _ensure_shop_daily_reset)

    if req_shop_id and req_shop_id != "9001":
        shopdatas = [_build_shop_data(state, req_shop_id)]
    else:
        shopdatas = [_build_shop_data(state, sid) for sid in _all_shop_ids()]

    return [
        (
            "SEND",
            31401,
            proto_schema.encode_by_id(
                31401, {"shopdatas": shopdatas, "shop_id": req_shop_id}
            ),
        )
    ]


_FALLBACK_SHOP_ENTRIES: dict[str, dict[str, Any]] = {
    "1010014": {
        "shop_id": 1010,
        "vip_limit": 0,
        "overbalance": 0,
        "show": 101,
        "number": 1,
        "limit_type": 0,
        "label_big": 1,
        "item": 203000002,
        "cost": [200000003, 220],
        "limit": 0,
    },
    "9006001": {
        "shop_id": 9006,
        "vip_limit": 0,
        "overbalance": 0,
        "show": 1,
        "order": 1,
        "number": 10,
        "limit_type": 1,
        "label_big": 1,
        "item": 201000002,
        "cost": [200000003, 100],
        "limit": 2,
    },
    "9006002": {
        "shop_id": 9006,
        "vip_limit": 0,
        "overbalance": 0,
        "show": 2,
        "order": 2,
        "number": 5,
        "limit_type": 1,
        "label_big": 1,
        "item": 205000300,
        "cost": [200000003, 200],
        "limit": 3,
    },
    "9006003": {
        "shop_id": 9006,
        "vip_limit": 0,
        "overbalance": 0,
        "show": 3,
        "order": 3,
        "number": 1,
        "limit_type": 1,
        "label_big": 1,
        "item": 203000002,
        "cost": [200000003, 300],
        "limit": 1,
    },
    "8002001": {
        "shop_id": 8002,
        "vip_limit": 0,
        "overbalance": 0,
        "show": 1,
        "order": 1,
        "number": 10,
        "limit_type": 1,
        "label_big": 1,
        "item": 201000002,
        "cost": [200000003, 100],
        "limit": 2,
    },
    "8002002": {
        "shop_id": 8002,
        "vip_limit": 0,
        "overbalance": 0,
        "show": 2,
        "order": 2,
        "number": 5,
        "limit_type": 1,
        "label_big": 1,
        "item": 205000300,
        "cost": [200000003, 200],
        "limit": 3,
    },
    "8002003": {
        "shop_id": 8002,
        "vip_limit": 0,
        "overbalance": 0,
        "show": 3,
        "order": 3,
        "number": 1,
        "limit_type": 1,
        "label_big": 1,
        "item": 203000002,
        "cost": [200000003, 300],
        "limit": 1,
    },
}


def _execute_shop_buy(
    state: dict[str, Any],
    shop_entry_id: str,
    buy_num: int,
    *,
    expected_shop_id: str = "",
) -> tuple[bool, list[tuple[int, int]], bool, int]:
    shop_cfg = config_loader.get_table("shopConfig")
    row = shop_cfg.get(str(shop_entry_id)) or _FALLBACK_SHOP_ENTRIES.get(str(shop_entry_id))
    if not isinstance(row, dict):
        return False, [], False, 0
    if expected_shop_id and str(row.get("shop_id", "")) != str(expected_shop_id):
        return False, [], False, 0

    qty = int(buy_num)
    if qty <= 0 or qty > 999:
        return False, [], False, 0
    _ensure_shop_daily_reset(state, shop_cfg)
    shop_state = state.setdefault("shop", {})
    bought_map = shop_state.setdefault("bought", {})
    bought = int(bought_map.get(str(shop_entry_id), 0) or 0)
    limit = int(row.get("limit", 0) or 0)
    rem_before = max(0, limit - bought) if limit > 0 else 99
    vip_lim = int(row.get("vip_limit", 0) or 0)
    vip_lv = _role_vip_level(state)
    if vip_lim > 0 and vip_lv < vip_lim:
        return False, [], False, rem_before
    if limit > 0 and bought + qty > limit:
        return False, [], False, rem_before

    cost = row.get("cost") or []
    if len(cost) >= 2:
        cost_cid = int(cost[0])
        cost_amt = int(cost[1]) * qty
        if cost_amt > 0:
            if str(cost_cid).startswith("200"):
                if not player_state.modify_currency(state, cost_cid, -cost_amt):
                    return False, [], False, rem_before
            else:
                if not player_state.consume_item(state, cid=cost_cid, count=cost_amt):
                    return False, [], False, rem_before

    new_bought = bought + qty
    bought_map[str(shop_entry_id)] = new_bought
    rem_after = max(0, limit - new_bought) if limit > 0 else 99
    player_state.ensure_tasks_daily_reset(state)
    dp = state.setdefault("tasks", {}).setdefault("daily_progress", {})
    dp["shop_buy"] = int(dp.get("shop_buy", 0) or 0) + qty
    def _s_int(val: Any, default: int = 0) -> int:
        if val is None or isinstance(val, bool):
            return default
        try:
            return int(val)
        except (TypeError, ValueError):
            return default

    # R18 B0: Link guild shop (guildConfig.active.task["3"], shop_id=1033) purchase to guild active task 3
    gc = config_loader.get_table("guildConfig") or {}
    task3 = (((gc.get("active") or {}).get("task")) or {}).get("3") or {}
    jump_str = str(task3.get("jump", "SHOP_WINDOW#1033") or "SHOP_WINDOW#1033")
    guild_shop_id = jump_str.split("#", 1)[1].strip() if "#" in jump_str else "1033"
    if str(row.get("shop_id", "")) == guild_shop_id:
        guild = state.get("guild")
        if isinstance(guild, dict) and _s_int(guild.get("id", 0), 0) > 0:
            try:
                from handlers import guild_social_handlers as _gsh
                _gsh._ensure_guild_daily_reset(state)
            except Exception:
                pass
            cap = max(1, _s_int(task3.get("num", 2), 2))
            once_exp = max(0, _s_int(task3.get("once_exp", 5), 5))
            at = guild.get("active_tasks")
            if not isinstance(at, dict):
                at = {}
                guild["active_tasks"] = at
            cur_t3 = max(0, _s_int(at.get("3", 0), 0))
            if cur_t3 < cap:
                at["3"] = min(cap, cur_t3 + 1)
                guild["active"] = _s_int(guild.get("active", 0), 0) + once_exp
                guild["active_day"] = _s_int(guild.get("active_day", 0), 0) + once_exp
                guild["active_week"] = _s_int(guild.get("active_week", 0), 0) + once_exp
    item_cid = int(row.get("item", 0) or 0)
    per_unit = max(1, int(row.get("number", 1) or 1))
    total_qty = per_unit * qty
    partner_added = False
    awards: list[tuple[int, int]] = []
    if item_cid > 0:
        partner_added = _grant_award(state, item_cid, total_qty)
        awards.append((item_cid, total_qty))
        if partner_added:
            player_state.sync_partner_haveall(state)
            player_state.recompute_all_powers(state, include_talents_poten=True)
    return True, awards, partner_added, rem_after


def _handle_11402_buyshop(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11402, body) if body else {}
    entry_id = int(req.get("id", 0) or 0)
    num = int(req.get("num", 1) if "num" in req and req.get("num") is not None else 1)
    req_type = int(req.get("type", 0) or 0)
    shop_cfg = config_loader.get_table("shopConfig")
    known_entry = (str(entry_id) in shop_cfg) or (str(entry_id) in _FALLBACK_SHOP_ENTRIES)
    if entry_id <= 0 or num <= 0 or num > 999 or not known_entry:
        res_bad = proto_schema.encode_by_id(
            31402, {"id": entry_id, "num": 0, "success": 0, "type": req_type}
        )
        return [("SEND", 31402, res_bad)]
    meta: dict[str, Any] = {"ok": False, "awards": [], "rem": 0}

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        ok, aw, _, rem_after = _execute_shop_buy(state, str(entry_id), num)
        meta["ok"] = ok
        meta["awards"] = aw
        meta["rem"] = rem_after
        if ok:
            player_state.save_player(sess.uid, state)

    res = proto_schema.encode_by_id(
        31402,
        {
            "id": entry_id,
            "num": meta["rem"],
            "success": 1 if meta["ok"] else 0,
            "type": req_type,
        },
    )
    if not meta["ok"]:
        return [("SEND", 31402, res)]
    packets: list[tuple[str, int, bytes]] = []
    packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.append(("SEND", 31402, res))
    return packets


def _handle_11403_update_shop(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11403, body) if body else {}
    shopid = str(req.get("shopid", "") or "")
    shop_cfg = config_loader.get_table("shopConfig")
    shop_cur = (config_loader.get_table("shopCurrencyConfig") or {}).get("shop", {})
    shop_meta = shop_cur.get(shopid) or {}
    meta: dict[str, Any] = {"ok": True}

    def _mutate(state: dict[str, Any]) -> None:
        _ensure_shop_daily_reset(state, shop_cfg, shop_cur)
        known_shop = bool(
            shopid
            and (
                shopid in shop_cur
                or shopid in _SPECIAL_SHOP_IDS
                or any(
                    isinstance(row, dict) and str(row.get("shop_id", "")) == shopid
                    for row in shop_cfg.values()
                )
            )
        )
        if not known_shop:
            meta["ok"] = False
            return
        shop_state = state.setdefault("shop", {})
        refresh_map = shop_state.setdefault("refresh_count", {})
        bought_map = shop_state.setdefault("bought", {})
        used = int(refresh_map.get(shopid, 0) or 0)
        free_num = int(shop_meta.get("reset_num_free", 0) or 0)
        rcost = shop_meta.get("reset_cost") or []
        has_paid_reset = isinstance(rcost, (list, tuple)) and len(rcost) >= 2 and int(rcost[1] or 0) > 0
        is_refreshable = (
            (shopid in shop_cur and (free_num > 0 or has_paid_reset))
            or shopid in {"9006"}
        )
        if not is_refreshable:
            meta["ok"] = False
            return
        max_lim = int(shop_meta.get("reset_num_limit", 100) or 100)
        if used >= max_lim:
            meta["ok"] = False
            return
        if used >= free_num:
            if has_paid_reset:
                ccid, camt = int(rcost[0]), int(rcost[1])
                if str(ccid).startswith("200"):
                    ok = player_state.modify_currency(state, ccid, -camt)
                else:
                    ok = player_state.consume_item(state, cid=ccid, count=camt)
                if not ok:
                    meta["ok"] = False
                    return
            elif shopid not in {"9006"}:
                meta["ok"] = False
                return
        refresh_map[shopid] = used + 1
        for k, row in shop_cfg.items():
            if isinstance(row, dict) and str(row.get("shop_id", "")) == shopid:
                bought_map.pop(str(k), None)
        for k, row in _FALLBACK_SHOP_ENTRIES.items():
            if str(row.get("shop_id", "")) == shopid:
                bought_map.pop(str(k), None)

    state = player_state.mutate_player(sess.uid, _mutate)
    shop_data = _build_shop_data(state, shopid)
    packets: list[tuple[str, int, bytes]] = []
    if meta["ok"]:
        packets.extend(handlers.push_full_sync(state, kind="PUSH")[:3])
    packets.append(("SEND", 31403, proto_schema.encode_by_id(31403, {"shopdata": shop_data})))
    return packets


def _handle_11404_buyitem_byid(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11404, body) if body else {}
    itemid = int(req.get("itemid", 0) or 0)
    num = int(req.get("num", 1) if "num" in req and req.get("num") is not None else 1)
    shop_cfg = config_loader.get_table("shopConfig")

    target_key = (
        str(itemid)
        if (str(itemid) in shop_cfg or str(itemid) in _FALLBACK_SHOP_ENTRIES)
        else ""
    )
    if not target_key:
        for k, row in shop_cfg.items():
            if isinstance(row, dict) and int(row.get("item", 0) or 0) == itemid:
                target_key = str(k)
                break
    if not target_key:
        for k, row in _FALLBACK_SHOP_ENTRIES.items():
            if int(row.get("item", 0) or 0) == itemid:
                target_key = str(k)
                break

    if not target_key or num <= 0 or num > 999:
        eid_bad = int(target_key) if target_key.isdigit() else itemid
        return [
            (
                "PUSH",
                31402,
                proto_schema.encode_by_id(
                    31402, {"id": eid_bad, "num": 0, "success": 0, "type": 0}
                ),
            )
        ]

    meta: dict[str, Any] = {"ok": False, "awards": [], "rem": 0}

    def _mutate(state: dict[str, Any]) -> None:
        if not target_key:
            return
        ok, aw, _, rem_after = _execute_shop_buy(state, target_key, num)
        meta["ok"] = ok
        meta["awards"] = aw
        meta["rem"] = rem_after

    state = player_state.mutate_player(sess.uid, _mutate)
    eid = int(target_key) if target_key.isdigit() else itemid
    packets: list[tuple[str, int, bytes]] = []
    if meta["ok"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.append(
        (
            "PUSH",
            31402,
            proto_schema.encode_by_id(
                31402, {"id": eid, "num": meta["rem"], "success": 1 if meta["ok"] else 0, "type": 0}
            ),
        )
    )
    return packets


def _handle_11405_activity_shop_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11405, body) if body else {}
    shop_id = str(req.get("shop_id", "") or "")
    state = player_state.load_player(sess.uid)
    _ensure_shop_daily_reset(state)
    return [
        (
            "SEND",
            31405,
            proto_schema.encode_by_id(
                31405, {"shop_data": _build_shop_data(state, shop_id)}
            ),
        )
    ]


_YUAN_BOX_POOL: list[tuple[int, int, int]] = [
    (200000002, 50000, 30),   # 灵石
    (200000009, 25000, 25),   # 修为丹
    (201000002, 50, 20),      # 进阶石
    (201000007, 10, 10),      # 法宝精华
    (205000500, 10, 8),       # 5星随机精魄
    (203000002, 1, 5),        # 赤金蛋
    (200000003, 88, 2),       # 仙玉
]


_VALID_YUAN_BOX_CIDS: frozenset[str] = frozenset({"201000025"})


def _is_valid_yuan_box_cid(box_id: str) -> bool:
    """Only permit legitimate Yuan/Skin chest CIDs (rejects shards 205*, consumables 203*, materials 201*, currencies 200*)."""
    if not box_id.isdigit():
        return False
    if box_id in _VALID_YUAN_BOX_CIDS:
        return True
    sc_cfg = config_loader.get_table("skinchestConfig") or {}
    for wl_map in sc_cfg.values():
        if isinstance(wl_map, dict) and box_id in wl_map:
            return True
    return False


def _handle_11406_open_yuan_box(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11406, body) if body else {}
    req_type = int(req["type"]) if "type" in req and req.get("type") is not None else 1
    raw_box = str(req.get("box_id", "") or "").strip()
    box_id = raw_box if raw_box else "201000025"
    if req_type not in (1, 2, 3) or not _is_valid_yuan_box_cid(box_id):
        res = proto_schema.encode_by_id(31406, {"box_id": box_id, "awards": []})
        return [("SEND", 31406, res)]
    pulls = 100 if req_type == 3 else (10 if req_type == 2 else 1)

    cids = [x[0] for x in _YUAN_BOX_POOL]
    qtys = [x[1] for x in _YUAN_BOX_POOL]
    weights = [x[2] for x in _YUAN_BOX_POOL]
    meta: dict[str, Any] = {"ok": False, "awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        paid = False
        if player_state.consume_item(state, cid=int(box_id), count=pulls):
            paid = True
        else:
            jade_cost = 8000 if pulls == 100 else (900 if pulls == 10 else 100)
            paid = player_state.modify_currency(state, 200000003, -jade_cost)
        if not paid:
            return
        indices = random.choices(range(len(_YUAN_BOX_POOL)), weights=weights, k=pulls)
        agg: dict[int, int] = {}
        for idx in indices:
            aw_cid, aw_qty = cids[idx], qtys[idx]
            agg[aw_cid] = agg.get(aw_cid, 0) + aw_qty
        for aw_cid, total_qty in agg.items():
            _grant_award(state, aw_cid, total_qty)
            meta["awards"].append((aw_cid, total_qty))
        meta["ok"] = True

    state = player_state.mutate_player(sess.uid, _mutate)
    res_awards = [(str(c), q) for c, q in meta["awards"]]
    res = proto_schema.encode_by_id(31406, {"box_id": box_id, "awards": res_awards})
    if not meta["ok"]:
        return [("SEND", 31406, res)]
    packets: list[tuple[str, int, bytes]] = []
    packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.append(("SEND", 31406, res))
    return packets


def _handle_11407_shop_yijie_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(11407, body) if body else {}
    _ = player_state.load_player(sess.uid)
    shop_cur = (config_loader.get_table("shopCurrencyConfig") or {}).get("shop", {})
    open_list = [
        (str(sid), 1)
        for sid in ("1034", "2001", "3001", "5001", "6001", "7001", "8001", "9002")
        if sid in shop_cur
    ]
    return [
        (
            "SEND",
            31407,
            proto_schema.encode_by_id(31407, {"success": 1, "open_list": open_list}),
        )
    ]


def _handle_11408_shop_auto_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11408, body) if body else {}
    shop_id = str(req.get("shop_id", "") or "")
    req_type = int(req.get("type", 1) or 1)
    req_info = str(req.get("info", "") or "")
    if req_type not in (2, 3):
        state = player_state.load_player(sess.uid)
        auto_map = (state.get("shop") or {}).get("auto_info") or {}
        cur_info = str(auto_map.get(shop_id, "") or "")
        return [
            (
                "SEND",
                31408,
                proto_schema.encode_by_id(
                    31408, {"shop_id": shop_id, "auto_info": cur_info}
                ),
            )
        ]
    meta: dict[str, Any] = {"auto_info": "", "awards": [], "changed": False}

    def _mutate(state: dict[str, Any]) -> None:
        _ensure_shop_daily_reset(state)
        shop_state = state.setdefault("shop", {})
        auto_map = shop_state.setdefault("auto_info", {})
        if req_type == 2:
            shop_cfg = config_loader.get_table("shopConfig")
            cleaned: list[str] = []
            seen: set[str] = set()
            for tok in req_info.split("_"):
                entry_id = tok.strip()
                if not entry_id or entry_id in seen:
                    continue
                row = shop_cfg.get(entry_id) or _FALLBACK_SHOP_ENTRIES.get(entry_id)
                if not isinstance(row, dict):
                    continue
                if shop_id and str(row.get("shop_id", "")) != shop_id:
                    continue
                seen.add(entry_id)
                cleaned.append(entry_id)
            normalized = "_".join(cleaned)
            auto_map[shop_id] = normalized
            meta["auto_info"] = normalized
            meta["changed"] = True
            return
        cur_info = str(auto_map.get(shop_id, "") or "")
        meta["auto_info"] = cur_info
        if req_type == 3 and cur_info:
            for item_id_str in [x.strip() for x in cur_info.split("_") if x.strip()]:
                ok, aw, _, _ = _execute_shop_buy(
                    state, item_id_str, 1, expected_shop_id=shop_id
                )
                if ok:
                    meta["awards"].extend(aw)
                    meta["changed"] = True

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        _mutate(state)
        if meta["changed"]:
            player_state.save_player(sess.uid, state)
    packets: list[tuple[str, int, bytes]] = []
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.append(
        (
            "SEND",
            31408,
            proto_schema.encode_by_id(
                31408, {"shop_id": shop_id, "auto_info": meta["auto_info"]}
            ),
        )
    )
    return packets


def _handle_11524_use_form_item(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11524, body) if body else {}
    cid = int(req.get("cid", 0) or 0)
    raw_count = int(req.get("count", 0) or 0)
    ext = str(req.get("ext", "1") or "1").strip()
    prop_cfg = config_loader.get_table("propConfig")
    partner_cfg = config_loader.get_table("partnerConfig")
    meta: dict[str, Any] = {"ok": False, "awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        if cid <= 0 or raw_count <= 0:
            return
        row = prop_cfg.get(str(cid), {})
        if not row:
            return
        sue = row.get("sue_value") or []
        is_direct_pair = (
            len(sue) >= 2
            and (str(int(sue[0])) in prop_cfg or str(int(sue[0])) in partner_cfg)
            and int(row.get("use_type", 0) or 0) in (3, 4)
        )
        chosen_idx = 0
        if not is_direct_pair and sue:
            if not ext.isdigit():
                return
            chosen_idx = int(ext) - 1
            if chosen_idx < 0 or chosen_idx >= len(sue):
                return
        if not player_state.consume_item(state, cid=cid, count=raw_count):
            return
        partner_added_24 = False
        if is_direct_pair:
            aw_cid, aw_qty = int(sue[0]), int(sue[1]) * raw_count
            if _grant_award(state, aw_cid, aw_qty):
                partner_added_24 = True
            meta["awards"].append((aw_cid, aw_qty))
        elif sue:
            target = int(sue[chosen_idx])
            aw_list, p_add = _grant_box_or_award(state, target, raw_count, prop_cfg, partner_cfg)
            if p_add:
                partner_added_24 = True
            meta["awards"].extend(aw_list)
        else:
            parsed, grant_all = _parse_effect_dec_awards(row, prop_cfg, self_cid=cid)
            chosen = parsed if (parsed and grant_all) else ([parsed[0]] if parsed else [(200000002, 10000)])
            for aw_cid, aw_qty in chosen:
                if _grant_award(state, aw_cid, aw_qty * raw_count):
                    partner_added_24 = True
                meta["awards"].append((aw_cid, aw_qty * raw_count))
        if partner_added_24:
            player_state.sync_partner_haveall(state)
            player_state.recompute_all_powers(state, include_talents_poten=True)
        meta["ok"] = True

    state = player_state.mutate_player(sess.uid, _mutate)
    left_count = _bag_item_count(state, cid) if cid > 0 else 0
    res = proto_schema.encode_by_id(
        31524, {"success": 1 if meta["ok"] else 0, "left_count": left_count}
    )
    if not meta["ok"]:
        return [("SEND", 31524, res)]
    packets: list[tuple[str, int, bytes]] = []
    packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.append(("SEND", 31524, res))
    return packets


def _handle_11559_common_get_gift_bag(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11559, body) if body else {}
    gift_id = int(req.get("id", 0) or 0)
    gp_cfg = config_loader.get_table("GiftPromoteConfig")
    rc_cfg = config_loader.get_table("rechargeConfig")
    lb_types = ((config_loader.get_table("welfareConfig") or {}).get("libao") or {}).get("type") or {}
    meta: dict[str, Any] = {"awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        if gift_id <= 0:
            return
        wf = state.setdefault("welfare", {})
        claimed = wf.setdefault("common_gifts_claimed", [])
        if gift_id in claimed:
            return
        awards_to_grant: list[tuple[int, int]] = []
        row_gp = gp_cfg.get(str(gift_id))
        if isinstance(row_gp, dict) and isinstance(row_gp.get("award"), dict):
            for entry_list in row_gp["award"].values():
                for aw in entry_list or []:
                    if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                        awards_to_grant.append((int(aw[0]), int(aw[1])))
        if not awards_to_grant and str(gift_id) in lb_types:
            for aw in (lb_types[str(gift_id)].get("award") or []):
                if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                    awards_to_grant.append((int(aw[0]), int(aw[1])))
        if not awards_to_grant and gift_id != 999999 and str(gift_id) in rc_cfg:
            rc_row = rc_cfg[str(gift_id)]
            if (
                isinstance(rc_row, dict)
                and int(rc_row.get("money", 1) or 0) == 0
                and str(rc_row.get("name") or "") != "非法充值"
                and str(rc_row.get("goods_type") or "") != "非法充值"
            ):
                for aw in rc_row.get("props") or []:
                    if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                        awards_to_grant.append((int(aw[0]), int(aw[1])))
                if not awards_to_grant and int(rc_row.get("award", 0) or 0) > 0:
                    awards_to_grant.append((200000003, int(rc_row["award"])))
        if not awards_to_grant:
            return
        claimed.append(gift_id)
        for aw_cid, aw_qty in awards_to_grant:
            _grant_award(state, aw_cid, aw_qty)
            meta["awards"].append((aw_cid, aw_qty))

    state = player_state.mutate_player(sess.uid, _mutate)
    if not meta["awards"]:
        return []
    return handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH")


def _split_bag_items(state: dict[str, Any], targets: list[str]) -> list[tuple[int, int]]:
    """Split bag items by uid or ``cid[#count]`` and return granted decomposition materials."""
    prop_cfg = config_loader.get_table("propConfig")
    eq_cfg = config_loader.get_table("equipmentConfig")
    stone_total = 0
    adv_total = 0

    for tok in targets:
        raw = str(tok or "").strip()
        if not raw:
            continue
        if "#" in raw:
            key_str, cnt_str = raw.split("#", 1)
            if cnt_str.strip() and (not cnt_str.strip().isdigit() or int(cnt_str) <= 0):
                continue
            cnt = int(cnt_str) if cnt_str.strip().isdigit() else 1
        else:
            key_str, cnt = raw, 1

        # Match by uid first (never split equipped or locked items)
        any_by_uid = next(
            (it for it in state.get("bag", []) if str(it.get("uid", "")) == key_str),
            None,
        )
        if any_by_uid is not None:
            if (
                str(any_by_uid.get("cuid", "") or "") not in ("", "0")
                or int(any_by_uid.get("is_lock", 0) or 0) != 0
            ):
                continue
            cid = int(any_by_uid.get("cid", 0))
            have = int(any_by_uid.get("count", 1))
            take = min(have, cnt)
            if not player_state.consume_item(state, count=take, item_uid=key_str):
                continue
        elif key_str.isdigit():
            cid = int(key_str)
            take = cnt
            if not player_state.consume_item(state, cid=cid, count=take):
                continue
        else:
            continue

        row = prop_cfg.get(str(cid)) or eq_cfg.get(str(cid)) or {}
        qual = max(1, int(row.get("quality", 3) or 3))
        stone_total += qual * 500 * take
        adv_total += qual * 5 * take

    awards: list[tuple[int, int]] = []
    if stone_total > 0:
        _grant_award(state, 200000002, stone_total)
        awards.append((200000002, stone_total))
    if adv_total > 0:
        _grant_award(state, 201000002, adv_total)
        awards.append((201000002, adv_total))
    return awards


def _handle_11560_fatality_split(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11560, body) if body else {}
    uid_list = [str(u) for u in (req.get("uid_list") or []) if str(u).strip()]
    if not uid_list:
        return []
    meta: dict[str, Any] = {"awards": []}

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        awards = _split_bag_items(state, uid_list)
        if not awards:
            return []
        meta["awards"] = awards
        player_state.save_player(sess.uid, state)

    return handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH")


def _handle_11575_split_item(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11575, body) if body else {}
    cid_list = [str(c) for c in (req.get("cid_list") or []) if str(c).strip()]
    if not cid_list:
        return []
    meta: dict[str, Any] = {"awards": []}

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        awards = _split_bag_items(state, cid_list)
        if not awards:
            return []
        meta["awards"] = awards
        player_state.save_player(sess.uid, state)

    return handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH")


# ---------- Wave 5B: 11513/11515/11523/11557/11558 & 19301~19305 Treasures ----------

def _handle_11513_update_province(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11513, body) if body else {}
    province = int(req.get("province", 0) or 0)
    city = int(req.get("city", 0) or 0)

    def _mutate(state: dict[str, Any]) -> None:
        state.setdefault("welfare", {})["location"] = {"province": province, "city": city}

    player_state.mutate_player(sess.uid, _mutate)
    return []


def _handle_11515_share_item(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11515, body) if body else {}

    def _mutate(state: dict[str, Any]) -> None:
        wf = state.setdefault("welfare", {})
        shares = wf.setdefault("shares", [])
        if isinstance(shares, list):
            shares.append({
                "cid": str(req.get("cid", "")),
                "type": int(req.get("type", 0) or 0),
                "channel": int(req.get("channel", 0) or 0),
                "ts": int(time.time()),
            })
            if len(shares) > 20:
                del shares[:-20]

    player_state.mutate_player(sess.uid, _mutate)
    return []


def _handle_11523_wx_dingyue(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11523, body) if body else {}
    infos = [int(x) for x in (req.get("infos") or [])]

    def _mutate(state: dict[str, Any]) -> None:
        state.setdefault("welfare", {})["wx_dingyue"] = {
            "open_id": str(req.get("open_id", "") or ""),
            "infos": infos,
        }

    player_state.mutate_player(sess.uid, _mutate)
    return []


def _handle_11557_common_wechat_order(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11557, body) if body else {}
    infos = str(req.get("infos", "") or "")
    _ = player_state.load_player(sess.uid)
    order = f"wx_{sess.uid}_{abs(hash(infos)) % 1000000}_{int(time.time())}"
    return [
        (
            "SEND",
            31557,
            proto_schema.encode_by_id(31557, {"order": order, "charge": 6}),
        )
    ]


def _handle_11558_common_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11558, body) if body else {}
    fight_ids_raw = str(req.get("fight_ids", "") or "")
    partner_cfg = config_loader.get_table("partnerConfig") or {}
    enemy_cids = [
        int(tok)
        for tok in fight_ids_raw.replace("#", ",").replace("_", ",").split(",")
        if tok.strip().isdigit() and tok.strip() in partner_cfg
    ]
    if not enemy_cids:
        enemy_cids = [12010205, 12020805, 12030405]

    state = player_state.load_player(sess.uid)
    today_str = time.strftime("%Y-%m-%d")
    wf_pre = state.get("welfare") or {}
    used_today = int(wf_pre.get("common_fight_today", 0) or 0) if str(wf_pre.get("common_fight_date", "")) == today_str else 0
    can_award = used_today < 5
    awards = [(200000003, 50), (200000001, 2000)] if can_award else []
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=enemy_cids[:5],
        fight_type=407,
        battle_id=407000000 + (abs(hash(fight_ids_raw)) % 100000 + 1),
        rname="秘境试炼",
        awards=awards,
        enemy_scale=0.6,
    )
    granted: list[tuple[int, int]] = []
    won = int(fight_dict.get("result", 0)) == 1

    def _mutate(st: dict[str, Any]) -> None:
        battle_engine.record_battle_video(st, fight_dict)
        if not won:
            return
        wf = st.setdefault("welfare", {})
        if str(wf.get("common_fight_date", "")) != today_str:
            wf["common_fight_date"] = today_str
            wf["common_fight_today"] = 0
        cur_cnt = int(wf.get("common_fight_today", 0) or 0)
        if cur_cnt >= 5:
            return
        wf["common_fight_today"] = cur_cnt + 1
        for aw_cid, aw_qty in awards:
            _grant_award(st, aw_cid, aw_qty)
            granted.append((aw_cid, aw_qty))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict))
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1, kind="PUSH"))
    return packets


def _ensure_treasure_ext(state: dict[str, Any]) -> dict[str, Any]:
    tr = state.get("treasure_ext")
    if not isinstance(tr, dict):
        tr = {"lv": 1, "items": [], "news": [], "claimed": [], "point": 0, "times": 0, "broken": {}}
        state["treasure_ext"] = tr
    if not isinstance(tr.get("items"), list):
        tr["items"] = []
    if not isinstance(tr.get("news"), list):
        tr["news"] = []
    if not isinstance(tr.get("claimed"), list):
        tr["claimed"] = []
    if not isinstance(tr.get("broken"), dict):
        tr["broken"] = {}
    tr.setdefault("lv", 1)
    tr.setdefault("point", 0)
    tr.setdefault("times", 0)
    return tr


def _serialize_treasure_items(items: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not isinstance(items, list):
        return out
    for it in items:
        if not isinstance(it, dict):
            continue
        out.append(
            {
                "id": str(it.get("id", "1010101")),
                "cid": str(it.get("cid", it.get("id", "1010101"))),
                "level": _safe_int(it.get("level"), 1) or 1,
                "score": _safe_int(it.get("score"), 100) or 100,
                "activation": _safe_int(it.get("activation"), 1) or 1,
                "special": _safe_int(it.get("special"), 0),
                "power": _safe_int(it.get("power"), 500) or 500,
            }
        )
    return out


def _serialize_treasure_broken(broken: dict[str, Any]) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    if not isinstance(broken, dict):
        return out
    for k, v in sorted(broken.items()):
        key_s = str(k).strip()
        if key_s:
            out.append((key_s, max(0, _safe_int(v, 0))))
    return out


def _treasure_power_sync_packets(state: dict[str, Any]) -> list[tuple[str, int, bytes]]:
    return [
        ("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": state.get("partners", [])})),
        ("PUSH", 50005, handlers.encode_team_packet(state, team_id=1)),
        ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(state)})),
    ]


_TREASURE_MAX_LV = 20
_TREASURE_MAX_SPECIAL = 5
_GREEK_EQUIP_MAX_LV = 20
_GREEK_EQUIP_MAX_STAR = 5
_GODS_TEMPLE_MAX_LV = 30


def _handle_19301_treasure_up(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19301, body) if body else {}
    tid = str(req.get("id", "") or "").strip()
    req_type = _safe_int(req.get("type"), 0)
    raw_up = _safe_int(req["up_num"], 1) if "up_num" in req and req.get("up_num") is not None else 1
    if not tid or tid == "0" or raw_up < 0 or (req_type in (1, 2) and raw_up <= 0):
        state = player_state.load_player(sess.uid)
        tr = _ensure_treasure_ext(state)
        pkts: list[tuple[str, int, bytes]] = [
            ("SEND", 39301, proto_schema.encode_by_id(39301, {"data": _serialize_treasure_items(tr["items"])})),
        ]
        if tr.get("broken"):
            pkts.append(("PUSH", 50018, proto_schema.encode_by_id(50018, {"item": _serialize_treasure_broken(tr["broken"])})))
        return pkts
    up_num = max(1, min(_TREASURE_MAX_LV, raw_up or 1))
    meta: dict[str, Any] = {"changed": False}

    def _mutate(state: dict[str, Any]) -> None:
        tr = _ensure_treasure_ext(state)
        items = tr["items"]
        if tid and tid != "0":
            if not tid.isdigit() or not (1010000 <= int(tid) <= 1099999):
                return
            entry = next((x for x in items if isinstance(x, dict) and str(x.get("id")) == tid), None)
            if entry is None:
                if len(items) >= 20:
                    return
                init_lv = min(_TREASURE_MAX_LV, 1 if req_type == 0 else up_num)
                if not player_state.modify_currency(state, 200000002, -2500 * init_lv):
                    return
                entry = {
                    "id": tid,
                    "cid": tid,
                    "level": init_lv,
                    "score": 100 * init_lv,
                    "activation": 1,
                    "special": 0,
                    "power": 500 * init_lv,
                }
                items.append(entry)
                meta["changed"] = True
            elif req_type == 3:
                cur_special = int(entry.get("special", 0) or 0)
                if cur_special >= _TREASURE_MAX_SPECIAL:
                    return
                if not player_state.modify_currency(state, 200000002, -2500):
                    return
                cur_cid = str(entry.get("cid", tid) or tid)
                if cur_cid.isdigit():
                    entry["cid"] = str(int(cur_cid) + 1)
                entry["activation"] = 1
                entry["special"] = cur_special + 1
                entry["score"] = int(entry.get("score", 100) or 100) + 150
                entry["power"] = int(entry.get("power", 500) or 500) + 500
                meta["changed"] = True
            elif req_type > 0 or "up_num" in req:
                cur_lv = int(entry.get("level", 1) or 1)
                if cur_lv >= _TREASURE_MAX_LV:
                    return
                delta = min(up_num, _TREASURE_MAX_LV - cur_lv)
                if not player_state.modify_currency(state, 200000002, -2500 * delta):
                    return
                entry["activation"] = 1
                entry["level"] = cur_lv + delta
                entry["score"] = int(entry.get("score", 100) or 100) + 100 * delta
                entry["power"] = int(entry["level"]) * 500
                meta["changed"] = True
            tr["lv"] = min(_TREASURE_MAX_LV, max(int(tr.get("lv", 1) or 1), int(entry.get("level", 1) or 1)))
        if meta["changed"]:
            player_state.recompute_all_powers(state, include_talents_poten=True)

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        _mutate(state)
        if meta["changed"]:
            player_state.save_player(sess.uid, state)
    tr = _ensure_treasure_ext(state)
    packets: list[tuple[str, int, bytes]] = []
    if meta["changed"]:
        packets.extend(_treasure_power_sync_packets(state))
    packets.append(
        (
            "SEND",
            39301,
            proto_schema.encode_by_id(39301, {"data": _serialize_treasure_items(tr["items"])}),
        )
    )
    if tr.get("broken"):
        packets.append(
            (
                "PUSH",
                50018,
                proto_schema.encode_by_id(50018, {"item": _serialize_treasure_broken(tr["broken"])}),
            )
        )
    return packets


def _handle_19302_treasure_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19302, body) if body else {}
    raw_type = _safe_int(req.get("type"), 0) if "type" in req and req.get("type") is not None else 0
    if raw_type <= 0:
        state = player_state.load_player(sess.uid)
        tr = _ensure_treasure_ext(state)
        return [
            (
                "PUSH",
                39301,
                proto_schema.encode_by_id(39301, {"data": _serialize_treasure_items(tr["items"])}),
            ),
            (
                "SEND",
                39302,
                proto_schema.encode_by_id(
                    39302,
                    {
                        "type": 0,
                        "result_list": [],
                        "last_time": 86400,
                        "point": int(tr.get("point", 0) or 0),
                        "times": int(tr.get("times", 0) or 0),
                        "is_tq": 0,
                    },
                ),
            ),
        ]

    draw_type = raw_type
    num = max(1, min(10, int(req.get("num", 1) or 1)))
    draw_cost_jade = 100 * num
    meta: dict[str, Any] = {"ok": False, "awards": [], "point": 0, "times": 0, "items": []}

    def _mutate(state: dict[str, Any]) -> None:
        tr = _ensure_treasure_ext(state)
        items = tr["items"]
        if not player_state.modify_currency(state, 200000003, -draw_cost_jade):
            meta["point"] = int(tr.get("point", 0) or 0)
            meta["times"] = int(tr.get("times", 0) or 0)
            meta["items"] = _serialize_treasure_items(items)
            return
        meta["ok"] = True
        tid = f"1010{draw_type}01"
        entry = next((x for x in items if isinstance(x, dict) and str(x.get("id")) == tid), None)
        if entry is None:
            entry = {
                "id": tid,
                "cid": tid,
                "level": 1,
                "score": 100 * num,
                "activation": 1,
                "special": 0,
                "power": 500,
            }
            items.append(entry)
        else:
            cur_lv = int(entry.get("level", 1) or 1)
            entry["level"] = min(_TREASURE_MAX_LV, cur_lv + 1)
            entry["score"] = int(entry.get("score", 100) or 100) + 100 * num
            entry["power"] = int(entry["level"]) * 500
        tr["lv"] = min(
            _TREASURE_MAX_LV,
            max(min(_TREASURE_MAX_LV, int(tr.get("lv", 1) or 1) + 1), int(entry["level"])),
        )
        tr["point"] = int(tr.get("point", 0) or 0) + 10 * num
        tr["times"] = int(tr.get("times", 0) or 0) + num
        role = state.get("role") or {}
        player_name = str(role.get("role_name") or role.get("name") or state.get("name") or "山海少侠").replace("_", "")
        news = tr["news"]
        news.append({"key": player_name, "value": f"{player_name}_九龙玉玺_5"})
        if len(news) > 20:
            del news[:-20]
        awards = [(201000002, 5 * num), (200000002, 1000 * num)]
        for aw_cid, aw_qty in awards:
            _grant_award(state, aw_cid, aw_qty)
        meta["awards"] = awards
        meta["point"] = int(tr["point"])
        meta["times"] = int(tr["times"])
        meta["items"] = _serialize_treasure_items(items)
        player_state.recompute_all_powers(state, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    if not meta["ok"]:
        return [
            (
                "SEND",
                39302,
                proto_schema.encode_by_id(
                    39302,
                    {
                        "type": draw_type,
                        "result_list": [],
                        "last_time": 86400,
                        "point": meta["point"],
                        "times": meta["times"],
                        "is_tq": 0,
                    },
                ),
            )
        ]
    res_list = [(str(cid), qty) for cid, qty in meta["awards"]]
    packets: list[tuple[str, int, bytes]] = []
    packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.extend(_treasure_power_sync_packets(state))
    packets.append(("PUSH", 39301, proto_schema.encode_by_id(39301, {"data": meta["items"]})))
    packets.append(
        (
            "SEND",
            39302,
            proto_schema.encode_by_id(
                39302,
                {
                    "type": draw_type,
                    "result_list": res_list,
                    "last_time": 86400,
                    "point": meta["point"],
                    "times": meta["times"],
                    "is_tq": 0,
                },
            ),
        )
    )
    return packets


def _handle_19303_treasure_news(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(19303, body) if body else {}
    state = player_state.load_player(sess.uid)
    tr = _ensure_treasure_ext(state)
    news_list: list[tuple[str, str]] = []
    for x in tr["news"]:
        if not isinstance(x, dict):
            continue
        k = str(x.get("key", "") or "").replace("_", "") or "山海少侠"
        v = str(x.get("value", "") or "")
        if len(v.split("_")) < 3:
            v = f"{k}_九龙玉玺_5"
        news_list.append((k, v))
    if not news_list:
        news_list = [("msg", "")]
    return [("SEND", 39303, proto_schema.encode_by_id(39303, {"news": news_list}))]


def _handle_19304_treasure_attr(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(19304, body) if body else {}
    state = player_state.load_player(sess.uid)
    tr = _ensure_treasure_ext(state)
    lv = max(1, _safe_int(tr.get("lv"), 1))
    total_score = sum(
        max(0, _safe_int(it.get("score"), 0))
        for it in tr["items"]
        if isinstance(it, dict)
    )
    ratio = round(min(1.0, total_score / float(max(100, lv * 500))), 2)
    return [
        (
            "SEND",
            39304,
            proto_schema.encode_by_id(39304, {"lv": lv, "num": f"{ratio:.2f}"}),
        )
    ]


def _handle_19305_treasure_split(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19305, body) if body else {}
    raw_codes = req.get("code_list")
    codes = {str(c) for c in (raw_codes if isinstance(raw_codes, (list, tuple)) else []) if str(c).strip()}
    if not codes:
        return [("SEND", 39305, proto_schema.encode_by_id(39305, {"success": 0}))]

    pre_state = player_state.load_player(sess.uid)
    pre_tr = _ensure_treasure_ext(pre_state)
    has_match = any(
        isinstance(it, dict) and str(it.get("id", "")) in codes
        for it in pre_tr["items"]
    ) or any(_safe_int(pre_tr["broken"].get(code), 0) > 0 for code in codes)
    if not has_match:
        return [("SEND", 39305, proto_schema.encode_by_id(39305, {"success": 0}))]

    meta: dict[str, Any] = {"awards": [], "removed": 0, "items": [], "broken_delta": []}

    def _mutate(state: dict[str, Any]) -> None:
        tr = _ensure_treasure_ext(state)
        items = tr["items"]
        broken = tr["broken"]
        removed = 0
        kept = []
        for it in items:
            if isinstance(it, dict) and str(it.get("id", "")) in codes:
                removed += 1
            else:
                kept.append(it)
        broken_delta: list[tuple[str, int]] = []
        for code in sorted(codes):
            cnt = max(0, _safe_int(broken.get(code), 0))
            if cnt > 0:
                removed += cnt
                broken.pop(code, None)
                broken_delta.append((code, 0))
        if removed <= 0:
            return
        tr["items"] = kept
        awards = [(200000002, 2000 * removed), (201000002, 5 * removed)]
        for aw_cid, aw_qty in awards:
            _grant_award(state, aw_cid, aw_qty)
        meta["awards"] = awards
        meta["removed"] = removed
        meta["items"] = _serialize_treasure_items(kept)
        meta["broken_delta"] = broken_delta
        player_state.recompute_all_powers(state, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    if meta["removed"] <= 0:
        return [("SEND", 39305, proto_schema.encode_by_id(39305, {"success": 0}))]
    packets: list[tuple[str, int, bytes]] = []
    packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.extend(_treasure_power_sync_packets(state))
    packets.append(("PUSH", 39301, proto_schema.encode_by_id(39301, {"data": meta["items"]})))
    if meta["broken_delta"]:
        packets.append(("PUSH", 50018, proto_schema.encode_by_id(50018, {"item": meta["broken_delta"]})))
    packets.append(("SEND", 39305, proto_schema.encode_by_id(39305, {"success": 1})))
    return packets


# ---------- Wave 6B: 17501~17509, 17601 Greek & 17701~17705 GodsTemple ----------

def _ensure_greek_temple(state: dict[str, Any]) -> dict[str, Any]:
    raw_gt = state.get("greek_temple")
    if not isinstance(raw_gt, dict):
        raw_gt = {
            "greek_type": 1,
            "temple_lv": 1,
            "temple_hp": 100,
            "fire_guesses": [],
            "fire_zans": [],
            "records": [],
        }
        state["greek_temple"] = raw_gt
    gt = raw_gt
    gt.setdefault("greek_type", 1)
    gt.setdefault("temple_lv", 1)
    gt.setdefault("temple_hp", 100)
    gt.setdefault("pvp_rank", 50)
    gt.setdefault("pvp_fight", 5)
    gt.setdefault("pvp_buy", 0)
    if not isinstance(gt.get("pvp_reports"), list):
        gt["pvp_reports"] = []
    if not isinstance(gt.get("operates"), list):
        gt["operates"] = []
    gt.setdefault("temple_chapter", "1")
    gt.setdefault("temple_node", "1")
    if not isinstance(gt.get("temple_records"), list):
        gt["temple_records"] = []
    return gt


def _handle_17501_greek_type(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17501, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    if req_type < 1 or req_type > 10:
        req_type = 1
    state = player_state.load_player(sess.uid)
    raw_gt = state.get("greek_temple") if isinstance(state.get("greek_temple"), dict) else {}
    cur_type = _safe_int(raw_gt.get("greek_type"), 1) or 1
    if cur_type != req_type:
        player_state.mutate_player(sess.uid, lambda st: _ensure_greek_temple(st).__setitem__("greek_type", req_type))
    return [("SEND", 37501, proto_schema.encode_by_id(37501, {"type": req_type}))]


def _handle_17502_greek_open_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17502, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    state = player_state.load_player(sess.uid)
    gt = _ensure_greek_temple(state)
    return [
        (
            "SEND",
            37502,
            proto_schema.encode_by_id(
                37502,
                {
                    "type": req_type or _safe_int(gt.get("greek_type"), 1),
                    "timer": 604800,
                    "first": 1,
                    "state": 1,
                },
            ),
        )
    ]


def _handle_17503_greek_operate(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17503, body) if body else {}
    op_type = _safe_int(req.get("type"), 1) or 1
    op_uid = str(req.get("uid", "") or "").strip()
    raw_num = _safe_int(req.get("num"), 1) if "num" in req and req.get("num") is not None else 1
    if op_type not in (1, 2, 3) or (op_type == 1 and raw_num <= 0):
        return []
    op_num = max(1, min(10, raw_num if raw_num > 0 else 1))
    raw_untie = req.get("untie")
    untie_uids = [str(u).strip() for u in raw_untie if str(u).strip()] if isinstance(raw_untie, list) else []
    if op_type in (1, 2) and not op_uid:
        return []
    if op_type == 3 and not untie_uids:
        return []
    meta: dict[str, Any] = {"awards": [], "bag_changed": False}

    def _mutate(state: dict[str, Any]) -> None:
        raw_bag = state.get("bag")
        bag = raw_bag if isinstance(raw_bag, list) else []

        if op_type in (1, 2):
            target_eq = next(
                (
                    it
                    for it in bag
                    if isinstance(it, dict)
                    and str(it.get("uid", "")) == op_uid
                    and _safe_int(it.get("type"), 0) == 2
                ),
                None,
            )
            if target_eq is None:
                return
            if op_type == 1:
                cur_lv = max(0, _safe_int(target_eq.get("level"), 0))
                if cur_lv >= _GREEK_EQUIP_MAX_LV:
                    return
                delta = min(op_num, _GREEK_EQUIP_MAX_LV - cur_lv)
                if not player_state.modify_currency(state, 200000002, -1000 * delta):
                    return
                target_eq["level"] = cur_lv + delta
                target_eq["star"] = max(0, _safe_int(target_eq.get("star"), 0))
            else:
                cur_star = max(0, _safe_int(target_eq.get("star"), 0))
                if cur_star >= _GREEK_EQUIP_MAX_STAR:
                    return
                if not player_state.modify_currency(state, 200000002, -2000):
                    return
                target_eq["star"] = cur_star + 1
            player_state.recompute_all_powers(state, include_talents_poten=True)
            meta["bag_changed"] = True
            return

        if op_type == 3:
            removed = 0
            for u in untie_uids:
                cur_bag = state.get("bag") if isinstance(state.get("bag"), list) else []
                eq = next(
                    (
                        it
                        for it in list(cur_bag)
                        if isinstance(it, dict)
                        and str(it.get("uid", "")) == u
                        and _safe_int(it.get("type"), 0) == 2
                        and str(it.get("cuid", "") or "") in ("", "0")
                        and _safe_int(it.get("is_lock"), 0) == 0
                    ),
                    None,
                )
                if eq is not None and player_state.consume_item(state, count=1, item_uid=u):
                    removed += 1
            if removed > 0:
                awards = [(200000002, 2000 * removed), (201000002, 10 * removed)]
                for aw_cid, aw_qty in awards:
                    _grant_award(state, aw_cid, aw_qty)
                meta["awards"] = awards
                meta["bag_changed"] = True
                player_state.recompute_all_powers(state, include_talents_poten=True)
            return

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        _mutate(state)
        if meta["bag_changed"]:
            player_state.save_player(sess.uid, state)
    if meta["awards"]:
        return handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH")
    if meta["bag_changed"]:
        return handlers.push_full_sync(state, kind="PUSH")
    return []


def _greek_pvp_open_payload(gt: dict[str, Any]) -> dict[str, Any]:
    raw_fight = gt.get("pvp_fight")
    return {
        "type": 1,
        "time": 604800,
        "my_rank": _safe_int(gt.get("pvp_rank"), 50) or 50,
        "my_fight": max(0, _safe_int(raw_fight, 5) if raw_fight is not None else 5),
        "my_buy": _safe_int(gt.get("pvp_buy"), 0),
        "team": 1,
        "buff": 0,
    }


def _handle_17504_greek_pvp_open(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17504, body) if body else {}
    buy = max(0, min(10, _safe_int(req.get("buy"), 0)))
    if buy <= 0:
        state = player_state.load_player_with_resets(sess.uid, persist=False)
        gt = _ensure_greek_temple(state)
        return [("SEND", 37504, proto_schema.encode_by_id(37504, _greek_pvp_open_payload(gt)))]

    bought = [False]

    def _mutate(state: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(state)
        gt = _ensure_greek_temple(state)
        cur_buy = _safe_int(gt.get("pvp_buy"), 0)
        if cur_buy + buy <= 10 and player_state.modify_currency(state, 200000003, -50 * buy):
            gt["pvp_buy"] = cur_buy + buy
            raw_f = gt.get("pvp_fight")
            gt["pvp_fight"] = max(0, _safe_int(raw_f, 5) if raw_f is not None else 5) + buy
            bought[0] = True

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        _mutate(state)
        if bought[0]:
            player_state.save_player(sess.uid, state)
    gt = _ensure_greek_temple(state)
    pkts: list[tuple[str, int, bytes]] = [
        ("SEND", 37504, proto_schema.encode_by_id(37504, _greek_pvp_open_payload(gt)))
    ]
    if bought[0]:
        pkts.extend(handlers.push_full_sync(state))
    return pkts


def _handle_17505_greek_pvp_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17505, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    stage = _safe_int(req.get("stage"), 1) or 1
    state = player_state.load_player(sess.uid)
    role = state.get("role") if isinstance(state.get("role"), dict) else {}
    pname = str(role.get("role_name") or role.get("name") or "山海少侠").replace("_", "").replace("#", "")
    head = str(role.get("head", "12010101") or "12010101")
    frame = str(role.get("head_frame", "0") or "0")
    combat = max(100000, handlers.get_player_combat(state))
    gt = _ensure_greek_temple(state)
    if req_type == 2:
        # GreekPVPFinalsPanel splits by '#' then '_' across indices [0..8]
        arr = [
            (
                "1",
                f"101_{pname}_{combat}_{head}_{frame}_1_1_1_0"
                f"#102_宙斯战魂_480000_12010101_0_1_2_0_0",
            ),
            (
                "2",
                "103_雅典娜_450000_12020101_0_1_3_1_0"
                "#104_波塞冬_400000_12030101_0_1_4_0_0",
            ),
        ]
    else:
        # GreekPVPDarePanel splits by '_': id_name_rank_visualizeId_isBy_combat
        arr = [
            ("1", f"1_{pname}_{_safe_int(gt.get('pvp_rank'), 50)}_60200001_0_{combat}"),
            ("2", "2_宙斯战魂_1_60200001_0_480000"),
            ("3", "3_雅典娜_2_60200002_0_420000"),
            ("4", "4_波塞冬_3_60200001_0_360000"),
            ("5", "5_哈迪斯_4_60200002_0_320000"),
        ]
    return [
        (
            "SEND",
            37505,
            proto_schema.encode_by_id(
                37505, {"type": req_type, "arr": arr, "stage": stage}
            ),
        )
    ]


def _handle_17506_greek_pvp_reports(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17506, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    state = player_state.load_player(sess.uid)
    gt = _ensure_greek_temple(state)
    raw_reps = gt.get("pvp_reports")
    reps = [r for r in raw_reps if isinstance(r, dict)][-20:] if isinstance(raw_reps, list) else []
    return [
        (
            "SEND",
            37506,
            proto_schema.encode_by_id(
                37506, {"reports": reps, "type": req_type}
            ),
        )
    ]


def _handle_17507_greek_pvp_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17507, body) if body else {}
    target_id = _safe_int(req.get("id"), 1) or 1
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    gt_pre = _ensure_greek_temple(state)
    pre_fight = gt_pre.get("pvp_fight")
    if (_safe_int(pre_fight, 5) if pre_fight is not None else 5) <= 0:
        return [("SEND", 37504, proto_schema.encode_by_id(37504, _greek_pvp_open_payload(gt_pre)))]

    awards = [(200000003, 50), (200000001, 3000)]
    p_pool = _random_partner_pool(5) or [12020812, 12010105, 12011012, 12030112, 12011512]
    rng_gr = random.Random(17507 * 31 + target_id)
    enemy_squad = rng_gr.sample(p_pool, min(5, len(p_pool)))
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=enemy_squad,
        fight_type=460,
        battle_id=460017500 + (target_id % 10000),
        rname="奥林匹斯对决",
        awards=awards,
        enemy_scale=0.65,
    )
    win = _safe_int(fight_dict.get("result"), 0) == 1
    meta: dict[str, Any] = {"fought": False}

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        gt = _ensure_greek_temple(st)
        raw_fight = gt.get("pvp_fight")
        cur_fight = _safe_int(raw_fight, 5) if raw_fight is not None else 5
        if cur_fight <= 0:
            return
        meta["fought"] = True
        gt["pvp_fight"] = cur_fight - 1
        vid = battle_engine.record_battle_video(st, fight_dict)
        if win:
            gt["pvp_rank"] = max(1, (_safe_int(gt.get("pvp_rank"), 50) or 50) - 1)
            for aw_cid, aw_qty in awards:
                _grant_award(st, aw_cid, aw_qty)
            player_state.recompute_all_powers(st, include_talents_poten=True)
        reps = gt["pvp_reports"]
        reps.append(
            {
                "emydata": {
                    "playid": str(target_id),
                    "playlevel": 30,
                    "name": f"神域挑战者{target_id}",
                    "cid": str(enemy_squad[0]),
                    "rank": _safe_int(gt.get("pvp_rank"), 50),
                    "modelid": "60200001",
                    "family": "众神殿",
                    "force": 350000,
                    "is_by": 0,
                },
                "mvid": vid,
                "timer": int(time.time()),
                "lownum": 1,
                "pktype": 1,
                "result": 1 if win else 2,
            }
        )
        if len(reps) > 20:
            del reps[:-20]

    state = player_state.mutate_player(sess.uid, _mutate)
    gt = _ensure_greek_temple(state)
    if not meta["fought"]:
        return [("SEND", 37504, proto_schema.encode_by_id(37504, _greek_pvp_open_payload(gt)))]
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
    ]
    if win:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    packets.append(("SEND", 37504, proto_schema.encode_by_id(37504, _greek_pvp_open_payload(gt))))
    return packets


def _handle_17508_greek_notice(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17508, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    _ = player_state.load_player(sess.uid)
    return [
        (
            "SEND",
            37508,
            proto_schema.encode_by_id(
                37508, {"type": req_type, "day": 1, "infos": "希腊主题活动进行中"}
            ),
        )
    ]


def _handle_17509_greek_annals(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17509, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    _ = player_state.load_player(sess.uid)
    return [
        (
            "SEND",
            37509,
            proto_schema.encode_by_id(37509, {"state": f"{req_type}_1"}),
        )
    ]


def _handle_17601_greek_shanhai_open(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(17601, body) if body else {}
    _ = player_state.load_player(sess.uid)
    return [
        (
            "SEND",
            37601,
            proto_schema.encode_by_id(37601, {"type": 1, "times": 604800}),
        )
    ]


def _handle_17701_gods_temple_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(17701, body) if body else {}
    state = player_state.load_player(sess.uid)
    gt = _ensure_greek_temple(state)
    ch = str(gt.get("temple_chapter", "1") or "1")
    nd = str(gt.get("temple_node", "1") or "1")
    return [
        (
            "SEND",
            37701,
            proto_schema.encode_by_id(
                37701, {"chapter": ch, "node": nd, "curr_info": f"{ch}_{nd}"}
            ),
        )
    ]


def _handle_17702_gods_temple_hp(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17702, body) if body else {}
    team_id = _safe_int(req.get("team_id"), 1) or 1
    state = player_state.load_player(sess.uid)
    raw_partners = state.get("partners") if isinstance(state.get("partners"), list) else []
    team_list = [
        (str(p.get("uid", f"p_{i}") or f"p_{i}"), max(1, _safe_int(p.get("hp"), 100)))
        for i, p in enumerate(raw_partners[:5])
        if isinstance(p, dict)
    ]
    return [
        (
            "SEND",
            37702,
            proto_schema.encode_by_id(
                37702, {"team_id": team_id, "team_list": team_list}
            ),
        )
    ]


def _handle_17703_gods_temple_record(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17703, body) if body else {}
    ch = str(req.get("chapter", "1") or "1")
    nd = str(req.get("node", "1") or "1")
    state = player_state.load_player(sess.uid)
    gt = _ensure_greek_temple(state)
    recs = gt.get("temple_records") if isinstance(gt.get("temple_records"), list) else []
    rec_str = ",".join(str(x) for x in recs) or "1"
    return [
        (
            "SEND",
            37703,
            proto_schema.encode_by_id(
                37703, {"chapter": ch, "node": nd, "record": rec_str}
            ),
        )
    ]


def _handle_17704_gods_temple_play(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17704, body) if body else {}
    ch = str(req.get("chapter", "1") or "1")
    nd = str(req.get("node", "1") or "1")
    pre_state = player_state.load_player(sess.uid)
    pre_gt = _ensure_greek_temple(pre_state)
    if _safe_int(pre_gt.get("temple_lv"), 1) >= _GODS_TEMPLE_MAX_LV:
        return [
            (
                "SEND",
                37704,
                proto_schema.encode_by_id(
                    37704,
                    {"chapter": ch, "node": nd, "props": "", "info": f"{ch}_{nd}"},
                ),
            )
        ]

    awards = [(200000003, 50)]
    meta: dict[str, Any] = {"capped": False}

    def _mutate(state: dict[str, Any]) -> None:
        gt = _ensure_greek_temple(state)
        cur_lv = _safe_int(gt.get("temple_lv"), 1) or 1
        if cur_lv >= _GODS_TEMPLE_MAX_LV:
            gt["temple_lv"] = _GODS_TEMPLE_MAX_LV
            meta["capped"] = True
            return
        gt["temple_chapter"] = ch
        gt["temple_node"] = nd
        gt["temple_lv"] = cur_lv + 1
        _grant_award(state, 200000003, 50)
        player_state.recompute_all_powers(state, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if not meta["capped"]:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
        packets.extend(_treasure_power_sync_packets(state))
    packets.append(
        (
            "SEND",
            37704,
            proto_schema.encode_by_id(
                37704,
                {
                    "chapter": ch,
                    "node": nd,
                    "props": "" if meta["capped"] else "200000003#50",
                    "info": f"{ch}_{nd}",
                },
            ),
        )
    )
    return packets


def _handle_17705_gods_temple_action(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17705, body) if body else {}
    ch = str(req.get("chapter", "1") or "1")
    nd = str(req.get("node", "1") or "1")
    dot = str(req.get("dot", "1") or "1")
    pre_state = player_state.load_player(sess.uid)
    pre_gt = _ensure_greek_temple(pre_state)
    if _safe_int(pre_gt.get("temple_lv"), 1) >= _GODS_TEMPLE_MAX_LV:
        return [
            (
                "SEND",
                37705,
                proto_schema.encode_by_id(
                    37705,
                    {"chapter": ch, "node": nd, "dot": dot, "props": "", "state": 0, "buff": ""},
                ),
            )
        ]

    awards = [(200000002, 1000)]
    meta: dict[str, Any] = {"capped": False}

    def _mutate(state: dict[str, Any]) -> None:
        gt = _ensure_greek_temple(state)
        cur_lv = _safe_int(gt.get("temple_lv"), 1) or 1
        if cur_lv >= _GODS_TEMPLE_MAX_LV:
            gt["temple_lv"] = _GODS_TEMPLE_MAX_LV
            meta["capped"] = True
            return
        gt["temple_chapter"] = ch
        gt["temple_node"] = nd
        gt["temple_lv"] = cur_lv + 1
        gt["temple_hp"] = max(0, _safe_int(gt.get("temple_hp"), 100) - 20)
        recs = gt.get("temple_records")
        if not isinstance(recs, list):
            recs = []
            gt["temple_records"] = recs
        if dot not in recs:
            recs.append(dot)
            if len(recs) > 50:
                del recs[:-50]
        _grant_award(state, 200000002, 1000)
        player_state.recompute_all_powers(state, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if not meta["capped"]:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
        packets.extend(_treasure_power_sync_packets(state))
    packets.append(
        (
            "SEND",
            37705,
            proto_schema.encode_by_id(
                37705,
                {
                    "chapter": ch,
                    "node": nd,
                    "dot": dot,
                    "props": "" if meta["capped"] else "200000002#1000",
                    "state": 0 if meta["capped"] else 1,
                    "buff": "" if meta["capped"] else "1001_5",
                },
            ),
        )
    )
    return packets


def register(handlers_dict: dict[int, Any]) -> None:
    """Register bag, item-use, decomposition, shop, treasure, and greek/temple handlers."""
    handlers_dict[10101] = _handle_10101_bag_info
    handlers_dict[10102] = _handle_10102_family_bag_info
    handlers_dict[10110] = _handle_10110_bag_item_info
    handlers_dict[11509] = _handle_11509_use_item
    handlers_dict[11513] = _handle_11513_update_province
    handlers_dict[11514] = _handle_11514_enough_materials
    handlers_dict[11515] = _handle_11515_share_item
    handlers_dict[11523] = _handle_11523_wx_dingyue
    handlers_dict[11524] = _handle_11524_use_form_item
    handlers_dict[11525] = _handle_11525_item_fenjie
    handlers_dict[11557] = _handle_11557_common_wechat_order
    handlers_dict[11558] = _handle_11558_common_fight
    handlers_dict[11559] = _handle_11559_common_get_gift_bag
    handlers_dict[11560] = _handle_11560_fatality_split
    handlers_dict[11575] = _handle_11575_split_item
    handlers_dict[11401] = _handle_11401_shop_data
    handlers_dict[11402] = _handle_11402_buyshop
    handlers_dict[11403] = _handle_11403_update_shop
    handlers_dict[11404] = _handle_11404_buyitem_byid
    handlers_dict[11405] = _handle_11405_activity_shop_info
    handlers_dict[11406] = _handle_11406_open_yuan_box
    handlers_dict[11407] = _handle_11407_shop_yijie_info
    handlers_dict[11408] = _handle_11408_shop_auto_info
    handlers_dict[17501] = _handle_17501_greek_type
    handlers_dict[17502] = _handle_17502_greek_open_info
    handlers_dict[17503] = _handle_17503_greek_operate
    handlers_dict[17504] = _handle_17504_greek_pvp_open
    handlers_dict[17505] = _handle_17505_greek_pvp_info
    handlers_dict[17506] = _handle_17506_greek_pvp_reports
    handlers_dict[17507] = _handle_17507_greek_pvp_fight
    handlers_dict[17508] = _handle_17508_greek_notice
    handlers_dict[17509] = _handle_17509_greek_annals
    handlers_dict[17601] = _handle_17601_greek_shanhai_open
    handlers_dict[17701] = _handle_17701_gods_temple_info
    handlers_dict[17702] = _handle_17702_gods_temple_hp
    handlers_dict[17703] = _handle_17703_gods_temple_record
    handlers_dict[17704] = _handle_17704_gods_temple_play
    handlers_dict[17705] = _handle_17705_gods_temple_action
    handlers_dict[19301] = _handle_19301_treasure_up
    handlers_dict[19302] = _handle_19302_treasure_get
    handlers_dict[19303] = _handle_19303_treasure_news
    handlers_dict[19304] = _handle_19304_treasure_attr
    handlers_dict[19305] = _handle_19305_treasure_split
