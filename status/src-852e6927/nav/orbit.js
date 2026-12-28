// Orbit controller: a damped camera around a target. All input changes *goals*; critically damped springs follow (slow-out, no overshoot).
// The eye never goes below the ground or into the building: goals are clamped, and the solved eye is kept outside the building's convex volume.
import { clamp, D2R, dirOf, EL, sat, sdPoly, smooth, Spr, spring, wrap } from './math.js';

const FAR = 460, NEAR = 2.2, W = .8; // distance limits; softness (m) of the contact with the building volume
const soft = (v, m) => m + .5 * (v - m + Math.hypot(v - m, W)), unsoft = (V, m) => { const u = Math.max(V - m, .12); return m + u - W * W / (4 * u); };

/** env: {top() volume height, margin() clearance to the façades, terrain(x,y) far ground or null, exact: a camera taken over may lie below the ground (overlay tests)} */
export function createOrbit({ world, rig, env }) {
  const s = { x: Spr(world.home[0]), y: Spr(world.home[1]), z: Spr(world.midZ), az: Spr(1), el: Spr(-.2), ld: Spr(Math.log(110)), fov: Spr(50) }, keys = Object.keys(s), sol = { eye: [0, 0, 0], el: 0, d: 1 };
  let T = .3, mNow = 2.5, cNow = 1.1, rNow = 1, wish = -.2, grab = null, rate = Spr(0), slow = 0;
  const G = () => ({ x: s.x.g, y: s.y.g, z: s.z.g, az: s.az.g, el: s.el.g, ld: s.ld.g }), X = () => ({ x: s.x.x, y: s.y.x, z: s.z.x, az: s.az.x, el: s.el.x, ld: s.ld.x });
  const eyeAt = (q, el, d, out = []) => { const c = Math.cos(el) * d; out[0] = q.x - Math.cos(q.az) * c; out[1] = q.y - Math.sin(q.az) * c; out[2] = q.z - Math.sin(el) * d; return out; };
  /** lowest eye height at a place; far away the camera stays higher, clear of hills and houses */
  const base = (x, y) => Math.max(world.ground(x, y), env.terrain?.(x, y) ?? -1e9) + Math.max(0, Math.hypot(x - world.home[0], y - world.home[1]) - 95) * .1, up = (r, c) => c + (r > 0 ? .5 * (r - Math.hypot(c, W) + Math.hypot(r - c, W)) : 0); // smooth maximum of the clearance and what stands there
  const floor = (x, y) => base(x, y) + up(world.rise(x, y) * rNow, cNow), e_ = [];
  /** share of what stands there that an eye at height z can respect: a camera that was put between hedges or cars is not thrown over them */
  const share = (x, y, z) => { const r = world.rise(x, y), h = z - base(x, y) - .02; if (up(r, cNow) <= h) return 1; let a = 0, b = 1; for (let k = 0; k < 12; k++) { const m = (a + b) / 2; if (up(r * m, cNow) <= h) a = m; else b = m; } return a; };
  /** distance along the ray at which the eye touches the clearance surface, seen from outside */
  function limit(q, el, d, m = mNow) {
    const sd = v => { eyeAt(q, el, v, e_); return world.sdHull(e_[0], e_[1], e_[2], env.top()) - m; }; let v = d, g = sd(v);
    if (g < 0) { for (let k = 0; k < 60 && g < -1e-3; k++) { v += Math.max(-g, .01); g = sd(v); } return v; }
    for (let k = 0; k < 60; k++) { v -= g; if (v <= 0) return 0; g = sd(v); if (g < .004) return v; } return v;
  }
  function solve(q, out = {}) {
    let el = clamp(q.el, -EL, EL), d = soft(Math.exp(q.ld), limit(q, el, Math.exp(q.ld))); const e = out.eye ||= [];
    for (let k = 0; k < 3; k++) { eyeAt(q, el, d, e); const lo = floor(e[0], e[1]); if (e[2] >= lo - 1e-4) break; el = Math.asin(clamp((q.z - lo) / d, -1, 1)); d = soft(Math.exp(q.ld), limit(q, el, Math.exp(q.ld))); }
    eyeAt(q, el, d, e); out.el = el; out.d = d; return out;
  }
  /** keep the goals reachable, so that the springs glide into the limits instead of hitting them */
  function settle() {
    const g = G(), H = world.hull, d2 = sdPoly(H, g.x, g.y); if (d2 > 45) { const [cx, cy] = world.home, k = 1 - (d2 - 45) / Math.hypot(g.x - cx, g.y - cy); s.x.g = cx + (g.x - cx) * k; s.y.g = cy + (g.y - cy) * k; } s.z.g = clamp(g.z, world.ground(s.x.g, s.y.g) + .3, env.top() + 4);
    s.ld.g = clamp(s.ld.g, Math.log(NEAR), Math.log(FAR)); s.el.g = clamp(s.el.g, -EL, 40 * D2R); const r = solve(G()); if (r.el < s.el.g) s.el.g = r.el; const m = limit(G(), s.el.g, Math.exp(s.ld.g)); if (Math.exp(s.ld.g) < m) s.ld.g = Math.log(m);
  }
  const o = {
    s, name: 'orbit', focus: () => [...world.home],
    /** take over a view without a jump; focus = point of interest on (or near) the line of sight */
    adopt(v, focus = v.focus) {
      const n = dirOf(v); let d = focus ? (focus[0] - v.x) * n[0] + (focus[1] - v.y) * n[1] + (focus[2] - v.z) * n[2] : 0; if (!(d > NEAR)) { const h = env.cast?.({ o: [v.x, v.y, v.z], d: n }); d = h?.t > NEAR ? h.t + (h.kind === 'facade' ? 8 : 0) : Math.hypot(v.x - world.home[0], v.y - world.home[1]) || 60; } d = clamp(d, NEAR, FAR);
      const sd = world.sdHull(v.x, v.y, v.z, env.top()); mNow = Math.min(env.margin(), Math.max(.2, sd - .3)); cNow = Math.min(1.1, Math.max(env.exact ? -99 : .3, v.z - base(v.x, v.y) - .02)); rNow = share(v.x, v.y, v.z);
      const t = [v.x + n[0] * d, v.y + n[1] * d, v.z + n[2] * d], q = { x: t[0], y: t[1], z: t[2], az: v.az, el: v.el }, m = limit(q, v.el, d); q.ld = Math.log(Math.max(.5, m > 0 ? unsoft(d, m) : unsoft(d, 0))); q.fov = v.fov; for (const k of keys) { s[k].x = s[k].g = q[k]; s[k].v = 0; } T = .3; rate.x = rate.g = 0; slow = 0; wish = v.el;
    },
    get target() { return [s.x.x, s.y.x, s.z.x]; }, get distance() { return sol.d; }, get busy() { return !!grab || keys.some(k => s[k].x !== s[k].g); },
    rotate(dx, dy, h, ease = .11) {
      const k = 2.7 / Math.max(460, h), a0 = s.az.g, d0 = Math.exp(s.ld.g); s.az.g -= dx * k; s.el.g -= dy * k * .8; T = ease; slow = 0; const g = G(), m = limit(g, clamp(g.el, -EL, EL), d0);
      if (m > d0 * 1.3 + 6 && world.sdHull(g.x, g.y, g.z, env.top()) > 0) s.az.g = a0; // target in the open: do not swing through the building
      settle(); wish = s.el.g;
    },
    /** drag the scene: dx, dy in px */
    pan(dx, dy, h, ease = .11) { const k = 2 * sol.d * rig.half(s.fov.g)[1] / h, a = s.az.x, e = s.el.x, u = Math.max(.35, Math.cos(e)); s.x.g -= (Math.sin(a) * dx + Math.cos(a) * Math.sin(e) * dy) * k; s.y.g -= (-Math.cos(a) * dx + Math.sin(a) * Math.sin(e) * dy) * k; s.z.g += u * dy * k; T = ease; slow = 0; settle(); },
    /** f < 1 = closer; p = B point under the cursor stays where it is */
    zoom(f, p = null, ease = .3) {
      const d = Math.exp(s.ld.g), v = clamp(d * f, NEAR, FAR), k = v / d; if (k < 1 && p) { s.x.g += (p[0] - s.x.g) * (1 - k); s.y.g += (p[1] - s.y.g) * (1 - k); s.z.g += (p[2] - s.z.g) * (1 - k); }
      else if (k > 1) { const h = o.focus(), t = (1 - 1 / k) * smooth(35, 150, v) * 1.6; s.x.g += (h[0] - s.x.g) * sat(t); s.y.g += (h[1] - s.y.g) * sat(t); s.z.g += (h[2] - s.z.g) * sat(t); } // drifting back to the whole building
      s.ld.g = Math.log(v); s.el.g = wish; T = ease; slow = 0; settle(); // zooming out may lift the camera over the neighbours, zooming in brings the chosen tilt back
    },
    twist(a) { s.az.g += a * smooth(22, 50, -s.el.g / D2R); T = .11; settle(); },
    grab(on, vx = 0, vy = 0, h = 800, pan = false) { grab = on; if (!on && (vx || vy)) { const k = .16, m = 900 / Math.max(900, Math.hypot(vx, vy)); (pan ? o.pan : o.rotate)(vx * k * m, vy * k * m, h, .42); } else if (!on) T = Math.max(T, .16); },
    /** arrows turn, WASD moves over the plan, +/- zoom; per frame */
    keys(ax, dt) {
      const t = ax.run ? 2 : 1, r = ax.ax + ax.q; let on = false; if (r || ax.ay) { s.az.g += r * .95 * t * dt; s.el.g -= ax.ay * .6 * t * dt; on = true; }
      if (ax.wx || ax.wy) { const v = clamp(sol.d, 14, 160) * .42 * t * dt, a = s.az.x; s.x.g += (Math.cos(a) * ax.wy + Math.sin(a) * ax.wx) * v; s.y.g += (Math.sin(a) * ax.wy - Math.cos(a) * ax.wx) * v; on = true; }
      if (ax.z) { s.ld.g -= ax.z * 1.1 * t * dt; if (!on) s.el.g = wish; on = true; } if (on) { T = .3; slow = 0; settle(); if (r || ax.ay || ax.wx || ax.wy) wish = s.el.g; } return on;
    },
    /** gently move the point of interest (no flight); tilt = highest elevation, fit = [min, max] distance */
    recentre(p, { tilt = null, fit = null } = {}) { [s.x.g, s.y.g, s.z.g] = p; if (tilt !== null) s.el.g = Math.min(s.el.g, tilt); if (fit) s.ld.g = Math.log(clamp(Math.exp(s.ld.g), ...fit)); slow = 1; settle(); wish = s.el.g; },
    /** slow turn of an unattended screen, rad/s */
    spin(v) { rate.g = v; },
    update(dt, view) {
      spring(rate, 1.6, dt); if (rate.x) { s.az.g += rate.x * dt; s.az.x += rate.x * dt; } const t = slow ? 1.1 : T; for (const k of keys) spring(s[k], k === 'fov' ? .5 : t, dt, k === 'fov' ? 1e-3 : k === 'x' || k === 'y' || k === 'z' ? 2e-5 * sol.d : 2e-5); if (Math.abs(s.az.g) > 40) { const w = wrap(s.az.g); s.az.x += w - s.az.g; s.az.g = w; }
      solve(X(), sol); const [x, y, z] = sol.eye; view.x = x; view.y = y; view.z = z; view.az = s.az.x; view.el = sol.el; view.fov = s.fov.x; view.focus = o.target;
      const sd = world.sdHull(x, y, z, env.top()); mNow = Math.min(env.margin(), Math.max(mNow, sd - .3)); cNow = Math.min(1.1, Math.max(cNow, z - base(x, y) - .02)); if (rNow < 1) rNow = Math.max(rNow, share(x, y, z)); return view; // clearances relaxed by adopt() grow back as soon as there is room
    },
  };
  return o;
}
