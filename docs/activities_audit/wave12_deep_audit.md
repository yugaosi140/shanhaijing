# Wave 12 深度查漏审计 & E2E 扩面清单

> 数据源：`tools/gfsync/official_2026/config.data`（via `mockserver/config_loader.py`）、`tools/gfsync/official_2026/client_main.min.js`、`mockserver/handlers/world_init_handlers.py`、`mockserver/handlers/late_systems_handlers.py`、`mockserver/handlers/recruit_handlers.py`。

---

## 一、全量 `activityConfig` 覆盖率与 `remaining_none = 273` 逐桶清零核验

对 `activityConfig` 全表 **3,141** 条数字 Key 进行 `build_paid_activity_infos` + `build_limited_activity_infos` 扫描：
- **已覆盖**：**2,868** 条（**91.31%**）
- **未命中（`remaining_none`）**：**273** 条（**8.69%**）
- **入口表交叉集合**：
  - `activity_list`（694 个整数 ID）中落入 `remaining_none`：**64** 个
  - `activity_list2`（206 个整数 ID）中落入 `remaining_none`：**9** 个（`3001000, 3001100, 8016300, 8999991, 9000001, 9000014, 9050103, 9050201, 9050301`）
  - `activityLinkSkinConfig`（1,071 个整数 ID）中落入 `remaining_none`：**33** 个（含 `4500101/301/401/501`, `7140001..7140902`, `8015909`, `8016209`, `8241501..8241802`, `8250099`, `8899995`, `8899999`, `8900000`, `9050103..9050301`, `9900123`, `9900124`）
  - 全部外围入口缺失项均已落入下列 **9 个互斥分类（合计 273 条，无隐匿遗漏）**：

| # | 分类桶 | 条数 | 代表 ID / 区间 | 真实协议去向与处置建议 |
|---:|---|---:|---|---|
| 1 | **根活动开关** | 3 | `1000001`(开服)、`2000001`(合服)、`3000001`(运营) | 系统根开关，非 `11102` 页签，**无需处理** |
| 2 | **占位模板行** | 160 | `3004411..3004414`、`4010100..8016400` (`*-占位用` / `keys=['类型']` / `['类型 ']`) | 模板占位 ID，具体期数由已有实号承载（如 `8016300`→`8016301`），**无需处理** |
| 3 | **考古探秘子活动 (`4500xxx`)** | 4 | `4500101`(考古探秘)、`4500301`(考古战令)、`4500401`(考古商城)、`4500501`(兑换商城) | `4500101` 走独立 `217xx`（已由 `late_systems_handlers.py:1504-1790` 覆盖，底层 `4500702`）；**`4500301/4500401/4500501` 为实锤遗漏 `11102/11103` 页签（详见第二节 A）** |
| 4 | **微信/QQ小程序/转端/问卷** | 48 | `8800002`(QQ彩签)、`8800003`(QQ收藏)、`8900301/302`(微信收藏)、`8900401`(关注)、`8900501/901`(分享)、`8800301`(废弃红包池)、`8901300..8901312`(SDK转端)、`9991111..9991132`(问卷)、`8901501/502`(客服) | 其中 **`8800002`、`8800003`、`8900301/8900302`、`8900501`** 会真发 `11102/11103`（详见第二节 B）；其余为前端剪贴板/SDK 跳转/问卷/废弃池，**无需虚构** |
| 5 | **合集入口 / 外链跳转** | 9 | `8250099`(五周年入口)、`8899995/8899999/8900000`、`8999991`(周边)、`3001000/3001100`、`9000001`(玄武星)、`9000014`(版本预告) | `8899995/999/8900000` 为合集外壳（`world_init_handlers.py:6013, 10970` 已有相关入口）；`8250099` 走 `ACT_THE_THREE_KINGS_WINDOW#8250099#8250099` 可按周年入口壳复用；其余为跳转/历史表 |
| 6 | **静态公告 / 预热弹窗 / 结束版** | 18 | `6013001/6013002`(走 `common.reqFeiShengDay`)、`7140001..7140902`、`8015909`、`8016209`、`8019999`、`8230002`、`9900123/9900124` | 独立飞升协议或纯静态图文/跳转配置（`9900124` 含 `jump=FULI_WINDOW#990000#9900124` 及双倍倍率表），**非独立 `11102` 玩法** |
| 7 | **新山海共舞 (`linkSkin` 外壳)** | 8 | `8241501..8241802`（`open_main_info:[15,7]`，指向 `NewMonopolyConfig` / `Act4040100Config`） | `client_main.min.js` 无 `8241501..8241802` 硬编码引用；真实排行榜 `4040101` 由排行协议承载，**无需硬补** |
| 8 | **神器限定 / 升级升星推送 (`9050xxx`)** | 3 | `9050103`(超值限定皮肤壳→`9050101`)、`9050201`(等级推送礼包)、`9050301`(星级推送礼包) | **`9050201/9050301`** 对应 `ActUpgradeGiftWindow` / `ActUpStarGiftPushWindow` 且存在完整 `Act9050200Config`，列为 **P2 选修补充（第二节 C）** |
| 9 | **其它独立/静态单行** | 20 | `9900101`(签到，独立协议已覆盖)、`9022101`(限时孵化，已在 `recruit_handlers.py` 覆盖)、`6011511..6011811`/`8014602..607`(纯 `jump` 登录弹窗)、`8240098`/`8250098`/`8260098`(周年副本壳)、`9900107`/`9900201`/`9000712`/`8013901`/`8029999`/`8999997` | 已有独立协议处理或纯静态展示/公告 |
| — | **合计** | **273** | — | **仅剩少量 P1/P2 真 `11102/11103` 遗漏（见下节）** |

---

## 二、真遗漏活动精确协议契约（供 `@backend-core` / `@backend-welfare` 评估补齐）

### A. 考古探秘战令 / 商城 / 兑换（P1 实锤遗漏：`4500301`、`4500401`、`4500501`）
- **客户端证据**（`client_main.min.js` `BaseActivityWindow` 分支）：
  - `ACTID_TYPE.ACT_KAOGU_ORDER (4500300)` → `ActKaoGuOrderView`
  - `ACTID_TYPE.ACT_KAOGU_SHOP (4500400)` → `ActKaoGuShopView`
  - `ACTID_TYPE.ACT_KAOGU_CHANGE_SHOP (4500500)` → `ActKaoGuChangeShopView`
  - 三者均不走 `217xx`，而是发 **`11102` / `11103`**。
- **`31102` / `31103` 精确字段契约**：
  - `4500301`（`ActKaoGuOrderView`）：读取 `Config.getActTypeXXConfigkey(act_id, "act"+act_id+"_config" / "_rafterToken")`，解析 `infos`：
    - `key="lock"`：`value` 为 `"0"`/`"1"`/`"2"`/`"3"`（`1` 解锁高级，`2` 解锁至尊，`3` 全解锁）；
    - `key="exp"`：`value` 为当前战令等级整数串（如 `"1"`）；
    - `key="state"`：`StringUtils.strToArray(value)` 解析为 `[[档位id, free_state, pay1_state, pay2_state], ...]`（状态 `0`=未达成 / `1`=可领 / `2`=已领）；
    - `11103`：一键领取发 `[{key:"get_all", value:"1"}]`，单领按通用战令格式。
  - `4500401`（`ActKaoGuShopView`）：读取 `act"+act_id+"_mall"`，解析 `infos` 中 `key="state"`：`StringUtils.strToArray(value)` 为 `[[recharge_id, state(0/1/2), 剩余次数], ...]`。
  - `4500501`（`ActKaoGuChangeShopView`）：读取 `act"+act_id+"_exchange"`，解析 `infos[0].value`：`[[index, state, 剩余次数], ...]`。
- **实现前核对提醒**：当前 `config_loader` 中 `Act4500200Config` 存在且含 `act4500302_config` 等键，而 `Act4500100Config` 未在已载入表名中直接出现；`@backend-core` 补 `4500301/4500401/4500501` 前须先核查 `config.data` 中对应 `act4500301_*`/`act4500401_*`/`act4500501_*` 子表实际所在表名，确保索引零空指针。

### B. 微信 / QQ 端内收藏与分享小活动（P2 单页闭环：`8800002`、`8800003`、`8900301`、`8900302`、`8900501`）
- `8800002`（QQ彩签 `ColorTagView`）与 `8800003`（QQ收藏 `CollectGiftView`）：
  - 客户端固定发 `reqOpenActInfo(8800002 / 8800003, 900000)`；
  - 解析 `infos[0].value`：`"0"`（我要领取） / `"1"`（可领） / `"2"`（已领）；
  - 点击领奖发 `reqGetActAward(id, {key:"get", value:"1"}, 900000)`，派发 `activityConfig[id].award` 并置状态 `"2"`。
- `8900301` / `8900302`（微信收藏有礼 `WXShouChangView`）：
  - 解析 `infos` `key="state"`：`"0"`（未收藏）/ `"1"`（可领）/ `"2"`（已领）；
  - 客户端 `onClick`：当状态 `"0"` 时发 `{key:"task", value:"1"}` 应推进至 `"1"`；状态 `"1"` 时发 `{key:"get", value:"1"}` 发 `award` 并推进至 `"2"`。
- `8900501`（微信每次分享 `WeChatShareActView1`，`ACTID_TYPE.ACT_SHARE_SINGLE = 8900500`）：
  - 解析 `infos[0].value` 为当日已领次数 `"0".."limit"`；`11103` 领取后递增至 `config.limit`。

### C. 等级 / 星级推送礼包（P2 选修：`9050201`、`9050301`、`8250099`）
- `Act9050200Config` 包含 `act9050201_config/_content`（`ActUpgradeGiftWindow`）与 `act9050301_config/_content`（`ActUpStarGiftPushWindow`）。
- `ActUpgradeGiftWindow`（`9050201`）解析 `infos`：可选 `key="free"`（`"0"`/`"1"`）与 `key="{档位key}_{索引}_{expire_ts}[_{cid}]"` → `value="{state1}#{state2}#..."`。
- `8250099`（五周年庆合集入口）：与已实现的 `8240099`/`8260099` 同走 `ActTheThreeKingWindow`，`31102` 可复用周年入口 `infos=[{key:"red", value:"1"}]` 等契约。

---

## 三、Wave 12 E2E 扩面清单（Wave 11B P1/P2 18 个高价值独立功能窗口）

### 前置发现（`open_list` 挂载阻塞）
经扫描 `world_init_handlers.py:build_open_main_act_list_packets`，当前 `31101 open_list` 仅下发 **21** 个 `main_id`（`990000, 3000000, 3003001, 8030012, 4010011, 4105101, 8240009, 900000, 9000600, 9000200, 9910001, 9920001, 7140500, 4017000, 4018000, 9001200, 3200000, 3300010, 8020101, 9012199, 10000`）。
下列 18 个高价值窗口在服务端 **`11102/11103` 均已实测返回非空（`backend_ok=True`）且 `config.data` 存在配置（`in_cfg=True`）**，但其中 **15 个的 `main_id` / 子活动尚未挂载到 `open_list`**（部分依赖 `openActList[mainId]` / `getActList(mainId)` 的窗口若未挂载将直接找不到当前子活动 ID）。

### 18 个优先扩展 E2E 真窗清单（供 `@backend-core` 挂载与 `@verifier` 扩面）

| # | `ModuleConst` | 客户端窗口类 | 活动名 | `act_id` | `main_id` | 开窗传参 (`ModuleManager.instance.open`) | `open_list` 当前状态 |
|---:|---|---|---|---:|---:|---|---|
| 1 | `ACT_GAME_HUB_WINDOW` | `ActGameHubWindow` | 游戏圈引导 | `8999995` | `8999995` | `{id: 8999995, main_id: 8999995}` | 未挂（需挂 `8999995:[8999995]`） |
| 2 | `ACT_CAMP_VS_WINDOW` | `ActCampVsWindow` | 阵营积分对抗 | `8016501` | `8016500` | `{id: 8016501, main_id: 8016500}` | 未挂（需挂 `8016500:[8016501]`） |
| 3 | `ACT_THE_THREE_KINGS_WINDOW` | `ActTheThreeKingWindow` | 六周年庆合集(2026) | `8260099` | `8260099` | `{id: 8260099, main_id: 8260099}` | 未挂（需挂 `8260099:[8260099]`） |
| 4 | `ACT_THE_THREE_KINGS_WINDOW` | `ActTheThreeKingWindow` | 四周年庆合集(2024) | `8240099` | `8240099` | `{id: 8240099, main_id: 8240099}` | 未挂（需挂 `8240099:[8240099]`） |
| 5 | `ACTIVITY_TANBAO_WINDOW` | `ActivityTanBaoWindow` | 虚空秘藏(转盘) | `3300411` | `3300011` | `{id: 3300411, main_id: 3300011}` | **强依赖** `getActList(3300011)`，需挂 |
| 6 | `ACTIVITY_SHENDIAN_WINDOW` | `ActivityShenDianWindow` | 神殿战令 | `4220101` | `4220100` | `{act_id: 4220101, main_id: 4220100}` | 未挂（建议挂 `4220100:[4220101]`） |
| 7 | `ACTIVITY_BOTTOM_WINDOW` | `ActivityBottomWindow` | 神域之光(赛季寻宝) | `4220201` | `4220002` | `{id: 4220201, main_id: 4220002}` | **强依赖** `getActList(4220002)`，需挂 |
| 8 | `ACT_SNAPPERUP_WINDOW` | `ActSnapperUpWindow` | 跨服抢购 | `8016301` | `8016300` | `{id: 8016301, main_id: 8016300}` | **强依赖** `openActList[8016300]`，需挂 |
| 9 | `ACT_DAY_DISCOUNT_WINDOW` | `ActDayDiscountWindow` | 每日幸运福袋 | `4040080` | `4040080` | `{id: 4040080, main_id: 4040080}` | 未挂（建议挂 `4040080:[4040080]`） |
| 10 | `ACT_NEW_YEAR_REDBAG_WINDOW` | `ActNewYearRedBagWindow` | 锦鲤口令红包 | `4018901` | `4018900` | `{id: 4018901, main_id: 4018900}` | 未挂（建议挂 `4018900:[4018901]`） |
| 11 | `ACT_NEW_YEAR_BOOST` | `ActNewYearBoost` | 新春助力 | `8014001` | `8014001` | `{id: 8014001, main_id: 8014001}` | 未挂（建议挂 `8014001:[8014001]`） |
| 12 | `ACT_CRAZY_THOUSAND_WINDOW` | `ActCrazyThousandWindow` | 疯狂一千抽 | `7140201` | `7140200` | `{id: 7140201, main_id: 7140200}` | 未挂（建议挂 `7140200:[7140201]`） |
| 13 | `ACT_SHENGHUI_INVITE_WINDOW` | `ActShengHuiInviteWindow` | 盛会之约 | `7120001` | `7120001` | `{id: 7120001, main_id: 7120001}` | 未挂（建议挂 `7120001:[7120001]`） |
| 14 | `ACT_MONOPOLY_WINDOW` | `ActMonopolyWindow` | 山海共舞(大富翁) | `8240002` | `8240002` | `{id: 8240002, main_id: 8240002}` | 未挂（建议挂 `8240002:[8240002]`） |
| 15 | `ACT_DH_TREASURE_WINDOW` | `ActDHTreasureWindow` | 仙落凡尘 | `3004101` | `3004001` | `{id: 3004101, main_id: 3004001}` | 未挂（建议挂 `3004001:[3004101]`） |
| 16 | `ACT_BLESSING_WINDOW` | `ActBlessingWindow` | 异兽送福 | `4080062` | `900000` | `{id: 4080062, main_id: 900000}` | `900000` 已在 `open_list`，需补子项 `4080062` |
| 17 | `ACT_DEFINE_GIFT_WINDOW` | `ActDefineGiftWindow` | 装备成套(自选礼) | `3001201` | `900000` | `{id: 3001201, main_id: 900000}` | **强依赖** `getActList(900000)`，需补子项 `3001201` |
| 18 | `ACT_CHARGE_GIFT_WINDOW` | `ActChargeGiftWindow` | 超值首充 | `9000031` | `900000` | `{id: 9000031, main_id: 900000}` | `900000` 已在 `open_list`，需补子项 `9000031` |

> 可选加测（双主机类 `ActivityWindow` / `ActivityBottomWindow`）：
> - `ACTIVITY_WINDOW`：`{id: 8014101, main_id: 8090102}`（新集字挑落，需挂载 `8090102:[8014101]`）
> - `ACTIVITY_BOTTOM_WINDOW`：`{id: 8015709, main_id: 8015700}`（梅山试炼，需挂载 `8015700:[8015709]`）
