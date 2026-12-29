// Light of the rooms before a building has been baked: the table of probes that the path tracer makes otherwise (mat_bake.js, `volume`, the same bytes), worked out roughly from the plans, some tenths of a second for a storey. Without
// it the short renderer would leave the rooms of a new building black, for it has no other light in there. It is used for a building without assets/bake, for the storeys that a bake does not hold yet, and when its file does not arrive.
//   frame(house) -> volume of a manifest without its light, at once · more(volume, house, src) -> storeys that it lacks · fill(volume, ids, { house, plans, lamps, suns, glass, pause }) -> bytes of these storeys
//   guess(ctx, volume, house, { src, glass, hours, pause }) -> the same with everything that has to be loaded for it; the volume names the new storeys afterwards
// How: from every probe 32 looks around on the plan. Where one ends at a window, the strip of sky and ground that can be seen through it shines in; the sun is thrown from the panes to floor and walls; lamps shine down from where they
// hang. All of it goes back into the room in four rounds, from the floor, the ceiling and the walls that the same looks meet. No furniture, no neighbours, no balconies. Against the baked light of STATUS: test/mat/guess.mjs.
import { sun, dirWorld, place } from './sky/solar.js';
import { loadPlan } from '../nav/plan.js';
const K = 32, FEW = 2 /* every second look for what comes back */, ROUNDS = 4, FLOOR = .3, CEIL = .72, WALL = .55, SOIL = .2, SKYLINE = .1 /* rad: below it houses and trees stand before the sky */, BEAM = .75, OPEN = .6 /* of the sun gets past posts, reveals and what stands in a room, and of the ground outside does not lie in the shade of the house, its neighbours and trees (from the bakes of two houses) */, LOW = Math.asin(.573576) /* where the low sky ends: rt-bake, bake.rs */, CH = 15, SOLID = /^(core|demising|partition|wc|mamad|shaft)$/;
const W = 2 * Math.PI / K, WAY = Array.from({ length: K }, (_, k) => [Math.cos((k + .5) * W), Math.sin((k + .5) * W)]), lobes = ([x, y]) => [x > 0 ? x * x : 0, y > 0 ? y * y : 0, x < 0 ? x * x : 0, y < 0 ? y * y : 0], hyp = Math.hypot;
const inPoly = (p, x, y) => { let c = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) if ((p[i][1] > y) !== (p[j][1] > y) && x < (p[j][0] - p[i][0]) * (y - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) c = !c; return c; };
/** directions to the sun (plan x, y, up) at these local hours */ export const sunsAt = hours => hours.map(h => { const s = sun(h), d = dirWorld(s.az, s.el); return [d[0], -d[2], d[1]]; });

const heightsAt = h => [.4, h / 2 + .03, h - .35].map(v => Math.round(v * 100) / 100);
/** where the probes stand: a step of a metre, more for a house of more than 90 m */
export function frame(house) { const [x0, y0, x1, y1] = house.extent.box, step = Math.max(1, Math.ceil(Math.max(x1 - x0, y1 - y0) / 90 * 4) / 4); return { levels: [], same: {}, origin: [x0 - step / 2, y0 - step / 2], step, size: [x1 - x0, y1 - y0].map(d => Math.ceil(d / step) + 2), heights: heightsAt(house.ceiling), heightsOf: {}, scale: null, tint: [] }; }
/** storeys with rooms that the volume does not hold; those with the same plan and height share their probes (volume.same) */
export function more(v, house, src = id => id) {
  const out = [], seen = new Map(), same = v.same ||= {}; for (const l of house.levels) { if (!house.closed(l.i) || v.levels.includes(l.id) || v.levels.includes(src(l.id))) continue; const k = `${l.plan}|${l.clear}|${l.role === 'basement'}`; if (seen.has(k)) { same[l.id] = seen.get(k); continue; } seen.set(k, l.id); out.push(l.id); const z = heightsAt(l.clear); if (z.length === v.heights.length && z.some((q, i) => Math.abs(q - v.heights[i]) > .02)) (v.heightsOf ||= {})[l.id] = z; } return out;
}

/** share of the light that double glazing lets through when it falls on it at a slant, c = cosine */ const slant = c => (1 - (1 - c) ** 5) ** 4;
/** what stops a look on a plan: x, y, dx, dy, and for panes sill, head (0, 0: a wall), outward normal */
function edges(p, clear) {
  const out = [], wall = (a, b) => out.push([a[0], a[1], b[0] - a[0], b[1] - a[1], 0, 0, 0, 0]);
  for (const f of p.facade || []) {
    const L = hyp(f.b[0] - f.a[0], f.b[1] - f.a[1]); if (L < .05) continue; const d = [(f.b[0] - f.a[0]) / L, (f.b[1] - f.a[1]) / L], q = s => [f.a[0] + d[0] * s, f.a[1] + d[1] * s], cut = (f.shut ? [] : f.kind === 'punched' && f.windows?.length ? f.windows : [{ s0: 0, s1: L, sill: .05, head: clear }]).map(w => [Math.max(0, w.s0), Math.min(L, w.s1), w.sill, Math.min(w.head, clear)]).filter(w => w[1] > w[0]).sort((a, b) => a[0] - b[0]);
    let s = 0; for (const [s0, s1, sill, head] of cut) { if (s0 > s + .02) wall(q(s), q(s0)); const a = q(s0); out.push([a[0], a[1], d[0] * (s1 - s0), d[1] * (s1 - s0), sill, head, d[1], -d[0]]); s = Math.max(s, s1); } if (s < L - .02) wall(q(s), q(L));
  }
  for (const w of p.walls || []) if (SOLID.test(w.kind) && !(w.h < 2.2)) wall(w.a, w.b);
  return { n: out.length, E: Float64Array.from(out.flat()) };
}
/** first edge from (x, y) along (dx, dy), -1: none; far.d: how far */
const far = { d: 0 }; function look({ n, E }, x, y, dx, dy, most = 1e9) { let hit = -1, best = most; for (let i = 0, o = 0; i < n; i++, o += 8) { const ex = E[o + 2], ey = E[o + 3], q = dx * ey - dy * ex; if (q < 1e-9 && q > -1e-9) continue; const ax = E[o] - x, ay = E[o + 1] - y, t = (ax * ey - ay * ex) / q; if (t <= 1e-6 || t >= best) continue; const u = (ax * dy - ay * dx) / q; if (u >= 0 && u <= 1) { best = t; hit = i; } } far.d = best; return hit; }

/** one storey, in pieces -> per height, probe and channel [c0, c1x, c1y, c1z] */
function* storey(v, p, lamps, clear, heights, suns, glass) {
  const [nx, ny] = v.size, [X, Y] = v.origin, S = v.step, n = nx * ny, nh = heights.length, C4 = CH * 4, out = new Float32Array(n * nh * C4), G = edges(p, clear), E = G.E, inside = new Uint8Array(n), hits = new Int32Array(n * K).fill(-1), ways = new Float32Array(n * K), pane = new Float32Array(n * K * 2), H = clear, /** the sun behind the houses around */ rises = suns.map(s => Math.min(1, Math.max(0, s[2] / .14)));
  const cell = (x, y) => { const i = Math.round((x - X) / S), j = Math.round((y - Y) / S); return i >= 0 && j >= 0 && i < nx && j < ny ? j * nx + i : -1; }, soil = [.258, .258, .258, .258, 2.108, ...suns.map((s, i) => Math.max(0, s[2]) * rises[i] * OPEN)].map(e => e * SOIL / Math.PI);
  /** light of radiance L from the strip between the elevations lo and hi of one look: c0 = sum of light / 4, c1 = its direction / 2 */
  const strip = { c0: 0, h: 0, z: 0 }, between = (lo, hi) => { if (hi <= lo) { strip.c0 = strip.h = strip.z = 0; return false; } const a = Math.sin(lo), b = Math.sin(hi); strip.c0 = W * (b - a) * .25; strip.h = W * .25 * (hi + b * Math.cos(hi) - lo - a * Math.cos(lo)); strip.z = W * .25 * (b * b - a * a); return true; }, add = (o, c, L, dx, dy) => { o += c * 4; out[o] += L * strip.c0; out[o + 1] += L * strip.h * dx; out[o + 2] += L * strip.h * dy; out[o + 3] += L * strip.z; };
  for (let q = 0; q < n; q++) {
    if (!(q % nx)) yield; const x = X + (q % nx) * S, y = Y + Math.floor(q / nx) * S; if (!inPoly(p.outline, x, y)) continue; inside[q] = 1;
    for (let k = 0; k < K; k++) {
      const [dx, dy] = WAY[k], e = look(G, x, y, dx, dy); if (e < 0) { ways[q * K + k] = S; continue; } const d = Math.max(far.d, .15), back = Math.max(far.d - S * .5, 0), sill = E[e * 8 + 4], head = E[e * 8 + 5]; ways[q * K + k] = d; hits[q * K + k] = cell(x + dx * back, y + dy * back); if (!(head > sill)) continue;
      const c = Math.abs(dx * E[e * 8 + 6] + dy * E[e * 8 + 7]), T = glass * slant(c), l = lobes(WAY[k]); pane[(q * K + k) * 2] = sill; pane[(q * K + k) * 2 + 1] = head;
      for (let h = 0, o = q * C4; h < nh; h++, o += n * C4) { const a = Math.atan((sill - heights[h]) / d), b = Math.atan((head - heights[h]) / d);
        if (between(Math.max(a, SKYLINE), Math.min(b, LOW))) for (let i = 0; i < 4; i++) if (l[i]) add(o, i, T * l[i], dx, dy); if (between(Math.max(a, LOW), b)) add(o, 4, T, dx, dy); if (between(a, Math.min(b, SKYLINE))) for (let i = 0; i < 12; i++) if (soil[i]) add(o, i, T * soil[i], dx, dy); }
    }
  }
  // the sun: from every half metre of the panes down to the floor, or to the wall in its way: light that arrives there, by area
  const onFloor = new Float32Array(n * CH), onWall = new Float32Array(n * CH);
  for (let e = 0; e < G.n; e++) { const o = e * 8, sill = E[o + 4], head = E[o + 5]; if (!(head > sill)) continue; yield; const L = hyp(E[o + 2], E[o + 3]), a = Math.ceil(L / .5), b = Math.ceil((head - sill) / .5), A = L * (head - sill) / (a * b);
    for (const [i, [sx, sy, sz]] of suns.entries()) { const c = sx * E[o + 6] + sy * E[o + 7], h = hyp(sx, sy); if (sz <= .01 || c <= .02 || h < 1e-3) continue; const f = A * c * glass * slant(c) * rises[i] * BEAM, dx = -sx / h, dy = -sy / h;
      for (let s = 0; s < a; s++) { const x = E[o] + E[o + 2] * (s + .5) / a + dx * .02, y = E[o + 1] + E[o + 3] * (s + .5) / a + dy * .02; look(G, x, y, dx, dy, 90); const wall = far.d; for (let t = 0; t < b; t++) { const d = (sill + (head - sill) * (t + .5) / b) * h / sz, low = d < wall, w = Math.max(S * .5, low ? d : wall - S * .5), q = cell(x + dx * w, y + dy * w); if (q >= 0 && inside[q]) { if (low) onFloor[q * CH + 5 + i] += f / (S * S); else onWall[q * CH + 5 + i] += f / (S * H); } } } } }
  // lamps: small areas that look down
  for (const l of lamps) { yield; const [lx, ly, lz] = l.c, R = 7; for (let j = Math.max(0, Math.ceil((ly - R - Y) / S)); j < ny && Y + j * S < ly + R; j++) for (let i = Math.max(0, Math.ceil((lx - R - X) / S)); i < nx && X + i * S < lx + R; i++) {
    const q = j * nx + i; if (!inside[q]) continue; const dx = lx - X - i * S, dy = ly - Y - j * S, w = hyp(dx, dy); if (w > R || w > .05 && look(G, X + i * S, Y + j * S, dx / w, dy / w, w - .02) >= 0) continue;
    for (let h = 0; h < nh; h++) { const z = lz - heights[h]; if (z < .05) continue; const r2 = w * w + z * z + .12, r = Math.sqrt(r2), I = l.klm / Math.PI * (z / r) / r2; for (let c = 0; c < 3; c++) { const o = ((h * n + q) * CH + 12 + c) * 4, L = I * l.rgb[c]; out[o] += L * .25; out[o + 1] += L * .5 * dx / r; out[o + 2] += L * .5 * dy / r; out[o + 3] += L * .5 * z / r; } } } }
  // and back from what it falls on: floor and ceiling between the probe and the wall, and the wall. at: all light at the probes, half way up
  const m = nh >> 1, first = out.slice(m * n * C4, (m + 1) * n * C4), at = Float32Array.from(first), next = new Float32Array(n * C4), lit = new Float32Array(3); let F = first;
  const back = (q, k, h, to, o) => { // what the look k of probe q gets
    const t0 = hits[q * K + k], t = t0 >= 0 && inside[t0] ? t0 : q, d = ways[q * K + k], [dx, dy] = WAY[k], z = heights[h], lo = -Math.atan(z / d), hi = Math.atan((H - z) / d), p1 = pane[(q * K + k) * 2 + 1], open = p1 > 0 ? 1 - Math.min(1, (p1 - pane[(q * K + k) * 2]) / H) : 1, a = Math.sin(lo), b = Math.sin(hi), w = W * FEW;
    const s0 = w * (a + 1) * .25, sh = w * .25 * (lo + a * Math.cos(lo) + Math.PI / 2), sz = w * .25 * (a * a - 1), c0 = w * (1 - b) * .25, ch = w * .25 * (Math.PI / 2 - hi - b * Math.cos(hi)), cz = w * .25 * (1 - b * b), w0 = w * (b - a) * .25, wh = w * .25 * (hi + b * Math.cos(hi) - lo - a * Math.cos(lo)), wz = w * .25 * (b * b - a * a);
    for (let c = 0, i = q * C4, j = t * C4; c < CH; c++, i += 4, j += 4, o += 4) { const M = onFloor[q * CH + c] + onFloor[t * CH + c]; lit[0] = FLOOR / Math.PI * .5 * Math.max(0, at[i] + at[i + 3] + at[j] + at[j + 3] + M); lit[1] = CEIL / Math.PI * .5 * Math.max(0, at[i] - at[i + 3] + at[j] - at[j + 3]); lit[2] = open * WALL / Math.PI * Math.max(0, at[j] - at[j + 1] * dx - at[j + 2] * dy + onWall[t * CH + c]); const g = lit[0] * sh + lit[1] * ch + lit[2] * wh; to[o] += lit[0] * s0 + lit[1] * c0 + lit[2] * w0; to[o + 1] += g * dx; to[o + 2] += g * dy; to[o + 3] += lit[0] * sz + lit[1] * cz + lit[2] * wz; } };
  for (let r = 0; r < ROUNDS; r++) { next.set(F); for (let q = 0; q < n; q++) { if (!(q % nx)) yield; if (inside[q]) for (let k = r & 1; k < K; k += FEW) back(q, k, m, next, q * C4); } at.set(next); }
  for (let q = 0; q < n; q++) { if (!(q % nx)) yield; if (inside[q]) for (let h = 0; h < nh; h++) for (let k = 0; k < K; k += FEW) back(q, k, h, out, (h * n + q) * C4); }
  // probes beside the rooms take the light of their neighbours: a picture on the wall lies between the two
  let done = inside; for (let r = 0; r < 2; r++) { const now = done; done = Uint8Array.from(now); for (let q = 0; q < n; q++) { if (now[q]) continue; const i = q % nx, near = [i && q - 1, i < nx - 1 && q + 1, q >= nx && q - nx, q < n - nx && q + nx].filter(t => t !== false && t !== 0 && now[t]); if (!near.length) continue; done[q] = 1; for (let h = 0; h < nh; h++) for (let c = 0; c < C4; c++) { let s = 0; for (const t of near) s += out[(h * n + t) * C4 + c]; out[(h * n + q) * C4 + c] = s / near.length; } } }
  return out;
}

/** luminance 1 */ const pure = c => { const y = .2126 * c[0] + .7152 * c[1] + .0722 * c[2] || 1; return c.map(b => b / y); }, colour = c => { const q = parseInt((/^#[0-9a-f]{6}$/i.test(c) ? c : '#ffd1a8').slice(1), 16); return pure([q >> 16, q >> 8, q].map(b => { const u = (b & 255) / 255; return u <= .04045 ? u / 12.92 : ((u + .055) / 1.055) ** 2.4; })); };
/** plans, lamps: by the id of a storey, null = there is no such file; glass: what the panes let through, r g b. volume.scale: null = found here, else that of the storeys which are there already */
export async function fill(v, ids, { house, plans, lamps, suns, glass, pause = () => null }) {
  const T = .2126 * glass[0] + .7152 * glass[1] + .0722 * glass[2], [x0, y0, x1, y1] = house.extent.box, box = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], all = [], [nx, ny] = v.size;
  for (const id of ids) {
    const l = house.byId[id], p = plans[id]?.outline?.length > 2 ? { ...plans[id] } : { outline: box }; if (!p.facade?.length) p.facade = p.outline.map((a, i) => ({ a, b: p.outline[(i + 1) % p.outline.length], kind: 'curtain' })); if (l.role === 'basement') p.facade = p.facade.map(f => ({ a: f.a, b: f.b, kind: 'punched', windows: [{ s0: 0, s1: 0, sill: 0, head: 0 }] })); /* earth behind the walls */
    let list = lamps[id] && (Array.isArray(lamps[id]) ? lamps[id] : lamps[id].lamps || lamps[id].items || []).filter(q => q.c && q.klm > 0); if (!list) { list = []; for (let y = y0 + 1.5; y < y1; y += 3) for (let x = x0 + 1.5; x < x1; x += 3) if (inPoly(p.outline, x, y)) list.push({ c: [x, y, l.clear - .02], klm: 2.4 }); } /* no list of lamps: one every three metres, so that the rooms can be seen in the evening */
    const work = storey(v, p, list.map(q => ({ c: q.c, klm: q.klm, rgb: colour(q.color) })), l.clear, v.heightsOf?.[id] || v.heights, suns, T * .92 /* posts */); let r; while (!(r = work.next()).done) await pause(); all.push(r.value); (v.tint ||= [])[v.levels.length + all.length - 1] = pure([1.02, 1.003, .92].map((q, i) => q * glass[i]));
  }
  const size = nx * ny * v.heights.length * CH * 4, bytes = new Uint8Array(all.length * size), scale = v.scale ||= all.reduce((m, a) => { for (let i = 0; i < size; i += 4) { const c = (i >> 2) % CH; if (a[i] > m[c]) m[c] = a[i]; } return m; }, Array(CH).fill(1e-6));
  for (const [k, a] of all.entries()) for (let i = 0, o = k * size; i < size; i += 4, o += 4) { const c0 = a[i]; bytes[o] = Math.min(255, Math.round(255 * Math.sqrt(Math.max(0, c0) / scale[(i >> 2) % CH]))); for (let j = 1; j < 4; j++) bytes[o + j] = c0 > 0 ? Math.max(0, Math.min(255, Math.round((a[i + j] / (1.5 * c0) + 1) * 127.5))) : 128; }
  return bytes;
}
export async function guess(ctx, v, house, { src, glass, hours, pause }) {
  const ids = more(v, house, src), plans = {}, lamps = {}, opt = p => ctx.assets.jsonOpt(p); place(house);
  await Promise.all(ids.map(async id => { [plans[id], lamps[id]] = await Promise.all([loadPlan(opt, id, house.byId[id].plan, house.window).catch(() => null), opt(`data/lights/${id}.json`).catch(() => null)]); }));
  const bytes = await fill(v, ids, { house, plans, lamps, suns: sunsAt(hours || (await import('./sky.js')).SUN_KEYS), glass: [glass.x, glass.y, glass.z], pause }); v.levels.push(...ids); return bytes;
}
