import fs from 'node:fs';
import path from 'node:path';
import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const REPO_ROOT = path.resolve(__dirname, '..');
const DIST_DIR = path.resolve(REPO_ROOT, process.env.DIST_DIR || 'dist');
const SCREENSHOT_DIR = process.env.SCREENSHOT_DIR
  ? path.resolve(process.env.SCREENSHOT_DIR)
  : '';
const PORT = Number(process.env.LH_AUDIT_PORT || 4181);
const BASE_URL = `http://127.0.0.1:${PORT}`;
const SAVE_KEY = 'shanhai_beasts_h5_save_v1';

function findChromiumExecutable() {
  const candidates = [
    process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  ].filter(Boolean);
  for (const p of candidates) {
    if (fs.existsSync(p)) return p;
  }
  return undefined;
}

function killProcessTree(proc) {
  if (!proc || !proc.pid) return;
  try {
    if (process.platform === 'win32') {
      spawnSync('taskkill', ['/PID', String(proc.pid), '/T', '/F'], { stdio: 'ignore' });
    } else {
      proc.kill('SIGTERM');
    }
  } catch {
    // ignore
  }
}

async function waitForServer(url, timeoutMs = 20000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url);
      if (res.ok) return;
    } catch {
      // retry
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`Preview server did not become ready at ${url}`);
}

function assert(cond, msg) {
  if (!cond) throw new Error(`ASSERTION FAILED: ${msg}`);
}

async function readSave(page) {
  return page.evaluate((key) => {
    const raw = window.localStorage.getItem(key);
    return raw ? JSON.parse(raw) : null;
  }, SAVE_KEY);
}

async function writeSave(page, data) {
  await page.evaluate(
    ([key, val]) => {
      window.localStorage.setItem(key, JSON.stringify(val));
    },
    [SAVE_KEY, data]
  );
}

async function assertCleanDom(page, label) {
  const diag = await page.evaluate(() => {
    const text = document.body.innerText || '';
    const hasNaN = /\bNaN\b/.test(text);
    const hasUndefined = /\bundefined\b/.test(text);
    const overflow =
      document.documentElement.scrollWidth > window.innerWidth + 2;
    return {
      hasNaN,
      hasUndefined,
      overflow,
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    };
  });
  assert(!diag.hasNaN, `[${label}] Found NaN in rendered text`);
  assert(!diag.hasUndefined, `[${label}] Found undefined in rendered text`);
  assert(
    !diag.overflow,
    `[${label}] Horizontal overflow: scrollWidth=${diag.scrollWidth} > innerWidth=${diag.innerWidth}`
  );
}

async function maybeShot(page, name) {
  if (!SCREENSHOT_DIR) return;
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, name), fullPage: false });
}

async function finishBattle(page) {
  await page.waitForSelector('[data-testid="battle-canvas"]', { timeout: 10000 });
  const speedBtn = page.locator('[data-testid="btn-battle-speed"]');
  for (let i = 0; i < 3; i++) {
    if ((await speedBtn.count()) === 0) break;
    const txt = (await speedBtn.textContent()) || '';
    if (txt.includes('3x')) break;
    await speedBtn.click().catch(() => {});
    await page.waitForTimeout(40);
  }
  const skipBtn = page.locator('[data-testid="btn-battle-skip"]');
  if ((await skipBtn.count()) > 0) {
    await skipBtn.click().catch(() => {});
  }
  await page.waitForSelector('[data-testid="battle-result-modal"]', { timeout: 25000 });
  const modalText = await page.locator('[data-testid="battle-result-modal"]').innerText();
  const won = modalText.includes('凯旋') || modalText.includes('大获全胜');
  await page.click('[data-testid="btn-battle-continue"]');
  await page.waitForSelector('[data-testid="battle-canvas"]', {
    state: 'detached',
    timeout: 8000,
  });
  await page.waitForTimeout(100);
  return { won, modalText };
}

async function main() {
  assert(fs.existsSync(path.join(DIST_DIR, 'index.html')), `Missing dist/index.html at ${DIST_DIR}`);
  const swPath = path.join(DIST_DIR, 'sw.js');
  if (fs.existsSync(swPath)) {
    const swText = fs.readFileSync(swPath, 'utf8');
    assert(
      swText.includes("url.pathname.endsWith('/sw.js')") &&
        swText.includes("url.pathname.startsWith('/@vite/')") &&
        swText.includes("url.pathname.startsWith('/src/')"),
      'dist/sw.js must exclude /sw.js and Vite dev paths from static cache (L-09)'
    );
  }

  const viteBin = path.join(REPO_ROOT, 'node_modules', 'vite', 'bin', 'vite.js');
  const previewProc = spawn(
    process.execPath,
    [viteBin, 'preview', '--outDir', DIST_DIR, '--host', '127.0.0.1', '--port', String(PORT), '--strictPort'],
    { cwd: REPO_ROOT, stdio: 'pipe', windowsHide: true }
  );

  const consoleErrors = [];
  const pageErrors = [];
  const httpErrors = [];
  const results = [];
  const record = (name, detail) => {
    results.push({ name, detail });
    console.log(`[PASS] ${name} -> ${detail}`);
  };

  let browser;
  try {
    await waitForServer(BASE_URL);
    browser = await chromium.launch({
      headless: true,
      executablePath: findChromiumExecutable(),
      args: ['--disable-gpu', '--no-sandbox'],
    });

    const context = await browser.newContext({
      viewport: { width: 412, height: 915 },
      deviceScaleFactor: 2,
    });
    const page = await context.newPage();
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });
    page.on('pageerror', (err) => pageErrors.push(err.message));
    page.on('response', (res) => {
      if (res.status() >= 400) httpErrors.push(`${res.status()} ${res.url()}`);
    });

    // =========================================================================
    // 1. 7-Day Multi-Day Reset & 24h Offline Idle Cap (720 min max)
    // =========================================================================
    await page.goto(BASE_URL, { waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="screen-home"]');

    for (let day = 1; day <= 7; day++) {
      // Simulate crossing into a new calendar day before days 2..7
      if (day > 1) {
        const s = await readSave(page);
        s.lastDailyResetDate = `2026-01-0${day - 1}`;
        s.lastCheckInDate = `2026-01-0${day - 1}`;
        s.sectPrayedDate = `2026-01-0${day - 1}`;
        s.fastIdleUsesToday = 3;
        s.worldBossAttemptsToday = 2;
        s.arenaWinsToday = 4;
        await writeSave(page, s);
        await page.reload({ waitUntil: 'networkidle' });
        await page.waitForSelector('[data-testid="screen-home"]');
        const afterReset = await readSave(page);
        assert(
          afterReset.fastIdleUsesToday === 0 &&
            afterReset.worldBossAttemptsToday === 0 &&
            afterReset.arenaWinsToday === 0,
          `Day ${day} daily reset failed`
        );
      }

      // Verify free fast-idle label is active on each fresh day
      const fastText = await page.locator('[data-testid="btn-fast-idle"]').innerText();
      assert(fastText.includes('免费'), `Day ${day} expected 免费 fast-idle, got ${fastText}`);

      // Claim daily check-in
      await page.click('[data-testid="btn-daily-checkin"]');
      await page.waitForSelector('[data-testid="checkin-modal"]');
      await page.click('[data-testid="btn-claim-checkin"]');
      await page.waitForTimeout(60);
      await page.click('[aria-label="关闭签到弹窗"]');
    }

    const after7Days = await readSave(page);
    assert(after7Days.checkInDaysClaimed === 7, `Expected checkInDaysClaimed=7, got ${after7Days.checkInDaysClaimed}`);
    const checkinRedDotCount = await page.locator('[data-testid="btn-daily-checkin"] .btn-red-dot').count();
    assert(checkinRedDotCount === 0, 'Day 7 completed check-in must have 0 red dot');

    // 24h offline idle cap -> must cap cleanly at 720 minutes
    after7Days.lastIdleClaimAt = Date.now() - 24 * 60 * 60 * 1000;
    await writeSave(page, after7Days);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="screen-home"]');
    const idleBoxText = await page.locator('.home-idle-box').innerText();
    assert(idleBoxText.includes('720 分'), `Expected 24h offline idle capped at 720 分, got: ${idleBoxText}`);
    const stonesBeforeCapClaim = (await readSave(page)).spiritStones;
    await page.click('[data-testid="btn-claim-idle"]');
    await page.waitForTimeout(80);
    const stonesAfterCapClaim = (await readSave(page)).spiritStones;
    assert(stonesAfterCapClaim > stonesBeforeCapClaim, '720m capped idle claim must award spirit stones');
    record('7日跨零点演进与24h离线封顶', '连签7/7日清零红点 + 每日重置(加速/Boss/演武/祈福) + 24h离线精确封顶720分并正常领取');

    // =========================================================================
    // 2. Rapid Double-Click Summon Guard (L-03)
    // =========================================================================
    await page.click('[data-testid="tab-summon"]');
    await page.waitForSelector('[data-testid="screen-summon"]');
    const sBeforeDbl = await readSave(page);
    assert(sBeforeDbl.eggs >= 20, `Need >=20 eggs for double-click test, got ${sBeforeDbl.eggs}`);
    // Fire two synchronous clicks on btn-summon-10 within the exact same JS turn
    await page.evaluate(() => {
      const btn = document.querySelector('[data-testid="btn-summon-10"]');
      if (btn) {
        btn.click();
        btn.click();
      }
    });
    await page.waitForTimeout(850);
    await page.waitForSelector('[data-testid="summon-results"]', { timeout: 5000 });
    const sAfterDbl = await readSave(page);
    assert(
      sAfterDbl.eggs === sBeforeDbl.eggs - 10 && sAfterDbl.totalSummons === sBeforeDbl.totalSummons + 10,
      `Rapid double-click must only deduct 10 eggs (not 20): before=${sBeforeDbl.eggs}, after=${sAfterDbl.eggs}`
    );
    record('祭坛连点防重入校验(L-03)', `同帧双点十连仅扣除10枚异兽蛋(${sBeforeDbl.eggs}->${sAfterDbl.eggs})，无重复扣费与计时器覆盖`);

    // =========================================================================
    // 3. Legacy V1 Bare Base64 Save Migration + Empty-Rune Reload Non-Exploit (L-02) + Audio Persistence
    // =========================================================================
    const currentSave = await readSave(page);
    const legacyV1Obj = {
      version: 1,
      spiritStones: 8888,
      jade: 777,
      eggs: 12,
      beastExpPool: 4444,
      beasts: currentSave.beasts.slice(0, 3),
      formation: [currentSave.beasts[0].uid, currentSave.beasts[1].uid, null, null, null],
      codexUnlocked: [currentSave.beasts[0].templateId],
      currentStageIndex: 3,
      clearedStageIds: ['ch1_s1', 'ch1_s2', 'ch1_s3'],
      towerFloor: 4,
      audio: { bgmEnabled: false, sfxEnabled: false, volume: 0.35 },
      // Deliberately omit lastDailyResetDate, sectTech, formationPresets, recentBattles, runes (pre-rune V1!)
    };
    const v1Base64 = Buffer.from(JSON.stringify(legacyV1Obj), 'utf8').toString('base64');

    await page.click('[data-testid="tab-home"]');
    await page.waitForSelector('[data-testid="screen-home"]');
    await page.click('[data-testid="btn-save-modal"]');
    await page.waitForSelector('[data-testid="save-modal"]');
    await page.fill('[data-testid="save-code-textarea"]', v1Base64);
    await page.click('[data-testid="btn-import-save"]');
    await page.waitForSelector('[data-testid="save-modal"]', { state: 'detached' });

    const migrated = await readSave(page);
    assert(migrated.spiritStones === 8888 && migrated.towerFloor === 4, 'V1 save fields should migrate');
    assert(migrated.runes.length >= 6, 'Pre-rune V1 save (undefined runes) should receive starter runes');
    assert(
      migrated.audio.bgmEnabled === false &&
        migrated.audio.sfxEnabled === false &&
        Math.abs(migrated.audio.volume - 0.35) < 0.01,
      'Audio settings must persist after V1 import'
    );

    // Reload and verify audio settings persist AND empty runes stay empty (L-02 anti-exploit)
    migrated.runes = [];
    migrated.equippedRunes = {};
    await writeSave(page, migrated);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="screen-home"]');
    const afterEmptyRuneReload = await readSave(page);
    assert(
      afterEmptyRuneReload.runes.length === 0,
      `Expected empty runes[] to stay 0 on reload (L-02), got ${afterEmptyRuneReload.runes.length}`
    );
    assert(
      afterEmptyRuneReload.audio.bgmEnabled === false &&
        afterEmptyRuneReload.audio.sfxEnabled === false &&
        Math.abs(afterEmptyRuneReload.audio.volume - 0.35) < 0.01,
      'Audio settings must persist across reload'
    );
    record('V1老存档迁移/空符印防刷(L-02)/音律持久化', '无头V1存档无损迁移; 全熔炼空符印重载不再刷出6枚初始符印; 静音与35%音量重载保持');

    // Verify Reviewer P2 #3: hasUnrunedDeployed matches specific empty slots against backpack freeSlots
    const slotMismatchSave = {
      ...afterEmptyRuneReload,
      lastIdleClaimAt: Date.now(),
      runes: [
        { uid: 'r_j1', slot: 'jiao', setId: 'pojun', rarity: 'SSR', level: 1, mainStat: { atk: 40 }, obtainedAt: Date.now() },
        { uid: 'r_j2', slot: 'jiao', setId: 'pojun', rarity: 'SSR', level: 1, mainStat: { atk: 40 }, obtainedAt: Date.now() },
        { uid: 'r_j3_spare', slot: 'jiao', setId: 'pojun', rarity: 'SSR', level: 1, mainStat: { atk: 40 }, obtainedAt: Date.now() },
      ],
      equippedRunes: {
        [afterEmptyRuneReload.formation[0]]: { jiao: 'r_j1' },
        [afterEmptyRuneReload.formation[1]]: { jiao: 'r_j2' },
      },
    };
    await writeSave(page, slotMismatchSave);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="screen-home"]');
    const stewardStrip = page.locator('[data-testid="smart-steward-strip"]');
    if ((await stewardStrip.count()) > 0) {
      const stewardText = await stewardStrip.innerText();
      assert(
        !stewardText.includes('去配印'),
        `Steward must NOT prompt 去配印 when spare rune slot (jiao) cannot fit empty slots (zhao/yu/jia), got: ${stewardText}`
      );
    }
    record('灵枢管家符印槽位精准匹配(审校P2)', '出战兽仅缺爪/羽/甲位而背包仅剩闲置角位符印时，不误导提示「去配印」');

    // =========================================================================
    // 4. Endgame Maxed-Out Stress Test (50/50 Chapters, 120 Beasts, 120 Runes, 8 Lv.20 Artifacts)
    // =========================================================================
    const all32Ids = [
      'xuanwu', 'qinglong', 'baihu', 'zhuque', 'qilin', 'jiuweihu', 'baize', 'kunpeng',
      'taotie', 'qiongqi', 'taowu', 'hundun', 'zhulong', 'yinglong', 'xingtian', 'gonggong',
      'zhurong', 'xiangliu', 'dijiang', 'bifang', 'jingwei', 'fuzhu', 'yingzhao', 'qinyuan',
      'luwu', 'chongmingniao', 'jumang', 'rushou', 'xuanming', 'houtu', 'donghuangtaiyi', 'nuwa',
    ];
    const all50StageIds = [];
    for (let ch = 1; ch <= 10; ch++) {
      for (let st = 1; st <= 5; st++) {
        all50StageIds.push(`ch${ch}_s${st}`);
      }
    }
    const all8Artifacts = [
      'donghuangzhong', 'xuanyuanjian', 'pangufu', 'lianyaohu',
      'kunlunjing', 'nuwashi', 'shennongding', 'fuxiqin',
    ];
    const endgameBeasts = [];
    const now = Date.now();
    // 5 maxed-out offensive endgame SP/UR squad + 115 extra beasts across all 32 templates (total 120 beasts!)
    const coreIds = ['xingtian', 'donghuangtaiyi', 'yinglong', 'zhulong', 'kunpeng'];
    coreIds.forEach((tpl, idx) => {
      endgameBeasts.push({
        uid: `eg_core_${idx}`,
        templateId: tpl,
        level: 200,
        exp: 0,
        stars: 10,
        evolution: 3,
        devourCount: 25,
        devourBonusPct: 60,
        obtainedAt: now - idx * 1000,
        locked: true,
        skin: idx % 2 === 0 ? 'gilded' : 'ink',
      });
    });
    for (let i = 0; i < 115; i++) {
      const tpl = all32Ids[i % all32Ids.length];
      endgameBeasts.push({
        uid: `eg_extra_${i}`,
        templateId: tpl,
        level: 1 + (i % 50),
        exp: 0,
        stars: 1 + (i % 4),
        evolution: (i % 3),
        devourCount: i % 4,
        devourBonusPct: (i % 4) * 3,
        obtainedAt: now - (i + 10) * 1000,
        locked: i < 5,
      });
    }

    // 120 runes (20 equipped on 5 core beasts + 100 spare R/SR/SSR runes for batch salvage stress)
    const slots = ['jiao', 'zhao', 'yu', 'jia'];
    const endgameRunes = [];
    const endgameEquipped = {};
    for (let bIdx = 0; bIdx < 5; bIdx++) {
      const bUid = `eg_core_${bIdx}`;
      endgameEquipped[bUid] = {};
      for (const s of slots) {
        const rUid = `eg_eq_${bIdx}_${s}`;
        endgameRunes.push({
          uid: rUid,
          slot: s,
          setId: 'pojun',
          rarity: 'SP',
          level: 15,
          mainStat: { atk: 120, hp: 900, def: 60, crit: 0.06 },
          obtainedAt: now,
        });
        endgameEquipped[bUid][s] = rUid;
      }
    }
    const spareRarities = ['R', 'SR', 'SSR'];
    for (let i = 0; i < 100; i++) {
      endgameRunes.push({
        uid: `eg_spare_${i}`,
        slot: slots[i % 4],
        setId: i % 2 === 0 ? 'jifeng' : 'xuanming',
        rarity: spareRarities[i % 3],
        level: 1,
        mainStat: { atk: 20, hp: 150 },
        obtainedAt: now - i * 100,
      });
    }

    const endgameSave = {
      ...afterEmptyRuneReload,
      spiritStones: 9_999_999,
      jade: 500_000,
      eggs: 200,
      beastExpPool: 9_999_999,
      artifactEssence: 50_000,
      beasts: endgameBeasts,
      formation: coreIds.map((_, i) => `eg_core_${i}`),
      codexUnlocked: all32Ids,
      currentStageIndex: 49,
      clearedStageIds: all50StageIds,
      towerFloor: 50,
      worldBossBestDamage: 350_000,
      worldBossAttemptsToday: 1,
      totalSummons: 200,
      totalDevours: 50,
      totalBattlesWon: 250,
      totalBossBattles: 50,
      completedAdventureIds: [
        'adv_qingqiu_fox', 'adv_kunlun_yao', 'adv_beiming_tide', 'adv_taigu_ding',
        'adv_xishan_feather', 'adv_jingwei_pebble', 'adv_baize_scroll', 'adv_xingtian_axe',
        'adv_tianchi_star', 'adv_hundun_music', 'adv_guixu_needle', 'adv_xuanyuan_qin',
      ],
      artifacts: all8Artifacts.map((id) => ({ artifactId: id, level: 20, shards: 100 })),
      equippedArtifactId: 'xuanyuanjian',
      stanceId: 'fengshi',
      runes: endgameRunes,
      equippedRunes: endgameEquipped,
      arenaRank: 20,
      arenaMedals: 500,
      sectLevel: 10,
      sectContribution: 5000,
      sectTech: { atkLv: 15, hpLv: 15, idleLv: 15, critLv: 15 },
      checkInDaysClaimed: 7,
      lastCheckInDate: afterEmptyRuneReload.lastDailyResetDate,
      sectPrayedDate: afterEmptyRuneReload.lastDailyResetDate,
      fastIdleUsesToday: 1,
      secretRealm: null,
    };
    await writeSave(page, endgameSave);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="screen-home"]');

    // Verify L-06: HomeHub shows 全章已通关 & 重战; L-08: starter-guide auto-hides when 3/3 done
    const homeText = await page.locator('[data-testid="screen-home"]').innerText();
    assert(homeText.includes('全章已通关'), 'Endgame HomeHub must display 全章已通关 badge (L-06)');
    assert(homeText.includes('50/50 关'), 'Endgame HomeHub must show 50/50 关');
    assert(
      (await page.locator('[data-testid="starter-guide"]').count()) === 0,
      'Starter guide must auto-hide once all 3 onboarding steps are complete (L-08)'
    );
    assert(
      (await page.locator('[data-testid="btn-open-adventure"]').count()) === 0,
      'Adventure CTA must hide once all 12 real adventures are completed'
    );
    // Verify L-05: Formation tab has NO stuck red dot when all 8 artifacts are Lv.20
    const formationRedDot = await page.locator('[data-testid="tab-formation"] .nav-red-dot').count();
    assert(formationRedDot === 0, 'Formation tab must NOT have stuck red dot when all 8 artifacts are Lv.20 (L-05)');
    await maybeShot(page, '01_endgame_home_50cleared.png');

    // Sweep ALL tabs at extra-short narrow mobile (360x640) & wide desktop (1280x800) with 120 beasts & 120 runes
    for (const vp of [
      { label: 'narrow-360x640', width: 360, height: 640 },
      { label: 'desktop-1280', width: 1280, height: 800 },
    ]) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await page.waitForTimeout(80);
      for (const tab of ['home', 'summon', 'beasts', 'formation', 'dungeon', 'codex']) {
        await page.click(`[data-testid="tab-${tab}"]`);
        await page.waitForSelector(`[data-testid="screen-${tab}"]`);
        await assertCleanDom(page, `${vp.label}:${tab}`);
      }
      // Verify modals stay compact on desktop (<=410px, L-10) and overflow-free on 360x640
      await page.click('[data-testid="tab-home"]');
      await page.waitForSelector('[data-testid="screen-home"]');
      await page.click('[data-testid="btn-save-modal"]');
      await page.waitForSelector('[data-testid="save-modal"]');
      const modalWidth = await page.locator('[data-testid="save-modal"] .gf-modal').evaluate((el) => el.getBoundingClientRect().width);
      assert(modalWidth <= 412, `[${vp.label}] .gf-modal width should be <= 412px (L-10), got ${modalWidth}`);
      await assertCleanDom(page, `${vp.label}:save-modal`);
      // Reviewer P2 check: recover backup from HomeHub preserves activeTab='home' even when backup saved on 'dungeon'
      if (vp.label === 'desktop-1280') {
        await page.evaluate((key) => {
          const cur = JSON.parse(window.localStorage.getItem(key) || '{}');
          cur.activeTab = 'dungeon';
          window.localStorage.setItem('shanhai_beasts_h5_backup_1', JSON.stringify(cur));
        }, SAVE_KEY);
        await page.click('[data-testid="btn-recover-backup"]');
        await page.waitForTimeout(80);
        assert(
          await page.locator('[data-testid="save-modal"]').isVisible(),
          'recoverLatestSaveBackup must preserve activeTab=home and keep save-modal mounted'
        );
      }
      await page.click('[aria-label="关闭存档弹窗"]');
      await page.waitForSelector('[data-testid="save-modal"]', { state: 'detached' });
      if (vp.label === 'desktop-1280') {
        await maybeShot(page, '02_endgame_desktop_1280x800.png');
      }
    }
    await page.setViewportSize({ width: 412, height: 915 });
    record('终局满配多端与弹窗压测(L-05/L-06/L-10/审校P2)', '50/50全章通关, 8法宝满级0红点, 360x640与1280x800全页及弹窗0溢出且弹窗宽<=412px, 恢复跨页备份保留当前页');

    // =========================================================================
    // 5. Large Inventory Stress: Batch Salvage 120 Runes & Batch Devour 120 Beasts
    // =========================================================================
    await page.click('[data-testid="tab-beasts"]');
    await page.waitForSelector('[data-testid="screen-beasts"]');
    await page.click('[data-testid="btn-salvage-runes-sr"]');
    await page.waitForTimeout(100);
    const afterSalvage = await readSave(page);
    // 20 equipped SP runes + ~33 spare SSR runes must remain intact; all 67 spare R/SR salvaged
    assert(
      afterSalvage.runes.length < 60 && afterSalvage.runes.length >= 50,
      `Expected ~53 runes remaining after batch salvage SR, got ${afterSalvage.runes.length}`
    );
    for (let bIdx = 0; bIdx < 5; bIdx++) {
      const bUid = `eg_core_${bIdx}`;
      for (const s of slots) {
        assert(
          afterSalvage.runes.some((r) => r.uid === afterSalvage.equippedRunes[bUid]?.[s]),
          `Batch salvage must NEVER delete equipped rune ${bUid}.${s}`
        );
      }
    }

    await page.click('[data-testid="btn-toggle-devour"]');
    await page.waitForSelector('[data-testid="devour-panel"]');
    await page.click('[data-testid="btn-batch-devour-low"]');
    await page.waitForTimeout(120);
    const afterDevour = await readSave(page);
    assert(afterDevour.beasts.length < 120, 'Batch devour on 120 beasts must consume spare fodder');
    // Locked beasts & all 5 deployed core beasts must remain intact
    for (let i = 0; i < 5; i++) {
      assert(afterDevour.beasts.some((b) => b.uid === `eg_core_${i}`), 'Deployed core beast disappeared!');
      assert(afterDevour.beasts.some((b) => b.uid === `eg_extra_${i}`), 'Locked beast disappeared!');
    }
    record('百兽百印批量操作压测', `120符印批量熔炼剩${afterSalvage.runes.length}枚(20枚已装备全保), 120异兽批量吞噬剩${afterDevour.beasts.length}只(上阵与锁定全保)`);

    // =========================================================================
    // 6. Endgame Live Battles: Ch 10-5 Final Boss, Abyss Secret Realm 5 Layers, Tower 50F, Arena #1
    // =========================================================================
    // 6a. Ch 10-5 Final Boss replay from HomeHub with rapid BattleCanvas controls (pause + speed + replay + skip)
    await page.click('[data-testid="tab-home"]');
    await page.waitForSelector('[data-testid="screen-home"]');
    await page.click('[data-testid="btn-quick-challenge"]');
    await page.waitForSelector('[data-testid="battle-canvas"]', { timeout: 10000 });
    await page.click('[data-testid="btn-battle-pause"]').catch(() => {});
    await page.click('[data-testid="btn-battle-speed"]').catch(() => {});
    await page.click('[data-testid="btn-battle-pause"]').catch(() => {});
    await page.click('[data-testid="btn-battle-skip"]').catch(() => {});
    await page.waitForSelector('[data-testid="battle-result-modal"]', { timeout: 25000 });
    await page.click('[data-testid="btn-battle-replay"]');
    await page.waitForTimeout(120);
    await page.click('[data-testid="btn-battle-skip"]').catch(() => {});
    await page.waitForSelector('[data-testid="battle-result-modal"]', { timeout: 25000 });
    const ch10ModalText = await page.locator('[data-testid="battle-result-modal"]').innerText();
    assert(ch10ModalText.includes('凯旋') || ch10ModalText.includes('大获全胜'), `Expected victory on 10-5 Final Boss, modal: ${ch10ModalText}`);
    await page.click('[data-testid="btn-battle-continue"]');
    await page.waitForSelector('[data-testid="battle-canvas"]', { state: 'detached', timeout: 8000 });

    // 6b. Tower Floor 50 milestone victory -> Floor 51
    await page.click('[data-testid="tab-dungeon"]');
    await page.waitForSelector('[data-testid="screen-dungeon"]');
    await page.click('[data-testid="subtab-tower"]');
    await page.waitForSelector('[data-testid="tower-panel"]');
    await page.click('[data-testid="btn-challenge-tower"]');
    const t50 = await finishBattle(page);
    assert(t50.won, 'Expected Tower Floor 50 victory');
    const afterT50 = await readSave(page);
    assert(afterT50.towerFloor === 51, `Expected towerFloor=51, got ${afterT50.towerFloor}`);

    // 6c. Abyss Secret Realm full 5-layer clear
    await page.click('[data-testid="subtab-realm"]');
    await page.waitForSelector('[data-testid="realm-panel"]');
    await page.click('[data-testid="realm-diff-abyss"]');
    await page.click('[data-testid="btn-start-realm"]');
    await page.waitForSelector('[data-testid="realm-node-node_0_1"]');
    await page.click('[data-testid="realm-node-node_0_1"]');
    await page.waitForSelector('[data-testid="realm-relic-modal"]');
    await page.locator('[data-testid^="btn-pick-relic-"]').first().click();
    await page.waitForSelector('[data-testid="realm-relic-modal"]', { state: 'detached' });
    await page.click('[data-testid="realm-node-node_1_2"]');
    await page.waitForSelector('[data-testid="realm-merchant-modal"]');
    await page.click('[data-testid="btn-realm-buy-offer_egg"]');
    await page.waitForTimeout(60);
    await page.click('[data-testid="btn-close-realm-merchant"]');
    await page.waitForSelector('[data-testid="realm-merchant-modal"]', { state: 'detached' });
    await page.click('[data-testid="realm-node-node_2_0"]');
    const ab2 = await finishBattle(page);
    assert(ab2.won, 'Expected Abyss Realm L2 victory');
    await page.click('[data-testid="realm-node-node_3_0"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="realm-node-node_4_0"]');
    const ab4 = await finishBattle(page);
    assert(ab4.won, 'Expected Abyss Realm L4 Boss victory');
    const afterAbyss = await readSave(page);
    assert(
      afterAbyss.secretRealm.completed === true && afterAbyss.secretRealm.difficulty === 'abyss',
      'Abyss Secret Realm 5 layers must complete cleanly'
    );

    // 6d. Arena #1 Boss -> rank #1, plus consecutive win at #1 keeps rank #1 & adds medals cleanly!
    await page.click('[data-testid="subtab-arena"]');
    await page.waitForSelector('[data-testid="arena-panel"]');
    await page.click('[data-testid="btn-challenge-arena_r12"]');
    const ar1 = await finishBattle(page);
    assert(ar1.won, 'Expected endgame squad victory vs Arena #1');
    const afterAr1 = await readSave(page);
    assert(afterAr1.arenaRank === 1, `Expected arenaRank=1, got ${afterAr1.arenaRank}`);
    await page.click('[data-testid="btn-challenge-arena_r12"]');
    const ar2 = await finishBattle(page);
    assert(ar2.won, 'Expected consecutive victory vs Arena #1');
    const afterAr2 = await readSave(page);
    assert(
      afterAr2.arenaRank === 1 && afterAr2.arenaMedals > afterAr1.arenaMedals,
      'Consecutive Arena #1 win must preserve rank #1 and award medals'
    );
    record('终局四大高难与战斗连控实战', '10-5终战(暂停/倍速/跳过/重播连控) + 镇妖塔50->51层 + 混沌绝域5层全通 + 演武台#1连胜稳榜');

    assert(consoleErrors.length === 0, `Console errors: ${consoleErrors.join('\n')}`);
    assert(pageErrors.length === 0, `Page errors: ${pageErrors.join('\n')}`);
    assert(httpErrors.length === 0, `HTTP>=400 errors: ${httpErrors.join('\n')}`);
    console.log(
      `\nLONG-HORIZON E2E PASSED (${results.length}/${results.length} suites): 0 console errors, 0 page errors, 0 HTTP>=400, 0 NaN/undefined, 0 horizontal overflow.`
    );
  } finally {
    if (browser) await browser.close().catch(() => {});
    killProcessTree(previewProc);
  }
}

main().catch((err) => {
  console.error('LONG-HORIZON E2E FAILED:', err);
  process.exit(1);
});
