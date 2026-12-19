# 2026 官方活动协议与代码缺陷深度审计规范（Wave 1 + Wave 2）

> **依据来源（100% 实证，无推测）**：
> - `tools/gfsync/official_2026/config.data`（经 `mockserver/config_loader.py` 读取）
> - `tools/gfsync/official_2026/client_main.min.js`（2026 官方前端逻辑）
> - `tools/gfsync/official_2026/resmap.json`
> - 现网服务代码：`mockserver/handlers/world_init_handlers.py`、`mockserver/handlers/mail_welfare_handlers.py`、`mockserver/player_state.py`、`mockserver/official_2026_compat.js`、`mockserver/test_official_2026_activity.py`

---

## 一、2026 全局契约与解析基础

### 1.1 `server_default` / `channel_service` 变体解析规则
- 本地运行时 `GlobalVar.versionCode` 为 `27.0.0.265060_11161552`（`mock_center.py:6758`、`manifest.json:9`），该版本号不在 `activityserverConfig` 的映射键中，因此客户端 `getChannelInfo()` / `getVersionServer()` 统一回落到 `act[act.server_default]`（即 `server_tag_default`）。
- 服务端**所有**读取 `activityConfig` 的位置必须统一通过 `config_loader.get_activity_variant(act_row)` 获取当前变体，严禁直接读顶层 `ac.get(id)` 的 `label` / `price` / `sign_day` / `gift` / `recharge_grade`。

### 1.2 `StringUtils.strToArray` 与 `infos` 编解码契约
- `client_main.min.js` 实现：
  ```js
  strToArray = function(t) {
    if ("" == t || null == t) return [];
    for (var e = [], i = t.split("_"), a = 0; a < i.length; a++) {
      e.push(i[a].split("#"));
    }
    return e;
  };
  ```
- **分隔符铁律**：行/条目之间用 `_` 分隔，列/字段之间用 `#` 分隔；`strToArray` 始终返回 `string[][]`（二维数组）。
- **特殊发现 — `SevenGoalWindow.updateAward`（`9000301`）**：
  - `client_main.min.js` 中 `case "get"` 与 `case "cost"` 均为：
    `o = StringUtils.strToArray(o)[0]; ... c.id == o[0] && (c.state = o[1], ...)`
  - 也就是说客户端期望 `infos` 中 `value` 为 **`"<tid>#2"`**（`o[0]=tid, o[1]="2"`），而当前 `world_init_handlers.py:3481` 返回 `"get#{val}#2"` 会使 `o = ["get", val, "2"]`，导致 `c.id == "get"` 恒为 `false`（界面不原地刷新状态，且 `test_official_2026_activity.py:54-55` 错误断言了 `"get#{val}#2"`）。请 `@backend-core` 与 `@backend-welfare` 对齐修复。

### 1.3 客户端协议路由基础
- `ActivityProxy.reqOpenActInfo(actId, mainId, params)` -> `11102`（无 `activityLinkSkinConfig` 时），回包 `31102 {id, left_time, infos, parms, award}` -> 派发 `EventConst.RES_SINGLE_ACTIVITY_INFO`。
- `ActivityProxy.reqGetActAward(actId, infosItemOrList, mainId)` -> `11103 {id, main_id, infos}`，回包 `31103 {id, success, infos}` -> 派发 `EventConst.RES_GET_ACTIVITY_AWARD`。
- 直购充值 `SdkUtils.pay(recharge_id)` -> `11002 {id: recharge_id}` -> 回包 `31002` 并 `PUSH 31001/31003` + 各活动 `PUSH 31102`。

---

## 二、Wave 1：福利大厅 6 大常驻活动 (`main_id = 990000`)

### 2.1 `9900101` 签到（`FuLiWindow -> SigninView`）
- **2026 配置**：无 `server_default`；顶层 `sign_day["1".."31"]`，每项 `{award: [cid, qty], award_recharge: [cid, qty]}`。
- **11102 -> 31102**：`infos = [{key: "signin_list", value: "1#<st>#<isBuy>_2#<st>#<isBuy>_..."}]`
  - `st`：`0`=未达天数，`1`=可签到，`2`=已签。
  - `isBuy`：当 `st == 2` 时，若 `isBuy == 0` 点击会提示“当天充值任意金额可额外获得一次奖励”；若 `isBuy != 0`（如当日已有充值且未领双倍），点击再发 `11103` 领取 `award_recharge`（领完后应恢复/标记不再重复可领，防止无限刷）。
- **11103**：客户端发 `{key: "signin", value: "<day>"}`；`SigninView.updateAward` 直接覆盖 `this.data.data = t; this.updateInfo()`，故 `31103` 必须返回完整 `{key: "signin_list", value: ...}`。
- **现网缺陷**：
  1. `world_init_handlers.py:2206` 未走 `get_activity_variant`；`L2216` 将 `isBuy` 死编码为 `0`，永远无法触发当日充值再领 `award_recharge`。
  2. `world_init_handlers.py:3491` 只要 `val in sign_claimed` 就直接 `suc = 0`，未支持 `award_recharge` 二次领取与 `sign_recharge_claimed` 防重领。
  3. `player_state.py:444 / 2636`：`seven_day.sign_days` 初始为 `1`，自然日跨天滚动（`ensure_welfare_period_resets`）**从未递增 `sign_days`**（也未递增 `seven_day.day`）。

### 2.2 `9900102` 成长基金（`FuLiWindow -> GrowthFundView` + `GrowthFundItem`）
- **2026 配置**：顶层 `recharge_id: 301`（98 元）、`picture: "hf_99001021"`、`next_act: 9900108`、`level_award: {"10": [[cid, qty], ...], ..., "150": ...}`、`group_buy`（全民福利 `11108/11109`）。
- **11102 -> 31102**：`infos = [{key: "states", value: "10#<isBuy>#<st>_20#<isBuy>#<st>_..."}]`
  - `isBuy`：`0`=未买，`1`=已买（取首行 `h[0][1]`）。
  - `st`：`0`=等级未达，`1`=等级已达可领（未买时点击提示“购买基金后才能领取哟”），`2`=已领。
- **11103**：`GrowthFundItem` 发 `{key: "get", value: "<lv>"}`（或 `get_title`）。`updateAward` 调用 `this.updateInfo()`，要求 `31103` 返回完整 `states`。当全部档位 `st == 2` 且有 `next_act` 时，客户端自动关闭并打开 `FULI_WINDOW#990000#9900108`。
- **11002**：购买 `recharge_id=301` 后置 `growth_fund_bought["9900102"] = 1` 并推 `31102`。
- **现网缺陷**：
  1. `world_init_handlers.py:2249-2255`（`11101` `open_list`）未包含 `9900108`（或未在 `9900102` 全部领完后动态切出 `9900108`），会导致 `next_act` 跳转找不到入口图标/数据。
  2. `mail_welfare_handlers.py:870` 遍历 `ac.items()` 未走 `get_activity_variant`；`world_init_handlers.py:3622` 应校验 `next_act` 衔接与限购 `buy_time=1`。

### 2.3 `9900103` 荣耀订阅 & `9900104` 至尊订阅（`FuLiWindow -> MonthCardView`）
- **2026 配置**：
  - `9900103`：`recharge_type: 1`（累充激活）、`recharge_id: 102`（不在 `rechargeConfig` 中）、`recharge: 30`、`time: 2592000`（30天）、`return_gold: [200000003, 3600]`、`everyday_gold: [200000003, 120]`。
  - `9900104`：`recharge_type: 1`、`recharge_id: 199`（不在 `rechargeConfig` 中）、**`recharge: 98`**、`time: 2592000`、`return_gold: [200000003, 6000]`、`everyday_gold: [200000003, 200]`、`activate_picture: "bjt_yk_8"`、`activate_item_show: [203000002]`、`activate: {"1": [[203000002, 10]]}`。
- **11102 -> 31102**：
  - `{key: "recharge", value: "<total_rmb>"}`
  - `{key: "get_day", value: "<claimed_days>#<btn_st>#<act_item_st>"}`：
    - `btn_st`：`0`=未激活，`1`=已激活今日可领，`2`=今日已领。
    - `act_item_st`（第3列，针对 `9900104` 的 `activate_item_show`）：**`"0"` 会使前端显示灰态并打上“所有激活奖励已全部领取”遮罩**；非 `"0"`（如 `"1"`）才高亮显示“当天可领取高级异兽蛋X10”！
  - `{key: "day", value: "YYYY-MM-DD#YYYY-MM-DD"}`：30天起止日期。
- **11103**：客户端发 `{key: "get", value: "1"}`；`MonthCardView.updateAward` 在 `t.success` 时派发 `UPDATE_BUY_BLACK` 触发 `11102` 刷新（仍建议 `31103` 返回完整 `infos`）。
- **50002 `role_kv` 联动**：客户端通过 `RoleCache.monthCard` / `superMonthCard`（及 `newMonth` / `newSuperMonth`）判断显示状态，对应 `player_state.py:3035-3036`。
- **现网缺陷**：
  1. `world_init_handlers.py:2494-2495, 3652`、`mail_welfare_handlers.py:580, 926` 将 `9900104` 累充门槛硬编码为 `68`，**与 2026 `recharge: 98` 不符**；且两处均直接读 `ac.get(key_str)` 未走 `get_activity_variant`。
  2. `world_init_handlers.py:2514` 死写 `get_day` 第3位为 `0`，且从未发放 `9900104.activate["1"]` (`[[203000002, 10]]`)。
  3. `world_init_handlers.py:2508` 超过 30 天（`time: 2592000`）仅重置了展示 `start_ts`，未真正让过期月卡失效（`active=False`、`claimed_days=0` 或允许续期）。

### 2.4 `9900105` 每周福利 & `9900106` 每月福利（`FuLiWindow -> WelfareView` + `WelfareItem`）
- **2026 配置（极高危嵌套结构）**：
  - `9900105`：`cycle_limit: 12`，`cycle: {"1":1,...,"12":1}`，`recharge_grade: {"1": {"0": {limit, recharge_id}, ..., "9": ...}, "2": {...}, "3": {...}}`（第1层为周期期数 `"1".."3"`，第2层为礼包档位 `"0".."9"`）。
  - `9900106`：`cycle_limit: 3`，`recharge_grade: {"1".."3": {"0".."8": ...}}`，**新增飞升字段**：`cycle_fly_limit: 3`、`cycle_fly`、`recharge_grade_fly: {"1".."3": {"0".."7": ...}}`（`GlobalVar.fsStage > 0` 时客户端改读 `recharge_grade_fly`！）。
- **11102 -> 31102**：`infos = [{key: "limit", value: "<pack_k>#<rem>#<cycle_idx>_..."}]`
  - **`WelfareView.updateInfo`（L351）按 `s[m[2]][m[0]]` 取配置！**
  - 即：`m[0]` = 档位 key（`"0".."9"`），`m[1]` = 剩余可买次数，`m[2]` = 期数 key（`"1".."3"`，须存在于 `s` 中）。
- **11103 & 11002 购买契约**：
  - 免费档 `"0"`（`rechargeConfig[rid].money == 0`，如 `9900105` 的 `326`、`9900106` 的 `1050111` / `1050411`）：`WelfareItem` 发送 **`11103` `{key: "get", value: "0"}`**，应发放对应 `rechargeConfig[rid].props` 并扣减 `limit`。
  - 付费档 `"1".."9"`：`WelfareItem` 调 `SdkUtils.pay(recharge_id)` -> **`11002`**，应校验活动期数下的 `limit`、扣减限购、发放 `props`（`money == 0` 的档位记 `rmb = 0`）并 `PUSH 31102`（注意 `WelfareView` 只直接监听 `31103`，而父类 `FuLiWindow` 监听 `31102` 会重建并刷新 `WelfareView`）。
- **现网缺陷（严重不匹配）**：
  1. `world_init_handlers.py:2518-2532` 与 `3671-3694` 把 `recharge_grade` 当作扁平字典 `{gk: {limit, recharge_id}}`，完全错位（读不到真实 `recharge_id` 和 `"0"` 免费档，且错发 `[[200000003, 100]]`，也未处理 `9900106` `feisheng.stage > 0` 切换 `recharge_grade_fly`）。
  2. `mail_welfare_handlers.py:758-766` 与 `851-864` 同样把 `recharge_grade` 当作扁平字典，**导致所有 2026 `9900105/9900106` 付费档在 `11002` 中均无法命中限购扣减与 `push_acts`**，且完全忽略 `recharge_grade_fly`。
  3. `player_state.py:2889-2892`（周重置）与 `2928-2931`（月重置）遍历 `rg_w.values()` / `rg_m.values()` 也按扁平字典处理，**导致跨周/跨月 `charge_bought` 清理失效**！
  4. **2026 `hidden_iocn` 确认**：`activityConfig["hidden_iocn"]` 实测包含 `9900105`（以及 `3000601`、`9000641`、`9000651`、`9000671`），`FuLiWindow.initIconGroup` 与 `ActivityKFBuyWindow1` 均据此隐藏该页签。服务端仍需保持 `9900105` 协议与单测完全正确；E2E 实屏验收不强求在未改官方 `hidden_iocn` 时从大厅页签打开 `9900105`。

---

## 三、Wave 2：首批高危活动（13 项）

| 活动ID | 名称与客户端类 | 2026 配置要点 | 11102 -> 31102 协议格式 | 11103 / 11002 协议与现网缺陷 |
|---|---|---|---|---|
| `9000002` | 超值首充<br>`SuperRechargeWindow` | `server_default="server_tag_default"`；`price: {"6","30","100","200"}` 各含 `"1","2","3"` 天；`money_id=900000961` (6元) | `infos` 前4条为 `"6"`, `"30"`, `"100"`, `"200"`，value=`"1#<st>_2#<st>_3#<st>"`；第5条 `all_count=<total_rmb>` | `11103` 发 `{key:"get", value:"6"|"30"|"100"|"200"}`，`31103` 返回完整 `infos`。<br>**缺陷**：`world_init_handlers.py:2379` 读 `ac.get("9000002")` 未走 `get_activity_variant`，导致退化为仅1档；`L3564` 未做按天解锁限制，单日可连领3天。 |
| `9000003` | 每日首充<br>`DailyRechargeWindow` | 顶层 `amount={"1":"12","2":"56"}`，2档（无30/68档！）；`gift=[[200000003,20],[201000007,80]]`；`reward={"1":5件,"2":5件}`；`recharge_id=317`（不在 `rechargeConfig`） | `again="<daily_rmb>#<st1>_<daily_rmb>#<st2>"`（2段，与 `label_dec` 长度2一致）；`gift="0"\|"1"` | `11103` 发 `{key:"gift", value:"1"}` 或 `{key:"get", value:"1"\|"2"}`；`31103` 调 `update(t)` 需完整 `infos`。<br>**缺陷**：`world_init_handlers.py:2335-2339, 3588` 硬编码旧3档 `_DAILY_RECHARGE_TIERS` 与旧 `gift` 奖励，未读 2026 `amount/reward/gift`。 |
| `9000004` | 十天登录<br>`SevenSigninWindow` | `server_default="server_tag_default"`；`sign_day["1".."10"]` | `signin="1#<st>_2#<st>_..._10#<st>"`（可选第3列倒计时秒数，可为 `0`） | `11103` 发 `{key:"get", value:"1".."10"}`，`updataAward` 调 `this.update(t)`。<br>**缺陷**：`world_init_handlers.py:3508` 读 `(act_row.get("default") or {}).get("sign_day")`（应为 `act_row.get("sign_day")`），**导致 11103 领奖必败 (`suc=0`)**；`L2222` 读 `sd.get("day")` 初始为 `1` 不随 `open_day`/跨日推进。 |
| `9000005` | 重明现世<br>`SupermanWindow` | `server_default="server_tag_default"`；`"1","2","3"` 任务及 `end_award=[[12011305,1]]` | `states="1#<s1>_2#<s2>_3#<s3>_4#<s4>"` | `11103` 任务发 `{key:"get", value:"1"\|"2"\|"3"}`，终奖发 `{key:"finish", value:"1"}`。<br>**缺陷**：`SupermanWindow.updateAward` (`client_main.min.js`) 解析 `infos[0].value.split("#")`，当 `t[0]=="finish"` 时标记终奖已领；当前 `world_init_handlers.py:3965` 返回完整 `states` 串致 `finish` 回包不置灰！且 `1..3` 未校验真实条件（通关70关/次日登录/激活至尊月卡），直接全标 `1`。 |
| `9000006` | 冲榜礼包<br>`KaiFuTeHuiView` | `server_default="server_tag_default"`；`gift` 为7天对象数组 `[{duration, name, gift_n:[{topup, picture, rebate}]}]`（非 `[[...]]`） | `day="<0..6>"`；`item="<c0>_<c1>_<c2>"` | `11002` 购买 `gift_n[i].topup`（`8011..815`）。<br>**缺陷**：`mail_welfare_handlers.py:779-789` 仍把 `gift` 当二维数组且未走 `get_activity_variant`，导致 2026 `9000006` 限购与 `PUSH 31102` 失效；`world_init_handlers.py:3094` `day_idx` 取 `open_day - 1` 仅在 `open_day` 推进时切换。 |
| `9000007` | 1元礼包<br>`OneYuanGiftWindow` | 顶层 `recharge_id=9000007`（1元）；`server_default="server_tag_default"` 下 `vip_buy:0`，`label["1".."4"]` 对应 `task=17`（战力 `10w/20w/40w/60w`） | `buy="0"\|"1"`；`state="1#<st1>_2#<st2>_3#<st3>_4#<st4>"` | `11002` 买 `9000007`；`11103` 发 `{key:"get", value:"1".."4"}`。<br>**缺陷**：`world_init_handlers.py:3118-3120, 4010-4024` 完全未校验战力 (`task=17`)，未达标即置 `1` 且可领取；`mail_welfare_handlers.py:790-794` 未走 `get_activity_variant` 且误读 `ac.award`（实际奖励在 `rechargeConfig["9000007"].props`）。 |
| `9000008` | 66连抽<br>`SixActWindow` | 顶层 `limit:1`、`label["1".."6"]`（`level: "6".."60"`, `award: [[203000002, 10/12]]`） | `state="1#<st1>#<lv>_..._6#<st6>#<lv>"`（按 `1..6` 顺序） | `11103` 发 `{key:"state", value:"1".."6"}`，`31103` 调 `updataView` 需完整 `state`。<br>**状态**：`world_init_handlers.py:3126-3134, 3982-3994` 基本对齐（建议确认 `limit` 语义与防重领测试）。 |
| `9000301` | 七天目标<br>`SevenGoalWindow` | `server_default="server_tag_default"`；`"1".."7"` -> `"1".."4"` -> `task`；表 `sevenDayTargetConfig` & `sevenDayGoalUniversalConfig` | `schedule`、`done`、`day`、`"1".."7"` (`tag#tid#remain#st`) | `11103`：`get`/`cost` 发 `{key, value:tid}`，宝箱发 `{key:"schedule", value:box_val}`。<br>**缺陷**：`world_init_handlers.py:3481` 返回 `"get#{val}#2"` 与客户端 `strToArray` 期望 **`"{val}#2"`** 不符（见 §1.2）；`L2140` 读 `sd["day"]` 初始 `1` 不随开服/跨日推进；`official_2026_compat.js:221-249` 兜底分支仅投影 `currentDay`。 |
| `9000401` | 仙灵奇遇<br>`BadNotesWindow` | 顶层 `label["1".."8"]`（**注意：`exp: 0, 70, 140...` 为经验门槛，`target: 1..8` 是等级序号！**）；`recharge["1".."7"]`；`badNotesConfig`；经验币 `200000015` | `level`、`exp`、`addUp` (`k#rmb#st`)、`extra` (`k#exp#st`)、`task` (`tid#prog#st`) | `11103` 发 `key="task"|"addUp"|"extra"`。<br>**严重缺陷**：① `world_init_handlers.py:3166, 3923` 把 `9000401.label[k].target` (1..8) 当经验门槛，**漏读 `exp` (0, 70, 140...)**，导致1点经验满级！② `BadNotesWindow.updateAward` 对 `key=="task"` 执行 **`r.split("#")`**（期望单条 `"<tid>#<prog>#2"`），而 `L3943` 返回全量 `_` 拼接列表，直接破坏客户端单条状态（`addUp`/`extra` 则用 `strToArray` 期望全量 `_` 列表）。 |
| `9000501` | 上古秘宝<br>`TreasureWindow` | 顶层 `exp=200000016`；`label["1".."8"]`（此处 **`target: 50, 100, 150...`** 为经验门槛）；`recharge["1".."7"]`；`treasureFeverConfig` | 同 `9000401`：`level`、`exp`、`addUp`、`extra`、`task` | 同 `9000401`：**`TreasureWindow.updateAward` 对 `key=="task"` 亦执行 `s.split("#")` 期望单条 `"<tid>#<prog>#2"`**，`L3943` 返回全量列表不兼容；且 `31103` 领取 `task` 应同时回传更新后的 `exp`、`level`、`extra`。 |
| `9000601` | 荣誉圣令<br>`ArmbandNewView` | 顶层 `exp=200000019`、`money_id=701`（68元）；`label["1".."50"]`；`buy.eyes_award` | `level`、`progress`、`lock` (`"0"\|"1"`)、`list` (`"1#<free>#<high>_..."`) | `11103` 一键领奖 `{key:"get", value:"0"}`；买经验 `{key:"buy", value:"<lv>"}`；`11002` 购买 `701` 解锁并加 1000 经验。<br>**缺陷**：`world_init_handlers.py:2535` 建议改走 `get_activity_variant`；`9000641/9000651/9000671` 在 `L2403-2440` 仍硬编码 `1..10` 与 `302/303` 且未实现 `11103` 领奖分支（Wave 2 需一并排查）。 |
| `9000201`<br>`9000202` | 超值基金68/198<br>`ChaoZhiFundView` | 顶层 `recharge_id=302/303`、`active=30`、`sign_day`（30项数组） | `state="0"\|"1"\|"2"`、`day="<0..30>"`、**`date="<start_ts>#<end_ts>"`** | `11103` `{key:"get", value:"1"}`；`11002` 买 `302/303`。<br>**严重缺陷**：① `world_init_handlers.py:2294-2297` (`11101` `open_list`) **漏开 `9000202`**；② `L2487-2490` 漏传 **`date`** 字段；③ 当 `claimed_days >= len(sign_day)` 时若仍回 `state=1`，客户端 `i[this.currDay]` 会越界崩溃；④ 购买前置需 `RoleCache.newSuperMonth > 0`（对应激活 `9900104`）。 |

---

## 四、现网代码未走 `get_activity_variant()` 与 Schema 缺陷清单（精确行号）

### 4.1 `mockserver/handlers/world_init_handlers.py`
- `L365-366`：`compute_server_reddots` 读取 `ac_tbl.get("9000001")`（虽 `9000001` 暂无变体，建议统一入口）。
- `L2206`：`_build_signin_list_str` 直接读 `ac.get("9900101")` 未走 `get_activity_variant`；`L2216` 硬编码 `isBuy=0`；`L2203` `sd["sign_days"]` 不随跨日推进。
- `L2249-2255 / L2294-2297`：`build_open_main_act_list_packets` 缺 `9000202`（超值基金198）及 `9900102` 衔接的 `9900108`。
- `L2335-2339`：`_DAILY_RECHARGE_TIERS` 硬编码 3 档旧数据，未读 `9000003` 的 `amount/reward`。
- `L2379`：`9000002` 未走 `get_activity_variant`（已计算 `act_row_any` 却覆盖成 `ac.get("9000002")`）。
- `L2403-2440`：`9000641/9000651/9000671` 硬编码 10 档与 `302/303`，未读 `activityConfig` `label_1` / `stage`。
- `L2442-2458, L3579-3604`：`9000003` 使用 `_DAILY_RECHARGE_TIERS` 与硬编码 `gift` 奖励。
- `L2487-2490`：`9000201/9000202` 漏传 `date` 字段；未拦截 `claimed_days >= 30`。
- `L2494-2496, L2508, L2514, L3652`：`9900103/9900104` 未走 `get_activity_variant`，`9900104` 阈值错写为 `68`（应 `98`），`get_day` 第3列死写 `0`，30天到期未置失效。
- `L2520-2532, L3674-3694`：`9900105/9900106` 未走 `get_activity_variant`，且误将 2 层周期字典 `recharge_grade[cycle][tier]` 当作 1 层字典，亦未在 `fsStage > 0` 时切 `9900106.recharge_grade_fly`。
- `L2535`：`9000601` 直接读 `ac.get("9000601")`。
- `L3118-3120, L4010-4024`：`9000007` 未校验 `task=17` 战力门槛。
- `L3166-3167, L3923-3925`：`9000401` 误用 `target` (`1..8`) 替代 `exp` (`0, 70, 140...`)。
- `L3282`：`9000001` 直接读 `ac.get("9000001")`。
- `L3481`：`9000301` 领奖回包 `value` 错写为 `"get#{val}#2"`（客户端期待 `"{val}#2"`）。
- `L3484-3504`：`9900101` 未实现当日充值领取 `award_recharge`。
- `L3508`：`9000004` 误读 `act_row.get("default")`，导致 `11103` 领奖必败。
- `L3943`：`9000401/9000501` `key=="task"` 时 `31103` 返回全量 `_` 拼接串，违反客户端 `split("#")` 单条契约。
- `L3952-3966`：`9000005` 任务无条件标 `1` 且 `31103` 未返回 `finish#1` / `<idx>#2` 格式。
- `L4362-4363, L4387-4388`：`11108/11109` 直接读 `ac.get(str(req_type))`。

### 4.2 `mockserver/handlers/mail_welfare_handlers.py`
- `L603, L622-624`：`_get_activity_recharge_pack_index` 遍历原始 `ac` 而非 `get_activity_variant(arow)`，漏掉 `server_tag_default` 下的嵌套 `recharge_id/topup`。
- `L725, L758-766, L851-864`：`9900105/9900106` 未走 `get_activity_variant`，且按 1 层结构遍历 `recharge_grade`，漏识别期数嵌套包与 `9900106.recharge_grade_fly`！
- `L770-778`：`3000401/9010401/9010301` 未走 `get_activity_variant`。
- `L779-789`：`9000006` 未走 `get_activity_variant`，且按 `isinstance(day_list, list)` 过滤，完全跳过 2026 `dict` 结构 `{duration, gift_n:[...]}`。
- `L790-794`：`9000007` 未走 `get_activity_variant`，且取 `ac["9000007"].award`（实际奖励在 `rechargeConfig["9000007"].props`）。
- `L870-873`：`ac.items()` 未走 `get_activity_variant`。
- `L913`：`ac.get("3000501")` 未走 `get_activity_variant`。
- `L926, L932, L579-580`：`9900103/9900104` 累充门槛硬编码 `("9900104", 199, 68)`，与 2026 `recharge=98` 冲突，且 `L932` 未走 `get_activity_variant`。
- `L1599-1600, L1648-1650, L1765-1782`：`11144` / `11152` 直接读 `act_cfg.get(str(act_id))` 未走 `get_activity_variant`。

### 4.3 `mockserver/player_state.py`
- `L444 / L2636`：`seven_day.sign_days` 与 `seven_day.day` 未在跨日时自增（或同步 `open_day`）。
- `L2889-2892, L2928-2931`：`9900105` 周重置与 `9900106` 月重置遍历 `recharge_grade.values()` 时同样假设 1 层字典，导致无法清理 2 层嵌套结构中的 `charge_bought[recharge_id]`（且 `9900106` 未清理 `recharge_grade_fly`）。

---

## 五、各角色修复接口契约与行动清单

1. **`@backend-core`**（`world_init_handlers.py` / `player_state.py`）：
   - 全量将 `world_init_handlers.py` 所有 `ac.get(...)` 收敛至 `config_loader.get_activity_variant()`。
   - **Wave 1 优先闭环**：修复 `9900105/9900106` 2 层 `recharge_grade[cycle][tier]` + `recharge_grade_fly` 协议（含免费档 `"0"` 的 `11103` 领奖与 `player_state.py` 周/月重置清理）；修复 `9900103/9900104` `recharge=98`、`get_day` 第3列激活项及 `activate` 奖励、30 天到期逻辑；补全 `9900101` 充值双倍 `isBuy` 与 `sign_days` 跨日推进；在 `11101` 补全 `9900108` / `9000202`。
   - **Wave 2 紧接修复**：`9000004` 去掉 `.get("default")`；`9000002` 走变体；`9000003` 读 2026 `amount/reward/gift`；`9000005` 修复 `31103` `finish#1` 与条件；`9000007` 校验 `task=17` 战力；`9000301` 对齐 `{val}#2`（并同步单测）；`9000401` 用 `exp` 门槛、`9000401/9000501` `task` 领奖回包改单条 `tid#prog#2`；`9000201/9000202` 补 `date` 与 `claimed_days>=30` 封顶。
2. **`@backend-welfare`**（`mail_welfare_handlers.py` / 单测）：
   - `_get_activity_recharge_pack_index` 与 `_handle_11002_charge_item` 全量改走 `get_activity_variant()`。
   - 适配 `9900105/9900106` 2 层 `recharge_grade` 与 `9900106.recharge_grade_fly`、适配 `9900104` `recharge=98`（读取配置而非硬编码 `68`）、适配 `9000006` `gift[*].gift_n` 字典结构、修复 `9000007` 直购奖励引用 `rechargeConfig`。
   - 补齐 Wave 1 6 大活动与 Wave 2 协议单测（特别注意对齐 `9000301` `"{val}#2"` 与 `9900105/9900106` 3 列 `limit` 断言）。
3. **`@client-compat`**（`official_2026_compat.js` / `mock_center.py`）：
   - `FuLiWindow.prototype.update(t)` 在 `client_main.min.js` 中确实缺少 `t.id == this.tabBarIndex` 过滤：当 `11002` 推送多条 `PUSH 31102`（如 `9000002~9000005`）时会覆写当前 `FuLiWindow` 的 `contentView` 与 `imgBg`（甚至把 `9000003` 数组 `picture` 拼成 `ms_9000004,ms_9000005.jpg`），需加 `tabBarIndex` 幂等过滤防护。
   - `URLManager.getPictureImgURL` 应先查 `resourceMap` 再调用原逻辑，避免 `.jpg`/`.png` 差异先触发 `Log.error`。
   - 验证 `9000007.show_picture` (`xszmsp_9012201`) 在 `resmap.json` 中缺失的路径映射（如是否位于其它目录或需合理兜底）。
   - 检查 `official_2026_compat.js` 中 `31102` 事件桥与 `SevenGoalWindow` 多日页签投影：确保 `9000301` 兜底投影覆盖 1..7 天，且 Wave 1/Wave 2 窗口（如 `MonthCardView` 30天展示、`ChaoZhiFundView`、`WelfareView` 刷新）无 31102/31103 丢包或空指针隐患。
