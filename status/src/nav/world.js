// Walkable world: collision, routes, doors, stairs and floor heights, built from data/plan, data/layouts, data/furniture, data/site and, on the plaza and in the yard, data/instances.
// Pure geometry (no three.js, no DOM) so the same code is used by the app, the node tests and the tour validator. Every source is optional.
import { bbox, centroid, D2R, hull, innerPoint, lerp, pip, polyArea, sat, sdPoly, segDist, segHit, segT } from './math.js';
import { Lattice } from './grid.js';
import { loadPlan } from './plan.js';
import { survey } from './site.js';
import { around, dressed } from './around.js';
import { doorZones, inTheWay } from '../world/lib/fitout.js'; // the rule by which the furniture module leaves out extras (pure functions)

/** body radius per obstacle kind (m): people squeeze past chairs, not through walls; glass keeps the near plane clear */
export const BODY = { wall: .25, solid: .25, glass: .3, edge: .3, furn: .15, site: .25 };
export const EYE = 1.65, TALL = 1.4;
const arr = v => (Array.isArray(v) ? v : v && typeof v === 'object' ? Object.values(v) : []);
const isP = p => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1]);
const polyOK = P => Array.isArray(P) && P.length > 2 && P.every(isP);
const T = { x: 0, y: 0 }, DRESS = ['plaza_furniture', 'plaza_lights', 'plaza_trees', 'plaza_plants', 'site_yard', 'site_scrub', 'site_street', 'site_parked']; // lists of data/instances that stand on the ground outside

/** Fallback outlines (CONTRACT section 1) – used per level when the digitised plan is missing. */
export const FALLBACK = {
  outline: [[0, 0], [15.5, 0], [15.5, 2.2], [23.9, 2.2], [23.9, 0], [71, 0], [60.5, 27.3], [30.4, 27.3], [30.4, 38.3], [0, 27.07]],
  slab: [[0, 0], [71, 0], [60.5, 27.3], [32.55, 27.3], [32.55, 39.1], [0, 27.07]],
  // edge of the raised plaza and the two flights of steps at the W corner, measured in the architect's aerial render (±0.4 m); data/site replaces them
  plaza: [[-8.9, 24], [-8.9, 9], [-7.6, 1.4], [-4.3, -2.8], [-2.5, -4.6], [1.9, -5.3], [4.5, -5.5], [10.6, -4.2], [74, -4.5], [79, 0], [67, 33], [38, 46], [28, 44], [-6, 33]],
  steps: { bottom: [-4.8, -5.1], top: [-3.45, -3.75], run: 2.3 }, crossing: [[-8.9, -13.4], [-5.1, -9.2]], entrance: { c: [.05, 20.85], n: [-1, 0], w: 2.8 },
  // the STATUS slab sign at the steps and the totem in front of the SW glass (data/photogrammetry.json)
  signs: [[[1.8, -7.69], [3.79, -7.69], [3.79, -6.67], [1.8, -6.67]], [[13.74, -.87], [14.97, -.87], [14.97, -.13], [13.74, -.13]]],
  core: [[[8.1, 10.5], [15, 10.5], [15, 15], [8.1, 15]], [[17.4, 10.5], [23.85, 10.5], [23.85, 15.1], [17.4, 15.1]], [[8.1, 17.5], [15.1, 17.5], [15.1, 26.1], [8.1, 26.1]], [[17.9, 17.5], [23.85, 17.5], [23.85, 26.1], [17.9, 26.1]], [[41, 9.3], [51.7, 9.3], [51.7, 15.3], [41, 15.3]]],
};

/** walls that stick out of the slab (the screen beside the balcony) belong to the volume that cameras have to stay out of */
const wings = (plan, slab) => arr(plan.walls).filter(w => w.kind === 'ext_solid' && isP(w.a) && isP(w.b) && [w.a, w.b].some(p => { const d = sdPoly(slab, ...p); return d > .5 && d < 6; })).map(w => { const l = Math.hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]) || 1, x = -(w.b[1] - w.a[1]) / l * (w.t || .2) / 2, y = (w.b[0] - w.a[0]) / l * (w.t || .2) / 2; return [[w.a[0] - x, w.a[1] - y], [w.b[0] - x, w.b[1] - y], [w.b[0] + x, w.b[1] + y], [w.a[0] + x, w.a[1] + y]]; });

/** signed distance from (x,y) to an obstacle surface; T receives the unit direction pointing out of it */
function gap(o, x, y) {
  if (o.c) { const dx = x - o.c[0], dy = y - o.c[1], d = Math.hypot(dx, dy) || 1e-9; T.x = dx / d; T.y = dy / d; return d - o.r; }
  const P = o.P; let best = Infinity, bx = 0, by = 0, ex = 0, ey = 0;
  for (let i = 0, j = P.length - 1; i < P.length; j = i++) {
    const a = P[j], b = P[i], t = segT(a[0], a[1], b[0], b[1], x, y), px = a[0] + (b[0] - a[0]) * t, py = a[1] + (b[1] - a[1]) * t, d = (px - x) ** 2 + (py - y) ** 2;
    if (d < best) { best = d; bx = px; by = py; ex = b[0] - a[0]; ey = b[1] - a[1]; }
  }
  const d = Math.sqrt(best), s = pip(P, x, y) ? -1 : 1;
  if (d < 1e-7) { const l = Math.hypot(ex, ey) || 1; T.x = ey / l; T.y = -ex / l; return 0; } // on the edge: outward normal of a CCW polygon
  T.x = (x - bx) / d * s; T.y = (y - by) / d * s; return d * s;
}

export class Obstacles {
  constructor(cell = 1.5) { this.cell = cell; this.grid = new Map(); this.items = []; this.tick = 0; this.rev = 0; }
  key(i, j) { return i * 73856093 ^ j * 19349663; }
  _put(o) { this.rev++;
    const c = this.cell, [a, b, d, e] = o.box; this.items.push(o); o.tick = 0;
    for (let i = Math.floor((a - .35) / c); i <= Math.floor((d + .35) / c); i++) for (let j = Math.floor((b - .35) / c); j <= Math.floor((e + .35) / c); j++) { const k = this.key(i, j); let g = this.grid.get(k); if (!g) this.grid.set(k, g = []); g.push(o); }
    return o;
  }
  /** `top` = height above the floor (m); a flying camera at eye level only cares about what is taller than TALL */
  add(kind, P, id = null, tag = null, top = kind === 'edge' ? 1.1 : 9) { if (!polyOK(P)) return null; if (polyArea(P) < 0) P = [...P].reverse(); return this._put({ kind, P, id, tag, top, box: bbox(P) }); }
  circle(kind, c, r, id = null, tag = null, top = 9) { return isP(c) && r > 0 ? this._put({ kind, c, r, id, tag, top, box: [c[0] - r, c[1] - r, c[0] + r, c[1] + r] }) : null; }
  /** straight wall piece with square ends */
  bar(kind, ax, ay, bx, by, t, id = null, tag = null, top) { const l = Math.hypot(bx - ax, by - ay); if (l < .02) return null; const nx = -(by - ay) / l * t / 2, ny = (bx - ax) / l * t / 2; return this.add(kind, [[ax - nx, ay - ny], [bx - nx, by - ny], [bx + nx, by + ny], [ax + nx, ay + ny]], id, tag, top); }
  drop(tag) { this.rev++; this.items = this.items.filter(o => o.tag !== tag); for (const [k, g] of this.grid) { const h = g.filter(o => o.tag !== tag); if (h.length !== g.length) this.grid.set(k, h); } }
  near(x0, y0, x1, y1, fn) {
    const c = this.cell, t = ++this.tick;
    for (let i = Math.floor(x0 / c); i <= Math.floor(x1 / c); i++) for (let j = Math.floor(y0 / c); j <= Math.floor(y1 / c); j++) { const g = this.grid.get(this.key(i, j)); if (g) for (const o of g) if (o.tick !== t) { o.tick = t; if (o.box[0] <= x1 && o.box[2] >= x0 && o.box[1] <= y1 && o.box[3] >= y0) fn(o); } }
  }
}

const rotBox = (c, w, d, rot) => { const a = rot * D2R, cx = Math.cos(a), sx = Math.sin(a); return [[-w / 2, -d / 2], [w / 2, -d / 2], [w / 2, d / 2], [-w / 2, d / 2]].map(([x, y]) => [c[0] + x * cx - y * sx, c[1] + x * sx + y * cx]); };
/** the parts of [0,L] that remain after removing the cuts */
const spans = (L, cuts) => { let s = [[0, L]]; for (const [a, b] of cuts) s = s.flatMap(([p, q]) => (b <= p || a >= q ? [[p, q]] : [[p, a], [b, q]].filter(([u, v]) => v - u > .02))); return s; };

export class LevelWorld {
  /** @param def levels.json entry, @param plan data/plan/Lxx.json or null */
  constructor(def, plan, { ground = null, h = def.h } = {}) {
    this.id = def.id; this.ffl = def.ffl; this.h = h; this.def = def; this.plan = plan || {}; this.fallback = !plan; this.ground = ground; this.obs = new Obstacles(); this.doors = []; this.stairs = []; this.elevators = []; this.offices = [];
    const p = this.plan; this.outline = polyOK(p.outline) ? p.outline : FALLBACK.outline;
    this.edge = polyOK(p.slab?.outer) ? p.slab.outer : p.outline || FALLBACK.slab; // walkable limit of upper floors
    this.rooms = arr(p.rooms).filter(r => polyOK(r.poly)); this.open = def.id === 'L00'; // the ground floor continues outdoors
    this.bounds = this.open ? [-95, -95, 170, 135] : bbox(this.edge);
    const walls = arr(p.walls).filter(w => isP(w.a) && isP(w.b)), fac = arr(p.facade).filter(f => isP(f.a) && isP(f.b));
    // a punched façade is also in the plan as a solid wall: its windows are holes in that wall (glass is added below), so that one can look and fly through
    this.windows = fac.flatMap(f => { const l = Math.hypot(f.b[0] - f.a[0], f.b[1] - f.a[1]) || 1, u = [(f.b[0] - f.a[0]) / l, (f.b[1] - f.a[1]) / l]; return arr(f.windows).filter(q => q.s1 > q.s0 && (q.sill ?? 0) < 1.3 && (q.head ?? 3) > 1.75).map(q => { const s = (q.s0 + q.s1) / 2; return { c: [f.a[0] + u[0] * s, f.a[1] + u[1] * s], u, w: q.s1 - q.s0 - .1, id: f.id }; }); });
    for (const d of arr(p.doors)) this._door(d, walls);
    for (const f of fac) for (const d of arr(f.doors)) { if (isP(d.c)) this._door(d, [f], f); else { const L = Math.hypot(f.b[0] - f.a[0], f.b[1] - f.a[1]), s0 = d.s0 ?? (d.s ?? 0) - (d.w || 1) / 2, s1 = d.s1 ?? s0 + (d.w || 1), m = (s0 + s1) / 2 / L; this._door({ ...d, c: [lerp(f.a[0], f.b[0], m), lerp(f.a[1], f.b[1], m)], w: s1 - s0 }, [f], f); } }
    for (const w of walls) this._wall(w.kind === 'partition_glass' ? 'glass' : w.kind === 'parapet' ? 'edge' : 'wall', w.a, w.b, w.t || .1, w.id);
    for (const f of fac) { // a/b = outer face; the wall is `depth` thick behind it
      const D = f.depth || 0, dx = f.b[0] - f.a[0], dy = f.b[1] - f.a[1], l = Math.hypot(dx, dy) || 1; let n = [dy / l, -dx / l]; if (!pip(this.outline, f.a[0] + dx / 2 + n[0] * .6, f.a[1] + dy / 2 + n[1] * .6)) n = [-n[0], -n[1]];
      const q = v => [v[0] + n[0] * D / 2, v[1] + n[1] * D / 2]; this._wall('glass', q(f.a), q(f.b), D || f.t || .12, f.id); }
    for (const s of arr(p.solids)) { const k = s.kind === 'planter' ? 'edge' : 'solid'; if (polyOK(s.poly)) this._solid(k, s.poly, s.id); else if (isP(s.c)) this.obs.circle(k, s.c, s.r || .3, s.id); }
    for (const e of arr(p.elevators)) { const P = polyOK(e.shaft) ? e.shaft : e.car; if (polyOK(P)) this.obs.add('solid', P, e.id); this._elevator(e); }
    for (const r of this.rooms) if (r.kind === 'shaft') this.obs.add('solid', r.poly, r.id);
    for (const s of arr(p.stairs)) this._stairs(s);
    if (this.fallback) { for (const c of FALLBACK.core) this.obs.add('solid', c, 'core'); if (!this.open) this._loop('glass', this.outline, .1); }
    else if (!this.open) this._loop('edge', this.edge, .06); else if (!fac.length) this._loop('glass', this.outline, .1);
  }
  _loop(kind, P, t) { for (let i = 0, j = P.length - 1; i < P.length; j = i++) this._wall(kind, P[j], P[i], t, 'edge'); }
  _door(d, lines, host, tag = null) {
    if (!isP(d.c)) return; const w = Math.max(.6, d.w || .9); let l = lines.find(l => l.id !== undefined && l.id === d.wall) || host;
    if (!l) { let bd = .6; for (const q of lines) { const g = segDist(q.a[0], q.a[1], q.b[0], q.b[1], d.c[0], d.c[1]) - (q.t || .1) / 2; if (g < bd) { bd = g; l = q; } } }
    let ux = 1, uy = 0; const ref = isP(d.hinge) && Math.hypot(d.c[0] - d.hinge[0], d.c[1] - d.hinge[1]) > .2 ? [d.hinge, d.c] : l ? [l.a, l.b] : null;
    if (l) { ux = l.b[0] - l.a[0]; uy = l.b[1] - l.a[1]; } else if (ref) { ux = ref[1][0] - ref[0][0]; uy = ref[1][1] - ref[0][1]; }
    const n = Math.hypot(ux, uy) || 1; ux /= n; uy /= n;
    this.doors.push({ id: d.id || `d${this.doors.length}`, kind: d.kind || 'single', c: d.c, w, u: [ux, uy], n: [-uy, ux], t: l?.t || .12, pass: d.kind !== 'elevator' && d.pass !== false && !(d.leaf ? d.leaf === 'cupboard' : this._cupboard(d.c, [-uy, ux], l?.t || .12)), auto: /revolv|slid|auto/.test(d.kind || ''), open: false, tag });
  }
  /** a door that only leads into a duct, a meter cupboard or a shaft stays shut */
  _cupboard(c, n, t) { for (const k of [1, -1]) { const r = this.roomAt(c[0] + n[0] * k * (t / 2 + .22), c[1] + n[1] * k * (t / 2 + .22)); if (r && (r.kind === 'shaft' || r.kind === 'utility') && Math.abs(polyArea(r.poly)) < 14) return true; } return false; }
  _cuts(a, b, t, id, kind) {
    const L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L, cuts = [];
    for (const d of this.doors) if (d.pass) { const rx = d.c[0] - a[0], ry = d.c[1] - a[1], s = rx * ux + ry * uy, off = Math.abs(-rx * uy + ry * ux); if (off < t / 2 + .22 && s > -d.w && s < L + d.w && Math.abs(ux * d.u[1] - uy * d.u[0]) < .3) cuts.push([s - d.w / 2, s + d.w / 2]); }
    if (kind === 'wall') for (const q of this.windows) { const rx = q.c[0] - a[0], ry = q.c[1] - a[1], s = rx * ux + ry * uy; if (Math.abs(-rx * uy + ry * ux) < t / 2 + .22 && s > -q.w && s < L + q.w && Math.abs(ux * q.u[1] - uy * q.u[0]) < .1) cuts.push([s - q.w / 2, s + q.w / 2]); }
    return [L, ux, uy, cuts];
  }
  _wall(kind, a, b, t, id, tag) { const [L, ux, uy, cuts] = this._cuts(a, b, t, id, kind); for (const [s, e] of spans(L, cuts)) this.obs.bar(kind, a[0] + ux * s, a[1] + uy * s, a[0] + ux * e, a[1] + uy * e, t, id, tag); }
  /** digitised cores can cover a door opening: cut the opening's rectangle out by splitting along the wall direction */
  _solid(kind, P, id) { this.obs.add(kind, P, id); }
  _elevator(e) {
    const c = isP(e.door?.[0]) && isP(e.door?.[1]) ? [(e.door[0][0] + e.door[1][0]) / 2, (e.door[0][1] + e.door[1][1]) / 2] : null, S = polyOK(e.shaft) ? centroid(e.shaft) : polyOK(e.car) ? centroid(e.car) : null; if (!c || !S) return;
    const ux = e.door[1][0] - e.door[0][0], uy = e.door[1][1] - e.door[0][1], l = Math.hypot(ux, uy) || 1; let n = [-uy / l, ux / l]; if ((c[0] - S[0]) * n[0] + (c[1] - S[1]) * n[1] < 0) n = [-n[0], -n[1]];
    this.elevators.push({ id: e.id || `el${this.elevators.length}`, c, n, w: l, stand: [c[0] + n[0] * .95, c[1] + n[1] * .95] });
  }

  // --- stairs: flights are ramps; the walker's current height picks the turn of the staircase it is on ------------------------------------
  _stairs(s) {
    if (!polyOK(s.poly)) return; const st = { id: s.id || `st${this.stairs.length}`, poly: s.poly, flights: [], ok: false }; this.stairs.push(st);
    const fl = arr(s.flights).map(f => (polyOK(f) ? { poly: f } : f)).map(f => { // drawn riser lines: a ramp through the middle of the risers
      const t = arr(f?.treads).filter(q => isP(q?.[0]) && isP(q?.[1])).map(q => [(q[0][0] + q[1][0]) / 2, (q[0][1] + q[1][1]) / 2]); if (t.length < 2 || isP(f.a)) return f; if (isP(f.up) && (t[t.length - 1][0] - t[0][0]) * f.up[0] + (t[t.length - 1][1] - t[0][1]) * f.up[1] < 0) t.reverse();
      const p = t[0], q = t[t.length - 1], l = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1, g = (f.going || l / (t.length - 1)) / 2 / l, dx = (q[0] - p[0]) * g, dy = (q[1] - p[1]) * g; return { ...f, a: [p[0] - dx, p[1] - dy], b: [q[0] + dx, q[1] + dy], w: f.width || f.w || Math.hypot(f.treads[0][1][0] - f.treads[0][0][0], f.treads[0][1][1] - f.treads[0][0][1]) }; }).filter(f => f && (polyOK(f.poly) || (isP(f.a) && isP(f.b))));
    for (const f of fl) {
      let a = f.a, b = f.b, w = f.w || f.width || 1.2; const P = polyOK(f.poly) ? f.poly : null;
      if (!(isP(a) && isP(b))) { // axis = direction_up (of the flight, else ± the staircase direction), length = extent along it
        const D = isP(f.direction_up) ? f.direction_up : isP(f.up) ? f.up : isP(s.direction_up) ? s.direction_up : [0, 1], m = Math.hypot(...D) || 1, d = [D[0] / m, D[1] / m], c = centroid(P), q = P.map(p => (p[0] - c[0]) * d[0] + (p[1] - c[1]) * d[1]), lo = Math.min(...q), hi = Math.max(...q);
        a = [c[0] + d[0] * lo, c[1] + d[1] * lo]; b = [c[0] + d[0] * hi, c[1] + d[1] * hi]; const e = P.map(p => -(p[0] - c[0]) * d[1] + (p[1] - c[1]) * d[0]); w = Math.max(...e) - Math.min(...e); f._sided = !isP(f.direction_up) && !isP(f.up);
      }
      st.flights.push({ a, b, w, L: Math.hypot(b[0] - a[0], b[1] - a[1]), z0: f.z0 ?? f.from_z ?? null, z1: f.z1 ?? f.to_z ?? null, risers: f.risers || 0, fixed: arr(f.treads).length > 1, sided: f._sided });
    }
    const F = st.flights; if (!F.length) { this.obs.add('solid', s.poly, st.id); return; }
    // consecutive flights of a dog-leg stair run in opposite directions: the end of one is next to the start of the following one
    for (let i = 1; i < F.length; i++) { const p = F[i - 1], q = F[i], e = p.b; if (q.z0 === null && !q.fixed && Math.hypot(q.b[0] - e[0], q.b[1] - e[1]) < Math.hypot(q.a[0] - e[0], q.a[1] - e[1])) [q.a, q.b] = [q.b, q.a]; }
    if (F.some(f => f.z0 === null)) { const n = F.length, N = F.every(f => f.risers) ? F.reduce((t, f) => t + f.risers, 0) : 0, len = F.reduce((t, f) => t + f.L, 0); st.turns = Math.max(1, Math.round(N ? this.h / (N * .168) : n === 1 ? 1 : this.h / (2.02 * n))); st.rise = this.h / st.turns; let z = 0; for (const f of F) { f.z0 = z; z += st.rise * (N ? f.risers / N : f.L / len); f.z1 = z; } } else { st.rise = Math.max(...F.map(f => f.z1)); st.turns = Math.max(1, Math.round(this.h / st.rise)); }
    for (const f of F) { f.u = [(f.b[0] - f.a[0]) / f.L, (f.b[1] - f.a[1]) / f.L]; }
    st.ok = true;
    // the open well between two parallel flights
    for (let i = 1; i < F.length; i++) { const p = F[i - 1], q = F[i], n = [-p.u[1], p.u[0]], off = (q.a[0] - p.a[0]) * n[0] + (q.a[1] - p.a[1]) * n[1], g = Math.abs(off) - (p.w + q.w) / 2; if (p.u[0] * q.u[0] + p.u[1] * q.u[1] < -.9 && Math.abs(off) > .5) { const m = Math.sign(off) * (p.w / 2 + g / 2), c0 = [p.a[0] + n[0] * m, p.a[1] + n[1] * m], c1 = [p.b[0] + n[0] * m, p.b[1] + n[1] * m]; this.obs.bar('edge', ...c0, ...c1, Math.max(.06, g), st.id); } }
  }
  /** candidate floor heights (relative to ffl) at a point of a staircase; null = not on it */
  stairZ(x, y, z) {
    for (const st of this.stairs) {
      if (!st.ok || !pip(st.poly, x, y)) continue; let best = null, bd = Infinity; const base = [];
      for (const f of st.flights) { const s = (x - f.a[0]) * f.u[0] + (y - f.a[1]) * f.u[1], o = Math.abs(-(x - f.a[0]) * f.u[1] + (y - f.a[1]) * f.u[0]); if (o <= f.w / 2 + .12) base.push(lerp(f.z0, f.z1, sat(s / f.L))); }
      if (!base.length) for (const f of st.flights) { base.push(f.z0, f.z1); } // landings
      // base = height within one turn (0..rise); above the floor the turns of this storey, below it those of the storey underneath
      const up = this.next ? st.turns : 0, lowT = this.prev ? this.prev.turns(st) : 0, lowR = lowT ? this.prev.h / lowT : 0, T_ = q => { const d = Math.abs(q - z); if (d < bd) { bd = d; best = q; } };
      for (const b of base) { const f = b / st.rise; for (let k = 0; k < up; k++) T_(b + k * st.rise); for (let k = 1; k <= lowT; k++) T_((f - k) * lowR); if (f < 1e-6 || f > 1 - 1e-6) T_(0); }
      return best ?? 0;
    }
    return null;
  }
  /** turns of the staircase that stands at the same place on this storey */
  turns(st) { const c = centroid(st.poly), o = this.stairs.find(s => s.ok && pip(s.poly, ...c)); return o ? o.turns : 0; }
  /** floor height relative to ffl at (x,y) for a walker whose feet are at z (relative) */
  floorZ(x, y, z = 0) { const s = this.stairZ(x, y, z); if (s !== null) return s; return this.open && this.ground && !pip(this.outline, x, y) ? this.ground(x, y) : 0; }

  // --- fit-out ------------------------------------------------------------------------------------------------------------------------------
  /** (re)build partitions, doors and furniture of one office; layout = {walls, doors, items} or null */
  setFitout(office, layout, catalog) {
    this.version = (this.version || 0) + 1; this.obs.drop(office); this.doors = this.doors.filter(d => d.tag !== office); if (!layout) return; const walls = arr(layout.walls).filter(w => isP(w.a) && isP(w.b));
    for (const d of arr(layout.doors)) this._door(d, walls, null, office);
    for (const w of walls) this._wall(w.kind === 'partition_glass' ? 'glass' : 'wall', w.a, w.b, w.t || .08, w.id, office);
    for (const it of arr(layout.items)) this.addItem(it, catalog, office);
    const more = arr(layout.extras); if (more.length) { this._zones ||= doorZones([...arr(this.plan.doors), ...arr(this.plan.facade).flatMap(f => arr(f.doors))]); const Z = [...this._zones, ...doorZones(layout.doors)]; for (const it of more) if (!inTheWay(it, Z, catalog?.[it?.id])) this.addItem(it, catalog, office); } // plants and the like; what stands in a door is not shown either
  }
  addItem(it, catalog, tag) {
    const c = catalog?.[it?.id], k0 = it?.s || 1, s = c?.size?.map(v => v * k0); if (!s || !isP(it.p)) return; const z = it.z || 0, [w, d] = it.wd || s, top = z + s[2]; // wd = final size, s = scale of the asset
    if (/^(lamp|chandelier|diffuser|duct|door_|elevator_door|wall_art|mirror|tv_wall|whiteboard|rug|kitchen_wall|mamad_window|hand_dryer|grab_bars)/.test(it.id) || z > 1.3 || top < .16 || (z > .4 && s[2] < .6)) return; // nothing to bump into (or it stands on something that is already there)
    const k = /^(parasol)/.test(it.id) ? .1 : /^(plant_|lobby_olive|floor_lamp|coat|exam_lamp)/.test(it.id) ? .6 : 1; // canopies are wider than their pot
    if (k < 1 || /round|pouf|stool|_table_[ls]$/.test(it.id)) this.obs.circle('furn', it.p, Math.min(w, d) / 2 * k, it.id, tag, top); else this.obs.add('furn', rotBox(it.p, w * .96, d * .96, it.rot || 0), it.id, tag, top);
  }

  // --- queries ------------------------------------------------------------------------------------------------------------------------------
  inBounds(x, y) { return this.open ? x > this.bounds[0] && y > this.bounds[1] && x < this.bounds[2] && y < this.bounds[3] : pip(this.edge, x, y); }
  /** free distance around a standing person (negative = overlapping), capped at max */
  room(x, y, max = .8, fly = false) { if (!this.inBounds(x, y)) return -1; let m = max; const r = max + .3; this.obs.near(x - r, y - r, x + r, y + r, o => { if (fly && o.top < TALL) return; const g = gap(o, x, y) - BODY[o.kind]; if (g < m) m = g; }); return m; }
  /** distance to the nearest surface (for the near plane), capped at max */
  clearance(x, y, max = 2, eye = EYE) { let m = max; this.obs.near(x - max, y - max, x + max, y + max, o => { if (o.top < eye - .4) return; const g = gap(o, x, y); if (g < m) m = g; }); return m; }
  free(x, y, fly = false) { return this.room(x, y, .02, fly) >= -1e-3; }
  /** resolve overlaps; returns false when wedged */
  push(p) {
    for (let k = 0; k < 14; k++) { let w = 1e-4, nx = 0, ny = 0; const { x, y } = p; this.obs.near(x - .35, y - .35, x + .35, y + .35, o => { const g = BODY[o.kind] - gap(o, x, y); if (g > w) { w = g; nx = T.x; ny = T.y; } }); if (w <= 1e-4) return this.inBounds(p.x, p.y); p.x += nx * (w + 2e-5); p.y += ny * (w + 2e-5); }
    return this.free(p.x, p.y);
  }
  /** move with sliding; the position never ends inside anything and never crosses a wall */
  move(p, dx, dy) {
    const n = Math.max(1, Math.ceil(Math.hypot(dx, dy) / .07)), q = { x: p.x, y: p.y };
    for (let i = 0; i < n; i++) {
      q.x = p.x + dx / n; q.y = p.y + dy / n; const ok = this.push(q) && Math.hypot(q.x - p.x, q.y - p.y) < .2 && !this.blocked(p.x, p.y, q.x, q.y);
      if (ok) { p.x = q.x; p.y = q.y; } else break;
    }
    return p;
  }
  /** does the straight line p→q hit anything (of the given kinds)? */
  blocked(ax, ay, bx, by, kinds = null, fly = false) { return this.ray(ax, ay, bx - ax, by - ay, 1, kinds, fly) < 1; }
  /** first hit along p + t·d, t in 0..tmax (returns tmax when free) */
  ray(ax, ay, dx, dy, tmax = 1, kinds = null, fly = false) {
    let t = tmax; const bx = ax + dx * tmax, by = ay + dy * tmax, L = Math.hypot(dx, dy) * tmax, n = Math.max(1, Math.ceil(L / 6));
    for (let k = 0; k < n; k++) { // march in chunks so that long rays touch few cells
      const x0 = lerp(ax, bx, k / n), y0 = lerp(ay, by, k / n), x1 = lerp(ax, bx, (k + 1) / n), y1 = lerp(ay, by, (k + 1) / n);
      this.obs.near(Math.min(x0, x1), Math.min(y0, y1), Math.max(x0, x1), Math.max(y0, y1), o => {
        if ((kinds && !kinds.includes(o.kind)) || (fly && o.top < TALL)) return;
        if (o.c) { const fx = ax - o.c[0], fy = ay - o.c[1], A = dx * dx + dy * dy, B = fx * dx + fy * dy, C = fx * fx + fy * fy - o.r * o.r, D = B * B - A * C; if (D > 0 && A) { const h = (-B - Math.sqrt(D)) / A; if (h >= 0 && h < t) t = h; } return; }
        for (let i = 0, j = o.P.length - 1; i < o.P.length; j = i++) { const h = segHit(ax, ay, bx, by, ...o.P[j], ...o.P[i]); if (h >= 0 && h * tmax < t) t = h * tmax; }
      }); if (t < tmax * (k + 1) / n) break;
    }
    return t;
  }
  /** nearest free standing point */
  nearestFree(x, y, max = 6, fly = false) {
    if (this.free(x, y, fly)) return [x, y];
    for (let r = .1; r <= max; r += .1 + r * .04) { let best = null, bs = -Infinity; const n = Math.ceil(r * 22) + 8; for (let i = 0; i < n; i++) { const a = i / n * 2 * Math.PI, px = x + Math.cos(a) * r, py = y + Math.sin(a) * r, m = this.room(px, py, .3, fly); if (m >= 0) { const s = m - (this.blocked(x, y, px, py, ['wall', 'glass']) ? .5 : 0); if (s > bs) { bs = s; best = [px, py]; } } } if (best) return best; }
    return null;
  }
  roomAt(x, y) { let best = null, ba = Infinity; for (const r of this.rooms) if (pip(r.poly, x, y)) { const a = Math.abs(polyArea(r.poly)); if (a < ba) { ba = a; best = r; } } return best; }
  officeAt(x, y) { for (const o of this.offices) if (pip(o.poly, x, y)) return o; return null; }
  indoors(x, y) { return pip(this.outline, x, y); }

  // --- routes ------------------------------------------------------------------------------------------------------------------------------
  /** through doors, keeping to the middle of corridors, then relaxed into a smooth line that keeps its clearance → [[x,y],…] or null. fly = a camera at
   *  eye height: only walls, glass and tall furniture are in the way. Long ways outdoors are searched on a coarser lattice first. */
  route(ax, ay, bx, by, { step = .25, fly = false } = {}) {
    const A = this.nearestFree(ax, ay, 6, fly), B = this.nearestFree(bx, by, 6, fly); if (!A || !B) return null; const d = Math.hypot(A[0] - B[0], A[1] - B[1]), fine = this.lattice(fly), ok = fine.has(A) && fine.has(B), greed = this.open && d > 18 ? 1.4 : 1; let P; // a long way outdoors: good enough is good enough
    if (this.open && (!ok || d > 45)) P = this.lattice(fly, true).find(A, B, greed); if (!P && ok) P = fine.find(A, B, greed); return P ? this.relax(P, step, 160, fly) : null;
  }
  /** prepare fast route searches, about `ms` milliseconds per call, free when done */
  warm(ms) { return this.lattice(false).warm(ms) && this.lattice(true).warm(ms); }
  /** cached clearances: 22 cm around the building, 42 cm for the whole site */
  lattice(fly = false, coarse = false) { const k = (fly ? 1 : 0) + (coarse ? 2 : 0), G = (this._lat ||= [])[k]; if (G && G.rev === this.obs.rev) return G; const b = this.bounds, near = bbox(this.edge); return (this._lat[k] = new Lattice(this, coarse ? .42 : .22, fly, coarse || !this.open ? b : [Math.max(b[0], near[0] - 26), Math.max(b[1], near[1] - 26), Math.min(b[2], near[2] + 22), Math.min(b[3], near[3] + 22)])); }
  relax(path, step = .25, iters = 160, fly = false) {
    const sample = (Q, ds) => { const S = [0]; for (let i = 1; i < Q.length; i++) S.push(S[i - 1] + Math.hypot(Q[i][0] - Q[i - 1][0], Q[i][1] - Q[i - 1][1])); const T = S[S.length - 1], n = Math.max(1, Math.round(T / ds)), P = []; let k = 1; for (let i = 0; i <= n; i++) { const s = T * i / n; while (k < Q.length - 1 && S[k] < s) k++; const t = (s - S[k - 1]) / (S[k] - S[k - 1] || 1); P.push([lerp(Q[k - 1][0], Q[k][0], Math.min(1, t)), lerp(Q[k - 1][1], Q[k][1], Math.min(1, t))]); } return P; };
    const pull = (P, n, keep) => { const room = P.map(p => this.room(p[0], p[1], .3, fly)); for (let k = 0; k < n; k++) for (let i = 1; i < P.length - 1; i++) { const p = P[i], x = p[0] + .5 * ((P[i - 1][0] + P[i + 1][0]) / 2 - p[0]), y = p[1] + .5 * ((P[i - 1][1] + P[i + 1][1]) / 2 - p[1]), r = this.room(x, y, .3, fly); if (r >= Math.min(keep, room[i])) { p[0] = x; p[1] = y; room[i] = r; } } return P; }; // it may approach obstacles, but only down to `keep` m of spare room
    return pull(sample(pull(sample(path, step * 2), Math.ceil(iters / 4), .22), step), 12, .14); // twice the spacing: a quarter of the passes
  }
}

/** All levels + the building envelope. `load(path)` → parsed JSON or null (never throws). */
export class World {
  constructor({ levels, offices = [], load, layoutOf = () => null, turn = null /* phones: resolves with the next picture */ }) {
    this.turn = turn; this.defs = levels.levels; this.byId = Object.fromEntries(this.defs.map(d => [d.id, d])); this.offices = offices || []; this.load = load; this.layoutOf = layoutOf; this.lv = {}; this.pending = {}; this.rims = {}; this.catalog = null; this.siteReady = null;
    // every height comes from data/levels.json; what the file leaves out is derived from its storeys
    const D = this.defs, last = D[D.length - 1]; this.roof = (this.byId.L11 || last).ffl; this.top = Math.max(levels.tower_top ?? last.ffl + last.h, this.roof + 1.2) + .3; this.slab = levels.slab ?? .35; this.ceil = levels.ceiling ?? last.h - 1; this.kerb = levels.sidewalk_w_corner ?? -1; this.rail = levels.roof_balustrade_h ?? 1.1;
    this.outlines = [FALLBACK.slab]; this._ground = null; this.midZ = this.roof * .46; this.home = [35, 13, this.midZ];
  }
  office(id) { return this.offices.find(o => o.id === id) || null; }
  officesOn(level) { return this.offices.filter(o => o.level === level); }
  /** phones: what is known of a storey that nobody has entered, its outline (limits of the camera, middle of the floor). With its walls, doors and furniture one takes about 1 MB in 50,000 objects, and all of them were a quarter of what the page held */
  async rim(id) {
    const def = this.byId[id]; if (!def || this.lv[id] || this.pending[id] || this.rims[id]) return; const plan = await loadPlan(this.load, id, def.plan || id); if (!plan || this.lv[id]) return;
    const o = this.rims[id] = polyOK(plan.outline) ? plan.outline : FALLBACK.outline, e = polyOK(plan.slab?.outer) ? plan.slab.outer : o; if (id !== 'L11') this.outlines.push(e, o, ...(id === 'L00' ? [] : wings(plan, e)));
  }
  /** load one storey (idempotent) */
  level(id) {
    if (this.lv[id]) return Promise.resolve(this.lv[id]); if (this.pending[id]) return this.pending[id]; const def = this.byId[id]; if (!def) return Promise.resolve(null);
    return this.pending[id] = (async () => {
      const src = def.plan || id, [plan, lay, cat] = await Promise.all([loadPlan(this.load, id, src), this.load(`data/layouts/${src}.json`), this.catalog || this.load('data/furniture.json').then(c => c || this.load('data/furniture_catalog.json'))]); this.catalog = cat; if (id === 'L00') await this.site();
      const w = new LevelWorld(def, plan, { ground: id === 'L00' ? (x, y) => this.ground(x, y) : null }); w.offices = this.officesOn(id).filter(o => polyOK(o.poly)); w.layouts = lay || {}; w.src = src;
      const kinds = () => w.offices.map(o => this.layoutOf(o.id)).join(), was = kinds(); let t = performance.now(); for (const o of w.offices) { if (this.turn && performance.now() - t > 3) { await this.turn(); t = performance.now(); } this.fit(w, o.id); } if (kinds() !== was) for (const o of w.offices) this.fit(w, o.id); /* chosen in between */ const c = w.layouts._common || w.layouts.common; if (c) w.setFitout('_common', c.plan || c, cat); for (const it of arr(plan?.fixtures)) w.addItem(it, cat, '_fix'); for (const q of arr(plan?.symbols)) if (polyOK(q.poly) && /vanity|counter|desk|bench|kitchen|sink|toilet/.test(q.name || q.id)) w.obs.add('furn', q.poly, q.name, '_fix', .9); if (id === 'L00') this._siteObstacles(w);
      if (plan) { const e = polyOK(plan.slab?.outer) ? plan.slab.outer : w.outline; if (id !== 'L11') this.outlines.push(e, w.outline, ...(id === 'L00' ? [] : wings(plan, e))); } this.lv[id] = w; delete this.pending[id]; this._link(); return w;
    })();
  }
  _link() { this.defs.forEach((d, i) => { const w = this.lv[d.id]; if (w) { w.prev = this.lv[this.defs[i - 1]?.id] || null; w.next = this.lv[this.defs[i + 1]?.id] || null; } }); }
  /** rebuild an office's obstacles after a layout change */
  fit(w, officeId) { const no = officeId.split('-')[1], L = w.layouts[officeId] || w.layouts[`${w.src}-${no}`]; if (!L) return; const k = this.layoutOf(officeId) || this.office(officeId)?.layout_default || 'plan'; w.setFitout(officeId, L[k] || L.plan || null, this.catalog); }
  refit(officeId) { const w = this.lv[officeId?.split('-')[0]]; if (w) this.fit(w, officeId); }

  // --- outdoors ------------------------------------------------------------------------------------------------------------------------------
  async site() {
    return this.siteReady ||= (async () => {
      const [gr, lv, ob, wk, all, cat, ...more] = await Promise.all([...['ground', 'levels', 'obstacles', 'walk', 'objects'].map(n => `data/site/${n}.json`), 'data/furniture.json', ...DRESS.map(n => `data/instances/${n}.json`)].map(p => this.load(p))); this.siteData = { ground: gr, levels: lv, obstacles: ob, walk: wk };
      const grid = groundFrom(wk) || groundFrom(lv), S = this.survey = gr ? survey(gr, { kerb: this.kerb, model: refModel(lv) }) : null; this._ground = S ? (x, y) => S.height(x, y) ?? grid?.(x, y) : grid; this.near = around(dressed(all, more.flatMap(j => arr(j?.items)), cat, (x, y) => this.ground(x, y))); return this.siteData;
    })();
  }
  /** outdoor ground height; without site data: plaza 0.00, dropping to the pavement over the run of the corner steps */
  ground(x, y) { const g = this._ground?.(x, y); if (g !== null && g !== undefined && Number.isFinite(g)) return g; return this.kerb * sat(sdPoly(this.survey?.plaza || FALLBACK.plaza, x, y) / FALLBACK.steps.run); }
  /** how far above the ground a moving camera has to stay to clear the neighbours' roofs, fences and parked cars (0 = nothing there) */
  rise(x, y) { return this.near ? this.near.rise(x, y) : 0; }
  /** the architect's scene is flat, so a matched camera can lie inside a real slope: an eye less than .6 m above the ground or floor is lifted to 1.5 m above it. Its place and
   *  direction stay, and with the principal point also the line of the horizon in the picture */
  footing(s) { const [x, y, z] = s.eye, d = this.inside(x, y, z), up = (d ? d.ffl : this.ground(x, y)) + 1.5 - z; return up > .9 ? { ...s, eye: [x, y, z + up], look: [s.look[0], s.look[1], s.look[2] + up] } : s; }
  /** height of a point between storeys: z(6) = floor 6, z(6.5) = half a storey above it */
  z(k) { const i = Math.max(0, Math.min(this.defs.length - 1, Math.floor(k))), d = this.defs[i]; return d.ffl + (k - i) * d.h; }
  _siteObstacles(w) {
    const S = this.siteData || {}; if (!S.obstacles) for (const P of FALLBACK.signs.slice(this.survey ? 1 : 0)) w.obs.add('site', P, 'sign'); const list = [...arr(this.survey?.obstacles), ...arr(this.near?.obstacles).filter(o => { const [a, b, c, d] = o.c ? [...o.c, ...o.c] : bbox(o.poly || [o.a, o.b]), B = w.bounds; return c > B[0] && a < B[2] && d > B[1] && b < B[3]; }), ...arr(S.obstacles?.obstacles || S.obstacles?.items || S.obstacles), ...arr(S.levels?.obstacles), ...arr(S.walk?.obstacles)];
    for (const o of list) { if (!o) continue; const P = polyOK(o) ? o : o.poly; const top = o.top ?? o.h ?? 9; if (polyOK(P)) w.obs.add('site', P, o.id || o.kind, null, top); else if (isP(o.c || o.p) && (o.r || o.radius)) w.obs.circle('site', o.c || o.p, o.r || o.radius, o.id || o.kind, null, top); else if (isP(o.a) && isP(o.b)) w.obs.bar('site', ...o.a, ...o.b, o.t || .1, o.id || o.kind, null, top); else if (Array.isArray(o.line)) for (let i = 1; i < o.line.length; i++) w.obs.bar('site', ...o.line[i - 1], ...o.line[i], o.t || .1, o.id || o.kind, null, top); }
  }

  // --- building volume (orbit limits, flights) ------------------------------------------------------------------------------------------------
  /** plan distance to the building (negative inside) */
  sd2(x, y) { let d = Infinity; for (const P of this._outl()) d = Math.min(d, sdPoly(P, x, y)); return d; }
  _outl() { if (this._n !== this.outlines.length) { this._n = this.outlines.length; const seen = new Set(); this._o = this.outlines.filter(P => { const k = P.map(p => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(); return !seen.has(k) && seen.add(k); }); this._hull = hull(this._o.flat()); this.home = [...centroid(this._hull), this.midZ]; } return this._o; }
  get hull() { this._outl(); return this._hull; }
  /** same with the convex outline: what a camera moving around the building has to stay out of */
  sdHull(x, y, z, top = this.top) { const d = sdPoly(this.hull, x, y), h = z - top; return d <= 0 && h <= 0 ? Math.max(d, h) : Math.hypot(Math.max(d, 0), Math.max(h, 0)); }
  /** distance to the building volume below height `top` */
  sd3(x, y, z, top = this.top) { const d = this.sd2(x, y), h = z - top; return d <= 0 && h <= 0 ? Math.max(d, h) : Math.hypot(Math.max(d, 0), Math.max(h, 0)); }
  /** storey at height z (null = outside the storeys) */
  levelAt(z) { let r = null; for (const d of this.defs) if (z >= d.ffl - this.slab) r = d; return z > this.top + 3 ? null : r; }
  /** is a camera position inside the building (or standing on its roof)? → level definition or null */
  inside(x, y, z) { const d = this.levelAt(z); if (!d || z < -.5) return null; if (d.id === 'L11') return z < d.ffl + 2.6 && this.sd2(x, y) < -.2 ? d : null; return this.sd2(x, y) < -.05 ? d : null; }
  whole(id) { return this.lv[id]?.outline || this.rims[id] || FALLBACK.outline; }
  floorCentre(id) { const o = this.lv[id]?.outline || this.rims[id]; return o ? innerPoint(o) : [35, 13]; }
}

/** heights of the reference surfaces of ground.json: the grids in levels.json → fields {street, terrain, south, yard, verge, plot} (same model as pipeline/site/ground_model.py) */
function refModel(j) { const r = {}; for (const k in j?.fields || {}) { const g = groundFrom(j.fields[k], true); if (g) r[k] = g; } return r; }
/** ground height sampler from the site team's file; understands a regular grid, triangles, sloped polygons or loose points */
export function groundFrom(j, hold = false) {
  if (!j) return null; const g = j.grid || (j.z && j.nx ? j : null);
  if (g) { const { x0, y0 } = g, dx = g.dx || g.step || g.cell, dy = g.dy || dx, nx = g.nx || g.w, ny = g.ny || g.h, z = g.z || g.data; return (x, y) => { let u = (x - x0) / dx, v = (y - y0) / dy; if (hold) { u = Math.max(0, Math.min(nx - 1, u)); v = Math.max(0, Math.min(ny - 1, v)); } if (u < 0 || v < 0 || u > nx - 1 || v > ny - 1) return null; const i = Math.min(nx - 2, Math.floor(u)), k = Math.min(ny - 2, Math.floor(v)), a = u - i, b = v - k, Z = (p, q) => (Array.isArray(z[0]) ? z[q][p] : z[q * nx + p]); return lerp(lerp(Z(i, k), Z(i + 1, k), a), lerp(Z(i, k + 1), Z(i + 1, k + 1), a), b); }; }
  const S = [j.surfaces, j.areas, j.polys, j.polygons].map(arr).flat().filter(s => polyOK(s.poly)), pts = arr(j.points || j.spots).map(p => (Array.isArray(p) ? p : p.p ? [...p.p.slice(0, 2), p.z ?? p.p[2]] : [p.x, p.y, p.z])).filter(p => p.length > 2 && p.every(Number.isFinite));
  if (!S.length && pts.length < 3) return null;
  return (x, y) => {
    let best = null, pr = -Infinity; for (const s of S) if (pip(s.poly, x, y)) { const p = s.priority ?? -Math.abs(polyArea(s.poly)); if (p > pr) { pr = p; best = s; } }
    if (best) { if (Number.isFinite(best.z)) return best.z; if (best.plane) return best.plane[0] * x + best.plane[1] * y + best.plane[2]; if (best.poly[0].length > 2) return idw(best.poly, x, y); }
    return pts.length > 2 ? idw(pts, x, y) : null;
  };
}
function idw(P, x, y) { let s = 0, t = 0; for (const p of P) { const w = 1 / ((p[0] - x) ** 2 + (p[1] - y) ** 2 + .05) ** 1.5; s += w; t += w * p[2]; } return t / s; }
