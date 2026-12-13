import type {
  AdventureEvent,
  BeastRole,
  BondDef,
  ComboUltDef,
  Faction,
  FormationStanceDef,
  FormationStanceId,
  QuestDef,
  Rarity,
} from '../types/game';

export const FACTION_ADVANTAGE: Record<Faction, Faction | null> = {
  sihai: 'bahuang',
  bahuang: 'jiuzhou',
  jiuzhou: 'taigu',
  taigu: 'sihai',
  hundun: null,
};

export const FACTION_META: Record<
  Faction,
  {
    name: string;
    shortName: string;
    color: string;
    description: string;
    restrains: Faction | null;
  }
> = {
  sihai: {
    name: '四海归墟',
    shortName: '四海',
    color: '#3bb2d0',
    description: '北冥沧溟与九州泽国之主，水泽绵长，克制八荒凶煞。',
    restrains: 'bahuang',
  },
  bahuang: {
    name: '八荒凶煞',
    shortName: '八荒',
    color: '#d9534f',
    description: '荒莽凶兽与绝域杀神，暴戾嗜战，克制九州灵脉。',
    restrains: 'jiuzhou',
  },
  jiuzhou: {
    name: '九州灵脉',
    shortName: '九州',
    color: '#e6b84c',
    description: '青丘瑞兽与南明圣灵，祥瑞护佑，克制太古洪荒。',
    restrains: 'taigu',
  },
  taigu: {
    name: '太古洪荒',
    shortName: '太古',
    color: '#46c48a',
    description: '开天古神与真龙战魂，刚猛威严，克制四海归墟。',
    restrains: 'sihai',
  },
  hundun: {
    name: '混沌太初',
    shortName: '混沌',
    color: '#a86ee8',
    description: '天地未分之前的无相神祇，超脱四象生克之外。',
    restrains: null,
  },
};

export const RARITY_META: Record<
  Rarity,
  {
    label: string;
    shortLabel: string;
    color: string;
    glowColor: string;
    rateWeight: number;
  }
> = {
  R: {
    label: '凡灵 · R',
    shortLabel: 'R',
    color: '#6ec498',
    glowColor: 'rgba(110, 196, 152, 0.35)',
    rateWeight: 54,
  },
  SR: {
    label: '灵兽 · SR',
    shortLabel: 'SR',
    color: '#5fa8f5',
    glowColor: 'rgba(95, 168, 245, 0.45)',
    rateWeight: 30,
  },
  SSR: {
    label: '圣兽 · SSR',
    shortLabel: 'SSR',
    color: '#b876ff',
    glowColor: 'rgba(184, 118, 255, 0.55)',
    rateWeight: 12,
  },
  UR: {
    label: '太古 · UR',
    shortLabel: 'UR',
    color: '#f5b841',
    glowColor: 'rgba(245, 184, 65, 0.65)',
    rateWeight: 3.2,
  },
  SP: {
    label: '鸿蒙 · SP',
    shortLabel: 'SP',
    color: '#ff5d6c',
    glowColor: 'rgba(255, 93, 108, 0.75)',
    rateWeight: 0.8,
  },
};

export const ROLE_META: Record<
  BeastRole,
  {
    name: string;
    shortName: string;
    color: string;
    description: string;
  }
> = {
  tank: {
    name: '镇岳·守护',
    shortName: '坦',
    color: '#5ca4d6',
    description: '高气血高防御，稳居前排吸收伤害并施加护盾。',
  },
  warrior: {
    name: '破军·战将',
    shortName: '战',
    color: '#e08b43',
    description: '攻守兼备，擅长前排破甲、吸血与持续强攻。',
  },
  mage: {
    name: '焚天·法尊',
    shortName: '法',
    color: '#b56fe8',
    description: '掌控五行天灾与群攻秘术，倾泻毁天灭地之力。',
  },
  assassin: {
    name: '幽影·刺客',
    shortName: '刺',
    color: '#e35666',
    description: '极速高暴，专精点杀敌阵后排与残血目标。',
  },
  support: {
    name: '济世·灵祝',
    shortName: '辅',
    color: '#52c48c',
    description: '治疗伤势、提供护盾与全军攻防增益。',
  },
};

export const BONDS: BondDef[] = [
  // 5 阵营共鸣羁绊
  {
    id: 'bond_faction_sihai',
    name: '四海同潮',
    description: '上阵3名四海归墟异兽：全军生命+12%，防御+10%。',
    type: 'faction',
    requiredFaction: 'sihai',
    requiredCount: 3,
    bonuses: { hpPct: 12, defPct: 10 },
  },
  {
    id: 'bond_faction_bahuang',
    name: '八荒凶威',
    description: '上阵3名八荒凶煞异兽：全军攻击+12%，暴击+8%。',
    type: 'faction',
    requiredFaction: 'bahuang',
    requiredCount: 3,
    bonuses: { atkPct: 12, critPct: 8 },
  },
  {
    id: 'bond_faction_jiuzhou',
    name: '九州瑞气',
    description: '上阵3名九州灵脉异兽：全军生命+10%，攻击+10%，速度+8。',
    type: 'faction',
    requiredFaction: 'jiuzhou',
    requiredCount: 3,
    bonuses: { hpPct: 10, atkPct: 10, spdFlat: 8 },
  },
  {
    id: 'bond_faction_taigu',
    name: '太古神诏',
    description: '上阵3名太古洪荒异兽：全军攻击+14%，生命+10%。',
    type: 'faction',
    requiredFaction: 'taigu',
    requiredCount: 3,
    bonuses: { atkPct: 14, hpPct: 10 },
  },
  {
    id: 'bond_faction_hundun',
    name: '混沌太初',
    description: '上阵2名混沌太初异兽：全军生命+14%，攻击+14%，速度+10。',
    type: 'faction',
    requiredFaction: 'hundun',
    requiredCount: 2,
    bonuses: { hpPct: 14, atkPct: 14, spdFlat: 10 },
  },

  // 7 传奇上古羁绊
  {
    id: 'bond_sixiong',
    name: '四大凶兽',
    description: '饕餮、穷奇、梼杌、混沌齐聚战阵：全军攻击+20%，暴击+10%。',
    type: 'synergy',
    requiredTemplateIds: ['taotie', 'qiongqi', 'taowu', 'hundun'],
    bonuses: { atkPct: 20, critPct: 10 },
  },
  {
    id: 'bond_sixiang',
    name: '四象圣兽',
    description: '青龙、朱雀、白虎、玄武共镇四方：全军生命+18%，防御+18%，攻击+15%。',
    type: 'synergy',
    requiredTemplateIds: ['qinglong', 'zhuque', 'baihu', 'xuanwu'],
    bonuses: { hpPct: 18, defPct: 18, atkPct: 15 },
  },
  {
    id: 'bond_honghuang_gushen',
    name: '洪荒古神',
    description: '烛龙、应龙、鲲鹏同出洪荒：全军攻击+22%，速度+14。',
    type: 'synergy',
    requiredTemplateIds: ['zhulong', 'yinglong', 'kunpeng'],
    bonuses: { atkPct: 22, spdFlat: 14 },
  },
  {
    id: 'bond_qingqiu_meiying',
    name: '青丘瑞影',
    description: '九尾狐、白泽、麒麟共佑九州：全军生命+16%，防御+14%，攻击+12%。',
    type: 'synergy',
    requiredTemplateIds: ['jiuweihu', 'baize', 'qilin'],
    bonuses: { hpPct: 16, defPct: 14, atkPct: 12 },
  },
  {
    id: 'bond_shanhai_zhenshou',
    name: '山海镇守',
    description: '陆吾、刑天、英招同守帝圃：全军生命+14%，防御+14%，攻击+12%。',
    type: 'synergy',
    requiredTemplateIds: ['luwu', 'xingtian', 'yingzhao'],
    bonuses: { hpPct: 14, defPct: 14, atkPct: 12 },
  },
  {
    id: 'bond_yanyi_fentian',
    name: '炎翼焚天',
    description: '朱雀、毕方、重明鸟同振火羽：全军攻击+16%，速度+10，暴击+6%。',
    type: 'synergy',
    requiredTemplateIds: ['zhuque', 'bifang', 'chongmingniao'],
    bonuses: { atkPct: 16, spdFlat: 10, critPct: 6 },
  },
  {
    id: 'bond_cangming_yuanshou',
    name: '沧溟渊兽',
    description: '鲲鹏、相柳、精卫潜游深海：全军生命+15%，防御+12%，攻击+12%。',
    type: 'synergy',
    requiredTemplateIds: ['kunpeng', 'xiangliu', 'jingwei'],
    bonuses: { hpPct: 15, defPct: 12, atkPct: 12 },
  },
  {
    id: 'bond_wuxing_zuwu',
    name: '五行祖巫',
    description: '祝融、共工、句芒、蓐收、后土五方大巫齐聚：全军生命+22%，攻击+22%，防御+20%。',
    type: 'synergy',
    requiredTemplateIds: ['zhurong', 'gonggong', 'jumang', 'rushou', 'houtu'],
    bonuses: { hpPct: 22, atkPct: 22, defPct: 20 },
  },
  {
    id: 'bond_taigu_zhizun',
    name: '太古至尊',
    description: '东皇太一、女娲灵影、烛龙共临尘世：全军攻击+24%，生命+18%，速度+16。',
    type: 'synergy',
    requiredTemplateIds: ['donghuangtaiyi', 'nuwa', 'zhulong'],
    bonuses: { atkPct: 24, hpPct: 18, spdFlat: 16 },
  },
  {
    id: 'bond_shuibo_youming',
    name: '水伯幽冥',
    description: '共工、玄冥、相柳共掀沧溟寒潮：全军攻击+16%，生命+14%，暴击+8%。',
    type: 'synergy',
    requiredTemplateIds: ['gonggong', 'xuanming', 'xiangliu'],
    bonuses: { atkPct: 16, hpPct: 14, critPct: 8 },
  },
  {
    id: 'bond_xuanhu_zhensha',
    name: '玄虎镇煞',
    description: '玄武、白虎一守一攻互为犄角：全军生命+8%，防御+8%，攻击+6%。',
    type: 'synergy',
    requiredTemplateIds: ['xuanwu', 'baihu'],
    bonuses: { hpPct: 8, defPct: 8, atkPct: 6 },
  },
  {
    id: 'bond_longfeng_chengxiang',
    name: '龙凤呈祥',
    description: '青龙、朱雀木火相生共鸣：全军攻击+12%，速度+8。',
    type: 'synergy',
    requiredTemplateIds: ['qinglong', 'zhuque'],
    bonuses: { atkPct: 12, spdFlat: 8 },
  },
  {
    id: 'bond_tianshan_wuyun',
    name: '天山玄音',
    description: '帝江、混沌太初音律相合：全军生命+12%，攻击+10%，速度+10。',
    type: 'synergy',
    requiredTemplateIds: ['dijiang', 'hundun'],
    bonuses: { hpPct: 12, atkPct: 10, spdFlat: 10 },
  },
  {
    id: 'bond_aoan_shuize',
    name: '水泽灵瑞',
    description: '夫诸、精卫、玄武润泽沧澜：全军生命+12%，防御+12%。',
    type: 'synergy',
    requiredTemplateIds: ['fuzhu', 'jingwei', 'xuanwu'],
    bonuses: { hpPct: 12, defPct: 12 },
  },
  {
    id: 'bond_kunlun_duyu',
    name: '昆仑奇禽',
    description: '钦原、毕方、英招巡守帝圃西山：全军攻击+12%，暴击+8%，速度+6。',
    type: 'synergy',
    requiredTemplateIds: ['qinyuan', 'bifang', 'yingzhao'],
    bonuses: { atkPct: 12, critPct: 8, spdFlat: 6 },
  },
  {
    id: 'bond_buzhou_shuihuo',
    name: '不周水火',
    description: '祝融、共工水火相激撼动天柱：全军攻击+15%，暴击+8%。',
    type: 'synergy',
    requiredTemplateIds: ['zhurong', 'gonggong'],
    bonuses: { atkPct: 15, critPct: 8 },
  },
  {
    id: 'bond_tianming_zaohua',
    name: '九歌创世',
    description: '东皇太一、女娲灵影共执造化天命：全军攻击+16%，生命+14%。',
    type: 'synergy',
    requiredTemplateIds: ['donghuangtaiyi', 'nuwa'],
    bonuses: { atkPct: 16, hpPct: 14 },
  },
];

export const QUESTS: QuestDef[] = [
  // 日常仙缘任务 (daily)
  {
    id: 'q_daily_summon_1',
    title: '初启太古坛',
    description: '累计孵化异兽蛋1次，感悟山海灵气。',
    category: 'daily',
    metric: 'summons',
    target: 1,
    rewards: { spiritStones: 500, jade: 60 },
  },
  {
    id: 'q_daily_summon_10',
    title: '十连唤真灵',
    description: '累计孵化异兽蛋10次，广纳百兽入麾下。',
    category: 'daily',
    metric: 'summons',
    target: 10,
    rewards: { spiritStones: 1200, jade: 180, eggs: 2 },
  },
  {
    id: 'q_daily_battle_1',
    title: '大荒初捷',
    description: '在山海历练或镇妖塔中获胜1场战斗。',
    category: 'daily',
    metric: 'battles_won',
    target: 1,
    rewards: { spiritStones: 600, beastExp: 500, jade: 80 },
  },
  {
    id: 'q_daily_devour_1',
    title: '炼妖壶初炼',
    description: '使用炼妖壶吞噬进化异兽1次。',
    category: 'daily',
    metric: 'devours',
    target: 1,
    rewards: { spiritStones: 800, beastExp: 600, eggs: 1 },
  },
  {
    id: 'q_daily_boss_1',
    title: '斩妖除魔',
    description: '累计挑战1次章节首领或洪荒凶兽。',
    category: 'daily',
    metric: 'boss_battles',
    target: 1,
    rewards: { spiritStones: 1000, jade: 120 },
  },
  {
    id: 'q_daily_level_6',
    title: '修为精进',
    description: '将任意1只异兽培养至6级。',
    category: 'daily',
    metric: 'max_level',
    target: 6,
    rewards: { spiritStones: 700, beastExp: 800 },
  },

  // 洪荒成就 (achievement)
  {
    id: 'q_ach_codex_5',
    title: '山海志略',
    description: '图鉴解锁达到5种不同异兽。',
    category: 'achievement',
    metric: 'codex_count',
    target: 5,
    rewards: { jade: 200, eggs: 2 },
  },
  {
    id: 'q_ach_codex_12',
    title: '博物通灵',
    description: '图鉴解锁达到12种不同异兽。',
    category: 'achievement',
    metric: 'codex_count',
    target: 12,
    rewards: { jade: 450, eggs: 5, spiritStones: 2500 },
  },
  {
    id: 'q_ach_codex_24',
    title: '山海博物卷',
    description: '图鉴解锁达到24种山海经异兽。',
    category: 'achievement',
    metric: 'codex_count',
    target: 24,
    rewards: { jade: 1000, eggs: 8, spiritStones: 6000 },
  },
  {
    id: 'q_ach_codex_32',
    title: '万灵山海全典',
    description: '集齐全部32种山海经异兽与古神图鉴！',
    category: 'achievement',
    metric: 'codex_count',
    target: 32,
    rewards: { jade: 2000, eggs: 15, spiritStones: 15000 },
  },
  {
    id: 'q_ach_battle_10',
    title: '百战不殆',
    description: '累计赢得10场战斗胜利。',
    category: 'achievement',
    metric: 'battles_won',
    target: 10,
    rewards: { spiritStones: 2000, beastExp: 1800, jade: 220 },
  },
  {
    id: 'q_ach_tower_5',
    title: '初登昆仑塔',
    description: '昆仑镇妖塔达到第5层。',
    category: 'achievement',
    metric: 'tower_floor',
    target: 5,
    rewards: { spiritStones: 1500, jade: 200, eggs: 2 },
  },
  {
    id: 'q_ach_tower_15',
    title: '镇塔尊者',
    description: '昆仑镇妖塔达到第15层。',
    category: 'achievement',
    metric: 'tower_floor',
    target: 15,
    rewards: { spiritStones: 4000, jade: 500, eggs: 5 },
  },
  {
    id: 'q_ach_devour_5',
    title: '壶天化神',
    description: '累计完成5次炼妖壶吞噬进化。',
    category: 'achievement',
    metric: 'devours',
    target: 5,
    rewards: { spiritStones: 2200, beastExp: 2000, jade: 240 },
  },
  {
    id: 'q_ach_level_20',
    title: '大妖凝丹',
    description: '将任意1只异兽培养至20级。',
    category: 'achievement',
    metric: 'max_level',
    target: 20,
    rewards: { spiritStones: 2500, beastExp: 3000, jade: 300 },
  },
  {
    id: 'q_ach_summon_50',
    title: '天命召神',
    description: '累计孵化异兽蛋50次。',
    category: 'achievement',
    metric: 'summons',
    target: 50,
    rewards: { jade: 800, eggs: 10 },
  },
  {
    id: 'q_ach_level_40',
    title: '金丹大成',
    description: '将任意1只异兽培养至40级。',
    category: 'achievement',
    metric: 'max_level',
    target: 40,
    rewards: { spiritStones: 5000, beastExp: 6000, jade: 500 },
  },
  {
    id: 'q_ach_level_80',
    title: '太古真身',
    description: '将任意1只异兽培养至80级。',
    category: 'achievement',
    metric: 'max_level',
    target: 80,
    rewards: { spiritStones: 12000, beastExp: 15000, jade: 1200 },
  },
  {
    id: 'q_ach_battle_50',
    title: '征战八荒',
    description: '累计赢得50场战斗胜利。',
    category: 'achievement',
    metric: 'battles_won',
    target: 50,
    rewards: { spiritStones: 5000, beastExp: 4500, jade: 500 },
  },
  {
    id: 'q_ach_battle_100',
    title: '山海霸主',
    description: '累计赢得100场战斗胜利。',
    category: 'achievement',
    metric: 'battles_won',
    target: 100,
    rewards: { spiritStones: 10000, beastExp: 9000, jade: 900, eggs: 5 },
  },
  {
    id: 'q_ach_tower_30',
    title: '瑶池破阵',
    description: '昆仑镇妖塔达到第30层。',
    category: 'achievement',
    metric: 'tower_floor',
    target: 30,
    rewards: { spiritStones: 7000, jade: 800, eggs: 8 },
  },
  {
    id: 'q_ach_tower_50',
    title: '昆仑绝顶',
    description: '昆仑镇妖塔达到第50层。',
    category: 'achievement',
    metric: 'tower_floor',
    target: 50,
    rewards: { spiritStones: 15000, jade: 1600, eggs: 12 },
  },
  {
    id: 'q_ach_devour_15',
    title: '吞噬炼道',
    description: '累计完成15次炼妖壶吞噬进化。',
    category: 'achievement',
    metric: 'devours',
    target: 15,
    rewards: { spiritStones: 4800, beastExp: 4500, jade: 480 },
  },
  {
    id: 'q_ach_devour_30',
    title: '洪荒造化',
    description: '累计完成30次炼妖壶吞噬进化。',
    category: 'achievement',
    metric: 'devours',
    target: 30,
    rewards: { spiritStones: 9000, beastExp: 8500, jade: 900, eggs: 5 },
  },
  {
    id: 'q_ach_summon_100',
    title: '百灵来朝',
    description: '累计孵化异兽蛋100次。',
    category: 'achievement',
    metric: 'summons',
    target: 100,
    rewards: { jade: 1600, eggs: 15, spiritStones: 8000 },
  },
  {
    id: 'q_ach_boss_5',
    title: '讨伐凶威',
    description: '累计挑战5次章节首领或洪荒凶兽。',
    category: 'achievement',
    metric: 'boss_battles',
    target: 5,
    rewards: { spiritStones: 4500, jade: 500, eggs: 3 },
  },
];

export const ADVENTURE_EVENTS: AdventureEvent[] = [
  {
    id: 'adv_qingqiu_fox',
    title: '青丘雾遇白狐',
    description: '晨雾漫过青丘山麓，一只三尾灵狐叼着枚泛紫光的异兽卵驻足回望，似在试探你的善意。',
    backdrop: 'nanshan',
    choices: [
      {
        label: '赠以随身灵石结缘',
        description: '它欣然跃入密林，留下古卵与清灵之气。',
        rewards: { spiritStones: 600, eggs: 2, jade: 80 },
      },
      {
        label: '盘坐共修狐火灵脉',
        description: '灵气涌入周身经脉，修为大涨。',
        rewards: { beastExp: 1200, spiritStones: 400 },
      },
    ],
  },
  {
    id: 'adv_kunlun_yao',
    title: '昆仑玄圃采仙草',
    description: '行至昆仑之丘的帝之玄圃，守园神将英招暂离巡狩，灵池边芝草流萤闪烁。',
    backdrop: 'kunlun',
    choices: [
      {
        label: '采撷千年玉芝炼丹',
        description: '化作精纯修为丹，助麾下异兽突破。',
        rewards: { beastExp: 1500, spiritStones: 500 },
      },
      {
        label: '掬一捧瑶池玉髓',
        description: '获赠仙玉与灵石，神清气爽。',
        rewards: { jade: 180, spiritStones: 700 },
      },
      {
        label: '探寻草丛中的异兽残卵',
        description: '竟带回一枚蕴含灵兽生机的珍稀兽卵！',
        rewards: { eggs: 1, spiritStones: 300 },
        guaranteedRarity: 'SR',
      },
    ],
  },
  {
    id: 'adv_beiming_tide',
    title: '北冥退潮遗宝',
    description: '归墟大海罕见退潮，礁石间搁浅着一面刻满鲲鹏符文的古铜宝镜与若干沉海异卵。',
    backdrop: 'guixu',
    choices: [
      {
        label: '拓印铜镜古文悟道',
        description: '领悟北冥吐纳法门，收获海量修为丹与仙玉。',
        rewards: { beastExp: 1400, jade: 140 },
      },
      {
        label: '收拢礁石间的异兽卵',
        description: '一口气拾获3枚太古异兽卵！',
        rewards: { eggs: 3, spiritStones: 400 },
      },
    ],
  },
  {
    id: 'adv_taigu_ding',
    title: '大荒古鼎残纹',
    description: '大荒裂谷中矗立着半截青铜巨鼎，鼎腹饕餮纹路微亮，似有太古凶煞残魂未散。',
    backdrop: 'dahuang',
    choices: [
      {
        label: '以灵识镇压共鸣',
        description: '汲取鼎中磅礴灵石与仙玉。',
        rewards: { spiritStones: 1400, jade: 150 },
      },
      {
        label: '引炼妖壶吸纳残焰',
        description: '炼化精纯妖气化作大量修为丹。',
        rewards: { beastExp: 1800, eggs: 1 },
      },
    ],
  },
  {
    id: 'adv_xishan_feather',
    title: '章莪山离火遗羽',
    description: '西山深处火云翻涌，一株枯桐枝头悬着几片不灭的赤红神羽，疑为朱雀或毕方蜕下。',
    backdrop: 'xishan',
    choices: [
      {
        label: '收起火羽炼制符篆',
        description: '化作大量仙玉与灵石储备。',
        rewards: { jade: 200, spiritStones: 800 },
      },
      {
        label: '借火灵孵化灵卵',
        description: '炽热火气催熟兽卵，当场召出一只灵兽！',
        rewards: { beastExp: 800 },
        guaranteedRarity: 'SR',
      },
    ],
  },
  {
    id: 'adv_jingwei_pebble',
    title: '东海精卫借石',
    description: '海风呼啸，精卫鸟衔着西山五色石掠过船头，因体力将尽停在桅杆歇息。',
    backdrop: 'guixu',
    choices: [
      {
        label: '助她一臂投石填海',
        description: '海浪回涌送上五色灵石与精卫馈赠。',
        rewards: { spiritStones: 1100, eggs: 2 },
      },
      {
        label: '聆听发鸠山旧歌',
        description: '道心通明，获赠仙玉与修为丹。',
        rewards: { jade: 160, beastExp: 1000 },
      },
    ],
  },
  {
    id: 'adv_baize_scroll',
    title: '海滨偶遇白泽残卷',
    description: '礁岸古亭中遗落一页《白泽精怪图》残卷，墨迹尚湿，正映照着山海百兽生克之理。',
    backdrop: 'nanshan',
    choices: [
      {
        label: '仔细研读百妖弱点',
        description: '战阵理解精进，获赠仙玉与海量修为。',
        rewards: { jade: 180, beastExp: 1600 },
      },
      {
        label: '依图索骥寻觅古卵',
        description: '按图在石隙寻出两枚沉睡兽卵。',
        rewards: { eggs: 2, spiritStones: 600 },
      },
    ],
  },
  {
    id: 'adv_xingtian_axe',
    title: '常羊山古战斧鸣',
    description: '山腰石壁插着半柄生锈铜戚，每当风吹便发出低沉战鼓般的嗡鸣，震得气血翻涌。',
    backdrop: 'xishan',
    choices: [
      {
        label: '观摩斧痕领悟战意',
        description: '战斗领悟暴涨，收获修为丹与灵石。',
        rewards: { beastExp: 1700, spiritStones: 900 },
      },
      {
        label: '撬开石壁暗格',
        description: '发现古战遗留仙玉与异兽卵。',
        rewards: { jade: 150, eggs: 2 },
      },
    ],
  },
  {
    id: 'adv_tianchi_star',
    title: '瑶池星陨夜降',
    description: '夜幕垂落昆仑，七颗星辰化作流光坠入天池，池水翻金涌翠，引来百兽齐鸣。',
    backdrop: 'kunlun',
    choices: [
      {
        label: '掬饮星辉池水',
        description: '仙玉充盈，修为凝实。',
        rewards: { jade: 240, beastExp: 1100 },
      },
      {
        label: '收取池底星陨石',
        description: '炼成大量灵石并得2枚星光兽卵。',
        rewards: { spiritStones: 1500, eggs: 2 },
      },
    ],
  },
  {
    id: 'adv_hundun_music',
    title: '天山无相神舞',
    description: '迷雾深处传来空灵古乐，一团似有六足四翼的赤光在云端踏节而舞，令人忘却尘嚣。',
    backdrop: 'dahuang',
    choices: [
      {
        label: '合拍击节同舞一曲',
        description: '神灵大悦，降下珍贵仙玉与灵兽感应！',
        rewards: { jade: 220, spiritStones: 800 },
        guaranteedRarity: 'SSR',
      },
      {
        label: '静坐聆听太初音律',
        description: '神魂澄澈，获赠海量修为丹与灵石。',
        rewards: { beastExp: 2000, spiritStones: 1000 },
      },
    ],
  },
  {
    id: 'adv_guixu_needle',
    title: '归墟海眼得神铁残片',
    description: '归墟深渊漩涡暂息，海底露出大禹治水时测海定澜留下的玄铁残片与两枚被灵潮滋养的古卵。',
    backdrop: 'guixu',
    choices: [
      {
        label: '祭起灵识炼化神铁余辉',
        description: '浩瀚沧溟灵气入体，灵石与仙玉丰盈。',
        rewards: { spiritStones: 1600, jade: 180 },
      },
      {
        label: '唤醒漩涡边的灵潮古卵',
        description: '携回深海珍稀异兽蛋与精纯修为丹。',
        rewards: { eggs: 2, beastExp: 1400 },
      },
    ],
  },
  {
    id: 'adv_xuanyuan_qin',
    title: '轩辕台听古琴余韵',
    description: '大荒之西轩辕之丘上，云散风停，竟有太古伏羲瑶琴的清越余音在石台间回荡不绝。',
    backdrop: 'xishan',
    choices: [
      {
        label: '抚琴和弦感应天音',
        description: '古琴清辉凝结为仙玉与太古灵兽之契！',
        rewards: { jade: 240, spiritStones: 900 },
        guaranteedRarity: 'SSR',
      },
      {
        label: '盘膝吐纳宫商五音',
        description: '修为与灵力同步精进，身心俱畅。',
        rewards: { beastExp: 2200, spiritStones: 1100 },
      },
    ],
  },
];

export const STANCES: FormationStanceDef[] = [
  {
    id: 'bagua',
    name: '八卦玄武阵',
    subtitle: '稳守反击',
    description: '前排生命+6%、防御+8%；后排生命+4%、攻击+4%。攻守兼备的太古常阵。',
    frontBonus: { hpPct: 6, defPct: 8 },
    backBonus: { hpPct: 4, atkPct: 4 },
    teamBonus: {},
  },
  {
    id: 'fengshi',
    name: '锋矢破军阵',
    subtitle: '锐不可当',
    description: '前排防御+12%；后排攻击+12%。前盾后矛，最大化输出爆发。',
    frontBonus: { defPct: 12 },
    backBonus: { atkPct: 12 },
    teamBonus: {},
  },
  {
    id: 'heyi',
    name: '鹤翼疾风阵',
    subtitle: '先发制人',
    description: '前后排攻击+5%；全军速度+12、暴击+6%。抢占先手奇袭克敌。',
    frontBonus: { atkPct: 5 },
    backBonus: { atkPct: 5 },
    teamBonus: { spdFlat: 12, critPct: 6 },
  },
  {
    id: 'jiugong',
    name: '九宫聚灵阵',
    subtitle: '灵气潮汐',
    description: '前排生命+5%、后排攻击+5%；全军开局怒气+15、治疗效果+12%。',
    frontBonus: { hpPct: 5 },
    backBonus: { atkPct: 5 },
    teamBonus: { startRage: 15, healAmpPct: 12 },
  },
];

export const STANCE_MAP: Record<FormationStanceId, FormationStanceDef> =
  Object.fromEntries(STANCES.map((s) => [s.id, s])) as Record<
    FormationStanceId,
    FormationStanceDef
  >;

export const COMBO_ULTS: ComboUltDef[] = [
  {
    id: 'combo_xuanhu',
    name: '玄虎镇岳破',
    title: '玄武白虎合击',
    requiredBeastIds: ['xuanwu', 'baihu'],
    description: '玄武玄甲镇岳、白虎庚金撕空，对敌方全体造成170%重击，为全军施加18%护盾并有概率破甲。',
    vfxStyle: 'gold',
    multiplier: 1.7,
    bonusShieldPct: 18,
    bonusEffect: 'debuff_def',
  },
  {
    id: 'combo_sixiang',
    name: '龙凤焚苍穹',
    title: '青龙朱雀合击',
    requiredBeastIds: ['qinglong', 'zhuque'],
    description: '青龙乘风破云、朱雀倾泻南明离火，对敌方全体造成185%木火交融伤害并附带猛烈灼烧。',
    vfxStyle: 'fire',
    multiplier: 1.85,
    bonusEffect: 'burn',
  },
  {
    id: 'combo_taichu',
    name: '太初吞天噬',
    title: '饕餮混沌合击',
    requiredBeastIds: ['taotie', 'hundun'],
    description: '混沌掩覆天地、饕餮张口噬灵，对敌方全体造成200%虚无湮灭伤害，强力破防并吸血续航。',
    vfxStyle: 'void',
    multiplier: 2.0,
    bonusHealPct: 14,
    bonusEffect: 'debuff_def',
  },
  {
    id: 'combo_qingqiu',
    name: '九霄青丘劫',
    title: '应龙九尾狐合击',
    requiredBeastIds: ['yinglong', 'jiuweihu'],
    description: '应龙九霄引雷、九尾狐燃起倾城狐焰，对敌方全体造成195%雷火天劫并有概率麻痹眩晕。',
    vfxStyle: 'thunder',
    multiplier: 1.95,
    bonusEffect: 'stun',
  },
  {
    id: 'combo_minghai',
    name: '冥海烛照劫',
    title: '鲲鹏烛龙合击',
    requiredBeastIds: ['kunpeng', 'zhulong'],
    description: '鲲鹏掀起万里归墟怒涛、烛龙睁目引动极昼神火，对敌方全体造成205%海天灭世伤害并附带灼烧。',
    vfxStyle: 'water',
    multiplier: 2.05,
    bonusEffect: 'burn',
  },
  {
    id: 'combo_kaitian',
    name: '混沌开天诏',
    title: '东皇太一女娲合击',
    requiredBeastIds: ['donghuangtaiyi', 'nuwa'],
    description: '太一钟响震破苍穹、女娲五彩神石护佑苍生，对敌方全体造成210%创世神威并为全军回血与加盾。',
    vfxStyle: 'gold',
    multiplier: 2.1,
    bonusHealPct: 18,
    bonusShieldPct: 18,
  },
  {
    id: 'combo_buzhou',
    name: '水火不周怒',
    title: '祝融共工合击',
    requiredBeastIds: ['zhurong', 'gonggong'],
    description: '水神翻涌狂澜、火正倾泻赤焰，水火激荡撞击天柱，对敌方全体造成190%毁灭伤害并震慑眩晕。',
    vfxStyle: 'fire',
    multiplier: 1.9,
    bonusEffect: 'stun',
  },
  {
    id: 'combo_ruishou',
    name: '瑞兽天命降',
    title: '白泽麒麟合击',
    requiredBeastIds: ['baize', 'qilin'],
    description: '白泽展图明察百邪、麒麟金甲护持全军，对敌方全体造成165%圣光震击并同时恢复全队气血与凝聚护盾。',
    vfxStyle: 'jade',
    multiplier: 1.65,
    bonusHealPct: 16,
    bonusShieldPct: 20,
  },
];

export const COMBO_ULT_MAP: Record<string, ComboUltDef> = Object.fromEntries(
  COMBO_ULTS.map((c) => [c.id, c]),
);
