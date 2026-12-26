// The only place that writes the three.js camera. Turns a logical view {x,y,z,az,el,fov} into position, orientation, lens and depth range.
//
// Architectural perspective: near the horizontal the camera body stays level (verticals stay vertical) and the picture is framed by an
// off-centre projection, like the rise of a shift lens. The amount is published in `camera.userData.lensShift = {x, y}` (NDC: where the
// picture centre sits relative to the optical axis; half picture = 1) and applied through three.js' own mechanism, `camera.view`
// (setViewOffset), so `camera.updateProjectionMatrix()` always reproduces it: P[8] = x, P[9] = y. A renderer that builds its own matrix reads
// fov, aspect, zoom and `camera.view`; temporal jitter is simply added to elements 8 and 9. Nobody may assume a symmetric frustum.
//
// The direction (az, el) of a view always means the centre of the picture. A `lens` says how the camera body is turned against it:
// `{d, a, w, roll}` – body elevation = el - d, body azimuth = az + a (rad), roll = clockwise (rad), w = weight against the automatic rule. A picture
// solved by camera matching (shots.json `pp`) has a fixed lens; when the visitor moves on it fades out and the picture centre stays where it is.
import { clamp, D2R, dirOf, EL, lerp, R2D, smooth, spring, Spr, wrap } from './math.js';

/** design fov (vertical degrees, composed for 3:2 … 2:1 pictures) → vertical fov for this window: portrait phones see wider, ultra-wide screens do not distort */
export function fitFov(fov, aspect) {
  let t = Math.tan(fov * D2R / 2); if (aspect < 1.45) t *= (1.45 / aspect) ** .6; else if (aspect > 2.1) t *= (2.1 / aspect) ** .75;
  return clamp(2 * Math.atan(t) * R2D, 6, Math.max(fov, 94));
}
/** the design fov that shows exactly `fov` vertical degrees in this window */
export function unfitFov(fov, aspect) { let t = Math.tan(fov * D2R / 2); if (aspect < 1.45) t /= (1.45 / aspect) ** .6; else if (aspect > 2.1) t /= (2.1 / aspect) ** .75; return 2 * Math.atan(t) * R2D; }
/** 0..1: how much of the elevation is taken by the lens instead of tilting the camera; el in rad, h = height above ground */
export function shiftAmount(el, h) {
  const e = el * R2D; if (e >= 0) return 1 - smooth(20, 38, e);
  const k = smooth(12, 40, h); return 1 - smooth(lerp(9, 3, k), lerp(24, 11, k), -e);
}
/** unit vectors of a camera body (B frame): forward, right, up; roll = clockwise */
function body(az, e, roll) { const ca = Math.cos(az), sa = Math.sin(az), ce = Math.cos(e), se = Math.sin(e), c = Math.cos(roll), q = Math.sin(roll), u = [-ca * se, -sa * se, ce]; return { f: [ca * ce, sa * ce, se], r: [c * sa - q * u[0], -c * ca - q * u[1], -q * ce], u: [q * sa + c * u[0], -q * ca + c * u[1], c * ce] }; }
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
/** shots.json entry → {view, lens}: a camera whose principal point is not the picture centre, expressed by the picture centre; in a window of
 *  other proportions the matched frame stays in the middle */
export function fromShot(s) {
  const [ex, ey, ez] = s.eye, dx = s.look[0] - ex, dy = s.look[1] - ey, h = Math.hypot(dx, dy), t = Math.tan(s.fov * D2R / 2), az = h > 1e-9 ? Math.atan2(dy, dx) : Math.PI / 2, e = Math.atan2(s.look[2] - ez, h), roll = (s.roll || 0) * D2R, A = s.size ? s.size[0] / s.size[1] : 16 / 9, X = s.pp ? (.5 - s.pp[0]) * 2 * t * A : 0, Y = s.pp ? (s.pp[1] - .5) * 2 * t : 0;
  if (!s.pp && !s.size) return { view: { x: ex, y: ey, z: ez, az, el: clamp(e, -EL, EL), fov: s.fov, focus: [...s.look] }, lens: null }; // placed by hand: straight verticals by the automatic rule
  const { f, r, u } = body(az, e, roll), n = f.map((v, i) => v + X * r[i] + Y * u[i]), l = Math.hypot(...n), a1 = Math.atan2(n[1], n[0]), e1 = Math.asin(n[2] / l); // solved: reproduced exactly
  return { view: { x: ex, y: ey, z: ez, az: a1, el: e1, fov: 2 * Math.atan(t / l) * R2D, focus: null }, lens: { d: e1 - e, a: wrap(az - a1), w: 1, roll } };
}
export const AUTO = Object.freeze({ d: 0, a: 0, w: 0, roll: 0 });

export function createRig(ctx) {
  const { camera } = ctx, el = ctx.canvas, inset = { x: Spr(0), y: Spr(0) }, mode = Spr(1);
  const shift = { enabled: true, /** 0..1 user strength */ strength: 1, /** current share of the elevation taken by the lens */ amount: 0, x: 0, y: 0 }, S = { fx: 0, fy: 0, fz: 0, rx: 0, ry: 0, rz: 0, ux: 0, uy: 0, uz: 0, tx: 1, ty: 1, x: 0, y: 0, z: 0 };
  let aspectFov = !ctx.deterministic; camera.rotation.order = 'YXZ'; camera.userData.lensShift = { x: 0, y: 0 }; const size = () => [el.clientWidth || innerWidth, el.clientHeight || innerHeight];
  const rig = {
    shift, S, view: null, fov: camera.fov,
    /** fixed lenses blended by s (0 = a, 1 = b); AUTO = the automatic rule */
    lens: { a: AUTO, b: AUTO, s: 1 },
    get lensNow() { const { a, b, s } = this.lens; return s >= 1 ? b : s <= 0 ? a : { d: lerp(a.w ? a.d : b.d, b.w ? b.d : a.d, s), a: lerp((a.a || 0) * a.w, (b.a || 0) * b.w, s), w: lerp(a.w, b.w, s), roll: lerp((a.roll || 0) * a.w, (b.roll || 0) * b.w, s) }; },
    /** part of the window covered by panels (CSS px); the subject is centred in what remains */
    setInsets({ left = 0, right = 0, top = 0, bottom = 0 } = {}, now = false) { const [w, h] = size(); inset.x.g = (right - left) / w; inset.y.g = (top - bottom) / h; if (now) { inset.x.x = inset.x.g; inset.y.x = inset.y.g; } },
    /** @param o {firstPerson: bool, ground: height above ground, near: metres} */
    apply(v, o, dt = 0) {
      this.view = v; mode.g = o.firstPerson ? 0 : 1; if (dt === 0) { mode.x = mode.g; mode.v = 0; } else { spring(inset.x, .5, dt); spring(inset.y, .5, dt); spring(mode, .35, dt); }
      const fov = this.fov = aspectFov ? fitFov(v.fov, camera.aspect) : v.fov, { a, b, s } = this.lens, auto = shift.enabled ? v.el * shiftAmount(v.el, o.ground) * shift.strength * mode.x : 0, dA = lerp(auto, a.d, a.w), dB = lerp(auto, b.d, b.w), d = lerp(dA, dB, s), turn = lerp((a.a || 0) * a.w, (b.a || 0) * b.w, s), roll = lerp((a.roll || 0) * a.w, (b.roll || 0) * b.w, s); // d, turn = what the lens takes
      let e = clamp(v.el, -EL, EL), t = Math.tan(fov * D2R / 2), X = 0, Y = 0; if (Math.abs(d) + Math.abs(turn) > 1e-7) e -= d; const az = v.az + turn, { f, r, u } = body(az, e, roll); if (Math.abs(d) + Math.abs(turn) > 1e-7) { const n = dirOf(v), z = Math.max(.15, dot(n, f)); X = dot(n, r) / z; Y = dot(n, u) / z; t = Math.min(t / z, 6); } // same picture centre and scale, body closer to level
      shift.amount = Math.abs(v.el) > 1e-6 ? d / v.el : 0; shift.x = X / (t * camera.aspect) + inset.x.x; shift.y = Y / t + inset.y.x; camera.userData.lensShift.x = shift.x; camera.userData.lensShift.y = shift.y; camera.userData.fovDesign = v.fov;
      camera.position.set(v.x, v.z, -v.y); camera.rotation.set(e, az - Math.PI / 2, -roll, 'YXZ'); camera.fov = 2 * Math.atan(t) * R2D; camera.near = 2 ** (Math.round(Math.log2(clamp(o.near, .05, 2)) * 2) / 2); camera.far = 30000;
      const off = Math.abs(shift.x) + Math.abs(shift.y) > 1e-9; if (off || camera.view?.enabled) camera.view = { enabled: off, fullWidth: 1, fullHeight: 1, offsetX: shift.x / 2, offsetY: -shift.y / 2, width: 1, height: 1 };
      camera.updateProjectionMatrix(); camera.updateMatrixWorld();
      S.x = v.x; S.y = v.y; S.z = v.z; [S.fx, S.fy, S.fz] = f; [S.rx, S.ry, S.rz] = r; [S.ux, S.uy, S.uz] = u; S.tx = t * camera.aspect; S.ty = t;
    },
    /** ray through a window position (CSS px), B frame, unjittered */
    ray(cx, cy) { const r = el.getBoundingClientRect(), a = ((cx - r.left) / r.width * 2 - 1 + shift.x) * S.tx, b = (1 - (cy - r.top) / r.height * 2 + shift.y) * S.ty, d = [S.fx + S.rx * a + S.ux * b, S.fy + S.ry * a + S.uy * b, S.fz + S.rz * a + S.uz * b], l = Math.hypot(...d); return { o: [S.x, S.y, S.z], d: d.map(v => v / l) }; },
    /** B point → {x, y (CSS px), depth (m), on (inside the window)} */
    project(p) { const dx = p[0] - S.x, dy = p[1] - S.y, dz = p[2] - S.z, w = dx * S.fx + dy * S.fy + dz * S.fz, r = el.getBoundingClientRect(), q = w > .01 ? w : .01, a = (dx * S.rx + dy * S.ry + dz * S.rz) / q / S.tx - shift.x, b = (dx * S.ux + dy * S.uy + dz * S.uz) / q / S.ty - shift.y; return { x: r.left + (a + 1) / 2 * r.width, y: r.top + (1 - b) / 2 * r.height, depth: w, on: w > .01 && Math.abs(a) <= 1 && Math.abs(b) <= 1 }; },
    /** how far out a B point lies in the picture of a view, once everything has settled: 1 = at the edge of the part that no panel covers, Infinity = behind the
     *  camera. ground = height of the eye above the ground (decides about the automatic lens shift) */
    preview(v, ground) {
      const d = shift.enabled ? v.el * shiftAmount(v.el, ground) * shift.strength : 0, { f, r, u } = body(v.az, clamp(v.el, -EL, EL) - d, 0), n = dirOf(v), z = Math.max(.15, dot(n, f)), X = dot(n, r) / z, Y = dot(n, u) / z, [hx, hy] = rig.half(v.fov);
      return p => { const q = [p[0] - v.x, p[1] - v.y, p[2] - v.z], w = dot(q, f); return w > .1 ? Math.max(Math.abs(dot(q, r) / w - X) * z / hx, Math.abs(dot(q, u) / w - Y) * z / hy) : Infinity; };
    },
    /** half extents of the free part of the picture at 1 m for a design fov: [tan(h/2), tan(v/2)] */
    half(fov) { const t = Math.tan((aspectFov ? fitFov(fov, camera.aspect) : fov) * D2R / 2); return [t * camera.aspect * (1 - Math.min(.6, Math.abs(inset.x.g))), t * (1 - Math.min(.6, Math.abs(inset.y.g)))]; },
    /** real vertical degrees in this window → design fov */
    design(fov) { return aspectFov ? unfitFov(fov, camera.aspect) : fov; },
    size, set aspectFov(on) { aspectFov = on; }, get aspectFov() { return aspectFov; },
  };
  return rig;
}
