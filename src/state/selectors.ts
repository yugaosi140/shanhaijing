import { ARTIFACTS, BEAST_MAP, BONDS, COMBO_ULTS, QUESTS } from '../data';
import {
  computeBeastStats,
  computeTeamPower,
  getActiveBonds,
  getActiveCombos,
  getBeastEquippedRunes,
  getExpCostForLevel,
  getStarUpCost,
  getStoneCostForLevel,
} from '../engine';
import type {
  ActiveTab,
  BondDef,
  ComboUltDef,
  EvolutionStage,
  Faction,
  GameState,
  OwnedBeast,
} from '../types/game';
import {
  computeRuneSalvageReward,
  getAllEquippedRuneUids,
  quickUpgradeFormationAction,
} from './batchActions';
import {
  applyDailyResetIfNeeded,
  computePendingIdleRewards,
  getActiveStance,
  getEquippedArtifactParam,
  getQuestProgress,
  getTodayDateString,
} from './gameActions';

export interface RedDotSummary {
  claimableQuestsCount: number;
  canCheckIn: boolean;
  canSectPray: boolean;
  canFreeFastIdle: boolean;
  canClaimIdle: boolean;
  canForgeOrUpgradeArtifact: boolean;
  starUpReadyBeastCount: number;
  canSummon: boolean;
  totalCount: number;
  tabs: Record<ActiveTab, boolean>;
}

export interface BeastUpgradeStatus {
  uid: string;
  templateId: string;
  level: number;
  stars: number;
  evolution: EvolutionStage;
  inFormation: boolean;
  slotIndex: number;
  power: number;
  isMaxLevel: boolean;
  canLevelUp: boolean;
  levelUpCost: { stones: number; expCost: number } | null;
  maxAffordableLevels: number;
  isMaxStars: boolean;
  canStarUp: boolean;
  starUpCost: {
    stones: number;
    expCost: number;
    sameTemplateNeeded: number;
    availableSameTemplateCount: number;
  } | null;
  isMaxEvolution: boolean;
  canDevourEvolve: boolean;
  nextEvolutionRequiredDevours: number;
  remainingDevoursForNextEvo: number;
  availableFodderCount: number;
  equippedRuneCount: number;
}

export interface NearActivationBondHint {
  bond: BondDef;
  kind: 'faction' | 'synergy';
  missingFaction?: Faction;
  missingTemplateIds: string[];
  ownedCandidateUids: string[];
}

export interface NearActivationComboHint {
  combo: ComboUltDef;
  missingTemplateIds: string[];
  ownedCandidateUids: string[];
}

export interface FormationSynergyReport {
  deployedUids: string[];
  totalPower: number;
  activeBonds: BondDef[];
  activeCombos: ComboUltDef[];
  nearActivationBonds: NearActivationBondHint[];
  nearActivationCombos: NearActivationComboHint[];
}

function getBeastStarUpCheck(state: GameState, beast: OwnedBeast) {
  const isMaxStars = beast.stars >= 10;
  if (isMaxStars) {
    return {
      isMaxStars: true,
      canStarUp: false,
      starUpCost: null,
    };
  }
  const cost = getStarUpCost(beast.stars);
  const sameTemplateNeeded = cost.sameTemplateNeeded ?? 0;
  const availableSameTemplateCount = state.beasts.filter(
    (b) =>
      b.uid !== beast.uid && b.templateId === beast.templateId && !b.locked
  ).length;
  const canStarUp =
    state.spiritStones >= cost.stones &&
    state.beastExpPool >= cost.expCost &&
    availableSameTemplateCount >= sameTemplateNeeded;

  return {
    isMaxStars: false,
    canStarUp,
    starUpCost: {
      stones: cost.stones,
      expCost: cost.expCost,
      sameTemplateNeeded,
      availableSameTemplateCount,
    },
  };
}

/** Computes actionable red-dot counts and per-tab indicators for the current state. */
export function getRedDotSummary(
  state: GameState,
  now = Date.now()
): RedDotSummary {
  const todayStr = getTodayDateString(now);
  const effectiveState = applyDailyResetIfNeeded(state, todayStr);

  const claimedSet = new Set(effectiveState.claimedQuestIds);
  let claimableQuestsCount = 0;
  for (const quest of QUESTS) {
    if (claimedSet.has(quest.id)) continue;
    if (getQuestProgress(effectiveState, quest.metric) >= quest.target) {
      claimableQuestsCount += 1;
    }
  }

  const canCheckIn =
    effectiveState.checkInDaysClaimed < 7 &&
    effectiveState.lastCheckInDate !== todayStr;
  const canSectPray = effectiveState.sectPrayedDate !== todayStr;
  const canFreeFastIdle = effectiveState.fastIdleUsesToday === 0;
  const canClaimIdle = computePendingIdleRewards(effectiveState, now).minutes > 0;

  const hasUnmaxedOrUnownedArtifact =
    effectiveState.artifacts.length < ARTIFACTS.length ||
    effectiveState.artifacts.some((a) => a.level < 20);
  const canForgeArtifact =
    effectiveState.artifactEssence >= 150 && hasUnmaxedOrUnownedArtifact;
  const canUpgradeAnyArtifact = effectiveState.artifacts.some(
    (a) =>
      a.level < 20 &&
      effectiveState.spiritStones >= 400 * a.level &&
      effectiveState.artifactEssence >= 80 * a.level
  );
  const canForgeOrUpgradeArtifact = canForgeArtifact || canUpgradeAnyArtifact;

  let starUpReadyBeastCount = 0;
  for (const beast of effectiveState.beasts) {
    if (getBeastStarUpCheck(effectiveState, beast).canStarUp) {
      starUpReadyBeastCount += 1;
    }
  }

  const canSummon = effectiveState.eggs >= 1;
  const hasRealmAction = Boolean(
    effectiveState.secretRealm &&
      !effectiveState.secretRealm.completed &&
      (effectiveState.secretRealm.pendingRelicChoices ||
        (effectiveState.secretRealm.merchantOffers &&
          effectiveState.secretRealm.merchantOffers.length > 0))
  );

  const totalCount =
    claimableQuestsCount +
    (canCheckIn ? 1 : 0) +
    (canSectPray ? 1 : 0) +
    (canFreeFastIdle ? 1 : 0) +
    (canClaimIdle ? 1 : 0) +
    (canForgeOrUpgradeArtifact ? 1 : 0) +
    starUpReadyBeastCount;

  return {
    claimableQuestsCount,
    canCheckIn,
    canSectPray,
    canFreeFastIdle,
    canClaimIdle,
    canForgeOrUpgradeArtifact,
    starUpReadyBeastCount,
    canSummon,
    totalCount,
    tabs: {
      home: canCheckIn || canSectPray || canFreeFastIdle || canClaimIdle,
      summon: canSummon,
      beasts: starUpReadyBeastCount > 0,
      formation: canForgeOrUpgradeArtifact,
      dungeon: hasRealmAction || effectiveState.worldBossAttemptsToday === 0,
      codex: claimableQuestsCount > 0,
    },
  };
}

/** Diagnoses level-up, star-up, and devour-evolution readiness for a single owned beast. */
export function getBeastUpgradeStatus(
  state: GameState,
  beastUid: string
): BeastUpgradeStatus | null {
  const beast = state.beasts.find((b) => b.uid === beastUid);
  if (!beast) return null;

  const isMaxLevel = beast.level >= 200;
  const levelUpCost = isMaxLevel
    ? null
    : {
        stones: getStoneCostForLevel(beast.level),
        expCost: getExpCostForLevel(beast.level),
      };

  let simLevel = beast.level;
  let simStones = state.spiritStones;
  let simExp = state.beastExpPool;
  let maxAffordableLevels = 0;
  while (simLevel < 200) {
    const expNeed = getExpCostForLevel(simLevel);
    const stoneNeed = getStoneCostForLevel(simLevel);
    if (simExp < expNeed || simStones < stoneNeed) break;
    simExp -= expNeed;
    simStones -= stoneNeed;
    simLevel += 1;
    maxAffordableLevels += 1;
  }

  const starCheck = getBeastStarUpCheck(state, beast);

  const isMaxEvolution = beast.evolution >= 3;
  const nextEvolutionRequiredDevours =
    beast.evolution === 0
      ? 2
      : beast.evolution === 1
        ? 5
        : beast.evolution === 2
          ? 10
          : 10;
  const remainingDevoursForNextEvo = isMaxEvolution
    ? 0
    : Math.max(0, nextEvolutionRequiredDevours - beast.devourCount);
  const availableFodderCount = state.beasts.filter(
    (b) => b.uid !== beast.uid && !b.locked
  ).length;
  const canDevourEvolve =
    !isMaxEvolution &&
    availableFodderCount >= Math.max(1, remainingDevoursForNextEvo);

  const slotIndex = state.formation.indexOf(beast.uid);
  const inFormation = slotIndex >= 0;

  const beastByUid = new Map(state.beasts.map((b) => [b.uid, b]));
  const deployedBeasts = state.formation
    .map((uid) => (uid ? beastByUid.get(uid) : undefined))
    .filter((b): b is OwnedBeast => Boolean(b));
  const activeBonds = inFormation ? getActiveBonds(deployedBeasts) : undefined;
  const equippedArtifact = getEquippedArtifactParam(state);
  const stance = inFormation ? getActiveStance(state) : undefined;
  const equippedRunes = getBeastEquippedRunes(
    beast.uid,
    state.runes,
    state.equippedRunes
  );

  const power = computeBeastStats(
    beast,
    state.codexUnlocked.length,
    activeBonds,
    equippedArtifact,
    undefined,
    stance,
    inFormation ? slotIndex : undefined,
    equippedRunes,
    state.sectTech
  ).power;

  return {
    uid: beast.uid,
    templateId: beast.templateId,
    level: beast.level,
    stars: beast.stars,
    evolution: beast.evolution,
    inFormation,
    slotIndex,
    power,
    isMaxLevel,
    canLevelUp: maxAffordableLevels > 0,
    levelUpCost,
    maxAffordableLevels,
    isMaxStars: starCheck.isMaxStars,
    canStarUp: starCheck.canStarUp,
    starUpCost: starCheck.starUpCost,
    isMaxEvolution,
    canDevourEvolve,
    nextEvolutionRequiredDevours,
    remainingDevoursForNextEvo,
    availableFodderCount,
    equippedRuneCount: equippedRunes.length,
  };
}

/** Reports active bonds, active combo ultimates, and 1-away potential synergies for the current formation. */
export function getFormationSynergyReport(
  state: GameState
): FormationSynergyReport {
  const beastByUid = new Map(state.beasts.map((b) => [b.uid, b]));
  const deployedBeasts: OwnedBeast[] = [];
  const slotIndices: number[] = [];

  state.formation.forEach((uid, idx) => {
    if (!uid) return;
    const beast = beastByUid.get(uid);
    if (beast) {
      deployedBeasts.push(beast);
      slotIndices.push(idx);
    }
  });

  const deployedUidSet = new Set(deployedBeasts.map((b) => b.uid));
  const deployedTemplateIds = new Set(deployedBeasts.map((b) => b.templateId));
  const factionCounts: Partial<Record<Faction, number>> = {};
  for (const b of deployedBeasts) {
    const faction = BEAST_MAP[b.templateId]?.faction;
    if (faction) {
      factionCounts[faction] = (factionCounts[faction] ?? 0) + 1;
    }
  }

  const undeployedBeasts = state.beasts.filter(
    (b) => !deployedUidSet.has(b.uid)
  );

  const activeBonds = getActiveBonds(deployedBeasts);
  const activeBondIds = new Set(activeBonds.map((b) => b.id));
  const nearActivationBonds: NearActivationBondHint[] = [];

  for (const bond of BONDS) {
    if (activeBondIds.has(bond.id)) continue;
    if (bond.type === 'faction' && bond.requiredFaction) {
      const needed = bond.requiredCount ?? 1;
      const current = factionCounts[bond.requiredFaction] ?? 0;
      if (needed - current === 1) {
        const ownedCandidateUids = undeployedBeasts
          .filter(
            (b) => BEAST_MAP[b.templateId]?.faction === bond.requiredFaction
          )
          .map((b) => b.uid);
        nearActivationBonds.push({
          bond,
          kind: 'faction',
          missingFaction: bond.requiredFaction,
          missingTemplateIds: [],
          ownedCandidateUids,
        });
      }
    } else if (bond.type === 'synergy') {
      const reqIds = bond.requiredTemplateIds ?? [];
      const missing = reqIds.filter((id) => !deployedTemplateIds.has(id));
      if (missing.length === 1) {
        const ownedCandidateUids = undeployedBeasts
          .filter((b) => b.templateId === missing[0])
          .map((b) => b.uid);
        nearActivationBonds.push({
          bond,
          kind: 'synergy',
          missingTemplateIds: missing,
          ownedCandidateUids,
        });
      }
    }
  }

  const activeCombos = getActiveCombos(deployedBeasts);
  const activeComboIds = new Set(activeCombos.map((c) => c.id));
  const nearActivationCombos: NearActivationComboHint[] = [];

  for (const combo of COMBO_ULTS) {
    if (activeComboIds.has(combo.id)) continue;
    const missing = combo.requiredBeastIds.filter(
      (id) => !deployedTemplateIds.has(id)
    );
    if (missing.length === 1) {
      const ownedCandidateUids = undeployedBeasts
        .filter((b) => b.templateId === missing[0])
        .map((b) => b.uid);
      nearActivationCombos.push({
        combo,
        missingTemplateIds: missing,
        ownedCandidateUids,
      });
    }
  }

  const totalPower = computeTeamPower(
    deployedBeasts,
    state.codexUnlocked.length,
    getEquippedArtifactParam(state),
    undefined,
    getActiveStance(state),
    { runes: state.runes, equippedRunes: state.equippedRunes },
    state.sectTech,
    slotIndices
  );

  return {
    deployedUids: deployedBeasts.map((b) => b.uid),
    totalPower,
    activeBonds,
    activeCombos,
    nearActivationBonds,
    nearActivationCombos,
  };
}

export interface BatchRecommendations {
  salvageableRRunesCount: number;
  salvageableRRewards: { spiritStones: number; artifactEssence: number };
  salvageableSRRunesCount: number;
  salvageableSRRewards: { spiritStones: number; artifactEssence: number };
  canQuickUpgradeFormation: boolean;
  lowestDeployedLevel: number | null;
  quickUpgradeAffordableSteps: number;
  devourableRFodderCount: number;
  devourableSRFodderCount: number;
  savedPresetCount: number;
  recentBattleCount: number;
}

/** Computes batch QoL recommendations (salvageable runes, quick-upgrade potential, fodder count, presets & history). */
export function getBatchRecommendations(
  state: GameState
): BatchRecommendations {
  const equippedRunes = getAllEquippedRuneUids(state);
  let salvageableRRunesCount = 0;
  let rStones = 0;
  let rEssence = 0;
  let salvageableSRRunesCount = 0;
  let srStones = 0;
  let srEssence = 0;

  for (const rune of state.runes) {
    if (equippedRunes.has(rune.uid)) continue;
    if (rune.rarity === 'R' || rune.rarity === 'SR') {
      const reward = computeRuneSalvageReward(rune);
      salvageableSRRunesCount += 1;
      srStones += reward.spiritStones;
      srEssence += reward.artifactEssence;
      if (rune.rarity === 'R') {
        salvageableRRunesCount += 1;
        rStones += reward.spiritStones;
        rEssence += reward.artifactEssence;
      }
    }
  }

  const beastByUid = new Map(state.beasts.map((b) => [b.uid, b]));
  const deployedSet = new Set(
    state.formation.filter((u): u is string => Boolean(u))
  );
  let lowestDeployedLevel: number | null = null;
  for (const uid of deployedSet) {
    const b = beastByUid.get(uid);
    if (!b) continue;
    if (lowestDeployedLevel === null || b.level < lowestDeployedLevel) {
      lowestDeployedLevel = b.level;
    }
  }

  const quickUpgradeSim = quickUpgradeFormationAction(state, 20);

  let devourableRFodderCount = 0;
  let devourableSRFodderCount = 0;
  for (const b of state.beasts) {
    if (b.locked || deployedSet.has(b.uid)) continue;
    const rarity = BEAST_MAP[b.templateId]?.rarity;
    if (rarity === 'R') {
      devourableRFodderCount += 1;
      devourableSRFodderCount += 1;
    } else if (rarity === 'SR') {
      devourableSRFodderCount += 1;
    }
  }

  return {
    salvageableRRunesCount,
    salvageableRRewards: { spiritStones: rStones, artifactEssence: rEssence },
    salvageableSRRunesCount,
    salvageableSRRewards: { spiritStones: srStones, artifactEssence: srEssence },
    canQuickUpgradeFormation: quickUpgradeSim.upgradedSteps > 0,
    lowestDeployedLevel,
    quickUpgradeAffordableSteps: quickUpgradeSim.upgradedSteps,
    devourableRFodderCount,
    devourableSRFodderCount,
    savedPresetCount: state.formationPresets?.length ?? 0,
    recentBattleCount: state.recentBattles?.length ?? 0,
  };
}
