import { BEAST_MAP, BONDS, COMBO_ULTS } from '../data';
import type {
  ArtifactDef,
  BondDef,
  ComboUltDef,
  ComputedStats,
  Faction,
  FormationStanceDef,
  OwnedBeast,
  OwnedRune,
  RelicDef,
  RuneSlot,
  SectTechState,
} from '../types/game';
import {
  computeRuneStatsAtLevel,
  getActiveRuneSetBonuses,
  getBeastEquippedRunes,
} from './runeEngine';

export function getActiveBonds(beasts: OwnedBeast[]): BondDef[] {
  if (beasts.length === 0) return [];

  const factionCounts: Partial<Record<Faction, number>> = {};
  const templateIds = new Set<string>();

  for (const beast of beasts) {
    templateIds.add(beast.templateId);
    const template = BEAST_MAP[beast.templateId];
    if (template) {
      factionCounts[template.faction] = (factionCounts[template.faction] ?? 0) + 1;
    }
  }

  return BONDS.filter((bond) => {
    if (bond.type === 'faction') {
      if (!bond.requiredFaction) return false;
      const needed = bond.requiredCount ?? 1;
      return (factionCounts[bond.requiredFaction] ?? 0) >= needed;
    }
    if (bond.type === 'synergy') {
      const reqIds = bond.requiredTemplateIds ?? [];
      return reqIds.length > 0 && reqIds.every((id) => templateIds.has(id));
    }
    return false;
  });
}

export function getActiveCombos(beasts: OwnedBeast[]): ComboUltDef[] {
  if (beasts.length === 0) return [];
  const templateIds = new Set(beasts.map((b) => b.templateId));
  return COMBO_ULTS.filter(
    (combo) =>
      combo.requiredBeastIds.length > 0 &&
      combo.requiredBeastIds.every((id) => templateIds.has(id)),
  );
}

export function computeBeastStats(
  beast: OwnedBeast,
  codexUnlockedCount: number,
  activeBonds?: BondDef[],
  equippedArtifact?: { def: ArtifactDef; level: number } | null,
  realmRelics?: RelicDef[],
  stance?: FormationStanceDef | null,
  slotIndex?: number,
  equippedRunesForBeast?: OwnedRune[],
  sectTech?: SectTechState | null,
): ComputedStats {
  const template = BEAST_MAP[beast.templateId];
  if (!template) {
    return {
      maxHp: 100,
      atk: 20,
      def: 10,
      spd: 100,
      crit: 0.1,
      critDmg: 1.5,
      power: 100,
    };
  }

  const level = Math.max(1, beast.level);
  const stars = Math.max(1, beast.stars);
  const starMult = 1 + (stars - 1) * 0.14;
  const evoDef = template.evolutions.find((e) => e.stage === beast.evolution);
  const evoMult = evoDef?.statMult ?? 1;
  const devourMult = 1 + Math.max(0, beast.devourBonusPct) / 100;
  const codexMult = 1 + Math.max(0, codexUnlockedCount) * 0.01;

  let extraHpPct = 0;
  let extraAtkPct = 0;
  let extraDefPct = 0;
  let extraSpdFlat = 0;
  let extraCritPct = 0;
  let extraCritDmgPct = 0;

  if (activeBonds && activeBonds.length > 0) {
    for (const bond of activeBonds) {
      extraHpPct += bond.bonuses.hpPct ?? 0;
      extraAtkPct += bond.bonuses.atkPct ?? 0;
      extraDefPct += bond.bonuses.defPct ?? 0;
      extraSpdFlat += bond.bonuses.spdFlat ?? 0;
      extraCritPct += bond.bonuses.critPct ?? 0;
    }
  }

  if (equippedArtifact) {
    const artScale = 1 + Math.max(0, equippedArtifact.level - 1) * 0.15;
    const bonus = equippedArtifact.def.baseStatBonus;
    extraHpPct += (bonus.hpPct ?? 0) * artScale;
    extraAtkPct += (bonus.atkPct ?? 0) * artScale;
    extraDefPct += (bonus.defPct ?? 0) * artScale;
    extraSpdFlat += Math.round((bonus.spdFlat ?? 0) * artScale);
    extraCritPct += (bonus.critPct ?? 0) * artScale;
    if (equippedArtifact.def.passiveKind === 'crit_amp') {
      extraCritDmgPct +=
        equippedArtifact.def.effectBaseValue +
        Math.max(0, equippedArtifact.level - 1) *
          equippedArtifact.def.effectPerLevel;
    }
  }

  if (realmRelics && realmRelics.length > 0) {
    for (const relic of realmRelics) {
      extraHpPct += relic.bonus.hpPct ?? 0;
      extraAtkPct += relic.bonus.atkPct ?? 0;
      extraDefPct += relic.bonus.defPct ?? 0;
      extraCritPct += relic.bonus.critPct ?? 0;
      extraCritDmgPct += relic.bonus.critDmgPct ?? 0;
    }
  }

  if (stance) {
    extraSpdFlat += stance.teamBonus.spdFlat ?? 0;
    extraCritPct += stance.teamBonus.critPct ?? 0;
    if (slotIndex !== undefined) {
      const rowBonus = slotIndex <= 1 ? stance.frontBonus : stance.backBonus;
      extraHpPct += rowBonus.hpPct ?? 0;
      extraAtkPct += rowBonus.atkPct ?? 0;
      extraDefPct += rowBonus.defPct ?? 0;
    }
  }

  let flatRuneHp = 0;
  let flatRuneAtk = 0;
  let flatRuneDef = 0;
  let flatRuneSpd = 0;
  let flatRuneCrit = 0;

  if (equippedRunesForBeast && equippedRunesForBeast.length > 0) {
    for (const rune of equippedRunesForBeast) {
      const st = computeRuneStatsAtLevel(rune);
      flatRuneHp += st.hp;
      flatRuneAtk += st.atk;
      flatRuneDef += st.def;
      flatRuneSpd += st.spd;
      flatRuneCrit += st.crit;
    }
    const setBonuses = getActiveRuneSetBonuses(equippedRunesForBeast);
    for (const entry of setBonuses) {
      if (entry.has2pc) {
        extraHpPct += entry.setDef.bonus2.hpPct ?? 0;
        extraAtkPct += entry.setDef.bonus2.atkPct ?? 0;
        extraDefPct += entry.setDef.bonus2.defPct ?? 0;
        extraSpdFlat += entry.setDef.bonus2.spdFlat ?? 0;
        extraCritPct += entry.setDef.bonus2.critPct ?? 0;
      }
      if (entry.has4pc) {
        if (entry.setDef.bonus4Kind === 'start_rage_spd') {
          extraSpdFlat += 8;
        } else if (entry.setDef.bonus4Kind === 'crit_dmg_amp') {
          extraCritDmgPct += 30;
        }
      }
    }
  }

  if (sectTech) {
    extraAtkPct += Math.max(0, sectTech.atkLv) * 3;
    extraHpPct += Math.max(0, sectTech.hpLv) * 3;
    extraCritPct += Math.max(0, sectTech.critLv) * 1.5;
  }

  const commonMult = starMult * evoMult * devourMult * codexMult;

  const baseHp = template.baseStats.hp + template.growth.hp * (level - 1);
  const baseAtk = template.baseStats.atk + template.growth.atk * (level - 1);
  const baseDef = template.baseStats.def + template.growth.def * (level - 1);

  const maxHp = Math.max(
    1,
    Math.round(baseHp * commonMult * (1 + extraHpPct / 100)) + flatRuneHp,
  );
  const atk = Math.max(
    1,
    Math.round(baseAtk * commonMult * (1 + extraAtkPct / 100)) + flatRuneAtk,
  );
  const def = Math.max(
    1,
    Math.round(baseDef * commonMult * (1 + extraDefPct / 100)) + flatRuneDef,
  );
  const spd = Math.max(
    1,
    Math.round(template.baseStats.spd + (stars - 1) * 1.5 + extraSpdFlat + flatRuneSpd),
  );
  const crit = Math.min(
    0.85,
    Number((template.baseStats.crit + extraCritPct / 100 + flatRuneCrit).toFixed(4)),
  );
  const critDmg = Number(
    (template.baseStats.critDmg + (stars - 1) * 0.02 + extraCritDmgPct / 100).toFixed(4),
  );

  const power = Math.round(
    maxHp * 0.28 +
      atk * 2.6 +
      def * 1.9 +
      spd * 3.5 +
      crit * 1200 +
      (critDmg - 1) * 450,
  );

  return {
    maxHp,
    atk,
    def,
    spd,
    crit,
    critDmg,
    power,
  };
}

export function computeTeamPower(
  beasts: OwnedBeast[],
  codexCount: number,
  equippedArtifact?: { def: ArtifactDef; level: number } | null,
  realmRelics?: RelicDef[],
  stance?: FormationStanceDef | null,
  runeData?: {
    runes: OwnedRune[];
    equippedRunes: Record<string, Partial<Record<RuneSlot, string>>>;
  },
  sectTech?: SectTechState | null,
  slotIndices?: number[],
): number {
  if (beasts.length === 0) return 0;
  const activeBonds = getActiveBonds(beasts);
  return beasts.reduce((sum, beast, idx) => {
    const beastRunes = runeData
      ? getBeastEquippedRunes(beast.uid, runeData.runes, runeData.equippedRunes)
      : undefined;
    const slotIndex = slotIndices?.[idx] ?? idx;
    return (
      sum +
      computeBeastStats(
        beast,
        codexCount,
        activeBonds,
        equippedArtifact,
        realmRelics,
        stance,
        slotIndex,
        beastRunes,
        sectTech,
      ).power
    );
  }, 0);
}

export function getExpCostForLevel(level: number): number {
  const lv = Math.max(1, Math.floor(level));
  return Math.round(80 + (lv - 1) * 35 + Math.pow(lv - 1, 1.55) * 12);
}

export function getStoneCostForLevel(level: number): number {
  const lv = Math.max(1, Math.floor(level));
  return Math.round(100 + (lv - 1) * 45 + Math.pow(lv - 1, 1.5) * 15);
}

export function getStarUpCost(stars: number): {
  stones: number;
  sameTemplateNeeded?: number;
  expCost: number;
} {
  const st = Math.max(1, Math.floor(stars));
  const stones = Math.round(400 * Math.pow(1.65, st - 1));
  const expCost = Math.round(300 * Math.pow(1.6, st - 1));
  const sameTemplateNeeded = st >= 2 ? (st >= 6 ? 2 : 1) : undefined;
  return {
    stones,
    sameTemplateNeeded,
    expCost,
  };
}
