"""Guild, friend, chat, and personal-center protocol handlers (118xx, 120xx, 113xx, 115xx)."""

from __future__ import annotations

import datetime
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


def _is_ascii_digits(val: Any) -> bool:
    """Return True only for non-empty pure ASCII digit strings (rejects Unicode '²')."""
    return isinstance(val, str) and bool(val) and val.isascii() and val.isdigit()


def _sanitize_sync_containers(st: dict[str, Any]) -> None:
    """Normalize top-level role/bag/partners/currencies containers before award/role_kv sync."""
    if not isinstance(st.get("role"), dict):
        st["role"] = {}
    if not isinstance(st.get("bag"), list):
        st["bag"] = []
    if not isinstance(st.get("partners"), list):
        st["partners"] = []
    curr = st.get("currencies")
    if not isinstance(curr, dict):
        st["currencies"] = {}
    else:
        for ck in list(curr.keys()):
            curr[ck] = max(0, _safe_int(curr.get(ck), 0))

_HANDLERS_DIR = os.path.dirname(os.path.abspath(__file__))
_MOCK_DIR = os.path.dirname(_HANDLERS_DIR)
if _MOCK_DIR not in sys.path:
    sys.path.insert(0, _MOCK_DIR)

import battle_engine
import config_loader
import handlers
import player_state
import proto_schema


_PRESET_GUILDS: list[dict[str, Any]] = [
    {
        "guildd": "1001",
        "guildname": "山海仙宗",
        "guildlevel": "5",
        "intype": 0,
        "demand": 1,
        "leader": "青丘狐仙",
        "counts": 18,
        "leaderid": "npc_100002",
        "cid": 12010212,
        "power": "3280000",
        "rank": 1,
        "force": 1,
        "vip": 5,
    },
    {
        "guildd": "1002",
        "guildname": "昆仑剑阁",
        "guildlevel": "4",
        "intype": 0,
        "demand": 1,
        "leader": "昆仑剑尊",
        "counts": 14,
        "leaderid": "npc_100003",
        "cid": 12020212,
        "power": "2560000",
        "rank": 2,
        "force": 1,
        "vip": 4,
    },
]

_EXCHANGE_CODES: dict[str, list[list[int]]] = {
    "SHJ666": [[200000003, 666], [200000002, 100000], [201000002, 50], [203000002, 3]],
    "VIP888": [[200000003, 888], [200000009, 50000], [205000500, 50], [203000002, 5]],
    "SHJ2026": [[200000003, 2026], [200000002, 200000], [203000007, 2]],
    "EGG10": [[203000002, 10], [203000007, 2]],
    "SHJ888": [[200000003, 888], [200000002, 200000], [203000002, 3]],
    "SVIP666": [[200000003, 1288], [200000006, 1000], [203000007, 1]],
    "LOCAL666": [[200000003, 1888], [200000007, 5000], [203000002, 5]],
}


def _pick_random_q45_equip_cid() -> int:
    eq_cfg = config_loader.get_table("equipmentConfig")
    q45 = [
        int(k)
        for k, v in eq_cfg.items()
        if str(k).startswith("206") and isinstance(v, dict) and int(v.get("quality", 0)) in (4, 5)
    ]
    if q45:
        return random.choice(q45)
    return 206115100


_grant_awards = handlers.grant_awards
_get_player_combat = handlers.get_player_combat


def _build_guild_npc_members(now: int | None = None) -> list[dict[str, Any]]:
    _ = now
    members: list[dict[str, Any]] = [
        {
            "playerid": "90000000002",
            "level": 62,
            "name": "青丘狐仙",
            "activlevel": 120,
            "contrall": 3200,
            "contrday": 200,
            "endtimer": 120,
            "cid": "60001312",
            "pos": 2,
            "power": 620000,
            "vip_num": 4,
            "show_vip": 1,
        },
    ]
    robots = config_loader.get_table("robotConfig") or {}
    head_cfg = config_loader.get_table("headConfig") or {}
    icon_to_head: dict[int, int] = {}
    for hk, hv in head_cfg.items():
        if str(hk).isdigit() and isinstance(hv, dict):
            ic = int(hv.get("icon", 0) or 0)
            if ic and ic not in icon_to_head:
                icon_to_head[ic] = int(hk)
    rkeys = sorted((k for k in robots.keys() if str(k).isdigit()), key=int)
    step = max(1, len(rkeys) // 9)
    for idx, rk in enumerate(rkeys[::step][:8], start=3):
        rrow = robots.get(rk) or {}
        r_icon = int(rrow.get("icon", 12010105) or 12010105)
        members.append(
            {
                "playerid": f"92000{int(rk):06d}",
                "level": max(35, int(rrow.get("lv", 55) or 55)),
                "name": str(rrow.get("name", f"宗族道友{idx}")),
                "activlevel": max(40, 140 - idx * 8),
                "contrall": max(600, 3000 - idx * 200),
                "contrday": max(50, 210 - idx * 12),
                "endtimer": idx * 180,
                "cid": str(icon_to_head.get(r_icon, 60001312)),
                "pos": 2 if idx == 3 else (3 if idx <= 5 else 4),
                "power": max(120000, int(rrow.get("capability", 350000) or 350000)),
                "vip_num": max(1, min(7, 8 - idx // 2)),
                "show_vip": 1,
            }
        )
    return members


def _bump_guild_active_task(guild: dict[str, Any], task_id: str, delta: int = 1) -> int:
    """Increment guildConfig.active.task[task_id] up to its cap and grant once_exp."""
    gc = config_loader.get_table("guildConfig") or {}
    task_cfg = ((gc.get("active") or {}).get("task")) or {}
    trow = task_cfg.get(str(task_id))
    if not isinstance(trow, dict):
        return 0
    cap = max(1, int(trow.get("num", 1) or 1))
    once_exp = max(0, int(trow.get("once_exp", 5) or 5))
    at = guild.setdefault("active_tasks", {})
    if not isinstance(at, dict):
        at = {}
        guild["active_tasks"] = at
    cur = max(0, int(at.get(str(task_id), 0) or 0))
    added = min(max(0, delta), max(0, cap - cur))
    if added <= 0:
        return 0
    at[str(task_id)] = cur + added
    gained = added * once_exp
    guild["active"] = int(guild.get("active", 0) or 0) + gained
    guild["active_day"] = int(guild.get("active_day", 0) or 0) + gained
    guild["active_week"] = int(guild.get("active_week", 0) or 0) + gained
    return gained


def _append_guild_log(guild: dict[str, Any], action: str, detail: str) -> None:
    """Append a structured guild activity log entry (capped to 40 recent entries)."""
    logs = guild.setdefault("logs", [])
    if not isinstance(logs, list):
        logs = []
        guild["logs"] = logs
    logs.append({"action": str(action), "detail": str(detail), "ts": int(time.time())})
    if len(logs) > 40:
        del logs[:-40]


def _build_default_guild_applicants() -> list[dict[str, Any]]:
    """Seed realistic NPC applicants (all 11-digit playerid, relative endtimer) for 11808."""
    return [
        {
            "playerid": "93000000001",
            "level": 56,
            "name": "扶桑剑客",
            "activlevel": 80,
            "contrall": 0,
            "contrday": 0,
            "endtimer": 90,
            "cid": "60001312",
            "pos": 4,
            "power": 385000,
            "vip_num": 3,
            "show_vip": 1,
        },
        {
            "playerid": "93000000002",
            "level": 52,
            "name": "瑶池散仙",
            "activlevel": 65,
            "contrall": 0,
            "contrday": 0,
            "endtimer": 240,
            "cid": "60001312",
            "pos": 4,
            "power": 312000,
            "vip_num": 2,
            "show_vip": 1,
        },
        {
            "playerid": "93000000003",
            "level": 60,
            "name": "沧溟道人",
            "activlevel": 95,
            "contrall": 0,
            "contrday": 0,
            "endtimer": 420,
            "cid": "60001312",
            "pos": 4,
            "power": 468000,
            "vip_num": 4,
            "show_vip": 1,
        },
    ]


def _ensure_guild_applicants(guild: dict[str, Any]) -> list[dict[str, Any]]:
    if not _safe_int(guild.get("id"), 0):
        return []
    if not guild.get("shenqi_seeded"):
        existing = guild.get("shenqi_list")
        if not isinstance(existing, list) or not existing:
            guild["shenqi_list"] = _build_default_guild_applicants()
        guild["shenqi_seeded"] = True
    raw = guild.get("shenqi_list")
    return raw if isinstance(raw, list) else []


def _build_guild_members_list(state: dict[str, Any]) -> list[dict[str, Any]]:
    role = state.get("role") if isinstance(state.get("role"), dict) else {}
    guild = state.get("guild") if isinstance(state.get("guild"), dict) else {}
    currencies = state.get("currencies") if isinstance(state.get("currencies"), dict) else {}
    combat = _get_player_combat(state)
    my_pid = str(role.get("player_id", "100001") or "100001")
    pos_map = guild.get("member_pos") if isinstance(guild.get("member_pos"), dict) else {}
    raw_kicked = guild.get("kicked_uids")
    kicked = {str(x) for x in raw_kicked} if isinstance(raw_kicked, (list, tuple, set)) else set()
    me = {
        "playerid": my_pid,
        "level": _safe_int(role.get("level"), 60) or 60,
        "name": str(role.get("role_name", "本地道君") or "本地道君"),
        "activlevel": _safe_int(guild.get("active"), 0),
        "contrall": _safe_int(currencies.get("200000007"), 0),
        "contrday": _safe_int(guild.get("donate_used"), 0) * 100,
        "endtimer": 0,
        "cid": str(_safe_int(role.get("head"), 60001312) or 60001312),
        "pos": _safe_int(pos_map.get(my_pid), 1) or 1,
        "power": combat,
        "vip_num": max(0, _safe_int(role.get("vip_level"), 3)),
        "show_vip": 1,
    }
    members = [me]
    seen = {my_pid}
    for npc in _build_guild_npc_members():
        npid = str(npc.get("playerid", ""))
        if not npid or npid in kicked or npid in seen:
            continue
        item = dict(npc)
        if npid in pos_map:
            item["pos"] = _safe_int(pos_map.get(npid), int(item.get("pos", 4)))
        members.append(item)
        seen.add(npid)
    raw_extras = guild.get("extra_members")
    if isinstance(raw_extras, list):
        for extra in raw_extras[:30]:
            if not isinstance(extra, dict):
                continue
            epid = str(extra.get("playerid", ""))
            if not epid or epid in kicked or epid in seen:
                continue
            item = dict(extra)
            if epid in pos_map:
                item["pos"] = _safe_int(pos_map.get(epid), _safe_int(item.get("pos"), 4))
            members.append(item)
            seen.add(epid)
    return members


def _build_my_family_info(state: dict[str, Any]) -> dict[str, Any]:
    guild = state.get("guild") if isinstance(state.get("guild"), dict) else {}
    role = state.get("role") if isinstance(state.get("role"), dict) else {}
    gid = _safe_int(guild.get("id"), 0)
    if gid <= 0:
        return {}
    actual_cnt = len(_build_guild_members_list(state))
    raw_partners = state.get("partners") if isinstance(state.get("partners"), list) else []
    lead_cid = 12010212
    for p in raw_partners:
        if isinstance(p, dict):
            pcid = _safe_int(p.get("cid"), 0)
            if pcid > 0:
                lead_cid = pcid
                break
    return {
        "guildd": str(gid),
        "guildname": str(guild.get("name", "本地宗族") or "本地宗族"),
        "guildlevel": str(max(1, _safe_int(guild.get("level"), 1))),
        "intype": _safe_int(guild.get("intype"), 0),
        "demand": max(1, _safe_int(guild.get("demand"), 1)),
        "leader": str(role.get("role_name", "本地道君") or "本地道君"),
        "counts": max(1, actual_cnt),
        "leaderid": str(role.get("player_id", "100001") or "100001"),
        "cid": lead_cid,
        "power": str(_get_player_combat(state)),
        "rank": 1,
        "force": _safe_int(role.get("first_rolecamp"), 1) or 1,
        "vip": max(0, _safe_int(role.get("vip_level"), 3)),
    }


def _build_res_myfamily_back(state: dict[str, Any]) -> dict[str, Any]:
    guild = state.get("guild") if isinstance(state.get("guild"), dict) else {}
    role = state.get("role") if isinstance(state.get("role"), dict) else {}
    gid = _safe_int(guild.get("id"), 0)
    has_family = 1 if gid > 0 else 0
    my_info = _build_my_family_info(state) if has_family else {}
    return {
        "hasfamily": has_family,
        "myfamilys": my_info,
        "exp": max(0, _safe_int(guild.get("exp"), 0)),
        "dectxt": str(guild.get("notice", "本地宗族欢迎道友！") or "本地宗族欢迎道友！"),
        "isvice": 0,
        "firstdo": 1 if guild.get("gonggao_read") else 0,
        "leadername": str(role.get("role_name", "本地道君") or "本地道君"),
        "fs_info": "",
        "wn_flag": 0,
        "dur_time": 0,
    }


def _build_res_familyskills(state: dict[str, Any]) -> dict[str, Any]:
    gc = config_loader.get_table("guildConfig") or {}
    attr_groups = ((gc.get("active") or {}).get("attribute")) or {}
    guild = state.get("guild") if isinstance(state.get("guild"), dict) else {}
    skills = guild.get("skills") if isinstance(guild.get("skills"), dict) else {}
    skill_array: list[dict[str, Any]] = []
    for stype in sorted(attr_groups.keys(), key=lambda x: _safe_int(x, 99) if _is_ascii_digits(str(x)) else 99):
        attr_names = attr_groups[stype] if isinstance(attr_groups.get(stype), (list, tuple)) else []
        kv_list: list[dict[str, Any]] = []
        for aname in attr_names:
            sk_key = str(aname)
            sk_id = sk_key.replace("attribute_", "")
            kv_list.append({"key": sk_key, "value": max(0, _safe_int(skills.get(sk_id), 0))})
        skill_array.append({"skilltype": str(stype), "skills": kv_list})
    return {"skillarray": skill_array, "is_xuan": 0}


def _build_res_familyboss_back(state: dict[str, Any]) -> dict[str, Any]:
    guild = state.get("guild") or {}
    buff_end_ts = int(guild.get("buff_end_ts", 0) or 0)
    raw_buff_timer = int(guild.get("buff_timer", 0) or 0)
    if buff_end_ts > 0:
        rem_buff = max(0, buff_end_ts - int(time.time()))
    elif raw_buff_timer > 1_000_000_000:
        rem_buff = max(0, raw_buff_timer - int(time.time()))
    else:
        rem_buff = max(0, raw_buff_timer)
    return {
        "fubenid": str(guild.get("boss_stage", 1)),
        "buynum": int(guild.get("boss_buy_num", 0)),
        "freenum": int(guild.get("boss_times", 2)),
        "ischallge": 1 if int(guild.get("boss_times", 2)) > 0 else 0,
        "bufftimer": rem_buff,
        "buffnum": int(guild.get("buff_num", 0)),
        "bosshp": int(guild.get("boss_hp_pct", 100)),
        "oldhurt": int(guild.get("old_hurt", 0)),
        "limit_count": int(guild.get("boss_times", 2)),
    }


# ---------- 118xx: Guild / Family ----------

def _handle_11801_family_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_guild_with_reset(sess.uid)
    familys = [dict(g) for g in _PRESET_GUILDS]
    my_fam = _build_my_family_info(state)
    if my_fam and not any(g["guildd"] == my_fam["guildd"] for g in familys):
        familys.insert(0, my_fam)
    guild = state.get("guild") if isinstance(state.get("guild"), dict) else {}
    raw_applied = guild.get("applied_ids") if isinstance(guild.get("applied_ids"), (list, tuple)) else []
    homeids = [_safe_int(x, 0) for x in raw_applied if _is_ascii_digits(str(x))]
    return [
        (
            "SEND",
            31801,
            proto_schema.encode_by_id(
                31801,
                {"familys": familys, "homeids": homeids, "suc": 1, "time_num": 0},
            ),
        )
    ]


def _handle_11802_create_family(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11802, body) if body else {}
    gname = str(req.get("guildname", "本地仙宗")).strip() or "本地仙宗"
    intype = _safe_int(req.get("intype"), 0)
    demand = max(1, _safe_int(req.get("demand"), 1))
    declaration = str(req.get("declaration", "本地宗族欢迎道友！"))

    gc = config_loader.get_table("guildConfig") or {}
    found_cost = gc.get("found_cost") or [200000003, 100]
    cost_cid = _safe_int(found_cost[0], 200000003)
    cost_amt = max(0, _safe_int(found_cost[1], 100))

    pre_state = player_state.load_player(sess.uid)
    pre_curr = pre_state.get("currencies") if isinstance(pre_state.get("currencies"), dict) else {}
    if cost_amt > 0 and _safe_int(pre_curr.get(str(cost_cid)), 0) < cost_amt:
        return [("SEND", 31802, proto_schema.encode_by_id(31802, {"success": 0, "myfamily": _build_my_family_info(pre_state)}))]

    suc = 0

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal suc
        _sanitize_sync_containers(state)
        if cost_amt > 0 and not player_state.modify_currency(state, cost_cid, -cost_amt):
            return
        guild = state.get("guild")
        if not isinstance(guild, dict):
            guild = {}
            state["guild"] = guild
        guild["id"] = 10001
        guild["name"] = gname
        guild["level"] = max(1, _safe_int(guild.get("level"), 1))
        guild["intype"] = intype
        guild["demand"] = demand
        guild["notice"] = declaration
        guild["counts"] = max(1, _safe_int(guild.get("counts"), 1))
        suc = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    my_fam = _build_my_family_info(new_state)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31802, proto_schema.encode_by_id(31802, {"success": suc, "myfamily": my_fam})),
    ]
    if suc:
        packets.append(("PUSH", 31804, proto_schema.encode_by_id(31804, _build_res_myfamily_back(new_state))))
        packets.append(("PUSH", 31815, proto_schema.encode_by_id(31815, _build_res_familyjuanx(new_state))))
        packets.extend(handlers.push_full_sync(new_state))
        packets.append(_push_reddot_packet(new_state))
    return packets


def _handle_11803_join_family(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11803, body) if body else {}
    homeid = str(req.get("homeid", "1001")).strip() or "1001"
    preset = next((g for g in _PRESET_GUILDS if g["guildd"] == homeid), _PRESET_GUILDS[0])

    def _mutate(state: dict[str, Any]) -> None:
        guild = state.setdefault("guild", {})
        guild["id"] = int(preset["guildd"]) if preset["guildd"].isdigit() else 1001
        guild["name"] = preset["guildname"]
        guild["level"] = int(preset["guildlevel"])
        guild["counts"] = int(preset["counts"]) + 1
        guild["notice"] = "欢迎加入" + preset["guildname"]
        if homeid.isdigit():
            applied = guild.setdefault("applied_ids", [])
            if int(homeid) not in applied:
                applied.append(int(homeid))

    new_state = player_state.mutate_player(sess.uid, _mutate)
    return [
        (
            "SEND",
            31803,
            proto_schema.encode_by_id(
                31803,
                {"homeid": homeid, "jointype": 1, "homename": preset["guildname"]},
            ),
        ),
        ("PUSH", 31804, proto_schema.encode_by_id(31804, _build_res_myfamily_back(new_state))),
        ("PUSH", 31815, proto_schema.encode_by_id(31815, _build_res_familyjuanx(new_state))),
        ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})),
        _push_reddot_packet(new_state),
    ]


def _handle_11804_myfamily_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_guild_with_reset(sess.uid)
    return [("SEND", 31804, proto_schema.encode_by_id(31804, _build_res_myfamily_back(state)))]


def _handle_11805_changefamily_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11805, body) if body else {}
    tnum = int(req.get("typenum", 1))
    decstr = str(req.get("decstr", ""))
    jtype = int(req.get("jointype", 0))
    jlevel = int(req.get("joinlevel", 1))

    def _mutate(state: dict[str, Any]) -> None:
        guild = state.setdefault("guild", {})
        if decstr:
            if tnum == 2:
                guild["name"] = decstr
            else:
                guild["notice"] = decstr
        guild["intype"] = jtype
        guild["demand"] = jlevel

    new_state = player_state.mutate_player(sess.uid, _mutate)
    return [
        (
            "SEND",
            31805,
            proto_schema.encode_by_id(
                31805,
                {"changetype": tnum, "decstr": decstr, "jointype": jtype, "joinlevel": jlevel},
            ),
        ),
        ("PUSH", 31804, proto_schema.encode_by_id(31804, _build_res_myfamily_back(new_state))),
    ]


def _handle_11806_family_ranks(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11806, body) if body else {}
    force = _safe_int(req.get("force"), 0)
    state = player_state.load_player(sess.uid)
    if force == 1:
        def _refresh(st: dict[str, Any]) -> None:
            g = st.get("guild")
            if not isinstance(g, dict):
                g = {}
                st["guild"] = g
            g["ranks_refresh_ts"] = int(time.time())

        state = player_state.mutate_player(sess.uid, _refresh)
    familys = [dict(g) for g in _PRESET_GUILDS]
    my_fam = _build_my_family_info(state)
    if my_fam:
        familys = [g for g in familys if g["guildd"] != my_fam["guildd"]]
        familys.append(my_fam)
    familys.sort(key=lambda g: _safe_int(g.get("power"), 0), reverse=True)
    for idx, g in enumerate(familys, start=1):
        g["rank"] = idx
    return [("SEND", 31806, proto_schema.encode_by_id(31806, {"familys": familys}))]


def _handle_11807_family_dissolution(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11807, body) if body else {}
    outype = _safe_int(req.get("outype"), 1)

    def _mutate(state: dict[str, Any]) -> None:
        _sanitize_sync_containers(state)
        guild = state.get("guild")
        if not isinstance(guild, dict):
            guild = {}
            state["guild"] = guild
        guild["last_outype"] = outype
        if outype in (1, 2):
            guild["id"] = 0
            guild["name"] = ""
            if outype == 1:
                guild["members"] = []

    new_state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 31807, proto_schema.encode_by_id(31807, {"suc": 1})),
        ("PUSH", 31804, proto_schema.encode_by_id(31804, _build_res_myfamily_back(new_state))),
        ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})),
        _push_reddot_packet(new_state),
    ]


def _handle_11808_family_shenqi(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    raw_guild = state.get("guild")
    guild = dict(raw_guild) if isinstance(raw_guild, dict) else {}
    shenlist = list(_ensure_guild_applicants(guild))
    return [("SEND", 31808, proto_schema.encode_by_id(31808, {"shenlist": shenlist, "success": 1}))]


def _handle_11809_family_doing(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11809, body) if body else {}
    dotype = int(req.get("dotype", 1))
    shenqiid_str = str(req.get("shenqiid", "") or "").strip()
    raw_int = int(shenqiid_str) if shenqiid_str.lstrip("-").isdigit() else 0
    safe_do_id = raw_int & 0x7FFFFFFF if raw_int > 0x7FFFFFFF else raw_int
    suc = 1

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal suc
        g = st.get("guild")
        if not isinstance(g, dict):
            g = {}
            st["guild"] = g
        applicants = _ensure_guild_applicants(g)
        logs = g.get("doing_logs")
        if not isinstance(logs, list):
            logs = []
            g["doing_logs"] = logs
        logs.append({"dotype": dotype, "shenqiid": shenqiid_str, "ts": int(time.time())})
        del logs[:-20]

        idx = next((i for i, a in enumerate(applicants) if isinstance(a, dict) and str(a.get("playerid", "")) == shenqiid_str), -1)
        if idx >= 0:
            applicant = applicants.pop(idx)
            if dotype == 1:
                extras = g.get("extra_members")
                if not isinstance(extras, list):
                    extras = []
                    g["extra_members"] = extras
                if len(extras) < 30 and not any(isinstance(m, dict) and str(m.get("playerid", "")) == shenqiid_str for m in extras):
                    member = dict(applicant)
                    member["pos"] = 4
                    member["endtimer"] = 60
                    extras.append(member)
                g["active"] = int(g.get("active", 0) or 0) + 5
                _append_guild_log(g, "approve", f"批准{applicant.get('name', shenqiid_str)}加入宗族")
            else:
                _append_guild_log(g, "reject", f"拒绝{applicant.get('name', shenqiid_str)}入社申请")
        elif dotype == 2:
            # Clear all applicants
            applicants.clear()
            _append_guild_log(g, "clear_apply", "清空宗族入社申请列表")
        else:
            g["active"] = int(g.get("active", 0) or 0) + 5

    new_state = player_state.mutate_player(sess.uid, _mutate)
    pkts: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31809,
            proto_schema.encode_by_id(
                31809,
                {"suc": suc, "doplayrid": safe_do_id, "dotype": dotype},
            ),
        )
    ]
    if dotype == 1:
        pkts.append(("PUSH", 31812, proto_schema.encode_by_id(31812, {"players": _build_guild_members_list(new_state)})))
    return pkts


def _handle_11810_familydoing_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11810, body) if body else {}
    dotype = int(req.get("dotype", 1))
    pid = str(req.get("playerid", "") or "").strip()
    pre_state = player_state.load_player(sess.uid)
    pre_my_pid = str((pre_state.get("role") or {}).get("player_id", "100001"))
    if not pid or (dotype == 0 and pid == pre_my_pid):
        return [("SEND", 31810, proto_schema.encode_by_id(31810, {"suc": 0, "doplayerid": pid, "dotype": dotype}))]
    suc = 1

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal suc
        g = st.get("guild")
        if not isinstance(g, dict):
            g = {}
            st["guild"] = g
        my_pid = str((st.get("role") or {}).get("player_id", "100001"))
        logs = g.get("doing_logs")
        if not isinstance(logs, list):
            logs = []
            g["doing_logs"] = logs
        logs.append({"dotype": dotype, "playerid": pid, "ts": int(time.time())})
        del logs[:-20]
        if not pid:
            suc = 0
            return
        if dotype == 0:  # Kick member (cannot kick self)
            if pid == my_pid:
                suc = 0
                return
            kicked = g.get("kicked_uids")
            if not isinstance(kicked, list):
                kicked = []
                g["kicked_uids"] = kicked
            if pid not in kicked:
                kicked.append(pid)
                del kicked[:-50]
            raw_ext = g.get("extra_members")
            if isinstance(raw_ext, list):
                g["extra_members"] = [m for m in raw_ext if isinstance(m, dict) and str(m.get("playerid", "")) != pid]
            _append_guild_log(g, "kick", f"将成员{pid}移出宗族")
        elif dotype == 2:  # Appoint vice leader
            if pid != my_pid:
                mpos = g.get("member_pos")
                if not isinstance(mpos, dict):
                    mpos = {}
                    g["member_pos"] = mpos
                mpos[pid] = 2
                _append_guild_log(g, "appoint_vice", f"任命{pid}为副族长")
        elif dotype == 3:  # Demote member
            if pid != my_pid:
                mpos = g.get("member_pos")
                if not isinstance(mpos, dict):
                    mpos = {}
                    g["member_pos"] = mpos
                mpos[pid] = 4
                _append_guild_log(g, "demote", f"将{pid}降为普通成员")
        else:  # dotype == 1 transfer/log
            _append_guild_log(g, "manage", f"宗族管理操作({dotype})->{pid}")

    new_state = player_state.mutate_player(sess.uid, _mutate)
    pkts: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31810,
            proto_schema.encode_by_id(
                31810,
                {"suc": suc, "doplayerid": pid, "dotype": dotype},
            ),
        )
    ]
    if suc:
        pkts.append(("PUSH", 31812, proto_schema.encode_by_id(31812, {"players": _build_guild_members_list(new_state)})))
    return pkts


def _handle_11811_family_gonggao(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    def _mutate(st: dict[str, Any]) -> None:
        g = st.setdefault("guild", {})
        g["gonggao_read"] = 1

    player_state.mutate_player(sess.uid, _mutate)
    # Client fabuBack sets MyFamilyData.firstdo = t.firstdo (0=free first publish today, 1=already published today).
    return [("SEND", 31811, proto_schema.encode_by_id(31811, {"suc": 1, "firstdo": 1}))]


def _handle_11812_family_players(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_guild_with_reset(sess.uid)
    players = _build_guild_members_list(state)
    return [("SEND", 31812, proto_schema.encode_by_id(31812, {"players": players}))]


def _build_res_active_back(state: dict[str, Any]) -> dict[str, Any]:
    guild = state.get("guild") if isinstance(state.get("guild"), dict) else {}
    gc = config_loader.get_table("guildConfig") or {}
    task_cfg = ((gc.get("active") or {}).get("task")) or {}
    at = guild.get("active_tasks") if isinstance(guild.get("active_tasks"), dict) else {}
    tasks_out = []
    for k in sorted(task_cfg.keys(), key=lambda x: _safe_int(x, 99) if _is_ascii_digits(str(x)) else 99):
        tasks_out.append({"key": str(k), "value": max(0, _safe_int(at.get(str(k)), 0))})
    raw_claimed = guild.get("active_claimed") if isinstance(guild.get("active_claimed"), (list, tuple)) else []
    claimed = [_safe_int(x, 0) for x in raw_claimed if _is_ascii_digits(str(x))]
    act_total = max(0, _safe_int(guild.get("active"), 0))
    return {
        "mylevel": max(1, _safe_int(guild.get("active_level"), 1)),
        "actexp": act_total,
        "getstate": len(claimed),
        "tasks": tasks_out,
        "daynum": max(0, _safe_int(guild.get("active_day"), act_total)),
        "weeknum": max(0, _safe_int(guild.get("active_week"), act_total)),
    }


def _ensure_guild_daily_reset(state: dict[str, Any]) -> bool:
    """Reset daily guild limits and weekly guild active points on calendar rollover."""
    if not isinstance(state, dict):
        return False
    today_dt = datetime.date.today()
    today = today_dt.strftime("%Y-%m-%d")
    iso_cal = today_dt.isocalendar()
    week_str = f"{iso_cal.year}-W{iso_cal.week:02d}"
    guild = state.get("guild")
    if not isinstance(guild, dict):
        guild = {}
        state["guild"] = guild
    changed = False

    prev_day = str(guild.get("daily_reset_day", "") or "")
    if not prev_day:
        guild["daily_reset_day"] = today
    elif prev_day != today:
        guild["daily_reset_day"] = today
        guild["donate_used"] = 0
        guild["juan_id"] = "0"
        guild["donate_exp"] = 0
        guild["juanx_claimed"] = []
        guild["redbags_bought"] = {}
        guild["redbag_packets_claimed"] = []
        guild["redbag_grab_count"] = 0
        guild["redbag_pool"] = []
        guild["active_tasks"] = {}
        guild["active_day"] = 0
        guild["boss_times"] = 2
        guild["boss_buy_num"] = 0
        guild["boss_liked"] = []
        guild["gonggao_read"] = 0
        mc = guild.get("motorcade")
        if isinstance(mc, dict):
            mc["events_today"] = 0
        changed = True

    prev_week = str(guild.get("weekly_reset_week", "") or "")
    if not prev_week:
        guild["weekly_reset_week"] = week_str
    elif prev_week != week_str:
        guild["weekly_reset_week"] = week_str
        guild["active_week"] = 0
        changed = True

    return changed


def _push_reddot_packet(state: dict[str, Any]) -> tuple[str, int, bytes]:
    from handlers import world_init_handlers

    return world_init_handlers.build_reddot_info_packet(state, kind="PUSH")


def build_chat_reddot_login_packets(state: dict[str, Any]) -> list[tuple[str, int, bytes]]:
    """Build read-only login packets for chat redbag red dot (31312) and chat haoli (31316)."""
    import copy

    snap = copy.deepcopy(state) if isinstance(state, dict) else {}
    _ensure_guild_daily_reset(snap)
    return [
        ("PUSH", 31312, proto_schema.encode_by_id(31312, {"red_dot": 1 if _chat_redbag_has_unclaimed(snap) else 0})),
        ("PUSH", 31316, proto_schema.encode_by_id(31316, _build_item_gift_info_payload(snap))),
    ]


def _load_guild_with_reset(uid: str) -> dict[str, Any]:
    """Load player state and apply guild daily rollover in memory ONLY (pure read-only, 0 disk writes)."""
    state = player_state.load_player(uid)
    _ensure_guild_daily_reset(state)
    return state


def _guild_active_req_exp(lv_map: dict[str, Any], target_lv: int) -> int:
    total = 0
    for lv in range(0, max(0, target_lv)):
        row = lv_map.get(str(lv))
        if isinstance(row, dict):
            total += int(row.get("exp", 0) or 0)
    return total


def _handle_11813_active_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_guild_with_reset(sess.uid)
    return [("SEND", 31813, proto_schema.encode_by_id(31813, _build_res_active_back(state)))]


def _handle_11814_getactive_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11814, body) if body else {}
    award_id = str(req.get("awardid", "")).strip()
    gc = config_loader.get_table("guildConfig") or {}
    lv_map = ((gc.get("active") or {}).get("level")) or {}
    lv_cfg = lv_map.get(award_id)
    if not _is_ascii_digits(award_id) or not isinstance(lv_cfg, dict) or not lv_cfg.get("award"):
        return [("SEND", 31814, proto_schema.encode_by_id(31814, {"getstate": award_id, "suc": 0}))]

    pre_state = player_state.load_player(sess.uid)
    pre_guild = pre_state.get("guild") if isinstance(pre_state.get("guild"), dict) else {}
    pre_claimed = [str(x) for x in (pre_guild.get("active_claimed") or [])] if isinstance(pre_guild.get("active_claimed"), (list, tuple)) else []
    req_exp = _guild_active_req_exp(lv_map, _safe_int(award_id, 0))
    if award_id in pre_claimed or max(0, _safe_int(pre_guild.get("active"), 0)) < req_exp:
        return [("SEND", 31814, proto_schema.encode_by_id(31814, {"getstate": award_id, "suc": 0}))]

    awards: list[tuple[int, int]] = []
    suc = 0

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal awards, suc
        _sanitize_sync_containers(state)
        guild = state.get("guild")
        if not isinstance(guild, dict):
            guild = {}
            state["guild"] = guild
        raw_claimed = guild.get("active_claimed")
        claimed = [str(x) for x in raw_claimed] if isinstance(raw_claimed, (list, tuple)) else []
        if award_id in claimed:
            return
        if max(0, _safe_int(guild.get("active"), 0)) < req_exp:
            return
        claimed.append(award_id)
        guild["active_claimed"] = claimed
        guild["active_level"] = max(max(1, _safe_int(guild.get("active_level"), 1)), _safe_int(award_id, 1))
        awards = _grant_awards(state, lv_cfg.get("award") or [])
        suc = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    packets.extend(
        [
            ("SEND", 31814, proto_schema.encode_by_id(31814, {"getstate": award_id, "suc": suc})),
            ("PUSH", 31813, proto_schema.encode_by_id(31813, _build_res_active_back(new_state))),
            _push_reddot_packet(new_state),
        ]
    )
    return packets


def _build_res_familyjuanx(state: dict[str, Any]) -> dict[str, Any]:
    guild = state.get("guild") if isinstance(state.get("guild"), dict) else {}
    gc = config_loader.get_table("guildConfig") or {}
    sum_exp_cfg = (((gc.get("active") or {}).get("donation")) or {}).get("sum_exp") or {}
    raw_claimed = guild.get("juanx_claimed") if isinstance(guild.get("juanx_claimed"), (list, tuple)) else []
    claimed = {str(x) for x in raw_claimed}
    awards_kv = []
    for k in sorted(sum_exp_cfg.keys(), key=lambda x: _safe_int(x, 99999) if _is_ascii_digits(str(x)) else 99999):
        awards_kv.append({"key": str(k), "value": 1 if str(k) in claimed else 0})
    return {
        "juanid": str(guild.get("juan_id", "0") or "0"),
        "allnumexp": max(0, _safe_int(guild.get("donate_exp"), 0)),
        "mylevel": max(1, _safe_int(guild.get("level"), 1)),
        "awards": awards_kv,
    }


def _handle_11815_family_juanx(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_guild_with_reset(sess.uid)
    return [("SEND", 31815, proto_schema.encode_by_id(31815, _build_res_familyjuanx(state)))]


def _handle_11816_gojuanx_family(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11816, body) if body else {}
    juan_id = str(req.get("juanid", "1")).strip() or "1"
    gc = config_loader.get_table("guildConfig") or {}
    don_cfg = (((gc.get("active") or {}).get("donation")) or {}).get(juan_id)
    lv_nums = gc.get("level_num") or {}

    if not isinstance(don_cfg, dict) or juan_id == "sum_exp":
        pre_s = _load_guild_with_reset(sess.uid)
        pre_exp = max(0, _safe_int((pre_s.get("guild") if isinstance(pre_s.get("guild"), dict) else {}).get("donate_exp"), 0))
        return [("SEND", 31816, proto_schema.encode_by_id(31816, {"suc": 0, "juanid": juan_id, "allnumexp": pre_exp}))]

    pre_s = _load_guild_with_reset(sess.uid)
    pre_g = pre_s.get("guild") if isinstance(pre_s.get("guild"), dict) else {}
    pre_curr = pre_s.get("currencies") if isinstance(pre_s.get("currencies"), dict) else {}
    cost = don_cfg.get("cost") if isinstance(don_cfg.get("cost"), (list, tuple)) else []
    cost_ok = True
    if len(cost) >= 2:
        c_cid = _safe_int(cost[0], 0)
        c_amt = max(0, _safe_int(cost[1], 0))
        if c_amt > 0 and _safe_int(pre_curr.get(str(c_cid)), 0) < c_amt:
            cost_ok = False
    if _safe_int(pre_g.get("donate_used"), 0) >= 1 or not cost_ok:
        pre_exp = max(0, _safe_int(pre_g.get("donate_exp"), 0))
        return [("SEND", 31816, proto_schema.encode_by_id(31816, {"suc": 0, "juanid": juan_id, "allnumexp": pre_exp}))]

    suc = 0
    awards: list[tuple[int, int]] = []
    leveled_up = [False]

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal suc, awards
        _sanitize_sync_containers(state)
        _ensure_guild_daily_reset(state)
        guild = state.get("guild")
        if not isinstance(guild, dict):
            guild = {}
            state["guild"] = guild
        if _safe_int(guild.get("donate_used"), 0) >= 1:
            return
        if len(cost) >= 2 and not player_state.modify_currency(state, _safe_int(cost[0], 0), -max(0, _safe_int(cost[1], 0))):
            return
        add_exp = max(0, _safe_int(don_cfg.get("exp"), 50))
        guild["exp"] = max(0, _safe_int(guild.get("exp"), 0)) + add_exp
        guild["donate_exp"] = max(0, _safe_int(guild.get("donate_exp"), 0)) + add_exp
        guild["donate_used"] = max(0, _safe_int(guild.get("donate_used"), 0)) + 1
        guild["donate_total"] = max(0, _safe_int(guild.get("donate_total"), 0)) + 1
        task_map_don = {"1": "4", "2": "5", "3": "6"}
        gained_act = _bump_guild_active_task(guild, task_map_don.get(juan_id, "4"), 1)
        if gained_act <= 0:
            guild["active"] = max(0, _safe_int(guild.get("active"), 0)) + 20
        guild["juan_id"] = juan_id
        player_state.ensure_tasks_daily_reset(state)
        tasks_d = state.get("tasks")
        if not isinstance(tasks_d, dict):
            tasks_d = {}
            state["tasks"] = tasks_d
        dp = tasks_d.get("daily_progress")
        if not isinstance(dp, dict):
            dp = {}
            tasks_d["daily_progress"] = dp
        dp["guild_donate"] = max(0, _safe_int(dp.get("guild_donate"), 0)) + 1
        dp["9"] = max(0, _safe_int(dp.get("9"), 0)) + 1
        # Check guild level up
        old_lv = max(1, _safe_int(guild.get("level"), 1))
        cur_lv = old_lv
        while str(cur_lv) in lv_nums and isinstance(lv_nums[str(cur_lv)], dict) and "exp" in lv_nums[str(cur_lv)]:
            need_exp = max(1, _safe_int(lv_nums[str(cur_lv)].get("exp"), 0))
            if guild["exp"] >= need_exp and str(cur_lv + 1) in lv_nums:
                guild["exp"] -= need_exp
                cur_lv += 1
            else:
                break
        guild["level"] = cur_lv
        if cur_lv > old_lv:
            player_state.recompute_all_powers(state)
            leveled_up[0] = True
        aw = don_cfg.get("award")
        if aw:
            awards = _grant_awards(state, [aw])
        suc = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31816,
            proto_schema.encode_by_id(
                31816,
                {
                    "suc": suc,
                    "juanid": juan_id,
                    "allnumexp": int((new_state.get("guild") or {}).get("donate_exp", 0)),
                },
            ),
        ),
    ]
    if suc and awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    if leveled_up[0]:
        packets.append(("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": new_state.get("partners", [])})))
        packets.append(("PUSH", 50005, handlers.encode_team_packet(new_state, team_id=1)))
        packets.append(("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})))
    packets.extend(
        [
            ("PUSH", 31804, proto_schema.encode_by_id(31804, _build_res_myfamily_back(new_state))),
            ("PUSH", 31813, proto_schema.encode_by_id(31813, _build_res_active_back(new_state))),
            ("PUSH", 31815, proto_schema.encode_by_id(31815, _build_res_familyjuanx(new_state))),
            _push_reddot_packet(new_state),
        ]
    )
    return packets


def _handle_11832_juanx_getaward(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11832, body) if body else {}
    award_id = str(req.get("awardid", "")).strip()
    gc = config_loader.get_table("guildConfig")
    sum_exp_cfg = (((gc.get("active") or {}).get("donation")) or {}).get("sum_exp") or {}
    awards: list[tuple[int, int]] = []
    claimed_now = 0

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal awards, claimed_now
        _ensure_guild_daily_reset(state)
        guild = state.setdefault("guild", {})
        claimed = [str(x) for x in (guild.get("juanx_claimed") or [])]
        if award_id in claimed:
            claimed_now = 1
            return
        if not award_id or award_id not in sum_exp_cfg or not award_id.isdigit():
            return
        if int(guild.get("donate_exp", 0) or 0) < int(award_id):
            return
        claimed.append(award_id)
        guild["juanx_claimed"] = claimed
        awards = _grant_awards(state, sum_exp_cfg[award_id])
        claimed_now = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    packets.append(
        ("SEND", 31832, proto_schema.encode_by_id(31832, {"awardstate": {"key": award_id, "value": claimed_now}}))
    )
    return packets


def _handle_11817_family_skills(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 31817, proto_schema.encode_by_id(31817, _build_res_familyskills(state)))]


def _handle_11818_family_upskill(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11818, body) if body else {}
    raw_skill_id = str(req.get("skillid", "attribute_1")).strip() or "attribute_1"
    skill_id = raw_skill_id.replace("attribute_", "")
    skill_type = str(req.get("skilltype", "1")).strip() or "1"
    gc = config_loader.get_table("guildConfig")
    attr_groups = ((gc.get("active") or {}).get("attribute")) or {}
    valid_attr_names = (
        {str(a) for a in (attr_groups.get(skill_type) or [])}
        if attr_groups
        else {f"attribute_{i}" for i in range(1, 12)}
    )
    gs_cfg = config_loader.get_table("guildskillConfig")

    # Pre-check whitelist, max-level cap, and currency balance on read-only state
    # so EVERY rejection path performs strictly 0 disk writes.
    if not _is_ascii_digits(skill_id) or f"attribute_{skill_id}" not in valid_attr_names:
        return [
            (
                "SEND",
                31818,
                proto_schema.encode_by_id(
                    31818,
                    {"suc": 0, "skillid": raw_skill_id, "skilltype": skill_type, "skilllevel": 0},
                ),
            )
        ]

    pre_state = player_state.load_player(sess.uid)
    pre_guild = pre_state.get("guild") if isinstance(pre_state.get("guild"), dict) else {}
    pre_skills = pre_guild.get("skills") if isinstance(pre_guild.get("skills"), dict) else {}
    pre_cur_lv = max(0, _safe_int(pre_skills.get(skill_id), 0))
    pre_next_lv = pre_cur_lv + 1
    if str(pre_next_lv) not in gs_cfg:
        return [
            (
                "SEND",
                31818,
                proto_schema.encode_by_id(
                    31818,
                    {"suc": 0, "skillid": raw_skill_id, "skilltype": skill_type, "skilllevel": pre_cur_lv},
                ),
            )
        ]
    pre_row = gs_cfg.get(str(pre_cur_lv)) if isinstance(gs_cfg.get(str(pre_cur_lv)), dict) else {}
    pre_costs = pre_row.get("cost") if isinstance(pre_row.get("cost"), list) else []
    pre_role = pre_state.get("role") if isinstance(pre_state.get("role"), dict) else {}
    pre_currencies = pre_state.get("currencies") if isinstance(pre_state.get("currencies"), dict) else {}
    for c_entry in pre_costs:
        if not isinstance(c_entry, (list, tuple)) or len(c_entry) < 2:
            continue
        cid_int = _safe_int(c_entry[0], 0)
        amt = _safe_int(c_entry[1], 0)
        if cid_int <= 0 or amt <= 0:
            continue
        cur_bal = (
            _safe_int(pre_role.get("exp"), 0)
            if cid_int == 200000001
            else _safe_int(pre_currencies.get(str(cid_int)), 0)
        )
        if cur_bal < amt:
            return [
                (
                    "SEND",
                    31818,
                    proto_schema.encode_by_id(
                        31818,
                        {"suc": 0, "skillid": raw_skill_id, "skilltype": skill_type, "skilllevel": pre_cur_lv},
                    ),
                )
            ]

    suc = 0
    new_lv = pre_cur_lv

    # Mutate only after all pre-checks succeeded (with full dirty-state normalization)
    def _safe_mutate(state: dict[str, Any]) -> None:
        nonlocal suc, new_lv
        guild = state.get("guild")
        if not isinstance(guild, dict):
            guild = {}
            state["guild"] = guild
        skills = guild.get("skills")
        if not isinstance(skills, dict):
            skills = {str(i): 0 for i in range(1, 12)}
            guild["skills"] = skills
        if not _is_ascii_digits(skill_id) or f"attribute_{skill_id}" not in valid_attr_names:
            new_lv = 0
            return
        cur_lv = max(0, _safe_int(skills.get(skill_id), 0))
        next_lv = cur_lv + 1
        if str(next_lv) not in gs_cfg:
            new_lv = cur_lv
            return
        row = gs_cfg.get(str(cur_lv)) if isinstance(gs_cfg.get(str(cur_lv)), dict) else {}
        costs = row.get("cost") if isinstance(row.get("cost"), list) else []
        role_d = state.get("role")
        if not isinstance(role_d, dict):
            role_d = {}
            state["role"] = role_d
        currencies = state.get("currencies")
        if not isinstance(currencies, dict):
            currencies = {}
            state["currencies"] = currencies
        for c_entry in costs:
            if not isinstance(c_entry, (list, tuple)) or len(c_entry) < 2:
                continue
            cid_int, amt = _safe_int(c_entry[0], 0), _safe_int(c_entry[1], 0)
            if cid_int <= 0 or amt <= 0:
                continue
            cur_bal = _safe_int(role_d.get("exp"), 0) if cid_int == 200000001 else _safe_int(currencies.get(str(cid_int)), 0)
            if cur_bal < amt:
                new_lv = cur_lv
                return
        for c_entry in costs:
            if not isinstance(c_entry, (list, tuple)) or len(c_entry) < 2:
                continue
            cid_int, amt = _safe_int(c_entry[0], 0), _safe_int(c_entry[1], 0)
            if cid_int <= 0 or amt <= 0:
                continue
            if cid_int == 200000001:
                role_d["exp"] = _safe_int(role_d.get("exp"), 0)
            else:
                currencies[str(cid_int)] = _safe_int(currencies.get(str(cid_int)), 0)
            player_state.modify_currency(state, cid_int, -amt)
        skills[skill_id] = next_lv
        skills_peak = guild.get("skills_peak")
        if not isinstance(skills_peak, dict):
            skills_peak = {}
            guild["skills_peak"] = skills_peak
        prev_peak = max(0, _safe_int(skills_peak.get(skill_id), cur_lv))
        if next_lv > prev_peak:
            skills_peak[skill_id] = next_lv
            if _bump_guild_active_task(guild, "1", 1) <= 0:
                guild["active"] = _safe_int(guild.get("active"), 0) + 10
        player_state.recompute_all_powers(state)
        suc = 1
        new_lv = next_lv

    new_state = player_state.mutate_player(sess.uid, _safe_mutate)
    packets: list[tuple[str, int, bytes]] = []
    if suc:
        packets.append(("PUSH", 31817, proto_schema.encode_by_id(31817, _build_res_familyskills(new_state))))
        packets.append(("PUSH", 31813, proto_schema.encode_by_id(31813, _build_res_active_back(new_state))))
        packets.append(("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": new_state.get("partners", [])})))
        packets.append(("PUSH", 50005, handlers.encode_team_packet(new_state, team_id=1)))
        packets.append(("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})))
    packets.append(
        (
            "SEND",
            31818,
            proto_schema.encode_by_id(
                31818,
                {"suc": suc, "skillid": raw_skill_id, "skilltype": skill_type, "skilllevel": new_lv},
            ),
        )
    )
    return packets


def _handle_11819_family_reskills(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11819, body) if body else {}
    skill_type = str(req.get("skilltype", "1")).strip() or "1"
    gc = config_loader.get_table("guildConfig") or {}
    gs_cfg = config_loader.get_table("guildskillConfig") or {}
    attr_groups = ((gc.get("active") or {}).get("attribute")) or {}
    if attr_groups:
        raw_grp = attr_groups.get(skill_type)
        group_attrs = list(raw_grp) if isinstance(raw_grp, (list, tuple)) else []
    else:
        group_attrs = [f"attribute_{i}" for i in range(1, 12)]

    pre_state = player_state.load_player(sess.uid)
    pre_guild = pre_state.get("guild") if isinstance(pre_state.get("guild"), dict) else {}
    pre_skills = pre_guild.get("skills") if isinstance(pre_guild.get("skills"), dict) else {}
    if not group_attrs or not any(_safe_int(pre_skills.get(str(aname).replace("attribute_", "")), 0) > 0 for aname in group_attrs):
        return [("SEND", 31819, proto_schema.encode_by_id(31819, {"suc": 0, "skilltype": skill_type}))]

    did_reset = 0

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal did_reset
        if not group_attrs:
            return
        _sanitize_sync_containers(state)
        guild = state.get("guild")
        if not isinstance(guild, dict):
            guild = {}
            state["guild"] = guild
        skills = guild.get("skills")
        if not isinstance(skills, dict):
            skills = {str(i): 0 for i in range(1, 12)}
            guild["skills"] = skills
        if not any(_safe_int(skills.get(str(aname).replace("attribute_", "")), 0) > 0 for aname in group_attrs):
            return
        # Single-player policy: free skill reset with full currency refund; record skills_peak to block active farming.
        skills_peak = guild.get("skills_peak")
        if not isinstance(skills_peak, dict):
            skills_peak = {}
            guild["skills_peak"] = skills_peak
        for aname in group_attrs:
            sk_id = str(aname).replace("attribute_", "")
            cur_lv = max(0, _safe_int(skills.get(sk_id), 0))
            if cur_lv > _safe_int(skills_peak.get(sk_id), 0):
                skills_peak[sk_id] = cur_lv
            for lv in range(cur_lv):
                for c_entry in (gs_cfg.get(str(lv)) or {}).get("cost") or []:
                    if isinstance(c_entry, (list, tuple)) and len(c_entry) >= 2:
                        player_state.modify_currency(state, _safe_int(c_entry[0], 0), _safe_int(c_entry[1], 0))
            skills[sk_id] = 0
        player_state.recompute_all_powers(state)
        did_reset = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31819, proto_schema.encode_by_id(31819, {"suc": did_reset, "skilltype": skill_type})),
    ]
    if did_reset:
        packets.extend(
            [
                ("PUSH", 31817, proto_schema.encode_by_id(31817, _build_res_familyskills(new_state))),
                ("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": new_state.get("partners", [])})),
                ("PUSH", 50005, handlers.encode_team_packet(new_state, team_id=1)),
                ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})),
            ]
        )
    return packets


def _handle_11820_familyboss_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_guild_with_reset(sess.uid)
    return [("SEND", 31820, proto_schema.encode_by_id(31820, _build_res_familyboss_back(state)))]


def _handle_11821_familyboss_ranks(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11821, body) if body else {}
    fubenid = str(req.get("fubenid", "1"))
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    guild = state.get("guild") or {}
    hurt = int(guild.get("old_hurt", 0) or 0)
    liked = [str(x) for x in (guild.get("boss_liked") or [])]
    my_pid = str(role.get("player_id", "100001"))
    raw_entries: list[dict[str, Any]] = []
    if hurt > 0:
        raw_entries.append(
            {
                "cid": str(role.get("head", 60001312)),
                "playerid": my_pid,
                "name": str(role.get("role_name", "本地道君")),
                "level": int(role.get("level", 60)),
                "hurt_val": hurt,
                "lovenum": 1 if my_pid in liked else 0,
            }
        )
    for idx, npc in enumerate(_build_guild_npc_members()[:6], start=1):
        npc_pid = str(npc["playerid"])
        npc_hurt = max(120000, int(npc["power"]) * (3 - min(2, idx // 3)))
        raw_entries.append(
            {
                "cid": str(npc["cid"]),
                "playerid": npc_pid,
                "name": str(npc["name"]),
                "level": int(npc["level"]),
                "hurt_val": npc_hurt,
                "lovenum": (1 if npc_pid in liked else 0) + max(0, 3 - idx),
            }
        )
    raw_entries.sort(key=lambda r: int(r["hurt_val"]), reverse=True)
    ranks = [
        {
            "rank": pos,
            "cid": r["cid"],
            "playerid": r["playerid"],
            "name": r["name"],
            "level": r["level"],
            "hurt": str(r["hurt_val"]),
            "lovenum": r["lovenum"],
        }
        for pos, r in enumerate(raw_entries, start=1)
    ]
    return [
        (
            "SEND",
            31821,
            proto_schema.encode_by_id(
                31821,
                {
                    "ranks": ranks,
                    "fubenid": fubenid,
                    "playerlove": liked,
                    "hasnum": 1,
                    "final_name": str(guild.get("boss_killer") or role.get("role_name", "")) if int(guild.get("boss_kills", 0) or 0) > 0 or int(guild.get("boss_hp_pct", 100)) == 0 else "",
                },
            ),
        )
    ]


def _guild_boss_buff_params() -> tuple[int, int, int, int, int, list[list[int]]]:
    """Return (step_pct, max_pct, buy_cid, buy_amt, max_buy_num, buy_costs) from guildConfig.active.boss."""
    gc = config_loader.get_table("guildConfig") or {}
    boss = (gc.get("active") or {}).get("boss") or {}
    promote = boss.get("promote")
    step_pct = max(1, int(round(float(promote[1]) * 100))) if isinstance(promote, (list, tuple)) and len(promote) >= 2 else 2
    promote_max = boss.get("promote_max")
    max_pct = max(step_pct, int(round(float(promote_max[1]) * 100))) if isinstance(promote_max, (list, tuple)) and len(promote_max) >= 2 else 20
    promote_buy = boss.get("promote_buy")
    if isinstance(promote_buy, (list, tuple)) and len(promote_buy) >= 2:
        buy_cid, buy_amt = int(promote_buy[0]), max(1, int(promote_buy[1]))
    else:
        buy_cid, buy_amt = 200000003, 20
    max_buy_num = max(1, int(boss.get("buy_num", 4) or 4))
    raw_costs = boss.get("buy_cost") or []
    buy_costs = [list(c) for c in raw_costs if isinstance(c, (list, tuple)) and len(c) >= 2]
    if not buy_costs:
        buy_costs = [[200000003, 20], [200000003, 30], [200000003, 40], [200000003, 60]]
    return step_pct, max_pct, buy_cid, buy_amt, max_buy_num, buy_costs


def _handle_11822_familyboss_buynum(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    suc = 0
    _, _, _, _, max_buy_num, buy_costs = _guild_boss_buff_params()

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal suc
        _ensure_guild_daily_reset(state)
        guild = state.setdefault("guild", {})
        cur_buy = max(0, int(guild.get("boss_buy_num", 0) or 0))
        if cur_buy >= min(max_buy_num, len(buy_costs)):
            return
        cost_cid = int(buy_costs[cur_buy][0])
        cost_amt = max(1, int(buy_costs[cur_buy][1]))
        if not player_state.modify_currency(state, cost_cid, -cost_amt):
            return
        guild["boss_times"] = int(guild.get("boss_times", 0)) + 1
        guild["boss_buy_num"] = cur_buy + 1
        suc = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    guild = new_state.get("guild") or {}
    packets: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31822,
            proto_schema.encode_by_id(
                31822,
                {
                    "suc": suc,
                    "freenum": int(guild.get("boss_times", 0)),
                    "buynum": int(guild.get("boss_buy_num", 0)),
                },
            ),
        )
    ]
    if suc:
        packets.append(("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})))
    return packets


def _handle_11823_familyboss_challge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11823, body) if body else {}
    fubenid = str(req.get("fubenid", "")).strip()
    req_type = int(req.get("type", 1))
    gc = config_loader.get_table("guildConfig")
    boss_cfg = ((gc.get("active") or {}).get("boss")) or {}
    boss_chapters = (
        boss_cfg.get("chapter")
        if isinstance(boss_cfg.get("chapter"), dict) and boss_cfg.get("chapter")
        else {k: v for k, v in boss_cfg.items() if isinstance(v, dict)}
    )

    state = _load_guild_with_reset(sess.uid)
    guild = state.get("guild") or {}
    cur_times = int(guild.get("boss_times", 2))
    if cur_times <= 0:
        return [
            (
                "SEND",
                31823,
                proto_schema.encode_by_id(
                    31823,
                    {
                        "bosshp": int(guild.get("boss_hp_pct", 100)),
                        "freenum": 0,
                        "type": req_type,
                        "limit_count": 0,
                    },
                ),
            )
        ]

    if fubenid and boss_chapters and fubenid not in boss_chapters:
        return [
            (
                "SEND",
                31823,
                proto_schema.encode_by_id(
                    31823,
                    {
                        "bosshp": int(guild.get("boss_hp_pct", 100)),
                        "freenum": cur_times,
                        "type": req_type,
                        "limit_count": int(guild.get("boss_buy_times", 0)),
                    },
                ),
            )
        ]
    stage_key = fubenid if fubenid in boss_chapters else str(guild.get("boss_stage", 1))
    if stage_key not in boss_chapters:
        stage_key = next(iter(boss_chapters.keys()), "1")
    ch_entry = boss_chapters.get(stage_key) or {}
    if isinstance(ch_entry, dict) and isinstance(ch_entry.get("chapter_boss"), dict) and ch_entry["chapter_boss"]:
        cb_map = ch_entry["chapter_boss"]
        row = cb_map.get("1") or next(iter(cb_map.values()), {})
    else:
        row = ch_entry if isinstance(ch_entry, dict) else {}

    boss_cid = int(row.get("boss_image", 12020101))
    fight_id = int(row.get("fight_id", 401000001))
    boss_name = str(row.get("boss_name", "宗族凶兽"))
    once_awards = row.get("once") or [[200000007, 10], [200000002, 20000]]
    rank_awards = ((row.get("ranking") or {}).get("1-1")) or []

    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=[boss_cid, 12010105, 12020205],
        fight_type=401,
        battle_id=fight_id,
        rname=boss_name,
        awards=once_awards,
        enemy_scale=0.85,
    )
    won = int(fight_dict.get("result", 0)) == 1
    dealt_dmg = 0
    for hv in fight_dict.get("hurt_value") or []:
        if isinstance(hv, dict):
            raw_key = hv.get("key")
            key_s = str(raw_key).strip() if raw_key is not None else ""
            if key_s != "" and (not key_s.isdigit() or int(key_s) >= 10):
                continue
            s = str(hv.get("value", "") or hv.get("hurt", "") or "")
            parts = s.split("_")
            if parts:
                try:
                    dealt_dmg += max(0, int(parts[0].strip()))
                except (TypeError, ValueError):
                    continue
    if dealt_dmg <= 0:
        dealt_dmg = max(50000, _get_player_combat(state))
    total_awards: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal total_awards
        _ensure_guild_daily_reset(st)
        g = st.setdefault("guild", {})
        rem = int(g.get("boss_times", 2))
        if rem <= 0:
            return
        g["boss_times"] = rem - 1
        buff_pct = max(0, int(g.get("buff_num", 0) or 0))
        eff_dmg = int(round(dealt_dmg * (1.0 + buff_pct / 100.0)))
        g["old_hurt"] = int(g.get("old_hurt", 0)) + eff_dmg
        if _bump_guild_active_task(g, "2", 1) <= 0:
            g["active"] = int(g.get("active", 0)) + 15
        player_state.ensure_tasks_daily_reset(st)
        dp = st.setdefault("tasks", {}).setdefault("daily_progress", {})
        dp["guild_boss"] = int(dp.get("guild_boss", 0)) + 1
        dp["8"] = int(dp.get("8", 0)) + 1
        cur_hp = int(g.get("boss_hp_pct", 100))
        hp_drop = max(35, min(100, 35 + buff_pct))
        killed = won or cur_hp <= hp_drop
        if killed:
            g["boss_hp_pct"] = 0
            g["boss_kills"] = int(g.get("boss_kills", 0)) + 1
            g["boss_killer"] = str((st.get("role") or {}).get("role_name", "本地道君"))
            next_stage = int(stage_key) + 1 if stage_key.isdigit() else 2
            if str(next_stage) in boss_cfg:
                g["boss_stage"] = next_stage
                g["boss_hp_pct"] = 100
            total_awards = _grant_awards(st, list(once_awards) + list(rank_awards))
        else:
            g["boss_hp_pct"] = max(1, cur_hp - hp_drop)
            total_awards = _grant_awards(st, once_awards)
        logs = g.setdefault("doing_logs", [])
        logs.append({"dotype": 20 if killed else 21, "stage": stage_key, "dmg": eff_dmg, "ts": int(time.time())})
        del logs[:-20]

    new_state = player_state.mutate_player(sess.uid, _mutate)
    ng = new_state.get("guild") or {}
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("PUSH", 31820, proto_schema.encode_by_id(31820, _build_res_familyboss_back(new_state))),
        (
            "SEND",
            31823,
            proto_schema.encode_by_id(
                31823,
                {
                    "bosshp": int(ng.get("boss_hp_pct", 0 if won else 65)),
                    "freenum": int(ng.get("boss_times", 0)),
                    "type": req_type,
                    "limit_count": int(ng.get("boss_times", 0)),
                },
            ),
        ),
    ]
    if total_awards:
        packets.extend(handlers.push_award_and_sync(new_state, total_awards, award_type=1))
    packets.append(_push_reddot_packet(new_state))
    return packets


def _ensure_guild_redbags(state: dict[str, Any]) -> list[dict[str, Any]]:
    g = state.get("guild")
    if not isinstance(g, dict):
        g = {}
        state["guild"] = g
    pool = g.get("redbag_pool")
    if not isinstance(pool, list):
        pool = []
        g["redbag_pool"] = pool
    if not pool:
        pool.extend(
            [
                {
                    "redbagid": "rb_preset_1",
                    "redconfigid": "1",
                    "redplayer": "青丘狐仙",
                    "playerid": "90000000002",
                    "cid": "60001312",
                    "hasnum": 10,
                    "claimed_uids": [],
                    "redplayers": [],
                },
                {
                    "redbagid": "rb_preset_2",
                    "redconfigid": "2",
                    "redplayer": "昆仑剑尊",
                    "playerid": "90000000003",
                    "cid": "60001312",
                    "hasnum": 10,
                    "claimed_uids": [],
                    "redplayers": [],
                },
                {
                    "redbagid": "rb_preset_3",
                    "redconfigid": "3",
                    "redplayer": "蓬莱仙子",
                    "playerid": "90000000004",
                    "cid": "60001312",
                    "hasnum": 20,
                    "claimed_uids": [],
                    "redplayers": [],
                },
            ]
        )
    return pool


def _handle_11824_redbag_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    gc = config_loader.get_table("guildConfig")
    red_cfg = ((gc.get("active") or {}).get("redenvelope")) or {}
    state = _load_guild_with_reset(sess.uid)
    bought = ((state.get("guild") or {}).get("redbags_bought")) or {}
    redstate = [
        {"key": str(k), "value": str(int(bought.get(str(k), 0)))}
        for k in sorted(red_cfg.keys(), key=lambda x: int(x) if str(x).isdigit() else 99)
        if isinstance(red_cfg.get(k), dict)
    ]
    return [("SEND", 31824, proto_schema.encode_by_id(31824, {"redstate": redstate}))]


def _handle_11825_buyredbag(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11825, body) if body else {}
    redid = str(req.get("redid", "")).strip()
    gc = config_loader.get_table("guildConfig")
    red_cfg = ((gc.get("active") or {}).get("redenvelope")) or {}
    rcfg = red_cfg.get(redid)
    awards: list[tuple[int, int]] = []
    bought_cnt = 0
    suc = 0

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards, bought_cnt, suc
        _ensure_guild_daily_reset(st)
        if not redid or not isinstance(rcfg, dict):
            return
        sendout_award = rcfg.get("sendout_award") or [[200000003, 120]]
        total_num = max(1, int(rcfg.get("num", 10)))
        day_limit = max(1, int(rcfg.get("sendout_day", 30)))
        pool = _ensure_guild_redbags(st)
        g = st.get("guild")
        if not isinstance(g, dict):
            g = {}
            st["guild"] = g
        bought = g.get("redbags_bought")
        if not isinstance(bought, dict):
            bought = {}
            g["redbags_bought"] = bought
        prev_cnt = int(bought.get(redid, 0))
        if prev_cnt >= day_limit:
            bought_cnt = prev_cnt
            return
        bought_cnt = prev_cnt + 1
        bought[redid] = bought_cnt
        role = st.get("role") or {}
        rb_id = f"rb_{len(pool) + 1}_{int(time.time())}"
        pool.append(
            {
                "redbagid": rb_id,
                "redconfigid": redid,
                "redplayer": str(role.get("role_name", "本地道君")),
                "playerid": str(role.get("player_id", "100001")),
                "cid": str(role.get("head", 60001312)),
                "hasnum": total_num,
                "claimed_uids": [],
                "redplayers": [],
            }
        )
        if len(pool) > 30:
            del pool[:-30]
        _bump_guild_active_task(g, "7", 1)
        awards = _grant_awards(st, sendout_award)
        suc = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31825, proto_schema.encode_by_id(31825, {"suc": suc, "redstate": {"key": redid, "value": bought_cnt}})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    packets.append(("PUSH", 31312, proto_schema.encode_by_id(31312, {"red_dot": 1 if _chat_redbag_has_unclaimed(new_state) else 0})))
    packets.append(_push_reddot_packet(new_state))
    return packets


def _handle_11826_look_redbag(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_guild_with_reset(sess.uid)
    my_uid = str((state.get("role") or {}).get("player_id", "100001"))
    pool = _ensure_guild_redbags(state)
    redbags = [
        {
            "redbagid": str(rb.get("redbagid", "")),
            "redconfigid": str(rb.get("redconfigid", "1")),
            "redplayer": str(rb.get("redplayer", "本地道君")),
            "isget": 1 if my_uid in (rb.get("claimed_uids") or []) else 0,
            "num": int(rb.get("hasnum", 0)),
        }
        for rb in pool
    ]
    return [("SEND", 31826, proto_schema.encode_by_id(31826, {"redbags": redbags, "isnum": len(redbags)}))]


def _handle_11827_get_redbag(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11827, body) if body else {}
    red_key = str(req.get("redid", "")).strip()
    gc = config_loader.get_table("guildConfig")
    red_cfg = ((gc.get("active") or {}).get("redenvelope")) or {}
    awards: list[tuple[int, int]] = []
    suc = 0
    rb_snap: dict[str, Any] = {}

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards, suc, rb_snap
        _ensure_guild_daily_reset(st)
        pool = _ensure_guild_redbags(st)
        role = st.get("role") or {}
        my_uid = str(role.get("player_id", "100001"))
        target = next((rb for rb in pool if str(rb.get("redbagid", "")) == red_key), None)
        if target is None and pool:
            target = next((rb for rb in pool if my_uid not in (rb.get("claimed_uids") or []) and int(rb.get("hasnum", 0)) > 0), pool[0])
        if target is None:
            return
        claimed = target.setdefault("claimed_uids", [])
        if my_uid not in claimed and int(target.get("hasnum", 0)) > 0:
            claimed.append(my_uid)
            target["hasnum"] = max(0, int(target.get("hasnum", 1)) - 1)
            rc = red_cfg.get(str(target.get("redconfigid", "1"))) or {}
            amt = rc.get("amount") or [200000002, 50000]
            base_share = max(1, int(amt[1]) // max(1, int(rc.get("num", 10))))
            min_f = float(red_cfg.get("min", 0.5) or 0.5)
            max_f = float(red_cfg.get("max", 1.5) or 1.5)
            seed_idx = (len(claimed) + sum(ord(ch) for ch in str(target.get("redbagid", "")))) % 5
            factor = min_f + (max_f - min_f) * (0.25 + seed_idx * 0.15)
            share = max(1, int(round(base_share * min(max_f, max(min_f, factor)))))
            target.setdefault("redplayers", []).append(
                {
                    "playerid": my_uid,
                    "cid": str(role.get("head", 60001312)),
                    "name": str(role.get("role_name", "本地道君")),
                    "hasnum": share,
                    "hastimer": int(time.time()),
                    "pos": 1,
                }
            )
            g = st.setdefault("guild", {})
            g["redbag_grab_count"] = int(g.get("redbag_grab_count", 0)) + 1
            awards = _grant_awards(st, [[int(amt[0]), share]])
            suc = 1
        rb_snap = dict(target)

    new_state = player_state.mutate_player(sess.uid, _mutate)
    role = new_state.get("role") or {}
    reddata = {
        "redconfigid": str(rb_snap.get("redconfigid", "1")),
        "redplayer": str(rb_snap.get("redplayer", role.get("role_name", "本地道君"))),
        "hasnum": int(rb_snap.get("hasnum", 0)),
        "redplayers": list(rb_snap.get("redplayers") or []),
        "playerid": str(rb_snap.get("playerid", role.get("player_id", "100001"))),
        "cid": str(rb_snap.get("cid", role.get("head", 60001312))),
    }
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31827, proto_schema.encode_by_id(31827, {"suc": suc, "reddata": reddata})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    packets.append(("PUSH", 31312, proto_schema.encode_by_id(31312, {"red_dot": 1 if _chat_redbag_has_unclaimed(new_state) else 0})))
    packets.append(_push_reddot_packet(new_state))
    return packets


def _handle_11828_redbag_ranks(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_guild_with_reset(sess.uid)
    role = state.get("role") or {}
    g = state.get("guild") or {}
    bought = g.get("redbags_bought") or {}
    sent_cnt = sum(int(v) for v in bought.values())
    pool = _ensure_guild_redbags(dict(state))
    cfg_ids = sorted({str(k) for k in bought.keys()} | {str(rb.get("redconfigid", "1")) for rb in pool if isinstance(rb, dict)})
    my_rednum = max(1, sent_cnt + int(g.get("redbag_grab_count", 0) or 0))
    raw_ranks: list[dict[str, Any]] = [
        {
            "playerid": str(role.get("player_id", "100001")),
            "cid": str(role.get("head", 60001312)),
            "name": str(role.get("role_name", "本地道君")),
            "rednum": my_rednum,
            "redconfigids": cfg_ids or ["1"],
            "is_me": True,
        }
    ]
    for idx, npc in enumerate(_build_guild_npc_members()[:5], start=1):
        raw_ranks.append(
            {
                "playerid": str(npc["playerid"]),
                "cid": str(npc["cid"]),
                "name": str(npc["name"]),
                "rednum": max(1, 7 - idx),
                "redconfigids": ["1", "2"] if idx <= 2 else ["1"],
                "is_me": False,
            }
        )
    raw_ranks.sort(key=lambda r: (-int(r["rednum"]), not r["is_me"]))
    ranks = [
        {
            "playerid": r["playerid"],
            "cid": r["cid"],
            "name": r["name"],
            "rank": pos,
            "rednum": r["rednum"],
            "redconfigids": r["redconfigids"],
        }
        for pos, r in enumerate(raw_ranks, start=1)
    ]
    return [("SEND", 31828, proto_schema.encode_by_id(31828, {"ranks": ranks, "isnum": len(ranks)}))]


def _handle_11829_addbuff_family(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    step_pct, max_pct, buy_cid, buy_amt, _, _ = _guild_boss_buff_params()
    suc = 0

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal suc
        g = state.setdefault("guild", {})
        cur_pct = max(0, int(g.get("buff_num", 0) or 0))
        if cur_pct >= max_pct:
            return
        if not player_state.modify_currency(state, buy_cid, -buy_amt):
            return
        g["buff_num"] = min(max_pct, cur_pct + step_pct)
        g["buff_end_ts"] = int(time.time()) + 3600
        g["buff_timer"] = 3600
        _bump_guild_active_task(g, "8", 1)
        suc = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    g = new_state.get("guild") or {}
    rem_buff = max(0, min(3600, int(g.get("buff_end_ts", 0)) - int(time.time()))) if g.get("buff_end_ts") else min(3600, int(g.get("buff_timer", 0)))
    pkts: list[tuple[str, int, bytes]] = [
        ("SEND", 31829, proto_schema.encode_by_id(31829, {"buffnum": int(g.get("buff_num", 0)), "bufftimer": rem_buff}))
    ]
    if suc:
        pkts.append(("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})))
    return pkts


def _handle_11830_fabuinfo_family(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    def _mutate(st: dict[str, Any]) -> None:
        g = st.setdefault("guild", {})
        g["recruit_posted_at"] = int(time.time())

    player_state.mutate_player(sess.uid, _mutate)
    return []


def _handle_11522_bind_yqs_qq(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11522, body) if body else {}
    qq = str(req.get("qq", "") or "").strip()
    suc = 1 if (qq and qq.isascii() and qq.isdigit() and 5 <= len(qq) <= 16) else 0

    def _mutate(state: dict[str, Any]) -> None:
        if not suc:
            return
        settings = state.setdefault("settings", {})
        settings["yqs_qq"] = qq
        state.setdefault("role", {})["yqs_qq"] = qq

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 31522, proto_schema.encode_by_id(31522, {"suc": suc}))]


def _handle_11831_familyfuben_dian(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11831, body) if body else {}
    pid = str(req.get("playerid", "")).strip()
    awards: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards
        _ensure_guild_daily_reset(st)
        g = st.setdefault("guild", {})
        liked = g.setdefault("boss_liked", [])
        if pid and pid not in liked and len(liked) < 5:
            liked.append(pid)
            awards = _grant_awards(st, [[200000007, 100], [200000002, 15000], [201000002, 10]])
            _append_guild_log(g, "boss_like", f"为宗族副本成员{pid}点赞")

    new_state = player_state.mutate_player(sess.uid, _mutate)
    hasnum = max(1, len((new_state.get("guild") or {}).get("boss_liked") or []))
    pkts: list[tuple[str, int, bytes]] = [
        ("SEND", 31831, proto_schema.encode_by_id(31831, {"playerid": pid, "hasnum": hasnum})),
    ]
    if awards:
        pkts.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    return pkts


def _handle_11833_check_redbag(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11833, body) if body else {}
    rb_id = str(req.get("redbagid", "")).strip()
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    pool = _ensure_guild_redbags(state)
    rb = next((r for r in pool if str(r.get("redbagid", "")) == rb_id), pool[0])
    return [
        (
            "SEND",
            31833,
            proto_schema.encode_by_id(
                31833,
                {
                    "reddata": {
                        "redconfigid": str(rb.get("redconfigid", "1")),
                        "redplayer": str(rb.get("redplayer", role.get("role_name", "本地道君"))),
                        "hasnum": int(rb.get("hasnum", 0)),
                        "redplayers": list(rb.get("redplayers") or []),
                        "playerid": str(rb.get("playerid", role.get("player_id", "100001"))),
                        "cid": str(rb.get("cid", role.get("head", 60001312))),
                    }
                },
            ),
        )
    ]


def _build_motorcade_player(state: dict[str, Any]) -> dict[str, Any]:
    role = state.get("role") or {}
    head_str = (
        f"{role.get('head', 60001312)}_{role.get('head_frame', 60100001)}_"
        f"{role.get('level', 60)}_0_{role.get('say_frame', 60400001)}"
    )
    return {
        "player_id": str(role.get("player_id", "100001")),
        "name": str(role.get("role_name", "本地道君")),
        "combat": _get_player_combat(state),
        "role_head": head_str,
        "is_leader": 1,
        "intercept": 0,
    }


def _handle_11834_motorcade_open(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    g = state.get("guild") or {}
    mc = g.get("motorcade") or {}
    gname = str(g.get("name", "山海仙宗")) or "山海仙宗"
    msgs = [f"{gname} 运镖车队已开启（积分 {int(mc.get('score', 100))}）"]
    for rec in (mc.get("records") or [])[-3:]:
        if isinstance(rec, dict) and rec.get("msg"):
            msgs.append(str(rec["msg"]))
    return [("SEND", 31834, proto_schema.encode_by_id(31834, {"message": msgs, "is_open": 1, "type": int(mc.get("team_type", 1))}))]


def _handle_11835_motorcade_rank(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11835, body) if body else {}
    idx = int(req.get("index", 1))
    state = player_state.load_player(sess.uid)
    gname = (str((state.get("guild") or {}).get("name", "山海仙宗")) or "山海仙宗").replace("_", "")
    score = int(((state.get("guild") or {}).get("motorcade") or {}).get("score", 100))
    return [("SEND", 31835, proto_schema.encode_by_id(31835, {"index": idx, "ranks": [f"1_{gname}_{score}"], "my_rank": f"1_{gname}_{score}"}))]


def _handle_11836_motorcade_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11836, body) if body else {}
    req_type = int(req.get("type", 1))
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    mc = (state.get("guild") or {}).get("motorcade") or {}
    my_tid = int(mc.get("team_id", 0))
    car_list = [
        {
            "team_id": my_tid or 1,
            "team_name": str(role.get("role_name", "本地道君")),
            "team_combat": _get_player_combat(state),
            "team_num": 1,
            "team_time": 3600,
            "team_type": max(0, min(2, int(mc.get("team_type", 1)))),
            "role_head": (
                f"{role.get('head', 60001312)}_{role.get('head_frame', 60100001)}_"
                f"{role.get('level', 60)}_0_{role.get('say_frame', 60400001)}"
            ),
        }
    ]
    return [
        (
            "SEND",
            31836,
            proto_schema.encode_by_id(
                31836,
                {
                    "type": req_type,
                    "car_list": car_list,
                    "activity_time": 86400,
                    "family_score": int(mc.get("score", 100)),
                    "last_time": 3600,
                    "create_num": int(mc.get("create_num", 2)),
                    "intercept_num": int(mc.get("intercept_num", 3)),
                    "family_list": car_list,
                    "my_team_id": my_tid,
                    "state": int(mc.get("state", 1)),
                },
            ),
        )
    ]


def _handle_11837_motorcade_create(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11837, body) if body else {}
    req_type = int(req.get("type", 1))
    tid = int(req.get("team_id", 1)) or 1

    def _mutate(st: dict[str, Any]) -> None:
        g = st.setdefault("guild", {})
        mc = g.setdefault("motorcade", {"team_id": 0, "team_type": 1, "score": 100, "create_num": 2, "intercept_num": 3, "state": 1, "is_auto": 1})
        mc["team_id"] = tid
        mc["team_type"] = req_type
        mc["state"] = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    mc = (new_state.get("guild") or {}).get("motorcade") or {}
    return [
        (
            "SEND",
            31837,
            proto_schema.encode_by_id(
                31837,
                {
                    "team_id": tid,
                    "team_list": [_build_motorcade_player(new_state)],
                    "type": req_type,
                    "team_type": int(mc.get("team_type", 1)),
                    "is_auto": int(mc.get("is_auto", 1)),
                    "my_team_id": tid,
                    "state": 1,
                },
            ),
        )
    ]


def _handle_11838_motorcade_invite(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11838, body) if body else {}
    req_type = int(req.get("type", 1))
    tid = int(req.get("team_id", 1) or 1)
    is_auto = int(req.get("is_auto", 1) or 1)

    def _mutate(st: dict[str, Any]) -> None:
        mc = st.setdefault("guild", {}).setdefault("motorcade", {"team_id": tid, "team_type": 1, "score": 100, "create_num": 2, "intercept_num": 3, "state": 1})
        mc["is_auto"] = is_auto
        mc["team_id"] = tid

    new_state = player_state.mutate_player(sess.uid, _mutate)
    return [
        (
            "PUSH",
            31837,
            proto_schema.encode_by_id(
                31837,
                {
                    "team_id": tid,
                    "team_list": [_build_motorcade_player(new_state)],
                    "type": req_type,
                    "team_type": 1,
                    "is_auto": is_auto,
                    "my_team_id": tid,
                    "state": 1,
                },
            ),
        )
    ]


def _handle_11839_motorcade_event(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11839, body) if body else {}
    ev = int(req.get("event", 1))
    if ev == 999 or ev <= 0:
        return [("SEND", 31839, proto_schema.encode_by_id(31839, {"event": -1}))]
    awards: list[tuple[int, int]] = []
    accepted = False

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards, accepted
        _ensure_guild_daily_reset(st)
        mc = st.setdefault("guild", {}).setdefault("motorcade", {"score": 100})
        used = int(mc.get("events_today", 0) or 0)
        if used >= 5:
            return
        mc["events_today"] = used + 1
        mc["score"] = int(mc.get("score", 100)) + 20
        gr_cfg = config_loader.get_table("guildRallyingConfig")
        te_list = ((gr_cfg.get("track_events") or {}).get("events")) or []
        ev_awards: list[list[int]] = []
        if isinstance(te_list, list) and te_list:
            te_row = te_list[(ev - 1 + used) % len(te_list)]
            if isinstance(te_row, dict) and te_row.get("award"):
                ev_awards = [list(a) for a in te_row["award"] if isinstance(a, (list, tuple)) and len(a) >= 2]
        if not ev_awards:
            ev_awards = [[200000007, 100], [200000002, 20000]]
        if used + 1 in (3, 5):
            sched_aw = (gr_cfg.get("schedule_award") or {}).get("1" if used + 1 == 3 else "2") or [[200000007, 500], [200000002, 100000]]
            ev_awards.extend([list(a) for a in sched_aw if isinstance(a, (list, tuple)) and len(a) >= 2])
            ev_awards.append([201000002, 20])
        awards = _grant_awards(st, ev_awards)
        accepted = True

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [("SEND", 31839, proto_schema.encode_by_id(31839, {"event": ev if accepted else -1}))]
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    return packets


def _handle_11840_gouxuan_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11840, body) if body else {}
    val = int(req.get("xuan_num", 0))

    def _mutate(st: dict[str, Any]) -> None:
        st.setdefault("guild", {})["gouxuan"] = val

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 31840, proto_schema.encode_by_id(31840, {"xuan_num": val}))]


_XIANMAI_RIVAL_TEAMS: tuple[tuple[int, str, str, float, list[int]], ...] = (
    (2, "太初剑尊", "昆仑仙宗", 0.72, [12010212, 12020212, 12020812]),
    (3, "青丘狐仙", "青丘古族", 0.82, [12010812, 12021512, 12020212]),
    (4, "蓬莱散仙", "蓬莱仙阁", 0.90, [12020212, 12020812, 12050410]),
    (5, "九天玄女", "九天玄宗", 1.00, [12010212, 12010812, 12021512]),
    (6, "归墟道主", "归墟剑派", 1.12, [12010812, 12020812, 12050410]),
)


def _build_xianmai_team_list(state: dict[str, Any]) -> list[dict[str, Any]]:
    role = state.get("role") or {}
    g = state.get("guild") or {}
    xm = state.get("xianmai") or {}
    my_combat = max(5000, _get_player_combat(state))
    defeated = {int(x) for x in (xm.get("defeated_teams") or []) if str(x).isdigit()}
    teams: list[dict[str, Any]] = [
        {
            "team_id": 1,
            "name": str(role.get("role_name", "本地道君")),
            "family": str(g.get("name", "山海仙宗")) or "山海仙宗",
            "team_combat": my_combat,
            "team_num": 1,
            "role_head": (
                f"{role.get('head', 60001312)}_{role.get('head_frame', 60100001)}_"
                f"{role.get('level', 60)}_0_{role.get('say_frame', 60400001)}"
            ),
            "is_pk": 1 if 1 in defeated else 0,
        }
    ]
    base_lv = max(40, int(role.get("level", 60) or 60))
    for tid, leader_nm, fam_nm, scale, _cids in _XIANMAI_RIVAL_TEAMS:
        teams.append(
            {
                "team_id": tid,
                "name": leader_nm,
                "family": fam_nm,
                "team_combat": max(3000, int(my_combat * scale)),
                "team_num": tid,
                "role_head": f"60001312_60100001_{base_lv}_0_60400001",
                "is_pk": 1 if tid in defeated else 0,
            }
        )
    return teams


def _handle_11841_family_xianmai_open(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    xm = state.get("xianmai") or {}
    return [
        (
            "SEND",
            31841,
            proto_schema.encode_by_id(
                31841,
                {
                    "message": "1_2",
                    "is_open": 1,
                    "time": 86400,
                    "score": int(xm.get("score", 0)),
                    "items": int(xm.get("items", 0)),
                    "sign_up": int(xm.get("signed", 0)),
                },
            ),
        )
    ]


def _handle_11842_family_xianmai(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11842, body) if body else {}
    req_type = int(req.get("type", 1))
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    xm = state.get("xianmai") or {}
    tlist = _build_xianmai_team_list(state)
    if req_type == 2:
        gname = str((state.get("guild") or {}).get("name", "") or "")
        filtered = [t for t in tlist if gname and t.get("family") == gname]
        if filtered:
            tlist = filtered
    return [
        (
            "SEND",
            31842,
            proto_schema.encode_by_id(
                31842,
                {
                    "message": "1_2",
                    "team_list": tlist,
                    "timer": 3600,
                    "count": int(xm.get("count", 3)),
                    "buy_times": int(xm.get("buy_times", 0)),
                    "score": int(xm.get("score", 0)),
                    "items": int(xm.get("items", 0)),
                },
            ),
        )
    ]


def _handle_11843_xianmai_rank(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11843, body) if body else {}
    req_type = int(req.get("type", 1))
    state = player_state.load_player(sess.uid)
    xm = state.get("xianmai") or {}
    if req_type == 1:
        disp_name = (str((state.get("role") or {}).get("role_name", "本地道君")) or "本地道君").replace("_", "")
        peers = [
            ("太初剑尊", 1280), ("青丘狐仙", 1120), ("昆仑真君", 980),
            ("蓬莱散仙", 860), ("九天玄女", 740), ("归墟道主", 620),
            ("扶桑圣子", 510), ("不周行者", 390), ("瑶池仙子", 260),
        ]
    else:
        disp_name = (str((state.get("guild") or {}).get("name", "山海仙宗")) or "山海仙宗").replace("_", "")
        peers = [
            ("昆仑仙宗", 5200), ("蓬莱仙阁", 4600), ("青丘古族", 4100),
            ("太古龙宫", 3600), ("九天玄宗", 3100), ("扶桑神殿", 2600),
            ("归墟剑派", 2100), ("不周神山", 1600), ("瑶池仙府", 1100),
        ]
    my_score = int(xm.get("score", 0) or 0)
    entries: list[tuple[str, int, bool]] = [(disp_name, my_score, True)]
    for nm, sc in peers:
        if nm != disp_name:
            entries.append((nm, sc, False))
    entries.sort(key=lambda x: (-x[1], not x[2]))
    rank_list: list[str] = []
    my_rank_str = f"1_{disp_name}_{my_score}"
    for pos, (nm, sc, is_me) in enumerate(entries[:10], start=1):
        row_s = f"{pos}_{nm}_{sc}"
        rank_list.append(row_s)
        if is_me:
            my_rank_str = row_s
    return [("SEND", 31843, proto_schema.encode_by_id(31843, {"type": req_type, "rank_list": rank_list, "my_rank": my_rank_str}))]


def _handle_11844_xianmai_buy_cont(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    pre_state = player_state.load_player_with_resets(sess.uid, persist=False)
    pre_xm = pre_state.get("xianmai") if isinstance(pre_state.get("xianmai"), dict) else {}
    pre_buys = max(0, _safe_int(pre_xm.get("buy_times"), 0))
    pre_count = max(0, _safe_int(pre_xm.get("count"), 3 if "count" not in pre_xm else 0))
    pre_curr = pre_state.get("currencies") if isinstance(pre_state.get("currencies"), dict) else {}
    pre_diamonds = max(0, _safe_int(pre_curr.get("200000003"), 0))
    if pre_buys >= 10 or pre_diamonds < 50:
        return [
            ("SEND", 31844, proto_schema.encode_by_id(31844, {"count": pre_count, "buy_times": pre_buys})),
        ]
    bought = [False]

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        xm = st.get("xianmai")
        if not isinstance(xm, dict):
            xm = {"builds": {}, "gain_ts": 0, "score": 0, "signed": 0, "records": [], "Tower_floor": 1, "tower_buffs": []}
            st["xianmai"] = xm
        cur_buys = max(0, _safe_int(xm.get("buy_times"), 0))
        if cur_buys >= 10:
            return
        _sanitize_sync_containers(st)
        if player_state.modify_currency(st, 200000003, -50):
            cur_cnt = max(0, _safe_int(xm.get("count"), 3 if "count" not in xm else 0))
            xm["count"] = cur_cnt + 1
            xm["buy_times"] = cur_buys + 1
            bought[0] = True

    new_state = player_state.mutate_player(sess.uid, _mutate)
    xm = new_state.get("xianmai") if isinstance(new_state.get("xianmai"), dict) else {}
    out_cnt = max(0, _safe_int(xm.get("count"), 3 if "count" not in xm else 0))
    out_buys = max(0, _safe_int(xm.get("buy_times"), 0))
    pkts: list[tuple[str, int, bytes]] = [
        ("SEND", 31844, proto_schema.encode_by_id(31844, {"count": out_cnt, "buy_times": out_buys})),
    ]
    if bought[0]:
        pkts.append(("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})))
    return pkts


def _handle_11845_xianmai_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11845, body) if body else {}
    tid = int(req.get("team_id", 1) or 1)
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    xm_pre = state.get("xianmai") or {}
    if int(xm_pre.get("count", 3)) <= 0:
        return [
            (
                "PUSH",
                31842,
                proto_schema.encode_by_id(
                    31842,
                    {
                        "message": "1_2",
                        "team_list": _build_xianmai_team_list(state),
                        "timer": 3600,
                        "count": 0,
                        "buy_times": int(xm_pre.get("buy_times", 0)),
                        "score": int(xm_pre.get("score", 0)),
                        "items": int(xm_pre.get("items", 0)),
                    },
                ),
            )
        ]
    rival_meta = next((r for r in _XIANMAI_RIVAL_TEAMS if r[0] == tid), None)
    enemy_cids = list(rival_meta[4]) if rival_meta else [12010212, 12020212, 12020812]
    enemy_scale = float(rival_meta[3]) if rival_meta else 0.85
    rival_label = f"{rival_meta[2]}·{rival_meta[1]}" if rival_meta else f"仙脉第{tid}队"
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=enemy_cids,
        fight_type=430,
        battle_id=430000845 + (tid % 100),
        rname=rival_label,
        enemy_scale=enemy_scale,
        write_json=False,
    )
    won = int(fight_dict.get("result", 1)) == 1
    awards: list[tuple[int, int]] = []
    fought = [False]

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards
        player_state.ensure_welfare_period_resets(st)
        xm = st.setdefault("xianmai", {"builds": {}, "gain_ts": 0, "score": 0, "signed": 0, "records": [], "Tower_floor": 1, "tower_buffs": []})
        cur_cnt = int(xm.get("count", 3))
        if cur_cnt <= 0:
            return
        fought[0] = True
        battle_engine.record_battle_video(st, fight_dict)
        xm["count"] = cur_cnt - 1
        score_delta = 100 if won else 30
        xm["score"] = int(xm.get("score", 0)) + score_delta
        if won:
            defeated = [int(x) for x in (xm.get("defeated_teams") or []) if str(x).isdigit()]
            if tid not in defeated:
                defeated.append(tid)
                xm["defeated_teams"] = defeated
        if won and int(xm.get("items", 6) or 0) < 6:
            xm["items"] = min(6, int(xm.get("items", 6) or 0) + 1)
        recs = xm.get("records")
        if not isinstance(recs, list):
            recs = []
            xm["records"] = recs
        recs.append({"record_id": len(recs) + 1, "state": 1 if won else 0, "count": score_delta, "name": rival_label, "time": str(int(time.time()))})
        del recs[:-30]
        g = st.setdefault("guild", {})
        _append_guild_log(g, "xianmai_fight", f"仙脉争霸挑战{rival_label}{'获胜' if won else '惜败'}")
        xm_awards = [[200000002, 35000], [200000007, 250], [201000002, 25], [201000004, 15]] if won else [[200000002, 15000], [200000007, 100]]
        awards = _grant_awards(st, xm_awards)

    new_state = player_state.mutate_player(sess.uid, _mutate)
    xm = new_state.get("xianmai") or {}
    if not fought[0]:
        return [
            (
                "PUSH",
                31842,
                proto_schema.encode_by_id(
                    31842,
                    {
                        "message": "1_2",
                        "team_list": _build_xianmai_team_list(new_state),
                        "timer": 3600,
                        "count": int(xm.get("count", 0)),
                        "buy_times": int(xm.get("buy_times", 0)),
                        "score": int(xm.get("score", 0)),
                        "items": int(xm.get("items", 0)),
                    },
                ),
            )
        ]
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        (
            "PUSH",
            31842,
            proto_schema.encode_by_id(
                31842,
                {
                    "message": "1_2",
                    "team_list": _build_xianmai_team_list(new_state),
                    "timer": 3600,
                    "count": int(xm.get("count", 2)),
                    "buy_times": int(xm.get("buy_times", 0)),
                    "score": int(xm.get("score", 100)),
                    "items": int(xm.get("items", 0)),
                },
            ),
        ),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    return packets


def _handle_11846_xianmai_signup(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11846, body) if body else {}
    req_type = int(req.get("type", 1))

    def _mutate(st: dict[str, Any]) -> None:
        xm = st.setdefault("xianmai", {"builds": {}, "gain_ts": 0, "score": 0, "signed": 0, "records": [], "Tower_floor": 1, "tower_buffs": []})
        if not int(xm.get("signed", 0) or 0):
            xm["signed"] = 1
            _append_guild_log(st.setdefault("guild", {}), "xianmai_signup", "已报名参加宗族仙脉争霸")

    new_state = player_state.mutate_player(sess.uid, _mutate)
    xm = new_state.get("xianmai") or {}
    return [
        ("SEND", 31846, proto_schema.encode_by_id(31846, {"type": req_type, "success": 1})),
        (
            "PUSH",
            31841,
            proto_schema.encode_by_id(
                31841,
                {
                    "message": "1_2",
                    "is_open": 1,
                    "time": 86400,
                    "score": int(xm.get("score", 0)),
                    "items": int(xm.get("items", 0)),
                    "sign_up": int(xm.get("signed", 1)),
                },
            ),
        ),
    ]


def _handle_11847_xianmai_record(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11847, body) if body else {}
    req_type = int(req.get("type", 1))
    state = player_state.load_player(sess.uid)
    recs = list((state.get("xianmai") or {}).get("records") or [])
    if not recs:
        recs = [{"record_id": 1, "state": 1, "count": 100, "name": "昆仑仙宗·斥候营", "time": str(int(time.time()) - 600)}]
    return [("SEND", 31847, proto_schema.encode_by_id(31847, {"type": req_type, "info": recs}))]


def _handle_11848_xianmai_flop(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11848, body) if body else {}
    req_type = _safe_int(req.get("type"), 1)
    seat = _safe_int(req.get("seat"), 1)
    awards: list[tuple[int, int]] = []

    flop_pool = [
        [200000003, 120],
        [203000002, 1],
        [205000500, 10],
        [201000002, 30],
        [202000002, 2],
        [200000007, 300],
    ]

    def _xm_items(xm_dict: Any) -> int:
        if not isinstance(xm_dict, dict):
            return 6
        if "items" not in xm_dict:
            return 6
        return max(0, _safe_int(xm_dict.get("items"), 0))

    def _build_board_info(xm_dict: Any) -> str:
        board = xm_dict.get("flop_board") if isinstance(xm_dict, dict) and isinstance(xm_dict.get("flop_board"), dict) else {}
        segs: list[str] = []
        for s_idx in range(1, 7):
            entry = board.get(str(s_idx))
            if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                e0 = _safe_int(entry[0], 0)
                e1 = max(0, _safe_int(entry[1], 0))
                if e0 > 0:
                    segs.append(f"{s_idx}#{e0}#{e1}")
                    continue
            segs.append(f"{s_idx}#0#0")
        return "_".join(segs)

    if req_type == 1:
        # Pure read-only query of 6-tile board with in-memory daily reset preview (0 disk writes)
        state = player_state.load_player_with_resets(sess.uid, persist=False)
        xm_ro = state.get("xianmai") if isinstance(state.get("xianmai"), dict) else {}
        return [("SEND", 31848, proto_schema.encode_by_id(31848, {"type": req_type, "info": _build_board_info(xm_ro), "items": _xm_items(xm_ro)}))]

    # Pre-check eligibility before mutate_player so rejected/duplicate flops perform 0 disk writes
    pre_state = player_state.load_player_with_resets(sess.uid, persist=False)
    pre_xm = pre_state.get("xianmai") if isinstance(pre_state.get("xianmai"), dict) else {}
    pre_board = pre_xm.get("flop_board") if isinstance(pre_xm.get("flop_board"), dict) else {}
    pre_flopped = pre_xm.get("flopped_seats") if isinstance(pre_xm.get("flopped_seats"), list) else []
    pre_items = _xm_items(pre_xm)
    pre_ref = max(0, _safe_int(pre_xm.get("flop_refresh_today"), 0))
    can_mutate = False
    if req_type == 3 and pre_ref < 3:
        can_mutate = True
    elif req_type == 2 and 1 <= seat <= 6 and str(seat) not in pre_board and f"2_{seat}" not in pre_flopped and pre_items > 0:
        can_mutate = True
    if not can_mutate:
        return [("SEND", 31848, proto_schema.encode_by_id(31848, {"type": req_type, "info": _build_board_info(pre_xm), "items": pre_items}))]

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards
        player_state.ensure_welfare_period_resets(st)
        xm = st.get("xianmai")
        if not isinstance(xm, dict):
            xm = {"builds": {}, "gain_ts": 0, "score": 0, "signed": 0, "records": [], "Tower_floor": 1, "tower_buffs": []}
            st["xianmai"] = xm
        if "items" not in xm:
            xm["items"] = 6
        else:
            xm["items"] = max(0, _safe_int(xm.get("items"), 0))
        board = xm.get("flop_board")
        if not isinstance(board, dict):
            board = {}
            xm["flop_board"] = board
        flopped = xm.get("flopped_seats")
        if not isinstance(flopped, list):
            flopped = []
            xm["flopped_seats"] = flopped

        if req_type == 3:
            # Refresh board (clear revealed tiles for a fresh round, cap 3/day)
            refreshes = max(0, _safe_int(xm.get("flop_refresh_today"), 0))
            if refreshes < 3:
                xm["flop_board"] = {}
                xm["flopped_seats"] = []
                xm["flop_refresh_today"] = refreshes + 1
            return
        if req_type == 2:
            if seat < 1 or seat > 6:
                return
            seat_k = str(seat)
            seat_key = f"2_{seat}"
            if seat_k in board or seat_key in flopped:
                return
            cur_items = _xm_items(xm)
            if cur_items <= 0:
                return
            round_offset = max(0, _safe_int(xm.get("flop_refresh_today"), 0))
            drawn_item = flop_pool[(seat - 1 + round_offset) % len(flop_pool)]
            board[seat_k] = [int(drawn_item[0]), int(drawn_item[1])]
            flopped.append(seat_key)
            xm["items"] = cur_items - 1
            _sanitize_sync_containers(st)
            awards = _grant_awards(st, [drawn_item, [200000002, 20000]])
            g = st.get("guild")
            if isinstance(g, dict) and _safe_int(g.get("id"), 0) > 0:
                _append_guild_log(g, "xianmai_flop", f"仙脉探索翻牌获得宝物({drawn_item[0]}x{drawn_item[1]})")

    new_state = player_state.mutate_player(sess.uid, _mutate)
    xm_after = new_state.get("xianmai") if isinstance(new_state.get("xianmai"), dict) else {}
    items_cnt = _xm_items(xm_after)
    board_str = _build_board_info(xm_after)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31848, proto_schema.encode_by_id(31848, {"type": req_type, "info": board_str, "items": items_cnt})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    return packets


def _handle_11849_weimian_boss_tower(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11849, body) if body else {}
    _ = int(req.get("type", 1))
    state = player_state.load_player(sess.uid)
    xm = state.get("xianmai") or {}
    guild = state.get("guild") or {}
    floor = max(1, min(20, int(xm.get("Tower_floor", 1) or 1)))
    killed = {str(x) for x in (xm.get("tower_killed") or [])}
    gname = str(guild.get("name") or (state.get("role") or {}).get("role_name") or "山海仙宗").replace("#", "").replace("_", "")
    # GuildCache.onTowerChapTerData parses "chapter#chapter_num#name#time#isPass":
    # time == -1 unlocks the chapter (time > -1 locks with "世界阶段未达到"); isPass == 1 marks unlocked/passed.
    segs: list[str] = []
    for ch in range(1, floor + 1):
        boss_killed_cnt = sum(1 for b_idx in range(1, 6) if f"{ch}_{b_idx}" in killed)
        first_guild = gname if (boss_killed_cnt > 0 or ch < floor) else "暂无"
        segs.append(f"{ch}#{boss_killed_cnt}#{first_guild}#-1#1")
    if floor < 20:
        next_ch = floor + 1
        segs.append(f"{next_ch}#0#暂无#-1#0")
    infos_str = "_".join(segs)
    return [("SEND", 31849, proto_schema.encode_by_id(31849, {"infos": infos_str}))]


def _handle_11850_weimian_boss(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11850, body) if body else {}
    cid = max(1, min(20, int(req.get("id", 1) or 1)))
    state = player_state.load_player(sess.uid)
    xm = state.get("xianmai") or {}
    killed = set(str(x) for x in (xm.get("tower_killed") or []))
    role_name = str((state.get("role") or {}).get("role_name", "本地道君")).replace("#", "").replace("_", "")
    parts = []
    for idx in range(1, 6):
        k = f"{cid}_{idx}"
        is_k = k in killed
        hp = 0 if is_k else 100
        kname = role_name if is_k else "暂无"
        st_code = 2 if is_k else 1
        parts.append(f"{idx}#{hp}#{kname}#{st_code}#0")
    return [("SEND", 31850, proto_schema.encode_by_id(31850, {"infos": "_".join(parts)}))]


def _calc_weimian_tower_buff_pct(xm: dict[str, Any], step_pct: int, max_pct: int) -> int:
    buffs = xm.get("tower_buffs") or []
    total = 0
    for b in buffs:
        if isinstance(b, dict) and b.get("pct") is not None:
            total += max(1, int(b.get("pct", step_pct) or step_pct))
        else:
            total += step_pct
    return min(max_pct, total)


def _handle_11851_weimian_bossinfo(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11851, body) if body else {}
    chap = int(req.get("chapter", 1) or 1)
    boss = int(req.get("boss", 1) or 1)
    state = player_state.load_player(sess.uid)
    player_state.ensure_welfare_period_resets(state)
    xm = state.get("xianmai") if isinstance(state.get("xianmai"), dict) else {}
    step_pct, max_pct, _, _, _, _ = _guild_boss_buff_params()
    bnum = _calc_weimian_tower_buff_pct(xm, step_pct, max_pct)
    return [
        (
            "SEND",
            31851,
            proto_schema.encode_by_id(
                31851,
                {
                    "fubenid": f"{chap}_{boss}",
                    "buynum": int(xm.get("tower_buy", 0)),
                    "freenum": int(xm.get("tower_free", 2)),
                    "ischallge": 1,
                    "bufftimer": 3600 if bnum > 0 else 0,
                    "buffnum": bnum,
                    "bosshp": str(xm.get("tower_bosshp", 100)),
                    "oldhurt": str(xm.get("tower_hurt", 0)),
                    "limit_count": int(xm.get("tower_free", 2)),
                    "playerlove": [str(x) for x in (xm.get("tower_liked") or (state.get("guild") or {}).get("boss_liked") or [])],
                    "hasnum": "1",
                    "final_name": str((state.get("role") or {}).get("role_name", "本地道君")),
                    "ranks": [
                        {
                            "rank": 1,
                            "cid": str((state.get("role") or {}).get("head", 60001312)),
                            "playerid": str((state.get("role") or {}).get("player_id", "100001")),
                            "name": str((state.get("role") or {}).get("role_name", "本地道君")),
                            "level": int((state.get("role") or {}).get("level", 60)),
                            "hurt": str(max(10000, int(xm.get("tower_hurt", 0) or 10000))),
                            "lovenum": int(xm.get("tower_love", 0)),
                        }
                    ],
                },
            ),
        )
    ]


def _handle_11852_weimian_tower_buff(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11852, body) if body else {}
    raw_btype = req.get("type", 1)
    btype = int(raw_btype) if raw_btype is not None else 1
    step_pct, max_pct, buy_cid, buy_amt, _, _ = _guild_boss_buff_params()
    suc = 0

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal suc
        if btype < 1 or btype > 10:
            return
        xm = st.setdefault("xianmai", {"builds": {}, "gain_ts": 0, "score": 0, "signed": 0, "records": [], "Tower_floor": 1, "tower_buffs": []})
        cur_pct = _calc_weimian_tower_buff_pct(xm, step_pct, max_pct)
        if cur_pct >= max_pct:
            return
        if not player_state.modify_currency(st, buy_cid, -buy_amt):
            return
        buffs = list(xm.get("tower_buffs") or [])
        buffs.append({"type": btype, "pct": step_pct, "attrs": {"1001": 500, "1002": 50}})
        xm["tower_buffs"] = buffs
        player_state.recompute_all_powers(st)
        suc = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    xm = new_state.get("xianmai") or {}
    bnum = _calc_weimian_tower_buff_pct(xm, step_pct, max_pct)
    pkts: list[tuple[str, int, bytes]] = [
        ("SEND", 31852, proto_schema.encode_by_id(31852, {"buffnum": bnum, "bufftimer": 3600 if bnum > 0 else 0})),
    ]
    if suc:
        pkts.extend(
            [
                ("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": new_state.get("partners", [])})),
                ("PUSH", 50005, handlers.encode_team_packet(new_state, team_id=1)),
                ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})),
            ]
        )
    return pkts


def _weimian_tower_buy_costs() -> list[list[int]]:
    gc = config_loader.get_table("guildConfig") or {}
    costs = (((gc.get("active") or {}).get("boss") or {}).get("buy_cost") or [])
    valid = [list(c) for c in costs if isinstance(c, (list, tuple)) and len(c) >= 2]
    return valid or [[200000003, 20], [200000003, 30], [200000003, 40], [200000003, 60]]


def _parse_weimian_tower_fubenid(raw: Any) -> tuple[int, int] | None:
    s = str(raw or "").strip()
    if not s:
        return None
    parts = s.split("_")
    if len(parts) == 1:
        if not parts[0].isdigit():
            return None
        ch, boss = int(parts[0]), 1
    elif len(parts) == 2:
        if not (parts[0].isdigit() and parts[1].isdigit()):
            return None
        ch, boss = int(parts[0]), int(parts[1])
    else:
        return None
    if ch < 1 or ch > 20 or boss < 1 or boss > 5:
        return None
    return ch, boss


def _handle_11853_weimian_tower_buy(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    suc = 0
    buy_costs = _weimian_tower_buy_costs()

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal suc
        player_state.ensure_welfare_period_resets(st)
        xm = st.setdefault("xianmai", {"builds": {}, "gain_ts": 0, "score": 0, "signed": 0, "records": [], "Tower_floor": 1, "tower_buffs": []})
        cur_buy = max(0, int(xm.get("tower_buy", 0) or 0))
        if cur_buy >= len(buy_costs):
            return
        cost_cid = int(buy_costs[cur_buy][0])
        cost_amt = max(1, int(buy_costs[cur_buy][1]))
        if player_state.modify_currency(st, cost_cid, -cost_amt):
            xm["tower_free"] = int(xm.get("tower_free", 2)) + 1
            xm["tower_buy"] = cur_buy + 1
            suc = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    xm = new_state.get("xianmai") or {}
    pkts: list[tuple[str, int, bytes]] = [
        ("SEND", 31853, proto_schema.encode_by_id(31853, {"suc": suc, "freenum": int(xm.get("tower_free", 2)), "buynum": int(xm.get("tower_buy", 0))}))
    ]
    if suc:
        pkts.append(("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})))
    return pkts


def _handle_11854_tower_challge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11854, body) if body else {}
    req_type = int(req.get("type", 1))
    parsed_fb = _parse_weimian_tower_fubenid(req.get("fubenid", ""))
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    xm_pre = state.get("xianmai") or {}
    cur_free_pre = int(xm_pre.get("tower_free", 2))
    cur_floor_pre = max(1, min(20, int(xm_pre.get("Tower_floor", 1) or 1)))
    if cur_free_pre <= 0 or parsed_fb is None or parsed_fb[0] > cur_floor_pre:
        return [
            (
                "SEND",
                31854,
                proto_schema.encode_by_id(
                    31854,
                    {
                        "bosshp": int(xm_pre.get("tower_bosshp", 100)),
                        "freenum": max(0, cur_free_pre),
                        "type": req_type,
                        "limit_count": 0,
                    },
                ),
            )
        ]
    req_chapter, req_boss = parsed_fb
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=[12020212, 12030812, 12040712],
        fight_type=456,
        battle_id=456000000 + req_chapter * 100 + req_boss,
        rname=f"位面妖塔第{req_chapter}层",
        enemy_scale=0.85,
        write_json=False,
    )
    won = int(fight_dict.get("result", 1)) == 1
    awards: list[tuple[int, int]] = []
    fought = [False]

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards
        player_state.ensure_welfare_period_resets(st)
        xm = st.setdefault("xianmai", {"builds": {}, "gain_ts": 0, "score": 0, "signed": 0, "records": [], "Tower_floor": 1, "tower_buffs": []})
        cur_free = int(xm.get("tower_free", 2))
        cur_floor = max(1, min(20, int(xm.get("Tower_floor", 1) or 1)))
        if cur_free <= 0 or req_chapter > cur_floor:
            return
        fought[0] = True
        battle_engine.record_battle_video(st, fight_dict)
        xm["tower_free"] = cur_free - 1
        xm["tower_hurt"] = int(xm.get("tower_hurt", 0)) + 50000
        if won:
            if req_chapter == cur_floor and cur_floor < 20:
                xm["Tower_floor"] = cur_floor + 1
            xm["tower_bosshp"] = 0
            player_state.recompute_all_powers(st)
            t_cfg = config_loader.get_table("climbtowerConfig")
            t_row = t_cfg.get(str(10000 + req_chapter)) if isinstance(t_cfg, dict) else None
            t_awards: list[list[int]] = []
            if isinstance(t_row, dict) and t_row.get("award"):
                t_awards = [list(a) for a in t_row["award"] if isinstance(a, (list, tuple)) and len(a) >= 2]
            t_awards.extend([[200000003, 120 + req_chapter * 20], [200000007, 200 + req_chapter * 30], [201000002, 15 + req_chapter * 3]])
            if req_chapter % 5 == 0:
                t_awards.append([203000002, 1])
            awards = _grant_awards(st, t_awards)
        else:
            xm["tower_bosshp"] = 50
            awards = _grant_awards(st, [[200000002, 20000], [200000007, 80]])

    new_state = player_state.mutate_player(sess.uid, _mutate)
    xm = new_state.get("xianmai") or {}
    if not fought[0]:
        return [
            (
                "SEND",
                31854,
                proto_schema.encode_by_id(
                    31854,
                    {
                        "bosshp": int(xm.get("tower_bosshp", 100)),
                        "freenum": 0,
                        "type": req_type,
                        "limit_count": 0,
                    },
                ),
            )
        ]
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        (
            "SEND",
            31854,
            proto_schema.encode_by_id(
                31854,
                {
                    "bosshp": int(xm.get("tower_bosshp", 0)),
                    "freenum": int(xm.get("tower_free", 1)),
                    "type": req_type,
                    "limit_count": int(xm.get("tower_free", 1)),
                },
            ),
        ),
        ("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": new_state.get("partners", [])})),
        ("PUSH", 50005, handlers.encode_team_packet(new_state, team_id=1)),
        ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    return packets


def _handle_11855_family_redbag_packet(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11855, body) if body else {}
    red_id = str(req.get("red_id", "1")).strip() or "1"
    awards: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards
        player_state.ensure_welfare_period_resets(st)
        g = st.get("guild")
        if not isinstance(g, dict):
            g = {}
            st["guild"] = g
        claimed_pkts = g.get("redbag_packets_claimed")
        if not isinstance(claimed_pkts, list):
            claimed_pkts = []
            g["redbag_packets_claimed"] = claimed_pkts
        if red_id in claimed_pkts:
            return
        claimed_pkts.append(red_id)
        pool = _ensure_guild_redbags(st)
        role = st.get("role") or {}
        rb_id = f"rb_pkt_{red_id}_{len(pool) + 1}"
        pool.append(
            {
                "redbagid": rb_id,
                "redconfigid": "1",
                "redplayer": str(role.get("role_name", "本地道君")),
                "playerid": str(role.get("player_id", "100001")),
                "cid": str(role.get("head", 60001312)),
                "hasnum": 10,
                "claimed_uids": [],
                "redplayers": [],
            }
        )
        if len(pool) > 30:
            del pool[:-30]
        awards = _grant_awards(st, [[200000003, 200]])

    new_state = player_state.mutate_player(sess.uid, _mutate)
    my_uid = str((new_state.get("role") or {}).get("player_id", "100001"))
    pool = _ensure_guild_redbags(new_state)
    redbags = [
        {
            "redbagid": str(rb.get("redbagid", "")),
            "redconfigid": str(rb.get("redconfigid", "1")),
            "redplayer": str(rb.get("redplayer", "本地道君")),
            "isget": 1 if my_uid in (rb.get("claimed_uids") or []) else 0,
            "num": int(rb.get("hasnum", 0)),
        }
        for rb in pool
    ]
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 31826, proto_schema.encode_by_id(31826, {"redbags": redbags, "isnum": len(redbags)})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    return packets


# ---------- 120xx: Friends ----------

def _to_friend_info(entry: Any, sent_uids: set[str], is_friend: int = 1) -> dict[str, Any]:
    if not isinstance(entry, dict):
        entry = {}
    uid = str(entry.get("uid", "") or "")
    head = _safe_int(entry.get("head"), 60001312)
    frame = _safe_int(entry.get("head_frame"), 60100001)
    return {
        "uid": uid,
        "name": str(entry.get("name", "道友") or "道友"),
        "icon": f"{head}_{frame}",
        "power": max(0, _safe_int(entry.get("power"), 50000)),
        "state": 1 if (is_friend and uid in sent_uids) else 0,
        "heart_state": 0 if uid in sent_uids else 1,
        "online_time": max(0, _safe_int(entry.get("offline_secs"), 0)),
        "level": max(1, _safe_int(entry.get("level"), 60)),
        "iscustomer": 0,
        "kf_id": 0,
        "force": 1,
        "vip": 3,
    }


def _recommend_npcs_from_robots(
    exclude_uids: set[str],
    keyword: str = "",
    limit: int = 8,
    offset: int = 0,
) -> list[dict[str, Any]]:
    robots = config_loader.get_table("robotConfig")
    if not isinstance(robots, dict):
        return []
    out: list[dict[str, Any]] = []
    kw = keyword.strip()
    keys = sorted((k for k in robots.keys() if _is_ascii_digits(str(k))), key=int)
    step = 1 if kw else max(1, len(keys) // 40)
    sampled = keys[::step]
    if sampled and offset > 0 and not kw:
        shift = offset % len(sampled)
        sampled = sampled[shift:] + sampled[:shift]
    for rk in sampled:
        uid = f"npc_{900000 + int(rk)}"
        if uid in exclude_uids:
            continue
        rrow = robots.get(rk)
        if not isinstance(rrow, dict):
            continue
        rname = str(rrow.get("name", f"道友{rk}") or f"道友{rk}")
        if kw and kw not in rname and kw not in uid:
            continue
        out.append(
            {
                "uid": uid,
                "name": rname,
                "level": max(1, _safe_int(rrow.get("lv"), 30)),
                "power": max(0, _safe_int(rrow.get("capability"), 50000)),
                "head": _safe_int(rrow.get("res_id"), 60200101),
                "head_frame": 60100001,
            }
        )
        if len(out) >= limit:
            break
    return out


_FRIEND_REC_ROTATION: dict[str, int] = {}


def _ensure_friends_daily_reset(state: dict[str, Any]) -> bool:
    """Reset daily friend heart send/receive lists on calendar rollover (dirty-save safe)."""
    today = datetime.date.today().strftime("%Y-%m-%d")
    friends = state.get("friends")
    if not isinstance(friends, dict):
        friends = {}
        state["friends"] = friends
    prev_day = str(friends.get("daily_reset_day") or "")
    if prev_day == today:
        return False
    friends["daily_reset_day"] = today
    if not prev_day:
        return False
    friends["sent_uids"] = []
    friends["recv_uids"] = []
    return True


def _build_res_friend_info(state: dict[str, Any], req_type: int) -> dict[str, Any]:
    friends = state.get("friends") if isinstance(state.get("friends"), dict) else {}
    raw_flist = friends.get("list")
    flist = [f for f in raw_flist if isinstance(f, dict)] if isinstance(raw_flist, list) else []
    raw_sent = friends.get("sent_uids")
    sent_uids = {str(x) for x in raw_sent} if isinstance(raw_sent, (list, set, tuple)) else set()
    raw_recv = friends.get("recv_uids")
    recv_uids = {str(x) for x in raw_recv} if isinstance(raw_recv, (list, set, tuple)) else set()
    raw_reqs = friends.get("requests")
    req_list = [f for f in raw_reqs if isinstance(f, dict)] if isinstance(raw_reqs, list) else []
    raw_bl = friends.get("blacklist")
    bl_list = [f for f in raw_bl if isinstance(f, dict)] if isinstance(raw_bl, list) else []

    existing_uids = {str(f.get("uid", "")) for f in flist}
    blacklist_uids = {str(f.get("uid", "")) for f in bl_list}

    if req_type == 1:
        infos = [_to_friend_info(f, sent_uids, is_friend=1) for f in flist]
    elif req_type == 2:
        # Unclaimed heart gifts from friends (use recv_uids so heart_state=1 even after sending)
        infos = [
            _to_friend_info(f, recv_uids, is_friend=1)
            for f in flist
            if str(f.get("uid", "")) not in recv_uids
        ]
    elif req_type == 3:
        infos = [_to_friend_info(f, sent_uids, is_friend=0) for f in req_list]
    elif req_type == 4:
        infos = [_to_friend_info(f, sent_uids, is_friend=0) for f in bl_list]
    elif req_type == 7:
        role = state.get("role") if isinstance(state.get("role"), dict) else {}
        my_pid = str(role.get("player_id", "100001") or "100001")
        rot_key = str(state.get("uid") or my_pid)
        rot_off = _FRIEND_REC_ROTATION.get(rot_key, 0)
        _FRIEND_REC_ROTATION[rot_key] = (rot_off + 1) % 40
        infos = [
            _to_friend_info(n, set(), is_friend=0)
            for n in _recommend_npcs_from_robots(existing_uids | blacklist_uids | {my_pid}, offset=rot_off)
        ]
    else:
        infos = []
    return {"type": req_type, "infos": infos, "gift": len(recv_uids)}


def _handle_12001_friend_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(12001, body) if body else {}
    req_type = _safe_int(req.get("type"), 1)
    awards: list[tuple[int, int]] = []

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal awards
        _ensure_friends_daily_reset(state)
        if req_type not in (5, 6):
            return
        friends = state.get("friends")
        if not isinstance(friends, dict):
            friends = {}
            state["friends"] = friends
        raw_flist = friends.get("list")
        flist = [f for f in raw_flist if isinstance(f, dict)] if isinstance(raw_flist, list) else []
        raw_sent = friends.get("sent_uids")
        sent = [str(x) for x in raw_sent] if isinstance(raw_sent, (list, set, tuple)) else []
        friends["sent_uids"] = sent
        raw_recv = friends.get("recv_uids")
        recv = [str(x) for x in raw_recv] if isinstance(raw_recv, (list, set, tuple)) else []
        friends["recv_uids"] = recv
        gained = 0
        for f in flist:
            uid = str(f.get("uid", "") or "")
            if not uid:
                continue
            if req_type == 5 and uid not in sent:
                sent.append(uid)
                gained += 20
            elif req_type == 6 and uid not in recv:
                recv.append(uid)
                gained += 20
        if gained > 0:
            _sanitize_sync_containers(state)
            awards = _grant_awards(state, [[200000005, gained]])

    if req_type in (5, 6):
        state = player_state.mutate_player(sess.uid, _mutate)
    else:
        state = player_state.load_player(sess.uid)
        _ensure_friends_daily_reset(state)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
    packets.append(("SEND", 32001, proto_schema.encode_by_id(32001, _build_res_friend_info(state, req_type))))
    if req_type in (5, 6):
        packets.append(_push_reddot_packet(state))
    return packets


def _handle_12002_friend_operation(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(12002, body) if body else {}
    raw_uid = str(req.get("uid", "") or "").strip()
    op_type = _safe_int(req.get("type"), 3)
    target_uids = [u for u in re.findall(r"npc_\d+|[^_,]+", raw_uid) if u]

    if not target_uids and op_type in (1, 2, 3, 4, 5, 6, 7, 8):
        return [
            ("SEND", 32002, proto_schema.encode_by_id(32002, {"uid": raw_uid, "success": 0, "type": op_type})),
        ]

    awards: list[tuple[int, int]] = []
    fight_dict: dict[str, Any] | None = None
    suc = 1
    mutated = [False]

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal awards, fight_dict, suc
        reset_changed = _ensure_friends_daily_reset(state)
        role = state.get("role") if isinstance(state.get("role"), dict) else {}
        my_pid = str(role.get("player_id", "100001"))
        friends = state.get("friends")
        if not isinstance(friends, dict):
            friends = {}
            state["friends"] = friends
        flist = friends.get("list")
        if not isinstance(flist, list):
            flist = []
            friends["list"] = flist
        sent = friends.get("sent_uids")
        if not isinstance(sent, list):
            sent = []
            friends["sent_uids"] = sent
        recv = friends.get("recv_uids")
        if not isinstance(recv, list):
            recv = []
            friends["recv_uids"] = recv
        blist = friends.get("blacklist")
        if not isinstance(blist, list):
            blist = []
            friends["blacklist"] = blist
        existing_map = {str(f.get("uid", "")): f for f in flist if isinstance(f, dict) and f.get("uid")}

        if op_type == 1:  # delete friend
            new_flist = [f for f in flist if isinstance(f, dict) and str(f.get("uid", "")) not in target_uids]
            if len(new_flist) != len(flist) or reset_changed:
                friends["list"] = new_flist
                mutated[0] = True
            else:
                suc = 0
        elif op_type in (2, 4):  # add / claim heart (if already friend on op_type=4)
            if op_type == 4 and target_uids and all(u in existing_map for u in target_uids):
                gained = 0
                for u in target_uids:
                    if u not in recv:
                        recv.append(u)
                        gained += 20
                if gained > 0:
                    awards = _grant_awards(state, [[200000005, gained]])
                    mutated[0] = True
                else:
                    suc = 0
                    if reset_changed:
                        mutated[0] = True
                return
            existing = set(existing_map.keys())
            robots = config_loader.get_table("robotConfig")
            added_any = False
            for u in target_uids:
                if u == my_pid or u in existing or len(flist) >= 50:
                    continue
                if u.startswith("npc_"):
                    num = u[4:]
                    if _is_ascii_digits(num) and int(num) >= 900000:
                        rk = str(int(num) - 900000)
                        rrow = robots.get(rk) if isinstance(robots, dict) and isinstance(robots.get(rk), dict) else {}
                        flist.append({
                            "uid": u,
                            "name": str(rrow.get("name", f"道友{rk}")),
                            "level": _safe_int(rrow.get("lv"), 40),
                            "power": _safe_int(rrow.get("capability"), 80000),
                            "head": _safe_int(rrow.get("res_id"), 60200101),
                            "head_frame": 60100001,
                        })
                        existing.add(u)
                        added_any = True
                else:
                    flist.append({
                        "uid": u,
                        "name": f"道友_{u}",
                        "level": 50,
                        "power": 120000,
                        "head": 60001312,
                        "head_frame": 60100001,
                    })
                    existing.add(u)
                    added_any = True
            raw_reqs = friends.get("requests")
            reqs = [r for r in raw_reqs if isinstance(r, dict)] if isinstance(raw_reqs, list) else []
            rem_reqs = [r for r in reqs if str(r.get("uid", "")) not in target_uids]
            if added_any:
                friends["blacklist"] = [b for b in blist if isinstance(b, dict) and str(b.get("uid", "")) not in target_uids]
                friends["requests"] = rem_reqs
                mutated[0] = True
            elif len(rem_reqs) != len(reqs) or reset_changed:
                friends["requests"] = rem_reqs
                mutated[0] = True
            else:
                suc = 0
        elif op_type == 3:  # send/claim friendship points (STRICTLY existing friends only)
            gained = 0
            for u in target_uids:
                if u not in existing_map:
                    continue
                if u not in sent:
                    sent.append(u)
                    gained += 20
                if u not in recv:
                    recv.append(u)
                    gained += 20
            if gained > 0:
                awards = _grant_awards(state, [[200000005, gained]])
                mutated[0] = True
            else:
                suc = 0
                if reset_changed:
                    mutated[0] = True
        elif op_type == 5:  # accept or clear request
            raw_reqs = friends.get("requests")
            reqs = [r for r in raw_reqs if isinstance(r, dict)] if isinstance(raw_reqs, list) else []
            existing = set(existing_map.keys())
            accepted_any = False
            for r in reqs:
                ru = str(r.get("uid", ""))
                if ru in target_uids and ru != my_pid and ru not in existing and len(flist) < 50:
                    flist.append(dict(r))
                    existing.add(ru)
                    accepted_any = True
            rem_reqs = [r for r in reqs if str(r.get("uid", "")) not in target_uids]
            friends["blacklist"] = [b for b in blist if isinstance(b, dict) and str(b.get("uid", "")) not in target_uids]
            friends["requests"] = rem_reqs
            if accepted_any or len(rem_reqs) != len(reqs) or reset_changed:
                mutated[0] = True
        elif op_type == 6:  # refuse friend request
            raw_reqs = friends.get("requests")
            reqs = [r for r in raw_reqs if isinstance(r, dict)] if isinstance(raw_reqs, list) else []
            rem_reqs = [r for r in reqs if str(r.get("uid", "")) not in target_uids]
            if len(rem_reqs) != len(reqs) or reset_changed:
                friends["requests"] = rem_reqs
                mutated[0] = True
        elif op_type == 7:  # add to blacklist (cannot blacklist self; capped at 50)
            b_existing = {str(b.get("uid", "")) for b in blist if isinstance(b, dict)}
            blocked_any = False
            for u in target_uids:
                if u == my_pid:
                    suc = 0
                    continue
                if u in b_existing or len(blist) >= 50:
                    continue
                src = existing_map.get(u) or {
                    "uid": u,
                    "name": f"道友_{u}",
                    "level": 50,
                    "power": 100000,
                    "head": 60001312,
                    "head_frame": 60100001,
                }
                blist.append(dict(src))
                b_existing.add(u)
                blocked_any = True
            if blocked_any:
                suc = 1
                friends["list"] = [f for f in flist if isinstance(f, dict) and str(f.get("uid", "")) not in target_uids]
                raw_reqs = friends.get("requests")
                reqs = [r for r in raw_reqs if isinstance(r, dict)] if isinstance(raw_reqs, list) else []
                friends["requests"] = [r for r in reqs if str(r.get("uid", "")) not in target_uids]
                mutated[0] = True
            elif reset_changed:
                mutated[0] = True
        elif op_type == 8:  # remove from blacklist
            new_bl = [b for b in blist if isinstance(b, dict) and str(b.get("uid", "")) not in target_uids]
            if len(new_bl) != len(blist) or reset_changed:
                friends["blacklist"] = new_bl
                mutated[0] = True
        elif op_type == 9:  # friendly sparring
            target_uid = target_uids[0] if target_uids else ""
            target_f = existing_map.get(target_uid)
            f_name = str(target_f.get("name", "好友切磋")) if isinstance(target_f, dict) else "好友切磋"
            my_combat = max(1000, _get_player_combat(state))
            f_power = _safe_int(target_f.get("power"), 0) if isinstance(target_f, dict) else 0
            scale = max(0.55, min(1.2, (f_power / my_combat) if f_power > 0 else 0.8))
            spar_pool = [
                [12010212, 12020212, 12020812],
                [12010812, 12021512, 12050410],
                [12010212, 12010812, 12020212],
            ]
            seed_i = sum(ord(ch) for ch in target_uid) % len(spar_pool) if target_uid else 0
            fight_dict = battle_engine.solve_generic_battle(
                state,
                enemy_cids=spar_pool[seed_i],
                fight_type=433,
                battle_id=433990001 + (seed_i * 17),
                rname=f_name,
                awards=[],
                enemy_scale=scale,
                write_json=False,
            )
            battle_engine.record_battle_video(state, fight_dict)
            mutated[0] = True

    with player_state._STATE_LOCK:
        new_state = player_state.load_player(sess.uid)
        _mutate(new_state)
        if mutated[0]:
            player_state.save_player(sess.uid, new_state)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    packets.append(("SEND", 32002, proto_schema.encode_by_id(32002, {"uid": raw_uid, "success": suc, "type": op_type})))
    packets.append(("PUSH", 32001, proto_schema.encode_by_id(32001, _build_res_friend_info(new_state, 1))))
    if op_type in (7, 8):
        packets.append(("PUSH", 32001, proto_schema.encode_by_id(32001, _build_res_friend_info(new_state, 4))))
    if fight_dict is not None:
        packets.append(("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)))
    packets.append(_push_reddot_packet(new_state))
    return packets


def _handle_12003_friend_find(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(12003, body) if body else {}
    word = str(req.get("word", "")).strip()
    state = player_state.load_player(sess.uid)
    friends = state.get("friends") if isinstance(state.get("friends"), dict) else {}
    my_pid = str((state.get("role") or {}).get("player_id", "100001"))
    existing = {str(f.get("uid", "")) for f in (friends.get("list") or []) if isinstance(f, dict)}
    blocked = {str(b.get("uid", "")) for b in (friends.get("blacklist") or []) if isinstance(b, dict)}
    npcs = _recommend_npcs_from_robots(existing | blocked | {my_pid}, keyword=word, limit=10)
    infos = [_to_friend_info(n, set(), is_friend=0) for n in npcs]
    return [("SEND", 32003, proto_schema.encode_by_id(32003, {"infos": infos}))]


def _handle_12004_friend_batch_operation(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(12004, body) if body else {}
    op_type = _safe_int(req.get("type"), 1)
    acted: list[str] = []
    awards: list[tuple[int, int]] = []
    mutated = [False]

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal acted, awards
        reset_changed = _ensure_friends_daily_reset(state)
        friends = state.get("friends")
        if not isinstance(friends, dict):
            friends = {}
            state["friends"] = friends
        raw_flist = friends.get("list")
        flist = [f for f in raw_flist if isinstance(f, dict)] if isinstance(raw_flist, list) else []
        friends["list"] = flist
        raw_sent = friends.get("sent_uids")
        sent = [str(x) for x in raw_sent] if isinstance(raw_sent, list) else []
        friends["sent_uids"] = sent
        raw_recv = friends.get("recv_uids")
        recv = [str(x) for x in raw_recv] if isinstance(raw_recv, list) else []
        friends["recv_uids"] = recv
        if op_type == 10:  # batch accept requests (capped at 50)
            existing = {str(f.get("uid", "")) for f in flist}
            raw_reqs = friends.get("requests")
            reqs = [r for r in raw_reqs if isinstance(r, dict)] if isinstance(raw_reqs, list) else []
            for r in reqs:
                ru = str(r.get("uid", ""))
                if ru and ru not in existing and len(flist) < 50:
                    flist.append(dict(r))
                    existing.add(ru)
                    acted.append(ru)
            if reqs or reset_changed or acted:
                friends["requests"] = []
                mutated[0] = True
            return
        if op_type == 11:  # batch refuse requests
            raw_reqs = friends.get("requests")
            reqs = [r for r in raw_reqs if isinstance(r, dict)] if isinstance(raw_reqs, list) else []
            for r in reqs:
                ru = str(r.get("uid", ""))
                if ru:
                    acted.append(ru)
            if reqs or reset_changed:
                friends["requests"] = []
                mutated[0] = True
            return
        gained = 0
        for f in flist:
            uid = str(f.get("uid", ""))
            if not uid:
                continue
            if uid not in sent:
                sent.append(uid)
                gained += 20
                acted.append(uid)
            if uid not in recv:
                recv.append(uid)
                gained += 20
                if uid not in acted:
                    acted.append(uid)
        if gained > 0:
            awards = _grant_awards(state, [[200000005, gained]])
            mutated[0] = True
        elif reset_changed:
            mutated[0] = True

    with player_state._STATE_LOCK:
        new_state = player_state.load_player(sess.uid)
        _mutate(new_state)
        if mutated[0]:
            player_state.save_player(sess.uid, new_state)
    packets: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            32004,
            proto_schema.encode_by_id(
                32004,
                {"type": op_type, "uid_Arr": "_".join(acted), "success": 1},
            ),
        ),
        ("PUSH", 32001, proto_schema.encode_by_id(32001, _build_res_friend_info(new_state, 1))),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    packets.append(_push_reddot_packet(new_state))
    return packets


# ---------- 113xx: Chat ----------

def _entry_to_chat_info(
    entry: dict[str, Any],
    channel_type: int = 1,
    to_player_id: str = "",
    live_role: dict[str, Any] | None = None,
) -> dict[str, Any]:
    pid_s = str(entry.get("player_id", "100001"))
    is_me = isinstance(live_role, dict) and pid_s == str(live_role.get("player_id", "100001"))
    raw_head = str(entry.get("head", 60001312) or 60001312)
    parts = raw_head.split("_") if "_" in raw_head else []
    if is_me:
        head_val = str(live_role.get("head", 60001312) or 60001312)
        frame_val = str(live_role.get("head_frame", 60100001) or 60100001)
        lv_val = str(live_role.get("level", 60) or 60)
        say_val = str(live_role.get("say_frame", 60400001) or 60400001)
        disp_name = str(live_role.get("role_name", entry.get("name", "本地道君")) or "本地道君")
        disp_vip = _safe_int(live_role.get("vip_level"), _safe_int(entry.get("vip"), 3))
    else:
        head_val = parts[0] if len(parts) >= 1 and parts[0] else str(entry.get("head", 60001312) or 60001312)
        frame_val = parts[1] if len(parts) >= 2 and parts[1] else str(entry.get("head_frame", 60100001) or 60100001)
        lv_val = parts[2] if len(parts) >= 3 and parts[2] else str(entry.get("level", 60) or 60)
        say_val = parts[4] if len(parts) >= 5 and parts[4] else str(entry.get("say_frame", 60400001) or 60400001)
        disp_name = str(entry.get("name", "本地道君"))
        disp_vip = _safe_int(entry.get("vip"), 3)
    head_str = f"{head_val}_{frame_val}_{lv_val}_0_{say_val}"
    return {
        "player_id": pid_s,
        "name": disp_name,
        "vip": disp_vip,
        "time": _safe_int(entry.get("time"), int(time.time())),
        "content": str(entry.get("content", "")),
        "server_id": _safe_int(entry.get("server_id"), 1),
        "server_name": "山海1服",
        "to_player_id": str(entry.get("to_player_id", to_player_id)),
        "to_role_name": str(entry.get("to_role_name", "")),
        "type": _safe_int(entry.get("type"), channel_type),
        "gender": _safe_int(entry.get("gender"), 1),
        "head": head_str,
        "show_vip": 1,
    }


def _handle_11301_chat_history(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11301, body) if body else {}
    msg_type = _safe_int(req.get("msg"), 1)
    state = player_state.load_player(sess.uid)
    role = state.get("role") if isinstance(state.get("role"), dict) else {}
    chat = state.get("chat") if isinstance(state.get("chat"), dict) else {}
    chats: list[dict[str, Any]] = []
    if msg_type in (1, 2, 3, 5, 6):
        if msg_type == 2:
            raw_list = chat.get("guild", chat.get("world", []))
        elif msg_type == 6:
            raw_list = chat.get("cross", chat.get("world", []))
        else:
            raw_list = chat.get("world")
        if isinstance(raw_list, list):
            for item in raw_list:
                if isinstance(item, dict):
                    chats.append(_entry_to_chat_info(item, channel_type=msg_type, live_role=role))
    elif msg_type in (4, 7):
        priv = chat.get("private") if isinstance(chat.get("private"), dict) else {}
        for peer_id, msgs in priv.items():
            if not isinstance(msgs, list):
                continue
            for item in msgs:
                if isinstance(item, dict):
                    chats.append(_entry_to_chat_info(item, channel_type=msg_type, to_player_id=peer_id, live_role=role))
    return [("SEND", 31301, proto_schema.encode_by_id(31301, {"chats": chats, "msg": msg_type}))]


def _handle_11302_add_private(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11302, body) if body else {}
    pid = str(req.get("player_id", "") or "").strip()

    if pid:
        def _mutate(st: dict[str, Any]) -> bool:
            chat = st.get("chat")
            if not isinstance(chat, dict):
                chat = {"world": [], "private": {}}
                st["chat"] = chat
            peers = chat.get("private_peers")
            if not isinstance(peers, list):
                peers = []
                chat["private_peers"] = peers
            if pid in peers:
                if len(peers) > 50:
                    chat["private_peers"] = peers[-50:]
                    return True
                return False
            peers.append(pid)
            if len(peers) > 50:
                chat["private_peers"] = peers[-50:]
            return True

        with player_state._STATE_LOCK:
            state = player_state.load_player(sess.uid)
            if _mutate(state):
                player_state.save_player(sess.uid, state)
    else:
        state = player_state.load_player(sess.uid)

    friends = state.get("friends") if isinstance(state.get("friends"), dict) else {}
    flist = friends.get("list") if isinstance(friends.get("list"), list) else []
    target = next((f for f in flist if isinstance(f, dict) and str(f.get("uid", "")) == pid), None)
    name = str(target.get("name", f"道友_{pid}")) if target else f"道友_{pid}"
    head = _safe_int(target.get("head"), 60001312) if target else 60001312
    frame = _safe_int(target.get("head_frame"), 60100001) if target else 60100001
    return [
        (
            "SEND",
            31302,
            proto_schema.encode_by_id(
                31302,
                {"player_id": pid, "name": name, "online": 1, "gender": 1, "head": f"{head}_{frame}"},
            ),
        )
    ]


_NPC_PRIVATE_REPLIES: tuple[str, ...] = (
    "道友近来修为精进不少，改日一同探秘山海！",
    "收到传音，祝道友今日异兽孵化金光连连！",
    "哈哈哈，正欲邀道友切磋一番，随时奉陪！",
    "同在洪荒历练，互相照应是应当的！",
)


def _handle_11303_chat_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11303, body) if body else {}
    ch_type = _safe_int(req.get("type"), 1)
    content = str(req.get("content", "") or "")
    to_pid = str(req.get("to_player_id", "") or "").strip()
    if not content.strip():
        return []
    content = content[:512]
    now = int(time.time())
    built_entry: dict[str, Any] = {}
    reply_entry: dict[str, Any] | None = None

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal built_entry, reply_entry
        role = state.get("role") if isinstance(state.get("role"), dict) else {}
        my_pid = str(role.get("player_id", "100001"))
        chat = state.get("chat")
        if not isinstance(chat, dict):
            chat = {"world": [], "private": {}}
            state["chat"] = chat
        to_name = ""
        target_info: dict[str, Any] | None = None
        if to_pid:
            friends = state.get("friends") if isinstance(state.get("friends"), dict) else {}
            flist = friends.get("list") if isinstance(friends.get("list"), list) else []
            for src_list in (flist, _build_guild_members_list(state)):
                found = next((x for x in src_list if isinstance(x, dict) and str(x.get("uid", x.get("playerid", ""))) == to_pid), None)
                if found:
                    target_info = found
                    to_name = str(found.get("name", ""))
                    break
            if not to_name:
                to_name = f"道友_{to_pid}"
        built_entry = {
            "id": int(now),
            "player_id": my_pid,
            "name": str(role.get("role_name", "本地道君") or "本地道君"),
            "vip": _safe_int(role.get("vip_level"), 3),
            "level": _safe_int(role.get("level"), 60),
            "head": _safe_int(role.get("head"), 60001312),
            "head_frame": _safe_int(role.get("head_frame"), 60100001),
            "say_frame": _safe_int(role.get("say_frame"), 60400001) or 60400001,
            "gender": _safe_int(role.get("sex"), 1),
            "content": content,
            "type": ch_type,
            "to_player_id": to_pid,
            "to_role_name": to_name,
            "time": now,
        }
        if ch_type in (4, 7) and to_pid:
            priv = chat.get("private")
            if not isinstance(priv, dict):
                priv = {}
                chat["private"] = priv
            bucket = priv.get(to_pid)
            if not isinstance(bucket, list):
                bucket = []
                priv[to_pid] = bucket
            bucket.append(built_entry)
            if to_pid != my_pid and content.strip():
                reply_idx = (len(bucket) + sum(ord(ch) for ch in content[:8])) % len(_NPC_PRIVATE_REPLIES)
                t_head = _safe_int(target_info.get("head", target_info.get("cid")), 60001312) or 60001312 if isinstance(target_info, dict) else 60001312
                t_frame = _safe_int(target_info.get("head_frame"), 60100001) or 60100001 if isinstance(target_info, dict) else 60100001
                t_lv = _safe_int(target_info.get("level"), 58) or 58 if isinstance(target_info, dict) else 58
                reply_entry = {
                    "id": int(now + 1),
                    "player_id": to_pid,
                    "name": to_name,
                    "vip": 3,
                    "level": t_lv,
                    "head": t_head,
                    "head_frame": t_frame,
                    "say_frame": 60400001,
                    "gender": 1,
                    "content": _NPC_PRIVATE_REPLIES[reply_idx],
                    "type": ch_type,
                    "to_player_id": my_pid,
                    "to_role_name": str(role.get("role_name", "本地道君") or "本地道君"),
                    "time": now + 1,
                }
                bucket.append(reply_entry)
            if len(bucket) > 50:
                priv[to_pid] = bucket[-50:]
            while len(priv) > 50:
                victim = next((k for k in priv if k != to_pid), None)
                if victim is None:
                    break
                del priv[victim]
        elif ch_type == 2:
            glist = chat.get("guild")
            if not isinstance(glist, list):
                glist = []
                chat["guild"] = glist
            glist.append(built_entry)
            if len(glist) > 50:
                chat["guild"] = glist[-50:]
        elif ch_type == 6:
            clist = chat.get("cross")
            if not isinstance(clist, list):
                clist = []
                chat["cross"] = clist
            clist.append(built_entry)
            if len(clist) > 50:
                chat["cross"] = clist[-50:]
        else:
            wlist = chat.get("world")
            if not isinstance(wlist, list):
                wlist = []
                chat["world"] = wlist
            wlist.append(built_entry)
            if len(wlist) > 50:
                chat["world"] = wlist[-50:]

    player_state.mutate_player(sess.uid, _mutate)
    chat_info = _entry_to_chat_info(built_entry, channel_type=ch_type, to_player_id=to_pid)
    pkts: list[tuple[str, int, bytes]] = [
        ("PUSH", 50008, proto_schema.encode_by_id(50008, {"type": ch_type, "infos": chat_info})),
    ]
    if reply_entry is not None:
        r_info = _entry_to_chat_info(reply_entry, channel_type=ch_type, to_player_id=reply_entry["to_player_id"])
        pkts.append(("PUSH", 50008, proto_schema.encode_by_id(50008, {"type": ch_type, "infos": r_info})))
    return pkts


def _handle_11304_chat_show(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11304, body) if body else {}
    ch_type = _safe_int(req.get("type"), 1) or 1
    show_type = _safe_int(req.get("show_type"), 1) or 1
    raw_parms = str(req.get("parms", "") or "").replace("\r", " ").replace("\n", " ").replace("\x00", "").strip()
    # Cap parms length to prevent oversized garbage bloating chat history in save file
    parms = raw_parms[:256]
    now = int(time.time())
    built_entry: dict[str, Any] = {}

    def _resolve_show_label() -> str:
        if _is_ascii_digits(parms):
            pc = config_loader.get_table("partnerConfig") or {}
            if parms in pc and isinstance(pc[parms], dict) and pc[parms].get("name"):
                return f"[异兽:{pc[parms]['name']}]"
            prop = config_loader.get_table("propConfig") or {}
            if parms in prop and isinstance(prop[parms], dict) and prop[parms].get("name"):
                return f"[道具:{prop[parms]['name']}]"
        return f"[展示:{show_type}] {parms}" if parms else f"[展示:{show_type}]"

    display_text = _resolve_show_label()

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal built_entry
        role = st.get("role") if isinstance(st.get("role"), dict) else {}
        chat = st.get("chat")
        if not isinstance(chat, dict):
            chat = {"world": [], "private": {}}
            st["chat"] = chat
        built_entry = {
            "id": now,
            "player_id": str(role.get("player_id", "100001")),
            "name": str(role.get("role_name", "本地道君") or "本地道君"),
            "vip": _safe_int(role.get("vip_level"), 3),
            "level": _safe_int(role.get("level"), 60) or 1,
            "head": _safe_int(role.get("head"), 60001312) or 60001312,
            "head_frame": _safe_int(role.get("head_frame"), 60100001) or 60100001,
            "say_frame": _safe_int(role.get("say_frame"), 60400001) or 60400001,
            "gender": _safe_int(role.get("sex"), 1) or 1,
            "content": display_text,
            "time": now,
            "type": ch_type,
        }
        bucket_key = "guild" if ch_type == 2 else ("cross" if ch_type == 6 else "world")
        lst = chat.get(bucket_key)
        if not isinstance(lst, list):
            lst = []
            chat[bucket_key] = lst
        lst.append(built_entry)
        if len(lst) > 50:
            chat[bucket_key] = lst[-50:]

    player_state.mutate_player(sess.uid, _mutate)
    chat_info = _entry_to_chat_info(built_entry, channel_type=ch_type)
    return [
        ("PUSH", 50008, proto_schema.encode_by_id(50008, {"type": ch_type, "infos": chat_info})),
        ("SEND", 31303, proto_schema.encode_by_id(31303, {"type": 1})),
    ]


def _handle_11305_chatstar_data(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11305, body) if body else {}
    t = _safe_int(req.get("type_num"), 1)
    state = player_state.load_player(sess.uid)
    chat = state.get("chat") if isinstance(state.get("chat"), dict) else {}
    raw_stars = chat.get("stars")
    stars = list(raw_stars) if isinstance(raw_stars, list) else []
    return [("SEND", 31305, proto_schema.encode_by_id(31305, {"type_num": t, "datas": [str(x) for x in stars]}))]


def _handle_11306_chatgood_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11306, body) if body else {}
    t = _safe_int(req.get("type_num"), 1)
    tag = f"star_{t}"

    def _mutate(st: dict[str, Any]) -> bool:
        chat = st.get("chat")
        if not isinstance(chat, dict):
            chat = {"world": [], "private": {}}
            st["chat"] = chat
        stars = chat.get("stars")
        if not isinstance(stars, list):
            stars = []
            chat["stars"] = stars
        if tag in stars:
            if len(stars) > 50:
                chat["stars"] = stars[-50:]
                return True
            return False
        stars.append(tag)
        if len(stars) > 50:
            chat["stars"] = stars[-50:]
        return True

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        if _mutate(state):
            player_state.save_player(sess.uid, state)
    return [("SEND", 31306, proto_schema.encode_by_id(31306, {"suc": 1, "type_num": t}))]


def _handle_11307_chattack_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11307, body) if body else {}
    tnum = _safe_int(req.get("type_num"), 1)
    state = player_state.load_player(sess.uid)
    names: list[str] = []
    if tnum == 2:
        guild = state.get("guild") if isinstance(state.get("guild"), dict) else {}
        raw_m = guild.get("members")
        members = raw_m if isinstance(raw_m, list) else []
        names = [str(m.get("name", "")) for m in members[:5] if isinstance(m, dict) and m.get("name")]
    if not names:
        friends = state.get("friends") if isinstance(state.get("friends"), dict) else {}
        raw_f = friends.get("list")
        flist = raw_f if isinstance(raw_f, list) else []
        names = [str(f.get("name", "")) for f in flist[:5] if isinstance(f, dict) and f.get("name")]
    if not names:
        names = ["青丘狐仙"]
    return [("SEND", 31307, proto_schema.encode_by_id(31307, {"names": names}))]


def _get_unified_redbag_pool(state: dict[str, Any]) -> list[dict[str, Any]]:
    """Unify chat.redbags and guild.redbag_pool into one canonical list so 11310/11311/11312 stay consistent."""
    pool = _ensure_guild_redbags(state)
    chat = state.get("chat")
    if isinstance(chat, dict) and isinstance(chat.get("redbags"), list) and chat["redbags"]:
        seen = {str(rb.get("redbagid", "")) for rb in pool if isinstance(rb, dict)}
        for extra in chat["redbags"]:
            if isinstance(extra, dict):
                eid = str(extra.get("redbagid", ""))
                if eid and eid not in seen:
                    pool.append(extra)
                    seen.add(eid)
        chat["redbags"] = pool
    return pool


def _chat_redbag_has_unclaimed(state: dict[str, Any]) -> bool:
    my_uid = str((state.get("role") or {}).get("player_id", "100001"))
    pool = _get_unified_redbag_pool(state)
    return any(my_uid not in (rb.get("claimed_uids") or []) and int(rb.get("hasnum", 0)) > 0 for rb in pool if isinstance(rb, dict))


def _chat_redbag_bonus_id(rb: dict[str, Any]) -> str:
    raw = str(rb.get("redconfigid", "1") or "1").strip()
    return raw if raw in {"1", "2"} else "1"


def _handle_11310_chat_redbag(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11310, body) if body else {}
    req_type = int(req.get("type", 1))
    state = _load_guild_with_reset(sess.uid)
    my_uid = str((state.get("role") or {}).get("player_id", "100001"))
    pool = _get_unified_redbag_pool(state)
    items: list[dict[str, str]] = []
    for rb in pool:
        if not isinstance(rb, dict):
            continue
        hasnum = int(rb.get("hasnum", 0) or 0)
        if my_uid in (rb.get("claimed_uids") or []) or hasnum <= 0:
            continue
        bonus_id = _chat_redbag_bonus_id(rb)
        sender_pid = str(rb.get("playerid", "90000000002") or "90000000002").replace("_", "")
        sender_name = str(rb.get("redplayer", "青丘狐仙") or "青丘狐仙").replace("_", "")
        # ChatRedbagItem parses value = "<bonusId>_<senderPid>_<senderName>_<leftNum>_<leftTime>"
        items.append({
            "key": str(rb.get("redbagid", "rb_preset_1")),
            "value": f"{bonus_id}_{sender_pid}_{sender_name}_{hasnum}_3600",
        })
    return [("SEND", 31310, proto_schema.encode_by_id(31310, {"num": len(items), "redbag": items, "type": req_type}))]


def _handle_11311_chat_redbag_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11311, body) if body else {}
    rb_id = str(req.get("id", "") or "").strip()
    is_look = int(req.get("is_look", 0) or 0)
    awards: list[tuple[int, int]] = []
    gained = 0
    suc = 0
    send_info_str = ""
    detail_infos: list[dict[str, str]] = []

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards, gained, suc, send_info_str, detail_infos
        _ensure_guild_daily_reset(st)
        pool = _get_unified_redbag_pool(st)
        role = st.get("role") or {}
        my_uid = str(role.get("player_id", "100001"))
        # Strictly require exact rb_id match; never silently fall back to pool[0]
        target = next((rb for rb in pool if isinstance(rb, dict) and str(rb.get("redbagid", "")) == rb_id), None)
        if target is None:
            return
        bonus_id = _chat_redbag_bonus_id(target)
        sender_pid = str(target.get("playerid", "90000000002") or "90000000002").replace("_", "")
        sender_head = str(target.get("cid", 60001312) or 60001312).replace("_", "")
        sender_frame = str(target.get("head_frame", 60100001) or 60100001).replace("_", "")
        sender_name = str(target.get("redplayer", "青丘狐仙") or "青丘狐仙").replace("_", "")
        # ChatRedbagDetailView parses send_info = "<bonusId>_<senderPid>_<head>_<headFrame>_<name>"
        send_info_str = f"{bonus_id}_{sender_pid}_{sender_head}_{sender_frame}_{sender_name}"
        claimed = target.setdefault("claimed_uids", [])
        detail_records = target.setdefault("chat_claim_records", [])
        if is_look:
            suc = 1
        elif my_uid not in claimed and int(target.get("hasnum", 0)) > 0:
            claimed.append(my_uid)
            target["hasnum"] = max(0, int(target.get("hasnum", 1)) - 1)
            diamond_amt = 20 if bonus_id == "1" else 35
            gained = diamond_amt
            my_head = str(role.get("head", 60001312) or 60001312).replace("_", "")
            my_frame = str(role.get("head_frame", 60100001) or 60100001).replace("_", "")
            my_name = str(role.get("role_name", "本地道君") or "本地道君").replace("_", "")
            detail_records.append({
                "key": my_uid,
                "value": f"{my_head}_{my_frame}_{my_name}_{diamond_amt}",
                "amt": diamond_amt,
            })
            awards = _grant_awards(st, [[200000002, 20000], [200000003, diamond_amt], [201000002, 15]])
            _append_guild_log(st.setdefault("guild", {}), "chat_redbag", f"领取{sender_name}的聊天红包")
            suc = 1
        if suc == 1:
            detail_infos = [{"key": str(r["key"]), "value": str(r["value"])} for r in detail_records if isinstance(r, dict)]
            if is_look:
                gained = sum(int(r.get("amt", 0) or 0) for r in detail_records if isinstance(r, dict))

    new_state = player_state.mutate_player(sess.uid, _mutate)
    pkts: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31311,
            proto_schema.encode_by_id(
                31311,
                {
                    "id": rb_id,
                    "infos": detail_infos,
                    "money": gained,
                    "send_info": send_info_str,
                    "success": suc,
                },
            ),
        ),
        ("PUSH", 31312, proto_schema.encode_by_id(31312, {"red_dot": 1 if _chat_redbag_has_unclaimed(new_state) else 0})),
        _push_reddot_packet(new_state),
    ]
    if awards:
        pkts.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    return pkts


def _handle_11312_chat_redbag_red(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_guild_with_reset(sess.uid)
    return [("SEND", 31312, proto_schema.encode_by_id(31312, {"red_dot": 1 if _chat_redbag_has_unclaimed(state) else 0}))]


def _handle_11313_prv_chat_del(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11313, body) if body else {}
    pid = str(req.get("playid", "") or "").strip()
    if not pid:
        return []

    def _mutate(state: dict[str, Any]) -> bool:
        chat = state.get("chat") if isinstance(state.get("chat"), dict) else {}
        priv = chat.get("private")
        if isinstance(priv, dict) and pid in priv:
            priv.pop(pid, None)
            return True
        return False

    with player_state._STATE_LOCK:
        state = player_state.load_player(sess.uid)
        if _mutate(state):
            player_state.save_player(sess.uid, state)
    return []


def _handle_11522_bind_yqs_qq(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11522, body) if body else {}
    qq = str(req.get("qq", "") or "").strip()
    suc = 1 if (qq and qq.isascii() and qq.isdigit() and 5 <= len(qq) <= 16) else 0

    def _mutate(state: dict[str, Any]) -> None:
        if not suc:
            return
        settings = state.setdefault("settings", {})
        settings["yqs_qq"] = qq
        state.setdefault("role", {})["yqs_qq"] = qq

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 31522, proto_schema.encode_by_id(31522, {"suc": suc}))]


def _handle_11314_chat_share(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11314, body) if body else {}
    stype = _safe_int(req.get("type"), 1)
    pid = str(req.get("player_id", "") or "")
    ts = _safe_int(req.get("time"), 0) or int(time.time())
    cid = _safe_int(req.get("cid"), 0)

    def _mutate(st: dict[str, Any]) -> None:
        chat = st.get("chat")
        if not isinstance(chat, dict):
            chat = {"world": [], "private": {}}
            st["chat"] = chat
        shares = chat.get("shares")
        if not isinstance(shares, list):
            shares = []
            chat["shares"] = shares
        shares.append({"type": stype, "player_id": pid, "time": ts, "cid": cid})
        if len(shares) > 20:
            del shares[:-20]

    player_state.mutate_player(sess.uid, _mutate)
    return [
        (
            "SEND",
            31314,
            proto_schema.encode_by_id(
                31314,
                {
                    "type": stype,
                    "player_id": pid,
                    "time": ts,
                    "state": 1,
                    "cid": cid,
                },
            ),
        )
    ]


_DEFAULT_ITEM_GIFT_UIDS: tuple[str, ...] = ("1",)


def _build_item_gift_info_payload(state: dict[str, Any]) -> dict[str, Any]:
    """Build 31316 payload strictly matching ChatCache.updateGift / getGiftList (read-only)."""
    chat = state.get("chat") or {}
    today = datetime.date.today().strftime("%Y-%m-%d")
    if str(chat.get("item_gifts_date", "") or "") == today:
        claimed_uids = {str(x) for x in (chat.get("item_gifts_claimed") or [])}
    else:
        claimed_uids = set()

    raw_gifts = list(chat.get("item_gifts") or [])
    gifts: list[dict[str, str]] = []
    for g in raw_gifts:
        if isinstance(g, dict) and "key" in g and "value" in g:
            gk = str(g["key"])
            if gk not in claimed_uids:
                gifts.append({"key": gk, "value": str(g["value"])})

    if not raw_gifts:
        expire_ts = int(time.time()) + 86400
        for gid in _DEFAULT_ITEM_GIFT_UIDS:
            if gid not in claimed_uids:
                # ChatCache.updateGift parses gift_list[].value as "<head>_<player_id>_<name>_<rem_num>_<expire_ts>"
                gifts.append({"key": gid, "value": f"60001312_90000000001_太初圣君_3_{expire_ts}"})

    rem_daily = max(0, len(_DEFAULT_ITEM_GIFT_UIDS) - len(claimed_uids))
    if not gifts:
        rem_daily = 0
    return {"num": rem_daily, "gift_list": gifts}


def _handle_11316_item_gift_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 31316, proto_schema.encode_by_id(31316, _build_item_gift_info_payload(state)))]


def _handle_11317_item_gift_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11317, body) if body else {}
    gtype = int(req.get("type", 0) if "type" in req else 0)
    gift_uid = str(req.get("cid", "") or "").strip()

    # Client HaoLiGiftView contract:
    #   type == 1: preview / query gift detail (READ-ONLY, never grants awards!)
    #   type == 2: claim single gift identified by cid (gift uid)
    #   type == 3: claim all unclaimed gifts in pool
    #   pool_id MUST always map to itemType55Config.config["1"] & "1_label" (pool_id = 1)
    if gtype not in (1, 2, 3):
        return [
            (
                "SEND",
                31317,
                proto_schema.encode_by_id(
                    31317,
                    {"type": gtype, "player_list": [], "pool_id": 1, "state": 0},
                ),
            )
        ]

    today = datetime.date.today().strftime("%Y-%m-%d")

    def _valid_pool_uids(st: dict[str, Any]) -> list[str]:
        raw_g = (st.get("chat") or {}).get("item_gifts") or []
        custom = [str(g["key"]) for g in raw_g if isinstance(g, dict) and g.get("key")]
        return custom if custom else list(_DEFAULT_ITEM_GIFT_UIDS)

    def _my_claim_row(st: dict[str, Any]) -> str:
        role = st.get("role") or {}
        my_uid = str(role.get("player_id", "10000000001")).replace("_", "")
        my_head = str(role.get("head", 60001312) or 60001312)
        my_name = str(role.get("role_name", "本地道君") or "本地道君").replace("_", "-")
        # HaoLiGiftView parses player_list[i].split("_"): "<slot_key>_<head>_<player_id>_<name>"
        return f"1_{my_head}_{my_uid}_{my_name}"

    if gtype == 1:
        # Pure read-only preview of gift_uid
        state = player_state.load_player(sess.uid)
        pool_uids = _valid_pool_uids(state)
        target_uid = gift_uid or (pool_uids[0] if pool_uids else "1")
        chat = state.get("chat") or {}
        claimed_set = {str(x) for x in (chat.get("item_gifts_claimed") or [])} if str(chat.get("item_gifts_date", "") or "") == today else set()
        if target_uid not in pool_uids:
            return [("SEND", 31317, proto_schema.encode_by_id(31317, {"type": 1, "player_list": [], "pool_id": 1, "state": 0}))]
        is_claimed = target_uid in claimed_set
        plist = [_my_claim_row(state)] if is_claimed else []
        return [
            (
                "SEND",
                31317,
                proto_schema.encode_by_id(
                    31317,
                    {"type": 1, "player_list": plist, "pool_id": 1, "state": 1 if is_claimed else 0},
                ),
            )
        ]

    # Claim path (type == 2 single, type == 3 claim all)
    awards: list[tuple[int, int]] = []
    claimed_now = False
    already_claimed = False
    valid_target = False

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards, claimed_now, already_claimed, valid_target
        pool_uids = _valid_pool_uids(st)
        chat = st.setdefault("chat", {})
        if str(chat.get("item_gifts_date", "") or "") != today:
            chat["item_gifts_date"] = today
            chat["item_gifts_claimed"] = []
        claimed_list = [str(x) for x in (chat.get("item_gifts_claimed") or [])]

        if gtype == 2:
            target_uid = gift_uid or (pool_uids[0] if pool_uids else "")
            if not target_uid or target_uid not in pool_uids:
                return
            valid_target = True
            targets = [target_uid]
        else:
            valid_target = bool(pool_uids)
            targets = list(pool_uids)

        unclaimed = [u for u in targets if u not in claimed_list]
        if not unclaimed:
            already_claimed = True
            return
        for u in unclaimed:
            claimed_list.append(u)
        chat["item_gifts_claimed"] = claimed_list
        n = len(unclaimed)
        awards = _grant_awards(st, [[200000003, 100 * n], [200000002, 20000 * n], [201000002, 20 * n]])
        claimed_now = True

    new_state = player_state.mutate_player(sess.uid, _mutate)
    is_done = valid_target and (claimed_now or already_claimed)
    plist = [_my_claim_row(new_state)] if is_done else []
    pkts: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31317,
            proto_schema.encode_by_id(
                31317,
                {
                    "type": gtype,
                    "player_list": plist,
                    "pool_id": 1,
                    "state": 1 if is_done else 0,
                },
            ),
        )
    ]
    if claimed_now:
        pkts.append(("PUSH", 31316, proto_schema.encode_by_id(31316, _build_item_gift_info_payload(new_state))))
    if awards:
        pkts.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    return pkts


# ---------- 115xx: Personal Center & Settings ----------

def _handle_11501_fight_time(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11501, body) if body else {}
    speed_raw = str(req.get("fight_time", "")).strip()
    if speed_raw and speed_raw.replace(".", "", 1).isdigit():
        def _mutate(state: dict[str, Any]) -> None:
            state.setdefault("settings", {})["fight_speed"] = int(float(speed_raw))
        player_state.mutate_player(sess.uid, _mutate)
    return []


def _handle_11522_bind_yqs_qq(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11522, body) if body else {}
    qq = str(req.get("qq", "") or "").strip()
    suc = 1 if (qq and qq.isascii() and qq.isdigit() and 5 <= len(qq) <= 16) else 0

    def _mutate(state: dict[str, Any]) -> None:
        if not suc:
            return
        settings = state.setdefault("settings", {})
        settings["yqs_qq"] = qq
        state.setdefault("role", {})["yqs_qq"] = qq

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 31522, proto_schema.encode_by_id(31522, {"suc": suc}))]


def _handle_11502_personal_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11502, body) if body else {}
    raw_uid = str(req.get("uid", "") or "").strip()
    target_uid = raw_uid[:64]
    raw_type_num = int(req.get("type_num", 0) or 0)
    if raw_type_num < 0 or raw_type_num > 10:
        return [("SEND", 31502, proto_schema.encode_by_id(31502, {"infos": [], "lineup": []}))]
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    my_uid = str(role.get("player_id", "100001"))
    head_cfg = config_loader.get_table("headConfig") or {}
    frame_cfg = config_loader.get_table("headFrameConfig") or {}
    title_cfg = config_loader.get_table("titleConfig") or {}

    def _safe_head(val: Any) -> str:
        s = str(val or "60001312").strip()
        if head_cfg and s not in head_cfg:
            return "60001312" if "60001312" in head_cfg else next(iter(head_cfg.keys()), "60001312")
        return s

    def _safe_frame(val: Any) -> str:
        s = str(val or "60100001").strip()
        if frame_cfg and s not in frame_cfg:
            return "60100001" if "60100001" in frame_cfg else next(iter(frame_cfg.keys()), "60100001")
        return s

    if not target_uid or target_uid == my_uid:
        safe_lv = max(1, min(300, int(role.get("level", 60) or 60)))
        safe_vip = max(0, min(20, int(role.get("vip_level", 3) or 0)))
        safe_sex = 2 if int(role.get("sex", 1) or 1) == 2 else 1
        safe_head = _safe_head(role.get("head", 60001312))
        safe_frame = _safe_frame(role.get("head_frame", 60100001))
        cur_title = str(role.get("title_id", 0) or 0)
        if cur_title != "0" and title_cfg and cur_title not in title_cfg:
            cur_title = "0"
        infos = [
            ("uid", my_uid),
            ("name", str(role.get("role_name", "本地道君"))),
            ("vip", str(safe_vip)),
            ("sex", str(safe_sex)),
            ("power", str(_get_player_combat(state))),
            ("family", str((state.get("guild") or {}).get("name", "")) or "无宗族"),
            ("is_friend", "0"),
            ("is_blacklist", "0"),
            ("level", str(safe_lv)),
            ("is_local", "1"),
            ("online", "1"),
            ("show_vip", "1"),
            ("icon", safe_head),
            ("head", safe_head),
            ("head_frame", safe_frame),
            ("server_id", str(role.get("server_id", 1))),
        ]
        if cur_title != "0":
            infos.append(("title", cur_title))
        lineup = [
            {
                "action": 0,
                "uid": str(p.get("uid", "")),
                "cid": str(p.get("cid", 12010212)),
                "level": int(p.get("level", 1)),
                "star": int(p.get("star", 0)),
                "is_team": int(p.get("is_team", 0)),
                "power": int(p.get("power", 0)),
                "carry": str(p.get("carry", "1020501")),
                "qual": int(p.get("qual", 12)),
            }
            for p in (state.get("partners") or [])
            if int(p.get("is_team", 0)) == 1
        ]
    else:
        friends = state.get("friends") or {}
        flist = friends.get("list") or []
        blist = friends.get("blacklist") or []
        is_friend = any(str(f.get("uid", "")) == target_uid for f in flist)
        is_black = any(str(b.get("uid", b) if isinstance(b, dict) else b) == target_uid for b in blist)
        npc = next((f for f in flist if str(f.get("uid", "")) == target_uid), None)
        if npc is None:
            g_members = _build_guild_members_list(state)
            g_hit = next((m for m in g_members if str(m.get("playerid", "")) == target_uid), None)
            if isinstance(g_hit, dict):
                npc = {
                    "name": g_hit.get("name"),
                    "level": g_hit.get("level", 60),
                    "power": g_hit.get("power", 400000),
                    "head": g_hit.get("cid", 60001312),
                    "head_frame": 60100001,
                }
        npc_head = _safe_head(npc.get("head", 60001312) if npc else 60001312)
        npc_frame = _safe_frame(npc.get("head_frame", 60100001) if npc else 60100001)
        npc_lv = max(1, min(300, int(npc.get("level", 60)) if npc else 60))
        npc_pow = max(50000, int(npc.get("power", 500000) or 500000) if npc else 500000)
        infos = [
            ("uid", target_uid),
            ("name", str(npc.get("name", f"道友_{target_uid}")) if npc else f"道友_{target_uid}"),
            ("vip", "3"),
            ("sex", "1"),
            ("power", str(npc_pow)),
            ("family", "山海仙宗"),
            ("is_friend", "1" if is_friend else "0"),
            ("is_blacklist", "1" if is_black else "0"),
            ("level", str(npc_lv)),
            ("is_local", "1"),
            ("online", "1"),
            ("show_vip", "1"),
            ("icon", npc_head),
            ("head", npc_head),
            ("head_frame", npc_frame),
            ("server_id", "1"),
        ]
        npc_cids = [12010212, 12010812, 12020212, 12021512, 12020812]
        per_pow = max(10000, npc_pow // 5)
        lineup = [
            {
                "action": 0,
                "uid": f"npc_p_{idx + 1}",
                "cid": str(ncid),
                "level": npc_lv,
                "star": 10,
                "is_team": 1,
                "power": per_pow,
                "carry": "1020501",
                "qual": 12,
            }
            for idx, ncid in enumerate(npc_cids)
        ]

    return [("SEND", 31502, proto_schema.encode_by_id(31502, {"infos": infos, "lineup": lineup}))]


def _handle_11503_video_show(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11503, body) if body else {}
    video_id = str(req.get("video_id", "")).strip()
    state = player_state.load_player(sess.uid)
    videos = state.get("battle_videos") or {}
    fight_dict = videos.get(video_id) if video_id and video_id in videos else None
    if fight_dict is None and videos:
        last_key = list(videos.keys())[-1]
        fight_dict = videos.get(last_key)
    if not isinstance(fight_dict, dict) or not fight_dict:
        fight_dict = battle_engine.solve_campaign_battle(state, fight_type=400, write_json=False)
    return [("PUSH", 50001, proto_schema.encode_by_id(50001, {**fight_dict, "is_video": 1}))]


def _handle_11504_personal_head(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11504, body) if body else {}
    req_type = int(req.get("type", 1))
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    cur_head = str(role.get("head", 60001312))
    cur_frame = str(role.get("head_frame", 60100001))
    cur_vis = str(role.get("model_icon") or 60200001)
    cur_title = str(role.get("title_id", 0) or 0)
    cur_say = str(role.get("say_frame", 60400001) or 60400001)
    mainlook_bgm_ids = ("60500001", "60500002", "60500003", "60500004", "60500005", "60500006")
    say_frame_ids = ("60400001", "60400002", "60400003", "60400004", "60400005", "60400006")
    settings = state.get("settings") or {}
    cur_bg = str(role.get("main_bg") or settings.get("common_3") or settings.get("main_bg") or "60500001")
    if cur_bg not in mainlook_bgm_ids:
        cur_bg = "60500001"

    head_list: list[dict[str, str]] = []
    if req_type == 0:
        head_list.append({"key": "count", "value": "0"})
    elif req_type == 1:
        head_cfg = config_loader.get_table("headConfig")
        for k in head_cfg.keys():
            st = "2" if str(k) == cur_head else "1"
            head_list.append({"key": str(k), "value": st})
        if cur_head not in head_cfg:
            head_list.insert(0, {"key": cur_head, "value": "2"})
    elif req_type == 2:
        frame_cfg = config_loader.get_table("headFrameConfig")
        star_lvs = settings.get("personal_stars_lv") or {}
        for k in frame_cfg.keys():
            st = "2" if str(k) == cur_frame else "1"
            st_lv = max(0, int(star_lvs.get(f"2_{k}", 0) or 0))
            head_list.append({"key": str(k), "value": f"{st}#0#{st_lv}"})
    elif req_type == 3:
        vis_cfg = config_loader.get_table("visualizeConfig")
        for k in vis_cfg.keys():
            st = "2" if str(k) == cur_vis else "1"
            head_list.append({"key": str(k), "value": f"{st}#-1#0#0#0#0"})
    elif req_type == 4:
        title_cfg = config_loader.get_table("titleConfig")
        star_lvs = settings.get("personal_stars_lv") or {}
        for k in title_cfg.keys():
            st = "2" if str(k) == cur_title else "1"
            st_lv = max(0, int(star_lvs.get(f"4_{k}", 0) or 0))
            head_list.append({"key": str(k), "value": f"{st}#-1#{st_lv}"})
    elif req_type == 5:
        for k in say_frame_ids:
            st = "2" if k == cur_say else "1"
            head_list.append({"key": k, "value": f"{st}#-1#0"})
    elif req_type == 6:
        star_lvs = settings.get("personal_stars_lv") or {}
        for k in mainlook_bgm_ids:
            st = "2" if k == cur_bg else "1"
            st_lv = max(0, int(star_lvs.get(f"6_{k}", 0) or 0))
            val = f"{k}#{st}#{st_lv}" if st_lv > 0 else f"{k}#{st}"
            head_list.append({"key": k, "value": val})
    else:
        title_cfg = config_loader.get_table("titleConfig")
        for k in list(title_cfg.keys())[:10]:
            st = "2" if str(k) == cur_title else "1"
            head_list.append({"key": str(k), "value": f"{st}#-1#0"})

    return [("SEND", 31504, proto_schema.encode_by_id(31504, {"head_list": head_list, "type": req_type}))]


def _handle_11505_personal_set(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11505, body) if body else {}
    set_type = _safe_int(req.get("type"), 1)
    uid_val = str(req.get("uid", "") or "").strip()
    head_cfg = config_loader.get_table("headConfig")
    frame_cfg = config_loader.get_table("headFrameConfig")
    vis_cfg = config_loader.get_table("visualizeConfig")
    title_cfg = config_loader.get_table("titleConfig")

    # Pre-check invalid type / empty or unowned uid / no-op on read-only state (0 disk writes)
    if set_type not in (1, 2, 3, 4, 5) or not uid_val:
        return [("SEND", 31505, proto_schema.encode_by_id(31505, {"success": 0, "uid": uid_val, "type": set_type}))]

    pre_state = player_state.load_player(sess.uid)
    pre_role = pre_state.get("role") if isinstance(pre_state.get("role"), dict) else {}
    pre_settings = pre_state.get("settings") if isinstance(pre_state.get("settings"), dict) else {}

    def _unlocked_set(settings_d: dict[str, Any], key: str) -> set[str]:
        raw = settings_d.get(key)
        return {str(x) for x in raw} if isinstance(raw, (list, set, tuple)) else set()

    def _validate_target(role_d: dict[str, Any], settings_d: dict[str, Any]) -> tuple[bool, bool]:
        """Return (is_valid, is_changed)."""
        if set_type == 1:
            unlocked = _unlocked_set(settings_d, "unlocked_heads")
            if not _is_ascii_digits(uid_val) or (head_cfg and uid_val not in head_cfg and uid_val not in unlocked):
                return False, False
            return True, _safe_int(role_d.get("head"), 0) != int(uid_val)
        if set_type == 2:
            unlocked = _unlocked_set(settings_d, "unlocked_frames")
            if not _is_ascii_digits(uid_val) or (frame_cfg and uid_val not in frame_cfg and uid_val not in unlocked):
                return False, False
            return True, _safe_int(role_d.get("head_frame"), 0) != int(uid_val)
        if set_type == 3:
            unlocked = _unlocked_set(settings_d, "unlocked_visualizes")
            if not _is_ascii_digits(uid_val) or (vis_cfg and uid_val not in vis_cfg and uid_val not in unlocked):
                return False, False
            return True, _safe_int(role_d.get("model_icon"), 0) != int(uid_val)
        if set_type == 4:
            if uid_val == "0":
                return True, str(role_d.get("title_id", 0) or 0) != "0"
            unlocked = _unlocked_set(settings_d, "unlocked_titles")
            if title_cfg and uid_val not in title_cfg and uid_val not in unlocked:
                return False, False
            return True, str(role_d.get("title_id", 0) or 0) != uid_val
        if set_type == 5:
            unlocked = _unlocked_set(settings_d, "unlocked_say_frames")
            if not _is_ascii_digits(uid_val) or (not uid_val.startswith("604") and uid_val not in unlocked):
                return False, False
            return True, _safe_int(role_d.get("say_frame"), 0) != int(uid_val)
        return False, False

    pre_valid, pre_changed = _validate_target(pre_role, pre_settings)
    if not pre_valid:
        return [("SEND", 31505, proto_schema.encode_by_id(31505, {"success": 0, "uid": uid_val, "type": set_type}))]
    if not pre_changed:
        # Already equipped with the exact same value: succeed idempotently with 0 disk writes
        return [
            ("SEND", 31505, proto_schema.encode_by_id(31505, {"success": 1, "uid": uid_val, "type": set_type})),
            ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(pre_state)})),
        ]

    suc = 0

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal suc
        role = state.get("role")
        if not isinstance(role, dict):
            role = {}
            state["role"] = role
        settings = state.get("settings")
        if not isinstance(settings, dict):
            settings = {}
            state["settings"] = settings
        ok, _ = _validate_target(role, settings)
        if not ok:
            return
        if set_type == 1:
            role["head"] = int(uid_val)
            suc = 1
        elif set_type == 2:
            role["head_frame"] = int(uid_val)
            suc = 1
        elif set_type == 3:
            role["model_icon"] = int(uid_val)
            suc = 1
        elif set_type == 4:
            if uid_val == "0":
                role["title_id"] = 0
            else:
                role["title_id"] = int(uid_val) if _is_ascii_digits(uid_val) else uid_val
            player_state.recompute_all_powers(state)
            suc = 1
        elif set_type == 5:
            role["say_frame"] = int(uid_val)
            suc = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31505, proto_schema.encode_by_id(31505, {"success": suc, "uid": uid_val, "type": set_type})),
    ]
    if suc:
        if set_type == 4:
            packets.append(("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": new_state.get("partners", [])})))
            packets.append(("PUSH", 50005, handlers.encode_team_packet(new_state, team_id=1)))
        packets.append(("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})))
        g_obj = new_state.get("guild")
        if isinstance(g_obj, dict) and _safe_int(g_obj.get("id"), 0) > 0:
            packets.append(("PUSH", 31812, proto_schema.encode_by_id(31812, {"players": _build_guild_members_list(new_state)})))
    return packets


def _handle_11506_set_name(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11506, body) if body else {}
    name = str(req.get("name", "") or "").strip()[:24]
    gender = req.get("gender")
    has_gender = gender is not None and int(gender) > 0
    if not name and not has_gender:
        state = player_state.load_player(sess.uid)
        return [("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(state)}))]

    def _mutate(state: dict[str, Any]) -> None:
        role = state.setdefault("role", {})
        if name:
            role["role_name"] = name
        if has_gender:
            role["sex"] = int(gender)

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})),
    ]
    g_obj = new_state.get("guild")
    if isinstance(g_obj, dict) and int(g_obj.get("id", 0) or 0) > 0:
        packets.append(("PUSH", 31812, proto_schema.encode_by_id(31812, {"players": _build_guild_members_list(new_state)})))
    return packets


def _handle_11507_exchange_code(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11507, body) if body else {}
    code = str(req.get("gift_code", "")).strip().upper()
    awards_cfg = _EXCHANGE_CODES.get(code)
    if awards_cfg is None and code:
        # Support arbitrary test code once if non-empty? Restrict known codes or allow standard prefix
        if code.startswith(("SHJ", "VIP", "TEST")):
            awards_cfg = [[200000003, 500], [200000002, 50000]]

    success = 0
    granted: list[tuple[int, int]] = []

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal success, granted
        if not awards_cfg:
            return
        used = [str(c).upper() for c in (state.get("exchange_codes_used") or [])]
        if code in used:
            return
        used.append(code)
        state["exchange_codes_used"] = used
        full_awards = list(awards_cfg) + [[_pick_random_q45_equip_cid(), 1]]
        granted = _grant_awards(state, full_awards)
        success = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31507, proto_schema.encode_by_id(31507, {"success": success})),
    ]
    if success and granted:
        packets.extend(handlers.push_award_and_sync(new_state, granted, award_type=1))
    return packets


def _handle_11510_personal_equip_car(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11510, body) if body else {}
    card_uid = str(req.get("card_uid", "")).strip()
    state = player_state.load_player(sess.uid)
    partners = state.get("partners") or []
    partner = next((p for p in partners if str(p.get("uid", "")) == card_uid), None) if card_uid else (partners[0] if partners else None)
    if not partner and card_uid:
        return [("SEND", 31510, proto_schema.encode_by_id(31510, {"items": [], "infos": [], "combat": 0, "star": 0, "pj_list": [], "car_list": [], "level": 0, "talent": {"key": "1", "value": "0"}, "talent_star": 0, "train": 0, "hun_level": 0}))]
    p_uid = str(partner.get("uid", card_uid or "p_1001"))

    bag_by_uid = {str(it.get("uid", "")): it for it in (state.get("bag") or []) if it.get("uid")}
    eq_map = (state.get("partner_equips") or {}).get(p_uid) or {}
    inscriptions = state.get("equip_inscriptions") or {}
    items: list[dict[str, Any]] = []
    for e_uid in eq_map.values():
        it = bag_by_uid.get(str(e_uid))
        if it:
            item_copy = dict(it)
            if str(e_uid) in inscriptions and not item_copy.get("equip_ins"):
                item_copy["equip_ins"] = str(inscriptions[str(e_uid)])
            items.append(item_copy)

    car_uid = (state.get("partner_cars") or {}).get(p_uid)
    car_list = [str(car_uid)] if car_uid else []
    drill = (state.get("partner_drill") or {}).get(p_uid) or {}
    tal = (state.get("partner_talents") or {}).get(p_uid) or {}
    raw_infos = partner.get("infos")
    if isinstance(raw_infos, list) and raw_infos:
        p_infos = [{"key": int(k), "value": int(v)} for k, v in raw_infos]
    else:
        attrs = partner.get("attrs") or {}
        p_infos = [{"key": int(k), "value": int(v)} for k, v in attrs.items() if str(k).isdigit()] if isinstance(attrs, dict) else []
    payload = {
        "items": items,
        "infos": p_infos,
        "combat": int(partner.get("power", _get_player_combat(state))),
        "star": int(partner.get("star", 5)),
        "pj_list": [],
        "car_list": car_list,
        "level": int(partner.get("level", 1)),
        "talent": {"key": str(tal.get("series", 1)), "value": str(tal.get("lv", 0))},
        "talent_star": int(tal.get("star", 0)),
        "train": int(drill.get("score", 0)),
        "hun_level": int(partner.get("break_lv", 0)),
    }
    return [("SEND", 31510, proto_schema.encode_by_id(31510, payload))]


def _build_system_notice_str(state: dict[str, Any]) -> str:
    sf = config_loader.get_table("systemForecastConfig")
    items = sf.get("list") or {}
    lv = int((state.get("role") or {}).get("level", 60))
    claimed = {str(x) for x in ((state.get("tasks") or {}).get("notice_claimed") or [])}
    parts: list[str] = []
    for k in sorted(items.keys(), key=lambda x: int(x) if str(x).isdigit() else 999):
        row = items[k]
        need_lv = int(row.get("lv", 1))
        if str(k) in claimed:
            st = 2
        elif lv >= need_lv:
            st = 1
        else:
            st = 0
        parts.append(f"{k}#{st}")
    return "_".join(parts)


def _handle_11511_system_notice(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 31511, proto_schema.encode_by_id(31511, {"info": _build_system_notice_str(state)}))]


def _handle_11512_system_notice_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11512, body) if body else {}
    nid = str(req.get("id", "1")).strip() or "1"
    sf = config_loader.get_table("systemForecastConfig") or {}
    row = (sf.get("list") or {}).get(nid) if isinstance(sf.get("list"), dict) else None
    awards: list[tuple[int, int]] = []
    suc = 0

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal awards, suc
        if not isinstance(row, dict):
            return
        need_lv = int(row.get("lv", 1) or 1)
        role_d = state.get("role") if isinstance(state.get("role"), dict) else {}
        role_lv = int(role_d.get("level", 1) or 1)
        if role_lv < need_lv:
            return
        tasks = state.get("tasks")
        if not isinstance(tasks, dict):
            tasks = {}
            state["tasks"] = tasks
        claimed = [str(x) for x in (tasks.get("notice_claimed") or []) if x is not None]
        if nid in claimed:
            return
        claimed.append(nid)
        tasks["notice_claimed"] = claimed
        if row.get("award"):
            awards = _grant_awards(state, row.get("award") or [])
        suc = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31512, proto_schema.encode_by_id(31512, {"success": suc, "id": nid})),
        ("PUSH", 31511, proto_schema.encode_by_id(31511, {"info": _build_system_notice_str(new_state)})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
        packets.append(_push_reddot_packet(new_state))
    return packets


def _valid_fight_gift_ids() -> set[int]:
    """Build valid 11516 fight_id whitelist from activityConfig.timegift (plus legacy test id 1)."""
    valid: set[int] = {1}
    ac = config_loader.get_table("activityConfig") or {}
    tg = ac.get("timegift") if isinstance(ac, dict) else None
    if isinstance(tg, dict):
        for k, v in tg.items():
            if k == "tower_fightid" and isinstance(v, list):
                for x in v:
                    if str(x).isdigit():
                        valid.add(int(x))
            elif str(k).isdigit() and isinstance(v, list):
                for x in v:
                    if str(x).isdigit():
                        valid.add(int(x))
            elif k == "pass" and isinstance(v, dict):
                for pk in v.keys():
                    if str(pk).isdigit():
                        valid.add(int(pk))
    return valid


def _handle_11516_fight_gift(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11516, body) if body else {}
    req_type = int(req.get("type", 1))
    fight_id = int(req.get("fight_id", 1))
    gift_key = f"{req_type}_{fight_id}"
    valid_ids = _valid_fight_gift_ids()
    awards: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards
        if req_type not in (1, 2) or fight_id not in valid_ids:
            return
        fg = st.setdefault("tasks", {}).setdefault("fight_gifts", [])
        if gift_key not in fg:
            fg.append(gift_key)
            awards = _grant_awards(st, [[200000003, 188], [201000002, 40], [203000002, 1], [205000500, 10]])

    new_state = player_state.mutate_player(sess.uid, _mutate)
    return handlers.push_award_and_sync(new_state, awards, award_type=1) if awards else []


def _handle_11508_feedback(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11508, body) if body else {}
    ftype = _safe_int(req.get("type", 1), 1)
    content = str(req.get("content", "") or "").strip()[:500]
    ok = bool(content)

    def _mutate(st: dict[str, Any]) -> None:
        if not ok:
            return
        fbs = st.setdefault("settings", {}).setdefault("feedbacks", [])
        fbs.append({"type": ftype, "msg": content, "ts": int(time.time())})
        del fbs[:-20]

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 11508, "success": 1 if ok else 0}))]


def _handle_11517_feed_back(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11517, body) if body else {}
    ftype = int(req.get("type", 1))
    msg = str(req.get("msg", req.get("content", "")) or "").strip()

    def _mutate(st: dict[str, Any]) -> None:
        fbs = st.setdefault("settings", {}).setdefault("feedbacks", [])
        if msg or ftype:
            fbs.append({"type": ftype, "msg": msg, "ts": int(time.time())})
            del fbs[:-20]

    new_state = player_state.mutate_player(sess.uid, _mutate)
    cnt = len((new_state.get("settings") or {}).get("feedbacks") or [])
    return [("SEND", 31517, proto_schema.encode_by_id(31517, {"success": 1, "type": ftype, "count": cnt}))]


def _handle_11518_channel_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11518, body) if body else {}
    req_type = int(req.get("type", 1))
    app_id = str(req.get("app_id", "") or "").strip() or "local"
    state = player_state.load_player(sess.uid)
    rmb_num = int((state.get("role") or {}).get("vip_exp", 0) or 0)
    return [
        (
            "SEND",
            31518,
            proto_schema.encode_by_id(
                31518,
                {"channel": app_id, "rmbNum": rmb_num, "contact": "本地单机版", "show": 0, "vip_type": req_type},
            ),
        )
    ]


# Real client reqCommonAward calls (main.min_35a9ab42.js): 93 (shortcut), 95 (FCM/real-name), 97 (QQ/group/novice), plus legacy 1..10
_VALID_COMMON_AWARD_TYPES: frozenset[int] = frozenset({1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 93, 95, 97})


def _handle_11519_common_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11519, body) if body else {}
    aw_type = int(req.get("type", 1))
    awards: list[tuple[int, int]] = []
    state_flag = 0

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal awards, state_flag
        if aw_type not in _VALID_COMMON_AWARD_TYPES:
            return
        tasks = state.setdefault("tasks", {})
        claimed = [int(x) for x in (tasks.get("common_award_claimed") or [])]
        if aw_type not in claimed:
            claimed.append(aw_type)
            tasks["common_award_claimed"] = claimed
            awards = _grant_awards(state, [[200000003, 188], [200000002, 50000], [203000002, 1]])
        state_flag = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31556, proto_schema.encode_by_id(31556, {"type": aw_type, "state": state_flag})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    return packets


def _handle_11520_set_mainbg(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11520, body) if body else {}
    bg_type = str(req.get("type", "1") or "1").strip()
    valid_bgs = {"1", "2", "3", "60500001", "60500002", "60500003", "60500004", "60500005", "60500006"}
    suc = 0

    def _mutate(state: dict[str, Any]) -> None:
        nonlocal suc
        if bg_type not in valid_bgs and not bg_type.isdigit():
            return
        settings = state.setdefault("settings", {})
        settings["main_bg"] = bg_type
        settings["common_3"] = bg_type
        state.setdefault("role", {})["main_bg"] = bg_type
        suc = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31520, proto_schema.encode_by_id(31520, {"suc": suc, "type": bg_type})),
    ]
    if suc:
        packets.append(("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})))
    return packets


def _handle_11521_set_common(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11521, body) if body else {}
    key = int(req.get("key", 1))
    val = str(req.get("value", "1"))

    def _mutate(state: dict[str, Any]) -> None:
        settings = state.setdefault("settings", {})
        if key == 1:
            settings["fight_speed"] = int(float(val)) if val.replace(".", "", 1).isdigit() else 1
        else:
            settings[f"common_{key}"] = val

    player_state.mutate_player(sess.uid, _mutate)
    return []


def _handle_11522_bind_yqs_qq(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11522, body) if body else {}
    qq = str(req.get("qq", "") or "").strip()
    suc = 1 if (qq and qq.isascii() and qq.isdigit() and 5 <= len(qq) <= 16) else 0

    def _mutate(state: dict[str, Any]) -> None:
        if not suc:
            return
        settings = state.setdefault("settings", {})
        settings["yqs_qq"] = qq
        state.setdefault("role", {})["yqs_qq"] = qq

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 31522, proto_schema.encode_by_id(31522, {"suc": suc}))]


def _handle_11526_gj_role_list(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    guild_name = str((state.get("guild") or {}).get("name") or "山海仙宗").replace("_", "-")
    my_head = int(role.get("head", 60001312) or 60001312)
    my_name = str(role.get("role_name", "本地道君") or "本地道君").replace("_", "-")
    my_combat = max(1000, _get_player_combat(state))
    # Client resCircleHerosInfo / GjRole.updateRoleInfo parses 4 parts:
    # <head_id>_<role_name>_<guild_name>_<combat>
    mine = f"{my_head}_{my_name}_{guild_name}_{my_combat}"
    friends = (state.get("friends") or {}).get("list") or []
    roles: list[str] = []
    for idx_f, fr in enumerate(friends[:6]):
        if not isinstance(fr, dict):
            continue
        f_head = int(fr.get("head", 60001312) or 60001312)
        f_name = str(fr.get("name", f"道友{idx_f + 1}") or f"道友{idx_f + 1}").replace("_", "-")
        f_guild = str(fr.get("guild_name") or "昆仑剑阁").replace("_", "-")
        f_combat = max(1000, int(fr.get("combat", 0) or int(my_combat * (0.95 - idx_f * 0.05))))
        roles.append(f"{f_head}_{f_name}_{f_guild}_{f_combat}")
    if not roles:
        roles = [
            f"60001312_青丘狐仙_青丘灵宗_{max(1000, int(my_combat * 0.95))}",
            f"60001312_昆仑剑尊_昆仑剑阁_{max(1000, int(my_combat * 0.88))}",
            f"60001312_蓬莱仙子_蓬莱仙岛_{max(1000, int(my_combat * 0.80))}",
        ]
    return [("SEND", 31526, proto_schema.encode_by_id(31526, {"mine": mine, "roles": roles}))]


def _handle_11527_novice_jump(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    def _mutate(state: dict[str, Any]) -> None:
        state.setdefault("settings", {})["novice_jump"] = 1

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 31527, proto_schema.encode_by_id(31527, {"success": 1}))]


def _handle_11528_personal_star(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11528, body) if body else {}
    req_type = int(req.get("type", 1) or 0)
    cid = str(req.get("cid", "") or "").strip()
    max_star = 5
    new_star = 0
    equip_state = "0"
    timer_str = "0" if req_type in (1, 2) else "-1"
    suc = 0

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal new_star, equip_state, suc
        if req_type < 1 or req_type > 6 or not cid or len(cid) > 32 or not cid.isdigit():
            return
        role = st.get("role") or {}
        settings = st.setdefault("settings", {})
        cur_map = {
            1: str(role.get("head", 60001312)),
            2: str(role.get("head_frame", 60100001)),
            3: str(role.get("model_icon") or 60200001),
            4: str(role.get("title_id", 0) or 0),
            5: str(role.get("say_frame", 60400001) or 60400001),
            6: str(role.get("main_bg") or settings.get("common_3") or settings.get("main_bg") or "60500001"),
        }
        equip_state = "2" if cid == cur_map.get(req_type, "") else "1"
        star_lvs = settings.setdefault("personal_stars_lv", {})
        skey = f"{req_type}_{cid}"
        cur_star = max(1, int(star_lvs.get(skey, 1) or 1))
        if cur_star >= max_star:
            new_star = cur_star
            return
        next_star = cur_star + 1
        cost_gold = 10000 * next_star
        if not player_state.modify_currency(st, 200000002, -cost_gold):
            new_star = cur_star
            return
        star_lvs[skey] = next_star
        settings.setdefault("personal_stars", {})[str(req_type)] = cid
        player_state.recompute_all_powers(st)
        new_star = next_star
        suc = 1

    new_state = player_state.mutate_player(sess.uid, _mutate)
    val_str = f"{equip_state}#{timer_str}#{new_star}" if new_star > 0 else "0#0#0"
    pkts: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31528,
            proto_schema.encode_by_id(
                31528,
                {"type": req_type, "info": {"key": cid or "0", "value": val_str}},
            ),
        )
    ]
    if suc:
        pkts.append(("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": new_state.get("partners", [])})))
        pkts.append(("PUSH", 50005, handlers.encode_team_packet(new_state, team_id=1)))
        pkts.append(("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})))
    return pkts


def _handle_11555_sel_model_by(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11555, body) if body else {}
    key_id = str(req.get("key_id", ""))
    st_val = int(req.get("state", 0))

    def _mutate(state: dict[str, Any]) -> None:
        state.setdefault("settings", {}).setdefault("model_by", {})[key_id] = st_val

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 31555, proto_schema.encode_by_id(31555, {"key_id": key_id, "suc": 1}))]


def _handle_11556_common_status(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11556, body) if body else {}
    t = int(req.get("type", 1))
    state = player_state.load_player(sess.uid)
    claimed = [int(x) for x in ((state.get("tasks") or {}).get("common_award_claimed") or [])]
    return [("SEND", 31556, proto_schema.encode_by_id(31556, {"type": t, "state": 1 if t in claimed else 0}))]


def _handle_11561_gamehub_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    wf = state.get("welfare") or {}
    return [("SEND", 31561, proto_schema.encode_by_id(31561, {"is_show": 0, "type": int(wf.get("gamehub_claimed", 0))}))]


def _handle_11562_dy_sidebar(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11562, body) if body else {}
    req_type = int(req.get("type", 1))
    channel = int(req.get("channel", 1))
    awards: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards
        wf = st.setdefault("welfare", {})
        wf["dy_channel"] = channel
        if req_type == 2 and not int(wf.get("dy_sidebar", 0)):
            wf["dy_sidebar"] = 1
            awards = _grant_awards(st, [[200000003, 188], [203000002, 1], [200000002, 50000]])

    new_state = player_state.mutate_player(sess.uid, _mutate)
    wf = new_state.get("welfare") or {}
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(new_state, awards, award_type=1))
    packets.append(("SEND", 31562, proto_schema.encode_by_id(31562, {"state": int(wf.get("dy_sidebar", 0))})))
    return packets


def _handle_11563_wx_gift(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    wf = state.get("welfare") or {}
    return [("SEND", 31563, proto_schema.encode_by_id(31563, {"infos": str(wf.get("wx_gift_info", "")), "limit_1": 0, "limit_2": 0}))]


def _handle_11573_fun_gouxuan(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11573, body) if body else {}
    gtype = int(req.get("type", 1))
    status = int(req.get("status", 0))

    def _mutate(state: dict[str, Any]) -> None:
        state.setdefault("settings", {}).setdefault("gouxuan", {})[str(gtype)] = status

    new_state = player_state.mutate_player(sess.uid, _mutate)
    gmap = (new_state.get("settings") or {}).get("gouxuan") or {}
    data = [{"key": str(k), "value": int(v)} for k, v in gmap.items()]
    return [("SEND", 31573, proto_schema.encode_by_id(31573, {"data": data, "msg": gtype}))]


def register(handlers_dict: dict[int, Any]) -> None:
    """Register guild, friend, chat, and personal-center handlers (excluding 11509/11514/11525/11574)."""
    handlers_dict.update(
        {
            # 118xx Guild
            11801: _handle_11801_family_info,
            11802: _handle_11802_create_family,
            11803: _handle_11803_join_family,
            11804: _handle_11804_myfamily_info,
            11805: _handle_11805_changefamily_info,
            11806: _handle_11806_family_ranks,
            11807: _handle_11807_family_dissolution,
            11808: _handle_11808_family_shenqi,
            11809: _handle_11809_family_doing,
            11810: _handle_11810_familydoing_info,
            11811: _handle_11811_family_gonggao,
            11812: _handle_11812_family_players,
            11813: _handle_11813_active_info,
            11814: _handle_11814_getactive_award,
            11815: _handle_11815_family_juanx,
            11816: _handle_11816_gojuanx_family,
            11817: _handle_11817_family_skills,
            11818: _handle_11818_family_upskill,
            11819: _handle_11819_family_reskills,
            11820: _handle_11820_familyboss_info,
            11821: _handle_11821_familyboss_ranks,
            11822: _handle_11822_familyboss_buynum,
            11823: _handle_11823_familyboss_challge,
            11824: _handle_11824_redbag_info,
            11825: _handle_11825_buyredbag,
            11826: _handle_11826_look_redbag,
            11827: _handle_11827_get_redbag,
            11828: _handle_11828_redbag_ranks,
            11829: _handle_11829_addbuff_family,
            11830: _handle_11830_fabuinfo_family,
            11831: _handle_11831_familyfuben_dian,
            11832: _handle_11832_juanx_getaward,
            11833: _handle_11833_check_redbag,
            11834: _handle_11834_motorcade_open,
            11835: _handle_11835_motorcade_rank,
            11836: _handle_11836_motorcade_info,
            11837: _handle_11837_motorcade_create,
            11838: _handle_11838_motorcade_invite,
            11839: _handle_11839_motorcade_event,
            11840: _handle_11840_gouxuan_send,
            11841: _handle_11841_family_xianmai_open,
            11842: _handle_11842_family_xianmai,
            11843: _handle_11843_xianmai_rank,
            11844: _handle_11844_xianmai_buy_cont,
            11845: _handle_11845_xianmai_fight,
            11846: _handle_11846_xianmai_signup,
            11847: _handle_11847_xianmai_record,
            11848: _handle_11848_xianmai_flop,
            11849: _handle_11849_weimian_boss_tower,
            11850: _handle_11850_weimian_boss,
            11851: _handle_11851_weimian_bossinfo,
            11852: _handle_11852_weimian_tower_buff,
            11853: _handle_11853_weimian_tower_buy,
            11854: _handle_11854_tower_challge,
            11855: _handle_11855_family_redbag_packet,
            # 120xx Friends
            12001: _handle_12001_friend_info,
            12002: _handle_12002_friend_operation,
            12003: _handle_12003_friend_find,
            12004: _handle_12004_friend_batch_operation,
            # 113xx Chat
            11301: _handle_11301_chat_history,
            11302: _handle_11302_add_private,
            11303: _handle_11303_chat_send,
            11304: _handle_11304_chat_show,
            11305: _handle_11305_chatstar_data,
            11306: _handle_11306_chatgood_send,
            11307: _handle_11307_chattack_send,
            11310: _handle_11310_chat_redbag,
            11311: _handle_11311_chat_redbag_get,
            11312: _handle_11312_chat_redbag_red,
            11313: _handle_11313_prv_chat_del,
            11314: _handle_11314_chat_share,
            11316: _handle_11316_item_gift_info,
            11317: _handle_11317_item_gift_get,
            # 115xx Personal Center & Settings
            11501: _handle_11501_fight_time,
            11502: _handle_11502_personal_info,
            11503: _handle_11503_video_show,
            11504: _handle_11504_personal_head,
            11505: _handle_11505_personal_set,
            11506: _handle_11506_set_name,
            11507: _handle_11507_exchange_code,
            11508: _handle_11508_feedback,
            11510: _handle_11510_personal_equip_car,
            11511: _handle_11511_system_notice,
            11512: _handle_11512_system_notice_get,
            11516: _handle_11516_fight_gift,
            11517: _handle_11517_feed_back,
            11518: _handle_11518_channel_info,
            11519: _handle_11519_common_award,
            11520: _handle_11520_set_mainbg,
            11521: _handle_11521_set_common,
            11522: _handle_11522_bind_yqs_qq,
            11526: _handle_11526_gj_role_list,
            11527: _handle_11527_novice_jump,
            11528: _handle_11528_personal_star,
            11555: _handle_11555_sel_model_by,
            11556: _handle_11556_common_status,
            11561: _handle_11561_gamehub_info,
            11562: _handle_11562_dy_sidebar,
            11563: _handle_11563_wx_gift,
            11573: _handle_11573_fun_gouxuan,
        }
    )
