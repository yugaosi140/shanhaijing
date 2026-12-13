import {
  ARTIFACTS,
  ARTIFACT_MAP,
  BEAST_MAP,
  BONDS,
  COMBO_ULTS,
  FACTION_ADVANTAGE,
  FACTION_META,
  ROLE_META,
  STANCES,
  STANCE_MAP,
} from '../data';
import {
  computeBeastStats,
  computeTeamPower,
  getActiveBonds,
  getActiveCombos,
  getBeastEquippedRunes,
  simulateBattle,
} from '../engine';
import type {
  BeastRole,
  ChapterStage,
  FormationStanceId,
  GameState,
  OwnedBeast,
  OwnedRune,
  RelicDef,
  RuneSlot,
  SectTechState,
} from '../types/game';

export interface CounterFormationOptions {
  codexCount?: number;
  ownedArtifactIds?: string[];
  equippedArtifactLevelMap?: Record<string, number>;
  realmRelics?: RelicDef[];
  runeData?: {
    runes: OwnedRune[];
    equippedRunes: Record<string, Partial<Record<RuneSlot, string>>>;
  };
  sectTech?: SectTechState | null;
}

export interface CounterFormationRecommendation {
  formationUids: (string | null)[];
  recommendedStanceId: FormationStanceId;
  recommendedArtifactId: string | null;
  activeBondIds: string[];
  activeComboIds: string[];
  estimatedWinRate: number;
  avgRounds: number;
  reasons: string[];
}

export interface GapBondEntry {
  bondId: string;
  name: string;
  description: string;
  missingTemplateIds: string[];
}

export interface GapComboEntry {
  comboId: string;
  name: string;
  title: string;
  missingTemplateIds: string[];
}

export interface CollectionGapReport {
  completedBonds: { bondId: string; name: string }[];
  nearCompleteBonds: GapBondEntry[];
  completedCombos: { comboId: string; name: string; title: string }[];
  nearCompleteCombos: GapComboEntry[];
}

export interface StageClearReadinessReport {
  winRate: number;
  teamPower: number;
  avgDamageDealt: number;
  avgRounds: number;
  bottleneckTags: string[];
  suggestions: string[];
}

const EVAL_SEEDS = [101, 777, 2026];

function scoreBeastAgainstStage(
  beast: OwnedBeast,
  stage: ChapterStage,
  codexCount: number,
  runeData?: CounterFormationOptions['runeData'],
  sectTech?: SectTechState | null,
): number {
  const tpl = BEAST_MAP[beast.templateId];
  if (!tpl) return 0;

  const runes = runeData
    ? getBeastEquippedRunes(beast.uid, runeData.runes, runeData.equippedRunes)
    : undefined;
  const stats = computeBeastStats(
    beast,
    codexCount,
    [],
    null,
    undefined,
    null,
    undefined,
    runes,
    sectTech,
  );
  let score = stats.power;

  let counterBonus = 1;
  for (const enemy of stage.enemies) {
    const enemyTpl = BEAST_MAP[enemy.templateId];
    if (!enemyTpl) continue;
    if (FACTION_ADVANTAGE[tpl.faction] === enemyTpl.faction) {
      counterBonus += 0.1;
    } else if (FACTION_ADVANTAGE[enemyTpl.faction] === tpl.faction) {
      counterBonus -= 0.06;
    }
  }
  score *= Math.max(0.75, counterBonus);
  return score;
}

function arrangeFiveSlots(team: OwnedBeast[]): OwnedBeast[] {
  const frontWeight = (role: BeastRole): number => {
    switch (role) {
      case 'tank':
        return 5;
      case 'warrior':
        return 4;
      case 'support':
        return 2;
      case 'mage':
        return 1;
      case 'assassin':
        return 0;
    }
  };

  const sortedForFront = [...team].sort((a, b) => {
    const ra = BEAST_MAP[a.templateId]?.role ?? 'warrior';
    const rb = BEAST_MAP[b.templateId]?.role ?? 'warrior';
    return frontWeight(rb) - frontWeight(ra);
  });

  const frontCount = Math.min(2, sortedForFront.length);
  const front = sortedForFront.slice(0, frontCount);
  const back = sortedForFront.slice(frontCount);
  return [...front, ...back].slice(0, 5);
}

function selectOptimalTeam(
  ownedBeasts: OwnedBeast[],
  targetStage: ChapterStage,
  codexCount: number,
  runeData?: CounterFormationOptions['runeData'],
  sectTech?: SectTechState | null,
): OwnedBeast[] {
  if (ownedBeasts.length === 0) return [];

  const scored = [...ownedBeasts]
    .filter((b) => Boolean(BEAST_MAP[b.templateId]))
    .map((b) => ({
      beast: b,
      score: scoreBeastAgainstStage(b, targetStage, codexCount, runeData, sectTech),
    }))
    .sort((a, b) => b.score - a.score);

  if (scored.length === 0) return [];

  const uniqueByTemplate: typeof scored = [];
  const seenTemplates = new Set<string>();
  const duplicates: typeof scored = [];

  for (const entry of scored) {
    if (!seenTemplates.has(entry.beast.templateId)) {
      seenTemplates.add(entry.beast.templateId);
      uniqueByTemplate.push(entry);
    } else {
      duplicates.push(entry);
    }
  }

  const pool = [...uniqueByTemplate.slice(0, 10), ...duplicates].slice(0, 12);
  if (pool.length <= 5) {
    return arrangeFiveSlots(pool.map((p) => p.beast));
  }

  // Starts from top-4 base candidates and sweeps candidate 5th slots + pair synergy boosts
  const baseTeam = uniqueByTemplate.slice(0, 4).map((x) => x.beast);
  let bestTeam = uniqueByTemplate.slice(0, 5).map((x) => x.beast);
  let bestMetric = -Infinity;

  const evaluateCandidate = (cand: OwnedBeast[]): number => {
    const bonds = getActiveBonds(cand);
    const combos = getActiveCombos(cand);
    const basePower = computeTeamPower(cand, codexCount, null, undefined, null, runeData, sectTech);
    return basePower + bonds.length * 420 + combos.length * 680;
  };

  bestMetric = evaluateCandidate(bestTeam);

  for (let i = 4; i < pool.length; i++) {
    const cand = [...baseTeam, pool[i].beast];
    const m = evaluateCandidate(cand);
    if (m > bestMetric) {
      bestMetric = m;
      bestTeam = cand;
    }
  }

  // Also test top 150 5-tuples if pool size >= 6 to catch strong 3-beast synergy sets
  const cap = Math.min(pool.length, 9);
  for (let a = 0; a < cap; a++) {
    for (let b = a + 1; b < cap; b++) {
      for (let c = b + 1; c < cap; c++) {
        const rest = pool.filter((_, idx) => idx !== a && idx !== b && idx !== c);
        if (rest.length < 2) continue;
        const cand = [pool[a].beast, pool[b].beast, pool[c].beast, rest[0].beast, rest[1].beast];
        const m = evaluateCandidate(cand);
        if (m > bestMetric) {
          bestMetric = m;
          bestTeam = cand;
        }
      }
    }
  }

  return arrangeFiveSlots(bestTeam);
}

export function recommendCounterFormation(
  ownedBeasts: OwnedBeast[],
  targetStage: ChapterStage,
  options?: CounterFormationOptions,
): CounterFormationRecommendation {
  const codexCount = options?.codexCount ?? new Set(ownedBeasts.map((b) => b.templateId)).size;
  const arrangedTeam = selectOptimalTeam(
    ownedBeasts,
    targetStage,
    codexCount,
    options?.runeData,
    options?.sectTech,
  );

  const formationUids: (string | null)[] = [null, null, null, null, null];
  arrangedTeam.forEach((b, idx) => {
    if (idx < 5) formationUids[idx] = b.uid;
  });

  if (arrangedTeam.length === 0) {
    return {
      formationUids,
      recommendedStanceId: 'bagua',
      recommendedArtifactId: null,
      activeBondIds: [],
      activeComboIds: [],
      estimatedWinRate: 0,
      avgRounds: 0,
      reasons: ['当前尚无可用出战异兽，请先在太古祭坛孵化异兽。'],
    };
  }

  const candidateArtIds =
    options?.ownedArtifactIds && options.ownedArtifactIds.length > 0
      ? options.ownedArtifactIds.filter((id) => Boolean(ARTIFACT_MAP[id]))
      : [];
  const chosenArtId =
    candidateArtIds.length > 0
      ? [...candidateArtIds].sort((a, b) => {
          const lvA = options?.equippedArtifactLevelMap?.[a] ?? 1;
          const lvB = options?.equippedArtifactLevelMap?.[b] ?? 1;
          const rarityWeight: Record<string, number> = { SP: 4, UR: 3, SSR: 2, SR: 1, R: 0 };
          return (
            (rarityWeight[ARTIFACT_MAP[b].rarity] ?? 0) * 10 +
            lvB -
            ((rarityWeight[ARTIFACT_MAP[a].rarity] ?? 0) * 10 + lvA)
          );
        })[0]
      : null;

  const equippedArtifact =
    chosenArtId && ARTIFACT_MAP[chosenArtId]
      ? {
          def: ARTIFACT_MAP[chosenArtId],
          level: Math.max(1, options?.equippedArtifactLevelMap?.[chosenArtId] ?? 1),
        }
      : null;

  let bestStanceId: FormationStanceId = 'bagua';
  let bestWinRate = -1;
  let bestAvgRounds = 15;
  let bestAvgDamage = -1;

  for (const stance of STANCES) {
    let wins = 0;
    let totalRounds = 0;
    let totalDamage = 0;
    for (const seed of EVAL_SEEDS) {
      const snap = simulateBattle(arrangedTeam, targetStage, codexCount, seed, {
        equippedArtifact,
        realmRelics: options?.realmRelics,
        stance,
        runeData: options?.runeData,
        sectTech: options?.sectTech,
      });
      if (snap.winner === 'ally') wins++;
      totalRounds += snap.totalRounds;
      totalDamage += snap.totalDamageDealt;
    }
    const winRate = wins / EVAL_SEEDS.length;
    const avgRounds = totalRounds / EVAL_SEEDS.length;
    const avgDamage = totalDamage / EVAL_SEEDS.length;

    if (
      winRate > bestWinRate ||
      (winRate === bestWinRate &&
        (winRate > 0 ? avgRounds < bestAvgRounds : avgDamage > bestAvgDamage))
    ) {
      bestWinRate = winRate;
      bestAvgRounds = avgRounds;
      bestAvgDamage = avgDamage;
      bestStanceId = stance.id;
    }
  }

  const activeBonds = getActiveBonds(arrangedTeam);
  const activeCombos = getActiveCombos(arrangedTeam);

  const reasons: string[] = [];
  const enemyFactions = new Set(
    targetStage.enemies
      .map((e) => BEAST_MAP[e.templateId]?.faction)
      .filter((f): f is NonNullable<typeof f> => Boolean(f)),
  );
  const counterMatches = arrangedTeam.filter((b) => {
    const f = BEAST_MAP[b.templateId]?.faction;
    const target = f ? FACTION_ADVANTAGE[f] : null;
    return target ? enemyFactions.has(target) : false;
  });

  if (counterMatches.length > 0) {
    const sampleNames = counterMatches
      .slice(0, 3)
      .map((b) => BEAST_MAP[b.templateId]?.name)
      .filter(Boolean)
      .join('、');
    reasons.push(`已优先编入阵营克制异兽（${sampleNames}）提升实战破防效率。`);
  }
  if (activeBonds.length > 0) {
    reasons.push(
      `激活 ${activeBonds.length} 组共鸣羁绊：${activeBonds
        .slice(0, 3)
        .map((b) => b.name)
        .join('、')}。`,
    );
  }
  if (activeCombos.length > 0) {
    reasons.push(`可触发合击技：${activeCombos.map((c) => c.name).join('、')}。`);
  }
  reasons.push(
    `推荐阵法「${STANCE_MAP[bestStanceId].name}」${chosenArtId ? `，主法宝「${ARTIFACT_MAP[chosenArtId].name}」` : ''}。`,
  );

  return {
    formationUids,
    recommendedStanceId: bestStanceId,
    recommendedArtifactId: chosenArtId,
    activeBondIds: activeBonds.map((b) => b.id),
    activeComboIds: activeCombos.map((c) => c.id),
    estimatedWinRate: Number(bestWinRate.toFixed(2)),
    avgRounds: Number(bestAvgRounds.toFixed(1)),
    reasons,
  };
}

export function analyzeCollectionGap(ownedBeasts: OwnedBeast[]): CollectionGapReport {
  const ownedTemplateIds = new Set(ownedBeasts.map((b) => b.templateId));

  const completedBonds: { bondId: string; name: string }[] = [];
  const nearCompleteBonds: GapBondEntry[] = [];

  for (const bond of BONDS) {
    if (bond.type !== 'synergy' || !bond.requiredTemplateIds?.length) continue;
    const missing = bond.requiredTemplateIds.filter((id) => !ownedTemplateIds.has(id));
    if (missing.length === 0) {
      completedBonds.push({ bondId: bond.id, name: bond.name });
    } else if (missing.length === 1) {
      nearCompleteBonds.push({
        bondId: bond.id,
        name: bond.name,
        description: bond.description,
        missingTemplateIds: missing,
      });
    }
  }

  const completedCombos: { comboId: string; name: string; title: string }[] = [];
  const nearCompleteCombos: GapComboEntry[] = [];

  for (const combo of COMBO_ULTS) {
    const missing = combo.requiredBeastIds.filter((id) => !ownedTemplateIds.has(id));
    if (missing.length === 0) {
      completedCombos.push({ comboId: combo.id, name: combo.name, title: combo.title });
    } else if (missing.length === 1) {
      nearCompleteCombos.push({
        comboId: combo.id,
        name: combo.name,
        title: combo.title,
        missingTemplateIds: missing,
      });
    }
  }

  return {
    completedBonds,
    nearCompleteBonds,
    completedCombos,
    nearCompleteCombos,
  };
}

export function simulateStageClearReadiness(
  state: GameState,
  stage: ChapterStage,
): StageClearReadinessReport {
  const beastByUid = new Map(state.beasts.map((b) => [b.uid, b]));
  const deployedEntries = state.formation
    .map((uid, slotIndex) => ({
      beast: uid ? beastByUid.get(uid) ?? null : null,
      slotIndex,
    }))
    .filter((entry): entry is { beast: OwnedBeast; slotIndex: number } => Boolean(entry.beast));

  const deployedBeasts = deployedEntries.map((e) => e.beast);
  const allySlotIndices = deployedEntries.map((e) => e.slotIndex);

  if (deployedBeasts.length === 0) {
    return {
      winRate: 0,
      teamPower: 0,
      avgDamageDealt: 0,
      avgRounds: 0,
      bottleneckTags: ['no_deployed_beasts'],
      suggestions: ['当前未上阵任何异兽，请先在布阵界面安排出战阵容。'],
    };
  }

  const equippedArtifactObj = state.equippedArtifactId
    ? state.artifacts.find((a) => a.artifactId === state.equippedArtifactId)
    : undefined;
  const equippedArtifact =
    equippedArtifactObj && ARTIFACT_MAP[equippedArtifactObj.artifactId]
      ? { def: ARTIFACT_MAP[equippedArtifactObj.artifactId], level: equippedArtifactObj.level }
      : null;

  const stance = STANCE_MAP[state.stanceId] ?? STANCE_MAP.bagua;
  const runeData = { runes: state.runes, equippedRunes: state.equippedRunes };

  const teamPower = computeTeamPower(
    deployedBeasts,
    state.codexUnlocked.length,
    equippedArtifact,
    undefined,
    stance,
    runeData,
    state.sectTech,
    allySlotIndices,
  );

  let wins = 0;
  let totalRounds = 0;
  let totalDamage = 0;
  for (const seed of EVAL_SEEDS) {
    const snap = simulateBattle(deployedBeasts, stage, state.codexUnlocked.length, seed, {
      equippedArtifact,
      stance,
      runeData,
      sectTech: state.sectTech,
      allySlotIndices,
    });
    if (snap.winner === 'ally') wins++;
    totalRounds += snap.totalRounds;
    totalDamage += snap.totalDamageDealt;
  }

  const winRate = Number((wins / EVAL_SEEDS.length).toFixed(2));
  const avgRounds = Number((totalRounds / EVAL_SEEDS.length).toFixed(1));
  const avgDamageDealt = Math.round(totalDamage / EVAL_SEEDS.length);

  const bottleneckTags: string[] = [];
  const suggestions: string[] = [];

  if (deployedBeasts.length < 5 && state.beasts.length > deployedBeasts.length) {
    bottleneckTags.push('understaffed_formation');
    suggestions.push('当前阵位未满 5 只且背包仍有空闲异兽，建议补满上阵名额。');
  }

  const hasFrontTank = deployedEntries.some((e) => {
    const role = BEAST_MAP[e.beast.templateId]?.role;
    return e.slotIndex <= 1 && (role === 'tank' || role === 'warrior');
  });
  if (!hasFrontTank) {
    bottleneckTags.push('missing_frontline');
    suggestions.push(
      `前排缺少${ROLE_META.tank.shortName}/${ROLE_META.warrior.shortName}承伤位，建议将高防守护置于 1–2 号位。`,
    );
  }

  const disadvantagedCount = deployedBeasts.filter((b) => {
    const f = BEAST_MAP[b.templateId]?.faction;
    return stage.enemies.some((e) => {
      const ef = BEAST_MAP[e.templateId]?.faction;
      return Boolean(f && ef && FACTION_ADVANTAGE[ef] === f);
    });
  }).length;
  if (disadvantagedCount >= 2) {
    bottleneckTags.push('faction_disadvantage');
    const enemyFaction = BEAST_MAP[stage.enemies[0]?.templateId ?? '']?.faction;
    const hint = enemyFaction ? FACTION_META[enemyFaction].name : '敌方阵营';
    suggestions.push(`队伍有 ${disadvantagedCount} 位异兽被「${hint}」克制，可尝试替换克制阵营上阵。`);
  }

  if (!equippedArtifact && state.artifacts.length > 0) {
    bottleneckTags.push('unequipped_artifact');
    suggestions.push(`当前未装备太古法宝，建议至少佩戴「${ARTIFACTS[0].name}」等已拥有法宝。`);
  }

  const unrunedSlots = deployedBeasts.filter((b) => {
    const eq = state.equippedRunes[b.uid];
    return !eq || Object.keys(eq).length === 0;
  }).length;
  if (unrunedSlots > 0 && state.runes.length > 0) {
    bottleneckTags.push('missing_runes');
    suggestions.push(`尚有 ${unrunedSlots} 位出战异兽未镶嵌符印，可在异兽界面一键配印。`);
  }

  if (winRate < 1) {
    bottleneckTags.push('power_gap');
    const avgEnemyLevel =
      stage.enemies.reduce((s, e) => s + e.level, 0) / Math.max(1, stage.enemies.length);
    const avgAllyLevel =
      deployedBeasts.reduce((s, b) => s + b.level, 0) / Math.max(1, deployedBeasts.length);
    if (avgAllyLevel + 2 < avgEnemyLevel) {
      suggestions.push(
        `我方平均等级(${avgAllyLevel.toFixed(0)}级)低于敌方(${avgEnemyLevel.toFixed(0)}级)，建议先领挂机/扫荡修为升级主力。`,
      );
    } else {
      suggestions.push('实战胜率未达 100%，建议强化法宝、凑齐 4 件套符印或调整阵法站位。');
    }
  } else if (suggestions.length === 0) {
    suggestions.push('当前阵容练度充足，预计可稳定通关本关。');
  }

  return {
    winRate,
    teamPower,
    avgDamageDealt,
    avgRounds,
    bottleneckTags,
    suggestions,
  };
}
