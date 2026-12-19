# 2026 官方活动协议与代码缺陷深度审计规范（Wave 3 + Wave 4）

> **依据来源（100% 实证，无推测）**：
> - `tools/gfsync/official_2026/config.data`（经 `mockserver/config_loader.py` 读取 2020 基础表 + 2026 官服叠加表）
> - `tools/gfsync/official_2026/client_main.min.js`、`tools/gfsync/official_2026/resmap.json`
> - 现网服务代码：`mockserver/handlers/world_init_handlers.py`、`mockserver/handlers/mail_welfare_handlers.py`、`mockserver/handlers/task_rank_handlers.py`、`mockserver/handlers/shop_bag_handlers.py`

---

## 一、Wave 3：限时运营主厅 10 大活动 (`main_id = 3000000`，`ActivityWindow`)

### 1.1 通用客户端与变体规则
- `ActivityWindow` 通过 `GameCache.ActivityCache.getActType(id)`（`<1e6` 时取 `100 * Math.floor(id / 100)`）分派子视图；且 `ActivityWindow` 仅读取未在 `activityConfig["hidden_iocn"]` 中的活动。
- **已知 2026 配置来源**：Wave 3 全部 10 项（`3000101`~`3001001`）均在 `official_2026/config.data` 中。其中 **`3000601`（周末福利）在 2026 `hidden_iocn` 中**；`3000101` 与 `3000301` 含 `server_default="server_tag_default"` 变体。

### 1.2 逐项协议与缺陷矩阵

| 活动ID | 名称 / 客户端类 | 2026 配置要点 | 11102 -> 31102 / 关联协议 | 11103 / 11002 与现网缺陷 |
|---|---|---|---|---|
| `3000101` | 升级有礼<br>`ActivityOpenView` + `ActivityOpenItem1` | `server_default="server_tag_default"`；`"1".."12"`（15~85级），含 `award_num`（全服限量 `5000..5`） | `state="1#<st>#<rem_num>_..."`<br>`ActivityOpenItem1` 读 `s[2]` 显示 `"还剩N份"` 且 `+s[2]<=0` 禁领 | `11103` `{key:"get", value:idx}` -> 返回完整 `state`。<br>**状态**：`world_init_handlers.py:2944-2953, 3968-3980` 已走 `get_activity_variant` 且对齐（`s[2]` 用静态 `award_num`，可按需扣减但不低于 1）。<br>**缺图**：`bj_30001011` 不在 2026 `resmap.json`。 |
| `3000201` | 限时兑换<br>`XianShiExchargeView` -> `ActivityShopWindow` | `shop_id=9101`（对应 `shopConfig` 12 条兑换项）、`drop=200000101`（九天神元）、`activity_drop_time=172800` | `11102 -> 31102`: `[{key:"shop", value:"<shop_left_sec>"}]`<br>点击兑换打开 `ACTIVITY_SHOP_WINDOW` 发 **`11405 {shop_id:"9101"}`** -> `31405`，购买发 `11402`/`11404` -> `31402` | **状态**：`world_init_handlers.py:2955-2956` 与 `shop_bag_handlers.py:865-895, 1340-1353` 已接通 `shop_id=9101` 真实表驱动扣道具与限购防负。<br>**建议**：校验挂机/快速战斗是否随活动开启掉落 `200000101`。 |
| `3000301` | 累计充值-RMB<br>`ActivityOpenView` + `ActivityOpenItem` | `server_default="server_tag_default"`；`"1".."10"`（50~5000元），`6..10` 含 `award_voucher` | `state="1#<st>#<total_rmb>_..."` | `11103` `{key:"get", value:idx}`。<br>**状态**：实际由 `build_paid_activity_infos` (`L2606`) 与 `_handle_11103` (`L3807`) 走 `_is_cumulative_recharge_act` 接管（`L2958` 为死代码），`11002` 会推 `31102`。<br>**缺图**：`bj_3000105` 不在 2026 `resmap.json`。 |
| `3000401` | 礼包抢购-RMB<br>`ActivityOpenView` + `ActivityOpenItem1` | 顶层 `open_lv=55, open_vip=1`，`label["1".."10"]` 含 `recharge_id=501..` | `state="1#<st>#<bought>_..."` (`st`: `1`=可买, `2`=已售完；`s[2]=bought` 用于显示 `bought/buy_time`) | 点击调 `SdkUtils.pay(recharge_id)` -> `11002`。<br>**缺陷**：`mail_welfare_handlers.py:770-778` 读 `ac.get("3000401")` 未走 `get_activity_variant()`；`world_init_handlers.py:2975` 仅读 `charge_bought[rc_id]` 未在 `11002` 直接 push `3000401` 之外做更细校验（`mail_welfare_handlers.py:941` 已将 `3000401` 放入 `matched_lim_packs` 推 `31102`）。 |
| `3000501` | 积天豪礼<br>`ActivityOpenView` + `ActivityOpenItem` | 顶层 `recharge_amount=6`、`label["1".."21"]`（1~21天） | `state="1#<st>#<qualifying_days>_..."` | 由 `build_paid_activity_infos` (`L2589`) 与 `L3790` 走 `_is_recharge_days_act` 接管（`L2980` 为死代码）；`mail_welfare_handlers.py:913` 记 `wf.recharge_days`。<br>**缺陷**：`mail_welfare_handlers.py:913` 未走 `get_activity_variant`；`player_state.py:2865` 跨日重置也直接读 `ac_day.get("3000501")`。<br>**缺图**：`bj_3000104` 不在 2026 `resmap.json`。 |
| `3000601` | 周末福利<br>`WeekWelfareView` | **2026 `hidden_iocn` 隐藏项**；`label` 键为 `"0"`(周日)、`"1"`(周一)、`"6"`(周六) | `state="0#<st>#1_1#<st>#1_6#<st>#1"` | `11103` 落入 `world_init_handlers.py:4240` 通用分支可领奖。<br>**缺图**：`hf_3000601` 不在 2026 `resmap.json`。 |
| `3000701`<br>`3000801`<br>`3000901` | 聚灵宝树<br>奇遇探险<br>神迹探宝<br>`ActivityListOrRankView` | `label` 含目标档位，`rank_num=100`、`mail_id`、`rank_award`；`3000801.target_type=47`，`3000901.target_type=60` | `11102 -> 31102`: `state="1#<st>#<prog>_..."`<br>**排行联动**：页签2调用 **`reqRankList(RANK_TYPE)`**：`3000701->7(DIANJIN)`、`3000801->8(PAIQIAN_MAN)`、`3000901->9(LUANDOU_ELITE)` | **严重排行缺陷**：`task_rank_handlers.py:693-755` (`_build_rank_entries`) 未分支处理 `rank_type in (7, 8, 9)`，全部回落到 `my_combat`/`r_pow`（战力）而非聚灵次数/奇遇次数/通关关数！<br>**缺图**：`bj_3000100`, `bj_3000101`, `bj_3000106` 不在 2026 `resmap.json`。 |
| `3001001` | 速战达人<br>*(2026客户端缺失分支)* | 2026 配置含 `target_type=60`（注意：文案为“累积快速通关”，`world_init_handlers.py:2911` 按 `44` 快速通关计进度，合理）、`label["1".."9"]`、`rank_award` | 服务端 `world_init_handlers.py:2999, 4026` 按 `state` 返回 | **严重客户端兼容缺陷**：`ActivityCache.getActType(3001001) = 3001000`，而 `client_main.min.js` `ActivityWindow.update` 的 `switch` **完全没有 `3001000` case**！打开 `3001001` 页签会导致 `this.contentView` 为 `null` 白屏。需 `@client-compat` 在 `official_2026_compat.js` 对 `ActivityWindow.prototype.update`（当 `t.id == 3001001` 且 `contentView` 为空时）按 `ActivityListOrRankView` / `ActivityOpenView` 兜底挂载！ |

---

## 二、Wave 4：主题限时活动、月度庆典与入口项 (`9910001` + `9920001` + `10004`)

> **2026 配置归属重要发现**：
> - `9010101`~`9010701`（7项蚩尤主题）与 `9011001`、`9011201`、`9011301`、`9012001`（4项庆典）均 **不在 `tools/gfsync/official_2026/config.data` 中**（`in26=False`，由 `config_loader` 从 2020 基础 `config.data` 合并保留）。
> - `9910001` 与 `9920001` 是 `11101` `open_list` 主城入口大类 `key`（无 `activityConfig` 行，2026 `resmap.json` 无 `/activityicon_v37/9910001.png` / `9920001.png`）。
> - `10004` 在 `client_main.min.js` 中同样是 **主城入口大类 `main_id`（打开 `ActivityKFBuyWindow1`）**，而非 `activityConfig` 子活动；`world_init_handlers.py:2321-2324` 误将其放在 `key=10000` 下且在 `L3259/L4146` 模拟了假活动响应。

### 2.1 主题限时 & 月度庆典逐项审计

| 活动ID | 名称 / 客户端类 | 2026(合并)配置要点 | 协议格式与关键交互 | 现网缺陷（服务端 & 资源） |
|---|---|---|---|---|
| `9010101` | 限时孵化-蚩尤UP<br>`ThemeRecruitView` | `cost_1=[203001001,1]`, `diamond_cost_1=[200000003,220]`, `cost_10`, `diamond_cost_10`, `mustbe_number=150`, `recruit_award={"30","50","150","300","450"}`, `fight_data_id=9010101` | `11102`: `awardPro`, `awardStep`, `upNum`, `freeTime`<br>`11103`: `recruit` (`"1"\|"10"` -> 追加 `result: cid#...`)、`getAward` (`"1"`)、**`showHero` (`"1"`)** | **缺陷**：① `world_init_handlers.py:3827` 未处理 `key == "showHero"`（战斗预览触发 `9010201` 任务3），点击试玩会误走里程碑领奖并报 `suc=0`！② `L3854` 保底上限固定 `50`，配置 `mustbe_number=150`。③ 缺图 `xszmsp_9010101` 与图标 `9010101`。 |
| `9010201` | 限时任务-斗士试炼<br>`ActivityOpenView` + `ActivityDouShiItem` | `label["1".."6"]`：`1` 每日登录；`2` 孵化；`3` 预览(`9000102`)；`4` 得蚩尤；**`5` 升蚩尤等级(`task_number=[100,145,165,185,205,255]`, `award=[6对]`)**；`6` 竞技 | `state="1#<st>#<prog>#<stage_idx>#<left_sec>_..."`<br>`ActivityDouShiItem` 取 `award[i[3]]` 与 `task_number[i[3]]`（`i[3]` 为 0-based 阶段索引！） | **严重缺陷**：① `world_init_handlers.py:3025` 硬编码 `stage_idx=0` 且 `L4036` 领取时直接把 `trow.get("award")` 全部 6 档一次发完并整条标 `2`，导致多阶段任务（如 `label["5"]`）无法按 `0->1->2->3->4->5` 逐阶段推进！② `L2868` `9000102` 无条件返回 `1` 未联动 `showHero`。③ 缺 `hf_9010201`/`xsrw_9010201`/图标 `9010201`。 |
| `9010301` | 斗士礼包<br>`ActivityGiftView` | `label["1".."7"]` 每日一档（`recharge_id=911`） | `state="<day_k>#<0可买\|1已买>#<bought>"` | `world_init_handlers.py:3030` 固定取 `"1"`，未按 `open_day` 取 `"1".."7"`；`mail_welfare_handlers.py:771` 未走 `get_activity_variant`。<br>**缺图**：`hf_9010301` 与图标 `9010301`。 |
| `9010401` | 限时商城-蚩尤主题<br>`ActivityOpenView` + `ActivityShopLimitItem` | `label["1".."4"]` (`recharge_id=901..904`, `limit=1/6/6/1`, `current_price`, `award`) | `state="1#<st>#<rem_count>_..."`<br>**注意：`ActivityShopLimitItem` L148 读 `r[2]` 为剩余可买次数（`0==r[2]` 即显示“已售完”并禁用购买！）** | **严重阻塞缺陷**：`world_init_handlers.py:2977` 把 `3000401` 与 `9010401` 混写，向 `9010401` 发送 `bought`（初始 `0`）到 `r[2]`，**导致 `9010401` 所有礼包初始即显示“已售完”且前端禁止点击购买**！`9010401` 必须发送 `rem = max(0, lim - bought)`！<br>**缺图**：`xssc_9010401` 与图标 `9010401`。 |
| `9010501` | 限时升星-终极高手<br>`ActivityOpenView` + `ActivityOpenItem1` | `label["1","2"]` (`task=23`, `task_number=1`, `code=12050409/12050410` 蚩尤9/10星) | `state="1#<st>#<prog>_2#<st>#<prog>"` | **缺陷**：`world_init_handlers.py:2823` 对 `tc==23` 统计任意 9 星异兽而非检查 `code`（蚩尤 9/10 星），`L4026` 正确拦截未达标。<br>**缺图**：`xssx_9010501` 与图标 `9010501`。 |
| `9010601` | 限时累充-蚩尤<br>`ActivityOpenView` + `ActivityOpenItem1` | `label["1".."8"]` (`target=50..`) | `state="1#<st>#<total_rmb>_..."` | 由 `build_paid_activity_infos` (`L2606`) 走 `_is_cumulative_recharge_act` 接管；`11002` 推 `31102`。<br>**缺图标**：`9010601`。 |
| `9010701` | 限时签到-蚩尤<br>`ActivityOpenView` + `ActivityOpenItem` | `label["1".."7"]` (`target=1..7`) | `state="1#<st>#<min(open_day,need)>_..."` | `world_init_handlers.py:3064-3072, 3996-4008` 对齐良好。<br>**缺图**：`xsqd_9010701` 与图标 `9010701`。 |
| `9011001` | 洪荒降世-豪华庆典<br>`ActivityOpenView` + `ActivityZhouMuItem` | `label["1".."9"]` (`task=31`, `task_number=15..` 赤金孵化积分) | `state="1#<st>#<prog>_..."` | `world_init_handlers.py:2830-2836` 计算逻辑齐备（需保证 `recruit_handlers` 与 `9010101` 抽卡会同步累积积分）；**2026 资源齐全 (`OK`)**。 |
| `9011201` | 星辰纵乐-观星日<br>`ActivityOpenView` + `ActivityZhouMuItem` | `label["1".."13"]` (`task=9011200`, `task_number=50..` 使用玄武星/转盘次数) | `state="1#<st>#<prog>_..."` | `world_init_handlers.py:2881-2888` 汇总转盘次数对齐；**2026 资源齐全 (`OK`)**。 |
| `9011301` | 战力狂澜-月度狂欢<br>`ActivityZhanLiTaskView` | `label["1".."9"]` (`task=9011301`, `task_number=5000..`), `rank_award` | `11102`: `state` + `power`（可选）；页签2调用 **`reqRankList(RANK_TYPE.COMBAT=5)`** | `task_rank_handlers.py` `rank_type=5` 走战力排行对齐；**2026 资源齐全 (`OK`)**。 |
| `9012001` | 限时累充-豪华庆典<br>`ActivityOpenView` + `ActivityOpenItem` | `label["1".."6"]` (`target=80..`) | `state="1#<st>#<total_rmb>_..."` | 由 `build_paid_activity_infos` (`L2606`) 走 `_is_cumulative_recharge_act` 接管；`11002` 推 `31102`；**2026 资源齐全 (`OK`)**。 |
| `9910001`<br>`9920001`<br>`10004` | 入口大类与配置缺失项 | 均不在 `activityConfig` 表中 | `9910001`/`9920001` 为 `open_list` 入口组 key；`10004` 在前端是主城大类入口 key（打开 `ActivityKFBuyWindow1`） | ① `world_init_handlers.py:2321-2324` 误把 `10004` 挂在 `10000` 下；② `L3259/L4146` 模拟假活动 `10004`；③ `9910001`/`9920001` 缺图标已在 `official_2026_compat.js:144` 兜底（若开放 `9010101..9010701` 需补图标兜底）。 |

---

## 三、各角色精确修改契约清单（Wave 3 + Wave 4）

1. **`@backend-core`**（`world_init_handlers.py` / `task_rank_handlers.py` / `player_state.py`）：
   - `world_init_handlers.py:2968-2978`：**拆分 `3000401` 与 `9010401`**：`3000401` 第3列保持 `bought`，**`9010401` 第3列必须返回剩余次数 `max(0, lim - bought)`**（否则客户端 `ActivityShopLimitItem` 全显示已售完禁买）。
   - `world_init_handlers.py:3018-3026, 4026-4042`：**修复 `9010201` 多阶段任务**：读取 `award` 阶段索引 `stage_idx`（如 `label["5"]` 6阶段），每次 `11103` 只发 `award[stage_idx]` 并递增阶段直到 `len(award)`；并在 `3827` 增加 `9010101` `key == "showHero"` 处理记录 `show_hero=1` 联动 `9010201` 任务3（`9000102`），`9010101` 保底读 `mustbe_number` (150)。
   - `world_init_handlers.py:3028-3036`：`9010301` 按 `open_day` 选择当前天键（不限于 `"1"`）。
   - `world_init_handlers.py:2321-2324, 3259, 4146`：清理/修正 `10004` 伪活动分组（若保留主城入口应按 `key=10004` 对齐 `ActivityKFBuyWindow1`，或移出伪 sub-act）。
   - `task_rank_handlers.py:693-755`（如在 scope 内或协同修改）：`_build_rank_entries` 为 `rank_type` `7` (`DIANJIN` 聚灵次数)、`8` (`PAIQIAN_MAN` 奇遇次数)、`9` (`LUANDOU_ELITE` 神迹关数) 补全真实计数排行，避免全回落成战力。
2. **`@backend-welfare`**（`mail_welfare_handlers.py` / 单测）：
   - `mail_welfare_handlers.py:770-778, 913`：`3000401/9010401/9010301` 与 `3000501` 改走 `config_loader.get_activity_variant()`。
   - 确认 `9010401` (`901..904`)、`9010301` (`911`)、`3000401` (`501..`) 直购扣限购、`props` 入包与 `PUSH 31102` 正确联动；为 Wave 3/4 补全协议单测（重点测 `3000201` `11405/11402`、`9010401` 剩余次数、`9010201` 多阶段领奖、`9010101` 抽卡与 `showHero`）。
3. **`@client-compat`**（`official_2026_compat.js`）：
   - **修复 `3001001`（速战达人）客户端缺分支**：`ActivityCache.getActType(3001001) == 3001000`，`ActivityWindow.update` 无该 case 导致白屏，需在 `official_2026_compat.js` 为 `3001001` 兜底挂载 `ActivityListOrRankView`（或 `ActivityOpenView`）。
   - **检查并补齐 Wave 3 & 4 缺图映射/兜底**：
     - Wave 3 `picture`/`title_picture`：`bj_3000100`, `bj_3000101`, `bj_3000104`, `bj_3000105`, `bj_3000106`, `bj_30001011`, `hf_3000601` 在 2026 `resmap.json` 缺失（核查本地 `httpres_shj` 是否存在，否则走有限兜底）。
     - Wave 4 `9010101`~`9010701` 全部 7 个活动图标及 `xszmsp_9010101`, `hf_9010201`, `xsrw_9010201`, `hf_9010301`, `xssc_9010401`, `xssx_9010501`, `xsqd_9010701` 均不在 2026 `resmap.json`（核查本地资源或告知 `@coordinator` 是否下线 2020 旧主题 `9010101~9010701` / 保留兜底）。
