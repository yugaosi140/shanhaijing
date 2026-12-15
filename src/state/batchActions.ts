import { BEAST_MAP, STANCE_MAP } from '../data';
import {
  getExpCostForLevel,
  getRuneSalvageValue,
  getStoneCostForLevel,
} from '../engine';
import type {
  BattleHistoryEntry,
  BeastSkin,
  FormationPreset,
  FormationPresetId,
  GameState,
  OwnedBeast,
  OwnedRune,
  Rarity,
} from '../types/game';
import {
  devourBeastsAction,
  levelUpBeastAction,
  type DevourOutcome,
} from './gameActions';

const VALID_SKINS: BeastSkin[] = ['classic', 'gilded', 'ink'];
const VALID_PRESET_IDS: FormationPresetId[] = ['main', 'arena', 'boss'];
const DEFAULT_PRESET_NAMES: Record<FormationPresetId, string> = {
  main: '主线推图',
  arena: '演武争锋',
  boss: '洪荒Boss',
};

const RARITY_RANK: Record<Rarity, number> = {
  R: 0,
  SR: 1,
  SSR: 2,
  UR: 3,
  SP: 4,
};

/** Computes refunded spirit stones and artifact essence for salvaging a single rune. */
export function computeRuneSalvageReward(rune: OwnedRune): {
  spiritStones: number;
  artifactEssence: number;
} {
  return getRuneSalvageValue(rune);
}

/** Collects every rune UID currently equipped on any owned beast. */
export function getAllEquippedRuneUids(state: GameState): Set<string> {
  const equipped = new Set<string>();
  for (const slotMap of Object.values(state.equippedRunes)) {
    if (!slotMap) continue;
    for (const runeUid of Object.values(slotMap)) {
      if (typeof runeUid === 'string' && runeUid.length > 0) {
        equipped.add(runeUid);
      }
    }
  }
  return equipped;
}

/** Batch-salvages unequipped runes up to `maxRarity` (`'R'` or `'SR'`), never touching equipped runes. */
export function batchSalvageRunesAction(
  state: GameState,
  maxRarity: 'R' | 'SR'
): {
  nextState: GameState;
  salvagedCount: number;
  spiritStones: number;
  artifactEssence: number;
} {
  const allowed = new Set<Rarity>(maxRarity === 'SR' ? ['R', 'SR'] : ['R']);
  const equippedRuneUids = getAllEquippedRuneUids(state);

  const keptRunes: OwnedRune[] = [];
  let salvagedCount = 0;
  let spiritStones = 0;
  let artifactEssence = 0;

  for (const rune of state.runes) {
    if (!equippedRuneUids.has(rune.uid) && allowed.has(rune.rarity)) {
      const reward = computeRuneSalvageReward(rune);
      salvagedCount += 1;
      spiritStones += reward.spiritStones;
      artifactEssence += reward.artifactEssence;
    } else {
      keptRunes.push(rune);
    }
  }

  if (salvagedCount === 0) {
    return {
      nextState: state,
      salvagedCount: 0,
      spiritStones: 0,
      artifactEssence: 0,
    };
  }

  return {
    nextState: {
      ...state,
      runes: keptRunes,
      spiritStones: state.spiritStones + spiritStones,
      artifactEssence: state.artifactEssence + artifactEssence,
    },
    salvagedCount,
    spiritStones,
    artifactEssence,
  };
}

/** Iteratively levels up the lowest-level deployed beast by +1 level up to `maxSteps` times. */
export function quickUpgradeFormationAction(
  state: GameState,
  maxSteps = 20
): {
  nextState: GameState;
  upgradedSteps: number;
  spentStones: number;
  spentExp: number;
  lowestDeployedLevel: number | null;
} {
  const computeMinDeployedLevel = (s: GameState): number | null => {
    const map = new Map(s.beasts.map((b) => [b.uid, b]));
    let minLv: number | null = null;
    for (const uid of s.formation) {
      if (!uid) continue;
      const b = map.get(uid);
      if (!b) continue;
      if (minLv === null || b.level < minLv) minLv = b.level;
    }
    return minLv;
  };

  if (!Number.isFinite(maxSteps) || maxSteps <= 0) {
    return {
      nextState: state,
      upgradedSteps: 0,
      spentStones: 0,
      spentExp: 0,
      lowestDeployedLevel: computeMinDeployedLevel(state),
    };
  }
  const limit = Math.min(200, Math.floor(maxSteps));
  const deployedUids = state.formation.filter((u): u is string => Boolean(u));
  if (deployedUids.length === 0) {
    return {
      nextState: state,
      upgradedSteps: 0,
      spentStones: 0,
      spentExp: 0,
      lowestDeployedLevel: null,
    };
  }

  let curr = state;
  let upgradedSteps = 0;
  let spentStones = 0;
  let spentExp = 0;

  for (let step = 0; step < limit; step++) {
    const beastByUid = new Map(curr.beasts.map((b) => [b.uid, b]));
    let lowestBeast: OwnedBeast | null = null;
    for (const uid of deployedUids) {
      const beast = beastByUid.get(uid);
      if (!beast || beast.level >= 200) continue;
      if (!lowestBeast || beast.level < lowestBeast.level) {
        lowestBeast = beast;
      }
    }
    if (!lowestBeast) break;

    const stonesNeed = getStoneCostForLevel(lowestBeast.level);
    const expNeed = getExpCostForLevel(lowestBeast.level);
    const next = levelUpBeastAction(curr, lowestBeast.uid, 1);
    if (!next) break;

    curr = next;
    upgradedSteps += 1;
    spentStones += stonesNeed;
    spentExp += expNeed;
  }

  return {
    nextState: curr,
    upgradedSteps,
    spentStones,
    spentExp,
    lowestDeployedLevel: computeMinDeployedLevel(curr),
  };
}

/** Devours unlocked, undeployed low-rarity fodder beasts into `targetUid`, skipping self, locked, and deployed units. */
export function batchDevourLowRarityAction(
  state: GameState,
  targetUid: string,
  maxFodderRarity: 'R' | 'SR' = 'R',
  limit = 6
): (DevourOutcome & { consumedCount: number }) | null {
  if (!Number.isFinite(limit) || limit <= 0) return null;
  const safeLimit = Math.floor(limit);
  if (!state.beasts.some((b) => b.uid === targetUid)) return null;

  const allowed = new Set<Rarity>(
    maxFodderRarity === 'SR' ? ['R', 'SR'] : ['R']
  );
  const deployedSet = new Set(state.formation.filter((u): u is string => Boolean(u)));

  const candidates = state.beasts
    .filter((b) => {
      if (b.uid === targetUid || b.locked || deployedSet.has(b.uid)) {
        return false;
      }
      const rarity = BEAST_MAP[b.templateId]?.rarity;
      return Boolean(rarity && allowed.has(rarity));
    })
    .sort((a, b) => {
      const ra = RARITY_RANK[BEAST_MAP[a.templateId]?.rarity ?? 'R'];
      const rb = RARITY_RANK[BEAST_MAP[b.templateId]?.rarity ?? 'R'];
      if (ra !== rb) return ra - rb;
      if (a.stars !== b.stars) return a.stars - b.stars;
      return a.level - b.level;
    })
    .slice(0, safeLimit);

  if (candidates.length === 0) return null;

  const outcome = devourBeastsAction(
    state,
    targetUid,
    candidates.map((c) => c.uid)
  );
  if (!outcome) return null;

  return {
    ...outcome,
    consumedCount: candidates.length,
  };
}

/** Directly sets a beast's skin to `'classic'`, `'gilded'`, or `'ink'`. */
export function setBeastSkinAction(
  state: GameState,
  uid: string,
  skin: BeastSkin
): GameState | null {
  if (!VALID_SKINS.includes(skin)) return null;
  if (!state.beasts.some((b) => b.uid === uid)) return null;

  return {
    ...state,
    beasts: state.beasts.map((b) => (b.uid === uid ? { ...b, skin } : b)),
  };
}

/** Saves the current formation, stance, and equipped artifact into a named preset slot (`main` | `arena` | `boss`). */
export function saveFormationPresetAction(
  state: GameState,
  presetId: FormationPresetId,
  name?: string
): GameState {
  if (!VALID_PRESET_IDS.includes(presetId)) return state;

  const existing = state.formationPresets ?? [];
  const trimmedName = typeof name === 'string' ? name.trim().slice(0, 24) : '';
  const preset: FormationPreset = {
    id: presetId,
    name: trimmedName || DEFAULT_PRESET_NAMES[presetId],
    formation: [...state.formation],
    stanceId: state.stanceId,
    artifactId: state.equippedArtifactId,
    updatedAt: Date.now(),
  };

  const nextPresets = [
    ...existing.filter((p) => p.id !== presetId),
    preset,
  ];

  return {
    ...state,
    formationPresets: nextPresets,
  };
}

/** Loads a saved formation preset, pruning missing/duplicate beast UIDs and ensuring at least 1 beast remains deployed. */
export function loadFormationPresetAction(
  state: GameState,
  presetId: FormationPresetId
): GameState | null {
  const preset = (state.formationPresets ?? []).find((p) => p.id === presetId);
  if (!preset) return null;

  const validBeastUids = new Set(state.beasts.map((b) => b.uid));
  const seen = new Set<string>();
  const nextFormation: (string | null)[] = Array.from({ length: 5 }, (_, idx) => {
    const uid = preset.formation[idx];
    if (typeof uid === 'string' && validBeastUids.has(uid) && !seen.has(uid)) {
      seen.add(uid);
      return uid;
    }
    return null;
  });

  if (!nextFormation.some((s) => s !== null) && state.beasts.length > 0) {
    nextFormation[0] = state.beasts[0].uid;
  }

  const nextStanceId = STANCE_MAP[preset.stanceId]
    ? preset.stanceId
    : state.stanceId;

  let nextArtifactId = state.equippedArtifactId;
  if (preset.artifactId === null) {
    nextArtifactId = null;
  } else if (state.artifacts.some((a) => a.artifactId === preset.artifactId)) {
    nextArtifactId = preset.artifactId;
  }

  return {
    ...state,
    formation: nextFormation,
    stanceId: nextStanceId,
    equippedArtifactId: nextArtifactId,
  };
}

/** Appends a battle history entry into a 10-item ring buffer (newest first). */
export function appendBattleHistoryAction(
  state: GameState,
  entry: BattleHistoryEntry
): GameState {
  const cleanEntry: BattleHistoryEntry = {
    id: entry.id,
    mode: entry.mode,
    stageName: entry.stageName || '未知战局',
    won: Boolean(entry.won),
    totalRounds: Number.isFinite(entry.totalRounds)
      ? Math.max(1, Math.floor(entry.totalRounds))
      : 1,
    totalDamageDealt: Number.isFinite(entry.totalDamageDealt)
      ? Math.max(0, Math.floor(entry.totalDamageDealt))
      : 0,
    timestamp: Number.isFinite(entry.timestamp)
      ? Math.max(0, entry.timestamp)
      : Date.now(),
    ...(typeof entry.mvpTemplateId === 'string' && entry.mvpTemplateId
      ? { mvpTemplateId: entry.mvpTemplateId }
      : {}),
  };

  const nextHistory = [cleanEntry, ...(state.recentBattles ?? [])].slice(0, 10);
  return {
    ...state,
    recentBattles: nextHistory,
  };
}
