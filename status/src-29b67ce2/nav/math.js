// Small numeric kit of the navigation module. Pure (runs in node tests too). B frame: x,y = plan, z = up; angles in radians unless noted.
export const PI = Math.PI, TAU = 2 * PI, D2R = PI / 180, R2D = 180 / PI;
export const clamp = (v, a, b) => (v < a ? a : v > b ? b : v), sat = v => clamp(v, 0, 1), lerp = (a, b, t) => a + (b - a) * t;
export const smooth = (a, b, v) => { const t = sat((v - a) / (b - a)); return t * t * (3 - 2 * t); };
/** -PI..PI */
export const wrap = a => { a = (a + PI) % TAU; return a < 0 ? a + PI : a - PI; };
/** the representation of angle `a` that is closest to `ref` */
export const nearAngle = (a, ref) => ref + wrap(a - ref);
export const finite = (...v) => v.every(Number.isFinite);

/** Critically damped spring towards s.g – exact solution, so it is frame-rate independent and never overshoots. T = response time (s),
 *  rest = distance to the goal that nobody can see any more (below 1/20 pixel). */
export function spring(s, T, dt, rest = 2e-6) {
  const w = 2 / Math.max(T, 1e-4), d = s.x - s.g, e = Math.exp(-w * dt), c = (s.v + w * d) * dt, x = s.g + (d + c) * e;
  if (d * (x - s.g) < 0) { s.x = s.g; s.v = 0; } else { s.x = x; s.v = (s.v - w * c) * e; }
  if (Math.abs(s.x - s.g) < rest && Math.abs(s.v) < rest * 20) { s.x = s.g; s.v = 0; } // comes to a complete rest: the renderer accumulates samples only while the camera matrix is constant
  return s.x;
}
export const Spr = x => ({ x, v: 0, g: x });
export const setSpr = (s, x, v = 0) => { s.x = s.g = x; s.v = v; };

/** Position 0..1 at time u 0..1: smooth ramp-up during a, constant speed, smooth ramp-down during b (slow-in slow-out). */
export function glide(u, a = .3, b = a) {
  u = sat(u); const R = t => t * t * t * (1 - t / 2), A = 1 - (a + b) / 2;
  return (u < a ? a * R(u / a) : u <= 1 - b ? a / 2 + (u - a) : A - b * R((1 - u) / b)) / A;
}

// --- plane geometry -----------------------------------------------------------------------------------------------------------------
/** point in polygon (even-odd) */
export function pip(P, x, y) {
  let r = false;
  for (let i = 0, j = P.length - 1; i < P.length; j = i++) { const a = P[i], b = P[j]; if ((a[1] > y) !== (b[1] > y) && x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]) r = !r; }
  return r;
}
/** parameter 0..1 of the point of segment ab closest to p */
export const segT = (ax, ay, bx, by, x, y) => { const dx = bx - ax, dy = by - ay, l = dx * dx + dy * dy; return l ? sat(((x - ax) * dx + (y - ay) * dy) / l) : 0; };
export const segDist = (ax, ay, bx, by, x, y) => { const t = segT(ax, ay, bx, by, x, y); return Math.hypot(ax + (bx - ax) * t - x, ay + (by - ay) * t - y); };
/** parameter along p→q where it crosses segment ab, or -1 */
export function segHit(px, py, qx, qy, ax, ay, bx, by) {
  const rx = qx - px, ry = qy - py, sx = bx - ax, sy = by - ay, d = rx * sy - ry * sx; if (Math.abs(d) < 1e-12) return -1;
  const t = ((ax - px) * sy - (ay - py) * sx) / d, u = ((ax - px) * ry - (ay - py) * rx) / d;
  return t >= 0 && t <= 1 && u >= -1e-9 && u <= 1 + 1e-9 ? t : -1;
}
/** signed distance to a polygon outline, negative inside */
export function sdPoly(P, x, y) {
  let d = Infinity; for (let i = 0, j = P.length - 1; i < P.length; j = i++) d = Math.min(d, segDist(P[j][0], P[j][1], P[i][0], P[i][1], x, y));
  return pip(P, x, y) ? -d : d;
}
export function polyArea(P) { let s = 0; for (let i = 0, j = P.length - 1; i < P.length; j = i++) s += P[j][0] * P[i][1] - P[i][0] * P[j][1]; return s / 2; }
export function centroid(P) {
  let s = 0, x = 0, y = 0; for (let i = 0, j = P.length - 1; i < P.length; j = i++) { const c = P[j][0] * P[i][1] - P[i][0] * P[j][1]; s += c; x += (P[j][0] + P[i][0]) * c; y += (P[j][1] + P[i][1]) * c; }
  return Math.abs(s) < 1e-9 ? P.reduce((a, p) => [a[0] + p[0] / P.length, a[1] + p[1] / P.length], [0, 0]) : [x / (3 * s), y / (3 * s)];
}
export function bbox(P) { let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity; for (const p of P) { a = Math.min(a, p[0]); b = Math.min(b, p[1]); c = Math.max(c, p[0]); d = Math.max(d, p[1]); } return [a, b, c, d]; }
/** a point well inside a (possibly concave) polygon: coarse-to-fine pole of inaccessibility */
export function innerPoint(P) {
  const [x0, y0, x1, y1] = bbox(P); let best = centroid(P), bd = -sdPoly(P, ...best), sx = (x1 - x0) / 2, sy = (y1 - y0) / 2, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  for (let k = 0; k < 4; k++) { for (let i = -6; i <= 6; i++) for (let j = -6; j <= 6; j++) { const x = cx + sx * i / 6, y = cy + sy * j / 6, d = -sdPoly(P, x, y); if (d > bd) { bd = d; best = [x, y]; } } [cx, cy] = best; sx /= 5; sy /= 5; }
  return best;
}
/** convex hull (CCW) */
export function hull(pts) {
  const p = [...pts].sort((a, b) => a[0] - b[0] || a[1] - b[1]), half = q => { const h = []; for (const c of q) { while (h.length > 1) { const a = h[h.length - 2], b = h[h.length - 1]; if ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) > 0) break; h.pop(); } h.push(c); } h.pop(); return h; };
  return [...half(p), ...half(p.reverse())];
}

// --- views and tracks ---------------------------------------------------------------------------------------------------------------
// A *view* is the logical camera: {x,y,z, az, el, fov} – az = plan azimuth of the viewing direction (CCW from +x), el = elevation (up +),
// fov = vertical degrees on a 16:10 screen. Roll does not exist, so the horizon is level by construction.
export const viewOf = (eye, look, fov) => { const dx = look[0] - eye[0], dy = look[1] - eye[1], dz = look[2] - eye[2], h = Math.hypot(dx, dy); return { x: eye[0], y: eye[1], z: eye[2], az: h > 1e-6 ? Math.atan2(dy, dx) : PI / 2, el: clamp(Math.atan2(dz, h), -EL, EL), fov }; };
export const dirOf = (v, out = []) => { const c = Math.cos(v.el); out[0] = Math.cos(v.az) * c; out[1] = Math.sin(v.az) * c; out[2] = Math.sin(v.el); return out; };
export const EL = 89.98 * D2R;
export const lookAt = (v, d = 10) => { const n = dirOf(v); return [v.x + n[0] * d, v.y + n[1] * d, v.z + n[2] * d]; };
const logF = f => Math.log(Math.tan(f * D2R / 2)), expF = l => 2 * Math.atan(Math.exp(l)) * R2D;

/**
 * Dense camera track. rows = [x,y,z,az,el,fov,(cost)] ; playback position is measured by a cost integral (metres / local speed + radians / turn rate),
 * so perceived speed is constant however the rows are spaced. `speed(row)` in m/s (number or function), `turn` in rad/s.
 */
export class Track {
  constructor(rows, { speed = 1, turn = 70 * D2R } = {}) {
    this.rows = rows; const n = rows.length, s = this.s = new Float64Array(n), sp = typeof speed === 'function' ? speed : () => speed;
    for (let i = 1; i < n; i++) { rows[i][3] = nearAngle(rows[i][3], rows[i - 1][3]); }
    for (let i = 1; i < n; i++) {
      const a = rows[i - 1], b = rows[i], d = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]), v = (sp(a) + sp(b)) / 2, w = Math.hypot((b[3] - a[3]) * Math.cos((a[4] + b[4]) / 2), b[4] - a[4]);
      s[i] = s[i - 1] + Math.hypot(d / v, w / turn) + Math.abs(logF(b[5]) - logF(a[5])) * .35 + 1e-9;
    }
    this.length = s[n - 1]; this.k = 1;
  }
  /** metres travelled */
  get metres() { let d = 0; for (let i = 1; i < this.rows.length; i++) { const a = this.rows[i - 1], b = this.rows[i]; d += Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]); } return d; }
  /** view at relative position p 0..1 */
  at(p, out = {}) {
    const { rows: R, s } = this, q = sat(p) * this.length; let k = this.k; if (k >= R.length || s[k - 1] > q) k = 1; while (k < R.length - 1 && s[k] < q) k++; this.k = k;
    const t = sat((q - s[k - 1]) / (s[k] - s[k - 1] || 1)), a = R[k - 1], b = R[k];
    out.x = lerp(a[0], b[0], t); out.y = lerp(a[1], b[1], t); out.z = lerp(a[2], b[2], t); out.az = lerp(a[3], b[3], t); out.el = lerp(a[4], b[4], t); out.fov = expF(lerp(logF(a[5]), logF(b[5]), t)); return out;
  }
}

/** Centripetal Catmull-Rom through points of any dimension (first `m` components define the knot spacing). Returns `per` samples per span + the last point. */
export function spline(P, per = 16, m = 3, alpha = .5) {
  const n = P.length, D = P[0].length; if (n < 3) { const o = []; for (let i = 0; i < n - 1; i++) for (let k = 0; k < per; k++) o.push(P[i].map((v, d) => lerp(v, P[i + 1][d], k / per))); o.push([...P[n - 1]]); return o; }
  const q = [P[0].map((v, d) => 2 * v - P[1][d]), ...P, P[n - 1].map((v, d) => 2 * v - P[n - 2][d])], out = [];
  const gap = (a, b) => { let s = 0; for (let d = 0; d < m; d++) s += (a[d] - b[d]) ** 2; return Math.max(s ** (alpha / 2), 1e-4); };
  for (let i = 1; i < n; i++) {
    const [a, b, c, e] = [q[i - 1], q[i], q[i + 1], q[i + 2]], t1 = gap(a, b), t2 = gap(b, c), t3 = gap(c, e);
    for (let k = 0; k < per; k++) {
      const u = k / per, u2 = u * u, u3 = u2 * u, r = new Array(D);
      for (let d = 0; d < D; d++) { // non-uniform tangents, then Hermite
        const m1 = t2 * ((b[d] - a[d]) / t1 - (c[d] - a[d]) / (t1 + t2) + (c[d] - b[d]) / t2), m2 = t2 * ((c[d] - b[d]) / t2 - (e[d] - b[d]) / (t2 + t3) + (e[d] - c[d]) / t3);
        r[d] = (2 * u3 - 3 * u2 + 1) * b[d] + (u3 - 2 * u2 + u) * m1 + (3 * u2 - 2 * u3) * c[d] + (u3 - u2) * m2;
      }
      out.push(r);
    }
  }
  out.push([...P[n - 1]]); return out;
}
/** in-place smoothing of column c with fixed ends (repeated box blur in index space) */
export function blur(rows, c, radius, passes = 3) {
  const n = rows.length; if (n < 3) return rows;
  for (let p = 0; p < passes; p++) { const v = rows.map(r => r[c]); for (let i = 1; i < n - 1; i++) { const w = Math.min(radius, i, n - 1 - i); let s = 0; for (let k = -w; k <= w; k++) s += v[i + k]; rows[i][c] = s / (2 * w + 1); } }
  return rows;
}
/** resample a polyline (first 3 columns = position) to roughly even steps */
export function resample(rows, step) {
  const out = [rows[0]]; let need = step;
  for (let i = 1; i < rows.length; i++) { const a = rows[i - 1], b = rows[i], d = Math.hypot(b[0] - a[0], b[1] - a[1], (b[2] || 0) - (a[2] || 0)); let at = 0; while (at + need <= d) { at += need; need = step; out.push(a.map((v, k) => lerp(v, b[k], at / d))); } need -= d - at; }
  const l = rows[rows.length - 1], e = out[out.length - 1]; if (out.length > 1 && Math.hypot(l[0] - e[0], l[1] - e[1], (l[2] || 0) - (e[2] || 0)) < step * .35) out.pop(); out.push(l); return out;
}
