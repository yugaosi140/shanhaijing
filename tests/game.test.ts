import { describe, expect, it } from 'vitest';
import { guofengAudio } from '../src/audio';
import { renderBeastPortraitDataUrl } from '../src/canvas/beastRenderer';
import {
  ADVENTURE_EVENTS,
  ARENA_RIVALS,
  ARENA_SHOP_ITEMS,
  ARTIFACTS,
  ARTIFACT_MAP,
  BEASTS,
  BEAST_MAP,
  BONDS,
  CHAPTER_STAGES,
  COMBO_ULTS,
  COMBO_ULT_MAP,
  FACTION_ADVANTAGE,
  QUESTS,
  REALM_DIFFICULTY_META,
  RELICS,
  RELIC_MAP,
  RUNE_SETS,
  RUNE_SET_MAP,
  RUNE_SLOT_META,
  SECT_TECH_META,
  SKILLS,
  SKILL_MAP,
  STANCES,
  STANCE_MAP,
  WORLD_BOSS_TIERS,
  getArenaStageFromRival,
  getSecretRealmStage,
  getTowerStage,
  getWorldBossStage,
} from '../src/data';
import {
  calculateDevourResult,
  calculateRebirthRefund,
  computeBeastStats,
  computeRuneStatsAtLevel,
  computeTeamPower,
  generateMerchantOffers,
  generateSecretRealmMap,
  getActiveBonds,
  getActiveCombos,
  getActiveRuneSetBonuses,
  getExpCostForLevel,
  getStarUpCost,
  getStoneCostForLevel,
  rollRelicChoices,
  rollRune,
  rollSummon,
  simulateBattle,
} from '../src/engine';
import {
  claimAllQuestsAction,
  claimDailyCheckInAction,
  claimFastIdleAction,
  createInitialState,
  cycleBeastSkinAction,
  exportSaveCodeAction,
  importSaveCodeAction,
  praySectAction,
  redeemArenaShopAction,
  setFormationStanceAction,
  setLeaderBeastAction,
  sweepStageAction,
  upgradeSectTechAction,
} from '../src/state/gameActions';
import type {
  ChapterStage,
  EvolutionStage,
  OwnedBeast,
  OwnedRune,
  RuneSetId,
  RuneSlot,
} from '../src/types/game';

function makeBeast(
  templateId: string,
  overrides: Partial<OwnedBeast> = {},
): OwnedBeast {
  return {
    uid: `test_${templateId}_${Math.random().toString(36).slice(2, 7)}`,
    templateId,
    level: 1,
    exp: 0,
    stars: 1,
    evolution: 0,
    devourCount: 0,
    devourBonusPct: 0,
    obtainedAt: 1700000000000,
    ...overrides,
  };
}

describe('山海经异兽录 Data Integrity', () => {
  it('has all 32 iconic beasts with valid skills in SKILL_MAP and 4 evolution stages', () => {
    expect(BEASTS).toHaveLength(32);
    const seenIds = new Set<string>();
    const newDeities = [
      'donghuangtaiyi',
      'nuwa',
      'zhurong',
      'gonggong',
      'xuanming',
      'jumang',
      'rushou',
      'houtu',
    ];
    for (const id of newDeities) {
      expect(BEAST_MAP[id]).toBeDefined();
    }

    for (const beast of BEASTS) {
      expect(seenIds.has(beast.id)).toBe(false);
      seenIds.add(beast.id);
      expect(BEAST_MAP[beast.id]).toBe(beast);

      expect(SKILL_MAP[beast.basicSkillId]).toBeDefined();
      expect(SKILL_MAP[beast.basicSkillId].type).toBe('basic');

      expect(SKILL_MAP[beast.ultimateSkillId]).toBeDefined();
      expect(SKILL_MAP[beast.ultimateSkillId].type).toBe('ultimate');

      expect(SKILL_MAP[beast.passiveSkillId]).toBeDefined();
      expect(SKILL_MAP[beast.passiveSkillId].type).toBe('passive');

      expect(beast.evolutions).toHaveLength(4);
      const stages = beast.evolutions.map((e) => e.stage).sort((a, b) => a - b);
      expect(stages).toEqual([0, 1, 2, 3]);
      for (let i = 1; i < beast.evolutions.length; i++) {
        expect(beast.evolutions[i].statMult).toBeGreaterThanOrEqual(
          beast.evolutions[i - 1].statMult,
        );
      }

      expect(beast.loreOriginal.trim().length).toBeGreaterThan(5);
      expect(beast.loreModern.trim().length).toBeGreaterThan(10);
    }
  });

  it('has 50 main chapter stages across 10 chapters, endless tower stages, world boss, bonds, quests, and adventures', () => {
    expect(CHAPTER_STAGES).toHaveLength(50);
    const chapters = new Set(CHAPTER_STAGES.map((s) => s.chapterIndex));
    expect(chapters.size).toBe(10);
    for (const stage of CHAPTER_STAGES) {
      expect(stage.enemies.length).toBeGreaterThan(0);
      for (const enemy of stage.enemies) {
        expect(BEAST_MAP[enemy.templateId]).toBeDefined();
      }
      expect(stage.idlePerMin.spiritStones).toBeGreaterThan(0);
      expect(stage.idlePerMin.beastExp).toBeGreaterThan(0);
    }

    const floor1 = getTowerStage(1);
    const floor20 = getTowerStage(20);
    expect(floor1.enemies.length).toBeGreaterThan(0);
    expect(floor20.enemies[0].level).toBeGreaterThan(floor1.enemies[0].level);
    expect(floor20.rewards.jade ?? 0).toBeGreaterThanOrEqual(floor1.rewards.jade ?? 0);

    const bossStage = getWorldBossStage();
    expect(bossStage.isBoss).toBe(true);
    expect(bossStage.enemies.length).toBeGreaterThan(0);
    for (const enemy of bossStage.enemies) {
      expect(BEAST_MAP[enemy.templateId]).toBeDefined();
    }

    expect(BONDS.length).toBeGreaterThanOrEqual(15);
    expect(QUESTS.length).toBeGreaterThanOrEqual(16);
    expect(ADVENTURE_EVENTS.length).toBeGreaterThanOrEqual(10);
  });
});

describe('Stats, Bonds & Team Power Engine', () => {
  it('computes scaling beast stats across level, stars, evolution, devour bonus, codex, and bonds', () => {
    const base = makeBeast('kunpeng', { level: 1, stars: 1, evolution: 0, devourBonusPct: 0 });
    const leveled = makeBeast('kunpeng', { level: 20, stars: 3, evolution: 2, devourBonusPct: 12 });

    const sBase = computeBeastStats(base, 0);
    const sCodex = computeBeastStats(base, 10);
    const sLeveled = computeBeastStats(leveled, 10);

    expect(sCodex.maxHp).toBeGreaterThan(sBase.maxHp);
    expect(sCodex.atk).toBeGreaterThan(sBase.atk);
    expect(sLeveled.maxHp).toBeGreaterThan(sCodex.maxHp);
    expect(sLeveled.atk).toBeGreaterThan(sCodex.atk);
    expect(sLeveled.power).toBeGreaterThan(sCodex.power);
  });

  it('activates faction resonance and legendary synergy bonds and raises team power', () => {
    const fourSaints = [
      makeBeast('qinglong'),
      makeBeast('zhuque'),
      makeBeast('baihu'),
      makeBeast('xuanwu'),
    ];
    const bonds = getActiveBonds(fourSaints);
    expect(bonds.some((b) => b.id === 'bond_sixiang')).toBe(true);

    const sihaiTrio = [
      makeBeast('kunpeng'),
      makeBeast('xiangliu'),
      makeBeast('jingwei'),
    ];
    const sihaiBonds = getActiveBonds(sihaiTrio);
    expect(sihaiBonds.some((b) => b.id === 'bond_faction_sihai')).toBe(true);
    expect(sihaiBonds.some((b) => b.id === 'bond_cangming_yuanshou')).toBe(true);

    const sumWithoutBonds = sihaiTrio.reduce(
      (sum, b) => sum + computeBeastStats(b, 3).power,
      0,
    );
    const powerWithBonds = computeTeamPower(sihaiTrio, 3);
    expect(powerWithBonds).toBeGreaterThan(sumWithoutBonds);
    expect(computeTeamPower([], 0)).toBe(0);
  });

  it('provides monotonically increasing level and star-up costs', () => {
    expect(getExpCostForLevel(10)).toBeGreaterThan(getExpCostForLevel(1));
    expect(getStoneCostForLevel(10)).toBeGreaterThan(getStoneCostForLevel(1));
    expect(getStarUpCost(3).stones).toBeGreaterThan(getStarUpCost(1).stones);
    expect(getStarUpCost(2).sameTemplateNeeded).toBe(1);
  });
});

describe('Battle Simulation Engine', () => {
  it('is strictly deterministic for identical inputs and seed', () => {
    const allies = [
      makeBeast('qinglong', { uid: 'a1', level: 15, stars: 2 }),
      makeBeast('baize', { uid: 'a2', level: 15, stars: 2 }),
      makeBeast('jiuweihu', { uid: 'a3', level: 15, stars: 2 }),
    ];
    const stage = CHAPTER_STAGES[2];

    const snap1 = simulateBattle(allies, stage, 5, 424242);
    const snap2 = simulateBattle(allies, stage, 5, 424242);

    expect(snap1).toEqual(snap2);
    expect(snap1.events.length).toBeGreaterThan(0);
    expect(snap1.events[0].type).toBe('round_start');
    const lastEvent = snap1.events[snap1.events.length - 1];
    expect(lastEvent.type).toBe('battle_end');
    if (lastEvent.type === 'battle_end') {
      expect(lastEvent.winner).toBe(snap1.winner);
      expect(lastEvent.totalDamageDealt).toBe(snap1.totalDamageDealt);
    }
  });

  it('applies faction advantage, casts rage ultimates, and triggers DoTs/heals/shields', () => {
    // Verify FACTION_ADVANTAGE restraint (sihai -> bahuang) triggers isAdvantage
    const sihaiBeast = BEASTS.find((b) => b.faction === 'sihai')!;
    const bahuangBeast = BEASTS.find((b) => b.faction === 'bahuang')!;
    expect(FACTION_ADVANTAGE[sihaiBeast.faction]).toBe(bahuangBeast.faction);

    const advStage: ChapterStage = {
      id: 'test_adv',
      chapterIndex: 1,
      chapterName: '测试章',
      stageIndex: 1,
      name: '克制测试',
      isBoss: false,
      backdrop: 'nanshan',
      enemies: [
        { templateId: bahuangBeast.id, level: 25, stars: 2, evolution: 1, slotIndex: 0, statScale: 2 },
        { templateId: 'taotie', level: 25, stars: 2, evolution: 1, slotIndex: 1, statScale: 2 },
      ],
      rewards: { spiritStones: 100, beastExp: 100 },
      idlePerMin: { spiritStones: 10, beastExp: 10 },
    };

    // Team with shield (xuanwu), heal (baize), burn (zhuque), poison (xiangliu), sihai attacker (kunpeng)
    const team = [
      makeBeast('xuanwu', { uid: 't1', level: 25, stars: 2, evolution: 1 }),
      makeBeast('kunpeng', { uid: 't2', level: 25, stars: 2, evolution: 1 }),
      makeBeast('baize', { uid: 't3', level: 25, stars: 2, evolution: 1 }),
      makeBeast('zhuque', { uid: 't4', level: 25, stars: 2, evolution: 1 }),
      makeBeast('xiangliu', { uid: 't5', level: 25, stars: 2, evolution: 1 }),
    ];

    const snap = simulateBattle(team, advStage, 10, 777);

    const actions = snap.events.filter((e) => e.type === 'action');
    const ultimates = actions.filter((e) => e.type === 'action' && e.isUltimate);
    const damages = snap.events.filter((e) => e.type === 'damage');
    const advHits = damages.filter((e) => e.type === 'damage' && e.isAdvantage);
    const shields = snap.events.filter((e) => e.type === 'shield');
    const heals = snap.events.filter((e) => e.type === 'heal');
    const dots = snap.events.filter((e) => e.type === 'dot_tick');

    expect(actions.length).toBeGreaterThan(5);
    expect(ultimates.length).toBeGreaterThan(0);
    expect(advHits.length).toBeGreaterThan(0);
    expect(shields.length).toBeGreaterThan(0);
    expect(heals.length).toBeGreaterThan(0);
    expect(dots.length).toBeGreaterThan(0);
    expect(snap.totalRounds).toBeGreaterThanOrEqual(1);
    expect(snap.totalRounds).toBeLessThanOrEqual(15);
  });
});

describe('Gacha, Devour Evolution & Rebirth Refund Engine', () => {
  it('guarantees at least one SR+ in a 10-pull even with minimum RNG rolls', () => {
    const { results, nextPity } = rollSummon(10, 0, () => 0.001);
    expect(results).toHaveLength(10);
    const hasSrPlus = results.some((r) => r.rarity !== 'R');
    expect(hasSrPlus).toBe(true);
    expect(nextPity).toBe(10);
  });

  it('triggers 50-pull UR/SP pity guarantee and resets pity counter to 0', () => {
    const { results, nextPity } = rollSummon(1, 49, () => 0.001);
    expect(results).toHaveLength(1);
    expect(['UR', 'SP']).toContain(results[0].rarity);
    expect(results[0].isNewPity).toBe(true);
    expect(nextPity).toBe(0);
  });

  it('progresses evolution stages 0 -> 1 -> 2 -> 3 via devour and accumulates bonus & exp', () => {
    let target = makeBeast('yinglong', { level: 1, evolution: 0, devourCount: 0 });
    const fodder = (n: number) =>
      Array.from({ length: n }, (_, i) =>
        makeBeast('fuzhu', { uid: `f_${i}`, level: 1, stars: 1, evolution: 0 }),
      );

    // 2 fodder -> evolution 1
    const res1 = calculateDevourResult(target, fodder(2));
    expect(res1.evolved).toBe(true);
    expect(res1.newEvolution).toBe(1);
    expect(res1.expGained).toBeGreaterThan(0);
    expect(res1.bonusGainedPct).toBeGreaterThan(0);
    expect(res1.updated.level).toBeGreaterThan(1);

    // +3 fodder (total 5) -> evolution 2
    target = res1.updated;
    const res2 = calculateDevourResult(target, fodder(3));
    expect(res2.evolved).toBe(true);
    expect(res2.newEvolution).toBe(2);

    // +5 fodder (total 10) -> evolution 3
    target = res2.updated;
    const res3 = calculateDevourResult(target, fodder(5));
    expect(res3.evolved).toBe(true);
    expect(res3.newEvolution).toBe(3);
    expect(res3.updated.devourCount).toBe(10);
  });

  it('refunds 100% of spirit stones and exp invested in leveling upon rebirth', () => {
    const targetLevel = 12;
    const leftoverExp = 45;
    let expectedStones = 0;
    let expectedExp = leftoverExp;
    for (let lv = 1; lv < targetLevel; lv++) {
      expectedStones += getStoneCostForLevel(lv);
      expectedExp += getExpCostForLevel(lv);
    }

    const beast = makeBeast('baihu', { level: targetLevel, exp: leftoverExp });
    const refund = calculateRebirthRefund(beast);
    expect(refund.spiritStones).toBe(expectedStones);
    expect(refund.beastExp).toBe(expectedExp);
  });
});

describe('Headless Safety (Audio & Canvas Portraits)', () => {
  it('safely executes guofengAudio and renderBeastPortraitDataUrl in Node without DOM/WebAudio', () => {
    expect(() => {
      guofengAudio.unlock();
      guofengAudio.setSettings({ bgmEnabled: true, sfxEnabled: true, volume: 0.5 });
      guofengAudio.startBgm('home');
      guofengAudio.playClick();
      guofengAudio.playSummonReveal('UR');
      guofengAudio.playSkill('fire', true);
      guofengAudio.playVictory();
      guofengAudio.stopBgm();
    }).not.toThrow();

    const stages: EvolutionStage[] = [0, 1, 2, 3];
    for (const evo of stages) {
      const url = renderBeastPortraitDataUrl(BEASTS[0], evo, 96);
      expect(typeof url).toBe('string');
    }
  });
});

describe('Taigu Artifacts & Roguelike Secret Realm (Round 3)', () => {
  it('validates all 8 ARTIFACTS, 12 RELICS, and getSecretRealmStage', () => {
    expect(ARTIFACTS).toHaveLength(8);
    const artifactIds = new Set<string>();
    for (const art of ARTIFACTS) {
      expect(artifactIds.has(art.id)).toBe(false);
      artifactIds.add(art.id);
      expect(ARTIFACT_MAP[art.id]).toBe(art);
      expect(art.name.length).toBeGreaterThan(0);
      expect(art.effectBaseValue).toBeGreaterThan(0);
      expect(art.effectPerLevel).toBeGreaterThan(0);
    }

    expect(RELICS).toHaveLength(12);
    const relicIds = new Set<string>();
    for (const relic of RELICS) {
      expect(relicIds.has(relic.id)).toBe(false);
      relicIds.add(relic.id);
      expect(RELIC_MAP[relic.id]).toBe(relic);
      expect(relic.name.length).toBeGreaterThan(0);
      expect(Object.keys(relic.bonus).length).toBeGreaterThan(0);
    }

    for (const [layer, kind] of [
      [0, 'battle'],
      [1, 'elite'],
      [2, 'boss'],
    ] as const) {
      const stage = getSecretRealmStage(layer, kind, 12345);
      expect(stage.enemies.length).toBeGreaterThan(0);
      for (const enemy of stage.enemies) {
        expect(BEAST_MAP[enemy.templateId]).toBeDefined();
      }
      expect(stage.isBoss).toBe(kind === 'boss');
    }
  });

  it('applies artifact and relic stat boosts and battle start shield/rage effects', () => {
    const allies = [
      makeBeast('qinglong', { uid: 'a1', level: 15, stars: 2 }),
      makeBeast('baihu', { uid: 'a2', level: 15, stars: 2 }),
    ];
    const stage = getSecretRealmStage(0, 'battle', 999);

    const donghuang = { def: ARTIFACT_MAP.donghuangzhong, level: 2 };
    const fuxiqin = { def: ARTIFACT_MAP.fuxiqin, level: 2 };
    const relics = [RELIC_MAP.relic_qingqiu_orb, RELIC_MAP.relic_dijiang_bell];

    const basePower = computeTeamPower(allies, 5);
    const boostedPower = computeTeamPower(allies, 5, donghuang, relics);
    expect(boostedPower).toBeGreaterThan(basePower);

    const noArtSnap = simulateBattle(allies, stage, 5, 101);
    const shieldSnap = simulateBattle(allies, stage, 5, 101, {
      equippedArtifact: donghuang,
    });
    const round1AllyShields = shieldSnap.events.filter(
      (e) =>
        e.type === 'shield' &&
        e.round === 1 &&
        e.targetUid.startsWith('ally_') &&
        e.sourceUid === shieldSnap.initialAllies[0].uid,
    );
    const noArtRound1AllyShields = noArtSnap.events.filter(
      (e) => e.type === 'shield' && e.round === 1 && e.targetUid.startsWith('ally_'),
    );
    expect(round1AllyShields.length).toBeGreaterThanOrEqual(allies.length);
    expect(round1AllyShields.length).toBeGreaterThan(noArtRound1AllyShields.length);

    const rageSnap = simulateBattle(allies, stage, 5, 101, {
      equippedArtifact: fuxiqin,
      realmRelics: [RELIC_MAP.relic_dijiang_bell],
    });
    expect(rageSnap.initialAllies[0].rage).toBeGreaterThan(
      noArtSnap.initialAllies[0].rage,
    );
  });

  it('generates 5-layer Secret Realm map and rolls distinct relic choices', () => {
    const run = generateSecretRealmMap(2026, 3, 'hard');
    expect(run.seed).toBe(2026);
    expect(run.clearsTotal).toBe(3);
    expect(run.difficulty).toBe('hard');
    expect(run.nodes).toHaveLength(12);

    const layer0 = run.nodes.filter((n) => n.layer === 0);
    const layer1 = run.nodes.filter((n) => n.layer === 1);
    const layer2 = run.nodes.filter((n) => n.layer === 2);
    const layer3 = run.nodes.filter((n) => n.layer === 3);
    const layer4 = run.nodes.filter((n) => n.layer === 4);

    expect(layer0).toHaveLength(2);
    expect(layer0.every((n) => n.unlocked && !n.completed)).toBe(true);
    expect(layer1).toHaveLength(3);
    expect(layer1.some((n) => n.kind === 'merchant')).toBe(true);
    expect(layer1.every((n) => !n.unlocked && !n.completed)).toBe(true);
    expect(layer2).toHaveLength(3);
    expect(layer3).toHaveLength(3);
    expect(layer4).toHaveLength(1);
    expect(layer4[0].kind).toBe('boss');
    expect(layer4[0].unlocked).toBe(false);

    const owned = [RELICS[0].id, RELICS[1].id];
    const choices = rollRelicChoices(owned, 3, () => 0.42);
    expect(choices).toHaveLength(3);
    expect(new Set(choices).size).toBe(3);
    for (const id of choices) {
      expect(RELIC_MAP[id]).toBeDefined();
      expect(owned).not.toContain(id);
    }
  });
});

describe('7-Day Check-In, Save Portability & 200-Battle Balance (Round 4)', () => {
  it('handles 7-day check-in progression and blocks duplicate same-day claims', () => {
    let state = createInitialState(1700000000000);
    expect(state.checkInDaysClaimed).toBe(0);

    const day1 = claimDailyCheckInAction(state, '2026-01-01');
    expect(day1).not.toBeNull();
    expect(day1!.day).toBe(1);
    expect(day1!.nextState.spiritStones).toBe(state.spiritStones + 1000);
    expect(day1!.nextState.eggs).toBe(state.eggs + 5);

    // Same-day duplicate claim blocked
    expect(claimDailyCheckInAction(day1!.nextState, '2026-01-01')).toBeNull();

    state = day1!.nextState;
    for (let d = 2; d <= 7; d++) {
      const res = claimDailyCheckInAction(state, `2026-01-0${d}`);
      expect(res).not.toBeNull();
      expect(res!.day).toBe(d);
      state = res!.nextState;
    }
    expect(state.checkInDaysClaimed).toBe(7);
    expect(claimDailyCheckInAction(state, '2026-01-08')).toBeNull();
  });

  it('exports and imports save codes cleanly and rejects invalid inputs', () => {
    const original = createInitialState(1700000000000);
    const modified = {
      ...original,
      spiritStones: 98765,
      checkInDaysClaimed: 3,
      lastCheckInDate: '2026-02-03',
    };

    const code = exportSaveCodeAction(modified);
    expect(typeof code).toBe('string');
    expect(code.length).toBeGreaterThan(20);

    const imported = importSaveCodeAction(code);
    expect(imported).not.toBeNull();
    expect(imported!.spiritStones).toBe(98765);
    expect(imported!.checkInDaysClaimed).toBe(3);
    expect(imported!.lastCheckInDate).toBe('2026-02-03');
    expect(imported!.beasts).toHaveLength(original.beasts.length);

    expect(importSaveCodeAction('')).toBeNull();
    expect(importSaveCodeAction('not-valid-base64!!!')).toBeNull();
    expect(importSaveCodeAction(btoa('{"foo":1}'))).toBeNull();
  });

  it('passes 200-battle automated combat balance test across 32 beasts, 50 stages, 8 artifacts & 12 relics', () => {
    for (let i = 0; i < 200; i++) {
      const stage = CHAPTER_STAGES[i % CHAPTER_STAGES.length];
      const teamSize = 3 + (i % 3); // 3 to 5 beasts
      const level = 5 + (i % 45);
      const stars = 1 + (i % 4);
      const evo = (i % 4) as EvolutionStage;
      const team: OwnedBeast[] = Array.from({ length: teamSize }, (_, slot) => {
        const tpl = BEASTS[(i * 7 + slot * 5) % BEASTS.length];
        return makeBeast(tpl.id, {
          uid: `bal_${i}_${slot}`,
          level,
          stars,
          evolution: evo,
        });
      });

      const artifactDef = ARTIFACTS[i % ARTIFACTS.length];
      const relic1 = RELICS[i % RELICS.length];
      const relic2 = RELICS[(i + 5) % RELICS.length];

      const snap = simulateBattle(team, stage, 16, 1000 + i, {
        equippedArtifact: { def: artifactDef, level: 1 + (i % 5) },
        realmRelics: i % 2 === 0 ? [relic1, relic2] : undefined,
      });

      expect(['ally', 'enemy']).toContain(snap.winner);
      expect(Number.isFinite(snap.totalDamageDealt)).toBe(true);
      expect(snap.totalDamageDealt).toBeGreaterThanOrEqual(0);
      expect(snap.totalRounds).toBeGreaterThanOrEqual(1);
      expect(snap.totalRounds).toBeLessThanOrEqual(15);

      for (const u of [...snap.initialAllies, ...snap.initialEnemies]) {
        expect(Number.isFinite(u.maxHp) && u.maxHp > 0).toBe(true);
        expect(Number.isFinite(u.atk) && u.atk > 0).toBe(true);
        expect(Number.isFinite(u.def) && u.def >= 0).toBe(true);
      }

      for (const ev of snap.events) {
        if (ev.type === 'damage' || ev.type === 'heal' || ev.type === 'shield' || ev.type === 'dot_tick') {
          expect(Number.isFinite(ev.amount) && ev.amount >= 0).toBe(true);
        }
      }

      const endEvent = snap.events[snap.events.length - 1];
      expect(endEvent.type).toBe('battle_end');
      if (endEvent.type === 'battle_end') {
        expect(endEvent.winner).toBe(snap.winner);
      }
    }

    // Verify clear progression scaling: strong team beats stage 1, Lv1 team loses stage 50
    const strongTeam = [
      makeBeast('donghuangtaiyi', { uid: 's1', level: 30, stars: 4, evolution: 2 }),
      makeBeast('nuwa', { uid: 's2', level: 30, stars: 4, evolution: 2 }),
      makeBeast('zhurong', { uid: 's3', level: 30, stars: 4, evolution: 2 }),
    ];
    expect(simulateBattle(strongTeam, CHAPTER_STAGES[0], 20, 7).winner).toBe('ally');

    const weakTeam = [
      makeBeast('fuzhu', { uid: 'w1', level: 1, stars: 1, evolution: 0 }),
      makeBeast('jingwei', { uid: 'w2', level: 1, stars: 1, evolution: 0 }),
    ];
    expect(simulateBattle(weakTeam, CHAPTER_STAGES[49], 0, 7).winner).toBe('enemy');
  });
});

describe('Taigu Battle Stances, Stage Sweep & Fast Idle (Round 5)', () => {
  it('validates all 4 STANCES and applies front/back/team modifiers in stats and battle', () => {
    expect(STANCES).toHaveLength(4);
    for (const id of ['bagua', 'fengshi', 'heyi', 'jiugong'] as const) {
      expect(STANCE_MAP[id]).toBeDefined();
      expect(STANCE_MAP[id].name.length).toBeGreaterThan(0);
    }

    const frontUnit = makeBeast('xuanwu', { uid: 'f1', level: 15, stars: 2 });
    const backUnit = makeBeast('zhuque', { uid: 'b1', level: 15, stars: 2 });

    // Fengshi grants +12% DEF to front (slot 0) and +12% ATK to back (slot 2)
    const baseFront = computeBeastStats(frontUnit, 5, [], null, undefined, null, 0);
    const fengshiFront = computeBeastStats(frontUnit, 5, [], null, undefined, STANCE_MAP.fengshi, 0);
    expect(fengshiFront.def).toBeGreaterThan(baseFront.def);

    const baseBack = computeBeastStats(backUnit, 5, [], null, undefined, null, 2);
    const fengshiBack = computeBeastStats(backUnit, 5, [], null, undefined, STANCE_MAP.fengshi, 2);
    expect(fengshiBack.atk).toBeGreaterThan(baseBack.atk);

    // Heyi grants +12 SPD & +6% CRIT
    const heyiTeamPower = computeTeamPower([frontUnit, backUnit], 5, null, undefined, STANCE_MAP.heyi);
    const noStancePower = computeTeamPower([frontUnit, backUnit], 5);
    expect(heyiTeamPower).toBeGreaterThan(noStancePower);

    // Battle simulation with Jiugong (+15 startRage) and Heyi (+12 spd, +6% crit)
    const stage = CHAPTER_STAGES[0];
    const noStanceSnap = simulateBattle([frontUnit, backUnit], stage, 5, 321);
    const jiugongSnap = simulateBattle([frontUnit, backUnit], stage, 5, 321, {
      stance: STANCE_MAP.jiugong,
    });
    const heyiSnap = simulateBattle([frontUnit, backUnit], stage, 5, 321, {
      stance: STANCE_MAP.heyi,
    });

    expect(jiugongSnap.initialAllies[0].rage).toBe(noStanceSnap.initialAllies[0].rage + 15);
    expect(heyiSnap.initialAllies[0].spd).toBe(noStanceSnap.initialAllies[0].spd + 12);
    expect(heyiSnap.initialAllies[0].crit).toBeGreaterThan(noStanceSnap.initialAllies[0].crit);
  });

  it('supports stance switching, cleared-stage sweep, and free + paid fast idle', () => {
    let state = createInitialState(1700000000000);
    state = setFormationStanceAction(state, 'heyi');
    expect(state.stanceId).toBe('heyi');

    const stage1 = CHAPTER_STAGES[0];
    // Uncleared stage cannot be swept
    expect(sweepStageAction(state, stage1.id)).toBeNull();

    // Once cleared, sweep grants stage spiritStones & beastExp
    state = { ...state, clearedStageIds: [stage1.id] };
    const sweepRes = sweepStageAction(state, stage1.id);
    expect(sweepRes).not.toBeNull();
    expect(sweepRes!.spiritStones).toBe(stage1.rewards.spiritStones);
    expect(sweepRes!.beastExp).toBe(stage1.rewards.beastExp);
    expect(sweepRes!.nextState.totalBattlesWon).toBe(state.totalBattlesWon + 1);

    // Fast idle: first use free (costJade=0), second costs 50 jade
    const fast1 = claimFastIdleAction(state);
    expect(fast1).not.toBeNull();
    expect(fast1!.costJade).toBe(0);
    expect(fast1!.spiritStones).toBe(stage1.idlePerMin.spiritStones * 120);
    expect(fast1!.beastExp).toBe(stage1.idlePerMin.beastExp * 120);

    const fast2 = claimFastIdleAction(fast1!.nextState);
    expect(fast2).not.toBeNull();
    expect(fast2!.costJade).toBe(50);
    expect(fast2!.nextState.jade).toBe(fast1!.nextState.jade - 50);

    // Insufficient jade blocks second fast idle
    expect(claimFastIdleAction({ ...fast1!.nextState, jade: 10 })).toBeNull();

    // New Round 5 audio SFX methods are safe in headless mode
    expect(() => {
      guofengAudio.playStanceSwitch();
      guofengAudio.playSweep();
    }).not.toThrow();
  });
});

describe('Leader Swap, Batch Quest Claim & Lore Consistency (Round 6)', () => {
  it('swaps leader cleanly into formation[0] via setLeaderBeastAction', () => {
    const state = createInitialState(1700000000000);
    const initialSlot0 = state.formation[0];
    const initialSlot2 = state.formation[2];
    expect(initialSlot0).toBeTruthy();
    expect(initialSlot2).toBeTruthy();

    // Swapping an already-deployed beast in slot 2 puts it in slot 0 and moves slot 0 to slot 2
    const swapped = setLeaderBeastAction(state, initialSlot2!);
    expect(swapped.formation[0]).toBe(initialSlot2);
    expect(swapped.formation[2]).toBe(initialSlot0);

    // Setting an undeployed beast replaces slot 0 without duplicating UIDs
    const extraBeast = makeBeast('kunpeng', { uid: 'extra_kunpeng' });
    const withExtra = { ...state, beasts: [...state.beasts, extraBeast] };
    const leaderAssigned = setLeaderBeastAction(withExtra, 'extra_kunpeng');
    expect(leaderAssigned.formation[0]).toBe('extra_kunpeng');
    const nonNullSlots = leaderAssigned.formation.filter(Boolean);
    expect(new Set(nonNullSlots).size).toBe(nonNullSlots.length);
  });

  it('claims all eligible quests in one batch and sums rewards via claimAllQuestsAction', () => {
    const base = createInitialState(1700000000000);
    // Nothing completed initially
    const noneRes = claimAllQuestsAction(base);
    expect(noneRes.count).toBe(0);

    const readyState = {
      ...base,
      totalSummons: 10,
      totalBattlesWon: 1,
      totalDevours: 1,
    };
    const res = claimAllQuestsAction(readyState);
    expect(res.count).toBeGreaterThanOrEqual(4);

    // Verify exact sum against QUESTS for newly claimed IDs
    const newlyClaimed = res.nextState.claimedQuestIds;
    const expectedStones = newlyClaimed.reduce(
      (sum, id) => sum + (QUESTS.find((q) => q.id === id)?.rewards.spiritStones ?? 0),
      0,
    );
    const expectedJade = newlyClaimed.reduce(
      (sum, id) => sum + (QUESTS.find((q) => q.id === id)?.rewards.jade ?? 0),
      0,
    );
    const expectedEggs = newlyClaimed.reduce(
      (sum, id) => sum + (QUESTS.find((q) => q.id === id)?.rewards.eggs ?? 0),
      0,
    );
    const expectedExp = newlyClaimed.reduce(
      (sum, id) => sum + (QUESTS.find((q) => q.id === id)?.rewards.beastExp ?? 0),
      0,
    );

    expect(res.nextState.spiritStones).toBe(readyState.spiritStones + expectedStones);
    expect(res.nextState.jade).toBe(readyState.jade + expectedJade);
    expect(res.nextState.eggs).toBe(readyState.eggs + expectedEggs);
    expect(res.nextState.beastExpPool).toBe(readyState.beastExpPool + expectedExp);

    // Second batch claim has 0 remaining
    expect(claimAllQuestsAction(res.nextState).count).toBe(0);

    expect(() => guofengAudio.playQuestClaimAll()).not.toThrow();
  });

  it('ensures all 32 beasts, 96 skills, and 50 stages have non-empty Chinese text', () => {
    const hasChinese = (str: string) => /[\u4e00-\u9fff]/.test(str);
    expect(SKILLS).toHaveLength(96);
    for (const s of SKILLS) {
      expect(hasChinese(s.name)).toBe(true);
      expect(hasChinese(s.description)).toBe(true);
    }
    for (const b of BEASTS) {
      expect(hasChinese(b.name)).toBe(true);
      expect(hasChinese(b.loreOriginal)).toBe(true);
      expect(hasChinese(b.loreModern)).toBe(true);
    }
    for (const st of CHAPTER_STAGES) {
      expect(hasChinese(st.chapterName)).toBe(true);
      expect(hasChinese(st.name)).toBe(true);
      expect(st.rewards.spiritStones).toBeGreaterThan(0);
      expect(st.rewards.beastExp).toBeGreaterThan(0);
    }
  });
});

describe('Beast Visual Skins & Rotating World Boss Tiers (Round 7)', () => {
  it('cycles beast skin classic -> gilded -> ink -> classic and handles unknown UID', () => {
    let state = createInitialState(1700000000000);
    const uid = state.beasts[0].uid;
    expect(cycleBeastSkinAction(state, 'nonexistent_uid')).toBeNull();

    const r1 = cycleBeastSkinAction(state, uid);
    expect(r1?.nextSkin).toBe('gilded');
    state = r1!.nextState;
    expect(state.beasts[0].skin).toBe('gilded');

    const r2 = cycleBeastSkinAction(state, uid);
    expect(r2?.nextSkin).toBe('ink');
    state = r2!.nextState;
    expect(state.beasts[0].skin).toBe('ink');

    const r3 = cycleBeastSkinAction(state, uid);
    expect(r3?.nextSkin).toBe('classic');
    state = r3!.nextState;
    expect(state.beasts[0].skin).toBe('classic');

    expect(() => {
      guofengAudio.playSkinShift();
      for (const skin of ['classic', 'gilded', 'ink'] as const) {
        renderBeastPortraitDataUrl(BEASTS[0], 2, 128, skin);
      }
    }).not.toThrow();
  });

  it('propagates beast.skin onto BattleUnitState.skin in simulateBattle', () => {
    const allies = [
      makeBeast('qinglong', { uid: 'a1', level: 15, skin: 'gilded' }),
      makeBeast('baihu', { uid: 'a2', level: 15, skin: 'ink' }),
      makeBeast('xuanwu', { uid: 'a3', level: 15 }),
    ];
    const snap = simulateBattle(allies, CHAPTER_STAGES[0], 5, 888);
    expect(snap.initialAllies[0].skin).toBe('gilded');
    expect(snap.initialAllies[1].skin).toBe('ink');
    expect(snap.initialAllies[2].skin).toBeUndefined();
  });

  it('validates WORLD_BOSS_TIERS monotonicity and 5 rotating getWorldBossStage bosses', () => {
    expect(WORLD_BOSS_TIERS).toHaveLength(5);
    for (let i = 1; i < WORLD_BOSS_TIERS.length; i++) {
      expect(WORLD_BOSS_TIERS[i].minDamage).toBeGreaterThan(
        WORLD_BOSS_TIERS[i - 1].minDamage,
      );
      expect(WORLD_BOSS_TIERS[i].jade).toBeGreaterThan(
        WORLD_BOSS_TIERS[i - 1].jade,
      );
      expect(WORLD_BOSS_TIERS[i].essence).toBeGreaterThan(
        WORLD_BOSS_TIERS[i - 1].essence,
      );
    }

    const bossIds = new Set<string>();
    for (let day = 0; day < 5; day++) {
      const stage = getWorldBossStage(day);
      expect(stage.isBoss).toBe(true);
      expect(stage.enemies.length).toBeGreaterThanOrEqual(3);
      for (const e of stage.enemies) {
        expect(BEAST_MAP[e.templateId]).toBeDefined();
      }
      bossIds.add(stage.id);
    }
    expect(bossIds.size).toBe(5);
  });

  it('validates 12 ADVENTURE_EVENTS and playLevelUp headless safety (Round 8)', () => {
    expect(ADVENTURE_EVENTS).toHaveLength(12);
    for (const adv of ADVENTURE_EVENTS) {
      expect(adv.title.length).toBeGreaterThan(0);
      expect(adv.choices.length).toBeGreaterThanOrEqual(2);
    }
    expect(() => guofengAudio.playLevelUp()).not.toThrow();
  });
});

describe('Taigu Combo Ultimates (Round 9)', () => {
  it('validates all 8 COMBO_ULTS and getActiveCombos matching', () => {
    expect(COMBO_ULTS).toHaveLength(8);
    const ids = new Set<string>();
    for (const combo of COMBO_ULTS) {
      expect(ids.has(combo.id)).toBe(false);
      ids.add(combo.id);
      expect(COMBO_ULT_MAP[combo.id]).toBe(combo);
      expect(combo.requiredBeastIds.length).toBeGreaterThanOrEqual(2);
      for (const bId of combo.requiredBeastIds) {
        expect(BEAST_MAP[bId]).toBeDefined();
      }
      expect(combo.multiplier).toBeGreaterThan(1);
      expect(combo.name.length).toBeGreaterThan(0);
    }

    // Partial pair does not activate
    expect(getActiveCombos([makeBeast('xuanwu')])).toHaveLength(0);

    // Starter pair xuanwu + baihu activates combo_xuanhu
    const starterCombos = getActiveCombos([
      makeBeast('xuanwu'),
      makeBeast('baihu'),
      makeBeast('jingwei'),
    ]);
    expect(starterCombos.map((c) => c.id)).toContain('combo_xuanhu');

    // Dual pairs activate multiple combos
    const multi = getActiveCombos([
      makeBeast('xuanwu'),
      makeBeast('baihu'),
      makeBeast('qinglong'),
      makeBeast('zhuque'),
    ]);
    expect(multi.map((c) => c.id)).toEqual(
      expect.arrayContaining(['combo_xuanhu', 'combo_sixiang']),
    );
  });

  it('triggers combo_ult in simulateBattle for starter xuanwu + baihu and safely plays SFX', () => {
    const allies = [
      makeBeast('xuanwu', { uid: 'a1', level: 20, stars: 2, evolution: 1 }),
      makeBeast('baihu', { uid: 'a2', level: 20, stars: 2, evolution: 1 }),
      makeBeast('jingwei', { uid: 'a3', level: 20, stars: 2, evolution: 1 }),
    ];
    // Tanky multi-enemy stage so battle lasts >= 2 rounds and fills comboGauge (40 -> 100)
    const stage: ChapterStage = {
      id: 'test_combo_stage',
      chapterIndex: 3,
      chapterName: '测试章',
      stageIndex: 1,
      name: '合击测试阵',
      isBoss: true,
      backdrop: 'kunlun',
      enemies: [
        { templateId: 'xuanwu', level: 22, stars: 2, evolution: 1, slotIndex: 0, statScale: 2.2 },
        { templateId: 'taowu', level: 22, stars: 2, evolution: 1, slotIndex: 1, statScale: 2.2 },
        { templateId: 'baize', level: 22, stars: 2, evolution: 1, slotIndex: 2, statScale: 2.0 },
      ],
      rewards: { spiritStones: 500, beastExp: 400 },
      idlePerMin: { spiritStones: 20, beastExp: 15 },
    };

    const snap = simulateBattle(allies, stage, 8, 2026);
    expect(snap.activeCombos).toContain('combo_xuanhu');

    const comboEvents = snap.events.filter((e) => e.type === 'combo_ult');
    expect(comboEvents.length).toBeGreaterThanOrEqual(1);
    const firstCombo = comboEvents[0];
    if (firstCombo.type === 'combo_ult') {
      expect(firstCombo.comboId).toBe('combo_xuanhu');
      expect(firstCombo.side).toBe('ally');
      expect(firstCombo.casterUids.length).toBe(2);
      expect(firstCombo.targetUids.length).toBeGreaterThan(0);
    }

    expect(() => guofengAudio.playComboUltimate()).not.toThrow();
  });
});

describe('Four-Symbol Rune System (Round 10)', () => {
  const makeRuneSet = (setId: RuneSetId, level = 1): OwnedRune[] => {
    const slots: RuneSlot[] = ['jiao', 'zhao', 'yu', 'jia'];
    return slots.map((slot, idx) => ({
      uid: `r_${setId}_${slot}_${idx}`,
      slot,
      setId,
      rarity: 'SSR',
      level,
      mainStat:
        slot === 'jiao'
          ? { atk: 60 }
          : slot === 'zhao'
            ? { crit: 0.05, atk: 28 }
            : slot === 'yu'
              ? { hp: 450, spd: 7 }
              : { def: 42, hp: 240 },
      obtainedAt: 1700000000000,
    }));
  };

  it('validates RUNE_SETS, RUNE_SLOT_META, rollRune, and 2pc/4pc getActiveRuneSetBonuses', () => {
    expect(RUNE_SETS).toHaveLength(4);
    for (const id of ['pojun', 'xuanming', 'jifeng', 'niepan'] as const) {
      expect(RUNE_SET_MAP[id]).toBeDefined();
    }
    for (const slot of ['jiao', 'zhao', 'yu', 'jia'] as const) {
      expect(RUNE_SLOT_META[slot]).toBeDefined();
    }

    const rolled = rollRune(() => 0.35, 'SR');
    expect(['SR', 'SSR', 'UR', 'SP']).toContain(rolled.rarity);
    expect(Object.keys(rolled.mainStat).length).toBeGreaterThan(0);

    const lv1 = computeRuneStatsAtLevel(rolled);
    const lv5 = computeRuneStatsAtLevel({ ...rolled, level: 5 });
    expect(lv5.hp + lv5.atk + lv5.def + lv5.spd).toBeGreaterThan(
      lv1.hp + lv1.atk + lv1.def + lv1.spd,
    );

    const twoPc = makeRuneSet('pojun').slice(0, 2);
    const b2 = getActiveRuneSetBonuses(twoPc);
    expect(b2).toHaveLength(1);
    expect(b2[0].has2pc).toBe(true);
    expect(b2[0].has4pc).toBe(false);

    const fourPc = makeRuneSet('xuanming');
    const b4 = getActiveRuneSetBonuses(fourPc);
    expect(b4).toHaveLength(1);
    expect(b4[0].has2pc).toBe(true);
    expect(b4[0].has4pc).toBe(true);
  });

  it('scales computeBeastStats and triggers 4pc xuanming/niepan/jifeng effects in simulateBattle', () => {
    const beast = makeBeast('baihu', { uid: 'b_rune', level: 20, stars: 2 });
    const jifeng4 = makeRuneSet('jifeng', 3);
    const xuanming4 = makeRuneSet('xuanming', 3);
    const niepan4 = makeRuneSet('niepan', 3);

    const baseStats = computeBeastStats(beast, 5);
    const runeStats = computeBeastStats(beast, 5, [], null, undefined, null, 0, jifeng4);
    expect(runeStats.power).toBeGreaterThan(baseStats.power);
    expect(runeStats.spd).toBeGreaterThan(baseStats.spd);

    const stage: ChapterStage = {
      id: 'test_rune_stage',
      chapterIndex: 2,
      chapterName: '测试章',
      stageIndex: 1,
      name: '符印试炼',
      isBoss: false,
      backdrop: 'kunlun',
      enemies: [
        { templateId: 'taowu', level: 22, stars: 2, evolution: 1, slotIndex: 0, statScale: 1.5 },
        { templateId: 'luwu', level: 22, stars: 2, evolution: 1, slotIndex: 1, statScale: 1.5 },
      ],
      rewards: { spiritStones: 200, beastExp: 200 },
      idlePerMin: { spiritStones: 10, beastExp: 10 },
    };

    const allyXuanming = makeBeast('xuanwu', { uid: 'a_xm', level: 20, stars: 2 });
    const allyNiepan = makeBeast('qinglong', { uid: 'a_np', level: 20, stars: 2 });
    const allyJifeng = makeBeast('zhuque', { uid: 'a_jf', level: 20, stars: 2 });

    const runes = [...xuanming4, ...niepan4, ...jifeng4];
    const equippedRunes: Record<string, Partial<Record<RuneSlot, string>>> = {
      a_xm: {
        jiao: xuanming4[0].uid,
        zhao: xuanming4[1].uid,
        yu: xuanming4[2].uid,
        jia: xuanming4[3].uid,
      },
      a_np: {
        jiao: niepan4[0].uid,
        zhao: niepan4[1].uid,
        yu: niepan4[2].uid,
        jia: niepan4[3].uid,
      },
      a_jf: {
        jiao: jifeng4[0].uid,
        zhao: jifeng4[1].uid,
        yu: jifeng4[2].uid,
        jia: jifeng4[3].uid,
      },
    };

    const noRuneSnap = simulateBattle([allyXuanming, allyNiepan, allyJifeng], stage, 5, 555);
    const runeSnap = simulateBattle([allyXuanming, allyNiepan, allyJifeng], stage, 5, 555, {
      runeData: { runes, equippedRunes },
    });

    // 4pc Jifeng grants +25 startRage
    expect(runeSnap.initialAllies[2].rage).toBe(noRuneSnap.initialAllies[2].rage + 25);

    // 4pc Xuanming grants R1 shield on ally_a_xm
    const r1XuanmingShield = runeSnap.events.filter(
      (e) => e.type === 'shield' && e.round === 1 && e.targetUid === 'ally_a_xm',
    );
    expect(r1XuanmingShield.length).toBeGreaterThanOrEqual(1);

    // 4pc Niepan emits heal events on round end when injured (put ally_a_np in slot 0 vs AoE/front attacker)
    const niepanSnap = simulateBattle([allyNiepan], stage, 5, 555, {
      runeData: { runes, equippedRunes },
    });
    const niepanHeals = niepanSnap.events.filter(
      (e) => e.type === 'heal' && e.sourceUid === 'ally_a_np' && e.targetUid === 'ally_a_np',
    );
    expect(niepanHeals.length).toBeGreaterThanOrEqual(1);

    expect(() => {
      guofengAudio.playRuneEquip();
      guofengAudio.playRuneForge();
    }).not.toThrow();
  });
});

describe('Mountain-Sea Arena & Sect Tech (Round 11)', () => {
  it('validates all 12 ARENA_RIVALS, SECT_TECH_META, and getArenaStageFromRival', () => {
    expect(ARENA_RIVALS).toHaveLength(12);
    expect(SECT_TECH_META).toHaveLength(4);

    for (let i = 0; i < ARENA_RIVALS.length; i++) {
      const rival = ARENA_RIVALS[i];
      if (i > 0) {
        expect(rival.rankTarget).toBeLessThan(ARENA_RIVALS[i - 1].rankTarget);
        expect(rival.powerHint).toBeGreaterThan(ARENA_RIVALS[i - 1].powerHint);
      }
      expect(rival.enemies.length).toBeGreaterThanOrEqual(3);
      const stage = getArenaStageFromRival(rival);
      expect(stage.enemies).toHaveLength(rival.enemies.length);
      for (const enemy of stage.enemies) {
        expect(BEAST_MAP[enemy.templateId]).toBeDefined();
      }
    }
    expect(ARENA_RIVALS[ARENA_RIVALS.length - 1].rankTarget).toBe(1);
  });

  it('applies SectTech stat and battle scaling, daily sect pray, and tech upgrades', () => {
    const beast = makeBeast('qinglong', { uid: 'st_1', level: 20, stars: 2 });
    const tech = { atkLv: 5, hpLv: 5, idleLv: 3, critLv: 4 };

    const base = computeBeastStats(beast, 5);
    const boosted = computeBeastStats(beast, 5, [], null, undefined, null, 0, undefined, tech);
    expect(boosted.atk).toBeGreaterThan(base.atk);
    expect(boosted.maxHp).toBeGreaterThan(base.maxHp);
    expect(boosted.crit).toBeGreaterThan(base.crit);
    expect(boosted.power).toBeGreaterThan(base.power);

    const teamPowerBase = computeTeamPower([beast], 5);
    const teamPowerTech = computeTeamPower([beast], 5, null, undefined, null, undefined, tech);
    expect(teamPowerTech).toBeGreaterThan(teamPowerBase);

    const arenaStage = getArenaStageFromRival(ARENA_RIVALS[0]);
    const noTechSnap = simulateBattle([beast], arenaStage, 5, 101);
    const techSnap = simulateBattle([beast], arenaStage, 5, 101, { sectTech: tech });
    expect(techSnap.initialAllies[0].atk).toBeGreaterThan(noTechSnap.initialAllies[0].atk);
    expect(techSnap.initialAllies[0].maxHp).toBeGreaterThan(noTechSnap.initialAllies[0].maxHp);
    expect(techSnap.initialAllies[0].crit).toBeGreaterThan(noTechSnap.initialAllies[0].crit);

    let state = createInitialState(1700000000000);
    const pray1 = praySectAction(state, '2026-03-01');
    expect(pray1).not.toBeNull();
    expect(pray1!.contribution).toBe(120);
    expect(pray1!.spiritStones).toBe(600);
    expect(pray1!.jade).toBe(60);
    state = pray1!.nextState;

    // Duplicate same-day pray blocked
    expect(praySectAction(state, '2026-03-01')).toBeNull();

    const upgraded = upgradeSectTechAction(state, 'atkLv');
    expect(upgraded).not.toBeNull();
    expect(upgraded!.sectTech.atkLv).toBe(1);

    expect(() => {
      guofengAudio.playArenaHorn();
      guofengAudio.playSectPray();
    }).not.toThrow();
  });
});

describe('Arena Medal Shop, SR+ Rune Guarantee & KO SFX (Round 12)', () => {
  it('guarantees SR+ rarity across 200 rollRune(..., "SR") rolls', () => {
    for (let i = 0; i < 200; i++) {
      const r = rollRune(() => ((i * 97 + 13) % 1000) / 1000, 'SR');
      expect(['SR', 'SSR', 'UR', 'SP']).toContain(r.rarity);
      expect(r.rarity).not.toBe('R');
    }
  });

  it('validates ARENA_SHOP_ITEMS, redeemArenaShopAction, and playKoImpact headless safety', () => {
    expect(ARENA_SHOP_ITEMS).toHaveLength(3);
    let state = { ...createInitialState(1700000000000), arenaMedals: 190 };

    // Insufficient medals check
    expect(redeemArenaShopAction({ ...state, arenaMedals: 10 }, 'essence')).toBeNull();
    expect(redeemArenaShopAction({ ...state, arenaMedals: 59 }, 'egg')).toBeNull();
    expect(redeemArenaShopAction({ ...state, arenaMedals: 79 }, 'rune')).toBeNull();

    // Essence (50 medals -> +100 artifactEssence)
    const rEss = redeemArenaShopAction(state, 'essence');
    expect(rEss).not.toBeNull();
    expect(rEss!.nextState.arenaMedals).toBe(140);
    expect(rEss!.nextState.artifactEssence).toBe(state.artifactEssence + 100);
    state = rEss!.nextState;

    // Egg (60 medals -> +1 egg)
    const rEgg = redeemArenaShopAction(state, 'egg');
    expect(rEgg).not.toBeNull();
    expect(rEgg!.nextState.arenaMedals).toBe(80);
    expect(rEgg!.nextState.eggs).toBe(state.eggs + 1);
    state = rEgg!.nextState;

    // SR+ Rune (80 medals -> +1 SR+ rune)
    const rRune = redeemArenaShopAction(state, 'rune');
    expect(rRune).not.toBeNull();
    expect(rRune!.nextState.arenaMedals).toBe(0);
    expect(rRune!.nextState.runes).toHaveLength(state.runes.length + 1);
    const granted = rRune!.nextState.runes[rRune!.nextState.runes.length - 1];
    expect(['SR', 'SSR', 'UR', 'SP']).toContain(granted.rarity);

    expect(() => guofengAudio.playKoImpact()).not.toThrow();
  });
});

describe('Secret Realm 2.0: 5 Layers, Difficulties & Merchant (Round 13)', () => {
  it('scales getSecretRealmStage across layers 0..4 and normal/hard/abyss difficulties', () => {
    expect(REALM_DIFFICULTY_META.hard.rewardMult).toBeGreaterThan(
      REALM_DIFFICULTY_META.normal.rewardMult,
    );
    expect(REALM_DIFFICULTY_META.abyss.rewardMult).toBeGreaterThan(
      REALM_DIFFICULTY_META.hard.rewardMult,
    );

    const stNormal = getSecretRealmStage(4, 'boss', 777, 'normal');
    const stHard = getSecretRealmStage(4, 'boss', 777, 'hard');
    const stAbyss = getSecretRealmStage(4, 'boss', 777, 'abyss');

    expect(stNormal.isBoss).toBe(true);
    expect(stHard.rewards.spiritStones).toBeGreaterThan(stNormal.rewards.spiritStones);
    expect(stAbyss.rewards.spiritStones).toBeGreaterThan(stHard.rewards.spiritStones);
    expect(stAbyss.enemies[0].statScale ?? 1).toBeGreaterThan(
      stNormal.enemies[0].statScale ?? 1,
    );

    for (const layer of [0, 1, 2, 3, 4] as const) {
      const stage = getSecretRealmStage(layer, layer === 4 ? 'boss' : 'battle', 123, 'hard');
      expect(stage.enemies.length).toBeGreaterThan(0);
      for (const e of stage.enemies) {
        expect(BEAST_MAP[e.templateId]).toBeDefined();
      }
    }
  });

  it('generates discounted merchant offers and safely plays playMerchantBuy', () => {
    const normalOffers = generateMerchantOffers('normal', () => 0.5);
    const abyssOffers = generateMerchantOffers('abyss', () => 0.5);

    expect(normalOffers).toHaveLength(3);
    expect(normalOffers.map((o) => o.kind)).toEqual(['egg', 'essence', 'rune']);
    for (let i = 0; i < 3; i++) {
      expect(abyssOffers[i].costStones).toBeLessThan(normalOffers[i].costStones);
      expect(normalOffers[i].bought).toBe(false);
    }

    expect(() => guofengAudio.playMerchantBuy()).not.toThrow();
  });
});
