import { RUNE_SETS } from '../data';
import type {
  OwnedRune,
  Rarity,
  RuneSetDef,
  RuneSetId,
  RuneSlot,
} from '../types/game';

const RUNE_SLOTS: RuneSlot[] = ['jiao', 'zhao', 'yu', 'jia'];
const RUNE_SET_IDS: RuneSetId[] = ['pojun', 'xuanming', 'jifeng', 'niepan'];

const RUNE_RARITY_ORDER: Rarity[] = ['R', 'SR', 'SSR', 'UR', 'SP'];
const RUNE_RARITY_WEIGHTS: Record<Rarity, number> = {
  R: 45,
  SR: 32,
  SSR: 16,
  UR: 6,
  SP: 1,
};

const RUNE_RARITY_MULT: Record<Rarity, number> = {
  R: 1.0,
  SR: 1.35,
  SSR: 1.75,
  UR: 2.25,
  SP: 2.8,
};

let runeUidSeq = 0;

export function rollRune(
  rng: () => number = Math.random,
  minRarity?: Rarity,
): OwnedRune {
  const minIdx = minRarity ? Math.max(0, RUNE_RARITY_ORDER.indexOf(minRarity)) : 0;
  const eligible = RUNE_RARITY_ORDER.slice(minIdx);
  const totalWeight = eligible.reduce((sum, r) => sum + RUNE_RARITY_WEIGHTS[r], 0);
  let roll = rng() * totalWeight;
  let rarity: Rarity = eligible[eligible.length - 1];
  for (const r of eligible) {
    roll -= RUNE_RARITY_WEIGHTS[r];
    if (roll <= 0) {
      rarity = r;
      break;
    }
  }

  const slot = RUNE_SLOTS[Math.min(RUNE_SLOTS.length - 1, Math.floor(rng() * RUNE_SLOTS.length))];
  const setId =
    RUNE_SET_IDS[Math.min(RUNE_SET_IDS.length - 1, Math.floor(rng() * RUNE_SET_IDS.length))];
  const mult = RUNE_RARITY_MULT[rarity];

  let mainStat: OwnedRune['mainStat'];
  switch (slot) {
    case 'jiao':
      mainStat = { atk: Math.round(35 * mult) };
      break;
    case 'zhao':
      mainStat = {
        crit: Number((0.03 * mult).toFixed(4)),
        atk: Math.round(16 * mult),
      };
      break;
    case 'yu':
      mainStat = {
        hp: Math.round(260 * mult),
        spd: Math.round(4 * mult),
      };
      break;
    case 'jia':
      mainStat = {
        def: Math.round(24 * mult),
        hp: Math.round(140 * mult),
      };
      break;
  }

  runeUidSeq += 1;
  const suffix = Math.floor(rng() * 1e9)
    .toString(36)
    .padStart(5, '0');

  return {
    uid: `rune_${Date.now()}_${runeUidSeq}_${suffix}`,
    slot,
    setId,
    rarity,
    level: 1,
    mainStat,
    obtainedAt: Date.now(),
  };
}

export function computeRuneStatsAtLevel(rune: OwnedRune): {
  hp: number;
  atk: number;
  def: number;
  spd: number;
  crit: number;
} {
  const scale = 1 + Math.max(0, rune.level - 1) * 0.18;
  return {
    hp: Math.round((rune.mainStat.hp ?? 0) * scale),
    atk: Math.round((rune.mainStat.atk ?? 0) * scale),
    def: Math.round((rune.mainStat.def ?? 0) * scale),
    spd: Math.round((rune.mainStat.spd ?? 0) * scale),
    crit: Number(((rune.mainStat.crit ?? 0) * scale).toFixed(4)),
  };
}

export function computeRunePowerScore(rune: OwnedRune): number {
  const st = computeRuneStatsAtLevel(rune);
  const rarityTie = RUNE_RARITY_ORDER.indexOf(rune.rarity) * 10;
  return Math.round(
    st.hp * 0.28 +
      st.atk * 2.6 +
      st.def * 1.9 +
      st.spd * 3.5 +
      st.crit * 1200 +
      rarityTie,
  );
}

export function getBeastEquippedRunes(
  beastUid: string,
  runes: OwnedRune[],
  equippedRunes: Record<string, Partial<Record<RuneSlot, string>>>,
): OwnedRune[] {
  const slotMap = equippedRunes[beastUid];
  if (!slotMap) return [];

  const runeByUid = new Map(runes.map((r) => [r.uid, r]));
  const result: OwnedRune[] = [];
  for (const slot of RUNE_SLOTS) {
    const runeUid = slotMap[slot];
    if (!runeUid) continue;
    const found = runeByUid.get(runeUid);
    if (found) result.push(found);
  }
  return result;
}

export function getActiveRuneSetBonuses(
  equipped: OwnedRune[],
): { setDef: RuneSetDef; count: number; has2pc: boolean; has4pc: boolean }[] {
  if (equipped.length === 0) return [];
  const counts: Partial<Record<RuneSetId, number>> = {};
  for (const rune of equipped) {
    counts[rune.setId] = (counts[rune.setId] ?? 0) + 1;
  }

  return RUNE_SETS.map((setDef) => {
    const count = counts[setDef.id] ?? 0;
    return {
      setDef,
      count,
      has2pc: count >= 2,
      has4pc: count >= 4,
    };
  }).filter((entry) => entry.has2pc);
}

const RUNE_SALVAGE_BASE: Record<Rarity, { stones: number; essence: number }> = {
  R: { stones: 60, essence: 8 },
  SR: { stones: 120, essence: 16 },
  SSR: { stones: 240, essence: 32 },
  UR: { stones: 450, essence: 60 },
  SP: { stones: 800, essence: 100 },
};

export function getRuneEnhanceCost(level: number): number {
  const safeLv = Number.isFinite(level) ? Math.max(1, Math.floor(level)) : 1;
  return 200 * safeLv;
}

export function getRuneSalvageValue(rune: OwnedRune): {
  spiritStones: number;
  artifactEssence: number;
} {
  const base = RUNE_SALVAGE_BASE[rune.rarity] ?? RUNE_SALVAGE_BASE.R;
  const lv = Number.isFinite(rune.level) ? Math.max(1, Math.floor(rune.level)) : 1;
  return {
    spiritStones: base.stones + (lv - 1) * 90,
    artifactEssence: base.essence + (lv - 1) * 5,
  };
}

export function compareRunePowerDelta(
  current: OwnedRune | null | undefined,
  candidate: OwnedRune,
): number {
  const curScore = current ? computeRunePowerScore(current) : 0;
  return computeRunePowerScore(candidate) - curScore;
}
