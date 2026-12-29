// Picking without triangles: rays against storey prisms (outline polygon × height) and floor planes, then the office polygons of offices.json.
import { pip, sdPoly, segHit } from './math.js';
/** nearest office polygon to a plan point (max distance in metres) */
export function nearestOffice(list, x, y, max = 2.5) { let b = null, bd = max; for (const o of list) { if (!o.poly) continue; const d = sdPoly(o.poly, x, y); if (d < bd) { bd = d; b = o; } } return b; }

export function createPicker(world, { offset, cutaway, explode }) {
  const outline = id => world.whole(id), offices = id => world.officesOn(id);
  /** ray vs one storey → {t, kind:'facade'|'floor'|'roof', …} ; open = no ceiling: look through to the floor */
  function storey(d, r, open, last) {
    const { o, d: v } = r, P = outline(d.id), z0 = d.ffl + offset(d.id), roof = d.role === 'roof', z1 = z0 + (open ? world.ceil : roof ? world.rail : d.h); let best = null;
    const tz = z => (Math.abs(v[2]) < 1e-9 ? -1 : (z - o[2]) / v[2]), at = t => [o[0] + v[0] * t, o[1] + v[1] * t, o[2] + v[2] * t], tf = tz(z0);
    if (v[2] < 0 && tf > 0 && (open || roof)) { const p = at(tf); if (pip(P, p[0], p[1])) return { t: tf, kind: 'floor', level: d.id, p, q: p }; }
    const far = 4000; for (let i = 0, j = P.length - 1; i < P.length; j = i++) { const a = P[j], b = P[i], t = segHit(o[0], o[1], o[0] + v[0] * far, o[1] + v[1] * far, a[0], a[1], b[0], b[1]) * far; if (t < 0 || (best && t >= best.t)) continue; const z = o[2] + v[2] * t; if (z < z0 - .35 || z > z1 - (last ? 0 : .35)) continue; best = { t, kind: 'facade', level: d.id, p: at(t) }; }
    if (best) { const l = Math.hypot(v[0], v[1]) || 1, s = Math.min(3.5 / l, v[2] < 0 && tf > best.t ? tf - best.t : 9); best.q = at(best.t + s); } // what is seen through the glass
    if (last && !open && v[2] < 0) { const t = tz(z1), p = t > 0 && at(t); if (p && pip(P, p[0], p[1]) && (!best || t < best.t)) best = { t, kind: 'roof', level: d.id, p, q: p }; }
    return best;
  }
  return {
    /** nearest thing under a ray from outside: storeys, else the ground */
    cast(r) {
      const cut = cutaway(), ex = explode() > .02, top = cut ? world.byId[cut]?.ffl ?? Infinity : Infinity, defs = world.defs.filter(d => d.ffl <= top && (d.role !== 'basement' || ex || cut === d.id)); let best = null;
      defs.forEach((d, i) => { const h = storey(d, r, d.id === cut || (ex && explode() > .5), i === defs.length - 1); if (h && (!best || h.t < best.t)) best = h; });
      if (!best && r.d[2] < -1e-4) { let t = -r.o[2] / r.d[2]; for (let k = 0; k < 3; k++) t = (world.ground(r.o[0] + r.d[0] * t, r.o[1] + r.d[1] * t) - r.o[2]) / r.d[2]; if (t > 0) best = { t, kind: 'ground', level: null, p: r.o.map((v, i) => v + r.d[i] * t) }; }
      return best;
    },
    /** → {level, office, point, kind} or null */
    outside(r) { const h = this.cast(r); if (h && world.near && world.near.hit(r.o, r.d) < h.t - 1) return null; /* a neighbour is in front */ if (!h || !h.level || h.kind === 'roof') return h?.level ? { level: world.house.roof?.id || h.level, office: null, point: h.p, kind: h.kind } : null; const l = offices(h.level), o = (h.q && l.find(o => o.poly && pip(o.poly, h.q[0], h.q[1]))) || nearestOffice(l, h.p[0], h.p[1], h.kind === 'floor' ? .3 : 2.6); return { level: h.level, office: o?.id || null, point: h.p, kind: h.kind }; },
    /** from inside storey L: the floor point (or the wall in front of it) */
    inside(r, L, z = L.ffl) { const { o, d } = r, open = L.open; let t = d[2] < -1e-4 ? (z - o[2]) / d[2] : 60, kind = d[2] < -1e-4 ? 'floor' : 'far'; if (open) for (let k = 0; k < 3 && kind === 'floor'; k++) t = (L.ffl + L.floorZ(o[0] + d[0] * t, o[1] + d[1] * t, 0) - o[2]) / d[2]; const w = L.ray(o[0], o[1], d[0], d[1], t, null, true); if (w < t - .02) { t = w; kind = 'wall'; } const p = [o[0] + d[0] * t, o[1] + d[1] * t, o[2] + d[2] * t]; return { level: L.id, office: L.officeAt(p[0], p[1])?.id || null, point: p, kind, dist: t }; },
  };
}
