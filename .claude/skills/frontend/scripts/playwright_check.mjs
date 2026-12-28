#!/usr/bin/env node
/**
 * Full-page screenshots and runtime checks with Playwright (playwright-core).
 *
 * Usage:
 *   node .claude/skills/frontend/scripts/playwright_check.mjs <url> <componentDir>
 *        [--widths 390,768,1440] [--chrome /path/to/chrome] [--report-dir <dir>]
 *        [--lcp-runs 3] [--scope <css selector>] [--click <selector>] [--hide <selector>]
 *
 * With three widths the screenshots are <componentDir>/screenshots/mobile.png, tablet.png
 * and desktop.png (smallest, middle, largest). Any other PNG in that folder is removed on
 * each run, so the folder keeps only the final captures.
 *
 * With --report-dir, writes <dir>/checks.json: console errors, failed requests,
 * axe violations and LCP per width. LCP is measured on --lcp-runs loads (default 3); the
 * reported lcpMs is their average and lcpSamples keeps each run. The screenshot, console
 * errors and axe run use the first load only.
 *
 * Each axe violation lists the failing elements (targets, up to 25) and the first failure
 * summary. With --scope (the component's root selector, e.g. .common-pledge), each violation
 * also gets scopeNodes: how many failing elements are inside the component, and each width
 * gets scopeFound: whether the page renders the component at all. When it is found, each
 * width also gets componentBox (its position on the page) and, with --report-dir, a
 * screenshot of the component alone, <dir>/component-<width>.png, for visual_diff.py.
 *
 * Before the screenshot and axe run, the page is prepared with page_prep.mjs: the
 * pagePrep.click / pagePrep.hide selectors from .claude/frontend.config.json (plus --click and
 * --hide) and the common cookie-consent buttons. Each width records pagePrep (what was clicked,
 * hidden or not found) and overlays: fixed elements that still cover 40% or more of the screen.
 *
 * Needs Node 20+ and the packages in this folder: npm --prefix .claude/skills/frontend/scripts install
 * Without --chrome, Playwright uses its own browser (npx playwright install chromium).
 */
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';
import { findOverlays, loadPrep, preparePage } from './page_prep.mjs';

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
async function axeRun(scope) {
  const r = await window.axe.run(document, { resultTypes: ['violations'] });
  const inside = (node) => {
    const sel = node.target[node.target.length - 1];
    if (!scope || typeof sel !== 'string') return false;
    try {
      const el = document.querySelector(sel);
      return Boolean(el && el.closest(scope));
    } catch (e) {
      return false;
    }
  };
  const violations = r.violations.map((v) => {
    const out = {
      id: v.id,
      impact: v.impact,
      help: v.help,
      nodes: v.nodes.length,
      targets: v.nodes.slice(0, 25).map((n) => n.target.join(' ')),
      summary: ((v.nodes[0] && v.nodes[0].failureSummary) || '').slice(0, 300),
    };
    if (scope) {
      const within = v.nodes.filter(inside);
      out.scopeNodes = within.length;
      out.scopeTargets = within.slice(0, 25).map((n) => n.target.join(' '));
    }
    return out;
  });
  let scopeFound = null;
  if (scope) {
    try {
      scopeFound = Boolean(document.querySelector(scope));
    } catch (e) {
      scopeFound = false;
    }
  }
  return { violations, scopeFound };
}

function parseArgs(argv) {
  const opts = { click: [], hide: [], widths: '390,768,1440', chrome: null, reportDir: null, lcpRuns: 3, scope: null };
  const positional = [];
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--widths') opts.widths = argv[++i];
    else if (argv[i] === '--scope') opts.scope = argv[++i];
    else if (argv[i] === '--chrome') opts.chrome = argv[++i];
    else if (argv[i] === '--report-dir') opts.reportDir = argv[++i];
    else if (argv[i] === '--click') opts.click.push(argv[++i]);
    else if (argv[i] === '--hide') opts.hide.push(argv[++i]);
    else if (argv[i] === '--lcp-runs') opts.lcpRuns = Math.max(1, Number(argv[++i]) || 3);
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

function average(values) {
  const nums = values.filter((v) => typeof v === 'number');
  if (!nums.length) return null;
  return Math.round(nums.reduce((a, b) => a + b, 0) / nums.length);
}

async function measureLoad(browser, url, width, ignoreHTTPSErrors, first) {
  const ctx = await browser.newContext({ viewport: { width, height: 900 }, deviceScaleFactor: 1, ignoreHTTPSErrors });
  const page = await ctx.newPage();
  const consoleErrors = [];
  const failedRequests = [];
  const httpErrors = [];
  if (first) {
    page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text().slice(0, 200)); });
    page.on('requestfailed', (r) => failedRequests.push(r.url().slice(0, 200)));
    page.on('response', (r) => { if (r.status() >= 400) httpErrors.push(`${r.status()} ${r.url().slice(0, 200)}`); });
  }
  await page.addInitScript(LCP_OBSERVER);
  await page.goto(url, { waitUntil: 'load', timeout: 60000 });
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(SCROLL_PASS);
  await page.waitForTimeout(300);
  const lcp = await page.evaluate(() => window.__lcp);
  return { ctx, page, lcp, consoleErrors, failedRequests, httpErrors };
}

async function capture(pkgs, url, widths, chrome, lcpRuns, scope, prep) {
  const browser = await pkgs.chromium.launch({ headless: true, ...(chrome ? { executablePath: chrome } : {}) });
  const ignoreHTTPSErrors = /\.ddev\.site$|^localhost$|^127\.0\.0\.1$/.test(new URL(url).hostname);
  const work = mkdtempSync(join(tmpdir(), 'pwcheck-'));
  const shots = [];
  const checks = { url, date: new Date().toISOString().slice(0, 10), lcpRuns, scope, widths: {} };
  try {
    for (const width of widths) {
      const label = widths.length === 3 ? LABELS[widths.indexOf(width)] : `w${width}`;
      const samples = [];
      let first = null;
      for (let run = 0; run < lcpRuns; run++) {
        const load = await measureLoad(browser, url, width, ignoreHTTPSErrors, run === 0);
        samples.push(load.lcp === null ? null : Math.round(load.lcp));
        if (run === 0) {
          first = load;
          first.pagePrep = await preparePage(load.page, prep);
          first.overlays = await findOverlays(load.page);
          const file = join(work, `${label}.png`);
          await load.page.screenshot({ path: file, fullPage: true, animations: 'disabled' });
          await load.page.addScriptTag({ content: pkgs.axe });
          const axe = await load.page.evaluate(axeRun, scope);
          first.axeViolations = axe.violations;
          first.scopeFound = axe.scopeFound;
          first.file = file;
          if (scope && axe.scopeFound) {
            first.componentBox = await load.page.evaluate((sel) => {
              const r = document.querySelector(sel).getBoundingClientRect();
              return { x: Math.round(r.left + window.scrollX), y: Math.round(r.top + window.scrollY),
                width: Math.round(r.width), height: Math.round(r.height) };
            }, scope);
            first.componentFile = join(work, `component-${width}.png`);
            await load.page.locator(scope).first().screenshot({ path: first.componentFile, animations: 'disabled' });
          }
          await load.ctx.close();
        } else {
          await load.ctx.close();
        }
      }
      checks.widths[label] = {
        width,
        consoleErrors: first.consoleErrors,
        failedRequests: first.failedRequests,
        httpErrors: first.httpErrors,
        axeViolations: first.axeViolations,
        pagePrep: first.pagePrep,
        overlays: first.overlays,
        ...(scope ? { scopeFound: first.scopeFound } : {}),
        ...(first.componentBox ? { componentBox: first.componentBox } : {}),
        lcpMs: average(samples),
        lcpSamples: samples,
      };
      shots.push({ label, file: first.file, width, componentFile: first.componentFile });
    }
  } finally {
    await browser.close();
  }
  return { shots, checks, work };
}

async function main() {
  const { url, componentDir, widths: widthsArg, chrome, reportDir, lcpRuns, scope, click, hide } = parseArgs(process.argv.slice(2));
  if (!url || !componentDir) {
    console.error('Usage: playwright_check.mjs <url> <componentDir> [--widths 390,768,1440] [--chrome path] [--report-dir dir] [--lcp-runs 3] [--scope selector] [--click selector] [--hide selector]');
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
  const prep = loadPrep(process.cwd(), { click, hide });
  const { shots, checks, work } = await capture(pkgs, url, widths, chrome, lcpRuns, scope, prep);
  for (const w of Object.values(checks.widths)) {
    for (const o of w.overlays || []) {
      console.error(`${w.width}px: ${o.selector} still covers ${o.coversPercent}% of the screen. Add its accept/close button to pagePrep.click (or the element to pagePrep.hide) in .claude/frontend.config.json.`);
    }
    for (const sel of (w.pagePrep && w.pagePrep.missing) || []) {
      console.error(`${w.width}px: pagePrep.click selector ${sel} did not appear on the page.`);
    }
  }

  const shotsDir = join(componentDir, 'screenshots');
  mkdirSync(shotsDir, { recursive: true });
  for (const f of readdirSync(shotsDir)) {
    if (f.endsWith('.png')) rmSync(join(shotsDir, f));
  }
  for (const s of shots) {
    copyFileSync(s.file, join(shotsDir, `${s.label}.png`));
    console.log(`${join(shotsDir, `${s.label}.png`)} (${s.width}px)`);
  }
  if (reportDir) {
    mkdirSync(reportDir, { recursive: true });
    for (const s of shots.filter((x) => x.componentFile)) {
      copyFileSync(s.componentFile, join(reportDir, `component-${s.width}.png`));
      console.log(`${join(reportDir, `component-${s.width}.png`)} (component only)`);
    }
    writeFileSync(join(reportDir, 'checks.json'), JSON.stringify(checks, null, 2) + '\n');
    console.log(`${join(reportDir, 'checks.json')}`);
  }
  rmSync(work, { recursive: true, force: true });
  return 0;
}

function explain(err, url) {
  const first = String(err.message || err).split('\n')[0];
  if (/net::ERR_|Timeout|page\.goto/.test(first)) {
    return `Could not load ${url}: ${first}\n  Check that the page is running (ddev start), that the URL is right, and that it is not a blocked port.`;
  }
  return first;
}

main().then((code) => { process.exitCode = code; }).catch((err) => {
  console.error(explain(err, process.argv[2] || ''));
  process.exitCode = 1;
});
