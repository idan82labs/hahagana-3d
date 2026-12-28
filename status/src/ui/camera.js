// Camera moves asked for by the interface. Everything goes through ctx.nav; when navigation is missing the camera simply jumps.
import { bounds, heart } from './plan.js';

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], unit = v => { const l = Math.hypot(...v) || 1; return v.map(x => x / l); }, add = (a, b, k) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k];

/** eye/look that shows a box [x0,y0,z0,x1,y1,z1] inside the part of the window that the panels leave free. dir points from the box to the camera.
 *  view = {w, h, inset, centred}; centred: navigation already moves the picture into the free part (lens shift), only the size matters */
export function frameBox(box, dir, fov, view) {
  const { w, h, inset, centred } = view, T = Math.tan(fov * Math.PI / 360), A = w / h, n = unit(dir), f = n.map(v => -v), r = unit([f[1], -f[0], 0]), u = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]], c = [(box[0] + box[3]) / 2, (box[1] + box[4]) / 2, (box[2] + box[5]) / 2];
  const kx = Math.max(.35, 1 - (inset.left + inset.right) / w), ky = Math.max(.35, 1 - (inset.top + inset.bottom) / h), m = 1.06, P = [], [X0, X1, Y0, Y1] = centred ? [-kx, kx, -ky, ky] : [-1 + 2 * inset.left / w, 1 - 2 * inset.right / w, -1 + 2 * inset.bottom / h, 1 - 2 * inset.top / h];
  for (let i = 0; i < 8; i++) { const p = sub([box[i & 1 ? 3 : 0], box[i & 2 ? 4 : 1], box[i & 4 ? 5 : 2]], c); P.push([dot(p, r), dot(p, u), dot(p, n)]); }
  const solve = D => { let a0 = -1e9, a1 = 1e9, b0 = -1e9, b1 = 1e9; for (const [x, y, z] of P) { const d = D - z; if (d < .5) return null; a0 = Math.max(a0, x * m - X1 * T * A * d); a1 = Math.min(a1, x * m - X0 * T * A * d); b0 = Math.max(b0, y * m - Y1 * T * d); b1 = Math.min(b1, y * m - Y0 * T * d); } return a0 <= a1 && b0 <= b1 ? [(a0 + a1) / 2, (b0 + b1) / 2] : null; };
  let lo = 1, hi = 900; for (let i = 0; i < 40; i++) { const D = (lo + hi) / 2; if (solve(D)) hi = D; else lo = D; } const [a, b] = solve(hi) || [0, 0], eye = add(add(add(c, n, hi), r, a), u, b); return { eye, look: add(eye, f, hi), fov };
}

export function createCamera(app) {
  const { ctx, store, data } = app, fr = ctx.frames, nav = () => ctx.nav || {}, can = f => typeof nav()[f] === 'function', has = () => !!ctx.camera && !!fr, flat = () => { if (store.get('explode')) store.set({ explode: 0 }); };
  let timer = 0; /** a flight may wait a moment, so that a double click still finds a camera at rest */ const run = (f, wait = 0) => { clearTimeout(timer); if (wait) timer = setTimeout(f, wait); else f(); };
  const free = () => ({ ...app.view(), centred: can('setInsets') }), lift = l => ctx.building?.levelOffset?.(l.id) || 0;
  /** without navigation a walk is the first view inside */ const indoors = () => ctx.shots?.[data.shots.find(k => ctx.shots[k].group === 'inside')];
  const cam = {
    /** {eye, look, fov} in the building frame; fov = vertical degrees of this window */
    pose() {
      if (can('getPose')) { const { eye, look, fov, lens } = nav().getPose(); return { eye, look, fov, ...(lens && { lens }) }; } if (!has()) return null;
      const c = ctx.camera, p = fr.three2b(c.position), v = fr.three2b(c.getWorldDirection(new ctx.THREE.Vector3())), q = c.userData.target; return { eye: p, look: add(p, v, q ? Math.max(4, c.position.distanceTo(q)) : 40), fov: c.fov };
    },
    bearing() { const v = nav().compass; if (Number.isFinite(v)) return v; return has() ? fr.bearing(ctx.camera.getWorldDirection(new ctx.THREE.Vector3())) : 0; },
    go(v, wait) { if (v) run(() => (can('flyTo') ? nav().flyTo(v) : ctx.setCam?.(v.eye, v.look, v.fov)), wait); },
    /** floor overview: seen from above the main front, so left and right match the drawn plan */
    level(id, wait) {
      const l = data.level(id); if (l) run(() => { if (can('frameLevel')) { nav().frameLevel(id); return; } const [x0, y0, x1, y1] = bounds(data.planNow(id)?.slab?.outer || data.outline()); cam.go(frameBox([x0, y0, l.ffl - (l.role === 'ground' ? 0 : 3), x1, y1, l.ffl + 3], [-.2, -.72, .82], 34, free())); }, wait);
    },
    /** one office from the same side and steeper, so that the partitions do not hide the furniture */
    office(o, wait) { const l = data.level(o.level); if (l && o.poly) run(() => { const [x0, y0, x1, y1] = bounds(o.poly), g = 2.2, z = l.ffl + lift(l); cam.go(frameBox([x0 - g, y0 - g, z, x1 + g, y1 + g, z + 2.4], [-.16, -.6, 1.05], 32, free())); }, wait); },
    enter(o, i = 0) {
      flat(); run(() => { if (can('enterOffice')) { nav().enterOffice(o.id, i); return; }
        if (store.get('cutaway')) store.set({ cutaway: null }); const v = o.views[i], z = (data.level(o.level)?.ffl || 0) + (v?.eye?.[2] || 1.6), a = (v ? data.house.toPlan(v.bearing) : -90) * Math.PI / 180, e = v?.eye || heart(o.poly), q = { eye: [e[0], e[1], z], look: [e[0] + Math.cos(a) * 20, e[1] + Math.sin(a) * 20, z - 1], fov: 66 };
        if (can('flyTo')) nav().flyTo({ ...q, cut: true }); else ctx.setCam?.(q.eye, q.look, q.fov); store.set({ mode: 'office', office: o.id, level: o.level }); });
    },
    leave() { clearTimeout(timer); const m = store.get('mode'); if (m === 'walk' && can('exitWalk')) nav().exitWalk(); else if (m === 'office' && can('exitOffice')) nav().exitOffice(); if (['office', 'walk'].includes(store.get('mode'))) store.set({ mode: 'orbit' }); },
    walk(level) { flat(); if (store.get('cutaway')) store.set({ cutaway: null }); run(() => { if (can('enterWalk')) { nav().enterWalk(level || data.house.ground?.id); return; } const s = indoors(); if (s) ctx.setCam?.(s.eye, s.look, s.fov); store.set({ mode: 'walk' }); }); },
    /** another storey while walking: by lift */
    ride(level) { if (can('takeElevator')) Promise.resolve(nav().takeElevator(level)).then(ok => { if (!ok && store.get('mode') === 'walk' && nav().place?.level !== level && !nav().moving) nav().enterWalk?.(level); }); else cam.walk(level); },
    /** the opposite side of the building; false when only our own list of windows can help */
    other() { if (!can('otherSide')) return false; nav().otherSide(); return true; },
    /** a view of shots.json; no name (a building without views) = the whole house */
    shot(name, { keepTime = false, wait = 0 } = {}) {
      const s = ctx.shots?.[name]; if (!s && name) return; const p = {}; for (const [k, off] of [['cutaway', null], ['explode', 0], ['level', null], ['office', null]]) if (store.get(k)) p[k] = off; store.set(p);
      run(() => { if (!s) { const { box: [x0, y0, x1, y1], top } = data.house.extent; store.set({ mode: 'orbit' }); cam.go(frameBox([x0, y0, 0, x1, y1, top], [-.55, -.8, .2], 36, free())); } else if (can('goShot')) nav().goShot(name); else { store.set({ mode: 'orbit' }); ctx.setCam?.(s.eye, s.look, s.fov); } }, wait); if (!keepTime && Number.isFinite(s?.time)) app.clock.glide(s.time);
    },
    tours() { const l = nav().tours; return Array.isArray(l) ? l : []; }, tour(id) { run(() => { if (can('startTour')) nav().startTour(id); }); },
    stopTour() { if (can('stopTour')) nav().stopTour(); if (store.get('mode') === 'tour') store.set({ mode: 'orbit' }); },
    pauseTour() { nav().pauseTour?.(!!nav().tour?.playing); }, stepTour(d) { (d > 0 ? nav().nextStep : nav().prevStep)?.call(nav()); },
    canWalk: () => can('enterWalk') || !!indoors(), canSpin: () => 'autoRotate' in nav(), get spin() { return !!nav().autoRotate; }, set spin(on) { if (cam.canSpin()) nav().autoRotate = on; },
  };
  return cam;
}
