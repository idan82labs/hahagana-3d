// Transient tool panels: section and floor separation, quality with live measurements, photo, share link, location, and the phone's "more" menu.
import { h } from './dom.js';
import { icon } from './icons.js';
import { heading, range, segmented } from './controls.js';
import { t, num, nameOf, clock, ltr, dirName } from './i18n.js';
import { buildLink } from './share.js';

export function sectionPanel(app, S) {
  const { store, data } = app, L = data.levels.filter(l => l.id !== 'L11'), whole = L.length, idx = v => { const i = L.findIndex(l => l.id === v); return i < 0 ? whole : i; };
  const cut = range({ label: t('section.cut'), min: 0, max: whole, step: 1, value: idx(store.get('cutaway')), format: v => (v >= whole ? t('section.whole') : t('section.upTo', { floor: nameOf(L[v]) })), oninput: v => store.set({ cutaway: v >= whole ? null : L[v].id }) });
  const exp = range({ label: t('section.explode'), min: 0, max: 100, step: 1, value: Math.round(store.get('explode') * 100), format: v => (v ? ltr(`${v}%`) : t('section.closed')), oninput: v => store.set({ explode: v / 100 }) });
  S.on(store, 'cutaway', v => cut.set(idx(v))); S.on(store, 'explode', v => exp.set(Math.round(v * 100)));
  const reset = h('button.txt', { type: 'button', 'data-k': 'secreset', onclick: () => store.set({ cutaway: null, explode: 0 }) }, icon('undo', 16), t('reset')), paint = () => { reset.disabled = !store.get('cutaway') && !store.get('explode'); }; S.on(store, 'cutaway', paint); S.on(store, 'explode', paint); paint();
  return [h('div.stack', null, cut.el, exp.el), h('p.hint', null, t('section.hint')), reset];
}

export function qualityPanel(app, S) {
  const { store, ctx } = app, val = {}, cell = k => h('div', null, h('dt', null, t(`q.${k}`)), (val[k] = h('dd', { dir: 'ltr' }, '–'))), now = h('small'), wait = h('p.hint', null, t('q.wait')), dl = h('dl.cells.two', { hidden: true }, ...['fps', 'ms', 'scale', 'tris'].map(cell)), rows = new Map(), list = h('div.radios', { role: 'radiogroup', 'aria-label': t('quality') });
  for (const k of ['auto', 'low', 'medium', 'high', 'ultra']) { const b = h('label.rad', null, h('input', { type: 'radio', name: 'quality', value: k, 'data-k': `q${k}`, onchange: () => { store.set({ quality: k }); try { localStorage.setItem('status.quality', k); } catch { /* private mode */ } } }), h('span', null, t(`q.${k}`)), k === 'auto' && now); rows.set(k, b.firstChild); list.append(b); }
  const mark = v => { for (const [k, r] of rows) r.checked = k === v; now.textContent = t('q.autoNow', { q: t(`q.${ctx.quality?.name || 'high'}`) }); }; S.on(store, 'quality', mark, true);
  const measure = () => { const q = window.__STATS; if (!q?.ms) return; wait.hidden = true; dl.hidden = false; val.fps.textContent = num(1000 / q.ms); val.ms.textContent = num(q.ms, 1); val.scale.textContent = `${num((q.scale ?? 1) * 100)}%`; val.tris.textContent = q.tris > 1e6 ? `${num(q.tris / 1e6, 1)}M` : num(q.tris); mark(store.get('quality')); };
  measure(); const id = setInterval(measure, 500); S.add(() => clearInterval(id)); return [list, h('p.hint', null, t('q.hint')), heading(t('q.measured')), wait, dl];
}

export const saveBlob = (blob, name) => { const a = h('a', { href: URL.createObjectURL(blob), download: name }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); };
const fileName = app => `STATUS${app.store.get('office') ? `-${app.store.get('office')}` : app.store.get('level') ? `-${app.store.get('level')}` : ''}-${clock(app.store.get('time')).replace(':', '')}.png`;
/** the picture on the screen; drawn and read back within one task, so the drawing buffer does not have to be preserved */
export function saveScreen(app) {
  const { ctx } = app, done = ok => app.toast(t(ok ? 'photo.saved' : 'photo.failed'));
  try { if (ctx.pipeline?.render) ctx.pipeline.render(0, ctx); else ctx.renderer.render(ctx.scene, ctx.camera); ctx.canvas.toBlob(b => { if (b) saveBlob(b, fileName(app)); done(!!b); }, 'image/png'); } catch (e) { ctx.report?.('ui.save', e); done(false); }
}
/** progress may be a fraction, a percentage or an object – whatever the tracer publishes */
function progressOf(p) {
  if (typeof p === 'number') return { f: p > 1 ? p / 100 : p }; if (!p || typeof p !== 'object') return { f: 0 };
  const a = [p.spp, p.samples, p.done, p.pass].find(Number.isFinite), b = [p.total, p.target, p.max, p.spp_total].find(Number.isFinite), f = [p.f, p.fraction, p.progress, p.value].find(Number.isFinite) ?? (b ? a / b : 0); return { f: Math.min(1, f), a, b };
}
export function photoPanel(app, S) {
  const { store, ctx, ui } = app, can = () => typeof ctx.photo?.start === 'function', body = h('div.stack'), ev = range({ label: t('exposure'), min: -2, max: 2, step: .1, value: store.get('ev') || 0, format: v => ltr(`${v > 0 ? '+' : ''}${num(v, 1)}`), mid: true, oninput: v => store.set({ ev: v }) }); S.on(store, 'ev', v => ev.set(v)); let timer = 0; S.add(() => clearInterval(timer));
  const quick = () => h('button.btn.line', { type: 'button', 'data-k': 'quick', onclick: () => saveScreen(app) }, icon('download', 18), t('photo.quick'));
  const finish = () => { clearInterval(timer); if (store.get('mode') === 'photo') store.set({ mode: ui.get('photoFrom') || 'orbit' }); };
  async function start() {
    const spp = ui.get('spp'), was = store.get('mode'); ui.set({ photo: 'running', photoAt: performance.now(), photoFrom: was === 'photo' ? 'orbit' : was }); if (was !== 'photo') store.set({ mode: 'photo' });
    try { const r = ctx.photo.start({ spp }); if (r?.then) { await r; if (ui.get('photo') === 'running') ui.set({ photo: 'done' }); } } catch (e) { ctx.report?.('photo', e); app.toast(t('photo.failed')); ui.set({ photo: 'idle' }); finish(); }
  }
  const stop = () => { try { ctx.photo.stop?.(); } catch (e) { ctx.report?.('photo', e); } const f = progressOf(ctx.photo?.progress).f; finish(); ui.set({ photo: f > 0 ? 'done' : 'idle' }); }, fresh = () => { try { ctx.photo.stop?.(); } catch { /* already stopped */ } finish(); ui.set({ photo: 'idle' }); };
  async function save() { try { const b = await ctx.photo.save?.(); if (b instanceof Blob) saveBlob(b, fileName(app)); app.toast(t('photo.saved')); } catch (e) { ctx.report?.('photo', e); app.toast(t('photo.failed')); } }
  function paint() {
    clearInterval(timer); const st = can() ? ui.get('photo') : 'none';
    if (st === 'none') body.replaceChildren(h('p.lead', null, t('photo.none')), ev.el, quick());
    else if (st === 'running') {
      const bar = h('i'), pct = h('b.pct', { dir: 'ltr' }, '0%'), of = h('span'), left = h('span'), step = () => { const q = progressOf(ctx.photo.progress), sec = (performance.now() - ui.get('photoAt')) / 1000, rest = q.f > .02 ? sec / q.f - sec : 0; bar.style.width = `${(q.f * 100).toFixed(1)}%`; pct.textContent = `${Math.floor(q.f * 100)}%`; of.textContent = q.b ? t('photo.of', { a: num(q.a), b: num(q.b) }) : ''; left.textContent = rest > 1 ? t('photo.left', { t: rest > 90 ? t('photo.min', { n: Math.round(rest / 60) }) : t('photo.sec', { n: Math.round(rest) }) }) : ''; box.setAttribute('aria-valuenow', Math.round(q.f * 100)); if (q.f >= 1) { finish(); ui.set({ photo: 'done' }); } }, box = h('div.prog', { role: 'progressbar', 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-label': t('photo.running') }, bar);
      body.replaceChildren(h('div.ph-run', null, pct, h('p', null, t('photo.running'), of, left)), box, h('div.acts', null, h('button.btn.line', { type: 'button', 'data-k': 'pstop', onclick: stop }, icon('stop', 18), t('photo.stop')))); step(); timer = setInterval(step, 250);
    } else if (st === 'done') body.replaceChildren(h('p.lead', null, t('photo.done')), h('div.acts', null, h('button.btn', { type: 'button', 'data-k': 'psave', onclick: save }, icon('download', 18), t('photo.save')), h('button.btn.line', { type: 'button', 'data-k': 'pnew', onclick: fresh }, t('photo.again'))));
    else { const q = segmented({ label: t('photo.samples'), options: [64, 256, 1024].map(v => ({ id: v, label: num(v) })), value: ui.get('spp'), onpick: v => ui.set({ spp: v }), cls: 'wide' }); const off = ui.on('spp', q.set); S.add(off); body.replaceChildren(h('p.lead', null, t('photo.intro')), h('div', null, h('p.lab', null, t('photo.samples')), q.el), ev.el, h('div.acts', null, h('button.btn', { type: 'button', 'data-k': 'pstart', onclick: start }, icon('camera', 18), t('photo.start')), quick())); }
  }
  S.on(ui, 'photo', paint); paint(); return [body];
}

export function sharePanel(app, S) {
  const { store, act } = app, box = h('input.link', { type: 'text', readonly: true, dir: 'ltr', 'aria-label': t('share.link'), 'data-k': 'link', onfocus: e => e.target.select() }), inc = h('ul.inc.col');
  const paint = () => { box.value = buildLink(app); const s = store.get(), o = app.data.byId.get(s.office), fits = act.counts(); inc.replaceChildren(...[t('share.view', { dir: dirName(app.cam.bearing()) }), clock(s.time), o ? `${t('office', { no: o.no })}, ${nameOf(app.data.level(o.level))}` : s.level && nameOf(app.data.level(s.level)), fits && fits, s.weather !== 'clear' && t(`weather.${s.weather}`), s.lights !== 'auto' && `${t('lights')}: ${t(`lights.${s.lights}`)}`].filter(Boolean).map(x => h('li', null, x))); };
  let raf = 0; S.on(store, '*', () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(paint); }); S.add(() => cancelAnimationFrame(raf)); paint();
  const copy = async () => { paint(); try { await navigator.clipboard.writeText(box.value); app.toast(t('share.copied')); } catch { box.focus(); box.select(); app.toast(t(document.execCommand?.('copy') ? 'share.copied' : 'share.manual')); } };
  return [h('p.lead', null, t('share.intro')), box, h('div.acts', null, h('button.btn', { type: 'button', 'data-k': 'copy', onclick: copy }, icon('link', 18), t('share.copy')), typeof navigator.share === 'function' && h('button.btn.line', { type: 'button', 'data-k': 'send', onclick: () => { paint(); navigator.share({ title: 'STATUS Business House', url: box.value }).catch(() => {}); } }, icon('share', 18), t('share.send'))), heading(t('share.includes')), inc];
}

// minutes by car and building facts as published by the developer
const DRIVE = [['checkpost', 4], ['yagur', 4], ['technion', 5], ['tunnels', 6], ['central', 6], ['denya', 6], ['uni', 7], ['port', 10]], GROSS = 26000, SITE = 'https://status-nesher.co.il/';
export function placePanel(app) {
  const floors = app.data.levels.filter(l => /^L(0[1-9]|10)$/.test(l.id)).length; return [
    h('p.lead', null, t('place.where')), heading(t('place.drive')), h('ul.drive', null, ...DRIVE.map(([k, m]) => h('li', { 'aria-label': `${t(`place.${k}`)}, ${t('place.min', { n: m })}` }, h('b', { dir: 'ltr' }, String(m)), h('span', null, t(`place.${k}`)), h('i', { style: { width: `${m * 10}%` } })))), h('p.hint', null, t('place.note')),
    heading(t('place.building')), h('dl.cells.two', null, h('div', null, h('dt', null, t('place.f1')), h('dd', { dir: 'ltr' }, num(GROSS))), h('div', null, h('dt', null, t('place.f2')), h('dd', { dir: 'ltr' }, String(floors)))), h('ul.inc.col', null, ...[1, 2, 3, 4].map(i => h('li', null, t(`place.b${i}`)))),
    h('a.btn.line', { href: SITE, target: '_blank', rel: 'noopener noreferrer', 'aria-label': `${t('place.site')} (${t('place.newTab')})` }, t('place.site'), icon('out', 16)),
  ];
}

/** phones: everything that does not deserve a tab of its own */
export function morePanel(app) {
  const { act } = app, row = (k, ic, label, run, small) => h('button.row', { type: 'button', 'data-k': `more${k}`, onclick: run }, icon(ic, 22), h('span.row-t', null, h('b', null, label), small && h('small', null, small)), icon('chevron', 16));
  return [h('div.rows', null, row('walk', 'walk', t('views.walk'), () => act.walk()), row('photo', 'camera', t('photo'), () => act.tab('photo')), row('share', 'share', t('share'), () => act.tab('share')), row('place', 'pin', t('place'), () => act.tab('place')), row('q', 'gauge', t('quality'), () => act.tab('quality')), row('help', 'help', t('help'), () => act.sheet('help')), row('about', 'info', t('about'), () => act.sheet('about')), row('hide', 'hide', t('hide'), () => act.hide(true)))];
}
