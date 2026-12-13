import {
  ADVENTURE_EVENTS,
  ARENA_RIVALS,
  ARTIFACTS,
  ARTIFACT_MAP,
  BEASTS,
  BEAST_MAP,
  CHAPTER_STAGES,
  QUESTS,
  REALM_DIFFICULTY_META,
  RELIC_MAP,
  STANCE_MAP,
  WORLD_BOSS_TIERS,
  getSecretRealmStage,
} from '../data';
import {
  calculateDevourResult,
  calculateRebirthRefund,
  computeBeastStats,
  computeRunePowerScore,
  generateMerchantOffers,
  generateSecretRealmMap,
  getBeastEquippedRunes,
  getExpCostForLevel,
  getStarUpCost,
  getStoneCostForLevel,
  rollRelicChoices,
  rollRune,
  rollSummon,
} from '../engine';
import type {
  ArtifactDef,
  AudioSettings,
  BattleSnapshot,
  BeastSkin,
  ChapterStage,
  EvolutionStage,
  FormationStanceDef,
  FormationStanceId,
  GameState,
  OwnedArtifact,
  OwnedBeast,
  OwnedRune,
  QuestMetric,
  RelicDef,
  RuneSetId,
  RuneSlot,
  SecretRealmDifficulty,
  SecretRealmNode,
  SecretRealmNodeKind,
  SectTechState,
} from '../types/game';

export const SAVE_STORAGE_KEY = 'shanhai_beasts_h5_save_v1';
export const SAVE_VERSION = 1;

function createUid(prefix: string, now: number, index = 0): string {
  const rand = Math.random().toString(36).slice(2, 7);
  return `${prefix}_${now}_${index}_${rand}`;
}

function pickStarterTemplates() {
  const preferredNames = ['玄武', '白虎', '精卫', '九尾狐', '夫诸', '陆吾'];
  const picked: string[] = [];

  for (const name of preferredNames) {
    const found = BEASTS.find((b) => b.name === name);
    if (found && !picked.includes(found.id)) {
      picked.push(found.id);
    }
    if (picked.length >= 3) break;
  }

  for (const beast of BEASTS) {
    if (picked.length >= 3) break;
    if (!picked.includes(beast.id)) {
      picked.push(beast.id);
    }
  }

  return picked;
}

const VALID_RUNE_SLOTS: RuneSlot[] = ['jiao', 'zhao', 'yu', 'jia'];
const VALID_RUNE_SETS: RuneSetId[] = ['pojun', 'xuanming', 'jifeng', 'niepan'];

function createStarterRunes(now: number): OwnedRune[] {
  return [
    {
      uid: `rune_starter_1_${now}`,
      slot: 'jiao',
      setId: 'pojun',
      rarity: 'SR',
      level: 1,
      mainStat: { atk: 42 },
      obtainedAt: now,
    },
    {
      uid: `rune_starter_2_${now}`,
      slot: 'zhao',
      setId: 'pojun',
      rarity: 'SR',
      level: 1,
      mainStat: { atk: 24, crit: 0.04 },
      obtainedAt: now,
    },
    {
      uid: `rune_starter_3_${now}`,
      slot: 'yu',
      setId: 'pojun',
      rarity: 'R',
      level: 1,
      mainStat: { hp: 220, spd: 5 },
      obtainedAt: now,
    },
    {
      uid: `rune_starter_4_${now}`,
      slot: 'jia',
      setId: 'pojun',
      rarity: 'SR',
      level: 1,
      mainStat: { def: 32, hp: 180 },
      obtainedAt: now,
    },
    {
      uid: `rune_starter_5_${now}`,
      slot: 'jiao',
      setId: 'jifeng',
      rarity: 'SSR',
      level: 1,
      mainStat: { atk: 55, spd: 8 },
      obtainedAt: now,
    },
    {
      uid: `rune_starter_6_${now}`,
      slot: 'jia',
      setId: 'xuanming',
      rarity: 'SSR',
      level: 1,
      mainStat: { def: 46, hp: 320 },
      obtainedAt: now,
    },
  ];
}

export function createInitialState(now = Date.now()): GameState {
  const starterIds = pickStarterTemplates();
  const starterBeasts: OwnedBeast[] = starterIds.map((templateId, idx) => ({
    uid: createUid('starter', now, idx),
    templateId,
    level: 5,
    exp: 0,
    stars: 1,
    evolution: 0,
    devourCount: 0,
    devourBonusPct: 0,
    locked: idx === 0,
    obtainedAt: now,
  }));

  const formation: (string | null)[] = [
    starterBeasts[0]?.uid ?? null,
    null,
    starterBeasts[1]?.uid ?? null,
    starterBeasts[2]?.uid ?? null,
    null,
  ];

  return {
    version: SAVE_VERSION,
    activeTab: 'home',
    spiritStones: 5000,
    jade: 1200,
    eggs: 15,
    beastExpPool: 3000,
    beasts: starterBeasts,
    formation,
    codexUnlocked: [...starterIds],
    currentStageIndex: 0,
    clearedStageIds: [],
    towerFloor: 1,
    worldBossBestDamage: 0,
    worldBossAttemptsToday: 0,
    pityCounter: 0,
    totalSummons: 0,
    totalDevours: 0,
    totalBattlesWon: 0,
    totalBossBattles: 0,
    claimedQuestIds: [],
    completedAdventureIds: [],
    // Start with 10 minutes of accumulated offline aura so players can claim immediately
    lastIdleClaimAt: now - 10 * 60 * 1000,
    audio: {
      bgmEnabled: true,
      sfxEnabled: true,
      volume: 0.65,
    },
    createdAt: now,
    artifactEssence: 400,
    artifacts: [{ artifactId: 'donghuangzhong', level: 1, shards: 0 }],
    equippedArtifactId: 'donghuangzhong',
    secretRealm: null,
    checkInDaysClaimed: 0,
    lastCheckInDate: null,
    stanceId: 'bagua',
    fastIdleUsesToday: 0,
    runes: createStarterRunes(now),
    equippedRunes: {},
    arenaRank: 500,
    arenaMedals: 0,
    arenaWinsToday: 0,
    sectLevel: 1,
    sectContribution: 240,
    sectPrayedDate: null,
    sectTech: {
      atkLv: 0,
      hpLv: 0,
      idleLv: 0,
      critLv: 0,
    },
  };
}

export function sanitizeLoadedState(raw: unknown): GameState {
  const fallback = createInitialState();
  if (!raw || typeof raw !== 'object') return fallback;
  const candidate = raw as Partial<GameState>;

  const validBeasts = Array.isArray(candidate.beasts)
    ? candidate.beasts.filter(
        (b) => b && typeof b.uid === 'string' && typeof b.templateId === 'string' && BEAST_MAP[b.templateId]
      )
    : fallback.beasts;

  const beasts = validBeasts.length > 0 ? validBeasts : fallback.beasts;
  const beastUidSet = new Set(beasts.map((b) => b.uid));

  const rawFormation = Array.isArray(candidate.formation) ? candidate.formation.slice(0, 5) : [];
  const formation: (string | null)[] = Array.from({ length: 5 }, (_, idx) => {
    const uid = rawFormation[idx];
    return typeof uid === 'string' && beastUidSet.has(uid) ? uid : null;
  });

  if (!formation.some((slot) => slot !== null) && beasts.length > 0) {
    formation[0] = beasts[0].uid;
  }

  const codexSet = new Set<string>(
    Array.isArray(candidate.codexUnlocked)
      ? candidate.codexUnlocked.filter((id) => typeof id === 'string' && Boolean(BEAST_MAP[id]))
      : []
  );
  for (const b of beasts) {
    codexSet.add(b.templateId);
  }

  const validArtifacts: OwnedArtifact[] = Array.isArray(candidate.artifacts)
    ? candidate.artifacts.filter(
        (a) =>
          a &&
          typeof a.artifactId === 'string' &&
          Boolean(ARTIFACT_MAP[a.artifactId]) &&
          typeof a.level === 'number'
      )
    : fallback.artifacts;
  const artifacts =
    validArtifacts.length > 0 ? validArtifacts : fallback.artifacts;
  const artifactIdSet = new Set(artifacts.map((a) => a.artifactId));

  let equippedArtifactId: string | null = fallback.equippedArtifactId;
  if (candidate.equippedArtifactId === null) {
    equippedArtifactId = null;
  } else if (
    typeof candidate.equippedArtifactId === 'string' &&
    artifactIdSet.has(candidate.equippedArtifactId)
  ) {
    equippedArtifactId = candidate.equippedArtifactId;
  }

  const secretRealm =
    candidate.secretRealm &&
    typeof candidate.secretRealm === 'object' &&
    Array.isArray(candidate.secretRealm.nodes)
      ? candidate.secretRealm
      : null;

  const validRunes: OwnedRune[] = Array.isArray(candidate.runes)
    ? candidate.runes.filter(
        (r) =>
          r &&
          typeof r.uid === 'string' &&
          VALID_RUNE_SLOTS.includes(r.slot) &&
          VALID_RUNE_SETS.includes(r.setId) &&
          typeof r.level === 'number' &&
          r.mainStat &&
          typeof r.mainStat === 'object'
      )
    : [];
  const runes = validRunes.length > 0 ? validRunes : fallback.runes;
  const runeUidSet = new Set(runes.map((r) => r.uid));
  const usedRuneUids = new Set<string>();
  const equippedRunes: Record<string, Partial<Record<RuneSlot, string>>> = {};
  if (candidate.equippedRunes && typeof candidate.equippedRunes === 'object') {
    for (const [bUid, slotMap] of Object.entries(candidate.equippedRunes)) {
      if (!beastUidSet.has(bUid) || !slotMap || typeof slotMap !== 'object') {
        continue;
      }
      const cleanedSlots: Partial<Record<RuneSlot, string>> = {};
      for (const slot of VALID_RUNE_SLOTS) {
        const rUid = (slotMap as Partial<Record<RuneSlot, unknown>>)[slot];
        if (
          typeof rUid === 'string' &&
          runeUidSet.has(rUid) &&
          !usedRuneUids.has(rUid)
        ) {
          cleanedSlots[slot] = rUid;
          usedRuneUids.add(rUid);
        }
      }
      if (Object.keys(cleanedSlots).length > 0) {
        equippedRunes[bUid] = cleanedSlots;
      }
    }
  }

  return {
    ...fallback,
    ...candidate,
    version: SAVE_VERSION,
    beasts,
    formation,
    codexUnlocked: Array.from(codexSet),
    clearedStageIds: Array.isArray(candidate.clearedStageIds) ? candidate.clearedStageIds : [],
    claimedQuestIds: Array.isArray(candidate.claimedQuestIds) ? candidate.claimedQuestIds : [],
    completedAdventureIds: Array.isArray(candidate.completedAdventureIds)
      ? candidate.completedAdventureIds
      : [],
    audio: {
      ...fallback.audio,
      ...(candidate.audio ?? {}),
    },
    artifactEssence:
      typeof candidate.artifactEssence === 'number'
        ? candidate.artifactEssence
        : fallback.artifactEssence,
    artifacts,
    equippedArtifactId,
    secretRealm,
    checkInDaysClaimed:
      typeof candidate.checkInDaysClaimed === 'number' &&
      candidate.checkInDaysClaimed >= 0 &&
      candidate.checkInDaysClaimed <= 7
        ? Math.floor(candidate.checkInDaysClaimed)
        : 0,
    lastCheckInDate:
      typeof candidate.lastCheckInDate === 'string' &&
      /^\d{4}-\d{2}-\d{2}$/.test(candidate.lastCheckInDate)
        ? candidate.lastCheckInDate
        : null,
    stanceId:
      candidate.stanceId && STANCE_MAP[candidate.stanceId]
        ? candidate.stanceId
        : 'bagua',
    fastIdleUsesToday:
      typeof candidate.fastIdleUsesToday === 'number' &&
      candidate.fastIdleUsesToday >= 0
        ? Math.floor(candidate.fastIdleUsesToday)
        : 0,
    runes,
    equippedRunes,
    arenaRank:
      typeof candidate.arenaRank === 'number' && candidate.arenaRank >= 1
        ? Math.floor(candidate.arenaRank)
        : fallback.arenaRank,
    arenaMedals:
      typeof candidate.arenaMedals === 'number' && candidate.arenaMedals >= 0
        ? Math.floor(candidate.arenaMedals)
        : fallback.arenaMedals,
    arenaWinsToday:
      typeof candidate.arenaWinsToday === 'number' &&
      candidate.arenaWinsToday >= 0
        ? Math.floor(candidate.arenaWinsToday)
        : fallback.arenaWinsToday,
    sectLevel:
      typeof candidate.sectLevel === 'number' && candidate.sectLevel >= 1
        ? Math.floor(candidate.sectLevel)
        : fallback.sectLevel,
    sectContribution:
      typeof candidate.sectContribution === 'number' &&
      candidate.sectContribution >= 0
        ? Math.floor(candidate.sectContribution)
        : fallback.sectContribution,
    sectPrayedDate:
      typeof candidate.sectPrayedDate === 'string' &&
      /^\d{4}-\d{2}-\d{2}$/.test(candidate.sectPrayedDate)
        ? candidate.sectPrayedDate
        : null,
    sectTech: {
      atkLv:
        typeof candidate.sectTech?.atkLv === 'number' &&
        candidate.sectTech.atkLv >= 0
          ? Math.min(15, Math.floor(candidate.sectTech.atkLv))
          : 0,
      hpLv:
        typeof candidate.sectTech?.hpLv === 'number' &&
        candidate.sectTech.hpLv >= 0
          ? Math.min(15, Math.floor(candidate.sectTech.hpLv))
          : 0,
      idleLv:
        typeof candidate.sectTech?.idleLv === 'number' &&
        candidate.sectTech.idleLv >= 0
          ? Math.min(15, Math.floor(candidate.sectTech.idleLv))
          : 0,
      critLv:
        typeof candidate.sectTech?.critLv === 'number' &&
        candidate.sectTech.critLv >= 0
          ? Math.min(15, Math.floor(candidate.sectTech.critLv))
          : 0,
    },
  };
}

export interface PendingIdleRewards {
  spiritStones: number;
  beastExp: number;
  minutes: number;
}

export function computePendingIdleRewards(
  state: GameState,
  now = Date.now()
): PendingIdleRewards {
  const stageIdx = Math.max(
    0,
    Math.min(state.currentStageIndex, Math.max(0, CHAPTER_STAGES.length - 1))
  );
  const stage = CHAPTER_STAGES[stageIdx];
  const rate = stage?.idlePerMin ?? { spiritStones: 20, beastExp: 15 };
  const idleMult = 1 + (state.sectTech?.idleLv ?? 0) * 0.08;
  const elapsedMs = Math.max(0, now - state.lastIdleClaimAt);
  const minutes = Math.min(720, Math.floor(elapsedMs / 60000));
  return {
    spiritStones: Math.round(minutes * rate.spiritStones * idleMult),
    beastExp: Math.round(minutes * rate.beastExp * idleMult),
    minutes,
  };
}

export function claimIdleRewardsAction(
  state: GameState,
  now = Date.now()
): { nextState: GameState; claimed: PendingIdleRewards } {
  const claimed = computePendingIdleRewards(state, now);
  if (claimed.minutes <= 0) {
    return { nextState: state, claimed };
  }
  return {
    nextState: {
      ...state,
      spiritStones: state.spiritStones + claimed.spiritStones,
      beastExpPool: state.beastExpPool + claimed.beastExp,
      lastIdleClaimAt: now,
    },
    claimed,
  };
}

export interface SummonOutcome {
  nextState: GameState;
  beasts: OwnedBeast[];
  newTemplateIds: string[];
  isPityTriggered: boolean;
}

export function summonBeastsAction(
  state: GameState,
  count: 1 | 10,
  now = Date.now()
): SummonOutcome | null {
  if (state.eggs < count) return null;

  const { results, nextPity } = rollSummon(count, state.pityCounter);
  const codexSet = new Set(state.codexUnlocked);
  const newTemplateIds: string[] = [];
  let isPityTriggered = false;

  const newBeasts: OwnedBeast[] = results.map((res, idx) => {
    if (res.isNewPity) {
      isPityTriggered = true;
    }
    if (!codexSet.has(res.templateId)) {
      codexSet.add(res.templateId);
      newTemplateIds.push(res.templateId);
    }
    return {
      uid: createUid('beast', now, idx),
      templateId: res.templateId,
      level: 1,
      exp: 0,
      stars: 1,
      evolution: 0,
      devourCount: 0,
      devourBonusPct: 0,
      locked: res.rarity === 'UR' || res.rarity === 'SP',
      obtainedAt: now,
    };
  });

  return {
    nextState: {
      ...state,
      eggs: state.eggs - count,
      beasts: [...newBeasts, ...state.beasts],
      codexUnlocked: Array.from(codexSet),
      pityCounter: nextPity,
      totalSummons: state.totalSummons + count,
    },
    beasts: newBeasts,
    newTemplateIds,
    isPityTriggered,
  };
}

export function buyEggsAction(
  state: GameState,
  count: number
): GameState | null {
  if (count <= 0) return null;
  const unitPrice = count >= 10 ? 90 : 100;
  const totalCost = count * unitPrice;
  if (state.jade < totalCost) return null;

  return {
    ...state,
    jade: state.jade - totalCost,
    eggs: state.eggs + count,
  };
}

export function levelUpBeastAction(
  state: GameState,
  uid: string,
  levels = 1
): GameState | null {
  const index = state.beasts.findIndex((b) => b.uid === uid);
  if (index < 0) return null;

  const target = { ...state.beasts[index] };
  let stones = state.spiritStones;
  let expPool = state.beastExpPool;
  let gained = 0;

  for (let i = 0; i < levels; i++) {
    if (target.level >= 200) break;
    const expNeed = getExpCostForLevel(target.level);
    const stoneNeed = getStoneCostForLevel(target.level);
    if (expPool < expNeed || stones < stoneNeed) break;
    expPool -= expNeed;
    stones -= stoneNeed;
    target.level += 1;
    gained += 1;
  }

  if (gained === 0) return null;

  const nextBeasts = [...state.beasts];
  nextBeasts[index] = target;

  return {
    ...state,
    spiritStones: stones,
    beastExpPool: expPool,
    beasts: nextBeasts,
  };
}

export function starUpBeastAction(
  state: GameState,
  uid: string
): GameState | null {
  const index = state.beasts.findIndex((b) => b.uid === uid);
  if (index < 0) return null;

  const target = state.beasts[index];
  if (target.stars >= 10) return null;

  const cost = getStarUpCost(target.stars);
  if (state.spiritStones < cost.stones || state.beastExpPool < cost.expCost) {
    return null;
  }

  const sameNeeded = cost.sameTemplateNeeded ?? 0;
  const formationSet = new Set(state.formation.filter(Boolean) as string[]);
  const consumedUids: string[] = [];

  if (sameNeeded > 0) {
    const candidates = state.beasts
      .filter(
        (b) =>
          b.uid !== uid &&
          b.templateId === target.templateId &&
          !b.locked
      )
      .sort((a, b) => {
        const aInForm = formationSet.has(a.uid) ? 1 : 0;
        const bInForm = formationSet.has(b.uid) ? 1 : 0;
        if (aInForm !== bInForm) return aInForm - bInForm;
        return a.level - b.level;
      });

    if (candidates.length < sameNeeded) {
      return null;
    }
    for (let i = 0; i < sameNeeded; i++) {
      consumedUids.push(candidates[i].uid);
    }
  }

  const consumedSet = new Set(consumedUids);
  const nextBeasts = state.beasts
    .filter((b) => !consumedSet.has(b.uid))
    .map((b) => (b.uid === uid ? { ...b, stars: b.stars + 1 } : b));

  const nextFormation = state.formation.map((slotUid) =>
    slotUid && consumedSet.has(slotUid) ? null : slotUid
  );
  const nextEquippedRunes = { ...state.equippedRunes };
  for (const cUid of consumedUids) {
    delete nextEquippedRunes[cUid];
  }

  return {
    ...state,
    spiritStones: state.spiritStones - cost.stones,
    beastExpPool: state.beastExpPool - cost.expCost,
    beasts: nextBeasts,
    formation: nextFormation,
    equippedRunes: nextEquippedRunes,
  };
}

export interface DevourOutcome {
  nextState: GameState;
  evolved: boolean;
  newEvolution: EvolutionStage;
  expGained: number;
  bonusGainedPct: number;
}

export function devourBeastsAction(
  state: GameState,
  targetUid: string,
  fodderUids: string[]
): DevourOutcome | null {
  const target = state.beasts.find((b) => b.uid === targetUid);
  if (!target) return null;

  const fodderSet = new Set(fodderUids.filter((id) => id !== targetUid));
  const fodderBeasts = state.beasts.filter(
    (b) => fodderSet.has(b.uid) && !b.locked
  );
  if (fodderBeasts.length === 0) return null;

  const actualConsumedSet = new Set(fodderBeasts.map((b) => b.uid));
  const result = calculateDevourResult(target, fodderBeasts);

  const nextBeasts = state.beasts
    .filter((b) => !actualConsumedSet.has(b.uid))
    .map((b) => (b.uid === targetUid ? result.updated : b));

  const nextFormation = state.formation.map((slotUid) =>
    slotUid && actualConsumedSet.has(slotUid) ? null : slotUid
  );
  const nextEquippedRunes = { ...state.equippedRunes };
  for (const cUid of actualConsumedSet) {
    delete nextEquippedRunes[cUid];
  }

  return {
    nextState: {
      ...state,
      beasts: nextBeasts,
      formation: nextFormation,
      equippedRunes: nextEquippedRunes,
      totalDevours: state.totalDevours + fodderBeasts.length,
    },
    evolved: result.evolved,
    newEvolution: result.newEvolution,
    expGained: result.expGained,
    bonusGainedPct: result.bonusGainedPct,
  };
}

export function rebirthBeastAction(
  state: GameState,
  uid: string
): { nextState: GameState; spiritStones: number; beastExp: number } | null {
  const index = state.beasts.findIndex((b) => b.uid === uid);
  if (index < 0) return null;

  const target = state.beasts[index];
  if (target.level <= 1) return null;

  const refund = calculateRebirthRefund(target);
  const nextBeasts = [...state.beasts];
  nextBeasts[index] = {
    ...target,
    level: 1,
    exp: 0,
  };

  return {
    nextState: {
      ...state,
      spiritStones: state.spiritStones + refund.spiritStones,
      beastExpPool: state.beastExpPool + refund.beastExp,
      beasts: nextBeasts,
    },
    spiritStones: refund.spiritStones,
    beastExp: refund.beastExp,
  };
}

export function toggleLockBeastAction(state: GameState, uid: string): GameState {
  return {
    ...state,
    beasts: state.beasts.map((b) =>
      b.uid === uid ? { ...b, locked: !b.locked } : b
    ),
  };
}

export function setFormationSlotAction(
  state: GameState,
  slotIndex: number,
  uid: string | null
): GameState {
  if (slotIndex < 0 || slotIndex >= 5) return state;
  if (uid !== null && !state.beasts.some((b) => b.uid === uid)) return state;

  const nextFormation = [...state.formation];
  if (uid === null) {
    nextFormation[slotIndex] = null;
    return { ...state, formation: nextFormation };
  }

  const existingSlot = nextFormation.indexOf(uid);
  const displacedUid = nextFormation[slotIndex];
  nextFormation[slotIndex] = uid;
  if (existingSlot >= 0 && existingSlot !== slotIndex) {
    nextFormation[existingSlot] = displacedUid ?? null;
  }

  return { ...state, formation: nextFormation };
}

export function autoBestFormationAction(state: GameState): GameState {
  const codexCount = state.codexUnlocked.length;
  const ranked = [...state.beasts]
    .map((beast) => ({
      beast,
      template: BEAST_MAP[beast.templateId],
      power: computeBeastStats(
        beast,
        codexCount,
        undefined,
        undefined,
        undefined,
        undefined,
        undefined,
        getBeastEquippedRunes(beast.uid, state.runes, state.equippedRunes),
        state.sectTech
      ).power,
    }))
    .sort((a, b) => b.power - a.power)
    .slice(0, 5);

  const frontLine = ranked.filter(
    (item) => item.template?.role === 'tank' || item.template?.role === 'warrior'
  );
  const backLine = ranked.filter(
    (item) => item.template?.role !== 'tank' && item.template?.role !== 'warrior'
  );

  const slots: (string | null)[] = [null, null, null, null, null];
  const remaining = [...ranked];

  // Fill front slots (0, 1) with tanks/warriors first
  for (let s = 0; s < 2; s++) {
    const pick = frontLine.shift() ?? backLine.shift();
    if (pick) {
      slots[s] = pick.beast.uid;
      const idx = remaining.indexOf(pick);
      if (idx >= 0) remaining.splice(idx, 1);
    }
  }

  // Fill back slots (2, 3, 4) with mages/assassins/supports or remaining powerhouses
  for (let s = 2; s < 5; s++) {
    const pick = backLine.shift() ?? remaining.shift();
    if (pick) {
      slots[s] = pick.beast.uid;
      const idx = remaining.indexOf(pick);
      if (idx >= 0) remaining.splice(idx, 1);
    }
  }

  return {
    ...state,
    formation: slots,
  };
}

export interface BattleResolutionReward {
  spiritStones: number;
  beastExp: number;
  eggs?: number;
  jade?: number;
  artifactEssence?: number;
  arenaMedals?: number;
  droppedRune?: OwnedRune;
  isNewRecord?: boolean;
}

export function getEquippedArtifactParam(
  state: GameState
): { def: ArtifactDef; level: number } | null {
  if (!state.equippedArtifactId) return null;
  const owned = state.artifacts.find(
    (a) => a.artifactId === state.equippedArtifactId
  );
  const def = ARTIFACT_MAP[state.equippedArtifactId];
  if (!owned || !def) return null;
  return { def, level: owned.level };
}

export function getActiveRealmRelics(state: GameState): RelicDef[] {
  if (!state.secretRealm) return [];
  const list = state.secretRealm.relicIds
    .map((id) => RELIC_MAP[id])
    .filter((r): r is RelicDef => Boolean(r));
  if (state.secretRealm.hpBonusPct > 0) {
    list.push({
      id: '_spring_hp_bonus',
      name: '洪荒灵泉祝福',
      rarity: 'SR',
      description: `灵泉加护，全体生命+${state.secretRealm.hpBonusPct}%`,
      bonus: { hpPct: state.secretRealm.hpBonusPct },
    });
  }
  return list;
}

function advanceRealmNodes(
  nodes: SecretRealmNode[],
  completedNodeId: string
): { nodes: SecretRealmNode[]; currentLayer: number; completedRun: boolean } {
  const target = nodes.find((n) => n.id === completedNodeId);
  if (!target) {
    return { nodes, currentLayer: 0, completedRun: false };
  }
  const maxLayer = nodes.reduce((max, n) => Math.max(max, n.layer), 0);
  const nextLayer = target.layer + 1;
  const updated = nodes.map((n) => {
    if (n.id === completedNodeId) {
      return { ...n, completed: true };
    }
    if (n.layer === target.layer) {
      // Lock sibling nodes on the same layer once one branch is cleared
      return { ...n, unlocked: n.completed };
    }
    if (n.layer === nextLayer) {
      return { ...n, unlocked: true };
    }
    return n;
  });
  const completedRun = target.kind === 'boss' || target.layer >= maxLayer;
  return {
    nodes: updated,
    currentLayer: completedRun ? maxLayer : Math.min(maxLayer, nextLayer),
    completedRun,
  };
}

export function resolveBattleResultAction(
  state: GameState,
  mode: 'stage' | 'tower' | 'boss' | 'realm' | 'arena',
  snapshot: BattleSnapshot,
  stage?: ChapterStage,
  contextId?: string
): { nextState: GameState; reward: BattleResolutionReward } {
  const won = snapshot.winner === 'ally';

  if (mode === 'arena') {
    const rival = contextId
      ? ARENA_RIVALS.find((r) => r.id === contextId)
      : undefined;
    if (!won) {
      const consolationStones = 80;
      const consolationMedals = 15;
      return {
        nextState: {
          ...state,
          spiritStones: state.spiritStones + consolationStones,
          arenaMedals: state.arenaMedals + consolationMedals,
        },
        reward: {
          spiritStones: consolationStones,
          beastExp: 0,
          arenaMedals: consolationMedals,
        },
      };
    }

    const droppedRune = rollRune();
    const rewardMedals = rival?.rewardMedals ?? 80;
    const rewardJade = rival?.rewardJade ?? 60;
    const reward: BattleResolutionReward = {
      spiritStones: 350,
      beastExp: 250,
      jade: rewardJade,
      arenaMedals: rewardMedals,
      droppedRune,
    };

    const nextRank = rival
      ? Math.min(state.arenaRank, rival.rankTarget)
      : Math.max(1, state.arenaRank - 20);

    return {
      nextState: {
        ...state,
        spiritStones: state.spiritStones + reward.spiritStones,
        beastExpPool: state.beastExpPool + reward.beastExp,
        jade: state.jade + (reward.jade ?? 0),
        runes: [droppedRune, ...state.runes],
        arenaRank: nextRank,
        arenaMedals: state.arenaMedals + rewardMedals,
        arenaWinsToday: state.arenaWinsToday + 1,
        totalBattlesWon: state.totalBattlesWon + 1,
      },
      reward,
    };
  }

  if (mode === 'realm') {
    if (!won || !state.secretRealm) {
      const consolationStones = 60;
      return {
        nextState: {
          ...state,
          spiritStones: state.spiritStones + consolationStones,
        },
        reward: { spiritStones: consolationStones, beastExp: 0 },
      };
    }

    const activeNode =
      (contextId
        ? state.secretRealm.nodes.find((n) => n.id === contextId)
        : undefined) ??
      state.secretRealm.nodes.find(
        (n) =>
          n.unlocked &&
          !n.completed &&
          (n.kind === 'battle' || n.kind === 'elite' || n.kind === 'boss')
      );

    const isBoss = activeNode?.kind === 'boss' || Boolean(stage?.isBoss);
    const isElite = activeNode?.kind === 'elite';
    const difficulty: SecretRealmDifficulty =
      state.secretRealm.difficulty ?? 'normal';
    const diffMult = REALM_DIFFICULTY_META[difficulty]?.rewardMult ?? 1;
    const droppedRune = rollRune();
    const reward: BattleResolutionReward = {
      spiritStones:
        stage?.rewards.spiritStones ??
        Math.round((isBoss ? 900 : isElite ? 520 : 320) * diffMult),
      beastExp:
        stage?.rewards.beastExp ??
        Math.round((isBoss ? 700 : isElite ? 400 : 240) * diffMult),
      artifactEssence: Math.round(
        (isBoss ? 180 : isElite ? 110 : 75) * diffMult
      ),
      jade:
        stage?.rewards.jade ??
        Math.round((isBoss ? 150 : isElite ? 60 : 30) * diffMult),
      eggs: stage?.rewards.eggs ?? (isBoss ? 1 : undefined),
      droppedRune,
    };

    const progressed = activeNode
      ? advanceRealmNodes(state.secretRealm.nodes, activeNode.id)
      : {
          nodes: state.secretRealm.nodes,
          currentLayer: state.secretRealm.currentLayer,
          completedRun: false,
        };

    return {
      nextState: {
        ...state,
        spiritStones: state.spiritStones + reward.spiritStones,
        beastExpPool: state.beastExpPool + reward.beastExp,
        artifactEssence: state.artifactEssence + (reward.artifactEssence ?? 0),
        jade: state.jade + (reward.jade ?? 0),
        eggs: state.eggs + (reward.eggs ?? 0),
        runes: [droppedRune, ...state.runes],
        totalBattlesWon: state.totalBattlesWon + 1,
        totalBossBattles: state.totalBossBattles + (isBoss ? 1 : 0),
        secretRealm: {
          ...state.secretRealm,
          nodes: progressed.nodes,
          currentLayer: progressed.currentLayer,
          completed: state.secretRealm.completed || progressed.completedRun,
          clearsTotal:
            state.secretRealm.clearsTotal + (progressed.completedRun ? 1 : 0),
        },
      },
      reward,
    };
  }

  if (mode === 'stage') {
    if (!won) {
      const consolationStones = Math.round((stage?.rewards.spiritStones ?? 100) * 0.15);
      const consolationExp = Math.round((stage?.rewards.beastExp ?? 80) * 0.15);
      return {
        nextState: {
          ...state,
          spiritStones: state.spiritStones + consolationStones,
          beastExpPool: state.beastExpPool + consolationExp,
          totalBossBattles: state.totalBossBattles + (stage?.isBoss ? 1 : 0),
        },
        reward: { spiritStones: consolationStones, beastExp: consolationExp },
      };
    }

    const droppedRune = rollRune();
    const reward: BattleResolutionReward = {
      spiritStones: stage?.rewards.spiritStones ?? 300,
      beastExp: stage?.rewards.beastExp ?? 250,
      eggs: stage?.rewards.eggs,
      jade: stage?.rewards.jade,
      droppedRune,
    };

    const clearedSet = new Set(state.clearedStageIds);
    let nextStageIndex = state.currentStageIndex;
    if (stage) {
      const firstClear = !clearedSet.has(stage.id);
      clearedSet.add(stage.id);
      const idx = CHAPTER_STAGES.findIndex((s) => s.id === stage.id);
      if (idx >= 0 && idx + 1 < CHAPTER_STAGES.length) {
        nextStageIndex = Math.max(state.currentStageIndex, idx + 1);
      }
      if (!firstClear) {
        // Repeats still yield spirit stones & exp, slightly reduced eggs/jade
        reward.eggs = stage.isBoss ? 1 : undefined;
        reward.jade = undefined;
      }
    }

    return {
      nextState: {
        ...state,
        spiritStones: state.spiritStones + reward.spiritStones,
        beastExpPool: state.beastExpPool + reward.beastExp,
        eggs: state.eggs + (reward.eggs ?? 0),
        jade: state.jade + (reward.jade ?? 0),
        runes: [droppedRune, ...state.runes],
        clearedStageIds: Array.from(clearedSet),
        currentStageIndex: nextStageIndex,
        totalBattlesWon: state.totalBattlesWon + 1,
        totalBossBattles: state.totalBossBattles + (stage?.isBoss ? 1 : 0),
      },
      reward,
    };
  }

  if (mode === 'tower') {
    if (!won) {
      return {
        nextState: state,
        reward: { spiritStones: 0, beastExp: 0 },
      };
    }
    const droppedRune = rollRune();
    const reward: BattleResolutionReward = {
      spiritStones: stage?.rewards.spiritStones ?? 350 + state.towerFloor * 60,
      beastExp: stage?.rewards.beastExp ?? 250 + state.towerFloor * 45,
      jade: stage?.rewards.jade ?? (state.towerFloor % 5 === 0 ? 120 : 35),
      eggs: stage?.rewards.eggs ?? (state.towerFloor % 5 === 0 ? 1 : undefined),
      droppedRune,
    };
    return {
      nextState: {
        ...state,
        spiritStones: state.spiritStones + reward.spiritStones,
        beastExpPool: state.beastExpPool + reward.beastExp,
        jade: state.jade + (reward.jade ?? 0),
        eggs: state.eggs + (reward.eggs ?? 0),
        runes: [droppedRune, ...state.runes],
        towerFloor: state.towerFloor + 1,
        totalBattlesWon: state.totalBattlesWon + 1,
      },
      reward,
    };
  }

  // World Boss mode
  const isNewRecord = snapshot.totalDamageDealt > state.worldBossBestDamage;
  const reachedTiers = WORLD_BOSS_TIERS.filter(
    (t) => snapshot.totalDamageDealt >= t.minDamage
  );
  const tierJade = reachedTiers.reduce((sum, t) => sum + t.jade, 0);
  const tierEssence = reachedTiers.reduce((sum, t) => sum + t.essence, 0);
  const droppedRune = won ? rollRune() : undefined;
  const reward: BattleResolutionReward = {
    spiritStones: Math.max(300, Math.floor(snapshot.totalDamageDealt * 0.06)),
    beastExp: Math.max(250, Math.floor(snapshot.totalDamageDealt * 0.05)),
    jade: (isNewRecord ? 150 : 60) + tierJade,
    eggs: won ? 2 : 1,
    artifactEssence: tierEssence > 0 ? tierEssence : undefined,
    droppedRune,
    isNewRecord,
  };

  return {
    nextState: {
      ...state,
      spiritStones: state.spiritStones + reward.spiritStones,
      beastExpPool: state.beastExpPool + reward.beastExp,
      jade: state.jade + (reward.jade ?? 0),
      eggs: state.eggs + (reward.eggs ?? 0),
      artifactEssence: state.artifactEssence + (reward.artifactEssence ?? 0),
      runes: droppedRune ? [droppedRune, ...state.runes] : state.runes,
      worldBossBestDamage: Math.max(
        state.worldBossBestDamage,
        snapshot.totalDamageDealt
      ),
      worldBossAttemptsToday: state.worldBossAttemptsToday + 1,
      totalBattlesWon: state.totalBattlesWon + (won ? 1 : 0),
      totalBossBattles: state.totalBossBattles + 1,
    },
    reward,
  };
}

export function getQuestProgress(state: GameState, metric: QuestMetric): number {
  switch (metric) {
    case 'summons':
      return state.totalSummons;
    case 'devours':
      return state.totalDevours;
    case 'battles_won':
      return state.totalBattlesWon;
    case 'tower_floor':
      return state.towerFloor;
    case 'codex_count':
      return state.codexUnlocked.length;
    case 'max_level':
      return state.beasts.reduce((max, b) => Math.max(max, b.level), 0);
    case 'boss_battles':
      return state.totalBossBattles;
    default:
      return 0;
  }
}

export function claimQuestAction(
  state: GameState,
  questId: string
): GameState | null {
  if (state.claimedQuestIds.includes(questId)) return null;
  const quest = QUESTS.find((q) => q.id === questId);
  if (!quest) return null;

  const progress = getQuestProgress(state, quest.metric);
  if (progress < quest.target) return null;

  return {
    ...state,
    spiritStones: state.spiritStones + (quest.rewards.spiritStones ?? 0),
    jade: state.jade + (quest.rewards.jade ?? 0),
    eggs: state.eggs + (quest.rewards.eggs ?? 0),
    beastExpPool: state.beastExpPool + (quest.rewards.beastExp ?? 0),
    claimedQuestIds: [...state.claimedQuestIds, questId],
  };
}

export function claimAdventureChoiceAction(
  state: GameState,
  eventId: string,
  choiceIndex: number,
  now = Date.now()
): {
  nextState: GameState;
  rewards: {
    spiritStones?: number;
    jade?: number;
    eggs?: number;
    beastExp?: number;
    summonedBeast?: OwnedBeast;
  };
} | null {
  if (state.completedAdventureIds.includes(eventId)) return null;
  const adv = ADVENTURE_EVENTS.find((e) => e.id === eventId);
  if (!adv) return null;
  const choice = adv.choices[choiceIndex];
  if (!choice) return null;

  let summonedBeast: OwnedBeast | undefined;
  const nextBeasts = [...state.beasts];
  const codexSet = new Set(state.codexUnlocked);

  if (choice.guaranteedRarity) {
    const pool = BEASTS.filter((b) => b.rarity === choice.guaranteedRarity);
    const tpl =
      pool.length > 0
        ? pool[Math.floor(Math.random() * pool.length)]
        : BEASTS[0];
    if (tpl) {
      summonedBeast = {
        uid: createUid('adv', now, 0),
        templateId: tpl.id,
        level: 1,
        exp: 0,
        stars: 1,
        evolution: 0,
        devourCount: 0,
        devourBonusPct: 0,
        locked: tpl.rarity === 'UR' || tpl.rarity === 'SP',
        obtainedAt: now,
      };
      nextBeasts.unshift(summonedBeast);
      codexSet.add(tpl.id);
    }
  }

  return {
    nextState: {
      ...state,
      spiritStones: state.spiritStones + (choice.rewards.spiritStones ?? 0),
      jade: state.jade + (choice.rewards.jade ?? 0),
      eggs: state.eggs + (choice.rewards.eggs ?? 0),
      beastExpPool: state.beastExpPool + (choice.rewards.beastExp ?? 0),
      beasts: nextBeasts,
      codexUnlocked: Array.from(codexSet),
      completedAdventureIds: [...state.completedAdventureIds, eventId],
    },
    rewards: {
      ...choice.rewards,
      summonedBeast,
    },
  };
}

export function updateAudioSettingsAction(
  state: GameState,
  patch: Partial<AudioSettings>
): GameState {
  return {
    ...state,
    audio: {
      ...state.audio,
      ...patch,
    },
  };
}

export function equipArtifactAction(
  state: GameState,
  artifactId: string | null
): GameState {
  if (artifactId === null) {
    return { ...state, equippedArtifactId: null };
  }
  if (!state.artifacts.some((a) => a.artifactId === artifactId)) {
    return state;
  }
  return { ...state, equippedArtifactId: artifactId };
}

export function upgradeArtifactAction(
  state: GameState,
  artifactId: string
): GameState | null {
  const idx = state.artifacts.findIndex((a) => a.artifactId === artifactId);
  if (idx < 0) return null;
  const owned = state.artifacts[idx];
  if (owned.level >= 20) return null;

  const stoneCost = 400 * owned.level;
  const essenceCost = 80 * owned.level;
  if (
    state.spiritStones < stoneCost ||
    state.artifactEssence < essenceCost
  ) {
    return null;
  }

  const nextArtifacts = [...state.artifacts];
  nextArtifacts[idx] = { ...owned, level: owned.level + 1 };

  return {
    ...state,
    spiritStones: state.spiritStones - stoneCost,
    artifactEssence: state.artifactEssence - essenceCost,
    artifacts: nextArtifacts,
  };
}

export function forgeArtifactAction(
  state: GameState,
  rng: () => number = Math.random
): { nextState: GameState; artifactId: string; isNew: boolean } | null {
  const FORGE_COST = 150;
  if (state.artifactEssence < FORGE_COST || ARTIFACTS.length === 0) {
    return null;
  }

  const ownedSet = new Set(state.artifacts.map((a) => a.artifactId));
  const unowned = ARTIFACTS.filter((a) => !ownedSet.has(a.id));

  let picked: ArtifactDef;
  if (unowned.length > 0 && rng() < 0.7) {
    picked = unowned[Math.floor(rng() * unowned.length)];
  } else {
    picked = ARTIFACTS[Math.floor(rng() * ARTIFACTS.length)];
  }

  const existingIdx = state.artifacts.findIndex(
    (a) => a.artifactId === picked.id
  );
  if (existingIdx < 0) {
    const nextArtifacts: OwnedArtifact[] = [
      ...state.artifacts,
      { artifactId: picked.id, level: 1, shards: 0 },
    ];
    return {
      nextState: {
        ...state,
        artifactEssence: state.artifactEssence - FORGE_COST,
        artifacts: nextArtifacts,
        equippedArtifactId: state.equippedArtifactId ?? picked.id,
      },
      artifactId: picked.id,
      isNew: true,
    };
  }

  const existing = state.artifacts[existingIdx];
  const nextArtifacts = [...state.artifacts];
  nextArtifacts[existingIdx] = {
    ...existing,
    level: Math.min(20, existing.level + 1),
    shards: existing.shards + 10,
  };

  return {
    nextState: {
      ...state,
      artifactEssence: state.artifactEssence - FORGE_COST,
      artifacts: nextArtifacts,
    },
    artifactId: picked.id,
    isNew: false,
  };
}

export function startSecretRealmAction(
  state: GameState,
  difficulty: SecretRealmDifficulty = 'normal',
  seed = Date.now()
): GameState {
  const prevClears = state.secretRealm?.clearsTotal ?? 0;
  const realm = generateSecretRealmMap(seed, prevClears, difficulty);
  return {
    ...state,
    secretRealm: realm,
  };
}

export function triggerSecretRealmNodeAction(
  state: GameState,
  nodeId: string
): {
  nextState: GameState;
  result: {
    kind: SecretRealmNodeKind;
    stage?: ChapterStage;
    relicChoices?: string[];
    rewardText?: string;
  };
} | null {
  const realm = state.secretRealm;
  if (
    !realm ||
    realm.pendingRelicChoices ||
    (realm.merchantOffers && realm.merchantOffers.length > 0)
  ) {
    return null;
  }

  const node = realm.nodes.find((n) => n.id === nodeId);
  if (!node || !node.unlocked || node.completed) return null;

  if (node.kind === 'relic') {
    const relicChoices = rollRelicChoices(realm.relicIds, 3);
    return {
      nextState: {
        ...state,
        secretRealm: {
          ...realm,
          pendingRelicChoices: relicChoices,
        },
      },
      result: {
        kind: 'relic',
        relicChoices,
      },
    };
  }

  if (node.kind === 'spring') {
    const progressed = advanceRealmNodes(realm.nodes, node.id);
    const stonesGain = 250;
    const essenceGain = 60;
    return {
      nextState: {
        ...state,
        spiritStones: state.spiritStones + stonesGain,
        artifactEssence: state.artifactEssence + essenceGain,
        secretRealm: {
          ...realm,
          hpBonusPct: realm.hpBonusPct + 20,
          nodes: progressed.nodes,
          currentLayer: progressed.currentLayer,
        },
      },
      result: {
        kind: 'spring',
        rewardText: `灵泉沐浴：生命+20%，灵石+${stonesGain}，法宝灵萃+${essenceGain}`,
      },
    };
  }

  if (node.kind === 'merchant') {
    const difficulty = realm.difficulty ?? 'normal';
    const merchantOffers = generateMerchantOffers(difficulty);
    const progressed = advanceRealmNodes(realm.nodes, node.id);
    return {
      nextState: {
        ...state,
        secretRealm: {
          ...realm,
          merchantOffers,
          nodes: progressed.nodes,
          currentLayer: progressed.currentLayer,
        },
      },
      result: {
        kind: 'merchant',
        rewardText: '云游秘商现身，可择需购入打折秘宝',
      },
    };
  }

  const stage = getSecretRealmStage(
    node.layer,
    node.kind,
    realm.seed,
    realm.difficulty ?? 'normal'
  );
  return {
    nextState: state,
    result: {
      kind: node.kind,
      stage,
    },
  };
}

export function buyRealmMerchantOfferAction(
  state: GameState,
  offerId: string
): { nextState: GameState; message: string } | null {
  const realm = state.secretRealm;
  if (!realm || !realm.merchantOffers) return null;

  const idx = realm.merchantOffers.findIndex((o) => o.id === offerId);
  if (idx < 0) return null;
  const offer = realm.merchantOffers[idx];
  if (offer.bought || state.spiritStones < offer.costStones) return null;

  const nextOffers = realm.merchantOffers.map((o) =>
    o.id === offerId ? { ...o, bought: true } : o
  );

  if (offer.kind === 'egg') {
    return {
      nextState: {
        ...state,
        spiritStones: state.spiritStones - offer.costStones,
        eggs: state.eggs + 2,
        secretRealm: { ...realm, merchantOffers: nextOffers },
      },
      message: '购得秘宝：异兽蛋 +2',
    };
  }

  if (offer.kind === 'essence') {
    return {
      nextState: {
        ...state,
        spiritStones: state.spiritStones - offer.costStones,
        artifactEssence: state.artifactEssence + 100,
        secretRealm: { ...realm, merchantOffers: nextOffers },
      },
      message: '购得秘宝：太古灵萃 +100',
    };
  }

  const rune = rollRune(Math.random, 'SR');
  return {
    nextState: {
      ...state,
      spiritStones: state.spiritStones - offer.costStones,
      runes: [rune, ...state.runes],
      secretRealm: { ...realm, merchantOffers: nextOffers },
    },
    message: `购得秘宝：${rune.rarity}级符印 +1`,
  };
}

export function closeRealmMerchantAction(state: GameState): GameState {
  if (!state.secretRealm || !state.secretRealm.merchantOffers) return state;
  return {
    ...state,
    secretRealm: {
      ...state.secretRealm,
      merchantOffers: null,
    },
  };
}

export function pickSecretRealmRelicAction(
  state: GameState,
  relicId: string
): GameState | null {
  const realm = state.secretRealm;
  if (!realm || !realm.pendingRelicChoices) return null;
  if (!realm.pendingRelicChoices.includes(relicId)) return null;

  const relicNode = realm.nodes.find(
    (n) => n.unlocked && !n.completed && n.kind === 'relic'
  );
  const progressed = relicNode
    ? advanceRealmNodes(realm.nodes, relicNode.id)
    : {
        nodes: realm.nodes,
        currentLayer: realm.currentLayer,
        completedRun: false,
      };

  const nextRelicIds = realm.relicIds.includes(relicId)
    ? realm.relicIds
    : [...realm.relicIds, relicId];

  return {
    ...state,
    secretRealm: {
      ...realm,
      relicIds: nextRelicIds,
      pendingRelicChoices: null,
      nodes: progressed.nodes,
      currentLayer: progressed.currentLayer,
    },
  };
}

export interface DailyCheckInReward {
  day: number;
  spiritStones?: number;
  eggs?: number;
  jade?: number;
  beastExp?: number;
  artifactEssence?: number;
  label: string;
}

export const DAILY_CHECKIN_REWARDS: DailyCheckInReward[] = [
  { day: 1, spiritStones: 1000, eggs: 5, label: '1000灵石 + 5异兽蛋' },
  { day: 2, spiritStones: 1500, jade: 300, beastExp: 800, label: '1500灵石 + 300仙玉 + 800修为' },
  { day: 3, spiritStones: 2000, eggs: 8, artifactEssence: 120, label: '2000灵石 + 8异兽蛋 + 120灵萃' },
  { day: 4, spiritStones: 2500, jade: 500, beastExp: 1500, label: '2500灵石 + 500仙玉 + 1500修为' },
  { day: 5, spiritStones: 3500, eggs: 10, artifactEssence: 200, label: '3500灵石 + 10异兽蛋 + 200灵萃' },
  { day: 6, spiritStones: 5000, jade: 800, beastExp: 2500, label: '5000灵石 + 800仙玉 + 2500修为' },
  { day: 7, spiritStones: 8000, eggs: 15, jade: 1200, artifactEssence: 350, label: '8000灵石 + 15异兽蛋 + 1200仙玉 + 350灵萃' },
];

export function getTodayDateString(now = Date.now()): string {
  const d = new Date(now);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export function claimDailyCheckInAction(
  state: GameState,
  todayStr = getTodayDateString()
): { nextState: GameState; day: number; rewardText: string } | null {
  if (state.checkInDaysClaimed >= 7) return null;
  if (state.lastCheckInDate === todayStr) return null;

  const day = state.checkInDaysClaimed + 1;
  const reward = DAILY_CHECKIN_REWARDS[day - 1];
  if (!reward) return null;

  return {
    nextState: {
      ...state,
      spiritStones: state.spiritStones + (reward.spiritStones ?? 0),
      eggs: state.eggs + (reward.eggs ?? 0),
      jade: state.jade + (reward.jade ?? 0),
      beastExpPool: state.beastExpPool + (reward.beastExp ?? 0),
      artifactEssence: state.artifactEssence + (reward.artifactEssence ?? 0),
      checkInDaysClaimed: day,
      lastCheckInDate: todayStr,
    },
    day,
    rewardText: `第${day}日仙缘签到：${reward.label}`,
  };
}

function encodeUtf8Base64(str: string): string {
  const bytes = new TextEncoder().encode(str);
  let bin = '';
  for (let i = 0; i < bytes.length; i++) {
    bin += String.fromCharCode(bytes[i]);
  }
  return btoa(bin);
}

function decodeUtf8Base64(b64: string): string {
  const bin = atob(b64.trim());
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  return new TextDecoder().decode(bytes);
}

export function exportSaveCodeAction(state: GameState): string {
  return encodeUtf8Base64(JSON.stringify(state));
}

export function importSaveCodeAction(code: string): GameState | null {
  if (typeof code !== 'string' || !code.trim()) return null;
  try {
    const json = decodeUtf8Base64(code);
    const parsed = JSON.parse(json) as Partial<GameState>;
    if (!parsed || typeof parsed !== 'object') return null;
    if (typeof parsed.version !== 'number') return null;
    if (!Array.isArray(parsed.beasts) || parsed.beasts.length === 0) return null;
    if (!Array.isArray(parsed.formation) || parsed.formation.length !== 5) {
      return null;
    }
    const hasValidBeast = parsed.beasts.some(
      (b) =>
        b &&
        typeof b.uid === 'string' &&
        typeof b.templateId === 'string' &&
        Boolean(BEAST_MAP[b.templateId])
    );
    if (!hasValidBeast) return null;

    return sanitizeLoadedState(parsed);
  } catch {
    return null;
  }
}

export function getActiveStance(state: GameState): FormationStanceDef | null {
  return STANCE_MAP[state.stanceId] ?? STANCE_MAP.bagua ?? null;
}

export function setFormationStanceAction(
  state: GameState,
  stanceId: FormationStanceId
): GameState {
  if (!STANCE_MAP[stanceId]) return state;
  return {
    ...state,
    stanceId,
  };
}

export function sweepStageAction(
  state: GameState,
  stageId: string
): { nextState: GameState; spiritStones: number; beastExp: number } | null {
  if (!state.clearedStageIds.includes(stageId)) return null;
  const stage = CHAPTER_STAGES.find((s) => s.id === stageId);
  if (!stage) return null;

  const spiritStones = stage.rewards.spiritStones;
  const beastExp = stage.rewards.beastExp;

  return {
    nextState: {
      ...state,
      spiritStones: state.spiritStones + spiritStones,
      beastExpPool: state.beastExpPool + beastExp,
      totalBattlesWon: state.totalBattlesWon + 1,
      totalBossBattles: state.totalBossBattles + (stage.isBoss ? 1 : 0),
    },
    spiritStones,
    beastExp,
  };
}

export function claimFastIdleAction(state: GameState): {
  nextState: GameState;
  spiritStones: number;
  beastExp: number;
  costJade: number;
} | null {
  const stageIdx = Math.max(
    0,
    Math.min(state.currentStageIndex, Math.max(0, CHAPTER_STAGES.length - 1))
  );
  const stage = CHAPTER_STAGES[stageIdx];
  const rate = stage?.idlePerMin ?? { spiritStones: 20, beastExp: 15 };
  const idleMult = 1 + (state.sectTech?.idleLv ?? 0) * 0.08;
  const spiritStones = Math.round(rate.spiritStones * 120 * idleMult);
  const beastExp = Math.round(rate.beastExp * 120 * idleMult);
  const costJade = state.fastIdleUsesToday === 0 ? 0 : 50;

  if (state.jade < costJade) return null;

  return {
    nextState: {
      ...state,
      jade: state.jade - costJade,
      spiritStones: state.spiritStones + spiritStones,
      beastExpPool: state.beastExpPool + beastExp,
      fastIdleUsesToday: state.fastIdleUsesToday + 1,
    },
    spiritStones,
    beastExp,
    costJade,
  };
}

export function setLeaderBeastAction(state: GameState, uid: string): GameState {
  if (!state.beasts.some((b) => b.uid === uid)) return state;
  return setFormationSlotAction(state, 0, uid);
}

export function claimAllQuestsAction(state: GameState): {
  nextState: GameState;
  count: number;
  rewardText: string;
} {
  const claimedSet = new Set(state.claimedQuestIds);
  let totalStones = 0;
  let totalJade = 0;
  let totalEggs = 0;
  let totalExp = 0;
  const newlyClaimed: string[] = [];

  for (const quest of QUESTS) {
    if (claimedSet.has(quest.id)) continue;
    const progress = getQuestProgress(state, quest.metric);
    if (progress < quest.target) continue;
    newlyClaimed.push(quest.id);
    claimedSet.add(quest.id);
    totalStones += quest.rewards.spiritStones ?? 0;
    totalJade += quest.rewards.jade ?? 0;
    totalEggs += quest.rewards.eggs ?? 0;
    totalExp += quest.rewards.beastExp ?? 0;
  }

  if (newlyClaimed.length === 0) {
    return {
      nextState: state,
      count: 0,
      rewardText: '暂无可领取的仙缘任务',
    };
  }

  const parts: string[] = [];
  if (totalStones > 0) parts.push(`灵石+${totalStones}`);
  if (totalJade > 0) parts.push(`仙玉+${totalJade}`);
  if (totalEggs > 0) parts.push(`异兽蛋+${totalEggs}`);
  if (totalExp > 0) parts.push(`修为+${totalExp}`);

  return {
    nextState: {
      ...state,
      spiritStones: state.spiritStones + totalStones,
      jade: state.jade + totalJade,
      eggs: state.eggs + totalEggs,
      beastExpPool: state.beastExpPool + totalExp,
      claimedQuestIds: [...state.claimedQuestIds, ...newlyClaimed],
    },
    count: newlyClaimed.length,
    rewardText: `一键领取 ${newlyClaimed.length} 项任务：${parts.join(' · ')}`,
  };
}

const SKIN_CYCLE_ORDER: BeastSkin[] = ['classic', 'gilded', 'ink'];

export function cycleBeastSkinAction(
  state: GameState,
  uid: string
): { nextState: GameState; nextSkin: BeastSkin } | null {
  const target = state.beasts.find((b) => b.uid === uid);
  if (!target) return null;

  const currentSkin: BeastSkin = target.skin ?? 'classic';
  const currentIdx = SKIN_CYCLE_ORDER.indexOf(currentSkin);
  const nextSkin =
    SKIN_CYCLE_ORDER[(currentIdx + 1) % SKIN_CYCLE_ORDER.length];

  return {
    nextState: {
      ...state,
      beasts: state.beasts.map((b) =>
        b.uid === uid ? { ...b, skin: nextSkin } : b
      ),
    },
    nextSkin,
  };
}

export function equipRuneAction(
  state: GameState,
  beastUid: string,
  runeUid: string
): GameState {
  if (!state.beasts.some((b) => b.uid === beastUid)) return state;
  const rune = state.runes.find((r) => r.uid === runeUid);
  if (!rune) return state;

  const nextEquipped: Record<string, Partial<Record<RuneSlot, string>>> = {};
  for (const [bId, slots] of Object.entries(state.equippedRunes)) {
    const filtered: Partial<Record<RuneSlot, string>> = {};
    for (const s of VALID_RUNE_SLOTS) {
      const id = slots?.[s];
      if (id && id !== runeUid) {
        filtered[s] = id;
      }
    }
    if (Object.keys(filtered).length > 0) {
      nextEquipped[bId] = filtered;
    }
  }

  nextEquipped[beastUid] = {
    ...(nextEquipped[beastUid] ?? {}),
    [rune.slot]: runeUid,
  };

  return {
    ...state,
    equippedRunes: nextEquipped,
  };
}

export function unequipRuneAction(
  state: GameState,
  beastUid: string,
  slot: RuneSlot
): GameState {
  const existing = state.equippedRunes[beastUid];
  if (!existing || !existing[slot]) return state;

  const nextSlots = { ...existing };
  delete nextSlots[slot];
  const nextEquipped = { ...state.equippedRunes };
  if (Object.keys(nextSlots).length === 0) {
    delete nextEquipped[beastUid];
  } else {
    nextEquipped[beastUid] = nextSlots;
  }

  return {
    ...state,
    equippedRunes: nextEquipped,
  };
}

export function enhanceRuneAction(
  state: GameState,
  runeUid: string
): GameState | null {
  const idx = state.runes.findIndex((r) => r.uid === runeUid);
  if (idx < 0) return null;
  const rune = state.runes[idx];
  if (rune.level >= 15) return null;

  const costStones = 200 * rune.level;
  if (state.spiritStones < costStones) return null;

  const nextRunes = [...state.runes];
  nextRunes[idx] = { ...rune, level: rune.level + 1 };

  return {
    ...state,
    spiritStones: state.spiritStones - costStones,
    runes: nextRunes,
  };
}

export function autoEquipRunesAction(
  state: GameState,
  beastUid: string
): { nextState: GameState; equippedCount: number } {
  if (!state.beasts.some((b) => b.uid === beastUid)) {
    return { nextState: state, equippedCount: 0 };
  }

  // Collect rune UIDs equipped on OTHER beasts
  const takenByOthers = new Set<string>();
  for (const [bId, slots] of Object.entries(state.equippedRunes)) {
    if (bId === beastUid || !slots) continue;
    for (const s of VALID_RUNE_SLOTS) {
      const id = slots[s];
      if (id) takenByOthers.add(id);
    }
  }

  const nextSlots: Partial<Record<RuneSlot, string>> = {};
  let equippedCount = 0;

  for (const slot of VALID_RUNE_SLOTS) {
    const candidates = state.runes
      .filter((r) => r.slot === slot && !takenByOthers.has(r.uid))
      .sort((a, b) => computeRunePowerScore(b) - computeRunePowerScore(a));
    if (candidates.length > 0) {
      nextSlots[slot] = candidates[0].uid;
      equippedCount += 1;
    }
  }

  const nextEquipped = { ...state.equippedRunes };
  if (equippedCount > 0) {
    nextEquipped[beastUid] = nextSlots;
  } else {
    delete nextEquipped[beastUid];
  }

  return {
    nextState: {
      ...state,
      equippedRunes: nextEquipped,
    },
    equippedCount,
  };
}

export function forgeRuneAction(
  state: GameState
): { nextState: GameState; rune: OwnedRune } | null {
  const FORGE_RUNE_COST = 500;
  if (state.spiritStones < FORGE_RUNE_COST) return null;

  const rune = rollRune();
  return {
    nextState: {
      ...state,
      spiritStones: state.spiritStones - FORGE_RUNE_COST,
      runes: [rune, ...state.runes],
    },
    rune,
  };
}

function computeNextSectLevel(
  prevLevel: number,
  sectTech: SectTechState,
  bonusPoints = 0
): number {
  const totalTechLv =
    sectTech.atkLv + sectTech.hpLv + sectTech.idleLv + sectTech.critLv;
  const calculated = 1 + Math.floor((totalTechLv * 120 + bonusPoints) / 300);
  return Math.min(20, Math.max(prevLevel, calculated));
}

export function praySectAction(
  state: GameState,
  todayStr = getTodayDateString()
): {
  nextState: GameState;
  contribution: number;
  spiritStones: number;
  jade: number;
} | null {
  if (state.sectPrayedDate === todayStr) return null;
  const contribution = 120;
  const spiritStones = 600;
  const jade = 60;

  return {
    nextState: {
      ...state,
      sectContribution: state.sectContribution + contribution,
      spiritStones: state.spiritStones + spiritStones,
      jade: state.jade + jade,
      sectPrayedDate: todayStr,
      sectLevel: computeNextSectLevel(state.sectLevel, state.sectTech, 300),
    },
    contribution,
    spiritStones,
    jade,
  };
}

export function upgradeSectTechAction(
  state: GameState,
  key: keyof SectTechState
): GameState | null {
  const currentLv = state.sectTech[key] ?? 0;
  if (currentLv >= 15) return null;

  const contribCost = 80 + currentLv * 40;
  const stoneCost = 300 + currentLv * 200;
  if (
    state.sectContribution < contribCost ||
    state.spiritStones < stoneCost
  ) {
    return null;
  }

  const nextTech: SectTechState = {
    ...state.sectTech,
    [key]: currentLv + 1,
  };

  return {
    ...state,
    sectContribution: state.sectContribution - contribCost,
    spiritStones: state.spiritStones - stoneCost,
    sectTech: nextTech,
    sectLevel: computeNextSectLevel(state.sectLevel, nextTech, 120),
  };
}

export function redeemArenaShopAction(
  state: GameState,
  item: 'egg' | 'essence' | 'rune'
): { nextState: GameState; message: string } | null {
  if (item === 'egg') {
    const cost = 60;
    if (state.arenaMedals < cost) return null;
    return {
      nextState: {
        ...state,
        arenaMedals: state.arenaMedals - cost,
        eggs: state.eggs + 1,
      },
      message: '兑换成功：异兽蛋 +1',
    };
  }

  if (item === 'essence') {
    const cost = 50;
    if (state.arenaMedals < cost) return null;
    return {
      nextState: {
        ...state,
        arenaMedals: state.arenaMedals - cost,
        artifactEssence: state.artifactEssence + 100,
      },
      message: '兑换成功：太古灵萃 +100',
    };
  }

  const cost = 80;
  if (state.arenaMedals < cost) return null;
  const rune = rollRune(Math.random, 'SR');
  return {
    nextState: {
      ...state,
      arenaMedals: state.arenaMedals - cost,
      runes: [rune, ...state.runes],
    },
    message: `兑换成功：${rune.rarity}级符印 +1`,
  };
}
