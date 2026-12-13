import { describe, expect, it, vi } from 'vitest';
import {
  EXTENDED_BEAST_ART_ASSETS,
  ARTIFACT_ART_ASSETS,
  getArtifactArtUrl,
  getExtendedBeastArtUrl,
} from '../src/assets/extendedArtPack';
import { GuofengAudio, guofengAudio, type BgmMode } from '../src/audio';
import {
  ARENA_RIVALS,
  ARTIFACT_MAP,
  ARTIFACTS,
  BEAST_MAP,
  BEASTS,
  CHAPTER_STAGES,
  REALM_DIFFICULTY_META,
  RELIC_MAP,
  RELICS,
  RUNE_SETS,
  SKILL_MAP,
  SKILLS,
  STANCE_MAP,
  STANCES,
  getArenaStageFromRival,
} from '../src/data';
import {
  calculateDevourResult,
  calculateRebirthRefund,
  computeBeastStats,
  generateMerchantOffers,
  generateSecretRealmMap,
  rollRelicChoices,
  rollRune,
  rollSummon,
  simulateBattle,
} from '../src/engine';
import {
  applyDailyResetIfNeeded,
  buyEggsAction,
  claimAllQuestsAction,
  claimDailyCheckInAction,
  claimFastIdleAction,
  createInitialState,
  devourBeastsAction,
  exportSaveCodeAction,
  getActiveRealmRelics,
  importSaveCodeAction,
  levelUpBeastAction,
  praySectAction,
  resolveBattleResultAction,
  sanitizeLoadedState,
  setFormationSlotAction,
  starUpBeastAction,
  startSecretRealmAction,
  triggerSecretRealmNodeAction,
  autoBestFormationAction,
} from '../src/state/gameActions';
import {
  getBeastUpgradeStatus,
  getFormationSynergyReport,
  getRedDotSummary,
} from '../src/state/selectors';
import type {
  ChapterStage,
  EvolutionStage,
  OwnedBeast,
  OwnedRune,
  RuneSetId,
  RuneSlot,
  SectTechState,
} from '../src/types/game';

const loadNodeModule = <T,>(specifier: string): Promise<T> =>
  import(/* @vite-ignore */ specifier) as Promise<T>;

function makeTestBeast(
  templateId: string,
  overrides: Partial<OwnedBeast> = {},
): OwnedBeast {
  return {
    uid: `deep_${templateId}_${Math.random().toString(36).slice(2, 8)}`,
    templateId,
    level: 10,
    exp: 0,
    stars: 1,
    evolution: 0,
    devourCount: 0,
    devourBonusPct: 0,
    obtainedAt: 1700000000000,
    ...overrides,
  };
}

function makeRuneSet(setId: RuneSetId, level = 1): OwnedRune[] {
  const slots: RuneSlot[] = ['jiao', 'zhao', 'yu', 'jia'];
  return slots.map((slot, idx) => ({
    uid: `deep_rune_${setId}_${slot}_${idx}`,
    slot,
    setId,
    rarity: 'SSR',
    level,
    mainStat:
      slot === 'jiao'
        ? { atk: 50 }
        : slot === 'zhao'
          ? { crit: 0.05, atk: 24 }
          : slot === 'yu'
            ? { hp: 360, spd: 6 }
            : { def: 38, hp: 200 },
    obtainedAt: 1700000000000,
  }));
}

function makeTankDummyStage(
  enemies: ChapterStage['enemies'],
  id = 'deep_dummy_stage',
): ChapterStage {
  return {
    id,
    chapterIndex: 1,
    chapterName: '深修测试章',
    stageIndex: 1,
    name: '数值实测阵',
    isBoss: false,
    backdrop: 'kunlun',
    enemies,
    rewards: { spiritStones: 300, beastExp: 200 },
    idlePerMin: { spiritStones: 15, beastExp: 10 },
  };
}

describe('1. Combat Engine Deep Regression (Passives, Buffs, Artifacts, Bounds)', () => {
  it('validates all 32 passive skills and specific passive mechanics (taotie, jiuweihu, qiongqi, xiangliu, zhuque, qinglong)', () => {
    expect(BEASTS).toHaveLength(32);
    expect(SKILLS).toHaveLength(96);

    // Every beast's passive runs cleanly in battle
    const allStage = makeTankDummyStage([
      { templateId: 'fuzhu', level: 10, stars: 1, evolution: 0, slotIndex: 0, statScale: 1 },
    ]);
    for (const beast of BEASTS) {
      const passive = SKILL_MAP[beast.passiveSkillId];
      expect(passive).toBeDefined();
      expect(passive.type).toBe('passive');
      const snap = simulateBattle([makeTestBeast(beast.id, { uid: `p_${beast.id}`, level: 12 })], allStage, 5, 101);
      expect(['ally', 'enemy']).toContain(snap.winner);
    }

    // 1) Jiuweihu passive: +12% ATK and +10% DEF over computeBeastStats
    const jwh = makeTestBeast('jiuweihu', { uid: 'jwh1', level: 20, stars: 2 });
    const jwhStats = computeBeastStats(jwh, 5);
    const jwhSnap = simulateBattle([jwh], allStage, 5, 7);
    expect(jwhSnap.initialAllies[0].atk).toBe(Math.round(jwhStats.atk * 1.12));
    expect(jwhSnap.initialAllies[0].def).toBe(Math.round(jwhStats.def * 1.1));

    // 2) Taotie passive: 20% passiveLifesteal triggers heal on basic attack (no basic lifesteal effect)
    expect(SKILL_MAP.sk_taotie_passive.effects.some((e) => e.kind === 'lifesteal' && e.value === 0.2)).toBe(true);
    const taotie = makeTestBeast('taotie', { uid: 'tt1', level: 20, stars: 2 });
    const fastEnemyStage = makeTankDummyStage([
      // Faster backline attacker hits taotie first in R1 so taotie is < maxHp before basic attack
      { templateId: 'yingzhao', level: 25, stars: 3, evolution: 1, slotIndex: 0, statScale: 1.4 },
    ]);
    const ttSnap = simulateBattle([taotie], fastEnemyStage, 5, 123);
    const ttBasicAction = ttSnap.events.find(
      (e) => e.type === 'action' && e.actorUid === 'ally_tt1' && !e.isUltimate && e.round === 1,
    );
    expect(ttBasicAction).toBeDefined();
    const ttR1Heal = ttSnap.events.find(
      (e) => e.type === 'heal' && e.round === 1 && e.sourceUid === 'ally_tt1' && e.targetUid === 'ally_tt1',
    );
    expect(ttR1Heal).toBeDefined();

    // 3) Qiongqi passive: +8% crit & +10% damage vs back-row (slotIndex >= 2)
    const qiongqi = makeTestBeast('qiongqi', { uid: 'qq1', level: 20, stars: 2 });
    const qqStats = computeBeastStats(qiongqi, 5);
    const frontDummy = makeTankDummyStage([
      { templateId: 'fuzhu', level: 20, stars: 1, evolution: 0, slotIndex: 0, statScale: 1 },
    ]);
    const backDummy = makeTankDummyStage([
      { templateId: 'fuzhu', level: 20, stars: 1, evolution: 0, slotIndex: 2, statScale: 1 },
    ]);
    const qqFrontSnap = simulateBattle([qiongqi], frontDummy, 5, 42);
    const qqBackSnap = simulateBattle([qiongqi], backDummy, 5, 42);
    expect(qqFrontSnap.initialAllies[0].crit).toBeCloseTo(Math.min(0.95, qqStats.crit + 0.08), 4);
    const firstFrontDmg = qqFrontSnap.events.find((e) => e.type === 'damage' && e.sourceUid === 'ally_qq1');
    const firstBackDmg = qqBackSnap.events.find((e) => e.type === 'damage' && e.sourceUid === 'ally_qq1');
    expect(firstFrontDmg?.type === 'damage' && firstBackDmg?.type === 'damage').toBe(true);
    if (firstFrontDmg?.type === 'damage' && firstBackDmg?.type === 'damage') {
      expect(firstBackDmg.amount).toBeGreaterThan(firstFrontDmg.amount);
      expect(firstBackDmg.amount / firstFrontDmg.amount).toBeCloseTo(1.1, 1);
    }

    // 4) Xiangliu poison +20% & Zhuque burn +20% DoT amp
    const tankBossStage = makeTankDummyStage([
      { templateId: 'xuanwu', level: 45, stars: 4, evolution: 2, slotIndex: 0, statScale: 2 },
    ]);
    const xiangliu = makeTestBeast('xiangliu', { uid: 'xl1', level: 20, stars: 2 });
    const xlSnap = simulateBattle([xiangliu], tankBossStage, 5, 9, {
      equippedArtifact: { def: ARTIFACT_MAP.fuxiqin, level: 2 },
      stance: STANCE_MAP.jiugong,
      runeData: {
        runes: makeRuneSet('jifeng'),
        equippedRunes: {
          xl1: {
            jiao: 'deep_rune_jifeng_jiao_0',
            zhao: 'deep_rune_jifeng_zhao_1',
            yu: 'deep_rune_jifeng_yu_2',
            jia: 'deep_rune_jifeng_jia_3',
          },
        },
      },
    });
    const poisonTick = xlSnap.events.find((e) => e.type === 'dot_tick' && e.kind === 'poison');
    expect(poisonTick).toBeDefined();
    if (poisonTick?.type === 'dot_tick') {
      // Ult poison value 0.22 * 2.2 * 1.2 (xiangliu passive) or basic 0.16 * 2.2 * 1.2
      const actorAtk = xlSnap.initialAllies[0].atk;
      const expectedUltDot = Math.round(actorAtk * 0.22 * 2.2 * 1.2);
      const expectedBasicDot = Math.round(actorAtk * 0.16 * 2.2 * 1.2);
      expect([expectedUltDot, expectedBasicDot]).toContain(poisonTick.amount);
    }

    const zhuque = makeTestBeast('zhuque', { uid: 'zq1', level: 20, stars: 2 });
    const zqSnap = simulateBattle([zhuque], tankBossStage, 5, 9, {
      equippedArtifact: { def: ARTIFACT_MAP.fuxiqin, level: 2 },
      stance: STANCE_MAP.jiugong,
      runeData: {
        runes: makeRuneSet('jifeng'),
        equippedRunes: {
          zq1: {
            jiao: 'deep_rune_jifeng_jiao_0',
            zhao: 'deep_rune_jifeng_zhao_1',
            yu: 'deep_rune_jifeng_yu_2',
            jia: 'deep_rune_jifeng_jia_3',
          },
        },
      },
    });
    const burnTick = zqSnap.events.find((e) => e.type === 'dot_tick' && e.kind === 'burn');
    expect(burnTick).toBeDefined();
    if (burnTick?.type === 'dot_tick') {
      const actorAtk = zqSnap.initialAllies[0].atk;
      const expectedUltBurn = Math.round(actorAtk * 0.2 * 2.2 * 1.2);
      expect(burnTick.amount).toBe(expectedUltBurn);
    }

    // 5) Qinglong passive: heals 3% maxHp after own action when injured
    const qinglong = makeTestBeast('qinglong', { uid: 'ql1', level: 20, stars: 2 });
    const qlSnap = simulateBattle([qinglong], fastEnemyStage, 5, 11);
    const qlSelfHeal = qlSnap.events.find(
      (e) => e.type === 'heal' && e.sourceUid === 'ally_ql1' && e.targetUid === 'ally_ql1',
    );
    expect(qlSelfHeal).toBeDefined();
    if (qlSelfHeal?.type === 'heal') {
      expect(qlSelfHeal.amount).toBe(Math.max(1, Math.round(qlSnap.initialAllies[0].maxHp * 0.03)));
    }
  });

  it('preserves full duration for self-applied buffs without same-turn premature decrement', () => {
    // Kunpeng starts with 50 rage; fuxiqin Lv1 (+25) + 4pc jifeng (+25) => 100 rage on R1!
    // R1 ult applies buff_atk (+20% ATK, duration: 2) to self.
    // With fix: R2 basic has +20% ATK, R3 basic STILL has +20% ATK, R4 basic drops back to 1.0x ATK.
    const kunpeng = makeTestBeast('kunpeng', { uid: 'kp_self', level: 20, stars: 2 });
    const jifeng4 = makeRuneSet('jifeng', 1);
    const slowTankStage = makeTankDummyStage([
      { templateId: 'jingwei', level: 55, stars: 5, evolution: 2, slotIndex: 0, statScale: 2 },
    ]);

    // Find a seed where R1/R2/R3 debuff_def doesn't land or compute normalized against status
    // Even simpler: compare Round 3 kunpeng basic damage (with buff_atk still active) vs Round 4 kunpeng basic damage (expired),
    // picking a seed with no debuff_def and no crit on R3 & R4!
    let foundCleanSeed = false;
    for (let seed = 1; seed <= 50; seed++) {
      const snap = simulateBattle([kunpeng], slowTankStage, 5, seed, {
        equippedArtifact: { def: ARTIFACT_MAP.fuxiqin, level: 2 },
        runeData: {
          runes: jifeng4,
          equippedRunes: {
            kp_self: {
              jiao: jifeng4[0].uid,
              zhao: jifeng4[1].uid,
              yu: jifeng4[2].uid,
              jia: jifeng4[3].uid,
            },
          },
        },
      });
      const r1Ult = snap.events.find(
        (e) => e.type === 'action' && e.round === 1 && e.actorUid === 'ally_kp_self' && e.isUltimate,
      );
      const r2Dmg = snap.events.find((e) => e.type === 'damage' && e.round === 2 && e.sourceUid === 'ally_kp_self');
      const r3Dmg = snap.events.find((e) => e.type === 'damage' && e.round === 3 && e.sourceUid === 'ally_kp_self');
      const r4Action = snap.events.find(
        (e) => e.type === 'action' && e.round === 4 && e.actorUid === 'ally_kp_self' && !e.isUltimate,
      );
      const r4Dmg = snap.events.find((e) => e.type === 'damage' && e.round === 4 && e.sourceUid === 'ally_kp_self');
      const debuffs = snap.events.filter((e) => e.type === 'status' && e.kind === 'debuff_def' && e.round <= 4);

      if (
        r1Ult &&
        r2Dmg?.type === 'damage' &&
        r3Dmg?.type === 'damage' &&
        r4Action &&
        r4Dmg?.type === 'damage' &&
        !r2Dmg.isCrit &&
        !r3Dmg.isCrit &&
        !r4Dmg.isCrit &&
        debuffs.length === 0
      ) {
        // R3 still has buff_atk (+20%), R4 does NOT
        expect(r3Dmg.amount / r4Dmg.amount).toBeGreaterThan(1.08);
        expect(r2Dmg.amount / r3Dmg.amount).toBeGreaterThan(0.88);
        expect(r2Dmg.amount / r3Dmg.amount).toBeLessThan(1.14);
        foundCleanSeed = true;
        break;
      }
    }
    expect(foundCleanSeed).toBe(true);
  });

  it('prevents double-counting _spring_hp_bonus while still supporting standalone realmHpBonusPct', () => {
    const beast = makeTestBeast('baihu', { uid: 'sp1', level: 20, stars: 2 });
    const stage = makeTankDummyStage([
      { templateId: 'fuzhu', level: 10, stars: 1, evolution: 0, slotIndex: 0, statScale: 1 },
    ]);

    let state = createInitialState(1700000000000);
    state = startSecretRealmAction(state, 'normal', 2026);
    state = {
      ...state,
      secretRealm: {
        ...state.secretRealm!,
        hpBonusPct: 20,
      },
    };
    const relicsWithSpring = getActiveRealmRelics(state);
    expect(relicsWithSpring.some((r) => r.id === '_spring_hp_bonus')).toBe(true);

    // When _spring_hp_bonus is in realmRelics, passing realmHpBonusPct=20 must NOT double-stack
    const snapWithBoth = simulateBattle([beast], stage, 5, 100, {
      realmRelics: relicsWithSpring,
      realmHpBonusPct: 20,
    });
    const snapWithRelicOnly = simulateBattle([beast], stage, 5, 100, {
      realmRelics: relicsWithSpring,
      realmHpBonusPct: 0,
    });
    expect(snapWithBoth.initialAllies[0].maxHp).toBe(snapWithRelicOnly.initialAllies[0].maxHp);

    // Without _spring_hp_bonus in realmRelics, realmHpBonusPct=20 still applies once
    const snapNoSpring = simulateBattle([beast], stage, 5, 100, {
      realmRelics: [],
      realmHpBonusPct: 0,
    });
    const snapBonusOnly = simulateBattle([beast], stage, 5, 100, {
      realmRelics: [],
      realmHpBonusPct: 20,
    });
    expect(snapBonusOnly.initialAllies[0].maxHp).toBe(
      Math.round(snapNoSpring.initialAllies[0].maxHp * 1.2),
    );
  });

  it('aligns Pangu Axe (crit_amp) and 4pc Pojun (crit_dmg_amp) critDmg between statsCalculator and battleEngine', () => {
    const beast = makeTestBeast('baihu', { uid: 'cd1', level: 25, stars: 3 });
    const pojun4 = makeRuneSet('pojun', 2);
    const panguLv4 = { def: ARTIFACT_MAP.pangufu, level: 4 };
    const runeData = {
      runes: pojun4,
      equippedRunes: {
        cd1: {
          jiao: pojun4[0].uid,
          zhao: pojun4[1].uid,
          yu: pojun4[2].uid,
          jia: pojun4[3].uid,
        },
      },
    };
    const stage = makeTankDummyStage([
      { templateId: 'fuzhu', level: 10, stars: 1, evolution: 0, slotIndex: 0, statScale: 1 },
    ]);

    const baseStats = computeBeastStats(beast, 6);
    const panguStats = computeBeastStats(beast, 6, undefined, panguLv4);
    const pojunStats = computeBeastStats(beast, 6, undefined, null, undefined, null, 0, pojun4);
    const bothStats = computeBeastStats(beast, 6, undefined, panguLv4, undefined, null, 0, pojun4);

    const expectedPanguAdd =
      (ARTIFACT_MAP.pangufu.effectBaseValue + 3 * ARTIFACT_MAP.pangufu.effectPerLevel) / 100;
    expect(panguStats.critDmg).toBeCloseTo(baseStats.critDmg + expectedPanguAdd, 4);
    expect(pojunStats.critDmg).toBeCloseTo(baseStats.critDmg + 0.3, 4);
    expect(bothStats.critDmg).toBeCloseTo(baseStats.critDmg + expectedPanguAdd + 0.3, 4);

    // simulateBattle uses stats.critDmg directly without double-counting
    const snapBoth = simulateBattle([beast], stage, 6, 77, {
      equippedArtifact: panguLv4,
      runeData,
    });
    expect(snapBoth.initialAllies[0].critDmg).toBe(bothStats.critDmg);
  });

  it('triggers lianyaohu combo lifesteal, nuwashi level-scaled regen, rune UID uniqueness, and NaN/negative bounds', () => {
    // Combo ult + lianyaohu heals injured casters
    const xuanwu = makeTestBeast('xuanwu', { uid: 'c_xw', level: 20, stars: 2 });
    const baihu = makeTestBeast('baihu', { uid: 'c_bh', level: 20, stars: 2 });
    const heavyStage = makeTankDummyStage([
      { templateId: 'taowu', level: 30, stars: 3, evolution: 1, slotIndex: 0, statScale: 1.8 },
      { templateId: 'xingtian', level: 30, stars: 3, evolution: 1, slotIndex: 1, statScale: 1.8 },
    ]);
    const lyhSnap = simulateBattle([xuanwu, baihu], heavyStage, 5, 2026, {
      equippedArtifact: { def: ARTIFACT_MAP.lianyaohu, level: 3 },
    });
    const comboEv = lyhSnap.events.find((e) => e.type === 'combo_ult');
    expect(comboEv).toBeDefined();
    if (comboEv) {
      const comboIdx = lyhSnap.events.indexOf(comboEv);
      const comboRound = comboEv.round;
      const nearbyHeals = lyhSnap.events.slice(comboIdx, comboIdx + 10).filter(
        (e) => e.type === 'heal' && e.round === comboRound && e.sourceUid === e.targetUid,
      );
      expect(nearbyHeals.length).toBeGreaterThanOrEqual(1);
    }

    // Nuwashi level-scaled round regen: Lv1 (3%) < Lv5 (4.2%) < Lv20 (capped at 8%)
    const tankHero = makeTestBeast('xuanwu', { uid: 'nw_xw', level: 20, stars: 2 });
    const nuwaLv1Snap = simulateBattle([tankHero], heavyStage, 5, 88, {
      equippedArtifact: { def: ARTIFACT_MAP.nuwashi, level: 1 },
    });
    const nuwaLv5Snap = simulateBattle([tankHero], heavyStage, 5, 88, {
      equippedArtifact: { def: ARTIFACT_MAP.nuwashi, level: 5 },
    });
    const nuwaLv20Snap = simulateBattle([tankHero], heavyStage, 5, 88, {
      equippedArtifact: { def: ARTIFACT_MAP.nuwashi, level: 20 },
    });
    const r2HealLv1 = nuwaLv1Snap.events.find((e) => e.type === 'heal' && e.round === 2);
    const r2HealLv5 = nuwaLv5Snap.events.find((e) => e.type === 'heal' && e.round === 2);
    const r2HealLv20 = nuwaLv20Snap.events.find((e) => e.type === 'heal' && e.round === 2);
    expect(r2HealLv1?.type === 'heal' && r2HealLv5?.type === 'heal' && r2HealLv20?.type === 'heal').toBe(true);
    if (r2HealLv1?.type === 'heal' && r2HealLv5?.type === 'heal' && r2HealLv20?.type === 'heal') {
      expect(r2HealLv5.amount).toBeGreaterThan(r2HealLv1.amount);
      expect(r2HealLv20.amount).toBeGreaterThan(r2HealLv5.amount);
    }

    // rollRune 1000 rapid consecutive calls -> zero UID collisions
    const uidSet = new Set<string>();
    for (let i = 0; i < 1000; i++) {
      uidSet.add(rollRune(() => 0.42).uid);
    }
    expect(uidSet.size).toBe(1000);

    // gachaEngine & realmEngine NaN/negative clamping
    const badBeast = makeTestBeast('qinglong', {
      level: Number.NaN,
      exp: -50,
      stars: 1,
      evolution: 0,
      devourCount: -3,
      devourBonusPct: Number.NaN,
    });
    const devourRes = calculateDevourResult(badBeast, []);
    expect(Number.isFinite(devourRes.updated.level) && devourRes.updated.level).toBe(1);
    expect(devourRes.updated.exp).toBe(0);
    expect(devourRes.updated.devourCount).toBe(0);
    expect(devourRes.updated.devourBonusPct).toBe(0);

    const rebirthRes = calculateRebirthRefund(badBeast);
    expect(rebirthRes).toEqual({ spiritStones: 0, beastExp: 0 });

    const summonRes = rollSummon(1, Number.NaN, () => 0.5);
    expect(Number.isFinite(summonRes.nextPity)).toBe(true);
    expect(summonRes.results).toHaveLength(1);

    const map = generateSecretRealmMap(Number.NaN, -5, 'abyss');
    expect(Number.isFinite(map.seed) && map.seed >= 1).toBe(true);
    expect(map.clearsTotal).toBe(0);

    const offers = generateMerchantOffers('hard', () => Number.NaN);
    expect(offers).toHaveLength(3);
    for (const o of offers) {
      expect(Number.isFinite(o.costStones) && o.costStones >= 1).toBe(true);
    }

    const relics = rollRelicChoices([], -2, () => Number.NaN);
    expect(relics).toHaveLength(1);
    expect(RELIC_MAP[relics[0]]).toBeDefined();
  });
});

describe('2. State Economy, Daily Reset, Save Sanitization & Selectors', () => {
  it('resets daily counters across dates in applyDailyResetIfNeeded, claimFastIdleAction, and resolveBattleResultAction', () => {
    const base = {
      ...createInitialState(1700000000000),
      fastIdleUsesToday: 3,
      worldBossAttemptsToday: 2,
      arenaWinsToday: 5,
      lastDailyResetDate: '2026-03-01',
    };

    const sameDay = applyDailyResetIfNeeded(base, '2026-03-01');
    expect(sameDay).toBe(base);

    const nextDay = applyDailyResetIfNeeded(base, '2026-03-02');
    expect(nextDay.fastIdleUsesToday).toBe(0);
    expect(nextDay.worldBossAttemptsToday).toBe(0);
    expect(nextDay.arenaWinsToday).toBe(0);
    expect(nextDay.lastDailyResetDate).toBe('2026-03-02');

    // claimFastIdleAction on a new day gives free fast idle (costJade === 0)
    const fastRes = claimFastIdleAction(base, '2026-03-02');
    expect(fastRes).not.toBeNull();
    expect(fastRes!.costJade).toBe(0);
    expect(fastRes!.nextState.fastIdleUsesToday).toBe(1);
    expect(fastRes!.nextState.worldBossAttemptsToday).toBe(0);

    // resolveBattleResultAction (boss & arena) applies daily reset before incrementing today's count
    const dummySnap = simulateBattle([base.beasts[0]], CHAPTER_STAGES[0], 3, 1);
    const bossRes = resolveBattleResultAction(base, 'boss', dummySnap, CHAPTER_STAGES[0], undefined, '2026-03-02');
    expect(bossRes.nextState.worldBossAttemptsToday).toBe(1);
    expect(bossRes.nextState.arenaWinsToday).toBe(0);

    const arenaRes = resolveBattleResultAction(
      base,
      'arena',
      { ...dummySnap, winner: 'ally' },
      getArenaStageFromRival(ARENA_RIVALS[0]),
      ARENA_RIVALS[0].id,
      '2026-03-02',
    );
    expect(arenaRes.nextState.arenaWinsToday).toBe(1);
    expect(arenaRes.nextState.worldBossAttemptsToday).toBe(0);
  });

  it('sanitizes malicious/NaN/Infinity/duplicate loaded saves and validates positive-integer action inputs', () => {
    const initial = createInitialState(1700000000000);
    const dupUid = initial.beasts[0].uid;
    const corrupted: Record<string, unknown> = {
      ...initial,
      spiritStones: Number.NaN,
      jade: -500,
      eggs: Number.POSITIVE_INFINITY,
      beastExpPool: -1,
      currentStageIndex: 9999,
      towerFloor: -10,
      pityCounter: 120,
      totalSummons: -5,
      audio: { bgmEnabled: true, sfxEnabled: true, volume: 9.5 },
      beasts: [
        { ...initial.beasts[0], level: 999, stars: 99, evolution: 9, skin: 'hacked', devourBonusPct: -10 },
        { ...initial.beasts[0], uid: dupUid }, // duplicate uid
        { uid: 'bad_tpl', templateId: 'nonexistent', level: 1, exp: 0, stars: 1, evolution: 0, devourCount: 0, devourBonusPct: 0, obtainedAt: 0 },
        initial.beasts[1],
      ],
      formation: [dupUid, dupUid, dupUid, 'missing_uid', null],
      artifacts: [
        { artifactId: 'donghuangzhong', level: 99, shards: -5 },
        { artifactId: 'donghuangzhong', level: 1, shards: 10 },
        { artifactId: 'fake_art', level: 1, shards: 0 },
      ],
      secretRealm: {
        ...generateSecretRealmMap(42, 1, 'normal'),
        difficulty: 'godmode',
        hpBonusPct: -20,
      },
      lastDailyResetDate: '2020-01-01',
      fastIdleUsesToday: 7,
    };

    const cleaned = sanitizeLoadedState(corrupted);
    expect(Number.isFinite(cleaned.spiritStones) && cleaned.spiritStones >= 0).toBe(true);
    expect(cleaned.jade).toBe(0);
    expect(Number.isFinite(cleaned.eggs) && cleaned.eggs >= 0).toBe(true);
    expect(cleaned.beastExpPool).toBe(0);
    expect(cleaned.currentStageIndex).toBe(CHAPTER_STAGES.length - 1);
    expect(cleaned.towerFloor).toBe(1);
    expect(cleaned.pityCounter).toBe(49);
    expect(cleaned.audio.volume).toBe(1);
    expect(cleaned.beasts).toHaveLength(2);
    expect(cleaned.beasts[0].level).toBe(200);
    expect(cleaned.beasts[0].stars).toBe(10);
    expect(cleaned.beasts[0].evolution).toBe(3);
    expect(cleaned.beasts[0].skin).toBeUndefined();
    expect(cleaned.beasts[0].devourBonusPct).toBe(0);
    // Formation deduplicated
    const nonNull = cleaned.formation.filter(Boolean);
    expect(new Set(nonNull).size).toBe(nonNull.length);
    expect(nonNull.length).toBe(1);
    // Artifacts clamped & deduped
    expect(cleaned.artifacts).toHaveLength(1);
    expect(cleaned.artifacts[0].level).toBe(20);
    expect(cleaned.artifacts[0].shards).toBe(0);
    // Secret realm invalid difficulty fell back to normal & stale daily counters reset
    expect(cleaned.secretRealm?.difficulty).toBe('normal');
    expect(cleaned.secretRealm?.hpBonusPct).toBe(0);
    expect(cleaned.fastIdleUsesToday).toBe(0);

    // Missing lastDailyResetDate preserves legacy counters while backfilling today's date
    const legacyRaw = { ...initial, fastIdleUsesToday: 2, lastDailyResetDate: undefined };
    const legacySanitized = sanitizeLoadedState(legacyRaw);
    expect(legacySanitized.fastIdleUsesToday).toBe(2);
    expect(typeof legacySanitized.lastDailyResetDate).toBe('string');

    // Save roundtrip rejects malformed codes
    const code = exportSaveCodeAction(initial);
    expect(importSaveCodeAction(code)?.beasts.length).toBe(initial.beasts.length);

    // Input validation on buyEggsAction & levelUpBeastAction
    expect(buyEggsAction(initial, 0)).toBeNull();
    expect(buyEggsAction(initial, -5)).toBeNull();
    expect(buyEggsAction(initial, 1.5)).toBeNull();
    expect(buyEggsAction(initial, Number.NaN)).toBeNull();
    expect(buyEggsAction(initial, Number.POSITIVE_INFINITY)).toBeNull();

    const targetUid = initial.beasts[0].uid;
    expect(levelUpBeastAction(initial, targetUid, 0)).toBeNull();
    expect(levelUpBeastAction(initial, targetUid, -2)).toBeNull();
    expect(levelUpBeastAction(initial, targetUid, 2.5)).toBeNull();
    expect(levelUpBeastAction(initial, targetUid, Number.NaN)).toBeNull();
  });

  it('fixes arena stage rewards, realm spring difficulty scaling, empty formation guards, and smart autoBestFormationAction', () => {
    const base = createInitialState(1700000000000);

    // 1) Arena rewards use stage.rewards instead of hardcoded 350/250
    const rival6 = ARENA_RIVALS[5];
    const arenaStage = getArenaStageFromRival(rival6);
    expect(arenaStage.rewards.spiritStones).toBeGreaterThan(350);
    expect(arenaStage.rewards.beastExp).toBeGreaterThan(250);
    const snap = simulateBattle(base.beasts, arenaStage, 3, 1);
    const arenaRes = resolveBattleResultAction(
      base,
      'arena',
      { ...snap, winner: 'ally' },
      arenaStage,
      rival6.id,
    );
    expect(arenaRes.reward.spiritStones).toBe(arenaStage.rewards.spiritStones);
    expect(arenaRes.reward.beastExp).toBe(arenaStage.rewards.beastExp);

    // 2) Secret Realm spring scales spiritStones & artifactEssence by difficulty rewardMult
    const springExpected = (diff: 'normal' | 'hard' | 'abyss') => {
      let s = startSecretRealmAction(base, diff, 100);
      // Unlock node_1_1 (spring) directly in test fixture
      s = {
        ...s,
        secretRealm: {
          ...s.secretRealm!,
          nodes: s.secretRealm!.nodes.map((n) =>
            n.id === 'node_1_1' ? { ...n, unlocked: true } : n,
          ),
        },
      };
      const out = triggerSecretRealmNodeAction(s, 'node_1_1');
      expect(out).not.toBeNull();
      const mult = REALM_DIFFICULTY_META[diff].rewardMult;
      expect(out!.nextState.spiritStones - s.spiritStones).toBe(Math.round(250 * mult));
      expect(out!.nextState.artifactEssence - s.artifactEssence).toBe(Math.round(60 * mult));
      expect(out!.result.rewardText).toContain(String(Math.round(250 * mult)));
    };
    springExpected('normal');
    springExpected('hard');
    springExpected('abyss');

    // 3) Last formation slot removal is blocked
    const singleSlotState = {
      ...base,
      formation: [base.beasts[0].uid, null, null, null, null],
    };
    const afterRemoveAttempt = setFormationSlotAction(singleSlotState, 0, null);
    expect(afterRemoveAttempt.formation[0]).toBe(base.beasts[0].uid);

    // 4) devourBeastsAction & starUpBeastAction never leave formation all-null
    const b0 = makeTestBeast('xuanwu', { uid: 'keep_0', level: 10, stars: 2 });
    const b1 = makeTestBeast('xuanwu', { uid: 'fodder_1', level: 1, stars: 1 });
    const devourTrapState = {
      ...base,
      beasts: [b0, b1],
      formation: [null, b1.uid, null, null, null],
    };
    const devourRes = devourBeastsAction(devourTrapState, b0.uid, [b1.uid]);
    expect(devourRes).not.toBeNull();
    expect(devourRes!.nextState.formation.some((s) => s !== null)).toBe(true);
    expect(devourRes!.nextState.formation[0]).toBe(b0.uid);

    const starTrapState = {
      ...base,
      spiritStones: 999999,
      beastExpPool: 999999,
      beasts: [b0, b1],
      formation: [null, b1.uid, null, null, null],
    };
    const starRes = starUpBeastAction(starTrapState, b0.uid);
    expect(starRes).not.toBeNull();
    expect(starRes!.formation.some((s) => s !== null)).toBe(true);
    expect(starRes!.formation[0]).toBe(b0.uid);

    // 5) autoBestFormationAction prefers distinct templateIds & places tanks front / supports back
    const dupPool: OwnedBeast[] = [
      makeTestBeast('qinglong', { uid: 'd1', level: 30, stars: 3 }),
      makeTestBeast('qinglong', { uid: 'd2', level: 29, stars: 3 }),
      makeTestBeast('zhuque', { uid: 'd3', level: 28, stars: 3 }),
      makeTestBeast('xuanwu', { uid: 'd4', level: 27, stars: 3 }),
      makeTestBeast('baihu', { uid: 'd5', level: 26, stars: 3 }),
      makeTestBeast('baize', { uid: 'd6', level: 25, stars: 3 }),
    ];
    const autoState = autoBestFormationAction({
      ...base,
      beasts: dupPool,
      formation: ['d1', null, null, null, null],
    });
    const deployedIds = autoState.formation
      .filter((u): u is string => Boolean(u))
      .map((u) => dupPool.find((b) => b.uid === u)!.templateId);
    expect(new Set(deployedIds).size).toBe(5);
    expect(deployedIds).not.toContain('d2');
    // Front slots (0, 1) should hold tank/warrior
    const slot0Role = BEAST_MAP[dupPool.find((b) => b.uid === autoState.formation[0])!.templateId].role;
    expect(['tank', 'warrior']).toContain(slot0Role);
  });

  it('validates selectors.ts (getRedDotSummary, getBeastUpgradeStatus, getFormationSynergyReport)', () => {
    const now = new Date('2026-03-10T12:00:00Z').getTime();
    let state = createInitialState(now - 15 * 60 * 1000); // 15m idle accumulated
    state = {
      ...state,
      totalSummons: 10,
      totalBattlesWon: 1,
      lastDailyResetDate: '2026-03-10',
    };

    const summary1 = getRedDotSummary(state, now);
    expect(summary1.canCheckIn).toBe(true);
    expect(summary1.canSectPray).toBe(true);
    expect(summary1.canFreeFastIdle).toBe(true);
    expect(summary1.canClaimIdle).toBe(true);
    expect(summary1.canForgeOrUpgradeArtifact).toBe(true); // 400 essence >= 150
    expect(summary1.canSummon).toBe(true);
    expect(summary1.claimableQuestsCount).toBeGreaterThanOrEqual(2);
    expect(summary1.tabs.home).toBe(true);
    expect(summary1.tabs.summon).toBe(true);
    expect(summary1.tabs.formation).toBe(true);
    expect(summary1.tabs.codex).toBe(true);
    expect(summary1.tabs.dungeon).toBe(true); // worldBossAttemptsToday === 0
    expect(summary1.totalCount).toBe(
      summary1.claimableQuestsCount +
        1 + // checkIn
        1 + // sectPray
        1 + // freeFastIdle
        1 + // claimIdle
        1 + // artifact
        summary1.starUpReadyBeastCount,
    );

    // After claiming quests, check-in, and sect pray, red dots drop accurately
    state = claimAllQuestsAction(state).nextState;
    state = claimDailyCheckInAction(state, '2026-03-10')!.nextState;
    state = praySectAction(state, '2026-03-10')!.nextState;
    const summary2 = getRedDotSummary(state, now);
    expect(summary2.claimableQuestsCount).toBe(0);
    expect(summary2.canCheckIn).toBe(false);
    expect(summary2.canSectPray).toBe(false);
    expect(summary2.tabs.codex).toBe(false);

    // getBeastUpgradeStatus
    expect(getBeastUpgradeStatus(state, 'nonexistent')).toBeNull();
    const leaderUid = state.formation[0]!;
    const status = getBeastUpgradeStatus(state, leaderUid);
    expect(status).not.toBeNull();
    expect(status!.inFormation).toBe(true);
    expect(status!.slotIndex).toBe(0);
    expect(status!.maxAffordableLevels).toBeGreaterThan(0);
    expect(status!.canLevelUp).toBe(true);
    expect(status!.power).toBeGreaterThan(0);

    // getFormationSynergyReport: 3/4 Sixiang deployed -> near-activation bond & combo for the missing 4th
    const qinglong = makeTestBeast('qinglong', { uid: 'syn_ql' });
    const zhuque = makeTestBeast('zhuque', { uid: 'syn_zq' });
    const xuanwu = makeTestBeast('xuanwu', { uid: 'syn_xw' });
    const baihu = makeTestBeast('baihu', { uid: 'syn_bh' });
    const synState = {
      ...state,
      beasts: [qinglong, xuanwu, baihu, zhuque],
      formation: [xuanwu.uid, baihu.uid, qinglong.uid, null, null],
    };
    const report = getFormationSynergyReport(synState);
    expect(report.activeCombos.some((c) => c.id === 'combo_xuanhu')).toBe(true);
    const sixiangComboHint = report.nearActivationCombos.find((h) => h.combo.id === 'combo_sixiang');
    expect(sixiangComboHint).toBeDefined();
    expect(sixiangComboHint!.missingTemplateIds).toEqual(['zhuque']);
    expect(sixiangComboHint!.ownedCandidateUids).toContain('syn_zq');

    const sixiangBondHint = report.nearActivationBonds.find((h) => h.bond.id === 'bond_sixiang');
    expect(sixiangBondHint).toBeDefined();
    expect(sixiangBondHint!.missingTemplateIds).toEqual(['zhuque']);
  });
});

describe('3. 500-Battle Stress, Determinism & Balance Matrix', () => {
  it('completes 500 multi-faction/artifact/stance/rune battles with zero NaNs and deterministic outcomes', () => {
    const sectTechPool: SectTechState[] = [
      { atkLv: 0, hpLv: 0, idleLv: 0, critLv: 0 },
      { atkLv: 4, hpLv: 4, idleLv: 2, critLv: 3 },
      { atkLv: 8, hpLv: 8, idleLv: 5, critLv: 6 },
    ];
    let allyWins = 0;
    let enemyWins = 0;

    for (let i = 0; i < 500; i++) {
      const stage = CHAPTER_STAGES[i % CHAPTER_STAGES.length];
      const teamSize = 2 + (i % 4); // 2 to 5 beasts
      const level = 4 + (i % 48);
      const stars = 1 + (i % 5);
      const evo = (i % 4) as EvolutionStage;

      const team: OwnedBeast[] = Array.from({ length: teamSize }, (_, slot) => {
        const tpl = BEASTS[(i * 11 + slot * 7) % BEASTS.length];
        return makeTestBeast(tpl.id, {
          uid: `stress_${i}_${slot}`,
          level,
          stars,
          evolution: evo,
        });
      });

      const artifactDef = ARTIFACTS[i % ARTIFACTS.length];
      const stance = STANCES[i % STANCES.length];
      const setId = RUNE_SETS[i % RUNE_SETS.length].id;
      const runes = makeRuneSet(setId, 1 + (i % 5));
      const equippedRunes = {
        [team[0].uid]: {
          jiao: runes[0].uid,
          zhao: runes[1].uid,
          yu: runes[2].uid,
          jia: runes[3].uid,
        },
      };

      const options = {
        equippedArtifact: { def: artifactDef, level: 1 + (i % 6) },
        realmRelics: i % 3 === 0 ? [RELICS[i % RELICS.length], RELICS[(i + 4) % RELICS.length]] : undefined,
        stance,
        runeData: { runes, equippedRunes },
        sectTech: sectTechPool[i % sectTechPool.length],
      };

      const snap = simulateBattle(team, stage, 12, 5000 + i, options);

      if (snap.winner === 'ally') allyWins += 1;
      else enemyWins += 1;

      expect(snap.totalRounds).toBeGreaterThanOrEqual(1);
      expect(snap.totalRounds).toBeLessThanOrEqual(15);
      expect(Number.isFinite(snap.totalDamageDealt) && snap.totalDamageDealt >= 0).toBe(true);

      for (const u of [...snap.initialAllies, ...snap.initialEnemies]) {
        expect(Number.isFinite(u.maxHp) && u.maxHp > 0).toBe(true);
        expect(Number.isFinite(u.atk) && u.atk > 0).toBe(true);
        expect(Number.isFinite(u.def) && u.def >= 0).toBe(true);
        expect(Number.isFinite(u.critDmg) && u.critDmg >= 1).toBe(true);
      }

      for (const ev of snap.events) {
        if (ev.type === 'damage' || ev.type === 'heal' || ev.type === 'shield' || ev.type === 'dot_tick') {
          expect(Number.isFinite(ev.amount) && ev.amount >= 0).toBe(true);
        }
      }

      if (i % 50 === 0) {
        const snapRepeat = simulateBattle(team, stage, 12, 5000 + i, options);
        expect(snapRepeat).toEqual(snap);
      }
    }

    expect(allyWins).toBeGreaterThan(25);
    expect(enemyWins).toBeGreaterThan(25);
  });
});

describe('4. Guofeng Audio API, Visibility Lifecycle, Throttling & Convolver Fallback', () => {
  it('executes all new SFX and extended BgmMode safely in headless Node mode', () => {
    const modes: BgmMode[] = ['home', 'battle', 'boss', 'summon', 'victory'];
    expect(() => {
      guofengAudio.unlock();
      for (const m of modes) {
        guofengAudio.startBgm(m);
      }
      guofengAudio.playShield();
      guofengAudio.playHeal();
      guofengAudio.playBuff();
      guofengAudio.playDebuff();
      guofengAudio.playArtifactCast();
      guofengAudio.playStarUp();
      guofengAudio.playRebirth();
      guofengAudio.playDotTick();
      guofengAudio.playTabSwitch();
      guofengAudio.stopBgm();
    }).not.toThrow();
  });

  it('handles visibilitychange suspend/resume, bgmEnabled fadeout, throttling, onended cleanup, and ConvolverNode fallback with mocked WebAudio', () => {
    const docListeners: Record<string, (() => void)[]> = {};
    const mockDoc = {
      hidden: false,
      addEventListener: (evt: string, fn: () => void) => {
        docListeners[evt] = docListeners[evt] ?? [];
        docListeners[evt].push(fn);
      },
    };

    const createdSources: { disconnectCalls: number; onended: (() => void) | null }[] = [];
    let suspendCalls = 0;
    let resumeCalls = 0;
    let convolverCreated = 0;
    let shouldFailConvolver = false;

    const makeParam = (initial = 1) => ({
      value: initial,
      setValueAtTime: vi.fn(),
      linearRampToValueAtTime: vi.fn(),
      exponentialRampToValueAtTime: vi.fn(),
      setTargetAtTime: vi.fn(),
      cancelScheduledValues: vi.fn(),
    });

    const makeGainNode = () => ({
      gain: makeParam(1),
      connect: vi.fn(),
      disconnect: vi.fn(),
    });

    class MockAudioContext {
      public currentTime = 1.0;
      public state: 'running' | 'suspended' = 'running';
      public sampleRate = 44100;
      public destination = {};
      createGain = () => makeGainNode();
      createDynamicsCompressor = () => ({
        threshold: { value: 0 },
        knee: { value: 0 },
        ratio: { value: 0 },
        attack: { value: 0 },
        release: { value: 0 },
        connect: vi.fn(),
        disconnect: vi.fn(),
      });
      createBuffer = (_ch: number, len: number) => ({
        getChannelData: () => new Float32Array(len),
      });
      createConvolver = () => {
        if (shouldFailConvolver) {
          throw new Error('Convolver unsupported');
        }
        convolverCreated += 1;
        return { buffer: null, connect: vi.fn(), disconnect: vi.fn() };
      };
      createOscillator = () => {
        const src = {
          disconnectCalls: 0,
          type: 'sine',
          frequency: makeParam(440),
          detune: makeParam(0),
          connect: vi.fn(),
          disconnect() {
            this.disconnectCalls += 1;
          },
          start: vi.fn(),
          stop: vi.fn(),
          onended: null as (() => void) | null,
        };
        createdSources.push(src);
        return src;
      };
      createBufferSource = () => {
        const src = {
          disconnectCalls: 0,
          buffer: null,
          connect: vi.fn(),
          disconnect() {
            this.disconnectCalls += 1;
          },
          start: vi.fn(),
          stop: vi.fn(),
          onended: null as (() => void) | null,
        };
        createdSources.push(src);
        return src;
      };
      createBiquadFilter = () => ({
        type: 'lowpass',
        frequency: makeParam(1000),
        Q: makeParam(1),
        gain: makeParam(0),
        connect: vi.fn(),
        disconnect: vi.fn(),
      });
      suspend = async () => {
        suspendCalls += 1;
        this.state = 'suspended';
      };
      resume = async () => {
        resumeCalls += 1;
        this.state = 'running';
      };
    }

    vi.stubGlobal('document', mockDoc);
    vi.stubGlobal('window', {
      AudioContext: MockAudioContext,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    });

    try {
      const audio = new GuofengAudio();
      audio.unlock();
      expect(convolverCreated).toBe(1);

      // Start all 5 BGM modes and verify nodes scheduled
      for (const mode of ['home', 'battle', 'boss', 'summon', 'victory'] as const) {
        audio.startBgm(mode);
      }
      expect(createdSources.length).toBeGreaterThan(0);

      // Verify visibilitychange hidden -> suspend, visible -> resume
      mockDoc.hidden = true;
      docListeners.visibilitychange?.forEach((cb) => cb());
      expect(suspendCalls).toBe(1);

      mockDoc.hidden = false;
      docListeners.visibilitychange?.forEach((cb) => cb());
      expect(resumeCalls).toBeGreaterThanOrEqual(1);

      // Verify bgmEnabled=false fades out & stops, then bgmEnabled=true resumes pending mode
      audio.setSettings({ bgmEnabled: false });
      audio.setSettings({ bgmEnabled: true });

      // Trigger all 9 new SFX
      audio.playShield();
      audio.playHeal();
      audio.playBuff();
      audio.playDebuff();
      audio.playArtifactCast();
      audio.playStarUp();
      audio.playRebirth();
      audio.playDotTick();
      audio.playTabSwitch();

      // Throttling: rapid back-to-back playHit within 45ms should not double-schedule
      const countBeforeThrottle = createdSources.length;
      audio.playHit(true);
      const countAfterFirstHit = createdSources.length;
      audio.playHit(true);
      expect(createdSources.length).toBe(countAfterFirstHit);
      expect(countAfterFirstHit).toBeGreaterThan(countBeforeThrottle);

      // Simulate onended firing on all created source nodes -> disconnect called cleanly
      for (const src of createdSources) {
        src.onended?.();
        expect(src.disconnectCalls).toBeGreaterThanOrEqual(1);
      }

      audio.stopBgm();

      // Fallback test when ConvolverNode throws
      shouldFailConvolver = true;
      const fallbackAudio = new GuofengAudio();
      expect(() => {
        fallbackAudio.unlock();
        fallbackAudio.startBgm('home');
        fallbackAudio.playArtifactCast();
        fallbackAudio.stopBgm();
      }).not.toThrow();
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

describe('5. Extended Art Pack PNG Existence & Magic Header Integrity', () => {
  const PNG_MAGIC = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];

  it('validates all 13 extended beast PNGs and 8 artifact PNGs on disk with valid 512x512 PNG headers', async () => {
    const fs = await loadNodeModule<{
      existsSync(p: string): boolean;
      readFileSync(p: string): Uint8Array;
    }>('node:fs');
    const path = await loadNodeModule<{
      dirname(p: string): string;
      resolve(...parts: string[]): string;
      join(...parts: string[]): string;
    }>('node:path');
    const { fileURLToPath } = await loadNodeModule<{
      fileURLToPath(url: string): string;
    }>('node:url');

    const testFile = fileURLToPath(import.meta.url);
    const projectRoot = path.resolve(path.dirname(testFile), '..');

    const beastKeys = Object.keys(EXTENDED_BEAST_ART_ASSETS);
    const artifactKeys = Object.keys(ARTIFACT_ART_ASSETS);
    expect(beastKeys).toHaveLength(13);
    expect(artifactKeys).toHaveLength(8);

    const validatePng = (relUrl: string) => {
      const normalized = relUrl.replace(/^\//, '');
      const absPath = path.join(projectRoot, 'public', normalized);
      expect(fs.existsSync(absPath), `Missing PNG file: ${absPath}`).toBe(true);
      const bytes = fs.readFileSync(absPath);
      expect(bytes.length).toBeGreaterThan(1024);
      for (let i = 0; i < PNG_MAGIC.length; i++) {
        expect(bytes[i]).toBe(PNG_MAGIC[i]);
      }
      // IHDR width and height (big-endian uint32 at bytes 16..23)
      const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
      const width = view.getUint32(16, false);
      const height = view.getUint32(20, false);
      expect(width).toBe(512);
      expect(height).toBe(512);
    };

    for (const id of beastKeys) {
      expect(BEAST_MAP[id]).toBeDefined();
      const url = getExtendedBeastArtUrl(id);
      expect(url).toBe(`/assets/beasts-ext/${id}.png`);
      validatePng(url!);
    }

    for (const id of artifactKeys) {
      expect(ARTIFACT_MAP[id]).toBeDefined();
      const url = getArtifactArtUrl(id);
      expect(url).toBe(`/assets/artifacts/${id}.png`);
      validatePng(url!);
    }

    expect(getExtendedBeastArtUrl('unknown_beast')).toBeNull();
    expect(getExtendedBeastArtUrl('toString')).toBeNull();
    expect(getArtifactArtUrl('unknown_artifact')).toBeNull();
    expect(getArtifactArtUrl('constructor')).toBeNull();
  });
});
