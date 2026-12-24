// Ray tracing checks in the software browser. usage: node run.mjs --test compile|agree|heat|scene [--q "a=1&b=2"] [--w 480 --h 270] [--out a.png] [--save a.bin] [--file name=/path] [--timeout 200]     (STATUS_GL=llvmpipe: second GLSL compiler)
import { serve } from '../../../tools/serve.mjs'; import { launch, args, watch } from '../../../tools/browser.mjs'; import fs from 'node:fs'; import path from 'node:path';
const a = args(), { server, port } = await serve(0), b = await launch(); let code = 0;
try {
  const p = await b.newPage({ viewport: { width: +(a.w || 480), height: +(a.h || 270) } }), t0 = Date.now(); watch(p, s => console.error(s.slice(0, 3000)));
  if (a.file) for (const [k, f] of a.file.split(',').map(x => x.split('='))) await p.route(`**/__file/${k}`, r => r.fulfill({ body: fs.readFileSync(f), contentType: 'application/octet-stream' })); // --file name=/path: scratch files under /__file/name
  await p.goto(`http://127.0.0.1:${port}/status/src/rt/test/index.html?test=${a.test || 'compile'}&${a.q || ''}`, { waitUntil: 'load', timeout: 60000 }); await p.waitForFunction(() => window.__READY, null, { timeout: 1000 * (a.timeout || 200), polling: 200 });
  const f = await p.evaluate(() => window.__FATAL); if (f) { console.error('FATAL', f); code = 1; }
  const r = await p.evaluate(() => window.__RESULT); console.log(typeof r === 'string' ? r : JSON.stringify(r, null, 1)); if (a.save) { const s = await p.evaluate(async () => { const b = new Uint8Array(window.__BIN.buffer); let t = ''; for (let i = 0; i < b.length; i += 32768) t += String.fromCharCode(...b.subarray(i, i + 32768)); return btoa(t); }); fs.writeFileSync(a.save, Buffer.from(s, 'base64')); console.log(a.save); } if (a.out) { fs.mkdirSync(path.dirname(path.resolve(a.out)), { recursive: true }); await p.screenshot({ path: path.resolve(a.out), timeout: 120000 }); console.log(a.out); } console.log(`${((Date.now() - t0) / 1000).toFixed(1)} s`);
} catch (e) { console.error(String(e).slice(0, 2000)); code = 1; } finally { await b.close(); server.close(); }
process.exit(code);
