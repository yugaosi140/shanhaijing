"""PvE subsystem protocol handlers (105xx adventure ext, 109xx daily FB, 116xx tower, 121xx violence, 129xx camp story)."""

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

FIGHT_TYPE_TOWER = 402
FIGHT_TYPE_DAILY_FB = 403
FIGHT_TYPE_VIOLENCE = 405
FIGHT_TYPE_CAMP_STORY = 408

_GUAJI_CIDS = (200000001, 200000009, 200000002, 200000006)
_PREV_10504_HANDLER: Any = None
_PREV_10505_HANDLER: Any = None


_PVE_ROSTER_BY_CAMP: dict[int, list[int]] | None = None


def _get_pve_roster_by_camp() -> dict[int, list[int]]:
    """Build deterministic camp-grouped pool of real playable 5-star+ beasts from partnerConfig."""
    global _PVE_ROSTER_BY_CAMP
    if _PVE_ROSTER_BY_CAMP is not None:
        return _PVE_ROSTER_BY_CAMP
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
        for cid in sorted(cids):
            sp = cid // 100
            if sp in seen_sp:
                continue
            seen_sp.add(sp)
            picked.append(cid)
        cleaned[camp] = sorted(picked) if picked else [12010105, 12020105, 12030105, 12040105, 12050105]
    _PVE_ROSTER_BY_CAMP = cleaned
    return cleaned


def _build_pve_enemy_squad(
    seed_key: int,
    primary_cid: int = 0,
    count: int = 5,
    preferred_camp: int = 0,
) -> list[int]:
    """Build a varied, themed real enemy lineup from partnerConfig around ``primary_cid``."""
    pc = config_loader.get_table("partnerConfig") or {}
    by_camp = _get_pve_roster_by_camp()
    c = max(1, min(5, int(count)))
    squad: list[int] = []
    lead_camp = int(preferred_camp or 0)
    if primary_cid > 0 and str(primary_cid) in pc:
        squad.append(int(primary_cid))
        if lead_camp <= 0:
            lead_camp = int((pc.get(str(primary_cid)) or {}).get("camp", 1) or 1)
    if lead_camp not in (1, 2, 3, 4, 5):
        lead_camp = (abs(int(seed_key)) % 5) + 1
    pri_pool = by_camp.get(lead_camp) or by_camp[1]
    sec_pool = by_camp.get((lead_camp % 5) + 1) or by_camp[1]
    base_idx = abs(int(seed_key)) * 13 + 5
    while len(squad) < c:
        # When preferred_camp is explicitly set (e.g. Camp Trial / Camp Story), keep full squad on-camp
        pool = pri_pool if (preferred_camp > 0 or len(squad) < 3) else sec_pool
        cand = pool[(base_idx + len(squad) * 7) % len(pool)]
        if cand in squad:
            for alt in pool:
                if alt not in squad:
                    cand = alt
                    break
        squad.append(cand)
        if len(squad) >= c:
            break
    return squad[:c]


def _resolve_noobtrial_stage(tr_type: int, tr_pass: int) -> tuple[list[int], list[list[int]]]:
    """Resolve real enemy cids & awards from noobtrialConfig + monsterConfig for training room."""
    nt_cfg = config_loader.get_table("noobtrialConfig") or {}
    mon_cfg = config_loader.get_table("monsterConfig") or {}
    bucket_key = "trial_primary" if tr_type == 1 else "trial_senior"
    bucket = nt_cfg.get(bucket_key) or nt_cfg.get("trial_primary") or {}
    row = bucket.get(str(tr_pass)) if isinstance(bucket, dict) else None
    if isinstance(row, dict):
        awards = list(row.get("award") or [])
        opp = row.get("opposing") or {}
        opp_cids: list[int] = []
        for ent in (opp.get("hasjoin") or []):
            mid = int(ent[0]) if isinstance(ent, list) and ent else 0
            m_row = mon_cfg.get(str(mid)) or {}
            res_cid = int(m_row.get("res_id", 0) or 0)
            if res_cid > 0:
                opp_cids.append(res_cid)
        if not awards:
            awards = [[200000003, 50 + tr_pass * 10], [201000002, 10 + tr_pass * 2]]
        return (opp_cids or _build_pve_enemy_squad(14000 + tr_type * 100 + tr_pass, count=4)), awards
    return _build_pve_enemy_squad(14000 + tr_type * 100 + tr_pass, count=4), [
        [200000002, 15000 * tr_pass],
        [201000002, 15 + tr_pass * 5],
        [200000003, 50 + tr_pass * 10],
    ]


def _build_dayfb_milestone_awards(dl_cfg: dict[str, Any], fb_key: str, milestone: str) -> list[list[int]]:
    """Derive dungeon-authentic milestone awards from dailylevelsConfig[fb_key]."""
    entry = dl_cfg.get(fb_key) or {}
    explicit = (entry.get("stage_award") or {}).get(milestone)
    if explicit:
        return list(explicit)
    stages = entry.get("list") or {}
    ref_stage = stages.get(milestone) or stages.get(str(min(len(stages), max(1, int(milestone))))) if isinstance(stages, dict) and stages else None
    m_num = max(1, int(milestone)) if str(milestone).isdigit() else 2
    out: list[list[int]] = []
    if isinstance(ref_stage, dict):
        for pair in (ref_stage.get("award") or []):
            if isinstance(pair, list) and len(pair) >= 2:
                out.append([int(pair[0]), max(1, int(pair[1]) * 2)])
    out.append([200000003, 30 + m_num * 15])
    return out or [[200000002, 50000 * m_num], [200000003, 50]]


def _normalize_awards(raw_awards: Any) -> list[tuple[int, int]]:
    return handlers.normalize_awards(raw_awards)


def _grant_awards(state: dict[str, Any], raw_awards: Any) -> list[tuple[int, int]]:
    return handlers.grant_awards(state, raw_awards, grant_partners=True)


def _role_combat(state: dict[str, Any]) -> int:
    return max(1, handlers.get_player_combat(state))


def _robot_head_id(rob: dict[str, Any]) -> str:
    """Resolve a robot's partner icon cid to a valid headConfig ID (e.g. '60000016')."""
    icon_cid = int(rob.get("icon", 0) or 0)
    if icon_cid:
        head_cfg = config_loader.get_table("headConfig")
        for hk, hv in head_cfg.items():
            if isinstance(hv, dict) and int(hv.get("icon", 0) or 0) == icon_cid:
                return str(hk)
    return "60001312"


def _inc_daily_progress(state: dict[str, Any], key: str, delta: int = 1) -> None:
    player_state.ensure_tasks_daily_reset(state)
    dp = state.setdefault("tasks", {}).setdefault("daily_progress", {})
    dp[key] = int(dp.get(key, 0)) + int(delta)


def _today_date_str() -> str:
    return time.strftime("%Y-%m-%d", time.localtime())


def _ensure_pve_daily_reset(state: dict[str, Any]) -> bool:
    """Reset daily-limited PvE & trial counters when crossing calendar days (never wipes uninitialized saves)."""
    today = _today_date_str()
    prev = state.get("pve_reset_date")
    if prev is None:
        state["pve_reset_date"] = today
        return False
    if str(prev) == today:
        return False

    def _sub_dict(parent: dict[str, Any], key: str) -> dict[str, Any]:
        cur = parent.get(key)
        if not isinstance(cur, dict):
            cur = {}
            parent[key] = cur
        return cur

    state["pve_reset_date"] = today
    adv = _sub_dict(state, "adventure")
    adv["fast_used"] = 0
    adv["send_refresh_num"] = 0

    gen_cfg = config_loader.get_table("climbtowergeneralConfig") or {}
    tw = _sub_dict(state, "tower")
    tw["today_counts"] = max(0, int(gen_cfg.get("sweep", 2) or 2))
    tw["buy_counts"] = 0

    dfb = _sub_dict(state, "daily_fb")
    dfb["used"] = {}
    dfb["buy"] = {}

    vc = config_loader.get_table("violenceConfig") or {}
    vio = _sub_dict(state, "violence")
    vio["counts"] = 0
    vio["buy_count"] = 0
    vio["friaward_got"] = 0
    vio["friaward_claimed"] = []
    vio["power"] = int(vc.get("labour_max", 120) or 120)

    cb_cfg = config_loader.get_table("campbiographyConfig") or {}
    cs = _sub_dict(state, "camp_story")
    role = state.get("role") if isinstance(state.get("role"), dict) else {}
    vip = int(role.get("vip_level", role.get("vip", 0)) or 0)
    cs["times"] = int(cb_cfg.get("vip_free" if vip > 0 else "free", 10) or 10)
    cs["buy_times"] = 0

    tfb = _sub_dict(state, "team_fb")
    tfb["assist_count"] = 0
    tfb["fb_award_left"] = 10
    tfb["fb_help_left"] = 30
    tfb["pt_award_left"] = 5
    tfb["pt_buy"] = 0
    ct_cfg = config_loader.get_table("campTrialCurrencyConfig") or {}
    sweep_base = int(ct_cfg.get("sweep", 2) or 2)
    trials = _sub_dict(tfb, "trials")
    trials["xl_pass"] = "1#1_2#0_3#0"
    ct = _sub_dict(trials, "camp_trail")
    for camp in range(1, 6):
        ct[f"used_{camp}"] = 0
        ct[f"sweep_{camp}"] = sweep_base
        ct[f"buy_{camp}"] = 0
    xl_trials = tfb.get("xl_trials")
    if isinstance(xl_trials, dict):
        xl_trials["sweep_count"] = 0
        xl_trials["buy_count"] = 0

    mt_cfg = config_loader.get_table("mafiatrialConfig") or {}
    jw = _sub_dict(state, "jingwu")
    jw["shen_num"] = 5
    jw["shop_bought"] = {}
    jw["black_hand_count"] = int(mt_cfg.get("free_number", 2) or 2)
    jw["black_hand_buy"] = 0
    ba = jw.get("boss_attack_rob")
    if isinstance(ba, dict):
        ba["count"] = 5

    sm = _sub_dict(state, "shenmodao")
    sm["num"] = 3
    sm["endless_num"] = 3

    for sg_key in ("shanggu", "shanggu_act"):
        sg = state.get(sg_key)
        if isinstance(sg, dict):
            sg["buy_times"] = 0
            sg["today_challenges"] = 0

    mist = state.get("mist")
    if isinstance(mist, dict):
        mist["power"] = 100
    return True


def _load_player_with_reset(uid: str) -> dict[str, Any]:
    state = player_state.load_player(uid)
    today = _today_date_str()
    prev = state.get("pve_reset_date")
    if prev is not None and str(prev) != today:
        return player_state.mutate_player(uid, _ensure_pve_daily_reset)
    return state


def _load_pve_readonly_view(uid: str) -> dict[str, Any]:
    """Return a deep-copied state with PvE daily reset applied purely in-memory (0 save_player calls)."""
    view = copy.deepcopy(player_state.load_player(uid))
    _ensure_pve_daily_reset(view)
    return view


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


def _has_fast_privilege(state: dict[str, Any]) -> bool:
    role = state.get("role") or {}
    adv = state.get("adventure") or {}
    return bool(
        int(role.get("month_card", 0) or 0) > 0
        or int(role.get("super_month_card", 0) or 0) > 0
        or int(adv.get("fast_privilege", 0) or 0) > 0
    )


def _compute_fast_info(state: dict[str, Any]) -> dict[str, int]:
    eg = config_loader.get_table("exploregeneralConfig")
    quick_cfg = eg.get("quick") or {}
    adv = state.setdefault("adventure", {})
    used = int(adv.get("fast_used", 0))
    priv = _has_fast_privilege(state)
    free_limit = int(quick_cfg.get("vip_free", 3) if priv else quick_cfg.get("free", 1))
    buy_limit = int(quick_cfg.get("vip_buy", 11) if priv else quick_cfg.get("buy", 3))
    total_limit = free_limit + buy_limit
    free_times = max(0, free_limit - used)
    surplus_times = max(0, total_limit - used)
    if free_times > 0 or surplus_times <= 0:
        buy_cost = 0
    else:
        buy_idx = str(max(1, used - free_limit + 1))
        cost_map = quick_cfg.get("buy_cost") or {}
        cost_pair = cost_map.get(buy_idx) or [200000003, 200]
        buy_cost = int(cost_pair[1])
    return {
        "surplus_times": surplus_times,
        "buy_cost": buy_cost,
        "privilege": 1 if priv else 0,
        "free_times": free_times,
    }


def _execute_fast_guaji(uid: str) -> tuple[dict[str, Any], list[tuple[int, int]], dict[str, int], bool]:
    eg = config_loader.get_table("exploregeneralConfig")
    quick_cfg = eg.get("quick") or {}
    minutes = int(quick_cfg.get("time", 120))
    granted: list[tuple[int, int]] = []
    ok_holder = [False]

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        info = _compute_fast_info(st)
        if info["surplus_times"] <= 0:
            return
        if info["free_times"] <= 0 and info["buy_cost"] > 0:
            if not player_state.modify_currency(st, 200000003, -info["buy_cost"]):
                return
        adv = st.setdefault("adventure", {})
        adv["fast_used"] = int(adv.get("fast_used", 0)) + 1

        fb_id = int(st.get("role", {}).get("fb_id", 401010001))
        stage = config_loader.get_stage_info(fb_id)
        rates = stage.get("drop_resources", [10, 83, 163, 10])
        raw_awards = [
            (cid, max(1, int(rates[idx]) * minutes))
            for idx, cid in enumerate(_GUAJI_CIDS)
            if idx < len(rates) and int(rates[idx]) > 0
        ]
        drop_show = stage.get("drop_show") or []
        equip_drops = [int(c) for c in drop_show if str(c).startswith("206")]
        if equip_drops:
            raw_awards.append((equip_drops[0], 1))
        granted.extend(_grant_awards(st, raw_awards))
        _inc_daily_progress(st, "fast_fight", 1)
        ok_holder[0] = True

    state = player_state.mutate_player(uid, _mutate)
    return state, granted, _compute_fast_info(state), ok_holder[0]


# ---------- 105xx Adventure Extensions ----------

def _build_strike_info_payload(state: dict[str, Any]) -> dict[str, Any]:
    eg = config_loader.get_table("exploregeneralConfig")
    hang_cfg = eg.get("hang") or {}
    vip_times = hang_cfg.get("vip_time") or [43200]
    role = state.get("role") or {}
    vip_lv = max(0, int(role.get("vip_level", role.get("vip", 0)) or 0))
    max_safe = int(vip_times[min(vip_lv, len(vip_times) - 1)])
    now = int(time.time())
    last_ts = int(state.get("last_guaji_time", now - 600))
    safe_time = max(0, min(max_safe, now - last_ts))
    online_payload = _build_online_award_payload(state)
    lv_claimed = 1 if (state.get("adventure") or {}).get("level_award_claimed") else 0
    return {
        "safe_time": safe_time,
        "online_time": online_payload["online_time"],
        "online_get": online_payload["online_get"],
        "level_award": lv_claimed,
    }


def _handle_10501_strike_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    return [("SEND", 30501, proto_schema.encode_by_id(30501, _build_strike_info_payload(state)))]


def _handle_10502_guaji_pickup(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state, awards = player_state.apply_guaji_pickup(sess.uid)
    packets: list[tuple[str, int, bytes]] = []
    if awards:
        state = player_state.mutate_player(sess.uid, lambda st: _inc_daily_progress(st, "guaji_pickup", 1))
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
    packets.append(("SEND", 30501, proto_schema.encode_by_id(30501, _build_strike_info_payload(state))))
    return packets


def _advance_chapter_sentinel(state: dict[str, Any]) -> int:
    role = state.setdefault("role", {})
    fb_id = int(role.get("fb_id", 401010001) or 401010001)
    if fb_id % 10000 == 0:
        explore_cfg = config_loader.get_table("exploreConfig") or {}
        cand = fb_id + 1
        next_fb = cand if str(cand) in explore_cfg else config_loader.get_next_fb_id(fb_id)
        role["fb_id"] = next_fb
        return next_fb
    return fb_id


def _handle_10505_strike_next(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    fb_id = int((state.get("role") or {}).get("fb_id", 401010001))
    if fb_id % 10000 == 0:
        # Chapter transition sentinel (e.g. 401020000 -> 401020001) when client clicks next chapter
        state = player_state.mutate_player(sess.uid, lambda st: _advance_chapter_sentinel(st))
        return [
            ("SEND", 30501, proto_schema.encode_by_id(30501, _build_strike_info_payload(state))),
            ("SEND", 30512, proto_schema.encode_by_id(30512, {"award_list": _build_passaward_list(state)})),
            *_sync_packets(state),
        ]
    if _PREV_10505_HANDLER is not None:
        return _PREV_10505_HANDLER(sess, body)
    return _handle_10504_strike_fight_ext(sess, b"")

def _handle_10503_strike_fast(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Strike_Fast_Info", body) if body else {"msg": 1}
    msg_flag = int(req.get("msg", 1))
    if msg_flag >= 2:
        state, awards, info, ok = _execute_fast_guaji(sess.uid)
        packets: list[tuple[str, int, bytes]] = [
            ("SEND", 30503, proto_schema.encode_by_id(30503, info)),
        ]
        if ok and awards:
            packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
        return packets

    state = _load_player_with_reset(sess.uid)
    return [("SEND", 30503, proto_schema.encode_by_id(30503, _compute_fast_info(state)))]


def _handle_10504_strike_fight_ext(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Strike_Fight", body) if body else {"type": 1}
    if int(req.get("type", 1)) == 2:
        state, awards, info, ok = _execute_fast_guaji(sess.uid)
        packets: list[tuple[str, int, bytes]] = [
            ("SEND", 30503, proto_schema.encode_by_id(30503, info)),
        ]
        if ok and awards:
            packets.extend(handlers.push_award_and_sync(state, awards, award_type=1))
        return packets

    if _PREV_10504_HANDLER is not None:
        prev_pkts = list(_PREV_10504_HANDLER(sess, body))
        for _idx, (_kind, _mid, _raw) in enumerate(prev_pkts):
            if _mid == 50001 and _raw:
                try:
                    dec_fight = proto_schema.decode_by_id(50001, _raw)
                    if dec_fight.get("wave_infos"):
                        player_state.mutate_player(
                            sess.uid,
                            lambda st, fd=dec_fight: battle_engine.record_battle_video(st, fd),
                        )
                        prev_pkts[_idx] = (_kind, _mid, proto_schema.encode_by_id(50001, dec_fight))
                except Exception:
                    pass
                break
        return prev_pkts

    state = _load_player_with_reset(sess.uid)
    fb_id = int(state.get("role", {}).get("fb_id", 401010001))
    if fb_id % 10000 == 0:
        state = player_state.mutate_player(sess.uid, lambda st: _advance_chapter_sentinel(st))
        fb_id = int(state.get("role", {}).get("fb_id", 401010001))
    fight_dict = battle_engine.solve_campaign_battle(state)
    raw_awards = fight_dict.get("award", [])
    granted: list[tuple[int, int]] = []
    if int(fight_dict.get("result", 0)) == 1:
        state = player_state.apply_battle_victory(sess.uid, fb_id, raw_awards)
        def _after_win(st: dict[str, Any]) -> None:
            _inc_daily_progress(st, "strike_fight", 1)
            battle_engine.record_battle_video(st, fight_dict)
        state = player_state.mutate_player(sess.uid, _after_win)
        granted = _normalize_awards(raw_awards)
    else:
        state = player_state.mutate_player(
            sess.uid,
            lambda st: battle_engine.record_battle_video(st, fight_dict),
        )
    packets_out: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 30501, proto_schema.encode_by_id(30501, _build_strike_info_payload(state))),
        ("SEND", 30512, proto_schema.encode_by_id(30512, {"award_list": _build_passaward_list(state)})),
    ]
    if granted:
        packets_out.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets_out.extend(_sync_packets(state))
    return packets_out


def _ensure_dispatch_tasks(
    state: dict[str, Any],
    force_refresh: bool = False,
    min_quality: int = 0,
) -> list[dict[str, Any]]:
    send_cfg = config_loader.get_table("sendConfig")
    affair_cfg = config_loader.get_table("affairConfig")
    task_map = send_cfg.get("task") or {}
    adv = state.setdefault("adventure", {})
    tasks: list[dict[str, Any]] = list(adv.get("dispatch_tasks") or [])

    if force_refresh:
        tasks = [t for t in tasks if int(t.get("state", -1)) != -1]

    target_total = int(send_cfg.get("random_task") or affair_cfg.get("initial_value") or 6)
    need = max(0, target_total - len(tasks))
    if need > 0 and task_map:
        next_uid = int(adv.get("send_next_uid", 1000))
        all_tids = (send_cfg.get("task_list") or {}).get("1", {}).get("all_task") or sorted(
            int(k) for k in task_map.keys() if str(k).isdigit()
        )
        probs = (send_cfg.get("task_list") or {}).get("1", {}).get("random_prob")
        if not tasks and not force_refresh and send_cfg.get("initial"):
            init_tids = [int(x) for x in send_cfg["initial"][:need]]
            if len(init_tids) < need:
                det_rng = random.Random(f"send_{state.get('uid', '')}_{next_uid}")
                weights = probs if (probs and len(probs) == len(all_tids)) else None
                init_tids.extend(det_rng.choices(all_tids, weights=weights, k=need - len(init_tids)))
            chosen_tids = init_tids
        else:
            rng_pick = random if force_refresh else random.Random(f"send_{state.get('uid', '')}_{next_uid}")
            weights = probs if (probs and len(probs) == len(all_tids)) else None
            chosen_tids = rng_pick.choices(all_tids, weights=weights, k=need)
            if min_quality > 0 and not any(
                int((task_map.get(str(tid)) or {}).get("quality", 1)) >= min_quality
                for tid in chosen_tids
            ):
                qual_pool = [
                    int(k)
                    for k, v in task_map.items()
                    if str(k).isdigit() and int((v or {}).get("quality", 1)) >= min_quality
                ]
                if qual_pool:
                    chosen_tids[0] = rng_pick.choice(qual_pool)
        for tid in chosen_tids:
            next_uid += 1
            tasks.append(
                {
                    "task_id": str(tid),
                    "task_uid": str(next_uid),
                    "state": -1,
                    "end_time": 0,
                    "uids": [],
                }
            )
        adv["send_next_uid"] = next_uid

    adv["dispatch_tasks"] = tasks
    return tasks


def _build_res_send_info(state: dict[str, Any]) -> dict[str, Any]:
    now = int(time.time())
    adv = state.setdefault("adventure", {})
    tasks = _ensure_dispatch_tasks(state, force_refresh=False)
    task_list: list[dict[str, Any]] = []
    panters: list[str] = []
    for t in tasks:
        key = f"{t['task_id']}_{t['task_uid']}"
        st_val = int(t.get("state", -1))
        if st_val == -1:
            val = -1
        else:
            rem = int(t.get("end_time", 0)) - now
            val = max(0, rem)
            uids = [str(u) for u in (t.get("uids") or [])]
            panters.append(f"{key}#" + "#".join(uids) if uids else f"{key}#")
        task_list.append({"key": key, "value": val})
    return {
        "refresh_num": int(adv.get("send_refresh_num", 0)),
        "task_list": task_list,
        "panters": panters,
    }


def _handle_10506_send_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    # Strictly read-only in-memory view (0 disk writes even on cross-day saves)
    view = _load_pve_readonly_view(sess.uid)
    return [("SEND", 30506, proto_schema.encode_by_id(30506, _build_res_send_info(view)))]


def _handle_10507_send_task(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Send_Task", body)
    task_id = str(req.get("task_id", "") or "")
    task_uid = str(req.get("task_uid", "") or "")
    uids = [str(u) for u in (req.get("uids") or []) if str(u)]

    send_cfg = config_loader.get_table("sendConfig")
    task_cfg = (send_cfg.get("task") or {}).get(task_id)
    duration = int((task_cfg or {}).get("time", 7200))
    cost_pair = send_cfg.get("send_cost") or [200000006, 2000]
    started = [False]

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        if not isinstance(task_cfg, dict) or not task_uid:
            return
        tasks = _ensure_dispatch_tasks(st)
        target = next(
            (t for t in tasks if str(t.get("task_id")) == task_id and str(t.get("task_uid")) == task_uid),
            None,
        )
        if target is None or int(target.get("state", -1)) != -1:
            return
        if int(cost_pair[1]) > 0 and not player_state.modify_currency(st, int(cost_pair[0]), -int(cost_pair[1])):
            return
        now = int(time.time())
        target["state"] = 1
        target["end_time"] = now + duration
        target["uids"] = uids
        uid_set = set(uids)
        for p in st.get("partners", []):
            if str(p.get("uid", "")) in uid_set:
                p["is_task"] = 1
        _inc_daily_progress(st, "dispatch", 1)
        started[0] = True

    state = player_state.mutate_player(sess.uid, _mutate)
    if not started[0]:
        return [
            ("SEND", 30507, proto_schema.encode_by_id(30507, {"task_id": "", "task_uid": ""})),
            ("PUSH", 30506, proto_schema.encode_by_id(30506, _build_res_send_info(state))),
            *_sync_packets(state),
        ]
    return [
        ("SEND", 30507, proto_schema.encode_by_id(30507, {"task_id": task_id, "task_uid": task_uid})),
        ("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": state.get("partners", [])})),
        *_sync_packets(state),
    ]


def _handle_10508_send_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Send_Get", body)
    task_id = str(req.get("task_id", "1"))
    task_uid = str(req.get("task_uid", ""))

    send_cfg = config_loader.get_table("sendConfig")
    task_cfg = (send_cfg.get("task") or {}).get(task_id, {})
    award_pair = task_cfg.get("award") or [200000003, 15]
    granted: list[tuple[int, int]] = []
    claimed = False

    def _mutate(st: dict[str, Any]) -> None:
        nonlocal claimed
        adv = st.setdefault("adventure", {})
        tasks = _ensure_dispatch_tasks(st)
        found_idx = next(
            (
                i
                for i, t in enumerate(tasks)
                if str(t.get("task_id")) == task_id and str(t.get("task_uid")) == task_uid
            ),
            None,
        )
        if found_idx is None:
            return
        target = tasks[found_idx]
        # Must be a genuinely started, unclaimed dispatch task (state == 1 and end_time > 0)
        if int(target.get("state", -1)) != 1 or int(target.get("end_time", 0) or 0) <= 0:
            return
        rem = int(target.get("end_time", 0)) - int(time.time())
        if rem > 0:
            speedup_map = send_cfg.get("speedup") or {}
            cost_dia = 0
            for thresh in sorted((int(k) for k in speedup_map if str(k).isdigit()), reverse=True):
                if rem >= thresh:
                    cost_dia = int(speedup_map[str(thresh)][1])
                    break
            if cost_dia > 0 and not player_state.modify_currency(st, 200000003, -cost_dia):
                return
        removed = tasks.pop(found_idx)
        removed["state"] = 0
        freed = {str(u) for u in (removed.get("uids") or [])}
        for p in st.get("partners", []):
            if str(p.get("uid", "")) in freed:
                p["is_task"] = 0
        granted.extend(_grant_awards(st, [award_pair]))
        adv["dispatch_tasks"] = tasks
        claimed = True

    state = player_state.mutate_player(sess.uid, _mutate)
    if not claimed:
        return [
            ("SEND", 30508, proto_schema.encode_by_id(30508, {"task_id": "", "task_uid": ""})),
            ("PUSH", 30506, proto_schema.encode_by_id(30506, _build_res_send_info(state))),
        ]
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 30508, proto_schema.encode_by_id(30508, {"task_id": task_id, "task_uid": task_uid})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_10509_send_refresh(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    send_cfg = config_loader.get_table("sendConfig")
    refresh_cfg = send_cfg.get("refresh") or {}
    free_limit = int(refresh_cfg.get("free", 2))
    prop_cost = refresh_cfg.get("prop") or [203000003, 1]
    dia_cost = refresh_cfg.get("diamond") or [200000003, 30]

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        adv = st.setdefault("adventure", {})
        cur_num = int(adv.get("send_refresh_num", 0))
        min_qual = 0
        if cur_num >= free_limit:
            paid_idx = cur_num - free_limit + 1
            if not player_state.consume_item(st, cid=int(prop_cost[0]), count=int(prop_cost[1])):
                if not player_state.modify_currency(st, int(dia_cost[0]), -int(dia_cost[1])):
                    return
            min_qual = 5 if paid_idx % 3 == 0 else 4
        adv["send_refresh_num"] = cur_num + 1
        _ensure_dispatch_tasks(st, force_refresh=True, min_quality=min_qual)

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 30506, proto_schema.encode_by_id(30506, _build_res_send_info(state))),
        *_sync_packets(state),
    ]


def _handle_10516_send_get_all(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    send_cfg = config_loader.get_table("sendConfig")
    task_map = send_cfg.get("task") or {}
    speedup_map = send_cfg.get("speedup") or {}
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        adv = st.setdefault("adventure", {})
        tasks = _ensure_dispatch_tasks(st)
        remaining: list[dict[str, Any]] = []
        raw_awards: list[Any] = []
        freed: set[str] = set()
        now = int(time.time())
        for t in tasks:
            if int(t.get("state", -1)) == 1 and int(t.get("end_time", 0) or 0) > 0:
                rem = int(t.get("end_time", 0)) - now
                if rem > 0:
                    cost_dia = 0
                    for thresh in sorted((int(k) for k in speedup_map if str(k).isdigit()), reverse=True):
                        if rem >= thresh:
                            cost_dia = int(speedup_map[str(thresh)][1])
                            break
                    if cost_dia > 0 and not player_state.modify_currency(st, 200000003, -cost_dia):
                        remaining.append(t)
                        continue
                tcfg = task_map.get(str(t.get("task_id")), {})
                if tcfg.get("award"):
                    raw_awards.append(tcfg["award"])
                freed.update(str(u) for u in (t.get("uids") or []))
            else:
                remaining.append(t)
        for p in st.get("partners", []):
            if str(p.get("uid", "")) in freed:
                p["is_task"] = 0
        adv["dispatch_tasks"] = remaining
        granted.extend(_grant_awards(st, raw_awards))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 30516, proto_schema.encode_by_id(30516, {"suc": 1 if granted else 0})),
        ("SEND", 30506, proto_schema.encode_by_id(30506, _build_res_send_info(state))),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _handle_10517_send_auto(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Send_Task_Auto", body) if body else {"msg": 1}
    msg = int(req.get("msg", 1))
    if msg == 2:
        info_str = str(req.get("info", ""))

        def _mutate(st: dict[str, Any]) -> None:
            st.setdefault("adventure", {})["send_auto_info"] = info_str

        state = player_state.mutate_player(sess.uid, _mutate)
    else:
        state = player_state.load_player(sess.uid)
    saved = str(state.get("adventure", {}).get("send_auto_info", ""))
    return [("SEND", 30517, proto_schema.encode_by_id(30517, {"task_info": saved}))]


def _handle_10510_passvideo_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Passvideo_Info", body) if body else {}
    state = player_state.load_player(sess.uid)
    stage_id = str(req.get("id") or state.get("role", {}).get("fb_id", 401010001))
    robots = config_loader.get_table("robotConfig")
    video_list: list[dict[str, str]] = []
    for idx, rkey in enumerate(("5", "12", "20")):
        rob = robots.get(rkey, {})
        name = str(rob.get("name", f"道友{idx + 1}")).replace("_", "")
        head = _robot_head_id(rob)
        cap = int(rob.get("capability", 25000))
        param = 18 + idx * 5 if idx != 1 else cap
        video_list.append({"key": f"{stage_id}_{idx + 1}", "value": f"{name}_{head}_60100001_{param}"})
    return [("SEND", 30510, proto_schema.encode_by_id(30510, {"id": stage_id, "video_list": video_list}))]


def _effective_explore_fb_id(fb_id: int, explore_cfg: dict[str, Any]) -> int:
    if fb_id % 10000 == 0:
        cand = fb_id + 1
        return cand if str(cand) in explore_cfg else config_loader.get_next_fb_id(fb_id)
    return fb_id


def _build_passaward_list(state: dict[str, Any]) -> list[str]:
    eg = config_loader.get_table("exploregeneralConfig")
    pass_awards = (eg.get("pass_award") or {}).get("default") or {}
    explore_cfg = config_loader.get_table("exploreConfig")
    cur_fb = _effective_explore_fb_id(int(state.get("role", {}).get("fb_id", 401010001)), explore_cfg)
    cur_pass = int((explore_cfg.get(str(cur_fb)) or {}).get("pass", 1))
    cleared_pass = max(0, cur_pass - 1)
    claimed = {str(x) for x in (state.get("adventure", {}).get("pass_awards_claimed") or [])}

    out: list[str] = []
    for fb_str in sorted(pass_awards.keys(), key=lambda x: int(x) if x.isdigit() else 0):
        target_pass = int((explore_cfg.get(fb_str) or {}).get("pass", 9999))
        if fb_str in claimed:
            st = "2"
        elif cleared_pass >= target_pass:
            st = "1"
        else:
            st = "0"
        out.append(f"{fb_str}_{st}")
    return out


def _handle_10512_passaward_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 30512, proto_schema.encode_by_id(30512, {"award_list": _build_passaward_list(state)}))]


def _handle_10513_passaward_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Passaward_Get", body)
    target_id = int(req.get("id", 0))
    target_str = str(target_id)
    eg = config_loader.get_table("exploregeneralConfig")
    pass_awards = (eg.get("pass_award") or {}).get("default") or {}
    explore_cfg = config_loader.get_table("exploreConfig")
    pre_state = _load_pve_readonly_view(sess.uid)
    pre_claimed = {str(x) for x in ((pre_state.get("adventure") or {}).get("pass_awards_claimed") or [])}
    pre_fb = _effective_explore_fb_id(int((pre_state.get("role") or {}).get("fb_id", 401010001)), explore_cfg)
    pre_pass = int((explore_cfg.get(str(pre_fb)) or {}).get("pass", 1))
    pre_target_pass = int((explore_cfg.get(target_str) or {}).get("pass", 9999))
    if target_str not in pass_awards or target_str in pre_claimed or max(0, pre_pass - 1) < pre_target_pass:
        return [
            ("SEND", 30513, proto_schema.encode_by_id(30513, {"id": target_id})),
            ("SEND", 30512, proto_schema.encode_by_id(30512, {"award_list": _build_passaward_list(pre_state)})),
        ]
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        adv = st.setdefault("adventure", {})
        claimed = adv.setdefault("pass_awards_claimed", [])
        if target_str not in pass_awards or target_str in {str(x) for x in claimed}:
            return
        cur_fb = _effective_explore_fb_id(int(st.get("role", {}).get("fb_id", 401010001)), explore_cfg)
        cur_pass = int((explore_cfg.get(str(cur_fb)) or {}).get("pass", 1))
        target_pass = int((explore_cfg.get(target_str) or {}).get("pass", 9999))
        if max(0, cur_pass - 1) < target_pass:
            return
        claimed.append(target_str)
        granted.extend(_grant_awards(st, pass_awards[target_str]))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 30513, proto_schema.encode_by_id(30513, {"id": target_id})),
        ("SEND", 30512, proto_schema.encode_by_id(30512, {"award_list": _build_passaward_list(state)})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _build_online_award_payload(state: dict[str, Any]) -> dict[str, Any]:
    eg = config_loader.get_table("exploregeneralConfig")
    online_cfg = eg.get("online") or {}
    adv = state.setdefault("adventure", {})
    now = int(time.time())
    start_ts = int(adv.get("online_start_ts", now - 600) or 0)
    if start_ts <= 0 or start_ts > now:
        start_ts = now - 600
    online_time = min(86400, max(90, now - start_ts))
    claimed = {str(x) for x in (adv.get("online_claimed") or [])}

    online_get: list[dict[str, Any]] = []
    for k in sorted(online_cfg.keys(), key=lambda x: int(x)):
        if k in claimed:
            val = 2
        elif online_time >= int(k):
            val = 1
        else:
            val = 0
        online_get.append({"key": str(k), "value": val})
    return {"online_get": online_get, "online_time": online_time}


def _handle_10514_onlineaward_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Onlineaward_Get", body) if body else {"type": 1, "index": []}
    req_type = int(req.get("type", 1))
    indices = [str(i) for i in (req.get("index") or [])]

    eg = config_loader.get_table("exploregeneralConfig")
    online_cfg = eg.get("online") or {}
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        adv = st.setdefault("adventure", {})
        if "online_start_ts" not in adv:
            adv["online_start_ts"] = int(time.time()) - 600
        if req_type != 2 or not indices:
            return
        now = int(time.time())
        start_ts = int(adv.get("online_start_ts", now - 600) or 0)
        if start_ts <= 0 or start_ts > now:
            start_ts = now - 600
        online_time = min(86400, max(90, now - start_ts))
        claimed = adv.setdefault("online_claimed", [])
        claimed_set = {str(x) for x in claimed}
        raw_awards: list[Any] = []
        for idx_str in indices:
            if idx_str in online_cfg and idx_str not in claimed_set and online_time >= int(idx_str):
                claimed.append(idx_str)
                claimed_set.add(idx_str)
                raw_awards.append(online_cfg[idx_str])
        granted.extend(_grant_awards(st, raw_awards))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 30514, proto_schema.encode_by_id(30514, _build_online_award_payload(state))),
        ("SEND", 30501, proto_schema.encode_by_id(30501, _build_strike_info_payload(state))),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_10515_onlineaward_level(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    eg = config_loader.get_table("exploregeneralConfig")
    lv_cfg = eg.get("lv_award") or {}
    need_lv = int(lv_cfg.get("level", 15))
    raw_awards = (lv_cfg.get("award") or {}).get("default") or []
    granted: list[tuple[int, int]] = []
    success = [0]

    def _mutate(st: dict[str, Any]) -> None:
        adv = st.setdefault("adventure", {})
        if adv.get("level_award_claimed"):
            return
        if int(st.get("role", {}).get("level", 1)) < need_lv:
            return
        adv["level_award_claimed"] = True
        granted.extend(_grant_awards(st, raw_awards))
        success[0] = 1

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 30515, proto_schema.encode_by_id(30515, {"success": success[0]})),
        ("SEND", 30501, proto_schema.encode_by_id(30501, _build_strike_info_payload(state))),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


# ---------- 116xx 封魔塔 ----------

def _tower_awardstates(tower_state: dict[str, Any]) -> list[dict[str, Any]]:
    gen_cfg = config_loader.get_table("climbtowergeneralConfig")
    milestones = gen_cfg.get("award") or {}
    claimed = {str(x) for x in (tower_state.get("claimed_awards") or [])}
    return [
        {"key": str(k), "value": 1 if str(k) in claimed else 0}
        for k in sorted(milestones.keys(), key=lambda x: int(x) if x.isdigit() else 0)
    ]


def _tower_sweep_cap(tower: dict[str, Any]) -> int:
    gen_cfg = config_loader.get_table("climbtowergeneralConfig") or {}
    base_sweep = max(0, int(gen_cfg.get("sweep", 2) or 2))
    max_buy = len(gen_cfg.get("buy") or {})
    buy_cnt = max(0, min(max_buy, int(tower.get("buy_counts", 0) or 0)))
    return base_sweep + buy_cnt


def _tower_effective_sweeps(tower: dict[str, Any]) -> int:
    gen_cfg = config_loader.get_table("climbtowergeneralConfig") or {}
    base_sweep = max(0, int(gen_cfg.get("sweep", 2) or 2))
    raw = tower.get("today_counts")
    if raw is None:
        return min(base_sweep, _tower_sweep_cap(tower))
    return max(0, min(int(raw), _tower_sweep_cap(tower)))


def _build_tower_info_payload(state: dict[str, Any]) -> dict[str, Any]:
    gen_cfg = config_loader.get_table("climbtowergeneralConfig") or {}
    max_buy = len(gen_cfg.get("buy") or {})
    tower = state.setdefault("tower", {})
    floor = max(1, int(tower.get("floor", 1)))
    return {
        "towerid": 10000 + floor,
        "sweepnum": _tower_effective_sweeps(tower),
        "buynum": max(0, min(max_buy, int(tower.get("buy_counts", 0) or 0))),
        "awardstates": _tower_awardstates(tower),
        "fml": 0,
    }


def _handle_11601_tower_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    return [("SEND", 31601, proto_schema.encode_by_id(31601, _build_tower_info_payload(state)))]


def _handle_11602_tower_rank(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Rank_Info", body) if body else {"msg": 1, "force": 0}
    force = int(req.get("force", 0) or 0)
    state = _load_pve_readonly_view(sess.uid)
    role = state.get("role") if isinstance(state.get("role"), dict) else {}
    tower = state.get("tower") if isinstance(state.get("tower"), dict) else {}
    try:
        max_floor = max(1, int(tower.get("max_floor", 1) or 1))
    except (TypeError, ValueError):
        max_floor = 1
    combat = _role_combat(state)
    robots = config_loader.get_table("robotConfig")
    my_pid = str(role.get("player_id", "100001"))

    entries: list[dict[str, Any]] = [
        {
            "playid": my_pid,
            "headicon": str(role.get("head", 60001312)),
            "name": str(role.get("role_name", "本地道君")),
            "towerlevel": 10000 + max_floor,
            "towertimer": "35",
            "rank": 1,
            "fighting": combat,
            "force": force,
        }
    ]
    for idx in range(1, 10):
        rob = robots.get(str(idx * 50), {})
        if not rob:
            continue
        r_floor = max(1, min(800, max_floor + 5 - idx))
        entries.append(
            {
                "playid": f"rob{idx * 50}",
                "headicon": _robot_head_id(rob),
                "name": str(rob.get("name", f"修士{idx}")),
                "towerlevel": 10000 + r_floor,
                "towertimer": str(28 + idx * 3),
                "rank": idx + 1,
                "fighting": int(rob.get("capability", 20000)),
                "force": 0,
            }
        )
    entries.sort(key=lambda x: (-int(x["towerlevel"]), -int(x["fighting"])))
    my_rank = 1
    for i, e in enumerate(entries, start=1):
        e["rank"] = i
        if e["playid"] == my_pid:
            my_rank = i
    if force > 0:
        now = int(time.time())
        def _upd_tw_rank(st: dict[str, Any]) -> None:
            tw = st.get("tower")
            if not isinstance(tw, dict):
                tw = {}
                st["tower"] = tw
            tw.update({"rank": my_rank, "rank_refresh_ts": now})

        player_state.mutate_player(sess.uid, _upd_tw_rank)
    return [("SEND", 31602, proto_schema.encode_by_id(31602, {"ranks": entries}))]


def _handle_11603_tower_bylevel(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Info_Buylevel", body) if body else {"towerid": 10001}
    tid = int(req.get("towerid", 10001))
    robots = config_loader.get_table("robotConfig")
    towers: list[dict[str, Any]] = []
    for idx, rkey in enumerate(("3", "8")):
        rob = robots.get(rkey, {})
        towers.append(
            {
                "playid": f"rob{rkey}",
                "headicon": _robot_head_id(rob),
                "name": str(rob.get("name", f"道友{idx + 1}")),
                "towerlevel": tid,
                "towertimer": str(25 + idx * 10),
                "rank": idx + 1,
                "fighting": int(rob.get("capability", 18000)),
                "force": 0,
            }
        )
    return [("SEND", 31603, proto_schema.encode_by_id(31603, {"towers": towers, "towerid": tid}))]


def _handle_11604_tower_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Tower_Challenge", body) if body else {"towerid": 10001, "challengetype": 1}
    req_tid = int(req.get("towerid", 10001))
    ch_type = int(req.get("challengetype", 1))
    tower_cfg = config_loader.get_table("climbtowerConfig")
    state = _load_pve_readonly_view(sess.uid)
    tower = state.get("tower", {})
    cur_floor = max(1, int(tower.get("floor", 1)))
    max_floor = max(cur_floor, int(tower.get("max_floor", cur_floor)))

    if ch_type == 2:
        # max_floor 是已通关最高层（见 2026 GoTowerCache，floor=1 可挑战2层）。
        # 扫荡可用层上限就是 max_floor，不能减一漏掉已通关的最新一层。
        max_cleared = max(1, max_floor)
        req_floor = max(1, req_tid - 10000) if req_tid >= 10001 else max_cleared
        sweep_floor = min(req_floor, max_cleared)
        tid_str = str(10000 + sweep_floor) if str(10000 + sweep_floor) in tower_cfg else "10001"
        row = tower_cfg.get(tid_str) or tower_cfg.get("10001", {})
        if _tower_effective_sweeps(tower) <= 0:
            info_ro = _build_tower_info_payload(state)
            return [
                ("SEND", 31604, proto_schema.encode_by_id(31604, {
                    "towerid": info_ro["towerid"],
                    "sweepnum": info_ro["sweepnum"],
                    "buynum": info_ro["buynum"],
                    "fml": 0,
                })),
                ("SEND", 31601, proto_schema.encode_by_id(31601, info_ro)),
            ]
        granted: list[tuple[int, int]] = []

        def _mutate_sweep(st: dict[str, Any]) -> None:
            _ensure_pve_daily_reset(st)
            tw = st.setdefault("tower", {})
            cur_sweeps = _tower_effective_sweeps(tw)
            if cur_sweeps <= 0:
                return
            tw["today_counts"] = cur_sweeps - 1
            _inc_daily_progress(st, "tower", 1)
            granted.extend(_grant_awards(st, row.get("sweep") or row.get("award") or []))

        state = player_state.mutate_player(sess.uid, _mutate_sweep)
        info = _build_tower_info_payload(state)
        packets: list[tuple[str, int, bytes]] = [
            ("SEND", 31604, proto_schema.encode_by_id(31604, {
                "towerid": info["towerid"],
                "sweepnum": info["sweepnum"],
                "buynum": info["buynum"],
                "fml": 0,
            })),
            ("SEND", 31601, proto_schema.encode_by_id(31601, info)),
        ]
        if granted:
            packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
        else:
            packets.extend(_sync_packets(state))
        return packets

    # 挑战 (challengetype == 1)
    tid_num = req_tid if str(req_tid) in tower_cfg else (10000 + min(800, cur_floor))
    row = tower_cfg.get(str(tid_num)) or tower_cfg.get("10001", {})
    floor_num = max(1, tid_num - 10000)
    model_cid = int(row.get("model", 12020103))
    enemy_cids = _build_pve_enemy_squad(11600 + floor_num, primary_cid=model_cid, count=5)
    recommend_power = max(1, int(row.get("recommend", 17952)))
    enemy_lv = min(150, 20 + floor_num // 4)
    enemy_star = min(12, 3 + floor_num // 60)
    raw_awards = row.get("award") or []

    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=enemy_cids,
        fight_type=FIGHT_TYPE_TOWER,
        battle_id=FIGHT_TYPE_TOWER * 1_000_000 + floor_num,
        rname=f"封魔塔{row.get('name', f'第{floor_num}层')}",
        awards=raw_awards,
        enemy_level=enemy_lv,
        enemy_star=enemy_star,
        enemy_target_power=recommend_power,
    )

    granted_chal: list[tuple[int, int]] = []
    if int(fight_dict.get("result", 0)) == 1:
        def _mutate_win(st: dict[str, Any]) -> None:
            tw = st.setdefault("tower", {})
            c_floor = int(tw.get("floor", 1))
            # 2026 client: tower.floor/c.max_floor 是已通关最高层，11601 的
            # towerid=10000+floor，挑战项是 floor+1 那层（截图 1层已通关→2层点击挑战）。
            # 原 floor_num == c_floor 永远不成立，胜利后不升层也不发该层奖励。
            if floor_num == c_floor + 1:
                tw["floor"] = min(801, c_floor + 1)
                tw["max_floor"] = max(int(tw.get("max_floor", 1)), int(tw["floor"]))
                granted_chal.extend(_grant_awards(st, raw_awards))
            battle_engine.record_battle_video(st, fight_dict)
            _inc_daily_progress(st, "tower", 1)

        state = player_state.mutate_player(sess.uid, _mutate_win)
    else:
        def _mutate_lose(st: dict[str, Any]) -> None:
            battle_engine.record_battle_video(st, fight_dict)
            _inc_daily_progress(st, "tower", 1)

        state = player_state.mutate_player(sess.uid, _mutate_lose)

    info = _build_tower_info_payload(state)
    packets_chal: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 31604, proto_schema.encode_by_id(31604, {
            "towerid": info["towerid"],
            "sweepnum": info["sweepnum"],
            "buynum": info["buynum"],
            "fml": 0,
        })),
    ]
    if granted_chal:
        packets_chal.extend(handlers.push_award_and_sync(state, granted_chal, award_type=1))
    else:
        packets_chal.extend(_sync_packets(state))
    return packets_chal


def _handle_11605_tower_buy(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    gen_cfg = config_loader.get_table("climbtowergeneralConfig")
    buy_map = gen_cfg.get("buy") or {}

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        tw = st.setdefault("tower", {})
        cur_buy = max(0, int(tw.get("buy_counts", 0) or 0))
        if cur_buy >= len(buy_map):
            return
        cur_sweeps = _tower_effective_sweeps(tw)
        cost_pair = buy_map.get(str(min(len(buy_map), cur_buy + 1))) or [200000003, 20]
        if not player_state.modify_currency(st, int(cost_pair[0]), -int(cost_pair[1])):
            return
        tw["buy_counts"] = cur_buy + 1
        tw["today_counts"] = cur_sweeps + 1

    state = player_state.mutate_player(sess.uid, _mutate)
    info = _build_tower_info_payload(state)
    return [
        ("SEND", 31605, proto_schema.encode_by_id(31605, {"sweepnum": info["sweepnum"], "buynum": info["buynum"]})),
        *_sync_packets(state),
    ]


def _handle_11606_tower_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_gettower_award", body)
    strid = str(req.get("strid", ""))
    gen_cfg = config_loader.get_table("climbtowergeneralConfig")
    milestones = gen_cfg.get("award") or {}
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        tw = st.setdefault("tower", {})
        claimed = tw.setdefault("claimed_awards", [])
        if strid not in milestones or strid in {str(x) for x in claimed}:
            return
        if int(tw.get("max_floor", 1)) < int(strid):
            return
        claimed.append(strid)
        granted.extend(_grant_awards(st, milestones[strid]))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 31606, proto_schema.encode_by_id(31606, {"awardstates": _tower_awardstates(state.get("tower", {}))})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


# ---------- 109xx 每日副本 ----------

def _dayfb_stage_award_str(dfb: dict[str, Any], k_str: str, max_stage: int) -> str:
    claimed = {str(x) for x in ((dfb.get("stage_claimed") or {}).get(k_str) or [])}
    parts: list[str] = []
    for milestone in ("2", "4", "6", "8"):
        if milestone in claimed:
            st = "2"
        elif max_stage > int(milestone):
            st = "1"
        else:
            st = "0"
        parts.append(f"{milestone}#{st}")
    return "_".join(parts)


def _build_dayfb_list(state: dict[str, Any]) -> list[dict[str, Any]]:
    dl_cfg = config_loader.get_table("dailylevelsConfig")
    dfb = _dict_ro(state, "daily_fb")
    used_map = _dict_ro(dfb, "used")
    buy_map = _dict_ro(dfb, "buy")
    max_map = _dict_ro(dfb, "max_stage")
    combat = _role_combat(state)

    out: list[dict[str, Any]] = []
    # 2026 groups daily and ascent (fs_daily) execution rows in the same table.
    # DayFbNewWindow maps only the 5 daily names (gold..mount); emitting 12..15
    # produces a sixth 'train' tab with undefined label/icon. Prefer 2026 daily
    # membership; keep legacy five rows when the membership marker is absent.
    daily_ids = [str(x) for x in (dl_cfg.get("daily") or [])] if isinstance(dl_cfg.get("daily"), (list, tuple)) else []
    if daily_ids and all(k in dl_cfg and isinstance(dl_cfg[k], dict) for k in daily_ids):
        k_list = daily_ids
    else:
        k_list = [str(k) for k in sorted(dl_cfg.keys(), key=lambda x: int(x) if x.isdigit() else 999)]
    for k_str in k_list:
        cfg = dl_cfg.get(k_str)
        if not isinstance(cfg, dict):
            continue
        free_base = int(cfg.get("free", 2))
        used_cnt = int(used_map.get(k_str, 0))
        buy_cnt = int(buy_map.get(k_str, 0))
        max_stage = max(1, int(max_map.get(k_str, 1)))
        frees = max(0, free_base - used_cnt)

        stages = cfg.get("list") or {}
        challengestate: list[dict[str, Any]] = []
        for s_str in sorted(stages.keys(), key=lambda x: int(x) if x.isdigit() else 999):
            s_idx = int(s_str)
            open_pow = int((stages[s_str] or {}).get("open", 0))
            if s_idx < max_stage:
                st_val = 2  # 已通关可扫荡
            elif s_idx == max_stage:
                st_val = 1 if combat >= open_pow else 3
            else:
                st_val = 4 if combat >= open_pow else 3
            challengestate.append({"key": s_str, "value": st_val})

        out.append(
            {
                "frees": frees,
                "challengestate": challengestate,
                "name": str(cfg.get("name", k_str)),
                "buycounts": buy_cnt,
                "comkey": str(max_stage),
                "mop_up": frees,
                "stage_award": _dayfb_stage_award_str(dfb, k_str, max_stage),
            }
        )
    return out


def _run_daily_fb_battle(sess: Any, key_str: str, stage_str: str) -> tuple[dict[str, Any], dict[str, Any] | None, list[tuple[int, int]]]:
    dl_cfg = config_loader.get_table("dailylevelsConfig")
    cfg = dl_cfg.get(key_str)
    if not isinstance(cfg, dict):
        return _load_pve_readonly_view(sess.uid), None, []
    stages = cfg.get("list") or {}
    if stage_str not in stages:
        return _load_pve_readonly_view(sess.uid), None, []
    stage_cfg = stages[stage_str]
    stage_num = max(1, int(stage_str)) if stage_str.isdigit() else 1

    # Pre-validate on read-only view so rejected/cold cross-day calls perform 0 disk writes
    ro_state = _load_pve_readonly_view(sess.uid)
    open_lv = int(cfg.get("open_level", 0) or 0)
    ro_role = ro_state.get("role") if isinstance(ro_state.get("role"), dict) else {}
    ro_lv = int(ro_role.get("level", 1) or 1)
    if open_lv > 0 and ro_lv < open_lv:
        return ro_state, None, []
    ro_dfb = ro_state.get("daily_fb") if isinstance(ro_state.get("daily_fb"), dict) else {}
    ro_used = ro_dfb.get("used") if isinstance(ro_dfb.get("used"), dict) else {}
    ro_buy = ro_dfb.get("buy") if isinstance(ro_dfb.get("buy"), dict) else {}
    free_base = int(cfg.get("free", 2))
    try:
        ro_used_cnt = max(0, int(ro_used.get(key_str, 0) or 0))
    except (TypeError, ValueError):
        ro_used_cnt = 0
    if ro_used_cnt >= free_base:
        try:
            ro_buy_cnt = max(0, int(ro_buy.get(key_str, 0) or 0))
        except (TypeError, ValueError):
            ro_buy_cnt = 0
        num_list = cfg.get("num") or [[200000003, 50]]
        if ro_buy_cnt >= len(num_list):
            return ro_state, None, []
        cost_pair = num_list[ro_buy_cnt]
        if player_state.get_item_count(ro_state, int(cost_pair[0])) < int(cost_pair[1]):
            return ro_state, None, []

    can_run = [False]

    def _deduct_attempt(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        role_d = st.get("role") if isinstance(st.get("role"), dict) else {}
        role_lv = int(role_d.get("level", 1) or 1)
        if open_lv > 0 and role_lv < open_lv:
            return
        dfb = st.get("daily_fb")
        if not isinstance(dfb, dict):
            dfb = {}
            st["daily_fb"] = dfb
        used_map = dfb.get("used")
        if not isinstance(used_map, dict):
            used_map = {}
            dfb["used"] = used_map
        buy_map = dfb.get("buy")
        if not isinstance(buy_map, dict):
            buy_map = {}
            dfb["buy"] = buy_map
        # Clean legacy invalid keys (e.g. "0" from older save_shjtest.json)
        max_map = dfb.get("max_stage")
        if not isinstance(max_map, dict):
            max_map = {}
            dfb["max_stage"] = max_map
        for m_dict in (used_map, buy_map, max_map):
            for bad_k in [k for k in list(m_dict.keys()) if k not in dl_cfg]:
                m_dict.pop(bad_k, None)
        try:
            used_cnt = max(0, int(used_map.get(key_str, 0) or 0))
        except (TypeError, ValueError):
            used_cnt = 0
        if used_cnt < free_base:
            used_map[key_str] = used_cnt + 1
            can_run[0] = True
        else:
            try:
                buy_cnt = max(0, int(buy_map.get(key_str, 0) or 0))
            except (TypeError, ValueError):
                buy_cnt = 0
            num_list = cfg.get("num") or [[200000003, 50]]
            if buy_cnt >= len(num_list):
                return
            cost_pair = num_list[buy_cnt]
            if not player_state.modify_currency(st, int(cost_pair[0]), -int(cost_pair[1])):
                return
            buy_map[key_str] = buy_cnt + 1
            can_run[0] = True

    state = player_state.mutate_player(sess.uid, _deduct_attempt)
    if not can_run[0]:
        return state, None, []

    res_cid = int(stage_cfg.get("res_id", 12010105))
    fight_id = int(stage_cfg.get("fight", FIGHT_TYPE_DAILY_FB * 1_000_000 + int(key_str) * 1000 + stage_num))
    raw_awards = stage_cfg.get("award") or []
    rec_power = max(1000, int(stage_cfg.get("open", 1000) or 1000))
    enemy_lv = min(150, 10 + stage_num * 12)
    enemy_star = min(10, 4 + stage_num // 2)

    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pve_enemy_squad(10900 + int(key_str) * 100 + stage_num, primary_cid=res_cid, count=min(5, 3 + stage_num // 3)),
        fight_type=FIGHT_TYPE_DAILY_FB,
        battle_id=fight_id,
        rname=f"日常副本-{cfg.get('name', key_str)}-{stage_num}",
        awards=raw_awards,
        enemy_level=enemy_lv,
        enemy_star=enemy_star,
        enemy_target_power=rec_power,
    )

    win = int(fight_dict.get("result", 0)) == 1
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        battle_engine.record_battle_video(st, fight_dict)
        dfb = st.setdefault("daily_fb", {})
        max_map = dfb.setdefault("max_stage", {})
        if win:
            cur_max = int(max_map.get(key_str, 1))
            max_map[key_str] = max(cur_max, min(len(stages) + 1, stage_num + 1))
            granted.extend(_grant_awards(st, raw_awards))
        _inc_daily_progress(st, "daily_fb", 1)

    state = player_state.mutate_player(sess.uid, _mutate)
    return state, fight_dict, granted


def _handle_10901_dayfb_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    return [("SEND", 30901, proto_schema.encode_by_id(30901, {"dayfblist": _build_dayfb_list(state)}))]


def _handle_10902_dayfb_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Fb_Challenge", body)
    key_str = str(req.get("keyname", 1))
    stage_str = str(req.get("indexname", "1"))
    state, fight_dict, granted = _run_daily_fb_battle(sess, key_str, stage_str)
    if fight_dict is None:
        return [
            ("SEND", 30902, proto_schema.encode_by_id(30902, {"success": 0})),
            ("SEND", 30901, proto_schema.encode_by_id(30901, {"dayfblist": _build_dayfb_list(state)})),
            *_sync_packets(state),
        ]
    win = int(fight_dict.get("result", 0)) == 1
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 30902, proto_schema.encode_by_id(30902, {"success": 1 if win else 0})),
        ("SEND", 30901, proto_schema.encode_by_id(30901, {"dayfblist": _build_dayfb_list(state)})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _handle_10903_dayfb_fs_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    return [("SEND", 30903, proto_schema.encode_by_id(30903, {"dayfblist": _build_dayfb_list(state)}))]


def _handle_10904_dayfb_fs_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_FbFs_Challenge", body)
    key_str = str(req.get("keyname", 1))
    state = _load_pve_readonly_view(sess.uid)
    dfb = state.get("daily_fb") if isinstance(state.get("daily_fb"), dict) else {}
    max_map = dfb.get("max_stage") if isinstance(dfb.get("max_stage"), dict) else {}
    try:
        stage_num_cur = max(1, int(max_map.get(key_str, 1) or 1))
    except (TypeError, ValueError):
        stage_num_cur = 1
    stage_str = str(stage_num_cur)
    dl_cfg = config_loader.get_table("dailylevelsConfig")
    max_s = len((dl_cfg.get(key_str) or {}).get("list") or {})
    if max_s > 0 and int(stage_str) > max_s:
        stage_str = str(max_s)
    state, fight_dict, granted = _run_daily_fb_battle(sess, key_str, stage_str)
    if fight_dict is None:
        return [
            ("SEND", 30904, proto_schema.encode_by_id(30904, {"success": 0})),
            ("SEND", 30903, proto_schema.encode_by_id(30903, {"dayfblist": _build_dayfb_list(state)})),
            *_sync_packets(state),
        ]
    win = int(fight_dict.get("result", 0)) == 1
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 30904, proto_schema.encode_by_id(30904, {"success": 1 if win else 0})),
        ("SEND", 30903, proto_schema.encode_by_id(30903, {"dayfblist": _build_dayfb_list(state)})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


_DAYFB_STAGE_AWARDS: dict[str, list[list[int]]] = {
    "2": [[200000002, 50000]],
    "4": [[200000002, 100000]],
    "6": [[200000003, 50]],
    "8": [[200000003, 100]],
}


def _handle_10905_dayfb_all_sweep(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_DayFuBenAllS_Send", body)
    s_list = req.get("s_list") or []
    dl_cfg = config_loader.get_table("dailylevelsConfig")
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        dfb = _dict_rw(st, "daily_fb")
        used_map = _dict_rw(dfb, "used")
        buy_map = _dict_rw(dfb, "buy")
        max_map = _dict_rw(dfb, "max_stage")
        raw_awards: list[Any] = []
        role_lv = int(_dict_ro(st, "role").get("level", 1) or 1)
        for entry in s_list:
            k_str = str(entry.get("key", ""))
            cnt = max(0, int(entry.get("value", 0)))
            cfg = dl_cfg.get(k_str)
            if not isinstance(cfg, dict) or cnt <= 0:
                continue
            open_lv = int(cfg.get("open_level", 0) or 0)
            if open_lv > 0 and role_lv < open_lv:
                continue
            max_st = int(max_map.get(k_str, 1))
            if max_st <= 1:
                continue
            stages = cfg.get("list") or {}
            cleared_stage = str(max(1, min(len(stages), max_st - 1)))
            stage_awards = (stages.get(cleared_stage) or {}).get("award") or []
            free_base = int(cfg.get("free", 2))
            num_list = cfg.get("num") or [[200000003, 50]]
            for _ in range(cnt):
                u = int(used_map.get(k_str, 0))
                if u < free_base:
                    used_map[k_str] = u + 1
                else:
                    b = int(buy_map.get(k_str, 0))
                    if b >= len(num_list):
                        break
                    cost_pair = num_list[b]
                    if not player_state.modify_currency(st, int(cost_pair[0]), -int(cost_pair[1])):
                        break
                    buy_map[k_str] = b + 1
                raw_awards.extend(stage_awards)
                _inc_daily_progress(st, "daily_fb", 1)
        granted.extend(_grant_awards(st, raw_awards))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 30905, proto_schema.encode_by_id(30905, {"suc": 1 if granted else 0})),
        ("SEND", 30901, proto_schema.encode_by_id(30901, {"dayfblist": _build_dayfb_list(state)})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_10906_dayfb_state_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_DayFuBenAllS_State_Get", body) if body else {}
    raw_ga = str(req.get("get_award", ""))
    parts = raw_ga.split("#")
    fb_key = parts[0] if parts and parts[0].isdigit() else ""
    req_mile = parts[1] if len(parts) > 1 and parts[1] in ("2", "4", "6", "8") else None
    dl_cfg = config_loader.get_table("dailylevelsConfig")
    if fb_key not in dl_cfg:
        state = _load_player_with_reset(sess.uid)
        return [
            ("SEND", 30906, proto_schema.encode_by_id(30906, {
                "suc": 0,
                "id": int(fb_key) if fb_key.isdigit() else 0,
                "stage_award": "",
            })),
            ("SEND", 30901, proto_schema.encode_by_id(30901, {"dayfblist": _build_dayfb_list(state)})),
        ]
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        dfb = _dict_rw(st, "daily_fb")
        max_stage = max(1, int(_dict_ro(dfb, "max_stage").get(fb_key, 1) or 1))
        claimed_map = _dict_rw(dfb, "stage_claimed")
        raw_c = claimed_map.get(fb_key)
        claimed = [str(x) for x in (raw_c if isinstance(raw_c, list) else [])]
        candidates = (req_mile,) if req_mile else ("2", "4", "6", "8")
        for milestone in candidates:
            if milestone not in claimed and max_stage > int(milestone):
                claimed.append(milestone)
                award_rows = _build_dayfb_milestone_awards(dl_cfg, fb_key, milestone)
                granted.extend(_grant_awards(st, award_rows))
                if req_mile is None:
                    break
        claimed_map[fb_key] = claimed

    state = player_state.mutate_player(sess.uid, _mutate)
    dfb = _dict_ro(state, "daily_fb")
    max_stage = max(1, int(_dict_ro(dfb, "max_stage").get(fb_key, 1) or 1))
    stage_award_str = _dayfb_stage_award_str(dfb, fb_key, max_stage)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 30906, proto_schema.encode_by_id(30906, {
            "suc": 1 if granted else 0,
            "id": int(fb_key),
            "stage_award": stage_award_str,
        })),
        ("SEND", 30901, proto_schema.encode_by_id(30901, {"dayfblist": _build_dayfb_list(state)})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


# ---------- 121xx 暴走试炼 ----------

def _violence_sorted_ids() -> list[int]:
    vp = config_loader.get_table("violencepassConfig")
    return sorted(int(k) for k in vp.keys() if str(k).isdigit())


def _violence_curr_id(state: dict[str, Any]) -> int:
    v_ids = _violence_sorted_ids()
    if not v_ids:
        return 10101
    floor = max(1, int(state.get("violence", {}).get("floor", 1)))
    return v_ids[min(len(v_ids) - 1, floor - 1)]


def _build_baoli_ranks(state: dict[str, Any]) -> list[dict[str, Any]]:
    role = state.get("role", {})
    floor = int(state.get("violence", {}).get("floor", 1))
    combat = _role_combat(state)
    robots = config_loader.get_table("robotConfig")
    ranks: list[dict[str, Any]] = [
        {
            "playerid": str(role.get("player_id", "100001")),
            "cid": str(role.get("head", 60001312)),
            "level": int(role.get("level", 60)),
            "name": str(role.get("role_name", "本地道君")),
            "baonum": floor,
            "rank": 1,
            "power": combat,
            "force": 0,
        }
    ]
    for idx in range(1, 10):
        rob = robots.get(str(idx * 40), {})
        if not rob:
            continue
        ranks.append(
            {
                "playerid": f"rob{idx * 40}",
                "cid": _robot_head_id(rob),
                "level": int(rob.get("lv", 40)),
                "name": str(rob.get("name", f"妖修{idx}")),
                "baonum": max(1, floor + 4 - idx),
                "rank": idx + 1,
                "power": int(rob.get("capability", 20000)),
                "force": 0,
            }
        )
    ranks.sort(key=lambda x: (-int(x["baonum"]), -int(x["power"])))
    for i, r in enumerate(ranks, start=1):
        r["rank"] = i
    return ranks


def _handle_12101_baopower_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    vio = state.get("violence", {})
    floor = int(vio.get("floor", 1))
    max_floor = max(floor, int(vio.get("max_floor", floor)))
    return [
        ("SEND", 32101, proto_schema.encode_by_id(32101, {
            "baoid": floor,
            "ischallge": int(vio.get("ischallge", 1)),
            "maxbaoid": max_floor,
            "num": int(vio.get("counts", 0)),
            "getaward": int(vio.get("friaward_got", 0)),
        }))
    ]


def _handle_12102_baoranks_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 32102, proto_schema.encode_by_id(32102, {"ranks": _build_baoli_ranks(state)}))]


def _run_violence_battle(
    sess: Any,
    target_id: int | None = None,
    form_override: dict[str, Any] | None = None,
) -> list[tuple[str, int, bytes]]:
    vp = config_loader.get_table("violencepassConfig")
    v_ids = _violence_sorted_ids()
    state = _load_player_with_reset(sess.uid)
    vio = state.get("violence", {})
    floor = max(1, int(vio.get("floor", 1)))
    curr_id = _violence_curr_id(state)

    if target_id is not None and target_id < curr_id and str(target_id) in vp:
        # 扫荡已通关关卡
        vc = config_loader.get_table("violenceConfig")
        labour_once = int(vc.get("labour_once", 10))
        raw_awards = vp[str(target_id)].get("award_sweep") or []
        granted: list[tuple[int, int]] = []

        def _mutate_sweep(st: dict[str, Any]) -> None:
            _ensure_pve_daily_reset(st)
            v = st.setdefault("violence", {})
            cur_pow = int(v.get("power", int(vc.get("labour_max", 120))))
            if cur_pow < labour_once:
                return
            v["power"] = cur_pow - labour_once
            v["counts"] = int(v.get("counts", 0)) + 1
            granted.extend(_grant_awards(st, raw_awards))

        state = player_state.mutate_player(sess.uid, _mutate_sweep)
        packets: list[tuple[str, int, bytes]] = [
            ("SEND", 32109, proto_schema.encode_by_id(32109, {
                "curr_id": _violence_curr_id(state),
                "curr_state": int(state.get("violence", {}).get("curr_state", 0)),
                "power": int(state.get("violence", {}).get("power", 120)),
                "counts": int(state.get("violence", {}).get("counts", 0)),
            })),
        ]
        if granted:
            packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
        return packets

    # Do not allow skipping ahead past curr_id
    use_id = curr_id
    row = vp.get(str(use_id)) or vp.get(str(v_ids[0]), {})
    model_cid = int(row.get("model", 12010405))
    raw_awards = row.get("award_fight") or []
    active_buffs = list(vio.get("buffs") or [])
    buff_factor = max(0.65, 1.0 - 0.08 * min(4, len(active_buffs)))

    battle_state = state
    if isinstance(form_override, dict) and form_override.get("form_list"):
        battle_state = dict(state)
        teams_copy = dict(state.get("teams") or {})
        base_t1 = dict(teams_copy.get("1") or {"team_id": 1})
        base_t1["form_id"] = int(form_override.get("form_id", base_t1.get("form_id", 1)) or 1)
        base_t1["form_list"] = list(form_override.get("form_list") or [])
        if "jialiid" in form_override:
            base_t1["jialiid"] = int(form_override.get("jialiid", 0) or 0)
        teams_copy["1"] = base_t1
        battle_state["teams"] = teams_copy

    fight_dict = battle_engine.solve_generic_battle(
        battle_state,
        enemy_cids=_build_pve_enemy_squad(12100 + floor, primary_cid=model_cid, count=5),
        fight_type=FIGHT_TYPE_VIOLENCE,
        battle_id=FIGHT_TYPE_VIOLENCE * 1_000_000 + floor,
        rname=f"暴走试炼-{use_id}",
        awards=raw_awards,
        enemy_scale=min(2.5, 0.55 + floor * 0.02) * buff_factor,
    )

    granted_vio: list[tuple[int, int]] = []
    if int(fight_dict.get("result", 0)) == 1:
        def _mutate_win(st: dict[str, Any]) -> None:
            v = st.setdefault("violence", {})
            v["floor"] = min(len(v_ids), int(v.get("floor", 1)) + 1)
            v["max_floor"] = max(int(v.get("max_floor", 1)), int(v["floor"]))
            v["curr_state"] = 0
            v["counts"] = int(v.get("counts", 0)) + 1
            if isinstance(form_override, dict):
                v["last_from"] = dict(form_override)
            battle_engine.record_battle_video(st, fight_dict)
            granted_vio.extend(_grant_awards(st, raw_awards))

        state = player_state.mutate_player(sess.uid, _mutate_win)
    elif isinstance(form_override, dict):
        state = player_state.mutate_player(
            sess.uid,
            lambda st: st.setdefault("violence", {}).__setitem__("last_from", dict(form_override)),
        )

    vio_after = state.get("violence", {})
    new_floor = int(vio_after.get("floor", 1))
    packets_vio: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 32101, proto_schema.encode_by_id(32101, {
            "baoid": new_floor,
            "ischallge": int(vio_after.get("ischallge", 1)),
            "maxbaoid": max(new_floor, int(vio_after.get("max_floor", new_floor))),
            "num": int(vio_after.get("counts", 0)),
            "getaward": int(vio_after.get("friaward_got", 0)),
        })),
        ("SEND", 32109, proto_schema.encode_by_id(32109, {
            "curr_id": _violence_curr_id(state),
            "curr_state": int(vio_after.get("curr_state", 0)),
            "power": int(vio_after.get("power", 120)),
            "counts": int(vio_after.get("counts", 0)),
        })),
    ]
    if granted_vio:
        packets_vio.extend(handlers.push_award_and_sync(state, granted_vio, award_type=1))
    else:
        packets_vio.extend(_sync_packets(state))
    return packets_vio


def _handle_12103_baoli_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Baoli_Challge", body) if body else {"from": {}}
    form = req.get("from") or {}
    return _run_violence_battle(sess, form_override=form if isinstance(form, dict) else None)


def _friend_baopets(state: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any] | None, dict[str, Any] | None]:
    friends = (state.get("friends") or {}).get("list") or []
    friendpets: list[dict[str, Any]] = []
    for idx, f in enumerate(friends[:5]):
        friendpets.append(
            {
                "uid": f"fp_{idx + 1}",
                "cid": "12010212",
                "level": int(f.get("level", 60)),
                "star": 6,
                "power": int(f.get("power", 120000)) // 5,
                "playerid": str(f.get("uid", f"npc_{idx + 1}")),
                "playername": str(f.get("name", "仙友")),
            }
        )
    vio = state.get("violence", {})
    otherpet = vio.get("support_other")
    mypet = vio.get("support_my")
    return friendpets, otherpet, mypet


def _handle_12104_baoli_zhiy(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    friendpets, otherpet, mypet = _friend_baopets(state)
    payload: dict[str, Any] = {"friendpets": friendpets}
    if otherpet:
        payload["otherpet"] = otherpet
    if mypet:
        payload["mypet"] = mypet
    return [("SEND", 32104, proto_schema.encode_by_id(32104, payload))]


def _handle_12105_baolizy_doing(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Baolizy_Doing", body)
    tyepnum = int(req.get("tyepnum", 0))
    pid = str(req.get("playerid", ""))
    p_uid = str(req.get("uid", ""))
    petdata_holder: list[dict[str, Any]] = []

    def _mutate(st: dict[str, Any]) -> None:
        vio = st.setdefault("violence", {})
        friendpets, _, _ = _friend_baopets(st)
        if tyepnum == 0:
            chosen = next((fp for fp in friendpets if fp["uid"] == p_uid or fp["playerid"] == pid), None)
            if chosen is None:
                chosen = friendpets[0] if friendpets else {
                    "uid": p_uid or "fp_1",
                    "cid": "12010212",
                    "level": 60,
                    "star": 6,
                    "power": 100000,
                    "playerid": pid or "npc_100002",
                    "playername": "青丘狐仙",
                }
            vio["support_other"] = chosen
            petdata_holder.append(chosen)
        else:
            p = next((pt for pt in st.get("partners", []) if str(pt.get("uid")) == p_uid), None)
            if p is None and st.get("partners"):
                p = st["partners"][0]
            chosen = {
                "uid": str((p or {}).get("uid", "p_1001")),
                "cid": str((p or {}).get("cid", 12010212)),
                "level": int((p or {}).get("level", 65)),
                "star": int((p or {}).get("star", 6)),
                "power": int((p or {}).get("power", 100000)),
                "playerid": str(st.get("role", {}).get("player_id", "100001")),
                "playername": str(st.get("role", {}).get("role_name", "本地道君")),
            }
            vio["support_my"] = chosen
            petdata_holder.append(chosen)

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 32105, proto_schema.encode_by_id(32105, {"petdata": petdata_holder[0]}))]


def _handle_12106_baoli_friaward(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Friaward_get", body) if body else {"dianid": 1}
    dianid = int(req.get("dianid", 0) or 0)
    if dianid <= 0 or dianid > 20:
        return [("SEND", 32106, proto_schema.encode_by_id(32106, {"suc": 0, "dianid": dianid}))]
    ro_state = _load_pve_readonly_view(sess.uid)
    ro_vio = ro_state.get("violence") if isinstance(ro_state.get("violence"), dict) else {}
    ro_claimed = {int(x) for x in (ro_vio.get("friaward_claimed") or []) if str(x).isdigit()} if isinstance(ro_vio.get("friaward_claimed"), list) else set()
    try:
        ro_got = int(ro_vio.get("friaward_got", 0) or 0)
    except (TypeError, ValueError):
        ro_got = 0
    if ro_got > 0:
        ro_claimed.add(ro_got)
    if dianid in ro_claimed:
        return [("SEND", 32106, proto_schema.encode_by_id(32106, {"suc": 0, "dianid": dianid}))]

    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        vio = st.get("violence")
        if not isinstance(vio, dict):
            vio = {}
            st["violence"] = vio
        raw_cl = vio.get("friaward_claimed")
        claimed = [int(x) for x in (raw_cl if isinstance(raw_cl, list) else []) if str(x).isdigit()]
        try:
            got_v = int(vio.get("friaward_got", 0) or 0)
        except (TypeError, ValueError):
            got_v = 0
        if got_v > 0 and got_v not in claimed:
            claimed.append(got_v)
        if dianid in claimed:
            return
        claimed.append(dianid)
        vio["friaward_claimed"] = claimed[-30:]
        vio["friaward_got"] = dianid
        vp_cfg = config_loader.get_table("violencepassConfig") or {}
        vp_row = vp_cfg.get(str(dianid)) or vp_cfg.get(str(10100 + max(1, dianid % 100))) or {}
        fri_awards = vp_row.get("award_fight") or vp_row.get("award_explore") or [[200000020, 150], [200000009, 5000], [200000002, 15000]]
        granted.extend(_grant_awards(st, fri_awards))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 32106, proto_schema.encode_by_id(32106, {"suc": 1 if granted else 0, "dianid": dianid})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_12107_baoli_buff(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    buff_cfg = config_loader.get_table("buffConfig")
    valid_ids = [int(k) for k in buff_cfg.keys() if str(k).isdigit() and int(k) >= 300000000]
    if len(valid_ids) >= 3:
        choices = sorted(valid_ids)[:3]
    else:
        choices = [301013112, 301013113, 301013114]
    return [("SEND", 32107, proto_schema.encode_by_id(32107, {"buffs": choices}))]


def _handle_12108_baoli_selbuff(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Baoli_Selbuff", body)
    buffid = int(req.get("buffid", 0) or 0)
    if buffid <= 0:
        return [("SEND", 32108, proto_schema.encode_by_id(32108, {"buffid": 0}))]

    def _mutate(st: dict[str, Any]) -> None:
        vio = st.get("violence")
        if not isinstance(vio, dict):
            vio = {}
            st["violence"] = vio
        raw_b = vio.get("buffs")
        buffs = [int(x) for x in (raw_b if isinstance(raw_b, list) else []) if str(x).isdigit()]
        if buffid not in buffs:
            buffs.append(buffid)
        vio["buffs"] = buffs[-30:]

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 32108, proto_schema.encode_by_id(32108, {"buffid": buffid}))]


def _handle_12111_new_baoli_buy(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    vc = config_loader.get_table("violenceConfig")
    add_amt = int(vc.get("labout_buyadd", 20))
    costs = vc.get("labout_buycost") or [50]
    vip_buy_table = vc.get("labout_vipbuy") or []
    max_lab = int(vc.get("labour_max", 120))

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        vio = st.setdefault("violence", {})
        bought = int(vio.get("buy_count", 0))
        role = st.get("role") or {}
        vip_lv = max(0, int(role.get("vip_level", role.get("vip", 0)) or 0))
        if isinstance(vip_buy_table, list) and vip_buy_table:
            buy_cap = max(1, int(vip_buy_table[min(vip_lv, len(vip_buy_table) - 1)] or len(costs)))
        else:
            buy_cap = max(1, len(costs))
        if bought >= buy_cap:
            return
        cost_dia = int(costs[min(bought, len(costs) - 1)])
        if not player_state.modify_currency(st, 200000003, -cost_dia):
            return
        vio["buy_count"] = bought + 1
        vio["power"] = int(vio.get("power", max_lab)) + add_amt

    state = player_state.mutate_player(sess.uid, _mutate)
    vio = state.get("violence", {})
    return [
        ("SEND", 32109, proto_schema.encode_by_id(32109, {
            "curr_id": _violence_curr_id(state),
            "curr_state": int(vio.get("curr_state", 0)),
            "power": int(vio.get("power", max_lab)),
            "counts": int(vio.get("counts", 0)),
        })),
        *_sync_packets(state),
    ]


def _handle_12109_new_baoli_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    vc = config_loader.get_table("violenceConfig")
    max_lab = int(vc.get("labour_max", 120))
    state = _load_player_with_reset(sess.uid)
    vio = state.get("violence", {})
    return [
        ("SEND", 32109, proto_schema.encode_by_id(32109, {
            "curr_id": _violence_curr_id(state),
            "curr_state": int(vio.get("curr_state", 0)),
            "power": int(vio.get("power", max_lab)),
            "counts": int(vio.get("counts", 0)),
        }))
    ]


def _handle_12110_new_baoli_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_NewBaoLi_Challge", body) if body else {"id_num": 10101}
    return _run_violence_battle(sess, target_id=int(req.get("id_num", 10101)))


# ---------- 129xx 阵营传记 ----------

def _camp_story_has_vip_privilege(state: dict[str, Any]) -> bool:
    role = state.get("role") if isinstance(state.get("role"), dict) else {}
    return int(role.get("vip_level", role.get("vip", 0)) or 0) > 0


def _camp_story_buy_list(cb_cfg: dict[str, Any], state: dict[str, Any]) -> list[Any]:
    if _camp_story_has_vip_privilege(state) and cb_cfg.get("vip_buy"):
        return list(cb_cfg.get("vip_buy") or [])
    return list(cb_cfg.get("buy") or [])


def _camp_story_free_times(cb_cfg: dict[str, Any], state: dict[str, Any]) -> int:
    if _camp_story_has_vip_privilege(state) and cb_cfg.get("vip_free") is not None:
        return int(cb_cfg.get("vip_free", 12) or 12)
    return int(cb_cfg.get("free", 10) or 10)


def _seconds_until_daily_reset() -> int:
    return max(60, 86400 - (int(time.time() + 8 * 3600) % 86400))


def _dict_ro(container: Any, key: str) -> dict[str, Any]:
    val = container.get(key) if isinstance(container, dict) else None
    return val if isinstance(val, dict) else {}


def _dict_rw(container: dict[str, Any], key: str, default: dict[str, Any] | None = None) -> dict[str, Any]:
    val = container.get(key)
    if not isinstance(val, dict):
        val = dict(default) if default is not None else {}
        container[key] = val
    return val


def _build_camp_story_info(state: dict[str, Any]) -> dict[str, Any]:
    cb_cfg = config_loader.get_table("campbiographyConfig")
    cs = _dict_ro(state, "camp_story")
    buy_list = _camp_story_buy_list(cb_cfg, state)
    free_times = _camp_story_free_times(cb_cfg, state)
    buy_used = int(cs.get("buy_times", 0) or 0)
    is_buy = 1 if buy_used > 0 else 0
    if is_buy == 0:
        normal_buy = list(cb_cfg.get("buy") or [])
        remain_buy = len(normal_buy) if normal_buy else min(2, len(buy_list))
    else:
        remain_buy = max(0, len(buy_list) - buy_used)
    return {
        "open_types": ["1", "2", "3", "4", "5"],
        "challenge": int(cs.get("times", free_times)),
        "buy": remain_buy,
        "remain": _seconds_until_daily_reset(),
        "is_buy": is_buy,
    }


def _handle_12901_camp_story_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    return [("SEND", 32901, proto_schema.encode_by_id(32901, _build_camp_story_info(state)))]


def _handle_12902_camp_story_rank(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    cs = _dict_ro(state, "camp_story")
    passed = _dict_ro(cs, "passed")
    total_passed = sum(len(v) for v in passed.values() if isinstance(v, list))
    ranks = _build_baoli_ranks(state)
    ranks[0]["baonum"] = max(1, total_passed)
    return [("SEND", 32902, proto_schema.encode_by_id(32902, {"ranks": ranks}))]


def _handle_12903_camp_story_buy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Camp_Story_Buy", body) if body else {"count": 1}
    count = max(1, int(req.get("count", 1)))
    cb_cfg = config_loader.get_table("campbiographyConfig")
    success = [0]

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        cs = _dict_rw(st, "camp_story")
        buy_list = _camp_story_buy_list(cb_cfg, st) or [[200000003, 50]]
        free_times = _camp_story_free_times(cb_cfg, st)
        used = int(cs.get("buy_times", 0))
        if used >= len(buy_list):
            return
        max_avail = min(count, len(buy_list) - used)
        bought = 0
        for i in range(max_avail):
            cost_pair = buy_list[used + i]
            if not player_state.modify_currency(st, int(cost_pair[0]), -int(cost_pair[1])):
                break
            bought += 1
        if bought <= 0:
            return
        cs["buy_times"] = used + bought
        cs["times"] = int(cs.get("times", free_times)) + bought
        success[0] = 1

    state = player_state.mutate_player(sess.uid, _mutate)
    info = _build_camp_story_info(state)
    return [
        ("SEND", 32903, proto_schema.encode_by_id(32903, {"success": success[0], "buy": info["buy"]})),
        *_sync_packets(state),
    ]


def _handle_12904_camp_story_details(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Camp_Story_Details", body) if body else {"type": 1}
    camp_type = int(req.get("type", 1))
    state = player_state.load_player(sess.uid)
    cb_cfg = config_loader.get_table("campbiographyConfig") or {}
    valid_stages = set(((cb_cfg.get("pass") or {}).get(str(camp_type)) or {}).get("list") or {})
    cs = _dict_ro(state, "camp_story")
    raw_passed = _dict_ro(cs, "passed").get(str(camp_type))
    raw_list = raw_passed if isinstance(raw_passed, list) else []
    passed = [str(x) for x in raw_list if str(x) in valid_stages] if valid_stages else []
    return [
        ("SEND", 32904, proto_schema.encode_by_id(32904, {
            "type": camp_type,
            "challenge": passed,
        }))
    ]


def _handle_12905_camp_story_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Camp_Story_Challenge", body)
    camp_type = int(req.get("type", 0) or 0)
    stage_id = int(req.get("get_id", 0) or 0)
    cb_cfg = config_loader.get_table("campbiographyConfig") or {}
    pass_cfg = cb_cfg.get("pass") or {}
    camp_cfg = pass_cfg.get(str(camp_type))
    stage_cfg = (camp_cfg.get("list") or {}).get(str(stage_id)) if isinstance(camp_cfg, dict) else None

    state = _load_player_with_reset(sess.uid)
    cs_pre = _dict_ro(state, "camp_story")
    passed_map = _dict_ro(cs_pre, "passed")
    raw_pre = passed_map.get(str(camp_type))
    pre_list = raw_pre if isinstance(raw_pre, list) else []
    if not isinstance(camp_cfg, dict) or not isinstance(stage_cfg, dict):
        passed_now = [str(x) for x in pre_list if str(x) != "0"]
        return [
            ("SEND", 32904, proto_schema.encode_by_id(32904, {"type": camp_type, "challenge": passed_now})),
            ("SEND", 32901, proto_schema.encode_by_id(32901, _build_camp_story_info(state))),
        ]
    free_times = _camp_story_free_times(cb_cfg, state)
    if int(cs_pre.get("times", free_times)) <= 0:
        passed_now = [str(x) for x in pre_list]
        return [
            ("SEND", 32904, proto_schema.encode_by_id(32904, {"type": camp_type, "challenge": passed_now})),
            ("SEND", 32901, proto_schema.encode_by_id(32901, _build_camp_story_info(state))),
        ]
    passed_list = [str(x) for x in pre_list]
    is_first = str(stage_id) not in passed_list
    raw_awards = (
        stage_cfg.get("frist_award")
        if is_first
        else stage_cfg.get("sweep_award")
    ) or [[201000008, 10]]

    fight_id = int(stage_cfg.get("fight", FIGHT_TYPE_CAMP_STORY * 1_000_000 + camp_type * 100 + stage_id))
    rec = max(1, int(stage_cfg.get("recommend", 50000)))
    combat = _role_combat(state)
    enemy_scale = max(0.35, min(2.5, (rec / max(combat, 60000)) * 0.8))

    show_cid = int(camp_cfg.get("show", 0) or 0)
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pve_enemy_squad(12900 + camp_type * 100 + stage_id, primary_cid=show_cid, count=5, preferred_camp=camp_type),
        fight_type=FIGHT_TYPE_CAMP_STORY,
        battle_id=fight_id,
        rname=f"阵营传记-{camp_type}-{stage_id}",
        awards=raw_awards,
        enemy_scale=enemy_scale,
    )

    granted: list[tuple[int, int]] = []
    won = int(fight_dict.get("result", 0)) == 1

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        battle_engine.record_battle_video(st, fight_dict)
        if not won:
            return
        cs = st.get("camp_story")
        if not isinstance(cs, dict):
            cs = {}
            st["camp_story"] = cs
        times = int(cs.get("times", _camp_story_free_times(cb_cfg, st)))
        if times <= 0:
            return
        cs["times"] = times - 1
        p_map = cs.get("passed")
        if not isinstance(p_map, dict):
            p_map = {}
            cs["passed"] = p_map
        p_map.pop("0", None)
        raw_pl = p_map.get(str(camp_type))
        p_list = [str(x) for x in (raw_pl if isinstance(raw_pl, list) else []) if str(x) != "0"]
        if str(stage_id) not in p_list:
            p_list.append(str(stage_id))
        p_map[str(camp_type)] = p_list[-200:]
        granted.extend(_grant_awards(st, raw_awards))

    state = player_state.mutate_player(sess.uid, _mutate)

    after_passed_raw = _dict_ro(_dict_ro(state, "camp_story"), "passed").get(str(camp_type))
    new_passed = [str(x) for x in (after_passed_raw if isinstance(after_passed_raw, list) else [])]
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 32904, proto_schema.encode_by_id(32904, {"type": camp_type, "challenge": new_passed})),
        ("SEND", 32901, proto_schema.encode_by_id(32901, _build_camp_story_info(state))),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


# ---------- 199xx 圣兽与血脉 ----------

def _sync_power_packets(state: dict[str, Any]) -> list[tuple[str, int, bytes]]:
    return [
        ("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": state.get("partners", [])})),
        ("PUSH", 50005, handlers.encode_team_packet(state, team_id=1)),
        *_sync_packets(state),
    ]

def _normalize_holy_beast_entry(entry: dict[str, Any]) -> dict[str, Any]:
    bid = int(entry.get("id", 1) or 1)
    lv = int(entry.get("lv", 1) or 1)
    star = int(entry.get("star", 1) or 1)
    stage = int(entry.get("stage", 0) or 0)
    act = int(entry.get("activation", 1) or 0)
    score = int(entry.get("score", lv * 100 + star * 300 + stage * 150) or 0)
    return {"id": bid, "lv": lv, "star": star, "stage": stage, "score": score, "activation": act}


def _find_or_create_beast(beasts: list[dict[str, Any]], bid: int) -> dict[str, Any]:
    for b in beasts:
        if isinstance(b, dict) and int(b.get("id", 0) or 0) == bid:
            return b
    entry = {"id": bid, "lv": 1, "star": 1, "stage": 0, "score": 400, "activation": 1}
    beasts.append(entry)
    return entry


_DEFAULT_HOLY_BEAST_IDS: frozenset[int] = frozenset(
    {
        *range(1, 21),
        100101, 100102, 100103, 100104,
        100201, 100202, 100203, 100204,
        100301, 100302, 100303, 100304,
        100401, 100402, 100403, 100404,
        10010100,
    }
)


def _is_valid_holy_beast_id(bid: int) -> bool:
    if bid <= 0:
        return False
    cfg = config_loader.get_table("guardBeastStarConfig") or {}
    if isinstance(cfg, dict) and str(bid) in cfg:
        return True
    return bid in _DEFAULT_HOLY_BEAST_IDS


def _handle_19901_holybeast_operate(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_HolyBeast_Operate", body) if body else {"type": 4, "id": 1, "num": 1}
    op_type = int(req.get("type", 4))
    bid = int(req.get("id", 0) or 0)
    num = max(1, min(10, int(req.get("num", 1) or 1)))

    if op_type in (0, 4) or not _is_valid_holy_beast_id(bid):
        state = player_state.load_player(sess.uid)
        beasts = state.get("holy_beast", {}).get("beasts") or []
        infos = [_normalize_holy_beast_entry(b) for b in beasts if isinstance(b, dict)]
        return [("SEND", 39901, proto_schema.encode_by_id(39901, {"infos": infos}))]

    updated_holder: list[dict[str, Any]] = []

    def _mutate(st: dict[str, Any]) -> None:
        hb = st.setdefault("holy_beast", {"beasts": [], "team": [], "bloods": {}, "skills": {}})
        beasts = hb.setdefault("beasts", [])
        target = _find_or_create_beast(beasts, bid)
        if op_type == 1:
            target["activation"] = 1
            target["lv"] = max(1, min(100, int(target.get("lv", 1) or 1)))
            target["star"] = max(1, min(10, int(target.get("star", 1) or 1)))
        elif op_type == 2:
            target["activation"] = 1
            cur_lv = int(target.get("lv", 1) or 1)
            if cur_lv < 100:
                target["lv"] = min(100, cur_lv + num)
        elif op_type == 3:
            target["activation"] = 1
            cur_star = int(target.get("star", 1) or 1)
            if cur_star < 10:
                new_stage = int(target.get("stage", 0) or 0) + 1
                if new_stage >= 3:
                    target["stage"] = 0
                    target["star"] = min(10, cur_star + 1)
                else:
                    target["stage"] = new_stage
        target["score"] = int(target["lv"]) * 100 + int(target["star"]) * 300 + int(target.get("stage", 0)) * 150
        updated_holder.append(_normalize_holy_beast_entry(target))
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 39901, proto_schema.encode_by_id(39901, {"infos": updated_holder})),
        *_sync_power_packets(state),
    ]


def _handle_19902_holybeast_team_save(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_HolyBeast_Team_Save", body) if body else {"team": "", "type": 1}
    team_str = str(req.get("team", ""))
    team_type = int(req.get("type", 1) or 1)
    ids = [x for x in team_str.split("#") if x and x != "0"]

    def _mutate(st: dict[str, Any]) -> None:
        hb = st.setdefault("holy_beast", {"beasts": [], "team": [], "bloods": {}, "skills": {}})
        hb["team"] = ids
        hb.setdefault("teams_by_type", {})[str(team_type)] = team_str
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 39902, proto_schema.encode_by_id(39902, {"suc": 1, "team": team_str, "type": team_type})),
        *_sync_power_packets(state),
    ]


def _handle_19903_holybeast_blood_up(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_HolyBeast_Blood_Up", body) if body else {"type": 1, "id": 1, "item": []}
    req_type = int(req.get("type", 1))
    bid = int(req.get("id", 1) or 1)
    items = list(req.get("item") or [])

    def _mutate(st: dict[str, Any]) -> None:
        hb = st.setdefault("holy_beast", {"beasts": [], "team": [], "bloods": {}, "skills": {}})
        bloods = hb.setdefault("bloods", {})
        slot_key = str(bid)
        cur = bloods.get(slot_key)
        if not isinstance(cur, dict):
            cur = {"lv": 1, "items": {}}
        if req_type in (1, 2):
            for kv in items:
                k = str(kv.get("key", ""))
                v = str(kv.get("value", ""))
                if k:
                    cur.setdefault("items", {})[k] = v
            cur["lv"] = min(50, int(cur.get("lv", 1) or 1) + 1)
        elif req_type == 3:
            for kv in items:
                k = str(kv.get("key", ""))
                if k and k in (cur.get("items") or {}):
                    cur["items"].pop(k, None)
        bloods[slot_key] = cur
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    saved_items = (state.get("holy_beast", {}).get("bloods", {}).get(str(bid)) or {}).get("items") or {}
    out_items = [{"key": str(k), "value": str(v)} for k, v in saved_items.items()] or items
    return [
        ("SEND", 39903, proto_schema.encode_by_id(39903, {"type": req_type, "id": bid, "item": out_items})),
        *_sync_power_packets(state),
    ]


def _handle_19904_holybeast_blood_compose(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_HolyBeast_Blood_Compose", body) if body else {"uid": "b_1", "skill": 0}
    uid = str(req.get("uid", "b_1"))
    skill = int(req.get("skill", 0) or 0)

    def _mutate(st: dict[str, Any]) -> None:
        hb = st.setdefault("holy_beast", {"beasts": [], "team": [], "bloods": {}, "skills": {}})
        bloods = hb.setdefault("bloods", {})
        cur = bloods.get(uid)
        if not isinstance(cur, dict):
            cur = {"lv": 1}
        cur["lv"] = min(50, int(cur.get("lv", 1) or 1) + 1)
        bloods[uid] = cur
        if skill > 0:
            hb.setdefault("skills", {})[uid] = skill
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 39904, proto_schema.encode_by_id(39904, {"result": 1})),
        *_sync_power_packets(state),
    ]


def _handle_19905_holybeast_blood_skill(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_HolyBeast_Blood_Skill", body) if body else {"uid": "b_1", "type": 1}
    uid = str(req.get("uid", "b_1"))
    op_type = int(req.get("type", 1) or 1)

    def _mutate(st: dict[str, Any]) -> None:
        hb = st.setdefault("holy_beast", {"beasts": [], "team": [], "bloods": {}, "skills": {}})
        skills = hb.setdefault("skills", {})
        cur_sk = int(skills.get(uid, 401001001) or 401001001)
        skills[uid] = cur_sk + 1 if op_type == 1 else cur_sk
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 39905, proto_schema.encode_by_id(39905, {"result": 1})),
        *_sync_power_packets(state),
    ]


def _handle_19906_holybeast_blood_compose_onekey(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_HolyBeast_Blood_Compose_OneKey", body) if body else {"type": 1}
    op_type = int(req.get("type", 1) or 1)

    def _mutate(st: dict[str, Any]) -> None:
        hb = st.setdefault("holy_beast", {"beasts": [], "team": [], "bloods": {}, "skills": {}})
        bloods = hb.setdefault("bloods", {})
        if op_type == 2 or not bloods:
            cur = bloods.get("onekey_1")
            cur_lv = int(cur.get("lv", 1) or 1) if isinstance(cur, dict) else 1
            bloods["onekey_1"] = {"lv": min(50, cur_lv + 1)}
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    equips = [{"key": "201000004", "value": 1}]
    uses = [{"key": "201000002", "value": 2}]
    return [
        ("SEND", 39906, proto_schema.encode_by_id(39906, {"equips": equips, "uses": uses, "type": op_type})),
        *_sync_power_packets(state),
    ]


# ---------- Wave 5B: Team FB (137xx), Team Tower (138xx), Train (140xx), Camp Trial (143xx), Trial Camp (152xx), ShenWei (161xx) ----------

FIGHT_TYPE_TEAM_FB = 414
FIGHT_TYPE_TEAM_TOWER = 415
FIGHT_TYPE_TRAIN = 416
FIGHT_TYPE_CAMP_TRAIL_BASE = 420


def _build_team_fb_players(state: dict[str, Any], pass_val: int = 1) -> list[dict[str, Any]]:
    role = _dict_ro(state, "role")
    combat = player_state._compute_team_combat(state, 1) or 80000
    players = [
        {
            "player_id": str(role.get("player_id", "100001")),
            "name": str(role.get("role_name", "本地道君")),
            "power": combat,
            "level": int(role.get("level", 60)),
            "head": str(role.get("head", "60001312")),
            "is_leader": 1,
            "pass": pass_val,
        }
    ]
    tfb = _dict_ro(state, "team_fb")
    raw_buddies = tfb.get("buddies")
    buddies = [b for b in (raw_buddies if isinstance(raw_buddies, list) else []) if isinstance(b, dict)] or [{"player_id": "npc_100002", "name": "蓬莱剑侣", "power": 120000, "level": 60, "head": "60000016"}]
    for idx, buddy in enumerate(buddies[:2]):
        players.append(
            {
                "player_id": str(buddy.get("player_id", f"npc_{idx + 2}")),
                "name": str(buddy.get("name", f"仙友{idx + 1}")),
                "power": int(buddy.get("power", 120000)),
                "level": int(buddy.get("level", 60)),
                "head": str(buddy.get("head", "60000016")),
                "is_leader": 0,
                "pass": pass_val,
            }
        )
    return players


def _build_team_fb_lineups(state: dict[str, Any], team_id: str = "") -> list[dict[str, Any]]:
    pid = str(_dict_ro(state, "role").get("player_id", "100001"))
    raw_partners = state.get("partners") if isinstance(state.get("partners"), list) else []
    partners = [p for p in raw_partners if isinstance(p, dict)]
    by_uid = {str(p.get("uid", "")): p for p in partners}
    teams = _dict_ro(state, "teams")
    t_entry = teams.get(team_id) if (team_id and isinstance(teams.get(team_id), dict)) else teams.get("1")
    chosen: list[dict[str, Any]] = []
    seen_uids: set[str] = set()
    if isinstance(t_entry, dict):
        for slot in (t_entry.get("form_list") or []):
            u_str = str(slot.get("value", "") if isinstance(slot, dict) else slot[1])
            p = by_uid.get(u_str)
            if p is not None and u_str not in seen_uids:
                seen_uids.add(u_str)
                chosen.append(p)
    for p in partners:
        if len(chosen) >= 5:
            break
        u_str = str(p.get("uid", ""))
        if u_str not in seen_uids:
            seen_uids.add(u_str)
            chosen.append(p)

    out: list[dict[str, Any]] = []
    for idx, p in enumerate(chosen[:5]):
        out.append(
            {
                "player_id": pid,
                "uid": str(p.get("uid", f"p_{idx + 1}")),
                "cid": int(p.get("cid", 12010212)),
                "level": int(p.get("level", 60)),
                "fb": idx + 1,
                "power": int(p.get("power", 50000)),
                "limit": 0,
            }
        )
    return out


def _build_team_fb_info(state: dict[str, Any]) -> dict[str, Any]:
    tfb = state.get("team_fb") or {}
    lv_str = str(tfb.get("fb_lv", "30"))
    if lv_str == "1":
        lv_str = "30"
    cleared = [str(x) for x in (tfb.get("fb_cleared") or [])]
    return {
        "team": int(tfb.get("fb_in_team", 1)),
        "award": int(tfb.get("fb_award_left", 10)),
        "help": int(tfb.get("fb_help_left", 30)),
        "is_self": str(tfb.get("fb_is_self", "1")),
        "is_auto": int(tfb.get("fb_is_auto", 0)),
        "state": cleared,
        "team_id": str(tfb.get("fb_team_id", "tfb_1001")),
        "roles": _build_team_fb_players(state, pass_val=int(lv_str) if lv_str.isdigit() else 30),
        "level": lv_str,
        "team_auto": int(tfb.get("fb_team_auto", 1)),
    }


def _handle_13701_team_fb_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    return [("SEND", 33701, proto_schema.encode_by_id(33701, _build_team_fb_info(state)))]


def _handle_13702_team_fb_level(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_FB_Level", body) if body else {"level": "30"}
    level = str(req.get("level", "30") or "30")
    state = player_state.load_player(sess.uid)
    players = _build_team_fb_players(state)
    roles_kv = [{"key": str(p["player_id"]), "value": f"{p['name']}_{p['power']}_{p['head']}"} for p in players]
    return [("SEND", 33702, proto_schema.encode_by_id(33702, {"roles": roles_kv, "level": level}))]


def _handle_13703_team_fb_action(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_FB_Action", body) if body else {"type": 1}
    op_type = int(req.get("type", 1) or 1)
    team_id = str(req.get("team_id", "tfb_1001") or "tfb_1001")
    level = str(req.get("level", "30") or "30")

    def _mutate(st: dict[str, Any]) -> None:
        tfb = st.setdefault("team_fb", {})
        tfb["fb_team_id"] = team_id
        tfb["fb_lv"] = level
        if op_type == 3:
            tfb["fb_in_team"] = 0
        else:
            tfb["fb_in_team"] = 1

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        (
            "SEND",
            33703,
            proto_schema.encode_by_id(
                33703,
                {"team_id": team_id, "roles": _build_team_fb_players(state), "type": op_type},
            ),
        )
    ]


def _handle_13704_team_fb_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_FB_Fight", body) if body else {"type": 1, "level": "30", "count": 1}
    req_type = int(req.get("type", 1) or 1)
    level = str(req.get("level", "30") or "30")
    raw_count = int(req["count"]) if "count" in req and req.get("count") is not None else 1
    if raw_count < 0:
        state = player_state.load_player(sess.uid)
        _ensure_pve_daily_reset(state)
        return [
            ("SEND", 33704, proto_schema.encode_by_id(33704, {"type": req_type, "level": level})),
            ("SEND", 33701, proto_schema.encode_by_id(33701, _build_team_fb_info(state))),
        ]
    req_count = max(1, min(10, raw_count or 1))
    tf_cfg = config_loader.get_table("teamfightConfig")
    cp = (tf_cfg.get("checkpoint") or {}).get(level) or (tf_cfg.get("checkpoint") or {}).get("30") or {}
    battle_id = int(cp.get("fight_id", FIGHT_TYPE_TEAM_FB * 1_000_000 + 1))
    model_cid = int(cp.get("model", 12010305))
    raw_awards = list(cp.get("first_award") or [[200000009, 500000], [201000007, 300]])
    drop_award_ids = [int(x) for x in (cp.get("drop_award") or []) if str(x).isdigit()]
    for did in drop_award_ids[:2]:
        if all(int(a[0]) != did for a in raw_awards if isinstance(a, list) and a):
            raw_awards.append([did, 1])
    assist_awards = tf_cfg.get("assist_award") or [[200000005, 5]]

    state = _load_player_with_reset(sess.uid)
    lv_num = int(level) if level.isdigit() else 30
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pve_enemy_squad(13700 + lv_num, primary_cid=model_cid, count=5),
        fight_type=FIGHT_TYPE_TEAM_FB,
        battle_id=battle_id,
        rname=f"组队副本-{level}级",
        awards=raw_awards,
        enemy_scale=min(2.2, 0.35 + lv_num * 0.006),
    )

    granted: list[tuple[int, int]] = []
    if int(fight_dict.get("result", 0)) == 1:
        def _mutate(st: dict[str, Any]) -> None:
            _ensure_pve_daily_reset(st)
            tfb = st.setdefault("team_fb", {})
            tfb["fb_lv"] = level
            cleared = list(tfb.get("fb_cleared") or [])
            if level not in cleared:
                cleared.append(level)
            tfb["fb_cleared"] = cleared
            battle_engine.record_battle_video(st, fight_dict)
            award_left = int(tfb.get("fb_award_left", 10))
            if award_left > 0:
                runs = min(req_count, award_left)
                tfb["fb_award_left"] = award_left - runs
                for _ in range(runs):
                    granted.extend(_grant_awards(st, raw_awards))
            else:
                help_left = int(tfb.get("fb_help_left", 30))
                if help_left > 0:
                    tfb["fb_help_left"] = help_left - 1
                    granted.extend(_grant_awards(st, assist_awards))

        state = player_state.mutate_player(sess.uid, _mutate)

    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 33704, proto_schema.encode_by_id(33704, {"type": req_type, "level": level})),
        ("SEND", 33701, proto_schema.encode_by_id(33701, _build_team_fb_info(state))),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _handle_13705_team_fb_lineup(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_FB_Lineup", body) if body else {"team_id": "tfb_1001"}
    team_id = str(req.get("team_id", "") or "tfb_1001")
    state = player_state.load_player(sess.uid)
    lineup = _build_team_fb_lineups(state, team_id=team_id)

    def _mutate(st: dict[str, Any]) -> None:
        tfb = st.setdefault("team_fb", {})
        tfb["fb_team_id"] = team_id
        tfb["lineup"] = lineup
        tfb.setdefault("team_lineups", {})[team_id] = lineup

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 33705, proto_schema.encode_by_id(33705, {"roles": lineup, "success": 1}))]


def _handle_13706_team_fb_chat(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_FB_Chat", body) if body else {"content": "准备好了"}
    state = player_state.load_player(sess.uid)
    role = _dict_ro(state, "role")
    info = {
        "player_id": str(role.get("player_id", "100001")),
        "name": str(role.get("role_name", "本地道君")),
        "vip": int(role.get("vip_level", role.get("vip", 0)) or 0),
        "time": int(time.time()),
        "content": str(req.get("content", "")),
        "type": 1,
        "head": str(role.get("head", "60001312")),
    }
    return [("SEND", 33706, proto_schema.encode_by_id(33706, {"info": info}))]


def _xl_achieve_str(trials: dict[str, Any]) -> str:
    ach = dict(trials.get("xl_achieve") or {"1": 1, "2": 1, "3": 0, "4": 0, "5": 0})
    stages = _parse_xl_pass(str(trials.get("xl_pass", "1#1_2#0_3#0")))
    cleared_pass = sum(1 for s in stages if int(s[1]) >= 2)
    cleared_ach = max((int(k) for k in ("1", "2", "3", "4", "5") if int(ach.get(k, 0)) >= 1), default=0)
    base_prog = max(cleared_pass, cleared_ach)
    parts: list[str] = []
    for k in ("1", "2", "3", "4", "5"):
        st_val = int(ach.get(k, 0))
        need = int(k)
        prog = need if st_val >= 1 else min(max(0, need - 1), base_prog)
        parts.append(f"{k}#{st_val}#{prog}")
    return "_".join(parts)


def _build_xl_trial_payload(state: dict[str, Any]) -> dict[str, Any]:
    tfb = state.get("team_fb") if isinstance(state.get("team_fb"), dict) else {}
    trials = tfb.get("trials") if isinstance(tfb.get("trials"), dict) else {}
    xl_pass = str(trials.get("xl_pass", "1#1_2#0_3#0"))
    combat = player_state._compute_team_combat(state, 1) or 80000
    partners = state.get("partners") or []
    partner_str = "_".join(
        f"{int(p.get('cid', 12010212))}#{int(p.get('level', 60) or 60)}#1"
        for p in partners[:5]
    ) or "12010212#60#1"
    return {
        "pass": xl_pass,
        "partner": str(trials.get("xl_partner_info", partner_str)),
        "power": combat,
        "reset_times": int(trials.get("xl_reset_sec", 86400)),
        "is_jump": int(trials.get("xl_jump", 0)),
        "can_jump": 1,
        "xl": "1",
        "ss": "1",
        "sq": "1",
    }


def _parse_xl_pass(xl_pass: str) -> list[list[int]]:
    out: list[list[int]] = []
    for seg in (xl_pass or "1#1_2#0_3#0").split("_"):
        parts = seg.split("#")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            out.append([int(parts[0]), int(parts[1])])
    return out or [[1, 1], [2, 0], [3, 0]]


def _resolve_xl_trial_stage(stage_num: int) -> tuple[int, list[list[int]], list[list[int]]]:
    """Resolve real boss CID, clear awards, and chest awards for XL trial stage from mafiatrialpassConfig."""
    st = max(1, int(stage_num or 1))
    mp_cfg = config_loader.get_table("mafiatrialpassConfig") or {}
    row = mp_cfg.get(str(100100 + st))
    if not isinstance(row, dict) and mp_cfg:
        keys = sorted((k for k in mp_cfg if str(k).isdigit()), key=lambda x: int(x))
        if keys:
            row = mp_cfg.get(keys[(st - 1) % len(keys)])
    if isinstance(row, dict):
        boss_cid = int(row.get("pass_picture", 0) or 0)
        first_aw = [
            [int(p[0]), max(1, int(p[1]))]
            for p in (row.get("first_award") or [])
            if isinstance(p, (list, tuple)) and len(p) >= 2 and int(p[0]) > 0 and int(p[1]) > 0
        ]
        sweep_aw = [
            [int(p[0]), max(1, int(p[1]))]
            for p in (row.get("sweep_award") or [])
            if isinstance(p, (list, tuple)) and len(p) >= 2 and int(p[0]) > 0 and int(p[1]) > 0
        ]
        clear_aw = first_aw + [[200000003, 40 + st * 20]]
        chest_aw = (sweep_aw or first_aw) + [[201000002, 20 * st], [200000003, 60 + 20 * st]]
        return boss_cid, clear_aw, chest_aw
    return (
        0,
        [[200000002, 25000 * st], [200000009, 12000 * st], [201000002, 20 * st], [200000003, 40 + st * 20]],
        [[200000002, 30000 * st], [200000009, 15000 * st], [201000002, 30 * st], [200000003, 60 + 20 * st]],
    )


def _handle_13707_xl_trial_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_XL_trial_info", body) if body else {"type": 0}
    req_type = int(req.get("type", 0) or 0)
    state = _load_pve_readonly_view(sess.uid)

    if req_type == 3:
        # 切换跳过战斗偏好
        def _mutate_jump(st: dict[str, Any]) -> None:
            _ensure_pve_daily_reset(st)
            tfb = st.get("team_fb")
            if not isinstance(tfb, dict):
                tfb = {}
                st["team_fb"] = tfb
            trials = tfb.get("trials")
            if not isinstance(trials, dict):
                trials = {}
                tfb["trials"] = trials
            trials["xl_jump"] = 0 if int(trials.get("xl_jump", 0) or 0) else 1

        state = player_state.mutate_player(sess.uid, _mutate_jump)
        return [("SEND", 33707, proto_schema.encode_by_id(33707, _build_xl_trial_payload(state)))]

    if req_type == 2:
        # 领取已通关关卡试炼宝箱 (config-driven mafiatrialpassConfig; strictly status==2 only; 0 disk write if none)
        tfb_ro = state.get("team_fb") if isinstance(state.get("team_fb"), dict) else {}
        tr_ro = tfb_ro.get("trials") if isinstance(tfb_ro.get("trials"), dict) else {}
        stages_ro = _parse_xl_pass(str(tr_ro.get("xl_pass", "1#1_2#0_3#0")))
        if not any(pair[1] == 2 for pair in stages_ro):
            return [("SEND", 33707, proto_schema.encode_by_id(33707, _build_xl_trial_payload(state)))]

        granted: list[tuple[int, int]] = []

        def _mutate_claim(st: dict[str, Any]) -> None:
            _ensure_pve_daily_reset(st)
            tfb = st.get("team_fb")
            if not isinstance(tfb, dict):
                tfb = {}
                st["team_fb"] = tfb
            trials = tfb.get("trials")
            if not isinstance(trials, dict):
                trials = {}
                tfb["trials"] = trials
            stages = _parse_xl_pass(str(trials.get("xl_pass", "1#1_2#0_3#0")))
            claimed_any = False
            for idx, pair in enumerate(stages):
                if pair[1] == 2:
                    pair[1] = 3
                    claimed_any = True
                    if idx + 1 < len(stages) and stages[idx + 1][1] == 0:
                        stages[idx + 1][1] = 1
            if claimed_any:
                trials["xl_pass"] = "_".join(f"{s[0]}#{s[1]}" for s in stages)
                cleared_cnt = max(1, sum(1 for s in stages if s[1] >= 2))
                _, _, chest_aw = _resolve_xl_trial_stage(cleared_cnt)
                granted.extend(_grant_awards(st, chest_aw))

        state = player_state.mutate_player(sess.uid, _mutate_claim)
        packets: list[tuple[str, int, bytes]] = [
            ("SEND", 33707, proto_schema.encode_by_id(33707, _build_xl_trial_payload(state))),
        ]
        if granted:
            packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
        return packets

    if req_type == 1:
        # 挑战当前修罗试炼关卡 (config-driven mafiatrialpassConfig + battle video record)
        tfb_pre = state.get("team_fb") if isinstance(state.get("team_fb"), dict) else {}
        trials_pre = tfb_pre.get("trials") if isinstance(tfb_pre.get("trials"), dict) else {}
        stages_pre = _parse_xl_pass(str(trials_pre.get("xl_pass", "1#1_2#0_3#0")))
        cur_stage = next((s[0] for s in stages_pre if s[1] == 1), None)
        if cur_stage is None:
            return [("SEND", 33707, proto_schema.encode_by_id(33707, _build_xl_trial_payload(state)))]
        boss_cid, raw_awards, _ = _resolve_xl_trial_stage(cur_stage)
        fight_dict = battle_engine.solve_generic_battle(
            state,
            enemy_cids=_build_pve_enemy_squad(13770 + cur_stage, primary_cid=boss_cid, count=5),
            fight_type=FIGHT_TYPE_TEAM_FB,
            battle_id=FIGHT_TYPE_TEAM_FB * 1_000_000 + 700 + cur_stage,
            rname=f"修罗试炼-{cur_stage}",
            awards=raw_awards,
            enemy_scale=min(1.8, 0.45 + cur_stage * 0.12),
        )
        granted_f: list[tuple[int, int]] = []
        won_xl = int(fight_dict.get("result", 0)) == 1

        def _mutate_fight(st: dict[str, Any]) -> None:
            _ensure_pve_daily_reset(st)
            battle_engine.record_battle_video(st, fight_dict)
            if not won_xl:
                return
            tfb = st.get("team_fb")
            if not isinstance(tfb, dict):
                tfb = {}
                st["team_fb"] = tfb
            trials = tfb.get("trials")
            if not isinstance(trials, dict):
                trials = {}
                tfb["trials"] = trials
            stages = _parse_xl_pass(str(trials.get("xl_pass", "1#1_2#0_3#0")))
            progressed = False
            for idx, pair in enumerate(stages):
                if pair[0] == cur_stage and pair[1] == 1:
                    pair[1] = 2
                    progressed = True
                    if idx + 1 < len(stages) and stages[idx + 1][1] == 0:
                        stages[idx + 1][1] = 1
                    break
            if not progressed:
                return
            trials["xl_pass"] = "_".join(f"{s[0]}#{s[1]}" for s in stages)
            ach = trials.get("xl_achieve")
            if not isinstance(ach, dict):
                ach = {"1": 1, "2": 1, "3": 0, "4": 0, "5": 0}
                trials["xl_achieve"] = ach
            if str(cur_stage) in ach and int(ach[str(cur_stage)] or 0) == 0:
                ach[str(cur_stage)] = 1
            granted_f.extend(_grant_awards(st, raw_awards))

        state = player_state.mutate_player(sess.uid, _mutate_fight)

        packets_f: list[tuple[str, int, bytes]] = [
            ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
            ("SEND", 33707, proto_schema.encode_by_id(33707, _build_xl_trial_payload(state))),
        ]
        if granted_f:
            packets_f.extend(handlers.push_award_and_sync(state, granted_f, award_type=1))
        else:
            packets_f.extend(_sync_packets(state))
        return packets_f

    return [("SEND", 33707, proto_schema.encode_by_id(33707, _build_xl_trial_payload(state)))]


def _handle_13708_xl_trial_target(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_XL_trial_Target", body) if body else {"type": 1, "id": 1}
    op_type = int(req.get("type", 1) or 1)
    tid = int(req.get("id", 0) or 0)
    granted: list[tuple[int, int]] = []

    if op_type == 2 and str(tid) in ("1", "2", "3", "4", "5"):
        _, clear_aw, _ = _resolve_xl_trial_stage(tid)
        target_aw = list(clear_aw)

        def _mutate(st: dict[str, Any]) -> None:
            tfb_w = st.get("team_fb")
            if not isinstance(tfb_w, dict):
                tfb_w = {}
                st["team_fb"] = tfb_w
            trials = tfb_w.get("trials")
            if not isinstance(trials, dict):
                trials = {}
                tfb_w["trials"] = trials
            ach = trials.get("xl_achieve")
            if not isinstance(ach, dict):
                ach = {"1": 1, "2": 1, "3": 0, "4": 0, "5": 0}
                trials["xl_achieve"] = ach
            if int(ach.get(str(tid), 0)) == 1:
                ach[str(tid)] = 2
                granted.extend(_grant_awards(st, target_aw))

        state = player_state.mutate_player(sess.uid, _mutate)
    else:
        state = player_state.load_player(sess.uid)

    tfb_r = state.get("team_fb") if isinstance(state.get("team_fb"), dict) else {}
    trials = tfb_r.get("trials") if isinstance(tfb_r.get("trials"), dict) else {}
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 33708, proto_schema.encode_by_id(33708, {"infos": _xl_achieve_str(trials)})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


# ---------- 138xx 组队通天塔 ----------

def _build_team_pt_info(state: dict[str, Any], layer: int) -> dict[str, Any]:
    tfb = _dict_ro(state, "team_fb")
    cur_pass = int(tfb.get("pt_pass", 1) or 1)
    return {
        "layer": layer,
        "team": int(tfb.get("pt_in_team", 1)),
        "award": int(tfb.get("pt_award_left", 5)),
        "is_self": 1,
        "is_auto": int(tfb.get("pt_is_auto", 0)),
        "state": 1,
        "roles": _build_team_fb_players(state, pass_val=cur_pass),
        "pass": cur_pass,
        "team_auto": 1,
        "team_id": str(tfb.get("pt_team_id", "tpt_1001")),
        "curr_pass": cur_pass,
    }


def _handle_13801_team_pt_layer(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    tfb = _dict_ro(state, "team_fb")
    return [
        (
            "SEND",
            33801,
            proto_schema.encode_by_id(
                33801,
                {
                    "layer": int(tfb.get("pt_layer", 1) or 1),
                    "award": int(tfb.get("pt_award_left", 5)),
                    "buy": int(tfb.get("pt_buy", 0)),
                },
            ),
        )
    ]


def _handle_13802_team_pt_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_PT_Info", body) if body else {"layer": 1}
    layer = max(1, int(req.get("layer", 1) or 1))
    state = player_state.load_player(sess.uid)
    return [("SEND", 33802, proto_schema.encode_by_id(33802, _build_team_pt_info(state, layer)))]


def _handle_13803_team_pt_pass(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_PT_Pass", body) if body else {"layer": 1, "pass": 1}
    layer = max(1, int(req.get("layer", 1) or 1))
    pass_id = max(1, int(req.get("pass", 1) or 1))
    state = player_state.load_player(sess.uid)
    players = _build_team_fb_players(state, pass_val=pass_id)
    roles_kv = [{"key": str(p["player_id"]), "value": f"{p['name']}_{p['power']}"} for p in players]
    rec_kv = [{"key": str(players[0]["player_id"]), "value": f"{players[0]['name']}_12s"}]
    return [
        (
            "SEND",
            33803,
            proto_schema.encode_by_id(
                33803,
                {"layer": layer, "pass": pass_id, "roles": roles_kv, "record": rec_kv, "video_id": "1", "record_time": 12},
            ),
        )
    ]


def _handle_13804_team_pt_acts(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_PT_Acts", body) if body else {"layer": 1, "type": 1}
    layer = max(1, int(req.get("layer", 1) or 1))
    op_type = int(req.get("type", 1) or 1)
    team_id = str(req.get("team_id", "tpt_1001") or "tpt_1001")

    def _mutate(st: dict[str, Any]) -> None:
        tfb = _dict_rw(st, "team_fb")
        tfb["pt_team_id"] = team_id
        tfb["pt_in_team"] = 0 if op_type == 3 else 1

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        (
            "SEND",
            33804,
            proto_schema.encode_by_id(
                33804,
                {"layer": layer, "type": op_type, "roles": _build_team_fb_players(state), "team_id": team_id},
            ),
        )
    ]


def _handle_13805_team_pt_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_PT_Fight", body) if body else {"layer": 1, "type": 1, "pass": 1}
    layer = max(1, int(req.get("layer", 1) or 1))
    req_type = int(req.get("type", 1) or 1)
    pass_id = max(1, int(req.get("pass", 1) or 1))
    ttp_cfg = config_loader.get_table("teamtowerpassConfig")
    pass_key = f"415{layer:03d}{pass_id:03d}"
    row = ttp_cfg.get(pass_key) or ttp_cfg.get("415001001") or {}
    model_cid = int(row.get("model", 12011205))
    raw_awards = list(row.get("first_award") or [[200000002, 10000 * layer], [200000003, 100]])
    for dcid in (row.get("drop_show") or [])[:2]:
        if str(dcid).isdigit() and all(int(a[0]) != int(dcid) for a in raw_awards if isinstance(a, list) and a):
            raw_awards.append([int(dcid), 10 if int(dcid) == 201000002 else 1])
    battle_id = int(pass_key) if pass_key.isdigit() else (FIGHT_TYPE_TEAM_TOWER * 1_000_000 + 1)

    state = _load_player_with_reset(sess.uid)
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pve_enemy_squad(13800 + layer * 20 + pass_id, primary_cid=model_cid, count=5),
        fight_type=FIGHT_TYPE_TEAM_TOWER,
        battle_id=battle_id,
        rname=f"组队通天塔第{layer}层-{pass_id}",
        awards=raw_awards,
        enemy_scale=min(2.2, 0.45 + layer * 0.08 + pass_id * 0.03),
    )

    granted: list[tuple[int, int]] = []
    if int(fight_dict.get("result", 0)) == 1:
        def _mutate(st: dict[str, Any]) -> None:
            _ensure_pve_daily_reset(st)
            tfb = _dict_rw(st, "team_fb")
            cur_layer = int(tfb.get("pt_layer", 1) or 1)
            if pass_id >= 10:
                tfb["pt_layer"] = max(cur_layer, layer + 1)
                tfb["pt_pass"] = 1
            else:
                tfb["pt_layer"] = max(cur_layer, layer)
                tfb["pt_pass"] = max(int(tfb.get("pt_pass", 1) or 1), pass_id + 1)
            award_left = int(tfb.get("pt_award_left", 5))
            battle_engine.record_battle_video(st, fight_dict)
            if award_left > 0:
                tfb["pt_award_left"] = award_left - 1
                granted.extend(_grant_awards(st, raw_awards))

        state = player_state.mutate_player(sess.uid, _mutate)

    tfb = _dict_ro(state, "team_fb")
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 33805, proto_schema.encode_by_id(33805, {"type": req_type, "layer": layer, "pass": pass_id})),
        ("SEND", 33801, proto_schema.encode_by_id(33801, {"layer": int(tfb.get("pt_layer", 1)), "award": int(tfb.get("pt_award_left", 5)), "buy": int(tfb.get("pt_buy", 0))})),
        ("SEND", 33802, proto_schema.encode_by_id(33802, _build_team_pt_info(state, layer))),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _handle_13806_team_pt_lineup(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_PT_Lineup", body) if body else {"layer": 1, "team_id": "tpt_1001"}
    layer = max(1, int(req.get("layer", 1) or 1))
    state = player_state.load_player(sess.uid)
    return [("SEND", 33806, proto_schema.encode_by_id(33806, {"roles": _build_team_fb_lineups(state), "layer": layer}))]


def _handle_13807_team_pt_chat(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_PT_Chat", body) if body else {"content": "开战", "layer": 1}
    layer = max(1, int(req.get("layer", 1) or 1))
    state = player_state.load_player(sess.uid)
    role = _dict_ro(state, "role")
    info = {
        "player_id": str(role.get("player_id", "100001")),
        "name": str(role.get("role_name", "本地道君")),
        "time": int(time.time()),
        "content": str(req.get("content", "")),
        "type": 1,
    }
    return [("SEND", 33807, proto_schema.encode_by_id(33807, {"info": info, "layer": layer}))]


def _handle_13808_team_pt_buy(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        tfb = _dict_rw(st, "team_fb")
        cur_buy = int(tfb.get("pt_buy", 0) or 0)
        if cur_buy >= 5:
            return
        if not player_state.modify_currency(st, 200000003, -100):
            return
        tfb["pt_buy"] = cur_buy + 1
        tfb["pt_award_left"] = int(tfb.get("pt_award_left", 5) or 5) + 1

    state = player_state.mutate_player(sess.uid, _mutate)
    tfb = _dict_ro(state, "team_fb")
    return [
        ("SEND", 33801, proto_schema.encode_by_id(33801, {"layer": int(tfb.get("pt_layer", 1)), "award": int(tfb.get("pt_award_left", 5)), "buy": int(tfb.get("pt_buy", 0))})),
        *_sync_packets(state),
    ]


# ---------- 140xx 训练场 ----------

def _build_train_infos(state: dict[str, Any]) -> list[dict[str, Any]]:
    tr = ((state.get("team_fb") or {}).get("trials") or {}).get("train") or {"1": 0, "2": 0}
    return [{"key": str(k), "value": int(v)} for k, v in sorted(tr.items())]


def _handle_14001_train_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 34001, proto_schema.encode_by_id(34001, {"infos": _build_train_infos(state)}))]


def _handle_14002_train_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Train_Challenge", body) if body else {"type": 1, "pass": 1}
    tr_type = int(req.get("type", 0) or 0)
    tr_pass = int(req.get("pass", 0) or 0)
    state = player_state.load_player(sess.uid)
    tr_pre = ((state.get("team_fb") or {}).get("trials") or {}).get("train") or {"1": 0, "2": 0}
    cur_passed = int(tr_pre.get(str(tr_type), 0) or 0)
    if tr_type not in (1, 2) or tr_pass < 1 or tr_pass > 20 or tr_pass > cur_passed + 1:
        return [("SEND", 34001, proto_schema.encode_by_id(34001, {"infos": _build_train_infos(state)}))]
    is_first = tr_pass > cur_passed
    tr_enemy_cids, tr_stage_awards = _resolve_noobtrial_stage(tr_type, tr_pass)
    raw_awards = tr_stage_awards if is_first else []
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=tr_enemy_cids,
        fight_type=FIGHT_TYPE_TRAIN,
        battle_id=FIGHT_TYPE_TRAIN * 1_000_000 + tr_type * 100 + tr_pass,
        rname=f"训练场试炼{tr_type}-{tr_pass}",
        awards=raw_awards,
        enemy_scale=min(2.0, 0.45 + tr_pass * 0.08),
    )

    granted: list[tuple[int, int]] = []
    if int(fight_dict.get("result", 0)) == 1:
        def _mutate(st: dict[str, Any]) -> None:
            tr = st.setdefault("team_fb", {}).setdefault("trials", {}).setdefault("train", {"1": 0, "2": 0})
            prev_p = int(tr.get(str(tr_type), 0) or 0)
            battle_engine.record_battle_video(st, fight_dict)
            if tr_pass > prev_p:
                tr[str(tr_type)] = tr_pass
                granted.extend(_grant_awards(st, raw_awards))

        state = player_state.mutate_player(sess.uid, _mutate)

    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 34001, proto_schema.encode_by_id(34001, {"infos": _build_train_infos(state)})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


# ---------- 143xx 阵营试炼 ----------

def _camp_trail_pass_array(state: dict[str, Any]) -> list[int]:
    """Client CampTrialWindow expects pass[0] = main tower floor, pass[1..5] = camps 1..5."""
    ct = ((state.get("team_fb") or {}).get("trials") or {}).get("camp_trail") or {}
    tower_floor = max(1, int((state.get("tower") or {}).get("max_floor", 1) or 1))
    return [tower_floor] + [int(ct.get(str(c), 0) or 0) for c in range(1, 6)]


def _camp_trail_layer_code(camp_type: int, rel_passed: int) -> int:
    return (camp_type * 10000 + rel_passed) if rel_passed > 0 else 0


def _camp_trail_award_infos(state: dict[str, Any], camp_type: int) -> list[dict[str, Any]]:
    ct = ((state.get("team_fb") or {}).get("trials") or {}).get("camp_trail") or {}
    passed = int(ct.get(str(camp_type), 0) or 0)
    claimed = ct.get(f"claimed_{camp_type}") or {}
    currency_cfg = config_loader.get_table("campTrialCurrencyConfig")
    award_map = currency_cfg.get(f"award_{camp_type}") or {}
    sorted_keys = sorted((str(k) for k in award_map.keys() if str(k).isdigit()), key=lambda x: int(x))
    picked_keys = sorted_keys[:20] if sorted_keys else ["5", "10", "15", "20"]
    return [
        {
            "key": k,
            "value": 2 if str(k) in claimed else (1 if passed >= int(k) else 0),
        }
        for k in picked_keys
    ]


def _handle_14301_camp_trail_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    return [("SEND", 34301, proto_schema.encode_by_id(34301, {"open": [1, 2, 3, 4, 5], "pass": _camp_trail_pass_array(state)}))]


def _camp_trail_camp_status(state: dict[str, Any], camp_type: int) -> tuple[int, int, int, int]:
    """Return (used_count, limit_count, sweep_rem, is_buy) matching GoTowerWindow.updataView2."""
    ct = ((state.get("team_fb") or {}).get("trials") or {}).get("camp_trail") or {}
    role = state.get("role") or {}
    cfg = config_loader.get_table("campTrialCurrencyConfig") or {}
    is_priv = int(role.get("month_card", 0) or 0) > 0 or int(role.get("super_month_card", 0) or 0) > 0
    is_buy = 1 if (is_priv or int(ct.get(f"buy_{camp_type}", 0) or 0) > 0) else 0
    base_time = int(cfg.get("time", 10) or 10)
    gift_time = int(cfg.get("gift_time", 2) or 2)
    limit_count = base_time + (gift_time if is_buy else 0)
    used_count = max(0, int(ct.get(f"used_{camp_type}", 0) or 0))
    base_sweep = int(cfg.get("sweep_vip", 3) if is_buy else (cfg.get("sweep", 2) or 2))
    sweep_rem = max(0, int(ct.get(f"sweep_{camp_type}", base_sweep)))
    return used_count, limit_count, sweep_rem, is_buy


def _camp_trail_camp_pkt(state: dict[str, Any], camp_type: int) -> tuple[str, int, bytes]:
    ct = ((state.get("team_fb") or {}).get("trials") or {}).get("camp_trail") or {}
    rel_passed = int(ct.get(str(camp_type), 0) or 0)
    used_count, _limit, sweep_rem, is_buy = _camp_trail_camp_status(state, camp_type)
    return (
        "SEND",
        34302,
        proto_schema.encode_by_id(
            34302,
            {
                "type": camp_type,
                "layer": _camp_trail_layer_code(camp_type, rel_passed),
                "count": used_count,
                "is_buy": is_buy,
                "sweep_num": sweep_rem,
            },
        ),
    )


def _handle_14302_camp_trail_camp(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Camp_Trail_Camp", body) if body else {"type": 1}
    camp_type = max(1, min(5, int(req.get("type", 1) or 1)))

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        ct = st.setdefault("team_fb", {}).setdefault("trials", {}).setdefault("camp_trail", {})
        ct["active_camp"] = camp_type

    state = player_state.mutate_player(sess.uid, _mutate)
    return [_camp_trail_camp_pkt(state, camp_type)]


def _handle_14303_camp_trail_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Camp_Trail_Award", body) if body else {"type": 1}
    camp_type = max(1, min(5, int(req.get("type", 1) or 1)))
    state = player_state.load_player(sess.uid)
    return [("SEND", 34303, proto_schema.encode_by_id(34303, {"type": camp_type, "infos": _camp_trail_award_infos(state, camp_type)}))]


def _handle_14304_camp_trail_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Camp_Trail_Get", body) if body else {"key": 5, "type": 1}
    key_id = int(req.get("key", 0) or 0)
    camp_type = max(1, min(5, int(req.get("type", 1) or 1)))
    currency_cfg = config_loader.get_table("campTrialCurrencyConfig") or {}
    award_map = currency_cfg.get(f"award_{camp_type}") or {}
    key_str = str(key_id)
    raw_awards = award_map.get(key_str)
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        if not raw_awards or key_id <= 0:
            return
        ct = st.setdefault("team_fb", {}).setdefault("trials", {}).setdefault("camp_trail", {})
        passed = int(ct.get(str(camp_type), 0) or 0)
        if passed < key_id:
            return
        claimed = ct.setdefault(f"claimed_{camp_type}", {})
        if key_str not in claimed:
            claimed[key_str] = 1
            granted.extend(_grant_awards(st, raw_awards))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 34304, proto_schema.encode_by_id(34304, {"key": key_id, "type": camp_type})),
        ("SEND", 34303, proto_schema.encode_by_id(34303, {"type": camp_type, "infos": _camp_trail_award_infos(state, camp_type)})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_14305_camp_trail_layer(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Camp_Trail_Layer", body) if body else {"layer": 1}
    raw_layer = max(1, int(req.get("layer", 1) or 1))
    camp_type = max(1, min(5, raw_layer // 10000)) if raw_layer >= 10000 else 1
    rel_layer = max(1, raw_layer % 10000) if raw_layer >= 10000 else raw_layer
    robots = config_loader.get_table("robotConfig")
    infos: list[dict[str, Any]] = []
    rob_items = [(k, v) for k, v in robots.items() if str(k).isdigit() and isinstance(v, dict)][:3]
    for idx, (rk, rv) in enumerate(rob_items):
        infos.append(
            {
                "playid": f"rob{rk}",
                "headicon": _robot_head_id(rv),
                "name": str(rv.get("name", f"试炼强者{idx + 1}")),
                "towerlevel": rel_layer,
                "towertimer": f"{15 + idx * 3}s",
                "rank": idx + 1,
                "fighting": max(int(rv.get("capability", 80000)), 60000 + rel_layer * 3500 - idx * 2000),
                "force": camp_type,
            }
        )
    return [("SEND", 34305, proto_schema.encode_by_id(34305, {"layer": raw_layer, "infos": infos}))]


def _handle_14306_camp_trail_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Camp_Trail_Challenge", body) if body else {"layer": 10001, "is_sweep": 0}
    raw_layer = max(1, int(req.get("layer", 1) or 1))
    is_sweep = int(req.get("is_sweep", 0) or 0)
    state = _load_player_with_reset(sess.uid)
    ct_pre = ((state.get("team_fb") or {}).get("trials") or {}).get("camp_trail") or {}
    if raw_layer >= 10000:
        camp_type = max(1, min(5, raw_layer // 10000))
        rel_layer = max(1, raw_layer % 10000)
    else:
        camp_type = max(1, min(5, int(ct_pre.get("active_camp", 1) or 1)))
        rel_layer = raw_layer
    used_count, limit_count, rem_sweep, _is_buy = _camp_trail_camp_status(state, camp_type)
    rel_passed_pre = int(ct_pre.get(str(camp_type), 0) or 0)
    if (is_sweep and (rem_sweep <= 0 or rel_passed_pre <= 0)) or (not is_sweep and used_count >= limit_count):
        return [
            ("SEND", 34301, proto_schema.encode_by_id(34301, {"open": [1, 2, 3, 4, 5], "pass": _camp_trail_pass_array(state)})),
            _camp_trail_camp_pkt(state, camp_type),
            *_sync_packets(state),
        ]
    if is_sweep:
        rel_layer = min(rel_layer, rel_passed_pre)
    cfg_key = str(camp_type * 10000 + rel_layer)
    explore_cfg = config_loader.get_table("campTrialExploreConfig")
    row = explore_cfg.get(cfg_key) or explore_cfg.get("10001") or {}
    model_cid = int(row.get("model", 12050105))
    recommend = int(row.get("recommend", 67000))
    raw_awards = (row.get("sweep") if is_sweep else row.get("award")) or [[200000002, 5000], [201000008, 3]]
    fight_type = FIGHT_TYPE_CAMP_TRAIL_BASE + camp_type

    fight_dict: dict[str, Any] | None = None
    if not is_sweep:
        fight_dict = battle_engine.solve_generic_battle(
            state,
            enemy_cids=_build_pve_enemy_squad(14300 + camp_type * 1000 + rel_layer, primary_cid=model_cid, count=5, preferred_camp=camp_type),
            fight_type=fight_type,
            battle_id=fight_type * 1_000_000 + rel_layer,
            rname=f"阵营试炼-{camp_type}-{rel_layer}层",
            awards=raw_awards,
            enemy_target_power=recommend,
        )
        # FightControl/FightWinView GOTO checks extAwards[batch][0].indexOf(campType) to jump back to Camp Trial tab.
        fight_dict["ext"] = [{"key": "1", "value": str(camp_type)}]

    granted: list[tuple[int, int]] = []
    if is_sweep or (fight_dict and int(fight_dict.get("result", 0)) == 1):
        def _mutate(st: dict[str, Any]) -> None:
            ct = st.setdefault("team_fb", {}).setdefault("trials", {}).setdefault("camp_trail", {})
            ct["active_camp"] = camp_type
            if not is_sweep:
                ct[str(camp_type)] = max(int(ct.get(str(camp_type), 0) or 0), rel_layer)
                ct[f"used_{camp_type}"] = int(ct.get(f"used_{camp_type}", 0) or 0) + 1
                if fight_dict is not None:
                    battle_engine.record_battle_video(st, fight_dict)
            else:
                ct[f"sweep_{camp_type}"] = max(0, rem_sweep - 1)
            granted.extend(_grant_awards(st, raw_awards))

        state = player_state.mutate_player(sess.uid, _mutate)

    packets: list[tuple[str, int, bytes]] = []
    if fight_dict is not None:
        packets.append(("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)))
    packets.append(("SEND", 34301, proto_schema.encode_by_id(34301, {"open": [1, 2, 3, 4, 5], "pass": _camp_trail_pass_array(state)})))
    packets.append(_camp_trail_camp_pkt(state, camp_type))
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


# ---------- 152xx 修炼营 / 共鸣法阵 ----------

def _default_xliancam_downs(state: dict[str, Any]) -> list[dict[str, Any]]:
    tr_cfg = config_loader.get_table("trainroomConfig") or {}
    lv_unlock = tr_cfg.get("lv_unlock") or [85, 95]
    vip_unlock = tr_cfg.get("vip_unlock") or [4, 5]
    role = state.get("role") or {}
    role_lv = int(role.get("level", 1) or 1)
    vip_lv = int(role.get("vip_level", role.get("vip", 0)) or 0)
    slots: list[dict[str, Any]] = [
        {"type_num": 0, "tous": "", "time_num": 0, "datas": "0_0"},
        {"type_num": 0, "tous": "", "time_num": 0, "datas": "0_0"},
    ]
    next_data: str | None = None
    for idx, req_lv in enumerate(lv_unlock):
        if role_lv >= int(req_lv):
            slots.append({"type_num": 0, "tous": "", "time_num": 0, "datas": f"0_{idx}"})
        elif next_data is None:
            next_data = f"0_{idx}"
            break
    if next_data is None:
        for idx, req_vip in enumerate(vip_unlock):
            if vip_lv >= int(req_vip):
                slots.append({"type_num": 0, "tous": "", "time_num": 0, "datas": f"1_{idx}"})
            else:
                next_data = f"1_{idx}"
                break
    if next_data is not None:
        slots.append({"type_num": 3, "tous": "", "time_num": 0, "datas": next_data})
    return slots


def _build_xliancam_payload(state: dict[str, Any]) -> dict[str, Any]:
    tfb = _dict_ro(state, "team_fb")
    trials = _dict_ro(tfb, "trials")
    xc = _dict_ro(trials, "xliancam")
    raw_partners = state.get("partners") if isinstance(state.get("partners"), list) else []
    partners = sorted(
        [p for p in raw_partners if isinstance(p, dict)],
        key=lambda p: (-int(p.get("level", 1) or 1), -int(p.get("power", 0) or 0)),
    )
    top_partners = partners[:5]
    tops_list = [
        f"{str(p.get('uid', '1001')).replace('_', '')}_{int(p.get('level', 1) or 1)}"
        for p in top_partners
    ]
    min_lv = min((int(p.get("level", 1) or 1) for p in top_partners), default=1)
    by_clean_uid = {str(p.get("uid", "")).replace("_", ""): p for p in partners}
    raw_downs = list(xc.get("downs")) if isinstance(xc.get("downs"), list) else []
    if not raw_downs:
        raw_downs = _default_xliancam_downs(state)
    downs_out: list[dict[str, Any]] = []
    unlocked_cnt = 0
    now_ts = int(time.time())
    for slot in raw_downs:
        if not isinstance(slot, dict):
            continue
        tn = int(slot.get("type_num", 0) or 0)
        t_num_rem = int(slot.get("time_num", 0) or 0)
        tous_val = str(slot.get("tous", "") or "")
        if tn == 1 and "cooldown_end_ts" in slot:
            end_ts = int(slot.get("cooldown_end_ts", 0) or 0)
            t_num_rem = max(0, end_ts - now_ts)
            if t_num_rem <= 0:
                tn = 0
                tous_val = ""
        if tn in (0, 1, 2):
            unlocked_cnt += 1
        if tn == 2 and tous_val:
            clean_uid = tous_val.split("_", 1)[0].replace("_", "")
            p = by_clean_uid.get(clean_uid)
            lv = max(min_lv, int((p or {}).get("level", min_lv) or min_lv))
            tous_val = f"{clean_uid}_{lv}"
        downs_out.append(
            {
                "type_num": tn,
                "tous": tous_val,
                "time_num": max(0, t_num_rem),
                "datas": str(slot.get("datas", "0_0") or "0_0"),
            }
        )
    return {
        "has_num": unlocked_cnt,
        "tops_list": tops_list,
        "downs_list": downs_out,
    }


def _handle_15201_xliancam_data(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    return [("SEND", 35201, proto_schema.encode_by_id(35201, _build_xliancam_payload(state)))]


def _handle_15202_xliancam_doing(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_XLianCam_Doing", body) if body else {"type_num": 1, "tou_id": "p_1001", "index_num": 0}
    t_num = int(req.get("type_num", 1) or 1)
    tou_id = str(req.get("tou_id", "") or "")
    raw_idx = req.get("index_num")
    idx_num = max(0, int(0 if raw_idx is None else raw_idx))
    tr_cfg = config_loader.get_table("trainroomConfig") or {}
    cooltime = int(tr_cfg.get("cooltime", 86400) or 86400)
    suc_holder = [0]

    def _mutate(st: dict[str, Any]) -> None:
        tfb = _dict_rw(st, "team_fb")
        trials = _dict_rw(tfb, "trials")
        xc = _dict_rw(trials, "xliancam")
        raw_downs = xc.get("downs")
        downs = [d for d in raw_downs if isinstance(d, dict)] if isinstance(raw_downs, list) and raw_downs else _build_xliancam_payload(st)["downs_list"]
        if not downs or idx_num >= len(downs):
            return
        slot_idx = max(0, idx_num)
        slot = downs[slot_idx]
        cur_tn = int(slot.get("type_num", 0) or 0)
        now_ts = int(time.time())
        if cur_tn == 1 and "cooldown_end_ts" in slot and int(slot.get("cooldown_end_ts", 0) or 0) <= now_ts:
            cur_tn = 0
        if t_num == 1 and tou_id:
            if cur_tn != 0:
                return
            clean_tou = tou_id.replace("_", "")
            if any(
                i != slot_idx
                and int(d.get("type_num", 0) or 0) == 2
                and str(d.get("tous", "")).split("_", 1)[0] == clean_tou
                for i, d in enumerate(downs)
            ):
                return
            p = next(
                (
                    pt
                    for pt in st.get("partners", [])
                    if str(pt.get("uid")) == tou_id or str(pt.get("uid")).replace("_", "") == clean_tou
                ),
                None,
            )
            partners = sorted(
                list(st.get("partners") or []),
                key=lambda pt: (-int(pt.get("level", 1) or 1), -int(pt.get("power", 0) or 0)),
            )
            min_top_lv = min((int(pt.get("level", 1) or 1) for pt in partners[:5]), default=1)
            res_lv = max(min_top_lv, int((p or {}).get("level", min_top_lv) or min_top_lv))
            downs[slot_idx] = {
                "type_num": 2,
                "tous": f"{clean_tou}_{res_lv}",
                "time_num": 0,
                "datas": str(slot.get("datas", "0_0")),
            }
            xc["last_tou"] = tou_id
            xc["last_idx"] = slot_idx
            suc_holder[0] = 1
        elif t_num == 2:
            if cur_tn != 2:
                return
            # 卸下共鸣槽位异兽并进入冷却（非战斗）
            downs[slot_idx] = {
                "type_num": 1,
                "tous": "",
                "time_num": cooltime,
                "cooldown_end_ts": now_ts + cooltime,
                "datas": str(slot.get("datas", "0_0")),
            }
            xc["last_idx"] = slot_idx
            suc_holder[0] = 1
        xc["downs"] = downs
        player_state.recompute_all_powers(st, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 35202, proto_schema.encode_by_id(35202, {"suc": suc_holder[0]})),
        ("SEND", 35201, proto_schema.encode_by_id(35201, _build_xliancam_payload(state))),
    ]


def _handle_15203_xliancam_ge_doing(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_XLianCamGe_Doing", body) if body else {"type_num": 1, "index_num": 2}
    t_num = int(req.get("type_num", 1) or 1)
    raw_idx = req.get("index_num")
    idx_num = max(0, int(0 if raw_idx is None else raw_idx))
    tr_cfg = config_loader.get_table("trainroomConfig") or {}
    reset_cost = (tr_cfg.get("resetcost") or [[200000003, 100]])[0]
    lv_costs = tr_cfg.get("lv_cost") or [[200000003, 0]]
    vip_costs = tr_cfg.get("vip_cost") or [[200000003, 500]]
    suc_holder = [0]

    def _mutate(st: dict[str, Any]) -> None:
        tfb = _dict_rw(st, "team_fb")
        trials = _dict_rw(tfb, "trials")
        xc = _dict_rw(trials, "xliancam")
        xc["ge_idx"] = idx_num
        raw_downs = xc.get("downs")
        downs = [d for d in raw_downs if isinstance(d, dict)] if isinstance(raw_downs, list) and raw_downs else _build_xliancam_payload(st)["downs_list"]
        if not downs or idx_num >= len(downs):
            return
        slot_idx = max(0, idx_num)
        slot = downs[slot_idx]
        cur_tn = int(slot.get("type_num", 0) or 0)
        if t_num == 2:
            # 清除槽位冷却（仅冷却中槽位可清除并扣费）
            if cur_tn != 1:
                return
            if not player_state.modify_currency(st, int(reset_cost[0]), -int(reset_cost[1])):
                return
            downs[slot_idx] = {"type_num": 0, "tous": "", "time_num": 0, "datas": str(slot.get("datas", "0_0"))}
            suc_holder[0] = 1
        else:
            # 解锁新槽位（仅可解锁槽位 type_num == 3 可操作）
            if cur_tn != 3:
                return
            parts = str(slot.get("datas", "0_0")).split("_")
            kind = parts[0] if parts else "0"
            c_idx = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
            cost_table = lv_costs if kind == "0" else vip_costs
            cost_pair = cost_table[min(c_idx, len(cost_table) - 1)]
            if int(cost_pair[1]) > 0 and not player_state.modify_currency(st, int(cost_pair[0]), -int(cost_pair[1])):
                return
            downs[slot_idx] = {"type_num": 0, "tous": "", "time_num": 0, "datas": str(slot.get("datas", "0_0"))}
            next_idx = c_idx + 1
            next_kind = kind
            if kind == "0" and next_idx >= len(lv_costs):
                next_kind, next_idx = "1", 0
            if next_kind == "0" or next_idx < len(vip_costs):
                downs.append({"type_num": 3, "tous": "", "time_num": 0, "datas": f"{next_kind}_{next_idx}"})
            xc["has_num"] = sum(1 for d in downs if int(d.get("type_num", 0)) in (0, 1, 2))
            suc_holder[0] = 1
        xc["downs"] = downs

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 35203, proto_schema.encode_by_id(35203, {"suc": suc_holder[0]})),
        ("SEND", 35201, proto_schema.encode_by_id(35201, _build_xliancam_payload(state))),
        *_sync_packets(state),
    ]


# ---------- 161xx 神威挑战 ----------

def _shenwei_sorted_ids() -> list[int]:
    sw_cfg = config_loader.get_table("shenweitiaozhanConfig") or {}
    ids = sorted(int(k) for k in sw_cfg.keys() if str(k).isdigit())
    return ids if ids else [10001]


def _handle_16101_shenwei_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    idx = int(((state.get("team_fb") or {}).get("trials") or {}).get("shenwei_idx", -1))
    return [("SEND", 36101, proto_schema.encode_by_id(36101, {"towIndex": idx}))]


def _handle_16102_shenwei_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_FSChallenge", body) if body else {"towIndex": 10001}
    raw_idx = int(req.get("towIndex", 0) or 0)
    sw_ids = _shenwei_sorted_ids()
    sw_cfg = config_loader.get_table("shenweitiaozhanConfig") or {}
    state = player_state.load_player(sess.uid)
    cur_idx = int(((state.get("team_fb") or {}).get("trials") or {}).get("shenwei_idx", -1))
    if raw_idx not in sw_ids:
        return [
            ("SEND", 36102, proto_schema.encode_by_id(36102, {"towIndex": cur_idx})),
            ("SEND", 36101, proto_schema.encode_by_id(36101, {"towIndex": cur_idx})),
        ]
    next_allowed = sw_ids[0] if cur_idx < sw_ids[0] else (
        sw_ids[min(len(sw_ids) - 1, sw_ids.index(cur_idx) + 1)] if cur_idx in sw_ids else sw_ids[-1]
    )
    if raw_idx > next_allowed:
        return [
            ("SEND", 36102, proto_schema.encode_by_id(36102, {"towIndex": cur_idx})),
            ("SEND", 36101, proto_schema.encode_by_id(36101, {"towIndex": cur_idx})),
        ]
    tow_idx = raw_idx
    row = sw_cfg.get(str(tow_idx)) or {}
    is_first = tow_idx > cur_idx
    rel_step = max(1, tow_idx - 10000)
    tw_ref = (config_loader.get_table("climbtowerConfig") or {}).get(str(10000 + min(800, rel_step))) or {}
    sw_awards = row.get("award") or tw_ref.get("award") or [[201000002, 10 + rel_step * 2], [200000009, 3000 + rel_step * 500], [200000002, 15000 + rel_step * 2500], [200000003, 50]]
    raw_awards = sw_awards if is_first else []
    fight_id = int(row.get("fight", 0) or (FIGHT_TYPE_TOWER * 1_000_000 + 6100 + rel_step))
    sw_lead = int(row.get("model") or tw_ref.get("model") or 0)
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pve_enemy_squad(16100 + rel_step, primary_cid=sw_lead, count=5),
        fight_type=FIGHT_TYPE_TOWER,
        battle_id=fight_id,
        rname=f"神威挑战{tow_idx}",
        awards=raw_awards,
        enemy_scale=min(2.2, 0.45 + rel_step * 0.06),
    )

    granted: list[tuple[int, int]] = []
    if int(fight_dict.get("result", 0)) == 1:
        def _mutate(st: dict[str, Any]) -> None:
            trials = st.setdefault("team_fb", {}).setdefault("trials", {})
            cur = int(trials.get("shenwei_idx", -1))
            battle_engine.record_battle_video(st, fight_dict)
            if tow_idx > cur:
                trials["shenwei_idx"] = tow_idx
                granted.extend(_grant_awards(st, raw_awards))

        state = player_state.mutate_player(sess.uid, _mutate)

    new_idx = int(((state.get("team_fb") or {}).get("trials") or {}).get("shenwei_idx", -1))
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 36102, proto_schema.encode_by_id(36102, {"towIndex": tow_idx})),
        ("SEND", 36101, proto_schema.encode_by_id(36101, {"towIndex": new_idx})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


# ---------- Wave 6B: Team PT Test (13813), Mist OneKey (16614~16615), JingWu (139xx), BossAttack (141xx), BlackHand (142xx), ShangGu (183xx) ----------

FIGHT_TYPE_JINGWU = 417
FIGHT_TYPE_BOSS_ATTACK = 418
FIGHT_TYPE_BLACK_HAND = 419
FIGHT_TYPE_SHANGGU = 451
FIGHT_TYPE_ACT_SHANGGU = 519


def _robot_entries(limit: int = 5) -> list[tuple[str, dict[str, Any]]]:
    robots = config_loader.get_table("robotConfig")
    items = [(str(k), v) for k, v in robots.items() if str(k).isdigit() and isinstance(v, dict)]
    items.sort(key=lambda kv: int(kv[0]))
    return items[:limit]


def _handle_13813_team_pt_test(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Team_PT_Test", body) if body else {"type": 1}
    op_type = int(req.get("type", 1) or 1)
    player_state.mutate_player(sess.uid, lambda st: _dict_rw(st, "team_fb").__setitem__("pt_test", op_type))
    state = player_state.load_player(sess.uid)
    tfb = _dict_ro(state, "team_fb")
    return [
        (
            "SEND",
            33801,
            proto_schema.encode_by_id(
                33801,
                {
                    "layer": int(tfb.get("pt_layer", 1) or 1),
                    "award": int(tfb.get("pt_award_left", 5)),
                    "buy": int(tfb.get("pt_buy", 0)),
                },
            ),
        )
    ]


def _resolve_mist_map_awards(cur_map: int, count: int = 1, *, is_sweep: bool = False) -> list[list[int]]:
    """Derive tiered mist exploration/sweep rewards from campTrialExploreConfig / climbtowerConfig."""
    m = max(1, int(cur_map or 1))
    n = max(1, int(count or 1))
    ct_cfg = config_loader.get_table("campTrialExploreConfig") or {}
    row = ct_cfg.get(str(10000 + min(500, m)))
    if not isinstance(row, dict):
        tw_cfg = config_loader.get_table("climbtowerConfig") or {}
        row = tw_cfg.get(str(10000 + min(800, m)))
    out: list[list[int]] = []
    if isinstance(row, dict):
        src_key = "sweep" if is_sweep else "award"
        for pair in (row.get(src_key) or row.get("sweep") or row.get("award") or []):
            if isinstance(pair, (list, tuple)) and len(pair) >= 2 and int(pair[0]) > 0 and int(pair[1]) > 0:
                out.append([int(pair[0]), max(1, int(pair[1]) * n)])
    if not out:
        out = [[200000002, (8000 if is_sweep else 5000) * n], [200000009, 2000 * n]]
    out.append([200000003, (30 if is_sweep else 10) * n])
    return out


def _safe_mist_int(val: Any, default: int = 0) -> int:
    """Parse an integer safely from dirty save/request fields (handles None, non-ASCII '²', non-numeric, NaN/inf)."""
    if val is None or isinstance(val, bool):
        return int(val) if isinstance(val, bool) else default
    if isinstance(val, int):
        return val
    try:
        if isinstance(val, float):
            if val != val or val in (float("inf"), float("-inf")):
                return default
            return int(val)
        return int(str(val).strip())
    except (TypeError, ValueError, OverflowError):
        return default


def _normalize_mist_state(st: dict[str, Any]) -> dict[str, Any]:
    """Ensure ``st['mist']`` and all subfields are well-typed even on corrupted/legacy saves."""
    raw_mist = st.get("mist")
    if not isinstance(raw_mist, dict):
        mist: dict[str, Any] = {"pos": [0, 0], "fog_cleared": [], "events": [], "area": 1, "power": 100}
        st["mist"] = mist
    else:
        mist = raw_mist

    if mist.get("power") is None:
        mist["power"] = 100
    else:
        mist["power"] = max(0, _safe_mist_int(mist.get("power"), 100))

    raw_fog = mist.get("fog_cleared")
    if isinstance(raw_fog, list):
        mist["fog_cleared"] = [str(x) for x in raw_fog if x is not None]
    else:
        mist["fog_cleared"] = []

    if not isinstance(mist.get("fog_map"), dict):
        mist["fog_map"] = {}

    raw_evs = mist.get("events")
    clean_evs: list[int] = []
    if isinstance(raw_evs, list):
        for x in raw_evs:
            if isinstance(x, bool) or x is None:
                continue
            parsed = _safe_mist_int(x, -999999)
            if parsed != -999999:
                clean_evs.append(parsed)
    mist["events"] = clean_evs

    mist["search_count"] = max(0, _safe_mist_int(mist.get("search_count"), 0))
    mist["swept_count"] = max(0, _safe_mist_int(mist.get("swept_count"), 0))
    mist["hunt_times"] = max(0, _safe_mist_int(mist.get("hunt_times"), 0))
    return mist


def _handle_16614_mist_onekey_search(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Mist_OneKeySearch", body) if body else {"times": 1}
    times = max(1, min(10, _safe_mist_int(req.get("times", 1), 1) or 1))
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        _ensure_pve_daily_reset(st)
        mist = _normalize_mist_state(st)
        cur_power = _safe_mist_int(mist.get("power"), 100)
        can_times = min(times, cur_power // 10)
        if can_times <= 0:
            return
        mist["power"] = cur_power - can_times * 10
        cur_map = max(1, _safe_mist_int(mist.get("map_id"), 0) or _safe_mist_int(mist.get("area"), 1) or 1)
        fog = list(mist["fog_cleared"])
        search_seq = max(_safe_mist_int(mist.get("search_count"), 0), len(fog))
        for _ in range(can_times):
            search_seq += 1
            tag = f"{cur_map}:search_{search_seq}"
            fog.append(tag)
        mist["search_count"] = search_seq
        mist["fog_cleared"] = fog[-50:]
        mist["fog_map"][str(cur_map)] = f"onekey_{search_seq}"
        evs = list(mist["events"])
        for eid in (1, 2, 3):
            if eid not in evs and len(evs) < min(3, len(fog)):
                evs.append(eid)
        mist["events"] = evs
        mist["hunt_times"] = _safe_mist_int(mist.get("hunt_times"), 0) + can_times
        granted.extend(_grant_awards(st, _resolve_mist_map_awards(cur_map, can_times, is_sweep=False)))

    state = player_state.mutate_player(sess.uid, _mutate)
    mist = state.get("mist") if isinstance(state.get("mist"), dict) else {}
    cur_map = max(1, _safe_mist_int(mist.get("map_id"), 0) or _safe_mist_int(mist.get("area"), 1) or 1)
    fog_map = mist.get("fog_map") if isinstance(mist.get("fog_map"), dict) else {}
    fog_info = str(fog_map.get(str(cur_map), ""))
    hunt_times = _safe_mist_int(mist.get("hunt_times"), 0)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 36614, proto_schema.encode_by_id(36614, {"times": hunt_times})),
        ("PUSH", 36606, proto_schema.encode_by_id(36606, {"map_id": cur_map, "fog_info": fog_info})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _handle_16615_mist_onekey_sweeping(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Mist_OneKey_Sweeping", body) if body else {"type": 1}
    op_type = _safe_mist_int(req.get("type", 1), 1) or 1
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        _ensure_pve_daily_reset(st)
        mist = _normalize_mist_state(st)
        cur_power = _safe_mist_int(mist.get("power"), 100)
        if cur_power < 20:
            return
        mist["power"] = cur_power - 20
        cur_map = max(1, _safe_mist_int(mist.get("map_id"), 0) or _safe_mist_int(mist.get("area"), 1) or 1)
        evs = list(mist["events"])
        for eid in (1, 2, 3):
            if eid not in evs:
                evs.append(eid)
        mist["events"] = evs
        fog = list(mist["fog_cleared"])
        next_sweep = _safe_mist_int(mist.get("swept_count"), 0) + 1
        tag = f"{cur_map}:sweep_{next_sweep}"
        if tag not in fog:
            fog.append(tag)
        mist["fog_cleared"] = fog[-50:]
        mist["fog_map"][str(cur_map)] = f"swept_{cur_map}"
        mist["swept_count"] = next_sweep
        mist["last_sweep_type"] = op_type
        granted.extend(_grant_awards(st, _resolve_mist_map_awards(cur_map, 1, is_sweep=True)))

    state = player_state.mutate_player(sess.uid, _mutate)
    mist = state.get("mist") if isinstance(state.get("mist"), dict) else {}
    cur_map = max(1, _safe_mist_int(mist.get("map_id"), 0) or _safe_mist_int(mist.get("area"), 1) or 1)
    fog_map = mist.get("fog_map") if isinstance(mist.get("fog_map"), dict) else {}
    fog_info = str(fog_map.get(str(cur_map), ""))
    hunt_times = _safe_mist_int(mist.get("hunt_times"), 1) or 1
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 36614, proto_schema.encode_by_id(36614, {"times": hunt_times})),
        ("PUSH", 36606, proto_schema.encode_by_id(36606, {"map_id": cur_map, "fog_info": fog_info})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


# ---------- 139xx 精武堂与道馆批量 ----------

def _jingwu_partner_list(state: dict[str, Any], uids: list[str] | None = None) -> list[dict[str, Any]]:
    partners = list(state.get("partners") or [])
    if uids:
        uid_set = set(uids)
        picked = [p for p in partners if str(p.get("uid")) in uid_set]
        if picked:
            return picked
    return partners[:3]


def _jingwu_shop_items(state: dict[str, Any]) -> list[str]:
    """Build 7-part '_' strings (id_xitemid_xitemnum_zhe_weiId_num_shopId) expected by JingWuShenMiShopView/JingWuThreeShopView."""
    jw_cfg = config_loader.get_table("jingwuConfig") or {}
    bought = (state.get("jingwu") or {}).get("shop_bought") or {}
    out: list[str] = []
    for sid in ("101", "102", "103"):
        if int(bought.get(sid, 0) or 0) >= 1:
            continue
        parsed = _parse_jingwu_shop_row(jw_cfg, sid)
        if parsed is None:
            continue
        item_cid, item_num, cost_cid, cost_amt = parsed
        row = jw_cfg.get(sid) or {}
        disc = int(row.get("discount", 1) or 1)
        out.append(f"{item_cid}_{cost_cid}_{cost_amt}_{disc}_{sid}_{item_num}_{sid}")
    return out


def _build_jingwu_duanguan_payload(state: dict[str, Any]) -> dict[str, Any]:
    jw = state.get("jingwu") or {}
    duan = max(1, int(jw.get("duanguan", 1) or 1))
    challgen_id = duan if duan >= 1000000 else (1000000 + duan)
    jw_cfg = config_loader.get_table("jingwuConfig")
    ty_cfg = config_loader.get_table("jingwutyConfig") or {}
    pb_cfg = ty_cfg.get("passive_buff") or {}
    row = jw_cfg.get(str(challgen_id)) or jw_cfg.get("1000001") or {}
    boss_cid = int(row.get("model", 12010105) or 12010105)
    plist = _jingwu_partner_list(state, jw.get("toubao"))
    cur_uid = str(jw.get("curr_xuan_uid") or (plist[0].get("uid") if plist else "p_1001"))
    saved_hp = jw.get("hp_baxs")
    if isinstance(saved_hp, list) and saved_hp:
        hp_baxs = [{"key": str(it.get("key", i)), "value": max(0, min(100, int(it.get("value", 100))))} for i, it in enumerate(saved_hp, 1)]
    else:
        hp_baxs = [{"key": str(i), "value": 100} for i in range(1, max(4, len(plist) + 1))]
    saved_duffs = jw.get("duffs") or {}
    duffs: list[dict[str, Any]] = []
    for bk in ("1", "2", "3"):
        b_row = pb_cfg.get(bk) or {}
        prom = float((b_row.get("promote") or [0, 0.01])[1] or 0.01)
        pmax = float((b_row.get("promote_max") or [0, 0.2])[1] or 0.2)
        max_stacks = max(1, int(round(pmax / max(0.001, prom))))
        val = max(1, min(max_stacks, int(saved_duffs.get(bk, 1) or 1)))
        duffs.append({"key": bk, "value": val})
    return {
        "challgen_id": challgen_id,
        "challge_type": int(jw.get("challge_type", 1) or 1),
        "getaward_max": int(jw.get("getaward_max", 0) or 0),
        "duffs": duffs,
        "hp_baxs": hp_baxs,
        "tou_list": plist,
        "timer": _seconds_until_daily_reset(),
        "boss_hp": max(0, min(100, int(jw.get("boss_hp", 100)))),
        "shen_num": int(jw.get("shen_num", 5)),
        "curr_xuan_uid": cur_uid,
        "boss_model": boss_cid,
        "boss_level": max(60, 50 + duan),
        "boss_cid": boss_cid,
    }


def _handle_13901_jingwu_toubao(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JingWuTouBao_Send", body) if body else {"tou_list": []}
    tou_uids = [str(x) for x in (req.get("tou_list") or [])]

    def _mutate(st: dict[str, Any]) -> None:
        jw = st.setdefault("jingwu", {})
        picked_uids = tou_uids or [str(p.get("uid", "p_1001")) for p in st.get("partners", [])[:3]]
        jw["toubao"] = picked_uids
        if picked_uids and not jw.get("curr_xuan_uid"):
            jw["curr_xuan_uid"] = picked_uids[0]
        if not jw.get("hp_baxs"):
            jw["hp_baxs"] = [{"key": str(i), "value": 100} for i in range(1, max(4, len(picked_uids) + 1))]

    state = player_state.mutate_player(sess.uid, _mutate)
    plist = _jingwu_partner_list(state, (state.get("jingwu") or {}).get("toubao"))
    return [("SEND", 33901, proto_schema.encode_by_id(33901, {"tou_list": plist}))]


def _handle_13902_jingwu_duanguan(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    return [("SEND", 33902, proto_schema.encode_by_id(33902, _build_jingwu_duanguan_payload(state)))]


def _handle_13903_jingwu_hastou(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    tou = (state.get("jingwu") or {}).get("toubao") or []
    return [("SEND", 33903, proto_schema.encode_by_id(33903, {"has_tous": len(tou), "act_timer": _seconds_until_daily_reset()}))]


def _handle_13904_jingwu_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JingWuChallge_Send", body) if body else {"challge_id": 1000001, "challge_type": 1, "uid": "p_1001", "is_tiao": 0}
    raw_ch_id = int(req.get("challge_id", 0) or 0)
    ch_type = int(req.get("challge_type", 1) or 1)
    is_tiao = int(req.get("is_tiao", 0) or 0)
    jw_cfg = config_loader.get_table("jingwuConfig") or {}
    state = _load_player_with_reset(sess.uid)
    jw_pre = state.get("jingwu") or {}
    cur_duan_pre = int(jw_pre.get("duanguan", 1) or 1)
    if cur_duan_pre >= 1000000:
        cur_duan_pre = cur_duan_pre % 1000000
    rel_id = (raw_ch_id % 1000000 if raw_ch_id >= 1000000 else raw_ch_id) if raw_ch_id > 0 else cur_duan_pre
    cfg_id = str(1000000 + rel_id)
    if raw_ch_id <= 0 or cfg_id not in jw_cfg or rel_id > cur_duan_pre:
        shops = _jingwu_shop_items(state)
        return [
            ("SEND", 33904, proto_schema.encode_by_id(33904, {"challge_type": ch_type, "shen_shops": shops, "item_type": "1", "is_scu": 0})),
            ("SEND", 33902, proto_schema.encode_by_id(33902, _build_jingwu_duanguan_payload(state))),
        ]
    row = jw_cfg.get(cfg_id) or {}
    model_cid = int(row.get("model", 12010105) or 12010105)
    is_first = rel_id == cur_duan_pre
    raw_awards = (list(row.get("award") or [[200000002, 10000]]) + list(row.get("other_award") or [[200000003, 2]])) if is_first else []
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pve_enemy_squad(13900 + rel_id, primary_cid=model_cid, count=5),
        fight_type=FIGHT_TYPE_JINGWU,
        battle_id=FIGHT_TYPE_JINGWU * 1_000_000 + rel_id,
        rname=f"远古之森第{rel_id}关",
        awards=raw_awards,
        enemy_scale=min(2.2, 0.45 + rel_id * 0.05),
    )

    granted: list[tuple[int, int]] = []
    won = int(fight_dict.get("result", 0)) == 1
    p_uid = str(req.get("uid", "") or "")

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        jw = st.setdefault("jingwu", {})
        jw["challge_type"] = ch_type
        jw["last_skip"] = is_tiao
        battle_engine.record_battle_video(st, fight_dict)
        if p_uid:
            jw["curr_xuan_uid"] = p_uid
        if won:
            cur_duan = int(jw.get("duanguan", 1) or 1)
            if cur_duan >= 1000000:
                cur_duan = cur_duan % 1000000
            if rel_id == cur_duan:
                jw["duanguan"] = cur_duan + 1
                jw["getaward_max"] = max(int(jw.get("getaward_max", 0) or 0), 1000000 + rel_id)
                jw["boss_hp"] = 100
                duffs = jw.setdefault("duffs", {"1": 1, "2": 1, "3": 1})
                buff_key = str(((rel_id - 1) % 3) + 1)
                duffs[buff_key] = min(20, int(duffs.get(buff_key, 1) or 1) + 1)
                granted.extend(_grant_awards(st, raw_awards))
        else:
            jw["boss_hp"] = max(1, min(99, int(jw.get("boss_hp", 100) or 100) - 25))
            hp_baxs = list(jw.get("hp_baxs") or [{"key": str(i), "value": 100} for i in range(1, 4)])
            if hp_baxs:
                hp_baxs[0]["value"] = max(20, int(hp_baxs[0].get("value", 100)) - 20)
                jw["hp_baxs"] = hp_baxs

    state = player_state.mutate_player(sess.uid, _mutate)

    shops = _jingwu_shop_items(state)
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 33904, proto_schema.encode_by_id(33904, {"challge_type": ch_type, "shen_shops": shops, "item_type": "1", "is_scu": 1 if won else 0})),
        ("SEND", 33902, proto_schema.encode_by_id(33902, _build_jingwu_duanguan_payload(state))),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _handle_13905_jingwu_shenshop(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    jw = state.get("jingwu") or {}
    return [("SEND", 33905, proto_schema.encode_by_id(33905, {"shen_shops": _jingwu_shop_items(state), "choose_list": str(jw.get("bulk_choose", "101"))}))]


def _handle_13906_jingwu_rank(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    role = _dict_ro(state, "role")
    jw = state.get("jingwu") or {}
    combat = player_state._compute_team_combat(state, 1) or 80000
    my_lv = int(jw.get("duanguan", 1) or 1)
    ranks: list[dict[str, Any]] = [
        {
            "playerid": str(role.get("player_id", "100001")),
            "cid": str(role.get("head", 60001312)),
            "level": int(role.get("level", 60)),
            "name": str(role.get("role_name", "本地道君")),
            "baonum": my_lv,
            "rank": 1,
            "power": combat,
            "force": 1,
        }
    ]
    for idx, (rk, rv) in enumerate(_robot_entries(4)):
        ranks.append(
            {
                "playerid": f"rob{rk}",
                "cid": _robot_head_id(rv),
                "level": int(rv.get("lv", 60)),
                "name": str(rv.get("name", f"精武强者{idx + 1}")),
                "baonum": max(1, my_lv - idx),
                "rank": idx + 2,
                "power": int(rv.get("capability", 100000)),
                "force": 1,
            }
        )
    return [("SEND", 33906, proto_schema.encode_by_id(33906, {"ranks": ranks, "my_num": 1, "my_challgeid": my_lv}))]


def _handle_13907_jingwu_use(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JingWuUse_Send", body) if body else {"y_type": "1", "uid": "p_1001"}
    y_type = str(req.get("y_type", "1") or "1")
    p_uid = str(req.get("uid", "") or "")
    ty_cfg = config_loader.get_table("jingwutyConfig") or {}
    pot_row = (ty_cfg.get("life_potion") or {}).get(y_type) or {}
    restore_pct = float((pot_row.get("restore") or [1001, 0.2])[1] or 0.2)
    heal_hp_pct = max(20, min(100, int(round(restore_pct * 100))))

    def _mutate(st: dict[str, Any]) -> None:
        jw = st.setdefault("jingwu", {})
        if p_uid:
            jw["curr_xuan_uid"] = p_uid
        jw["last_use_type"] = y_type
        tou = list(jw.get("toubao") or [])
        if p_uid and p_uid not in tou:
            tou.append(p_uid)
        jw["toubao"] = tou
        hp_baxs = list(jw.get("hp_baxs") or [{"key": str(i), "value": 100} for i in range(1, max(4, len(tou) + 1))])
        target_idx = 0
        if p_uid and p_uid in tou:
            target_idx = min(len(hp_baxs) - 1, tou.index(p_uid))
        if hp_baxs:
            cur_v = int(hp_baxs[target_idx].get("value", 100))
            hp_baxs[target_idx]["value"] = min(100, cur_v + heal_hp_pct)
        jw["hp_baxs"] = hp_baxs

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("SEND", 33907, proto_schema.encode_by_id(33907, {"lists": _jingwu_partner_list(state, (state.get("jingwu") or {}).get("toubao"))})),
        ("SEND", 33902, proto_schema.encode_by_id(33902, _build_jingwu_duanguan_payload(state))),
    ]


def _handle_13908_jingwu_xuan_one(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JingWuXaun_One", body) if body else {"uid": "p_1001"}
    p_uid = str(req.get("uid", "p_1001") or "p_1001")
    player_state.mutate_player(sess.uid, lambda st: st.setdefault("jingwu", {}).__setitem__("curr_xuan_uid", p_uid))
    return [("SEND", 33908, proto_schema.encode_by_id(33908, {"uid": p_uid}))]


def _parse_jingwu_shop_row(jw_cfg: dict[str, Any], sid: str) -> tuple[int, int, int, int] | None:
    """Validate that sid is a real shop item entry in jingwuConfig (not a stage key like 1000001).

    Returns (item_cid, item_num, cost_cid, cost_amt) or None when invalid.
    """
    row = jw_cfg.get(str(sid))
    if not isinstance(row, dict):
        return None
    item_cid = int(row.get("item", 0) or 0)
    item_num = int(row.get("number", 0) or 0)
    cost_list = row.get("cost")
    if item_cid <= 0 or item_num <= 0 or not isinstance(cost_list, list) or not cost_list:
        return None
    cost_raw = cost_list[0]
    if not isinstance(cost_raw, (list, tuple)) or len(cost_raw) < 2:
        return None
    cost_cid = int(cost_raw[0] or 0)
    cost_amt = int(cost_raw[1] or 0)
    if cost_cid <= 0 or cost_amt < 0:
        return None
    return item_cid, item_num, cost_cid, cost_amt


def _handle_13909_jingwu_buy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_JingWuBuy_Seng", body) if body else {"j_id": 0}
    j_id = int(req.get("j_id", 0) or 0)
    jw_cfg = config_loader.get_table("jingwuConfig") or {}
    parsed = _parse_jingwu_shop_row(jw_cfg, str(j_id))
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        if parsed is None:
            return
        item_cid, item_num, cost_cid, cost_amt = parsed
        jw = st.setdefault("jingwu", {})
        bought = jw.setdefault("shop_bought", {})
        if int(bought.get(str(j_id), 0) or 0) >= 1:
            return
        if cost_amt > 0 and not player_state.modify_currency(st, cost_cid, -cost_amt):
            return
        bought[str(j_id)] = int(bought.get(str(j_id), 0) or 0) + 1
        jw["shen_num"] = len(_jingwu_shop_items(st))
        granted.extend(_grant_awards(st, [[item_cid, item_num]]))

    state = player_state.mutate_player(sess.uid, _mutate)
    rem_shops = _jingwu_shop_items(state)
    num_shen = len(rem_shops)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 33909, proto_schema.encode_by_id(33909, {"j_id": j_id, "num_shen": num_shen})),
        ("SEND", 33905, proto_schema.encode_by_id(33905, {"shen_shops": rem_shops, "choose_list": str((state.get("jingwu") or {}).get("bulk_choose", "101"))})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _handle_13910_daoguan_bulk_buy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_DaoGuan_Bulk_Buy", body) if body else {"shop_ids": ""}
    shop_ids = str(req.get("shop_ids", "") or "")
    ids = [x for x in shop_ids.split("_") if x]
    jw_cfg = config_loader.get_table("jingwuConfig") or {}
    granted: list[tuple[int, int]] = []
    bought_cnt = [0]

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        jw = st.setdefault("jingwu", {})
        bought = jw.setdefault("shop_bought", {})
        for sid in ids:
            parsed = _parse_jingwu_shop_row(jw_cfg, str(sid))
            if parsed is None:
                continue
            item_cid, item_num, cost_cid, cost_amt = parsed
            if int(bought.get(str(sid), 0) or 0) >= 1:
                continue
            if cost_amt > 0 and not player_state.modify_currency(st, cost_cid, -cost_amt):
                break
            bought[str(sid)] = int(bought.get(str(sid), 0) or 0) + 1
            granted.extend(_grant_awards(st, [[item_cid, item_num]]))
            bought_cnt[0] += 1
        if bought_cnt[0] > 0:
            jw["shen_num"] = len(_jingwu_shop_items(st))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 33910, proto_schema.encode_by_id(33910, {"shop_ids": shop_ids, "count": bought_cnt[0]})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _handle_13911_daoguan_bulk_choose(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_DaoGuan_Bulk_Choose", body) if body else {"choose_list": "101_102"}
    clist = str(req.get("choose_list", "101") or "101")
    player_state.mutate_player(sess.uid, lambda st: st.setdefault("jingwu", {}).__setitem__("bulk_choose", clist))
    return [("SEND", 33911, proto_schema.encode_by_id(33911, {"suc": 1, "choose_list": clist}))]


# ---------- 141xx Boss 突袭 ----------

def _boss_attack_info_payload(state: dict[str, Any]) -> dict[str, Any]:
    ba = _dict_ro(_dict_ro(state, "jingwu"), "boss_attack_rob")
    bs_cfg = config_loader.get_table("bossstrikeConfig") or {}
    end_t = int(bs_cfg.get("end_time", 72000) or 72000)
    now_sec = int(time.time() + 8 * 3600) % 86400
    rem_timer = (end_t - now_sec) if end_t > now_sec else (86400 - now_sec + end_t)
    return {
        "type": int(ba.get("phase_type", 1) or 1),
        "timer": max(60, rem_timer),
        "boss": str(ba.get("boss", "0") or "0"),
        "count": int(ba.get("count", 5)),
    }


def _handle_14101_boss_attack_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    return [("SEND", 34101, proto_schema.encode_by_id(34101, _boss_attack_info_payload(state)))]


def _build_boss_attack_robs(state: dict[str, Any]) -> list[dict[str, Any]]:
    role = _dict_ro(state, "role")
    ba = _dict_ro(_dict_ro(state, "jingwu"), "boss_attack_rob")
    rob_scores = _dict_ro(ba, "rob_scores")
    combat = player_state._compute_team_combat(state, 1) or 80000
    raw_partners = state.get("partners") if isinstance(state.get("partners"), list) else []
    entries: list[dict[str, Any]] = [
        {
            "player_id": str(role.get("player_id", "100001")),
            "name": str(role.get("role_name", "本地道君")),
            "power": combat,
            "family": "山海仙宗",
            "score": int(ba.get("score", 1000)),
            "rank": 1,
            "lineup": [p for p in raw_partners[:3] if isinstance(p, dict)],
            "count": int(ba.get("count", 5)),
            "all_score": str(ba.get("score", 1000)),
        }
    ]
    for idx, (rk, rv) in enumerate(_robot_entries(3)):
        clean_id = f"rob{rk}"
        default_sc = max(500, 950 - idx * 100)
        sc = int(rob_scores.get(clean_id, default_sc))
        base_cid = int(rv.get("icon", 12010105) or 12010105)
        entries.append(
            {
                "player_id": clean_id,
                "name": str(rv.get("name", f"突袭强者{idx + 1}")),
                "power": int(rv.get("capability", 100000)),
                "family": "昆仑仙宗",
                "score": sc,
                "rank": idx + 2,
                "lineup": [
                    {
                        "action": 0,
                        "uid": f"rob{rk}p1",
                        "cid": str(base_cid),
                        "level": int(rv.get("lv", 45) or 45),
                        "star": 5,
                        "power": int(rv.get("capability", 100000)),
                    }
                ],
                "count": 5,
                "all_score": str(sc),
            }
        )
    entries.sort(key=lambda r: (-int(r.get("score", 0)), str(r.get("player_id", ""))))
    for rank_i, row in enumerate(entries, 1):
        row["rank"] = rank_i
    return entries


def _handle_14102_boss_attack_rob(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    return [("SEND", 34102, proto_schema.encode_by_id(34102, {"success": 1, "robs": _build_boss_attack_robs(state)}))]


def _handle_14103_boss_attack_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Boss_Attack_Challenge", body) if body else {"type": 1, "target_id": "rob1"}
    req_type = int(req.get("type", 1))
    raw_target_id = str(req.get("target_id", "") or "")
    target_id = raw_target_id.replace("_", "")
    bs_cfg = config_loader.get_table("bossstrikeConfig")
    boss_models = bs_cfg.get("boss_model") or [12050405]
    day_slot = int(time.localtime().tm_yday) % max(1, len(boss_models))
    boss_cid = int(boss_models[day_slot]) if boss_models else 12050405
    pvp_battle_id = int(bs_cfg.get("pvp_fight", FIGHT_TYPE_BOSS_ATTACK * 1_000_000) or (FIGHT_TYPE_BOSS_ATTACK * 1_000_000))
    loot_ratio = float(bs_cfg.get("loot_ratio", 0.1) or 0.1)
    state = _load_player_with_reset(sess.uid)
    ba_pre = _dict_ro(_dict_ro(state, "jingwu"), "boss_attack_rob")
    if req_type not in (1, 2):
        # Only 凶兽来袭 (1) and 凶兽抢夺 (2) are client actions. Unknown
        # types otherwise consume a fight count and can award as type 2.
        info = _boss_attack_info_payload(state)
        return [
            ("SEND", 34101, proto_schema.encode_by_id(34101, info)),
            ("SEND", 34102, proto_schema.encode_by_id(34102, {"success": 0, "robs": _build_boss_attack_robs(state)})),
        ]
    if int(ba_pre.get("count", 5)) <= 0:
        info = _boss_attack_info_payload(state)
        info["type"] = req_type
        info["count"] = 0
        return [
            ("SEND", 34101, proto_schema.encode_by_id(34101, info)),
            ("SEND", 34102, proto_schema.encode_by_id(34102, {"success": 1, "robs": _build_boss_attack_robs(state)})),
            *_sync_packets(state),
        ]
    # Real bossstrikeConfig rewards: personal_rank & family_rank tier items (灵石 + 公会币 + 仙玉/凶兽宝箱)
    pr_row = (bs_cfg.get("personal_rank") or {}).get("4-10") or [[200000002, 100000], [200000007, 500]]
    raw_awards = [
        [int(pair[0]), max(1, int(pair[1]) // 4)]
        for pair in pr_row
        if isinstance(pair, list) and len(pair) >= 2
    ] + [[200000003, 50]]
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pve_enemy_squad(14100 + day_slot * 10 + req_type, primary_cid=boss_cid, count=5),
        fight_type=FIGHT_TYPE_BOSS_ATTACK,
        battle_id=pvp_battle_id if req_type == 2 else (FIGHT_TYPE_BOSS_ATTACK * 1_000_000 + req_type),
        rname="凶兽抢夺" if req_type == 2 else "凶兽来袭",
        awards=raw_awards,
        enemy_scale=0.65,
    )

    granted: list[tuple[int, int]] = []
    robs_pre = _build_boss_attack_robs(state)
    rob_targets = {r["player_id"]: r for r in robs_pre if str(r.get("player_id", "")).startswith("rob")}
    tgt_row = rob_targets.get(target_id) or (next(iter(rob_targets.values())) if rob_targets else None)
    tgt_pid = str(tgt_row["player_id"]) if tgt_row else ""
    tgt_score = int((tgt_row or {}).get("score", 950) or 950)
    score_gain = max(50, int(round(tgt_score * loot_ratio))) if req_type == 2 else 200

    dmg_sum = 0
    for hv in (fight_dict.get("hurt_value") or []):
        if not isinstance(hv, dict):
            continue
        key_s = str(hv.get("key", "") or "").strip()
        if not key_s.isdigit() or int(key_s) >= 10:
            continue
        raw_val = str(hv.get("value", "0_0_0") or "0_0_0").split("_")[0].strip()
        try:
            dmg_sum += max(0, int(raw_val))
        except (TypeError, ValueError):
            continue
    fight_dict["ext"] = [{"key": "1", "value": f"{dmg_sum}_{score_gain}"}]

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        jw = _dict_rw(st, "jingwu")
        ba = _dict_rw(jw, "boss_attack_rob", {"score": 1000, "count": 5})
        ba["count"] = max(0, int(ba.get("count", 5)) - 1)
        ba["phase_type"] = req_type
        if req_type == 1:
            ba["boss_dmg"] = int(ba.get("boss_dmg", 0) or 0) + dmg_sum
        if int(fight_dict.get("result", 0)) == 1:
            if req_type == 2 and tgt_pid:
                rs = _dict_rw(ba, "rob_scores")
                cur_t_sc = int(rs.get(tgt_pid, tgt_score))
                steal = min(cur_t_sc, score_gain)
                rs[tgt_pid] = max(0, cur_t_sc - steal)
                ba["score"] = int(ba.get("score", 1000)) + steal
            else:
                ba["score"] = int(ba.get("score", 1000)) + score_gain
            battle_engine.record_battle_video(st, fight_dict)
            granted.extend(_grant_awards(st, raw_awards))

    state = player_state.mutate_player(sess.uid, _mutate)
    info = _boss_attack_info_payload(state)
    info["type"] = req_type
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 34101, proto_schema.encode_by_id(34101, info)),
        ("SEND", 34102, proto_schema.encode_by_id(34102, {"success": 1, "robs": _build_boss_attack_robs(state)})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


# ---------- 142xx 幕后黑手 ----------

def _blackhand_pass_keys(chapter: int) -> list[str]:
    pass_cfg = config_loader.get_table("mafiatrialpassConfig")
    prefix = f"10{chapter:02d}"
    matched = sorted((str(k) for k in pass_cfg.keys() if str(k).startswith(prefix)), key=lambda x: int(x))
    return matched if matched else [f"10{chapter:02d}{i:02d}" for i in range(1, 11)]


def _blackhand_star_count(state: dict[str, Any], chapter: int) -> int:
    bh_map = (state.get("jingwu") or {}).get("black_hand_stars") or {}
    ch_stars = bh_map.get(str(chapter)) or {}
    total = 0
    for k in _blackhand_pass_keys(chapter):
        val = ch_stars.get(k)
        if val is None and len(k) == 6:
            # Backward compat if legacy short index stored
            val = ch_stars.get(str(int(k[4:6])))
        if isinstance(val, str) and "_" in val:
            total += sum(1 for tok in val.split("_") if tok == "1")
        elif val is not None:
            total += max(0, min(3, int(val or 0)))
    return total


def _blackhand_box_awards(state: dict[str, Any], chapter: int) -> list[dict[str, str]]:
    ch_cfg = (config_loader.get_table("mafiatrialchapterConfig") or {}).get(str(chapter)) or {}
    award_map = ch_cfg.get("award") or {"10": [[200000003, 100]], "20": [[200000003, 150]], "30": [[200000003, 200]]}
    total_star = _blackhand_star_count(state, chapter)
    claimed = {str(x) for x in (((state.get("jingwu") or {}).get("black_hand_boxes") or {}).get(str(chapter)) or [])}
    out: list[dict[str, str]] = []
    for k in sorted(award_map.keys(), key=lambda x: int(x) if str(x).isdigit() else 999):
        st_val = 2 if k in claimed else (1 if total_star >= int(k) else 0)
        out.append({"key": str(k), "value": f"{total_star}#{st_val}"})
    return out


def _build_black_hand_chapter(state: dict[str, Any], chapter: int) -> dict[str, Any]:
    jw = state.get("jingwu") or {}
    bh_map = jw.get("black_hand_stars") or {}
    ch_stars = bh_map.get(str(chapter)) or {}
    pass_keys = _blackhand_pass_keys(chapter)
    infos: list[dict[str, str]] = []
    max_open = 1
    for idx, pkey in enumerate(pass_keys, 1):
        raw_val = ch_stars.get(pkey)
        if raw_val is None and idx == 1:
            raw_val = ch_stars.get("1")
        if raw_val is not None:
            val_str = raw_val if (isinstance(raw_val, str) and "_" in raw_val) else "1_1_1"
            max_open = max(max_open, min(len(pass_keys), idx + 1))
        else:
            val_str = "0_0_0"
        infos.append({"key": pkey, "value": val_str})
    box_items = _blackhand_box_awards(state, chapter)
    box_str = ";".join(f"{it['key']}#{it['value'].split('#')[1]}" for it in box_items)
    return {
        "chapter": chapter,
        "infos": infos,
        "star": _blackhand_star_count(state, chapter),
        "box": box_str,
        "count": int(jw.get("black_hand_count", 5)),
        "buy": int(jw.get("black_hand_buy", 0)),
        "max": max_open,
    }


def _handle_14201_black_hand_info(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = _load_player_with_reset(sess.uid)
    jw = state.get("jingwu") or {}
    ch_cfg = config_loader.get_table("mafiatrialchapterConfig") or {}
    max_ch = max(1, len(ch_cfg)) if ch_cfg else 5
    cur_ch = int(jw.get("black_hand_ch", 1) or 1)
    if cur_ch > max_ch or cur_ch < 1:
        cur_ch = 1
    return [
        (
            "SEND",
            34201,
            proto_schema.encode_by_id(
                34201,
                {
                    "chapter": cur_ch,
                    "count": int(jw.get("black_hand_count", 5)),
                    "buy": int(jw.get("black_hand_buy", 0)),
                    "finish": [int(x) for x in (jw.get("black_hand_finish") or []) if 1 <= int(x) <= max_ch],
                },
            ),
        )
    ]


def _blackhand_max_chapter() -> int:
    ch_cfg = config_loader.get_table("mafiatrialchapterConfig") or {}
    return max(1, len(ch_cfg)) if ch_cfg else 5


def _blackhand_deployed_for_stars(state: dict[str, Any]) -> list[dict[str, Any]]:
    """Team1 entries that the battle engine actually includes."""
    form = ((state.get("teams") or {}).get("1") or {}).get("form_list") or []
    by_uid = {str(p.get("uid", "")): p for p in state.get("partners", []) if isinstance(p, dict) and p.get("uid")}
    result = []
    for entry in form:
        uid = str(entry.get("value", "")) if isinstance(entry, dict) else ""
        p = by_uid.get(uid)
        if p is not None:
            result.append(p)
    return result


def _evaluate_blackhand_stars(p_row: dict[str, Any], fight_dict: dict[str, Any], *, deployed_partners: list[dict[str, Any]] | None = None) -> str:
    """Evaluate supported conditions using real HP/death/round fields.

    Unsupported race/profession/per-team rules remain false, not a false pass.
    """
    if int(fight_dict.get("result", 0)) != 1:
        return "0_0_0"
    specs = p_row.get("three_stars_s") or [[1], [5, 12], [3]]
    waves = fight_dict.get("wave_infos") or []
    unit_info = fight_dict.get("player_infos") or []
    my = [u for u in unit_info if str(u.get("uid", "")).startswith("p_") and str(u.get("uid", ""))[2:].isdigit()]
    max_by_idx = {}
    for u in my:
        parts = str(u.get("hp", "0_0_0")).split("_")
        if len(parts) > 1 and parts[1].isdigit():
            max_by_idx[int(u.get("idx", 0) or 0)] = max(0, int(parts[1]))
    # Actual end-of-wave HP gives evidence for no-death and the listed
    # "total HP > N%" criteria. Missing HP rows are unknown, not dead.
    last_hp = {}
    for w in waves:
        atk = w.get("atk_affect") or {}
        for row in atk.get("datas") or []:
            if not isinstance(row, dict) or "hp" not in row:
                continue
            idx = row.get("idx")
            hp = row.get("hp")
            if not isinstance(idx, int) or isinstance(idx, bool) or idx not in max_by_idx:
                continue
            if not isinstance(hp, int) or isinstance(hp, bool) or not 0 <= hp <= max_by_idx[idx]:
                continue
            last_hp[idx] = hp
    # Unsupported criteria stay false; do not infer role/team conditions.
    if not max_by_idx or len(last_hp) != len(max_by_idx):
        dead = None
    else:
        dead = sum(1 for hp in last_hp.values() if hp <= 0)
    max_bout = max((int(w.get("bout", 0) or 0) for w in waves), default=0)
    # Official name2 supplies the professions. Battle snapshots have idx
    # and uid but no cid; only count actual own profiles from the deployed
    # roster. Missing profiles never get a role or satisfy a condition.
    partner_tbl = config_loader.get_table("partnerConfig") or {}
    actual_own = {str(u.get("uid", "")): u for u in my}
    selected_by_uid = {str(p.get("uid", "")): p for p in deployed_partners if isinstance(p, dict)} if deployed_partners is not None else {}
    if set(selected_by_uid) != set(actual_own):
        selected_by_uid = {}
    role_counts = {}
    missing_roles = False
    for uid, p in selected_by_uid.items():
        cid = str(p.get("cid", "") or "")
        profile = partner_tbl.get(cid) if isinstance(partner_tbl.get(cid), dict) else None
        role = str(profile.get("name2", "")) if profile else ""
        if role:
            role_counts[role] = role_counts.get(role, 0) + 1
        else:
            missing_roles = True
    role_total = lambda role: role_counts.get(role, 0)
    per_team_min = {12: "战士", 13: "肉盾", 14: "刺客", 15: "辅助", 25: "法师"}
    total_rules = {21: ("战士", "<="), 22: ("肉盾", "<="), 23: ("刺客", "<="), 24: ("辅助", "<="), 26: ("法师", "<="),
                   32: ("战士", ">"), 33: ("肉盾", ">"), 34: ("刺客", ">"), 35: ("辅助", ">")}
    flags = []
    for cond in [*specs[:3], *([[1]] * max(0, 3 - len(specs)))]:
        ctype = int(cond[0]) if isinstance(cond, (list, tuple)) and len(cond) > 0 else 1
        limit = int(cond[1]) if len(cond) > 1 else 0
        ok = ctype == 1
        if ctype == 5:
            ok = max_bout > 0 and max_bout <= limit
        elif ctype == 4:
            ok = dead is not None and dead == 0
        elif ctype == 37:
            ok = dead is not None and dead <= limit
        elif ctype == 38:
            ok = dead is not None and dead < limit
        elif ctype in per_team_min:
            ok = bool(selected_by_uid) and len(selected_by_uid) == len(actual_own) and role_counts.get(per_team_min[ctype], 0) >= limit and not missing_roles
        elif ctype in total_rules:
            role, op = total_rules[ctype]
            n = role_total(role)
            ok = n > limit if op == ">" else n <= limit
        elif ctype in (3, 39):
            # three_stars_s thresholds are ratios: 0.5 means >50%. Use
            # exact decimal arithmetic for equality boundaries.
            from decimal import Decimal
            ok = dead is not None and ctype == 39 and Decimal(sum(last_hp.values())) > Decimal(str(cond[1])) * Decimal(sum(max_by_idx.values()))
        else:
            # Clan criteria need a verified profile mapping; do not infer
            # those from an unverified race code.
            ok = False
        flags.append("1" if ok else "0")
    return "_".join(flags[:3])

def _handle_14202_black_hand_chapter(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Black_Hand_Chapter", body) if body else {"chapter": 1}
    chapter = max(1, min(_blackhand_max_chapter(), int(req.get("chapter", 1) or 1)))
    state = _load_player_with_reset(sess.uid)
    return [("SEND", 34202, proto_schema.encode_by_id(34202, _build_black_hand_chapter(state, chapter)))]


def _handle_14203_black_hand_buy(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    mt_cfg = config_loader.get_table("mafiatrialConfig") or {}
    buy_cfg = mt_cfg.get("buy_cost") or [[200000003, 100]]
    cost_list = buy_cfg if (isinstance(buy_cfg, list) and buy_cfg and isinstance(buy_cfg[0], (list, tuple))) else [buy_cfg]
    max_buy = max(1, int(mt_cfg.get("buy_number", len(cost_list)) or len(cost_list)))

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        jw = st.setdefault("jingwu", {})
        cur_buy = int(jw.get("black_hand_buy", 0) or 0)
        if cur_buy >= max_buy:
            return
        pair = cost_list[min(cur_buy, len(cost_list) - 1)]
        cost_cid = int(pair[0]) if isinstance(pair, (list, tuple)) and len(pair) >= 2 else 200000003
        cost_amt = int(pair[1]) if isinstance(pair, (list, tuple)) and len(pair) >= 2 else 100
        if not player_state.modify_currency(st, cost_cid, -cost_amt):
            return
        jw["black_hand_count"] = int(jw.get("black_hand_count", 5)) + 1
        jw["black_hand_buy"] = cur_buy + 1

    state = player_state.mutate_player(sess.uid, _mutate)
    jw = state.get("jingwu") or {}
    return [
        ("SEND", 34203, proto_schema.encode_by_id(34203, {"count": int(jw.get("black_hand_count", 5)), "buy": int(jw.get("black_hand_buy", 0))})),
        *_sync_packets(state),
    ]


def _handle_14204_black_hand_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Black_Hand_Award", body) if body else {"chapter": 1}
    chapter = max(1, min(_blackhand_max_chapter(), int(req.get("chapter", 1) or 1)))
    state = player_state.load_player(sess.uid)
    return [("SEND", 34204, proto_schema.encode_by_id(34204, {"awards": _blackhand_box_awards(state, chapter), "chapter": chapter}))]


def _handle_14205_black_hand_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Black_Hand_Get", body) if body else {"chapter": 1, "key": "10"}
    chapter = max(1, min(_blackhand_max_chapter(), int(req.get("chapter", 1) or 1)))
    key_str = str(req.get("key", "") or "").strip()
    ch_cfg = (config_loader.get_table("mafiatrialchapterConfig") or {}).get(str(chapter)) or {}
    award_map = ch_cfg.get("award") or {"10": [[200000003, 100]], "20": [[200000003, 150]], "30": [[200000003, 200]]}
    raw_awards = award_map.get(key_str)
    req_stars = int(key_str) if key_str.isdigit() else 0
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        if not raw_awards or req_stars <= 0:
            return
        if _blackhand_star_count(st, chapter) < req_stars:
            return
        boxes = st.setdefault("jingwu", {}).setdefault("black_hand_boxes", {}).setdefault(str(chapter), [])
        if key_str not in boxes:
            boxes.append(key_str)
            granted.extend(_grant_awards(st, raw_awards))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", 34205, proto_schema.encode_by_id(34205, {"chapter": chapter, "key": key_str})),
        ("SEND", 34204, proto_schema.encode_by_id(34204, {"awards": _blackhand_box_awards(state, chapter), "chapter": chapter})),
        ("SEND", 34202, proto_schema.encode_by_id(34202, _build_black_hand_chapter(state, chapter))),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _handle_14206_black_hand_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_Black_Hand_Challenge", body) if body else {"pass": 100101}
    raw_pass = max(1, int(req.get("pass", 100101) or 100101))
    state = _load_player_with_reset(sess.uid)
    jw_pre = state.get("jingwu") or {}
    if int(jw_pre.get("black_hand_count", 5)) <= 0:
        ch_cfg = config_loader.get_table("mafiatrialchapterConfig") or {}
        max_ch = max(1, len(ch_cfg)) if ch_cfg else 5
        cur_ch = max(1, min(max_ch, int(jw_pre.get("black_hand_ch", 1) or 1)))
        return [
            ("SEND", 34201, proto_schema.encode_by_id(34201, {"chapter": cur_ch, "count": 0, "buy": int(jw_pre.get("black_hand_buy", 0)), "finish": [int(x) for x in (jw_pre.get("black_hand_finish") or []) if 1 <= int(x) <= max_ch]})),
            ("SEND", 34202, proto_schema.encode_by_id(34202, _build_black_hand_chapter(state, cur_ch))),
            *_sync_packets(state),
        ]
    ch_cfg = config_loader.get_table("mafiatrialchapterConfig") or {}
    max_ch = max(1, len(ch_cfg)) if ch_cfg else 5
    if raw_pass >= 100000:
        ch = max(1, min(max_ch, (raw_pass % 10000) // 100))
        sub_idx = max(1, raw_pass % 100)
        pass_key = str(raw_pass)
    else:
        ch = max(1, min(max_ch, int(jw_pre.get("black_hand_ch", 1) or 1)))
        sub_idx = max(1, min(10, raw_pass))
        pass_key = f"10{ch:02d}{sub_idx:02d}"

    pass_cfg = config_loader.get_table("mafiatrialpassConfig") or {}
    p_row = pass_cfg.get(pass_key) or pass_cfg.get("100101") or {}
    fids = p_row.get("fight_id") or [FIGHT_TYPE_BLACK_HAND * 1_000_000 + sub_idx]
    battle_id = int(fids[0]) if isinstance(fids, list) and fids else (FIGHT_TYPE_BLACK_HAND * 1_000_000 + sub_idx)
    model_cid = int(p_row.get("pass_picture", 12010305) or 12010305)
    is_first = pass_key not in ((jw_pre.get("black_hand_stars") or {}).get(str(ch)) or {})
    raw_awards = (p_row.get("first_award") if is_first else p_row.get("sweep_award")) or [[200000002, 15000], [200000003, 60]]
    rec_power = int(p_row.get("recommend", 0) or 0)
    m_show = p_row.get("monster_show") or []
    enemy_cids = list(m_show[0]) if (isinstance(m_show, list) and m_show and isinstance(m_show[0], list)) else _build_pve_enemy_squad(14200 + ch * 100 + sub_idx, primary_cid=model_cid, count=5)
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=enemy_cids,
        fight_type=FIGHT_TYPE_BLACK_HAND,
        battle_id=battle_id,
        rname=f"幕后黑手-{ch}-{sub_idx}",
        awards=raw_awards,
        enemy_target_power=rec_power if rec_power > 0 else None,
        enemy_scale=1.0 if rec_power > 0 else min(1.8, 0.45 + sub_idx * 0.05),
    )

    granted: list[tuple[int, int]] = []
    star_str = _evaluate_blackhand_stars(p_row, fight_dict, deployed_partners=_blackhand_deployed_for_stars(state))
    fight_dict["ext"] = [{"key": "1", "value": f"{pass_key}_{star_str}"}]
    if int(fight_dict.get("result", 0)) == 1:

        def _mutate(st: dict[str, Any]) -> None:
            jw = st.setdefault("jingwu", {})
            prev_val = str((jw.get("black_hand_stars") or {}).get(str(ch), {}).get(pass_key, "0_0_0"))
            merged_parts = [
                "1" if (a == "1" or b == "1") else "0"
                for a, b in zip(prev_val.split("_")[:3], star_str.split("_")[:3])
            ]
            while len(merged_parts) < 3:
                merged_parts.append("1")
            jw.setdefault("black_hand_stars", {}).setdefault(str(ch), {})[pass_key] = "_".join(merged_parts)
            cur_ch = int(jw.get("black_hand_ch", 1) or 1)
            if cur_ch > max_ch or cur_ch < 1:
                cur_ch = ch
            if sub_idx >= 10:
                fin = [int(x) for x in (jw.get("black_hand_finish") or []) if 1 <= int(x) <= max_ch]
                if ch not in fin:
                    fin.append(ch)
                jw["black_hand_finish"] = fin
                jw["black_hand_ch"] = max(cur_ch, min(max_ch, ch + 1))
            else:
                jw["black_hand_ch"] = max(cur_ch, ch)
            jw["black_hand_count"] = max(0, int(jw.get("black_hand_count", 5)) - 1)
            battle_engine.record_battle_video(st, fight_dict)
            granted.extend(_grant_awards(st, raw_awards))

        state = player_state.mutate_player(sess.uid, _mutate)

    jw = state.get("jingwu") or {}
    cur_ch = max(1, min(max_ch, int(jw.get("black_hand_ch", 1) or 1)))
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", 34201, proto_schema.encode_by_id(34201, {"chapter": cur_ch, "count": int(jw.get("black_hand_count", 4)), "buy": int(jw.get("black_hand_buy", 0)), "finish": [int(x) for x in (jw.get("black_hand_finish") or []) if 1 <= int(x) <= max_ch]})),
        ("SEND", 34202, proto_schema.encode_by_id(34202, _build_black_hand_chapter(state, ch))),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _handle_14207_black_hand_red(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    state = player_state.load_player(sess.uid)
    jw = state.get("jingwu") or {}
    fin = {int(x) for x in (jw.get("black_hand_finish") or []) if int(x) >= 1}
    max_ch = _blackhand_max_chapter()
    claimable: set[int] = set(fin)
    for ch in range(1, min(max_ch + 1, 51)):
        for box in _blackhand_box_awards(state, ch):
            val_parts = str(box.get("value", "0#0")).split("#")
            if len(val_parts) > 1 and val_parts[1] == "1":
                claimable.add(ch)
                break
    return [("SEND", 34207, proto_schema.encode_by_id(34207, {"success": 1, "awards": sorted(claimable)}))]


# ---------- 183xx 上古遗迹（普通 & 活动统一共享逻辑） ----------

_SHANGGU_DEFAULT_SMALL_ID = 1001


def _shanggu_small_ids() -> list[int]:
    sb_cfg = config_loader.get_table("taleSmallBarrierConfig") or {}
    ids = sorted(int(k) for k in sb_cfg.keys() if str(k).isdigit())
    return ids if ids else [_SHANGGU_DEFAULT_SMALL_ID]


def _shanggu_act_special_ids(req_key: int = 1) -> list[int]:
    tb_cfg = config_loader.get_table("taleBigBarrierConfig") or {}
    sb_cfg = config_loader.get_table("taleSmallBarrierConfig") or {}
    matched: list[int] = []
    fallback: list[int] = []
    for k in sorted(tb_cfg.keys(), key=lambda x: int(x) if str(x).isdigit() else 9999999):
        row = tb_cfg.get(k)
        if not isinstance(row, dict):
            continue
        sp = int(row.get("special") or 0)
        if not sp:
            continue
        seq: list[int] = []
        cid = int(row.get("center_role_small_id") or 0)
        if cid > 0 and str(cid) in sb_cfg:
            seq.append(cid)
        for rid in (row.get("relation_small_id") or []):
            r_int = int(rid or 0)
            if r_int > 0 and str(r_int) in sb_cfg and r_int not in seq:
                seq.append(r_int)
        if sp == req_key:
            matched.extend(x for x in seq if x not in matched)
        fallback.extend(x for x in seq if x not in fallback)
    return matched or fallback or _shanggu_small_ids()


def _shanggu_main_payload(state: dict[str, Any], is_act: bool, req_key: int = 1) -> dict[str, Any]:
    bh = state.get("bahuang_ext") or {}
    lv_key = "shanggu_act_lv" if is_act else "shanggu_lv"
    node_key = "shanggu_act_node" if is_act else "shanggu_node"
    cl_key = "shanggu_act_claimed" if is_act else "shanggu_claimed"
    valid_ids = _shanggu_act_special_ids(req_key) if is_act else _shanggu_small_ids()
    raw_id = int(bh.get(lv_key, valid_ids[0]) or valid_ids[0])
    small_id = raw_id if raw_id in valid_ids else valid_ids[0]
    small_index = max(0, int(bh.get(node_key, 0) or 0))
    claimed = list(bh.get(cl_key) or [])
    aw_states = [{"key": str(k), "value": 1} for k in claimed]
    payload: dict[str, Any] = {
        "small_id": small_id,
        "small_index": small_index,
        "story_id": int(bh.get("shanggu_act_story" if is_act else "shanggu_story", 1) or 1),
        "awars_state": aw_states,
        "open_day": 1,
        "is_open": 1,
    }
    if is_act:
        payload["first_flag"] = 1
        payload["key"] = req_key
        payload["day"] = 1
    return payload


def _shanggu_play(sess: Any, body: bytes, is_act: bool) -> list[tuple[str, int, bytes]]:
    req_name = "Req_ShangGuActPlay_Send" if is_act else "Req_ShangGuPlay_Send"
    res_id = 38308 if is_act else 38302
    req = proto_schema.decode_msg(req_name, body) if body else {"small_id": _SHANGGU_DEFAULT_SMALL_ID, "story_id": 1}
    story_id = int(req.get("story_id", 1) or 1)
    player_state.mutate_player(
        sess.uid,
        lambda st: st.setdefault("bahuang_ext", {}).__setitem__("shanggu_act_story" if is_act else "shanggu_story", story_id),
    )
    return [("SEND", res_id, proto_schema.encode_by_id(res_id, {"suc": 1}))]


def _shanggu_award(sess: Any, body: bytes, is_act: bool) -> list[tuple[str, int, bytes]]:
    req_name = "Req_ShangGuAwardAct_Send" if is_act else "Req_ShangGuAward_Send"
    res_id = 38309 if is_act else 38303
    req = proto_schema.decode_msg(req_name, body) if body else {"small_id": _SHANGGU_DEFAULT_SMALL_ID}
    small_id = int(req.get("small_id", 0) or 0)
    valid_ids = _shanggu_small_ids()
    sb_row = (config_loader.get_table("taleSmallBarrierConfig") or {}).get(str(small_id)) or {}
    sg_tier = max(1, (small_id % 100) or 1)
    mt_ref = (config_loader.get_table("mafiatrialpassConfig") or {}).get(str(100100 + min(10, sg_tier))) or {}
    raw_awards = sb_row.get("award") or mt_ref.get("first_award") or [[201000015, 25 + sg_tier * 5], [200000002, 60000 + sg_tier * 10000], [200000003, 80 + sg_tier * 10]]
    cl_key = "shanggu_act_claimed" if is_act else "shanggu_claimed"
    clr_key = "shanggu_act_cleared" if is_act else "shanggu_cleared"
    lv_key = "shanggu_act_lv" if is_act else "shanggu_lv"
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        if small_id not in valid_ids:
            return
        bh = st.setdefault("bahuang_ext", {})
        cleared = [int(x) for x in (bh.get(clr_key) or [])]
        cur_lv = int(bh.get(lv_key, valid_ids[0]) or valid_ids[0])
        if small_id not in cleared and cur_lv <= small_id:
            return
        claimed = bh.setdefault(cl_key, [])
        if small_id not in claimed:
            claimed.append(small_id)
            granted.extend(_grant_awards(st, raw_awards))

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("SEND", res_id, proto_schema.encode_by_id(res_id, {"small_id": small_id})),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    return packets


def _shanggu_challenge(sess: Any, body: bytes, is_act: bool) -> list[tuple[str, int, bytes]]:
    req_name = "Req_ShangGuChallgeAct_Send" if is_act else "Req_ShangGuChallge_Send"
    main_res_id = 38307 if is_act else 38301
    req = proto_schema.decode_msg(req_name, body) if body else {"small_id": _SHANGGU_DEFAULT_SMALL_ID, "battle_index": 1}
    raw_small = int(req.get("small_id", 0) or 0)
    valid_ids = _shanggu_act_special_ids() if is_act else _shanggu_small_ids()
    state = player_state.load_player(sess.uid)
    if raw_small not in valid_ids:
        return [("SEND", main_res_id, proto_schema.encode_by_id(main_res_id, _shanggu_main_payload(state, is_act=is_act)))]
    small_id = raw_small
    b_idx = max(1, int(req.get("battle_index", 1) or 1))
    sb_row = (config_loader.get_table("taleSmallBarrierConfig") or {}).get(str(small_id)) or {}
    node_count = max(1, int(sb_row.get("node_count", 1) or 1))
    lv_key = "shanggu_act_lv" if is_act else "shanggu_lv"
    node_key = "shanggu_act_node" if is_act else "shanggu_node"
    clr_key = "shanggu_act_cleared" if is_act else "shanggu_cleared"
    bh_pre = state.get("bahuang_ext") or {}
    clr_pre = [int(x) for x in (bh_pre.get(clr_key) or [])]
    is_first = small_id not in clr_pre
    sg_tier = max(1, (small_id % 100) or 1)
    mt_ref = (config_loader.get_table("mafiatrialpassConfig") or {}).get(str(100100 + min(10, sg_tier))) or {}
    sg_awards = sb_row.get("award") or mt_ref.get("first_award") or [[201000015, 25 + sg_tier * 5], [200000002, 60000 + sg_tier * 10000], [200000003, 60 + sg_tier * 10]]
    raw_awards = sg_awards if is_first else []
    sg_fight_type = FIGHT_TYPE_ACT_SHANGGU if is_act else FIGHT_TYPE_SHANGGU
    sg_lead = int(mt_ref.get("pass_picture", 0) or 0)
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pve_enemy_squad(18300 + small_id * 10 + b_idx, primary_cid=sg_lead, count=5),
        fight_type=sg_fight_type,
        battle_id=sg_fight_type * 1_000_000 + small_id * 10 + b_idx,
        rname=f"上古遗迹-{small_id}-{b_idx}",
        awards=raw_awards,
        enemy_scale=min(2.2, 0.45 + (small_id % 100) * 0.05),
    )

    granted: list[tuple[int, int]] = []
    won = int(fight_dict.get("result", 0)) == 1

    def _mutate(st: dict[str, Any]) -> None:
        battle_engine.record_battle_video(st, fight_dict)
        if not won:
            return
        bh = st.setdefault("bahuang_ext", {})
        clr = [int(x) for x in (bh.get(clr_key) or [])]
        was_cleared = small_id in clr
        next_node = max(int(bh.get(node_key, 0) or 0), b_idx)
        if next_node >= node_count:
            if not was_cleared:
                clr.append(small_id)
            bh[clr_key] = clr
            cur_pos = valid_ids.index(small_id) if small_id in valid_ids else 0
            if cur_pos + 1 < len(valid_ids):
                bh[lv_key] = valid_ids[cur_pos + 1]
                bh[node_key] = 0
            else:
                bh[lv_key] = small_id
                bh[node_key] = node_count
        else:
            bh[lv_key] = small_id
            bh[node_key] = next_node
        if not was_cleared and raw_awards:
            granted.extend(_grant_awards(st, raw_awards))

    state = player_state.mutate_player(sess.uid, _mutate)

    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        ("SEND", main_res_id, proto_schema.encode_by_id(main_res_id, _shanggu_main_payload(state, is_act=is_act))),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(state))
    return packets


def _shanggu_challenge_info(sess: Any, body: bytes, is_act: bool) -> list[tuple[str, int, bytes]]:
    req_name = "Req_ShangGuChallgeAct_Info" if is_act else "Req_ShangGuChallge_Info"
    res_id = 38311 if is_act else 38306
    req = proto_schema.decode_msg(req_name, body) if body else {"small_id": _SHANGGU_DEFAULT_SMALL_ID, "battle_id": 1}
    bid = max(1, int(req.get("battle_id", 1) or 1))
    robs = _robot_entries(5)
    rk, rv = robs[min(bid - 1, len(robs) - 1)] if robs else ("1", {})
    return [
        (
            "SEND",
            res_id,
            proto_schema.encode_by_id(
                res_id,
                {
                    "battle_id": bid,
                    "emyteams": ["12011405", "12020805", "12030405"],
                    "emy_name": str(rv.get("name", "上古守卫")).replace("_", ""),
                    "emy_playerid": f"rob{rk}",
                    "emy_power": int(rv.get("capability", 80000)),
                    "emy_head": int(_robot_head_id(rv)),
                    "emy_kuang": 60100001,
                },
            ),
        )
    ]


def _handle_18301_shanggu_main(sess: Any, _body: bytes) -> list[tuple[str, int, bytes]]:
    return [("SEND", 38301, proto_schema.encode_by_id(38301, _shanggu_main_payload(player_state.load_player(sess.uid), False)))]


def _handle_18302_shanggu_play(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    return _shanggu_play(sess, body, False)


def _handle_18303_shanggu_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    return _shanggu_award(sess, body, False)


def _handle_18304_shanggu_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    return _shanggu_challenge(sess, body, False)


def _handle_18305_shanggu_boss(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_ShangGuBoss_Send", body) if body else {"type": 1}
    req_type = int(req.get("type", 1) or 1)
    state = player_state.load_player(sess.uid)
    rname = str((state.get("role") or {}).get("role_name", "本地道君")).replace("#", "").replace("_", "")
    combat = _role_combat(state)
    datas: list[dict[str, str]] = [{"key": "1", "value": f"{rname}#{combat}"}]
    for idx, (_rk, rv) in enumerate(_robot_entries(4), 2):
        rn = str(rv.get("name", f"上古修士{idx}")).replace("#", "").replace("_", "")
        rc = int(rv.get("capability", max(20000, combat - idx * 5000)) or 20000)
        datas.append({"key": str(idx), "value": f"{rn}#{rc}"})
    return [
        (
            "SEND",
            38305,
            proto_schema.encode_by_id(
                38305,
                {"type": req_type, "datas": datas, "dlc_id": int(req.get("dlc_id", 101) or 101)},
            ),
        )
    ]


def _handle_18306_shanggu_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    return _shanggu_challenge_info(sess, body, False)


def _handle_18307_shanggu_act(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_ShangGuAct_Send", body) if body else {"key": 1}
    return [("SEND", 38307, proto_schema.encode_by_id(38307, _shanggu_main_payload(player_state.load_player(sess.uid), True, req_key=int(req.get("key", 1) or 1))))]


def _handle_18308_shanggu_act_play(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    return _shanggu_play(sess, body, True)


def _handle_18309_shanggu_act_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    return _shanggu_award(sess, body, True)


def _handle_18310_shanggu_act_challenge(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    return _shanggu_challenge(sess, body, True)


def _handle_18311_shanggu_act_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    return _shanggu_challenge_info(sess, body, True)


def _shenmodao_state(state: dict[str, Any]) -> dict[str, Any]:
    sm = state.get("shenmodao")
    if not isinstance(sm, dict):
        sm = {"boss": 1, "num": 3, "endless_num": 3, "cleared": {}, "max_hurt": {}}
        state["shenmodao"] = sm
    if not isinstance(sm.get("cleared"), dict):
        sm["cleared"] = {}
    if not isinstance(sm.get("max_hurt"), dict):
        sm["max_hurt"] = {}
    sm.setdefault("num", 3)
    sm.setdefault("endless_num", 3)
    return sm


def _shenmodao_cfg_maps() -> tuple[list[int], dict[str, dict[str, Any]], dict[int, list[int]], dict[str, dict[str, Any]]]:
    dw = config_loader.get_table("devilWayConfig") or {}
    boss_map = dw.get("boss") if isinstance(dw.get("boss"), dict) else {}
    boss_ids = sorted(int(k) for k in boss_map.keys() if str(k).isdigit())
    if not boss_ids:
        boss_ids = [1000, 2000, 3000]
    dwf = config_loader.get_table("divelWayFightConfig") or {}
    stages_by_boss: dict[int, list[int]] = {bid: [] for bid in boss_ids}
    for k, row in dwf.items():
        if not str(k).isdigit() or not isinstance(row, dict):
            continue
        fid = int(row.get("first_id", 0) or 0)
        if fid in stages_by_boss:
            stages_by_boss[fid].append(int(k))
    for bid in boss_ids:
        if stages_by_boss[bid]:
            stages_by_boss[bid].sort()
        else:
            stages_by_boss[bid] = [bid + i for i in range(1, 6)]
    return boss_ids, boss_map, stages_by_boss, dwf


def _normalize_shenmodao_ids(raw_boss: int = 0, raw_pass: int = 0) -> tuple[int, int]:
    boss_ids, _, stages_by_boss, dwf = _shenmodao_cfg_maps()
    pass_id = int(raw_pass or 0)
    if pass_id > 0:
        if str(pass_id) not in dwf:
            if pass_id < 100 and boss_ids:
                pass_id = boss_ids[0] + pass_id
            elif 100 <= pass_id < 1000:
                legacy_boss = (pass_id // 100) * 1000
                if legacy_boss in stages_by_boss:
                    pass_id = legacy_boss + (pass_id % 100)
        row = dwf.get(str(pass_id)) if isinstance(dwf, dict) else None
        if isinstance(row, dict) and int(row.get("first_id", 0) or 0) > 0:
            return int(row["first_id"]), pass_id
    boss_id = int(raw_boss or 0)
    if boss_id in (1, 2, 3) and (boss_id * 1000) in boss_ids:
        boss_id *= 1000
    if boss_id not in boss_ids:
        boss_id = boss_ids[0]
    if pass_id <= 0:
        pass_id = stages_by_boss[boss_id][0]
    return boss_id, pass_id


def _shenmodao_state_pkt(state: dict[str, Any], req_type: int | None = None) -> tuple[str, int, bytes]:
    sm = _shenmodao_state(state)
    boss_ids, _, _, _ = _shenmodao_cfg_maps()
    mh = sm.get("max_hurt", {})
    parts: list[str] = []
    # 40601 item format: bossId#leftOpenTime#maxHurt; time==0 means active/open in ShenMoDaoBossItem.onTimer
    for b in boss_ids:
        parts.append(f"{b}#0#{mh.get(str(b), 0)}")
    return ("SEND", 40601, proto_schema.encode_by_id(40601, {"state": "_".join(parts)}))


def _shenmodao_list_pkt(state: dict[str, Any], boss_id: int) -> tuple[str, int, bytes]:
    sm = _shenmodao_state(state)
    norm_boss, _ = _normalize_shenmodao_ids(raw_boss=boss_id)
    _, _, stages_by_boss, _ = _shenmodao_cfg_maps()
    stage_ids = stages_by_boss.get(norm_boss) or [norm_boss + i for i in range(1, 6)]
    clr = [int(x) for x in sm["cleared"].get(str(norm_boss), []) if str(x).isdigit()]
    max_clr = max(clr, default=0)
    clr_set = set(clr)
    parts: list[str] = []
    found_next = False
    for idx, pid in enumerate(stage_ids):
        if pid in clr_set:
            st = 2
        elif not found_next and (idx == 0 or pid > max_clr):
            st = 1
            found_next = True
        else:
            st = 0
        parts.append(f"{pid}#{st}")
    mh = str(sm["max_hurt"].get(str(norm_boss), "0"))
    award_amt = len(clr) * 100
    return (
        "SEND",
        40602,
        proto_schema.encode_by_id(
            40602,
            {
                "boss": norm_boss,
                "list": "_".join(parts),
                "num": int(sm.get("num", 3)),
                "max_hurt": mh,
                "endless_num": int(sm.get("endless_num", 3)),
                "award": award_amt,
                "award_rate": str(min(100, len(clr) * 20)),
                "left_time": _seconds_until_daily_reset(),
            },
        ),
    )


def _handle_20601_shenmodao_state(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_msg("Req_ShenMoDao_State", body) if body else {"type": 1}
    req_type = int(req.get("type", 1) or 1)
    state = _load_pve_readonly_view(sess.uid)
    sm = _shenmodao_state(state)
    cur_tab = int(sm.get("tab_type", 1) or 1)
    if req_type in (1, 2) and cur_tab != req_type:
        def _mutate(st: dict[str, Any]) -> None:
            _ensure_pve_daily_reset(st)
            _shenmodao_state(st)["tab_type"] = req_type

        state = player_state.mutate_player(sess.uid, _mutate)
    return [_shenmodao_state_pkt(state, req_type)]


def _handle_20602_shenmodao_list(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20602, body) if body else {"list": 1000}
    boss_id, _ = _normalize_shenmodao_ids(raw_boss=int(req.get("list") or 1000))
    state = _load_pve_readonly_view(sess.uid)
    return [_shenmodao_list_pkt(state, boss_id)]


def _handle_20603_shenmodao_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(20603, body) if body else {"pass": 1001, "type": 1}
    raw_pass = int(req.get("pass", 1001) or 1001)
    req_type = int(req.get("type", 1) or 1)
    boss_id, pass_id = _normalize_shenmodao_ids(raw_pass=raw_pass)
    _, boss_map, _, dwf = _shenmodao_cfg_maps()
    fight_row = dwf.get(str(pass_id)) if isinstance(dwf, dict) else None
    boss_row = boss_map.get(str(boss_id)) if isinstance(boss_map, dict) else None
    state = _load_pve_readonly_view(sess.uid)
    sm_pre = _shenmodao_state(state)
    count_key = "endless_num" if req_type == 2 else "num"
    if int(sm_pre.get(count_key, 3)) <= 0:
        return [_shenmodao_list_pkt(state, boss_id), _shenmodao_state_pkt(state), *_sync_packets(state)]

    prev_clr = [int(x) for x in (sm_pre.get("cleared") or {}).get(str(boss_id), []) if str(x).isdigit()]
    is_first_clr = pass_id not in prev_clr
    sm_base_awards: list[list[int]] = []
    if isinstance(fight_row, dict):
        rw_src = fight_row.get("first_reward" if is_first_clr else "win_reward") or fight_row.get("win_reward") or []
        sm_base_awards.extend([list(x) for x in rw_src if isinstance(x, (list, tuple)) and len(x) >= 2])
    boss_idx = max(1, min(3, boss_id // 1000 if boss_id >= 1000 else boss_id))
    stage_idx = max(1, pass_id % 100)
    ct_ref_key = str(boss_idx * 10000 + min(500, stage_idx))
    ct_ref = (config_loader.get_table("campTrialExploreConfig") or {}).get(ct_ref_key) or {}
    if not sm_base_awards:
        sm_base_awards = list(ct_ref.get("award") or [[201000013, 2], [201000008, 5]])
    sm_base_awards.extend([
        [200000002, (35000 if req_type == 2 else 25000) + stage_idx * 1500],
        [200000009, (8000 if req_type == 2 else 6000) + stage_idx * 500],
    ])
    raw_awards = sm_base_awards
    base_fight_type = int((boss_row or {}).get("fight_id") or (480 + boss_idx))
    sm_fight_type = 488 if req_type == 2 else base_fight_type
    sm_lead = int(ct_ref.get("model", 0) or 0)
    sm_scale = min(1.85, (0.78 if req_type == 2 else 0.65) + stage_idx * 0.04)
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=_build_pve_enemy_squad(20600 + boss_id * 1000 + pass_id, primary_cid=sm_lead, count=5),
        fight_type=sm_fight_type,
        battle_id=sm_fight_type * 1_000_000 + pass_id,
        rname=f"神魔道{'无尽' if req_type == 2 else ''}第{pass_id}关",
        awards=raw_awards,
        enemy_scale=sm_scale,
        write_json=False,
    )
    total_left_dmg = sum(
        int(str(hv.get("value", "0_0_0")).split("_")[0])
        for hv in (fight_dict.get("hurt_value") or [])
        if str(hv.get("key", "")).isdigit() and int(hv["key"]) < 10
    )
    granted: list[tuple[int, int]] = []

    def _mutate(st: dict[str, Any]) -> None:
        _ensure_pve_daily_reset(st)
        battle_engine.record_battle_video(st, fight_dict)
        if not isinstance(st.get("shenmodao"), dict):
            st["shenmodao"] = {}
        sm = _shenmodao_state(st)
        if int(sm.get(count_key, 3)) <= 0:
            return
        sm[count_key] = int(sm.get(count_key, 3)) - 1
        sm["last_fight_type"] = req_type
        if int(fight_dict.get("result", 0)) == 1:
            clr_map = sm.get("cleared")
            if not isinstance(clr_map, dict):
                clr_map = {}
                sm["cleared"] = clr_map
            raw_clr = clr_map.get(str(boss_id))
            clr_list = [int(x) for x in (raw_clr if isinstance(raw_clr, list) else []) if str(x).isdigit()]
            if pass_id not in clr_list:
                clr_list.append(pass_id)
            clr_map[str(boss_id)] = clr_list[-200:]
            granted.extend(_grant_awards(st, raw_awards))
        mh_map = sm.get("max_hurt")
        if not isinstance(mh_map, dict):
            mh_map = {}
            sm["max_hurt"] = mh_map
        try:
            prev_mh = int(mh_map.get(str(boss_id), 0) or 0)
        except (TypeError, ValueError):
            prev_mh = 0
        mh_map[str(boss_id)] = str(max(prev_mh, total_left_dmg))

    new_state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
        _shenmodao_list_pkt(new_state, boss_id),
        _shenmodao_state_pkt(new_state),
    ]
    if granted:
        packets.extend(handlers.push_award_and_sync(new_state, granted, award_type=1))
    else:
        packets.extend(_sync_packets(new_state))
    return packets


def register(handlers_dict: dict[int, Any]) -> None:
    """Register all PvE subsystem handlers into ``handlers_dict``."""
    global _PREV_10504_HANDLER, _PREV_10505_HANDLER
    if 10504 in handlers_dict and handlers_dict[10504] is not _handle_10504_strike_fight_ext:
        _PREV_10504_HANDLER = handlers_dict[10504]
    if 10505 in handlers_dict and handlers_dict[10505] is not _handle_10505_strike_next:
        _PREV_10505_HANDLER = handlers_dict[10505]

    handlers_dict.update(
        {
            # Adventure ext (105xx)
            10501: _handle_10501_strike_info,
            10502: _handle_10502_guaji_pickup,
            10503: _handle_10503_strike_fast,
            10504: _handle_10504_strike_fight_ext,
            10505: _handle_10505_strike_next,
            10506: _handle_10506_send_info,
            10507: _handle_10507_send_task,
            10508: _handle_10508_send_get,
            10509: _handle_10509_send_refresh,
            10510: _handle_10510_passvideo_info,
            10512: _handle_10512_passaward_info,
            10513: _handle_10513_passaward_get,
            10514: _handle_10514_onlineaward_get,
            10515: _handle_10515_onlineaward_level,
            10516: _handle_10516_send_get_all,
            10517: _handle_10517_send_auto,
            # Daily FB (109xx)
            10901: _handle_10901_dayfb_info,
            10902: _handle_10902_dayfb_challenge,
            10903: _handle_10903_dayfb_fs_info,
            10904: _handle_10904_dayfb_fs_challenge,
            10905: _handle_10905_dayfb_all_sweep,
            10906: _handle_10906_dayfb_state_get,
            # Tower (116xx)
            11601: _handle_11601_tower_info,
            11602: _handle_11602_tower_rank,
            11603: _handle_11603_tower_bylevel,
            11604: _handle_11604_tower_challenge,
            11605: _handle_11605_tower_buy,
            11606: _handle_11606_tower_award,
            # Violence (121xx)
            12101: _handle_12101_baopower_info,
            12102: _handle_12102_baoranks_info,
            12103: _handle_12103_baoli_challenge,
            12104: _handle_12104_baoli_zhiy,
            12105: _handle_12105_baolizy_doing,
            12106: _handle_12106_baoli_friaward,
            12107: _handle_12107_baoli_buff,
            12108: _handle_12108_baoli_selbuff,
            12109: _handle_12109_new_baoli_info,
            12110: _handle_12110_new_baoli_challenge,
            12111: _handle_12111_new_baoli_buy,
            # Camp Story (129xx)
            12901: _handle_12901_camp_story_info,
            12902: _handle_12902_camp_story_rank,
            12903: _handle_12903_camp_story_buy,
            12904: _handle_12904_camp_story_details,
            12905: _handle_12905_camp_story_challenge,
            # Team FB & XL Trial (137xx)
            13701: _handle_13701_team_fb_info,
            13702: _handle_13702_team_fb_level,
            13703: _handle_13703_team_fb_action,
            13704: _handle_13704_team_fb_fight,
            13705: _handle_13705_team_fb_lineup,
            13706: _handle_13706_team_fb_chat,
            13707: _handle_13707_xl_trial_info,
            13708: _handle_13708_xl_trial_target,
            # Team Tower (138xx)
            13801: _handle_13801_team_pt_layer,
            13802: _handle_13802_team_pt_info,
            13803: _handle_13803_team_pt_pass,
            13804: _handle_13804_team_pt_acts,
            13805: _handle_13805_team_pt_fight,
            13806: _handle_13806_team_pt_lineup,
            13807: _handle_13807_team_pt_chat,
            13808: _handle_13808_team_pt_buy,
            13813: _handle_13813_team_pt_test,
            # JingWu & DaoGuan Bulk (139xx)
            13901: _handle_13901_jingwu_toubao,
            13902: _handle_13902_jingwu_duanguan,
            13903: _handle_13903_jingwu_hastou,
            13904: _handle_13904_jingwu_challenge,
            13905: _handle_13905_jingwu_shenshop,
            13906: _handle_13906_jingwu_rank,
            13907: _handle_13907_jingwu_use,
            13908: _handle_13908_jingwu_xuan_one,
            13909: _handle_13909_jingwu_buy,
            13910: _handle_13910_daoguan_bulk_buy,
            13911: _handle_13911_daoguan_bulk_choose,
            # Train (140xx)
            14001: _handle_14001_train_info,
            14002: _handle_14002_train_challenge,
            # Boss Attack (141xx) & Black Hand (142xx)
            14101: _handle_14101_boss_attack_info,
            14102: _handle_14102_boss_attack_rob,
            14103: _handle_14103_boss_attack_challenge,
            14201: _handle_14201_black_hand_info,
            14202: _handle_14202_black_hand_chapter,
            14203: _handle_14203_black_hand_buy,
            14204: _handle_14204_black_hand_award,
            14205: _handle_14205_black_hand_get,
            14206: _handle_14206_black_hand_challenge,
            14207: _handle_14207_black_hand_red,
            # Camp Trail (143xx)
            14301: _handle_14301_camp_trail_info,
            14302: _handle_14302_camp_trail_camp,
            14303: _handle_14303_camp_trail_award,
            14304: _handle_14304_camp_trail_get,
            14305: _handle_14305_camp_trail_layer,
            14306: _handle_14306_camp_trail_challenge,
            # XLianCam (152xx - excluding 15209 registered elsewhere)
            15201: _handle_15201_xliancam_data,
            15202: _handle_15202_xliancam_doing,
            15203: _handle_15203_xliancam_ge_doing,
            # ShenWei (161xx)
            16101: _handle_16101_shenwei_info,
            16102: _handle_16102_shenwei_challenge,
            # Mist OneKey (16614~16615)
            16614: _handle_16614_mist_onekey_search,
            16615: _handle_16615_mist_onekey_sweeping,
            # ShangGu (183xx)
            18301: _handle_18301_shanggu_main,
            18302: _handle_18302_shanggu_play,
            18303: _handle_18303_shanggu_award,
            18304: _handle_18304_shanggu_challenge,
            18305: _handle_18305_shanggu_boss,
            18306: _handle_18306_shanggu_info,
            18307: _handle_18307_shanggu_act,
            18308: _handle_18308_shanggu_act_play,
            18309: _handle_18309_shanggu_act_award,
            18310: _handle_18310_shanggu_act_challenge,
            18311: _handle_18311_shanggu_act_info,
            # Holy Beast & Bloodline (199xx)
            19901: _handle_19901_holybeast_operate,
            19902: _handle_19902_holybeast_team_save,
            19903: _handle_19903_holybeast_blood_up,
            19904: _handle_19904_holybeast_blood_compose,
            19905: _handle_19905_holybeast_blood_skill,
            19906: _handle_19906_holybeast_blood_compose_onekey,
            # ShenMoDao (206xx)
            20601: _handle_20601_shenmodao_state,
            20602: _handle_20602_shenmodao_list,
            20603: _handle_20603_shenmodao_fight,
        }
    )
