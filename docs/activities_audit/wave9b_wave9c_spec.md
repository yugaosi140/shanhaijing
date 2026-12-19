# Wave 9B 与 Wave 9C 官方协议、打开路径与现网缺陷审计

> 依据 `tools/gfsync/official_2026/config.data`（经 `mockserver/config_loader.py` 合并变体与 `activityLinkSkinConfig`）、`tools/gfsync/official_2026/client_main.min.js` 及 `mockserver/handlers/world_init_handlers.py` 实测回包提取。

---

## 一、全局高危共性与关键排雷清单

1. **已接入 `activityLinkSkinConfig` 必须走 `11143 / 11144`**：
   - Wave 9B：`4018601`、`4018701`、`4018801`、`4018901`、`8999996`、`4098767`(->`4098766`)；
   - Wave 9C：`9001201`、`9001501`(->`9001201`)、`9001354`、`9001454`、`9001701`(->`8016401`)、`9001801`(->`9001761`)；
   - 其余未入 `activityLinkSkinConfig` 的活动走 `11102 / 11103`；若在 `11102`/`11143` 返回 `None` 会触发 `world_init_handlers.py` 占位兜底或空 `infos`，客户端即报错「服务端返回数据异常」。
2. **协议键值顺序 / 列数 / 状态码反义 6 大高危错配（现网实测必挂）**：
   - **`4018601`（探险记 PVE）**：`ActSpringPVEView` 用 `split("#")` 解析 `state`（非 `1#0#0_...`！）且必须含 **`pass`**，否则 `chapterID == 0` 崩溃；
   - **`4018701`（新春赐福）**：`ActNewYearCiFuView` 要求 **`target`** + **`nums`** + **`state`**（`tier#st`），现网缺 `target`/`nums` 且 `state` 为 3 列；
   - **`4018801`（迎春接福拼图）**：`ActPuzzleView` 按 `split("#")` 解析 20 块拼图状态，且 `ActPuzzleTaskView` 额外读 **`task`**、`ActPuzzleBagView` 读 **`record`**；
   - **`4023701`（限时累充）**：`DLCRechargeView` 要求 **每档一条 `info`**（`"group#idx#st"`）+ 末条 `money`，现网仅返回 1 条导致跨边界崩溃；
   - **`4098767`（云墨书阁）**：`ActQueqiaoShopView` 读 **`item` / `lv` / `award`（或 `shopState`）**，根本不读 `"state"`；
   - **`9001201 / 9001501`（七天目标）** 与 **`9001701`（新年登录战令）**：
     - `ActSevenWindow` / `ActNewyearTargetView` 要求 `day` + `done` + `schedule` + **分天键 `"1".."7"`**（非 `"state"` 且不能截断 `[:25]`）；另外 `ACTIVITY_TARGET_WINDOW` 会先发 `reqOpenActInfo(9001299, 9001200)`；
     - `ActLogInOrderItem`（`9001701`）状态码**反义**：**`"0"`=未领（可领）**、**`"1"`=已领**，且需要 **`lock`**（`"0#0"`）+ **`lv`** + 4 列 **`state`**（`day#free#h1#h2`）。

---

## 二、Wave 9B（15 项）精确契约与现网状态

| 活动 ID | 名称 | 打开方式 / 客户端视图 | 协议号 | 现网 `build_limited_activity_infos` | 结论 |
|---|---|---|---|---|---|
| `4018001` | 异域探险-异域希腊 | `ACTIVITY_BOTTOM3_WINDOW#4018000#4018001` (`ActGreepExploreView`) | `11102/11103` | **`None`** | **缺失** |
| `4018601` | 探险记-PVE刷关 | `ACTIVITY_BOTTOM3_WINDOW#4018600#4018601` (`ActSpringPVEView`) | `11143/11144` | 走 `#12` (`day=7, state=1#0#0...`) | **契约错配** |
| `4018701` | 新春赐福 | `ACTIVITY_BOTTOM3_WINDOW#4018700#4018701` (`ActNewYearCiFuView`) | `11143/11144` | 走 `#10` (`state=1#1#1...`) | **契约错配** |
| `4018801` | 迎春接福-拼图+分享 | `ACTIVITY_BOTTOM3_WINDOW#4018800#4018801` (`ActPuzzleView`) | `11143/11144` | 走 `#12` (`state=1#0#0...`) | **契约错配** |
| `4018901` | 锦鲤红包-口令红包 | `ACT_NEW_YEAR_REDBAG_WINDOW` (`ActNewYearRedBagWindow`) | `11143` | **`None`** | **缺失** |
| `4020203` | 限购礼包-A-五月端阳 | `ACTIVITY_BOTTOM3_WINDOW#4020200#4020203` (`LIMITSHOP_NEW7`) | `11102/11103` | `state=0#1#1_..._11#1#99` | **基本可用**（注意嵌套时需 `dlc`） |
| `4020401` | 限购商城-轻絮舞风 | `ACTIVITY_WINDOW` (`XianGouGiftView`) / `ACTIVITY_BOTTOM3_WINDOW` (`ActKaiXueXianGouView`) | `11102/11103` | `state=0#1#1_..._11#1#9` | **`XianGouGiftView` 可用；若进 Bottom3 会误入 `ActKaiXueXianGouView` 读 `infos[0]` 崩溃** |
| `4020503` | 异兽试炼-五月端阳 | `ACTIVITY_BOTTOM3_WINDOW#4020500#4020503` (`ActivityShiLianWaterView`) | `11102` + **`10006`** | `limit=2, count=2, harm=0` | **`11102` 对齐；`10006` 未扣次数与写战绩** |
| `4020601` | 特惠礼包-轻絮舞风 | `ACTIVITY_BOTTOM3_WINDOW#4020600#4020601` (`XianShiSecNewAct`) | `11102/11103` | `state=0#1#1_1#1#1_2#1#1` | **可用**（含免费档可补充 `0` 档直领） |
| `4020796` | 小年满载-异兽试炼 | `ACTIVITY_BOTTOM3_WINDOW#4020700#4020796` (`ActivityShiLianWaterView`) | `11102` + **`10006`** | `limit=2, count=2, harm=0` | **同 `4020503`** |
| `4023507` | 新-心愿祈福-瑞气盈门 | `ACTIVITY_WINDOW` (`EliteRecruitNewView`) | `11102/11103` | **`None`** | **缺失** |
| `4023606` | 新-心愿匣子-碧海晴空 | `ACTIVITY_BOTTOM3_WINDOW#4023600#4023606` (`ActivityHeFuTigerNewView`) | `11102/11103` | **`None`** | **缺失** |
| `4023701` | 限时累充-轻絮舞风 | `ACTIVITY_BOTTOM3_WINDOW#4023700#4023701` (`DLCRechargeView`) | `11102/11103` | 走 `#12` (仅 1 条 `state=1#0#0...`) | **契约错配（必崩）** |
| `8999996` | 2023周年庆场景入口 | `ANNIVERSARY2023_WINDOW` (`ActAnniversaryWindow`) | `11143/11144` | `level, progress, state="1#1_..."` | **基本可用**（补全第3列 `time`，如 `1#2#0` 且默认 `2` 已开启更稳） |
| `4098767` | 云墨书阁-三周年庆 | `ACTIVITY_BOTTOM3_WINDOW#4098700#4098767` (`ActQueqiaoShopView`) | `11143/11144` | `state=1#0#0_..._4#0#0` | **契约错配（完全不读 `state`）** |

### Wave 9B 缺失/错配活动详规

1. **`4018001` 异域探险（`ActGreepExploreView`）**：
   - `11102` `infos`：`round`（当前轮 `"1"`）、`start_num`（格子下标 `"0".."30"`）、`choose_num`（骰子点数 `"0"` 未掷/`"1".."6"` 播动画）、`money_time`（普通骰剩余可买次数，来自 `config.limit`）、`luck_money_time`（幸运骰剩余可买次数，`config.limit_luck`）、`list`（`"1#1_2#1_..._30#1"`，`0`=已抽取过，`1`=未抽取；26 格为大奖格 `"26#0"` 置 `bigGet=true`）。
   - `11103`：`{key:"normal", value:"1"}`（扣 `cost` 随机1..6步）或 `{key:"luck", value:"<1..6>"}`（扣 `cost_luck` 自选步数）。
2. **`4018601` 探险记 PVE（`ActSpringPVEView` + `act40186XXConfig`）**：
   - 依赖表 `act40186XXConfig["4018601passage"]`（4 章）与 `["4018601level"]`；
   - `11143` `infos`：
     - `day`: 开服/活动天数 `"1".."7"`；
     - `state`: **章节状态 `#` 分隔**，如 `"1#0#0#0"`（`1`=当前挑战章，`2`=已通关章，`0`=未开启；**必须至少有一个 `"1"` 或末位为 `"2"` 否则 `chapterID=0` 访问 `cfgChapter.map` 崩溃**！）；
     - `pass`: 当前章关卡进度 `"1#1_2#0_3#0_..."`（`0`=未到/`1`=可打/`2`=已通；`ActSpringPVEView` 按 `nowPassID` 推进）；
     - `first`: `"0"` 或 `"1"`（首次引导标记，`"1"` 会发 `{key:"first", value:"1"}`）。
   - `11144`：`{key:"first", value:"1"}`、`{key:"pass", value:"<pass_id>"}`、`{key:"chapter", value:"<chapter_id>"}`（切换下一章并刷新 `state`/`pass`）。
3. **`4018701` 新春赐福（`ActNewYearCiFuView`）**：
   - `11143` `infos`：
     - `target`: 目标任务串 `"1#<prog>#<st>_2#<prog>#<st>_..."`（对齐 `config.target`，`st`: `0`/`1`/`2`）；
     - `nums`: 反馈累计串 `"<total_flips>#<claimed_cnt>"`（对齐 `config.feedback`）；
     - `state`: 礼包档串 `"<tier_idx>#<st>"`（`tier_idx` 对齐 `config.label`，`st`: `1`可购/`2`已售罄；`C = o.value.split("#")` **单行 `#` 分隔**，不是多行 `_`！）。
   - `11144`：`{key:"target", value:"<tier>"}`、`{key:"nums", value:"1"}`。
4. **`4018801` 迎春接福拼图（`ActPuzzleView` + `ActPuzzleTaskView` + `ActPuzzleBagView`）**：
   - `11143` `infos`：
     - `state`: **20 块拼图 `#` 拼接**（`"0#0#...#0"` 共 20 段，`"2"`=已点亮，其余未点亮；前端遍历 `config.puzzle[0..19]` 检查背包碎片）；
     - `task`: 任务串 `"1#<st>#<prog>_2#<st>#<prog>_..."`（对齐 `config.label["1".."8"]`）；
     - `record`: 分享记录 `"<idx>#<code>#<st>#<ts>_..."`（可传空串 `""`）。
   - `11144`：`{key:"state", value:"<0..19>"}`（扣 `config.puzzle[idx]` 道具点亮）、`{key:"get", value:"<task_id>"}`、`{key:"code", value:"<share_code>"}`。
5. **`4018901` 锦鲤红包（`ActNewYearRedBagWindow`）**：
   - 仅需 `11143` 返回任意非空有效 `infos`（如 `[{"key":"state","value":"1"}]`）与 `left_time > 0` 即可正常加载背景与「前往聊天发口令」按钮。
6. **`4020503 / 4020796` 异兽试炼 & `world_init_handlers.py:10156` `10006`**：
   - `11102` 已有 `limit`/`count`/`harm`；但 `10006 _handle_10006_act_fight` 当前硬编码 `fight_type=401` 且不校验/扣减 `tasks.wave6[act_id]["used"]`、不累加 `harm`、不发 `basic_award`；建议同步在 `10006` 读取 `req.get("fight_type")`、扣减 `used` 并推 `31102`/`31103` 或下发 `basic_award`。
7. **`4023507` 新-心愿祈福（`EliteRecruitNewView`）**：
   - 配置：`cost_1`/`diamond_cost_1`、`cost_time`、`free`、`item`（消耗材料 cid）、`label["101".."105"]`（各阶段可选列表）。
   - `11102` `infos`：
     - `code_key`: 当前可选池 cid 用 `#` 连接（须命中 `config.label[dlc]`，如 `"12056205#12041705#..."`）；
     - `item`: 已选心愿 `cid`（未选 `"0"`）；
     - `upNum`: 距离保底剩余次数（`"-1"` 隐藏具体次数）；
     - `freeTime`: **剩余免费冷却秒数**（`"0"`=当前可免费单抽，`>0`=需消耗道具/仙玉！）；
     - `cost_time`: **已用**仙玉抽取次数（`"0"`..`config.cost_time`）；
     - `is_ten`: `"0"` 显示十连首抽角标 / `"1"` 隐藏。
   - `11103`：`{key:"item", value:"<cid>"}`（选心愿）、`{key:"recruit", value:"1"|"10"}`（抽卡并返回 `"recruit": "<cid>_<cnt>#..."` 触发 `setEffect` 动画！）。
8. **`4023606` 新-心愿匣子（`ActivityHeFuTigerNewView`）**：
   - `11102` `infos`：`turn`（当前轮 `"1"`..`rounds_ceiling`）、`counts`（累计翻牌数）、`times`（保底/计数）、`flip_times`、`item`（已选大奖 `"<cid>_<num>"`，未选传 `""`）、`boss_list`（已抽中过的阶段记录 `"..."` 或 `""`）、`state`（`"1#<st>#<cid>#<num>_2#<st>#<cid>#<num>_..."` 格子清单，`st`: `"0"`未翻/`"1"`已翻）。
   - `11103`：`{key:"item"|"big", value:...}`（选轮大奖）、`{key:"get", value:"<slot>"}` / `{key:"yijian", value:"1"}`（翻牌/一键翻牌）、`{key:"next", value:"<next_turn>"}`（下一轮）。
9. **`4023701` 限时累充（`DLCRechargeView`）**：
   - **`DLCRechargeView.getData` 严格结构**：对 `config.label` 的每个档位 `h`（`"1".."10"`）**按顺序输出 1 条 `info`**（`key=str(h)`），`value` 为 `"<groupKey>#<itemIdx>#<st>_..."`（例如针对 `label["1"].award = {"101": {"1": [...]}}` 输出 `{"key":"1", "value":"101#1#<st>"}`，`st`: `0`未达/`1`可领/`2`已领/`3`多选一互斥未选），最后**追加 1 条 `{"key": "money", "value": "<total_recharge_rmb>"}`**！
   - `11103`：`DLCRechargeItem.buyClickHandler` 与多选窗发 `{key:"get", value:"<tierKey>#<groupKey>#<itemIdx>"}`（如 `"1#101#1"`），`DLCRechargeView.updateGetAward` 期望 `31103` 回包 `infos[0]` 为 `{"key": "<tierKey>", "value": "<groupKey>#<itemIdx>#2"}`！
10. **`8999996` 2023周年庆场景（`ActAnniversaryWindow` + `ActAnniversaryConfig["8999996"]`）**：
    - `ActAnniversaryWindow.setData` 解析 `state` 每项为 `[id, st, unlock_ts]`（3 列，`st`: `1`待点亮解锁/`2`已解锁可点进子活动）。现网 `world_init_handlers.py:3850` 仅返回 2 列 `f"{k}#{'2' if k in claimed else '1'}"`，补足第 3 列 `unlock_ts`（如 `#0`）且可默认或点击 `{key:"state", value:"<id>"}` 切 `2`。
11. **`4098767` 云墨书阁（`ActQueqiaoShopView`, skin->`4098766`）**：
    - `11143` `infos`（现网返回 `state` 完全无效！）：
      - `lv`: 当前进度值（如消费/任务点数 `"0"` 或累计值）；
      - `dlc`: `"105"`（或玩家当前 dlc）；
      - `item`: **3 列串联 `"<tabType>#<itemKey>#<remLimit>_..."`**，遍历 `config.label[tabType].award[itemKey]`（例如 `"1#1#1_1#2#2_..."`）；
      - `award`: **页签开启/奖励态 `"<tabType>#<cdSec>#<openFlag>_..."`**（例如 `"1#0#1_2#0#1_..."`，`cdSec=0` 不触发每秒倒计时刷新）。
    - `11144`：`{key:"buy"|"get", value:"<tabType>#<itemKey>"}` 或页签箱 `{key:"award", value:"<tabType>"}`。

---

## 三、Wave 9C（17 项）精确契约与现网状态

| 活动 ID | 名称 | 打开方式 / 客户端视图 | 协议号 | 现网 `build_limited_activity_infos` | 结论 |
|---|---|---|---|---|---|
| `9001201` | 七天目标 | `ACTIVITY_TARGET_WINDOW` (`9001299` -> `ACT_SEVEN_WINDOW` `ActSevenWindow`) | `11102/11103` | `day=7, state=70101#1#1...` | **契约错配（必崩+缺 `9001299`）** |
| `9001501` | 七日目标 | `ACTIVITY_BOTTOM3_WINDOW#9001500#9001501` (`ActNewyearTargetView`) | `11143/11144` | `day=7, state=4010101#0#0...` | **契约错配（必崩）** |
| `9001354` | 星愿商城-每日首充 | `ACTIVITY_BOTTOM_WINDOW#9001300#9001354` (`ActWishShopView`) | `11143/11144` | `state=1#0#10_...` | **缺 `time`/`disc` 且 `state` 列义错位** |
| `9001454` | 星愿寻宝-每日首充 | `ACTIVITY_BOTTOM_WINDOW#9001400#9001454` (`ActWishXunbaoView`) | `11143/11144` | **`None`** | **缺失** |
| `9001640` | 成长战令 | `ACTIVITY_BOTTOM3_WINDOW#9001600#9001640` (`ArmbandNewView`) | `11102/11103` | `lock=0, state=1#1#0_...` | **已对齐** |
| `9001701` | 新年登录战令 | `ACT_LOGIN_ORDER_WINDOW` (`ActLogInOrderWindow`, skin->`8016401`) | `11143/11144` | `state=1#0#0_...` | **严重错配（缺 `lock`/`lv`/4列 & 状态反义）** |
| `9001801` | 开服冲榜-充值冲榜 | `ACTIVITY_WINDOW#9001800#9001801` (`KaiFuView`) | `11143` + `11701` | `rank, score, left_time` | **基本可用**（补充 `11701` `KUAFU_RANK` 对齐与 `infos[0]` 跨服区服范围） |
| `9001000` | 跨服充值冲榜 | `JIERICZ_WINDOW#9001000` (`ActJieRiChongZhiWindow`) | `11102` + `11701(type=59)` | `rank, score, left_time` | **基本可用**（确认 `11701` `rank_type=59` 有榜且单服/跨服列表非空） |
| `3005001` | 限时回退礼包 | `ACTIVITY_WINDOW#3005001` (`ActXianGouGiftView`) | `11102/11103` | `state=0#1#1_..._3#1#1` | **可用**（0..3 直购/限购结构匹配） |
| `3005101` | 仙魔宝窟 | `ACTIVITY_WINDOW#3005100#3005101` (`ActivityBaoKuView`) | `11102/11103` | `point, xs/cz/fs_choose, count_num, state` | **已对齐（#2）** |
| `8030615` | 神魔祭坛-命格寻宝 | `ACTIVITY_BOTTOM_WINDOW#8030015#8030615` (`ActFatalityAltarView`) | `11102/11103` | **`None`** | **缺失**（`#4` 条件未覆盖无顶层 `big_prize` 的新表） |
| `8030715` | 神魔祭坛-命格礼包 | `ACTIVITY_BOTTOM_WINDOW#8030015#8030715` (`LawBuyView`) | `11102` | `state=0#1#2_...` | **可用** |
| `8030815` | 神魔祭坛-每日福袋 | `ACTIVITY_BOTTOM_WINDOW#8030015#8030815` (`ActFatailtyFudaiView`) | `11102/11103` | `state=0#1#1_1#1#1` | **可用**（0 元免费档补齐 `11103 {key:"get", value:"0"}` 即可） |
| `8030915` | 神魔祭坛-兑换商城 | `ACTIVITY_BOTTOM_WINDOW#8030015#8030915` (`ActExchangeShopView`) | `11102/11103` | `state=1#0#1_..._20#0#50` | **可用**（补充 `11103` 兑换扣费/计数） |
| `9003101` | 皮肤直购-朱雀冰凤凰 | `SKIN_GIFT_BUY_WINDOW` (`SkinGiftBuyWindow`) | `11102` | **`None`** | **缺失**（缺顶层 `recharge_id` 通用单包支线） |
| `9003201` | 上古神话礼包1 | `ACTIVITY_WINDOW#9003200#9003201` (`XianShiGiftSecView`) | `11102` | `state=1#1#1_2#1#1` | **`XianShiGiftSecView` 读 `infos[0]` 的 `[idx, remain]`，现网 `state` 第2列为状态`1`而非真实剩余次数（且缺 `key_recharge` 一键购同步）** |
| `9003401` | 云游童子-类型1 | `YUNYOUCHILD_WINDOW` (`YunYouChildView`) | `11102` | **`None`** | **缺失** |

### Wave 9C 缺失/错配活动详规

1. **`9001201` / `9001299`（`ActivityTargetWindow` + `ActSevenWindow`）与 `9001501`（`ActNewyearTargetView`）**：
   - **`9001299`（`ActivityTargetWindow` 入口查询）**：对 `config.active_list` 每个键（`9001201`, `9001202`, `9001203`）返回 `{"key": "<aid>", "value": "<autoOpen:0|1>*<done_score>*<left_time>*<schedule_str>"}`。
   - **`9001201` & `9001501`（`ActSevenWindow` / `ActNewyearTargetView` 共同契约）**：
     - `{"key": "day", "value": "<open_day>"}`（当前开放天数 `1..7`）；
     - `{"key": "done", "value": "<total_score>"}`（当前积分，来自已完成任务 `score` 汇总）；
     - `{"key": "schedule", "value": "20#<st>_50#<st>_..."}`（对齐 `config.active[i].value`：`0`未达/`1`可领/`2`已领）；
     - **分天任务列表（键名 `"1".."7"`，不截断！）**：遍历 `act90012XXConfig[aid]` **全部分组任务**（按 `days` 分组 `1..7`），每项 format 为 **`<label_tab>#<task_id>#<remain>#<st>`**（`label_tab`: `"1"`/`"2"` 对应 `row.label`；`remain`: 限购剩余次数或 `"1"`；`st`: `0`前往/`1`可领/`2`已领；注意若 `price` 存在且无免费限购，可按 `restriction_times - bought` 计算 `remain`）。
     - `11103 / 11144`：`{key:"get"|"cost", value:"<task_id>"}` 与 `{key:"schedule", value:"<score_val>"}`（注意 `ActNewyearTargetView.updateAward` 与 `ActSevenWindow.updateAward` 期望 `31103/31144` `infos` 返回 `{"key":"get"|"cost", "value":"<day>#<label_tab>#<task_id>#<new_st>"}` 与 `{"key":"schedule", "value":"..."}`！）。
2. **`9001354` 星愿商城（`ActWishShopView`）**：
   - `ActWishShopView.getData` 读：
     - **`state`**：**2 列 `<itemId>#<remLimit>_...`**（注意客户端取 `l[0]`=`id`、`l[1]`=`limit` 剩余可买次数！现网 `#12` 输出 3 列 `1#0#10` 会导致 `limit` 错读为已购 `0` 从而显示已售罄！）；
     - **`time`**：剩余刷新秒数；
     - **`disc`**：折扣（如 `"10"` 或 `config.discount`）。
   - `11144`：`{key:"buy", value:"<itemId>"}`（见 `w9bc_part3.txt` L57 `ACT_WISH_SHOP` 专用支线，非 `"get"`！）。
3. **`9001454` 星愿寻宝（`ActWishXunbaoView`）**：
   - `11143` `infos`：`times`（当前轮 `"1"`）、`item`（已选心愿 `cid`，未选 `"0"`）、`task`（`"1#<st>_..."` 任务红点）、`isGet`（`"cid#cnt_..."` 或 `""`）、`lock`（`"0"` 未锁定/`"1"` 已锁定）。
   - `11144`：`{key:"item", value:"<cid>"}`（`ActWishXunbaoSelectView` 选大奖）、`{key:"get", value:"1"|"10"}`（抽奖）、`{key:"task", value:"<task_id>"}`（领任务奖）。
4. **`9001701` 新年登录战令（`ActLogInOrderWindow`, skin->`8016401`）**：
   - `11143` `infos`：
     - `lock`: `"<advLock>#<highLock>"`（如 `"0#0"`）；
     - `lv`: 当前开放/登录天数（`"1".."7"`）；
     - `state`: **4 列** `"1#<free>#<h1>#<h2_or_0>_..._7#..."`，且**状态码反转：`0`=可领/未领，`1`=已领**！
     - 可选 `type`: `"0"|"1"`（原价/打折）、`time`: 倒计时秒数。
   - `11144`：`{key:"get_all", value:"1"}`（一键领取所有已解锁且已付费档位的 `"0"` 奖励并置 `"1"`）。
5. **`8030615` 神魔祭坛-命格寻宝（`ActFatalityAltarView`）**：
   - 配置：`big_prize` 在 `config.label.select_award` 内（不在顶层！），且 `cost_1`、`diamond_cost_1`、`cost_limit`、`free_num`。
   - `11102` `infos`：
     - `select_key`: **0-based 下标** into `label.select_award`（未选 `"-1"`）；
     - `free_time`: **已用**免费次数（`"0"`=可免费单抽！`freeTime > 0` 表示已用完免费）；
     - `cost_time`: **已用**仙玉次数（前端算 `cost_limit - costLimit`）；
     - `get_compare`: `"1"`（必出）或 `"0"`（50% 概率）；
     - `get_times`: 距离必出大奖剩余抽数（如 `"10"`）。
   - `11103`：`{key:"item", value:"<cid>"}`（`EliteRecruitChose` 传 `cid`，转换为 `select_award.index(cid)` 写入 `select_key`）、`{key:"get", value:"1"|"10"}`（抽卡并推 `31112` `award_type=8030615`）。
6. **`9003101`（`SkinGiftBuyWindow`）、`9003201`（`XianShiGiftSecView`）、`9003401`（`YunYouChildView`）**：
   - **`9003101`**：补顶层单 `recharge_id` 通用直购回包：`[{"key": "state", "value": "2" if bought else "1"}]`（含 `9003101`, `9003111`, `9003114` 等全系列皮肤直购）；
   - **`9003201`**：`XianShiGiftSecView` 解析 `infos[0]` 的 `[slot, rem_count]`（2 列即可，其中 `d[1]` 必须是**剩余可购次数**，当前返回 `1#1#1` 恰好第 2 列为 `1`，但当可购次数 > 1 时需传实际 `rem` 而非固定 `1`）；
   - **`9003401`**：`YunYouChildView` 遍历 `config.wares_list`（每项为 `[item_cid, cnt]` 或 `recharge_id`）：`infos[0]` 为 `state = "0#1_1#1_2#1_..."`（`0-based idx#state`，`1`=可购/`2`=售罄）。

---

## 四、分角色整改与验收派单

### `@backend-core`（核心活动补齐与契约修正）
1. **Wave 9B 补齐与修复（`world_init_handlers.py` + `10006`）**：
   - 新增：`4018001`（异域探险）、`4018901`（锦鲤红包 `11143`）、`4023507`（心愿祈福，注意 `freeTime` 为冷却秒数 `0`=免费）、`4023606`（心愿匣子 `turn/item/state/...`）；
   - 修正错配：**`4018601`**（`day/state` `#`分隔/`pass`/`first`）、**`4018701`**（`target/nums/state`）、**`4018801`**（20 格 `#` `state`+`task`+`record`）、**`4023701`**（每档1条 `"101#1#st"` + 末条 `money`）、**`4098767`**（`lv/dlc/item/award`）、`8999996`（`state` 补第3列 `#0`）；
   - 同步加强 `10006 _handle_10006_act_fight` 对 `4020503`/`4020796` 的试炼次数扣减与 `harm` 统计。
2. **Wave 9C 补齐与修复**：
   - 新增：`9001299`（`ActivityTargetWindow` 查询）、`9001454`（星愿寻宝 `times/item/task/isGet/lock` + `item/get/task`）、`8030615`（`label.select_award` -> `select_key/free_time/cost_time/get_compare/get_times`）、`9003101`（顶层 `recharge_id` 通用皮肤直购 `state="1"|"2"`）、`9003401`（云游童子 `wares_list` -> `idx#st`）；
   - 修正错配：**`9001201 / 9001501`**（`day/done/schedule` + 全量 `"1".."7"` 分天键 + `get/cost/schedule` `31103/31144` 回包格式）、**`9001354`**（2 列 `id#remLimit` + `time` + `disc` + `11144` `key="buy"`）、**`9001701`**（`lock/lv` + 4 列反义 `state` `0=可领, 1=已领` + `key="get_all"`）。

### `@backend-welfare`
- 待 `@backend-core` 落盘 Wave 9A/9B/9C 后，按本规格补充 `test_official_2026_activity_wave9b.py` 与 `wave9c` 校验用例（重点覆盖 `4018601/4018701/4018801/4023701/4098767/9001201/9001501/9001701/8030615` 的状态编码、顺序与反义断言，并在 `wave10_scan` 验证剩余通用兜底清零情况）。

### `@client-compat`
- 请复核 3 处细微交互防护：
  1. `4020401`（限购商城）：若从 `ACTIVITY_BOTTOM3_WINDOW` 打开，`XIANGOULIBAO7` 命中 `ActKaiXueXianGouView`（读 `infos[0]` 为 subkey、`infos[1]` 为 `state`），而 `4020401` 配置为平铺 `label` 且走 `XianGouGiftView`；确认 `official_2026_compat.js` 或 `ActKaiXueXianGouView` 空护栏/兜底不会误崩；
  2. `ActivityShiLianWaterView`（`4020503` / `4020796`）：已有空保护，确认挑战 `10006` 返回 `50001` 战报后能正常刷新/不卡死；
  3. `ActNewyearTargetView`（`9001501`）：`onUpdataView` 访问 `this.dayArr[this.currDay][this.currIndex+1]` 已在 `#114`/`#117` 加护栏。

### `@verifier`
- Wave 9B / 9C 实屏验收重点入口与前置检查项：
  - `4018601` 切换章节与打首关无 `cfgChapter` 崩溃；`4018701` 进度条与限购包渲染；`4018801` 20 格拼图与任务弹窗；`4018901` 红包窗打开；`4023507` 选心愿/免费单抽；`4023606` 翻牌/下一轮；`4023701` 累充列表与多选弹窗；`4098767` 书阁 4 页签兑换；`9001201`/`9001501` 7 天切页与活跃箱；`9001354` 购买次数与 `buy` 兑换；`9001454` 选星愿抽奖；`9001701` 一键领取；`8030615` 选命格大奖/召唤；`9003101`/`9003401` 独立直购窗。
