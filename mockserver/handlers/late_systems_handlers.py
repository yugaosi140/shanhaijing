"""Late-version subsystem handlers (R12): FightConfig (11574), NewWorldSports (213xx), Kings (215xx),
and subsequent late-version systems added incrementally."""

from __future__ import annotations

import math
import random
import time
from typing import Any

import battle_engine
import config_loader
import handlers
import player_state
import proto_schema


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


def _today_str() -> str:
    return time.strftime("%Y-%m-%d", time.localtime())


def _grant_awards(state: dict[str, Any], raw_awards: list[list[int]] | list[tuple[int, int]]) -> list[tuple[int, int]]:
    granted: list[tuple[int, int]] = []
    for entry in raw_awards or []:
        cid = int(entry[0])
        cnt = int(entry[1])
        if cid <= 0 or cnt <= 0:
            continue
        player_state.add_item(state, cid, cnt)
        granted.append((cid, cnt))
    return granted


def _role_meta(state: dict[str, Any]) -> dict[str, Any]:
    role = state.get("role") if isinstance(state.get("role"), dict) else {}
    return {
        "player_id": str(role.get("player_id", "100001") or "100001"),
        "name": str(role.get("role_name", "本地道君") or "本地道君").replace("_", ""),
        "level": max(1, _safe_int(role.get("level"), 1)),
        "head": _safe_int(role.get("head"), 60001312) or 60001312,
        "head_frame": _safe_int(role.get("head_frame"), 60100001) or 60100001,
        "combat": max(0, _safe_int(role.get("combat"), 50000)),
        "server_id": _safe_int(role.get("server_id"), 1) or 1,
    }


def _team_form_str(state: dict[str, Any]) -> str:
    teams = state.get("teams") if isinstance(state.get("teams"), dict) else {}
    team = teams.get("1") if isinstance(teams.get("1"), dict) else {}
    fl = team.get("form_list") if isinstance(team.get("form_list"), list) else []
    parts: list[str] = []
    raw_partners = state.get("partners") if isinstance(state.get("partners"), list) else []
    partners = {str(p.get("uid")): p for p in raw_partners if isinstance(p, dict)}
    for slot in fl:
        if not isinstance(slot, dict):
            continue
        p = partners.get(str(slot.get("uid", "")))
        if p:
            parts.append(f"{slot.get('pos', 1)}_{p.get('cid', 12010205)}_{p.get('level', 100)}_{p.get('star', 5)}")
    if not parts:
        parts = ["1_12010205_100_5", "2_12020805_100_5", "3_12030405_100_5"]
    return "#".join(parts)


# ---------- 213xx: New World Sports (新跨服武道大会) ----------

def _nws_cfg() -> dict[str, Any]:
    return config_loader.get_table("NewWorldmatchesConfig") or {}


def _king_robot_entry(idx: int) -> dict[str, Any]:
    tbl = config_loader.get_table("kingrobotConfig") or {}
    row = tbl.get(str(idx))
    return row if isinstance(row, dict) else {}


def _ensure_nws_state(st: dict[str, Any]) -> dict[str, Any]:
    guess_cfg = _nws_cfg().get("guess") or {}
    base_coins = 1000 if guess_cfg else 1000
    raw_nws = st.get("new_world_sports")
    if not isinstance(raw_nws, dict):
        raw_nws = {
            "last_day": _today_str(),
            "bet_coins": base_coins,
            "bets": {},
            "liked": [],
            "claimed_tasks": [],
            "guess_uid": "",
            "barrages": [],
        }
        st["new_world_sports"] = raw_nws
    nws = raw_nws
    if not isinstance(nws.get("bets"), dict):
        nws["bets"] = {}
    if not isinstance(nws.get("liked"), list):
        nws["liked"] = []
    if not isinstance(nws.get("claimed_tasks"), list):
        nws["claimed_tasks"] = []
    if not isinstance(nws.get("barrages"), list):
        nws["barrages"] = []
    today = _today_str()
    if nws.get("last_day") != today:
        nws["last_day"] = today
        nws["liked"] = []
        nws["claimed_tasks"] = []
        nws["bet_coins"] = max(base_coins, _safe_int(nws.get("bet_coins"), base_coins))
    return nws


def _nws_sports_info(
    playerid: str,
    name: str,
    level: int,
    head: int,
    head_frame: int,
    power: int,
    form_list: str,
    suc: int = 1,
) -> dict[str, Any]:
    return {
        "formid": 1,
        "playerid": str(playerid),
        "cid": f"{head}_{head_frame}_1",
        "name": str(name),
        "level": int(level),
        "suc": int(suc),
        "form_power": int(power),
        "form_list": form_list,
        "new_world_str": "1_1",
        "module_id": "12010205",
    }


def _nws_rank_entries(meta: dict[str, Any]) -> list[dict[str, Any]]:
    base_p = max(50000, int(meta["combat"]))
    rob1 = _king_robot_entry(1)
    rob2 = _king_robot_entry(2)
    r1_lv = int(rob1.get("level", 120) or 120)
    r2_lv = int(rob2.get("level", 115) or 115)
    r1_head = int(rob1.get("res_id", 60001312) or 60001312)
    r2_head = int(rob2.get("res_id", 60001312) or 60001312)
    r1_pow = int(rob1.get("capability") or max(40000, base_p - 5000))
    r2_pow = int(rob2.get("capability") or max(30000, base_p - 10000))
    return [
        {
            "index": 1,
            "head": f"{meta['head']}_{meta['head_frame']}_0_{meta['level']}_{meta['server_id']}",
            "name": meta["name"],
            "params": str(base_p),
            "player_id": meta["player_id"],
            "tou_cid": "12010205_1",
            "model_id": "12010205",
            "force": base_p,
            "is_by": 0,
            "relations": "",
        },
        {
            "index": 2,
            "head": f"{r1_head}_60100001_0_{r1_lv}_{meta['server_id']}",
            "name": "太清道尊",
            "params": str(r1_pow),
            "player_id": "nws_rob_2",
            "tou_cid": "12020805_1",
            "model_id": "12020805",
            "force": r1_pow,
            "is_by": 0,
            "relations": "",
        },
        {
            "index": 3,
            "head": f"{r2_head}_60100001_0_{r2_lv}_{meta['server_id']}",
            "name": "青莲剑仙",
            "params": str(r2_pow),
            "player_id": "nws_rob_3",
            "tou_cid": "12030405_1",
            "model_id": "12030405",
            "force": r2_pow,
            "is_by": 0,
            "relations": "",
        },
    ]


def _handle_21303_newworld_competition(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    meta = _role_meta(state)
    fstr = _team_form_str(state)
    now = int(time.time())
    my_info = _nws_sports_info(meta["player_id"], meta["name"], meta["level"], meta["head"], meta["head_frame"], meta["combat"], fstr, suc=1)
    emy_info = _nws_sports_info("nws_rob_2", "太清道尊", max(1, meta["level"] - 2), 60001312, 60100001, max(30000, meta["combat"] - 5000), fstr, suc=0)
    return [
        (
            "SEND",
            41303,
            proto_schema.encode_by_id(
                41303,
                {
                    "hasmsg": 1,
                    "myteam": my_info,
                    "emyteam": emy_info,
                    "threetwo": 1,
                    "dvdid": 1,
                    "cursevertime": now,
                    "ranks": "1",
                    "count": 1,
                },
            ),
        )
    ]


def _handle_21304_newworld_myguess_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    nws = _ensure_nws_state(state)
    meta = _role_meta(state)
    fstr = _team_form_str(state)
    now = int(time.time())
    left = _nws_sports_info(meta["player_id"], meta["name"], meta["level"], meta["head"], meta["head_frame"], meta["combat"], fstr, suc=1)
    right = _nws_sports_info("nws_rob_2", "太清道尊", max(1, meta["level"] - 2), 60001312, 60100001, max(30000, meta["combat"] - 5000), fstr, suc=0)
    bets = nws.get("bets") if isinstance(nws.get("bets"), dict) else {}
    xuanid = 1 if meta["player_id"] in bets else (2 if "nws_rob_2" in bets else 0)
    return [
        (
            "SEND",
            41304,
            proto_schema.encode_by_id(
                41304,
                {
                    "hasmes": 1,
                    "leftmes": left,
                    "rigthmes": right,
                    "xuanid": xuanid,
                    "leftmultis": 150,
                    "rigthmultis": 180,
                    "dvdid": 1,
                    "itemnum": max(0, _safe_int(nws.get("bet_coins"), 1000)),
                    "cursevertime": now,
                },
            ),
        )
    ]


def _handle_21305_newworld_jilu(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21305, body) if body else {}
    typenum = _safe_int(req.get("typenum"), 1) or 1
    state = player_state.load_player(sess.uid)
    meta = _role_meta(state)
    nws = state.get("new_world_sports") if isinstance(state.get("new_world_sports"), dict) else {}
    bets = nws.get("bets") if isinstance(nws.get("bets"), dict) else {}
    bet_total = sum(max(0, _safe_int(v, 0)) for v in bets.values())
    jimes = [
        {
            "leftmes": f"{meta['player_id']}_{meta['name']}_{meta['head']}_{meta['head_frame']}_{meta['combat']}",
            "rigthmes": f"nws_rob_2_太清道尊_60001312_60100001_{max(30000, meta['combat'] - 5000)}",
            "time": str(int(time.time()) - 300),
            "result": 1,
            "dvdid": "1",
            "itemnum": bet_total or 100,
            "video_id": "nws_vid_1",
        }
    ]
    return [
        (
            "SEND",
            41305,
            proto_schema.encode_by_id(41305, {"typenum": typenum, "jimes": jimes, "ranks": "1"}),
        )
    ]


def _handle_21306_newworld_touzhu(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21306, body) if body else {}
    target_pid = str(req.get("playerid", "") or "").strip()
    num = _safe_int(req.get("num"), 0)
    pre_s = player_state.load_player(sess.uid)
    pre_nws = _ensure_nws_state(pre_s)
    pre_coins = max(0, _safe_int(pre_nws.get("bet_coins"), 0))
    if not target_pid or num <= 0 or pre_coins < num:
        return [("SEND", 41306, proto_schema.encode_by_id(41306, {"suc": 0, "itemnum": pre_coins}))]

    ok = False

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal ok
        nws = _ensure_nws_state(st)
        coins = max(0, _safe_int(nws.get("bet_coins"), 0))
        if target_pid and num > 0 and coins >= num:
            nws["bet_coins"] = coins - num
            bets = nws.setdefault("bets", {})
            bets[target_pid] = max(0, _safe_int(bets.get(target_pid), 0)) + num
            ok = True

    state = player_state.mutate_player(sess.uid, _mutate)
    rem = max(0, _safe_int((state.get("new_world_sports") if isinstance(state.get("new_world_sports"), dict) else {}).get("bet_coins"), 0))
    return [("SEND", 41306, proto_schema.encode_by_id(41306, {"suc": 1 if ok else 0, "itemnum": rem}))]


def _handle_21307_newworld_threetwo_top(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    meta = _role_meta(state)
    now = int(time.time())
    m1 = {"leftmes": f"{meta['player_id']}_{meta['name']}_{meta['head']}_{meta['head_frame']}", "rigthmes": "nws_rob_2_太清道尊_60001312_60100001", "dvdid": 1, "suc": 1, "video_id": "nws_vid_1"}
    m2 = {"leftmes": "nws_rob_3_青莲剑仙_60001312_60100001", "rigthmes": "nws_rob_4_玄冥圣主_60001312_60100001", "dvdid": 2, "suc": 1, "video_id": "nws_vid_2"}
    group = {"tensa": [m1, m2], "tensb": [m1], "tensc": [m1]}
    return [
        (
            "SEND",
            41307,
            proto_schema.encode_by_id(41307, {"hasmes": 1, "groups": [group], "lastgroup": group, "cursevertime": now}),
        )
    ]


def _handle_21308_newworld_gjguess(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21308, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    pick_uid = str(req.get("uid", "") or "").strip()

    def _mutate(st: dict[str, Any]) -> None:
        nws = _ensure_nws_state(st)
        if req_type == 2 and pick_uid:
            nws["guess_uid"] = pick_uid

    if req_type == 2 and pick_uid:
        state = player_state.mutate_player(sess.uid, _mutate)
    else:
        state = player_state.load_player(sess.uid)
        _ensure_nws_state(state)
    meta = _role_meta(state)
    ranks = _nws_rank_entries(meta)
    picked = str((state.get("new_world_sports") if isinstance(state.get("new_world_sports"), dict) else {}).get("guess_uid", "") or "")
    my_guess = [r for r in ranks if r["player_id"] == picked] if picked else []
    return [
        (
            "SEND",
            41308,
            proto_schema.encode_by_id(41308, {"last_guess": ranks[:1], "my_guess": my_guess, "all_guess": ranks}),
        )
    ]


def _handle_21309_newworld_guess_red(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21309, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    return [("SEND", 41309, proto_schema.encode_by_id(41309, {"type": req_type, "num": 0}))]


def _handle_21310_newworld_tips(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21310, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    return [
        (
            "SEND",
            41310,
            proto_schema.encode_by_id(41310, {"type": req_type, "time": int(time.time()), "stage": 1, "info": []}),
        )
    ]


def _handle_21311_newworld_redbag_record(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    meta = _role_meta(state)
    return [
        (
            "SEND",
            41311,
            proto_schema.encode_by_id(41311, {"success": 1, "record": [{"key": meta["name"], "value": "200000003_100"}]}),
        )
    ]


def _handle_21312_newworld_dianzan(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21312, body) if body else {}
    target_pid = str(req.get("playerid", "") or "").strip()
    pre_s = player_state.load_player(sess.uid)
    pre_nws = _ensure_nws_state(pre_s)
    pre_my_pid = str((pre_s.get("role") if isinstance(pre_s.get("role"), dict) else {}).get("player_id", "100001"))
    pre_liked = [str(x) for x in (pre_nws.get("liked") or [])]
    if not target_pid or target_pid == pre_my_pid or target_pid in pre_liked:
        return [("SEND", 41312, proto_schema.encode_by_id(41312, {"suc": 0}))]

    ok = False
    awards: list[tuple[int, int]] = []
    like_pts = max(1, _safe_int(_nws_cfg().get("points"), 200) or 200)

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal ok, awards
        nws = _ensure_nws_state(st)
        my_pid = str((st.get("role") if isinstance(st.get("role"), dict) else {}).get("player_id", "100001"))
        liked = [str(x) for x in (nws.get("liked") or [])]
        if target_pid and target_pid != my_pid and target_pid not in liked:
            liked.append(target_pid)
            nws["liked"] = liked
            nws["bet_coins"] = max(0, _safe_int(nws.get("bet_coins"), 0)) + like_pts
            awards = _grant_awards(st, [[200000002, 5000]])
            ok = True

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 41312, proto_schema.encode_by_id(41312, {"suc": 1 if ok else 0})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
    return packets


def _handle_21313_newworld_task(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21313, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    task_id = str(req.get("task_id", "") or "").strip()
    task_cfg = _nws_cfg().get("task")
    if isinstance(task_cfg, dict) and task_cfg:
        valid_tasks = tuple(sorted((str(k) for k in task_cfg.keys()), key=lambda x: int(x) if _is_ascii_digits(x) else 999))
    else:
        valid_tasks = ("1", "2", "3")
    ok = req_type == 1
    awards: list[tuple[int, int]] = []

    if req_type != 2 or task_id not in valid_tasks:
        state = player_state.load_player(sess.uid)
        _ensure_nws_state(state)
    else:
        pre_s = player_state.load_player(sess.uid)
        pre_nws = _ensure_nws_state(pre_s)
        pre_claimed = {str(x) for x in (pre_nws.get("claimed_tasks") or [])}
        if task_id in pre_claimed:
            state = pre_s
        else:
            def _mutate(st: dict[str, Any]) -> None:
                nonlocal ok, awards
                nws = _ensure_nws_state(st)
                claimed = [str(x) for x in (nws.get("claimed_tasks") or [])]
                if task_id not in claimed:
                    claimed.append(task_id)
                    nws["claimed_tasks"] = claimed
                    row = task_cfg.get(task_id) if isinstance(task_cfg, dict) else None
                    raw_aw = row.get("award") if isinstance(row, dict) and row.get("award") else [[200000002, 10000], [200000003, 50]]
                    awards = _grant_awards(st, raw_aw)
                    ok = True

            state = player_state.mutate_player(sess.uid, _mutate)

    claimed_set = {str(x) for x in ((state.get("new_world_sports") if isinstance(state.get("new_world_sports"), dict) else {}).get("claimed_tasks") or [])}
    task_list = [{"key": tid, "value": "2" if tid in claimed_set else "1"} for tid in valid_tasks]
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 41313, proto_schema.encode_by_id(41313, {"success": 1 if ok else 0, "task_list": task_list})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
    return packets


def _handle_21315_newworld_barrage(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21315, body) if body else {}
    ctx = str(req.get("context", "") or "").strip()[:120]
    if not ctx:
        return [("SEND", 41315, proto_schema.encode_by_id(41315, {"newmes": ""}))]
    bs_cfg = _nws_cfg().get("bulletscreen")

    def _mutate(st: dict[str, Any]) -> None:
        nws = _ensure_nws_state(st)
        arr = list(nws.get("barrages") or [])
        arr.append(ctx)
        nws["barrages"] = arr[-30:]
        if isinstance(bs_cfg, list) and len(bs_cfg) >= 2:
            cost_cid = _safe_int(bs_cfg[0], 0)
            cost_cnt = _safe_int(bs_cfg[1], 0)
            if cost_cid > 0 and cost_cnt > 0 and player_state.get_item_count(st, cost_cid) >= cost_cnt:
                player_state.consume_item(st, cost_cid, cost_cnt)

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 41315, proto_schema.encode_by_id(41315, {"newmes": ctx}))]


# ---------- 215xx: Kings (王者篇章探索) ----------

def _ensure_kings_state(st: dict[str, Any]) -> dict[str, Any]:
    cfg = config_loader.get_table("kingsConfig") or {}
    km = config_loader.get_table("kingsMapConfig") or {}
    ch1_map = int((((cfg.get("chapter") or {}).get("1") or {}).get("map", 101)) or 101)
    def_birth = list(((km.get(str(ch1_map)) or {}).get("birth")) or [7, 13])
    def_mod = int(cfg.get("player_mod", 15030107) or 15030107)
    kg = st.setdefault(
        "kings",
        {
            "mid": ch1_map,
            "chapter": 1,
            "pos": list(def_birth),
            "mod": def_mod,
            "area": 1,
            "cleared": [],
            "done_events": [],
            "claimed_tasks": [],
        },
    )
    ch = max(1, min(10, int(kg.get("chapter", 1) or 1)))
    cur_map = int((((cfg.get("chapter") or {}).get(str(ch)) or {}).get("map", 100 + ch)) or (100 + ch))
    if str(kg.get("mid", "")) not in km:
        kg["mid"] = cur_map
    if not isinstance(kg.get("pos"), list) or len(kg["pos"]) < 2 or kg.get("pos") == [2, 2]:
        kg["pos"] = list(((km.get(str(kg["mid"])) or {}).get("birth")) or def_birth)
    if int(kg.get("mod", 0) or 0) < 1000:
        kg["mod"] = def_mod
    if not isinstance(kg.get("cleared"), list):
        kg["cleared"] = []
    if not isinstance(kg.get("done_events"), list):
        kg["done_events"] = []
    if not isinstance(kg.get("claimed_tasks"), list):
        kg["claimed_tasks"] = []
    return kg


def _kings_bundle() -> dict[str, dict[str, Any]]:
    return {
        "cfg": config_loader.get_table("kingsConfig") or {},
        "map": config_loader.get_table("kingsMapConfig") or {},
        "task": config_loader.get_table("kingsTaskConfig") or {},
        "obj": config_loader.get_table("kingsObjectConfig") or {},
        "obj_type": config_loader.get_table("kingsObjectTypeConfig") or {},
        "plot": config_loader.get_table("kingsplotConfig") or {},
        "reward": config_loader.get_table("kingRewardConfig") or {},
        "fight": config_loader.get_table("kingfightConfig") or {},
        "robot": config_loader.get_table("kingrobotConfig") or {},
        "hero": config_loader.get_table("kingsheroConfig") or {},
    }


def _kings_things_list(kg: dict[str, Any]) -> list[dict[str, Any]]:
    done = {int(x) for x in (kg.get("done_events") or []) if str(x).isdigit()}
    bundle = _kings_bundle()
    cur_ch = max(1, min(10, int(kg.get("chapter", 1) or 1)))
    ch_cfg = ((bundle["cfg"].get("chapter") or {}).get(str(cur_ch))) or {}
    cur_map = int(ch_cfg.get("map", 100 + cur_ch) or (100 + cur_ch))
    obj_tbl = bundle["obj"]
    obj_type_tbl = bundle["obj_type"]
    rob1 = bundle["robot"].get("1") if isinstance(bundle["robot"], dict) else None
    rob_pow = int((rob1 or {}).get("capability", 50000) or 50000)
    things: list[dict[str, Any]] = []
    for k in sorted(obj_tbl.keys(), key=lambda x: int(x) if str(x).isdigit() else 999999):
        row = obj_tbl.get(k)
        if not isinstance(row, dict) or int(row.get("map", 0) or 0) != cur_map:
            continue
        oid = int(row.get("id", 0) or 0)
        if oid <= 0 or oid in done:
            continue
        ctx_id = str(row.get("context", ""))
        otype = obj_type_tbl.get(ctx_id) if isinstance(obj_type_tbl, dict) else None
        raw_aw = []
        if isinstance(otype, dict):
            raw_aw = otype.get("discover_award") or otype.get("bag") or []
        aw_kvs = [{"key": str(a[0]), "value": str(a[1])} for a in raw_aw if isinstance(a, (list, tuple)) and len(a) >= 2]
        if not aw_kvs:
            aw_kvs = [{"key": "200000002", "value": "5000"}]
        obj_type = int(row.get("type", 0) or 0)
        ev_id = f"{oid}#{ctx_id or oid}" if obj_type == 5 else (ctx_id or str(oid))
        obj_pow = int((otype or {}).get("power", rob_pow) or rob_pow) if isinstance(otype, dict) else rob_pow
        things.append(
            {
                "id": oid,
                "ev_id": ev_id,
                "award": aw_kvs,
                "ope_type": 1,
                "story": 0,
                "explore": 0,
                "demand_time": 0,
                "power": obj_pow,
            }
        )
    return things


def _kings_chapter_kvs(kg: dict[str, Any]) -> list[dict[str, str]]:
    cleared = {int(x) for x in (kg.get("cleared") or []) if str(x).isdigit()}
    cur_ch = max(1, min(10, int(kg.get("chapter", 1) or 1)))
    ch_cfg = _kings_bundle()["cfg"].get("chapter") or {}
    ch_ids = sorted({int(k) for k in ch_cfg.keys() if str(k).isdigit()}) or list(range(1, 11))
    out: list[dict[str, str]] = []
    for idx in ch_ids:
        if idx in cleared:
            st_val = "2"
        elif idx <= cur_ch:
            st_val = "1"
        else:
            st_val = "0"
        out.append({"key": str(idx), "value": st_val})
    return out


def _handle_21501_kings_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.mutate_player(sess.uid, lambda st: _ensure_kings_state(st))
    kg = state.get("kings") or {}
    return [
        (
            "SEND",
            41501,
            proto_schema.encode_by_id(
                41501,
                {
                    "mid": int(kg.get("mid", 1) or 1),
                    "chapter": int(kg.get("chapter", 1) or 1),
                    "pos": [int(kg["pos"][0]), int(kg["pos"][1])],
                    "things": _kings_things_list(kg),
                    "area": int(kg.get("area", 1) or 1),
                    "first": 0,
                    "mod": str(kg.get("mod", 1) or 1),
                },
            ),
        )
    ]


def _handle_21502_kings_event(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21502, body) if body else {}
    ev_id = int(req.get("id", 0) or 0)
    action = int(req.get("action", 0) or 0)
    awards: list[tuple[int, int]] = []
    ok = False

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards, ok
        kg = _ensure_kings_state(st)
        if ev_id > 0:
            done = [int(x) for x in kg.get("done_events", []) if str(x).isdigit()]
            if ev_id not in done:
                done.append(ev_id)
                kg["done_events"] = done
                bundle = _kings_bundle()
                obj_row = bundle["obj"].get(str(ev_id))
                ctx_id = str((obj_row or {}).get("context", ""))
                otype = bundle["obj_type"].get(ctx_id) if ctx_id else None
                raw_aw = []
                if isinstance(otype, dict):
                    raw_aw = otype.get("discover_award") or otype.get("bag") or []
                awards = _grant_awards(st, raw_aw or [[200000002, 5000]])
            ok = True

    state = player_state.mutate_player(sess.uid, _mutate)
    kg = state.get("kings") or {}
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 41502, proto_schema.encode_by_id(41502, {"id": ev_id, "suc": 1 if ok else 0, "action": action})),
        ("SEND", 41504, proto_schema.encode_by_id(41504, {"things": _kings_things_list(kg)})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
    return packets


def _handle_21503_kings_move(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21503, body) if body else {}
    x = int(req.get("x", 0) or 0)
    y = int(req.get("y", 0) or 0)

    def _mutate(st: dict[str, Any]) -> None:
        kg = _ensure_kings_state(st)
        kg["pos"] = [x, y]

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 41503, proto_schema.encode_by_id(41503, {"suc": 1, "x": x, "y": y}))]


def _handle_21504_kings_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21504, body) if body else {}
    thing_id = int(req.get("thing", 0) or 0)
    state = player_state.load_player(sess.uid)
    bundle = _kings_bundle()
    raw_awards: list[list[int]] = [[200000002, 10000], [200000003, 50]]
    obj_row = bundle["obj"].get(str(thing_id))
    if isinstance(obj_row, dict):
        otype = bundle["obj_type"].get(str(obj_row.get("context", "")))
        if isinstance(otype, dict) and (otype.get("bag") or otype.get("discover_award")):
            raw_awards = list(otype.get("bag") or otype.get("discover_award"))
    hero_row = bundle["hero"].get(str(thing_id))
    if not isinstance(hero_row, dict) and isinstance(bundle["hero"], dict) and bundle["hero"]:
        hero_row = next(iter(bundle["hero"].values()))
    hero_cid = int((hero_row or {}).get("role_id", 12010205) or 12010205)
    kf_row = bundle["fight"].get("1") if isinstance(bundle["fight"], dict) else None
    scale = 0.5 if not isinstance(kf_row, dict) else min(0.8, max(0.4, int(kf_row.get("partner_level", 140) or 140) / 300.0))
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=[hero_cid, 12020805, 12030405],
        fight_type=401,
        battle_id=401215040 + (thing_id % 1000),
        rname=f"王者守卫{thing_id}",
        awards=raw_awards,
        enemy_scale=scale,
    )
    granted: list[tuple[int, int]] = []
    if int(fight_dict.get("result", 0)) == 1:
        def _mutate(st: dict[str, Any]) -> None:
            nonlocal granted
            kg = _ensure_kings_state(st)
            done = [int(x) for x in kg.get("done_events", []) if str(x).isdigit()]
            if thing_id > 0 and thing_id not in done:
                done.append(thing_id)
                kg["done_events"] = done
            granted = _grant_awards(st, raw_awards)

        state = player_state.mutate_player(sess.uid, _mutate)
    kg = state.get("kings") or {}
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 41504, proto_schema.encode_by_id(41504, {"things": _kings_things_list(kg)})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_21505_kings_mod(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21505, body) if body else {}
    mod = max(1, int(req.get("mod", 1) or 1))

    def _mutate(st: dict[str, Any]) -> None:
        kg = _ensure_kings_state(st)
        kg["mod"] = mod

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 41505, proto_schema.encode_by_id(41505, {"mod": mod}))]


def _handle_21506_kings_chapter(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21506, body) if body else {}
    ch = int(req.get("chapter", 0) or 0)
    remove = int(req.get("remove", 0) or 0)
    bundle = _kings_bundle()

    def _mutate(st: dict[str, Any]) -> None:
        kg = _ensure_kings_state(st)
        if 1 <= ch <= 10:
            kg["chapter"] = ch
            ch_cfg = ((bundle["cfg"].get("chapter") or {}).get(str(ch))) or {}
            map_id = int(ch_cfg.get("map", 100 + ch) or (100 + ch))
            kg["mid"] = map_id
            km_row = bundle["map"].get(str(map_id))
            if isinstance(km_row, dict) and isinstance(km_row.get("birth"), list) and len(km_row["birth"]) >= 2:
                kg["pos"] = [int(km_row["birth"][0]), int(km_row["birth"][1])]
            if ch_cfg.get("mod"):
                kg["mod"] = int(ch_cfg["mod"])
            if remove == 1:
                kg["done_events"] = []

    state = player_state.mutate_player(sess.uid, _mutate)
    kg = state.get("kings") or {}
    res_type = 2 if ch > 0 else 1
    return [
        (
            "SEND",
            41506,
            proto_schema.encode_by_id(41506, {"chapter": _kings_chapter_kvs(kg), "day": 30, "type": res_type}),
        )
    ]


def _handle_21507_kings_team(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21507, body) if body else {}
    team_id = max(1, int(req.get("team", 1) or 1))
    state = player_state.load_player(sess.uid)
    return [("SEND", 50005, handlers.encode_team_packet(state, team_id=team_id))]


def _handle_21508_kings_jump_thing(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21508, body) if body else {}
    tid = int(req.get("id", 0) or 0)
    return [("SEND", 41508, proto_schema.encode_by_id(41508, {"id": tid, "suc": 1}))]


def _handle_21509_kings_area_map(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    km = _kings_bundle()["map"]
    lands = sorted({int(v.get("land", 0) or 0) for v in km.values() if isinstance(v, dict) and int(v.get("land", 0) or 0) > 0})
    return [("SEND", 41509, proto_schema.encode_by_id(41509, {"maps": lands or [1, 2, 3, 4, 5]}))]


def _handle_21510_kings_jump_map(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21510, body) if body else {}
    mid = max(1, int(req.get("map_id", 101) or 101))
    km = _kings_bundle()["map"]
    target_mid = mid if str(mid) in km else (100 + mid if str(100 + mid) in km else mid)

    def _mutate(st: dict[str, Any]) -> None:
        kg = _ensure_kings_state(st)
        kg["mid"] = target_mid
        km_row = km.get(str(target_mid))
        if isinstance(km_row, dict) and isinstance(km_row.get("birth"), list) and len(km_row["birth"]) >= 2:
            kg["pos"] = [int(km_row["birth"][0]), int(km_row["birth"][1])]

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 41510, proto_schema.encode_by_id(41510, {"map_id": target_mid, "suc": 1}))]


def _kings_valid_task_ids() -> list[int]:
    task_tbl = (_kings_bundle()["task"].get("task") or {})
    cfg_ids = sorted(int(k) for k in task_tbl.keys() if str(k).isdigit())
    return sorted({1, 2, 3} | set(cfg_ids))


def _kings_active_task_strs(kg: dict[str, Any]) -> list[str]:
    task_tbl = (_kings_bundle()["task"].get("task") or {})
    cur_ch = max(1, min(10, int(kg.get("chapter", 1) or 1)))
    claimed = {int(x) for x in (kg.get("claimed_tasks") or []) if str(x).isdigit()}
    cand = sorted(
        int(r["id"])
        for r in task_tbl.values()
        if isinstance(r, dict)
        and int(r.get("chapter", 0) or 0) == cur_ch
        and int(r.get("type", 0) or 0) == 1
        and int(r.get("id", 0) or 0) >= 1000
    )
    active = next((tid for tid in cand if tid not in claimed), cand[0] if cand else None)
    return [f"{active}#0"] if active else []


def _handle_21511_kings_task_list(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.mutate_player(sess.uid, lambda st: _ensure_kings_state(st))
    kg = state.get("kings") or {}
    return [("SEND", 41511, proto_schema.encode_by_id(41511, {"tasks": _kings_active_task_strs(kg)}))]


def _handle_21512_kings_commit_task(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21512, body) if body else {}
    tid = int(req.get("task_id", 0) or 0)
    ok = False
    awards: list[tuple[int, int]] = []
    bundle = _kings_bundle()
    valid_ids = _kings_valid_task_ids()

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal ok, awards
        kg = _ensure_kings_state(st)
        claimed = [int(x) for x in kg.get("claimed_tasks", []) if str(x).isdigit()]
        if tid in valid_ids and tid not in claimed:
            claimed.append(tid)
            kg["claimed_tasks"] = claimed
            t_row = (bundle["task"].get("task") or {}).get(str(tid))
            raw_aw: list[list[int]] = []
            if isinstance(t_row, dict):
                ch_row = (bundle["cfg"].get("chapter") or {}).get(str(t_row.get("chapter", 1)))
                if isinstance(ch_row, dict) and isinstance(ch_row.get("award"), list):
                    raw_aw = list(ch_row["award"])
            if not raw_aw:
                div1 = bundle["reward"].get("division1")
                if tid not in (1, 2, 3) and isinstance(div1, list) and div1 and isinstance(div1[-1], dict):
                    raw_aw = list(div1[-1].get("award") or [])
            awards = _grant_awards(st, raw_aw or [[200000002, 8000], [200000003, 50]])
            ok = True

    state = player_state.mutate_player(sess.uid, _mutate)
    award_kvs = [{"key": str(c), "value": str(n)} for c, n in awards]
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 41512, proto_schema.encode_by_id(41512, {"task_id": tid, "suc": 1 if ok else 0, "awards": award_kvs})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
    return packets


def _handle_21513_kings_story(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21513, body) if body else {}
    ch = max(1, int(req.get("chapter", 1) or 1))
    bundle = _kings_bundle()
    story_txt = ""
    plot_ch = ((bundle["plot"].get("plot") or {}).get(str(ch))) or {}
    if isinstance(plot_ch, dict) and plot_ch:
        first_line = next(iter(plot_ch.values()))
        if isinstance(first_line, dict):
            story_txt = str(first_line.get("dec") or "")
    if not story_txt:
        st_row = (bundle["task"].get("story") or {}).get(str(ch))
        if isinstance(st_row, dict):
            story_txt = str(st_row.get("dec") or "").strip()
    if not story_txt:
        story_txt = f"第{ch}章王者试炼已开启"
    return [("SEND", 41513, proto_schema.encode_by_id(41513, {"chapter": ch, "story": story_txt}))]


# ---------- 202xx & 203xx: Law & Karma (法则 / 法相) ----------

def _rule_cfg() -> dict[str, Any]:
    return config_loader.get_table("ruleConfig") or {}


def _rule_curr_cfg() -> dict[str, Any]:
    return config_loader.get_table("ruleCurrConfig") or {}


def _rule_level_cfg() -> dict[str, Any]:
    return config_loader.get_table("ruleLevelConfig") or {}


def _rule_power_cfg() -> dict[str, Any]:
    return config_loader.get_table("rulePowerConfig") or {}


def _rule_karma_cfg() -> dict[str, Any]:
    return config_loader.get_table("ruleKarmaConfig") or {}


def _ensure_law_state(st: dict[str, Any]) -> dict[str, Any]:
    lw = st.setdefault("laws", {"items": {}, "karma": {}, "fuse_count": 0})
    if not isinstance(lw.get("items"), dict):
        lw["items"] = {}
    if not isinstance(lw.get("karma"), dict):
        lw["karma"] = {}
    return lw


def _serialize_law_item(law_id: int, entry: dict[str, Any]) -> dict[str, Any]:
    return {
        "uid": str(entry.get("uid", f"law_{law_id}")),
        "lv": int(entry.get("lv", 1) or 1),
        "star": int(entry.get("star", 1) or 1),
        "enable": str(entry.get("enable", "") or ""),
        "id": int(entry.get("id", law_id) or law_id),
        "exp": int(entry.get("exp", 0) or 0),
        "point": int(entry.get("point", 0) or 0),
        "puid": str(entry.get("puid", "") or ""),
    }


def _handle_20201_law_operate(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20201, body) if body else {}
    op = int(req.get("type", 0) or 0)
    law_id = int(req.get("id", 0) or 0)
    num = max(1, int(req.get("num", 1) or 1))
    uid = str(req.get("uid", "") or "")
    will = str(req.get("will", "") or "")

    max_lv = max(1, int(_rule_curr_cfg().get("max_level", 200) or 200))
    rc_row = _rule_cfg().get(str(law_id))

    def _mutate(st: dict[str, Any]) -> None:
        lw = _ensure_law_state(st)
        if law_id <= 0:
            return
        k = str(law_id)
        item = lw["items"].setdefault(
            k,
            {"uid": f"law_{law_id}", "id": law_id, "lv": 1, "star": int((rc_row or {}).get("star", 1) or 1), "enable": "", "exp": 0, "point": 0, "puid": ""},
        )
        if op == 1:
            item["lv"] = max(1, int(item.get("lv", 1) or 1))
        elif op == 2:
            new_lv = min(max_lv, int(item.get("lv", 1) or 1) + num)
            item["lv"] = new_lv
            lv_row = _rule_level_cfg().get(str(new_lv))
            if isinstance(lv_row, dict):
                item["exp"] = int(lv_row.get("exp_add", item.get("exp", 0)) or 0)
        elif op == 3:
            item["star"] = min(15, int(item.get("star", 1) or 1) + 1)
        elif op == 4:
            item["enable"] = will or "1_1"
        elif op == 5:
            item["puid"] = "" if (not uid or uid == "0") else uid

    state = player_state.mutate_player(sess.uid, _mutate)
    lw = _ensure_law_state(state)
    if law_id > 0 and str(law_id) in lw["items"]:
        out = [_serialize_law_item(law_id, lw["items"][str(law_id)])]
    else:
        out = [_serialize_law_item(int(k), v) for k, v in lw["items"].items() if k.isdigit()]
    return [("SEND", 40201, proto_schema.encode_by_id(40201, {"data": out}))]


def _handle_20203_law_fuse(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20203, body) if body else {}
    is_all = int(req.get("is_all", 0) or 0)
    awards: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards
        lw = _ensure_law_state(st)
        lw["fuse_count"] = int(lw.get("fuse_count", 0) or 0) + (5 if is_all else 1)
        awards = _grant_awards(st, [[200000002, 5000 if is_all else 1000]])

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 40203, proto_schema.encode_by_id(40203, {"type": 1})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
    return packets


def _handle_20204_law_fuse_data(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.mutate_player(sess.uid, lambda st: _ensure_law_state(st))
    cnt = int((state.get("laws") or {}).get("fuse_count", 0) or 0)
    return [("SEND", 40204, proto_schema.encode_by_id(40204, {"info": f"1_{cnt}"}))]


def _handle_20205_law_back(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20205, body) if body else {}
    law_id = int(req.get("id", 0) or 0)
    awards: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards
        lw = _ensure_law_state(st)
        k = str(law_id)
        if k in lw["items"]:
            old_lv = int(lw["items"][k].get("lv", 1) or 1)
            lw["items"][k]["lv"] = 1
            lw["items"][k]["star"] = 1
            lw["items"][k]["enable"] = ""
            lw["items"][k]["exp"] = 0
            if old_lv > 1:
                pwr_row = _rule_power_cfg().get(str(min(old_lv, 9)))
                ret_aw = (pwr_row or {}).get("return_1001") if isinstance(pwr_row, dict) else None
                if isinstance(ret_aw, list) and ret_aw:
                    awards = _grant_awards(st, ret_aw)
                else:
                    awards = _grant_awards(st, [[200000002, (old_lv - 1) * 1000]])

    state = player_state.mutate_player(sess.uid, _mutate)
    lw = _ensure_law_state(state)
    aw_str = ",".join(f"{c}_{n}" for c, n in awards)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 40205, proto_schema.encode_by_id(40205, {"awards": aw_str})),
    ]
    if str(law_id) in lw["items"]:
        packets.append(("SEND", 40201, proto_schema.encode_by_id(40201, {"data": [_serialize_law_item(law_id, lw["items"][str(law_id)])]})))
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
    return packets


def _handle_20301_law_item_prop(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20301, body) if body else {}
    cid = int(req.get("cid", 0) or 0)
    rc_row = _rule_cfg().get(str(cid))
    base_attr = rc_row.get("base_attr") if isinstance(rc_row, dict) else None
    if isinstance(base_attr, dict) and base_attr:
        props = [{"key": str(k), "value": str(v)} for k, v in base_attr.items()]
    else:
        props = [
            {"key": "1001", "value": "5000"},
            {"key": "1002", "value": "500"},
            {"key": "1003", "value": "300"},
        ]
    return [("SEND", 40301, proto_schema.encode_by_id(40301, {"cid": cid, "props": props}))]


def _handle_20302_law_faxiang_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20302, body) if body else {}
    cid = int(req.get("cid", 0) or 0)
    state = player_state.mutate_player(sess.uid, lambda st: _ensure_law_state(st))
    kmap = ((state.get("laws") or {}).get("karma") or {}).get(str(cid)) or {}
    infos = [{"key": str(k), "value": str(v)} for k, v in kmap.items()]
    return [("SEND", 40302, proto_schema.encode_by_id(40302, {"cid": cid, "infos": infos}))]


def _handle_20303_law_faxiang_up(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20303, body) if body else {}
    cid = int(req.get("cid", 0) or 0)
    law_id = int(req.get("law_id", 0) or 0)
    new_lv = 0
    rk_row = _rule_karma_cfg().get(str(law_id))
    max_q = int((rk_row or {}).get("quality", 10) or 10)

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal new_lv
        lw = _ensure_law_state(st)
        kmap = lw["karma"].setdefault(str(cid), {})
        cur = int(kmap.get(str(law_id), -1))
        new_lv = 0 if cur < 0 else min(max(10, max_q), cur + 1)
        kmap[str(law_id)] = new_lv

    player_state.mutate_player(sess.uid, _mutate)
    return [
        (
            "SEND",
            40303,
            proto_schema.encode_by_id(40303, {"cid": cid, "info": {"key": str(law_id), "value": str(new_lv)}}),
        )
    ]


# ---------- 210xx & 211xx: Magical (灵器/法宝) ----------

def _magical_cfg() -> dict[str, Any]:
    return config_loader.get_table("magicalpowerConfig") or {}


def _magical_collection_cfg() -> dict[str, Any]:
    return config_loader.get_table("MagicWeaponCollectionConfig") or {}


def _ensure_magical_state(st: dict[str, Any]) -> dict[str, Any]:
    mg = st.setdefault("magical", {"items": {}, "mounts": {}, "suits": {}, "first_award": False})
    for k in ("items", "mounts", "suits"):
        if not isinstance(mg.get(k), dict):
            mg[k] = {}
    return mg


def _build_41101_payload(st: dict[str, Any], partner_uid: str) -> dict[str, Any]:
    mg = _ensure_magical_state(st)
    mounts = mg["mounts"].get(partner_uid) or {}
    m_parts = [f"{hole}_{muid}" for hole, muid in sorted(mounts.items()) if muid]
    suit_id = str(mg["suits"].get(partner_uid, "") or "")
    # Consult MagicWeaponCollectionConfig collection tier attribute table
    coll_attr = (_magical_collection_cfg().get("attribute") or {}).get(str(min(7, len(mg["items"]))))
    if not suit_id and isinstance(coll_attr, dict):
        suit_id = ""
    return {
        "uid": partner_uid,
        "magical_list": ",".join(m_parts),
        "suit_id": suit_id,
        "suit_list": suit_id,
    }


def _handle_21001_magical_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21001, body) if body else {}
    uid = str(req.get("uid", "") or "mag_1")
    type_num = int(req.get("type_num", 1) or 1)
    lv = 1

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal lv
        mg = _ensure_magical_state(st)
        it = mg["items"].setdefault(uid, {"uid": uid, "lv": 1, "star": 1})
        if type_num in (1, 2):
            it["lv"] = min(200, int(it.get("lv", 1) or 1) + (5 if type_num == 2 else 1))
        lv = int(it["lv"])

    player_state.mutate_player(sess.uid, _mutate)
    power_row = (_magical_cfg().get("power") or {}).get(uid)
    base_attr = power_row.get("attribute_base") if isinstance(power_row, dict) else None
    if isinstance(base_attr, dict) and base_attr:
        hp = int(base_attr.get("1001", 500) or 500)
        atk = int(base_attr.get("1002", 50) or 50)
        props_kv = [{"key": "1001", "value": lv * hp}, {"key": "1002", "value": lv * atk}]
        add_kv = [{"key": "1001", "value": hp}, {"key": "1002", "value": atk}]
        combat = lv * (hp // 10 + atk)
    else:
        props_kv = [{"key": "1001", "value": lv * 500}, {"key": "1002", "value": lv * 50}]
        add_kv = [{"key": "1001", "value": 500}, {"key": "1002", "value": 50}]
        combat = lv * 1000
    return [
        (
            "SEND",
            41001,
            proto_schema.encode_by_id(
                41001,
                {
                    "type": type_num,
                    "property": props_kv,
                    "addProperty": add_kv,
                    "uid": uid,
                    "props": [{"key": "1001", "value": props_kv[0]["value"], "value1": add_kv[0]["value"]}],
                    "combat": combat,
                },
            ),
        )
    ]


def _handle_21002_magical_fen(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21002, body) if body else {}
    equips = [x.strip() for x in str(req.get("equips", "") or "").split(",") if x.strip()]
    req_type = int(req.get("type", 1) or 1)
    awards: list[tuple[int, int]] = []
    mp_cfg = _magical_cfg()
    back_tbl = mp_cfg.get("backPower") or {}
    power_tbl = mp_cfg.get("power") or {}

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards
        mg = _ensure_magical_state(st)
        removed = 0
        raw_aw: list[list[int]] = []
        for eid in equips:
            it = mg["items"].pop(eid, None)
            if it is not None:
                removed += 1
            bp_row = back_tbl.get(eid) or (power_tbl.get(eid) if eid in power_tbl else None)
            if eid in back_tbl and isinstance(bp_row, dict) and int(bp_row.get("cid", 0) or 0) > 0:
                raw_aw.append([int(bp_row["cid"]), 1])
            elif isinstance(it, dict) and str(it.get("cid", "")) in back_tbl:
                cid_out = int(back_tbl[str(it["cid"])].get("cid", 0) or 0)
                if cid_out > 0:
                    raw_aw.append([cid_out, 1])
        cnt = max(1, removed) if equips else 0
        if cnt > 0:
            raw_aw.append([200000002, cnt * 2000])
            awards = _grant_awards(st, raw_aw)

    state = player_state.mutate_player(sess.uid, _mutate)
    mat_kvs = [{"key": str(c), "value": str(n)} for c, n in awards]
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 41002, proto_schema.encode_by_id(41002, {"type": req_type, "material": mat_kvs})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
    return packets


def _handle_21003_magical_up_star(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21003, body) if body else {}
    uid = str(req.get("uid", "") or "")
    ok = False

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal ok
        if not uid:
            return
        mg = _ensure_magical_state(st)
        it = mg["items"].setdefault(uid, {"uid": uid, "lv": 1, "star": 1})
        if int(it.get("star", 1) or 1) < 10:
            it["star"] = int(it.get("star", 1) or 1) + 1
            ok = True

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 41003, proto_schema.encode_by_id(41003, {"suc": 1 if ok else 0}))]


def _handle_21004_magical_inherit(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21004, body) if body else {}
    main_uid = str(req.get("main_uid", "") or "")
    child_uid = str(req.get("child_uid", "") or "")
    ok = False

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal ok
        if not main_uid or not child_uid or main_uid == child_uid:
            return
        mg = _ensure_magical_state(st)
        m_it = mg["items"].setdefault(main_uid, {"uid": main_uid, "lv": 1, "star": 1})
        c_it = mg["items"].setdefault(child_uid, {"uid": child_uid, "lv": 1, "star": 1})
        m_it["lv"], c_it["lv"] = int(c_it.get("lv", 1) or 1), int(m_it.get("lv", 1) or 1)
        m_it["star"], c_it["star"] = int(c_it.get("star", 1) or 1), int(m_it.get("star", 1) or 1)
        ok = True

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 41004, proto_schema.encode_by_id(41004, {"suc": 1 if ok else 0}))]


def _handle_21101_magical_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21101, body) if body else {}
    uid = str(req.get("uid", "") or "")
    state = player_state.mutate_player(sess.uid, lambda st: _ensure_magical_state(st))
    return [("SEND", 41101, proto_schema.encode_by_id(41101, _build_41101_payload(state, uid)))]


def _handle_21102_magical_suit(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21102, body) if body else {}
    uid = str(req.get("uid", "") or "")
    suit_id = int(req.get("suit_id", 0) or 0)

    def _mutate(st: dict[str, Any]) -> None:
        mg = _ensure_magical_state(st)
        if uid:
            mg["suits"][uid] = suit_id

    state = player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 41101, proto_schema.encode_by_id(41101, _build_41101_payload(state, uid)))]


def _handle_21103_magical_mount(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21103, body) if body else {}
    uid = str(req.get("uid", "") or "")
    mag_uid = str(req.get("magical_uid", "") or "")
    hole = max(1, int(req.get("hole", 1) or 1))
    req_type = int(req.get("type", 1) or 1)

    def _mutate(st: dict[str, Any]) -> None:
        mg = _ensure_magical_state(st)
        if not uid:
            return
        pm = mg["mounts"].setdefault(uid, {})
        if req_type == 1 and mag_uid:
            pm[str(hole)] = mag_uid
        else:
            pm.pop(str(hole), None)

    state = player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 41101, proto_schema.encode_by_id(41101, _build_41101_payload(state, uid)))]


def _handle_21104_magical_first_award(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    awards: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards
        mg = _ensure_magical_state(st)
        if not mg.get("first_award"):
            mg["first_award"] = True
            awards = _grant_awards(st, [[200000002, 10000], [200000003, 100]])

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
    packets.append(("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 21104, "success": 1 if awards else 0})))
    return packets


# ---------- 216xx: Gubao (古宝展示/卸下) ----------

def _ensure_gubao_state(st: dict[str, Any]) -> dict[str, Any]:
    gb = st.setdefault("gubao", {})
    if not isinstance(gb, dict):
        gb = {}
        st["gubao"] = gb
    return gb


def _gubao_list(gb: dict[str, Any]) -> list[dict[str, int]]:
    out: list[dict[str, int]] = []
    if not isinstance(gb, dict):
        return out
    for k, v in gb.items():
        if isinstance(v, dict):
            code_val = _safe_int(v.get("code"), _safe_int(k, 0))
            if code_val <= 0:
                continue
            out.append({
                "code": code_val,
                "perfect": _safe_int(v.get("perfect"), 100) or 100,
                "hole": max(0, _safe_int(v.get("hole"), 0)),
            })
    return out


def _handle_21601_gubao_dress(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21601, body) if body else {}
    code = _safe_int(req.get("code"), 0)
    hole = max(1, _safe_int(req.get("hole"), 1))
    pre_st = player_state.load_player(sess.uid)
    pre_gb = _ensure_gubao_state(pre_st)
    if code <= 0 or (code not in (1, 2, 175000100, 175000200) and str(code) not in pre_gb):
        return [("SEND", 41601, proto_schema.encode_by_id(41601, {"gb_list": _gubao_list(pre_gb)}))]

    def _mutate(st: dict[str, Any]) -> None:
        gb = _ensure_gubao_state(st)
        for v in gb.values():
            if isinstance(v, dict) and _safe_int(v.get("hole"), 0) == hole:
                v["hole"] = 0
        entry = gb.get(str(code))
        if not isinstance(entry, dict):
            entry = {"code": code, "perfect": 100, "hole": 0}
            gb[str(code)] = entry
        entry["hole"] = hole

    state = player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 41601, proto_schema.encode_by_id(41601, {"gb_list": _gubao_list(_ensure_gubao_state(state))}))]


def _handle_21602_gubao_vail(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21602, body) if body else {}
    code = _safe_int(req.get("code"), 0)
    pre_st = player_state.load_player(sess.uid)
    pre_gb = _ensure_gubao_state(pre_st)
    if str(code) not in pre_gb or not isinstance(pre_gb.get(str(code)), dict):
        return [("SEND", 41601, proto_schema.encode_by_id(41601, {"gb_list": _gubao_list(pre_gb)}))]

    def _mutate(st: dict[str, Any]) -> None:
        gb = _ensure_gubao_state(st)
        if isinstance(gb.get(str(code)), dict):
            gb[str(code)]["hole"] = 0

    state = player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 41601, proto_schema.encode_by_id(41601, {"gb_list": _gubao_list(_ensure_gubao_state(state))}))]


# ---------- 218xx: Fashion (异兽时装系统) ----------

def _fashion_cfg() -> dict[str, Any]:
    return config_loader.get_table("FashionConfig") or {}


def _ensure_fashion_state(st: dict[str, Any]) -> dict[str, Any]:
    fs = st.setdefault("fashions", {})
    if not isinstance(fs, dict):
        fs = {}
        st["fashions"] = fs
    return fs


def _serialize_fashion_items(fs: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not isinstance(fs, dict):
        return out
    for k, v in fs.items():
        if not isinstance(v, dict):
            continue
        cid = _safe_int(v.get("cid"), _safe_int(k, 0))
        if cid <= 0:
            continue
        out.append({
            "action": 0,
            "uid": str(v.get("uid", f"fashion_{cid}")),
            "cid": cid,
            "count": 1,
            "level": max(1, _safe_int(v.get("level"), 1)),
            "cuid": str(v.get("cuid", "") or ""),
            "type": 180,
            "star": max(1, _safe_int(v.get("star"), 1)),
            "is_lock": 1 if _safe_int(v.get("is_lock"), 1) else 0,
        })
    return out


def _fashion_reply(state: dict[str, Any], msg_id: int, ok: bool, awards: list[tuple[int, int]] | None = None) -> list[tuple[str, int, bytes]]:
    fs = _ensure_fashion_state(state)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 41801, proto_schema.encode_by_id(41801, {"items": _serialize_fashion_items(fs)})),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": msg_id, "success": 1 if ok else 0})),
    ]
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
    return packets


def _handle_21801_fashion_lock(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21801, body) if body else {}
    same_id = _safe_int(req.get("same_id"), 0)
    if same_id <= 0:
        return _fashion_reply(player_state.load_player(sess.uid), 21801, False)
    ok = False
    f_tbl = _fashion_cfg()
    f_up = f_tbl.get("fashion_up") or {}
    f_cfg = f_tbl.get("fashion_config") or {}

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal ok
        fs = _ensure_fashion_state(st)
        cfg_cid = _safe_int(f"{same_id}01", 0)
        if str(cfg_cid) in f_up or str(same_id) in f_cfg:
            cid = cfg_cid
            unlock_item = (f_cfg.get(str(same_id)) or {}).get("unlock_item") if isinstance(f_cfg.get(str(same_id)), dict) else None
            if isinstance(unlock_item, list) and len(unlock_item) >= 2:
                ucid, ucnt = _safe_int(unlock_item[0], 0), _safe_int(unlock_item[1], 0)
                if ucid > 0 and ucnt > 0 and player_state.get_item_count(st, ucid) >= ucnt:
                    player_state.consume_item(st, ucid, ucnt)
        else:
            cid = same_id + 1 if same_id % 10 == 0 else same_id
        fs.setdefault(str(cid), {"uid": f"fashion_{cid}", "cid": cid, "star": 1, "level": 1, "cuid": "", "is_lock": 1})
        ok = True

    state = player_state.mutate_player(sess.uid, _mutate)
    return _fashion_reply(state, 21801, ok)


def _handle_21802_fashion_up(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21802, body) if body else {}
    code = _safe_int(req.get("code"), 0)
    uid = str(req.get("uid", "") or "")
    if code <= 0 or not uid:
        return _fashion_reply(player_state.load_player(sess.uid), 21802, False)
    ok = False

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal ok
        fs = _ensure_fashion_state(st)
        entry = fs.get(str(code))
        if not isinstance(entry, dict):
            entry = {"uid": f"fashion_{code}", "cid": code, "star": 1, "level": 1, "cuid": "", "is_lock": 1}
            fs[str(code)] = entry
        entry["cuid"] = uid
        ok = True

    state = player_state.mutate_player(sess.uid, _mutate)
    return _fashion_reply(state, 21802, ok)


def _handle_21803_fashion_down(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21803, body) if body else {}
    code = _safe_int(req.get("code"), 0)
    pre_st = player_state.load_player(sess.uid)
    pre_fs = _ensure_fashion_state(pre_st)
    if str(code) not in pre_fs or not isinstance(pre_fs.get(str(code)), dict):
        return _fashion_reply(pre_st, 21803, False)
    ok = False

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal ok
        fs = _ensure_fashion_state(st)
        if isinstance(fs.get(str(code)), dict):
            fs[str(code)]["cuid"] = ""
            ok = True

    state = player_state.mutate_player(sess.uid, _mutate)
    return _fashion_reply(state, 21803, ok)


def _handle_21804_fashion_up_star(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21804, body) if body else {}
    code = _safe_int(req.get("code"), 0)
    if code <= 0:
        return _fashion_reply(player_state.load_player(sess.uid), 21804, False)
    ok = False
    f_up = _fashion_cfg().get("fashion_up") or {}

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal ok
        fs = _ensure_fashion_state(st)
        entry = fs.get(str(code))
        if not isinstance(entry, dict):
            entry = {"uid": f"fashion_{code}", "cid": code, "star": 1, "level": 1, "cuid": "", "is_lock": 1}
        cur_cid = _safe_int(entry.get("cid"), code) or code
        cur_star = max(1, _safe_int(entry.get("star"), 1))
        up_row = f_up.get(str(cur_cid))
        if isinstance(up_row, dict):
            next_cid = _safe_int(up_row.get("next_id"), 0)
            if next_cid > 0:
                fs.pop(str(code), None)
                entry["star"] = cur_star + 1
                entry["cid"] = next_cid
                fs[str(next_cid)] = entry
                ok = True
                return
        if cur_star < 5:
            new_star = cur_star + 1
            base_same = (cur_cid // 10) * 10
            new_cid = base_same + new_star
            fs.pop(str(code), None)
            entry["star"] = new_star
            entry["cid"] = new_cid
            fs[str(new_cid)] = entry
            ok = True

    state = player_state.mutate_player(sess.uid, _mutate)
    return _fashion_reply(state, 21804, ok)


def _handle_21805_fashion_open(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21805, body) if body else {}
    code = _safe_int(req.get("code"), 0)
    is_open = _safe_int(req.get("is_open"), 1)
    if code <= 0:
        return _fashion_reply(player_state.load_player(sess.uid), 21805, False)
    ok = False

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal ok
        if code <= 0:
            return
        fs = _ensure_fashion_state(st)
        entry = fs.get(str(code))
        if not isinstance(entry, dict):
            # Also locate by 7-digit same_id prefix
            pfx = str(code)[:7]
            for v in fs.values():
                if isinstance(v, dict) and str(v.get("cid", "")).startswith(pfx):
                    entry = v
                    break
        if not isinstance(entry, dict):
            entry = fs.setdefault(str(code), {"uid": f"fashion_{code}", "cid": code, "star": 1, "level": 1, "cuid": "", "is_lock": 1})
        entry["is_lock"] = 1 if is_open else 0
        ok = True

    state = player_state.mutate_player(sess.uid, _mutate)
    return _fashion_reply(state, 21805, ok)


def _handle_21806_fashion_reset(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21806, body) if body else {}
    code = int(req.get("code", 0) or 0)
    ok = False
    awards: list[tuple[int, int]] = []
    f_up = _fashion_cfg().get("fashion_up") or {}

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal ok, awards
        fs = _ensure_fashion_state(st)
        key_hit = str(code) if str(code) in fs else None
        if key_hit is None and code > 0:
            pfx = str(code)[:7]
            for k, v in fs.items():
                if isinstance(v, dict) and str(v.get("cid", "")).startswith(pfx):
                    key_hit = k
                    break
        entry = fs.get(key_hit) if key_hit else None
        if isinstance(entry, dict) and int(entry.get("star", 1) or 1) > 1:
            refund_steps = int(entry["star"]) - 1
            cur_cid = int(entry.get("cid", code) or code)
            up_row = f_up.get(str(cur_cid))
            if isinstance(up_row, dict) and int(up_row.get("same_id", 0) or 0) > 0:
                base_same_id = int(up_row["same_id"])
                new_cid = int(f"{base_same_id}01") if f"{base_same_id}01" in f_up else (cur_cid // 10) * 10 + 1
            else:
                new_cid = (cur_cid // 10) * 10 + 1
            fs.pop(key_hit, None)
            entry["star"] = 1
            entry["cid"] = new_cid
            fs[str(new_cid)] = entry
            raw_refund: list[list[int]] = [[200000002, refund_steps * 5000]]
            if isinstance(up_row, dict) and isinstance(up_row.get("rising_star"), dict):
                for mat in up_row["rising_star"].values():
                    if isinstance(mat, list) and len(mat) >= 2:
                        raw_refund.append([int(mat[0]), int(mat[1])])
            awards = _grant_awards(st, raw_refund)
            ok = True

    state = player_state.mutate_player(sess.uid, _mutate)
    return _fashion_reply(state, 21806, ok, awards)


# ---------- 219xx: YuShe (异兽装备/预设编队方案) ----------

def _ensure_yushe_state(st: dict[str, Any]) -> dict[str, Any]:
    ys = st.setdefault("yushe", {"index": 1, "slots": {}})
    if not isinstance(ys.get("slots"), dict):
        ys["slots"] = {}
    return ys


def _serialize_yushe_slots(ys: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for k in sorted(ys["slots"].keys(), key=lambda x: int(x) if x.isdigit() else 999):
        slot = ys["slots"][k]
        if isinstance(slot, dict):
            out.append({
                "uid": str(slot.get("uid", "") or ""),
                "equip_list": list(slot.get("equip_list") or []),
                "card_list": list(slot.get("card_list") or []),
                "beast_list": list(slot.get("beast_list") or []),
            })
    return out


def _handle_21901_yushe_action(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21901, body) if body else {}
    idx = max(1, int(req.get("index", 1) or 1))
    raw_info = req.get("info")
    info_list = raw_info if isinstance(raw_info, list) else ([raw_info] if isinstance(raw_info, dict) else [])

    def _mutate(st: dict[str, Any]) -> None:
        ys = _ensure_yushe_state(st)
        ys["index"] = idx
        primary = info_list[0] if info_list and isinstance(info_list[0], dict) else {}
        ys["slots"][str(idx)] = {
            "uid": str(primary.get("uid", "") or ""),
            "equip_list": [{"key": str(x.get("key", "")), "value": str(x.get("value", ""))} for x in (primary.get("equip_list") or []) if isinstance(x, dict)],
            "card_list": [{"key": str(x.get("key", "")), "value": str(x.get("value", ""))} for x in (primary.get("card_list") or []) if isinstance(x, dict)],
            "beast_list": [{"key": str(x.get("key", "")), "value": str(x.get("value", ""))} for x in (primary.get("beast_list") or []) if isinstance(x, dict)],
        }

    state = player_state.mutate_player(sess.uid, _mutate)
    ys = _ensure_yushe_state(state)
    return [
        ("SEND", 41901, proto_schema.encode_by_id(41901, {"yushe_info": _serialize_yushe_slots(ys), "index": idx})),
    ]


def _handle_21902_yushe_save(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21902, body) if body else {}
    idx = max(1, int(req.get("index", 1) or 1))

    def _mutate(st: dict[str, Any]) -> None:
        ys = _ensure_yushe_state(st)
        ys["index"] = idx

    state = player_state.mutate_player(sess.uid, _mutate)
    ys = _ensure_yushe_state(state)
    return [
        ("SEND", 41901, proto_schema.encode_by_id(41901, {"yushe_info": _serialize_yushe_slots(ys), "index": idx})),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 21902, "success": 1})),
    ]


# ---------- 205xx: Friend Fighting (好友约战房间/选人/选宝/编队/开战) ----------

def _ensure_ff_state(st: dict[str, Any]) -> dict[str, Any]:
    ff = st.get("friend_fighting")
    if not isinstance(ff, dict):
        ff = {
            "room": 1001,
            "ready": 0,
            "landlord": 1,
            "role_my": ["12010205", "12020805", "12030405"],
            "role_he": ["12011405", "12020805", "12030405"],
            "treasure": "0_0",
        }
        st["friend_fighting"] = ff
    ff.setdefault("room", 1001)
    ff.setdefault("ready", 0)
    ff.setdefault("landlord", 1)
    if not isinstance(ff.get("role_my"), list):
        ff["role_my"] = ["12010205", "12020805", "12030405"]
    else:
        ff["role_my"] = [str(x) for x in ff["role_my"] if str(x).strip()][:5]
    if not isinstance(ff.get("role_he"), list):
        ff["role_he"] = ["12011405", "12020805", "12030405"]
    else:
        ff["role_he"] = [str(x) for x in ff["role_he"] if str(x).strip()][:5]
    ff.setdefault("treasure", "0_0")
    return ff


def _ff_player_info_str(meta: dict[str, Any]) -> str:
    return f"{meta['head']}_{meta['name']}_{meta['level']}_{meta['player_id']}"


def _handle_20502_ff_new_room(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    room_id = 1001

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal room_id
        ff = _ensure_ff_state(st)
        room_id = max(1001, _safe_int(ff.get("room"), 1001) or 1001)
        ff["room"] = room_id
        ff["ready"] = 0
        ff["landlord"] = 1

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 40502, proto_schema.encode_by_id(40502, {"room": room_id}))]


def _handle_20503_ff_room_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20503, body) if body else {}
    state = player_state.load_player(sess.uid)
    ff = _ensure_ff_state(state)
    meta = _role_meta(state)
    room_id = _safe_int(req.get("room"), _safe_int(ff.get("room"), 1001) or 1001) or 1001
    pinfo = _ff_player_info_str(meta)
    return [
        (
            "SEND",
            40503,
            proto_schema.encode_by_id(
                40503,
                {
                    "room": room_id,
                    "ready": _safe_int(ff.get("ready"), 0),
                    "player_info": pinfo,
                    "fight_info": "",
                    "landlord": _safe_int(ff.get("landlord"), 1) or 1,
                    "time": int(time.time()),
                },
            ),
        )
    ]


def _handle_20504_ff_add_room(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20504, body) if body else {}
    room_id = _safe_int(req.get("room"), 1001) or 1001
    state = player_state.load_player(sess.uid)
    meta = _role_meta(state)
    return [
        (
            "SEND",
            40504,
            proto_schema.encode_by_id(40504, {"room": room_id, "player_info": _ff_player_info_str(meta)}),
        )
    ]


def _handle_20505_ff_add_rooms(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20505, body) if body else {}
    room_id = _safe_int(req.get("room"), 1001) or 1001
    req_type = _safe_int(req.get("type"), 1) or 1
    return [
        (
            "SEND",
            40505,
            proto_schema.encode_by_id(40505, {"room": room_id, "landlord": "1", "type": req_type}),
        )
    ]


def _handle_20506_ff_room_operation(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20506, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    landlord = _safe_int(req.get("landlord"), 1) or 1

    def _mutate(st: dict[str, Any]) -> None:
        ff = _ensure_ff_state(st)
        ff["ready"] = 1 if req_type == 1 else 0

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 40506, proto_schema.encode_by_id(40506, {"type": req_type, "landlord": landlord}))]


def _handle_20507_ff_list(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    rob1 = _king_robot_entry(1)
    rob2 = _king_robot_entry(2)
    h1 = _safe_int(rob1.get("res_id"), 60001312) or 60001312
    lv1 = _safe_int(rob1.get("level"), 120) or 120
    h2 = _safe_int(rob2.get("res_id"), 60001312) or 60001312
    lv2 = _safe_int(rob2.get("level"), 115) or 115
    pinfo = f"{h1}_太清道尊_{lv1}_ff_rob_1#{h2}_青莲剑仙_{lv2}_ff_rob_2"
    return [("SEND", 40507, proto_schema.encode_by_id(40507, {"player_info": pinfo}))]


def _handle_20508_ff_add_room_too(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20508, body) if body else {}
    room_id = _safe_int(req.get("room"), 1001) or 1001
    state = player_state.load_player(sess.uid)
    meta = _role_meta(state)
    return [
        (
            "SEND",
            40508,
            proto_schema.encode_by_id(40508, {"room": room_id, "player_info": _ff_player_info_str(meta)}),
        )
    ]


def _handle_20509_ff_room_list(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    meta = _role_meta(state)
    return [("SEND", 40509, proto_schema.encode_by_id(40509, {"player_info": _ff_player_info_str(meta)}))]


def _handle_20510_ff_fighting(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20510, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    state = player_state.load_player(sess.uid)
    ff = _ensure_ff_state(state)
    sel = "_".join(str(x) for x in (ff.get("role_my") or ["12010205", "12020805", "12030405"]))
    return [
        (
            "SEND",
            40510,
            proto_schema.encode_by_id(
                40510,
                {
                    "type": req_type,
                    "time": int(time.time()) + 60,
                    "vo_list": [],
                    "select_role": sel,
                    "sq_list": [],
                },
            ),
        )
    ]


def _handle_20511_ff_select_role(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20511, body) if body else {}
    rid = str(req.get("id") or "").strip()
    if not rid:
        state = player_state.load_player(sess.uid)
        ff = _ensure_ff_state(state)
        my_s = "_".join(str(x) for x in (ff.get("role_my") or ["12010205"]))
        he_s = "_".join(str(x) for x in (ff.get("role_he") or ["12011405"]))
        return [("SEND", 40511, proto_schema.encode_by_id(40511, {"roleMy": my_s, "roleHe": he_s}))]

    def _mutate(st: dict[str, Any]) -> None:
        ff = _ensure_ff_state(st)
        arr = [str(x) for x in (ff.get("role_my") or [])]
        if rid not in arr:
            arr.append(rid)
        ff["role_my"] = arr[:5]

    state = player_state.mutate_player(sess.uid, _mutate)
    ff = _ensure_ff_state(state)
    my_s = "_".join(str(x) for x in (ff.get("role_my") or ["12010205"]))
    he_s = "_".join(str(x) for x in (ff.get("role_he") or ["12011405"]))
    return [("SEND", 40511, proto_schema.encode_by_id(40511, {"roleMy": my_s, "roleHe": he_s}))]


def _handle_20512_ff_select_treasure(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20512, body) if body else {}
    tr = str(req.get("treasure") or "").strip()
    if not tr:
        state = player_state.load_player(sess.uid)
        ff = _ensure_ff_state(state)
        cur_tr = str(ff.get("treasure") or "0_0")
        return [("SEND", 40512, proto_schema.encode_by_id(40512, {"treasure": cur_tr}))]
    tr = tr[:64]

    def _mutate(st: dict[str, Any]) -> None:
        ff = _ensure_ff_state(st)
        ff["treasure"] = tr

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 40512, proto_schema.encode_by_id(40512, {"treasure": tr}))]


def _handle_20513_ff_team(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20513, body) if body else {}
    req_type = _safe_int(req.get("type"), 1) or 1
    return [("SEND", 40513, proto_schema.encode_by_id(40513, {"type": req_type}))]


def _handle_20514_ff_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20514, body) if body else {}
    room_id = _safe_int(req.get("room"), 1001) or 1001
    state = player_state.load_player(sess.uid)
    ff = _ensure_ff_state(state)
    he_cids = [int(x) for x in (ff.get("role_he") or []) if _is_ascii_digits(str(x)) and int(x) > 0]
    if not he_cids:
        he_cids = [12011405, 12020805, 12030405]
    _ = (_nws_cfg().get("fight_id") or {}).get("2")
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=he_cids,
        fight_type=433,
        battle_id=433020514 + (room_id % 1000),
        rname="好友切磋约战",
        awards=[],
        enemy_scale=0.6,
    )
    return [("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict))]


# ---------- 217xx: KaoGu (考古探索) ----------

def _ensure_kaogu_state(st: dict[str, Any]) -> dict[str, Any]:
    today = time.strftime("%Y-%m-%d")
    kg = st.setdefault(
        "kaogu",
        {
            "level": 1,
            "exp": 0,
            "score": 0,
            "fatigue": 100,
            "use_fatigue_cnt": 3,
            "daily_date": today,
            "occupy": {},
            "bag": [{"code": 175000100, "perfect": 100, "hole": 0}],
            "cost_choose": {},
        },
    )
    if not isinstance(kg.get("occupy"), dict):
        kg["occupy"] = {}
    if not isinstance(kg.get("bag"), list):
        kg["bag"] = [{"code": 175000100, "perfect": 100, "hole": 0}]
    kg.setdefault("exp", 0)
    kg.setdefault("score", 0)
    kg.setdefault("fatigue", 100)
    if kg.get("daily_date") != today:
        kg["daily_date"] = today
        kg["use_fatigue_cnt"] = 3
    kg.setdefault("use_fatigue_cnt", 3)
    return kg


def _kaogu_base_info_pkt(kg: dict[str, Any]) -> tuple[str, int, bytes]:
    cost_choose = kg.get("cost_choose") or {}
    cost_list = [
        {"key": int(k), "value": int(v)}
        for k, v in cost_choose.items()
        if str(k).isdigit() and str(v).isdigit()
    ]
    return (
        "SEND",
        41703,
        proto_schema.encode_by_id(
            41703,
            {
                "level": int(kg.get("level", 1) or 1),
                "exp": int(kg.get("exp", 0) or 0),
                "score": int(kg.get("score", 0) or 0),
                "fatigue": int(kg.get("fatigue", 100) or 100),
                "use_fatigue_cnt": int(kg.get("use_fatigue_cnt", 0) or 0),
                "cost_list": cost_list,
                "ct_id": 1,
            },
        ),
    )


def _kaogu_area_kvs(state: dict[str, Any], kg: dict[str, Any]) -> list[dict[str, str]]:
    meta = _role_meta(state)
    occ = kg.get("occupy") or {}
    now = int(time.time())
    out: list[dict[str, str]] = []
    for match in (1, 2, 3):
        m_occ = occ.get(str(match))
        for slot in range(1, 7):
            pos = (match - 1) * 6 + slot
            e = (
                occ.get(f"{match}_{slot}")
                or occ.get(f"{match}_{pos}")
                or (m_occ if slot == 1 and isinstance(m_occ, dict) else None)
            )
            if isinstance(e, dict):
                val = f"{e.get('team', 1)}#{e.get('code', 12010205)}#{meta['player_id']}#{meta['name']}#{meta['combat']}#{meta['server_id']}#{int(e.get('time', now))}#0#{meta['level']}"
            else:
                val = "0#0######0#0"
            out.append({"key": f"1_1_{match}_{pos}", "value": val})
    return out


def _handle_21701_kaogu_area_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21701, body) if body else {}
    act_id = int(req.get("act_id", 1) or 1)
    state = player_state.mutate_player(sess.uid, lambda st: _ensure_kaogu_state(st))
    kg = state.get("kaogu") or {}
    return [
        _kaogu_base_info_pkt(kg),
        (
            "SEND",
            41701,
            proto_schema.encode_by_id(41701, {"info": _kaogu_area_kvs(state, kg), "act_id": act_id}),
        ),
    ]


def _handle_21702_kaogu_match_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21702, body) if body else {}
    act_id = int(req.get("act_id", 1) or 1)
    state = player_state.mutate_player(sess.uid, lambda st: _ensure_kaogu_state(st))
    kg = state.get("kaogu") or {}
    lv = int(kg.get("level", 1) or 1)
    return [
        _kaogu_base_info_pkt(kg),
        ("SEND", 41701, proto_schema.encode_by_id(41701, {"info": _kaogu_area_kvs(state, kg), "act_id": act_id})),
        ("SEND", 41702, proto_schema.encode_by_id(41702, {"oldLevel": lv, "newLevel": lv})),
    ]


def _handle_21704_kaogu_enter(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21704, body) if body else {}
    act_id = int(req.get("act_id", 1) or 1)
    state = player_state.mutate_player(sess.uid, lambda st: _ensure_kaogu_state(st))
    kg = state.get("kaogu") or {}
    return [
        ("SEND", 41701, proto_schema.encode_by_id(41701, {"info": _kaogu_area_kvs(state, kg), "act_id": act_id})),
        ("SEND", 41704, proto_schema.encode_by_id(41704, {"type": 1, "match_id": 1, "pos": 1, "time": int(time.time()), "formation": [], "act_id": act_id})),
    ]


def _handle_21705_kaogu_dispatch(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21705, body) if body else {}
    act_id = int(req.get("act_id", 1) or 1)
    code = int(req.get("code", 12010205) or 12010205)
    area = max(1, int(req.get("area", 1) or 1))
    match = max(1, int(req.get("match", 1) or 1))
    req_type = int(req.get("type", 1) or 1)
    shovel = int(req.get("shovel", 0) or 0)
    awards: list[tuple[int, int]] = []
    meta: dict[str, Any] = {
        "old_lv": 1,
        "new_lv": 1,
        "gains": [],
        "records": [],
        "ok": True,
    }

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal awards
        kg = _ensure_kaogu_state(st)
        old_lv = max(1, int(kg.get("level", 1) or 1))
        meta["old_lv"] = old_lv
        meta["new_lv"] = old_lv
        if req_type != 1:
            kg["occupy"].pop(str(match), None)
            return
        kg["occupy"][str(match)] = {"team": 1, "code": code, "time": int(time.time())}
        kg_cfg = config_loader.get_table("Act4500200Config") or {}
        shovels = kg_cfg.get("act4500702_shovel") or {}
        pl_cost = 10
        cur_fatigue = int(kg.get("fatigue", 0) or 0)
        if cur_fatigue < pl_cost:
            meta["ok"] = False
            return
        if shovel > 0:
            if str(shovel) not in shovels or not player_state.consume_item(st, cid=shovel, count=1):
                meta["ok"] = False
                return
            kg["fatigue"] = cur_fatigue - pl_cost
            s_row = shovels[str(shovel)]
            add_exp = max(1, int(s_row.get("shovel_exp", 1) or 1))
            kg["exp"] = int(kg.get("exp", 0) or 0) + add_exp
            kg["score"] = int(kg.get("score", 0) or 0) + add_exp * 10
            lv_tbl = kg_cfg.get("act4500702_level") or {}
            new_lv = old_lv
            for lk in sorted((int(x) for x in lv_tbl.keys() if str(x).isdigit())):
                need_exp = int((lv_tbl[str(lk)] or {}).get("exp", 0) or 0)
                if kg["exp"] >= need_exp and lk > new_lv:
                    new_lv = lk
            kg["level"] = new_lv
            meta["new_lv"] = new_lv

            prob_map = (kg_cfg.get("act4500702_prob") or {}).get(str(area)) or (kg_cfg.get("act4500702_prob") or {}).get("1") or {}
            lv_col = f"lv_{min(40, max(1, new_lv))}"
            cands: list[int] = []
            weights: list[int] = []
            for gcid_s, grow in prob_map.items():
                if isinstance(grow, dict) and str(gcid_s).isdigit():
                    w = int(grow.get(lv_col, 0) or 0)
                    if w > 0:
                        cands.append(int(gcid_s))
                        weights.append(w)
            picked_cid = random.choices(cands, weights=weights, k=1)[0] if cands else 17530100
            perf_row = ((kg_cfg.get("act4500702_perfect") or {}).get(str(area)) or {}).get(str(picked_cid)) or {}
            perf_rng = perf_row.get(f"perfect_{min(40, max(1, new_lv))}")
            if isinstance(perf_rng, list) and len(perf_rng) >= 2 and int(perf_rng[1]) > 0:
                p_lo = max(1, min(int(perf_rng[0]), int(perf_rng[1])))
                p_hi = max(p_lo, int(perf_rng[1]))
                perf_val = random.randint(p_lo, p_hi)
            else:
                perf_val = 100
            rec = {"code": picked_cid, "perfect": perf_val, "hole": 0}
            kg["bag"].append(rec)
            meta["gains"].append({"key": str(picked_cid), "value": perf_val})
            meta["records"].append(rec)
        elif act_id == 4500702:
            meta["ok"] = False
            return
        else:
            kg["fatigue"] = cur_fatigue - pl_cost
            awards = _grant_awards(st, [[200000002, 5000]])
            meta["gains"].append({"key": "175000100", "value": 100})
            meta["records"].append({"code": 175000100, "perfect": 100, "hole": 0})

    state = player_state.mutate_player(sess.uid, _mutate)
    kg = state.get("kaogu") or {}
    if not meta["ok"]:
        return [
            ("SEND", 41701, proto_schema.encode_by_id(41701, {"info": _kaogu_area_kvs(state, kg), "act_id": act_id})),
            _kaogu_base_info_pkt(kg),
        ]
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 41701, proto_schema.encode_by_id(41701, {"info": _kaogu_area_kvs(state, kg), "act_id": act_id})),
        _kaogu_base_info_pkt(kg),
        (
            "SEND",
            41705,
            proto_schema.encode_by_id(
                41705,
                {
                    "gain": meta["gains"] if req_type == 1 else [],
                    "record": meta["records"] if req_type == 1 else [],
                    "resolve": [],
                },
            ),
        ),
    ]
    if meta["new_lv"] > meta["old_lv"]:
        packets.append(("SEND", 41702, proto_schema.encode_by_id(41702, {"oldLevel": meta["old_lv"], "newLevel": meta["new_lv"]})))
    if awards:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
    return packets


def _handle_21706_kaogu_bag(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21706, body) if body else {}
    act_id = int(req.get("act_id", 1) or 1)
    state = player_state.mutate_player(sess.uid, lambda st: _ensure_kaogu_state(st))
    bag = list((state.get("kaogu") or {}).get("bag") or [])
    return [("SEND", 41706, proto_schema.encode_by_id(41706, {"infos": bag, "act_id": act_id}))]


def _handle_21707_kaogu_recover(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21707, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    ok_flag = [False]
    consumed_bag = [False]

    def _mutate(st: dict[str, Any]) -> None:
        kg = _ensure_kaogu_state(st)
        if req_type == 1:
            cnt = int(kg.get("use_fatigue_cnt", 0) or 0)
            if cnt <= 0:
                return
            kg["use_fatigue_cnt"] = cnt - 1
            kg["fatigue"] = min(200, int(kg.get("fatigue", 0) or 0) + 100)
            ok_flag[0] = True
        elif req_type == 2:
            if not player_state.consume_item(st, cid=203002307, count=1):
                return
            kg["fatigue"] = min(200, int(kg.get("fatigue", 0) or 0) + 100)
            ok_flag[0] = True
            consumed_bag[0] = True

    state = player_state.mutate_player(sess.uid, _mutate)
    kg = state.get("kaogu") or {}
    bag = list(kg.get("bag") or [])
    packets: list[tuple[str, int, bytes]] = [
        _kaogu_base_info_pkt(kg),
        ("SEND", 41707, proto_schema.encode_by_id(41707, {"infos": bag})),
        ("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 21707, "success": 1 if ok_flag[0] else 0})),
    ]
    if consumed_bag[0]:
        packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    return packets


def _handle_21708_kaogu_occupy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21708, body) if body else {}
    act_id = int(req.get("act_id", 1) or 1)
    match = max(1, int(req.get("match", 1) or 1))
    now = int(time.time())

    def _mutate(st: dict[str, Any]) -> None:
        kg = _ensure_kaogu_state(st)
        kg["occupy"].setdefault(str(match), {"team": 1, "code": 12010205, "time": now})

    state = player_state.mutate_player(sess.uid, _mutate)
    kg = state.get("kaogu") or {}
    return [
        ("SEND", 41701, proto_schema.encode_by_id(41701, {"info": _kaogu_area_kvs(state, kg), "act_id": act_id})),
        ("SEND", 41704, proto_schema.encode_by_id(41704, {"type": 1, "match_id": match, "pos": (match - 1) * 6 + 1, "time": now, "formation": [], "act_id": act_id})),
    ]


def _handle_21709_kaogu_cost_choose(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21709, body) if body else {}
    pos = int(req.get("pos", 1) or 1)
    cid = int(req.get("id", 1) or 1)

    def _mutate(st: dict[str, Any]) -> None:
        kg = _ensure_kaogu_state(st)
        cc = kg.setdefault("cost_choose", {})
        cc[str(pos)] = cid

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 50022, proto_schema.encode_by_id(50022, {"msg_id": 21709, "success": 1}))]


def _handle_21710_kaogu_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21710, body) if body else {}
    act_id = int(req.get("act_id", 1) or 1)
    match = max(1, int(req.get("match", 1) or 1))
    now = int(time.time())

    def _mutate(st: dict[str, Any]) -> None:
        kg = _ensure_kaogu_state(st)
        kg["occupy"][str(match)] = {"team": 1, "code": 12010205, "time": now}

    state = player_state.mutate_player(sess.uid, _mutate)
    kg = state.get("kaogu") or {}
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=[12011405, 12020805, 12030405],
        fight_type=435,
        battle_id=435021710 + (match % 1000),
        rname="考古守护守卫",
        awards=[[200000002, 2000]],
        enemy_scale=0.6,
    )
    return [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 41701, proto_schema.encode_by_id(41701, {"info": _kaogu_area_kvs(state, kg), "act_id": act_id})),
    ]


def _handle_21711_kaogu_match_list(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(21711, body) if body else {}
    act_id = int(req.get("act_id", 1) or 1)
    state = player_state.mutate_player(sess.uid, lambda st: _ensure_kaogu_state(st))
    kg = state.get("kaogu") or {}
    return [
        ("SEND", 41701, proto_schema.encode_by_id(41701, {"info": _kaogu_area_kvs(state, kg), "act_id": act_id})),
        _kaogu_base_info_pkt(kg),
    ]


def register(handlers_dict: dict[int, Any]) -> None:
    handlers_dict.update(
        {
            20201: _handle_20201_law_operate,
            20203: _handle_20203_law_fuse,
            20204: _handle_20204_law_fuse_data,
            20205: _handle_20205_law_back,
            20301: _handle_20301_law_item_prop,
            20302: _handle_20302_law_faxiang_info,
            20303: _handle_20303_law_faxiang_up,
            20502: _handle_20502_ff_new_room,
            20503: _handle_20503_ff_room_info,
            20504: _handle_20504_ff_add_room,
            20505: _handle_20505_ff_add_rooms,
            20506: _handle_20506_ff_room_operation,
            20507: _handle_20507_ff_list,
            20508: _handle_20508_ff_add_room_too,
            20509: _handle_20509_ff_room_list,
            20510: _handle_20510_ff_fighting,
            20511: _handle_20511_ff_select_role,
            20512: _handle_20512_ff_select_treasure,
            20513: _handle_20513_ff_team,
            20514: _handle_20514_ff_fight,
            21001: _handle_21001_magical_send,
            21002: _handle_21002_magical_fen,
            21003: _handle_21003_magical_up_star,
            21004: _handle_21004_magical_inherit,
            21101: _handle_21101_magical_info,
            21102: _handle_21102_magical_suit,
            21103: _handle_21103_magical_mount,
            21104: _handle_21104_magical_first_award,
            21303: _handle_21303_newworld_competition,
            21304: _handle_21304_newworld_myguess_info,
            21305: _handle_21305_newworld_jilu,
            21306: _handle_21306_newworld_touzhu,
            21307: _handle_21307_newworld_threetwo_top,
            21308: _handle_21308_newworld_gjguess,
            21309: _handle_21309_newworld_guess_red,
            21310: _handle_21310_newworld_tips,
            21311: _handle_21311_newworld_redbag_record,
            21312: _handle_21312_newworld_dianzan,
            21313: _handle_21313_newworld_task,
            21315: _handle_21315_newworld_barrage,
            21501: _handle_21501_kings_info,
            21502: _handle_21502_kings_event,
            21503: _handle_21503_kings_move,
            21504: _handle_21504_kings_fight,
            21505: _handle_21505_kings_mod,
            21506: _handle_21506_kings_chapter,
            21507: _handle_21507_kings_team,
            21508: _handle_21508_kings_jump_thing,
            21509: _handle_21509_kings_area_map,
            21510: _handle_21510_kings_jump_map,
            21511: _handle_21511_kings_task_list,
            21512: _handle_21512_kings_commit_task,
            21513: _handle_21513_kings_story,
            21601: _handle_21601_gubao_dress,
            21602: _handle_21602_gubao_vail,
            21701: _handle_21701_kaogu_area_info,
            21702: _handle_21702_kaogu_match_info,
            21704: _handle_21704_kaogu_enter,
            21705: _handle_21705_kaogu_dispatch,
            21706: _handle_21706_kaogu_bag,
            21707: _handle_21707_kaogu_recover,
            21708: _handle_21708_kaogu_occupy,
            21709: _handle_21709_kaogu_cost_choose,
            21710: _handle_21710_kaogu_challenge,
            21711: _handle_21711_kaogu_match_list,
            21801: _handle_21801_fashion_lock,
            21802: _handle_21802_fashion_up,
            21803: _handle_21803_fashion_down,
            21804: _handle_21804_fashion_up_star,
            21805: _handle_21805_fashion_open,
            21806: _handle_21806_fashion_reset,
            21901: _handle_21901_yushe_action,
            21902: _handle_21902_yushe_save,
        }
    )
