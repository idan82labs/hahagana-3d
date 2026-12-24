// Opens the test bench (harness.html) in Chromium. import { bench } … ; const b = await bench({params, w, h, touch}); b.page, b.ev(fn, arg), b.shot(path), b.close()
import fs from 'node:fs'; import path from 'node:path';
import { serve } from '../../../tools/serve.mjs'; import { launch } from '../../../tools/browser.mjs';
export const TMP = process.env.NAV_TMP || '/tmp/claude-0/s/725425805060/scratchpad/nav'; fs.mkdirSync(TMP, { recursive: true });
export async function bench({ params = '', w = 1280, h = 720, touch = false, reduced = false, url = null } = {}) {
  const { server, port } = await serve(0), browser = await launch(), cx = await browser.newContext({ viewport: { width: w, height: h }, hasTouch: touch, isMobile: touch, reducedMotion: reduced ? 'reduce' : 'no-preference' }), errors = [];
  const open = async (q = params, size = null) => { const page = await cx.newPage(); if (size) await page.setViewportSize(size); page.on('pageerror', e => errors.push('pageerror ' + (e.stack || e.message).slice(0, 900))); page.on('console', m => { if (m.type() === 'error' && !/404|favicon/.test(m.text())) errors.push('console ' + m.text().slice(0, 600)); }); await page.goto(`http://127.0.0.1:${port}/status/${url ?? 'src/nav/test/harness.html'}?${q}`, { waitUntil: 'load', timeout: 60000 }); await page.waitForFunction(() => window.__READY === true || window.__FATAL, null, { timeout: 120000, polling: 60 }); return page; };
  const page = await open(); return { page, open, cx, errors, port, ev: (f, a) => page.evaluate(f, a), async shot(name, p = page) { const f = path.isAbsolute(name) ? name : path.join(TMP, name); await p.evaluate(() => window.T?.draw()); await p.screenshot({ path: f }); return f; }, async close() { await browser.close(); server.close(); } };
}
