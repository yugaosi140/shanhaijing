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
  let pity = Math.max(0, Math.floor(currentPity));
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
  if (fodder.length === 0) {
    return {
      updated: { ...target },
      evolved: false,
      newEvolution: target.evolution,
      expGained: 0,
      bonusGainedPct: 0,
    };
  }

  let expGained = 0;
  let bonusGainedPct = 0;

  for (const item of fodder) {
    const tpl = BEAST_MAP[item.templateId];
    const rarity: Rarity = tpl?.rarity ?? 'R';
    expGained +=
      FODDER_EXP_BASE[rarity] +
      Math.max(0, item.level - 1) * 40 +
      Math.max(0, item.stars - 1) * 80 +
      item.evolution * 150;
    bonusGainedPct += FODDER_BONUS_PCT[rarity];
  }

  let level = target.level;
  let exp = target.exp + expGained;
  while (level < 200) {
    const need = getExpCostForLevel(level);
    if (exp < need) break;
    exp -= need;
    level += 1;
  }

  const newDevourCount = target.devourCount + fodder.length;
  const thresholdStage = getEvolutionForDevourCount(newDevourCount);
  const newEvolution = Math.max(
    target.evolution,
    thresholdStage,
  ) as EvolutionStage;

  const updated: OwnedBeast = {
    ...target,
    level,
    exp,
    evolution: newEvolution,
    devourCount: newDevourCount,
    devourBonusPct: target.devourBonusPct + bonusGainedPct,
  };

  return {
    updated,
    evolved: newEvolution > target.evolution,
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
  let beastExp = Math.max(0, beast.exp);
  const lv = Math.max(1, Math.floor(beast.level));

  for (let i = 1; i < lv; i++) {
    spiritStones += getStoneCostForLevel(i);
    beastExp += getExpCostForLevel(i);
  }

  return {
    spiritStones,
    beastExp,
  };
}
