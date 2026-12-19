# Wave 10 单包直购与弹窗礼盒通用模板规格（收敛 628 条）

> 依据 `tools/gfsync/official_2026/config.data`（经 `config_loader.get_activity_variant`）与 `tools/gfsync/official_2026/client_main.min.js` 实证提取，对齐 `mockserver/handlers/world_init_handlers.py`（`build_limited_activity_infos` / `_build_wave6_activity_infos`）与 `mockserver/handlers/mail_welfare_handlers.py`（`_handle_11002_charge_item`）。

---

## 一、覆盖范围与匹配守卫（零误伤多档/抽卡活动）

在 `_build_wave6_activity_infos`（`world_init_handlers.py:4682` `return None` 之前）新增一条「顶层单包直购模板」，仅在前面全部专用/多档分支均未命中、且同时满足以下守卫时生效：

1. **排除多档/玩法型键**：`act_v` 不含以下任何键：
   `label`, `recharge_grade`, `task`, `sign_day`, `rank_award`, `gift`, `award_pool`, `boss`, `shop_id`, `fin_award`, `buy`, `money_id`, `inside`, `outer`, `cost`, `pool_id`, `task_list`, `ranking_id`, `award_free`, `everyday_gold`, `award_2`, `award_lv`, `connect_activity`, `showing_id`, `related_id`, `continue`
2. **存在标量顶层商品 ID**：`rc_raw = act_v.get("topup") or act_v.get("recharge_id")`，要求非 `dict`/`list` 且为有效正整数（计入 `rc_id = str(rc_raw)`）。
   *(注：除 `9102432` 的 `topup=910232` 与 `9000031` 的 `recharge_id=9000031` 在 `rechargeConfig` 无配置外，其余 **628 条** 均可直接查得真实 `rechargeConfig[rc_id]`；对 `9102432` 可按 `limit = act_v.get("limit", 1)` 兜底 `buy_time=1`。)*

---

## 二、4 种子视图精确 `infos` 契约（`11102/31102` 与 `11143/31143`）

先统一计算购买次数与剩余上限：

```python
lim = max(1, _safe_pos_int(act_v.get("limit")) or _safe_pos_int((rc_cfg.get(rc_id) or {}).get("buy_time")) or 1)
bought = _safe_pos_int(charge_bought.get(rc_id))
rem = max(0, lim - bought)
```

随后严格按视图解析差异分 4 类返回（**不可把 `state="1"|"2"` 混用给 `323xxxx`/`980xxxx`/`910xxxx`**）：

| 子型 | 匹配条件 | 覆盖前缀 / 条数 | 客户端视图类 | 必须返回的 `infos` 精确格式 | 购买/弹窗联动 |
|---|---|---:|---|---|---|
| **A. 天机阁直购** | `"max_day" in act_v and "recharge_id" in act_v` | `3230001..3230020`（**20 条**） | `TianJiGeActBuyView` | `[{"key": "state", "value": f"{1 if rem <= 0 else 0}#{bought}"}]` | `s[0]="0"` 可抢购 / `"1"` 已购买（非 `"2"`）；`s[1]=bought` 用于 `限购：(buy_time - s[1])/buy_time` |
| **B. 限时直购 / 限购弹窗** | `"later_days" in act_v and "recharge_id" in act_v` | `9800101..9801001`（10 条）+ `9700904`（1 条，走 `11143`）= **11 条** | `LimitGiftView`, `ActTimeLimitGiftView` | `[{"key": "limit", "value": str(rem)}]` | 读 `case "limit": this.limit = +s`（`<=0` 售罄）；若弹窗先走 `11123`，由 `_handle_11123_limitgift_info` 处理 |
| **C. 顶层 `topup` 弹窗礼盒** | `"topup" in act_v` | `910xxxx`~`916xxxx`（520 条）+ `9002011/021/031/041`（4 条）+ `9002701`（1 条）= **525 条** *(含 `9102432` 共 526)* | `XianShiGiftView`, `AlertBenMingGiftView` | `[{"key": "num", "value": str(rem)}, {"key": "state", "value": "2" if rem <= 0 else "1"}]` | `XianShiGiftView` 读 `case "num"`；`AlertBenMingGiftView` 只检查 `infos[0]` 存在 |
| **D. 皮肤 / 特惠单包直购** | `act_id // 10000 in (404, 428, 432) or str(act_id).startswith("90031")` | `404xxxx`（8 条，`11143`）+ `90031xx`（62 条）+ `4280011`（1 条）+ `4320001`（1 条）= **72 条** | `SkinGiftBuyWindow`, `ShenTongGiftWinow`, `ZhenBaoGiftWinow`, `ChristmasCityWindow`, `ElkGirlWindow` | `[{"key": "state", "value": "2" if rem <= 0 else "1"}]` | **必须位于 `infos[0]`**：`ZhenBaoGiftWinow` 与 `ElkGirlWindow` 直接读 `t.infos[0].value`；`"1"`=可购，`"2"`=已购买 |

---

## 三、支付与防重闭环（`11002` 与 `11103`）

1. **支付通道（`11002`）**：上述 4 类均由前端按钮直接调用 `SdkUtils.pay(recharge_id | topup)` 发起 `11002`；`mail_welfare_handlers.py:783-890` 已统一校验 `rechargeConfig.buy_time` 限购并递增 `welfare.charge_bought[str(rc_id)]`、下发 `props` 奖励，无需再走 `11103`。
2. **`11103 / 11144` 安全拦截**：`world_init_handlers.py:6774` 已通过 `_contains_paid_direct_buy(act_row)` 拦截所有含 `topup` / `recharge_id` 的活动返回 `success=0`，确保不会通过免费领奖绕过直购付费。
3. **`4280001` 备注**：`4280001`（古神首充）配置使用 `money_id` + `limit`（无 `recharge_id`/`topup`），不走本单包模板，需另归入 `money_id` 首充/直购类处理。

---

## 四、落地收益与单测校验要点

- **直接收益**：1 处统一规则可收敛 **628~629 条**通用兜底（使全量 1,422 条兜底瞬间下降约 **44%**），并同步覆盖 Wave 9C 的 `9003101`（皮肤直购）及全系 `90031xx`。
- **单测建议（`@backend-welfare`）**：
  1. 抽样 `3230001`（校验 `state="0#0"` -> 调 `11002` 买 `322000201` -> `state="1#1"`）；
  2. 抽样 `9800101` / `9700904`（校验 `limit="1"` -> 买后 `"0"`）；
  3. 抽样 `9100181` / `9110001` / `9120301`（校验 `num="1"` -> 买后 `"0"`）；
  4. 抽样 `4040015` / `9003101` / `4280011` / `4320001`（校验 `infos[0] == {"key":"state","value":"1"}` -> 买后 `"2"`）。
