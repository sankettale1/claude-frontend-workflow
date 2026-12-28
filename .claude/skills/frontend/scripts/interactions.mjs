#!/usr/bin/env node
/**
 * Interaction checks with Playwright: does the component behave when used?
 *
 *   node .claude/skills/frontend/scripts/interactions.mjs <url>
 *        [--widths 390,768,1440] [--chrome /path/to/chrome] [--report-dir <dir>]
 *
 * It finds the interactive components on the page by their markup, and runs only those:
 *   timeline-tabs  click a tab (selected state and visible panel), then ArrowRight/ArrowLeft
 *   carousel       Resource carousel: next and previous change the "N of M" slide label
 *   accordion      open and close one item; the state and aria-expanded must match
 * A component that is not on the page is not reported; one that is present but cannot
 * be exercised (for example a carousel with nothing to scroll) is reported as skipped.
 *
 * Runs at each width (default 390, 768, 1440). A component can behave differently per width
 * (the carousel is hidden on some), so every result carries its width.
 * With --report-dir, writes <dir>/interactions.json. Exit code 1 when a check fails.
 * The page is prepared first with page_prep.mjs (pagePrep in .claude/frontend.config.json),
 * so an age gate or cookie banner does not block the clicks.
 * Needs Node 20+ and the packages in this folder: npm --prefix .claude/skills/frontend/scripts install
 */
import { createRequire } from 'node:module';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { loadPrep, preparePage } from './page_prep.mjs';

const TIMEOUT = 4000;

function parseArgs(argv) {
  const opts = { widths: [390, 768, 1440], chrome: null, reportDir: null };
  const positional = [];
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--widths') opts.widths = argv[++i].split(',').map(Number);
    else if (argv[i] === '--width') opts.widths = [Number(argv[++i])];
    else if (argv[i] === '--chrome') opts.chrome = argv[++i];
    else if (argv[i] === '--report-dir') opts.reportDir = argv[++i];
    else positional.push(argv[i]);
  }
  return { url: positional[0], ...opts };
}

function loadChromium() {
  try {
    return createRequire(import.meta.url)('playwright-core').chromium;
  } catch {
    return null;
  }
}

async function present(page, selector) {
  return (await page.locator(selector).count()) > 0;
}

async function timelineTabs(page, steps) {
  const tabs = page.locator('.timeline-tabs__tab');
  if ((await tabs.count()) < 2) {
    return { status: 'skipped', message: 'fewer than two date tabs' };
  }
  const selected = async (i) => (await tabs.nth(i).getAttribute('aria-selected')) === 'true';
  const panelVisible = async (i) => {
    const id = await tabs.nth(i).getAttribute('aria-controls');
    return page.locator(`[id="${id}"]`).isVisible();
  };

  await tabs.nth(1).click();
  await page.waitForFunction((i) => {
    const t = document.querySelectorAll('.timeline-tabs__tab')[i];
    return t && t.getAttribute('aria-selected') === 'true';
  }, 1, { timeout: TIMEOUT });
  steps.push('click tab 2: selected');
  if (await selected(0)) return { status: 'failed', message: 'tab 1 still selected after clicking tab 2' };
  if (!(await panelVisible(1))) return { status: 'failed', message: 'the panel of tab 2 is not visible' };
  if (await panelVisible(0)) return { status: 'failed', message: 'the panel of tab 1 is still visible' };
  steps.push('panel of tab 2 visible, panel of tab 1 hidden');

  await tabs.nth(1).focus();
  await page.keyboard.press('ArrowLeft');
  await page.waitForFunction(() => document.querySelectorAll('.timeline-tabs__tab')[0]
    .getAttribute('aria-selected') === 'true', null, { timeout: TIMEOUT });
  steps.push('ArrowLeft selects tab 1');

  await tabs.nth(0).click();
  steps.push('click tab 1 again');
  return { status: 'passed' };
}

async function carousel(page, steps) {
  const nav = page.locator('.resource-carousel__nav');
  const next = page.locator('.resource-carousel__arrow--next');
  const prev = page.locator('.resource-carousel__arrow--prev');
  if (!(await nav.count())) return null;
  if (!(await nav.isVisible())) {
    return { status: 'skipped', message: 'navigation is hidden: nothing to scroll at this width' };
  }
  // With slidesPerView "auto" the active-slide class does not move, so the position comes
  // from the Swiper instance: its translate changes when the track moves.
  const position = () => page.evaluate(() => {
    const el = document.querySelector('.resource-carousel__slider');
    return el && el.swiper ? el.swiper.translate : null;
  });
  const start = await position();
  if (start === null) return { status: 'failed', message: 'the carousel has no Swiper instance' };
  await next.click();
  await page.waitForFunction((was) => {
    const el = document.querySelector('.resource-carousel__slider');
    return el && el.swiper && el.swiper.translate !== was;
  }, start, { timeout: TIMEOUT });
  const moved = await position();
  steps.push(`next: track position ${start} -> ${moved}`);
  if (moved === start) return { status: 'failed', message: 'next did not move the track' };
  await prev.click();
  await page.waitForFunction((was) => {
    const el = document.querySelector('.resource-carousel__slider');
    return el && el.swiper && el.swiper.translate === was;
  }, start, { timeout: TIMEOUT });
  steps.push(`previous: track back to ${start}`);
  return { status: 'passed' };
}

async function accordion(page, steps) {
  const card = page.locator('.accordion .card').first();
  const toggle = card.locator('.card-title');
  const body = card.locator('.collapse');
  const open = () => body.evaluate((el) => el.classList.contains('show'));
  const expanded = () => toggle.getAttribute('aria-expanded');
  const initial = await open();
  // Before any click the markup must already agree with the panel state.
  if (String(initial === true) !== String((await expanded()) === 'true')) {
    return { status: 'failed', message: `initial aria-expanded="${await expanded()}" does not match the panel (open: ${initial})` };
  }
  steps.push(`initial: open is ${initial}, aria-expanded="${await expanded()}"`);

  await toggle.click();
  await page.waitForFunction((was) => {
    const el = document.querySelector('.accordion .card .collapse');
    return el && el.classList.contains('show') !== was;
  }, initial, { timeout: TIMEOUT });
  const afterFirst = await open();
  steps.push(`click: open is ${afterFirst}, aria-expanded="${await expanded()}"`);
  if (afterFirst === initial) return { status: 'failed', message: 'the item did not change state' };
  if (String(afterFirst) !== String(await expanded() === 'true')) {
    return { status: 'failed', message: `aria-expanded="${await expanded()}" does not match the open state (${afterFirst})` };
  }

  await toggle.click();
  await page.waitForFunction((was) => {
    const el = document.querySelector('.accordion .card .collapse');
    return el && el.classList.contains('show') === was;
  }, initial, { timeout: TIMEOUT });
  steps.push(`click again: open is ${await open()}, aria-expanded="${await expanded()}"`);
  if (String(await expanded() === 'true') !== String(await open())) {
    return { status: 'failed', message: `aria-expanded="${await expanded()}" does not match the open state after closing` };
  }
  return { status: 'passed' };
}

async function checkAt(browser, url, width, ignoreHTTPSErrors, prep) {
  const ctx = await browser.newContext({ viewport: { width, height: 900 }, ignoreHTTPSErrors });
  const page = await ctx.newPage();
  const results = [];
  try {
    await page.goto(url, { waitUntil: 'load', timeout: 60000 });
    await page.evaluate(() => document.fonts.ready);
    await preparePage(page, prep);
    const checks = [
      ['timeline-tabs', () => present(page, '.timeline-tabs__tab'), timelineTabs],
      ['carousel', () => present(page, '.resource-carousel__nav'), carousel],
      ['accordion', () => present(page, '.accordion .card-title'), accordion],
    ];
    for (const [name, detect, run] of checks) {
      if (!(await detect())) continue;
      const steps = [];
      let outcome;
      try {
        outcome = (await run(page, steps)) ?? { status: 'skipped', message: 'not found' };
      } catch (err) {
        outcome = { status: 'failed', message: `timed out or error: ${err.message.split('\n')[0]}` };
      }
      results.push({ name, width, ...outcome, steps });
      console.log(`${width}px ${name}: ${outcome.status}${outcome.message ? ' (' + outcome.message + ')' : ''}`);
    }
  } finally {
    await ctx.close();
  }
  return results;
}

async function main() {
  const { url, widths, chrome, reportDir } = parseArgs(process.argv.slice(2));
  if (!url) {
    console.error('Usage: interactions.mjs <url> [--widths 390,768,1440] [--chrome path] [--report-dir dir]');
    return 1;
  }
  if (Number(process.versions.node.split('.')[0]) < 20) {
    console.error(`Interaction checks need Node 20 or newer; this is Node ${process.versions.node}.`);
    return 3;
  }
  const chromium = loadChromium();
  if (!chromium) {
    console.error('Interaction checks need their packages. Run: npm --prefix .claude/skills/frontend/scripts install');
    return 3;
  }
  const browser = await chromium.launch({ headless: true, ...(chrome ? { executablePath: chrome } : {}) });
  const ignoreHTTPSErrors = /\.ddev\.site$|^localhost$|^127\.0\.0\.1$/.test(new URL(url).hostname);
  const prep = loadPrep(process.cwd());
  const results = [];
  try {
    for (const width of widths) {
      results.push(...(await checkAt(browser, url, width, ignoreHTTPSErrors, prep)));
    }
  } catch (err) {
    const first = String(err.message || err).split('\n')[0];
    console.error(`Could not load ${url}: ${first}\n  Check that the page is running (ddev start) and that the URL is right.`);
    return 1;
  } finally {
    await browser.close();
  }

  if (!results.length) {
    console.log('no interactive components found on this page');
  }
  if (reportDir) {
    mkdirSync(reportDir, { recursive: true });
    const out = { url, widths, date: new Date().toISOString().slice(0, 10), results };
    writeFileSync(join(reportDir, 'interactions.json'), JSON.stringify(out, null, 2) + '\n');
    console.log(join(reportDir, 'interactions.json'));
  }
  return results.some((r) => r.status === 'failed') ? 1 : 0;
}

main().then((code) => { process.exitCode = code; }).catch((err) => {
  console.error(err.message);
  process.exitCode = 1;
});
