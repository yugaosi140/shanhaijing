import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PROJECT_ROOT = path.resolve(__dirname, '..');

const DEFAULT_SHOT_DIR = path.join(
  os.homedir(),
  '.gemini',
  'antigravity',
  'brain',
  '43141990-7716-4fbd-8baf-a148085a6a9c',
  'r3-shots',
);
const SCREENSHOT_DIR = process.env.SCREENSHOT_DIR || DEFAULT_SHOT_DIR;
const DIST_DIR = process.env.DIST_DIR || 'dist';
const RESOLVED_DIST_DIR = path.isAbsolute(DIST_DIR)
  ? DIST_DIR
  : path.resolve(PROJECT_ROOT, DIST_DIR);
const PREVIEW_PORT = Number(process.env.AUDIT_PORT || 4176);
const PREVIEW_URL = `http://127.0.0.1:${PREVIEW_PORT}`;

const RUNE_SLOTS = ['jiao', 'zhao', 'yu', 'jia'];

function findBrowserExecutable() {
  const envCandidates = [
    process.env.CHROME_PATH,
    process.env.EDGE_PATH,
    process.env.PUPPETEER_EXECUTABLE_PATH,
  ].filter(Boolean);

  const localAppData = process.env.LOCALAPPDATA || '';
  const programFiles = process.env['ProgramFiles'] || 'C:\\Program Files';
  const programFilesX86 =
    process.env['ProgramFiles(x86)'] || 'C:\\Program Files (x86)';

  const platformCandidates =
    process.platform === 'win32'
      ? [
          path.join(programFiles, 'Google', 'Chrome', 'Application', 'chrome.exe'),
          path.join(programFilesX86, 'Google', 'Chrome', 'Application', 'chrome.exe'),
          localAppData
            ? path.join(localAppData, 'Google', 'Chrome', 'Application', 'chrome.exe')
            : '',
          path.join(programFilesX86, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
          path.join(programFiles, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
          localAppData
            ? path.join(localAppData, 'Microsoft', 'Edge', 'Application', 'msedge.exe')
            : '',
        ]
      : process.platform === 'darwin'
        ? [
            '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
            '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
          ]
        : [
            '/usr/bin/google-chrome',
            '/usr/bin/chromium',
            '/usr/bin/chromium-browser',
            '/usr/bin/microsoft-edge',
          ];

  const candidates = [...envCandidates, ...platformCandidates].filter(Boolean);
  for (const exe of candidates) {
    if (fs.existsSync(exe)) {
      return exe;
    }
  }
  throw new Error(
    `No local Chrome or Edge executable found. Checked: ${candidates.join(', ')}`,
  );
}

async function waitForServer(url, timeoutMs = 15000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url);
      if (res.ok) return;
    } catch {
      // Server still starting
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`Preview server at ${url} did not respond within ${timeoutMs}ms`);
}

function killProcessTree(child) {
  if (!child || !child.pid) return;
  try {
    if (process.platform === 'win32') {
      spawnSync('taskkill', ['/pid', String(child.pid), '/f', '/t'], {
        stdio: 'ignore',
      });
    } else {
      child.kill('SIGTERM');
    }
  } catch {
    // Ignore cleanup errors
  }
}

async function assertNoHorizontalOverflow(page, label, maxWidth) {
  const metrics = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }));
  if (metrics.scrollWidth > maxWidth) {
    throw new Error(
      `Horizontal overflow on "${label}": scrollWidth=${metrics.scrollWidth} > ${maxWidth} (clientWidth=${metrics.clientWidth})`,
    );
  }
}

async function assertAllImagesLoaded(page, label, scopeSelector = null) {
  await page.evaluate(async (sel) => {
    const root = sel ? document.querySelector(sel) : document;
    if (!root) return;
    const imgs = Array.from(root.querySelectorAll('img'));
    await Promise.all(
      imgs.map((img) => {
        if (img.complete) return Promise.resolve();
        return new Promise((resolve) => {
          const timer = setTimeout(resolve, 3500);
          img.addEventListener(
            'load',
            () => {
              clearTimeout(timer);
              resolve();
            },
            { once: true },
          );
          img.addEventListener(
            'error',
            () => {
              clearTimeout(timer);
              resolve();
            },
            { once: true },
          );
        });
      }),
    );
  }, scopeSelector);

  const report = await page.evaluate((sel) => {
    const root = sel ? document.querySelector(sel) : document;
    if (!root) return { missingRoot: true, total: 0, broken: [] };
    const imgs = Array.from(root.querySelectorAll('img'));
    const broken = imgs
      .filter((img) => !img.complete || img.naturalWidth <= 0)
      .map((img) => ({
        src: img.getAttribute('src') || img.currentSrc || '(no-src)',
        alt: img.getAttribute('alt') || '',
        complete: img.complete,
        naturalWidth: img.naturalWidth,
      }));
    return { missingRoot: false, total: imgs.length, broken };
  }, scopeSelector);

  if (report.missingRoot) {
    throw new Error(`Image check root "${scopeSelector}" missing on "${label}"`);
  }
  if (report.broken.length > 0) {
    throw new Error(
      `Broken <img> detected on "${label}": ${JSON.stringify(report.broken)}`,
    );
  }
  return report.total;
}

async function assertCanvasNonEmpty(page, selector, label) {
  const info = await page.evaluate((sel) => {
    const canvas = document.querySelector(sel);
    if (!(canvas instanceof HTMLCanvasElement)) {
      return { ok: false, reason: `missing canvas ${sel}` };
    }
    return {
      ok: canvas.width > 0 && canvas.height > 0,
      width: canvas.width,
      height: canvas.height,
      dataLen: canvas.toDataURL().length,
    };
  }, selector);
  if (!info.ok || info.dataLen < 3000) {
    throw new Error(
      `Canvas check failed on "${label}": ${JSON.stringify(info)}`,
    );
  }
}

async function safeShot(page, shots, filename, description) {
  const fullPath = path.join(SCREENSHOT_DIR, filename);
  await page.screenshot({ path: fullPath });
  shots.push({ path: fullPath, description });
  return fullPath;
}

async function waitForFirstSelector(page, selectors, timeout = 5000) {
  const combined = selectors.join(', ');
  const loc = page.locator(combined).first();
  await loc.waitFor({ state: 'visible', timeout });
  return loc;
}

async function auditNarrowViewport375(page, shots) {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto(PREVIEW_URL, { waitUntil: 'networkidle' });
  await page.waitForSelector('[data-testid="screen-home"]', { timeout: 10000 });
  await page.waitForTimeout(250);
  await assertNoHorizontalOverflow(page, '375 HomeHub', 375);

  // Check HomeHub audio quick bar drawer & Save modal + audio mixer at 375px width
  const audioDrawerBtn375 = page.locator('[data-testid="btn-toggle-audio-drawer"]');
  if ((await audioDrawerBtn375.count()) > 0) {
    await audioDrawerBtn375.click();
    await page.waitForTimeout(150);
    await assertNoHorizontalOverflow(page, '375 Home audio quick drawer', 375);
    await audioDrawerBtn375.click();
    await page.waitForTimeout(100);
  }
  await page.click('[data-testid="btn-save-modal"]');
  await page.waitForSelector('[data-testid="save-modal"]', { timeout: 5000 });
  await assertNoHorizontalOverflow(page, '375 Save modal & audio mixer', 375);
  await safeShot(page, shots, '01_home_save_375x812.png', '375窄屏存档与音律台');
  await page.click('[aria-label="关闭存档弹窗"]');
  await page.waitForSelector('[data-testid="save-modal"]', { state: 'detached', timeout: 5000 });

  // Quick 375px horizontal overflow sweep across main tabs
  for (const [tabId, screenId, label] of [
    ['tab-summon', 'screen-summon', '375 SummonAltar'],
    ['tab-beasts', 'screen-beasts', '375 BeastRoster'],
    ['tab-formation', 'screen-formation', '375 FormationPanel'],
    ['tab-dungeon', 'screen-dungeon', '375 DungeonHub'],
    ['tab-codex', 'screen-codex', '375 CodexModal'],
  ]) {
    await page.click(`[data-testid="${tabId}"]`);
    await page.waitForSelector(`[data-testid="${screenId}"]`, { timeout: 5000 });
    await page.waitForTimeout(150);
    await assertNoHorizontalOverflow(page, label, 375);
  }

  await page.click('[data-testid="tab-home"]');
  await page.waitForSelector('[data-testid="screen-home"]', { timeout: 5000 });
}

async function runFullAudit430(page, shots) {
  let totalImgChecks = 0;

  await page.setViewportSize({ width: 430, height: 932 });
  await page.goto(PREVIEW_URL, { waitUntil: 'networkidle' });
  await page.waitForSelector('[data-testid="screen-home"]', { timeout: 10000 });
  await page.waitForTimeout(250);
  await assertNoHorizontalOverflow(page, '430 HomeHub', 430);
  totalImgChecks += await assertAllImagesLoaded(page, '430 HomeHub');

  // Claim idle to gain resources for rune forging / upgrades / summoning
  const claimIdleBtn = page.locator('[data-testid="btn-claim-idle"]');
  if ((await claimIdleBtn.count()) > 0 && (await claimIdleBtn.isEnabled())) {
    await claimIdleBtn.click();
    await page.waitForTimeout(150);
  }
  const fastIdleBtn = page.locator('[data-testid="btn-fast-idle"]');
  if ((await fastIdleBtn.count()) > 0 && (await fastIdleBtn.isEnabled())) {
    await fastIdleBtn.click();
    await page.waitForTimeout(150);
  }

  // 1. HomeHub: quick audio drawer + save-modal -> save-diagnostics-card, btn-create-backup, btn-recover-backup, audio-mixer-card
  await page.waitForSelector('[data-testid="btn-toggle-audio-drawer"]', { timeout: 5000 });
  await page.click('[data-testid="btn-toggle-audio-drawer"]');
  await page.waitForSelector('[data-testid="home-audio-quick-bar"]', { timeout: 5000 });
  await assertNoHorizontalOverflow(page, '430 Home audio quick bar', 430);

  await page.click('[data-testid="btn-save-modal"]');
  await page.waitForSelector('[data-testid="save-modal"]', { timeout: 5000 });
  await waitForFirstSelector(page, [
    '[data-testid="save-diagnostics-card"]',
    '[data-testid="save-diagnostics"]',
  ]);

  const createBackupBtn = page.locator('[data-testid="btn-create-backup"]');
  if ((await createBackupBtn.count()) > 0) {
    await createBackupBtn.click();
    await page.waitForTimeout(150);
  }
  const exportV2Btn = page.locator('[data-testid="btn-export-v2-save"]');
  if ((await exportV2Btn.count()) > 0) {
    await exportV2Btn.click();
    await page.waitForTimeout(150);
    const codeVal = await page.inputValue('[data-testid="save-code-textarea"]');
    if (!codeVal || !codeVal.trim().startsWith('SHJ2:')) {
      throw new Error(`Expected SHJ2: save code, got: ${codeVal}`);
    }
  }

  const recoverBtn = page.locator('[data-testid="btn-recover-backup"]');
  await recoverBtn.waitFor({ state: 'visible', timeout: 5000 });
  if (await recoverBtn.isEnabled()) {
    await recoverBtn.click();
    await page.waitForTimeout(150);
  }

  // Audio mixer card checks: toggle BGM, SFX, and adjust volume slider
  await page.waitForSelector('[data-testid="audio-mixer-card"]', { timeout: 5000 });
  await page.click('[data-testid="save-modal"] [data-testid="btn-toggle-bgm"]');
  await page.waitForTimeout(100);
  await page.click('[data-testid="save-modal"] [data-testid="btn-toggle-sfx"]');
  await page.waitForTimeout(100);
  const volSlider = page.locator('[data-testid="save-modal"] [data-testid="input-audio-volume"]');
  await volSlider.waitFor({ state: 'visible', timeout: 5000 });
  await volSlider.fill('65');
  await volSlider.dispatchEvent('change');
  await page.waitForTimeout(150);

  await assertNoHorizontalOverflow(page, '430 Save modal + Audio mixer', 430);
  await safeShot(page, shots, '02_home_save_audio_430.png', '首页存档诊断与音律调音台');
  await page.click('[aria-label="关闭存档弹窗"]');
  await page.waitForSelector('[data-testid="save-modal"]', { state: 'detached', timeout: 5000 });

  // 2. SummonAltar: btn-toggle-rates & 10-pull hatch + image check
  await page.click('[data-testid="tab-summon"]');
  await page.waitForSelector('[data-testid="screen-summon"]', { timeout: 5000 });
  await page.click('[data-testid="btn-toggle-rates"]');
  await page.waitForSelector('[data-testid="summon-rates-panel"]', { timeout: 5000 });
  await assertNoHorizontalOverflow(page, '430 SummonAltar rates', 430);

  await page.click('[data-testid="btn-summon-10"]');
  await page.waitForSelector('[data-testid="summon-results"]', { timeout: 5000 });
  await page.waitForTimeout(450);
  await assertNoHorizontalOverflow(page, '430 SummonAltar results', 430);
  totalImgChecks += await assertAllImagesLoaded(page, '430 SummonAltar results');
  await safeShot(page, shots, '03_summon_rates_hatch.png', '祭坛概率公示与十连孵化');

  // 3. BeastRoster: 4 rune slots HD art, skin pills, salvage R runes, batch devour R
  await page.click('[data-testid="tab-beasts"]');
  await page.waitForSelector('[data-testid="screen-beasts"]', { timeout: 5000 });
  await assertNoHorizontalOverflow(page, '430 BeastRoster', 430);

  // Verify skin direct selector pills
  await page.waitForSelector('[data-testid="skin-direct-selector"]', { timeout: 5000 });
  await page.click('[data-testid="btn-skin-gilded"]');
  await page.waitForTimeout(100);
  await page.click('[data-testid="btn-skin-ink"]');
  await page.waitForTimeout(100);
  await page.click('[data-testid="btn-skin-classic"]');
  await page.waitForTimeout(100);

  // Verify 4 rune slots & their HD art <img>
  await page.waitForSelector('[data-testid="rune-panel"]', { timeout: 5000 });
  for (const slot of RUNE_SLOTS) {
    const slotLoc = page.locator(`[data-testid="rune-slot-${slot}"]`);
    await slotLoc.waitFor({ state: 'visible', timeout: 5000 });
    const imgCount = await slotLoc.locator('img').count();
    if (imgCount <= 0) {
      throw new Error(`Expected HD art <img> inside rune-slot-${slot}`);
    }
  }
  totalImgChecks += await assertAllImagesLoaded(
    page,
    '430 BeastRoster 4 rune slots',
    '[data-testid="rune-panel"]',
  );

  // Forge a few runes and test salvage R runes
  for (let i = 0; i < 3; i += 1) {
    const forgeBtn = page.locator('[data-testid="btn-forge-rune"]');
    if ((await forgeBtn.count()) > 0 && (await forgeBtn.isEnabled())) {
      await forgeBtn.click();
      await page.waitForTimeout(80);
    }
  }
  await page.click('[data-testid="btn-auto-runes"]');
  await page.waitForTimeout(150);

  const salvageRBtn = page
    .locator('[data-testid="btn-salvage-runes-r"], [data-testid="btn-salvage-r-runes"]')
    .first();
  await salvageRBtn.waitFor({ state: 'visible', timeout: 5000 });
  if (await salvageRBtn.isEnabled()) {
    await salvageRBtn.click();
    await page.waitForTimeout(150);
  }

  // Devour panel & batch devour R (if R fodder exists)
  await page.click('[data-testid="btn-toggle-devour"]');
  await page.waitForSelector('[data-testid="devour-panel"]', { timeout: 5000 });
  const batchDevourR = page.locator('[data-testid="btn-batch-devour-r"]');
  await batchDevourR.waitFor({ state: 'visible', timeout: 5000 });
  if (await batchDevourR.isEnabled()) {
    await batchDevourR.click();
    await page.waitForTimeout(200);
    const evoModal = page.locator('[data-testid="evolution-celebration-modal"]');
    if ((await evoModal.count()) > 0) {
      await page.click('[data-testid="btn-close-evolution-modal"]');
      await evoModal.waitFor({ state: 'detached', timeout: 5000 });
    }
  }
  await assertNoHorizontalOverflow(page, '430 BeastRoster full', 430);
  totalImgChecks += await assertAllImagesLoaded(page, '430 BeastRoster full');
  await safeShot(page, shots, '04_beasts_runes_skins.png', '异兽符印原画、皮肤与吞噬');

  // 4. FormationPanel: formation-presets-bar, quick upgrade, counter formation, lineup guide
  await page.click('[data-testid="tab-formation"]');
  await page.waitForSelector('[data-testid="screen-formation"]', { timeout: 5000 });
  await page.click('[data-testid="btn-auto-formation"]');
  await page.waitForTimeout(150);

  await page.waitForSelector('[data-testid="formation-presets-bar"]', { timeout: 5000 });
  await page.click('[data-testid="btn-save-preset-main"]');
  await page.waitForTimeout(150);
  await page.click('[data-testid="btn-load-preset-main"]');
  await page.waitForTimeout(150);

  const quickUpgradeBtn = page
    .locator('[data-testid="btn-quick-upgrade-formation"], [data-testid="btn-quick-upgrade-team"]')
    .first();
  await quickUpgradeBtn.waitFor({ state: 'visible', timeout: 5000 });
  if (await quickUpgradeBtn.isEnabled()) {
    await quickUpgradeBtn.click();
    await page.waitForTimeout(150);
  }

  await page.click('[data-testid="btn-counter-formation"]');
  await page.waitForTimeout(150);

  await page.click('[data-testid="btn-open-lineup-guide"]');
  await page.waitForSelector('[data-testid="lineup-guide-modal"]', { timeout: 5000 });
  await assertNoHorizontalOverflow(page, '430 Lineup guide modal', 430);
  await page.click('[data-testid="tab-lineup-advisor"]');
  await page.waitForSelector('[data-testid="smart-advisor-panel"]', { timeout: 5000 });
  await page.click('[data-testid="btn-close-lineup-guide"]');
  await page.waitForSelector('[data-testid="lineup-guide-modal"]', { state: 'detached', timeout: 5000 });

  await assertNoHorizontalOverflow(page, '430 FormationPanel', 430);
  totalImgChecks += await assertAllImagesLoaded(page, '430 FormationPanel');
  await safeShot(page, shots, '05_formation_presets.png', '布阵预设、均衡升级与智囊');

  // 5. DungeonHub: stage-readiness-bar + Battle 1-1 + highlights + recent battles + realm relic codex (12 imgs) + arena readiness
  await page.click('[data-testid="tab-dungeon"]');
  await page.waitForSelector('[data-testid="screen-dungeon"]', { timeout: 5000 });
  await page.waitForSelector('[data-testid="stage-readiness-bar"]', { timeout: 5000 });
  await assertNoHorizontalOverflow(page, '430 DungeonHub story', 430);

  // 6. Battle canvas: challenge 1-1, wait result modal, expand battle highlights
  await page.click('[data-testid="btn-challenge-stage"]');
  await page.waitForSelector('[data-testid="battle-overlay"]', { timeout: 5000 });
  await page.waitForSelector('[data-testid="battle-canvas"]', { timeout: 5000 });
  await page.waitForTimeout(550);
  await assertNoHorizontalOverflow(page, '430 BattleCanvas', 430);
  await assertCanvasNonEmpty(page, '[data-testid="battle-canvas"]', 'Stage 1-1');
  await safeShot(page, shots, '06_battle_canvas.png', '1-1 实机战斗画布');

  await page.click('[data-testid="btn-battle-skip"]');
  await page.waitForSelector('[data-testid="battle-result-modal"]', { timeout: 5000 });
  const highlightsBtn = page.locator('[data-testid="btn-battle-highlights"]');
  await highlightsBtn.waitFor({ state: 'visible', timeout: 5000 });
  await highlightsBtn.click();
  await page.waitForTimeout(150);
  await assertNoHorizontalOverflow(page, '430 BattleResultModal highlights', 430);
  await safeShot(page, shots, '07_battle_result_highlights.png', '战斗结算与战况高光展开');

  await page.click('[data-testid="btn-battle-continue"]');
  await page.waitForSelector('[data-testid="battle-overlay"]', { state: 'detached', timeout: 5000 });

  // Toggle recent battles bar in DungeonHub
  await page.waitForSelector('[data-testid="btn-toggle-recent-battles"]', { timeout: 5000 });
  await page.click('[data-testid="btn-toggle-recent-battles"]');
  await page.waitForSelector('[data-testid="recent-battles-panel"]', { timeout: 5000 });
  const recentItemCount = await page.locator('[data-testid^="recent-battle-item-"]').count();
  if (recentItemCount <= 0) {
    throw new Error('Expected at least 1 recent battle entry after Stage 1-1');
  }
  await assertNoHorizontalOverflow(page, '430 DungeonHub recent battles', 430);
  await safeShot(page, shots, '08_dungeon_readiness_recent.png', '历练战前评估与最近战报');

  // Switch to subtab-realm & verify 12 relics codex images
  await page.click('[data-testid="subtab-realm"]');
  await page.waitForSelector('[data-testid="realm-panel"]', { timeout: 5000 });
  await page.click('[data-testid="btn-toggle-relic-codex"]');
  await page.waitForSelector('[data-testid="realm-relic-codex-panel"]', { timeout: 5000 });
  const relicImgCount = await assertAllImagesLoaded(
    page,
    '430 Realm relic codex (12 items)',
    '[data-testid="realm-relic-codex-panel"]',
  );
  if (relicImgCount < 12) {
    throw new Error(`Expected 12 relic images in realm-relic-codex-panel, got ${relicImgCount}`);
  }
  totalImgChecks += relicImgCount;
  await assertNoHorizontalOverflow(page, '430 Realm relic codex', 430);
  await safeShot(page, shots, '09_realm_relic_codex.png', '洪荒秘境 12 件太古遗物图鉴');

  // Switch to subtab-arena & verify arena-next-readiness
  await page.click('[data-testid="subtab-arena"]');
  await page.waitForSelector('[data-testid="arena-panel"]', { timeout: 5000 });
  await page.waitForSelector('[data-testid="arena-next-readiness"]', { timeout: 5000 });
  await assertNoHorizontalOverflow(page, '430 Arena readiness', 430);
  totalImgChecks += await assertAllImagesLoaded(page, '430 Arena panel');
  await safeShot(page, shots, '10_arena_readiness.png', '演武台下位对手战前胜率预估');

  // Codex check (32 beasts + detail action button)
  await page.click('[data-testid="tab-codex"]');
  await page.waitForSelector('[data-testid="screen-codex"]', { timeout: 5000 });
  await page.waitForTimeout(250);
  await assertNoHorizontalOverflow(page, '430 CodexModal', 430);
  totalImgChecks += await assertAllImagesLoaded(page, '430 CodexModal grid');
  await page.click('[data-testid="codex-card-kunpeng"]');
  await page.waitForSelector('[data-testid="codex-detail-modal"]', { timeout: 5000 });
  const gotoBtn = await waitForFirstSelector(page, [
    '[data-testid="btn-codex-goto-beast"]',
    '[data-testid="btn-codex-goto-summon"]',
  ]);
  const gotoTestId = await gotoBtn.getAttribute('data-testid');
  await assertNoHorizontalOverflow(page, '430 Codex detail modal', 430);
  await gotoBtn.click();
  await page.waitForSelector('[data-testid="codex-detail-modal"]', { state: 'detached', timeout: 5000 });
  if (gotoTestId === 'btn-codex-goto-beast') {
    await page.waitForSelector('[data-testid="screen-beasts"]', { timeout: 5000 });
  } else {
    await page.waitForSelector('[data-testid="screen-summon"]', { timeout: 5000 });
  }

  // Return to HomeHub & inspect battle history modal
  await page.click('[data-testid="tab-home"]');
  await page.waitForSelector('[data-testid="screen-home"]', { timeout: 5000 });
  await page.click('[data-testid="btn-battle-history"]');
  await page.waitForSelector('[data-testid="battle-history-modal"]', { timeout: 5000 });
  await assertNoHorizontalOverflow(page, '430 BattleHistory modal', 430);
  await safeShot(page, shots, '11_home_battle_history.png', '首页战绩名录最新战报');
  await page.click('[aria-label="关闭战绩名录"]');
  await page.waitForSelector('[data-testid="battle-history-modal"]', { state: 'detached', timeout: 5000 });

  return totalImgChecks;
}

async function main() {
  const distIndex = path.join(RESOLVED_DIST_DIR, 'index.html');
  if (!fs.existsSync(distIndex)) {
    throw new Error(
      `Missing ${DIST_DIR}/index.html at ${distIndex}. Run "npx vite build --outDir ${DIST_DIR}" before executing verify_r3_full.mjs.`,
    );
  }

  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  const executablePath = findBrowserExecutable();
  console.log(`Repo root: ${PROJECT_ROOT}`);
  console.log(`Dist dir: ${RESOLVED_DIST_DIR}`);
  console.log(`Browser: ${executablePath}`);
  console.log(`Screenshot dir: ${SCREENSHOT_DIR}`);

  const viteBin = path.join(PROJECT_ROOT, 'node_modules', 'vite', 'bin', 'vite.js');
  const previewProc = fs.existsSync(viteBin)
    ? spawn(
        process.execPath,
        [
          viteBin,
          'preview',
          '--outDir',
          DIST_DIR,
          '--port',
          String(PREVIEW_PORT),
          '--strictPort',
          '--host',
          '127.0.0.1',
        ],
        {
          cwd: PROJECT_ROOT,
          stdio: ['ignore', 'pipe', 'pipe'],
        },
      )
    : spawn(
        process.platform === 'win32' ? 'npm.cmd' : 'npm',
        [
          'run',
          'preview',
          '--',
          '--outDir',
          DIST_DIR,
          '--port',
          String(PREVIEW_PORT),
          '--strictPort',
          '--host',
          '127.0.0.1',
        ],
        {
          cwd: PROJECT_ROOT,
          stdio: ['ignore', 'pipe', 'pipe'],
          shell: process.platform === 'win32',
        },
      );

  let serverLogs = '';
  previewProc.stdout?.on('data', (chunk) => {
    serverLogs += chunk.toString();
  });
  previewProc.stderr?.on('data', (chunk) => {
    serverLogs += chunk.toString();
  });

  let browser;
  const consoleErrors = [];
  const pageErrors = [];
  const httpErrors = [];
  const shots = [];

  try {
    await waitForServer(PREVIEW_URL, 15000);
    console.log(`Preview server ready at ${PREVIEW_URL}`);

    browser = await chromium.launch({
      executablePath,
      headless: true,
      args: ['--no-sandbox', '--disable-dev-shm-usage'],
    });

    const context = await browser.newContext({
      viewport: { width: 375, height: 812 },
      deviceScaleFactor: 2,
    });
    const page = await context.newPage();

    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        const loc = msg.location()?.url || '';
        consoleErrors.push(loc ? `${msg.text()} (${loc})` : msg.text());
      }
    });
    page.on('response', (res) => {
      if (res.status() >= 400) {
        httpErrors.push(`HTTP ${res.status()} ${res.url()}`);
      }
    });
    page.on('pageerror', (err) => {
      pageErrors.push(String(err));
    });

    await auditNarrowViewport375(page, shots);
    const totalImgChecks = await runFullAudit430(page, shots);

    if (consoleErrors.length > 0) {
      throw new Error(`Console errors detected:\n${consoleErrors.join('\n')}`);
    }
    if (httpErrors.length > 0) {
      throw new Error(`HTTP >= 400 responses detected:\n${httpErrors.join('\n')}`);
    }
    if (pageErrors.length > 0) {
      throw new Error(`Page errors detected:\n${pageErrors.join('\n')}`);
    }

    console.log(
      `R3 FULL AUDIT PASSED: 0 console errors, 0 HTTP>=400, 0 page errors, 0 horizontal overflow (375x812 & 430x932), ${totalImgChecks} <img> checks passed, ${shots.length} screenshots captured.`,
    );
    for (const s of shots) {
      console.log(`Screenshot: ${s.path} | ${s.description}`);
    }
  } catch (err) {
    console.error('R3 FULL AUDIT FAILED:', err);
    if (serverLogs) {
      console.error('Preview server output:\n', serverLogs);
    }
    process.exitCode = 1;
  } finally {
    if (browser) {
      await browser.close().catch(() => {});
    }
    killProcessTree(previewProc);
  }
}

main();
