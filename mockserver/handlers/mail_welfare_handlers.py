"""DianJin (touch gold), Mail, and Charge/Gift/Privilege/VIP handlers for 山海经 mock server."""

from __future__ import annotations

import copy
import math
import os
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

import config_loader
import handlers
import player_state
import proto_schema


def _grant_award(state: dict[str, Any], cid: int, count: int) -> bool:
    cid_int = int(cid)
    qty = max(1, int(count))
    partner_cfg = config_loader.get_table("partnerConfig")
    if str(cid_int) in partner_cfg:
        for _ in range(qty):
            player_state.add_partner(state, cid_int, level=1, star=0)
        return True
    player_state._add_award_to_state(state, cid_int, qty)
    return False


# ---------- 11201 / 11202 DianJin (聚灵宝树) ----------

def _dianjin_gear_limits() -> dict[str, int]:
    charge_wf = (config_loader.get_table("welfareConfig") or {}).get("charge", {})
    gears = charge_wf.get("gear") or {}
    out: dict[str, int] = {}
    for k in ("1", "2", "3"):
        g = gears.get(k) or {}
        out[k] = int(g.get("time_open", g.get("time_normal", 3)) or 3)
    return out


def _dianjin_remaining(state: dict[str, Any]) -> dict[str, int]:
    dj = state.get("dianjin") or {}
    used_map = dj.get("used_gears") or {}
    limits = _dianjin_gear_limits()
    out: dict[str, int] = {}
    for k, lim in limits.items():
        if k == "1" and "1" not in used_map and int(dj.get("used_free", 0) or 0) > 0:
            used = int(dj.get("used_free", 0) or 0)
        else:
            used = int(used_map.get(k, 0) or 0)
        out[k] = max(0, lim - used)
    return out


def _dianjin_next_reset_seconds() -> int:
    charge_wf = (config_loader.get_table("welfareConfig") or {}).get("charge", {})
    hours = sorted(int(h) for h in (charge_wf.get("time_reset") or ["0", "9", "19"]) if str(h).isdigit())
    now_lt = time.localtime()
    cur_sec = now_lt.tm_hour * 3600 + now_lt.tm_min * 60 + now_lt.tm_sec
    for h in hours:
        t_sec = h * 3600
        if t_sec > cur_sec:
            return t_sec - cur_sec
    return max(60, 86400 - cur_sec + (hours[0] * 3600 if hours else 0))


def _handle_11201_dianjin_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(11201, body) if body else {}
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    rem = _dianjin_remaining(state)
    dj_list = [(k, rem[k]) for k in ("1", "2", "3")]
    return [
        (
            "SEND",
            31201,
            proto_schema.encode_by_id(
                31201, {"dj_list": dj_list, "remain": _dianjin_next_reset_seconds()}
            ),
        )
    ]


def _handle_11202_dianjin_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11202, body) if body else {}
    gear_key = str(req.get("uid", "1") or "1")
    charge_wf = (config_loader.get_table("welfareConfig") or {}).get("charge", {})
    gear_cfg = (charge_wf.get("gear") or {}).get(gear_key)
    level_cfg = config_loader.get_table("levelConfig")
    meta: dict[str, Any] = {"ok": False, "new_rem": 0, "awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(state)
        if not isinstance(gear_cfg, dict):
            return
        rem_map = _dianjin_remaining(state)
        cur_rem = rem_map.get(gear_key, 0)
        if cur_rem <= 0:
            meta["new_rem"] = 0
            return

        cost = gear_cfg.get("cost") or [200000003, 0]
        cost_cid, cost_amt = int(cost[0]), int(cost[1])
        if cost_amt > 0:
            if not player_state.modify_currency(state, cost_cid, -cost_amt):
                meta["new_rem"] = cur_rem
                return

        dj = state.setdefault("dianjin", {})
        used_map = dj.setdefault("used_gears", {})
        if gear_key == "1":
            dj["used_free"] = int(dj.get("used_free", 0) or 0) + 1
            used_map["1"] = dj["used_free"]
        else:
            used_map[gear_key] = int(used_map.get(gear_key, 0) or 0) + 1
            dj["used_diamond"] = int(dj.get("used_diamond", 0) or 0) + cost_amt

        role = state.get("role") or {}
        lv_str = str(int(role.get("level", 1) or 1))
        vip_lv = int(role.get("vip_level", 0) or 0)
        lv_row = level_cfg.get(lv_str) or level_cfg.get("1") or {}
        base_award = lv_row.get(f"award_gear_{gear_key}") or [200000002, 10000]
        vip_adds = charge_wf.get("vip_addition") or [1]
        vip_mult = float(vip_adds[min(vip_lv, len(vip_adds) - 1)])

        aw_cid = int(base_award[0])
        aw_amt = max(1, int(round(int(base_award[1]) * vip_mult)))
        _grant_award(state, aw_cid, aw_amt)
        player_state.ensure_tasks_daily_reset(state)
        dp = state.setdefault("tasks", {}).setdefault("daily_progress", {})
        dp["dianjin"] = int(dp.get("dianjin", 0) or 0) + 1
        meta["ok"] = True
        meta["new_rem"] = max(0, cur_rem - 1)
        meta["awards"].append((aw_cid, aw_amt))

    if not isinstance(gear_cfg, dict):
        return [("SEND", 31202, proto_schema.encode_by_id(31202, {"info": (gear_key, 0)}))]

    state = player_state.mutate_player(sess.uid, _mutate)
    res = proto_schema.encode_by_id(
        31202, {"info": (gear_key, int(meta["new_rem"]))}
    )
    if not meta["ok"]:
        return [("SEND", 31202, res)]
    rem = _dianjin_remaining(state)
    dj_list = [(k, rem[k]) for k in ("1", "2", "3")]
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31202, res),
        (
            "PUSH",
            31201,
            proto_schema.encode_by_id(31201, {"dj_list": dj_list, "remain": _dianjin_next_reset_seconds()}),
        ),
    ]
    packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    return packets


# ---------- 10801 ~ 10806 Mail ----------

def _mail_to_proto(m: dict[str, Any], now: int) -> dict[str, Any]:
    uid = str(m.get("id", m.get("uid", "")))
    ts = _safe_int(m.get("time"), now) or now
    is_read = _safe_int(m.get("read"), 0) > 0
    raw_aw = m.get("awards")
    awards_raw = raw_aw if isinstance(raw_aw, list) else []
    is_got = _safe_int(m.get("got"), 0) > 0 or len(awards_raw) == 0
    awards = [
        (str(_safe_int(a.get("cid"), 0)), _safe_int(a.get("count"), 0))
        for a in awards_raw
        if isinstance(a, dict) and _safe_int(a.get("cid"), 0) > 0 and _safe_int(a.get("count"), 0) > 0
    ]
    return {
        "title": str(m.get("title", "")),
        "content": str(m.get("content", "")),
        "check_state": 2 if is_read else 1,
        "get_state": 2 if is_got else 1,
        "award": awards,
        "get_time": ts,
        "active_time": _safe_int(m.get("active_time"), ts + 7 * 86400),
        "type": _safe_int(m.get("type"), 1) or 1,
        "uid": uid,
        "significance": _safe_int(m.get("significance"), 1) or 1,
    }


def _mail_uid(m: dict[str, Any]) -> str:
    return str(m.get("id", m.get("uid", "")))


def _claim_mail_entry(state: dict[str, Any], m: dict[str, Any]) -> list[tuple[int, int]]:
    if int(m.get("got", 0) or 0) > 0:
        m["read"] = 1
        return []
    claimed: list[tuple[int, int]] = []
    for a in m.get("awards") or []:
        if isinstance(a, dict):
            cid = int(a.get("cid", 0) or 0)
            cnt = int(a.get("count", 0) or 0)
            if cid > 0 and cnt > 0:
                _grant_award(state, cid, cnt)
                claimed.append((cid, cnt))
    m["read"] = 1
    m["got"] = 1
    return claimed


def _handle_10801_mail_list(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(10801, body) if body else {}
    state = player_state.load_player(sess.uid)
    now = int(time.time())
    raw_mails = state.get("mails")
    mail_list = [_mail_to_proto(m, now) for m in (raw_mails if isinstance(raw_mails, list) else []) if isinstance(m, dict)]
    return [
        (
            "SEND",
            30801,
            proto_schema.encode_by_id(30801, {"mail_list": mail_list, "success": 1}),
        )
    ]


def _handle_10802_mail_del_read(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10802, body) if body else {}
    req_type = int(req.get("type", 0) or 0)
    now = int(time.time())

    meta_del = {"changed": False}

    def _mutate(state: dict[str, Any]) -> None:
        raw_mails = state.get("mails")
        mails_before = [m for m in raw_mails if isinstance(m, dict)] if isinstance(raw_mails, list) else []
        kept: list[dict[str, Any]] = []
        for m in mails_before:
            m_type = int(m.get("type", 1) or 1)
            is_read = int(m.get("read", 0) or 0) > 0
            has_unclaimed = bool(m.get("awards")) and int(m.get("got", 0) or 0) == 0
            matches_type = req_type == 0 or m_type == req_type
            if matches_type and is_read and not has_unclaimed:
                meta_del["changed"] = True
                continue
            kept.append(m)
        if meta_del["changed"]:
            state["mails"] = kept

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        _mutate(state)
        if meta_del["changed"]:
            player_state.save_player(sess.uid, state)
    mail_list = [_mail_to_proto(m, now) for m in (state.get("mails") or []) if isinstance(m, dict)]
    packets: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            30802,
            proto_schema.encode_by_id(
                30802, {"mail_list": mail_list, "success": 1, "type": req_type}
            ),
        )
    ]
    if meta_del["changed"]:
        packets.append(("PUSH", 30801, proto_schema.encode_by_id(30801, {"mail_list": mail_list, "success": 1})))
    return packets


def _handle_10803_mail_all_receive(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10803, body) if body else {}
    req_type = int(req.get("type", 0) or 0)
    awards: list[tuple[int, int]] = []
    changed = [False]

    def _mutate(state: dict[str, Any]) -> None:
        raw_mails = state.get("mails")
        if not isinstance(raw_mails, list):
            return
        for m in raw_mails:
            if not isinstance(m, dict):
                continue
            m_type = int(m.get("type", 1) or 1)
            if req_type in (1, 2) and m_type != req_type:
                continue
            was_read = int(m.get("read", 0) or 0)
            was_got = int(m.get("got", 0) or 0)
            got_now = _claim_mail_entry(state, m)
            if got_now or int(m.get("read", 0) or 0) != was_read or int(m.get("got", 0) or 0) != was_got:
                changed[0] = True
            awards.extend(got_now)

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        _mutate(state)
        if changed[0]:
            player_state.save_player(sess.uid, state)
    now = int(time.time())
    mail_list = [_mail_to_proto(m, now) for m in (state.get("mails") or []) if isinstance(m, dict)]
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    packets.extend(
        [
            ("SEND", 30803, proto_schema.encode_by_id(30803, {"success": 1, "type": req_type})),
            ("PUSH", 30801, proto_schema.encode_by_id(30801, {"mail_list": mail_list, "success": 1})),
        ]
    )
    return packets


def _handle_10804_mail_receive(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10804, body) if body else {}
    uid = str(req.get("uid", "") or "")
    awards: list[tuple[int, int]] = []
    changed = [False]

    def _mutate(state: dict[str, Any]) -> None:
        raw_mails = state.get("mails")
        if not isinstance(raw_mails, list):
            return
        for m in raw_mails:
            if isinstance(m, dict) and _mail_uid(m) == uid:
                was_read = int(m.get("read", 0) or 0)
                was_got = int(m.get("got", 0) or 0)
                got_now = _claim_mail_entry(state, m)
                if got_now or int(m.get("read", 0) or 0) != was_read or int(m.get("got", 0) or 0) != was_got:
                    changed[0] = True
                awards.extend(got_now)
                break

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        _mutate(state)
        if changed[0]:
            player_state.save_player(sess.uid, state)
    now = int(time.time())
    mail_list = [_mail_to_proto(m, now) for m in (state.get("mails") or []) if isinstance(m, dict)]
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    packets.extend(
        [
            ("SEND", 30804, proto_schema.encode_by_id(30804, {"uid": uid})),
            ("PUSH", 30801, proto_schema.encode_by_id(30801, {"mail_list": mail_list, "success": 1})),
        ]
    )
    return packets


def _handle_10805_mail_delete(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10805, body) if body else {}
    uid = str(req.get("uid", "") or "")
    deleted = [False]

    def _mutate(state: dict[str, Any]) -> None:
        raw_mails = state.get("mails")
        if not isinstance(raw_mails, list):
            return
        kept: list[dict[str, Any]] = []
        for m in raw_mails:
            if not isinstance(m, dict):
                continue
            if _mail_uid(m) == uid:
                has_unclaimed = bool(m.get("awards")) and int(m.get("got", 0) or 0) == 0
                if has_unclaimed:
                    kept.append(m)
                else:
                    deleted[0] = True
                continue
            kept.append(m)
        if deleted[0]:
            state["mails"] = kept

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        _mutate(state)
        if deleted[0]:
            player_state.save_player(sess.uid, state)
    now = int(time.time())
    if deleted[0]:
        return [("SEND", 30805, proto_schema.encode_by_id(30805, {"uid": uid}))]
    # Do not emit 30805 when deletion is blocked (unclaimed attachments) so client won't show fake "删除成功"
    mail_list = [_mail_to_proto(m, now) for m in (state.get("mails") or []) if isinstance(m, dict)]
    return [("PUSH", 30801, proto_schema.encode_by_id(30801, {"mail_list": mail_list, "success": 1}))]


def _handle_10806_mail_read(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10806, body) if body else {}
    uid = str(req.get("uid", "") or "")
    cur = player_state.load_player(sess.uid)
    raw_mails = cur.get("mails")
    needs_mark = any(
        isinstance(m, dict) and _mail_uid(m) == uid and _safe_int(m.get("read"), 0) == 0
        for m in (raw_mails if isinstance(raw_mails, list) else [])
    )
    if not needs_mark:
        return [("SEND", 30806, proto_schema.encode_by_id(30806, {"uid": uid}))]

    def _mutate(state: dict[str, Any]) -> None:
        for m in state.get("mails") or []:
            if _mail_uid(m) == uid:
                m["read"] = 1
                break

    state = player_state.mutate_player(sess.uid, _mutate)
    now = int(time.time())
    mail_list = [_mail_to_proto(m, now) for m in (state.get("mails") or [])]
    return [
        ("SEND", 30806, proto_schema.encode_by_id(30806, {"uid": uid})),
        ("PUSH", 30801, proto_schema.encode_by_id(30801, {"mail_list": mail_list, "success": 1})),
    ]


# ---------- 11001 ~ 11011 & 11530 Charge / Gift / Tequan / VIP ----------

def _sync_vip_level_from_exp(state: dict[str, Any]) -> None:
    vip_cfg = config_loader.get_table("vipConfig")
    role = state.setdefault("role", {})
    cur_exp = int(role.get("vip_exp", 0) or 0)
    cur_lv = int(role.get("vip_level", 0) or 0)
    for k in sorted((int(x) for x in vip_cfg.keys() if str(x).isdigit())):
        need = int((vip_cfg[str(k)] or {}).get("exp", 0) or 0)
        if cur_exp >= need and k + 1 > cur_lv and str(k + 1) in vip_cfg:
            cur_lv = k + 1
    role["vip_level"] = cur_lv


_TEQUAN_FALLBACK_SHOP: dict[str, dict[str, Any]] = {
    "5": {
        "name": "神器天机特权礼包",
        "limit_type": 2,
        "limit": 1,
        "cost_type": 0,
        "cost": [200000003, 30],
        "recharge_id": 302,
        "day": 30,
        "award": [[200000003, 500], [200000002, 50000]],
    },
    "6": {
        "name": "珍宝阁特权礼包",
        "limit_type": 2,
        "limit": 1,
        "cost_type": 0,
        "cost": [200000003, 30],
        "recharge_id": 624,
        "day": 30,
        "award": [[200000003, 500], [200000002, 50000]],
    },
}


def _ensure_slot5_monthly_reset(state: dict[str, Any], *, read_only: bool = False) -> bool:
    """Monthly reset self-check for privilege slots 5 (rc=302) and 6 (rc=624) inside mail_welfare_handlers."""
    import datetime

    cur_month = datetime.date.today().strftime("%Y-%m")
    wf = state.get("welfare") if read_only else state.setdefault("welfare", {})
    if not isinstance(wf, dict):
        return False
    prev_slot5 = str(wf.get("slot5_reset_month", "") or "")
    prev_slot6 = str(wf.get("slot6_reset_month", "") or "")
    prev_wf_month = str(wf.get("last_reset_month", "") or "")
    changed = False
    wf_month_stale = bool(prev_wf_month and prev_wf_month != cur_month)
    if (prev_slot5 and prev_slot5 != cur_month) or wf_month_stale:
        if read_only:
            return True
        tq_bought = wf.get("tequan_bought")
        if isinstance(tq_bought, dict):
            tq_bought.pop("5", None)
        cb = wf.get("charge_bought")
        if isinstance(cb, dict):
            cb.pop("302", None)
        wf["slot5_reset_month"] = cur_month
        changed = True
    elif not prev_slot5 and not read_only:
        wf["slot5_reset_month"] = cur_month
        changed = True

    if (prev_slot6 and prev_slot6 != cur_month) or wf_month_stale:
        if read_only:
            return True
        tq_bought = wf.get("tequan_bought")
        if isinstance(tq_bought, dict):
            tq_bought.pop("6", None)
        cb = wf.get("charge_bought")
        if isinstance(cb, dict):
            cb.pop("624", None)
            cb.pop("125", None)
        wf["slot6_reset_month"] = cur_month
        changed = True
    elif not prev_slot6 and not read_only:
        wf["slot6_reset_month"] = cur_month
        changed = True

    return changed


def _resolve_libao_context(state: dict[str, Any]) -> dict[str, Any]:
    """Resolve 2026 welfareConfig['libao'] cycle grade, daily free gifts, and paid bag tiers."""
    libao_cfg = (config_loader.get_table("welfareConfig") or {}).get("libao", {}) or {}
    role = state.get("role") or {}
    open_day = max(1, int((role.get("open_day", 1) or 1)))
    server_id = int((role.get("server_id", 1) or 1))
    fs = state.get("feisheng") or {}
    fs_stage = int(fs.get("stage", fs.get("dlc_flag", 0)) or 0)
    use_fly = ((server_id // 100000) > 0 or fs_stage > 0) and isinstance(libao_cfg.get("gift_bag_fly"), dict)
    bags_map = (libao_cfg.get("gift_bag_fly") if use_fly else libao_cfg.get("gift_bag")) or {}
    day_ranges = (libao_cfg.get("cycle_day_fly") if use_fly else libao_cfg.get("cycle_day")) or []
    cycle_grade = "1"
    if isinstance(day_ranges, list):
        for idx, rng in enumerate(day_ranges, start=1):
            if isinstance(rng, (list, tuple)) and len(rng) >= 2:
                if int(rng[0] or 1) <= open_day <= int(rng[1] or 99999):
                    cycle_grade = str(idx)
                    break
    if cycle_grade not in bags_map and bags_map:
        cycle_grade = sorted(bags_map.keys(), key=lambda x: int(x) if str(x).isdigit() else 99)[0]
    cycle_bag = bags_map.get(cycle_grade) if isinstance(bags_map.get(cycle_grade), dict) else {}
    meirili_1 = libao_cfg.get("meirili") or cycle_bag.get("meirili") or {"limit": 1, "award": [203000004, 1]}
    meirili_2 = libao_cfg.get("meirili_2") or cycle_bag.get("meirili_2") or {"limit": 1, "award": [203000004, 1]}
    return {
        "libao_cfg": libao_cfg,
        "cycle_grade": str(cycle_grade),
        "cycle_bag": cycle_bag,
        "meirili_1": meirili_1,
        "meirili_2": meirili_2,
    }


def _iter_all_libao_daily_rc_ids(libao_cfg: dict[str, Any]) -> set[str]:
    """Return recharge IDs in welfareConfig['libao'] and ['libao_2'] with daily limit_type==1."""
    rc_tbl = config_loader.get_table("rechargeConfig") or {}
    out: set[str] = set()

    def _collect_daily(rid_val: Any) -> None:
        if rid_val is None:
            return
        rid_s = str(rid_val)
        rc_row = rc_tbl.get(rid_s) or {}
        if int(rc_row.get("limit_type", 1) or 0) == 1:
            out.add(rid_s)

    for map_key in ("gift_bag", "gift_bag_fly"):
        bmap = libao_cfg.get(map_key)
        if not isinstance(bmap, dict):
            continue
        for cbag in bmap.values():
            if not isinstance(cbag, dict):
                continue
            for sec_key in ("type_1", "type_2", "one_key"):
                sec = cbag.get(sec_key)
                if not isinstance(sec, dict):
                    continue
                for row in sec.values():
                    if isinstance(row, dict):
                        _collect_daily(row.get("recharge_id"))

    libao2_cfg = (config_loader.get_table("welfareConfig") or {}).get("libao_2") or {}
    if isinstance(libao2_cfg, dict):
        for gk, gbag in libao2_cfg.items():
            if not str(gk).startswith("cycle_grade_") or not isinstance(gbag, dict):
                continue
            for ok_key in ("one_key_buy_id", "one_key_buy_id_2"):
                _collect_daily(gbag.get(ok_key))
            for sec_key in ("type", "type_2"):
                sec = gbag.get(sec_key)
                if isinstance(sec, dict):
                    for row in sec.values():
                        if isinstance(row, dict):
                            _collect_daily(row.get("recharge_id"))
    return out


def _ensure_welfare_and_slot5_resets(state: dict[str, Any], *, read_only: bool = False) -> bool:
    if read_only:
        if _ensure_slot5_monthly_reset(state, read_only=True):
            return True
        import copy as _copy
        return player_state.ensure_welfare_period_resets(_copy.deepcopy(state))
    changed_slot5 = _ensure_slot5_monthly_reset(state, read_only=False)
    changed_wf = player_state.ensure_welfare_period_resets(state)
    if changed_wf:
        wf = state.setdefault("welfare", {})
        ctx = _resolve_libao_context(state)
        wf["gift_daily_rem_2"] = max(1, int((ctx["meirili_2"] or {}).get("limit", 1) or 1))
        cb = wf.get("charge_bought")
        if isinstance(cb, dict):
            for rid_s in _iter_all_libao_daily_rc_ids(ctx["libao_cfg"]):
                cb.pop(rid_s, None)
    return changed_slot5 or changed_wf


def _get_tequan_shop_cfg() -> dict[str, Any]:
    tq_cfg = (config_loader.get_table("welfareConfig") or {}).get("prerogative", {})
    shop_cfg = dict(tq_cfg.get("shop") or {})
    for fk, frow in _TEQUAN_FALLBACK_SHOP.items():
        if fk not in shop_cfg:
            shop_cfg[fk] = frow
    return shop_cfg


def _tequan_slot_recharge_ids(slot_key: str, row: dict[str, Any]) -> tuple[int, ...]:
    """Return primary and legacy fallback recharge IDs associated with tequan ``slot_key``."""
    ids: list[int] = []
    for cand in (
        row.get("recharge_id") if isinstance(row, dict) else 0,
        (_TEQUAN_FALLBACK_SHOP.get(str(slot_key)) or {}).get("recharge_id"),
    ):
        cid = int(cand or 0)
        if cid > 0 and cid not in ids:
            ids.append(cid)
    return tuple(ids)


def _tequan_strings(state: dict[str, Any]) -> tuple[str, list[tuple[str, str]]]:
    raw_shop = (((config_loader.get_table("welfareConfig") or {}).get("prerogative", {}) or {}).get("shop")) or {}
    shop_cfg = dict(raw_shop) if isinstance(raw_shop, dict) and raw_shop else _get_tequan_shop_cfg()
    welfare = state.get("welfare") or {}
    tq_bought = welfare.get("tequan_bought") or {}
    charge_bought = welfare.get("charge_bought") or {}
    daily_rem = int(welfare.get("tequan_daily_rem", 1))

    parts: list[str] = []
    for k in sorted(shop_cfg.keys(), key=lambda x: int(x) if str(x).isdigit() else 9999):
        row = shop_cfg[k] or {}
        limit = int(row.get("limit", 1) or 1)
        bought = int(tq_bought.get(str(k), 0) or 0)
        if str(k) in _TEQUAN_FALLBACK_SHOP and bought <= 0:
            for rc_id in _tequan_slot_recharge_ids(str(k), row):
                bought = max(bought, int(charge_bought.get(str(rc_id), 0) or 0))
        rem = max(0, limit - bought)
        days = int(row.get("day", 9999) or 9999) if bought > 0 else 0
        parts.append(f"{k}#{rem}#{days}")
    return "_".join(parts), [("meirili", str(max(0, daily_rem)))]


def _build_charge_states_list(state: dict[str, Any]) -> list[tuple[str, int]]:
    rc = config_loader.get_table("rechargeConfig")
    bought = ((state.get("welfare") or {}).get("charge_bought") or {})
    states: list[tuple[str, int]] = []
    for k in sorted((int(x) for x in rc.keys() if str(x).isdigit() and int(x) <= 100)):
        states.append((str(k), 1 if int(bought.get(str(k), 0) or 0) == 0 else 0))
    return states


def _build_charge_gift_infos(state: dict[str, Any]) -> list[tuple[str, str]]:
    wf = state.get("welfare") or {}
    ctx = _resolve_libao_context(state)
    libao_cfg = ctx["libao_cfg"]
    cycle_bag = ctx["cycle_bag"]
    meirili_1 = ctx["meirili_1"]
    meirili_2 = ctx["meirili_2"]
    types_cfg = libao_cfg.get("type") or {}
    bought = wf.get("gift_bought") or {}
    cb = wf.get("charge_bought") or {}
    rc_tbl = config_loader.get_table("rechargeConfig") or {}
    daily_rem = int(wf.get("gift_daily_rem", int(meirili_1.get("limit", 1) or 1)))
    daily_rem_2 = int(wf.get("gift_daily_rem_2", int(meirili_2.get("limit", 1) or 1)))

    def _tier_limits(sec_dict: Any) -> str:
        if not isinstance(sec_dict, dict):
            return ""
        segs: list[str] = []
        for tk in sorted(sec_dict.keys(), key=lambda x: int(x) if str(x).isdigit() else 99):
            trow = sec_dict[tk]
            if not isinstance(trow, dict):
                continue
            rid_s = str(trow.get("recharge_id") or "")
            lim = max(1, int((rc_tbl.get(rid_s) or {}).get("buy_time", 1) or 1))
            rem = max(0, lim - int(cb.get(rid_s, 0) or 0))
            segs.append(f"{tk}#{rem}")
        return "_".join(segs)

    limits1 = []
    for k in sorted(types_cfg.keys(), key=lambda x: int(x) if str(x).isdigit() else 99):
        lim = int((types_cfg[k] or {}).get("limit", 3) or 3)
        rem = max(0, lim - int(bought.get(str(k), 0) or 0))
        limits1.append(f"{k}#{rem}")

    # DayWelfareSecView.updateInfo iterates sequentially and sets local `c` in `case "cycle_grade"`
    # BEFORE parsing `limits` / `limits2`; keep `cycle_grade` at index 0.
    return [
        ("cycle_grade", ctx["cycle_grade"]),
        ("meirili", str(max(0, daily_rem))),
        ("meirili2", str(max(0, daily_rem_2))),
        ("limits", _tier_limits(cycle_bag.get("type_1"))),
        ("limits2", _tier_limits(cycle_bag.get("type_2"))),
        ("limits1", "_".join(limits1)),
    ]


def _load_welfare_state(uid: str) -> dict[str, Any]:
    """Return a strictly read-only in-memory welfare view with period/slot5 resets applied (0 save_player calls)."""
    state = copy.deepcopy(player_state.load_player(uid))
    _ensure_welfare_and_slot5_resets(state, read_only=False)
    return state


def _handle_11001_charge_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(11001, body) if body else {}
    state = _load_welfare_state(sess.uid)
    return [("SEND", 31001, proto_schema.encode_by_id(31001, {"states": _build_charge_states_list(state)}))]


_SYNTHETIC_RECHARGE_ROWS: dict[int, dict[str, Any]] = {
    102: {"name": "荣耀月卡", "money": 30, "award": 300, "fist_award": 0, "buy_time": 1},
    199: {"name": "至尊月卡", "money": 98, "award": 980, "fist_award": 0, "buy_time": 1},
    317: {
        "name": "每日首充",
        "money": 12,
        "award": 120,
        "fist_award": 0,
        "buy_time": 1,
        "props": [[200000003, 150], [201000005, 1], [203000002, 1], [201000007, 100]],
    },
}


def _get_activity_variant_row(ac: dict[str, Any], act_id: int | str) -> dict[str, Any]:
    """Return 2026 variant-resolved activityConfig row for ``act_id``."""
    return config_loader.get_activity_variant((ac or {}).get(str(act_id)))


def _iter_welfare_pack_tiers(act_row: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    """Yield ``(field_name, tier_key, tier_row)`` for 9900105/9900106 across flat and nested cycle schemas."""
    if not isinstance(act_row, dict):
        return []
    out: list[tuple[str, str, dict[str, Any]]] = []
    seen_field_tier: set[tuple[str, str, int]] = set()

    def _sort_key(k: str) -> tuple[int, str]:
        return (0, f"{int(k):08d}") if str(k).isdigit() else (1, str(k))

    for field in ("recharge_grade", "recharge_grade_fly"):
        rg = act_row.get(field)
        if not isinstance(rg, dict):
            continue
        for k in sorted(rg.keys(), key=_sort_key):
            v = rg.get(k)
            if not isinstance(v, dict):
                continue
            if any(fk in v for fk in ("recharge_id", "topup", "money_id")):
                rid = int(v.get("recharge_id") or v.get("topup") or v.get("money_id") or 0)
                dedup = (field, str(k), rid)
                if dedup not in seen_field_tier:
                    seen_field_tier.add(dedup)
                    out.append((field, str(k), v))
            else:
                for gk in sorted(v.keys(), key=_sort_key):
                    grow = v.get(gk)
                    if isinstance(grow, dict) and any(fk in grow for fk in ("recharge_id", "topup", "money_id")):
                        rid = int(grow.get("recharge_id") or grow.get("topup") or grow.get("money_id") or 0)
                        dedup = (field, str(gk), rid)
                        if dedup not in seen_field_tier:
                            seen_field_tier.add(dedup)
                            out.append((field, str(gk), grow))
    return out


_ACT_RECHARGE_IDS_CACHE: set[int] | None = None
_ACT_RECHARGE_PACK_INDEX: dict[int, list[tuple[int, int, list[Any]]]] | None = None
_ACT_RECHARGE_PRICE_CACHE: dict[int, int] | None = None


def _get_activity_recharge_pack_index() -> dict[int, list[tuple[int, int, list[Any]]]]:
    """Index ALL variant-resolved activityConfig direct-buy packs: recharge_id -> [(act_id, buy_limit, raw_awards)]."""
    global _ACT_RECHARGE_PACK_INDEX, _ACT_RECHARGE_IDS_CACHE, _ACT_RECHARGE_PRICE_CACHE
    if _ACT_RECHARGE_PACK_INDEX is not None:
        return _ACT_RECHARGE_PACK_INDEX
    idx_map: dict[int, list[tuple[int, int, list[Any]]]] = {}
    found_ids: set[int] = set()
    price_map: dict[int, int] = {}
    ac = config_loader.get_table("activityConfig") or {}

    def _walk(aid_int: int, obj: Any) -> None:
        if isinstance(obj, dict):
            rid_raw = obj.get("recharge_id") or obj.get("topup") or obj.get("money_id")
            if isinstance(rid_raw, (int, str)) and str(rid_raw).strip().isdigit() and int(rid_raw) > 0:
                rid = int(rid_raw)
                found_ids.add(rid)
                for pk in ("current_price", "price", "money", "original_price"):
                    pv = obj.get(pk)
                    if isinstance(pv, (int, float)) and pv >= 0:
                        price_map.setdefault(rid, int(pv))
                        break
                    if isinstance(pv, str) and pv.strip().isdigit():
                        price_map.setdefault(rid, int(pv.strip()))
                        break
                raw_aw = obj.get("award") or obj.get("award_show") or obj.get("reward") or obj.get("props")
                lim = int(obj.get("limit") or obj.get("buy_limit") or 0)
                if (isinstance(raw_aw, list) and raw_aw) or lim > 0:
                    idx_map.setdefault(rid, []).append((aid_int, lim, raw_aw if isinstance(raw_aw, list) else []))
            for k, v in obj.items():
                if k in ("recharge_id", "topup", "money_id", "server_default") or (
                    isinstance(k, str) and k.startswith("server_tag_")
                ):
                    continue
                _walk(aid_int, v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(aid_int, item)

    for aid_s, arow in ac.items():
        aid_i = int(aid_s) if str(aid_s).isdigit() else 0
        vrow = config_loader.get_activity_variant(arow)
        _walk(aid_i, vrow)

    _ACT_RECHARGE_PACK_INDEX = idx_map
    _ACT_RECHARGE_IDS_CACHE = found_ids
    _ACT_RECHARGE_PRICE_CACHE = price_map
    return idx_map


def _activity_pack_price(cid: int) -> int:
    if _ACT_RECHARGE_PRICE_CACHE is None:
        _get_activity_recharge_pack_index()
    return int((_ACT_RECHARGE_PRICE_CACHE or {}).get(int(cid), 6))


def _valid_activity_recharge_ids() -> set[int]:
    """Collect all legitimate nested recharge_id/topup/money_id integers from activityConfig."""
    if _ACT_RECHARGE_IDS_CACHE is None:
        _get_activity_recharge_pack_index()
    return _ACT_RECHARGE_IDS_CACHE or set()


def _grant_pack_award_entry(state: dict[str, Any], cid: int, qty: int) -> None:
    """Grant currency/item/partner + unlock avatar/frame/title cosmetics when present in packs."""
    cid_i = int(cid)
    qty_i = max(1, int(qty))
    s_cid = str(cid_i)
    if s_cid.startswith("601"):
        frames = state.setdefault("head_frames", [])
        if cid_i not in frames and s_cid not in frames:
            frames.append(cid_i)
    elif s_cid.startswith("600"):
        heads = state.setdefault("heads", [])
        if cid_i not in heads and s_cid not in heads:
            heads.append(cid_i)
    elif s_cid.startswith("603"):
        titles = state.setdefault("titles", [])
        if cid_i not in titles and s_cid not in titles:
            titles.append(cid_i)
    _grant_award(state, cid_i, qty_i)


def _activity_pack_limit(cid: int) -> int:
    """Return authoritative activityConfig limit (>0) for recharge ``cid``, or 0 if unspecified."""
    packs = _get_activity_recharge_pack_index().get(int(cid)) or []
    return max((int(lim) for _aid, lim, _aw in packs if int(lim or 0) > 0), default=0)


_ONE_TIME_FALLBACK_RECHARGE_IDS: frozenset[int] = frozenset((301, 302, 303, 624, 701, 102, 199, 9100701, 9900110))


def _check_recharge_and_tequan_limits(
    wf: dict[str, Any],
    cid: int,
    eff_row: dict[str, Any],
    tq_shop: dict[str, Any],
    *,
    matched_wp_limit: int | None = None,
) -> bool:
    """Return True if ``cid`` passes both one-time/buy_time caps and bidirectional tequan_bought limits."""
    bought = wf.setdefault("charge_bought", {})
    prev = int(bought.get(str(cid), 0) or 0)
    if matched_wp_limit is None:
        buy_limit = int(eff_row.get("buy_time", 0) or 0)
        if cid in _ONE_TIME_FALLBACK_RECHARGE_IDS and buy_limit <= 0:
            buy_limit = 1
        if buy_limit > 0 and prev >= buy_limit:
            return False

    if isinstance(tq_shop, dict):
        tq_bought = wf.setdefault("tequan_bought", {})
        for sk, srow in tq_shop.items():
            if isinstance(srow, dict) and cid in _tequan_slot_recharge_ids(str(sk), srow):
                tq_lim = int(srow.get("limit", 1) or 1)
                if max(int(tq_bought.get(str(sk), 0) or 0), prev) >= tq_lim:
                    return False
    return True


def _apply_tequan_purchase(
    state: dict[str, Any],
    wf: dict[str, Any],
    cid: int,
    tq_shop: dict[str, Any],
    granted_cids: set[int],
    awards_out: list[tuple[int, int]],
) -> bool:
    """Record matching tequan_bought slots and grant non-duplicate tequan awards. Returns True if updated."""
    updated = False
    if isinstance(tq_shop, dict):
        tq_bought = wf.setdefault("tequan_bought", {})
        for sk, srow in tq_shop.items():
            if isinstance(srow, dict) and cid in _tequan_slot_recharge_ids(str(sk), srow):
                tq_bought[str(sk)] = int(tq_bought.get(str(sk), 0) or 0) + 1
                updated = True
                for aw in srow.get("award") or []:
                    if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                        acid, aqty = int(aw[0]), int(aw[1])
                        if acid not in granted_cids:
                            _grant_award(state, acid, aqty)
                            awards_out.append((acid, aqty))
                            granted_cids.add(acid)
    return updated


def _handle_11002_charge_item(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11002, body) if body else {}
    cid = int(req.get("id", 0) or 0)
    rc = config_loader.get_table("rechargeConfig")
    ac = config_loader.get_table("activityConfig") or {}
    row = rc.get(str(cid))
    # The official 2026 table carries a single sentinel row named 非法充值
    # (id 999999). It is a placeholder for client-side error display, not a
    # purchase that may be granted or recorded as bought.
    if isinstance(row, dict) and "非法充值" in str(row.get("name", "")):
        row = None
    if not isinstance(row, dict) and cid in _SYNTHETIC_RECHARGE_ROWS:
        row = _SYNTHETIC_RECHARGE_ROWS[cid]
    if not isinstance(row, dict) and cid > 0 and cid in _valid_activity_recharge_ids():
        act_lim = _activity_pack_limit(cid)
        has_act_awards = any(bool(_aw) for _aid, _lim, _aw in (_get_activity_recharge_pack_index().get(cid) or []))
        row = {
            "award": 0 if has_act_awards else 60,
            "fist_award": 0 if has_act_awards else 60,
            "money": _activity_pack_price(cid),
            "buy_time": act_lim if act_lim > 0 else 1,
        }
    wf_cfg = config_loader.get_table("welfareConfig") or {}
    tq_shop = _get_tequan_shop_cfg()
    libao_types = (wf_cfg.get("libao") or {}).get("type") or {}
    meta: dict[str, Any] = {
        "ok": False,
        "awards": [],
        "state_val": 0,
        "tequan_updated": False,
        "push_acts": [],
        "limit_gift_updated": False,
    }

    def _mutate(state: dict[str, Any]) -> None:
        _ensure_welfare_and_slot5_resets(state)
        # Do not let the legacy month-wide privilege reset wipe a paid monthly
        # card's entitlement. Keep the separate new-card proof on its own expiry.
        eff_row = row
        if not isinstance(eff_row, dict) and cid > 0 and str(cid) in ((state.get("tasks") or {}).get("limit_gifts") or {}):
            eff_row = {"award": 60, "fist_award": 60, "money": 6, "buy_time": 1}
        if cid <= 0 or not isinstance(eff_row, dict):
            return
        wf = state.setdefault("welfare", {})
        bought = wf.setdefault("charge_bought", {})
        prev = int(bought.get(str(cid), 0) or 0)

        # Check Weekly / Monthly Welfare activity-level limit FIRST (authoritative over rechargeConfig.buy_time,
        # e.g., 9900106 tiers have ac.limit=3 while rc.buy_time=6; supports 2026 nested cycle & recharge_grade_fly).
        matched_wp_limit: int | None = None
        matched_wp_tiers: list[tuple[str, str, dict[str, Any]]] = []
        seen_wp_tier_keys: set[tuple[str, str]] = set()
        for wp_act_id in ("9900105", "9900106"):
            wp_row = _get_activity_variant_row(ac, wp_act_id)
            wp_bucket = (wf.get("welfare_pack_bought") or {}).get(wp_act_id) or {}
            for _field, gk, grow in _iter_welfare_pack_tiers(wp_row):
                if int(grow.get("recharge_id") or 0) == cid:
                    if (wp_act_id, gk) in seen_wp_tier_keys:
                        continue
                    seen_wp_tier_keys.add((wp_act_id, gk))
                    wp_lim = int(grow.get("limit", 1) or 1)
                    matched_wp_limit = wp_lim if matched_wp_limit is None else max(matched_wp_limit, wp_lim)
                    if max(int(wp_bucket.get(str(gk), 0) or 0), prev) >= wp_lim:
                        return
                    matched_wp_tiers.append((wp_act_id, gk, grow))

        # Check limited-time direct-buy activity packs (3000401, 9010401, 9010301, 9000006, 9000007)
        matched_lim_packs: list[tuple[int, list[Any]]] = []
        for lim_act_id in ("3000401", "9010401", "9010301"):
            lim_lbl = _get_activity_variant_row(ac, lim_act_id).get("label") or {}
            for lk, lrow in lim_lbl.items():
                if isinstance(lrow, dict) and int(lrow.get("recharge_id") or 0) == cid:
                    lim_cap = int(lrow.get("limit") or eff_row.get("buy_time") or 1)
                    if prev >= lim_cap:
                        return
                    matched_wp_limit = lim_cap if matched_wp_limit is None else max(matched_wp_limit, lim_cap)
                    matched_lim_packs.append((int(lim_act_id), lrow.get("award") or []))
        kf_gifts = _get_activity_variant_row(ac, "9000006").get("gift") or []
        if isinstance(kf_gifts, list):
            for day_entry in kf_gifts:
                day_items = (
                    day_entry.get("gift_n")
                    if isinstance(day_entry, dict)
                    else (day_entry if isinstance(day_entry, list) else None)
                )
                if isinstance(day_items, list):
                    for item_row in day_items:
                        if isinstance(item_row, dict) and int(item_row.get("topup") or 0) == cid:
                            kf_lim = int(item_row.get("buy_limit") or eff_row.get("buy_time") or 1)
                            if prev >= kf_lim:
                                return
                            matched_wp_limit = kf_lim if matched_wp_limit is None else max(matched_wp_limit, kf_lim)
                            matched_lim_packs.append((9000006, item_row.get("award_show") or []))
        act_9000007 = _get_activity_variant_row(ac, "9000007")
        if cid == int(act_9000007.get("recharge_id") or 9000007):
            if prev >= 1:
                return
            matched_wp_limit = 1
            matched_lim_packs.append((9000007, act_9000007.get("award") or []))

        # Check extended activityConfig packs with explicit limit > 0
        if matched_wp_limit is None:
            ex_lim = _activity_pack_limit(cid)
            if ex_lim > 0:
                if prev >= ex_lim:
                    return
                matched_wp_limit = ex_lim

        # Idempotency / purchase-limit enforcement for one-time, capped, and tequan packs
        if not _check_recharge_and_tequan_limits(wf, cid, eff_row, tq_shop, matched_wp_limit=matched_wp_limit):
            return

        if isinstance(libao_types, dict):
            gb = wf.setdefault("gift_bought", {})
            for lk, lrow in libao_types.items():
                if isinstance(lrow, dict) and int(lrow.get("recharge_id") or 0) == cid:
                    lb_lim = int(lrow.get("limit", 3) or 3)
                    if int(gb.get(str(lk), 0) or 0) >= lb_lim:
                        return

        bought[str(cid)] = prev + 1

        granted_cids: set[int] = set()
        jade = int(eff_row.get("award", 0) or 0)
        if prev == 0:
            jade += int(eff_row.get("fist_award", 0) or 0)
        if jade > 0:
            _grant_award(state, 200000003, jade)
            meta["awards"].append((200000003, jade))
            granted_cids.add(200000003)

        for pr in eff_row.get("props") or []:
            if isinstance(pr, (list, tuple)) and len(pr) >= 2:
                pcid, pqty = int(pr[0]), int(pr[1])
                _grant_pack_award_entry(state, pcid, pqty)
                meta["awards"].append((pcid, pqty))
                granted_cids.add(pcid)

        if _apply_tequan_purchase(state, wf, cid, tq_shop, granted_cids, meta["awards"]):
            meta["tequan_updated"] = True

        if isinstance(libao_types, dict):
            gb = wf.setdefault("gift_bought", {})
            for lk, lrow in libao_types.items():
                if isinstance(lrow, dict) and int(lrow.get("recharge_id") or 0) == cid:
                    gb[str(lk)] = int(gb.get(str(lk), 0) or 0) + 1
                    for aw in lrow.get("award") or []:
                        if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                            acid, aqty = int(aw[0]), int(aw[1])
                            if acid not in granted_cids:
                                _grant_award(state, acid, aqty)
                                meta["awards"].append((acid, aqty))
                                granted_cids.add(acid)

        # Weekly / Monthly Welfare packs (9900105 / 9900106, deduplicated per (act_id, tier_key))
        for wp_act_id, gk, grow in matched_wp_tiers:
            wp_bucket = wf.setdefault("welfare_pack_bought", {}).setdefault(wp_act_id, {})
            wp_bucket[str(gk)] = int(wp_bucket.get(str(gk), 0) or 0) + 1
            meta["push_acts"].append(int(wp_act_id))
            for aw in grow.get("award") or []:
                if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                    acid, aqty = int(aw[0]), int(aw[1])
                    if acid not in granted_cids:
                        _grant_pack_award_entry(state, acid, aqty)
                        meta["awards"].append((acid, aqty))
                        granted_cids.add(acid)

        # Growth Fund (9900102 recharge_id=301 & any extended level_award growth fund 9900108..9900122)
        if cid == 301:
            wf.setdefault("growth_fund_bought", {})["9900102"] = 1
            meta["push_acts"].append(9900102)
        for gf_k, gf_row in ac.items():
            if not str(gf_k).isdigit():
                continue
            gf_var = config_loader.get_activity_variant(gf_row)
            if "level_award" in gf_var and int(gf_var.get("recharge_id") or 0) == cid:
                wf.setdefault("growth_fund_bought", {})[str(gf_k)] = 1
                meta["push_acts"].append(int(gf_k))

        # 2026 welfareConfig['libao']['gift_bag'] and ['libao_2']['cycle_grade_*'] daily pack & one_key tier awards
        lb_ctx = _resolve_libao_context(state)
        c_bag = lb_ctx["cycle_bag"]
        for sec_k in ("type_1", "type_2"):
            sec_map = c_bag.get(sec_k)
            if not isinstance(sec_map, dict):
                continue
            one_rid = int(((c_bag.get("one_key") or {}).get(sec_k) or {}).get("recharge_id") or 0)
            is_one_key = bool(one_rid and cid == one_rid)
            for trow in sec_map.values():
                if not isinstance(trow, dict):
                    continue
                trid = int(trow.get("recharge_id") or 0)
                if is_one_key:
                    if trid <= 0 or int(bought.get(str(trid), 0) or 0) > 0:
                        continue
                    bought[str(trid)] = 1
                elif trid != cid:
                    continue
                tier_aws = list(trow.get("award") or [])
                extra_aw = trow.get("extra_award")
                if isinstance(extra_aw, (list, tuple)) and extra_aw:
                    if isinstance(extra_aw[0], (list, tuple)):
                        tier_aws.extend(extra_aw)
                    elif len(extra_aw) >= 2:
                        tier_aws.append(extra_aw)
                for aw in tier_aws:
                    if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                        acid, aqty = int(aw[0]), int(aw[1])
                        if acid not in granted_cids:
                            _grant_pack_award_entry(state, acid, aqty)
                            meta["awards"].append((acid, aqty))

        # Mirror one_key tier marking for welfareConfig['libao_2']['cycle_grade_*'] (djqFlag path)
        libao2_cfg = (config_loader.get_table("welfareConfig") or {}).get("libao_2") or {}
        if isinstance(libao2_cfg, dict):
            for gk, gbag in libao2_cfg.items():
                if not str(gk).startswith("cycle_grade_") or not isinstance(gbag, dict):
                    continue
                for ok_key, sec_k in (("one_key_buy_id", "type"), ("one_key_buy_id_2", "type_2")):
                    ok_rid = int(gbag.get(ok_key) or 0)
                    if ok_rid and cid == ok_rid:
                        for trow in (gbag.get(sec_k) or {}).values():
                            if isinstance(trow, dict):
                                trid = int(trow.get("recharge_id") or 0)
                                if trid > 0 and int(bought.get(str(trid), 0) or 0) <= 0:
                                    bought[str(trid)] = 1

        # 2026 month cards are one-time paid entitlements. The generic recharge
        # simulator already writes the unique shengling_unlocked proof; activate
        # the corresponding card exactly once per paid order epoch. Renewals are
        # handled by the same proof on a later order, never by cumulative recharge.
        new_mc_ts = int(time.time())
        new_mc_map = wf.setdefault("new_month_cards", {})
        for new_mc_id in (9900210, 9900211):
            spec_row = config_loader.get_activity_variant(ac.get(str(new_mc_id)) or {})
            chosen_title = int(spec_row.get("recharge_id") or 0)
            chosen_gift = int((spec_row.get("gift") or {}).get("recharge_id") or 0) if isinstance(spec_row.get("gift"), dict) else 0
            if cid != chosen_title and cid != chosen_gift:
                continue
            key_card = str(new_mc_id)
            e = new_mc_map.setdefault(key_card, {})
            days = max(1, int(spec_row.get("time") or 30))
            if cid == chosen_title:
                e["expires_ts"] = max(new_mc_ts, int(e.get("expires_ts") or 0)) + days * 86400
                e["active"] = True
                e["expired"] = False
                if not e.get("first_award_claimed"):
                    first_cfg = spec_row.get("first_award") or []
                    if isinstance(first_cfg, list):
                        awards = [raw for raw in first_cfg if isinstance(raw, (list, tuple)) and len(raw) >= 2]
                        for raw in awards:
                            acid, aqty = int(raw[0]), int(raw[1])
                            _grant_pack_award_entry(state, acid, aqty)
                            meta["awards"].append((acid, aqty))
                        e["first_award_claimed"] = bool(awards)
            elif cid == chosen_gift:
                # The configured gift product has its own payment cap; retain
                # gift_bought_active only until that product's period ends.
                e["gift_bought"] = True
                e["gift_bought_until"] = new_mc_ts + max(1, int((spec_row.get("gift") or {}).get("day") or 7)) * 86400
            meta["push_acts"].append(new_mc_id)

        # Super Funds (9000201=302, 9000202=303, 9000203=30301, 9000204=9000204, 4210201=421020100)
        sf_now_ts = int(time.time())
        for sf_act_id, def_sf_rc in (
            ("9000201", 302),
            ("9000202", 303),
            ("9000203", 30301),
            ("9000204", 9000204),
            ("4210201", 421020100),
        ):
            sf_cfg = _get_activity_variant_row(ac, sf_act_id)
            sf_rc_id = int(sf_cfg.get("recharge_id", def_sf_rc) or def_sf_rc)
            if cid == sf_rc_id:
                sf_map = wf.setdefault("super_funds", {})
                sf_entry = sf_map.setdefault(sf_act_id, {"active": False, "claimed_days": 0, "today_claimed": False})
                sf_entry["active"] = True
                sf_entry.setdefault("activated_ts", sf_now_ts)
                meta["push_acts"].append(int(sf_act_id))

        # Honor Battle Pass / ShengLing (9000601, money_id=701) & Extended Battle Passes (9000641/9000651/9000671)
        if cid == 701:
            wf.setdefault("shengling_unlocked", {})["9000601"] = 1
            if 200000019 not in granted_cids:
                _grant_award(state, 200000019, 1000)
                meta["awards"].append((200000019, 1000))
                granted_cids.add(200000019)
            meta["push_acts"].append(9000601)
        bp_641_cid = int(_get_activity_variant_row(ac, "9000641").get("money_id") or 741)
        if cid == bp_641_cid:
            wf.setdefault("shengling_unlocked", {})["9000641"] = 1
            meta["push_acts"].append(9000641)
        for bp_aid in ("9000651", "9000671"):
            bp_stage = _get_activity_variant_row(ac, bp_aid).get("stage") or {}
            if isinstance(bp_stage, dict):
                for tier_k in ("high", "super"):
                    t_cfg = bp_stage.get(tier_k)
                    if isinstance(t_cfg, dict) and cid in (
                        int(t_cfg.get("money_id") or 0),
                        int(t_cfg.get("money_id_allude") or 0),
                    ):
                        wf.setdefault("shengling_unlocked", {})[f"{bp_aid}_{tier_k}"] = 1
                        meta["push_acts"].append(int(bp_aid))

        # LimitGift (e.g. 9100701)
        if cid == 9100701 or str(cid) in ((state.get("tasks") or {}).get("limit_gifts") or {}):
            now_ts = int(time.time())
            lg_map = state.setdefault("tasks", {}).setdefault("limit_gifts", {})
            lg_entry = lg_map.setdefault(str(cid), {"open": 1, "bought": 0, "end_time": now_ts + 14400, "left_time": 14400})
            lg_entry["bought"] = 1
            lg_entry["open"] = 0
            lg_entry["left_time"] = 0
            meta["limit_gift_updated"] = True

        raw_money = int(eff_row.get("money", 0) or 0)
        is_free_tier = bool(eff_row) and "money" in eff_row and raw_money <= 0
        rmb = 0 if is_free_tier else max(1, raw_money)
        if rmb > 0:
            wf["total_recharge_rmb"] = int(wf.get("total_recharge_rmb", 0) or 0) + rmb
        player_state.ensure_tasks_daily_reset(state)
        dp = state.setdefault("tasks", {}).setdefault("daily_progress", {})
        if rmb > 0:
            dp["recharge"] = int(dp.get("recharge", 0) or 0) + rmb

        # 3000501 积天豪礼: track distinct natural days reaching daily recharge_amount (default 6 RMB)
        rd_thresh = int(_get_activity_variant_row(ac, "3000501").get("recharge_amount", 6) or 6)
        if int(dp.get("recharge", 0) or 0) >= rd_thresh:
            today_str = str(wf.get("last_reset_day") or time.strftime("%Y-%m-%d"))
            rd_list = [str(d) for d in (wf.get("recharge_days") or [])]
            if today_str not in rd_list:
                rd_list.append(today_str)
                wf["recharge_days"] = rd_list
            meta["push_acts"].append(3000501)

        # Month Cards (9900103: recharge_id=102 or total>=30; 9900104: recharge_id=199 or total>=98, 30d duration)
        total_rmb = int(wf.get("total_recharge_rmb", 0) or 0)
        now_ts = int(time.time())
        mc_map = wf.setdefault("month_cards", {})
        for mc_act_id, def_rc, def_thresh in (("9900103", 102, 30), ("9900104", 199, 98)):
            mc_cfg = _get_activity_variant_row(ac, mc_act_id)
            mc_rc_id = int(mc_cfg.get("recharge_id", def_rc) or def_rc)
            mc_thresh = int(mc_cfg.get("recharge", def_thresh) or def_thresh)
            mc_dur = max(86400, int(mc_cfg.get("time", 30 * 86400) or (30 * 86400)))
            if cid == mc_rc_id or total_rmb >= mc_thresh:
                mc_entry = mc_map.setdefault(mc_act_id, {"active": False, "claimed_days": 0, "today_claimed": False})
                act_ts = int(mc_entry.get("activated_ts") or 0)
                exp_ts = int(mc_entry.get("expires_ts") or (act_ts + mc_dur if act_ts > 0 else 0))
                was_expired = bool(mc_entry.get("expired")) or (
                    bool(mc_entry.get("active")) and exp_ts > 0 and now_ts >= exp_ts
                )
                if not mc_entry.get("active") or was_expired:
                    mc_entry["active"] = True
                    mc_entry["expired"] = False
                    mc_entry["activated_ts"] = now_ts
                    mc_entry["expires_ts"] = now_ts + mc_dur
                    if was_expired:
                        mc_entry["claimed_days"] = 0
                        mc_entry["today_claimed"] = False
                        mc_entry["return_granted"] = False
                        mc_entry["activate_claimed"] = False
                    ret_gold = mc_cfg.get("return_gold")
                    if isinstance(ret_gold, (list, tuple)) and len(ret_gold) >= 2 and not mc_entry.get("return_granted"):
                        mc_entry["return_granted"] = True
                        _grant_award(state, int(ret_gold[0]), int(ret_gold[1]))
                        meta["awards"].append((int(ret_gold[0]), int(ret_gold[1])))
                meta["push_acts"].append(int(mc_act_id))

        # Lifetime Card (9900110 ZhongShengCardView: recharge_id=9900110 -> frame 60100014 + daily mail)
        lt_cfg = _get_activity_variant_row(ac, "9900110")
        lt_rc_id = int(lt_cfg.get("recharge_id") or 9900110)
        if cid == lt_rc_id:
            today_str = time.strftime("%Y-%m-%d", time.localtime(now_ts))
            lt_map = wf.setdefault("lifetime_cards", {})
            lt_entry = lt_map.setdefault("9900110", {"active": False})
            if not lt_entry.get("active"):
                lt_entry["active"] = True
                lt_entry["activated_ts"] = now_ts
                lt_entry["last_daily_day"] = today_str
                act_item = int(lt_cfg.get("activation_item") or 0)
                if act_item > 0:
                    if str(act_item).startswith("601"):
                        frames = state.setdefault("head_frames", [])
                        if act_item not in frames and str(act_item) not in frames:
                            frames.append(act_item)
                        hf_row = (config_loader.get_table("headFrameConfig") or {}).get(str(act_item)) or {}
                        cond_cid = int(hf_row.get("condition") or 0)
                        if cond_cid > 0 and cond_cid not in granted_cids:
                            _grant_award(state, cond_cid, 1)
                            meta["awards"].append((cond_cid, 1))
                            granted_cids.add(cond_cid)
                    elif act_item not in granted_cids:
                        _grant_pack_award_entry(state, act_item, 1)
                        meta["awards"].append((act_item, 1))
                        granted_cids.add(act_item)
                ed_gold = [
                    {"cid": int(aw[0]), "count": max(1, int(aw[1]))}
                    for aw in (lt_cfg.get("everyday_gold") or [])
                    if isinstance(aw, (list, tuple)) and len(aw) >= 2
                ]
                if ed_gold:
                    mail_id = f"lifetime_9900110_{today_str}"
                    mails = state.setdefault("mails", [])
                    if not any(isinstance(m, dict) and str(m.get("id", "")) == mail_id for m in mails):
                        mails.append({
                            "id": mail_id,
                            "title": "终身卡每日福利",
                            "content": "尊敬的道君，终身卡每日福利已送达，请查收！",
                            "awards": ed_gold,
                            "time": now_ts,
                            "active_time": now_ts + 7 * 86400,
                            "read": 0,
                            "got": 0,
                            "type": 1,
                            "significance": 1,
                        })
            meta["push_acts"].append(9900110)

        # Limited-time direct-buy activity pack awards & UI push (3000401/9010401/9010301/9000006/9000007 + ALL 500+ activityConfig packs!)
        handled_act_ids = {9900105, 9900106, 9900110, 3000401, 9010401, 9010301, 9000006, 9000007}
        extra_act_packs = _get_activity_recharge_pack_index().get(cid) or []
        for ex_aid, _ex_lim, ex_awards in extra_act_packs:
            if ex_aid not in handled_act_ids:
                matched_lim_packs.append((ex_aid, ex_awards))
                break  # grant the canonical first matching activity pack tier once (avoid duplicate multi-cycle stacking)
        for lim_aid, lim_awards in matched_lim_packs:
            if lim_aid > 0:
                meta["push_acts"].append(lim_aid)
            for aw in lim_awards:
                if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                    acid, aqty = int(aw[0]), int(aw[1])
                    if acid not in granted_cids:
                        _grant_pack_award_entry(state, acid, aqty)
                        meta["awards"].append((acid, aqty))
                        granted_cids.add(acid)

        # Always refresh First Charge (9000002), Daily Recharge (9000003), BadNotes/Treasure (9000401/9000501) & Cumulative Recharge acts
        meta["push_acts"].extend([9000002, 9000003, 9000401, 9000501, 3000301, 9010601, 9012001])

        player_state.sync_partner_haveall(state)
        player_state.recompute_all_powers(state, include_talents_poten=True)
        role = state.setdefault("role", {})
        if rmb > 0:
            role["vip_exp"] = int(role.get("vip_exp", 0) or 0) + max(60, raw_money * 10)
            _sync_vip_level_from_exp(state)
        meta["ok"] = True
        meta["state_val"] = 0

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        _mutate(state)
        if meta["ok"]:
            player_state.save_player(sess.uid, state)
    res = proto_schema.encode_by_id(
        31002, {"success": 1 if meta["ok"] else 0, "state": (str(cid), meta["state_val"])}
    )
    if not meta["ok"]:
        return [("SEND", 31002, res)]
    packets: list[tuple[str, int, bytes]] = [("SEND", 31002, res)]
    packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.append(("PUSH", 31001, proto_schema.encode_by_id(31001, {"states": _build_charge_states_list(state)})))
    packets.append(("PUSH", 31003, proto_schema.encode_by_id(31003, {"infos": _build_charge_gift_infos(state)})))
    if meta["tequan_updated"]:
        get_count, tq_infos = _tequan_strings(state)
        packets.append(
            ("PUSH", 31005, proto_schema.encode_by_id(31005, {"get_count": get_count, "infos": tq_infos}))
        )
    from handlers import world_init_handlers
    seen_acts: set[int] = set()
    for aid in meta["push_acts"]:
        if aid in seen_acts:
            continue
        seen_acts.add(aid)
        pkt = world_init_handlers.encode_paid_activity_push(state, aid)
        if pkt is not None:
            packets.append(pkt)
        # ChaoZhiFundSecView (9000203/9000204/4210201) updates live UI on RES_GET_ACTIVITY_AWARD (31103).
        if aid in (9000201, 9000202, 9000203, 9000204, 4210201):
            sf_infos = world_init_handlers.build_paid_activity_infos(state, aid)
            if sf_infos is not None:
                packets.append(
                    ("PUSH", 31103, proto_schema.encode_by_id(31103, {"id": aid, "success": 1, "infos": sf_infos}))
                )
    if meta["limit_gift_updated"]:
        lg_pkts = world_init_handlers._handle_11122_giftlimit_send(sess, b"")
        for _, rmid, rbody in lg_pkts:
            packets.append(("PUSH", rmid, rbody))
    return packets


def _handle_11003_charge_gift_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(11003, body) if body else {}
    state = _load_welfare_state(sess.uid)
    return [("SEND", 31003, proto_schema.encode_by_id(31003, {"infos": _build_charge_gift_infos(state)}))]


def _handle_11004_charge_gift_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11004, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    meta: dict[str, Any] = {"ok": False, "awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        _ensure_welfare_and_slot5_resets(state)
        wf = state.setdefault("welfare", {})
        ctx = _resolve_libao_context(state)
        libao_cfg = ctx["libao_cfg"]
        types_cfg = libao_cfg.get("type") or {}
        if req_type in (0, 1):
            meirili_1 = ctx["meirili_1"]
            rem = int(wf.get("gift_daily_rem", int(meirili_1.get("limit", 1) or 1)))
            if rem <= 0:
                return
            wf["gift_daily_rem"] = rem - 1
            aw = meirili_1.get("award") or [203000004, 1]
            if isinstance(aw[0], (list, tuple)):
                for entry in aw:
                    _grant_award(state, int(entry[0]), int(entry[1]))
                    meta["awards"].append((int(entry[0]), int(entry[1])))
            else:
                _grant_award(state, int(aw[0]), int(aw[1]))
                meta["awards"].append((int(aw[0]), int(aw[1])))
            meta["ok"] = True
            return

        # Support purchasing/claiming numbered libao gift tiers when req_type matches legacy libao.type
        trow = types_cfg.get(str(req_type)) if isinstance(types_cfg, dict) else None
        if isinstance(trow, dict):
            req_vip = int(trow.get("vip", 0) or 0)
            cur_vip = int((state.get("role") or {}).get("vip_level", 0) or 0)
            if cur_vip < req_vip:
                return
            gb = wf.setdefault("gift_bought", {})
            lim = int(trow.get("limit", 3) or 3)
            prev = int(gb.get(str(req_type), 0) or 0)
            if prev >= lim:
                return
            jade_cost = max(0, int(trow.get("pric", 0) or 0) * 10)
            if jade_cost > 0 and not player_state.modify_currency(state, 200000003, -jade_cost):
                return
            gb[str(req_type)] = prev + 1
            for entry in trow.get("award") or []:
                if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                    _grant_award(state, int(entry[0]), int(entry[1]))
                    meta["awards"].append((int(entry[0]), int(entry[1])))
            meta["ok"] = True
            return

        # 2026 welfareConfig['libao']['gift_bag']: type == 2 claims daily free gift meirili_2
        if req_type == 2:
            meirili_2 = ctx["meirili_2"]
            rem2 = int(wf.get("gift_daily_rem_2", int(meirili_2.get("limit", 1) or 1)))
            if rem2 <= 0:
                return
            wf["gift_daily_rem_2"] = rem2 - 1
            aw2 = meirili_2.get("award") or [203000004, 1]
            if isinstance(aw2[0], (list, tuple)):
                for entry in aw2:
                    _grant_award(state, int(entry[0]), int(entry[1]))
                    meta["awards"].append((int(entry[0]), int(entry[1])))
            else:
                _grant_award(state, int(aw2[0]), int(aw2[1]))
                meta["awards"].append((int(aw2[0]), int(aw2[1])))
            meta["ok"] = True

    state = player_state.mutate_player(sess.uid, _mutate)
    res = proto_schema.encode_by_id(
        31004, {"success": 1 if meta["ok"] else 0, "type": req_type}
    )
    if not meta["ok"]:
        return [("SEND", 31004, res)]
    packets: list[tuple[str, int, bytes]] = [("SEND", 31004, res)]
    packets.append(("PUSH", 31003, proto_schema.encode_by_id(31003, {"infos": _build_charge_gift_infos(state)})))
    packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    return packets


def _handle_11005_tequan_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(11005, body) if body else {}
    state = _load_welfare_state(sess.uid)
    get_count, infos = _tequan_strings(state)
    return [
        (
            "SEND",
            31005,
            proto_schema.encode_by_id(31005, {"get_count": get_count, "infos": infos}),
        )
    ]


def _handle_11006_tequan_buy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11006, body) if body else {}
    key = str(req.get("key", "") or "").split("#", 1)[0].strip()
    shop_cfg = _get_tequan_shop_cfg()
    row = shop_cfg.get(key)
    meta: dict[str, Any] = {"ok": False, "awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        _ensure_welfare_and_slot5_resets(state)
        if not isinstance(row, dict):
            return
        if key in _TEQUAN_FALLBACK_SHOP:
            return
        wf = state.setdefault("welfare", {})
        tq_bought = wf.setdefault("tequan_bought", {})
        limit = int(row.get("limit", 1) or 1)
        prev = int(tq_bought.get(key, 0) or 0)
        if prev >= limit:
            return
        cost_type = int(row.get("cost_type", 0) or 0)
        rc_id = int(row.get("recharge_id", 0) or 0)
        charge_bought = wf.setdefault("charge_bought", {})
        if cost_type == 0 and rc_id > 0 and int(charge_bought.get(str(rc_id), 0) or 0) >= limit:
            return
        cost = row.get("cost") or [0, 0]
        if cost_type == 1 and len(cost) >= 2 and int(cost[1]) > 0:
            ccid, camt = int(cost[0]), int(cost[1])
            if str(ccid).startswith("200"):
                ok = player_state.modify_currency(state, ccid, -camt)
            else:
                ok = player_state.consume_item(state, cid=ccid, count=camt)
            if not ok:
                return
        tq_bought[key] = prev + 1
        if cost_type == 0 and rc_id > 0:
            charge_bought[str(rc_id)] = max(int(charge_bought.get(str(rc_id), 0) or 0) + 1, prev + 1)
        for aw in row.get("award") or []:
            if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                _grant_award(state, int(aw[0]), int(aw[1]))
                meta["awards"].append((int(aw[0]), int(aw[1])))
        meta["ok"] = True

    if not isinstance(row, dict) or key in _TEQUAN_FALLBACK_SHOP:
        state_ro = _load_welfare_state(sess.uid)
        get_count, infos = _tequan_strings(state_ro)
        return [
            (
                "SEND",
                31006,
                proto_schema.encode_by_id(31006, {"success": 0, "get_count": get_count, "infos": infos}),
            )
        ]

    state = player_state.mutate_player(sess.uid, _mutate)
    get_count, infos = _tequan_strings(state)
    res = proto_schema.encode_by_id(
        31006,
        {
            "success": 1 if meta["ok"] else 0,
            "get_count": get_count,
            "infos": infos,
        },
    )
    if not meta["ok"]:
        return [("SEND", 31006, res)]
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31006, res),
        ("PUSH", 31005, proto_schema.encode_by_id(31005, {"get_count": get_count, "infos": infos})),
        ("PUSH", 31001, proto_schema.encode_by_id(31001, {"states": _build_charge_states_list(state)})),
    ]
    packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    return packets


def _build_vip_info_payload(state: dict[str, Any], show_vip: int = 0) -> dict[str, Any]:
    vip_cfg = config_loader.get_table("vipConfig")
    claimed = {str(x) for x in (state.get("vip_claimed") or [])}
    card_claimed = bool((state.get("welfare") or {}).get("vip_card_claimed", False))
    state_award = 2 if card_claimed else 1
    infos: list[tuple[str, int]] = []
    for k in sorted((int(x) for x in vip_cfg.keys() if str(x).isdigit())):
        infos.append((str(k), 0 if str(k) in claimed else 1))
    return {"state_award": state_award, "infos": infos, "show_vip": show_vip}


def _handle_11007_charge_vip(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11007, body) if body else {}
    show_vip = int(req.get("show_vip", 0) or 0)
    state = _load_welfare_state(sess.uid)
    return [
        (
            "SEND",
            31007,
            proto_schema.encode_by_id(31007, _build_vip_info_payload(state, show_vip=show_vip)),
        )
    ]


def _handle_11008_vip_buy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11008, body) if body else {}
    vip_id = int(req.get("vip_id", 0) or 0)
    vip_cfg = config_loader.get_table("vipConfig")
    row = vip_cfg.get(str(vip_id))
    meta: dict[str, Any] = {"ok": False, "awards": [], "partner_added": False}

    def _mutate(state: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(state)
        if not isinstance(row, dict):
            return
        cur_vip = int((state.get("role") or {}).get("vip_level", 0) or 0)
        if cur_vip < vip_id:
            return
        claimed = state.setdefault("vip_claimed", [])
        if vip_id in claimed or str(vip_id) in claimed:
            return
        price = row.get("privilege_price") or [200000003, 0]
        if len(price) >= 2 and int(price[1]) > 0:
            if not player_state.modify_currency(state, int(price[0]), -int(price[1])):
                return
        claimed.append(vip_id)
        for aw in row.get("privilege_award") or []:
            if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                if _grant_award(state, int(aw[0]), int(aw[1])):
                    meta["partner_added"] = True
                meta["awards"].append((int(aw[0]), int(aw[1])))
        if meta["partner_added"]:
            player_state.sync_partner_haveall(state)
        player_state.recompute_all_powers(state, include_talents_poten=True)
        meta["ok"] = True

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        _mutate(state)
        if meta["ok"]:
            player_state.save_player(sess.uid, state)
    res = proto_schema.encode_by_id(
        31008, {"success": 1 if meta["ok"] else 0, "vip_id": vip_id}
    )
    if not meta["ok"]:
        return [("SEND", 31008, res)]
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31008, res),
        ("PUSH", 31007, proto_schema.encode_by_id(31007, _build_vip_info_payload(state))),
    ]
    packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    if meta["partner_added"]:
        packets.append(("PUSH", 50005, handlers.encode_team_packet(state, team_id=1)))
    return packets


def _handle_11009_charge_card(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(11009, body) if body else {}
    vip_cfg = config_loader.get_table("vipConfig")
    meta: dict[str, Any] = {"ok": False, "awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(state)
        wf = state.setdefault("welfare", {})
        if wf.get("vip_card_claimed"):
            return
        cur_vip = str(int((state.get("role") or {}).get("vip_level", 0) or 0))
        row = vip_cfg.get(cur_vip) or vip_cfg.get("0") or {}
        for aw in row.get("month_award") or []:
            if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                _grant_award(state, int(aw[0]), int(aw[1]))
                meta["awards"].append((int(aw[0]), int(aw[1])))
        wf["vip_card_claimed"] = True
        player_state.recompute_all_powers(state, include_talents_poten=True)
        meta["ok"] = True

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        _mutate(state)
        if meta["ok"]:
            player_state.save_player(sess.uid, state)
    is_claimed = bool((state.get("welfare") or {}).get("vip_card_claimed", False))
    res = proto_schema.encode_by_id(
        31009, {"success": 1 if meta["ok"] else 0, "state": 2 if is_claimed else 1}
    )
    if not meta["ok"]:
        return [("SEND", 31009, res)]
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31009, res),
        ("PUSH", 31007, proto_schema.encode_by_id(31007, _build_vip_info_payload(state))),
    ]
    packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    return packets


def _handle_11010_test_buy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11010, body) if body else {}
    itemid = int(req.get("itemid", 0) or 0)
    rc = config_loader.get_table("rechargeConfig")
    tq_shop = _get_tequan_shop_cfg()
    libao_types = ((config_loader.get_table("welfareConfig") or {}).get("libao", {})).get("type", {})
    meta: dict[str, Any] = {"ok": False, "awards": [], "tequan_updated": False}

    def _mutate(state: dict[str, Any]) -> None:
        _ensure_welfare_and_slot5_resets(state)
        if itemid <= 0:
            return
        role = state.setdefault("role", {})
        wf = state.setdefault("welfare", {})
        row = rc.get(str(itemid))
        if not isinstance(row, dict) and itemid in _SYNTHETIC_RECHARGE_ROWS:
            row = _SYNTHETIC_RECHARGE_ROWS[itemid]
        if not isinstance(row, dict) and (
            itemid in _valid_activity_recharge_ids()
            or str(itemid) in ((state.get("tasks") or {}).get("limit_gifts") or {})
        ):
            act_lim = _activity_pack_limit(itemid)
            has_act_awards = any(bool(_aw) for _aid, _lim, _aw in (_get_activity_recharge_pack_index().get(itemid) or []))
            row = {
                "award": 0 if has_act_awards else 60,
                "fist_award": 0 if has_act_awards else 60,
                "money": _activity_pack_price(itemid),
                "buy_time": act_lim if act_lim > 0 else 1,
            }
        if isinstance(row, dict):
            bought = wf.setdefault("charge_bought", {})
            prev = int(bought.get(str(itemid), 0) or 0)
            ex_lim = _activity_pack_limit(itemid)
            matched_lim = ex_lim if ex_lim > 0 else None
            if matched_lim is not None and prev >= matched_lim:
                return
            if not _check_recharge_and_tequan_limits(wf, itemid, row, tq_shop, matched_wp_limit=matched_lim):
                return
            bought[str(itemid)] = prev + 1
            granted_10: set[int] = set()
            jade = int(row.get("award", 0) or 0)
            if jade > 0:
                _grant_award(state, 200000003, jade)
                meta["awards"].append((200000003, jade))
                granted_10.add(200000003)
            for pr in row.get("props") or []:
                if isinstance(pr, (list, tuple)) and len(pr) >= 2:
                    pcid, pqty = int(pr[0]), int(pr[1])
                    _grant_pack_award_entry(state, pcid, pqty)
                    meta["awards"].append((pcid, pqty))
                    granted_10.add(pcid)
            if _apply_tequan_purchase(state, wf, itemid, tq_shop, granted_10, meta["awards"]):
                meta["tequan_updated"] = True
            for _aid, _lim, pack_aw in (_get_activity_recharge_pack_index().get(itemid) or [])[:1]:
                for aw in pack_aw:
                    if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                        acid, aqty = int(aw[0]), int(aw[1])
                        if acid not in granted_10:
                            _grant_pack_award_entry(state, acid, aqty)
                            meta["awards"].append((acid, aqty))
                            granted_10.add(acid)
            player_state.sync_partner_haveall(state)
            player_state.recompute_all_powers(state, include_talents_poten=True)
            raw_money = int(row.get("money", 0) or 0)
            if raw_money > 0:
                add_vexp = max(10, raw_money * 10)
                role["vip_exp"] = int(role.get("vip_exp", 0) or 0) + add_vexp
                _sync_vip_level_from_exp(state)
            meta["ok"] = True
            return
        for tkey, trow in libao_types.items():
            if int((trow or {}).get("recharge_id", 0) or 0) == itemid:
                gb = wf.setdefault("gift_bought", {})
                lim = int((trow or {}).get("limit", 3) or 3)
                prev_gb = int(gb.get(str(tkey), 0) or 0)
                if prev_gb >= lim:
                    return
                gb[str(tkey)] = prev_gb + 1
                for aw in trow.get("award") or []:
                    _grant_award(state, int(aw[0]), int(aw[1]))
                    meta["awards"].append((int(aw[0]), int(aw[1])))
                pric = int(trow.get("pric", 0) or 0)
                if pric > 0:
                    add_vexp = max(10, pric * 10)
                    role["vip_exp"] = int(role.get("vip_exp", 0) or 0) + add_vexp
                    _sync_vip_level_from_exp(state)
                meta["ok"] = True
                return

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31010, proto_schema.encode_by_id(31010, {"success": 1 if meta["ok"] else 0, "itemid": itemid}))
    ]
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    if meta.get("tequan_updated"):
        get_count, tq_infos = _tequan_strings(state)
        packets.append(
            ("PUSH", 31005, proto_schema.encode_by_id(31005, {"get_count": get_count, "infos": tq_infos}))
        )
    return packets


def _handle_11011_tequan_gift_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(11011, body) if body else {}
    meta: dict[str, Any] = {"ok": False, "awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(state)
        wf = state.setdefault("welfare", {})
        rem = int(wf.get("tequan_daily_rem", 1))
        if rem <= 0:
            return
        wf["tequan_daily_rem"] = rem - 1
        vip_cfg = config_loader.get_table("vipConfig") or {}
        cur_vip = str(int((state.get("role") or {}).get("vip_level", 0) or 0))
        vip_row = vip_cfg.get(cur_vip) or vip_cfg.get("0") or {}
        daily_aw = [
            (int(a[0]), max(1, int(a[1])))
            for a in (vip_row.get("month_award") or [])
            if isinstance(a, (list, tuple)) and len(a) >= 2 and int(a[0]) > 0
        ]
        if not daily_aw:
            daily_aw = [(200000003, 100)]
        for acid, aqty in daily_aw:
            _grant_award(state, acid, aqty)
            meta["awards"].append((acid, aqty))
        tq_bought = wf.get("tequan_bought") or {}
        if any(int(v or 0) > 0 for v in tq_bought.values()):
            _grant_award(state, 203000002, 1)
            meta["awards"].append((203000002, 1))
        meta["ok"] = True

    state = player_state.mutate_player(sess.uid, _mutate)
    res = proto_schema.encode_by_id(31011, {"success": 1 if meta["ok"] else 0})
    if not meta["ok"]:
        return [("SEND", 31011, res)]
    get_count, tq_infos = _tequan_strings(state)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31011, res),
        ("PUSH", 31005, proto_schema.encode_by_id(31005, {"get_count": get_count, "infos": tq_infos})),
    ]
    packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    return packets


def _build_vip_realm_info(state: dict[str, Any]) -> tuple[str, int]:
    vip_cfg = config_loader.get_table("vipConfig")
    wf = state.get("welfare") or {}
    realm_bought = wf.get("vip_realm_bought") or {}
    is_daily = 0 if wf.get("vip_realm_daily_claimed") else 1
    parts: list[str] = []
    for k in sorted((int(x) for x in vip_cfg.keys() if str(x).isdigit())):
        ks = str(k)
        parts.append(f"{ks}#{1 if realm_bought.get(ks) else 0}")
    return "_".join(parts), is_daily


def _handle_11012_buy_vip_realm(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11012, body) if body else {}
    msg = int(req.get("msg", 1) or 1)
    realm = req.get("realm")
    vip_cfg = config_loader.get_table("vipConfig")
    if msg not in (2, 3):
        state = player_state.load_player(sess.uid)
        _ensure_welfare_and_slot5_resets(state)
        info_str, is_daily = _build_vip_realm_info(state)
        return [
            (
                "SEND",
                31012,
                proto_schema.encode_by_id(31012, {"info": info_str, "is_daily": is_daily}),
            )
        ]
    meta: dict[str, Any] = {"awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(state)
        wf = state.setdefault("welfare", {})
        role = state.get("role") or {}
        cur_vip = int(role.get("vip_level", 0) or 0)
        if msg == 2 and realm is not None:
            r_id = int(realm)
            row = vip_cfg.get(str(r_id))
            if not isinstance(row, dict) or cur_vip < r_id:
                return
            realm_bought = wf.setdefault("vip_realm_bought", {})
            if realm_bought.get(str(r_id)):
                return
            price = row.get("privilege_price") or [200000003, 0]
            if len(price) >= 2 and int(price[1]) > 0:
                if not player_state.modify_currency(state, int(price[0]), -int(price[1])):
                    return
            realm_bought[str(r_id)] = 1
            for aw in row.get("privilege_award") or []:
                if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                    _grant_award(state, int(aw[0]), int(aw[1]))
                    meta["awards"].append((int(aw[0]), int(aw[1])))
        elif msg == 3:
            if wf.get("vip_realm_daily_claimed"):
                return
            row = vip_cfg.get(str(cur_vip)) or vip_cfg.get("0") or {}
            for aw in row.get("month_award") or []:
                if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                    _grant_award(state, int(aw[0]), int(aw[1]))
                    meta["awards"].append((int(aw[0]), int(aw[1])))
            wf["vip_realm_daily_claimed"] = True

    state = player_state.mutate_player(sess.uid, _mutate)
    info_str, is_daily = _build_vip_realm_info(state)
    packets: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31012,
            proto_schema.encode_by_id(31012, {"info": info_str, "is_daily": is_daily}),
        )
    ]
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    return packets


def _handle_11530_vip_rebate_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11530, body) if body else {}
    msg = int(req.get("msg", 1) or 1)
    _ = player_state.load_player(sess.uid)
    return [
        (
            "SEND",
            31530,
            proto_schema.encode_by_id(
                31530,
                {"open": 0, "count": 0, "img_url": "", "today": 0, "msg": msg},
            ),
        )
    ]


# ---------- Wave 4B: 10807 / 11111 / 11143~11145 / 11151~11152 ----------

def _handle_10807_mail_edit(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10807, body) if body else {}
    edit_type = _safe_int(req.get("type"), 0)
    msg_text = str(req.get("msg", "") or "").strip()[:300]
    is_init = _safe_int(req.get("is_init"), 0)
    if not msg_text or is_init:
        return [("SEND", 30807, proto_schema.encode_by_id(30807, {"type": edit_type, "cool": 0}))]

    def _mutate(state: dict[str, Any]) -> None:
        wf = state.get("welfare")
        if not isinstance(wf, dict):
            wf = {}
            state["welfare"] = wf
        notes = wf.get("mail_feedback")
        if not isinstance(notes, list):
            notes = []
            wf["mail_feedback"] = notes
        notes.append({"type": edit_type, "msg": msg_text, "ts": int(time.time())})
        if len(notes) > 20:
            del notes[:-20]

    player_state.mutate_player(sess.uid, _mutate)
    return [
        (
            "SEND",
            30807,
            proto_schema.encode_by_id(30807, {"type": edit_type, "cool": 0}),
        )
    ]


def _handle_11111_get_money(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11111, body) if body else {}
    money_key = str(req.get("money", "") or "").strip()
    state = player_state.load_player(sess.uid)
    val = 0
    if money_key:
        if money_key in state.get("currencies", {}):
            val = int(state["currencies"][money_key])
        elif money_key.isdigit():
            target_cid = int(money_key)
            val = sum(
                int(it.get("count", 0))
                for it in state.get("bag", [])
                if int(it.get("cid", 0)) == target_cid and not it.get("cuid")
            )
    return [
        (
            "SEND",
            31111,
            proto_schema.encode_by_id(31111, {"money": val}),
        )
    ]


def _handle_11143_activity_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11143, body) if body else {}
    act_id = int(req.get("id", 0) or 0)
    main_id = int(req.get("main_id", 0) or 0)
    params = int(req.get("params", 0) or 0)
    state = player_state.load_player(sess.uid)
    link_cfg = config_loader.get_table("activityLinkSkinConfig") or {}
    ac = config_loader.get_table("activityConfig") or {}
    from handlers import world_init_handlers
    if act_id > 0 and (
        str(act_id) in link_cfg
        or str(act_id) in ac
        or world_init_handlers.build_paid_activity_infos(state, act_id) is not None
        or world_init_handlers.build_limited_activity_infos(state, act_id) is not None
    ):
        sub_req = proto_schema.encode_by_id(11102, {"id": act_id, "main_id": main_id, "params": str(params)})
        pushes: list[tuple[str, int, bytes]] = []
        send_31143: tuple[str, int, bytes] | None = None
        for kind, mid, pbody in world_init_handlers._handle_11102_single_activity_info(sess, sub_req):
            if mid == 31102:
                dec = proto_schema.decode_by_id(31102, pbody)
                if dec.get("infos"):
                    send_31143 = ("SEND", 31143, proto_schema.encode_by_id(31143, dec))
            else:
                pushes.append((kind, mid, pbody))
        if send_31143 is not None:
            return [*pushes, send_31143]
    claimed_map = state.get("welfare", {}).get("act_11144_claimed", {})
    claimed_cnt = len(claimed_map.get(str(act_id), [])) if isinstance(claimed_map, dict) else 0
    infos = [
        {"key": "count", "value": str(claimed_cnt)},
        {"key": "state", "value": "1" if claimed_cnt > 0 else "0"},
        {"key": "num", "value": str(claimed_cnt)},
    ]
    return [
        (
            "SEND",
            31143,
            proto_schema.encode_by_id(
                31143,
                {
                    "id": act_id,
                    "left_time": 604800,
                    "infos": infos,
                    "parms": str(params),
                    "award": "",
                },
            ),
        )
    ]


def _parse_award_entries(raw_rew: Any) -> list[tuple[int, int]]:
    parsed: list[tuple[int, int]] = []
    if isinstance(raw_rew, list):
        for entry in raw_rew:
            if isinstance(entry, (list, tuple)) and len(entry) >= 2 and str(entry[0]).isdigit():
                raw_cnt = entry[1]
                if isinstance(raw_cnt, bool) or not (isinstance(raw_cnt, (int, float)) or str(raw_cnt).isdigit()):
                    continue
                parsed.append((int(entry[0]), max(1, int(raw_cnt))))
            elif isinstance(entry, dict) and "id" in entry and str(entry["id"]).isdigit():
                raw_num = entry.get("num", 1) or 1
                if isinstance(raw_num, bool) or not (isinstance(raw_num, (int, float)) or str(raw_num).isdigit()):
                    continue
                parsed.append((int(entry["id"]), max(1, int(raw_num))))
    return parsed


def _extract_activity_rewards(act_id: int, req_infos: list[dict[str, str]] | None = None) -> list[tuple[int, int]]:
    act_cfg = config_loader.get_table("activityConfig") or {}
    row = _get_activity_variant_row(act_cfg, act_id)
    # Extract requested tier/sub-key hints from req_infos if present
    hint_keys: list[str] = []
    for it in (req_infos or []):
        v = str(it.get("value", "") or "").strip()
        if v:
            hint_keys.append(v)
    if isinstance(row, dict):
        for direct_k in ("reward", "award", "award_show"):
            parsed = _parse_award_entries(row.get(direct_k))
            if parsed:
                return parsed
        for nest_k in ("label", "sign_day", "recharge_grade", "level_award", "grade", "list", "task", "gift"):
            sub = row.get(nest_k)
            if isinstance(sub, dict) and sub:
                for hk in hint_keys:
                    if hk in sub:
                        hval = sub[hk]
                        if isinstance(hval, dict):
                            for ak in ("award", "reward", "award_show"):
                                p = _parse_award_entries(hval.get(ak))
                                if p:
                                    return p
                        elif isinstance(hval, list):
                            p = _parse_award_entries(hval)
                            if p:
                                return p
                for _sk, srow in sorted(sub.items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else 999999):
                    if isinstance(srow, dict):
                        for ak in ("award", "reward", "award_show"):
                            p = _parse_award_entries(srow.get(ak))
                            if p:
                                return p
                    elif isinstance(srow, list):
                        p = _parse_award_entries(srow)
                        if p:
                            return p
    sd_cfg = config_loader.get_table("sevenDayTargetConfig") or {}
    for hk in hint_keys:
        if hk in sd_cfg and isinstance(sd_cfg[hk], dict):
            p = _parse_award_entries(sd_cfg[hk].get("award"))
            if p:
                return p
    return [(200000003, 50), (200000001, 5000)]


def _handle_11144_activity_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11144, body) if body else {}
    act_id = int(req.get("id", 0) or 0)
    main_id = int(req.get("main_id", 0) or 0)
    req_infos = [
        {"key": str(item.get("key", "")), "value": str(item.get("value", ""))}
        for item in (req.get("infos") or [])
        if isinstance(item, dict)
    ]
    link_cfg = config_loader.get_table("activityLinkSkinConfig") or {}
    ac_tbl = config_loader.get_table("activityConfig") or {}
    if act_id > 0 and (str(act_id) in link_cfg or str(act_id) in ac_tbl):
        from handlers import world_init_handlers
        sub_req = proto_schema.encode_by_id(11103, {"id": act_id, "main_id": main_id, "infos": req_infos})
        sub_pkts = world_init_handlers._handle_11103_get_activity_award(sess, sub_req)
        out_pkts: list[tuple[str, int, bytes]] = []
        for kind, mid, pbody in sub_pkts:
            if mid == 31103:
                dec = proto_schema.decode_by_id(31103, pbody)
                out_pkts.append((kind, 31144, proto_schema.encode_by_id(31144, dec)))
            else:
                out_pkts.append((kind, mid, pbody))
        if out_pkts:
            return out_pkts
    claim_key = "|".join(f"{x['key']}={x['value']}" for x in req_infos) or "default"
    meta: dict[str, Any] = {"awards": [], "success": 1}

    def _mutate(state: dict[str, Any]) -> None:
        ac = config_loader.get_table("activityConfig") or {}
        if act_id <= 0 or (ac and str(act_id) not in ac):
            meta["success"] = 0
            return
        wf = state.setdefault("welfare", {})
        claimed_map = wf.setdefault("act_11144_claimed", {})
        if not isinstance(claimed_map, dict):
            claimed_map = {}
            wf["act_11144_claimed"] = claimed_map
        act_list = claimed_map.setdefault(str(act_id), [])
        if claim_key in act_list or len(act_list) >= 20:
            meta["success"] = 0
            return
        for cid, cnt in _extract_activity_rewards(act_id, req_infos):
            _grant_pack_award_entry(state, cid, cnt)
            meta["awards"].append((cid, cnt))
        player_state.sync_partner_haveall(state)
        player_state.recompute_all_powers(state, include_talents_poten=True)
        act_list.append(claim_key)

    state = player_state.mutate_player(sess.uid, _mutate)
    resp_infos = req_infos or [{"key": "status", "value": "1"}, {"key": "code", "value": "0"}]
    packets: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31144,
            proto_schema.encode_by_id(
                31144,
                {"id": act_id, "success": meta["success"], "infos": resp_infos},
            ),
        )
    ]
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    return packets


def _handle_11145_manghe_post(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11145, body) if body else {}
    code = int(req.get("code", 0) or 0)
    address = str(req.get("address", "") or "")
    user_name = str(req.get("user_name", "") or "")
    tel = str(req.get("tel", "") or "")
    meta: dict[str, Any] = {"awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        if code <= 0:
            return
        wf = state.setdefault("welfare", {})
        posts = wf.setdefault("manghe_posts", {})
        if not isinstance(posts, dict):
            posts = {}
            wf["manghe_posts"] = posts
        if len(posts) >= 20 and str(code) not in posts:
            return
        first_claim = str(code) not in posts
        posts[str(code)] = {
            "address": address,
            "user_name": user_name,
            "tel": tel,
            "ts": int(time.time()),
        }
        if first_claim:
            _grant_award(state, 200000003, 100)
            meta["awards"].append((200000003, 100))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31145,
            proto_schema.encode_by_id(
                31145,
                {"act_id": code or 9202100, "item": 200000002, "left_time": 604800, "state": "1#0"},
            ),
        )
    ]
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    return packets


def _handle_11151_central_activity_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11151, body) if body else {}
    act_id = str(req.get("act_id", "") or "")
    state = player_state.load_player(sess.uid)
    pid = int(state.get("player_id", 10001) or 10001)
    claimed = state.get("welfare", {}).get("central_claimed", [])
    claimed_cnt = len(claimed) if isinstance(claimed, list) else 0
    return [
        (
            "SEND",
            31151,
            proto_schema.encode_by_id(
                31151,
                {
                    "playerid": pid,
                    "dlc": act_id,
                    "infos": [
                        {"key": "state", "value": "1"},
                        {"key": "num", "value": str(claimed_cnt)},
                    ],
                },
            ),
        )
    ]


def _handle_11152_central_activity_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11152, body) if body else {}
    act_type = int(req.get("type", 0) or 0)
    raw_num = int(req.get("num", 1) or 0)
    num = max(1, raw_num)
    claim_key = f"{act_type}:{num}"
    meta: dict[str, Any] = {"awards": [], "success": 1}

    def _mutate(state: dict[str, Any]) -> None:
        ac = config_loader.get_table("activityConfig") or {}
        if act_type <= 0 or raw_num <= 0 or raw_num > 10:
            meta["success"] = 0
            return
        # Whitelist guard: must be a real activityConfig ID or known central activity slot (1..10)
        if str(act_type) not in ac and act_type > 10:
            meta["success"] = 0
            return
        wf = state.setdefault("welfare", {})
        claimed = wf.setdefault("central_claimed", [])
        if not isinstance(claimed, list):
            claimed = []
            wf["central_claimed"] = claimed
        if claim_key in claimed or len(claimed) >= 30:
            meta["success"] = 0
            return
        if str(act_type) in ac:
            cfg_awards = _extract_activity_rewards(act_type)
            for acid, aqty in cfg_awards:
                _grant_pack_award_entry(state, acid, aqty)
                meta["awards"].append((acid, aqty))
            player_state.sync_partner_haveall(state)
            player_state.recompute_all_powers(state, include_talents_poten=True)
        else:
            jade_qty = 50 * min(num, 10)
            _grant_award(state, 200000003, jade_qty)
            meta["awards"].append((200000003, jade_qty))
            player_state.recompute_all_powers(state, include_talents_poten=True)
        claimed.append(claim_key)

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31152,
            proto_schema.encode_by_id(
                31152,
                {
                    "id": act_type,
                    "success": meta["success"],
                    "infos": [
                        {"key": "num", "value": str(num)},
                        {"key": "claimed", "value": str(meta["success"])},
                    ],
                },
            ),
        )
    ]
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    return packets


# ---------- Wave 5B: 11107 / 11114 / 11134~11135 / 11150 / 11315 ----------

def _handle_11107_activity_end(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11107, body) if body else {}
    act_id = int(req.get("id", 0) or 0)

    def _mutate(state: dict[str, Any]) -> None:
        if act_id <= 0:
            return
        wf = state.setdefault("welfare", {})
        ended = wf.setdefault("ended_acts", [])
        if isinstance(ended, list) and act_id not in ended:
            ended.append(act_id)

    player_state.mutate_player(sess.uid, _mutate)
    return []


def _handle_11114_wenjuan_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11114, body) if body else {}
    act_id = int(req.get("act_id", 0) or 0)
    cons = list(req.get("cons") or [])
    meta: dict[str, Any] = {"awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        if act_id <= 0:
            return
        wf = state.setdefault("welfare", {})
        answers = wf.setdefault("wenjuan_answers", {})
        first_submit = str(act_id) not in answers
        if first_submit and len(answers) >= 10:
            return
        answers[str(act_id)] = cons
        ready = wf.setdefault("wenjuan_ready", [])
        if isinstance(ready, list) and str(act_id) not in ready and len(ready) < 10:
            ready.append(str(act_id))
        claimed = wf.setdefault("wenjuan_claimed", [])
        if first_submit:
            if isinstance(claimed, list) and str(act_id) not in claimed and len(claimed) < 10:
                claimed.append(str(act_id))
                _grant_award(state, 200000003, 100)
                meta["awards"] = [(200000003, 100)]

    state = player_state.mutate_player(sess.uid, _mutate)
    if not meta["awards"]:
        return []
    return handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH")


def _handle_11134_wenjuan_detail(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11134, body) if body else {}
    wj_id = str(req.get("wj_id", "1") or "1")
    state = player_state.load_player(sess.uid)
    wf = state.get("welfare") or {}
    claimed = wf.get("wenjuan_claimed") or []
    ready = wf.get("wenjuan_ready") or []
    if wj_id in claimed:
        is_awarded = 2
    elif wj_id in ready:
        is_awarded = 1
    else:
        is_awarded = 0
    return [
        (
            "SEND",
            31134,
            proto_schema.encode_by_id(
                31134,
                {
                    "wj_id": wj_id,
                    "detail": [
                        {
                            "wj_id": wj_id,
                            "id": 1,
                            "qs_title": "您对山海经体验满意吗？",
                            "qs_type": 1,
                            "qs_limit": 1,
                            "qs_nec": 1,
                            "content": ["非常满意", "满意", "一般"],
                            "qs_index": 1,
                            "number": 1,
                        }
                    ],
                    "award": is_awarded,
                    "award_list": "200000003#100",
                },
            ),
        )
    ]


def _handle_11135_wenjuan_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11135, body) if body else {}
    wj_id = str(req.get("wj_id", "") or "").strip()
    meta: dict[str, Any] = {"awards": [], "claimed": False}

    def _mutate(state: dict[str, Any]) -> None:
        if not wj_id:
            return
        wf = state.setdefault("welfare", {})
        claimed = wf.setdefault("wenjuan_claimed", [])
        if wj_id in claimed:
            meta["claimed"] = True
            return
        answers_map = wf.get("wenjuan_answers") or {}
        direct_claims = [w for w in claimed if str(w) not in answers_map]
        if len(direct_claims) >= 10:
            return
        ready = wf.setdefault("wenjuan_ready", [])
        if isinstance(ready, list) and wj_id not in ready and len(ready) < 10:
            ready.append(wj_id)
        claimed.append(wj_id)
        _grant_award(state, 200000003, 100)
        meta["awards"] = [(200000003, 100)]
        meta["claimed"] = True

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31135,
            proto_schema.encode_by_id(31135, {"wj_id": wj_id or "1", "state": 2 if meta["claimed"] else 0}),
        )
    ]
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    return packets


def _handle_11150_ad_post(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11150, body) if body else {}
    params = str(req.get("params", "") or "")
    awards: list[tuple[int, int]] = []

    def _mutate(state: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(state)
        wf = state.setdefault("welfare", {})
        today_cnt = int(wf.get("ad_views_today", 0) or 0)
        if today_cnt >= 5:
            return
        wf["ad_views_today"] = today_cnt + 1
        wf["ad_views"] = int(wf.get("ad_views", 0) or 0) + 1
        wf["last_ad_params"] = params
        _grant_award(state, 200000003, 30)
        awards.append((200000003, 30))

    state = player_state.mutate_player(sess.uid, _mutate)
    if not awards:
        return [("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": [{"key": k, "value": str(v)} for k, v in player_state.get_role_kv(state)]}))]
    return handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH")

def _handle_11315_chat_redbag_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11315, body) if body else {}
    rb_raw = str(req.get("id", "1") or "1").strip()
    rb_id = int(rb_raw) if rb_raw.isdigit() else 1
    awards: list[tuple[int, int]] = []
    suc = 0

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal suc
        player_state.ensure_welfare_period_resets(state)
        wf = state.setdefault("welfare", {})
        today_str = str(wf.get("last_reset_day") or time.strftime("%Y-%m-%d"))
        if str(wf.get("chat_redbag_date", "") or "") != today_str:
            wf["chat_redbag_date"] = today_str
            wf["chat_redbag_today"] = 0
        if not rb_raw or int(wf.get("chat_redbag_today", 0) or 0) >= 5:
            return
        claimed = wf.setdefault("claimed_chat_redbags", [])
        if rb_raw in claimed:
            return
        claimed.append(rb_raw)
        wf["chat_redbag_today"] = int(wf.get("chat_redbag_today", 0) or 0) + 1
        sent = wf.setdefault("sent_redbags", [])
        if isinstance(sent, list):
            sent.append({"id": rb_raw, "ts": int(time.time())})
            if len(sent) > 20:
                del sent[:-20]
        _grant_award(state, 200000001, 5000)
        awards.append((200000001, 5000))
        suc = 1

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31315,
            proto_schema.encode_by_id(31315, {"id": rb_id, "success": suc}),
        )
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    return packets


# ---------- Wave 6B: 11308~11309 Customer & 13601~13602 KTV ----------

def _make_customer_chat_info(state: dict[str, Any], content: str, to_pid: str = "") -> dict[str, Any]:
    role = state.get("role") or {}
    return {
        "player_id": str(role.get("player_id", 10001)),
        "name": str(role.get("role_name") or role.get("name") or "山海少侠"),
        "vip": int(role.get("vip_level", role.get("vip", 0)) or 0),
        "time": int(time.time()),
        "content": content,
        "to_player_id": to_pid,
        "type": 1,
        "iscustomer": 1,
    }


def _handle_11308_customer_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11308, body) if body else {}
    infos = str(req.get("infos", "") or "")
    to_pid = str(req.get("to_player_id", "") or "")
    meta: dict[str, Any] = {"chat": {}}

    def _mutate(state: dict[str, Any]) -> None:
        wf = state.setdefault("welfare", {})
        chats = wf.setdefault("customer_chats", [])
        entry = _make_customer_chat_info(state, infos, to_pid)
        if isinstance(chats, list):
            chats.append(entry)
            if len(chats) > 30:
                del chats[:-30]
        meta["chat"] = entry

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 31308, proto_schema.encode_by_id(31308, {"infos": meta["chat"]}))]


def _handle_11309_customer_old_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11309, body) if body else {}
    to_pid = str(req.get("to_playreid", "") or "")
    state = player_state.load_player(sess.uid)
    chats = list(((state.get("welfare") or {}).get("customer_chats") or []))
    if not chats:
        chats = [_make_customer_chat_info(state, "欢迎来到山海经客服中心", to_pid)]
    return [
        (
            "SEND",
            31309,
            proto_schema.encode_by_id(31309, {"chats": chats, "to_playerid": to_pid}),
        )
    ]


def _handle_13601_ktv_main_mes(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(13601, body) if body else {}
    state = player_state.load_player(sess.uid)
    pname = str((state.get("role") or {}).get("role_name") or (state.get("role") or {}).get("name") or "山海少侠")
    ktv_list = [
        {"type_num": 1, "has_num": 1, "is_my": 1, "rank_list": [pname, "九尾灵狐"]},
        {"type_num": 2, "has_num": 1, "is_my": 0, "rank_list": ["穷奇", "青龙"]},
        {"type_num": 3, "has_num": 0, "is_my": 0, "rank_list": ["白泽"]},
    ]
    return [("SEND", 33601, proto_schema.encode_by_id(33601, {"ktv_list": ktv_list}))]


def _handle_13602_ktv_room_data(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(13602, body) if body else {}
    room_type = int(req.get("room_type", 1) or 1)
    state = player_state.load_player(sess.uid)
    pname = str((state.get("role") or {}).get("role_name") or (state.get("role") or {}).get("name") or "山海少侠")
    room_list = [
        {"rank_num": 1, "name_txt": pname, "model_id": 12010205},
        {"rank_num": 2, "name_txt": "九尾灵狐", "model_id": 12010205},
    ]
    return [
        (
            "SEND",
            33602,
            proto_schema.encode_by_id(
                33602, {"room_type": room_type, "room_list": room_list}
            ),
        )
    ]


def register(handlers_dict: dict[int, Any]) -> None:
    """Register DianJin, Mail, Charge/Gift/Privilege/VIP, Welfare, and KTV/Customer handlers."""
    handlers_dict[11201] = _handle_11201_dianjin_info
    handlers_dict[11202] = _handle_11202_dianjin_get
    handlers_dict[10801] = _handle_10801_mail_list
    handlers_dict[10802] = _handle_10802_mail_del_read
    handlers_dict[10803] = _handle_10803_mail_all_receive
    handlers_dict[10804] = _handle_10804_mail_receive
    handlers_dict[10805] = _handle_10805_mail_delete
    handlers_dict[10806] = _handle_10806_mail_read
    handlers_dict[10807] = _handle_10807_mail_edit
    handlers_dict[11001] = _handle_11001_charge_info
    handlers_dict[11002] = _handle_11002_charge_item
    handlers_dict[11003] = _handle_11003_charge_gift_info
    handlers_dict[11004] = _handle_11004_charge_gift_get
    handlers_dict[11005] = _handle_11005_tequan_info
    handlers_dict[11006] = _handle_11006_tequan_buy
    handlers_dict[11007] = _handle_11007_charge_vip
    handlers_dict[11008] = _handle_11008_vip_buy
    handlers_dict[11009] = _handle_11009_charge_card
    handlers_dict[11010] = _handle_11010_test_buy
    handlers_dict[11011] = _handle_11011_tequan_gift_get
    handlers_dict[11012] = _handle_11012_buy_vip_realm
    handlers_dict[11107] = _handle_11107_activity_end
    handlers_dict[11111] = _handle_11111_get_money
    handlers_dict[11114] = _handle_11114_wenjuan_send
    handlers_dict[11134] = _handle_11134_wenjuan_detail
    handlers_dict[11135] = _handle_11135_wenjuan_award
    handlers_dict[11143] = _handle_11143_activity_info
    handlers_dict[11144] = _handle_11144_activity_award
    handlers_dict[11145] = _handle_11145_manghe_post
    handlers_dict[11150] = _handle_11150_ad_post
    handlers_dict[11151] = _handle_11151_central_activity_info
    handlers_dict[11152] = _handle_11152_central_activity_get
    handlers_dict[11308] = _handle_11308_customer_send
    handlers_dict[11309] = _handle_11309_customer_old_send
    handlers_dict[11315] = _handle_11315_chat_redbag_send
    handlers_dict[11530] = _handle_11530_vip_rebate_info
    handlers_dict[13601] = _handle_13601_ktv_main_mes
    handlers_dict[13602] = _handle_13602_ktv_room_data
