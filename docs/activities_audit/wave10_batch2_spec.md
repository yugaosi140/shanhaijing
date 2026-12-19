# Wave 10 Batch 2：8 大高复用同构家族规格（再收敛 242 条）

> 依据 `tools/gfsync/official_2026/config.data`（经 `config_loader.get_activity_variant`）与 `tools/gfsync/official_2026/client_main.min.js` 实证提取；接续 `wave10_single_pack_template.md` 落地后剩余的 **674** 条非占位活动（`test_03` 口径），本批 8 组通用模板可再精准收敛 **242 条**（含少量跨端 8 位扩展变体，无占位误伤）。

---

## 一、8 大家族总览与精确守卫条件

> 建议统一置于 `_build_wave9c_activity_infos` / `_build_wave6_activity_infos` 中专用活动分支之后、`_build_wave10_single_pack_infos` 之前，按下列独有字段组合匹配，互不冲突。

| 序号 | 家族名称 | `activityConfig` 精确守卫键 | 覆盖条目数 | 涉及前缀 | 客户端核心视图 |
|---:|---|---|---:|---|---|
| **1** | **云游童子同构族** | `isinstance(act_v.get("wares_list"), list)` | **13 条** *(+9003401 共 14)* | `900` (`9003402..9003414`) | `YunYouChildView` |
| **2** | **仙魔赐福 / 节日赐福族** | `"limit_target" in act_v and "limit_package" in act_v` | **95 条** | `300`, `310`, `330`, `409` (`3003501..`) | `ActivityXianMoCiFuView` |
| **3** | **活跃掉落宝箱族** | `"drop" in act_v and "drop_limt" in act_v and "tiied_up" in act_v` | **46 条** | `401`, `402`, `410`, `411`, `601`, `715`, `801`, `4104` | `ZhouNianBoxView` |
| **4** | **天机阁寻宝赐福族** | `"sqkc" in act_v and "yskc" in act_v and "xlkc" in act_v` | **20 条** | `320` (`3200001..3200020`) | `TianJiGeCFView` |
| **5** | **跨服节日 Boss 族** | `"combat_id" in act_v and "ranking_days" in act_v` | **17 条** | `401` (`4012302..4012318`) | `ActivityJieRiBossWindow` |
| **6** | **CSGO 祈愿 / 七夕抽奖族** | `"pond" in act_v and "item_cost" in act_v and "diamond_cost_half" in act_v` | **14 条** | `401`, `402`, `410`, `4014` (`4014588..`) | `ActivityQixiView` |
| **7** | **仙玉池族** | `"default_diamond" in act_v and "jackpot_prob" in act_v and "onetime_diamond" in act_v` | **10 条** | `401`, `402`, `410`, `715`, `801` | `ActivityXianYuPoolView` / `NewView` |
| **8** | **新心愿 / 神魔祈福同构族** | `"mustbe_number" in act_v and "cost_1" in act_v and "award_prob" in act_v and isinstance(act_v.get("label"), dict)` | **27 条** | `401`, `402`, `801`, `890`, `891`, `8902` | `EliteRecruitView` / `ActShenmoRecruitView` |

---

## 二、各家族精确协议契约（`11102/11143` & `11103/11144`）

### 1. 云游童子同构族（`9003402..`，13 条）
- **改造点**：将现有 `world_init_handlers.py:4617` 与 `7677` 的 `act_id == 9003401 and isinstance(act_v.get("wares_list"), list)` 放宽为通用 `isinstance(act_v.get("wares_list"), list)`。
- **状态对齐**：`YunYouChildItem` 对 `wares_cost[idx] == -1` 调 `SdkUtils.pay(wares_list[idx])`（`11002`）、`== 0` 免费、`[cid, amt]` 走 `11103 {key:"get", value:str(idx)}`。保留 `f"w_{idx}" in claimed` 与 `charge_bought[str(ware)] > 0` 双重判重；若 `wares_cost[idx]` 意外为嵌套 `[[cid, amt]]` 时兼容拆一层。

### 2. 仙魔赐福 / 节日赐福族（`3003501..`，95 条）
- **配置结构**：`limit_target`（阶段累积任务 dict：`task`+`task_number`+`award`）、`limit_feedback`（循环反馈：`task`+`task_number`+`up_limit`+`award`）、`limit_package`（直购档位：`recharge_id`+`name`）、可选 `period`。
- **S2C `infos`（`11102 / 31102`）**：
  - `target`: `"<k>#<prog>#<st>_..."`（遍历 `limit_target`，`prog = _compute_activity_task_progress(state, trow.get("task"))`，`st`: `2` if `f"t_{k}" in claimed` else (`1` if `prog >= task_number` else `0`)）；
  - **`nums`**: **`"<prog>#<fb_claimed>"`**（注意 `updateHuikui` 用 `StringUtils.strToArray(t)` 取 `a[0][0]`=`prog`、`a[0][1]`=`fb_claimed`！）；
  - **`state`**: **`"<tier_k>#<st>"`**（`updateTehui` 用 `t.split("#")`：`tier_k` 为首个尚未购满 `limit_package` 的 key，`st="1"` 可购 / 全部购完取末档置 `"2"`，直购走 `11002` 写入 `charge_bought`）；
  - `qishu`: 仅当 `isinstance(act_v.get("period"), dict)` 时返回 `"1"`（否则不返回该键，避免客户端误查空表）。
- **C2S `11103`**：
  - `{key:"target", value:"<tier_k>"}`：校验 `f"t_{tier_k}" not in bucket` 且 `prog >= task_number` 后发放 `limit_target[tier_k].award`；
  - `{key:"nums", value:"1"}`：计算 `earned = min(up_limit, prog // task_number)`，若 `earned > fb_claimed` 则批量发放 `(earned - fb_claimed) * limit_feedback.award` 并写入 `w6["fb_claimed"] = earned`。

### 3. 活跃掉落宝箱族（`4104801..` / `4014887..` / `7154801`，46 条）
- **配置结构**：`drop`（掉落映射）、`drop_limt`、`tiied_up: [key_cid, cnt]`（或宝箱消耗道具）、`tiied_up_cost`。
- **客户端真实消费**：`ZhouNianBoxView` 开箱直接调用背包 `ProxyManager.instance.common.reqUseItem(iconId, 1, "1")`，仅在页面打开/刷新时读取 `left_time`（点 `link` 按钮时读 `infos[0].value.split("_")`）。
- **S2C `infos`（`11102 / 11143`）**：返回 `[{"key": "state", "value": "1"}]`（含 `in_link` 走 `11143` 的扩展变体如 `41048100/41048104`）；无 `11103` 领奖需求，彻底消除 46 条兜底误报。

### 4. 天机阁寻宝赐福族（`3200001..3200020`，20 条）
- **客户端视图**：`TianJiGeCFView`（`TIANJIGE_CIFU`，位于 `GetTreasureWindow`）。
- **S2C `infos`（`11102 / 31102`）**：
  - `item`: 当前选中心愿 `cid`（来自 `act_choose_sq` / `act_choose_xl` / `act_choose_ys`，未选 `"0"`）；
  - **`free_time`**: **剩余免费冷却秒数**（`"0"`=当前可免费单抽，已用完传 `"43200"`，注意字段名带下划线 `free_time`！）；
  - `is_tq`: `"1"` 若 `month_card` / `super_month` 激活，否则 `"0"`；
  - `lucky`: 累计幸运值（`0..integral_max`，每次抽取递增 `integral_1[1]` 或 `integral_5[1]`）；
  - `big_count`: 已切换/获得大奖次数（`"0"`）；
  - （抽奖回包附带）`recruit`: `"<cid>_<cnt>#..."`。
- **C2S `11103`（及 `11120` 心愿选择入口）**：
  - 选心愿 `{key:"item"|"reset", value:"<cid>"}`：校验 `cid` 属于 `act_choose_sq + act_choose_xl + act_choose_ys` 后写入 `w6["item"]`；
  - 召唤 `{key:"1"|"5"|"recruit", value:"1"|"5"}`：优先免费 `free_time`（`cnt==1`），再扣 `cost_1`/`cost_5` 或按 `privilege_cost_*`/`diamond_cost_*` 扣仙玉，累加 `lucky` 与按概率/保底发奖并返回 `recruit`；
  - 幸运值召唤 `{key:"lucky", value:"1"}`：校验 `lucky >= integral_max` 后扣减 `integral_max` 并发放大奖 `[item, 1]`。

### 5. 跨服节日 Boss 族（`4012302..4012318`，17 条）
- **客户端链路**：`ActivityJieRiBossWindow` 先发 `11102` 只取 `left_time`，随后立即发 `11115 {act_id}` -> `31115`（服务端 `world_init_handlers.py:8351` `_handle_11115_jieriboss_send` 已存在）。
- **S2C `infos`（`11102 / 31102`）**：对 `"combat_id" in act_v and "ranking_days" in act_v` 返回 `[{"key": "state", "value": "1"}]`，消除 17 条兜底（并顺便确认 `11115` 对 `4012302..4012318` 均返回非空 `timer: "1_86400"`）。

### 6. CSGO 祈愿 / 七夕抽奖族（`4014588..`, `4024501..`, `40145100`，14 条）
- **客户端严格下标约定（`ActivityQixiView`）**：
  - **`infos[0]` 必须为剩余仙玉抽取次数**：`{"key": "times", "value": str(max(0, times_max - jade_used))}`（`ActivityQixiView.updateInfo` 直接读 `infos[0].value`）；
  - **`11103` `{key:"recruit", value:"1"}`**：优先扣 `cost_1`（如 `[203001087, 1]`），材料不足且 `times_rem > 0` 时扣 `diamond_cost_half`（或 `diamond_cost_1`）并 `jade_used += 1`；从 `pond[dlc_k].award` 按 `award_prob` 抽取 1 项发奖，**`31103` 回包 `infos[0]` 为最新 `times`，`infos[1]` 必须为 `{"key": "award", "value": f"{cid}_{cnt}"}`**（`ActivityQixiView.updateShow` 直接调用 `showEffect(t.infos[1].value)`）。

### 7. 仙玉池族（`4016189..`, `4102616..`, `7156101`，10 条）
- **客户端视图**：`ActivityXianYuPoolView` / `ActivityXianYuPoolNewView`（纯展示奖池余额与滚屏中奖记录，无 `11103` 按钮）。
- **S2C `infos`（`11102 / 31102`）**：
  - `awardPool`: `str((act_v.get("default_diamond") or [200000003, 15000])[1])`；
  - `records`: `""`（或 `"1#洪荒道君#500"`）。

### 8. 新心愿 / 神魔祈福同构族（`4013511/591`, `4023512..`, `8902102..`, `8912113`，27 条）
- **复用对象**：与已落地的 `4023507`（`EliteRecruitNewView` / `world_init_handlers.py:4325, 7198`）协议键完全一致（`ActShenmoRecruitView` 与 `EliteRecruitView` 均读 `code_key`, `item`, `upNum`, `freeTime`, `cost_time`, `is_ten`, `recruit`）。
- **2 点必须兼容的新 schema 差异**（直接按 `4023507` 复制会出错！）：
  1. **`mustbe_number` 为 `list`**：如 `4013591` / `8902102` 为 `[70, 70, ..., 50]`，须取 `mustbe_number[0]`（而非 `_safe_pos_int(list)` 得 `0`）；
  2. **`label` 键形态与 DLC 键**：既支持 `label = {"101": [cid, ...]}`（`4013591` / `4023512`），也支持 `label` 下按 `"1".."N"` 或单层 list（若无 `dlc_key` 则合并可用 `cid` 列表）；另 `ActShenmoRecruitView` 传 `11103`/`11144` `key in ("1", "10", "recruit")` 均应触发抽奖并返回 `recruit: "<cid>_<cnt>#..."`。

---

## 三、派发与预期收敛结果

- **`@backend-core`**：按本规格第 1~8 节在 `world_init_handlers.py` 接入（8 组同构分支 + `_build_wave10_single_pack_infos` 顺手剔除 `level_award`/`guide` 非单包项），预计单批再消灭 **242 条**通用兜底，使全量 `3,134` 行非占位行中的未知兜底降至 **~430 条**（且剩余多为 `*00` 占位、渠道分享与合集入口）。
- **`@backend-welfare`**：待 `@backend-core` 落盘后，每组家族各抽样 1~2 个代表 ID 写入 `test_official_2026_activity_wave10_batch2.py` 验证 `11102/11143`、`11103/11144`、扣费与防重领，并复查 `test_03` 剩余通用兜底清零进度。
