import { describe, expect, it } from 'vitest';
import {
  ADVENTURE_EVENTS,
  ARTIFACTS,
  ARTIFACT_MAP,
  CHAPTER_STAGES,
  COMBO_ULTS,
  QUESTS,
  STANCE_MAP,
  getSecretRealmStage,
  getTowerStage,
} from '../src/data';
import { simulateBattle } from '../src/engine';
import {
  applyDailyResetIfNeeded,
  claimDailyCheckInAction,
  computePendingIdleRewards,
  createInitialState,
  sanitizeLoadedState,
} from '../src/state/gameActions';
import { SAVE_BACKUP_KEYS, saveRollingBackup } from '../src/state/saveManager';
import { getRedDotSummary } from '../src/state/selectors';
import type { OwnedBeast, OwnedRune } from '../src/types/game';

describe('R3 Long-Horizon Deep Audit Regression Suite', () => {
  it('L-01: steps across 7 calendar days resetting daily counters and clearing check-in red dot after Day 7', () => {
    let state = createInitialState();
    for (let day = 1; day <= 7; day++) {
      const dateStr = `2026-06-0${day}`;
      state = applyDailyResetIfNeeded(
        {
          ...state,
          fastIdleUsesToday: 3,
          worldBossAttemptsToday: 2,
          arenaWinsToday: 5,
        },
        dateStr
      );
      expect(state.lastDailyResetDate).toBe(dateStr);
      expect(state.fastIdleUsesToday).toBe(0);
      expect(state.worldBossAttemptsToday).toBe(0);
      expect(state.arenaWinsToday).toBe(0);

      const claimed = claimDailyCheckInAction(state, dateStr);
      expect(claimed).not.toBeNull();
      state = claimed!.nextState;
    }

    expect(state.checkInDaysClaimed).toBe(7);
    // Day 8: cannot claim again & red dot is false
    expect(claimDailyCheckInAction(state, '2026-06-08')).toBeNull();
    const day8Ms = new Date('2026-06-08T12:00:00').getTime();
    const redDots = getRedDotSummary(state, day8Ms);
    expect(redDots.canCheckIn).toBe(false);
  });

  it('L-02: preserves intentionally empty runes[] (no starter-rune resurrection) and strips wrong-slot equippedRunes', () => {
    const base = createInitialState();
    // 1. Modern save where player salvaged all runes -> must stay []
    const emptyRunesCleaned = sanitizeLoadedState({
      ...base,
      runes: [],
      equippedRunes: {},
    });
    expect(emptyRunesCleaned.runes).toHaveLength(0);

    // 2. Legacy V1 save with runes omitted (undefined) -> receives starter runes
    const legacyV1Cleaned = sanitizeLoadedState({
      ...base,
      runes: undefined,
      equippedRunes: undefined,
    });
    expect(legacyV1Cleaned.runes.length).toBeGreaterThanOrEqual(6);

    // 3. Mismatched rune slot (jiao rune placed in jia slot) must be pruned
    const jiaoRune = base.runes.find((r) => r.slot === 'jiao')!;
    const beastUid = base.beasts[0].uid;
    const mismatchCleaned = sanitizeLoadedState({
      ...base,
      equippedRunes: {
        [beastUid]: {
          jia: jiaoRune.uid,
          jiao: jiaoRune.uid,
        },
      },
    });
    expect(mismatchCleaned.equippedRunes[beastUid]?.jia).toBeUndefined();
    expect(mismatchCleaned.equippedRunes[beastUid]?.jiao).toBe(jiaoRune.uid);
  });

  it('L-04: saveRollingBackup does not clobber distinct backup_2 when saving an identical snapshot twice', () => {
    const store = new Map<string, string>();
    const fakeWindow = {
      localStorage: {
        getItem: (k: string) => store.get(k) ?? null,
        setItem: (k: string, v: string) => {
          store.set(k, v);
        },
      },
    };
    const origWindow = (globalThis as Record<string, unknown>).window;
    (globalThis as Record<string, unknown>).window = fakeWindow;
    try {
      const s1 = { ...createInitialState(), spiritStones: 1111 };
      const s2 = { ...createInitialState(), spiritStones: 2222 };

      expect(saveRollingBackup(s1)).toBe(true);
      expect(saveRollingBackup(s2)).toBe(true);
      // Saving identical s2 again must keep s1 intact in backup_2!
      expect(saveRollingBackup(s2)).toBe(true);

      const b1 = JSON.parse(store.get(SAVE_BACKUP_KEYS[0])!);
      const b2 = JSON.parse(store.get(SAVE_BACKUP_KEYS[1])!);
      expect(b1.spiritStones).toBe(2222);
      expect(b2.spiritStones).toBe(1111);
    } finally {
      if (origWindow === undefined) {
        delete (globalThis as Record<string, unknown>).window;
      } else {
        (globalThis as Record<string, unknown>).window = origWindow;
      }
    }
  });

  it('L-05: clears formation artifact red dot when all 8 artifacts are owned and maxed at Lv.20', () => {
    const base = createInitialState();
    const maxedArtifacts = ARTIFACTS.map((a) => ({
      artifactId: a.id,
      level: 20,
      shards: 99,
    }));
    const maxedState = {
      ...base,
      spiritStones: 9_999_999,
      artifactEssence: 99_999,
      artifacts: maxedArtifacts,
    };
    const rdMax = getRedDotSummary(maxedState);
    expect(rdMax.canForgeOrUpgradeArtifact).toBe(false);
    expect(rdMax.tabs.formation).toBe(false);

    // If one artifact is Lv.19, formation red dot should still be true
    const oneShort = {
      ...maxedState,
      artifacts: maxedArtifacts.map((a, i) => (i === 0 ? { ...a, level: 19 } : a)),
    };
    const rdShort = getRedDotSummary(oneShort);
    expect(rdShort.canForgeOrUpgradeArtifact).toBe(true);
    expect(rdShort.tabs.formation).toBe(true);
  });

  it('L-07: strips unknown/stale IDs from clearedStageIds, claimedQuestIds, and completedAdventureIds', () => {
    const base = createInitialState();
    const cleaned = sanitizeLoadedState({
      ...base,
      clearedStageIds: [CHAPTER_STAGES[0].id, 'fake_stage_999', CHAPTER_STAGES[0].id],
      claimedQuestIds: [QUESTS[0].id, 'fake_quest_999'],
      completedAdventureIds: [ADVENTURE_EVENTS[0].id, 'adv_nonexistent'],
    });
    expect(cleaned.clearedStageIds).toEqual([CHAPTER_STAGES[0].id]);
    expect(cleaned.claimedQuestIds).toEqual([QUESTS[0].id]);
    expect(cleaned.completedAdventureIds).toEqual([ADVENTURE_EVENTS[0].id]);
  });

  it('enforces 720-minute offline idle cap, triggers all 8 combo ults, and clears endgame Ch10-5 / Abyss L4 / Tower 50', () => {
    const now = 1750000000000;
    const base = createInitialState(now);
    const pending24h = computePendingIdleRewards(
      { ...base, lastIdleClaimAt: now - 24 * 60 * 60 * 1000 },
      now
    );
    expect(pending24h.minutes).toBe(720);

    // Every one of the 8 Combo Ults triggers in live simulation
    for (const combo of COMBO_ULTS) {
      const allies: OwnedBeast[] = combo.requiredBeastIds.map((id, i) => ({
        uid: `c_${i}`,
        templateId: id,
        level: 40,
        exp: 0,
        stars: 3,
        evolution: 1,
        devourCount: 0,
        devourBonusPct: 0,
        obtainedAt: now,
      }));
      const snap = simulateBattle(allies, CHAPTER_STAGES[19], 20, 42);
      expect(snap.events.some((e) => e.type === 'combo_ult')).toBe(true);
    }

    // Endgame Lv.200 10* Evo-3 full-rune squad clears 10-5, Abyss Realm L4, and Tower 50
    const slots = ['jiao', 'zhao', 'yu', 'jia'] as const;
    const squad: OwnedBeast[] = [
      'houtu',
      'donghuangtaiyi',
      'yinglong',
      'zhulong',
      'nuwa',
    ].map((id, i) => ({
      uid: `eg_${i}`,
      templateId: id,
      level: 200,
      exp: 0,
      stars: 10,
      evolution: 3,
      devourCount: 20,
      devourBonusPct: 60,
      obtainedAt: now,
    }));
    const runes: OwnedRune[] = [];
    const equippedRunes: Record<string, Partial<Record<(typeof slots)[number], string>>> = {};
    for (const b of squad) {
      equippedRunes[b.uid] = {};
      for (const s of slots) {
        const uid = `${b.uid}_${s}`;
        runes.push({
          uid,
          slot: s,
          setId: 'pojun',
          rarity: 'SP',
          level: 15,
          mainStat: { atk: 120, hp: 900, def: 60, crit: 0.06 },
          obtainedAt: now,
        });
        equippedRunes[b.uid][s] = uid;
      }
    }
    const opts = {
      stance: STANCE_MAP.fengshi,
      equippedArtifact: { def: ARTIFACT_MAP.xuanyuanjian, level: 20 },
      runeData: { runes, equippedRunes },
      sectTech: { atkLv: 15, hpLv: 15, critLv: 15, idleLv: 15 },
    };

    expect(simulateBattle(squad, CHAPTER_STAGES[49], 32, 777, opts).winner).toBe('ally');
    expect(simulateBattle(squad, getSecretRealmStage(4, 'boss', 1, 'abyss'), 32, 777, opts).winner).toBe('ally');
    expect(simulateBattle(squad, getTowerStage(50), 32, 777, opts).winner).toBe('ally');
  });
});
