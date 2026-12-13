import { CHAPTER_STAGES, QUESTS } from '../data';
import { getExpCostForLevel, getStarUpCost, getStoneCostForLevel } from '../engine';
import { DAILY_CHECKIN_REWARDS, createInitialState } from '../state/gameActions';

export interface LevelUpPlanSummary {
  fromLevel: number;
  toLevel: number;
  totalStones: number;
  totalExp: number;
}

export interface StarUpPlanSummary {
  fromStars: number;
  toStars: number;
  totalStones: number;
  totalExp: number;
  totalSameTemplateNeeded: number;
}

export interface ArtifactUpgradePlanSummary {
  fromLevel: number;
  toLevel: number;
  totalStones: number;
  totalEssence: number;
}

export interface ProgressionDayReport {
  days: number;
  cumulativeSpiritStones: number;
  cumulativeBeastExp: number;
  cumulativeJade: number;
  cumulativeEggs: number;
  cumulativeArtifactEssence: number;
  estimatedReachedStageIndex: number;
  estimatedFiveBeastLevel: number;
}

export function calculateLevelUpPlan(
  fromLevel: number,
  toLevel: number,
): LevelUpPlanSummary {
  const safeFrom = Number.isFinite(fromLevel) ? Math.max(1, Math.floor(fromLevel)) : 1;
  const safeTo = Number.isFinite(toLevel) ? Math.max(safeFrom, Math.floor(toLevel)) : safeFrom;

  let totalStones = 0;
  let totalExp = 0;
  for (let lv = safeFrom; lv < safeTo; lv++) {
    totalStones += getStoneCostForLevel(lv);
    totalExp += getExpCostForLevel(lv);
  }

  return {
    fromLevel: safeFrom,
    toLevel: safeTo,
    totalStones,
    totalExp,
  };
}

export function calculateStarUpPlan(
  fromStars: number,
  toStars: number,
): StarUpPlanSummary {
  const safeFrom = Number.isFinite(fromStars) ? Math.max(1, Math.floor(fromStars)) : 1;
  const safeTo = Number.isFinite(toStars)
    ? Math.max(safeFrom, Math.min(10, Math.floor(toStars)))
    : safeFrom;

  let totalStones = 0;
  let totalExp = 0;
  let totalSameTemplateNeeded = 0;
  for (let star = safeFrom; star < safeTo; star++) {
    const cost = getStarUpCost(star);
    totalStones += cost.stones;
    totalExp += cost.expCost;
    totalSameTemplateNeeded += cost.sameTemplateNeeded ?? 0;
  }

  return {
    fromStars: safeFrom,
    toStars: safeTo,
    totalStones,
    totalExp,
    totalSameTemplateNeeded,
  };
}

export function calculateArtifactUpgradePlan(
  fromLevel: number,
  toLevel: number,
): ArtifactUpgradePlanSummary {
  const safeFrom = Number.isFinite(fromLevel)
    ? Math.max(1, Math.min(20, Math.floor(fromLevel)))
    : 1;
  const safeTo = Number.isFinite(toLevel)
    ? Math.max(safeFrom, Math.min(20, Math.floor(toLevel)))
    : safeFrom;

  let totalStones = 0;
  let totalEssence = 0;
  for (let lv = safeFrom; lv < safeTo; lv++) {
    // Matches upgradeArtifactAction in src/state/gameActions.ts
    totalStones += 400 * lv;
    totalEssence += 80 * lv;
  }

  return {
    fromLevel: safeFrom,
    toLevel: safeTo,
    totalStones,
    totalEssence,
  };
}

export function simulateProgressionEconomy(days: number): ProgressionDayReport {
  const safeDays = Number.isFinite(days) ? Math.max(1, Math.min(90, Math.floor(days))) : 1;
  const init = createInitialState(1700000000000);

  let stones = init.spiritStones;
  let exp = init.beastExpPool;
  let jade = init.jade;
  let eggs = init.eggs;
  let essence = init.artifactEssence;

  // Approximate stage push curve over N days of normal active play
  let stageIdx = 0;
  const maxStageIdx = CHAPTER_STAGES.length - 1;

  for (let d = 1; d <= safeDays; d++) {
    // 1. 7-day check-in (first 7 days)
    if (d <= DAILY_CHECKIN_REWARDS.length) {
      const reward = DAILY_CHECKIN_REWARDS[d - 1];
      stones += reward.spiritStones ?? 0;
      exp += reward.beastExp ?? 0;
      jade += reward.jade ?? 0;
      eggs += reward.eggs ?? 0;
      essence += reward.artifactEssence ?? 0;
    }

    // 2. Daily sect pray (+600 stones, +60 jade)
    stones += 600;
    jade += 60;

    // 3. Stage clears (~4 stages per day until cap) + idle (12h active/offline + 1 free 2h fast idle)
    const stagesClearedToday = Math.min(4, maxStageIdx - stageIdx);
    for (let s = 0; s < stagesClearedToday; s++) {
      const st = CHAPTER_STAGES[stageIdx + s];
      stones += st.rewards.spiritStones;
      exp += st.rewards.beastExp;
      jade += st.rewards.jade ?? 0;
      eggs += st.rewards.eggs ?? 0;
    }
    stageIdx = Math.min(maxStageIdx, stageIdx + stagesClearedToday);

    const currentStage = CHAPTER_STAGES[stageIdx];
    const idleMinutes = 12 * 60 + 120; // 12h offline/idle + 1 free fast idle (120m)
    stones += currentStage.idlePerMin.spiritStones * idleMinutes;
    exp += currentStage.idlePerMin.beastExp * idleMinutes;

    // 4. Daily world boss & arena rough contribution
    stones += 1800;
    exp += 1200;
    jade += 120;
    essence += 120;
  }

  // Add unlocked milestone quests proportionally
  const questShare = Math.min(1, safeDays / 10);
  for (const q of QUESTS) {
    if (q.category === 'daily' || safeDays >= 3) {
      stones += Math.round((q.rewards.spiritStones ?? 0) * questShare);
      exp += Math.round((q.rewards.beastExp ?? 0) * questShare);
      jade += Math.round((q.rewards.jade ?? 0) * questShare);
      eggs += Math.round((q.rewards.eggs ?? 0) * questShare);
    }
  }

  // Estimate achievable uniform level for a 5-beast core team
  const stonesPerBeast = Math.floor(stones / 5);
  const expPerBeast = Math.floor(exp / 5);
  let lv = 1;
  let usedStones = 0;
  let usedExp = 0;
  while (lv < 200) {
    const nextStone = getStoneCostForLevel(lv);
    const nextExp = getExpCostForLevel(lv);
    if (usedStones + nextStone > stonesPerBeast || usedExp + nextExp > expPerBeast) {
      break;
    }
    usedStones += nextStone;
    usedExp += nextExp;
    lv++;
  }

  return {
    days: safeDays,
    cumulativeSpiritStones: stones,
    cumulativeBeastExp: exp,
    cumulativeJade: jade,
    cumulativeEggs: eggs,
    cumulativeArtifactEssence: essence,
    estimatedReachedStageIndex: stageIdx,
    estimatedFiveBeastLevel: lv,
  };
}
