import {
  ADVENTURE_EVENTS,
  ARENA_RIVALS,
  ARTIFACTS,
  ARTIFACT_MAP,
  BEASTS,
  BEAST_MAP,
  CHAPTER_STAGES,
  COMBO_ULTS,
  QUESTS,
  REALM_DIFFICULTY_META,
  RELIC_MAP,
  STANCE_MAP,
  WORLD_BOSS_TIERS,
  getSecretRealmStage,
} from '../data';
import {
  analyzeBattle,
  calculateDevourResult,
  calculateRebirthRefund,
  computeBeastStats,
  computeRunePowerScore,
  computeTeamPower,
  generateMerchantOffers,
  generateSecretRealmMap,
  getActiveCombos,
  getBeastEquippedRunes,
  getExpCostForLevel,
  getStarUpCost,
  getStoneCostForLevel,
  rollRelicChoices,
  rollRune,
  rollSummon,
} from '../engine';
import type {
  ActiveTab,
  ArtifactDef,
  AudioSettings,
  BattleHistoryEntry,
  BattleSnapshot,
  BeastSkin,
  ChapterStage,
  EvolutionStage,
  FormationPreset,
  FormationPresetId,
  FormationStanceDef,
  FormationStanceId,
  GameState,
  OwnedArtifact,
  OwnedBeast,
  OwnedRune,
  QuestMetric,
  Rarity,
  RealmMerchantOffer,
  RelicDef,
  RuneSetId,
  RuneSlot,
  SecretRealmDifficulty,
  SecretRealmNode,
  SecretRealmNodeKind,
  SecretRealmRun,
  SectTechState,
} from '../types/game';
import { appendBattleHistoryAction } from './batchActions';
import { decodeSaveCodeSafe, encodeVersionedSaveCode } from './saveManager';

export const SAVE_STORAGE_KEY = 'shanhai_beasts_h5_save_v1';
export const SAVE_VERSION = 1;

let uidSequence = 0;

function createUid(prefix: string, now: number, index = 0): string {
  uidSequence = (uidSequence + 1) % 1000000;
  const rand = Math.random().toString(36).slice(2, 7);
  return `${prefix}_${now}_${index}_${uidSequence}_${rand}`;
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
const VALID_RARITIES: Rarity[] = ['R', 'SR', 'SSR', 'UR', 'SP'];
const VALID_SKINS: BeastSkin[] = ['classic', 'gilded', 'ink'];
const VALID_TABS: ActiveTab[] = [
  'home',
  'summon',
  'beasts',
  'formation',
  'dungeon',
  'codex',
];
const VALID_REALM_DIFFICULTIES: SecretRealmDifficulty[] = [
  'normal',
  'hard',
  'abyss',
];
const VALID_REALM_NODE_KINDS: SecretRealmNodeKind[] = [
  'battle',
  'elite',
  'relic',
  'spring',
  'merchant',
  'boss',
];
const DATE_STRING_RE = /^\d{4}-\d{2}-\d{2}$/;

function toFiniteInt(
  val: unknown,
  fallback: number,
  min = 0,
  max = Number.MAX_SAFE_INTEGER
): number {
  if (typeof val !== 'number' || !Number.isFinite(val)) return fallback;
  return Math.max(min, Math.min(max, Math.floor(val)));
}

function toFiniteNumber(
  val: unknown,
  fallback: number,
  min = 0,
  max = Number.MAX_SAFE_INTEGER
): number {
  if (typeof val !== 'number' || !Number.isFinite(val)) return fallback;
  return Math.max(min, Math.min(max, val));
}

function dedupeStrings(raw: unknown): string[] {
  if (!Array.isArray(raw)) return [];
  const seen = new Set<string>();
  const result: string[] = [];
  for (const item of raw) {
    if (typeof item === 'string' && item.length > 0 && !seen.has(item)) {
      seen.add(item);
      result.push(item);
    }
  }
  return result;
}

export function applyDailyResetIfNeeded(
  state: GameState,
  todayStr = getTodayDateString()
): GameState {
  if (state.lastDailyResetDate === todayStr) {
    return state;
  }
  return {
    ...state,
    fastIdleUsesToday: 0,
    worldBossAttemptsToday: 0,
    arenaWinsToday: 0,
    lastDailyResetDate: todayStr,
  };
}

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
    totalWorldBossBattles: 0,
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
    lastDailyResetDate: getTodayDateString(now),
  };
}

function sanitizeSecretRealm(raw: unknown): SecretRealmRun | null {
  if (!raw || typeof raw !== 'object') return null;
  const candidate = raw as Partial<SecretRealmRun>;
  if (!Array.isArray(candidate.nodes) || candidate.nodes.length === 0) {
    return null;
  }

  const seenNodeIds = new Set<string>();
  const validNodes: SecretRealmNode[] = [];
  for (const rawNode of candidate.nodes) {
    if (!rawNode || typeof rawNode !== 'object') continue;
    const n = rawNode as Partial<SecretRealmNode>;
    if (
      typeof n.id !== 'string' ||
      n.id.length === 0 ||
      seenNodeIds.has(n.id) ||
      typeof n.layer !== 'number' ||
      !Number.isInteger(n.layer) ||
      n.layer < 0 ||
      n.layer > 4 ||
      typeof n.index !== 'number' ||
      !Number.isFinite(n.index) ||
      n.index < 0 ||
      !n.kind ||
      !VALID_REALM_NODE_KINDS.includes(n.kind) ||
      typeof n.title !== 'string' ||
      typeof n.completed !== 'boolean' ||
      typeof n.unlocked !== 'boolean'
    ) {
      continue;
    }
    seenNodeIds.add(n.id);
    validNodes.push({
      id: n.id,
      layer: n.layer as 0 | 1 | 2 | 3 | 4,
      index: Math.floor(n.index),
      kind: n.kind,
      title: n.title,
      completed: n.completed,
      unlocked: n.unlocked,
    });
  }

  if (validNodes.length === 0) return null;

  const difficulty: SecretRealmDifficulty =
    candidate.difficulty && VALID_REALM_DIFFICULTIES.includes(candidate.difficulty)
      ? candidate.difficulty
      : 'normal';

  const relicIds = dedupeStrings(candidate.relicIds).filter((id) =>
    Boolean(RELIC_MAP[id])
  );
  const rawPending = Array.isArray(candidate.pendingRelicChoices)
    ? dedupeStrings(candidate.pendingRelicChoices).filter((id) =>
        Boolean(RELIC_MAP[id])
      )
    : [];
  const pendingRelicChoices = rawPending.length > 0 ? rawPending : null;

  let merchantOffers: RealmMerchantOffer[] | null = null;
  if (Array.isArray(candidate.merchantOffers)) {
    const validOffers: RealmMerchantOffer[] = [];
    const seenOfferIds = new Set<string>();
    for (const rawOffer of candidate.merchantOffers) {
      if (!rawOffer || typeof rawOffer !== 'object') continue;
      const o = rawOffer as Partial<RealmMerchantOffer>;
      if (
        typeof o.id !== 'string' ||
        o.id.length === 0 ||
        seenOfferIds.has(o.id) ||
        typeof o.label !== 'string' ||
        (o.kind !== 'egg' && o.kind !== 'essence' && o.kind !== 'rune')
      ) {
        continue;
      }
      seenOfferIds.add(o.id);
      validOffers.push({
        id: o.id,
        label: o.label,
        costStones: toFiniteInt(o.costStones, 300, 0),
        kind: o.kind,
        bought: Boolean(o.bought),
      });
    }
    merchantOffers = validOffers.length > 0 ? validOffers : null;
  }

  return {
    seed: toFiniteInt(candidate.seed, 1, 1),
    currentLayer: toFiniteInt(candidate.currentLayer, 0, 0, 4),
    nodes: validNodes,
    relicIds,
    pendingRelicChoices,
    hpBonusPct: toFiniteNumber(candidate.hpBonusPct, 0, 0),
    completed: Boolean(candidate.completed),
    clearsTotal: toFiniteInt(candidate.clearsTotal, 0, 0),
    difficulty,
    merchantOffers,
  };
}

export function sanitizeLoadedState(raw: unknown): GameState {
  const now = Date.now();
  const todayStr = getTodayDateString(now);
  const fallback = createInitialState(now);
  if (!raw || typeof raw !== 'object') return fallback;
  const candidate = raw as Partial<GameState>;

  const seenBeastUids = new Set<string>();
  const validBeasts: OwnedBeast[] = [];
  if (Array.isArray(candidate.beasts)) {
    for (const rawBeast of candidate.beasts) {
      if (
        !rawBeast ||
        typeof rawBeast !== 'object' ||
        typeof rawBeast.uid !== 'string' ||
        rawBeast.uid.length === 0 ||
        seenBeastUids.has(rawBeast.uid) ||
        typeof rawBeast.templateId !== 'string' ||
        !BEAST_MAP[rawBeast.templateId]
      ) {
        continue;
      }
      seenBeastUids.add(rawBeast.uid);
      const skin =
        rawBeast.skin && VALID_SKINS.includes(rawBeast.skin)
          ? rawBeast.skin
          : undefined;
      validBeasts.push({
        uid: rawBeast.uid,
        templateId: rawBeast.templateId,
        level: toFiniteInt(rawBeast.level, 1, 1, 200),
        exp: toFiniteInt(rawBeast.exp, 0, 0),
        stars: toFiniteInt(rawBeast.stars, 1, 1, 10),
        evolution: toFiniteInt(rawBeast.evolution, 0, 0, 3) as EvolutionStage,
        devourCount: toFiniteInt(rawBeast.devourCount, 0, 0),
        devourBonusPct: toFiniteNumber(rawBeast.devourBonusPct, 0, 0),
        ...(typeof rawBeast.locked === 'boolean'
          ? { locked: rawBeast.locked }
          : {}),
        ...(skin !== undefined ? { skin } : {}),
        obtainedAt: toFiniteNumber(rawBeast.obtainedAt, now, 0),
      });
    }
  }

  const beasts = validBeasts.length > 0 ? validBeasts : fallback.beasts;
  const beastUidSet = new Set(beasts.map((b) => b.uid));

  const rawFormation = Array.isArray(candidate.formation)
    ? candidate.formation.slice(0, 5)
    : [];
  const seenFormationUids = new Set<string>();
  const formation: (string | null)[] = Array.from({ length: 5 }, (_, idx) => {
    const uid = rawFormation[idx];
    if (
      typeof uid === 'string' &&
      beastUidSet.has(uid) &&
      !seenFormationUids.has(uid)
    ) {
      seenFormationUids.add(uid);
      return uid;
    }
    return null;
  });

  if (!formation.some((slot) => slot !== null) && beasts.length > 0) {
    formation[0] = beasts[0].uid;
  }

  const codexSet = new Set<string>(
    dedupeStrings(candidate.codexUnlocked).filter((id) => Boolean(BEAST_MAP[id]))
  );
  for (const b of beasts) {
    codexSet.add(b.templateId);
  }

  const seenArtifactIds = new Set<string>();
  const validArtifacts: OwnedArtifact[] = [];
  if (Array.isArray(candidate.artifacts)) {
    for (const rawArt of candidate.artifacts) {
      if (
        !rawArt ||
        typeof rawArt !== 'object' ||
        typeof rawArt.artifactId !== 'string' ||
        seenArtifactIds.has(rawArt.artifactId) ||
        !ARTIFACT_MAP[rawArt.artifactId]
      ) {
        continue;
      }
      seenArtifactIds.add(rawArt.artifactId);
      validArtifacts.push({
        artifactId: rawArt.artifactId,
        level: toFiniteInt(rawArt.level, 1, 1, 20),
        shards: toFiniteInt(rawArt.shards, 0, 0),
      });
    }
  }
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

  const secretRealm = sanitizeSecretRealm(candidate.secretRealm);

  const seenRuneUids = new Set<string>();
  const validRunes: OwnedRune[] = [];
  if (Array.isArray(candidate.runes)) {
    for (const rawRune of candidate.runes) {
      if (
        !rawRune ||
        typeof rawRune !== 'object' ||
        typeof rawRune.uid !== 'string' ||
        rawRune.uid.length === 0 ||
        seenRuneUids.has(rawRune.uid) ||
        !VALID_RUNE_SLOTS.includes(rawRune.slot) ||
        !VALID_RUNE_SETS.includes(rawRune.setId) ||
        !VALID_RARITIES.includes(rawRune.rarity) ||
        !rawRune.mainStat ||
        typeof rawRune.mainStat !== 'object'
      ) {
        continue;
      }
      seenRuneUids.add(rawRune.uid);
      const ms = rawRune.mainStat;
      validRunes.push({
        uid: rawRune.uid,
        slot: rawRune.slot,
        setId: rawRune.setId,
        rarity: rawRune.rarity,
        level: toFiniteInt(rawRune.level, 1, 1, 15),
        mainStat: {
          ...(typeof ms.hp === 'number' && Number.isFinite(ms.hp)
            ? { hp: Math.max(0, ms.hp) }
            : {}),
          ...(typeof ms.atk === 'number' && Number.isFinite(ms.atk)
            ? { atk: Math.max(0, ms.atk) }
            : {}),
          ...(typeof ms.def === 'number' && Number.isFinite(ms.def)
            ? { def: Math.max(0, ms.def) }
            : {}),
          ...(typeof ms.spd === 'number' && Number.isFinite(ms.spd)
            ? { spd: Math.max(0, ms.spd) }
            : {}),
          ...(typeof ms.crit === 'number' && Number.isFinite(ms.crit)
            ? { crit: Math.max(0, ms.crit) }
            : {}),
        },
        obtainedAt: toFiniteNumber(rawRune.obtainedAt, now, 0),
      });
    }
  }
  const runes = Array.isArray(candidate.runes) ? validRunes : fallback.runes;
  const runeByUid = new Map(runes.map((r) => [r.uid, r]));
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
        const runeObj = typeof rUid === 'string' ? runeByUid.get(rUid) : undefined;
        if (
          runeObj &&
          runeObj.slot === slot &&
          !usedRuneUids.has(runeObj.uid)
        ) {
          cleanedSlots[slot] = runeObj.uid;
          usedRuneUids.add(runeObj.uid);
        }
      }
      if (Object.keys(cleanedSlots).length > 0) {
        equippedRunes[bUid] = cleanedSlots;
      }
    }
  }

  const maxStageIdx = Math.max(0, CHAPTER_STAGES.length - 1);
  const hasValidResetDate =
    typeof candidate.lastDailyResetDate === 'string' &&
    DATE_STRING_RE.test(candidate.lastDailyResetDate);

  const validPresetIds: FormationPresetId[] = ['main', 'arena', 'boss'];
  let formationPresets: FormationPreset[] | undefined;
  if (Array.isArray(candidate.formationPresets)) {
    const seenPresets = new Set<FormationPresetId>();
    const cleanedPresets: FormationPreset[] = [];
    for (const rawPreset of candidate.formationPresets) {
      if (!rawPreset || typeof rawPreset !== 'object') continue;
      const p = rawPreset as Partial<FormationPreset>;
      if (!p.id || !validPresetIds.includes(p.id) || seenPresets.has(p.id)) {
        continue;
      }
      seenPresets.add(p.id);
      const rawSlots = Array.isArray(p.formation) ? p.formation.slice(0, 5) : [];
      const seenUids = new Set<string>();
      const cleanedSlots: (string | null)[] = Array.from({ length: 5 }, (_, idx) => {
        const uid = rawSlots[idx];
        if (typeof uid === 'string' && beastUidSet.has(uid) && !seenUids.has(uid)) {
          seenUids.add(uid);
          return uid;
        }
        return null;
      });
      const artifactId =
        p.artifactId === null
          ? null
          : typeof p.artifactId === 'string' && artifactIdSet.has(p.artifactId)
            ? p.artifactId
            : equippedArtifactId;
      cleanedPresets.push({
        id: p.id,
        name:
          typeof p.name === 'string' && p.name.trim()
            ? p.name.trim().slice(0, 24)
            : p.id,
        formation: cleanedSlots,
        stanceId: p.stanceId && STANCE_MAP[p.stanceId] ? p.stanceId : 'bagua',
        artifactId,
        updatedAt: toFiniteNumber(p.updatedAt, now, 0),
      });
    }
    formationPresets = cleanedPresets;
  }

  const validBattleModes: BattleHistoryEntry['mode'][] = [
    'stage',
    'tower',
    'boss',
    'realm',
    'arena',
  ];
  let recentBattles: BattleHistoryEntry[] | undefined;
  if (Array.isArray(candidate.recentBattles)) {
    const cleanedHistory: BattleHistoryEntry[] = [];
    for (const rawEntry of candidate.recentBattles) {
      if (!rawEntry || typeof rawEntry !== 'object') continue;
      const e = rawEntry as Partial<BattleHistoryEntry>;
      if (
        typeof e.id !== 'string' ||
        e.id.length === 0 ||
        !e.mode ||
        !validBattleModes.includes(e.mode)
      ) {
        continue;
      }
      cleanedHistory.push({
        id: e.id,
        mode: e.mode,
        stageName:
          typeof e.stageName === 'string' && e.stageName.trim()
            ? e.stageName
            : '未知战局',
        won: Boolean(e.won),
        totalRounds: toFiniteInt(e.totalRounds, 1, 1),
        totalDamageDealt: toFiniteInt(e.totalDamageDealt, 0, 0),
        timestamp: toFiniteNumber(e.timestamp, now, 0),
        ...(typeof e.mvpTemplateId === 'string' && BEAST_MAP[e.mvpTemplateId]
          ? { mvpTemplateId: e.mvpTemplateId }
          : {}),
      });
      if (cleanedHistory.length >= 10) break;
    }
    recentBattles = cleanedHistory;
  }

  const validStageIdSet = new Set(CHAPTER_STAGES.map((s) => s.id));
  const validQuestIdSet = new Set(QUESTS.map((q) => q.id));
  const validAdventureIdSet = new Set(ADVENTURE_EVENTS.map((a) => a.id));

  const sanitized: GameState = {
    version: SAVE_VERSION,
    activeTab:
      candidate.activeTab && VALID_TABS.includes(candidate.activeTab)
        ? candidate.activeTab
        : fallback.activeTab,
    spiritStones: toFiniteInt(candidate.spiritStones, fallback.spiritStones, 0),
    jade: toFiniteInt(candidate.jade, fallback.jade, 0),
    eggs: toFiniteInt(candidate.eggs, fallback.eggs, 0),
    beastExpPool: toFiniteInt(candidate.beastExpPool, fallback.beastExpPool, 0),
    beasts,
    formation,
    codexUnlocked: Array.from(codexSet),
    currentStageIndex: toFiniteInt(
      candidate.currentStageIndex,
      fallback.currentStageIndex,
      0,
      maxStageIdx
    ),
    clearedStageIds: dedupeStrings(candidate.clearedStageIds).filter((id) =>
      validStageIdSet.has(id)
    ),
    towerFloor: toFiniteInt(candidate.towerFloor, fallback.towerFloor, 1),
    worldBossBestDamage: toFiniteInt(
      candidate.worldBossBestDamage,
      fallback.worldBossBestDamage,
      0
    ),
    worldBossAttemptsToday: toFiniteInt(
      candidate.worldBossAttemptsToday,
      fallback.worldBossAttemptsToday,
      0
    ),
    totalWorldBossBattles: toFiniteInt(
      candidate.totalWorldBossBattles,
      toFiniteInt(candidate.worldBossAttemptsToday, 0, 0),
      0
    ),
    pityCounter: toFiniteInt(candidate.pityCounter, fallback.pityCounter, 0, 49),
    totalSummons: toFiniteInt(candidate.totalSummons, fallback.totalSummons, 0),
    totalDevours: toFiniteInt(candidate.totalDevours, fallback.totalDevours, 0),
    totalBattlesWon: toFiniteInt(
      candidate.totalBattlesWon,
      fallback.totalBattlesWon,
      0
    ),
    totalBossBattles: toFiniteInt(
      candidate.totalBossBattles,
      fallback.totalBossBattles,
      0
    ),
    claimedQuestIds: dedupeStrings(candidate.claimedQuestIds).filter((id) =>
      validQuestIdSet.has(id)
    ),
    completedAdventureIds: dedupeStrings(candidate.completedAdventureIds).filter(
      (id) => validAdventureIdSet.has(id)
    ),
    lastIdleClaimAt: toFiniteNumber(
      candidate.lastIdleClaimAt,
      fallback.lastIdleClaimAt,
      0
    ),
    audio: {
      bgmEnabled:
        typeof candidate.audio?.bgmEnabled === 'boolean'
          ? candidate.audio.bgmEnabled
          : fallback.audio.bgmEnabled,
      sfxEnabled:
        typeof candidate.audio?.sfxEnabled === 'boolean'
          ? candidate.audio.sfxEnabled
          : fallback.audio.sfxEnabled,
      volume: toFiniteNumber(
        candidate.audio?.volume,
        fallback.audio.volume,
        0,
        1
      ),
    },
    createdAt: toFiniteNumber(candidate.createdAt, fallback.createdAt, 0),
    artifactEssence: toFiniteInt(
      candidate.artifactEssence,
      fallback.artifactEssence,
      0
    ),
    artifacts,
    equippedArtifactId,
    secretRealm,
    checkInDaysClaimed: toFiniteInt(candidate.checkInDaysClaimed, 0, 0, 7),
    lastCheckInDate:
      typeof candidate.lastCheckInDate === 'string' &&
      DATE_STRING_RE.test(candidate.lastCheckInDate)
        ? candidate.lastCheckInDate
        : null,
    stanceId:
      candidate.stanceId && STANCE_MAP[candidate.stanceId]
        ? candidate.stanceId
        : 'bagua',
    fastIdleUsesToday: toFiniteInt(candidate.fastIdleUsesToday, 0, 0),
    runes,
    equippedRunes,
    arenaRank: toFiniteInt(candidate.arenaRank, fallback.arenaRank, 1),
    arenaMedals: toFiniteInt(candidate.arenaMedals, fallback.arenaMedals, 0),
    arenaWinsToday: toFiniteInt(
      candidate.arenaWinsToday,
      fallback.arenaWinsToday,
      0
    ),
    sectLevel: toFiniteInt(candidate.sectLevel, fallback.sectLevel, 1),
    sectContribution: toFiniteInt(
      candidate.sectContribution,
      fallback.sectContribution,
      0
    ),
    sectPrayedDate:
      typeof candidate.sectPrayedDate === 'string' &&
      DATE_STRING_RE.test(candidate.sectPrayedDate)
        ? candidate.sectPrayedDate
        : null,
    sectTech: {
      atkLv: toFiniteInt(candidate.sectTech?.atkLv, 0, 0, 15),
      hpLv: toFiniteInt(candidate.sectTech?.hpLv, 0, 0, 15),
      idleLv: toFiniteInt(candidate.sectTech?.idleLv, 0, 0, 15),
      critLv: toFiniteInt(candidate.sectTech?.critLv, 0, 0, 15),
    },
    lastDailyResetDate: hasValidResetDate
      ? candidate.lastDailyResetDate!
      : todayStr,
    ...(formationPresets !== undefined ? { formationPresets } : {}),
    ...(recentBattles !== undefined ? { recentBattles } : {}),
  };

  if (hasValidResetDate && sanitized.lastDailyResetDate !== todayStr) {
    return applyDailyResetIfNeeded(sanitized, todayStr);
  }
  return sanitized;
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
  if (!Number.isFinite(count) || !Number.isInteger(count) || count <= 0) {
    return null;
  }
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
  if (!Number.isFinite(levels) || !Number.isInteger(levels) || levels <= 0) {
    return null;
  }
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

  const nextFormation: (string | null)[] = state.formation.map((slotUid) =>
    slotUid && consumedSet.has(slotUid) ? null : slotUid
  );
  if (nextFormation.every((s) => s === null) && nextBeasts.length > 0) {
    const fallbackUid =
      nextBeasts.find((b) => b.uid === uid)?.uid ?? nextBeasts[0].uid;
    (nextFormation as (string | null)[])[0] = fallbackUid;
  }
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

  const nextFormation: (string | null)[] = state.formation.map((slotUid) =>
    slotUid && actualConsumedSet.has(slotUid) ? null : slotUid
  );
  if (nextFormation.every((s) => s === null) && nextBeasts.length > 0) {
    const fallbackUid =
      nextBeasts.find((b) => b.uid === targetUid)?.uid ?? nextBeasts[0].uid;
    (nextFormation as (string | null)[])[0] = fallbackUid;
  }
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
    const deployedCount = nextFormation.filter((s) => s !== null).length;
    if (nextFormation[slotIndex] !== null && deployedCount <= 1) {
      return state;
    }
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

function arrangeTeamSlots(
  team: OwnedBeast[],
  powerByUid: Map<string, number>
): (string | null)[] {
  const isFront = (b: OwnedBeast) => {
    const role = BEAST_MAP[b.templateId]?.role;
    return role === 'tank' || role === 'warrior';
  };
  const frontSortWeight = (b: OwnedBeast) =>
    BEAST_MAP[b.templateId]?.role === 'tank' ? 1 : 0;

  const frontLine = team
    .filter(isFront)
    .sort((a, b) => {
      const rw = frontSortWeight(b) - frontSortWeight(a);
      if (rw !== 0) return rw;
      return (powerByUid.get(b.uid) ?? 0) - (powerByUid.get(a.uid) ?? 0);
    });
  const backLine = team
    .filter((b) => !isFront(b))
    .sort((a, b) => (powerByUid.get(b.uid) ?? 0) - (powerByUid.get(a.uid) ?? 0));

  const slots: (string | null)[] = [null, null, null, null, null];
  const assigned = new Set<string>();

  for (let s = 0; s < 2; s++) {
    const pick = frontLine.shift() ?? backLine.shift();
    if (pick && !assigned.has(pick.uid)) {
      slots[s] = pick.uid;
      assigned.add(pick.uid);
    }
  }

  const remaining = [...backLine, ...frontLine].filter(
    (b) => !assigned.has(b.uid)
  );
  for (let s = 2; s < 5; s++) {
    const pick = remaining.shift();
    if (pick) {
      slots[s] = pick.uid;
      assigned.add(pick.uid);
    }
  }

  return slots;
}

export function autoBestFormationAction(state: GameState): GameState {
  if (state.beasts.length === 0) return state;

  const codexCount = state.codexUnlocked.length;
  const equippedArtifact = getEquippedArtifactParam(state);
  const stance = getActiveStance(state);
  const sectTech = state.sectTech;
  const runeData = {
    runes: state.runes,
    equippedRunes: state.equippedRunes,
  };

  const powerByUid = new Map<string, number>();
  for (const beast of state.beasts) {
    const role = BEAST_MAP[beast.templateId]?.role;
    const tentativeSlot = role === 'tank' || role === 'warrior' ? 0 : 2;
    const power = computeBeastStats(
      beast,
      codexCount,
      undefined,
      equippedArtifact,
      undefined,
      stance,
      tentativeSlot,
      getBeastEquippedRunes(beast.uid, state.runes, state.equippedRunes),
      sectTech
    ).power;
    powerByUid.set(beast.uid, power);
  }

  const sortedAll = [...state.beasts].sort(
    (a, b) => (powerByUid.get(b.uid) ?? 0) - (powerByUid.get(a.uid) ?? 0)
  );

  // Prefer distinct templateIds first so more bonds & combo ults can activate
  const seenTemplates = new Set<string>();
  const distinctBest: OwnedBeast[] = [];
  for (const beast of sortedAll) {
    if (!seenTemplates.has(beast.templateId)) {
      seenTemplates.add(beast.templateId);
      distinctBest.push(beast);
    }
  }

  let chosenTeam: OwnedBeast[];
  if (distinctBest.length <= 5) {
    chosenTeam = [...distinctBest];
    if (chosenTeam.length < 5) {
      const chosenUids = new Set(chosenTeam.map((b) => b.uid));
      for (const beast of sortedAll) {
        if (chosenTeam.length >= 5) break;
        if (!chosenUids.has(beast.uid)) {
          chosenTeam.push(beast);
          chosenUids.add(beast.uid);
        }
      }
    }
  } else {
    // Build a top candidate pool (top 8 + combo partners up to 10)
    const pool: OwnedBeast[] = distinctBest.slice(0, 8);
    const poolTemplateSet = new Set(pool.map((b) => b.templateId));
    const partnerTemplateIds = new Set<string>();
    for (const combo of COMBO_ULTS) {
      if (combo.requiredBeastIds.some((id) => poolTemplateSet.has(id))) {
        for (const id of combo.requiredBeastIds) {
          partnerTemplateIds.add(id);
        }
      }
    }
    for (const beast of distinctBest.slice(8)) {
      if (pool.length >= 10) break;
      if (partnerTemplateIds.has(beast.templateId)) {
        pool.push(beast);
        poolTemplateSet.add(beast.templateId);
      }
    }
    for (const beast of distinctBest.slice(8)) {
      if (pool.length >= 10) break;
      if (!poolTemplateSet.has(beast.templateId)) {
        pool.push(beast);
        poolTemplateSet.add(beast.templateId);
      }
    }

    let bestTeam = pool.slice(0, 5);
    let bestScore = -1;

    const scoreTeam = (team: OwnedBeast[]): number => {
      const arranged = arrangeTeamSlots(team, powerByUid);
      const slotByUid = new Map<string, number>();
      arranged.forEach((uid, idx) => {
        if (uid) slotByUid.set(uid, idx);
      });
      const slotIndices = team.map((b, i) => slotByUid.get(b.uid) ?? i);
      const power = computeTeamPower(
        team,
        codexCount,
        equippedArtifact,
        undefined,
        stance,
        runeData,
        sectTech,
        slotIndices
      );
      const combos = getActiveCombos(team);
      return power + combos.length * Math.max(500, Math.round(power * 0.08));
    };

    const current: OwnedBeast[] = [];
    const search = (startIdx: number) => {
      if (current.length === 5) {
        const s = scoreTeam(current);
        if (s > bestScore) {
          bestScore = s;
          bestTeam = [...current];
        }
        return;
      }
      const needed = 5 - current.length;
      for (let i = startIdx; i <= pool.length - needed; i++) {
        current.push(pool[i]);
        search(i + 1);
        current.pop();
      }
    };
    search(0);
    chosenTeam = bestTeam;
  }

  return {
    ...state,
    formation: arrangeTeamSlots(chosenTeam, powerByUid),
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

function buildBattleHistoryEntry(
  mode: 'stage' | 'tower' | 'boss' | 'realm' | 'arena',
  snapshot: BattleSnapshot,
  stageName: string,
  now = Date.now()
): BattleHistoryEntry {
  const report = analyzeBattle(snapshot);
  const mvpAlly =
    (report.mvpAllyUid
      ? snapshot.initialAllies.find((a) => a.uid === report.mvpAllyUid)
      : undefined) ?? snapshot.initialAllies[0];

  return {
    id: createUid('battle', now),
    mode,
    stageName,
    won: snapshot.winner === 'ally',
    totalRounds: snapshot.totalRounds,
    totalDamageDealt: snapshot.totalDamageDealt,
    timestamp: now,
    ...(mvpAlly?.templateId ? { mvpTemplateId: mvpAlly.templateId } : {}),
  };
}

export function resolveBattleResultAction(
  state: GameState,
  mode: 'stage' | 'tower' | 'boss' | 'realm' | 'arena',
  snapshot: BattleSnapshot,
  stage?: ChapterStage,
  contextId?: string,
  todayStr = getTodayDateString()
): { nextState: GameState; reward: BattleResolutionReward } {
  const won = snapshot.winner === 'ally';

  if (mode === 'arena') {
    const baseState = applyDailyResetIfNeeded(state, todayStr);
    const rival = contextId
      ? ARENA_RIVALS.find((r) => r.id === contextId)
      : undefined;
    const arenaStageName =
      stage?.name ?? (rival ? `${rival.tier} · ${rival.name}` : '山海演武台');
    const historyEntry = buildBattleHistoryEntry('arena', snapshot, arenaStageName);
    if (!won) {
      const consolationStones = 80;
      const consolationMedals = 15;
      return {
        nextState: appendBattleHistoryAction(
          {
            ...baseState,
            spiritStones: baseState.spiritStones + consolationStones,
            arenaMedals: baseState.arenaMedals + consolationMedals,
          },
          historyEntry
        ),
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
      spiritStones: stage?.rewards.spiritStones ?? 350,
      beastExp: stage?.rewards.beastExp ?? 250,
      jade: rewardJade,
      arenaMedals: rewardMedals,
      droppedRune,
    };

    const nextRank = rival
      ? Math.min(baseState.arenaRank, rival.rankTarget)
      : Math.max(1, baseState.arenaRank - 20);

    return {
      nextState: appendBattleHistoryAction(
        {
          ...baseState,
          spiritStones: baseState.spiritStones + reward.spiritStones,
          beastExpPool: baseState.beastExpPool + reward.beastExp,
          jade: baseState.jade + (reward.jade ?? 0),
          runes: [droppedRune, ...baseState.runes],
          arenaRank: nextRank,
          arenaMedals: baseState.arenaMedals + rewardMedals,
          arenaWinsToday: baseState.arenaWinsToday + 1,
          totalBattlesWon: baseState.totalBattlesWon + 1,
        },
        historyEntry
      ),
      reward,
    };
  }

  if (mode === 'realm') {
    const realmStageName = stage?.name ?? '洪荒秘境';
    const historyEntry = buildBattleHistoryEntry('realm', snapshot, realmStageName);
    if (!won || !state.secretRealm) {
      const consolationStones = 60;
      return {
        nextState: appendBattleHistoryAction(
          {
            ...state,
            spiritStones: state.spiritStones + consolationStones,
          },
          historyEntry
        ),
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
      nextState: appendBattleHistoryAction(
        {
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
        historyEntry
      ),
      reward,
    };
  }

  if (mode === 'stage') {
    const stageName = stage?.name ?? '山海历练';
    const historyEntry = buildBattleHistoryEntry('stage', snapshot, stageName);
    if (!won) {
      const consolationStones = Math.round((stage?.rewards.spiritStones ?? 100) * 0.15);
      const consolationExp = Math.round((stage?.rewards.beastExp ?? 80) * 0.15);
      return {
        nextState: appendBattleHistoryAction(
          {
            ...state,
            spiritStones: state.spiritStones + consolationStones,
            beastExpPool: state.beastExpPool + consolationExp,
            totalBossBattles: state.totalBossBattles + (stage?.isBoss ? 1 : 0),
          },
          historyEntry
        ),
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
      nextState: appendBattleHistoryAction(
        {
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
        historyEntry
      ),
      reward,
    };
  }

  if (mode === 'tower') {
    const towerStageName = stage?.name ?? `昆仑镇妖塔·第${state.towerFloor}层`;
    const historyEntry = buildBattleHistoryEntry('tower', snapshot, towerStageName);
    if (!won) {
      return {
        nextState: appendBattleHistoryAction(state, historyEntry),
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
      nextState: appendBattleHistoryAction(
        {
          ...state,
          spiritStones: state.spiritStones + reward.spiritStones,
          beastExpPool: state.beastExpPool + reward.beastExp,
          jade: state.jade + (reward.jade ?? 0),
          eggs: state.eggs + (reward.eggs ?? 0),
          runes: [droppedRune, ...state.runes],
          towerFloor: state.towerFloor + 1,
          totalBattlesWon: state.totalBattlesWon + 1,
        },
        historyEntry
      ),
      reward,
    };
  }

  // World Boss mode
  const baseState = applyDailyResetIfNeeded(state, todayStr);
  const bossStageName = stage?.name ?? '洪荒世界首领';
  const bossHistoryEntry = buildBattleHistoryEntry('boss', snapshot, bossStageName);
  const isNewRecord = snapshot.totalDamageDealt > baseState.worldBossBestDamage;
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
    nextState: appendBattleHistoryAction(
      {
        ...baseState,
        spiritStones: baseState.spiritStones + reward.spiritStones,
        beastExpPool: baseState.beastExpPool + reward.beastExp,
        jade: baseState.jade + (reward.jade ?? 0),
        eggs: baseState.eggs + (reward.eggs ?? 0),
        artifactEssence: baseState.artifactEssence + (reward.artifactEssence ?? 0),
        runes: droppedRune ? [droppedRune, ...baseState.runes] : baseState.runes,
        worldBossBestDamage: Math.max(
          baseState.worldBossBestDamage,
          snapshot.totalDamageDealt
        ),
        worldBossAttemptsToday: baseState.worldBossAttemptsToday + 1,
        totalWorldBossBattles: (baseState.totalWorldBossBattles ?? 0) + 1,
        totalBattlesWon: baseState.totalBattlesWon + (won ? 1 : 0),
        totalBossBattles: baseState.totalBossBattles + 1,
      },
      bossHistoryEntry
    ),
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
    const difficulty: SecretRealmDifficulty = realm.difficulty ?? 'normal';
    const diffMult = REALM_DIFFICULTY_META[difficulty]?.rewardMult ?? 1;
    const stonesGain = Math.round(250 * diffMult);
    const essenceGain = Math.round(60 * diffMult);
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

export function exportSaveCodeAction(state: GameState): string {
  return encodeVersionedSaveCode(state);
}

export function importSaveCodeAction(code: string): GameState | null {
  return decodeSaveCodeSafe(code);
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

export function claimFastIdleAction(
  state: GameState,
  todayStr = getTodayDateString()
): {
  nextState: GameState;
  spiritStones: number;
  beastExp: number;
  costJade: number;
} | null {
  const baseState = applyDailyResetIfNeeded(state, todayStr);
  const stageIdx = Math.max(
    0,
    Math.min(baseState.currentStageIndex, Math.max(0, CHAPTER_STAGES.length - 1))
  );
  const stage = CHAPTER_STAGES[stageIdx];
  const rate = stage?.idlePerMin ?? { spiritStones: 20, beastExp: 15 };
  const idleMult = 1 + (baseState.sectTech?.idleLv ?? 0) * 0.08;
  const spiritStones = Math.round(rate.spiritStones * 120 * idleMult);
  const beastExp = Math.round(rate.beastExp * 120 * idleMult);
  const costJade = baseState.fastIdleUsesToday === 0 ? 0 : 50;

  if (baseState.jade < costJade) return null;

  return {
    nextState: {
      ...baseState,
      jade: baseState.jade - costJade,
      spiritStones: baseState.spiritStones + spiritStones,
      beastExpPool: baseState.beastExpPool + beastExp,
      fastIdleUsesToday: baseState.fastIdleUsesToday + 1,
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
