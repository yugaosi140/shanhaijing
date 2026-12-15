import { describe, expect, it } from 'vitest';
import {
  ARTIFACT_MAP,
  RELICS,
  STANCE_MAP,
  WORLD_BOSS_TIERS,
  getSecretRealmStage,
  getTowerStage,
  getWorldBossStage,
} from '../src/data';
import {
  computeBeastStats,
  computeTeamPower,
  getBeastEquippedRunes,
  simulateBattle,
} from '../src/engine';
import {
  buyRealmMerchantOfferAction,
  closeRealmMerchantAction,
  createInitialState,
  pickSecretRealmRelicAction,
  redeemArenaShopAction,
  resolveBattleResultAction,
  startSecretRealmAction,
  triggerSecretRealmNodeAction,
} from '../src/state/gameActions';
import type { BattleSnapshot, OwnedBeast, OwnedRune } from '../src/types/game';

function makeDummySnapshot(
  winner: 'ally' | 'enemy',
  totalDamageDealt: number
): BattleSnapshot {
  return {
    initialAllies: [],
    initialEnemies: [],
    events: [],
    winner,
    totalRounds: 4,
    totalDamageDealt,
    backdrop: 'nanshan',
  };
}

describe('R2 Polish & All-Modes Playability Regression Suite', () => {
  it('B-11: rotates World Boss across distinct day seeds instead of locking on mount', () => {
    const daySeeds = [20260401, 20260402, 20260403, 20260404];
    const bosses = daySeeds.map((seed) => getWorldBossStage(seed));
    const uniqueNames = new Set(bosses.map((b) => b.name));
    expect(uniqueNames.size).toBeGreaterThanOrEqual(3);
    expect(bosses[0].enemies[0].templateId).not.toBe(
      bosses[1].enemies[0].templateId
    );
  });

  it('B-12: FormationPanel backup sorting parity incorporates equipped runes & sectTech', () => {
    const now = 1700000000000;
    const beastA: OwnedBeast = {
      uid: 'b_a',
      templateId: 'baihu',
      level: 20,
      exp: 0,
      stars: 2,
      evolution: 0,
      devourCount: 0,
      devourBonusPct: 0,
      obtainedAt: now,
    };
    const beastB: OwnedBeast = {
      ...beastA,
      uid: 'b_b',
    };
    const rune: OwnedRune = {
      uid: 'r_test_1',
      setId: 'xuanming',
      slot: 'jiao',
      rarity: 'UR',
      level: 8,
      mainStat: { atk: 45 },
      obtainedAt: now,
    };
    const equippedRunes = { b_b: { jiao: rune.uid } };
    const sectTech = { atkLv: 5, hpLv: 4, critLv: 3, idleLv: 2 };

    const eqA = getBeastEquippedRunes(beastA.uid, [rune], equippedRunes);
    const eqB = getBeastEquippedRunes(beastB.uid, [rune], equippedRunes);
    const powerA = computeBeastStats(
      beastA,
      10,
      undefined,
      undefined,
      undefined,
      undefined,
      undefined,
      eqA,
      sectTech
    ).power;
    const powerB = computeBeastStats(
      beastB,
      10,
      undefined,
      undefined,
      undefined,
      undefined,
      undefined,
      eqB,
      sectTech
    ).power;
    const baseNoTech = computeBeastStats(beastA, 10).power;

    expect(powerA).toBeGreaterThan(baseNoTech);
    expect(powerB).toBeGreaterThan(powerA);
  });

  it('B-13: balances Secret Realm Layer 4 Normal Boss across all 3 pools with no 5-SP shield-wall spike', () => {
    const powers = [1, 2, 3].map((seed) => {
      const st = getSecretRealmStage(4, 'boss', seed, 'normal');
      const enemies: OwnedBeast[] = st.enemies.map((e, i) => ({
        uid: `e_${i}`,
        templateId: e.templateId,
        level: e.level,
        exp: 0,
        stars: e.stars,
        evolution: e.evolution,
        devourCount: 0,
        devourBonusPct: 0,
        obtainedAt: 0,
      }));
      return Math.round(
        computeTeamPower(enemies, 0) * (st.enemies[0].statScale ?? 1)
      );
    });
    const minP = Math.min(...powers);
    const maxP = Math.max(...powers);
    expect(maxP / minP).toBeLessThan(1.25);

    // Mid-game Lv.100 2-star Evo-1 squad should be able to clear ALL 3 Normal Layer 4 seeds
    const midSquad: OwnedBeast[] = [
      'xuanwu',
      'qinglong',
      'kunpeng',
      'baihu',
      'xuanming',
    ].map((id, i) => ({
      uid: `ally_${i}`,
      templateId: id,
      level: 100,
      exp: 0,
      stars: 2,
      evolution: 1,
      devourCount: 3,
      devourBonusPct: 9,
      obtainedAt: 0,
    }));

    for (const seed of [1, 2, 3]) {
      const stage = getSecretRealmStage(4, 'boss', seed, 'normal');
      const snap = simulateBattle(midSquad, stage, 18, 12345, {
        stance: STANCE_MAP.fengshi,
        equippedArtifact: { def: ARTIFACT_MAP.donghuangzhong, level: 2 },
        realmRelics: [RELICS[0]],
      });
      expect(snap.winner).toBe('ally');
    }
  });

  it('completes full 5-layer Secret Realm playthrough including relic, merchant, spring, boss defeat retry, clear & restart', () => {
    let state = createInitialState();
    state = { ...state, spiritStones: 50000 };
    state = startSecretRealmAction(state, 'normal', 2026);
    expect(state.secretRealm?.completed).toBe(false);

    // Layer 0: Relic (node_0_1)
    const r0 = triggerSecretRealmNodeAction(state, 'node_0_1');
    expect(r0?.result.kind).toBe('relic');
    state = r0!.nextState;
    const relicChoice = state.secretRealm!.pendingRelicChoices![0];
    const afterRelic = pickSecretRealmRelicAction(state, relicChoice);
    expect(afterRelic).not.toBeNull();
    state = afterRelic!;
    expect(state.secretRealm!.relicIds).toContain(relicChoice);

    // Layer 1: Merchant (node_1_2)
    const r1 = triggerSecretRealmNodeAction(state, 'node_1_2');
    expect(r1?.result.kind).toBe('merchant');
    state = r1!.nextState;
    const prevEggs = state.eggs;
    const buy = buyRealmMerchantOfferAction(state, 'offer_egg');
    expect(buy).not.toBeNull();
    state = closeRealmMerchantAction(buy!.nextState);
    expect(state.eggs).toBe(prevEggs + 2);

    // Layer 2: Battle (node_2_0)
    const r2 = triggerSecretRealmNodeAction(state, 'node_2_0');
    expect(r2?.result.kind).toBe('battle');
    const b2 = resolveBattleResultAction(
      state,
      'realm',
      makeDummySnapshot('ally', 8000),
      r2!.result.stage!,
      'node_2_0'
    );
    state = b2.nextState;

    // Layer 3: Spring (node_3_0)
    const r3 = triggerSecretRealmNodeAction(state, 'node_3_0');
    expect(r3?.result.kind).toBe('spring');
    state = r3!.nextState;
    expect(state.secretRealm!.hpBonusPct).toBe(20);

    // Layer 4: Boss defeat once -> stays unlocked & not completed
    const r4 = triggerSecretRealmNodeAction(state, 'node_4_0');
    expect(r4?.result.kind).toBe('boss');
    const defeatBoss = resolveBattleResultAction(
      state,
      'realm',
      makeDummySnapshot('enemy', 5000),
      r4!.result.stage!,
      'node_4_0'
    );
    state = defeatBoss.nextState;
    expect(state.secretRealm!.completed).toBe(false);
    expect(state.secretRealm!.clearsTotal).toBe(0);

    // Layer 4: Boss victory -> completes run, increments clearsTotal, drops rune
    const prevRunes = state.runes.length;
    const winBoss = resolveBattleResultAction(
      state,
      'realm',
      makeDummySnapshot('ally', 25000),
      r4!.result.stage!,
      'node_4_0'
    );
    state = winBoss.nextState;
    expect(state.secretRealm!.completed).toBe(true);
    expect(state.secretRealm!.clearsTotal).toBe(1);
    expect(state.runes.length).toBe(prevRunes + 1);

    // Restart preserves clearsTotal
    state = startSecretRealmAction(state, 'hard', 2027);
    expect(state.secretRealm!.completed).toBe(false);
    expect(state.secretRealm!.clearsTotal).toBe(1);
    expect(state.secretRealm!.difficulty).toBe('hard');
  });

  it('validates Tower Floors 1..5 milestone reward and Floor 6 defeat floor-preservation', () => {
    let state = createInitialState();
    const startJade = state.jade;
    const startEggs = state.eggs;

    for (let floor = 1; floor <= 5; floor++) {
      const stage = getTowerStage(floor);
      const res = resolveBattleResultAction(
        state,
        'tower',
        makeDummySnapshot('ally', 4000),
        stage
      );
      state = res.nextState;
    }
    expect(state.towerFloor).toBe(6);
    expect(state.jade).toBeGreaterThan(startJade);
    expect(state.eggs).toBeGreaterThan(startEggs);

    // Defeat on Floor 6 must NOT alter towerFloor
    const f6Defeat = resolveBattleResultAction(
      state,
      'tower',
      makeDummySnapshot('enemy', 1500),
      getTowerStage(6)
    );
    expect(f6Defeat.nextState.towerFloor).toBe(6);
  });

  it('tracks World Boss damage tiers without double-claiming and increments daily attempts', () => {
    let state = createInitialState();
    const bossStage = getWorldBossStage(20260401);
    const tier1 = WORLD_BOSS_TIERS[0];

    const first = resolveBattleResultAction(
      state,
      'boss',
      makeDummySnapshot('enemy', tier1.minDamage + 5000),
      bossStage
    );
    state = first.nextState;
    expect(state.worldBossAttemptsToday).toBe(1);
    expect(state.worldBossBestDamage).toBe(tier1.minDamage + 5000);
    // New-record (+150) + tier1 (+40) = 190 jade
    expect(first.reward.jade).toBeGreaterThanOrEqual(150 + tier1.jade);
    expect(first.reward.artifactEssence).toBeGreaterThanOrEqual(tier1.essence);
    const jadeAfterFirst = state.jade;

    // Second run with lower damage: base participation jade (+60, no +150 new record, no tier bonus), attempts=2
    const second = resolveBattleResultAction(
      state,
      'boss',
      makeDummySnapshot('enemy', 4000),
      bossStage
    );
    expect(second.nextState.worldBossAttemptsToday).toBe(2);
    expect(second.nextState.worldBossBestDamage).toBe(tier1.minDamage + 5000);
    expect(second.reward.isNewRecord).toBe(false);
    expect(second.reward.jade).toBe(60);
    expect(second.reward.artifactEssence).toBeUndefined();
    expect(second.nextState.jade).toBe(jadeAfterFirst + 60);
  });

  it('validates Arena promotion, medal redemption, and defeat consolation medals', () => {
    let state = createInitialState();
    const dummyStage = getTowerStage(1);

    const win1 = resolveBattleResultAction(
      state,
      'arena',
      makeDummySnapshot('ally', 5000),
      dummyStage,
      'arena_r1'
    );
    state = win1.nextState;
    const win2 = resolveBattleResultAction(
      state,
      'arena',
      makeDummySnapshot('ally', 6000),
      dummyStage,
      'arena_r2'
    );
    state = win2.nextState;
    expect(state.arenaRank).toBeLessThanOrEqual(380);
    expect(state.arenaMedals).toBeGreaterThanOrEqual(70);

    const eggsBefore = state.eggs;
    const medalsBefore = state.arenaMedals;
    const redeem = redeemArenaShopAction(state, 'egg');
    expect(redeem).not.toBeNull();
    state = redeem!.nextState;
    expect(state.eggs).toBe(eggsBefore + 1);
    expect(state.arenaMedals).toBe(medalsBefore - 60);

    const rankBeforeLoss = state.arenaRank;
    const medalsBeforeLoss = state.arenaMedals;
    const loss = resolveBattleResultAction(
      state,
      'arena',
      makeDummySnapshot('enemy', 2000),
      dummyStage,
      'arena_r12'
    );
    expect(loss.nextState.arenaRank).toBe(rankBeforeLoss);
    expect(loss.nextState.arenaMedals).toBe(medalsBeforeLoss + 15);
  });
});
