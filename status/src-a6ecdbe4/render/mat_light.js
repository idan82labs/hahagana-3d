// CPU side of the material lighting: per-office room data, ceiling lamp maps, outdoor lamp map, baked transfer maps and the irradiance volume.
//
// Office data (32 texels per row; row = office index, or uOfficeCount + level for common areas), plan coordinates in the B frame. On the GPU they stand behind the material rows of uMatTex, four lines per
// office, to save a texture unit (od() in uber_light.glsl.js); on the CPU `uniforms.uOffData.value.image.data` is a view of that part, its `version` goes up with every change (on phones not with those of the light outside and the dimmers, see sendRooms()):
//   0 [windows, ceiling height, level, openness]   1-4 window a.xy b.xy (outside = right of a->b)   5-8 [sill, head, glazed share, -]   9 room box min.xy max.xy
//   10 daylight bounce rgb, a = dimmer of the office (as in uOfficeTex)   11 lamp bounce rgb at 100 %, a = mean direct lamp illuminance (kilolux)
//   12 in level rows: [outline vertices, runs]   13.. outline, two vertices per texel; then a box min.xy max.xy that is far from the facade; then the runs, four per texel: which office lies behind the facade (officeBehind()), centimetres along the outline x 256 + office
//   12 in office rows: rgb colour of the lamps against their row in the material table, luminance 1; a colour temperature in kilokelvin
import * as THREE from 'three';
import { G } from './globals.js';
import { MW, MH } from './mat_maps.js'; // size of a layer of uMapArr
import { furnish } from './glsl/house.glsl.js'; import { houseOf } from '../core/house.js';
import { loadPlan } from '../nav/plan.js';
import { helper } from '../core/native.js';
import { direct, lean, tight } from '../core/quality.js'; import { PIECE, flow } from '../core/brake.js';
import { free } from '../core/unpack.js';

const LV = 12, OW = 32, CW = 512, CH = 320; // ceiling map: 80 x 50 m, 0.156 m per texel, larger houses larger texels (house.fit)
const SKIP = tight ? 1 : 0; // phones with little room: the finest level of the lamp maps stays off the graphics card (3 instead of 10 MB)
const half = THREE.DataUtils.toHalfFloat, area = p => { let s = 0; for (let i = 0; i < p.length; i++) { const a = p[i], b = p[(i + 1) % p.length]; s += a[0] * b[1] - b[0] * a[1]; } return s / 2; };
export const inPoly = (p, x, y) => { let c = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) { const a = p[i], b = p[j]; if ((a[1] > y) !== (b[1] > y) && x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]) c = !c; } return c; };
/** Rooms on a roof (stair and lift houses, plant rooms) are what its plan calls neither terrace nor open air, and the shafts of the lifts that stop there. -> (x, y): in one of them, or in a wall between two; at(x, y): the number of the room or -1; open(x, y): in the open air; list: the outlines of the rooms, box: [x0, x1, y0, y1] of each */
export function housed(plan) {
  const air = r => !!r.open_air || r.kind === 'terrace', all = (plan?.rooms || []).filter(r => r.poly?.length > 2), list = [...all.filter(r => !air(r) && r.kind !== 'shaft').map(r => r.poly), ...(plan?.elevators || []).filter(e => e.shaft?.length > 2 && !e.overrun).map(e => e.shaft)], airs = all.filter(air).map(r => r.poly), box = list.map(p => [0, 1].flatMap(k => [Math.min(...p.map(q => q[k])), Math.max(...p.map(q => q[k]))]));
  const at = (x, y) => list.findIndex((p, i) => x > box[i][0] && x < box[i][1] && y > box[i][2] && y < box[i][3] && inPoly(p, x, y)), room = (x, y) => at(x, y) >= 0, W = .3; // half the thickness of a wall and a little more
  return Object.assign((x, y) => room(x, y) || room(x - W, y) && room(x + W, y) || room(x, y - W) && room(x, y + W), { at, list, box, open: (x, y) => !room(x, y) && (airs.some(p => inPoly(p, x, y)) || plan.outline?.length > 2 && !inPoly(plan.outline, x, y)) });
}
const segs = p => p.map((a, i) => [a, p[(i + 1) % p.length]]), len = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]), ccw = p => (area(p) > 0 ? p : [...p].reverse());

/** test (x, y) -> behind the glass line of an outline, which runs `line` metres inside of it. Asked for every vertex of every file: a table of cells of 25 cm knows the answer (0 no, 1 yes) or the only edge that is near (3 + its number), the
 *  whole outline is looked at around its corners only (2). Without the table (`exact`) the answers are the same */
export function behindGlass(p, exact = false, line = .157) {
  const m = p.length, n = m * 5, E = new Float64Array(n), S = 4, R = Math.SQRT1_2 / S + line + 1e-3, turn = Math.sign(area(p)); p.forEach((a, i) => { const b = p[(i + 1) % m], dx = b[0] - a[0], dy = b[1] - a[1]; E.set([a[0], a[1], dx, dy, 1 / (dx * dx + dy * dy || 1e-9)], i * 5); });
  const cut = (x, y) => { let c = false; for (let o = 0; o < n; o += 5) { const ay = E[o + 1], dy = E[o + 3]; if ((ay > y) !== (ay + dy > y) && x < E[o + 2] * (y - ay) / dy + E[o]) c = !c; } return c; }, off = (o, x, y) => { const wx = x - E[o], wy = y - E[o + 1], t = Math.min(1, Math.max(0, (wx * E[o + 2] + wy * E[o + 3]) * E[o + 4])), ex = wx - t * E[o + 2], ey = wy - t * E[o + 3]; return ex * ex + ey * ey; };
  const whole = (x, y) => { if (!cut(x, y)) return false; for (let o = 0; o < n; o += 5) if (off(o, x, y) < line * line) return false; return true; }; if (exact || m > 250) return whole;
  const [x0, y0, x1, y1] = [0, 1].map(c => Math.min(...p.map(q => q[c])) - 1).concat([0, 1].map(c => Math.max(...p.map(q => q[c])) + 1)), W = Math.ceil((x1 - x0) * S), H = Math.ceil((y1 - y0) * S), T = new Uint8Array(W * H).fill(255), at = i => (i + .5) / S;
  for (let e = 0; e < m; e++) { const o = e * 5, [i0, i1] = [E[o], E[o] + E[o + 2]].sort((a, b) => a - b).map(v => (v - x0) * S), [j0, j1] = [E[o + 1], E[o + 1] + E[o + 3]].sort((a, b) => a - b).map(v => (v - y0) * S), r = R * S; for (let j = Math.floor(j0 - r); j <= j1 + r; j++) for (let i = Math.floor(i0 - r); i <= i1 + r; i++) if (off(o, x0 + at(i), y0 + at(j)) < R * R) T[j * W + i] = T[j * W + i] === 255 ? 3 + e : 2; }
  for (let k = 0, last = -1; k < T.length; k++) if (T[k] !== 255) last = -1; else { if (last < 0 || k % W === 0) last = +cut(x0 + at(k % W), y0 + at(Math.floor(k / W))); T[k] = last; }
  return (x, y) => {
    const i = Math.floor((x - x0) * S), j = Math.floor((y - y0) * S); if (!(i >= 0 && j >= 0 && i < W && j < H)) return false; const c = T[j * W + i]; if (c < 2) return c === 1; if (c === 2) return whole(x, y);
    const o = (c - 3) * 5; return (E[o + 2] * (y - E[o + 1]) - E[o + 3] * (x - E[o])) * turn > 0 && off(o, x, y) >= line * line;
  };
}
/** closed outline without the piers, posts and niches smaller than `tol` metres (Douglas-Peucker) */
export function simplify(p, tol) {
  const n = p.length, far = p.reduce((m, q, i) => (len(p[0], q) > len(p[0], p[m]) ? i : m), 0), off = (q, a, b) => { const dx = b[0] - a[0], dy = b[1] - a[1], t = Math.min(1, Math.max(0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / (dx * dx + dy * dy || 1e-9))); return Math.hypot(q[0] - a[0] - t * dx, q[1] - a[1] - t * dy); };
  const run = (i, j) => { let w = tol, k = -1; for (let q = i + 1; q < j; q++) { const d = off(p[q % n], p[i % n], p[j % n]); if (d > w) { w = d; k = q; } } return k < 0 ? [p[i % n]] : [...run(i, k), ...run(k, j)]; }; return far ? [...run(0, far), ...run(far, n)] : p;
}

/** the table of outlines has room for 36 corners: one with more loses those that matter least */
export const few = (o, most = 36) => { let s = o; for (let t = .02; s.length > most; t *= 1.4) s = simplify(o, t); return s; };

/** Walls seen from above: how far it is to the next opaque one, for the lamps in a mirror (clearWay() in uber_light.glsl.js). One plan per tile: the ground floor with 15 cm, the parts between the offices of the next
 *  six plans with 25 cm per cell (light.core of building.json, else where the lobbies and corridors are; larger cells where that does not fit). A byte is 1/32 m less than 8 m: 255 = in a wall, 0 = 8 m and more.
 *  xf, one per storey, storeys with the same plan share theirs: uv = xz of the storey * xy + zw, zeros: none. Glass and what is lower than 2.2 m is no wall, doors are shut */
export function wallMap(plans, house) {
  const px = new Uint8Array(MW * MH), xf = Array.from({ length: LV }, () => [0, 0, 0, 0]), done = new Map(), first = Math.max(house.at.ground, 0); let next = 1;
  for (const { i: at, plan } of [...house.levels].sort((a, b) => (b.i === first) - (a.i === first))) {
    const p = plans[at]; if (!house.closed(at) || at >= LV || !p?.walls?.length || !(p.outline?.length > 2)) continue; if (done.has(plan)) { xf[at] = done.get(plan); continue; } const i = at === first ? 0 : next++; if (i > 6) continue;
    const w = i ? 200 : 512, h = i ? 116 : 296, tx = !i ? 0 : i < 5 ? 512 : (i - 5) * 200, ty = !i ? 0 : i < 5 ? (i - 1) * 116 : 320, box = i ? core(p, house) : null, { x: X, y: Y, cell: c } = i ? { x: box[0], y: box[1], cell: Math.max(.25, (box[2] - box[0]) / w, (box[3] - box[1]) / h) } : house.fit({ x: -2, y: -2, cell: .15, w, h });
    const d = new Float32Array(w * h), far = 8 / c + 1;
    /** cells between the edges of a polygon */
    const fill = (poly, v) => { const y1 = Math.min(h - 1, Math.floor((Math.max(...poly.map(q => q[1])) - Y) / c)); for (let j = Math.max(1, Math.floor((Math.min(...poly.map(q => q[1])) - Y) / c)); j < y1 + 1 && j < h - 1; j++) { const y = Y + (j + .5) * c, cut = []; for (const [a, b] of segs(poly)) if ((a[1] > y) !== (b[1] > y)) cut.push(((b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0] - X) / c - .5); cut.sort((a, b) => a - b); for (let k = 0; k + 1 < cut.length; k += 2) d.fill(v, j * w + Math.max(1, Math.ceil(cut[k])), j * w + Math.min(w - 1, Math.ceil(cut[k + 1]))); } };
    const line = (a, b, t) => { const r = Math.max(t / 2, c * .51), dx = b[0] - a[0], dy = b[1] - a[1], L2 = dx * dx + dy * dy || 1e-9, i0 = Math.max(0, Math.floor((Math.min(a[0], b[0]) - r - X) / c)), i1 = Math.min(w - 1, Math.floor((Math.max(a[0], b[0]) + r - X) / c)), j0 = Math.max(0, Math.floor((Math.min(a[1], b[1]) - r - Y) / c)), j1 = Math.min(h - 1, Math.floor((Math.max(a[1], b[1]) + r - Y) / c));
      for (let j = j0; j <= j1; j++) for (let x = i0; x <= i1; x++) { const qx = X + (x + .5) * c - a[0], qy = Y + (j + .5) * c - a[1], s = Math.min(1, Math.max(0, (qx * dx + qy * dy) / L2)), ex = qx - s * dx, ey = qy - s * dy; if (ex * ex + ey * ey <= r * r) d[j * w + x] = 0; } };
    fill(p.outline, far); // outside: solid, like the rim of the tile
    for (const q of p.walls) if (q.kind !== 'partition_glass' && q.kind !== 'parapet' && !(q.h < 2.2)) line(q.a, q.b, q.t || .1);
    for (const q of p.solids || []) if (q.poly) { fill(q.poly, 0); for (const [a, b] of segs(q.poly)) line(a, b, 0); } else if (q.r) line(q.c, q.c, 2 * q.r);
    const A = .9239, B = 1.3066; // steps to the side and across the corner: at most 8 % too short, never too long
    for (let y = 1; y < h - 1; y++) for (let k = y * w + 1, e = k + w - 2; k < e; k++) { let m = d[k]; if (m === 0) continue; const a = d[k - 1] + A, b = d[k - w] + A, q = d[k - w - 1] + B, r = d[k - w + 1] + B; if (a < m) m = a; if (b < m) m = b; if (q < m) m = q; if (r < m) m = r; d[k] = m; }
    for (let y = h - 2; y > 0; y--) for (let k = y * w + w - 2, e = k - w + 2; k > e; k--) { let m = d[k]; if (m === 0) continue; const a = d[k + 1] + A, b = d[k + w] + A, q = d[k + w + 1] + B, r = d[k + w - 1] + B; if (a < m) m = a; if (b < m) m = b; if (q < m) m = q; if (r < m) m = r; d[k] = m; }
    for (let y = 0, k = 0, g = c * 32; y < h; y++) for (let o = (ty + y) * MW + tx, e = o + w; o < e; o++, k++) { const m = (d[k] - .5) * g; px[o] = m <= 0 ? 255 : m >= 255 ? 0 : 255.5 - m; }
    done.set(plan, xf[at] = [1 / (c * MW), -1 / (c * MH), (tx - X / c) / MW, (ty - Y / c) / MH]);
  }
  return { px, xf };
}
/** box of what lies between the offices of a storey */
function core(p, house) { const q = house.facts.light?.core, r = (p.rooms || []).filter(r => /lobby|corridor/.test(r.kind) && r.poly?.length > 2).flatMap(r => r.poly), o = r.length ? r : p.outline; return q || [0, 1].map(c => Math.min(...o.map(v => v[c])) - .5).concat([0, 1].map(c => Math.max(...o.map(v => v[c])) + .5)); }
/** which office lies behind the facade, in runs along the outline of a storey: [metres from its first corner, office, 0 = another room of the plan or nobody's]. Partitions, piers and corners go half and half to their neighbours */
export function behindFacade(o, list, rooms = []) {
  const turn = Math.sign(area(o)), raw = [], out = []; let S = 0, last = null, end = 0;
  for (const [a, b] of segs(o)) {
    const L = len(a, b), n = Math.ceil(L * 4), dx = (b[0] - a[0]) / L, dy = (b[1] - a[1]) / L; let s0 = 0, k0 = -1;
    const at = s => { let hit = null; for (const d of [.3, .6, 1, 1.4]) { const x = a[0] + dx * s - dy * turn * d, y = a[1] + dy * s + dx * turn * d; hit = last && inPoly(last.poly, x, y) ? last : list.find(q => inPoly(q.poly, x, y)); if (hit) break; if (rooms.some(q => inPoly(q.poly, x, y))) return -1; } if (hit) last = hit; return hit ? hit.index : 0; };
    for (let i = 0; i < n; i++) { const s = (i + .5) / n * L, k = at(s); if (k !== k0) { let p = s0, q = i ? s : 0; while (q - p > .01) { const m = (p + q) / 2; if (at(m) === k0) p = m; else q = m; } raw.push([S + q, S + L, k]); if (raw.length > 1) raw.at(-2)[1] = S + q; k0 = k; } s0 = s; }
    S += L;
  }
  for (const [s, e, k] of raw) { if (k < 1 && e - s < (k ? .9 : 2.5)) continue; const r = Math.max(k, 0); if (out.at(-1)?.[1] !== r) out.push([out.length ? (end + s) / 2 : 0, r]); end = e; }
  return out;
}
/** a rectangle [x0, y0, x1, y1] inside an outline, everything in it at least a metre from the facade: the largest one of squares of 2 m */
export function deepInside(o) {
  const C = 2, E = segs(o), xs = o.map(p => p[0]), ys = o.map(p => p[1]), x0 = Math.min(...xs), y0 = Math.min(...ys), W = Math.ceil((Math.max(...xs) - x0) / C), H = Math.ceil((Math.max(...ys) - y0) / C), h = new Uint8Array(W); let best = [0, 0, 0, 0], A = 0;
  const near = (x, y, [a, b]) => { const dx = b[0] - a[0], dy = b[1] - a[1], t = Math.min(1, Math.max(0, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy || 1e-9))); return Math.hypot(x - a[0] - t * dx, y - a[1] - t * dy) < 1 + C * Math.SQRT1_2; };
  for (let j = 0; j < H; j++) {
    for (let i = 0; i < W; i++) { const x = x0 + (i + .5) * C, y = y0 + (j + .5) * C; h[i] = inPoly(o, x, y) && !E.some(e => near(x, y, e)) ? h[i] + 1 : 0; }
    for (let i = 0; i < W; i++) for (let k = i, m = h[i]; k >= 0 && m; k--) { m = Math.min(m, h[k]); if (m * (i - k + 1) > A) { A = m * (i - k + 1); best = [x0 + k * C, y0 + (j + 1 - m) * C, x0 + (i + 1) * C, y0 + (j + 1) * C]; } }
  }
  return best;
}

/** shared exponent RGB9E5 (filterable, 4 bytes, no float extension needed) */
function rgb9e5(r, g, b) { const M = Math.max(r, g, b); if (!(M > 1e-6)) return 0; let e = Math.max(-16, Math.floor(Math.log2(M))) + 1 + 15, d = 2 ** (e - 24); if (Math.floor(M / d + .5) === 512) { d *= 2; e++; } return ((e << 27) | (Math.floor(b / d + .5) << 18) | (Math.floor(g / d + .5) << 9) | Math.floor(r / d + .5)) >>> 0; }

export function createLight(ctx, U, rows, maps_, store) {
  const house = houseOf(ctx), { x: CX0, y: CY0, cell: CT } = house.fit({ x: -4, y: -4, cell: 80 / CW, w: CW, h: CH }), box = house.extent.box, OUTLINE = [[box[0], box[1]], [box[2], box[1]], [box[2], box[3]], [box[0], box[3]]]; // storeys without a plan: all of the box
  const { renderer, assets } = ctx, gl = renderer.getContext(), nOff = rows, levels = house.levels, plans = [], outlines = Array.from({ length: LV }, () => OUTLINE), usual = behindGlass(OUTLINE), tests = outlines.map(() => usual); furnish(house);
  const off = store || new Float32Array(OW * (nOff + LV) * 4), offTex = new THREE.DataTexture(off, OW, nOff + LV, THREE.RGBAFormat, THREE.FloatType); U.uOffData.value = offTex; U.uWallXf = { value: Array.from({ length: LV }, () => new THREE.Vector4()) };
  const rooms = Array.from({ length: nOff + LV }, () => null);
  // ---------- lamps: colour and level come from the rows of the material table, nothing here has numbers of its own
  const lampRow = id => { const e = ctx.matDefs?.[id]?.emit; return new THREE.Color(e?.color || '#000000').multiplyScalar(e?.knits || 0).toArray(); }, roomRgb = lampRow('lamp_office').map((v, i, a) => (a[i] || 1) / (Math.max(...a) || 1));
  /** painted copy of the facade in mirrors: share of the lamp's luminance that a lit window, a shop front (both measured in the frame, behind the glass) and a light line show on average */
  U.uFacLamp = { value: [['lamp_office', .0035], ['lamp_retail', .0085], ['led_white', 1], ['sign_white', 0]].map(([id, k]) => new THREE.Vector3(...lampRow(id)).multiplyScalar(k)) };
  /** every tenant bought other lamps: 3000 to 4100 K in the evening, half of them below 3450 K, neighbours differ; by day all of them are set cooler, 3500 to 4000 K. In the evening they have the touch of green of real LEDs (6 %), without it lit rooms look pink from the street. [kilokelvin, colour against #ffd1a8 at equal luminance] */
  const KELVIN = [[3, 1.221, .925, .54], [3.4, 1.106, .966, .757], [3.7, 1.035, .989, .913], [4.1, .958, 1.013, 1.115]]; let noon = -1;
  for (let r = 0; r < nOff; r++) { off.set([1, 1, 1, 4], (r * OW + 12) * 4); off[(r * OW + 10) * 4 + 3] = 1; }
  /** day: 0 evening … 1 day */
  function tints(day) {
    if (Math.abs(day - noon) < .01) return; noon = day;
    for (const o of ctx.offices || []) {
      if (!(o.index > 0 && o.index < nOff) || house.role(o.level) === 'ground') continue; const u = ((o.index * .6180339887 + .37) % 1) ** 1.3, t = 3 + .5 * day + (1.1 - .6 * day) * u, i = t < 3.4 ? 0 : t < 3.7 ? 1 : 2, a = KELVIN[i], b = KELVIN[i + 1], k = (t - a[0]) / (b[0] - a[0]), q = (o.index * OW + 12) * 4, leaf = .06 * (1 - day), even = 1 / (1 + .655 * leaf);
      for (let c = 0; c < 3; c++) off[q + c] = (a[c + 1] + (b[c + 1] - a[c + 1]) * k) * (c === 1 ? 1 + leaf : 1) * even; off[q + 3] = t;
    }
  }
  tints(0);
  U.uCeilXf.value.set(1 / (CW * CT), -1 / (CH * CT), -CX0 / (CW * CT), -CY0 / (CH * CT)); U.uCeilTexel.value = CT * (1 + SKIP); // v = (y_B - CY0) / 50 m, y_B = -Z

  // ---------- rooms: which glazing does an office (or the common area of a level) see
  function windowsOf(poly, facade, H) {
    const out = [];
    for (const [a, b] of segs(ccw(poly))) {
      const L = len(a, b); if (L < .6) continue; const d = [(b[0] - a[0]) / L, (b[1] - a[1]) / L];
      for (const f of facade) { if (f.shut) continue;
        const FL = len(f.a, f.b); if (!(FL > .01)) continue; const fd = [(f.b[0] - f.a[0]) / FL, (f.b[1] - f.a[1]) / FL]; if (Math.abs(d[0] * fd[1] - d[1] * fd[0]) > .09) continue;
        const mx = (a[0] + b[0]) / 2 - f.a[0], my = (a[1] + b[1]) / 2 - f.a[1]; if (Math.abs(mx * fd[1] - my * fd[0]) > .75) continue;
        const t = q => (q[0] - f.a[0]) * fd[0] + (q[1] - f.a[1]) * fd[1], s0 = Math.max(0, Math.min(t(a), t(b))), s1 = Math.min(FL, Math.max(t(a), t(b))); if (s1 - s0 < .4) continue;
        let sill = .05, head = Math.min(H, H > house.ceiling + 1 ? house.edge - .5 : house.ceiling), share = .92;
        if (f.kind === 'punched' && f.windows?.length) { const w = f.windows.filter(w => w.s1 > s0 && w.s0 < s1); if (!w.length) continue; sill = Math.min(...w.map(w => w.sill)); head = Math.max(...w.map(w => w.head)); share = w.reduce((s, w) => s + (Math.min(w.s1, s1) - Math.max(w.s0, s0)) * (w.head - w.sill), 0) / ((s1 - s0) * (head - sill)); }
        const p = s => [f.a[0] + fd[0] * s, f.a[1] + fd[1] * s], same = d[0] * fd[0] + d[1] * fd[1] > 0; out.push({ a: p(same ? s0 : s1), b: p(same ? s1 : s0), sill, head: Math.max(head, sill + .3), share: Math.min(1, share), L: s1 - s0 }); break;
      }
    }
    for (let i = 0; i < out.length; i++) for (let j = i + 1; j < out.length; j++) { // merge collinear neighbours, keep the four largest
      const A = out[i], B = out[j], ab = len(A.b, B.a) < .8; if (!ab && len(B.b, A.a) >= .8) continue; const dot = ((A.b[0] - A.a[0]) * (B.b[0] - B.a[0]) + (A.b[1] - A.a[1]) * (B.b[1] - B.a[1])) / (len(A.a, A.b) * len(B.a, B.b)); if (dot < .996) continue;
      out[i] = { ...A, a: ab ? A.a : B.a, b: ab ? B.b : A.b, L: A.L + B.L, share: (A.share * A.L + B.share * B.L) / (A.L + B.L) }; out.splice(j, 1); j = i; }
    return out.sort((p, q) => q.L * (q.head - q.sill) * q.share - p.L * (p.head - p.sill) * p.share).slice(0, 4);
  }
  function setRoom(row, poly, level, facade, H, open = 1) {
    const w = windowsOf(poly, facade, H), o = row * OW * 4, xs = poly.map(p => p[0]), ys = poly.map(p => p[1]); off.fill(0, o, o + 40); off.set([w.length, H, level, open], o);
    w.forEach((q, i) => { off.set([...q.a, ...q.b], o + 4 + i * 4); off.set([q.sill, q.head, q.share, 0], o + 20 + i * 4); }); off.set([Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)], o + 36);
    rooms[row] = { poly, level, H, area: Math.abs(area(poly)), wall: segs(poly).reduce((s, [a, b]) => s + len(a, b), 0) * H, windows: w.map(q => { const L = len(q.a, q.b); return { n: [(q.b[1] - q.a[1]) / L, -(q.b[0] - q.a[0]) / L], A: L * (q.head - q.sill) * q.share * open }; }), lamp: rooms[row]?.lamp ?? .42, rgb: rooms[row]?.rgb ?? roomRgb };
  }
  const curtain = p => segs(ccw(p)).map(([a, b]) => ({ a, b, kind: 'curtain' })), height = l => l.clear; // tall ground floor: ceiling below slab + ducts
  const boxes = {};
  function buildRooms() {
    levels.forEach((l, i) => { const p = plans[i], o = outlines[i] = p?.outline?.length > 2 ? p.outline : OUTLINE; const top = l.role === 'roof'; tests[i] = top ? housed(p) : behindGlass(o, false, G.uHouseBay.value.w); setRoom(nOff + i, o, i, top ? [] /* nobody knows the windows of its rooms: their light is in the baked maps */ : p?.facade?.length ? p.facade : curtain(o), height(l), p ? .3 : .55); const k = (nOff + i) * OW * 4 + 48, e = few(o), n = e.length; off[k] = n; for (let j = 0; j < n; j++) off.set(e[j], k + 4 + j * 2); // common areas: the glazing of the whole floor, mostly hidden behind the offices
      const at = k + 4 + (n + 1 >> 1) * 4, end = (nOff + i + 1) * OW * 4, mine = i !== house.at.ground ? (ctx.offices || []).filter(q => q.level === l.id && q.index > 0 && q.index < 256 && q.poly?.length > 2) : [], room = end - at - 4, more = mine.length && room > 0 ? behindFacade(o, mine, (p?.rooms || []).filter(q => q.kind !== 'office' && q.poly?.length > 2)) : [], runs = more.length > room ? behindFacade(o, mine).slice(0, room) : more /* too many for the table: small rooms go to their neighbours */; off[k + 1] = runs.length; if (end > at) off.fill(1e9, at, end); if (runs.length) { off.set(boxes[o.join()] ??= deepInside(o), at); runs.forEach(([s, q], j) => { off[at + 4 + j] = Math.round(s * 100) * 256 + q; }); } });
    for (const o of ctx.offices || []) { const i = levels.findIndex(l => l.id === o.level); if (o.index > 0 && o.index < nOff && i >= 0 && o.poly?.length > 2) setRoom(o.index, o.poly, i, plans[i]?.facade?.length ? plans[i].facade : curtain(outlines[i]), height(levels[i])); }
    { let bad = 0; for (let i = 0; i < off.length; i++) if (!Number.isFinite(off[i])) { off[i] = 0; bad++; } if (bad) ctx.report?.('light of the rooms', new Error(`${bad} broken numbers in the table of rooms`)); } // one of them makes the whole room white, and its walls take the picture with them
    offTex.needsUpdate = true; dirty = true;
  }
  let dirty = true, sig = ''; const axis = ['x', 'y', 'z'];
  const sh = (x, y, z, c) => { const S = G.uSkySH.value, k = axis[c]; return Math.max(0, S[0][k] + S[1][k] * y + S[2][k] * z + S[3][k] * x + S[4][k] * x * y + S[5][k] * y * z + S[6][k] * (3 * z * z - 1) + S[7][k] * x * z + S[8][k] * (x * x - y * y)); };
  /** Phones: what follows the light outside, the dimmers of the lamps among it, stands in three columns of the table, texels 10 to 12. Only they go to the graphics card (50 kB), not all of the table (250) for every step of the hour; if it is on its
   *  way as a whole, not even they */
  let wait = 0, part = null, late = false /* a dimmer was moved */; function sendRooms() {
    late = false; const t = direct ? G.uMatTex.value : null, p = t && renderer.properties.get(t), h = 4 * (nOff + LV); if (!p?.__webglTexture || !store) { offTex.needsUpdate = true; return; } if (p.__version !== t.version) return;
    part ??= new Float32Array(h * 12); for (let y = 0; y < h; y++) for (let i = 0, o = y * OW + 8; i < 12; i++) part[y * 12 + i] = off[o + i]; const S = renderer.state;
    S.activeTexture(gl.TEXTURE0); S.bindTexture(gl.TEXTURE_2D, p.__webglTexture); S.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); S.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); S.pixelStorei(gl.UNPACK_ALIGNMENT, 4);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 2, (off.byteOffset - t.image.data.byteOffset) / (OW * 4), 3, h, gl.RGBA, gl.FLOAT, part);
  }
  /** average inter-reflection per room; recomputed only when the light outside or the lamps change, on phones in every third picture while the hour is dragged: nobody sees that in a room behind glass */
  function bounce() {
    if (direct && ctx.sun?.moving && ++wait < 3) return; wait = 0; const s = G.uSunE.value, d = G.uSunDir.value, z = G.uSkyZen.value, key = `${s.x.toFixed(4)},${s.z.toFixed(4)},${d.x.toFixed(4)},${d.y.toFixed(4)},${z.x.toExponential(3)}`; if (key !== sig) { sig = key; dirty = true; } if (!dirty) return; dirty = false; tints(Math.min(1, Math.max(0, Math.log10(Math.max(ctx.sun?.lux || 0, 1)) - 3))); // from sunset to a sun 7 degrees high
    const g = U.uGlassT.value, rho = .56, T3 = [g.x, g.y, g.z], S3 = [s.x, s.y, s.z];
    for (let r = 0; r < rooms.length; r++) {
      const m = rooms[r]; if (!m) continue; const k = rho / ((2 * m.area + m.wall) * (1 - rho)), o = r * OW * 4 + 40;
      for (let c = 0; c < 3; c++) { let f = 0; for (const w of m.windows) f += w.A * T3[c] * (sh(w.n[0], 0, -w.n[1], c) + S3[c] * Math.max(0, w.n[0] * d.x - w.n[1] * d.z) * .7); off[o + c] = Math.min(60, f * k); off[o + 4 + c] = m.lamp * m.rgb[c] * m.area * k * 1.15; }
      off[o + 7] = m.lamp;
    }
    sendRooms();
  }

  // ---------- ceiling lamp maps: emitted radiance seen from below, one layer per level. Drawn, packed and added up per room on the thread of core/worker.js (engine/crates/status-core/src/ceil.rs, `far`), or
  // here with the same result where that does not run
  const maps = Array.from({ length: LV }, () => null), ceilExt = new THREE.ExternalTexture(null), ceilDirty = new Set(); let ceilGL = null; ceilExt.isDataArrayTexture = true; U.uCeil.value = ceilExt;
  let far = null, timer = 0, rounds = 0; const out_ = new Set(), back = new Map();
  /** something new for a level goes to the thread in a moment, together with what else comes */
  function tell(level, what) { const m = maps[level] ??= { todo: [] }, last = m.todo.at(-1); if (what.lamps && last?.lamps) last.lamps.push(...what.lamps); else m.todo.push(what); ceilDirty.add(level); timer ||= setTimeout(send); }
  function send() {
    clearTimeout(timer); timer = 0;
    for (const l of ceilDirty) {
      if (out_.has(l)) continue; ceilDirty.delete(l); out_.add(l); const rows = rooms.flatMap((m, r) => (m?.level === l ? [r] : [])), todo = maps[l].todo; maps[l].todo = [];
      const go = () => far.call('ceiling', { level: l, place: [CX0, CY0, CT], todo, polys: rows.map(r => Float64Array.from(rooms[r].poly.flat())) }).then(({ out }) => back.set(l, { ...out, rows }), e => ctx.report?.('lamp maps', e)).finally(() => { out_.delete(l); if (ceilDirty.has(l)) timer ||= setTimeout(send); }); if (assets.track) assets.track(`ceiling#${rounds++}`, go); else go();
    }
  }
  /** pos: triangle soup in level-local three.js coordinates, rgb: emitted radiance in knits; only faces that look down count */
  function addCeiling(level, pos, index, rgb) {
    if (!(level >= 0 && level < LV)) return; if (far) { tell(level, { points: pos, index, rgb }); return; } const m = maps[level] ??= { acc: new Float32Array(CW * CH * 3), hSum: 0, wSum: 0 }, v = new THREE.Vector3(), t = [0, 0, 0].map(() => new THREE.Vector3()), n = index ? index.length : pos.length / 3, ab = new THREE.Vector3(), ac = new THREE.Vector3();
    for (let i = 0; i < n; i += 3) {
      for (let k = 0; k < 3; k++) { const q = (index ? index[i + k] : i + k) * 3; t[k].set(pos[q], pos[q + 1], pos[q + 2]); }
      ab.subVectors(t[1], t[0]); ac.subVectors(t[2], t[0]); v.crossVectors(ab, ac); const A = v.length() * .5; if (A < 1e-7) continue; const down = -v.y / (2 * A); if (down < .15) continue;
      const g = Math.min(28, Math.max(1, Math.ceil(Math.sqrt(A / (CT * CT * .06))))), w = A * down / (CT * CT) / (g * g); // stratified points on the triangle
      for (let a = 0; a < g; a++) for (let b = 0; b < g; b++) { const r1 = Math.sqrt((a + .5) / g), r2 = (b + .5) / g, x = t[0].x + ab.x * r1 * (1 - r2) + ac.x * r1 * r2, z = t[0].z + ab.z * r1 * (1 - r2) + ac.z * r1 * r2, i0 = Math.floor((x - CX0) / CT), j0 = Math.floor((-z - CY0) / CT); if (i0 < 0 || j0 < 0 || i0 >= CW || j0 >= CH) continue; const o = (j0 * CW + i0) * 3; for (let c = 0; c < 3; c++) m.acc[o + c] += rgb[c] * w; }
      m.hSum += t[0].y * A; m.wSum += A;
    }
    ceilDirty.add(level);
  }
  /** single luminaire (pendant, floor lamp …) at plan position x, y: rgb = downward flux / pi (knits m²), negative removes it again */
  function addLamp(level, x, y, h, rgb) {
    if (!(level >= 0 && level < LV)) return; if (far) { tell(level, { lamps: [x, y, h, ...rgb] }); return; } const m = maps[level] ??= { acc: new Float32Array(CW * CH * 3), hSum: 0, wSum: 0 }, u = (x - CX0) / CT - .5, v = (y - CY0) / CT - .5, i0 = Math.floor(u), j0 = Math.floor(v), w = 1 / (CT * CT), a = Math.abs(rgb[0]) + Math.abs(rgb[1]) + Math.abs(rgb[2]), sg = Math.sign(rgb[0] + rgb[1] + rgb[2]);
    for (let j = -1; j <= 2; j++) for (let i = -1; i <= 2; i++) { const X = i0 + i, Y = j0 + j; if (X < 0 || Y < 0 || X >= CW || Y >= CH) continue; const k = Math.max(0, 1 - Math.abs(X - u) / 2) * Math.max(0, 1 - Math.abs(Y - v) / 2) / 4; for (let c = 0; c < 3; c++) { const o = (Y * CW + X) * 3 + c; m.acc[o] = Math.max(0, m.acc[o] + rgb[c] * w * k); } }
    m.hSum = Math.max(0, m.hSum + h * a * sg); m.wSum = Math.max(1e-6, m.wSum + a * sg); ceilDirty.add(level);
  }
  /** phones, while the model is on show: the lamps of a storey are 1.7 MB with all levels. They go over in pieces, as many per picture as core/brake.js lets through */
  let busy = false; async function trickle(T, lv, shine) {
    while (back.size) {
      const [l, { px, H, sums, rows }] = back.entries().next().value; back.delete(l);
      for (let i = 0, w = CW, h = CH, o = 0; i < lv; i++) {
        if (i >= SKIP) for (let y = 0, step = Math.max(1, Math.floor(PIECE / w / 4)); y < h; y += step) { const n = Math.min(step, h - y), t = flow.room(n * w * 4); if (t) await t; const S = renderer.state; S.activeTexture(gl.TEXTURE0); S.bindTexture(T, ceilGL); S.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); S.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); S.pixelStorei(gl.UNPACK_ALIGNMENT, 4); gl.texSubImage3D(T, i - SKIP, 0, y, l, w, n, 1, gl.RGB, gl.UNSIGNED_INT_5_9_9_9_REV, px.subarray(o + y * w, o + (y + n) * w)); }
        o += w * h; w = Math.max(1, w >> 1); h = Math.max(1, h >> 1); }
      shine(l, H, (m, r) => sums[rows.indexOf(r)]); if (lean) free(px.buffer); offTex.needsUpdate = true; dirty = true; }
  }
  function uploadCeilings() {
    if (far && ceilDirty.size) send(); if (far ? !back.size : !ceilDirty.size) return; const T = gl.TEXTURE_2D_ARRAY, S = renderer.state, lv = Math.floor(Math.log2(CW)) + 1; S.activeTexture(gl.TEXTURE0);
    if (!ceilGL) { ceilGL = gl.createTexture(); S.bindTexture(T, ceilGL); gl.texStorage3D(T, lv - SKIP, gl.RGB9_E5, CW >> SKIP, CH >> SKIP, LV); gl.texParameteri(T, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(T, gl.TEXTURE_MAG_FILTER, gl.LINEAR); gl.texParameteri(T, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(T, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE); const af = renderer.extensions.get('EXT_texture_filter_anisotropic'); if (af) gl.texParameterf(T, af.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(lean ? 8 : 16, renderer.capabilities.getMaxAnisotropy())); ceilExt.sourceTexture = ceilGL; } else S.bindTexture(T, ceilGL);
    renderer.state.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); renderer.state.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); renderer.state.pixelStorei(gl.UNPACK_ALIGNMENT, 4);
    /** the level shines: sum(m, r) = light of its lamps in a room, H = their mean height */
    const shine = (l, H, sum) => { U.uCeilOn.value[l] = 1; for (let r = 0; r < rooms.length; r++) { const m = rooms[r]; if (!m || m.level !== l) continue; const s = sum(m, r); if (!s) continue; const L = Math.max(...s); if (L > 0) { m.lamp = Math.PI * L / m.area; m.rgb = s.map(v => v / L); } if (H > 1) off[r * OW * 4 + 1] = m.H = H; } };
    if (far && direct && flow.left !== Infinity) { if (!busy) { busy = true; trickle(T, lv, shine).finally(() => { busy = false; }); } return; }
    if (far) { let k = 0; for (const [l, { px, H, sums, rows }] of back) { if (++k > 2 && !ctx.deterministic) break; /* the rest in the next frames */ back.delete(l); for (let i = 0, w = CW, h = CH, o = 0; i < lv; i++) { if (i >= SKIP) gl.texSubImage3D(T, i - SKIP, 0, 0, l, w, h, 1, gl.RGB, gl.UNSIGNED_INT_5_9_9_9_REV, px.subarray(o, o + w * h)); o += w * h; w = Math.max(1, w >> 1); h = Math.max(1, h >> 1); } shine(l, H, (m, r) => sums[rows.indexOf(r)]); if (lean) free(px.buffer); /* .9 MB each, dozens while things arrive: not at some later clean-up */ } }
    else for (const l of ceilDirty) {
      const acc = maps[l].acc; let a = acc, w = CW, h = CH;
      for (let i = 0; i < lv; i++) {
        const px = new Uint32Array(w * h); for (let k = 0; k < w * h; k++) px[k] = rgb9e5(a[k * 3], a[k * 3 + 1], a[k * 3 + 2]); if (i >= SKIP) gl.texSubImage3D(T, i - SKIP, 0, 0, l, w, h, 1, gl.RGB, gl.UNSIGNED_INT_5_9_9_9_REV, px);
        const w2 = Math.max(1, w >> 1), h2 = Math.max(1, h >> 1), b = new Float32Array(w2 * h2 * 3); for (let y = 0; y < h2; y++) for (let x = 0; x < w2; x++) { const x0 = Math.min(w - 1, 2 * x), x1 = Math.min(w - 1, 2 * x + 1), y0 = Math.min(h - 1, 2 * y), y1 = Math.min(h - 1, 2 * y + 1); for (let c = 0; c < 3; c++) b[(y * w2 + x) * 3 + c] = (a[(y0 * w + x0) * 3 + c] + a[(y0 * w + x1) * 3 + c] + a[(y1 * w + x0) * 3 + c] + a[(y1 * w + x1) * 3 + c]) / 4; } a = b; w = w2; h = h2;
      }
      shine(l, maps[l].hSum / maps[l].wSum, m => {
        const s = [0, 0, 0], xs = m.poly.map(p => p[0]), ys = m.poly.map(p => p[1]), y1 = Math.max(...ys), x1 = Math.max(...xs);
        for (let y = Math.min(...ys); y < y1; y += CT) for (let x = Math.min(...xs); x < x1; x += CT) { const i = Math.floor((x - CX0) / CT), j = Math.floor((y - CY0) / CT); if (i < 0 || j < 0 || i >= CW || j >= CH) continue; const o = (j * CW + i) * 3; if (acc[o] > 0 && inPoly(m.poly, x, y)) for (let c = 0; c < 3; c++) s[c] += acc[o + c] * CT * CT; }
        return s;
      });
    }
    if (!far) ceilDirty.clear(); offTex.needsUpdate = true; dirty = true;
  }

  // ---------- outdoor lamp map (r street lamps, g shop-front spill, b facade LED, a sky visibility beside the building)
  const ON = 512, OS = 320, OX = house.extent.c[0] - OS / 2, OZ = -house.extent.c[1] - 2 - OS / 2, outTex = new THREE.DataTexture(new Uint16Array(ON * ON * 4), ON, ON, THREE.RGBAFormat, THREE.HalfFloatType); outTex.minFilter = outTex.magFilter = THREE.LinearFilter; U.uOutTex.value = outTex; U.uOutXf.value.set(1 / OS, 1 / OS, -OX / OS, -OZ / OS);
  let street = null, spill = null, led = null, vis = null, outDirty = false, outAt = 0 /* when the lamp map was last sent */;
  /** horizontal parts (x, z) of the light of the street lamps and of the shop fronts, in the units of street and spill: together with those, the direction it comes from. Phones with little room do without */
  const SIDE = 3; let from = null;
  /** the tables above. Phones give them back when no lamp has come or gone for some seconds (10 MB with the finished map, which is on the graphics card): the light of the building on its coarse grid and the list of the lamps stay, and tables() makes the
   *  same numbers of them again, lamp by lamp in the old order */
  let coarse_ = null; function tables(bare = false) {
    if (street) return; [street, spill, led, vis] = Array.from({ length: 4 }, () => new Float32Array(ON * ON)); vis.fill(1); from = tight ? null : Array.from({ length: 4 }, () => new Float32Array(ON * ON)); coarse_?.(); if (!bare) for (const p of posts.list) shed(p, 1);
  }
  const Q = Array.from({ length: 4 }, () => [0, 0, 0]);
  /** form factor of a vertical rectangle on a horizontal element at height 0; FF = that for elements facing x, y and up */
  const FF = [0, 0, 0];
  function quadFF(px, py, a, b, h0, h1) {
    const put = (i, x, y, z) => { const l = Math.hypot(x, y, z) || 1e-6; Q[i][0] = x / l; Q[i][1] = y / l; Q[i][2] = z / l; }; put(0, a[0] - px, a[1] - py, h0); put(1, b[0] - px, b[1] - py, h0); put(2, b[0] - px, b[1] - py, h1); put(3, a[0] - px, a[1] - py, h1);
    let s = 0, sx = 0, sy = 0; for (let i = 0; i < 4; i++) { const u = Q[i], v = Q[(i + 1) % 4], t = Math.acos(Math.min(1, Math.max(-1, u[0] * v[0] + u[1] * v[1] + u[2] * v[2]))), c = Math.sin(t); if (c > 1e-5) { const k = t / c; s += (u[0] * v[1] - u[1] * v[0]) * k; sx += (u[1] * v[2] - u[2] * v[1]) * k; sy += (u[2] * v[0] - u[0] * v[2]) * k; } } const k = (s < 0 ? -1 : 1) / (2 * Math.PI); FF[0] = sx * k; FF[1] = sy * k; return FF[2] = s * k;
  }
  /** the building as a simple prism: outline of the typical floor without the balcony niche, at most 12 corners */
  const mass = () => { const o = ccw(outlines[house.at.typical]); for (let t = 2.6; ; t += 1) { const s = simplify(o, t); if (s.length <= 12) return s; } };
  /** runs of the facade of a storey that lie on the edge a-b of its simplified outline: f, l its length, s where it begins on the edge, on: metres of it on the edge */
  const runsOn = ([a, b], list) => { const L = len(a, b), d = [(b[0] - a[0]) / L, (b[1] - a[1]) / L]; return (list || []).filter(f => !f.screen).map(f => ({ f, l: len(f.a, f.b), s: (f.a[0] - a[0]) * d[0] + (f.a[1] - a[1]) * d[1], off: Math.abs((f.a[0] - a[0]) * d[1] - (f.a[1] - a[1]) * d[0]), dot: ((f.b[0] - f.a[0]) * d[0] + (f.b[1] - f.a[1]) * d[1]) / len(f.a, f.b) })).filter(q => q.dot > .995 && q.off < 2.7).map(q => ({ ...q, on: Math.min(q.s + q.l, L) - Math.max(q.s, 0) })); }, most = q => q.filter(r => r.on > 0).sort((a, b) => b.on - a.on)[0];
  /** light lines of the facade (building.json, light.lines: { a, b (plan), z: [lower, upper edge] }); edges of the prism that they run along for more than half of their length */
  const lines = house.facts.light?.lines || [], bright = E => E.map(([a, b]) => { const L = len(a, b), off = v => Math.abs((v[0] - a[0]) * (b[1] - a[1]) - (v[1] - a[1]) * (b[0] - a[0])) / L; return lines.some(l => len(l.a, l.b) > L / 2 && off(l.a) < 1 && off(l.b) < 1); });
  /** edges of the ground floor whose shop windows light the paving: the facades of its plan that building.json names (light.fronts, ids), else all that are glazed */
  const shopFronts = () => { const p = plans[Math.max(house.at.ground, 0)], names = house.facts.light?.fronts, E = segs(simplify(ccw(outlines[Math.max(house.at.ground, 0)]), .5)); return p?.facade?.length ? E.filter(e => { const r = most(runsOn(e, p.facade)); return r && (names ? names.includes(r.f.id) : r.f.kind !== 'punched'); }) : E; };
  function buildOutdoor() {
    const O = mass(), E = segs(O), shine = bright(E), fronts = shopFronts(), n = 129, st = OS / (n - 1), cs = new Float32Array(n * n), cg = new Float32Array(n * n), cl = new Float32Array(n * n), cx = new Float32Array(n * n), cz = new Float32Array(n * n), hx = new Float32Array(n * n), hz = new Float32Array(n * n); // hx, hz: what the building hides from a surface that faces x or z
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
      const x = OX + i * st, y = -(OZ + j * st), k = j * n + i; let f = 0, l = 0, X = x, Y = y, d = -2 * st, on = null; const before = (a, b, x, y) => ((x - a[0]) * (b[1] - a[1]) - (y - a[1]) * (b[0] - a[0])) / len(a, b), side = (a, b) => before(a, b, x, y);
      // light of the shop fronts: a place under the building takes that of .3 m before the nearest front. With nothing there it faded out over the last 2.5 m (the grid), and next to the glass it is brightest
      for (const q of fronts) { const [a, b] = q, s = side(a, b), t = ((x - a[0]) * (b[0] - a[0]) + (y - a[1]) * (b[1] - a[1])) / len(a, b) ** 2; if (s > d && (s > .05 || (t > -.02 && t < 1.02))) { d = s; on = q; } }
      if (on && d < .3) { const [a, b] = on, m = (.3 - d) / len(a, b); X += (b[1] - a[1]) * m; Y -= (b[0] - a[0]) * m; }
      for (const [a, b] of fronts) if (before(a, b, X, Y) > .05) { const c = Math.PI * .13; cg[k] += quadFF(X, Y, a, b, .1, house.edge - .9) * c; cx[k] += FF[0] * c; cz[k] -= FF[1] * c; }
      if (inPoly(O, x, y)) { cs[k] = .5; continue; }
      for (const [e, [a, b]] of E.entries()) if (side(a, b) > .05) { f += quadFF(x, y, a, b, 0, house.crown + 1); hx[k] += FF[0]; hz[k] -= FF[1]; if (shine[e]) { const L2 = len(a, b) ** 2, t = Math.min(1, Math.max(0, ((x - a[0]) * (b[0] - a[0]) + (y - a[1]) * (b[1] - a[1])) / L2)), q = Math.hypot(x - a[0] - t * (b[0] - a[0]), y - a[1] - t * (b[1] - a[1])), r = Math.hypot(q, 8); l += .56 * 8 * q / (r * r * r); } }
      cs[k] = Math.max(.12, 1 - f); cl[k] = l;
    }
    const up = (src, dst) => { for (let j = 0; j < ON; j++) for (let i = 0; i < ON; i++) { const x = (i + .5) / ON * (n - 1), y = (j + .5) / ON * (n - 1), a = Math.min(n - 2, x | 0), b = Math.min(n - 2, y | 0), u = x - a, v = y - b, k = b * n + a; dst[j * ON + i] = (src[k] * (1 - u) + src[k + 1] * u) * (1 - v) + (src[k + n] * (1 - u) + src[k + n + 1] * u) * v; } }; coarse_ = () => { up(cs, vis); up(cg, spill); up(cl, led); if (from) { up(cx, from[2]); up(cz, from[3]); } }; if (street) coarse_(); else tables(); if (from) hidden = sideMap(n, hx, hz, cs); outDirty = true;
  }
  /** the hidden sky per side as a small picture (n x n, rg = -.75 … .75): it stands in layer 12 beside the directions of the lamps. Under the building the values of the nearest open place go on, so that nothing fades out at the wall */
  let hidden = null;
  function sideMap(n, hx, hz, cs) {
    const px = new Uint8Array(n * n * 4), open = Uint8Array.from(cs, v => v === .5 ? 0 : 1);
    for (let pass = 0; pass < 3; pass++) { const add = []; for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) { const k = j * n + i; if (open[k]) continue; let s = 0, x = 0, z = 0; for (let b = -1; b < 2; b++) for (let a = -1; a < 2; a++) { const q = k + b * n + a; if (i + a >= 0 && i + a < n && j + b >= 0 && j + b < n && open[q]) { s++; x += hx[q]; z += hz[q]; } } if (s) add.push([k, x / s, z / s]); } for (const [k, x, z] of add) { hx[k] = x; hz[k] = z; open[k] = 1; } }
    for (let k = 0; k < n * n; k++) { px[k * 4] = 127.5 + hx[k] * 170; px[k * 4 + 1] = 127.5 + hz[k] * 170; } return px;
  }
  /** light (kilolux) that a lamp of the list below throws on level ground, dx, dz from its foot, h below it, R = reach; q = dx² + dz² */
  const throwOf = (p, dx, dz, h, R, q) => { const fx = p.fx ?? 0, fz = p.fz ?? 0, side = Math.max(0, (p.side ?? 0) - Math.hypot(fx, fz) / Math.PI) /* evenly round the lamp */, r2 = q + h * h + .1; /* a texel is .62 m wide: the pool of a low lamp is as wide as that */ return ((p.cd ?? 3.2) * h + side * Math.sqrt(q) + Math.max(0, fx * dx + fz * dz)) * h / (r2 * r2) * Math.max(0, 1 - q / (R * R)) * 1.15; };
  /** all lamps outside; who throws shadows of its own (world/site_traffic.js) asks for those that count at a place */
  const posts = { list: [], /** goes up when lamps come or go */ turn: 0,
    /** writes the n strongest lamps on the ground at (x, y, z) into out from o on: x, y, z, kilolux at this place times the fourth power of the distance; the rest is 0 */
    strongest(x, y, z, out, o, n = 2) {
      out.fill(0, o, o + n * 4); const best = new Float64Array(n);
      for (const p of posts.list) { const dx = x - p.x, dz = z - p.z, q = dx * dx + dz * dz, h = Math.max(.4, p.y - y), R = Math.max(h, 2) * 5; if (q > R * R || p.y < y + .3) continue; const e = throwOf(p, dx, dz, h, R, q); let i = n; while (i > 0 && e > best[i - 1]) i--; if (i === n) continue; for (let j = n - 1; j > i; j--) { best[j] = best[j - 1]; out.copyWithin(o + j * 4, o + j * 4 - 4, o + j * 4); } best[i] = e; const r2 = q + h * h; out[o + i * 4] = p.x; out[o + i * 4 + 1] = p.y; out[o + i * 4 + 2] = p.z; out[o + i * 4 + 3] = e * r2 * r2; }
    } };
  /** lamps outside: [{x, y, z (world), ground = 0, cd = kilocandela straight down, side = kilocandela towards the horizon, mean of all directions (lanterns, bollards), fx, fz = kilocandela of the lenses that look one way}] */
  function addStreetLamps(list, sign = 1) {
    const later = calm(); if (!later) tables(); posts.turn++; for (const p of list) { if (sign > 0) posts.list.push(p); else { const i = posts.list.findIndex(q => q.x === p.x && q.y === p.y && q.z === p.z); if (i >= 0) posts.list.splice(i, 1); } if (later) coming.push([p, sign]); else shed(p, sign); }
    outDirty = true;
  }
  /** phones, while the model is on show: all lamps of the street take 50 ms, their finished map 25 ms and 3 MB. So a few lamps with each picture, and when no more are coming the map in strips */
  let coming = [], pouring = false; const calm = () => direct && flow.left !== Infinity && !ctx.deterministic && !outTex.image.data && !!renderer.properties?.get(outTex).__webglTexture /* three.js has sent the first one */;
  async function outside() {
    let t = performance.now(); const pause = async () => { await flow.turn(); t = performance.now(); }; if (!street) { tables(true); coming = posts.list.map(p => [p, 1]); await pause(); }
    while (coming.length) { shed(...coming.shift()); if (performance.now() - t > 2.5) await pause(); } outDirty = false; outAt = performance.now(); if (hidden) { maps_.put(12, ON, 0, 129, 129, hidden); hidden = null; }
    const N = 16; for (let y = 0; y < ON; y += N) {
      if (performance.now() - t > 2.5) await pause(); const w = flow.room(ON * N * (from ? 12 : 8)); if (w) { await w; t = performance.now(); } if (coming.length) { outDirty = true; return; } const S = renderer.state, out = new Uint16Array(ON * N * 4), at = y * ON; for (let k = 0; k < ON * N; k++) { out[k * 4] = half(street[at + k]); out[k * 4 + 1] = half(spill[at + k]); out[k * 4 + 2] = half(led[at + k]); out[k * 4 + 3] = half(vis[at + k]); }
      S.activeTexture(gl.TEXTURE0); S.bindTexture(gl.TEXTURE_2D, renderer.properties.get(outTex).__webglTexture); S.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); S.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); S.pixelStorei(gl.UNPACK_ALIGNMENT, 4); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, y, ON, N, gl.RGBA, gl.HALF_FLOAT, out);
      if (from) { const px = new Uint8Array(ON * N * 4); sides(px, at, ON * N); maps_.put(12, 0, y, ON, N, px); } }
  }
  /** the directions of n texels from `at` on, as they stand in layer 12 of the maps */
  function sides(px, at, n) { const [a, b, c, d] = from, put = (o, x, z, m) => { const q = 127.5 / Math.max(SIDE * Math.max(m, 1e-5), Math.hypot(x, z)); px[o] = 128 + x * q; px[o + 1] = 128 + z * q; }; for (let k = 0; k < n; k++) { put(k * 4, a[at + k], b[at + k], street[at + k]); put(k * 4 + 2, c[at + k], d[at + k], spill[at + k]); } }
  /** the light of one lamp into the tables, sign -1: out of them */
  function shed(p, sign) {
      const h = Math.max(.4, p.y - (p.ground ?? 0)), R = Math.max(h, 2) * 5, s = OS / ON, i0 = Math.max(0, Math.floor((p.x - R - OX) / s)), i1 = Math.min(ON - 1, Math.ceil((p.x + R - OX) / s)), j0 = Math.max(0, Math.floor((p.z - R - OZ) / s)), j1 = Math.min(ON - 1, Math.ceil((p.z + R - OZ) / s)); for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) { const dx = OX + (i + .5) * s - p.x, dz = OZ + (j + .5) * s - p.z, q = dx * dx + dz * dz, e = sign * throwOf(p, dx, dz, h, R, q), o = j * ON + i; street[o] = Math.max(0, street[o] + e); if (from) { const c = e / Math.max(h, Math.sqrt(q) / SIDE); from[0][o] -= dx * c; from[1][o] -= dz * c; } }
  }
  // ---------- reflection proxy of the building: outline prism + emission map (perimeter x height), painted from the plan and the facade heights
  function buildFacade() {
    const O = mass(), E = segs(O), P = E.reduce((s, [a, b]) => s + len(a, b), 0), W = MW, H = MH, HM = house.crown + 4.5, px = new Uint8Array(W * H * 4), F = ctx.levels.facade || {}, walls = plans[house.at.typical]?.facade || [], shops = (F.sign_band?.[0] ?? house.edge - 2.1) - .3, onEdge = E.map(e => runsOn(e, walls)), along = bright(E), wide = Math.round(house.bay(plans).module * 5e3) / 1e3 /* five panes are a room */; let u0 = 0, k = 7919; const rnd = () => ((k = (Math.imul(k, 1103515245) + 12345) >>> 0) / 4294967296);
    /** what stands in a row of the map: 0-11 the windows of a storey, 12 between them, 13 roof, 14 nothing, 15 shop fronts; c = these for the column at hand */
    const row = Uint8Array.from({ length: H }, (_, y) => { const h = (y + .5) / H * HM, i = levels.findIndex(l => l.role !== 'ground' && h >= l.ffl && h < l.ffl + l.h); return house.closed(i) ? (h - levels[i].ffl < house.ceiling ? i : 12) : h > house.roofAt ? 13 : h < shops ? 15 : 14; }), all = new Uint32Array(px.buffer), c = new Uint32Array(16); E.forEach(([a, b], i) => U.uFac.value[i].set(...a, ...b)); U.uFacPar.value.set(E.length, P, HM, house.crown);
    const lit = Array.from({ length: 12 }, () => Array.from({ length: 64 }, () => (rnd() < .72 ? .45 + .55 * rnd() : .12)));
    /** what shines by itself, where the model has it: [from, to (plan), lower, upper edge, share of a light line]. The letters of a sign and the glow round them give a fifth of the light of a line on their field */
    const shine = [...lines.map(l => [l.a, l.b, ...l.z, 1]), ...(plans[Math.max(house.at.ground, 0)]?.structures || []).filter(q => q.kind === 'sign' && q.line).map(q => [...q.line, (q.baseline_z ?? 5.04), (q.baseline_z ?? 5.04) + .5, .2])];
    const wall = E.map((_, i) => (walls.length ? (most(onEdge[i])?.f.kind ?? 'punched') === 'punched' : false)); // edges that are masonry with windows
    for (const [e, [a, b]] of E.entries()) {
      const L = len(a, b), d = [(b[0] - a[0]) / L, (b[1] - a[1]) / L], street = along[e], x0 = Math.round(u0 / P * W), x1 = Math.round((u0 + L) / P * W);
      const parts = onEdge[e], from = Math.min(L, ...parts.map(q => q.s)), to = Math.max(0, ...parts.map(q => q.s + q.l)), N = E.length, pier = [from > .4 && wall[(e + N - 1) % N], L - to > .4 && wall[(e + 1) % N]]; // where the plan is silent: more than 40 cm between glass and a corner behind which masonry stands are masonry as well
      for (let x = x0; x < x1; x++) { const s = (x + .5) / W * P - u0, bay = Math.floor((s + u0) / wide), part = parts.find(q => s >= q.s && s <= q.s + q.l), t = part ? s - part.s : 0, solid = part ? part.f.kind === 'punched' : wall[e] || (s < from ? pier[0] : s > to && pier[1]), win = !solid || (part?.f.windows?.length ? part.f.windows.some(w => t >= w.s0 && t <= w.s1) : (s % 2.097) < 1.04), inBay = (s + u0) % wide, frame = street && parts.length && !part && s > 1 && s < L - 1; // frame: legs of the lit balcony niche
        c.fill(frame || (solid && !win) ? 0xff000000 : 0, 0, 13); c[13] = 0xff000000; c[15] = (inBay > .5 && inBay < wide - .5 ? .62 + .3 * lit[0][bay % 64] : .1) * 255 << 8; if (win && !frame) for (let i = 0; i < 12; i++) c[i] = lit[i][bay % 64] * 255;
        for (let y = 0, o = x; y < H; y++, o += W) all[o] = c[row[y]]; }
      for (const [p, q, z0, z1, k] of shine) { // by the share of the texel that it covers: a line is narrower than a texel is wide
        const at = v => u0 + Math.min(L, Math.max(0, (v[0] - a[0]) * d[0] + (v[1] - a[1]) * d[1])), off = v => Math.abs((v[0] - a[0]) * d[1] - (v[1] - a[1]) * d[0]), s0 = Math.min(at(p), at(q)) / P * W, s1 = Math.max(at(p), at(q)) / P * W, h0 = z0 / HM * H, h1 = z1 / HM * H; if (off(p) > 1 || off(q) > 1) continue;
        for (let y = Math.floor(h0); y < h1; y++) for (let x = Math.floor(s0); x < s1; x++) { const o = (y * W + x % W) * 4 + 2; px[o] = Math.min(255, px[o] + 255 * k * (Math.min(s1, x + 1) - Math.max(s0, x)) * (Math.min(h1, y + 1) - Math.max(h0, y))); } }
      u0 += L;
    }
    maps_.set(1, px);
  }
  function uploadOutdoor() {
    if (pouring) return; if (outDirty && calm()) { pouring = true; outside().finally(() => { pouring = false; }); return; }
    if (!outDirty) { if (lean && street && !ctx.deterministic && performance.now() - outAt > 6000 && !outTex.image.data) { for (const a of [street, spill, led, vis, ...(from || [])]) free(a.buffer); street = spill = led = vis = from = null; } return; }
    outDirty = false; outAt = performance.now(); tables(); while (coming.length) shed(...coming.shift()); const out = outTex.image.data ||= new Uint16Array(ON * ON * 4); for (let k = 0; k < ON * ON; k++) { out[k * 4] = half(street[k]); out[k * 4 + 1] = half(spill[k]); out[k * 4 + 2] = half(led[k]); out[k * 4 + 3] = half(vis[k]); } outTex.needsUpdate = true; if (lean) outTex.onUpdate = () => { free(outTex.image.data?.buffer); outTex.image.data = null; };
    if (from) { const px = new Uint8Array(ON * ON * 4); sides(px, 0, ON * ON); maps_.put(12, 0, 0, ON, ON, px); if (hidden) { maps_.put(12, ON, 0, 129, 129, hidden); hidden = null; } } }

  /** resolves when the plans are known; prepare() uses the outlines to tell inside from outside. A floor without a plan keeps the typical outline */
  const ready = Promise.all([helper(ctx).then(h => { if (!maps.some(m => m)) far = h; }), ...levels.map((l, i) => loadPlan(p => assets.jsonOpt(p), l.id, l.plan, house.window).then(p => { plans[i] = p; }).catch(e => ctx.report?.(`plan ${l.id}`, e)))]).then(() => { furnish(house, plans); buildRooms(); { const w = wallMap(plans, house); w.xf.forEach((v, i) => U.uWallXf.value[i].set(...v)); maps_.walls?.(w.px); } buildOutdoor(); buildFacade(); for (let l = 0; l < LV; l++) if (maps[l]) ceilDirty.add(l); });
  return { ready, /** the thread that draws the lamp maps, null: here */ get far() { return far; }, update() { uploadCeilings(); uploadOutdoor(); bounce(); if (late && !wait) sendRooms(); }, addCeiling, addLamp, addStreetLamps, posts, rooms, plans, outlines, /** per level: (x, y) -> behind the glass line */ tests, /** in a room: behind the glass line of a storey, or in one of the houses on the roof */ inside: (level, x, y) => (house.closed(level) || level === house.at.roof) && !!tests[level](x, y), /** dimmer of an office, for places that only know where they are */ dim(i, k) { if (i >= 0 && i < nOff) { off[(i * OW + 10) * 4 + 3] = k; if (direct) late = true; else offTex.needsUpdate = true; } }, invalidate() { dirty = true; }, refresh() { buildRooms(); for (let l = 0; l < LV; l++) if (maps[l]) ceilDirty.add(l); } };
}
