// QA renders. usage: node status/pipeline/furniture/furniture_service_view.mjs shots.json out.png [--w 640 --h 480 --cols 3 --title]
// shots.json = [{ glb: "status/assets/furniture/x.glb" | [..], label, dir, look, cam, fov, zoom, R, wall: y, hole: [w,h], ceil: z, floor: z|false, lod, clay, wire, uv, off: [[x,y,z,rot],..] }]
import { launch, args, watch } from '../../tools/browser.mjs'; import { serve } from '../../tools/serve.mjs'; import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..'), av = process.argv.slice(2), a = args(av.slice(2)), shots = JSON.parse(fs.readFileSync(av[0], 'utf8')), W = +(a.w || 640), H = +(a.h || 480), cols = +(a.cols || Math.min(3, shots.length)), { server, port } = await serve(0), b = await launch(); let code = 0;
try {
  const p = await b.newPage({ viewport: { width: W * cols, height: (H + (a.title ? 26 : 0)) * Math.ceil(shots.length / cols) } }); watch(p); const ext = {}; let k = 0;
  const url = g => { const f = path.resolve(g); if (f.startsWith(ROOT + '/')) return '/' + path.relative(ROOT, f); const u = `/__ext/${k++}.glb`; ext[u] = f; return u; };
  for (const s of shots) s.glb = Array.isArray(s.glb) ? s.glb.map(url) : url(s.glb);
  await p.route('**/__ext/*', r => r.fulfill({ body: fs.readFileSync(ext[new URL(r.request().url()).pathname]), contentType: 'model/gltf-binary' }));
  await p.goto(`http://127.0.0.1:${port}/status/pipeline/furniture/furniture_service_view.html`); await p.waitForFunction(() => window.__READY, null, { timeout: 60000 });
  const st = await p.evaluate(([s, w, h, c, t]) => window.RUN(s, w, h, c, t), [shots, W, H, cols, !!a.title]); await p.screenshot({ path: path.resolve(av[1]), timeout: 120000 }); console.log(av[1]); for (const q of st.st) console.log(JSON.stringify(q)); if (st.miss.length) console.log('MISSING MATERIALS', st.miss.join(' '));
} catch (e) { console.error(String(e).slice(0, 1500)); code = 1; } finally { await b.close(); server.close(); }
process.exit(code);
