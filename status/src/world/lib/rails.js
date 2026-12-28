// Phones: the thin bars of the house from afar: fins and rails of the façade, posts and handrails of the balconies, beams of the pergola.
// A rail is 28 mm wide, and at 100 m a pixel of a moving picture covers 90 mm. With one sample such a pixel either hits the rail or misses it, so the rail breaks up into dashes, others in every picture: it flickers as soon as the
// view moves at all. More pixels only make the dashes shorter. So the bars are taken out of the coarse model (afar.js) and kept as what they are: a box with an axis, two half widths and the colours of its four sides. render/rails.js
// draws every one as a single ribbon that takes of each pixel exactly the share that the bar covers.
// Found by their shape alone, so it works for every house: two or more long, narrow faces that meet along their long sides. A narrow face that belongs to something wide (the edge of a slab) stays where it is.
// Light strips are bars, too, of a single face if need be: at dusk nothing else on the house is as bright, so their dashes were the last ones to be seen.
import * as THREE from 'three';

/** widest face of a bar, m; a face is long when it is so many times as long as wide; single faces narrower than TINY (seals, joints) are dark lines next to a bar that nobody misses from afar */
const WIDE = .17, LONG = 5, TINY = .013, NEAR = .005 /* m: long sides closer together than this meet */, /** triangles of one face, at most */ PARTS = 24, /** m: what is narrower than this is no wide face, whatever its shape */ EDGE = .05;

/** more neighbours than this, closer than so many times its own size: slats and louvres. They hide each other in part, ribbons do not */ const CROWD = 2, CLOSE = 2.5, /** m: narrower ones do not count there: the trims of a light strip */ TRIM = .03, /** m: a side that something else stands against, with no more than this in between, cannot be looked at */ SEAM = .012, /** m in front of the façade: balconies */ OUT = .25, /** m: frames that hold the panes from inside. Faces no wider than this are not missed when none of them stands outside as a whole */ BEHIND = .1, /** m: longer ones are cut, their light is found at the ends only */ PIECE = 8;

const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _c = new THREE.Vector3();
/** the long sides by the place of their middle, so that two of them that meet find each other */
const CELL = 4 * NEAR, key = (x, y, z) => ((x + 65536) * 131072 + y + 65536) * 131072 + z + 65536;
function sides(P) {
  const cells = new Map(), here = [0, 0, 0, 0, 0, 0], same = (a, b, c, d) => { const q = (i, j) => { i *= 3; j *= 3; return Math.abs(P[i] - P[j]) < NEAR && Math.abs(P[i + 1] - P[j + 1]) < NEAR && Math.abs(P[i + 2] - P[j + 2]) < NEAR; }; return (q(a, c) && q(b, d)) || (q(a, d) && q(b, c)); };
  return {
    /** a, b: its corners, f: the face it belongs to */
    add(a, b, f) { const k = key(...[0, 1, 2].map(i => Math.floor((P[a * 3 + i] + P[b * 3 + i]) / 2 / CELL))), l = cells.get(k); if (l) l.push(a, b, f); else cells.set(k, [a, b, f]); },
    /** calls run(face) for all that meet the one from a to b */
    meet(a, b, run) {
      for (let i = 0; i < 3; i++) { const v = (P[a * 3 + i] + P[b * 3 + i]) / 2 / CELL, f = Math.floor(v), r = v - f; here[i * 2] = f; here[i * 2 + 1] = r < NEAR / CELL ? f - 1 : r > 1 - NEAR / CELL ? f + 1 : f; }
      for (let n = 0; n < 8; n++) { if ((n & 1 && here[0] === here[1]) || (n & 2 && here[2] === here[3]) || (n & 4 && here[4] === here[5])) continue; const l = cells.get(key(here[n & 1], here[2 + (n >> 1 & 1)], here[4 + (n >> 2)])); if (l) for (let i = 0; i < l.length; i += 3) if (same(a, b, l[i], l[i + 1])) run(l[i + 2]); }
    },
  };
}

/**
 * generator -> { bars, takes(corner) }: takes = this corner belongs to a face that a bar stands for, or that is too narrow to be seen.
 * g: a coarse geometry with its arrays. keep(row): faces of this material stay as they are. lamp(row): it shines; a bar of such faces has no others. outside(corner): not in a room. seams: heights at which the next storey stands against this one. depth(x, y): metres inside the outline of the house (plan)
 * bar: { a, b: the ends of its axis, d: its direction, u, v, U, V: directions and sizes of its two widths, sides: [+u, -u, +v, -v] each { row, tint, ao } or null: none that could be seen; seam: the next storey covers it; back: the side that looks into the house or -1; out: it stands in front of the façade; lamp: its material if it shines, or -1 }
 */
export function* findBars(g, { keep = () => false, lamp = () => false, outside = () => true, seams = [], depth = null } = {}) {
  const P = g.attributes.position.array, N = g.attributes.normal.array, I = g.index.array, A = g.attributes.aMat, M = A.data?.array ?? A.array, step = A.data?.stride ?? A.itemSize, C = g.attributes.color?.array, nv = P.length / 3;
  const up = new Int32Array(nv), root = i => { while (up[i] !== i) i = up[i] = up[up[i]]; return i; }, far = (a, b) => Math.hypot(P[a * 3] - P[b * 3], P[a * 3 + 1] - P[b * 3 + 1], P[a * 3 + 2] - P[b * 3 + 2]); for (let i = 0; i < nv; i++) up[i] = i; let n = 0;
  for (let i = 0; i < I.length; i += 3) { const r = root(I[i]); up[root(I[i + 1])] = r; up[root(I[i + 2])] = r; } yield;
  // a face = triangles that share corners. Those of a few triangles can be narrow ones: a rectangle, however it was cut up (the light of the rooms cuts whatever is longer than 2 m)
  const count = new Uint16Array(nv), area = new Float32Array(nv), head = new Int32Array(nv).fill(-1), next = new Int32Array(nv), faces = [], slim = new Uint8Array(nv), gone = new Uint8Array(nv), long = sides(P), minus = (o, a, b) => o.set(P[a * 3] - P[b * 3], P[a * 3 + 1] - P[b * 3 + 1], P[a * 3 + 2] - P[b * 3 + 2]), ids = [];
  for (let i = 0; i < I.length; i += 3) { const r = root(I[i]); count[r]++; area[r] += minus(_a, I[i + 1], I[i]).cross(minus(_b, I[i + 2], I[i])).length() / 2; } yield; for (let i = 0; i < nv; i++) { const r = root(i); next[i] = head[r]; head[r] = i; } yield;
  const headT = new Int32Array(nv).fill(-1), nextT = new Int32Array(I.length / 3); for (let i = 0; i < I.length; i += 3) { const r = root(I[i]); nextT[i / 3] = headT[r]; headT[r] = i; }
  for (let r = 0; r < nv; r++) {
    if (count[r] === 1) { const i = headT[r], L = Math.max(far(I[i], I[i + 1]), far(I[i + 1], I[i + 2]), far(I[i + 2], I[i])); if (area[r] < L * TINY / 2 && L > LONG * TINY && !keep(M[r * step])) { slim[r] = 1; gone[r] = 1; } } // a splinter, left over where corners were put together
    if (count[r] < 2 || count[r] > PARTS) continue; if (++n % 1000 === 0) yield; ids.length = 0; for (let i = head[r]; i >= 0; i = next[i]) ids.push(i); const q = quad(P, N, ids, area[r]), made = [];
    for (const [a, b, c, d] of q ? [q] : corners(I, r, headT, nextT, far)) {
      const l0 = far(a, b), l1 = far(b, c), l2 = far(c, d), l3 = far(d, a), s = l0 + l2 > l1 + l3, L = s ? Math.min(l0, l2) : Math.min(l1, l3), W = s ? Math.max(l1, l3) : Math.max(l0, l2); if (W > WIDE || L < LONG * W || L < .7 * (s ? Math.max(l0, l2) : Math.max(l1, l3)) || keep(M[a * step])) { made.length = 0; break; }
      const f = { r, c: s ? [a, b, d, c] : [b, c, a, d] /* one long side, then the other, in the same direction */, L, W, wide: false, up: null, of: null, lamp: lamp(M[a * step]) ? M[a * step] : -1 }; f.up = f; made.push(f);
    }
    if (made.length) slim[r] = 1; for (const f of made) { f.of = made; faces.push(f); long.add(f.c[0], f.c[1], f); long.add(f.c[2], f.c[3], f); }
  } yield;
  // narrow faces that meet along a long side belong together, unless a wide one has that side, too
  const top = f => { while (f.up !== f) f = f.up = f.up.up; return f; }; n = 0;
  for (const f of faces) { const join = o => { if (o !== f && o.lamp === f.lamp) top(o).up = top(f); }; long.meet(f.c[0], f.c[1], join); long.meet(f.c[2], f.c[3], join); if (++n % 1000 === 0) yield; } yield; const wide = f => { f.wide = true; };
  for (let i = 0; i < I.length; i += 3) { if (!slim[root(I[i])]) { const A = minus(_a, I[i + 1], I[i]).cross(minus(_b, I[i + 2], I[i])).length(); for (let k = 0; k < 3; k++) if (A > EDGE * far(I[i + k], I[i + (k + 1) % 3])) long.meet(I[i + k], I[i + (k + 1) % 3], wide); } if (i % 9000 === 8997) yield; } yield;
  const groups = new Map(); for (const f of faces) { const t = top(f), l = groups.get(t); if (l) l.push(f); else groups.set(t, [f]); }
  let bars = []; const left = [], taken = new Set(), at = i => [P[i * 3], P[i * 3 + 1], P[i * 3 + 2]]; n = 0;
  for (const G of groups.values()) {
    if (++n % 400 === 0) yield; if (G.some(f => f.wide)) { left.push(...G); continue; } const shines = G[0].lamp; if (shines < 0 && G.every(f => f.W < TINY || (f.W < BEHIND && f.c.filter(outside).length < 3))) { for (const f of G) taken.add(f); continue; } const b = (G.length > 1 || shines >= 0) && box(G, at, N); if (!b) { left.push(...G); continue; } b.faces = G; b.lamp = shines; bars.push(b);
  } yield;
  neighbours(bars, seams); yield; const sized = (b, k) => (k < 2 ? b.V : b.U), stays = b => { left.push(...b.faces); for (const f of b.faces) taken.delete(f); };
  for (const b of bars) for (const f of b.faces) taken.add(f); bars = bars.filter(b => b.crowd <= CROWD || stays(b)); for (let all = false; !all;) { all = true; bars = bars.filter(b => b.faces.every(f => f.of.length < 2 || f.of.every(q => taken.has(q))) || (stays(b), all = false)); } // a piece that goes round corners goes as a whole or not at all
  for (const f of taken) if (f.of.length < 2 || f.of.every(q => taken.has(q))) gone[f.r] = 1; yield;
  bars = bars.filter(b => {
    const seen = b.sides.map(f => f && (b.lamp >= 0 || f.c.some(outside))); if (!seen.some(Boolean)) return false; // behind the glass: too thin to be missed
    const look = f => { const t = [0, 0, 0, 0]; for (const v of f.c) for (let i = 0; i < 4; i++) t[i] += (C ? C[v * 4 + i] : 255) / 1020; return { row: M[f.c[0] * step], tint: t.slice(0, 3), ao: t[3] }; }, any = b.sides.find((f, k) => f && seen[k]);
    b.sides = b.sides.map((f, k) => (b.covered[k] ? null : f ? (seen[k] ? look(f) : null) : sized(b, k) < TINY && b.lamp < 0 ? look(any) /* the edge of a sheet, too thin for the coarse model */ : null)); if (!b.sides.some(Boolean)) return false;
    const x = (b.a[0] + b.b[0]) / 2, y = -(b.a[2] + b.b[2]) / 2, D = depth ? depth(x, y) : 0; b.out = D < -OUT; if (depth && !b.out && b.lamp < 0) b.back = [[b.u, 1], [b.u, -1], [b.v, 1], [b.v, -1]].findIndex(([n, s]) => Math.abs(n[1]) < .5 && depth(x + n[0] * s * .05, y - n[2] * s * .05) - D > .035);
    for (const k of ['a', 'b']) { const e = b[k]; if (Math.abs(b.d[1]) > .99) for (const h of seams) if (Math.abs(e[1] - h) < SEAM) e[1] = h; } return true; // the posts of two storeys meet
  });
  const cut = b => { const n = b.L > PIECE * 1.5 ? Math.ceil(b.L / PIECE) : 1, at = t => b.a.map((x, i) => x + (b.b[i] - x) * t); return n < 2 ? [b] : Array.from({ length: n }, (_, i) => ({ ...b, a: at(i / n), b: at((i + 1) / n), L: b.L / n })); };
  return { bars: bars.flatMap(cut), takes: v => gone[root(v)] === 1, /** narrow faces that stay, for tests */ left };
}

/** corners of a flat piece -> the four of its outline, in order round it; null: it has another shape */
function quad(P, N, ids, area) {
  const from = a => { let m = 0, k = a; for (const i of ids) { const d = (P[i * 3] - P[a * 3]) ** 2 + (P[i * 3 + 1] - P[a * 3 + 1]) ** 2 + (P[i * 3 + 2] - P[a * 3 + 2]) ** 2; if (d > m) { m = d; k = i; } } return k; }, a = from(ids[0]), c = from(a); if (a === c) return null;
  // in the plane: x from the one to the other, y across it. Then the corner farthest from this line, and the one farthest outside the triangle that they make
  const x = _a.set(P[c * 3] - P[a * 3], P[c * 3 + 1] - P[a * 3 + 1], P[c * 3 + 2] - P[a * 3 + 2]), L = x.length(); x.divideScalar(L); const y = _b.set(N[a * 4], N[a * 4 + 1], N[a * 4 + 2]).cross(x).normalize(), at = (e, i) => e.x * (P[i * 3] - P[a * 3]) + e.y * (P[i * 3 + 1] - P[a * 3 + 1]) + e.z * (P[i * 3 + 2] - P[a * 3 + 2]);
  let by = 0, b = -1; for (const i of ids) { const t = at(y, i); if (Math.abs(t) > Math.abs(by)) { by = t; b = i; } } if (b < 0) return null; const s = by < 0 ? -1 : 1, bx = at(x, b), ab = Math.hypot(bx, by), bc = Math.hypot(L - bx, by); by *= s; let out = 1e-4, d = -1, side = 0;
  for (const i of ids) { const X = at(x, i), Y = at(y, i) * s, o = [-Y, (bx * Y - by * X) / ab, ((L - bx) * (Y - by) + by * (X - bx)) / bc]; for (let k = 0; k < 3; k++) if (o[k] > out) { out = o[k]; d = i; side = k; } }
  if (d < 0) return null; const all = L * by / 2 + out * [L, ab, bc][side] / 2; return Math.abs(all - area) > .08 * area ? null : /* a notch of a few millimetres does not count */ side === 0 ? [a, b, c, d] : side === 1 ? [a, d, b, c] : [a, b, d, c];
}

/** The top of a handrail that goes round the corners of a balcony is a single piece: -> its straight parts, [] when it has others, too. Every part is two triangles that share their longest side; what lies in the mitres is tiny */
function corners(I, r, head, next, far) {
  const by = new Map(), out = []; for (let i = head[r]; i >= 0; i = next[i / 3]) {
    const [a, b, c] = [I[i], I[i + 1], I[i + 2]], l = [far(a, b), far(b, c), far(c, a)], L = Math.max(...l), k = l.indexOf(L), [p, q, o] = k === 0 ? [a, b, c] : k === 1 ? [b, c, a] : [c, a, b]; if (L < TINY * 8) continue; const e = Math.min(p, q) * 4294967 + Math.max(p, q), t = by.get(e); if (t) { by.delete(e); out.push([p, t.o, q, o]); } else by.set(e, { o, L });
  }
  for (const t of by.values()) if (t.L > WIDE * 1.5) return []; return out.length > 1 ? out : [];
}

/** narrow faces that hang together -> the box that they are the sides of, null: they are no box */
function box(G, at, N) {
  const big = G.reduce((a, f) => (f.L * f.W > a.L * a.W ? f : a)), way = f => { const a = at(f.c[0]), b = at(f.c[1]); return _a.set(b[0] - a[0], b[1] - a[1], b[2] - a[2]).normalize(); }, d = way(big).clone(), v = new THREE.Vector3(N[big.c[0] * 4], N[big.c[0] * 4 + 1], N[big.c[0] * 4 + 2]).normalize(); v.addScaledVector(d, -v.dot(d)).normalize(); const u = d.clone().cross(v);
  let u0 = Infinity, u1 = -Infinity, v0 = Infinity, v1 = -Infinity, e0 = Infinity, e1 = -Infinity; const S = [[], [], [], []], o = new THREE.Vector3(...at(big.c[0]));
  for (const f of G) {
    if (Math.abs(way(f).dot(d)) < .998) return null; const m = _b.set(N[f.c[0] * 4], N[f.c[0] * 4 + 1], N[f.c[0] * 4 + 2]).normalize(), x = m.dot(u), y = m.dot(v), k = x > .94 ? 0 : x < -.94 ? 1 : y > .94 ? 2 : y < -.94 ? 3 : -1; if (k < 0) { if (f.W < TINY) continue; /* a bevel */ return null; }
    let A = 0, B = 0; for (const i of [f.c[0], f.c[2]]) { _c.set(...at(i)).sub(o); const s = _c.dot(u), t = _c.dot(v); u0 = Math.min(u0, s); u1 = Math.max(u1, s); v0 = Math.min(v0, t); v1 = Math.max(v1, t); A += s / 2; B += t / 2; } S[k].push({ f, at: k < 2 ? A : B });
    if (f === big) for (const i of f.c) { const t = _c.set(...at(i)).sub(o).dot(d); e0 = Math.min(e0, t); e1 = Math.max(e1, t); }
  }
  const U = u1 - u0, V = v1 - v0, ok = [u1, u0, v1, v0].every((e, k) => S[k].every(q => Math.abs(q.at - e) < .004 + .2 * (k < 2 ? U : V))); if (!ok || U > WIDE * 1.2 || V > WIDE * 1.2) return null; // a face that lies inside: an angle or a step, no box
  const mid = o.clone().addScaledVector(u, (u0 + u1) / 2).addScaledVector(v, (v0 + v1) / 2), end = t => mid.clone().addScaledVector(d, t).toArray(); // sides of several strips count as a whole
  return { a: end(e0), b: end(e1), d: d.toArray(), L: e1 - e0, U: Math.max(U, .001), V: Math.max(V, .001), u: u.toArray(), v: v.toArray(), covered: [false, false, false, false], seam: [false, false, false, false], pair: false, back: -1, out: false, crowd: 0, sides: S.map((q, k) => { const w = q.reduce((s, x) => s + x.f.W, 0); return w > .5 * (k < 2 ? V : U) ? q.reduce((a, x) => (x.f.W > a.f.W ? x : a)).f : null; }) };
}

/** what stands next to a bar in the same direction: which of its sides are covered, and is it one of many slats? */
function neighbours(bars, seams) {
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], ways = new Map(), R = CLOSE * WIDE * 1.2;
  for (const b of bars) { const s = b.d.map(v => Math.round(v * 40)), f = s.find(v => v) < 0 ? -1 : 1, k = s.map(v => v * f + 0).join(); let w = ways.get(k); if (!w) { const d = b.d.map(v => v * f), x = Math.abs(d[1]) > .9 ? [1, 0, 0] : [0, 1, 0], e = _a.set(...d).cross(_b.set(...x)).normalize().toArray(); ways.set(k, w = { d, e, h: _b.set(...e).cross(_c.set(...d)).toArray(), at: new Map() }); }
    b.w = w; b.x = dot(b.a, w.e); b.y = dot(b.a, w.h); const s0 = dot(b.a, w.d), s1 = dot(b.b, w.d); b.s0 = Math.min(s0, s1); b.s1 = Math.max(s0, s1); const c = key(Math.floor(b.x / R), Math.floor(b.y / R), 0); if (!w.at.has(c)) w.at.set(c, []); w.at.get(c).push(b); }
  for (const b of bars) {
    const X = Math.floor(b.x / R), Y = Math.floor(b.y / R), size = Math.max(b.U, b.V); for (let i = -1; i < 2; i++) for (let j = -1; j < 2; j++) for (const o of b.w.at.get(key(X + i, Y + j, 0)) || []) {
      if (o === b || Math.min(b.s1, o.s1) - Math.max(b.s0, o.s0) < .5 * b.L) continue; const D = [0, 1, 2].map(k => (o.a[k] + o.b[k] - b.a[k] - b.b[k]) / 2), du = dot(D, b.u), dv = dot(D, b.v), turned = Math.abs(dot(o.u, b.u)) < .7, OU = turned ? o.V : o.U, OV = turned ? o.U : o.V; if (Math.hypot(du, dv) < CLOSE * size && Math.max(o.U, o.V) > Math.min(size / 2, TRIM)) b.crowd++;
      const gu = Math.abs(du) - (b.U + OU) / 2, gv = Math.abs(dv) - (b.V + OV) / 2; if (gu > -.004 && gu < SEAM && Math.abs(dv) + (b.V - OV) / 2 < .4 * b.V) b.covered[du > 0 ? 0 : 1] = true; if (gv > -.004 && gv < SEAM && Math.abs(du) + (b.U - OU) / 2 < .4 * b.U) b.covered[dv > 0 ? 2 : 3] = true;
    }
    [[b.u, b.U, 0], [b.v, b.V, 2]].forEach(([n, w, k]) => { if (Math.abs(n[1]) < .99) return; const up = n[1] > 0 ? k : k + 1, y = (b.a[1] + b.b[1]) / 2; for (const h of seams) { if (Math.abs(y + w / 2 - h) < SEAM) b.seam[up] = b.pair = true; if (Math.abs(y - w / 2 - h) < SEAM) b.seam[k * 2 + 1 - up] = true; } });
  }
}

const root2 = x => Math.round(255 * Math.sqrt(Math.min(1, Math.max(0, x)))), S16 = x => Math.round(Math.min(1, Math.max(-1, x * 4)) * 32767) & 65535, C = 256 /* bars side by side in the picture */;
/** bars -> what the shader reads: { data (Uint32Array), width, height, rows: of one order, ends: of the four groups, n, box }. tone(row) -> { c: [r, g, b] mean colour, rough, metal, spec }
 *  Four numbers of 4 x 32 bits for each: start · roughness, metal, reflectance, notes | end | half widths, 16 bits each | colours of the four sides (roots) and their shade in the corners, 0 = there is none.
 *  Notes: 1, 2, 4, 8 = the next storey covers this side · 16 … 64: 1 + the side that looks into the house, from where nobody sees the bar · 128: another one like this lies on top of it
 *  Ribbons are mixed with what is behind them, so the far ones have to come first. The list is there twice, sorted along both diagonals of the house: read forwards or backwards one of them is right for every place of the eye. Behind each other: rails, posts, and what stands in front of the façade */
export function packBars(bars, tone) {
  const n = bars.length, rows = Math.max(1, Math.ceil(n / C)), data = new Uint32Array(C * 4 * rows * 2 * 4), F = new Float32Array(data.buffer), box = new THREE.Box3(), ends = [0, 0, 0, 0], lies = b => Math.abs(b.d[1]) < .5; for (const b of bars) { b.group = b.out ? (lies(b) ? 3 : 2) : lies(b) ? 0 : 1; for (let k = b.group; k < 4; k++) ends[k]++; box.expandByPoint(_a.set(...b.a)).expandByPoint(_a.set(...b.b)); }
  for (const [o, way] of [[0, 1], [1, -1]]) [...bars].sort((a, b) => a.group - b.group || a.a[0] + a.b[0] + way * (a.a[2] + a.b[2]) - b.a[0] - b.b[0] - way * (b.a[2] + b.b[2])).forEach((b, i) => {
    const q = ((o * rows + Math.floor(i / C)) * C + i % C) * 16, m = tone((b.sides.find(Boolean)).row), h = [...b.u.map(x => x * b.U / 2), ...b.v.map(x => x * b.V / 2)]; F.set(b.a, q); F.set(b.b, q + 4); data[q + 3] = (Math.round(m.rough * 255) | Math.round(m.metal * 255) << 8 | Math.round(Math.min(1, m.spec) * 255) << 16 | (b.seam.reduce((t, v, k) => t | (v ? 1 << k : 0), 0) | (b.back + 1) << 4 | (b.pair ? 128 : 0)) << 24) >>> 0;
    for (let k = 0; k < 3; k++) data[q + 8 + k] = (S16(h[k * 2]) | S16(h[k * 2 + 1]) << 16) >>> 0; b.sides.forEach((s, k) => { if (!s) return; const t = tone(s.row).c; data[q + 12 + k] = (root2(t[0] * s.tint[0]) | root2(t[1] * s.tint[1]) << 8 | root2(t[2] * s.tint[2]) << 16 | Math.max(1, Math.round(s.ao * 255)) << 24) >>> 0; });
  });
  return { data, width: C * 4, height: rows * 2, rows, ends, n, box: box.expandByScalar(WIDE) };
}

/** a list of corners without the faces that bars stand for */
export function without(g, takes) { const I = g.index.array, J = new I.constructor(I.length); let n = 0; for (let i = 0; i < I.length; i += 3) if (!takes(I[i])) { J[n++] = I[i]; J[n++] = I[i + 1]; J[n++] = I[i + 2]; } return new THREE.BufferAttribute(J.slice(0, n), 1); }
