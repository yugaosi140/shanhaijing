import { describe, expect, it } from 'vitest';

interface NodeFsSubset {
  existsSync(p: string): boolean;
  readFileSync(p: string): Uint8Array;
  readFileSync(p: string, enc: 'utf8'): string;
}

interface NodePathSubset {
  dirname(p: string): string;
  resolve(...paths: string[]): string;
  join(...paths: string[]): string;
}

interface NodeUrlSubset {
  fileURLToPath(url: string): string;
}

async function getNodeHelpers(): Promise<{ fs: NodeFsSubset; path: NodePathSubset; rootDir: string }> {
  const fsMod = (await import(/* @vite-ignore */ 'node:' + 'fs')) as NodeFsSubset;
  const pathMod = (await import(/* @vite-ignore */ 'node:' + 'path')) as NodePathSubset;
  const urlMod = (await import(/* @vite-ignore */ 'node:' + 'url')) as NodeUrlSubset;
  const thisFile = urlMod.fileURLToPath(import.meta.url);
  const rootDir = pathMod.resolve(pathMod.dirname(thisFile), '..');
  return { fs: fsMod, path: pathMod, rootDir };
}
import {
  getArtifactArtUrl,
  getBeastArtUrl,
  getItemArtUrl,
  getSceneArtUrl,
} from '../src/assets/artManifest';
import {
  BRAND_ART_ASSETS,
  FACTION_EMBLEM_ASSETS,
  RUNE_SET_ART_ASSETS,
  STANCE_ART_ASSETS,
  getFactionEmblemUrl,
  getRuneSetArtUrl,
  getStanceArtUrl,
} from '../src/assets/brandArtPack';
import {
  ARENA_RIVALS,
  ARTIFACT_MAP,
  ARTIFACTS,
  BEASTS,
  BEAST_BUILD_GUIDES,
  BEAST_MAP,
  BONDS,
  CHAPTER_CHRONICLES,
  CHAPTER_STAGES,
  QUESTS,
  RECOMMENDED_LINEUPS,
  RUNE_SET_MAP,
  STANCE_MAP,
  getArenaStageFromRival,
  getSecretRealmStage,
  getTowerStage,
  getWorldBossStage,
} from '../src/data';
import { initPwaSupport, registerServiceWorker } from '../src/pwa/registerSw';
import { claimAllQuestsAction, createInitialState } from '../src/state/gameActions';
import {
  analyzeCollectionGap,
  calculateArtifactUpgradePlan,
  calculateLevelUpPlan,
  calculateStarUpPlan,
  recommendCounterFormation,
  simulateProgressionEconomy,
  simulateStageClearReadiness,
} from '../src/strategy';
import type { OwnedBeast } from '../src/types/game';

function makeBeast(templateId: string, overrides: Partial<OwnedBeast> = {}): OwnedBeast {
  return {
    uid: `l3_${templateId}_${Math.random().toString(36).slice(2, 7)}`,
    templateId,
    level: 15,
    exp: 0,
    stars: 2,
    evolution: 1,
    devourCount: 0,
    devourBonusPct: 0,
    obtainedAt: 1700000000000,
    ...overrides,
  };
}

function assertValidImageFile(fsMod: NodeFsSubset, filePath: string) {
  expect(fsMod.existsSync(filePath)).toBe(true);
  const buf = fsMod.readFileSync(filePath);
  expect(buf.length).toBeGreaterThan(1024);
  const isPng =
    buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47;
  const isJpg = buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff;
  expect(isPng || isJpg).toBe(true);
}

function assertValidPngFile(fsMod: NodeFsSubset, filePath: string) {
  expect(fsMod.existsSync(filePath)).toBe(true);
  const buf = fsMod.readFileSync(filePath);
  expect(buf.length).toBeGreaterThan(1024);
  // PNG magic header: 89 50 4E 47 0D 0A 1A 0A
  expect(buf[0]).toBe(0x89);
  expect(buf[1]).toBe(0x50);
  expect(buf[2]).toBe(0x4e);
  expect(buf[3]).toBe(0x47);
}

describe('Line 3 Content Expansion & Defensive Guards', () => {
  it('has 22 bonds covering every one of the 32 beasts in synergy bonds', () => {
    expect(BONDS).toHaveLength(22);
    const bondIds = new Set(BONDS.map((b) => b.id));
    expect(bondIds.size).toBe(22);

    const coveredBySynergy = new Set<string>();
    for (const bond of BONDS) {
      if (bond.type === 'synergy') {
        for (const id of bond.requiredTemplateIds ?? []) {
          expect(BEAST_MAP[id]).toBeDefined();
          coveredBySynergy.add(id);
        }
      }
    }
    for (const beast of BEASTS) {
      expect(coveredBySynergy.has(beast.id)).toBe(true);
    }
  });

  it('has 26 unique quests and keeps initial state claimAll count at 0', () => {
    expect(QUESTS).toHaveLength(26);
    const ids = new Set(QUESTS.map((q) => q.id));
    expect(ids.size).toBe(26);

    const init = createInitialState(1700000000000);
    expect(claimAllQuestsAction(init).count).toBe(0);
  });

  it('includes xingtian in ARENA_RIVALS and ensures unique slots 0..4 across chapters and arena', () => {
    const arenaIds = new Set(
      ARENA_RIVALS.flatMap((r) => r.enemies.map((e) => e.templateId)),
    );
    for (const beast of BEASTS) {
      expect(arenaIds.has(beast.id)).toBe(true);
    }

    for (const stage of CHAPTER_STAGES) {
      const slots = stage.enemies.map((e) => e.slotIndex);
      expect(new Set(slots).size).toBe(slots.length);
      for (const s of slots) {
        expect(s).toBeGreaterThanOrEqual(0);
        expect(s).toBeLessThanOrEqual(4);
      }
    }

    for (const rival of ARENA_RIVALS) {
      const slots = rival.enemies.map((e) => e.slotIndex);
      expect(new Set(slots).size).toBe(slots.length);
      const stage = getArenaStageFromRival(rival);
      expect(stage.rewards.spiritStones).toBeGreaterThan(0);
    }
  });

  it('handles NaN, negative, Infinity, and invalid difficulty safely in stage generators', () => {
    const tNaN = getTowerStage(Number.NaN);
    const tNeg = getTowerStage(-10);
    const tInf = getTowerStage(Number.POSITIVE_INFINITY);
    expect(tNaN.stageIndex).toBe(1);
    expect(tNeg.stageIndex).toBe(1);
    expect(tInf.stageIndex).toBe(1);

    const wbNaN = getWorldBossStage(Number.NaN);
    expect(wbNaN.isBoss).toBe(true);
    expect(wbNaN.enemies.length).toBeGreaterThanOrEqual(3);

    const srInvalid = getSecretRealmStage(
      Number.NaN,
      'battle',
      Number.NaN,
      'invalid' as never,
    );
    expect(srInvalid.enemies.length).toBeGreaterThan(0);
    expect(srInvalid.id).toContain('realm_normal_l0_');
  });

  it('validates RECOMMENDED_LINEUPS, CHAPTER_CHRONICLES, and all 32 BEAST_BUILD_GUIDES', () => {
    expect(RECOMMENDED_LINEUPS).toHaveLength(6);
    for (const lineup of RECOMMENDED_LINEUPS) {
      expect(lineup.beastIds).toHaveLength(5);
      expect(new Set(lineup.beastIds).size).toBe(5);
      for (const id of lineup.beastIds) {
        expect(BEAST_MAP[id]).toBeDefined();
      }
      expect(STANCE_MAP[lineup.stanceId]).toBeDefined();
      expect(ARTIFACT_MAP[lineup.artifactId]).toBeDefined();
      expect(RUNE_SET_MAP[lineup.primaryRuneSet]).toBeDefined();
    }

    expect(CHAPTER_CHRONICLES).toHaveLength(10);
    expect(CHAPTER_CHRONICLES.map((c) => c.chapterIndex)).toEqual([
      1, 2, 3, 4, 5, 6, 7, 8, 9, 10,
    ]);
    for (const c of CHAPTER_CHRONICLES) {
      expect(BEAST_MAP[c.bossTemplateId]).toBeDefined();
      expect(c.recommendedPower).toBeGreaterThan(0);
    }

    for (const beast of BEASTS) {
      const guide = BEAST_BUILD_GUIDES[beast.id];
      expect(guide).toBeDefined();
      expect(['front', 'back']).toContain(guide.preferredRow);
      expect(RUNE_SET_MAP[guide.recommendedRuneSet]).toBeDefined();
      expect(ARTIFACT_MAP[guide.recommendedArtifactId]).toBeDefined();
      expect(guide.keyPartners.length).toBeGreaterThan(0);
      for (const partnerId of guide.keyPartners) {
        expect(BEAST_MAP[partnerId]).toBeDefined();
      }
    }
  });
});

describe('Strategy Advisor & Economy Simulator', () => {
  it('recommends a valid non-duplicate counter formation and stance', () => {
    const roster = [
      makeBeast('xuanwu', { uid: 'u1', level: 18 }),
      makeBeast('baihu', { uid: 'u2', level: 18 }),
      makeBeast('qinglong', { uid: 'u3', level: 18 }),
      makeBeast('zhuque', { uid: 'u4', level: 18 }),
      makeBeast('jingwei', { uid: 'u5', level: 18 }),
      makeBeast('fuzhu', { uid: 'u6', level: 12 }),
      makeBeast('qinglong', { uid: 'u7', level: 10 }),
    ];

    const rec = recommendCounterFormation(roster, CHAPTER_STAGES[4], {
      ownedArtifactIds: ['donghuangzhong', 'xuanyuanjian'],
      equippedArtifactLevelMap: { donghuangzhong: 2, xuanyuanjian: 3 },
    });

    const nonNull = rec.formationUids.filter((id): id is string => Boolean(id));
    expect(nonNull).toHaveLength(5);
    expect(new Set(nonNull).size).toBe(5);
    expect(STANCE_MAP[rec.recommendedStanceId]).toBeDefined();
    expect(rec.recommendedArtifactId).toBe('xuanyuanjian');
    expect(rec.estimatedWinRate).toBeGreaterThanOrEqual(0);
    expect(rec.estimatedWinRate).toBeLessThanOrEqual(1);
    expect(rec.reasons.length).toBeGreaterThan(0);
  });

  it('detects near-complete bonds and combos in analyzeCollectionGap', () => {
    const partial = [
      makeBeast('qinglong'),
      makeBeast('zhuque'),
      makeBeast('xuanwu'),
      makeBeast('dijiang'),
    ];
    const gap = analyzeCollectionGap(partial);
    expect(gap.completedBonds.some((b) => b.bondId === 'bond_longfeng_chengxiang')).toBe(
      true,
    );
    expect(gap.nearCompleteBonds.some((b) => b.bondId === 'bond_sixiang')).toBe(true);
    expect(gap.nearCompleteBonds.some((b) => b.bondId === 'bond_tianshan_wuyun')).toBe(
      true,
    );
    expect(gap.completedCombos.some((c) => c.comboId === 'combo_sixiang')).toBe(true);
    expect(gap.nearCompleteCombos.some((c) => c.comboId === 'combo_xuanhu')).toBe(true);
  });

  it('diagnoses weak vs strong readiness on stages', () => {
    const init = createInitialState(1700000000000);
    const hardReport = simulateStageClearReadiness(init, CHAPTER_STAGES[49]);
    expect(hardReport.winRate).toBe(0);
    expect(hardReport.suggestions.length).toBeGreaterThan(0);

    const strongState = {
      ...init,
      beasts: [
        makeBeast('donghuangtaiyi', { uid: 's1', level: 40, stars: 4, evolution: 2 }),
        makeBeast('nuwa', { uid: 's2', level: 40, stars: 4, evolution: 2 }),
        makeBeast('zhulong', { uid: 's3', level: 40, stars: 4, evolution: 2 }),
        makeBeast('houtu', { uid: 's4', level: 40, stars: 4, evolution: 2 }),
        makeBeast('yinglong', { uid: 's5', level: 40, stars: 4, evolution: 2 }),
      ],
      formation: ['s4', 's5', 's1', 's3', 's2'],
    };
    const easyReport = simulateStageClearReadiness(strongState, CHAPTER_STAGES[0]);
    expect(easyReport.winRate).toBe(1);
    expect(easyReport.teamPower).toBeGreaterThan(hardReport.teamPower);
  });

  it('computes monotonic upgrade plans and multi-day progression economy', () => {
    const lvPlan = calculateLevelUpPlan(1, 30);
    expect(lvPlan.totalStones).toBeGreaterThan(0);
    expect(lvPlan.totalExp).toBeGreaterThan(0);
    expect(calculateLevelUpPlan(30, 10).totalStones).toBe(0);

    const starPlan = calculateStarUpPlan(1, 5);
    expect(starPlan.totalStones).toBeGreaterThan(0);
    expect(starPlan.totalExp).toBeGreaterThan(0);
    expect(starPlan.totalSameTemplateNeeded).toBe(3);

    const artPlan = calculateArtifactUpgradePlan(1, 5);
    expect(artPlan.totalStones).toBe(400 * (1 + 2 + 3 + 4));
    expect(artPlan.totalEssence).toBe(80 * (1 + 2 + 3 + 4));

    const d1 = simulateProgressionEconomy(1);
    const d3 = simulateProgressionEconomy(3);
    const d7 = simulateProgressionEconomy(7);
    const d14 = simulateProgressionEconomy(14);

    expect(d3.cumulativeSpiritStones).toBeGreaterThan(d1.cumulativeSpiritStones);
    expect(d7.cumulativeSpiritStones).toBeGreaterThan(d3.cumulativeSpiritStones);
    expect(d14.cumulativeSpiritStones).toBeGreaterThan(d7.cumulativeSpiritStones);
    expect(d14.estimatedFiveBeastLevel).toBeGreaterThan(d1.estimatedFiveBeastLevel);
  });
});

describe('Brand & System Art Pack + PWA Integrity', () => {
  it('resolves all 15 brand, emblem, stance, and rune PNGs cleanly without 404s', async () => {
    const { fs, path, rootDir } = await getNodeHelpers();
    const publicDir = path.resolve(rootDir, 'public');
    const allUrls = [
      BRAND_ART_ASSETS.appIcon192,
      BRAND_ART_ASSETS.appIcon512,
      BRAND_ART_ASSETS.splashCover,
      ...Object.values(FACTION_EMBLEM_ASSETS),
      ...Object.values(STANCE_ART_ASSETS),
      ...Object.values(RUNE_SET_ART_ASSETS),
    ];
    expect(allUrls).toHaveLength(16); // 15 artworks (appIcon has 192 & 512)

    for (const url of allUrls) {
      const rel = url.replace(/^\//, '');
      const diskPath = path.join(publicDir, rel);
      assertValidPngFile(fs, diskPath);
    }

    expect(getFactionEmblemUrl('sihai')).toContain('faction-sihai.png');
    expect(getStanceArtUrl('bagua')).toContain('stance-bagua.png');
    expect(getRuneSetArtUrl('pojun')).toContain('rune-pojun.png');
  });

  it('validates PWA manifest, service worker, and headless registration safety', async () => {
    const { fs, path, rootDir } = await getNodeHelpers();
    const publicDir = path.resolve(rootDir, 'public');
    const manifestPath = path.join(publicDir, 'manifest.webmanifest');
    const swPath = path.join(publicDir, 'sw.js');

    expect(fs.existsSync(manifestPath)).toBe(true);
    expect(fs.existsSync(swPath)).toBe(true);
    expect(fs.readFileSync(swPath, 'utf8').length).toBeGreaterThan(100);

    const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8')) as {
      name: string;
      icons: { src: string }[];
    };
    expect(manifest.name).toBe('山海经');
    expect(manifest.icons.length).toBeGreaterThanOrEqual(2);
    for (const icon of manifest.icons) {
      const rel = icon.src.replace(/^\.\//, '');
      assertValidPngFile(fs, path.join(publicDir, rel));
    }

    expect(() => initPwaSupport()).not.toThrow();
    await expect(registerServiceWorker()).resolves.toBe(false);
  });

  it('covers 32/32 beasts, 8/8 artifacts, 7 scenes, and primordialEgg with valid image files', async () => {
    const { fs, path, rootDir } = await getNodeHelpers();
    const publicDir = path.resolve(rootDir, 'public');

    for (const beast of BEASTS) {
      const url = getBeastArtUrl(beast.id);
      expect(url).not.toBeNull();
      const rel = url!.replace(/^\//, '');
      assertValidImageFile(fs, path.join(publicDir, rel));
    }

    for (const art of ARTIFACTS) {
      const url = getArtifactArtUrl(art.id);
      expect(url).not.toBeNull();
      const rel = url!.replace(/^\//, '');
      assertValidImageFile(fs, path.join(publicDir, rel));
    }

    for (const sceneKey of ['home', 'altar', 'nanshan', 'xishan', 'kunlun', 'guixu', 'dahuang'] as const) {
      const url = getSceneArtUrl(sceneKey);
      expect(url.length).toBeGreaterThan(0);
      assertValidImageFile(fs, path.join(publicDir, url.replace(/^\//, '')));
    }

    const eggUrl = getItemArtUrl('primordialEgg');
    assertValidImageFile(fs, path.join(publicDir, eggUrl.replace(/^\//, '')));
  });
});
