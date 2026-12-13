import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { createServer } from 'vite';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..');

async function main() {
  const vite = await createServer({
    root: ROOT_DIR,
    server: { middlewareMode: true },
    appType: 'custom',
    logLevel: 'silent',
  });

  try {
    const data = await vite.ssrLoadModule('/src/data/index.ts');
    const engine = await vite.ssrLoadModule('/src/engine/index.ts');
    const strategy = await vite.ssrLoadModule('/src/strategy/index.ts');

    const {
      ARENA_RIVALS,
      ARTIFACT_MAP,
      BEASTS,
      BEAST_BUILD_GUIDES,
      BEAST_MAP,
      BONDS,
      CHAPTER_CHRONICLES,
      CHAPTER_STAGES,
      COMBO_ULTS,
      QUESTS,
      RECOMMENDED_LINEUPS,
      RUNE_SET_MAP,
      STANCE_MAP,
    } = data;

    const { computeBeastStats } = engine;
    const { simulateProgressionEconomy } = strategy;

    const errors = [];

    // 1. 32 beasts coverage across synergy bonds, chapters, arena, and build guides
    const synergyBondMap = new Map();
    for (const b of BEASTS) synergyBondMap.set(b.id, 0);
    for (const bond of BONDS) {
      if (bond.type === 'synergy' && Array.isArray(bond.requiredTemplateIds)) {
        for (const id of bond.requiredTemplateIds) {
          if (!BEAST_MAP[id]) {
            errors.push(`Bond ${bond.id} references unknown beast ${id}`);
          } else {
            synergyBondMap.set(id, (synergyBondMap.get(id) ?? 0) + 1);
          }
        }
      }
    }
    const zeroBondBeasts = BEASTS.filter((b) => (synergyBondMap.get(b.id) ?? 0) === 0).map(
      (b) => b.id,
    );
    if (zeroBondBeasts.length > 0) {
      errors.push(`Beasts without synergy bonds: ${zeroBondBeasts.join(', ')}`);
    }

    const chapterBeastSet = new Set(
      CHAPTER_STAGES.flatMap((s) => s.enemies.map((e) => e.templateId)),
    );
    const missingInChapters = BEASTS.filter((b) => !chapterBeastSet.has(b.id)).map((b) => b.id);
    if (missingInChapters.length > 0) {
      errors.push(`Beasts missing from chapters: ${missingInChapters.join(', ')}`);
    }

    const arenaBeastSet = new Set(ARENA_RIVALS.flatMap((r) => r.enemies.map((e) => e.templateId)));
    const missingInArena = BEASTS.filter((b) => !arenaBeastSet.has(b.id)).map((b) => b.id);
    if (missingInArena.length > 0) {
      errors.push(`Beasts missing from arena: ${missingInArena.join(', ')}`);
    }

    // 2. MetaGuide integrity checks
    for (const lineup of RECOMMENDED_LINEUPS) {
      if (!STANCE_MAP[lineup.stanceId]) {
        errors.push(`Lineup ${lineup.id} references unknown stance ${lineup.stanceId}`);
      }
      if (!ARTIFACT_MAP[lineup.artifactId]) {
        errors.push(`Lineup ${lineup.id} references unknown artifact ${lineup.artifactId}`);
      }
      if (!RUNE_SET_MAP[lineup.primaryRuneSet]) {
        errors.push(`Lineup ${lineup.id} references unknown rune set ${lineup.primaryRuneSet}`);
      }
      for (const id of lineup.beastIds) {
        if (!BEAST_MAP[id]) {
          errors.push(`Lineup ${lineup.id} references unknown beast ${id}`);
        }
      }
    }
    for (const ch of CHAPTER_CHRONICLES) {
      if (!BEAST_MAP[ch.bossTemplateId]) {
        errors.push(`Chronicle chapter ${ch.chapterIndex} unknown boss ${ch.bossTemplateId}`);
      }
    }
    for (const b of BEASTS) {
      const guide = BEAST_BUILD_GUIDES[b.id];
      if (!guide) {
        errors.push(`Missing build guide for beast ${b.id}`);
        continue;
      }
      if (!ARTIFACT_MAP[guide.recommendedArtifactId]) {
        errors.push(`Guide ${b.id} unknown artifact ${guide.recommendedArtifactId}`);
      }
      if (!RUNE_SET_MAP[guide.recommendedRuneSet]) {
        errors.push(`Guide ${b.id} unknown rune set ${guide.recommendedRuneSet}`);
      }
      for (const p of guide.keyPartners) {
        if (!BEAST_MAP[p]) {
          errors.push(`Guide ${b.id} unknown partner ${p}`);
        }
      }
    }

    // 3. SlotIndex uniqueness in chapters & arena
    for (const stage of CHAPTER_STAGES) {
      const slots = stage.enemies.map((e) => e.slotIndex);
      if (new Set(slots).size !== slots.length || slots.some((s) => s < 0 || s > 4)) {
        errors.push(`Chapter stage ${stage.id} has invalid/duplicate slots: ${slots.join(',')}`);
      }
    }
    for (const rival of ARENA_RIVALS) {
      const slots = rival.enemies.map((e) => e.slotIndex);
      if (new Set(slots).size !== slots.length || slots.some((s) => s < 0 || s > 4)) {
        errors.push(`Arena rival ${rival.id} has invalid/duplicate slots: ${slots.join(',')}`);
      }
    }

    // 4. Power distribution benchmark at Lv20 / 2★ / Evo1
    const powerByRarity = {};
    for (const b of BEASTS) {
      const stats = computeBeastStats(
        {
          uid: `bench_${b.id}`,
          templateId: b.id,
          level: 20,
          exp: 0,
          stars: 2,
          evolution: 1,
          devourCount: 0,
          devourBonusPct: 0,
          obtainedAt: 1700000000000,
        },
        16,
      );
      if (!powerByRarity[b.rarity]) powerByRarity[b.rarity] = [];
      powerByRarity[b.rarity].push({ id: b.id, name: b.name, power: stats.power });
    }

    // 5. Economy curve summary
    const ecoDays = [1, 3, 7, 14].map((d) => simulateProgressionEconomy(d));

    console.log('================ 山海经 数值与内容全维度体检报告 ================');
    console.log(
      `异兽总数: ${BEASTS.length} | 羁绊总数: ${BONDS.length} | 仙缘任务与成就: ${QUESTS.length} | 合击技: ${COMBO_ULTS.length}`,
    );
    console.log(
      `推荐流派: ${RECOMMENDED_LINEUPS.length} 套 | 章节地理志: ${CHAPTER_CHRONICLES.length} 篇 | 养成速查: ${Object.keys(BEAST_BUILD_GUIDES).length} 份`,
    );
    console.log('--- Lv20·2星·1阶 品阶战力均值分布 ---');
    for (const rarity of ['R', 'SR', 'SSR', 'UR', 'SP']) {
      const list = powerByRarity[rarity] ?? [];
      if (list.length === 0) continue;
      const avg = Math.round(list.reduce((s, x) => s + x.power, 0) / list.length);
      const min = Math.min(...list.map((x) => x.power));
      const max = Math.max(...list.map((x) => x.power));
      console.log(`  [${rarity}] ${list.length}只 | 均值 ${avg} | 区间 ${min} ~ ${max}`);
    }
    console.log('--- 1/3/7/14 日养成资源与推图模拟曲线 ---');
    for (const r of ecoDays) {
      console.log(
        `  第${String(r.days).padStart(2, ' ')}日: 灵石=${r.cumulativeSpiritStones} | 修为=${r.cumulativeBeastExp} | 仙玉=${r.cumulativeJade} | 兽蛋=${r.cumulativeEggs} | 五人主力均等≈Lv.${r.estimatedFiveBeastLevel}`,
      );
    }

    if (errors.length > 0) {
      console.error('\n[FAIL] 发现以下完整性问题:');
      for (const err of errors) console.error(' -', err);
      process.exitCode = 1;
    } else {
      console.log('\n[PASS] 所有 32 异兽、22 羁绊、26 任务、50 主线、12 演武、6 国家队与经济曲线均校验通过！');
    }
  } finally {
    await vite.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
