# Wave 21 全项目端到端统一大扫荡与零遗漏最终核检规范

> 审计依据：`tools/gfsync/verify_all_activities_e2e.py`（`6,997` 行）、`docs/activities_audit/*.md`（`21` 份规范）、`mockserver/test_*.py`（`36+` 套单测）、`mockserver/save_shjtest.json`。

---

## 一、Layer 1：全仓库单测与静态语法终极大扫荡

1. **全量语法与脚本编译检查（全部 exit `0`）**：
   - `python -m py_compile` 覆盖 `mockserver/*.py`、`mockserver/handlers/*.py`、`tools/gfsync/verify_all_activities_e2e.py`；
   - `node --check mockserver/official_2026_compat.js`；
   - `http://127.0.0.1:8810/index_nav.html` 全部内联 `<script>` 块通过 `node --check`（`INLINE_NODE_CHECK_OK`）。
2. **全仓库 36+ 套 `unittest` 无过滤统一跑通（0 FAIL / 0 ERROR / 0 SKIP）**：
   - 统一执行 `python -m unittest discover -s mockserver -p "test_*.py" -v`（覆盖 `test_official_2026*.py` + `test_base_function_2026.py` + `test_activity_business_2026.py` + `test_formula_engine.py` + `test_mobile_cache.py` + `test_partner_sys.py` + `test_core_infra.py` + `test_e2e_all_systems.py` + `test_economy_sys.py` + `test_gameplay_sys.py` + `test_social_world.py` + `test_track_b_combat_economy.py` + Wave 20 稳定性压测 `test_official_2026_stability_wave20.py`）；
   - **硬性禁令**：核查测试目录无遗留临时 `save_*_tmp*.json` / `save___*` 垃圾存档（`setUp`/`tearDown` 自净），`mockserver/save_shjtest.json` 保持 `79153 B`（`mtime: 2026-12-18 21:21:39`）零变更。

---

## 二、Layer 2 & Layer 3：Playwright 全波次端到端大扫荡（`--wave all` + `11..20` + `--verify-persist`）

1. **双进程干净重启门禁**：
   - 通过 `tools/gfsync/restart_http_activity.py`（`127.0.0.1:8810`）与 `tools/gfsync/restart_ws_activity.py`（`127.0.0.1:8811`）重新拉起，确认双端口 `LISTENING` 且启动日志无异常。
2. **隔离账号（`uid=shj_act_verify`）端到端全波次串行大扫荡**：
   - 为避免跨波次运行间长流程超时或状态串扰，按以下分组依次执行并全部留存 JSON + 实屏截图（每组严格校验 `total_page_errors=[]`, `total_http_errors=[]`, `total_console_errors=[]`）：
     - **A. 活动主集（232 项）**：`--wave all`（Waves 1–10: `120/120`）、`--wave 11`（`6/6`）、`--wave 11a`（`8/8`）、`--wave 11b`（`20/20`）、`--wave 12`（`18/18`）、`--wave 13`（`20/20`）、`--wave 14`（`20/20`）、`--wave 15`（`20/20`）；
     - **B. 跨周期与深水系统专题（Waves 16–20）**：`--wave 16`（`9/9` 飞升/高天数/过期）、`--wave 17`（`8/8` 补包+神兵/万神殿/时装/灵宝/仙脉/王者/迷雾）、`--wave 18`（`4/4` 阵法/仙侣神魔/山海/封神战场）、`--wave 19`（`8/8` 伙伴回退/日历/无尽试炼/神魔道/竞技场/红点）、`--wave 20`（消消乐/宗族/成就/排行/转盘/特权/商店）；
     - **C. 跨重启持久化闭环**：`--verify-persist`（`A=10/10, C=10/10, disk_eq=True, diffs=[]`）。
3. **残余浅分支排查（`verify_all_activities_e2e.py:2814` 等）**：
   - 大扫荡前复查 `verify_all_activities_e2e.py` 全文件不再引入任何 `or True` / 硬编码 `"ok": True`，对 `L2814` (`jump_btn_click`) 仅在“当页无领奖按钮而触发跳窗点击”时记录真实弹窗/路由变化，确保零伪绿项。

---

## 三、全仓资产完整性与只读边界最终核检清单

1. **主配置表全集闭合复核**：`activityConfig` 全表 `3,141` 条数字 ID `11102` + 独立入口 100% 闭合，2026 深水系统表（Wave 17 `48+` 张 + Wave 18 `32` 张）接入无遗漏。
2. **保护边界终核**：
   - `client/` 原始官方/旧端目录零修改；
   - `mockserver/save_shjtest.json` 零修改（`2026-12-18 21:21:39`, `79153 B`）；
   - `mockserver/handlers` 全量接口 0 `TODO`/`placeholder` 裸占位，Node/Chrome 端到端全链 `0 pageerror / 0 http>=400 / 0 console_error`。
