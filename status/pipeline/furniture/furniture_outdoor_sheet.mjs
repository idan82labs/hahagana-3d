// Contact sheets of the outdoor and clinic pieces: many views in one Chromium session (dev tool, not part of the product).
// usage: node status/pipeline/furniture/furniture_outdoor_sheet.mjs --ids a,b [--views f,b,s,t] [--lod 0] [--mode pbr|clay|wire|back|uv|ao] [--light sun|studio|dusk] [--tile 640x480] [--ss 2] [--cols 4] --out x.png
//        … --shots shots.json   ([{ "items":[{"id":"cafe_chair","p":[x,y,z],"rot":0}], "cam":[x,y,z], "look":[x,y,z], "fov":30, "dir":[…], "light":"dusk", "mode":"pbr", "label":"…" }])
// views: f front three-quarter (+y), b back three-quarter, F B L R straight, t top, u from below, c close front
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url'; import { launch, args, watch } from '../../tools/browser.mjs'; import { serve } from '../../tools/serve.mjs';
const HERE = path.dirname(fileURLToPath(import.meta.url)), a = args(), V = { f: [.68, .8, .42], b: [-.7, -.8, .38], F: [0, 1, .12], B: [0, -1, .12], L: [-1, 0, .1], R: [1, 0, .1], t: [0, .001, 1], u: [.6, .8, -.45], g: [-.75, .7, .3] };
const glb = i => i.includes('/') ? '/__ext' + path.resolve(i) : `/status/assets/furniture/${i}.glb`, [w, h] = (a.tile || '640x480').split('x').map(Number);
const shots = a.shots ? JSON.parse(fs.readFileSync(a.shots)) : a.ids.split(',').flatMap(i => (a.views || 'f,b').split(',').map(v => ({ items: [{ id: i }], dir: V[v], label: `${i} [${v}]` })));
for (const s of shots) { for (const i of s.items) { i.glb = glb(i.id); } s.lod ??= +(a.lod || 0); s.mode ??= a.mode || 'pbr'; s.light ??= a.light || 'sun'; if (a.nofloor) s.floor = false; if (a.sun) s.sun = a.sun.split(',').map(Number); if (a.fit) s.fit = +a.fit; }
const J = { shots, tile: [w, h], ss: +(a.ss || 2), cols: +(a.cols || Math.min(4, shots.length)), ev: a.ev ? +a.ev : undefined, palette: a.palette ? JSON.parse(a.palette) : {}, notex: !!a.notex };
const { server, port } = await serve(0), b = await launch(); let code = 0;
try {
  const p = await b.newPage({ viewport: { width: 640, height: 480 } }); watch(p); await p.route('**/__sheet.json', r => r.fulfill({ json: J }));
  await p.route('**/__ext/**', r => r.fulfill({ body: fs.readFileSync(decodeURIComponent(new URL(r.request().url()).pathname.slice(6))), contentType: 'model/gltf-binary' }));
  await p.goto(`http://127.0.0.1:${port}/status/pipeline/furniture/furniture_outdoor_sheet.html`); await p.waitForFunction(() => window.__READY, null, { timeout: 400000, polling: 200 });
  const o = path.resolve(a.out || 'sheet.png'), d = await p.evaluate(() => window.__OUT); fs.mkdirSync(path.dirname(o), { recursive: true }); fs.writeFileSync(o, Buffer.from(d.split(',')[1], 'base64')); const s = await p.evaluate(() => window.__STATS); console.log(o, s.missing.length ? 'MISSING ' + s.missing : '');
} catch (e) { console.error(String(e).slice(0, 1500)); code = 1; } finally { await b.close(); server.close(); }
process.exit(code);
