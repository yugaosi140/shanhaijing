import { RELICS } from '../data';
import type {
  RealmMerchantOffer,
  SecretRealmDifficulty,
  SecretRealmNode,
  SecretRealmRun,
} from '../types/game';

function createPrng(seed: number): () => number {
  let state = (seed >>> 0) || 1;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function generateSecretRealmMap(
  seed?: number,
  previousClears = 0,
  difficulty: SecretRealmDifficulty = 'normal',
): SecretRealmRun {
  const rawSeed = seed !== undefined && Number.isFinite(seed) ? seed : Date.now();
  const safeSeed = Math.abs(Math.floor(rawSeed)) || 1;
  const safeClears = Number.isFinite(previousClears)
    ? Math.max(0, Math.floor(previousClears))
    : 0;

  const nodes: SecretRealmNode[] = [
    // Layer 0: [battle, relic]
    {
      id: 'node_0_0',
      layer: 0,
      index: 0,
      kind: 'battle',
      title: '荒野试炼',
      completed: false,
      unlocked: true,
    },
    {
      id: 'node_0_1',
      layer: 0,
      index: 1,
      kind: 'relic',
      title: '太古遗匣',
      completed: false,
      unlocked: true,
    },
    // Layer 1: [elite, spring, merchant]
    {
      id: 'node_1_0',
      layer: 1,
      index: 0,
      kind: 'elite',
      title: '精英妖阵',
      completed: false,
      unlocked: false,
    },
    {
      id: 'node_1_1',
      layer: 1,
      index: 1,
      kind: 'spring',
      title: '昆仑灵泉',
      completed: false,
      unlocked: false,
    },
    {
      id: 'node_1_2',
      layer: 1,
      index: 2,
      kind: 'merchant',
      title: '云游秘商',
      completed: false,
      unlocked: false,
    },
    // Layer 2: [battle, relic, elite]
    {
      id: 'node_2_0',
      layer: 2,
      index: 0,
      kind: 'battle',
      title: '幽谷阻击',
      completed: false,
      unlocked: false,
    },
    {
      id: 'node_2_1',
      layer: 2,
      index: 1,
      kind: 'relic',
      title: '洪荒宝匣',
      completed: false,
      unlocked: false,
    },
    {
      id: 'node_2_2',
      layer: 2,
      index: 2,
      kind: 'elite',
      title: '凶煞伏阵',
      completed: false,
      unlocked: false,
    },
    // Layer 3: [spring, merchant, elite]
    {
      id: 'node_3_0',
      layer: 3,
      index: 0,
      kind: 'spring',
      title: '瑶池仙泉',
      completed: false,
      unlocked: false,
    },
    {
      id: 'node_3_1',
      layer: 3,
      index: 1,
      kind: 'merchant',
      title: '秘境珍阁',
      completed: false,
      unlocked: false,
    },
    {
      id: 'node_3_2',
      layer: 3,
      index: 2,
      kind: 'elite',
      title: '太古守护',
      completed: false,
      unlocked: false,
    },
    // Layer 4: [boss]
    {
      id: 'node_4_0',
      layer: 4,
      index: 0,
      kind: 'boss',
      title: '秘境绝巅·镇守妖尊',
      completed: false,
      unlocked: false,
    },
  ];

  return {
    seed: safeSeed,
    currentLayer: 0,
    nodes,
    relicIds: [],
    pendingRelicChoices: null,
    hpBonusPct: 0,
    completed: false,
    clearsTotal: safeClears,
    difficulty,
    merchantOffers: null,
  };
}

export function generateMerchantOffers(
  difficulty: SecretRealmDifficulty = 'normal',
  rng: () => number = Math.random,
): RealmMerchantOffer[] {
  const discount =
    difficulty === 'abyss' ? 0.85 : difficulty === 'hard' ? 0.92 : 1;
  const safeRng = () => {
    const r = rng();
    if (!Number.isFinite(r)) return 0.5;
    return Math.min(1, Math.max(0, r));
  };
  const jitter = () => 0.96 + safeRng() * 0.08;

  return [
    {
      id: 'offer_egg',
      label: '异兽蛋 x2',
      costStones: Math.max(1, Math.round(260 * discount * jitter())),
      kind: 'egg',
      bought: false,
    },
    {
      id: 'offer_essence',
      label: '太古灵萃 x100',
      costStones: Math.max(1, Math.round(240 * discount * jitter())),
      kind: 'essence',
      bought: false,
    },
    {
      id: 'offer_rune',
      label: '玄品+随机符印',
      costStones: Math.max(1, Math.round(350 * discount * jitter())),
      kind: 'rune',
      bought: false,
    },
  ];
}

export function rollRelicChoices(
  ownedRelicIds: string[],
  count = 3,
  rng?: () => number,
): string[] {
  const random = rng ?? createPrng(Date.now());
  const safeCount = Number.isFinite(count) ? Math.max(1, Math.floor(count)) : 1;
  const ownedSet = new Set(ownedRelicIds);

  const unowned = RELICS.filter((r) => !ownedSet.has(r.id)).map((r) => r.id);
  const ownedFallback = RELICS.filter((r) => ownedSet.has(r.id)).map((r) => r.id);

  const shuffle = (arr: string[]) => {
    const copy = [...arr];
    for (let i = copy.length - 1; i > 0; i--) {
      const rawR = random();
      const safeR = Number.isFinite(rawR)
        ? Math.min(0.999999999, Math.max(0, rawR))
        : 0.5;
      const j = Math.floor(safeR * (i + 1));
      const tmp = copy[i];
      copy[i] = copy[j];
      copy[j] = tmp;
    }
    return copy;
  };

  const pool = [...shuffle(unowned), ...shuffle(ownedFallback)];
  return pool.slice(0, Math.min(safeCount, pool.length));
}
