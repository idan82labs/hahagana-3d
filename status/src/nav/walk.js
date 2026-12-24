// Walk mode: a person with eyes at 1.65 m. `Walker` is pure (collision, ramps, stairs, storeys) and is what the random-walk test drives;
// `createWalk` adds looking, keys, joystick, click-to-walk, doors and lifts.
import { clamp, D2R, segHit, Spr, spring, wrap } from './math.js';
import { EYE } from './world.js';

export const SPEED = { walk: 2.1, run: 4.6 };
export class Walker {
  /** L = LevelWorld; z = floor height relative to the storey's ffl */
  constructor(L, x, y, z = 0) { this.L = L; this.x = x; this.y = y; this.z = L.floorZ(x, y, z); this.vx = 0; this.vy = 0; }
  get floor() { return this.L.ffl + this.z; }
  /** velocity (m/s) wanted → moves with inertia and sliding; returns the distance covered */
  step(dt, wx, wy) {
    const k = 1 - Math.exp(-dt / .11); this.vx += (wx - this.vx) * k; this.vy += (wy - this.vy) * k; if (Math.hypot(this.vx, this.vy) < 4e-3 && !wx && !wy) this.vx = this.vy = 0; if (!this.vx && !this.vy) return 0;
    const { x, y } = this, slope = this.onStairs ? .62 : 1; this.L.move(this, this.vx * dt * slope, this.vy * dt * slope); const d = Math.hypot(this.x - x, this.y - y); if (d < Math.hypot(this.vx, this.vy) * dt * .2) { this.vx *= .6; this.vy *= .6; }
    let z = this.L.floorZ(this.x, this.y, this.z); if (Math.abs(z - this.z) > .45 && (this.L.open || this.L.stairZ(x, y, this.z) !== null)) { this.x = x; this.y = y; this.vx = this.vy = 0; z = this.z; } // never step off the side of a flight or over the edge of the plaza
    this.z = z; this._storey(); return d;
  }
  get onStairs() { return Math.abs(this.z) > .02 && this.L.stairZ(this.x, this.y, this.z) !== null; }
  /** half-way up or down a staircase the neighbouring storey takes over */
  _storey() { const { L } = this; if (L.next && this.z > L.h / 2 + .05) this._to(L.next, this.z - L.h); else if (L.prev && this.z < -L.prev.h / 2 - .05) this._to(L.prev, this.z + L.prev.h); }
  _to(M, z) { const f = M.floorZ(this.x, this.y, z); if (Math.abs(f - z) > .6 || !M.push({ x: this.x, y: this.y })) return; this.L = M; this.z = z; }
}

/** env: {emit(type, detail), goal(level) → may block when a level is missing, touch() bool} */
export function createWalk({ world, rig, env }) {
  const s = { az: Spr(0), el: Spr(0), ez: Spr(0), fov: Spr(66) }; let W = null, path = null, T = .07, stuck = 0, stick = [0, 0], open = new Map(), lift = null, turn = null, held = false;
  /** open = door → its storey (by object: the ids of doors in fit-outs repeat from office to office); c = centre in plan, office = whose fit-out the door belongs to */
  const tell = (L, d, on) => { d.open = on; if (on) open.set(d, L); else open.delete(d); env.emit('door', { level: L.id, id: d.id, c: [d.c[0], d.c[1]], office: d.tag || null, open: on, kind: d.kind }); };
  const doorsOff = (L = null) => { for (const [d, M] of open) if (!L || M === L) tell(M, d, false); };
  const o = {
    s, name: 'walk', get walker() { return W; }, get level() { return W?.L || null; }, get path() { return path; }, get lift() { return lift; }, get busy() { return !!path || !!(W && (W.vx || W.vy)) || Object.values(s).some(q => q.x !== q.g); },
    /** stand at (x,y) on storey L; the look direction and eye height continue from the given view */
    adopt(v, L) { const p = L.nearestFree(v.x, v.y, 8) || [v.x, v.y]; W = new Walker(L, p[0], p[1], clamp(v.z - EYE - L.ffl, -L.h, L.h)); path = null; stick = [0, 0]; turn = null; for (const [k, x] of [['az', v.az], ['el', v.el], ['ez', v.z], ['fov', v.fov]]) { s[k].x = s[k].g = x; s[k].v = 0; } s.ez.g = W.floor + EYE; s.fov.g = clamp(v.fov, 40, 74); lift = null; },
    /** drag the scene (px) */
    look(dx, dy, h, ease = .07) { const k = 2 * Math.tan(rig.fov * D2R / 2) / h; s.az.g += dx * k; s.el.g = clamp(s.el.g + dy * k, -72 * D2R, 66 * D2R); T = ease; turn = null; }, hold(on) { held = on; },
    /** pointer lock: movement turns the head */
    head(mx, my) { const k = .0021 * s.fov.x / 66; s.az.g -= mx * k; s.el.g = clamp(s.el.g - my * k, -80 * D2R, 80 * D2R); T = .035; turn = null; },
    fling(vx, vy, h) { const m = 1400 / Math.max(1400, Math.hypot(vx, vy)); o.look(vx * .11 * m, vy * .07 * m, h, .3); }, zoom(f) { s.fov.g = clamp(s.fov.g * f, 32, 78); },
    setStick(x, y) { stick = [x, y]; if (x || y) path = null; },
    /** walk there by itself → false when there is no way */
    walkTo(x, y, face = null) {
      if (!W) return false; if (face === null) { const far = q => Math.hypot(q.stand[0] - x, q.stand[1] - y), e = [...W.L.elevators].sort((a, b) => far(a) - far(b))[0]; if (e && far(e) < .8) { face = Math.atan2(-e.n[1], -e.n[0]); [x, y] = e.stand; } } // to a lift: right in front of its door, facing it
      if (Math.hypot(x - W.x, y - W.y) < .3) { if (face !== null) turn = { az: face, el: 0 }; return face !== null; } const r = W.L.route(W.x, W.y, x, y); if (!r || r.length < 2) return false; path = { p: r, i: 0, face }; stuck = 0; return true;
    }, stop() { path = null; stick = [0, 0]; },
    face(az, el = 0) { turn = { az, el }; },
    update(dt, ax, view) {
      if (!W) return view; let wx = 0, wy = 0, run = ax.run; const r = ax.ax; if (r) { s.az.g -= r * 1.7 * dt; T = .12; turn = null; } let f = ax.wy + ax.ay, g = ax.wx; if (ax.q) { s.az.g -= ax.q * 1.7 * dt; T = .12; } if (ax.z) s.fov.g = clamp(s.fov.g - ax.z * 26 * dt, 32, 78);
      if (f || g) { path = null; const l = Math.max(1, Math.hypot(f, g)); f /= l; g /= l; } else if (stick[0] || stick[1]) { g = stick[0]; f = -stick[1]; if (Math.hypot(f, g) > .97) run = 1; }
      if (f || g) { const v = run ? SPEED.run : SPEED.walk, a = s.az.x; wx = (Math.cos(a) * f + Math.sin(a) * g) * v; wy = (Math.sin(a) * f - Math.cos(a) * g) * v; }
      else if (path) { // follow the route a little ahead of the feet, slowing down at its end; the eyes lead the way
        const P = path.p, n = P.length; while (path.i < n - 1 && Math.hypot(P[path.i][0] - W.x, P[path.i][1] - W.y) < .55) path.i++; const q = P[path.i], dx = q[0] - W.x, dy = q[1] - W.y, d = Math.hypot(dx, dy); let rest = d; for (let i = path.i + 1; i < n && rest < 3; i++) rest += Math.hypot(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]);
        if (path.i === n - 1 && d < .12) { if (path.face !== null) turn = { az: path.face, el: 0 }; path = null; } else { const v = Math.min((run ? SPEED.run : SPEED.walk) * 1.12, .35 + rest * 1.5); wx = dx / d * v; wy = dy / d * v; if (!held && rest > .7) { const e = P[Math.min(n - 1, path.i + 5)], a = Math.atan2(e[1] - W.y, e[0] - W.x); if (Math.hypot(e[0] - W.x, e[1] - W.y) > .5) turn = { az: a, el: -.03, soft: 1 }; } }
      }
      const m = W.step(dt, wx, wy); if (path) { stuck = m < Math.hypot(wx, wy) * dt * .15 ? stuck + dt : 0; if (stuck > .7) path = null; }
      if (turn && !held) { const e = 1 - Math.exp(-dt / (turn.soft ? .42 : .3)), d = wrap(turn.az - s.az.g); s.az.g += d * e; s.el.g += (turn.el - s.el.g) * e; T = .16; if (!path && Math.abs(d) < 1e-3) turn = null; }
      s.ez.g = W.floor + EYE; spring(s.az, T, dt); spring(s.el, T, dt); spring(s.ez, W.onStairs ? .16 : .12, dt); spring(s.fov, .2, dt); if (Math.abs(s.az.g) > 40) { const q = wrap(s.az.g); s.az.x += q - s.az.g; s.az.g = q; }
      view.x = W.x; view.y = W.y; view.z = Math.max(s.ez.x, W.floor + 1.1); view.az = s.az.x; view.el = s.el.x; view.fov = s.fov.x; view.focus = null; const mv = Math.hypot(W.vx, W.vy) > .3; o.doors(W.L, W.x, W.y, 2.2, mv ? W.vx : Math.cos(s.az.x), mv ? W.vy : Math.sin(s.az.x), path ? [[W.x, W.y], ...path.p.slice(path.i, path.i + 11)] : null); o.lifts(); return view;
    },
    /** doors open for whoever heads for them (automatic ones for whoever comes near) and close behind. hx, hy = direction of movement or view;
     *  way = the next metres of a known path [[x,y],…]: then exactly the doors that it crosses */
    doors(L, x, y, near = 1.9, hx = 0, hy = 0, way = null) {
      const m = Math.hypot(hx, hy) || 1, to = d => { const rx = d.c[0] - x, ry = d.c[1] - y; if (!way) { const f = (rx * hx + ry * hy) / m; return f > 0 && Math.abs(rx * hy - ry * hx) / m < d.w / 2 + .1 + f * .12; } const w = d.w / 2 + .15, ax = d.c[0] - d.u[0] * w, ay = d.c[1] - d.u[1] * w, bx = d.c[0] + d.u[0] * w, by = d.c[1] + d.u[1] * w; for (let i = 1; i < way.length; i++) if (segHit(way[i - 1][0], way[i - 1][1], way[i][0], way[i][1], ax, ay, bx, by) >= 0) return true; return false; };
      for (const [d, M] of open) if (M !== L || !L.doors.includes(d)) tell(M, d, false); // another storey, or the office has been refitted
      for (const d of L.doors) {
        if (!d.pass) continue; const q = Math.hypot(d.c[0] - x, d.c[1] - y), r = way ? 9 : near + Math.max(0, d.w - 1) * .4, is = open.has(d);
        if (!is && q < r && (way ? to(d) : (d.auto || q < .7 || to(d)) && !L.blocked(x, y, d.c[0] + (x - d.c[0]) * .12, d.c[1] + (y - d.c[1]) * .12, ['wall', 'solid']))) tell(L, d, true);
        else if (is && q > (way ? 2.4 : r + .8) && !(way && to(d))) tell(L, d, false);
      }
    }, doorsOff,
    /** in front of a lift and facing its door: offer the storeys (not to somebody who walks past or has just stepped out) */
    lifts() { let e = null; for (const q of W.L.elevators) { const d = Math.hypot(q.stand[0] - W.x, q.stand[1] - W.y), t = Math.abs(wrap(s.az.x - Math.atan2(-q.n[1], -q.n[0]))); if (d < (lift === q ? 1.7 : 1.15) && t < (lift === q ? 1.9 : 1.05) && Math.abs(W.z) < .1 && (!e || d < e.d)) e = { q, d }; } const n = e?.q || null; if (n !== lift) { lift = n; env.lift?.(n, W.L); } },
    /** the walk is over (doors stay as they are: a flight may be passing through them) */
    leave() { if (lift) { lift = null; env.lift?.(null, W?.L); } path = null; stick = [0, 0]; },
  };
  return o;
}
