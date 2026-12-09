#!/usr/bin/env node
/**
 * Full-page screenshots of a URL at given widths, using the host's Chrome over
 * the DevTools protocol (Node 22 built-in WebSocket; no npm packages).
 *
 * Usage:
 *   node .claude/scripts/capture.mjs <url> <out-prefix> <width>[,<width>...] [--dpr 2] [--chrome /usr/bin/google-chrome]
 * Writes <out-prefix>-<width>.png for each width.
 */
import { spawn } from 'node:child_process';
import { writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [url, prefix, widthsArg, ...rest] = process.argv.slice(2);
if (!url || !prefix || !widthsArg) {
  console.error('Usage: capture.mjs <url> <out-prefix> <w1,w2,...> [--dpr 2] [--chrome path]');
  process.exit(1);
}
const opt = (name, dflt) => { const i = rest.indexOf(name); return i >= 0 ? rest[i + 1] : dflt; };
const dpr = Number(opt('--dpr', 2));
const chrome = opt('--chrome', '/usr/bin/google-chrome');
const widths = widthsArg.split(',').map(Number);
const SCROLL_PASS = `(async () => {
  for (let y = 0; y < document.documentElement.scrollHeight; y += 300) {
    window.scrollTo(0, y);
    await new Promise((r) => setTimeout(r, 80));
  }
  window.scrollTo(0, 0);
  await new Promise((r) => setTimeout(r, 700));
  return true;
})()`;
const port = 9300 + Math.floor(Math.random() * 500);
const profile = mkdtempSync(join(tmpdir(), 'capture-'));

const proc = spawn(chrome, [
  '--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  '--ignore-certificate-errors', '--hide-scrollbars', '--no-first-run', '--no-default-browser-check', 'about:blank',
], { stdio: 'ignore' });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function target() {
  for (let i = 0; i < 50; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      const page = list.find((t) => t.type === 'page');
      if (page) return page.webSocketDebuggerUrl;
    } catch { /* not up yet */ }
    await sleep(200);
  }
  throw new Error('Chrome did not start');
}

let id = 0;
const pending = new Map();
const waiters = [];
function send(ws, method, params = {}) {
  return new Promise((resolve, reject) => {
    const msgId = ++id;
    pending.set(msgId, { resolve, reject });
    ws.send(JSON.stringify({ id: msgId, method, params }));
  });
}
function once(event) { return new Promise((resolve) => waiters.push({ event, resolve })); }

try {
  const ws = new WebSocket(await target());
  await new Promise((r) => ws.addEventListener('open', r, { once: true }));
  ws.addEventListener('message', (e) => {
    const msg = JSON.parse(e.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
    } else if (msg.method) {
      for (let i = waiters.length - 1; i >= 0; i--) {
        if (waiters[i].event === msg.method) { waiters[i].resolve(msg.params); waiters.splice(i, 1); }
      }
    }
  });
  await send(ws, 'Page.enable');
  await send(ws, 'Security.setIgnoreCertificateErrors', { ignore: true });
  for (const width of widths) {
    await send(ws, 'Emulation.setDeviceMetricsOverride', { width, height: 100, deviceScaleFactor: dpr, mobile: width < 768 });
    const loaded = once('Page.loadEventFired');
    await send(ws, 'Page.navigate', { url });
    await loaded;
    await send(ws, 'Runtime.evaluate', { expression: 'document.fonts.ready.then(() => true)', awaitPromise: true });
    await send(ws, 'Runtime.evaluate', { expression: SCROLL_PASS, awaitPromise: true });
    await sleep(300);
    const { cssContentSize } = await send(ws, 'Page.getLayoutMetrics');
    const height = Math.ceil(cssContentSize.height);
    const shot = await send(ws, 'Page.captureScreenshot', {
      format: 'png', captureBeyondViewport: true,
      clip: { x: 0, y: 0, width, height, scale: 1 },
    });
    const file = `${prefix}-${width}.png`;
    writeFileSync(file, Buffer.from(shot.data, 'base64'));
    console.log(`${file} (${width}x${height} css px @${dpr}x)`);
  }
  ws.close();
} catch (err) {
  console.error(err.message);
  process.exitCode = 1;
} finally {
  proc.kill();
  await sleep(200);
  rmSync(profile, { recursive: true, force: true });
}
