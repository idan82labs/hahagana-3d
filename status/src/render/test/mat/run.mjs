// Screenshot of the material lab. usage: node run.mjs --out a.png [--w 960 --h 540] [--p "scene=office&time=10"] [--eval js] [--timeout 200]
import { serve } from '../../../../tools/serve.mjs'; import { launch, args, watch } from '../../../../tools/browser.mjs'; import fs from 'node:fs'; import path from 'node:path';
const a = args(), { server, port } = await serve(0), b = await launch(); let code = 0;
try {
  const shots = String(a.p || '').split(' ').filter(Boolean), outs = String(a.out).split(',');
  for (let i = 0; i < Math.max(1, shots.length); i++) {
    const p = await b.newPage({ viewport: { width: +(a.w || 960), height: +(a.h || 540) } }); watch(p, s => console.error(s.slice(0, 1500))); const t0 = Date.now();
    await p.goto(`http://127.0.0.1:${port}/status/src/render/test/mat/${a.page || 'index.html'}?${shots[i] || ''}`, { waitUntil: 'load', timeout: 60000 }); await p.waitForFunction(() => window.__READY === true || window.__FATAL, null, { timeout: 1000 * (a.timeout || 200), polling: 200 });
    const f = await p.evaluate(() => window.__FATAL); if (f) { console.error('FATAL', f); code = 1; } if (a.eval) console.log(JSON.stringify(await p.evaluate(a.eval)));
    const out = path.resolve(outs[i] || outs[0].replace(/\.png$/, `_${i}.png`)); fs.mkdirSync(path.dirname(out), { recursive: true }); await p.screenshot({ path: out, timeout: 120000 }); console.log(out, `${((Date.now() - t0) / 1000).toFixed(1)}s`, JSON.stringify(await p.evaluate(() => window.__STATS || null))); await p.close();
  }
} catch (e) { console.error(String(e).slice(0, 1500)); code = 1; } finally { await b.close(); server.close(); }
process.exit(code);
