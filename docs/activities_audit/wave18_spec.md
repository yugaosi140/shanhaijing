# Wave 18 第二批深水配置表对齐与全仓库单测清零规范

> 审计依据：`tools/gfsync/official_2026/client_main.min.js`、`client/resource/proto/proto_7e2aef26.proto` & `proto_86e0e50b.json`、`config_loader.py`、`mock_center.py`、`mockserver/handlers/*.py`、`mockserver/test_*.py`。

---

## 一、Wave 17 联调附注：`16607 / 11508 / 11522` 端云联合契约

- `proto_7e2aef26.proto` 与 `proto_86e0e50b.json` 均无此 3 组命令定义；`mock_center.py:658-663` 通过 `window.__PJ` / `window.__PP` 向端侧提供 `proto_json` / `proto_proto`。若需端侧直发真包走通，除 `proto_schema.py` 外还需在 `mock_center.py` 注入对应 proto 定义：
  - `16607` `reqMistCatchInfo()`：`{msg: 1}` -> `36607` `onResMistCatchInfo`（`client_main.min.js` 仅定义代理函数，无外部调用方）；
  - `11508` `reqFeedback(type, content)`：`{type, content}` -> 无 `31508` 监听，回 `50022`；
  - `11522` `reqBindYqsQQ(qq)`：`{qq}` -> `31522` `onResBindYqsQQ`（`QQYqsWindow.onResBind` 读取 `t.suc` 写入 `GameCache.RoleCache.yqsQQ`）。

---

## 二、Wave 18 第二批 2026 深水配置表未接入审计（`33` 张表中 `32` 张零引用）

比对 `config_loader.load_all_tables()` 与全部 11 个 `mockserver/handlers/*.py`：

| 系统 | 未接入配置表（实存 `config.data`） | 表规模 | 后端现存代码位置 | Wave 18 接入要求 |
|---|---|---|---|---|
| 阵法系统 | `formationConfig` | `6` 行 | `partner_handlers.py` `20101..20104` | 阵法激活/飞阶/突破消耗与属性加成改读 `formationConfig`（保留向后兼容回退） |
| 仙侣神魔技 | `coupleGodevilSkillConfig` | `190` 行 | `world_init_handlers.py` `17118..17127` | 仙侣神魔/羽化技能升级消耗与战力公式对齐 `coupleGodevilSkillConfig` |
| 神域战场 | `godbattlefieldConfig`、`godbattlefieldbulidConfig`、`godbattlefieldbulidassociatedConfig` | `56` / `780` / `60` | `handlers/*.py` 全零引用 | 补齐神域战场建筑升级、关联加成与结算参数配置化 |
| 山海世界 / 希腊 / 新山海 | `shanhai*` / `newshanhai*` 共 `28` 张（仅 `shanhaiTreasuryConfig` 已用，其余 `27` 张未用，含 `shanhaiBascicConfig`, `shanhaiGreeceBascicConfig`, `newshanhaiBascicConfig`, `shanhaiachievementConfig`, `shanhaieventConfig` 等） | `2..124` 行不等 | `world_init_handlers.py` `184xx..189xx` | 体力/积分/事件/成就/赛季主题切换改由对应 `shanhai*`/`newshanhai*` 官方表驱动 |

---

## 三、全仓库 `mockserver/test_*.py` 失效项分流整治（Wave 17–18 清零计划）

实测（`task-2247` + `task-2303`）11 个非 `test_official_2026*.py` 套件中，`test_base_function_2026.py`（`4/4`）、`test_mobile_cache.py`（`5/5`）、`test_partner_sys.py`（`24/24`）通过，其余 8 个套件存在失败/报错，按性质分两类整治：

1. **A 类（优先排查：2026 业务与公式引擎回归）**：
   - `test_activity_business_2026.py`（`3/14` FAIL）：
     - `LimitedHatch2026Tests.test_04_2026_weighted_pool_and_once_only_cost`（`AssertionError: 1780 != 2000`）；
     - `LimitedHatchRegressionFollowup.test_04_2026_weighted_pool_and_once_only_cost`（`1780 != 2000`）；
     - `LimitedHatchRegressionFollowup.test_09_free_cooldown_uses_real_time_and_expires`（`AssertionError: 0 != 1`）。
   - `test_formula_engine.py`（`2F+1E / 8`）：
     - `test_06_official_replay_anchors_and_skill_parsing`（`KeyError: '9010101'` in `fightDataConfig`）；
     - `test_02_bounded_defense_and_rating_curves`（`rating 1103`: `0.74996 != 0.16667`）；
     - `test_04_partner_break_passives_and_camp_auras`（`zhuque.rates["2208"]`: `0.0 != -0.3`）。

2. **B 类（2020->2026 配置/协议漂移 vs 真实回归甄别与对齐）**：
   - `test_economy_sys.py`（`8/26` FAIL）：`test_03`（`570000 != 1520000`）、`test_06`（`50006` 缺失）、`test_07`（`31138 suc: 0 != 1`）、`test_10`（商店 `1034` 实有 `58` 项 vs 旧断言 `93`）、`test_12`、`test_13`、`test_20`（`3003401` 0-based `0#1#1` vs 旧断言 `4#2#1`）、`test_24_r6_full_system_multiday_week_month_clock_regression`（`[0,0,0,0] != [1,1,1,0]`）；
   - `test_gameplay_sys.py`（`12/27` FAIL）：`test_02`（爬塔 `10001 != 10002`）、`test_04, test_10, test_12, test_13, test_15, test_16, test_17, test_19, test_r12_late_systems_and_window_configs, test_round6, test_round8`；
   - `test_core_infra.py`（`5/52` FAIL）、`test_e2e_all_systems.py`（`1/5` FAIL）、`test_social_world.py`（`22F+1E / 50`）、`test_track_b_combat_economy.py`（`11F+3E / 52`）。

---

## 四、Wave 18 验收标准

1. **A 类归零**：查明并修复/重标 `test_activity_business_2026.py`（`14/14`）与 `test_formula_engine.py`（`8/8`）；
2. **第二批配置表接入**：`formationConfig`、`coupleGodevilSkillConfig`、`shanhai*`/`newshanhai*`、`godbattlefield*` 完成 `config_loader` 接入并新增 `test_official_2026_deep_systems_wave18.py`（`persist=False`）；
3. **B 类套件收口**：逐一甄别 `test_economy_sys.py` / `test_gameplay_sys.py` / `test_social_world.py` / `test_core_infra.py` / `test_e2e_all_systems.py` / `test_track_b_combat_economy.py`，真实后端 Bug 修复，纯 2020 过时数值（如 `shop 1034` 93->58、`tower` 10001->10002、`3003401` 0-based）对齐 2026 配置契约，力争全仓库 `unittest discover` 100% 通过。
