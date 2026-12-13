import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PROJECT_ROOT = path.resolve(__dirname, '..');

const CONVERSATION_AUDIT_DIR = path.join(
  os.homedir(),
  '.gemini',
  'antigravity',
  'brain',
  '54ad430d-418b-49a7-8827-9842f03d2e3d',
  'audit-shots',
);
const SCREENSHOT_DIR = process.env.SCREENSHOT_DIR || CONVERSATION_AUDIT_DIR;
const DIST_DIR = process.env.DIST_DIR || 'dist-deep-audit';
const RESOLVED_DIST_DIR = path.isAbsolute(DIST_DIR)
  ? DIST_DIR
  : path.resolve(PROJECT_ROOT, DIST_DIR);
const PREVIEW_PORT = Number(process.env.AUDIT_PORT || 4174);
const PREVIEW_URL = `http://127.0.0.1:${PREVIEW_PORT}`;

const EXTENDED_BEAST_IDS = [
  'bifang',
  'jingwei',
  'chongmingniao',
  'luwu',
  'fuzhu',
  'yingzhao',
  'qinyuan',
  'xuanming',
  'jumang',
  'rushou',
  'xiangliu',
  'qiongqi',
  'taowu',
];

const ARTIFACT_IDS = [
  'donghuangzhong',
  'xuanyuanjian',
  'lianyaohu',
  'nuwashi',
  'pangufu',
  'fuxiqin',
  'shennongding',
  'kunlunjing',
];

const RELIC_IDS = [
  'relic_qingqiu_orb',
  'relic_beiming_scale',
  'relic_zhulong_ember',
  'relic_xuanwu_shell',
  'relic_dijiang_bell',
  'relic_jingwei_stone',
  'relic_baihu_fang',
  'relic_baize_page',
  'relic_yinglong_horn',
  'relic_qilin_jade',
  'relic_hundun_seed',
  'relic_xingtian_seal',
];

const RUNE_SLOT_IDS = ['jiao', 'zhao', 'yu', 'jia'];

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

async function assertNoHorizontalOverflow(page, label, maxWidth = 430) {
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

async function assertAllImagesLoaded(page, label) {
  // Give newly mounted images a brief chance to finish decoding
  await page.evaluate(async () => {
    const imgs = Array.from(document.querySelectorAll('img'));
    await Promise.all(
      imgs.map((img) => {
        if (img.complete) return Promise.resolve();
        return new Promise((resolve) => {
          const timer = setTimeout(resolve, 3000);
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
  });

  const report = await page.evaluate(() => {
    const imgs = Array.from(document.querySelectorAll('img'));
    const broken = imgs
      .filter((img) => !img.complete || img.naturalWidth <= 0)
      .map((img) => ({
        src: img.getAttribute('src') || img.currentSrc || '(no-src)',
        alt: img.getAttribute('alt') || '',
        complete: img.complete,
        naturalWidth: img.naturalWidth,
      }));
    return { total: imgs.length, broken };
  });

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

async function verifyExtendedAssetsViaFetch(page) {
  const includeRound2 =
    process.env.VERIFY_ROUND2_ASSETS === '1' ||
    (fs.existsSync(path.join(RESOLVED_DIST_DIR, 'assets', 'relics')) &&
      fs.existsSync(path.join(RESOLVED_DIST_DIR, 'assets', 'rune-slots')));

  const assetUrls = [
    ...EXTENDED_BEAST_IDS.map((id) => `/assets/beasts-ext/${id}.png`),
    ...ARTIFACT_IDS.map((id) => `/assets/artifacts/${id}.png`),
    ...(includeRound2
      ? [
          ...RELIC_IDS.map((id) => `/assets/relics/${id}.png`),
          ...RUNE_SLOT_IDS.map((id) => `/assets/rune-slots/${id}.png`),
        ]
      : []),
  ];

  const results = await page.evaluate(async (urls) => {
    const out = [];
    for (const url of urls) {
      try {
        const res = await fetch(url);
        const contentType = res.headers.get('content-type') || '';
        const buf = await res.arrayBuffer();
        out.push({
          url,
          status: res.status,
          contentType,
          size: buf.byteLength,
        });
      } catch (err) {
        out.push({
          url,
          status: 0,
          contentType: '',
          size: 0,
          error: String(err),
        });
      }
    }
    return out;
  }, assetUrls);

  const failures = results.filter(
    (r) =>
      r.status !== 200 ||
      !r.contentType.toLowerCase().includes('image/png') ||
      r.size <= 0,
  );
  if (failures.length > 0) {
    throw new Error(
      `Extended asset fetch audit failed: ${JSON.stringify(failures)}`,
    );
  }
  return { count: results.length };
}

async function main() {
  const distIndex = path.join(RESOLVED_DIST_DIR, 'index.html');
  if (!fs.existsSync(distIndex)) {
    throw new Error(
      `Missing ${DIST_DIR}/index.html at ${distIndex}. Run "npx vite build --outDir ${DIST_DIR}" before executing verify_deep_audit.mjs.`,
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
  let totalImgChecks = 0;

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

    // 0. Narrow mobile viewport 375x812 check on HomeHub
    await page.goto(PREVIEW_URL, { waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="screen-home"]', { timeout: 10000 });
    await page.waitForTimeout(250);
    const assetAudit = await verifyExtendedAssetsViaFetch(page);
    await assertNoHorizontalOverflow(page, 'HomeHub 375x812', 375);
    totalImgChecks += await assertAllImagesLoaded(page, 'HomeHub 375x812');
    await safeShot(page, shots, '00_home_375x812.png', '375窄屏首页');

    // Switch to standard mobile audit viewport 430x932
    await page.setViewportSize({ width: 430, height: 932 });
    await page.waitForTimeout(200);
    await assertNoHorizontalOverflow(page, 'HomeHub 430x932', 430);
    totalImgChecks += await assertAllImagesLoaded(page, 'HomeHub 430x932');
    await safeShot(page, shots, '01_home_430x932.png', '430x932 山海界首页总览');

    // 1. HomeHub modals: Check-in, Save, Sect, Adventure
    await page.click('[data-testid="btn-claim-idle"]');
    await page.waitForTimeout(150);
    await page.click('[data-testid="btn-fast-idle"]');
    await page.waitForTimeout(200);

    await page.click('[data-testid="btn-daily-checkin"]');
    await page.waitForSelector('[data-testid="checkin-modal"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'Checkin modal', 430);
    totalImgChecks += await assertAllImagesLoaded(page, 'Checkin modal');
    await page.click('[data-testid="btn-claim-checkin"]');
    await page.waitForTimeout(150);
    await safeShot(page, shots, '02_checkin_modal.png', '七日签到弹窗');
    await page.click('[aria-label="关闭签到弹窗"]');
    await page.waitForSelector('[data-testid="checkin-modal"]', { state: 'detached', timeout: 5000 });

    await page.click('[data-testid="btn-save-modal"]');
    await page.waitForSelector('[data-testid="save-modal"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'Save modal', 430);
    // Round 3: Save diagnostics, SHJ2 export & backup recovery controls
    await page.waitForSelector('[data-testid="save-diagnostics"]', { timeout: 5000 });
    const exportV2Btn = page.locator('[data-testid="btn-export-v2-save"]');
    await exportV2Btn.waitFor({ state: 'visible', timeout: 5000 });
    await exportV2Btn.click();
    await page.waitForTimeout(150);
    const shj2Val = await page.inputValue('[data-testid="save-code-textarea"]');
    if (!shj2Val || !shj2Val.trim().startsWith('SHJ2:')) {
      throw new Error(`Expected SHJ2: save code after clicking btn-export-v2-save, got: ${shj2Val}`);
    }
    await page.waitForSelector('[data-testid="btn-recover-backup"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'Save modal Round 3', 430);
    await safeShot(page, shots, '03_save_modal.png', '存档导入导出弹窗');
    await page.click('[aria-label="关闭存档弹窗"]');
    await page.waitForSelector('[data-testid="save-modal"]', { state: 'detached', timeout: 5000 });

    await page.click('[data-testid="btn-sect-modal"]');
    await page.waitForSelector('[data-testid="sect-modal"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'Sect modal', 430);
    totalImgChecks += await assertAllImagesLoaded(page, 'Sect modal');
    await page.click('[data-testid="btn-sect-pray"]');
    await page.waitForTimeout(150);
    await page.click('[data-testid="btn-sect-tech-atkLv"]');
    await page.waitForTimeout(150);
    await safeShot(page, shots, '04_sect_modal.png', '仙盟供奉与宗门科技弹窗');
    await page.click('[aria-label="关闭仙盟弹窗"]');
    await page.waitForSelector('[data-testid="sect-modal"]', { state: 'detached', timeout: 5000 });

    await page.click('[data-testid="btn-open-adventure"]');
    await page.waitForSelector('[data-testid="adventure-modal"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'Adventure modal', 430);
    await safeShot(page, shots, '05_adventure_modal.png', '山海奇遇弹窗');
    await page.click('[data-testid="adventure-choice-0"]');
    await page.waitForSelector('[data-testid="adventure-modal"]', { state: 'detached', timeout: 5000 });

    // 2. SummonAltar
    await page.click('[data-testid="tab-summon"]');
    await page.waitForSelector('[data-testid="screen-summon"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'SummonAltar', 430);
    await page.click('[data-testid="btn-buy-eggs"]');
    await page.waitForSelector('[data-testid="buy-eggs-modal"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'Buy Eggs modal', 430);
    await page.click('[aria-label="关闭购蛋弹窗"]');
    await page.waitForSelector('[data-testid="buy-eggs-modal"]', { state: 'detached', timeout: 5000 });

    // Round 3: Summon probability breakdown toggle
    await page.click('[data-testid="btn-toggle-rates"]');
    await page.waitForSelector('[data-testid="summon-rates-panel"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'SummonAltar rates panel', 430);
    await safeShot(page, shots, '06a_summon_rates.png', '祭坛概率公示');

    await page.click('[data-testid="btn-summon-10"]');
    await page.waitForSelector('[data-testid="summon-results"]', { timeout: 5000 });
    await page.waitForTimeout(450);
    await assertNoHorizontalOverflow(page, 'SummonAltar results', 430);
    totalImgChecks += await assertAllImagesLoaded(page, 'SummonAltar results');
    await safeShot(page, shots, '06_summon_results.png', '太古祭坛十连孵蛋结果');

    // 3. BeastRoster
    await page.click('[data-testid="tab-beasts"]');
    await page.waitForSelector('[data-testid="screen-beasts"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'BeastRoster', 430);
    await page.click('[data-testid="btn-level-up-5"]');
    await page.waitForTimeout(150);
    await page.click('[data-testid="btn-cycle-skin"]');
    await page.waitForTimeout(150);
    // Round 3: Next-evo preview, batch devour & rune salvage + 4 rune-slot 512px PNG verification
    await page.click('[data-testid="btn-toggle-devour"]');
    await page.waitForSelector('[data-testid="devour-panel"]', { timeout: 5000 });
    await page.waitForSelector('[data-testid="next-evo-preview"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'BeastRoster devour preview', 430);
    await safeShot(page, shots, '07a_beasts_devour.png', '进化预览与吞噬');
    const batchDevourBtn = page.locator('[data-testid="btn-batch-devour-r"]');
    if ((await batchDevourBtn.count()) > 0 && (await batchDevourBtn.isEnabled())) {
      await batchDevourBtn.click();
      await page.waitForTimeout(200);
      const evoModal = page.locator('[data-testid="evolution-celebration-modal"]');
      if ((await evoModal.count()) > 0) {
        await page.click('[data-testid="btn-close-evolution-modal"]');
        await evoModal.waitFor({ state: 'detached', timeout: 5000 });
      }
    }

    await page.waitForSelector('[data-testid="rune-panel"]', { timeout: 5000 });
    await page.locator('[data-testid="rune-panel"]').scrollIntoViewIfNeeded();
    await page.waitForTimeout(250);
    await page.click('[data-testid="btn-forge-rune"]');
    await page.waitForTimeout(150);
    await page.click('[data-testid="btn-auto-runes"]');
    await page.waitForTimeout(200);
    const salvageRBtn = page.locator('[data-testid="btn-salvage-runes-r"]');
    if ((await salvageRBtn.count()) > 0 && (await salvageRBtn.isEnabled())) {
      await salvageRBtn.click();
      await page.waitForTimeout(150);
    }
    for (const slot of ['jiao', 'zhao', 'yu', 'jia']) {
      const slotImgOk = await page.evaluate((s) => {
        const img = document.querySelector(`[data-testid="rune-slot-${s}"] img`);
        return img instanceof HTMLImageElement && img.complete && img.naturalWidth > 0;
      }, slot);
      if (!slotImgOk) {
        throw new Error(`Rune slot <img> for "${slot}" missing or failed to load`);
      }
    }
    totalImgChecks += await assertAllImagesLoaded(page, 'BeastRoster');
    await assertNoHorizontalOverflow(page, 'BeastRoster post-runes', 430);
    await safeShot(page, shots, '07_beasts_roster.png', '异兽详情、皮肤与四象符印');

    // 4. FormationPanel
    await page.click('[data-testid="tab-formation"]');
    await page.waitForSelector('[data-testid="screen-formation"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'FormationPanel', 430);
    await page.click('[data-testid="btn-auto-formation"]');
    await page.waitForTimeout(150);
    // Round 3: Formation presets bar & quick-upgrade formation
    await page.waitForSelector('[data-testid="formation-presets-bar"]', { timeout: 5000 });
    await page.click('[data-testid="btn-save-preset-main"]');
    await page.waitForTimeout(150);
    await page.click('[data-testid="btn-load-preset-main"]');
    await page.waitForTimeout(150);
    const quickUpBtn = page.locator('[data-testid="btn-quick-upgrade-formation"]');
    if ((await quickUpBtn.count()) > 0 && (await quickUpBtn.isEnabled())) {
      await quickUpBtn.click();
      await page.waitForTimeout(150);
    }
    await page.click('[data-testid="stance-heyi"]');
    await page.waitForTimeout(150);
    await page.click('[data-testid="btn-forge-artifact"]');
    await page.waitForTimeout(200);
    totalImgChecks += await assertAllImagesLoaded(page, 'FormationPanel');
    await assertNoHorizontalOverflow(page, 'FormationPanel artifacts/combos', 430);
    await safeShot(page, shots, '08_formation_artifacts.png', '阵法布阵、太古法宝与合击羁绊');

    // 5. DungeonHub: Story battle + Canvas + Tower + Boss + Arena + Secret Realm
    await page.click('[data-testid="tab-dungeon"]');
    await page.waitForSelector('[data-testid="screen-dungeon"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'DungeonHub story', 430);
    totalImgChecks += await assertAllImagesLoaded(page, 'DungeonHub story');

    await page.click('[data-testid="btn-challenge-stage"]');
    await page.waitForSelector('[data-testid="battle-overlay"]', { timeout: 5000 });
    await page.waitForSelector('[data-testid="battle-canvas"]', { timeout: 5000 });
    await page.waitForTimeout(550);
    await assertNoHorizontalOverflow(page, 'BattleCanvas', 430);
    await assertCanvasNonEmpty(page, '[data-testid="battle-canvas"]', 'Story Stage 1-1');
    totalImgChecks += await assertAllImagesLoaded(page, 'BattleCanvas');
    await safeShot(page, shots, '09_battle_canvas.png', '实机战斗画布与 HUD');

    await page.click('[data-testid="btn-battle-skip"]');
    await page.waitForSelector('[data-testid="battle-result-modal"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'BattleResultModal', 430);
    const highlightsBtn = page.locator('[data-testid="btn-battle-highlights"]');
    if ((await highlightsBtn.count()) > 0) {
      await highlightsBtn.click();
      await page.waitForTimeout(150);
      await assertNoHorizontalOverflow(page, 'BattleResultModal highlights', 430);
    }
    const replayBtn = page.locator('[data-testid="btn-battle-replay"]');
    if ((await replayBtn.count()) > 0) {
      await replayBtn.click();
      await page.waitForSelector('[data-testid="battle-canvas"]', { timeout: 5000 });
      await page.waitForTimeout(250);
      await page.click('[data-testid="btn-battle-skip"]');
      await page.waitForSelector('[data-testid="battle-result-modal"]', { timeout: 5000 });
    }
    await safeShot(page, shots, '10_battle_result.png', '战斗胜利结算弹窗');
    await page.click('[data-testid="btn-battle-continue"]');
    await page.waitForSelector('[data-testid="battle-overlay"]', { state: 'detached', timeout: 5000 });

    // Round 3: Recent battles panel toggle in DungeonHub
    const recentBtn = page.locator('[data-testid="btn-toggle-recent-battles"]');
    if ((await recentBtn.count()) > 0) {
      await recentBtn.click();
      await page.waitForSelector('[data-testid="recent-battles-panel"]', { timeout: 5000 });
      await assertNoHorizontalOverflow(page, 'DungeonHub recent battles', 430);
      await safeShot(page, shots, '10b_recent_battles.png', '最近战报面板');
    }

    await page.click('[data-testid="subtab-tower"]');
    await page.waitForSelector('[data-testid="tower-panel"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'DungeonHub tower', 430);
    totalImgChecks += await assertAllImagesLoaded(page, 'DungeonHub tower');

    await page.click('[data-testid="subtab-boss"]');
    await page.waitForSelector('[data-testid="boss-panel"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'DungeonHub boss', 430);
    totalImgChecks += await assertAllImagesLoaded(page, 'DungeonHub boss');
    await safeShot(page, shots, '11_world_boss.png', '轮换世界 Boss 悬赏');

    await page.click('[data-testid="subtab-arena"]');
    await page.waitForSelector('[data-testid="arena-panel"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'DungeonHub arena', 430);
    totalImgChecks += await assertAllImagesLoaded(page, 'DungeonHub arena');
    await safeShot(page, shots, '12_arena.png', '山海演武台与勋章宝库');

    await page.click('[data-testid="subtab-realm"]');
    await page.waitForSelector('[data-testid="realm-panel"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'DungeonHub realm', 430);
    await page.click('[data-testid="realm-diff-hard"]');
    await page.waitForTimeout(100);
    await page.click('[data-testid="btn-start-realm"]');
    await page.waitForSelector('[data-testid="realm-node-node_0_1"]', { timeout: 5000 });
    await page.click('[data-testid="realm-node-node_0_1"]');
    await page.waitForSelector('[data-testid="realm-relic-modal"]', { timeout: 5000 });
    await page.waitForTimeout(200);
    await assertNoHorizontalOverflow(page, 'Realm relic modal', 430);
    totalImgChecks += await assertAllImagesLoaded(page, 'Realm relic modal');
    const relicImgCount = await page.evaluate(() => {
      const imgs = Array.from(document.querySelectorAll('[data-testid="realm-relic-modal"] img'));
      return imgs.filter((img) => img instanceof HTMLImageElement && img.complete && img.naturalWidth > 0).length;
    });
    if (relicImgCount < 3) {
      throw new Error(`Expected >= 3 loaded relic <img>s in realm-relic-modal, got ${relicImgCount}`);
    }
    await safeShot(page, shots, '13a_realm_relic_modal.png', '秘境遗匣遗物原画');
    await page.locator('[data-testid^="btn-pick-relic-"]').first().click();
    await page.waitForSelector('[data-testid="realm-relic-modal"]', { state: 'detached', timeout: 5000 });
    totalImgChecks += await assertAllImagesLoaded(page, 'DungeonHub realm active');
    await safeShot(page, shots, '13_secret_realm.png', '洪荒秘境探索节点图');

    // 6. CodexModal & Quests
    await page.click('[data-testid="tab-codex"]');
    await page.waitForSelector('[data-testid="screen-codex"]', { timeout: 5000 });
    await page.waitForTimeout(300);
    await assertNoHorizontalOverflow(page, 'CodexModal', 430);
    totalImgChecks += await assertAllImagesLoaded(page, 'CodexModal all beasts');
    await safeShot(page, shots, '14_codex_grid.png', '山海全图鉴 32 异兽巡检');

    await page.click('[data-testid="codex-card-kunpeng"]');
    await page.waitForSelector('[data-testid="codex-detail-modal"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'Codex detail modal', 430);
    await page.click('[data-testid="codex-evo-tab-3"]');
    await page.waitForTimeout(200);
    totalImgChecks += await assertAllImagesLoaded(page, 'Codex detail modal');
    await safeShot(page, shots, '15_codex_detail.png', '图鉴异兽详情与四阶形态');
    await page.click('[aria-label="关闭图鉴详情"]');
    await page.waitForSelector('[data-testid="codex-detail-modal"]', { state: 'detached', timeout: 5000 });

    await page.click('[data-testid="subtab-quests"]');
    await page.waitForSelector('[data-testid="quests-panel"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'Quests panel', 430);
    totalImgChecks += await assertAllImagesLoaded(page, 'Quests panel');
    await safeShot(page, shots, '16_quests.png', '山海历练任务面板');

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
      `DEEP AUDIT PASSED: 0 console errors, 0 HTTP>=400, 0 page errors, 0 horizontal overflow, ${assetAudit.count}/${assetAudit.count} fetched PNG assets OK, ${totalImgChecks} <img> checks passed, ${shots.length} screenshots captured.`,
    );
    for (const s of shots) {
      console.log(`Screenshot: ${s.path} | ${s.description}`);
    }
  } catch (err) {
    console.error('DEEP AUDIT FAILED:', err);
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
