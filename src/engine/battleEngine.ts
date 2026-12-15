import { BEAST_MAP, FACTION_ADVANTAGE, SKILL_MAP } from '../data';
import type {
  ArtifactDef,
  BattleBuff,
  BattleEvent,
  BattleSnapshot,
  BattleUnitState,
  BondDef,
  ChapterStage,
  FormationStanceDef,
  OwnedBeast,
  OwnedRune,
  RelicDef,
  RuneSlot,
  SectTechState,
  SkillDef,
  SkillEffectType,
} from '../types/game';
import { getActiveRuneSetBonuses, getBeastEquippedRunes } from './runeEngine';
import { computeBeastStats, getActiveBonds, getActiveCombos } from './statsCalculator';

interface SimBuff extends BattleBuff {
  dotDamage?: number;
  appliedThisTurn?: boolean;
}

interface SimUnit extends BattleUnitState {
  buffs: SimBuff[];
  passiveLifesteal?: number;
  hasRound1RuneShield?: boolean;
  hasRoundEndRuneRegen?: boolean;
  xingtianSaveUsed?: boolean;
}

export interface SimulateBattleOptions {
  equippedArtifact?: { def: ArtifactDef; level: number } | null;
  realmRelics?: RelicDef[];
  realmHpBonusPct?: number;
  stance?: FormationStanceDef | null;
  runeData?: {
    runes: OwnedRune[];
    equippedRunes: Record<string, Partial<Record<RuneSlot, string>>>;
  };
  sectTech?: SectTechState | null;
  allySlotIndices?: number[];
}

const MAX_ROUNDS = 15;

function createPrng(seed: number): () => number {
  let state = (seed >>> 0) || 1;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function getStartingRage(passiveSkill: SkillDef | undefined): number {
  if (!passiveSkill) return 25;
  if (passiveSkill.description.includes('怒气')) {
    return 50;
  }
  return 25;
}

function createSimUnit(
  beast: OwnedBeast,
  side: 'ally' | 'enemy',
  slotIndex: number,
  codexCount: number,
  activeBonds: BondDef[],
  statScale = 1,
  options?: SimulateBattleOptions,
): SimUnit {
  const template = BEAST_MAP[beast.templateId];
  const equippedArtifact = side === 'ally' ? options?.equippedArtifact : null;
  const realmRelics = side === 'ally' ? options?.realmRelics : undefined;
  const stance = side === 'ally' ? options?.stance : null;
  const beastRunes =
    side === 'ally' && options?.runeData
      ? getBeastEquippedRunes(
          beast.uid,
          options.runeData.runes,
          options.runeData.equippedRunes,
        )
      : undefined;
  const sectTech = side === 'ally' ? options?.sectTech : null;
  const stats = computeBeastStats(
    beast,
    codexCount,
    activeBonds,
    equippedArtifact,
    realmRelics,
    stance,
    slotIndex,
    beastRunes,
    sectTech,
  );

  const hasSpringRelic = Boolean(
    options?.realmRelics?.some((r) => r.id === '_spring_hp_bonus'),
  );
  const realmHpBonus =
    side === 'ally' &&
    !hasSpringRelic &&
    typeof options?.realmHpBonusPct === 'number' &&
    Number.isFinite(options.realmHpBonusPct) &&
    options.realmHpBonusPct > 0
      ? 1 + options.realmHpBonusPct / 100
      : 1;
  const hpScale = statScale * realmHpBonus;
  const atkDefScale =
    statScale <= 2 ? statScale : Math.min(1.5, 1 + (statScale - 1) * 0.05);

  let maxHp = Math.max(1, Math.round(stats.maxHp * hpScale));
  let atk = Math.max(1, Math.round(stats.atk * atkDefScale));
  let def = Math.max(1, Math.round(stats.def * atkDefScale));
  let crit = stats.crit;
  let passiveLifesteal = 0;

  const passiveSkill = template ? SKILL_MAP[template.passiveSkillId] : undefined;
  if (passiveSkill) {
    for (const eff of passiveSkill.effects) {
      if (eff.kind === 'buff_atk') {
        atk = Math.max(1, Math.round(atk * (1 + eff.value)));
      } else if (eff.kind === 'buff_def') {
        def = Math.max(1, Math.round(def * (1 + eff.value)));
      } else if (eff.kind === 'lifesteal') {
        passiveLifesteal += eff.value;
      }
    }
    if (passiveSkill.id === 'sk_qiongqi_passive') {
      crit = Math.min(0.95, Number((crit + 0.08).toFixed(4)));
    }
  }

  let startRage = getStartingRage(passiveSkill);
  const critDmg = stats.critDmg;
  let hasRound1RuneShield = false;
  let hasRoundEndRuneRegen = false;

  if (side === 'ally') {
    if (stance?.teamBonus.startRage) {
      startRage += stance.teamBonus.startRage;
    }
    if (realmRelics && realmRelics.length > 0) {
      for (const relic of realmRelics) {
        startRage += relic.bonus.startRage ?? 0;
      }
    }
    if (equippedArtifact) {
      const artVal =
        equippedArtifact.def.effectBaseValue +
        Math.max(0, equippedArtifact.level - 1) * equippedArtifact.def.effectPerLevel;
      if (equippedArtifact.def.passiveKind === 'team_rage_start') {
        startRage += Math.round(artVal);
      }
    }
    if (beastRunes && beastRunes.length > 0) {
      const setBonuses = getActiveRuneSetBonuses(beastRunes);
      for (const entry of setBonuses) {
        if (!entry.has4pc) continue;
        switch (entry.setDef.bonus4Kind) {
          case 'round1_shield':
            hasRound1RuneShield = true;
            break;
          case 'start_rage_spd':
            startRage += 25;
            break;
          case 'round_regen':
            hasRoundEndRuneRegen = true;
            break;
        }
      }
    }
  }

  return {
    uid: `${side}_${beast.uid}`,
    templateId: beast.templateId,
    name: template?.name ?? beast.templateId,
    side,
    slotIndex,
    faction: template?.faction ?? 'jiuzhou',
    role: template?.role ?? 'warrior',
    rarity: template?.rarity ?? 'R',
    evolution: beast.evolution,
    maxHp,
    hp: maxHp,
    atk,
    def,
    spd: stats.spd,
    crit,
    critDmg,
    rage: Math.min(100, startRage),
    maxRage: 100,
    shield: 0,
    buffs: [],
    alive: true,
    skin: beast.skin,
    passiveLifesteal,
    hasRound1RuneShield,
    hasRoundEndRuneRegen,
    visual: template?.visual ?? {
      primaryColor: '#3bb2d0',
      secondaryColor: '#2a8ab8',
      accentColor: '#ffe7a8',
      auraColor: '#48c6ef',
      motif: 'dragon',
    },
  };
}

function clonePublicUnitState(unit: SimUnit): BattleUnitState {
  return {
    uid: unit.uid,
    templateId: unit.templateId,
    name: unit.name,
    side: unit.side,
    slotIndex: unit.slotIndex,
    faction: unit.faction,
    role: unit.role,
    rarity: unit.rarity,
    evolution: unit.evolution,
    maxHp: unit.maxHp,
    hp: unit.hp,
    atk: unit.atk,
    def: unit.def,
    spd: unit.spd,
    crit: unit.crit,
    critDmg: unit.critDmg,
    rage: unit.rage,
    maxRage: unit.maxRage,
    shield: unit.shield,
    buffs: unit.buffs.map(({ kind, value, turns }) => ({ kind, value, turns })),
    alive: unit.alive,
    skin: unit.skin,
    visual: { ...unit.visual },
  };
}

function getEffectiveAtk(unit: SimUnit): number {
  let mult = 1;
  for (const buff of unit.buffs) {
    if (buff.kind === 'buff_atk') mult += buff.value;
  }
  return Math.max(1, unit.atk * Math.max(0.2, mult));
}

function getEffectiveDef(unit: SimUnit): number {
  let mult = 1;
  for (const buff of unit.buffs) {
    if (buff.kind === 'buff_def') mult += buff.value;
    if (buff.kind === 'debuff_def') mult -= buff.value;
  }
  return Math.max(0, unit.def * Math.max(0.15, mult));
}

function selectTargets(
  actor: SimUnit,
  skill: SkillDef,
  allies: SimUnit[],
  enemies: SimUnit[],
): SimUnit[] {
  const friendlyUnits = (actor.side === 'ally' ? allies : enemies).filter((u) => u.alive);
  const hostileUnits = (actor.side === 'ally' ? enemies : allies).filter((u) => u.alive);

  switch (skill.target) {
    case 'self':
      return [actor];
    case 'ally_all':
      return friendlyUnits;
    case 'ally_lowest_hp': {
      if (friendlyUnits.length === 0) return [];
      const sorted = [...friendlyUnits].sort((a, b) => {
        const ratioDiff = a.hp / a.maxHp - b.hp / b.maxHp;
        if (Math.abs(ratioDiff) > 0.0001) return ratioDiff;
        return a.hp - b.hp;
      });
      return [sorted[0]];
    }
    case 'enemy_all':
      return hostileUnits;
    case 'enemy_lowest_hp': {
      if (hostileUnits.length === 0) return [];
      const sorted = [...hostileUnits].sort((a, b) => {
        const ratioDiff = a.hp / a.maxHp - b.hp / b.maxHp;
        if (Math.abs(ratioDiff) > 0.0001) return ratioDiff;
        return a.hp - b.hp;
      });
      return [sorted[0]];
    }
    case 'enemy_back': {
      if (hostileUnits.length === 0) return [];
      const back = hostileUnits
        .filter((u) => u.slotIndex >= 2)
        .sort((a, b) => a.slotIndex - b.slotIndex);
      if (back.length > 0) return [back[0]];
      const front = [...hostileUnits].sort((a, b) => a.slotIndex - b.slotIndex);
      return [front[0]];
    }
    case 'enemy_front':
    default: {
      if (hostileUnits.length === 0) return [];
      const front = hostileUnits
        .filter((u) => u.slotIndex <= 1)
        .sort((a, b) => a.slotIndex - b.slotIndex);
      if (front.length > 0) return [front[0]];
      const back = [...hostileUnits].sort((a, b) => a.slotIndex - b.slotIndex);
      return [back[0]];
    }
  }
}

function upsertBuff(
  target: SimUnit,
  kind: SkillEffectType,
  value: number,
  turns: number,
  dotDamage?: number,
  appliedThisTurn?: boolean,
): void {
  const existing = target.buffs.find((b) => b.kind === kind);
  if (existing) {
    existing.value = Math.max(existing.value, value);
    existing.turns = Math.max(existing.turns, turns);
    if (dotDamage !== undefined) {
      existing.dotDamage = Math.max(existing.dotDamage ?? 0, dotDamage);
    }
    if (appliedThisTurn) {
      existing.appliedThisTurn = true;
    }
    return;
  }
  target.buffs.push({ kind, value, turns, dotDamage, appliedThisTurn });
}

function tryTriggerXingtianSave(unit: SimUnit, prevHp: number): boolean {
  if (
    unit.hp > 0 ||
    prevHp <= 1 ||
    unit.xingtianSaveUsed ||
    BEAST_MAP[unit.templateId]?.passiveSkillId !== 'sk_xingtian_passive'
  ) {
    return false;
  }
  unit.xingtianSaveUsed = true;
  unit.hp = 1;
  unit.alive = true;
  return true;
}

function emitXingtianSaveShield(
  unit: SimUnit,
  round: number,
  events: BattleEvent[],
): void {
  const shieldGain = Math.max(1, Math.round(unit.maxHp * 0.15));
  unit.shield = Math.min(Math.round(unit.maxHp * 1.5), unit.shield + shieldGain);
  events.push({
    type: 'shield',
    round,
    sourceUid: unit.uid,
    targetUid: unit.uid,
    amount: shieldGain,
    targetShieldAfter: unit.shield,
  });
}

function isStunResistedByPassive(target: SimUnit, rng: () => number): boolean {
  return (
    BEAST_MAP[target.templateId]?.passiveSkillId === 'sk_hundun_passive' &&
    rng() < 0.25
  );
}

export function simulateBattle(
  allies: OwnedBeast[],
  stage: ChapterStage,
  codexCount: number,
  seed?: number,
  options?: SimulateBattleOptions,
): BattleSnapshot {
  const rng = createPrng(seed ?? Date.now());
  const deployedAllies = allies.slice(0, 5);
  const allyBonds = getActiveBonds(deployedAllies);
  const activeCombos = getActiveCombos(deployedAllies);

  const allyUnits: SimUnit[] = deployedAllies.map((beast, idx) =>
    createSimUnit(
      beast,
      'ally',
      options?.allySlotIndices?.[idx] ?? idx,
      codexCount,
      allyBonds,
      1,
      options,
    ),
  );

  const enemyOwned: OwnedBeast[] = stage.enemies.slice(0, 5).map((spec, idx) => ({
    uid: `e_${idx}_${spec.templateId}`,
    templateId: spec.templateId,
    level: spec.level,
    exp: 0,
    stars: spec.stars,
    evolution: spec.evolution,
    devourCount: 0,
    devourBonusPct: 0,
    obtainedAt: 0,
  }));
  const enemyBonds = getActiveBonds(enemyOwned);

  const enemyUnits: SimUnit[] = stage.enemies.slice(0, 5).map((spec, idx) =>
    createSimUnit(
      enemyOwned[idx],
      'enemy',
      spec.slotIndex,
      0,
      enemyBonds,
      spec.statScale ?? 1,
    ),
  );

  const applyTeamStartRagePassives = (units: SimUnit[]) => {
    const hasDonghuang = units.some(
      (u) =>
        BEAST_MAP[u.templateId]?.passiveSkillId ===
        'sk_donghuangtaiyi_passive',
    );
    if (!hasDonghuang) return;
    for (const u of units) {
      u.rage = Math.min(u.maxRage, u.rage + 5);
    }
  };
  applyTeamStartRagePassives(allyUnits);
  applyTeamStartRagePassives(enemyUnits);

  const initialAllies = allyUnits.map(clonePublicUnitState);
  const initialEnemies = enemyUnits.map(clonePublicUnitState);
  const events: BattleEvent[] = [];

  const equippedArtifact = options?.equippedArtifact ?? null;
  const artifactKind = equippedArtifact?.def.passiveKind;
  const artifactVal = equippedArtifact
    ? equippedArtifact.def.effectBaseValue +
      Math.max(0, equippedArtifact.level - 1) * equippedArtifact.def.effectPerLevel
    : 0;
  const realmRelics = options?.realmRelics ?? [];
  const relicRoundHealPct = realmRelics.reduce(
    (sum, r) => sum + (r.bonus.roundHealPct ?? 0),
    0,
  );
  const stanceHealAmpPct = options?.stance?.teamBonus.healAmpPct ?? 0;
  const healAmpMult =
    1 +
    (artifactKind === 'heal_amp' ? artifactVal / 100 : 0) +
    stanceHealAmpPct / 100;
  const getSideHealAmp = (side: 'ally' | 'enemy'): number => {
    const units = side === 'ally' ? allyUnits : enemyUnits;
    const hasAliveNuwa = units.some(
      (u) =>
        u.alive &&
        BEAST_MAP[u.templateId]?.passiveSkillId === 'sk_nuwa_passive',
    );
    return (side === 'ally' ? healAmpMult : 1) + (hasAliveNuwa ? 0.08 : 0);
  };

  let totalDamageDealt = 0;
  let totalRounds = 0;
  let comboGauge = activeCombos.length > 0 ? 40 : 0;
  let lastComboRound = 0;

  const hasAlive = (units: SimUnit[]) => units.some((u) => u.alive);

  const tryTriggerComboUlt = (round: number) => {
    if (
      activeCombos.length === 0 ||
      comboGauge < 100 ||
      (lastComboRound > 0 && round - lastComboRound < 2) ||
      !hasAlive(allyUnits) ||
      !hasAlive(enemyUnits)
    ) {
      return;
    }

    const aliveAllies = allyUnits.filter((u) => u.alive);
    const aliveByTemplate = new Map<string, SimUnit>();
    for (const u of aliveAllies) {
      if (!aliveByTemplate.has(u.templateId)) {
        aliveByTemplate.set(u.templateId, u);
      }
    }

    const readyCombos = activeCombos
      .filter((c) => c.requiredBeastIds.every((id) => aliveByTemplate.has(id)))
      .sort((a, b) => b.multiplier - a.multiplier);
    if (readyCombos.length === 0) return;

    const combo = readyCombos[0];
    comboGauge = 0;
    lastComboRound = round;

    const casters = combo.requiredBeastIds
      .map((id) => aliveByTemplate.get(id))
      .filter((u): u is SimUnit => Boolean(u));
    const aliveEnemies = enemyUnits.filter((u) => u.alive);
    if (casters.length === 0 || aliveEnemies.length === 0) return;

    events.push({
      type: 'combo_ult',
      round,
      side: 'ally',
      comboId: combo.id,
      comboName: combo.name,
      casterUids: casters.map((c) => c.uid),
      casterNames: casters.map((c) => c.name),
      vfxStyle: combo.vfxStyle,
      targetUids: aliveEnemies.map((t) => t.uid),
    });

    const avgAtk =
      casters.reduce((sum, c) => sum + getEffectiveAtk(c), 0) / casters.length;
    const avgCrit =
      casters.reduce((sum, c) => sum + c.crit, 0) / casters.length;
    const avgCritDmg =
      casters.reduce((sum, c) => sum + c.critDmg, 0) / casters.length;
    const leadCaster = casters[0];
    let comboDamageTotal = 0;

    for (const target of aliveEnemies) {
      if (!target.alive) continue;
      const targetDef = getEffectiveDef(target);
      const defMitigation = 300 / (300 + targetDef);
      const isCrit = rng() < avgCrit;
      const critMult = isCrit ? avgCritDmg : 1.0;
      const variance = 0.96 + rng() * 0.08;

      let executeMult = 1;
      if (
        artifactKind === 'execute_dmg' &&
        target.hp / target.maxHp < 0.45
      ) {
        executeMult = 1 + artifactVal / 100;
      }

      const zhulongTargetMult =
        round % 2 === 0 &&
        BEAST_MAP[target.templateId]?.passiveSkillId === 'sk_zhulong_passive'
          ? 0.94
          : 1;

      const dmg = Math.max(
        1,
        Math.round(
          avgAtk *
            combo.multiplier *
            defMitigation *
            critMult *
            executeMult *
            zhulongTargetMult *
            variance,
        ),
      );

      const shieldAbsorbed = Math.min(target.shield, dmg);
      target.shield -= shieldAbsorbed;
      const prevHp = target.hp;
      target.hp = Math.max(0, target.hp - (dmg - shieldAbsorbed));
      const xingtianSaved = tryTriggerXingtianSave(target, prevHp);
      totalDamageDealt += dmg;
      comboDamageTotal += dmg;

      if (target.hp > 0) {
        target.rage = Math.min(target.maxRage, target.rage + 20);
      }

      events.push({
        type: 'damage',
        round,
        sourceUid: leadCaster.uid,
        targetUid: target.uid,
        amount: dmg,
        isCrit,
        isAdvantage: false,
        shieldAbsorbed: shieldAbsorbed > 0 ? shieldAbsorbed : undefined,
        targetHpAfter: target.hp,
        targetShieldAfter: target.shield,
        targetMaxHp: target.maxHp,
      });

      if (xingtianSaved) {
        emitXingtianSaveShield(target, round, events);
      } else if (target.hp <= 0) {
        target.alive = false;
        events.push({
          type: 'unit_ko',
          round,
          unitUid: target.uid,
          killerUid: leadCaster.uid,
        });
      }
    }

    if (artifactKind === 'lifesteal_aura' && comboDamageTotal > 0) {
      const auraPct = artifactVal / 100;
      const perCasterShare = comboDamageTotal / casters.length;
      const allyHealAmp = getSideHealAmp('ally');
      for (const caster of casters) {
        if (!caster.alive || caster.hp >= caster.maxHp) continue;
        const healAmt = Math.max(
          1,
          Math.round(perCasterShare * auraPct * allyHealAmp),
        );
        caster.hp = Math.min(caster.maxHp, caster.hp + healAmt);
        events.push({
          type: 'heal',
          round,
          sourceUid: caster.uid,
          targetUid: caster.uid,
          amount: healAmt,
          targetHpAfter: caster.hp,
          targetMaxHp: caster.maxHp,
        });
      }
    }

    if (combo.bonusShieldPct && combo.bonusShieldPct > 0) {
      for (const ally of allyUnits) {
        if (!ally.alive) continue;
        const shieldAmt = Math.max(
          1,
          Math.round(ally.maxHp * (combo.bonusShieldPct / 100)),
        );
        ally.shield = Math.min(
          Math.round(ally.maxHp * 1.5),
          ally.shield + shieldAmt,
        );
        events.push({
          type: 'shield',
          round,
          sourceUid: leadCaster.uid,
          targetUid: ally.uid,
          amount: shieldAmt,
          targetShieldAfter: ally.shield,
        });
      }
    }

    if (combo.bonusHealPct && combo.bonusHealPct > 0) {
      const allyHealAmp = getSideHealAmp('ally');
      for (const ally of allyUnits) {
        if (!ally.alive) continue;
        const healAmt = Math.max(
          1,
          Math.round(ally.maxHp * (combo.bonusHealPct / 100) * allyHealAmp),
        );
        ally.hp = Math.min(ally.maxHp, ally.hp + healAmt);
        events.push({
          type: 'heal',
          round,
          sourceUid: leadCaster.uid,
          targetUid: ally.uid,
          amount: healAmt,
          targetHpAfter: ally.hp,
          targetMaxHp: ally.maxHp,
        });
      }
    }

    if (combo.bonusEffect) {
      const effectKind = combo.bonusEffect;
      const turns = effectKind === 'stun' ? 1 : 2;
      const value =
        effectKind === 'stun' ? 1 : effectKind === 'debuff_def' ? 0.22 : 0.18;
      if (effectKind === 'buff_atk' || effectKind === 'buff_def') {
        for (const ally of allyUnits) {
          if (!ally.alive) continue;
          upsertBuff(ally, effectKind, value, turns);
          events.push({
            type: 'status',
            round,
            sourceUid: leadCaster.uid,
            targetUid: ally.uid,
            kind: effectKind,
            value,
            turns,
          });
        }
      } else {
        const burnMult = artifactKind === 'burn_amp' ? 1 + artifactVal / 100 : 1;
        for (const target of aliveEnemies) {
          if (!target.alive) continue;
          if (effectKind === 'stun' && (rng() > 0.45 || isStunResistedByPassive(target, rng))) {
            continue;
          }
          const dotDmg =
            effectKind === 'burn' || effectKind === 'poison'
              ? Math.max(1, Math.round(avgAtk * value * 2.2 * burnMult))
              : undefined;
          upsertBuff(target, effectKind, value, turns, dotDmg);
          events.push({
            type: 'status',
            round,
            sourceUid: leadCaster.uid,
            targetUid: target.uid,
            kind: effectKind,
            value,
            turns,
          });
        }
      }
    }
  };

  for (let round = 1; round <= MAX_ROUNDS; round++) {
    if (!hasAlive(allyUnits) || !hasAlive(enemyUnits)) break;
    totalRounds = round;
    events.push({ type: 'round_start', round });

    // Start-of-battle artifact shield (Round 1)
    if (round === 1 && artifactKind === 'team_shield_start' && allyUnits.length > 0) {
      const sourceUid = allyUnits[0].uid;
      for (const ally of allyUnits) {
        if (!ally.alive) continue;
        const shieldAmt = Math.max(1, Math.round(ally.maxHp * (artifactVal / 100)));
        ally.shield = Math.min(Math.round(ally.maxHp * 1.5), ally.shield + shieldAmt);
        events.push({
          type: 'shield',
          round: 1,
          sourceUid,
          targetUid: ally.uid,
          amount: shieldAmt,
          targetShieldAfter: ally.shield,
          fromTeamAura: true,
        });
      }
    }

    // Start-of-battle 4pc xuanming rune shield (Round 1)
    if (round === 1) {
      for (const ally of allyUnits) {
        if (!ally.alive || !ally.hasRound1RuneShield) continue;
        const shieldAmt = Math.max(1, Math.round(ally.maxHp * 0.14));
        ally.shield = Math.min(Math.round(ally.maxHp * 1.5), ally.shield + shieldAmt);
        events.push({
          type: 'shield',
          round: 1,
          sourceUid: ally.uid,
          targetUid: ally.uid,
          amount: shieldAmt,
          targetShieldAfter: ally.shield,
        });
      }
    }

    // Start-of-round relic / Nuwashi regen
    const nuwashiRegenPct =
      artifactKind === 'heal_amp' && equippedArtifact
        ? Math.min(8, 3 + Math.max(0, equippedArtifact.level - 1) * 0.3)
        : 0;
    const roundRegenPct = relicRoundHealPct + nuwashiRegenPct;
    if (roundRegenPct > 0 && allyUnits.length > 0) {
      const sourceUid = allyUnits[0].uid;
      const allyHealAmp = getSideHealAmp('ally');
      for (const ally of allyUnits) {
        if (!ally.alive || ally.hp >= ally.maxHp) continue;
        const rawHeal = ally.maxHp * (roundRegenPct / 100) * allyHealAmp;
        const healAmt = Math.max(1, Math.round(rawHeal));
        ally.hp = Math.min(ally.maxHp, ally.hp + healAmt);
        events.push({
          type: 'heal',
          round,
          sourceUid,
          targetUid: ally.uid,
          amount: healAmt,
          targetHpAfter: ally.hp,
          targetMaxHp: ally.maxHp,
          fromTeamAura: true,
        });
      }
    }

    const turnOrder = [...allyUnits, ...enemyUnits]
      .filter((u) => u.alive)
      .sort((a, b) => {
        if (b.spd !== a.spd) return b.spd - a.spd;
        if (a.side !== b.side) return a.side === 'ally' ? -1 : 1;
        return a.slotIndex - b.slotIndex;
      });

    for (const actor of turnOrder) {
      if (!actor.alive) continue;
      if (!hasAlive(allyUnits) || !hasAlive(enemyUnits)) break;

      // Process DoTs at start of unit's turn
      const dots = actor.buffs.filter(
        (b) => (b.kind === 'burn' || b.kind === 'poison') && b.turns > 0,
      );
      for (const dot of dots) {
        if (!actor.alive) break;
        const rawDot =
          dot.dotDamage ?? Math.round(actor.maxHp * Math.min(0.1, dot.value * 0.35));
        const dotAmount = Math.max(
          1,
          Math.min(Math.round(actor.maxHp * 0.2), rawDot),
        );
        const prevActorHp = actor.hp;
        actor.hp = Math.max(0, actor.hp - dotAmount);
        const actorXingtianSaved = tryTriggerXingtianSave(actor, prevActorHp);
        if (actor.side === 'enemy') {
          totalDamageDealt += dotAmount;
        }
        events.push({
          type: 'dot_tick',
          round,
          targetUid: actor.uid,
          kind: dot.kind as 'burn' | 'poison',
          amount: dotAmount,
          targetHpAfter: actor.hp,
          targetMaxHp: actor.maxHp,
        });
        if (actorXingtianSaved) {
          emitXingtianSaveShield(actor, round, events);
        } else if (actor.hp <= 0) {
          actor.alive = false;
          events.push({
            type: 'unit_ko',
            round,
            unitUid: actor.uid,
          });
        }
      }

      if (!actor.alive) continue;
      if (!hasAlive(allyUnits) || !hasAlive(enemyUnits)) break;

      const isStunned = actor.buffs.some(
        (b) => b.kind === 'stun' && b.turns > 0,
      );
      if (!isStunned) {
        const template = BEAST_MAP[actor.templateId];
        const useUlt = actor.rage >= actor.maxRage;
        const skillId = useUlt
          ? template?.ultimateSkillId
          : template?.basicSkillId;
        const skill = skillId ? SKILL_MAP[skillId] : undefined;

        if (skill) {
          if (useUlt) {
            actor.rage = 0;
          } else {
            actor.rage = Math.min(actor.maxRage, actor.rage + 35);
          }

          const targets = selectTargets(actor, skill, allyUnits, enemyUnits);
          if (actor.side === 'ally' && activeCombos.length > 0) {
            comboGauge = Math.min(100, comboGauge + 20);
          }
          events.push({
            type: 'action',
            round,
            actorUid: actor.uid,
            skillId: skill.id,
            skillName: skill.name,
            isUltimate: useUlt,
            vfxStyle: skill.vfxStyle,
            targetUids: targets.map((t) => t.uid),
          });

          const actorAtk = getEffectiveAtk(actor);
          const lifestealEff = skill.effects.find((e) => e.kind === 'lifesteal');
          const baseLifestealPct = lifestealEff ? lifestealEff.value : 0;
          const auraLifestealPct =
            actor.side === 'ally' && artifactKind === 'lifesteal_aura'
              ? artifactVal / 100
              : 0;
          const lifestealPct =
            baseLifestealPct + (actor.passiveLifesteal ?? 0) + auraLifestealPct;

          for (const eff of skill.effects) {
            if (eff.kind === 'lifesteal') continue;

            if (eff.kind === 'damage' || eff.kind === 'aoe_damage') {
              for (const target of targets) {
                if (!target.alive) continue;
                if (rng() > eff.chance) continue;

                const targetDef = getEffectiveDef(target);
                const defMitigation = 300 / (300 + targetDef);
                const isAdvantage =
                  FACTION_ADVANTAGE[actor.faction] === target.faction;
                const advMult = isAdvantage ? 1.2 : 1.0;
                const isCrit = rng() < actor.crit;
                const critMult = isCrit ? actor.critDmg : 1.0;
                const variance = 0.95 + rng() * 0.1;

                let executeMult = 1;
                if (
                  actor.side === 'ally' &&
                  artifactKind === 'execute_dmg' &&
                  target.hp / target.maxHp < 0.45
                ) {
                  executeMult = 1 + artifactVal / 100;
                }

                const backRowMult =
                  template?.passiveSkillId === 'sk_qiongqi_passive' &&
                  target.slotIndex >= 2
                    ? 1.1
                    : 1;
                const kunpengUltMult =
                  useUlt && template?.passiveSkillId === 'sk_kunpeng_passive'
                    ? 1.08
                    : 1;
                const yinglongShieldMult =
                  template?.passiveSkillId === 'sk_yinglong_passive' &&
                  target.shield > 0
                    ? 1.1
                    : 1;
                const targetHasDebuff = target.buffs.some(
                  (b) =>
                    b.turns > 0 &&
                    (b.kind === 'debuff_def' ||
                      b.kind === 'burn' ||
                      b.kind === 'poison' ||
                      b.kind === 'stun'),
                );
                const baizeDebuffMult =
                  template?.passiveSkillId === 'sk_baize_passive' &&
                  targetHasDebuff
                    ? 1.1
                    : 1;
                const zhulongAttackerMult =
                  round % 2 === 1 &&
                  template?.passiveSkillId === 'sk_zhulong_passive'
                    ? 1.06
                    : 1;
                const zhulongTargetMult =
                  round % 2 === 0 &&
                  BEAST_MAP[target.templateId]?.passiveSkillId ===
                    'sk_zhulong_passive'
                    ? 0.94
                    : 1;

                const dmg = Math.max(
                  1,
                  Math.round(
                    actorAtk *
                      eff.value *
                      defMitigation *
                      advMult *
                      critMult *
                      executeMult *
                      backRowMult *
                      kunpengUltMult *
                      yinglongShieldMult *
                      baizeDebuffMult *
                      zhulongAttackerMult *
                      zhulongTargetMult *
                      variance,
                  ),
                );

                const shieldAbsorbed = Math.min(target.shield, dmg);
                target.shield -= shieldAbsorbed;
                const hpDmg = dmg - shieldAbsorbed;
                const prevTargetHp = target.hp;
                target.hp = Math.max(0, target.hp - hpDmg);
                const targetXingtianSaved = tryTriggerXingtianSave(
                  target,
                  prevTargetHp,
                );

                if (actor.side === 'ally') {
                  totalDamageDealt += dmg;
                } else if (target.side === 'ally' && activeCombos.length > 0) {
                  comboGauge = Math.min(100, comboGauge + 10);
                }

                if (target.hp > 0) {
                  target.rage = Math.min(target.maxRage, target.rage + 20);
                }

                events.push({
                  type: 'damage',
                  round,
                  sourceUid: actor.uid,
                  targetUid: target.uid,
                  amount: dmg,
                  isCrit,
                  isAdvantage,
                  shieldAbsorbed: shieldAbsorbed > 0 ? shieldAbsorbed : undefined,
                  targetHpAfter: target.hp,
                  targetShieldAfter: target.shield,
                  targetMaxHp: target.maxHp,
                });

                if (targetXingtianSaved) {
                  emitXingtianSaveShield(target, round, events);
                }

                if (lifestealPct > 0 && actor.alive && actor.hp < actor.maxHp) {
                  const healScale = getSideHealAmp(actor.side);
                  const healAmt = Math.max(
                    1,
                    Math.round(dmg * lifestealPct * healScale),
                  );
                  actor.hp = Math.min(actor.maxHp, actor.hp + healAmt);
                  events.push({
                    type: 'heal',
                    round,
                    sourceUid: actor.uid,
                    targetUid: actor.uid,
                    amount: healAmt,
                    targetHpAfter: actor.hp,
                    targetMaxHp: actor.maxHp,
                  });
                }

                if (!targetXingtianSaved && target.hp <= 0) {
                  target.alive = false;
                  events.push({
                    type: 'unit_ko',
                    round,
                    unitUid: target.uid,
                    killerUid: actor.uid,
                  });
                } else if (
                  target.hp > 0 &&
                  target.side === 'ally' &&
                  artifactKind === 'reflect_shield' &&
                  dmg > 0
                ) {
                  const reflectShieldGain = Math.max(
                    1,
                    Math.round(target.maxHp * 0.04),
                  );
                  target.shield = Math.min(
                    Math.round(target.maxHp * 1.5),
                    target.shield + reflectShieldGain,
                  );
                  events.push({
                    type: 'shield',
                    round,
                    sourceUid: target.uid,
                    targetUid: target.uid,
                    amount: reflectShieldGain,
                    targetShieldAfter: target.shield,
                  });

                  if (actor.alive) {
                    const reflectDmg = Math.max(
                      1,
                      Math.round(dmg * (artifactVal / 100)),
                    );
                    const actorShieldAbs = Math.min(actor.shield, reflectDmg);
                    actor.shield -= actorShieldAbs;
                    const prevActorHp = actor.hp;
                    actor.hp = Math.max(0, actor.hp - (reflectDmg - actorShieldAbs));
                    const actorXingtianSaved = tryTriggerXingtianSave(
                      actor,
                      prevActorHp,
                    );
                    totalDamageDealt += reflectDmg;
                    events.push({
                      type: 'damage',
                      round,
                      sourceUid: target.uid,
                      targetUid: actor.uid,
                      amount: reflectDmg,
                      isCrit: false,
                      isAdvantage: false,
                      shieldAbsorbed:
                        actorShieldAbs > 0 ? actorShieldAbs : undefined,
                      targetHpAfter: actor.hp,
                      targetShieldAfter: actor.shield,
                      targetMaxHp: actor.maxHp,
                    });
                    if (actorXingtianSaved) {
                      emitXingtianSaveShield(actor, round, events);
                    } else if (actor.hp <= 0) {
                      actor.alive = false;
                      events.push({
                        type: 'unit_ko',
                        round,
                        unitUid: actor.uid,
                        killerUid: target.uid,
                      });
                    }
                  }
                }
              }
            } else if (eff.kind === 'heal' || eff.kind === 'aoe_heal') {
              const healTargets =
                skill.target.startsWith('ally_') || skill.target === 'self'
                  ? targets
                  : [actor];
              const healScale = getSideHealAmp(actor.side);
              for (const t of healTargets) {
                if (!t.alive) continue;
                if (rng() > eff.chance) continue;
                const healAmt = Math.max(
                  1,
                  Math.round(actorAtk * eff.value * healScale),
                );
                t.hp = Math.min(t.maxHp, t.hp + healAmt);
                events.push({
                  type: 'heal',
                  round,
                  sourceUid: actor.uid,
                  targetUid: t.uid,
                  amount: healAmt,
                  targetHpAfter: t.hp,
                  targetMaxHp: t.maxHp,
                });
              }
            } else if (eff.kind === 'shield') {
              const shieldTargets =
                skill.target.startsWith('ally_') || skill.target === 'self'
                  ? targets
                  : [actor];
              for (const t of shieldTargets) {
                if (!t.alive) continue;
                if (rng() > eff.chance) continue;
                const shieldAmt = Math.max(1, Math.round(t.maxHp * eff.value));
                t.shield = Math.min(Math.round(t.maxHp * 1.5), t.shield + shieldAmt);
                events.push({
                  type: 'shield',
                  round,
                  sourceUid: actor.uid,
                  targetUid: t.uid,
                  amount: shieldAmt,
                  targetShieldAfter: t.shield,
                });
              }
            } else if (eff.kind === 'buff_atk' || eff.kind === 'buff_def') {
              const friendlyPool = (
                actor.side === 'ally' ? allyUnits : enemyUnits
              ).filter((u) => u.alive);
              const buffTargets =
                skill.target.startsWith('ally_') || skill.target === 'self'
                  ? targets
                  : skill.description.includes('全军') ||
                      skill.description.includes('己方')
                    ? friendlyPool
                    : [actor];
              const turns = eff.duration ?? 2;
              for (const t of buffTargets) {
                if (!t.alive) continue;
                if (rng() > eff.chance) continue;
                upsertBuff(t, eff.kind, eff.value, turns, undefined, t.uid === actor.uid);
                events.push({
                  type: 'status',
                  round,
                  sourceUid: actor.uid,
                  targetUid: t.uid,
                  kind: eff.kind,
                  value: eff.value,
                  turns,
                });
              }
            } else if (
              eff.kind === 'debuff_def' ||
              eff.kind === 'burn' ||
              eff.kind === 'poison' ||
              eff.kind === 'stun'
            ) {
              if (!skill.target.startsWith('enemy_')) continue;
              const defaultTurns = eff.kind === 'stun' ? 1 : 2;
              const turns = eff.duration ?? defaultTurns;
              const burnMult =
                actor.side === 'ally' && artifactKind === 'burn_amp'
                  ? 1 + artifactVal / 100
                  : 1;
              const passiveDotMult =
                (eff.kind === 'poison' &&
                  template?.passiveSkillId === 'sk_xiangliu_passive') ||
                (eff.kind === 'burn' &&
                  template?.passiveSkillId === 'sk_zhuque_passive')
                  ? 1.2
                  : 1;
              for (const t of targets) {
                if (!t.alive) continue;
                if (rng() > eff.chance) continue;
                if (eff.kind === 'stun' && isStunResistedByPassive(t, rng)) {
                  continue;
                }
                const dotDmg =
                  eff.kind === 'burn' || eff.kind === 'poison'
                    ? Math.max(
                        1,
                        Math.round(
                          actorAtk * eff.value * 2.2 * burnMult * passiveDotMult,
                        ),
                      )
                    : undefined;
                upsertBuff(t, eff.kind, eff.value, turns, dotDmg);
                events.push({
                  type: 'status',
                  round,
                  sourceUid: actor.uid,
                  targetUid: t.uid,
                  kind: eff.kind,
                  value: eff.value,
                  turns,
                });
              }
            }
          }
        }

        if (
          template?.passiveSkillId === 'sk_qinglong_passive' &&
          actor.alive &&
          actor.hp < actor.maxHp
        ) {
          const healScale = getSideHealAmp(actor.side);
          const healAmt = Math.max(
            1,
            Math.round(actor.maxHp * 0.03 * healScale),
          );
          actor.hp = Math.min(actor.maxHp, actor.hp + healAmt);
          events.push({
            type: 'heal',
            round,
            sourceUid: actor.uid,
            targetUid: actor.uid,
            amount: healAmt,
            targetHpAfter: actor.hp,
            targetMaxHp: actor.maxHp,
          });
        }
      }

      // Tick down actor's buffs at end of turn
      actor.buffs = actor.buffs
        .map((b) =>
          b.appliedThisTurn
            ? { ...b, appliedThisTurn: undefined }
            : { ...b, turns: b.turns - 1 },
        )
        .filter((b) => b.turns > 0);

      tryTriggerComboUlt(round);
    }

    if (!hasAlive(allyUnits) || !hasAlive(enemyUnits)) break;

    // End-of-round 4pc niepan rune regen
    const allyEndHealAmp = getSideHealAmp('ally');
    for (const ally of allyUnits) {
      if (!ally.alive || !ally.hasRoundEndRuneRegen || ally.hp >= ally.maxHp) continue;
      const healAmt = Math.max(1, Math.round(ally.maxHp * 0.06 * allyEndHealAmp));
      ally.hp = Math.min(ally.maxHp, ally.hp + healAmt);
      events.push({
        type: 'heal',
        round,
        sourceUid: ally.uid,
        targetUid: ally.uid,
        amount: healAmt,
        targetHpAfter: ally.hp,
        targetMaxHp: ally.maxHp,
      });
    }
  }

  const alliesAlive = hasAlive(allyUnits);
  const enemiesAlive = hasAlive(enemyUnits);
  const winner: 'ally' | 'enemy' =
    alliesAlive && !enemiesAlive ? 'ally' : 'enemy';

  events.push({
    type: 'battle_end',
    round: Math.max(1, totalRounds),
    winner,
    totalDamageDealt,
  });

  return {
    initialAllies,
    initialEnemies,
    events,
    winner,
    totalRounds: Math.max(1, totalRounds),
    totalDamageDealt,
    backdrop: stage.backdrop,
    activeCombos: activeCombos.map((c) => c.id),
  };
}
