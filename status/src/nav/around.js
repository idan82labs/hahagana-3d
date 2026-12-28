// What stands around the building (data/site/obstacles.json and the lists of data/instances): obstacles for pedestrians, and a height field that lifts moving cameras over the
// neighbours' roofs, the yard and parked cars. Pure (runs in node tests too).
import { bbox, clamp, D2R, pip, sdPoly, segHit } from './math.js';

const arr = v => (Array.isArray(v) ? v : []), isP = p => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1]), polyOK = P => Array.isArray(P) && P.length > 2 && P.every(isP), num = (v, d) => (Number.isFinite(v) ? v : d);
const box = (p, w, d, rot = 0) => { const a = rot * D2R, c = Math.cos(a), s = Math.sin(a); return [[-w, -d], [w, -d], [w, d], [-w, d]].map(([x, y]) => [p[0] + (x * c - y * s) / 2, p[1] + (x * s + y * c) / 2]); };
const TRUNK = { eucalyptus: .35, ficus: .28, washingtonia: .25, date_palm: .3, pine: .25, olive: .2 }, BUSHY = { shrub: .4, cypress: .36 }; // radius (m) | share of the crown when the foliage reaches the ground
const POST = { lamp_double: .14, lamp_single: .12, power_mast_lattice: .35, power_mast_transformer: .6, billboard_pole: .3, sign_gantry: .3, stadium_mast: .9, plaza_lantern: .12, foot: .15 }, AIRY = /canopy|pergola|umbrella|parasol|shade|station|gantry|island|slab|pavilion/; // one can walk below or across
const top = p => Math.max(num(p.z1, -1e9), ...Object.entries(p.roof || {}).filter(([k, v]) => k[0] === 'z' && Number.isFinite(v)).map(e => e[1]));

// Set up beyond the survey: models of the plaza that are not in the furniture catalogue (width, depth, height), trees at scale 1 (crown, height), bushes, and what lies flat on the ground
const PIECE = { plaza_bench: [1.8, .44, .46], plaza_bin: [.44, .44, .94], plaza_block: [2.6, .52, .45], plaza_box: [.68, .46, .36], plaza_chair_wood: [.44, .55, .81], plaza_hoop: [.82, .1, .8], plaza_pot_tall: [.36, .36, .9], plaza_pot_tree: [.94, .94, 1.82], plaza_table_round: [1, 1, .75], plaza_parasol_ring: [2.9, 2.9, 2.7], plaza_parasol_dark: [2.64, 2.64, 2.6], bicycle: [.4, 1.75, 1], kick_scooter: [.2, 1.08, 1.1], scooter: [.5, 2, 1.2] };
const TREE = { cypress: [2.4, 8.9], date_palm: [7.1, 9], ficus: [5.6, 6.3], olive: [4.6, 4.5], jacaranda: [7.4, 8.1] }, TREES = Object.keys(TREE), BUSH = /shrub|scrub|broadleaf|phormium|salvia|rosemary|lavender|topiary|hedge/, FLAT = /uplight|spot$|manhole|drain|stone_/;
/** rows of numbers by kind ({olive: [[x, y, height, crown], …]}) → one object each */
const rows = (o, make) => (Array.isArray(o) ? o : Object.entries(o || {}).flatMap(([k, l]) => arr(l).map(r => make(k, r))));
/** the survey O with the furniture, plants and goods of data/instances (items = [{id, p, z, rot, s}]) in its own terms, so that they count in the same way. sizes = furniture catalogue and, for a survey without a list of the street, those of the street and of the trees */
export function dressed(O, items, sizes, ground) {
  const street = [], trees = []; for (const it of items) {
    if (!isP(it?.p)) continue; const id = String(it.id).replace(/^.*\/|\.glb$/g, ''), s = num(it.s, 1), known = sizes?.[id], own = known?.species && known.size, t = own ? known.species : TREES.find(k => id.startsWith(k)), bush = !t && BUSH.test(id); if (FLAT.test(id) || (!t && !bush && /plants\//.test(it.id))) continue; // lies flat, grass, ground cover
    const up = num(it.z, 0) - ground(it.p[0], it.p[1]); if (up > (/^yard_/.test(id) ? 3 : .3)) continue; // on a table or in a pot, which is in the way itself; goods are stacked
    if (t || bush) { const [w, h] = own ? [Math.max(own[0], own[1]), own[2]] : TREE[t] || [1.1, 1]; trees.push({ species: t || 'shrub', p: it.p, h: h * s, crown_d: w * s }); continue; }
    if (/lantern|lamp_|_pole|_mast|ped_signal|ped_button/.test(id)) { street.push({ asset: id, p: it.p, h: 3.8 }); continue; }
    if (known?.bbox?.[0][2] > 1.9) continue; /* hangs overhead */ const z = PIECE[id] || known?.size || (/^plaza_/.test(id) ? [.5, .5, .8] : null); if (!z) continue; street.push({ asset: id, p: it.p, rot: it.rot, size: [z[0] * s, z[1] * s, Math.max(0, up) + z[2] * s] }); if (/parasol/.test(id)) street.push({ asset: 'foot', p: it.p, h: z[2] * s });
  }
  return { ...O, street: [...arr(O?.street), ...street], trees: [...rows(O?.trees, (k, r) => ({ species: k, p: r.slice(0, 2), h: r[2], crown_d: r[3] })), ...trees], vehicles_parked: rows(O?.vehicles_parked, (k, r) => ({ type: k, p: r.slice(0, 2), rot: r[2], size: r.slice(3) })) };
}

/** C, reach: the height field covers this circle (further out the orbit stays higher anyway)
 *  → { obstacles: [{id, poly | c, r | a, b, t, top}] (top = height above the ground there), rise(x, y) → m a camera has to stay above the ground there,
 *  over(x, y) → the same with the crowns of the trees, for flights (an orbit may pass below them),
 *  hit(o, d) → distance at which a ray meets a neighbouring building, Infinity = free sight } or null */
export function around(O, C, reach = 230) {
  if (!O || !(arr(O.buildings).length || arr(O.street).length || arr(O.trees).length)) return null; const obstacles = [], roofs = [], crowns = [], vols = [], put = (o, cam = true) => { obstacles.push(o); if (cam) roofs.push(o); };
  for (const b of arr(O.buildings)) {
    const g = num(b.ground_dz, 0), parts = arr(b.parts).filter(p => polyOK(p.poly) && top(p) > -1e8); if (!parts.length) { if (polyOK(b.poly)) { const h = num(b.z_top - g, num(b.h, 6)); put({ id: b.id, poly: b.poly, top: h }); vols.push({ P: b.poly, z0: g - 1, z1: g + h }); } continue; }
    for (const p of parts) { if (p.wall !== null) vols.push({ P: p.poly, z0: num(p.z0, g) - 1, z1: top(p) }); const o = { id: `${b.id}/${p.id}`, poly: p.poly, top: top(p) - g }; if (p.wall === null || num(p.z0, g) > g + 2) roofs.push(o); else put(o); }
    for (const f of arr(b.free)) if (polyOK(f.poly)) roofs.push({ id: f.kind, poly: f.poly, top: num(f.h, 3) }); else if (isP(f.p) && arr(f.size).length > 1) put({ id: f.kind, poly: box(f.p, f.size[0], f.size[1], f.rot), top: num(f.size[2], 2) }); else if (isP(f.p)) put({ id: f.kind, c: f.p, r: .1, top: num(f.h, 3) }, false);
  }
  const line = (o, t, cam) => { const P = arr(o.path).filter(isP); for (let i = 1; i < P.length; i++) put({ id: o.id || o.kind || o.species, a: P[i - 1], b: P[i], t, top: num(o.h, 1) }, cam); };
  for (const f of arr(O.fences)) line(f, .1, true); for (const w of arr(O.walls)) line(w, num(w.w, .25), true); for (const h of arr(O.hedges)) line(h, num(h.w, 1) * .85, true);
  for (const t of arr(O.trees)) if (isP(t.p)) { const k = BUSHY[t.species]; if (!k || t.h >= 4) crowns.push({ c: t.p, r: num(t.crown_d, 2) * .45, top: num(t.h, 3) }); put({ id: t.species, c: t.p, r: k ? Math.max(.15, num(t.crown_d, 1) * k) : TRUNK[t.species] || .15, top: num(t.h, 3) }, k && t.h < 4 && t.h > .8); }
  for (const s of arr(O.street)) if (isP(s.p)) { const z = arr(s.size), airy = AIRY.test(s.asset); if (z.length > 1) { const o = { id: s.asset, poly: box(s.p, z[0], z[1], s.rot), top: num(z[2], 1.5) }; if (airy) { if (o.top > 1) roofs.push(o); } else put(o); } else put(s.asset === 'bench' ? { id: s.asset, poly: box(s.p, 1.8, .6, s.rot), top: .8 } : { id: s.asset, c: s.p, r: POST[s.asset] || .09, top: num(s.h, 2) }, false); }
  for (const v of arr(O.vehicles_parked)) if (isP(v.p) && arr(v.size).length > 1) put({ id: v.type, poly: box(v.p, v.size[1], v.size[0], v.rot), top: num(v.size[2], 1.6) }); // size = length, width, height; the front looks along +y
  const G = grid(C, reach), low = G.draw(roofs); return { obstacles, rise: G.hills(low), over: G.hills(G.draw(crowns, low)), hit: (o, d, far = 600) => block(vols, o, d, far) };
}

/** nearest wall or roof of the volumes {P, z0, z1} on a ray */
function block(vols, o, d, far) {
  let best = Infinity; const ex = o[0] + d[0] * far, ey = o[1] + d[1] * far, x0 = Math.min(o[0], ex), x1 = Math.max(o[0], ex), y0 = Math.min(o[1], ey), y1 = Math.max(o[1], ey);
  for (const v of vols) {
    const b = v.box ||= bbox(v.P); if (b[0] > x1 || b[2] < x0 || b[1] > y1 || b[3] < y0) continue;
    for (let i = 0, j = v.P.length - 1; i < v.P.length; j = i++) { const t = segHit(o[0], o[1], ex, ey, v.P[j][0], v.P[j][1], v.P[i][0], v.P[i][1]) * far, z = o[2] + d[2] * t; if (t >= 0 && t < best && z > v.z0 && z < v.z1) best = t; }
    const t = d[2] < 0 ? (v.z1 - o[2]) / d[2] : -1; if (t > 0 && t < best && pip(v.P, o[0] + d[0] * t, o[1] + d[1] * t)) best = t;
  }
  return best;
}
/** Everything as smooth hills: its height + some air, falling off with a slope of about 45°. 0 where there is nothing. */
function grid([cx, cy], reach, C = 2, SLOPE = .95) {
  const n = Math.ceil((reach + 24) * 2 / C), x0 = cx - n * C / 2, y0 = cy - n * C / 2, a = SLOPE * C, d = a * Math.SQRT2;
  const far = (o, x, y) => { if (o.c) return Math.hypot(x - o.c[0], y - o.c[1]) - o.r; if (o.poly) return sdPoly(o.poly, x, y); const dx = o.b[0] - o.a[0], dy = o.b[1] - o.a[1], t = clamp(((x - o.a[0]) * dx + (y - o.a[1]) * dy) / (dx * dx + dy * dy || 1), 0, 1); return Math.hypot(x - o.a[0] - dx * t, y - o.a[1] - dy * t) - o.t / 2; };
  return {
    draw(list, base = null) {
      const H = base ? base.slice() : new Float32Array(n * n), cell = (v, o) => clamp(Math.floor((v - o) / C), 2, n - 3);
      for (const o of list) { const p = o.c || o.a || o.poly[0]; if (Math.hypot(p[0] - cx, p[1] - cy) > reach) continue; const b = o.c ? [o.c[0] - o.r, o.c[1] - o.r, o.c[0] + o.r, o.c[1] + o.r] : bbox(o.poly || [o.a, o.b]), h = o.top + clamp(.6 + (o.top - 2) * .25, .6, 1.8), i1 = cell(b[2] + 2.2, x0) + 1, j1 = cell(b[3] + 2.2, y0) + 1;
        for (let j = cell(b[1] - 2.2, y0); j <= j1; j++) for (let i = cell(b[0] - 2.2, x0); i <= i1; i++) if (h > H[j * n + i]) { const v = h - Math.max(0, far(o, x0 + i * C, y0 + j * C) - .8) * SLOPE; if (v > H[j * n + i]) H[j * n + i] = v; } }
      return H;
    },
    hills(R) { // cones by two sweeps over the grid, then crests and feet are rounded
      let H = R.slice(), Q = new Float32Array(n * n); const sweep = (q, s) => { const v = Math.max(H[q - s] - a, H[q - s * n] - a, H[q - s * n - s] - d, H[q - s * n + s] - d); if (v > H[q]) H[q] = v; };
      for (let j = 1; j < n - 1; j++) for (let i = 1; i < n - 1; i++) sweep(j * n + i, 1); for (let j = n - 2; j > 0; j--) for (let i = n - 2; i > 0; i--) sweep(j * n + i, -1);
      for (let k = 0; k < 2; k++) { for (let j = 1; j < n - 1; j++) for (let i = 1; i < n - 1; i++) { const q = j * n + i; Q[q] = H[q] * .25 + (H[q - 1] + H[q + 1] + H[q - n] + H[q + n]) * .125 + (H[q - n - 1] + H[q - n + 1] + H[q + n - 1] + H[q + n + 1]) * .0625; } [H, Q] = [Q, H]; }
      return (x, y) => { const u = (x - x0) / C, v = (y - y0) / C, i = Math.floor(u), j = Math.floor(v); if (!(i >= 0 && j >= 0 && i < n - 1 && j < n - 1)) return 0; const s = u - i, t = v - j, q = j * n + i; return (H[q] * (1 - s) + H[q + 1] * s) * (1 - t) + (H[q + n] * (1 - s) + H[q + n + 1] * s) * t; };
    },
  };
}
