# Wave 23 深水专项三轮（剩余高频二级玩法/探索/养成窗体）审计规格

## 1. 审计范围与事实基线
紧接 `wave22_spec.md`（7 组二级系统），继续清点 `tools/gfsync/official_2026/client_main.min.js` 中尚未被 E2E 覆盖且服务端 Handler 已就绪的高频二级玩法、探索、图鉴与社交系统（共梳理 **16 个未覆盖 Proxy** 与 **15 个实注册 `ModuleConst` 窗体**）：

---

## 2. Wave 23 实屏覆盖清单（探索 / 玩法 / 养成 / 图鉴全覆盖）

| 序号 | 所属系统 | `ModuleConst` / 窗口类（实注册） | 关联 Proxy 与核心协议 ID | 覆盖重点与门禁 |
|---|---|---|---|---|
| 1 | 异兽鱼缸（水族馆） | `FISH_TANK_MAIN_WINDOW` (`FishTankMainWindow`, `FishTankMainWindowSkin`) | `FishProxy`: `15401, 15402, 15403, 15404, 15406` | 空缸/有鱼双态列表、喂养/收获幂等、无缺失 `fish` 配置 |
| 2 | 仙侣（道侣合战） | `COUPLE_MAIN_WINDOW` (`CoupleMainWindow`, `CoupleMainWindowSkin`) | `XianLvProxy`: `17102..17119`（未覆 `22` 个协议） | 仙侣激活/编队/传功/图鉴入口零空指针 |
| 3 | 至宝系统（Treasures） | `TREASURES_WINDOW` (`TreasuresWindow`, `TreasuresWindowSkin`, `res:["treasure_json"]`) | `TreasuresProxy`: `19301..19305` | 至宝列表/升星/拆解零越界、资源预加载检查 |
| 4 | 历练 / 暴力街区 / 竞技道馆 | `LILIAN_MAIN_WINDOW` (`LiLiansMainWindow`) / `BAOLIJIEQUMAIN_WINDOW` (`NewBaoLiMainWindow`) / `JINJI_DAOGUAN_WINDOW` (`DaoGuanMainWindow`) | `14401..14410` (`JiDaoProxy`), `15001..15010` (`WenDingProxy`) | 历练入口聚合页、道馆好友/挑战列表、街区 Buff 弹窗 |
| 5 | 迷雾探索 / 王者探索 / 阵营故事 | `MIST_EXPLORE_WINDOW` (`MistExploreWindow`) / `KINGS_CHAPTER_WINDOW` (`KingsChapterWindow`) / `CAMP_STORY_WINDOW` (`CampStoryWindow`) | `CampStoryProxy`: `12901..12905`（`mist*`/`kings*` 配置对齐） | 章节格点渲染、迷雾事件完成回包、故事奖励领取 |
| 6 | 万神殿 & 个人装扮 / 异星时装 | `PANTHEON_PALACE_WINDOW` (`PantheonPalaceWindow`) / `PERSONAL_DRESS_WINDOW` (`PersonalDressWindow`) / `ALIEN_FASHION_SYSTEM_STAR_WINDOW` (`FashionInfoWindow`) | `Pantheon*` / `FashionConfig` / 头像框称号 | 万神殿神格槽位、装扮切换/星级信息非空 |
| 7 | 神兵图鉴 & 车队玩法 & 实验室 | `SHEN_BING_TUJIAN_WINDOW` (`ShenBingTuJianWindow`) / `MOTORCADE_MAIN_WINDOW` (`MotorcadeMainWindow`) / `LABORATORY_WINDOW` (`LaboratoryWindow`) | `ShenBingProxy` (`21401..21412`), `19501..19508` (`WeiMianBattleProxy`), `19101..19110` (`TianDaoProxy`), `19201..19206` (`NatalProxy`), `18201..18210` (`BaHuangProxy`) | 图鉴激活态、车队创建/榜单列表、实验室入口切换 |
| 8 | 其他未覆盖基础 Proxy 补齐 | 邮件 / 古宝 / 圣碑 / 圣典 / 三界 / 家园 | `MailProxy` (`10801..10807`), `GubaoProxy` (`21601..21602`), `SteleProxy` (`15301..15304`), `BibleProxy` (`16201..16202`), `ThreeProxy` (`16701..16705`), `HomelandProxy` (`14501..14511`), `XLianCamProxy` (`15201..15209`) | 协议往返解码、异常参数拦截与空态安全渲染 |

---

## 3. 各角色执行要求与验收门禁

1. **`@client-compat`**：对 §2 全部 15 个已注册 `ModuleConst` 窗体执行类/皮肤/`res`（`treasure_json`、`lilian_main_json`、`kings_chapter_bg_jpg` 等）预扫，通过 `official_2026_compat.js` 与 `mock_center.py` 补齐缺失守护与资源映射，严禁改动 `client/`。
2. **`@backend-core` & `@backend-welfare`**：按各自独占 Handler 核查 §2 16 组未覆盖 Proxy（`15401..15406`、`17102..17119`、`19301..19305`、`14401..14410`、`15001..15010`、`12901..12905`、`18201..18210`、`19101..19110`、`19201..19206`、`19501..19508`、`21601..21602`、`15301..15304`、`16201..16202`、`16701..16705`、`14501..14511`、`15201..15209`）的空态/正常态及越界/重复提交拦截，补齐 Node protobuf 双向编解码回归，并维持 `save_shjtest.json` 绝对只读与零临时垃圾存档。
3. **`@verifier`**：在 Wave 22 签核后实现 `--wave 23` 真屏 E2E（覆盖 §2 核心窗体与交互断言，零 `or True`/硬编码 `ok: True`），验证 `pe=0, he=0, ce=0` 并连跑前序回归与 `--verify-persist`。
