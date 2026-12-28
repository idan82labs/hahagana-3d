// Traffic around the junction as a small simulation without any drawing: car following, signals, giving way, lane merges. Pure functions of data/site/traffic.json, fixed time step, own random numbers: the same
// start always gives the same traffic. Used by site_traffic.js and, in node, by pipeline/site/dress_traffic.py to choose the opening moment. Frame B, metres, seconds; a vehicle stands with its middle at `s` of its path, its origin (midway between the axles) at `s - mid`.
export const STEP = 1 / 30;
const wrapA = a => a - 2 * Math.PI * Math.round(a / (2 * Math.PI));

/** curve through equally spaced points [x, y, z, roll, limit] (Catmull-Rom) */
export function track(p) {
  const n = p.pts.length, ds = p.ds, L = p.len; const at = (s, o) => { const u = Math.min(Math.max(s / ds, 0), n - 1 - 1e-6), i = Math.min(Math.floor(u), n - 2), t = u - i, a = p.pts[Math.max(i - 1, 0)], b = p.pts[i], c = p.pts[i + 1], d = p.pts[Math.min(i + 2, n - 1)];
    for (let k = 0; k < 3; k++) o[k] = b[k] + .5 * t * (c[k] - a[k] + t * (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k] + t * (3 * (b[k] - c[k]) + d[k] - a[k]))); o[3] = b[3] + (c[3] - b[3]) * t; o[4] = b[4] + (c[4] - b[4]) * t; return o; };
  return { ...p, at, L };
}

/** phase of a signal group at time t: { red, amber, green } 0 | 1. Order here: green, flashing green, amber, red, red + amber */
export function lights(cyc, t) {
  if (!cyc) return { red: 0, amber: 0, green: 0 }; if (cyc.fixed) { const on = cyc.fixed === 'flash' ? +(t % 1 < .5) : 1; return { red: cyc.fixed === 'red' ? 1 : 0, amber: cyc.fixed === 'flash' ? on : 0, green: cyc.fixed === 'green' ? 1 : 0 }; }
  const u = ((t + (cyc.shift || 0)) % cyc.len + cyc.len) % cyc.len, [a, b] = cyc.green, q = (u - a + cyc.len) % cyc.len, g = b - a, left = cyc.len - q;
  if (q < g - 3) return { red: 0, amber: 0, green: 1 }; if (q < g) return { red: 0, amber: 0, green: +((q - g + 3) % 1 < .55) }; if (q < g + 3) return { red: 0, amber: 1, green: 0 }; return { red: 1, amber: +(left < 1.6), green: 0 };
}
/** may traffic of this group run: 1 yes, .5 amber, 0 no; left = seconds until it runs again */
export function go(cyc, t) { if (!cyc || cyc.fixed) return cyc?.fixed === 'red' ? 0 : 1; const u = ((t + (cyc.shift || 0)) % cyc.len + cyc.len) % cyc.len, q = (u - cyc.green[0] + cyc.len) % cyc.len, g = cyc.green[1] - cyc.green[0]; return q < g ? 1 : q < g + 3 ? .5 : 0; }
/** people walk when every stream they cross has had red for 1.5 s and keeps it for 5 s more */
export function walk(cycles, groups, t) { const ok = d => groups.every(g => go(cycles[g], t + d) === 0); let on = true; for (let d = -1.5; d <= 5; d += .5) if (!ok(d)) { on = false; break; } if (on) return { red: 0, green: 1 }; const end = ok(-1.5) && ok(0) && ok(2); return end ? { red: 0, green: +(t % 1 < .55) } : { red: 1, green: 0 }; }

export function createSim(data, { count = data.vehicles.length, seed = 7 } = {}) {
  const paths = data.paths.map(track), cycles = data.cycles; let time = data.start?.t || 0, rnd = seed >>> 0; const rand = () => { rnd = Math.imul(rnd ^ (rnd >>> 15), 1 | rnd); rnd = (rnd + Math.imul(rnd ^ (rnd >>> 7), 61 | rnd)) ^ rnd; rnd = (rnd + 0x6D2B79F5) >>> 0; return ((rnd ^ (rnd >>> 14)) >>> 0) / 4294967296; };
  // ---- where one path runs in the lane of another: map[a][b][k] = place on a of the k-th point of b, -1 = elsewhere
  const cell = 3, grid = new Map(), key = (x, y) => Math.floor(x / cell) * 4096 + Math.floor(y / cell), head = (p, k) => { const a = p.pts[Math.max(k - 1, 0)], b = p.pts[Math.min(k + 1, p.pts.length - 1)]; return Math.atan2(b[1] - a[1], b[0] - a[0]); };
  paths.forEach((p, i) => p.pts.forEach((q, k) => { const c = key(q[0], q[1]); if (!grid.has(c)) grid.set(c, []); grid.get(c).push([i, k]); })); const heads = paths.map(p => p.pts.map((_, k) => head(p, k)));
  const map = paths.map(() => paths.map(() => null)); paths.forEach((pb, b) => pb.pts.forEach((q, k) => { const best = new Map(); for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) for (const [a, m] of grid.get(key(q[0] + dx * cell, q[1] + dy * cell)) || []) { if (a === b) continue; const h = heads[a][m], w = paths[a].pts[m], ex = q[0] - w[0], ey = q[1] - w[1], lon = ex * Math.cos(h) + ey * Math.sin(h), lat = Math.abs(-ex * Math.sin(h) + ey * Math.cos(h));
    if (lat < 2.05 && Math.abs(lon) <= paths[a].ds * .6 && Math.abs(wrapA(heads[b][k] - h)) < 1.2 && (!best.has(a) || lat < best.get(a)[0])) best.set(a, [lat, m * paths[a].ds + lon]); }
    for (const [a, [, s]] of best) { map[a][b] ??= new Float32Array(pb.pts.length).fill(-1); map[a][b][k] = Math.max(s, 0); } }));
  const onto = (a, b, s) => { if (a === b) return s; const m = map[a][b]; if (!m || s < 0) return -1; const u = s / paths[b].ds, i = Math.min(Math.floor(u), m.length - 1), j = Math.min(i + 1, m.length - 1), x = m[i], y = m[j]; return x < 0 || y < 0 ? (u - i < .5 ? x : y) : x + (y - x) * (u - i); };
  // ---- joins[a][b] = places where the lane of b runs into the lane of a: [way on a, way on b]
  const joins = paths.map((pa, a) => paths.map((pb, b) => { const m = map[a][b], o = []; if (m) for (let k = 1; k < m.length; k++) if (m[k] >= 0 && m[k - 1] < 0 && m[k] > 9 && !o.some(q => k * pb.ds - q[1] < 25)) o.push([m[k], k * pb.ds]); return o; }));
  // ---- giving way: the joins behind the line, unless the two already share the lane in front of it
  const yields = paths.map((p, a) => (p.yields || []).map(sy => ({ s: sy, with: paths.flatMap((pb, b) => { const m = map[a][b]; return m && !m.some(v => v > sy - 12 && v < sy) ? joins[a][b].filter(q => q[0] > sy && q[0] < sy + 45).slice(0, 1).map(q => [b, q[1]]) : []; }) })));
  const givesWay = (w, sa) => yields[w.path].some(y => sa > y.s && sa < y.s + 45 && w.sure !== y.s); // once it has decided to go it merges like everybody else
  // ---- streams that cross while both have green (opposite left turns): [way on a, way on b, sine of the angle]
  const cross = paths.map(() => paths.map(() => null)); const groupAt = (p, s) => { let g = null; for (const q of p.stops) if (q.s < s && s - q.s < 60) g = q.g; return g; }, together = (g, h) => { if (!g || !h) return false; const c = cycles[g], d = cycles[h]; if (c.fixed || d.fixed || (c.shift || 0) !== (d.shift || 0)) return false; return Math.min(c.green[1], d.green[1]) - Math.max(c.green[0], d.green[0]) > 0; };
  paths.forEach((pa, a) => paths.forEach((pb, b) => { if (b <= a) return; let tight = null; for (let i = 0; i + 1 < pa.pts.length; i++) { const p = pa.pts[i], q = pa.pts[i + 1]; for (const [dx, dy] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) for (const [c, k] of grid.get(key(p[0] + dx * cell, p[1] + dy * cell)) || []) { if (c !== b || k + 1 >= pb.pts.length) continue; const u = pb.pts[k], v = pb.pts[k + 1], e = Math.hypot(u[0] - p[0], u[1] - p[1]); if (e < (tight?.[0] ?? 2.3) && Math.abs(wrapA(heads[a][i] - heads[b][k])) > 2 && together(groupAt(pa, i * pa.ds), groupAt(pb, k * pb.ds))) tight = [e, i * pa.ds, k * pb.ds]; const ax = q[0] - p[0], ay = q[1] - p[1], bx = v[0] - u[0], by = v[1] - u[1], det = ax * by - ay * bx; if (Math.abs(det) < 9 * .35) continue; const t = ((u[0] - p[0]) * by - (u[1] - p[1]) * bx) / det, r = ((u[0] - p[0]) * ay - (u[1] - p[1]) * ax) / det; if (t < 0 || t >= 1 || r < 0 || r >= 1) continue;
    const sa = (i + t) * pa.ds, sb = (k + r) * pb.ds; if (!together(groupAt(pa, sa), groupAt(pb, sb))) continue; (cross[a][b] ??= []).push([sa, sb]); (cross[b][a] ??= []).push([sb, sa]); } }
    if (tight && !cross[a][b]) { cross[a][b] = [[tight[1], tight[2]]]; cross[b][a] = [[tight[2], tight[1]]]; } })); // they pass too close in opposite directions without a proper crossing

  const V = data.vehicles.slice(0, count).map((v, i) => ({ i, id: v.id, paint: v.paint || 0, len: v.len, wid: v.wid, wb: v.wb, mid: v.mid || 0, bus: !!v.bus, path: v.path, s: v.s, v: v.v, a: 0, temper: v.temper || 1, /** seconds it lets people cross before it goes on */ hold: v.hold || 0, on: v.path >= 0, wait: 0, sure: -1, brake: false, blink: 0 }));
  const near = (p, s, i) => V.every(w => { if (!w.on || w.i === i) return true; const q = onto(p, w.path, w.s); return q < 0 || Math.abs(q - s) > w.len / 2 + 16; });
  function enter(w) { // a new lap: choose a path by its share of the traffic
    const all = paths.map((p, i) => [i, p.kind === (w.bus ? 'bus' : 'car') ? p.share : 0]).filter(q => q[1] > 0), other = all.filter(q => q[0] !== w.path), list = other.length ? other : all; if (!list.length) { w.wait = Infinity; return; } let r = rand() * list.reduce((a, q) => a + q[1], 0), p = list[0][0]; for (const [i, q] of list) { r -= q; if (r <= 0) { p = i; break; } }
    const s = w.len / 2 + 1; if (!near(p, s, w.i)) { w.wait = 1; return; } w.path = p; w.s = s; w.v = paths[p].pts[0][4] * .92; w.on = true; w.sure = -1;
  }
  /** how far the front of q is ahead of the front of w if they share a lane, else null; both get the same answer with opposite sign */
  const seen = (w, q) => { if (q.path === w.path) return q.s + q.len / 2 - w.s - w.len / 2; for (const e of [.5, .25, 0, -.25, -.5]) { const m = onto(w.path, q.path, q.s + e * q.len); if (m >= 0) return m + (.5 - e) * q.len - w.s - w.len / 2; } return null; };
  const lead = (w, q) => { const first = w.i < q.i, a = first ? w : q, b = first ? q : w; let d = seen(a, b); if (d === null) { d = seen(b, a); if (d !== null) d = -d; } if (d === null) return null; if (d === 0) d = 1e-3; return first ? d : -d; };
  /** a red light keeps q from reaching the place s of its way */
  const held = (q, s) => { const f = q.s + q.len / 2; for (const st of paths[q.path].stops) if (st.s > f - 1 && st.s < s + 3 && go(cycles[st.g], time) !== 1 && q.v < 2 + (st.s - f) * .4) return true; return false; };
  const o = [0, 0, 0, 0, 0], ACC = 1.7, DEC = 2.1, GAP = 2.3, HEADWAY = 1.25;
  function drive(w) {
    if (w.hold > 0) { w.hold -= STEP; w.a = w.v > 0 ? -2.5 : 0; return; }
    const p = paths[w.path], front = w.s + w.len / 2, limit = Math.max(1.5, p.at(w.s + 1.5, o)[4] * w.temper), acc = w.bus ? 1.05 : ACC, dec = w.bus ? 1.6 : DEC; let a = acc * (1 - (w.v / limit) ** 4); if (w.v > limit) a = Math.max(a, -2.6);
    const behind = (gap, v, g0) => { const g = Math.max(gap, .15), want = g0 + Math.max(0, w.v * HEADWAY + w.v * (w.v - v) / (2 * Math.sqrt(acc * dec))); a = Math.min(a, acc * (1 - (w.v / limit) ** 4 - (want / g) ** 2)); };
    const halt = (gap, roll) => { const g0 = .25, g = Math.max(gap + g0, .1), want = g0 + Math.max(0, w.v * .35 + w.v * (w.v - roll) / (2 * Math.sqrt(acc * dec))); a = Math.min(a, acc * (1 - (w.v / limit) ** 4 - (want / g) ** 2)); }; // come to rest (or roll on slowly) at a line
    for (const q of V) { if (q === w || !q.on) continue; const d = lead(w, q); if (d !== null) { if (d > 0 && d - q.len < 70) behind(d - q.len, q.v, GAP); continue; }
      for (const [sa, sb] of joins[w.path][q.path]) { const dw = sa - front, dq = sb - (q.s + q.len / 2); if (dw < -2 || dw > 40 || dq < -2 || dq > 40 || givesWay(w, sa) || givesWay(q, sb) || held(q, sb)) continue; if (dq < dw || (dq === dw && q.i < w.i)) behind(dw - dq - q.len, q.v, GAP); } // two lanes become one: whoever is nearer goes first
      const X = cross[w.path][q.path]; if (X) for (const [sa, sb] of X) { const dw = sa - front, dq = sb - (q.s + q.len / 2); if (dw < 0 || dw > 40 || dq < -q.len - 2.5 || dq > 40 || held(q, sb)) continue; if (dq < dw || (dq === dw && q.i < w.i)) halt(dw - 3.2, 0); } } // opposite left turns
    for (const st of p.stops) { const gap = st.s - .9 - front; if (gap < -1.2 || gap > 90) continue; const g = go(cycles[st.g], time); if (g === 1) continue; if (g === .5 && gap < w.v * w.v / 6.2) continue; halt(gap, 0); }
    for (const y of yields[w.path]) { const gap = y.s - .6 - front; if (gap < -.8 || gap > 45) continue; if (w.sure === y.s) continue; let busy = false; for (const [b, sc] of y.with) for (const q of V) { if (q === w || !q.on) continue; const m = onto(b, q.path, q.s); if (m < 0) continue; const d = sc - (m + q.len / 2); if (d < -q.len - 5) continue; if (d < 0 || d / Math.max(q.v, 3) < 4.2) { if (q.v < .3 && d > 6) continue; busy = true; } }
      if (!busy && gap < 7) { w.sure = y.s; continue; } if (busy || gap > 7) halt(gap, busy ? 0 : 3.2); }
    w.a = Math.max(-6, Math.min(acc, a));
  }
  /** direction in which the way bends within the next metres: -1 right, 1 left */
  const bend = w => { const p = paths[w.path], k = Math.round(w.s / p.ds), h = heads[w.path], end = Math.min(h.length - 1, k + Math.ceil(34 / p.ds)); let d = 0, m = 0; for (let i = k; i < end; i++) { d += wrapA(h[i + 1] - h[i]); if (Math.abs(d) > Math.abs(m)) m = d; } return m > .62 ? 1 : m < -.62 ? -1 : 0; };
  for (const w of V) if (w.on) { w.brake = w.hold > 0 || w.v < .15; w.blink = w.bus ? 0 : bend(w); } // lamps of the opening moment
  let rest = 0, n = 0;
  function tick() {
    time += STEP; n++; for (const w of V) if (w.on) drive(w); else if ((w.wait -= STEP) <= 0) enter(w);
    for (const w of V) { if (!w.on) continue; const v0 = w.v; w.v = Math.max(0, w.v + w.a * STEP); w.s += (v0 + w.v) / 2 * STEP; w.brake = w.hold > 0 || w.a < -.55 || (w.v < .15 && w.a < .3); if ((n + w.i) % 8 === 0) w.blink = w.bus ? 0 : bend(w); if (w.s + w.len / 2 > paths[w.path].L - 1) { w.on = false; w.wait = .4 + rand() * 5; } }
  }
  /** middle, heading and slope of the stretch between the two axles; l = wheelbase, back = metres behind the middle */
  const A = [0, 0, 0, 0, 0], B = [0, 0, 0, 0, 0];
  function pose(path, s, wb, out) { const p = paths[path]; p.at(s - wb / 2, A); p.at(s + wb / 2, B); const dx = B[0] - A[0], dy = B[1] - A[1], l = Math.hypot(dx, dy) || 1; out.x = (A[0] + B[0]) / 2; out.y = (A[1] + B[1]) / 2; out.z = (A[2] + B[2]) / 2; out.rot = Math.atan2(dy, dx) * 180 / Math.PI - 90; out.up = Math.atan2(B[2] - A[2], l) * 180 / Math.PI; out.side = (A[3] + B[3]) / 2; return out; }
  return { vehicles: V, paths, cycles, pose, get time() { return time; }, set time(t) { time = t; }, tick, step(dt) { rest = Math.min(rest + dt, .5); let k = 0; while (rest >= STEP - 1e-9) { tick(); rest -= STEP; k++; } return k; }, get rest() { return rest; }, map, yields, joins, cross };
}
