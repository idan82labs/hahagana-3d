// The surveyed plot (data/site/ground.json + levels.json) as a pedestrian sees it: ground height, what is in the way, and the route from the junction to the entrance.
import { bbox, lerp, pip, sat, sdPoly } from './math.js';
const arr = v => (Array.isArray(v) ? v : []), polyOK = P => Array.isArray(P) && P.length > 2, mid = (a, b, t = .5) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t)], len = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);

/** G = ground.json, model = heights of the reference surfaces ({name: (x,y) → z | null}), kerb = pavement at the W corner → {height, obstacles, plaza, stairs, crossings} or null */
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
  const height = (x, y) => { const s = find(x, y); if (!s) return null; const z = model[s.ref]?.(x, y) ?? ref[s.ref]?.(x, y) ?? kerb; return z === null ? null : z + (s.dz || 0); };
  // what stops a pedestrian: walls and balustrades (they stand to the left of their path), planted beds, signs
  const obstacles = []; for (const w of arr(G.walls)) { const t = w.w || .15, top = Math.max(...[w.z_top].flat().filter(Number.isFinite), .5), P = arr(w.path); if (w.closed && polyOK(P)) { obstacles.push({ id: w.id, poly: P, top }); continue; } for (let i = 1; i < P.length; i++) { const l = len(P[i - 1], P[i]); if (l < .02) continue; const n = [-(P[i][1] - P[i - 1][1]) / l * t / 2, (P[i][0] - P[i - 1][0]) / l * t / 2]; obstacles.push({ id: w.id, a: [P[i - 1][0] + n[0], P[i - 1][1] + n[1]], b: [P[i][0] + n[0], P[i][1] + n[1]], t, top }); } }
  for (const s of S) if (s.kind === 'mulch' && plaza && sdPoly(plaza, ...s.poly[0]) < 12) obstacles.push({ id: s.id, poly: s.poly, top: .9 });
  for (const a of arr(G.anchors)) if (a.p && a.size) { const r = (a.rot || 0) * Math.PI / 180, c = Math.cos(r), n = Math.sin(r), [w, d] = a.size; obstacles.push({ id: a.id, top: a.z_top ?? 2, poly: [[-w, -d], [w, -d], [w, d], [-w, d]].map(([x, y]) => [a.p[0] + (x * c - y * n) / 2, a.p[1] + (x * n + y * c) / 2]) }); }
  // zebra crossings: people walk along the row of bars (the bars themselves are parallel to the traffic)
  const mean = P => [0, 1].map(k => P.reduce((s, p) => s + p[k], 0) / P.length), crossings = arr(G.markings).filter(m => m.kind === 'crosswalk' && arr(m.quads).length > 1).map(m => {
    const pts = m.quads.flat(), M = m.quads.map(mean); let p = M[0], q = M[1]; for (const a of M) for (const b of M) if (len(a, b) > len(p, q)) { p = a; q = b; } const l = len(p, q) || 1, d = [(q[0] - p[0]) / l, (q[1] - p[1]) / l], c = mid(p, q), t = pts.map(v => (v[0] - c[0]) * d[0] + (v[1] - c[1]) * d[1]); return { id: m.id, c, d, half: (Math.max(...t) - Math.min(...t)) / 2 }; });
  return { height, find, obstacles, plaza, stairs, crossings };
}

/** on foot from the junction to the plaza: [far end of the outer crossing, …, foot and top of the steps]. door = [x, y]; survey S or null → fallback F */
export function approach(S, F, door) {
  const st = S?.stairs.length && [...S.stairs].sort((a, b) => len(a.top, door) - len(b.top, door))[0]; if (!st) { const [x, y] = F.crossing[0]; return { start: [x - 3.4, y - 4.6], way: [...F.crossing, F.steps.bottom, F.steps.top], top: F.steps.top }; }
  const out = p => [p[0] - st.n[0] * .7, p[1] - st.n[1] * .7], X = [...S.crossings].sort((a, b) => len(a.c, st.foot) - len(b.c, st.foot)), A = X[0] && len(X[0].c, st.foot) < 14 ? X[0] : null, B = A && X.filter(q => q !== A && len(q.c, st.foot) > len(A.c, st.foot) + 3).sort((a, b) => len(a.c, A.c) - len(b.c, A.c))[0];
  const ends = (q, to, m = .5) => [-1, 1].map(k => [q.c[0] + q.d[0] * k * (q.half + m), q.c[1] + q.d[1] * k * (q.half + m)]).sort((a, b) => len(b, to) - len(a, to)), way = []; if (B) way.push(...ends(B, A.c)); if (A) way.push(...ends(A, st.foot)); way.push(out(st.foot), [st.top[0] + st.n[0] * .6, st.top[1] + st.n[1] * .6]);
  const s = way[0], t = way[1], l = len(s, t) || 1; return { start: [s[0] - (t[0] - s[0]) / l * 1.2, s[1] - (t[1] - s[1]) / l * 1.2], way, top: way[way.length - 1] };
}
