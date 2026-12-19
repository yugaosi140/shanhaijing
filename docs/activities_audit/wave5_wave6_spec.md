# Wave 5（11106~11152）与 Wave 6（2026 新活动模板）深度协议审计与改造规范

> 依据源码：`tools/gfsync/official_2026/client_main.min.js`、`tools/gfsync/official_2026/config.data`（经 `mockserver/config_loader.py`）、`client/resource/proto/{proto_7e2aef26.proto, proto_86e0e50b.json}`（经 `mockserver/proto_schema.py`），以及 `mockserver/handlers/{world_init_handlers.py, mail_welfare_handlers.py, recruit_handlers.py, late_systems_handlers.py, partner_handlers.py}` 实测行号与字段。

---

## 一、proto_schema.py 覆盖矩阵（11101~11152 / 31101~31152）

经实测 `proto_schema._ID_TO_NAME` / `_SCHEMAS`：

| 协议号范围 | `proto_86e0e50b.json` 状态 | 说明 |
|---|---|---|
| `11101~11103` / `31101~31103` | ✅ 全部定义 | 活动列表/详情/领奖基础协议 |
| `31104`, `31105`, `31112`, `31149` | ✅ 全部定义（仅 S2C） | `Res_Activity_End` / `Res_Activety_Push_Ad` / `Res_SpecialAct_Award` / `Res_Ad_Open`；对应 `11104/11105/11112` 无 C2S 请求 |
| `11106`, `11108~11111`, `11113`, `11115`, `11117~11128`, `11130~11141`, `11143~11148`, `11151~11152` | ✅ 请求与回包均已定义 | **注意 off-by-one**：`11149`(`Req_Act_UpStar_Push`) 回包为 `31148`；`31149` 为广告开关推送 |
| `11107`, `11114`, `11116`, `11129`, `11142`, `11150` | ✅ C2S 已定义；对应 `311xx` S2C 缺失 | `11116` 回 `31115`+`50001`；`11107/11114/11129/11142/11150` 客户端无对应 `311xx` 监听，服务端只推 `50003/50002` 或不回包 |
| `11119`/`31119` (`Req/Res_Wufu_Hecheng`) | ✅ proto 存在；⚠️ 2026 JS 0 命中 | 旧五福合成协议，`client_main.min.js` 已无调用 |
| `11151`/`31151` (`Central_Activity_Info`), `11152`/`31152` (`Central_Activity_Get`) | ✅ proto 存在；⚠️ C2S 0 命中 | `client_main.min.js` 中 `11151`/`11152`/`31151` 为 0 命中，仅监听 `31152 -> onCentralActGetAward -> RES_CENTER_ACTIVITY_AWARD`（`ActCenterDuoBaoView` 实际发 `11144/11103`） |
| `11153+` / `31153+` | ❌ 未定义 | 不存在 |

---

## 二、Wave 5（11106~11152）逐协议契约与服务端缺陷清单

### 2.1 `world_init_handlers.py` 归属协议

1. **`11106 / 31106`（十连/阶段抽取 `TenAwardWindow`）** — `world_init_handlers.py:L4516-4557`
   - C2S `{round, index}` -> S2C `31106 {type: int32, result_list: int32[]}`。
   - **现状/注意点**：`result_list` 返回 10 个伙伴 CID 列表（重复抽 返回 `[]`）；客户端 `TenAwardWindow` 还会额外监听 `31102/31103`（`onResSingleActivityInfo`/`RES_GET_ACTIVITY_AWARD`），需由 `@client-compat` 补 `t.id == this.data.id` 过滤与 `t.infos` 判空（见 #21）。

2. **`11108 / 11109 -> 31108 / 31109`（全民福利 `QuanMinfuliView`）** — `world_init_handlers.py:L4560-4615`
   - 已通过 `config_loader.get_activity_variant(ac.get(str(req_type)) or {})` 读取 `group_buy.group_award`。
   - Client `getData(t)` 期望：`infos[0].value` 为 `"{idx}#{state}_..."`（`0`未达成，`1`可领，`2`需解锁高阶/再领，`3`已领），`infos[1].value` 为全服购买次数 `times`（`String(i)`）。
   - **缺陷**：`times` 目前固定为 `len(claimed) + 1`，与 `group_award[k].people` 人数阈值脱节；且 `11109` 未校验 `people` 是否达标、高阶 `lock` 奖励（`high_award`）也未在解锁状态下发放。

3. **`11110 / 31110`（收集/彩签 `CollectGiftView` / `ColorTagView`）** — `world_init_handlers.py:L4618-4627`
   - C2S `11110 {actId}` -> S2C `31110 {actId, infos, success}`；`CollectGiftView`/`ColorTagView` 通过 `updateBtnState` 更新按钮状态（先 `11102` `setView` 读 `t.infos[0].value`：`0`=未完成、`1`=可领、`2`=已领）。
   - **缺陷**：`_handle_11110_change_lq_info` 只读不写，未更新玩家对应 `actId` 的完成标志（客户端在 SDK 回调后发 `11110` 通知服务端改为可领 `"1"`）；`infos` 返回 `day`/`claimed`，而客户端 `setView` 期待 `infos[0].value` 为 `"0"/"1"/"2"`。

4. **`11113 / 31113`（限时玩法开服提示 `MainView.getActTimeData`）** — `world_init_handlers.py:L4630-4650`
   - S2C `31113 {infos: [{key:"1", value:"{enum}#{left_time}#{state}_..."}]}`，`enum` ∈ `{0:天榜, 1:巅峰对决, 2:仙脉争夺(客户端跳过), 3:组队斗法}`。已对齐，无协议错误。

5. **`11115 / 11116 / 11117 -> 31115 / 31117`（节日 Boss `ActivityJieRiBossWindow` / `JieRiBossXuanWindow`）** — `world_init_handlers.py:L4653-4816`
   - `11115 {act_id}` -> `31115 {act_id, partners, harms, from_id, timer}`（`timer` 格式 `"{curJieDuan}_{left_seconds}"`，客户端 `split("_")`）。
   - `11116 {act_id, from}` -> `50001` 战报（`ext=[{key:"1", value:str(dmg)}]`）+ `31115`。
   - `11117 {act_id, cids}` -> `31117 {act_id, partner:{cid, pros}}`。`pros` 必须只发数值属性 key（`"1001".."1004"`），`L4801-4806` 已遵守；**但 `L4660` `_build_jieriboss_back` 中 `partners` 仍带 `{"key": "status", "value": "1"}`**，若 `pros` 传入 `GlobalUtils.getPropDec1` 会有风险。
   - **配置缺陷（`L4738-4748`）**：`11116` 未读取 `activityConfig[str(act_id)]`（需经 `get_activity_variant`）里的活动配置与次数上限，奖励混用了硬编码 `boss_awards.append([200000003, 120 + ...])`。

6. **`11122 / 11123 -> 31122 / 31123`（限时触发礼包 `MainView.setGiftLimitTime` / `AlertTimeLimitView`）** — `world_init_handlers.py:L4819-4871`
   - 🔴 **严重协议错误（`L4819-4843`）**：
     - `client_main.min.js` `MainView.setGiftLimitTime(t)`（`ActivityCache.setGiftLimitAct()` 读取 `activityConfig["timegift_item"]`，key 为道具 CID 如 `"201000003"`，value 如 `{"1_4": [9800801], "5_7": [9800801]}`）：
       - 客户端遍历 `t.time_arr`：`l = e[r].key` 必须是 **`timegift_item` 的道具 CID 字符串（如 `"201000003"`）**，`h = e[r].value.split("#")` 每段为 `"{vipMin}_{vipMax}_{times}"` 或 `"{vip}_{times}"`！然后执行 **`a[l][vip].times = +d[1]`**！
       - 当前 `L4822-4843` 把 `time_arr` 的 `key` 写成 `"9100701"`、`value` 写成 `str(end_ts)`（无 `_` 分隔），`setGiftLimitTime` 查找 `a["9100701"]` 为 `undefined` 会直接崩溃或导致限时礼包触发逻辑失效！
     - `31123`（`reqLimitGiftInfo(id, main_id, itemId)`）：客户端 `setView`/`updateView` 读取 `infos[0].value`（格式同上 `vip_times#...`）传给 `updateGiftLimitTime(this.actData.itemId, i)`，当前 `L4856` 返回 `[{"key": "time", "value": str(end_ts)}]` 会使 `updateGiftLimitTime` 的 `split("_")` 无效。

7. **`11124 / 11125 -> 31124 / 31125`（公告/在线预告礼包 `AnnounceGiftWindow`）** — `world_init_handlers.py:L4874-4927`
   - 🔴 **单位/配置错误（`L4879-4920`）**：
     - 客户端 `AnnounceGiftWindow.initView` 读取 `Config.getActConfigById("online_advance")[e.main_id]`（2026 配置仅存在 key `"8090001"`），并显示 **`"剩余时间: " + e.left_time + "天"`**！
     - 当前 `L4888` 返回 `left_time: 604800`（秒而非天，客户端会显示“剩余时间: 604800天”！且应依据 `online_advance[str(main_id)].open_date_days` 计算剩余天数），`11125`（`L4912-4918`）硬编码 `day_pack` 而未发放 `online_advance[str(main_id)]["award"][str(day)]` 真实奖励！

8. **`11126 / 31126`（活动日历 `ActCalendarWindow`）** — `world_init_handlers.py:L4930-4943`
   - 🔴 **分隔符/语义错误（`L4943`）**：
     - 客户端 `ActCalendarWindow.onUpdateData` 执行 `var e = t.infos.split("#"); for(i in e) calendarNew[e[i]] = e[i]`，用 `calendarNew[act_id]` 判断活动红点/`NEW` 角标；关闭窗口时 `removeEvents` 把用户已浏览的 `calendar` 用 `"#"` 拼起来发 `11126 {type:2, infos:"3003101#..."}`。
     - 当前 `L4943` 兜底返回 `f"{day}#1_2#1_3#1"`，既含 `_` 又不是活动 ID，无法正确映射 `calendarNew[u]`。应返回 `#` 分隔的活动 ID 串（且 `type=2` 时存为已读集合或按约定语义处理）。

9. **`11127 / 31127`（QQ 在线心跳 `reqQQLine`）** — `world_init_handlers.py:L4946-4952`
   - 回 `type: 1` 可防止客户端 60 秒轮询，当前逻辑正确。

10. **`11133 / 31133`（问卷列表 `MainView.onWenjuanInfo`）** — `world_init_handlers.py:L4955-4959`
    - 回 `{success: 1, list: Key_Value_String[]}`，正常。

11. **`11146 / 11147 / 11148 -> 31146 / 31147`（幸运转盘 `LuckyTurningWindow` / `LuckyTurningTaskView`）** — `world_init_handlers.py:L4962-5142`
    - 🔴 **高危索引与配置错误**：
      1. **开窗自动触发转盘动画（`L5009`, `L5034`, `L5135`）**：客户端 `LuckyTurningWindow.update(t)` 判定 **`-1 != a && (this.eCheck.selected ? this.showAward() : this.running(a+1), this.award_data=[{key:this.config.award[a], value:this.config.num[a]}])`**！即 **`award` 是 0-based 奖池下标，`award = -1` 才代表“仅刷新信息不转动”**！当前 `11147(type=1)`、`11147` 拒绝分支、以及 `11148` 均返回 **`award: 0`**，导致每次打开转盘或提交联系方式都会误播转盘动画并准备展示 `award[0]`！
      2. **发奖池未对齐配置（`L4962-4974`, `L5073-5077`）**：2026 真实转盘池在 `currencyConfig["lucky_turnplate"]`（10 格：`award` 10 项、`num` 10 项、`prob` 10 项；注意 `prob` 中有 `0`，应按权重抽中非 0 格并返回其 0-based 下标 `idx`，**不要 `idx + 1`**，否则服务端发第 `idx` 格而客户端 `award_data` 读第 `idx` 格，若两边池子不同就图文不符！当前 `_LUCKY_TURNING_POOL` 只有 8 项且道具顺序与 `lucky_turnplate` 不一致！）。
      3. **免费冷却与次数**：`11147(type=2)` 应结合 `is_task`（是否完成 `11148`）校验免费次数，扣减次数后返回真实 `0-based` 下标 `idx`；`type=1` 与 `11148` 必须返回 `award = -1`。

12. **`11149 / 31148`（升星直购推送 `MainView.onUpStarPush`）** — `world_init_handlers.py:L5145-5148`
    - 请求 `11149` 回 `31148 {act_id}`，客户端查找 `activity_list2` 打开对应窗口。

---

### 2.2 `mail_welfare_handlers.py` 归属协议

1. **`11111 / 31111`（红包余额查询 `RedBagView`）** — `L1624-1645`
   - 查询 `currencies[money]` 或背包道具数量，回 `31111 {money: int}`。正常。

2. **`11143 / 11144 -> 31143 / 31144`（换皮链接活动通用详情/领奖，覆盖 `activityLinkSkinConfig` 全量 1071 项！）** — `L1648-1773`
   - 🔴 **系统性阻塞缺陷**：
     - 2026 客户端 `ActivityProxy.reqOpenActInfo` / `reqGetActAward` 对**所有存在于 `activityLinkSkinConfig` 中的活动**（Wave 4 部分主题 + Wave 6 大量核心活动如 `30032xx`、`80304xx`、`40175~40179`、`40186~40189`、`41050~41052`、`90012~90019`、`825xxxx`、`826xxxx` 等）自动将 `11102/11103` 切换为 **`11143/11144`**，而 `onOpenActInfo` / `onOpenActGetAwardInfo` 与 `31102/31103` 共享事件 `RES_SINGLE_ACTIVITY_INFO` / `RES_GET_ACTIVITY_AWARD`！
     - 当前 `_handle_11143_activity_info`（`L1648-1675`）完全无视活动类型，固定吐 `[{"key":"count",...}, {"key":"state",...}, {"key":"num",...}]`；`_handle_11144_activity_award`（`L1727-1773`）只用 `claim_key` 记一笔并把 `req_infos` 原样回显（无 `infos` 则回 `status=1, code=0`），完全不扣消耗、不更新榜单/任务/进度条/格子状态、也不解析 `Act*Config` 专属配置表（如 `act90012XXConfig`、`act41051XXConfig` 等）！
     - **修复要求**：`11143`/`11144` 必须打通并复用 `world_init_handlers.py` 的活动状态机（依据 `activityConfig` 经 `get_activity_variant()` 及 `activityLinkSkinConfig[id].activity_config` 所属专属配置表构造真实 `infos`，并回包 `31143`/`31144`）。

3. **`11145 / 31145`（小浣熊盲盒实物邮寄填写 vs 特惠弹窗礼包！）** — `L1776-1818`
   - 🔴 **协议混用缺陷**：
     - 客户端 `XiaohuanxiongAwardView` 发 `11145 {code, address, user_name, tel}` 仅记录邮寄地址，**不期望收到 `31145` 触发特惠弹窗**！
     - 服务端 `31145`（`Res_Activity_TeHui_Gift`）在客户端绑定 `onActivityTeHuiGift` -> `AlertTeHuiGiftView.updateView(t)`，后者会查 `Config.getActConfigById(t.act_id).item_label[t.item]`！当前 `L1812` 发 `{"act_id": code, "item": 200000003, "state": "1#0"}`：当 `code` 是道具 ID 或 `item=200000003` 不在 `item_label` 时会直接空指针报错（`item_label[200000003].dec`）！`11145` 成功仅发 `50003`（若首领发奖），不要误推 `31145`。

4. **`11151 / 11152 -> 31151 / 31152`（中心夺宝兼容接口）** — `L1821-1906`
   - 2026 客户端未发 `11151`/`11152`（`ActCenterDuoBaoView` 实际发 `11144/11103` `key:"recruit"`）；建议在 `_extract_activity_rewards` 已用 `_get_activity_variant_row` 基础上保留防刷拦截即可，不必作为 Wave 6 主力入口。

5. **`11107`（活动结束通知 `L1911`）、`11114 / 11134 / 11135`（问卷 `L1925-2015`）、`11150`（广告打点 `L2018-2038`）**
   - `11107`：`ended_acts` 记录即可，无回包。
   - `11114 / 11134 / 11135`：`11134` 返回问卷题目列表 `detail`（`Wenjuan_Item`）+ `award`(0未答/1可领/2已领) + `award_list`；`11114` 提交后应将对应问卷标记为可领（`award=1`），并在 `11135` 领奖后将 `award` 置 `2`、回 `31135 {wj_id, state: 2}`（当前 `11114` 未改 `11134` 的可领状态，且 `11114` 与 `11135` 分别发了两次 100 仙玉，建议只在 `11135` 发奖、`11114` 仅标答完）。
   - `11150`：`params` 为 JSON `{"type":..., "source":...}`；注意广告观影每日上限/奖励按实际打点区分，避免任意客户端打点无限发钻。

---

### 2.3 `recruit_handlers.py` 归属协议

1. **`11118 / 31118`（节日 Boss 活动阵容查询 `ActPartnerFrom`）** — `L613-635`
   - 读取上阵队伍返回 `Form_Info`，结构合规。
2. **`11119 / 31119`（五福合成）** — `L638-668`
   - 2026 客户端 0 调用，保留兜底即可。
3. **`11120 / 11121 -> 31120 / 31121`（主题招募自选 `ActivityXianMoChoseTheme` / 主题招募心愿）** — `L671-731`
   - `11120 {id, main_id, infos:[{key:"theme", value:"{theme}#{cid}"}]}` -> `31120 {id, infos}`；`11121 {cid_list, act_id}` -> `31121 {cid_list, act_id}`。结构合规。
4. **`11128 / 31128`（大蓝展示活动 `onResDLShowClientAct`）** — `L784-795`
   - 回 `31128 {act_id, award}`，客户端若 `award==0` 且在 `DALAN_SHOWCLIENT_IDLIST` 则自动发 `11103 {id: act_id, infos:[{key:"award", value:"1"}]}`。需确保 `11103` 支持 `DALAN_SHOWCLIENT_IDLIST` 记录 `act_11144_claimed`/统一活动已领标记使下次 `11128` 返回 `award=1`。
5. **`11129 / 11130 / 11131`（小游戏协议）** — `L798-878`
   - `11129 {point}`：无 `31129` 回包，推 `50003`；`11130 {type, id}` -> `31130 {id, award, onekey}`，应查 `gameComposeConfig[str(target_id)]` 发真实 `reward_first`/`reward` 而非硬编码 50 仙玉；`11131 {game_id, level}` -> `31131 {game_id, level}`（查 `gameCurrencyConfig.list`）。
6. **`11132 / 31132`（布阵模拟器/活动伙伴列表 `reqActPartnerInfo`）** — `L734-779`
   - 回 `{act_id, vo_list: Battle_Simulator_Item[], params}`；`Battle_Simulator_Item` 包含 `cid(str), level, combat, star, infos(Key_Value: 1001..1004), used, link_id, jj_level, jinh_level, awaken, astrology`，完全匹配客户端 `PartnerVO.update(n)`。
7. **`11136~11142`（逐鹿/争霸投注应援 `ZhuchuangPKView` / `ZhuchuangMatchView`）** — `L881-1061`
   - 🔴 **两个分隔符协议错误（会导致界面白屏/切角报错）**：
     1. **`31138` `comments` & `slogan` 格式错误（`L950-966`）**：客户端 `ZhuchuangCommentItem` 与 `ZhuchuangSloganItem` 均执行 `var e = this.data.key.split("_"); this.labName.text = e[2] + "："; if ("1" == e[3]) ...`，并在点赞时发 `reqZhuchuangZan(e[0] + "_" + e[1])`！即 **`key` 必须有 4 段：`"{id}_{idx}_{玩家名或队伍名}_{zanState(1可赞/0已赞)}"`**！当前 `L952`/`L965`/`L1013` 只给了 `"1"`（只有 1 段），`e[2]` 为 `undefined`、`"1" == e[3]` 永远失败！
     2. **`31138` & `31139` `team_info` 格式错误（`L955`, `L989`）**：客户端 `ZhuchuangPKView` 执行 `e.xiazhuInfo = StringUtils.strToArray(t.team_info)` 并索引 `a[3]`（投注状态 `"1"`可投/`"2"|"3"`已投）与 `a[4]`（可领奖 `"1"`）！`strToArray` 期望 **`","` 分隔行、`"_"` 分隔列**的 5 列元组，如 `"1_{votes}_{odds}_{voteState}_{awardState},2_{votes}_{odds}_{voteState}_{awardState}"`；当前仅 2 列 `"{k}_{v}"`，`a[3]` 为 `undefined` 导致投注按钮永远置灰！
     3. **`11139` 未扣除下注道具与发奖**：应校验 `brawlConfig` 或活动 `cost_id` 扣除道具并在 `11142` 发真实押注赔率奖励。

---

## 三、Wave 6（2026 新活动模板）全景映射与代表性可开启清单

### 3.1 核心架构发现：为什么 2026 新活动会进 `11143/11144` 或查不到 `activityConfig`？

1. **双协议路由**：`client_main.min.js` `ActivityProxy` 统一判断 `Config.getActivityLinkSkinConfigByKey(actId)`：
   - **命中 `activityLinkSkinConfig`** → 发送 **`11143`（查详情）/ `11144`（操作/领奖）**，收 **`31143` / `31144`**。
   - **未命中 `activityLinkSkinConfig`** → 发送 **`11102` / `11103`**，收 **`31102` / `31103`**。
2. **双配置来源**：2026 许多新活动的主配置或阶段配置不仅在 `activityConfig`，还会按 `Config.getActTypeXXConfigkey(e, "act"+e+"_config")` 查找：
   - 优先查 `activityLinkSkinConfig[e].activity_config` 指定的配置表（如 `act90012XXConfig`、`Act41086XXConfig`、`Act4200101Config`、`Act8250001Config`、`Act8260001Config` 等）；
   - 否则查 `act{floor(e/100)}XXConfig`（如 `act41004XXConfig`、`act41051XXConfig`、`act80129XXConfig`）；
   - 最后回退 `activityConfig[e]`（务必经 `config_loader.get_activity_variant()` 展开 `server_default`）。
3. **过滤表**：`BaseActivityWindow` / `ActivityWindow` / `ActivityBottom3Window` 会屏蔽 `activityConfig.hidden_iocn`（包含 `9000641/9000651/9000671/3000601/9900105/...`）、`activityConfig.activity_hide` 以及 `currencyConfig.neglect_id`。
4. **独立非 111xx 协议系统澄清**：
   - **`ReturnSelfConfig`**：对应 **伙伴归真培养系统**，协议为 **`10292 / 30292`**（`Req/Res_Partner_Return_Self`），`mockserver/handlers/partner_handlers.py` 已实现，**不属于** `11101` 活动列表。
   - **`Act4500200Config` / `Act4501000Config`（考古活动）**：对应 **`21701~21707 / 41701~41706`**，`late_systems_handlers.py` 已实现基础协议。

### 3.2 Wave 6 全量模板家族对照矩阵

| 家族前缀 | 家族中文与子类型划分（真实 2026 配置） | 客户端窗口与 View | 协议通道 | 是否在 `hidden_iocn` / `neglect_id` | 推荐代表性开启 ID & `main_id` | 后端数据表与关键字段 |
|---|---|---|---|---|---|---|
| **`9003xxx`** | `90030xx` 异兽置换/回退 (`9003001`/`9003002`)<br>`90031xx` 皮肤/主城/仙侣/神器/珍宝直购 (63项)<br>`90032xx` 上古神话礼包 (12项)<br>`90034xx` 云游童子 (14项) | `90030`: `ActivityBottom3Window` (`ActFreeZhiHuanView`/`ActRollbackView`)<br>`90031`: `SKIN_GIFT_BUY_WINDOW` / `ELK_GIRL_WINDOW` / `CHRISTMAS_CITY_WINDOW` / `SHENTONG_GIFT_WINDOW` / `ZHENBAO_GIFT_WINDOW`<br>`90032`: `ActivityWindow` (`XianShiGiftSecView`)<br>`90034`: `YUNYOUCHILD_WINDOW` (`YunYouChildView`) | `11102 / 11103` | 否 | `main_id=3000000`: `9003001`, `9003002`<br>独立入口(`activity_list2`): `9003101`(或 `9003103`/`9003104`), `9003200->9003201`, `9003401` | `activityConfig` (`label_101..106`, `recharge_id`, `award`, `wares_list`/`wares_cost`, `label`) |
| **`3003xxx`** | 仙魔神殿套装 (148项)：`30031`宝窟 / `30032`成就 / `30034`礼包 / `30035~30038`赐福 / `30039`仙魔之星 | `ACTIVITY_XIANMO_WINDOW#3003101` (`ActivityXianMoWindow`: `BaoKu`/`ListAct`/`DLCGift`/`CiFu`) | `30032xx` 走 **`11143/11144`**；其余走 `11102/11103` | 否 | `main_id=3003001`: `3003101`, `3003201`, `3003401`, `3003901`；`main_id=3003500`: `3003501` | `activityConfig` (`related_id`, `task`, `label`, `award`[按伙伴CID]) + `xmxbckConfig` |
| **`3005xxx`** | `3005001` 限时回退礼包<br>`30051~30054` 飞升版仙魔宝窟/成就/新赐福/礼包 | `3005001`: `ACTIVITY_WINDOW#3005001` 或 `Bottom3` (`ActXianGouGiftView`)<br>`30051~30054`: `ActivityXianMoWindow` | `11102 / 11103` | 否 | `main_id=3005000`: `3005001`；`3005101`, `3005201`, `3005301`, `3005401` | `activityConfig` (`label` 含 `recharge_id`, `task`, `award`) |
| **`8030xxx`** | 法则商业化 & 神魔祭坛 (39项)：<br>`80301`法则寻宝 / `80302`法则礼包 / `80303`每日特惠 / `80304`法则目标 / `80305`直购商城<br>`80306~80309`神魔祭坛(命格寻宝/礼包/福袋/兑换) | `ACTIVITY_BOTTOM_WINDOW` (`ActivityBottomWindow`: `LawActHuntView`, `LawBuyView`, `LawTargetActView`, `LawDayDiscountView`, `LawAchievementView`, `ActFatalityAltarView`, `ActFatailtyFudaiView`, `ActExchangeShopView`) | `80304xx` 走 **`11143/11144`**；其余走 `11102/11103` | 否 | `main_id=8030012`: `8030101`~`8030501`<br>`main_id=8030015`: `8030615`~`8030915` | `activityConfig` (`cost_1`/`cost_10`/`pool`, `label.fly_1`, `stage`/`task`, `label[1..20].cost/award`) |
| **`4010xxx`** | 主题活动一期系列 (51项)：<br>`40101`心愿祈福 / `40102`限时商城 / `40103`心愿匣子 / `40104`限购礼包 / `40105`异兽试炼 / `40106~40107`特惠礼包A/B / `40108~40109`限时累充 | `ACTIVITY_WINDOW`（注意：`4010100`/`4010300`/`4010800`/`4010900` 是占位行只有 `name/类型`，**禁止开启**；部分 ID 配 `ACTIVITY_BOTTOM3_WINDOW`） | `11102 / 11103` | 否 | `main_id=4010011`(敖丙主题): `4010211`, `4010411`, `4010511`, `4010611`, `4010711` | `activityConfig` (`recharge_grade`, `label`, `boss`, `reset_day`) |
| **`4017xxx`** | 星阵&游历&冲榜系列 (45项)：<br>`40170/40172`星降/星阵目标 / `40171`星阵闪耀 / `40173`法阵战令 / `40174`限购礼包 / `40175`迎新启幕 / `40176`刮刮乐 / `40177`音律商城 / `40178`游历 / `40179`神兵冲榜 | `40171`: `ActFormationGetView`<br>`40175/40176/40179`: `ActivityBottom3Window` (`ActNewYearStartView`, `ActScrapeView`, `ActRankView`)<br>`40178`: `ACT_TRAVEL_WIONDW` (`ActYouLiWindow`) | `40175~40179` 走 **`11143/11144`**；`40170~40174` 走 `11102/11103` | 否 | `4017101`, `4017201`, `4017301`, `4017401`, `4017501`, `4017601`, `main_id=4017800: 4017803`, `4017901` | `activityConfig` (`cost`, `award`, `prob`, `wish_id`, `pool_id`, `rank_award`, `task`) |
| **`4018xxx`** | 探索&拼图&赐福&口令红包 (38项)：<br>`40180`异域探险 / `40183`周卡 / `40184`赏花踏青 / `40186`PVE刷关 / `40187`新春赐福 / `40188`拼图分享 / `40189`锦鲤红包 | `40186~40188`: `ActivityBottom3Window` (`ActSpringPVEView`, `ActNewYearCiFuView`, `ActPuzzleView`)<br>`40189`: `ACT_NEW_YEAR_REDBAG_WINDOW`<br>(`4018500` 占位禁止开启) | `40186~40189` 走 **`11143/11144`**；`40180~40184` 走 `11102/11103` | 否 | `4018001`, `4018393`, `4018493`, `4018601`, `4018701`, `main_id=4018800: 4018801`, `main_id=4018900: 4018901` | `activityConfig` + **`act40186XXConfig`** (`4018601passage`/`level`) |
| **`4020xxx`** | 主题活动二期（五月端阳/轻絮舞风 74项）：<br>`40202`限购礼包A / `40204`限购商城 / `40205`异兽试炼 / `40206`特惠礼包 / `40207`小年试炼 | `ActivityBottom3Window` (`ActKaiXueXianGouView`, `ActivityShiLianWaterView`, `XianShiSecNewAct`) & `ActivityWindow` | `11102 / 11103` | 否 | `main_id=4020001`(轻絮舞风): `4020401`, `4020601`；`main_id=4020003`(端阳): `4020203`, `4020503`；`4020796` | `activityConfig` (`recharge_grade` 含 `recharge_id_102..` 多平台ID、`label`, `boss`) |
| **`4023xxx`** | 新心愿祈福/匣子/限时累充 (36项)：<br>`40235`新心愿祈福 / `40236`新心愿匣子 / `40237`限时累充 | `40236`: `ActivityBottom3Window` (`ActivityHeFuTigerNewView`)<br>`40237`: `ActivityBottom3Window` (`DLCRechargeView`)<br>`40235`: `ActivityWindow` | `11102 / 11103` | 否 | `4023507`, `4023606`, `4023701` | `activityConfig` (`free`, `cost_1`/`cost_10`, `free_flip`, `label[1..10].award["101"]["1"]`) |
| **`4105xxx`** | 合成抽奖&弹窗周卡&七天连充 (37项)：<br>`41050`合成抽奖 / `41051`弹窗周卡 / `41052`节气周卡 / `41053`七天连充 | `41050`: `ActivityBottom3Window` (`ActQueqiaoView`)<br>`41051/41052`: `QIXI_ORDER_WINDOW` + `ActGashaponView`<br>`41053`: `ActivityBottom3Window` (`SevenDayRechargeView`) | `41050~41052` 走 **`11143/11144`**；`41053` 走 `11102/11103` | 否 | `4105013`, `main_id=4105101: 4105101`, `main_id=4105102: 4105102`, `4105210`, `4105300` | `activityConfig` + **`act41051XXConfig`** (`4105115_label1`, `4105172_label1..3`, `round`) |
| **`9001xxx`** | 新七天目标/星愿/战令/冲榜 (35项)：<br>`90010/90011`跨服冲榜 / `90012/90015`新七天目标 / `90013`星愿商城 / `90014`星愿寻宝 / `90016`成长战令 / `90017`新年登录战令 / `90018/90019`开服冲榜 | `90010/90011`: `JIERICZ_WINDOW`<br>`90012`: `ACTIVITY_TARGET_WINDOW`<br>`90013/90014`: `ActivityBottomWindow`<br>`90015/90016/90017`: `ActivityBottom3Window`<br>`90018/90019`: `ActivityWindow` (`KaiFuView`) | `90012~90015`, `90017~90019` 走 **`11143/11144`**；`90010/90011/90016` 走 `11102/11103` | 否 | `main_id=9001200: 9001201`<br>`main_id=9001500: 9001501`<br>`9001354`, `9001454`, `9001640`, `9001701`, `9001801`, `9001911` | `activityConfig` + **`act90012XXConfig`** (`9001201`等) + `activityLinkSkinConfig` (`activity_id` 重定向如 `9001701->8016401`) |
| **`ActAnniversaryConfig`** | `8999996` (2023周年庆主场景，内嵌 `main_id=8010014, act_id=[4098767]`) | `ANNIVERSARY2023_WINDOW` (`AnniversaryWindow`) | `11102 / 11103` | `activity_list` 含 `hide:1` | `8999996` -> `4098767` | `ActAnniversaryConfig["8999996"]` + `activityConfig["8999996"]` (`progress_private`, `maps`) |
| **`actMonopolyConfig` / `MonopolyConfig` / `Monopoly2Config`** | 大富翁：`8016113` (`actMonopolyConfig`)、`8240002/8240009` (`ACT_MONOPOLY_WINDOW`: `ActMonopolyWindow`) | `ActMonopolyWindow`（`ActMonopolyAchieveView`, `ActMonopolyPropItem` 等） | `11102 / 11103` | `activity_list` `8240002` 含 `hide:1`，`8240009` 常驻 | `main_id=8240009` + 配套活动（以 `open_main_act_list` 下发为准） | `actMonopolyConfig["8016113"]`、`MonopolyConfig`、`Monopoly2Config` |
| **`ReturnSelfConfig`** | 伙伴归真培养系统（非活动页签） | 伙伴培养页签 `onPartnerGuizhen` | **`10292 / 30292`** | 非活动 | 伙伴培养直接触发（非 `11101`） | `ReturnSelfConfig["config"]` / `["exp"]`（`partner_handlers.py` 已接入） |

---

## 四、分角色精确修改清单

### 4.1 `@backend-welfare`（`mockserver/handlers/mail_welfare_handlers.py` + 单测）
1. **打通 `11143 / 11144`（`L1648-1773`）**：废弃固定 `count/state/num` 与原样回显 `req_infos` 桩逻辑；对所有 `activityLinkSkinConfig` 命中活动，统一路由至通用活动状态机（与 `world_init_handlers.py` 共享按 `activityConfig` + `activityLinkSkinConfig.activity_config` / `act{prefix}XXConfig` 的解析与发奖，返回 `31143` / `31144`）。
2. **修正 `11145`（`L1776-1818`）**：`Req_Manghe_Post` 提交收货信息**不要下发 `31145`**（客户端 `31145` 会误拉起 `AlertTeHuiGiftView` 查 `item_label[200000003]` 崩溃），仅在首填时推 `50003`（或留空）。
3. **修正 `11114 / 11134 / 11135`（`L1925-2015`）**：分离“提交答卷（`11114` 置 `award=1` 可领，不重复直接发钻）”与“领奖（`11135` 发奖并将 `11134.award` 置 `2`、回 `31135 state=2`）”。
4. **补充 `test_official_2026_activity_wave5.py`**：覆盖 `11106~11150` 关键回包结构断言（重点 `31122/31123` `timegift_item`、`31124` 剩余天数、`31126` `#` 分隔、`31138/31139` 4段 `key` 与 5列 `team_info`、`31147` 初始 `award=-1` 与 0-based `idx`、`31143/31144` 真实 `infos`）。

### 4.2 `@backend-core`（`mockserver/handlers/world_init_handlers.py` + `recruit_handlers.py`）
1. **`world_init_handlers.py` Wave 5 协议修正**：
   - **`11122 / 11123`（`L4819-4871`）**：`time_arr` 的 `key` 必须来自 `activityConfig["timegift_item"]` 的道具 CID，格式 `"{vipMin}_{vipMax}_{times}"`（或 `"{vip}_{times}"`）；`31123` 的 `infos[0].value` 同步返回该格式字符串，使 `setGiftLimitTime` / `updateGiftLimitTime` 不报 `undefined`。
   - **`11124 / 11125`（`L4874-4927`）**：`31124.left_time` 改为**天**（`int`，对照 `online_advance[str(main_id)].open_date_days`）；`11125` 改为读取 `online_advance[str(main_id)]["award"][str(day)]` 真实发奖（加 `get_activity_variant` 防护）。
   - **`11126`（`L4930-4943`）**：`31126.infos` 改为纯 `"#"` 分隔的活动 ID 串（与 `ActCalendarWindow.onUpdateData` `split("#")` 及 `reqCalendar(2, infos)` 对齐）。
   - **`11146 / 11147 / 11148`（`L4962-5142`）**：`11147(type=1)`、`11147` 拒绝分支与 `11148` 回包 **`award` 必须为 `-1`**；`11147(type=2)` 改为读取 `currencyConfig["lucky_turnplate"]`（`award`/`num`/`prob` 10格，过滤 `prob>0` 权重）并返回 **0-based `idx`**（不要 `idx+1`）。
   - **`11108 / 11109`（`L4560-4615`）**：校验 `group_award[k].people` 与 `high_award` 解锁状态。
   - **`11110`（`L4618-4627`）**：在状态中记录完成并同步 `31102.infos[0].value = "1"`。
   - **`11115~11117`（`L4653-4816`）**：`_build_jieriboss_back` `partners[].pros` 去除非数值 key `"status"`，与 `L4801` 对齐为 `"1001".."1004"`；`11116` 读取 `activityConfig`（经 `get_activity_variant`）。
2. **`recruit_handlers.py` Wave 5 协议修正**：
   - **`11138 / 11139`（`L943-1027`）**：`comments` 与 `slogan` 的 `key` 改为 **4 段** `"{id}_{idx}_{name}_{zanState}"`（`1`可赞/`0`已赞）；`31138` 与 `31139` 的 `team_info` 改为 **5 列** `"{id}_{votes}_{odds}_{voteState}_{awardState},..."`。
   - **`11128`（`L784-795`）**：`award_flag` 与 `11103` `DALAN_SHOWCLIENT_IDLIST` 领奖标记联动；`11130` 改为按 `gameComposeConfig` 真实 `reward_first`/`reward` 发奖。
3. **Wave 6 通用模板引擎建设（`world_init_handlers.py` + `mail_welfare_handlers.py` 协同）**：
   - 建设统一配置解析器 `_resolve_act_cfg_with_skin(act_id)`：先取 `config_loader.get_activity_variant(ac.get(str(act_id)) or {})`，再按 `activityLinkSkinConfig`（`activity_config`、`activity_id`）及 `act{floor(id/100)}XXConfig` 合并子配置（覆盖 `act90012XXConfig`、`act41051XXConfig`、`act40186XXConfig`、`Act4200101Config`、`Act8250001Config` 等）。
   - 为 §3.2 所列代表性活动按家族补齐 `open_main_act_list`（`11101`）与 `11102/11103` + `11143/11144` 模板分派（直购礼包组/限购商城组/累充目标组/战令组/许愿抽奖组/兑换商城组/PVE与游历冲榜组/周年庆与大富翁组），**严格排除** `4010100`/`4010300`/`4010800`/`4010900`/`4018500` 等占位空配置。

### 4.3 `@client-compat`（`mockserver/official_2026_compat.js`）
1. 在 #21 已落盘的 7 类 Wave 5 窗口事件过滤与判空守卫基础上，补充以下精确契约兼容检查：
   - **`ActCalendarWindow` / `ActivityCalendar*Window`**：确认 `removeEvents` 修复误调 `addEvent` 并对 `t.infos` 判空；若服务端发 `"#"` 分隔活动 ID 列表，兼容旧存档空串场景。
   - **`ZhuchuangPKView` / `ZhuchuangCommentItem`**：补充 `e.length >= 4` / `a.length >= 5` 守卫防止空数据或历史存档短串下标越界；**不改写服务端约定的 4 段/5 列主协议**。
   - **Wave 6 代表性窗口资源与 `activityLinkSkinConfig` / `Act*XXConfig` 核查**：重点检查 `90030~90034`、`30031~30039`、`80301~80309`、`40171~40179`、`40186~40189`、`41050~41053`、`90012~90019`、`8999996`、`8240009` 在 `URLManager` 的图集/特效 `resmap.json` 命中率与 `Act*View` `this.data` 空指针防护，在 #22 之后同步汇报。
