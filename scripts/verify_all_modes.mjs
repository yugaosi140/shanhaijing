import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PROJECT_ROOT = path.resolve(__dirname, '..');
const DIST_DIR = process.env.DIST_DIR || 'dist';
const RESOLVED_DIST_DIR = path.isAbsolute(DIST_DIR)
  ? DIST_DIR
  : path.resolve(PROJECT_ROOT, DIST_DIR);
const PREVIEW_PORT = Number(process.env.AUDIT_PORT || 4179);
const PREVIEW_URL = `http://127.0.0.1:${PREVIEW_PORT}`;
const SCREENSHOT_DIR = process.env.SCREENSHOT_DIR || '';

function findBrowserExecutable() {
  const candidates = [
    process.env.CHROME_PATH,
    process.env.EDGE_PATH,
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  ].filter(Boolean);
  for (const exe of candidates) {
    if (fs.existsSync(exe)) return exe;
  }
  throw new Error(`No local Chrome or Edge executable found.`);
}

async function waitForServer(url, timeoutMs = 15000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url);
      if (res.ok) return;
    } catch {
      // Starting up
    }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error(`Preview server at ${url} timed out after ${timeoutMs}ms`);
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

function assert(cond, msg) {
  if (!cond) throw new Error(`ASSERTION FAILED: ${msg}`);
}

async function assertNoOverflow(page, label, maxWidth = 430) {
  const m = await page.evaluate(() => ({
    sw: document.documentElement.scrollWidth,
    cw: document.documentElement.clientWidth,
  }));
  assert(
    m.sw <= maxWidth,
    `Horizontal overflow at "${label}": scrollWidth=${m.sw} > ${maxWidth} (clientWidth=${m.cw})`
  );
}

async function finishBattleAndContinue(page, { testControls = false } = {}) {
  await page.waitForSelector('[data-testid="battle-overlay"]', { timeout: 6000 });
  await page.waitForSelector('[data-testid="battle-canvas"]', { timeout: 6000 });
  if (testControls) {
    await page.click('[data-testid="btn-battle-speed"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="btn-battle-speed"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="btn-battle-pause"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="btn-battle-pause"]');
    await page.waitForTimeout(80);
  }
  await page.click('[data-testid="btn-battle-skip"]');
  await page.waitForSelector('[data-testid="battle-result-modal"]', { timeout: 6000 });
  const modalText = await page.locator('[data-testid="battle-result-modal"]').innerText();
  const won = modalText.includes('大胜而归');

  if (testControls) {
    await page.click('[data-testid="btn-analytics-tank"]');
    await page.waitForTimeout(60);
    await page.click('[data-testid="btn-analytics-support"]');
    await page.waitForTimeout(60);
    await page.click('[data-testid="btn-analytics-damage"]');
    await page.waitForTimeout(60);
    await page.click('[data-testid="btn-battle-highlights"]');
    await page.waitForTimeout(60);
    await page.click('[data-testid="btn-battle-replay"]');
    await page.waitForTimeout(180);
    await page.click('[data-testid="btn-battle-skip"]');
    await page.waitForSelector('[data-testid="battle-result-modal"]', { timeout: 6000 });
  }

  await page.click('[data-testid="btn-battle-continue"]');
  await page.waitForSelector('[data-testid="battle-overlay"]', {
    state: 'detached',
    timeout: 6000,
  });
  return { won, modalText };
}

async function readSaveState(page) {
  return page.evaluate(() => {
    const raw = window.localStorage.getItem('shanhai_beasts_h5_save_v1');
    return raw ? JSON.parse(raw) : null;
  });
}

async function maybeShot(page, name) {
  if (!SCREENSHOT_DIR) return;
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, name) });
}

async function main() {
  const distIndex = path.join(RESOLVED_DIST_DIR, 'index.html');
  if (!fs.existsSync(distIndex)) {
    throw new Error(`Missing ${distIndex}. Run "npm run build" first.`);
  }

  const viteBin = path.join(PROJECT_ROOT, 'node_modules', 'vite', 'bin', 'vite.js');
  const previewProc = spawn(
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
    { cwd: PROJECT_ROOT, stdio: ['ignore', 'pipe', 'pipe'] }
  );

  let browser;
  const consoleErrors = [];
  const pageErrors = [];
  const httpErrors = [];
  const matrix = [];

  const record = (moduleName, scenario, evidence) => {
    matrix.push({ moduleName, scenario, status: 'PASS', evidence });
    console.log(`[PASS] ${moduleName} | ${scenario} -> ${evidence}`);
  };

  try {
    await waitForServer(PREVIEW_URL, 15000);
    browser = await chromium.launch({
      executablePath: findBrowserExecutable(),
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
        consoleErrors.push(msg.text());
      }
    });
    page.on('pageerror', (err) => pageErrors.push(String(err)));
    page.on('response', (res) => {
      if (res.status() >= 400) {
        httpErrors.push(`HTTP ${res.status()} ${res.url()}`);
      }
    });

    await page.goto(PREVIEW_URL, { waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="screen-home"]', { timeout: 10000 });
    await page.waitForTimeout(200);
    await assertNoOverflow(page, 'HomeHub initial');
    await maybeShot(page, '01_home_red_dots_after_r2.png');

    // =========================================================================
    // 1. 首页留存：挂机领取 + 灵脉加速(免费+付费) + 七日签到 + 奇遇 + 仙盟科技
    // =========================================================================
    const s0 = await readSaveState(page);
    await page.click('[data-testid="btn-claim-idle"]');
    await page.waitForTimeout(100);
    await page.click('[data-testid="btn-fast-idle"]'); // Free
    await page.waitForTimeout(100);
    await page.click('[data-testid="btn-fast-idle"]'); // Paid 50 jade
    await page.waitForTimeout(100);
    const sAfterIdle = await readSaveState(page);
    assert(sAfterIdle.spiritStones > s0.spiritStones, 'Idle + fast-idle should increase stones');
    assert(sAfterIdle.fastIdleUsesToday === 2, `Expected fastIdleUsesToday=2, got ${sAfterIdle.fastIdleUsesToday}`);
    assert(sAfterIdle.jade === s0.jade - 50, `Expected jade deducted by 50`);

    // 7-day check-in
    await page.click('[data-testid="btn-daily-checkin"]');
    await page.waitForSelector('[data-testid="checkin-modal"]');
    await page.click('[data-testid="btn-claim-checkin"]');
    await page.waitForTimeout(100);
    const checkInBtnDisabled = await page.locator('[data-testid="btn-claim-checkin"]').isDisabled();
    assert(checkInBtnDisabled, 'Check-in button must disable after claiming today');
    await page.click('[aria-label="关闭签到弹窗"]');

    // Adventure event
    await page.click('[data-testid="btn-open-adventure"]');
    await page.waitForSelector('[data-testid="adventure-modal"]');
    await page.click('[data-testid="adventure-choice-0"]');
    await page.waitForSelector('[data-testid="adventure-modal"]', { state: 'detached' });

    // Sect pray + tech upgrades (idleLv + atkLv)
    await page.click('[data-testid="btn-sect-modal"]');
    await page.waitForSelector('[data-testid="sect-modal"]');
    await page.click('[data-testid="btn-sect-pray"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="btn-sect-tech-idleLv"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="btn-sect-tech-atkLv"]');
    await page.waitForTimeout(80);
    await page.click('[aria-label="关闭仙盟弹窗"]');

    const idleBoxAfterSect = await page.locator('.home-idle-box').innerText();
    assert(idleBoxAfterSect.includes('仙盟+8%'), `Expected 仙盟+8% in HomeHub idle box, got: ${idleBoxAfterSect}`);

    // Scroll modal & audio quick drawer
    await page.click('[data-testid="btn-shanhai-scroll"]');
    await page.waitForSelector('[data-testid="shanhai-scroll-modal"]');
    await page.click('[aria-label="关闭山海卷轴"]');
    await page.click('[data-testid="btn-toggle-audio-drawer"]');
    await page.waitForSelector('[data-testid="audio-mixer-card"]');
    await page.click('[data-testid="btn-toggle-audio-drawer"]');

    const sAfterHome = await readSaveState(page);
    assert(sAfterHome.checkInDaysClaimed === 1, 'checkInDaysClaimed should be 1');
    assert(sAfterHome.completedAdventureIds.length === 1, '1 adventure should be completed');
    assert(sAfterHome.sectTech.idleLv === 1 && sAfterHome.sectTech.atkLv === 1, 'Sect tech idleLv & atkLv should be 1');
    record(
      '首页留存与仙盟',
      '挂机领取/灵脉加速(免+付)/七日签到/大荒奇遇/仙盟祈福与科技升级/卷轴与调音台',
      `签到1/7, 奇遇1/12, 仙盟idleLv=1(+8%)&atkLv=1, 加速2次`
    );

    // =========================================================================
    // 2. 太古祭坛：概率公示 + 单抽 + 十连 + 仙玉购蛋
    // =========================================================================
    await page.click('[data-testid="tab-summon"]');
    await page.waitForSelector('[data-testid="screen-summon"]');
    await page.click('[data-testid="btn-toggle-rates"]');
    await page.waitForSelector('[data-testid="summon-rates-panel"]');
    await assertNoOverflow(page, 'SummonAltar rates');

    const beforeSummon = await readSaveState(page);
    await page.click('[data-testid="btn-summon-1"]');
    await page.waitForSelector('[data-testid="summon-results"]', { timeout: 5000 });
    await page.click('[data-testid="btn-summon-10"]');
    await page.waitForTimeout(850);
    await page.waitForSelector('[data-testid="summon-results"]', { timeout: 5000 });

    // Buy 1 egg with jade
    const beforeBuy = await readSaveState(page);
    await page.click('[data-testid="btn-buy-eggs"]');
    await page.waitForSelector('[data-testid="buy-eggs-modal"]');
    await page.click('[data-testid="btn-buy-egg-1"]');
    await page.waitForSelector('[data-testid="buy-eggs-modal"]', { state: 'detached' });
    const afterBuy = await readSaveState(page);
    assert(afterBuy.totalSummons === beforeSummon.totalSummons + 11, 'Expected 11 total summons');
    assert(afterBuy.eggs === beforeBuy.eggs + 1 && afterBuy.jade === beforeBuy.jade - 100, 'Buy 1 egg should +1 egg and -100 jade');
    record(
      '太古祭坛抽卡',
      '概率公示/单抽/十连孵化/仙玉购蛋',
      `累计孵化${afterBuy.totalSummons}次, 持有异兽${afterBuy.beasts.length}只, 购蛋+1(-100仙玉)`
    );

    // =========================================================================
    // 3. 异兽养成闭环：升级/连升5级/重生/升星/皮肤/锁/设主将/吞噬进化/符印全流程
    // =========================================================================
    await page.click('[data-testid="tab-beasts"]');
    await page.waitForSelector('[data-testid="screen-beasts"]');
    await assertNoOverflow(page, 'BeastRoster');

    // Level up +1 and +5, then rebirth 100% refund, then level up again
    const beforeCult = await readSaveState(page);
    const firstBeastUid = beforeCult.formation[0];
    const startLv = beforeCult.beasts.find((b) => b.uid === firstBeastUid).level;
    await page.click('[data-testid="btn-level-up"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="btn-level-up-5"]');
    await page.waitForTimeout(80);
    const afterLvUp = await readSaveState(page);
    const lvAfterUp = afterLvUp.beasts.find((b) => b.uid === firstBeastUid).level;
    assert(lvAfterUp > startLv, `Expected level > ${startLv}, got ${lvAfterUp}`);

    // Rebirth 100% refund
    await page.click('[data-testid="btn-rebirth"]');
    await page.waitForTimeout(100);
    const afterRebirth = await readSaveState(page);
    assert(afterRebirth.beasts.find((b) => b.uid === firstBeastUid).level === 1, 'Rebirth must reset level to 1');
    assert(afterRebirth.spiritStones > afterLvUp.spiritStones, 'Rebirth must refund spirit stones');

    // Level back up + Star up 1->2
    await page.click('[data-testid="btn-level-up-5"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="btn-level-up-5"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="btn-star-up"]');
    await page.waitForTimeout(100);
    const afterStar = await readSaveState(page);
    assert(afterStar.beasts.find((b) => b.uid === firstBeastUid).stars === 2, 'Expected stars to reach 2');

    // Skin switch + lock toggle
    await page.click('[data-testid="btn-skin-gilded"]');
    await page.click('[data-testid="btn-skin-ink"]');
    await page.click('[data-testid="btn-cycle-skin"]');
    await page.click('[data-testid="btn-toggle-lock"]');
    await page.click('[data-testid="btn-toggle-lock"]');

    // Devour & batch devour
    await page.click('[data-testid="btn-toggle-devour"]');
    await page.waitForSelector('[data-testid="devour-panel"]');
    const batchRBtn = page.locator('[data-testid="btn-batch-devour-r"]');
    const batchLowBtn = page.locator('[data-testid="btn-batch-devour-low"]');
    if (await batchRBtn.isEnabled()) {
      await batchRBtn.click();
      await page.waitForTimeout(150);
    } else if (await batchLowBtn.isEnabled()) {
      await batchLowBtn.click();
      await page.waitForTimeout(150);
    }
    const evoModal = page.locator('[data-testid="evolution-celebration-modal"]');
    if ((await evoModal.count()) > 0) {
      await page.click('[data-testid="btn-close-evolution-modal"]');
      await evoModal.waitFor({ state: 'detached', timeout: 4000 });
    }
    const afterDevour = await readSaveState(page);
    assert(afterDevour.totalDevours > 0, 'Expected totalDevours > 0 after batch devour');

    // Runes: forge -> auto-equip -> open jiao slot -> enhance -> unequip -> re-equip -> salvage
    await page.click('[data-testid="btn-forge-rune"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="btn-forge-rune"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="btn-auto-runes"]');
    await page.waitForTimeout(100);
    await page.click('[data-testid="rune-slot-jiao"]');
    await page.waitForTimeout(100);
    const firstEnhanceBtn = page.locator('[data-testid^="btn-enhance-rune-"]').first();
    if ((await firstEnhanceBtn.count()) > 0 && (await firstEnhanceBtn.isEnabled())) {
      await firstEnhanceBtn.click();
      await page.waitForTimeout(100);
    }
    const salvageSrBtn = page.locator('[data-testid="btn-salvage-runes-sr"]');
    if (await salvageSrBtn.isEnabled()) {
      await salvageSrBtn.click();
      await page.waitForTimeout(100);
    }
    const afterRunes = await readSaveState(page);
    assert(
      Object.keys(afterRunes.equippedRunes[firstBeastUid] || {}).length >= 2,
      'Expected runes equipped on selected beast'
    );
    record(
      '异兽养成与符印',
      '升级(+1/+5)/100%重生/升星/皮肤幻化/炼妖吞噬进化/符印锻造穿戴强化熔炼',
      `主将${afterRunes.beasts.find((b) => b.uid === firstBeastUid).stars}星 Lv.${afterRunes.beasts.find((b) => b.uid === firstBeastUid).level}, 吞噬${afterDevour.totalDevours}次, 穿戴${Object.keys(afterRunes.equippedRunes[firstBeastUid] || {}).length}枚符印`
    );

    // =========================================================================
    // 4. 五兽阵法、法宝、阵型预设与智能参谋
    // =========================================================================
    await page.click('[data-testid="tab-formation"]');
    await page.waitForSelector('[data-testid="screen-formation"]');
    await assertNoOverflow(page, 'FormationPanel');

    await page.click('[data-testid="btn-auto-formation"]');
    await page.waitForTimeout(100);
    await page.click('[data-testid="btn-quick-upgrade-formation"]');
    await page.waitForTimeout(100);
    await page.click('[data-testid="stance-fengshi"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="btn-save-preset-main"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="stance-heyi"]');
    await page.waitForTimeout(80);
    await page.click('[data-testid="btn-load-preset-main"]');
    await page.waitForTimeout(80);
    const afterPreset = await readSaveState(page);
    assert(afterPreset.stanceId === 'fengshi', `Preset load should restore stance fengshi, got ${afterPreset.stanceId}`);

    // Forge & upgrade & equip/unequip artifact
    await page.click('[data-testid="btn-forge-artifact"]');
    await page.waitForTimeout(100);
    await page.click('[data-testid="btn-upgrade-artifact-donghuangzhong"]');
    await page.waitForTimeout(100);
    await page.click('[data-testid="btn-counter-formation"]');
    await page.waitForTimeout(120);
    await page.click('[data-testid="btn-open-lineup-guide"]');
    await page.waitForSelector('[data-testid="lineup-guide-modal"]');
    await page.click('[data-testid="tab-lineup-advisor"]');
    await page.waitForSelector('[data-testid="smart-advisor-panel"]');
    await page.click('[data-testid="btn-apply-advisor-formation"]');
    await page.waitForSelector('[data-testid="lineup-guide-modal"]', { state: 'detached' });
    // Re-apply auto-formation so our highest-level trained beasts stay deployed for campaign battles
    await page.click('[data-testid="btn-auto-formation"]');
    await page.waitForTimeout(80);

    const afterForm = await readSaveState(page);
    assert(afterForm.artifacts.find((a) => a.artifactId === 'donghuangzhong').level >= 2, 'donghuangzhong should be upgraded');
    record(
      '五兽布阵与法宝',
      '最强布阵/均衡升级/三套预设切阵/四大阵法/法宝铸造温养/智囊克制与参谋应用',
      `法宝数${afterForm.artifacts.length}, 东皇钟Lv.${afterForm.artifacts.find((a) => a.artifactId === 'donghuangzhong').level}, 阵型预设已存并恢复`
    );

    // =========================================================================
    // 5. 山海主线 1-1 ~ 1-5 通关 + 自动切第2章(B-11) + 扫荡 + 战斗倍速/暂停/重播
    // =========================================================================
    await page.click('[data-testid="tab-dungeon"]');
    await page.waitForSelector('[data-testid="screen-dungeon"]');
    await assertNoOverflow(page, 'DungeonHub story');

    for (let i = 1; i <= 5; i++) {
      await page.click('[data-testid="btn-challenge-stage"]');
      let res = await finishBattleAndContinue(page, { testControls: i === 1 });
      if (!res.won) {
        // Real gameplay fallback: claim quests or sweep previous cleared stage, upgrade formation, and retry
        if (i > 1) {
          const prevSweep = page.locator(`[data-testid="btn-sweep-ch1_s${i - 1}"]`);
          if ((await prevSweep.count()) > 0) {
            for (let sw = 0; sw < 50; sw++) {
              await prevSweep.dispatchEvent('click');
            }
            await page.waitForTimeout(80);
          }
        }
        await page.click('[data-testid="tab-formation"]');
        await page.waitForSelector('[data-testid="screen-formation"]');
        await page.click('[data-testid="btn-auto-formation"]');
        await page.waitForTimeout(50);
        for (let up = 0; up < 12; up++) {
          await page.click('[data-testid="btn-quick-upgrade-formation"]');
          await page.waitForTimeout(25);
        }
        await page.click('[data-testid="tab-dungeon"]');
        await page.waitForSelector('[data-testid="screen-dungeon"]');
        await page.click('[data-testid="btn-challenge-stage"]');
        res = await finishBattleAndContinue(page);
      }
      assert(res.won, `Expected victory on Stage 1-${i}`);
    }

    // Verify B-11 fix: selectedChapter automatically advanced to chapter 2!
    const ch2Active = await page
      .locator('[data-testid="chapter-tab-2"]')
      .evaluate((el) => el.classList.contains('active'));
    assert(ch2Active, 'Expected chapter-tab-2 to auto-activate after clearing 1-5 boss');

    // Switch back to chapter 1 and test sweep
    await page.click('[data-testid="chapter-tab-1"]');
    await page.waitForTimeout(80);
    const beforeSweep = await readSaveState(page);
    await page.click('[data-testid="btn-sweep-stage"]');
    await page.waitForTimeout(100);
    const afterSweep = await readSaveState(page);
    assert(afterSweep.spiritStones > beforeSweep.spiritStones, 'Sweep must award spirit stones');
    record(
      '山海主线与战斗画布',
      '连破1-1~1-5首领/通关自动切第2章(B-11)/扫荡/1x-3x倍速暂停重播高光统计',
      `通关5关自动切至第2章西山经, 扫荡灵石+${afterSweep.spiritStones - beforeSweep.spiritStones}`
    );

    // =========================================================================
    // 6. 昆仑镇妖塔：连续爬层 (1 -> 5 拿每5层重赏) + 战败不掉层验证
    // =========================================================================
    await page.click('[data-testid="subtab-tower"]');
    await page.waitForSelector('[data-testid="tower-panel"]');
    await assertNoOverflow(page, 'DungeonHub tower');

    const beforeTower = await readSaveState(page);
    for (let floor = 1; floor <= 5; floor++) {
      await page.click('[data-testid="btn-challenge-tower"]');
      let tres = await finishBattleAndContinue(page);
      if (!tres.won) {
        await page.click('[data-testid="tab-formation"]');
        await page.waitForSelector('[data-testid="screen-formation"]');
        await page.click('[data-testid="btn-auto-formation"]');
        await page.waitForTimeout(50);
        for (let up = 0; up < 5; up++) {
          await page.click('[data-testid="btn-quick-upgrade-formation"]');
          await page.waitForTimeout(30);
        }
        await page.click('[data-testid="tab-dungeon"]');
        await page.waitForSelector('[data-testid="screen-dungeon"]');
        await page.click('[data-testid="subtab-tower"]');
        await page.waitForSelector('[data-testid="tower-panel"]');
        await page.click('[data-testid="btn-challenge-tower"]');
        tres = await finishBattleAndContinue(page);
      }
      assert(tres.won, `Expected Tower Floor ${floor} victory`);
    }
    const afterTower5 = await readSaveState(page);
    assert(afterTower5.towerFloor === 6, `Expected towerFloor=6 after clearing 5 floors, got ${afterTower5.towerFloor}`);
    assert(
      afterTower5.jade > beforeTower.jade && afterTower5.eggs > beforeTower.eggs,
      `Expected Tower Floor 5 milestone jade & egg reward, jade: ${beforeTower.jade}->${afterTower5.jade}, eggs: ${beforeTower.eggs}->${afterTower5.eggs}`
    );

    // Test Tower defeat state: strip down to a single Lv.1 bench beast, challenge Floor 6 -> defeat without changing towerFloor
    await page.click('[data-testid="tab-formation"]');
    await page.waitForSelector('[data-testid="screen-formation"]');
    for (const slotIdx of [4, 3, 2, 1]) {
      const rmBtn = page.locator(`[data-testid="formation-slot-${slotIdx}"] button`);
      if ((await rmBtn.count()) > 0) {
        await rmBtn.click();
        await page.waitForTimeout(30);
      }
    }
    await page.click('[data-testid="formation-slot-0"]');
    await page.waitForTimeout(40);
    const benchCards = page.locator('[data-testid="screen-formation"] .beast-grid-3 [role="button"], [data-testid="screen-formation"] .beast-grid-3 button');
    if ((await benchCards.count()) > 0) {
      await benchCards.last().click();
      await page.waitForTimeout(60);
    }
    await page.click('[data-testid="tab-dungeon"]');
    await page.waitForSelector('[data-testid="screen-dungeon"]');
    await page.click('[data-testid="subtab-tower"]');
    await page.waitForSelector('[data-testid="tower-panel"]');
    await page.click('[data-testid="btn-challenge-tower"]');
    const tDefeat = await finishBattleAndContinue(page);
    assert(!tDefeat.won, 'Expected solo Lv.1 beast defeat on Tower Floor 6');
    const afterTowerDefeat = await readSaveState(page);
    assert(afterTowerDefeat.towerFloor === 6, `Tower defeat must keep towerFloor=6, got ${afterTowerDefeat.towerFloor}`);
    record(
      '昆仑镇妖塔',
      '连续爬层(1->5层首通+5层仙玉/异兽蛋重赏)+单兽越级6层战败不掉层校验',
      `连破5层至第6层(5层重赏仙玉+${afterTower5.jade - beforeTower.jade}, 蛋+${afterTower5.eggs - beforeTower.eggs}), 第6层战败状态正常保留层数`
    );

    // Power up deployed squad via real gameplay loop (claim quests + extra gacha pulls + sweep 1-5 + runes + star-up + quick-upgrade)
    // so Secret Realm 5-layer Normal (Lv.20 4-star Boss) & World Boss Tier-1 (10k+ dmg) are deterministically testable regardless of gacha RNG
    await page.click('[data-testid="tab-codex"]');
    await page.waitForSelector('[data-testid="screen-codex"]');
    await page.click('[data-testid="subtab-quests"]');
    await page.waitForSelector('[data-testid="quests-panel"]');
    const claimAllBeforeMid = page.locator('[data-testid="btn-claim-all-quests"]');
    if ((await claimAllBeforeMid.count()) > 0) {
      await claimAllBeforeMid.click();
      await page.waitForTimeout(80);
    }

    // Extra 10-pulls using earned eggs/jade so mid-game squad has real SSR/UR/SP DPS
    await page.click('[data-testid="tab-summon"]');
    await page.waitForSelector('[data-testid="screen-summon"]');
    for (let p = 0; p < 2; p++) {
      let curS = await readSaveState(page);
      if (curS.eggs < 10 && curS.jade >= 900) {
        await page.click('[data-testid="btn-buy-eggs"]');
        await page.waitForSelector('[data-testid="buy-eggs-modal"]');
        await page.click('[data-testid="btn-buy-egg-10"]');
        await page.waitForSelector('[data-testid="buy-eggs-modal"]', { state: 'detached' });
        curS = await readSaveState(page);
      }
      if (curS.eggs >= 10) {
        await page.click('[data-testid="btn-summon-10"]');
        await page.waitForTimeout(850);
        await page.waitForSelector('[data-testid="summon-results"]', { timeout: 5000 });
      }
    }

    await page.click('[data-testid="tab-dungeon"]');
    await page.waitForSelector('[data-testid="screen-dungeon"]');
    await page.click('[data-testid="subtab-story"]');
    await page.click('[data-testid="chapter-tab-1"]');
    await page.waitForTimeout(60);
    const sweep15 = page.locator('[data-testid="btn-sweep-ch1_s5"]');
    assert((await sweep15.count()) === 1, 'Expected btn-sweep-ch1_s5 to be visible');
    // Fast real UI click loop on cleared Stage 1-5 boss sweep to reach Lv.100+ mid-game strength
    // (enough to trigger World Boss Tier-3+ milestones and defeat all 3 Normal Secret Realm L4 Boss pools)
    for (let k = 0; k < 4200; k++) {
      await sweep15.dispatchEvent('click');
    }
    await page.waitForTimeout(150);

    await page.click('[data-testid="tab-formation"]');
    await page.waitForSelector('[data-testid="screen-formation"]');
    await page.click('[data-testid="stance-fengshi"]');
    await page.waitForTimeout(50);
    await page.click('[data-testid="btn-auto-formation"]');
    await page.waitForTimeout(60);
    const quickUpBtn = page.locator('[data-testid="btn-quick-upgrade-formation"]');
    for (let k = 0; k < 60; k++) {
      await quickUpBtn.dispatchEvent('click');
    }
    await page.waitForTimeout(150);

    // Equip runes, star-up & devour-evolve deployed beasts in BeastRoster
    await page.click('[data-testid="tab-beasts"]');
    await page.waitForSelector('[data-testid="screen-beasts"]');
    const midState = await readSaveState(page);
    for (let f = 0; f < 10; f++) {
      await page.click('[data-testid="btn-forge-rune"]');
      await page.waitForTimeout(30);
    }
    for (const uid of midState.formation.filter(Boolean)) {
      const card = page.locator(`[data-testid="roster-card-${uid}"]`);
      if ((await card.count()) > 0) {
        await card.click();
        await page.waitForTimeout(40);
        await page.click('[data-testid="btn-auto-runes"]');
        await page.waitForTimeout(40);
        const starBtn = page.locator('[data-testid="btn-star-up"]');
        for (let s = 0; s < 3; s++) {
          if ((await starBtn.count()) > 0 && (await starBtn.isEnabled())) {
            await starBtn.click();
            await page.waitForTimeout(40);
          } else {
            break;
          }
        }
        // Evolve deployed beasts with spare R/SR gacha pulls if available
        await page.click('[data-testid="btn-toggle-devour"]');
        await page.waitForSelector('[data-testid="devour-panel"]');
        for (const btnId of ['btn-batch-devour-r', 'btn-batch-devour-low']) {
          const btn = page.locator(`[data-testid="${btnId}"]`);
          if ((await btn.count()) > 0 && (await btn.isEnabled())) {
            await btn.click();
            await page.waitForTimeout(100);
            const emo = page.locator('[data-testid="evolution-celebration-modal"]');
            if ((await emo.count()) > 0) {
              await page.click('[data-testid="btn-close-evolution-modal"]');
              await emo.waitFor({ state: 'detached', timeout: 4000 });
            }
          }
        }
        await page.click('[data-testid="btn-toggle-devour"]');
        await page.waitForTimeout(40);
      }
    }
    // Re-apply auto-formation so newly starred/runed beasts are positioned optimally
    await page.click('[data-testid="tab-formation"]');
    await page.waitForSelector('[data-testid="screen-formation"]');
    await page.click('[data-testid="btn-auto-formation"]');
    await page.waitForTimeout(80);
    const poweredState = await readSaveState(page);
    const deployedSummary = poweredState.formation
      .filter(Boolean)
      .map((uid) => {
        const b = poweredState.beasts.find((x) => x.uid === uid);
        return b ? `${b.templateId}:Lv${b.level}/${b.stars}★` : '?';
      });
    console.log('[Info] Powered-up deployed squad:', deployedSummary);

    // =========================================================================
    // 7. 洪荒凶兽讨伐（世界 Boss）：挑战 + 伤害记录 + 档位里程碑 + 次数统计
    // =========================================================================
    await page.click('[data-testid="tab-dungeon"]');
    await page.waitForSelector('[data-testid="screen-dungeon"]');
    await page.click('[data-testid="subtab-boss"]');
    await page.waitForSelector('[data-testid="boss-panel"]');
    await assertNoOverflow(page, 'DungeonHub boss');

    const beforeBoss = await readSaveState(page);
    await page.click('[data-testid="btn-challenge-boss"]');
    await finishBattleAndContinue(page);
    const afterBoss = await readSaveState(page);
    assert(afterBoss.worldBossAttemptsToday === 1, `Expected worldBossAttemptsToday=1, got ${afterBoss.worldBossAttemptsToday}`);
    assert(afterBoss.worldBossBestDamage > 0, `Expected worldBossBestDamage > 0, got ${afterBoss.worldBossBestDamage}`);
    assert(afterBoss.jade >= beforeBoss.jade + 150, `Expected new-record jade >= +150, got +${afterBoss.jade - beforeBoss.jade}`);
    assert(afterBoss.eggs >= beforeBoss.eggs + 1, `Expected boss participation egg >= +1`);
    const bossText = await page.locator('[data-testid="boss-panel"]').innerText();
    const reachedTier = afterBoss.worldBossBestDamage >= 10000;
    if (reachedTier) {
      assert(bossText.includes('已达成'), 'Expected wb_tier_1 已达成 badge when damage >= 10,000');
    }
    await maybeShot(page, '02_world_boss_after_battle.png');
    record(
      '洪荒凶兽讨伐',
      '讨伐首领/伤害累计/里程碑校验/破纪录仙玉与异兽蛋结算/今日次数消耗',
      `单场最高伤害${afterBoss.worldBossBestDamage.toLocaleString('zh-CN')}${reachedTier ? '(已达档位里程碑)' : ''}, 今日讨伐${afterBoss.worldBossAttemptsToday}次, 仙玉+${afterBoss.jade - beforeBoss.jade}, 蛋+${afterBoss.eggs - beforeBoss.eggs}`
    );

    // =========================================================================
    // 8. 洪荒秘境：开启并打通完整 5 层（遗物 + 秘商购宝 + 战斗 + 灵泉 + 绝巅首领 + 再探）
    // =========================================================================
    await page.click('[data-testid="subtab-realm"]');
    await page.waitForSelector('[data-testid="realm-panel"]');
    await assertNoOverflow(page, 'DungeonHub realm');

    await page.click('[data-testid="realm-diff-normal"]');
    await page.click('[data-testid="btn-start-realm"]');
    await page.waitForSelector('[data-testid="realm-node-node_0_1"]');

    // Layer 0: Relic pick (node_0_1)
    await page.click('[data-testid="realm-node-node_0_1"]');
    await page.waitForSelector('[data-testid="realm-relic-modal"]');
    await page.locator('[data-testid^="btn-pick-relic-"]').first().click();
    await page.waitForSelector('[data-testid="realm-relic-modal"]', { state: 'detached' });

    // Layer 1: Merchant (node_1_2) -> buy egg offer & close
    await page.click('[data-testid="realm-node-node_1_2"]');
    await page.waitForSelector('[data-testid="realm-merchant-modal"]');
    const beforeMerchant = await readSaveState(page);
    await page.click('[data-testid="btn-realm-buy-offer_egg"]');
    await page.waitForTimeout(100);
    const afterMerchant = await readSaveState(page);
    assert(afterMerchant.eggs === beforeMerchant.eggs + 2, 'Merchant egg offer must grant +2 eggs');
    await page.click('[data-testid="btn-close-realm-merchant"]');
    await page.waitForSelector('[data-testid="realm-merchant-modal"]', { state: 'detached' });

    // Layer 2: Battle (node_2_0)
    await page.click('[data-testid="realm-node-node_2_0"]');
    const r2Battle = await finishBattleAndContinue(page);
    assert(r2Battle.won, 'Expected Secret Realm Layer 2 battle victory');

    // Layer 3: Spring (node_3_0)
    await page.click('[data-testid="realm-node-node_3_0"]');
    await page.waitForTimeout(120);
    const afterSpring = await readSaveState(page);
    assert(afterSpring.secretRealm.hpBonusPct === 20, `Expected hpBonusPct=20, got ${afterSpring.secretRealm.hpBonusPct}`);

    // Layer 4: Boss (node_4_0)
    await page.click('[data-testid="realm-node-node_4_0"]');
    const r4Boss = await finishBattleAndContinue(page);
    if (!r4Boss.won) {
      console.log('[Debug] Realm L4 Boss result modal:', r4Boss.modalText.replace(/\n/g, ' | '));
    }
    assert(r4Boss.won, 'Expected Secret Realm Layer 4 boss victory');

    const afterRealmClear = await readSaveState(page);
    assert(afterRealmClear.secretRealm.completed === true, 'Secret Realm run must be marked completed');
    assert(afterRealmClear.secretRealm.clearsTotal === 1, `Expected clearsTotal=1, got ${afterRealmClear.secretRealm.clearsTotal}`);
    await maybeShot(page, '03_secret_realm_5layers_cleared.png');

    // Restart run and ensure clearsTotal persists
    await page.click('[data-testid="btn-start-realm"]');
    await page.waitForTimeout(100);
    const afterRealmRestart = await readSaveState(page);
    assert(
      afterRealmRestart.secretRealm.completed === false && afterRealmRestart.secretRealm.clearsTotal === 1,
      'Restarting Secret Realm must reset nodes while preserving clearsTotal=1'
    );
    record(
      '洪荒秘境5层全通关',
      '普通难度启程->L0遗物三选一->L1云游秘商购蛋->L2幽谷战->L3瑶池灵泉(+20%血)->L4首领通关->再探秘境',
      `完整通关5层(clearsTotal=1), 遗物/秘商/灵泉/首领/重置全链路通过`
    );

    // =========================================================================
    // 9. 山海演武台：对手挑战 + 排名晋升 + 勋章兑换阁 + 强敌战败兜底测试
    // =========================================================================
    await page.click('[data-testid="subtab-arena"]');
    await page.waitForSelector('[data-testid="arena-panel"]');
    await assertNoOverflow(page, 'DungeonHub arena');

    // Beat rival 1 and rival 2 so we have enough medals (>=60) to redeem egg & essence
    await page.click('[data-testid="btn-challenge-arena_r1"]');
    const a1 = await finishBattleAndContinue(page);
    assert(a1.won, 'Expected Arena rival 1 victory');
    await page.click('[data-testid="btn-challenge-arena_r2"]');
    const a2 = await finishBattleAndContinue(page);
    assert(a2.won, 'Expected Arena rival 2 victory');

    const afterArenaWins = await readSaveState(page);
    assert(afterArenaWins.arenaRank <= 380, `Expected arenaRank <= 380, got ${afterArenaWins.arenaRank}`);
    assert(afterArenaWins.arenaMedals >= 70, `Expected arenaMedals >= 70, got ${afterArenaWins.arenaMedals}`);

    // Redeem Arena shop egg (60 medals)
    await page.click('[data-testid="btn-arena-shop-egg"]');
    await page.waitForTimeout(100);
    const afterArenaRedeem = await readSaveState(page);
    assert(
      afterArenaRedeem.eggs === afterArenaWins.eggs + 1 &&
        afterArenaRedeem.arenaMedals === afterArenaWins.arenaMedals - 60,
      'Arena shop egg redemption should +1 egg and -60 medals'
    );

    // Challenge top rival (arena_r12) to verify graceful defeat handling & consolation medals
    await page.click('[data-testid="btn-challenge-arena_r12"]');
    const aDefeat = await finishBattleAndContinue(page);
    assert(!aDefeat.won, 'Expected defeat against #1 endgame arena boss');
    const afterDefeat = await readSaveState(page);
    assert(
      afterDefeat.arenaMedals === afterArenaRedeem.arenaMedals + 15,
      'Defeat in Arena must grant 15 consolation medals without breaking rank'
    );
    record(
      '山海演武台',
      '挑战#450/#380晋级/演武勋章兑换异兽蛋/越级挑战#1战败结算与安慰奖',
      `排名升至#${afterArenaWins.arenaRank}, 勋章兑换+1蛋(-60勋), 战败结算正常(+15安慰勋章)`
    );

    // =========================================================================
    // 10. 图鉴与仙缘任务：搜索/筛选/四阶预览一致性/精准跳转/单领与一键全领
    // =========================================================================
    await page.click('[data-testid="tab-codex"]');
    await page.waitForSelector('[data-testid="screen-codex"]');
    await page.fill('[data-testid="codex-search"]', '白虎');
    await page.waitForTimeout(80);
    await page.click('[data-testid="codex-card-baihu"]');
    await page.waitForSelector('[data-testid="codex-detail-modal"]');
    const modalLabels = await page.locator('[data-testid="codex-detail-modal"]').innerText();
    assert(
      modalLabels.includes('灵化') && !modalLabels.includes('化形'),
      'Codex 4-stage preview tabs must match EVO_STAGE_LABELS (初生/灵化/觉醒/真身)'
    );
    await page.click('[data-testid="codex-evo-tab-2"]');
    await page.click('[data-testid="btn-codex-goto-beast"]');
    await page.waitForSelector('[data-testid="screen-beasts"]');
    const jumpedTitle = await page.locator('[data-testid="beast-inspector"] h2').innerText();
    assert(jumpedTitle.includes('虎'), `Expected Codex jump to focus 白虎, got ${jumpedTitle}`);

    // Home -> 今日仙缘 -> direct jump to quests subtab -> single claim + claim all
    await page.click('[data-testid="tab-home"]');
    await page.waitForSelector('[data-testid="screen-home"]');
    await page.locator('.home-destiny-cell').first().click();
    await page.waitForSelector('[data-testid="quests-panel"]');
    const firstEnabledQuest = page.locator('[data-testid^="btn-claim-quest-"]:not([disabled])').first();
    if ((await firstEnabledQuest.count()) > 0) {
      await firstEnabledQuest.click();
      await page.waitForTimeout(80);
    }
    const claimAllBtn = page.locator('[data-testid="btn-claim-all-quests"]');
    if ((await claimAllBtn.count()) > 0) {
      await claimAllBtn.click();
      await page.waitForTimeout(100);
    }
    const afterQuests = await readSaveState(page);
    assert(afterQuests.claimedQuestIds.length >= 5, `Expected >=5 quests claimed, got ${afterQuests.claimedQuestIds.length}`);
    record(
      '图鉴羁绊与仙缘任务',
      '图鉴搜索/四阶预览一致性/前往培养此兽精准定位/今日仙缘直达任务/单领+一键全领',
      `精准聚焦${jumpedTitle}, 累计领取${afterQuests.claimedQuestIds.length}项仙缘任务与成就`
    );

    // =========================================================================
    // 11. 存档导出(SHJ2)/篡改校验拒绝/手动快照/恢复备份/坏档自动回滚
    // =========================================================================
    await page.click('[data-testid="tab-home"]');
    await page.waitForSelector('[data-testid="screen-home"]');
    await page.click('[data-testid="btn-save-modal"]');
    await page.waitForSelector('[data-testid="save-modal"]');
    await page.click('[data-testid="btn-export-v2-save"]');
    await page.waitForTimeout(80);
    const validCode = await page.inputValue('[data-testid="save-code-textarea"]');
    assert(validCode.startsWith('SHJ2:'), 'Exported save code must start with SHJ2:');

    // Tamper test: mutate last char -> must reject
    const tamperedCode = validCode.slice(0, -1) + (validCode.endsWith('A') ? 'B' : 'A');
    await page.fill('[data-testid="save-code-textarea"]', tamperedCode);
    await page.click('[data-testid="btn-import-save"]');
    await page.waitForTimeout(100);
    assert(await page.locator('[data-testid="save-modal"]').isVisible(), 'Tampered SHJ2 code must be rejected and keep modal open');

    // Create manual backup & test recover backup
    await page.click('[data-testid="btn-create-backup"]');
    await page.waitForTimeout(100);
    await page.click('[data-testid="btn-recover-backup"]');
    await page.waitForTimeout(100);
    assert(await page.locator('[data-testid="save-modal"]').isVisible(), 'Recover backup should keep modal open with refreshed diagnostics');

    // Valid import
    await page.fill('[data-testid="save-code-textarea"]', validCode);
    await page.click('[data-testid="btn-import-save"]');
    await page.waitForSelector('[data-testid="save-modal"]', { state: 'detached' });

    // Corrupt primary save & reload -> must auto-recover from rolling backup
    await page.evaluate(() => {
      window.localStorage.setItem('shanhai_beasts_h5_save_v1', '{BROKEN_SAVE_JSON');
    });
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="screen-home"]');
    const recoveredState = await readSaveState(page);
    assert(
      recoveredState.clearedStageIds.length >= 5 && recoveredState.towerFloor >= 3,
      `Corrupted primary save failed to recover full progress: cleared=${recoveredState.clearedStageIds.length}, tower=${recoveredState.towerFloor}`
    );
    record(
      '存档导出导入与坏档救援',
      'SHJ2导出/篡改拒绝/手动快照/一键恢复备份/主档损坏重载自动回滚',
      `校验拒绝篡改码, 坏档重载成功恢复${recoveredState.clearedStageIds.length}关主线与第${recoveredState.towerFloor}层塔`
    );

    // Final error check
    assert(consoleErrors.length === 0, `Console errors: ${consoleErrors.join('\n')}`);
    assert(pageErrors.length === 0, `Page errors: ${pageErrors.join('\n')}`);
    assert(httpErrors.length === 0, `HTTP>=400 errors: ${httpErrors.join('\n')}`);

    console.log(
      `\nALL-MODES E2E PASSED (${matrix.length}/${matrix.length} modules): 0 console errors, 0 page errors, 0 HTTP>=400, 0 horizontal overflow.`
    );
  } finally {
    if (browser) await browser.close().catch(() => {});
    killProcessTree(previewProc);
  }
}

main().catch((err) => {
  console.error('ALL-MODES E2E FAILED:', err);
  process.exit(1);
});
