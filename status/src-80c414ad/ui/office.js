// Office card: what it is, what it looks out on, and the fit-out picker with drawn thumbnails, palettes, comparison and a live count.
import { h, roving } from './dom.js';
import { icon } from './icons.js';
import { iconBtn, eyebrow, heading, segmented } from './controls.js';
import { t, num, nameOf, dirName, has, officeName } from './i18n.js';
import { fitThumb, viewGlyph } from './plan.js';
import { summary } from './data.js';
import { code, facesText } from './floor.js';

const ZONES = ['open', 'private', 'meeting', 'clinic', 'reception', 'lounge', 'kitchen', 'storage'];
export const paletteName = p => (has(`palette.${p.id}`) ? t(`palette.${p.id}`) : nameOf(p, p.id));

export function officeCard(app, S, id) {
  const { data, store, ui, act } = app, o = data.byId.get(id), l = data.level(o.level), peers = data.byLevel[o.level] || [], bal = h('span.bal');
  const paintBalcony = () => { const b = data.balconyOf(o); bal.textContent = b ? t('balcony', { a: num(b) }) : ''; }; if (data.planNow(o.level)) paintBalcony(); else data.plan(o.level).then(() => { if (!S.dead) paintBalcony(); });

  // --- views: one row per direction, also where an office has several places at the same front
  const dirs = new Set(), looks = o.views.filter(v => !dirs.has(dirName(v.bearing)) && dirs.add(dirName(v.bearing))).map(v => ({ ...v, dir: dirName(v.bearing), ...data.outlook(v.bearing) }));
  const outline = data.planNow(o.level)?.slab?.outer || data.outline(), views = h('div.views', null, ...looks.map(v => h('button.vr', { type: 'button', 'data-k': `view${v.i}`, 'aria-label': [t('office.lookTo', { dir: v.dir }), v.see].filter(Boolean).join('. '), onclick: () => act.enter(id, v.i) }, o.poly && viewGlyph(outline, o, v), h('span.vr-t', null, h('b', null, v.seen || v.dir, h('span.deg', { dir: 'ltr' }, `${Math.round(v.bearing)}°`)), v.see && h('span', null, v.see)), h('span.go', null, icon('enter', 18)))));

  // --- fit-out: only what exists for this office is offered; thumbnails are redrawn once the furniture data has arrived
  const grid = h('div.fits', { role: 'radiogroup', 'aria-label': t('office.fit') }), thumbs = new Map(), desc = h('p.fd', { 'aria-live': 'polite' });
  // where the drawing shows no rooms, what stands there under "plan" is a proposal with a name of its own (levels.json, fit)
  const own = l.fit && nameOf(l.fit), name = k => (k === 'plan' && own) || t(`layout.${k}`), about = k => (k === 'plan' && own ? nameOf({ name_he: l.fit.about_he, name_en: l.fit.about_en }) : t(`layoutd.${k === 'plan' && data.fitsOf(o)?.plan?.by === 'rules' ? 'walls' : k}`)) /* by: rules = the drawing shows partitions only, its furniture is ours */, order = data.layoutIds.includes(o.layout_default) ? [o.layout_default, ...data.layoutIds.filter(k => k !== o.layout_default)] : data.layoutIds; // the usual one comes first
  for (const k of order) { const pic = h('span.fit-p'), b = h('button.fit', { type: 'button', role: 'radio', 'data-k': `fit${k}`, onclick: () => act.setFit(id, { layout: k }) }, pic, h('span.fit-n', null, name(k))); thumbs.set(k, [b, pic]); grid.append(b); }
  const syncFit = roving(grid, '.fit', { onmove: b => b.click() }), draw = () => { const f = data.fitsOf(o); for (const [k, [b, pic]] of thumbs) { const got = f?.[k]; if (o.poly) pic.replaceChildren(fitThumb(o, got || null, data.sizes)); b.hidden = b.disabled = !!f && !got && k !== 'shell'; } };
  const pals = h('div.pals', { role: 'radiogroup', 'aria-label': t('office.palette') }), chips = new Map(); for (const p of data.palettes) { const b = h('button.pal', { type: 'button', role: 'radio', 'data-k': `pal${p.id}`, onclick: () => act.setFit(id, { palette: p.id }) }, h('span.sw', { 'aria-hidden': 'true' }, ...p.swatches.slice(0, 4).map(c => h('i', { style: { background: c } }))), h('span', null, paletteName(p))); chips.set(p.id, b); pals.append(b); } const syncPal = roving(pals, '.pal', { onmove: b => b.click() });

  const cmp = segmented({ label: t('compare'), options: [{ id: 'a', label: t('before') }, { id: 'b', label: t('after') }], value: 'b', onpick: v => act.compare(id, v), cls: 'cmp' }), sum = h('div.sum', { 'aria-live': 'polite' });
  function count() {
    const q = summary(o, data.fitOf(o, app.fit(id).layout)); if (!q) { sum.replaceChildren(h('p.muted', null, t('sum.wait'))); return; } if (q.empty) { sum.replaceChildren(h('p.muted', null, t('sum.none'))); return; }
    const cells = [[q.desks, 'sum.desks'], q.treat ? [q.treat, 'sum.treat'] : [q.seats, 'sum.seats'], q.rooms === q.treat && q.treat > 0 ? null : [q.rooms, 'sum.rooms'], q.density && !q.treat ? [num(q.density, 1), 'sum.density'] : null].filter(Boolean), used = ZONES.filter(z => q.zones[z] > .5), tot = used.reduce((a, z) => a + q.zones[z], 0);
    sum.replaceChildren(h('dl.cells', null, ...cells.map(([v, k]) => h('div', null, h('dt', null, t(k)), h('dd', null, String(v))))), ...(used.length > 1 ? [h('div.zbar', { 'aria-hidden': 'true' }, ...used.map(z => h(`i.z-${z}`, { style: { 'flex-grow': (q.zones[z] / tot).toFixed(3) } }))), h('ul.zleg', null, ...used.map(z => h(`li.z-${z}`, null, t(`zone.${z}`), h('span', null, ` ${num(q.zones[z])}`))))] : []));
  }
  const all = h('button.btn.line', { type: 'button', 'data-k': 'all', onclick: () => act.fitFloor(id) }, t('office.applyFloor')), rev = h('button.txt', { type: 'button', 'data-k': 'rev', onclick: () => act.revert(id) }, icon('undo', 16), t('office.revert'));
  const paint = () => {
    const f = app.fit(id), c = ui.get('compare')[id]; for (const [k, [b]] of thumbs) b.setAttribute('aria-checked', String(k === f.layout)); for (const [k, b] of chips) b.setAttribute('aria-checked', String(k === f.palette)); desc.textContent = about(f.layout); cmp.el.hidden = !c; if (c) cmp.set(c.side); rev.hidden = !app.modded(id); count(); if (!grid.contains(document.activeElement)) syncFit(); if (!pals.contains(document.activeElement)) syncPal();
  };
  for (const k of ['layouts', 'palettes']) S.on(store, k, paint); S.on(ui, 'compare', paint); draw(); paint(); if (!data.fitsOf(o)) data.fitouts(o.level).then(() => { if (!S.dead) { draw(); paint(); } }).catch(() => {});

  return h('article.panel.office', { 'aria-label': `${officeName(o)}, ${nameOf(l)}` },
    h('header.ph', null, h('div.ph-row', null, h('button.txt.back', { type: 'button', 'data-k': 'back', onclick: () => act.back() }, icon('arrow', 18), nameOf(l)), h('span.sp'), iconBtn('chevron', t('prevOffice'), () => act.stepOffice(-1), { cls: 'rev', 'data-k': 'po' }), iconBtn('chevron', t('nextOffice'), () => act.stepOffice(1), { 'data-k': 'no' }), iconBtn('close', t('close'), () => act.closeStart(), { 'data-k': 'close' })),
      h('div.of-h', null, h('div', null, eyebrow(`${code(data, l)}.${o.no} · ${o.part ? 'SPACE' : 'OFFICE'}`), h('h2', { tabindex: '-1' }, officeName(o))), o.area && h('p.big-a', { 'aria-label': `${t('officeArea')}: ${t('areaEach', { a: num(o.area) })}` }, h('b', null, num(o.area)), h('span', null, t('m2')))),
      h('p.facts', null, o.part && h('span', null, t('partOf', { a: num(data.whole[o.level]) })), h('span', null, facesText(o)), bal, o.status && h(`span.stt.s-${o.status}`, null, t(`status.${o.status}`)))),
    h('section.sec', null, heading(t('office.views')), o.views.length ? views : h('p.empty', null, t('office.noViews'))),
    h('section.sec', null, heading(t('office.fit'), cmp.el), grid, desc, data.palettes.length > 1 && [h('h4', null, t('office.palette')), pals]), h('section.sec', null, heading(t('sum.title')), sum),
    h('div.acts', null, peers.length > 1 && all, rev), h('p.note', null, t('illustration')));
}
