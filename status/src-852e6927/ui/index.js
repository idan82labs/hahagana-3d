// Interface of the model. create(ctx) fills #ui and returns { update, resize, toast, insets, link, act, state }.
// Two stores drive everything: ctx.store (what the model shows, shared with all modules) and app.ui (what the interface shows).
// Form factors: 'desk' = building strip, side panel, corner bar, sun dock; 'port' / 'land' = phones with tabs and sheets.
import { createStore } from '../core/store.js'; import { release } from '../core/version.js';
import { h, scope, slot, clamp, reduced, trap, mem } from './dom.js';
import { icon } from './icons.js';
import { iconBtn, eyebrow } from './controls.js';
import { t, num, has, setLang, getLang, rtl, nameOf, officeName, dirName, said } from './i18n.js';
import { createData } from './data.js';
import { createCamera } from './camera.js';
import { createActions } from './actions.js';
import { buildCode, buildLink, decodeFit, encodeFit, read, restore, settle, show } from './share.js';
import { strip, chips, floorList, floorFacts } from './strip.js';
import { floorPanel } from './floor.js';
import { officeCard } from './office.js';
import { timeDock, compass } from './time.js';
import { viewsPanel } from './views.js';
import { useSky, T0, T1 } from './sun.js';
import { sectionPanel, qualityPanel, photoPanel, sharePanel, placePanel, morePanel } from './tools.js';
import { helpSheet, aboutSheet, pictureSheet } from './sheets.js';
import { RAYS, rayWatch, raysLine } from './rays.js';
import { createBenchmark, benchLayer, benchSheet } from './benchmark.js';

const TOOLS = { views: viewsPanel, section: sectionPanel, photo: photoPanel, share: sharePanel, place: placePanel, quality: qualityPanel, more: morePanel }, SHEETS = { help: helpSheet, about: aboutSheet, picture: pictureSheet, bench: benchSheet };
const IDLE = 6000, IDLE_INSIDE = 3500;
const formOf = (w, h) => (w < 900 && h >= w ? 'port' : h < 560 || w < 960 ? 'land' : 'desk'); // small windows get the compact layout as well

/** moves the hour towards a preset instead of jumping */
function createClock(app) {
  const { store, ctx } = app; let to = null, from = 0, q = 0, dur = 1, mine = false; store.on('time', () => { if (!mine) to = null; });
  return { glide(v) { if (reduced() || ctx.deterministic) { store.set({ time: v }); return; } from = store.get('time'); to = v; q = 0; dur = clamp(.8 + Math.abs(v - from) * .13, .8, 2.2); }, stop() { to = null; }, update(dt) { if (to === null) return; q = Math.min(1, q + dt / dur); const e = q < .5 ? 4 * q ** 3 : 1 - (-2 * q + 2) ** 3 / 2, v = from + (to - from) * e; mine = true; store.set({ time: q >= 1 ? to : v }); mine = false; if (q >= 1) to = null; } };
}

export async function create(ctx) {
  const root = document.getElementById('ui'), { store } = ctx; setLang(store.get('lang'));
  const data = await createData(ctx), { house } = data; useSky(ctx.sky, house); if (!globalThis.__HOUSE?.facts) globalThis.__HOUSE?.dress?.(data.facts); /* a release whose page does not say which building it is */ const fitFov = await import('../nav/rig.js').then(m => m.fitFov, () => null), ui = createStore({ form: formOf(innerWidth, innerHeight), start: false, end: null, tab: null, snap: 'half', sheet: null, hidden: false, big: false, viewIndex: 0, hoverLevel: null, hoverOffice: null, compare: {}, home: null, before: null, place: null, lift: null, shot: null, photo: 'idle', spp: 256, hint: false, /** rays at work */ traced: false, /** what the running performance test does */ bench: null });
  if (!ctx.deterministic && !ctx.version?.live?.can && store.get('rays') === 'auto' && RAYS.includes(mem.get('rays'))) store.set({ rays: mem.get('rays') }); // per device, like the quality
  if (!ctx.deterministic && ['auto', 'off'].includes(mem.get('paths'))) store.set({ paths: mem.get('paths') });
  ui.merge = ui.merge.bind(ui); const app = { ctx, store, data, ui, fitFov, dir: dirName, touch: () => matchMedia('(pointer: coarse)').matches };
  app.clock = createClock(app); app.cam = createCamera(app); app.act = createActions(app); app.bench = createBenchmark(app); const { act } = app, S = scope(); let part = null, dial = null, mode = null, line = null, seen = {};
  const guard = (name, f) => { try { return f(); } catch (e) { ctx.report?.(`ui.${name}`, e); return h('p.empty', null, name); } };
  restore(app); { const o = data.byId.get(store.get('office')); if (o && store.get('level') !== o.level) store.set({ level: o.level }); } if (store.get('level') && !act.inside()) ui.set({ start: true, ...(ui.get('form') !== 'desk' ? { tab: 'floors' } : {}) });

  // --- layers that survive a rebuild
  const toasts = h('div.toasts', { role: 'status', 'aria-live': 'polite' }), live = h('div.sr', { role: 'status', 'aria-live': 'polite' }), tip = h('div.tip', { role: 'tooltip', id: 'tip' }), stage = h('div.layer'), hov = h('div.hov', { 'aria-hidden': 'true' }), peek = h('div.peekw'), modal = h('div.modals');
  root.replaceChildren(stage, hov, toasts, tip, peek, modal, live); if (ctx.deterministic) root.classList.add('still');
  app.say = x => { live.textContent = ''; requestAnimationFrame(() => { live.textContent = x; }); };
  app.toast = (text, action, ms = 4200) => { const el = h('div.toast.field', null, h('span', null, text), action && h('button.txt', { type: 'button', onclick: () => { action.run(); drop(); } }, action.label)), drop = () => { el.classList.add('out'); setTimeout(() => el.remove(), 260); }; toasts.replaceChildren(el); setTimeout(drop, action ? Math.max(7000, ms) : ms); };
  ctx.events.addEventListener('lost', () => app.toast(t('lost'), { label: t('lost.again'), run: () => ctx.again?.() }, 1e9)); // the graphics context went away again and again (core/guard.js)
  const told = { ...ctx.ended, at: [release, ctx.ended?.at, ctx.ended?.how].filter(Boolean).join(', ') }; // with the name of the release: a picture of the notice is then a complete report
  if (ctx.ended?.rays) ctx.events.addEventListener('ready', () => app.toast(t('rays.gone', told), null, 11000), { once: true }); // phones: only the live rays were too much (core/guard.js)
  else if (ctx.broke) ctx.events.addEventListener('ready', () => app.toast(t(!ctx.ended ? 'light' : ctx.bare ? 'broke2' : 'broke', told), { label: t('light.full'), run: () => ctx.full?.() }, ctx.ended ? 11000 : 6000), { once: true }); // the system broke off this visit or an earlier one (core/guard.js)
  else if (ctx.version?.fast) ctx.events.addEventListener('ready', () => { const why = ctx.version.news(); if (why) app.toast(t(`version.${why}`), { label: t(why === 'first' ? 'version.toFull' : 'version.anyway'), run: () => ctx.version.pick(false) }, 11000); }, { once: true }); // the page has taken the fast version by itself (core/version.js)

  // --- side panel contents, shared by all forms
  const startKind = () => (store.get('office') && data.byId.has(store.get('office')) ? 'office' : store.get('level') && data.level(store.get('level')) ? 'floor' : null);
  const startBody = s => { const k = startKind(); return k === 'office' ? guard('office', () => officeCard(app, s, store.get('office'))) : k === 'floor' ? guard('floor', () => floorPanel(app, s, store.get('level'))) : null; };
  const tool = (s, name) => [guard(name, () => TOOLS[name](app, s))].flat();
  const logo = cls => h(`button.mark.${cls}`, { type: 'button', 'data-k': 'mark', 'aria-label': `${data.name()}. ${t('home')}`, onclick: () => act.home() }, data.facts.brand?.mark ? h('i') /* its picture: --mark, index.html */ : h('b', { 'aria-hidden': 'true' }, data.initials));
  const langBtn = cls => h(`button.ib.lang.${cls}`, { type: 'button', 'data-k': 'lang', lang: getLang() === 'he' ? 'en' : 'he', 'aria-label': t('switchLang'), 'data-tip': t('switchLang'), onclick: () => act.lang() }, t('otherLang'));

  /** where a walking visitor is: "Lobby, Ground floor" */
  function placeText() { const q = ui.get('place'), l = q?.level && data.level(q.level); if (!l) return t(q ? 'mode.outside' : 'mode.walk'); const o = data.byId.get(q.office), r = o ? officeName(o) : q.room && has(`room.${q.room.kind}`) ? t(`room.${q.room.kind}`) : ''; return r ? t('mode.at', { office: r, floor: nameOf(l) }) : nameOf(l); }
  /** the running tour as navigation tells it */
  function tourNow() { const q = ctx.nav?.tour; if (!q || typeof q !== 'object') return null; const l = getLang(); return { id: q.id, name: nameOf(q), index: q.index ?? 0, count: q.count || 1, title: q[`title_${l}`] || '', text: q[`caption_${l}`] || '', playing: q.playing !== false, progress: clamp(q.progress || 0, 0, 1) }; }
  /** what the visitor is in the middle of: an office, a walk or a tour */
  function modeBar(s) {
    const el = h('div.modebar.field', { role: 'group' }), look = h('span.mb-l'), form = ui.get('form'), port = form === 'port'; let kind = null, segs = [], step = '';
    const exit = (label, k) => h('button.btn.line.sm', { type: 'button', 'data-k': 'exit', onclick: () => act.leave() }, icon(k, 16), label), ctl = (k, ic, label, run, cls) => iconBtn(ic, label, run, { 'data-k': k, cls });
    function sync() {
      const m = store.get('mode'), o = data.byId.get(store.get('office')), k = document.activeElement?.closest?.('.modebar [data-k]')?.dataset.k; kind = m === 'office' && o ? 'office' : m === 'walk' || m === 'office' ? 'walk' : m === 'tour' ? 'tour' : null; el.classList.toggle('on', !!kind); el.dataset.kind = kind || ''; el.inert = !kind; segs = []; if (!kind) return;
      if (kind === 'office') { const v = o.views[ui.get('viewIndex')], q = act.other(); el.replaceChildren(h('div.mb-t', null, h('b', null, t('mode.at', { office: officeName(o), floor: nameOf(data.level(o.level)) })), look, v && !port && h('span.mb-s', null, data.outlook(v.bearing).see)), h('div.mb-a', null, (q || ctx.nav?.otherSide) && h('button.btn.sm', { type: 'button', 'data-k': 'flip', 'data-tip': `${t('mode.flip')} (O)`, onclick: () => act.flip() }, icon('swap', 16), t('mode.flipShort')), h('button.btn.line.sm', { type: 'button', 'data-k': 'openfit', 'aria-pressed': String(form === 'desk' ? ui.get('start') : ui.get('tab') === 'floors'), onclick: () => (form === 'desk' ? ui.set({ start: !ui.get('start') }) : act.tab('floors')) }, icon('fit', 16), t('openFit')), exit(t('exit'), 'close'))); }
      else if (kind === 'walk') el.replaceChildren(h('div.mb-t', null, h('b', null, placeText()), look, h('span.mb-s', null, t(app.touch() ? 'mode.walkTouch' : 'mode.walkHint'))), h('div.mb-a', null, exit(t('mode.exitWalk'), 'close')));
      else { const q = tourNow(); step = q ? `${q.index}|${q.playing}` : ''; segs = Array.from({ length: q?.count || 0 }, () => h('i')); el.replaceChildren(h('div.mb-t', null, h('b', null, q?.name || t('mode.tour')), h('span.mb-l', null, q && t('mode.step', { i: q.index + 1, n: q.count }))), h('div.mb-a.tc', null, q && ctl('tprev', 'chevron', t('tour.prev'), () => app.cam.stepTour(-1), 'rev'), q && ctl('tplay', q.playing ? 'pause' : 'play', t(q.playing ? 'tour.pause' : 'tour.play'), () => app.cam.pauseTour()), q && ctl('tnext', 'chevron', t('tour.next'), () => app.cam.stepTour(1)), exit(t('mode.stop'), 'stop')), h('div.mb-p', { 'aria-hidden': 'true' }, ...segs)); tick(q); }
      if (k) (el.querySelector(`[data-k="${k}"]`) || el.querySelector('[data-k="exit"]'))?.focus({ preventScroll: true });
    }
    const tick = q => segs.forEach((i, n) => i.style.setProperty('--p', n < q.index ? 1 : n > q.index ? 0 : q.progress.toFixed(3)));
    mode = { sync, look(b) { if (kind === 'office' || kind === 'walk') { const x = t('mode.looking', { dir: dirName(b) }); if (look.textContent !== x) look.textContent = x; } }, tour() { if (kind !== 'tour') return; const q = tourNow(); if (!q) return; if (`${q.index}|${q.playing}` !== step) sync(); else tick(q); mode.say?.(q); } };
    for (const k of ['mode', 'office']) s.on(store, k, sync); for (const k of ['viewIndex', 'start', 'tab', 'place']) s.on(ui, k, sync); sync(); return el;
  }
  /** what a tour tells about the current stop */
  function caption(s) { const el = h('div.caption', { 'aria-live': 'polite' }); let key = ''; const say = q => { const k = q ? `${q.id}${q.index}` : ''; if (k === key) return; key = k; el.classList.toggle('on', !!(q && (q.title || q.text))); if (q) el.replaceChildren(h('b', null, q.title), h('p', null, q.text)); }; mode.say = say; const f = () => say(store.get('mode') === 'tour' ? tourNow() : null); s.on(store, 'mode', f); f(); return el; }
  /** in front of a lift: which floor? */
  function liftBox(s) {
    const el = h('div.lift.field', { role: 'group', 'aria-label': t('lift') }), sync = () => { const q = ui.get('lift'), on = !!q && store.get('mode') === 'walk'; el.classList.toggle('on', on); el.inert = !on; if (on) el.replaceChildren(h('p', null, t('lift.ask')), h('div.lift-f', null, ...q.levels.map(id => data.level(id)).filter(Boolean).map(l => h('button.chip', { type: 'button', 'data-k': `lift${l.id}`, 'aria-label': nameOf(l), 'aria-current': l.id === q.level ? 'true' : null, disabled: l.id === q.level, onclick: () => act.ride(l.id) }, data.no(l))))); }; s.on(ui, 'lift', sync); s.on(store, 'mode', sync); sync(); return el;
  }

  function desk(s) {
    const spine = h('nav.spine.field', { 'aria-label': t('floors.nav') }, logo('sm'), guard('strip', () => strip(app, s)), h('div.sp-b', null, langBtn(''), iconBtn('hide', `${t('hide')} (H)`, () => act.hide(true), { 'data-k': 'hide' })));
    const start = h('section.start.field', { 'aria-live': 'off' }), fill = slot(start, s, startBody); let key = null;
    const syncStart = () => { const on = ui.get('start') && !!startKind(), k = `${startKind()}|${store.get('level')}|${store.get('office')}|${ui.get('big')}`; start.classList.toggle('on', on); start.classList.toggle('big', !!ui.get('big') && startKind() === 'floor'); start.inert = !on; if (on && k !== key) { const inside = start.contains(document.activeElement), swap = key && key.split('|').slice(0, 3).join() !== k.split('|').slice(0, 3).join(); key = k; fill(); if (swap) start.scrollTop = 0; if (inside && !start.contains(document.activeElement)) start.querySelector('h2')?.focus({ preventScroll: true }); } if (!on && !startKind()) key = null; layout(); };
    for (const k of ['level', 'office']) s.on(store, k, syncStart); for (const k of ['start', 'big']) s.on(ui, k, syncStart);

    const item = (k, run, pressed = () => ui.get('end') === k) => { const b = h('button.bi', { type: 'button', 'data-k': `bar${k}`, onclick: run }, t(k)); const f = () => b.setAttribute('aria-expanded', String(pressed())); s.on(ui, 'end', f); f(); return b; }, ico = (k, ic) => { const b = iconBtn(ic, t(k), () => act.end(k), { 'data-k': `bar${k}` }), f = () => b.setAttribute('aria-expanded', String(ui.get('end') === k)); s.on(ui, 'end', f); f(); return b; };
    const walk = h('button.bi', { type: 'button', 'data-k': 'barwalk', onclick: () => (store.get('mode') === 'walk' ? act.leave() : act.walk()) }, t('walk')), wf = () => walk.setAttribute('aria-pressed', String(store.get('mode') === 'walk')); s.on(store, 'mode', wf); wf();
    const bar = h('nav.bar.field', { 'aria-label': t('menu') }, h('div.bar-t', null, item('views', () => act.end('views')), walk, item('section', () => act.end('section')), item('photo', () => act.end('photo')), data.hasPlace && item('place', () => act.end('place'))), h('div.bar-i', null, h('span.in-only', null, ico('photo', 'camera')), ico('share', 'share'), ico('quality', 'gauge'), iconBtn('help', t('help'), () => act.sheet('help'), { 'data-k': 'help' }), iconBtn('info', t('about'), () => act.sheet('about'), { 'data-k': 'about' })));
    const end = h('section.end.field'), fillEnd = slot(end, s, (c, name) => [h('header.eh', null, h('h2', { tabindex: '-1' }, t(name)), iconBtn('close', t('close'), () => ui.set({ end: null }), { 'data-k': 'endclose' })), h('div.eb-b', null, ...tool(c, name))]);
    const syncEnd = () => { const k = ui.get('end'), had = end.contains(document.activeElement); end.classList.toggle('on', !!k); end.inert = !k; if (k) { end.setAttribute('aria-label', t(k)); fillEnd(k); end.lastElementChild.scrollTop = 0; } else if (had) bar.querySelector(`[data-k="bar${seen.end}"]`)?.focus(); seen.end = k; layout(); }; s.on(ui, 'end', syncEnd);
    const dock = h('section.dock.field', { 'aria-label': t('time') }, guard('time', () => timeDock(app, s))); dial = guard('compass', () => compass(app, s)); line = ctx.deterministic ? null : raysLine(app); const mb = modeBar(s); // the line is left out of reproducible pictures
    part = { spine, start, bar, end, dock }; for (const e of [start, end, dock]) sizes.observe(e); return { els: [spine, start, mb, bar, end, caption(s), liftBox(s), dock, dial.el, line?.el || []], after: () => { syncStart(); syncEnd(); } };
  }

  function phone(s, form) {
    const tabs = h('nav.tabs.field', { 'aria-label': t('menu') }), defs = [['floors', 'floors', t('floorsTab')], ['views', 'eye', t('views')], ['light', 'arc', t('lightTab')], ['section', 'layers', t('section')], ['more', 'more', t('more')]], MORE = ['photo', 'share', ...(data.hasPlace ? ['place'] : []), 'quality'], btn = new Map();
    for (const [k, ic, label] of defs) { const b = h('button.tab', { type: 'button', 'data-k': `tab${k}`, onclick: () => act.tab(k === 'more' && MORE.includes(ui.get('tab')) ? ui.get('tab') : k) }, icon(ic, 22), h('span', null, label)); btn.set(k, b); tabs.append(b); }
    const grip = h('button.grip', { type: 'button', 'data-k': 'grip', 'aria-label': t('grip'), 'aria-expanded': 'false' }, h('i')), body = h('div.sh-b'), sheet = h('section.sheet.field', null, form === 'port' && grip, body);
    const title = (k, back) => h('header.eh', null, back && iconBtn('arrow', t('back'), () => act.tab('more'), { cls: 'rev', 'data-k': 'shback' }), h('h2', { tabindex: '-1' }, k === 'light' ? t('time') : t(k)), iconBtn('close', t('close'), () => ui.set({ tab: null }), { 'data-k': 'shclose' }));
    const fill = slot(body, s, (c, k) => (k === 'floors' ? (startKind() ? [chips(app, c), startBody(c)] : [title('floorsTab'), h('p.lead.pad', null, t('hintFloor')), floorList(app, c)]) : k === 'light' ? [title('light'), h('div.eb-b', null, timeDock(app, c))] : [title(k, MORE.includes(k)), h('div.eb-b', null, ...tool(c, k))])); let key = null;
    const sync = () => { const k = ui.get('tab'), q = k === 'floors' ? `${k}|${store.get('level')}|${store.get('office')}` : k; for (const [id, b] of btn) b.setAttribute('aria-expanded', String(id === k || (id === 'more' && MORE.includes(k)))); sheet.classList.toggle('on', !!k); sheet.inert = !k; sheet.dataset.snap = ui.get('snap'); grip.setAttribute('aria-expanded', String(ui.get('snap') === 'full')); if (k && q !== key) { const had = body.contains(document.activeElement); key = q; fill(k); body.scrollTop = 0; sheet.setAttribute('aria-label', k === 'floors' ? t('floorsTab') : k === 'light' ? t('time') : t(k)); if (had && !body.contains(document.activeElement)) body.querySelector('h2')?.focus({ preventScroll: true }); } if (!k) key = null; layout(); };
    s.on(ui, 'tab', sync); s.on(ui, 'snap', sync); s.on(store, 'level', sync); s.on(store, 'office', sync);
    grip.addEventListener('pointerdown', e => { const y0 = e.clientY, h0 = sheet.offsetHeight; let dy = 0; grip.setPointerCapture(e.pointerId); sheet.classList.add('drag'); const mv = q => { dy = q.clientY - y0; sheet.style.height = `${clamp(h0 - dy, 90, innerHeight - 60)}px`; }, up = () => { grip.removeEventListener('pointermove', mv); sheet.classList.remove('drag'); const hh = sheet.offsetHeight, full = innerHeight * .74, low = innerHeight * .3; sheet.style.height = ''; if (Math.abs(dy) < 6) ui.set({ snap: ui.get('snap') === 'half' ? 'full' : 'half' }); else if (hh < low) ui.set({ tab: null }); else ui.set({ snap: hh > full ? 'full' : 'half' }); layout(); }; grip.addEventListener('pointermove', mv); grip.addEventListener('pointerup', up, { once: true }); grip.addEventListener('pointercancel', up, { once: true }); });
    grip.addEventListener('keydown', e => { if (e.key === 'ArrowUp') ui.set({ snap: 'full' }); else if (e.key === 'ArrowDown') ui.set(ui.get('snap') === 'full' ? { snap: 'half' } : { tab: null }); else if (e.key === 'Enter' || e.key === ' ') ui.set({ snap: ui.get('snap') === 'half' ? 'full' : 'half' }); else return; e.preventDefault(); });
    const mb = modeBar(s), top = h('div.ptop', null, logo('ph'), langBtn('')); part = { tabs, sheet }; sizes.observe(sheet); return { els: [top, mb, caption(s), liftBox(s), sheet, tabs], after: sync };
  }

  // --- free part of the window: published for navigation, used for framing
  let last = '', raf = 0; const sizes = new ResizeObserver(() => layout()), NONE = { top: 0, right: 0, bottom: 0, left: 0 };
  function insets() {
    if (!part || ui.get('hidden') || ui.get('bench')) return { ...NONE }; const r = { ...NONE }, a = rtl() ? 'right' : 'left', b = rtl() ? 'left' : 'right', f = ui.get('form');
    if (f === 'desk') { r[a] = Math.min(innerWidth * .62, part.spine.offsetWidth + (part.start.classList.contains('on') ? part.start.offsetWidth : 0)); r[b] = ui.get('end') ? part.end.offsetWidth : 0; r.bottom = part.dock.offsetHeight; } else if (f === 'port') r.bottom = part.tabs.offsetHeight + (ui.get('tab') ? Math.min(part.sheet.offsetHeight, innerHeight * .6) : 0); else r[a] = part.tabs.offsetWidth + (ui.get('tab') ? part.sheet.offsetWidth : 0); return r;
  }
  app.view = () => ({ w: innerWidth, h: innerHeight, inset: insets() });
  function publish() { const i = insets(), k = JSON.stringify(i); if (part?.start) root.style.setProperty('--start', `${part.start.classList.contains('on') ? part.start.offsetWidth : 0}px`); if (k === last) return; last = k; ctx.uiInsets = i; ctx.nav?.setInsets?.(i, !!ctx.deterministic); ctx.emit?.('ui:insets', i); }
  function layout() { publish(); cancelAnimationFrame(raf); raf = requestAnimationFrame(publish); }

  // --- build / rebuild (language and form factor change the structure)
  let B = null; function build() {
    const f = ui.get('form'), k = document.activeElement?.closest?.('#ui [data-k]')?.dataset.k, y = root.querySelector('.start,.sh-b')?.scrollTop || 0; B?.end(); B = S.child(); sizes.disconnect(); dial = null; mode = null; line = null; part = null; root.dataset.form = f; ctx.canvas?.setAttribute?.('aria-label', t('canvas', { name: said(data.facts.short) || data.name() }));
    const v = f === 'desk' ? desk(B) : phone(B, f); stage.replaceChildren(...v.els); v.after(); peek.replaceChildren(iconBtn('eye', t('show'), () => act.hide(false), { 'data-k': 'peek' })); sheetSync(); hint(); if (k) root.querySelector(`[data-k="${CSS.escape(k)}"]`)?.focus({ preventScroll: true }); const sc = root.querySelector('.start,.sh-b'); if (sc) sc.scrollTop = y; layout();
  }

  // --- full sheets (help, about)
  const reach = () => { stage.inert = !!(ui.get('sheet') || ui.get('hidden') || ui.get('bench')); };
  let untrap = null, M = null, back = null; function sheetSync() {
    const k = ui.get('sheet'); untrap?.(); untrap = null; M?.end(); M = null; reach(); if (!k) { modal.replaceChildren(); modal.classList.remove('on'); back?.focus?.({ preventScroll: true }); back = null; return; } M = S.child(); if (!modal.contains(document.activeElement)) back = document.activeElement;
    const q = guard(k, () => SHEETS[k](app, M)), card = h(`div.modal-card.m-${k}`, { role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'mt' }, h('header.mh', null, h('div', null, eyebrow(q.eb || ''), h('h2', { id: 'mt', tabindex: '-1' }, q.title || '')), iconBtn('close', t('close'), () => act.sheet(null), { 'data-k': 'mclose' })), h('div.mb', null, ...(q.body || [q])));
    modal.replaceChildren(h('div.shade', { onclick: () => act.sheet(null) }), card); modal.classList.add('on'); untrap = trap(card); card.querySelector('h2').focus({ preventScroll: true });
  }
  S.on(ui, 'sheet', sheetSync);

  // --- first visit: one line that points at the building strip
  function hint() { stage.querySelector('.hintbox')?.remove(); if (!ui.get('hint') || store.get('level') || act.inside() || (ui.get('form') !== 'desk' && ui.get('tab'))) return; const el = h('div.hintbox.field', { role: 'note' }, h('span', null, t('hintFloor')), h('button.txt', { type: 'button', 'data-k': 'gotit', onclick: () => { mem.set('seen', '1'); ui.set({ hint: false }); } }, t('gotIt'))); stage.append(el); }
  S.on(ui, 'hint', hint); S.on(ui, 'tab', hint); S.on(store, 'level', v => { if (v && ui.get('hint')) { mem.set('seen', '1'); ui.set({ hint: false }); } }); S.on(store, 'mode', hint); if (!ctx.deterministic && !mem.get('seen')) ctx.events?.addEventListener('ready', () => setTimeout(() => ui.set({ hint: true }), 1400), { once: true });

  // --- tooltips
  let tipFor = null, tipT = 0; const hideTip = () => { clearTimeout(tipT); tipFor = null; tip.classList.remove('on'); }, showTip = (el, wait) => { if (el === tipFor) return; hideTip(); tipFor = el; tipT = setTimeout(() => { if (!el.isConnected) return; tip.textContent = el.dataset.tip; tip.classList.add('on'); const r = el.getBoundingClientRect(), w = tip.offsetWidth, hh = tip.offsetHeight, y = r.bottom + hh + 10 > innerHeight ? r.top - hh - 8 : r.bottom + 8, side = r.width < 90 && (r.left < 80 || r.right > innerWidth - 80) && r.top > 90; tip.style.left = `${side ? (r.left < 80 ? r.right + 10 : r.left - w - 10) : clamp(r.left + r.width / 2 - w / 2, 8, innerWidth - w - 8)}px`; tip.style.top = `${side ? r.top + r.height / 2 - hh / 2 : y}px`; }, wait); };
  S.listen(root, 'pointerover', e => { if (e.pointerType !== 'mouse') return; const el = e.target.closest('[data-tip]'); el ? showTip(el, 420) : hideTip(); }); S.listen(root, 'pointerleave', hideTip); S.listen(root, 'focusin', e => { const el = e.target.closest('[data-tip]'); if (el && e.target.matches(':focus-visible')) showTip(el, 60); else hideTip(); }); S.listen(root, 'focusout', hideTip); S.listen(root, 'pointerdown', hideTip, true); S.listen(root, 'scroll', hideTip, true);

  // --- quiet when nothing happens
  let idleT = 0; const busy = () => ui.get('sheet') || ui.get('end') || ui.get('hint') || ui.get('photo') === 'running' || (ui.get('form') !== 'desk' && ui.get('tab')) || stage.querySelector('.field:hover') || stage.querySelector(':focus-visible'), sleep = () => { if (busy()) wake(); else { root.dataset.idle = act.inside() ? 'deep' : 'soft'; hideTip(); } }, wake = () => { if (root.dataset.idle) delete root.dataset.idle; clearTimeout(idleT); if (!ctx.deterministic) idleT = setTimeout(sleep, act.inside() ? IDLE_INSIDE : IDLE); };
  for (const k of ['pointermove', 'pointerdown', 'keydown', 'wheel', 'touchstart']) S.listen(window, k, wake, { passive: true, capture: true }); S.on(store, 'mode', wake); S.add(() => clearTimeout(idleT));
  S.on(ui, 'hidden', v => { root.classList.toggle('hidden', v); reach(); hideTip(); layout(); wake(); }); peek.inert = true; S.on(ui, 'hidden', v => { peek.inert = !v; });

  // --- performance test: its card, everything else out of the way
  let T = null; S.on(ui, 'bench', v => {
    const on = !!v; if (on === !!T) return; root.classList.toggle('testing', on); reach(); hideTip(); layout(); if (!on) { T.end(); T = null; root.querySelector('.bl')?.remove(); wake(); return; }
    T = S.child(); const el = benchLayer(app, T); root.append(el); T.add(trap(el)); el.querySelector('button').focus({ preventScroll: true });
  });

  // --- keyboard: physical keys, so that a Hebrew layout works too. Movement keys belong to navigation.
  const TOOL = { KeyV: 'views', KeyX: 'section', KeyP: 'photo' };
  S.listen(window, 'keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return; const el = e.target, typing = el.closest?.('input:not([type=range]):not([type=radio]),textarea,select,[contenteditable]'), done = () => { e.preventDefault(); e.stopPropagation(); };
    if (ui.get('bench')) { if (e.key === 'Escape') { app.bench.stop(); done(); } else if (!/^(?:Tab|Enter|NumpadEnter|Space|F\d+)$/.test(e.code)) done(); return; } // nobody walks during the performance test
    if (e.key === 'Escape') { if (act.escape()) done(); return; } if (typing || ui.get('sheet') || e.repeat && !/Bracket/.test(e.code)) return; const d = /^(?:Digit|Numpad)(\d)$/.exec(e.code);
    const m = store.get('mode'), nav = ctx.nav || {}; if (m === 'tour' && nav.tour && !el.closest?.('button')) { if (e.code === 'Space') { app.cam.pauseTour(); done(); return; } if (e.code === 'PageDown' || e.code === 'PageUp') { app.cam.stepTour(e.code === 'PageDown' ? 1 : -1); done(); return; } } // also what a presenter's remote control sends
    if (e.code === 'KeyH') { act.hide(); done(); } else if (e.key === '?' || (e.code === 'Slash' && e.shiftKey)) { act.sheet('help'); done(); } else if (e.code === 'KeyL') { if ((m === 'walk' || m === 'office') && nav.pointerLock) return; act.lang(); done(); } else if (e.code === 'BracketLeft' || e.code === 'BracketRight') { app.clock.stop(); store.set({ time: clamp(Math.round((store.get('time') + (e.code === 'BracketRight' ? .25 : -.25)) * 4) / 4, T0, T1) }); done(); }
    else if (TOOL[e.code]) { if (ui.get('hidden')) act.hide(false); act.tool(TOOL[e.code]); done(); } else if (m === 'tour') return;
    else { const l = d ? data.byNumber(+d[1] || 10) : e.code === 'KeyG' ? house.ground : e.code === 'KeyR' ? house.roof : null; if (l) { act.toggleFloor(l.id); done(); } }
  }, true);

  // --- the model answers: pointing, picking, places, lifts, tours (events of navigation)
  const at = { x: 0, y: 0 }, on = (type, f) => { if (ctx.events) S.listen(ctx.events, type, e => f(e.detail || {})); }; let label = false, picked = null;
  const put = () => { hov.style.transform = `translate(${Math.round(clamp(at.x + 16, 8, innerWidth - hov.offsetWidth - 8))}px, ${Math.round(clamp(at.y - hov.offsetHeight - 12, 8, innerHeight - hov.offsetHeight - 8))}px)`; };
  S.listen(window, 'pointermove', e => { at.x = e.clientX; at.y = e.clientY; if (label) put(); }, { passive: true, capture: true });
  on('hover', d => {
    if (d.source === 'ui') return; const l = data.level(d.level), open = store.get('level') === d.level && !!store.get('cutaway'), o = open && data.byId.get(d.office); ui.set({ hoverLevel: d.level || null, hoverOffice: o ? o.id : null }); label = !!l && !act.inside() && (!open || !!o); hov.classList.toggle('on', label); if (!label) return;
    hov.replaceChildren(h('b', null, o ? officeName(o) : nameOf(l)), h('span', null, o?.area ? t('areaEach', { a: num(o.area) }) : !o || o.part ? floorFacts(app, l.id)[0] || '' : '')); put();
  });
  on('select', d => { picked = { ...d, t: performance.now() }; act.pick(d); });
  on('open', d => { const q = picked?.office && performance.now() - picked.t < 700 ? picked : d; if (!data.byId.has(q.office)) return; d.handled = true; act.enter(q.office, 0); }); // double click: straight into the office that was under the first click
  on('elevator', d => { d.handled = true; ui.set({ lift: d.near && !d.ride && d.levels?.length ? { level: d.level, levels: d.levels.map(l => l.id) } : null }); }); on('place', d => ui.set({ place: { ...d } })); on('tour', () => mode?.tour()); if (ctx.nav?.place) ui.set({ place: { ...ctx.nav.place } });

  // --- reactions to the model state, whoever changed it
  S.on(store, 'lang', l => { mem.set('lang', l); setLang(l); build(); app.say(t('newLang')); });
  S.on(store, 'office', id => { const o = data.byId.get(id); if (!o) return; if (store.get('level') !== o.level) store.set({ level: o.level }); if (!act.inside() && !ui.get('start')) ui.set({ start: true, ...(ui.get('form') !== 'desk' ? { tab: 'floors' } : {}) }); });
  S.on(store, 'mode', (m, old) => { if (m === 'tour') app.clock.stop(); if ((m === 'office' || m === 'walk') && old !== m && ui.get('end')) ui.set({ end: null }); if (m !== 'walk') ui.set({ lift: null }); if (m !== 'orbit') { label = false; hov.classList.remove('on'); } root.dataset.mode = m; layout(); }); root.dataset.mode = store.get('mode');
  S.on(ui, 'traced', on => { if (!on && store.get('weather') === 'wet') store.set({ weather: 'clouds' }); }); // rays switched off after rain: see time.js
  S.on(store, 'quality', () => { root.dataset.tier = ctx.quality?.name || 'high'; }); root.dataset.tier = ctx.quality?.name || 'high'; if (ctx.quality?.lean) root.dataset.lean = ''; S.on(ui, 'form', build); build(); wake();
  const idle = window.requestIdleCallback || (f => setTimeout(f, 900)); if (!ctx.deterministic) ctx.events?.addEventListener('ready', () => idle(() => { for (const i of [house.at.low, house.at.last]) if (house.levels[i]) data.plan(house.levels[i].id); }), { once: true });

  const watch = rayWatch(app); let acc = 0, slow = 0, fresh = true; return {
    /** the performance test: { running, result } */ bench: app.bench,
    act, state: ui, toast: app.toast, link: () => buildLink(app), /** the view as a short code */ code: () => buildCode(app), insets, fit: { encode: () => encodeFit(store.get('layouts'), store.get('palettes'), data), decode: s => decodeFit(s, data) },
    update(dt) { app.bench.update(); app.clock.update(dt); acc += dt; if (acc < .045) return; slow += acc; line?.update(acc); acc = 0; const b = app.cam.bearing(); dial?.update(b); mode?.look(b); mode?.tour?.(); if (slow > .4) { slow = 0; watch(); root.classList.toggle('busy', (ctx.assets?.pending || 0) > 0); const i = ctx.nav?.viewIndex; if (i >= 0 && store.get('mode') === 'office' && !ctx.nav.moving && i !== ui.get('viewIndex')) ui.set({ viewIndex: i }); } },
    resize(w = innerWidth, h2 = innerHeight) { const f = formOf(w, h2); if (f !== ui.get('form')) ui.set({ form: f, ...(f === 'desk' ? { tab: null } : { end: null, big: false, tab: store.get('level') && ui.get('start') && !act.inside() ? 'floors' : null }) }); layout(); if (fresh) { fresh = false; const v = ctx.back && read(app, ctx.back); if (v) show(app, v); else settle(app); } }, dispose() { S.end(); root.replaceChildren(); },
  };
}
