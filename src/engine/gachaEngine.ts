import { BEASTS, BEAST_MAP, RARITY_META } from '../data';
import type { EvolutionStage, OwnedBeast, Rarity } from '../types/game';
import { getExpCostForLevel, getStoneCostForLevel } from './statsCalculator';

const RARITY_ORDER: Rarity[] = ['R', 'SR', 'SSR', 'UR', 'SP'];

const FODDER_EXP_BASE: Record<Rarity, number> = {
  R: 120,
  SR: 260,
  SSR: 550,
  UR: 1200,
  SP: 2000,
};

const FODDER_BONUS_PCT: Record<Rarity, number> = {
  R: 1,
  SR: 2,
  SSR: 4,
  UR: 7,
  SP: 10,
};

function pickTemplateByRarity(rarity: Rarity, rng: () => number): string {
  const pool = BEASTS.filter((b) => b.rarity === rarity);
  const candidates = pool.length > 0 ? pool : BEASTS;
  const idx = Math.min(
    candidates.length - 1,
    Math.floor(rng() * candidates.length),
  );
  return candidates[idx].id;
}

function rollWeightedRarity(
  rarities: Rarity[],
  rng: () => number,
): Rarity {
  const totalWeight = rarities.reduce(
    (sum, r) => sum + (RARITY_META[r]?.rateWeight ?? 1),
    0,
  );
  let roll = rng() * totalWeight;
  for (const r of rarities) {
    roll -= RARITY_META[r]?.rateWeight ?? 1;
    if (roll <= 0) return r;
  }
  return rarities[rarities.length - 1];
}

export function rollSummon(
  count: 1 | 10,
  currentPity: number,
  rng: () => number = Math.random,
): {
  results: { templateId: string; rarity: Rarity; isNewPity: boolean }[];
  nextPity: number;
} {
  let pity = Number.isFinite(currentPity)
    ? Math.max(0, Math.floor(currentPity))
    : 0;
  const results: { templateId: string; rarity: Rarity; isNewPity: boolean }[] =
    [];

  for (let i = 0; i < count; i++) {
    pity += 1;
    let rarity: Rarity;
    let isNewPity = false;

    if (pity >= 50) {
      rarity = rollWeightedRarity(['UR', 'SP'], rng);
      isNewPity = true;
      pity = 0;
    } else {
      rarity = rollWeightedRarity(RARITY_ORDER, rng);
      if (rarity === 'UR' || rarity === 'SP') {
        pity = 0;
      }
    }

    results.push({
      templateId: pickTemplateByRarity(rarity, rng),
      rarity,
      isNewPity,
    });
  }

  // 10-pull guarantees at least one SR+
  if (count === 10) {
    const hasSrPlus = results.some((r) => r.rarity !== 'R');
    if (!hasSrPlus) {
      const upgradedRarity = rollWeightedRarity(['SR', 'SSR'], rng);
      const lastIdx = results.length - 1;
      results[lastIdx] = {
        templateId: pickTemplateByRarity(upgradedRarity, rng),
        rarity: upgradedRarity,
        isNewPity: results[lastIdx].isNewPity,
      };
    }
  }

  return {
    results,
    nextPity: pity,
  };
}

function getEvolutionForDevourCount(devourCount: number): EvolutionStage {
  if (devourCount >= 10) return 3;
  if (devourCount >= 5) return 2;
  if (devourCount >= 2) return 1;
  return 0;
}

export function calculateDevourResult(
  target: OwnedBeast,
  fodder: OwnedBeast[],
): {
  updated: OwnedBeast;
  evolved: boolean;
  newEvolution: EvolutionStage;
  expGained: number;
  bonusGainedPct: number;
} {
  const safeTargetLevel = Number.isFinite(target.level)
    ? Math.max(1, Math.floor(target.level))
    : 1;
  const safeTargetExp = Number.isFinite(target.exp)
    ? Math.max(0, Math.floor(target.exp))
    : 0;
  const safeTargetDevourCount = Number.isFinite(target.devourCount)
    ? Math.max(0, Math.floor(target.devourCount))
    : 0;
  const safeTargetBonusPct = Number.isFinite(target.devourBonusPct)
    ? Math.max(0, target.devourBonusPct)
    : 0;
  const safeTargetEvo = (
    Number.isFinite(target.evolution)
      ? Math.max(0, Math.min(3, Math.floor(target.evolution)))
      : 0
  ) as EvolutionStage;

  if (fodder.length === 0) {
    return {
      updated: {
        ...target,
        level: safeTargetLevel,
        exp: safeTargetExp,
        evolution: safeTargetEvo,
        devourCount: safeTargetDevourCount,
        devourBonusPct: safeTargetBonusPct,
      },
      evolved: false,
      newEvolution: safeTargetEvo,
      expGained: 0,
      bonusGainedPct: 0,
    };
  }

  let expGained = 0;
  let bonusGainedPct = 0;

  for (const item of fodder) {
    const tpl = BEAST_MAP[item.templateId];
    const rarity: Rarity = tpl?.rarity ?? 'R';
    const itemLevel = Number.isFinite(item.level)
      ? Math.max(1, Math.floor(item.level))
      : 1;
    const itemStars = Number.isFinite(item.stars)
      ? Math.max(1, Math.floor(item.stars))
      : 1;
    const itemEvo = Number.isFinite(item.evolution)
      ? Math.max(0, Math.min(3, Math.floor(item.evolution)))
      : 0;
    expGained +=
      FODDER_EXP_BASE[rarity] +
      Math.max(0, itemLevel - 1) * 40 +
      Math.max(0, itemStars - 1) * 80 +
      itemEvo * 150;
    bonusGainedPct += FODDER_BONUS_PCT[rarity];
  }

  let level = safeTargetLevel;
  let exp = safeTargetExp + expGained;
  while (level < 200) {
    const need = getExpCostForLevel(level);
    if (exp < need) break;
    exp -= need;
    level += 1;
  }

  const newDevourCount = safeTargetDevourCount + fodder.length;
  const thresholdStage = getEvolutionForDevourCount(newDevourCount);
  const newEvolution = Math.max(
    safeTargetEvo,
    thresholdStage,
  ) as EvolutionStage;

  const updated: OwnedBeast = {
    ...target,
    level,
    exp,
    evolution: newEvolution,
    devourCount: newDevourCount,
    devourBonusPct: safeTargetBonusPct + bonusGainedPct,
  };

  return {
    updated,
    evolved: newEvolution > safeTargetEvo,
    newEvolution,
    expGained,
    bonusGainedPct,
  };
}

export function calculateRebirthRefund(beast: OwnedBeast): {
  spiritStones: number;
  beastExp: number;
} {
  let spiritStones = 0;
  const rawExp = Number.isFinite(beast.exp) ? beast.exp : 0;
  const rawLv = Number.isFinite(beast.level) ? beast.level : 1;
  let beastExp = Math.max(0, rawExp);
  const lv = Math.max(1, Math.floor(rawLv));

  for (let i = 1; i < lv; i++) {
    spiritStones += getStoneCostForLevel(i);
    beastExp += getExpCostForLevel(i);
  }

  return {
    spiritStones,
    beastExp,
  };
}

export interface SummonRateEntry {
  rarity: Rarity;
  label: string;
  probability: number;
  percentage: number;
}

export interface SummonRateBreakdown {
  currentPity: number;
  pityThreshold: number;
  pullsRemaining: number;
  isPityReady: boolean;
  rates: Record<Rarity, number>;
  entries: SummonRateEntry[];
}

export interface NextEvolutionPreview {
  canEvolve: boolean;
  isMaxEvolution: boolean;
  currentStage: EvolutionStage;
  nextStage: EvolutionStage | null;
  currentName: string;
  nextName: string | null;
  nextTitle: string | null;
  requiredDevourCount: number;
  remainingDevours: number;
  statMultGainPct: number;
}

export function getSummonRateBreakdown(
  currentPity: number,
): SummonRateBreakdown {
  const pityThreshold = 50;
  const safePity = Number.isFinite(currentPity)
    ? Math.max(0, Math.min(pityThreshold - 1, Math.floor(currentPity)))
    : 0;
  const isPityReady = safePity >= pityThreshold - 1;
  const pullsRemaining = Math.max(1, pityThreshold - safePity);

  const activePool: Rarity[] = isPityReady ? ['UR', 'SP'] : RARITY_ORDER;
  const totalWeight = activePool.reduce(
    (sum, r) => sum + (RARITY_META[r]?.rateWeight ?? 1),
    0,
  );

  const rates: Record<Rarity, number> = {
    R: 0,
    SR: 0,
    SSR: 0,
    UR: 0,
    SP: 0,
  };

  for (const r of activePool) {
    const prob = (RARITY_META[r]?.rateWeight ?? 1) / (totalWeight || 1);
    rates[r] = Number(prob.toFixed(6));
  }

  const entries: SummonRateEntry[] = RARITY_ORDER.map((rarity) => ({
    rarity,
    label: RARITY_META[rarity]?.label ?? rarity,
    probability: rates[rarity],
    percentage: Number((rates[rarity] * 100).toFixed(2)),
  }));

  return {
    currentPity: safePity,
    pityThreshold,
    pullsRemaining,
    isPityReady,
    rates,
    entries,
  };
}

const EVOLUTION_DEVOUR_REQUIREMENTS: Record<1 | 2 | 3, number> = {
  1: 2,
  2: 5,
  3: 10,
};

export function getNextEvolutionPreview(
  beast: OwnedBeast,
): NextEvolutionPreview {
  const tpl = BEAST_MAP[beast.templateId];
  const curStage = (
    Number.isFinite(beast.evolution)
      ? Math.max(0, Math.min(3, Math.floor(beast.evolution)))
      : 0
  ) as EvolutionStage;
  const devourCount = Number.isFinite(beast.devourCount)
    ? Math.max(0, Math.floor(beast.devourCount))
    : 0;

  const curDef = tpl?.evolutions.find((e) => e.stage === curStage);
  if (curStage >= 3) {
    return {
      canEvolve: false,
      isMaxEvolution: true,
      currentStage: curStage,
      nextStage: null,
      currentName: curDef?.name ?? tpl?.name ?? beast.templateId,
      nextName: null,
      nextTitle: null,
      requiredDevourCount: 10,
      remainingDevours: 0,
      statMultGainPct: 0,
    };
  }

  const nextStage = (curStage + 1) as 1 | 2 | 3;
  const nextDef = tpl?.evolutions.find((e) => e.stage === nextStage);
  const requiredDevourCount = EVOLUTION_DEVOUR_REQUIREMENTS[nextStage];
  const remainingDevours = Math.max(0, requiredDevourCount - devourCount);
  const curMult = curDef?.statMult ?? 1;
  const nextMult = nextDef?.statMult ?? curMult;
  const statMultGainPct = Math.max(
    0,
    Math.round((nextMult / Math.max(0.01, curMult) - 1) * 100),
  );

  return {
    canEvolve: true,
    isMaxEvolution: false,
    currentStage: curStage,
    nextStage,
    currentName: curDef?.name ?? tpl?.name ?? beast.templateId,
    nextName: nextDef?.name ?? null,
    nextTitle: nextDef?.title ?? null,
    requiredDevourCount,
    remainingDevours,
    statMultGainPct,
  };
}
