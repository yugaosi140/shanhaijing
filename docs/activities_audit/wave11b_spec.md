# Wave 11B 剩余 123 个可玩活动全量协议规格（P0 / P1 / P2 + 非 `11102` 边界）

> **边界说明**：`REMAINING_PLAYABLE = 155`（`build_paid_activity_infos == None and build_limited_activity_infos == None`）中，Wave 11A 新增 **32** 个无返回值 ID（`8015709` 因已被 `#12` 通用兜底返回非 `None` 而未计入 155，另 `4210202` 也已非 `None`），故剩余 Wave 11B 清单实有 **123** 个活动 ID（较 `wave11_spec.md` 估算的 122 多出的 1 条即 `8015709` 归口差异）。
>
> 以下协议字段全部直接提取自 `tools/gfsync/official_2026/client_main.min.js` 与 `config_loader.load_all_tables()`。

---

## 一、非 `11102` 主协议 / 已有专协议 / 纯入口类（18 条，免盲目写 `11102` 状态机）

经源码排查，以下活动在客户端或现有后端中另有专协议，或为纯配置/跳转窗口；仅当客户端在 `initData` 触发 `reqOpenActInfo` 时需保证非空 `infos` 兜底（防止 `"服务端返回数据异常"` 日志）：

| 活动 ID | 名称 / 视图 | 真实协议路径与处置建议 |
| --- | --- | --- |
| `9900101` | 签到（`SigninView`） | 已在 `world_init_handlers.py:2288,5646,5863` 闭环返回 `signin_list`（`#164` 确认），**勿重复改动**。 |
| `9900107` | 每日礼包（`DAY_BAG`） | 走 `11002~11004` 礼券/礼包协议（`#164` 确认），**无需 `11102`**。 |
| `9900201` | 官方福利（`GuanFangFuLiView`） | 纯渠道静态图展示，**无需 `11102`**。 |
| `9000001` | 玄武星（`ZHUANPAN`） | 已在 `world_init_handlers.py` 处理。 |
| `9022101` | 限时孵化-因陀罗UP（`ThemeRecruitView2`） | 走 `recruit_handlers.py`（`activity.reqRecruitGet` + `shopProxy.reqBuyShop`），**无需 `11102`**。 |
| `9900123`, `9900124` | 双倍福利 / 双倍奖励延续 | 后端周期倍数配置表（客户端 JS 无视图直接消费），**无需 `11102`**。 |
| `8029999` | 神魔战纪 | 仅配置 `open_main_days`，客户端 JS 无 `11102` 视图，**无需 `11102`**。 |
| `8999991` | 山海周边（`ACT_WECHAT5_1`） | 客户端点击直接 `SdkUtils.jumpWeChatMiniProgram(cfg.appid)`，不发 `11102`。 |
| `8999997` | 微信2专服迁移公告 | 纯文本配置 `dec_1`/`dec_2`。 |
| `9000014` | 版本预告（`VersionPreviewWindow`） | 纯静态版本页签展示，不发 `11102`/`11103`。 |
| `9000712` | 战力冲榜-2（`KaiFuView`） | 仅调用 `common.reqRankList`，不发 `11102`。 |
| `4108561` | 钓鱼冲刺-欢乐钓鱼（`ActFishFastView`） | 调用 `common.reqRankList` + 领档 `{key:"get", value:str(currCount)}`（参考档位 `standard_award`）。 |
| `9000086` | 冲榜礼包-新（`ActivityKFBuyWindow1`） | 同时发 `activity.reqOpenActInfo` 与 `charge.reqChargeGiftInfo`；`11102` 返回 `[{"key":"state","value":"1"}]` 防空，`gift` 由直购协议驱动。 |
| `3004501` | 领袖选举（`ShanHaiLeaderActWindow`） | 仅发 `reqOpenActInfo` 拉取选举状态，无 `11103`。 |
| `8091001` | 元神预热（`ActYuanShenPreheatWindow`） | 视频/动作展示与活动跳转，返回 `[{"key":"state","value":"1"}]` 防空即可。 |
| `8230003` | 回流弹窗（`ActHuiLiuXGTipsWindow`） | 发 `reqOpenActInfo`，弹窗引导跳转 `jump`，返回 `[{"key":"state","value":"1"}]` 即可。 |
| `8999995` | 游戏圈引导（`ActivityGameHubWindow`） | 发 `reqOpenActInfo`，展示 `award` 后触发 `guide`；返回 `[{"key":"state","value":"1"}]` 即可。 |

---

## 二、P0 高优先级主菜单与核心抽奖/兑奖集群（15 条）

### 2.1 `XianShiExchargeView` 限时兑换（3 条：`3000202`, `3000203`, `3000204`）
- **`11102 infos`**：`[{"key": "shop", "value": "_".join(f"{gid}#{bought}" ...)}]`，匹配配置 `shop_id`（`shopConfig`）及道具掉落 `drop`/`award`。
- **交互**：购买主要走商城协议，或经 Item 发 `11103` `{key: "get", value: gid}` / `f"{gid}#0"`。

### 2.2 `XuyuanTreeView` 周末福源-周末许愿（1 条：`3001501`）
- **`11102 infos`（按数组下标读取，严格顺序）**：
  - `infos[0]`: `{"key": "day", "value": str(weekday)}`（对应配置 `wishing_time` 周六日与 `prize_time` 周一，如 `"6"`/`"7"` 许愿，`"1"` 领奖）
  - `infos[1]`: `{"key": "state", "value": "_".join(f"{idx}#{st}#{xy_date}" ...)}`（遍历 `wishing_award`：`st`: `0` 未许愿、`1` 已许愿待领、`2` 已领；`xy_date`: 许愿日编号或 `"0"`）
- **`11103`**：`{key: "reserve", value: str(idx)}`（许愿置 `st=1, xy_date=day`）；`{key: "get", value: "0"}`（领奖日领取所有 `st==1` 道具并置 `2`）。

### 2.3 `XianlvRaffleView` 仙落凡尘（1 条：`3004101`）
- **`11102 infos`**：`level`（当前轮/层数）、`limit`（每日剩余抽奖次数，上限 `daily_limit`）、`free`（免费次数）、`open`（开放/保底状态）、以及奖池抽取结果 `award`。
- **交互**：先可走 `shopProxy.reqBuyShop(cfg.goods_id, count)` 购券，再发 `11103` `{key: "get", value: "1"|"10"}` 扣减 `cost_1`/`cost_10` 从 `pool` 抽取。

### 2.4 `ShenQiJiangFuView` 神器降福（1 条：`3100001`）
- **`11102 infos`**：返回 `[{"key": "state", "value": "1"}]` 兜底（界面以 `explain`/`prob_explain_1`/`prob_explain_2` 展示说明及 `jump` 跳转，子项触发 `{key: "get", value: str(id)}`）。

### 2.5 `TotalConsumeTurntableView` 累消转盘（2 条：`4013911`, `4013912`）
- **`11102 infos`**：
  - `curRaffleVal`：累计消费仙玉值
  - `barList`：`_` 拼接进度条宝箱状态（`schedule` / `extra_award`）
  - `awardsList`：已抽/轮盘列表（`StringUtils.strToArray`）
  - `award`（`11103` 响应携带）：本次抽奖命中结果
- **`11103`**：`{key: "roll", value: "1"}` —— 扣 `Item` 道具 1 个或消费额度转盘，返回刷新 `awardsList`/`award`/`barList`。

### 2.6 `XianYuDiscountGiftView` 仙玉折扣礼包（1 条：`4014011`）
- **`11102 infos`**：
  - `itemList`：`_` 拼接商品项（映射 `award`/`award_num`/`discount_coefficient`/`award_cost`）
  - `freeCount`：今日剩余免费刷新次数（`free_time`）
  - `cost_time`：今日剩余付费刷新次数
- **`11103`**：`{key: "refresh", value: "1"}`（优先扣 `freeCount`，不足再扣 `diamond_cost` 刷新折扣商品）；`{key: "get", value: "0"}`（子项购买当前折扣礼包）。

### 2.7 `ActivityFazhenView` 天降星阵（1 条：`4016901`）
- **`11102 infos`**：`free`（免费标记）、`free_time`（免费冷却/次数）、`get`（进度/次数状态）、`award`（`11103` 命中结果）。
- **`11103`**：`{key: "get", value: "1"|"10"}`（免费/扣 `cost`/`diamond_cost`，按 `prob`/`guaranteed` 抽奖），辅助项兼容 `task`/`money`。

### 2.8 `ActGreekGetView` 古神遗迹 4 期（4 条：`4110101`, `4110102`, `4110103`, `4110104`）
- **`11102 infos`**：`diamond_cost_times`（已用仙玉抽次，上限 `cost_limit`）、`free_num`（免费次数）、`big_prize`（自选大奖 ID）、`num`（保底/进度）、`dlc`（当前 `dlc` 档位）、`getList`（`idx#cnt_...`，驱动开奖与统计展示）。
- **`11103`**：`{key: "get", value: "1"|"10"}`（扣 `free_num` 或 `cost_1`/`cost_10` / `diamond_cost_1`/`diamond_cost_10`，更新 `getList` 与 `num`）。

### 2.9 `EliteRecruitView` 心愿祈福-通用（1 条：`5000101`）
- **`11102 infos`**：`item`（自选心愿异兽/道具）、`day`、`awardPro`（累积祈福进度）、`awardStep`（阶梯领奖状态）、`upNum`（保底计数 `mustbe_number`）、`freeTime`（免费剩余次数 `cost_time`）、`cost_time`、`is_ten`、`code_key`、`recruit`（抽取结果）。
- **`11103`**：`{key: "recruit", value: "1"|"10"}` 抽奖，及选择心愿道具/领取阶梯进度奖励。

### 2.10 `ActFormationWishGetView` 天工开物（1 条：`5101101`）
- **`11102 infos`**：`check`（跳过动画标记 `0|1`）、`select`（自选锁定配置 `tier#idx#locked_...`）、`award`（轮盘格子 `cid#num#state_...`）。
- **`11103`**：`{key: "lock", value: str(idx)}`、`{key: "check", value: "0"|"1"}`、`{key: "get", value: str(idx)}`、`{key: "get_big", value: "1"}`、`{key: "reset", value: "1"}`。

---

## 三、P1 专题玩法 / 小游戏 / 专项首充与基金集群（21 条）

### 3.1 专题玩法与小游戏（9 条，不含已归 §1 的 `8091001`）
1. **`7120001` 盛会之约（`ActShengHuiInviteWindow`）**：
   - `11102 infos`：`state`（邀请主按钮状态 `0|1|2`）、`player_num`（已邀请人数）、`gift_state`（`gid#st_...` 累邀宝箱）。
   - `11103`：`{key: "invited", value: "1"}`、`{key: "get", value: str(gid)}`、`{key: "schedule", value: ...}`、`{key: "one_key", value: "1"}`。
2. **`7140201` 疯狂一千抽（`ActCrazyThousandWindow`）**：
   - `11102 infos`：`get_award`、`cost_num`（剩余抽数/积分）、`award`、`round`（当前轮次）、`change_num`（已替换次数 `replace_num`）。
   - `11103`：`{key: "ten", value: "1"}`（十连抽）、`{key: "reset", value: "1"}`（切换轮次/领奖）。
3. **`7140801` 哪吒贺礼（`ActNeZhaWindow`）**：
   - `11102 infos`：`count`（奖池人数/数值）、`is_buy`（`0` 可购 / `1` 已购，前端 `this.isBuy=!Number(val)`）、`state`（`_`-joined 竞猜/奖励状态列表）、`base_state`（基础免费礼状态）、`stage`（当前活动阶段）、`guess_left_time`（竞猜倒计时）。
   - `11103`：`{key: "get_base", value: "1"}`、`{key: "guess", value: str(choice)}`、`{key: "get", value: "1"}`、`{key: "schedule", value: str(id)}`；购买走 `SdkUtils.pay(cfg.recharge)`。
4. **`8014001` 新春助力（`ActNewYearBoost`）**：
   - `11102 infos`：含助力码、已助力人数及宝箱状态（`promo`/`bepromo`/`allpromo`），`sendProto` 依据 `infos[0].value`（`"1"` 助力成功 / `"2"` 领取成功）。
   - `11103`：`{key: "code", value: invite_code}`、`{key: "get", value: ""}`、`{key: "playid", value: ...}`、`{key: "get_award", value: str(box_id)}`。
5. **`8016501` 阵营积分对抗（`ActCampVsWindow`）**：
   - `11102 infos`：`stage`（阶段）、`signin`（签到状态）、`camp`（已选阵营）、`gift`（礼包）、`task`（`task_list` 进度）。
   - `11103`：`{key: "camp", value: str(camp_id)}`、`{key: "get", value: str(n)}`；排行走 `common.reqRankList`。
6. **`8017001` 长卷万里（`ActivityWanliWindow`）**：
   - `11102 infos`：`state`（7 格 `key_cof#st_...`）。
   - `11103`：`{key: "get", value: str(key_cof)}`。
7. **`8020101` 寻兽匣翻牌（`ActCardGameWindow`）**：
   - `11102 infos`：`show`（牌面状态 `bout` / `state` / `count_integral`）、`gift`、`rank`、`award`、`buy`（剩余仙玉次数）、`free`（免费次数）。
   - `11103`：`{key: "open", value: f"{op}#{state}#{idx}#{bout}"}`（`op=0/1/2/3/4` 翻牌/照妖镜/结算/重开）、`{key: "buycost", value: "1"}`。
8. **`9008001` 涅槃归来回流返利（`ActivityRebateXianyuView`）**：
   - `11102 infos`：`infos[0].value` 为配置区间键值、`infos[1].value` 为 `_`-joined `lv#stage` 阶梯状态；`11103` `{key: type, value: lv}`。
9. **`9900001` 敦煌寻宝（`ActDHTreasureWindow`）**：
   - `11102 infos`：`big`（自选大奖 ID）、`big_limit`、`lucky`（幸运值 `luck_max`）、`gift`（首充/特惠礼）、`award`（内外圈奖池列表）。
   - `11103`：`{key: "get", value: "0"|"1"|"10"|"big"}`（注：含内圈 `costnei_1` 与外圈 `cost_1`/`cost_10`）。

### 3.2 专项首充 / 1 元月卡 / 新超值基金（12 条）
1. **`4280001`, `9000011`, `9000034` 至尊首充家族（`ZhiZunRechargeWindow` / `ZhiZunRechargeDevWindow`）**：
   - `11102 infos`：`infos[0..2]` 依次对应配置的 3 个金额档位 key（如 `"6"`, `"30"`, `"98"`），值为 `_`-joined `id#st` 任务/奖励状态；`infos[3]` 为 `{"key": "all_count", "value": str(total_rmb)}`。
   - `11103`：`{key: "get", value: tier_key}`；直购走 `SdkUtils.pay(cfg.money_id)`。
2. **`9000015` 每日首充-飞升后（`DailyRechargeWindow`）**：
   - `11102 infos`：`again`（`_`-joined `cur_rmb#state` 对应各页签）、`gift`（`"0"|"1"|"2"` 免费每日礼）。
   - `11103`：`{key: "get", value: str(tab_idx_1based)}`、`{key: "gift", value: "1"}`。
3. **`9000018` 1 元月卡（`OneMonthCardWindow`）**：
   - `11102 infos`：`[{"key": "state", "value": f"{is_buy}_{today_claimed}"}]`（`"0_0"` 显示购买按钮，`"1_0"` 显示领取，`"1_1"` 今日已领取）。
   - `11103`：`{key: "get", value: "1"}`（激活后每日领取 `day_award`），购买走 `SdkUtils.pay(cfg.recharge_id)`。
4. **`9000031` 超值首充（`ElkGirlWindow`）**：
   - `11102 infos`：`[{"key": "state", "value": "1" if can_buy else "2"}]`；购买走 `SdkUtils.pay(cfg.recharge_id)`，可领通过 `{key: "recruit", value: ...}`。
5. **`9000032` 超值首充-新（`RechargeWindow`）**：
   - `11102 infos`：`buy`（`"0"|"1"`）、`state`（分日状态），`11103` `{key: "get", value: str(currDay)}`。
6. **`9000035` 超值首充-九州版（`NewRechargeWindow`）**：
   - 与 Wave 11A `NewRechargeCZWindow`（`9000055`/`9010055`）**同一 `state` 协议**（`idx#bought[#1#st1#2#st2#3#st3]_...` + `11103` `{key: "get", value: f"{pack_key}_{day}"}`），可直接在 Wave 11A 同步纳入复用。
7. **`9020055`, `9030055` 新超值首充双榜版（`NewRechargeCZ2Window`）**：
   - `11102 infos`：
     - `state`：已激活初始包 key（`"0"` 未购，否则如 `"1"`）
     - `day`：`_`-joined `day#state`（当前阶段各日领取状态）
     - `gift`：`f"{pack_key}_{can_buy_flag}"`（控制 `packs` 进阶直购包是否显示及红点）
     - `buy_day`：已购买后累计天数（默认定位天页签）
   - `11103`：`NewRechargeCZ2Item` 发 `{key: "get", value: f"{state}#{day_k}"}`；购买 `initial`/`packs` 走 `SdkUtils.pay(money_id)`。
8. **`9000203`, `9000204` 新超值基金 198 / 飞升基金 328（`ChaoZhiFundSecView`）**：
   - `11102 infos`：`state`（`0` 未购、`1` 可领、`2` 今日已领）、`day`（当前累计天数 `0..N`）、（可选 `buy`/`award`/`date`）；依赖至尊月卡前置或飞升阶段。
   - `11103`：`{key: "get", value: "1"}`；直购走 `SdkUtils.pay(cfg.recharge_id)`。

---

## 四、P2 其余可复用大集群与独立玩法（69 条）

> 连同 §1（18 条）、§2（15 条）、§3（21 条），`18 + 15 + 21 + 69 = 123` 条**全数对齐无遗漏**。

### 4.1 庆典三合一系列 & 预约（7 条）
- **`7130201`, `7130202` 百连盛典（`ActBaiLianView`）**：`infos`: `get_award`, `cost_num`, `get_num`, `award`；`11103`: `ten:"1"`, `type:"1_"+idx`, `get:idx`。
- **`7130301`, `7130302`, `7130401`, `7130402` 庆典之环 / 浣熊赠礼 / 锦绣年华（`ActJingXiuView`）**：`infos`: `item`（自选箱位 `box#idx`）, `gift_state`；`11103`: `item: f"{box}#{index}"`, `get:"1"`。
- **`7160101` 小浣熊活动预约（`ActXHXOrderView`）**：`infos`: `state`, `player_num`, `gift_state`（同 `7120001` `ActShengHuiInviteWindow`）；`11103`: `get`, `invited:"1"`, `state:"2"`。

### 4.2 神话 / 虚空 / 神石 / 赛季（9 条）
- **`3300101`, `3300102`, `8012301` 光暗/双生神话（`ActShangGuView`）**：`infos[0].value > 0` 控制右侧“进入神话”置灰状态，辅以 `partner.reqAllHave`、`shopProxy.reqShangGuActSend` 及 `11103` `schedule` / `one_key:"1"`。
- **`3300411` 虚空秘藏（`ActXuKongView` / `ActXuKongGuibaoView`）**：`infos`: `choose_num`, `state1` (`prog#idx#st`), `state2` (`prog#idx#st`), `count`；`11103`: `award`, `get:"1"`, `get_award`。
- **`5200101` 神石天鉴（`ActStoneWishView`）**：`infos`: `state`, `award`, `crit`（`"-1"` 触发刷新，否则播暴击动效）；`11103`: `{key:"state", value: f"{tier}#{idx}#{tag}"}`。
- **`4220201` 神域之光（`ActSaijiXunbaoView`）**：`infos` 非空状态；`11103`: `{key:"get", value: str(chose_type)}` + `shopProxy.reqBuyShop`。
- **`4220301` 赛季礼包（`GreekActCommonView`）**：`infos`: `day`（当前赛季第几天，解锁 `limit_package_1/8/15/22`）, `state`（`_`-joined 礼包状态）；`11103`: `{key:"get", value: str(pkg_id)}`。
- **`4300101` 万神宝库（`GreekActMiBaoView`）**：`infos`: `score`, `current_grade`, `is_award`；`11103`: `{key:"get", value: f"{boxIndex}_{t}"}`, `{key:"award", value:"1"}`。
- **`4310601` 冥界目标（`MuBiaoTaskView`）**：`infos`: `bonus`, `exp`（同 `ChengZhangTaskWindow` 模式）；`11103`: `getall:"1"`, `otherget`, `get`。

### 4.3 机甲 / 元神投票（4 条）
- **`4090767`, `4090867` 机甲寻宝 & 机甲之星（`ActJijiaTreasureView`, `JiJiaAchievementView`, `ActYuanshenOrderView`）**：
  - `4090767`: `infos`: `diamond_cost_times`, `free_num`, `big_prize`, `dlc`, `fight` + `state`（成就）; `11103`: `recruit`, `buy`。
  - `4090867`: `infos`: `all_max` + 各伙伴 `cid` 分表状态; `11103`: `recruit:"1"`, `gift`, `get`。
- **`6020101`, `6020201` 元神投票 & 领奖（`YuanShenVoteView`, `YuanShenVoteGetView`）**：
  - `6020101`: `11102 infos` 转键值对、`11103` `{key:"skin_id", value: f"{idx}#1"}`。
  - `6020201`: `infos`: `state`, `help`, `choose`；`11103`: `{key:"get", value: str(idx)}`。

### 4.4 庆典排行交互家族：`40977XX` / `40981XX` / `40982XX` / 老虎机（11 条）
- **`4097762`, `4097764`, `4097765` 贺岁/愚乐/童心（`ActBlessView`）**：`infos`: `stage`, `id`, `help`, `imgAdd`, `btnGet` + `common.reqRankList(RANK_TYPE.ACT_BLESS)`；`11103`: `{key:"set", value: ...}`。
- **`4098101`, `4098167`, `4098168`, `4098169` 植树节/雪飘/冬至/栽苗（`ActYuLanHuanShuView` / `NewView`）**：`infos`: `num`, `stage`；`11103`: `get_num`, `state:"1"`, `free:"1"` + `common.reqRankList`。
- **`4098266` 轩辕神木（`ActXuanYuanShenMuView`）**：`infos`: `num`, `star_time`；`11103`: `get_num`。
- **`4098467`, `4108468`, `4108499` 七夕/山海宝匣/情定三生（`ActLaoHuJiView` / `ActivityHeFuTigerNewView`）**：
  - 老虎机（`ActLaoHuJiView`）：`infos`: `day`, `get_num`, `type`, `awards`；`11103`: `{key:"get", value: str(count)}` + `reqRankList(TIGER_SELF_RANK)`。
  - 翻牌合服版（`ActivityHeFuTigerNewView`）：`infos`: `state`, `counts`, `turn`, `times`, `flip_times`, `item`, `boss_list`；`11103`: `flop`, `next`, `yijian:"1"`。

### 4.5 周年庆寻宝/探索家族：`80143XX` / `80148XX` / `80149XX` / `80152XX`（11 条）
- **`8014302`, `8014303`, `8014304` 天格寻宝 3 期（`ActTianGeGetView`）**：`infos`: `state`, `buy`；`11103`: `award`, `get`, `play:"1"`。
- **`8014809`, `8014810` 幻境探宝 2 期（`ActHuanJingTBView`）**：`infos`: `get_num`, `energy`, `integral`, `buy_num`, `sj_award`, `sj_id`, `hd_award`；`11103`: `buy:"1"`, `get:"1"`, `integral:"1"`。
- **`8014805`, `8014885`, `8014894` 游卷寻峰 / 云游四海 3 期（`ActYoujuanView` / `QingsiView`）**：`infos`: `level`, `money_time`（`8014885`/`8014894` 无）；`11103`: `{key:"get", value: str(currTag)}`。
- **`8014905` 秘林探宝（`ActMilinView`）**：`infos`: `item`, `gift`, `limit`, `gift_data`, `stage_data`；`11103`: `get:"-1"|"-2"|id`, `gift_buy`。
- **`8015206`, `8015207` 异界晶石 2 期（`ActOtherworldView`）**：`infos`: `award`（`_`-joined `id#st`）, `exp`, `lv`；`11103`: `set`, `state`, `pop`, `order`。

### 4.6 Boss 挑战 & 跨服竞争（7 条：`4070064`, `4090564`, `4100067`, `4100068`, `4110068`, `4200301`, `4200302`）
- **`4070064` 主创乱斗（`ZhuchuangWindow`）**：主框架活动，下挂乱斗子协议；`4090564` 主创礼遇（`ActZhuchuangView` / `ActivityShiLianWaterView`）：`infos`: `pro`, `num`, `limit` + `main.reqActFight` + `11103` `first`/`chapter`/`get`。
- **`4100067`, `4100068`, `4110068` 灾厄/浣熊历险记（`ActCalamityWindow` / `BossWindow`）**：`infos`: `boss`, `family_boss`, `count`（注意 `4100068` 会联动请求 `link_activity` `4110068`）。
- **`4200301`, `4200302` 神启/庆典挑战（`ActShenQiBossWindow`）**：`infos`: `boss`, `open_time`, `count`, `award`, `stage`；`11103`: `fight`, `get_award`, `buy:"1"` + `reqRankList`。

### 4.7 回流 / 周年庆入口与互动 / 其他礼券直购（20 条）
- **`7500101` 逐鹿之战（`ActivityBottom3Window` -> `ZhuluWindow`）**：`reqOpenActInfo` 返回占位 `infos` 后由 `Zhulu` 独立系统协议接管。
- **`8013801` 新春定金（`ActNewYearDepositView`）**：`infos[0]` = `actStage`（`1` 定金期、`4` 尾款期），`infos[1]` = 自选 `awardInfo`；`11103`: `select`, `target`, `nums:"1"` + `SdkUtils.pay`。
- **`8014662` 登录弹窗、`8014699` 贺岁冲榜（`ActOrderTipsView` / `TO`）**：`infos`: `order`（`0|1|2`）、`pop`（`0|1`）、`state`；`11103`: `order:"2"`, `pop:"0"|"1"`, `state:"1"|"2"`。
- **`8230101` 仙玉返还（`ActHuiLiuSigianView`）**：`infos`: `signin_list`, `day`, `use_cont`（`active`/`cost`）；`11103`: `signin: str(day)`, `buy:"1"`, `get:"1"`。
- **`8240101` 全民聚宝（`ActBowlView`）**：`infos`: `state`, `progress`, `first`；`11103`: `get_first:"1"`。
- **`8240401`, `8240402` 7 日签到（`ActQiChengSigianView`）**：`infos`: `day`, `state`（`day#st_...`）, `res_cont`；`11103`: `get: str(day)`。
- **`8240701` 时空之门（`ActSpaceTimeDoorWindow`）**：`infos`: `state`（`steleId#unlocked_...`）, `big`（`0|1`）。
- **`8240099`, `8260099`, `8899996` 周年庆/万界合集入口**：返回 `AnniversaryWindow` 通用 `state`（`sub_id#st#time_...`）或占位 `state`。
- **`8990001` 直播宣传（`LiveWindow`）**：`infos`: `state`（`0|1`）, `day`；`11103`: `{key:"get", value:"1"}`。
- **`8999993` 观影阁（`ActGameHubWindow`）**：`infos`: `state`（`taskId#st_...`）；`11103`: `{key:"get", value: str(tid)}`。
- **`9000036`, `9000037` 添加桌面（`ShortcutMeituanWindow`）**：`infos`: `[{"key":"state","value":"0"|"1"}]`（`"0"` 可领）；`11103`: `{key:"get", value:"1"}`。
- **`9001254` 星愿福袋（`ActWishFuDaiView`）**：`infos`: `state`（`k#dlc#num1#num2_...`）, `time`, `num`（`cur#stage`）；`11103`: `{key:"get", value:"0"}`, `{key:"buy", value: str(k)}`。
- **`9012199` 结缘召唤（`ActLuckSommonWindow`）**：`infos`: `select`, `time`, `redeem`；`11103`: `get:"5"`, `get_all:"1"`, `redeem:"1"`。
- **`9014001` 幸运礼包（`ActChargeGiftWindow`）**：`infos`: `state`, `ordinary_dlc`, `senior_dlc`；购买走 `SdkUtils.pay`（`ordinary[dlc].prascid1` / `senior[dlc].parscid2`）。

---

## 五、Wave 11B 后续分批落地建议

1. **优先随 Wave 11A 顺带复用（零成本高收益）**：`9000035` 并入 `NewRechargeCZWindow`；`7160101` 与 `7120001` 共用 `state`/`player_num`/`gift_state`；`4280001`/`9000011`/`9000034` 三合一 `ZhiZunRechargeWindow`。
2. **Wave 11B 第一批代码实现（P0 15 条 + P1 直购/小游戏 12 条）**：建议在 Wave 11A 全部通过 `@backend-welfare` 单测与 `@verifier` 实屏抽检后再行启动，继续严格保持 `@backend-core` 独占 `world_init_handlers.py`/`player_state.py`、`@backend-welfare` 独占 `mail_welfare_handlers.py` 与测试。
