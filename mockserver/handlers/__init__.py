"""Subsystem handler plugin loader and state-sync packet builders for 山海经 mock server."""

from __future__ import annotations

import importlib
import os
import sys
from typing import Any

_HANDLERS_DIR = os.path.dirname(os.path.abspath(__file__))
_MOCK_DIR = os.path.dirname(_HANDLERS_DIR)
if _MOCK_DIR not in sys.path:
    sys.path.insert(0, _MOCK_DIR)

import config_loader
import player_state
import proto_schema

SUBSYSTEM_MODULES: tuple[str, ...] = (
    "partner_handlers",
    "synth_handlers",
    "recruit_handlers",
    "shop_bag_handlers",
    "mail_welfare_handlers",
    "pve_handlers",
    "pvp_handlers",
    "task_rank_handlers",
    "guild_social_handlers",
    "world_init_handlers",
    "late_systems_handlers",
)


def register_all(handlers_dict: dict[int, Any]) -> list[str]:
    """Import all existing subsystem modules in ``SUBSYSTEM_MODULES`` and call ``register(handlers_dict)``."""
    loaded: list[str] = []
    pkg = __name__
    for mod_name in SUBSYSTEM_MODULES:
        full_name = f"{pkg}.{mod_name}"
        try:
            mod = importlib.import_module(full_name)
        except ModuleNotFoundError as exc:
            if exc.name in (full_name, mod_name):
                continue
            raise
        register_fn = getattr(mod, "register", None)
        if callable(register_fn):
            register_fn(handlers_dict)
            loaded.append(mod_name)
    return loaded


def _normalize_bag_items_for_proto(bag: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in bag or []:
        cid = int(item.get("cid", 0))
        itype = item.get("type")
        if itype is None:
            itype = player_state._infer_bag_type(cid)
        entry = dict(item)
        entry["action"] = int(entry.get("action", 0))
        entry["uid"] = str(entry.get("uid", f"item_{cid}"))
        entry["cid"] = cid
        entry["count"] = int(entry.get("count", 1))
        entry["level"] = int(entry.get("level", 1))
        entry["type"] = int(itype)
        out.append(entry)
    return out


def encode_team_packet(state: dict[str, Any], team_id: int = 1) -> bytes:
    """Encode Res_Team_List (50005) for ``team_id`` using ``proto_schema``."""
    team = (state.get("teams") or {}).get(str(team_id), {})
    return proto_schema.encode_by_id(
        50005,
        {
            "team": int(team.get("team_id", team_id)),
            "form": {
                "form_id": int(team.get("form_id", 1)),
                "form_list": team.get("form_list", []),
                "combat": int(team.get("combat", 0)),
                "jialiid": int(team.get("jialiid", 0)),
            },
        },
    )


def push_full_sync(state: dict[str, Any], kind: str = "PUSH") -> list[tuple[str, int, bytes]]:
    """Build standard 50002/50003/50004/50005 state-sync packet tuple list."""
    return [
        (kind, 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(state)})),
        (
            kind,
            50003,
            proto_schema.encode_by_id(
                50003,
                {"items": _normalize_bag_items_for_proto(state.get("bag", [])), "type": 1},
            ),
        ),
        (kind, 50004, proto_schema.encode_by_id(50004, {"partner_list": state.get("partners", [])})),
        (kind, 50005, encode_team_packet(state, team_id=1)),
    ]


def push_award_and_sync(
    state: dict[str, Any],
    awards: Any,
    award_type: int = 1,
    kind: str = "PUSH",
) -> list[tuple[str, int, bytes]]:
    """Build 50006 (Res_Award) + 50002/50003/50004 sync packets."""
    cid_list: list[tuple[str, str]] = []
    for entry in awards or []:
        if isinstance(entry, dict):
            cid = str(entry.get("cid", entry.get("key", "")))
            cnt = str(entry.get("count", entry.get("value", 0)))
        else:
            cid = str(entry[0])
            cnt = str(entry[1])
        if cid:
            cid_list.append((cid, cnt))

    return [
        (kind, 50006, proto_schema.encode_by_id(50006, {"cid_list": cid_list, "type": int(award_type)})),
        (kind, 50002, proto_schema.encode_by_id(50002, {"contents": player_state.get_role_kv(state)})),
        (
            kind,
            50003,
            proto_schema.encode_by_id(
                50003,
                {"items": _normalize_bag_items_for_proto(state.get("bag", [])), "type": 1},
            ),
        ),
        (kind, 50004, proto_schema.encode_by_id(50004, {"partner_list": state.get("partners", [])})),
    ]


def normalize_awards(raw_awards: Any) -> list[tuple[int, int]]:
    """Normalize ``[[cid, cnt], ...]`` or ``[{"cid": ..., "count": ...}, ...]`` or ``{cid: cnt}``."""
    out: list[tuple[int, int]] = []
    if isinstance(raw_awards, dict):
        items = raw_awards.items()
    else:
        items = raw_awards or []
    for entry in items:
        if isinstance(entry, dict):
            cid = int(entry.get("cid", entry.get("key", 0)) or 0)
            cnt = int(entry.get("count", entry.get("value", 0)) or 0)
        else:
            cid = int(entry[0] or 0)
            cnt = int(entry[1] or 0)
        if cid > 0 and cnt > 0:
            out.append((cid, cnt))
    return out


def grant_awards(
    state: dict[str, Any],
    raw_awards: Any,
    *,
    grant_partners: bool = False,
) -> list[tuple[int, int]]:
    """Apply normalized awards to ``state`` and return ``[(cid, count), ...]``."""
    awards = normalize_awards(raw_awards)
    partner_cfg = config_loader.get_table("partnerConfig") if grant_partners else None
    for cid, cnt in awards:
        if partner_cfg is not None and str(cid) in partner_cfg:
            for _ in range(min(20, cnt)):
                player_state.add_partner(state, cid, level=1, star=0)
        else:
            player_state._add_award_to_state(state, cid, cnt)
    return awards


def get_player_combat(state: dict[str, Any]) -> int:
    """Return active team 1 combat power, falling back to top-5 partners."""
    combat = int(((state.get("teams") or {}).get("1") or {}).get("combat", 0) or 0)
    if combat <= 0:
        combat = sum(int(p.get("power", 0) or 0) for p in (state.get("partners") or [])[:5])
    return combat

