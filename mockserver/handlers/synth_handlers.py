"""Synthesis, rebirth, rollback, swap, and sacrifice handlers (10701..10708) for 山海经 mock server."""

from __future__ import annotations

import os
import re
import sys
import time
from typing import Any, Callable

_HANDLERS_DIR = os.path.dirname(os.path.abspath(__file__))
_MOCK_DIR = os.path.dirname(_HANDLERS_DIR)
if _MOCK_DIR not in sys.path:
    sys.path.insert(0, _MOCK_DIR)

import battle_engine
import config_loader
import handlers
import player_state
import proto_schema


def _find_partner(state: dict[str, Any], p_uid: str) -> dict[str, Any] | None:
    target = str(p_uid or "")
    raw = state.get("partners")
    for partner in (raw if isinstance(raw, list) else []):
        if isinstance(partner, dict) and str(partner.get("uid", "")) == target:
            return partner
    return None


def _dict_ro(container: Any, key: str) -> dict[str, Any]:
    val = container.get(key) if isinstance(container, dict) else None
    return val if isinstance(val, dict) else {}


def _dict_rw(container: dict[str, Any], key: str, default: dict[str, Any] | None = None) -> dict[str, Any]:
    val = container.get(key)
    if not isinstance(val, dict):
        val = dict(default) if default is not None else {}
        container[key] = val
    return val


def _deployed_partner_uids(state: dict[str, Any]) -> set[str]:
    """Return every partner UID currently deployed in any saved formation/team."""
    uids: set[str] = set()
    for t_val in _dict_ro(state, "teams").values():
        if isinstance(t_val, dict):
            form_list = t_val.get("form_list")
            for entry in (form_list if isinstance(form_list, list) else []):
                val = (
                    str(entry.get("value", "") or "")
                    if isinstance(entry, dict)
                    else (str(entry[1]) if isinstance(entry, (list, tuple)) and len(entry) >= 2 else "")
                )
                if val and val != "0":
                    uids.add(val)
    return uids


def _is_partner_protected(state: dict[str, Any], partner: dict[str, Any] | None) -> bool:
    """Return True if partner is missing, locked, or deployed in any formation."""
    if partner is None:
        return True
    p_uid = str(partner.get("uid", "") or "")
    if not p_uid:
        return True
    if int(partner.get("is_lock", partner.get("lock", 0)) or 0) != 0:
        return True
    if int(partner.get("is_team", 0) or 0) != 0:
        return True
    if p_uid in _deployed_partner_uids(state):
        return True
    return False


def _find_bag_item(state: dict[str, Any], item_uid: str) -> dict[str, Any] | None:
    target = str(item_uid or "")
    raw = state.get("bag")
    for item in (raw if isinstance(raw, list) else []):
        if isinstance(item, dict) and str(item.get("uid", "")) == target:
            return item
    return None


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


def _merge_awards(target: dict[int, int], entries: list[list[int]] | tuple[Any, ...] | None) -> None:
    for entry in entries or []:
        if not entry or len(entry) < 2:
            continue
        cid = int(entry[0])
        cnt = int(entry[1])
        if cid > 0 and cnt > 0:
            target[cid] = target.get(cid, 0) + cnt


def _compute_upgrade_return(level: int, star: int) -> dict[int, int]:
    """Sum 100% returned upgrade & breakthrough materials for (level, star)."""
    lvup_cfg = config_loader.get_table("partnerLvUpConfig")
    break_cfg = config_loader.get_table("partnerBreakConfig")
    out: dict[int, int] = {}

    if int(level) > 1:
        lv_row = lvup_cfg.get(str(int(level)))
        if isinstance(lv_row, dict) and isinstance(lv_row.get("return"), list):
            _merge_awards(out, lv_row["return"])
        else:
            for lv in range(1, int(level)):
                row = lvup_cfg.get(str(lv))
                if isinstance(row, dict):
                    _merge_awards(out, row.get("materials_cost"))

    if int(star) > 0:
        b_row = break_cfg.get(str(int(star)))
        if isinstance(b_row, dict) and isinstance(b_row.get("return"), list):
            _merge_awards(out, b_row["return"])
        else:
            for st in range(1, int(star) + 1):
                row = break_cfg.get(str(st))
                if isinstance(row, dict):
                    _merge_awards(out, row.get("materials_cost"))
    return out


def _compute_sacrifice_rewards(partner: dict[str, Any]) -> dict[int, int]:
    """Compute material + point rewards for sacrificing ``partner``."""
    syn_cfg = (config_loader.get_table("syntheticConfig").get("101") or {}).get("resolve") or {}
    qual = int(partner.get("qual", 5))
    rewards = _compute_upgrade_return(int(partner.get("level", 1)), int(partner.get("star", 0)))
    base_resolve = syn_cfg.get(str(qual)) or syn_cfg.get("5") or [[201000002, 2], [200000009, 100]]
    _merge_awards(rewards, base_resolve)
    return rewards


def _compute_rollback_rewards(partner: dict[str, Any]) -> tuple[dict[int, int], int, int]:
    """Return (material_dict, base_5star_cid, extra_5star_copies) for rolling back ``partner``."""
    cid = int(partner.get("cid", 0))
    qual = int(partner.get("qual", 5))
    rewards = _compute_upgrade_return(int(partner.get("level", 1)), int(partner.get("star", 0)))

    partner_cfg = config_loader.get_table("partnerConfig")
    cid_str = str(cid)
    base_cid = cid
    if len(cid_str) == 8 and qual > 5:
        cand = int(cid_str[:-2] + "05")
        if str(cand) in partner_cfg:
            base_cid = cand

    extra_copies = max(0, qual - 5)
    return rewards, base_cid, extra_copies


def _to_kv_str(awards_list: list[tuple[int, int]]) -> list[dict[str, str]]:
    return [{"key": str(cid), "value": str(cnt)} for cid, cnt in awards_list]


def _consume_cost_pair(state: dict[str, Any], cost: list[int] | tuple[int, int] | None) -> bool:
    if not cost or len(cost) < 2:
        return True
    cid, amt = int(cost[0]), int(cost[1])
    if cid <= 0 or amt <= 0:
        return True
    if cid == 200000001 or str(cid).startswith("200"):
        return player_state.modify_currency(state, cid, -amt)
    return player_state.consume_item(state, cid=cid, count=amt)


def _clear_partner_bag_refs(state: dict[str, Any], partner_uid: str) -> None:
    """Clear any dangling bag item ``cuid`` pointing to a removed partner."""
    target = str(partner_uid or "")
    if not target:
        return
    raw_bag = state.get("bag")
    for it in (raw_bag if isinstance(raw_bag, list) else []):
        if isinstance(it, dict) and str(it.get("cuid", "") or "") == target:
            it["cuid"] = ""


def _synth_card(state: dict[str, Any], uid_list: list[str], impress: str) -> dict[str, Any]:
    syn_card = (config_loader.get_table("syntheticConfig").get("101") or {}).get("card") or {}
    partner_cfg = config_loader.get_table("partnerConfig")
    skin_cfg = config_loader.get_table("partnerSkinConfig")

    # Validate provided fodder UIDs BEFORE charging cost or mutating state (empty uid_list rejected)
    if not uid_list or len(set(uid_list)) != len(uid_list):
        return {"ok": False}
    fodder_partners: list[str] = []
    fodder_items: list[str] = []
    for uid in uid_list:
        fp = _find_partner(state, uid)
        if fp is not None:
            if _is_partner_protected(state, fp):
                return {"ok": False}
            fodder_partners.append(uid)
        else:
            fi = _find_bag_item(state, uid)
            if fi is None or int(fi.get("is_lock", 0) or 0) != 0 or str(fi.get("cuid", "") or "") not in ("", "0"):
                return {"ok": False}
            fodder_items.append(uid)

    tier_cfg = syn_card.get(str(impress))
    if not isinstance(tier_cfg, dict):
        if not (str(impress).isdigit() and str(int(impress)) in partner_cfg):
            return {"ok": False}
        tier_cfg = {}
    cost = tier_cfg.get("cost")
    if isinstance(cost, (list, tuple)) and not _consume_cost_pair(state, cost):
        return {"ok": False}

    # Determine target partner cid
    target_cid = 0
    if str(impress).isdigit() and str(int(impress)) in partner_cfg:
        cand_row = partner_cfg[str(int(impress))]
        if str(cand_row.get("skin_id") or "") in skin_cfg:
            target_cid = int(impress)
    if target_cid == 0:
        want_qual = 5 if str(impress) == "4" else (4 if str(impress) == "3" else 5)
        for k, row in partner_cfg.items():
            if (
                not str(k).startswith("120000")
                and int(row.get("quality", 0)) == want_qual
                and int(row.get("show", 0)) > 0
                and str(row.get("skin_id") or "") in skin_cfg
            ):
                target_cid = int(k)
                break
        if target_cid == 0:
            target_cid = 12010205

    # Consume validated fodder partners / bag items
    for uid in fodder_partners:
        player_state.remove_partner(state, uid)
        _clear_partner_bag_refs(state, uid)
    for uid in fodder_items:
        player_state.consume_item(state, item_uid=uid, count=1)

    new_p = player_state.add_partner(state, target_cid, level=1, star=0)
    player_state.sync_partner_haveall(state)
    player_state.recompute_all_powers(state, include_talents_poten=True)
    return {"ok": True, "awards": [(target_cid, 1)], "uid": new_p["uid"], "car_up": 0}


def _synth_equip(state: dict[str, Any], uid_list: list[str]) -> dict[str, Any]:
    eq_cfg = config_loader.get_table("equipmentConfig")
    syn_equip = (config_loader.get_table("syntheticConfig").get("101") or {}).get("equip") or {}
    if len(uid_list) != 3 or len(set(uid_list)) != 3:
        return {"ok": False}

    items = [_find_bag_item(state, u) for u in uid_list]
    if any(it is None for it in items):
        return {"ok": False}

    first = items[0]
    assert first is not None
    if int(first.get("type", 0)) != 2 and not str(first.get("cid", "")).startswith("206"):
        return {"ok": False}
    if str(first.get("cuid", "") or "") not in ("", "0") or int(first.get("is_lock", 0) or 0) != 0:
        return {"ok": False}
    row = eq_cfg.get(str(int(first.get("cid", 0))), {})
    qual = int(row.get("quality", 2))
    star = int(row.get("star", 1))
    cat = int(row.get("category", 1))

    for it in items[1:]:
        assert it is not None
        if int(it.get("type", 0)) != 2 and not str(it.get("cid", "")).startswith("206"):
            return {"ok": False}
        if str(it.get("cuid", "") or "") not in ("", "0") or int(it.get("is_lock", 0) or 0) != 0:
            return {"ok": False}
        r = eq_cfg.get(str(int(it.get("cid", 0))), {})
        if int(r.get("quality", 0)) != qual or int(r.get("star", 0)) != star or int(r.get("category", 0)) != cat:
            return {"ok": False}

    next_pair = (syn_equip.get("syn") or {}).get(f"{qual}_{star}")
    if not next_pair or len(next_pair) < 2:
        return {"ok": False}
    nq, ns = int(next_pair[0]), int(next_pair[1])
    target_cid = int(f"2061{cat}{nq}{ns}00")
    if str(target_cid) not in eq_cfg:
        return {"ok": False}

    cost_key = f"{qual}_{star}{cat}"
    cost_entry = syn_equip.get(cost_key) or syn_equip.get(f"{qual}_{star}")
    cost = cost_entry.get("cost") if isinstance(cost_entry, dict) else None
    if isinstance(cost, (list, tuple)) and not _consume_cost_pair(state, cost):
        return {"ok": False}

    for u in uid_list:
        if not player_state.consume_item(state, item_uid=u, count=1):
            return {"ok": False}

    new_item = player_state.add_item(state, target_cid, count=1, item_type=2)
    times_map = _dict_rw(state, "hecheng_times")
    times_map["2"] = int(times_map.get("2", 0)) + 1
    return {"ok": True, "awards": [(target_cid, 1)], "uid": new_item["uid"], "car_up": 0}


def _synth_mount(state: dict[str, Any], uid_list: list[str]) -> dict[str, Any]:
    eq_cfg = config_loader.get_table("equipmentConfig")
    mount_cfg = (config_loader.get_table("syntheticConfig").get("101") or {}).get("mount") or {}
    if len(uid_list) not in (3, 5) or len(set(uid_list)) != len(uid_list):
        return {"ok": False}

    items = [_find_bag_item(state, u) for u in uid_list]
    if any(it is None for it in items):
        return {"ok": False}

    first = items[0]
    assert first is not None
    if int(first.get("type", 0) or 0) != 3:
        return {"ok": False}
    if str(first.get("cuid", "") or "") not in ("", "0") or int(first.get("is_lock", 0) or 0) != 0:
        return {"ok": False}
    row = eq_cfg.get(str(int(first.get("cid", 0))), {})
    qual = int(row.get("quality", 2))
    for it in items[1:]:
        assert it is not None
        if int(it.get("type", 0) or 0) != 3:
            return {"ok": False}
        if str(it.get("cuid", "") or "") not in ("", "0") or int(it.get("is_lock", 0) or 0) != 0:
            return {"ok": False}
        r = eq_cfg.get(str(int(it.get("cid", 0))), {})
        if int(r.get("quality", 2)) != qual:
            return {"ok": False}
    tier_cfg = mount_cfg.get(str(qual)) or {}
    drop_cid = int(tier_cfg.get("drop", 0) or 0)
    if drop_cid <= 0 or str(drop_cid) not in eq_cfg:
        return {"ok": False}

    cost = tier_cfg.get("cost")
    if isinstance(cost, (list, tuple)) and not _consume_cost_pair(state, cost):
        return {"ok": False}

    for u in uid_list:
        if not player_state.consume_item(state, item_uid=u, count=1):
            return {"ok": False}

    new_car = player_state.add_item(state, drop_cid, count=1, item_type=3)
    return {"ok": True, "awards": [(drop_cid, 1)], "uid": new_car["uid"], "car_up": 1}


def _sacrifice_partners(state: dict[str, Any], uid_list: list[str]) -> dict[str, Any]:
    if not uid_list:
        return {"ok": False}
    total_rewards: dict[int, int] = {}
    targets: list[dict[str, Any]] = []
    seen: set[str] = set()
    for p_uid in uid_list:
        if p_uid in seen:
            continue
        p = _find_partner(state, p_uid)
        if p is None:
            continue
        # Strictly forbid sacrificing locked or deployed partners
        if _is_partner_protected(state, p):
            return {"ok": False}
        seen.add(p_uid)
        targets.append(p)
        for k, v in _compute_sacrifice_rewards(p).items():
            total_rewards[k] = total_rewards.get(k, 0) + v

    if not targets:
        return {"ok": False}
    # Never allow sacrificing every single partner on the account
    partners = [p for p in (state.get("partners") if isinstance(state.get("partners"), list) else []) if isinstance(p, dict)]
    if len(partners) - len(targets) < 1:
        return {"ok": False}

    for p in targets:
        player_state.remove_partner(state, str(p["uid"]))
        _clear_partner_bag_refs(state, str(p["uid"]))

    awards = handlers.grant_awards(state, sorted(total_rewards.items()))
    player_state.sync_partner_haveall(state)
    return {"ok": True, "awards": awards, "uid": "", "car_up": 0}


def _handle_10701_hecheng(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10701, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    uid_list = [str(u) for u in (req.get("uid_list") or []) if str(u)]
    impress = str(req.get("impress", "") or "")

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        if req_type == 1:
            res = _synth_card(state, uid_list, impress)
        elif req_type == 2:
            res = _synth_equip(state, uid_list)
        elif req_type == 3:
            res = _synth_mount(state, uid_list)
        elif req_type == 4:
            res = _sacrifice_partners(state, uid_list)
        else:
            res = {"ok": False}
        return bool(res.get("ok")), res

    state, res = _with_locked_state(sess.uid, _mutate)
    if not res.get("ok"):
        return [
            (
                "SEND",
                30701,
                proto_schema.encode_by_id(30701, {"cid_list": [], "once_card": 0, "uid": "", "car_up": 0}),
            )
        ]

    awards = res.get("awards", [])
    packets: list[tuple[str, int, bytes]] = []
    packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    packets.append(("PUSH", 50005, handlers.encode_team_packet(state, team_id=1)))
    packets.append(
        (
            "SEND",
            30701,
            proto_schema.encode_by_id(
                30701,
                {
                    "cid_list": _to_kv_str(awards),
                    "once_card": 0,
                    "uid": str(res.get("uid", "")),
                    "car_up": int(res.get("car_up", 0)),
                },
            ),
        )
    )
    return packets


def _iter_craftable_equip_groups(
    state: dict[str, Any],
    req_type: int,
    pz_list: int,
    filter_cat: bool,
) -> list[dict[str, Any]]:
    eq_cfg = config_loader.get_table("equipmentConfig")
    syn_equip = (config_loader.get_table("syntheticConfig").get("101") or {}).get("equip") or {}
    syn_rules = syn_equip.get("syn") or {}

    grouped_uids: dict[int, list[str]] = {}
    raw_bag = state.get("bag")
    for it in (raw_bag if isinstance(raw_bag, list) else []):
        if not isinstance(it, dict):
            continue
        if int(it.get("type", 0) or 0) != 2 and not str(it.get("cid", "")).startswith("206"):
            continue
        if str(it.get("cuid", "") or "") not in ("", "0") or int(it.get("is_lock", 0) or 0) != 0:
            continue
        cid = int(it.get("cid", 0) or 0)
        row = eq_cfg.get(str(cid), {})
        if not isinstance(row, dict):
            continue
        cat = int(row.get("category", 1) or 1)
        qual = int(row.get("quality", 2) or 2)
        if filter_cat and pz_list > 0 and cat != pz_list:
            continue
        if req_type == 2 and qual >= 6:
            continue
        cnt = max(1, int(it.get("count", 1) or 1))
        grouped_uids.setdefault(cid, []).extend([str(it.get("uid", ""))] * cnt)

    groups: list[dict[str, Any]] = []
    for cid, uids in sorted(grouped_uids.items()):
        crafts = len(uids) // 3
        if crafts <= 0:
            continue
        row = eq_cfg.get(str(cid), {})
        qual = int(row.get("quality", 2) or 2)
        star = int(row.get("star", 1) or 1)
        cat = int(row.get("category", 1) or 1)
        next_pair = syn_rules.get(f"{qual}_{star}")
        if not next_pair or len(next_pair) < 2:
            continue
        target_cid = int(f"2061{cat}{int(next_pair[0])}{int(next_pair[1])}00")
        if str(target_cid) not in eq_cfg:
            continue
        cost_entry = syn_equip.get(f"{qual}_{star}{cat}") or syn_equip.get(f"{qual}_{star}")
        cost = cost_entry.get("cost") if isinstance(cost_entry, dict) else None
        groups.append(
            {
                "src_cid": cid,
                "target_cid": target_cid,
                "crafts": crafts,
                "uids": uids[: crafts * 3],
                "cost": cost if isinstance(cost, (list, tuple)) and len(cost) >= 2 else None,
            }
        )
    return groups


def _handle_10702_hecheng_times(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10702, body) if body else {}
    req_type = int(req.get("type", 3) or 3)
    pz_list = int(req.get("pz_list", 0) or 0)
    show = int(req.get("show", 0) or 0)

    if show == 1:
        state = player_state.load_player(sess.uid)
        is_global_red_check = req_type == 3 and pz_list == 1
        groups = _iter_craftable_equip_groups(
            state,
            req_type=req_type,
            pz_list=pz_list,
            filter_cat=not is_global_red_check,
        )
        cost_totals: dict[int, int] = {}
        equips_kv: list[dict[str, Any]] = []
        for g in groups:
            display_cid = g["src_cid"] if is_global_red_check else g["target_cid"]
            equips_kv.append({"key": str(display_cid), "value": int(g["crafts"])})
            if g["cost"]:
                ccid, camt = int(g["cost"][0]), int(g["cost"][1]) * int(g["crafts"])
                if ccid > 0 and camt > 0:
                    cost_totals[ccid] = cost_totals.get(ccid, 0) + camt
        uses_kv = [
            {"key": str(k), "value": int(v)}
            for k, v in sorted(cost_totals.items())
        ]
        raw_30702 = proto_schema.encode_by_id(30702, {"uses": uses_kv, "equips": equips_kv}) or b"\xb8>\x00"
        return [("SEND", 30702, raw_30702)]

    meta: dict[str, Any] = {"awards": [], "uses": {}, "synthed": {}}

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        groups = _iter_craftable_equip_groups(
            state,
            req_type=req_type,
            pz_list=pz_list,
            filter_cat=pz_list > 0,
        )
        any_done = False
        times_map = _dict_rw(state, "hecheng_times")
        for g in groups:
            uids = g["uids"]
            for idx in range(0, len(uids), 3):
                batch_uids = uids[idx : idx + 3]
                if len(batch_uids) < 3:
                    break
                if any(
                    (it := _find_bag_item(state, u)) is None
                    or str(it.get("cuid", "") or "") not in ("", "0")
                    or int(it.get("is_lock", 0) or 0) != 0
                    for u in batch_uids
                ):
                    break
                if g["cost"] and not _consume_cost_pair(state, g["cost"]):
                    break
                if g["cost"]:
                    ccid, camt = int(g["cost"][0]), int(g["cost"][1])
                    meta["uses"][ccid] = meta["uses"].get(ccid, 0) + camt
                ok_consume = True
                for u in batch_uids:
                    if not player_state.consume_item(state, item_uid=u, count=1):
                        ok_consume = False
                        break
                if not ok_consume:
                    break
                player_state.add_item(state, g["target_cid"], count=1, item_type=2)
                meta["awards"].append((g["target_cid"], 1))
                meta["synthed"][g["target_cid"]] = meta["synthed"].get(g["target_cid"], 0) + 1
                times_map[str(req_type)] = int(times_map.get(str(req_type), 0)) + 1
                any_done = True
        return any_done, None

    state, _ = _with_locked_state(sess.uid, _mutate)
    equips_kv = [{"key": str(cid), "value": int(cnt)} for cid, cnt in sorted(meta["synthed"].items())]
    uses_kv = [
        {"key": str(k), "value": int(v)}
        for k, v in sorted(meta["uses"].items())
    ]
    packets: list[tuple[str, int, bytes]] = []
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    raw_30702 = proto_schema.encode_by_id(30702, {"uses": uses_kv, "equips": equips_kv}) or b"\xb8>\x00"
    packets.append(("SEND", 30702, raw_30702))
    return packets


def _handle_10703_hecheng_select(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10703, body) if body else {}
    req_type = int(req.get("type", 3) or 3)
    p_uid = str(req.get("id", ""))
    syn_cfg = config_loader.get_table("syntheticConfig").get("101") or {}

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[tuple[int, int]]]:
        partner = _find_partner(state, p_uid)
        if partner is None or _is_partner_protected(state, partner):
            return False, []

        qual = int(partner.get("qual", 5))
        if req_type == 3:
            # 重生 (Rebirth): reset level -> 1, star -> 0 and refund upgrade/breakthrough materials
            cur_lv = int(partner.get("level", 1))
            cur_star = int(partner.get("star", 0))
            if cur_lv <= 1 and cur_star <= 0:
                return False, []
            rebirth_tbl = syn_cfg.get("rebirth") or {}
            cost = rebirth_tbl.get(str(qual))
            if isinstance(cost, (list, tuple)) and not _consume_cost_pair(state, cost):
                return False, []

            rewards = _compute_upgrade_return(cur_lv, cur_star)
            partner["level"] = 1
            partner["star"] = 0
            awards = handlers.grant_awards(state, sorted(rewards.items()))
            player_state.recompute_all_powers(state, include_talents_poten=True)
            return True, awards

        if req_type == 4:
            # 回退 (Rollback): only qual >= 6 partners can be rolled back to 5-star base
            if qual <= 5:
                return False, []
            cid = int(partner.get("cid", 0))
            rollback_tbl = syn_cfg.get("rollback") or {}
            conv_special = syn_cfg.get("conversion_special") or {}
            cost = rollback_tbl.get(str(qual)) or (conv_special.get(str(cid)) or {}).get("rollback")
            if isinstance(cost, (list, tuple)) and not _consume_cost_pair(state, cost):
                return False, []

            rewards, base_cid, extra_copies = _compute_rollback_rewards(partner)
            partner["cid"] = base_cid
            partner_cfg = config_loader.get_table("partnerConfig")
            if str(base_cid) in partner_cfg:
                partner["qual"] = int(partner_cfg[str(base_cid)].get("quality", 5))
                if partner_cfg[str(base_cid)].get("skin_id") is not None:
                    partner["carry"] = str(partner_cfg[str(base_cid)]["skin_id"])
            partner["level"] = 1
            partner["star"] = 0

            awards = handlers.grant_awards(state, sorted(rewards.items()))
            for _ in range(extra_copies):
                player_state.add_partner(state, base_cid, level=1, star=0)
            if extra_copies > 0:
                awards.append((base_cid, extra_copies))

            player_state.sync_partner_haveall(state)
            player_state.recompute_all_powers(state, include_talents_poten=True)
            return True, awards

        return False, []

    state, awards = _with_locked_state(sess.uid, _mutate)
    if not awards:
        return [
            ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10703, "success": 0})),
            *handlers.push_full_sync(state, kind="PUSH"),
        ]

    packets = handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH")
    packets.append(("PUSH", 50005, handlers.encode_team_packet(state, team_id=1)))
    packets.append(("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10703, "success": 1})))
    return packets


def _handle_10704_hecheng_change(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10704, body) if body else {}
    src_uid = str(req.get("source", ""))
    mat_uids = [str(u) for u in (req.get("material") or []) if str(u) and str(u) != src_uid]
    target_cid = int(req.get("target", 0) or 0)
    partner_cfg = config_loader.get_table("partnerConfig")

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        src_p = _find_partner(state, src_uid)
        if src_p is None or target_cid <= 0 or str(target_cid) not in partner_cfg:
            return False, 0
        if _is_partner_protected(state, src_p):
            return False, 0
        if int(src_p.get("cid", 0) or 0) == target_cid:
            return False, 0
        row = partner_cfg[str(target_cid)]
        src_qual = int(src_p.get("qual", 5) or 5)
        tgt_qual = int(row.get("quality", src_qual) or src_qual)
        if tgt_qual != src_qual:
            return False, 0
        if len(set(mat_uids)) != len(mat_uids):
            return False, 0

        for m_uid in mat_uids:
            m_p = _find_partner(state, m_uid)
            if m_p is None or _is_partner_protected(state, m_p):
                return False, 0

        for m_uid in mat_uids:
            player_state.remove_partner(state, m_uid)
            _clear_partner_bag_refs(state, m_uid)

        src_p["cid"] = target_cid
        src_p["qual"] = tgt_qual
        if row.get("skin_id") is not None:
            src_p["carry"] = str(row["skin_id"])

        player_state.sync_partner_haveall(state)
        player_state.recompute_all_powers(state, include_talents_poten=True)
        return True, 1

    state, success = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if success:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30704, proto_schema.encode_by_id(30704, {"success": success})))
    return packets


def _handle_10705_hecheng_red(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    sel = int(state.get("hecheng_red_state", 1))
    return [("SEND", 30705, proto_schema.encode_by_id(30705, {"select_state": sel}))]


def _handle_10706_hecheng_red_select(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10706, body) if body else {}
    sel = int(req.get("select_state", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        prev = int(state.get("hecheng_red_state", 1) if state.get("hecheng_red_state") is not None else 1)
        if prev == sel:
            return False, sel
        state["hecheng_red_state"] = sel
        return True, sel

    _state, saved_sel = _with_locked_state(sess.uid, _mutate)
    return [("SEND", 30706, proto_schema.encode_by_id(30706, {"select_state": saved_sel}))]


def _handle_10707_hecheng_material(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10707, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    raw_uid = str(req.get("uid", ""))
    p_uid = raw_uid.split("#", 1)[0]

    state = player_state.load_player(sess.uid)
    partner = _find_partner(state, p_uid)
    if partner is None:
        return [
            (
                "SEND",
                30707,
                proto_schema.encode_by_id(
                    30707, {"material": [], "type": req_type, "partner_return_self_exp": 0}
                ),
            )
        ]

    if req_type == 3:
        rewards, base_cid, extra_copies = _compute_rollback_rewards(partner)
        awards = [(cid, cnt) for cid, cnt in sorted(rewards.items())]
        if extra_copies > 0:
            awards.append((base_cid, extra_copies))
    else:
        rewards = _compute_upgrade_return(int(partner.get("level", 1)), int(partner.get("star", 0)))
        awards = [(cid, cnt) for cid, cnt in sorted(rewards.items())]

    return [
        (
            "SEND",
            30707,
            proto_schema.encode_by_id(
                30707,
                {
                    "material": _to_kv_str(awards),
                    "type": req_type,
                    "partner_return_self_exp": 0,
                },
            ),
        )
    ]


def _handle_10708_xianj_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10708, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    uids = [str(u) for u in (req.get("uids") or []) if str(u)]
    state = player_state.load_player(sess.uid)

    total_rewards: dict[int, int] = {}
    for p_uid in set(uids):
        p = _find_partner(state, p_uid)
        if p is None or _is_partner_protected(state, p):
            continue
        for k, v in _compute_sacrifice_rewards(p).items():
            total_rewards[k] = total_rewards.get(k, 0) + v

    awards = [(cid, cnt) for cid, cnt in sorted(total_rewards.items())]
    return [
        (
            "SEND",
            30708,
            proto_schema.encode_by_id(
                30708,
                {"type": req_type, "material": _to_kv_str(awards)},
            ),
        )
    ]


def _handle_10709_chuanc_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10709, body) if body else {}
    dst_uid = str(req.get("cuid", ""))
    src_uid = str(req.get("ocuid", ""))

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        dst_p = _find_partner(state, dst_uid)
        src_p = _find_partner(state, src_uid)
        if dst_p is None or src_p is None or dst_uid == src_uid:
            return False, 0
        if _is_partner_protected(state, dst_p) or _is_partner_protected(state, src_p):
            return False, 0
        dst_lv, dst_st = int(dst_p.get("level", 1)), int(dst_p.get("star", 0))
        src_lv, src_st = int(src_p.get("level", 1)), int(src_p.get("star", 0))
        dst_p["level"], dst_p["star"] = src_lv, src_st
        src_p["level"], src_p["star"] = dst_lv, dst_st
        # Also cleanly swap deep cultivation states (break_lv / training / drill / talents / guizhen)
        dst_br, src_br = int(dst_p.get("break_lv", 0) or 0), int(src_p.get("break_lv", 0) or 0)
        dst_p["break_lv"], src_p["break_lv"] = src_br, dst_br
        for map_key in ("partner_training", "partner_drill", "partner_talents", "partner_guizhen"):
            m = state.get(map_key)
            if isinstance(m, dict) and (dst_uid in m or src_uid in m):
                d_val = m.pop(dst_uid, None)
                s_val = m.pop(src_uid, None)
                if s_val is not None:
                    m[dst_uid] = s_val
                if d_val is not None:
                    m[src_uid] = d_val
        dst_tp, src_tp = dst_p.get("training_props"), src_p.get("training_props")
        if dst_tp is not None or src_tp is not None:
            dst_p["training_props"], src_p["training_props"] = src_tp or [], dst_tp or []
        _recompute_powers(state)
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30709, proto_schema.encode_by_id(30709, {"suc": suc})))
    return packets


def _recompute_powers(state: dict[str, Any]) -> int:
    """Recompute all partner/team powers preserving partner_handlers talents/poten/training bonuses."""
    try:
        from handlers import partner_handlers as _ph
        return _ph._recompute_all_with_talents(state)
    except Exception:
        return player_state.recompute_all_powers(state, include_talents_poten=True)


def _sync_myth_equip_props(item: dict[str, Any]) -> None:
    """Attach quality- and mythLv-scaled bonus attributes onto mythic equipment."""
    eq_cfg = config_loader.get_table("equipmentConfig") or {}
    row = eq_cfg.get(str(int(item.get("cid", 0) or 0))) or {}
    qual = max(2, int(row.get("quality", 4) or 4))
    m_lv = max(1, int(item.get("mythLv", 1) or 1))
    item["props"] = [
        {"key": "1001", "value": int(round(m_lv * 220 * (0.6 + 0.15 * qual)))},
        {"key": "1002", "value": int(round(m_lv * 28 * (0.6 + 0.15 * qual)))},
        {"key": "1003", "value": int(round(m_lv * 10 * (0.6 + 0.15 * qual)))},
    ]


def _handle_10710_myth(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10710, body) if body else {}
    e_uid = str(req.get("uid", ""))

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        item = _find_bag_item(state, e_uid)
        if item is None or int(item.get("mythLv", 0) or 0) >= 100:
            return False, 0
        if int(item.get("type", 0) or 0) != 2 and not str(item.get("cid", "")).startswith("206"):
            return False, 0
        cur_myth_lv = int(item.get("mythLv", 0) or 0)
        gold_cost = 10000 + cur_myth_lv * 5000
        if not player_state.modify_currency(state, 200000002, -gold_cost):
            return False, 0
        item["mythLv"] = max(1, cur_myth_lv + 1)
        item["level"] = max(1, int(item.get("level", 1) or 1) + 1)
        _sync_myth_equip_props(item)
        _recompute_powers(state)
        return True, int(item.get("cid", 0))

    state, item_cid = _with_locked_state(sess.uid, _mutate)
    if not item_cid:
        return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10710, "success": 0}))]
    return [
        *handlers.push_award_and_sync(state, [(item_cid, 1)], award_type=1, kind="PUSH"),
        ("PUSH", 50005, handlers.encode_team_packet(state, team_id=1)),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10710, "success": 1})),
    ]


def _eligible_fodder_partners(state: dict[str, Any]) -> list[dict[str, Any]]:
    team_uids = _deployed_partner_uids(state)
    partners = [p for p in (state.get("partners") if isinstance(state.get("partners"), list) else []) if isinstance(p, dict)]
    fodder: list[dict[str, Any]] = []
    for p in partners:
        p_uid = str(p.get("uid", ""))
        qual = int(p.get("qual", 5) or 5)
        locked = int(p.get("is_lock", p.get("lock", 0)) or 0)
        teamed = int(p.get("is_team", 0) or 0)
        if p_uid and p_uid not in team_uids and not teamed and not locked and qual in (3, 4):
            fodder.append(p)
    # Never allow one-key sacrifice to wipe every single partner on the account
    total_partners = len(partners)
    if total_partners > 0 and len(fodder) >= total_partners:
        fodder.sort(key=lambda p: (int(p.get("power", 0) or 0), int(p.get("level", 1) or 1)))
        fodder = fodder[: max(0, total_partners - 1)]
    return fodder


def _handle_10712_tuns_yijian(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10712, body) if body else {}
    req_type = int(req.get("type", 1) or 1)

    def _compute_plan(state: dict[str, Any]) -> tuple[str, str, list[dict[str, Any]], dict[int, int]]:
        fodder = _eligible_fodder_partners(state)
        if not fodder:
            return "", "", [], {}
        cost_counts: dict[int, int] = {}
        get_counts: dict[int, int] = {}
        for p in fodder:
            pcid = int(p.get("cid", 0) or 0)
            if pcid > 0:
                cost_counts[pcid] = cost_counts.get(pcid, 0) + 1
            for rc, rq in _compute_sacrifice_rewards(p).items():
                get_counts[rc] = get_counts.get(rc, 0) + rq
        cost_str = "_".join(f"{c}#{n}" for c, n in sorted(cost_counts.items()))
        get_str = "_".join(f"{c}#{n}" for c, n in sorted(get_counts.items()))
        return cost_str, get_str, fodder, get_counts

    if req_type == 1:
        state = player_state.load_player(sess.uid)
        cost_str, get_str, _, _ = _compute_plan(state)
        return [
            (
                "SEND",
                30712,
                proto_schema.encode_by_id(
                    30712,
                    {"type": 1, "cost_list": cost_str, "get_list": get_str},
                ),
            )
        ]

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[str, str, list[tuple[int, int]]]]:
        cost_str, get_str, fodder, get_counts = _compute_plan(state)
        if not fodder:
            return False, ("", "", [])
        for p in fodder:
            player_state.remove_partner(state, str(p["uid"]))
            _clear_partner_bag_refs(state, str(p["uid"]))
        awards = handlers.grant_awards(state, sorted(get_counts.items()))
        player_state.sync_partner_haveall(state)
        player_state.recompute_all_powers(state, include_talents_poten=True)
        return True, (cost_str, get_str, awards)

    state, (cost_str, get_str, awards) = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
        packets.append(("PUSH", 50005, handlers.encode_team_packet(state, team_id=1)))
    packets.append(
        (
            "SEND",
            30712,
            proto_schema.encode_by_id(
                30712,
                {"type": req_type, "cost_list": cost_str, "get_list": get_str},
            ),
        )
    )
    return packets


def _handle_10713_artifact_onekey(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10713, body) if body else {}
    state_flag = int(req.get("state", 1) or 1)
    req_type = int(req.get("type", 0) or 0)
    raw_qual = str(req.get("quality", "") or "").strip()
    req_quals: set[int] = set()
    for tok in re.split(r"[#,_\s]+", raw_qual):
        if tok.isdigit():
            qv = int(tok)
            if qv > 0:
                req_quals.add(qv)
    eq_cfg = config_loader.get_table("equipmentConfig")
    mount_cfg = (config_loader.get_table("syntheticConfig").get("101") or {}).get("mount") or {}

    def _collect_triples(candidates: list[dict[str, Any]]) -> tuple[list[list[dict[str, Any]]], dict[int, int]]:
        by_cid: dict[int, list[dict[str, Any]]] = {}
        for it in candidates:
            cid = int(it.get("cid", 0) or 0)
            by_cid.setdefault(cid, []).append(it)
        groups: list[list[dict[str, Any]]] = []
        costs: dict[int, int] = {}
        for cid, items in sorted(by_cid.items()):
            qual = int((eq_cfg.get(str(cid), {})).get("quality", 1) or 1)
            tier = mount_cfg.get(str(qual)) or {}
            cost = tier.get("cost")
            for idx in range(0, len(items) - 2, 3):
                groups.append(items[idx : idx + 3])
                if isinstance(cost, (list, tuple)) and len(cost) >= 2:
                    cc, ca = int(cost[0]), int(cost[1])
                    costs[cc] = costs.get(cc, 0) + ca
        return groups, costs

    def _find_car_triples(state: dict[str, Any]) -> tuple[list[list[dict[str, Any]]], dict[int, int]]:
        eligible: list[dict[str, Any]] = []
        raw_bag = state.get("bag")
        for it in (raw_bag if isinstance(raw_bag, list) else []):
            if not isinstance(it, dict):
                continue
            if (
                int(it.get("type", 0)) != 3
                or str(it.get("cuid", "") or "") not in ("", "0")
                or int(it.get("is_lock", 0) or 0) != 0
            ):
                continue
            cid = int(it.get("cid", 0) or 0)
            row = eq_cfg.get(str(cid), {})
            qual = int(row.get("quality", 1) or 1)
            if req_quals and qual not in req_quals:
                continue
            tier = mount_cfg.get(str(qual)) or {}
            drop_cid = int(tier.get("drop", 0) or 0)
            if drop_cid <= 0 or str(drop_cid) not in eq_cfg:
                continue
            eligible.append(it)
        # Client ArtifactOneKeyView sends type=1..4 (stat icons 1001..1004), while equipmentConfig
        # sets category=1 for all 165 210* artifacts. Prefer matching stat props if they form triples,
        # otherwise safely fall back to all quality-matched free artifacts so type=2/3/4 never empty out.
        if req_type in (1, 2, 3, 4):
            target_prop = str(1000 + req_type)
            typed = [
                it
                for it in eligible
                if any(str(p.get("key", "")) == target_prop for p in (it.get("props") or []) if isinstance(p, dict))
            ]
            typed_groups, typed_costs = _collect_triples(typed)
            if typed_groups:
                return typed_groups, typed_costs
        return _collect_triples(eligible)

    if state_flag == 1:
        state = player_state.load_player(sess.uid)
        groups, costs = _find_car_triples(state)
        uses = [{"key": str(c), "value": amt} for c, amt in sorted(costs.items())]
        equips = [{"key": str(it["cid"]), "value": 1} for g in groups for it in g]
        return [
            (
                "SEND",
                30713,
                proto_schema.encode_by_id(
                    30713,
                    {"state": 1, "uses": uses, "equips": equips},
                ),
            )
        ]

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[list[tuple[int, int]], list[dict[str, Any]], dict[int, int]]]:
        groups, _ = _find_car_triples(state)
        if not groups:
            return False, ([], [], {})
        all_awards: list[tuple[int, int]] = []
        created_equips: list[dict[str, Any]] = []
        used_costs: dict[int, int] = {}
        for grp in groups:
            uids = [str(it["uid"]) for it in grp]
            qual = int((eq_cfg.get(str(grp[0]["cid"]), {})).get("quality", 1) or 1)
            cost = (mount_cfg.get(str(qual)) or {}).get("cost")
            res = _synth_mount(state, uids)
            if not res.get("ok"):
                break
            grp_awards = res.get("awards") or []
            all_awards.extend(grp_awards)
            if grp_awards:
                created_equips.append({"key": str(grp_awards[0][0]), "value": int(grp_awards[0][1])})
            elif res.get("uid"):
                created_equips.append({"key": str(res["uid"]), "value": 1})
            if isinstance(cost, (list, tuple)) and len(cost) >= 2:
                cc, ca = int(cost[0]), int(cost[1])
                used_costs[cc] = used_costs.get(cc, 0) + ca
        if all_awards:
            player_state.recompute_all_powers(state, include_talents_poten=True)
        return bool(all_awards), (all_awards, created_equips, used_costs)

    state, (awards, created_equips, used_costs) = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        car_items = [
            it
            for it in handlers._normalize_bag_items_for_proto(state.get("bag", []))
            if int(it.get("type", 0)) == 3
        ]
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
        packets.append(("PUSH", 50003, proto_schema.encode_by_id(50003, {"items": car_items, "type": 3})))
        packets.append(("PUSH", 50005, handlers.encode_team_packet(state, team_id=1)))
    uses = [{"key": str(c), "value": amt} for c, amt in sorted(used_costs.items())]
    packets.append(
        (
            "SEND",
            30713,
            proto_schema.encode_by_id(
                30713,
                {"state": state_flag, "uses": uses, "equips": created_equips},
            ),
        )
    )
    return packets


def _handle_10711_myth_up(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10711, body) if body else {}
    e_uid = str(req.get("uid", ""))
    id_list = [str(u) for u in (req.get("idList") or []) if str(u) and str(u) != e_uid]
    cost_list = [str(c) for c in (req.get("cost") or []) if str(c)]

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        item = _find_bag_item(state, e_uid)
        if item is None:
            return False, 0
        if int(item.get("type", 0) or 0) != 2 and not str(item.get("cid", "")).startswith("206"):
            return False, 0
        cur_myth_lv = int(item.get("mythLv", 1) or 1)
        if cur_myth_lv >= 100:
            return False, 0
        seen_u: set[str] = set()
        valid_fodder: list[str] = []
        for u in id_list:
            if u in seen_u:
                return False, 0
            fit = _find_bag_item(state, u)
            if fit is None or int(fit.get("is_lock", 0) or 0) != 0 or str(fit.get("cuid", "") or "") not in ("", "0"):
                return False, 0
            seen_u.add(u)
            valid_fodder.append(u)
        parsed_costs: list[tuple[int, int]] = []
        agg_costs: dict[int, int] = {}
        for c_entry in cost_list:
            if "#" in c_entry:
                cid_s, cnt_s = c_entry.split("#", 1)
                if cid_s.isdigit() and cnt_s.isdigit() and int(cnt_s) > 0:
                    ccid, ccnt = int(cid_s), int(cnt_s)
                    parsed_costs.append((ccid, ccnt))
                    agg_costs[ccid] = agg_costs.get(ccid, 0) + ccnt
        if not valid_fodder and not parsed_costs:
            return False, 0
        for ccid, need in agg_costs.items():
            if ccid == 200000001 or str(ccid).startswith("200"):
                have = int(_dict_ro(state, "role").get("exp", 0)) if ccid == 200000001 else int(_dict_ro(state, "currencies").get(str(ccid), 0))
            else:
                raw_bag = state.get("bag")
                have = sum(
                    int(it.get("count", 0))
                    for it in (raw_bag if isinstance(raw_bag, list) else [])
                    if isinstance(it, dict) and int(it.get("cid", 0)) == ccid and int(it.get("is_lock", 0) or 0) == 0 and str(it.get("cuid", "") or "") in ("", "0")
                )
            if have < need:
                return False, 0
        gained_exp = 0
        for u in valid_fodder:
            if player_state.consume_item(state, item_uid=u, count=1):
                gained_exp += 100
        for ccid, ccnt in parsed_costs:
            if _consume_cost_pair(state, (ccid, ccnt)):
                gained_exp += 50 * ccnt
        item["mythExp"] = int(item.get("mythExp", 0) or 0) + max(50, gained_exp)
        item["mythLv"] = cur_myth_lv + 1
        item["level"] = int(item.get("level", 1) or 1) + 1
        _sync_myth_equip_props(item)
        _recompute_powers(state)
        return True, 1

    state, suc = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 10711, "success": suc})))
    return packets


# ---------------------------------------------------------------------------
# Wave 6B: Test/GM + Battle Simulator (174xx) + TaiChu / Feisheng (188xx)
# ---------------------------------------------------------------------------


def _ensure_simulator(state: dict[str, Any]) -> dict[str, Any]:
    sim = _dict_rw(state, "simulator")
    if not isinstance(sim.get("selected_cids"), list):
        sim["selected_cids"] = []
    if not isinstance(sim.get("selected_items"), list):
        sim["selected_items"] = []
    if not isinstance(sim.get("selected_shenqi"), list):
        sim["selected_shenqi"] = []
    sim.setdefault("best_score", 0)
    sim.setdefault("count", 0)
    return sim


def _ensure_feisheng(state: dict[str, Any]) -> dict[str, Any]:
    fs = _dict_rw(state, "feisheng")
    fs.setdefault("signed", 0)
    fs.setdefault("taichu_lv", 1)
    if not isinstance(fs.get("taichu_types"), dict):
        fs["taichu_types"] = {}
    fs.setdefault("fly_day", 0)
    if not isinstance(fs.get("fly_claimed"), list):
        fs["fly_claimed"] = []
    fs.setdefault("force_lv", 1)
    fs.setdefault("weimianfs_rank", 50)
    fs.setdefault("personal_choice", 1)
    fs.setdefault("family_choice", 1)
    fs.setdefault("follow", 0)
    return fs


def _default_enemy_cids(state: dict[str, Any], fight_id: int = 0) -> list[int]:
    if fight_id > 0:
        fb_row = config_loader.get_table("fbConfig").get(str(fight_id))
        if isinstance(fb_row, dict):
            monsters = [int(m) for m in (fb_row.get("monster") or []) if int(m or 0) > 0]
            if monsters:
                return monsters[:5]
    raw_partners = state.get("partners")
    team_cids = [
        int(p.get("cid", 12010205))
        for p in (raw_partners if isinstance(raw_partners, list) else [])
        if isinstance(p, dict) and int(p.get("is_team", 0) or 0) == 1
    ]
    return team_cids[:3] or [12010205, 12010206, 12010207]


def _build_simulator_form_list(state: dict[str, Any]) -> list[dict[str, Any]]:
    sim = _dict_ro(state, "simulator")
    saved_forms = sim.get("saved_forms")
    if isinstance(saved_forms, list) and saved_forms:
        normalized: list[dict[str, Any]] = []
        for f in saved_forms:
            if not isinstance(f, dict):
                continue
            item = dict(f)
            item.setdefault("sq_list", "0_0_0")
            item.setdefault("xl_list", "0_0_0")
            item.setdefault("ss_list", "0_0_0")
            item.setdefault("fz_list", "0#0#0#0")
            item.setdefault("xh_list", "0_0_0")
            item.setdefault("lc_list", "0_0_0")
            normalized.append(item)
        if normalized:
            return normalized
    raw_sel = sim.get("selected_cids")
    selected_cids = [str(c) for c in (raw_sel if isinstance(raw_sel, list) else []) if str(c)]
    if selected_cids:
        form_kv = [{"key": str(idx + 1), "value": cid} for idx, cid in enumerate(selected_cids[:5])]
    else:
        team1 = _dict_ro(_dict_ro(state, "teams"), "1")
        raw_slots = team1.get("slots")
        slots = raw_slots if isinstance(raw_slots, list) else []
        form_kv = [{"key": str(idx + 1), "value": str(u)} for idx, u in enumerate(slots[:5]) if u]
        if not form_kv:
            raw_p = state.get("partners") if isinstance(state.get("partners"), list) and state.get("partners") else [{}]
            p0 = raw_p[0] if isinstance(raw_p[0], dict) else {}
            form_kv = [{"key": "1", "value": str(p0.get("uid", "p_1001"))}]
    return [
        {
            "form_id": 1,
            "form_list": form_kv,
            "sq_list": "0_0_0",
            "xl_list": "0_0_0",
            "ss_list": "0_0_0",
            "fz_list": "0#0#0#0",
            "type": 1,
            "xh_list": "0_0_0",
            "lc_list": "0_0_0",
        }
    ]


def _build_rank_entry(state: dict[str, Any], index: int = 1) -> dict[str, Any]:
    role = _dict_ro(state, "role")
    team1 = _dict_ro(_dict_ro(state, "teams"), "1")
    return {
        "index": index,
        "head": str(role.get("head", "1") or "1"),
        "name": str(role.get("role_name") or role.get("name") or "天命妖师"),
        "params": str(int(team1.get("combat", 100000) or 100000)),
        "player_id": str(role.get("uid", state.get("uid", "1001"))),
        "force": 1,
    }


def _handle_11564_robot_power(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11564, body) if body else {}
    fight_id = int(req.get("fight_id", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        _ensure_simulator(state)["last_robot_fight_id"] = fight_id
        return True, None

    _with_locked_state(sess.uid, _mutate)
    return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 11564, "success": 1}))]


def _handle_11565_hero_module_change(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11565, body) if body else {}
    mod_type = int(req.get("type", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        state.setdefault("role", {})["hero_module_type"] = mod_type
        return True, None

    state, _ = _with_locked_state(sess.uid, _mutate)
    return [
        ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": [{"key": "hero_module_type", "value": str(mod_type)}]})),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 11565, "success": 1})),
    ]


def _handle_19001_test_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19001, body) if body else {}
    fight_id = int(req.get("fight_id", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        enemy_cids = _default_enemy_cids(state, fight_id)
        fc_keys = config_loader.get_table("fightCurrencyConfig").get("fight_client") or {}
        safe_battle_id = fight_id if str(fight_id)[:3] in fc_keys else 401010001
        battle_pkt = battle_engine.solve_generic_battle(
            state,
            enemy_cids=enemy_cids,
            fight_type=401,
            battle_id=safe_battle_id,
            rname="演武测试",
            guarantee_win=True,
        )
        return True, battle_pkt

    _state, battle_pkt = _with_locked_state(sess.uid, _mutate)
    return [
        ("SEND", 50001, proto_schema.encode_by_id(50001, battle_pkt)),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 19001, "success": 1})),
    ]


def _handle_19002_test_bag(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19002, body) if body else {}
    items_str = str(req.get("items", "") or "").strip()
    prop_cfg = config_loader.get_table("propConfig") or {}
    eq_cfg = config_loader.get_table("equipmentConfig") or {}
    partner_cfg = config_loader.get_table("partnerConfig") or {}

    max_entries_per_req = 10
    max_item_qty = 10000
    max_partner_qty = 10
    max_daily_entries = 50

    skin_cfg = config_loader.get_table("partnerSkinConfig") or {}

    def _is_playable_partner(cid_str: str) -> bool:
        row = partner_cfg.get(cid_str)
        if not isinstance(row, dict):
            return False
        sk = row.get("skin_id")
        return bool(sk and str(sk) in skin_cfg and (row.get("atk_id") or row.get("skill_group")))

    def _is_valid_bag_cid(cid_val: int) -> bool:
        s = str(cid_val)
        if 200000001 <= cid_val <= 200000035:
            return True
        return s in prop_cfg or s in eq_cfg or _is_playable_partner(s)

    parsed: list[tuple[int, int]] = []
    invalid_request = False
    if items_str:
        chunks = [c.strip() for c in items_str.replace(",", "_").split("_") if c.strip()]
        if len(chunks) > max_entries_per_req:
            invalid_request = True
        else:
            for chunk in chunks:
                sep = "#" if "#" in chunk else (":" if ":" in chunk else None)
                if sep:
                    c_s, n_s = chunk.split(sep, 1)
                    c_clean = c_s.strip()
                    n_clean = n_s.strip()
                    if not c_clean.isdigit():
                        continue
                    try:
                        cnt = int(n_clean)
                    except (TypeError, ValueError):
                        invalid_request = True
                        break
                    # Strictly reject zero or negative counts (never clamp to 1).
                    if cnt <= 0:
                        invalid_request = True
                        break
                    cid_i = int(c_clean)
                    if _is_valid_bag_cid(cid_i):
                        cap = max_partner_qty if str(cid_i) in partner_cfg else max_item_qty
                        parsed.append((cid_i, min(cap, cnt)))
                elif chunk.isdigit():
                    cid_i = int(chunk)
                    if _is_valid_bag_cid(cid_i):
                        parsed.append((cid_i, 1))
    if invalid_request:
        parsed = []
    elif not parsed and not items_str:
        parsed = [(200000002, 10000)]

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[tuple[int, int]]]:
        if not parsed:
            return False, []
        today_str = time.strftime("%Y-%m-%d", time.localtime())
        daily = state.get("test_bag_daily")
        if not isinstance(daily, dict):
            daily = {}
            state["test_bag_daily"] = daily
        if str(daily.get("date", "") or "") != today_str:
            daily["date"] = today_str
            daily["count"] = 0
        try:
            used_today = int(daily.get("count", 0) or 0)
        except (TypeError, ValueError):
            used_today = 0
        if used_today + len(parsed) > max_daily_entries:
            return False, []

        actual_awards: list[tuple[int, int]] = []
        partner_added = False
        for cid_val, cnt_val in parsed:
            if str(cid_val) in partner_cfg:
                actual_cnt = min(cnt_val, max_partner_qty)
                for _ in range(actual_cnt):
                    player_state.add_partner(state, cid_val, level=1, star=0)
                actual_awards.append((cid_val, actual_cnt))
                partner_added = True
            else:
                actual_cnt = min(cnt_val, max_item_qty)
                player_state._add_award_to_state(state, cid_val, actual_cnt)
                actual_awards.append((cid_val, actual_cnt))
        daily["count"] = used_today + len(actual_awards)
        if partner_added:
            player_state.sync_partner_haveall(state)
            player_state.recompute_all_powers(state, include_talents_poten=True)
        return True, actual_awards

    state, awards = _with_locked_state(sess.uid, _mutate)
    if not awards:
        return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 19002, "success": 0}))]
    return [
        *handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 19002, "success": 1})),
    ]


def _handle_19003_super_gm(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(19003, body) if body else {}
    cmd_str = str(req.get("command", "") or "").strip()

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[str]]:
        cmds = state.setdefault("gm_commands", [])
        if not isinstance(cmds, list):
            cmds = []
            state["gm_commands"] = cmds
        dirty = False
        if cmd_str:
            cmds.append(cmd_str)
            dirty = True
            parts = cmd_str.split()
            if len(parts) >= 2 and parts[0] in ("gold", "lingzhi") and parts[1].isdigit():
                player_state.modify_currency(state, 200000002, int(parts[1]))
        out_cmds = list(cmds) if cmds else ["help", "gold 10000", "test_fight"]
        return dirty, out_cmds

    _state, commands = _with_locked_state(sess.uid, _mutate)
    return [("SEND", 39003, proto_schema.encode_by_id(39003, {"commands": commands}))]


def _handle_17401_battle_simulator_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    sim = _dict_ro(state, "simulator")
    payload = {
        "count": int(sim.get("count", 0) or 0),
        "form_list": _build_simulator_form_list(state),
    }
    return [("SEND", 37401, proto_schema.encode_by_id(37401, payload))]


def _handle_17402_battle_simulator_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17402, body) if body else {}
    form_list = list(req.get("form_list") or [])

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[dict[str, Any], dict[str, Any]]]:
        sim = _ensure_simulator(state)
        sim["count"] = int(sim.get("count", 0) or 0) + 1
        selected_cids: list[str] = []
        if form_list:
            sim["saved_forms"] = form_list
            for form in form_list:
                for kv in form.get("form_list") or []:
                    val = str(kv.get("value", "") or "")
                    if val:
                        selected_cids.append(val)
        if selected_cids:
            sim["selected_cids"] = selected_cids

        enemy_cids = _default_enemy_cids(state)
        battle_pkt = battle_engine.solve_generic_battle(
            state,
            enemy_cids=enemy_cids,
            fight_type=416,
            battle_id=416017402,
            rname="演武模拟对手",
            guarantee_win=True,
        )
        sim["best_score"] = max(int(sim.get("best_score", 0) or 0), 100 + sim["count"] * 10)
        info_pkt = {"count": sim["count"], "form_list": _build_simulator_form_list(state)}
        return True, (battle_pkt, info_pkt)

    _state, (battle_pkt, info_pkt) = _with_locked_state(sess.uid, _mutate)
    return [
        ("SEND", 50001, proto_schema.encode_by_id(50001, battle_pkt)),
        ("SEND", 37401, proto_schema.encode_by_id(37401, info_pkt)),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 17402, "success": 1})),
    ]


def _handle_17403_battle_simulator_item(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    sim = _dict_ro(state, "simulator")
    raw_sel = sim.get("selected_cids")
    used_set = set(str(x) for x in (raw_sel if isinstance(raw_sel, list) else []))
    items: list[dict[str, Any]] = []
    raw_partners = state.get("partners")
    for p in [x for x in (raw_partners if isinstance(raw_partners, list) else []) if isinstance(x, dict)][:12]:
        cid_str = str(p.get("cid", 12010205))
        items.append(
            {
                "cid": cid_str,
                "level": int(p.get("level", 1) or 1),
                "combat": int(p.get("power", 1000) or 1000),
                "star": int(p.get("star", 0) or 0),
                "infos": [{"key": "1001", "value": 1000}, {"key": "1002", "value": 100}],
                "used": 1 if (str(p.get("uid", "")) in used_set or cid_str in used_set) else 0,
            }
        )
    if not items:
        items.append({"cid": "12010205", "level": 60, "combat": 50000, "star": 5, "infos": [], "used": 0})
    return [("SEND", 37403, proto_schema.encode_by_id(37403, {"success": 1, "item_list": items}))]


def _handle_17404_battle_simulator_shenqi(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    sq = _dict_ro(state, "shenqi")
    raw_unl = sq.get("unlocked")
    unlocked = [int(x) for x in (raw_unl if isinstance(raw_unl, list) else []) if str(x).lstrip("-").isdigit() and int(x or 0) > 0]
    if not unlocked:
        unlocked = [1]
    sq_levels = _dict_ro(sq, "levels")
    sq_stars = _dict_ro(sq, "stars")
    sq_forge = _dict_ro(sq, "forge")
    sq_list = [
        {
            "id": sq_id,
            "star": int(sq_stars.get(str(sq_id), 1) or 1),
            "is_team": "1" if int(sq.get("active", 1) or 1) == sq_id else "0",
            "is_lock": 0,
            "level": int(sq_levels.get(str(sq_id), 1) or 1),
            "forgeLevel": int(sq_forge.get(str(sq_id), 0) or 0),
            "score": 100,
            "tf_exp": 0,
        }
        for sq_id in unlocked
    ]
    return [("SEND", 37404, proto_schema.encode_by_id(37404, {"success": 1, "sq_list": sq_list}))]


def _handle_17405_tongzi_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17405, body) if body else {}
    op_type = int(req.get("type", 0) or 0)
    tz_in = [{"key": str(kv.get("key", "")), "value": str(kv.get("value", ""))} for kv in (req.get("tz_info") or [])]

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[dict[str, str]]]:
        sim = _ensure_simulator(state)
        if op_type != 0 and tz_in:
            sim["tongzi"] = tz_in
            return True, tz_in
        cur = list(sim.get("tongzi") or [{"key": "state", "value": "1"}])
        return False, cur

    _state, tz_out = _with_locked_state(sess.uid, _mutate)
    return [("SEND", 37405, proto_schema.encode_by_id(37405, {"success": 1, "tz_info": tz_out}))]


def _handle_18801_feisheng_signup_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    fs = _dict_ro(state, "feisheng")
    payload = {
        "time": ["0", "3600"],
        "personal_choice": int(fs.get("personal_choice", 1) or 1),
        "family_choice": int(fs.get("family_choice", 1) or 1),
        "follow": int(fs.get("follow", 0) or 0),
        "follow_num": 1,
        "personal_authority": ["1", "2", "3", "4"],
        "family_authority": ["1", "2", "3", "4"],
        "rank": int(fs.get("weimianfs_rank", 50) or 50),
        "family_rank": 1,
        "leader": 1,
        "follow_list": [_build_rank_entry(state, 1)],
    }
    return [("SEND", 38801, proto_schema.encode_by_id(38801, payload))]


def _handle_18802_feisheng_signup_submit(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(18802, body) if body else {}

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        fs = _ensure_feisheng(state)
        fs["signed"] = 1
        if "personal_choice" in req and req["personal_choice"] is not None:
            fs["personal_choice"] = int(req["personal_choice"])
        if "family_choice" in req and req["family_choice"] is not None:
            fs["family_choice"] = int(req["family_choice"])
        if "follow" in req and req["follow"] is not None:
            fs["follow"] = int(req["follow"])
        return True, None

    _with_locked_state(sess.uid, _mutate)
    return [("SEND", 38802, proto_schema.encode_by_id(38802, {"success": 1}))]


def _taichu_type_lv(rec: Any, default: int = 0) -> int:
    if isinstance(rec, dict):
        return max(0, int(rec.get("lv", default) or 0))
    if isinstance(rec, list):
        return len(rec)
    if isinstance(rec, (int, float)):
        return max(0, int(rec))
    return max(0, int(default))


def _taichu_daily_remain(fs: dict[str, Any]) -> int:
    today_str = time.strftime("%Y-%m-%d")
    used = int(fs.get("taichu_used", 0) or 0) if str(fs.get("taichu_date", "")) == today_str else 0
    return max(0, 5 - used)


def _handle_18804_taichu_send(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    fs = _dict_ro(state, "feisheng")
    tt = _dict_ro(fs, "taichu_types")
    remain = _taichu_daily_remain(fs)
    ordered_keys = ["1", "2", "3"]
    for k in tt.keys():
        ks = str(k)
        if ks not in ordered_keys:
            ordered_keys.append(ks)
    data_type = [
        f"{k}#0#{_taichu_type_lv(tt.get(k), 0)}#{remain}#0#1"
        for k in ordered_keys
    ]
    return [("SEND", 38804, proto_schema.encode_by_id(38804, {"data_type": data_type, "timer": 86400}))]


def _taichu_type_payload(state: dict[str, Any], type_num: int) -> dict[str, Any]:
    fs = _dict_ro(state, "feisheng")
    tt = _dict_ro(fs, "taichu_types")
    rec = tt.get(str(type_num))
    lv = _taichu_type_lv(rec, 1) or 1
    datas = [f"{i}#{1 if i <= lv else 0}#0" for i in range(1, max(3, lv + 1))]
    remain = _taichu_daily_remain(fs)
    return {"type_num": type_num, "datas": datas, "conts": remain, "c_timer": 3600}


def _handle_18805_taichu_type_data_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(18805, body) if body else {}
    type_num = int(req.get("type_num", 1) or 1)
    state = player_state.load_player(sess.uid)
    return [("SEND", 38805, proto_schema.encode_by_id(38805, _taichu_type_payload(state, type_num)))]


def _handle_18806_taichu_challge_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(18806, body) if body else {}
    type_num = int(req.get("type_num", 1) or 1)
    boss_id = int(req.get("boss_id", 1) or 1)

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[dict[str, Any] | None, list[tuple[int, int]]]]:
        fs = _ensure_feisheng(state)
        today_str = time.strftime("%Y-%m-%d")
        if str(fs.get("taichu_date", "")) != today_str:
            fs["taichu_date"] = today_str
            fs["taichu_used"] = 0
        used = int(fs.get("taichu_used", 0) or 0)
        if used >= 5 or type_num <= 0 or type_num > 10:
            return False, (None, [])
        fs["taichu_used"] = used + 1
        tc_tier = max(1, int(fs.get("taichu_lv", 1) or 1))
        awards = [
            (200000002, 25000 + tc_tier * 5000),
            (200000009, 10000 + tc_tier * 2000),
            (201000002, 15 + tc_tier * 3),
            (200000003, 40),
        ]
        pc_tbl = config_loader.get_table("partnerConfig") or {}
        tc_pool = sorted(
            int(k) for k, r in pc_tbl.items()
            if str(k).isdigit() and isinstance(r, dict) and int(r.get("quality", 0) or 0) >= 5 and isinstance(r.get("skill_group"), dict) and r.get("skill_group")
        )
        tc_enemies = (
            [tc_pool[(type_num * 11 + boss_id * 7 + i * 13) % len(tc_pool)] for i in range(5)]
            if len(tc_pool) >= 5
            else _default_enemy_cids(state)
        )
        battle_pkt = battle_engine.solve_generic_battle(
            state,
            enemy_cids=tc_enemies,
            fight_type=452,
            battle_id=452018800 + (boss_id % 1000),
            rname=f"太初守卫-{type_num}-{boss_id}",
            awards=awards,
            guarantee_win=True,
        )
        fs["taichu_lv"] = min(100, int(fs.get("taichu_lv", 1) or 1) + 1)
        tt = fs["taichu_types"]
        cur = tt.get(str(type_num))
        cur_lv = _taichu_type_lv(cur, 0)
        tt[str(type_num)] = {"lv": min(100, cur_lv + 1), "boss_id": boss_id}
        for ac, av in awards:
            player_state._add_award_to_state(state, ac, av)
        player_state.recompute_all_powers(state, include_talents_poten=True)
        return True, (battle_pkt, awards)

    state, (battle_pkt, awards) = _with_locked_state(sess.uid, _mutate)
    if battle_pkt is None:
        return [
            ("SEND", 38805, proto_schema.encode_by_id(38805, _taichu_type_payload(state, type_num))),
            ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 18806, "success": 0})),
        ]
    return [
        ("SEND", 50001, proto_schema.encode_by_id(50001, battle_pkt)),
        ("SEND", 38805, proto_schema.encode_by_id(38805, _taichu_type_payload(state, type_num))),
        *handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 18806, "success": 1})),
    ]


def _fly_everyday_payload(state: dict[str, Any], award_type: int = 1) -> dict[str, str]:
    fs = _dict_ro(state, "feisheng")
    by_type = _dict_ro(fs, "fly_claimed_by_type")
    raw_claimed = by_type.get(str(award_type))
    if raw_claimed is None and int(award_type) == 1:
        raw_claimed = fs.get("fly_claimed")
    claimed = set(str(x) for x in (raw_claimed if isinstance(raw_claimed, list) else []))
    entries = [f"{k}#{int(award_type)}#{1 if str(k) in claimed else 0}" for k in (1, 2, 3)]
    return {"infos": "_".join(entries)}


def _handle_18807_fly_everyday_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(18807, body) if body else {}
    award_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    return [("SEND", 38807, proto_schema.encode_by_id(38807, _fly_everyday_payload(state, award_type)))]


def _handle_18808_fly_everyday_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(18808, body) if body else {}
    award_type = int(req.get("type", 1) or 1)
    key = str(req.get("key", "1") or "1")

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[tuple[int, int]]]:
        player_state.ensure_welfare_period_resets(state)
        if not (1 <= award_type <= 5) or not key:
            return False, []
        fs = _ensure_feisheng(state)
        by_type = _dict_rw(fs, "fly_claimed_by_type")
        claimed_list = by_type.get(str(award_type))
        if not isinstance(claimed_list, list):
            claimed_list = []
            by_type[str(award_type)] = claimed_list
        if key in claimed_list or len(claimed_list) >= 3:
            return False, []
        claimed_list.append(key)
        if award_type == 1:
            legacy_claimed = fs["fly_claimed"]
            if key not in legacy_claimed:
                legacy_claimed.append(key)
        awards = [(200000002, 3000), (200000003, 50)]
        for ac, av in awards:
            player_state._add_award_to_state(state, ac, av)
        return True, awards

    state, awards = _with_locked_state(sess.uid, _mutate)
    pkts: list[tuple[str, int, bytes]] = []
    if awards:
        pkts.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    pkts.append(("SEND", 38807, proto_schema.encode_by_id(38807, _fly_everyday_payload(state, award_type))))
    pkts.append(("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 18808, "success": 1 if awards else 0})))
    return pkts


def _handle_18811_fly_signup_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    fs = _dict_ro(state, "feisheng")
    payload = {
        "cool_time": 0,
        "f_choose": int(fs.get("family_choice", 1) or 1),
        "m_choose": int(fs.get("personal_choice", 1) or 1),
        "c_list": ["1", "2", "3", "4"],
        "is_leader": 1,
        "is_follow": int(fs.get("follow", 0) or 0),
        "follow_list": [_build_rank_entry(state, 1)],
        "end_time": 3600,
        "percool_time": 0,
        "family_alive": 10,
        "type": int(fs.get("signed", 0) or 0),
    }
    return [("SEND", 38811, proto_schema.encode_by_id(38811, payload))]


def _handle_18812_fly_signup(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(18812, body) if body else {}
    power_choice = int(req.get("power", 0) or 0)
    follow = int(req.get("follow", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        fs = _ensure_feisheng(state)
        was_signed = bool(fs.get("signed", 0))
        fs["signed"] = 1
        if power_choice > 0:
            fs["personal_choice"] = power_choice
        fs["follow"] = follow
        if not was_signed or int(fs.get("force_lv", 1) or 1) < 2:
            fs["force_lv"] = min(50, int(fs.get("force_lv", 1) or 1) + 1)
        player_state.recompute_all_powers(state, include_talents_poten=True)
        return True, None

    state, _ = _with_locked_state(sess.uid, _mutate)
    return [
        ("SEND", 38812, proto_schema.encode_by_id(38812, {"suc": 1})),
        *handlers.push_full_sync(state, kind="PUSH"),
    ]


def _handle_18813_feisheng_intro(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(18813, body) if body else {}
    msg_flag = int(req.get("msg", 1) or 1)
    state = player_state.load_player(sess.uid)
    fs = _dict_ro(state, "feisheng")
    role = _dict_ro(state, "role")
    role_name = str(role.get("role_name") or role.get("name") or "天命妖师")
    personal_choice = int(fs.get("personal_choice", 1) or 1)
    family_choice = int(fs.get("family_choice", 1) or 1)
    rank = int(fs.get("weimianfs_rank", 50) or 50)
    signed = int(fs.get("signed", 0) or 0)
    views = int(fs.get("intro_views", 0) or 0) + 1
    status_txt = "已报名" if signed else "可报名"
    desc = [
        {"key": "1", "value": f"太初飞升赛季已开启，欢迎 {role_name} 参与跨服势力角逐（第 {views} 次查看，状态：{status_txt}）。"},
        {"key": "2", "value": f"当前个人势力：{personal_choice}，宗族势力：{family_choice}，位面排名：第 {rank} 名（msg={msg_flag}）。"},
    ]
    return [
        (
            "SEND",
            38813,
            proto_schema.encode_by_id(38813, {"desc": desc}),
        )
    ]


def _handle_18814_weimianfs_rank(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(18814, body) if body else {}
    rank_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    fs = _dict_ro(state, "feisheng")
    role = _dict_ro(state, "role")
    role_name = str(role.get("role_name") or role.get("name") or "天命妖师")
    guild_name = str(_dict_ro(state, "guild").get("name", "山海仙宗") or "山海仙宗")
    combat = int(_dict_ro(_dict_ro(state, "teams"), "1").get("combat", 100000) or 100000)
    my_rank = int(fs.get("weimianfs_rank", 50) or 50)
    choice = int(fs.get("personal_choice", 1) or 1)
    if rank_type == 1:
        infos = f"1#太初尊者#900000#1_2#太虚圣主#750000#{choice}_{my_rank}#{role_name}#{combat}#{choice}"
    else:
        infos = f"1#{guild_name}#1200000#{choice}_{my_rank}#{role_name}#{combat}#{rank_type}"
    return [("SEND", 38814, proto_schema.encode_by_id(38814, {"infos": infos, "rank": my_rank}))]


def _handle_18815_weimianfs_power(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(18815, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    fs = _dict_ro(state, "feisheng")
    m_choose = int(fs.get("personal_choice", 1) or 1)
    signed = bool(fs.get("signed"))
    powers = [
        {
            "m_choose": i,
            "infos": f"{2 if (signed and i == m_choose) else 1}#10#{i}区*{(i + 1)}区",
        }
        for i in range(1, 5)
    ]
    res_type = 0 if req_type == 0 else (2 if signed else (1 if req_type == 2 else 0))
    payload = {
        "power": powers,
        "type": res_type,
        "m_choose": m_choose,
        "authority": 1,
        "percool_time": 0,
        "end_time": 3600,
    }
    return [("SEND", 38815, proto_schema.encode_by_id(38815, payload))]


def _handle_18816_weimianfs_signup(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(18816, body) if body else {}
    m_choose = int(req.get("m_choose", 1) or 1)

    def _mutate(state: dict[str, Any]) -> tuple[bool, None]:
        fs = _ensure_feisheng(state)
        fs["signed"] = 1
        fs["personal_choice"] = m_choose
        fs["weimianfs_rank"] = max(1, int(fs.get("weimianfs_rank", 50) or 50) - 5)
        return True, None

    _with_locked_state(sess.uid, _mutate)
    return [("SEND", 38816, proto_schema.encode_by_id(38816, {"server_id": 1001, "m_choose": m_choose}))]


def _handle_18817_weimian_signup_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(18817, body) if body else {}
    op_type = int(req["type"]) if "type" in req and req.get("type") is not None else 1
    state = player_state.load_player(sess.uid)
    m_choose = int(_dict_ro(state, "feisheng").get("personal_choice", 1) or 1)
    return [("SEND", 38817, proto_schema.encode_by_id(38817, {"m_choose": m_choose, "type": op_type}))]


def _handle_18818_feisheng_day_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(18818, body) if body else {}
    get_day = int(req.get("get", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[str, list[tuple[int, int]]]]:
        fs = _ensure_feisheng(state)
        awards: list[tuple[int, int]] = []
        dirty = False
        if 1 <= get_day <= 7:
            prev_day = int(fs.get("fly_day", 0) or 0)
            if get_day > prev_day:
                fs["fly_day"] = get_day
                dirty = True
            if str(get_day) not in fs["fly_claimed"]:
                fs["fly_claimed"].append(str(get_day))
                awards = [(200000002, 2000), (200000003, 30)]
                for ac, av in awards:
                    player_state._add_award_to_state(state, ac, av)
                dirty = True
        cur_day = max(1, int(fs.get("fly_day", 0) or 0))
        claimed_set = set(str(x) for x in fs.get("fly_claimed", []))
        state_str = "_".join(f"{d}#{2 if str(d) in claimed_set else (1 if d <= cur_day else 0)}" for d in (1, 2, 3))
        return dirty, (state_str, awards)

    state, (state_str, awards) = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    packets.append(("SEND", 38818, proto_schema.encode_by_id(38818, {"state": state_str})))
    return packets


def _handle_18819_fly_force_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(18819, body) if body else {}
    msg_val = int(req.get("msg", 1) or 1)

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        fs = _ensure_feisheng(state)
        dirty = False
        if msg_val >= 2:
            cur_flv = int(fs.get("force_lv", 1) or 1)
            if cur_flv < 50 and player_state.modify_currency(state, 200000002, -5000):
                fs["force_lv"] = cur_flv + 1
                player_state.recompute_all_powers(state, include_talents_poten=True)
                dirty = True
        return dirty, int(fs.get("force_lv", 1) or 1)

    state, force_lv = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if msg_val >= 2:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(
        (
            "SEND",
            38819,
            proto_schema.encode_by_id(
                38819,
                {
                    "timer": 0,
                    "info": [
                        {"key": "1", "value": "禅", "value1": str(force_lv)},
                        {"key": "2", "value": "魔", "value1": "1"},
                    ],
                },
            ),
        )
    )
    return packets


# ---------------------------------------------------------------------------
# Wave 7B: 万界激斗全系 (16301..16314, 16316..16318)
# ---------------------------------------------------------------------------


def _ensure_wanjie(state: dict[str, Any]) -> dict[str, Any]:
    wj = state.setdefault("wanjie", {})
    wj.setdefault("show_cid", 0)
    if not isinstance(wj.get("cheers"), list):
        wj["cheers"] = []
    if not isinstance(wj.get("tasks_claimed"), list):
        wj["tasks_claimed"] = []
    if not isinstance(wj.get("exchanged"), dict):
        wj["exchanged"] = {}
    if not isinstance(wj.get("gifts_claimed"), list):
        wj["gifts_claimed"] = []
    wj.setdefault("uses", 0)
    wj.setdefault("rank", 50)
    wj.setdefault("score", 1000)
    if not isinstance(wj.get("records"), list):
        wj["records"] = []
    return wj


def _jidou_player_entry(
    state: dict[str, Any],
    info_type: int = 1,
    rank: int = 1,
    is_self: bool = False,
) -> dict[str, Any]:
    role = state.get("role") or {}
    guild = state.get("guild") or {}
    team1 = (state.get("teams") or {}).get("1") or {}
    wj = state.get("wanjie") or {}
    combat = int(team1.get("combat", 100000) or 100000)
    if is_self:
        pid = str(role.get("uid", state.get("uid", "1001")))
        name = str(role.get("role_name") or role.get("name") or "天命妖师")
        score = int(wj.get("score", 1000) or 1000)
        cid = int(wj.get("show_cid", 0) or 12020812)
        if cid <= 0:
            cid = 12020812
    else:
        pid = f"wj_npc_{rank}"
        name = "万界守将" if rank == 1 else f"万界宗师{rank}"
        score = max(1000, 2000 - rank * 50)
        cid = 12020812
    return {
        "type": info_type,
        "guild_power": str(combat),
        "guild_cid": cid,
        "name": name,
        "guild_id": str(guild.get("id", "1001") or "1001"),
        "guildname": str(guild.get("name", "山海仙盟") or "山海仙盟"),
        "guild_score": score,
        "cut_score": 100,
        "skill_num": 3,
        "counts": 5,
        "playerid": pid,
        "cid": cid,
        "server": 1,
        "power": str(combat),
        "module_id": 60200001,
        "score": score,
        "rank": rank,
        "hight_power": combat,
        "new_power": str(combat),
    }


def _jidou_family_entry(state: dict[str, Any], info_type: int = 1, rank: int = 1) -> dict[str, Any]:
    guild = state.get("guild") or {}
    team1 = (state.get("teams") or {}).get("1") or {}
    wj = state.get("wanjie") or {}
    combat = int(team1.get("combat", 100000) or 100000)
    return {
        "type": info_type,
        "guild_power": str(combat * 3),
        "guild_cid": 12020812,
        "name": "青丘盟主" if rank > 1 else str((state.get("role") or {}).get("role_name") or (state.get("role") or {}).get("name") or "天命妖师"),
        "guild_id": str(guild.get("id", "1001") or "1001") if rank == 1 else f"g_{2000 + rank}",
        "guildname": str(guild.get("name", "山海仙盟") or "山海仙盟") if rank == 1 else f"太虚仙宗{rank}",
        "guild_score": int(wj.get("score", 1000) or 1000) + (5 - rank) * 200,
        "cut_score": 100,
        "skill_num": 3,
        "counts": 5,
        "playerid": f"leader_{rank}",
        "cid": 12020812,
        "server": rank,
        "power": str(combat),
        "module_id": 60200001,
        "score": int(wj.get("score", 1000) or 1000),
        "rank": rank,
        "hight_power": combat,
        "new_power": str(combat),
    }


def _wanjie_task_payload(state: dict[str, Any]) -> dict[str, str]:
    wj = state.get("wanjie") or {}
    claimed = set(str(x) for x in (wj.get("tasks_claimed") or []))
    state_str = "_".join(f"{i}#1#{2 if str(i) in claimed else 1}" for i in (1, 2, 3))
    active_str = "_".join(f"{i}#10#{2 if f'active_{i}' in claimed else 1}" for i in (1, 2))
    return {"state": state_str, "active": active_str}


def _wanjie_exchange_payload(state: dict[str, Any]) -> dict[str, str]:
    wj = state.get("wanjie") or {}
    ex = wj.get("exchanged") or {}
    entries = [f"{i}#{max(0, 5 - int(ex.get(str(i), 0) or 0))}" for i in (1, 2, 3)]
    return {"infos": "_".join(entries)}


def _wanjie_gift_payload(state: dict[str, Any], msg_val: int = 0) -> dict[str, Any]:
    wj = state.get("wanjie") or {}
    claimed = set(str(x) for x in (wj.get("gifts_claimed") or []))
    info_str = "_".join(f"{i}#{0 if str(i) in claimed else 1}" for i in (1, 2, 3))
    return {"info": info_str, "msg": msg_val}


def _handle_16301_wanjie_jidou_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16301, body) if body else {}
    req_type = int(req.get("type", 1) or 1)

    def _mutate(state: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        wj = _ensure_wanjie(state)
        dirty = False
        if req_type == 2 and "self" not in wj["cheers"]:
            wj["cheers"].append("self")
            dirty = True
        role = state.get("role") or {}
        guild = state.get("guild") or {}
        team1 = (state.get("teams") or {}).get("1") or {}
        combat = int(team1.get("combat", 100000) or 100000)
        payload = {
            "endtimer": 3600,
            "state": 3,
            "zhuwei": len(wj["cheers"]) + 1,
            "combat": combat,
            "can_in": 1,
            "is_zw": 1 if wj["cheers"] else 0,
            "guild_power": str(combat),
            "family_name": str(guild.get("name", "山海仙盟") or "山海仙盟"),
            "guild_id": str(guild.get("id", role.get("guild_id", "1001")) or "1001"),
        }
        return dirty, payload

    _state, payload = _with_locked_state(sess.uid, _mutate)
    return [("SEND", 36301, proto_schema.encode_by_id(36301, payload))]


def _handle_16302_wanjie_jidou_show(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    wj = state.get("wanjie") or {}
    uses = int(wj.get("uses", 0) or 0)
    payload = {
        "free_time": 3,
        "server_list": "1#2",
        "fightnum": 5 + uses,
        "myrank": int(wj.get("rank", 50) or 50),
        "mycounts": int(wj.get("score", 1000) or 1000),
        "skill_list": "本地道君#劲敌#120",
    }
    return [("SEND", 36302, proto_schema.encode_by_id(36302, payload))]


def _handle_16303_wanjie_jidou_zhuwei_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    players = [_jidou_player_entry(state, info_type=1, rank=1, is_self=True), _jidou_player_entry(state, info_type=1, rank=2)]
    return [("SEND", 36303, proto_schema.encode_by_id(36303, {"players": players}))]


def _handle_16304_wanjie_jidou_fight_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    wj = state.get("wanjie") or {}
    return [("SEND", 36304, proto_schema.encode_by_id(36304, {"type": int(wj.get("fight_state", 1) or 1)}))]


def _handle_16305_wanjie_jidou_fight_mate(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16305, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    return [
        (
            "SEND",
            36305,
            proto_schema.encode_by_id(
                36305,
                {"suc": 1, "player": _jidou_player_entry(state, info_type=req_type, rank=2)},
            ),
        )
    ]


def _handle_16306_wanjie_jidou_change(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16306, body) if body else {}
    show_cid = int(req.get("id", 0) or 0) or 12020812

    def _mutate(state: dict[str, Any]) -> tuple[bool, int]:
        wj = _ensure_wanjie(state)
        wj["show_cid"] = show_cid
        player_state.recompute_all_powers(state, include_talents_poten=True)
        return True, show_cid

    state, saved_cid = _with_locked_state(sess.uid, _mutate)
    return [
        *handlers.push_full_sync(state, kind="PUSH"),
        ("SEND", 36306, proto_schema.encode_by_id(36306, {"suc": 1, "id": saved_cid})),
    ]


def _run_wanjie_battle(
    state: dict[str, Any],
    battle_id: int,
    rname: str,
    score_delta: int,
    awards: list[tuple[int, int]],
    pktype: int,
) -> dict[str, Any]:
    wj = _ensure_wanjie(state)
    battle_pkt = battle_engine.solve_generic_battle(
        state,
        enemy_cids=[12020812, 12010105],
        fight_type=407,
        battle_id=battle_id,
        rname=rname,
        awards=awards,
        guarantee_win=True,
    )
    vid = battle_engine.record_battle_video(state, battle_pkt)
    battle_pkt["uid"] = vid
    wj["score"] = int(wj.get("score", 1000) or 1000) + score_delta
    wj["rank"] = max(1, int(wj.get("rank", 50) or 50) - 2)
    wj["records"].append(
        {
            "mvid": vid,
            "timer": int(time.time()),
            "enemy_name": rname,
            "enemy_cid": "12020812",
            "pktype": pktype,
            "result": 1,
        }
    )
    if len(wj["records"]) > 20:
        del wj["records"][:-20]
    for ac, av in awards:
        player_state._add_award_to_state(state, ac, av)
    player_state.recompute_all_powers(state, include_talents_poten=True)
    return battle_pkt


def _wanjie_fights_remaining(wj: dict[str, Any]) -> int:
    today_str = time.strftime("%Y-%m-%d")
    used = int(wj.get("fights_used", 0) or 0) if str(wj.get("fight_date", "")) == today_str else 0
    return max(0, 5 + int(wj.get("uses", 0) or 0) - used)


def _handle_16307_wanjie_jidou_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16307, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    raw_pid = str(req.get("playerid", "") or "").strip()
    is_view_query = req_type == 1 and not raw_pid
    enemy_pid = raw_pid or "wj_npc_2"

    today_str = time.strftime("%Y-%m-%d")
    if is_view_query:
        def _query_reset(state: dict[str, Any]) -> tuple[bool, None]:
            wj = _ensure_wanjie(state)
            if str(wj.get("fight_date", "")) != today_str and int(wj.get("fights_used", 0) or 0) != 0:
                wj["fight_date"] = today_str
                wj["fights_used"] = 0
                return True, None
            return False, None

        state, _ = _with_locked_state(sess.uid, _query_reset)
        battle_pkt = None
        awards: list[tuple[int, int]] = []
    else:
        def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[dict[str, Any] | None, list[tuple[int, int]]]]:
            wj = _ensure_wanjie(state)
            if str(wj.get("fight_date", "")) != today_str:
                wj["fight_date"] = today_str
                wj["fights_used"] = 0
            if _wanjie_fights_remaining(wj) <= 0:
                return False, (None, [])
            wj["fights_used"] = int(wj.get("fights_used", 0) or 0) + 1
            awards_loc = [(200000002, 30000), (200000009, 12000), (201000002, 25), (200000003, 50)]
            battle_pkt_loc = _run_wanjie_battle(state, 407016307, "万界激斗对手", 150, awards_loc, pktype=req_type)
            return True, (battle_pkt_loc, awards_loc)

        state, (battle_pkt, awards) = _with_locked_state(sess.uid, _mutate)

    team1 = (state.get("teams") or {}).get("1") or {}
    role = state.get("role") or {}
    wj_now = state.get("wanjie") or {}
    combat_str = str(int(team1.get("combat", 100000) or 100000))
    # Match WjjdCache.guidePlayer keys populated by rank 111 (role_name / rival names)
    display_name = str(role.get("role_name") or role.get("name") or "本地道君")
    enemy_players = [
        _jidou_player_entry(state, info_type=req_type, rank=1, is_self=False),
        _jidou_player_entry(state, info_type=req_type, rank=2, is_self=False),
        _jidou_player_entry(state, info_type=req_type, rank=3, is_self=False),
    ]
    used_today = int(wj_now.get("fights_used", 0) or 0) if str(wj_now.get("fight_date", "")) == today_str else 0
    fight_res = {
        "players": enemy_players,
        "player_num": len(enemy_players),
        "skill_num": used_today,
        "name": display_name,
        "domain": 1,
        "buff_id": int(wj_now.get("buff_id", 10) or 10),
        "guild_cid": 12020812,
        "my_combat": combat_str,
        "curr_combat": combat_str,
    }
    if battle_pkt is None:
        return [("SEND", 36307, proto_schema.encode_by_id(36307, fight_res))]
    return [
        ("SEND", 50001, proto_schema.encode_by_id(50001, battle_pkt)),
        *handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"),
        ("SEND", 36307, proto_schema.encode_by_id(36307, fight_res)),
    ]


def _handle_16308_wanjie_task(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16308, body) if body else {}
    op_type = int(req.get("type", 0) or 0)
    task_id = int(req.get("id", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[tuple[int, int]]]:
        wj = _ensure_wanjie(state)
        awards: list[tuple[int, int]] = []
        dirty = False
        if op_type in (1, 2) and 1 <= task_id <= 10:
            key = f"active_{task_id}" if op_type == 2 else str(task_id)
            if key not in wj["tasks_claimed"]:
                wj["tasks_claimed"].append(key)
                awards = [(200000002, 3000), (200000003, 50)]
                for ac, av in awards:
                    player_state._add_award_to_state(state, ac, av)
                dirty = True
        return dirty, awards

    state, awards = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    packets.append(("SEND", 36308, proto_schema.encode_by_id(36308, _wanjie_task_payload(state))))
    return packets


def _handle_16309_wanjie_exchange(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16309, body) if body else {}
    ex = req.get("exchange") or {}
    ex_key = str(ex.get("key", "0") or "0")
    ex_cnt = int(ex.get("value", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[tuple[int, int]]]:
        wj = _ensure_wanjie(state)
        awards: list[tuple[int, int]] = []
        dirty = False
        if ex_key != "0" and ex_cnt > 0:
            if ex_key not in wj["exchanged"] and len(wj["exchanged"]) >= 10:
                return False, []
            prev_cnt = int(wj["exchanged"].get(ex_key, 0) or 0)
            max_limit = 10
            actual = min(ex_cnt, max(0, max_limit - prev_cnt))
            if actual <= 0:
                return False, []
            if not player_state.modify_currency(state, 200000002, -1000 * actual):
                return False, []
            wj["exchanged"][ex_key] = prev_cnt + actual
            awards = [(201000002, 5 * actual)]
            for ac, av in awards:
                player_state._add_award_to_state(state, ac, av)
            player_state.recompute_all_powers(state, include_talents_poten=True)
            dirty = True
        return dirty, awards

    state, awards = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    packets.append(("SEND", 36309, proto_schema.encode_by_id(36309, _wanjie_exchange_payload(state))))
    return packets


def _resolve_wanjie_free_gift_awards(gift_id: int) -> list[tuple[int, int]] | None:
    """Validate 16310 gift_id: allow legacy slots 1..5 or free-tier (money<=0) rechargeConfig IDs."""
    if 1 <= gift_id <= 5:
        return [(200000003, 100), (201000002, 5)]
    rc = config_loader.get_table("rechargeConfig") or {}
    row = rc.get(str(gift_id))
    if not isinstance(row, dict):
        return None
    raw_money = float(row.get("money", 0) or 0)
    raw_wx = float(row.get("money_wx", raw_money) or 0)
    if raw_money > 0 or raw_wx > 0:
        return None
    awards: list[tuple[int, int]] = []
    jade = int(row.get("award", 0) or 0)
    if jade > 0:
        awards.append((200000003, jade))
    for pr in row.get("props") or []:
        if isinstance(pr, (list, tuple)) and len(pr) >= 2 and int(pr[1]) > 0:
            awards.append((int(pr[0]), int(pr[1])))
    return awards if awards else [(200000003, 100), (201000002, 5)]


def _handle_16310_wanjie_gift(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16310, body) if body else {}
    msg_val = int(req.get("msg", 0) or 0)
    gift_id = int(req.get("id", 0) or 0)

    def _mutate(state: dict[str, Any]) -> tuple[bool, list[tuple[int, int]]]:
        wj = _ensure_wanjie(state)
        awards: list[tuple[int, int]] = []
        dirty = False
        if msg_val >= 1 and gift_id > 0:
            gift_awards = _resolve_wanjie_free_gift_awards(gift_id)
            if gift_awards is not None:
                g_str = str(gift_id)
                if g_str not in wj["gifts_claimed"]:
                    wj["gifts_claimed"].append(g_str)
                    awards = list(gift_awards)
                    for ac, av in awards:
                        player_state._add_award_to_state(state, ac, av)
                    dirty = True
        return dirty, awards

    state, awards = _with_locked_state(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    packets.append(("SEND", 36310, proto_schema.encode_by_id(36310, _wanjie_gift_payload(state, msg_val))))
    return packets


def _handle_16311_wanjie_jidou_family(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16311, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    families = [_jidou_family_entry(state, info_type=req_type, rank=1), _jidou_family_entry(state, info_type=req_type, rank=2)]
    return [("SEND", 36311, proto_schema.encode_by_id(36311, {"type": req_type, "families": families}))]


def _handle_16312_wanjie_jidou_family_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16312, body) if body else {}
    guild_id = str(req.get("guild_id", "") or "g_2002")

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[dict[str, Any] | None, list[tuple[int, int]]]]:
        wj = _ensure_wanjie(state)
        today_str = time.strftime("%Y-%m-%d")
        if str(wj.get("fight_date", "")) != today_str:
            wj["fight_date"] = today_str
            wj["fights_used"] = 0
        if _wanjie_fights_remaining(wj) <= 0:
            return False, (None, [])
        wj["fights_used"] = int(wj.get("fights_used", 0) or 0) + 1
        awards = [(200000002, 8000), (201000002, 8)]
        battle_pkt = _run_wanjie_battle(state, 407016312, f"万界宗族{guild_id}", 250, awards, pktype=2)
        return True, (battle_pkt, awards)

    state, (battle_pkt, awards) = _with_locked_state(sess.uid, _mutate)
    if battle_pkt is None:
        return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 16312, "success": 0}))]
    return [
        ("SEND", 50001, proto_schema.encode_by_id(50001, battle_pkt)),
        *handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 16312, "success": 1})),
    ]


def _handle_16313_wanjie_jidou_report(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16313, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    families = [_jidou_family_entry(state, info_type=req_type, rank=1), _jidou_family_entry(state, info_type=req_type, rank=2)]
    return [("SEND", 36313, proto_schema.encode_by_id(36313, {"type": req_type, "families": families}))]


def _handle_16314_wanjie_jidou_rank(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    wj = state.get("wanjie") or {}
    my_rank = int(wj.get("rank", 50) or 50)
    players = [_jidou_player_entry(state, info_type=1, rank=1), _jidou_player_entry(state, info_type=1, rank=my_rank, is_self=True)]
    return [("SEND", 36314, proto_schema.encode_by_id(36314, {"players": players}))]


def _handle_16316_wanjie_jidou_use(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16316, body) if body else {}
    cid_val = int(req.get("cid", 0) or 0)
    raw_num = int(req.get("num", 1) if "num" in req and req.get("num") is not None else 1)

    def _mutate(state: dict[str, Any]) -> tuple[bool, tuple[int, int]]:
        wj = _ensure_wanjie(state)
        cur_uses = int(wj.get("uses", 0) or 0)
        if cid_val <= 0 or raw_num <= 0 or raw_num > 10 or cur_uses + raw_num > 20:
            return False, (0, 5 + cur_uses)
        if not player_state.consume_item(state, cid=cid_val, count=raw_num):
            return False, (0, 5 + cur_uses)
        wj["uses"] = cur_uses + raw_num
        return True, (1, 5 + wj["uses"])

    _state, (suc, fightnum) = _with_locked_state(sess.uid, _mutate)
    return [("SEND", 36316, proto_schema.encode_by_id(36316, {"suc": suc, "fightnum": fightnum}))]


def _handle_16317_wanjie_jidou_jilu(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    wj = state.get("wanjie") or {}
    records = list(wj.get("records") or [])
    report_list: list[dict[str, Any]] = []
    for idx, rec in enumerate(records, 1):
        if not isinstance(rec, dict):
            continue
        report_list.append(
            {
                "emydata": {
                    "playid": f"wj_emy_{idx}",
                    "playlevel": 60,
                    "playnum": 1,
                    "counts": 1,
                    "name": str(rec.get("enemy_name", "万界对手")),
                    "cid": str(rec.get("enemy_cid", "12020812")),
                    "rank": idx,
                    "modelid": "60200001",
                },
                "mvid": str(rec.get("mvid", f"wj_{idx}")),
                "timer": int(rec.get("timer", 0) or 0),
                "lownum": 1,
                "pktype": int(rec.get("pktype", 1) or 1),
                "result": int(rec.get("result", 1) or 1),
            }
        )
    if not report_list:
        report_list.append(
            {
                "emydata": {
                    "playid": "wj_emy_1",
                    "playlevel": 60,
                    "playnum": 1,
                    "counts": 1,
                    "name": "万界守将",
                    "cid": "12020812",
                    "rank": 1,
                    "modelid": "60200001",
                },
                "mvid": "wj_default_1",
                "timer": int(time.time()),
                "lownum": 1,
                "pktype": 1,
                "result": 1,
            }
        )
    return [("SEND", 36317, proto_schema.encode_by_id(36317, {"suc": 1, "report_list": report_list}))]


def _handle_16318_wanjie_jidou_pipei(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16318, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    return [
        (
            "SEND",
            36318,
            proto_schema.encode_by_id(
                36318,
                {"suc": 1, "family": [_jidou_family_entry(state, info_type=req_type, rank=2)]},
            ),
        )
    ]


def register(handlers_dict: dict[int, Any]) -> None:
    """Register all Synthesis / Rebirth / Rollback / Sacrifice handlers into ``handlers_dict``."""
    handlers_dict.update(
        {
            10701: _handle_10701_hecheng,
            10702: _handle_10702_hecheng_times,
            10703: _handle_10703_hecheng_select,
            10704: _handle_10704_hecheng_change,
            10705: _handle_10705_hecheng_red,
            10706: _handle_10706_hecheng_red_select,
            10707: _handle_10707_hecheng_material,
            10708: _handle_10708_xianj_send,
            10709: _handle_10709_chuanc_send,
            10710: _handle_10710_myth,
            10711: _handle_10711_myth_up,
            10712: _handle_10712_tuns_yijian,
            10713: _handle_10713_artifact_onekey,
            11564: _handle_11564_robot_power,
            11565: _handle_11565_hero_module_change,
            16301: _handle_16301_wanjie_jidou_info,
            16302: _handle_16302_wanjie_jidou_show,
            16303: _handle_16303_wanjie_jidou_zhuwei_info,
            16304: _handle_16304_wanjie_jidou_fight_info,
            16305: _handle_16305_wanjie_jidou_fight_mate,
            16306: _handle_16306_wanjie_jidou_change,
            16307: _handle_16307_wanjie_jidou_fight,
            16308: _handle_16308_wanjie_task,
            16309: _handle_16309_wanjie_exchange,
            16310: _handle_16310_wanjie_gift,
            16311: _handle_16311_wanjie_jidou_family,
            16312: _handle_16312_wanjie_jidou_family_fight,
            16313: _handle_16313_wanjie_jidou_report,
            16314: _handle_16314_wanjie_jidou_rank,
            16316: _handle_16316_wanjie_jidou_use,
            16317: _handle_16317_wanjie_jidou_jilu,
            16318: _handle_16318_wanjie_jidou_pipei,
            17401: _handle_17401_battle_simulator_info,
            17402: _handle_17402_battle_simulator_fight,
            17403: _handle_17403_battle_simulator_item,
            17404: _handle_17404_battle_simulator_shenqi,
            17405: _handle_17405_tongzi_info,
            18801: _handle_18801_feisheng_signup_info,
            18802: _handle_18802_feisheng_signup_submit,
            18804: _handle_18804_taichu_send,
            18805: _handle_18805_taichu_type_data_send,
            18806: _handle_18806_taichu_challge_send,
            18807: _handle_18807_fly_everyday_award,
            18808: _handle_18808_fly_everyday_get,
            18811: _handle_18811_fly_signup_info,
            18812: _handle_18812_fly_signup,
            18813: _handle_18813_feisheng_intro,
            18814: _handle_18814_weimianfs_rank,
            18815: _handle_18815_weimianfs_power,
            18816: _handle_18816_weimianfs_signup,
            18817: _handle_18817_weimian_signup_info,
            18818: _handle_18818_feisheng_day_info,
            18819: _handle_18819_fly_force_info,
            19001: _handle_19001_test_fight,
            19002: _handle_19002_test_bag,
            19003: _handle_19003_super_gm,
        }
    )
