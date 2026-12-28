// Transient tool panels: section and floor separation, quality with live measurements, photo, share link, location, and the phone's "more" menu.
import { h, mem, framed } from './dom.js';
import { icon } from './icons.js';
import { heading, range, segmented } from './controls.js';
import { t, num, nameOf, officeName, clock, ltr, dirName, said } from './i18n.js';
import { buildCode, buildLink, read, show, sign } from './share.js';
import { RAYS, rayStats, gathered, cardOf } from './rays.js';
import { benchGroup } from './benchmark.js';
import { picture } from '../core/picture.js';
import { phone, release } from '../core/version.js'; import { BASE, stories } from '../core/guard.js';

export function sectionPanel(app, S) {
  const { store, data } = app, L = data.levels.filter(l => l.role !== 'roof'), whole = L.length, idx = v => { const i = L.findIndex(l => l.id === v); return i < 0 ? whole : i; };
  const cut = range({ label: t('section.cut'), min: 0, max: whole, step: 1, value: idx(store.get('cutaway')), format: v => (v >= whole ? t('section.whole') : t('section.upTo', { floor: nameOf(L[v]) })), oninput: v => store.set({ cutaway: v >= whole ? null : L[v].id }) });
  const exp = range({ label: t('section.explode'), min: 0, max: 100, step: 1, value: Math.round(store.get('explode') * 100), format: v => (v ? ltr(`${v}%`) : t('section.closed')), oninput: v => store.set({ explode: v / 100 }) });
  S.on(store, 'cutaway', v => cut.set(idx(v))); S.on(store, 'explode', v => exp.set(Math.round(v * 100)));
  const reset = h('button.txt', { type: 'button', 'data-k': 'secreset', onclick: () => store.set({ cutaway: null, explode: 0 }) }, icon('undo', 16), t('reset')), paint = () => { reset.disabled = !store.get('cutaway') && !store.get('explode'); }; S.on(store, 'cutaway', paint); S.on(store, 'explode', paint); paint();
  return [h('div.stack', null, cut.el, exp.el), h('p.hint', null, t('section.hint')), reset];
}

/** the live numbers in the order of the panel: name, where it comes from (a = main loop, r = ray tracing), how it is written. One that is missing is not shown */
const big = v => (v >= 1e6 ? `${num(v / 1e6, 1)}M` : num(v)), LIVE = [
  ['perPixel', (a, r) => r.perPixel, v => num(v, v < 10 ? 2 : 0)], ['collected', (a, r) => r.collected, v => num(v)], ['mrays', (a, r) => r.mraysPerSecond, v => num(v, v < 100 ? 1 : 0)], ['perFrame', (a, r) => r.raysPerFrame, big],
  ['fps', a => 1000 / a.ms, v => num(v)], ['tris', a => a.tris, big],
];
/** one sentence about the path tracer (ctx.gpu, src/gpu): what it does now, or why it does nothing */
function pathsLine(ctx) {
  const g = ctx.gpu, why = g?.reason || ''; if (g.state === 'none') return t('paths.none'); if (ctx.store.get('paths') !== 'auto') return t('paths.offHint');
  if (g.state === 'failed') return t(/slow|25 s/.test(why) ? 'paths.slow' : /suitable|software/.test(why) ? 'paths.card' : 'paths.fail'); for (const k of ['quality', 'inside', 'rays']) if (why.includes(k)) return t(`paths.${k}`); if (g.state === 'loading') return t('paths.load');
  return /tracing|shown/.test(g.state) && g.progress?.spp > 0 ? t('paths.now', { n: num(g.progress.spp), of: num(g.progress.target) }) : t('paths.autoHint');
}
/** the two versions of the page (core/version.js), on computers that may have either: which one this is, and the way to the other one */
function versionGroup({ ctx, toast }) {
  const v = ctx.version; if (!v?.own) return []; const go = () => { if (v.pick(!v.fast) === false) toast(t('version.fixed')); };
  return [heading(t('version')), h('p.hint', null, t(v.fast ? 'version.fastHint' : 'version.fullHint')), h('div.acts.bg', null, h('button.btn.line', { type: 'button', 'data-k': 'version', onclick: go }, t(v.fast ? 'version.toFull' : 'version.toFast')))];
}
export function qualityPanel(app, S) {
  const { store, ui, ctx, toast } = app, now = h('small'), rows = new Map(), list = h('div.radios', { role: 'radiogroup', 'aria-label': t('quality') });
  const again = k => !!ctx.broke && /medium|high|ultra/.test(k), name = k => t(`q.${k}`); // phones, after a visit that was broken off: everything above low takes a new start (core/guard.js)
  for (const k of ['auto', 'low', 'medium', ...(phone ? [] : ['high', 'ultra'])]) { const b = h('label.rad', null, h('input', { type: 'radio', name: 'quality', value: k, 'data-k': `q${k}`, onchange: () => { mem.set('quality', k); if (again(k)) ctx.full(); else store.set({ quality: k }); } }), h('span', null, name(k))); rows.set(k, b.firstChild); list.append(b); }
  /** phones: live rays are a wish of their own, and the page starts again for them (`live` in core/version.js) */ const live = ctx.version?.live, own = !!live?.can;
  const rays = segmented({ label: t('rays'), cls: 'wide rays', options: own ? ['on', 'off'].map(id => ({ id, label: t(`rays.${id}`) })) : RAYS.map(id => ({ id, label: t(`rays.${id}`) })), value: own ? (live.on ? 'on' : 'off') : store.get('rays'), onpick: v => { if (!own) { store.set({ rays: v }); mem.set('rays', v); } else if ((v === 'on') !== live.on && live.pick(v === 'on') === false) { rays.set(live.on ? 'on' : 'off'); toast(t('rays.fixed')); } } }), about = h('p.hint.one');
  const paths = ctx.gpu?.state && segmented({ label: t('paths'), cls: 'wide paths', options: ['auto', 'off'].map(id => ({ id, label: t(`paths.${id}`) })), value: store.get('paths'), onpick: v => { store.set({ paths: v }); mem.set('paths', v); } }), light = h('p.hint.one'); // phones have no ctx.gpu
  const mark = () => {
    const q = store.get('quality'), r = store.get('rays'), tier = ctx.quality?.name || 'high'; for (const [k, b] of rows) b.checked = k === q; const l = ctx.ladder?.on ? ctx.ladder : null, say = t('q.now', { q: l ? t('q.step', { q: name(l.rung.group), n: l.n, of: l.of }) : name(tier) }), moves = ctx.motion?.fps || 0 /* phones: at rest they leave out every other picture on purpose */, fps = moves || (l && !ctx.motion ? l.fps : 0), line = fps > 0 ? `${say} · ${t(moves ? 'q.moving' : 'bench.fps', { n: num(fps) })}` : say; if (now.textContent !== line) now.textContent = line; const b = rows.get(q)?.parentNode; if (b && now.parentNode !== b) b.append(now); // under the one that is picked
    about.textContent = t(own ? (live.on ? 'rays.onHint' : 'rays.ask') : ctx.wg && l ? (r === 'off' ? 'rays.offHint' : l.rung.extra.rays < 0 ? 'rays.low' : 'rays.autoHint') : !ctx.rtfx?.stats ? (ctx.version?.own && ctx.version.fast ? 'rays.full' : live?.old ? 'rays.old' : 'rays.none') : r !== 'off' && !ui.get('traced') && (ctx.ladder?.on ? ctx.ladder.rung.rays[0] < 0 : tier === 'low') ? 'rays.low' : `rays.${r}Hint`); if (paths) light.textContent = pathsLine(ctx);
  };
  S.on(store, 'quality', mark); S.on(store, 'rays', v => { if (!own) rays.set(v); mark(); measure(); }); S.on(ui, 'traced', () => measure()); if (paths) S.on(store, 'paths', v => { paths.set(v); mark(); }); mark();

  const cells = LIVE.map(([k, get, write]) => { const dd = h('dd', { dir: 'ltr' }); return { k, get, write, dd, el: h('div', null, h('dt', null, t(`q.${k}`)), dd) }; }), dl = h('dl.cells.two', { hidden: true }), wait = h('p.hint', null, t('q.wait')), card = cardOf(ctx.renderer), scale = h('dd'), inner = h('div', { hidden: true }, h('dt', null, t('q.scale')), scale); let shown = '';
  function measure() {
    const a = window.__STATS || {}, r = ui.get('traced') ? { ...rayStats(ctx), collected: gathered(ctx) } : {}, l = cells.filter(c => { const v = c.get(a, r); if (!Number.isFinite(v)) return false; c.dd.textContent = c.write(v); return true; }), key = l.map(c => c.k).join(); if (key !== shown) { shown = key; dl.replaceChildren(...l.map(c => c.el)); dl.hidden = !l.length; wait.hidden = !!l.length; }
    inner.hidden = !a.drawn || !a.canvas; if (!inner.hidden) scale.textContent = t('bench.of', { a: ltr(a.drawn.join(' × ')), b: ltr(a.canvas.join(' × ')) }); mark();
  }
  measure(); const id = setInterval(measure, 500); S.add(() => clearInterval(id));
  return [list, heading(t('rays')), rays.el, about, ...(paths ? [heading(t('paths')), ctx.gpu.state !== 'none' && paths.el, light] : []), ...versionGroup(app), heading(t('q.measured')), wait, dl, h('dl.kv', null, card && h('div', null, h('dt', null, t('q.card')), card === 'soft' ? h('dd', null, t('q.soft')) : h('dd', { dir: 'ltr' }, card)), inner, release && h('div', null, h('dt', null, t('q.release')), h('dd', { dir: 'ltr' }, `${release}${ctx.quality?.lean ? ` · ${ctx.broke + (phone ? BASE : 0)}` : ''}`))), h('p.hint', null, t(phone ? 'q.hintPhone' : 'q.hint')), ...(phone ? stories().map(s => h('p.hint', { dir: 'ltr' }, s)) : []) /* visits that broke off: core/guard.js */, ...benchGroup(app, S)];
}

const fileName = app => `${app.data.short.replace(/[^\p{L}\p{N}_-]+/gu, '-')}${app.store.get('office') ? `-${app.store.get('office')}` : app.store.get('level') ? `-${app.store.get('level')}` : ''}-${clock(app.store.get('time')).replace(':', '')}.png`;
/** a picture for the visitor: a file, or, where a page may not start downloads, the picture itself to copy or to save by hand */
function hand(app, blob) {
  if (framed) { app.picture = blob; app.act.sheet('picture'); return; } const a = h('a', { href: URL.createObjectURL(blob), download: fileName(app) }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); app.toast(t('photo.saved'));
}
/** the picture on the screen */
async function saveScreen(app) { try { hand(app, await picture(app.ctx)); } catch (e) { app.ctx.report?.('ui.save', e); app.toast(t('photo.failed')); } }
/** progress may be a fraction, a percentage or an object – whatever the tracer publishes */
function progressOf(p) {
  if (typeof p === 'number') return { f: p > 1 ? p / 100 : p }; if (!p || typeof p !== 'object') return { f: 0 };
  const a = [p.spp, p.samples, p.done, p.pass].find(Number.isFinite), b = [p.total, p.target, p.max, p.spp_total].find(Number.isFinite), f = [p.f, p.fraction, p.progress, p.value].find(Number.isFinite) ?? (b ? a / b : 0); return { f: Math.min(1, f), a, b };
}
export function photoPanel(app, S) {
  const { store, ctx, ui } = app, can = () => typeof ctx.photo?.start === 'function', body = h('div.stack'), ev = range({ label: t('exposure'), min: -2, max: 2, step: .1, value: store.get('ev') || 0, format: v => ltr(`${v > 0 ? '+' : ''}${num(v, 1)}`), mid: true, oninput: v => store.set({ ev: v }) }); S.on(store, 'ev', v => ev.set(v)); let timer = 0; S.add(() => clearInterval(timer));
  const quick = () => h('button.btn.line', { type: 'button', 'data-k': 'quick', onclick: () => saveScreen(app) }, icon(framed ? 'camera' : 'download', 18), t('photo.quick'));
  const finish = () => { clearInterval(timer); if (store.get('mode') === 'photo') store.set({ mode: ui.get('photoFrom') || 'orbit' }); };
  async function start() {
    const spp = ui.get('spp'), was = store.get('mode'); ui.set({ photo: 'running', photoAt: performance.now(), photoFrom: was === 'photo' ? 'orbit' : was }); if (was !== 'photo') store.set({ mode: 'photo' });
    try { const r = ctx.photo.start({ spp }); if (r?.then) { await r; if (ui.get('photo') === 'running') ui.set({ photo: 'done' }); } } catch (e) { ctx.report?.('photo', e); app.toast(t('photo.failed')); ui.set({ photo: 'idle' }); finish(); }
  }
  const stop = () => { try { ctx.photo.stop?.(); } catch (e) { ctx.report?.('photo', e); } const f = progressOf(ctx.photo?.progress).f; finish(); ui.set({ photo: f > 0 ? 'done' : 'idle' }); }, fresh = () => { try { ctx.photo.stop?.(); } catch { /* already stopped */ } finish(); ui.set({ photo: 'idle' }); };
  async function save() { try { const b = await ctx.photo.save?.(); if (b instanceof Blob) hand(app, b); else if (framed) throw new Error('photo.save() gave no picture'); else app.toast(t('photo.saved')); } catch (e) { ctx.report?.('photo', e); app.toast(t('photo.failed')); } }
  function paint() {
    clearInterval(timer); const st = can() ? ui.get('photo') : 'none';
    if (st === 'none') body.replaceChildren(h('p.lead', null, t('photo.none')), ev.el, quick());
    else if (st === 'running') {
      const bar = h('i'), pct = h('b.pct', { dir: 'ltr' }, '0%'), of = h('span'), left = h('span'), step = () => { const q = progressOf(ctx.photo.progress), sec = (performance.now() - ui.get('photoAt')) / 1000, rest = q.f > .02 ? sec / q.f - sec : 0; bar.style.width = `${(q.f * 100).toFixed(1)}%`; pct.textContent = `${Math.floor(q.f * 100)}%`; of.textContent = q.b ? t('photo.of', { a: num(q.a), b: num(q.b) }) : ''; left.textContent = rest > 1 ? t('photo.left', { t: rest > 90 ? t('photo.min', { n: Math.round(rest / 60) }) : t('photo.sec', { n: Math.round(rest) }) }) : ''; box.setAttribute('aria-valuenow', Math.round(q.f * 100)); if (q.f >= 1) { finish(); ui.set({ photo: 'done' }); } }, box = h('div.prog', { role: 'progressbar', 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-label': t('photo.running') }, bar);
      body.replaceChildren(h('div.ph-run', null, pct, h('p', null, t('photo.running'), of, left)), box, h('div.acts', null, h('button.btn.line', { type: 'button', 'data-k': 'pstop', onclick: stop }, icon('stop', 18), t('photo.stop')))); step(); timer = setInterval(step, 250);
    } else if (st === 'done') body.replaceChildren(h('p.lead', null, t('photo.done')), h('div.acts', null, h('button.btn', { type: 'button', 'data-k': 'psave', onclick: save }, icon(framed ? 'expand' : 'download', 18), t(framed ? 'photo.open' : 'photo.save')), h('button.btn.line', { type: 'button', 'data-k': 'pnew', onclick: fresh }, t('photo.again'))));
    else { const q = segmented({ label: t('photo.samples'), options: [64, 256, 1024].map(v => ({ id: v, label: num(v) })), value: ui.get('spp'), onpick: v => ui.set({ spp: v }), cls: 'wide' }); const off = ui.on('spp', q.set); S.add(off); body.replaceChildren(h('p.lead', null, t('photo.intro')), h('div', null, h('p.lab', null, t('photo.samples')), q.el), ev.el, h('div.acts', null, h('button.btn', { type: 'button', 'data-k': 'pstart', onclick: start }, icon('camera', 18), t('photo.start')), quick())); }
  }
  S.on(ui, 'photo', paint); paint(); return [body];
}

/** a link, or a short code where the page has no address of its own; and a field for a code (or a link) that somebody sent */
export function sharePanel(app, S) {
  const { store, act } = app, kind = framed ? 'code' : 'link', box = h('input.link', { type: 'text', readonly: true, dir: 'ltr', 'aria-label': t(`share.${kind}`), 'data-k': 'link', onfocus: e => e.target.select() }), inc = h('ul.inc.col'), parcel = () => ({ title: app.data.name(), [framed ? 'text' : 'url']: box.value });
  const paint = () => { box.value = (framed ? buildCode : buildLink)(app); const s = store.get(), o = app.data.byId.get(s.office), fits = act.counts(); inc.replaceChildren(...[t('share.view', { dir: dirName(app.cam.bearing()) }), clock(s.time), o ? `${officeName(o)}, ${nameOf(app.data.level(o.level))}` : s.level && nameOf(app.data.level(s.level)), fits, s.weather !== 'clear' && t(`weather.${s.weather}`), s.lights !== 'auto' && `${t('lights')}: ${t(`lights.${s.lights}`)}`].filter(Boolean).map(x => h('li', null, x))); };
  let raf = 0; S.on(store, '*', () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(paint); }); S.add(() => cancelAnimationFrame(raf)); paint();
  const copy = async () => { paint(); const ok = t(`share.copied.${kind}`); try { await navigator.clipboard.writeText(box.value); app.toast(ok); } catch { box.focus(); box.select(); app.toast(document.execCommand?.('copy') ? ok : t('share.manual')); } };
  const bad = h('p.bad', { id: 'badcode', role: 'alert' }), field = h('input.link.in', { type: 'text', dir: 'ltr', placeholder: `${sign(app.data)}…`, 'aria-label': t('share.paste'), 'aria-describedby': 'badcode', 'data-k': 'paste', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false' });
  const open = () => { const v = read(app, field.value); if (!v) { field.setAttribute('aria-invalid', 'true'); bad.textContent = t('share.bad'); field.focus(); return; } const was = show(app, v); app.toast(t('share.opened'), { label: t('undo'), run: () => show(app, was) }); };
  field.addEventListener('input', e => { field.removeAttribute('aria-invalid'); bad.textContent = ''; if (e.inputType === 'insertFromPaste' && read(app, field.value)) open(); }); field.addEventListener('keydown', e => { if (e.key === 'Enter') open(); });
  return [h('p.lead', null, t(`share.intro.${kind}`)), box, h('div.acts', null, h('button.btn', { type: 'button', 'data-k': 'copy', onclick: copy }, icon('link', 18), t(`share.copy.${kind}`)), typeof navigator.share === 'function' && (!framed || navigator.canShare?.(parcel())) && h('button.btn.line', { type: 'button', 'data-k': 'send', onclick: () => { paint(); navigator.share(parcel()).catch(() => {}); } }, icon('share', 18), t('share.send'))),
    heading(t('share.includes')), inc, h('details.got', { open: framed }, h('summary', null, t('share.got')), h('div.duo', null, field, h('button.btn.line', { type: 'button', 'data-k': 'opencode', onclick: open }, t('share.open'))), bad)];
}

/** where the building stands, minutes by car and its facts, all from data/building.json: what it does not say has no heading and no line here */
export function placePanel({ data }) {
  const F = data.facts, given = l => (Array.isArray(l) ? l : []).filter(x => said(x)), drive = given(F.drive).filter(d => d.min > 0), far = Math.max(10, ...drive.map(d => d.min)), facts = given(F.facts), cells = facts.filter(f => Number.isFinite(f.n)), lines = facts.filter(f => !Number.isFinite(f.n));
  const out = (url, k) => url && h('a.btn.line', { href: url.href, target: '_blank', rel: 'noopener noreferrer', 'aria-label': `${t(k)} (${t('place.newTab')})` }, framed ? ltr(url.host) : t(k), icon('out', 16)); // in a frame the link may be dead: then at least the address can be read
  const tel = F.links?.phone && h('a.btn.line', { href: `tel:${String(F.links.phone).replace(/[^\d+*#]/g, '')}`, 'aria-label': `${t('place.phone')}: ${F.links.phone}` }, ltr(F.links.phone)), links = [tel, out(data.link('maps'), 'place.map'), out(data.link('website'), 'place.site')].filter(Boolean);
  return [
    ...[F.tagline, F.address].map(x => said(x)).filter(Boolean).map(x => h('p.lead', null, x)),
    ...(drive.length ? [heading(t('place.drive')), h('ul.drive', null, ...drive.map(d => h('li', { 'aria-label': `${said(d)}, ${t('place.min', { n: d.min })}` }, h('b', { dir: 'ltr' }, String(d.min)), h('span', null, said(d)), h('i', { style: { width: `${d.min * 100 / far}%` } })))), said(F.drive_note) && h('p.hint', null, said(F.drive_note))] : []),
    ...(facts.length ? [heading(t('place.building')), cells.length > 0 && h('dl.cells.two', null, ...cells.map(f => h('div', null, h('dt', null, said(f)), h('dd', { dir: 'ltr' }, num(f.n, 1))))), lines.length > 0 && h('ul.inc.col', null, ...lines.map(f => h('li', null, said(f))))] : []),
    ...(links.length > 1 ? [h('div.acts', null, ...links)] : links),
  ].filter(Boolean);
}

/** phones: everything that does not deserve a tab of its own */
export function morePanel(app) {
  const { act, data } = app, row = (k, ic, label, run, small) => h('button.row', { type: 'button', 'data-k': `more${k}`, onclick: run }, icon(ic, 22), h('span.row-t', null, h('b', null, label), small && h('small', null, small)), icon('chevron', 16));
  return [h('div.rows', null, row('walk', 'walk', t('views.walk'), () => act.walk()), row('photo', 'camera', t('photo'), () => act.tab('photo')), row('share', 'share', t('share'), () => act.tab('share')), data.hasPlace && row('place', 'pin', t('place'), () => act.tab('place')), row('q', 'gauge', t('quality'), () => act.tab('quality')), row('help', 'help', t('help'), () => act.sheet('help')), row('about', 'info', t('about'), () => act.sheet('about')), row('hide', 'hide', t('hide'), () => act.hide(true)))];
}
