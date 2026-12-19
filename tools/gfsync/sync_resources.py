"""Full mirror of the captured official 2026 resource map (resumable, MD5-checked).

The official resmap maps logical paths like /card_v37/12060105.png to content-addressed
files at https://shjht01.shxyou.com/h5/res/<md5><ext>.  This script downloads the
unique files only and verifies that the 32-hex stem really is the MD5 of the bytes.

    python -X utf8 tools/gfsync/sync_resources.py --workers 24

On interruption run the same command again: good files are skipped.  State lives in
resource_sync.json.  This only fetches public static assets, no login or game calls.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "tools" / "gfsync" / "official_2026"
RESMAP = OUT / "resmap.json"
STATE = OUT / "resource_sync.json"
DEST = OUT / "h5" / "res"
BASE = "https://shjht01.shxyou.com/h5/res/"
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://shjht01.shxyou.com/h5/game_shj/"}


def write_state(state: dict) -> None:
    tmp = STATE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(STATE)


def one(args: tuple[str, str]) -> tuple[str, str, int]:
    """Return (md5file, status, size). status: ok | failed:<reason>."""
    name, _ = args
    path = DEST / name
    stem = name.rsplit(".", 1)[0]
    try:
        if path.is_file() and path.stat().st_size > 0:
            data = path.read_bytes()
            if hashlib.md5(data).hexdigest() == stem:
                return name, "ok", len(data)
        for attempt in range(4):
            try:
                req = urllib.request.Request(BASE + name, headers=HEADERS)
                with urllib.request.urlopen(req, timeout=45) as response:
                    data = response.read()
                if hashlib.md5(data).hexdigest() != stem:
                    raise ValueError("md5 mismatch")
                tmp = path.with_name(path.name + ".part")
                tmp.write_bytes(data)
                tmp.replace(path)
                return name, "ok", len(data)
            except Exception as exc:  # retry transient network errors
                if attempt == 3:
                    return name, f"failed:{type(exc).__name__}:{str(exc)[:120]}", 0
                time.sleep(1.5 * (attempt + 1))
    except Exception as exc:
        return name, f"failed:{type(exc).__name__}:{str(exc)[:120]}", 0
    return name, "failed:unknown", 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=24)
    ap.add_argument("--limit", type=int, default=0, help="debug only; leave 0 for all")
    args = ap.parse_args()

    resmap = json.loads(RESMAP.read_text(encoding="utf-8"))
    unique = sorted(set(resmap.values()))
    if args.limit:
        unique = unique[: args.limit]
    DEST.mkdir(parents=True, exist_ok=True)
    state = {
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "source_map": str(RESMAP.relative_to(ROOT)).replace("\\", "/"),
        "source_base": BASE,
        "total_entries": len(resmap),
        "unique_files": len(set(resmap.values())),
        "target_dir": str(DEST.relative_to(ROOT)).replace("\\", "/"),
        "done": 0, "ok": 0, "failed": [], "total_bytes": 0, "complete": False,
    }
    write_state(state)

    started = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for i, (name, status, size) in enumerate(pool.map(one, ((n, "") for n in unique), chunksize=1), 1):
            state["done"] = i
            if status == "ok":
                state["ok"] += 1
                state["total_bytes"] += size
            else:
                state["failed"].append({"file": name, "error": status})
            if i % 500 == 0:
                state["elapsed_s"] = round(time.time() - started, 1)
                write_state(state)
                print(f"{i}/{len(unique)} ok={state['ok']} fail={len(state['failed'])} "
                      f"bytes={state['total_bytes'] / 1e9:.2f}GB elapsed={state['elapsed_s']}s", flush=True)

    state["complete"] = not state["failed"] and state["ok"] == len(unique)
    state["elapsed_s"] = round(time.time() - started, 1)
    state["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    write_state(state)
    print("DONE", state["ok"], "of", len(unique), "failed", len(state["failed"]),
          "bytes", state["total_bytes"], "elapsed", state["elapsed_s"], flush=True)
    if state["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
