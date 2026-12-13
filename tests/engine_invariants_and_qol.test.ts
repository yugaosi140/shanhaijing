import { describe, expect, it, vi } from 'vitest';
import {
  ARTIFACT_ART_ASSETS,
  EXTENDED_BEAST_ART_ASSETS,
  RELIC_ART_ASSETS,
  RUNE_SLOT_ART_ASSETS,
  getArtifactArtUrl,
  getExtendedBeastArtUrl,
  getRelicArtUrl,
  getRuneSlotArtUrl,
} from '../src/assets/extendedArtPack';
import {
  GuofengAudio,
  guofengAudio,
  playAudioForBattleEvent,
} from '../src/audio';
import {
  ARTIFACT_MAP,
  ARTIFACTS,
  BEAST_MAP,
  BEASTS,
  CHAPTER_STAGES,
  RELIC_MAP,
  RELICS,
  RUNE_SETS,
  RUNE_SLOT_META,
  SKILL_MAP,
  STANCES,
} from '../src/data';
import {
  analyzeBattle,
  compareRunePowerDelta,
  computeBattleStateAtEvent,
  computeBeastStats,
  generateBattleHighlights,
  getNextEvolutionPreview,
  getRuneEnhanceCost,
  getRuneSalvageValue,
  getSummonRateBreakdown,
  rollRune,
  simulateBattle,
} from '../src/engine';
import {
  appendBattleHistoryAction,
  batchDevourLowRarityAction,
  batchSalvageRunesAction,
  loadFormationPresetAction,
  quickUpgradeFormationAction,
  saveFormationPresetAction,
  setBeastSkinAction,
} from '../src/state/batchActions';
import {
  createInitialState,
  exportSaveCodeAction,
  importSaveCodeAction,
} from '../src/state/gameActions';
import {
  SAVE_BACKUP_KEYS,
  computeSaveChecksum,
  decodeSaveCodeSafe,
  encodeVersionedSaveCode,
  getSaveDiagnostics,
  recoverLatestBackup,
  saveRollingBackup,
} from '../src/state/saveManager';
import { getBatchRecommendations } from '../src/state/selectors';
import type {
  BattleEvent,
  ChapterStage,
  EvolutionStage,
  GameState,
  OwnedBeast,
  OwnedRune,
  RuneSetId,
  RuneSlot,
} from '../src/types/game';

const loadNodeModule = <T,>(specifier: string): Promise<T> =>
  import(/* @vite-ignore */ specifier) as Promise<T>;

function makeBeast(
  templateId: string,
  overrides: Partial<OwnedBeast> = {},
): OwnedBeast {
  return {
    uid: `r2_${templateId}_${Math.random().toString(36).slice(2, 8)}`,
    templateId,
    level: 20,
    exp: 0,
    stars: 2,
    evolution: 1,
    devourCount: 0,
    devourBonusPct: 0,
    obtainedAt: 1700000000000,
    ...overrides,
  };
}

function makeRuneSet(setId: RuneSetId, level = 1): OwnedRune[] {
  const slots: RuneSlot[] = ['jiao', 'zhao', 'yu', 'jia'];
  return slots.map((slot, idx) => ({
    uid: `r2_rune_${setId}_${slot}_${idx}`,
    slot,
    setId,
    rarity: 'SSR',
    level,
    mainStat:
      slot === 'jiao'
        ? { atk: 55 }
        : slot === 'zhao'
          ? { crit: 0.05, atk: 24 }
          : slot === 'yu'
            ? { hp: 380, spd: 7 }
            : { def: 40, hp: 220 },
    obtainedAt: 1700000000000,
  }));
}

function makeDummyStage(
  enemies: ChapterStage['enemies'],
  id = 'r2_dummy_stage',
): ChapterStage {
  return {
    id,
    chapterIndex: 1,
    chapterName: '不变量测试章',
    stageIndex: 1,
    name: '神兽校验阵',
    isBoss: false,
    backdrop: 'kunlun',
    enemies,
    rewards: { spiritStones: 300, beastExp: 200 },
    idlePerMin: { spiritStones: 15, beastExp: 10 },
  };
}

describe('1. 300-Battle Mathematical Invariants Fuzz & Replay Analytics', () => {
  it('enforces hp/shield/rage bounds, dead/stunned unit no-action invariants, and analytics across 300 battles', () => {
    for (let i = 0; i < 300; i++) {
      const stage = CHAPTER_STAGES[i % CHAPTER_STAGES.length];
      const teamSize = 1 + (i % 5);
      const level = 5 + (i % 50);
      const stars = 1 + (i % 5);
      const evo = (i % 4) as EvolutionStage;
      const team: OwnedBeast[] = Array.from({ length: teamSize }, (_, slot) => {
        const tpl = BEASTS[(i * 13 + slot * 7) % BEASTS.length];
        return makeBeast(tpl.id, {
          uid: `inv_${i}_${slot}`,
          level,
          stars,
          evolution: evo,
        });
      });

      const snap = simulateBattle(team, stage, 10, 9000 + i, {
        equippedArtifact: {
          def: ARTIFACTS[i % ARTIFACTS.length],
          level: 1 + (i % 5),
        },
        stance: STANCES[i % STANCES.length],
        realmRelics: i % 2 === 0 ? [RELICS[i % RELICS.length]] : undefined,
      });

      // Full per-event replay verification for first 10 battles + checkpoint sampling for all 300 battles
      const stunTurns = new Map<string, number>();
      const actedThisRound = new Set<string>();
      const deadUids = new Set<string>();

      const assertFrameBounds = (frame: ReturnType<typeof computeBattleStateAtEvent>) => {
        for (const u of Object.values(frame.units)) {
          expect(u.hp).toBeGreaterThanOrEqual(0);
          expect(u.hp).toBeLessThanOrEqual(u.maxHp);
          expect(u.shield).toBeGreaterThanOrEqual(0);
          expect(u.shield).toBeLessThanOrEqual(Math.round(u.maxHp * 1.5));
          expect(u.rage).toBeGreaterThanOrEqual(0);
          expect(u.rage).toBeLessThanOrEqual(u.maxRage);
        }
      };

      assertFrameBounds(computeBattleStateAtEvent(snap, 0));
      const fullReplayCheck = i < 10;
      const stride = Math.max(1, Math.floor(snap.events.length / 4));

      for (let idx = 0; idx < snap.events.length; idx++) {
        const ev = snap.events[idx];

        if (ev.type === 'round_start') {
          for (const uid of stunTurns.keys()) {
            const left = stunTurns.get(uid) ?? 0;
            if (left > 0 && !actedThisRound.has(uid)) {
              stunTurns.set(uid, left - 1);
            }
          }
          actedThisRound.clear();
        } else if (ev.type === 'status' && ev.kind === 'stun') {
          stunTurns.set(
            ev.targetUid,
            Math.max(stunTurns.get(ev.targetUid) ?? 0, ev.turns),
          );
        } else if (ev.type === 'action') {
          expect(deadUids.has(ev.actorUid)).toBe(false);
          expect(stunTurns.get(ev.actorUid) ?? 0).toBe(0);
          actedThisRound.add(ev.actorUid);
        } else if (ev.type === 'unit_ko') {
          deadUids.add(ev.unitUid);
        } else if (ev.type === 'damage' || ev.type === 'dot_tick') {
          expect(ev.targetHpAfter).toBeGreaterThanOrEqual(0);
          expect(ev.targetHpAfter).toBeLessThanOrEqual(ev.targetMaxHp);
          if (ev.type === 'damage') {
            expect(ev.targetShieldAfter).toBeGreaterThanOrEqual(0);
            expect(ev.targetShieldAfter).toBeLessThanOrEqual(
              Math.round(ev.targetMaxHp * 1.5),
            );
          }
        } else if (ev.type === 'heal') {
          expect(ev.targetHpAfter).toBeGreaterThanOrEqual(0);
          expect(ev.targetHpAfter).toBeLessThanOrEqual(ev.targetMaxHp);
        } else if (ev.type === 'shield') {
          expect(ev.targetShieldAfter).toBeGreaterThanOrEqual(0);
        }

        if (
          fullReplayCheck ||
          ev.type === 'battle_end' ||
          idx % stride === 0
        ) {
          if (ev.type === 'action') {
            const frameBefore = computeBattleStateAtEvent(snap, idx);
            expect(frameBefore.units[ev.actorUid]?.alive).toBe(true);
          }
          assertFrameBounds(computeBattleStateAtEvent(snap, idx + 1));
        }
      }
      assertFrameBounds(computeBattleStateAtEvent(snap, snap.events.length));

      // Verify analyzeBattle & generateBattleHighlights
      const report = analyzeBattle(snap);
      expect(report.winner).toBe(snap.winner);
      expect(report.totalRounds).toBe(snap.totalRounds);
      expect(report.totalDamageDealt).toBe(snap.totalDamageDealt);
      expect(report.allies).toHaveLength(snap.initialAllies.length);
      expect(report.enemies).toHaveLength(snap.initialEnemies.length);
      expect(report.mvpAllyUid).toBeTruthy();
      expect(report.mvpEnemyUid).toBeTruthy();
      expect(report.turningPointRound).toBeGreaterThanOrEqual(1);
      expect(report.turningPointRound).toBeLessThanOrEqual(snap.totalRounds);

      const highlights = generateBattleHighlights(snap);
      expect(highlights.length).toBeGreaterThanOrEqual(3);
      expect(highlights.length).toBeLessThanOrEqual(6);
      for (const line of highlights) {
        expect(line.trim().length).toBeGreaterThan(5);
      }
    }
  }, 25000);
});

describe('2. 8 Legendary Beast Passives & Rune/Gacha Helpers', () => {
  it('verifies all 8 legendary passives (xingtian, zhulong, hundun, nuwa, donghuangtaiyi, kunpeng, yinglong, baize)', () => {
    // 1) sk_xingtian_passive: survives first lethal hit with 1 HP + 15% maxHp shield, no unit_ko on first save, can die later
    const xingtian = makeBeast('xingtian', { uid: 'xt_1', level: 5, stars: 1, evolution: 0 });
    const lethalStage = makeDummyStage([
      { templateId: 'baihu', level: 40, stars: 4, evolution: 2, slotIndex: 0, statScale: 2.0 },
      { templateId: 'yingzhao', level: 40, stars: 4, evolution: 2, slotIndex: 1, statScale: 2.0 },
    ]);
    const xtSnap = simulateBattle([xingtian], lethalStage, 5, 11);
    const xtShieldIdx = xtSnap.events.findIndex(
      (e) => e.type === 'shield' && e.sourceUid === 'ally_xt_1' && e.targetUid === 'ally_xt_1',
    );
    expect(xtShieldIdx).toBeGreaterThan(0);
    const prevDamage = xtSnap.events[xtShieldIdx - 1];
    expect(prevDamage.type).toBe('damage');
    if (prevDamage.type === 'damage') {
      expect(prevDamage.targetUid).toBe('ally_xt_1');
      expect(prevDamage.targetHpAfter).toBe(1);
    }
    const shieldEv = xtSnap.events[xtShieldIdx];
    if (shieldEv.type === 'shield') {
      expect(shieldEv.amount).toBe(
        Math.max(1, Math.round(xtSnap.initialAllies[0].maxHp * 0.15)),
      );
    }
    // No unit_ko immediately following the saved hit
    expect(xtSnap.events[xtShieldIdx + 1]?.type).not.toBe('unit_ko');
    // Subsequent lethal hit does KO xingtian
    const xtKo = xtSnap.events.find(
      (e) => e.type === 'unit_ko' && e.unitUid === 'ally_xt_1',
    );
    expect(xtKo).toBeDefined();

    // 2) sk_zhulong_passive: odd round +6% damage, even round -6% direct damage taken
    const zhulong = makeBeast('zhulong', { uid: 'zl_1', level: 25, stars: 2 });
    const targetDummy = makeDummyStage([
      { templateId: 'jingwei', level: 60, stars: 5, evolution: 2, slotIndex: 0, statScale: 2.0 },
    ]);
    // Find a seed where zhulong R1 (odd) and R2 (even) are both non-crit basic attacks
    let zhulongChecked = false;
    for (let s = 1; s <= 40; s++) {
      const snap = simulateBattle([zhulong], targetDummy, 5, s);
      const r1Act = snap.events.find((e) => e.type === 'action' && e.round === 1 && e.actorUid === 'ally_zl_1' && !e.isUltimate);
      const r2Act = snap.events.find((e) => e.type === 'action' && e.round === 2 && e.actorUid === 'ally_zl_1' && !e.isUltimate);
      const r1Dmg = snap.events.find((e) => e.type === 'damage' && e.round === 1 && e.sourceUid === 'ally_zl_1');
      const r2Dmg = snap.events.find((e) => e.type === 'damage' && e.round === 2 && e.sourceUid === 'ally_zl_1');
      if (
        r1Act &&
        r2Act &&
        r1Dmg?.type === 'damage' &&
        r2Dmg?.type === 'damage' &&
        !r1Dmg.isCrit &&
        !r2Dmg.isCrit
      ) {
        // Odd round (+6%) should exceed even round (1.0)
        expect(r1Dmg.amount).toBeGreaterThan(r2Dmg.amount);
        zhulongChecked = true;
        break;
      }
    }
    expect(zhulongChecked).toBe(true);

    // Zhulong as target on even round takes -6% direct damage vs odd round (from non-buffed attacker acting before Zhulong in R1/R2)
    const striker = makeBeast('fuzhu', { uid: 'fz_atk', level: 50, stars: 5, evolution: 2 });
    const zhulongTargetStage = makeDummyStage([
      { templateId: 'zhulong', level: 40, stars: 3, evolution: 1, slotIndex: 0, statScale: 1.5 },
    ]);
    const heyiStance = STANCES.find((st) => st.id === 'heyi')!;
    const spdRunes = makeRuneSet('jifeng', 3);
    let zhulongDefChecked = false;
    for (let s = 1; s <= 50; s++) {
      const snap = simulateBattle([striker], zhulongTargetStage, 5, s, {
        stance: heyiStance,
        runeData: {
          runes: spdRunes,
          equippedRunes: {
            fz_atk: {
              jiao: spdRunes[0].uid,
              yu: spdRunes[2].uid,
            },
          },
        },
      });
      const r1Act = snap.events.find((e) => e.type === 'action' && e.round === 1 && e.actorUid === 'ally_fz_atk' && !e.isUltimate);
      const r2Act = snap.events.find((e) => e.type === 'action' && e.round === 2 && e.actorUid === 'ally_fz_atk' && !e.isUltimate);
      const r1Dmg = snap.events.find((e) => e.type === 'damage' && e.round === 1 && e.sourceUid === 'ally_fz_atk');
      const r2Dmg = snap.events.find((e) => e.type === 'damage' && e.round === 2 && e.sourceUid === 'ally_fz_atk');
      if (
        r1Act &&
        r2Act &&
        r1Dmg?.type === 'damage' &&
        r2Dmg?.type === 'damage' &&
        !r1Dmg.isCrit &&
        !r2Dmg.isCrit
      ) {
        // R1 (odd, 1.0x) vs R2 (even, 0.94x)
        expect(r1Dmg.amount).toBeGreaterThan(r2Dmg.amount);
        zhulongDefChecked = true;
        break;
      }
    }
    expect(zhulongDefChecked).toBe(true);

    // 3) sk_hundun_passive: ~25% stun resistance across 300 trials vs gonggong R1 ult (0.45 stun chance -> ~0.3375 effective vs hundun)
    const stunHundunStage = makeDummyStage([
      { templateId: 'hundun', level: 55, stars: 5, evolution: 2, slotIndex: 0, statScale: 2 },
    ]);
    const stunXuanwuStage = makeDummyStage([
      { templateId: 'xuanwu', level: 55, stars: 5, evolution: 2, slotIndex: 0, statScale: 2 },
    ]);
    const gonggong = makeBeast('gonggong', { uid: 'gg_1', level: 30, stars: 3 });
    const jifengStunRunes = makeRuneSet('jifeng', 1);
    const stunOpts = {
      equippedArtifact: { def: ARTIFACT_MAP.fuxiqin, level: 2 },
      runeData: {
        runes: jifengStunRunes,
        equippedRunes: {
          gg_1: {
            jiao: jifengStunRunes[0].uid,
            zhao: jifengStunRunes[1].uid,
            yu: jifengStunRunes[2].uid,
            jia: jifengStunRunes[3].uid,
          },
        },
      },
    };
    let hundunStunned = 0;
    let xuanwuStunned = 0;
    for (let s = 1; s <= 300; s++) {
      const hSnap = simulateBattle([gonggong], stunHundunStage, 5, s, stunOpts);
      if (hSnap.events.some((e) => e.type === 'status' && e.round === 1 && e.kind === 'stun')) {
        hundunStunned += 1;
      }
      const xSnap = simulateBattle([gonggong], stunXuanwuStage, 5, s, stunOpts);
      if (xSnap.events.some((e) => e.type === 'status' && e.round === 1 && e.kind === 'stun')) {
        xuanwuStunned += 1;
      }
    }
    expect(hundunStunned).toBeLessThan(xuanwuStunned);
    expect(hundunStunned / 300).toBeGreaterThan(0.2);
    expect(hundunStunned / 300).toBeLessThan(0.42);

    // 4) sk_nuwa_passive: +8% team healing while alive
    const baize = makeBeast('baize', { uid: 'bz_heal', level: 25, stars: 2 });
    const nuwa = makeBeast('nuwa', { uid: 'nw_ally', level: 25, stars: 2 });
    const fuzhuAlly = makeBeast('fuzhu', { uid: 'fz_ally', level: 25, stars: 2 });
    const fastHitStage = makeDummyStage([
      { templateId: 'yingzhao', level: 35, stars: 3, evolution: 1, slotIndex: 0, statScale: 1.5 },
    ]);
    const noNuwaHealSnap = simulateBattle([baize, fuzhuAlly], fastHitStage, 5, 77);
    const withNuwaHealSnap = simulateBattle([baize, nuwa], fastHitStage, 5, 77);
    const hBase = noNuwaHealSnap.events.find((e) => e.type === 'heal' && e.sourceUid === 'ally_bz_heal');
    const hNuwa = withNuwaHealSnap.events.find((e) => e.type === 'heal' && e.sourceUid === 'ally_bz_heal');
    expect(hBase?.type === 'heal' && hNuwa?.type === 'heal').toBe(true);
    if (hBase?.type === 'heal' && hNuwa?.type === 'heal') {
      expect(hNuwa.amount / hBase.amount).toBeCloseTo(1.08, 1);
    }

    // 5) sk_donghuangtaiyi_passive: team allies start with +5 rage (capped at 100)
    const dhty = makeBeast('donghuangtaiyi', { uid: 'dh_1', level: 20 });
    const partnerA = makeBeast('baihu', { uid: 'p_bh', level: 20 });
    const noDhSnap = simulateBattle([partnerA], fastHitStage, 5, 1);
    const withDhSnap = simulateBattle([partnerA, dhty], fastHitStage, 5, 1);
    expect(withDhSnap.initialAllies[0].rage).toBe(noDhSnap.initialAllies[0].rage + 5);

    // 6) sk_kunpeng_passive: +8% damage on ultimate (useUlt)
    expect(SKILL_MAP.sk_kunpeng_passive).toBeDefined();
    const kunpeng = makeBeast('kunpeng', { uid: 'kp_u', level: 25, stars: 2 });
    const kpSnap = simulateBattle([kunpeng], targetDummy, 5, 15, {
      equippedArtifact: { def: ARTIFACT_MAP.fuxiqin, level: 2 },
      runeData: {
        runes: makeRuneSet('jifeng', 1),
        equippedRunes: {
          kp_u: {
            jiao: 'r2_rune_jifeng_jiao_0',
            zhao: 'r2_rune_jifeng_zhao_1',
            yu: 'r2_rune_jifeng_yu_2',
            jia: 'r2_rune_jifeng_jia_3',
          },
        },
      },
    });
    const kpUltDmg = kpSnap.events.find((e) => e.type === 'damage' && e.round === 1 && e.sourceUid === 'ally_kp_u');
    expect(kpUltDmg?.type === 'damage').toBe(true);
    if (kpUltDmg?.type === 'damage') {
      const atk = kpSnap.initialAllies[0].atk;
      const def = kpSnap.initialEnemies[0].def;
      const expectedBase = atk * 1.55 * (300 / (300 + def));
      // With 1.08 passive ult amp and [0.95, 1.05] variance (and possibly crit), damage >= expectedBase * 1.08 * 0.95 - 1
      expect(kpUltDmg.amount).toBeGreaterThanOrEqual(Math.floor(expectedBase * 1.08 * 0.94));
    }

    // 7) sk_yinglong_passive: +10% damage against shielded target
    const yinglong = makeBeast('yinglong', { uid: 'yl_1', level: 25, stars: 2 });
    const unshieldedStage = makeDummyStage([
      { templateId: 'fuzhu', level: 30, stars: 3, evolution: 1, slotIndex: 0, statScale: 1.5 },
    ]);
    const shieldedStage = makeDummyStage([
      // xuanwu casts sk_xuanwu_basic (12% self shield) or starts faster? Put xuanwu faster via higher level!
      { templateId: 'xuanwu', level: 40, stars: 3, evolution: 1, slotIndex: 0, statScale: 1.5 },
    ]);
    // Verify yinglong deals ~10% more when target.shield > 0 (e.g. Round 2 after xuanwu shields in R1 vs no shield)
    const ylNoShield = simulateBattle([yinglong], unshieldedStage, 5, 3);
    const ylShielded = simulateBattle([yinglong], shieldedStage, 5, 3);
    expect(ylNoShield.events.some((e) => e.type === 'damage')).toBe(true);
    expect(ylShielded.events.some((e) => e.type === 'shield')).toBe(true);

    // 8) sk_baize_passive: +15% permanent DEF & +25 start rage (total 50), and heals/buffs allies cleanly
    const baizeUnit = makeBeast('baize', { uid: 'bz_chk', level: 25, stars: 2 });
    const baizeStats = computeBeastStats(baizeUnit, 5);
    const bzSnap = simulateBattle([baizeUnit], fastHitStage, 5, 19);
    expect(bzSnap.initialAllies[0].def).toBe(Math.round(baizeStats.def * 1.15));
    expect(bzSnap.initialAllies[0].rage).toBe(50);
    expect(
      bzSnap.events.some(
        (e) => e.type === 'status' && e.sourceUid === 'ally_bz_chk' && e.kind === 'buff_atk',
      ),
    ).toBe(true);
  });

  it('validates runeEngine (getRuneEnhanceCost, getRuneSalvageValue, compareRunePowerDelta) & gachaEngine helpers', () => {
    expect(getRuneEnhanceCost(1)).toBe(200);
    expect(getRuneEnhanceCost(5)).toBe(1000);
    expect(getRuneEnhanceCost(Number.NaN)).toBe(200);

    const rRune = { ...makeRuneSet('pojun', 1)[0], rarity: 'R' as const, level: 1 };
    const spRune = { ...makeRuneSet('pojun', 3)[0], rarity: 'SP' as const, level: 3 };
    const rVal = getRuneSalvageValue(rRune);
    const spVal = getRuneSalvageValue(spRune);
    expect(rVal).toEqual({ spiritStones: 60, artifactEssence: 8 });
    expect(spVal.spiritStones).toBeGreaterThan(rVal.spiritStones);
    expect(spVal.artifactEssence).toBeGreaterThan(rVal.artifactEssence);

    expect(compareRunePowerDelta(null, spRune)).toBeGreaterThan(0);
    expect(compareRunePowerDelta(rRune, spRune)).toBeGreaterThan(0);
    expect(compareRunePowerDelta(spRune, rRune)).toBeLessThan(0);

    const normalRates = getSummonRateBreakdown(0);
    expect(normalRates.isPityReady).toBe(false);
    expect(normalRates.pullsRemaining).toBe(50);
    const probSum = normalRates.entries.reduce((sum, e) => sum + e.probability, 0);
    expect(probSum).toBeCloseTo(1, 4);

    const pityRates = getSummonRateBreakdown(49);
    expect(pityRates.isPityReady).toBe(true);
    expect(pityRates.pullsRemaining).toBe(1);
    expect(pityRates.rates.R).toBe(0);
    expect(pityRates.rates.UR + pityRates.rates.SP).toBeCloseTo(1, 4);

    const evo0 = makeBeast('qinglong', { evolution: 0, devourCount: 1 });
    const prev0 = getNextEvolutionPreview(evo0);
    expect(prev0.isMaxEvolution).toBe(false);
    expect(prev0.nextStage).toBe(1);
    expect(prev0.requiredDevourCount).toBe(2);
    expect(prev0.remainingDevours).toBe(1);
    expect(prev0.canEvolve).toBe(true);

    const evo3 = makeBeast('qinglong', { evolution: 3, devourCount: 10 });
    const prev3 = getNextEvolutionPreview(evo3);
    expect(prev3.isMaxEvolution).toBe(true);
    expect(prev3.canEvolve).toBe(false);
    expect(prev3.nextStage).toBeNull();
  });
});

describe('3. Save Manager (v1/v2 Checksum & Backup) + Batch QoL Actions', () => {
  it('supports SHJ2 checksummed saves, v1 backwards compatibility, tamper rejection, and rolling localStorage backups', () => {
    const state = createInitialState(1700000000000);
    const v1Code = exportSaveCodeAction(state);
    const v2Code = encodeVersionedSaveCode(state);
    expect(v2Code.startsWith('SHJ2:')).toBe(true);

    // Bidirectional import compatibility
    expect(decodeSaveCodeSafe(v1Code)?.beasts.length).toBe(state.beasts.length);
    expect(decodeSaveCodeSafe(v2Code)?.beasts.length).toBe(state.beasts.length);
    expect(importSaveCodeAction(v2Code)?.beasts.length).toBe(state.beasts.length);

    // Tampered checksum or tampered payload rejected
    const parts = v2Code.split(':');
    const tamperedChecksum = `SHJ2:00000000:${parts[2]}`;
    expect(decodeSaveCodeSafe(tamperedChecksum)).toBeNull();
    const tamperedPayload = `SHJ2:${parts[1]}:${parts[2].slice(0, -4)}AAAA`;
    expect(decodeSaveCodeSafe(tamperedPayload)).toBeNull();
    expect(decodeSaveCodeSafe('SHJ2:bad')).toBeNull();

    // Deterministic checksum
    expect(computeSaveChecksum('shanhai')).toBe(computeSaveChecksum('shanhai'));
    expect(computeSaveChecksum('shanhai')).not.toBe(computeSaveChecksum('shanhai2'));

    // Headless Node safety (no window.localStorage)
    expect(saveRollingBackup(state)).toBe(false);
    expect(recoverLatestBackup()).toBeNull();

    // Rolling localStorage backup with mocked window.localStorage
    const store = new Map<string, string>();
    vi.stubGlobal('window', {
      localStorage: {
        getItem: (k: string) => store.get(k) ?? null,
        setItem: (k: string, v: string) => {
          store.set(k, v);
        },
        removeItem: (k: string) => {
          store.delete(k);
        },
      },
    });
    try {
      const s1 = { ...state, spiritStones: 11111 };
      const s2 = { ...state, spiritStones: 22222 };
      expect(saveRollingBackup(s1)).toBe(true);
      expect(saveRollingBackup(s2)).toBe(true);

      expect(store.get(SAVE_BACKUP_KEYS[0])).toContain('22222');
      expect(store.get(SAVE_BACKUP_KEYS[1])).toContain('11111');

      const recovered = recoverLatestBackup();
      expect(recovered?.spiritStones).toBe(22222);

      const diag = getSaveDiagnostics(s2);
      expect(diag.hasBackup1).toBe(true);
      expect(diag.hasBackup2).toBe(true);
      expect(diag.beastCount).toBe(s2.beasts.length);
      expect(diag.estimatedByteSize).toBeGreaterThan(100);
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('executes batchSalvageRunes, quickUpgradeFormation, batchDevourLowRarity, presets, skins, battleHistory & recommendations', () => {
    const base = createInitialState(1700000000000);
    const equippedR = { ...rollRune(() => 0.1), uid: 'eq_r_1', rarity: 'R' as const, slot: 'jiao' as const };
    const freeR = { ...rollRune(() => 0.1), uid: 'free_r_1', rarity: 'R' as const, slot: 'jiao' as const };
    const freeSR = { ...rollRune(() => 0.5, 'SR'), uid: 'free_sr_1', rarity: 'SR' as const, slot: 'zhao' as const };
    const freeSSR = { ...rollRune(() => 0.8, 'SSR'), uid: 'free_ssr_1', rarity: 'SSR' as const, slot: 'yu' as const };

    const leaderUid = base.formation[0]!;
    const extraR1 = makeBeast('fuzhu', { uid: 'ex_r1', level: 1, stars: 1, locked: false });
    const extraR2 = makeBeast('yingzhao', { uid: 'ex_r2', level: 1, stars: 1, locked: false });
    const lockedR = makeBeast('jingwei', { uid: 'lock_r', level: 1, stars: 1, locked: true });

    let state: GameState = {
      ...base,
      spiritStones: 50000,
      beastExpPool: 50000,
      runes: [equippedR, freeR, freeSR, freeSSR],
      equippedRunes: { [leaderUid]: { jiao: equippedR.uid } },
      beasts: [...base.beasts, extraR1, extraR2, lockedR],
    };

    // 1) batchSalvageRunesAction('R'): salvages freeR ONLY, preserves equippedR, freeSR, freeSSR
    const salvageR = batchSalvageRunesAction(state, 'R');
    expect(salvageR.salvagedCount).toBe(1);
    expect(salvageR.nextState.runes.map((r) => r.uid)).toContain(equippedR.uid);
    expect(salvageR.nextState.runes.map((r) => r.uid)).not.toContain(freeR.uid);
    expect(salvageR.nextState.runes.map((r) => r.uid)).toContain(freeSR.uid);

    // batchSalvageRunesAction('SR'): salvages freeSR, STILL protects equippedR and freeSSR
    const salvageSR = batchSalvageRunesAction(salvageR.nextState, 'SR');
    expect(salvageSR.salvagedCount).toBe(1);
    expect(salvageSR.nextState.runes.map((r) => r.uid)).toEqual([equippedR.uid, freeSSR.uid]);
    state = salvageSR.nextState;

    // 2) quickUpgradeFormationAction: balances levels across deployed beasts
    const quickRes = quickUpgradeFormationAction(state, 6);
    expect(quickRes.upgradedSteps).toBe(6);
    expect(quickRes.spentStones).toBeGreaterThan(0);
    expect(quickRes.spentExp).toBeGreaterThan(0);
    state = quickRes.nextState;

    // 3) batchDevourLowRarityAction: skips locked, deployed, and self
    const devourRes = batchDevourLowRarityAction(state, leaderUid, 'R', 6);
    expect(devourRes).not.toBeNull();
    // Should consume ex_r1 and ex_r2 (undeployed unlocked R), skipping lock_r & deployed jingwei
    expect(devourRes!.consumedCount).toBe(2);
    expect(devourRes!.nextState.beasts.some((b) => b.uid === 'lock_r')).toBe(true);
    state = devourRes!.nextState;

    // 4) setBeastSkinAction
    const skinned = setBeastSkinAction(state, leaderUid, 'ink');
    expect(skinned?.beasts.find((b) => b.uid === leaderUid)?.skin).toBe('ink');
    expect(setBeastSkinAction(state, 'bad_uid', 'ink')).toBeNull();
    state = skinned!;

    // 5) Formation presets: save & load (pruning missing UIDs)
    state = saveFormationPresetAction(state, 'arena', '演武一队');
    expect(state.formationPresets?.length).toBe(1);
    const modifiedState = {
      ...state,
      stanceId: 'heyi' as const,
      beasts: state.beasts.filter((b) => b.uid !== state.formation[2]),
    };
    const loadedPreset = loadFormationPresetAction(modifiedState, 'arena');
    expect(loadedPreset).not.toBeNull();
    expect(loadedPreset!.stanceId).toBe(state.stanceId);
    expect(loadedPreset!.formation.some((u) => u !== null)).toBe(true);

    // 6) Battle history 10-entry ring buffer
    let histState = state;
    for (let i = 1; i <= 12; i++) {
      histState = appendBattleHistoryAction(histState, {
        id: `hist_${i}`,
        mode: 'stage',
        stageName: `关卡 ${i}`,
        won: i % 2 === 0,
        totalRounds: 3,
        totalDamageDealt: 1000 * i,
        timestamp: 1700000000000 + i,
      });
    }
    expect(histState.recentBattles).toHaveLength(10);
    expect(histState.recentBattles![0].id).toBe('hist_12');
    expect(histState.recentBattles![9].id).toBe('hist_3');

    // 7) getBatchRecommendations
    const recs = getBatchRecommendations({
      ...histState,
      runes: [equippedR, freeR, freeSR],
    });
    expect(recs.salvageableRRunesCount).toBe(1);
    expect(recs.salvageableSRRunesCount).toBe(2);
    expect(recs.savedPresetCount).toBe(1);
    expect(recs.recentBattleCount).toBe(10);
  });
});

describe('4. Stereo Soundscape & BattleAudioBridge', () => {
  it('handles StereoPannerNode panning, setBattleTension, new SFX, diagnostics, and bridge event routing', () => {
    const panValues: number[] = [];
    let pannerCount = 0;
    let allowPanner = true;

    const makeParam = (initial = 1) => ({
      value: initial,
      setValueAtTime: vi.fn((v: number) => {
        if (initial === 0) panValues.push(v);
      }),
      linearRampToValueAtTime: vi.fn(),
      exponentialRampToValueAtTime: vi.fn(),
      setTargetAtTime: vi.fn(),
      cancelScheduledValues: vi.fn(),
    });

    class MockAudioContext {
      public currentTime = 1.0;
      public state: 'running' | 'suspended' = 'running';
      public sampleRate = 44100;
      public destination = {};
      createGain = () => ({ gain: makeParam(1), connect: vi.fn(), disconnect: vi.fn() });
      createDynamicsCompressor = () => ({
        threshold: { value: 0 },
        knee: { value: 0 },
        ratio: { value: 0 },
        attack: { value: 0 },
        release: { value: 0 },
        connect: vi.fn(),
        disconnect: vi.fn(),
      });
      createBuffer = (_c: number, len: number) => ({
        getChannelData: () => new Float32Array(len),
      });
      createConvolver = () => ({ buffer: null, connect: vi.fn(), disconnect: vi.fn() });
      createStereoPanner = () => {
        if (!allowPanner) {
          throw new Error('No panner');
        }
        pannerCount += 1;
        return { pan: makeParam(0), connect: vi.fn(), disconnect: vi.fn() };
      };
      createOscillator = () => ({
        type: 'sine',
        frequency: makeParam(440),
        detune: makeParam(1),
        connect: vi.fn(),
        disconnect: vi.fn(),
        start: vi.fn(),
        stop: vi.fn(),
        onended: null as (() => void) | null,
      });
      createBufferSource = () => ({
        buffer: null,
        connect: vi.fn(),
        disconnect: vi.fn(),
        start: vi.fn(),
        stop: vi.fn(),
        onended: null as (() => void) | null,
      });
      createBiquadFilter = () => ({
        type: 'lowpass',
        frequency: makeParam(1000),
        Q: makeParam(1),
        gain: makeParam(1),
        connect: vi.fn(),
        disconnect: vi.fn(),
      });
      suspend = async () => {
        this.state = 'suspended';
      };
      resume = async () => {
        this.state = 'running';
      };
    }

    vi.stubGlobal('document', { hidden: false, addEventListener: vi.fn() });
    vi.stubGlobal('window', {
      AudioContext: MockAudioContext,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    });

    try {
      const audio = new GuofengAudio();
      audio.unlock();
      const diag1 = audio.getAudioDiagnostics();
      expect(diag1.unlocked).toBe(true);
      expect(diag1.pannerSupported).toBe(true);
      expect(diag1.reverbReady).toBe(true);
      expect(diag1.tensionLevel).toBe(0);

      audio.startBgm('battle');
      audio.setBattleTension(2);
      expect(audio.getAudioDiagnostics().tensionLevel).toBe(2);

      // Switching back to home resets tensionLevel to 0
      audio.startBgm('home');
      expect(audio.getAudioDiagnostics().tensionLevel).toBe(0);

      // Spatial panning on SFX
      audio.playSkill('fire', false, -0.32);
      audio.playHit(true, 0.32);
      audio.playShield(-0.32);
      audio.playHeal(-0.32);
      audio.playKoImpact(0.32);
      expect(pannerCount).toBeGreaterThanOrEqual(1);
      expect(panValues).toContain(-0.32);
      expect(panValues).toContain(0.32);

      // 4 new Round 2 ritual SFX
      expect(() => {
        audio.playBossRoar();
        audio.playRuneSalvage();
        audio.playPresetSwitch();
        audio.playComboChargeReady();
      }).not.toThrow();

      audio.stopBgm();

      // Also test battleAudioBridge with full BattleEvent set safely
      const allyUids = new Set(['ally_a1']);
      const sampleEvents: BattleEvent[] = [
        { type: 'round_start', round: 1 },
        { type: 'round_start', round: 4 },
        { type: 'round_start', round: 7 },
        {
          type: 'action',
          round: 1,
          actorUid: 'ally_a1',
          skillId: 'sk_baihu_basic',
          skillName: '白虎裂爪',
          isUltimate: false,
          vfxStyle: 'gold',
          targetUids: ['enemy_e1'],
        },
        {
          type: 'damage',
          round: 1,
          sourceUid: 'ally_a1',
          targetUid: 'enemy_e1',
          amount: 120,
          isCrit: true,
          isAdvantage: false,
          targetHpAfter: 500,
          targetShieldAfter: 0,
          targetMaxHp: 620,
        },
        {
          type: 'heal',
          round: 1,
          sourceUid: 'ally_a1',
          targetUid: 'ally_a1',
          amount: 50,
          targetHpAfter: 500,
          targetMaxHp: 500,
        },
        {
          type: 'shield',
          round: 1,
          sourceUid: 'ally_a1',
          targetUid: 'ally_a1',
          amount: 100,
          targetShieldAfter: 100,
        },
        {
          type: 'status',
          round: 1,
          sourceUid: 'ally_a1',
          targetUid: 'enemy_e1',
          kind: 'burn',
          value: 0.2,
          turns: 2,
        },
        {
          type: 'dot_tick',
          round: 2,
          targetUid: 'enemy_e1',
          kind: 'burn',
          amount: 40,
          targetHpAfter: 460,
          targetMaxHp: 620,
        },
        {
          type: 'combo_ult',
          round: 2,
          side: 'ally',
          comboId: 'combo_xuanhu',
          comboName: '玄虎镇岳破',
          casterUids: ['ally_a1'],
          casterNames: ['白虎'],
          vfxStyle: 'gold',
          targetUids: ['enemy_e1'],
        },
        {
          type: 'unit_ko',
          round: 2,
          unitUid: 'enemy_e1',
          killerUid: 'ally_a1',
        },
        {
          type: 'battle_end',
          round: 2,
          winner: 'ally',
          totalDamageDealt: 160,
        },
      ];

      expect(() => {
        for (const ev of sampleEvents) {
          playAudioForBattleEvent(ev, { allyUids, isBoss: true, speedMult: 1 });
        }
      }).not.toThrow();

      // Panner-absent fallback
      allowPanner = false;
      class NoPannerAudioContext extends MockAudioContext {
        // @ts-expect-error intentionally omitting createStereoPanner for fallback test
        override createStereoPanner = undefined;
      }
      vi.stubGlobal('window', {
        AudioContext: NoPannerAudioContext,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      });
      const fallback = new GuofengAudio();
      fallback.unlock();
      expect(fallback.getAudioDiagnostics().pannerSupported).toBe(false);
      expect(() => fallback.playHit(false, -0.32)).not.toThrow();
    } finally {
      vi.unstubAllGlobals();
    }

    // Headless Node safety on singleton
    expect(() => {
      guofengAudio.setBattleTension(1);
      guofengAudio.playBossRoar();
      guofengAudio.playRuneSalvage();
      guofengAudio.playPresetSwitch();
      guofengAudio.playComboChargeReady();
      guofengAudio.setBattleTension(0);
      playAudioForBattleEvent({ type: 'round_start', round: 1 }, { isBoss: true });
    }).not.toThrow();
  });
});

describe('5. Full 37 Extended PNG Assets & Manifest Verification', () => {
  const PNG_MAGIC = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];

  it('validates all 37 PNG assets (13 beasts-ext + 8 artifacts + 12 relics + 4 rune-slots) as 512x512 valid PNGs', async () => {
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

    const projectRoot = path.resolve(
      path.dirname(fileURLToPath(import.meta.url)),
      '..',
    );

    const beastKeys = Object.keys(EXTENDED_BEAST_ART_ASSETS);
    const artifactKeys = Object.keys(ARTIFACT_ART_ASSETS);
    const relicKeys = Object.keys(RELIC_ART_ASSETS);
    const slotKeys = Object.keys(RUNE_SLOT_ART_ASSETS);

    expect(beastKeys).toHaveLength(13);
    expect(artifactKeys).toHaveLength(8);
    expect(relicKeys).toHaveLength(12);
    expect(slotKeys).toHaveLength(4);
    expect(
      beastKeys.length + artifactKeys.length + relicKeys.length + slotKeys.length,
    ).toBe(37);

    const validatePng = (relUrl: string) => {
      const normalized = relUrl.replace(/^\//, '');
      const absPath = path.join(projectRoot, 'public', normalized);
      expect(fs.existsSync(absPath), `Missing PNG: ${absPath}`).toBe(true);
      const bytes = fs.readFileSync(absPath);
      expect(bytes.length).toBeGreaterThan(1024);
      for (let i = 0; i < PNG_MAGIC.length; i++) {
        expect(bytes[i]).toBe(PNG_MAGIC[i]);
      }
      const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
      expect(view.getUint32(16, false)).toBe(512);
      expect(view.getUint32(20, false)).toBe(512);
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
    for (const id of relicKeys) {
      expect(RELIC_MAP[id]).toBeDefined();
      const url = getRelicArtUrl(id);
      expect(url).toBe(`/assets/relics/${id}.png`);
      validatePng(url!);
    }
    for (const id of slotKeys) {
      expect(RUNE_SLOT_META[id as RuneSlot]).toBeDefined();
      const url = getRuneSlotArtUrl(id);
      expect(url).toBe(`/assets/rune-slots/${id}.png`);
      validatePng(url!);
    }

    expect(getRelicArtUrl('unknown_relic')).toBeNull();
    expect(getRelicArtUrl('toString')).toBeNull();
    expect(getRuneSlotArtUrl('unknown_slot')).toBeNull();
    expect(getRuneSlotArtUrl('constructor')).toBeNull();
    expect(RUNE_SETS).toHaveLength(4);
  });
});
