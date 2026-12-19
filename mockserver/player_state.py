"""Thread-safe JSON player state persistence for 山海经 mock server."""

from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import math
import os
import re
import tempfile
import threading
import time
from typing import Any, Callable, Iterator

if os.name == "nt":
    import msvcrt
else:
    import fcntl

from config_loader import get_next_fb_id, get_partner_combat_spec, get_stage_info, get_table

SAVE_DIR = r"E:\com\山海经\mockserver"
_STATE_LOCK = threading.RLock()
_THREAD_LOCK_STATE = threading.local()


@contextlib.contextmanager
def _save_lock(uid: str) -> Iterator[None]:
    """Thread-safe AND cross-process lock for save_<uid>.json.

    Prevents concurrent read-modify-write clobbering between separate OS processes
    (e.g. mock_ws.py and mock_center.py) while keeping lockfiles in system temp dir
    so no stray .lock files are created inside SAVE_DIR.
    """
    with _STATE_LOCK:
        norm_path = os.path.abspath(_save_path(uid))
        depths: dict[str, int] = getattr(_THREAD_LOCK_STATE, "depths", None)
        if depths is None:
            depths = {}
            _THREAD_LOCK_STATE.depths = depths
        cur_depth = depths.get(norm_path, 0)
        if cur_depth > 0:
            depths[norm_path] = cur_depth + 1
            try:
                yield
            finally:
                depths[norm_path] = cur_depth
            return

        key = hashlib.sha1(norm_path.encode("utf-8")).hexdigest()[:16]
        lock_path = os.path.join(tempfile.gettempdir(), f"shj_save_{key}.lock")
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR)
        locked = False
        try:
            deadline = time.monotonic() + 10.0
            while True:
                try:
                    if os.name == "nt":
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    else:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"Timed out acquiring cross-process save lock for {norm_path}")
                    time.sleep(0.005)
            depths[norm_path] = 1
            try:
                yield
            finally:
                depths.pop(norm_path, None)
        finally:
            if locked:
                try:
                    if os.name == "nt":
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(fd, fcntl.LOCK_UN)
                except OSError:
                    pass
            os.close(fd)

_INITIAL_PARTNER_SEEDS = [
    ("p_1001", 12010212, "1020501", 2),
    ("p_1002", 12010812, "1080501", 4),
    ("p_1003", 12020212, "2020501", 6),
    ("p_1004", 12021512, "2150501", 7),
    ("p_1005", 12020812, "2080501", 9),
    ("p_1006", 12050410, "5040501", 0),
]

_INITIAL_CURRENCIES = {
    "200000002": 500000,   # 灵石
    "200000003": 18888,    # 仙玉
    "200000009": 200000,   # 修为丹
    "200000006": 5000,     # 奇遇卷
}

_INITIAL_BAG_ITEMS = [
    {"uid": "item_201000002", "cid": 201000002, "count": 100, "level": 1, "type": 1, "action": 0},
    {"uid": "item_205000300", "cid": 205000300, "count": 50, "level": 1, "type": 4, "action": 0},
]

_STARTER_EQUIP_CIDS = (
    # 质量4 水晶4件套
    206114100, 206124100, 206134100, 206144100,
    # 质量5 星辉4件套
    206115100, 206125100, 206135100, 206145100,
)

_STARTER_CAR_CIDS = (
    210013301,  # 妖丹
    210014401,  # 金莲
)

_ROLE_KV_ORDER = (
    "player_id",
    "role_name",
    "sex",
    "career",
    "level",
    "exp",
    "vip_level",
    "vip_exp",
    "head",
    "head_frame",
    "fb_id",
    "first_rolecamp",
    "open_day",
    "world_level",
    "server_id",
    "main_day",
    "fly_day",
    "firstdlc",
    "fly_type",
)


def _default_mails(now: int | None = None) -> list[dict[str, Any]]:
    ts = int(now if now is not None else time.time())
    return [
        {
            "id": "mail_1001",
            "title": "开服欢迎礼",
            "content": "欢迎道友降临山海夜行本地单机版！奉上灵石与真元丹助道友纵横洪荒。",
            "time": ts - 3600,
            "read": 0,
            "got": 0,
            "awards": [
                {"cid": 200000002, "count": 100000},
                {"cid": 201000002, "count": 30},
            ],
        },
        {
            "id": "mail_1002",
            "title": "异兽培育礼",
            "content": "祝道友异兽战力节节攀升！特赠修为丹与5星随机精魄。",
            "time": ts - 1800,
            "read": 0,
            "got": 0,
            "awards": [
                {"cid": 200000009, "count": 50000},
                {"cid": 205000500, "count": 50},
            ],
        },
        {
            "id": "mail_1003",
            "title": "仙玉福利",
            "content": "本地离线畅玩专属福利，请查收仙玉与奇遇卷轴。",
            "time": ts - 600,
            "read": 0,
            "got": 0,
            "awards": [
                {"cid": 200000003, "count": 8888},
                {"cid": 200000006, "count": 2000},
            ],
        },
    ]


def _default_npc_friends() -> list[dict[str, Any]]:
    return [
        {
            "uid": "npc_100002",
            "name": "青丘狐仙",
            "level": 62,
            "power": 620000,
            "head": 60001312,
            "head_frame": 60100001,
        },
        {
            "uid": "npc_100003",
            "name": "昆仑剑尊",
            "level": 65,
            "power": 685000,
            "head": 60001312,
            "head_frame": 60100001,
        },
        {
            "uid": "npc_100004",
            "name": "蓬莱散修",
            "level": 58,
            "power": 540000,
            "head": 60001312,
            "head_frame": 60100001,
        },
    ]


def _deep_setdefault(target: dict[str, Any], template: dict[str, Any]) -> None:
    """Recursively fill missing keys in ``target`` from ``template`` without overwriting existing values."""
    for key, default_val in template.items():
        if key not in target or target[key] is None:
            target[key] = copy.deepcopy(default_val)
        elif isinstance(default_val, dict) and isinstance(target[key], dict):
            _deep_setdefault(target[key], default_val)


def _safe_uid(uid: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", str(uid or "shjtest"))
    return cleaned or "shjtest"


def _save_path(uid: str) -> str:
    return os.path.join(SAVE_DIR, f"save_{_safe_uid(uid)}.json")


def _build_initial_state(uid: str) -> dict[str, Any]:
    partner_cfg = get_table("partnerConfig")
    prop_cfg = get_table("propConfig")

    partners: list[dict[str, Any]] = []
    form_list: list[dict[str, str]] = []
    team_combat = 0

    for p_uid, cid, expected_carry, slot in _INITIAL_PARTNER_SEEDS:
        spec = get_partner_combat_spec(cid, level=65, star=6)
        raw_p = partner_cfg.get(str(cid), {})
        carry = expected_carry if expected_carry == spec["carry"] else spec["carry"]
        is_team = 1 if slot > 0 else 0
        partners.append(
            {
                "action": 0,
                "uid": p_uid,
                "cid": cid,
                "level": 65,
                "star": 6,
                "is_task": 0,
                "is_team": is_team,
                "power": spec["power"],
                "is_lock": 0,
                "carry": carry,
                "qual": int(raw_p.get("quality", 12)),
            }
        )
        if slot > 0:
            form_list.append({"key": str(slot), "value": p_uid})
            team_combat += spec["power"]

    bag = []
    for entry in _INITIAL_BAG_ITEMS:
        if str(entry["cid"]) in prop_cfg:
            bag.append(dict(entry))

    now = int(time.time())
    state: dict[str, Any] = {
        "uid": str(uid),
        "role": {
            "player_id": "100001",
            "role_name": "本地道君",
            "sex": 1,
            "career": 1,
            "level": 60,
            "exp": 1200,
            "vip_level": 3,
            "vip_exp": 500,
            "head": 60001312,
            "head_frame": 60100001,
            "say_frame": 60400001,
            "title_id": 0,
            "main_bg": 0,
            "fb_id": 401010001,
            "first_rolecamp": 1,
            "open_day": 7,
            "world_level": 60,
            "server_id": 1,
        },
        "currencies": dict(_INITIAL_CURRENCIES),
        "bag": bag,
        "partners": partners,
        "teams": {
            "1": {
                "team_id": 1,
                "form_id": 1,
                "form_list": form_list,
                "combat": team_combat,
                "jialiid": 0,
            }
        },
        "last_guaji_time": now - 600,
    }
    state = ensure_player_defaults(state)
    recompute_all_powers(state)
    return state


def ensure_player_defaults(state: dict[str, Any]) -> dict[str, Any]:
    """Lazily populate all subsystem default fields on ``state`` without clobbering existing data."""
    now = int(time.time())
    defaults: dict[str, Any] = {
        "partner_equips": {},
        "partner_cars": {},
        "partner_skins": {},
        "partner_haveall": [],
        "partner_fetters": [],
        "mails": _default_mails(now),
        "tower": {
            "floor": 1,
            "max_floor": 1,
            "today_counts": 10,
            "buy_counts": 0,
            "claimed_awards": [],
        },
        "arena": {
            "score": 1000,
            "rank": 100,
            "free_times": 5,
            "buy_times": 0,
            "opponents": [],
            "records": [],
            "claimed_scores": [],
            "liked_ids": [],
        },
        "daily_fb": {
            "used": {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0},
            "buy": {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0},
            "max_stage": {"1": 1, "2": 1, "3": 1, "4": 1, "5": 1},
        },
        "violence": {
            "floor": 1,
            "buffs": [],
            "hp_map": {},
        },
        "camp_story": {
            "passed": {},
            "times": 5,
        },
        "ladder": {
            "rank": 100,
            "score": 1000,
            "times": 5,
            "records": [],
        },
        "tasks": {
            "main_idx": 10001,
            "main_claimed": [],
            "daily_progress": {},
            "daily_claimed": [],
            "daily_boxes": [],
            "achievements_claimed": [],
            "fuyuan_claimed": [],
        },
        "shop": {
            "bought": {},
            "refresh_count": {},
        },
        "recruit": {
            "free_ts": {},
            "points": 0,
            "total_pulls": 0,
            "wish_list": [],
        },
        "dianjin": {
            "used_free": 0,
            "used_diamond": 0,
        },
        "adventure": {
            "fast_used": 0,
            "pass_awards_claimed": [],
            "online_claimed": [],
            "dispatch_tasks": [],
        },
        "guild": {
            "id": 0,
            "name": "",
            "level": 1,
            "exp": 0,
            "notice": "本地宗族欢迎道友！",
            "donate_used": 0,
            "active": 0,
            "active_claimed": [],
            "skills": {str(i): 0 for i in range(1, 12)},
            "boss_stage": 1,
            "boss_hp_pct": 100,
            "boss_times": 2,
        },
        "friends": {
            "list": _default_npc_friends(),
            "requests": [],
            "sent_uids": [],
            "recv_uids": [],
        },
        "chat": {
            "world": [
                {
                    "id": 1,
                    "name": "系统道童",
                    "content": "欢迎来到山海夜行本地单机版！",
                    "vip": 3,
                    "level": 60,
                    "head": 60001312,
                    "head_frame": 60100001,
                    "time": 1700000000,
                }
            ],
            "private": {},
        },
        "shenqi": {
            "unlocked": [1],
            "levels": {"1": 1},
            "skills": {},
            "active_id": 1,
            "stones": {},
            "treasures": {},
            "fetters": [],
            "awakes": {},
            "links": {},
            "details": {},
        },
        "camp_flag": {
            "levels": {"1": 1, "2": 1, "3": 1, "4": 1, "5": 1},
        },
        "couple": {
            "unlocked": [],
            "team": [],
        },
        "vip_claimed": [],
        "exchange_codes_used": [],
        "settings": {
            "fight_speed": 1,
        },
        "battle_videos": {},
        "seven_day": {
            "day": 1,
            "claimed": [],
            "sign_days": 1,
            "sign_claimed": [],
        },
        "partner_talents": {},
        "equip_inscriptions": {},
        "car_upgrades": {},
        "partner_drill": {},
        "homeland": {
            "lv": 1,
            "exp": 0,
            "fields": [],
            "formulas": [],
            "stars": 0,
            "adv_claimed": [],
        },
        "farm": {
            "lv": 1,
            "exp": 0,
            "lands": [
                {"idx": 1, "seed": 0, "end_time": 0},
                {"idx": 2, "seed": 0, "end_time": 0},
                {"idx": 3, "seed": 0, "end_time": 0},
                {"idx": 4, "seed": 0, "end_time": 0},
            ],
            "pets": [],
            "tasks": {},
            "shop_bought": {},
            "altar_lv": 1,
            "altar_tujian": [],
            "guard": {},
        },
        "wending": {
            "score": 1000,
            "rank": 50,
            "times": 5,
            "tasks_claimed": [],
            "records": [],
            "guesses": [],
            "throws": [],
            "redbags": [],
            "season": 1,
        },
        "bullring": {
            "times": 5,
            "rank": 50,
            "score": 1000,
            "liked": [],
            "records": [],
        },
        "shanhai_world": {
            "energy": 100,
            "explored": [],
            "gains": 0,
            "builds": {"1": 1},
            "runes": {},
            "votes": {},
            "chengjiu": [],
        },
        "soul": {
            "items": [],
            "chart": {},
            "tujian": [],
            "team": [],
        },
        "stele": {
            "items": [],
            "links": [],
            "lv": 1,
        },
        "holy_beast": {
            "beasts": [],
            "team": [],
            "bloods": {},
            "skills": {},
        },
        "xianlv": {
            "lv": 1,
            "skins": [],
            "talents": {},
            "shenmo": {},
            "equips": {},
            "gallery": [],
            "links": [],
            "yuhua": {},
        },
        "house_work": {
            "works": [],
            "fame": 0,
            "boxes": [],
            "rob_logs": [],
        },
        "daoguan": {
            "friends_done": [],
            "shop_bought": {},
        },
        "theme_recruit": {
            "theme_id": 0,
            "wish_cids": [],
            "box_opened": [],
        },
        "natal": {
            "links": [],
            "huaxing": [],
            "jiban": [],
            "jinhua": {},
            "lv": 1,
            "talent": {},
            "st": {},
        },
        "treasure_ext": {
            "lv": 1,
            "items": [],
            "news": [],
            "claimed": [],
        },
        "xianmai": {
            "builds": {},
            "gain_ts": 0,
            "score": 0,
            "signed": 0,
            "records": [],
            "Tower_floor": 1,
            "tower_buffs": [],
        },
        "team_fb": {
            "fb_lv": 1,
            "pt_layer": 1,
            "trials": {},
            "lineup": [],
        },
        "mist": {
            "pos": [0, 0],
            "fog_cleared": [],
            "events": [],
            "area": 1,
        },
        "champion": {
            "bets": [],
            "zans": [],
            "weimian_rank": 50,
            "contest_rank": 50,
            "records": [],
        },
        "shanhai_ext": {
            "baoku": {},
            "qi": {},
            "chronicle": [],
            "events": [],
            "tower_lv": 1,
            "xxl_lv": 1,
            "guides_done": [],
        },
        "feisheng": {
            "signed": 0,
            "taichu_lv": 1,
            "taichu_types": {},
            "fly_day": 0,
            "fly_claimed": [],
            "force_lv": 1,
            "weimianfs_rank": 50,
        },
        "simulator": {
            "selected_cids": [],
            "selected_items": [],
            "selected_shenqi": [],
            "best_score": 0,
        },
        "greek_temple": {
            "greek_type": 1,
            "temple_lv": 1,
            "temple_hp": 100,
            "fire_guesses": [],
            "fire_zans": [],
            "records": [],
        },
        "jingwu": {
            "toubao": [],
            "duanguan": 1,
            "shop_bought": {},
            "black_hand_ch": 1,
            "jidao_hurt": 0,
            "boss_attack_rob": {},
        },
        "world_map": {
            "xy": [0, 0],
            "buildings": {},
            "points": 0,
            "counts": 5,
            "boss_ranks": [],
            "history": [],
            "reports": [],
            "shanquan": {},
        },
        "vein": {
            "signed": 0,
            "area": 1,
            "box_claimed": [],
            "explore_pts": 0,
            "lord_id": 0,
            "arena_rank": 50,
            "reports": [],
        },
        "tiandao": {
            "signed": 0,
            "guesses": [],
            "world_bets": [],
            "world_zans": [],
            "shanhai_fight_votes": [],
        },
        "bahuang_ext": {
            "bahuang_love": {},
            "bahuang_ch": [],
            "shanggu_lv": 1,
            "shanggu_act_lv": 1,
        },
        # Wave 7 扩展子系统
        "jiujie": {
            "stage": 1,
            "matched": 0,
            "uses": 0,
            "guesses": [],
            "fame": 0,
            "tasks_claimed": [],
            "gifts_claimed": [],
            "redbags": [],
            "records": [],
        },
        "kf3v3": {
            "signed": 0,
            "team_id": 0,
            "score": 1000,
            "rank": 50,
            "awards_claimed": [],
            "co_awards": [],
            "records": [],
        },
        "wanjie": {
            "show_cid": 0,
            "cheers": [],
            "tasks_claimed": [],
            "exchanged": {},
            "gifts_claimed": [],
            "uses": 0,
            "rank": 50,
            "score": 1000,
            "records": [],
        },
        "tournament": {
            "score": 1000,
            "rank": 50,
            "buys": 0,
            "tasks_claimed": [],
            "shop_bought": {},
            "zans": [],
            "guesses": [],
            "redbags": [],
            "records": [],
        },
        "king_war": {
            "cheers": [],
            "guesses": [],
            "actions": [],
            "buys": 0,
            "awards_claimed": [],
            "declare": "",
            "rank": 50,
            "score": 1000,
            "records": [],
        },
        "fszc": {
            "area": 1,
            "pos": [0, 0],
            "action_pts": 10,
            "buys": 0,
            "announces_claimed": [],
            "fst_floor": 1,
            "fst_claimed": [],
            "score": 1000,
            "records": [],
        },
    }

    if not isinstance(state.get("currencies"), dict):
        state["currencies"] = {}
    if not isinstance(state.get("bag"), list):
        state["bag"] = []
    elif any(not isinstance(x, dict) for x in state["bag"]):
        state["bag"][:] = [x for x in state["bag"] if isinstance(x, dict)]
    if not isinstance(state.get("partners"), list):
        state["partners"] = []
    elif any(not isinstance(x, dict) for x in state["partners"]):
        state["partners"][:] = [x for x in state["partners"] if isinstance(x, dict)]
    if not isinstance(state.get("teams"), dict):
        state["teams"] = {}
    else:
        for _tk in [k for k, v in state["teams"].items() if str(k).isdigit() and not isinstance(v, dict)]:
            del state["teams"][_tk]
    role = state.get("role")
    if not isinstance(role, dict):
        role = {}
        state["role"] = role
    for role_key, role_default in (("say_frame", 60400001), ("title_id", 0), ("main_bg", 0)):
        if role.get(role_key) is None:
            role[role_key] = role_default
    _deep_setdefault(state, defaults)

    sync_partner_haveall(state)
    ensure_starter_equipment(state)
    return state


def _compute_team_combat(state: dict[str, Any], team_id: int = 1) -> int:
    teams = state.get("teams")
    team = teams.get(str(team_id)) if isinstance(teams, dict) else None
    form_list = team.get("form_list") if isinstance(team, dict) and isinstance(team.get("form_list"), list) else []
    partners = state.get("partners") if isinstance(state.get("partners"), list) else []
    by_uid = {p["uid"]: p for p in partners if isinstance(p, dict) and "uid" in p}
    total = 0
    for item in form_list:
        uid = item.get("value") if isinstance(item, dict) else (item[1] if isinstance(item, (list, tuple)) and len(item) > 1 else "")
        p = by_uid.get(str(uid))
        if p:
            total += int(p.get("power", 0))
    return total


def _normalize_form_list(form_list: Any) -> list[dict[str, str]]:
    normalized: list[dict[str, str]] = []
    if isinstance(form_list, dict):
        items = form_list.items()
    else:
        items = form_list or []
    for entry in items:
        if isinstance(entry, dict):
            k = str(entry.get("key", ""))
            v = str(entry.get("value", ""))
        else:
            k = str(entry[0])
            v = str(entry[1])
        if k and v and v != "0":
            normalized.append({"key": k, "value": v})
    normalized.sort(key=lambda x: int(x["key"]) if x["key"].isdigit() else 999)
    return normalized


def _infer_bag_type(cid: int) -> int:
    s = str(cid)
    if s.startswith("206"):
        return 2  # BAG_TYPE.EQUIP
    if s.startswith("210"):
        return 3  # BAG_TYPE.CAR
    if s.startswith(("205", "207")):
        return 4  # BAG_TYPE.CHIP
    return 1      # BAG_TYPE.ITEM


def _next_unique_item_uid(bag: list[dict[str, Any]], prefix: str) -> str:
    existing = {str(it.get("uid", "")) for it in bag if isinstance(it, dict)}
    idx = 1
    while f"{prefix}_{idx}" in existing:
        idx += 1
    return f"{prefix}_{idx}"


def _next_partner_uid(partners: list[dict[str, Any]]) -> str:
    max_num = 1000
    existing = set()
    for p in partners:
        if not isinstance(p, dict):
            continue
        uid_str = str(p.get("uid", ""))
        existing.add(uid_str)
        if uid_str.startswith("p_") and uid_str[2:].isdigit():
            max_num = max(max_num, int(uid_str[2:]))
    cand = max_num + 1
    while f"p_{cand}" in existing:
        cand += 1
    return f"p_{cand}"


def _add_award_to_state(state: dict[str, Any], cid: int, count: int) -> None:
    if count <= 0:
        return
    cid_int = int(cid)
    cid_str = str(cid_int)
    if cid_int == 200000001 or cid_str.startswith("200"):
        modify_currency(state, cid_int, int(count))
        return
    add_item(state, cid_int, count=int(count))


# ---------- Thread-safe mutation & subsystem helpers ----------

def mutate_player(uid: str, mutator_fn: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
    """Load player state under lock, apply ``mutator_fn(state)``, save, and return deepcopy."""
    with _save_lock(uid):
        state = load_player(uid)
        mutator_fn(state)
        save_player(uid, state)
        return copy.deepcopy(state)


def modify_currency(state: dict[str, Any], cid: int | str, delta: int) -> bool:
    """Add or subtract currency ``cid`` (including 200000001=role.exp with levelConfig auto-up); False if insufficient."""
    cid_int = int(cid)
    cid_str = str(cid_int)
    amount = int(delta)
    if cid_int == 200000001:
        role = state.setdefault("role", {})
        cur = int(role.get("exp", 0))
        if cur + amount < 0:
            return False
        role["exp"] = cur + amount
        if amount > 0:
            level_cfg = get_table("levelConfig")
            cur_lv = max(1, int(role.get("level", 1)))
            while cur_lv < 300:
                row = level_cfg.get(str(cur_lv))
                if not isinstance(row, dict):
                    break
                req_exp = int(row.get("exp", 0) or 0)
                if req_exp <= 0 or int(role["exp"]) < req_exp:
                    break
                role["exp"] = int(role["exp"]) - req_exp
                cur_lv += 1
                role["level"] = cur_lv
                next_row = level_cfg.get(str(cur_lv))
                if isinstance(next_row, dict):
                    for aw in next_row.get("awards") or []:
                        if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                            aw_cid, aw_cnt = int(aw[0]), int(aw[1])
                            if aw_cid > 0 and aw_cnt > 0 and aw_cid != 200000001:
                                _add_award_to_state(state, aw_cid, aw_cnt)
        return True

    currencies = state.setdefault("currencies", {})
    cur = int(currencies.get(cid_str, 0))
    if cur + amount < 0:
        return False
    currencies[cid_str] = cur + amount
    return True


def add_item(
    state: dict[str, Any],
    cid: int,
    count: int = 1,
    item_type: int | None = None,
    level: int = 1,
) -> dict[str, Any]:
    """Add item(s) to bag. Stacks regular items by cid; equips/cars get unique uids."""
    cid_int = int(cid)
    qty = max(1, int(count))
    lv = max(1, int(level))
    itype = int(item_type) if item_type is not None else _infer_bag_type(cid_int)
    bag = state.get("bag")
    if not isinstance(bag, list):
        bag = []
        state["bag"] = bag

    if itype in (2, 3):
        prefix = f"eq_{cid_int}" if itype == 2 else f"car_{cid_int}"
        created: dict[str, Any] = {}
        car_props: list[dict[str, int | str]] = []
        if itype == 3:
            eq_row = get_table("equipmentConfig").get(str(cid_int), {})
            raw_init = eq_row.get("initial_id")
            init_id = raw_init[0] if isinstance(raw_init, (list, tuple)) and raw_init else raw_init
            if init_id is not None and init_id != "":
                car_cur = get_table("carCurrencyConfig")
                init_cfg = (car_cur.get("initial") or {}).get(str(init_id), {})
                attr_list = init_cfg.get("attribute_list") or {}
                for ak, bounds in attr_list.items():
                    val = None
                    if isinstance(bounds, (list, tuple)) and bounds:
                        first = bounds[0]
                        if isinstance(first, dict) and first:
                            nks = [int(k) for k in first.keys() if str(k).lstrip("-").isdigit()]
                            val = nks[0] if nks else 0
                        elif isinstance(first, (int, float)):
                            val = int(first)
                    elif isinstance(bounds, dict) and bounds:
                        nks = [int(k) for k in bounds.keys() if str(k).lstrip("-").isdigit()]
                        val = nks[0] if nks else 0
                    elif isinstance(bounds, (int, float)):
                        val = int(bounds)
                    if val is not None:
                        car_props.append({"key": str(ak), "value": int(val)})
        for _ in range(qty):
            uid = _next_unique_item_uid(bag, prefix)
            entry: dict[str, Any] = {
                "uid": uid,
                "cid": cid_int,
                "count": 1,
                "level": lv,
                "type": itype,
                "cuid": "",
                "action": 0,
            }
            if car_props:
                entry["props"] = copy.deepcopy(car_props)
            bag.append(entry)
            created = entry
        return created

    for item in bag:
        if isinstance(item, dict) and int(item.get("cid", 0)) == cid_int and int(item.get("type", 1)) == itype:
            item["count"] = int(item.get("count", 0)) + qty
            return item

    entry = {
        "uid": f"item_{cid_int}",
        "cid": cid_int,
        "count": qty,
        "level": lv,
        "type": itype,
        "action": 0,
    }
    bag.append(entry)
    return entry


def get_currency(state: dict[str, Any], cid: int | str) -> int:
    """Return current balance of currency ``cid`` (including role exp 200000001)."""
    cid_int = int(cid)
    if cid_int == 200000001:
        return int((state.get("role") or {}).get("exp", 0) or 0)
    return int((state.get("currencies") or {}).get(str(cid_int), 0) or 0)


def get_item_count(state: dict[str, Any], cid: int | str) -> int:
    """Return total consumable count of ``cid`` in bag (excluding equipped/locked items)."""
    cid_int = int(cid)
    bag = state.get("bag")
    return sum(
        int(item.get("count", 0) or 0)
        for item in (bag if isinstance(bag, list) else [])
        if isinstance(item, dict)
        and int(item.get("cid", 0) or 0) == cid_int
        and str(item.get("cuid", "") or "") in ("", "0")
        and int(item.get("is_lock", 0) or 0) == 0
    )


def consume_item(
    state: dict[str, Any],
    cid: int | None = None,
    count: int = 1,
    item_uid: str | None = None,
) -> bool:
    """Consume ``count`` items by ``item_uid`` or ``cid``; returns False if insufficient."""
    need = int(count)
    if need <= 0:
        return True
    bag = state.get("bag")
    if not isinstance(bag, list):
        bag = []
        state["bag"] = bag

    if item_uid is not None:
        target_uid = str(item_uid)
        for idx, item in enumerate(bag):
            if isinstance(item, dict) and str(item.get("uid", "")) == target_uid:
                cur = int(item.get("count", 0))
                if cur < need:
                    return False
                if cur == need:
                    bag.pop(idx)
                else:
                    item["count"] = cur - need
                return True
        return False

    if cid is None:
        return False

    cid_int = int(cid)
    # Never consume equipped (cuid set) or locked (is_lock != 0) items when consuming by cid.
    matching = [
        item
        for item in bag
        if isinstance(item, dict)
        and int(item.get("cid", 0)) == cid_int
        and str(item.get("cuid", "") or "") in ("", "0")
        and int(item.get("is_lock", 0) or 0) == 0
    ]
    total = sum(int(item.get("count", 0)) for item in matching)
    if total < need:
        return False

    remaining = need
    to_remove: set[int] = set()
    for item in matching:
        if remaining <= 0:
            break
        cur = int(item.get("count", 0))
        if cur <= 0:
            continue
        take = min(cur, remaining)
        item["count"] = cur - take
        remaining -= take
        if item["count"] <= 0:
            to_remove.add(id(item))

    if to_remove:
        state["bag"] = [it for it in bag if id(it) not in to_remove]
    return True


def sync_partner_haveall(state: dict[str, Any]) -> list[int]:
    """Ensure ``partner_haveall`` contains every partner cid currently owned or previously seen."""
    have_raw = state.get("partner_haveall") if isinstance(state.get("partner_haveall"), list) else []
    seen: set[int] = set()
    result: list[int] = []
    for cid in have_raw:
        c = int(cid) if isinstance(cid, (int, str)) and str(cid).lstrip("-").isdigit() else 0
        if c > 0 and c not in seen:
            seen.add(c)
            result.append(c)
    partners = state.get("partners") if isinstance(state.get("partners"), list) else []
    for p in partners:
        if not isinstance(p, dict):
            continue
        c = int(p.get("cid", 0) or 0)
        if c > 0 and c not in seen:
            seen.add(c)
            result.append(c)
    state["partner_haveall"] = result
    return result


def add_partner(state: dict[str, Any], cid: int, level: int = 1, star: int = 0) -> dict[str, Any]:
    """Create a new partner instance using official combat spec, assign unique uid, and sync haveall."""
    cid_int = int(cid)
    lv = max(1, int(level))
    st = max(0, int(star))
    spec = get_partner_combat_spec(cid_int, level=lv, star=st)
    partner_cfg = get_table("partnerConfig")
    raw_p = partner_cfg.get(str(cid_int), {})
    partners = state.setdefault("partners", [])
    p_uid = _next_partner_uid(partners)
    entry = {
        "action": 0,
        "uid": p_uid,
        "cid": cid_int,
        "level": lv,
        "star": st,
        "is_task": 0,
        "is_team": 0,
        "power": spec["power"],
        "is_lock": 0,
        "carry": spec["carry"],
        "qual": int(raw_p.get("quality", spec.get("quality", 5))),
    }
    partners.append(entry)
    sync_partner_haveall(state)
    return entry


def remove_partner(state: dict[str, Any], p_uid: str) -> bool:
    """Remove partner ``p_uid`` and clean up teams, partner_equips, partner_cars, and bag cuid."""
    target_uid = str(p_uid)
    partners = state.get("partners", [])
    before = len(partners)
    state["partners"] = [p for p in partners if str(p.get("uid", "")) != target_uid]
    if len(state["partners"]) == before:
        return False

    for team in (state.get("teams") or {}).values():
        if isinstance(team, dict) and isinstance(team.get("form_list"), list):
            team["form_list"] = [
                e for e in team["form_list"]
                if str(e.get("value", "") if isinstance(e, dict) else e[1]) != target_uid
            ]

    for pmap_key in (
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
        if isinstance(state.get(pmap_key), dict):
            state[pmap_key].pop(target_uid, None)

    holy_shown = state.get("partner_holy_shown")
    if isinstance(holy_shown, list) and target_uid in holy_shown:
        state["partner_holy_shown"] = [x for x in holy_shown if str(x) != target_uid]

    assists = state.get("partner_assists")
    if isinstance(assists, dict):
        for k in [k for k, v in assists.items() if isinstance(v, dict) and str(v.get("u_uid", "")) == target_uid]:
            assists.pop(k, None)

    for other_p in state.get("partners", []):
        if str(other_p.get("assist_id", "")) == target_uid:
            other_p["assist_id"] = ""
            other_p["assist_state"] = 0
        if str(other_p.get("link_id", "")) == target_uid:
            other_p["link_id"] = "-1"

    for item in state.get("bag", []):
        if str(item.get("cuid", "")) == target_uid:
            item["cuid"] = ""

    recompute_all_powers(state)
    return True


def get_partner_talent_poten_extra_attrs(
    state: dict[str, Any],
    partner: dict[str, Any],
) -> dict[str, float]:
    """Compute partner talent/poten/training_props/extended-cultivation attrs cleanly without overlapping base attrs.

    NOTE: Does NOT re-count ``shenqi.stars`` or ``shenqi.tf_levels`` (already accounted for in
    ``get_partner_extra_attrs`` section 6b) or ``partner_drill.attrs`` keys (already in section 7).
    Safe against dirty/malformed save data of any type.
    """
    extra: dict[str, float] = {}
    if not isinstance(state, dict) or not isinstance(partner, dict):
        return extra

    def _safe_int(val: Any, default: int = 0) -> int:
        if isinstance(val, bool):
            return int(val)
        if isinstance(val, int):
            return val
        if isinstance(val, float):
            if not math.isfinite(val):
                return default
            try:
                return int(val)
            except (TypeError, ValueError, OverflowError):
                return default
        if isinstance(val, str):
            s = val.strip()
            if not s or not s.isascii():
                return default
            try:
                return int(s)
            except (TypeError, ValueError, OverflowError):
                return default
        return default

    def _safe_float_pct(val: Any, default: float = 0.0) -> float:
        if isinstance(val, bool):
            return float(int(val))
        if isinstance(val, (int, float)):
            f = float(val)
            return f if math.isfinite(f) else default
        if isinstance(val, str):
            s = val.strip()
            if not s:
                return default
            try:
                f = (float(s[:-1]) / 100.0) if s.endswith("%") else float(s)
                return f if math.isfinite(f) else default
            except (TypeError, ValueError, OverflowError):
                return default
        return default

    p_uid = str(partner.get("uid", "") or "")

    # 1. Talent (partner_talents -> partnerTalentLvUpConfig / partnerTalenStarUpConfig / partnerTalentSkillConfig)
    raw_talents = state.get("partner_talents")
    talent = raw_talents.get(p_uid) if isinstance(raw_talents, dict) else None
    if isinstance(talent, dict):
        series = _safe_int(talent.get("series", 0), 0)
        t_lv = _safe_int(talent.get("level", 0), 0)
        t_star = _safe_int(talent.get("star", 0), 0)
        if series > 0 and t_lv > 0:
            lv_cfg = get_table("partnerTalentLvUpConfig")
            lv_row = lv_cfg.get(str(t_lv)) if isinstance(lv_cfg, dict) else None
            if isinstance(lv_row, dict):
                attrs = lv_row.get(f"attribute_{series}") or lv_row.get("attribute_1") or {}
                if isinstance(attrs, dict):
                    for ak, av in attrs.items():
                        extra[str(ak)] = extra.get(str(ak), 0.0) + _safe_float_pct(av)
        if t_star > 0:
            star_cfg = get_table("partnerTalenStarUpConfig")
            star_row = star_cfg.get(str(t_star)) if isinstance(star_cfg, dict) else None
            if isinstance(star_row, dict):
                pct_map = {"1001": "3001", "1002": "3002", "1003": "3003", "1004": "3004"}
                attr_plus = star_row.get("attribute_plus")
                if isinstance(attr_plus, dict):
                    for ak, av in attr_plus.items():
                        mapped_k = pct_map.get(str(ak), str(ak))
                        extra[mapped_k] = extra.get(mapped_k, 0.0) + _safe_float_pct(av)
        raw_skills = talent.get("skills")
        if isinstance(raw_skills, (list, tuple)):
            skill_cfg = get_table("partnerTalentSkillConfig")
            passive_cfg = get_table("passiveSkillConfig")
            for sk_id in raw_skills:
                sk_int = _safe_int(sk_id, 0)
                if sk_int <= 0:
                    continue
                ts_row = skill_cfg.get(str(sk_int)) if isinstance(skill_cfg, dict) else None
                ps_id = _safe_int(ts_row.get("skill_id") if isinstance(ts_row, dict) else sk_int, 0)
                ps_row = passive_cfg.get(str(ps_id)) if (ps_id > 0 and isinstance(passive_cfg, dict)) else None
                if isinstance(ps_row, dict) and isinstance(ps_row.get("attribute"), dict):
                    for ak, av in ps_row["attribute"].items():
                        extra[str(ak)] = extra.get(str(ak), 0.0) + _safe_float_pct(av)

    # 2. Potential / Fatality slots (partner_poten)
    raw_bag = state.get("bag")
    bag_by_uid = {
        str(it.get("uid", "")): it
        for it in (raw_bag if isinstance(raw_bag, list) else [])
        if isinstance(it, dict) and it.get("uid")
    }
    raw_poten = state.get("partner_poten")
    poten = raw_poten.get(p_uid) if isinstance(raw_poten, dict) else None
    if isinstance(poten, dict):
        raw_slots = poten.get("slots")
        slots = [str(u) for u in (raw_slots if isinstance(raw_slots, (list, tuple)) else []) if str(u)]
        eq_cfg = get_table("equipmentConfig")
        for euid in slots:
            item = bag_by_uid.get(euid)
            if not item:
                continue
            m_lv = max(1, _safe_int(item.get("mythLv", 1), 1))
            st_lv = max(0, _safe_int(item.get("star", 0), 0))
            if m_lv > 1:
                extra["1001"] = extra.get("1001", 0.0) + (m_lv - 1) * 120.0
                extra["1002"] = extra.get("1002", 0.0) + (m_lv - 1) * 15.0
            if st_lv > 0:
                extra["1001"] = extra.get("1001", 0.0) + st_lv * 200.0
                extra["1002"] = extra.get("1002", 0.0) + st_lv * 25.0
            if str(item.get("cuid", "")) == p_uid:
                continue
            eq_row = eq_cfg.get(str(_safe_int(item.get("cid", 0), 0))) if isinstance(eq_cfg, dict) else None
            if isinstance(eq_row, dict) and isinstance(eq_row.get("attribute"), dict):
                for ak, av in eq_row["attribute"].items():
                    extra[str(ak)] = extra.get(str(ak), 0.0) + _safe_float_pct(av)
            raw_props = item.get("props")
            if isinstance(raw_props, (list, tuple)):
                for entry in raw_props:
                    if isinstance(entry, dict):
                        k, v = str(entry.get("key", "")), _safe_float_pct(entry.get("value", 0))
                    elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
                        k, v = str(entry[0]), _safe_float_pct(entry[1])
                    else:
                        continue
                    if k:
                        extra[k] = extra.get(k, 0.0) + v

    # 3. Uncounted partner.training_props (skipping keys already in partner_drill[uid].attrs)
    raw_drill = state.get("partner_drill")
    drill_rec = raw_drill.get(p_uid) if isinstance(raw_drill, dict) else None
    drill_attrs = drill_rec.get("attrs") if isinstance(drill_rec, dict) and isinstance(drill_rec.get("attrs"), dict) else {}
    raw_tp = partner.get("training_props")
    if isinstance(raw_tp, (list, tuple)):
        for tp in raw_tp:
            if isinstance(tp, dict):
                tk, tv = str(tp.get("key", "")), _safe_float_pct(tp.get("value", 0))
            elif isinstance(tp, (list, tuple)) and len(tp) >= 2:
                tk, tv = str(tp[0]), _safe_float_pct(tp[1])
            else:
                continue
            if tk and tk not in drill_attrs:
                extra[tk] = extra.get(tk, 0.0) + tv

    # 4. Partner temper slots (partner_temper)
    _core_stat_keys = {"1001", "1002", "1003", "1004"}
    raw_temper = state.get("partner_temper")
    temper_rec = raw_temper.get(p_uid) if isinstance(raw_temper, dict) else None
    if isinstance(temper_rec, dict) and isinstance(temper_rec.get("infos"), (list, tuple)):
        for slot_str in temper_rec["infos"]:
            parts = str(slot_str).split("_")
            if len(parts) >= 3:
                attr_id = _safe_int(parts[2], 0)
                if attr_id > 0:
                    if str(attr_id) in _core_stat_keys:
                        extra[str(attr_id)] = extra.get(str(attr_id), 0.0) + 180.0
                    else:
                        extra["1001"] = extra.get("1001", 0.0) + 150.0
                        extra["1002"] = extra.get("1002", 0.0) + 15.0

    # 5. Partner assist (assist_lv + assisting partner quality/level when assist_state == 1)
    if _safe_int(partner.get("assist_state", 0), 0) == 1 and partner.get("assist_id"):
        a_lv = max(1, _safe_int(partner.get("assist_lv", 1), 1))
        assist_uid = str(partner.get("assist_id", ""))
        assist_p = None
        raw_partners = state.get("partners")
        if isinstance(raw_partners, list):
            for cand in raw_partners:
                if isinstance(cand, dict) and str(cand.get("uid", "")) == assist_uid:
                    assist_p = cand
                    break
        a_qual = max(1, _safe_int((assist_p or {}).get("qual", 5), 5))
        a_p_lv = max(1, _safe_int((assist_p or {}).get("level", 1), 1))
        extra["1001"] = extra.get("1001", 0.0) + a_lv * 180.0 + a_qual * 30.0 + a_p_lv * 2.0
        extra["1002"] = extra.get("1002", 0.0) + a_lv * 18.0 + a_qual * 3.0

    # 6. Partner god equips (not already in equipmentConfig)
    raw_god_all = state.get("partner_god_equips")
    god_slots = raw_god_all.get(p_uid) if isinstance(raw_god_all, dict) else None
    if isinstance(god_slots, dict) and god_slots:
        eq_cfg = get_table("equipmentConfig")
        god_cfg = get_table("godEquipConfig")
        for g_uid in god_slots.values():
            g_item = bag_by_uid.get(str(g_uid))
            if not g_item:
                continue
            g_cid_str = str(_safe_int(g_item.get("cid", 0), 0))
            if isinstance(eq_cfg, dict) and g_cid_str in eq_cfg:
                continue
            g_row = god_cfg.get(g_cid_str) if isinstance(god_cfg, dict) else None
            if isinstance(g_row, dict) and isinstance(g_row.get("attribute"), dict):
                for ak, av in g_row["attribute"].items():
                    extra[str(ak)] = extra.get(str(ak), 0.0) + _safe_float_pct(av)
            else:
                extra["1001"] = extra.get("1001", 0.0) + 400.0
                extra["1002"] = extra.get("1002", 0.0) + 40.0
            g_star = max(0, _safe_int(g_item.get("star", 0), 0))
            if g_star > 0:
                extra["1001"] = extra.get("1001", 0.0) + g_star * 220.0
                extra["1002"] = extra.get("1002", 0.0) + g_star * 22.0
            raw_gprops = g_item.get("props")
            if isinstance(raw_gprops, (list, tuple)):
                for entry in raw_gprops:
                    if isinstance(entry, dict):
                        gk, gv = str(entry.get("key", "")), _safe_float_pct(entry.get("value", 0))
                    elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
                        gk, gv = str(entry[0]), _safe_float_pct(entry[1])
                    else:
                        continue
                    if gk:
                        extra[gk] = extra.get(gk, 0.0) + gv

    # 7. Skin stars, partner skins, brood_tujian, chuanji_awards, heaven_lv, partner_guizhen
    raw_sk_stars = state.get("partner_skin_stars")
    if isinstance(raw_sk_stars, dict):
        for sk_star in raw_sk_stars.values():
            s_val = _safe_int(sk_star, 0)
            if s_val > 0:
                extra["1001"] = extra.get("1001", 0.0) + s_val * 180.0
                extra["1002"] = extra.get("1002", 0.0) + s_val * 18.0

    raw_skins_all = state.get("partner_skins")
    raw_settings = state.get("settings")
    skin_cfg = get_table("partnerSkinConfig")
    if isinstance(skin_cfg, dict) and skin_cfg:
        cid_prefix = str(_safe_int(partner.get("cid", 0), 0))[:6]
        seen_skins: set[str] = set()

        def _iter_skin_ids(raw_val: Any) -> list[str]:
            if raw_val is None or isinstance(raw_val, (bool, dict)):
                return []
            items = raw_val if isinstance(raw_val, (list, tuple, set)) else [raw_val]
            out: list[str] = []
            for item in items:
                if item is None or isinstance(item, (bool, dict, list, tuple, set)):
                    continue
                if isinstance(item, float) and not math.isfinite(item):
                    continue
                s_id = str(item).strip()
                if s_id and s_id != "0":
                    out.append(s_id)
            return out

        def _apply_skin_attrs(sk_id: str) -> None:
            if sk_id in seen_skins:
                return
            seen_skins.add(sk_id)
            s_row = skin_cfg.get(sk_id)
            if isinstance(s_row, dict) and isinstance(s_row.get("attribute"), dict):
                for ak, av in s_row["attribute"].items():
                    extra[str(ak)] = extra.get(str(ak), 0.0) + _safe_float_pct(av)

        if isinstance(raw_skins_all, dict):
            for sk_id in _iter_skin_ids(raw_skins_all.get(p_uid)):
                _apply_skin_attrs(sk_id)

        global_skin_sources = []
        if isinstance(raw_skins_all, dict):
            global_skin_sources.append(raw_skins_all.get("_unlocked"))
        if isinstance(raw_settings, dict):
            global_skin_sources.append(raw_settings.get("unlocked_skins"))
        for g_src in global_skin_sources:
            for sk_id in _iter_skin_ids(g_src):
                if sk_id in seen_skins:
                    continue
                s_row = skin_cfg.get(sk_id)
                if not isinstance(s_row, dict):
                    continue
                is_shared = _safe_int(s_row.get("share", 0), 0) == 1
                res_id = str(s_row.get("res_id", "") or "").strip()
                if is_shared or not res_id or (cid_prefix and res_id[:6] == cid_prefix):
                    _apply_skin_attrs(sk_id)

    bt = state.get("brood_tujian")
    if isinstance(bt, dict):
        lit_raw = bt.get("lit")
        lit_cnt = len(lit_raw) if isinstance(lit_raw, (list, tuple, set, dict)) else 0
        star_aw = max(0, _safe_int(bt.get("star_awarded", 0), 0))
        if lit_cnt > 0 or star_aw > 0:
            extra["1001"] = extra.get("1001", 0.0) + lit_cnt * 160.0 + star_aw * 120.0
            extra["1002"] = extra.get("1002", 0.0) + lit_cnt * 16.0 + star_aw * 12.0

    cj = state.get("chuanji_awards")
    if isinstance(cj, dict):
        cj_p = cj.get("partner")
        cj_f = cj.get("fabao")
        cj_cnt = (len(cj_p) if isinstance(cj_p, (list, tuple, set, dict)) else 0) + (
            len(cj_f) if isinstance(cj_f, (list, tuple, set, dict)) else 0
        )
        if cj_cnt > 0:
            extra["1001"] = extra.get("1001", 0.0) + cj_cnt * 100.0
            extra["1002"] = extra.get("1002", 0.0) + cj_cnt * 10.0

    h_lv = max(0, _safe_int(partner.get("heaven_lv", 0), 0))
    if h_lv > 0:
        extra["1001"] = extra.get("1001", 0.0) + h_lv * 250.0
        extra["1002"] = extra.get("1002", 0.0) + h_lv * 25.0

    raw_gz = state.get("partner_guizhen")
    gz_rec = (raw_gz.get(p_uid) or raw_gz.get("_global")) if isinstance(raw_gz, dict) else None
    if isinstance(gz_rec, dict):
        gz_tiers = max(0, _safe_int(gz_rec.get("total_exp", 0), 0)) // 50
        if gz_tiers > 0:
            extra["1001"] = extra.get("1001", 0.0) + gz_tiers * 80.0
            extra["1002"] = extra.get("1002", 0.0) + gz_tiers * 8.0

    # 8. Formation level/star/stage + shenqi.team + soul.team_str + hun_level + holy_beast.skills
    fm_data = state.get("formation")
    if isinstance(fm_data, dict) and isinstance(fm_data.get("formations"), (list, tuple)):
        for fm in fm_data["formations"]:
            if not isinstance(fm, dict) or _safe_int(fm.get("activation", 0), 0) <= 0:
                continue
            lv_bonus = max(0, _safe_int(fm.get("lv", 1), 1) - 1)
            star_bonus = max(0, _safe_int(fm.get("star", 1), 1) - 1)
            stage_bonus = max(0, _safe_int(fm.get("stage", 0), 0))
            if lv_bonus or star_bonus or stage_bonus:
                mul = 1.0 if _safe_int(fm.get("is_team", 0), 0) else 0.5
                hp_add = (lv_bonus * 80.0 + star_bonus * 200.0 + stage_bonus * 150.0) * mul
                extra["1001"] = extra.get("1001", 0.0) + hp_add
                extra["1002"] = extra.get("1002", 0.0) + hp_add * 0.1

    sq = state.get("shenqi")
    if isinstance(sq, dict) and isinstance(sq.get("team"), dict):
        sq_team_cnt = 0
        for slots in sq["team"].values():
            if isinstance(slots, (list, tuple)):
                sq_team_cnt += sum(1 for sid in slots if _safe_int(sid, 0) > 0)
        if sq_team_cnt > 0:
            extra["1001"] = extra.get("1001", 0.0) + sq_team_cnt * 150.0
            extra["1002"] = extra.get("1002", 0.0) + sq_team_cnt * 15.0

    soul = state.get("soul")
    if isinstance(soul, dict):
        soul_team_str = str(soul.get("team_str", "") or "")
        if soul_team_str:
            deployed_souls = sum(1 for seg in soul_team_str.split("#") if seg.isdigit() and int(seg) > 0)
            if deployed_souls > 0:
                extra["1001"] = extra.get("1001", 0.0) + deployed_souls * 180.0
                extra["1002"] = extra.get("1002", 0.0) + deployed_souls * 18.0

    hun_lv = max(0, _safe_int(partner.get("hun_level", 0), 0))
    if hun_lv > 0:
        extra["1001"] = extra.get("1001", 0.0) + hun_lv * 200.0
        extra["1002"] = extra.get("1002", 0.0) + hun_lv * 25.0

    hb = state.get("holy_beast")
    hb_skills = hb.get("skills") if isinstance(hb, dict) else None
    if isinstance(hb_skills, dict) and hb_skills:
        hb_sk_cnt = sum(1 for v in hb_skills.values() if v)
        if hb_sk_cnt > 0:
            extra["1001"] = extra.get("1001", 0.0) + hb_sk_cnt * 200.0
            extra["1002"] = extra.get("1002", 0.0) + hb_sk_cnt * 20.0

    return extra


def get_partner_extra_attrs(
    state: dict[str, Any],
    partner: dict[str, Any],
    *,
    include_talents_poten: bool = True,
) -> dict[str, float]:
    """Aggregate guild skills, camp flag bonuses, equipped gear/car stats, and talent/poten attrs for ``partner``.

    ``include_talents_poten`` defaults to ``True`` (R20A unified power closure after R19B B-line deduplication),
    ensuring zero combat delta across 10001/10002/10201/10401 and all cultivation handlers.
    """
    extra: dict[str, float] = {}
    if not isinstance(state, dict) or not isinstance(partner, dict):
        return extra

    def _safe_int(val: Any, default: int = 0) -> int:
        if isinstance(val, bool):
            return int(val)
        if isinstance(val, int):
            return val
        if isinstance(val, float):
            if not math.isfinite(val):
                return default
            try:
                return int(val)
            except (TypeError, ValueError, OverflowError):
                return default
        if isinstance(val, str):
            s = val.strip()
            if not s or not s.isascii():
                return default
            try:
                return int(s)
            except (TypeError, ValueError, OverflowError):
                return default
        if isinstance(val, (list, tuple)):
            return len(val)
        return default

    def _safe_float(val: Any, default: float = 0.0) -> float:
        if isinstance(val, bool):
            return float(int(val))
        if isinstance(val, (int, float)):
            f = float(val)
            return f if math.isfinite(f) else default
        if isinstance(val, str):
            try:
                f = float(val.strip())
                return f if math.isfinite(f) else default
            except (TypeError, ValueError, OverflowError):
                return default
        return default

    def _iter_entries(container: Any) -> list[Any]:
        if isinstance(container, dict):
            return list(container.values())
        if isinstance(container, (list, tuple, set)):
            return list(container)
        return []

    def _merge_attr_map(attrs: Any, scale: float = 1.0) -> bool:
        merged = False
        if isinstance(attrs, dict):
            for ak, av in attrs.items():
                k_str = str(ak)
                if k_str:
                    extra[k_str] = extra.get(k_str, 0.0) + _safe_float(av, 0.0) * scale
                    merged = True
        elif isinstance(attrs, (list, tuple)):
            for entry in attrs:
                if isinstance(entry, dict):
                    k_str = str(entry.get("key", ""))
                    val = _safe_float(entry.get("value", 0), 0.0)
                elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
                    k_str = str(entry[0])
                    val = _safe_float(entry[1], 0.0)
                else:
                    continue
                if k_str:
                    extra[k_str] = extra.get(k_str, 0.0) + val * scale
                    merged = True
        return merged

    p_uid = str(partner.get("uid", ""))
    cid = _safe_int(partner.get("cid", 0), 0)

    partner_cfg = get_table("partnerConfig")
    p_cfg_row = partner_cfg.get(str(cid)) if isinstance(partner_cfg, dict) else None
    camp = _safe_int((p_cfg_row or {}).get("camp", 1) if isinstance(p_cfg_row, dict) else 1, 1)

    # 1. 宗族仙术 (guildskillConfig)
    guild_cfg = get_table("guildskillConfig")
    guild_obj = state.get("guild")
    guild_skills = guild_obj.get("skills") if isinstance(guild_obj, dict) else None
    if isinstance(guild_skills, dict) and isinstance(guild_cfg, dict):
        for sk_idx, sk_lv in guild_skills.items():
            lv_int = _safe_int(sk_lv, 0)
            if lv_int <= 0:
                continue
            row = guild_cfg.get(str(lv_int))
            if isinstance(row, dict):
                attrs = row.get(f"attribute_{sk_idx}")
                if isinstance(attrs, dict):
                    for ak, av in attrs.items():
                        k_str = str(ak)
                        extra[k_str] = extra.get(k_str, 0.0) + _safe_float(av, 0.0)

    # 2. 阵营战旗 (campFlagConfig + campFlagDegreeConfig 升阶百分比/速度)
    flag_cfg = get_table("campFlagConfig")
    flag_state = state.get("camp_flag")
    if isinstance(flag_state, dict):
        flag_levels = flag_state.get("levels")
        flag_lv = _safe_int(flag_levels.get(str(camp), 1), 1) if isinstance(flag_levels, dict) else 1
        flag_row = flag_cfg.get(str(flag_lv)) if isinstance(flag_cfg, dict) else None
        if isinstance(flag_row, dict):
            attrs = flag_row.get(f"attribute_{camp}")
            if isinstance(attrs, dict):
                for ak, av in attrs.items():
                    k_str = str(ak)
                    extra[k_str] = extra.get(k_str, 0.0) + _safe_float(av, 0.0)

        flag_steps = flag_state.get("steps")
        flag_step = _safe_int(flag_steps.get(str(camp), 0), 0) if isinstance(flag_steps, dict) else 0
        if flag_step > 0:
            deg_cfg = get_table("campFlagDegreeConfig")
            deg_row = deg_cfg.get(str(100 * camp + flag_step)) if isinstance(deg_cfg, dict) else None
            if isinstance(deg_row, dict) and isinstance(deg_row.get("attribute"), dict):
                for ak, av in deg_row["attribute"].items():
                    k_str = str(ak)
                    extra[k_str] = extra.get(k_str, 0.0) + _safe_float(av, 0.0)
            else:
                extra["2001"] = extra.get("2001", 0.0) + flag_step * 0.05
                extra["2002"] = extra.get("2002", 0.0) + flag_step * 0.05
                extra["1004"] = extra.get("1004", 0.0) + flag_step * 40.0

    # 3. 已穿戴装备与法宝 (equipmentConfig + item.props)
    eq_cfg = get_table("equipmentConfig")
    raw_bag = [it for it in _iter_entries(state.get("bag")) if isinstance(it, dict)]
    bag_by_uid = {str(it.get("uid", "")): it for it in raw_bag if it.get("uid")}
    equipped_uids: list[str] = []
    seen_uids: set[str] = set()

    peq_all = state.get("partner_equips")
    peq_for_p = peq_all.get(p_uid) if isinstance(peq_all, dict) else None
    for item_uid in _iter_entries(peq_for_p):
        u_str = str(item_uid)
        if u_str and u_str not in seen_uids:
            seen_uids.add(u_str)
            equipped_uids.append(u_str)

    pcars_all = state.get("partner_cars")
    car_uid = pcars_all.get(p_uid) if isinstance(pcars_all, dict) else None
    if car_uid:
        u_str = str(car_uid)
        if u_str not in seen_uids:
            seen_uids.add(u_str)
            equipped_uids.append(u_str)

    for it in raw_bag:
        if str(it.get("cuid", "")) == p_uid and it.get("uid"):
            u_str = str(it["uid"])
            if u_str not in seen_uids:
                seen_uids.add(u_str)
                equipped_uids.append(u_str)

    equipped_cids: set[int] = set()
    insc_cfg = get_table("equipmentInscriptionConfig")
    raw_insc = state.get("equip_inscriptions")
    equip_inscriptions = raw_insc if isinstance(raw_insc, dict) else {}
    raw_car_up = state.get("car_upgrades")
    car_upgrades = raw_car_up if isinstance(raw_car_up, dict) else {}
    car_up_cfg = get_table("carUpgradeConfig")
    car_base_list = (car_up_cfg.get("attibute_base") or {}).get("list") or {}

    for item_uid in equipped_uids:
        item = bag_by_uid.get(item_uid)
        if not item:
            continue
        item_cid = _safe_int(item.get("cid", 0), 0)
        if item_cid > 0:
            equipped_cids.add(item_cid)
        eq_row = eq_cfg.get(str(item_cid)) if isinstance(eq_cfg, dict) else None
        raw_eq_attrs = eq_row.get("attribute") if isinstance(eq_row, dict) else None
        eq_attrs = raw_eq_attrs if isinstance(raw_eq_attrs, dict) else {}
        for ak, av in eq_attrs.items():
            k_str = str(ak)
            extra[k_str] = extra.get(k_str, 0.0) + _safe_float(av, 0.0)

        # 3a. 装备铭文加成 (equipmentInscriptionConfig)
        insc_id = equip_inscriptions.get(item_uid) or item.get("equip_ins")
        if insc_id and eq_attrs:
            insc_row = insc_cfg.get(str(insc_id)) if isinstance(insc_cfg, dict) else None
            if isinstance(insc_row, dict):
                insc_camp = _safe_int(insc_row.get("camp", 0), 0)
                if insc_camp == 0 or insc_camp == camp:
                    m_pct = re.search(r"\+(\d+(?:\.\d+)?)%", str(insc_row.get("dec_hui", "")))
                    insc_pct = (_safe_float(m_pct.group(1), 20.0) / 100.0) if m_pct else 0.20
                    for ak, av in eq_attrs.items():
                        k_str = str(ak)
                        extra[k_str] = extra.get(k_str, 0.0) + _safe_float(av, 0.0) * insc_pct

        # 3b. 道具自身属性 & 法宝进阶 (props + car_upgrades)
        car_lv_mul = 0.0
        cu = car_upgrades.get(item_uid)
        if isinstance(cu, dict):
            cu_lv = _safe_int(cu.get("lv", 1), 1)
            if cu_lv > 1:
                car_lv_mul = _safe_float(
                    car_base_list.get(str(cu_lv), 0.1 * (cu_lv - 1)) if isinstance(car_base_list, dict) else 0.1 * (cu_lv - 1),
                    0.0,
                )
            cu_attrs = cu.get("attrs")
            if isinstance(cu_attrs, dict):
                for ak, av in cu_attrs.items():
                    k_str = str(ak)
                    extra[k_str] = extra.get(k_str, 0.0) + _safe_float(av, 0.0)
            elif isinstance(cu_attrs, (list, tuple)):
                for entry in cu_attrs:
                    if isinstance(entry, dict):
                        k_str = str(entry.get("key", ""))
                        val = _safe_float(entry.get("value", 0), 0.0)
                    elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
                        k_str = str(entry[0])
                        val = _safe_float(entry[1], 0.0)
                    else:
                        continue
                    if k_str:
                        extra[k_str] = extra.get(k_str, 0.0) + val

        props = item.get("props")
        if isinstance(props, dict):
            for ak, av in props.items():
                k_str = str(ak)
                extra[k_str] = extra.get(k_str, 0.0) + _safe_float(av, 0.0) * (1.0 + car_lv_mul)
        elif isinstance(props, (list, tuple)):
            for entry in props:
                if isinstance(entry, dict):
                    k_str = str(entry.get("key", ""))
                    val = _safe_float(entry.get("value", 0), 0.0)
                elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
                    k_str = str(entry[0])
                    val = _safe_float(entry[1], 0.0)
                else:
                    continue
                if k_str:
                    extra[k_str] = extra.get(k_str, 0.0) + val * (1.0 + car_lv_mul)

    # 4. 装备套装加成 (equipmentSuitConfig)
    if equipped_cids:
        suit_cfg = get_table("equipmentSuitConfig")
        for s_row in (suit_cfg.values() if isinstance(suit_cfg, dict) else ()):
            if not isinstance(s_row, dict):
                continue
            suit_set = {_safe_int(x, 0) for x in _iter_entries(s_row.get("suit")) if _safe_int(x, 0) > 0}
            matched = len(equipped_cids & suit_set)
            if matched < 2:
                continue
            for cnt_str, attrs in (s_row.get("attribute") or {}).items():
                cnt_need = _safe_int(cnt_str, 0)
                if cnt_need > 0 and matched >= cnt_need and isinstance(attrs, dict):
                    for ak, av in attrs.items():
                        k_str = str(ak)
                        extra[k_str] = extra.get(k_str, 0.0) + _safe_float(av, 0.0)

    # 5. 已激活羁绊 (partnerFetterConfig)
    active_fetters = _iter_entries(state.get("partner_fetters"))
    if active_fetters:
        fetter_cfg = get_table("partnerFetterConfig")
        p_same_id = _safe_int((p_cfg_row or {}).get("same_id", 0) if isinstance(p_cfg_row, dict) else 0, 0)
        for fid in active_fetters:
            f_row = fetter_cfg.get(str(fid)) if isinstance(fetter_cfg, dict) else None
            if not isinstance(f_row, dict):
                continue
            f_list = [_safe_int(x, 0) for x in _iter_entries(f_row.get("fetter")) if _safe_int(x, 0) > 0]
            f_same_ids = {
                _safe_int((partner_cfg.get(str(fc), {}) or {}).get("same_id", 0), 0)
                for fc in f_list
            }
            if cid in f_list or (p_same_id > 0 and p_same_id in f_same_ids):
                _merge_attr_map(f_row.get("attribute"))

    # 6. 神器全局加成 (lookerlevelConfig + stones/treasures/fetters)
    raw_sq = state.get("shenqi")
    sq = raw_sq if isinstance(raw_sq, dict) else {}
    sq_unlocked = [_safe_int(x, 0) for x in _iter_entries(sq.get("unlocked")) if _safe_int(x, 0) > 0]
    raw_sq_lv = sq.get("levels")
    sq_levels = raw_sq_lv if isinstance(raw_sq_lv, dict) else {}
    raw_sq_fg = sq.get("forge")
    sq_forge = raw_sq_fg if isinstance(raw_sq_fg, dict) else {}
    ll_cfg = get_table("lookerlevelConfig")
    if isinstance(ll_cfg, dict) and ll_cfg and sq_unlocked:
        sorted_ll = sorted((k for k in ll_cfg if str(k).isdigit()), key=int)
        for sq_id in sq_unlocked:
            lv = _safe_int(sq_levels.get(str(sq_id), 1), 1)
            forge_lv = _safe_int(sq_forge.get(str(sq_id), 0), 0)
            if sq_id == 1 and lv <= 1 and forge_lv <= 0 and len(sq_unlocked) == 1:
                continue
            if sorted_ll:
                ll_idx = min(len(sorted_ll) - 1, max(0, lv - 1))
                ll_row = ll_cfg.get(sorted_ll[ll_idx]) or {}
                attrs = (ll_row.get("attribute") or {}).get(str(sq_id)) if isinstance(ll_row, dict) and isinstance(ll_row.get("attribute"), dict) else None
                _merge_attr_map(attrs)
            if forge_lv > 0:
                extra["1001"] = extra.get("1001", 0.0) + forge_lv * 200.0
                extra["1002"] = extra.get("1002", 0.0) + forge_lv * 20.0

    for st_entry in _iter_entries(sq.get("stones")):
        if isinstance(st_entry, dict):
            if not _merge_attr_map(st_entry.get("attrs") or st_entry.get("attribute")):
                st_lv = max(1, _safe_int(st_entry.get("lv", st_entry.get("level", 1)), 1))
                extra["1001"] = extra.get("1001", 0.0) + st_lv * 150.0
                extra["1002"] = extra.get("1002", 0.0) + st_lv * 15.0
                extra["1003"] = extra.get("1003", 0.0) + st_lv * 10.0
        else:
            st_lv = _safe_int(st_entry, 0)
            if st_lv > 0:
                extra["1001"] = extra.get("1001", 0.0) + st_lv * 150.0
                extra["1002"] = extra.get("1002", 0.0) + st_lv * 15.0
                extra["1003"] = extra.get("1003", 0.0) + st_lv * 10.0

    for tr_entry in _iter_entries(sq.get("treasures")):
        if isinstance(tr_entry, dict):
            if not _merge_attr_map(tr_entry.get("attrs") or tr_entry.get("attribute")):
                tr_lv = max(1, _safe_int(tr_entry.get("lv", tr_entry.get("level", 1)), 1))
                tr_star = max(0, _safe_int(tr_entry.get("star", 0), 0))
                extra["1001"] = extra.get("1001", 0.0) + tr_lv * 300.0 + tr_star * 400.0
                extra["1002"] = extra.get("1002", 0.0) + tr_lv * 30.0 + tr_star * 40.0
        else:
            tr_lv = _safe_int(tr_entry, 0)
            if tr_lv > 0:
                extra["1001"] = extra.get("1001", 0.0) + tr_lv * 300.0
                extra["1002"] = extra.get("1002", 0.0) + tr_lv * 30.0

    for _ft in _iter_entries(sq.get("fetters")):
        if isinstance(_ft, dict) and _merge_attr_map(_ft.get("attrs") or _ft.get("attribute")):
            continue
        extra["1001"] = extra.get("1001", 0.0) + 400.0
        extra["1002"] = extra.get("1002", 0.0) + 40.0
        extra["1003"] = extra.get("1003", 0.0) + 25.0

    # 6b. 神器升星/天赋/觉醒/共鸣/技能 + 家仆养成 (jiali)
    for sq_star in _iter_entries(sq.get("stars")):
        st_val = _safe_int(sq_star, 1)
        if st_val > 1:
            extra["1001"] = extra.get("1001", 0.0) + (st_val - 1) * 600.0
            extra["1002"] = extra.get("1002", 0.0) + (st_val - 1) * 60.0
            extra["1003"] = extra.get("1003", 0.0) + (st_val - 1) * 35.0
            extra["2001"] = extra.get("2001", 0.0) + (st_val - 1) * 0.015
            extra["2002"] = extra.get("2002", 0.0) + (st_val - 1) * 0.015
    for tf_lv in _iter_entries(sq.get("tf_levels")):
        tf_val = _safe_int(tf_lv, 0)
        if tf_val > 0:
            extra["1001"] = extra.get("1001", 0.0) + tf_val * 350.0
            extra["1002"] = extra.get("1002", 0.0) + tf_val * 35.0
            extra["1003"] = extra.get("1003", 0.0) + tf_val * 20.0
            extra["1004"] = extra.get("1004", 0.0) + tf_val * 3.0
    for sq_sub_key, hp_u, atk_u, def_u in (("awakes", 500.0, 50.0, 30.0), ("links", 450.0, 45.0, 25.0), ("skills", 300.0, 30.0, 18.0)):
        for sv in _iter_entries(sq.get(sq_sub_key)):
            if isinstance(sv, dict) and _merge_attr_map(sv.get("attrs") or sv.get("attribute")):
                continue
            sv_lv = _safe_int(sv.get("lv", sv.get("level", 1)) if isinstance(sv, dict) else sv, 0)
            if sv_lv > 0:
                extra["1001"] = extra.get("1001", 0.0) + sv_lv * hp_u
                extra["1002"] = extra.get("1002", 0.0) + sv_lv * atk_u
                extra["1003"] = extra.get("1003", 0.0) + sv_lv * def_u

    jiali_map = state.get("jiali") or {}
    if isinstance(jiali_map, dict):
        for jid, jmap in jiali_map.items():
            if not isinstance(jmap, dict):
                continue
            j_lv = _safe_int(jmap.get("level", 1), 1)
            j_lw = _safe_int(jmap.get("liwu_num", 0), 0)
            j_plv = _safe_int(jmap.get("part_level", 1), 1)
            if j_lv > 1:
                extra["1001"] = extra.get("1001", 0.0) + (j_lv - 1) * 450.0
                extra["1002"] = extra.get("1002", 0.0) + (j_lv - 1) * 45.0
                extra["1003"] = extra.get("1003", 0.0) + (j_lv - 1) * 25.0
            if j_lw > 0:
                extra["1001"] = extra.get("1001", 0.0) + j_lw * 180.0
                extra["1002"] = extra.get("1002", 0.0) + j_lw * 18.0
            if j_plv > 1:
                extra["1001"] = extra.get("1001", 0.0) + (j_plv - 1) * 260.0
                extra["1002"] = extra.get("1002", 0.0) + (j_plv - 1) * 26.0
                extra["1003"] = extra.get("1003", 0.0) + (j_plv - 1) * 15.0
            for jsk_v in _iter_entries(jmap.get("skills")):
                jsk_lv = _safe_int(jsk_v, 0)
                if jsk_lv > 0:
                    extra["1001"] = extra.get("1001", 0.0) + jsk_lv * 200.0
                    extra["1002"] = extra.get("1002", 0.0) + jsk_lv * 20.0

    # 7. 异兽洗髓属性加成 (partner_drill)
    raw_drill = state.get("partner_drill")
    drill = raw_drill.get(p_uid) if isinstance(raw_drill, dict) else None
    if isinstance(drill, dict):
        _merge_attr_map(drill.get("attrs"))

    # 8. 星魂系统加成 (soul)
    soul = state.get("soul") or {}
    if isinstance(soul, dict):
        for s_item in _iter_entries(soul.get("items")):
            if not isinstance(s_item, dict):
                continue
            if not _merge_attr_map(s_item.get("attrs") or s_item.get("attribute")):
                s_lv = max(0, _safe_int(s_item.get("lv", s_item.get("level", 0)), 0))
                s_star = max(0, _safe_int(s_item.get("star", 0), 0))
                extra["1001"] = extra.get("1001", 0.0) + s_lv * 200.0 + s_star * 250.0
                extra["1002"] = extra.get("1002", 0.0) + s_lv * 20.0 + s_star * 25.0
                extra["1003"] = extra.get("1003", 0.0) + s_lv * 12.0 + s_star * 15.0
        for c_val in _iter_entries(soul.get("chart")):
            if isinstance(c_val, dict):
                if not _merge_attr_map(c_val.get("attrs")):
                    c_lv = _safe_int(c_val.get("lv", c_val.get("level", 1)), 1)
                    if c_lv > 0:
                        extra["1001"] = extra.get("1001", 0.0) + c_lv * 120.0
                        extra["1002"] = extra.get("1002", 0.0) + c_lv * 12.0
            else:
                c_lv = _safe_int(c_val, 0)
                if c_lv > 0:
                    extra["1001"] = extra.get("1001", 0.0) + c_lv * 120.0
                    extra["1002"] = extra.get("1002", 0.0) + c_lv * 12.0
        tujian_cnt = len(_iter_entries(soul.get("tujian")))
        if tujian_cnt > 0:
            extra["1001"] = extra.get("1001", 0.0) + tujian_cnt * 100.0
            extra["1002"] = extra.get("1002", 0.0) + tujian_cnt * 10.0

    # 9. 石碑系统加成 (stele)
    stele = state.get("stele") or {}
    if isinstance(stele, dict):
        st_lv = _safe_int(stele.get("lv", 1), 1)
        if st_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (st_lv - 1) * 180.0
            extra["1002"] = extra.get("1002", 0.0) + (st_lv - 1) * 18.0
            extra["1003"] = extra.get("1003", 0.0) + (st_lv - 1) * 10.0
        for sb_item in _iter_entries(stele.get("items")):
            if isinstance(sb_item, dict):
                if not _merge_attr_map(sb_item.get("attrs") or sb_item.get("attribute")):
                    ilv = max(1, _safe_int(sb_item.get("lv", sb_item.get("level", 1)), 1))
                    extra["1001"] = extra.get("1001", 0.0) + ilv * 220.0
                    extra["1002"] = extra.get("1002", 0.0) + ilv * 22.0
        for _lk in _iter_entries(stele.get("links")):
            extra["1001"] = extra.get("1001", 0.0) + 300.0
            extra["1002"] = extra.get("1002", 0.0) + 30.0

    # 10. 圣兽与血脉加成 (holy_beast)
    hb = state.get("holy_beast") or {}
    if isinstance(hb, dict):
        beasts = hb.get("beasts") or []
        team_ids = {str(x) for x in _iter_entries(hb.get("team")) if str(x)}
        for b in _iter_entries(beasts):
            if not isinstance(b, dict):
                continue
            b_uid = str(b.get("uid", b.get("id", "")))
            if team_ids and b_uid not in team_ids:
                continue
            if not _merge_attr_map(b.get("attrs") or b.get("attribute")):
                blv = max(1, _safe_int(b.get("lv", b.get("level", 1)), 1))
                bstar = max(0, _safe_int(b.get("star", 0), 0))
                extra["1001"] = extra.get("1001", 0.0) + blv * 250.0 + bstar * 500.0
                extra["1002"] = extra.get("1002", 0.0) + blv * 25.0 + bstar * 50.0
                extra["1003"] = extra.get("1003", 0.0) + blv * 15.0 + bstar * 30.0
        for bl_val in _iter_entries(hb.get("bloods")):
            if isinstance(bl_val, dict):
                if not _merge_attr_map(bl_val.get("attrs")):
                    bl_lv = _safe_int(bl_val.get("lv", bl_val.get("level", 1)), 1)
                    if bl_lv > 0:
                        extra["1001"] = extra.get("1001", 0.0) + bl_lv * 150.0
                        extra["1002"] = extra.get("1002", 0.0) + bl_lv * 15.0
            else:
                bl_lv = _safe_int(bl_val, 0)
                if bl_lv > 0:
                    extra["1001"] = extra.get("1001", 0.0) + bl_lv * 150.0
                    extra["1002"] = extra.get("1002", 0.0) + bl_lv * 15.0

    # 11. 仙侣系统加成 (xianlv)
    xl = state.get("xianlv") or {}
    if isinstance(xl, dict):
        xl_lv = _safe_int(xl.get("lv", 1), 1)
        if xl_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (xl_lv - 1) * 240.0
            extra["1002"] = extra.get("1002", 0.0) + (xl_lv - 1) * 24.0
            extra["1003"] = extra.get("1003", 0.0) + (xl_lv - 1) * 14.0
        for eq_val in _iter_entries(xl.get("equips")):
            if isinstance(eq_val, dict):
                if not _merge_attr_map(eq_val.get("attrs")):
                    el_lv = max(1, _safe_int(eq_val.get("lv", eq_val.get("level", 1)), 1))
                    extra["1001"] = extra.get("1001", 0.0) + el_lv * 160.0
                    extra["1002"] = extra.get("1002", 0.0) + el_lv * 16.0
        for key_name in ("talents", "shenmo", "yuhua"):
            for sub_val in _iter_entries(xl.get(key_name)):
                if isinstance(sub_val, dict):
                    if _merge_attr_map(sub_val.get("attrs")):
                        continue
                    sub_lv = _safe_int(sub_val.get("lv", sub_val.get("level", 1)), 1)
                else:
                    sub_lv = _safe_int(sub_val, 0)
                if sub_lv > 0:
                    extra["1001"] = extra.get("1001", 0.0) + sub_lv * 120.0
                    extra["1002"] = extra.get("1002", 0.0) + sub_lv * 12.0
        xl_yh_sk = len(_iter_entries(xl.get("yuhua_skills")))
        if xl_yh_sk > 0:
            extra["1001"] = extra.get("1001", 0.0) + xl_yh_sk * 120.0
            extra["1002"] = extra.get("1002", 0.0) + xl_yh_sk * 12.0
        xl_collect = len(_iter_entries(xl.get("skins"))) + len(_iter_entries(xl.get("gallery"))) + len(_iter_entries(xl.get("links")))
        if xl_collect > 0:
            extra["1001"] = extra.get("1001", 0.0) + xl_collect * 200.0
            extra["1002"] = extra.get("1002", 0.0) + xl_collect * 20.0
        for sk_val in _iter_entries(xl.get("skins")):
            if isinstance(sk_val, dict):
                sk_star = max(1, _safe_int(sk_val.get("star", 1), 1))
                sk_sh = max(0, _safe_int(sk_val.get("shenghua", 0), 0))
                if sk_star > 1:
                    extra["1001"] = extra.get("1001", 0.0) + (sk_star - 1) * 300.0
                    extra["1002"] = extra.get("1002", 0.0) + (sk_star - 1) * 30.0
                    extra["1003"] = extra.get("1003", 0.0) + (sk_star - 1) * 18.0
                if sk_sh > 0:
                    extra["1001"] = extra.get("1001", 0.0) + sk_sh * 200.0
                    extra["1002"] = extra.get("1002", 0.0) + sk_sh * 20.0

    # 12. 本命系统加成 (natal)
    natal = state.get("natal") or {}
    if isinstance(natal, dict):
        nt_lv = _safe_int(natal.get("lv", 1), 1)
        if nt_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (nt_lv - 1) * 260.0
            extra["1002"] = extra.get("1002", 0.0) + (nt_lv - 1) * 26.0
            extra["1003"] = extra.get("1003", 0.0) + (nt_lv - 1) * 15.0
        for col_name in ("links", "huaxing", "jiban"):
            for entry in _iter_entries(natal.get(col_name)):
                if isinstance(entry, dict) and _merge_attr_map(entry.get("attrs") or entry.get("attribute")):
                    continue
                extra["1001"] = extra.get("1001", 0.0) + 320.0
                extra["1002"] = extra.get("1002", 0.0) + 32.0
        for map_name in ("jinhua", "talent", "st"):
            for sub_val in _iter_entries(natal.get(map_name)):
                if isinstance(sub_val, dict):
                    if _merge_attr_map(sub_val.get("attrs") or sub_val.get("attribute")):
                        continue
                    sub_lv = _safe_int(sub_val.get("lv", sub_val.get("level", 1)), 1)
                else:
                    sub_lv = _safe_int(sub_val, 0)
                if sub_lv > 0:
                    extra["1001"] = extra.get("1001", 0.0) + sub_lv * 140.0
                    extra["1002"] = extra.get("1002", 0.0) + sub_lv * 14.0

    # 13b. 神兵系统加成 (shenbing)
    sb = state.get("shenbing") or {}
    if isinstance(sb, dict):
        sb_tj = _safe_int(sb.get("tujian_level", 0), 0)
        if sb_tj > 0:
            extra["1001"] = extra.get("1001", 0.0) + sb_tj * 300.0
            extra["1002"] = extra.get("1002", 0.0) + sb_tj * 30.0
            extra["1003"] = extra.get("1003", 0.0) + sb_tj * 18.0
        for s_item in _iter_entries(sb.get("items")):
            if not isinstance(s_item, dict):
                continue
            s_lv = max(1, _safe_int(s_item.get("level", s_item.get("lv", 1)), 1))
            s_star = max(1, _safe_int(s_item.get("star", 1), 1))
            equipped_bonus = 1 if (s_item.get("cuid_list") or []) else 0
            extra["1001"] = extra.get("1001", 0.0) + s_lv * 220.0 + s_star * 280.0 + equipped_bonus * 350.0
            extra["1002"] = extra.get("1002", 0.0) + s_lv * 22.0 + s_star * 28.0 + equipped_bonus * 35.0
            extra["1003"] = extra.get("1003", 0.0) + s_lv * 14.0 + s_star * 16.0 + equipped_bonus * 20.0

    # 13. 藏宝阁扩展加成 (treasure_ext)
    tr_ext = state.get("treasure_ext") or {}
    if isinstance(tr_ext, dict):
        te_lv = _safe_int(tr_ext.get("lv", 1), 1)
        if te_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (te_lv - 1) * 200.0
            extra["1002"] = extra.get("1002", 0.0) + (te_lv - 1) * 20.0
            extra["1003"] = extra.get("1003", 0.0) + (te_lv - 1) * 12.0
        for t_item in _iter_entries(tr_ext.get("items")):
            if isinstance(t_item, dict):
                if _merge_attr_map(t_item.get("attrs") or t_item.get("attribute")):
                    continue
                ilv = max(1, _safe_int(t_item.get("lv", t_item.get("level", 1)), 1))
                extra["1001"] = extra.get("1001", 0.0) + ilv * 220.0
                extra["1002"] = extra.get("1002", 0.0) + ilv * 22.0

    # 14. 仙脉系统加成 (xianmai)
    xm = state.get("xianmai") or {}
    if isinstance(xm, dict):
        xm_floor = _safe_int(xm.get("Tower_floor", 1), 1)
        if xm_floor > 1:
            extra["1001"] = extra.get("1001", 0.0) + (xm_floor - 1) * 120.0
            extra["1002"] = extra.get("1002", 0.0) + (xm_floor - 1) * 12.0
        for b_val in _iter_entries(xm.get("builds")):
            if isinstance(b_val, dict):
                if _merge_attr_map(b_val.get("attrs") or b_val.get("attribute")):
                    continue
                b_lv = _safe_int(b_val.get("lv", b_val.get("level", 1)), 1)
            else:
                b_lv = _safe_int(b_val, 0)
            if b_lv > 0:
                extra["1001"] = extra.get("1001", 0.0) + b_lv * 180.0
                extra["1002"] = extra.get("1002", 0.0) + b_lv * 18.0
        for tb_val in _iter_entries(xm.get("tower_buffs")):
            if isinstance(tb_val, dict) and _merge_attr_map(tb_val.get("attrs") or tb_val.get("attribute")):
                continue
            extra["1001"] = extra.get("1001", 0.0) + 150.0
            extra["1002"] = extra.get("1002", 0.0) + 15.0

    # 15. 飞升与太初加成 (feisheng)
    fs = state.get("feisheng") or {}
    if isinstance(fs, dict):
        tc_lv = _safe_int(fs.get("taichu_lv", 1), 1)
        force_lv = _safe_int(fs.get("force_lv", 1), 1)
        if tc_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (tc_lv - 1) * 300.0
            extra["1002"] = extra.get("1002", 0.0) + (tc_lv - 1) * 30.0
            extra["1003"] = extra.get("1003", 0.0) + (tc_lv - 1) * 18.0
        if force_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (force_lv - 1) * 240.0
            extra["1002"] = extra.get("1002", 0.0) + (force_lv - 1) * 24.0
        for tt_val in _iter_entries(fs.get("taichu_types")):
            if isinstance(tt_val, dict):
                if _merge_attr_map(tt_val.get("attrs") or tt_val.get("attribute")):
                    continue
                t_lv = _safe_int(tt_val.get("lv", tt_val.get("level", 1)), 1)
            else:
                t_lv = _safe_int(tt_val, 0)
            if t_lv > 0:
                extra["1001"] = extra.get("1001", 0.0) + t_lv * 160.0
                extra["1002"] = extra.get("1002", 0.0) + t_lv * 16.0

    # 16. 神殿等级加成 (greek_temple)
    gt = state.get("greek_temple") or {}
    if isinstance(gt, dict):
        gt_lv = _safe_int(gt.get("temple_lv", 1), 1)
        if gt_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (gt_lv - 1) * 280.0
            extra["1002"] = extra.get("1002", 0.0) + (gt_lv - 1) * 28.0
            extra["1003"] = extra.get("1003", 0.0) + (gt_lv - 1) * 16.0

    # 17. 灵脉探险加成 (vein)
    vn = state.get("vein") or {}
    if isinstance(vn, dict):
        vn_pts = _safe_int(vn.get("explore_pts", 0), 0)
        vn_area = _safe_int(vn.get("area", 1), 1)
        if vn_pts > 0:
            extra["1001"] = extra.get("1001", 0.0) + min(50000.0, vn_pts * 20.0)
            extra["1002"] = extra.get("1002", 0.0) + min(5000.0, vn_pts * 2.0)
        if vn_area > 1:
            extra["1001"] = extra.get("1001", 0.0) + (vn_area - 1) * 180.0
            extra["1002"] = extra.get("1002", 0.0) + (vn_area - 1) * 18.0

    # 18. 万界圣战展示与兑换加成 (wanjie)
    wj = state.get("wanjie") or {}
    if isinstance(wj, dict):
        if _safe_int(wj.get("show_cid", 0), 0) > 0:
            extra["1001"] = extra.get("1001", 0.0) + 400.0
            extra["1002"] = extra.get("1002", 0.0) + 40.0
        for ex_val in _iter_entries(wj.get("exchanged")):
            if isinstance(ex_val, dict):
                if _merge_attr_map(ex_val.get("attrs") or ex_val.get("attribute")):
                    continue
                cnt = max(0, _safe_int(ex_val.get("count", ex_val.get("num", 1)), 1))
            else:
                cnt = max(0, _safe_int(ex_val, 0))
            if cnt > 0:
                extra["1001"] = extra.get("1001", 0.0) + min(10, cnt) * 220.0
                extra["1002"] = extra.get("1002", 0.0) + min(10, cnt) * 22.0
        wj_score = _safe_int(wj.get("score", 1000), 1000)
        if wj_score > 1000:
            extra["1001"] = extra.get("1001", 0.0) + min(40000.0, (wj_score - 1000) * 1.5)
            extra["1002"] = extra.get("1002", 0.0) + min(4000.0, (wj_score - 1000) * 0.15)

    # 19. 封王争霸历程与勋章加成 (king_war)
    kw = state.get("king_war") or {}
    if isinstance(kw, dict):
        for act_val in _iter_entries(kw.get("actions")):
            if isinstance(act_val, dict) and _merge_attr_map(act_val.get("attrs") or act_val.get("attribute")):
                continue
            extra["1001"] = extra.get("1001", 0.0) + 180.0
            extra["1002"] = extra.get("1002", 0.0) + 18.0
        for aw_val in _iter_entries(kw.get("awards_claimed")):
            if isinstance(aw_val, dict) and _merge_attr_map(aw_val.get("attrs") or aw_val.get("attribute")):
                continue
            extra["1001"] = extra.get("1001", 0.0) + 160.0
            extra["1003"] = extra.get("1003", 0.0) + 12.0
        kw_score = _safe_int(kw.get("score", 1000), 1000)
        if kw_score > 1000:
            extra["1001"] = extra.get("1001", 0.0) + min(40000.0, (kw_score - 1000) * 1.2)
            extra["1002"] = extra.get("1002", 0.0) + min(4000.0, (kw_score - 1000) * 0.12)

    # 20. 封神战场/封神台试炼加成 (fszc)
    fz = state.get("fszc") or {}
    if isinstance(fz, dict):
        fst_floor = _safe_int(fz.get("fst_floor", 1), 1)
        if fst_floor > 1:
            extra["1001"] = extra.get("1001", 0.0) + (fst_floor - 1) * 260.0
            extra["1002"] = extra.get("1002", 0.0) + (fst_floor - 1) * 26.0
            extra["1003"] = extra.get("1003", 0.0) + (fst_floor - 1) * 15.0
        for fc_val in _iter_entries(fz.get("fst_claimed")):
            if isinstance(fc_val, dict) and _merge_attr_map(fc_val.get("attrs") or fc_val.get("attribute")):
                continue
            extra["1001"] = extra.get("1001", 0.0) + 150.0
            extra["1002"] = extra.get("1002", 0.0) + 15.0
        fz_area = _safe_int(fz.get("area", 1), 1)
        if fz_area > 1:
            extra["1001"] = extra.get("1001", 0.0) + (fz_area - 1) * 200.0
            extra["1002"] = extra.get("1002", 0.0) + (fz_area - 1) * 20.0
        xz_lv = _safe_int(fz.get("xianzhi_lv", 1), 1)
        if xz_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (xz_lv - 1) * 800.0
            extra["1002"] = extra.get("1002", 0.0) + (xz_lv - 1) * 80.0
            extra["1003"] = extra.get("1003", 0.0) + (xz_lv - 1) * 45.0
            extra["1004"] = extra.get("1004", 0.0) + (xz_lv - 1) * 5.0
            extra["2001"] = extra.get("2001", 0.0) + (xz_lv - 1) * 0.015
            extra["2002"] = extra.get("2002", 0.0) + (xz_lv - 1) * 0.015

    # 21. 真经系统加成 (bible)
    bible_map = state.get("bible") or {}
    if isinstance(bible_map, dict):
        for b_entry in bible_map.values():
            if not isinstance(b_entry, dict):
                continue
            b_lv = max(1, _safe_int(b_entry.get("level", b_entry.get("lv", 1)), 1))
            b_star = max(1, _safe_int(b_entry.get("star", 1), 1))
            b_puid = str(b_entry.get("puid", "") or "")
            mul = 1.5 if (b_puid and b_puid == p_uid) else 1.0
            extra["1001"] = extra.get("1001", 0.0) + (b_lv * 320.0 + b_star * 650.0) * mul
            extra["1002"] = extra.get("1002", 0.0) + (b_lv * 32.0 + b_star * 65.0) * mul
            extra["1003"] = extra.get("1003", 0.0) + (b_lv * 18.0 + b_star * 35.0) * mul
            if b_star > 1:
                extra["2001"] = extra.get("2001", 0.0) + (b_star - 1) * 0.008 * mul
                extra["2002"] = extra.get("2002", 0.0) + (b_star - 1) * 0.008 * mul

    # 22. 主角灵魂等级加成 (settings.hero.lh_lv)
    settings = state.get("settings") or {}
    hero = settings.get("hero") if isinstance(settings, dict) else None
    if isinstance(hero, dict):
        lh_lv = _safe_int(hero.get("lh_lv", 1), 1)
        if lh_lv > 1:
            d_lv = lh_lv - 1
            extra["1001"] = extra.get("1001", 0.0) + d_lv * 500.0
            extra["1002"] = extra.get("1002", 0.0) + d_lv * 50.0
            extra["1003"] = extra.get("1003", 0.0) + d_lv * 30.0
            extra["1004"] = extra.get("1004", 0.0) + d_lv * 2.0
            extra["2001"] = extra.get("2001", 0.0) + min(1.0, d_lv * 0.005)
            extra["2002"] = extra.get("2002", 0.0) + min(1.0, d_lv * 0.005)

    # 23. 称号与个人装扮升星加成 (titleConfig + settings.personal_stars_lv)
    raw_role = state.get("role")
    role = raw_role if isinstance(raw_role, dict) else {}
    title_cfg = get_table("titleConfig")
    title_ids: set[str] = set()
    eq_title = _safe_int(role.get("title_id", 0), 0)
    if eq_title > 0:
        title_ids.add(str(eq_title))
    if isinstance(settings, dict):
        for ut in _iter_entries(settings.get("unlocked_titles")):
            ut_i = _safe_int(ut, 0)
            if ut_i > 0:
                title_ids.add(str(ut_i))
    for tid_s in title_ids:
        t_row = title_cfg.get(tid_s) if isinstance(title_cfg, dict) else None
        if isinstance(t_row, dict) and isinstance(t_row.get("attribute"), dict):
            _merge_attr_map(t_row["attribute"])
        else:
            extra["1001"] = extra.get("1001", 0.0) + 1200.0
            extra["1002"] = extra.get("1002", 0.0) + 150.0

    if isinstance(settings, dict):
        for ps_star in _iter_entries(settings.get("personal_stars_lv")):
            st_v = _safe_int(ps_star, 1)
            if st_v > 1:
                extra["1001"] = extra.get("1001", 0.0) + (st_v - 1) * 400.0
                extra["1002"] = extra.get("1002", 0.0) + (st_v - 1) * 40.0
                extra["1003"] = extra.get("1003", 0.0) + (st_v - 1) * 25.0

    # 24. 魂器系统加成 (magical)
    mag = state.get("magical") or {}
    if isinstance(mag, dict):
        for m_item in _iter_entries(mag.get("items")):
            if not isinstance(m_item, dict):
                continue
            if not _merge_attr_map(m_item.get("attrs") or m_item.get("attribute")):
                m_lv = max(1, _safe_int(m_item.get("level", m_item.get("lv", 1)), 1))
                m_st = max(0, _safe_int(m_item.get("star", 0), 0))
                extra["1001"] = extra.get("1001", 0.0) + m_lv * 260.0 + m_st * 400.0
                extra["1002"] = extra.get("1002", 0.0) + m_lv * 26.0 + m_st * 40.0
                extra["1003"] = extra.get("1003", 0.0) + m_lv * 15.0 + m_st * 22.0
        for m_suit in _iter_entries(mag.get("suits")):
            if isinstance(m_suit, dict) and _merge_attr_map(m_suit.get("attrs") or m_suit.get("attribute")):
                continue
            extra["1001"] = extra.get("1001", 0.0) + 500.0
            extra["1002"] = extra.get("1002", 0.0) + 50.0

    # 25. 家园 / 农场 / 鱼塘 / 家园名望加成 (homeland, farm, fish_tank, house_work)
    hl = state.get("homeland") or {}
    if isinstance(hl, dict):
        hl_lv = _safe_int(hl.get("lv", 1), 1)
        hl_stars = _safe_int(hl.get("stars", 0), 0)
        if hl_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (hl_lv - 1) * 320.0
            extra["1002"] = extra.get("1002", 0.0) + (hl_lv - 1) * 32.0
            extra["1003"] = extra.get("1003", 0.0) + (hl_lv - 1) * 18.0
        if hl_stars > 0:
            extra["1001"] = extra.get("1001", 0.0) + hl_stars * 200.0
            extra["1002"] = extra.get("1002", 0.0) + hl_stars * 20.0

    fm = state.get("farm") or {}
    if isinstance(fm, dict):
        fm_lv = _safe_int(fm.get("lv", 1), 1)
        alt_lv = _safe_int(fm.get("altar_lv", 1), 1)
        if fm_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (fm_lv - 1) * 260.0
            extra["1002"] = extra.get("1002", 0.0) + (fm_lv - 1) * 26.0
        if alt_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (alt_lv - 1) * 350.0
            extra["1002"] = extra.get("1002", 0.0) + (alt_lv - 1) * 35.0
            extra["1003"] = extra.get("1003", 0.0) + (alt_lv - 1) * 20.0
        fm_guard = fm.get("guard")
        if isinstance(fm_guard, dict):
            sk_sum = sum(max(0, _safe_int(v, 0)) for v in _iter_entries(fm_guard.get("skills")))
            if sk_sum > 0:
                extra["1001"] = extra.get("1001", 0.0) + sk_sum * 180.0
                extra["1002"] = extra.get("1002", 0.0) + sk_sum * 18.0
                extra["1003"] = extra.get("1003", 0.0) + sk_sum * 10.0
            tj_lvs_raw = fm_guard.get("tujian_lvs")
            if isinstance(tj_lvs_raw, dict):
                tj_lv_sum = sum(max(0, _safe_int(v, 0)) for v in tj_lvs_raw.values())
                if tj_lv_sum > 0:
                    extra["1001"] = extra.get("1001", 0.0) + tj_lv_sum * 200.0
                    extra["1002"] = extra.get("1002", 0.0) + tj_lv_sum * 20.0
                    extra["1003"] = extra.get("1003", 0.0) + tj_lv_sum * 12.0
        for fpet in _iter_entries(fm.get("pets")):
            if isinstance(fpet, dict):
                plv = max(1, _safe_int(fpet.get("level", fpet.get("lv", 1)), 1))
                pst = max(1, _safe_int(fpet.get("star", 1), 1))
                extra["1001"] = extra.get("1001", 0.0) + plv * 200.0 + pst * 320.0
                extra["1002"] = extra.get("1002", 0.0) + plv * 20.0 + pst * 32.0
                extra["1003"] = extra.get("1003", 0.0) + plv * 12.0 + pst * 18.0
        alt_tj = len(_iter_entries(fm.get("altar_tujian")))
        if alt_tj > 0:
            extra["1001"] = extra.get("1001", 0.0) + alt_tj * 240.0
            extra["1002"] = extra.get("1002", 0.0) + alt_tj * 24.0

    ft = state.get("fish_tank") or {}
    if isinstance(ft, dict):
        ft_lv = _safe_int(ft.get("level", 1), 1)
        ft_tj = len(_iter_entries(ft.get("tujian")))
        if ft_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (ft_lv - 1) * 280.0
            extra["1002"] = extra.get("1002", 0.0) + (ft_lv - 1) * 28.0
            extra["1003"] = extra.get("1003", 0.0) + (ft_lv - 1) * 16.0
        if ft_tj > 0:
            extra["1001"] = extra.get("1001", 0.0) + ft_tj * 180.0
            extra["1002"] = extra.get("1002", 0.0) + ft_tj * 18.0
        ft_stars = ft.get("tujian_stars")
        if isinstance(ft_stars, dict):
            star_sum = sum(max(0, _safe_int(v, 0) - 1) for v in ft_stars.values())
            if star_sum > 0:
                extra["1001"] = extra.get("1001", 0.0) + star_sum * 220.0
                extra["1002"] = extra.get("1002", 0.0) + star_sum * 22.0
                extra["1003"] = extra.get("1003", 0.0) + star_sum * 12.0

    hw = state.get("house_work") or {}
    if isinstance(hw, dict):
        hw_fame = _safe_int(hw.get("fame", 0), 0)
        if hw_fame > 0:
            extra["1001"] = extra.get("1001", 0.0) + min(80000.0, hw_fame * 8.0)
            extra["1002"] = extra.get("1002", 0.0) + min(8000.0, hw_fame * 0.8)
            extra["1003"] = extra.get("1003", 0.0) + min(5000.0, hw_fame * 0.5)

    # 26. 山海世界与八荒上古加成 (shanhai_world, bahuang_ext)
    shw = state.get("shanhai_world") or {}
    if isinstance(shw, dict):
        for blv_raw in _iter_entries(shw.get("builds")):
            blv = _safe_int(blv_raw.get("lv", blv_raw.get("level", 1)) if isinstance(blv_raw, dict) else blv_raw, 1)
            if blv > 1:
                extra["1001"] = extra.get("1001", 0.0) + (blv - 1) * 260.0
                extra["1002"] = extra.get("1002", 0.0) + (blv - 1) * 26.0
        for r_val in _iter_entries(shw.get("runes")):
            rlv = _safe_int(r_val.get("lv", r_val.get("level", 1)) if isinstance(r_val, dict) else r_val, 0)
            if rlv > 0:
                extra["1001"] = extra.get("1001", 0.0) + rlv * 220.0
                extra["1002"] = extra.get("1002", 0.0) + rlv * 22.0
        sh_cj = len(_iter_entries(shw.get("chengjiu")))
        if sh_cj > 0:
            extra["1001"] = extra.get("1001", 0.0) + sh_cj * 300.0
            extra["1002"] = extra.get("1002", 0.0) + sh_cj * 30.0

    bh = state.get("bahuang_ext") or {}
    if isinstance(bh, dict):
        sg_lv = _safe_int(bh.get("shanggu_lv", 1), 1)
        sga_lv = _safe_int(bh.get("shanggu_act_lv", 1), 1)
        if sg_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (sg_lv - 1) * 350.0
            extra["1002"] = extra.get("1002", 0.0) + (sg_lv - 1) * 35.0
        if sga_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (sga_lv - 1) * 300.0
            extra["1002"] = extra.get("1002", 0.0) + (sga_lv - 1) * 30.0

    # 27. 宗族等级光环 (guild.id > 0 & guild.level > 1)
    gd = state.get("guild") or {}
    if isinstance(gd, dict) and _safe_int(gd.get("id", 0), 0) > 0:
        gd_lv = _safe_int(gd.get("level", 1), 1)
        if gd_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (gd_lv - 1) * 350.0
            extra["1002"] = extra.get("1002", 0.0) + (gd_lv - 1) * 35.0
            extra["1003"] = extra.get("1003", 0.0) + (gd_lv - 1) * 20.0

    # 28. 万神殿神像与祈祷等级加成 (pantheon.palace + pantheon.lv)
    pan = state.get("pantheon") or {}
    if isinstance(pan, dict):
        pan_lv = _safe_int(pan.get("lv", 1), 1)
        if pan_lv > 1:
            extra["1001"] = extra.get("1001", 0.0) + (pan_lv - 1) * 500.0
            extra["1002"] = extra.get("1002", 0.0) + (pan_lv - 1) * 50.0
            extra["1003"] = extra.get("1003", 0.0) + (pan_lv - 1) * 30.0
        for st_lv in _iter_entries(pan.get("palace")):
            slv = _safe_int(st_lv, 1)
            if slv > 1:
                d = slv - 1
                extra["1001"] = extra.get("1001", 0.0) + d * 480.0
                extra["1002"] = extra.get("1002", 0.0) + d * 48.0
                extra["1003"] = extra.get("1003", 0.0) + d * 28.0
                extra["1004"] = extra.get("1004", 0.0) + d * 3.0
                extra["2001"] = extra.get("2001", 0.0) + d * 0.008
                extra["2002"] = extra.get("2002", 0.0) + d * 0.008

    if include_talents_poten:
        for tk, tv in get_partner_talent_poten_extra_attrs(state, partner).items():
            if math.isfinite(tv):
                extra[tk] = extra.get(tk, 0.0) + tv

    return {k: v for k, v in extra.items() if isinstance(v, (int, float)) and math.isfinite(v)}


def recompute_all_powers(state: dict[str, Any], *, include_talents_poten: bool = True) -> int:
    """Recompute every partner's combat power with full cultivation + active camp aura bonuses."""
    import formula_engine

    teams = state.get("teams")
    if not isinstance(teams, dict):
        teams = {}
        state["teams"] = teams
    team1 = teams.get("1") if isinstance(teams.get("1"), dict) else {}
    partner_cfg = get_table("partnerConfig")
    partners = state.get("partners") if isinstance(state.get("partners"), list) else []
    by_uid = {str(p.get("uid", "")): p for p in partners if isinstance(p, dict) and p.get("uid")}
    team1_uids: set[str] = set()
    team1_camps: list[int] = []
    raw_form = team1.get("form_list")
    for entry in (raw_form if isinstance(raw_form, list) else []):
        uid = str(entry.get("value", "") if isinstance(entry, dict) else (entry[1] if len(entry) > 1 else ""))
        p_t = by_uid.get(uid)
        if p_t:
            team1_uids.add(uid)
            c_val = int((partner_cfg.get(str(int(p_t.get("cid", 0))), {}) or {}).get("camp", 1))
            team1_camps.append(c_val)
    camp_bonus = formula_engine.compute_camp_bonuses(team1_camps, get_table("campCombinationConfig")) if team1_camps else None

    for p in partners:
        if not isinstance(p, dict):
            continue
        cid = int(p.get("cid", 0))
        if cid <= 0:
            continue
        lv = int(p.get("level", 1))
        st = int(p.get("star", 0))
        extra = get_partner_extra_attrs(state, p, include_talents_poten=include_talents_poten)
        p_camp_bonus = camp_bonus if str(p.get("uid", "")) in team1_uids else None
        spec = get_partner_combat_spec(cid, level=lv, star=st, camp_bonus=p_camp_bonus, extra_attrs=extra or None)
        p["power"] = int(spec["power"])

    for tid_str, team in teams.items():
        if isinstance(team, dict):
            tid_int = int(team.get("team_id", tid_str) if str(tid_str).isdigit() else 1)
            team["combat"] = _compute_team_combat(state, tid_int)

    team1 = teams.get("1")
    if isinstance(team1, dict):
        return int(team1.get("combat", 0))
    return sum(int(p.get("power", 0)) for p in partners[:5] if isinstance(p, dict))


def ensure_starter_equipment(state: dict[str, Any]) -> None:
    """Seed starter 4-piece equipment sets and cars into bag if none exist yet."""
    bag = state.get("bag")
    if not isinstance(bag, list):
        bag = []
        state["bag"] = bag
    eq_cfg = get_table("equipmentConfig")

    has_equip = any(
        isinstance(it, dict) and (int(it.get("type", 0) or 0) == 2 or str(it.get("cid", "")).startswith("206"))
        for it in bag
    )
    if not has_equip:
        for cid in _STARTER_EQUIP_CIDS:
            if str(cid) in eq_cfg:
                add_item(state, cid, count=1, item_type=2, level=1)

    has_car = any(
        isinstance(it, dict) and (int(it.get("type", 0) or 0) == 3 or str(it.get("cid", "")).startswith("210"))
        for it in bag
    )
    if not has_car:
        for cid in _STARTER_CAR_CIDS:
            if str(cid) in eq_cfg:
                add_item(state, cid, count=1, item_type=3, level=1)


# ---------- Core load / save / legacy compatible APIs ----------

def load_player(uid: str = "shjtest") -> dict[str, Any]:
    """Load player state from JSON save file, creating default save if absent."""
    path = _save_path(uid)
    with _save_lock(uid):
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                state = json.load(f)
            ensure_player_defaults(state)
            return copy.deepcopy(state)
        state = _build_initial_state(uid)
        save_player(uid, state)
        return copy.deepcopy(state)


def save_player(uid: str, state: dict[str, Any]) -> None:
    """Persist player state atomically to save_<uid>.json with Windows replace retry and tmp cleanup."""
    path = _save_path(uid)
    tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with _save_lock(uid):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
            last_err: OSError | None = None
            for attempt in range(6):
                try:
                    os.replace(tmp_path, path)
                    last_err = None
                    break
                except PermissionError as exc:
                    last_err = exc
                    time.sleep(0.01 * (attempt + 1))
            if last_err is not None:
                raise last_err
        except BaseException:
            try:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
            except OSError:
                pass
            raise


def load_player_with_resets(uid: str = "shjtest", *, persist: bool = True) -> dict[str, Any]:
    """Load player state and apply calendar day/week/month rollover resets.

    Cold saves missing reset stamps do NOT trigger disk writes because
    ``ensure_welfare_period_resets`` returns ``False`` on initial cold stamping.
    Pass ``persist=False`` for pure read-only queries so even cross-day rollovers
    stay strictly in-memory with zero ``save_player`` I/O.
    """
    state = load_player(uid)
    if ensure_welfare_period_resets(state) and persist:
        return mutate_player(uid, ensure_welfare_period_resets)
    return state


def ensure_tasks_daily_reset(state: dict[str, Any]) -> bool:
    """Reset daily tasks, active points, daily progress, and boxes on calendar rollover.

    Returns ``True`` only when an actual cross-day rollover occurred (never on cold-state
    first stamp), avoiding superfluous disk writes during cold-state reads.
    """
    import datetime

    if not isinstance(state, dict):
        return False
    today = datetime.date.today().strftime("%Y-%m-%d")
    tasks = state.get("tasks")
    if not isinstance(tasks, dict):
        tasks = {}
        state["tasks"] = tasks
    prev_day = str(tasks.get("daily_reset_day", "") or "")
    if prev_day == today:
        return False
    tasks["daily_reset_day"] = today
    if not prev_day:
        return False
    tasks["daily_claimed"] = []
    tasks["daily_boxes"] = []
    tasks["daily_active"] = 0
    tasks["daily_progress"] = {}
    return True


def _collect_libao_daily_rc_ids(welfare_cfg: dict[str, Any], rc_tbl: dict[str, Any]) -> set[str]:
    """Return all daily (limit_type==1) recharge IDs from welfareConfig['libao'] and ['libao_2']."""
    out: set[str] = set()
    if not isinstance(welfare_cfg, dict):
        return out

    def _collect(rid_val: Any) -> None:
        if rid_val is None:
            return
        rid_s = str(rid_val)
        rc_row = rc_tbl.get(rid_s) or {}
        if int(rc_row.get("limit_type", 1) or 0) == 1:
            out.add(rid_s)

    libao_cfg = welfare_cfg.get("libao") or {}
    if isinstance(libao_cfg, dict):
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
                            _collect(row.get("recharge_id"))

    libao2_cfg = welfare_cfg.get("libao_2") or {}
    if isinstance(libao2_cfg, dict):
        for gk, gbag in libao2_cfg.items():
            if not str(gk).startswith("cycle_grade_") or not isinstance(gbag, dict):
                continue
            for ok_key in ("one_key_buy_id", "one_key_buy_id_2"):
                _collect(gbag.get(ok_key))
            for sec_key in ("type", "type_2"):
                sec = gbag.get(sec_key)
                if isinstance(sec, dict):
                    for row in sec.values():
                        if isinstance(row, dict):
                            _collect(row.get("recharge_id"))
    return out


def reset_over_activities(state: dict[str, Any], act_ids: list[int | str] | None = None) -> list[str]:
    """Reset claimed/progress state for ended activities flagged with activity_over_reset=1."""
    import config_loader

    if not isinstance(state, dict):
        return []
    ac = config_loader.get_table("activityConfig") or {}
    tasks = state.get("tasks")
    if not isinstance(tasks, dict):
        return []
    act_claimed = tasks.get("act_claimed")
    wave6 = tasks.get("wave6")
    # Never clear permanent welfare entitlements even if flagged in activityConfig
    protected = {"9900102", "9900103", "9900104", "9900110", "9000201", "9000202", "9000203", "9000204", "9000601"}
    candidates = (
        [str(x) for x in act_ids]
        if act_ids is not None
        else sorted(set(list(act_claimed.keys() if isinstance(act_claimed, dict) else []) + list(wave6.keys() if isinstance(wave6, dict) else [])))
    )
    cleared: list[str] = []
    for aid_s in candidates:
        if aid_s in protected:
            continue
        row = config_loader.get_activity_variant(ac.get(aid_s) or {})
        if int(row.get("activity_over_reset", 0) or 0) != 1:
            continue
        did = False
        if isinstance(act_claimed, dict) and aid_s in act_claimed:
            act_claimed.pop(aid_s, None)
            did = True
        if isinstance(wave6, dict) and aid_s in wave6:
            wave6.pop(aid_s, None)
            did = True
        if did:
            cleared.append(aid_s)
    return cleared


def ensure_welfare_period_resets(state: dict[str, Any]) -> bool:
    """Reset daily/weekly/monthly welfare limits on calendar boundary rollover.

    Returns ``True`` if any period rollover occurred and modified ``state``.
    """
    import datetime
    import config_loader

    if not isinstance(state, dict):
        return False

    def _safe_reset_int(raw_v: Any, default_v: int) -> int:
        if isinstance(raw_v, bool) or raw_v is None:
            return default_v
        if isinstance(raw_v, int):
            return raw_v
        if isinstance(raw_v, float):
            return int(raw_v) if math.isfinite(raw_v) else default_v
        if isinstance(raw_v, str):
            s = raw_v.strip()
            if not s or not s.isascii():
                return default_v
            try:
                f = float(s)
            except (TypeError, ValueError, OverflowError):
                return default_v
            return int(f) if math.isfinite(f) else default_v
        try:
            return int(raw_v)
        except (TypeError, ValueError, OverflowError):
            return default_v

    for _bucket_k in ("tasks", "welfare", "guild", "friends", "farm", "fszc"):
        if _bucket_k in state and not isinstance(state[_bucket_k], dict):
            state[_bucket_k] = {}

    wf = state.get("welfare")
    if not isinstance(wf, dict):
        wf = {}
        state["welfare"] = wf
    today_dt = datetime.date.today()
    today_str = today_dt.strftime("%Y-%m-%d")
    iso_cal = today_dt.isocalendar()
    week_str = f"{iso_cal.year}-W{iso_cal.week:02d}"
    month_str = today_dt.strftime("%Y-%m")
    changed = ensure_tasks_daily_reset(state)
    now_ts = int(time.time())
    ac = config_loader.get_table("activityConfig") or {}

    # Unconditional expiry enforcement at expires_ts <= now_ts (even within the same calendar day)
    mc_map_now = wf.get("month_cards")
    if isinstance(mc_map_now, dict):
        for mc_id, entry in mc_map_now.items():
            if not isinstance(entry, dict) or not entry.get("active"):
                continue
            mc_cfg = config_loader.get_activity_variant(ac.get(str(mc_id)) or {})
            dur = max(86400, _safe_reset_int(mc_cfg.get("time", 30 * 86400), 30 * 86400))
            exp_ts = _safe_reset_int(entry.get("expires_ts", 0), 0)
            if exp_ts <= 0 and _safe_reset_int(entry.get("activated_ts", 0), 0) > 0:
                exp_ts = _safe_reset_int(entry["activated_ts"], 0) + dur
            if exp_ts > 0 and now_ts >= exp_ts:
                entry["active"] = False
                entry["expired"] = True
                entry["claimed_days"] = 0
                entry["today_claimed"] = False
                entry["activate_claimed"] = False
                changed = True

    nmc_map_now = wf.get("new_month_cards")
    if isinstance(nmc_map_now, dict):
        for nmc_id, entry in nmc_map_now.items():
            if not isinstance(entry, dict) or not entry.get("active"):
                continue
            exp_ts = _safe_reset_int(entry.get("expires_ts", 0), 0)
            if exp_ts > 0 and now_ts >= exp_ts:
                entry["active"] = False
                entry["expired"] = True
                entry["today_claimed"] = False
                changed = True

    prev_day = str(wf.get("last_reset_day") or "")
    if not prev_day:
        wf["last_reset_day"] = today_str
    elif prev_day != today_str:
        wf["last_reset_day"] = today_str
        mc_map = wf.get("month_cards")
        if isinstance(mc_map, dict):
            for entry in mc_map.values():
                if isinstance(entry, dict):
                    entry["today_claimed"] = False
        nmc_map = wf.get("new_month_cards")
        if isinstance(nmc_map, dict):
            for entry in nmc_map.values():
                if isinstance(entry, dict):
                    entry["today_claimed"] = False
        sd_obj = state.get("seven_day")
        if isinstance(sd_obj, dict):
            cur_sd = _safe_reset_int(sd_obj.get("sign_days", 1), 1)
            sign_clm = sd_obj.get("sign_claimed") if isinstance(sd_obj.get("sign_claimed"), list) else []
            if cur_sd >= 31 and len({str(x) for x in sign_clm}) >= 31:
                sd_obj["sign_days"] = 1
                sd_obj["sign_claimed"] = []
            else:
                sd_obj["sign_days"] = max(1, min(31, cur_sd + 1))
            sd_obj["sign_recharge_claimed"] = []
            cur_day = _safe_reset_int(sd_obj.get("day", 1), 1)
            sd_obj["day"] = max(1, min(10, cur_day + 1))
        sf_map = wf.get("super_funds")
        if isinstance(sf_map, dict):
            for entry in sf_map.values():
                if isinstance(entry, dict):
                    entry["today_claimed"] = False
        wf["daily_recharge_claimed"] = []
        wf["daily_recharge_gift_claimed"] = False
        row_9000002 = config_loader.get_activity_row("9000002")
        price_9000002 = row_9000002.get("price") if isinstance(row_9000002.get("price"), dict) else {}
        if price_9000002:
            cz_days = wf.get("chaozhi_days")
            if not isinstance(cz_days, dict):
                cz_days = {}
                wf["chaozhi_days"] = cz_days
            total_rmb_now = _safe_reset_int(wf.get("total_recharge_rmb", 0), 0)
            cz_mid = str(row_9000002.get("money_id") or "900000961")
            cz_bought_mid = _safe_reset_int((wf.get("charge_bought") or {}).get(cz_mid, 0), 0) > 0
            for t_k, d_cfg in price_9000002.items():
                if not isinstance(d_cfg, dict) or not d_cfg:
                    continue
                t_need = _safe_reset_int(t_k, 0)
                if (t_need > 0 and total_rmb_now >= t_need) or (t_need == 6 and cz_bought_mid):
                    cur_u = max(1, _safe_reset_int(cz_days.get(str(t_k), 1), 1))
                    cz_days[str(t_k)] = min(len(d_cfg), cur_u + 1)
        t_dict = state.get("tasks")
        if not isinstance(t_dict, dict):
            t_dict = {}
            state["tasks"] = t_dict
        dp_dict = t_dict.get("daily_progress")
        if not isinstance(dp_dict, dict):
            dp_dict = {}
            t_dict["daily_progress"] = dp_dict
        dp_dict["recharge"] = 0
        welfare_cfg = config_loader.get_table("welfareConfig") or {}
        rc_tbl_d = config_loader.get_table("rechargeConfig") or {}
        cb = wf.get("charge_bought")
        if isinstance(cb, dict):
            cb.pop("317", None)
            for rid_s in _collect_libao_daily_rc_ids(welfare_cfg, rc_tbl_d):
                cb.pop(rid_s, None)
        libao_cfg = welfare_cfg.get("libao") or {}
        libao_meirili = libao_cfg.get("meirili") or {}
        libao_meirili_2 = libao_cfg.get("meirili_2") or {}
        wf["gift_daily_rem"] = max(1, _safe_reset_int(libao_meirili.get("limit", 1), 1))
        wf["gift_daily_rem_2"] = max(1, _safe_reset_int(libao_meirili_2.get("limit", 1), 1))
        wf["tequan_daily_rem"] = 1
        wf["vip_card_claimed"] = False
        wf["vip_realm_daily_claimed"] = False
        hw = state.get("house_work")
        if isinstance(hw, dict):
            hw["boxes"] = []
            hw["count"] = 3
            hw["buy"] = 0
        fs = state.get("feisheng")
        if isinstance(fs, dict):
            fs["fly_claimed_by_type"] = {}
            fs["fly_claimed"] = []
        g = state.get("guild")
        if isinstance(g, dict):
            g["daily_reset_day"] = today_str
            g["donate_used"] = 0
            g["juan_id"] = "0"
            g["donate_exp"] = 0
            g["juanx_claimed"] = []
            g["redbags_bought"] = {}
            g["redbag_packets_claimed"] = []
            g["redbag_grab_count"] = 0
            g["redbag_pool"] = []
            g["active_tasks"] = {}
            g["active_day"] = 0
            g["boss_times"] = 2
            g["boss_buy_num"] = 0
            g["boss_liked"] = []
            g["gonggao_read"] = 0
            mc_g = g.get("motorcade")
            if isinstance(mc_g, dict):
                mc_g["events_today"] = 0
        fr = state.get("friends")
        if isinstance(fr, dict):
            fr["daily_reset_day"] = today_str
            fr["sent_uids"] = []
            fr["recv_uids"] = []
        ch_d = state.get("chat")
        if isinstance(ch_d, dict):
            ch_d["item_gifts_date"] = today_str
            ch_d["item_gifts_claimed"] = []
        xm = state.get("xianmai")
        if isinstance(xm, dict):
            xm["flopped_seats"] = []
            xm["flop_board"] = {}
            xm["flop_refresh_today"] = 0
            xm["items"] = 6
            xm["rob_buy"] = 0
            xm["attack_buy"] = 0
            xm["defeated_teams"] = []
        fz_d = state.get("fszc")
        if isinstance(fz_d, dict):
            fz_d["fst_get_today"] = False
            fz_d["action_pts"] = max(10, _safe_reset_int(fz_d.get("action_pts", 10), 10))
            fz_d["energy_date"] = today_str
            fz_d["buys_date"] = today_str
            fz_d["buys"] = 0
            fz_d["buys_hp"] = 0
            fz_d["qz_times"] = 0
        hl_d = state.get("homeland")
        if isinstance(hl_d, dict):
            hl_d["fen_date"] = today_str
            hl_d["fen_used_today"] = 0
        td_d = state.get("tiandao")
        if isinstance(td_d, dict):
            td_d["world_zans"] = []
        pan = state.get("pantheon")
        if isinstance(pan, dict):
            pan["free"] = 1
            pan["tasks_claimed"] = {}
            pan["pray_count"] = 0
            pan["cleared"] = []
            pan["boss_cleared"] = {}
        ch = state.get("champion")
        if isinstance(ch, dict):
            ch["zhulu_gifts_claimed_today"] = 0
        wf["ad_views_today"] = 0
        vn = state.get("vein")
        if isinstance(vn, dict):
            vn["redpack_claimed_today"] = False
            vn["explore_get_today"] = 0
            vn["protect_zan_today"] = []
            vn["power"] = max(10, _safe_reset_int(vn.get("power", 10), 10))
            vn["power_times"] = 0
            vn["lord_today"] = 0
            vn["arena_today"] = 0
            vn["box_claimed"] = []
        sw = state.get("shanhai_world")
        if isinstance(sw, dict):
            sw["energy"] = max(100, _safe_reset_int(sw.get("energy", 100), 100))
            sw["buy_count"] = 0
            sw["votes_today"] = 0
        fm_d = state.get("farm")
        if isinstance(fm_d, dict):
            fm_d["stealing_num"] = 5
            fm_d["help_num"] = 3
            fm_d["my_stealing"] = 0
            fm_d["help_used"] = 0
            fm_d["gift_today"] = 0
            fm_d["friend_lands"] = {}
            ftasks = fm_d.get("tasks")
            if isinstance(ftasks, dict):
                raw_f_claimed = ftasks.get("claimed")
                f_claimed = [str(x) for x in raw_f_claimed] if isinstance(raw_f_claimed, (list, tuple, set)) else []
                ftasks["claimed"] = [c for c in f_claimed if not (c.startswith("1_") or c in {"1", "2", "3"})]
                ftasks["harvest_day"] = 0
                ftasks["plant_day"] = 0
                ftasks["visit_day"] = 0
                ftasks["harvest"] = 0
                ftasks["reset_day"] = today_str
        ft_d = state.get("fish_tank")
        if isinstance(ft_d, dict):
            ft_d["is_zan"] = 0
            ft_d["zan_targets_today"] = []
        wm_d = state.get("world_map")
        if isinstance(wm_d, dict):
            wm_d["counts"] = max(5, _safe_reset_int(wm_d.get("counts", 5), 5))
            wm_d["buy_counts_today"] = 0
            wm_d["fight_today"] = 0
            wm_d["tiger_num"] = 1
            wm_d["tiger_claimed"] = []
        bh = state.get("bahuang_ext")
        if isinstance(bh, dict):
            bh["loved_today"] = []
        dj = state.get("dianjin")
        if isinstance(dj, dict):
            dj["used_free"] = 0
            dj["used_diamond"] = 0
            dj["used_gears"] = {}
        mist_d = state.get("mist")
        if isinstance(mist_d, dict):
            mist_d["power"] = 100
        # Unified PvP daily resets (Arena, Ladder, Bullring, JiDao, BaHuang, KingWar, KF3v3, Xianmai, Tournament, GreekPvP)
        pa_cfg = config_loader.get_table("personAthleticsConfig") or {}
        ar = state.get("arena")
        if isinstance(ar, dict):
            ar["free_times"] = max(3, _safe_reset_int(pa_cfg.get("free_times", 3), 3))
            ar["buy_times"] = 0
            ar["liked_ids"] = []
        sa_cfg = config_loader.get_table("serviceAthleticsConfig") or {}
        ld = state.get("ladder")
        if isinstance(ld, dict):
            ld["times"] = max(5, _safe_reset_int(sa_cfg.get("free_times", 10), 10))
            ld["buy_used"] = 0
            ld["liked_ids"] = []
        br = state.get("bullring")
        if isinstance(br, dict):
            br["times"] = 5
            br["buy_num"] = 0
            br["liked"] = []
        jw = state.get("jingwu")
        if isinstance(jw, dict):
            jw["jidao_count"] = 5
            jw["jidao_buy"] = 0
        if isinstance(bh, dict):
            bh["bahuang_free"] = 5
        kw = state.get("king_war")
        if isinstance(kw, dict):
            kw["used_today"] = 0
            kw["buys"] = 0
            kw["cheers"] = []
            kw["guesses"] = []
        kf = state.get("kf3v3")
        if isinstance(kf, dict):
            kf["challge_count"] = 0
        if isinstance(xm, dict):
            xm["count"] = 3
            xm["buy_times"] = 0
            xm["tower_free"] = 2
            xm["tower_buy"] = 0
            xm["tower_liked"] = []
        tr = state.get("tournament")
        if isinstance(tr, dict):
            tr["challenge_num"] = 5
            tr["buys"] = 0
        gt = state.get("greek_temple")
        if isinstance(gt, dict):
            gt["pvp_fight"] = 5
            gt["pvp_buy"] = 0
        # Activity daily resets (Turntable free refresh, JieriBoss daily count, Guizhen daily exp)
        t_act = state.get("tasks") if isinstance(state.get("tasks"), dict) else {}
        tt_map = t_act.get("turntable")
        if isinstance(tt_map, dict):
            tt_cfg = config_loader.get_activity_variant((config_loader.get_table("activityConfig") or {}).get("9000001") or {})
            for tk, tb in tt_map.items():
                if isinstance(tb, dict):
                    sec = tt_cfg.get("advanced" if str(tk) == "2" else "common") or tt_cfg.get("common") or {}
                    tb["refresh_num"] = max(1, _safe_reset_int(sec.get("reset_num_free", 1), 1))
        jb_map = t_act.get("jieri_boss")
        if isinstance(jb_map, dict):
            for jb in jb_map.values():
                if isinstance(jb, dict):
                    jb["count"] = 0
        gz_map = state.get("partner_guizhen")
        if isinstance(gz_map, dict):
            for gz in gz_map.values():
                if isinstance(gz, dict) and gz.get("day") != today_str:
                    gz["day"] = today_str
                    gz["day_exp"] = 0
        # 3000501 积天豪礼: if all tiers were claimed, reset cycle on next natural day
        ac_day = config_loader.get_table("activityConfig") or {}
        rd_cfg = config_loader.get_activity_variant(ac_day.get("3000501") or {})
        rd_labels = rd_cfg.get("label") or {}
        rd_map = wf.get("recharge_days_claimed")
        raw_rd_claimed = rd_map.get("3000501") if isinstance(rd_map, dict) else []
        rd_claimed = raw_rd_claimed if isinstance(raw_rd_claimed, (list, tuple, set)) else []
        if rd_labels and len({str(x) for x in rd_claimed}) >= len(rd_labels):
            wf["recharge_days"] = []
            if not isinstance(wf.get("recharge_days_claimed"), dict):
                wf["recharge_days_claimed"] = {}
            wf["recharge_days_claimed"]["3000501"] = []
        changed = True

    # Remove duplicate local ac = config_loader.get_table("activityConfig") or {} since ac is resolved above

    def _collect_rg_recharge_ids(rg: Any) -> list[str]:
        rids: list[str] = []
        if not isinstance(rg, dict):
            return rids
        for val in rg.values():
            if not isinstance(val, dict):
                continue
            if val.get("recharge_id") is not None:
                rids.append(str(val["recharge_id"]))
            else:
                for sub in val.values():
                    if isinstance(sub, dict) and sub.get("recharge_id") is not None:
                        rids.append(str(sub["recharge_id"]))
        return rids

    prev_week = str(wf.get("last_reset_week") or "")
    if not prev_week:
        wf["last_reset_week"] = week_str
    elif prev_week != week_str:
        wf["last_reset_week"] = week_str
        wp = wf.get("welfare_pack_bought")
        if isinstance(wp, dict):
            wp.pop("9900105", None)
        act_105 = config_loader.get_activity_variant(ac.get("9900105") or {})
        cyc_lim_w = max(1, _safe_reset_int(act_105.get("cycle_limit", 12), 12))
        cur_wc = max(1, _safe_reset_int(wf.get("week_cycle_idx", 1), 1))
        wf["week_cycle_idx"] = (cur_wc % cyc_lim_w) + 1
        cb = wf.get("charge_bought")
        if isinstance(cb, dict):
            for rid_s in _collect_rg_recharge_ids(act_105.get("recharge_grade")):
                cb.pop(rid_s, None)
        # Weekly privilege packs (welfareConfig.prerogative.shop with limit_type == 1)
        tq_shop = ((config_loader.get_table("welfareConfig") or {}).get("prerogative") or {}).get("shop") or {}
        tq_bought = wf.get("tequan_bought")
        if isinstance(tq_shop, dict):
            for sk, srow in tq_shop.items():
                if isinstance(srow, dict) and int(srow.get("limit_type", 0) or 0) == 1:
                    if isinstance(tq_bought, dict):
                        tq_bought.pop(str(sk), None)
                    if isinstance(cb, dict) and srow.get("recharge_id") is not None:
                        cb.pop(str(srow["recharge_id"]), None)
        g_w = state.get("guild")
        if isinstance(g_w, dict):
            g_w["active_week"] = 0
            g_w["weekly_reset_week"] = week_str
        fm_w = state.get("farm")
        if isinstance(fm_w, dict) and isinstance(fm_w.get("tasks"), dict):
            ft_w = fm_w["tasks"]
            raw_f_claimed_w = ft_w.get("claimed")
            f_claimed_w = [str(x) for x in raw_f_claimed_w] if isinstance(raw_f_claimed_w, (list, tuple, set)) else []
            ft_w["claimed"] = [c for c in f_claimed_w if not c.startswith("2_")]
            ft_w["harvest_week"] = 0
            ft_w["shop_buy_week"] = 0
            ft_w["reset_week"] = week_str
        changed = True

    prev_month = str(wf.get("last_reset_month") or "")
    if not prev_month:
        wf["last_reset_month"] = month_str
    elif prev_month != month_str:
        wf["last_reset_month"] = month_str
        wp = wf.get("welfare_pack_bought")
        if isinstance(wp, dict):
            wp.pop("9900106", None)
        act_106 = config_loader.get_activity_variant(ac.get("9900106") or {})
        role_m = state.get("role") if isinstance(state.get("role"), dict) else {}
        fs_m = state.get("feisheng") if isinstance(state.get("feisheng"), dict) else {}
        is_fly_m = ((_safe_reset_int(role_m.get("server_id", 1), 1) // 100000) > 0) or (_safe_reset_int(fs_m.get("stage", fs_m.get("dlc_flag", 0)), 0) > 0)
        cyc_key_m = "cycle_fly_limit" if is_fly_m and act_106.get("cycle_fly_limit") is not None else "cycle_limit"
        cyc_lim_m = max(1, _safe_reset_int(act_106.get(cyc_key_m, 3), 3))
        cur_mc = max(1, _safe_reset_int(wf.get("month_cycle_idx", 1), 1))
        wf["month_cycle_idx"] = (cur_mc % cyc_lim_m) + 1
        cb = wf.get("charge_bought")
        if isinstance(cb, dict):
            for rg_key in ("recharge_grade", "recharge_grade_fly"):
                for rid_s in _collect_rg_recharge_ids(act_106.get(rg_key)):
                    cb.pop(rid_s, None)
        # Monthly privilege packs (welfareConfig.prerogative.shop with limit_type == 2) + slot 5 (recharge_id=302)
        tq_shop_m = ((config_loader.get_table("welfareConfig") or {}).get("prerogative") or {}).get("shop") or {}
        tq_bought_m = wf.get("tequan_bought")
        if isinstance(tq_shop_m, dict):
            for sk, srow in tq_shop_m.items():
                if isinstance(srow, dict) and int(srow.get("limit_type", 0) or 0) == 2:
                    if isinstance(tq_bought_m, dict):
                        tq_bought_m.pop(str(sk), None)
                    if isinstance(cb, dict) and srow.get("recharge_id") is not None:
                        cb.pop(str(srow["recharge_id"]), None)
        if isinstance(tq_bought_m, dict):
            tq_bought_m.pop("5", None)
            tq_bought_m.pop("6", None)
        if isinstance(cb, dict):
            if _safe_reset_int(cb.get("302", 0), 0) > 0:
                sf_9000201 = (wf.get("super_funds") or {}).get("9000201")
                if isinstance(sf_9000201, dict) and not (isinstance(tq_bought_m, dict) and "5" in tq_bought_m):
                    sf_9000201["active"] = True
            cb.pop("302", None)
            cb.pop("624", None)
        wf["slot5_reset_month"] = month_str
        changed = True

    # Independent slot-5 monthly rollover check (does not depend on last_reset_month being populated)
    prev_slot5_month = str(wf.get("slot5_reset_month") or "")
    if not prev_slot5_month:
        wf["slot5_reset_month"] = month_str
    elif prev_slot5_month != month_str:
        tq_bought_s5 = wf.get("tequan_bought")
        had_slot5 = isinstance(tq_bought_s5, dict) and "5" in tq_bought_s5
        if isinstance(tq_bought_s5, dict):
            tq_bought_s5.pop("5", None)
        cb_s5 = wf.get("charge_bought")
        if isinstance(cb_s5, dict):
            if _safe_reset_int(cb_s5.get("302", 0), 0) > 0 and not had_slot5:
                sf_9000201 = (wf.get("super_funds") or {}).get("9000201")
                if isinstance(sf_9000201, dict):
                    sf_9000201["active"] = True
            cb_s5.pop("302", None)
        wf["slot5_reset_month"] = month_str
        changed = True

    return changed


def get_role_kv(state: dict[str, Any]) -> list[tuple[str, str | int]]:
    """Convert role attributes and currencies into (key, value) pairs for 50002."""
    role = state.get("role") if isinstance(state.get("role"), dict) else {}
    fs = state.get("feisheng") if isinstance(state.get("feisheng"), dict) else {}
    pairs: list[tuple[str, str | int]] = []
    def _safe_kv_int(val: Any, default: int = 0) -> int:
        if isinstance(val, bool) or val is None:
            return default
        if isinstance(val, int):
            return val
        if isinstance(val, float):
            if not math.isfinite(val):
                return default
            try:
                return int(val)
            except (TypeError, ValueError, OverflowError):
                return default
        if isinstance(val, str):
            s = val.strip()
            if not s or not s.isascii():
                return default
            try:
                return int(s)
            except (TypeError, ValueError, OverflowError):
                return default
        return default

    raw_sid = _safe_kv_int(role.get("server_id"), 1) or 1
    fs_stage = _safe_kv_int(fs.get("stage", fs.get("dlc_flag", 0)), 0)
    is_fly = (raw_sid // 100000) > 0 or fs_stage > 0
    eff_sid = (100000 * fs_stage + (raw_sid % 100000 or 1)) if (fs_stage > 0 and raw_sid < 100000) else raw_sid
    open_day_kv = max(1, _safe_kv_int(role.get("open_day"), 7))
    raw_fly_day = _safe_kv_int(role.get("fly_day") if "fly_day" in role else fs.get("fly_day"), 0)
    role_defaults = {
        "main_day": _safe_kv_int(role.get("main_day"), open_day_kv),
        "fly_day": max(1, raw_fly_day) if is_fly else raw_fly_day,
        "firstdlc": _safe_kv_int(role.get("firstdlc") if "firstdlc" in role else fs.get("firstdlc"), 1 if is_fly else 0),
        "fly_type": _safe_kv_int(role.get("fly_type") if "fly_type" in role else fs.get("fly_type"), 1 if is_fly else 0),
    }
    for k in _ROLE_KV_ORDER:
        if k == "server_id":
            pairs.append((k, eff_sid))
        elif k in role:
            pairs.append((k, role[k]))
        elif k in role_defaults:
            pairs.append((k, role_defaults[k]))

    combat = _compute_team_combat(state, 1)
    if combat <= 0:
        partners_kv = state.get("partners") if isinstance(state.get("partners"), list) else []
        combat = sum(int(p.get("power", 0) or 0) for p in partners_kv[:5] if isinstance(p, dict))
    pairs.append(("combat", combat))
    pairs.append(("server_time", int(time.time())))
    pairs.append(("model_icon", int(role.get("model_icon") or 60200001)))

    guild_obj = state.get("guild") if isinstance(state.get("guild"), dict) else {}
    gid_int = _safe_kv_int(guild_obj.get("id", 0), 0)
    if gid_int > 0:
        pairs.append(("guild_id", gid_int))
        pairs.append(("guild_name", str(guild_obj.get("name", "") or "")))
        glv_int = max(1, _safe_kv_int(guild_obj.get("level", 1), 1))
        pairs.append(("guild_lv", glv_int))
    else:
        pairs.append(("guild_id", 0))
        pairs.append(("guild_name", ""))
        pairs.append(("guild_lv", 0))
    fz = state.get("fszc") if isinstance(state.get("fszc"), dict) else {}
    pairs.append(("xianzhi_lv", int(fz.get("xianzhi_lv", 1) or 1)))
    raw_xz_id = int(fz.get("xianzhi_id", 0) or 0)
    pairs.append(("xianzhi_id", raw_xz_id if raw_xz_id >= 60300000 else 0))
    pairs.append(("domain_level", _safe_kv_int(role.get("domain_level"), 101)))

    settings = state.get("settings") if isinstance(state.get("settings"), dict) else {}
    pairs.append(("sound_on_off", str(settings.get("common_2", "1_1"))))
    pairs.append(("main_music", str(settings.get("common_3", "60500001"))))
    if settings.get("yqs_qq"):
        pairs.append(("yqs_qq", str(settings.get("yqs_qq"))))

    import config_loader
    ac_tbl = config_loader.get_table("activityConfig") or {}
    wf = state.get("welfare") if isinstance(state.get("welfare"), dict) else {}
    mc = wf.get("month_cards") if isinstance(wf.get("month_cards"), dict) else {}
    total_rmb = _safe_kv_int(wf.get("total_recharge_rmb", 0), 0)
    charge_bought = wf.get("charge_bought") if isinstance(wf.get("charge_bought"), dict) else {}
    now_ts = int(time.time())

    def _mc_flag(act_id_s: str, def_rmb: int, def_rc: str) -> int:
        cfg = config_loader.get_activity_variant(ac_tbl.get(act_id_s) or {})
        need_rmb = int(cfg.get("recharge", def_rmb) or def_rmb)
        rc_id = str(cfg.get("recharge_id", def_rc))
        dur = max(86400, int(cfg.get("time", 30 * 86400) or 30 * 86400))
        entry = mc.get(act_id_s) if isinstance(mc.get(act_id_s), dict) else {}
        if entry.get("active"):
            exp_ts = _safe_kv_int(entry.get("expires_ts"), 0)
            if exp_ts <= 0 and _safe_kv_int(entry.get("activated_ts"), 0) > 0:
                exp_ts = _safe_kv_int(entry.get("activated_ts"), 0) + dur
            return 0 if (exp_ts > 0 and now_ts >= exp_ts) else 1
        if entry.get("expired"):
            return 0
        return 1 if (total_rmb >= need_rmb or _safe_kv_int(charge_bought.get(rc_id, 0), 0) > 0) else 0

    mc_active = _mc_flag("9900103", 30, "102")
    smc_active = _mc_flag("9900104", 98, "199")
    pairs.append(("month_card", mc_active))
    pairs.append(("super_month_card", smc_active))
    # 2026 new cards are independent paid entitlements, not legacy card state.
    # Keep the calculation in sync with activityConfig actual payment products.
    nmc = wf.get("new_month_cards") if isinstance(wf.get("new_month_cards"), dict) else {}
    for _field, _nid, _dur_default in (("new_month", 9900210, 30), ("new_super_month", 9900211, 30)):
        _ncfg = config_loader.get_activity_variant(ac_tbl.get(str(_nid)) or {})
        _nd = max(1, int(_ncfg.get("time") or 30))
        _naire = nmc.get(str(_nid)) if isinstance(nmc.get(str(_nid)), dict) else {}
        _exp = _safe_kv_int(_naire.get("expires_ts"), 0)
        if not _exp:
            _bought_ts = _safe_kv_int(charge_bought.get(str(_ncfg.get("recharge_id") or "")), 0)
            _exp = _bought_ts + _nd * 86400 if _bought_ts else 0
        _na = int(bool(_exp > now_ts and not (_naire.get("expired") and _safe_kv_int(_naire.get("expires_ts"), 0) <= now_ts)))
        pairs.append((_field, _na))

    currencies = state.get("currencies") if isinstance(state.get("currencies"), dict) else {}
    for cid_str, amount in currencies.items():
        pairs.append((str(cid_str), _safe_kv_int(amount, 0)))
    return pairs


def update_team(
    uid: str,
    team_id: int,
    form_id: int,
    form_list: Any,
    jialiid: int = 0,
) -> dict[str, Any]:
    """Update formation/lineup for team_id, sync is_team flags, and save."""
    with _save_lock(uid):
        state = load_player(uid)
        tid_int = int(team_id or 0)
        if tid_int <= 0:
            return copy.deepcopy(state)
        owned_uids = {str(p.get("uid", "")) for p in state.get("partners", []) if p.get("uid")}
        raw_norm = _normalize_form_list(form_list)
        norm_list: list[dict[str, str]] = []
        seen_uids: set[str] = set()
        seen_pos: set[str] = set()
        for entry in raw_norm:
            pos = str(entry.get("key", ""))
            p_uid = str(entry.get("value", ""))
            if not p_uid or p_uid == "0" or p_uid not in owned_uids:
                continue
            if p_uid in seen_uids or pos in seen_pos:
                continue
            seen_uids.add(p_uid)
            seen_pos.add(pos)
            norm_list.append({"key": pos, "value": p_uid})
        if tid_int == 1 and not norm_list:
            return copy.deepcopy(state)
        tid_str = str(tid_int)

        teams = state.setdefault("teams", {})
        teams.pop("0", None)
        teams[tid_str] = {
            "team_id": tid_int,
            "form_id": int(form_id),
            "form_list": norm_list,
            "combat": 0,
            "jialiid": int(jialiid),
        }

        if tid_int == 1:
            in_team_uids = {entry["value"] for entry in norm_list}
            for p in state.get("partners", []):
                p["is_team"] = 1 if p.get("uid") in in_team_uids else 0
            recompute_all_powers(state)
        else:
            teams[tid_str]["combat"] = _compute_team_combat(state, tid_int)
        save_player(uid, state)
        return copy.deepcopy(state)


def apply_battle_victory(uid: str, fb_id: int, awards: Any) -> dict[str, Any]:
    """Advance fb_id on victory, grant awards into state, and save."""
    with _save_lock(uid):
        state = load_player(uid)
        role = state.setdefault("role", {})
        cur_fb = int(role.get("fb_id", 401010001))
        if int(fb_id) >= cur_fb:
            role["fb_id"] = get_next_fb_id(int(fb_id))

        for entry in awards or []:
            if isinstance(entry, dict):
                cid = int(entry.get("cid", entry.get("key", 0)))
                count = int(entry.get("count", entry.get("value", 0)))
            else:
                cid = int(entry[0])
                count = int(entry[1])
            if cid > 0 and count > 0:
                _add_award_to_state(state, cid, count)

        save_player(uid, state)
        return copy.deepcopy(state)


def apply_guaji_pickup(uid: str) -> tuple[dict[str, Any], list[tuple[int, int]]]:
    """Grant accumulated idle rewards based on current fb_id drop_resources."""
    with _save_lock(uid):
        state = load_player(uid)
        fb_id = int(state.get("role", {}).get("fb_id", 401010001))
        stage = get_stage_info(fb_id)
        rates = stage.get("drop_resources", [10, 83, 163, 10])
        cids = (200000001, 200000009, 200000002, 200000006)

        now = int(time.time())
        has_prev = "last_guaji_time" in state and state.get("last_guaji_time") is not None
        last_ts = int(state.get("last_guaji_time", now - 600))
        if has_prev and (now - last_ts) < 60:
            return copy.deepcopy(state), []
        import config_loader
        hang_cfg = (config_loader.get_table("exploregeneralConfig") or {}).get("hang") or {}
        vip_times = hang_cfg.get("vip_time") or [43200]
        role = state.get("role") or {}
        vip_lv = max(0, int(role.get("vip_level", role.get("vip", 0)) or 0))
        max_safe_sec = int(vip_times[min(vip_lv, len(vip_times) - 1)])
        max_min = max(1, max_safe_sec // 60)
        elapsed_min = max(1, min(max_min, (now - last_ts) // 60))

        awards: list[tuple[int, int]] = []
        for idx, cid in enumerate(cids):
            rate = int(rates[idx]) if idx < len(rates) else 0
            amount = rate * elapsed_min
            if amount > 0:
                _add_award_to_state(state, cid, amount)
                awards.append((cid, amount))

        state["last_guaji_time"] = now
        save_player(uid, state)
        return copy.deepcopy(state), awards
