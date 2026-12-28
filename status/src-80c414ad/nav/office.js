// Office mode: standing at a view spot by the glass, looking around, stepping to the next window or to the other side of the building.
import { clamp, D2R, PI, pip, segHit, Spr, spring, wrap } from './math.js';

const H = 1.6;
const off = (a, b) => Math.abs(wrap(a - b));
/** plan angle (rad) in which each façade of the building looks: { SW: …, NW: … } */
const normals = house => Object.fromEntries(Object.entries(house.sides).map(([k, b]) => [k, house.toPlan(b) * D2R]));
/** façade a direction looks through */
export const sideOf = (house, az) => { const N = normals(house), k = Object.keys(N); return k.length ? k.reduce((m, q) => (off(az, N[q]) < off(az, N[m]) ? q : m)) : ''; };

/** 0..1: how much of the picture (±37° around az) looks far out through glass; walls, columns and tall furniture count against it */
export function openness(L, x, y, az) { let s = 0, w = 0; for (let k = -4; k <= 4; k++) { const a = az + k * .16, m = 1 - Math.abs(k) * .11; s += m * Math.min(1, L.ray(x, y, Math.cos(a), Math.sin(a), 24, HARD, true) / 24) ** .7; w += m; } return s / w; }
const HARD = ['wall', 'solid', 'furn', 'edge'];
/** a spot of the data can end up beside a partition of the chosen fit-out or behind a pier: shift it a little, in the same room, to where the view is
 *  widest and nothing stands in its middle (punched façades: in front of a window, close to the glass) */
export function refine(L, p, az) {
  const c = Math.cos(az), n = Math.sin(az), value = (x, y) => openness(L, x, y, az) + (L.ray(x, y, c, n, 12, HARD, true) >= 12 ? .25 : 0); let best = p, bs = value(...p); if (bs > 1.18) return p;
  for (const back of [0, -.35, -.7, -1.05, .45, .9]) for (let k = -6; k <= 6; k++) { const s = k * .3, x = p[0] - n * s - c * back, y = p[1] + c * s - n * back; if (L.room(x, y, .3) < .02 || L.blocked(p[0], p[1], x, y, ['wall', 'solid', 'glass'])) continue; const v = value(x, y) - Math.abs(s) * .05 - Math.abs(back) * .05 + Math.min(.3, L.room(x, y, .5)) * .1; if (v > bs + .02) { bs = v; best = [x, y]; } }
  return best;
}
/** curtain walls: step sideways along the glass until no post stands in the centre of the view (22° beside it is enough) */
function between(L, p, az) {
  const c = Math.cos(az), n = Math.sin(az); let near = 9, F = null; for (const f of L.plan.facade || []) { if (!f.a || !f.b || !(f.stations?.length > 1)) continue; const t = segHit(p[0], p[1], p[0] + c * 9, p[1] + n * 9, f.a[0], f.a[1], f.b[0], f.b[1]) * 9; if (t >= 0 && t < near) { near = t; F = f; } } if (!F) return p;
  const l = Math.hypot(F.b[0] - F.a[0], F.b[1] - F.a[1]), ux = (F.b[0] - F.a[0]) / l, uy = (F.b[1] - F.a[1]) / l, s = (p[0] + c * near - F.a[0]) * ux + (p[1] + n * near - F.a[1]) * uy; let best = p, bs = -1;
  for (let k = -17; k <= 17; k++) {
    const m = k * .1, x = p[0] + ux * m, y = p[1] + uy * m, post = Math.atan2(F.stations.reduce((d, q) => Math.min(d, Math.abs(q - s - m)), 9), near), plus = Math.min(1, post / .385) * .25 - Math.abs(m) * .03;
    if (plus + 1 <= bs || (k && (L.room(x, y, .3) < .02 || L.blocked(p[0], p[1], x, y, ['wall', 'solid', 'glass'])))) continue; const v = openness(L, x, y, az) + plus; if (v > bs) { bs = v; best = [x, y]; }
  }
  return best;
}
/** view spots of an office: offices.json first; without them one per façade that the office touches → [{id, side, x, y, z, az, el, fov, office, level}] */
export function spots(world, id) {
  const o = world.office(id), L = o && world.lv[o.level]; if (!L) return []; const memo = (L._spots ||= {})[id]; if (memo && memo.v === L.version) return memo.list; const keep = list => ((L._spots[id] = { v: L.version, list }), list), make = (x, y, h, az, side, vid) => { const p = between(L, refine(L, L.nearestFree(x, y, 2.5) || L.nearestFree(x, y, 2.5, true) || [x, y], az), az); return { id: vid, side, x: p[0], y: p[1], z: L.ffl + h, az: wrap(az), el: -.045, fov: 66, office: id, level: o.level }; };
  const N = normals(world.house), list = (o.views || []).filter(v => v?.eye).map((v, i) => { let a = v.look_bearing_plan_deg * D2R; const n = N[v.side], c = world.house.toPlan(v.look_bearing_plan_deg) * D2R; if (v.side in N && off(a, n) > 1.75 && off(c, n) < .8) a = c; return make(v.eye[0], v.eye[1], clamp(v.eye[2] || H, 1.2, 1.9), a, v.side || sideOf(world.house, a), v.id || `${id}-${i}`); }); // (a compass bearing is accepted too)
  return keep(list.length ? list : autoSpots(world.house, L, o.poly).map((q, i) => make(q.x, q.y, H, q.az, q.side, `${id}-${i}`)));
}
/** standing places 1.3 m behind the glass, one per façade line that borders the polygon */
export function autoSpots(house, L, poly) {
  const out = L.outline, F = L.plan.facade?.length ? L.plan.facade : out.map((a, i) => ({ a, b: out[(i + 1) % out.length] })), res = [];
  for (const f of F) {
    if (!f.a || !f.b) continue; const dx = f.b[0] - f.a[0], dy = f.b[1] - f.a[1], l = Math.hypot(dx, dy); if (l < 1.5) continue; let n = [dy / l, -dx / l]; if (pip(out, f.a[0] + dx / 2 + n[0] * .5, f.a[1] + dy / 2 + n[1] * .5)) n = [-n[0], -n[1]];
    const ok = []; for (let s = .7; s < l - .6; s += .5) { const x = f.a[0] + dx * s / l - n[0] * 1.3, y = f.a[1] + dy * s / l - n[1] * 1.3; if ((!poly || pip(poly, x, y)) && L.free(x, y)) ok.push([x, y]); } if (ok.length > 1) { const m = ok[ok.length >> 1], az = Math.atan2(n[1], n[0]); res.push({ x: m[0], y: m[1], az, side: sideOf(house, az), w: ok.length }); }
  }
  return res.sort((a, b) => b.w - a.w);
}
/** the best spot that looks the opposite way: a window of the same office, else the nearest one on this floor, else a common area by the glass */
export function opposite(world, level, from) {
  const L = world.lv[level]; if (!L) return null; let best = null, bc = Infinity; const see = (q, extra) => { const d = off(q.az, from.az); if (d < 75 * D2R) return; const c = extra + Math.hypot(q.x - from.x, q.y - from.y) + (PI - d) * 14; if (c < bc) { bc = c; best = q; } };
  for (const o of world.officesOn(level)) for (const q of spots(world, o.id)) see(q, o.id === from.office ? 0 : 10); if (!best) for (const q of autoSpots(world.house, L, null)) see({ ...q, z: L.ffl + H, el: -.045, fov: 66, office: L.officeAt(q.x, q.y)?.id || null, level }, 0); return best;
}

export function createOffice({ rig }) {
  const s = { az: Spr(0), el: Spr(0), fov: Spr(66) }; let e = [0, 0, 0], T = .08, turn = null;
  const o = {
    s, name: 'office', spot: null, list: [], index: -1, get busy() { return Object.values(s).some(q => q.x !== q.g); },
    adopt(v, spot = null, list = [], index = -1) { e = [v.x, v.y, v.z]; o.spot = spot; o.list = list; o.index = index; turn = null; for (const k of ['az', 'el', 'fov']) { s[k].x = s[k].g = v[k]; s[k].v = 0; } s.fov.g = clamp(v.fov, 30, 75); T = .08; },
    look(dx, dy, h, ease = .08) { const k = 2 * Math.tan(rig.fov * D2R / 2) / h; s.az.g += dx * k; s.el.g = clamp(s.el.g + dy * k, -66 * D2R, 60 * D2R); T = ease; turn = null; },
    head(mx, my) { const k = .0021 * s.fov.x / 66; s.az.g -= mx * k; s.el.g = clamp(s.el.g - my * k, -78 * D2R, 78 * D2R); T = .035; turn = null; },
    fling(vx, vy, h) { const m = 1400 / Math.max(1400, Math.hypot(vx, vy)); o.look(vx * .13 * m, vy * .08 * m, h, .34); }, zoom(f) { s.fov.g = clamp(s.fov.g * f, 30, 75); }, face(az, el = s.el.g) { turn = { az, el }; },
    update(dt, ax, view) {
      const r = ax.ax + ax.q; if (r || ax.ay) { s.az.g -= r * 1.1 * dt; s.el.g = clamp(s.el.g + ax.ay * .7 * dt, -66 * D2R, 60 * D2R); T = .16; turn = null; } if (ax.z) s.fov.g = clamp(s.fov.g - ax.z * 24 * dt, 30, 75);
      if (turn) { s.az.g += wrap(turn.az - s.az.g); s.el.g = turn.el; T = .5; turn = null; } for (const k of ['az', 'el']) spring(s[k], T, dt); spring(s.fov, .22, dt); if (Math.abs(s.az.g) > 40) { const q = wrap(s.az.g); s.az.x += q - s.az.g; s.az.g = q; }
      view.x = e[0]; view.y = e[1]; view.z = e[2]; view.az = s.az.x; view.el = s.el.x; view.fov = s.fov.x; view.focus = null; return view;
    },
  };
  return o;
}
