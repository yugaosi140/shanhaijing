"""PvP subsystem protocol handlers (104xx multi-team, 119xx arena, 122xx dianfeng, 126xx daoguan, 131xx ladder, 150xx wending, 179xx bullring)."""

from __future__ import annotations

import copy
import os
import random
import sys
import time
from typing import Any

_HANDLERS_DIR = os.path.dirname(os.path.abspath(__file__))
_MOCK_DIR = os.path.dirname(_HANDLERS_DIR)
if _MOCK_DIR not in sys.path:
    sys.path.insert(0, _MOCK_DIR)

import battle_engine
import config_loader
import handlers
import player_state
import proto_schema

FIGHT_TYPE_ARENA = 404
FIGHT_TYPE_DAOGUAN = 406
FIGHT_TYPE_LADDER = 409
FIGHT_TYPE_BULLRING = 463
FIGHT_TYPE_WENDING = 474
FIGHT_TYPE_WEIMIAN = 473
FIGHT_TYPE_KINGWAR = 457

_FALLBACK_ENEMY_POOL = (12020712, 12011012, 12011312, 12030112, 12011512)
_PVP_ROSTER_BY_CAMP: dict[int, list[int]] | None = None


def _get_pvp_roster_by_camp() -> dict[int, list[int]]:
    """Build deterministic camp-grouped pool of real playable 5-star+ beasts from partnerConfig."""
    global _PVP_ROSTER_BY_CAMP
    if _PVP_ROSTER_BY_CAMP is not None:
        return _PVP_ROSTER_BY_CAMP
    pc = config_loader.get_table("partnerConfig") or {}
    by_camp: dict[int, list[int]] = {1: [], 2: [], 3: [], 4: [], 5: []}
    for k, row in sorted(pc.items()):
        if not str(k).isdigit() or not isinstance(row, dict):
            continue
        cid = int(k)
        qual = int(row.get("quality", 0) or 0)
        name = str(row.get("name", "") or "")
        sg = row.get("skill_group")
        if qual < 5 or not isinstance(sg, dict) or not sg:
            continue
        if any(tok in name for tok in ("木桩", "异兽", "测试", "碎片")):
            continue
        camp = int(row.get("camp", 1) or 1)
        by_camp.setdefault(camp if camp in by_camp else 1, []).append(cid)
    cleaned: dict[int, list[int]] = {}
    for camp, cids in by_camp.items():
        seen_sp: set[int] = set()
        picked: list[int] = []
        for cid in sorted(cids, reverse=True):
            sp = cid // 100
            if sp in seen_sp:
                continue
            seen_sp.add(sp)
            picked.append(cid)
        cleaned[camp] = sorted(picked) if picked else list(_FALLBACK_ENEMY_POOL)
    _PVP_ROSTER_BY_CAMP = cleaned
    return cleaned


def _pvp_star_for_power(opp_power: int) -> int:
    """Smooth opponent star progression based on combat power."""
    p = max(0, int(opp_power or 0))
    if p < 60_000:
        return 5
    if p < 180_000:
        return 7
    if p < 500_000:
        return 9
    if p < 1_500_000:
        return 11
    return 13


def _build_pvp_opponent_squad(
    seed_key: Any,
    lead_cid: int = 0,
    opp_power: int = 0,
    count: int = 5,
) -> list[int]:
    """Build a diverse, camp-synergized real opponent lineup from partnerConfig."""
    pc = config_loader.get_table("partnerConfig") or {}
    by_camp = _get_pvp_roster_by_camp()
    seed = sum(ord(ch) * (i + 1) for i, ch in enumerate(str(seed_key))) if not isinstance(seed_key, int) else abs(seed_key)
    c = max(1, min(5, int(count)))
    squad: list[int] = []
    lead_camp = 0
    if lead_cid > 0 and str(lead_cid) in pc:
        squad.append(int(lead_cid))
        lead_camp = int((pc.get(str(lead_cid)) or {}).get("camp", 1) or 1)
    if lead_camp not in (1, 2, 3, 4, 5):
        lead_camp = (seed % 5) + 1
    sec_camp = ((lead_camp + (seed % 4)) % 5) + 1
    pri_pool = by_camp.get(lead_camp) or list(_FALLBACK_ENEMY_POOL)
    sec_pool = by_camp.get(sec_camp) or list(_FALLBACK_ENEMY_POOL)
    pri_quota = 4 if int(opp_power or 0) >= 500_000 else 3
    while len(squad) < c:
        pool = pri_pool if len(squad) < pri_quota else sec_pool
        idx = (seed * 11 + len(squad) * 7 + (int(opp_power or 0) // 10000)) % len(pool)
        cand = pool[idx]
        if cand in squad:
            for alt in pool:
                if alt not in squad:
                    cand = alt
                    break
        squad.append(cand)
        if len(squad) >= c:
            break
    return squad[:c]


_normalize_awards = handlers.normalize_awards
_grant_awards = handlers.grant_awards


def _role_combat(state: dict[str, Any]) -> int:
    combat = handlers.get_player_combat(state)
    if combat <= 0:
        combat = player_state._compute_team_combat(state, 1)
    return max(1, combat)


def _inc_daily_progress(state: dict[str, Any], key: str, delta: int = 1) -> None:
    player_state.ensure_tasks_daily_reset(state)
    dp = state.setdefault("tasks", {}).setdefault("daily_progress", {})
    dp[key] = int(dp.get(key, 0)) + int(delta)


def _sync_packets(state: dict[str, Any]) -> list[tuple[str, int, bytes]]:
    return [
        ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(state)})),
        (
            "PUSH",
            50003,
            proto_schema.encode_by_id(
                50003,
                {"items": handlers._normalize_bag_items_for_proto(state.get("bag", [])), "type": 1},
            ),
        ),
    ]


def _sorted_robots(fight_prefix: str | None = None) -> list[tuple[str, dict[str, Any]]]:
    robots = config_loader.get_table("robotConfig")
    items = [
        (str(k), v)
        for k, v in robots.items()
        if str(k).isdigit()
        and isinstance(v, dict)
        and (fight_prefix is None or str(v.get("fight_id", "")).startswith(fight_prefix))
    ]
    items.sort(key=lambda kv: int(kv[0]))
    return items


def _robot_head_id(rob: dict[str, Any]) -> str:
    """Resolve a robot's partner icon cid to a valid headConfig ID (e.g. '60000016')."""
    icon_cid = int(rob.get("icon", 0) or 0)
    if icon_cid:
        head_cfg = config_loader.get_table("headConfig")
        for hk, hv in head_cfg.items():
            if isinstance(hv, dict) and int(hv.get("icon", 0) or 0) == icon_cid:
                return str(hk)
    return "60001312"


def _sports_model_id(rob: dict[str, Any] | None = None, rid: str = "1") -> str:
    """Resolve a valid visualizeConfig ID so podium roles never fall back to silhouettes."""
    vis_cfg = config_loader.get_table("visualizeConfig") or {}
    if isinstance(rob, dict):
        res_id = str(rob.get("res_id", "") or "").strip()
        if res_id in vis_cfg:
            return res_id
    fallback = ("60200001", "60200002", "60200003", "60200004", "60200005")
    idx = int(rid) % len(fallback) if str(rid).isdigit() else 0
    return fallback[idx]


def _resolve_robot_by_playid(playid: str) -> tuple[str, dict[str, Any]]:
    robots = config_loader.get_table("robotConfig") or {}
    raw = playid[4:] if playid.startswith("rob_") else playid
    stripped = raw.lstrip("0") or raw
    if raw in robots and isinstance(robots[raw], dict):
        return raw, robots[raw]
    if stripped in robots and isinstance(robots[stripped], dict):
        return stripped, robots[stripped]
    return stripped, {}


def _robot_to_sports_player(
    rid: str,
    rob: dict[str, Any],
    rank: int,
    liked_ids: set[str],
    love_counts: dict[str, int],
    get_score: int = 18,
) -> dict[str, Any]:
    # SportsMainWindow requires playid.length >= 11 before hiding imgNull silhouette!
    rid_str = str(rid).strip() or "1"
    playid = f"rob_{rid_str.zfill(8)}"
    icon_cid = int(rob.get("icon", 12010105))
    head_id = _robot_head_id(rob)
    return {
        "playid": playid,
        "playlevel": int(rob.get("lv", 40)),
        "playnum": int(rob.get("capability", 20000)),
        "counts": int(rob.get("integral", 1000)),
        "name": str(rob.get("name", f"道友{rid}")),
        "cid": head_id,
        "rank": int(rank),
        "lovenum": int(love_counts.get(playid, 0)),
        "state": 1 if playid in liked_ids else 0,
        "modelid": _sports_model_id(rob, rid_str),
        "family": "散修盟",
        "tou_lists": [str(icon_cid)],
        "force": 0,
        "is_by": 0,
        "get_score": int(get_score),
    }


def _pick_arena_opponents(
    state: dict[str, Any],
    count: int = 3,
    *,
    rng: random.Random | None = None,
) -> list[dict[str, Any]]:
    robots = _sorted_robots(fight_prefix="404") or _sorted_robots()
    if not robots:
        return []
    combat = _role_combat(state)
    score = int(state.get("arena", {}).get("score", 1000))
    liked = {str(x) for x in (state.get("arena", {}).get("liked_ids") or [])}
    loves = state.get("arena", {}).get("love_counts") or {}

    # Order robots by how close their capability is to player's combat
    by_cap = sorted(
        robots,
        key=lambda kv: (abs(int(kv[1].get("capability", 0)) - combat), int(kv[0])),
    )
    pool = by_cap[: min(len(by_cap), 40)]
    chooser = rng if rng is not None else random
    chosen = chooser.sample(pool, k=min(count, len(pool)))
    chosen.sort(key=lambda kv: int(kv[1].get("capability", 0)))

    out: list[dict[str, Any]] = []
    for idx, (rid, rob) in enumerate(chosen, start=1):
        opp_rank = max(1, int(state.get("arena", {}).get("rank", 100)) + (idx - 2) * 5)
        sp = _robot_to_sports_player(
            rid,
            rob,
            rank=opp_rank,
            liked_ids=liked,
            love_counts=loves,
            get_score=15 + idx * 3,
        )
        sp["counts"] = max(800, score + (idx - 2) * 35)
        sp["robot_id"] = rid
        sp["fight_id"] = int(rob.get("fight_id", 404010001))
        out.append(sp)
    return out


def _ensure_arena_opponents(state: dict[str, Any]) -> list[dict[str, Any]]:
    arena = state.setdefault("arena", {})
    opponents = list(arena.get("opponents") or [])
    if not opponents or any(
        not str(o.get("cid", "")).startswith("6000") or len(str(o.get("playid", ""))) < 11
        for o in opponents
    ):
        opponents = _pick_arena_opponents(state, count=3)
        arena["opponents"] = opponents
    return opponents


def _arena_zhou_awards(arena: dict[str, Any]) -> list[dict[str, Any]]:
    pa = config_loader.get_table("personAthleticsConfig")
    times_award = pa.get("times_award") or {}
    claimed = {str(x) for x in (arena.get("claimed_times") or [])}
    return [
        {"key": str(k), "value": 1 if str(k) in claimed else 0}
        for k in sorted(times_award.keys(), key=lambda x: int(x) if str(x).isdigit() else 0)
    ]


def _build_sports_back(state: dict[str, Any]) -> dict[str, Any]:
    arena = state.setdefault("arena", {})
    opponents = _ensure_arena_opponents(state)
    claimed_scores = [str(x) for x in (arena.get("claimed_scores") or [])]
    now = int(time.time())
    return {
        "splayers": opponents,
        "myrank": int(arena.get("rank", 100)),
        "mycounts": int(arena.get("score", 1000)),
        "zhouawrads": _arena_zhou_awards(arena),
        "endtimer": 86400,
        "allnum": int(arena.get("total_fights", 0)),
        "freenum": int(arena.get("free_times", 5)),
        "opentime": now - 86400,
        "endtime": now + 86400 * 6,
        "total": int(arena.get("score", 1000)),
        "score_awards": "_".join(claimed_scores),
    }


def _handle_11901_sports_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    # Strictly read-only in-memory snapshot with period resets & deterministic fallback opponents (0 save_player calls)
    view = copy.deepcopy(player_state.load_player(sess.uid))
    player_state.ensure_welfare_period_resets(view)
    arena = view.get("arena") or {}
    if not arena.get("opponents"):
        det_rng = random.Random(_role_combat(view) ^ int(arena.get("score", 1000) or 1000) ^ 11901)
        view.setdefault("arena", {})["opponents"] = _pick_arena_opponents(view, count=3, rng=det_rng)
    return [("SEND", 31901, proto_schema.encode_by_id(31901, _build_sports_back(view)))]


def _build_sports_ranks_payload(state: dict[str, Any]) -> dict[str, Any]:
    arena = state.get("arena", {})
    role = state.get("role", {})
    liked = {str(x) for x in (arena.get("liked_ids") or [])}
    loves = arena.get("love_counts") or {}
    combat = _role_combat(state)
    raw_pid = str(role.get("player_id", "100001"))
    podium_pid = raw_pid if len(raw_pid) >= 11 else f"10001{raw_pid.zfill(6)}"
    vis_cfg = config_loader.get_table("visualizeConfig") or {}
    role_model = str(role.get("model_icon") or "60200001")
    if role_model not in vis_cfg:
        role_model = "60200001"

    player_entry = {
        "playid": podium_pid,
        "playlevel": int(role.get("level", 60)),
        "playnum": combat,
        "counts": int(arena.get("score", 1000)),
        "name": str(role.get("role_name", "本地道君")),
        "cid": str(role.get("head", 60001312)),
        "rank": int(arena.get("rank", 100)),
        "lovenum": int(loves.get(podium_pid, loves.get(raw_pid, 0))),
        "state": 1 if (podium_pid in liked or raw_pid in liked) else 0,
        "modelid": role_model,
        "family": str((state.get("guild") or {}).get("name") or "暂无"),
        "tou_lists": [str(p.get("cid", "12010212")) for p in state.get("partners", [])[:3]] or ["12010212"],
        "force": 0,
        "is_by": 0,
        "get_score": 0,
    }

    ranks = [player_entry]
    robots = _sorted_robots(fight_prefix="404") or _sorted_robots()
    step = max(1, len(robots) // 25)
    for idx in range(0, min(len(robots), step * 20), step):
        rid, rob = robots[idx]
        ranks.append(
            _robot_to_sports_player(
                rid,
                rob,
                rank=len(ranks) + 1,
                liked_ids=liked,
                love_counts=loves,
            )
        )
    ranks.sort(key=lambda r: (-int(r.get("counts", 0)), -int(r.get("playnum", 0))))
    for idx, r in enumerate(ranks, start=1):
        r["rank"] = idx

    return {
        "ranks": ranks[:20],
        "lovenum": len(liked),
        "mylove": int(loves.get(podium_pid, loves.get(raw_pid, 0))),
    }


def _load_pvp_readonly_view(uid: str) -> dict[str, Any]:
    """Return a deep-copied state with period resets applied in-memory (0 save_player disk writes)."""
    view = copy.deepcopy(player_state.load_player(uid))
    player_state.ensure_welfare_period_resets(view)
    return view


def _handle_11902_sports_ranks(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_pvp_readonly_view(sess.uid)
    return [("SEND", 31902, proto_schema.encode_by_id(31902, _build_sports_ranks_payload(state)))]


def _handle_11903_sports_addlove(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Sports_Addlove", body)
    target_id = str(req.get("playid", ""))
    pa = config_loader.get_table("personAthleticsConfig")
    worship_award = pa.get("worship_award") or [[200000002, 3000]]
    worship_limit = max(1, int(pa.get("worship_times", 10) or 10))
    granted: list[tuple[int, int]] = []
    player_data_holder: list[dict[str, Any]] = []

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        arena = st.setdefault("arena", {})
        liked = arena.setdefault("liked_ids", [])
        loves = arena.setdefault("love_counts", {})
        if target_id and target_id not in liked and len(liked) < worship_limit:
            liked.append(target_id)
            loves[target_id] = int(loves.get(target_id, 0)) + 1
            granted.extend(_grant_awards(st, worship_award))

        rid, rob = _resolve_robot_by_playid(target_id)
        if rob:
            sp = _robot_to_sports_player(
                str(rid),
                rob,
                rank=1,
                liked_ids=set(liked),
                love_counts=loves,
            )
        else:
            sp = {
                "playid": target_id if len(target_id) >= 11 else f"rob_{rid.zfill(8)}",
                "playlevel": 50,
                "playnum": 50000,
                "counts": 1000,
                "name": "道友",
                "cid": "60001312",
                "rank": 1,
                "lovenum": int(loves.get(target_id, 1)),
                "state": 1,
                "modelid": "60200001",
                "family": "散修盟",
                "tou_lists": ["60001312"],
                "get_score": 18,
            }
        player_data_holder.append(sp)

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    packets.append(("SEND", 31903, proto_schema.encode_by_id(31903, {"playerdata": player_data_holder[0]})))
    return packets


def _handle_11904_sports_upemy(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    def _mutate(st: dict[str, Any]) -> None:
        st.setdefault("arena", {})["opponents"] = _pick_arena_opponents(st, count=3)

    state = player_state.mutate_player(sess.uid, _mutate)
    opponents = state.get("arena", {}).get("opponents", [])
    return [("SEND", 31904, proto_schema.encode_by_id(31904, {"emylist": opponents}))]


def _handle_11905_sports_getaward(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Sports_Getawrad", body)
    award_id = str(req.get("awradid", ""))
    pa = config_loader.get_table("personAthleticsConfig")
    times_award = pa.get("times_award") or {}
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        arena = st.setdefault("arena", {})
        claimed = arena.setdefault("claimed_times", [])
        total_fights = int(arena.get("total_fights", 0) or 0)
        need_fights = int(award_id) if award_id.isdigit() else 10**9
        if award_id in times_award and total_fights >= need_fights and award_id not in {str(x) for x in claimed}:
            claimed.append(award_id)
            granted.extend(_grant_awards(st, times_award[award_id]))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31905, proto_schema.encode_by_id(31905, {"zhouawrad": _arena_zhou_awards(state.get("arena", {}))})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_11906_sports_reports(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    reports = list(state.get("arena", {}).get("records") or [])
    return [("SEND", 31906, proto_schema.encode_by_id(31906, {"reports": reports}))]


def _handle_11907_sports_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Cahallge_Sports", body)
    target_id = str(req.get("playid", ""))
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    arena = state.get("arena", {})
    pa = config_loader.get_table("personAthleticsConfig")
    cost_pair = pa.get("challenge_cost") or [203000006, 1]
    cost_cid = int(cost_pair[0])
    cost_qty = max(1, int(cost_pair[1]))
    free_pre = int(arena.get("free_times", 5))
    if free_pre <= 0 and player_state.get_item_count(state, cost_cid) < cost_qty:
        return [("SEND", 31901, proto_schema.encode_by_id(31901, _build_sports_back(state)))]
    opponents = _ensure_arena_opponents(state)
    opp = next((o for o in opponents if str(o.get("playid")) == target_id), None)

    if opp is None:
        rid, rob = _resolve_robot_by_playid(target_id)
        if not rob:
            rid = "10"
            rob = config_loader.get_table("robotConfig").get("10", {})
        opp = _robot_to_sports_player(
            str(rid),
            rob,
            rank=int(arena.get("rank", 100)),
            liked_ids=set(),
            love_counts={},
        )
        opp["fight_id"] = int(rob.get("fight_id", 404010001))

    opp_power = max(1, int(opp.get("playnum", 30000)))
    tou_list = opp.get("tou_lists") or []
    if tou_list and str(tou_list[0]).isdigit():
        opp_cid = int(tou_list[0])
    else:
        opp_cid = 12010105
    enemy_cids = _build_pvp_opponent_squad(f"arena_{target_id}_{opp_power}", lead_cid=opp_cid, opp_power=opp_power, count=5)
    raw_fid = int(opp.get("fight_id", FIGHT_TYPE_ARENA * 1_000_000 + 1))
    battle_id = raw_fid if str(raw_fid).startswith(str(FIGHT_TYPE_ARENA)) else (FIGHT_TYPE_ARENA * 1_000_000 + (raw_fid % 1_000_000))
    # Derive authentic config-driven Arena fight awards from personAthleticsConfig.daily_award
    my_rank_pre = max(1, int(arena.get("rank", 100) or 100))
    daily_aw_map = pa.get("daily_award") or {}
    tier_raw: list[Any] = []
    if isinstance(daily_aw_map, dict):
        for rk_key, rk_val in daily_aw_map.items():
            parts = str(rk_key).split("_")
            try:
                lo = int(parts[0])
                hi = int(parts[1]) if len(parts) > 1 else lo
            except (TypeError, ValueError):
                continue
            if lo <= my_rank_pre <= hi and isinstance(rk_val, list):
                tier_raw = rk_val
                break
        if not tier_raw:
            tier_raw = next((v for v in reversed(list(daily_aw_map.values())) if isinstance(v, list) and v), [])
    win_awards: list[tuple[int, int]] = []
    for pair in tier_raw:
        if isinstance(pair, (list, tuple)) and len(pair) >= 2:
            cid_i, qty_i = int(pair[0]), int(pair[1])
            if cid_i > 0 and qty_i > 0:
                scaled = max(5, int(round(qty_i * 0.35)))
                win_awards.append((cid_i, scaled))
    if not any(cid_i == 200000002 for cid_i, _ in win_awards):
        win_awards.append((200000002, max(8000, 25000 - min(200, my_rank_pre) * 75)))
    if not win_awards:
        win_awards = [(200000013, 150), (201000003, 15), (200000002, 12000)]

    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=enemy_cids,
        fight_type=FIGHT_TYPE_ARENA,
        battle_id=battle_id,
        rname=str(opp.get("name", "斗法对手")),
        awards=win_awards,
        enemy_level=int(opp.get("playlevel", 55)),
        enemy_star=_pvp_star_for_power(opp_power),
        enemy_target_power=opp_power,
    )
    win = int(fight_dict.get("result", 0)) == 1
    opp_rank_pre = max(1, int(opp.get("rank", my_rank_pre) or my_rank_pre))
    rank_diff = opp_rank_pre - my_rank_pre
    int_tbl = (pa.get("fight_win_integral") if win else pa.get("fight_lose_integral")) or {}
    delta = 18 if win else -10
    if isinstance(int_tbl, dict) and int_tbl:
        best_k: int | None = None
        for k_str in int_tbl.keys():
            try:
                ki = int(k_str)
            except (TypeError, ValueError):
                continue
            if ki <= rank_diff and (best_k is None or ki > best_k):
                best_k = ki
        if best_k is None:
            try:
                best_k = min(int(k) for k in int_tbl.keys())
            except (TypeError, ValueError):
                best_k = None
        if best_k is not None:
            delta = int(int_tbl.get(str(best_k), delta))

    role_info = state.get("role", {})
    p_head = str(role_info.get("head", 60001312) or 60001312)
    p_frame = str(role_info.get("head_frame", 60100001) or 60100001)
    p_name = str(role_info.get("role_name", "本地道君") or "本地道君").replace("_", "")
    p_new_score = max(0, int(arena.get("score", 1000)) + delta)

    opp_head = str(opp.get("cid", "60001312") or "60001312")
    opp_frame = "60100001"
    opp_name = str(opp.get("name", "斗法对手") or "斗法对手").replace("_", "")
    opp_delta = -delta if win else 10
    opp_new_score = max(0, int(opp.get("counts", 1000)) + opp_delta)
    # FightJJCWinView / FightJJCLoseView read extAwards[batch][0..1] as
    # [head, head_frame, name, newScore, scoreDelta].
    fight_dict["ext"] = [
        {"key": "1", "value": f"{p_head}_{p_frame}_{p_name}_{p_new_score}_{delta}"},
        {"key": "2", "value": f"{opp_head}_{opp_frame}_{opp_name}_{opp_new_score}_{opp_delta}"},
    ]

    fought = [False]

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        ar = st.setdefault("arena", {})
        free_t = int(ar.get("free_times", 5))
        if free_t > 0:
            ar["free_times"] = free_t - 1
        elif not player_state.consume_item(st, cid=cost_cid, count=cost_qty):
            return
        fought[0] = True
        ar["total_fights"] = int(ar.get("total_fights", 0)) + 1
        ar["score"] = max(0, int(ar.get("score", 1000)) + delta)
        if win:
            ar["rank"] = max(1, int(ar.get("rank", 100)) - 3)
            _grant_awards(st, win_awards)
        else:
            ar["rank"] = min(1000, int(ar.get("rank", 100)) + 1)

        vid = battle_engine.record_battle_video(st, fight_dict)
        _inc_daily_progress(st, "arena", 1)
        recs = ar.setdefault("records", [])
        recs.insert(
            0,
            {
                "emydata": {
                    "playid": str(opp.get("playid", "rob_1")),
                    "playlevel": int(opp.get("playlevel", 50)),
                    "playnum": opp_power,
                    "counts": int(opp.get("counts", 1000)),
                    "name": str(opp.get("name", "斗法对手")),
                    "cid": str(opp.get("cid", "60001312")),
                    "rank": int(opp.get("rank", 100)),
                    "lovenum": 0,
                    "state": 0,
                    "modelid": str(opp.get("modelid", "60200001")),
                    "family": "散修盟",
                    "tou_lists": list(opp.get("tou_lists") or [str(opp.get("cid", "60001312"))]),
                },
                "mvid": vid,
                "video_id": vid,
                "timer": int(time.time()),
                "lownum": delta,
                "pktype": 1,
                "result": 1 if win else 2,
            },
        )
        del recs[20:]
        ar["opponents"] = _pick_arena_opponents(st, count=3)

    state = player_state.mutate_player(sess.uid, _mutate)
    if not fought[0]:
        return [("SEND", 31901, proto_schema.encode_by_id(31901, _build_sports_back(state)))]
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 31901, proto_schema.encode_by_id(31901, _build_sports_back(state))),
        ("PUSH", 31902, proto_schema.encode_by_id(31902, _build_sports_ranks_payload(state))),
    ]
    if win:
        packets.extend(handlers.push_award_and_sync(state, win_awards, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _handle_11908_sports_score_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Sports_Score_Award", body)
    key = str(req.get("key", "")).strip()
    pa = config_loader.get_table("personAthleticsConfig")
    score_cfg = pa.get("score_award") or pa.get("stage_award") or {}
    section_cfg = pa.get("section") or {}
    valid_keys = {str(k) for k in score_cfg.keys()} if score_cfg else {str(k) for k in section_cfg.keys() if str(k).isdigit()}
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        arena = st.setdefault("arena", {})
        claimed = arena.setdefault("claimed_scores", [])
        if not key or not key.isdigit():
            return
        if valid_keys and key not in valid_keys:
            return
        if int(arena.get("score", 0) or 0) < int(key):
            return
        if key not in {str(x) for x in claimed}:
            claimed.append(key)
            raw_aw = score_cfg.get(key) or [[200000013, 200]]
            granted.extend(_grant_awards(st, raw_aw))

    state = player_state.mutate_player(sess.uid, _mutate)
    joined = "_".join(str(x) for x in (state.get("arena", {}).get("claimed_scores") or []))
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31908, proto_schema.encode_by_id(31908, {"score_awards": joined})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


# ---------- 131xx 斗神殿/天梯 ----------

def _dict_ro(state: Any, key: str) -> dict[str, Any]:
    val = state.get(key) if isinstance(state, dict) else None
    return val if isinstance(val, dict) else {}


def _dict_rw(state: dict[str, Any], key: str, default: dict[str, Any] | None = None) -> dict[str, Any]:
    val = state.get(key)
    if not isinstance(val, dict):
        val = dict(default) if default else {}
        state[key] = val
    return val


def _list_ro(container: Any, key: str) -> list[Any]:
    val = container.get(key) if isinstance(container, dict) else None
    return val if isinstance(val, list) else []


def _list_rw(container: dict[str, Any], key: str, default: list[Any] | None = None) -> list[Any]:
    val = container.get(key)
    if not isinstance(val, list):
        val = list(default) if default else []
        container[key] = val
    return val


def _pick_ladder_opponents(state: dict[str, Any]) -> list[dict[str, Any]]:
    sa = config_loader.get_table("serviceAthleticsConfig")
    rob_range = sa.get("robot_id") or [1001, 1256]
    lo, hi = int(rob_range[0]), int(rob_range[1])
    robots = config_loader.get_table("robotConfig")
    candidates = [
        (str(i), robots[str(i)])
        for i in range(lo, hi + 1)
        if str(i) in robots and isinstance(robots[str(i)], dict)
    ]
    if not candidates:
        candidates = _sorted_robots()[:20]

    my_rank = max(6, int(_dict_ro(state, "ladder").get("rank", 100) or 100))
    chosen = random.sample(candidates, k=min(5, len(candidates)))
    out: list[dict[str, Any]] = []
    for idx, (rid, rob) in enumerate(chosen):
        opp_rank = max(1, my_rank - (5 - idx) * 4)
        out.append(
            {
                "playerid": f"rob_{rid}",
                "rank": opp_rank,
                "name": str(rob.get("name", f"天梯强者{idx + 1}")),
                "power": int(rob.get("capability", 200000)),
                "moldid": str(rob.get("res_id", 60200131)),
                "domain": 0,
                "is_by": 0,
                "icon": int(rob.get("icon", 12010105)),
                "lv": int(rob.get("lv", 80)),
            }
        )
    out.sort(key=lambda x: int(x["rank"]))
    return out


def _ensure_ladder_opponents(state: dict[str, Any]) -> list[dict[str, Any]]:
    ladder = _dict_rw(state, "ladder")
    raw_items = ladder.get("opponents")
    items = list(raw_items) if isinstance(raw_items, list) else []
    if not items:
        items = _pick_ladder_opponents(state)
        ladder["opponents"] = items
    return items


def _build_ladder_info(state: dict[str, Any]) -> dict[str, Any]:
    sa = config_loader.get_table("serviceAthleticsConfig")
    vip_lv = int(_dict_ro(state, "role").get("vip_level", 3) or 3)
    limits = sa.get("times_limit_vip") or [15]
    buy_limit = int(limits[min(vip_lv, len(limits) - 1)])
    ladder = _dict_ro(state, "ladder")
    buy_used = int(ladder.get("buy_used", 0))
    return {
        "my_rank": int(ladder.get("rank", 100)),
        "challenge": int(ladder.get("times", 5)),
        "buy": max(0, buy_limit - buy_used),
        "entry": 1,
        "items": _ensure_ladder_opponents(state),
        "timer": 86400,
    }


def _handle_13101_ladder_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    view = _load_pvp_readonly_view(sess.uid)
    _ensure_ladder_opponents(view)
    return [("SEND", 33101, proto_schema.encode_by_id(33101, _build_ladder_info(view)))]


def _handle_13102_ladder_refresh(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    def _mutate(st: dict[str, Any]) -> None:
        _dict_rw(st, "ladder")["opponents"] = _pick_ladder_opponents(st)

    state = player_state.mutate_player(sess.uid, _mutate)
    items = _dict_ro(state, "ladder").get("opponents", [])
    if not isinstance(items, list):
        items = []
    return [("SEND", 33102, proto_schema.encode_by_id(33102, {"items": items, "success": 1}))]


def _handle_13103_ladder_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Ladder_Challenge", body) if body else {"type": 1}
    ch_type = int(req.get("type", 1))
    target_id = str(req.get("playerid", ""))
    target_rank = int(req.get("rank", 0))

    state = player_state.load_player_with_resets(sess.uid, persist=False)
    sa = config_loader.get_table("serviceAthleticsConfig")
    buy_cost = sa.get("times_buy") or [200000003, 20]
    vip_lv = int(state.get("role", {}).get("vip_level", 3))
    limits = sa.get("times_limit_vip") or [15]
    buy_limit = int(limits[min(vip_lv, len(limits) - 1)])
    ld_pre = _dict_ro(state, "ladder")
    if ch_type == 4:
        if int(ld_pre.get("buy_used", 0)) >= buy_limit or player_state.get_currency(state, int(buy_cost[0])) < int(buy_cost[1]):
            return [("SEND", 33101, proto_schema.encode_by_id(33101, _build_ladder_info(state)))]
    else:
        if int(ld_pre.get("times", 5)) <= 0:
            return [("SEND", 33101, proto_schema.encode_by_id(33101, _build_ladder_info(state)))]
    opponents = _ensure_ladder_opponents(state)
    opp = next((o for o in opponents if str(o.get("playerid")) == target_id), None)
    if opp is None and opponents:
        opp = opponents[0]
    if opp is None:
        opp = {
            "playerid": (target_id or "rob1001").replace("_", ""),
            "rank": target_rank or 90,
            "name": "天梯守卫",
            "power": 300000,
            "moldid": "60200131",
            "icon": 12010105,
            "lv": 70,
        }

    if target_rank <= 0:
        target_rank = int(opp.get("rank", 90))
    opp_power = max(1, int(opp.get("power", 300000)))
    opp_cid = int(opp.get("icon", 12010105))
    battle_id = FIGHT_TYPE_LADDER * 1_000_000 + target_rank
    sa_win = (sa.get("fight_win_award") or {}).get("0") or [[200000017, 50]]
    win_awards = [(int(p[0]), int(p[1])) for p in sa_win if isinstance(p, list) and len(p) >= 2] + [(200000002, 15000)]

    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pvp_opponent_squad(f"ladder_{target_id}_{target_rank}", lead_cid=opp_cid, opp_power=opp_power, count=5),
        fight_type=FIGHT_TYPE_LADDER,
        battle_id=battle_id,
        rname=str(opp.get("name", "天梯对手")),
        awards=win_awards,
        enemy_level=int(opp.get("lv", 70)),
        enemy_star=_pvp_star_for_power(opp_power),
        enemy_target_power=opp_power,
    )
    win = int(fight_dict.get("result", 0)) == 1
    old_rank_pre = int(ld_pre.get("rank", 100) or 100)
    new_rank_pre = min(old_rank_pre, target_rank) if win else old_rank_pre
    role_info = state.get("role", {})
    p_head = str(role_info.get("head", 60001312) or 60001312)
    p_frame = str(role_info.get("head_frame", 60100001) or 60100001)
    p_name = str(role_info.get("role_name", "本地道君") or "本地道君").replace("_", "")
    opp_head = _robot_head_id(opp)
    opp_name = str(opp.get("name", "天梯对手") or "天梯对手").replace("_", "")
    improved = 1 if (win and new_rank_pre < old_rank_pre) else 0
    # FightLadderWinView.updateShow reads [head, head_frame, name, rank, isUp, isMax],
    # while FightLadderLoseView.updateShow reads i[2]=rank, i[3]=name ("排名："+i[2], labScoreUp=i[3]).
    if win:
        fight_dict["ext"] = [
            {"key": "1", "value": f"{p_head}_{p_frame}_{p_name}_{new_rank_pre}_{improved}_{improved}"},
            {"key": "2", "value": f"{opp_head}_60100001_{opp_name}_{target_rank}_0_0"},
        ]
    else:
        fight_dict["ext"] = [
            {"key": "1", "value": f"{p_head}_{p_frame}_{new_rank_pre}_{p_name}_0_0"},
            {"key": "2", "value": f"{opp_head}_60100001_{target_rank}_{opp_name}_0_0"},
        ]
    fought = [False]

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        ld = _dict_rw(st, "ladder")
        if ch_type == 4:
            if int(ld.get("buy_used", 0)) >= buy_limit:
                return
            if not player_state.modify_currency(st, int(buy_cost[0]), -int(buy_cost[1])):
                return
            ld["buy_used"] = int(ld.get("buy_used", 0)) + 1
        else:
            cur_times = int(ld.get("times", 5))
            if cur_times <= 0:
                return
            ld["times"] = cur_times - 1
        fought[0] = True

        old_rank = int(ld.get("rank", 100))
        new_rank = min(old_rank, target_rank) if win else old_rank
        ld["rank"] = new_rank
        if win:
            ld["score"] = int(ld.get("score", 1000)) + 20
            _grant_awards(st, win_awards)

        vid = battle_engine.record_battle_video(st, fight_dict)
        _inc_daily_progress(st, "ladder", 1)
        recs = ld.get("records")
        if not isinstance(recs, list):
            recs = []
            ld["records"] = recs
        rec_id = len(recs) + 1
        role = st.get("role", {})
        recs.insert(
            0,
            {
                "recordid": rec_id,
                "video_id": vid,
                "playerid": str(opp.get("playerid", "rob1001")).replace("_", ""),
                "power": opp_power,
                "name": str(opp.get("name", "天梯对手")).replace("_", ""),
                "state": 1 if win else 3,
                "time": int(time.time()),
                "rank": new_rank,
                "round": int(fight_dict.get("round", 5) or 5),
                "head": f"{_robot_head_id(opp)}_{60100001}",
                "my_name": str(role.get("role_name", "本地道君")).replace("_", ""),
                "my_head": str(role.get("head", 60001312)),
                "my_rank": new_rank,
                "win": 1 if win else 0,
            },
        )
        del recs[20:]
        ld["opponents"] = _pick_ladder_opponents(st)

    state = player_state.mutate_player(sess.uid, _mutate)
    if not fought[0]:
        return [("SEND", 33101, proto_schema.encode_by_id(33101, _build_ladder_info(state)))]
    return [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 33101, proto_schema.encode_by_id(33101, _build_ladder_info(state))),
        *_sync_packets(state),
    ]


def _handle_13104_ladder_glory(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player_with_resets(sess.uid)
    ld_ro = _dict_ro(state, "ladder")
    liked = {str(x) for x in (ld_ro.get("liked_ids") or [])} if isinstance(ld_ro.get("liked_ids"), list) else set()
    loves = ld_ro.get("love_counts") if isinstance(ld_ro.get("love_counts"), dict) else {}
    robots = _sorted_robots()
    sa = config_loader.get_table("serviceAthleticsConfig")
    start_id = int((sa.get("robot_id") or [1001])[0])
    infos: list[dict[str, Any]] = []
    for idx in range(3):
        rid = str(start_id + idx)
        rob = config_loader.get_table("robotConfig").get(rid) or (robots[idx][1] if idx < len(robots) else {})
        infos.append(
            _robot_to_sports_player(
                rid,
                rob,
                rank=idx + 1,
                liked_ids=liked,
                love_counts=loves,
            )
        )
    return [("SEND", 33104, proto_schema.encode_by_id(33104, {"infos": infos, "success": 1}))]


def _handle_13105_ladder_report_record(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    raw_recs = _dict_ro(state, "ladder").get("records")
    recs = [r for r in raw_recs if isinstance(r, dict)] if isinstance(raw_recs, list) else []
    infos = [
        {
            "recordid": int(r.get("recordid", idx + 1)),
            "playerid": str(r.get("playerid", "rob_1001")),
            "power": int(r.get("power", 100000)),
            "name": str(r.get("name", "天梯对手")),
            "state": int(r.get("state", 1)),
            "time": int(r.get("time", int(time.time()))),
            "rank": int(r.get("rank", 100)),
            "head": str(r.get("head", "12010105_60100001")),
        }
        for idx, r in enumerate(recs)
    ]
    return [("SEND", 33105, proto_schema.encode_by_id(33105, {"infos": infos, "success": 1}))]


def _handle_13106_ladder_report(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    raw_recs = _dict_ro(state, "ladder").get("records")
    recs = [r for r in raw_recs if isinstance(r, dict)] if isinstance(raw_recs, list) else []
    videos = state.get("battle_videos") or {}
    latest_vid = str(list(videos.keys())[-1]) if videos else ""
    role = state.get("role", {})
    reports: list[dict[str, Any]] = []
    for idx, r in enumerate(recs):
        win = int(r.get("win", 1))
        # Client LadderReportItem binds "video_challge_re" + seg[5]; only 1 (win) and 0 (lose) exist.
        l_res = 1 if win == 1 else 0
        r_res = 0 if win == 1 else 1
        my_id = str(role.get("player_id", "100001")).replace("_", "")
        my_head = str(role.get("head", 60001312))
        my_name = str(r.get("my_name", role.get("role_name", "本地道君"))).replace("_", "")
        my_rank = int(r.get("my_rank", 100))
        e_pid = str(r.get("playerid", "rob1001")).replace("_", "")
        e_name = str(r.get("name", "对手")).replace("_", "")
        e_head = str(r.get("head", "60000016_60100001")).split("_")[0]
        raw_vid = str(r.get("video_id") or "")
        vid = raw_vid if (raw_vid and raw_vid in videos) else (latest_vid or raw_vid or str(r.get("recordid") or idx + 1))
        saved_v = videos.get(vid) if isinstance(videos, dict) else None
        rep_pinfos = list(saved_v.get("player_infos") or []) if isinstance(saved_v, dict) else []
        reports.append(
            {
                "videoid": vid,
                "thumb": 0,
                "playvideo": 0,
                "sharenum": 0,
                "lereports": f"{my_id}_{my_head}_60100001_{my_name}_{my_rank}_{l_res}",
                "round": int(r.get("round", 5) or 5),
                "timer": int(r.get("time", int(time.time()))),
                "challgetype": 1,
                "rireports": f"{e_pid}_{e_head}_60100001_{e_name}_{r.get('rank', 90)}_{r_res}",
                "player_info": rep_pinfos,
                "is_zan": 0,
            }
        )
    return [("SEND", 33106, proto_schema.encode_by_id(33106, {"report": reports, "success": 1}))]


def _handle_13107_ladder_zan(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Ladder_Zan", body)
    target_id = str(req.get("playerid", ""))
    sa = config_loader.get_table("serviceAthleticsConfig")
    worship_limit = max(1, int(sa.get("worship_times", 3) or 3))
    worship_award = sa.get("worship_award") or [[200000017, 50]]
    # Pre-check on read-only view so rejected/duplicate/limit-reached calls perform 0 disk writes
    ro = _load_pvp_readonly_view(sess.uid)
    ro_ld = ro.get("ladder") if isinstance(ro.get("ladder"), dict) else {}
    ro_liked = ro_ld.get("liked_ids") if isinstance(ro_ld.get("liked_ids"), list) else []
    if not target_id or target_id in ro_liked or len(ro_liked) >= worship_limit:
        return [("SEND", 33107, proto_schema.encode_by_id(33107, {"playerid": target_id}))]

    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        ld = st.get("ladder")
        if not isinstance(ld, dict):
            ld = {}
            st["ladder"] = ld
        liked = ld.get("liked_ids")
        if not isinstance(liked, list):
            liked = []
            ld["liked_ids"] = liked
        loves = ld.get("love_counts")
        if not isinstance(loves, dict):
            loves = {}
            ld["love_counts"] = loves
        if target_id and target_id not in liked and len(liked) < worship_limit:
            liked.append(target_id)
            ld["liked_ids"] = liked[-50:]
            loves[target_id] = int(loves.get(target_id, 0) or 0) + 1
            granted.extend(_grant_awards(st, worship_award))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 33107, proto_schema.encode_by_id(33107, {"playerid": target_id})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_13108_ladder_buy(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    sa = config_loader.get_table("serviceAthleticsConfig")
    buy_cost = sa.get("times_buy") or [200000003, 20]
    limits = sa.get("times_limit_vip") or [15]
    success = [0]

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        vip_lv = int(_dict_ro(st, "role").get("vip_level", 3) or 3)
        buy_limit = int(limits[min(vip_lv, len(limits) - 1)])
        ld = _dict_rw(st, "ladder")
        if int(ld.get("buy_used", 0)) >= buy_limit:
            return
        if not player_state.modify_currency(st, int(buy_cost[0]), -int(buy_cost[1])):
            return
        ld["buy_used"] = int(ld.get("buy_used", 0)) + 1
        ld["times"] = int(ld.get("times", 5)) + 1
        success[0] = 1

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 33108, proto_schema.encode_by_id(33108, {"success": success[0]})),
        ("SEND", 33101, proto_schema.encode_by_id(33101, _build_ladder_info(state))),
        *_sync_packets(state),
    ]


# ---------- 126xx 道馆 ----------

def _build_daoguan_info(state: dict[str, Any]) -> dict[str, Any]:
    dg = _dict_ro(state, "daoguan")
    ch_type = str(dg.get("challgetype", "1"))
    raw_pts = dg.get("points")
    cleared = [str(x) for x in (raw_pts if isinstance(raw_pts, list) else [])]
    max_id = max([int(x) for x in cleared if x.isdigit()], default=0)
    return {
        "challgetype": ch_type,
        "points": [{"key": str(p), "value": 1} for p in cleared],
        "maxid": str(max_id),
        "cur_model": 12011105,
        "jf_num": int(dg.get("jf_num", 0)),
        "type_id": ch_type,
        "through_num": len(cleared),
        "jump": int(dg.get("jump", 0)),
    }


def _handle_12601_daoguan_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 32601, proto_schema.encode_by_id(32601, _build_daoguan_info(state)))]


def _daoguan_enemy_squad(ch_type: str, point_id: str, pv: dict[str, Any], opp_power: int = 80000) -> list[int]:
    """Deterministic point-and-difficulty-varied 5-unit DaoGuan guardian squad (consistent across 12606 preview & 12602 fight)."""
    models = pv.get("model") or [12011105, 12020305, 12030205]
    pt_num = int(point_id) if str(point_id).isdigit() else 1
    ch_num = int(ch_type) if str(ch_type).isdigit() else 1
    lead_cid = int(models[(ch_num * 7 + pt_num - 1) % len(models)]) if models else 12011105
    # Derive tier power purely from (ch_num, pt_num) so preview (12606) and fight (12602) match 100%
    tier_power = 40000 + ch_num * 50000 + pt_num * 25000
    return _build_pvp_opponent_squad(
        f"daoguan_{ch_type}_{point_id}",
        lead_cid=lead_cid,
        opp_power=tier_power,
        count=5,
    )


def _handle_12602_daoguan_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_DaoGuan_Challge", body)
    ch_type = str(req.get("challgetype") or "1")
    point_id = str(req.get("pointid") or "1")

    pv = config_loader.get_table("pavilionConfig")
    pt_group = (pv.get("point") or {}).get(ch_type)
    pt_cfg = pt_group.get(point_id) if isinstance(pt_group, dict) else None
    state = player_state.load_player(sess.uid)
    if not isinstance(pt_cfg, dict):
        return [
            ("SEND", 32602, proto_schema.encode_by_id(32602, {"pointid": point_id, "challgetype": ch_type})),
            ("SEND", 32601, proto_schema.encode_by_id(32601, _build_daoguan_info(state))),
        ]
    fights = pt_cfg.get("fight") or [FIGHT_TYPE_DAOGUAN * 1_000_000 + 1]
    battle_id = int(fights[0])
    dg_pre = _dict_ro(state, "daoguan")
    raw_pts_pre = dg_pre.get("points")
    cleared_pre = [str(x) for x in (raw_pts_pre if isinstance(raw_pts_pre, list) else [])]
    is_first = point_id not in cleared_pre
    raw_awards = (pt_cfg.get("award") or [[200000002, 30000], [200000012, 50]]) if is_first else []

    pt_num = int(point_id) if point_id.isdigit() else 1
    raw_otherpet = dg_pre.get("otherpet")
    hired_cnt = len(raw_otherpet) if isinstance(raw_otherpet, list) else 0
    support_factor = max(0.75, 1.0 - 0.08 * min(3, hired_cnt))
    dg_scale = min(2.2, 0.45 + pt_num * 0.05) * support_factor
    enemy_cids = _daoguan_enemy_squad(ch_type, point_id, pv, opp_power=max(30000, int(_role_combat(state) * dg_scale)))
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=enemy_cids,
        fight_type=FIGHT_TYPE_DAOGUAN,
        battle_id=battle_id,
        rname=f"道馆第{point_id}关",
        awards=raw_awards,
        enemy_scale=dg_scale,
    )

    granted: list[tuple[int, int]] = []
    won = int(fight_dict.get("result", 0)) == 1

    def _mutate(st: dict[str, Any]) -> None:
        dg = _dict_rw(st, "daoguan")
        dg["challgetype"] = ch_type
        battle_engine.record_battle_video(st, fight_dict)
        if not won:
            return
        raw_pts = dg.get("points")
        pts = [str(x) for x in (raw_pts if isinstance(raw_pts, list) else [])]
        if point_id not in pts:
            pts.append(point_id)
            dg["points"] = pts
            dg["jf_num"] = int(dg.get("jf_num", 0)) + 10
            if raw_awards:
                granted.extend(_grant_awards(st, raw_awards))

    state = player_state.mutate_player(sess.uid, _mutate)

    pkts: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 32602, proto_schema.encode_by_id(32602, {"pointid": point_id, "challgetype": ch_type})),
        ("SEND", 32601, proto_schema.encode_by_id(32601, _build_daoguan_info(state))),
    ]
    if granted:
        pkts.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        pkts.extend(_sync_packets(state))
    return pkts


def _handle_12605_daoguan_xuan(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_DaoGuan_Xuan", body)
    ch_type = str(req.get("challgetype") or "1")

    def _mutate(st: dict[str, Any]) -> None:
        _dict_rw(st, "daoguan")["challgetype"] = ch_type

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 32605, proto_schema.encode_by_id(32605, {"challgetype": ch_type})),
        ("SEND", 32601, proto_schema.encode_by_id(32601, _build_daoguan_info(state))),
    ]


def _handle_12606_daoguan_jinji(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_DaoGuan_JinJI", body)
    point_id = str(req.get("pointid") or "1")
    state = player_state.load_player(sess.uid)
    dg = state.get("daoguan") if isinstance(state.get("daoguan"), dict) else {}
    ch_type = str(dg.get("challgetype", "1") or "1")
    pt_num = int(point_id) if point_id.isdigit() else 1
    robots = _sorted_robots()
    rid, rob = robots[(pt_num - 1) % len(robots)] if robots else ("1", {})
    opp_power = int(rob.get("capability", 50000) or 50000)
    pv = config_loader.get_table("pavilionConfig") or {}
    squad = _daoguan_enemy_squad(ch_type, point_id, pv, opp_power=opp_power)
    return [
        (
            "SEND",
            32606,
            proto_schema.encode_by_id(
                32606,
                {
                    "pointid": point_id,
                    "playerid": f"rob_{rid}",
                    "cid": str(rob.get("icon", squad[0])),
                    "name": str(rob.get("name", f"道馆守卫{pt_num}")),
                    "power": opp_power,
                    "emyteams": [str(c) for c in squad],
                    "myteams": _dict_ro(_dict_ro(state, "teams"), "1").get("form_list") if isinstance(_dict_ro(_dict_ro(state, "teams"), "1").get("form_list"), list) else [],
                },
            ),
        )
    ]


def _handle_12609_daoguan_jump(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_DaoGuan_Jump", body)
    jump = int(req.get("jump", 0))

    def _mutate(st: dict[str, Any]) -> None:
        _dict_rw(st, "daoguan")["jump"] = jump

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 32609, proto_schema.encode_by_id(32609, {"jump": jump}))]


# ---------- 104xx 多队伍与跨服编队 ----------

def _apply_team_update(
    st: dict[str, Any],
    team_id: int,
    form_info: dict[str, Any],
) -> None:
    norm_list = player_state._normalize_form_list(form_info.get("form_list", []))
    tid_str = str(int(team_id))
    teams = st.setdefault("teams", {})
    teams[tid_str] = {
        "team_id": int(team_id),
        "form_id": int(form_info.get("form_id", 1)),
        "form_list": norm_list,
        "combat": 0,
        "jialiid": int(form_info.get("jialiid", 0)),
    }
    if int(team_id) == 1:
        in_uids = {e["value"] for e in norm_list}
        for p in st.get("partners", []):
            p["is_team"] = 1 if p.get("uid") in in_uids else 0
    teams[tid_str]["combat"] = player_state._compute_team_combat(st, int(team_id))


def _handle_10403_team_recommend(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_Rcommend", body) if body else {"type": 1}
    req_type = int(req.get("type", 1))
    state = player_state.load_player(sess.uid)
    partners = sorted(state.get("partners", []), key=lambda p: -int(p.get("power", 0)))
    team_list = [{"key": str(p.get("cid", 0)), "value": idx + 1} for idx, p in enumerate(partners[:5])]
    return [("SEND", 30403, proto_schema.encode_by_id(30403, {"type": req_type, "team_list": team_list}))]


def _handle_10404_team_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_Award", body) if body else {}
    req_type = int(req.get("type", 0) or 0)
    req_idx = int(req.get("index", 0) or 0)
    req_cid = str(req.get("cid", "") or "").strip()
    key = f"{req_type}_{req_idx}_{req_cid}"
    partner_cfg = config_loader.get_table("partnerConfig") or {}
    granted: list[tuple[int, int]] = []
    valid_req = (1 <= req_type <= 10) and (1 <= req_idx <= 10) and (not req_cid or req_cid in partner_cfg)

    def _mutate(st: dict[str, Any]) -> None:
        if not valid_req:
            return
        teams = st.setdefault("teams", {})
        claimed = teams.setdefault("awards_claimed", [])
        if key not in claimed:
            claimed.append(key)
            granted.extend(_grant_awards(st, [[200000003, 50], [200000002, 5000]]))

    state = player_state.mutate_player(sess.uid, _mutate)
    is_claimed = valid_req and key in ((state.get("teams") or {}).get("awards_claimed") or [])
    pkts: list[tuple[str, int, bytes]] = []
    if granted:
        pkts.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    pkts.append(
        (
            "SEND",
            30404,
            proto_schema.encode_by_id(
                30404,
                {
                    "type": req_type,
                    "index": req_idx,
                    "cid": req_cid,
                    "state": 1 if is_claimed else 0,
                },
            ),
        )
    )
    return pkts


def _handle_10405_multi_team_change(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Multi_Team_Change", body)
    forms = req.get("form_list") or []
    id_list = req.get("id_list") or []

    def _mutate(st: dict[str, Any]) -> None:
        for idx, form_info in enumerate(forms):
            tid = int(id_list[idx]) if idx < len(id_list) else (idx + 1)
            _apply_team_update(st, tid, form_info)

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    for idx in range(len(forms)):
        tid = int(id_list[idx]) if idx < len(id_list) else (idx + 1)
        packets.append(("SEND", 30402, proto_schema.encode_by_id(30402, {"team": tid})))
        packets.append(("PUSH", 50005, handlers.encode_team_packet(state, team_id=tid)))
    if not packets:
        packets.append(("SEND", 30402, proto_schema.encode_by_id(30402, {"team": 1})))
        packets.append(("PUSH", 50005, handlers.encode_team_packet(state, team_id=1)))
    packets.extend(_sync_packets(state))
    return packets


def _handle_10406_team_kufu_change(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_Kufu_Change", body)
    tid = int(req.get("team", 1))
    form_info = req.get("form_list") or {}
    state = player_state.mutate_player(sess.uid, lambda st: _apply_team_update(st, tid, form_info))
    return [
        ("SEND", 30402, proto_schema.encode_by_id(30402, {"team": tid})),
        ("PUSH", 50005, handlers.encode_team_packet(state, team_id=tid)),
        *_sync_packets(state),
    ]


# ---------- 122xx 巅峰祈愿/头目置换 ----------

def _handle_12201_dianfeng_buy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Dianfeng_Back", body) if body else {"dianid": "camp_1", "type_num": 1}
    dianid = str(req.get("dianid", "camp_1"))
    type_num = int(req.get("type_num", 1))
    prophet = (config_loader.get_table("prophetConfig").get("101") or {})
    recruit_map = prophet.get("recruit") or {}
    pool_cfg = recruit_map.get(dianid) or recruit_map.get("camp_1") or {}
    props = pool_cfg.get("props") or [12011405, 12011205, 12010105]
    award_nums = pool_cfg.get("award_num") or [1] * len(props)
    probs = pool_cfg.get("prob") or [1] * len(props)

    draws = 10 if type_num == 10 else 1
    cost_key = "recruit_cost_10" if draws == 10 else "recruit_cost"
    cost_pair = prophet.get(cost_key) or [203000007, draws]
    bonus_key = "recruit_award_10" if draws == 10 else "recruit_award"
    bonus_awards = prophet.get(bonus_key) or [[203000008, 30 * draws]]

    result_list: list[str] = []
    partner_cfg = config_loader.get_table("partnerConfig")
    suc_holder = [0]

    def _mutate(st: dict[str, Any]) -> None:
        df = _dict_rw(st, "dianfeng", {"xlpoint": 0, "pending_uid": ""})
        if type_num == 3:
            conv = prophet.get("conversion_5") or [203000008, 100]
            if not player_state.consume_item(st, cid=int(conv[0]), count=int(conv[1])):
                if int(df.get("xlpoint", 0)) < int(conv[1]):
                    return
                df["xlpoint"] = int(df.get("xlpoint", 0)) - int(conv[1])
            pool_5 = [c for c in props if str(c) in partner_cfg and int(partner_cfg[str(c)].get("quality", 5)) >= 5]
            picked = int(random.choice(pool_5 or [12011405]))
            player_state.add_partner(st, picked, level=1, star=5)
            result_list.append(f"{picked}#1")
            suc_holder[0] = 1
            return

        if not player_state.consume_item(st, cid=int(cost_pair[0]), count=int(cost_pair[1])):
            if not player_state.modify_currency(st, 200000003, -(100 * draws)):
                return

        w = probs if len(probs) == len(props) else None
        indices = random.choices(range(len(props)), weights=w, k=draws)
        for idx in indices:
            cid = int(props[idx])
            cnt = int(award_nums[idx]) if idx < len(award_nums) else 1
            if str(cid) in partner_cfg:
                st_lv = max(4, min(5, int(partner_cfg[str(cid)].get("quality", 4))))
                player_state.add_partner(st, cid, level=1, star=st_lv)
            else:
                player_state._add_award_to_state(st, cid, cnt)
            result_list.append(f"{cid}#{cnt}")

        _grant_awards(st, bonus_awards)
        df["xlpoint"] = int(df.get("xlpoint", 0)) + 30 * draws
        player_state.sync_partner_haveall(st)
        player_state.recompute_all_powers(st, include_talents_poten=True)
        suc_holder[0] = 1

    state = player_state.mutate_player(sess.uid, _mutate)
    xlpoint = int(_dict_ro(state, "dianfeng").get("xlpoint", 0) or 0)
    return [
        (
            "SEND",
            32201,
            proto_schema.encode_by_id(
                32201,
                {"suc": suc_holder[0], "result_list": result_list, "dianid": dianid, "xlpoint": xlpoint},
            ),
        ),
        ("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": state.get("partners", [])})),
        *_sync_packets(state),
    ]


def _is_prophet_partner_protected(state: dict[str, Any], partner: dict[str, Any] | None) -> bool:
    """Return True if partner is locked, deployed in any formation/team, or assigned as assist."""
    if partner is None:
        return True
    p_uid = str(partner.get("uid", "") or "")
    if (
        int(partner.get("is_lock", 0) or 0) != 0
        or int(partner.get("lock", 0) or 0) != 0
        or int(partner.get("is_team", 0) or 0) != 0
    ):
        return True
    for team in (state.get("teams") or {}).values():
        if not isinstance(team, dict):
            continue
        for entry in team.get("form_list") or []:
            uid_val = (
                str(entry.get("value", "") or "")
                if isinstance(entry, dict)
                else (str(entry[1]) if isinstance(entry, (list, tuple)) and len(entry) > 1 else "")
            )
            if uid_val and uid_val == p_uid:
                return True
    for other in state.get("partners") or []:
        if int(other.get("assist_state", 0) or 0) == 1 and str(other.get("assist_id", "") or "") == p_uid:
            return True
    return False


def _handle_12202_dianfeng_zhuang(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Dianfeng_Zhuang", body)
    p_uid = str(req.get("uid", ""))
    partner_cfg = config_loader.get_table("partnerConfig") or {}
    prophet = (config_loader.get_table("prophetConfig") or {}).get("101") or {}
    res_holder: dict[str, Any] = {"suc": 0, "cid": 0}

    def _mutate(st: dict[str, Any]) -> None:
        partner = next((p for p in st.get("partners", []) if str(p.get("uid")) == p_uid), None)
        if _is_prophet_partner_protected(st, partner):
            return
        cur_cid = int(partner["cid"])
        cur_row = partner_cfg.get(str(cur_cid)) or {}
        cur_camp = int(cur_row.get("camp", 1) or 1)
        cur_qual = int(cur_row.get("quality", 5) or 5)
        conv_key = "conversion_5" if cur_qual >= 5 else "conversion_4"
        conv_cost = prophet.get(conv_key) or ([203000008, 100] if cur_qual >= 5 else [203000008, 20])
        cost_cid, cost_qty = int(conv_cost[0]), max(1, int(conv_cost[1]))
        df = _dict_rw(st, "dianfeng", {"xlpoint": 0, "pending_uid": ""})
        if not player_state.consume_item(st, cid=cost_cid, count=cost_qty):
            if int(df.get("xlpoint", 0) or 0) < cost_qty:
                return
            df["xlpoint"] = int(df.get("xlpoint", 0) or 0) - cost_qty

        candidates = [
            int(k)
            for k, v in partner_cfg.items()
            if str(k).isdigit()
            and isinstance(v, dict)
            and int(v.get("camp", 0) or 0) == cur_camp
            and int(v.get("quality", 0) or 0) == cur_qual
            and int(k) != cur_cid
            and not str(k).startswith("120000")
            and not str(k).startswith("120900")
            and isinstance(v.get("skill_group"), dict)
            and bool(v.get("skill_group"))
        ]
        new_cid = random.choice(candidates) if candidates else cur_cid
        df["pending_uid"] = p_uid
        df["pending_cid"] = new_cid
        res_holder["suc"] = 1
        res_holder["cid"] = new_cid

    state = player_state.mutate_player(sess.uid, _mutate)
    pkts: list[tuple[str, int, bytes]] = [
        ("SEND", 32202, proto_schema.encode_by_id(32202, {"suc": res_holder["suc"], "lastuid": p_uid, "cid": str(res_holder["cid"])}))
    ]
    if res_holder["suc"]:
        pkts.extend(_sync_packets(state))
    return pkts


def _handle_12203_toumu_baocun(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Toumu_Baocun", body)
    p_uid = str(req.get("lastuid", ""))
    suc_holder = [0]

    def _mutate(st: dict[str, Any]) -> None:
        df = _dict_rw(st, "dianfeng")
        new_cid = int(df.get("pending_cid", 0) or 0)
        pending_uid = str(df.get("pending_uid", "") or "")
        target_uid = p_uid or pending_uid
        if new_cid <= 0 or not target_uid or (pending_uid and target_uid != pending_uid):
            return
        for p in st.get("partners", []):
            if str(p.get("uid")) == target_uid:
                if _is_prophet_partner_protected(st, p):
                    return
                p["cid"] = new_cid
                spec = config_loader.get_partner_combat_spec(new_cid, level=int(p.get("level", 1)), star=int(p.get("star", 0)))
                p["carry"] = spec["carry"]
                p["power"] = int(spec["power"])
                skins_map = st.get("partner_skins")
                if isinstance(skins_map, dict):
                    skins_map.pop(target_uid, None)
                player_state.sync_partner_haveall(st)
                player_state.recompute_all_powers(st, include_talents_poten=True)
                df["pending_cid"] = 0
                df["pending_uid"] = ""
                suc_holder[0] = 1
                break

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 32203, proto_schema.encode_by_id(32203, {"suc": suc_holder[0]})),
        ("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": state.get("partners", [])})),
        *_sync_packets(state),
    ]


# ---------- 150xx 问天系统 ----------

def _wending_player_str(pid: str, name: str, head: str, lv: int, score: int) -> str:
    clean_pid = str(pid or "").replace("_", "")
    clean_name = str(name or "").replace("_", "")
    clean_head = str(head or "60001312").replace("_", "")
    return f"{clean_pid}_1_0_0_{clean_name}_1_{clean_head}_60100001_{int(lv)}_{int(score)}"


def _normalize_wending_player_str(raw: str) -> str:
    """Fix legacy 11-segment 'rob_<rid>_...' player strings to strict 10 segments 'rob<rid>_...'."""
    s = str(raw or "")
    parts = s.split("_")
    if len(parts) == 11 and parts[0] == "rob" and parts[1].isdigit():
        return "_".join([f"rob{parts[1]}", *parts[2:]])
    return s


def _build_wending_matches(state: dict[str, Any]) -> list[dict[str, Any]]:
    wd = _dict_rw(state, "wending")
    raw_matches = wd.get("matches")
    matches = [m for m in raw_matches if isinstance(m, dict)] if isinstance(raw_matches, list) else []
    if matches:
        for m in matches:
            if "left_player" in m:
                m["left_player"] = _normalize_wending_player_str(str(m.get("left_player", "")))
            if "right_player" in m:
                m["right_player"] = _normalize_wending_player_str(str(m.get("right_player", "")))
        return matches
    role = _dict_ro(state, "role")
    my_str = _wending_player_str(
        str(role.get("player_id", "100001")),
        str(role.get("role_name", "本地道君")),
        str(role.get("head", 60001312)),
        int(role.get("level", 60)),
        int(wd.get("score", 1000)),
    )
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    for idx in range(1, 4):
        rid, rob = robots[(idx * 7) % len(robots)]
        r_str = _wending_player_str(
            f"rob{rid}",
            str(rob.get("name", f"位面修士{idx}")),
            _robot_head_id(rob),
            int(rob.get("lv", 60)),
            int(rob.get("integral", 1000)),
        )
        matches.append(
            {
                "group": 1,
                "play_num": idx,
                "result": 1,
                "video": str(idx),
                "left_player": my_str,
                "right_player": r_str,
                "play_id": str(idx),
            }
        )
    wd["matches"] = matches
    return matches


def _handle_15000_wending_open(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    _load_pvp_readonly_view(sess.uid)
    now = int(time.time())
    return [
        (
            "SEND",
            35000,
            proto_schema.encode_by_id(
                35000,
                {
                    "state": 1,
                    "season": 1,
                    "group": 1,
                    "timer": 86400,
                    "season_date": f"{now - 86400}-{now + 6 * 86400}",
                    "is_sign": 1,
                    "group_small": 1,
                    "attend": 1,
                },
            ),
        )
    ]


def _handle_15001_wending_fight_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    view = _load_pvp_readonly_view(sess.uid)
    matches = _build_wending_matches(view)
    wins = sum(1 for m in matches if int(m.get("result", 1)) == 1)
    return [
        (
            "SEND",
            35001,
            proto_schema.encode_by_id(35001, {"win": wins, "lose": max(0, len(matches) - wins), "match": matches}),
        )
    ]


def _handle_15002_wending_weimian_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Wending_Weimian_Info", body) if body else {"group": 1}
    group = int(req.get("group", 1))
    state = player_state.load_player(sess.uid)
    role = _dict_ro(state, "role")
    wd = _dict_ro(state, "wending")
    my_pid = str(role.get("player_id", "100001")).replace("_", "")
    my_name = str(role.get("role_name", "本地道君")).replace("_", "")
    infos = [
        {
            "key": "1",
            "value": f"{my_pid}_1_{my_name}_{wd.get('score', 1000)}_{_role_combat(state)}",
        }
    ]
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    for idx in range(1, 6):
        rid, rob = robots[idx % len(robots)]
        rob_name = str(rob.get("name", f"强者{idx}")).replace("_", "")
        infos.append(
            {
                "key": str(idx + 1),
                "value": f"rob{rid}_1_{rob_name}_{max(800, 1100 - idx * 40)}_{rob.get('capability', 150000)}",
            }
        )
    return [("SEND", 35002, proto_schema.encode_by_id(35002, {"group": group, "infos": infos}))]


def _resolve_rank_tier_awards(
    cfg_name: str,
    tier_idx: int = 1,
    *,
    scale: float = 1.0,
    fallback: list[list[int]] | None = None,
) -> list[list[int]]:
    """Derive scaled tiered awards from ``cfg_name`` (worldmatchesConfig / serviceBoxMatchConfig / serviceteampvpConfig)."""
    cfg = config_loader.get_table(cfg_name) or {}
    rank_map = cfg.get("awards_rank") or cfg.get("award_rank") or {}
    if isinstance(rank_map, dict) and rank_map:
        keys = list(rank_map.keys())
        chosen_key = keys[min(len(keys) - 1, max(0, int(tier_idx) - 1))]
        raw = rank_map.get(chosen_key) or []
        out: list[list[int]] = []
        for pair in raw:
            if isinstance(pair, (list, tuple)) and len(pair) >= 2 and int(pair[0]) > 0 and int(pair[1]) > 0:
                out.append([int(pair[0]), max(1, int(round(int(pair[1]) * scale)))])
        if out:
            return out
    return list(fallback or [[200000002, 30000], [200000003, 50]])


def _handle_15003_wending_task(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Wending_Task", body) if body else {"msg": 1}
    task_id = int(req.get("task_id", 0) or 0)
    granted: list[tuple[int, int]] = []
    valid_tid = task_id in (1, 2, 3)

    ro = _load_pvp_readonly_view(sess.uid)
    ro_wd = ro.get("wending") if isinstance(ro.get("wending"), dict) else {}
    ro_claimed = {str(x) for x in (ro_wd.get("tasks_claimed") or [])} if isinstance(ro_wd.get("tasks_claimed"), list) else set()
    if (not valid_tid) or (str(task_id) in ro_claimed):
        task_parts_ro = [f"{tid}#{'2' if str(tid) in ro_claimed else '1'}#1" for tid in (1, 2, 3)]
        suc_ro = 1 if task_id == 0 else 0
        return [("SEND", 35003, proto_schema.encode_by_id(35003, {"task_list": "_".join(task_parts_ro), "success": suc_ro}))]

    def _mutate(st: dict[str, Any]) -> None:
        wd = st.get("wending")
        if not isinstance(wd, dict):
            wd = {}
            st["wending"] = wd
        raw_cl = wd.get("tasks_claimed")
        claimed = [str(x) for x in (raw_cl if isinstance(raw_cl, list) else [])]
        if valid_tid and str(task_id) not in claimed:
            claimed.append(str(task_id))
            wd["tasks_claimed"] = claimed[-20:]
            tier_aw = _resolve_rank_tier_awards(
                "worldmatchesConfig",
                max(1, 4 - task_id),
                scale=0.08 * task_id,
                fallback=[[200000013, 250 * task_id], [200000002, 30000 * task_id]],
            )
            granted.extend(_grant_awards(st, tier_aw + [[200000003, 50 + 20 * task_id]]))

    state = player_state.mutate_player(sess.uid, _mutate)
    claimed_set = {str(x) for x in ((state.get("wending") or {}).get("tasks_claimed") or [])}
    task_parts = [f"{tid}#{'2' if str(tid) in claimed_set else '1'}#1" for tid in (1, 2, 3)]
    suc = 1 if (task_id == 0 or granted) else 0
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 35003, proto_schema.encode_by_id(35003, {"task_list": "_".join(task_parts), "success": suc})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _wending_world_sports_info(pid: str, name: str, head: str, lv: int, power: int, form_cids: list[int]) -> dict[str, Any]:
    return {
        "formid": 1,
        "playerid": pid,
        "cid": head,
        "name": name,
        "level": lv,
        "suc": 1,
        "form_power": power,
        "form_list": [str(c) for c in form_cids[:5]],
        "new_world_str": "",
        "module_id": "1",
    }


def _handle_15004_wending_fight_detail(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Wending_Fight_Detail", body) if body else {"play_id": "1", "type": 1}
    play_id_str = str(req.get("play_id", "1"))
    play_id_int = int(play_id_str) if play_id_str.isdigit() else 1
    req_type = int(req.get("type", 1))
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    my_cids = [int(p.get("cid", 12010212)) for p in state.get("partners", [])[:5]]
    left = _wending_world_sports_info(
        str(role.get("player_id", "100001")),
        str(role.get("role_name", "本地道君")),
        str(role.get("head", 60001312)),
        int(role.get("level", 60)),
        _role_combat(state),
        my_cids,
    )
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    rid, rob = robots[play_id_int % len(robots)]
    opp_power = int(rob.get("capability", 150000))
    opp_cids = _build_pvp_opponent_squad(f"wending_{play_id_int}_{rid}", opp_power=opp_power, count=5)
    right = _wending_world_sports_info(
        f"rob{rid}",
        str(rob.get("name", "位面对手")),
        _robot_head_id(rob),
        int(rob.get("lv", 60)),
        opp_power,
        opp_cids,
    )
    return [
        (
            "SEND",
            35004,
            proto_schema.encode_by_id(
                35004,
                {"play_id": play_id_int, "left_msg": [left], "right_msg": [right], "type": req_type},
            ),
        )
    ]


def _handle_15005_wending_report(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Wending_Report", body) if body else {"play_id": 1}
    play_id_int = int(req.get("play_id", 1))
    state = player_state.load_player(sess.uid)
    role = _dict_ro(state, "role")
    combat = _role_combat(state)
    raw_partners = state.get("partners") if isinstance(state.get("partners"), list) else []
    my_cids = [int(p.get("cid", 12010212)) for p in raw_partners[:5] if isinstance(p, dict)]
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    rid, rob = robots[play_id_int % len(robots)]
    opp_power = int(rob.get("capability", 150000))
    opp_cids = _build_pvp_opponent_squad(f"wending_{play_id_int}_{rid}", opp_power=opp_power, count=5)

    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=opp_cids,
        fight_type=FIGHT_TYPE_WENDING,
        battle_id=FIGHT_TYPE_WENDING * 1_000_000 + play_id_int,
        rname=str(rob.get("name", "问天对手")),
        enemy_target_power=opp_power,
    )

    def _mutate(st: dict[str, Any]) -> None:
        vid = battle_engine.record_battle_video(st, fight_dict)
        wd = _dict_rw(st, "wending")
        wd["score"] = int(wd.get("score", 1000) or 1000) + (25 if int(fight_dict.get("result", 0)) == 1 else -10)
        recs = wd.get("records")
        if not isinstance(recs, list):
            recs = []
            wd["records"] = recs
        recs.insert(0, {"play_id": play_id_int, "video_id": vid, "result": fight_dict["result"]})
        del recs[20:]

    state = player_state.mutate_player(sess.uid, _mutate)
    wd_now = _dict_ro(state, "wending")
    raw_recs = wd_now.get("records")
    first_rec = raw_recs[0] if isinstance(raw_recs, list) and raw_recs and isinstance(raw_recs[0], dict) else {}
    vid = str(first_rec.get("video_id", "1"))
    my_score = max(100, int(wd_now.get("score", 1000) or 1000))
    opp_score = max(100, int(rob.get("capability", 150000)) // 150)
    left_team = _wending_world_sports_info(
        str(role.get("player_id", "100001")),
        str(role.get("role_name", "本地道君")),
        str(role.get("head", 60001312)),
        int(role.get("level", 60)),
        combat,
        my_cids,
    )
    right_team = _wending_world_sports_info(
        f"rob{rid}",
        str(rob.get("name", "问天对手")),
        _robot_head_id(rob),
        int(rob.get("lv", 60)),
        opp_power,
        opp_cids,
    )
    return [
        (
            "SEND",
            35005,
            proto_schema.encode_by_id(
                35005,
                {
                    "play_id": play_id_int,
                    "left_msg": _wending_player_str(str(role.get("player_id", "100001")), str(role.get("role_name", "本地道君")), str(role.get("head", 60001312)), int(role.get("level", 60)), my_score),
                    "right_msg": _wending_player_str(f"rob{rid}", str(rob.get("name", "问天对手")), _robot_head_id(rob), int(rob.get("lv", 60)), opp_score),
                    "score": f"{my_score}_{opp_score}",
                    "left_team": [left_team],
                    "right_team": [right_team],
                    "hurt_list": vid,
                },
            ),
        )
    ]


def _handle_15006_wending_hurt(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Wending_Hurt", body) if body else {"hurt_id": "1"}
    hurt_id = str(req.get("hurt_id", "1"))
    state = player_state.load_player(sess.uid)
    videos = state.get("battle_videos") or {}
    fight_dict = videos.get(hurt_id)
    if not fight_dict:
        opp_cids = _build_pvp_opponent_squad(f"wending_hurt_{hurt_id}", opp_power=_role_combat(state), count=5)
        det_seed = sum(ord(ch) * (i + 1) for i, ch in enumerate(hurt_id)) + FIGHT_TYPE_WENDING * 131
        fight_dict = battle_engine.solve_generic_battle(
            state,
            enemy_cids=opp_cids,
            fight_type=FIGHT_TYPE_WENDING,
            battle_id=FIGHT_TYPE_WENDING * 1_000_000 + (int(hurt_id) % 10000 if hurt_id.isdigit() else 1),
            rname="问天对决",
            enemy_scale=0.8,
            seed=det_seed,
        )
    return [
        (
            "SEND",
            35006,
            proto_schema.encode_by_id(
                35006,
                {
                    "hurt_id": hurt_id,
                    "hurt": fight_dict.get("hurt_value", []),
                    "player_infos": fight_dict.get("player_infos", []),
                    "name_l": str(fight_dict.get("lname", "本地道君")),
                    "name_r": str(fight_dict.get("rname", "问天对手")),
                    "result": int(fight_dict.get("result", 1)),
                },
            ),
        )
    ]


# ---------- 179xx 斗兽场 (避让 world_init_handlers 的 17903/17915) ----------

def _bullring_partner_items(state: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for p in (p for p in _list_ro(state, "partners") if isinstance(p, dict)):
        attrs = _dict_ro(p, "attrs")
        if attrs:
            infos = [{"key": int(k), "value": int(v)} for k, v in attrs.items() if str(k).isdigit()]
        else:
            infos = [{"key": 1001, "value": int(p.get("power", 50000))}]
        items.append(
            {
                "cid": str(p.get("cid", 12010212)),
                "level": int(p.get("level", 65)),
                "combat": int(p.get("power", 50000)),
                "star": int(p.get("star", 6)),
                "infos": infos,
                "used": 1 if int(p.get("is_team", 0)) else 0,
                "link_id": str(p.get("link_id", "")),
                "jj_level": int(p.get("break_lv", 0)),
                "jinh_level": int(p.get("evolve_lv", 0)),
                "awaken": "",
                "astrology": "",
            }
        )
    return items


def _handle_17901_bullring_partner(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Bullring_Partner", body) if body else {"type": 1}
    state = player_state.load_player(sess.uid)
    return [
        (
            "SEND",
            37901,
            proto_schema.encode_by_id(
                37901,
                {"vo_list": _bullring_partner_items(state), "type": int(req.get("type", 1)), "dlc": "0"},
            ),
        )
    ]


def _handle_17902_bullring_shenqi(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    sq = _dict_ro(state, "shenqi")
    unlocked = [int(x) for x in _list_ro(sq, "unlocked") if str(x).isdigit()] or [1]
    levels = _dict_ro(sq, "levels")
    sq_list = [
        {
            "id": int(sid),
            "star": 1,
            "is_team": "1" if int(sid) == int(sq.get("active_id", 1)) else "0",
            "is_lock": 0,
            "level": int(levels.get(str(sid), 1)),
            "forgeLevel": 0,
            "tf_level": 1,
            "score": 100,
            "tf_exp": 0,
        }
        for sid in unlocked
    ]
    return [("SEND", 37902, proto_schema.encode_by_id(37902, {"success": 1, "sq_list": sq_list}))]


def _bullring_claimed_tier(br: dict[str, Any]) -> int:
    if "claimed_tier" in br:
        return max(0, int(br.get("claimed_tier", 0) or 0))
    raw = str(br.get("is_get", "") or "")
    if raw == "1":
        return 1
    if "_" in raw:
        parts = raw.split("_", 1)
        if parts[0].isdigit():
            t = int(parts[0])
            if parts[1] == "2":
                return 50
            return max(0, t - 1)
    return 0


def _bullring_is_get(br: dict[str, Any]) -> str:
    claimed = _bullring_claimed_tier(br)
    star = max(0, int(br.get("star", 0) or 0))
    if claimed >= 50:
        return "50_2"
    if not star:
        return "1_0"
    target_tier = claimed + 1
    state_flag = "1" if star > claimed else "0"
    return f"{target_tier}_{state_flag}"


def _build_bullring_info_payload(br: dict[str, Any], *, default_status: int = 1, include_jump: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "is_get": _bullring_is_get(br),
        "score": int(br.get("score", 1000)),
        "star": max(1, int(br.get("star", 1) or 1)),
        "buy_num": int(br.get("buy_num", 0)),
        "change_num": int(br.get("times", br.get("change_num", 5))),
        "season": int(br.get("season", 1)),
        "timer": int(br.get("timer", 86400)) or 86400,
        "status": int(br.get("status", default_status)),
        "rank": str(br.get("rank", 50)),
    }
    if include_jump:
        out["is_jump"] = 1
    return out


def _handle_17904_bullring_fight(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    br = _dict_ro(state, "bullring")
    if int(br.get("times", 5)) <= 0:
        return [("PUSH", 37903, proto_schema.encode_by_id(37903, _build_bullring_info_payload(br)))]
    robots = _sorted_robots(fight_prefix="404") or _sorted_robots()
    rid, rob = random.choice(robots[:30]) if robots else ("1", {"name": "斗兽强者", "capability": 80000, "lv": 55, "icon": 12010105})
    opp_power = max(1, int(rob.get("capability", 80000)))
    opp_cid = int(rob.get("icon", 12010105))
    br_rank = max(1, int(br.get("rank", 50) or 50))
    br_tier = 1 if br_rank <= 3 else (2 if br_rank <= 10 else (3 if br_rank <= 30 else 4))
    bm_tier_aw = _resolve_rank_tier_awards(
        "serviceBoxMatchConfig",
        br_tier,
        scale=0.03,
        fallback=[[200000022, 120], [200000002, 25000], [201000104, 3]],
    )
    win_awards = [(int(p[0]), max(1, int(p[1]))) for p in bm_tier_aw if isinstance(p, (list, tuple)) and len(p) >= 2]

    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pvp_opponent_squad(f"bullring_{rid}_{br.get('rank', 50)}", lead_cid=opp_cid, opp_power=opp_power, count=5),
        fight_type=FIGHT_TYPE_BULLRING,
        battle_id=FIGHT_TYPE_BULLRING * 1_000_000 + max(1, int(br.get("rank", 50))),
        rname=str(rob.get("name", "斗兽强者")),
        awards=win_awards,
        enemy_level=int(rob.get("lv", 55)),
        enemy_star=_pvp_star_for_power(opp_power),
        enemy_target_power=opp_power,
    )
    win = int(fight_dict.get("result", 0)) == 1
    role_pre = _dict_ro(state, "role")
    p_head = str(role_pre.get("head", 60001312) or 60001312)
    p_frame = str(role_pre.get("head_frame", 60100001) or 60100001)
    p_name = str(role_pre.get("role_name", "本地道君") or "本地道君").replace("_", "")
    opp_head = _robot_head_id(rob)
    opp_name = str(rob.get("name", "斗兽强者") or "斗兽强者").replace("_", "")
    delta = 20 if win else -10
    old_score = int(br.get("score", 1000) or 1000)
    new_score = max(0, old_score + delta)
    star_key = max(0, min(50, new_score // 100))
    opp_new_score = max(0, 1000 - delta)
    opp_star_key = max(0, min(50, opp_new_score // 100))
    # FightBullringView.updateShow reads extAwards[batch][0..1] as 7-field underscore strings:
    # [head, head_frame, name, is_up("1"|"0"), abs_delta, new_score, star_key(0..50)].
    fight_dict["ext"] = [
        {"key": "1", "value": f"{p_head}_{p_frame}_{p_name}_{1 if win else 0}_{abs(delta)}_{new_score}_{star_key}"},
        {"key": "2", "value": f"{opp_head}_60100001_{opp_name}_{0 if win else 1}_{abs(delta)}_{opp_new_score}_{opp_star_key}"},
    ]
    fought = [False]

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        b = _dict_rw(st, "bullring")
        cur_t = int(b.get("times", 5))
        if cur_t <= 0:
            return
        fought[0] = True
        b["times"] = cur_t - 1
        if win:
            b["score"] = int(b.get("score", 1000)) + 20
            b["rank"] = max(1, int(b.get("rank", 50)) - 2)
            b["star"] = min(50, max(1, int(b.get("star", 1) or 1)) + 1)
            _grant_awards(st, win_awards)
        else:
            b["score"] = max(0, int(b.get("score", 1000)) - 10)
        b["is_get"] = _bullring_is_get(b)
        vid = battle_engine.record_battle_video(st, fight_dict)
        role = _dict_ro(st, "role")
        recs = _list_rw(b, "records")
        recs.insert(
            0,
            {
                "leftmes": f"{role.get('role_name', '本地道君')}_{role.get('head', 60001312)}",
                "rigthmes": f"{rob.get('name', '斗兽强者')}_{_robot_head_id(rob)}",
                "time": str(int(time.time())),
                "result": 1 if win else 0,
                "dvdid": vid,
                "itemnum": 20 if win else -10,
                "video_id": vid,
            },
        )
        del recs[20:]

    state = player_state.mutate_player(sess.uid, _mutate)
    b = _dict_ro(state, "bullring")
    if not fought[0]:
        return [("PUSH", 37903, proto_schema.encode_by_id(37903, _build_bullring_info_payload(b)))]
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        (
            "PUSH",
            37903,
            proto_schema.encode_by_id(37903, _build_bullring_info_payload(b)),
        ),
    ]
    if win:
        packets.extend(handlers.push_award_and_sync(state, win_awards, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _state_fight_player_infos(state: dict[str, Any], limit: int = 5) -> list[dict[str, Any]]:
    partners = [p for p in (state.get("partners") or []) if isinstance(p, dict)]
    if not partners:
        return [{"idx": 1, "cid": 12010212, "hp": "50000", "carry": "100", "level": 60, "uid": "p_1"}]
    out: list[dict[str, Any]] = []
    for idx, p in enumerate(partners[:limit], start=1):
        hp = int((_dict_ro(p, "attrs").get("1001")) or p.get("power", 50000) or 50000)
        out.append(
            {
                "idx": idx,
                "cid": int(p.get("cid", 12010212) or 12010212),
                "hp": str(hp),
                "carry": "100",
                "level": int(p.get("level", 60) or 60),
                "uid": str(p.get("uid", f"p_{idx}")),
            }
        )
    return out


def _handle_17905_bullring_glory(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    role = _dict_ro(state, "role")
    f_infos = _state_fight_player_infos(state, limit=5)
    glory = [
        {
            "rank": 1,
            "player_id": str(role.get("player_id", "100001")),
            "name": str(role.get("role_name", "本地道君")),
            "win": 10,
            "form_info": f_infos,
            "model": "60200001",
        }
    ]
    return [("SEND", 37905, proto_schema.encode_by_id(37905, {"success": 1, "glory_list": glory}))]


def _handle_17906_bullring_star(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    br = _dict_ro(state, "bullring")
    role = _dict_ro(state, "role")
    comments = [c for c in _list_ro(br, "comments") if isinstance(c, dict)] or [{"key": "系统道童", "value": "凶兽对决，谁与争锋！"}]
    f_infos = _state_fight_player_infos(state, limit=5)
    return [
        (
            "SEND",
            37906,
            proto_schema.encode_by_id(
                37906,
                {
                    "slogan": [{"key": "1", "value": "百兽争霸"}],
                    "comments": comments,
                    "player_info": f"{role.get('role_name', '本地道君')}_{_role_combat(state)}_1",
                    "form_info": f_infos,
                    "count": len(_list_ro(br, "liked")),
                    "form_id": 1,
                    "form_info_2": f_infos[:3],
                    "form_info_3": f_infos[:3],
                    "form_ids": "1_2_3",
                },
            ),
        )
    ]


def _handle_17907_bullring_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Bullring_Send", body)
    msg = str(req.get("msg", "")).strip() or "加油！"

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        br = _dict_rw(st, "bullring")
        cmts = _list_rw(br, "comments")
        cmts.append({"key": str(_dict_ro(st, "role").get("role_name", "本地道君")), "value": msg})
        del cmts[:-20]

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 37907, proto_schema.encode_by_id(37907, {"comments": _list_ro(_dict_ro(state, "bullring"), "comments"), "success": 1})),
    ]


def _handle_17908_bullring_zan(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Bullring_Zan", body)
    info = str(req.get("info", ""))

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        liked = _list_rw(_dict_rw(st, "bullring"), "liked")
        if info and info not in liked:
            liked.append(info)
        del liked[:-50]

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 37908, proto_schema.encode_by_id(37908, {"info": info}))]


def _handle_17909_bullring_record(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    recs = [r for r in _list_ro(_dict_ro(state, "bullring"), "records") if isinstance(r, dict)][:20]
    return [("SEND", 37909, proto_schema.encode_by_id(37909, {"success": 1, "infos": recs}))]


def _handle_17910_bullring_buy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Bullring_Buy", body) if body else {"msg": 1}
    cnt = max(1, int(req.get("msg", 1) or 1))

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        br = _dict_rw(st, "bullring")
        cur_buy = int(br.get("buy_num", 0))
        if cur_buy + cnt > 10:
            return
        if not player_state.modify_currency(st, 200000003, -50 * cnt):
            return
        br["buy_num"] = cur_buy + cnt
        br["times"] = int(br.get("times", 5)) + cnt

    state = player_state.mutate_player(sess.uid, _mutate)
    br = _dict_ro(state, "bullring")
    return [
        ("SEND", 37910, proto_schema.encode_by_id(37910, {"buy_num": int(br.get("buy_num", 0)), "change_num": int(br.get("times", 5))})),
        *_sync_packets(state),
    ]


def _handle_17911_bullring_get(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        br = _dict_rw(st, "bullring")
        claimed = _bullring_claimed_tier(br)
        # Rank 1 with no win is only a display fallback; actual stars permit
        # each successive unclaimed tier (2 stars may claim tiers 1 and 2).
        star = max(0, int(br.get("star", 0) or 0))
        if claimed < 50 and star > claimed:
            next_tier = claimed + 1
            br_aw = _resolve_rank_tier_awards(
                "serviceBoxMatchConfig",
                max(1, 5 - (next_tier % 5)),
                scale=0.05 + 0.01 * min(20, next_tier),
                fallback=[[200000002, 20000 * next_tier], [200000022, 100 * next_tier]],
            )
            extra = [[200000003, 50 + next_tier * 5]]
            reward = _grant_awards(st, br_aw + extra)
            if reward:
                br["claimed_tier"] = next_tier
                granted.extend(reward)
        br["is_get"] = _bullring_is_get(br)

    state = player_state.mutate_player(sess.uid, _mutate)
    br = _dict_ro(state, "bullring")
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 37911, proto_schema.encode_by_id(37911, {"is_get": _bullring_is_get(br)})),
        ("PUSH", 37903, proto_schema.encode_by_id(37903, _build_bullring_info_payload(br))),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_17912_bullring_addition(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    partner_cfg = config_loader.get_table("partnerConfig")
    camp_counts: dict[int, int] = {}
    for p in (p for p in _list_ro(state, "partners") if isinstance(p, dict)):
        cid = str(p.get("cid", ""))
        camp = int((partner_cfg.get(cid) or {}).get("camp", 1) or 1)
        camp_counts[camp] = camp_counts.get(camp, 0) + 1
    top_camp = max(camp_counts.items(), key=lambda kv: kv[1])[0] if camp_counts else 1
    br = _dict_ro(state, "bullring")
    wins = sum(1 for r in _list_ro(br, "records") if isinstance(r, dict) and int(r.get("result", 0) or 0) == 1)
    addition = 10 + min(30, wins * 2)
    return [("SEND", 37912, proto_schema.encode_by_id(37912, {"camp": top_camp, "addition": addition}))]


def _handle_17913_bullring_link(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Bullring_Link", body)
    cid = str(req.get("cid", "12010212"))
    link_cid = str(req.get("link_cid", ""))

    def _mutate(st: dict[str, Any]) -> None:
        _dict_rw(_dict_rw(st, "bullring"), "links")[cid] = link_cid

    state = player_state.mutate_player(sess.uid, _mutate)
    items = _bullring_partner_items(state)
    matched = next((it for it in items if it["cid"] == cid), None) or (
        items[0] if items else {"cid": cid, "level": 1, "combat": 50000, "star": 5, "infos": [{"key": 1001, "value": 50000}]}
    )
    matched["link_id"] = link_cid
    return [("SEND", 37913, proto_schema.encode_by_id(37913, {"partner_vo": matched}))]


def _handle_17914_bullring_team(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Bullring_Team", body) if body else {}
    form_list = req.get("form_list") or []

    def _mutate(st: dict[str, Any]) -> None:
        if form_list:
            _dict_rw(st, "bullring")["teams"] = form_list

    state = player_state.mutate_player(sess.uid, _mutate)
    teams = list(_list_ro(_dict_ro(state, "bullring"), "teams"))
    return [("SEND", 37914, proto_schema.encode_by_id(37914, {"success": 1, "teams": teams}))]


# ---------- Wave 4B helpers & handlers ----------

def _sync_power_packets(state: dict[str, Any]) -> list[tuple[str, int, bytes]]:
    return [
        ("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": [p for p in _list_ro(state, "partners") if isinstance(p, dict)]})),
        ("PUSH", 50005, handlers.encode_team_packet(state, team_id=1)),
        *_sync_packets(state),
    ]


# ---------- 123xx 录像点赞与分享 ----------

def _handle_12302_thum_video(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Thum_Viedo", body) if body else {}
    fight_uid = str(req.get("fight_uid", "") or "").strip()
    if not fight_uid:
        st_ro = player_state.load_player(sess.uid)
        vlikes_ro = (st_ro.get("settings") or {}).get("video_likes") or {}
        tot_ro = sum(int(v or 0) for v in vlikes_ro.values())
        return [("SEND", 32302, proto_schema.encode_by_id(32302, {"video_id": 0, "video_zan_num": 0, "my_zan_num": tot_ro}))]
    video_id = int(fight_uid) if fight_uid.isdigit() else 1
    counts = [1, 1]

    def _mutate(st: dict[str, Any]) -> None:
        settings = st.setdefault("settings", {})
        vlikes = settings.setdefault("video_likes", {})
        cur = int(vlikes.get(fight_uid, 0) or 0) + 1
        vlikes[fight_uid] = cur
        counts[0] = cur
        counts[1] = sum(int(v or 0) for v in vlikes.values())

    player_state.mutate_player(sess.uid, _mutate)
    return [
        (
            "SEND",
            32302,
            proto_schema.encode_by_id(
                32302,
                {"video_id": video_id, "video_zan_num": counts[0], "my_zan_num": counts[1]},
            ),
        )
    ]


def _handle_12304_share_video(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Share_Video", body) if body else {}
    vid = int(req.get("videoid", 0) or 0)
    if vid <= 0:
        return [("SEND", 32304, proto_schema.encode_by_id(32304, {"suc": 0}))]

    def _mutate(st: dict[str, Any]) -> None:
        settings = st.setdefault("settings", {})
        shares = settings.setdefault("video_shares", [])
        shares.append({"channel": str(req.get("channel", "world")), "videoid": vid})
        del shares[:-20]

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 32304, proto_schema.encode_by_id(32304, {"suc": 1}))]


# ---------- 12603 / 12604 / 12608 道馆好友支援与商店 ----------

def _daoguan_friend_pool(state: dict[str, Any]) -> list[dict[str, Any]]:
    raw_friends = _dict_ro(state, "friends").get("list")
    friends = [f for f in raw_friends if isinstance(f, dict)] if isinstance(raw_friends, list) else []
    pool: list[dict[str, Any]] = []
    for idx, f in enumerate(friends[:5]):
        pool.append(
            {
                "uid": f"dg_fp_{idx + 1}",
                "cid": "12010212",
                "level": int(f.get("level", 60) or 60),
                "star": 6,
                "power": max(10000, int(f.get("power", 120000) or 120000) // 5),
                "playerid": str(f.get("uid", f"npc_{idx + 1}")),
                "playername": str(f.get("name", f"道馆仙友{idx + 1}")),
            }
        )
    if not pool:
        pool.append(
            {
                "uid": "dg_fp_1",
                "cid": "12010212",
                "level": 60,
                "star": 6,
                "power": 100000,
                "playerid": "npc_100002",
                "playername": "青丘狐仙",
            }
        )
    return pool


def _handle_12603_daoguan_haoyou(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    dg = _dict_ro(state, "daoguan")
    raw_other = dg.get("otherpet")
    otherpet = list(raw_other) if isinstance(raw_other, list) else []
    mypet = dg.get("mypet")
    payload: dict[str, Any] = {
        "otherpet": otherpet,
        "friendpets": _daoguan_friend_pool(state),
        "num": len(otherpet),
    }
    if isinstance(mypet, dict) and mypet.get("uid"):
        payload["mypet"] = mypet
    return [("SEND", 32603, proto_schema.encode_by_id(32603, payload))]


def _handle_12604_daoguan_haoyou_doing(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_DaoHaoYou_Doing", body) if body else {"tyepnum": 0, "playerid": "", "uid": ""}
    tyepnum = int(req.get("tyepnum", 0) or 0)
    pid = str(req.get("playerid", "") or "")
    p_uid = str(req.get("uid", "") or "")
    chosen_holder: list[dict[str, Any]] = []
    granted: list[tuple[int, int]] = []

    # Optional friend-spar combat check via battle_engine (recorded to state without forcing popup)
    pre_state = player_state.load_player(sess.uid)
    spar_pool = _daoguan_friend_pool(pre_state)
    spar_fp = next((fp for fp in spar_pool if fp["uid"] == p_uid or fp["playerid"] == pid), spar_pool[0] if spar_pool else {})
    spar_lead = int(spar_fp.get("cid", 12010212)) if str(spar_fp.get("cid", "")).isdigit() else 12010212
    spar_enemy_cids = _build_pvp_opponent_squad(
        f"daoguan_spar_{pid or spar_fp.get('playerid', 'npc')}_{p_uid or spar_fp.get('uid', '1')}",
        lead_cid=spar_lead,
        opp_power=int(spar_fp.get("power", _role_combat(pre_state)) or _role_combat(pre_state)),
        count=5,
    )
    spar_fight = battle_engine.solve_generic_battle(
        pre_state,
        enemy_cids=spar_enemy_cids,
        fight_type=FIGHT_TYPE_DAOGUAN,
        battle_id=FIGHT_TYPE_DAOGUAN * 1_000_000 + 99,
        rname="道馆好友切磋",
        enemy_scale=0.6,
    )

    def _mutate(st: dict[str, Any]) -> None:
        dg = st.get("daoguan")
        if not isinstance(dg, dict):
            dg = {}
            st["daoguan"] = dg
        pool = _daoguan_friend_pool(st)
        if tyepnum == 0:
            chosen = next((fp for fp in pool if fp["uid"] == p_uid or fp["playerid"] == pid), None)
            if chosen is None:
                chosen = dict(pool[0])
                if p_uid:
                    chosen["uid"] = p_uid
                if pid:
                    chosen["playerid"] = pid
            otherpet = list(dg.get("otherpet") or []) if isinstance(dg.get("otherpet"), list) else []
            if not any(x.get("uid") == chosen["uid"] for x in otherpet if isinstance(x, dict)):
                otherpet.append(chosen)
            dg["otherpet"] = otherpet[-20:]
            done_list = list(dg.get("friends_done") or []) if isinstance(dg.get("friends_done"), list) else []
            if chosen["playerid"] not in done_list:
                done_list.append(chosen["playerid"])
            dg["friends_done"] = done_list[-20:]
            chosen_holder.append(chosen)
        else:
            raw_partners = st.get("partners")
            plist = [pt for pt in raw_partners if isinstance(pt, dict)] if isinstance(raw_partners, list) else []
            p = next((pt for pt in plist if str(pt.get("uid")) == p_uid), None)
            if p is None and plist:
                p = plist[0]
            role = _dict_ro(st, "role")
            chosen = {
                "uid": str((p or {}).get("uid", p_uid or "p_1001")),
                "cid": str((p or {}).get("cid", "12010105")),
                "level": int((p or {}).get("level", 60)),
                "star": int((p or {}).get("star", 5)),
                "power": int((p or {}).get("power", 80000)),
                "playerid": str(role.get("player_id", "100001")),
                "playername": str(role.get("role_name", "本地道君")),
            }
            dg["mypet"] = chosen
            chosen_holder.append(chosen)
            today_str = time.strftime("%Y-%m-%d", time.localtime())
            if dg.get("support_award_date") != today_str:
                dg["support_award_date"] = today_str
                pv = config_loader.get_table("pavilionConfig")
                f_aw = (pv.get("support") or {}).get("friendship") or [200000005, 10]
                granted.extend(_grant_awards(st, [f_aw]))
        dg["last_spar"] = {"result": int(spar_fight.get("result", 1)), "uid": p_uid}
        battle_engine.record_battle_video(st, spar_fight)

    state = player_state.mutate_player(sess.uid, _mutate)
    pre_dg = _dict_ro(pre_state, "daoguan")
    raw_pre_other = pre_dg.get("otherpet")
    pre_other = list(raw_pre_other) if isinstance(raw_pre_other, list) else []
    pre_mypet = pre_dg.get("mypet")
    pre_32603: dict[str, Any] = {
        "otherpet": pre_other,
        "friendpets": _daoguan_friend_pool(pre_state),
        "num": len(pre_other),
    }
    if isinstance(pre_mypet, dict) and pre_mypet.get("uid"):
        pre_32603["mypet"] = pre_mypet
    packets: list[tuple[str, int, bytes]] = [
        # Ensure client DaoGuanCache._daoGuanHaoData is hydrated before 32604 appends petdata
        ("PUSH", 32603, proto_schema.encode_by_id(32603, pre_32603)),
        (
            "SEND",
            32604,
            proto_schema.encode_by_id(
                32604,
                {"petdata": chosen_holder[0], "tyepnum": tyepnum},
            ),
        ),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_12608_daoguan_shop_buy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_DaoGuanShop_Buy", body) if body else {"pointid": "1", "shopid": 1, "num": 1}
    point_id = str(req.get("pointid", "1") or "1")
    shop_id = int(req.get("shopid", 0) or 0)
    num = max(0, min(99, int(req.get("num", 0) or 0)))
    granted: list[tuple[int, int]] = []

    pv = config_loader.get_table("pavilionConfig")
    shop_map = pv.get("shop") or {}
    shop_cfg = shop_map.get(str(shop_id)) or {}
    aw_raw = shop_cfg.get("award") or [201000001, 5]
    aw_cid = int(aw_raw[0]) if isinstance(aw_raw, (list, tuple)) else 201000001
    aw_cnt = (int(aw_raw[1]) if isinstance(aw_raw, (list, tuple)) and len(aw_raw) > 1 else 1) * num
    cost_raw = shop_cfg.get("cost") or [200000012, 10]
    cost_cid = int(cost_raw[0]) if isinstance(cost_raw, (list, tuple)) else 200000012
    cost_cnt = (int(cost_raw[1]) if isinstance(cost_raw, (list, tuple)) and len(cost_raw) > 1 else 10) * num

    def _mutate(st: dict[str, Any]) -> None:
        if shop_id <= 0 or shop_id > 50 or num <= 0:
            return
        if shop_map and str(shop_id) not in shop_map:
            return
        dg = _dict_rw(st, "daoguan")
        bought = _dict_rw(dg, "shop_bought")
        cur_bought = int(bought.get(str(shop_id), 0) or 0)
        if cur_bought + num > 99:
            return
        if not player_state.modify_currency(st, cost_cid, -cost_cnt):
            if not player_state.modify_currency(st, 200000002, -(1000 * num)):
                return
        bought[str(shop_id)] = cur_bought + num
        granted.extend(_grant_awards(st, [[aw_cid, aw_cnt]]))

    state = player_state.mutate_player(sess.uid, _mutate)
    bought = _dict_ro(_dict_ro(state, "daoguan"), "shop_bought")
    shops_list = [f"{k}#{v}" for k, v in bought.items()]
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 32608, proto_schema.encode_by_id(32608, {"pointid": point_id, "shops": shops_list})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


# ---------- 15007~15012 问鼎诸天竞猜/红包/赛季 ----------

def _handle_15007_wending_guess(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    if not _dict_ro(state, "wending").get("matches"):
        state = player_state.mutate_player(sess.uid, lambda st: _build_wending_matches(st))
    matches = _build_wending_matches(state)
    featured = matches[0] if matches else None
    raw_guesses = _dict_ro(state, "wending").get("guesses")
    guesses = [g for g in raw_guesses if isinstance(g, dict)] if isinstance(raw_guesses, list) else []
    xuanid = int(guesses[-1].get("xuanid", 0)) if guesses else 0
    is_get = 1 if (guesses and int(guesses[-1].get("settled", 0) or 0) == 1) else 0
    wm_guess = (config_loader.get_table("worldmatchesConfig") or {}).get("guess") or {}
    odds_min = float(wm_guess.get("odds_min", 1.5) or 1.5)
    odds_max = float(wm_guess.get("odds_max", 2.0) or 2.0)
    payload: dict[str, Any] = {
        "xuanid": xuanid,
        "leftmultis": f"{odds_min:.1f}",
        "rigthmultis": f"{odds_max:.1f}",
        "is_get": is_get,
    }
    if featured:
        payload["match"] = featured
    return [("SEND", 35007, proto_schema.encode_by_id(35007, payload))]


def _handle_15008_wending_throw(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Wending_Throw", body) if body else {}
    target_pid = str(req.get("player_id", "") or "").strip()
    num = max(0, min(1000, int(req.get("num", 0) or 0)))
    ok = [0]
    granted: list[tuple[int, int]] = []
    wm_guess = (config_loader.get_table("worldmatchesConfig") or {}).get("guess") or {}
    odds_min = float(wm_guess.get("odds_min", 1.5) or 1.5)
    odds_max = float(wm_guess.get("odds_max", 2.0) or 2.0)
    guess_coins = max(10, int(wm_guess.get("coins", 60) or 60))

    def _mutate(st: dict[str, Any]) -> None:
        if num <= 0 or not target_pid:
            return
        player_state.ensure_welfare_period_resets(st)
        wd = _dict_rw(st, "wending")
        today_str = time.strftime("%Y-%m-%d", time.localtime())
        if wd.get("guess_date") != today_str:
            wd["guess_date"] = today_str
            wd["guess_count_today"] = 0
        if int(wd.get("guess_count_today", 0) or 0) >= 1:
            return
        matches = _build_wending_matches(st)
        m0 = matches[0] if matches else {}
        left_pid = str(m0.get("left_player", "")).split("_", 1)[0]
        right_pid = str(m0.get("right_player", "")).split("_", 1)[0]
        if not left_pid or not right_pid or target_pid not in (left_pid, right_pid):
            return
        cost = min(10000, num * 10)
        if not player_state.modify_currency(st, 200000002, -cost):
            return
        xuan = 1 if target_pid == left_pid else 2
        match_res = int(m0.get("result", 1) or 1)
        won = xuan == match_res
        odds = odds_min if xuan == 1 else odds_max
        payout_silver = int(round(cost * odds)) if won else 0
        payout_coins = max(10, int(round(guess_coins * (num / 100.0) * (odds if won else 0.5))))
        if won:
            granted.extend(_grant_awards(st, [[200000002, payout_silver], [200000013, payout_coins]]))
        else:
            granted.extend(_grant_awards(st, [[200000013, max(10, payout_coins // 2)]]))
        wd["guess_count_today"] = int(wd.get("guess_count_today", 0) or 0) + 1
        guesses = wd.setdefault("guesses", [])
        guesses.append(
            {
                "player_id": target_pid,
                "num": num,
                "xuanid": xuan,
                "result": 1 if won else 2,
                "settled": 1,
                "itemnum": payout_silver if won else payout_coins,
                "left_player": m0.get("left_player", ""),
                "right_player": m0.get("right_player", ""),
                "video": str(m0.get("video", "1")),
            }
        )
        del guesses[:-20]
        ok[0] = 1

    state = player_state.mutate_player(sess.uid, _mutate)
    pkts: list[tuple[str, int, bytes]] = [
        ("SEND", 35008, proto_schema.encode_by_id(35008, {"success": ok[0]})),
    ]
    if granted:
        pkts.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        pkts.extend(_sync_packets(state))
    return pkts


def _handle_15009_wending_redbag(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Wending_Redbag", body) if body else {"type": 1}
    req_type = int(req.get("type", 1) or 1)
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        wd = _dict_rw(st, "wending")
        today_str = time.strftime("%Y-%m-%d", time.localtime())
        if wd.get("redbag_date") != today_str:
            wd["redbag_date"] = today_str
            wd["redbag_claimed_today"] = 0
        raw_rb = wd.get("redbags")
        if not isinstance(raw_rb, list):
            raw_rb = []
            wd["redbags"] = raw_rb
        redbags = raw_rb
        if req_type == 2:
            if int(wd.get("redbag_claimed_today", 0) or 0) >= 3:
                return
            wd["redbag_claimed_today"] = int(wd.get("redbag_claimed_today", 0) or 0) + 1
            role = _dict_ro(st, "role")
            pid = str(role.get("player_id", "100001"))
            rname = str(role.get("role_name", "本地道君"))
            rb_aw = _resolve_rank_tier_awards(
                "worldmatchesConfig", 4, scale=0.05, fallback=[[200000013, 100], [200000002, 12000]]
            ) + [[200000003, 50]]
            redbags.append({"key": f"{pid}_{rname}_{len(redbags) + 1}", "value": "200000003#50"})
            del redbags[:-20]
            granted.extend(_grant_awards(st, rb_aw))
        elif not redbags:
            role = _dict_ro(st, "role")
            pid = str(role.get("player_id", "100001"))
            rname = str(role.get("role_name", "本地道君"))
            redbags.append({"key": f"{pid}_{rname}_1", "value": "200000003#50"})

    state = player_state.mutate_player(sess.uid, _mutate)
    rb_raw = _dict_ro(state, "wending").get("redbags")
    rb_count = (len(rb_raw) if isinstance(rb_raw, list) else 0) + 10
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 35009, proto_schema.encode_by_id(35009, {"type": req_type, "num": rb_count})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_15010_wending_redbag_record(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    rb_raw = _dict_ro(state, "wending").get("redbags")
    redbags = [r for r in rb_raw if isinstance(r, dict)] if isinstance(rb_raw, list) else []
    if not redbags:
        role = _dict_ro(state, "role")
        redbags = [{"key": f"{role.get('player_id', '100001')}_{role.get('role_name', '本地道君')}_1", "value": "200000003#50"}]
    return [("SEND", 35010, proto_schema.encode_by_id(35010, {"success": 1, "record": redbags}))]


def _handle_15011_wending_myguess(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    role = _dict_ro(state, "role")
    my_pid = str(role.get("player_id", "100001")).replace("_", "")
    my_name = str(role.get("role_name", "本地道君")).replace("_", "")
    my_mes = f"{my_pid}_1_1_{my_name}_{role.get('level', 60)}_{role.get('head', 60001312)}_60100001"
    default_opp_mes = "rob1_1_1_蓬莱剑尊_65_60000016_60100001"
    raw_g = _dict_ro(state, "wending").get("guesses")
    guesses = [g for g in raw_g if isinstance(g, dict)] if isinstance(raw_g, list) else []
    infos: list[dict[str, Any]] = []
    for idx, g in enumerate(guesses):
        rp_parts = _normalize_wending_player_str(str(g.get("right_player", ""))).split("_")
        if len(rp_parts) == 10:
            opp_mes = f"{rp_parts[0]}_1_1_{rp_parts[4]}_{rp_parts[8]}_{rp_parts[6]}_{rp_parts[7]}"
        else:
            opp_mes = default_opp_mes
        infos.append(
            {
                "leftmes": my_mes,
                "rigthmes": opp_mes,
                "time": str(idx + 1),
                "result": int(g.get("result", 1)),
                "itemnum": int(g.get("itemnum", 200)),
                "video_id": str(g.get("video", "1")),
            }
        )
    return [("SEND", 35011, proto_schema.encode_by_id(35011, {"success": 1, "infos": infos}))]


def _handle_15012_wending_season(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Wending_Season", body) if body else {"season": 1}
    season = max(1, int(req.get("season", 1) or 1))
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    p_cid = str((state.get("partners") or [{}])[0].get("cid", 12010212))
    infos = [
        {"key": "1", "value": f"{str(role.get('player_id', '100001')).replace('_', '')}_1_1_{str(role.get('role_name', '本地道君')).replace('_', '')}_{p_cid}"},
        {"key": "2", "value": "rob1_1_1_昆仑仙尊_12010212"},
        {"key": "3", "value": "rob2_1_1_东海龙王_12020212"},
    ]
    return [("SEND", 35012, proto_schema.encode_by_id(35012, {"season": season, "infos": infos}))]


# ---------- 17916 斗兽场星耀点赞 ----------

def _handle_17916_bullring_star_zan(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Bullring_Star_Zan", body) if body else {"player_id": "100001"}
    pid = str(req.get("player_id", "100001") or "100001")
    cnt_holder = [1]

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        br = _dict_rw(st, "bullring")
        star_likes = _dict_rw(br, "star_likes")
        cur = int(star_likes.get(pid, 10) or 10) + 1
        star_likes[pid] = cur
        liked = _list_rw(br, "liked")
        if pid not in liked:
            liked.append(pid)
        del liked[:-50]
        cnt_holder[0] = cur

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 37916, proto_schema.encode_by_id(37916, {"infos": f"{pid}_1_{cnt_holder[0]}"}))]


# ---------- 172xx 神器全系养成 ----------

def _build_sq_data(state: dict[str, Any], sq_id: int) -> dict[str, Any]:
    sq = _dict_ro(state, "shenqi")
    unlocked = {int(x) for x in (_list_ro(sq, "unlocked") or [1]) if str(x).isdigit()} or {1}
    lv = int(_dict_ro(sq, "levels").get(str(sq_id), 1))
    forge_lv = int(_dict_ro(sq, "forge").get(str(sq_id), 0))
    star = int(_dict_ro(sq, "stars").get(str(sq_id), 1 if sq_id in unlocked else 0))
    tf_lv = int(_dict_ro(sq, "tf_levels").get(str(sq_id), 0))
    tf_exp = int(_dict_ro(sq, "tf_exp").get(str(sq_id), 0))
    active_id = int(sq.get("active_id", 1))
    awake_info = _dict_ro(_dict_ro(sq, "awakes"), str(sq_id))
    link_info = _dict_ro(_dict_ro(sq, "links"), str(sq_id))
    det_info = _dict_ro(_dict_ro(sq, "details"), str(sq_id))
    stones_map = _dict_ro(_dict_ro(sq, "stones"), str(sq_id))
    stone_bonus = sum(
        int(v.get("lv", 1) or 1) * 50
        for k, v in stones_map.items()
        if k not in ("attrs", "attribute") and isinstance(v, dict)
    )
    score = lv * 100 + forge_lv * 50 + star * 200 + stone_bonus
    skills = list(_list_ro(awake_info, "skills"))
    jx_skill = str(awake_info.get("jx_skill") or ("_".join(str(x) for x in skills) if skills else ""))
    return {
        "id": sq_id,
        "star": star,
        "is_team": "1" if sq_id == active_id else "",
        "is_lock": 1 if sq_id in unlocked else 0,
        "level": lv,
        "forgeLevel": forge_lv,
        "tf_level": tf_lv,
        "score": score,
        "tf_exp": tf_exp,
        "quality": int(det_info.get("quality", 5)),
        "awake_times": int(awake_info.get("awake_times", 0)),
        "jx_skill": jx_skill,
        "jx_taoid": int(awake_info.get("jx_taoid", 0)),
        "jx_state": int(awake_info.get("jx_state", 0)),
        "forecast": int(awake_info.get("forecast", 0)),
        "link_main": int(link_info.get("link_main", 0)),
        "link_deputy": str(link_info.get("link_deputy", "")),
        "link_points": int(link_info.get("link_points", 0)),
        "link_skill": int(link_info.get("link_skill", 0)),
        "shenjue_id": int(det_info.get("shenjue_id", 0)),
        "shenjue_cid": int(det_info.get("shenjue_cid", 0)),
    }


def _handle_17210_shenqi_team_up(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_ShenQi_Team_Up", body) if body else {"team": 1, "form_id": 1}
    team = int(req.get("team", 1) or 1)
    form_id = int(req.get("form_id", 1) or 1)

    def _mutate(st: dict[str, Any]) -> None:
        sq = _dict_rw(st, "shenqi")
        sq["active_team"] = team
        sq["active_form_id"] = form_id
        slots = _list_ro(_dict_ro(sq, "team"), str(form_id))
        if slots and str(slots[0]).isdigit() and int(slots[0] or 0) > 0:
            sq["active_id"] = int(slots[0])
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 37210, proto_schema.encode_by_id(37210, {"suc": 1})),
        *_sync_power_packets(state),
    ]


def _handle_17211_shenqi_back(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_ShenQi_Back", body) if body else {"shenqi_id": 1}
    sq_id = int(req.get("shenqi_id", 0) or 0)
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        if sq_id <= 0:
            return
        sq = _dict_rw(st, "shenqi")
        unlocked = {int(x) for x in (_list_ro(sq, "unlocked") or [1]) if str(x).isdigit()} or {1}
        if sq_id not in unlocked:
            return
        levels = _dict_rw(sq, "levels")
        forge = _dict_rw(sq, "forge")
        stars = _dict_rw(sq, "stars")
        old_lv = int(levels.get(str(sq_id), 1) or 1)
        old_fg = int(forge.get(str(sq_id), 0) or 0)
        old_st = int(stars.get(str(sq_id), 1) or 1)
        refund_gold = max(0, (old_lv - 1) * 5000 + old_fg * 1000)
        if refund_gold > 0:
            granted.extend(_grant_awards(st, [[200000002, refund_gold]]))
        if old_st > 1:
            granted.extend(_grant_awards(st, [[201000004, (old_st - 1) * 5]]))
        levels[str(sq_id)] = 1
        forge[str(sq_id)] = 0
        stars[str(sq_id)] = 1
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 37211, proto_schema.encode_by_id(37211, {"sqdata": _build_sq_data(state, sq_id)})),
        *_sync_power_packets(state),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_17212_shenqi_treasure_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_ShenQiTreasure_Info", body) if body else {"msg": 1, "function_type": 1}
    func_type = int(req.get("function_type", 1) or 1)
    state = player_state.load_player(sess.uid)
    tr = _dict_ro(_dict_ro(state, "shenqi"), "treasures")
    counts = _dict_ro(tr, "counts")
    merged: dict[str, int] = {"1": 0, "2": 0, "3": 0}
    for k, v in counts.items():
        ks = str(k).strip()
        if ks:
            merged[ks] = max(0, int(v or 0))
    time_list = [{"key": k, "value": v} for k, v in merged.items()]
    return [
        (
            "SEND",
            37212,
            proto_schema.encode_by_id(
                37212,
                {
                    "point": int(tr.get("point", 0)),
                    "time_list": time_list,
                    "is_show": 1,
                    "is_privilege": 0,
                    "sq_time": int(tr.get(f"sq_time_{func_type}", 0)),
                    "sqitem_id": int(tr.get("sqitem_id", 1)),
                },
            ),
        )
    ]


def _get_shenqi_treasure_pool() -> list[tuple[int, int]]:
    """Return validated artifact treasure drop pool (artifact fragments + currencies, zero 2019* cosmetics)."""
    prop_cfg = config_loader.get_table("propConfig") or {}
    cosmetic_words = ("头像", "称号", "气泡", "背景", "皮肤", "外观")
    art_mats: list[int] = []
    for k, row in prop_cfg.items():
        ks = str(k)
        if not ks.isdigit() or not isinstance(row, dict):
            continue
        if ks.startswith("2019") or not ks.startswith("2010"):
            continue
        name = str(row.get("name", ""))
        tname = str(row.get("type_name", ""))
        if any(cw in name or cw in tname for cw in cosmetic_words):
            continue
        if "神器碎片" in tname:
            art_mats.append(int(ks))
    art_mats.sort()
    art_mats = art_mats[:6]
    pool: list[tuple[int, int]] = [(cid, 2) for cid in art_mats] if art_mats else [(201000004, 2), (201000002, 5)]
    pool.extend([(200000002, 15000), (200000008, 2)])
    return pool


def _handle_17213_shenqi_treasure_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_ShenQiTreasure_Get", body) if body else {"type": 1, "num": 1, "function_type": 1}
    req_type = int(req.get("type", 1) or 1)
    num = max(0, min(100, int(req.get("num", 1) or 0)))
    results: list[dict[str, Any]] = []
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        if num <= 0 or req_type not in (1, 2, 3, 4):
            return
        sq = _dict_rw(st, "shenqi")
        tr = _dict_rw(sq, "treasures")
        today_str = time.strftime("%Y-%m-%d", time.localtime())
        if str(tr.get("treasures_date", "") or "") != today_str:
            tr["treasures_date"] = today_str
            tr["today_draws"] = 0
        used_today = int(tr.get("today_draws", 0) or 0)
        if used_today + num > 200:
            return
        unit_cost = 50 if req_type == 1 else (100 if req_type == 2 else 80)
        if not player_state.modify_currency(st, 200000003, -(unit_cost * num)):
            return
        pool = _get_shenqi_treasure_pool()
        seed_base = used_today + int(tr.get("point", 0) or 0)
        for i in range(num):
            cid, cnt = pool[(seed_base + i) % len(pool)]
            results.append({"key": str(cid), "value": cnt})
            granted.extend(_grant_awards(st, [[cid, cnt]]))
        tr["today_draws"] = used_today + num
        tr["point"] = int(tr.get("point", 0) or 0) + num * 10
        counts = _dict_rw(tr, "counts")
        counts[str(req_type)] = int(counts.get(str(req_type), 0) or 0) + num
        tr_lv = min(20, int(tr.get("lv", 0) or 0) + 1)
        tr["lv"] = tr_lv
        tr["sqitem_id"] = 1
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    tr = _dict_ro(_dict_ro(state, "shenqi"), "treasures")
    packets: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            37213,
            proto_schema.encode_by_id(
                37213,
                {
                    "type": req_type,
                    "result_list": results,
                    "last_time": int(time.time()),
                    "point": int(tr.get("point", 0)),
                    "is_show": 1,
                    "is_privilege": 0,
                    "sq_time": 0,
                },
            ),
        ),
        *_sync_power_packets(state),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _build_fetter_response(state: dict[str, Any]) -> dict[str, Any]:
    sq = _dict_ro(state, "shenqi")
    fetters = list(_list_ro(sq, "fetters"))
    process_id: list[int] = []
    sqfetter: list[dict[str, str]] = []
    fetter_id: list[int] = []
    for idx, f in enumerate(fetters):
        if isinstance(f, dict):
            fid = int(f.get("id", idx + 1) or (idx + 1))
            sq_arr = [str(x) for x in (_list_ro(f, "sqids") or ["1"])]
        else:
            fid = int(f) if str(f).isdigit() else (idx + 1)
            sq_arr = [str(fid)]
        process_id.append(fid)
        fetter_id.append(fid)
        sqfetter.append({"key": str(fid), "value": "_".join(sq_arr)})
    prop_list = [{"key": "1001", "value": str(len(fetters) * 400)}, {"key": "1002", "value": str(len(fetters) * 40)}]
    return {
        "process_id": process_id,
        "sqfetter": sqfetter,
        "fetter_id": fetter_id,
        "property": prop_list,
    }


def _handle_17214_shenqi_fetter_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 37214, proto_schema.encode_by_id(37214, _build_fetter_response(state)))]


def _handle_17215_shenqi_fetter_active(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_ShenQiFetter_Active", body) if body else {"sqid_arr": [1]}
    sqid_arr = [int(x) for x in (req.get("sqid_arr") or [1])]
    if not sqid_arr or any(not _owns_2026_artifact_for_stone(sess, sid) for sid in sqid_arr):
        state = player_state.load_player(sess.uid)
        empty = {"sqfetter": [], "property": []}
        return [("SEND", 37215, proto_schema.encode_by_id(37215, empty)), *_sync_power_packets(state)]

    def _mutate(st: dict[str, Any]) -> None:
        if not sqid_arr or any(not _owns_2026_artifact_for_stone(sess, sid) for sid in sqid_arr):
            return
        sq = _dict_rw(st, "shenqi")
        fetters = list(_list_ro(sq, "fetters"))
        fid = sqid_arr[0] if sqid_arr else 1
        if not any((isinstance(f, dict) and int(f.get("id", 0)) == fid) or f == fid for f in fetters):
            fetters.append({"id": fid, "sqids": sqid_arr})
        sq["fetters"] = fetters
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    f_resp = _build_fetter_response(state)
    return [
        ("SEND", 37215, proto_schema.encode_by_id(37215, {"sqfetter": f_resp["sqfetter"], "property": f_resp["property"]})),
        *_sync_power_packets(state),
    ]


def _handle_17216_fetter_bless(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Fetter_Bless", body) if body else {"sqitem_id": 1}
    sqitem_id = int(req.get("sqitem_id", 1) or 1)
    if not _owns_2026_artifact_for_stone(sess, sqitem_id):
        state = player_state.load_player(sess.uid)
        return [("SEND", 37216, proto_schema.encode_by_id(37216, {"sqitem_id": 0})), *_sync_power_packets(state)]

    def _mutate(st: dict[str, Any]) -> None:
        if not _owns_2026_artifact_for_stone(sess, sqitem_id):
            return
        sq = _dict_rw(st, "shenqi")
        blessed = list(_list_ro(sq, "fetter_blessed"))
        if sqitem_id not in blessed:
            blessed.append(sqitem_id)
        sq["fetter_blessed"] = blessed
        fetters = list(_list_ro(sq, "fetters"))
        if not any((isinstance(f, dict) and int(f.get("id", 0)) == sqitem_id) or f == sqitem_id for f in fetters):
            fetters.append({"id": sqitem_id, "sqids": [sqitem_id]})
        sq["fetters"] = fetters
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 37216, proto_schema.encode_by_id(37216, {"sqitem_id": sqitem_id})),
        *_sync_power_packets(state),
    ]


def _mutate_shenqi_awake(sess: Any, sq_id: int) -> dict[str, Any]:
    """Legacy endpoint; only already-owned new artifacts may enter here.

    The 2026 base owns artifacts in artifact_state, not shenqi.unlocked.
    Full awakening progression requires more client support (cost/stages);
    this guard must not turn a newly visible unowned artifact into awakened
    stats by using the unconditional legacy shortcut.
    """
    pre = player_state.load_player(sess.uid)
    aw = _dict_ro(pre, "artifact_state")
    if str(sq_id) not in {str(x) for x in _list_ro(aw, "owned")}:
        return pre
    def _mutate(st: dict[str, Any]) -> None:
        ast = _dict_ro(st, "artifact_state")
        if str(sq_id) not in {str(x) for x in _list_ro(ast, "owned")}:
            return
        sq = _dict_rw(st, "shenqi")
        awakes = _dict_rw(sq, "awakes")
        cur = awakes.get(str(sq_id))
        if not isinstance(cur, dict):
            cur = {"awake_times": 0, "skills": [401001001, 401001002, 401001003], "jx_state": 0}
        cur["awake_times"] = int(cur.get("awake_times", 0) or 0) + 1
        cur["jx_state"] = 1
        cur_skills = [int(x) for x in (_list_ro(cur, "skills") or [401001001]) if str(x).isdigit()] or [401001001]
        cur["jx_skill"] = "_".join(str(x) for x in cur_skills)
        awakes[str(sq_id)] = cur
        player_state.recompute_all_powers(st, include_talents_poten=True)

    return player_state.mutate_player(sess.uid, _mutate)


def _handle_17217_shenqi_awake(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_ShenQi_Awake", body) if body else {"shenqi_id": 1}
    sq_id = int(req.get("shenqi_id", 1) or 1)
    before = player_state.load_player(sess.uid)
    was_owned = str(sq_id) in {str(x) for x in _list_ro(_dict_ro(before, "artifact_state"), "owned")}
    previous_times = int(_dict_ro(_dict_ro(_dict_ro(before, "shenqi"), "awakes"), str(sq_id)).get("awake_times", 0) or 0)
    state = _mutate_shenqi_awake(sess, sq_id)
    after_times = int(_dict_ro(_dict_ro(_dict_ro(state, "shenqi"), "awakes"), str(sq_id)).get("awake_times", 0) or 0)
    success = 1 if was_owned and after_times > previous_times else 0
    return [
        ("SEND", 37217, proto_schema.encode_by_id(37217, {"success": success, "shenqi_data": _build_sq_data(state, sq_id)})),
        *_sync_power_packets(state),
    ]


def _handle_17218_shenqi_qilin(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_ShenQi_QiLin", body) if body else {"type": 1, "shenqi_id": 1}
    op_type = int(req.get("type", 1) or 1)
    sq_id = int(req.get("shenqi_id", 1) or 1)
    lock_raw = str(req.get("lock_id", "") or "")
    locked_slots = {int(x) for x in lock_raw.split("_") if x.isdigit()}
    skills_holder: list[int] = []

    def _mutate(st: dict[str, Any]) -> None:
        ast = _dict_ro(st, "artifact_state")
        if str(sq_id) not in {str(x) for x in _list_ro(ast, "owned")}:
            return
        sq = _dict_rw(st, "shenqi")
        awakes = _dict_rw(sq, "awakes")
        cur = awakes.get(str(sq_id))
        if not isinstance(cur, dict):
            cur = {"awake_times": 0, "skills": [401001001, 401001002, 401001003], "pending_skills": [], "jx_state": 0}
        cur_skills = list(_list_ro(cur, "skills") or [401001001, 401001002, 401001003])
        if op_type == 1:
            skills_holder.extend(cur_skills)
        elif op_type == 2:
            rolled = []
            for idx in range(3):
                if (idx + 1) in locked_slots and idx < len(cur_skills):
                    rolled.append(int(cur_skills[idx]))
                else:
                    rolled.append(401001001 + random.randint(0, 8))
            cur["pending_skills"] = rolled
            skills_holder.extend(rolled)
        else:
            saved = list(_list_ro(cur, "pending_skills") or cur_skills)
            cur["skills"] = saved
            cur["jx_skill"] = "_".join(str(x) for x in saved)
            cur["jx_state"] = 1
            skills_holder.extend(saved)
        awakes[str(sq_id)] = cur
        player_state.recompute_all_powers(st, include_talents_poten=True)

    before = player_state.load_player(sess.uid)
    before_awakes = _dict_ro(_dict_ro(before, "shenqi"), "awakes")
    previous = copy.deepcopy(before_awakes.get(str(sq_id)))
    state = player_state.mutate_player(sess.uid, _mutate)
    after_awakes = _dict_ro(_dict_ro(state, "shenqi"), "awakes")
    changed = bool(skills_holder) and bool(op_type in (1, 2, 3)) and str(sq_id) in after_awakes and after_awakes.get(str(sq_id)) != previous
    return [
        (
            "SEND",
            37218,
            proto_schema.encode_by_id(
                37218,
                {"type": op_type if changed else 0, "skills": skills_holder if changed else [], "shenqi_data": _build_sq_data(state, sq_id)},
            ),
        ),
        *_sync_power_packets(state),
    ]


def _handle_17219_shenqi_juexing(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_ShenQi_JueXingJueXing", body) if body else {"shenqi_id": 1}
    sq_id = int(req.get("shenqi_id", 1) or 1)
    state = _mutate_shenqi_awake(sess, sq_id)
    was_owned = str(sq_id) in {str(x) for x in _list_ro(_dict_ro(state, "artifact_state"), "owned")}
    return [
        ("SEND", 37219, proto_schema.encode_by_id(37219, {"success": 1 if was_owned else 0, "shenqi_data": _build_sq_data(state, sq_id)})),
        *_sync_power_packets(state),
    ]


def _handle_17220_shenqi_details(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_ShenQi_Details", body) if body else {"player_id": "", "shenqi": 1, "type": 0}
    sq_id = int(req.get("shenqi", 1) or 1)
    state = player_state.load_player(sess.uid)
    return [("SEND", 37220, proto_schema.encode_by_id(37220, {"sqdatas": _build_sq_data(state, sq_id)}))]


def _handle_17221_shenqi_upstate(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_ShenQi_UpState", body) if body else {"shenqi_id": 1}
    sq_id = int(req.get("shenqi_id", 1) or 1)
    before = player_state.load_player(sess.uid)
    was_owned = str(sq_id) in {str(x) for x in _list_ro(_dict_ro(before, "artifact_state"), "owned")}
    previous_times = int(_dict_ro(_dict_ro(_dict_ro(before, "shenqi"), "awakes"), str(sq_id)).get("awake_times", 0) or 0)
    state = _mutate_shenqi_awake(sess, sq_id)
    after_times = int(_dict_ro(_dict_ro(_dict_ro(state, "shenqi"), "awakes"), str(sq_id)).get("awake_times", 0) or 0)
    success = 1 if was_owned and after_times > previous_times else 0
    return [
        ("SEND", 37221, proto_schema.encode_by_id(37221, {"success": success, "shenqi_data": _build_sq_data(state, sq_id)})),
        *_sync_power_packets(state),
    ]


def _build_stone_info_payload(state: dict[str, Any], sq_id: int, req_type: int = 1, idx: str = "", cui_id: int = 0) -> dict[str, Any]:
    sq = _dict_ro(state, "shenqi")
    stones_for_sq = _dict_ro(_dict_ro(sq, "stones"), str(sq_id))
    parts: list[str] = []
    props: list[dict[str, str]] = []
    total_score = 0
    for slot_k, v in stones_for_sq.items():
        if slot_k in ("attrs", "attribute") or not isinstance(v, dict):
            continue
        lv = int(v.get("lv", 1) or 1)
        sid = str(v.get("stone_uid", v.get("cid", slot_k)))
        parts.append(f"{slot_k}#{sid}#{lv}")
        props.append({"key": str(slot_k), "value": f"1001#{lv * 150}_1002#{lv * 15}"})
        total_score += lv * 100
    cui_raw = _dict_ro(sq, "stone_cui").get(str(sq_id), 0)
    cui_map = int(cui_raw or 0) if isinstance(cui_raw, (int, float)) or str(cui_raw).lstrip("-").isdigit() else 0
    return {
        "sq_id": sq_id,
        "addition": [{"key": "1", "value": "1001#150"}],
        "props": props,
        "stone_info": "_".join(parts),
        "idx": idx,
        "cui_id": cui_id or int(cui_map or 0),
        "type": req_type,
        "score": total_score,
    }


def _refresh_sq_stone_attrs(sq_stones: dict[str, Any]) -> None:
    total_lv = sum(
        int(v.get("lv", 1) or 1)
        for k, v in sq_stones.items()
        if k not in ("attrs", "attribute") and isinstance(v, dict)
    )
    if total_lv > 0:
        sq_stones["attrs"] = {"1001": total_lv * 150, "1002": total_lv * 15, "1003": total_lv * 10}
    else:
        sq_stones.pop("attrs", None)


def _handle_17222_shenqi_stone_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Shenqi_Stone_Info", body) if body else {"sq_id": 1}
    sq_id = int(req.get("sq_id", 1) or 1)
    state = player_state.load_player(sess.uid)
    if not _owns_2026_artifact_for_stone(sess, sq_id):
        # Do not expose legacy random-slot/synthetic attributes for an
        # unknown id or an artifact not owned by the current player.
        return [("SEND", 37222, proto_schema.encode_by_id(37222, _build_stone_info_payload({}, sq_id)))]
    return [("SEND", 37222, proto_schema.encode_by_id(37222, _build_stone_info_payload(state, sq_id)))]


def _owns_2026_artifact_for_stone(sess: Any, sq_id: int) -> bool:
    pre = player_state.load_player(sess.uid)
    aw = _dict_ro(pre, "artifact_state")
    return str(sq_id) in {str(x) for x in _list_ro(aw, "owned")}


def _handle_17223_shenqi_stone_up(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Shenqi_Stone_Up", body) if body else {"sq_id": 1, "idx": "1#1", "type": 1, "level": 1}
    sq_id = int(req.get("sq_id", 1) or 1)
    idx_raw = str(req.get("idx", "1") or "1")
    slot = idx_raw.split("#", 1)[0] or "1"
    req_type = int(req.get("type", 1) or 1)
    inc_lv = max(1, min(10, int(req.get("level", 1) or 1)))

    def _mutate(st: dict[str, Any]) -> None:
        sq = _dict_rw(st, "shenqi")
        stones = _dict_rw(sq, "stones")
        sq_stones = _dict_rw(stones, str(sq_id))
        cur = sq_stones.get(slot)
        cur_lv = int(cur.get("lv", 1) or 1) if isinstance(cur, dict) else 0
        if cur_lv >= 20:
            return
        sq_stones[slot] = {"lv": min(20, cur_lv + inc_lv), "stone_uid": idx_raw}
        _refresh_sq_stone_attrs(sq_stones)
        player_state.recompute_all_powers(st, include_talents_poten=True)

    if not _owns_2026_artifact_for_stone(sess, sq_id):
        state = player_state.load_player(sess.uid)
    else:
        state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 37222, proto_schema.encode_by_id(37222, _build_stone_info_payload(state, sq_id, req_type=req_type, idx=idx_raw))),
        *_sync_power_packets(state),
    ]


def _handle_17224_shenqi_stone_cui(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Shenqi_Stone_Cui", body) if body else {"sq_id": 1, "cui_id": 1, "type": 1}
    sq_id = int(req.get("sq_id", 1) or 1)
    cui_id = int(req.get("cui_id", 1) or 1)
    req_type = int(req.get("type", 1) or 1)

    def _mutate(st: dict[str, Any]) -> None:
        sq = _dict_rw(st, "shenqi")
        _dict_rw(sq, "stone_cui")[str(sq_id)] = cui_id
        stones = _dict_rw(sq, "stones")
        sq_stones = _dict_rw(stones, str(sq_id))
        slot = str(cui_id)
        cur = sq_stones.get(slot)
        cur_lv = int(cur.get("lv", 1) or 1) if isinstance(cur, dict) else 1
        sq_stones[slot] = {"lv": min(20, cur_lv + 1), "cui_id": cui_id}
        _refresh_sq_stone_attrs(sq_stones)
        player_state.recompute_all_powers(st, include_talents_poten=True)

    if not _owns_2026_artifact_for_stone(sess, sq_id):
        state = player_state.load_player(sess.uid)
    else:
        state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 37222, proto_schema.encode_by_id(37222, _build_stone_info_payload(state, sq_id, req_type=req_type, cui_id=cui_id))),
        *_sync_power_packets(state),
    ]


def _handle_17226_shenqi_makestone_mask(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Shenqi_MakeStone_Mask", body) if body else {"sq_id": 1, "idx": 1, "stone_uid": "st_1", "type": 1}
    sq_id = int(req.get("sq_id", 1) or 1)
    idx = int(req.get("idx", 1) or 1)
    stone_uid = str(req.get("stone_uid", "") or "")
    op_type = int(req.get("type", 1) or 1)

    def _mutate(st: dict[str, Any]) -> None:
        sq = _dict_rw(st, "shenqi")
        stones = _dict_rw(sq, "stones")
        sq_stones = _dict_rw(stones, str(sq_id))
        if op_type == 1:
            sq_stones[str(idx)] = {"lv": 1, "stone_uid": stone_uid or f"st_{idx}"}
        elif op_type == 2:
            sq_stones.pop(str(idx), None)
        elif op_type == 3:
            sq_stones.clear()
        _refresh_sq_stone_attrs(sq_stones)
        player_state.recompute_all_powers(st, include_talents_poten=True)

    if not _owns_2026_artifact_for_stone(sess, sq_id):
        state = player_state.load_player(sess.uid)
    else:
        state = player_state.mutate_player(sess.uid, _mutate)
    score = _build_sq_data(state, sq_id)["score"]
    return [
        (
            "SEND",
            37226,
            proto_schema.encode_by_id(
                37226,
                {"sq_id": sq_id, "idx": idx, "stone_uid": stone_uid, "type": 0, "score": score},
            ),
        ),
        *_sync_power_packets(state),
    ]


def _handle_17228_shenqi_makestone_allup(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Shenqi_MakeStone_AllUp", body) if body else {"sq_id": 1, "uid_list": "1#st_1"}
    sq_id = int(req.get("sq_id", 1) or 1)
    uid_list_str = str(req.get("uid_list", "") or "")

    def _mutate(st: dict[str, Any]) -> None:
        sq = _dict_rw(st, "shenqi")
        stones = _dict_rw(sq, "stones")
        sq_stones = _dict_rw(stones, str(sq_id))
        for part in uid_list_str.split("_"):
            if "#" in part:
                k, suid = part.split("#", 1)
                sq_stones[k] = {"lv": 1, "stone_uid": suid}
        _refresh_sq_stone_attrs(sq_stones)
        player_state.recompute_all_powers(st, include_talents_poten=True)

    if not _owns_2026_artifact_for_stone(sess, sq_id):
        state = player_state.load_player(sess.uid)
    else:
        state = player_state.mutate_player(sess.uid, _mutate)
    sq_stones = _dict_ro(_dict_ro(_dict_ro(state, "shenqi"), "stones"), str(sq_id))
    stone_kv = [
        {"key": str(k), "value": str(v.get("stone_uid", ""))}
        for k, v in sq_stones.items()
        if k not in ("attrs", "attribute") and isinstance(v, dict)
    ]
    score = _build_sq_data(state, sq_id)["score"]
    return [
        ("SEND", 37225, proto_schema.encode_by_id(37225, {"sq_id": sq_id, "stone_info": stone_kv})),
        ("SEND", 37226, proto_schema.encode_by_id(37226, {"sq_id": sq_id, "idx": 1, "stone_uid": "", "type": 0 if not _owns_2026_artifact_for_stone(sess, sq_id) else 1, "score": score})),
        *_sync_power_packets(state),
    ]


def _handle_17229_shenqi_makestone_reset(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Shenqi_MakeStone_Reset", body) if body else {"uid": "st_1", "type": 1}
    uid = str(req.get("uid", "st_1") or "st_1")
    op_type = int(req.get("type", 1) or 1)

    def _mutate(st: dict[str, Any]) -> None:
        sq = _dict_rw(st, "shenqi")
        stones = _dict_rw(sq, "stones")
        for sq_map in stones.values():
            if isinstance(sq_map, dict):
                for k, v in list(sq_map.items()):
                    if k not in ("attrs", "attribute") and isinstance(v, dict) and v.get("stone_uid") == uid:
                        v["lv"] = 1
                _refresh_sq_stone_attrs(sq_map)
        player_state.recompute_all_powers(st, include_talents_poten=True)

    _stones = _dict_ro(_dict_ro(player_state.load_player(sess.uid), "shenqi"), "stones")
    reset_blocked = any(isinstance(v, dict) and str(k).isdigit() and not _owns_2026_artifact_for_stone(sess, int(k)) for k, v in _stones.items())
    if reset_blocked:
        state = player_state.load_player(sess.uid)
    else:
        state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 37229, proto_schema.encode_by_id(37229, {"success": 0 if reset_blocked else 1, "type": 0 if reset_blocked else op_type, "cid": "201000004"})),
        *_sync_power_packets(state),
    ]


def _handle_17231_shenqi_attr(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Shenqi_Attr", body) if body else {"sq_id": "1"}
    sq_id = int(req.get("sq_id", "1") or 1)
    state = player_state.load_player(sess.uid)
    if not _owns_2026_artifact_for_stone(sess, sq_id):
        # The old lookup accepted arbitrary legacy id 1 even with no owned
        # artifact. An empty attribute list is not malformed bonus data.
        return [("SEND", 37231, proto_schema.encode_by_id(37231, {"attr_list": [], "success": 0}))]
    sq_data = _build_sq_data(state, sq_id)
    lv = sq_data["level"]
    attr_list = [
        {"key": "1", "value": f"1001#{lv * 120}_1002#{lv * 12}_1003#{lv * 8}"},
        {"key": "2", "value": f"2001#{lv * 2}_2002#{lv * 2}"},
    ]
    return [("SEND", 37231, proto_schema.encode_by_id(37231, {"attr_list": attr_list, "success": 1}))]


def _handle_17232_shenqi_shenjue(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Shen_Qi_Shen_Jue", body) if body else {"shenqi_id": 1, "type": 1, "opt": 0}
    sq_id = int(req.get("shenqi_id", 1) or 1)
    op_type = int(req.get("type", 1) or 1)
    opt_val = int(req.get("opt", 0) or 0)
    if not _owns_2026_artifact_for_stone(sess, sq_id):
        # Preview, upgrade and refund are all bound to an owned artifact.
        # Do not reveal arbitrary legacy details or refund synthetic history.
        return [("SEND", 37232, proto_schema.encode_by_id(37232, {"shenqi_id": sq_id, "type": op_type, "id": 0, "cid": 0, "award": ""}))]
    granted: list[tuple[int, int]] = []
    award_str = ""

    if op_type not in (1, 2, 3):
        state = player_state.load_player(sess.uid)
        det = ((state.get("shenqi") or {}).get("details") or {}).get(str(sq_id)) or {}
        return [
            (
                "SEND",
                37232,
                proto_schema.encode_by_id(
                    37232,
                    {
                        "shenqi_id": sq_id,
                        "type": op_type,
                        "id": int(det.get("shenjue_id", 0) or 0),
                        "cid": int(det.get("shenjue_cid", 0) or 0),
                        "award": "",
                    },
                ),
            )
        ]

    # Client sends (type=2, opt=1) for read-only reset preview, and (type=2, opt=2) [or legacy type=3] to execute reset.
    is_reset_preview = (op_type == 2 and opt_val != 2)
    is_reset_exec = (op_type == 3) or (op_type == 2 and opt_val == 2)

    if is_reset_preview:
        state = player_state.load_player(sess.uid)
        det = ((state.get("shenqi") or {}).get("details") or {}).get(str(sq_id)) or {}
        sj_id = int(det.get("shenjue_id", 0) or 0)
        sj_cid = int(det.get("shenjue_cid", 0) or 0)
        spent = max(0, int(det.get("shenjue_spent", 0) or 0))
        award_str = f"200000002#{spent}" if spent > 0 else ""
        return [
            (
                "SEND",
                37232,
                proto_schema.encode_by_id(
                    37232,
                    {"shenqi_id": sq_id, "type": op_type, "id": sj_id, "cid": sj_cid, "award": award_str},
                ),
            )
        ]

    if is_reset_exec:
        st_pre = player_state.load_player(sess.uid)
        det_pre = ((st_pre.get("shenqi") or {}).get("details") or {}).get(str(sq_id)) or {}
        if int(det_pre.get("shenjue_id", 0) or 0) <= 0 and int(det_pre.get("shenjue_spent", 0) or 0) <= 0:
            return [
                (
                    "SEND",
                    37232,
                    proto_schema.encode_by_id(
                        37232,
                        {"shenqi_id": sq_id, "type": op_type, "id": 0, "cid": 0, "award": ""},
                    ),
                )
            ]

    def _mutate(st: dict[str, Any]) -> None:
        if not _owns_2026_artifact_for_stone(sess, sq_id):
            return
        sq = st.setdefault("shenqi", {})
        details = sq.setdefault("details", {})
        det = details.setdefault(str(sq_id), {})
        if is_reset_exec:
            spent = max(0, int(det.get("shenjue_spent", 0) or 0))
            det["shenjue_id"] = 0
            det["shenjue_cid"] = 0
            det["shenjue_spent"] = 0
            if spent > 0:
                granted.extend(_grant_awards(st, [[200000002, spent]]))
        elif op_type == 1:
            cur_sj = int(det.get("shenjue_id", 0) or 0)
            if cur_sj < 20 and player_state.modify_currency(st, 200000002, -5000):
                det["shenjue_id"] = cur_sj + 1
                det["shenjue_spent"] = max(0, int(det.get("shenjue_spent", 0) or 0)) + 5000
                det["shenjue_cid"] = int(opt_val or det.get("shenjue_cid", 1) or 1)
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    det = ((state.get("shenqi") or {}).get("details") or {}).get(str(sq_id)) or {}
    packets: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            37232,
            proto_schema.encode_by_id(
                37232,
                {
                    "shenqi_id": sq_id,
                    "type": op_type,
                    "id": int(det.get("shenjue_id", 0)),
                    "cid": int(det.get("shenjue_cid", 0)),
                    "award": "",
                },
            ),
        ),
        ("SEND", 37201, proto_schema.encode_by_id(37201, {"sqdatas": [_build_sq_data(state, sq_id)]})),
        *_sync_power_packets(state),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_17233_shenqi_link(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Shen_Qi_Link", body) if body else {"super_code": 1, "position": 1, "link_code": 2}
    super_code = int(req.get("super_code", 1) or 1)
    pos = int(req.get("position", 1) or 1)
    link_code = int(req.get("link_code", 0) or 0)
    if not _owns_2026_artifact_for_stone(sess, super_code):
        return []

    def _mutate(st: dict[str, Any]) -> None:
        if not _owns_2026_artifact_for_stone(sess, super_code):
            return
        sq = st.setdefault("shenqi", {})
        links = sq.setdefault("links", {})
        lk = links.setdefault(str(super_code), {"link_main": 0, "deputy": {}, "link_points": 0, "link_skill": 0})
        if pos == 1:
            lk["link_main"] = link_code
        else:
            dep = lk.setdefault("deputy", {})
            if link_code > 0:
                dep[str(pos)] = link_code
            else:
                dep.pop(str(pos), None)
            lk["link_deputy"] = "_".join(f"{k}#{v}" for k, v in sorted(dep.items()))
        lk["link_points"] = (1 if lk.get("link_main", 0) else 0) + len(lk.get("deputy") or {})
        lk["link_skill"] = 401001001 if lk["link_points"] > 0 else 0
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 37201, proto_schema.encode_by_id(37201, {"sqdatas": [_build_sq_data(state, super_code)]})),
        *_sync_power_packets(state),
    ]


# ---------- Wave 5B: Champion (135xx), Zhulu (165xx), WeiMian (195xx), Contest (197xx) ----------

FIGHT_TYPE_WORLDSPORTS = 407
FIGHT_TYPE_JIDAO = 426


def _champ_world_sports_zu(state: dict[str, Any]) -> list[dict[str, Any]]:
    role = state.get("role", {})
    my_pid = str(role.get("player_id", "100001")).replace("_", "")
    my_name = str(role.get("role_name", "本地道君")).replace("_", "")
    my_mes = f"{my_pid}_1_1_{my_name}_{role.get('level', 60)}_{role.get('head', 60001312)}_60100001"
    opp_mes = "rob1_1_1_蓬莱剑尊_65_60000016_60100001"
    form = {"leftmes": my_mes, "rigthmes": opp_mes, "dvdid": 1, "suc": 1, "video_id": "1"}
    return [{"tensa": [form], "tensb": [form], "tensc": [form]}]


def _handle_13501_champion_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    ch = state.get("champion") or {}
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    roles: list[dict[str, Any]] = [
        {
            "playid": str(role.get("player_id", "100001")).replace("_", ""),
            "playlevel": int(role.get("level", 60)),
            "name": str(role.get("role_name", "本地道君")),
            "cid": str(role.get("head", 60001312)),
            "rank": 1,
            "lovenum": len(ch.get("zans") or []),
            "state": 1,
        }
    ]
    for idx in range(2):
        rid, rob = robots[idx % len(robots)]
        roles.append(
            {
                "playid": f"rob{rid}",
                "playlevel": int(rob.get("lv", 60)),
                "name": str(rob.get("name", f"冠军对手{idx + 1}")),
                "cid": _robot_head_id(rob),
                "rank": idx + 2,
                "lovenum": 5 + idx,
                "state": 0,
            }
        )
    return [
        (
            "SEND",
            33501,
            proto_schema.encode_by_id(
                33501,
                {
                    "all_time": "86400",
                    "rank": "1",
                    "zan_num": len(ch.get("zans") or []),
                    "roles": roles,
                    "index": 1,
                    "is_pass": 1,
                },
            ),
        )
    ]


def _handle_13502_champion_game(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    combat = _role_combat(state)
    my_cids = [int(p.get("cid", 12010212)) for p in state.get("partners", [])[:5]]
    left = _wending_world_sports_info(
        str(role.get("player_id", "100001")),
        str(role.get("role_name", "本地道君")),
        str(role.get("head", 60001312)),
        int(role.get("level", 60)),
        combat,
        my_cids,
    )
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    rid, rob = robots[0]
    right = _wending_world_sports_info(
        f"rob{rid}",
        str(rob.get("name", "冠军对手")).replace("_", ""),
        _robot_head_id(rob),
        int(rob.get("lv", 60)),
        int(rob.get("capability", 150000)),
        list(_FALLBACK_ENEMY_POOL),
    )
    return [
        (
            "SEND",
            33502,
            proto_schema.encode_by_id(
                33502,
                {"is_enter": 1, "round": "1", "state": "2", "roles": [left, right], "video": 1},
            ),
        )
    ]


def _handle_13503_champion_guess(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    combat = _role_combat(state)
    my_cids = [int(p.get("cid", 12010212)) for p in state.get("partners", [])[:5]]
    left = _wending_world_sports_info(
        str(role.get("player_id", "100001")),
        str(role.get("role_name", "本地道君")),
        str(role.get("head", 60001312)),
        int(role.get("level", 60)),
        combat,
        my_cids,
    )
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    rid, rob = robots[1 % len(robots)]
    right = _wending_world_sports_info(
        f"rob{rid}",
        str(rob.get("name", "强敌")).replace("_", ""),
        _robot_head_id(rob),
        int(rob.get("lv", 60)),
        int(rob.get("capability", 150000)),
        list(_FALLBACK_ENEMY_POOL),
    )
    bets = list((state.get("champion") or {}).get("bets") or [])
    last_bet = bets[-1] if bets else {}
    return [
        (
            "SEND",
            33503,
            proto_schema.encode_by_id(
                33503,
                {
                    "is_quiz": 1 if bets else 0,
                    "bet": int(last_bet.get("num", 0)),
                    "state": "1",
                    "roles": [left, right],
                    "video": 1,
                    "quiz_cion": 1000,
                    "bet_num": f"100_{int(last_bet.get('num', 50))}",
                },
            ),
        )
    ]


def _handle_13504_champion_64qiang(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    infos = _champ_world_sports_zu(state)
    return [("SEND", 33504, proto_schema.encode_by_id(33504, {"last_group": infos[0], "infos": infos, "is_data": 1}))]


def _handle_13505_champion_zan(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Champion_Zan", body) if body else {"player_id": "rob_1"}
    pid = str(req.get("player_id", "rob_1") or "rob_1")

    def _mutate(st: dict[str, Any]) -> None:
        zans = st.setdefault("champion", {}).setdefault("zans", [])
        if pid not in zans:
            zans.append(pid)

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 33505, proto_schema.encode_by_id(33505, {"player_id": pid}))]


def _handle_13506_champion_record(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Champion_Record", body) if body else {"type": 1}
    rec_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    my_pid = str(role.get("player_id", "100001")).replace("_", "")
    my_head = str(role.get("head", 60001312))
    my_frame = str(role.get("head_frame", 60100001))
    my_name = str(role.get("role_name", "本地道君")).replace("_", "")
    # Client ChampionRecordItem.onDataChanged splits leftmes/rigthmes into 4 segments: [player_id, head, head_frame, name]
    my_mes = f"{my_pid}_{my_head}_{my_frame}_{my_name}"
    opp_mes = "rob1_60000016_60100001_蓬莱剑尊"
    bets = list((state.get("champion") or {}).get("bets") or [])
    ch_recs = list((state.get("champion") or {}).get("records") or [])
    videos = state.get("battle_videos") or {}
    latest_vid = str(list(videos.keys())[-1]) if videos else ""
    last_vid = ""
    for cr in ch_recs:
        cand = str((cr or {}).get("video_id") or "")
        if cand and cand in videos:
            last_vid = cand
            break
    if not last_vid:
        last_vid = latest_vid or (str((ch_recs[0] or {}).get("video_id") or "") if ch_recs else "")
    infos: list[dict[str, Any]] = []
    for idx, b in enumerate(bets or [{"num": 100}]):
        b_vid = str(b.get("video_id") or "")
        resolved_vid = b_vid if (b_vid and b_vid in videos) else last_vid
        infos.append(
            {
                "leftmes": my_mes,
                "rigthmes": opp_mes,
                "time": str(min(12, idx + 1)),
                "result": 1 if int(b.get("won", 1) or 0) == 1 else 0,
                "dvdid": resolved_vid,
                "itemnum": int(b.get("num", 100)),
                "video_id": resolved_vid,
            }
        )
    return [("SEND", 33506, proto_schema.encode_by_id(33506, {"type": rec_type, "infos": infos}))]


def _handle_13507_champion_barrage(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    barrages = list((state.get("champion") or {}).get("barrages") or ["加油!", "太强了!"])
    return [("SEND", 33507, proto_schema.encode_by_id(33507, {"have": 1, "barrage": barrages}))]


def _handle_13508_champion_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Champion_Send", body) if body else {"txt": "冲呀"}
    txt = str(req.get("txt", "冲呀") or "冲呀")

    def _mutate(st: dict[str, Any]) -> None:
        barrages = st.setdefault("champion", {}).setdefault("barrages", [])
        barrages.append(txt)
        del barrages[:-20]

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 33508, proto_schema.encode_by_id(33508, {"txt": txt}))]


def _handle_13511_champion_into(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Champion_Into", body) if body else {}
    pid = str(req.get("player_id", "") or "").strip()
    num = max(0, min(1000, int(req.get("num", 0) or 0)))
    ok = [0]
    granted: list[tuple[int, int]] = []
    wm_guess = (config_loader.get_table("worldmatchesConfig") or {}).get("guess") or {}
    odds_min = float(wm_guess.get("odds_min", 1.5) or 1.5)
    guess_coins = max(10, int(wm_guess.get("coins", 60) or 60))

    def _mutate(st: dict[str, Any]) -> None:
        if num <= 0 or not pid:
            return
        player_state.ensure_welfare_period_resets(st)
        ch = st.setdefault("champion", {})
        today_str = time.strftime("%Y-%m-%d", time.localtime())
        if ch.get("bet_date") != today_str:
            ch["bet_date"] = today_str
            ch["bet_count_today"] = 0
        if int(ch.get("bet_count_today", 0) or 0) >= 1:
            return
        raw_my_pid = str((st.get("role") or {}).get("player_id", "100001"))
        my_pid = raw_my_pid.replace("_", "")
        robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
        valid_pids = {raw_my_pid, my_pid, "rob1"} | {f"rob{rid}" for rid, _ in robots[:8]}
        if pid not in valid_pids:
            return
        cost = min(10000, num * 10)
        if not player_state.modify_currency(st, 200000002, -cost):
            return
        ch["bet_count_today"] = int(ch.get("bet_count_today", 0) or 0) + 1
        bets = ch.setdefault("bets", [])
        won = pid in (raw_my_pid, my_pid)
        payout_silver = int(round(cost * odds_min)) if won else 0
        payout_coins = max(10, int(round(guess_coins * (num / 100.0))))
        if won:
            granted.extend(_grant_awards(st, [[200000002, payout_silver], [200000013, payout_coins]]))
        else:
            granted.extend(_grant_awards(st, [[200000013, max(10, payout_coins // 2)]]))
        champ_fight = battle_engine.solve_generic_battle(
            st,
            enemy_cids=_build_pvp_opponent_squad(f"champ_{pid}_{len(bets)}", opp_power=_role_combat(st), count=5),
            fight_type=FIGHT_TYPE_ARENA,
            battle_id=FIGHT_TYPE_ARENA * 1_000_000 + 3511,
            rname="蓬莱剑尊",
            awards=[],
            enemy_scale=0.65 if won else 1.25,
        )
        champ_vid = battle_engine.record_battle_video(st, champ_fight)
        ch_recs = ch.setdefault("records", [])
        ch_recs.insert(0, {"type": "champion", "video_id": champ_vid, "player_id": pid, "time": int(time.time())})
        del ch_recs[20:]
        bets.append({"player_id": pid, "num": num, "won": 1 if won else 0, "payout": payout_silver, "video_id": champ_vid})
        del bets[:-20]
        ok[0] = 1

    state = player_state.mutate_player(sess.uid, _mutate)
    total_bet = sum(int(b.get("num", 0)) for b in (state.get("champion") or {}).get("bets") or [])
    pkts: list[tuple[str, int, bytes]] = [
        ("SEND", 33511, proto_schema.encode_by_id(33511, {"success": ok[0], "num": num if ok[0] else 0, "player_id": pid})),
        ("SEND", 33509, proto_schema.encode_by_id(33509, {"bet_num": f"{total_bet}_100"})),
    ]
    if granted:
        pkts.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        pkts.extend(_sync_packets(state))
    return pkts


# ---------- 165xx 群雄逐鹿 ----------

def _handle_16500_zhulu_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    ch = state.get("champion") or {}
    my_hurt = max(10000, int(ch.get("zhulu_hurt", 10000) or 10000))
    opp_hurt = max(9000, int(my_hurt * 0.85))
    clean_rname = str(role.get("role_name", "本地道君") or "本地道君").replace("_", "")
    show_list = [
        {"key": "1", "value": f"{clean_rname}_{my_hurt}"},
        {"key": "2", "value": f"昆仑仙尊_{opp_hurt}"},
    ]
    return [
        (
            "SEND",
            36500,
            proto_schema.encode_by_id(
                36500,
                {
                    "num1": my_hurt,
                    "num2": opp_hurt,
                    "show_list": show_list,
                    "our": 1,
                    "end_timer": str(int(time.time()) + 86400),
                    "server_list": "1_2",
                    "result": "1",
                },
            ),
        )
    ]


def _handle_16501_zhulu_role_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Zhulu_Role_Info", body) if body else {"msg": 1}
    msg_flag = int(req.get("msg", 1) or 1)
    state = player_state.load_player(sess.uid)
    fight_dict: dict[str, Any] | None = None
    granted: list[tuple[int, int]] = []
    if msg_flag == 2:
        today_str = time.strftime("%Y-%m-%d", time.localtime())
        ch_pre = state.get("champion") or {}
        used_pre = int(ch_pre.get("zhulu_fights_today", 0) or 0) if ch_pre.get("zhulu_date") == today_str else 0
        if used_pre < 5:
            zhulu_aw = _resolve_rank_tier_awards(
                "worldmatchesConfig", 4, scale=0.06, fallback=[[200000002, 14000], [200000013, 200]]
            )
            fight_dict = battle_engine.solve_generic_battle(
                state,
                enemy_cids=_build_pvp_opponent_squad(f"zhulu_{used_pre}_{today_str}", opp_power=_role_combat(state), count=5),
                fight_type=FIGHT_TYPE_WORLDSPORTS,
                battle_id=FIGHT_TYPE_WORLDSPORTS * 1_000_000 + 6501 + used_pre,
                rname="群雄逐鹿交锋",
                awards=zhulu_aw,
                enemy_scale=0.65,
            )
            battle_dmg = sum(
                max(0, int(str(hv.get("value", "0")).split("_")[0] or 0))
                for hv in (fight_dict.get("hurt_value") or [])
                if isinstance(hv, dict) and str(hv.get("key", "")).isdigit() and int(hv["key"]) < 10
            )
            battle_dmg = max(5000, battle_dmg)

            def _mutate(st: dict[str, Any]) -> None:
                ch = st.setdefault("champion", {})
                if ch.get("zhulu_date") != today_str:
                    ch["zhulu_date"] = today_str
                    ch["zhulu_fights_today"] = 0
                if int(ch.get("zhulu_fights_today", 0) or 0) >= 5:
                    return
                ch["zhulu_fights_today"] = int(ch.get("zhulu_fights_today", 0) or 0) + 1
                ch["zhulu_hurt"] = int(ch.get("zhulu_hurt", 0) or 0) + battle_dmg
                ch["zhulu_last_hurt"] = battle_dmg
                vid = battle_engine.record_battle_video(st, fight_dict)
                ch.setdefault("records", []).insert(0, {"type": "zhulu", "video_id": vid, "result": fight_dict["result"]})
                del ch["records"][20:]
                if int(fight_dict.get("result", 0)) == 1:
                    granted.extend(_grant_awards(st, zhulu_aw))

            state = player_state.mutate_player(sess.uid, _mutate)

    pid = str((state.get("role") or {}).get("player_id", "100001"))
    rname = str((state.get("role") or {}).get("role_name", "本地道君"))
    ch_now = state.get("champion") or {}
    my_hurt = max(50000, int(ch_now.get("zhulu_hurt", 50000) or 50000))
    last_hurt = max(10000, int(ch_now.get("zhulu_last_hurt", my_hurt) or my_hurt))
    opp_hurt = max(45000, int(my_hurt * 0.85))
    packets: list[tuple[str, int, bytes]] = []
    if fight_dict is not None:
        packets.append(("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)))
    packets.append(
        (
            "SEND",
            36501,
            proto_schema.encode_by_id(
                36501,
                {
                    "army_list1": [{"key": pid, "value": f"{rname}_{my_hurt}"}],
                    "army_list2": [{"key": "rob1", "value": f"蓬莱剑尊_{opp_hurt}"}],
                    "hurt1": str(my_hurt),
                    "hurt2": str(opp_hurt),
                    "win": 1 if my_hurt >= opp_hurt else 0,
                    "id1": pid,
                    "id2": "rob1",
                    "top_player": pid,
                    "hurt_role": str(my_hurt),
                    "hurt_now": str(last_hurt),
                },
            ),
        )
    )
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_16502_zhulu_role_list(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Zhulu_Role_List", body) if body else {"type": 1}
    req_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    combat = _role_combat(state)
    rlist: list[dict[str, Any]] = [
        {
            "index": 1,
            "head": str(role.get("head", 60001312)),
            "name": str(role.get("role_name", "本地道君")),
            "params": str(combat),
            "player_id": str(role.get("player_id", "100001")),
        }
    ]
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    for idx in range(3):
        rk, rv = robots[idx % len(robots)]
        rlist.append(
            {
                "index": idx + 2,
                "head": _robot_head_id(rv),
                "name": str(rv.get("name", f"逐鹿群雄{idx + 1}")),
                "params": str(rv.get("capability", 100000)),
                "player_id": f"rob_{rk}",
            }
        )
    return [("SEND", 36502, proto_schema.encode_by_id(36502, {"type": req_type, "role_list": rlist}))]


def _handle_16503_zhulu_zan(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Zhulu_Zan", body) if body else {"player_id": "rob_1"}
    pid = str(req.get("player_id", "rob_1") or "rob_1")
    ro = _load_pvp_readonly_view(sess.uid)
    ro_ch = ro.get("champion") if isinstance(ro.get("champion"), dict) else {}
    ro_zans = ro_ch.get("zans") if isinstance(ro_ch.get("zans"), list) else []
    if pid in ro_zans or len(ro_zans) >= 50:
        return [("SEND", 36503, proto_schema.encode_by_id(36503, {"player_id": pid}))]

    def _mutate(st: dict[str, Any]) -> None:
        ch = st.get("champion")
        if not isinstance(ch, dict):
            ch = {}
            st["champion"] = ch
        zans = ch.get("zans")
        if not isinstance(zans, list):
            zans = []
            ch["zans"] = zans
        if pid not in zans and len(zans) < 50:
            zans.append(pid)
            ch["zans"] = zans[-50:]

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 36503, proto_schema.encode_by_id(36503, {"player_id": pid}))]


def _handle_16505_zhulu_gift_get(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    ro = _load_pvp_readonly_view(sess.uid)
    ro_ch = ro.get("champion") if isinstance(ro.get("champion"), dict) else {}
    if int(ro_ch.get("zhulu_gifts_claimed_today", 0) or 0) >= 1:
        return [
            (
                "SEND",
                36505,
                proto_schema.encode_by_id(
                    36505,
                    {"num": 1, "gift_list": [{"key": "gift_1", "value": "200000003#50"}]},
                ),
            )
        ]

    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        ch = st.get("champion")
        if not isinstance(ch, dict):
            ch = {}
            st["champion"] = ch
        today_cnt = int(ch.get("zhulu_gifts_claimed_today", 0) or 0)
        if today_cnt >= 1:
            return
        ch["zhulu_gifts_claimed_today"] = today_cnt + 1
        ch["zhulu_gifts_claimed"] = int(ch.get("zhulu_gifts_claimed", 0) or 0) + 1
        sbm_w = (config_loader.get_table("serviceBoxMatchConfig") or {}).get("worship_award") or [[200000022, 50]]
        granted.extend(_grant_awards(st, list(sbm_w) + [[200000003, 50]]))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            36505,
            proto_schema.encode_by_id(
                36505,
                {"num": 1, "gift_list": [{"key": "gift_1", "value": "200000003#50"}]},
            ),
        )
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_16506_zhulu_gift_list(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Zhulu_Gift_List", body) if body else {"gift_id": "gift_1"}
    gid = str(req.get("gift_id", "gift_1") or "gift_1")
    state = player_state.load_player(sess.uid)
    rname = str((state.get("role") or {}).get("role_name", "本地道君"))
    return [
        (
            "SEND",
            36506,
            proto_schema.encode_by_id(
                36506,
                {"gift_id": gid, "infos": [{"key": rname, "value": "200000003#50"}], "id": 1, "send_player": rname},
            ),
        )
    ]


# ---------- 195xx 位面战 ----------

def _build_weimian_enter(state: dict[str, Any]) -> dict[str, Any]:
    role = _dict_ro(state, "role")
    ch = _dict_ro(state, "champion")
    combat = _role_combat(state)
    raw_partners = state.get("partners") if isinstance(state.get("partners"), list) else []
    my_mes = {
        "name": str(role.get("role_name", "本地道君")),
        "be_challenged_time": 0,
        "challenge_time": int(ch.get("weimian_challenges", 0)),
        "combat": combat,
        "sum_match_time": 1,
        "win_match_time": 1,
        "num": int(ch.get("weimian_rank", 50)),
        "zz_name": "山海仙宗",
        "partner_Info": list(raw_partners[:5]),
        "playerid": str(role.get("player_id", "100001")),
        "guildid": "1001",
        "modid": 12010205,
        "zz_rank": 1,
        "area": 1,
        "head": str(role.get("head", 60001312)),
        "suc_time": int(ch.get("weimian_wins", 0)),
        "power": str(combat),
    }
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    rk, rv = robots[0]
    opp_power = int(rv.get("capability", 120000))
    opp_partners = _robot_partner_infos(rk, rv, 5)
    opp_modid = int(opp_partners[0]["cid"]) if opp_partners and str(opp_partners[0].get("cid", "")).isdigit() else 12010105
    opp_mes = {
        "name": str(rv.get("name", "位面领主")),
        "be_challenged_time": 0,
        "challenge_time": 0,
        "combat": opp_power,
        "sum_match_time": 1,
        "win_match_time": 0,
        "num": 49,
        "zz_name": "天外魔宗",
        "partner_Info": opp_partners,
        "playerid": f"rob_{rk}",
        "guildid": "2001",
        "modid": opp_modid,
        "zz_rank": 2,
        "area": 2,
        "head": _robot_head_id(rv),
        "suc_time": 0,
        "power": str(opp_power),
    }
    return {
        "dur_time": 86400,
        "df_weimain_mes": [opp_mes],
        "left_time": 86400,
        "flag": 1,
        "guild_rank": 1,
        "wf_weimain_mes": [my_mes],
        "df_guild_Mes": {"num": 2, "sum_match_time": 1, "win_match_time": 0, "zz_name": "天外魔宗", "combat": opp_power, "power": str(opp_power)},
        "wf_guild_Mes": {"num": 1, "sum_match_time": 1, "win_match_time": 1, "zz_name": "山海仙宗", "combat": combat, "power": str(combat)},
        "next_time": 86400,
        "first": 1,
    }


def _handle_19501_weimian_enter(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 39501, proto_schema.encode_by_id(39501, _build_weimian_enter(state)))]


def _handle_19502_weimian_signup(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    player_state.mutate_player(sess.uid, lambda st: _dict_rw(st, "champion").__setitem__("weimian_signed", 1))
    return [("SEND", 39502, proto_schema.encode_by_id(39502, {"suc": 1}))]


def _handle_19503_weimian_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_WeiMian_Challenge", body) if body else {"id": "rob_1"}
    target_id = str(req.get("id", "rob_1") or "rob_1")
    state = player_state.load_player(sess.uid)
    today_str = time.strftime("%Y-%m-%d", time.localtime())
    ch_pre = _dict_ro(state, "champion")
    used_pre = int(ch_pre.get("weimian_today_fights", 0) or 0) if ch_pre.get("weimian_date") == today_str else 0
    if used_pre >= 5:
        return [("SEND", 39501, proto_schema.encode_by_id(39501, _build_weimian_enter(state)))]
    wm_cfg = config_loader.get_table("worldmatchesConfig") or {}
    wm_rank_aw = (wm_cfg.get("awards_rank") or {}).get("5-8") or [[200000013, 3600], [200000002, 140000]]
    raw_awards = [[int(p[0]), max(1, int(p[1]) // 8)] for p in wm_rank_aw if isinstance(p, list) and len(p) >= 2] + [[200000003, 50]]
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pvp_opponent_squad(f"weimian_{target_id}_{used_pre}", opp_power=_role_combat(state), count=5),
        fight_type=FIGHT_TYPE_WEIMIAN,
        battle_id=FIGHT_TYPE_WEIMIAN * 1_000_000 + 9503,
        rname="位面战交锋",
        awards=raw_awards,
        enemy_scale=0.65,
    )

    granted: list[tuple[int, int]] = []
    fought = [False]

    def _mutate(st: dict[str, Any]) -> None:
        ch = _dict_rw(st, "champion")
        if ch.get("weimian_date") != today_str:
            ch["weimian_date"] = today_str
            ch["weimian_today_fights"] = 0
        if int(ch.get("weimian_today_fights", 0) or 0) >= 5:
            return
        fought[0] = True
        ch["weimian_today_fights"] = int(ch.get("weimian_today_fights", 0) or 0) + 1
        vid = battle_engine.record_battle_video(st, fight_dict)
        ch["weimian_challenges"] = int(ch.get("weimian_challenges", 0) or 0) + 1
        if int(fight_dict.get("result", 0)) == 1:
            ch["weimian_wins"] = int(ch.get("weimian_wins", 0) or 0) + 1
            ch["weimian_rank"] = max(1, int(ch.get("weimian_rank", 50) or 50) - 2)
            granted.extend(_grant_awards(st, raw_awards))
        recs = ch.get("records")
        if not isinstance(recs, list):
            recs = []
            ch["records"] = recs
        recs.insert(0, {"type": "weimian", "target": target_id, "video_id": vid, "result": fight_dict["result"]})
        del recs[20:]

    state = player_state.mutate_player(sess.uid, _mutate)
    if not fought[0]:
        return [("SEND", 39501, proto_schema.encode_by_id(39501, _build_weimian_enter(state)))]
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 39501, proto_schema.encode_by_id(39501, _build_weimian_enter(state))),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _format_weimian_camp_str(
    raw: Any,
    *,
    win: int,
    server_id: int,
    guild_name: str,
    leader_name: str,
    power: int,
    record_txt: str,
    score_txt: str,
) -> str:
    """Format WeiMianBattleRecordWindow camp string with 9 '#'-separated segments (r[0]..r[8])."""
    text = str(raw or "").strip()
    parts = text.split("#") if text else []
    if len(parts) >= 9 and parts[4].isdigit():
        return "#".join(parts[:9])
    g_safe = str(guild_name or "山海仙宗").replace("#", "").replace("_", "")
    l_safe = (
        text.replace("#", "").replace("_", "")
        if text and len(parts) < 4
        else str(leader_name or "本地道君").replace("#", "").replace("_", "")
    )
    return f"{int(win)}#{int(server_id)}#{g_safe}#{l_safe}#{max(10000, int(power))}#{record_txt}#{score_txt}#1#0"


def _handle_19505_weimian_record(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_WeiMian_Record", body) if body else {"type": 1}
    req_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    role = _dict_ro(state, "role")
    rname = str(role.get("role_name") or role.get("name") or "本地道君").replace("#", "").replace("_", "")
    guild_name = str(_dict_ro(state, "guild").get("name") or "山海仙宗").replace("#", "").replace("_", "")
    power = max(10000, int(role.get("power", 500000) or 500000))
    opp_power = max(10000, int(power * 0.85))
    wm = _dict_ro(state, "weimian")
    recs = wm.get(f"records_{req_type}") or wm.get("records") or []
    today_label = time.strftime("%Y-%m-%d")
    if recs and isinstance(recs, list) and isinstance(recs[0], dict):
        camp1 = [
            _format_weimian_camp_str(
                r.get("camp1", rname),
                win=int(r.get("win", 1)),
                server_id=int(role.get("server_id", 1) or 1),
                guild_name=guild_name,
                leader_name=rname,
                power=power,
                record_txt="3胜0负",
                score_txt="积分:120",
            )
            for r in recs[:10]
        ]
        camp2 = [
            _format_weimian_camp_str(
                r.get("camp2", "天外魔宗"),
                win=0 if int(r.get("win", 1)) == 1 else 1,
                server_id=2,
                guild_name="天外魔宗" if req_type == 1 else "域外仙盟",
                leader_name="玄阴魔尊",
                power=opp_power,
                record_txt="0胜3负",
                score_txt="积分:80",
            )
            for r in recs[:10]
        ]
        times = [
            (
                str(r.get("round", req_type))
                if ("#" in str(r.get("round", "")) or req_type != 1)
                else f"{r.get('round', req_type)}#{today_label}"
            )
            for r in recs[:10]
        ]
    else:
        camp1 = [
            _format_weimian_camp_str(
                "",
                win=1,
                server_id=int(role.get("server_id", 1) or 1),
                guild_name=guild_name,
                leader_name=rname,
                power=power,
                record_txt="3胜0负",
                score_txt="积分:120",
            )
        ]
        camp2 = [
            _format_weimian_camp_str(
                "",
                win=0,
                server_id=2,
                guild_name="天外魔宗" if req_type == 1 else "域外仙盟",
                leader_name="玄阴魔尊",
                power=opp_power,
                record_txt="0胜3负",
                score_txt="积分:80",
            )
        ]
        times = [f"{req_type}#{today_label}" if req_type == 1 else str(req_type)]
    return [("SEND", 39505, proto_schema.encode_by_id(39505, {"camp1": camp1, "camp2": camp2, "times": times}))]


def _handle_19506_weimian_record_rank(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_WeiMian_Record_Rank", body) if body else {"times": 1}
    times = max(1, int(req.get("times", 1) or 1))
    state = player_state.load_player(sess.uid)
    role = _dict_ro(state, "role")
    wm = _dict_ro(state, "weimian")
    score = int(_dict_ro(wm, "round_scores").get(str(times), 100 + times * 10))
    rname = str(role.get("role_name") or role.get("name") or "本地道君").replace("#", "").replace("_", "")
    head = str(role.get("head", 60001312) or 60001312).replace("#", "").replace("_", "")
    power = max(10000, int(role.get("power", 500000) or 500000))
    opp_power = max(10000, int(power * 0.85))
    opp_score = max(10, score - 20)
    infos = (
        f"1#{head}#{rname}#{power}#3胜0负#{score}"
        f"_2#60001312#玄阴魔尊#{opp_power}#1胜2负#{opp_score}"
    )
    return [("SEND", 39506, proto_schema.encode_by_id(39506, {"infos": infos}))]


def _handle_19507_weimian_preview(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_WeiMian_Preview", body) if body else {"type": 1}
    state = player_state.load_player(sess.uid)
    guild_name = str(_dict_ro(state, "guild").get("name") or "").replace("#", "") or "山海仙宗"
    my_name = str(_dict_ro(state, "role").get("role_name") or "本地道君").replace("#", "")
    return [("SEND", 39507, proto_schema.encode_by_id(39507, {"type": int(req.get("type", 1) or 1), "infos": [f"1#{guild_name}#{my_name}"]}))]


def _handle_19508_weimian_report(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_WeiMian_Peport", body) if body else {"type": 1, "page": 1}
    state = player_state.load_player(sess.uid)
    rname = str(_dict_ro(state, "role").get("role_name", "本地道君"))
    raw_recs = _dict_ro(state, "champion").get("records")
    recs = [r for r in raw_recs if isinstance(r, dict) and r.get("type") == "weimian"] if isinstance(raw_recs, list) else []
    vids = []
    for r in recs[:5]:
        vids.append(
            {
                "videoid": str(r.get("video_id", "1")),
                "thumb": 1,
                "playvideo": 1,
                "sharenum": 0,
                "lereports": rname,
                "round": 5,
                "timer": int(time.time()),
                "challgetype": FIGHT_TYPE_WEIMIAN,
                "rireports": str(r.get("target", "位面领主")),
            }
        )
    return [
        (
            "SEND",
            39508,
            proto_schema.encode_by_id(
                39508,
                {"video": vids, "camp1": [rname], "camp2": ["天外魔宗"], "time": [int(time.time())], "type": int(req.get("type", 1) or 1)},
            ),
        )
    ]


# ---------- 197xx 跨服争霸 ----------

def _handle_19701_contest_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Contest_Info", body) if body else {"type": 1}
    req_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    ch = state.get("champion") or {}
    role = state.get("role", {})
    combat = _role_combat(state)
    my_rank = int(ch.get(f"contest_rank_{req_type}", ch.get("contest_rank", 50)) or 50)
    team_partners = [p for p in state.get("partners", []) if int(p.get("is_team", 0)) in (req_type, 1)] or list(state.get("partners", []))
    team_info = [
        {
            "rank": 1,
            "combat": combat,
            "rolename": str(role.get("role_name", "本地道君")),
            "modelid": str((team_partners[0].get("cid") if team_partners else None) or "12010205"),
            "role_list": [str(p.get("cid", 12010212)) for p in team_partners[:3]],
            "props": [{"key": "1001", "value": combat}],
        }
    ]
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    for idx, (rk, rv) in enumerate(robots[:4]):
        rpwr = int(rv.get("capability", max(20000, combat - (idx + 1) * 8000)) or 50000)
        rcids = _build_pvp_opponent_squad(f"contest_t_{req_type}_{rk}", opp_power=rpwr, count=3)
        team_info.append(
            {
                "rank": idx + 2,
                "combat": rpwr,
                "rolename": str(rv.get("name", f"跨服仙尊{idx + 1}")),
                "modelid": str(rcids[0]),
                "role_list": [str(c) for c in rcids[:3]],
                "props": [{"key": "1001", "value": rpwr}],
            }
        )
    team_info.sort(key=lambda x: -int(x.get("combat", 0)))
    for i_rk, row in enumerate(team_info, 1):
        row["rank"] = i_rk
    return [
        (
            "SEND",
            39701,
            proto_schema.encode_by_id(
                39701,
                {"my_rank": my_rank, "old_rank": my_rank, "team_info": team_info, "can_set": 1, "star_time": int(time.time()), "show_rank": str(my_rank)},
            ),
        )
    ]


def _handle_19702_contest_fight_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Contest_Fight_Info", body) if body else {"type": 1}
    req_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    my_pid = str(role.get("player_id", "100001")).replace("_", "")
    rname = str(role.get("role_name", "本地道君")).replace("_", "")
    my_head = str(role.get("head", 60001312)).replace("_", "")
    my_frame = str(role.get("head_frame", 60100001) or 60100001).replace("_", "")
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    now = int(time.time())
    infos = []
    for idx in range(min(3, max(1, len(robots)))):
        rk, rv = robots[idx]
        opp_name = str(rv.get("name", f"蓬莱仙宗{idx + 1}")).replace("_", "")
        opp_head = _robot_head_id(rv)
        star_type = (idx % 3) + 1
        left_str = (
            f"{my_pid}_{rname}_{my_head}_{my_frame}_{star_type}_1"
            if idx == 0
            else f"rob100{idx}_昆仑仙宗{idx}_{opp_head}_60100001_{star_type}_1"
        )
        right_str = f"rob{rk}_{opp_name}_{opp_head}_60100001_{star_type}_2"
        infos.append(
            {
                "record_id": idx + 1,
                "left_info": left_str,
                "right_info": right_str,
                "state": 1,
                "type": str(req_type),
                "timer": now - idx * 300,
            }
        )
    return [("SEND", 39702, proto_schema.encode_by_id(39702, {"type": req_type, "infos": infos}))]


def _handle_19703_contest_team_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Contest_Team_Info", body) if body else {"index": 1}
    idx = max(1, int(req.get("index", 1) or 1))
    state = player_state.load_player(sess.uid)
    saved = ((state.get("champion") or {}).get("contest_teams") or {}).get(str(idx))
    role_list = list(saved or [str(p.get("uid", "p_1001")) for p in state.get("partners", [])[:5]])
    team_kv = [{"key": str(i + 1), "value": str(u)} for i, u in enumerate(role_list)]
    return [
        (
            "SEND",
            39703,
            proto_schema.encode_by_id(
                39703,
                {"index": idx, "team_list": team_kv, "combat": _role_combat(state), "role_list": role_list},
            ),
        )
    ]


def _handle_19704_contest_team_change(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Contest_Team_Change", body) if body else {"index": 1, "team_list": []}
    idx = max(1, int(req.get("index", 1) or 1))
    tlist = [str(x) for x in (req.get("team_list") or [])]

    def _mutate(st: dict[str, Any]) -> None:
        ct = st.setdefault("champion", {}).setdefault("contest_teams", {})
        ct[str(idx)] = tlist

    state = player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 39704, proto_schema.encode_by_id(39704, {"suc": 1, "combat": _role_combat(state)}))]


def _handle_19705_contest_16_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Contest_16_Info", body) if body else {"type": 1}
    req_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    groups = _champ_world_sports_zu(state)
    return [("SEND", 39705, proto_schema.encode_by_id(39705, {"type": req_type, "groups": groups, "lastgroup": groups[0]}))]


def _handle_19706_contest_rank(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Contest_Rank", body) if body else {"type": 1}
    req_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    combat = _role_combat(state)
    guild_name = str((state.get("guild") or {}).get("name") or "山海仙宗")
    my_rank = {
        "rank": int((state.get("champion") or {}).get("contest_rank", 50) or 50),
        "cid": int(role.get("head", 60001312)),
        "guildd": "1001",
        "guildname": guild_name,
        "leader": str(role.get("role_name", "本地道君")),
        "power": str(combat),
        "cost": 100,
        "team": 1,
    }
    ranks = [my_rank]
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    guild_names = ("昆仑仙宗", "蓬莱仙阁", "瑶池圣地", "太虚神殿")
    for idx, (rk, rv) in enumerate(robots[:4]):
        rpwr = int(rv.get("capability", combat + (4 - idx) * 20000) or 100000)
        ranks.append(
            {
                "rank": idx + 1,
                "cid": int(_robot_head_id(rv)),
                "guildd": str(2001 + idx),
                "guildname": guild_names[idx % len(guild_names)],
                "leader": str(rv.get("name", f"仙尊{idx + 1}")),
                "power": str(rpwr),
                "cost": 200 - idx * 20,
                "team": 1,
            }
        )
    ranks.sort(key=lambda r: -int(r.get("power", 0)))
    for i_rk, row in enumerate(ranks, 1):
        row["rank"] = i_rk
    return [("SEND", 39706, proto_schema.encode_by_id(39706, {"type": req_type, "ranks": ranks, "myRank": my_rank}))]


def _handle_19707_contest_video(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Contest_Video", body) if body else {"video_id": "1"}
    vid = str(req.get("video_id", "1") or "1")
    state = player_state.load_player(sess.uid)
    saved_fight = (state.get("battle_videos") or {}).get(vid)
    if isinstance(saved_fight, dict) and saved_fight.get("wave_infos"):
        fight_dict = saved_fight
    else:
        det_seed = sum(ord(ch) * (i + 1) for i, ch in enumerate(vid)) + FIGHT_TYPE_JIDAO * 131
        fight_dict = battle_engine.solve_generic_battle(
            state,
            enemy_cids=_build_pvp_opponent_squad(f"contest_vid_{vid}", opp_power=_role_combat(state), count=5),
            fight_type=FIGHT_TYPE_JIDAO,
            battle_id=FIGHT_TYPE_JIDAO * 1_000_000 + (int(vid) if vid.isdigit() else 1),
            rname="跨服争霸战报",
            enemy_scale=0.65,
            seed=det_seed,
        )
        fight_dict["ext"] = [
            {"key": "0", "value": "1"},
            {"key": "1", "value": "1"},
            {"key": "2", "value": "0"},
            {"key": "3", "value": "10_10"},
            {"key": "4", "value": "1020_20"},
            {"key": "5", "value": "-1"},
        ]
    return [("PUSH", 50001, proto_schema.encode_by_id(50001, {**fight_dict, "is_video": 1}))]


# ---------- Wave 6B: JiDao (144xx) & BaHuang (182xx) ----------

FIGHT_TYPE_BAHUANG = 450


def _build_jidao_info(state: dict[str, Any], req_type: int = 1) -> dict[str, Any]:
    jw = state.get("jingwu") or {}
    now = int(time.time())
    season_state = 2 if req_type == 2 else 1
    return {
        "type": req_type,
        "open": f"1_1_{now}_{now + 6 * 86400}",
        "season": f"{season_state}_{86400 * 3}",
        "icon": str(jw.get("jidao_tier", 1)),
        "progress": int(jw.get("jidao_progress", 1)),
        "rank": int(jw.get("jidao_rank", 10)),
        "count": int(jw.get("jidao_count", 5)),
        "buy": int(jw.get("jidao_buy", 0)),
        "award": {"key": "1", "value": int(jw.get("jidao_hurt", 0) > 0)},
        "win": list(jw.get("jidao_wins") or [1]),
    }


def _handle_14401_jidao_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JiDao_Info", body) if body else {"type": 1}
    state = _load_pvp_readonly_view(sess.uid)
    return [("SEND", 34401, proto_schema.encode_by_id(34401, _build_jidao_info(state, int(req.get("type", 1) or 1))))]


def _handle_14402_jidao_person(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JiDao_Person", body) if body else {}
    raw_type = req.get("type")
    req_type = int(raw_type) if raw_type is not None else 0
    season = int(req.get("season", 1) or 1)
    state = player_state.load_player(sess.uid)
    jw = state.get("jingwu") or {}
    gc_tbl = (config_loader.get_table("thegangraceConfig") or {}).get("grading_competition") or {}
    valid_grades = sorted(int(k) for k in gc_tbl if str(k).isdigit())
    min_g = valid_grades[0] if valid_grades else 1
    max_g = valid_grades[-1] if valid_grades else 10
    cur_tier = max(min_g, min(max_g, int(jw.get("jidao_tier", jw.get("jidao_progress", min_g)) or min_g)))
    max_tier = max(cur_tier, min(max_g, int(jw.get("jidao_max_tier", cur_tier) or cur_tier)))
    reg_wins = max(0, int(jw.get("jidao_reg_wins", len(jw.get("jidao_records") or [])) or 0))
    reg_total = max(reg_wins, int(jw.get("jidao_reg_total", reg_wins) or reg_wins))
    reg_rate = int(round(reg_wins * 100 / reg_total)) if reg_total > 0 else -1
    max_hurt = int(jw.get("jidao_max_hurt", jw.get("jidao_hurt", 0)) or 0)
    cur_score = int(jw.get("jidao_score", 1000) or 1000)
    max_score = max(cur_score, int(jw.get("jidao_max_score", cur_score) or cur_score))
    king_wins = max(0, int(jw.get("jidao_king_wins", 0) or 0))
    king_total = max(king_wins, int(jw.get("jidao_king_total", king_wins) or king_wins))
    king_rate = int(round(king_wins * 100 / king_total)) if king_total > 0 else -1
    max_streak = max(0, int(jw.get("jidao_max_streak", reg_wins) or 0))
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    if robots:
        rk, rv = robots[0]
        e_pid = f"rob{rk}"
        e_name = str(rv.get("name", "极道魔尊")).replace("_", "")
        e_head = _robot_head_id(rv)
        e_lv = int(rv.get("lv", 65) or 65)
        e_pwr = max(10000, int(rv.get("capability", _role_combat(state)) or _role_combat(state)))
    else:
        e_pid, e_name, e_head, e_lv, e_pwr = "rob1", "极道魔尊", "60000016", 65, max(10000, _role_combat(state))
    e_pwr2 = max(1000, int(e_pwr * 0.85))
    # Client RES_JIDAO_PERSON splits enemy into 8 segments:
    # [player_id, name, server_id, head, head_frame, level, team1Power, team2Power]
    enemy_str = f"{e_pid}_{e_name}_1_{e_head}_60100001_{e_lv}_{e_pwr}_{e_pwr2}"
    # Client RES_JIDAO_PERSON splits left_info=[curTier, maxTier, regWins, regWinRate, maxHurt]
    # and right_info=[curScore, maxScore, kingWins, kingWinRate, maxStreak] (5 segments each!)
    return [
        (
            "SEND",
            34402,
            proto_schema.encode_by_id(
                34402,
                {
                    "type": req_type,
                    "season": season,
                    "left_info": f"{cur_tier}_{max_tier}_{reg_wins}_{reg_rate}_{max_hurt if max_hurt > 0 else -1}",
                    "right_info": f"{cur_score}_{max_score}_{king_wins}_{king_rate}_{max_streak}",
                    "mvp_uid": str((state.get("partners") or [{}])[0].get("uid", "p_1001")),
                    "enemy": enemy_str,
                    "max": 3,
                },
            ),
        )
    ]


def _handle_14403_jidao_legend(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JiDao_Legend", body) if body else {"legend": 1}
    legend = int(req.get("legend", 1) or 1)
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    infos: list[dict[str, Any]] = [
        {
            "playerid": str(role.get("player_id", "100001")),
            "rank": 1,
            "name": str(role.get("role_name", "本地道君")),
            "power": _role_combat(state),
            "moldid": "12010205",
            "domain": 1,
        }
    ]
    for idx, (rk, rv) in enumerate((_sorted_robots(fight_prefix="409") or _sorted_robots())[:3]):
        infos.append(
            {
                "playerid": f"rob_{rk}",
                "rank": idx + 2,
                "name": str(rv.get("name", f"极道传奇{idx + 1}")),
                "power": int(rv.get("capability", 100000)),
                "moldid": "12010105",
                "domain": 1,
            }
        )
    return [("SEND", 34403, proto_schema.encode_by_id(34403, {"legend": legend, "infos": infos, "max": 3}))]


def _handle_14404_jidao_record(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JiDao_Record", body) if body else {}
    raw_type = req.get("type")
    req_type = int(raw_type) if raw_type is not None else 0
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    jw = state.get("jingwu") or {}
    my_pid = str(role.get("player_id", "100001")).replace("_", "")
    my_srv = int(role.get("server_id", 1) or 1)
    rname = str(role.get("role_name", "本地道君")).replace("_", "")
    my_head = str(role.get("head", 60001312))
    my_frame = str(role.get("head_frame", 60100001))
    my_score = int(jw.get("jidao_score", 1000) or 1000)
    my_rank = int(jw.get("jidao_rank", 10) or 10)
    my_tier = max(1, min(10, int(jw.get("jidao_tier", jw.get("jidao_progress", 1)) or 1)))
    # Client RES_JIDAO_RECORD splits left_info/right_info into 8 segments:
    # [playerId, serverId, name, head, headFrame, score, rank, tierId]
    default_left = f"{my_pid}_{my_srv}_{rname}_{my_head}_{my_frame}_{my_score}_{my_rank}_{my_tier}"
    default_right = f"rob1_1_极道魔尊_60000016_60100001_{max(800, my_score - 30)}_{my_rank + 1}_{my_tier}"
    raw_recs = list(jw.get("jidao_records") or [])
    infos: list[dict[str, Any]] = []
    for idx, r in enumerate(raw_recs):
        li = str(r.get("left_info") or "")
        ri = str(r.get("right_info") or "")
        raw_state = r.get("state")
        # Client JS: 0 == e.state => left WIN (imgState0=re1, imgState1=re0); 1 => left LOSS.
        rec_state = int(raw_state) if raw_state is not None else 0
        infos.append(
            {
                "record_id": int(r.get("record_id", idx + 1) or (idx + 1)),
                "left_info": li if len(li.split("_")) == 8 else default_left,
                "right_info": ri if len(ri.split("_")) == 8 else default_right,
                "state": rec_state,
                "type": str(r.get("type", req_type)),
                "timer": int(r.get("timer", int(time.time()))),
            }
        )
    if not infos:
        infos = [
            {
                "record_id": 1,
                "left_info": default_left,
                "right_info": default_right,
                "state": 0,
                "type": str(req_type),
                "timer": int(time.time()),
            }
        ]
    return [("SEND", 34404, proto_schema.encode_by_id(34404, {"type": req_type, "infos": infos}))]


def _handle_14405_jidao_video(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JiDao_Video", body) if body else {"record_id": 1}
    rec_id = int(req.get("record_id", 1) or 1)
    state = player_state.load_player(sess.uid)
    rname = str((state.get("role") or {}).get("role_name", "本地道君"))
    form_list = [
        {
            "idx": idx + 1,
            "cid": int(p.get("cid", 12010212)),
            "hp": "10000_10000",
            "carry": "",
            "level": int(p.get("level", 60)),
        }
        for idx, p in enumerate(state.get("partners", [])[:3])
    ]
    infos = [
        {
            "form_list": form_list,
            "vo_id": str(rec_id),
            "suc_num": 1,
            "cri_num": 2,
            "timer": int(time.time()),
            "emy_player": "极道魔尊",
            "my_player": rname,
            "blood": "100_0",
            "hurt_id": str(rec_id),
        }
    ]
    return [("SEND", 34405, proto_schema.encode_by_id(34405, {"record_id": rec_id, "infos": infos, "names": f"{rname}_极道魔尊", "vs": "1_0"}))]


def _handle_14406_jidao_hurt(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JiDao_Hurt", body) if body else {"hurt_id": "1"}
    hurt_id = str(req.get("hurt_id", "1") or "1")
    state = player_state.load_player(sess.uid)
    rname = str((state.get("role") or {}).get("role_name", "本地道君"))
    v = (state.get("battle_videos") or {}).get(hurt_id)
    if isinstance(v, dict):
        p_infos = list(v.get("player_infos") or [])
        hv_list = list(v.get("hurt_value") or [])
        if hv_list:
            hurt = [
                {"key": str(h.get("key", idx + 1)), "value": str(h.get("value", "0_0_0")).split("_")[0]}
                for idx, h in enumerate(hv_list)
                if isinstance(h, dict)
            ]
        else:
            hurt = [{"key": str(p.get("idx", 1)), "value": str(max(1000, int(str(p.get("hp", "1000")).split("_")[0])))} for p in p_infos[:5]]
        res = int(v.get("result", 1))
    else:
        p_infos = [{"idx": 1, "cid": 12010212, "hp": "10000_10000", "carry": "", "level": 60}]
        hurt = [{"key": "1", "value": "50000"}]
        res = 1
    return [
        (
            "SEND",
            34406,
            proto_schema.encode_by_id(
                34406,
                {
                    "hurt_id": hurt_id,
                    "hurt": hurt,
                    "player_infos": p_infos,
                    "nasmes": f"{rname}_极道对手",
                    "name_r": "极道对手",
                    "result": res,
                    "name_l": rname,
                },
            ),
        )
    ]


def _handle_14407_jidao_buy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JiDao_Buy", body) if body else {"msg": 1}
    cnt = max(1, min(10, int(req.get("msg", 1) or 1)))

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        jw = st.setdefault("jingwu", {})
        cur_buy = int(jw.get("jidao_buy", 0) or 0)
        if cur_buy + cnt > 10:
            return
        if not player_state.modify_currency(st, 200000003, -100 * cnt):
            return
        jw["jidao_count"] = int(jw.get("jidao_count", 5)) + cnt
        jw["jidao_buy"] = cur_buy + cnt

    state = player_state.mutate_player(sess.uid, _mutate)
    jw = state.get("jingwu") or {}
    return [
        ("SEND", 34407, proto_schema.encode_by_id(34407, {"count": int(jw.get("jidao_count", 5)), "buy": int(jw.get("jidao_buy", 0))})),
        *_sync_packets(state),
    ]


def _handle_14408_jidao_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JiDao_Get", body) if body else {"key": "1"}
    key_str = str(req.get("key", "") or "").strip()
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        if not key_str.isdigit():
            return
        tier = int(key_str)
        jw = st.setdefault("jingwu", {})
        progress = int(jw.get("jidao_progress", 1) or 1)
        if tier < 1 or tier > progress:
            return
        claimed = jw.setdefault("jidao_claimed", [])
        if key_str not in {str(x) for x in claimed}:
            claimed.append(key_str)
            jd_aw = _resolve_rank_tier_awards(
                "serviceBoxMatchConfig",
                max(1, 5 - (tier % 5)),
                scale=0.05 + 0.02 * min(10, tier),
                fallback=[[200000002, 20000 * tier], [200000022, 150 * tier]],
            ) + [[200000003, 80 + tier * 20]]
            granted.extend(_grant_awards(st, jd_aw))

    state = player_state.mutate_player(sess.uid, _mutate)
    claimed_now = {str(x) for x in ((state.get("jingwu") or {}).get("jidao_claimed") or [])}
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 34408, proto_schema.encode_by_id(34408, {"award": {"key": key_str or "1", "value": 1 if key_str in claimed_now else 0}})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_14409_jidao_match_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JiDao_Match_Info", body) if body else {"type": 1}
    req_type = int(req.get("type", 1) or 1)
    state = _load_pvp_readonly_view(sess.uid)
    jw = state.get("jingwu") or {}
    return [
        (
            "SEND",
            34409,
            proto_schema.encode_by_id(
                34409,
                {
                    "is_pass": 1,
                    "type": req_type,
                    "icon": str((state.get("role") or {}).get("head", 60001312)),
                    "count": int(jw.get("jidao_count", 5)),
                    "buy": int(jw.get("jidao_buy", 0)),
                    "is_match": 1,
                    "is_buy": 1,
                },
            ),
        )
    ]


def _handle_14410_jidao_match(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JiDao_Match", body) if body else {"type": 1}
    req_type = max(1, int(req.get("type", 1) or 1))
    state = player_state.load_player(sess.uid)
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    rk, rv = robots[(req_type - 1) % len(robots)]
    vis_cfg = config_loader.get_table("visualizeConfig") or {}
    vis_id = "60200001" if "60200001" in vis_cfg else next(iter(vis_cfg.keys()), "60200001")
    opp_name = str(rv.get("name", "极道对手")).replace("_", "")
    opp_lv = int(rv.get("lv", 65) or 65)
    jw = state.get("jingwu") or {}
    tier_id = str(max(1, min(10, int(jw.get("jidao_tier", jw.get("jidao_progress", 1)) or 1))))
    # Client updateMacth splits infos into 5 segments: [playerId, serverId, name, lv, visualizeId]
    # and looks up e.config.grading_competition[t.icon]
    return [
        (
            "SEND",
            34410,
            proto_schema.encode_by_id(
                34410,
                {
                    "infos": f"rob{rk}_1_{opp_name}_{opp_lv}_{vis_id}",
                    "icon": tier_id,
                    "form": list(state.get("partners", [])[:5]),
                    "formid": req_type,
                    "power": int(rv.get("capability", _role_combat(state))),
                },
            ),
        )
    ]


def _handle_14411_jidao_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JiDao_Fight", body) if body else {}
    raw_type = req.get("type")
    req_type = int(raw_type) if raw_type is not None else 1
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    if int((state.get("jingwu") or {}).get("jidao_count", 5)) <= 0:
        return [("SEND", 34401, proto_schema.encode_by_id(34401, _build_jidao_info(state, req_type)))]
    tgr = config_loader.get_table("thegangraceConfig") or {}
    jw_pre_f = state.get("jingwu") if isinstance(state.get("jingwu"), dict) else {}
    gc_tbl = tgr.get("grading_competition") or {}
    valid_grades = sorted(int(k) for k in gc_tbl if str(k).isdigit())
    min_grade = valid_grades[0] if valid_grades else 1
    max_grade = valid_grades[-1] if valid_grades else 10
    grade_key = max(min_grade, min(max_grade, int(jw_pre_f.get("jidao_progress", 1) or 1)))
    grade_row = gc_tbl.get(str(grade_key)) if isinstance(gc_tbl, dict) else {}
    if not isinstance(grade_row, dict):
        grade_row = {}

    # Pick tier-matched opponent robot from grading_competition[grade_key]["robot"]
    robot_cfg = config_loader.get_table("robotConfig") or {}
    grade_robots = [str(r) for r in (grade_row.get("robot") or []) if str(r) in robot_cfg]
    if grade_robots:
        opp_rid = grade_robots[(int(jw_pre_f.get("jidao_reg_total", 0) or 0) + int(jw_pre_f.get("jidao_king_total", 0) or 0) + req_type) % len(grade_robots)]
        opp_rob = robot_cfg.get(opp_rid) or {}
    else:
        s_robs = _sorted_robots()
        opp_rid, opp_rob = s_robs[(grade_key - 1) % len(s_robs)] if s_robs else ("1", {})
    opp_name = str(opp_rob.get("name", f"极道强者{grade_key}")).replace("_", "")
    opp_head = _robot_head_id(opp_rob)
    opp_power = max(10000, int(opp_rob.get("capability", _role_combat(state)) or _role_combat(state)))
    opp_lead_cid = int(opp_rob.get("icon", 0) or 0)

    fr_map = (tgr.get("award_preview") or {}).get("first_reach") or {}
    jd_ref = fr_map.get(str(min(5, grade_key))) or [[200000026, 200], [200000002, 100000]]
    fallback_aw = [[int(p[0]), max(1, int(p[1]) // 3)] for p in jd_ref if isinstance(p, list) and len(p) >= 2] + [[200000003, 60]]
    win_aw_cfg = list(grade_row.get("win_award") or fallback_aw)
    lose_aw_cfg = list(grade_row.get("failure_award") or fallback_aw)

    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pvp_opponent_squad(f"jidao_{req_type}_{grade_key}_{opp_rid}", lead_cid=opp_lead_cid, opp_power=opp_power, count=5),
        fight_type=FIGHT_TYPE_JIDAO,
        battle_id=FIGHT_TYPE_JIDAO * 1_000_000 + grade_key * 10 + req_type,
        rname=opp_name,
        awards=win_aw_cfg,
        enemy_scale=min(1.6, 0.58 + grade_key * 0.04),
    )

    win = int(fight_dict.get("result", 0)) == 1
    cfg_fight_aw = win_aw_cfg if win else lose_aw_cfg
    # Keep 50001 settlement awards strictly synchronized with granted win/failure config awards
    fight_dict["award"] = [
        {"key": str(int(p[0])), "value": int(p[1])}
        for p in cfg_fight_aw
        if isinstance(p, (list, tuple)) and len(p) >= 2 and int(p[0]) > 0 and int(p[1]) > 0
    ]
    jw_pre = jw_pre_f
    exp_delta = 10 if win else -5
    score_delta = 20 if win else -10
    cur_exp = max(0, int(jw_pre.get("jidao_exp", 0) or 0) + exp_delta)
    cur_score = max(0, int(jw_pre.get("jidao_score", 1000) or 1000) + score_delta)
    # FightJiDaoView.updateShow & goto read extAwards[batch][0..5]:
    # [0]=[req_type], [1]=[grade_key], [2]=["0"], [3]=[cur_exp, exp_delta], [4]=[cur_score, score_delta], [5]=["-1"].
    fight_dict["ext"] = [
        {"key": "0", "value": str(req_type)},
        {"key": "1", "value": str(grade_key)},
        {"key": "2", "value": "0"},
        {"key": "3", "value": f"{cur_exp}_{exp_delta}"},
        {"key": "4", "value": f"{cur_score}_{score_delta}"},
        {"key": "5", "value": "-1"},
    ]

    granted: list[tuple[int, int]] = []
    fought = [False]
    dmg_sum = sum(
        max(0, int(str(hv.get("value", "0")).split("_")[0] or 0))
        for hv in (fight_dict.get("hurt_value") or [])
        if isinstance(hv, dict) and str(hv.get("key", "")).isdigit() and int(hv["key"]) < 10
    )

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        jw = st.setdefault("jingwu", {})
        cur_cnt = int(jw.get("jidao_count", 5))
        if cur_cnt <= 0:
            return
        fought[0] = True
        vid = battle_engine.record_battle_video(st, fight_dict)
        this_dmg = max(1000, dmg_sum)
        jw["jidao_hurt"] = int(jw.get("jidao_hurt", 0) or 0) + this_dmg
        jw["jidao_max_hurt"] = max(int(jw.get("jidao_max_hurt", 0) or 0), this_dmg)
        jw["jidao_count"] = cur_cnt - 1
        jw["jidao_exp"] = cur_exp
        jw["jidao_score"] = cur_score
        jw["jidao_max_score"] = max(int(jw.get("jidao_max_score", 1000) or 1000), cur_score)
        new_tier = max(min_grade, min(max_grade, int(jw.get("jidao_progress", 1) or 1) + (1 if win else 0)))
        jw["jidao_progress"] = new_tier
        jw["jidao_tier"] = new_tier
        jw["jidao_max_tier"] = max(int(jw.get("jidao_max_tier", new_tier) or new_tier), new_tier)
        if req_type == 2:
            jw["jidao_king_total"] = int(jw.get("jidao_king_total", 0) or 0) + 1
            if win:
                jw["jidao_king_wins"] = int(jw.get("jidao_king_wins", 0) or 0) + 1
        else:
            jw["jidao_reg_total"] = int(jw.get("jidao_reg_total", 0) or 0) + 1
            if win:
                jw["jidao_reg_wins"] = int(jw.get("jidao_reg_wins", 0) or 0) + 1
        if win:
            streak = int(jw.get("jidao_cur_streak", 0) or 0) + 1
            jw["jidao_cur_streak"] = streak
            jw["jidao_max_streak"] = max(int(jw.get("jidao_max_streak", 0) or 0), streak)
        else:
            jw["jidao_cur_streak"] = 0
        recs = jw.setdefault("jidao_records", [])
        role = st.get("role") or {}
        my_pid = str(role.get("player_id", "100001")).replace("_", "")
        my_srv = int(role.get("server_id", 1) or 1)
        rname = str(role.get("role_name", "本地道君")).replace("_", "")
        my_head = str(role.get("head", 60001312))
        my_frame = str(role.get("head_frame", 60100001))
        my_rank = int(jw.get("jidao_rank", 10) or 10)
        recs.insert(
            0,
            {
                "record_id": int(vid) if str(vid).isdigit() else (len(recs) + 1),
                "video_id": str(vid),
                "left_info": f"{my_pid}_{my_srv}_{rname}_{my_head}_{my_frame}_{cur_score}_{my_rank}_{new_tier}",
                "right_info": f"rob{opp_rid}_1_{opp_name}_{opp_head}_60100001_{max(800, cur_score - 20)}_{my_rank + 1}_{grade_key}",
                # Client JS: 0 == e.state => left WIN (imgState0=re1); 1 => left LOSS (imgState0=re0).
                "state": 0 if win else 1,
                "type": str(req_type),
                "timer": int(time.time()),
            },
        )
        del recs[20:]
        if cfg_fight_aw:
            granted.extend(_grant_awards(st, cfg_fight_aw))

    state = player_state.mutate_player(sess.uid, _mutate)
    if not fought[0]:
        return [("SEND", 34401, proto_schema.encode_by_id(34401, _build_jidao_info(state, req_type)))]
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 34401, proto_schema.encode_by_id(34401, _build_jidao_info(state, req_type))),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _handle_14412_jidao_pass(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JiDao_Pass", body) if body else {"opt": 1}
    opt = int(req.get("opt", 1) or 1)
    player_state.mutate_player(sess.uid, lambda st: st.setdefault("jingwu", {}).__setitem__("jidao_pass_opt", opt))
    return [("SEND", 34412, proto_schema.encode_by_id(34412, {"opt": opt}))]


def _build_jidao_guess_list(state: dict[str, Any]) -> list[dict[str, Any]]:
    role = state.get("role", {})
    votes = (state.get("jingwu") or {}).get("jidao_votes") or {}
    pid = str(role.get("player_id", "100001"))
    out = [
        {
            "playerid": pid,
            "index": 1,
            "name": str(role.get("role_name", "本地道君")),
            "flower": 10 + int(votes.get(pid, 0)),
            "vote": int(votes.get(pid, 0)),
            "head": str(role.get("head", 60001312)),
        }
    ]
    for idx, (rk, rv) in enumerate((_sorted_robots(fight_prefix="409") or _sorted_robots())[:2]):
        rpid = f"rob_{rk}"
        out.append(
            {
                "playerid": rpid,
                "index": idx + 2,
                "name": str(rv.get("name", f"候选人{idx + 1}")),
                "flower": 5 + int(votes.get(rpid, 0)),
                "vote": int(votes.get(rpid, 0)),
                "head": _robot_head_id(rv),
            }
        )
    return out


def _handle_14413_jidao_guess(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 34413, proto_schema.encode_by_id(34413, {"success": 1, "infos": _build_jidao_guess_list(state)}))]


def _handle_14414_jidao_vote(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JiDao_Vote", body) if body else {"playerid": "100001"}
    pid = str(req.get("playerid", "100001") or "100001")

    def _mutate(st: dict[str, Any]) -> None:
        votes = st.setdefault("jingwu", {}).setdefault("jidao_votes", {})
        votes[pid] = int(votes.get(pid, 0) or 0) + 1

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 34413, proto_schema.encode_by_id(34413, {"success": 1, "infos": _build_jidao_guess_list(state)})),
        *_sync_packets(state),
    ]


def _handle_14415_jidao_rank(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    hurt_val = int((state.get("jingwu") or {}).get("jidao_hurt", 0) or 0)
    rlist: list[dict[str, Any]] = [
        {
            "index": 1,
            "head": str(role.get("head", 60001312)),
            "name": str(role.get("role_name", "本地道君")),
            "params": str(hurt_val or _role_combat(state)),
            "player_id": str(role.get("player_id", "100001")),
        }
    ]
    for idx, (rk, rv) in enumerate((_sorted_robots(fight_prefix="409") or _sorted_robots())[:3]):
        rlist.append(
            {
                "index": idx + 2,
                "head": _robot_head_id(rv),
                "name": str(rv.get("name", f"极道强者{idx + 1}")),
                "params": str(rv.get("capability", 100000)),
                "player_id": f"rob_{rk}",
            }
        )
    return [("SEND", 34415, proto_schema.encode_by_id(34415, {"success": 1, "rank_list": rlist}))]


# ---------- 182xx 八荒争霸 ----------

def _bahuang_players(state: dict[str, Any], offset: int = 0) -> list[dict[str, Any]]:
    love_map = (state.get("bahuang_ext") or {}).get("bahuang_love") or {}
    robots = _sorted_robots(fight_prefix="409") or _sorted_robots()
    out: list[dict[str, Any]] = []
    for idx in range(3):
        rk, rv = robots[(idx + offset) % len(robots)]
        pid = f"rob_{rk}"
        out.append(
            {
                "playid": pid,
                "playlevel": int(rv.get("lv", 60)),
                "playnum": 1,
                "counts": 5,
                "name": str(rv.get("name", f"八荒强敌{idx + 1}")),
                "cid": _robot_head_id(rv),
                "rank": idx + 1 + offset,
                "lovenum": int(love_map.get(pid, 5)),
                "state": 1 if pid in love_map else 0,
                "modelid": "12010205",
                "family": "昆仑仙宗",
                "tou_lists": [str(rv.get("head", _robot_head_id(rv)))],
                "force": int(rv.get("capability", 120000)),
                "get_score": 100,
            }
        )
    return out


def _build_bahuang_info(state: dict[str, Any]) -> dict[str, Any]:
    bh = state.get("bahuang_ext") or {}
    offset = int(bh.get("bahuang_offset", 0) or 0)
    claimed = list(bh.get("bahuang_awards") or [])
    return {
        "splayers": _bahuang_players(state, offset=offset),
        "myrank": int(bh.get("bahuang_rank", 50) or 50),
        "mycounts": int(bh.get("bahuang_counts", 0) or 0),
        "awrads": [{"key": str(k), "value": 1} for k in claimed],
        "endtimer": 86400,
        "allnum": 5,
        "freenum": int(bh.get("bahuang_free", 5)),
        "opentime": 0,
        "endtime": 86400,
        "buzhen": 1,
        "canJump": 1,
    }


def _handle_18201_bahuang_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_pvp_readonly_view(sess.uid)
    return [("SEND", 38201, proto_schema.encode_by_id(38201, _build_bahuang_info(state)))]


def _handle_18202_bahuang_report(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_pvp_readonly_view(sess.uid)
    ch_recs = list((state.get("bahuang_ext") or {}).get("bahuang_ch") or [])
    return [("SEND", 38202, proto_schema.encode_by_id(38202, {"success": 1, "report_list": ch_recs}))]


def _handle_18203_prebahuang_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_pvp_readonly_view(sess.uid)
    info = _build_bahuang_info(state)
    return [
        (
            "SEND",
            38203,
            proto_schema.encode_by_id(
                38203,
                {"splayers": info["splayers"], "myrank": info["myrank"], "mycounts": info["mycounts"]},
            ),
        )
    ]


def _handle_18204_bahuang_addlove(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_BaHuang_Addlove", body) if body else {"playid": "rob_1"}
    pid = str(req.get("playid", "rob_1") or "rob_1")
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        bh = st.setdefault("bahuang_ext", {})
        loved = bh.setdefault("loved_today", [])
        if not pid or pid in loved or len(loved) >= 5:
            return
        loved.append(pid)
        love_map = bh.setdefault("bahuang_love", {})
        love_map[pid] = int(love_map.get(pid, 5) or 5) + 1
        sbm_w = (config_loader.get_table("serviceBoxMatchConfig") or {}).get("worship_award") or [[200000022, 50]]
        granted.extend(_grant_awards(st, list(sbm_w) + [[200000002, 5000]]))

    state = player_state.mutate_player(sess.uid, _mutate)
    players = _bahuang_players(state)
    pdata = next((p for p in players if p["playid"] == pid), players[0])
    pdata["playid"] = pid
    pkts: list[tuple[str, int, bytes]] = [
        ("SEND", 38204, proto_schema.encode_by_id(38204, {"playerdata": pdata})),
    ]
    if granted:
        pkts.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return pkts


_BAHUANG_INVIS_DEFAULT = {"34": 0, "35": 0, "36": 0}
_BAHUANG_INVIS_LEGACY_MAP = {"1": "34", "2": "35", "3": "36"}


def _normalize_bahuang_invis(raw: Any) -> dict[str, int]:
    out = dict(_BAHUANG_INVIS_DEFAULT)
    if isinstance(raw, dict):
        for k, v in raw.items():
            nk = _BAHUANG_INVIS_LEGACY_MAP.get(str(k), str(k))
            if nk in out or nk.isdigit():
                out[nk] = int(v or 0)
    return out


def _handle_18205_bahuang_team_invis(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_BaHuang_Team_Invis", body) if body else {"type": 1}
    req_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    invis = _normalize_bahuang_invis((state.get("bahuang_ext") or {}).get("bahuang_invis"))
    kv = [{"key": str(k), "value": int(v)} for k, v in invis.items()]
    return [("SEND", 38205, proto_schema.encode_by_id(38205, {"type": req_type, "is_invis": kv}))]


def _handle_18206_bahuang_invis_team(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_BaHuang_Invis_Team", body) if body else {"type": 1, "is_invis": []}
    invis_list = list(req.get("is_invis") or [])

    def _mutate(st: dict[str, Any]) -> None:
        bh = st.setdefault("bahuang_ext", {})
        invis = _normalize_bahuang_invis(bh.get("bahuang_invis"))
        for kv in invis_list:
            k = str(kv.get("key", ""))
            if k:
                nk = _BAHUANG_INVIS_LEGACY_MAP.get(k, k)
                invis[nk] = int(kv.get("value", 0) or 0)
        bh["bahuang_invis"] = invis

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 38206, proto_schema.encode_by_id(38206, {"suc": 1}))]


def _handle_18207_bahuang_refresh(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    def _mutate(st: dict[str, Any]) -> None:
        bh = st.setdefault("bahuang_ext", {})
        bh["bahuang_offset"] = (int(bh.get("bahuang_offset", 0) or 0) + 3) % 30

    state = player_state.mutate_player(sess.uid, _mutate)
    offset = int((state.get("bahuang_ext") or {}).get("bahuang_offset", 0) or 0)
    return [("SEND", 38207, proto_schema.encode_by_id(38207, {"emylist": _bahuang_players(state, offset=offset)}))]


def _handle_18208_bahuang_getaward(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_BaHuang_Getawrad", body) if body else {"awradid": "1"}
    aw_id = str(req.get("awradid", "") or "").strip()
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        if not aw_id.isdigit():
            return
        need_cnt = int(aw_id)
        bh = st.setdefault("bahuang_ext", {})
        if need_cnt < 1 or int(bh.get("bahuang_counts", 0) or 0) < need_cnt:
            return
        claimed = bh.setdefault("bahuang_awards", [])
        if aw_id not in {str(x) for x in claimed}:
            claimed.append(aw_id)
            fr_map = ((config_loader.get_table("thegangraceConfig") or {}).get("award_preview") or {}).get("first_reach") or {}
            bh_aw = fr_map.get(aw_id) or fr_map.get("2") or [[200000026, 200], [203000004, 3], [200000002, 100000]]
            granted.extend(_grant_awards(st, bh_aw))

    state = player_state.mutate_player(sess.uid, _mutate)
    claimed = list((state.get("bahuang_ext") or {}).get("bahuang_awards") or [])
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 38208, proto_schema.encode_by_id(38208, {"awrads": [{"key": str(k), "value": 1} for k in claimed]})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_18209_bahuang_fight_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_BaHuang_Figth_Info", body) if body else {"playid": "rob_1", "rank": 1}
    pid = str(req.get("playid", "rob_1") or "rob_1")
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    rid, rob = _resolve_robot_by_playid(pid)
    if not rob:
        s_robs = _sorted_robots()
        rid, rob = s_robs[0] if s_robs else ("1", {"lv": 60, "capability": 120000})
    opp_partners = _robot_partner_infos(str(rid), rob, 5)
    my_team = {"players": str(role.get("player_id", "100001")), "j_fen": "1000", "teams": [{"team_id": 1, "partner": list(state.get("partners", [])[:5]), "is_invis": 0}]}
    opp_team = {"players": pid, "j_fen": "950", "teams": [{"team_id": 1, "partner": opp_partners, "is_invis": 0}]}
    return [("SEND", 38209, proto_schema.encode_by_id(38209, {"fight_data": opp_team, "may_data": my_team}))]


def _handle_18210_bahuang_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_BaHuang_Send", body) if body else {"playid": "rob_1", "my_teamId": [], "is_tiao": 0, "rank": 1}
    pid = str(req.get("playid", "rob_1") or "rob_1")
    target_rank = max(1, int(req.get("rank", 1) or 1))
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    bh_pre = state.get("bahuang_ext") or {}
    if int(bh_pre.get("bahuang_free", 5)) <= 0:
        return [("SEND", 38201, proto_schema.encode_by_id(38201, _build_bahuang_info(state)))]
    fr_map = ((config_loader.get_table("thegangraceConfig") or {}).get("award_preview") or {}).get("first_reach") or {}
    raw_awards = list(fr_map.get("2") or [[200000026, 150], [200000002, 40000]]) + [[200000003, 60]]
    req_tids = [int(x) for x in (req.get("my_teamId") or []) if str(x).isdigit()]
    team_ids = (req_tids + [34, 35, 36])[:3]
    bh_batches: list[dict[str, Any]] = []
    batch_wins = 0
    for b_idx in range(3):
        tid = team_ids[b_idx]
        rotated_enemies = _build_pvp_opponent_squad(
            f"bahuang_{pid}_{target_rank}_b{b_idx}",
            opp_power=int(_role_combat(state) * (0.7 + 0.1 * b_idx)),
            count=5,
        )
        bd = battle_engine.solve_generic_battle(
            state,
            enemy_cids=rotated_enemies,
            fight_type=FIGHT_TYPE_BAHUANG,
            battle_id=FIGHT_TYPE_BAHUANG * 1_000_000 + target_rank * 10 + b_idx,
            rname=f"八荒争霸第{b_idx + 1}阵",
            awards=raw_awards if b_idx == 2 else [],
            enemy_scale=0.62 + 0.04 * b_idx,
            seed=(FIGHT_TYPE_BAHUANG * 1000 + target_rank * 31 + b_idx * 97 + int(bh_pre.get("bahuang_counts", 0) or 0)),
            team_id=tid,
        )
        bd["batch"] = b_idx
        if int(bd.get("result", 0)) == 1:
            batch_wins += 1
        bh_batches.append(bd)
    win = batch_wins >= 2
    fight_dict = bh_batches[0]
    old_rank = int(bh_pre.get("bahuang_rank", 50) or 50)
    new_rank = min(old_rank, max(1, target_rank)) if win else old_rank
    my_score = int(bh_pre.get("bahuang_score", 1000) or 1000) + (20 if win else -10)
    bh_ext = [
        {"key": "1", "value": f"{max(0, my_score)}_{20 if win else -10}_{new_rank}"},
        {"key": "2", "value": f"{950}_{-20 if win else 10}_{target_rank}"},
    ]
    for bd in bh_batches:
        bd["ext"] = list(bh_ext)
        if not win:
            bd["award"] = []

    granted: list[tuple[int, int]] = []
    fought = [False]
    players = _bahuang_players(state)
    opp_data = next((p for p in players if p["playid"] == pid), players[0])

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        bh = st.setdefault("bahuang_ext", {})
        cur_free = int(bh.get("bahuang_free", 5))
        if cur_free <= 0:
            return
        fought[0] = True
        vid = battle_engine.record_battle_video(st, fight_dict)
        bh["bahuang_free"] = cur_free - 1
        bh["bahuang_counts"] = int(bh.get("bahuang_counts", 0) or 0) + 1
        bh["bahuang_score"] = max(0, my_score)
        if win:
            bh["bahuang_rank"] = new_rank
            granted.extend(_grant_awards(st, raw_awards))
        recs = bh.setdefault("bahuang_ch", [])
        recs.insert(
            0,
            {
                "emydata": opp_data,
                "mvid": str(vid),
                "timer": int(time.time()),
                "lownum": 1,
                "pktype": 1,
                "result": 1 if win else 0,
            },
        )
        del recs[20:]

    state = player_state.mutate_player(sess.uid, _mutate)
    if not fought[0]:
        return [("SEND", 38201, proto_schema.encode_by_id(38201, _build_bahuang_info(state)))]
    # BahuangResultView expects 3-team best-of-3 (isTongShiType("450"), fightTeamNum==3,
    # batch=0,1,2) with this.isWin = (wins >= 2) and 6 team cards (left/right per batch).
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, bd)) for bd in bh_batches
    ]
    packets.append(("SEND", 38201, proto_schema.encode_by_id(38201, _build_bahuang_info(state))))
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _handle_18211_bahuang_change_team(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_BaHuang_Change_Team", body) if body else {"change_1": 1, "change_2": 2}
    c1 = int(req.get("change_1", 1) or 1)
    c2 = int(req.get("change_2", 2) or 2)
    player_state.mutate_player(sess.uid, lambda st: st.setdefault("bahuang_ext", {}).__setitem__("bahuang_team_swap", [c1, c2]))
    return [("SEND", 38211, proto_schema.encode_by_id(38211, {"suc": 1}))]


# ---------- Wave 7B: KF3v3 (151xx) & KingWar (173xx) ----------

FIGHT_TYPE_KF3V3 = 420


def _kf3v3_role_player_str(state: dict[str, Any]) -> str:
    role = _dict_ro(state, "role")
    srv = int(role.get("server_id", 1) or 1)
    pid = str(role.get("player_id", state.get("uid", "10001"))).replace("_", "")
    name = str(role.get("role_name") or role.get("name") or "山海天骄").replace("_", "")
    head = str(role.get("head") or role.get("head_id") or "60000016")
    hf = str(role.get("head_frame") or "60100001")
    lv = int(role.get("level", 1) or 1)
    pwr = _role_combat(state)
    vip = int(role.get("vip_level", role.get("vip", 0)) or 0)
    force = int(role.get("force", 0) or 0)
    return f"{srv}_{pid}_{name}_{head}_{hf}_{lv}_{pwr}_{vip}_{force}"


def _kf3v3_robot_player_str(rid: str, rob: dict[str, Any], srv: int = 2) -> str:
    pid = f"rob{rid}"
    name = str(rob.get("name", f"散修{rid}")).replace("_", "")
    head = _robot_head_id(rob)
    hf = "60100001"
    lv = int(rob.get("lv", 45) or 45)
    pwr = int(rob.get("capability", 25000) or 25000)
    return f"{srv}_{pid}_{name}_{head}_{hf}_{lv}_{pwr}_0_0"


def _my_partner_infos(state: dict[str, Any], limit: int = 5) -> list[dict[str, Any]]:
    partners = [p for p in _list_ro(state, "partners") if isinstance(p, dict)]
    by_uid = {str(p.get("uid", "")): p for p in partners}
    raw_t1 = _dict_ro(state, "teams").get("1")
    team_ids: list[str] = []
    if isinstance(raw_t1, dict):
        for entry in raw_t1.get("form_list") or []:
            u = str(
                entry.get("value", "")
                if isinstance(entry, dict)
                else (entry[1] if isinstance(entry, (list, tuple)) and len(entry) > 1 else entry)
            )
            if u and u in by_uid and u not in team_ids:
                team_ids.append(u)
    elif isinstance(raw_t1, list):
        for entry in raw_t1:
            u = str(
                entry.get("value", "")
                if isinstance(entry, dict)
                else (entry[1] if isinstance(entry, (list, tuple)) and len(entry) > 1 else entry)
            )
            if u and u in by_uid and u not in team_ids:
                team_ids.append(u)
    picked = [by_uid[u] for u in team_ids[:limit]] if team_ids else list(partners[:limit])
    out: list[dict[str, Any]] = []
    for idx, p in enumerate(picked, 1):
        copy = dict(p)
        copy["action"] = 0
        copy["ind_num"] = int(p.get("ind_num") or idx)
        copy["is_team"] = 1
        out.append(copy)
    return out


def _robot_partner_infos(rid: str, rob: dict[str, Any], count: int = 3) -> list[dict[str, Any]]:
    lv = int(rob.get("lv", 45) or 45)
    pwr_total = int(rob.get("capability", 25000) or 25000)
    base_pwr = max(1000, pwr_total // max(1, count))
    base_cid = int(rob.get("icon", 12010105) or 12010105)
    cids = _build_pvp_opponent_squad(f"rob_{rid}", lead_cid=base_cid, opp_power=pwr_total, count=count)
    star = _pvp_star_for_power(pwr_total)
    pc = config_loader.get_table("partnerConfig") or {}
    out: list[dict[str, Any]] = []
    for idx in range(count):
        cid = cids[idx % len(cids)]
        carry = str((pc.get(str(cid)) or {}).get("carry", "1010501") or "1010501")
        out.append(
            {
                "action": 0,
                "uid": f"rob_{rid}_p_{idx + 1}",
                "cid": str(cid),
                "level": lv,
                "star": star,
                "is_team": 1,
                "power": base_pwr,
                "ind_num": idx + 1,
                "carry": carry,
            }
        )
    return out


def _kf3v3_my_team(state: dict[str, Any], force_build: bool = False) -> dict[str, Any] | None:
    kf = _dict_ro(state, "kf3v3")
    tid = int(kf.get("team_id", 0) or 0)
    if tid <= 0 and not force_build:
        return None
    if tid <= 0:
        tid = 1001
    role = _dict_ro(state, "role")
    pid = str(role.get("player_id", state.get("uid", "10001")))
    my_pwr = _role_combat(state)
    my_lv = int(role.get("level", 1) or 1)
    my_tous = _my_partner_infos(state, limit=5)
    robots = _sorted_robots()[:2]
    members: list[dict[str, Any]] = [
        {"players": _kf3v3_role_player_str(state), "tous": my_tous, "is_yaoqi": 0, "is_invis": 0, "jia_id": ""}
    ]
    total_pwr = my_pwr
    for idx, (rid, rob) in enumerate(robots, 2):
        total_pwr += int(rob.get("capability", 25000) or 25000)
        members.append(
            {
                "players": _kf3v3_robot_player_str(rid, rob, srv=idx),
                "tous": _robot_partner_infos(rid, rob, count=3),
                "is_yaoqi": 0,
                "is_invis": 0,
                "jia_id": "",
            }
        )
    team_name = str(kf.get("team_name") or f"{role.get('role_name') or role.get('name') or '山海天骄'}战队")
    return {
        "j_fen": int(kf.get("score", 1000) or 1000),
        "ind_num": int(kf.get("rank", 50) or 50),
        "all_power": total_pwr,
        "team_name": team_name,
        "teams": members,
        "cap_playerid": pid,
        "ne_shen": int(kf.get("ne_shen", 0) or 0),
        "ne_level": int(kf.get("req_level", max(1, my_lv // 2)) or 1),
        "ne_power": int(kf.get("req_power", 0) or 0),
        "is_shen": 0,
        "team_id": tid,
        "force": int(role.get("force", 0) or 0),
        "ne_fight": int(kf.get("ne_fight", 0) or 0),
    }


def _kf3v3_enemy_teams(count: int = 6) -> list[dict[str, Any]]:
    robots = _sorted_robots()
    teams: list[dict[str, Any]] = []
    for t_idx in range(count):
        base = (t_idx * 3) % max(1, len(robots))
        trio = [robots[(base + j) % len(robots)] for j in range(min(3, len(robots)))]
        members: list[dict[str, Any]] = []
        total_pwr = 0
        cap_pid = "rob1"
        lead_name = f"仙盟{t_idx + 1}队"
        for j, (rid, rob) in enumerate(trio):
            if j == 0:
                cap_pid = f"rob{rid}"
                lead_name = f"{str(rob.get('name', '散修')).replace('_', '')}之队"
            total_pwr += int(rob.get("capability", 25000) or 25000)
            members.append(
                {
                    "players": _kf3v3_robot_player_str(rid, rob, srv=2 + j),
                    "tous": _robot_partner_infos(rid, rob, count=3),
                    "is_yaoqi": 0,
                    "is_invis": 0,
                    "jia_id": "",
                }
            )
        teams.append(
            {
                "j_fen": max(900, 1450 - t_idx * 65),
                "ind_num": t_idx + 1,
                "all_power": max(30000, total_pwr),
                "team_name": lead_name,
                "teams": members,
                "cap_playerid": cap_pid,
                "ne_shen": 0,
                "ne_level": 1,
                "ne_power": 0,
                "is_shen": 0,
                "team_id": 2001 + t_idx,
                "force": 0,
                "ne_fight": 0,
            }
        )
    return teams


def _build_kf3v3_init(state: dict[str, Any]) -> dict[str, Any]:
    kf = _dict_ro(state, "kf3v3")
    my_team = _kf3v3_my_team(state, force_build=False)
    used = int(kf.get("challge_count", 0) or 0)
    out: dict[str, Any] = {
        "op_act_time": 0,
        "op_challge_time": 0,
        "end_act_time": 86400 * 5,
        "challge_num": max(0, 10 - used),
        "is_baoming": int(kf.get("signed", 0) or 0),
        "is_createam": 1 if my_team is not None else 0,
        "res_time": 1200,
    }
    if my_team is not None:
        out["myteams"] = my_team
    return out


def _handle_15101_kf3v3_init(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_KF3V3Init_Data", body)
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    return [("SEND", 35101, proto_schema.encode_by_id(35101, _build_kf3v3_init(state)))]


def _handle_15102_kf3v3_ranks(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_KF3v3Ranks_Data", body)
    state = player_state.load_player(sess.uid)
    my_team = _kf3v3_my_team(state, force_build=True)
    ranks = sorted([my_team, *_kf3v3_enemy_teams(6)], key=lambda t: (-int(t["j_fen"]), -int(t["all_power"])))
    for idx, t in enumerate(ranks, 1):
        t["ind_num"] = idx
    return [("SEND", 35102, proto_schema.encode_by_id(35102, {"ranks": ranks, "my_rank": my_team}))]


def _handle_15103_kf3v3_zudui(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_KF3v3ZuDui_Data", body) if body else {"send_type": 1}
    send_type = int(req.get("send_type", 1) or 1)
    state = player_state.load_player(sess.uid)
    if send_type == 3:
        my_team = _kf3v3_my_team(state, force_build=True)
        lists = [my_team] if my_team else []
    else:
        lists = _kf3v3_enemy_teams(6)
    return [("SEND", 35103, proto_schema.encode_by_id(35103, {"lists": lists, "send_type": send_type}))]


def _handle_15104_kf3v3_do(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_KF3v3Do_Send", body) if body else {"do_type": 1}
    do_type = int(req.get("do_type", 1) or 1)
    team_id = int(req.get("team_id", 0) or 0)
    applied_tid = [1001]

    def _mutate(st: dict[str, Any]) -> None:
        kf = _dict_rw(st, "kf3v3")
        if do_type in (2, 3):
            tid = team_id if team_id > 0 else (int(kf.get("team_id", 0) or 0) or 1001)
            kf["team_id"] = tid
            applied_tid[0] = tid
        else:
            applied_tid[0] = int(kf.get("team_id", 0) or 0) or (team_id if team_id > 0 else 1001)
            if do_type == 1:
                applied_list = _list_rw(kf, "applied_teams")
                if applied_tid[0] not in applied_list:
                    applied_list.append(applied_tid[0])
                del applied_list[:-50]

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 35104, proto_schema.encode_by_id(35104, {"do_type": do_type, "team_ids": applied_tid}))]


def _handle_15105_kf3v3_baoming(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_KF3v3BM_Send", body)

    def _mutate(st: dict[str, Any]) -> None:
        kf = _dict_rw(st, "kf3v3")
        kf["signed"] = 1
        if int(kf.get("team_id", 0) or 0) <= 0:
            kf["team_id"] = 1001

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 35105, proto_schema.encode_by_id(35105, {"suc": 1}))]


def _handle_15106_kf3v3_out(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_KF3v3Out_Send", body)

    def _mutate(st: dict[str, Any]) -> None:
        kf = _dict_rw(st, "kf3v3")
        kf["signed"] = 0
        kf["team_id"] = 0

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 35106, proto_schema.encode_by_id(35106, {"suc": 1}))]


def _handle_15107_kf3v3_doteam(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_KF3v3DoTeam_Send", body) if body else {"do_type": 1, "player_id": "rob_1"}
    do_type = int(req.get("do_type", 1) or 1)
    pid = str(req.get("player_id", "") or "")

    def _mutate(st: dict[str, Any]) -> None:
        kf = _dict_rw(st, "kf3v3")
        kf["last_team_op"] = {"do_type": do_type, "player_id": pid}

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 35107, proto_schema.encode_by_id(35107, {"suc": 1}))]


def _handle_15108_kf3v3_mes(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = (
        proto_schema.decode_msg("Req_KF3v3Mes_Send", body)
        if body
        else {"name_txt": "山海天骄战队", "level": 1, "power": 0, "ne_shen": 0, "ne_fight": 0}
    )

    def _mutate(st: dict[str, Any]) -> None:
        kf = _dict_rw(st, "kf3v3")
        kf["team_name"] = str(req.get("name_txt", "山海天骄战队") or "山海天骄战队")
        kf["req_level"] = int(req.get("level", 1) or 1)
        kf["req_power"] = int(req.get("power", 0) or 0)
        kf["ne_shen"] = int(req.get("ne_shen", 0) or 0)
        kf["ne_fight"] = int(req.get("ne_fight", 0) or 0)
        if int(kf.get("team_id", 0) or 0) <= 0:
            kf["team_id"] = 1001

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 35108, proto_schema.encode_by_id(35108, {"suc": 1}))]


def _handle_15109_kf3v3_player(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_KF3v3Player_Send", body) if body else {"send_type": 1}
    send_type = int(req.get("send_type", 1) or 1)
    state = player_state.load_player(sess.uid)
    invited = {str(x) for x in _list_ro(_dict_ro(state, "kf3v3"), "invited")}
    lists = [
        {
            "players": _kf3v3_robot_player_str(rid, rob, srv=idx + 2),
            "tous": _robot_partner_infos(rid, rob, count=3),
            "is_yaoqi": 1 if f"rob_{rid}" in invited else 0,
            "is_invis": 0,
            "jia_id": "",
        }
        for idx, (rid, rob) in enumerate(_sorted_robots()[:6])
    ]
    return [("SEND", 35109, proto_schema.encode_by_id(35109, {"lists": lists, "send_type": send_type}))]


def _handle_15110_kf3v3_doplayer(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_KF3v3DoPlayer_Send", body) if body else {"do_type": 1, "playerid": "rob_1"}
    do_type = int(req.get("do_type", 1) or 1)
    playerid = str(req.get("playerid", "rob_1") or "rob_1")

    def _mutate(st: dict[str, Any]) -> None:
        kf = _dict_rw(st, "kf3v3")
        inv = _list_rw(kf, "invited")
        if playerid and playerid not in inv:
            inv.append(playerid)
        del inv[:-50]

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 35110, proto_schema.encode_by_id(35110, {"do_type": do_type, "playerid": playerid, "suc": 1}))]


def _handle_15111_kf3v3_mydo(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_KF3v3MyDo_Send", body) if body else {"do_type": 1, "playerids": []}
    do_type = int(req.get("do_type", 1) or 1)
    playerids = [str(p) for p in (req.get("playerids") or [])]

    def _mutate(st: dict[str, Any]) -> None:
        kf = _dict_rw(st, "kf3v3")
        kf["order"] = playerids

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 35111, proto_schema.encode_by_id(35111, {"suc": 1, "do_type": do_type}))]


def _handle_15112_kf3v3_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_KF3v3ChallgeEmy_Send", body) if body else {"team_id": 2001, "is_tiao": 1}
    target_tid = int(req.get("team_id", 2001) or 2001)
    is_tiao = int(req.get("is_tiao", 1) or 1)
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    kf_cur = _dict_ro(state, "kf3v3")
    if int(kf_cur.get("challge_count", 0) or 0) >= 10:
        return [("SEND", 35112, proto_schema.encode_by_id(35112, {"suc": 0, "is_tiao": is_tiao, "lists": []}))]
    enemy_teams = _kf3v3_enemy_teams(6)
    enemy = next((t for t in enemy_teams if int(t["team_id"]) == target_tid), enemy_teams[0])
    tp_cfg = config_loader.get_table("serviceteampvpConfig") or {}
    t_aw = (tp_cfg.get("times_award") or {}).get("5") or [[200000024, 300], [200000002, 200000]]
    kf_awards = [
        [int(p[0]), max(1, int(p[1]) // 2)]
        for p in t_aw
        if isinstance(p, (list, tuple)) and len(p) >= 2 and int(p[0]) > 0
    ] + [[201000002, 50]]
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pvp_opponent_squad(f"kf3v3_{target_tid}_{enemy.get('team_name', '')}", opp_power=int(enemy.get("all_power", 0) or _role_combat(state)), count=5),
        fight_type=FIGHT_TYPE_KF3V3,
        battle_id=FIGHT_TYPE_KF3V3 * 1_000_000 + (target_tid % 10000),
        rname=str(enemy["team_name"]),
        awards=kf_awards,
        enemy_scale=0.65,
    )
    win = int(fight_dict["result"]) == 1
    delta = 30 if win else 10
    now = int(time.time())
    granted: list[tuple[int, int]] = []
    fought = [False]

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        kf = st.get("kf3v3")
        if not isinstance(kf, dict):
            kf = {}
            st["kf3v3"] = kf
        if int(kf.get("challge_count", 0) or 0) >= 10:
            return
        fought[0] = True
        vid = battle_engine.record_battle_video(st, fight_dict)
        kf["score"] = int(kf.get("score", 1000) or 1000) + delta
        if win:
            kf["rank"] = max(1, int(kf.get("rank", 50) or 50) - 2)
        kf["challge_count"] = int(kf.get("challge_count", 0) or 0) + 1
        recs = kf.get("records")
        if not isinstance(recs, list):
            recs = []
            kf["records"] = recs
        recs.insert(
            0,
            {
                "jl_id": len(recs) + 1,
                "time": now,
                "suc": 1 if win else 0,
                "challge_type": 1,
                "enemy_team_id": target_tid,
                "enemy_name": enemy["team_name"],
                "video_id": str(vid),
                "score": kf["score"],
                "rank": int(kf.get("rank", 50) or 50),
            },
        )
        del recs[20:]
        granted.extend(_grant_awards(st, kf_awards))

    state = player_state.mutate_player(sess.uid, _mutate)
    if not fought[0]:
        return [("SEND", 35112, proto_schema.encode_by_id(35112, {"suc": 0, "is_tiao": is_tiao, "lists": []}))]
    my_team = _kf3v3_my_team(state, force_build=True)
    re_lists = [
        {
            "team_name": str(my_team["team_name"]),
            "j_fen": int(my_team["j_fen"]),
            "index": int(my_team["ind_num"]),
            "lists": [m["players"] for m in my_team["teams"]],
            "ca_player": str(my_team["cap_playerid"]),
            "cha_fen": delta,
        },
        {
            "team_name": str(enemy["team_name"]),
            "j_fen": int(enemy["j_fen"]),
            "index": int(enemy["ind_num"]),
            "lists": [m["players"] for m in enemy["teams"]],
            "ca_player": str(enemy["cap_playerid"]),
            "cha_fen": -delta if win else 0,
        },
    ]
    return [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        (
            "SEND",
            35112,
            proto_schema.encode_by_id(35112, {"suc": 1 if win else 0, "is_tiao": is_tiao, "lists": re_lists}),
        ),
        *handlers.push_award_and_sync(state, granted, award_type=1),
    ]


_KF3V3_COUNT_TARGETS = ("1", "3", "5", "10")


def _kf3v3_challge_num(state: dict[str, Any]) -> int:
    kf = _dict_ro(state, "kf3v3")
    return int(kf.get("challge_count", 0) or 0)


def _handle_15113_kf3v3_coawards(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_KF3v3CoAwards_Send", body)
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    kf = _dict_ro(state, "kf3v3")
    cnum = _kf3v3_challge_num(state)
    claimed = {str(x) for x in _list_ro(kf, "awards_claimed")}
    awards = [
        {"key": t, "value": 2 if t in claimed else (1 if cnum >= int(t) else 0)}
        for t in _KF3V3_COUNT_TARGETS
    ]
    day_award = ";".join(f"{t},{cnum}" for t in _KF3V3_COUNT_TARGETS)
    return [
        (
            "SEND",
            35113,
            proto_schema.encode_by_id(35113, {"challge_num": cnum, "awards": awards, "day_award": day_award}),
        )
    ]


def _handle_15114_kf3v3_getaward(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_KF3v3GetAward_Send", body) if body else {"key_str": "1"}
    key_str = str(req.get("key_str", "1") or "1")
    if key_str not in _KF3V3_COUNT_TARGETS:
        return [("SEND", 35114, proto_schema.encode_by_id(35114, {"suc": 0}))]
    ro = _load_pvp_readonly_view(sess.uid)
    ro_kf = ro.get("kf3v3") if isinstance(ro.get("kf3v3"), dict) else {}
    ro_cnum = _kf3v3_challge_num(ro)
    ro_claimed = {str(x) for x in (ro_kf.get("awards_claimed") or [])} if isinstance(ro_kf.get("awards_claimed"), list) else set()
    if ro_cnum < int(key_str) or key_str in ro_claimed:
        return [("SEND", 35114, proto_schema.encode_by_id(35114, {"suc": 0}))]

    granted: list[tuple[int, int]] = []
    suc = 0

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal suc
        player_state.ensure_welfare_period_resets(st)
        if key_str not in _KF3V3_COUNT_TARGETS:
            return
        kf = st.get("kf3v3")
        if not isinstance(kf, dict):
            kf = {}
            st["kf3v3"] = kf
        cnum = _kf3v3_challge_num(st)
        need = int(key_str)
        claimed = kf.get("awards_claimed")
        if not isinstance(claimed, list):
            claimed = []
            kf["awards_claimed"] = claimed
        if cnum >= need and key_str not in [str(x) for x in claimed]:
            claimed.append(key_str)
            stp = config_loader.get_table("serviceteampvpConfig") or {}
            ta_map = stp.get("times_award") or {}
            tier_aw = ta_map.get(key_str) or ta_map.get("5" if need <= 5 else "10") or [[200000024, 300], [200000002, 200000]]
            granted.extend(_grant_awards(st, tier_aw))
            suc = 1

    state = player_state.mutate_player(sess.uid, _mutate)
    pkts: list[tuple[str, int, bytes]] = [
        ("SEND", 35114, proto_schema.encode_by_id(35114, {"suc": suc})),
    ]
    if granted:
        pkts.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return pkts


def _handle_15115_kf3v3_jl(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_KF3v3ChallgeJL_Send", body)
    state = player_state.load_player(sess.uid)
    kf = _dict_ro(state, "kf3v3")
    my_team = _kf3v3_my_team(state, force_build=True)
    enemy_teams = _kf3v3_enemy_teams(6)
    recs = [r for r in _list_ro(kf, "records") if isinstance(r, dict)][:20]
    out_list: list[dict[str, Any]] = []
    for idx, r in enumerate(recs):
        etid = int(r.get("enemy_team_id", 2001) or 2001)
        enemy = next((t for t in enemy_teams if int(t["team_id"]) == etid), enemy_teams[0])
        ms = [
            f"{my_team['all_power']}_{r.get('score', my_team['j_fen'])}_{r.get('rank', my_team['ind_num'])}_{my_team['team_name']}_{my_team['cap_playerid']}",
            f"{enemy['all_power']}_{enemy['j_fen']}_{enemy['ind_num']}_{enemy['team_name']}_{enemy['cap_playerid']}",
        ]
        out_list.append(
            {
                "my_teams": my_team["teams"],
                "suc": int(r.get("suc", 1)),
                "time": int(r.get("time", int(time.time()))),
                "challge_type": int(r.get("challge_type", 1)),
                "jl_id": int(r.get("jl_id", idx + 1)),
                "ms": ms,
                "emy_teams": enemy["teams"],
            }
        )
    return [("SEND", 35115, proto_schema.encode_by_id(35115, {"lists": out_list, "suc": 1}))]


def _handle_15116_kf3v3_lxdata(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_KF3v3LXData_Send", body) if body else {"ji_id": 1}
    ji_id = int(req.get("ji_id", 1) or 1)
    state = player_state.load_player(sess.uid)
    kf = _dict_ro(state, "kf3v3")
    recs = [r for r in _list_ro(kf, "records") if isinstance(r, dict)][:20]
    rec = next((r for r in recs if int(r.get("jl_id", 0) or 0) == ji_id), recs[0] if recs else {})
    vid = str(rec.get("video_id", "1") or "1")
    my_team = _kf3v3_my_team(state, force_build=True)
    enemy_teams = _kf3v3_enemy_teams(6)
    etid = int(rec.get("enemy_team_id", 2001) or 2001)
    enemy = next((t for t in enemy_teams if int(t["team_id"]) == etid), enemy_teams[0])
    saved = _dict_ro(state, "battle_videos").get(vid)
    if not isinstance(saved, dict) or not saved.get("wave_infos"):
        saved = battle_engine.solve_generic_battle(
            state,
            enemy_cids=_build_pvp_opponent_squad(f"kf3v3_lx_{etid}_{vid}", opp_power=_role_combat(state), count=5),
            fight_type=FIGHT_TYPE_KF3V3,
            battle_id=FIGHT_TYPE_KF3V3 * 1_000_000 + 1,
            rname=str(enemy["team_name"]),
            enemy_scale=0.65,
        )
    rec_suc = 1 if int(rec.get("suc", int(saved.get("result", 1)))) == 1 else 0
    now = int(rec.get("time", int(time.time())))
    lx_items = []
    for rnd in range(min(3, max(1, len(my_team["teams"])))):
        mp = my_team["teams"][rnd % len(my_team["teams"])]["players"]
        ep = enemy["teams"][rnd % len(enemy["teams"])]["players"]
        lx_items.append(
            {
                "form_list": list(saved.get("player_infos") or []),
                "vo_id": vid,
                "suc_num": rec_suc,
                "cri_num": int(saved.get("round", 3) or 3),
                "timer": now,
                "emy_player": ep,
                "my_player": mp,
                "blood": "100" if rec_suc == 1 else "0",
                "hurt_id": str(rnd + 1),
            }
        )
    return [
        (
            "SEND",
            35116,
            proto_schema.encode_by_id(
                35116,
                {
                    "lists": lx_items,
                    "my_suc": len(lx_items) if rec_suc == 1 else 0,
                    "name_str": [str(my_team["team_name"]), str(enemy["team_name"])],
                },
            ),
        )
    ]


def _handle_15117_kf3v3_video(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_KFVideo_Send", body) if body else {"video_id": "1"}
    vid = str(req.get("video_id", "1") or "1")
    state = player_state.load_player(sess.uid)
    saved = _dict_ro(state, "battle_videos").get(vid)
    if isinstance(saved, dict) and saved.get("wave_infos"):
        fight_dict = saved
    else:
        det_seed = sum(ord(ch) * (i + 1) for i, ch in enumerate(vid)) + FIGHT_TYPE_KF3V3 * 131
        fight_dict = battle_engine.solve_generic_battle(
            state,
            enemy_cids=_build_pvp_opponent_squad(f"kf3v3_vid_{vid}", opp_power=_role_combat(state), count=5),
            fight_type=FIGHT_TYPE_KF3V3,
            battle_id=FIGHT_TYPE_KF3V3 * 1_000_000 + (int(vid) % 10000 if vid.isdigit() else 1),
            rname="跨服3v3录像",
            enemy_scale=0.65,
            seed=det_seed,
        )
    return [("PUSH", 50001, proto_schema.encode_by_id(50001, {**fight_dict, "is_video": 1}))]


# ---------- KingWar (173xx) ----------


def _king_war_entries(state: dict[str, Any], count: int = 8) -> list[dict[str, Any]]:
    robots = _sorted_robots()[:count]
    entries: list[dict[str, Any]] = []
    for idx, (rid, rob) in enumerate(robots, 1):
        pid = f"rob{rid}"
        vis_id = f"6020000{((idx - 1) % 3) + 1}"
        entries.append(
            {
                "rank": idx,
                "rid": rid,
                "pid": pid,
                "head": _robot_head_id(rob),
                "hf": "60100001",
                "srv": (idx % 3) + 1,
                "name": str(rob.get("name", f"王者{idx}")).replace("_", ""),
                "lv": int(rob.get("lv", 60) or 60),
                "vip": idx % 6,
                "pwr": int(rob.get("capability", 50000) or 50000),
                "scr": max(1000, 1800 - idx * 80),
                "vis": vis_id,
                "guild": "昆仑仙宗",
                "cheers": 200 - idx * 10,
                "rob": rob,
            }
        )
    return entries


def _build_king_war_info(state: dict[str, Any]) -> dict[str, Any]:
    kw = state.get("king_war") or {}
    entries = _king_war_entries(state, count=8)
    rank_list = [
        {
            "key": str(e["rank"]),
            "value": f"{e['pid']}_{e['head']}_{e['hf']}_{e['srv']}_{e['name']}_{e['pwr']}_{e['scr']}",
        }
        for e in entries
    ]
    whole_list = [
        {
            "key": str(e["rank"]),
            "value": f"{e['pid']}_{e['name']}_{e['pwr']}_{e['vis']}_0",
        }
        for e in entries[:3]
    ]
    used = int(kw.get("used_today", len(kw.get("records") or [])) or 0)
    buys = int(kw.get("buys", 0) or 0)
    score = int(kw.get("score", 1000) or 1000)
    rank = int(kw.get("rank", 50) or 50)
    return {
        "rank_list": rank_list,
        "fight_num": max(0, 5 + buys - used),
        "buy_num": buys,
        "my_info": f"{rank}_{score}",
        "timer": max(60, int(kw.get("timer", 3600) or 3600)),
        "is_fight": 1,
        "saiqu": max(1, min(3, int(kw.get("saiqu", 1) or 1))),
        "dec_info": 2 if kw.get("declare") else 1,
        "time_info": "00:00_23:59",
        "whole_list": whole_list,
    }


def _build_king_war_cheer_infos(state: dict[str, Any]) -> list[dict[str, str]]:
    kw = state.get("king_war") or {}
    cheers = {str(x) for x in (kw.get("cheers") or [])}
    return [
        {
            "key": str(e["rank"]),
            "value": (
                f"{e['pid']}_{e['head']}_{e['hf']}_{e['srv']}_{e['name']}_"
                f"{e['pwr']}_{e['cheers'] + (1 if e['pid'] in cheers else 0)}_{1 if e['pid'] in cheers else 0}"
            ),
        }
        for e in _king_war_entries(state, count=8)
    ]


def _build_king_war_guess_infos(state: dict[str, Any]) -> list[dict[str, str]]:
    kw = state.get("king_war") or {}
    guesses = {str(x) for x in (kw.get("guesses") or [])}
    return [
        {
            "key": str(e["rank"]),
            "value": (
                f"{e['pid']}_{e['head']}_{e['hf']}_{e['srv']}_{e['name']}_"
                f"{e['pwr']}_{1 if e['pid'] in guesses else 0}_{((e['rank'] - 1) % 3) + 1}"
            ),
        }
        for e in _king_war_entries(state, count=8)
    ]


def _king_war_team_packets(state: dict[str, Any]) -> list[tuple[str, int, bytes]]:
    """Push 50005 team packets for KingWar team IDs (54..59) falling back to team 1 lineup."""
    teams = state.get("teams") or {}
    t1 = teams.get("1") or {}
    out: list[tuple[str, int, bytes]] = []
    for tid in (54, 55, 56, 57, 58, 59):
        src = teams.get(str(tid)) or t1
        out.append(
            (
                "PUSH",
                50005,
                proto_schema.encode_by_id(
                    50005,
                    {
                        "team": tid,
                        "form": {
                            "form_id": int(src.get("form_id", 1) or 1),
                            "form_list": list(src.get("form_list") or []),
                            "combat": int(src.get("combat", 0) or 0),
                            "jialiid": int(src.get("jialiid", 0) or 0),
                        },
                    },
                ),
            )
        )
    return out


def _king_war_timer_packet(kind: str = "PUSH", state: dict[str, Any] | None = None) -> tuple[str, int, bytes]:
    kw = (state or {}).get("king_war") or {}
    saiqu = max(1, min(3, int(kw.get("saiqu", 1) or 1)))
    kw_type = max(1, min(3, int(kw.get("type", 2) or 2)))
    timer = max(60, int(kw.get("timer", 3600) or 3600))
    sign = int(kw.get("sign", 1) if kw.get("sign") is not None else 1)
    return (
        kind,
        37306,
        proto_schema.encode_by_id(37306, {"type": kw_type, "timer": timer, "saiqu": saiqu, "sign": sign}),
    )


def _handle_17301_king_war_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_King_War_Info", body)
    view = _load_pvp_readonly_view(sess.uid)
    kw = view.get("king_war") if isinstance(view.get("king_war"), dict) else {}
    if not kw.get("saiqu") or not kw.get("type"):
        def _init_saiqu(st: dict[str, Any]) -> None:
            player_state.ensure_welfare_period_resets(st)
            k = st.get("king_war")
            if not isinstance(k, dict):
                k = {}
                st["king_war"] = k
            k.setdefault("saiqu", 1)
            k.setdefault("type", 2)
            k.setdefault("sign", 1)

        view = player_state.mutate_player(sess.uid, _init_saiqu)
    return [
        _king_war_timer_packet("PUSH", view),
        ("SEND", 37301, proto_schema.encode_by_id(37301, _build_king_war_info(view))),
        *_king_war_team_packets(view),
    ]


def _handle_17302_king_war_cheer(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_King_War_Cheer", body)
    state = _load_pvp_readonly_view(sess.uid)
    return [("SEND", 37302, proto_schema.encode_by_id(37302, {"success": 1, "infos": _build_king_war_cheer_infos(state)}))]


def _handle_17303_king_war_guess(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_King_War_Guess", body)
    state = _load_pvp_readonly_view(sess.uid)
    return [("SEND", 37303, proto_schema.encode_by_id(37303, {"success": 1, "infos": _build_king_war_guess_infos(state)}))]


def _handle_17304_king_war_action(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_King_War_Action", body) if body else {}
    act_type = int(req.get("type", 0) or 0)
    pid = str(req.get("player_id", "") or "").strip()
    if act_type not in (1, 2):
        state = player_state.load_player_with_resets(sess.uid, persist=False)
        return [
            (
                "SEND",
                37303,
                proto_schema.encode_by_id(
                    37303, {"success": 0, "infos": _build_king_war_guess_infos(state)}
                ),
            )
        ]
    granted: list[tuple[int, int]] = []
    sbm = config_loader.get_table("serviceBoxMatchConfig") or {}
    worship_aw = list(sbm.get("worship_award") or [[200000022, 50]])
    guess_cfg = sbm.get("guess") or {}
    guess_coins = max(10, int(guess_cfg.get("coins", 60) or 60))
    odds_min = float(guess_cfg.get("odds_min", 1.5) or 1.5)
    act_ok = [0]

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        kw = st.setdefault("king_war", {})
        today_str = time.strftime("%Y-%m-%d", time.localtime())
        if kw.get("action_date") != today_str:
            kw["action_date"] = today_str
            kw["cheers"] = []
            kw["guesses"] = []
        valid_pids = {str(e["pid"]) for e in _king_war_entries(st, count=16)}
        if not pid or pid not in valid_pids:
            return
        actions = kw.setdefault("actions", [])
        tag = f"{act_type}_{pid}"
        bucket = "cheers" if act_type == 1 else "guesses"
        lst = kw.setdefault(bucket, [])
        if act_type == 2:
            # Guess: valid entry only, idempotent per target, capped at 3 per day with cross-day reset
            if pid in lst or len(lst) >= 3:
                return
            stake = 600
            if not player_state.modify_currency(st, 200000002, -stake):
                return
            lst.append(pid)
            if tag not in actions:
                actions.append(tag)
            won = (len(lst) % 2) == 1
            if won:
                granted.extend(_grant_awards(st, [[200000002, int(round(stake * odds_min))], [200000022, guess_coins]]))
            else:
                granted.extend(_grant_awards(st, [[200000022, max(10, guess_coins // 2)]]))
            act_ok[0] = 1
        else:
            if pid in lst or len(lst) >= 3:
                return
            lst.append(pid)
            if tag not in actions:
                actions.append(tag)
            granted.extend(_grant_awards(st, worship_aw))
            act_ok[0] = 1
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    resp_id = 37302 if act_type == 1 else 37303
    infos = _build_king_war_cheer_infos(state) if act_type == 1 else _build_king_war_guess_infos(state)
    pkts: list[tuple[str, int, bytes]] = [
        ("SEND", resp_id, proto_schema.encode_by_id(resp_id, {"success": act_ok[0], "infos": infos})),
    ]
    if granted:
        pkts.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    pkts.extend(_sync_power_packets(state))
    return pkts


def _handle_17305_king_war_finalist(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_King_War_Finalist", body)
    state = player_state.load_player(sess.uid)
    kw = state.get("king_war") or {}
    recs = kw.get("records") or []
    wins = sum(1 for r in recs if int(r.get("win", 0) or 0) == 1)
    losses = max(0, len(recs) - wins)
    score = int(kw.get("score", 1000) or 1000)
    entries = _king_war_entries(state, count=4)
    race_list = []
    for idx in range(0, min(4, len(entries) - 1), 2):
        left = entries[idx]
        right = entries[idx + 1]
        race_list.append(
            {
                "id": str(FIGHT_TYPE_WORLDSPORTS * 1_000_000 + idx + 1),
                "left_info": f"{left['pid']}_{left['head']}_{left['hf']}_1_{left['srv']}_{left['name']}",
                "right_info": f"{right['pid']}_{right['head']}_{right['hf']}_0_{right['srv']}_{right['name']}",
                "saiqu": 1,
                "left_team": [{"type": 1, "power": left["pwr"], "team_list": _robot_partner_infos(left["rid"], left["rob"], 5)}],
                "right_team": [{"type": 1, "power": right["pwr"], "team_list": _robot_partner_infos(right["rid"], right["rob"], 5)}],
            }
        )
    return [
        (
            "SEND",
            37305,
            proto_schema.encode_by_id(
                37305, {"my_info": f"{wins}_{losses}_{score}", "race_list": race_list, "type": 1}
            ),
        )
    ]


def _handle_17306_king_war_timer(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_King_War_Timer", body)
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    return [_king_war_timer_packet("SEND", state)]


def _handle_17307_king_war_record(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_King_War_Record", body)
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    r_pid = str(role.get("player_id", state.get("uid", "10001"))).replace("_", "")
    r_name = str(role.get("role_name") or role.get("name") or "山海天骄").replace("_", "")
    r_head = role.get("head") or role.get("head_id") or "60000016"
    my_info = (
        f"{r_pid}_{r_head}_"
        f"{role.get('head_frame', '60100001')}_{r_name}_{role.get('server_id', 1)}"
    )
    recs = (state.get("king_war") or {}).get("records") or []
    out = [
        {
            "left_info": str(r.get("left_info") or my_info),
            "right_info": str(r.get("right_info") or my_info),
            "timer": int(r.get("timer", int(time.time()))),
            "score": int(r.get("score", 25)),
            "type": int(r.get("type", 1)),
            "win": int(r.get("win", 1)),
        }
        for r in recs
    ]
    return [("SEND", 37307, proto_schema.encode_by_id(37307, {"success": 1, "records": out}))]


def _handle_17308_king_war_final_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_King_War_Final_Info", body)
    state = player_state.load_player(sess.uid)
    entries = _king_war_entries(state, count=6)

    def _pair(a: dict[str, Any], b: dict[str, Any], fid: int) -> dict[str, Any]:
        return {
            "leftmes": f"{a['pid']}_{a['head']}_{a['name']}",
            "rigthmes": f"{b['pid']}_{b['head']}_{b['name']}",
            "fightId": str(FIGHT_TYPE_WORLDSPORTS * 1_000_000 + fid),
            "suc": 1,
        }

    infos = {
        "tensa": [_pair(entries[0], entries[1], 1)],
        "tensb": [_pair(entries[2], entries[3], 2)],
        "tensc": [_pair(entries[4], entries[5], 3)],
    }
    return [("SEND", 37308, proto_schema.encode_by_id(37308, {"infos": infos, "success": 1}))]


def _handle_17309_king_war_player(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_King_War_Player", body) if body else {"player_id": "rob1", "type": 1}
    pid = str(req.get("player_id", "rob1") or "rob1")
    state = player_state.load_player(sess.uid)
    role = state.get("role", {})
    my_pid = str(role.get("player_id", state.get("uid", "10001")))
    my_name = str(role.get("role_name") or role.get("name") or "山海天骄").replace("_", "")
    my_head = role.get("head") or role.get("head_id") or "60000016"
    my_vip = int(role.get("vip_level", role.get("vip", 0)) or 0)
    if pid == my_pid or pid.replace("_", "") == my_pid.replace("_", ""):
        infos = (
            f"{my_head}_{role.get('head_frame', '60100001')}_"
            f"{my_vip}_{role.get('server_id', 1)}_{my_name}_昆仑仙宗_{role.get('level', 1)}"
        )
        team_list = [{"type": 1, "power": _role_combat(state), "team_list": _my_partner_infos(state, 5)}]
    else:
        entries = _king_war_entries(state, count=8)
        e = next((x for x in entries if x["pid"] == pid or f"rob_{x['rid']}" == pid), entries[0])
        infos = f"{e['head']}_{e['hf']}_{e['vip']}_{e['srv']}_{e['name']}_{e['guild']}_{e['lv']}"
        team_list = [{"type": 1, "power": e["pwr"], "team_list": _robot_partner_infos(e["rid"], e["rob"], 5)}]
    return [("SEND", 37309, proto_schema.encode_by_id(37309, {"player_id": pid, "infos": infos, "team_list": team_list}))]


def _handle_17310_king_war_buy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_King_War_Buy", body) if body else {"count": 1}
    raw_cnt = int(req["count"]) if "count" in req and req.get("count") is not None else 1
    if raw_cnt <= 0:
        state = player_state.load_player(sess.uid)
        player_state.ensure_welfare_period_resets(state)
        kw = state.get("king_war") or {}
        buys = int(kw.get("buys", 0) or 0)
        used = int(kw.get("used_today", len(kw.get("records") or [])) or 0)
        return [
            (
                "SEND",
                37310,
                proto_schema.encode_by_id(37310, {"fight_num": max(0, 5 + buys - used), "buy_num": buys}),
            )
        ]
    count = min(10, raw_cnt)
    counts = [5, 0]

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        kw = st.setdefault("king_war", {})
        cur_buys = int(kw.get("buys", 0) or 0)
        used = int(kw.get("used_today", len(kw.get("records") or [])) or 0)
        if cur_buys + count <= 10 and player_state.modify_currency(st, 200000003, -50 * count):
            kw["buys"] = cur_buys + count
        counts[0] = max(0, 5 + int(kw.get("buys", 0) or 0) - used)
        counts[1] = int(kw.get("buys", 0) or 0)

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 37310, proto_schema.encode_by_id(37310, {"fight_num": counts[0], "buy_num": counts[1]})),
        *_sync_packets(state),
    ]


def _handle_17311_king_war_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_King_War_Award", body) if body else {"type": 1}
    req_type = int(req.get("type", 1) or 1)
    granted: list[tuple[int, int]] = []
    if req_type != 2:
        state = player_state.load_player(sess.uid)
        is_claimed = 1 if (2 in ((state.get("king_war") or {}).get("awards_claimed") or [])) else 0
        return [("SEND", 37311, proto_schema.encode_by_id(37311, {"type": req_type, "is_get": is_claimed, "info": "1_1_1"}))]

    def _mutate(st: dict[str, Any]) -> None:
        kw = st.setdefault("king_war", {})
        claimed = kw.setdefault("awards_claimed", [])
        if 2 not in claimed:
            claimed.append(2)
            sbm = config_loader.get_table("serviceBoxMatchConfig") or {}
            kw_aw = (sbm.get("award_rank") or {}).get("4-4") or [[200000022, 6000], [200000002, 360000]]
            granted.extend(_grant_awards(st, list(kw_aw) + [[201000002, 100]]))
            player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    is_claimed = 1 if (2 in ((state.get("king_war") or {}).get("awards_claimed") or [])) else 0
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 37311, proto_schema.encode_by_id(37311, {"type": req_type, "is_get": is_claimed, "info": "1_1_1"})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
        packets.extend(_sync_power_packets(state))
    return packets


def _handle_17312_king_war_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_King_War_Fight", body)
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    kw_pre = state.get("king_war") or {}
    used_pre = int(kw_pre.get("used_today", len(kw_pre.get("records") or [])) or 0)
    buys_pre = int(kw_pre.get("buys", 0) or 0)
    if 5 + buys_pre - used_pre <= 0:
        return [("SEND", 37301, proto_schema.encode_by_id(37301, _build_king_war_info(state)))]
    kw_entries = _king_war_entries(state, count=8)
    kw_rank_pre = max(1, int(kw_pre.get("rank", 50) or 50))
    opp = kw_entries[(used_pre + kw_rank_pre) % len(kw_entries)]
    kw_tier = 1 if kw_rank_pre <= 3 else (2 if kw_rank_pre <= 10 else (3 if kw_rank_pre <= 30 else 4))
    kw_fight_aw = _resolve_rank_tier_awards(
        "serviceBoxMatchConfig", kw_tier, scale=0.05, fallback=[[200000022, 200], [200000002, 40000]]
    ) + [[201000002, 60]]
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pvp_opponent_squad(f"kingwar_{opp['pid']}_{used_pre}", opp_power=int(opp.get("pwr", 0) or _role_combat(state)), count=5),
        fight_type=FIGHT_TYPE_KINGWAR,
        battle_id=FIGHT_TYPE_KINGWAR * 1_000_000 + 7312 + (used_pre % 100),
        rname=opp["name"],
        awards=kw_fight_aw,
        enemy_scale=0.65,
    )
    win = int(fight_dict["result"]) == 1
    delta = 25 if win else 5
    now = int(time.time())
    role = state.get("role", {})
    r_pid = str(role.get("player_id", state.get("uid", "10001"))).replace("_", "")
    r_name = str(role.get("role_name") or role.get("name") or "山海天骄").replace("_", "")
    r_head = role.get("head") or role.get("head_id") or "60000016"
    left_info = (
        f"{r_pid}_{r_head}_"
        f"{role.get('head_frame', '60100001')}_{r_name}_{role.get('server_id', 1)}"
    )
    right_info = f"{opp['pid']}_{opp['head']}_{opp['hf']}_{opp['name']}_{opp['srv']}"
    granted: list[tuple[int, int]] = []
    score_holder = [1000]
    fought = [False]

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        kw = st.setdefault("king_war", {})
        cur_used = int(kw.get("used_today", len(kw.get("records") or [])) or 0)
        cur_buys = int(kw.get("buys", 0) or 0)
        if 5 + cur_buys - cur_used <= 0:
            return
        fought[0] = True
        battle_engine.record_battle_video(st, fight_dict)
        kw["used_today"] = cur_used + 1
        kw["score"] = int(kw.get("score", 1000) or 1000) + delta
        if win:
            kw["rank"] = max(1, int(kw.get("rank", 50) or 50) - 2)
        score_holder[0] = kw["score"]
        recs = kw.setdefault("records", [])
        recs.insert(
            0,
            {
                "left_info": left_info,
                "right_info": right_info,
                "timer": now,
                "score": delta,
                "type": 1,
                "win": 1 if win else 0,
                "video_id": str(fight_dict.get("uid") or now),
            },
        )
        del recs[20:]
        granted.extend(_grant_awards(st, kw_fight_aw))
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    if not fought[0]:
        return [("SEND", 37301, proto_schema.encode_by_id(37301, _build_king_war_info(state)))]
    opp_teams = [{"type": 1, "power": opp["pwr"], "team_list": _robot_partner_infos(opp["rid"], opp["rob"], 5)}]
    opp_infos = f"{opp['pid']}_{opp['srv']}_{opp['name']}_{opp['vis']}_{opp['scr']}"
    return [
        _king_war_timer_packet("PUSH"),
        *_king_war_team_packets(state),
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        (
            "SEND",
            37312,
            proto_schema.encode_by_id(
                37312,
                {"msg": 1, "team_list": opp_teams, "infos": opp_infos, "score": score_holder[0]},
            ),
        ),
        *handlers.push_award_and_sync(state, granted, award_type=1),
        *_sync_power_packets(state),
    ]


def _handle_17313_king_war_declare(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    if body:
        proto_schema.decode_msg("Req_King_War_Declare", body)
    state = player_state.load_player(sess.uid)
    kw = state.get("king_war") or {}
    role = state.get("role", {})
    dec_list: list[dict[str, str]] = []
    my_dec = str(kw.get("declare") or "")
    if my_dec:
        dec_clean = my_dec.replace("_", " ")
        r_name = str(role.get("role_name") or role.get("name") or "山海天骄").replace("_", "")
        r_head = role.get("head") or role.get("head_id") or "60000016"
        r_vip = int(role.get("vip_level", role.get("vip", 0)) or 0)
        dec_list.append(
            {
                "key": str(role.get("player_id", state.get("uid", "10001"))),
                "value": (
                    f"{r_head}_{role.get('head_frame', '60100001')}_"
                    f"{r_name}_{role.get('level', 1)}_{r_vip}_"
                    f"{role.get('server_id', 1)}_{_role_combat(state)}_{dec_clean}"
                ),
            }
        )
    for e in _king_war_entries(state, count=4):
        dec_list.append(
            {
                "key": e["pid"],
                "value": f"{e['head']}_{e['hf']}_{e['name']}_{e['lv']}_{e['vip']}_{e['srv']}_{e['pwr']}_王者必胜！",
            }
        )
    return [("SEND", 37313, proto_schema.encode_by_id(37313, {"success": 1, "dec_list": dec_list}))]


def _handle_17314_king_war_declare_set(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_King_War_Declare_Set", body) if body else {"dec": "王者归来"}
    dec = str(req.get("dec", "") or "")
    player_state.mutate_player(sess.uid, lambda st: st.setdefault("king_war", {}).__setitem__("declare", dec))
    return [("SEND", 37314, proto_schema.encode_by_id(37314, {"success": 1}))]


def _handle_17315_king_war_video(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_King_War_Video", body) if body else {"video_id": "1", "type": 1}
    vid = str(req.get("video_id", "1") or "1")
    state = player_state.load_player(sess.uid)
    saved = (state.get("battle_videos") or {}).get(vid)
    if isinstance(saved, dict) and saved.get("wave_infos"):
        fight_dict = saved
    else:
        det_seed = sum(ord(ch) * (i + 1) for i, ch in enumerate(vid)) + FIGHT_TYPE_KINGWAR * 131
        fight_dict = battle_engine.solve_generic_battle(
            state,
            enemy_cids=_build_pvp_opponent_squad(f"kingwar_vid_{vid}", opp_power=_role_combat(state), count=5),
            fight_type=FIGHT_TYPE_KINGWAR,
            battle_id=FIGHT_TYPE_KINGWAR * 1_000_000 + (int(vid) % 10000 if vid.isdigit() else 1),
            rname="王者之战录像",
            enemy_scale=0.65,
            seed=det_seed,
        )
    return [("PUSH", 50001, proto_schema.encode_by_id(50001, {**fight_dict, "is_video": 1}))]


def register(handlers_dict: dict[int, Any]) -> None:
    """Register all PvP subsystem handlers into ``handlers_dict``."""
    handlers_dict.update(
        {
            # Multi-team & cross-server formation (104xx)
            10403: _handle_10403_team_recommend,
            10404: _handle_10404_team_award,
            10405: _handle_10405_multi_team_change,
            10406: _handle_10406_team_kufu_change,
            # Arena (119xx)
            11901: _handle_11901_sports_info,
            11902: _handle_11902_sports_ranks,
            11903: _handle_11903_sports_addlove,
            11904: _handle_11904_sports_upemy,
            11905: _handle_11905_sports_getaward,
            11906: _handle_11906_sports_reports,
            11907: _handle_11907_sports_challenge,
            11908: _handle_11908_sports_score_award,
            # Dianfeng (122xx)
            12201: _handle_12201_dianfeng_buy,
            12202: _handle_12202_dianfeng_zhuang,
            12203: _handle_12203_toumu_baocun,
            # Video like & share (123xx - excluding 12301 registered in world_init_handlers)
            12302: _handle_12302_thum_video,
            12304: _handle_12304_share_video,
            # DaoGuan (126xx)
            12601: _handle_12601_daoguan_info,
            12602: _handle_12602_daoguan_challenge,
            12603: _handle_12603_daoguan_haoyou,
            12604: _handle_12604_daoguan_haoyou_doing,
            12605: _handle_12605_daoguan_xuan,
            12606: _handle_12606_daoguan_jinji,
            12608: _handle_12608_daoguan_shop_buy,
            12609: _handle_12609_daoguan_jump,
            # Ladder (131xx)
            13101: _handle_13101_ladder_info,
            13102: _handle_13102_ladder_refresh,
            13103: _handle_13103_ladder_challenge,
            13104: _handle_13104_ladder_glory,
            13105: _handle_13105_ladder_report_record,
            13106: _handle_13106_ladder_report,
            13107: _handle_13107_ladder_zan,
            13108: _handle_13108_ladder_buy,
            # Champion (135xx - excluding push-only 13509/13510/13512)
            13501: _handle_13501_champion_info,
            13502: _handle_13502_champion_game,
            13503: _handle_13503_champion_guess,
            13504: _handle_13504_champion_64qiang,
            13505: _handle_13505_champion_zan,
            13506: _handle_13506_champion_record,
            13507: _handle_13507_champion_barrage,
            13508: _handle_13508_champion_send,
            13511: _handle_13511_champion_into,
            # JiDao (144xx)
            14401: _handle_14401_jidao_info,
            14402: _handle_14402_jidao_person,
            14403: _handle_14403_jidao_legend,
            14404: _handle_14404_jidao_record,
            14405: _handle_14405_jidao_video,
            14406: _handle_14406_jidao_hurt,
            14407: _handle_14407_jidao_buy,
            14408: _handle_14408_jidao_get,
            14409: _handle_14409_jidao_match_info,
            14410: _handle_14410_jidao_match,
            14411: _handle_14411_jidao_fight,
            14412: _handle_14412_jidao_pass,
            14413: _handle_14413_jidao_guess,
            14414: _handle_14414_jidao_vote,
            14415: _handle_14415_jidao_rank,
            # Wending (150xx)
            15000: _handle_15000_wending_open,
            15001: _handle_15001_wending_fight_info,
            15002: _handle_15002_wending_weimian_info,
            15003: _handle_15003_wending_task,
            15004: _handle_15004_wending_fight_detail,
            15005: _handle_15005_wending_report,
            15006: _handle_15006_wending_hurt,
            15007: _handle_15007_wending_guess,
            15008: _handle_15008_wending_throw,
            15009: _handle_15009_wending_redbag,
            15010: _handle_15010_wending_redbag_record,
            15011: _handle_15011_wending_myguess,
            15012: _handle_15012_wending_season,
            # Zhulu (165xx - excluding push-only 16504)
            16500: _handle_16500_zhulu_info,
            16501: _handle_16501_zhulu_role_info,
            16502: _handle_16502_zhulu_role_list,
            16503: _handle_16503_zhulu_zan,
            16505: _handle_16505_zhulu_gift_get,
            16506: _handle_16506_zhulu_gift_list,
            # Shenqi (172xx - excluding 17201~17209/17225/17227/17230 registered in world_init_handlers)
            17210: _handle_17210_shenqi_team_up,
            17211: _handle_17211_shenqi_back,
            17212: _handle_17212_shenqi_treasure_info,
            17213: _handle_17213_shenqi_treasure_get,
            17214: _handle_17214_shenqi_fetter_info,
            17215: _handle_17215_shenqi_fetter_active,
            17216: _handle_17216_fetter_bless,
            17217: _handle_17217_shenqi_awake,
            17218: _handle_17218_shenqi_qilin,
            17219: _handle_17219_shenqi_juexing,
            17220: _handle_17220_shenqi_details,
            17221: _handle_17221_shenqi_upstate,
            17222: _handle_17222_shenqi_stone_info,
            17223: _handle_17223_shenqi_stone_up,
            17224: _handle_17224_shenqi_stone_cui,
            17226: _handle_17226_shenqi_makestone_mask,
            17228: _handle_17228_shenqi_makestone_allup,
            17229: _handle_17229_shenqi_makestone_reset,
            17231: _handle_17231_shenqi_attr,
            17232: _handle_17232_shenqi_shenjue,
            17233: _handle_17233_shenqi_link,
            # Bullring (179xx - excluding 17903/17915 registered in world_init_handlers)
            17901: _handle_17901_bullring_partner,
            17902: _handle_17902_bullring_shenqi,
            17904: _handle_17904_bullring_fight,
            17905: _handle_17905_bullring_glory,
            17906: _handle_17906_bullring_star,
            17907: _handle_17907_bullring_send,
            17908: _handle_17908_bullring_zan,
            17909: _handle_17909_bullring_record,
            17910: _handle_17910_bullring_buy,
            17911: _handle_17911_bullring_get,
            17912: _handle_17912_bullring_addition,
            17913: _handle_17913_bullring_link,
            17914: _handle_17914_bullring_team,
            17916: _handle_17916_bullring_star_zan,
            # BaHuang (182xx)
            18201: _handle_18201_bahuang_info,
            18202: _handle_18202_bahuang_report,
            18203: _handle_18203_prebahuang_info,
            18204: _handle_18204_bahuang_addlove,
            18205: _handle_18205_bahuang_team_invis,
            18206: _handle_18206_bahuang_invis_team,
            18207: _handle_18207_bahuang_refresh,
            18208: _handle_18208_bahuang_getaward,
            18209: _handle_18209_bahuang_fight_info,
            18210: _handle_18210_bahuang_send,
            18211: _handle_18211_bahuang_change_team,
            # WeiMian (195xx - excluding push-only 19504)
            19501: _handle_19501_weimian_enter,
            19502: _handle_19502_weimian_signup,
            19503: _handle_19503_weimian_challenge,
            19505: _handle_19505_weimian_record,
            19506: _handle_19506_weimian_record_rank,
            19507: _handle_19507_weimian_preview,
            19508: _handle_19508_weimian_report,
            # Contest (197xx)
            19701: _handle_19701_contest_info,
            19702: _handle_19702_contest_fight_info,
            19703: _handle_19703_contest_team_info,
            19704: _handle_19704_contest_team_change,
            19705: _handle_19705_contest_16_info,
            19706: _handle_19706_contest_rank,
            19707: _handle_19707_contest_video,
            # KF3v3 (151xx)
            15101: _handle_15101_kf3v3_init,
            15102: _handle_15102_kf3v3_ranks,
            15103: _handle_15103_kf3v3_zudui,
            15104: _handle_15104_kf3v3_do,
            15105: _handle_15105_kf3v3_baoming,
            15106: _handle_15106_kf3v3_out,
            15107: _handle_15107_kf3v3_doteam,
            15108: _handle_15108_kf3v3_mes,
            15109: _handle_15109_kf3v3_player,
            15110: _handle_15110_kf3v3_doplayer,
            15111: _handle_15111_kf3v3_mydo,
            15112: _handle_15112_kf3v3_challenge,
            15113: _handle_15113_kf3v3_coawards,
            15114: _handle_15114_kf3v3_getaward,
            15115: _handle_15115_kf3v3_jl,
            15116: _handle_15116_kf3v3_lxdata,
            15117: _handle_15117_kf3v3_video,
            # KingWar (173xx)
            17301: _handle_17301_king_war_info,
            17302: _handle_17302_king_war_cheer,
            17303: _handle_17303_king_war_guess,
            17304: _handle_17304_king_war_action,
            17305: _handle_17305_king_war_finalist,
            17306: _handle_17306_king_war_timer,
            17307: _handle_17307_king_war_record,
            17308: _handle_17308_king_war_final_info,
            17309: _handle_17309_king_war_player,
            17310: _handle_17310_king_war_buy,
            17311: _handle_17311_king_war_award,
            17312: _handle_17312_king_war_fight,
            17313: _handle_17313_king_war_declare,
            17314: _handle_17314_king_war_declare_set,
            17315: _handle_17315_king_war_video,
        }
    )
