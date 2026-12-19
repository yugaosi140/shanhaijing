"""Extract the captured official 2026 config.data ZIP into readable per-table JSON.

Useful for search/diff; the original ZIP remains in official_2026/config.data.
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "tools" / "gfsync" / "official_2026"
ZIP_PATH = OUT / "config.data"
DEST = OUT / "config_tables"


def main() -> None:
    tables: dict = {}
    with zipfile.ZipFile(ZIP_PATH) as archive:
        names = sorted((n for n in archive.namelist() if n.startswith("config_")),
                       key=lambda n: int(n.split("_")[-1]))
        for name in names:
            tables.update(json.loads(archive.read(name).decode("utf-8")))
    DEST.mkdir(parents=True, exist_ok=True)
    for name, value in tables.items():
        (DEST / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {len(tables)} tables to {DEST}; bytes={sum(p.stat().st_size for p in DEST.glob('*.json'))}")


if __name__ == "__main__":
    main()
