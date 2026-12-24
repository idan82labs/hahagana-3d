// Renders foliage GLBs with the atlas.  usage: node view.mjs cfg.json     cfg = { w, h, atlas: "png"|"ktx2", ground: materialId|0, items: [{ glb, pos, rot, scale, lod }], shots: [{ cam, look, fov, time: day|dusk|indoor, sun, flip, dbg, out }], sheet: "out.jpg", cols }
// dbg: 1 clay 2 albedo 3 AO 4 normal 5 wind 6 facing.  glb = path below status/ or anywhere in the scratchpad
import { launch, watch } from '../../../tools/browser.mjs'; import { serve } from '../../../tools/serve.mjs'; import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url'; import { execFileSync } from 'node:child_process';
const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.resolve(HERE, '../../../..'), cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')), CACHE = process.env.PLANTS_LOW_CACHE || (process.env.SCRATCH || '/tmp/claude-0/s/725425805060/scratchpad') + '/plants_low/cache', { server, port } = await serve(0), b = await launch(); let code = 0;
try {
  const p = await b.newPage({ viewport: { width: cfg.w || 1280, height: cfg.h || 720 } }); watch(p);
  await p.route('**/__ext/**', r => { const u = decodeURIComponent(new URL(r.request().url()).pathname.slice(7)); if (u === 'mats.json') { const f = path.resolve(HERE, '../../../data/materials.d/plants_low.json'); return fs.existsSync(f) ? r.fulfill({ body: fs.readFileSync(f), contentType: 'application/json' }) : r.fulfill({ status: 404 }); } const f = u.startsWith('atlas/') ? path.join(CACHE, u) : '/' + u.replace(/^abs\//, ''); r.fulfill({ body: fs.readFileSync(f), contentType: f.endsWith('.png') ? 'image/png' : 'model/gltf-binary' }); });
  await p.goto(`http://127.0.0.1:${port}/status/pipeline/site/plants_low/view.html${cfg.sm ? '?sm=' + cfg.sm : ''}`); await p.waitForFunction(() => window.__READY, null, { timeout: 120000, polling: 200 });
  const means = []; const url = g => { const f = path.resolve(g); return f.startsWith(ROOT + '/') ? '/' + path.relative(ROOT, f) : '/__ext/abs' + f; }; const outs = [];
  for (const sc of cfg.scenes || [cfg]) {
    await p.evaluate(c => window.__scene(c), { atlas: cfg.atlas, ground: cfg.ground, groundR: cfg.groundR, ...sc, shots: undefined, items: sc.items.map(i => ({ ...i, glb: url(i.glb) })) });
    for (const s of sc.shots) { const st = await p.evaluate(c => window.__shot(c), s); if (s.mean) { means.push({ id: s.mean, v: st }); continue; } const o = path.resolve(s.out); fs.mkdirSync(path.dirname(o), { recursive: true }); await p.screenshot({ path: o, timeout: 120000 }); outs.push(o); console.log(path.basename(o), JSON.stringify(st)); }
  }
  if (cfg.means) fs.writeFileSync(cfg.means, JSON.stringify(means));
  if (cfg.sheet) execFileSync('python3', ['-c', `import sys\nfrom PIL import Image\nf=sys.argv[3:];c=int(sys.argv[2]);I=[Image.open(x).convert('RGB') for x in f];w,h=I[0].size;S=Image.new('RGB',(w*c,h*((len(I)+c-1)//c)))\nfor k,i in enumerate(I): S.paste(i,(k%c*w,k//c*h))\nS.save(sys.argv[1],quality=92)`, cfg.sheet, String(cfg.cols || 2), ...outs]);
} catch (e) { console.error(String(e).slice(0, 2500)); code = 1; } finally { await b.close(); server.close(); } process.exit(code);
