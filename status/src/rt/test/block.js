// Test world: the real facades (proxies of the building files) among simple stand-ins for the neighbourhood of data/site/objects.json. No dependencies, runs in node and in the browser.
// Positions are in three.js world space (building frame B: x, y, z up -> x, z, -y). A part = { name, material, position, index, uv, color }.
const rng = seed => () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
export { rng };
export const CENTER = [35, 13];

/** growing lists of triangles, one per material */
class Bag {
  constructor(name) { this.name = name; this.m = new Map(); }
  list(mat) { if (!this.m.has(mat)) this.m.set(mat, { p: [], i: [], uv: [], c: [] }); return this.m.get(mat); }
  /** corners counter-clockwise from the front, in B; w, h = size for uv (metres) */
  quad(mat, a, b, c, d, w = 1, h = 1, tint = [255, 255, 255, 255], u0 = 0, v0 = 0) { const l = this.list(mat), k = l.p.length / 3; for (const q of [a, b, c, d]) l.p.push(q[0], q[2], -q[1]); l.uv.push(u0, v0, u0 + w, v0, u0 + w, v0 + h, u0, v0 + h); for (let i = 0; i < 4; i++) l.c.push(...tint); l.i.push(k, k + 1, k + 2, k, k + 2, k + 3); }
  tri(mat, a, b, c, tint = [255, 255, 255, 255]) { const l = this.list(mat), k = l.p.length / 3; for (const q of [a, b, c]) { l.p.push(q[0], q[2], -q[1]); l.uv.push(q[0], q[1]); l.c.push(...tint); } l.i.push(k, k + 1, k + 2); }
  /** box around x y (centre), z0..z1, size w (along rot) x d */
  box(mat, x, y, z0, z1, w, d, rot = 0, tint, faces = 6) { const c = Math.cos(rot * Math.PI / 180), s = Math.sin(rot * Math.PI / 180), P = (i, j, z) => [x + (i * w * c - j * d * s) / 2, y + (i * w * s + j * d * c) / 2, z], q = [[-1, -1], [1, -1], [1, 1], [-1, 1]]; for (let k = 0; k < 4; k++) { const [a, b] = [q[k], q[(k + 1) % 4]], l = k % 2 ? d : w; this.quad(mat, P(...a, z0), P(...b, z0), P(...b, z1), P(...a, z1), l, z1 - z0, tint); } if (faces > 4) this.quad(mat, P(-1, -1, z1), P(1, -1, z1), P(1, 1, z1), P(-1, 1, z1), w, d, tint); if (faces > 5) this.quad(mat, P(-1, 1, z0), P(1, 1, z0), P(1, -1, z0), P(-1, -1, z0), w, d, tint); }
  polygon(mat, poly, z, tint) { for (const [a, b, c] of ears(poly)) this.tri(mat, [...a, z(a)], [...b, z(b)], [...c, z(c)], tint); }
  parts() { return [...this.m].map(([material, l]) => ({ name: `${this.name}/${material}`, material, position: new Float32Array(l.p), index: new Uint32Array(l.i), uv: new Float32Array(l.uv), color: new Uint8Array(l.c) })); }
}
const area = p => p.reduce((s, a, i) => { const b = p[(i + 1) % p.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0) / 2, ccw = p => area(p) < 0 ? [...p].reverse() : p;
function ears(poly) { const p = ccw(poly).slice(), out = [], cr = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]); while (p.length > 3) { let cut = -1; for (let i = 0; i < p.length && cut < 0; i++) { const a = p[(i + p.length - 1) % p.length], b = p[i], c = p[(i + 1) % p.length]; if (cr(a, b, c) > 1e-9 && !p.some(q => q !== a && q !== b && q !== c && cr(a, b, q) >= 0 && cr(b, c, q) >= 0 && cr(c, a, q) >= 0)) cut = i; } if (cut < 0) cut = 0; out.push([p[(cut + p.length - 1) % p.length], p[cut], p[(cut + 1) % p.length]]); p.splice(cut, 1); } out.push(p); return out; }

/** bilinear heights of data/site/levels.json */
export function heights(l) { return (x, y) => { const u = Math.min(l.nx - 1.001, Math.max(0, (x - l.x0) / l.step)), v = Math.min(l.ny - 1.001, Math.max(0, (y - l.y0) / l.step)), i = u | 0, j = v | 0, a = u - i, b = v - j, z = (j, i) => l.z[j][i] ?? 0; return (z(j, i) * (1 - a) + z(j, i + 1) * a) * (1 - b) + (z(j + 1, i) * (1 - a) + z(j + 1, i + 1) * a) * b; }; }

function house(b, o, mats, z) {
  const name = m => mats[m]?.mat || m || 'stucco_white', walls = (poly, z0, z1, mat, storeys, win) => { const p = ccw(poly); p.forEach((a, i) => { const e = p[(i + 1) % p.length], l = Math.hypot(e[0] - a[0], e[1] - a[1]); if (l < .05) return; b.quad(name(mat), [...a, z0], [...e, z0], [...e, z1], [...a, z1], l, z1 - z0);
      if (win && l > 3) { const n = Math.floor(l / 3.2), dx = (e[0] - a[0]) / l, dy = (e[1] - a[1]) / l, q = (s, h) => [a[0] + dx * s + dy * .02, a[1] + dy * s - dx * .02, h], sh = (z1 - z0) / storeys; for (let f = 0; f < storeys; f++) for (let k = 0; k < n; k++) { const s = (k + .5) * l / n - .65, h = z0 + f * sh + .95; b.quad((k * 7 + f * 3 + (o.seed || 0)) % 5 ? 'window_dark' : 'window_lit', q(s, h), q(s + 1.3, h), q(s + 1.3, h + 1.2), q(s, h + 1.2), 1.3, 1.2); } } }); };
  if (o.parts?.length) for (const p of o.parts) { walls(p.poly, p.z0, p.z1, p.wall, 1, false); b.polygon(name(p.roof?.mat || 'roof_membrane'), p.poly, () => p.roof?.z ?? p.z1); }
  else { const g = o.ground_dz ?? z(...o.poly[0]), top = o.z_top ?? g + o.h; walls(o.poly, Math.min(o.base_z ?? g, g) - .3, top, o.facade?.wall, o.storeys || 1, o.arch !== 'shed' && o.arch !== 'pergola');
    const p = ccw(o.poly); if (p.length === 4 && /gable|hip/.test(o.roof)) { const e = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]), k = e(p[0], p[1]) > e(p[1], p[2]) ? 0 : 1, [A, B, C, D] = [0, 1, 2, 3].map(i => p[(i + k) % 4]), m = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t], h = top + 1.8, i = o.roof === 'hip' ? .22 : 0, M = m(m(A, D, .5), m(B, C, .5), i), N = m(m(B, C, .5), m(A, D, .5), i), r = name(o.roof_mat);
      b.quad(r, [...A, top], [...B, top], [...N, h], [...M, h]); b.quad(r, [...C, top], [...D, top], [...M, h], [...N, h]); b.tri(i ? r : name(o.facade?.wall), [...B, top], [...C, top], [...N, h]); b.tri(i ? r : name(o.facade?.wall), [...D, top], [...A, top], [...M, h]); } else b.polygon(name(o.roof_mat || 'roof_membrane'), p, () => top); }
}
/** crown of n leaf cards around a trunk; the cards are big, the tracer cuts holes into them */
function tree(b, t, n, r, z) {
  const [x, y] = t.p, g = t.z ?? z(x, y), R = t.crown_d / 2, palm = /palm|washingtonia/.test(t.species), low = t.species === 'shrub' || t.h < 2, base = low ? 0 : palm ? t.h - R * .8 : t.h * (t.species === 'cypress' ? .08 : .32), H = t.h - base, leaf = low ? 'leaf_shrub' : 'leaf_ficus';
  if (!low) b.box('bark_brown', x, y, g - .1, g + base + H * .4, .05 + t.h * .02, .05 + t.h * .02, 20, undefined, 4);
  for (let i = 0; i < n; i++) { const a = 2 * Math.PI * r(), c = 2 * (i + .5) / n - 1, s = Math.sqrt(1 - c * c), d = .72 + .2 * r(), w = Math.min(R, H) * (1.5 / Math.sqrt(n) + .25), N = [Math.cos(a) * s, Math.sin(a) * s, c], C = [x + N[0] * R * d, y + N[1] * R * d, g + base + H * (.5 + N[2] * .5 * d)], T = [-N[1] - .3 * r(), N[0], .4 * r() - .2], l = Math.hypot(...T), U = T.map(v => v / l * w), V = [N[1] * U[2] - N[2] * U[1], N[2] * U[0] - N[0] * U[2], N[0] * U[1] - N[1] * U[0]], q = (i, j) => C.map((v, k) => v + U[k] * i + V[k] * j), f = 150 + 105 * (.5 + .5 * c) | 0; b.quad(leaf, q(-1, -1), q(1, -1), q(1, 1), q(-1, 1), .5, .5, [f, f, f, 200]); }
}
function car(b, x, y, g, rot, [l, w, h] = [4.5, 1.8, 1.45], tint) {
  const c = Math.cos((rot + 90) * Math.PI / 180), s = Math.sin((rot + 90) * Math.PI / 180), at = (u, v) => [x + u * c - v * s, y + u * s + v * c], tall = h > 1.9;
  b.box('car_paint_white', x, y, g + .28, g + (tall ? h * .55 : h * .6), l, w, rot + 90, tint); const [rx, ry] = at(tall ? 0 : -l * .06, 0); b.box('glass_car', rx, ry, g + (tall ? h * .55 : h * .6), g + h, l * (tall ? .96 : .52), w * .86, rot + 90, undefined, 5);
  for (const u of [-.3, .3]) { const [wx, wy] = at(l * u, 0); b.box('tyre', wx, wy, g, g + .62, .6, w * .98, rot + 90, undefined, 4); }
  for (const [u, m] of [[.5, 'headlight'], [-.5, 'taillight']]) for (const v of [-.36, .36]) { const [lx, ly] = at(l * u * 1.004, w * v); b.box(m, lx, ly, g + h * .38, g + h * .5, .03, w * .2, rot + 90, undefined, 4); }
}

/** objects = data/site/objects.json, levels = data/site/levels.json, glb = { typ, L01, exterior, L02 } parsed files. radius: how far the neighbourhood goes */
export function city({ objects: o, levels, glb = {}, radius = 320, trees = 1 }) {
  const z = heights(levels), r = rng(7), far = p => Math.hypot(p[0] - CENTER[0], p[1] - CENTER[1]), B = new Bag('houses'), W = new Bag('walls'), T = new Bag('trees'), S = new Bag('street'), P = new Bag('parked');
  for (const b of o.buildings) if (b.dist < radius) house(B, b, o.mats || {}, z);
  const along = (f, w, h, mat, faces = 5) => { for (let i = 0; i + 1 < f.path.length; i++) { const [a, b] = [f.path[i], f.path[i + 1]], l = Math.hypot(b[0] - a[0], b[1] - a[1]); if (l < .05 || far(a) > radius) continue; const g = f.z?.[i] ?? z(...a); W.box(mat, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, g - .2, g + h, l, w, Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI, undefined, faces); } };
  for (const f of o.fences) along(f, .05, f.h || 2, 'corrugated_white'); for (const f of o.walls) along(f, .25, f.h || 1.5, o.mats?.[f.mat]?.mat || f.mat || 'stucco_white'); for (const f of o.hedges) along(f, f.w || 1.2, f.h || 1, 'leaf_shrub');
  for (const t of o.trees) { const d = far(t.p); if (d > radius) continue; const small = t.species === 'shrub' || t.h < 2.5; tree(T, t, Math.max(4, Math.round((d < 80 ? 44 : d < 150 ? 24 : 11) * (small ? .4 : 1) * trees)), r, z); }
  for (const s of o.street) { if (far(s.p) > radius) continue; const [x, y] = s.p, g = s.z ?? z(x, y); if (/^lamp/.test(s.asset)) { const h = s.h || 8, a = s.arm || 1.6; S.box('metal_black', x, y, g, g + h, .16, .16, s.rot || 0, undefined, 4); S.box('metal_black', x, y, g + h, g + h + .12, .2, a * 2, s.rot || 0); S.box('streetlamp_lens', x, y, g + h - .03, g + h, .3, a * 2 + .4, s.rot || 0); } else if (/grave|slab|plot/.test(s.asset)) S.box('stone_white', x, y, g, g + .5, .9, 2, s.rot || 0, undefined, 5); else if (/light|signal|sign|pole|mast|flag/.test(s.asset)) { S.box('metal_black', x, y, g, g + 3.2, .12, .12, s.rot || 0, undefined, 4); S.box('metal_black', x, y, g + 2.5, g + 3.3, .4, .2, s.rot || 0); } else S.box('metal_white', x, y, g, g + 1.6, 1.4, 1.2, s.rot || 0, undefined, 5); }
  const tint = () => { const k = r() ** 2; return [40 + 215 * k, 40 + 210 * k, 42 + 208 * k, 255].map(Math.round); };
  for (const v of o.vehicles_parked) if (far(v.p) < radius) car(P, ...v.p, v.z ?? z(...v.p), v.rot, v.size, tint());
  // moving traffic: one simple car as an object of its own, placed along the lanes
  const one = new Bag('car'); car(one, 0, 0, 0, 0, undefined, [255, 255, 255, 255]); const cars = []; for (const l of o.traffic_paths) for (let k = 0; k < 2; k++) { const i = Math.floor(r() * (l.path.length - 1)), [a, b] = [l.path[i], l.path[i + 1]]; if (far(a) < radius) cars.push([a[0], a[1], z(...a), Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI - 90]); }
  const proxy = (f, name = '') => (f || []).filter(p => p.extras.rt === 'proxy' && p.name.startsWith(name)), F = [0, 6.9, 10.7, 14.5, 18.3, 22.1, 25.9, 29.7, 33.5, 37.3, 41.1, 44.9];
  const floors = [['L00', proxy(glb.exterior, 'L00'), 0], ['L01', proxy(glb.L01), 0], ...F.slice(2, 11).map((y, i) => ['typ', proxy(glb.typ), y]), ['L11', proxy(glb.exterior, 'L11'), 0]].filter(f => f[1].length);
  for (const f of floors) { let lo = 1e9; for (const p of f[1]) for (let i = 1; i < p.position.length; i += 3) lo = Math.min(lo, p.position[i]); if (f[0] === 'L01' && lo < 3) f[2] = F[1]; if (f[0] === 'L11' && lo < 20) f[2] = F[11]; } // files are either absolute or relative to their floor
  return { fixed: [...B.parts(), ...W.parts(), ...T.parts(), ...S.parts(), ...P.parts()], floors, car: one.parts(), cars, interior: (glb.L02 || []).filter(p => !p.extras.rt), interiorY: F[2], ground: z };
}

/** rays that facade panes send out: from the outline of the building, 2-45 m above the plaza, for cameras at the given places (B frame). 7 numbers per ray */
export function facadeRays(outline, eyes, n, seed = 3, tilt = .002) {
  const r = rng(seed), E = outline.map((a, i) => { const b = outline[(i + 1) % outline.length], l = Math.hypot(b[0] - a[0], b[1] - a[1]); return { a, b, l, n: [(b[1] - a[1]) / l, -(b[0] - a[0]) / l] }; }).filter(e => e.l > 3), sum = E.reduce((s, e) => s + e.l, 0), out = new Float32Array(n * 7), g = () => (r() + r() + r() - 1.5) * 2;
  for (let i = 0; i < n;) { let k = r() * sum, e = E[0]; for (e of E) { if (k < e.l) break; k -= e.l; } const x = e.a[0] + (e.b[0] - e.a[0]) * k / e.l, y = e.a[1] + (e.b[1] - e.a[1]) * k / e.l, h = 2 + 43 * r(), c = eyes[Math.floor(r() * eyes.length)], v = [x - c[0], y - c[1], h - c[2]], N = [e.n[0] + tilt * g(), e.n[1] + tilt * g(), tilt * g()], d = v[0] * N[0] + v[1] * N[1] + v[2] * N[2]; if (d >= -.05 * Math.hypot(...v)) continue;
    const q = v.map((a, j) => a - 2 * d * N[j] / (N[0] ** 2 + N[1] ** 2 + N[2] ** 2)), l = Math.hypot(...q); out.set([x + e.n[0] * -.1, h, -(y + e.n[1] * -.1), q[0] / l, q[2] / l, -q[1] / l, 900], i++ * 7); }
  return out;
}
