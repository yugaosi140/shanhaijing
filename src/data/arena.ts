import type {
  ArenaRival,
  ChapterStage,
  SectTechState,
} from '../types/game';

export const ARENA_RIVALS: ArenaRival[] = [
  {
    id: 'arena_r1',
    name: '青丘散修',
    title: '山海初入弟子',
    tier: '凡境',
    rankTarget: 450,
    powerHint: 2800,
    backdrop: 'nanshan',
    enemies: [
      { templateId: 'fuzhu', level: 3, stars: 1, evolution: 0, slotIndex: 0, statScale: 0.72 },
      { templateId: 'yingzhao', level: 3, stars: 1, evolution: 0, slotIndex: 2, statScale: 0.72 },
      { templateId: 'jingwei', level: 3, stars: 1, evolution: 0, slotIndex: 4, statScale: 0.72 },
    ],
    rewardMedals: 30,
    rewardJade: 40,
  },
  {
    id: 'arena_r2',
    name: '南山猎妖人',
    title: '赤水巡林客',
    tier: '凡境',
    rankTarget: 380,
    powerHint: 4800,
    backdrop: 'nanshan',
    enemies: [
      { templateId: 'fuzhu', level: 6, stars: 1, evolution: 0, slotIndex: 0, statScale: 0.85 },
      { templateId: 'yingzhao', level: 6, stars: 1, evolution: 0, slotIndex: 1, statScale: 0.85 },
      { templateId: 'bifang', level: 6, stars: 1, evolution: 0, slotIndex: 2, statScale: 0.88 },
      { templateId: 'qinyuan', level: 6, stars: 1, evolution: 0, slotIndex: 4, statScale: 0.85 },
    ],
    rewardMedals: 40,
    rewardJade: 55,
  },
  {
    id: 'arena_r3',
    name: '西山火羽使',
    title: '章莪御火师',
    tier: '灵玄',
    rankTarget: 300,
    powerHint: 8200,
    backdrop: 'xishan',
    enemies: [
      { templateId: 'luwu', level: 10, stars: 2, evolution: 0, slotIndex: 0, statScale: 0.95 },
      { templateId: 'yingzhao', level: 10, stars: 2, evolution: 0, slotIndex: 1, statScale: 0.95 },
      { templateId: 'bifang', level: 11, stars: 2, evolution: 1, slotIndex: 2, statScale: 1.0 },
      { templateId: 'chongmingniao', level: 10, stars: 2, evolution: 0, slotIndex: 4, statScale: 0.95 },
    ],
    rewardMedals: 55,
    rewardJade: 70,
  },
  {
    id: 'arena_r4',
    name: '东海填波客',
    title: '归墟驭浪修士',
    tier: '灵玄',
    rankTarget: 230,
    powerHint: 12800,
    backdrop: 'guixu',
    enemies: [
      { templateId: 'xuanwu', level: 14, stars: 2, evolution: 1, slotIndex: 0, statScale: 1.02 },
      { templateId: 'fuzhu', level: 14, stars: 2, evolution: 1, slotIndex: 1, statScale: 1.0 },
      { templateId: 'xiangliu', level: 15, stars: 2, evolution: 1, slotIndex: 2, statScale: 1.05 },
      { templateId: 'jingwei', level: 14, stars: 2, evolution: 1, slotIndex: 4, statScale: 1.0 },
    ],
    rewardMedals: 70,
    rewardJade: 90,
  },
  {
    id: 'arena_r5',
    name: '青丘幻音仙',
    title: '涂山灵脉使',
    tier: '地煞',
    rankTarget: 170,
    powerHint: 19500,
    backdrop: 'nanshan',
    enemies: [
      { templateId: 'luwu', level: 18, stars: 3, evolution: 1, slotIndex: 0, statScale: 1.1 },
      { templateId: 'qinglong', level: 18, stars: 3, evolution: 1, slotIndex: 1, statScale: 1.12 },
      { templateId: 'jiuweihu', level: 19, stars: 3, evolution: 1, slotIndex: 2, statScale: 1.16 },
      { templateId: 'zhuque', level: 18, stars: 3, evolution: 1, slotIndex: 3, statScale: 1.12 },
      { templateId: 'chongmingniao', level: 18, stars: 3, evolution: 1, slotIndex: 4, statScale: 1.1 },
    ],
    rewardMedals: 90,
    rewardJade: 115,
  },
  {
    id: 'arena_r6',
    name: '北泽凶煞主',
    title: '八荒驭兽将',
    tier: '地煞',
    rankTarget: 120,
    powerHint: 28000,
    backdrop: 'xishan',
    enemies: [
      { templateId: 'taowu', level: 23, stars: 3, evolution: 1, slotIndex: 0, statScale: 1.2 },
      { templateId: 'xingtian', level: 23, stars: 3, evolution: 1, slotIndex: 1, statScale: 1.18 },
      { templateId: 'qiongqi', level: 24, stars: 3, evolution: 2, slotIndex: 2, statScale: 1.24 },
      { templateId: 'baihu', level: 24, stars: 3, evolution: 2, slotIndex: 3, statScale: 1.24 },
      { templateId: 'rushou', level: 23, stars: 3, evolution: 1, slotIndex: 4, statScale: 1.2 },
    ],
    rewardMedals: 115,
    rewardJade: 140,
  },
  {
    id: 'arena_r7',
    name: '昆仑守门尊',
    title: '九部天兵统领',
    tier: '天罡',
    rankTarget: 80,
    powerHint: 40000,
    backdrop: 'kunlun',
    enemies: [
      { templateId: 'qilin', level: 28, stars: 4, evolution: 2, slotIndex: 0, statScale: 1.32 },
      { templateId: 'luwu', level: 28, stars: 4, evolution: 2, slotIndex: 1, statScale: 1.3 },
      { templateId: 'baize', level: 29, stars: 4, evolution: 2, slotIndex: 2, statScale: 1.35 },
      { templateId: 'jumang', level: 28, stars: 4, evolution: 2, slotIndex: 3, statScale: 1.32 },
      { templateId: 'zhurong', level: 29, stars: 4, evolution: 2, slotIndex: 4, statScale: 1.35 },
    ],
    rewardMedals: 140,
    rewardJade: 170,
  },
  {
    id: 'arena_r8',
    name: '四象星君传人',
    title: '二十八宿阵主',
    tier: '天罡',
    rankTarget: 50,
    powerHint: 56000,
    backdrop: 'kunlun',
    enemies: [
      { templateId: 'xuanwu', level: 34, stars: 4, evolution: 2, slotIndex: 0, statScale: 1.45 },
      { templateId: 'qinglong', level: 34, stars: 4, evolution: 2, slotIndex: 1, statScale: 1.45 },
      { templateId: 'zhuque', level: 35, stars: 4, evolution: 2, slotIndex: 2, statScale: 1.48 },
      { templateId: 'baihu', level: 35, stars: 4, evolution: 2, slotIndex: 3, statScale: 1.48 },
      { templateId: 'dijiang', level: 34, stars: 4, evolution: 2, slotIndex: 4, statScale: 1.45 },
    ],
    rewardMedals: 175,
    rewardJade: 210,
  },
  {
    id: 'arena_r9',
    name: '幽冥寒渊祭司',
    title: '沧溟共水使',
    tier: '洪荒',
    rankTarget: 28,
    powerHint: 76000,
    backdrop: 'guixu',
    enemies: [
      { templateId: 'xuanwu', level: 40, stars: 4, evolution: 3, slotIndex: 0, statScale: 1.6 },
      { templateId: 'gonggong', level: 41, stars: 5, evolution: 3, slotIndex: 1, statScale: 1.65 },
      { templateId: 'kunpeng', level: 42, stars: 5, evolution: 3, slotIndex: 2, statScale: 1.7 },
      { templateId: 'xuanming', level: 40, stars: 4, evolution: 2, slotIndex: 3, statScale: 1.6 },
      { templateId: 'xiangliu', level: 40, stars: 4, evolution: 2, slotIndex: 4, statScale: 1.6 },
    ],
    rewardMedals: 215,
    rewardJade: 250,
  },
  {
    id: 'arena_r10',
    name: '五行祖巫护法',
    title: '大荒古巫宗师',
    tier: '洪荒',
    rankTarget: 12,
    powerHint: 102000,
    backdrop: 'dahuang',
    enemies: [
      { templateId: 'houtu', level: 48, stars: 5, evolution: 3, slotIndex: 0, statScale: 1.78 },
      { templateId: 'gonggong', level: 48, stars: 5, evolution: 3, slotIndex: 1, statScale: 1.78 },
      { templateId: 'zhurong', level: 49, stars: 5, evolution: 3, slotIndex: 2, statScale: 1.82 },
      { templateId: 'rushou', level: 48, stars: 5, evolution: 3, slotIndex: 3, statScale: 1.78 },
      { templateId: 'jumang', level: 48, stars: 5, evolution: 3, slotIndex: 4, statScale: 1.78 },
    ],
    rewardMedals: 260,
    rewardJade: 300,
  },
  {
    id: 'arena_r11',
    name: '四凶吞天大圣',
    title: '太初魔渊霸主',
    tier: '太古至尊',
    rankTarget: 4,
    powerHint: 135000,
    backdrop: 'dahuang',
    enemies: [
      { templateId: 'taowu', level: 56, stars: 5, evolution: 3, slotIndex: 0, statScale: 1.96 },
      { templateId: 'taotie', level: 57, stars: 5, evolution: 3, slotIndex: 1, statScale: 2.0 },
      { templateId: 'hundun', level: 58, stars: 5, evolution: 3, slotIndex: 2, statScale: 2.05 },
      { templateId: 'qiongqi', level: 56, stars: 5, evolution: 3, slotIndex: 3, statScale: 1.96 },
      { templateId: 'zhulong', level: 57, stars: 5, evolution: 3, slotIndex: 4, statScale: 2.0 },
    ],
    rewardMedals: 320,
    rewardJade: 380,
  },
  {
    id: 'arena_r12',
    name: '太古至尊·东皇神座',
    title: '山海演武榜首',
    tier: '太古至尊',
    rankTarget: 1,
    powerHint: 180000,
    backdrop: 'dahuang',
    enemies: [
      { templateId: 'houtu', level: 65, stars: 5, evolution: 3, slotIndex: 0, statScale: 2.15 },
      { templateId: 'yinglong', level: 65, stars: 5, evolution: 3, slotIndex: 1, statScale: 2.2 },
      { templateId: 'donghuangtaiyi', level: 68, stars: 5, evolution: 3, slotIndex: 2, statScale: 2.3 },
      { templateId: 'zhulong', level: 66, stars: 5, evolution: 3, slotIndex: 3, statScale: 2.22 },
      { templateId: 'nuwa', level: 66, stars: 5, evolution: 3, slotIndex: 4, statScale: 2.2 },
    ],
    rewardMedals: 420,
    rewardJade: 500,
  },
];

export const SECT_TECH_META: {
  key: keyof SectTechState;
  name: string;
  desc: string;
  perLevelText: string;
}[] = [
  {
    key: 'atkLv',
    name: '虎贲兵法',
    desc: '研习太古攻伐之道，永久提升全军基础攻击力。',
    perLevelText: '+3%/级 攻击',
  },
  {
    key: 'hpLv',
    name: '灵脉归元',
    desc: '吐纳山海地脉灵气，永久提升全军最大气血。',
    perLevelText: '+3%/级 气血',
  },
  {
    key: 'idleLv',
    name: '聚灵阵眼',
    desc: '强化山海灵脉聚灵阵，永久提升挂机灵石与修为产出。',
    perLevelText: '+8%/级 挂机产出',
  },
  {
    key: 'critLv',
    name: '天机洞察',
    desc: '推演敌阵破绽所在，永久提升全军暴击概率。',
    perLevelText: '+1.5%/级 暴击',
  },
];

export function getArenaStageFromRival(rival: ArenaRival): ChapterStage {
  const safeRank = Number.isFinite(rival.rankTarget)
    ? Math.max(1, Math.min(500, Math.floor(rival.rankTarget)))
    : 500;
  return {
    id: `arena_${rival.id}`,
    chapterIndex: 102,
    chapterName: '山海演武台',
    stageIndex: safeRank,
    name: `${rival.tier} · ${rival.name}`,
    isBoss: safeRank <= 12,
    backdrop: rival.backdrop,
    enemies: rival.enemies,
    rewards: {
      spiritStones: 350 + Math.round((500 - safeRank) * 2.5),
      beastExp: 250 + Math.round((500 - safeRank) * 1.8),
      jade: rival.rewardJade,
    },
    idlePerMin: {
      spiritStones: 0,
      beastExp: 0,
    },
  };
}

export interface ArenaShopItemMeta {
  id: 'egg' | 'essence' | 'rune';
  name: string;
  desc: string;
  costMedals: number;
}

export const ARENA_SHOP_ITEMS: ArenaShopItemMeta[] = [
  {
    id: 'essence',
    name: '太古灵萃 ×100',
    desc: '用于铸造或温养太古法宝的珍稀灵萃。',
    costMedals: 50,
  },
  {
    id: 'egg',
    name: '太古异兽蛋 ×1',
    desc: '于祭坛孵化山海异兽的玄卵。',
    costMedals: 60,
  },
  {
    id: 'rune',
    name: 'SR+ 四象符印 ×1',
    desc: '随机锻造一枚至少SR品质的四象符印。',
    costMedals: 80,
  },
];
