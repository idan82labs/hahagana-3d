// State of the model as a link and as a short code. main.js already reads cam, look, fov, time, level, office, mode, cutaway, explode, lights,
// weather, ev, lang from the address; this file adds `fit` (layouts and palettes, e.g. fit=L05-3.open.sand_L07.exec.oak), `view` (which window of the
// office), `dfov` (angle of view independent of the window's proportions) and `lens` (camera body of a view matched to a picture: elevation, azimuth,
// roll in rad). The code carries the same, except the language, for pages without an address of their own (embedded in a frame): <NAME OF THE BUILDING>-…
// Picture quality and density of rays are left out of both: they belong to the device, not to the view.
import { DEFAULTS } from '../core/store.js';
const r = (v, d = 2) => +(+v).toFixed(d), DEG = Math.PI / 180, LIGHTS = ['auto', 'on', 'off'], WEATHER = ['clear', 'clouds', 'wet'], MODES = ['orbit', 'office', 'walk'];

/** layouts/palettes -> compact string; a floor where every office has the same choice is written once */
export function encodeFit(layouts, palettes, data) {
  const out = [], done = new Set(), ids = new Set([...Object.keys(layouts || {}), ...Object.keys(palettes || {})]), val = id => `${layouts?.[id] || ''}.${palettes?.[id] || ''}`;
  for (const l of data.levels) { const all = data.byLevel[l.id] || []; if (all.length < 2 || !all.every(o => ids.has(o.id))) continue; const v = val(all[0].id); if (all.every(o => val(o.id) === v)) { out.push(`${l.id}.${v}`); all.forEach(o => done.add(o.id)); } }
  for (const id of ids) if (!done.has(id) && data.byId.has(id)) out.push(`${id}.${val(id)}`); return out.join('_');
}
export function decodeFit(str, data) {
  const layouts = {}, palettes = {}, ok = v => /^[\w]{1,24}$/.test(v || '');
  for (const part of String(str || '').split('_')) { const [id, l, p] = part.split('.'), ids = data.byId.has(id) ? [id] : (data.byLevel[id] || []).map(o => o.id); for (const i of ids) { if (ok(l) && data.layoutIds.includes(l)) layouts[i] = l; if (ok(p) && data.palettes.some(q => q.id === p)) palettes[i] = p; } } return { layouts, palettes };
}

/** what is on the screen now */
function snapshot(app) {
  const { ctx, store, data, ui } = app, { time, level, office, cutaway, explode, ev, lights, weather, mode, layouts, palettes } = store.get(), v = app.cam.pose(), d = ctx.camera?.userData?.fovDesign;
  return { time, level, office, cutaway, explode, ev, lights, weather, mode: MODES.includes(mode) ? mode : 'orbit', view: mode === 'office' ? ui.get('viewIndex') || 0 : 0, fit: encodeFit(layouts, palettes, data), eye: v?.eye, look: v?.look, fov: v?.fov, dfov: d > 0 ? d : v?.fov, lens: v?.lens };
}
/** links and codes get cut off and mistyped on their way: every value is checked, whoever delivers it */
function tidy(v, data) {
  const within = (x, a, b, d) => (typeof x === 'number' && Number.isFinite(x) ? Math.min(b, Math.max(a, x)) : d), known = (x, list, d) => (list.includes(x) ? x : d), floor = k => (k && data.level(k) ? k : null), office = v.office && data.byId.has(v.office) ? v.office : null;
  return {
    time: within(v.time, 0, 24, DEFAULTS.time), explode: within(v.explode, 0, 1, 0), ev: within(v.ev, -4, 4, 0), lights: known(v.lights, LIGHTS, 'auto'), weather: known(v.weather, WEATHER, 'clear'), office,
    level: (office && data.byId.get(office).level) || floor(v.level), cutaway: floor(v.cutaway), mode: v.mode === 'office' && !office ? 'orbit' : known(v.mode, [...MODES, 'tour', 'photo'], 'orbit'),
  };
}

// --- link
export function buildLink(app) {
  const s = snapshot(app), q = new URLSearchParams({ lang: app.store.get('lang'), time: r(s.time) }), nums = (v, d) => v.map(x => r(x, d)).join();
  if (s.eye) { q.set('cam', nums(s.eye)); q.set('look', nums(s.look)); q.set('fov', r(s.fov, 1)); q.set('dfov', r(s.dfov, 1)); if (s.lens) q.set('lens', nums([s.lens.d, s.lens.a, s.lens.roll || 0], 4)); }
  for (const k of ['level', 'office', 'cutaway']) if (s[k]) q.set(k, s[k]); if (s.mode !== 'orbit') q.set('mode', s.mode); if (s.view) q.set('view', s.view);
  if (s.explode) q.set('explode', r(s.explode)); if (s.ev) q.set('ev', r(s.ev)); if (s.lights !== 'auto') q.set('lights', s.lights); if (s.weather !== 'clear') q.set('weather', s.weather); if (s.fit) q.set('fit', s.fit);
  const base = location.origin === 'null' ? location.href.split(/[?#]/)[0] : location.origin + location.pathname; return `${base}?${q.toString().replaceAll('%2C', ',')}`;
}
function fromQuery(Q) {
  const n = k => (Q.has(k) ? +Q.get(k) : undefined), three = k => { const v = (Q.get(k) || '').split(',').map(Number); return v.length === 3 && v.every(Number.isFinite) ? v : null; }, l = three('lens'), o = { eye: three('cam'), look: three('look'), dfov: n('dfov') ?? n('fov'), lens: Q.has('lens') && l && { d: l[0], a: l[1], roll: l[2] }, fit: Q.get('fit') || '', view: n('view') };
  for (const k of ['time', 'explode', 'ev']) o[k] = n(k); for (const k of ['level', 'office', 'cutaway', 'lights', 'weather', 'mode']) o[k] = Q.get(k); return o;
}

// --- code: version, the fields below bit by bit, one group per fit-out, all as one number in letters and digits. The number is a multiple of 1021,
// so a wrong or missing character is noticed.
const AB = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz', VERSION = 1;
/** what a code of this building begins with: storeys and offices are only numbers in it, so the code of another building must not open here */
export const sign = data => `${(data.short.replace(/[^0-9A-Za-z]/g, '') || data.house.id.replace(/[^0-9A-Za-z]/g, '') || 'view').toUpperCase()}-`;
const num = (lo, step, bits) => [bits, v => Math.round(((v || 0) - lo) / step), n => r(lo + n * step, 5)], one = list => [2, v => list.indexOf(v), n => list[n]];
const FIELDS = { time: num(0, .01, 12), x: num(-2600, .01, 19), y: num(-2600, .01, 19), z: num(-50, .01, 17), az: num(0, 360 / 65536, 16), el: num(-90, 180 / 32768, 15), far: num(0, .5, 12), dfov: num(0, .1, 11), explode: num(0, .01, 7), ev: num(-4, .1, 7), lights: one(LIGHTS), weather: one(WEATHER), mode: one(MODES), view: num(0, 1, 3) }, LENS = num(-.8192, .0002, 13);
/** bits for the numbers of storeys, offices of a storey and palettes: more than in the first version only in a building that has more of them */
const room = d => [d.levels.length, Math.max(0, ...Object.values(d.byLevel).map(l => l.length)), d.palettes.length].map((n, i) => Math.max([4, 5, 3][i], n.toString(2).length));

export function buildCode(app) {
  const s = snapshot(app), { levels, byLevel, byId, layoutIds, palettes } = app.data, [L, O, P] = room(app.data); let b = ''; const put = (v, bits) => { b += Math.min(2 ** bits - 1, Math.max(0, v || 0)).toString(2).padStart(bits, '0'); }, where = id => { const l = levels.findIndex(q => q.id === (byId.get(id)?.level || id)); put(l + 1, L); put(l < 0 ? 0 : byLevel[levels[l].id].findIndex(o => o.id === id) + 1, O); };
  const eye = s.eye || [0, 0, 0], d = (s.look || [0, 1, 0]).map((v, i) => v - eye[i]), far = Math.hypot(...d) || 1, f = { ...s, x: eye[0], y: eye[1], z: eye[2], az: (Math.atan2(d[1], d[0]) / DEG + 360) % 360, el: Math.asin(d[2] / far) / DEG, far };
  put(VERSION, 4); for (const [k, [bits, to]] of Object.entries(FIELDS)) put(to(f[k]), bits); put(s.lens ? 1 : 0, 1); if (s.lens) for (const v of [s.lens.d, s.lens.a, s.lens.roll]) put(LENS[1](v), LENS[0]);
  where(s.office || s.level || ''); put(levels.findIndex(l => l.id === s.cutaway) + 1, L); const fits = s.fit.split('_').filter(Boolean).slice(0, 127); put(fits.length, 7); for (const q of fits) { const [id, l, p] = q.split('.'); where(id); put(layoutIds.indexOf(l) + 1, 3); put(palettes.findIndex(v => v.id === p) + 1, P); }
  let n = BigInt(`0b1${b}`) << 10n; n += (1021n - (n % 1021n)) % 1021n; let out = ''; for (; n; n /= 62n) out = AB[Number(n % 62n)] + out; return sign(app.data) + out;
}
function fromCode(text, data) {
  let n = 0n; for (const c of text) n = n * 62n + BigInt(AB.indexOf(c)); if (n % 1021n) return null; const b = (n >> 10n).toString(2).slice(1), { levels, byLevel, layoutIds, palettes } = data, [L, O, P] = room(data); let i = 0; const get = bits => { const v = parseInt(b.slice(i, i + bits), 2); i += bits; return v; }, where = () => { const l = levels[get(L) - 1]?.id || null, o = get(O); return { level: l, office: (l && byLevel[l][o - 1]?.id) || null }; };
  if (get(4) !== VERSION) return null; const f = {}; for (const [k, [bits, , from]] of Object.entries(FIELDS)) f[k] = from(get(bits)); const lens = get(1) ? { d: LENS[2](get(LENS[0])), a: LENS[2](get(LENS[0])), roll: LENS[2](get(LENS[0])) } : null, at = where(), cutaway = levels[get(L) - 1]?.id || null, fit = [];
  for (let k = get(7); k > 0; k--) { const w = where(), l = layoutIds[get(3) - 1] || '', p = palettes[get(P) - 1]?.id || ''; if (w.level) fit.push(`${w.office || w.level}.${l}.${p}`); } if (i !== b.length) return null;
  const { x, y, z, az, el, far, ...o } = f, c = Math.cos(el * DEG); return { ...o, ...at, cutaway, lens, fit: fit.join('_'), eye: [x, y, z], look: [x + far * c * Math.cos(az * DEG), y + far * c * Math.sin(az * DEG), z + far * Math.sin(el * DEG)] };
}

// --- back into the model
/** what somebody pasted: a code, also in the middle of a message, or a whole link; null when it is neither */
export function read(app, text) {
  const s = String(text || '').trim(), code = new RegExp(`${sign(app.data)}([0-9A-Za-z]{20,})`).exec(s)?.[1] || (/^[0-9A-Za-z]{20,}$/.test(s) ? s : null); if (code) return fromCode(code, app.data); const q = /\?(\S*\bcam=\S*)/.exec(s); return q ? fromQuery(new URLSearchParams(q[1])) : null;
}
/** the same picture in this window: a view sent from a desk shows as much of the building on a phone, a view matched to a picture keeps its lens. The rule
 *  for the angle of view is navigation's own; without it the factor is read from what navigation publishes. */
function aim(app, v, force) {
  const { ctx } = app, nav = ctx.nav; if (!nav?.setPose || !v.eye || !v.look) return; const tan = a => Math.tan(a * DEG / 2), now = ctx.camera.userData.fovDesign, k = now > 0 ? tan(nav.fov) / tan(now) : 1, fov = !(v.dfov > 1 && v.dfov < 150) ? nav.fov : app.fitFov ? app.fitFov(v.dfov, ctx.camera.aspect) : 2 * Math.atan(tan(v.dfov) * k) / DEG;
  if (force || v.lens || Math.abs(fov - nav.fov) > .15) nav.setPose({ eye: v.eye, look: v.look, fov, ...(v.lens && { lens: { ...v.lens, w: 1 } }) });
}
/** shows a pasted state in the running model and returns the one it replaces, so that this can be undone */
export function show(app, v) {
  const was = snapshot(app), { store, ui, data, act } = app, { mode, ...s } = tidy(v, data), out = mode === 'orbit', phone = ui.get('form') !== 'desk'; app.clock.stop(); for (let i = 0; i < 2 && act.inside(); i++) act.leave({ quiet: true }); // first outside, or navigation would follow the change of floor from window to window
  store.set({ ...s, ...decodeFit(v.fit, data) }); ui.set({ viewIndex: Math.max(0, v.view || 0), home: null, compare: {}, big: false, end: null, start: out && !!s.level, tab: phone && out && s.level ? 'floors' : null }); aim(app, v, true); return was;
}
/** what the address adds on top of main.js; called once when the interface starts */
export function restore(app) {
  const { ctx, store, data, ui } = app, Q = ctx.params, s = store.get(); if (Q.has('fit')) { const f = decodeFit(Q.get('fit'), data); store.set({ layouts: { ...s.layouts, ...f.layouts }, palettes: { ...s.palettes, ...f.palettes } }); }
  store.set(tidy(s, data)); if (Q.has('view')) ui.set({ viewIndex: Math.max(0, parseInt(Q.get('view'), 10) || 0) });
}
/** second half, once the window is measured */
export function settle(app) { const { params, deterministic } = app.ctx; if (!deterministic && params.has('dfov')) aim(app, fromQuery(params), false); }
