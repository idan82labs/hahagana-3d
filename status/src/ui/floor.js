// Floor explorer: the drawn plan with its offices, the views the floor offers and the list of offices.
import { h, roving } from './dom.js';
import { icon } from './icons.js';
import { iconBtn, eyebrow, heading } from './controls.js';
import { t, n, num, nameOf, dirName, sector, officeName } from './i18n.js';
import { floorPlan, facesGlyph } from './plan.js';
import { SIDE } from './data.js';
import { floorFacts } from './strip.js';

const pad2 = l => (l.id === 'L00' ? 'G' : l.id === 'L11' ? 'R' : String(+l.id.slice(1)).padStart(2, '0'));
export const sampleTag = app => app.data.sample && h('span.tag', { 'data-tip': t('sampleTip'), tabindex: '0' }, t('sample'));
export const mainSides = o => o.sides.map(k => SIDE[k]);
/** "north-east and south-east" */
export const facesText = o => { const l = [...new Set(mainSides(o).map(dirName))]; return l.length ? t('faces', { list: l.map((x, i) => (i ? (i === l.length - 1 ? t('and') : ', ') : '') + x).join('') }) : ''; };
const HERE = { L00: ['entrance', 'lobby', 'elevator_lobby', 'cafe'], L11: ['roof_terrace', 'aerial_roof', 'top'] };

/** every side of the building this floor looks out to: [{bearing, office, view}], the largest office first */
export function floorViews(app, level) {
  const best = new Map(); for (const o of app.data.byLevel[level] || []) for (const v of o.views) { const k = dirName(v.bearing), b = best.get(k); if (!b || (o.area || 0) > (b.office.area || 0)) best.set(k, { bearing: v.bearing, office: o, view: v }); } return [...best.values()].sort((a, b) => ((b.bearing - 200 + 360) % 360) - ((a.bearing - 200 + 360) % 360)).slice(0, 4);
}

export function floorPanel(app, S, id) {
  const { data, store, ui, act, ctx } = app, l = data.level(id), list = data.byLevel[id] || [], i = data.levels.indexOf(l), total = list.reduce((a, o) => a + (o.area || 0), 0), whole = data.whole[id], desk = ui.get('form') === 'desk';
  const big = ui.get('big'), stage = h('div.stage.wait', null, h('div.wait-line')), rows = new Map(), own = h('p.legend', { hidden: true }, h('span.lg-t', null, t('legendOwn'))); let drawn = null; // ground floor and roof: drawn by us, and it says so
  const hover = (o, from) => { if (from !== 'model') ctx.emit?.('hover', { level: o ? id : null, office: o, point: null, source: 'ui' }); drawn?.hot(o); for (const [k, r] of rows) r.classList.toggle('hot', k === o); if (o && from === 'plan') { const r = rows.get(o); if (r && desk && !big) r.scrollIntoView({ block: 'nearest', behavior: 'instant' }); } };
  const describe = o => [officeName(o), o.area ? t('areaEach', { a: num(o.area) }) : '', facesText(o), o.status && t(`status.${o.status}`)].filter(Boolean).join(', ');

  data.plan(id).then(plan => {
    if (S.dead) return; stage.classList.remove('wait'); stage.hidden = !plan && !list.some(o => o.poly); if (stage.hidden) return; own.hidden = !!list.length;
    drawn = floorPlan(plan, { offices: list, title: t('floor.plan', { floor: nameOf(l) }), sizes: data.sizes, label: describe, pick: o => act.office(o), hover: o => hover(o, 'plan'), items: o => data.fitOf(data.byId.get(o), app.fit(o).layout), state: o => ({ mod: app.modded(o), status: data.byId.get(o).status }) });
    stage.replaceChildren(drawn.el); S.add(() => drawn.destroy()); const sync = roving(drawn.el, '.of', { rtl: () => false }); sync(); const again = () => drawn.refresh(); S.on(store, 'layouts', again); S.on(store, 'palettes', again); S.on(ui, 'hoverOffice', o => hover(o, 'model')); data.fitouts(id).then(() => { if (!S.dead && big) drawn.refresh(); });
  }).catch(e => ctx.report?.('ui.plan', e));

  for (const o of list) {
    const r = h('button.or', { type: 'button', 'data-k': `or${o.id}`, 'aria-label': describe(o), onclick: () => act.office(o.id) }, h('span.or-no', null, o.no), h('span.or-a', null, o.area ? [num(o.area), h('small', null, ` ${t('m2')}`)] : '–'), facesGlyph(mainSides(o)), o.status && h(`i.st.s-${o.status}`), h('i.dot', { 'aria-hidden': 'true' })); r.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') hover(o.id); }); r.addEventListener('pointerleave', () => hover(null)); r.addEventListener('focus', () => { if (r.matches(':focus-visible')) hover(o.id); }); rows.set(o.id, r);
  }
  const legend = h('p.legend', null, !whole && h('span.lg-t', null, t('legend')), h('span.lg-mod', null, t('legendMod'))), mods = () => { for (const [k, r] of rows) r.classList.toggle('mod', app.modded(k)); legend.classList.toggle('has-mod', list.some(o => app.modded(o.id))); }; S.on(store, 'layouts', mods); S.on(store, 'palettes', mods); mods();
  const title = h('h2', { tabindex: '-1' }, nameOf(l)), close = iconBtn('close', t('close'), () => act.closeStart(), { 'data-k': 'close' }), steps = [iconBtn('down', t('prevFloor'), () => act.step(-1), { 'data-k': 'dn', disabled: i <= 0 }), iconBtn('up', t('nextFloor'), () => act.step(1), { 'data-k': 'up', disabled: i >= data.levels.length - 1 })];
  const views = floorViews(app, id), shots = (HERE[id] || []).filter(k => ctx.shots?.[k]);
  return h('article.panel.floor', { 'aria-label': nameOf(l) },
    h('header.ph', null, desk ? [h('div.ph-row', null, eyebrow(`${pad2(l)} · ${id === 'L11' ? 'ROOFTOP' : 'FLOOR PLAN'}`), sampleTag(app), h('span.sp'), list.length > 0 && iconBtn(big ? 'shrink' : 'expand', t(big ? 'shrink' : 'enlarge'), () => ui.set({ big: !big }), { 'data-k': 'big', 'aria-pressed': String(big) }), close), h('div.ph-row.ti', null, title, h('span.sp'), ...steps)] : h('div.ph-row', null, title, sampleTag(app), h('span.sp'), ...steps, close),
      h('p.facts', null, whole ? floorFacts(app, id).map(x => h('span', null, x)) : list.length ? [h('span', null, n('offices', list.length)), h('span', null, t('areaTotal', { a: num(total) }))] : h('span', null, t(`${id}d`)))),
    stage, list.length > 0 ? legend : own,
    views.length > 0 && h('section.sec', null, heading(t('floor.views')), h('div.vgrid', null, ...views.map(v => h('button.vb', { type: 'button', 'data-k': `v${Math.round(v.bearing)}`, 'aria-label': `${dirName(v.bearing)}. ${t(`see.${sector(v.bearing)}`)}`, 'data-tip': t(`see.${sector(v.bearing)}`), onclick: () => act.enter(v.office.id, v.view.i) }, facesGlyph([v.bearing]), h('span.vb-t', null, h('b', null, t(`seen.${sector(v.bearing)}`)), h('small', null, dirName(v.bearing))), icon('chevron', 16))))),
    shots.length > 0 && h('section.sec', null, heading(t('shotsHere')), h('div.vgrid', null, ...shots.map(k => h('button.vb', { type: 'button', 'data-k': `s${k}`, onclick: () => act.shot(k) }, h('span.vb-t', null, h('b', null, t(`shot.${k}`))), icon('chevron', 16))))),
    list.length > 0 && !whole && h('section.sec', null, heading(t('floor.list')), h('div.olist', { class: list.length < 7 ? 'one' : null }, ...rows.values())), !list.length && !shots.length && h('p.empty', null, t('floor.noOffices')), h('p.note', null, t('illustration')));
}
