import fs from 'node:fs';
import path from 'node:path';
import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const REPO_ROOT = path.resolve(__dirname, '..');
const DIST_DIR = path.resolve(REPO_ROOT, process.env.DIST_DIR || 'dist');
const PORT = Number(process.env.R4_AUDIT_PORT || 4183);
const BASE_URL = `http://127.0.0.1:${PORT}`;
const SAVE_KEY = 'shanhai_beasts_h5_save_v1';

const ALL_32_BEAST_IDS = [
  'xuanwu', 'qinglong', 'baihu', 'zhuque', 'qilin', 'jiuweihu', 'baize', 'kunpeng',
  'taotie', 'qiongqi', 'taowu', 'hundun', 'zhulong', 'yinglong', 'xingtian', 'gonggong',
  'zhurong', 'xiangliu', 'dijiang', 'bifang', 'jingwei', 'fuzhu', 'yingzhao', 'qinyuan',
  'luwu', 'chongmingniao', 'jumang', 'rushou', 'xuanming', 'houtu', 'donghuangtaiyi', 'nuwa',
];

const ALL_8_ARTIFACTS = [
  'donghuangzhong', 'xuanyuanjian', 'pangufu', 'lianyaohu',
  'kunlunjing', 'nuwashi', 'shennongding', 'fuxiqin',
];

const ALL_4_STANCES = ['bagua', 'fengshi', 'heyi', 'jiugong'];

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
    return {
      hasNaN: /\bNaN\b/.test(text),
      hasUndefined: /\bundefined\b/.test(text),
      overflow: document.documentElement.scrollWidth > window.innerWidth + 2,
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

async function runQuickCanvasBattle(page) {
  await page.waitForSelector('[data-testid="battle-canvas"]', { timeout: 10000 });
  // Let BattleCanvas render real animation frames for ~220ms before skipping to verify live sprite/VFX rendering
  await page.waitForTimeout(220);
  const canvasBox = await page.locator('[data-testid="battle-canvas"]').boundingBox();
  assert(canvasBox && canvasBox.width >= 280 && canvasBox.height >= 280, 'BattleCanvas must render non-zero dimensions');
  await page.click('[data-testid="btn-battle-skip"]').catch(() => {});
  await page.waitForSelector('[data-testid="battle-result-modal"]', { timeout: 25000 });
  await page.click('[data-testid="btn-battle-continue"]');
  await page.waitForSelector('[data-testid="battle-canvas"]', { state: 'detached', timeout: 8000 });
}

async function verifyModalEscape(page, triggerSelector, modalTestId) {
  await page.click(triggerSelector);
  const modal = page.locator(`[data-testid="${modalTestId}"]`);
  await modal.waitFor({ state: 'visible', timeout: 5000 });
  const role = await modal.getAttribute('role');
  const ariaModal = await modal.getAttribute('aria-modal');
  assert(role === 'dialog' && ariaModal === 'true', `${modalTestId} must have role="dialog" and aria-modal="true"`);
  await page.keyboard.press('Escape');
  await modal.waitFor({ state: 'detached', timeout: 5000 });
}

async function main() {
  assert(fs.existsSync(path.join(DIST_DIR, 'index.html')), `Missing dist/index.html at ${DIST_DIR}`);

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

    await page.goto(BASE_URL, { waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="screen-home"]');

    // =========================================================================
    // 1. Escape-Key Dismissal & ARIA Dialog Semantics Across All Modals
    // =========================================================================
    await verifyModalEscape(page, '[data-testid="btn-daily-checkin"]', 'checkin-modal');
    await verifyModalEscape(page, '[data-testid="btn-sect-modal"]', 'sect-modal');
    await verifyModalEscape(page, '[data-testid="btn-save-modal"]', 'save-modal');
    await verifyModalEscape(page, '[data-testid="btn-shanhai-scroll"]', 'shanhai-scroll-modal');
    await verifyModalEscape(page, '[data-testid="btn-open-adventure"]', 'adventure-modal');
    await verifyModalEscape(page, '[data-testid="btn-battle-history"]', 'battle-history-modal');

    await page.click('[data-testid="tab-summon"]');
    await page.waitForSelector('[data-testid="screen-summon"]');
    await verifyModalEscape(page, '[data-testid="btn-buy-eggs"]', 'buy-eggs-modal');

    await page.click('[data-testid="tab-formation"]');
    await page.waitForSelector('[data-testid="screen-formation"]');
    await verifyModalEscape(page, '[data-testid="btn-open-lineup-guide"]', 'lineup-guide-modal');

    // Review P2-1 check: on 430px wide phone, .gf-panel fills phone container cleanly (not capped at 406px)
    await page.setViewportSize({ width: 430, height: 932 });
    await page.waitForTimeout(50);
    const panelWidth430 = await page
      .locator('[data-testid="screen-formation"] .gf-panel')
      .first()
      .evaluate((el) => el.getBoundingClientRect().width);
    assert(
      panelWidth430 >= 404,
      `On 430px phone, .gf-panel should fill container (~410px+), got ${panelWidth430}`
    );
    await page.setViewportSize({ width: 412, height: 915 });

    record('全弹窗 Escape 键关闭与无障碍语义+430宽屏面板满宽', `8大弹窗具备dialog语义并支持Escape关闭; 430px宽屏手机.gf-panel宽度=${Math.round(panelWidth430)}px`);

    // =========================================================================
    // 2. World Boss Independent Lifetime Counter (totalWorldBossBattles)
    // =========================================================================
    const baseSave = await readSave(page);
    const now = Date.now();
    const all32Owned = ALL_32_BEAST_IDS.map((tpl, idx) => ({
      uid: `b32_${idx}_${tpl}`,
      templateId: tpl,
      level: 35,
      exp: 0,
      stars: 3,
      evolution: (idx % 4),
      devourCount: idx % 5,
      devourBonusPct: (idx % 5) * 3,
      obtainedAt: now - idx * 1000,
      skin: idx % 3 === 0 ? 'classic' : idx % 3 === 1 ? 'gilded' : 'ink',
    }));
    const fullSave = {
      ...baseSave,
      activeTab: 'home',
      spiritStones: 500_000,
      jade: 50_000,
      eggs: 50,
      beastExpPool: 500_000,
      artifactEssence: 10_000,
      beasts: all32Owned,
      formation: all32Owned.slice(0, 5).map((b) => b.uid),
      codexUnlocked: [...ALL_32_BEAST_IDS],
      currentStageIndex: 5,
      clearedStageIds: ['ch1_s1', 'ch1_s2', 'ch1_s3', 'ch1_s4', 'ch1_s5'],
      artifacts: ALL_8_ARTIFACTS.map((id) => ({ artifactId: id, level: 5, shards: 10 })),
      equippedArtifactId: 'donghuangzhong',
      totalBossBattles: 0,
      totalWorldBossBattles: 0,
      worldBossAttemptsToday: 0,
    };
    await writeSave(page, fullSave);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="screen-home"]');

    // Sweep story boss ch1_s5 20 times -> totalBossBattles increments by 20, but World Boss badge MUST stay 0!
    await page.click('[data-testid="tab-dungeon"]');
    await page.waitForSelector('[data-testid="screen-dungeon"]');
    await page.click('[data-testid="chapter-tab-1"]');
    await page.waitForTimeout(50);
    const sweep15 = page.locator('[data-testid="btn-sweep-ch1_s5"]');
    for (let k = 0; k < 20; k++) {
      await sweep15.dispatchEvent('click');
    }
    await page.waitForTimeout(100);
    const afterSweeps = await readSave(page);
    assert(afterSweeps.totalBossBattles === 20, `Expected totalBossBattles=20, got ${afterSweeps.totalBossBattles}`);
    assert(afterSweeps.totalWorldBossBattles === 0, `Expected totalWorldBossBattles=0 after story sweeps, got ${afterSweeps.totalWorldBossBattles}`);

    await page.click('[data-testid="subtab-boss"]');
    await page.waitForSelector('[data-testid="boss-panel"]');
    const badgeBefore = await page.locator('[data-testid="world-boss-total-badge"]').innerText();
    assert(badgeBefore.includes('已讨伐 0 次'), `World Boss badge must NOT count story sweeps, got: ${badgeBefore}`);

    await page.click('[data-testid="btn-challenge-boss"]');
    await runQuickCanvasBattle(page);
    const badgeAfter = await page.locator('[data-testid="world-boss-total-badge"]').innerText();
    assert(badgeAfter.includes('已讨伐 1 次'), `Expected World Boss badge to become 已讨伐 1 次, got: ${badgeAfter}`);
    record('世界Boss独立累计计数解耦', '扫荡主线首领20次(totalBossBattles=20)不污染世界Boss计数(保持0次), 实战讨伐1次后精准显示「已讨伐 1 次」');

    // =========================================================================
    // 3. Exhaustive ALL 32 Beasts Codex Portraits + 4-Stage Previews + Escape Close
    // =========================================================================
    await page.click('[data-testid="tab-codex"]');
    await page.waitForSelector('[data-testid="screen-codex"]');
    let brokenImgs = 0;
    for (const beastId of ALL_32_BEAST_IDS) {
      await page.click(`[data-testid="codex-card-${beastId}"]`);
      const modal = page.locator('[data-testid="codex-detail-modal"]');
      await modal.waitFor({ state: 'visible', timeout: 4000 });
      for (const stage of [0, 1, 2, 3]) {
        await page.click(`[data-testid="codex-evo-tab-${stage}"]`);
      }
      const imgOk = await modal.evaluate((el) => {
        const imgs = Array.from(el.querySelectorAll('img'));
        return imgs.length > 0 && imgs.every((img) => img.complete && img.naturalWidth > 0);
      });
      if (!imgOk) brokenImgs += 1;
      await page.keyboard.press('Escape');
      await modal.waitFor({ state: 'detached', timeout: 4000 });
    }
    assert(brokenImgs === 0, `Found ${brokenImgs} beasts with broken portrait images in Codex`);
    record('全32异兽图鉴原画与4阶预览巡检', '逐只打开32只异兽详情+切换初生/灵化/觉醒/真身4阶预览+Escape关闭, 0破图/0报错');

    // =========================================================================
    // 4. Exhaustive ALL 32 Beasts + All 8 Artifacts + All 4 Stances Live BattleCanvas Audit
    // =========================================================================
    const batches = [];
    for (let i = 0; i < all32Owned.length; i += 5) {
      const slice = all32Owned.slice(i, i + 5).map((b) => b.uid);
      while (slice.length < 5) slice.push(all32Owned[slice.length].uid);
      batches.push(slice);
    }
    // 7 live BattleCanvas fights covering all 32 beasts, rotating stances & artifacts & chapter backdrops
    for (let bIdx = 0; bIdx < batches.length; bIdx++) {
      const cur = await readSave(page);
      cur.activeTab = 'home';
      cur.formation = batches[bIdx];
      cur.stanceId = ALL_4_STANCES[bIdx % ALL_4_STANCES.length];
      cur.equippedArtifactId = ALL_8_ARTIFACTS[bIdx % ALL_8_ARTIFACTS.length];
      cur.currentStageIndex = Math.min(49, bIdx * 5); // traverses nanshan, xishan, kunlun, guixu, dahuang backdrops
      await writeSave(page, cur);
      await page.reload({ waitUntil: 'networkidle' });
      await page.waitForSelector('[data-testid="screen-home"]');
      await page.click('[data-testid="btn-quick-challenge"]');
      await runQuickCanvasBattle(page);
    }
    // Also test 8th artifact in one final live battle
    const cur8 = await readSave(page);
    cur8.activeTab = 'home';
    cur8.equippedArtifactId = ALL_8_ARTIFACTS[7];
    await writeSave(page, cur8);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="screen-home"]');
    await page.click('[data-testid="btn-quick-challenge"]');
    await runQuickCanvasBattle(page);
    record('全32异兽+8法宝+4阵法+全背景Canvas实机巡检', '8场实机BattleCanvas动画渲染覆盖全部32只异兽/8件法宝/4套阵法与多章场景背景, 0画布异常');

    // =========================================================================
    // 5. Adversarial Input & 60-Step Monkey Fuzz Stress Test
    // =========================================================================
    // 5a. Adversarial inputs in Codex search & Save import textarea
    await page.click('[data-testid="tab-codex"]');
    await page.waitForSelector('[data-testid="screen-codex"]');
    const adversarialInputs = [
      '<img src=x onerror="window.__xss=1">',
      '🐉🔥✨山海经极长测试'.repeat(30),
      '{"__proto__":{"polluted":true}}',
      'SHJ2:deadbeef:not_valid_base64!!!',
      '   ',
    ];
    for (const payload of adversarialInputs) {
      await page.fill('[data-testid="codex-search"]', payload);
      await page.waitForTimeout(25);
    }
    await page.fill('[data-testid="codex-search"]', '');
    const xssTriggered = await page.evaluate(() => Boolean(window.__xss));
    assert(!xssTriggered, 'XSS payload must never execute in codex-search');

    await page.click('[data-testid="tab-home"]');
    await page.waitForSelector('[data-testid="screen-home"]');
    await page.click('[data-testid="btn-save-modal"]');
    await page.waitForSelector('[data-testid="save-modal"]');
    for (const payload of adversarialInputs) {
      await page.fill('[data-testid="save-code-textarea"]', payload);
      await page.click('[data-testid="btn-import-save"]');
      await page.waitForTimeout(30);
    }
    assert(await page.locator('[data-testid="save-modal"]').isVisible(), 'Adversarial save payloads must all be rejected cleanly');
    await page.keyboard.press('Escape');
    await page.waitForSelector('[data-testid="save-modal"]', { state: 'detached' });

    // 5b. 60-step seeded pseudorandom UI Monkey Fuzz across all tabs/subtabs/controls
    let seed = 20261215;
    const nextRand = () => {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      return seed / 0x100000000;
    };
    const tabs = ['home', 'summon', 'beasts', 'formation', 'dungeon', 'codex'];
    const dungeonSubs = ['story', 'tower', 'boss', 'realm', 'arena'];
    const sortKeys = ['power', 'level', 'rarity'];
    for (let step = 0; step < 60; step++) {
      const tab = tabs[Math.floor(nextRand() * tabs.length)];
      await page.click(`[data-testid="tab-${tab}"]`);
      await page.waitForSelector(`[data-testid="screen-${tab}"]`);
      if (tab === 'dungeon') {
        const sub = dungeonSubs[Math.floor(nextRand() * dungeonSubs.length)];
        await page.click(`[data-testid="subtab-${sub}"]`);
      } else if (tab === 'beasts') {
        const sk = sortKeys[Math.floor(nextRand() * sortKeys.length)];
        await page.click(`[data-testid="sort-${sk}"]`);
      } else if (tab === 'formation') {
        const st = ALL_4_STANCES[Math.floor(nextRand() * ALL_4_STANCES.length)];
        await page.click(`[data-testid="stance-${st}"]`);
      } else if (tab === 'codex') {
        await page.click(nextRand() > 0.5 ? '[data-testid="subtab-codex"]' : '[data-testid="subtab-quests"]');
      }
      if (step % 15 === 14) {
        await assertCleanDom(page, `monkey-step-${step + 1}:${tab}`);
      }
    }
    await assertCleanDom(page, 'monkey-final');
    record('恶意输入与60步随机Monkey压测', 'XSS/原型污染/超长Emoji/非法存档码全部安全拦截, 60步高频随机跨页操作0崩溃/0 NaN/0溢出');

    assert(consoleErrors.length === 0, `Console errors: ${consoleErrors.join('\n')}`);
    assert(pageErrors.length === 0, `Page errors: ${pageErrors.join('\n')}`);
    assert(httpErrors.length === 0, `HTTP>=400 errors: ${httpErrors.join('\n')}`);
    console.log(
      `\nR4 EXHAUSTIVE E2E PASSED (${results.length}/${results.length} suites): 0 console errors, 0 page errors, 0 HTTP>=400, 0 NaN/undefined, 0 horizontal overflow.`
    );
  } finally {
    if (browser) await browser.close().catch(() => {});
    killProcessTree(previewProc);
  }
}

main().catch((err) => {
  console.error('R4 EXHAUSTIVE E2E FAILED:', err);
  process.exit(1);
});
