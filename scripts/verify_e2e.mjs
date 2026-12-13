import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PROJECT_ROOT = path.resolve(__dirname, '..');
const SCREENSHOT_DIR =
  process.env.SCREENSHOT_DIR || path.join(PROJECT_ROOT, '.e2e-screenshots');
const PREVIEW_URL = 'http://localhost:4173';

function findBrowserExecutable() {
  const candidates = [
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  ];
  for (const exe of candidates) {
    if (fs.existsSync(exe)) return exe;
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
      // Server not ready yet
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`Preview server at ${url} did not respond within ${timeoutMs}ms`);
}

function killProcessTree(child) {
  if (!child || child.killed) return;
  try {
    if (process.platform === 'win32' && child.pid) {
      spawn('taskkill', ['/pid', String(child.pid), '/f', '/t'], {
        stdio: 'ignore',
      });
    } else {
      child.kill('SIGTERM');
    }
  } catch {
    // Ignore cleanup error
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

async function main() {
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  const executablePath = findBrowserExecutable();
  console.log(`Using browser: ${executablePath}`);

  const previewProc = spawn(
    process.platform === 'win32' ? 'npm.cmd' : 'npm',
    ['run', 'preview', '--', '--port', '4173', '--strictPort'],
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

  try {
    await waitForServer(PREVIEW_URL, 15000);
    console.log(`Preview server ready at ${PREVIEW_URL}`);

    browser = await chromium.launch({
      executablePath,
      headless: true,
      args: ['--no-sandbox', '--disable-dev-shm-usage'],
    });

    const context = await browser.newContext({
      viewport: { width: 430, height: 932 },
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
        consoleErrors.push(`HTTP ${res.status()} ${res.url()}`);
      }
    });
    page.on('pageerror', (err) => {
      pageErrors.push(String(err));
    });

    await page.goto(PREVIEW_URL, { waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="screen-home"]', { timeout: 10000 });
    await assertNoHorizontalOverflow(page, 'HomeHub initial');

    // 1. HomeHub: claim idle rewards + fast idle (+2h) + daily check-in + save code modal + open adventure
    await page.click('[data-testid="btn-claim-idle"]');
    await page.waitForTimeout(200);
    await page.click('[data-testid="btn-fast-idle"]');
    await page.waitForTimeout(250);

    // Assert bottom toast-stack does not block top UI
    const toastBox = await page.locator('.toast-stack').boundingBox();
    if (toastBox && toastBox.y < 500) {
      throw new Error(`Expected .toast-stack near bottom above tab bar, got y=${toastBox.y}`);
    }

    // Daily Check-in modal
    await page.click('[data-testid="btn-daily-checkin"]');
    await page.waitForSelector('[data-testid="checkin-modal"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'HomeHub checkin modal');
    await page.click('[data-testid="btn-claim-checkin"]');
    await page.waitForTimeout(200);
    await page.click('[aria-label="关闭签到弹窗"]');
    await page.waitForSelector('[data-testid="checkin-modal"]', {
      state: 'detached',
      timeout: 5000,
    });

    // Save Code export/import modal
    await page.click('[data-testid="btn-save-modal"]');
    await page.waitForSelector('[data-testid="save-modal"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'HomeHub save modal');
    const saveCodeVal = await page.inputValue('[data-testid="save-code-textarea"]');
    if (!saveCodeVal || saveCodeVal.trim().length < 20) {
      throw new Error(`Expected exported save code in textarea, got: ${saveCodeVal}`);
    }
    await page.click('[aria-label="关闭存档弹窗"]');
    await page.waitForSelector('[data-testid="save-modal"]', {
      state: 'detached',
      timeout: 5000,
    });

    // Sect Hall modal: pray + upgrade atkLv
    await page.click('[data-testid="btn-sect-modal"]');
    await page.waitForSelector('[data-testid="sect-modal"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'HomeHub sect modal');
    await page.click('[data-testid="btn-sect-pray"]');
    await page.waitForTimeout(200);
    await page.click('[data-testid="btn-sect-tech-atkLv"]');
    await page.waitForTimeout(200);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'sect.png') });
    await page.click('[aria-label="关闭仙盟弹窗"]');
    await page.waitForSelector('[data-testid="sect-modal"]', {
      state: 'detached',
      timeout: 5000,
    });

    await page.waitForSelector('[data-testid="starter-guide"]', { timeout: 5000 });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'home.png') });

    await page.click('[data-testid="btn-open-adventure"]');
    await page.waitForSelector('[data-testid="adventure-modal"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'HomeHub adventure modal');
    await page.click('[data-testid="adventure-choice-0"]');
    await page.waitForSelector('[data-testid="adventure-modal"]', {
      state: 'detached',
      timeout: 5000,
    });

    // 2. SummonAltar: 10x egg hatch
    await page.click('[data-testid="tab-summon"]');
    await page.waitForSelector('[data-testid="screen-summon"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'SummonAltar');

    const stonesBeforeSummon = await page.textContent('[data-testid="res-eggs"]');
    await page.click('[data-testid="btn-summon-10"]');
    await page.waitForSelector('[data-testid="summon-results"]', { timeout: 5000 });
    await page.waitForTimeout(450);
    const eggsAfterSummon = await page.textContent('[data-testid="res-eggs"]');
    if (stonesBeforeSummon === eggsAfterSummon) {
      throw new Error(`Expected eggs count to decrease after 10x summon (stayed ${eggsAfterSummon})`);
    }
    await assertNoHorizontalOverflow(page, 'SummonAltar results');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'summon.png') });

    // 3. BeastRoster: set leader + level up + devour evolution
    await page.click('[data-testid="tab-beasts"]');
    await page.waitForSelector('[data-testid="screen-beasts"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'BeastRoster');

    // Select 2nd beast in roster and set it as Leader (formation[0])
    await page.locator('[data-testid^="roster-card-"]').nth(1).click();
    await page.waitForTimeout(150);
    const setLeaderBtn = page.locator('[data-testid="btn-set-leader"]');
    if (await setLeaderBtn.isEnabled()) {
      await setLeaderBtn.click();
      await page.waitForTimeout(150);
      if (await setLeaderBtn.isEnabled()) {
        throw new Error('Expected btn-set-leader to become disabled (当前主将) after setting leader');
      }
    }

    await page.click('[data-testid="btn-level-up-5"]');
    await page.waitForTimeout(200);
    await page.click('[data-testid="btn-toggle-devour"]');
    await page.waitForSelector('[data-testid="devour-panel"]', { timeout: 5000 });
    await page.click('[data-testid="btn-auto-select-fodder"]');
    await page.waitForTimeout(200);
    await page.click('[data-testid="btn-confirm-devour"]');
    await page.waitForTimeout(300);

    // Close evolution celebration modal if devour triggered evolution
    const evoModal = page.locator('[data-testid="evolution-celebration-modal"]');
    if ((await evoModal.count()) > 0) {
      await assertNoHorizontalOverflow(page, 'BeastRoster evolution modal');
      await page.click('[data-testid="btn-close-evolution-modal"]');
      await evoModal.waitFor({ state: 'detached', timeout: 5000 });
    }

    await assertNoHorizontalOverflow(page, 'BeastRoster post-devour');

    // Cycle beast visual skin (classic -> gilded) and verify sort toggle
    const skinBtn = page.locator('[data-testid="btn-cycle-skin"]');
    await skinBtn.waitFor({ state: 'visible', timeout: 5000 });
    await skinBtn.click();
    await page.waitForTimeout(200);
    const skinText = await skinBtn.textContent();
    if (!skinText || !skinText.includes('鎏金')) {
      throw new Error(`Expected btn-cycle-skin to show '鎏金' after 1st click, got: ${skinText}`);
    }
    await page.waitForSelector('[data-testid="sort-roster"]', { timeout: 5000 });
    await page.locator('[data-testid="sort-roster"] button').nth(1).click();
    await page.waitForTimeout(150);
    await page.locator('[data-testid="sort-roster"] button').nth(0).click();
    await page.waitForTimeout(150);

    // Four-Symbol Rune System: forge rune + auto-equip runes + verify power increase
    await page.waitForSelector('[data-testid="rune-panel"]', { timeout: 5000 });
    const powerBeforeRunesText = await page.textContent('.power-pill');
    const powerBeforeRunes = Number((powerBeforeRunesText || '').replace(/[^0-9]/g, ''));
    await page.click('[data-testid="btn-forge-rune"]');
    await page.waitForTimeout(200);
    await page.click('[data-testid="btn-auto-runes"]');
    await page.waitForTimeout(250);
    const powerAfterRunesText = await page.textContent('.power-pill');
    const powerAfterRunes = Number((powerAfterRunesText || '').replace(/[^0-9]/g, ''));
    if (!(powerAfterRunes > powerBeforeRunes)) {
      throw new Error(`Expected team power to increase after auto-equipping runes (${powerBeforeRunes} -> ${powerAfterRunes})`);
    }
    await page.locator('[data-testid="rune-panel"]').scrollIntoViewIfNeeded();
    await page.waitForTimeout(150);
    await assertNoHorizontalOverflow(page, 'BeastRoster rune-panel');

    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'beasts.png') });

    // 4. FormationPanel: auto-best deploy + switch stance + forge & upgrade artifact
    await page.click('[data-testid="tab-formation"]');
    await page.waitForSelector('[data-testid="screen-formation"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'FormationPanel');
    await page.click('[data-testid="btn-auto-formation"]');
    await page.waitForTimeout(200);

    // Switch Taigu Battle Stance to 鹤翼疾风阵
    await page.click('[data-testid="stance-heyi"]');
    await page.waitForTimeout(200);
    const heyiSelected = await page
      .locator('[data-testid="stance-heyi"]')
      .evaluate((el) => el.classList.contains('active'));
    if (!heyiSelected) {
      throw new Error('Expected stance-heyi to become active after clicking');
    }

    await page.waitForSelector('[data-testid="artifacts-panel"]', { timeout: 5000 });
    await page.waitForSelector('[data-testid="equipped-artifact-card"]', { timeout: 5000 });
    await page.click('[data-testid="btn-forge-artifact"]');
    await page.waitForTimeout(250);
    await page.click('[data-testid="btn-upgrade-artifact-donghuangzhong"]');
    await page.waitForTimeout(250);
    const equipCardText = await page.textContent('[data-testid="equipped-artifact-card"]');
    if (!equipCardText || !equipCardText.includes('Lv.2')) {
      throw new Error(`Expected donghuangzhong to upgrade to Lv.2, got: ${equipCardText}`);
    }
    await page.waitForSelector('[data-testid="combo-ults-panel"]', { timeout: 5000 });
    const comboText = await page.textContent('[data-testid="combo-ults-panel"]');
    if (!comboText || !comboText.includes('玄虎镇岳破')) {
      throw new Error(`Expected combo-ults-panel to display 玄虎镇岳破, got: ${comboText}`);
    }
    await page.locator('[data-testid="combo-ults-panel"]').scrollIntoViewIfNeeded();
    await page.waitForTimeout(150);
    await assertNoHorizontalOverflow(page, 'FormationPanel combos');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'formation.png') });

    // 5. DungeonHub: main stage battle + Secret Realm expedition & battle
    await page.click('[data-testid="tab-dungeon"]');
    await page.waitForSelector('[data-testid="screen-dungeon"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'DungeonHub');

    // 5a. Main story stage 1-1: watch Canvas play briefly then 3x natural victory
    await page.click('[data-testid="btn-challenge-stage"]');
    await page.waitForSelector('[data-testid="battle-overlay"]', { timeout: 5000 });
    await page.waitForSelector('[data-testid="battle-canvas"]', { timeout: 5000 });
    const battleToastCount = await page.locator('.toast-stack').count();
    if (battleToastCount > 0) {
      throw new Error('Expected .toast-stack to be suppressed while activeBattle is open');
    }
    await page.click('[data-testid="btn-battle-speed"]');
    await page.click('[data-testid="btn-battle-speed"]');
    await page.waitForSelector('[data-testid="battle-result-modal"]', { timeout: 15000 });
    const storyModalText = await page.textContent('[data-testid="battle-result-modal"]');
    if (!storyModalText || !storyModalText.includes('大胜而归')) {
      throw new Error(`Expected story battle victory ('大胜而归'), got: ${storyModalText}`);
    }
    const highlightsBtn = page.locator('[data-testid="btn-battle-highlights"]');
    if ((await highlightsBtn.count()) > 0) {
      await highlightsBtn.click();
      await page.waitForTimeout(150);
    }
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'battle_result.png') });
    await page.click('[data-testid="btn-battle-continue"]');
    await page.waitForSelector('[data-testid="battle-overlay"]', {
      state: 'detached',
      timeout: 5000,
    });

    // Sweep cleared Stage 1-1
    await page.waitForSelector('[data-testid="btn-sweep-stage"]', { timeout: 5000 });
    await page.click('[data-testid="btn-sweep-stage"]');
    await page.waitForTimeout(250);

    // Check Rotating World Boss & Damage Tiers tab
    await page.click('[data-testid="subtab-boss"]');
    await page.waitForSelector('[data-testid="boss-panel"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'DungeonHub World Boss');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'boss.png') });

    // Check Arena Ladder (演武台): challenge Rival #1 (rank 450) and verify rank climbs
    await page.click('[data-testid="subtab-arena"]');
    await page.waitForSelector('[data-testid="arena-rank-badge"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'DungeonHub Arena');
    const rankBefore = await page.textContent('[data-testid="arena-rank-badge"]');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'arena.png') });
    await page.click('[data-testid="btn-challenge-arena_r1"]');
    await page.waitForSelector('[data-testid="battle-overlay"]', { timeout: 5000 });
    await page.click('[data-testid="btn-battle-speed"]');
    await page.click('[data-testid="btn-battle-speed"]');
    await page.waitForSelector('[data-testid="battle-result-modal"]', { timeout: 15000 });
    const arenaResultText = await page.textContent('[data-testid="battle-result-modal"]');
    if (!arenaResultText || !arenaResultText.includes('大胜而归')) {
      throw new Error(`Expected Arena rival #1 victory, got: ${arenaResultText}`);
    }
    await page.click('[data-testid="btn-battle-continue"]');
    await page.waitForSelector('[data-testid="battle-overlay"]', {
      state: 'detached',
      timeout: 5000,
    });
    const rankAfter = await page.textContent('[data-testid="arena-rank-badge"]');
    if (!rankAfter || !rankAfter.includes('450')) {
      throw new Error(`Expected arena rank to climb from (${rankBefore}) to 450, got: ${rankAfter}`);
    }

    // Challenge Rival #2 (rank 380, +40 medals -> 70 total) then redeem Arena Shop Essence (50 medals)
    await page.click('[data-testid="btn-challenge-arena_r2"]');
    await page.waitForSelector('[data-testid="battle-overlay"]', { timeout: 5000 });
    await page.click('[data-testid="btn-battle-speed"]');
    await page.click('[data-testid="btn-battle-speed"]');
    await page.waitForSelector('[data-testid="battle-result-modal"]', { timeout: 15000 });
    await page.click('[data-testid="btn-battle-continue"]');
    await page.waitForSelector('[data-testid="battle-overlay"]', {
      state: 'detached',
      timeout: 5000,
    });
    await page.waitForSelector('[data-testid="arena-shop"]', { timeout: 5000 });
    await page.click('[data-testid="btn-arena-shop-essence"]');
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'arena.png') });

    // 5b. Secret Realm 2.0 (洪荒秘境): select Hard difficulty, start 5-layer expedition, pick relic, visit merchant, fight battle
    await page.click('[data-testid="subtab-realm"]');
    await page.waitForSelector('[data-testid="realm-panel"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'DungeonHub Secret Realm');
    await page.click('[data-testid="realm-diff-hard"]');
    await page.waitForTimeout(150);
    await page.click('[data-testid="btn-start-realm"]');
    await page.waitForSelector('[data-testid="realm-node-node_0_1"]', { timeout: 5000 });
    await page.waitForSelector('[data-testid="realm-node-node_4_0"]', { timeout: 5000 });

    // Trigger Layer 0 Relic node and draft 1 of 3 relics
    await page.click('[data-testid="realm-node-node_0_1"]');
    await page.waitForSelector('[data-testid="realm-relic-modal"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'Realm Relic Modal');
    await page.locator('[data-testid^="btn-pick-relic-"]').first().click();
    await page.waitForSelector('[data-testid="realm-relic-modal"]', {
      state: 'detached',
      timeout: 5000,
    });
    await assertNoHorizontalOverflow(page, 'Secret Realm after relic');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'realm.png') });

    // Visit Layer 1 Traveling Merchant (node_1_2) and buy discounted offer
    await page.waitForSelector('[data-testid="realm-node-node_1_2"]:not([disabled])', { timeout: 5000 });
    await page.click('[data-testid="realm-node-node_1_2"]');
    await page.waitForSelector('[data-testid="realm-merchant-modal"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'Realm Merchant Modal');
    await page.click('[data-testid="btn-realm-buy-offer_egg"]');
    await page.waitForTimeout(200);
    await page.click('[data-testid="btn-close-realm-merchant"]');
    await page.waitForSelector('[data-testid="realm-merchant-modal"]', {
      state: 'detached',
      timeout: 5000,
    });

    // Trigger Layer 2 Elite Battle node (unlocked after Layer 1 merchant, with Hard difficulty HUD pill)
    await page.waitForSelector('[data-testid="realm-node-node_2_2"]:not([disabled])', { timeout: 5000 });
    await page.click('[data-testid="realm-node-node_2_2"]');
    await page.waitForSelector('[data-testid="battle-overlay"]', { timeout: 5000 });
    await page.waitForSelector('[data-testid="battle-canvas"]', { timeout: 5000 });

    // Verify combo gauge renders in bottom HUD when activeCombos exist (starter Xuanwu + Baihu)
    await page.waitForSelector('[data-testid="battle-combo-gauge"]', { timeout: 5000 });

    // Let Canvas play briefly at 1x and verify non-empty canvas drawing
    await page.waitForTimeout(550);
    const canvasInfo = await page.evaluate(() => {
      const canvas = document.querySelector('[data-testid="battle-canvas"]');
      if (!(canvas instanceof HTMLCanvasElement)) return { ok: false, reason: 'missing canvas' };
      return {
        ok: canvas.width > 0 && canvas.height > 0,
        width: canvas.width,
        height: canvas.height,
        dataLen: canvas.toDataURL().length,
      };
    });
    if (!canvasInfo.ok || canvasInfo.dataLen < 3000) {
      throw new Error(`BattleCanvas did not render properly: ${JSON.stringify(canvasInfo)}`);
    }
    await assertNoHorizontalOverflow(page, 'BattleCanvas');
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'battle.png') });

    // Skip realm playback cleanly so 15-round fights never time out
    await page.click('[data-testid="btn-battle-skip"]');
    await page.waitForSelector('[data-testid="battle-result-modal"]', { timeout: 5000 });

    await page.click('[data-testid="btn-battle-continue"]');
    await page.waitForSelector('[data-testid="battle-overlay"]', {
      state: 'detached',
      timeout: 5000,
    });

    // 6. Codex & Quests: search/filter, read lore & claim quest
    await page.click('[data-testid="tab-codex"]');
    await page.waitForSelector('[data-testid="screen-codex"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'CodexModal');

    // Test Codex search & ownership filter
    await page.waitForSelector('[data-testid="codex-search"]', { timeout: 5000 });
    await page.waitForSelector('[data-testid="codex-filter-owned"]', { timeout: 5000 });
    await page.fill('[data-testid="codex-search"]', '鲲鹏');
    await page.waitForTimeout(150);
    const filteredCount = await page.locator('[data-testid="codex-grid"] > *').count();
    if (filteredCount !== 1) {
      throw new Error(`Expected codex search '鲲鹏' to show 1 card, got ${filteredCount}`);
    }
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'codex.png') });
    await page.fill('[data-testid="codex-search"]', '');
    await page.locator('[data-testid="codex-search"]').evaluate((el) => el.blur());
    await page.waitForTimeout(150);

    // Open Kunpeng in Codex and test 4-stage evolution preview tabs
    await page.click('[data-testid="codex-card-kunpeng"]');
    await page.waitForSelector('[data-testid="codex-detail-modal"]', { timeout: 5000 });
    await page.waitForSelector('[data-testid="codex-combo-badges"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'Codex detail modal');
    await page.click('[data-testid="codex-evo-tab-3"]');
    await page.waitForTimeout(200);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'codex_detail.png') });
    // Close modal via close button
    await page.click('[aria-label="关闭图鉴详情"]');
    await page.waitForSelector('[data-testid="codex-detail-modal"]', {
      state: 'detached',
      timeout: 5000,
    });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'codex.png') });

    // Switch to quests subtab and claim all completed quests at once
    await page.click('[data-testid="subtab-quests"]');
    await page.waitForSelector('[data-testid="quests-panel"]', { timeout: 5000 });
    await assertNoHorizontalOverflow(page, 'Quests panel');

    const claimAllBtn = page.locator('[data-testid="btn-claim-all-quests"]');
    await claimAllBtn.waitFor({ state: 'visible', timeout: 5000 });
    if (await claimAllBtn.isDisabled()) {
      throw new Error('Expected btn-claim-all-quests to be enabled after completing quests');
    }
    await claimAllBtn.click();
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'codex_quests.png') });

    // 7. Keyboard shortcut '1' returns to Home + leader portrait shortcut + Desktop 1280x800
    await page.keyboard.press('1');
    await page.waitForSelector('[data-testid="screen-home"]', { timeout: 5000 });
    await page.click('[data-testid="btn-leader-portrait"]');
    await page.waitForSelector('[data-testid="screen-beasts"]', { timeout: 5000 });
    await page.keyboard.press('1');
    await page.waitForSelector('[data-testid="screen-home"]', { timeout: 5000 });
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.waitForTimeout(250);
    await assertNoHorizontalOverflow(page, 'Desktop 1280x800 HomeHub', 1280);
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, 'desktop.png') });

    if (consoleErrors.length > 0) {
      throw new Error(`Console errors detected:\n${consoleErrors.join('\n')}`);
    }
    if (pageErrors.length > 0) {
      throw new Error(`Page errors detected:\n${pageErrors.join('\n')}`);
    }

    console.log('E2E verification PASSED: 0 console errors, 0 page errors, 0 horizontal overflow, full loop verified!');
  } catch (err) {
    console.error('E2E verification FAILED:', err);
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
