// Does anything flicker when the view moves a little? usage: node status/tools/flicker.mjs --shot aerial_day [--root BUILDING] [--time 12] [--cam x,y,z --look x,y,z --fov 52] [--quick .5,quick] [--n 5] [--step .25] [--box x0,y0,x1,y1] [--w 402 --h 520 --dpr 3] [--params "lean=1&wg=0"] [--out PREFIX]
// The view turns by `step` of a pixel at a time. A picture that is right changes evenly while it does: what jumps back and forth is a detail thinner than a pixel that one picture hits and the next one misses (rails, joints, wires, leaves).
// Prints how many of a hundred pixels jump by more than 24 and by more than 48 of 255 levels between three pictures in a row. PREFIX_0.png = the first picture, PREFIX_map.png = where it flickers. --quick: which picture (render/quick.js): `.5,quick` = half the pixels of a phone's moving picture, `1,full` = at rest
import { serve } from './serve.mjs'; import { launch, args, watch } from './browser.mjs'; import { PAGE, ROOT } from './root.mjs'; import fs from 'node:fs'; import path from 'node:path';
const a = args(), { server, port } = await serve(0, {}), b = await launch(), H = +(a.h || 520), D = +(a.dpr || 3), quick = a.quick || '.5,quick'; let code = 0;
try {
  const p = await b.newPage({ viewport: { width: +(a.w || 402), height: H }, deviceScaleFactor: D }); watch(p); const u = new URLSearchParams(a.params || 'lean=1&wg=0');
  for (const [k, v] of Object.entries({ shot: a.cam ? undefined : a.shot || 'aerial_day', time: a.time || '12', q: a.q || 'medium', ui: '0', frames: '8', quick, cam: a.cam, look: a.look, fov: a.fov })) if (v !== undefined) u.set(k, v);
  const page = await p.goto(`http://127.0.0.1:${port}${PAGE}?${u}`, { timeout: 60000 }); if (!page.ok()) throw new Error(`no page in ${ROOT} (${page.status()}): is that the building's folder?`);
  await p.waitForFunction(() => window.__READY === true || window.__FATAL, null, { timeout: 1000 * (a.timeout || 400), polling: 250 }); const f = await p.evaluate(() => window.__FATAL); if (f) throw new Error(f);
  const r = await p.evaluate(({ n, step, scale, H, box }) => {
    const c = window.__STATUS, m = c.camera, dt = 1 / 60; m.updateMatrixWorld(); const e = m.matrixWorld.elements, eye = [e[12], -e[14], e[13]], yaw = Math.atan2(e[10], -e[8]), pitch = Math.asin(-e[9]), fov = m.fov, px = 2 * Math.tan(fov * Math.PI / 360) / (H * scale), v = document.createElement('canvas'), G = [], url = () => v.toDataURL('image/png'); let first = ''; // plan coordinates; px: radians that a pixel of these pictures covers
    v.width = c.canvas.width; v.height = c.canvas.height; const t = v.getContext('2d', { willReadFrequently: true }), W = v.width, [x0, y0, x1, y1] = box || [0, 0, W, v.height];
    for (let i = 0; i < n; i++) {
      const A = yaw + i * step * px, B = pitch + i * step * px * .6, look = [eye[0] + 50 * Math.cos(B) * Math.cos(A), eye[1] + 50 * Math.cos(B) * Math.sin(A), eye[2] + 50 * Math.sin(B)]; c.setCam(eye, look, fov); for (const [k, q] of Object.entries(c.modules)) if (k !== 'pipeline') q.update?.(dt, c); c.setCam(eye, look, fov); m.updateMatrixWorld(); c.G.uCamPos.value.copy(m.position);
      c.pipeline.render(dt, c); t.drawImage(c.canvas, 0, 0); if (!i) first = url(); const d = t.getImageData(0, 0, W, v.height).data, g = new Float32Array(d.length / 4); for (let k = 0; k < g.length; k++) g[k] = (d[k * 4] + d[k * 4 + 1] + d[k * 4 + 2]) / 3; G.push(g);
    }
    const map = t.createImageData(W, v.height), hit = [0, 0]; let all = 0, sum = 0; for (let y = 0; y < v.height; y++) for (let x = 0; x < W; x++) { const k = y * W + x; let j = 0; for (let i = 1; i < n - 1; i++) j = Math.max(j, Math.abs(G[i - 1][k] - 2 * G[i][k] + G[i + 1][k])); map.data.set([j * 2, j * 2, j * 2, 255], k * 4); if (x < x0 || x >= x1 || y < y0 || y >= y1) continue; all++; sum += j; if (j > 24) hit[0]++; if (j > 48) hit[1]++; }
    t.putImageData(map, 0, 0); return { first, map: url(), size: [W, v.height], kind: c.pipeline.pair?.kind || 'full', jump24: +(hit[0] / all * 100).toFixed(2), jump48: +(hit[1] / all * 100).toFixed(2), mean: +(sum / all).toFixed(2) };
  }, { n: +(a.n || 5), step: +(a.step || .25), scale: D * (parseFloat(quick) || 1), H, box: a.box ? a.box.split(',').map(Number) : null });
  if (a.out) { const o = path.resolve(a.out); fs.mkdirSync(path.dirname(o), { recursive: true }); for (const [k, q] of [['0', r.first], ['map', r.map]]) fs.writeFileSync(`${o}_${k}.png`, Buffer.from(q.split(',')[1], 'base64')); } delete r.first; delete r.map;
  console.log(`${r.jump24} % of the pixels jump by more than 24 levels, ${r.jump48} % by more than 48`, JSON.stringify(r));
} catch (e) { console.error(String(e.stack || e).slice(0, 1500)); code = 1; } finally { await b.close(); server.close(); }
process.exit(code);
