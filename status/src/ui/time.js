// Time of day: the real path of the sun as the slider, presets, lights and weather. Plus the compass.
import { h, s, clamp } from './dom.js';
import { segmented } from './controls.js';
import { t, rtl, clock, dirName } from './i18n.js';
import { sunAt, phase, lightAt, PRESETS, SUN, T0, T1 } from './sun.js';
import { bounds, ring, scaleOf } from './plan.js';

const f1 = v => +v.toFixed(1), STEP = 1 / 12;
export function timeDock(app, S) {
  const { store, ui } = app, now = h('span.tm-c', { dir: 'ltr' }), ph = h('span.tm-p'), svg = s('svg.sunp', { 'aria-hidden': 'true' }), box = h('div.sunbox', { role: 'slider', tabindex: '0', 'data-k': 'time', 'aria-label': t('time.slider'), 'aria-valuemin': T0, 'aria-valuemax': T1 }, svg), dot = s('g.sun', null, s('circle.halo', { r: 11 }), s('circle.core', { r: 5.5 }));
  let W = 0, H = 0, hor = 0; const u = x => (x - T0) / (T1 - T0), X = x => { const q = 10 + u(x) * (W - 20); return rtl() ? W - q : q; }, inv = px => { const q = rtl() ? W - px : px; return clamp(T0 + (q - 10) / (W - 20) * (T1 - T0), T0, T1); }, Y = x => { const { el } = sunAt(x); return el >= 0 ? hor - (hor - 8) * Math.sin(el * Math.PI / 180) / Math.sin(SUN.top * Math.PI / 180) : hor + Math.min(1, -el / 32) * (H - hor - 17); };
  function draw() {
    W = box.clientWidth; H = box.clientHeight; if (!W) return; hor = H - 27; svg.setAttribute('viewBox', `0 0 ${W} ${H}`); const id = 'daylight', L = [], day = [], pre = [], post = []; for (let i = 0; i <= 80; i++) { const x = T0 + (T1 - T0) * i / 80; (x < SUN.rise ? pre : x > SUN.set ? post : day).push(`${f1(X(x))} ${f1(Y(x))}`); if (i % 4 === 0) L.push([X(x) / W, lightAt(x)]); }
    L.sort((a, b) => a[0] - b[0]); pre.push(`${f1(X(SUN.rise))} ${hor}`); day.unshift(`${f1(X(SUN.rise))} ${hor}`); day.push(`${f1(X(SUN.set))} ${hor}`); post.unshift(`${f1(X(SUN.set))} ${hor}`);
    const mark = (x, c) => [s('path.tick', { d: `M${f1(X(x))} ${hor - 3}v6` }), s('text.tk', { x: f1(clamp(X(x), 17, W - 17)), y: H - 3 }, c)];
    svg.replaceChildren(s('defs', null, s('linearGradient', { id, gradientUnits: 'userSpaceOnUse', x1: 0, x2: W, y1: 0, y2: 0 }, ...L.map(([o, c]) => s('stop', { offset: f1(o * 100) / 100, 'stop-color': c })))), s('path.horizon', { d: `M0 ${hor}H${W}` }), s('path.path-n', { d: `M${pre.join('L')}`, stroke: `url(#${id})` }), s('path.path-n', { d: `M${post.join('L')}`, stroke: `url(#${id})` }), s('path.path-d', { d: `M${day.join('L')}`, stroke: `url(#${id})` }), ...mark(SUN.rise, clock(SUN.rise)), ...mark(SUN.set, clock(SUN.set)), dot); paint(store.get('time'));
  }
  const pre = PRESETS.map(([k, x]) => h('button.pre', { type: 'button', 'data-k': `pre${k}`, 'aria-pressed': 'false', 'data-tip': clock(x), onclick: () => app.clock.glide(x) }, t(`phase.${k}`)));
  let last = ''; function paint(x) {
    if (W) { dot.setAttribute('transform', `translate(${f1(X(x))} ${f1(Y(x))})`); dot.style.setProperty('--sun', lightAt(x)); dot.classList.toggle('down', x < SUN.rise || x > SUN.set); } const c = clock(x), p = t(`phase.${phase(x)}`), k = c + p; if (k === last) return; last = k;
    now.textContent = c; ph.textContent = p; box.setAttribute('aria-valuenow', x.toFixed(2)); box.setAttribute('aria-valuetext', `${c}, ${p}`); PRESETS.forEach(([k], i) => pre[i].setAttribute('aria-pressed', String(k === phase(x)))); // the part of the day, also between the presets
  }
  const set = x => { app.clock.stop(); store.set({ time: clamp(Math.round(x / STEP) * STEP, T0, T1) }); };
  box.addEventListener('pointerdown', e => { if (e.button) return; e.preventDefault(); box.focus({ preventScroll: true }); box.setPointerCapture(e.pointerId); const mv = q => set(inv(q.clientX - box.getBoundingClientRect().left)), up = () => { box.removeEventListener('pointermove', mv); box.classList.remove('drag'); }; box.classList.add('drag'); mv(e); box.addEventListener('pointermove', mv); box.addEventListener('pointerup', up, { once: true }); box.addEventListener('pointercancel', up, { once: true }); });
  box.addEventListener('keydown', e => { const f = rtl() ? -1 : 1, d = { ArrowRight: f, ArrowLeft: -f, ArrowUp: 1, ArrowDown: -1, PageUp: 12, PageDown: -12 }[e.key]; if (d) set(store.get('time') + d * STEP); else if (e.key === 'Home') set(T0); else if (e.key === 'End') set(T1); else return; e.preventDefault(); });
  const ro = new ResizeObserver(draw); ro.observe(box); S.add(() => ro.disconnect()); S.on(store, 'time', paint); paint(store.get('time'));

  const lights = segmented({ label: t('lights'), look: 'icons', options: [['auto', 'auto'], ['on', 'bulb'], ['off', 'off']].map(([id, icon]) => ({ id, icon, label: t(`lights.${id}`) })), value: store.get('lights'), onpick: v => store.set({ lights: v }) }), weather = segmented({ label: t('weather'), look: 'icons', options: [['clear', 'sun'], ['clouds', 'cloud'], ['wet', 'wet']].map(([id, icon]) => ({ id, icon, label: t(`weather.${id}`) })), value: store.get('weather'), onpick: v => store.set({ weather: v }) });
  const wet = () => weather.show('wet', !!ui.get('traced') || store.get('weather') === 'wet'); // wet ground without traced mirror images looks wrong: no such choice then
  const people = app.ctx.people?.ready && segmented({ label: t('people'), look: 'icons', options: [[true, 'walk', 'on'], [false, 'hide', 'off']].map(([id, icon, k]) => ({ id, icon, label: t(`people.${k}`) })), value: store.get('people'), onpick: v => store.set({ people: v }) }); if (people) S.on(store, 'people', people.set);
  S.on(store, 'lights', lights.set); S.on(store, 'weather', v => { weather.set(v); wet(); }); S.on(ui, 'traced', wet); wet();
  return h('div.time', null, h('div.tm', null, now, ph), h('div.tm-m', null, box, h('div.pres', { role: 'group', 'aria-label': t('time') }, ...pre)), h('div.tm-s', null, h('div.tm-g', null, h('span.lab', null, t('lights')), lights.el), h('div.tm-g', null, h('span.lab', null, t('weather')), weather.el), people && h('div.tm-g', null, h('span.lab', null, t('people')), people.el)));
}

/** compass: the direction of view is up, the building turns with it, a small sun shows where the light comes from */
export function compass(app, S) {
  const { store, data } = app, rose = s('g'), sun = s('g.c-sun', null, s('circle', { cy: -31, r: 3 })), lab = h('span.dl'), n = s('text.c-n', { y: -20.5 }, t('N')), P = data.outline(), [x0, y0, x1, y1] = bounds(P), cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  let tick = ''; for (let a = 0; a < 360; a += 15) if (a) { const r = a % 90 ? 28.6 : 26.5, q = a * Math.PI / 180; tick += `M${f1(Math.sin(q) * 31)} ${f1(-Math.cos(q) * 31)}L${f1(Math.sin(q) * r)} ${f1(-Math.cos(q) * r)}`; }
  rose.append(s('path.c-tick', { d: tick }), n, s('g', { transform: `rotate(${f1(data.house.bearing - 90)}) scale(${+(.36 / scaleOf(x1 - x0, y1 - y0)).toFixed(3)}) translate(${f1(-cx)} ${f1(cy)})` }, s('path.c-bld', { d: ring(P) })), sun);
  const el = h('button.dial.field', { type: 'button', 'data-k': 'dial', 'data-tip': t('recentre'), onclick: () => app.act.recentre() }, s('svg', { viewBox: '-36 -36 72 72', width: 72, height: 72, 'aria-hidden': 'true' }, s('path.c-cone', { d: 'M0 0L-12 -33A35 35 0 0 1 12 -33Z' }), s('circle.c-ring', { r: 31 }), rose), lab); let last = null;
  const tickSun = x => { const q = sunAt(x); sun.setAttribute('transform', `rotate(${f1(q.az)})`); sun.classList.toggle('down', q.el < 0); }; S.on(store, 'time', tickSun, true);
  return { el, update(b) { const r = Math.round(b * 2) / 2; if (r === last) return; last = r; rose.setAttribute('transform', `rotate(${-r})`); n.setAttribute('transform', `rotate(${r} 0 -23.5)`); const d = dirName(b); if (lab.textContent !== d) lab.textContent = d; el.setAttribute('aria-label', `${t('compass', { deg: Math.round(b), dir: d })}. ${t('recentre')}`); } };
}
