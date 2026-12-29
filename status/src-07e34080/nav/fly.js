// Flight planner: camera tracks that go around the building, enter through a window bay (or from above when the floor is cut open), follow
// corridors and doors indoors – never through walls. Pure; views and tracks are defined in math.js.
import { blur, clamp, D2R, glide, lerp, nearAngle, PI, pip, resample, segT, smooth, Track, wrap } from './math.js';
import { EYE, TALL } from './world.js';

const M = 9; // clearance (m) kept from the façades while flying
const len3 = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
/** direction from p to f; close to the vertical the azimuth fades to `az` so that top views do not spin */
const aim = (p, f, az) => { const dx = f[0] - p[0], dy = f[1] - p[1], dz = f[2] - p[2], h = Math.hypot(dx, dy); if (h < 1e-3) return [az, Math.sign(dz) * 89.5 * D2R]; const a = Math.atan2(dy, dx), k = smooth(.04, .25, h / (Math.abs(dz) + 1e-6)); return [az + wrap(a - az) * k, Math.atan2(dz, h)]; };

/** a straight way that has no room for the shoulders: a wall or a jamb within .3 m of it */
const tight = (L, x0, y0, x1, y1) => { const dx = x1 - x0, dy = y1 - y0, l = Math.hypot(dx, dy); if (l < .8) return false; const n = [-dy / l * .3, dx / l * .3], t0 = Math.min(.45, .5 / l), t1 = 1 - Math.min(.3, .35 / l); const K = ['wall', 'solid'], k = Math.ceil((t1 - t0) * l / .3); if ([-1, 1].some(s => L.blocked(x0 + dx * t0 + n[0] * s, y0 + dy * t0 + n[1] * s, x0 + dx * t1 + n[0] * s, y0 + dy * t1 + n[1] * s, K, true))) return true; for (let i = 0; i <= k; i++) { const t = t0 + (t1 - t0) * i / k, x = x0 + dx * t, y = y0 + dy * t; if (L.blocked(x - n[0], y - n[1], x + n[0], y + n[1], K, true)) return true; /* a thin wall alongside */ } return false; };

export class Planner {
  constructor(world) { this.w = world; }

  /** radius of the convex hull seen from its centre */
  _hullR(C, a) { const H = this.w.hull, dx = Math.cos(a), dy = Math.sin(a); let r = 0; for (let i = 0, j = H.length - 1; i < H.length; j = i++) { const [x1, y1] = H[j], [x2, y2] = H[i], ex = x2 - x1, ey = y2 - y1, d = dx * ey - dy * ex; if (Math.abs(d) < 1e-9) continue; const t = ((x1 - C[0]) * ey - (y1 - C[1]) * ex) / d, u = ((x1 - C[0]) * dy - (y1 - C[1]) * dx) / d; if (t > 0 && u >= -1e-6 && u <= 1 + 1e-6) r = Math.max(r, t); } return r; }

  /** eye positions [x,y,z] from a to b around the building volume (height `top`) */
  outdoor(a, b, { top = this.w.top, spin = 0 } = {}) {
    const w = this.w, C = w.home, P = p => { const dx = p[0] - C[0], dy = p[1] - C[1]; return [Math.atan2(dy, dx), Math.hypot(dx, dy)]; }, N = 72; let [fa, ra] = P(a), [fb, rb] = P(b); if (ra < 4) fa = fb; if (rb < 4) fb = fa;
    let df = wrap(fb - fa); if (spin && Math.abs(df) > 150 * D2R && Math.sign(df) !== Math.sign(spin)) df -= Math.sign(df) * 2 * PI;
    const sa = w.sd3(...a, top), sb = w.sd3(...b, top), low = a[2] < 9 && b[2] < 9, span = Math.abs(df) * Math.max(ra, rb); let best = null, bc = -Infinity;
    for (const pw of [1, 1.7, 2.8, 4.5]) for (const mg of [M, M + 7]) {
      const z = s => { const up = b[2] > a[2]; return lerp(a[2], b[2], up ? 1 - (1 - s) ** pw : s ** pw) + (low ? Math.min(10, span * .1) * Math.sin(PI * s) ** 2 : 0); };
      const need = [], R = []; for (let i = 0; i <= N; i++) { const s = i / N, k = 1 - smooth(top + 2, top + 16, z(s)), m = lerp(lerp(Math.min(sa, mg), mg, smooth(0, .3, s)), Math.min(sb, mg), smooth(.7, 1, s)); need[i] = k > 0 ? (this._hullR(C, fa + df * s) + m) * k : 0; R[i] = Math.max(lerp(ra, rb, s), i && i < N ? need[i] : 0); }
      for (let k = 0; k < 260; k++) for (let i = 1; i < N; i++) R[i] = Math.max(need[i], R[i] + .5 * ((R[i - 1] + R[i + 1]) / 2 - R[i]));
      const rows = R.map((r, i) => { const s = i / N, f = fa + df * s; return i === 0 ? [...a] : i === N ? [...b] : [C[0] + Math.cos(f) * r, C[1] + Math.sin(f) * r, z(s)]; });
      let c = Infinity; for (let i = 3; i < N - 2; i++) c = Math.min(c, w.sd3(...rows[i], top) - Math.min(4, sa, sb) * .9); if (c >= 0) return rows; if (c > bc) { bc = c; best = rows; }
    }
    return best;
  }

  /** window bays to pass through from a point indoors, best first → [{q, n, d}] (q on the façade, n outwards); from a balcony or terrace: over its edge */
  portals(L, x, y, az = null, reach = 11, max = 3) {
    const open = !pip(L.outline, x, y) && pip(L.edge, x, y), out = open ? L.edge : L.outline, lines = !open && L.plan.facade?.length ? L.plan.facade.filter(f => f.a && f.b) : out.map((p, i) => ({ a: p, b: out[(i + 1) % out.length], kind: 'curtain' })), all = [];
    for (const f of lines) {
      const ex = f.b[0] - f.a[0], ey = f.b[1] - f.a[1], l = Math.hypot(ex, ey); if (l < 1) continue; const u = [ex / l, ey / l], s0 = segT(...f.a, ...f.b, x, y) * l; let n = [u[1], -u[0]]; if (pip(out, f.a[0] + ex / 2 + n[0] * .4, f.a[1] + ey / 2 + n[1] * .4)) n = [-n[0], -n[1]];
      const st = f.stations || [], bays = f.windows?.length ? f.windows.map(v => (v.s0 + v.s1) / 2) : st.length > 2 ? st.slice(1).map((s, i) => (s + st[i]) / 2) : l > 1.5 ? [0, -1.6, 1.6].map(d => clamp(s0 + d, .7, l - .7)) : [];
      const at = s => [f.a[0] + u[0] * s, f.a[1] + u[1] * s], space = q => L.room(q[0] - n[0] * .6, q[1] - n[1] * .6, .4, true);
      for (const mid of bays) {
        if (Math.abs(mid - s0) > 5) continue; let s = mid, r = f.windows?.length ? 1 : space(at(s)); if (r < 0) for (const m of [-.3, .3]) { const k = space(at(mid + m)); if (k > r + .05) { r = k; s = mid + m; } } // a partition that ends in the middle of a bay: pass beside it
        const q = at(s), d = Math.hypot(q[0] - x, q[1] - y); if (d > reach || !pip(out, q[0] - n[0] * .6, q[1] - n[1] * .6)) continue; // (not the open screen in front of a balcony)
        if (L.blocked(x, y, q[0] - n[0] * .35, q[1] - n[1] * .35, ['wall', 'solid', 'furn'], true)) continue;
        const turn = az === null ? 0 : (1 - (Math.cos(az) * n[0] + Math.sin(az) * n[1])) * 5, out4 = this.w.sd2(q[0] + n[0] * 4.5, q[1] + n[1] * 4.5), c = d + Math.abs(s - s0) * .8 + turn + Math.max(0, 4 - out4) * 3 + (tight(L, x, y, q[0] - n[0] * .7, q[1] - n[1] * .7) ? 4 : 0); // rather not beside a wing, a balcony or a screen
        all.push({ q, n, d, f, c });
      }
    }
    all.sort((p, q) => p.c - q.c); const pick = []; for (const p of all) if (pick.length < max && pick.every(k => len3([...k.q, 0], [...p.q, 0]) > 2.4)) pick.push(p); return pick;
  }
  portal(L, x, y, az = null, reach = 11) { return this.portals(L, x, y, az, reach, 1)[0] || null; }
  /** hover point outside a portal with room to manoeuvre */
  _hover(p, dist = M) { let best = null, bs = -1; for (let d = dist; d > 2.5; d -= 1) { const h = [p.q[0] + p.n[0] * d, p.q[1] + p.n[1] * d], c = this.w.sd2(...h); if (c > Math.min(d, 7) * .8) return h; if (c > bs) { bs = c; best = h; } } return best || [p.q[0] + p.n[0] * 3, p.q[1] + p.n[1] * 3]; }

  /**
   * Track between two views. a/b: {x,y,z,az,el,fov, focus:[x,y,z]} ; open = level id whose ceiling is cut away.
   * → { track, dur, indoor, doors:[level id…] } or null when only a cut is possible.
   */
  plan(a, b, { open = null, dur = 0, spin = 0, top = null } = {}) {
    const w = this.w, A = w.inside(a.x, a.y, a.z), B = w.inside(b.x, b.y, b.z), la = A && w.lv[A.id], lb = B && w.lv[B.id]; if ((A && !la && A.role !== 'roof') || (B && !lb && B.role !== 'roof')) return null;
    const vt = top ?? (open ? w.byId[open].ffl + w.ceil + .3 : w.top); let rows, law, indoor = false;
    if (A && B && A.id === B.id) {
      const r = la?.route(a.x, a.y, b.x, b.y, { fly: true }), n = (r?.length || 0) - 1;
      if (r) {
        indoor = true; rows = [[a.x, a.y, a.z], ...r.map((p, i) => [p[0], p[1], lerp(a.z, b.z, smooth(0, 1, i / (n || 1)))]), [b.x, b.y, b.z]]; rows = resample(rows.filter((p, i) => !i || len3(p, rows[i - 1]) > 1e-3), .2); if (rows.length < 3) rows = [[a.x, a.y, a.z], [(a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2], [b.x, b.y, b.z]];
        this._corridorAngles(rows, a, b);
      }
    }
    if (!rows) {
      const X = this._exits(la, A, a, open), Y = this._exits(lb, B, b, open); let s, e, lift = false;
      for (const [i, j] of [[0, 0], [1, 0], [0, 1], [1, 1], [2, 0], [0, 2], [2, 1], [1, 2], [2, 2]]) {
        s = X[i]; e = Y[j]; if (!s || !e) continue; lift = !!(s.portal && e.portal) && s.portal.n[0] * e.portal.n[0] + s.portal.n[1] * e.portal.n[1] > .92 && Math.hypot(a.x - b.x, a.y - b.y) < 16;
        if (lift) { s = this._through(A, a, s.portal, 3.4); e = this._through(B, b, e.portal, 3.4); } // same façade, other storey: glide out, up and in again without turning away from the view
        const mid = lift ? [s.out, e.out] : this.outdoor(s.out, e.out, { top: vt, spin }); rows = [...s.rows, ...mid.slice(1, -1), ...[...e.rows].reverse()];
        const cum = [0]; for (let i = 1; i < rows.length; i++) cum.push(cum[i - 1] + len3(rows[i - 1], rows[i])); if (cum[cum.length - 1] < .05) rows = [rows[0], rows[0].slice(), rows[rows.length - 1]];
        rows = resample(rows, clamp(cum[cum.length - 1] / 160, .15, 1.2)); this._round(rows, s, e, vt); this._hop(rows); if (this._clear(rows, s, e, vt)) break; rows = null;
      }
      if (!rows) return null; if (lift) rows.forEach((r, i) => { const t = smooth(0, 1, i / (rows.length - 1)); r[3] = a.az + wrap(b.az - a.az) * t; r[4] = lerp(a.el, b.el, t); }); else this._angles(rows, a, b, s, e);
    }
    // comfortable speed: slow near surfaces, fast in the open; long journeys speed up the straight parts, not the turns
    const base = r => { const g = w.inside(r[0], r[1], r[2]); if (g) return indoor ? 7 : 3.4; const d = Math.min(w.sd3(r[0], r[1], r[2], vt) + 5, Math.max(r[2], 0) * 1.6 + 20); return clamp(.95 * d, 4, 110); };
    const F = rows.length - 1; rows.forEach((r, i) => { r[5] = lerp(a.fov, b.fov, smooth(0, 1, i / F)); }); const V = rows.map(base); let k = 1, track, T, want = 0; const cap = indoor ? 4.8 : 4.2, kMax = indoor ? 1.5 : 4;
    for (let j = 0; j < 4; j++) { const m = new Map(rows.map((r, i) => [r, V[i] * k])); track = new Track(rows, { speed: r => m.get(r), turn: (indoor ? 120 : 115) * D2R }); T = track.length * 1.45 + .35; if (!j) want = T > cap ? cap + (T - cap) * .3 : T; if (T <= want * 1.02 || k >= kMax) break; k = Math.min(kMax, k * T / want); }
    return { track, dur: dur || clamp(T, .9, 8), indoor, inA: A, inB: B };
  }
  /** ways from a view to the open air, best first: outside = itself; roof / open floor = straight up; indoors = through a bay; from below the ground there is none */
  _exits(L, def, v, open) {
    const p = [v.x, v.y, v.z]; if (!def) return [{ rows: [p], out: p, view: v }];
    if (def.role === 'roof' || def.id === open) { const h = def.role === 'roof' ? this.w.top + 4 : def.ffl + 9; return [{ rows: [p, [v.x, v.y, h]], out: [v.x, v.y, h], up: true, view: v }]; }
    return L && def.role !== 'basement' ? this.portals(L, v.x, v.y, v.az).map(q => this._through(def, v, q)) : [];
  }
  _through(def, v, q, dist) {
    const p = [v.x, v.y, v.z], z = def.ffl + EYE, h = this._hover(q, dist), i = [q.q[0] - q.n[0] * .7, q.q[1] - q.n[1] * .7], o = [q.q[0] + q.n[0] * 2, q.q[1] + q.n[1] * 2];
    const L = this.w.lv[def.id], r = L && tight(L, v.x, v.y, ...i) ? L.route(v.x, v.y, ...i, { fly: true }) : null, S = r ? r.slice(1, -1) : []; // through the middle of the doors on the way
    return { rows: [p, ...S.map((c, k) => [c[0], c[1], lerp(v.z, z, (k + 1) / (S.length + 1))]), [...i, z], [...o, z], [...h, z + .5]], out: [...h, z + .5], portal: q, view: v };
  }
  /** between its passages a track must not touch the building */
  _clear(rows, s, e, top) {
    const w = this.w, past = (x, r) => (x.portal ? (r[0] - x.portal.q[0]) * x.portal.n[0] + (r[1] - x.portal.q[1]) * x.portal.n[1] > 1.2 : !x.up || r[2] > top + .35); let i = 0, j = rows.length - 1; while (i < j && !past(s, rows[i])) i++; while (j > i && !past(e, rows[j])) j--;
    const min = Math.min(.35, w.sd3(...rows[i].slice(0, 3), top) - .02, w.sd3(...rows[j].slice(0, 3), top) - .02);
    for (let k = i + 1; k <= j; k++) { const p = rows[k - 1], q = rows[k], n = Math.ceil(len3(p, q) / .3) || 1; for (let m = 1; m <= n; m++) { const t = m / n; if (w.sd3(lerp(p[0], q[0], t), lerp(p[1], q[1], t), lerp(p[2], q[2], t), top) < min) return false; } } return true;
  }
  /** soften the joints, but keep the passage through a bay straight and everything clear of the building */
  _round(rows, s, e, top = this.w.top) {
    const w = this.w, keep = rows.map(r => { const near = (x) => x.portal && Math.abs((r[0] - x.portal.q[0]) * -x.portal.n[1] + (r[1] - x.portal.q[1]) * x.portal.n[0]) < .6 && Math.abs((r[0] - x.portal.q[0]) * x.portal.n[0] + (r[1] - x.portal.q[1]) * x.portal.n[1]) < 2.1 && Math.abs(r[2] - x.view.z) < 1.5; return near(s) || near(e) || (w.inside(r[0], r[1], r[2]) && !s.up && !e.up); });
    const free = rows.map(r => w.sd3(r[0], r[1], r[2], top)), min = free.map(d => Math.min(d, 2.2)); // no point comes closer than this; `free` = a lower bound that saves most of the distance queries
    for (let k = 0; k < 90; k++) for (let i = 1; i < rows.length - 1; i++) {
      if (keep[i]) continue; const r = rows[i], p = rows[i - 1], q = rows[i + 1], n = [0, 1, 2].map(d => r[d] + .45 * ((p[d] + q[d]) / 2 - r[d])), l = len3(n, r);
      if (free[i] - l < min[i]) { const c = w.sd3(n[0], n[1], n[2], top); if (c < min[i] - 1e-6) continue; free[i] = c; } else free[i] -= l; r[0] = n[0]; r[1] = n[1]; r[2] = n[2];
    }
  }
  /** … and over the neighbours: rise early, stay up, come down late; both ends stay where they are */
  _hop(rows) {
    const w = this.w, n = rows.length; if (!w.near || n < 4) return; const S = [0]; for (let i = 1; i < n; i++) S.push(S[i - 1] + Math.hypot(rows[i][0] - rows[i - 1][0], rows[i][1] - rows[i - 1][1])); const L = S[n - 1];
    const up = rows.map((r, i) => { if (r[2] > 40) return 0; const h = w.near.over(r[0], r[1]); return h > .3 ? clamp(w.ground(r[0], r[1]) + h - r[2], 0, .8 * Math.min(S[i], L - S[i])) : 0; }); if (!up.some(Boolean)) return;
    for (let i = 1; i < n; i++) up[i] = Math.max(up[i], up[i - 1] - .5 * (S[i] - S[i - 1])); for (let i = n - 2; i >= 0; i--) up[i] = Math.max(up[i], up[i + 1] - .5 * (S[i + 1] - S[i])); up[0] = up[n - 1] = 0;
    for (let k = 0; k < 24; k++) { let a = up[0]; for (let i = 1; i < n - 1; i++) { const v = up[i]; up[i] = v + .5 * ((a + up[i + 1]) / 2 - v); a = v; } } rows.forEach((r, i) => { r[2] += up[i]; });
  }
  /** the start view's direction law fades into the end view's law; indoors the camera looks through the bay, then turns to its final view */
  _angles(rows, a, b, s, e) {
    const n = rows.length, S = [0]; for (let i = 1; i < n; i++) S.push(S[i - 1] + len3(rows[i - 1], rows[i])); const L = S[n - 1] || 1;
    const law = (v, x) => (x.up ? r => { const t = smooth(1, 9, r[2] - v.z), d = aim(r, v.focus && !this._near(v.focus, v) ? v.focus : [v.x + Math.cos(v.az) * 4, v.y + Math.sin(v.az) * 4, v.z - 1.2], v.az); return [v.az + wrap(d[0] - v.az) * t, lerp(v.el, d[1], t)]; }
      : x.portal ? null : r => (v.focus ? aim(r, v.focus, v.az) : [v.az, v.el]));
    const nIn = x => Math.atan2(-x.portal.n[1], -x.portal.n[0]), Q = x => [x.portal.q[0] - x.portal.n[0] * 7, x.portal.q[1] - x.portal.n[1] * 7, x.view.z - .2];
    const la = law(a, s) || (r => { const out = Math.atan2(s.portal.n[1], s.portal.n[0]), d = (r[0] - s.portal.q[0]) * s.portal.n[0] + (r[1] - s.portal.q[1]) * s.portal.n[1], t = smooth(-2.2, -.2, d); return [a.az + wrap(out - a.az) * t, a.el * (1 - t)]; }); // leave looking out
    const lb = law(b, e) || (r => aim(r, Q(e), nIn(e))); // approach looking in
    let q0 = null; const w0 = s.portal ? Math.min(.4, 7 / L) : 0, w1 = e.portal ? Math.max(.55, 1 - 26 / L) : s.portal ? Math.min(1, Math.max(.5, 45 / L)) : 1;
    for (let i = 0; i < n; i++) { const r = rows[i], [a0, e0] = la(r), [a1, e1] = lb(r); let q = wrap(a1 - a0); if (q0 !== null) q = nearAngle(q, q0); q0 = q; const w = smooth(w0, w1, S[i] / L); r[3] = a0 + q * w; r[4] = lerp(e0, e1, w); }
    for (let i = 1; i < n; i++) rows[i][3] = nearAngle(rows[i][3], rows[i - 1][3]); const R = Math.max(2, Math.round(n * .035)); blur(rows, 3, R); blur(rows, 4, R);
    rows[0][3] = nearAngle(a.az, rows[0][3]); rows[0][4] = a.el; for (let i = 1; i < R * 2 && i < n; i++) { const t = smooth(0, R * 2, i); rows[i][3] = lerp(nearAngle(a.az, rows[i][3]), rows[i][3], t); rows[i][4] = lerp(a.el, rows[i][4], t); }
    if (e.portal) { // arrive, then turn on the spot towards the view – through the side that shows more of the room
      const r = rows[n - 1], d = wrap(b.az - r[3]); let turn = d; if (Math.abs(d) > 100 * D2R) { const L1 = this.w.lv[this.w.inside(b.x, b.y, b.z)?.id], see = g => (L1 ? L1.ray(b.x, b.y, Math.cos(r[3] + g), Math.sin(r[3] + g), 15, ['wall', 'solid', 'glass']) : 0), l = see(.9) + see(1.6), m = see(-.9) + see(-1.6); if ((l > m ? 1 : -1) !== Math.sign(d)) turn = d - Math.sign(d) * 2 * PI; if (Math.abs(turn) > 250 * D2R) turn = d; }
      const k = Math.max(12, Math.round(Math.abs(turn) / (3 * D2R))), a0 = r[3], e0 = r[4]; for (let i = 1; i <= k; i++) { const t = smooth(0, 1, i / k) * .5 + i / k * .5; rows.push([r[0], r[1], r[2], a0 + turn * t, lerp(e0, b.el, t)]); }
      const T = 14; for (let p = 0; p < 3; p++) for (const c of [3, 4]) { const v = rows.map(x => x[c]); for (let i = Math.max(1, n - T); i < rows.length - 1; i++) { const h = Math.min(6, i, rows.length - 1 - i); let u = 0; for (let j = -h; j <= h; j++) u += v[i + j]; rows[i][c] = u / (2 * h + 1); } }
    } else { const m = rows.length; for (let i = Math.max(1, m - R * 2); i < m; i++) { const t = smooth(m - 1 - R * 2, m - 1, i); rows[i][3] = lerp(rows[i][3], nearAngle(b.az, rows[i][3]), t); rows[i][4] = lerp(rows[i][4], b.el, t); } }
  }
  _near(f, v) { return Math.hypot(f[0] - v.x, f[1] - v.y) < 1.5; }
  /** indoors: look where you walk, then settle on the final view */
  _corridorAngles(rows, a, b) {
    const n = rows.length, S = [0]; for (let i = 1; i < n; i++) S.push(S[i - 1] + len3(rows[i - 1], rows[i])); const L = S[n - 1], ahead = clamp(L * .22, 2, 7.5); let prev = a.az;
    const at = s => { let i = 1; while (i < n - 1 && S[i] < s) i++; const t = clamp((s - S[i - 1]) / (S[i] - S[i - 1] || 1), 0, 1); return [lerp(rows[i - 1][0], rows[i][0], t), lerp(rows[i - 1][1], rows[i][1], t)]; };
    const D = rows.map((r, i) => { const q = at(Math.min(L, S[i] + ahead)), dx = q[0] - r[0], dy = q[1] - r[1]; if (Math.hypot(dx, dy) > .5) prev = nearAngle(Math.atan2(dy, dx), prev); return prev; });
    const ia = smooth, r0 = Math.min(2.2, L * .35), r1 = Math.min(3, L * .45); rows.forEach((r, i) => { const s = S[i], wa = 1 - ia(0, r0, s), wb = ia(L - r1, L, s); let z = D[i]; z = z + wrap(a.az - z) * wa; z = z + wrap(b.az - z) * wb; r[3] = z; r[4] = a.el * wa + b.el * wb; });
    for (let i = 1; i < n; i++) rows[i][3] = nearAngle(rows[i][3], rows[i - 1][3]); if (L < .6) rows.forEach((r, i) => { const t = smooth(0, 1, i / (n - 1)); r[3] = a.az + wrap(b.az - a.az) * t; r[4] = lerp(a.el, b.el, t); });
    const k = Math.max(1, Math.min(7, Math.round(n * .06))); blur(rows, 3, k); blur(rows, 4, k); rows[0][3] = nearAngle(a.az, rows[0][3]); rows[n - 1][3] = nearAngle(b.az, rows[n - 1][3]); rows[0][4] = a.el; rows[n - 1][4] = b.el;
    this._pad(rows, 0, a); this._pad(rows, 1, b);
  }
  /** big turns at the ends happen on the spot, spread over extra rows */
  _pad(rows, end, v) {
    const i = end ? rows.length - 1 : 0, r = rows[i], q = rows[end ? i - 1 : 1], d = wrap(q[3] - v.az); r[3] = v.az = nearAngle(v.az, q[3]); if (Math.abs(d) < 6 * D2R) return; const k = Math.ceil(Math.abs(d) / (4 * D2R)), add = []; for (let j = 1; j < k; j++) { const t = smooth(0, 1, j / k); add.push([r[0], r[1], r[2], lerp(r[3], q[3], t), lerp(r[4], q[4], t)]); }
    if (end) rows.splice(i, 0, ...add.reverse()); else rows.splice(1, 0, ...add);
  }
}

/** plays a planned track */
export class Flight {
  constructor(plan, { onDone = null, ease = null } = {}) { Object.assign(this, plan); this.t = 0; this.onDone = onDone; const a = ease ?? (this.dur < 1.6 ? .5 : .38); this.ease = [a, Math.min(.5, a + .04)]; this.rate = 1; }
  /** where it will be in `s` seconds */
  ahead(s, out) { return this.track.at(glide(Math.min(1, (this.t + s * this.rate) / this.dur), ...this.ease), out); }
  step(dt, out) { this.t = Math.min(this.dur, this.t + dt * this.rate); this.track.at(glide(this.t / this.dur, ...this.ease), out); return this.t >= this.dur; }
}
export { TALL };
