# Wave 11 活动深度审计与标准化补齐规格（Batch 2/3 实屏准入检查 + 155 可玩活动分层方案）

> 依据：`tools/gfsync/official_2026/client_main.min.js`、`tools/gfsync/official_2026/config.data`（含 `config_loader.load_all_tables()`）、以及 `mockserver/handlers/world_init_handlers.py` 现行实现交叉核验。

---

## 一、Batch 2/3 实屏准入预检（针对 `#161` 点名 7 个目标 + 联动高危缺陷）

按当前 `world_init_handlers.py` 对 `#161` 指定的 7 个尚未实屏打开的代表 ID 进行 `11102` 返回体与前端解析器比对，结果如下：

| 活动 ID | 名称 | 当前 `11102 infos` 实测 | 前端类 / 实屏状态判定 |
| --- | --- | --- | --- |
| `8015709` | 梅山试炼-PVE刷关活动 | `[day:7, state:1#0#0_...]`（落入 `#12` 通用兜底） | **阻塞未接通**。前端 `ActMeiShanTrailView` 要求 `is_first` / `pass` / `gift_buy` / `gift_state`；若返回 `day`/`state` 会导致首进引导无限缺字段且所有关卡/战令均无效。详见 §2.2。 |
| `3100301` | 天命宝库-食铁兽 | `[times:0, award:0_0, change:0_-1, pity:10]` | **协议已对齐，E2E 入口需注意**：`ActTianMingBaokuWindow`（`HOLYBEAST_GET_WINDOW`）默认 `actList=[3100304, 3100350]`（或 `3100305`），E2E 实屏验证 `3100301` 时须显式传入活动 ID 或在 `open_list` 激活，避免打开默认页签误测他表。 |
| `3200001` | 寻宝赐福1 | `[item:0, free_time:0, is_tq:0, lucky:0, big_count:0]` | **已对齐**。已在 `open_list[9001200]` 下挂接，E2E 可通过 `GETTREASURE_WINDOW#0#3` 直接打开。 |
| `8015306` | 圣石礼包 | `[state:0#0#1_1#0#5_2#1#3_...]` | **已对齐**，可直入实屏点击验证。 |
| `7170001` | 浣熊迎新 | `[state:1#1_2#1_..._7#1_8#0_9#0_10#0]` | **已对齐**，可直入实屏领取验证。 |
| `9002001` | 神魔礼包A | `[state:1]` | **已对齐**，可直入实屏验证。 |
| `9012111` | 本期UP异兽-新1期 | `[state:1]` | **已对齐**，可直入实屏验证。 |

### 附加实屏级阻塞缺陷：`4210202` 希腊基金 & `4210201` 古神基金（`XilaFundWindow`）
- **现行代码缺陷**（`world_init_handlers.py:4912-4923` 与 `8250-8265`）：
  1. `build_limited_activity_infos`（`L4920-4922`）返回 `[{"key": "lock", ...}, {"key": "state", ...}]`，但客户端 `XilaFundWindow.update`（`client_main.min.js:4553888`）实际读取的是 **`isRecharge`**（`0|1`）、**`day`**（累计天数，同时驱动 `this.item` 预览图）、**`state`**（`dk#st_...`）。缺失 `isRecharge` 时 `this.isRecharge` 为 `undefined`，`switch(this.isRecharge)` 既不显示价格也不显示领取按钮。
  2. `XilaFundWindow.onClick("buy")` 发送 **`{key: "get", value: ""}`**（空字符串批量领完所有 `state == 1` 的天数），但 `L8251-8256` 仅按单个 `dk = str(val)` 匹配，空值时必走 `suc = 0` 失败！
  3. `4210201`（古神基金）与 `4210202` 同属 `ACTID_TYPE.XILA_JIJIN` / `XilaFundWindow`，但 `4210201` 的 `sign_day` 在 `config.data` 中为 **list**：`[[cid, cnt], ...]`（第 1..N 天按 1-based 下标），当前未命中 `isinstance(act_v.get("sign_day"), dict)` 返回 `None`。

---

## 二、剩余 155 可玩活动分层与 Wave 11A 可模板化集群（33 条新 ID + 1 条 BUG 修复）

经全量扫描 `build_paid_activity_infos == None and build_limited_activity_infos == None`，当前剩余未覆盖行共计 **`307`** 条，其中 **非 `11102` 骨架/纯弹窗配置 `REMAINING_STUB=152`**，**真实可玩 `11102` 活动 `REMAINING_PLAYABLE=155`**。

Wave 11A 优先收口以下 **11 个高复用 / 低风险 / 高回归收益集群**（共 **33** 条新活动 + **1** 条 `4210202` 修复）：

### 2.1 `XilaFundWindow` 希腊基金（`4210202` 修正）vs `ChaoZhiFundSecView` 古神基金（`4210201` 新增）
> **分流纠偏（`@client-compat` `#166` 核验）**：虽然两者都带 `CHAOZHI_FUND_GREEK`，但客户端分走两个不同窗口类，协议**完全不同，严禁混写**！
- **`4210202`（希腊基金 -> `XilaFundWindow`，修正 `world_init_handlers.py:4912-4923`、`8250-8265`）**：
  - **`11102 infos` 契约**（固定 3 个 key）：
    - `{"key": "isRecharge", "value": "1" if unlocked else "0"}`（查 `charge_bought[str(act_v.get("recharge_id") or "")]`）
    - `{"key": "day", "value": str(open_day)}`
    - `{"key": "state", "value": "_".join(f"{dk}#{st}" ...)}`（`st`: `2` 已领、`1` 当 `unlocked and open_day >= need_d`、`0` 未达/未解锁）
  - **`11103` 契约**：
    - 当 `key == "get"` 且 `val == ""`（`XilaFundWindow` 点击批量领取）：若 `not unlocked` 则 `suc = 0`；否则遍历所有 `open_day >= need_d and dk not in bucket` 的 `dk` 加入 `bucket`，合并发放奖励；若本次无可领项则返回 `suc = 0`。同时保留单个 `dk` 传入时的兼容。
- **`4210201`（古神基金 -> `ChaoZhiFundSecView` in `ActivityWindow`，新增）**：
  - **`11102 infos` 契约**：
    - `{"key": "state", "value": "0"|"1"|"2"}`（单值！`0` 未购买、`1` 已购今日可领、`2` 今日已领/已领完）
    - `{"key": "day", "value": str(claimed_days)}`（已领累计天数，前端 `ChaoZhiFundSecView` 按累计天数从 `sign_day` list `[[cid, cnt], ...]` 展示进度）
    - `{"key": "date", "value": f"{start_ts}#{end_ts}"}`（活动起止时间戳，与 `9000203`/`9000204` `ChaoZhiFundSecView` 一致）
  - **`11103` 契约**：`{key: "get", value: "1"}`（当 `state == "1"` 时按当前应领第 `N` 天发放 `sign_day[N-1]` 并将当日记为已领）。

### 2.2 梅山试炼 PVE 刷关（`8015709`，1 条）
- **配置表**：`act80157XXConfig` 的 `8015709passage`（7 章 `id 1..7`，含 `level: [...]`）、`8015709level`（35 关 `id 1..35`，含 `type`、`fight`、`award`）、`8015709order`（35 档通行证，含 `passage`、`award`、`high_award`）。
- **`11102 infos` 契约**（`ActMeiShanTrailView.updateInfo`）：
  - `{"key": "is_first", "value": "1" if first_done else "0"}`（首次 `"0"` 时客户端触发 `guide` 并立即发 `{key:"first", value:"1"}`）
  - `{"key": "pass", "value": "_".join(pass_ids)}`（已通关关卡 ID 列表，初始 `""`）
  - `{"key": "gift_buy", "value": "1" if gift_bought else "0"}`（查 `charge_bought[str(act_row.get("recharge_id") or 8015709)]`）
  - `{"key": "gift_state", "value": "_".join(f"{oid}#{free_st}#{high_st}" ...)}`（遍历 `8015709order` 全 35 档：`free_st = 2 if oid in free_claimed else (1 if level_passed else 0)`；`high_st = 2 if oid in high_claimed else (1 if gift_bought and level_passed else 0)`；注意客户端以 `passList` 是否包含对应关卡 ID（`oid` 与关卡 1:1）以及 `left_time` 控制解锁）
- **`11103` 契约**：
  - `key == "first"`: 标记 `first_done = True`，返回刷新 `infos`。
  - `key in ("pass", "guide")`: 校验 `val` 在 `8015709level`，记录到 `pass_ids` 并发放 `8015709level[val]["award"]`（战斗入口由 `ActMeiShanFightInfoWindow` 走战斗协议后亦需同步打通，或接受 `guide`/`pass` `11103` 推进非战斗剧情关 `type == 2`）。
  - `key == "get"`: 领取 `8015709order[val]` 中状态为 `1` 的 `award`（记入 `free_claimed`）与/或 `high_award`（若 `gift_bought`，记入 `high_claimed`），返回刷新 `infos`（注：`ActMeiShanAwardItem.onClick` 发送 `{key:"get", value:t[0]}`）。

### 2.3 七天目标 `ActivityTargetWindow` 复用（`9002299`、`9004299`，2 条）
- **现行代码**：`world_init_handlers.py:4616` 硬编码 `if act_id == 9001299 and isinstance(act_v.get("active_list"), dict):`。
- **修复要求**：放宽为 `if isinstance(act_v.get("active_list"), dict):`（并在对应 `11103` / 任务进度分支同步放开 ID 限制，纳入 `9002299`、`9004299`）。

### 2.4 首充赠礼任务/孵蛋 `pageant_open` 变体（`9010256`、`9030256`、`9010356`、`9030356`，4 条）
- **现行代码**：`world_init_handlers.py:4940` 硬编码 `if "jump_enable" in act_v and "pageant_shield" in act_v:`。
- **修复要求**：放宽为 `if "jump_enable" in act_v and ("pageant_shield" in act_v or "pageant_open" in act_v):`；注 `9010356`/`9030356` 同时具备 `cost`/`award`/`award_1`/`award_2`/`big_award` 孵蛋池字段，需确认首屏仅依赖 Cluster 6.5 的 `state` 还是走孵蛋子窗口（若走孵蛋抽卡，需在 `11103` 兼容 `cost` 扣券抽取）。

### 2.5 `ActCountView` 阶梯折扣直购 & `ActShenqiTeHuiView` 特惠直购（4 条：`8013601`、`9009001`、`8013701`、`9009002`）
- **集群 A（`ActCountView`：`8013601`、`9009001`）**：
  - `11102 infos`（按数组下标读取，**严格顺序**）：
    - `infos[0]`: `{"key": "count", "value": str(score)}`（全服/累计计数，匹配 `price` dict 中的门槛键如 `"0"`, `"20"`, `"40"`, `"60"`，取最大满足档位 `choseKey` 的 `[cid, cost_num]`）
    - `infos[1]`: `{"key": "state", "value": "2" if bought else "1"}`（`"0"` 或 `"2"` 置灰按钮）
  - `11103`：`{key: "get", value: "1"}` —— 扣减 `price[choseKey]`（如 `[200000003, cost]`），发放 `act_row["award"]` 并将状态置为 `"2"`。
- **集群 B（`ActShenqiTeHuiView`：`8013701`、`9009002`）**：
  - `11102 infos`：`[{"key": "state", "value": "2" if bought else "1"}]`（其中 `bought` 查 `charge_bought[str(act_row.get("recharge_id"))]`；`"0"` 或 `"2"` 置灰不可点，购买走充值协议 `11002`）。

### 2.6 返利/新年投资 `NewYearTouziView` & `NewYearTouzi2View`（4 条：`6010101`、`4310701`、`9022301`、`6011001`）
- **集群 A（`NewYearTouziView`：`6010101`、`4310701`、`9022301`）**：
  - `11102 infos`：`[{"key": "state", "value": f"{can_get}_{rem_pool}_{mult}"}]`
    - `can_get`: `"1"`（有可领池）或 `"0"`（无可领，若 `rem_pool <= 0` 显示“领取完毕”，否则“前往充值”）
    - `rem_pool`: 剩余返利仙玉库存（最大 `repertory` 或 `10 * recharge_limit * proportion`）
    - `mult`: 当前返利倍数显示（如 `str(int(round(1 / float(proportion or 0.4))))` 或配置倍率）
  - `11103`：`{key: "get", value: "1"}` —— 发放累积返利 `repertory_item`（`200000003`）并扣减 `rem_pool`。
- **集群 B（`NewYearTouzi2View`：`6011001`）**：
  - 客户端调用 `StringUtils.strToArray1(val)` 解析多档：`_` 分隔档位、`#` 分隔 3 字段 `"can_get#rem_pool#mult"`，默认找第一个 `+s[r][1] != 0` 的档位 `r`（共 `len(recharge_limit)` 档，对应 `recharge_limit` / `proportion` 列表）。
  - `11103`：同样发 `{key: "get", value: "1"}`（或返回刷新后 3 档状态）。

### 2.7 `ShanHaiOrderWindow` 战令统一家族（4 条：`7010201`、`8012802`、`8015506`、`8015507`）
- **现行可复用实现**：`world_init_handlers.py:2548-2617`、`2860-2907`、`6236-6337` 已完整支持 `9000651`/`9000671`（输出 `level`、`progress`、`lock`、`list_1`、`list_2`、`list_3`，处理 `onekey`/`get`/`label_1`/`label_2`/`label_3`）。
- **扩展要求**：
  1. 将 `7010201`（回流战令）、`8012802`（光影战令）、`8015506`/`8015507`（繁星战令）接入该双/单阶战令逻辑；`exp_cid` 统一由 `str(row.get("exp"))` 读取（分别是 `200000039`、`200000041`、`200000049`）。
  2. **Schema 兼容关键点**：`8015506`/`8015507` 仅配置了 `stage.high`（无 `super`），且 `label_1[tk]` 中 `high` 为直接道具列表 `[[cid, cnt], ...]`（而不是 `9000651` 的 `{dlc: [[...]]}` dict），`7010201` 中则是 `high: {"101": [[...]]}`。后端需统一提取 `high`/`super` 奖励结构（`list` 直取，`dict` 按当前 `dlc`/首个 value 提取），避免类型错乱或发奖失败。

### 2.8 周年庆典/祈福贡献 `material_award + progress_private`（5 条：`8014704`、`8014705`、`8014709`、`8240901`、`8260901`）
- **`11102 infos` 契约**（`ActMiaoBiDQView` / 蛋糕/舞狮界面共用）：
  - `level`: 当前阶段 `"1".."max_level"`（默认 `"1"`，依赖 `pro >= progress[lv]` 升阶）
  - `pro`: 当前全服/累计阶段进度值（驱动百分比进度条 `c / progress[lv]`）
  - `pro_award`: `_` 拼接各阶段进度宝箱状态（如 `"1_0_0"`，`pro_award[lv-1]` 控制 `btnPro` 红点与领取）
  - `make`: 个人贡献活跃值（传给 `EProAnniversary` 的 `active`）
  - `make_arr`: `_` 拼接 `k#st`（如 `"1#1_2#0_3#0_4#0"`），其中 **`"2"` 表示已在 `EProAnniversary` 领取**（`"1"`/`"0"` 可通过 `make >= progress_private[k].target` 前端判断可领）
  - `big`: 大奖状态 `"0"|"1"|"2"`（`8240901`/`8260901` 前端隐藏此按钮，仍建议返回 `"0"` 防空）
- **`11103` 契约**：
  - `{key: "send", value: f"{item_cid}#{count}"}`：校验背包持有道具 `item_cid >= count`（属于 `material_award`），扣除道具，增加 `pro += count * item_progress` 与 `make += count`，并发放 `material_award[item_cid]["item"] * count`（按配置实际字段 `item`）。
  - `{key: "pro", value: str(lv)}`：领取 `progress_award[lv]` 并更新 `pro_award` 对应位为 `"2"`，若非最后阶段可顺延阶段。
  - `{key: "mask", value: str(box_key)}`（`EProAnniversary.onOpenBox` 发送）：领取 `progress_private[box_key]["award"]` 并将 `make_arr` 对应 `box_key` 状态置 `"2"`。
  - `{key: "big", value: "1"}`：当可领时发放 `big_prize` 并将 `big` 置 `"2"`。

### 2.9 新手/超值首充多日连充 `NewRechargeCZWindow`（`9000055`、`9010055`，2 条；注 `9020055`/`9030055` 走独立视图）
- **作用域划分**：
  - **`9000055`、`9010055`** 使用 `NewRechargeCZWindow`，配置结构为 `price: {"1": {money_id, day: {"1": [[...]], "2": ..., "3": ...}}, "2": {money_id}, ...}`。
  - **`9020055`、`9030055`** 使用 `NEW_RECHARGE_CZ2_WINDOW`，配置字段为 `initial` + `packs`（无 `price`），须单列 `NewRechargeCZ2Window` 分支，**切勿混入 `9000055` 分支**。
- **`9000055` / `9010055` `11102 infos` 契约**：
  - `state`: `_` 拼接每档配置 `idx#buy_flag[#d1#st1#d2#st2#d3#st3]`：
    - 若该档存在 `day` 子表（首充 `"1"` 档）：格式为 `f"{idx}#{bought}#1#{st1}#2#{st2}#3#{st3}"`（未购时 `bought=0`，已购时按累计天数将可领日置 `"1"`、已领置 `"2"`、未达置 `"0"`）
    - 若无 `day` 子表（后续直购档）：格式为 `f"{idx}#{bought}"`
- **`11103` 契约**：
  - `{key: "get", value: f"{pack_key}_{day_key}"}`：校验证实该档已购且 `day_key` 状态为 `"1"`，发放 `price[pack_key]["day"][day_key]` 并置状态 `"2"`。

### 2.10 天选成长 `ChengZhangTaskWindow`（`9931001`、`9931004`，2 条）— 已核实可直开
- **配置表确认（`@client-compat` `#166` 核验）**：2026 `config.data` 中真实表名为 **`longtermplan`**（`config_loader.get_table("longtermplan")` 共 **252** 条 `101001..106018`，28 组 `(task, task_2)`），`Config.getLongTermplan(id)` 可正常读取，无需补表即可启用 `9931001`/`9931004`！
- **服务端契约**：
  - `11102 infos`：`state`（`_`-joined `taskId#st#prog`，遍历 `longtermplan`）、`ohters`（**注意官方拼写为 `ohters`**，`_`-joined `bonusKey#st`，对应 `act_row["bonus_points"]` 各积分门槛）、`nums`（当前成长总积分字符串）。
  - `11103`：`{key: "getall", value: "1"}` 一键领已完成任务、`{key: "otherget", value: str(bonus_key)}` 领阶段积分宝箱。

### 2.11 元宵周卡类 `ActYuanxiaoCardView`（`4018393`，1 条）& 终身卡 `ZhongShengCardView`（`9900110`、`9900199`、`9900299`，3 条）
- **`4018393`（谷雨周卡-雨生百谷，`ActYuanxiaoCardView`）**：
  - `11102 infos`：
    - `{"key": "buy", "value": "1" if bought else "0"}`（查 `charge_bought["4018393"]`）
    - `{"key": "state", "value": f"{today_claimed}_{day_idx}"}`（`today_claimed`: `"0"` 可领 / `"1"` 今日已领 / `"2"` 全部领完；`day_idx`: `"1".."7"` 映射 `act_row["award"][day_idx]`）
    - `{"key": "free", "value": "1" if free_claimed_today else "0"}`
  - `11103`：`{key: "state", value: "1"}` 领当日本卡每日奖励（`award[day_idx]`）；`{key: "free", value: "1"}` 领每日免费礼包（`award_free`）。
- **`9900110` / `9900199` / `9900299`（终身卡系列，`ZhongShengCardView`）**：
  - `11102 infos`：`[{"key": "state", "value": "1" if active else "0"}, {"key": "isPayM", "value": "1" if super_month_active else "0"}]`（注意 `world_init_handlers.py` 中 `build_paid_activity_infos` 对这 3 个 ID 当前返回 `None`）。
  - `11103`：`9900110` 通过 `11002` 充值激活；`9900199`/`9900299` 在客户端直接发 `{key: "state", value: "1"}` 激活（对应发放 `activation_item` 并启用每日邮件状态）。

---

## 三、Wave 11B 剩余独立主玩法队列清单（共 122 条未纳入 11A 的可玩活动）

> **边界核对**：155 条剩余可玩活动 = Wave 11A **33** 条新增 ID（§2.1 `4210201` 1 条 + §2.2 1 条 + §2.3 2 条 + §2.4 4 条 + §2.5 4 条 + §2.6 4 条 + §2.7 4 条 + §2.8 5 条 + §2.9 2 条 + §2.10 2 条 + §2.11 4 条；另 `4210202` 属于已实现但需修 BUG，不占 155 配额；`9900101`/`9900107`/`9900201` 福利大厅入口需由 `@backend-welfare` 核对是否走独立福利协议） + Wave 11B **122** 条（P0 `15` + P1 `19` + P2 `88`）。

建议 Wave 11B 按以下高价值主菜单优先级分批推进（均在 `REMAINING_PLAYABLE` 清单实测存在）：

1. **P0（系统主入口/高频节日转盘与抽卡，15 条）**：
   - `3000202` / `3000203` / `3000204`（限时兑换 `XIANSHI_EXCHARGE`）
   - `3001501`（周末许愿 `ACTIVITY_WINDOW` / `XUYYUANTREE`）
   - `3100001`（神器降福 `ACTIVITY_WINDOW` / `SHENQIJIAGNFU`）
   - `4013911` / `4013912`（累消转盘 `LEIXIAO_ZHUANPAN`）
   - `4014011`（仙玉折扣礼包 `XIANYU_DISCOUNT`）
   - `4016901`（天降星阵 `FAZHEN_XUNBAO_ACT`）
   - `4110101` / `4110102` / `4110103` / `4110104`（古神遗迹 4 期）
   - `5000101`（心愿祈福-通用）、`5101101`（天工开物）
2. **P1（小游戏/专题玩法/冲刺回流/专项首充，19 条）**：
   - `7120001`（盛会之约）、`7140201`（疯狂一千抽）、`7140801`（哪吒贺礼）
   - `8014001`（新春助力）、`8016501`（阵营积分对抗）、`8017001`（长卷万里）、`8020101`（寻兽匣翻牌）
   - `8091001`（元神预热）、`9008001`（涅槃归来回流返利）、`9900001`（敦煌寻宝）
   - `9000011` / `9000015` / `9000018` / `9000031` / `9000032` / `9000034` / `9000035` / `9020055` / `9030055`（各类专项首充/1元月卡）
3. **P2（其余单服/合集入口/周年庆互动/跨服Boss排行等，88 条）**：
   - `4070064`、`4090564`、`4090767`/`4090867`、`4097762..4098467`、`4100067..4110068`、`4200301/302`、`4220201/301`、`4280001`、`4300101`、`4310601`、`5200101`、`6020101/6020201`、`7130201..7160101`、`7500101`、`8012301/3300101/3300102/3300411`、`8013801`、`8014302..8014304`、`8014662/8014699`、`8014805..8014905`、`8015206/8015207`、`8029999`、`8230003/8230101`、`8240099..8260099`、`8899996`、`8990001..8999997`、`9000001..9014001`（含 `9000203`/`9000204` 新超值基金）。

---

## 四、分角色执行派单汇总

- **`@backend-core`**（独占修改 `world_init_handlers.py` 与 `player_state.py`，按 `#163` 边界对齐）：
  1. **立即修复** `world_init_handlers.py:4912-4923` & `8250-8265`：`4210202`（`XilaFundWindow`）改返回 `isRecharge`+`day`+`state` 及 `{key:"get", value:""}` 批量领取；**`4210201`（`ChaoZhiFundSecView`）单独返回单值 `state`+`day`+`date` 与 `{key:"get", value:"1"}`**（切勿混入 `4210202` 多段 `state`）。
  2. **Batch 2/3 漏网补齐**：实现 `8015709` 梅山试炼（`is_first`/`pass`/`gift_buy`/`gift_state` 与 `first`/`pass`/`guide`/`get`）。
  3. **Wave 11A 限时/跨服/福利 `11102/11103` 落地**：§2.3（`9002299`/`9004299` 放宽 `active_list`）、§2.4（`9010256..9030356` 放宽 `pageant_open`）、§2.5（`ActCountView` + `ActShenqiTeHuiView`）、§2.6（`NewYearTouziView` + `NewYearTouzi2View`）、§2.7（`7010201`/`8012802`/`8015506`/`8015507` 接入 `ShanHaiOrderWindow`）、§2.8（`8014704..8260901` 贡献进度家族）、§2.9（`9000055`/`9010055` `NewRechargeCZWindow`）、§2.10（`9931001`/`9931004` `longtermplan` 252 条已确认完整，直接启用）、§2.11（`4018393` `ActYuanxiaoCardView` + 终身卡 `9900110`/`9900199`/`9900299`）。
- **`@backend-welfare`**（独占 `mail_welfare_handlers.py` 与 Wave 11A 回归单测 `test_official_2026_activity_wave11a.py`）：
  1. 已确认 `9900101`/`9900107`/`9900201` 闭环并落地 `9900110` 充值直购（`#164`），待 `@backend-core` 落地 Wave 11A 后编跑 `test_official_2026_activity_wave11a.py`。
- **`@client-compat`**：
  1. 已完成（`#166`）：`longtermplan`（`9931001`/`9931004`）、`4210201` vs `4210202` 分流纠偏、`3100301` 直开传参、`hf_9022301` 别名及 Wave 11A 全部广播过滤守卫。
- **`@verifier`**：
  1. Batch 2/3 实屏准入重跑时，重点验证 `3100301`（传参直开）、`3200001`、`8015306`、`7170001`、`9002001`、`9012111`；待 `@backend-core` 落地 `4210201`/`4210202` 修复与 `8015709` 后将其纳入实屏打开 + 领取验证。
