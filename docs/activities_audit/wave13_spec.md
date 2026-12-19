# Wave 13 深度交互审计升级 & 二批 20 窗扩面规范

> 审计依据：`E:\com\山海经\tools\gfsync\verify_all_activities_e2e.py`（全量 3,511 行）、`E:\com\山海经\tools\gfsync\official_2026\client_main.min.js`、`mockserver/config_loader.py`、`mockserver/handlers/world_init_handlers.py`。

---

## 一、`verify_all_activities_e2e.py` Wave 8–12 浅测审计与交互补强清单

逐行审查 `tools/gfsync/verify_all_activities_e2e.py` 的 Wave 8（`L106-113`, `L2911-3067`）及 Wave 9A–12（`L114-232`, `L3068-3225`）后，确认以下具体浅测项与共同缺陷：

### A. Wave 9A–12 通用浅测通病（`L3068-3225`，共 102 项）
1. **盲点第一个可见控件并硬编码成功**：`L3099-3133` 按顺序寻找 `btnStart`..`btnGift`/`btn` 或 `grpView0`/`list0`，但列表中混入 `btnLeft`/`btnRight`/`btnLook`/`btnHelp`/`btnRank` 等**纯翻页/说明/排行展示按钮**；点中后等 `900ms` 便无条件返回 `interaction = {"ok": True, "cls": res["cls"], "kind": res["pt"]["kind"]}`（`L3224`）。
2. **零状态跃迁校验**：不比对点击前后 `GameCache.ActivityCache`（`infos` key/value）、`list.dataProvider`、货币（`RoleCache` 仙玉/金币）或背包（`BagCache`）变化。
3. **零协议与防重领断言**：不校验点击是否真实发出 `11103` / `11002` 并收到 `31103 suc==1`，也不校验免费档领完变为 `"2"` 后复点被正确拦截。

### B. 重点活动必须补强的真交互升级点（按批次分级改造）

| 批次 | `act_id` | 活动名 | 当前脚本行为（行号） | 缺陷类型 | Wave 13 交互补强要求 |
|---|---|---|---|---|---|
| Wave 8 | `4070064` | 逐鹿应援 (`ZHUCHUANG_WINDOW`) | `L2911-2951` 仅切 tab `0->2` 验证 `ZhuchuangPKView` 出现 | 未发交互协议 | 切到投票页点击投票/点赞按钮，校验 `11138/11139` 回包及票数/状态变化 |
| Wave 8 | `4500101` | 考古探秘 (`KAOGU_ENTER_WINDOW`) | `L2952-2977` 仅点第 0 区打开 `KAOGU_MATCH_LIST_WINDOW` | 未触发探索 | 进点位触发探索/领奖（`21704/21705`），校验疲劳/考古积分或背包记录变化 |
| Wave 8 | `10292` | 伙伴归真 (`PARTNER_INFO_PAGE`) | `L2978-3006` 点 `btnFanpu` 后仅断言 `bool(after)` | 未验数值变化 | 断言 `labVal.text` 或 `gz.info` 与点击前发生实质变化（或安全提示回弹） |
| Wave 8 | `11108` | 全民福利 (`QUANMINFULI_WINDOW`) | `L3007-3032` 点 `list[0]` 直接 `ok: True` | 未验状态变更 | 点击后读取 `win.list.dataProvider` / `RoleCache` 校验领奖状态从 `1->2` |
| Wave 8 | `9991111` | 问卷调研 (`WENJUAN_AWARD_WINDOW`) | `L3033-3050` 仅点 `btnShare` 开 `WENJUAN_WINDOW` | 未验领奖闭环 | 验证 `curState` 或领奖按钮点击后奖励状态/红点变化 |
| Wave 8 | `7140501` | 升星推送 (`ACT_UPSTAR_GIFT_WINDOW`) | `L3051-3067` 点 `btnBuy` 后直接 `ok: True` | 未验购买状态 | 断言调用充值/弹出支付提示后不崩溃且单页无异常 `conErr` |
| Wave 9a | `4017601` / `4105172` | 山海乐 / 幸运扭蛋 | `L3069` 落入通用单点分支 | 未验抽卡消耗/发奖 | 点击刮奖/扭蛋前记录抽奖次数或货币，点击后断言次数/奖励变化，二次无次数拦截 |
| Wave 9b | `4018801` / `4018901` | 迎春拼图 / 锦鲤红包 | `L3070` 落入通用单点分支 | 未验拼图/口令领奖 | 校验碎片/红包 `infos` 点击前后 `value` 跃迁与防重领 |
| Wave 10 | `4012202` / `4210202` | 红包雨 / 希腊基金 | `L3074` 落入通用单点分支 | 未验领取跃迁 | 点抢红包/基金领取按钮，断言 `infos` 已领标志从 `1->2` 与仙玉/道具增加 |
| Wave 11 | `3100301` / `3200001` | 天命宝库 / 寻宝赐福 | `L3075` 落入通用单点分支 | 未验赐福抽奖 | 点击单抽/领取后断言 `infos` 进度/次数增量 |
| Wave 11a | `9900110` / `7010201` / `8014704` | 终身卡 / 重逢战令 / 生日蛋糕 | `L3076` 落入通用单点分支 | 未验高价值核心态 | 触发领奖/一键领取后校验 `infos` 状态从 `"1"->"2"` 且再次点击不重复发奖 |
| Wave 11b | `4110101` / `5101101` / `4220201` / `4220301` / `8240401` | 古神遗迹 / 天工开物 / 神域之光 / 赛季礼包 / 7日签到 | `L3077-3079` 落入通用单点分支 | 未验核心玩法交互 | 必须屏蔽 `btnHelp`/`btnLook`/`btnLeft`/`btnRank` 优先级，点真实抽/签/领按钮并断言 `infos` / `list.dataProvider` 前后差异 |
| Wave 12 | `4500301` / `4500401` / `4500501` / `8800002` / `8900501` / `3001201` | 考古战令/商城/兑换 / QQ彩签 / 每次分享 / 装备成套 | `L3080-3082` 落入通用单点分支 | 新闭环未验跃迁 | 点战令 `btnOneKey`/商城免费档/兑换数量确认/分享领奖，断言 `infos` 状态由 `1->2` 或次数减 `1` |

> **通用升级落地建议（给 `@verifier`）**：将 `L3099-3133` 改为“动作按钮优先”（排除 `btnLeft`/`btnRight`/`btnLook`/`btnHelp`/`btnRank` 兜底后再用展示按钮），并在点击前后读取 `GameCache.ActivityCache.getActDataById(aid, main_id)` 快照或拦截 WS `31103` 回包，对支持领取/抽奖的活动强制断言 **状态字段变化或收到 `31103(suc=1)`**；仅纯充值/外跳窗允许只验弹窗与零报错。

---

## 二、Wave 13 新增 20 个特色 UI 活动扩面清单（选自 Wave 11B 未进 Playwright 池）

经校验：`wave11b_spec.md` 涉及 `127` 条真实 `activityConfig` ID，扣除 `WAVE_ACTIVITIES`（Waves 1–12 已覆 `170` 项）后尚余 **`98`** 条未独立进过 Playwright。剔除协调器初拟清单中已在 `11b` 测过的 `3000202`/`4013911`/`7140201` 3 项，重新精选 **20 个全新且具备独立/特色 UI 的活动**（经脚本实测全部 **`in_cfg=True` 且 `backend_ok=True`**）：

| # | `act_id` | 活动名 | `ModuleConst` 窗体 | 内部视图类 | 推荐挂载 `main_id` (`open_list`) | 开窗 `open_payload` | 真实交互验收重点 |
|---:|---:|---|---|---|---|---|---|
| 1 | `4097762` | 古韵贺岁-音韵贺岁 | `ACTIVITY_WINDOW` | `ActBlessView(ActBlessView2Skin)` | `9001200` (补子项) | `{mainId: 9001200, tabIdx: 4097762}` | 点击 `btnGet` 抽取/祈福并验 `infos` 变化 |
| 2 | `4090867` | 机甲之星 | `ACTIVITY_BOTTOM2_WINDOW` | `ActYuanshenOrderView` | `9001200` (补子项) | `{mainId: 9001200, tabIdx: 4090867}` | 验证档位列表渲染并点领免费战令档 |
| 3 | `6020101` | 元神投票 | `ACTIVITY_WINDOW` | `YuanShenVoteView` | `9001200` (补子项) | `{mainId: 9001200, tabIdx: 6020101}` | 验证底栏 `bottomTabBar` 切换与投票点击 |
| 4 | `7130201` | 百连盛典 | `ACTIVITY_BOTTOM2_WINDOW` | `ActBaiLianView` | `9001200` (补子项) | `{mainId: 9001200, tabIdx: 7130201}` | 验证百连领取按钮 `btnGet` 与状态跃迁 |
| 5 | `7160101` | 小浣熊活动预约 | `ACTIVITY_BOTTOM3_WINDOW` | `ActXHXOrderView` | `9001200` (补子项) | `{mainId: 9001200, tabIdx: 7160101}` | 切换 `eTabbar` 并点预约/邀请 `btnInvite` |
| 6 | `8014302` | 天格寻宝-五一 | `ACTIVITY_WINDOW` | `ActTianGeGetView` | `9001200` (补子项) | `{mainId: 9001200, tabIdx: 8014302}` | 点击 `btnRecruit1` 单抽，验格位更新 |
| 7 | `8017001` | 长卷万里 | `ACTIVITY_WANLI_WINDOW` | `ActivityWanliWindow` | `900000` (或 `8017001`) | `{id: 8017001, main_id: 900000}` | 验证长卷画轴渲染与 `btnGo` 交互 |
| 8 | `9000011` | 至尊首充 | `ZHIZUNRECHARGE_WINDOW` | `ZhiZunRechargeWindow` | `900000` (补子项) | `{id: 9000011, main_id: 900000}` | 切换 `eTabBar` 档位并验奖励组渲染 |
| 9 | `9000015` | 每日首充-飞升后 | `DAILY_RECHARGE_WINDOW` | `DailyRechargeWindow` | `900000` (补子项) | `{id: 9000015, main_id: 900000}` | 切换档位点 `btnGift` 验证礼包/领奖 |
| 10 | `9000032` | 超值首充-新 | `RECHARGE_WINDOW` | `RechargeWindow` | `900000` (补子项) | `{id: 9000032, main_id: 900000}` | 验证首充展示与 `btnBuy` 无报错响应 |
| 11 | `9000055` | 超值首充-新版 | `NEW_RECHARGE_WINDOW` | `NewRechargeWindow` | `900000` (补子项) | `{id: 9000055, main_id: 900000}` | 切换 `eTabDay` 1/2/3 日并点击领奖/购买 |
| 12 | `9000203` | 超值基金198-新 | `FULI_WINDOW` | `ChaoZhiFundSecView` | `9000200` (补子项) | `{id: 9000203, main_id: 9000200}` | 验列表与 `btnBuy`/免费领奖（注意 `open_list` 仅挂 `9000200`） |
| 13 | `9008001` | 涅槃归来(回流返利) | `XIANYU_REBATE_WINDOW` | `ActivityRebateWindow` | `900000` (补子项) | `{id: 9008001, main_id: 900000}` | 验 `ActivityRebateXianyuView` 返利档位与点击 |
| 14 | `9014001` | 幸运礼包 | `ACT_CHARGE_GIFT_WINDOW` | `ActChargeGiftWindow` | `900000` (补子项) | `{id: 9014001, main_id: 900000}` | 验证 `ordinary_eff`/`senior_eff` 与 `btnGet1` 点击 |
| 15 | `3300101` | 光暗神话 | `ACTIVITY_WINDOW` | `ActShangGuView` | `9001200` (补子项) | `{mainId: 9001200, tabIdx: 3300101}` | 验证左右神话入口 `btnLeft`/`btnRight` 状态与点击 |
| 16 | `5200101` | 神石天鉴 | `ACTIVITY_BOTTOM_WINDOW` | `ActStoneWishView` | `9001200` (补子项) | `{main_id: 9001200}` + `jump_tab` | 点击 `btnRecruit1` 鉴定并验证次数/结果 |
| 17 | `4310601` | 冥界目标 | `ACTIVITY_BOTTOM_WINDOW` | `MuBiaoTaskView` | `9001200` (补子项) | `{main_id: 9001200}` + `jump_tab` | 切页签并点击 `btn_get` 一键领取，验状态跃迁 |
| 18 | `3004501` | 领袖选举(异界战场) | `SHANHAI_XUANJU_WINDOW` | `ShanHaiLeaderActWindow` | `3004501` (或 `900000`) | `{id: 3004501, main_id: 3004501}` | 验证候选榜渲染与投票/查看交互 |
| 19 | `8240701` | 时空之门(周年预热) | `ACT_SPACE_TIME_DOOR_WINDOW` | `ActSpaceTimeDoorWindow` | `8240700` (或 `900000`) | `{id: 8240701, tabIdx: 8240701, main_id: 8240700}` | 验证 `btnGate`/`btnBigStele` 门碑渲染与点击 |
| 20 | `4108561` | 钓鱼冲刺-欢乐钓鱼 | `ACTIVITY_BOTTOM3_WINDOW` | `ActFishFastView` | `9001200` (补子项) | `{mainId: 9001200, tabIdx: 4108561}` | 验证冲刺榜 `eList` 渲染与 `btnAward` 弹窗交互 |

> 备选替补（如上述 `8240701`/`3004501` 缺特定静态底图/专属下发包可替换）：`8899996`（万界赛季合集入口，`ACT_WANJIE_ENTRANCE_WINDOW`，`{id: 8899996, main_id: 8899996}`）。

---

## 三、职责协同落地路径
1. **`@backend-core`**：按第二节在 `world_init_handlers.py` 的 `build_open_main_act_list_packets` 将上述 20 个新活动安全挂载到对应 `open_list`（优先复用 `9001200` / `900000` / `9000200` 以避免新增主城 HUD 入口导致 `boot` 特效加载 404）；对依赖 `open_main_info` 或特殊预包的 `3004501`/`8240701` 确认无额外前置拦截。
2. **`@verifier`**：① 先按第一节补强表升级 `verify_all_activities_e2e.py` 中 Wave 8–12 的动作按钮选择与前后状态跃迁校验；② 再将第二节 **20 窗** 加入 `--wave 13` 执行三层门禁验证并更新台账。
