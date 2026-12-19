# Wave 22 深水专项二轮与长稳浸泡审计规格

## 1. 审计范围与事实基线
基于 `tools/gfsync/official_2026/client_main.min.js`、`tools/gfsync/official_2026/config.data`（共 **498** 张配置表）、`mockserver/handlers/*.py` 与 `tools/gfsync/verify_all_activities_e2e.py` 的全量扫描，识别出：
- `client_main.min.js` 共定义 **797** 个 `ModuleConst`（其中 **677** 个尚未在 `verify_all_activities_e2e.py` 中直接调用）及 **2,072** 个窗口/面板类（其中 **1,990** 个未直接单点断言）；
- 服务端对应核心二级系统 Handler（`DainFengProxy`、`FamilyContestProxy`、`NewXianmaiProxy`、`NewWorldProxy`、`LadderProxy`、`HolyBeastProxy`、`SoulProxy`、`GodsTempleProxy`、`HouseProxy`、`FlyForce`、`PartnerFetter` 等）**均已在 `mockserver/handlers/*.py` 中实现**，但在客户端真屏 Playwright E2E 中尚属空白（`in_e2e=0` 或仅触及单个入口协议）。

---

## 2. Wave 22 实屏覆盖清单（未直开高频二级 UI / 边缘系统）

| 序号 | 所属系统 | `ModuleConst` / 窗口类 | 真实协议契约（C2S / S2C） | 关联 2026 配置表 |
|---|---|---|---|---|
| 1 | 巅峰寻访/转换 & 商店 | `DIANFENGMAIN_WINDOW` (`DianFengWindow1`) / `DIANFENGSHOP_WINDOW` (`DianFengShopWindow`) | `12201` (`reqDianFengBuy`), `12202` (`uid`), `12203` (`lastuid`) | `DianFengMatchConfig` (26) |
| 2 | 宗族战 & 宗族新仙脉 / 爬塔 | `FAMILY_CONTEST_WINDOW` (`FamilyContestWindow`) / `FAMILY_XIANMAI_MAIN_WINDOW` (`FamilyXianMaiMainWindow`) / `FAMILY_TOWER_CHAPTER` (`FamilyTowerChapterWindow`) | `19701..19706` (`FamilyContestProxy`), `19601..19607` (`NewXianmaiProxy`), `11801..11815` | `family*` |
| 3 | 跨服天榜 & 天梯跨服排位 | `NEW_WORLDSPORTS_WINDOW` (`NewWorldSportsWindow`) / `LADDER_RECE_WINDOW` (`LadderRaceWindow`) | `21301..21315` (`NewWorldProxy`), `13101..13108` / `13501..13507` (`LadderProxy`), `12712` (`WorldSportsProxy`) | `otherWorldArenaConfig` (50), `sportsConfig` (22) |
| 4 | 飞升战力 & 众神殿 & 深渊 Boss | `FLY_FORCE_MAIN_WINDOW` (`FlyForceMainWindow`) / `GODS_TEMPLE_WINDOW` (`GodsTempleWindow`) / `AbyssBossWindow` | `18819 -> 38819` (`reqFlyForceInfo` / `RES_FLY_FORCE_INFO`), `17701..17705` (`GodsTempleProxy`), `21201` (`AbyssBossProxy`) | `FlyArena` (9), `FlyArena1`, `FlyArena2`, `abyssNormalConfig` (1) |
| 5 | 伙伴羁绊 & 异兽图鉴 | `PARTNER_FETTER_WINDOW` (`PartnerFetterWindow`) / `TUJIAN_PARTNER_SHOW_WINDOW` (`TuJianPartnerShowWindow`) | `10207 -> 30207` (`RES_FETTER_INFO`), `10208 -> 30208` (`RES_FETTER_ACTIVE`), `17216` (`reqFetterBless`) | `partnerFetterConfig` (289), `artifactfetterConfig` (30) |
| 6 | 圣兽/灵兽 & 战魂/魂图 | `HOLYBEAST_MAIN_WINDOW` (`HolyBeastMainWindow`) / `SOUL_MAIN_WINDOW` (`SoulMainWindow`) | `19901..19906` (`HolyBeastProxy`), `16001..16003, 16011` (`SoulProxy`) | `HolyBeast*` / `Soul*` |
| 7 | 家园 & 战车技能 & 黑市 | `HOUSE_WINDOW` (`HouseTempWindow`) / `CAR_SKILL_WINDOW` (`CarSkillWindow`) / `BLACK_MARKET_WINDOW` (`BlackMarketWindow`) | `13301..13310` (`HouseProxy`) | `HomeMainConfig` (4), `Home*`, `carUpgradeConfig` (4) |

---

## 3. 各角色执行要求与验收门禁

1. **`@client-compat`（前端窗体预扫与 CDN/空包守卫）**：
   - 使用 `official_2026_compat.js` / `mock_center.py` 对 §2 窗口清单执行类存在性、`skinName` 与 `res` 依赖预扫，修复因缺数据/空包或异步早关闭导致的 `TypeError`；不得修改 `client/` 目录源码。
2. **`@backend-core` & `@backend-welfare`（二级系统 Handler 与状态完整性）**：
   - 核查 `12201..12203`、`19701..19706`、`19601..19607`、`21301..21315`、`13101..13108/13501..13507`、`18819`、`17701..17705`、`21201`、`10207..10208/17216`、`19901..19906`、`16001..16011`、`13301..13310` 在空状态及正常玩家态下返回完整非越界包与真配置 ID（对照 §2 配置表），无未捕获 `KeyError`/`AttributeError`。
   - **长稳压测浸泡**：扩展内存/并发/WS 断连重连稳定性用例，验证连续多窗口切换与并发请求后服务端内存句柄、`_CDN_PATH_LOCKS`/`_CDN_MISS_CACHE`（`<= 4096`）与列表裁剪封顶全部受控，且 `mockserver/save_shjtest.json` 绝对只读。
3. **`@verifier`（`--wave 22` E2E 闭环与回归）**：
   - 在 `tools/gfsync/verify_all_activities_e2e.py` 新增 `--wave 22` 用例，覆盖 §2 代表二级窗体真实开启、Tab/按钮交互与 `pe=0, he=0, ce=0` 实屏截图；严禁 `or True` 或硬编码 `ok: True` 兜底；
   - 通过 Wave 22 后连带复跑代表前序波次及 `--verify-persist`（`disk_eq=True`）。
