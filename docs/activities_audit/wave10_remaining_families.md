# Wave 10 剩余 71 个通用兜底前缀总盘点

> 依据 `mockserver/test_official_2026_activity_wave10_scan.py` `test_03` 同样本口径（全量 `activityConfig` **3,134** 条非占位行中：**1,712** 条走专用/通用真实解析，**1,422** 条命中 `[("day","7"), ("claimed","")]` 固定兜底，涉及 **71** 个万位前缀 `aid // 10000`）与 `tools/gfsync/official_2026/client_main.min.js`（`ACTID_TYPE` / `ModuleManager.pool` / `activity_list` / `activity_list2` / `activity_sort`）逐项交叉比对。

---

## 一、总体分类统计

| 分类 | 说明 | 覆盖前缀 / 条数规模 | 处理建议 |
|---|---|---|---|
| **A. 已纳入 Wave 8 / 9A / 9B / 9C 清单** | 本轮已出具规格并正在整改 | 见 `wave8_wave9a_spec.md`、`wave9b_wave9c_spec.md`（约 **48** 条核心 + 问卷 `999xxxx` 22 条 + 逐鹿 `4070064` + 考古 `4500101`） | 按既有规格落盘后即从兜底清单消除 |
| **B. 弹窗礼盒 / 单包直购类** | `popup_window` + `topup` / `recharge_id` 触发型直购礼盒（无复杂状态机） | **560 条**（`910xxxx`~`916xxxx` 521 条、`323xxxx` 20 条、`980xxxx` 10 条、`404xxxx` 8 条、`9700904` 1 条） | **1 条通用直购模板**（解析顶层 `topup`/`recharge_id` 返回 `num`/`state`）即可批量覆盖 |
| **C. 客户端实际可达的活动功能族（Wave 10 候选）** | 存在真实 `ACTID_TYPE`、`activity_list`/`sort` 入口或 `ModuleManager.pool` 窗口 | 含 47 个前缀共 **779 条**（扣除 4 个交叉前缀中已覆盖的 14 条后约 **765 条**，含 `300xxxx`~`330xxxx`、`401xxxx`~`432xxxx`、`500xxxx`~`520xxxx`、`601xxxx`~`603xxxx`、`701xxxx`~`750xxxx`、`801xxxx`~`826xxxx`、`8912113`、`900xxxx`~`905xxxx`、`9900001`、`9931001/004`） | 按玩法家族模板批量归并（如转盘/祈福/抽奖/战令/Boss/投资返利）或按活跃排期优先级逐批补齐 |
| **D. 平台渠道 / 小程序 / 占位根入口** | 微信/QQ 分享转端、`*00` 占位行、合集入口及 8 位特殊扩展 ID | **55 条**（`1000001`, `2000001`, `880xxxx` 3 条, `890xxxx` 38 条, `899xxxx` 5 条, `8899995/996/999` 3 条, `40145100`, `41048100/104`, `89021103`） | 保持无报错轻量兜底或返回单态开关，无需重度实现 |

---

## 二、71 个兜底前缀逐项审计表

### 1. 已由 Wave 8 / 9A / 9B / 9C 专项覆盖或走独立协议（8 组：4 个专属前缀 28 条 + 4 个交叉前缀中的 14 条）

| 万位前缀 | 兜底条数 | 客户端入口 / 协议 | 真实归属与备注 |
|---|---:|---|---|
| `4070000` | 1 | `ZHUCHUANG_WINDOW` (`4070064`) | 走独立协议 `11136~11142`（Wave 8） |
| `4500000` | 4 | `KAOGU_ENTER_WINDOW` (`4500101..4500401`) | 探秘走 `21701~21711`（Wave 8）；战令/商城走 `ACT_KAOGU_ORDER`/`SHOP` |
| `9990000` | 22 | `WENJUAN_AWARD_WINDOW#9991111..9991127` | 走独立协议 `11133~11135` + `11114`（Wave 8） |
| `4010000`（部分） | 157 中含 7 项 | `ActFormationGetView`/`ActivityStarGiftView`/`ActNewYearStartView`/`ActScrapeView`/`ActYouLiWindow`/`ActGreepExploreView`/`ActNewYearRedBagWindow` | `4017101`, `4017301`, `4017501`, `4017601`, `4017803`, `4018001`, `4018901` 已覆盖于 Wave 9A/9B |
| `4020000`（部分） | 30 中含 2 项 | `EliteRecruitNewView` / `ActivityHeFuTigerNewView` | `4023507`, `4023606` 已覆盖于 Wave 9B |
| `4100000`（部分） | 54 中含 1 项 | `ActQueqiaoView` (`4105013`) | `4105013` 已覆盖于 Wave 9A |
| `8030000` | 1 | `ActFatalityAltarView` (`8030615`) | 已覆盖于 Wave 9C |
| `9000000`（部分） | 112 中含 4 项 | `ActivityTargetWindow`/`ActWishXunbaoView`/`SkinGiftBuyWindow`/`YunYouChildView` | `9001299`, `9001454`, `9003101`, `9003401`（及同系 `90031xx/90034xx`）已覆盖于 Wave 9C |

---

### 2. 纯礼盒 / 弹窗直购类（11 个前缀，计 560 条）

> 共同特征：配置含 `popup_window` + `topup`（或单 `recharge_id`），用于等级、法阵、四海/八荒/神道/混沌/封魔试炼或商店触发限时弹窗。补足一条通用「顶层 `topup`/`recharge_id` 限购弹窗」分支即可统一支撑。

| 万位前缀 | 兜底条数 | 客户端 `ACTID_TYPE` / 窗口 | 核心字段 | 代表条目 |
|---|---:|---|---|---|
| `9100000` | 248 | `XIANGOU_GIFT_1/2` (`XianShiGiftView`) | `level`/`star`/`popup_window`/`topup`/`time` | `9100181:十八级成长礼盒` |
| `9110000` | 75 | 弹窗礼盒 | `dlc`/`item_id`/`jump_window`/`popup_window`/`topup` | `9110001:法阵礼盒1` |
| `9120000` | 39 | 弹窗礼盒 | `popup_window`/`topup`/`time` | `9120301:四海试炼豪礼1` |
| `9130000` | 39 | 弹窗礼盒 | `popup_window`/`topup`/`time` | `9130301:八荒试炼豪礼1` |
| `9140000` | 39 | 弹窗礼盒 | `popup_window`/`topup`/`time` | `9140301:神道试炼豪礼1` |
| `9150000` | 39 | 弹窗礼盒 | `popup_window`/`topup`/`time` | `9150301:混沌试炼豪礼1` |
| `9160000` | 42 | 弹窗礼盒 | `popup_window`/`topup`/`time` | `9161001:封魔试炼礼盒1` |
| `3230000` | 20 | `TIANJIGE_BUY` | `max_day`/`original_price`/`recharge_id` | `3230001..3230020:寻宝赐福-直购` |
| `9800000` | 10 | `LIMITGIFT_1..10` (`LimitGiftView`) | `later_days`/`time`/`recharge_id`/`popup_window` | `9800101..9801001:孵化~珍玉露礼包` |
| `4040000` | 8 | `ACT_DAY_DISCOUNT` (`SkinGiftBuyWindow`) | `recharge_id`/`reset_day`/`title_name` | `4040015..:特惠直购` |
| `9700000` | 1 | `ACT_TIMELIMIT_GIFT` (`ActTimeLimitGiftView`) | `popup_window`/`recharge_id`/`time` | `9700904:限时推送-敦煌豪礼` |

*(注：另 `4280000` 3 条含占位 `4280000` + `4280001/4280011` 与 `4320000` 1 条 `4320001` 均开 `SHENTONG_GIFT_WINDOW` (`ShenTongGiftWinow`)，亦属单 `recharge_id` 直购窗。)*

---

### 3. 客户端真实可达的剩余功能活动族（33 组功能族，覆盖 47 个前缀共 779 条）

> 在 `client_main.min.js` 中具备明确的 `ACTID_TYPE`、入口菜单或 `ModuleManager.pool` 窗口类（且窗口发起 `11102`/`11143` 或专属协议），适合 Wave 10 按“高活跃主入口 -> 同构视图批量模板”推进：

| 万位前缀 | 兜底条数 | 客户端窗口 / 视图类 | 玩法/功能族归纳 |
|---|---:|---|---|
| `3000000` | 99 | `ActivityXianMoWindow` (`ActivityXianMoCiFuView`), `ShanHaiLeaderActWindow`, `ActivityWindow` | 仙魔赐福（`3003501..3801/4300`）、山海秘宝（`3004411..4414`）、领袖选举（`3004501`）、周末许愿（`3001501`）、仙落凡尘（`3004101`） |
| `3100000` | 9 | `ActGuiFuShenGongWindow`, `ActTianMingBaokuWindow`, `ActivityWindow` (`ShenQiJiangFuView`) | 神器降福（`3100001`）、鬼斧神工（`3100101`）、天赐良机（`3100201`）、天命宝库/赐福（`3100301/801`） |
| `3200000` | 20 | `GetTreasureWindow` (`GETTREASURE_WINDOW#0#3`) | 天机阁寻宝赐福 1~20 期（`3200001..3200020`） |
| `3300000` | 4 | `TreasuresCifuWindow`, `ActShangGuView`, `ActXuKongView` | 珍宝赐福循环（`3300001`）、光暗神话（`3300101/102`） |
| `4010000`（余） | ~150 | `ActivityBottom3Window`, `ActivityRankWindow`, `ActivityJieRiBossWindow`, `RedRainWindow` | 含 `4012302..4012318` 跨服节日 Boss（17 条）、`4012202` 红包雨、`4019058` 钓鱼排行，以及大量历代换皮循环活动（心愿/抽奖/宝库/累充/掷骰/七夕/游园，含约 10 个 `*00` 占位） |
| `4020000`（余） | ~28 | `ActDrawCardView`, `ActivityXianYuPoolNewView`, `ZhouNianBoxView`, `ActShiLianWaterView` | `4020508` 凶兽治退、抽卡、仙玉池、箱子、心愿祈福变体 |
| `4080000` | 1 | `ActBlessingNewWindow` (`ACT_BLESSING_NEW_WINDOW`) | `4080101` 异兽送福（`sign_day`） |
| `4090000` | 17 | `ActLaoHuJiView`, `ActYuLanHuanShuView`, `ActYuanshenOrderView`, `ActJiJiaCiFuView` | 机甲赐福/老虎机/玉兰幻树/元神战令等节庆换皮 |
| `4100000`（余） | ~53 | `ActCalamityWindow`, `ActBlindBoxNewView`, `NewXianYuPoolView`, `ActLaoHuJiView` | `4100067` 灾厄来袭、`4100068` 小浣熊历险记、仙玉池/盲盒/箱子换皮 |
| `4110000` | 12 | `ActCalamityBossWindow`, `ActGreekGetView`, `GreekActCommonView`, `GreekActTeHuiView` | `4110068` 小浣熊宗族挑战、`4110101..` 古神遗迹（含 `*00` 占位） |
| `4200000` | 2 | `ActShenQiBossWindow` (`ACT_SHENQI_BOSS_WINDOW`) | `4200301` 神启挑战、`4200302` 庆典挑战 |
| `4210000` | 2 | `XilaFundWindow` (`ACT_XILA_JIJIN_WINDOW`) | `4210201` 古神基金、`4210202` 希腊基金 |
| `4220000` | 2 | `ActSaijiXunbaoView`, `GreekActCommonView` | `4220201` 神域之光、`4220301` 赛季礼包 |
| `4280000`/`4320000` | 4 | `ShenTongGiftWinow` (`SHENTONG_GIFT_WINDOW`) | `4280001` 古神首充、`4280011` 希腊异宝、`4320001` 冥界首充（+ `4280000` 占位） |
| `4290000` | 2 | `ArmbandNewView` / `ActivityPingTuView` | `4290100`/`4290200` 均为希腊活动「占位用」 |
| `4300000` | 1 | `GreekActMiBaoView` | `4300101` 万神宝库-众神秘宝 |
| `4310000` | 2 | `MuBiaoTaskView`, `NewYearTouziView` | `4310601` 冥界目标、`4310701` 充值返利 |
| `5000000`~`5200000` | 4 | `EliteRecruitView`, `ActivityHeFuTigerView`, `ActFormationWishGetView`, `ActStoneWishView` | `5000101/301` 通用祈福匣子、`5101101` 天工开物、`5200101` 神石天鉴 |
| `6010000`~`6030000` | 24 | `GreekFeiShengNoticeWindow`, `FeiSheng*View`, `YuanShenVote*View`, `RedRainWindow` | 飞升返利/战令/签到/预告（21 条）、元神投票/领奖（2 条）、`6030001` 红包雨 |
| `7010000` | 5 | `ShanHaiOrderWindow`, `FengShenGiftNew2View`, `ActivityOpenView` | 回流战令（含 2 条占位 `*00`） |
| `7120000`~`7170000` | 24 | `ActShengHuiInviteWindow`, `ActCrazyThousandWindow`, `ActYureTipWindow`, `ActNeZhaWindow`, `ActXHXSigninWindow`, `ActOneTwelveGift` 等 | `7120001` 盛会之约、`713xxxx` 庆典百连/锦绣（6 条）、`714xxxx` 福利总览/千抽/怀旧服/哪吒（13 条，含已于 Wave 8 处理的 `7140501~7140505`）、`715xxxx` 1元礼包/玉龙瑰宝、`7160101` 预约、`7170001` 浣熊迎新 |
| `7500000` | 1 | `ActivityBottom3Window` (`ZhuluMainView`) | `7500101` 逐鹿之战（独立 `16500~16506` 协议） |
| `8010000` | 101 | `ActivityWanliWindow`, `ActCampVsWindow`, `ActCountView`, `ActShenqiTeHuiView`, `ActNewYearBoost`, `AnniversaryWindow`, `ActSnapperUpWindow`, `ShanHaiOrderWindow` 等 | 历年大型运营/周年活动池（集字、秘林、长卷万里 `8017001`、阵营对抗 `8016501`、跨服抢购 `8016300`、生日蛋糕 `8014704`、新春助力等） |
| `8020000` | 3 | `ActCardGameWindow` | `8020101` 寻兽匣翻牌、`8020401` 灵兽匣排行、`8029999` 神魔战纪 |
| `8090000` | 1 | `ActYuanShenPreheatWindow` | `8091001` 元神预热-曜赫神威 |
| `8230000` | 3 | `ActHuiLiuXGTipsWindow`, `HuiLiuTipsWindow`, `ActHuiLiuSigianView` | 回流弹窗与仙玉返还 |
| `8240000`~`8260000` | 23 | `ActGanXieRankSingleWindow`, `ActBowlView`, `ActMiaoBiDQView` 等 | 四/五/六周年庆合集入口与子玩法 |
| `8910000` | 1 | `ActShenmoRecruitView` | `8912113` 祈福寻宝-赤子之心 |
| `9000000`（余） | ~108 | `FulIWindow`, `DailyRechargeWindow`, `NewRecharge*Window`, `ZhiZunRecharge*Window`, `VersionPreviewWindow`, `ChristmasCityWindow`, `ElkGirlWindow`, `ShenTongGiftWinow`, `ZhenBaoGiftWinow`, `ActShenMoDaoWindow`, `ActivityKFBuyWindow1`, `ActivityRebateWindow` | 含部分已在其他接口处理的常规窗口（每日首充 `9000003`、至尊首充 `9000011`、版本预告 `9000014`、超值基金 `9000201`），以及 `9003104..` 主城/麋鹿/神通/珍宝直购（同 `9003101` 通用单包支线可一并覆盖）、`9008001` 涅槃返利、`9009001/9009002` 双11折扣/特惠 |
| `9010000`~`9030000` | 45 | `NewRechargeCZWindow`/`CZ2Window`, `ActLuckSommonWindow`, `ActChargeGiftWindow`, `ThemeRecruitView`/`View2`, `ZhaoHuanWindow` | `9012101..` 31 条 UP 招募池（走 `10601/10602` 或招募窗）、`9012199` 结缘召唤、`9014001` 幸运礼包、首充/孵化专题变体 |
| `9050000` | 3 | `ActDefineGiftWindow`, `ActUpgradeGiftWindow` | `9050103` 限定礼包、`9050201` 等级推送、`9050301` 星级推送 |
| `9900000` | 8 | `ActDHTreasureWindow` (`9900001`) + 渠道福利 | `9900001` 敦煌寻宝（其余为福利大厅渠道/每日礼包变体） |
| `9930000` | 2 | `ChengZhangTaskWindow` (`TIANXUAN_ACT_WINDOW`) | `9931001` / `9931004` 天选成长 |

---

### 4. 平台渠道 / 小程序 / 占位根入口 / 特殊扩展 ID（9 个前缀）

| 万位前缀 | 兜底条数 | 客户端归属 | 处理说明 |
|---|---:|---|---|
| `1000000` | 1 | 无（`1000001:开服用活动`） | 总控占位行 |
| `2000000` | 1 | 无（`2000001:合服活动`） | 总控占位行 |
| `8800000` | 3 | QQ 小程序（`CollectGiftView`, `ActRedBagWindow`） | `8800002/003` 彩签收藏、`8800301` 红包池 |
| `8900000` | 38 | 微信小程序/转端/客服（`WeChatShareActView1`, `ShowClient*Window`, `SuperVipWindow`, `ActThe3KingWindow`） | 仅渠道分享/转端领奖与 `8900000` 合集入口 |
| `8990000` | 5 | `LiveWindow`, `ActivityGameHubWindow`, `ActGameHubWindow` | `8990001` 直播、`8999991` 周边、`8999993` 观影阁广告、`8999995` 游戏圈、`8999998` 官方福利 |
| `8890000` | 3 | 无独立视图（`ACT_THE_THREE_KING` 合集配置） | `8899995/996/999` 合集入口 |
| `40140000` | 1 | `ActivityQixiView` (`ACTID_QIXI`) | `40145100:CSGO祈愿-辞旧迎新`（8 位扩展 ID，无菜单入口） |
| `41040000` | 2 | `ZhouNianBoxView` (`OPEN_BOX_QIUYE_4`) | `41048100/41048104` 活跃掉落扩展 ID |
| `89020000` | 1 | `ActShenmoRecruitView` (`ACT_SHENMO_QIFU`) | `89021103:祈福寻宝-元宵祈福`（8 位扩展 ID） |

---

## 三、Wave 10 收敛建议（收益最大化顺序）

1. **优先批量模板覆盖（一次消灭 ~630+ 条）**：
   - **模板 1（通用直购弹窗 / 皮肤礼包）**：匹配含顶层 `recharge_id` 或 `topup` 且非多档列表的条目，一次性覆盖 `910xxxx`~`916xxxx`（521）、`323xxxx`（20）、`980xxxx`（10）、`404xxxx`（8）、`9700904`（1）、`90031xx`（62）、`428xxxx`/`4320001`（4）等，合计 **620+ 条**；
   - **模板 2（节日 Boss / 寻宝抽奖 / 仙玉池通用支线）**：匹配 `cost_1`+`award_prob`/`big_prize` 或 `combat_id`+`ranking_days`（`4012302..18` 等）。
2. **随后按客户端主入口优先级**：仅补齐玩家常规主界面与当前运营入口可直接点开的活动（如 `3003501~3004301` 仙魔赐福、`3100001~3100801` 鬼斧神工/天命宝库、`3200001` 寻宝赐福、`4080101` 异兽送福、`4200301`~`4310701` 希腊/冥界专题、`7120001`~`7170001` 庆典/千抽/哪吒、`9931001` 天选成长）。
3. **非目标项保留兜底**：渠道分享/转端（`880xxxx`/`890xxxx`/`899xxxx`）、占位行（`*00`, `1000001`, `2000001`）、8 位扩展变体保持 `[("day","7"), ("claimed","")]` 零异常兜底即可。
