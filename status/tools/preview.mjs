// Quick render of GLBs. usage: node status/tools/preview.mjs --glb status/assets/geo/x.glb[,y.glb] [--off "x,y,z;…"] [--cam x,y,z --look x,y,z | --dir x,y,z] [--fov 40] [--ortho heightMetres] [--time day|dusk] [--clay] [--wire] [--floor] [--lod 0] [--only part,part] [--hide part] [--bg #888] [--w 1280 --h 720] --out /tmp/p.png
// GLB paths may be anywhere below the repo or the scratchpad (scratchpad files are copied through a data route).
import { launch, args, watch } from './browser.mjs'; import { serve } from './serve.mjs'; import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..'), a = args(), { server, port } = await serve(0, { root: ROOT }) /* also while SHOWCASE_ROOT names another building */, b = await launch(); let code = 0;
try {
  const p = await b.newPage({ viewport: { width: +(a.w || 1280), height: +(a.h || 720) } }); watch(p); const q = new URLSearchParams(), ext = {};
  q.set('glb', a.glb.split(',').map((g, i) => { const f = path.resolve(g); if (f.startsWith(ROOT + '/')) return '/' + path.relative(ROOT, f); ext[`/__ext/${i}.glb`] = f; return `/__ext/${i}.glb`; }).join(','));
  await p.route('**/__ext/*', r => r.fulfill({ body: fs.readFileSync(ext[new URL(r.request().url()).pathname]), contentType: 'model/gltf-binary' }));
  for (const k of ['off', 'cam', 'look', 'dir', 'fov', 'ortho', 'time', 'lod', 'only', 'hide', 'bg', 'ev', 'sun']) if (a[k] !== undefined) q.set(k, a[k]); for (const k of ['clay', 'wire', 'floor']) if (a[k]) q.set(k, 1);
  await p.goto(`http://127.0.0.1:${port}/status/tools/preview.html?${q}`); await p.waitForFunction(() => window.__READY, null, { timeout: 180000, polling: 200 });
  const out = path.resolve(a.out || 'preview.png'); fs.mkdirSync(path.dirname(out), { recursive: true }); await p.screenshot({ path: out, timeout: 120000 }); console.log(out, JSON.stringify(await p.evaluate(() => window.__STATS)));
} catch (e) { console.error(String(e).slice(0, 1500)); code = 1; } finally { await b.close(); server.close(); }
process.exit(code);
