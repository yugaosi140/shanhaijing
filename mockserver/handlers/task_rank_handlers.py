"""Task, achievement, and ranking protocol handlers (130xx, 125xx, 117xx)."""

from __future__ import annotations

import datetime
import math
import os
import re
import sys
import time
from typing import Any

_HANDLERS_DIR = os.path.dirname(os.path.abspath(__file__))
_MOCK_DIR = os.path.dirname(_HANDLERS_DIR)
if _MOCK_DIR not in sys.path:
    sys.path.insert(0, _MOCK_DIR)

import config_loader
import handlers
import player_state
import proto_schema


_EXPLORE_PASS_INDEX_CACHE: dict[int, int] | None = None


def _get_pass_number(fb_id: int) -> int:
    """Return 1-based global stage pass number for ``fb_id`` from exploreConfig."""
    global _EXPLORE_PASS_INDEX_CACHE
    if _EXPLORE_PASS_INDEX_CACHE is None:
        explore = config_loader.get_table("exploreConfig")
        ordered = sorted(int(k) for k in explore.keys() if str(k).isdigit())
        _EXPLORE_PASS_INDEX_CACHE = {fid: idx + 1 for idx, fid in enumerate(ordered)}
    return _EXPLORE_PASS_INDEX_CACHE.get(int(fb_id), 1)


_grant_awards = handlers.grant_awards


def _count_equipped_items(state: dict[str, Any]) -> int:
    total = 0
    for eq_map in (state.get("partner_equips") or {}).values():
        if isinstance(eq_map, dict):
            total += sum(1 for v in eq_map.values() if v)
    for car_uid in (state.get("partner_cars") or {}).values():
        if car_uid:
            total += 1
    if total == 0:
        total = sum(1 for it in state.get("bag", []) if it.get("cuid"))
    return total


def _compute_main_task_progress(state: dict[str, Any], task_id: int) -> int:
    """Compute real player progress for MaintaskConfig entry ``task_id``."""
    mt_cfg = config_loader.get_table("MaintaskConfig")
    row = mt_cfg.get(str(int(task_id)))
    if not isinstance(row, dict):
        return 0
    dec = str(row.get("dec", ""))
    partners = state.get("partners") or []
    team1 = (state.get("teams") or {}).get("1") or {}
    friends = state.get("friends") or {}
    dp = (state.get("tasks") or {}).get("daily_progress") or {}

    if "通关第" in dec:
        fb_id = int((state.get("role") or {}).get("fb_id", 401010001))
        return _get_pass_number(fb_id)
    if "任意异兽达到" in dec:
        return max((int(p.get("level", 1)) for p in partners), default=0)
    m_multi = re.search(r"(\d+)个异兽达到(\d+)级", dec)
    if m_multi:
        target_lv = int(m_multi.group(2))
        return sum(1 for p in partners if int(p.get("level", 1)) >= target_lv)
    if "穿戴" in dec:
        return _count_equipped_items(state)
    if "上阵" in dec:
        return len(team1.get("form_list") or [])
    if "孵化" in dec:
        return max(int((state.get("recruit") or {}).get("total_pulls", 0)), int(dp.get("recruit", 0)))
    if "好友" in dec:
        return len(friends.get("list") or [])
    if "友情点" in dec:
        return max(len(friends.get("sent_uids") or []), int(dp.get("2", 0)))
    if "地榜" in dec:
        arena = state.get("arena") or {}
        return max(len(arena.get("records") or []), int(dp.get("arena", 0)), int(dp.get("5", 0)))
    return int(row.get("maximum", 1))


def _get_current_main_task_id(state: dict[str, Any]) -> int:
    mt_cfg = config_loader.get_table("MaintaskConfig")
    ordered = sorted(int(k) for k in mt_cfg.keys() if str(k).isdigit())
    if not ordered:
        return 10001
    tasks = state.setdefault("tasks", {})
    claimed = {int(x) for x in (tasks.get("main_claimed") or [])}
    cur = int(tasks.get("main_idx", ordered[0]))
    if cur not in claimed and str(cur) in mt_cfg:
        return cur
    for tid in ordered:
        if tid not in claimed:
            tasks["main_idx"] = tid
            return tid
    tasks["main_idx"] = ordered[-1]
    return ordered[-1]


# ---------- 130xx: Main Task ----------

def _handle_13001_main_task_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    task_id = _get_current_main_task_id(state)
    comnum = _compute_main_task_progress(state, task_id)
    return [("SEND", 33001, proto_schema.encode_by_id(33001, {"taskid": task_id, "comnum": comnum}))]


def _handle_13002_com_main_task(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(13002, body) if body else {}
    req_tid = int(req.get("taskid", 0))
    mt_cfg = config_loader.get_table("MaintaskConfig")
    ordered = sorted(int(k) for k in mt_cfg.keys() if str(k).isdigit())

    awards: list[tuple[int, int]] = []
    suc = 0
    claimed_tid = req_tid

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal suc, claimed_tid, awards
        tasks = state.setdefault("tasks", {})
        cur_tid = _get_current_main_task_id(state)
        target_tid = req_tid if req_tid and str(req_tid) in mt_cfg else cur_tid
        claimed = [int(x) for x in (tasks.get("main_claimed") or [])]
        row = mt_cfg.get(str(target_tid))
        if not isinstance(row, dict) or target_tid in claimed:
            return
        prog = _compute_main_task_progress(state, target_tid)
        need = int(row.get("maximum", 0))
        if prog < need:
            return
        claimed.append(target_tid)
        tasks["main_claimed"] = claimed
        next_tid = target_tid
        for tid in ordered:
            if tid not in claimed:
                next_tid = tid
                break
        tasks["main_idx"] = next_tid
        awards = _grant_awards(state, row.get("award") or [])
        suc = 1
        claimed_tid = target_tid

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 33002, proto_schema.encode_by_id(33002, {"suc": suc, "taskid": claimed_tid})),
    ]
    next_id = _get_current_main_task_id(new_state)
    packets.append(
        ("PUSH", 33001, proto_schema.encode_by_id(33001, {"taskid": next_id, "comnum": _compute_main_task_progress(new_state, next_id)}))
    )
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    return packets


def _handle_13003_brood_maintask_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    tasks = state.get("tasks") or {}
    task_id = int(tasks.get("brood_task_id", 1))
    pulls = int((state.get("recruit") or {}).get("total_pulls", 0))
    return [("SEND", 33003, proto_schema.encode_by_id(33003, {"task_id": task_id, "count": pulls}))]


_BROOD_TASK_MILESTONES: tuple[int, ...] = (1, 5, 10, 20, 30, 50, 80, 100, 150, 200)


def _handle_13004_brood_maintask_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(13004, body) if body else {}
    req_tid = int(req.get("task_id", 0) or 0)
    awards: list[tuple[int, int]] = []

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal awards
        tasks = state.setdefault("tasks", {})
        cur_tid = int(tasks.get("brood_task_id", 1) or 1)
        if req_tid <= 0 or req_tid != cur_tid or req_tid > len(_BROOD_TASK_MILESTONES):
            return
        pulls = int((state.get("recruit") or {}).get("total_pulls", 0) or 0)
        need_pulls = _BROOD_TASK_MILESTONES[req_tid - 1]
        if pulls < need_pulls:
            return
        claimed = [int(x) for x in (tasks.get("brood_claimed") or [])]
        if req_tid not in claimed:
            claimed.append(req_tid)
            tasks["brood_claimed"] = claimed
            tasks["brood_task_id"] = req_tid + 1
            awards = _grant_awards(state, [[200000003, 50], [200000002, 20000]])

    new_state = player_state.mutate_player(sess.uid, _mutate)
    tasks = new_state.get("tasks") or {}
    pulls = int((new_state.get("recruit") or {}).get("total_pulls", 0))
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 33003, proto_schema.encode_by_id(33003, {"task_id": int(tasks.get("brood_task_id", req_tid + 1)), "count": pulls})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    return packets


# ---------- 125xx: Daily / Achievement / FuYuan ----------

def _safe_nonneg_int(val: Any, default: int = 0) -> int:
    if isinstance(val, bool) or val is None:
        return default
    if isinstance(val, int):
        return val if val >= 0 else 0
    if isinstance(val, float):
        if not math.isfinite(val):
            return default
        iv = int(val)
        return iv if iv >= 0 else 0
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return default
        try:
            v = int(s, 10)
        except ValueError:
            try:
                fv = float(s)
                if not math.isfinite(fv):
                    return default
                v = int(fv)
            except (ValueError, OverflowError):
                return default
        return v if v >= 0 else 0
    return default


def _compute_daily_progress(state: dict[str, Any], tid_str: str) -> int:
    tasks = state.get("tasks") or {}
    dp = tasks.get("daily_progress") or {}
    saved = _safe_nonneg_int(dp.get(tid_str, 0))
    guild = state.get("guild") or {}
    friends = state.get("friends") or {}
    adventure = state.get("adventure") or {}
    recruit = state.get("recruit") or {}
    arena = state.get("arena") or {}
    tower = state.get("tower") or {}
    daily_fb = state.get("daily_fb") or {}
    camp_story = state.get("camp_story") or {}
    dianjin = state.get("dianjin") or {}

    auto_val = 0
    if tid_str == "1":
        auto_val = 1
    elif tid_str == "2":
        auto_val = max(len(friends.get("sent_uids") or []), _safe_nonneg_int(dp.get("friend_gift", 0)))
    elif tid_str == "3":
        auto_val = max(len(adventure.get("dispatch_tasks") or []), _safe_nonneg_int(dp.get("dispatch", 0)))
    elif tid_str == "4":
        auto_val = max(_safe_nonneg_int(recruit.get("total_pulls", 0)), _safe_nonneg_int(dp.get("recruit", 0)))
    elif tid_str == "5":
        auto_val = max(len(arena.get("records") or []), _safe_nonneg_int(dp.get("arena", 0)))
    elif tid_str == "6":
        auto_val = max(_safe_nonneg_int(adventure.get("fast_used", 0)), _safe_nonneg_int(dp.get("fast", 0)))
    elif tid_str == "7":
        auto_val = max(0, _safe_nonneg_int(tower.get("max_floor", 1), 1) - 1, _safe_nonneg_int(dp.get("tower", 0)))
    elif tid_str == "8":
        auto_val = max(0, 2 - _safe_nonneg_int(guild.get("boss_times", 2), 2), _safe_nonneg_int(guild.get("boss_kills", 0)), _safe_nonneg_int(dp.get("guild_boss", 0)))
    elif tid_str == "9":
        auto_val = max(_safe_nonneg_int(guild.get("donate_used", 0)), _safe_nonneg_int(dp.get("guild_donate", 0)))
    elif tid_str == "10":
        passed_cnt = sum(len(v) for v in (camp_story.get("passed") or {}).values() if isinstance(v, (list, dict)))
        auto_val = max(passed_cnt, _safe_nonneg_int(dp.get("camp_story", 0)))
    elif tid_str == "11":
        used_cnt = sum(_safe_nonneg_int(v) for v in (daily_fb.get("used") or {}).values())
        auto_val = max(used_cnt, _safe_nonneg_int(dp.get("daily_fb", 0)))
    elif tid_str == "12":
        auto_val = max(_safe_nonneg_int(dianjin.get("used_free", 0)) + _safe_nonneg_int(dianjin.get("used_diamond", 0)), _safe_nonneg_int(dp.get("dianjin", 0)))
    return max(saved, auto_val)


def _build_res_richang_info(state: dict[str, Any]) -> dict[str, Any]:
    dc = config_loader.get_table("dailyConfig")
    task_map = dc.get("task") or {}
    tasks = state.get("tasks") or {}
    claimed = {str(x) for x in (tasks.get("daily_claimed") or [])}
    boxes = [int(x) for x in (tasks.get("daily_boxes") or [])]

    pro_list: list[dict[str, Any]] = []
    active = 0
    for tid_str in sorted(task_map.keys(), key=lambda x: int(x) if str(x).isdigit() else 9999):
        row = task_map[tid_str]
        is_claimed = 1 if tid_str in claimed else 0
        if is_claimed:
            active += int(row.get("activity_level", 0))
        prog = _compute_daily_progress(state, str(tid_str))
        pro_list.append({"key": str(tid_str), "value": prog, "value1": is_claimed})

    active = max(active, int(tasks.get("daily_active", 0)))
    iso_week = max(1, int(datetime.date.today().isocalendar().week))
    return {
        "active": active,
        "get_list": boxes,
        "pro_list": pro_list,
        "zl_open": 1,
        "week": iso_week,
    }


def _push_reddot_packet(state: dict[str, Any]) -> tuple[str, int, bytes]:
    from handlers import world_init_handlers

    return world_init_handlers.build_reddot_info_packet(state, kind="PUSH")


def _ensure_tasks_daily_reset(state: dict[str, Any]) -> bool:
    """Delegate daily tasks calendar rollover to unified player_state helper."""
    return player_state.ensure_tasks_daily_reset(state)


def _handle_12501_richang_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    _ensure_tasks_daily_reset(state)
    return [("SEND", 32501, proto_schema.encode_by_id(32501, _build_res_richang_info(state)))]


def _handle_12502_richang_submit(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(12502, body) if body else {}
    idx = str(int(req.get("idx", 0)))
    dc = config_loader.get_table("dailyConfig")
    task_map = dc.get("task") or {}
    awards: list[tuple[int, int]] = []

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal awards
        _ensure_tasks_daily_reset(state)
        tasks = state.setdefault("tasks", {})
        claimed = [str(x) for x in (tasks.get("daily_claimed") or [])]
        target_ids = (
            sorted(task_map.keys(), key=lambda x: int(x) if str(x).isdigit() else 9999)
            if idx == "0"
            else ([idx] if idx in task_map else [])
        )
        all_aw: list[Any] = []
        gained_act = 0
        for tid in target_ids:
            row = task_map.get(tid)
            if not isinstance(row, dict) or tid in claimed:
                continue
            prog = _compute_daily_progress(state, tid)
            if prog < int(row.get("maximum", 1)):
                continue
            claimed.append(tid)
            gained_act += int(row.get("activity_level", 0))
            all_aw.extend(row.get("award") or [])
        if all_aw or gained_act > 0:
            tasks["daily_claimed"] = claimed
            tasks["daily_active"] = int(tasks.get("daily_active", 0)) + gained_act
            awards = _grant_awards(state, all_aw)

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    packets.append(("PUSH", 32501, proto_schema.encode_by_id(32501, _build_res_richang_info(new_state))))
    packets.append(_push_reddot_packet(new_state))
    return packets


def _daily_active_boxes(dc: dict[str, Any], state: dict[str, Any]) -> list[dict[str, Any]]:
    raw_active = dc.get("active")
    if isinstance(raw_active, list) and raw_active:
        return raw_active
    role = state.get("role") if isinstance(state.get("role"), dict) else {}
    open_day = max(1, int(role.get("open_day", 1) or 1))
    cycles = dc.get("active_cycle_day") or []
    for idx_c, span in enumerate(cycles, start=1):
        if isinstance(span, (list, tuple)) and len(span) >= 2:
            if int(span[0]) <= open_day <= int(span[1]):
                boxes = dc.get(f"active_{idx_c}")
                if isinstance(boxes, list) and boxes:
                    return boxes
    for k in ("active_1", "active_2", "active_3", "active_4"):
        boxes = dc.get(k)
        if isinstance(boxes, list) and boxes:
            return boxes
    return []


def _handle_12503_richang_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(12503, body) if body else {}
    req_val = int(req.get("idx", 0))
    dc = config_loader.get_table("dailyConfig")
    awards: list[tuple[int, int]] = []

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal awards
        _ensure_tasks_daily_reset(state)
        active_list = _daily_active_boxes(dc, state)
        tasks = state.setdefault("tasks", {})
        boxes = [int(x) for x in (tasks.get("daily_boxes") or [])]
        target_box = None
        for b in active_list:
            if int(b.get("value", 0)) == req_val:
                target_box = b
                break
        if target_box is None and 1 <= req_val <= len(active_list):
            target_box = active_list[req_val - 1]
        if target_box is None:
            return
        box_val = int(target_box.get("value", req_val))
        if box_val in boxes:
            return
        info = _build_res_richang_info(state)
        if int(info["active"]) < box_val:
            return
        boxes.append(box_val)
        tasks["daily_boxes"] = boxes
        awards = _grant_awards(state, target_box.get("award") or [])

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    packets.append(("PUSH", 32501, proto_schema.encode_by_id(32501, _build_res_richang_info(new_state))))
    packets.append(_push_reddot_packet(new_state))
    return packets


def _compute_achievement_progress(state: dict[str, Any], ach_type: int) -> int:
    role = state.get("role") or {}
    partners = state.get("partners") or []
    friends = state.get("friends") or {}
    guild = state.get("guild") or {}
    arena = state.get("arena") or {}
    tasks = state.get("tasks") or {}
    recruit = state.get("recruit") or {}
    camp_story = state.get("camp_story") or {}
    daily_fb = state.get("daily_fb") or {}
    bag = state.get("bag") or []
    eq_cfg = config_loader.get_table("equipmentConfig")

    if ach_type == 1:
        return int(role.get("level", 1))
    if ach_type == 2:
        return max((int(p.get("level", 1)) for p in partners), default=0)
    if ach_type == 3:
        return len(friends.get("list") or [])
    if ach_type == 4:
        in_guild = 1 if int(guild.get("id", 0) or 0) > 0 else 0
        donate_cnt = max(int(guild.get("donate_total", 0) or 0), int(guild.get("donate_used", 0) or 0))
        return max(in_guild, donate_cnt)
    if ach_type == 5:
        return int(guild.get("boss_kills", 0))
    if ach_type == 6:
        return sum(len(v) for v in (camp_story.get("passed") or {}).values() if isinstance(v, (list, dict)))
    if ach_type in (7, 8, 20):
        target_q = 3 if ach_type == 7 else (4 if ach_type == 8 else 5)
        cnt = 0
        for it in bag:
            if int(it.get("type", 1)) == 2 or str(it.get("cid", "")).startswith("206"):
                row = eq_cfg.get(str(int(it.get("cid", 0)))) or {}
                if int(row.get("quality", 0)) >= target_q:
                    cnt += int(it.get("count", 1))
        return cnt
    if ach_type in (9, 10, 11, 21, 22):
        star_map = {9: 4, 10: 5, 11: 6, 21: 9, 22: 10}
        need_star = star_map[ach_type]
        return sum(1 for p in partners if int(p.get("star", 0)) >= need_star)
    if ach_type == 12:
        return int(arena.get("score", 1000))
    if ach_type == 13:
        return int(tasks.get("car_synth_count", 0))
    if ach_type == 14:
        return sum(int(v) for v in (daily_fb.get("used") or {}).values())
    if ach_type == 15:
        team1 = (state.get("teams") or {}).get("1") or {}
        return int(team1.get("combat", 0)) or sum(int(p.get("power", 0)) for p in partners[:5])
    if ach_type == 16:
        dp = tasks.get("daily_progress") or {}
        return max(int(recruit.get("total_pulls", 0)), int(dp.get("recruit", 0)))
    if ach_type in (17, 18):
        min_q = 4 if ach_type == 17 else 5
        dt = (state.get("adventure") or {}).get("dispatch_tasks") or []
        q_cnt = sum(1 for t in dt if isinstance(t, dict) and int(t.get("quality", t.get("star", 0)) or 0) >= min_q)
        return max(q_cnt, int(tasks.get(f"ach_type_{ach_type}", 0) or 0))
    if ach_type == 19:
        return int(tasks.get("star_up_count", 0))
    if ach_type == 23:
        return int(arena.get("rank", 100))
    if ach_type == 24:
        return int(tasks.get("equip_synth_count", 0))
    return 0


def _build_res_chengjiu_info(state: dict[str, Any]) -> dict[str, Any]:
    ach_cfg = config_loader.get_table("achievementConfig")
    claimed = {int(x) for x in ((state.get("tasks") or {}).get("achievements_claimed") or [])}

    by_type: dict[int, list[int]] = {}
    for k, row in ach_cfg.items():
        if not str(k).isdigit() or not isinstance(row, dict):
            continue
        t = int(row.get("type", 0))
        by_type.setdefault(t, []).append(int(k))

    info_list: list[dict[str, Any]] = []
    for t in sorted(by_type.keys()):
        ids = sorted(by_type[t])
        chosen = None
        for cid in ids:
            if cid not in claimed:
                chosen = cid
                break
        if chosen is None:
            continue
        prog = _compute_achievement_progress(state, t)
        info_list.append({"key": str(chosen), "value": prog})
    return {"info_list": info_list}


def _handle_12504_chengjiu_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 32504, proto_schema.encode_by_id(32504, _build_res_chengjiu_info(state)))]


def _handle_12505_chengjiu_submit(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(12505, body) if body else {}
    cid = int(req.get("cid", 0))
    ach_cfg = config_loader.get_table("achievementConfig")
    awards: list[tuple[int, int]] = []

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal awards
        row = ach_cfg.get(str(cid))
        if not isinstance(row, dict):
            return
        tasks = state.setdefault("tasks", {})
        claimed = [int(x) for x in (tasks.get("achievements_claimed") or [])]
        if cid in claimed:
            return
        ach_type = int(row.get("type", 0))
        prog = _compute_achievement_progress(state, ach_type)
        maximum = int(row.get("maximum", 0))
        if ach_type == 23:
            if not (0 < prog <= maximum):
                return
        elif prog < maximum:
            return
        claimed.append(cid)
        tasks["achievements_claimed"] = claimed
        awards = _grant_awards(state, row.get("award") or [])

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    packets.append(("PUSH", 32504, proto_schema.encode_by_id(32504, _build_res_chengjiu_info(new_state))))
    packets.append(_push_reddot_packet(new_state))
    return packets


_DEFAULT_FUYUAN_TASKS: dict[str, dict[str, Any]] = {
    "1": {"maximum": 50000, "dec": "战力达到5万", "award": [[200000003, 100], [200000002, 50000]]},
    "2": {"maximum": 150000, "dec": "战力达到15万", "award": [[200000003, 150], [201000002, 50]]},
    "3": {"maximum": 300000, "dec": "战力达到30万", "award": [[200000003, 200], [203000002, 1]]},
    "4": {"maximum": 600000, "dec": "战力达到60万", "award": [[200000003, 300], [203000002, 2]]},
    "5": {"maximum": 1000000, "dec": "战力达到100万", "award": [[200000003, 500], [203000002, 3]]},
    "6": {"maximum": 2000000, "dec": "战力达到200万", "award": [[200000003, 800], [203000007, 1]]},
    "7": {"maximum": 5000000, "dec": "战力达到500万", "award": [[200000003, 1200], [203000007, 2]]},
    "8": {"maximum": 10000000, "dec": "战力达到1000万", "award": [[200000003, 2000], [203000007, 3]]},
}


def _get_fuyuan_table() -> dict[str, Any]:
    dc = config_loader.get_table("dailyConfig")
    bokwon = dc.get("bokwon_task")
    if isinstance(bokwon, dict) and bokwon:
        return bokwon
    return _DEFAULT_FUYUAN_TASKS


def _build_res_fuyuan_info(state: dict[str, Any]) -> dict[str, Any]:
    bokwon = _get_fuyuan_table()
    tasks = state.get("tasks") or {}
    claimed = {str(x) for x in (tasks.get("fuyuan_claimed") or [])}
    combat = int(((state.get("teams") or {}).get("1") or {}).get("combat", 0))
    if combat <= 0:
        combat = sum(int(p.get("power", 0)) for p in (state.get("partners") or [])[:5])
    max_combat = max(combat, int(tasks.get("max_combat", combat)))

    fuyuan_list: list[dict[str, Any]] = []
    for k in sorted(bokwon.keys(), key=lambda x: int(x) if str(x).isdigit() else 9999):
        fuyuan_list.append({
            "key": str(k),
            "value": max_combat,
            "value1": 1 if str(k) in claimed else 0,
        })
    return {
        "fuyuan_list": fuyuan_list,
        "combat": combat,
        "power": str(max_combat),
    }


def _handle_12506_fuyuan_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 32506, proto_schema.encode_by_id(32506, _build_res_fuyuan_info(state)))]


def _handle_12507_fuyuan_submit(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(12507, body) if body else {}
    cid = str(int(req.get("cid", 0)))
    bokwon = _get_fuyuan_table()
    awards: list[tuple[int, int]] = []

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal awards
        row = bokwon.get(cid)
        if not isinstance(row, dict):
            return
        tasks = state.setdefault("tasks", {})
        claimed = [str(x) for x in (tasks.get("fuyuan_claimed") or [])]
        if cid in claimed:
            return
        combat = int(((state.get("teams") or {}).get("1") or {}).get("combat", 0))
        if combat <= 0:
            combat = sum(int(p.get("power", 0)) for p in (state.get("partners") or [])[:5])
        max_combat = max(combat, int(tasks.get("max_combat", combat)))
        need = int(row.get("maximum", row.get("combat", row.get("target", 0))) or 0)
        if max_combat < need:
            return
        claimed.append(cid)
        tasks["fuyuan_claimed"] = claimed
        tasks["max_combat"] = max_combat
        if row.get("award"):
            awards = _grant_awards(state, row.get("award") or [])

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 32506, proto_schema.encode_by_id(32506, _build_res_fuyuan_info(new_state))),
        _push_reddot_packet(new_state),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    return packets


# ---------- 117xx: Rankings ----------

_get_player_combat = handlers.get_player_combat


_LORE_GUILD_NAMES: tuple[str, ...] = (
    "昆仑仙宗", "蓬莱仙阁", "青丘古族", "太古龙宫", "九天玄宗",
    "扶桑神殿", "归墟剑派", "不周神山", "瑶池仙府", "太初圣地",
    "天机仙门", "洪荒神族", "青莲剑宗", "沧溟水府", "幽冥鬼谷",
    "紫霄神宫", "玄黄道院", "凌霄宝殿", "星辰古宗", "万妖圣殿",
)

# rankingConfig 36..40 map to partnerConfig.camp: 36=神道(4), 37=混沌(5), 38=八荒(3), 39=九天(1), 40=四海(2)
_CAMP_RANK_TO_CAMP_ID: dict[int, int] = {36: 4, 37: 5, 38: 3, 39: 1, 40: 2}


def _camp_combat_power(state: dict[str, Any], rank_type: int) -> int:
    camp_id = _CAMP_RANK_TO_CAMP_ID.get(rank_type)
    if not camp_id:
        return _get_player_combat(state)
    partner_cfg = config_loader.get_table("partnerConfig") or {}
    pows = sorted(
        (
            int(p.get("power", 0) or 0)
            for p in (state.get("partners") or [])
            if int((partner_cfg.get(str(p.get("cid", ""))) or {}).get("camp", 0) or 0) == camp_id
        ),
        reverse=True,
    )
    if pows:
        return sum(pows[:5])
    return 0


def _sample_robots(count: int = 20) -> list[tuple[str, dict[str, Any]]]:
    robots = config_loader.get_table("robotConfig")
    # Pick high-level varied entries spaced evenly from robotConfig (1330 entries)
    keys = sorted((k for k in robots.keys() if str(k).isdigit()), key=int)
    if not keys:
        return []
    step = max(1, len(keys) // max(1, count))
    picked = [keys[i] for i in range(0, len(keys), step)][:count]
    return [(k, robots[k]) for k in reversed(picked)]


def _artifact_total_score(state: dict[str, Any]) -> int:
    """Compute real player artifact (shenqi) rating for rank_type=999 (4017901)."""
    sq = state.get("shenqi") or {}
    if not isinstance(sq, dict):
        return 0
    unlocked = [x for x in (sq.get("unlocked") or []) if str(x).isdigit()]
    levels = sq.get("levels") if isinstance(sq.get("levels"), dict) else {}
    stars = sq.get("stars") if isinstance(sq.get("stars"), dict) else {}
    awakes = sq.get("awakes") if isinstance(sq.get("awakes"), dict) else {}
    score = len(unlocked) * 15000
    for lv in levels.values():
        score += max(0, int(lv or 0)) * 1000
    for st in stars.values():
        score += max(0, int(st or 0)) * 2500
    for aw in awakes.values():
        score += max(0, int(aw or 0)) * 3000
    return score


def _build_rank_entries(state: dict[str, Any], rank_type: int, force: int = 0) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    role = state.get("role") or {}
    my_name = str(role.get("role_name", "本地道君"))
    my_id = str(role.get("player_id", "100001"))
    my_head = int(role.get("head", 60001312))
    my_frame = int(role.get("head_frame", 60100001))
    my_lv = int(role.get("level", 60))
    my_srv = int(role.get("server_id", 1))
    my_combat = _get_player_combat(state)
    my_fb = int(role.get("fb_id", 401010001))
    my_tower = int((state.get("tower") or {}).get("max_floor", 1))
    my_arena = int((state.get("arena") or {}).get("score", 1000))
    my_force = int(force or role.get("first_rolecamp", 1))

    explore_keys = sorted(
        (int(k) for k in config_loader.get_table("exploreConfig").keys() if str(k).isdigit())
    )

    if rank_type == 1:  # PASS
        my_score = my_fb
    elif rank_type == 2:  # TOWER
        my_score = my_tower
    elif rank_type in (6, 10):  # ARENA / LADDER
        my_score = my_arena
    elif rank_type == 7:  # DIANJIN (3000701)
        dj = state.get("dianjin") or {}
        dp = (state.get("tasks") or {}).get("daily_progress") or {}
        my_score = max(
            int(dj.get("used_free", 0) or 0) + int(dj.get("used_diamond", 0) or 0),
            int(dp.get("dianjin", 0) or 0),
            int((state.get("tasks") or {}).get("juling_total", 0) or 0),
        )
    elif rank_type == 8:  # PAIQIAN_MAN (3000801)
        adv = state.get("adventure") or {}
        dp = (state.get("tasks") or {}).get("daily_progress") or {}
        my_score = max(
            len(adv.get("dispatch_tasks") or []),
            int(dp.get("dispatch", 0) or 0),
            int(dp.get("3", 0) or 0),
        )
    elif rank_type == 9:  # LUANDOU_ELITE (3000901)
        cs = state.get("camp_story") or {}
        dp = (state.get("tasks") or {}).get("daily_progress") or {}
        passed_cnt = sum(len(v) for v in (cs.get("passed") or {}).values() if isinstance(v, (list, dict)))
        my_score = max(passed_cnt, int(dp.get("camp_story", 0) or 0), int(dp.get("10", 0) or 0))
    elif rank_type in (15, 16):  # LEVEL
        my_score = my_lv
    elif rank_type in (31, 32, 33, 34, 35):
        camp_idx = rank_type - 30
        ct = ((state.get("team_fb") or {}).get("trials") or {}).get("camp_trail") or {}
        my_score = int(ct.get(str(camp_idx)) or (state.get("camp_trail") or {}).get(f"pass_{camp_idx}", 0) or 0)
    elif rank_type in (36, 37, 38, 39, 40):
        my_score = _camp_combat_power(state, rank_type)
    elif rank_type == 59:
        my_score = int(((state.get("welfare") or {}).get("total_recharge_rmb", 0) or 0))
    elif rank_type == 999:
        my_score = _artifact_total_score(state)
    else:
        my_score = my_combat

    vis_cfg = config_loader.get_table("visualizeConfig") or {}
    head_cfg = config_loader.get_table("headConfig") or {}
    icon_to_head: dict[int, int] = {}
    for hk, hv in head_cfg.items():
        if str(hk).isdigit() and isinstance(hv, dict):
            ic = int(hv.get("icon", 0) or 0)
            if ic and ic not in icon_to_head:
                icon_to_head[ic] = int(hk)

    entries: list[dict[str, Any]] = []
    entries.append({
        "score": my_score,
        "name": my_name,
        "player_id": my_id,
        "head": f"{my_head}_{my_frame}_0_{my_lv}_{my_srv}",
        "combat": my_combat,
        "server_id": my_srv,
        "force": my_force,
        "tou_cid": f"{(state.get('partners') or [{}])[0].get('cid', 12010212)}_{my_lv}_0",
        "model_id": str(role.get("model_icon") or "60200001") if str(role.get("model_icon") or "") in vis_cfg else "60200001",
    })

    for idx, (rk, rrow) in enumerate(_sample_robots(19)):
        r_lv = int(rrow.get("lv", 40))
        r_pow = int(rrow.get("capability", 50000))
        r_vis = str(rrow.get("res_id", "60200101"))
        r_icon = int(rrow.get("icon", 12010105))
        r_head = icon_to_head.get(r_icon, 60001312)
        r_model = r_vis if r_vis in vis_cfg else "60200001"
        r_name = str(rrow.get("name", f"道友{rk}"))
        if rank_type == 1:
            e_idx = min(len(explore_keys) - 1, max(0, (len(explore_keys) - 1) // 4 - idx * 3)) if explore_keys else 0
            r_score = explore_keys[e_idx] if explore_keys else 401010005
        elif rank_type == 2:
            r_score = max(1, 120 - idx * 5)
        elif rank_type in (6, 10):
            r_score = max(1000, int(rrow.get("integral", 1200)) + (20 - idx) * 25)
        elif rank_type == 7:
            r_score = max(1, 45 - idx * 2)
        elif rank_type == 8:
            r_score = max(1, 25 - idx)
        elif rank_type == 9:
            r_score = max(1, 40 - idx * 2)
        elif rank_type in (15, 16):
            r_score = max(1, r_lv)
        elif rank_type in (31, 32, 33, 34, 35):
            r_score = max(1, 30 - idx * 2)
        elif rank_type in (36, 37, 38, 39, 40):
            r_score = max(5000, r_pow // 2)
        elif rank_type == 59:
            r_score = max(68, 2800 - idx * 120)
        elif rank_type == 999:
            r_score = max(50000, 420000 - idx * 18000)
        else:
            r_score = r_pow

        entries.append({
            "score": r_score,
            "name": r_name,
            "player_id": f"900000{int(rk):05d}",
            "head": f"{r_head}_60100001_0_{r_lv}_1",
            "combat": r_pow,
            "server_id": 1 + (idx % 8),
            "force": my_force,
            "tou_cid": f"{r_icon}_{r_lv}_0",
            "model_id": r_model,
        })

    entries.sort(key=lambda x: int(x["score"]), reverse=True)

    my_guild_name = str((state.get("guild") or {}).get("name") or "洪荒宗").replace("_", "")
    rank_list: list[dict[str, Any]] = []
    my_rank: dict[str, Any] = {}
    for pos, ent in enumerate(entries, start=1):
        sc = int(ent["score"])
        ent_combat = int(ent.get("combat", sc))
        ent_name = ent["name"]
        gname = my_guild_name if ent["player_id"] == my_id else _LORE_GUILD_NAMES[(pos - 1) % len(_LORE_GUILD_NAMES)]
        if rank_type == 2:
            params = str(10000 + sc)
        elif rank_type in (12, 14):
            params = ent["model_id"]
        elif rank_type in (31, 32, 33, 34, 35):
            params = f"{sc}_1"
        elif rank_type == 59:
            # JieRiChongZhiRankItemView parses params = "<server_id>_<amount>_<power>"
            params = f"{ent.get('server_id', my_srv)}_{sc}_{ent_combat}"
        elif rank_type == 63:
            # TdhwRankAwardView parses params = "<point>_<win>"
            params = f"{max(100, 3000 - pos * 80)}_{max(1, 22 - pos)}"
        elif rank_type == 66:
            # NewXianmaiRankView / NewXianmaiRankItem parses params = "<combat>_<rob_num>"
            params = f"{ent_combat}_{max(1, 25 - pos)}"
        elif rank_type == 67:
            # NewXianmaiRankView (guild tab) parses name="<guild>_<leader>_<combat>" & StringUtils.strToArray("1#2_2#1_...")
            ent_name = f"{gname}_{ent['name'].replace('_', '')}_{ent_combat}"
            params = f"1#{max(1, 5 - (pos % 4))}_2#2_3#1_4#1"
        elif rank_type in (69, 70):
            # KingWarRankView / KingWarRankItem parses params = "<srv>_<guild>_<combat>_<score>_<camp>"
            params = f"1_{gname}_{ent_combat}_{max(100, 3000 - pos * 100)}_{ent['force']}"
        elif rank_type in (103, 104):
            # PantheonRankItem expects params = "<unix_ts>_<chapter>_<stage>"
            p_stage_total = max(1, 21 - pos)
            p_chap = 1 + (p_stage_total - 1) // 5
            p_node = 1 + (p_stage_total - 1) % 5
            params = f"{int(time.time()) - pos * 60}_{p_chap}_{p_node}"
        elif rank_type in (110, 111):
            params = f"{sc}_{ent_combat}"
        else:
            params = str(sc)
        item = {
            "index": pos,
            "head": ent["head"],
            "name": ent_name,
            "params": params,
            "player_id": ent["player_id"],
            "tou_cid": ent["tou_cid"],
            "model_id": ent["model_id"],
            "force": ent["force"],
            "is_by": 0,
            "relations": "",
        }
        rank_list.append(item)
        if ent["player_id"] == my_id:
            my_rank = dict(item)

    return rank_list, my_rank


def _handle_11701_rank_list(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11701, body) if body else {}
    rank_type = int(req.get("type", 5))
    same_id = int(req.get("same_id", 0))
    force = int(req.get("force", 0))
    state = player_state.load_player(sess.uid)
    rank_list, my_rank = _build_rank_entries(state, rank_type, force=force)
    return [
        (
            "SEND",
            31701,
            proto_schema.encode_by_id(
                31701,
                {
                    "rank_list": rank_list,
                    "my_rank": my_rank,
                    "type": rank_type,
                    "act_timer": 0,
                    "force": force,
                    "same_id": same_id,
                },
            ),
        )
    ]


def _handle_11702_rank_main(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11702, body) if body else {}
    req_type = int(req.get("type", 1))
    force = int(req.get("force", 0))
    state = player_state.load_player(sess.uid)

    role = state.get("role") or {}
    my_name = str(role.get("role_name", "本地道君"))
    my_head = int(role.get("head", 60001312))
    my_frame = int(role.get("head_frame", 60100001))
    my_vip = int(role.get("vip_level", 3))
    my_fb = int(role.get("fb_id", 401010001))
    my_tower = int((state.get("tower") or {}).get("max_floor", 1))
    my_arena = int((state.get("arena") or {}).get("score", 1000))
    my_combat = _get_player_combat(state)
    guild_name = str((state.get("guild") or {}).get("name", "")) or "本地宗族"

    # Pick camp leaders from player's partners or fallback cids
    partner_cfg = config_loader.get_table("partnerConfig")
    camp_cid: dict[int, int] = {}
    for p in state.get("partners") or []:
        cid = int(p.get("cid", 0))
        c = int((partner_cfg.get(str(cid)) or {}).get("camp", 1))
        camp_cid.setdefault(c, cid)
    for cid_str, prow in partner_cfg.items():
        if len(camp_cid) >= 5:
            break
        c = int(prow.get("camp", 1))
        if c not in camp_cid and str(cid_str).isdigit():
            camp_cid[c] = int(cid_str)

    # Keys expected by RankMainWindow.rankSort[0]: ["1","5","3","2","6","36","37","38","39","40"]
    # Value format: name_plan_head_headFrame_vip_touCid_isBy_linkId_jjLv_jhLv
    my_lv = int(role.get("level", 60) or 60)
    lead_cid = int((state.get("partners") or [{}])[0].get("cid", 12010212) or 12010212)
    rank_plans = {
        "1": (my_name, str(my_fb), lead_cid),
        "5": (my_name, str(my_combat), lead_cid),
        "3": (guild_name, str(my_combat), lead_cid),
        "2": (my_name, str(10000 + my_tower), lead_cid),
        "6": (my_name, str(my_arena), lead_cid),
        "36": (my_name, str(max(10000, _camp_combat_power(state, 36))), camp_cid.get(4, 12040103)),
        "37": (my_name, str(max(10000, _camp_combat_power(state, 37))), camp_cid.get(5, 12050103)),
        "38": (my_name, str(max(10000, _camp_combat_power(state, 38))), camp_cid.get(3, 12030101)),
        "39": (my_name, str(max(10000, _camp_combat_power(state, 39))), camp_cid.get(1, 12010212)),
        "40": (my_name, str(max(10000, _camp_combat_power(state, 40))), camp_cid.get(2, 12020101)),
    }

    # RankMainWindow (type=1/2) parses 10 fields: name_plan_head_headFrame_vip_touCid_isBy_linkId_jjLv_jhLv
    # WMRankMainWindow (type=3/4) parses 9 fields (no vip): name_plan_head_headFrame_touCid_isBy_linkId_jjLv_jhLv
    # jjLv is fate-beast realm level (0 when unawakened; passing role.level=60 triggers getFateLvUpConfigByKey(60) error)
    jj_lv = 0
    if req_type == 4:
        rank_plans["99"] = (my_name, str(my_combat), lead_cid)
    ranks: list[dict[str, str]] = []
    for key, (name, plan, link_cid) in rank_plans.items():
        if req_type in (3, 4):
            val = f"{name}_{plan}_{my_head}_{my_frame}_{link_cid}_0_{link_cid}_{jj_lv}_0"
        else:
            val = f"{name}_{plan}_{my_head}_{my_frame}_{my_vip}_{link_cid}_0_{link_cid}_{jj_lv}_0"
        ranks.append({"key": key, "value": val})

    return [
        (
            "SEND",
            31702,
            proto_schema.encode_by_id(
                31702,
                {"type": req_type, "ranks": ranks, "force": force},
            ),
        )
    ]


def _rank_current_value(state: dict[str, Any], rank_type: int) -> int:
    role = state.get("role") or {}
    if rank_type == 1:
        return int(role.get("fb_id", 401010001))
    if rank_type == 2:
        return 10000 + int((state.get("tower") or {}).get("max_floor", 1))
    if rank_type in _CAMP_RANK_TO_CAMP_ID:
        return _camp_combat_power(state, rank_type)
    return _get_player_combat(state)


def _build_res_rank_item_award(state: dict[str, Any], type_num: int, rank_type: int) -> dict[str, Any]:
    rc = config_loader.get_table("rankingConfig")
    group = rc.get(str(rank_type)) or {}
    claimed_map = (state.get("tasks") or {}).get("rank_claimed") or {}
    claimed_for_type = {str(x) for x in (claimed_map.get(str(rank_type)) or [])}

    role = state.get("role") or {}
    my_name = str(role.get("role_name", "本地道君"))
    my_id = str(role.get("player_id", "100001"))
    my_head = int(role.get("head", 60001312))
    my_frame = int(role.get("head_frame", 60100001))
    my_lv = int(role.get("level", 60))
    my_vip = int(role.get("vip_level", 3))
    my_force = int(role.get("first_rolecamp", 1))
    cur_val = _rank_current_value(state, rank_type)

    achiever = f"{my_name}_{my_id}_{my_head}_{my_frame}_{my_lv}_{my_vip}_{my_force}"
    tasks_out: list[dict[str, Any]] = []
    for k in sorted((x for x in group.keys() if str(x).isdigit()), key=int):
        row = group[k]
        if not isinstance(row, dict):
            continue
        reach = int(row.get("task_reach", 0))
        reached = cur_val >= reach
        if str(k) in claimed_for_type:
            st = 2
        elif reached:
            st = 1
        else:
            st = 0
        tasks_out.append({
            "state": st,
            "ranks": [achiever] if reached else [],
            "key_num": int(k),
        })
    return {"type_num": type_num, "rank_type": rank_type, "tasks": tasks_out}


def _handle_11703_rank_item_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11703, body) if body else {}
    type_num = int(req.get("type_num", 1))
    rank_type = int(req.get("rank_type", 5))
    state = player_state.load_player(sess.uid)
    payload = _build_res_rank_item_award(state, type_num, rank_type)
    return [("SEND", 31703, proto_schema.encode_by_id(31703, payload))]


def _handle_11704_rank_get_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11704, body) if body else {}
    type_num = int(req.get("type_num", 1))
    rank_type = int(req.get("rank_type", 5))
    task_id = str(req.get("task_id", "1")).strip() or "1"

    rc = config_loader.get_table("rankingConfig")
    group = rc.get(str(rank_type)) or {}
    row = group.get(task_id)
    awards: list[tuple[int, int]] = []
    suc = 0

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal awards, suc
        if not group or not isinstance(row, dict):
            return
        reach = int(row.get("task_reach", 0) or 0)
        if _rank_current_value(state, rank_type) < reach:
            return
        tasks = state.setdefault("tasks", {})
        claimed_map = tasks.setdefault("rank_claimed", {})
        claimed_list = [str(x) for x in (claimed_map.get(str(rank_type)) or [])]
        if task_id in claimed_list:
            return
        claimed_list.append(task_id)
        claimed_map[str(rank_type)] = claimed_list
        if row.get("award"):
            awards = _grant_awards(state, row.get("award") or [])
        else:
            awards = _grant_awards(state, [[200000003, 50]])
        suc = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31704, proto_schema.encode_by_id(31704, {"suc": suc})),
        ("PUSH", 31703, proto_schema.encode_by_id(31703, _build_res_rank_item_award(new_state, type_num, rank_type))),
        _push_reddot_packet(new_state),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    return packets


def _handle_11705_rank_partner_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11705, body) if body else {}
    req_type = int(req.get("type", 1))
    num = int(req.get("num", 1))
    force = int(req.get("force", 0))
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    my_name = str(role.get("role_name", "本地道君")).replace("_", "-")
    my_head = int(role.get("head", 60001312))
    my_frame = int(role.get("head_frame", 60100001))
    my_vip = int(role.get("vip_level", 3))
    partner_cfg = config_loader.get_table("partnerConfig")
    partner_list_cfg = config_loader.get_table("partnerListConfig") or {}

    def _valid_rank_key(key: str) -> bool:
        # RankMainWindow reads Config.getPartnerListConfigBuyKey(key).show for
        # every rank key. 2026 partnerConfig has 383 same_id values that are
        # absent from partnerListConfig; return those to the client and it
        # throws "Cannot read properties of undefined (reading 'show')".
        row = partner_list_cfg.get(str(key))
        return isinstance(row, dict) and row.get("show") is not None

    partners = sorted(state.get("partners") or [], key=lambda p: int(p.get("power", 0)), reverse=True)
    ranks: list[dict[str, str]] = []
    seen_keys: set[str] = set()
    for p in partners:
        cid = str(p.get("cid", "")).strip()
        if not cid:
            continue
        p_row = partner_cfg.get(cid) or {}
        same_id = str(p_row.get("same_id") or cid).strip()
        if not same_id or same_id in seen_keys:
            continue
        if not _valid_rank_key(same_id):
            continue
        p_camp = int(p_row.get("camp", 1) or 1)
        if num in (1, 2, 3, 4, 5, 6) and p_camp != num:
            continue
        seen_keys.add(same_id)
        pw = int(p.get("power", 10000) or 10000)
        # RankMainWindow (type=1) parses 10 fields: name_plan_head_frame_touCid_isBy_vip_linkId_jjLv_jhLv
        # WMRankMainWindow (type=2) parses 9 fields (no vip): name_plan_head_frame_touCid_isBy_linkId_jjLv_jhLv
        if req_type == 2:
            val_str = f"{my_name}_{pw}_{my_head}_{my_frame}_{cid}_0_{cid}_0_0"
        else:
            val_str = f"{my_name}_{pw}_{my_head}_{my_frame}_{cid}_0_{my_vip}_{cid}_0_0"
        ranks.append({"key": same_id, "value": val_str})
        if len(ranks) >= 10:
            break
    # Supplement from partnerConfig + robotConfig so no camp tab is ever empty, strictly keeping unique same_id keys
    if len(ranks) < 6:
        sample_bots = _sample_robots(10)
        bot_idx = 0
        for cid_s, prow in partner_cfg.items():
            if len(ranks) >= 8:
                break
            if not str(cid_s).isdigit() or not isinstance(prow, dict):
                continue
            p_camp = int(prow.get("camp", 1) or 1)
            if num in (1, 2, 3, 4, 5, 6) and p_camp != num:
                continue
            if int(prow.get("quality", 0) or 0) < 4 or not str(prow.get("name", "")).strip():
                continue
            if "异兽" in str(prow.get("name", "")):
                continue
            same_id = str(prow.get("same_id") or cid_s).strip()
            if not same_id or same_id in seen_keys:
                continue
            if not _valid_rank_key(same_id):
                continue
            seen_keys.add(same_id)
            b_row = sample_bots[bot_idx % len(sample_bots)][1] if sample_bots else {}
            bot_idx += 1
            b_name = str(b_row.get("name", f"山海道友{bot_idx}")).replace("_", "-")
            b_pw = max(15000, int(b_row.get("capability", 80000) or 80000) // 4)
            b_vip = max(1, min(8, 6 - (bot_idx % 5)))
            if req_type == 2:
                b_val = f"{b_name}_{b_pw}_60001312_60100001_{cid_s}_0_{cid_s}_0_0"
            else:
                b_val = f"{b_name}_{b_pw}_60001312_60100001_{cid_s}_0_{b_vip}_{cid_s}_0_0"
            ranks.append({"key": same_id, "value": b_val})
    return [
        (
            "SEND",
            31705,
            proto_schema.encode_by_id(
                31705,
                {
                    "type": req_type,
                    "ranks": ranks,
                    "num": num,
                    "force": force,
                },
            ),
        )
    ]


def _handle_11706_my_partner_rank(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11706, body) if body else {}
    team_id = int(req.get("team", 1))
    state = player_state.load_player(sess.uid)
    partners = sorted(state.get("partners") or [], key=lambda p: int(p.get("power", 0)), reverse=True)
    my_rank = [{"key": str(p.get("uid", "")), "value": idx + 1} for idx, p in enumerate(partners)]
    return [("SEND", 31706, proto_schema.encode_by_id(31706, {"team": team_id, "my_rank": my_rank}))]


def _handle_11707_rank_shenqi_main(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11707, body) if body else {}
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    my_name = str(role.get("role_name", "本地道君")).replace("_", "-")
    my_head = int(role.get("head", 60001312))
    my_frame = int(role.get("head_frame", 60100001))
    my_vip = int(role.get("vip_level", 3))
    sq_map = state.get("shenqi") or {}
    sq_levels = sq_map.get("levels") if isinstance(sq_map, dict) else {}
    sq_unlocked = sq_map.get("unlocked") if isinstance(sq_map, dict) else []
    artifact_cfg = config_loader.get_table("artifactConfig") or {}
    ranks: list[dict[str, str]] = []
    seen_sq: set[str] = set()
    if isinstance(sq_levels, dict):
        for k, lv_val in sq_levels.items():
            ks = str(k)
            if not (ks.isdigit() and int(ks) > 0):
                continue
            if artifact_cfg and ks not in artifact_cfg:
                continue
            lv = max(1, int(lv_val or 1))
            ranks.append({"key": ks, "value": f"{my_name}_{lv * 1000}_{my_head}_{my_frame}_{ks}_{my_vip}"})
            seen_sq.add(ks)
            if len(ranks) >= 5:
                break
    if isinstance(sq_unlocked, list) and len(ranks) < 5:
        for sid in sq_unlocked:
            ks = str(sid)
            if not (ks.isdigit() and int(ks) > 0) or ks in seen_sq:
                continue
            if artifact_cfg and ks not in artifact_cfg:
                continue
            ranks.append({"key": ks, "value": f"{my_name}_1000_{my_head}_{my_frame}_{ks}_{my_vip}"})
            seen_sq.add(ks)
            if len(ranks) >= 5:
                break
    if not ranks:
        fallback_id = next((k for k in artifact_cfg if str(k).isdigit() and int(k) > 0), "1")
        ranks.append({"key": str(fallback_id), "value": f"{my_name}_1000_{my_head}_{my_frame}_{fallback_id}_{my_vip}"})
        seen_sq.add(str(fallback_id))
    # Populate authentic NPC peers on ShenQi leaderboard from real artifactConfig keys if player has fewer than 5 artifacts
    npc_peers = [
        ("青丘狐仙", 60001312, 60100001, 6, 3200),
        ("昆仑剑尊", 60001312, 60100002, 5, 2800),
        ("蓬莱仙子", 60001312, 60100001, 4, 2400),
        ("太古龙裔", 60001312, 60100002, 3, 1900),
        ("太虚圣尊", 60001312, 60100001, 5, 2100),
    ]
    real_sq_ids: list[str] = []
    seen_families: set[str] = set()
    for ks in sorted((str(k) for k in artifact_cfg if str(k).isdigit() and int(k) > 0), key=int):
        fam = ks[:-2] if len(ks) > 4 else ks
        if fam in seen_families or ks in seen_sq:
            continue
        seen_families.add(fam)
        real_sq_ids.append(ks)
    for ks in sorted((str(k) for k in artifact_cfg if str(k).isdigit() and int(k) > 0), key=int):
        if len(real_sq_ids) >= 5:
            break
        if ks not in seen_sq and ks not in real_sq_ids:
            real_sq_ids.append(ks)
    for idx_n, (n_name, n_head, n_frame, n_vip, n_pw) in enumerate(npc_peers):
        if len(ranks) >= 5:
            break
        cand_id = real_sq_ids[idx_n] if idx_n < len(real_sq_ids) else str(idx_n + 1)
        if cand_id in seen_sq:
            continue
        if artifact_cfg and cand_id not in artifact_cfg:
            continue
        ranks.append({"key": cand_id, "value": f"{n_name}_{n_pw}_{n_head}_{n_frame}_{cand_id}_{n_vip}"})
        seen_sq.add(cand_id)
    return [
        (
            "SEND",
            31707,
            proto_schema.encode_by_id(
                31707,
                {"type": int(req.get("type", 1)), "ranks": ranks, "force": int(req.get("force", 0))},
            ),
        )
    ]


def _handle_11708_rank_couple_main(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11708, body) if body else {}
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    my_name = str(role.get("role_name", "本地道君")).replace("_", "-")
    my_head = int(role.get("head", 60001312))
    my_frame = int(role.get("head_frame", 60100001))
    my_vip = int(role.get("vip_level", 3))
    xl = state.get("xianlv") or {}
    if not isinstance(xl, dict):
        xl = {}
    lv = max(1, int(xl.get("lv", xl.get("level", 1)) or 1))
    raw_skins = xl.get("skins")
    skins = raw_skins if isinstance(raw_skins, list) else []
    first_skin = skins[0] if skins else {}
    raw_cid = (first_skin.get("skin_id") if isinstance(first_skin, dict) else first_skin) or xl.get("cid", 1) or 1
    cid = str(raw_cid).strip() or "1"
    ranks: list[dict[str, str]] = [
        {"key": cid, "value": f"{my_name}_{lv * 1000}_{my_head}_{my_frame}_{cid}_{my_vip}"},
    ]
    seen_keys: set[str] = {cid}
    npc_peers = [
        ("2", "青丘狐仙", max(3000, lv * 900), 60001312, 60100001, 6),
        ("3", "昆仑剑尊", max(2200, lv * 750), 60001312, 60100002, 5),
        ("4", "蓬莱仙子", max(1600, lv * 600), 60001312, 60100001, 4),
        ("5", "太古龙裔", max(1200, lv * 500), 60001312, 60100002, 3),
    ]
    for n_cid, n_name, n_val, n_head, n_frame, n_vip in npc_peers:
        if len(ranks) >= 4:
            break
        if n_cid in seen_keys:
            continue
        seen_keys.add(n_cid)
        ranks.append({"key": n_cid, "value": f"{n_name}_{n_val}_{n_head}_{n_frame}_{n_cid}_{n_vip}"})
    return [
        (
            "SEND",
            31708,
            proto_schema.encode_by_id(
                31708,
                {"type": int(req.get("type", 1)), "ranks": ranks, "force": int(req.get("force", 0))},
            ),
        )
    ]


def register(handlers_dict: dict[int, Any]) -> None:
    """Register task, achievement, fuyuan, and ranking protocol handlers."""
    handlers_dict.update(
        {
            13001: _handle_13001_main_task_info,
            13002: _handle_13002_com_main_task,
            13003: _handle_13003_brood_maintask_info,
            13004: _handle_13004_brood_maintask_award,
            12501: _handle_12501_richang_info,
            12502: _handle_12502_richang_submit,
            12503: _handle_12503_richang_award,
            12504: _handle_12504_chengjiu_info,
            12505: _handle_12505_chengjiu_submit,
            12506: _handle_12506_fuyuan_info,
            12507: _handle_12507_fuyuan_submit,
            11701: _handle_11701_rank_list,
            11702: _handle_11702_rank_main,
            11703: _handle_11703_rank_item_award,
            11704: _handle_11704_rank_get_send,
            11705: _handle_11705_rank_partner_send,
            11706: _handle_11706_my_partner_rank,
            11707: _handle_11707_rank_shenqi_main,
            11708: _handle_11708_rank_couple_main,
        }
    )
