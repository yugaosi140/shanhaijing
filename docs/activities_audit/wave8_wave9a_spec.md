# Wave 8 与 Wave 9A（`4017xxx` / `4105xxx`）官方协议与资源规范审计

> 依据 `tools/gfsync/official_2026/config.data`（经 `mockserver/config_loader.py` 合并 `server_default`/`server_tag_*` 变体与 `activityLinkSkinConfig`）与 `tools/gfsync/official_2026/client_main.min.js` 实证提取；所有行号对照当前 `mockserver/handlers/*.py` 源码。

---

## 一、核心结论与阻断项摘要

| 类别 | 数量 | 关键阻断 / 缺陷 |
|---|---:|---|
| **Wave 8 独立协议** | 7 组 | 1) `11149`/`31148`：`tasks.upstar_act_id` 默认 `0`，`MainView.onUpStarPush` 不会自动弹窗（须 `7140501~7140505`）；<br>2) `11145`/`31145`：`mail_welfare_handlers.py:1926` 返回 `item: 200000003` + `state: "1#0"`，未对齐 `AlertTeHuiGiftView`（`9202100.item_label`）；<br>3) `11114`/`11134`：`mail_welfare_handlers.py:2061-2065` 未写入 `wenjuan_ready`；`11135` 支持独立发奖但缺前置校验。 |
| **Wave 9A 未实现** | 6 个 | `4017101`(星阵闪耀)、`4017301`(法阵战令)、`4017501`(迎新启幕)、`4017601`(山海乐刮刮乐)、`4017803`(梦回敦煌游历)、`4105013`(合成抽奖鹊桥引仙) 当前 `11102`/`11143` 无专用实现（返回 `None` 或落入通用 `day=7` 兜底）。 |
| **Wave 9A 契约错配** | 4 个 | 1) **`4105102`（书海周卡）**：`QiXiOrderWindow` 读 `buy`+`target`+4 列 `state`，`11144` 发 `{key:"get_award", value:"1"\|"2"\|"3"}`；现 `#8` 返回 `lock`+3 列 `state` 且 `11144` 按档位号解析；<br>2) **`4105300`（七天连充）**：`SevenDayRechargeView` 额外需要 `award_state` 与 `11103 {key:"get", value:"0"}`（领取 `fin_award`）；<br>3) **`4017901`（神兵冲榜）**：`task_rank_handlers.py` 未实现 `rank_type == 999` 神兵评分计算（走默认 `my_combat`）；<br>4) **`4017201`（星阵目标）**：须确认进度绑定 `4017101` 抽卡次数（`tasks.wave6["4017101"]["draws"]`）。 |

---

## 二、Wave 8 系统契约与现网缺口核查

### 1. 逐鹿天下（`11136~11142`）
- **窗口打开**：`ModuleConst.ZHUCHUANG_WINDOW`（`ZhuchuangWindow`），含 3 个页签：
  - Tab 0 `ZhuchuangVoteView` -> `reqZhuchuangInfo(act_id, main_id)`（`11136` -> `31136`）
  - Tab 1 `ZhuchuangMatchView` -> `reqZhuchuangMatch(act_id, main_id)`（`11137` -> `31137`）
  - Tab 2 `ZhuchuangPKView` -> `reqZhuchuangPK(act_id, main_id)`（`11138` -> `31138`）
- **协议载荷（`client_main.min.js`）**：
  - `11139` `reqZhuchuangVote(act_id, main_id, team_id, type, cost_id)`（下注）；
  - `11140` `reqZhuchuangSend(msg)`（评论，上限受 `config.comment_dailytime` 与 `config.comment_word_limit` 限制）；
  - `11141` `reqZhuchuangZan(info)`（点赞）；
  - `11142` `reqZhuchuangAward(act_id, main_id)`（领下注奖）。
- **配置表**：`BrawlConfig`（`ranks` / `team_ary` / `camp` / `artifact` / `couples` / `guard_beast`）+ `talkstarConfig`。
- **`ZhuchuangPKView.updateInfo`（`31138`）严格契约**：若 `!t.team_info || "0" == t.team_info` 则整页隐藏显示空提示；`xiazhuInfo = strToArray(t.team_info)` 每行至少 5 列（`[team_id, ..., odds, state_vote, can_award]`：`n[3]=="1"` 且 `left_timer>0` 且 `!vs_id` 可下注；`vs_id && n[4]=="1"` 可领奖 `11142`）；`suc` 为 `1` 或 `2` 时显示胜负标。

### 2. 跨服考古（`21701~21711`）
- **入口与窗口**：
  - 主题入口：`ACTIVITY_BOTTOM3_WINDOW#4500200#4500702`（`ActKaoGuTopView`，发 `11701` `RANK_TYPE.KAOGU_PERSON` / `RANK_TYPE.KAOGU_GUILD`，点前往打开 `KAOGU_ENTER_WINDOW`）；
  - 核心窗口：`KAOGU_ENTER_WINDOW`（`KaoGuEnterWindow`）、`KAOGU_MATCH_WINDOW`（`KaoGuMatchView`）、`KAOGU_SETTING_WINDOW`、`KAOGU_MATCH_LIST_WINDOW`、`KAOGU_ENEMYINFO_WINDOW`、`KAOGU_DISPATCH_WINDOW`、`KAOGU_TASK_WINDOW`。
- **C2S 协议**：`21701 {act_id, msg:1, area, match}`、`21702 {act_id, id}`、`21704 {act_id, tag}`、`21705 {act_id, code, area, match, type, shovel}`、`21706 {act_id}`、`21707 {type}`、`21709 {act_id, pos, id}`。

### 3. 异兽归真（`10292 / 30292`）
- **视图**：`PartnerUpStarGuizhenView` + `PartnerGuizhenChooseView`。
- **C2S（`10292`）**：`{type, partner, cost_partner}`
  - `type = 0`：查询（`partner = uid`）；
  - `type = 1`：返璞（`cost_partner` 为消耗异兽 `uid`）；
  - `type = 2`：抱元；
  - `type = 3`：守一（`cost_partner` 为 `"uid1_uid2_..."` 下划线拼接）。
- **S2C（`30292`）**：`{type, partner, total_exp, day_exp, add_exp}`（对照 `ReturnSelfConfig.config` 与 `ReturnSelfConfig.exp`）。

### 4. 全民福利（`11108 / 11109`）
- **打开路径**：由战令类界面（如 `ArmbandNewView`）打开 `ModuleConst.QUANMINFULI_WINDOW`（`QuanMinfuliView`），入参 `{data: pkt31108, type: act_id, lock: lockState, main_id}`。
- **契约**：`31108 / 31109` 返回 `infos` 至少含 `infos[0]`（`key="list"`，格式 `"1#st_2#st_..."`，`st`: `0`未达/`1`可领/`2`需解锁战令/`3`已全部领完）与 `infos[1]`（`key="times"`，购买人数），配置读取 `activityConfig[type].group_buy.group_award`（现 `world_init_handlers.py:6065-6115` 已对齐）。

### 5. 问卷弹窗（`11114 / 11133~11135`）
- **打开链路**：`31133` 推首页 `wj_list` -> 点开 `WENJUAN_AWARD_WINDOW`（`WenJuanAwardWindow`）发 `11134 {wj_id}` -> `31134` 回 `{wj_id, detail, award, award_list}`（`award`: `0`未填/`1`可领/`2`已领）；点答题开 `WENJUAN_WINDOW` 提交 `11114 {act_id, cons}`，点领奖发 `11135 {wj_id}`。
- **现网缺口（`mail_welfare_handlers.py:2047-2136`）**：
  1. `11114` 直接把 `act_id` 写入 `wenjuan_claimed` 并立即发奖，未写入 `wenjuan_ready`；导致 `11134` 的 `ready = wf.get("wenjuan_ready") or []` 分支永远走不到 `is_awarded = 1`；
  2. `11135` 允许未提交 `11114` 直接领取，未校验 `wj_id in wenjuan_ready` 或已答记录。

### 6. 小浣熊盲盒与特惠推送（`11145 / 31145`）
- **客户端真实契约（`onActivityTeHuiGift` + `AlertTeHuiGiftView.updateView`）**：
  - 客户端收到 `31145` 后检查 `StringUtils.strToArray(t.state)` 中是否存在 `+s[1] != 0` 的条目（或空串兜底），然后调用 `GlobalView.openAlertTeHuiGiftView(t)`；
  - `AlertTeHuiGiftView.updateView(t)` 读取 `e = Config.getActConfigById(t.act_id)`：
    - `i = e.item_label`，以 `String(t.item)` 为键查 `i[t.item]` 的 `popup_window` / `dec` / `jump_window`；
    - `a = e.label`，以首条 `+s[1] > 0` 的 `s[0]`（默认 `"1"`）为键查 `a[o].recharge_id` 对应 `rechargeConfig`。
  - 2026 `activityConfig` 中**唯一**具有 `item_label` 的活动为 **`9202100`**（`item_label` 键为 `200000002`, `200000009`, `201000002`, ...；`label` 键 `"1".."6"` 对应 `recharge_id: 920200001..920200006`）。
- **现网缺陷（`mail_welfare_handlers.py:1896-1940`）**：
  - `31145` 返回 `{"act_id": code, "item": 200000003, "left_time": 604800, "state": "1#0"}`：`code` 未映射到 `9202100`，`200000003` 不在 `9202100.item_label` 中，且 `"1#0"` 第二列为 `0` 导致 `onActivityTeHuiGift` 无法选中有效档位（所幸 `@client-compat` `#110` 已在前端加了判空兜底防崩；若需后端自洽，建议区分 `11145` 盲盒实物提交与 `9202100` 特惠弹窗回包，或对未知 `code` 兜底 `act_id=9202100, item=200000002, state="1#1"`）。

### 7. 升星推送礼包与招募 UP 广告区分（`11149 / 31148` vs `31105`）
- **`11149` -> `31148`（`RES_ACT_UPSTAR_PUSH`）**：
  - `MainView.onUpStarPush(t)` 读取 `t.act_id`，遍历 `activityConfig["activity_list2"]` 中 `+item.key === t.act_id`，打开 `ModuleManager.instance.openModule(item.name)`；
  - `activity_list2` 中合法的升星推送礼包条目仅有：**`7140501`（6星）、`7140505`（9星）、`7140502`（8星）、`7140503`（10星）、`7140504`（12星）**，打开 `ACT_UPSTAR_GIFT_WINDOW#714050X#714050X`（`ActUpStarGiftPushWindow`，随后发 `11102 {id: 714050X, main_id: 714050X}`）；
  - **现网缺陷（`world_init_handlers.py:6727-6730`）**：`tasks.upstar_act_id` 默认 `0`，`31148` 返回 `{"act_id": 0}` 导致 `MainView.onUpStarPush` 跳过不弹窗！建议在升星/初始状态按异兽星级解锁并回传有效 `7140501~7140505`（且该活动须在 `31101` 开放列表或 `getActIsOpen` 可见，因 `ActUpStarGiftPushWindow.updateTime` 检查 `!getActIsOpen(id) || leftTime <= 0` 会自动关闭窗口）。
- **注意区分 `31105`（`onResActPushAd`）**：`31105` 需要 `{"type": 1, "act_id": 9012101}`（属于 `activityConfig["activity_recruit_up"]`），用于弹出 `AlertRecruitUpView`，切勿与 `31148` 混淆。

---

## 三、Wave 9A（`4017xxx` / `4105xxx`）11 个活动协议与配置全规格

### 总览与路由器对照

| 活动 ID | 名称 | 客户端视图 / 打开方式 | 协议号 | 依赖配置表 / `activity_id` 映射 | 现网状态 |
|---|---|---|---|---|---|
| `4017101` | 星阵闪耀 | `ACTIVITY_BOTTOM3_WINDOW#4017100#4017101` (`ActFormationGetView`) | `11102/11103` | `activityConfig["4017101"]` | **缺失** |
| `4017201` | 星阵目标 | `ACTIVITY_BOTTOM3_WINDOW#4017200#4017201` (`ActivityOpenView`) | `11102/11103` | `activityConfig["4017201"]`（关联 `4017101`） | 走通用 `#12`，须核验进度联动 |
| `4017301` | 法阵战令 | `ACTIVITY_BOTTOM3_WINDOW#3100701#4017301` (`ActivityStarGiftView`) | `11102/11103` | `activityConfig["4017301"]` (`task` 顶层) | **缺失** |
| `4017501` | 迎新启幕 | `ACTIVITY_BOTTOM3_WINDOW#4017500#4017501` (`ActNewYearStartView`) | `11143/11144` | `activityConfig["4017501"]` + `InaugurateConfig` (`wish`/`pool`/`task`) | **缺失** |
| `4017601` | 山海乐（刮刮乐） | `ACTIVITY_BOTTOM3_WINDOW#4017600#4017601` (`ActScrapeView`) | `11143/11144` | `activityConfig["4017601"]` + `ScrapingConfig` (`wish`/`pool`) | **缺失** |
| `4017803` | 梦回敦煌游历 | `ACT_TRAVEL_WIONDW#4017800#4017803` (`ActYouLiWindow` + `ActYouLiShopWindow`) | `11143/11144` | `activityLinkSkinConfig[4017803]->4017801` + `TravelConfig` (`city`/`prize`/`label`/`pool`) | **缺失** |
| `4017901` | 神兵冲榜-三国 | `ACTIVITY_BOTTOM3_WINDOW#4017900#4017901` (`ActRankView`) | `11143` + `11701(type=999)` | `activityConfig["4017901"]` (`rank_type: 999`) | **`rank_type=999` 缺神兵评分分支** |
| `4105013` | 合成抽奖-鹊桥引仙 | `ACTIVITY_BOTTOM3_WINDOW#4105000#4105013` (`ActQueqiaoView`) | `11143/11144` | `activityLinkSkinConfig[4105013]->4105013` | **缺失** |
| `4105102` | 弹窗周卡-书海周卡 | `QIXI_ORDER_WINDOW` (`QiXiOrderWindow`, `tabIdx=4105101, tabIdx2=4105102`) | `11143/11144` | `activityLinkSkinConfig[4105102]->4105101` (`compat: 0`) | **契约错配（#8）** |
| `4105172` | 幸运扭蛋-三伏之初 | `ACTIVITY_BOTTOM3_WINDOW#4105100#4105172` (`ActGashaponView("ActGashaponView2Skin")`) | `11143/11144` | `activityLinkSkinConfig[4105172]->4105115` + `act41051XXConfig` | **已实现（#9）**，核查细项 |
| `4105300` | 七天连充-万界创世 | `ACTIVITY_BOTTOM3_WINDOW#4105300#4105300` (`SevenDayRechargeView("ActSevenDayRechargeViewSkin")`) | `11102/11103` | `activityConfig["4105300"]` (`fin_award` + `label`) | **契约缺字段（#10 缺 `award_state` 与领奖）** |

> [!IMPORTANT]
> 凡存在于 `activityLinkSkinConfig` 的活动（`4017501`、`4017601`、`4017803`、`4017901`、`4105013`、`4105102`、`4105172`），前端 `ActivityProxy.reqOpenActInfo` / `reqGetActAward` 自动走 **`11143` -> `31143` (`RES_SINGLE_ACTIVITY_INFO`)** 与 **`11144` -> `31144` (`RES_GET_ACTIVITY_AWARD`)**；未入该表的（`4017101`、`4017201`、`4017301`、`4105300`）走 **`11102` -> `31102`** 与 **`11103` -> `31103`**。两套接口当前均共用 `build_limited_activity_infos` 与 `_handle_11103` 分发逻辑（注意 `31143`/`31144` 回包必须带 `id: act_id` 与 `left_time > 0`）。

---

### 各活动精确协议契约

#### 1. `4017101` 星阵闪耀（`ActFormationGetView`）
- **配置字段**：`cost: [203001049, 1]`、`diamond_cost: [200000003, 500]`、`cost_time: 10`（仙玉购买上限）、`choice: [201600401, ...]`、`choice_follow`、`exchange_id`、`exchange_id_follow`、`award`、`num`、`prob`、`guaranteed`。
- **S2C `infos`（`31102 / 31103`）**：
  - `{"key": "item", "value": "<cid>"}`：当前选中的心愿法阵 `cid`（未选传 `"0"`，选后传 `choice` 中 `cid`）；
  - `{"key": "times", "value": "<int>"}`：剩余可用仙玉抽卡次数（初始 `config.cost_time`）。
- **C2S `11103` 操作**：
  - `EliteRecruitChose` 选心愿：`{key: "item", value: "<cid>"}` -> 校验 `cid in config.choice`，写入状态并更新 `item`；
  - 抽取：`{key: "get", value: "1" | "10"}` -> 优先扣 `config.cost`（`203001049`），不足时扣 `config.diamond_cost`（按差额 `cnt - have` 计费）并扣减 `times`；
  - 抽奖结果与前端特效：`ActFormationGetView` 监听 **`EventConst.RES_FORMATION_GET`（仅由通用发奖推送 `t.type == 4017101` 触发：`31112` / `push_award_and_sync(..., award_type=4017101)`）**！同时**递增 `tasks.wave6["4017101"]["draws"]`** 供 `4017201` 联动。

#### 2. `4017201` 星阵目标（`ActivityOpenView` / `ActivityOpenItem`）
- **配置字段**：`label["1".."20"]` = `{"dec", "target": 10..800, "task": 4017101, "award": [[cid, cnt]]}`。
- **S2C `infos`（`31102 / 31103`）**：
  - `{"key": "state", "value": "1#st#prog_2#st#prog_..."}`（`st`: `0`未达/`1`可领/`2`已领，`prog = min(draws_4017101, target)`）。
- **C2S `11103`**：`{key: "get", value: "<tier_id>"}`。
- **核查要求**：确认 `world_init_handlers.py` `#12` 中 `_compute_activity_task_progress(state, trow.get("task"), ...)` 在 `task == 4017101` 时确实读取 `tasks["wave6"]["4017101"]["draws"]` 而非默认返回 0。

#### 3. `4017301` 法阵战令（`ActivityStarGiftView` / `DLCGiftItem`）
- **配置字段**：`main_id: 3100701`、`base: "xmzx_dt_5"`、`target: "15050001"`、`quality: [1505, 1506]`、`task["1".."9"] = {"code": [15050001], "award_free": [...], "recharge_id": [401730101]}`。
- **S2C `infos`（`31102 / 31103`）**：
  - `{"key": "cid", "value": "<target_or_best_formation_id>"}`：`ActivityStarGiftView.getAwardData` 对 `act_id == "4017301"` **直接令 `n = a`（不再查 `partnerConfig.same_id`！）**，然后计算 `c = i + n`（即 `max + cid`）并与 `r[d+1].code[0]` 比较；因此若传 `cid = "15050001"`，`max` 为相对偏移 `0..8`（对应达成星级/法阵阶数 `15050001..15050009`）；
  - `{"key": "max", "value": "<int>"}`（当前达成阶数偏移，如 `0..8`）；
  - `{"key": "state", "value": "1#free#buy_2#free#buy_..."}`（`free`/`buy`: `0`未达/`1`可领或可购/`2`已领或已购）；
  - `{"key": "history", "value": ""}`。
- **C2S `11103`**：`DLCGiftItem` 领免费档发 **`{key: "get_free", value: "<index>"}`**；付费档走直购充值 `SdkUtils.pay(recharge_id[0])`。

#### 4. `4017501` 迎新启幕（`ActNewYearStartView` + `ActNewYearStartTaskView`）
- **配置表**：`activityConfig["4017501"]` + `InaugurateConfig["wish"]["1"]`、`InaugurateConfig["pool"]["1"]`、`InaugurateConfig["task"]["1"]`（索引取 `wish_id.split("_")[1]` 等）。
- **S2C `infos`（`31143 / 31144`）**：
  - `dlc`: 当前主题阶段（至少保证 `>= 0`，对应 `InaugurateConfig.wish[i].dlc` 过滤）；
  - `state`: `"1"`（许愿树阶段 `starNode1`）或 `"2"`（抽取阶段 `starNode2` + `btnNode` 可操作，**常规开服/活动期应可切 `"2"` 或按配置阶段切 `"2"` 否则无法选大奖与抽奖**）；
  - `label_state`: 任务串 `"<cid>#<prog>#<st>_..."`（`cid` 为 `InaugurateConfig.task["1"]` 的 key 如 `8, 26...`；`st`: `"0"`前往/`"1"`可领/`"2"`已领）；
  - `select`: 已选心愿 `wish` 的 `cid`（未选 `"0"`，选后 `"1".."N"`）；
  - `cont`: 许愿进度累计次数（保底倒计时 `wish_guarantee.guarantee - cont`）；
  - `is_big`: 是否已中当前心愿大奖（`0`未中/`1`已中）；
  - `xy_time`: 阶段倒计时秒数（可选，`"0"` 时不在 `refreshDelay` 反复触发 `reqOpenActInfo`）；
  - `big_award`:（仅中大奖时下发）`"<cid>#<num>_..."`，前端弹 `addActOneAwardView`。
- **C2S `11144` 操作**：
  - 选大奖（`XIANLV_NEWTREASURE_CHOSE`）：**`{key: "select", value: "<1-based index>"}`**（客户端传 `String(choseIndex + 1)`！）；
  - 抽奖：**`{key: "recruit", value: "1"}`**（扣 `cost_1: [[203001134, 1]]`）；
  - 任务领奖（`ActNewYearStartTaskItem`）：**`{key: "get", value: "<task_cid>"}`**。

#### 5. `4017601` 山海乐·刮刮乐（`ActScrapeView`）
- **配置表**：`activityConfig["4017601"]`（`num: 18`, `cost_1: [[203001133, 1]]`, `diamond_cost_1: [[200000003, 1000]]`, `cost_time: 5`, `award_pool: {"1":"ggl_a",...,"5":"ggl_e"}`）+ `ScrapingConfig["wish"]["1"]`、`ScrapingConfig["pool"]["1"]`。
- **S2C `infos`（`31143 / 31144`）**：**注意 `dlc` 必须在 `big` 之前！**（`ActScrapeView.update` 按 `infos` 顺序解析，`case "dlc"` 才填充 `this.wishArr`，而 `case "big"` 直接索引 `this.wishArr[this.bigID]`！）
  - `{"key": "dlc", "value": "<int>"}`（首位！如玩家当前或 `105`）；
  - `{"key": "big", "value": "<0-based index or -1>"}`（未选传 `"-1"`，选中传 `wishArr` 下标 `"0".."N"`）；
  - `{"key": "num", "value": "<int>"}`（累计/剩余次数数字）；
  - `{"key": "start", "value": "0" | "1"}`（是否已开启当前刮刮卡）；
  - `{"key": "print", "value": "1#2#3#...#5"}`（共 `config.num = 18` 个 `#` 分隔键，值为 `config.award_pool` 的 key `"1".."5"`）；
  - `{"key": "cost", "value": "<int>"}`（剩余仙玉购买次数，初始 `config.cost_time = 5`）；
  - （仅开奖时下发）：`{"key": "award", "value": "1"}`（触发展示 `ActScrapeAwardView`）与可选 `{"key": "award_big", "value": "<cid>#<num>_..."}`。
- **C2S `11144` 操作**：
  - 选大奖（`EliteRecruitChose`）：`{key: "big", value: "<0-based index>"}`；
  - 开始刮奖（`touchBegin`）：`{key: "start", value: "1"}`（扣 `cost_1` 或 `diamond_cost_1` 并生成 18 格 `print`）；
  - 刮开领奖（`onGetAward`）：`{key: "award", value: "1"}`（发奖、重置 `start="0"` 并附带 `award` info）。

#### 6. `4017803` 游历玩法A-梦回敦煌（`ActYouLiWindow` + `ActYouLiShopWindow`）
- **重要路径**：主入口为 `ACT_TRAVEL_WIONDW#4017800#4017803`（`activityLinkSkinConfig[4017803].activity_id = 4017801`），全屏独立窗口（非 `ActivityBottom3Window`）。
- **配置表**：`TravelConfig` / `DunhuangTravelConfig`（`city`, `prize`, `label`, `pool`；按 `pool_id`/`prize_id`/`label_id`/`city_id` 的 `"_"` 后缀查，如 `city_2 -> "2"`）。
- **S2C `infos`（`31143 / 31144`）**：
  - `dlc`: 当前等级阶段；
  - `state`: 当前游历阶段（如 `"1"`，对应 `up_stage["1"]`）；
  - `up_time`: 剩余时间秒数；
  - `cont`: 累计游历次数；
  - `label_state`: 累计次数箱子 `"10#st_20#st_30#st_40#st_50#st_..."`（key 严格对齐 `prize` 表，`st`: `0`/`1`/`2`）；
  - `shop_state`: 礼包列表 `"<idx>#<bought_cnt>#<st>_..."`（对应 `label` 表 `recharge_<idx>`；`st`: `"1"`可买/`"2"`售罄）；
  - `free`: 剩余免费次数（`0` 或 `1`）；
  - `select`: 当前选中的 `pool` 项 `cid`（来自 `config.up_stage[state]`，如 `1..27`，未选 `"0"`）；
  - `last_big`: 再游历几次数必得大奖（`-1` 隐藏提示）；
  - `cost_time`: **已用**仙玉次数（前端算 `costLimit = config.cost_time - Number(o)`！初始传 `"0"`）；
  - （抽奖结果）：`big_award`（`"<cid>#<num>_..."`）与 `award`（`"<cid>#<num>_..."`）。
- **C2S `11144` 操作**：
  - 选大奖（`XIANLV_NEWTREASURE_CHOSE`）：`{key: "select", value: "<pool_cid>"}`（客户端传 `up_stage[choseIndex]`）；
  - 游历抽奖：`{key: "recruit", value: "1" | "10"}`（优先免费 `free`，再扣 `cost_1`，再扣 `diamond_cost_1` 并增加 `cost_time`）；
  - 领累计箱子：`{key: "get", value: "<prize_key>"}`；
  - 领免费礼包（`ActYouLiShopItem`）：`{key: "gift", value: "<shop_idx>"}`（付费走 `SdkUtils.pay`）。

#### 7. `4017901` 神兵冲榜-三国（`ActRankView` + `11701`）
- **配置**：`rank_type: 999`、`score_limit: {1..5}`、`rank_award`。
- **现网缺陷（`task_rank_handlers.py:728-729`）**：`_build_rank_entries` 未识别 `rank_type == 999`，玩家分数直接回落 `my_combat`、机器人分数回落 `r_pow`。
- **修复要求**：在 `task_rank_handlers.py` `_build_rank_entries` 为 `rank_type == 999` 计算神兵总评分（遍历玩家 `artifacts` / `role.shenbing_score` 汇总或合理阶梯映射），并确保 `11701` 返回 `params = str(score)`、`my_rank.index` 对齐 `ActRankView.updateSelf`。

#### 8. `4105013` 合成抽奖-鹊桥引仙（`ActQueqiaoView`）
- **配置**：`award_select: {"101": {"award": [[cid, cnt], ...]}}`、`award_pool: {"1": 纸鹤, "2": 千纸鹤, "3": 辉纸鹤}`（含 `cost`、`additional` 必得高一阶纸鹤与 `add_award` 随机掉落）。
- **S2C `infos`（`31143 / 31144`）**：
  - `dlc`: `"101"`（须能命中 `config.award_select[dlc]`！不能传默认 `0` 或 `105`，因 `award_select` 仅含 key `"101"` 或动态取 `next(iter(award_select.keys()))`！）；
  - `big`: `"<idx0>_<idx1>"`（`0-based` 下标对应 `award_select[dlc].award` 两格自选大奖；未选传 `"-1_-1"`）。
- **C2S `11144` 操作**：
  - 选大奖（`GeminiRecruitChose` 带 `reqIndex: true`）：`{key: "item", value: "<idx0>_<idx1>"}`（如 `"0_1"`）；
  - 许愿：`{key: "get", value: "<pool_key>_<count>"}`（如 `"1_1"`、`"2_10"`、`"3_100"` -> 按 `award_pool[pool_key].cost` 扣材、发放 `additional` 高阶纸鹤及 `award_show`/`award_select` 奖励并推送发奖）。

#### 9. `4105102` 弹窗周卡-书海周卡（`QiXiOrderWindow`）
- **入口与皮肤映射**：`activityLinkSkinConfig[4105102] = {activity_id: 4105101}`（`QiXiOrderWindow`，`ModuleConst.QIXI_ORDER_WINDOW`），协议走 `11143 / 11144`。
- **与现网 `#8`（`world_init_handlers.py:3869-3892` & `L5772-5794`）的 3 处硬性错配**：
  1. **`infos` 键名错配**：现网返回 `{"key": "lock", ...}`，而 `QiXiOrderWindow.updateView` 要求：
     - **`{"key": "buy", "value": "<buy0>#<buy1>"}`**（如 `"0#0"` / `"1#0"`；`buyShow=[0,0,1]`，Tab 0/1 看 `isBuy[0]` 是否购买 `money_id`，Tab 2 看 `isBuy[1]` 是否购买 `money_id2`）；
     - **`{"key": "target", "value": "<int>"}`**（当前激活/预览行 `1..7`，如 `min(7, open_day)`；注意客户端只读 **`tempState[t.target - 1][this.index + 1]`** 作为当前所有 7 行展示状态！若无特殊逐天解锁需求，至少保证 `tempState[target-1]` 正确反映 `[row_idx, free_st, high_st, high2_st]`，且第 0 行至第 `target-1` 行均为 4 列）；
     - **`{"key": "state", "value": "1#f#h#h2_2#f#h#h2_..."}`**：每行 **4 列**（含 `high2` 兜底 `0`）。
  2. **`11144` 领奖参数错配**：`QiXiOrderWindow.onItemClickHandler` 发送 **`{key: "get_award", value: "" + (this.index + 1)}`**（即 `value` 为 `"1"` 免费页 / `"2"` 高级页 / `"3"` 豪华页，**而非档位行号**！）；现网 `L5776` 将 `val` 当 `lbl[tk]` 单行领取且同时领走 `award`+`high_award`，会导致：点免费页 `"1"` 只领到第 1 天、或把未点的页签一起领掉！应按 `value`（`"1"`=`award` / `"2"`=`high_award` / `"3"`=`high_award2`）批量领取该页全部未领已解锁档位（同时保留对旧直传档位 key 的兼容）。
  3. **注意隔离范围**：`ArmbandNewView` 仍读取 `"lock"` + 3 列 `"state"`，修改 `#8` 时需精准匹配 `QiXiOrderWindow` 家族（`4105101~4105109`, `4105210`, `4105296`, `4109199` 及 `activityConfig` 中带 `buy.eyes_award` 的周卡/七夕令），避免误伤 `ArmbandNewView`。

#### 10. `4105172` 幸运扭蛋-三伏之初（`ActGashaponView("ActGashaponView2Skin")`）
- **配置**：`activityLinkSkinConfig[4105172] -> activity_id: 4105115`；配置主表 `act41051XXConfig`（`4105172_round`、`4105172_label1..3`）。
- **现网核对（`world_init_handlers.py:3895-3915`, `L5686-5758`）**：
  - `11143 / 11144` 返回 `dlc`, `type`, `num`, `cost`, `big`, `egg`, `free`, `final`, `next`，均已对齐；
  - **两项细节建议核验**：1）抽中预设大奖时除 `award` 外应能产出 `big_award` 并同步更新 `big` 中对应 `type#idx#state` 的 `state=1`，否则客户端 `bigInfo[type].state` 不会置 1（无法触发自动跳下一轮）；2）`egg` 在 `resource` 存在银蛋/金蛋（`3`/`4`）时支持按稀有度返回 `3`/`4` 播对应特效。

#### 11. `4105300` 七天连充-万界创世主题（`SevenDayRechargeView("ActSevenDayRechargeViewSkin")`）
- **配置**：`fin_award: [202002403, 25]`、`label["1".."7"] = {"name", "recharge_id": 410530000..410530006}`。
- **S2C `infos`（`31102 / 31103`）**：
  - `{"key": "state", "value": "1#st_2#st_..._7#st"}`：`SevenDayRechargeItem` 读 `l[h][1]`：`0`未解锁、`1`可购买（今日及之前已解锁未购）、`2`已购买；
  - **`{"key": "award_state", "value": "0" | "1" | "2"}`（现网缺失！）**：
    - `SevenDayRechargeView.setView` 检查 `0 == s.award_state` 显示灰暗遮罩 `awardMask`；
    - `SevenDayRechargeBigAwardShow.initShow` 检查 `1 == state` 显示「领取」并点击发送 **`{key: "get", value: "0"}`**（其余状态按钮为「确定」仅关闭窗口）。故 `0`=未全部购齐，`1`=7 天均已购买可领 `fin_award`，`2`=已领 `fin_award`。
- **现网缺陷（`world_init_handlers.py:3918-3938` `#10` & `L5799-5814`）**：
  - 当前 `4105300` 落入通用 `#10` 直购包，仅返回 `state` 且未计算按天解锁状态（全返回 `1`），缺少 `award_state`，且 `11103` 未处理 `{key: "get", value: "0"}` 发放 `fin_award`。

---

## 四、分角色整改与联调行动清单

### `@backend-core`（后端核心活动与协议修复）
1. **Wave 9A 新增 6 项专用处理器（`mockserver/handlers/world_init_handlers.py`）**：
   - `4017101`（星阵闪耀）：支持 `11102`（`item`, `times`）+ `11103` `item` 设心愿 / `get` 1或10连抽 + 推送 `award_type=4017101`（触发 `RES_FORMATION_GET`）+ 同步 `4017101.draws`；
   - `4017301`（法阵战令）：支持 `11102`（`cid="15050001"`, `max`, `state`, `history`）+ `11103` `get_free` 领奖（注意 `task` 在顶层且不查 `partnerConfig`）；
   - `4017501`（迎新启幕）：结合 `InaugurateConfig` 支持 `11143`（`dlc`, `state="2"`, `label_state`, `select`, `cont`, `is_big`, `xy_time`）+ `11144` `select`/`recruit`/`get`；
   - `4017601`（山海乐）：结合 `ScrapingConfig` 支持 `11143`（**`dlc` 必须在 `big` 之前** + `num`, `start`, `print`, `cost`）+ `11144` `big`/`start`/`award`；
   - `4017803`（梦回敦煌）：结合 `TravelConfig` 支持 `11143`（`dlc`, `state`, `up_time`, `cont`, `label_state`, `shop_state`, `free`, `select`, `last_big`, `cost_time=used`）+ `11144` `select`/`recruit`/`get`/`gift`；
   - `4105013`（鹊桥引仙）：支持 `11143`（`dlc` 必为 `award_select` 有效键如 `"101"`, `big="-1_-1"` 或 `"idx0_idx1"`）+ `11144` `item`（`"idx0_idx1"`）与 `get`（`"<poolKey>_<cnt>"`）。
2. **Wave 9A 现有 4 项修复**：
   - **`4105102`（书海周卡/七夕令家族，`world_init_handlers.py:3869-3892, 5772-5794`）**：与 `ArmbandNewView` 拆开，对 `QiXiOrderWindow` 家族下发 `buy`（`0#0`）+ `target` + **4 列** `state`，且 `11144` 兼容处理 `{key:"get_award", value:"1"|"2"|"3"}`；
   - **`4105300`（七天连充，`world_init_handlers.py:3918-3938, 5799-5814`）**：针对含 `fin_award` 的七天连充补全按天解锁 `state`（`0`/`1`/`2`）、`award_state`（`0`/`1`/`2`），并在 `11103` 处理 `{key:"get", value:"0"}` 发放 `fin_award`；
   - **`4017201`（星阵目标）**：核查并确保 `_compute_activity_task_progress` 对 `task=4017101` 读取 `4017101` 抽奖累计次数；
   - **`4105172`（幸运扭蛋）**：抽中大奖槽时置 `big` 对应 `state=1` 并下发 `big_award`。
3. **`11149 / 31148` 升星推送（`world_init_handlers.py:6727-6730`）**：修复默认 `upstar_act_id = 0` 问题（在角色/异兽升星或初始化时设置 `7140501~7140505`，并确保 `getActIsOpen` 有效）。
4. **`4017901` 神兵冲榜（`mockserver/handlers/task_rank_handlers.py:728`）**：为 `rank_type == 999` 补全神兵总评分统计分支，不再回落 `my_combat`。

### `@backend-welfare`（Wave 8 福利弹窗完善与单测覆盖）
1. **`11114 / 11134 / 11135` 问卷状态流（`mockserver/handlers/mail_welfare_handlers.py:2047-2136`）**：修补 `11114` 提交后写入 `wenjuan_ready`、领奖校验状态，确保 `WenJuanAwardWindow` 的 `0 -> 1 -> 2` 状态流转与单测闭环。
2. **`11145 / 31145` 对齐检查（`mail_welfare_handlers.py:1896-1940`）**：确认实物盲盒提交流程同时兼容 `AlertTeHuiGiftView`（`9202100.item_label`）协议字段。
3. **补充自动化回归测试**：待 `@backend-core` 落盘后，在 `test_official_2026_activity_*.py` 新增 Wave 9A 11 个活动的 `11102/11143`、`11103/11144` 全状态流转与扣费/防重断言。

### `@client-compat`（前置防护复核）
- 您在 `#110` 的 `AlertTeHuiGiftView`、`ActivityStarGiftView`、`SevenDayRechargeView`、`ActNewYearStartView`/`TreasureUpView`、`ActQueqiaoView`、`ActFormationGetView`、`QiXiOrderWindow`、`ActYouLiWindow` 与 `ActivityBottom3Window` 兜底已高度匹配上述官方契约；额外请复核一点：
  - `QiXiOrderWindow` 通过 `ModuleConst.QIXI_ORDER_WINDOW` 打开（而非 `ACTIVITY_BOTTOM3_WINDOW`）；确认打开 `4105102` 时 `this.data.id == 4105102`、`this.mainId == 4105101`（或 `4105102`）均可触发 `11143` 且不因 `tab` 为空或 `high_award2` 缺省导致异常。

### `@verifier`（E2E 实屏验收建议参数）
- 重点验证打开命令与关键断言：
  - **Wave 8**：`ZHUCHUANG_WINDOW`、`ACTIVITY_BOTTOM3_WINDOW#4500200#4500702` & `KAOGU_ENTER_WINDOW`、`PARTNER_WINDOW` 归真页（`10292`）、`QUANMINFULI_WINDOW`（`11108/11109`）、`WENJUAN_AWARD_WINDOW`（`11134->11114->11135`）、`11149`->`ACT_UPSTAR_GIFT_WINDOW#7140501#7140501`；
  - **Wave 9A**：
    - `ACTIVITY_BOTTOM3_WINDOW#4017100#4017101`（选心愿 + 1/10 连抽 -> 弹奖励窗 + `4017201` 进度增长）；
    - `ACTIVITY_BOTTOM3_WINDOW#3100701#4017301`（展示 9 档免费/付费战令，免费档可领）；
    - `ACTIVITY_BOTTOM3_WINDOW#4017500#4017501`（`state=2` 可选大奖、许愿、打开任务窗领奖）；
    - `ACTIVITY_BOTTOM3_WINDOW#4017600#4017601`（选 `big`、`start=1` 刮开 18 格并领奖）；
    - `ACT_TRAVEL_WIONDW#4017800#4017803`（选 `select`、游历、打开 `ACT_YOULI_SHOP_WINDOW` 免费领奖、累计里程碑）；
    - `ACTIVITY_BOTTOM3_WINDOW#4017900#4017901`（排行榜非全 0、神兵评分显示正常）；
    - `ACTIVITY_BOTTOM3_WINDOW#4105000#4105013`（选 2 个心愿大奖、许愿得高阶纸鹤与奖励）；
    - `QIXI_ORDER_WINDOW`（`tabIdx: 4105101, tabIdx2: 4105102` 书海周卡正确渲染、点击领取免费档不报错）；
    - `ACTIVITY_BOTTOM3_WINDOW#4105100#4105172`（设 5 个大奖、抽扭蛋、中奖/切下一轮）；
    - `ACTIVITY_BOTTOM3_WINDOW#4105300#4105300`（7 天连充列表 + 顶部最终大奖窗 `fin_award` 可查可领）。
