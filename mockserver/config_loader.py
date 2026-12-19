"""Zero-dependency config loader for 山海经 (config.data ZIP archive)."""

from __future__ import annotations

import bisect
import json
import os
import sys
import threading
import zipfile
from typing import Any

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

import formula_engine

CONFIG_DATA_PATH = r"E:\com\山海经\client\h5\client_config\config\config.data"
OFFICIAL_2026_CONFIG_PATH = r"E:\com\山海经\tools\gfsync\official_2026\config.data"

_TABLES_LOCK = threading.RLock()
_TABLES_CACHE: dict[str, dict[str, Any]] | None = None
_EXPLORE_SORTED_IDS: list[int] | None = None


def _entry_sort_key(name: str) -> tuple[int, str]:
    if name.startswith("config_"):
        suffix = name[7:]
        if suffix.isdigit():
            return (int(suffix), name)
    return (10**9, name)


_MERGE_TABLES = ("activityConfig", "partnerFetterConfig", "partnerSkinConfig")


def _read_zip_tables(zip_path: str, dest: dict[str, dict[str, Any]]) -> None:
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = sorted(zf.namelist(), key=_entry_sort_key)
        for name in names:
            raw = zf.read(name).decode("utf-8")
            chunk = json.loads(raw)
            if isinstance(chunk, dict):
                for k, v in chunk.items():
                    if k in _MERGE_TABLES and isinstance(dest.get(k), dict) and isinstance(v, dict):
                        dest[k].update(v)
                    else:
                        dest[k] = v


def load_all_tables() -> dict[str, dict[str, Any]]:
    """Load and cache config tables (2020 base + official 2026 overlay when present)."""
    global _TABLES_CACHE, _EXPLORE_SORTED_IDS
    with _TABLES_LOCK:
        if _TABLES_CACHE is not None:
            return _TABLES_CACHE

        tables: dict[str, dict[str, Any]] = {}
        _read_zip_tables(CONFIG_DATA_PATH, tables)
        if os.path.isfile(OFFICIAL_2026_CONFIG_PATH) and os.path.getsize(OFFICIAL_2026_CONFIG_PATH) > 0:
            _read_zip_tables(OFFICIAL_2026_CONFIG_PATH, tables)

        ac_tbl = tables.get("activityConfig")
        if isinstance(ac_tbl, dict):
            for row in ac_tbl.values():
                if isinstance(row, dict) and "label" not in row:
                    def_key = str(row.get("server_default") or "server_tag_default")
                    lbl = row.get(def_key) or row.get("server_tag_default") or row.get("server_tag_1")
                    if isinstance(lbl, dict):
                        row["label"] = lbl

        _TABLES_CACHE = tables
        explore_tbl = tables.get("exploreConfig", {})
        _EXPLORE_SORTED_IDS = sorted(int(k) for k in explore_tbl.keys() if str(k).isdigit())
        return _TABLES_CACHE


def get_activity_variant(act_row: Any, variant: str | None = None) -> dict[str, Any]:
    """Resolve the official activity variant (server_default -> server_tag_*).

    2026 activityConfig keeps day tasks, awards, sign_day and similar
    structures under server_tag_default / server_tag_1 etc, rather than as
    direct row fields. Keep old flat label only where the selected new variant
    doesn't define that key; 2026 data must never be shadowed by stale 2020 data.
    """
    if not isinstance(act_row, dict):
        return {}
    out = dict(act_row)
    default_key = act_row.get("server_default")
    if not isinstance(default_key, str) or not isinstance(act_row.get(default_key), dict):
        default_key = "server_tag_default" if isinstance(act_row.get("server_tag_default"), dict) else None
    selected: dict[str, Any] | None = None
    if isinstance(default_key, str) and isinstance(act_row.get(default_key), dict):
        selected = act_row[default_key]
        out.update(selected)
    if variant is not None and str(variant) in ("1", "2"):
        tag = act_row.get("server_tag_" + str(variant))
        if isinstance(tag, dict):
            selected = tag
            out.update(tag)
    # 2026 selected variant explicitly owns these keys, even when the value is []/{};
    # do not fall back to a stale top-level label from the 2020 base in that case.
    if selected is not None and "label" in selected and "label" in act_row:
        out["label"] = selected["label"]
    return out


def get_activity_row(act_id: int | str, variant: str | None = None) -> dict[str, Any]:
    """Return the variant-resolved activityConfig row for ``act_id``."""
    ac = get_table("activityConfig")
    return get_activity_variant(ac.get(str(act_id)) or {}, variant=variant)


def get_table(name: str) -> dict[str, Any]:
    """Return a single config table by name (empty dict if missing)."""
    return load_all_tables().get(name, {})


def get_partner_combat_spec(
    cid: int | str,
    level: int = 65,
    star: int = 6,
    camp_bonus: dict[str, float] | None = None,
    extra_attrs: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compute partner combat stats, verified skin carry, basic atk_id, and active skills."""
    tables = load_all_tables()
    return formula_engine.compute_partner_stats(
        cid=cid,
        level=level,
        star=star,
        tables=tables,
        camp_bonus=camp_bonus,
        extra_attrs=extra_attrs,
    )


def get_coefficients() -> dict[str, float]:
    """Return all 45 official battle coefficients (10001..10045)."""
    return formula_engine.load_coefficients(get_table("coefficientConfig"))


def get_stage_info(fb_id: int) -> dict[str, Any]:
    """Return exploreConfig entry for fb_id."""
    explore_cfg = get_table("exploreConfig")
    key = str(int(fb_id))
    if key not in explore_cfg:
        raise KeyError(f"Unknown exploreConfig fb_id: {fb_id}")
    return dict(explore_cfg[key])


def get_next_fb_id(fb_id: int) -> int:
    """Return the next stage ID in sorted exploreConfig keys, or keep last ID."""
    load_all_tables()
    ids = _EXPLORE_SORTED_IDS or []
    if not ids:
        return int(fb_id)
    target = int(fb_id)
    idx = bisect.bisect_right(ids, target)
    if idx >= len(ids):
        return ids[-1]
    return ids[idx]
