# Wave 6 子表逐字段契约、`11136~11142` / `10292` / `21701~21711` 深度审计规范

> 依据源码：`tools/gfsync/official_2026/client_main.min.js`、`tools/gfsync/official_2026/config.data`（经 `mockserver/config_loader.py`）、`client/resource/proto/{proto_7e2aef26.proto, proto_86e0e50b.json}`（经 `mockserver/proto_schema.py`），以及 `mockserver/handlers/{recruit_handlers.py, partner_handlers.py, late_systems_handlers.py, mail_welfare_handlers.py}` 实测行号。

---

## 一、`recruit_handlers.py`（`11136~11142` 逐鹿/主创应援）与 `BrawlConfig`

### 1.1 配置表 `BrawlConfig`（注意大小写为 `BrawlConfig`）
实测 `config_loader.get_table("BrawlConfig")` 含 6 张子表：
1. `ranks`（8 支战队）：`{id, name, icon, team_ary: int[]}`（示例 `'85': {'id': 85, 'name': '小九大漂亮队', 'icon': '9101', 'team_ary': [0, 8, 16]}`）。
2. `team_ary`（24 组阵容）：`{id, camp: int[], rray: int, artifact: int[], couples: int, guard_beast: int}`。
3. `camp`（120 个伙伴节点）：`{id, camp_id, skin, lv, break, rray}`（`ZhuchuangInfoView.updatePartner` 按 `rray` 槽位 `1..9` 摆放，构造 `PartnerVO`）。
4. `artifact`（3 项）：`{id, lv}`。
5. `couples`（3 项）：`{id, lv, shenghua, tupo}`。
6. `guard_beast`（1 项）：`{id, lv, stage}`。

### 1.2 协议字段与 `recruit_handlers.py:L881-1061` 逐行缺陷
| 协议号 | C2S -> S2C 结构 | 客户端解析行为（`client_main.min.js`） | `recruit_handlers.py` 现状与必须修复点 |
|---|---|---|---|
| `11136 -> 31136` | `{act_id, main_id}` -> `{main_id, act_id, left_time, team_info: Key_Value_String[]}` | `ZhuchuangVoteView` 遍历 `team_info`（每队 `key=team_id`, `value` 含票数/赔率/状态） | `L891-913`: `team_info` 当前为 `[("1","100"), ("2","80")]`，应按 `BrawlConfig["ranks"]` 队列及当前票数返回。 |
| `11137 -> 31137` | `{act_id, main_id}` -> `{act_id, main_id, match: TianDao_Fight_Zu}` | `ZhuchuangMatchView` + `ZhuchuangMatchItem` 读取 `match.tensa` / `tensb` / `tensc`；每项 `{leftmes, rigthmes, fightId, suc}`（`suc`: `1`左胜、`2`右胜、`-1`未决），且 `tensa[0..3]` 会自动拼接半决赛 `n, s` | `L916-940`: `tensa`/`tensb` 仅各给 1 条且未校验 `ranks` 队名；建议按 `BrawlConfig["ranks"]` 队名补齐 4 场 `tensa` 与对应 `fightId`。 |
| `11138 -> 31138` | `{act_id, main_id}` -> `{act_id, main_id, slogan[], comments[], count, team_info(str), vs_id, left_timer, suc}` | 🔴 1) `ZhuchuangCommentItem` / `ZhuchuangSloganItem` 对 `key` 执行 **`key.split("_")`**：`e[2]` 为发布者/队名，`e[3]` 为可赞标记（`"1"`可赞/`"0"`已赞），点击点赞发 `reqZhuchuangZan(e[0]+"_"+e[1])`。<br>🔴 2) `ZhuchuangPKView` 对 `team_info` 执行 **`StringUtils.strToArray(t.team_info)`**：取 `a[3]`（`"1"`可投/`"2"|"3"`已投）与 `a[4]`（`"1"`可领奖）。 | **严重缺陷**：<br>1) `L952`/`L965`/`L1013` `key` 仅 1 段（`"1"`），导致 `e[2]` 为 `undefined`、点赞永远失效；必须改为 **4 段** `"{type}_{idx}_{name}_{zanState}"`。<br>2) `L955`/`L989` `team_info` 仅 2 列（`"1_100,2_80"`），导致 `a[3]` 为 `undefined` 按钮全灰；必须改为 **5 列** `"{team_id}_{votes}_{odds}_{voteState}_{awardState},..."`。 |
| `11139 -> 31139` | `{main_id, act_id, team_id, type, cost_id}` -> `{main_id, act_id, team_info(str)}` | `ZhuchuangPKView` 更新 `team_info` | `L978-1001`: 未扣减 `cost_id` 对应下注消耗，且回包 `team_info` 同样缺少 5 列字段。 |
| `11140 -> 31140` | `{msg}` -> `{comments[], success}` | 更新评论列表 | `L1004-1027`: 新增评论 `key` 同步改为 4 段格式。 |
| `11141 -> 31141` | `{info}` -> `{info}` | 切换对应条目赞状态 | `L1030-1040`: 解析 `info` (`"{type}_{idx}"`) 后应把内存态该条 `zanState` 置 `"0"`，否则刷新后复原。 |
| `11142` (无 S2C) | `{act_id, main_id}` -> `50003` | `ZhuchuangPKView` 点击领奖发 `11142` | `L1043-1061`: 当前固定发 `200000003x150` + `203000002x2`，未绑定投注记录与赔率。 |

---

## 二、`ReturnSelfConfig`（伙伴归真系统，`10292 / 30292`）

- **所属文件与行号**：`mockserver/handlers/partner_handlers.py:L3638-3730`（非 `11101` 活动页签，属伙伴常驻培养页签）。
- **配置表 `ReturnSelfConfig` 完整结构**：
  - `ReturnSelfConfig["config"]`：
    - 开启门槛：`open_qualification` (`17`)、`open_star` (`18`)
    - `type=1` 抱元消耗：`baoyuan_cost` (`1`，消耗本体数/道具)
    - `type=2` 返璞：`fanpu_cost` (`10`)、`fanpu_range` (`[10, 20, 30]`)、`fanpu_prob` (`[75, 20, 5]`)
    - `type=3` 守一 / 批量：`shouyi_dec`、`shouyi_must`、`shouyi_limit`、`shouyi_type`、`general_cost`（按资质/星级映射单只经验值，如 `{'17': {'16': 25, ...}}`）、`limit` (`100`)、`max` (`51200`)、`ht_dec`、`ht_judge`、`dec`
  - `ReturnSelfConfig["exp"]`（5120 档，每 10 点经验一档 `'10'..'51200'`）：`{id: int, ratio: {'1001': float, '1002': float, '1003': float, '1004': float}}`（基础属性百分比加成）。
- **协议与 `partner_handlers.py` 差距**：
  - C2S `10292 {type: int32, partner: string(uid), cost_partner?: string}` -> S2C `30292 {type, partner, total_exp, day_exp, add_exp}`。
  - `type=0` 查询；`type=1/2` 单只消耗（`cost_partner` 为本体 UID）；`type=3` 批量消耗（`cost_partner` 为 `"_"` 拼接的 UID 列表，客户端 `PartnerGuizhenChooseView` 发送 `this.chooseList.join("_")`）。
  - **缺陷（`L3683, L3703`）**：当前无论 `type=1/2/3` 全部硬编码 `add_exp = 100` 且未校验 `max` (`51200`) / `ReturnSelfConfig["config"].general_cost` / `fanpu_range` 与 `fanpu_prob`，属性重算 `_recompute_all_with_talents` 需确认已叠加 `ReturnSelfConfig["exp"]` 档位的 `ratio`。

---

## 三、考古探秘（`Act4500200Config`，`21701~21711`）vs 异兽对对碰（`Act4501000Config`，`11143/11144`）

### 3.1 `Act4500200Config`（考古探秘：`4500702` 主玩法 + `4500202~4500602` 配套页签）
- **所属处理器**：`mockserver/handlers/late_systems_handlers.py:L1537-1642`（主玩法协议 `21701~21711` / `41701~41707`）。
- **配置表字段完整结构**：
  - `config`: `{activity_id: 4500702}`
  - `act4500702_config`: `{'location': {'1': [0, 'bj_450070201'], ...}}`（24 项地点/背景）
  - `act4500702_shovel`: `{shovel_cid: {id, name, shovel_exp, boom: [0.3, 2], boom_fold: int[], boom_prob: int[], shovel_lv, venue_prob_1}}`
  - `act4500702_prob` & `act4500702_perfect`: 按场地 `1/2` 索引，内含各古宝 `cid`（`17530100..`）在 `lv_1..lv_40` 的掉落权重及 `perfect_1..` 区间
  - `act4500702_level`: `{1..40: {id, name, quality, exp}}`
  - `act4500702_task`: `{1..22: {id, task, target, dec, award_1..6, link}}`
  - **配套子活动**（均走 `11143/11144`，经 `activityLinkSkinConfig`）：
    - `act4500202_ranking`: `{1..17: {cid, ranking:[l,r], limit, reward_1..}}`（排行）
    - `act4500302_config` + `act4500302_rafterToken`: 战令 `{id, exp, free_award, pay_award_1, pay_award_2}`
    - `act4500402_config` + `act4500402_mall`: 商城 `{id, order}`
    - `act4500502_config` + `act4500502_exchange`: 兑换 `{id, name, cost, award, limit}`
    - `act4500602_config` + `act4500602_label`: 任务 `{id, dec, task, target, award, jump}`
- **服务端差距（`late_systems_handlers.py:L1537-1642`）**：
  - `21701, 21702, 21704, 21705, 21706, 21707, 21709` 已注册；**缺失 `21708` (`Req_Occupy` -> `41704`)、`21710` (`Req_Challenge`)、`21711` (`Req_Match_List`)**。
  - `L1586-1605` `_handle_21705`（派遣/挖掘）直接发硬编码 `[[200000002, 5000]]` 与固定 `code=175000100`，未消耗 `shovel` 道具并按 `act4500702_shovel` / `act4500702_prob` 计算经验与古宝。

### 3.2 `Act4501000Config`（`4501001` / `4501002` 异兽对对碰 `ACTID_TYPE.ACT_TURTLES_COLLIDE`）
- **注意**：`Act4501000Config` **不走 `21701~21707`**！客户端在 `ActivityBottom3Window` 中渲染 `ActYSDDPView`，走 **`11143 / 11144`**（命中 `activityLinkSkinConfig`）。
- **子表字段**：
  - `act4501001_config`（及 `4501002`）：`{picture, icon_id, exchange, exchangenum:[min,max], exchangeran:[min,max], lucky, satisfy, triple, collision, empty, explain, rare_animals, jump, rankEmail, speed, rank_link, rank_jump}`
  - `act4501001_rare`（50 档）：`{id, rou:[min,max], num, rare: int[], weight: int[], rew, rewnum}`
  - `act4501001_spe`（20 档）：`{id, spe, icon, rewardlist_101..201, numlist_101..201, weight_101..201}`
  - `act4501001_show`（6 档 `101..`）：`{id, showreward, shownum, showwei}`

---

## 四、Wave 6 代表活动全部关联子表逐字段格式与服务端落位

| 所属家族 / 代表活动 | 子表名称（`config_loader`） | 完整键结构与核心字段 | 当前服务端落位与状态 |
|---|---|---|---|
| **仙魔宝窟** (`30031xx`/`30051xx`) | `xmxbckConfig` | `bkck[theme_key]` (`xs_001` 等 51 主题)：`{picture, effect1, effect2, effect3, cost_1, diamond_cost_1, cost_10, diamond_cost_10, show_icon, prob_show, show_effect, broadcast, pool:{item, probability}, guaranteed_times, guaranteed_award, guaranteed_pool}` | 需由 `world_init_handlers.py`（`11102/11103`）按 `xmxbckConfig.bkck[theme]` 抽取并可推 `31112`；当前未接入。 |
| **PVE 刷关** (`4018601` 探险记) | `act40186XXConfig` | `4018601passage` (`1..7`: `{id, name, head, map, start_pos, guide}`)<br>`4018601level` (`1..8` 关组 -> `1..5` 子关：`{cid, name, type, model, fight, level, award, node_pos, roleicon, monster, capacity}`) | `4018601` 命中 `activityLinkSkinConfig`，走 `mail_welfare_handlers.py` `11143/11144`（须协同 `world_init_handlers.py` 通用化状态机）。 |
| **五/六周年庆守卫** (`8250801`/`8260801`) | `Act82508XXConfig` | `{id}passage` (`id, name, head, map, start_pos, guide`)<br>`{id}level` (`cid, name, type, fight, desc, pet, skill, base_attr, level, award`)<br>`{id}order` (`id, passage, award, high_award`) | 同上，`8250801`/`8260801` 命中 `activityLinkSkinConfig`，走 `11143/11144`。 |
| **扭蛋/弹窗周卡** (`41051xx`/`41052xx`/`41151xx`) | `act41051XXConfig` | `{id}_label1..3`（按 `101..` DLC 档）：`{dlc, pool:int[], num:int[], porb:int[], show_award, limit, big_pool, big_num, big_prob, show_big, select, max, gold, gold_limit, silver, silver_limit}`<br>`{id}_round`: `{1..4: {time, label, type, gashapon_bg, ball_bg, ball}}` | 命中 `activityLinkSkinConfig`，走 `11143/11144`；注意拼写字段为 `porb`（非 `prob`）。 |
| **新七天目标** (`9001201`/`9001501`/`90022xx`/`90042xx`) | `act90012XXConfig`, `Act90022XXConfig`, `Act90042XXConfig` | 主索引为 `activityLinkSkinConfig[id].activity_id`（如 `9001501 -> 9001201`）；子条目字段 `{id, name, days, label, label_name, condition, value, score, award, link}`（9001201 含 133 项任务，另含 `9000256` 每日活跃任务 `{id, name, days, condition, value, award, link}`） | 命中 `activityLinkSkinConfig`，走 `11143/11144`；注意先映射 `activityLinkSkinConfig.activity_id` 或 `act90012XXConfig[str(act_id)]`，避免查空。 |
| **怀旧/神启祈愿系列** (`42001xx`~`42006xx`) | `Act4200101Config` (`Act4200100Config` 为空) / `Act8250002Config` / `Act8260002Config` | `act{id}_config` (`cost, diamond_cost, free, times`)<br>`act{id}_wish` (`1..N`: `{cid, wish_award, wish_num, protect_num, first_protect_num, protect_num_2}`)<br>`act{id}_prob` (`id, award, award_num, prob, show_prob, protect_prob`)<br>配套签到 `_check`/`_reach`、挑战 `_config`/`_hurtAward`/`_ranking`、任务 `_label`、战令 `_config`/`_label` | 均在 `activityLinkSkinConfig` 指定 `activity_config`，走 `11143/11144`；支持跨配置表查找 `tables[skin.activity_config][f"act{act_id}_*"]`。 |
| **万界创世系列** (`42301xx`~`42303xx`) | `Act4230100Config` | `act4230201_config` (`recharge_id_n, recharge_id_h`) + `_label` (`id, award, high_award, high_award_2`)<br>`act4230301_label` (`id, dec, task, target, award, jump`) | 命中 `activityLinkSkinConfig`，走 `11143/11144`。 |
| **通用冲榜** (`40401xx`/`82418xx`) | `Act4040100Config` | `base.new_rankings`；`act{id}_config` (`rank_type:int[], corss_server, rank_mail, rank_dec, score_name, rank_apart, title`) + `act{id}_rank` (`ranking_personal:[l,r], limit_personal, award_personal`) | 命中 `activityLinkSkinConfig` 走 `11143/11144`，榜单查询协同 `task_rank_handlers.py` `rank_type`。 |
| **周年庆壁画/贺卡/战令** (`82501xx`~`82607xx`) | `Act8250001Config`, `Act8250003Config`, `Act8260001Config`, `Act8260003Config` | `act8250101_config`/`_label` (壁画)、`act8250201_label`/`_channel` (全服进度)、`act8250301_label` (任务)、`act8250401_rafterToken` (战令)、`act8250501_config.award` (签到)、`act8250601_label` (DLC礼包 `dlc_101..2031`)、`act8250701_task`/`_reward` (金榜红包) | 均通过 `activityLinkSkinConfig[id].activity_config` 引用，走 `11143/11144`。 |
| **春节灵蛇** (`9004001`) | `Act9004000Config` | `act9004001_config` (`act_openday, pro_itemid, act_tab`)、`_tab`、`_task` (`rawardList` 注意拼写!)、`_gift` (`giftType, giftCon, giftNum, giftList`)、`_pro` (`rewardPro, reward_101..201`) | 命中 `activityLinkSkinConfig`，走 `11143/11144`。 |
| **2023 周年庆场景** (`8999996`) | `ActAnniversaryConfig` | `ActAnniversaryConfig["8999996"]` (`1..7`: `{id, main_id, module, act_id:int[], day, effect, pos, click_pos, award, type, index, red_pos, red_id}`) + `activityConfig["8999996"]` (`progress_private`, `maps`) | 走 `11102/11103`（`AnniversaryWindow`）；当前 `world_init_handlers.py` 未解析 `ActAnniversaryConfig` 与 `level`/`progress_private`。 |
| **大富翁** (`8016113` / `8240009` / `8240012`) | `actMonopolyConfig`, `MonopolyConfig`, `Monopoly2Config`, `NewMonopolyConfig`, `NewMonopoly2Config` | `actMonopolyConfig["8016113"]` (`1..30`: `{id, award, picture, tag}`)<br>`MonopolyConfig` / `Monopoly2Config`: `chessboard[stage][1..116]` (`cid, gezi_id, location, event, appearance, contrast`) + `1..5` 事件池(`gold`/`box`/`enhanced`/`mobs_id`/`fight_id`) + `normal` + `buff` + `gold_shop` + `buff_shop`<br>`NewMonopolyConfig` / `NewMonopoly2Config`: `1..5`, `config`, `rafterToken`, `task` | 走 `11102/11103`（`ActMonopolyWindow`、`ActMonopolyAchieveView`）；注意 `activityLinkSkinConfig["8240009"].activity_config == "Monopoly2Config"`。 |

---

## 五、给服务端落地的精简指引（`@backend-core` & `@backend-welfare`）

1. **`recruit_handlers.py`（`@backend-core`）**：优先补齐 `11138`/`11139` 的 **4 段 `key`**（`"{type}_{idx}_{name}_{zanState}"`）与 **5 列 `team_info`**（`"{id}_{votes}_{odds}_{voteState}_{awardState},..."`），`11141` 落地点赞状态切换，并接入 `BrawlConfig`（大写 `B`）。
2. **`partner_handlers.py` & `late_systems_handlers.py`（`@backend-core` / `@backend-welfare` 按模块分工）**：
   - `partner_handlers.py:L3638-3730`（`10292`）：按 `ReturnSelfConfig["config"]` 区分 `type=1/2/3` 消耗与 `general_cost`/`fanpu_range` 加经验及 `51200` 封顶，并确认战力重算读取 `ReturnSelfConfig["exp"]` 百分比。
   - `late_systems_handlers.py:L1537-1642`（`21701~21711`）：补齐 `21708`/`21710`/`21711` 路由，`_handle_21705` 按 `Act4500200Config`（`act4500702_shovel`/`_prob`/`_level`）计算掉落与经验。
3. **Wave 6 `activityLinkSkinConfig` 通用子表查找器（`mail_welfare_handlers.py` `11143/11144` 与 `world_init_handlers.py` `11102/11103` 共用）**：
   - 先查 `activityLinkSkinConfig[str(act_id)]` 得到 `cfg_table = entry.get("activity_config")` 与 `mapped_id = entry.get("activity_id") or act_id`；
   - 若 `cfg_table` 存在，从 `config_loader.get_table(cfg_table)` 按 `act{act_id}_*`（或 `str(act_id)` / `str(mapped_id)`）提取任务、战令、商城、抽奖概率与奖励字段（注意兼容 `Act41051` 的 `porb` 与 `Act9004001` 的 `rawardList` 拼写）。
