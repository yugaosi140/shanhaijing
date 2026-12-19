# Wave 16 长线周期跃迁与深度玩法联动规范

> 审计依据：`client_main.min.js`、`config_loader.py` + `official_2026/config.data`（`activityConfig` / `welfareConfig`）、`player_state.py`、`world_init_handlers.py`、`mail_welfare_handlers.py`、`synth_handlers.py`、`pve_handlers.py`、`pvp_handlers.py`、`recruit_handlers.py`、`shop_bag_handlers.py`、`task_rank_handlers.py`。

---

## 一、`open_day` 周期跃迁审计（`1 -> 7 -> 8 -> 15 -> 22 -> 30 -> 36 -> 45 -> 60`）

| 模块 / 活动 | 2026 官方契约 / 客户端逻辑 | 后端现状与已定位边界风险 | Wave 16 修复与验证要求 |
|---|---|---|---|
| `9900105` 每周福利 / `9900106` 每月福利 | `cycle_limit`（12 / 3）+ `cycle` / `cycle_fly` 循环切档 | `world_init_handlers.py:2782,2784` 取 `wf.get("week_cycle_idx") or (((open_day - 1) // 7) + 1)`；一旦 `week_cycle_idx`/`month_cycle_idx` 落盘，仅推进 `open_day` 不会触发切档，必须经过 `player_state.py:2936-2988` 日历跨周/跨月才轮转 | 明确周期键以“自然日历跨周/跨月”为主，或支持 `open_day` 跃迁同步推演；单测覆盖 12 周/3 月回绕与 `charge_bought`/`welfare_pack_bought` 清理 |
| `9900107` 每日礼包（`libao` vs `libao_2`） | `libao.cycle_day` 为 **6 档**（`[1,4],[5,15],[16,35],[36,44],[45,59],[60,9999]` -> `gift_bag["1".."6"]`）；`djqFlag=true` 走 `DayWelfareSecView`（`client_main.min.js@3626801`）仅配 **4 档** `libao_2.cycle_grade_1..4`（`[36,9999]`） | `mail_welfare_handlers.py:493-513` `_resolve_libao_context` 按 `libao.cycle_day` 算 `cycle_grade`，**`open_day >= 45` 且未飞升时会下发 `"5"`/`"6"`**，导致 `djqFlag=true` 客户端读 `libao_2["cycle_grade_5"]` 为 `undefined`！ | `mail_welfare_handlers.py` 按 `djqFlag`/客户端可用档或 `libao_2` 补齐 `cycle_grade_5/6` 兜底（或 `official_2026_compat.js` `mergeWelfareLibao2` 映射 `5/6 -> 4`），并在 `open_day=1/5/16/36/45/60` 全档实测 |
| `4220301` 希腊限购礼包 | 按开服天数分 4 档限购配置 | `world_init_handlers.py:5967` 按 `open_day >= 22 / 15 / 8 / 1` 选 `limit_package_22/15/8/1` | 联合验证 `open_day=1->8->15->22` 时 `state` 档位切换与各档 `recharge_id` 独立限购计数 |
| 新手 vs 老服默认值一致性 | 新号 `open_day=1` 起步；`9000201..204` 基金用 `display_days`/`show_days`、`9000004` 10 天、`9000301` 7 天 | `player_state.py:285`、`world_init_handlers.py:2281,6535,6827,12365` 默认 `open_day=7`，而 `mail_welfare_handlers.py:497`、`world_init_handlers.py:2780,10988` 默认 `1`；且 `ensure_welfare_period_resets` 跨自然日推进 `seven_day.day` 但不自动递增 `role.open_day` | 单测明确校验 `open_day=1,7,15,30` 下 `9000004`/`9000201..204`/`9000301`/`9900102` 领奖解锁与越天拦截 |

---

## 二、`feisheng` 飞升前后切换兼容性审计

1. **端云飞升判定源分裂（高危）**：
   - `client_main.min.js`：`GlobalVar.fsStage = Math.floor(GlobalVar.serverId / 1e5)`（仅认 `serverId >= 100000`），`GlobalUtils.isOpen` 校 `open_fly` 与 `open_fly_day`（`RoleCache.fly_day`）。
   - 后端：`world_init_handlers.py:2764` 与 `mail_welfare_handlers.py:501` 判 `(server_id // 100000) > 0 or fs.stage > 0`；而 `player_state.py:121-137` `_ROLE_KV_ORDER` **未下发 `fly_day`、`main_day`、`firstdlc`、`fly_type`**。
   - **风险**：若仅把 `feisheng.stage` 改为 `1` 而不更新 `role.server_id >= 100000`（如 `100001`），后端会切换至 `gift_bag_fly` / `recharge_grade_fly` / 飞升 `cycle_grade="1"`，而客户端 `GlobalVar.fsStage` 仍为 `0`，造成 `9900107`（`@3620298`）、`9900106` 档位错乱，且 `9000204`/`8012908`（`fly_area=1`, `@5007766`）在客户端仍被隐藏！
   - **修复契约**：飞升状态切换/测试夹具必须同步保证 `server_id >= 100000`（或由登录/升阶推送同步修正 `server_id` 并补齐 `50002` 下发 `fly_day`），并验证 `9000204`/`8012908`/`9900106(recharge_grade_fly)`/`9900107(gift_bag_fly)`/`6013001`/`6013002`（`18818`）在飞升前后无崩无错档。
2. **飞升 + `djqFlag` 交叉路径**：`mail_welfare_handlers.py:501-512` 在 `use_fly` 时固定走 `cycle_day_fly=[[1,9999]] -> cycle_grade="1"`；需确认 `djqFlag=true`（读 `libao_2.cycle_grade_1`）与 `djqFlag=false`（读 `libao.gift_bag_fly["1"]`）在飞升后 `11003`/`11004`/`11002` 一致。

---

## 三、活动到期、零点跨日与月卡过期边界保护

1. **跨自然日重置入口不一致风险**：
   - `player_state.py:2586-3035` `ensure_welfare_period_resets` 已覆盖 `month_cards.today_claimed`、`seven_day`、`super_funds.today_claimed`、`daily_recharge_claimed`、`chaozhi_days`（受 `total_recharge_rmb`/`900000961` 门限保护）、`tasks.daily_progress.recharge=0`、`charge_bought.pop("317")`、`gift_daily_rem`、`tequan_daily_rem=1`、`feisheng.fly_claimed_by_type={}`、`3000501` 满轮重置、周/月限购（`9900105`/`106` & `tequan` `limit_type=1/2` & slot5 `302`/slot6 `624`）。
   - **缺口**：`player_state.py:2704-2705` 仅重置 `gift_daily_rem`；`gift_daily_rem_2` 与 `_iter_all_libao_daily_rc_ids`（`libao`/`libao_2` 日限购 `charge_bought` 清理）只在 `mail_welfare_handlers.py:576-584` `_ensure_welfare_and_slot5_resets` 中补清——若登录/其他 handler 只调 `player_state.load_player_with_resets` 而不调 `_ensure_welfare_and_slot5_resets`，`11003` 的 `meirili2` 与 `libao` 日限次会延迟到进福利协议才重置，建议下沉进 `player_state.ensure_welfare_period_resets`。
2. **月卡到期零点边界（`expires_ts <= now_ts`）**：
   - 验证 `player_state.py:2650`、`world_init_handlers.py:2863,3293`、`get_role_kv:3113-3137` 在 `expires_ts == now_ts` 与 `expires_ts == now_ts - 1` 时：`9900103`/`9900104`（及 `9900210`/`9900211`）正确清 `active/claimed_days/today_claimed`、`month_card`/`super_month_card`/`new_month`/`new_super_month` 归 `0`、可再次激活且不误领未激活奖励。
3. **永久激活态隔离保护 + `activity_over_reset`**：
   - 跨日/跨周/跨月重置绝不能误清 `9900110` 终身卡、`9000201..204` 超值基金激活/已领记录、`9000601` 战令解锁；同时核查 `activityConfig` 含 `activity_over_reset=1`（`1736` 条，如 `9000301`、`8012908`）的活动在重开/重置周期时不遗留死锁 `act_claimed`。

---

## 四、玩法与活动跨系统深层互操作闭环

| 触发源模块 | 状态变更链 | 目标验证活动 / 协议 |
|---|---|---|
| 充值与直购（`mail_welfare_handlers.py:1210`、`shop_bag_handlers.py:1118` `11559`） | `total_recharge_rmb` + `daily_progress["recharge"]` + `charge_bought` + `shengling_unlocked` | 实时解锁/推送 `9000002`（首充）、`9000003`（每日首充）、`9900103/104`（月卡）、`9000601`（`31102 PUSH`）、`9900101`（当日首充双倍） |
| PVE/PVP/招募/宗族（`pve_handlers.py:175+`、`pvp_handlers.py:132+`、`recruit_handlers.py:469`、`guild_social_handlers.py:949,1485`） | `tasks.daily_progress`（`fast_fight`, `guaji_pickup`, `tower`, `daily_fb`, `arena`, `ladder`, 招募/宗族） | 推进 `task_rank_handlers.py` 日常/成就与 `9000301`/`9001201`（七日目标）、`3000101..3001001` 活跃进度可领奖 |
| 伙伴养成与战力重算（`player_state.recompute_all_powers`） | `partners[*].star/level` + `RoleCache.combat` | 推进 `3001101..3001401`（升星/装备/神器/异兽）与战力榜 `9000711` 实时达标 |

---

## 五、Wave 16 验收门禁（单测 + 实屏跃迁）

1. **后端周期与互操作专项单测（`mockserver/test_official_2026_activity_wave16.py`，`persist=False`）**：
   - `open_day` `1/7/8/15/22/30/36/45/60` 跃迁：`4220301` 4 档、`9900107` `libao` 6 档 & `libao_2` `cycle_grade` 兼容、`9000201..204`、`9000004`、`9900105`/`9900106`；
   - `feisheng` 切换：`server_id=1` vs `100001` 下 `9900106(recharge_grade_fly)`、`9900107(gift_bag_fly)`、`9000204`/`8012908`、`6013001/6013002`（`18818`）；
   - 零点跨日/跨周/跨月 + 月卡 `expires_ts == now` 过期 + 永久态（`9900110`/`9000201..204`/`9000601`）保留 + `gift_daily_rem_2` / `libao` 日限清理；
   - 跨模块闭环：充值/PVE/PVP/招募驱动 `tasks.daily_progress` -> `31102` 状态翻转与领奖防重。
2. **Playwright 隔离跃迁实屏（`--wave 16`，`uid=shj_act_verify`）**：
   - 验证飞升态（`server_id=100001`）实屏打开 `9000204`、`8012908`、`9900106`、`9900107`、`6013001` 与高天数 `open_day=45` `libao_2` 无 `undefined` 报错，且 `9900103` 月卡过期后重进 UI 正确回到未激活态。
