# Wave 20 遗留 B 类双大套单测收口与并发/内存/长线稳定性验收规范

> 审计依据：`scratch/w20_audit.txt`（`test_social_world.py` `22F+1E / 50`、`test_track_b_combat_economy.py` `11F+3E / 52`）、`player_state.py`、`mock_ws.py`、`mock_center.py`、`pve_handlers.py`。

---

## 一、`test_social_world.py`（`22F + 1E / 50`）逐条分拣清单

1. **P0 真服务端逻辑 / 边界缺陷（10 项，Must-Fix，严禁靠改断言掩盖）**：
   - **商店扣费与落盘（`test_r7_closed_loop:1905` & `test_r7_review_fixes:2000`）**：`11402` 购买后仙玉未扣减 `200`（`50000 != 49800`）且 `shop["bought"]` 缺 `'8002001'`（`KeyError`）；
   - **死红点残留（`test_r22a_31day:4848`）**：Day1 出现 `50010` 死红点 `1050401=1`（需修 `compute_server_reddots`）；
   - **消消乐越界未钳位（`test_r22a_audit:4965`）**：旧档 `xxl_lv=31` 调用 `19805` 仍返回 `31 != 30`；
   - **活动日历回写截断（`test_round10:185`）**：`11126` 写入 `"7#1_8#1"` 回包仅剩 `"7#1"`；
   - **成就领奖同步（`test_daily_achievement_and_fuyuan:102`）**：`12503` 领 `idx=25` 后 `32501.get_list` 为空 `[]`；
   - **宗族任务/BOSS 日常推进（`test_r17a:3455` & `test_round8:1009`）**：`11816` 捐献未推 `11813` 任务 `2`，`11823` 未推 `12501` 日常 `daily_pro["8"]`；
   - **聊天道具展示（`test_r21a:4460`）**：`11304` 发 `203000002` 未渲染 `"赤金蛋"`；
   - **转盘上限返回码（`test_r23a:5089`）**：`11147(type=2)` 满次数返回 `-1 != 0`；
   - **神器榜多节点（`test_r16a:3298`）**：`11707` `ranks` 仅 `1` 条 `< 4`。
2. **2020 -> 2026 配置/协议演进对齐（13 项，核实 2026 契约后重标单测）**：
   - `test_r10`（`9000005` 2026 前置任务条件）、`test_r12`（`9000641` `lock`）、`test_wave2b` / `test_r8`（`4220101` `11109` 2026 契约）、`test_r9_domain_c`（`9000301` `day` 门禁）、`test_r9_domain_d`（`save_shjtest.json` 币值变更）、`test_guild_lifecycle` / `test_round11` / `test_r9_domain_b`（`11823` 宗族 BOSS 2026 次数/回包）、`test_round17` / `test_round19`（`18602` 返回 `38602` 非 `50006`）、`test_wave5b`（2026 多子系统对齐）。

---

## 二、`test_track_b_combat_economy.py`（`11F + 3E / 52`）逐条分拣清单

1. **P0 真服务端逻辑 / 校验缺陷（11 项，Must-Fix）**：
   - **`pve_handlers.py:2780`（`test_29_r23b` ERROR）**：`_build_xl_trial_payload` 中 `tfb.get("trials")` 在 `tfb` 为 `str` 时抛 `AttributeError`，需补 `isinstance(..., dict)` 守卫；
   - **`10703` 回退道具校验缺失（`test_03_onekey_sacrifice:1221`）**：背包缺 `203000010` 时 `type=4` 仍返回 `success=1`；
   - **特权槽位 6 & `11006` 购买（`test_02_p1_tequan:1505`、`test_04_xl_trial:2185`、`test_05_r15b:2305`）**：`11002(624)` 未推 `31005`、`11005` `get_count` 仍为 `6#1#0` 而非 `6#0#30`、`11006(key="2")` 返回 `0 != 1`；
   - **限购商店购买失败（`test_01_all_shops:656` `9006003`、`test_26_r22b:6217` `1033014`）**：正常可购项 `11402` 返回 `0 != 1`；
   - **问卷领奖缺包（`test_05_r13_b2:936`）**：`11135` 返回 `{31135: [state=0]}` 无 `50006`；
   - **技能进化文案解析与仙盟试炼（`test_23_r21b:5507`、`test_03_bahuang:244`、`test_03_b2:339`）**：技能 `300105514`（`【飞龙在天】技能进化：`）未命中解析器，`_default_xliancam_downs` 解锁数 `14 != 15`。
2. **2020 -> 2026 配置漂移（3 项，核实后重标单测）**：
   - `test_25_r22b:5915`（2026 `partnerConfig` 实有 `2201` 条非 `598`）；`test_22_r20b:5246`（`KeyError: '轩辕'`）；`test_05_r18b:4354`（`StopIteration`）。

---

## 三、并发稳定性、内存有界性与长线收口验收指标

1. **`mock_center.py:42-53` 缓存无界增长修复**：
   - 当前 `_GZ_CACHE`（`L40`）有 `_GZ_CACHE_MAX = 64` 淘汰上限，但 **`_CDN_PATH_LOCKS`（`dict`）与 `_CDN_MISS_CACHE`（`set`）无上限裁剪**；长期运行或压测扫描大量路径会持续占内存，需补 LRU/容量上限裁剪（如 `>= 4096` 时安全淘汰/清理）。
2. **并发压测与存档体积护栏（Wave 20 专项压力测试）**：
   - **并发线程锁验证**：启动 `16` 并发工作线程对同 UID / 多 UID 交错调用 `player_state.mutate_player` + 高频 WS handler（`11402`/`10602`/`11103`），验证 `_STATE_LOCK` + `_save_lock` 无死锁、零 `JSONDecodeError`、零余额负值/双花；
   - **30/31 天长线存档膨胀护栏**：复通 `test_social_world::test_r22a_31day` 与 `test_track_b::test_26_r22b_30day`，断言私聊/聊天/战报/邮件/红点列表均有界淘汰且单存档体积保持可控；
   - **全仓库终极绿灯门禁**：`mockserver/test_*.py` 全部套件 **100% PASS（0 FAIL / 0 ERROR）**，且 Playwright `--wave all` + `11..19` + `--verify-persist` 全量通过、`save_shjtest.json` 全程零写入。
