/**
 * Page preparation shared by playwright_check.mjs and interactions.mjs.
 *
 * Many sites open something over the page on first visit: an age gate, a cookie banner,
 * a newsletter popup, a chat widget. Screenshots and axe results then show that overlay
 * instead of the component. Configure it once in .claude/frontend.config.json:
 *
 *   "pagePrep": {
 *     "click": ["#av-btn-confirm"],      buttons to click when they appear (accept, confirm, close)
 *     "hide":  ["elevenlabs-convai"]     elements to hide with display: none (chat widgets, badges)
 *   }
 *
 * Well-known cookie-consent accept buttons (OneTrust, Cookiebot, EU Cookie Compliance,
 * CookieYes, TrustArc) are clicked automatically when visible. Any fixed element that still
 * covers a large part of the screen afterwards is reported by findOverlays(), so the run
 * says what to add instead of silently capturing the overlay.
 */
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

export const COMMON_CONSENT = [
  '#onetrust-accept-btn-handler',
  '#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll',
  '.eu-cookie-compliance-banner .agree-button',
  '.cky-btn-accept',
  '#truste-consent-button',
];

const CLICK_WAIT = 4000;

function list(value) {
  if (!value) return [];
  return (Array.isArray(value) ? value : [value]).map(String).filter(Boolean);
}

export function loadPrep(cwd = process.cwd(), extra = {}) {
  let cfg = {};
  try {
    cfg = JSON.parse(readFileSync(join(cwd, '.claude', 'frontend.config.json'), 'utf8')).pagePrep || {};
  } catch {
    cfg = {};
  }
  return {
    click: [...list(cfg.click), ...list(extra.click)],
    hide: [...list(cfg.hide), ...list(extra.hide)],
  };
}

export async function preparePage(page, prep) {
  const result = { clicked: [], hidden: [...prep.hide], missing: [] };
  for (const sel of prep.click) {
    const el = page.locator(sel).first();
    try {
      await el.waitFor({ state: 'visible', timeout: CLICK_WAIT });
      await el.click({ timeout: CLICK_WAIT });
      result.clicked.push(sel);
    } catch {
      result.missing.push(sel);
    }
  }
  for (const sel of COMMON_CONSENT) {
    const el = page.locator(sel).first();
    if (await el.isVisible().catch(() => false)) {
      await el.click({ timeout: CLICK_WAIT }).then(() => result.clicked.push(sel), () => {});
    }
  }
  if (prep.hide.length) {
    await page.addStyleTag({ content: `${prep.hide.join(', ')} { display: none !important; }` });
  }
  if (result.clicked.length) {
    await page.waitForTimeout(500);
  }
  return result;
}

export async function findOverlays(page, minShare = 0.4) {
  return page.evaluate((share) => {
    const area = window.innerWidth * window.innerHeight;
    const name = (el) => el.tagName.toLowerCase()
      + (el.id ? `#${el.id}` : '')
      + (typeof el.className === 'string' && el.className.trim()
        ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
    const found = [];
    for (const el of document.querySelectorAll('body *')) {
      const style = window.getComputedStyle(el);
      if (style.position !== 'fixed' || style.display === 'none' || style.visibility === 'hidden'
        || Number(style.opacity) === 0) continue;
      if (found.some((f) => f.el.contains(el))) continue;
      const r = el.getBoundingClientRect();
      const w = Math.max(0, Math.min(r.right, window.innerWidth) - Math.max(r.left, 0));
      const h = Math.max(0, Math.min(r.bottom, window.innerHeight) - Math.max(r.top, 0));
      if (area && (w * h) / area >= share) found.push({ el, selector: name(el), share: Math.round((w * h * 100) / area) });
    }
    return found.map(({ selector, share: s }) => ({ selector, coversPercent: s }));
  }, minShare);
}
