// Boards of exterior materials (sun + sky; frontal, grazing, sphere, far tiling, close, top).
// usage: node status/pipeline/textures/ext/matview.mjs --mats asphalt,paver_plaza --out /dir [--png] [--dusk] [--nohex] [--views front,far] [--w 1500 --h 900] [--over '{"rough":.3}'] [--tag x] [--ev .75]
// --png shows the uncompressed drafts in $SCRATCH/textures_ext/out/<set>/, otherwise the shipped KTX2 files through the vendored KTX2Loader.
import { launch, args, watch } from '../../../tools/browser.mjs'; import { serve } from '../../../tools/serve.mjs'; import fs from 'node:fs'; import path from 'node:path';
const a = args(), S = process.env.SCRATCH || '/tmp/claude-0/s/725425805060/scratchpad', WORK = S + '/textures_ext/out', out = path.resolve(a.out || S + '/textures_ext/boards'); fs.mkdirSync(out, { recursive: true });
const { server, port } = await serve(0), b = await launch(); let bad = 0;
try {
  const p = await b.newPage({ viewport: { width: +(a.w || 1500), height: +(a.h || 900) } }); watch(p, m => { bad++; console.error(m); });
  await p.route('**/__work/**', r => { const f = WORK + new URL(r.request().url()).pathname.replace('/__work', ''); fs.existsSync(f) ? r.fulfill({ body: fs.readFileSync(f), contentType: f.endsWith('json') ? 'application/json' : 'image/png' }) : r.fulfill({ status: 404 }); });
  const q = ['png', 'dusk', 'nohex'].filter(k => a[k]).concat(a.ev ? ['ev=' + a.ev] : []).join('&'); await p.goto(`http://127.0.0.1:${port}/status/pipeline/textures/ext/matview.html?${q}`); await p.waitForFunction(() => window.__READY, null, { timeout: 120000 });
  for (const id of a.mats.split(',')) { const e = await p.evaluate(([i, o, v]) => window.renderMat(i, o, v), [id, a.over ? JSON.parse(a.over) : {}, a.views ? a.views.split(',') : null]); if (e.length) { bad++; console.error(id, e); } const f = `${out}/${id}${a.tag ? '_' + a.tag : ''}.jpg`; await p.screenshot({ path: f, type: 'jpeg', quality: 88, timeout: 120000 }); console.log(f); }
} catch (e) { console.error(String(e).slice(0, 1500)); bad++; } finally { await b.close(); server.close(); } process.exit(bad ? 1 : 0);
