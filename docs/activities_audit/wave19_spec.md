# Wave 19 历史 B 类全系统单测分流整治规范（真服务端 Bug vs 2020->2026 契约漂移）

> 审计依据：`task-2458` 对 B 类 6 套单测实跑结果（`scratch/w19_classb_triage.txt`）与源码抽核（`test_economy_sys.py`、`test_gameplay_sys.py`、`test_social_world.py`、`test_track_b_combat_economy.py`、`test_core_infra.py`、`test_e2e_all_systems.py`、`pve_handlers.py`）。

---

## 一、总览（实跑基线：`6` 套 `210` 用例中 `65` 失效 = `61` FAIL + `4` ERROR）

| 测试文件 | 总数 | FAIL / ERROR | 核心归因比例 |
|---|---:|---|---|
| `test_economy_sys.py` | 26 | 8F | 以 2020->2026 商店/活动/限购配置漂移为主（`shop 1034`, `3003401`, `9900105`, `libao`） |
| `test_gameplay_sys.py` | 27 | 12F | 含 `4` 项疑似真后端逻辑回归（`test_04/15/16/17`）+ `8` 项 2026 玩法/配置漂移（爬塔/考古 18 项/宗族 BOSS） |
| `test_track_b_combat_economy.py` | 52 | 11F + 3E | 含 `3` 项高确定真服务端 Bug（`pve_handlers.py:2780`, `10703` 回退道具未拦截, `300105514` 解析）+ 2026 图鉴/伙伴名漂移 |
| `test_social_world.py` | 50 | 22F + 1E | 含 `5` 项待核真后端/边界问题（红点/私聊驱逐/仙玉未扣/`shop.bought`/`11126`）+ 2026 活动与实存存档漂移 |
| `test_core_infra.py` | 52 | 6F | `3` 项 Node VM 快照漂移（`test_24/25/r15a`）+ `2` 项战斗引擎（`test_06/11`）+ `1` 项 `proto_schema` 新增条数校验 |
| `test_e2e_all_systems.py` | 5 | 3F | `protobuf` 直读原生 `.proto` 缺 `11522/16607`（已由 `mock_center.py` 注入）+ `xianmai.builds` 空 + 战斗覆盖 |

---

## 二、真服务端 Bug / 高危逻辑缺陷清单（Must-Fix，严禁靠改断言掩盖）

1. **`pve_handlers.py:2780` `_build_xl_trial_payload` 类型崩溃（`test_track_b` `test_29` ERROR）**：
   - `tfb = state.get("team_fb") or {}` 未校验 `isinstance(tfb, dict)`，当冷档/旧结构中 `team_fb` 或 `trials` 为 `str` 时直接抛 `AttributeError: 'str' object has no attribute 'get'`。
2. **`10703` (`type=4` 伙伴回退) 缺道具未拦截（`test_track_b` `test_03` `L1221` `1 != 0`）**：
   - 背包无 `203000010`（回退道具）时调用 `10703` 仍返回 `success=1`，需核查 `synth_handlers.py` 回退扣道具前置校验。
3. **`34302` 阻断场景意外发奖 + 掠夺扣分/神魔道奖励异常（`test_gameplay_sys.py`）**：
   - `test_15` (`L1289`): `34302` 已达上限/拦截条件却下发了 `50006` 奖励包；
   - `test_16` (`L1395`): PVP 掠夺后目标积分未下降（`950 not < 950`）；
   - `test_17` (`L1512`): 神魔道 `40602` 返回 `award == 0`；
   - `test_04` (`L271`): 竞技场 `31908` `score_awards` 返回空串 `""`。
4. **社交/红点/货币边界异常（`test_social_world.py`）**：
   - `test_r7_closed_loop` (`L1905`): `50000 != 49800`（`200` 仙玉扣费未发生）；
   - `test_r22a_31day` (`L4848`): Day1 出现死红点 `50010` `1050401=1`；
   - `test_r22a_audit` (`L4965`): 私聊容量驱逐 `id=31 != 30`；
   - `test_round10` (`L185`): `11126` 活动日历回写截断为 `'7#1'`（丢 `_8#1`）；
   - `test_r7_review_fixes` (`L2000`): `shop["bought"]` 缺 `'8002001'` (`KeyError`)。
5. **战斗技能解析与被动叠加（`test_core_infra.py` + `test_track_b`）**：
   - `test_core_infra.py:425`（`conds_yuxue` 缺 `bleed` `status_crit`）与 `L794`（`dr_st["stacks"] == 3 != 1`）；
   - `test_track_b:5507`（技能 `300105514` `【飞龙在天】技能进化：` 未命中解析器）。

---

## 三、2020 -> 2026 纯配置/契约漂移清单（核实无误后重标单测）

1. **配置行数/ID 变迁**：
   - `test_economy_sys.py`: `test_10` (`shop 1034` 2026 实为 `58` 项非 `93`)、`test_03` (`570000` vs `1520000`)、`test_12` (`410` 属 `libao_2` 非 `libao` `gift_bought["1"]`)、`test_20` (`3003401` 0-based `0#1#1` 非 `4#2#1`)、`test_24` (`9900105` 2026 第 1 档为付费 `recharge_grade` 非免费 `11103`)；
   - `test_gameplay_sys.py`: `test_02`（爬塔 2026 语义已由 `test_base_function_2026.py:test_04` 验证 `10001`）、`test_r12`（`217xx` 考古已扩展为 `18` 槽非 `3`）；
   - `test_track_b`: `test_25`（2026 伙伴总表为 `2201` 条非 `598`）、`test_22`（`KeyError: '轩辕'`）、`test_05`（`StopIteration`）。
2. **协议/兼容层演进**：
   - `test_core_infra.py`: `test_01_all_2307_messages_parsed_and_mapped`（Wave 17 `proto_schema` 补充了 `11508/11522/31522/16607/36607`）、`test_24`/`test_25`/`test_r15a`（Node VM 校验的是旧版 `mock_center.py`/`official_2026_compat.js` 函数结构）；
   - `test_e2e_all_systems.py`: `test_all_registered_handlers_protobuf_roundtrip`（需从 `mock_center.py` 注入补丁或跳过原生未定义的 `11522/16607`）。

---

## 四、Wave 19 执行优先级建议

1. **P0（修第二节真服务端 Bug）**：修 `pve_handlers.py:2780` 判空、`10703` 回退道具校验、`34302`/`40602`/`31908`/PVP 扣分、以及 `test_social_world` 仙玉扣费与红点/驱逐边界；
2. **P1（分批对齐第三节 2026 单测契约）**：先收口 `test_core_infra.py`（`52/52`）+ `test_e2e_all_systems.py`（`5/5`）+ `test_economy_sys.py`（`26/26`）+ `test_gameplay_sys.py`（`27/27`），再收口 `test_social_world.py` + `test_track_b_combat_economy.py`。
