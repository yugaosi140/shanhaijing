import type {
  ArtifactDef,
  ChapterStage,
  EvolutionStage,
  RelicDef,
  RuneSetDef,
  RuneSetId,
  RuneSlot,
  SecretRealmDifficulty,
  StageBackdrop,
  StageEnemySpec,
} from '../types/game';

export const ARTIFACTS: ArtifactDef[] = [
  {
    id: 'donghuangzhong',
    name: '东皇钟',
    title: '天界诸神之首',
    rarity: 'SP',
    description: '开局震响太古钟声，为己方全体施加最大生命值16%(+3%/级)的玄金护盾，全军生命+8%、防御+8%。',
    passiveKind: 'team_shield_start',
    baseStatBonus: { hpPct: 8, defPct: 8 },
    effectBaseValue: 16,
    effectPerLevel: 3,
    visualColor: '#f5b841',
  },
  {
    id: 'xuanyuanjian',
    name: '轩辕剑',
    title: '圣道斩邪神兵',
    rarity: 'SP',
    description: '剑指气血低于45%的敌方目标时，额外造成20%(+4%/级)斩杀伤害，全军攻击+10%、暴击+5%。',
    passiveKind: 'execute_dmg',
    baseStatBonus: { atkPct: 10, critPct: 5 },
    effectBaseValue: 20,
    effectPerLevel: 4,
    visualColor: '#ffd76b',
  },
  {
    id: 'lianyaohu',
    name: '炼妖壶',
    title: '九黎造化奇器',
    rarity: 'UR',
    description: '赋予己方全军12%(+2%/级)攻击吸血光环，生生不息夺取敌方气血，全军攻击+7%、生命+6%。',
    passiveKind: 'lifesteal_aura',
    baseStatBonus: { atkPct: 7, hpPct: 6 },
    effectBaseValue: 12,
    effectPerLevel: 2,
    visualColor: '#9b59b6',
  },
  {
    id: 'nuwashi',
    name: '女娲石',
    title: '补天五彩灵晶',
    rarity: 'UR',
    description: '提升全军18%(+3%/级)治疗效果，且每回合初恢复全队微量气血，全军生命+10%、速度+4。',
    passiveKind: 'heal_amp',
    baseStatBonus: { hpPct: 10, spdFlat: 4 },
    effectBaseValue: 18,
    effectPerLevel: 3,
    visualColor: '#52c48c',
  },
  {
    id: 'pangufu',
    name: '盘古斧',
    title: '开天辟地巨斧',
    rarity: 'SP',
    description: '蕴含破开混沌的暴烈神威，额外提升全军15%(+3%/级)暴击伤害，全军攻击+9%、暴击+7%。',
    passiveKind: 'crit_amp',
    baseStatBonus: { atkPct: 9, critPct: 7 },
    effectBaseValue: 15,
    effectPerLevel: 3,
    visualColor: '#ff5d6c',
  },
  {
    id: 'fuxiqin',
    name: '伏羲琴',
    title: '太昊天音神琴',
    rarity: 'SSR',
    description: '琴弦轻拨鼓舞战意，战斗开始时令己方全体额外获得20(+5/级)点怒气，全军速度+8、攻击+5%。',
    passiveKind: 'team_rage_start',
    baseStatBonus: { spdFlat: 8, atkPct: 5 },
    effectBaseValue: 20,
    effectPerLevel: 5,
    visualColor: '#5fa8f5',
  },
  {
    id: 'shennongding',
    name: '神农鼎',
    title: '百草炼毒古鼎',
    rarity: 'SSR',
    description: '鼎中三昧真火与百草奇毒共鸣，强化全军灼烧与剧毒持续伤害25%(+5%/级)，全军攻击+6%、生命+6%。',
    passiveKind: 'burn_amp',
    baseStatBonus: { atkPct: 6, hpPct: 6 },
    effectBaseValue: 25,
    effectPerLevel: 5,
    visualColor: '#e66c37',
  },
  {
    id: 'kunlunjing',
    name: '昆仑镜',
    title: '时光倒转玄镜',
    rarity: 'UR',
    description: '镜光流转护持阵型，受击时反震14%(+3%/级)伤害并凝结玄盾，全军防御+12%、生命+6%。',
    passiveKind: 'reflect_shield',
    baseStatBonus: { defPct: 12, hpPct: 6 },
    effectBaseValue: 14,
    effectPerLevel: 3,
    visualColor: '#48c6ef',
  },
];

export const ARTIFACT_MAP: Record<string, ArtifactDef> = Object.fromEntries(
  ARTIFACTS.map((a) => [a.id, a]),
);

export const RELICS: RelicDef[] = [
  {
    id: 'relic_qingqiu_orb',
    name: '青丘妖丹',
    rarity: 'SSR',
    description: '凝聚千年狐灵之力，秘境中全军攻击+14%，暴击+6%。',
    bonus: { atkPct: 14, critPct: 6 },
  },
  {
    id: 'relic_beiming_scale',
    name: '北冥玄鳞',
    rarity: 'SR',
    description: '鲲鹏蜕落的寒渊巨鳞，秘境中全军生命+16%，防御+10%。',
    bonus: { hpPct: 16, defPct: 10 },
  },
  {
    id: 'relic_zhulong_ember',
    name: '钟山烛火',
    rarity: 'UR',
    description: '烛九阴口衔不灭神火残片，秘境中全军攻击+18%，暴伤+22%。',
    bonus: { atkPct: 18, critDmgPct: 22 },
  },
  {
    id: 'relic_xuanwu_shell',
    name: '北海龟甲',
    rarity: 'R',
    description: '玄武遗蜕所化灵甲，秘境中全军防御+18%，生命+8%。',
    bonus: { defPct: 18, hpPct: 8 },
  },
  {
    id: 'relic_dijiang_bell',
    name: '天山韵铃',
    rarity: 'SSR',
    description: '帝江歌舞所遗太古音铃，开局全军额外获得25点怒气，攻击+8%。',
    bonus: { startRage: 25, atkPct: 8 },
  },
  {
    id: 'relic_jingwei_stone',
    name: '西山五色石',
    rarity: 'R',
    description: '精卫衔来填海的灵石，秘境中全军生命+14%，每回合恢复4%气血。',
    bonus: { hpPct: 14, roundHealPct: 4 },
  },
  {
    id: 'relic_baihu_fang',
    name: '庚金虎牙',
    rarity: 'SR',
    description: '西方杀伐白虎牙饰，秘境中全军暴击+10%，暴伤+18%。',
    bonus: { critPct: 10, critDmgPct: 18 },
  },
  {
    id: 'relic_baize_page',
    name: '白泽真页',
    rarity: 'UR',
    description: '《白泽精怪图》失落真页，秘境中全军生命+12%、攻击+12%、防御+12%。',
    bonus: { hpPct: 12, atkPct: 12, defPct: 12 },
  },
  {
    id: 'relic_yinglong_horn',
    name: '应龙雷角',
    rarity: 'SP',
    description: '蕴含九霄神雷的太古龙角，开局怒气+30，攻击+20%，暴伤+20%。',
    bonus: { startRage: 30, atkPct: 20, critDmgPct: 20 },
  },
  {
    id: 'relic_qilin_jade',
    name: '瑞麟宝玉',
    rarity: 'SSR',
    description: '麒麟祥瑞所钟温玉，每回合恢复6%气血，防御+14%。',
    bonus: { roundHealPct: 6, defPct: 14 },
  },
  {
    id: 'relic_hundun_seed',
    name: '鸿蒙道种',
    rarity: 'SP',
    description: '天地未分时的灵种，全军生命+20%、攻击+20%、暴击+10%。',
    bonus: { hpPct: 20, atkPct: 20, critPct: 10 },
  },
  {
    id: 'relic_xingtian_seal',
    name: '干戚战印',
    rarity: 'SR',
    description: '常羊山下不屈战魂印记，秘境中全军攻击+12%，开局怒气+15。',
    bonus: { atkPct: 12, startRage: 15 },
  },
];

export const RELIC_MAP: Record<string, RelicDef> = Object.fromEntries(
  RELICS.map((r) => [r.id, r]),
);

export const REALM_DIFFICULTY_META: Record<
  SecretRealmDifficulty,
  { label: string; desc: string; rewardMult: number; statScale: number }
> = {
  normal: {
    label: '凡尘秘境',
    desc: '灵气平稳，适合初探洪荒秘藏（1.0倍奖励）。',
    rewardMult: 1.0,
    statScale: 1.0,
  },
  hard: {
    label: '太古险境',
    desc: '凶煞盘踞，全敌战力提升，收益1.4倍。',
    rewardMult: 1.4,
    statScale: 1.35,
  },
  abyss: {
    label: '混沌绝域',
    desc: '极境试炼，神魔镇守，收益暴增1.85倍。',
    rewardMult: 1.85,
    statScale: 1.75,
  },
};

const REALM_ENEMY_POOLS: Record<0 | 1 | 2 | 3 | 4, string[][]> = {
  0: [
    ['fuzhu', 'yingzhao', 'jingwei'],
    ['qinyuan', 'bifang', 'fuzhu'],
    ['yingzhao', 'chongmingniao', 'qinyuan'],
  ],
  1: [
    ['luwu', 'bifang', 'qiongqi', 'chongmingniao'],
    ['taowu', 'xiangliu', 'baihu', 'jingwei'],
    ['qinglong', 'zhuque', 'luwu', 'qinyuan'],
  ],
  2: [
    ['xuanwu', 'qinglong', 'baihu', 'chongmingniao'],
    ['taowu', 'qiongqi', 'xiangliu', 'bifang'],
    ['luwu', 'jumang', 'rushou', 'xuanming'],
  ],
  3: [
    ['qilin', 'xingtian', 'jiuweihu', 'baize', 'dijiang'],
    ['xuanwu', 'gonggong', 'zhurong', 'xiangliu', 'rushou'],
    ['taowu', 'taotie', 'qiongqi', 'xuanming', 'jumang'],
  ],
  4: [
    ['xuanwu', 'taotie', 'kunpeng', 'jiuweihu', 'baize'],
    ['qilin', 'yinglong', 'donghuangtaiyi', 'zhuque', 'zhurong'],
    ['taowu', 'xiangliu', 'hundun', 'zhulong', 'gonggong'],
  ],
};

export function getSecretRealmStage(
  layer: number,
  kind: 'battle' | 'elite' | 'boss',
  seed: number,
  difficulty: SecretRealmDifficulty = 'normal',
): ChapterStage {
  const safeLayer = Number.isFinite(layer)
    ? (Math.max(0, Math.min(4, Math.floor(layer))) as 0 | 1 | 2 | 3 | 4)
    : 0;
  const safeSeed = Number.isFinite(seed) ? Math.abs(Math.floor(seed)) || 1 : 1;
  const safeDifficulty: SecretRealmDifficulty =
    REALM_DIFFICULTY_META[difficulty] ? difficulty : 'normal';
  const diffMeta = REALM_DIFFICULTY_META[safeDifficulty];
  const pools = REALM_ENEMY_POOLS[safeLayer];
  const pool = pools[safeSeed % pools.length];
  const isBoss = kind === 'boss' || safeLayer === 4;
  const isElite = kind === 'elite';

  const baseLevels = [3, isElite ? 8 : 6, isElite ? 12 : 10, isElite ? 16 : 14, 20];
  const baseStars = [1, 2, 2, 3, 4];
  const baseEvos: EvolutionStage[] = [0, 0, 1, 1, 2];
  const baseScales = [
    0.72,
    isElite ? 0.96 : 0.86,
    isElite ? 1.12 : 1.02,
    isElite ? 1.24 : 1.15,
    1.38,
  ];

  const level = baseLevels[safeLayer];
  const stars = baseStars[safeLayer];
  const evolution = baseEvos[safeLayer];
  const layerScale = baseScales[safeLayer];

  const enemies: StageEnemySpec[] = pool.map((templateId, idx) => {
    const rawScale =
      isBoss && idx === 2 ? layerScale + 0.15 : layerScale;
    return {
      templateId,
      level: isBoss && idx === 2 ? level + 2 : level,
      stars,
      evolution,
      slotIndex: idx,
      statScale: Math.round(rawScale * diffMeta.statScale * 100) / 100,
    };
  });

  const backdrops: StageBackdrop[] = ['nanshan', 'xishan', 'kunlun', 'guixu', 'dahuang'];
  const backdrop = backdrops[safeLayer];

  const layerNames = [
    '秘境第一重·荒野前哨',
    isElite ? '秘境第二重·精英妖阵' : '秘境第二重·幽谷试炼',
    isElite ? '秘境第三重·凶煞伏兵' : '秘境第三重·古林巡狩',
    isElite ? '秘境第四重·古神守卫' : '秘境第四重·禁地深渊',
    '秘境第五重·太古绝巅首领',
  ];

  const baseStones = [450, isElite ? 850 : 650, isElite ? 1150 : 900, isElite ? 1500 : 1200, 2200];
  const baseExp = [350, isElite ? 680 : 520, isElite ? 920 : 720, isElite ? 1200 : 960, 1750];
  const baseJade = [40, isElite ? 85 : 60, isElite ? 115 : 85, isElite ? 150 : 110, 260];

  return {
    id: `realm_${safeDifficulty}_l${safeLayer}_${kind}_${safeSeed % 100}`,
    chapterIndex: 101,
    chapterName: `洪荒秘境 · ${diffMeta.label}`,
    stageIndex: safeLayer + 1,
    name: layerNames[safeLayer],
    isBoss,
    backdrop,
    enemies,
    rewards: {
      spiritStones: Math.round(baseStones[safeLayer] * diffMeta.rewardMult),
      beastExp: Math.round(baseExp[safeLayer] * diffMeta.rewardMult),
      jade: Math.round(baseJade[safeLayer] * diffMeta.rewardMult),
      eggs: isBoss ? (safeDifficulty === 'abyss' ? 3 : 2) : isElite ? 1 : undefined,
    },
    idlePerMin: {
      spiritStones: 0,
      beastExp: 0,
    },
  };
}

export const RUNE_SETS: RuneSetDef[] = [
  {
    id: 'pojun',
    name: '破军赤印',
    title: '太古战杀符',
    color: '#e65c4f',
    bonus2Desc: '2件套：攻击+12%',
    bonus4Desc: '4件套：暴击伤害+30%',
    bonus2: { atkPct: 12 },
    bonus4Kind: 'crit_dmg_amp',
  },
  {
    id: 'xuanming',
    name: '玄冥镇印',
    title: '北海不动符',
    color: '#4aa3d8',
    bonus2Desc: '2件套：生命+12%，防御+10%',
    bonus4Desc: '4件套：开局获得14%最大生命护盾',
    bonus2: { hpPct: 12, defPct: 10 },
    bonus4Kind: 'round1_shield',
  },
  {
    id: 'jifeng',
    name: '疾风翎印',
    title: '御风先机符',
    color: '#52c48c',
    bonus2Desc: '2件套：速度+14，暴击+6%',
    bonus4Desc: '4件套：开局+25怒气且速度+8',
    bonus2: { spdFlat: 14, critPct: 6 },
    bonus4Kind: 'start_rage_spd',
  },
  {
    id: 'niepan',
    name: '涅槃灵印',
    title: '南明长生符',
    color: '#f0b849',
    bonus2Desc: '2件套：生命+15%',
    bonus4Desc: '4件套：每回合结束回复6%最大生命',
    bonus2: { hpPct: 15 },
    bonus4Kind: 'round_regen',
  },
];

export const RUNE_SET_MAP: Record<RuneSetId, RuneSetDef> = Object.fromEntries(
  RUNE_SETS.map((s) => [s.id, s]),
) as Record<RuneSetId, RuneSetDef>;

export const RUNE_SLOT_META: Record<
  RuneSlot,
  { label: string; shortLabel: string; statHint: string }
> = {
  jiao: { label: '角印', shortLabel: '角', statHint: '破军·攻击' },
  zhao: { label: '爪印', shortLabel: '爪', statHint: '暴击·速攻' },
  yu: { label: '羽印', shortLabel: '羽', statHint: '身法·气血' },
  jia: { label: '甲印', shortLabel: '甲', statHint: '玄甲·防御' },
};
