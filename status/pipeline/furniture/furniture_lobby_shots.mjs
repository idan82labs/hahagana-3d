// Many preview renders in one browser session (same page as tools/preview.mjs). usage: node furniture_lobby_shots.mjs jobs.json
// jobs.json = [{ out, w, h, glb: 'a.glb,b.glb', dir|cam+look, fov, time, floor, clay, wire, lod, off, bg, ev, sun, only, hide }…]; GLB paths absolute or relative to the repo root
import { launch, watch } from '../../tools/browser.mjs'; import { serve } from '../../tools/serve.mjs'; import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..'), jobs = JSON.parse(fs.readFileSync(process.argv[2])), page = process.argv[3] || '/status/tools/preview.html', { server, port } = await serve(0), b = await launch(); let code = 0;
try {
  const p = await b.newPage(); watch(p); const ext = {}; let n = 0;
  await p.route('**/__ext/*', r => r.fulfill({ body: fs.readFileSync(ext[new URL(r.request().url()).pathname]), contentType: 'model/gltf-binary' }));
  for (const j of jobs) {
    await p.setViewportSize({ width: j.w || 640, height: j.h || 480 }); const q = new URLSearchParams();
    q.set('glb', j.glb.split(',').map(g => { const f = path.resolve(ROOT, g); if (f.startsWith(ROOT + '/')) return '/' + path.relative(ROOT, f); const k = `/__ext/${n++}.glb`; ext[k] = f; return k; }).join(','));
    for (const k of ['off', 'cam', 'look', 'dir', 'fov', 'ortho', 'time', 'lod', 'only', 'hide', 'bg', 'ev', 'sun', 'rot', 'env', 'n', 'soft']) if (j[k] !== undefined) q.set(k, j[k]); for (const k of ['clay', 'wire', 'floor', 'ao', 'room', 'backs']) if (j[k]) q.set(k, 1);
    try {
      await p.goto(`http://127.0.0.1:${port}${page}?${q}`); await p.waitForFunction(() => window.__READY, null, { timeout: 120000, polling: 100 }); fs.mkdirSync(path.dirname(j.out), { recursive: true }); await p.screenshot({ path: j.out, timeout: 120000 });
      const s = await p.evaluate(() => window.__STATS); console.log(path.basename(j.out), JSON.stringify(s));
    } catch (e) { console.error('FAILED', j.out, String(e).slice(0, 300)); code = 1; }
  }
} finally { await b.close(); server.close(); }
process.exit(code);
