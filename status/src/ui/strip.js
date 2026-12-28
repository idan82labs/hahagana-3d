// The building as a vertical strip, roof at the top: the silhouette of its main front in as many pieces as one sees from the street, never mirrored.
import { h, roving } from './dom.js';
import { t, n, num, nameOf } from './i18n.js';
import { miniPlan } from './plan.js';

/** what a storey offers in a few words: its offices, or what levels.json says about a storey without any (about_he, about_en), or nothing */
export function floorFacts(app, id) {
  const l = app.data.byLevel[id] || [], a = l.map(o => o.area).filter(Boolean).sort((x, y) => x - y); if (!l.length) return [app.data.told(id, 'about')].filter(Boolean);
  if (app.data.whole[id]) return [t('areaAbout', { a: num(app.data.whole[id]) }), t('divisible')];
  return [n('offices', l.length), a.length > 1 && a[0] !== a.at(-1) ? t('areaRange', { a: num(a[0]), b: num(a.at(-1)) }) : a.length ? t('areaEach', { a: num(a[0]) }) : ''].filter(Boolean);
}
/** a storey over `px` pixels: the pieces of its front as wide as they are, the widest takes the rest. What lies back is fainter; on the roof (`high`) a piece is as tall as it is, a parapet or a line. What is narrower than the house leaves a gap */
function bar(app, l, px, high = false) {
  const { data } = app, [x0, , x1] = data.house.extent.box, k = px / (x1 - x0), roof = l.role === 'roof', el = h('span.fl-b', { 'aria-hidden': 'true', style: high && l.bar_in ? { 'padding-inline': l.bar_in.map(v => `${v}px`).join(' ') } : null });
  const fill = () => {
    const B = data.front(l) || [[x0, x1, roof ? 1 : 0]], wide = B.reduce((m, b, i) => (b[1] - b[0] > B[m][1] - B[m][0] ? i : m), 0), gap = v => (v > 1.5 ? `${Math.round(v * k)}px` : null);
    el.replaceChildren(...B.map(([a, b, v = roof ? 1 : 0], i) => h('i', { class: roof ? (v < .3 ? 'back line' : v < 1.5 ? 'low' : 'box') : v > 1 ? 'back' : null, style: { ...(i === wide ? { flex: '1' } : { width: `${Math.max(2, Math.round((b - a) * k))}px` }), '--h': roof && v >= 1.5 ? `${Math.min(100, Math.round(v / data.house.storeyH * 100))}%` : null, 'margin-left': i ? null : gap(a - x0), 'margin-right': i < B.length - 1 ? null : gap(x1 - b) } })));
  };
  fill(); if (!data.front(l) && !roof) data.plan(l.id).then(fill).catch(() => {}); return el;
}
/** height of a row in rows: a ground floor is taller than the others, but not by as much as in the house */
const tall = (data, l) => (l.role === 'roof' ? 1 : Math.min(2.2, Math.max(.8, Math.round((1 + .883 * (l.h / data.house.storeyH - 1)) * 100) / 100)) || 1);

export function strip(app, S) {
  const { data, store, ui, act } = app, el = h('div.strip', { role: 'toolbar', 'aria-orientation': 'vertical', 'aria-label': t('floors.nav'), style: { '--rows': (data.levels.reduce((a, l) => a + tall(data, l), 0) + .48).toFixed(2) } }), card = h('div.fcard', { 'aria-hidden': 'true' }), rows = new Map(), order = data.levels.map(l => l.id);
  let shown = null; const preview = id => {
    if (shown === id) return; shown = id; ui.set({ hoverLevel: id }); app.ctx.emit?.('hover', { level: id, office: null, point: null, source: 'ui' }); card.classList.toggle('on', !!id); if (!id) return; const l = data.level(id), of = data.byLevel[id], r = rows.get(id);
    card.replaceChildren(...[h('strong', null, nameOf(l)), ...floorFacts(app, id).map(x => h('span', null, x)), of.some(o => o.poly) && miniPlan(data.planNow(id), of)].filter(Boolean)); const y = r.offsetTop + r.offsetHeight / 2 - card.offsetHeight / 2, m = el.parentElement?.clientHeight || innerHeight; card.style.top = `${Math.max(12 - el.offsetTop, Math.min(m - el.offsetTop - card.offsetHeight - 12, y))}px`;
  };
  for (const l of [...data.levels].reverse()) {
    const b = h('button.fl', { type: 'button', class: { ground: 'ground', roof: 'roof', basement: 'under' }[l.role], style: tall(data, l) !== 1 ? { '--f': tall(data, l) } : null, 'data-k': `fl${l.id}`, 'data-id': l.id, 'aria-label': [nameOf(l), ...floorFacts(app, l.id)].join(', '), onclick: () => act.toggleFloor(l.id) }, h('span.fl-n', null, data.no(l)), bar(app, l, 31, true));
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
  for (const l of data.levels) { const b = h('button.chip', { type: 'button', 'data-k': `ch${l.id}`, 'aria-label': nameOf(l), onclick: () => { if (store.get('level') !== l.id || store.get('office')) act.floor(l.id); } }, data.no(l)); rows.set(l.id, b); el.append(b); }
  const sync = roving(el, '.chip', { loop: false }), paint = (v, old) => { const lv = store.get('level'); for (const [id, b] of rows) b.setAttribute('aria-pressed', String(id === lv)); sync(rows.get(lv)); const b = rows.get(lv); if (b) requestAnimationFrame(() => { const p = el.getBoundingClientRect(), q = b.getBoundingClientRect(); el.scrollBy({ left: q.left + q.width / 2 - p.left - p.width / 2, behavior: old === undefined ? 'instant' : 'smooth' }); }); };
  S.on(store, 'level', paint); paint(); return el;
}

/** phones: choose a floor from a list, top of the building first */
export function floorList(app) {
  const { data, act } = app; return h('div.flist', null, ...[...data.levels].reverse().map(l => h('button.flr', { type: 'button', 'data-k': `li${l.id}`, onclick: () => act.floor(l.id) }, h('span.fl-n', null, data.no(l)), bar(app, l, 46), h('span.flr-t', null, ...floorFacts(app, l.id).map(x => h('span', null, x))))));
}
