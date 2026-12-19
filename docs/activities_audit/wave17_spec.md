# Wave 17 深水玩法系统、2026 配置表对齐与遗留单测审计规范

> 审计依据：`tools/gfsync/official_2026/client_main.min.js`、`config_loader.py` + `official_2026/config.data`、`proto_schema.py`、`mock_ws.py`、`mockserver/handlers/*.py`、`mockserver/test_*.py`。

---

## 一、客户端上行协议与 `proto_schema` 缺口盘点

对 `client_main.min.js` 全部 `1,067` 个 `this.send(cmd, ...)` 与后端 `1,129` 个已注册 handler（`handlers.register_all`）比对，`9` 个未在 `handlers` 注册的上行命令中：
- `10001` / `10002` / `10003` / `10401` / `10402` / `11574` 已由 `mock_ws.py` 直接处理；
- **以下 `3` 项在 `handlers/*.py` 与 `proto_schema._ID_TO_NAME` 均真缺失**：

| 命令号 | 客户端方法 | 期望回包 | 所属系统 | Wave 17 建议动作 |
|---|---|---|---|---|
| `16607` | `reqMistCatchInfo()` | `36607` (`onResMistCatchInfo`) | 迷雾森林捕捉玩法 | 在 `proto_schema` 与 `world_init_handlers.py` 补齐 `16607/36607`（联动 `mist*Config`） |
| `11508` | `reqFeedback(type, content)` | `50022` / 通用成功回包 | 客服反馈弹窗 | 在 `proto_schema` 与 `guild_social_handlers.py` 补安全收包应答 |
| `11522` | `reqBindYqsQQ(qq)` | `50022` / 绑定状态同步 | 摇钱树 QQ 绑定 | 在 `proto_schema` 与 `guild_social_handlers.py` 补持久化字段与回包 |

---

## 二、2026 深水系统官方配置表未接入审计（`used_in_handlers=0`）

经比对 `config_loader.load_all_tables()` 与全部 11 个 `mockserver/handlers/*.py`，共定位 **48+ 张** 2026 深水玩法配置表在后端 handler 处于 **0 引用**状态（部分依赖硬编码常量、公式或固定假名单）：

| 系统 / 协议段 | 所在文件与行号 | 后端现状（硬编码 / 静态回包） | 2026 官方缺失引用配置表（实存 `config.data`） |
|---|---|---|---|
| `218xx` 时装 | `late_systems_handlers.py:1097-1255` | `21806` 重置硬编码 `refund_steps * 5000`（`L1231`），升星/解锁不查表消耗 | `FashionConfig`（含 `open_main_days`、`unlock_effect` 等） |
| `210xx / 211xx` 灵宝 | `late_systems_handlers.py:838-1015` | `21002` 分解硬编码 `cnt * 2000`（`L888`）、`21104` 首奖硬编码 `[10000, 100]`（`L990`） | `magicalpowerConfig`、`MagicWeaponCollectionConfig` |
| `215xx` 王者试炼 | `late_systems_handlers.py:428-670` | `21509` 静态返回 `[1,2,3,4,5]`（`L599`），`21502/04/12` 固定奖励 `5000/8000/10000` 金币与 `50` 仙玉（`L486, L517, L635`） | `kingsConfig`, `kingsMapConfig`, `kingsObjectConfig`, `kingsObjectTypeConfig`, `kingsTaskConfig`, `kingsheroConfig`, `kingsplotConfig`, `kingRewardConfig`, `kingfightConfig`, `kingrobotConfig` |
| `213xx` 新世界 & `205xx` 切磋 | `late_systems_handlers.py:150-405, 1322-1510` | `21303/05`、`20507` 硬编码假人 `"nws_rob_2"`、`"太清道尊"`、`60001312_太清道尊_120_ff_rob_1#...`（`L156, L219, L1404`） | `NewWorldmatchesConfig` |
| `202xx / 203xx` 法则与法相 | `late_systems_handlers.py:678-830`, `world_init_handlers.py:21138` | `20202` 静态 `{"type": 1}`，`20205` 回退硬编码 `(old_lv - 1) * 1000`（`L756`） | 需对齐端侧法则/法相真实消耗与返还配置 |
| `214xx` 神兵（12 个接口） | `world_init_handlers.py:21563-22140` | 全 12 个接口零调用 `config_loader`：`21402` 升级硬编码 `(cur_lv + 1) * 1000` 灵石（`L21606`）、`21403` 升星硬编码 `2000` 灵石（`L21640`） | `godEquipConfig`（30）、`godEquipLevelConfig`（501）、`godstoneConfig`、`godstoneCurConfig` |
| `208xx` 万神殿 | `world_init_handlers.py:21142+` | `20801` 静态返回 `{"type": 1, "time": 86400, "first": 0}`，神殿升级公式脱离配置表 | `PantheonConfig`（5）、`PantheonCurConfig`（31） |
| `166xx` 迷雾森林 | `world_init_handlers.py`, `pve_handlers.py` | 缺少 `16607`，未读取迷雾配置与任务配置表 | `mistConfig`、`mistMapConfig`、`mistObjectConfig`、`mistObjectTypeConfig`、`mistTaskConfig` |
| `196xx` 新版仙脉（7 个接口） | `world_init_handlers.py:17547-17740` | 全 7 个接口零调用 `config_loader`：`19603` 收益硬编码 `15000 + total_lv * 5000`（`L17616`）、`19604` 购次硬编码 `50` 仙玉（`L17661`） | 需核对端侧 `NewXianmai*` 配置来源（`config.data` 或 `mock_center.py` 注入） |

> 另注：`coupleGodevilSkillConfig`（190）、`formationConfig`（6）、`shanhai*` / `newshanhai*`（15+ 张）、`godbattlefield*`（3 张）同样在 `handlers/*.py` 无直接引用，可纳入后续分批对齐。

---

## 三、旧单测契约对齐与回归风险

1. **`test_gameplay_sys.py` 与 `test_social_world.py` 遗留硬编码契约**：
   - `test_gameplay_sys.py:2597-2599` 显式校验 `mock_center.get_inject_html()` 中的旧片段（`"godEquipConfig"`, `"PantheonCurConfig"`, `"175000100"` 等）；
   - `test_gameplay_sys.py:2732-2820` 对 `21801/21806`（`Fashion` 返还）与 `20805`（`Pantheon` 固定 `cur_lv * 1000` 与 `lv=10` 封顶）做了严格数值断言；
   - `test_social_world.py:1695-1698` 仅断言 `20801` 返回 `40801`，未校验 `PantheonConfig` 真实关卡与玩家 `pantheon` 存档联动。
2. **改造与兼容约束**：
   - 将 `late_systems_handlers.py`（当前 `config_loader=2`）、`214xx` 神兵、`208xx` 万神殿、`166xx` 迷雾迁至 **真实 2026 `config_loader` 表驱动 + 回退默认值** 时，凡修改到扣费公式/奖励结构，须同步评估并更新 `test_gameplay_sys.py` / `test_social_world.py` 对应旧契约用例，保证全仓库 `test_*.py` 100% 绿灯。

3. **全仓库 `test_*.py` 实跑失效全景（`task-2247` / `task-2303` 实测）**：
   - 通过：`test_base_function_2026.py`（`4/4`）、`test_mobile_cache.py`（`5/5`）、`test_partner_sys.py`（`24/24`）、`test_official_2026*.py`（`80/80`）；
   - **2026/公式回归真告警（须优先排查是否近期改动回退或配置切换所致）**：
     - `test_activity_business_2026.py`（`14` 项中 `3` 失败）：`LimitedHatch2026Tests.test_04_2026_weighted_pool_and_once_only_cost`（`1780 != 2000`）、`LimitedHatchRegressionFollowup.test_04_2026_weighted_pool_and_once_only_cost`（`1780 != 2000`）、`test_09_free_cooldown_uses_real_time_and_expires`（`0 != 1`）；
     - `test_formula_engine.py`（`8` 项中 `2` 失败 `1` 报错）：`test_06_official_replay_anchors_and_skill_parsing`（`KeyError: '9010101'`）、`test_02_bounded_defense_and_rating_curves`（`rating 1103 half-point mismatch`）、`test_04_partner_break_passives_and_camp_auras`（`0.0 != -0.3`）。
   - **历史全系统旧单测失效分布**（含 2020->2026 契约漂移与真实跨天/经济/PVE 回归待分拆甄别）：
     - `test_economy_sys.py`（`8/26` 失败：`test_03, test_06, test_07, test_10, test_12, test_13, test_20, test_24_r6_full_system_multiday_week_month_clock_regression`）；
     - `test_gameplay_sys.py`（`12/27` 失败：`test_02` 爬塔 `10001 != 10002`, `test_04, test_10, test_12, test_13, test_15, test_16, test_17, test_19, test_r12_late_systems_and_window_configs, test_round6, test_round8`）；
     - `test_core_infra.py`（`5/52` 失败）、`test_e2e_all_systems.py`（`1/5` 失败）、`test_social_world.py`（`22` 失败 `1` 报错 / `50`）、`test_track_b_combat_economy.py`（`11` 失败 `3` 报错 / `52`）。

---

## 四、Wave 17 建议交付范围（深水系统配置化第一批）

1. **P0 缺包与静态空壳修复**：补齐 `16607/36607`（迷雾捕捉）、`11508`、`11522`；将 `20801`（`PantheonConfig`）、`215xx`（`kings*Config`）、`218xx`（`FashionConfig`）、`214xx`（`godEquipConfig`/`godEquipLevelConfig`）升级为优先读 2026 官方表、缺键再回退默认公式；
2. **P1 灵宝/新世界/好友切磋配置化**：接入 `magicalpowerConfig`/`MagicWeaponCollectionConfig` 与 `NewWorldmatchesConfig`，替换 `late_systems_handlers.py` 静态假人名称与硬编码金币/仙玉常量；
3. **契约单测与实屏门禁**：新增 `mockserver/test_official_2026_deep_systems_wave17.py`（`persist=False`），并在 Playwright 中补充打开神兵(`21401`)、万神殿(`20801`)、时装(`21801`)、灵宝(`21001`)、新版仙脉(`19601`) 的 `0 error` 实屏回归，同步复验既有 `test_gameplay_sys.py` / `test_social_world.py` / `test_partner_sys.py`。
