# Wave 14 深度交互审计（Waves 1–7）、跨进程存档持久化闭环 & 三批 20 窗扩面规范

> 审计依据：`E:\com\山海经\tools\gfsync\verify_all_activities_e2e.py`（全量 3,950 行）、`E:\com\山海经\tools\gfsync\official_2026\client_main.min.js`、`mockserver/config_loader.py`、`mockserver/handlers/world_init_handlers.py`。

---

## 一、Waves 1–7 E2E 交互深度审计清单（`verify_all_activities_e2e.py`）

整体而言，Waves 1–6 的定制交互比 Wave 9A–12 更扎实，但仍存在 **无专门分支 / 无前后状态比对 / 无二次防重领校验** 三类具体缺口（Wave 7 入口当前为空列表 `[]`）：

| 批次 | `act_id` | 活动名 | 当前代码位置 | 审计发现的缺口 | Wave 14 补强要求 |
|---|---|---|---|---|---|
| Wave 1 | `9900105` / `9900106` | 每周福利 / 每月福利 | `interact_welfare` (`L880`, `dup=False`) | 未做二次点击防重领验证 | 领完 `1->2` 后再点击同一档按钮，校验余额与计数不二次增长 |
| Wave 2 | `9000641` / `9000651` / `9000671` | 战令 641 / 651 / 671 | `WAVE_ACTIVITIES[2]` (`L52-54`), 脚本中**无对应交互分支** | 漏过真实点击与状态校验 | 复用 `9000601` 战令逻辑：验购买/一键领取后状态跃迁 `1->2` 与防复领 |
| Wave 2 | `9000005` / `9000006` / `9000008` | 重明现世 / 冲榜礼包 / 66连抽 | `L1631`, `L1662`, `L1794` (`dup_chk=False`) | 已验 `after` 变化但缺防重领/无次数拦截 | 补充领完/抽完后再次点击拦截断言 |
| Wave 3 | `3000601` | 周末福利 | `WAVE_ACTIVITIES[3]` (`L62`), 脚本中**无对应交互分支** | 漏过真实点击与状态校验 | 补写点击领取按钮及前后 `infos` 状态跃迁与防重领 |
| Wave 3 | `3000201` / `3000401` | 限时兑换 / 礼包抢购 | `L2098` (`after=False, dup=False`), `L2124` (`dup=False`) | `3000201` 未读兑换后限购计数；`3000401` 缺复购拦截 | 对比兑换前后剩余限购数 `-1`；校验 `3000401` 限购 1 次后复点无效 |
| Wave 3 | `3000701`~`3001001` | 聚灵宝树 / 奇遇 / 神迹 / 速战 | `L2213-2240` (`after=False, dup=False`) | 仅点击未读前后任务态变化 | 点领后读取 `dataProvider` / `ActivityCache` 校验状态变 `"2"` 及防重 |
| Wave 4 | `9010101` / `9010401` / `9011301` | 限时孵化 / 限时商城 / 战力狂澜 | `L2241`, `L2308`, `L2420` (`dup=False`, `9011301` `after=False`) | 缺前后态差值与复点校验 | 读取前后计数/列表状态并校验不可复领 |
| Wave 5 | `11115` / `11126` / `11146` | 节日BOSS / 活动日历 / 幸运转盘 | `L2496` (`after=False`), `L2537` (`clicks=0`), `L2549` (`dup=False`) | `11115` 未验挑战/扫荡计数变化；`11126` 仅读空列表 | `11115` 校验挑战前后次数/奖励变化；`11146` 抽完转盘次后验边界拦截 |
| Wave 6 | `9003001` / `9003002` | 异兽置换 / 异兽回退 | `L2613-2632` (`after=False, state_chk=False, dup=False`) | **浅测**：仅点开规则/选宠窗即 `ok: True` | 校验选中/弹窗内确认按钮交互或状态校验与关闭零报错 |
| Wave 6 | `3003101..3003901` / `4010211..4010511` / `4105101` | 仙魔系列 / 敖丙系列 / 弹窗周卡 | `L2633`, `L2814` (`after=False, dup=False`), `L2849` (`dup=False`) | 缺点击后 `infos` 与复点防刷验证 | 逐项核对点击前后任务/商店剩余次数与复领拦截 |

---

## 二、跨进程重启存档持久化闭环测试方案（`--verify-persist`）

### 设计原则
- **绝对隔离**：固定使用测试账号 `uid=shj_act_verify`（落盘文件 `mockserver/save_shj_act_verify.json`），**严禁读写 `mockserver/save_shjtest.json`**。
- **验证真正落盘而非仅内存态**：通过真实重启 HTTP (`8810`) + WS (`8811`) 服务进程检验磁盘 JSON 反序列化与前端缓存恢复。

### 三阶段执行流程
1. **Phase A（写态 & 磁盘基线采集）**：
   - 清空并初始化 `save_shj_act_verify.json`，启动 8810+8811，Playwright 打开游戏完成 **9 类代表协议**真实写入并验证当次成功：
     - `9900101`（签到 day1）、`9900103`（荣耀月卡激活+日领）、`9900110`（终身卡头框 `60100014`+每日邮件）、`9000002`（首充 day1）、`9000601`（战令购买+一键领）、`4500301`/`4500501`（考古战令领+兑换扣道具）、`9900107`/`11004`（每日免费礼包 `meirili=0`）、`11559(450040200)`（免费直购）、`9001201`（七天目标领取）。
   - 关闭浏览器，读取 `mockserver/save_shj_act_verify.json` 记录校验快照（`welfare`、`tasks.act_claimed`、`charge_bought`、`currencies`、`bag`、`head_frames`）。
2. **Phase B（跨进程真实重启）**：
   - 优雅停止并重新拉起 `mockserver/ws_server.py`（8811）与 `mockserver/http_server.py`（8810），轮询确认端口重新就绪。
3. **Phase C（重连校验 & 二次防复领）**：
   - 带 `--no-reset-save` 启动全新 Playwright 浏览器会话登录 `uid=shj_act_verify`：
     - 依次打开上述 9 个窗口，断言 UI **直接呈现“已激活 / 已领取 / 剩余0”态**（未因重启回退为 `"1"` 或可领）；
     - 再次点击各窗口领取/购买按钮，断言 **服务端拦截不二次发奖**，且重启前后 `currencies["200000003"]`、背包道具计数与 `charge_bought` **完全一致**。

---

## 三、Wave 14 下一批 20 个独立 / 特色 UI 扩面清单（选自 Wave 11B 剩余 78 项）

从 Wave 11B 尚未进 Waves 1–13 的 **78** 个活动中精选 **20 个互不重复、具备特色视图且已实测 `ok=True` & `in_cfg=True`** 的活动（当前全部未进 `open_list`）：

| # | `act_id` | 活动名 | `ModuleConst` 窗体 | 内部视图类 | 推荐挂载 `main_id` (`open_list`) | 开窗 `open_payload` | 真实交互验收重点 |
|---:|---:|---|---|---|---|---|---|
| 1 | `3100001` | 神器降福 | `ACTIVITY_WINDOW` | `ShenQiJiangFuView` | `9001200` | `{mainId: 9001200, tabIdx: 3100001}` | 验祈福抽奖按钮与次数/状态更新 |
| 2 | `4090564` | 主创挑战-主创礼遇 | `ACTIVITY_WINDOW` | 试炼水系挑战视图 (`SHILIAN_WATER3`) | `9001200` | `{mainId: 9001200, tabIdx: 4090564}` | 验挑战/礼遇档位渲染与领取跃迁 |
| 3 | `4090767` | 机甲寻宝 | `ACTIVITY_BOTTOM2_WINDOW` | `ActJijiaTreasureView` | `9001200` | `{mainId: 9001200, tabIdx: 4090767}` | 点寻宝单抽并校验奖励/次数变化 |
| 4 | `4098101` | 朝培夕溉-植树节 | `ACTIVITY_BOTTOM3_WINDOW` | `ActYuLanHuanShuNewView` | `9001200` | `{mainId: 9001200, tabIdx: 4098101}` | 验浇水/祈福动作与进度条跃迁 |
| 5 | `4098266` | 轩辕神木-树影繁华 | `ACTIVITY_WINDOW` | `ActXuanYuanShenMuView` | `9001200` | `{mainId: 9001200, tabIdx: 4098266}` | 点单抽/领奖验证神木等级/进度 |
| 6 | `4100067` | 灾厄来袭 | `ACT_CALAMITY_WINDOW` | 独立 `ActCalamityWindow` | `4100067` (或 `900000`) | `{id: 4100067, main_id: 4100067}` | 验灾厄排名/免费次领取与零报错 |
| 7 | `4108468` | 山海宝匣老虎机 | `ACTIVITY_BOTTOM3_WINDOW` | `ActLaoHuJiView` | `9001200` | `{mainId: 9001200, tabIdx: 4108468}` | 验拉杆抽奖交互与 `infos` 更新 |
| 8 | `4300101` | 万神宝库-众神秘宝 | `ACTIVITY_BOTTOM_WINDOW` | `GreekActMiBaoView` | `9001200` | `{main_id: 9001200}` + `jump_tab` | 点密宝抽取/领奖验状态跃迁 |
| 9 | `6020201` | 元神投票-领奖 | `ACTIVITY_WINDOW` | `YuanShenVoteGetView` | `9001200` | `{mainId: 9001200, tabIdx: 6020201}` | 验投票累计奖励领取与防重领 |
| 10 | `7130301` | 庆典之环 | `ACTIVITY_BOTTOM2_WINDOW` | `ActPartnerSelectView` | `9001200` | `{mainId: 9001200, tabIdx: 7130301}` | 验伙伴自选/领取并核对 `infos` |
| 11 | `7130401` | 锦绣年华 | `ACTIVITY_BOTTOM2_WINDOW` | `ActJingXiuView` | `9001200` | `{mainId: 9001200, tabIdx: 7130401}` | 验九宫格/自选档位点击与领取态 |
| 12 | `7500101` | 逐鹿之战 | `ZHULU_WINDOW` | 独立 `ZhuLuWindow` | `7500101` (或 `900000`) | `{id: 7500101, main_id: 7500101}` | 验阵营/战令面板渲染与动作点击 |
| 13 | `8012301` | 双生神话 | `ACTIVITY_WINDOW` | `ActShangGuView` | `9001200` | `{mainId: 9001200, tabIdx: 8012301}` | 验双生神话入口选择与试炼状态 |
| 14 | `8013801` | 新春定金 | `ACTIVITY_WINDOW` | `ActNewYearDepositView` | `9001200` | `{mainId: 9001200, tabIdx: 8013801}` | 验自选定金槽位选择与提交 (`select`) |
| 15 | `8014809` | 幻境探宝-三周年 | `ACTIVITY_BOTTOM3_WINDOW` | 幻境探宝视图 (`ACT_HUANJING_TANBAO`) | `9001200` | `{mainId: 9001200, tabIdx: 8014809}` | 验探宝骰子/格位渲染与移动点击 |
| 16 | `8015206` | 异界晶石 | `ACTIVITY_WINDOW` | `ActOtherworldView` | `9001200` | `{mainId: 9001200, tabIdx: 8015206}` | 验晶石领取/购买交互与前后态差 |
| 17 | `8230101` | 仙玉返还 | `ACTIVITY_BOTTOM3_WINDOW` | `ActHuiLiuSigianView` | `9001200` | `{mainId: 9001200, tabIdx: 8230101}` | 验回流签到领取 `1->2` 与防重领 |
| 18 | `8240101` | 全民聚宝 | `ACTIVITY_BOTTOM3_WINDOW` | `ActBowlView` | `9001200` | `{mainId: 9001200, tabIdx: 8240101}` | 验聚宝抽奖/领取动作与状态变化 |
| 19 | `8990001` | 直播宣传活动 | `ACTIVITY_BOTTOM3_WINDOW` | `CaiLiaoTeQuanNewView` | `9001200` | `{mainId: 9001200, tabIdx: 8990001}` | 验奖励领取 (`1->2`) 与二次拦截 |
| 20 | `9000204` | 飞升基金328-飞升后 | `FULI_WINDOW` | `ChaoZhiFundSecView` | `9000200` | `{id: 9000204, main_id: 9000200}` | 验飞升后基金列表展示与领取边界 |

> 备选替补（若需再补直购类）：`9001254`（星愿福袋-每日首充，`ACTIVITY_BOTTOM_WINDOW` `ActWishFuDaiView`）、`9000034`（至尊首充-新，`ZHIZUNRECHARGE_DEV_WINDOW`）、`9000086`（冲榜礼包-新，`ACTIVITY_KFBUY_WINDOW` `KaiFuTeHuiView`）。
