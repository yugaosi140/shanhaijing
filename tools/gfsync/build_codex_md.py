"""Build the readable Markdown codex from the captured official 2026 config.

Reads only files under tools/gfsync/official_2026/. The codex slice follows the
client's GameCache.PartnerCache.getTujianList() filter: partnerConfig.show != 1.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "tools" / "gfsync" / "official_2026"
OUT = ROOT / "docs" / "山海经异兽录_六周年官服全种族图鉴.md"


def load_config(path: Path) -> dict:
    tables: dict = {}
    with zipfile.ZipFile(path) as archive:
        names = sorted(
            (n for n in archive.namelist() if re.fullmatch(r"config_\d+", n)),
            key=lambda n: int(n.rsplit("_", 1)[1]),
        )
        for name in names:
            tables.update(json.loads(archive.read(name).decode("utf-8")))
    return tables


def clean_word(value: str) -> str:
    text = re.sub(r"<[^>]+>", "", value or "").replace("\r", "")
    parts = [re.sub(r"[ \t]+", " ", part).strip() for part in text.split("\n")]
    return " · ".join(part for part in parts if part)


def skill_names(partner: dict, tables: dict) -> str:
    """Return one base-level name per skill group, in group order."""
    found = []
    groups = partner.get("skill_group") or {}
    for key in sorted(groups, key=lambda x: int(x)):
        level_map = groups[key]
        name = ""
        for level in sorted(level_map, key=lambda x: int(x)):
            skill_id = str(level_map[level])
            name = (tables.get("skillConfig", {}).get(skill_id) or {}).get("name") or \
                   (tables.get("passiveSkillConfig", {}).get(skill_id) or {}).get("name") or ""
            if name:
                break
        if name:
            name = re.sub(r"\s*Lv\.\d+\s*$", "", name).strip()
            if name not in found:
                found.append(name)
    return " / ".join(found) if found else "—"


def cell(value: object) -> str:
    if value is None:
        return "—"
    return str(value).replace("|", "\\|").replace("\n", " ")


def main() -> None:
    tables = load_config(BASE / "config.data")
    old_tables = load_config(ROOT / "client" / "h5" / "client_config" / "config" / "config.data")
    resmap = json.loads((BASE / "resmap.json").read_text(encoding="utf-8"))
    manifest = json.loads((BASE / "manifest.json").read_text(encoding="utf-8"))

    pc = tables["partnerConfig"]
    codex = [v for v in pc.values() if str(v.get("show")) != "1"]
    old_codex = [v for v in old_tables["partnerConfig"].values() if str(v.get("show")) != "1"]

    camp_names = tables["basicsTextConfig"]["config"]["text_2"]
    # Stable, readable order: camp number, then qualification high→low, CID ascending.
    codex.sort(key=lambda v: (v["camp"], -(v.get("qualification") or 0), v["id"]))
    by_camp = {c: [v for v in codex if v["camp"] == c] for c in (1, 2, 3, 4, 5, 6)}

    # ------------------------------------------------------------------ header
    lines = [
        "# 山海经异兽录 · 六周年官服新版全种族图鉴",
        "",
        "> 2026-12-18 官服 H5 配置快照 · 新版 `partnerConfig` 按客户端图鉴口径筛出 **186 条**",
        "",
        "| 版本项 | 值 |",
        "|---|---|",
        f"| 客户端 `client_version_code` | `{manifest['server_data']['client_version_code']}` |",
        f"| 配置 `config_version_code` | `{manifest['server_data']['config_version_code']}` |",
        f"| 资源 `resource_version_code` | `{manifest['server_data']['resource_version_code']}` |",
        "",
        "**来源**：官服公开[区服接口](https://apishj.shxyou.com/api/Plat/getIpPort/platform_identify/junhai/channel_identify/1000/version_code/1.0/server_index/1) → 官方 CDN 的 `config.data`、`res_map/map_<资源版本>.json`。"
        "原始文件、SHA-256 与抓取脚本见 [抓取说明](../tools/gfsync/README.md)。",
        "",
        "## 一、图鉴统计",
        "",
        "| 阵营编号 | 阵营 | 图鉴条目 | 占比 |",
        "|---:|---|---:|---:|",
    ]
    total = len(codex)
    for c in (1, 2, 3, 4, 5, 6):
        n = len(by_camp[c])
        lines.append(f"| {c} | {camp_names[str(c)]} | {n} | {n / total:.1%} |")
    lines.append(f"| | **合计** | **{total}** | **100%** |")

    show_counts = Counter(str(v.get("show")) for v in codex)
    lines += [
        "",
        "**口径（可与客户端源码对上）**：新版客户端 `GameCache.PartnerCache.getTujianList()` 遍历 `partnerConfig`，"
        "只取 `show != 1` 的条目。新版 2,201 条 `partnerConfig` 中 `show != 1` 的为 186 条；"
        f"旧版 2020 快照按完全相同口径是 {len(old_codex)} 条。",
        "",
        "| `show` | 条数 | 备注 |",
        "|---:|---:|---|",
        f"| 101 | {show_counts.get('101', 0)} | 图鉴主体 |",
        f"| 102 | {show_counts.get('102', 0)} | — |",
        f"| 103 | {show_counts.get('103', 0)} | — |",
        f"| 104 | {show_counts.get('104', 0)} | — |",
        f"| 105 | {show_counts.get('105', 0)} | — |",
        f"| 999 | {show_counts.get('999', 0)} | — |",
        f"| 未配置（—） | {show_counts.get('None', 0)} | JS 的 `1 != undefined` 成立，仍会进图鉴列表 |",
        "",
        "> `show_fly` / `son_dlc` 是客户端按玩家 `fsStage`、DLC 状态追加的解锁门，不是图鉴配置筛除条件。本表是配置全集，不代表任一玩家此刻已解锁。"
        "`quality`、`plate`、`qualification` 为 `partnerConfig` 原值，不硬套旧 `quality_text`（它只覆盖 1–7，而新版 `quality` 出现 15、18）。"
        "`定位` 为 `word` 去 HTML 标签；`技能组` 取 `skill_group` 每组首个可解析技能名（去 `Lv.2/Lv.3` 重复）。"
        " 186 条里只有 **克苏恩** 的 `skill_group` 技能 ID（302710511 等）在 `skillConfig` / `passiveSkillConfig` 中查不到名字，因此该格显示 `—`。",
        "",
        "## 二、全种族图鉴（按阵营）",
        "",
    ]

    # ------------------------------------------------------------ camp tables
    for c in (1, 2, 3, 4, 5, 6):
        rows = by_camp[c]
        lines += [f"### {c} · {camp_names[str(c)]}（camp={c}，{len(rows)} 条）", "",
                  "| # | 异兽 | CID | same_id | 职业 | quality | plate | qualification | 定位 | 技能组 |",
                  "|---:|---|---:|---:|---|---:|---:|---:|---|---|"]
        for i, v in enumerate(rows, 1):
            lines.append(
                "| {i} | {name} | {cid} | {same} | {job} | {q} | {p} | {qual} | {word} | {skills} |".format(
                    i=i, name=cell(v.get("name")), cid=v["id"], same=cell(v.get("same_id")),
                    job=cell(v.get("name2")), q=cell(v.get("quality")), p=cell(v.get("plate")),
                    qual=cell(v.get("qualification")), word=cell(clean_word(v.get("word", ""))),
                    skills=cell(skill_names(v, tables)),
                )
            )
        lines.append("")

    # ------------------------------------------------------------ new camp note
    lines += ["## 三、第 6 阵营「创世」速览", "",
              "旧版 2020 快照只有 1–5 阵营；新版配置新增 camp=6 创世 15 条，全部在 `getTujianList()` 图鉴列表中：", ""]
    for i, v in enumerate(by_camp[6], 1):
        lines.append(f"{i}. **{v['name']}** — CID `{v['id']}` · {v.get('name2', '—')} · {clean_word(v.get('word', ''))}")
    lines += ["", "创世 15 条 = `quality`=5 的 9 位（伏羲、女娲、盘古、宙斯、赫拉、哈迪斯、幽冥主宰、毁灭之神、破坏之神，`show`=105）"
              " + `quality`=15 的 5 位（灵龙 / 魔狮 / 仙鹤 / 忒弥斯 / 克苏恩，`show` 未配置）"
              " + 神谕·盘古（`show`=102，`quality` 未配置）。", ""]

    # ------------------------------------------------------- verified artwork
    lines += ["## 四、原版卡面 & 立绘样例（已下载并目视核验）", "",
              "以下图来自官方 CDN，经 `resmap.json` 的逻辑路径 → MD5 → 实际文件验证：", ""]
    sample_rows = [
        ("伏羲", "伏羲_12060105_卡面.png", "伏羲_12060105_立绘.jpg"),
        ("女娲", "女娲_12060205_卡面.png", "女娲_12060205_立绘.jpg"),
        ("盘古", "盘古_12060305_卡面.png", "盘古_12060305_立绘.jpg"),
        ("黄帝", "黄帝_12044605_卡面.png", "黄帝_12044605_立绘.jpg"),
    ]
    lines += ["| 角色 | 官方卡面 | 官方立绘 |", "|---|---|---|"]
    for name, card, full in sample_rows:
        lines.append(f"| {name} | ![卡面](../tools/gfsync/official_2026/verified_samples/{card}) | ![立绘](../tools/gfsync/official_2026/verified_samples/{full}) |")
    lines += ["", "这 4 位的卡面、立绘、映射摘要与直链见 [manifest.json](../tools/gfsync/official_2026/manifest.json)。"
              "另有 1 张灰阶 `_n` 占位图与 1 张卡面副本留在 `verification_archive/`，不属于角色卡。", ""]

    # --------------------------------------------------------------- appendix
    lines += [
        "## 五、附：怎么复核",
        "",
        "```powershell",
        "& 'C:\\Users\\Administrator\\AppData\\Local\\Programs\\Python\\Python312\\python.exe' -X utf8 tools\\gfsync\\fetch_official.py --verify-only",
        "& 'C:\\Users\\Administrator\\AppData\\Local\\Programs\\Python\\Python312\\python.exe' -X utf8 tools\\gfsync\\build_codex_md.py",
        "```",
        "",
        "- 原始配置：`tools/gfsync/official_2026/config.data`（491 张表，35 个 ZIP 条目，CRC 通过）",
        "- 资源映射：`tools/gfsync/official_2026/resmap.json`（66,534 条）",
        "- 抓取摘要：`tools/gfsync/official_2026/manifest.json`（4 份来源文件 SHA-256、8 份样例）",
        "- 全表统计：`tools/gfsync/official_2026/capture_audit.json`（`partnerConfig` 2,201 行、`partnerSkinConfig` 286 行）",
        "",
        "> 边界：这是按新版 `config.data` 还原的「配置版」图鉴文档，尚未改 `config_loader`、尚未接入客户端，也没有在登录后验证图鉴 UI、抽卡与上阵。"
        " 素材方面只逐张验证了上面 4 位的 8 张原图；其余条目的资源只在 `resmap.json` 中核对过路径（186 条中 183 条有 `/card_v37/<id>.png` 的映射），不等于逐张下载审查。",
        "",
    ]

    missing_skill = [v["name"] for v in codex if skill_names(v, tables) == "—"]
    assert missing_skill == ["克苏恩"], missing_skill
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes); codex entries={total}; camps=" +
          ", ".join(f"{c}:{len(by_camp[c])}" for c in (1, 2, 3, 4, 5, 6)))


if __name__ == "__main__":
    main()
