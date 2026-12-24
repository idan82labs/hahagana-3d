// The building as a vertical strip: roof, 10 … 1, ground. Silhouette of the Bar-Yehuda façade – tower, balcony slot, main block – never mirrored.
import { h, roving } from './dom.js';
import { t, n, num, nameOf } from './i18n.js';
import { miniPlan } from './plan.js';

const short = l => (l.id === 'L00' ? t('L00s') : l.id === 'L11' ? t('L11s') : String(+l.id.slice(1)));
export const floorShort = short;
export function floorFacts(app, id) {
  const l = app.data.byLevel[id] || [], a = l.map(o => o.area).filter(Boolean).sort((x, y) => x - y); if (!l.length) return [t(`${id}d`)];
  if (app.data.whole[id]) return [t('areaAbout', { a: num(app.data.whole[id]) }), t('divisible')];
  return [n('offices', l.length), a.length > 1 && a[0] !== a.at(-1) ? t('areaRange', { a: num(a[0]), b: num(a.at(-1)) }) : a.length ? t('areaEach', { a: num(a[0]) }) : ''].filter(Boolean);
}
const bar = () => h('span.fl-b', { 'aria-hidden': 'true' }, h('i.a'), h('i.b'), h('i.c'));

export function strip(app, S) {
  const { data, store, ui, act } = app, el = h('div.strip', { role: 'toolbar', 'aria-orientation': 'vertical', 'aria-label': t('floors.nav') }), card = h('div.fcard', { 'aria-hidden': 'true' }), rows = new Map(), order = data.levels.map(l => l.id);
  let shown = null; const preview = id => {
    if (shown === id) return; shown = id; ui.set({ hoverLevel: id }); app.ctx.emit?.('hover', { level: id, office: null, point: null, source: 'ui' }); card.classList.toggle('on', !!id); if (!id) return; const l = data.level(id), of = data.byLevel[id], r = rows.get(id);
    card.replaceChildren(...[h('strong', null, nameOf(l)), ...floorFacts(app, id).map(x => h('span', null, x)), of.some(o => o.poly) && miniPlan(data.planNow(id), of)].filter(Boolean)); const y = r.offsetTop + r.offsetHeight / 2 - card.offsetHeight / 2, m = el.parentElement?.clientHeight || innerHeight; card.style.top = `${Math.max(12 - el.offsetTop, Math.min(m - el.offsetTop - card.offsetHeight - 12, y))}px`;
  };
  for (const l of [...data.levels].reverse()) {
    const b = h('button.fl', { type: 'button', class: { L00: 'ground', L11: 'roof' }[l.id], 'data-k': `fl${l.id}`, 'data-id': l.id, 'aria-label': [nameOf(l), ...floorFacts(app, l.id)].join(', '), onclick: () => act.toggleFloor(l.id) }, h('span.fl-n', null, short(l)), bar());
    b.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') preview(l.id); }); b.addEventListener('focus', () => { if (b.matches(':focus-visible')) preview(l.id); }); rows.set(l.id, b); el.append(b);
  }
  el.addEventListener('pointerleave', () => preview(null)); el.addEventListener('focusout', () => preview(null)); el.addEventListener('click', () => preview(null)); el.append(card); const sync = roving(el, '.fl', { loop: false });
  const paint = () => { const lv = store.get('level'), cut = store.get('cutaway'), k = cut ? order.indexOf(cut) : 99; for (const [id, b] of rows) { b.setAttribute('aria-pressed', String(id === lv)); b.classList.toggle('cut', order.indexOf(id) > k); } el.style.setProperty('--gap', store.get('explode') || 0); if (!el.contains(document.activeElement)) sync(); };
  S.on(ui, 'hoverLevel', id => { for (const [k, b] of rows) b.classList.toggle('hot', k === id && shown !== id); }); // pointed at in the model
  for (const k of ['level', 'cutaway', 'explode']) S.on(store, k, paint); paint(); return el;
}

/** phones: floors as a row of lift buttons */
export function chips(app, S) {
  const { data, store, act } = app, el = h('div.chips', { role: 'toolbar', 'aria-label': t('floors.nav') }), rows = new Map();
  for (const l of data.levels) { const b = h('button.chip', { type: 'button', 'data-k': `ch${l.id}`, 'aria-label': nameOf(l), onclick: () => { if (store.get('level') !== l.id || store.get('office')) act.floor(l.id); } }, short(l)); rows.set(l.id, b); el.append(b); }
  const sync = roving(el, '.chip', { loop: false }), paint = (v, old) => { const lv = store.get('level'); for (const [id, b] of rows) b.setAttribute('aria-pressed', String(id === lv)); sync(rows.get(lv)); const b = rows.get(lv); if (b) requestAnimationFrame(() => { const p = el.getBoundingClientRect(), q = b.getBoundingClientRect(); el.scrollBy({ left: q.left + q.width / 2 - p.left - p.width / 2, behavior: old === undefined ? 'instant' : 'smooth' }); }); };
  S.on(store, 'level', paint); paint(); return el;
}

/** phones: choose a floor from a list, top of the building first */
export function floorList(app) {
  const { data, act } = app; return h('div.flist', null, ...[...data.levels].reverse().map(l => h('button.flr', { type: 'button', 'data-k': `li${l.id}`, onclick: () => act.floor(l.id) }, h('span.fl-n', null, short(l)), bar(), h('span.flr-t', null, ...floorFacts(app, l.id).map(x => h('span', null, x))))));
}
