import { describe, expect, it } from 'vitest';
import {
  ADVENTURE_EVENTS,
  BEASTS,
  CHAPTER_STAGES,
  QUESTS,
  getWorldBossStage,
} from '../src/data';
import { simulateBattle } from '../src/engine';
import {
  claimAdventureChoiceAction,
  claimQuestAction,
  createInitialState,
  resolveBattleResultAction,
  sanitizeLoadedState,
  sweepStageAction,
} from '../src/state/gameActions';
import type { BattleSnapshot, GameState, OwnedBeast } from '../src/types/game';

function makeSnapshot(winner: 'ally' | 'enemy', dmg: number): BattleSnapshot {
  return {
    initialAllies: [],
    initialEnemies: [],
    events: [],
    winner,
    totalRounds: 3,
    totalDamageDealt: dmg,
    backdrop: 'nanshan',
  };
}

describe('R4 Exhaustive Polish & 32-Beast Coverage Suite', () => {
  it('decouples totalWorldBossBattles from story boss sweeps while keeping totalBossBattles quest progress intact', () => {
    let state = createInitialState();
    state = {
      ...state,
      clearedStageIds: ['ch1_s1', 'ch1_s2', 'ch1_s3', 'ch1_s4', 'ch1_s5'],
      currentStageIndex: 5,
    };

    // Sweep story boss 1-5 five times
    for (let i = 0; i < 5; i++) {
      const sw = sweepStageAction(state, 'ch1_s5');
      expect(sw).not.toBeNull();
      state = sw!.nextState;
    }
    expect(state.totalBossBattles).toBe(5);
    expect(state.totalWorldBossBattles).toBe(0);

    // Fight World Boss once -> totalWorldBossBattles becomes 1, totalBossBattles becomes 6
    const wb = resolveBattleResultAction(
      state,
      'boss',
      makeSnapshot('enemy', 15000),
      getWorldBossStage(20260401)
    );
    expect(wb.nextState.totalWorldBossBattles).toBe(1);
    expect(wb.nextState.totalBossBattles).toBe(6);

    // Legacy save without totalWorldBossBattles falls back safely to worldBossAttemptsToday (not totalBossBattles!)
    const legacySanitized = sanitizeLoadedState({
      ...wb.nextState,
      totalBossBattles: 500,
      worldBossAttemptsToday: 2,
      totalWorldBossBattles: undefined,
    });
    expect(legacySanitized.totalWorldBossBattles).toBe(2);
  });

  it('completes all 12 adventure events across every choice index without errors or duplicate claims', () => {
    for (const choiceIdx of [0, 1]) {
      let state = createInitialState();
      for (const adv of ADVENTURE_EVENTS) {
        const res = claimAdventureChoiceAction(state, adv.id, choiceIdx);
        expect(res).not.toBeNull();
        state = res!.nextState;
        // Second claim of same adventure must return null
        expect(claimAdventureChoiceAction(state, adv.id, choiceIdx)).toBeNull();
      }
      expect(state.completedAdventureIds).toHaveLength(ADVENTURE_EVENTS.length);
    }
  });

  it('claims every single one of the 26 quests when maxed metrics are met and prevents duplicate claims', () => {
    const now = Date.now();
    const maxedBeasts: OwnedBeast[] = BEASTS.map((tpl, i) => ({
      uid: `q_b_${i}`,
      templateId: tpl.id,
      level: 100,
      exp: 0,
      stars: 6,
      evolution: 3,
      devourCount: 20,
      devourBonusPct: 50,
      obtainedAt: now,
    }));
    let state: GameState = {
      ...createInitialState(now),
      beasts: maxedBeasts,
      codexUnlocked: BEASTS.map((b) => b.id),
      clearedStageIds: CHAPTER_STAGES.map((s) => s.id),
      currentStageIndex: CHAPTER_STAGES.length - 1,
      towerFloor: 60,
      totalSummons: 200,
      totalDevours: 100,
      totalBattlesWon: 200,
      totalBossBattles: 100,
      totalWorldBossBattles: 30,
      worldBossBestDamage: 500_000,
    };

    for (const quest of QUESTS) {
      const res = claimQuestAction(state, quest.id);
      expect(res).not.toBeNull();
      state = res!;
      expect(claimQuestAction(state, quest.id)).toBeNull();
    }
    expect(state.claimedQuestIds).toHaveLength(QUESTS.length);
  });

  it('runs every single one of the 32 beasts through simulateBattle with zero NaN stats or event anomalies', () => {
    const now = Date.now();
    for (let i = 0; i < BEASTS.length; i += 4) {
      const batch: OwnedBeast[] = BEASTS.slice(i, i + 4).map((tpl, idx) => ({
        uid: `all32_${i}_${idx}`,
        templateId: tpl.id,
        level: 30,
        exp: 0,
        stars: 3,
        evolution: 2,
        devourCount: 5,
        devourBonusPct: 12,
        obtainedAt: now,
      }));
      const snap = simulateBattle(batch, CHAPTER_STAGES[10], 32, 1000 + i);
      expect(snap.totalRounds).toBeGreaterThanOrEqual(1);
      expect(snap.totalRounds).toBeLessThanOrEqual(15);
      expect(Number.isFinite(snap.totalDamageDealt)).toBe(true);
      expect(snap.events.length).toBeGreaterThan(0);
    }
  });
});
