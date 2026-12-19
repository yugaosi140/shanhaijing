"""Recruit (gacha) and partner evolution handlers for 山海经 mock server."""

from __future__ import annotations

import os
import random
import sys
import time
from typing import Any

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_MOCK_DIR = os.path.dirname(_THIS_DIR)
if _MOCK_DIR not in sys.path:
    sys.path.insert(0, _MOCK_DIR)

import battle_engine
import config_loader
import handlers
import player_state
import proto_schema

# Free pull cooldowns (seconds) for normal/advanced recruit pools
_FREE_COOLDOWNS: dict[int, int] = {
    1: 86400,  # 赤金孵化 (24h)
    2: 43200,  # 青羽孵化 (12h)
}

_POOL_KEYS: tuple[int, ...] = (1, 2, 3)


def _safe_int(val: Any, default: int = 0) -> int:
    if val is None or isinstance(val, bool):
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _ensure_recruit_dict(state: dict[str, Any]) -> dict[str, Any]:
    rec = state.get("recruit")
    if not isinstance(rec, dict):
        rec = {}
        state["recruit"] = rec
    return rec


def _get_recruit_cfg() -> dict[str, Any]:
    raw = config_loader.get_table("recruitConfig")
    if "101" in raw and isinstance(raw["101"], dict):
        return raw["101"]
    return raw


def _get_pool_subcfg(pool_type: int, pull_num: int) -> dict[str, Any]:
    rc = _get_recruit_cfg()
    pool_cfg = rc.get(str(pool_type), {})
    if not isinstance(pool_cfg, dict):
        return {}
    if pool_type == 4:
        return pool_cfg
    sub_key = "10" if int(pull_num) >= 10 else "1"
    sub = pool_cfg.get(sub_key)
    if isinstance(sub, dict):
        return sub
    return pool_cfg.get("1", {}) if isinstance(pool_cfg.get("1"), dict) else {}


def _remaining_free_sec(rec: dict[str, Any], pool_type: int, now: int) -> int:
    if pool_type not in _FREE_COOLDOWNS or not isinstance(rec, dict):
        return 0
    free_ts = rec.get("free_ts")
    if not isinstance(free_ts, dict):
        return 0
    next_ts = _safe_int(free_ts.get(str(pool_type), 0), 0)
    return max(0, next_ts - now)


def _roll_theme_2026_pull(trow: dict[str, Any], tr: dict[str, Any], partner_cfg: dict[str, Any]) -> int:
    """One draw from a 2026 official limited-hatch row (90101xx), with its own pity."""

    def pair(a_key: str, w_key: str) -> list[tuple[int, int]]:
        aw, wt = trow.get(a_key), trow.get(w_key)
        if not isinstance(aw, (list, tuple)) or not isinstance(wt, (list, tuple)):
            return []
        return [(int(c), int(w)) for c, w in zip(aw, wt) if str(c) in partner_cfg and int(w) > 0]

    usual = pair("usual_award", "usual_prob")
    if not usual:
        raise ValueError("2026 activity has no valid weighted partner pool")
    upn = max(1, int(trow.get("mustbe_number") or 150))
    up_cfg = [int(x) for x in (trow.get("mustbe_award") or []) if str(x) in partner_cfg]
    left = max(1, int(tr.get("up_num") or upn))
    g5_setting = trow.get("guaranteed_5")
    g5_pity = max(1, int(g5_setting if isinstance(g5_setting, (int, str)) and str(g5_setting).isdigit() else upn))
    g5_ceil = min(upn, g5_pity)
    if left <= 1:
        cid = random.choices(up_cfg or [c for c, _ in usual], weights=[int(x) for x in (trow.get("mustbe_prob") or [1]) * (1 if up_cfg else len(usual))], k=1)[0]
    elif left - 1 <= g5_ceil or tr.get("pity5", 0) + 1 >= g5_ceil:
        pool = pair("guaranteed_5_award", "guaranteed_5_prob") or usual
        cid = random.choices([c for c, _ in pool], weights=[w for _, w in pool], k=1)[0]
    elif tr.get("pity4", 0) + 1 >= max(1, int(trow.get("guaranteed_4") or 10)):
        pool = pair("guaranteed_4_award", "guaranteed_4_prob") or usual
        cid = random.choices([c for c, _ in pool], weights=[w for _, w in pool], k=1)[0]
    else:
        cid = random.choices([c for c, _ in usual], weights=[w for _, w in usual], k=1)[0]
    tr["up_num"] = upn if cid in up_cfg else max(1, left - 1)
    tr["pity5"] = 0 if (cid in up_cfg or cid in {c for c,_ in pair("guaranteed_5_award", "guaranteed_5_prob")}) else min(g5_ceil, tr.get("pity5", 0) + 1)
    tr["pity4"] = 0 if int((partner_cfg.get(str(cid)) or {}).get("quality", 3) or 3) >= 4 else min(9, tr.get("pity4", 0) + 1)
    return int(cid)


def _weighted_choice(
    awards: list[int],
    weights: list[int],
    partner_cfg: dict[str, Any],
    wish_cids: set[int] | None = None,
    *,
    is_five_star_pool: bool = False,
    exact_weights: bool = False,
) -> int:
    valid_pairs: list[tuple[int, int]] = []
    wish_set = wish_cids or set()
    # Guard against config tables (e.g. pool 9022101) where guaranteed_5_prob accidentally stores CIDs (~120xxxxx)
    norm_weights: list[int] = []
    for idx, cid in enumerate(awards):
        raw_w = int(weights[idx]) if idx < len(weights) else 100
        if raw_w >= 10_000_000 and str(raw_w) in partner_cfg:
            raw_w = 100
        norm_weights.append(max(0, raw_w))

    for idx, cid in enumerate(awards):
        w = norm_weights[idx]
        cid_int = int(cid)
        if w > 0 and str(cid_int) in partner_cfg:
            valid_pairs.append((cid_int, w))

    if not valid_pairs:
        fallback = [
            int(k)
            for k, row in partner_cfg.items()
            if int(row.get("quality", 0)) in (3, 4, 5)
            and row.get("atk_id")
            and row.get("skin_id")
            and not k.startswith("120000")
        ]
        return random.choice(fallback) if fallback else 12010203

    # Wishlist UP rate: in 5-star pools (or when wish targets are present), boost wish targets
    # to a real ~45% combined UP share so setting wishlist noticeably increases target drop rate!
    if wish_set and not exact_weights:
        present_wish = {c for c, _ in valid_pairs if c in wish_set}
        # In 5-star pools, also allow valid 5-star wish targets from partnerConfig even if not in base 40-list
        if is_five_star_pool and not present_wish:
            extra_wish = [
                c for c in sorted(wish_set)
                if str(c) in partner_cfg and int((partner_cfg[str(c)] or {}).get("quality", 0) or 0) >= 5
            ]
            if extra_wish:
                avg_w = max(100, sum(w for _, w in valid_pairs) // max(1, len(valid_pairs)))
                for wc in extra_wish:
                    valid_pairs.append((wc, avg_w))
                    present_wish.add(wc)
        if present_wish:
            other_total = sum(w for c, w in valid_pairs if c not in present_wish)
            if is_five_star_pool and other_total > 0:
                # 45% UP share across wish targets (total_wish / (other + total_wish) ~= 0.45)
                target_each = max(1, int(round((other_total * 0.82) / len(present_wish))))
                valid_pairs = [
                    (c, max(w * 5, target_each) if c in present_wish else w)
                    for c, w in valid_pairs
                ]
            else:
                valid_pairs = [
                    (c, max(w, w * 8) if c in present_wish else w)
                    for c, w in valid_pairs
                ]

    cids, probs = zip(*valid_pairs)
    return int(random.choices(cids, weights=probs, k=1)[0])


def _roll_single_partner(
    pool_type: int,
    sub_cfg: dict[str, Any],
    rec: dict[str, Any],
    partner_cfg: dict[str, Any],
    wish_cids: set[int] | None = None,
    exact_weights: bool = False,
) -> int:
    # Pool 1 and theme/UP pools with guaranteed_5_award support pity counters & wish UP guarantee
    if pool_type == 1 or sub_cfg.get("guaranteed_5_award"):
        is_theme = pool_type != 1
        if is_theme:
            tp = rec.get("theme_pity")
            if not isinstance(tp, dict):
                tp = {}
                rec["theme_pity"] = tp
            pity_bucket = tp.get(str(pool_type))
            if not isinstance(pity_bucket, dict):
                pity_bucket = {"pity_5": 0, "pity_4": 0, "miss_up": 0}
                tp[str(pool_type)] = pity_bucket
        else:
            pity_bucket = rec
        pity_5 = _safe_int(pity_bucket.get("pity_5", 0), 0) + 1
        pity_4 = _safe_int(pity_bucket.get("pity_4", 0), 0) + 1
        g5_thresh = _safe_int(sub_cfg.get("guaranteed_5", 28), 28) or 28
        g4_thresh = _safe_int(sub_cfg.get("guaranteed_4", 9), 9) or 9

        if pool_type == 1 and not rec.get("first_pool1_done"):
            rec["first_pool1_done"] = True
            first_cid = int((sub_cfg.get("first") or {}).get("default", 12010404))
            if str(first_cid) in partner_cfg:
                pity_bucket["pity_5"] = pity_5
                pity_bucket["pity_4"] = 0
                return first_cid

        if pity_5 >= g5_thresh and sub_cfg.get("guaranteed_5_award"):
            g5_pool = [int(x) for x in sub_cfg["guaranteed_5_award"]]
            wish_g5 = [c for c in g5_pool if wish_cids and c in wish_cids and str(c) in partner_cfg]
            if not wish_g5 and wish_cids:
                wish_g5 = [
                    c for c in sorted(wish_cids)
                    if str(c) in partner_cfg and int((partner_cfg[str(c)] or {}).get("quality", 0) or 0) >= 5
                ]
            if wish_g5 and _safe_int(pity_bucket.get("miss_up", 0), 0) >= 1:
                cid = random.choice(wish_g5)
            else:
                cid = _weighted_choice(
                    sub_cfg["guaranteed_5_award"],
                    sub_cfg.get("guaranteed_5_prob", []),
                    partner_cfg,
                    wish_cids,
                    is_five_star_pool=True,
                    exact_weights=exact_weights,
                )
            pity_bucket["pity_5"] = 0
            pity_bucket["pity_4"] = 0
            if wish_cids:
                pity_bucket["miss_up"] = 0 if cid in wish_cids else _safe_int(pity_bucket.get("miss_up", 0), 0) + 1
            return cid

        if pity_4 >= g4_thresh and sub_cfg.get("guaranteed_4_award"):
            cid = _weighted_choice(
                sub_cfg["guaranteed_4_award"],
                sub_cfg.get("guaranteed_4_prob", []),
                partner_cfg,
                wish_cids,
                exact_weights=exact_weights,
            )
            pity_bucket["pity_5"] = pity_5
            pity_bucket["pity_4"] = 0
            return cid

        cid = _weighted_choice(
            sub_cfg.get("award", []),
            sub_cfg.get("prob", []),
            partner_cfg,
            wish_cids,
            exact_weights=exact_weights,
        )
        qual = int((partner_cfg.get(str(cid)) or {}).get("quality", 3))
        if qual >= 5:
            pity_bucket["pity_5"] = 0
            if wish_cids:
                pity_bucket["miss_up"] = 0 if cid in wish_cids else _safe_int(pity_bucket.get("miss_up", 0), 0) + 1
        else:
            pity_bucket["pity_5"] = pity_5
        pity_bucket["pity_4"] = 0 if qual >= 4 else pity_4
        return cid

    return _weighted_choice(
        sub_cfg.get("award", []),
        sub_cfg.get("prob", []),
        partner_cfg,
        wish_cids,
        is_five_star_pool=(pool_type == 4),
        exact_weights=exact_weights,
    )


def _charge_recruit_cost(
    state: dict[str, Any],
    rec: dict[str, Any],
    pool_type: int,
    pull_num: int,
    sub_cfg: dict[str, Any],
    now: int,
) -> tuple[bool, bool]:
    """Deduct recruit cost or free pull. Returns (ok, used_bag_item)."""
    if pool_type == 4:
        unit_pts = _safe_int(sub_cfg.get("integral_cost", 1000), 1000) or 1000
        need_pts = unit_pts * pull_num
        cur_pts = _safe_int(rec.get("points", 0), 0)
        if cur_pts < need_pts:
            return False, False
        rec["points"] = cur_pts - need_pts
        return True, False

    if pull_num == 1 and pool_type in _FREE_COOLDOWNS:
        if _remaining_free_sec(rec, pool_type, now) == 0:
            free_ts = rec.get("free_ts")
            if not isinstance(free_ts, dict):
                free_ts = {}
                rec["free_ts"] = free_ts
            free_ts[str(pool_type)] = now + _FREE_COOLDOWNS[pool_type]
            return True, False

    cost = sub_cfg.get("cost") or []
    if len(cost) >= 2:
        cost_cid = int(cost[0])
        base_num = max(1, int(sub_cfg.get("recruit", 1) or 1))
        cost_amt = (int(cost[1]) * pull_num + base_num - 1) // base_num
        if str(cost_cid).startswith("200"):
            if player_state.modify_currency(state, cost_cid, -cost_amt):
                return True, False
        else:
            if player_state.consume_item(state, cid=cost_cid, count=cost_amt):
                return True, True

    diamond_cost = sub_cfg.get("diamond_cost") or []
    if len(diamond_cost) >= 2:
        d_cid = int(diamond_cost[0])
        base_num = max(1, int(sub_cfg.get("recruit", 1) or 1))
        d_amt = (int(diamond_cost[1]) * pull_num + base_num - 1) // base_num
        if player_state.modify_currency(state, d_cid, -d_amt):
            return True, False

    return False, False


def _handle_10601_recruit_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10601, body) if body else {}
    act_id = _safe_int(req.get("act_id", 0), 0)
    state = player_state.load_player(sess.uid)
    rec = state.get("recruit")
    if not isinstance(rec, dict):
        rec = {}
    tr = state.get("theme_recruit")
    if not isinstance(tr, dict):
        tr = {}
    now = int(time.time())

    time_list = [(str(p), _remaining_free_sec(rec, p, now)) for p in _POOL_KEYS]
    if act_id > 1000:
        tp = rec.get("theme_pity") if isinstance(rec.get("theme_pity"), dict) else {}
        t_bucket = tp.get(str(act_id)) if isinstance(tp.get(str(act_id)), dict) else {}
        act_sub = _get_pool_subcfg(act_id, 1)
        g5_thresh = _safe_int(act_sub.get("guaranteed_5", 28), 28) or 28
        pity_5 = _safe_int(t_bucket.get("pity_5", 0), 0)
    else:
        pool1_sub = _get_pool_subcfg(1, 1)
        g5_thresh = _safe_int(pool1_sub.get("guaranteed_5", 28), 28) or 28
        pity_5 = _safe_int(rec.get("pity_5", 0), 0)
    need_num = max(1, g5_thresh - pity_5)
    wish_by_theme = tr.get("wish_by_theme") if isinstance(tr.get("wish_by_theme"), dict) else {}
    if act_id > 1000:
        wish_src = wish_by_theme.get(str(act_id))
        if wish_src is None:
            wish_src = tr.get("wish_cids") if tr.get("theme_id") == act_id else []
    else:
        wish_src = rec.get("wish_list") or tr.get("wish_cids") or []
    if not isinstance(wish_src, list):
        wish_src = []

    res = proto_schema.encode_by_id(
        30601,
        {
            "point": _safe_int(rec.get("points", 0), 0),
            "time_list": time_list,
            "xlpoint": _safe_int(rec.get("xlpoint", 0), 0),
            "cid_list": ",".join(str(x) for x in wish_src),
            "cycle_num": _safe_int(rec.get("cycle_num", 1), 1),
            "resttime_list": [],
            "need_num": need_num,
        },
    )
    return [("SEND", 30601, res)]


def _handle_10602_recruit_get(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10602, body) if body else {}
    pool_type = int(req.get("type", 1) or 1)
    raw_num = int(req.get("num", 1) if "num" in req and req.get("num") is not None else 1)
    pull_num = min(100, raw_num) if raw_num > 0 else 0
    check_flag = int(req.get("check", 0) or 0)
    now = int(time.time())

    sub_cfg = _get_pool_subcfg(pool_type, max(1, pull_num))
    if pull_num <= 0:
        state_ro = player_state.load_player(sess.uid)
        rec_ro = state_ro.get("recruit") if isinstance(state_ro.get("recruit"), dict) else {}
        g5_ro = (_safe_int(sub_cfg.get("guaranteed_5", 28), 28) or 28) if pool_type == 1 else 28
        need_ro = max(1, g5_ro - _safe_int(rec_ro.get("pity_5", 0), 0))
        res_bad = proto_schema.encode_by_id(
            30602,
            {
                "type": pool_type,
                "result_list": [],
                "last_time": _remaining_free_sec(rec_ro, pool_type, now),
                "point": _safe_int(rec_ro.get("points", 0), 0),
                "resttime": 0,
                "first": 1 if rec_ro.get("first_pool1_done") else 0,
                "need_num": need_ro,
            },
        )
        return [("SEND", 30602, res_bad)]
    partner_cfg = config_loader.get_table("partnerConfig")
    result_cids: list[int] = []
    meta: dict[str, Any] = {"ok": False, "used_bag": False}

    def _mutate(state: dict[str, Any]) -> None:
        if pull_num <= 0:
            return
        rec = _ensure_recruit_dict(state)
        ok, used_bag = _charge_recruit_cost(state, rec, pool_type, pull_num, sub_cfg, now)
        if not ok:
            return
        meta["ok"] = True
        meta["used_bag"] = used_bag
        meta["had_first"] = bool(rec.get("first_pool1_done"))
        if check_flag:
            rec["check_flag"] = check_flag

        tr = state.get("theme_recruit") if isinstance(state.get("theme_recruit"), dict) else {}
        wish_by_theme = tr.get("wish_by_theme") if isinstance(tr.get("wish_by_theme"), dict) else {}
        if pool_type > 1000:
            raw_wish = wish_by_theme.get(str(pool_type))
            if raw_wish is None:
                raw_wish = tr.get("wish_cids") if tr.get("theme_id") == pool_type else []
        else:
            tr_w = tr.get("wish_cids") if isinstance(tr.get("wish_cids"), list) else []
            rec_w = rec.get("wish_list") if isinstance(rec.get("wish_list"), list) else []
            raw_wish = list(tr_w) + list(rec_w)
        wish_cids = {
            int(x)
            for x in (raw_wish if isinstance(raw_wish, list) else [])
            if str(x).strip().isdigit()
        }

        raw_recs = rec.get("records")
        records = list(raw_recs) if isinstance(raw_recs, list) else []
        for _i in range(pull_num):
            cid = _roll_single_partner(pool_type, sub_cfg, rec, partner_cfg, wish_cids)
            player_state.add_partner(state, cid, level=1, star=0)
            result_cids.append(cid)
            records.append({"cid": cid, "pool": pool_type, "ts": now})
        rec["records"] = records[-50:]

        if pool_type != 4:
            cfg_integral = _safe_int(sub_cfg.get("integral", 0), 0)
            if cfg_integral > 0:
                base_num = max(1, _safe_int(sub_cfg.get("recruit", 1), 1))
                pts = max(1, (cfg_integral * pull_num) // base_num)
                rec["points"] = _safe_int(rec.get("points", 0), 0) + pts
            elif pool_type == 1 or pool_type > 1000:
                # Fallback alignment for 赤金/高级招募积分 (20 pts/pull, aligned with 9011001)
                rec["points"] = _safe_int(rec.get("points", 0), 0) + 20 * pull_num
            if pool_type == 1 or pool_type > 1000:
                rec["chijin_pulls"] = _safe_int(rec.get("chijin_pulls", 0), 0) + pull_num
        rec["total_pulls"] = _safe_int(rec.get("total_pulls", 0), 0) + pull_num
        player_state.sync_partner_haveall(state)
        player_state.recompute_all_powers(state, include_talents_poten=True)
        player_state.ensure_tasks_daily_reset(state)
        tasks_obj = state.get("tasks")
        if not isinstance(tasks_obj, dict):
            tasks_obj = {}
            state["tasks"] = tasks_obj
        dp = tasks_obj.get("daily_progress")
        if not isinstance(dp, dict):
            dp = {}
            tasks_obj["daily_progress"] = dp
        dp["recruit"] = _safe_int(dp.get("recruit", 0), 0) + pull_num
        dp["4"] = _safe_int(dp.get("4", 0), 0) + pull_num

    state = player_state.mutate_player(sess.uid, _mutate)
    rec = state.get("recruit") if isinstance(state.get("recruit"), dict) else {}
    last_time = _remaining_free_sec(rec, pool_type, now)
    if pool_type != 1 and sub_cfg.get("guaranteed_5_award"):
        tp = rec.get("theme_pity") if isinstance(rec.get("theme_pity"), dict) else {}
        t_bucket = tp.get(str(pool_type)) if isinstance(tp.get(str(pool_type)), dict) else {}
        g5_thresh = _safe_int(sub_cfg.get("guaranteed_5", 28), 28) or 28
        cur_pity_5 = _safe_int(t_bucket.get("pity_5", 0), 0)
    else:
        g5_thresh = (_safe_int(sub_cfg.get("guaranteed_5", 28), 28) or 28) if pool_type == 1 else 28
        cur_pity_5 = _safe_int(rec.get("pity_5", 0), 0)
    need_num = max(1, g5_thresh - cur_pity_5)

    if not meta["ok"]:
        res = proto_schema.encode_by_id(
            30602,
            {
                "type": pool_type,
                "result_list": [],
                "last_time": last_time,
                "point": _safe_int(rec.get("points", 0), 0),
                "resttime": 0,
                "first": 1 if rec.get("first_pool1_done") else 0,
                "need_num": need_num,
            },
        )
        return [("SEND", 30602, res)]

    res = proto_schema.encode_by_id(
        30602,
        {
            "type": pool_type,
            "result_list": result_cids,
            "last_time": last_time,
            "point": _safe_int(rec.get("points", 0), 0),
            "resttime": 0,
            "first": 1 if rec.get("first_pool1_done") else 0,
            "need_num": need_num,
        },
    )
    awards = [(cid, 1) for cid in result_cids]
    packets: list[tuple[str, int, bytes]] = []
    packets.extend(handlers.push_full_sync(state, kind="PUSH"))
    packets.append(("SEND", 30602, res))
    cid_list = [{"key": str(cid), "value": "1"} for cid in result_cids]
    packets.append(("PUSH", 50006, proto_schema.encode_by_id(50006, {"cid_list": cid_list, "type": 1})))
    # Push updated 30601 recruit info so altar pity counter, hatching points & free countdown sync immediately
    time_list_sync = [(str(p), _remaining_free_sec(rec, p, now)) for p in _POOL_KEYS]
    tr_sync = state.get("theme_recruit") if isinstance(state.get("theme_recruit"), dict) else {}
    wish_sync = rec.get("wish_list") or tr_sync.get("wish_cids") or []
    if not isinstance(wish_sync, list):
        wish_sync = []
    packets.append(
        (
            "PUSH",
            30601,
            proto_schema.encode_by_id(
                30601,
                {
                    "point": _safe_int(rec.get("points", 0), 0),
                    "time_list": time_list_sync,
                    "xlpoint": _safe_int(rec.get("xlpoint", 0), 0),
                    "cid_list": ",".join(str(x) for x in wish_sync),
                    "cycle_num": _safe_int(rec.get("cycle_num", 1), 1),
                    "resttime_list": [],
                    "need_num": need_num,
                },
            ),
        )
    )
    return packets


def _handle_10603_jinhua_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10603, body) if body else {}
    p_uid = str(req.get("uid", ""))
    state = player_state.load_player(sess.uid)
    jinhua = state.get("partner_jinhua") or {}
    lists = [str(x) for x in (jinhua.get(p_uid) or [])]
    return [("SEND", 30603, proto_schema.encode_by_id(30603, {"lists": lists, "uid": p_uid}))]


def _handle_10604_jinhua_act(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10604, body) if body else {}
    p_uid = str(req.get("uid", ""))
    point_id = int(req.get("point_id", 0) or 0)
    sac_uids_raw = str(req.get("uids", "") or "")

    def _mutate(state: dict[str, Any]) -> None:
        partners_by_uid = {str(p.get("uid", "")): p for p in state.get("partners", [])}
        if p_uid not in partners_by_uid:
            return
        if point_id <= 0 or point_id > 500:
            return
        jinhua = state.setdefault("partner_jinhua", {})
        pts = [str(x) for x in (jinhua.get(p_uid) or [])]
        if str(point_id) not in pts and len(pts) < 50:
            pts.append(str(point_id))
        jinhua[p_uid] = pts
        deployed: set[str] = set()
        for team in (state.get("teams") or {}).values():
            if not isinstance(team, dict):
                continue
            for entry in team.get("form_list") or []:
                uid_val = str(
                    entry.get("value", "")
                    if isinstance(entry, dict)
                    else (entry[1] if isinstance(entry, (list, tuple)) and len(entry) > 1 else "")
                )
                if uid_val and uid_val != "0":
                    deployed.add(uid_val)
        for sac_uid in [u.strip() for u in sac_uids_raw.split("#") if u.strip()]:
            if sac_uid == p_uid or len(state.get("partners", [])) <= 1:
                continue
            sac_p = partners_by_uid.get(sac_uid)
            if sac_p is None:
                continue
            if int(sac_p.get("is_team", 0) or 0) != 0 or int(sac_p.get("is_lock", 0) or 0) != 0 or sac_uid in deployed:
                continue
            player_state.remove_partner(state, sac_uid)
            partners_by_uid.pop(sac_uid, None)
        player_state.recompute_all_powers(state, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    return [
        ("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": state.get("partners", [])})),
        ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(state)})),
        ("SEND", 30604, proto_schema.encode_by_id(30604, {"uid": p_uid, "point_id": point_id})),
    ]


def _handle_10605_jinhua_rest(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10605, body) if body else {}
    p_uid = str(req.get("uid", ""))
    leve_num = int(req.get("leve_num", 0) or 0)

    def _mutate(state: dict[str, Any]) -> None:
        jinhua = state.setdefault("partner_jinhua", {})
        pts = list(jinhua.get(p_uid) or [])
        if leve_num > 1 and len(pts) >= leve_num:
            jinhua[p_uid] = pts[: leve_num - 1]
        else:
            jinhua[p_uid] = []
        player_state.recompute_all_powers(state, include_talents_poten=True)

    state = player_state.mutate_player(sess.uid, _mutate)
    lists = [str(x) for x in ((state.get("partner_jinhua") or {}).get(p_uid) or [])]
    return [
        ("PUSH", 30603, proto_schema.encode_by_id(30603, {"lists": lists, "uid": p_uid})),
        ("PUSH", 50004, proto_schema.encode_by_id(50004, {"partner_list": state.get("partners", [])})),
        ("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(state)})),
    ]


def _handle_10606_recruit_tip10(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(10606, body) if body else {}
    req_type = int(req.get("type", 0) or 0)

    def _mutate(state: dict[str, Any]) -> None:
        rec = state.setdefault("recruit", {})
        if req_type in (1, 2):
            rec["tip10"] = 1 if req_type == 1 else 0

    state = player_state.mutate_player(sess.uid, _mutate)
    tip_state = int((state.get("recruit") or {}).get("tip10", 0))
    return [("SEND", 30606, proto_schema.encode_by_id(30606, {"state": tip_state}))]


def _parse_wish_cids(raw: str) -> list[int]:
    out: list[int] = []
    for tok in str(raw or "").replace(",", "_").replace("#", "_").split("_"):
        s = tok.strip()
        if s.isdigit() and int(s) > 0:
            out.append(int(s))
    return out


def _handle_11118_act_partner_form(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11118, body) if body else {}
    act_id = int(req.get("act_id", 0) or 0)
    state = player_state.load_player(sess.uid)
    team = (state.get("teams") or {}).get("1") or {}
    form_list = [
        (str(e.get("key", "")), str(e.get("value", "")))
        for e in (team.get("form_list") or [])
        if isinstance(e, dict)
    ]
    res = proto_schema.encode_by_id(
        31118,
        {
            "act_id": act_id,
            "form": {
                "form_id": int(team.get("form_id", 1) or 1),
                "form_list": form_list,
                "combat": int(team.get("combat", 0) or 0),
                "jialiid": int(team.get("jialiid", 0) or 0),
            },
        },
    )
    return [("SEND", 31118, res)]


def _handle_11119_wufu_hecheng(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11119, body) if body else {}
    act_id = int(req.get("id", 0) or 0)
    awards = [(200000003, 200), (203000002, 2)]
    meta: dict[str, bool] = {"ok": False}

    def _mutate(state: dict[str, Any]) -> None:
        if act_id <= 0:
            return
        tr = state.setdefault("theme_recruit", {"theme_id": 0, "wish_cids": [], "box_opened": []})
        opened = list(tr.get("box_opened") or [])
        key = f"wufu_{act_id}"
        if key in opened or sum(1 for x in opened if str(x).startswith("wufu_")) >= 5:
            return
        opened.append(key)
        tr["box_opened"] = opened
        for cid, cnt in awards:
            player_state._add_award_to_state(state, cid, cnt)
        meta["ok"] = True

    state = player_state.mutate_player(sess.uid, _mutate)
    res = proto_schema.encode_by_id(
        31119,
        {"infos": [("state", "1")], "id": act_id, "success": 1 if meta["ok"] else 0},
    )
    if not meta["ok"]:
        return [("SEND", 31119, res)]
    packets: list[tuple[str, int, bytes]] = []
    packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    packets.append(("SEND", 31119, res))
    return packets


def _handle_11120_chose_theme(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11120, body) if body else {}
    act_id = int(req.get("id", 0) or 0)
    infos = req.get("infos") or []
    res_infos: list[tuple[str, str]] = []
    parsed_cids: list[int] = []
    parsed_theme_vals: list[str] = []
    for entry in infos:
        if isinstance(entry, dict):
            k = str(entry.get("key", ""))
            v = str(entry.get("value", ""))
        else:
            k, v = str(entry[0]), str(entry[1])
        res_infos.append((k, v))
        if k == "theme" and "#" in v:
            parsed_theme_vals.append(v)
        parsed_cids.extend(_parse_wish_cids(v))

    def _mutate(state: dict[str, Any]) -> None:
        tr = state.setdefault("theme_recruit", {"theme_id": 0, "wish_cids": [], "box_opened": []})
        tr["theme_id"] = act_id
        if parsed_cids:
            tr["wish_cids"] = parsed_cids
            if act_id > 0:
                tr.setdefault("wish_by_theme", {})[str(act_id)] = list(parsed_cids)
            state.setdefault("recruit", {})["wish_list"] = list(parsed_cids)
        if act_id > 0 and parsed_theme_vals:
            w6 = state.setdefault("tasks", {}).setdefault("wave6", {}).setdefault(str(act_id), {})
            for tv in parsed_theme_vals:
                parts = [p.strip() for p in tv.split("#") if p.strip()]
                if len(parts) >= 2 and parts[1].isdigit():
                    if parts[0].startswith("cz_"):
                        w6["cz_choose"] = int(parts[1])
                    else:
                        w6["xs_choose"] = int(parts[1])
                if len(parts) >= 3 and parts[2].isdigit():
                    w6["fs_choose"] = int(parts[2])
            w6["change"] = int(w6.get("change", 0) or 0) + 1

    player_state.mutate_player(sess.uid, _mutate)
    return [
        (
            "SEND",
            31120,
            proto_schema.encode_by_id(31120, {"id": act_id, "infos": res_infos}),
        )
    ]


def _handle_11121_theme_recruit_chose(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11121, body) if body else {}
    cid_list = str(req.get("cid_list", "") or "")
    act_id = int(req.get("act_id", 0) or 0)
    seen: set[int] = set()
    wish_cids: list[int] = []
    for x in _parse_wish_cids(cid_list):
        if x not in seen:
            seen.add(x)
            wish_cids.append(x)

    def _mutate(state: dict[str, Any]) -> None:
        tr = state.setdefault("theme_recruit", {"theme_id": 0, "wish_cids": [], "box_opened": []})
        tr["theme_id"] = act_id
        tr["wish_cids"] = wish_cids
        if act_id > 0:
            tr.setdefault("wish_by_theme", {})[str(act_id)] = list(wish_cids)
        state.setdefault("recruit", {})["wish_list"] = list(wish_cids)

    player_state.mutate_player(sess.uid, _mutate)
    return [
        (
            "SEND",
            31121,
            proto_schema.encode_by_id(31121, {"cid_list": cid_list, "act_id": act_id}),
        )
    ]


def _handle_11132_act_partner_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11132, body) if body else {}
    act_id = int(req.get("act_id", 0) or 0)
    params = str(req.get("params", "") or "")
    state = player_state.load_player(sess.uid)
    vo_list: list[dict[str, Any]] = []
    for p in (state.get("partners") or [])[:5]:
        p_cid = int(p.get("cid", 0) or 0)
        p_lv = int(p.get("level", 1) or 1)
        p_star = int(p.get("star", 0) or 0)
        spec = player_state.get_partner_combat_spec(
            p_cid,
            level=p_lv,
            star=p_star,
            extra_attrs=player_state.get_partner_extra_attrs(state, p, include_talents_poten=True),
        )
        infos = [
            {"key": "1001", "value": int(spec.get("hp", 1000) or 1000)},
            {"key": "1002", "value": int(spec.get("atk", 100) or 100)},
            {"key": "1003", "value": int(spec.get("defense", 50) or 50)},
            {"key": "1004", "value": int(spec.get("speed", 100) or 100)},
        ]
        vo_list.append(
            {
                "cid": str(p_cid),
                "level": p_lv,
                "combat": int(p.get("power", 0) or spec.get("power", 0) or 0),
                "star": p_star,
                "infos": infos,
                "used": 1 if int(p.get("is_team", 0) or 0) else 0,
                "link_id": str(p.get("link_id", "") or ""),
                "jj_level": int(p.get("jj_level", p_star) or p_star),
                "jinh_level": int(p.get("jinh_level", 0) or 0),
                "awaken": str(p.get("awaken", "") or ""),
                "astrology": str(p.get("astrology", "") or ""),
            }
        )
    return [
        (
            "SEND",
            31132,
            proto_schema.encode_by_id(
                31132, {"act_id": act_id, "vo_list": vo_list, "params": params}
            ),
        )
    ]


# ---------- Wave 5B: 11128~11131 Mini-games & 11136~11142 Zhuchuang ----------

def _handle_11128_show_client_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(11128, body) if body else {}
    state = player_state.load_player(sess.uid)
    claimed = ((state.get("welfare") or {}).get("act_11144_claimed") or {})
    award_flag = 1 if claimed.get("1001") else 0
    return [
        (
            "SEND",
            31128,
            proto_schema.encode_by_id(31128, {"act_id": 1001, "award": award_flag}),
        )
    ]


def _handle_11129_devour_mini_game(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11129, body) if body else {}
    point = max(0, int(req.get("point", 0) or 0))
    meta: dict[str, Any] = {"awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        wf = state.setdefault("welfare", {})
        mg = wf.setdefault("mini_games", {})
        today_str = time.strftime("%Y-%m-%d")
        if str(mg.get("devour_date", "") or "") != today_str:
            mg["devour_date"] = today_str
            mg["devour_daily_claimed"] = False
        best = int(mg.get("devour_best", 0) or 0)
        if point > best:
            mg["devour_best"] = point
        if point >= 10 and not mg.get("devour_daily_claimed"):
            mg["devour_daily_claimed"] = True
            player_state._add_award_to_state(state, 200000003, 50)
            player_state._add_award_to_state(state, 200000001, 5000)
            meta["awards"] = [(200000003, 50), (200000001, 5000)]

    state = player_state.mutate_player(sess.uid, _mutate)
    if not meta["awards"]:
        return []
    return handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH")


def _handle_11130_compound_mini_game(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11130, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    target_id = int(req.get("id", 1) or 1)
    gc = config_loader.get_table("gameComposeConfig") or {}
    row = gc.get(str(target_id)) if isinstance(gc.get(str(target_id)), dict) else {}
    meta: dict[str, Any] = {"awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        if target_id <= 0 or (gc and str(target_id) not in gc and target_id > 30):
            return
        wf = state.setdefault("welfare", {})
        mg = wf.setdefault("mini_games", {})
        comp = mg.setdefault("compound_ids", [])
        is_first = target_id not in comp
        if is_first:
            comp.append(target_id)
        if req_type == 2 and row.get("reward_all") and not mg.get("compound_all_claimed"):
            mg["compound_all_claimed"] = True
            raw_aw = row.get("reward_all")
        elif is_first:
            raw_aw = row.get("reward_first") or row.get("reward") or [[200000002, 20000]]
        else:
            raw_aw = []
        if isinstance(raw_aw, list) and raw_aw:
            aws = [raw_aw] if isinstance(raw_aw[0], int) else raw_aw
            for aw in aws:
                if isinstance(aw, (list, tuple)) and len(aw) >= 2:
                    player_state._add_award_to_state(state, int(aw[0]), int(aw[1]))
                    meta["awards"].append((int(aw[0]), int(aw[1])))

    state = player_state.mutate_player(sess.uid, _mutate)
    res = proto_schema.encode_by_id(
        31130,
        {"id": target_id, "award": 1 if meta["awards"] else 0, "onekey": 1 if req_type == 2 else 0},
    )
    packets: list[tuple[str, int, bytes]] = []
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.append(("SEND", 31130, res))
    return packets


def _handle_11131_mini_games_level(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11131, body) if body else {}
    game_id = int(req.get("game_id", 1) or 1)
    req_lv = int(req.get("level", 0) or 0)
    meta: dict[str, Any] = {"level": 1, "awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        wf = state.setdefault("welfare", {})
        mg = wf.setdefault("mini_games", {})
        lvs = mg.setdefault("levels", {})
        cur = int(lvs.get(str(game_id), 0) or 0)
        if 1 <= game_id <= 10 and 1 <= req_lv <= 50 and req_lv > cur:
            lvs[str(game_id)] = req_lv
            cur = req_lv
            player_state._add_award_to_state(state, 200000003, 30)
            meta["awards"] = [(200000003, 30)]
        meta["level"] = cur

    state = player_state.mutate_player(sess.uid, _mutate)
    res = proto_schema.encode_by_id(31131, {"game_id": game_id, "level": meta["level"]})
    packets: list[tuple[str, int, bytes]] = []
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.append(("SEND", 31131, res))
    return packets


def _zhuchuang_rank_keys() -> list[str]:
    """Return sorted rank IDs from BrawlConfig['ranks'] (e.g. ['85', ..., '92'])."""
    bc = config_loader.get_table("BrawlConfig") or {}
    ranks = bc.get("ranks") if isinstance(bc.get("ranks"), dict) else {}
    rkeys = sorted(
        (str(k) for k in ranks.keys()),
        key=lambda x: int(x) if str(x).lstrip("-").isdigit() else 999999,
    )
    return rkeys if len(rkeys) >= 2 else ["85", "86"]


def _get_zhuchuang_bucket(state: dict[str, Any]) -> dict[str, Any]:
    wf = state.setdefault("welfare", {})
    zc = wf.setdefault("zhuchuang", {})
    rkeys = _zhuchuang_rank_keys()
    rk0, rk1 = rkeys[0], rkeys[1]
    raw_votes = zc.get("votes")
    if not isinstance(raw_votes, dict) or not raw_votes or set(raw_votes.keys()) == {"1", "2"}:
        # Migrate legacy 1/2 vote keys cleanly to 2026 BrawlConfig["ranks"] IDs.
        old = raw_votes if isinstance(raw_votes, dict) else {}
        zc["votes"] = {
            rk0: int(old.get(rk0, old.get("1", 100)) or 100),
            rk1: int(old.get(rk1, old.get("2", 80)) or 80),
        }
        vt = str(zc.get("voted_team", "") or "")
        if vt == "1":
            zc["voted_team"] = rk0
        elif vt == "2":
            zc["voted_team"] = rk1
    zc.setdefault("comments", [{"idx": "1", "name": "山海道君", "value": "山海异兽加油"}])
    zc.setdefault("zans", [])
    zc.setdefault("claimed_acts", [])
    return zc


def _zhuchuang_team_str(zc: dict[str, Any], votes: dict[str, Any]) -> str:
    """Build 5-column StringUtils.strToArray string: id#votes#odds#voteState#awardState_..."""
    rkeys = _zhuchuang_rank_keys()
    rk0 = rkeys[0]
    voted_team = str(zc.get("voted_team", "") or "")
    award_claimed = bool(zc.get("award_claimed", False))
    segs: list[str] = []
    for k, v in votes.items():
        ks = str(k)
        odds = "1.8" if ks == rk0 else "2.0"
        if not voted_team:
            vote_st, aw_st = "1", "0"
        elif voted_team == ks:
            vote_st, aw_st = "3", ("0" if award_claimed else "1")
        else:
            vote_st, aw_st = "0", "0"
        segs.append(f"{ks}#{v}#{odds}#{vote_st}#{aw_st}")
    return "_".join(segs)


def _zhuchuang_comment_pairs(zc: dict[str, Any], zans: set[str]) -> list[tuple[str, str]]:
    """Format 31138/31140 comments with 4-segment keys: 1_<idx>_<name>_<zanState>."""
    out: list[tuple[str, str]] = []
    raw_list = zc.get("comments") or [{"idx": "1", "name": "山海道君", "value": "山海异兽加油"}]
    for i, c in enumerate(raw_list, start=1):
        if not isinstance(c, dict):
            continue
        idx_s = str(c.get("idx") or c.get("key") or i).split("_")[0]
        cname = str(c.get("name") or "山海道君").replace("_", "")
        zan_st = "0" if f"1_{idx_s}" in zans or idx_s in zans else "1"
        out.append((f"1_{idx_s}_{cname}_{zan_st}", str(c.get("value", ""))))
    return out


def _zhuchuang_slogan_pairs(zans: set[str]) -> list[tuple[str, str]]:
    bc = config_loader.get_table("BrawlConfig") or {}
    ranks = bc.get("ranks") if isinstance(bc.get("ranks"), dict) else {}
    t_names: list[str] = []
    for rk in sorted(ranks.keys(), key=lambda x: int(x) if str(x).isdigit() else 9999)[:2]:
        nm = str((ranks.get(rk) or {}).get("name") or "").replace("_", "")
        if nm:
            t_names.append(nm)
    while len(t_names) < 2:
        t_names.append(f"代表队{len(t_names) + 1}")
    slogans = [("1", t_names[0], "灵兽出征"), ("2", t_names[1], "问鼎山海")]
    return [(f"2_{idx}_{nm}_{'0' if f'2_{idx}' in zans else '1'}", txt) for idx, nm, txt in slogans]


def _handle_11136_zhuchuang_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11136, body) if body else {}
    act_id = int(req.get("act_id", 0) or 0)
    main_id = int(req.get("main_id", 0) or 0)
    state = player_state.load_player(sess.uid)
    zc = _get_zhuchuang_bucket(state)
    votes = zc.get("votes") or {}
    rkeys = _zhuchuang_rank_keys()
    voted_team = str(zc.get("voted_team", "") or "")
    raw_weights = [int(votes.get(rk, max(5, 25 - idx * 3)) or 5) for idx, rk in enumerate(rkeys)]
    tot_w = max(1, sum(raw_weights))
    team_info: list[tuple[str, str]] = []
    for rk, w in zip(rkeys, raw_weights):
        pro = max(1, round(w * 100 / tot_w))
        st_flag = "3" if voted_team == rk else "1"
        vote_flag = "1" if voted_team == rk else "0"
        team_info.append((rk, f"{pro}_{st_flag}_{vote_flag}"))
    return [
        (
            "SEND",
            31136,
            proto_schema.encode_by_id(
                31136,
                {
                    "main_id": main_id,
                    "act_id": act_id,
                    "left_time": 604800,
                    "team_info": team_info,
                },
            ),
        )
    ]


def _handle_11137_zhuchuang_match(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11137, body) if body else {}
    act_id = int(req.get("act_id", 0) or 0)
    main_id = int(req.get("main_id", 0) or 0)
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    pname = str(role.get("role_name") or role.get("name") or state.get("name") or "山海少侠")
    match_data = {
        "tensa": [
            {"leftmes": pname, "rigthmes": "天道守卫", "fightId": "101", "suc": 1},
        ],
        "tensb": [
            {"leftmes": "九尾灵狐", "rigthmes": "穷奇战魂", "fightId": "102", "suc": 1},
        ],
        "tensc": [],
    }
    return [
        (
            "SEND",
            31137,
            proto_schema.encode_by_id(
                31137, {"act_id": act_id, "main_id": main_id, "match": match_data}
            ),
        )
    ]


def _handle_11138_zhuchuang_pk(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11138, body) if body else {}
    act_id = int(req.get("act_id", 0) or 0)
    main_id = int(req.get("main_id", 0) or 0)
    state = player_state.load_player(sess.uid)
    zc = _get_zhuchuang_bucket(state)
    votes = zc.get("votes") or {}
    rkeys = _zhuchuang_rank_keys()
    rk0, rk1 = rkeys[0], rkeys[1]
    zans = {str(x) for x in (zc.get("zans") or [])}
    comments = _zhuchuang_comment_pairs(zc, zans)
    team_str = _zhuchuang_team_str(zc, votes)
    vs_id = f"{rk0}_{rk1}" if zc.get("voted_team") else ""
    return [
        (
            "SEND",
            31138,
            proto_schema.encode_by_id(
                31138,
                {
                    "act_id": act_id,
                    "main_id": main_id,
                    "slogan": _zhuchuang_slogan_pairs(zans),
                    "comments": comments,
                    "count": sum(int(v) for v in votes.values()),
                    "team_info": team_str,
                    "vs_id": vs_id,
                    "left_timer": 3600,
                    "suc": 1 if zc.get("voted_team") else 0,
                },
            ),
        )
    ]


def _handle_11139_zhuchuang_vote(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11139, body) if body else {}
    main_id = int(req.get("main_id", 0) or 0)
    act_id = int(req.get("act_id", 0) or 0)
    rkeys = _zhuchuang_rank_keys()
    raw_tid = str(req.get("team_id", rkeys[0]) or rkeys[0])
    if raw_tid == "1":
        team_id = rkeys[0]
    elif raw_tid == "2":
        team_id = rkeys[1]
    else:
        team_id = raw_tid
    cost_cid = int(req.get("cost_id", 200000003) or 200000003)
    meta: dict[str, Any] = {"team_info": "", "paid": False}

    def _mutate(state: dict[str, Any]) -> None:
        zc = _get_zhuchuang_bucket(state)
        votes = zc["votes"]
        if team_id not in rkeys or zc.get("voted_team"):
            meta["team_info"] = _zhuchuang_team_str(zc, votes)
            return
        if team_id not in votes:
            votes[team_id] = 60
        paid_ok = (
            player_state.modify_currency(state, cost_cid, -1)
            if str(cost_cid).startswith("200")
            else player_state.consume_item(state, cid=cost_cid, count=1)
        )
        if not paid_ok:
            meta["team_info"] = _zhuchuang_team_str(zc, votes)
            return
        votes[team_id] = int(votes.get(team_id, 0) or 0) + 1
        zc["voted_team"] = team_id
        zc["voted_cost_id"] = cost_cid
        meta["paid"] = True
        meta["team_info"] = _zhuchuang_team_str(zc, votes)

    new_state = player_state.mutate_player(sess.uid, _mutate)
    pkts: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            31139,
            proto_schema.encode_by_id(
                31139,
                {"main_id": main_id, "act_id": act_id, "team_info": meta["team_info"]},
            ),
        )
    ]
    if meta["paid"]:
        if str(cost_cid).startswith("200"):
            pkts.append(("PUSH", 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(new_state)})))
        else:
            pkts.append(("PUSH", 50003, proto_schema.encode_by_id(50003, {"items": new_state.get("bag", []), "type": 1})))
    return pkts


def _handle_11140_zhuchuang_send(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11140, body) if body else {}
    msg_text = str(req.get("msg", "") or "").strip()
    meta: dict[str, Any] = {"comments": []}

    def _mutate(state: dict[str, Any]) -> None:
        zc = _get_zhuchuang_bucket(state)
        role = state.get("role") or {}
        pname = str(role.get("role_name") or role.get("name") or state.get("name") or "山海少侠").replace("_", "")
        comments = zc["comments"]
        if msg_text:
            comments.append({"idx": str(len(comments) + 1), "name": pname, "value": msg_text})
            if len(comments) > 20:
                del comments[:-20]
        zans = {str(x) for x in (zc.get("zans") or [])}
        meta["comments"] = _zhuchuang_comment_pairs(zc, zans)

    player_state.mutate_player(sess.uid, _mutate)
    return [
        (
            "SEND",
            31140,
            proto_schema.encode_by_id(
                31140, {"comments": meta["comments"], "success": 1}
            ),
        )
    ]


def _handle_11141_zhuchuang_zan(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11141, body) if body else {}
    info = str(req.get("info", "") or "")

    def _mutate(state: dict[str, Any]) -> None:
        zc = _get_zhuchuang_bucket(state)
        if info and info not in zc["zans"]:
            zc["zans"].append(info)

    player_state.mutate_player(sess.uid, _mutate)
    return [("SEND", 31141, proto_schema.encode_by_id(31141, {"info": info}))]


def _handle_11142_zhuchuang_award(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(11142, body) if body else {}
    act_id = int(req.get("act_id", 0) or 0)
    meta: dict[str, Any] = {"awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        if act_id <= 0:
            return
        zc = _get_zhuchuang_bucket(state)
        if not zc.get("voted_team"):
            return
        if zc.get("award_claimed") or act_id in zc["claimed_acts"] or len(zc["claimed_acts"]) >= 5:
            return
        zc["claimed_acts"].append(act_id)
        zc["award_claimed"] = True
        voted_t = str(zc.get("voted_team", "") or "")
        rkeys = _zhuchuang_rank_keys()
        mult = 2 if voted_t in ("2", rkeys[1]) else 1
        aw_jade = 150 * mult
        player_state._add_award_to_state(state, 200000003, aw_jade)
        player_state._add_award_to_state(state, 203000002, 2)
        meta["awards"] = [(200000003, aw_jade), (203000002, 2)]

    state = player_state.mutate_player(sess.uid, _mutate)
    if not meta["awards"]:
        return []
    return handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH")


# ---------- Wave 6B: 17801~17807, 17809 Fire Festival ----------

def _ensure_fire_bucket(state: dict[str, Any]) -> dict[str, Any]:
    gt = state.setdefault(
        "greek_temple",
        {
            "greek_type": 1,
            "temple_lv": 1,
            "temple_hp": 100,
            "fire_guesses": [],
            "fire_zans": [],
            "records": [],
        },
    )
    gt.setdefault("fire_guesses", [])
    gt.setdefault("fire_zans", [])
    gt.setdefault("records", [])
    return gt


def _make_fire_sports_player(state: dict[str, Any], pid: str = "", name: str = "", rank: int = 1, lovenum: int = 10) -> dict[str, Any]:
    role = state.get("role") or {}
    partners = state.get("partners") or []
    cid = str(partners[0].get("cid", 10105013)) if partners else "10105013"
    return {
        "playid": pid or str(role.get("player_id", 10001)),
        "playlevel": int(role.get("level", 1) or 1),
        "playnum": 1,
        "counts": 1,
        "name": name or str(role.get("role_name") or role.get("name") or "山海少侠"),
        "cid": cid,
        "rank": rank,
        "lovenum": lovenum,
        "state": 1,
        "modelid": "60200001",
        "family": "太初宗",
        "tou_lists": [],
        "force": 1,
        "is_by": 0,
        "get_score": 100,
    }


def _handle_17801_fire_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(17801, body) if body else {}
    state = player_state.load_player(sess.uid)
    gt = _ensure_fire_bucket(state)
    roles = [
        _make_fire_sports_player(state, rank=1, lovenum=10 + len(gt["fire_zans"])),
        _make_fire_sports_player(state, pid="npc_fire_2", name="祝融行者", rank=2, lovenum=8),
    ]
    now = int(time.time())
    season_start = now - 86400
    season_end = now + 6 * 86400
    remain_sec = max(1, season_end - now)
    cur_rank = max(0, int(gt.get("fire_rank", 1) if gt.get("fire_rank") is not None else 1))
    best_rank = max(0, int(gt.get("fire_best_rank", cur_rank) if gt.get("fire_best_rank") is not None else cur_rank))
    if cur_rank > 0 and (best_rank == 0 or cur_rank < best_rank):
        best_rank = cur_rank
    return [
        (
            "SEND",
            37801,
            proto_schema.encode_by_id(
                37801,
                {
                    "all_time": f"0_{season_start}_{season_end}_{remain_sec}",
                    "rank": f"{cur_rank}_{best_rank}",
                    "zan_num": len(gt["fire_zans"]),
                    "roles": roles,
                    "index": 1,
                    "is_pass": 1,
                },
            ),
        )
    ]


def _handle_17802_fire_guess(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17802, body) if body else {}
    guess_id = str(req.get("guess_id", "") or "").strip()
    meta: dict[str, Any] = {"guesses": []}

    def _mutate(state: dict[str, Any]) -> None:
        gt = _ensure_fire_bucket(state)
        guesses = gt["fire_guesses"]
        if guess_id and guess_id not in guesses:
            guesses.append(guess_id)
        meta["guesses"] = [(str(i + 1), str(g)) for i, g in enumerate(guesses)]

    player_state.mutate_player(sess.uid, _mutate)
    return [
        (
            "SEND",
            37802,
            proto_schema.encode_by_id(
                37802, {"guess": meta["guesses"], "success": 1}
            ),
        )
    ]


def _handle_17803_fire_myfight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(17803, body) if body else {}
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    partners = state.get("partners") or []
    cid = str(partners[0].get("cid", 10105013)) if partners else "10105013"
    total_power = sum(int(p.get("power", 0) or 0) for p in partners) or 50000
    fight_list = [
        {
            "formid": 1,
            "playerid": str(role.get("player_id", 10001)),
            "cid": cid,
            "name": str(role.get("role_name") or role.get("name") or "山海少侠"),
            "level": int(role.get("level", 1) or 1),
            "suc": 1,
            "form_power": total_power,
            "form_list": [str(p.get("cid", 10105013)) for p in partners[:5]],
        }
    ]
    return [
        (
            "SEND",
            37803,
            proto_schema.encode_by_id(
                37803, {"fight": fight_list, "video_id": 1, "enter": 1}
            ),
        )
    ]


def _handle_17804_fire_zan(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17804, body) if body else {}
    player_id = str(req.get("player_id", "10001") or "10001")
    meta: dict[str, Any] = {"awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        gt = _ensure_fire_bucket(state)
        today_str = time.strftime("%Y-%m-%d")
        if str(gt.get("fire_zan_date", "") or "") != today_str:
            gt["fire_zan_date"] = today_str
            gt["fire_zans"] = []
        zans = gt["fire_zans"]
        if player_id and player_id not in zans and len(zans) < 5:
            zans.append(player_id)
            player_state._add_award_to_state(state, 200000001, 2000)
            meta["awards"] = [(200000001, 2000)]

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.append(("SEND", 37804, proto_schema.encode_by_id(37804, {"player_id": player_id})))
    return packets


def _handle_17805_fire_match(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(17805, body) if body else {}
    state = player_state.load_player(sess.uid)
    pname = str((state.get("role") or {}).get("role_name") or (state.get("role") or {}).get("name") or "山海少侠")
    zu = {
        "tensa": [{"leftmes": pname, "rigthmes": "祝融行者", "fightId": "17801", "suc": 1}],
        "tensb": [{"leftmes": "九尾灵狐", "rigthmes": "相柳战魂", "fightId": "17802", "suc": 1}],
        "tensc": [],
    }
    return [
        (
            "SEND",
            37805,
            proto_schema.encode_by_id(37805, {"all": [zu], "last": zu, "have": 1}),
        )
    ]


def _handle_17806_fire_record(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(17806, body) if body else {}
    state = player_state.load_player(sess.uid)
    pname = str((state.get("role") or {}).get("role_name") or (state.get("role") or {}).get("name") or "山海少侠")
    gt = _ensure_fire_bucket(state)
    infos = list(gt.get("records") or [])
    if not infos:
        infos = [
            {
                "leftmes": pname,
                "rigthmes": "祝融行者",
                "time": str(int(time.time())),
                "result": 1,
                "itemnum": 1,
                "video_id": "17801",
            }
        ]
    return [
        (
            "SEND",
            37806,
            proto_schema.encode_by_id(37806, {"success": 1, "infos": infos}),
        )
    ]


def _handle_17807_fire_rule(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(17807, body) if body else {}
    _ = player_state.load_player(sess.uid)
    return [
        (
            "SEND",
            37807,
            proto_schema.encode_by_id(
                37807, {"timer": 604800, "idx": 1, "date": "2026-12-15"}
            ),
        )
    ]


def _handle_17809_fire_guess_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(17809, body) if body else {}
    target = int(req.get("target", 1) or 1)
    state = player_state.load_player(sess.uid)
    pname = str((state.get("role") or {}).get("role_name") or (state.get("role") or {}).get("name") or "山海少侠")
    video = [
        {
            "videoid": "17801",
            "thumb": 1,
            "playvideo": 1,
            "sharenum": 0,
            "lereports": pname,
            "round": 3,
            "timer": int(time.time()),
            "challgetype": 1,
            "rireports": "祝融行者",
            "player_info": [],
            "is_zan": 0,
        }
    ]
    return [
        (
            "SEND",
            37809,
            proto_schema.encode_by_id(
                37809,
                {
                    "video": video,
                    "stage": "1",
                    "id": "1",
                    "target": target,
                    "result": 1,
                    "award": 1,
                    "index": 1,
                    "btn": "1",
                },
            ),
        )
    ]


# ---------- Wave 7B: 16802~16809, 16811~16816, 16819~16823 Tournament ----------

def _ensure_tournament(state: dict[str, Any]) -> dict[str, Any]:
    tr = state.setdefault(
        "tournament",
        {
            "score": 1000,
            "rank": 50,
            "buys": 0,
            "challenge_num": 5,
            "tasks_claimed": [],
            "shop_bought": {},
            "zans": [],
            "guesses": [],
            "redbags": [],
            "records": [],
            "guess_points": 10,
        },
    )
    tr.setdefault("score", 1000)
    tr.setdefault("rank", 50)
    tr.setdefault("buys", 0)
    tr.setdefault("challenge_num", 5)
    tr.setdefault("tasks_claimed", [])
    tr.setdefault("shop_bought", {})
    tr.setdefault("zans", [])
    tr.setdefault("guesses", [])
    tr.setdefault("redbags", [])
    tr.setdefault("records", [])
    tr.setdefault("guess_points", 10)
    return tr


def _tournament_sports_info(
    state: dict[str, Any],
    pid: str = "",
    name: str = "",
    form_power: int = 0,
    suc: int = 1,
) -> dict[str, Any]:
    role = state.get("role") or {}
    partners = state.get("partners") or []
    lead_cid = str(partners[0].get("cid", 12020812)) if partners else "12020812"
    power_val = form_power or sum(int(p.get("power", 0) or 0) for p in partners) or 50000
    cids = [str(p.get("cid", 12020812)) for p in partners[:5]] or ["12020812"]
    return {
        "formid": 1,
        "playerid": pid or str(role.get("player_id", 10001)),
        "cid": lead_cid if not pid else "12020812",
        "name": name or str(role.get("role_name") or role.get("name") or "山海少侠"),
        "level": int(role.get("level", 1) or 1),
        "suc": suc,
        "form_power": power_val,
        "form_list": cids if not pid else ["12020812", "12010105"],
        "module_id": "60200001",
    }


def _tournament_rank_info(index: int, pid: str, name: str, params: str) -> dict[str, Any]:
    return {
        "index": index,
        "head": "60200001",
        "name": name,
        "params": params,
        "player_id": pid,
        "tou_cid": "12020812",
        "model_id": "60200001",
        "force": 1,
        "is_by": 0,
    }


def _tournament_shanhai_payload(tr: dict[str, Any]) -> dict[str, Any]:
    rank = int(tr.get("rank", 50) or 50)
    return {
        "rank": rank,
        "level": 1,
        "score": int(tr.get("score", 1000) or 1000),
        "win": "1_0",
        "day_rank": rank,
        "challenge_num": int(tr["challenge_num"]) if tr.get("challenge_num") is not None else 5,
        "buy_num": int(tr.get("buys", 0) or 0),
    }


def _handle_16802_tournament_info(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(16802, body) if body else {}
    _ = player_state.load_player(sess.uid)
    now = int(time.time())
    return [
        (
            "SEND",
            36802,
            proto_schema.encode_by_id(
                36802,
                {
                    "type": 1,
                    "open_timer": now,
                    "end_timer": now + 604800,
                    "zone": 1,
                    "join": 1,
                    "curr_timer": now,
                },
            ),
        )
    ]


def _handle_16803_tournament_shanhai(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(16803, body) if body else {}
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    tr = _ensure_tournament(state)
    return [("SEND", 36803, proto_schema.encode_by_id(36803, _tournament_shanhai_payload(tr)))]


def _handle_16804_tournament_buy(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16804, body) if body else {}
    raw_cnt = int(req["count"]) if "count" in req and req.get("count") is not None else 1
    if raw_cnt <= 0:
        state = player_state.load_player(sess.uid)
        player_state.ensure_welfare_period_resets(state)
        tr = _ensure_tournament(state)
        return [
            (
                "SEND",
                36804,
                proto_schema.encode_by_id(
                    36804,
                    {"challenge_num": int(tr["challenge_num"]), "buy_num": int(tr["buys"])},
                ),
            )
        ]
    count = min(10, raw_cnt)

    def _mutate(state: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(state)
        tr = _ensure_tournament(state)
        cur_buys = int(tr.get("buys", 0) or 0)
        if cur_buys + count > 10:
            return
        if not player_state.modify_currency(state, 200000003, -50 * count):
            return
        tr["buys"] = cur_buys + count
        tr["challenge_num"] = (int(tr["challenge_num"]) if tr.get("challenge_num") is not None else 5) + count

    state = player_state.mutate_player(sess.uid, _mutate)
    tr = _ensure_tournament(state)
    return [
        (
            "SEND",
            36804,
            proto_schema.encode_by_id(
                36804,
                {
                    "challenge_num": int(tr["challenge_num"]),
                    "buy_num": int(tr["buys"]),
                },
            ),
        ),
        *handlers.push_full_sync(state),
    ]


def _handle_16805_tournament_match(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(16805, body) if body else {}
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    tr = _ensure_tournament(state)
    infos = [
        ("100002", f"九天玄女#{tr['score']}"),
        ("100003", f"太古青龙#{tr['score']}"),
    ]
    return [
        (
            "SEND",
            36805,
            proto_schema.encode_by_id(
                36805, {"msg": 1, "infos": infos, "num": int(tr["challenge_num"])}
            ),
        )
    ]


def _handle_16806_tournament_fight(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16806, body) if body else {}
    target_pid = str(req.get("player_id", "100002") or "100002")
    state = player_state.load_player_with_resets(sess.uid, persist=False)
    tr_pre = _ensure_tournament(state)
    if int(tr_pre.get("challenge_num", 5)) <= 0:
        return [("SEND", 36803, proto_schema.encode_by_id(36803, _tournament_shanhai_payload(tr_pre)))]
    role = state.get("role") or {}
    pname = str(role.get("role_name", role.get("name", "山海少侠")) or "山海少侠").replace("_", "")
    p_head = str(role.get("head", 60001312) or 60001312)
    p_frame = str(role.get("head_frame", 60100001) or 60100001)
    awards = [(200000003, 50), (200000001, 3000)]
    p_cfg = config_loader.get_table("partnerConfig") or {}
    t_pool = [
        int(k) for k, r in sorted(p_cfg.items())
        if str(k).isdigit() and isinstance(r, dict) and int(r.get("quality", 0) or 0) >= 5 and r.get("atk_id") and r.get("skin_id") and not str(k).startswith("120000")
    ] or [12020812, 12010105, 12011012, 12030112, 12011512]
    t_rng = random.Random(16806 * 37 + sum(ord(c) for c in str(target_pid)))
    t_squad = t_rng.sample(t_pool, min(5, len(t_pool)))
    fight_dict = battle_engine.solve_generic_battle(
        state,
        enemy_cids=t_squad,
        fight_type=468,
        battle_id=468016806,
        rname="山海锦标赛",
        awards=awards,
        enemy_scale=0.65,
    )
    win = int(fight_dict.get("result", 0)) == 1
    delta = 25 if win else -10
    new_sc = max(0, int(tr_pre.get("score", 1000) or 1000) + delta)
    fight_dict["ext"] = [
        {"key": "1", "value": f"{p_head}_{p_frame}_{pname}_{new_sc}_{delta}"},
        {"key": "2", "value": f"60001312_60100001_锦标赛对手_{max(0, 1000 - delta)}_{-delta}"},
    ]
    fought = [False]

    def _mutate(st: dict[str, Any]) -> None:
        player_state.ensure_welfare_period_resets(st)
        tr = _ensure_tournament(st)
        cur_num = int(tr.get("challenge_num", 5))
        if cur_num <= 0:
            return
        fought[0] = True
        vid = battle_engine.record_battle_video(st, fight_dict)
        tr["challenge_num"] = cur_num - 1
        if win:
            tr["score"] = max(0, int(tr.get("score", 1000) or 1000) + 25)
            tr["rank"] = max(1, int(tr.get("rank", 50) or 50) - 1)
            for aw_cid, aw_qty in awards:
                player_state._add_award_to_state(st, aw_cid, aw_qty)
            player_state.recompute_all_powers(st, include_talents_poten=True)
        else:
            tr["score"] = max(0, int(tr.get("score", 1000) or 1000) - 10)
        recs = tr["records"]
        p_pid = str(role.get("player_id", 10001) or 10001).replace("_", "")
        p_sid = str(role.get("server_id", 1) or 1).replace("_", "")
        cur_sc = int(tr.get("score", 1000) or 1000)
        opp_sc = max(800, cur_sc - 50)
        p_dan = max(1, min(6, cur_sc // 300 + 1))
        opp_dan = max(1, min(6, opp_sc // 300 + 1))
        opp_pid = str(target_pid or "npctr1").replace("_", "") or "npctr1"
        opp_name = f"锦标赛对手{opp_pid}".replace("_", "")
        recs.append(
            {
                "leftmes": f"{p_pid}_{p_sid}_{pname}_{p_head}_{p_frame}_{cur_sc}_{p_dan}",
                "rigthmes": f"{opp_pid}_1_{opp_name}_60001312_60100001_{opp_sc}_{opp_dan}",
                "time": str(int(time.time())),
                "result": 1 if win else 2,
                "dvdid": vid,
                "itemnum": 1,
                "video_id": vid,
            }
        )
        if len(recs) > 20:
            del recs[:-20]

    state = player_state.mutate_player(sess.uid, _mutate)
    tr = _ensure_tournament(state)
    if not fought[0]:
        return [("SEND", 36803, proto_schema.encode_by_id(36803, _tournament_shanhai_payload(tr)))]
    packets: list[tuple[str, int, bytes]] = [
        ("PUSH", 50001, proto_schema.encode_by_id(50001, fight_dict)),
    ]
    if win:
        packets.extend(handlers.push_award_and_sync(state, awards, award_type=1, kind="PUSH"))
    packets.append(("SEND", 36803, proto_schema.encode_by_id(36803, _tournament_shanhai_payload(tr))))
    return packets


def _format_tournament_side(
    raw: str,
    *,
    default_pid: str,
    default_sid: str,
    default_name: str,
    default_head: str,
    default_frame: str,
    default_score: int,
    default_dan: int,
) -> str:
    """Ensure TournamentRecordItem 7-segment format: pid_sid_name_head_frame_score_dan."""
    text = str(raw or "").strip()
    parts = text.split("_") if text else []
    if len(parts) >= 7 and parts[1] != "" and parts[2] != "" and parts[5] != "":
        return "_".join(parts[:7])
    name = (text.replace("_", "") if text and len(parts) < 3 else default_name).replace("_", "") or default_name
    return f"{default_pid}_{default_sid}_{name}_{default_head}_{default_frame}_{default_score}_{default_dan}"


def _handle_16807_tournament_record(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(16807, body) if body else {}
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    pname = str(role.get("role_name") or role.get("name") or "山海少侠").replace("_", "")
    p_pid = str(role.get("player_id", 10001) or 10001).replace("_", "")
    p_sid = str(role.get("server_id", 1) or 1).replace("_", "")
    p_head = str(role.get("head", 60001312) or 60001312).replace("_", "")
    p_frame = str(role.get("head_frame", 60100001) or 60100001).replace("_", "")
    tr = _ensure_tournament(state)
    p_score = int(tr.get("score", 1000) or 1000)
    p_dan = max(1, min(6, p_score // 300 + 1))
    opp_score = max(800, p_score - 50)
    opp_dan = max(1, min(6, opp_score // 300 + 1))
    raw_recs = list(tr.get("records") or [])
    if not raw_recs:
        raw_recs = [
            {
                "leftmes": f"{p_pid}_{p_sid}_{pname}_{p_head}_{p_frame}_{p_score}_{p_dan}",
                "rigthmes": f"npctr1_1_九天玄女_60001312_60100001_{opp_score}_{opp_dan}",
                "time": str(int(time.time())),
                "result": 1,
                "dvdid": "407016806",
                "itemnum": 1,
                "video_id": "407016806",
            }
        ]
    recs = []
    for idx, rec in enumerate(raw_recs):
        if not isinstance(rec, dict):
            continue
        item = dict(rec)
        item["leftmes"] = _format_tournament_side(
            str(item.get("leftmes", "")),
            default_pid=p_pid,
            default_sid=p_sid,
            default_name=pname,
            default_head=p_head,
            default_frame=p_frame,
            default_score=p_score,
            default_dan=p_dan,
        )
        item["rigthmes"] = _format_tournament_side(
            str(item.get("rigthmes", "")),
            default_pid=f"npctr{idx + 1}",
            default_sid="1",
            default_name="九天玄女",
            default_head="60001312",
            default_frame="60100001",
            default_score=opp_score,
            default_dan=opp_dan,
        )
        if not str(item.get("time", "")).isdigit():
            item["time"] = str(int(time.time()))
        recs.append(item)
    return [("SEND", 36807, proto_schema.encode_by_id(36807, {"success": 1, "infos": recs}))]


def _handle_16808_tournament_task(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16808, body) if body else {}
    req_type = int(req.get("type", 1) or 1)
    task_id = str(req.get("task_id", "") or "").strip()
    meta: dict[str, Any] = {"awards": [], "info": ""}

    def _mutate(state: dict[str, Any]) -> None:
        tr = _ensure_tournament(state)
        claimed = tr["tasks_claimed"]
        if req_type == 2 and task_id and task_id not in claimed and len(claimed) < 10:
            claimed.append(task_id)
            player_state._add_award_to_state(state, 200000003, 50)
            meta["awards"] = [(200000003, 50)]
        meta["info"] = ",".join(str(x) for x in claimed) or "1"

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.append(("SEND", 36808, proto_schema.encode_by_id(36808, {"type": req_type, "info": meta["info"]})))
    return packets


def _handle_16809_tournament_shop(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16809, body) if body else {}
    msg = int(req.get("msg", 1) or 1)
    shop_id = str(req.get("shop_id", "") or "").strip()
    raw_cnt = int(req.get("count", 1) if "count" in req and req.get("count") is not None else 1)
    if msg != 2:
        state = player_state.load_player(sess.uid)
        bought = _ensure_tournament(state)["shop_bought"]
        info_str = ",".join(f"{k}_{v}" for k, v in bought.items()) or "1_0"
        return [("SEND", 36809, proto_schema.encode_by_id(36809, {"success": 1, "info": info_str}))]
    meta: dict[str, Any] = {"ok": False, "awards": [], "info": ""}

    def _mutate(state: dict[str, Any]) -> None:
        tr = _ensure_tournament(state)
        bought = tr["shop_bought"]
        if msg == 2:
            if not shop_id or raw_cnt <= 0 or raw_cnt > 20:
                meta["info"] = ",".join(f"{k}_{v}" for k, v in bought.items()) or "1_0"
                return
            cur_bought = int(bought.get(shop_id, 0) or 0)
            if cur_bought + raw_cnt > 20 or len(bought) >= 20 and shop_id not in bought:
                meta["info"] = ",".join(f"{k}_{v}" for k, v in bought.items()) or "1_0"
                return
            if not player_state.modify_currency(state, 200000003, -50 * raw_cnt):
                meta["info"] = ",".join(f"{k}_{v}" for k, v in bought.items()) or "1_0"
                return
            bought[shop_id] = cur_bought + raw_cnt
            qty = 5 * raw_cnt
            player_state._add_award_to_state(state, 201000002, qty)
            meta["awards"] = [(201000002, qty)]
            meta["ok"] = True
        meta["info"] = ",".join(f"{k}_{v}" for k, v in bought.items()) or "1_0"

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.append(("SEND", 36809, proto_schema.encode_by_id(36809, {"success": 1 if meta["ok"] else 0, "info": meta["info"]})))
    return packets


def _handle_16811_tournament_race(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16811, body) if body else {}
    msg = int(req.get("msg", 1) or 1)
    state = player_state.load_player(sess.uid)
    pname = str((state.get("role") or {}).get("role_name") or (state.get("role") or {}).get("name") or "山海少侠")
    zu = {
        "tensa": [{"leftmes": pname, "rigthmes": "九天玄女", "dvdid": 1, "suc": 1, "video_id": "407016806"}],
        "tensb": [{"leftmes": "太古青龙", "rigthmes": "穷奇战魂", "dvdid": 2, "suc": 1, "video_id": "407016806"}],
        "tensc": [],
    }
    return [
        (
            "SEND",
            36811,
            proto_schema.encode_by_id(
                36811, {"msg": msg, "groups": [zu], "last": zu, "third": zu}
            ),
        )
    ]


def _handle_16812_tournament_huanyu(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(16812, body) if body else {}
    state = player_state.load_player(sess.uid)
    tr = _ensure_tournament(state)
    rank = int(tr.get("rank", 50) or 50)
    return [
        (
            "SEND",
            36812,
            proto_schema.encode_by_id(
                36812,
                {
                    "rank": rank,
                    "top_rank": min(rank, 10),
                    "info": f"{tr['score']}#{rank}",
                    "curr_timer": int(time.time()),
                },
            ),
        )
    ]


def _handle_16813_tournament_competition(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(16813, body) if body else {}
    state = player_state.load_player(sess.uid)
    my_info = _tournament_sports_info(state)
    emy_info = _tournament_sports_info(state, pid="100002", name="九天玄女", form_power=45000, suc=0)
    return [
        (
            "SEND",
            36813,
            proto_schema.encode_by_id(
                36813,
                {
                    "hasmsg": 1,
                    "myteam": [my_info],
                    "emyteam": [emy_info],
                    "dvdid": "407016806",
                    "ranks": "1_1",
                },
            ),
        )
    ]


def _handle_16814_tournament_zan(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16814, body) if body else {}
    pid = str(req.get("player_id", "10001") or "10001")
    ztype = int(req.get("type", 1) or 1)
    meta: dict[str, Any] = {"awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        tr = _ensure_tournament(state)
        today_str = time.strftime("%Y-%m-%d")
        if str(tr.get("zan_date", "") or "") != today_str:
            tr["zan_date"] = today_str
            tr["zans"] = []
        if pid and pid not in tr["zans"] and len(tr["zans"]) < 5:
            tr["zans"].append(pid)
            player_state._add_award_to_state(state, 200000001, 2000)
            meta["awards"] = [(200000001, 2000)]

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.append(("SEND", 36814, proto_schema.encode_by_id(36814, {"player_id": pid, "type": ztype})))
    return packets


def _handle_16815_tournament_myguess(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(16815, body) if body else {}
    state = player_state.load_player(sess.uid)
    tr = _ensure_tournament(state)
    today_str = time.strftime("%Y-%m-%d")
    prev_date = str(tr.get("guess_date", "") or "")
    if prev_date and prev_date != today_str:
        preview_pts = 10
    else:
        preview_pts = _safe_int(tr["guess_points"], 10) if tr.get("guess_points") is not None else 10
    left = _tournament_sports_info(state)
    right = _tournament_sports_info(state, pid="100002", name="九天玄女", form_power=45000, suc=0)
    return [
        (
            "SEND",
            36815,
            proto_schema.encode_by_id(
                36815,
                {
                    "hasmes": 1,
                    "leftmes": [left],
                    "rigthmes": [right],
                    "xuanid": 1,
                    "leftmultis": "1.5",
                    "rigthmultis": "2.0",
                    "dvdid": "407016806",
                    "itemnum": preview_pts,
                    "curr_timer": int(time.time()),
                    "cid": 200000003,
                },
            ),
        )
    ]


def _handle_16816_tournament_touzhu(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16816, body) if body else {}
    pid = str(req.get("playerid", "") or "").strip()
    raw_num = _safe_int(req.get("num", 1) if "num" in req and req.get("num") is not None else 1, 0)
    meta: dict[str, Any] = {"ok": False, "itemnum": 0, "awards": []}

    def _mutate(state: dict[str, Any]) -> None:
        tr = _ensure_tournament(state)
        today_str = time.strftime("%Y-%m-%d")
        prev_date = str(tr.get("guess_date", "") or "")
        if prev_date != today_str:
            tr["guess_date"] = today_str
            tr["guesses_today"] = []
            if prev_date:
                tr["guess_points"] = 10
        cur_pts = _safe_int(tr["guess_points"], 10) if tr.get("guess_points") is not None else 10
        guesses_today = tr.get("guesses_today")
        if not isinstance(guesses_today, list):
            guesses_today = []
            tr["guesses_today"] = guesses_today
        role = state.get("role") if isinstance(state.get("role"), dict) else {}
        my_pid = str(role.get("player_id", "100001") or "100001")
        valid_contestants = {my_pid, my_pid.replace("_", ""), "100001", "100002", "100003"}
        # Reject forged contestants, invalid/over-cap wager, insufficient points, duplicate bet or daily cap.
        if (
            not pid
            or pid not in valid_contestants
            or raw_num <= 0
            or raw_num > 10
            or cur_pts < raw_num
            or pid in guesses_today
            or len(guesses_today) >= 2
        ):
            meta["itemnum"] = cur_pts
            return
        guesses_today.append(pid)
        tr["guesses"].append({"playerid": pid, "num": raw_num, "ts": int(time.time()), "date": today_str})
        del tr["guesses"][:-30]
        pts = cur_pts - raw_num
        tr["guess_points"] = pts
        meta["itemnum"] = pts
        meta["ok"] = True
        payout = [(200000002, 5000 * min(raw_num, 10))]
        for aw_cid, aw_qty in payout:
            player_state._add_award_to_state(state, aw_cid, aw_qty)
        meta["awards"] = payout

    state = player_state.mutate_player(sess.uid, _mutate)
    pkts: list[tuple[str, int, bytes]] = [
        (
            "SEND",
            36816,
            proto_schema.encode_by_id(36816, {"suc": 1 if meta["ok"] else 0, "itemnum": meta["itemnum"]}),
        )
    ]
    if meta["awards"]:
        pkts.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    return pkts


def _handle_16819_tournament_redbag(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16819, body) if body else {}
    rtype = int(req.get("type", 1) or 1)
    meta: dict[str, Any] = {"awards": [], "num": 0}

    def _mutate(state: dict[str, Any]) -> None:
        tr = _ensure_tournament(state)
        today_str = time.strftime("%Y-%m-%d")
        if str(tr.get("redbag_date", "") or "") != today_str:
            tr["redbag_date"] = today_str
            tr["redbags"] = []
        key = f"rb_{rtype}"
        if 1 <= rtype <= 5 and key not in tr["redbags"]:
            tr["redbags"].append(key)
            player_state._add_award_to_state(state, 200000003, 88)
            meta["awards"] = [(200000003, 88)]
        meta["num"] = len(tr["redbags"])

    state = player_state.mutate_player(sess.uid, _mutate)
    packets: list[tuple[str, int, bytes]] = []
    if meta["awards"]:
        packets.extend(handlers.push_award_and_sync(state, meta["awards"], award_type=1, kind="PUSH"))
    packets.append(("SEND", 36819, proto_schema.encode_by_id(36819, {"type": rtype, "num": meta["num"]})))
    return packets


def _handle_16820_tournament_redbag_record(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(16820, body) if body else {}
    state = player_state.load_player(sess.uid)
    pname = str((state.get("role") or {}).get("role_name") or (state.get("role") or {}).get("name") or "山海少侠")
    tr = _ensure_tournament(state)
    record = [(pname, "88")] if tr.get("redbags") else [("山海锦标赛", "88")]
    return [
        (
            "SEND",
            36820,
            proto_schema.encode_by_id(36820, {"success": 1, "record": record}),
        )
    ]


def _handle_16821_tournament_my_jilu(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16821, body) if body else {}
    typenum = int(req.get("typenum", 1) or 1)
    state = player_state.load_player(sess.uid)
    tr = _ensure_tournament(state)
    return [
        (
            "SEND",
            36821,
            proto_schema.encode_by_id(
                36821,
                {
                    "typenum": typenum,
                    "jimes": list(tr.get("records") or []),
                    "ranks": str(tr.get("rank", 50)),
                },
            ),
        )
    ]


def _handle_16822_tournament_gj_guess(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    _ = proto_schema.decode_by_id(16822, body) if body else {}
    state = player_state.load_player(sess.uid)
    role = state.get("role") or {}
    my_entry = _tournament_rank_info(
        1, str(role.get("player_id", 10001)), str(role.get("role_name") or role.get("name") or "山海少侠"), "100"
    )
    npc_entry = _tournament_rank_info(2, "100002", "九天玄女", "95")
    return [
        (
            "SEND",
            36822,
            proto_schema.encode_by_id(
                36822,
                {
                    "last_guess": [npc_entry],
                    "my_guess": [my_entry],
                    "all_guess": [my_entry, npc_entry],
                },
            ),
        )
    ]


def _handle_16823_tournament_video(sess: Any, body: bytes) -> list[tuple[str, int, bytes]]:
    req = proto_schema.decode_by_id(16823, body) if body else {}
    vid = str(req.get("video_id", "") or "")
    state = player_state.load_player(sess.uid)
    vids = state.get("battle_videos") or {}
    fight_dict = vids.get(vid) if isinstance(vids, dict) else None
    if not isinstance(fight_dict, dict):
        p_cfg = config_loader.get_table("partnerConfig") or {}
        t_pool = [
            int(k) for k, r in sorted(p_cfg.items())
            if str(k).isdigit() and isinstance(r, dict) and int(r.get("quality", 0) or 0) >= 5 and r.get("atk_id") and r.get("skin_id") and not str(k).startswith("120000")
        ] or [12020812, 12010105, 12011012, 12030112, 12011512]
        v_rng = random.Random(16823 * 31 + sum(ord(c) for c in vid))
        fight_dict = battle_engine.solve_generic_battle(
            state,
            enemy_cids=v_rng.sample(t_pool, min(5, len(t_pool))),
            fight_type=407,
            battle_id=407016823,
            rname="锦标赛录像回放",
            enemy_scale=0.65,
        )
    return [("PUSH", 50001, proto_schema.encode_by_id(50001, {**fight_dict, "is_video": 1}))]


def register(handlers_dict: dict[int, Any]) -> None:
    """Register recruit, partner-evolution, theme-recruit, mini-game, fire, and tournament handlers."""
    handlers_dict[10601] = _handle_10601_recruit_info
    handlers_dict[10602] = _handle_10602_recruit_get
    handlers_dict[10603] = _handle_10603_jinhua_send
    handlers_dict[10604] = _handle_10604_jinhua_act
    handlers_dict[10605] = _handle_10605_jinhua_rest
    handlers_dict[10606] = _handle_10606_recruit_tip10
    handlers_dict[11118] = _handle_11118_act_partner_form
    handlers_dict[11119] = _handle_11119_wufu_hecheng
    handlers_dict[11120] = _handle_11120_chose_theme
    handlers_dict[11121] = _handle_11121_theme_recruit_chose
    handlers_dict[11128] = _handle_11128_show_client_info
    handlers_dict[11129] = _handle_11129_devour_mini_game
    handlers_dict[11130] = _handle_11130_compound_mini_game
    handlers_dict[11131] = _handle_11131_mini_games_level
    handlers_dict[11132] = _handle_11132_act_partner_info
    handlers_dict[11136] = _handle_11136_zhuchuang_info
    handlers_dict[11137] = _handle_11137_zhuchuang_match
    handlers_dict[11138] = _handle_11138_zhuchuang_pk
    handlers_dict[11139] = _handle_11139_zhuchuang_vote
    handlers_dict[11140] = _handle_11140_zhuchuang_send
    handlers_dict[11141] = _handle_11141_zhuchuang_zan
    handlers_dict[11142] = _handle_11142_zhuchuang_award
    handlers_dict[16802] = _handle_16802_tournament_info
    handlers_dict[16803] = _handle_16803_tournament_shanhai
    handlers_dict[16804] = _handle_16804_tournament_buy
    handlers_dict[16805] = _handle_16805_tournament_match
    handlers_dict[16806] = _handle_16806_tournament_fight
    handlers_dict[16807] = _handle_16807_tournament_record
    handlers_dict[16808] = _handle_16808_tournament_task
    handlers_dict[16809] = _handle_16809_tournament_shop
    handlers_dict[16811] = _handle_16811_tournament_race
    handlers_dict[16812] = _handle_16812_tournament_huanyu
    handlers_dict[16813] = _handle_16813_tournament_competition
    handlers_dict[16814] = _handle_16814_tournament_zan
    handlers_dict[16815] = _handle_16815_tournament_myguess
    handlers_dict[16816] = _handle_16816_tournament_touzhu
    handlers_dict[16819] = _handle_16819_tournament_redbag
    handlers_dict[16820] = _handle_16820_tournament_redbag_record
    handlers_dict[16821] = _handle_16821_tournament_my_jilu
    handlers_dict[16822] = _handle_16822_tournament_gj_guess
    handlers_dict[16823] = _handle_16823_tournament_video
    handlers_dict[17801] = _handle_17801_fire_info
    handlers_dict[17802] = _handle_17802_fire_guess
    handlers_dict[17803] = _handle_17803_fire_myfight
    handlers_dict[17804] = _handle_17804_fire_zan
    handlers_dict[17805] = _handle_17805_fire_match
    handlers_dict[17806] = _handle_17806_fire_record
    handlers_dict[17807] = _handle_17807_fire_rule
    handlers_dict[17809] = _handle_17809_fire_guess_info
