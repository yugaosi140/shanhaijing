import { describe, expect, it, vi } from 'vitest';
import {
  ARTIFACT_ART_ASSETS,
  BEAST_ART_ASSETS,
  BRAND_ART_ASSETS,
  FACTION_EMBLEM_ASSETS,
  ITEM_ART_ASSETS,
  RELIC_ART_ASSETS,
  RUNE_SET_ART_ASSETS,
  RUNE_SLOT_ART_ASSETS,
  SCENE_ART_ASSETS,
  STANCE_ART_ASSETS,
  getArtifactArtUrl,
  getBeastArtUrl,
  getFactionEmblemUrl,
  getItemArtUrl,
  getRelicArtUrl,
  getRuneSetArtUrl,
  getRuneSlotArtUrl,
  getSceneArtUrl,
  getStanceArtUrl,
} from '../src/assets/artManifest';
import { playAudioForBattleEvent } from '../src/audio/battleAudioBridge';
import {
  ARTIFACTS,
  BEASTS,
  CHAPTER_STAGES,
  RELICS,
  RUNE_SLOT_META,
  STANCE_MAP,
} from '../src/data';
import {
  analyzeBattle,
  computeBattleStateAtEvent,
  generateBattleHighlights,
  getNextEvolutionPreview,
  getSummonRateBreakdown,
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
import { createInitialState } from '../src/state/gameActions';
import {
  SAVE_BACKUP_KEYS,
  SAVE_CODE_V2_PREFIX,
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
  BeastSkin,
  FormationPresetId,
  OwnedBeast,
  OwnedRune,
  RuneSlot,
} from '../src/types/game';

interface NodeFsSubset {
  existsSync(p: string): boolean;
  readFileSync(p: string): Uint8Array;
}

interface NodePathSubset {
  dirname(p: string): string;
  resolve(...paths: string[]): string;
  join(...paths: string[]): string;
}

interface NodeUrlSubset {
  fileURLToPath(url: string): string;
}

async function getNodeHelpers(): Promise<{
  fs: NodeFsSubset;
  path: NodePathSubset;
  rootDir: string;
}> {
  const fsMod = (await import(/* @vite-ignore */ 'node:' + 'fs')) as NodeFsSubset;
  const pathMod = (await import(/* @vite-ignore */ 'node:' + 'path')) as NodePathSubset;
  const urlMod = (await import(/* @vite-ignore */ 'node:' + 'url')) as NodeUrlSubset;
  const thisFile = urlMod.fileURLToPath(import.meta.url);
  const rootDir = pathMod.resolve(pathMod.dirname(thisFile), '..');
  return { fs: fsMod, path: pathMod, rootDir };
}

function assertValidPngFile(fsMod: NodeFsSubset, filePath: string): void {
  expect(fsMod.existsSync(filePath)).toBe(true);
  const buf = fsMod.readFileSync(filePath);
  expect(buf.length).toBeGreaterThan(1024);
  // PNG magic header: 89 50 4E 47 0D 0A 1A 0A
  expect(buf[0]).toBe(0x89);
  expect(buf[1]).toBe(0x50);
  expect(buf[2]).toBe(0x4e);
  expect(buf[3]).toBe(0x47);
  expect(buf[4]).toBe(0x0d);
  expect(buf[5]).toBe(0x0a);
  expect(buf[6]).toBe(0x1a);
  expect(buf[7]).toBe(0x0a);
}

function makeTestBeast(
  uid: string,
  templateId: string,
  overrides: Partial<OwnedBeast> = {},
): OwnedBeast {
  return {
    uid,
    templateId,
    level: 5,
    exp: 0,
    stars: 1,
    evolution: 0,
    devourCount: 0,
    devourBonusPct: 0,
    obtainedAt: 1700000000000,
    ...overrides,
  };
}

function makeTestRune(
  uid: string,
  slot: RuneSlot,
  rarity: OwnedRune['rarity'],
): OwnedRune {
  return {
    uid,
    slot,
    setId: 'pojun',
    rarity,
    level: 1,
    mainStat: { atk: 30 },
    obtainedAt: 1700000000000,
  };
}

function encodeBareBase64(text: string): string {
  const bytes = new TextEncoder().encode(text);
  let bin = '';
  for (let i = 0; i < bytes.length; i++) {
    bin += String.fromCharCode(bytes[i]);
  }
  return btoa(bin);
}

describe('Round 3 Integration Suite', () => {
  it('verifies core Round 3 backing APIs (analytics, rates, v2 save, batch recommendations) are headless-safe', () => {
    const state = createInitialState(1700000000000);
    const code = encodeVersionedSaveCode(state);
    expect(code.startsWith('SHJ2:')).toBe(true);
    expect(decodeSaveCodeSafe(code)?.beasts.length).toBe(state.beasts.length);

    const diag = getSaveDiagnostics(state);
    expect(diag.beastCount).toBe(state.beasts.length);

    const recs = getBatchRecommendations(state);
    expect(recs.salvageableRRunesCount).toBeGreaterThanOrEqual(0);

    const rates = getSummonRateBreakdown(state.pityCounter);
    expect(rates.entries).toHaveLength(5);

    const snap = simulateBattle(state.beasts, CHAPTER_STAGES[0], 3, 2026);
    const report = analyzeBattle(snap);
    const highlights = generateBattleHighlights(snap);
    expect(report.mvpAllyUid).toBeTruthy();
    expect(highlights.length).toBeGreaterThanOrEqual(3);
  });

  it('verifies artManifest.ts single-source re-exports and valid PNG files for 12 relics and 4 rune slots', async () => {
    const { fs, path, rootDir } = await getNodeHelpers();
    const publicDir = path.resolve(rootDir, 'public');

    // Re-exports from brandArtPack & extendedArtPack via artManifest.ts
    expect(BRAND_ART_ASSETS.appIcon192).toContain('icon-192.png');
    expect(BRAND_ART_ASSETS.appIcon512).toContain('icon-512.png');
    expect(BRAND_ART_ASSETS.splashCover).toContain('splash-cover.png');
    expect(Object.keys(FACTION_EMBLEM_ASSETS)).toHaveLength(5);
    expect(Object.keys(STANCE_ART_ASSETS)).toHaveLength(4);
    expect(Object.keys(RUNE_SET_ART_ASSETS)).toHaveLength(4);
    expect(getFactionEmblemUrl('sihai')).toContain('faction-sihai.png');
    expect(getStanceArtUrl('bagua')).toContain('stance-bagua.png');
    expect(getRuneSetArtUrl('pojun')).toContain('rune-pojun.png');

    // 12 relics
    expect(RELICS).toHaveLength(12);
    expect(Object.keys(RELIC_ART_ASSETS)).toHaveLength(12);
    for (const relic of RELICS) {
      const url = getRelicArtUrl(relic.id);
      expect(url).not.toBeNull();
      expect(url).toBe(RELIC_ART_ASSETS[relic.id]);
      const diskPath = path.join(publicDir, url!.replace(/^\//, ''));
      assertValidPngFile(fs, diskPath);
    }
    expect(getRelicArtUrl('relic_nonexistent')).toBeNull();

    // 4 rune slots
    const slots = Object.keys(RUNE_SLOT_META) as RuneSlot[];
    expect(slots).toHaveLength(4);
    expect(Object.keys(RUNE_SLOT_ART_ASSETS)).toHaveLength(4);
    for (const slot of slots) {
      const url = getRuneSlotArtUrl(slot);
      expect(url).not.toBeNull();
      expect(url).toBe(RUNE_SLOT_ART_ASSETS[slot]);
      const diskPath = path.join(publicDir, url!.replace(/^\//, ''));
      assertValidPngFile(fs, diskPath);
    }
    expect(getRuneSlotArtUrl('invalid_slot')).toBeNull();
  });

  it('verifies analyzeBattle, generateBattleHighlights, computeBattleStateAtEvent, and playAudioForBattleEvent headless safety', () => {
    const base = createInitialState(1700000000000);
    const strongBeasts: OwnedBeast[] = [
      makeTestBeast('ally_1', 'xuanwu', { level: 18, stars: 3, evolution: 1 }),
      makeTestBeast('ally_2', 'qinglong', { level: 18, stars: 3, evolution: 1 }),
      makeTestBeast('ally_3', 'zhuque', { level: 18, stars: 3, evolution: 1 }),
      makeTestBeast('ally_4', 'baihu', { level: 18, stars: 3, evolution: 1 }),
      makeTestBeast('ally_5', 'jingwei', { level: 18, stars: 3, evolution: 1 }),
    ];
    const snap = simulateBattle(strongBeasts, CHAPTER_STAGES[2], 3, 98765, {
      stance: STANCE_MAP[base.stanceId],
    });

    const report = analyzeBattle(snap);
    expect(report.winner).toBe(snap.winner);
    expect(report.totalRounds).toBe(snap.totalRounds);
    expect(report.totalDamageDealt).toBe(snap.totalDamageDealt);
    expect(report.allies).toHaveLength(snap.initialAllies.length);
    expect(report.enemies).toHaveLength(snap.initialEnemies.length);
    expect(report.mvpAllyUid).toBeTruthy();
    expect(report.mvpEnemyUid).toBeTruthy();
    expect(report.turningPointRound).toBeGreaterThanOrEqual(1);
    expect(report.turningPointRound).toBeLessThanOrEqual(Math.max(1, report.totalRounds));

    const highlights = generateBattleHighlights(snap);
    expect(highlights.length).toBeGreaterThanOrEqual(3);
    expect(highlights.length).toBeLessThanOrEqual(6);
    expect(highlights.some((h) => h.includes(`第 ${report.turningPointRound} 回合`))).toBe(true);

    // Replay stepping via computeBattleStateAtEvent across start, mid, end, and invalid indices
    const frameStart = computeBattleStateAtEvent(snap, 0);
    expect(frameStart.eventIndex).toBe(0);
    expect(frameStart.lastEvent).toBeNull();
    expect(frameStart.allies.every((a) => a.hp === a.maxHp)).toBe(true);

    const midIdx = Math.floor(snap.events.length / 2);
    const frameMid = computeBattleStateAtEvent(snap, midIdx);
    expect(frameMid.eventIndex).toBe(midIdx);
    expect(frameMid.lastEvent).toEqual(snap.events[midIdx - 1]);

    const frameEnd = computeBattleStateAtEvent(snap, snap.events.length);
    expect(frameEnd.eventIndex).toBe(snap.events.length);
    expect(frameEnd.round).toBeGreaterThanOrEqual(1);

    expect(computeBattleStateAtEvent(snap, Number.NaN).eventIndex).toBe(0);
    expect(computeBattleStateAtEvent(snap, -10).eventIndex).toBe(0);
    expect(computeBattleStateAtEvent(snap, 999999).eventIndex).toBe(snap.events.length);

    // Audio bridge over real battle events + full synthetic event matrix in headless mode
    const allyUids = new Set(snap.initialAllies.map((u) => u.uid));
    for (const ev of snap.events) {
      expect(() =>
        playAudioForBattleEvent(ev, { allyUids, isBoss: true, speedMult: 2 }),
      ).not.toThrow();
    }

    const syntheticEvents: BattleEvent[] = [
      { type: 'round_start', round: 1 },
      { type: 'round_start', round: 4 },
      { type: 'round_start', round: 8 },
      {
        type: 'action',
        round: 1,
        actorUid: 'ally_1',
        skillId: 's1',
        skillName: '玄波',
        isUltimate: true,
        vfxStyle: 'water',
        targetUids: ['enemy_1'],
      },
      {
        type: 'damage',
        round: 1,
        sourceUid: 'ally_1',
        targetUid: 'enemy_1',
        amount: 320,
        isCrit: true,
        isAdvantage: true,
        targetHpAfter: 500,
        targetShieldAfter: 0,
        targetMaxHp: 820,
      },
      {
        type: 'heal',
        round: 2,
        sourceUid: 'ally_5',
        targetUid: 'ally_1',
        amount: 150,
        targetHpAfter: 900,
        targetMaxHp: 1000,
      },
      {
        type: 'shield',
        round: 2,
        sourceUid: 'ally_1',
        targetUid: 'ally_1',
        amount: 200,
        targetShieldAfter: 200,
      },
      {
        type: 'status',
        round: 2,
        sourceUid: 'ally_3',
        targetUid: 'enemy_1',
        kind: 'burn',
        value: 80,
        turns: 2,
      },
      {
        type: 'status',
        round: 2,
        sourceUid: 'ally_1',
        targetUid: 'ally_2',
        kind: 'buff_atk',
        value: 20,
        turns: 2,
      },
      {
        type: 'dot_tick',
        round: 3,
        targetUid: 'enemy_1',
        kind: 'burn',
        amount: 80,
        targetHpAfter: 420,
        targetMaxHp: 820,
      },
      {
        type: 'combo_ult',
        round: 3,
        side: 'ally',
        comboId: 'combo_sixiang',
        comboName: '四象归一',
        casterUids: ['ally_1', 'ally_2'],
        casterNames: ['玄武', '青龙'],
        vfxStyle: 'gold',
        targetUids: ['enemy_1'],
      },
      { type: 'unit_ko', round: 3, unitUid: 'enemy_1', killerUid: 'ally_2' },
      { type: 'battle_end', round: 3, winner: 'ally', totalDamageDealt: 1200 },
    ];
    for (const ev of syntheticEvents) {
      expect(() =>
        playAudioForBattleEvent(ev, { allyUids, isBoss: true, speedMult: 1 }),
      ).not.toThrow();
    }
  });

  it('verifies batch actions, presets, history, evolution preview, recommendations, and summon rate boundaries', () => {
    const base = createInitialState(1700000000000);
    const deployedUid = base.formation.find((u): u is string => Boolean(u))!;

    // 1. batchSalvageRunesAction: never salvage equipped runes, keeps SSR+
    const equippedR = makeTestRune('r_eq_r', 'jiao', 'R');
    const freeR = makeTestRune('r_free_r', 'zhao', 'R');
    const freeSR = makeTestRune('r_free_sr', 'yu', 'SR');
    const freeSSR = makeTestRune('r_free_ssr', 'jia', 'SSR');

    const runeState = {
      ...base,
      runes: [equippedR, freeR, freeSR, freeSSR],
      equippedRunes: { [deployedUid]: { jiao: equippedR.uid } },
    };

    const salvageR = batchSalvageRunesAction(runeState, 'R');
    expect(salvageR.salvagedCount).toBe(1);
    expect(salvageR.spiritStones).toBeGreaterThan(0);
    expect(salvageR.nextState.runes.map((r) => r.uid)).toEqual([
      equippedR.uid,
      freeSR.uid,
      freeSSR.uid,
    ]);

    const salvageSR = batchSalvageRunesAction(salvageR.nextState, 'SR');
    expect(salvageSR.salvagedCount).toBe(1);
    expect(salvageSR.nextState.runes.map((r) => r.uid)).toEqual([
      equippedR.uid,
      freeSSR.uid,
    ]);

    const salvageEmpty = batchSalvageRunesAction(salvageSR.nextState, 'SR');
    expect(salvageEmpty.salvagedCount).toBe(0);
    expect(salvageEmpty.nextState).toBe(salvageSR.nextState);

    // 2. quickUpgradeFormationAction: normal & invalid boundaries
    const richState = {
      ...base,
      spiritStones: 50000,
      beastExpPool: 50000,
    };
    const quickUp = quickUpgradeFormationAction(richState, 5);
    expect(quickUp.upgradedSteps).toBe(5);
    expect(quickUp.spentStones).toBeGreaterThan(0);
    expect(quickUp.spentExp).toBeGreaterThan(0);

    expect(quickUpgradeFormationAction(richState, Number.NaN).upgradedSteps).toBe(0);
    expect(quickUpgradeFormationAction(richState, -3).upgradedSteps).toBe(0);
    expect(
      quickUpgradeFormationAction(
        { ...richState, formation: [null, null, null, null, null] },
        5,
      ).upgradedSteps,
    ).toBe(0);

    // 3. batchDevourLowRarityAction: skips self, locked, deployed; handles invalid inputs
    const targetBeast = base.beasts[0];
    const fodderR1 = makeTestBeast('fodder_r1', 'fuzhu', { locked: false });
    const fodderR2 = makeTestBeast('fodder_r2', 'qinyuan', { locked: false });
    const lockedR = makeTestBeast('fodder_locked', 'fuzhu', { locked: true });
    const deployedFodder = makeTestBeast('fodder_deployed', 'fuzhu', { locked: false });

    const devourState = {
      ...base,
      beasts: [...base.beasts, fodderR1, fodderR2, lockedR, deployedFodder],
      formation: [
        targetBeast.uid,
        deployedFodder.uid,
        base.formation[2] ?? null,
        base.formation[3] ?? null,
        null,
      ],
    };

    const devourRes = batchDevourLowRarityAction(devourState, targetBeast.uid, 'R', 6);
    expect(devourRes).not.toBeNull();
    expect(devourRes!.consumedCount).toBe(2);
    expect(devourRes!.nextState.beasts.some((b) => b.uid === lockedR.uid)).toBe(true);
    expect(devourRes!.nextState.beasts.some((b) => b.uid === deployedFodder.uid)).toBe(true);
    expect(devourRes!.nextState.beasts.some((b) => b.uid === fodderR1.uid)).toBe(false);

    expect(batchDevourLowRarityAction(devourState, 'unknown_uid', 'R', 6)).toBeNull();
    expect(batchDevourLowRarityAction(devourState, targetBeast.uid, 'R', Number.NaN)).toBeNull();
    expect(batchDevourLowRarityAction(devourState, targetBeast.uid, 'R', -2)).toBeNull();
    expect(batchDevourLowRarityAction(base, targetBeast.uid, 'R', 6)).toBeNull();

    // 4. setBeastSkinAction: classic/gilded/ink + invalid boundaries
    let skinState = setBeastSkinAction(base, targetBeast.uid, 'gilded');
    expect(skinState?.beasts.find((b) => b.uid === targetBeast.uid)?.skin).toBe('gilded');
    skinState = setBeastSkinAction(skinState!, targetBeast.uid, 'ink');
    expect(skinState?.beasts.find((b) => b.uid === targetBeast.uid)?.skin).toBe('ink');
    expect(setBeastSkinAction(base, 'unknown_uid', 'classic')).toBeNull();
    expect(setBeastSkinAction(base, targetBeast.uid, 'invalid' as BeastSkin)).toBeNull();

    // 5. saveFormationPresetAction & loadFormationPresetAction
    const withPreset = saveFormationPresetAction(
      { ...base, stanceId: 'fengshi', equippedArtifactId: 'donghuangzhong' },
      'arena',
      '  演武奇阵  ',
    );
    expect(withPreset.formationPresets).toHaveLength(1);
    expect(withPreset.formationPresets![0].name).toBe('演武奇阵');

    // Mutate state before loading preset: change stance, unequip artifact, drop one beast
    const mutatedBeforeLoad = {
      ...withPreset,
      stanceId: 'bagua' as const,
      equippedArtifactId: null,
      formation: [null, null, null, null, null],
      beasts: withPreset.beasts.slice(0, 1),
    };
    const loaded = loadFormationPresetAction(mutatedBeforeLoad, 'arena');
    expect(loaded).not.toBeNull();
    expect(loaded!.stanceId).toBe('fengshi');
    expect(loaded!.equippedArtifactId).toBe('donghuangzhong');
    expect(loaded!.formation.filter(Boolean).length).toBeGreaterThanOrEqual(1);

    expect(loadFormationPresetAction(base, 'boss')).toBeNull();
    expect(
      saveFormationPresetAction(base, 'invalid_id' as FormationPresetId),
    ).toBe(base);

    // 6. appendBattleHistoryAction: 10-item ring buffer + boundary clamping
    let historyState = base;
    for (let i = 1; i <= 12; i++) {
      historyState = appendBattleHistoryAction(historyState, {
        id: `bh_${i}`,
        mode: 'stage',
        stageName: `第${i}战`,
        won: i % 2 === 0,
        totalRounds: i === 12 ? Number.NaN : i,
        totalDamageDealt: i === 12 ? -500 : i * 100,
        timestamp: 1700000000000 + i,
        mvpTemplateId: 'qinglong',
      });
    }
    expect(historyState.recentBattles).toHaveLength(10);
    expect(historyState.recentBattles![0].id).toBe('bh_12');
    expect(historyState.recentBattles![0].totalRounds).toBe(1);
    expect(historyState.recentBattles![0].totalDamageDealt).toBe(0);
    expect(historyState.recentBattles![9].id).toBe('bh_3');

    // 7. getNextEvolutionPreview, getBatchRecommendations, getSummonRateBreakdown
    const evo0 = getNextEvolutionPreview(
      makeTestBeast('e0', 'qinglong', { evolution: 0, devourCount: 1 }),
    );
    expect(evo0.canEvolve).toBe(true);
    expect(evo0.nextStage).toBe(1);
    expect(evo0.requiredDevourCount).toBe(2);
    expect(evo0.remainingDevours).toBe(1);

    const evoMax = getNextEvolutionPreview(
      makeTestBeast('e3', 'qinglong', { evolution: 3, devourCount: 12 }),
    );
    expect(evoMax.isMaxEvolution).toBe(true);
    expect(evoMax.canEvolve).toBe(false);
    expect(evoMax.nextStage).toBeNull();

    const evoNaN = getNextEvolutionPreview(
      makeTestBeast('e_nan', 'qinglong', {
        evolution: Number.NaN as never,
        devourCount: -4,
      }),
    );
    expect(evoNaN.currentStage).toBe(0);
    expect(evoNaN.remainingDevours).toBe(2);

    const recs = getBatchRecommendations({
      ...runeState,
      beasts: devourState.beasts,
      formation: devourState.formation,
      formationPresets: withPreset.formationPresets,
      recentBattles: historyState.recentBattles,
    });
    expect(recs.salvageableRRunesCount).toBe(1);
    expect(recs.salvageableSRRunesCount).toBe(2);
    expect(recs.devourableRFodderCount).toBe(2);
    expect(recs.savedPresetCount).toBe(1);
    expect(recs.recentBattleCount).toBe(10);

    const normalRates = getSummonRateBreakdown(0);
    expect(normalRates.isPityReady).toBe(false);
    expect(normalRates.pullsRemaining).toBe(50);

    const pityReadyRates = getSummonRateBreakdown(49);
    expect(pityReadyRates.isPityReady).toBe(true);
    expect(pityReadyRates.pullsRemaining).toBe(1);
    expect(pityReadyRates.rates.R).toBe(0);
    expect(pityReadyRates.rates.UR + pityReadyRates.rates.SP).toBeCloseTo(1, 5);

    const nanRates = getSummonRateBreakdown(Number.NaN);
    expect(nanRates.currentPity).toBe(0);
    const negRates = getSummonRateBreakdown(-10);
    expect(negRates.currentPity).toBe(0);
    const overRates = getSummonRateBreakdown(999);
    expect(overRates.currentPity).toBe(49);
    expect(overRates.isPityReady).toBe(true);
  });

  it('verifies SHJ2 checksum tamper resistance, v1 compatibility, and rolling localStorage backup recovery', () => {
    const state1 = createInitialState(1700000000000);
    const state2 = {
      ...state1,
      spiritStones: 99999,
      jade: 8888,
    };

    // 1. SHJ2 encode & decode roundtrip
    const v2Code = encodeVersionedSaveCode(state1);
    expect(v2Code.startsWith(SAVE_CODE_V2_PREFIX)).toBe(true);
    const decodedV2 = decodeSaveCodeSafe(v2Code);
    expect(decodedV2).not.toBeNull();
    expect(decodedV2!.spiritStones).toBe(state1.spiritStones);

    // 2. Tamper detection on SHJ2
    const rest = v2Code.slice(SAVE_CODE_V2_PREFIX.length);
    const colonIdx = rest.indexOf(':');
    const checksum = rest.slice(0, colonIdx);
    const payload = rest.slice(colonIdx + 1);
    const badChecksum = `${checksum[0] === '0' ? '1' : '0'}${checksum.slice(1)}`;
    expect(decodeSaveCodeSafe(`${SAVE_CODE_V2_PREFIX}${badChecksum}:${payload}`)).toBeNull();

    const tamperedPayload = `${payload.slice(0, -2)}${payload.slice(-2, -1) === 'A' ? 'B' : 'A'}=`;
    expect(decodeSaveCodeSafe(`${SAVE_CODE_V2_PREFIX}${checksum}:${tamperedPayload}`)).toBeNull();
    expect(decodeSaveCodeSafe(`${SAVE_CODE_V2_PREFIX}${checksum}:${payload.slice(0, 12)}`)).toBeNull();
    expect(decodeSaveCodeSafe(`${SAVE_CODE_V2_PREFIX}bad`)).toBeNull();
    expect(decodeSaveCodeSafe('')).toBeNull();
    expect(decodeSaveCodeSafe('   ')).toBeNull();

    // 3. v1 bare Base64 compatibility
    const v1Code = encodeBareBase64(JSON.stringify(state2));
    expect(v1Code.startsWith(SAVE_CODE_V2_PREFIX)).toBe(false);
    const decodedV1 = decodeSaveCodeSafe(v1Code);
    expect(decodedV1).not.toBeNull();
    expect(decodedV1!.spiritStones).toBe(99999);
    expect(decodedV1!.jade).toBe(8888);

    // Headless (no window.localStorage) safety
    expect(saveRollingBackup(state1)).toBe(false);
    expect(recoverLatestBackup()).toBeNull();
    const headlessDiag = getSaveDiagnostics(state1);
    expect(headlessDiag.hasBackup1).toBe(false);
    expect(headlessDiag.hasBackup2).toBe(false);
    expect(headlessDiag.checksum).toBe(computeSaveChecksum(JSON.stringify(state1)));
    expect(headlessDiag.estimatedByteSize).toBeGreaterThan(100);

    // 4. Rolling backup & recovery with mocked window.localStorage
    const store = new Map<string, string>();
    const mockStorage = {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => {
        store.set(key, String(value));
      },
      removeItem: (key: string) => {
        store.delete(key);
      },
      clear: () => {
        store.clear();
      },
      key: (idx: number) => Array.from(store.keys())[idx] ?? null,
      get length() {
        return store.size;
      },
    };

    vi.stubGlobal('window', { localStorage: mockStorage });
    try {
      expect(saveRollingBackup(state1)).toBe(true);
      const diagAfter1 = getSaveDiagnostics(state1);
      expect(diagAfter1.hasBackup1).toBe(true);
      expect(diagAfter1.hasBackup2).toBe(false);

      // Second save rotates state1 -> backup_2 and puts state2 in backup_1
      expect(saveRollingBackup(state2)).toBe(true);
      const diagAfter2 = getSaveDiagnostics(state2);
      expect(diagAfter2.hasBackup1).toBe(true);
      expect(diagAfter2.hasBackup2).toBe(true);

      const latest = recoverLatestBackup();
      expect(latest).not.toBeNull();
      expect(latest!.spiritStones).toBe(99999);

      // Corrupt backup_1 -> falls back cleanly to backup_2 (state1)
      store.set(SAVE_BACKUP_KEYS[0], '{corrupted-json');
      const fallback = recoverLatestBackup();
      expect(fallback).not.toBeNull();
      expect(fallback!.spiritStones).toBe(state1.spiritStones);

      // Corrupt backup_2 too -> returns null safely
      store.set(SAVE_BACKUP_KEYS[1], JSON.stringify({ version: 1, beasts: [] }));
      expect(recoverLatestBackup()).toBeNull();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('verifies all 64 unified artManifest.ts assets (32 beasts + 8 artifacts + 12 relics + 4 rune-slots + 7 scenes + 1 egg) exist with valid headers', async () => {
    const { fs, path, rootDir } = await getNodeHelpers();
    const publicDir = path.resolve(rootDir, 'public');
    const JPG_MAGIC = [0xff, 0xd8, 0xff];

    const assertValidAsset = (url: string) => {
      const normalized = url.replace(/^\//, '');
      const diskPath = path.join(publicDir, normalized);
      if (normalized.endsWith('.png')) {
        assertValidPngFile(fs, diskPath);
      } else {
        expect(fs.existsSync(diskPath), `Missing JPG: ${diskPath}`).toBe(true);
        const buf = fs.readFileSync(diskPath);
        expect(buf.length).toBeGreaterThan(1024);
        expect(buf[0]).toBe(JPG_MAGIC[0]);
        expect(buf[1]).toBe(JPG_MAGIC[1]);
        expect(buf[2]).toBe(JPG_MAGIC[2]);
      }
    };

    const sceneKeys = Object.keys(SCENE_ART_ASSETS) as (keyof typeof SCENE_ART_ASSETS)[];
    const itemKeys = Object.keys(ITEM_ART_ASSETS) as (keyof typeof ITEM_ART_ASSETS)[];
    expect(Object.keys(BEAST_ART_ASSETS)).toHaveLength(32);
    expect(Object.keys(ARTIFACT_ART_ASSETS)).toHaveLength(8);
    expect(Object.keys(RELIC_ART_ASSETS)).toHaveLength(12);
    expect(Object.keys(RUNE_SLOT_ART_ASSETS)).toHaveLength(4);
    expect(sceneKeys).toHaveLength(7);
    expect(itemKeys).toHaveLength(1);

    for (const beast of BEASTS) {
      const url = getBeastArtUrl(beast.id);
      expect(url).toBeTruthy();
      assertValidAsset(url!);
    }
    for (const art of ARTIFACTS) {
      const url = getArtifactArtUrl(art.id);
      expect(url).toBeTruthy();
      assertValidAsset(url!);
    }
    for (const relic of RELICS) {
      const url = getRelicArtUrl(relic.id);
      expect(url).toBeTruthy();
      assertValidAsset(url!);
    }
    for (const slot of Object.keys(RUNE_SLOT_META) as RuneSlot[]) {
      const url = getRuneSlotArtUrl(slot);
      expect(url).toBeTruthy();
      assertValidAsset(url!);
    }
    for (const sk of sceneKeys) {
      const url = getSceneArtUrl(sk);
      expect(url).toBeTruthy();
      assertValidAsset(url);
    }
    for (const ik of itemKeys) {
      const url = getItemArtUrl(ik);
      expect(url).toBeTruthy();
      assertValidAsset(url);
    }

    expect(getBeastArtUrl('toString')).toBeNull();
    expect(getArtifactArtUrl('constructor')).toBeNull();
  });
});
