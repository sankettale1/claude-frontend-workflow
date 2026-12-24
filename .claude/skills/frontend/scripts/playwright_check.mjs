#!/usr/bin/env node
/**
 * Full-page screenshots and runtime checks with Playwright (playwright-core).
 *
 * Usage:
 *   node .claude/skills/frontend/scripts/playwright_check.mjs <url> <componentDir>
 *        [--widths 390,768,1440] [--chrome /path/to/chrome] [--report-dir <dir>]
 *
 * With three widths the screenshots are <componentDir>/screenshots/mobile.png, tablet.png
 * and desktop.png (smallest, middle, largest). Any other PNG in that folder is removed on
 * each run, so the folder keeps only the final captures.
 *
 * With --report-dir, writes <dir>/checks.json: console errors, failed requests,
 * axe violations and LCP per width.
 *
 * Needs Node 20+ and the packages in this folder: npm --prefix .claude/skills/frontend/scripts install
 * Without --chrome, Playwright uses its own browser (npx playwright install chromium).
 */
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';

const LABELS = ['mobile', 'tablet', 'desktop'];
const SCROLL_PASS = `(async () => {
  for (let y = 0; y < document.documentElement.scrollHeight; y += 300) {
    window.scrollTo(0, y);
    await new Promise((r) => setTimeout(r, 80));
  }
  window.scrollTo(0, 0);
  await new Promise((r) => setTimeout(r, 700));
  return true;
})()`;
const LCP_OBSERVER = `window.__lcp = null;
  new PerformanceObserver((list) => { window.__lcp = list.getEntries().at(-1).startTime; })
    .observe({ type: 'largest-contentful-paint', buffered: true });`;
const AXE_RUN = `(async () => {
  const r = await window.axe.run(document, { resultTypes: ['violations'] });
  return r.violations.map((v) => ({ id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.length }));
})()`;

function parseArgs(argv) {
  const opts = { widths: '390,768,1440', chrome: null, reportDir: null };
  const positional = [];
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--widths') opts.widths = argv[++i];
    else if (argv[i] === '--chrome') opts.chrome = argv[++i];
    else if (argv[i] === '--report-dir') opts.reportDir = argv[++i];
    else positional.push(argv[i]);
  }
  return { url: positional[0], componentDir: positional[1], ...opts };
}

function loadPackages() {
  const require = createRequire(import.meta.url);
  try {
    const { chromium } = require('playwright-core');
    const axePath = join(dirname(require.resolve('axe-core')), 'axe.min.js');
    return { chromium, axe: readFileSync(axePath, 'utf8') };
  } catch {
    return null;
  }
}

async function capture(pkgs, url, widths, chrome) {
  const browser = await pkgs.chromium.launch({ headless: true, ...(chrome ? { executablePath: chrome } : {}) });
  const ignoreHTTPSErrors = /\.ddev\.site$|^localhost$|^127\.0\.0\.1$/.test(new URL(url).hostname);
  const work = mkdtempSync(join(tmpdir(), 'pwcheck-'));
  const shots = [];
  const checks = { url, date: new Date().toISOString().slice(0, 10), widths: {} };
  try {
    for (const width of widths) {
      const label = widths.length === 3 ? LABELS[widths.indexOf(width)] : `w${width}`;
      const ctx = await browser.newContext({ viewport: { width, height: 900 }, deviceScaleFactor: 1, ignoreHTTPSErrors });
      const page = await ctx.newPage();
      const consoleErrors = [];
      const failedRequests = [];
      page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text().slice(0, 200)); });
      page.on('requestfailed', (r) => failedRequests.push(r.url().slice(0, 200)));
      await page.addInitScript(LCP_OBSERVER);
      await page.goto(url, { waitUntil: 'load', timeout: 60000 });
      await page.evaluate(() => document.fonts.ready);
      await page.evaluate(SCROLL_PASS);
      await page.waitForTimeout(300);
      const lcp = await page.evaluate(() => window.__lcp);
      const file = join(work, `${label}.png`);
      await page.screenshot({ path: file, fullPage: true, animations: 'disabled' });
      await page.addScriptTag({ content: pkgs.axe });
      const axeViolations = await page.evaluate(AXE_RUN);
      checks.widths[label] = {
        width,
        consoleErrors,
        failedRequests,
        axeViolations,
        lcpMs: lcp === null ? null : Math.round(lcp),
      };
      shots.push({ label, file, width });
      await ctx.close();
    }
  } finally {
    await browser.close();
  }
  return { shots, checks, work };
}

async function main() {
  const { url, componentDir, widths: widthsArg, chrome, reportDir } = parseArgs(process.argv.slice(2));
  if (!url || !componentDir) {
    console.error('Usage: playwright_check.mjs <url> <componentDir> [--widths 390,768,1440] [--chrome path] [--report-dir dir]');
    return 1;
  }
  if (Number(process.versions.node.split('.')[0]) < 20) {
    console.error(`Playwright checks need Node 20 or newer; this is Node ${process.versions.node}. Set screenshotNode in frontend.config.json.`);
    return 3;
  }
  const pkgs = loadPackages();
  if (!pkgs) {
    console.error('Playwright checks need their packages. Run: npm --prefix .claude/skills/frontend/scripts install');
    return 3;
  }
  const widths = widthsArg.split(',').map(Number).sort((a, b) => a - b);
  const { shots, checks, work } = await capture(pkgs, url, widths, chrome);

  const shotsDir = join(componentDir, 'screenshots');
  mkdirSync(shotsDir, { recursive: true });
  for (const f of readdirSync(shotsDir)) {
    if (f.endsWith('.png')) rmSync(join(shotsDir, f));
  }
  for (const s of shots) {
    copyFileSync(s.file, join(shotsDir, `${s.label}.png`));
    console.log(`${join(shotsDir, `${s.label}.png`)} (${s.width}px)`);
  }
  rmSync(work, { recursive: true, force: true });

  if (reportDir) {
    mkdirSync(reportDir, { recursive: true });
    writeFileSync(join(reportDir, 'checks.json'), JSON.stringify(checks, null, 2) + '\n');
    console.log(`${join(reportDir, 'checks.json')}`);
  }
  return 0;
}

main().then((code) => { process.exitCode = code; }).catch((err) => {
  console.error(err.message);
  process.exitCode = 1;
});
