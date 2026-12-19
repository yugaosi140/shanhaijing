# Wave 24 深水专项四轮（部分覆盖核心高频玩法与基础社交/养成子窗闭合）审计规格

## 1. 审计范围与事实基线
紧接 `wave22_spec.md` 与 `wave23_spec.md`，在 `client_main.min.js` 所有 0 覆盖 Proxy 已全部收编后，对**仅有 1–3 个入口协议被碰过、但主干子流程（10–15 条核心协议）及高频基础/竞技窗体仍未直开覆盖**的系统进行收口规划：

---

## 2. Wave 24 实屏覆盖清单（高频基础窗体 & 部分覆盖长链玩法）

| 序号 | 所属系统 | `ModuleConst` / 窗口类（实注册） | 未覆协议或核心关联协议 | 覆盖重点与门禁 |
|---|---|---|---|---|
| 1 | 斗兽场（Bullring） | `BULLRING_SHENQI_WINDOW` (`BullringShenQiWindow`) / `BullringProxy` | `BullringProxy`: 15/16 未覆（`17902..17916`） | 斗兽场阵容/神器布阵/排行/挑战空态与越界守卫 |
| 2 | 好友切磋（FriendFight） | `FRIEND_FIGHTING_WINDOW` (`FriendFightMainWindow`) | `FriendFightProxy`: 10/13 未覆（`20502, 20505..20514`） | 好友切磋/组队列表、申请与战斗回包 |
| 3 | 仙宠牧场 & 希腊神装 | `FARM_PET_MAIN_WINDOW` (`FarmPetMainWindow`) / `GREEK_EQUIP_WINDOW` (`GreekEquipMainWindow`) | 仙宠上阵/属性/排行；希腊神装锻造与穿戴 | `godEquip*` 2026 配置表对齐、缺图/空列表零报错 |
| 4 | 飞升入口 & 异星跨服 3v3 | `FEISHENGENTRANCE_WINDOW` (`FeiShengEntranceWindow`) / `KF3V3_CHALLGEMES_WINDOW` (`Kf3v3ChallgeMesWindow`) | `FeiSheng*` / `FlyDayConfig`；`KF3V3` 挑战信息 | 飞升阶段/任务入口、`fsStage` 与跨服 3v3 战报 |
| 5 | 异兽来袭 & 日常副本 & 装备合成 | `BOSS_ATTACK_WINDOW` (`BossAttackWindow`, `res:["boss_attack_json"]`) / `DAYFUBEN_WINDOW` (`DayFbNewWindow`, `res:["dayfuben_new_json"]`) / `EQUIP_HECHENG_WINDOW` (`EquipHeChengWindow`, `res:["shenlunew_json"]`) | Boss 抢夺/奖励、日常副本扫荡、装备一键合成 | `res` 依赖加载、扫荡/合成资源扣减账本与幂等 |
| 6 | 神器羁绊 & 伙伴天赋分支 | `SHENQI_FETTER_WINDOW` (`ShenQiFetterView`) / `PARTNER_TALENT_BRANCH_WINDOW` (`PartnerTalentBranchWindow`) | `artifactfetterConfig` (30) / 天赋分支激活与洗点 | 神器羁绊属性聚合、天赋点前置与越界拦截 |
| 7 | 基础社交三件套（背包 / 聊天 / 好友） | `BAG_PAGE` (`BagWindow`, `res:["bag_title_json"]`) / `CHAT_WINDOW` (`ChatWindow`) / `FRIEND_WINDOW` (`FriendWindow`, `res:["friend_json"]`) | 背包分类/使用/出售、聊天频道/私聊上限、好友增删送礼 | 长名单/聊天上限 `<= 50` 实屏滚动、零脏容器报错 |

---

## 3. 各角色执行要求与验收门禁

1. **`@client-compat`**：对 §2 14 个已注册 `ModuleConst` 窗体执行类/`skinName`/`res`（`boss_attack_json`、`dayfuben_new_json`、`shenlunew_json`、`bag_title_json`、`friend_json` 等）预扫与空包/定时回调防护，严禁改动 `client/`。
2. **`@backend-core` & `@backend-welfare`**：核查 `BullringProxy`（`17902..17916`）、`FriendFightProxy`（`20502..20514`）、仙宠牧场、希腊神装、飞升/3v3、BossAttack/DayFb/EquipSynth、神器羁绊/天赋及背包聊天好友协议的脏存档容错、只读零写盘与列表裁剪上限，维持 `save_shjtest.json` 绝对只读与零临时垃圾存档。
3. **`@verifier`**：在 Wave 23 签核后新增 `--wave 24` 真屏 E2E（严禁 `or True`/硬编码 `ok: True`），验证 `pe=0, he=0, ce=0` 并连跑前序代表波次与 `--verify-persist`。
