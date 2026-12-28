// Screenshot of the real app. usage: node status/tools/shot.mjs --shot sw_facade --out /tmp/a.png [--time 19.2] [--q high] [--w 1280 --h 720] [--frames 8] [--params "a=b&c=d"] [--eval "js"] [--timeout 240]      SHOWCASE_ROOT=folder of another building
import { serve } from './serve.mjs'; import { launch, args, watch } from './browser.mjs'; import { PAGE, ROOT } from './root.mjs'; import fs from 'node:fs'; import path from 'node:path';
const a = args(); const { server, port } = await serve(0, { coi: !!a.coi }); const b = await launch(); let code = 0;
try {
  const p = await b.newPage({ viewport: { width: +(a.w || 1280), height: +(a.h || 720) }, deviceScaleFactor: +(a.dpr || 1) }); watch(p);
  const u = new URLSearchParams(a.params || ''); for (const [k, v] of [['shot', a.shot], ['time', a.time], ['q', a.q || 'high'], ['ui', a.ui ?? '0'], ['frames', a.frames || '8'], ['cam', a.cam], ['look', a.look], ['fov', a.fov]]) if (v !== undefined) u.set(k, v);
  const t0 = Date.now(), page = await p.goto(`http://127.0.0.1:${port}${PAGE}?${u}`, { waitUntil: 'load', timeout: 60000 }); if (!page.ok()) throw new Error(`no page in ${ROOT} (${page.status()}): is that the building's folder?`);
  await p.waitForFunction(() => window.__READY === true || window.__FATAL, null, { timeout: 1000 * (a.timeout || 240), polling: 250 });
  const f = await p.evaluate(() => window.__FATAL); if (f) { console.error('FATAL', f); code = 1; }
  if (a.eval) console.log(JSON.stringify(await p.evaluate(a.eval)));
  const out = path.resolve(a.out || 'shot.png'); fs.mkdirSync(path.dirname(out), { recursive: true });
  await p.screenshot({ path: out, timeout: 120000 }); console.log(out, `${((Date.now() - t0) / 1000).toFixed(1)}s`, JSON.stringify(await p.evaluate(() => window.__STATS || null)));
} catch (e) { console.error(String(e).slice(0, 1500)); code = 1; } finally { await b.close(); server.close(); }
process.exit(code);
