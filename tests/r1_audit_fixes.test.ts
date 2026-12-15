import { describe, expect, it } from 'vitest';
import { ARTIFACT_MAP, CHAPTER_STAGES } from '../src/data';
import {
  analyzeBattle,
  generateBattleHighlights,
  simulateBattle,
} from '../src/engine';
import { quickUpgradeFormationAction } from '../src/state/batchActions';
import {
  createInitialState,
  resolveBattleResultAction,
} from '../src/state/gameActions';
import type { OwnedBeast } from '../src/types/game';

describe('R1 Audit Fixes Regression Suite', () => {
  it('does not attribute donghuangzhong team-start shields to slot-0 beast or hijack MVP', () => {
    const now = 1700000000000;
    const xuanwuSlowTank: OwnedBeast = {
      uid: 'slot0_xuanwu',
      templateId: 'xuanwu',
      level: 5,
      exp: 0,
      stars: 1,
      evolution: 0,
      devourCount: 0,
      devourBonusPct: 0,
      obtainedAt: now,
    };
    const fastDps: OwnedBeast = {
      uid: 'slot2_baihu',
      templateId: 'baihu',
      level: 35,
      exp: 0,
      stars: 5,
      evolution: 2,
      devourCount: 5,
      devourBonusPct: 10,
      obtainedAt: now,
    };

    const snap = simulateBattle(
      [xuanwuSlowTank, fastDps],
      CHAPTER_STAGES[0],
      5,
      2026,
      {
        equippedArtifact: { def: ARTIFACT_MAP.donghuangzhong, level: 5 },
        allySlotIndices: [0, 2],
      }
    );

    const report = analyzeBattle(snap);
    const artifactShieldTotal = snap.events
      .filter((e) => e.type === 'shield' && e.fromTeamAura)
      .reduce((sum, e) => sum + (e.type === 'shield' ? e.amount : 0), 0);
    expect(artifactShieldTotal).toBeGreaterThan(0);
    expect(report.totalShields).toBeGreaterThanOrEqual(artifactShieldTotal);
    // Slot-0 beast should not receive team-wide artifact shield credit
    const xuanwuMetrics = report.units['ally_slot0_xuanwu'];
    const baihuMetrics = report.units['ally_slot2_baihu'];
    expect(xuanwuMetrics).toBeDefined();
    expect(baihuMetrics).toBeDefined();
    expect(baihuMetrics.damageDealt).toBeGreaterThan(0);
    expect(xuanwuMetrics.shieldGranted).toBeLessThan(artifactShieldTotal);
    expect(report.mvpAllyUid).toBe('ally_slot2_baihu');

    const highlights = generateBattleHighlights(snap);
    expect(highlights.some((h) => h.includes('白虎'))).toBe(true);
    expect(highlights.some((h) => h.includes('输出 0'))).toBe(false);

    // Battle history entry MVP must match analyzeBattle MVP
    const state = createInitialState(now);
    const { nextState } = resolveBattleResultAction(
      state,
      'stage',
      snap,
      CHAPTER_STAGES[0]
    );
    expect(nextState.recentBattles?.[0]?.mvpTemplateId).toBe('baihu');
  });

  it('does not attribute nuwashi round regen to slot-0 beast', () => {
    const now = 1700000000000;
    const team: OwnedBeast[] = [
      {
        uid: 'u0',
        templateId: 'xuanwu',
        level: 10,
        exp: 0,
        stars: 1,
        evolution: 0,
        devourCount: 0,
        devourBonusPct: 0,
        obtainedAt: now,
      },
      {
        uid: 'u1',
        templateId: 'baihu',
        level: 10,
        exp: 0,
        stars: 1,
        evolution: 0,
        devourCount: 0,
        devourBonusPct: 0,
        obtainedAt: now,
      },
    ];
    const snap = simulateBattle(team, CHAPTER_STAGES[4], 5, 1337, {
      equippedArtifact: { def: ARTIFACT_MAP.nuwashi, level: 5 },
    });

    const auraHeals = snap.events.filter(
      (e) => e.type === 'heal' && e.fromTeamAura
    );
    expect(auraHeals.length).toBeGreaterThan(0);
    const report = analyzeBattle(snap);
    expect(report.totalHealing).toBeGreaterThan(0);
    expect(report.units['ally_u0'].healingDone).toBe(0);
  });

  it('returns accurate post-upgrade lowestDeployedLevel from quickUpgradeFormationAction', () => {
    const state = createInitialState(1700000000000);
    // Starter beasts are all Lv.5 with 5000 stones and 3000 exp
    const res = quickUpgradeFormationAction(state, 20);
    expect(res.upgradedSteps).toBeGreaterThan(0);
    expect(res.lowestDeployedLevel).not.toBeNull();

    const deployedAfter = res.nextState.formation
      .filter((u): u is string => Boolean(u))
      .map((u) => res.nextState.beasts.find((b) => b.uid === u)!.level);
    const expectedMin = Math.min(...deployedAfter);
    expect(res.lowestDeployedLevel).toBe(expectedMin);
    expect(res.lowestDeployedLevel).toBeGreaterThan(5);
  });
});
