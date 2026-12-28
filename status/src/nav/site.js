// The ground outside (data/site/walk.json) as a pedestrian sees it: its height, and what is in the way.
import { bbox, lerp, pip, sat, sdPoly } from './math.js';
const arr = v => (Array.isArray(v) ? v : []), polyOK = P => Array.isArray(P) && P.length > 2, mid = (a, b, t = .5) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t)], len = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);

/** heights on a regular grid as one short text: whole numbers, each as the difference to the one before it in its row (the first of a row: to the first of the row above). 91 letters stand for -45 … 45; the two at the ends say that more follows */
const AB = Array.from({ length: 92 }, (_, i) => String.fromCharCode(35 + i)).filter(c => c !== '\\').join('');
export function packGrid(z, nx) { let s = ''; for (let i = 0; i < z.length; i++) { let d = z[i] - (i % nx ? z[i - 1] : i ? z[i - nx] : 0); while (Math.abs(d) >= 45) { s += AB[d > 0 ? 90 : 0]; d -= Math.sign(d) * 45; } s += AB[d + 45]; } return s; }
export function unpackGrid(s, nx, ny) { const z = new Int16Array(nx * ny); for (let i = 0, k = 0; i < z.length && k < s.length; i++) { let v = i % nx ? z[i - 1] : i ? z[i - nx] : 0, d; do { const c = s.charCodeAt(k++); d = c - 80 - (c > 92 ? 1 : 0); v += d; } while (Math.abs(d) === 45); z[i] = v; } return z; }

/** G = walk.json, model = heights of the reference surfaces ({name: (x,y) → z | null}), kerb = height of the pavement → {height, obstacles, plaza, stairs, crossings} or null */
export function survey(G, { kerb, model = {} }) {
  const S = arr(G?.surfaces).filter(s => polyOK(s.poly)).map(s => ({ ...s, box: bbox(s.poly), holes: arr(s.holes) })); if (!S.length) return null;
  const within = (s, x, y) => x >= s.box[0] && y >= s.box[1] && x <= s.box[2] && y <= s.box[3] && pip(s.poly, x, y) && !s.holes.some(h => pip(h, x, y)), look = new Map(), C = 3, R = C * .71;
  /** the surface at a point. The answer is often the same for a whole cell of 3 m: then no polygon has to be tested at all */
  const cell = (i, j) => { const x = (i + .5) * C, y = (j + .5) * C, l = []; for (const s of S) { if (x < s.box[0] - R || y < s.box[1] - R || x > s.box[2] + R || y > s.box[3] + R) continue; const d = sdPoly(s.poly, x, y); if (d > R) continue; let all = d < -R, out = false; for (const h of s.holes) { const e = sdPoly(h, x, y); if (e < -R) out = true; else if (e < R) all = false; } if (out) continue; l.push(s, all); if (all) break; } return l; };
  const find = (x, y) => { const i = Math.floor(x / C), j = Math.floor(y / C), k = (i + 4096) * 8192 + j + 4096; let l = look.get(k); if (!l) look.set(k, l = cell(i, j)); for (let n = 0; n < l.length; n += 2) if (l[n + 1] || within(l[n], x, y)) return l[n]; return null; };
  const plaza = S.filter(s => s.ref === 'plaza' && s.group !== 'building').sort((a, b) => b.poly.length - a.poly.length)[0]?.poly || null, walk = S.filter(s => s.group === 'sidewalk' && s.ref === 'street' && plaza && sdPoly(s.poly, ...plaza[0]) < 30);
  const stairs = arr(G.stairs).filter(s => arr(s.foot).length > 1 && arr(s.top).length > 1).map(s => { const a = mid(...s.foot), b = mid(...s.top); return { id: s.id, foot: a, top: b, line: s.foot, w: len(...s.foot), n: (([x, y], l) => [x / l, y / l])([b[0] - a[0], b[1] - a[1]], len(a, b) || 1), run: len(a, b), z0: s.z_foot ?? kerb, z1: s.z_top ?? 0 }; });
  const flight = (x, y) => { let best = null, bd = 1e9; for (const s of stairs) { const d = Math.abs((x - s.foot[0]) * s.n[1] - (y - s.foot[1]) * s.n[0]) - s.w / 2; if (d < bd) { bd = d; best = s; } } return best; };
  /** between the plaza and the pavement: a slope from one to the other */
  const slope = (x, y) => { const a = Math.max(0, sdPoly(plaza, x, y)), b = Math.min(60, ...walk.map(s => Math.abs(sdPoly(s.poly, x, y)))); return a + b > 1e-6 ? kerb * a / (a + b) : 0; };
  const ref = { plaza: () => 0, stairs: (x, y) => { const s = flight(x, y); return s ? lerp(s.z0, s.z1, sat(((x - s.foot[0]) * s.n[0] + (y - s.foot[1]) * s.n[1]) / s.run)) : null; }, plot: plaza ? slope : () => 0, street: () => kerb - .13 };
  const height = (x, y) => { const s = find(x, y); if (!s) return null; if (s.plane) return s.plane[0] * x + s.plane[1] * y + s.plane[2]; if (Number.isFinite(s.z)) return s.z; const z = model[s.ref]?.(x, y) ?? ref[s.ref]?.(x, y) ?? kerb; return z === null ? null : z + (s.dz || 0); };
  // what stops a pedestrian: walls and balustrades (they stand to the left of their path), planted beds, signs
  const obstacles = []; for (const w of arr(G.walls)) { const t = w.w || .15, top = Math.max(...[w.z_top].flat().filter(Number.isFinite), .5), P = arr(w.path); if (w.closed && polyOK(P)) { obstacles.push({ id: w.id, poly: P, top }); continue; } for (let i = 1; i < P.length; i++) { const l = len(P[i - 1], P[i]); if (l < .02) continue; const n = [-(P[i][1] - P[i - 1][1]) / l * t / 2, (P[i][0] - P[i - 1][0]) / l * t / 2]; obstacles.push({ id: w.id, a: [P[i - 1][0] + n[0], P[i - 1][1] + n[1]], b: [P[i][0] + n[0], P[i][1] + n[1]], t, top }); } }
  for (const s of S) if (s.kind === 'mulch' && plaza && sdPoly(plaza, ...s.poly[0]) < 12) obstacles.push({ id: s.id, poly: s.poly, top: .9 });
  for (const a of arr(G.anchors)) if (a.p && a.size) { const r = (a.rot || 0) * Math.PI / 180, c = Math.cos(r), n = Math.sin(r), [w, d] = a.size; obstacles.push({ id: a.id, top: a.z_top ?? 2, poly: [[-w, -d], [w, -d], [w, d], [-w, d]].map(([x, y]) => [a.p[0] + (x * c - y * n) / 2, a.p[1] + (x * n + y * c) / 2]) }); }
  // zebra crossings: people walk along the row of bars (the bars themselves are parallel to the traffic)
  const mean = P => [0, 1].map(k => P.reduce((s, p) => s + p[k], 0) / P.length), crossings = arr(G.markings).filter(m => m.kind === 'crosswalk' && arr(m.quads).length > 1).map(m => {
    const pts = m.quads.flat(), M = m.quads.map(mean); let p = M[0], q = M[1]; for (const a of M) for (const b of M) if (len(a, b) > len(p, q)) { p = a; q = b; } const l = len(p, q) || 1, d = [(q[0] - p[0]) / l, (q[1] - p[1]) / l], c = mid(p, q), t = pts.map(v => (v[0] - c[0]) * d[0] + (v[1] - c[1]) * d[1]); return { id: m.id, c, d, half: (Math.max(...t) - Math.min(...t)) / 2 }; });
  return { height, find, obstacles, plaza, stairs, crossings };
}
