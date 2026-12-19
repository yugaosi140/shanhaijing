# Wave 25 深水专项五轮（核心养成/爬塔/神兵命格法相/阵型伙伴深修）审计规格

## 1. 审计范围与事实基线
紧接 `wave22_spec.md`、`wave23_spec.md` 与 `wave24_spec.md`，在 `client_main.min.js` 仍余 **489** 个非活动 `this.pool` 注册项及多组深水长链 Proxy（`GoTowerProxy` 11/12 未覆、`FszcProxy` 18/19 未覆、`WanJieJiDouProxy` 16/17 未覆、`VeinProxy` 15/16 未覆、`StrikeProxy` 15/19 未覆、`ShanHaiProxy` 33/38 未覆、`SportsProxy` 8/8 未覆）中，筛选 7 组核心战斗养成与高频常驻玩法窗体纳入 Wave 25：

---

## 2. Wave 25 实屏覆盖清单（常驻养成 / 爬塔深渊 / 神通阵型）

| 序号 | 所属系统 | `ModuleConst` / 窗口类（实注册） | 未覆关联 Proxy 与协议重点 | 覆盖重点与门禁 |
|---|---|---|---|---|
| 1 | 镇妖塔 / 深渊之境 | `GOTOWER_WINDOW` (`GoTowerWindow`, `res:["tower_json"]`) / `ABYSM_MAIN_WINDOW` (`AbysmMainWindow`, `res:["abysm_json"]`) | `GoTowerProxy`: `11601..11606`, `14301..14306`；`SportsProxy`: `11901..11908` | 爬塔扫荡/首通/战报、深渊层数进度、奖励与战报回放 |
| 2 | 宿命（命格）/ 法相修炼 | `FATALITY_WINDOW` (`FatalityWindow`, `bg:"fatality_bg_jpg"`) / `MAGICAL_TRAINING_WINDOW` (`MagicalTrainingWindow`) | `LawProxy`: `20202..20303`；`MagicalProxy`: `21001..21104` | 宿命/法相配置表、激活/升级资源扣减与空包守卫 |
| 3 | 神器主界面 & 器灵系统 | `SHENQI_MAIN_WINDOW` (`ShenQiMainWindow`, `res:["shenqi_json"]`) / `SHENQI_QILING_WINDOW` (`QiLingShowWindow`) | `172xx` 神器锻造/器灵/魔石（`artifact_state.owned` 强校验） | 未解锁/已持有双态渲染、器灵套装与零越界拦截 |
| 4 | 伙伴突破 / 特训 / 天道 / 淬炼 / 置换 | `PARTNER_BREAK_WINDOW` (`PartnerBreakWindow`) / `PARTNER_TRAINING_WINDOW` (`PartnerTraining1Window`) / `PARTNER_TENDO_WINDOW` (`PartnerTendoSkillWindow`) / `PARTNER_TEMPER_WINDOW` (`PartnerTemperWindow`) / `PARTNER_PERMUTATION_WINDOW` (`PartnerPermutationWindow`) | 伙伴突破/特训继承/天道技/淬炼/置换核心养成链 | `partnerConfig` 2201 条对齐、材料防负、空伙伴槽防护 |
| 5 | 阵型 & 组合共鸣 & 星图 | `ZHENXING_WINDOW` (`ZhenXingWindow`) / `ZUHE_WINDOW` (`ZuHeWindow`) / `SOUL_CHART_WINDOW` (`SoulChartWindow`, `bg:"xh_bg_xingtu01_jpg"`) | 布阵/站位/羁绊组合/星魂星图 | 站位越界、重复 cid 拦截、星图节点渲染零空指针 |
| 6 | 宗族副本 & 宗族技能 | `FAMILYFUBEN_WINDOW` (`FamilyFuBenWindow`, `res:["family_json"]`) / `FAMILYSKILL_WINDOW` (`FamilySkillWindow`, `res:["family_skill_json"]`) | `118xx` 宗族副本/技能（`guild_social_handlers.py`） | 无宗族/有宗族双态渲染、技能升级扣币与幂等 |
| 7 | 战车重铸 & 装备铭刻 | `CAR_RECAST_WINDOW` (`CarRecastWindow`) / `EQUIP_INS_WINDOW` (`EquipInsWindow`) | 战车重铸（`carUpgradeConfig`）、装备铭刻（`HechengProxy` `10702..10713`） | 锁定槽位/重铸洗练/合成材料回退校验与幂等 |

---

## 3. 各角色执行要求与验收门禁

1. **`@client-compat`**：对 §2 16 个已注册 `ModuleConst` 窗体执行类/`skinName`/`res`（`tower_json`、`abysm_json`、`shenqi_json`、`family_json`、`family_skill_json`、`fatality_bg_jpg`、`xh_bg_xingtu01_jpg` 等）预扫与空包/定时回调防护，严禁改动 `client/`。
2. **`@backend-core` & `@backend-welfare`**：核查 `GoTowerProxy`/`SportsProxy`/`LawProxy`/`MagicalProxy`/`HechengProxy`、神器器灵、伙伴突破特训天道淬炼置换、阵型/星图、宗族副本技能及战车重铸的脏容器容错、只读零写盘与列表封顶，维持 `save_shjtest.json` 绝对只读与零临时垃圾存档。
3. **`@verifier`**：在 Wave 24 签核后新增 `--wave 25` 真屏 E2E（严禁 `or True`/硬编码 `ok: True`），验证 `pe=0, he=0, ce=0` 并连跑代表回归波次与 `--verify-persist`。
