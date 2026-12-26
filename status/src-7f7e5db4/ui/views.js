// Views menu: free walk, guided tours and the pictures of the brochure as live cameras, each with a small key plan.
import { h } from './dom.js';
import { icon } from './icons.js';
import { heading } from './controls.js';
import { t, n, nameOf, has } from './i18n.js';
import { keyPlan } from './plan.js';

const GROUPS = [['street', ['dusk_corner', 'sw_facade', 'street_day', 'entrance', 'cafe', 'rear']], ['air', ['aerial_dusk', 'aerial_day', 'aerial_roof', 'roof_terrace', 'top']], ['inside', ['lobby', 'elevator_lobby', 'office_sw', 'office_ne']]];
export function viewsPanel(app, S) {
  const { ctx, act, data, cam, ui } = app, shots = ctx.shots || {}, known = new Set(GROUPS.flatMap(g => g[1])), extra = Object.keys(shots).filter(k => !k.startsWith('_') && !known.has(k) && shots[k]?.title_he), tours = cam.tours(), outline = data.outline();
  const card = k => { const v = shots[k]; if (!v?.eye) return null; const name = has(`shot.${k}`) ? t(`shot.${k}`) : nameOf({ name_he: v.title_he, name_en: v.title_en }, k), b = h('button.shot', { type: 'button', 'data-k': `shot${k}`, onclick: () => { ui.set({ shot: k }); act.shot(k); } }, keyPlan(v, outline, GROUPS[2][1].includes(k)), h('span', null, name)); const mark = () => b.setAttribute('aria-current', String(ui.get('shot') === k)); S.on(ui, 'shot', mark); mark(); return b; };
  const spin = () => { const b = h('button.row.sw-r', { type: 'button', role: 'switch', 'data-k': 'spin', 'aria-checked': String(cam.spin), onclick: () => { cam.spin = !cam.spin; b.setAttribute('aria-checked', String(cam.spin)); } }, icon('turn', 22), h('span.row-t', null, h('b', null, t('views.spin')), h('small', null, t('views.spind'))), h('i.swt', { 'aria-hidden': 'true' })); return b; };
  return [
    h('div.rows', null, h('button.row', { type: 'button', 'data-k': 'walk', onclick: () => act.walk() }, icon('walk', 22), h('span.row-t', null, h('b', null, t('views.walk')), h('small', null, t('views.walkd'))), icon('chevron', 16)), ...tours.map(q => h('button.row', { type: 'button', 'data-k': `tour${q.id}`, onclick: () => act.tour(q.id) }, icon('route', 22), h('span.row-t', null, h('b', null, nameOf(q, q.id)), h('small', null, [Array.isArray(q.steps) && n('stops', q.steps.length), nameOf({ name_he: q.about_he || q.desc_he, name_en: q.about_en || q.desc_en })].filter(Boolean).join(' · '))), icon('play', 16)))),
    ...(cam.canSpin() ? [spin()] : []),
    ...GROUPS.map(([g, l]) => h('section.sec', null, heading(t(`views.${g}`)), h('div.shots', null, ...[...l, ...(g === 'street' ? extra : [])].map(card).filter(Boolean)))),
  ];
}
