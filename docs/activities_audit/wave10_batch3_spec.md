# Wave 10 Batch 3：收官聚类审计与最后 120 条同构模板规格

> 依据 `tools/gfsync/official_2026/config.data`（经 `config_loader.get_activity_variant`）与 `tools/gfsync/official_2026/client_main.min.js` 实证提取；接续 `wave10_single_pack_template.md`（628+ 条）与 `wave10_batch2_spec.md`（242 条）之后，剩余 **432** 条非占位活动已全部完成聚类：其中 **152 条**为占位根入口/渠道转端/问卷独立协议，本批 **6 组同构扩展与模板**可再收敛 **120 条**可玩活动（仅余 ~160 条零散绝版孤例）。

---

## 一、剩余 432 条全景聚类台账

| 分类 | 说明 | 条数 | 处理策略 |
|---|---|---:|---|
| **1. 占位根入口 / 合集 / 预热弹窗** | 空键、`类型="占位用"`、`cfg_name` 合集、`open_main_info`、`list+show`、`dlc_open`、`show_item` | **102** | **无需重度实现**：保留零报错轻量兜底即可 |
| **2. 问卷调研（`9991111..9991127`）** | 全部走独立问卷协议 `11133~11135` + `11114` | **22** | 归属 Wave 8 问卷体系，不走 `11102` |
| **3. 平台渠道 / 怀旧弹窗** | QQ/微信分享与转端（`880xxxx`/`890xxxx`）、`714010x`/`714090x` | **28** | 保留单态/无报错兜底 |
| **4. Wave 10 Batch 3 可模板化集群（本文规格）** | 既有 Wave 8/9 模板放宽（48）+ UP 池/盲盒/红包雨/凶兽/成长/首充赠礼（72） | **120** | **本批集中收敛** |
| **5. 零散历史绝版孤例（1~2 条/型）** | 如 `3001501` 周末许愿、`3004101` 仙落凡尘、`3004501` 领袖选举、`4013911` 累消转盘、`8014704` 蛋糕、`8014809` 幻境探宝等 | **160** | 按后续实屏排期按需单补（不建议写脆弱泛化模板） |

---

## 二、Batch 3 六大集群精确实现规格（共 120 条）

### 集群 1：既有 Wave 9 模板放宽硬编码（1 分钟秒收 **48 条**）

1. **游历玩法扩展（`4017801`, `4017804..4017808`，6 条）**：
   - 将 `world_init_handlers.py` 中 `4017803` 的硬编码判断放宽为：
     `isinstance(act_v, dict) and "prize_id" in act_v and "label_id" in act_v and "up_stage" in act_v`（同时覆盖 `build` 与 `11103`）。
2. **心愿匣子翻牌扩展（`4013611..`, `4103746..`, `4023698..`，17 条）**：
   - 将 `world_init_handlers.py:4343, 7269` 的 `act_id == 4023606` 放宽为：
     `isinstance(act_v.get("big_prize"), dict) and "item_flip" in act_v and "rounds_ceiling" in act_v`。
3. **跨服游历 / 寻宝 / 钓鱼冲榜扩展（`4017905..`, `4017967..`, `4019058..`，17 条）**：
   - 将 `world_init_handlers.py` `rank_type` 判别从仅检查 `"rank_award" in act_v` 放宽为：
     `("rank_award" in act_v or "rank_award_personal" in act_v)`（注意 `4019058/59` `rank_type` 为 `list` 如 `[1001, ...]` 时取 `_safe_pos_int(rt[0] if isinstance(rt, list) and rt else rt) > 0`），统一返回 `[{"key": "state", "value": "1"}, {"key": "score", "value": str(score)}]`。
4. **天命 / 圣明宝库扩展（`3100301..3100303`, `3100305`，4 条）**：
   - 将 `world_init_handlers.py:5406, 6563` 的 `act_id in (3100304, 3100350)` 放宽为：
     `isinstance(act_v, dict) and "inside" in act_v and "outer" in act_v and "guaranteed" in act_v`（`11103` 抽奖若存在 `act_row.get("cost")` 则先试扣材料再扣 `diamond_cost`）。
5. **幸运扭蛋子表缺省回落（`4105129`, `4105136`, `4105147`, `4105155`，4 条）**：
   - 4 条在 `activityLinkSkinConfig` 均映射 `activity_id=4105115`，但 `act41051XXConfig` 无 `4105115_round`；在 `_resolve_gashapon_round`（`world_init_handlers.py:3654`）对 `"silver_award" in act_v and "resource" in act_v and "free_cost" in act_v` 找不到专属节时回落读取 `4105172_round` 即可。

---

### 集群 2：本期 UP 异兽招募池 & 展示入口（**33 条**）
- **覆盖**：`9012101..9012110`（10）、`9012111..`（21）、`9010102`（1）、`9022101`（1）。
- **守卫**：`("label_select" in act_v and "award_prob" in act_v) or ("advert_picture" in act_v and "show_picture" in act_v) or ("usual_award" in act_v and "recruit_award" in act_v)`。
- **契约**：主界面 `ThemeRecruitView2` 实际走 `10601/10602` 招募协议；`11102` 仅需返回 `[{"key": "state", "value": "1"}]`。

---

### 集群 3：幸运盲盒族（`4016590..` / `4106541..`，**10 条**）
- **守卫**：`"charge_item" in act_v and "lucky_award" in act_v`（`ActBlindBoxView`）。
- **S2C `infos`（`11102 / 31102`）**：
  - `state`: `"1#<cid0>_2#<cid1>_..._12#<cid11>"`（12 格盲盒，`0`=未开启，`cid`=已开出的道具，可选第 3 列数量）；
  - `award`: `"1#1_2#1_..._12#1"`（12 格品质档位，用于特效 `500000326 + q`）；
  - `chargeItem`: `"0#<bought_1>_1#<all_bought_flag>"`（来自 `charge_item["0"/"1"].recharge_id` 在 `charge_bought` 的记录）；
  - `num`: 剩余刷新次数（来自 `reset_num - refresh_used`，`-1` 时不限刷新）。
- **C2S `11103`**：`{key:"refresh", value:"1"}` 重置 12 格并扣减 `num`；`{key:"open"|"get", value:"<1..12>"}` 扣 `cost` 开启对应格子并从 `lucky_award` 按 `lucky_prob` 抽发；`{key:"getAll", value:"1"}` 一键开启剩余格子（`chargeItem[1][1] > 0` 或扣足额 `cost`）。

---

### 集群 4：红包雨族（`4012202`, `6030001`, `8013401..`，**7 条**）
- **守卫**：`"daily_limit" in act_v and "greeting" in act_v and "open_time" in act_v`（`RedRainWindow`）。
- **S2C `infos`（`11102 / 31102`）**：
  - `open`: `"1"`（活动开启可点击 `抢红包`）；
  - `count`: 剩余可抢次数（`daily_limit - used`）；
  - `timer`: `f"{now - 60}_{now + 86400}"`；
  - `num`: 已获得奖励次数（`"0"`..）；
  - `buy`: `""`（若无 `label` 升级档位）。

---

### 集群 5：凶兽治退族（`4020508`, `4090562`, `4090566`, `8241101`, `8261101`，**5 条**）
- **守卫**：`"day" in act_v and "fight" in act_v and "type_0" in act_v`（`ActZhituiView`）。
- **S2C `infos`（`11102 / 31102`）**：
  - `type`: `"0"`（或 `"1"`，对应 `config["type_0" | "type_1"]`）；
  - `pro`: Boss 剩余血量百分比 `"100"` -> 每次 `10006` 挑战递减（`> 0` 方可发起挑战）；
  - `num`: 剩余挑战次数（初始取 `fight.limit` 或 `3` - `used`）。
- **战斗联动（`10006 _handle_10006_act_fight`）**：识别 `"type_0" in act_v and "fight" in act_v` 时扣减 `num`、削减 `pro`（如 `-25` 最低至 `1` 或 `0`）、发放 `show_award` 随机项并推送 `31102`。

---

### 集群 6：其余高价值小簇（共 **17 条**）
1. **成长礼包（`4013211`, `8012201`, `8012202`，3 条）**：含 `"target" in act_v and "task" in act_v and "base" in act_v and "main_id" in act_v`，结构与 `4017301`（`ActivityStarGiftView`）完全一致，可直接合并到 `_eval_4017301_infos`（注意 `target` 为 `12042005` 等伙伴 `cid`，`task["1"].code` 为 `[12042005]`）。
2. **圣石/水晶两层礼包（`8015306`, `8015307`，2 条）**：`recharge_grade` 为 2 层嵌套 `{"0": {"coin": {"cost": ..., "award": ..., "limit": ...}}}`；在 `#10`/`#12` 识别 `"recharge_grade" in act_v` 的 `cost+award` 子项按 `k#cnt#lim` 返回并支持 `11103` 兑换。
3. **异兽送福 / 迎新签到 / 希腊基金（`4080101`, `7170001`, `4210202`，3 条）**：
   - `4080101`（`ActBlessingNewWindow`）：返回 `[{"key": "signin", "value": "1#1#1_2#0#0_..."}]`（`day#st#prog`）+ `11103` 拆信封领奖；
   - `7170001`（`ActXHXSigninWindow`）：返回 `[{"key": "state", "value": "1#1_2#0_..."}]`；
   - `4210202`（希腊基金，含 `recharge_id=421020200` + `sign_day`）：按基金返回 `lock`（`"1"`/`"0"`）与 `state`（`day#st`）并支持 `11103` 领 `sign_day[dk].award`。
4. **神魔礼包 A/B/C（`9002001..9002003`，3 条）**：`recharge_id` 为区间映射 `{"0-4": 900200101, "5-999": 900200102}`，按 `open_day` 取对应 `rc_id` 返回 `[{"key": "state", "value": "2" if bought else "1"}]`。
5. **首充赠礼-任务/孵蛋（`9000256/265/9020256`, `9000356/365/9020356`，6 条）**：`"jump_enable" in act_v and "pageant_shield" in act_v`，返回 `[{"key": "state", "value": "1#1_2#1_3#1"}]` 供开启状态展示与引导跳转。

---

## 三、全量收敛账单总览（3,134 条非占位行）

- **`#137` 基线（Wave 1~9C + Wave 10 单包模板已覆盖）**：**2,460 条**（`3,134 - 674`）
- **Wave 10 Batch 2（`wave10_batch2_spec.md`）**：**+242 条**（剩余 432 条）
- **Wave 10 Batch 3（本文档第 1~6 集群）**：**+120 条**（外加 **152 条** 占位/问卷/渠道天然不走 `11102`）
- **最终净剩未覆盖孤例**：精确 **160 条**（`432 - 120 - 152 = 160`，仅占全量 **5.1%**，几乎全部为一次性历史运营小游戏/绝版节日窗）。
