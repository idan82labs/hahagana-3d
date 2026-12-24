// Material boards. usage: node status/pipeline/textures/int/matview.mjs --mats concrete_polished,travertine --out /dir [--png] [--views persp,graze] [--w 1500 --h 860] [--set x --over '{"rough":.3}'] [--palettes 1 | oak,sand: the palettes side by side]
// --png shows the uncompressed work images (drafts), otherwise the shipped KTX2 files go through the vendored KTX2Loader.
import { launch, args, watch } from '../../../tools/browser.mjs'; import { serve } from '../../../tools/serve.mjs'; import fs from 'node:fs'; import path from 'node:path';
const a = args(), S = process.env.SCRATCH || '/tmp/claude-0/s/725425805060/scratchpad', WORK = S + '/textures_int/work', out = path.resolve(a.out || S + '/textures_int/boards'); fs.mkdirSync(out, { recursive: true });
const { server, port } = await serve(0), b = await launch(); let bad = 0;
try {
  const p = await b.newPage({ viewport: { width: +(a.w || 1500), height: +(a.h || 860) } }); watch(p, m => { bad++; console.error(m); });
  await p.route('**/__work/*', r => { const f = `${WORK}/${path.basename(new URL(r.request().url()).pathname)}`; fs.existsSync(f) ? r.fulfill({ body: fs.readFileSync(f), contentType: 'image/png' }) : r.fulfill({ status: 404 }); });
  await p.goto(`http://127.0.0.1:${port}/status/pipeline/textures/int/matview.html?${a.png ? 'png' : ''}${a.ev ? '&ev=' + a.ev : ''}`); await p.waitForFunction(() => window.__READY, null, { timeout: 120000 });
  if (a.palettes) { const e = await p.evaluate(n => window.renderPalettes(n), a.palettes === true || a.palettes === '1' ? ['oak', 'graphite', 'sand', 'olive'] : a.palettes.split(',')); if (e.length) { bad++; console.error(e); } await p.screenshot({ path: `${out}/palettes.png`, timeout: 120000 }); console.log(`${out}/palettes.png`); }
  for (const id of (a.mats || '').split(',').filter(Boolean)) { const e = await p.evaluate(([i, o, v]) => window.renderMat(i, o, v), [id, a.over ? JSON.parse(a.over) : {}, a.views ? a.views.split(',') : null]); if (e.length) { bad++; console.error(id, e); } const f = `${out}/${id}${a.tag ? '_' + a.tag : ''}.png`; await p.screenshot({ path: f, timeout: 120000 }); console.log(f); }
} catch (e) { console.error(String(e).slice(0, 1500)); bad++; } finally { await b.close(); server.close(); } process.exit(bad ? 1 : 0);
