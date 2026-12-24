// Complete state <-> URL. main.js already reads cam, look, fov, time, level, office, mode, cutaway, explode, lights, weather, ev, q, lang;
// this file adds `fit` (layouts and palettes), `view` (which window of the office), `dfov` (angle of view independent of the window's proportions)
// and `lens` (camera body of a matched brochure view: elevation, azimuth, roll in rad). Example: fit=L05-3.open.sand_L07.exec.oak
const r = (v, d = 2) => +(+v).toFixed(d);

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

export function buildLink(app) {
  const { ctx, store, data } = app, s = store.get(), q = new URLSearchParams(), v = app.cam.pose(); q.set('lang', s.lang); q.set('time', r(s.time));
  if (v) { q.set('cam', v.eye.map(x => r(x)).join()); q.set('look', v.look.map(x => r(x)).join()); q.set('fov', r(v.fov, 1)); const d = ctx.camera?.userData?.fovDesign; if (d > 0) q.set('dfov', r(d, 1)); if (v.lens) q.set('lens', [v.lens.d, v.lens.a, v.lens.roll || 0].map(x => r(x, 4)).join()); }
  for (const k of ['level', 'office', 'cutaway']) if (s[k]) q.set(k, s[k]); if (s.mode && !['orbit', 'photo', 'tour'].includes(s.mode)) q.set('mode', s.mode); if (s.mode === 'office' && app.ui.get('viewIndex')) q.set('view', app.ui.get('viewIndex'));
  if (s.explode) q.set('explode', r(s.explode)); if (s.ev) q.set('ev', r(s.ev)); if (s.lights !== 'auto') q.set('lights', s.lights); if (s.weather !== 'clear') q.set('weather', s.weather); if (s.quality !== 'auto') q.set('q', s.quality);
  const fit = encodeFit(s.layouts, s.palettes, data); if (fit) q.set('fit', fit); const base = location.origin === 'null' ? location.href.split('?')[0] : location.origin + location.pathname; return `${base}?${q.toString().replaceAll('%2C', ',')}`;
}

/** what the URL adds on top of main.js; called once when the interface starts. Links get cut off and mistyped on their way, so every value is checked. */
export function restore(app) {
  const { ctx, store, data } = app, Q = ctx.params, s = store.get(), within = (v, a, b, d) => (typeof v === 'number' && Number.isFinite(v) ? Math.min(b, Math.max(a, v)) : d), known = (v, list, d) => (list.includes(v) ? v : d), floor = v => (v && data.level(v) ? v : null);
  if (Q.has('fit')) { const f = decodeFit(Q.get('fit'), data); store.set({ layouts: { ...s.layouts, ...f.layouts }, palettes: { ...s.palettes, ...f.palettes } }); }
  const office = s.office && data.byId.has(s.office) ? s.office : null;
  store.set({
    time: within(s.time, 0, 24, 19.35), explode: within(s.explode, 0, 1, 0), ev: within(s.ev, -4, 4, 0), lights: known(s.lights, ['auto', 'on', 'off'], 'auto'), weather: known(s.weather, ['clear', 'clouds', 'wet'], 'clear'),
    office, level: floor(s.level) || (office && data.byId.get(office).level) || null, cutaway: floor(s.cutaway), mode: s.mode === 'office' && !office ? 'orbit' : known(s.mode, ['orbit', 'walk', 'office', 'tour', 'photo'], 'orbit'),
  });
  if (Q.has('view')) app.ui.set({ viewIndex: Math.max(0, parseInt(Q.get('view'), 10) || 0) });
}

/** second half of a restore, once the window is measured: a link sent from a desk shows as much of the building on a phone, and a matched brochure
 *  view keeps its lens. `fit(design, aspect)` is navigation's own rule for the angle of view; without it the factor is read from what it publishes. */
export function settle(app, fit) {
  const { ctx } = app, Q = ctx.params, nav = ctx.nav, list = k => (Q.get(k) || '').split(',').map(Number), good = v => v.length === 3 && v.every(Number.isFinite), tan = a => Math.tan(a * Math.PI / 360), eye = list('cam'), look = list('look'), design = +Q.get('dfov');
  if (ctx.deterministic || !nav?.setPose || !good(eye) || !good(look) || !(design > 1 && design < 150)) return; const now = ctx.camera.userData.fovDesign, k = now > 0 ? tan(nav.fov) / tan(now) : 1, fov = fit ? fit(design, ctx.camera.aspect) : 2 * Math.atan(tan(design) * k) * 180 / Math.PI, l = Q.has('lens') ? list('lens') : [];
  if (good(l)) nav.setPose({ eye, look, fov, lens: { d: l[0], a: l[1], roll: l[2], w: 1 } }); else if (Math.abs(fov - nav.fov) > .15) nav.setPose({ eye, look, fov });
}
