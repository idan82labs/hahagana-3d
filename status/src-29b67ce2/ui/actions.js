// What the interface can do. Components call these; everything visible follows from the two stores (ctx.store and app.ui).
import { t, n, nameOf, officeName } from './i18n.js';

const INSIDE = new Set(['office', 'walk', 'tour']);
export function createActions(app) {
  const { ctx, store, data, ui, cam } = app, apart = (a, b) => Math.abs(((a - b + 540) % 360) - 180);
  const base = o => ({ layout: data.shown(o, o?.layout_default || 'plan'), palette: o?.palette_default || data.palettes[0]?.id || '' });
  /** current fit-out of an office */
  app.fit = id => { const o = data.byId.get(id), b = base(o); return { layout: data.shown(o, store.get('layouts')[id] || b.layout), palette: store.get('palettes')[id] || b.palette }; };
  app.modded = id => { const b = base(data.byId.get(id)), f = app.fit(id); return f.layout !== b.layout || f.palette !== b.palette; };
  function write(fits) { // {officeId: {layout, palette}} – defaults are left out so that links stay short
    const layouts = { ...store.get('layouts') }, palettes = { ...store.get('palettes') };
    for (const [id, f] of Object.entries(fits)) { const b = base(data.byId.get(id)); for (const [map, v, d] of [[layouts, f.layout, b.layout], [palettes, f.palette, b.palette]]) if (v === d) delete map[id]; else map[id] = v; }
    store.set({ layouts, palettes });
  }
  /** what is taken off to look into a storey: all that lies above it, on a roof nothing */ const lid = id => (data.level(id)?.role === 'roof' ? null : id);
  const phone = () => ui.get('form') !== 'desk', inside = () => INSIDE.has(store.get('mode')), WAIT = 260;
  /** state of the model and the panels before a walk or a tour started */
  const remember = () => { if (!inside()) ui.set({ before: { level: store.get('level'), office: store.get('office'), cutaway: store.get('cutaway'), start: ui.get('start'), tab: ui.get('tab'), pose: cam.pose() } }); };
  const open = () => ({ start: true, ...(phone() ? { tab: 'floors' } : {}) }), away = () => ({ end: null, tab: null, start: false, big: false });

  const A = {
    inside,
    /** wait: the camera starts a little later, because a second click may follow */
    floor(id, { wait = 0 } = {}) {
      if (!data.level(id)) return; const m = store.get('mode');
      if (m === 'office' && ctx.nav?.enterOffice) { store.set({ level: id }); return; } // navigation moves to the same window on that storey
      if (m === 'walk' && ctx.nav?.takeElevator) { cam.ride(id); return; } if (inside()) A.leave({ quiet: true }); if (!store.get('level')) ui.set({ home: cam.pose() });
      store.set({ office: null, level: id, explode: 0, cutaway: lid(id) }); ui.set(open()); cam.level(id, wait);
    },
    /** strip and number keys: a second press on the open floor closes it */
    toggleFloor(id) { if (store.get('level') === id && ui.get('start') && !inside()) store.get('office') ? A.back() : A.closeStart(); else A.floor(id); },
    step(d) { const l = data.levels, i = l.findIndex(x => x.id === store.get('level')), j = i + d; if (l[j]) A.floor(l[j].id); },
    office(id, { wait = 0 } = {}) {
      const o = data.byId.get(id); if (!o) return; if (!store.get('level')) ui.set({ home: cam.pose() }); const out = !inside();
      store.set({ level: o.level, office: id, ...(out ? { explode: 0, cutaway: o.level } : {}) }); ui.set(open()); if (out) cam.office(o, wait);
    },
    stepOffice(d) { const o = data.byId.get(store.get('office')); if (!o) return; const l = data.byLevel[o.level], q = l[(l.indexOf(o) + d + l.length) % l.length]; if (inside()) A.enter(q.id, 0, true); else A.office(q.id); },
    back() { const id = store.get('level'); if (inside()) A.leave({ quiet: true }); store.set({ level: id, office: null, cutaway: lid(id) }); if (id) cam.level(id); },
    closeStart() { if (phone()) ui.set({ tab: null }); if (inside()) { ui.set({ start: false }); return; } store.set({ office: null, level: null, cutaway: null }); ui.set({ start: false, big: false }); const v = ui.get('home'); ui.set({ home: null }); if (v) cam.go(v); },
    /** a click on the model: a floor of the closed building opens, on an open floor the office does; a click beside it only closes a tool panel */
    pick(q) {
      if (inside()) return; if (!q?.level) { if (ui.get('end')) ui.set({ end: null }); else if (phone() && ui.get('tab')) ui.set({ tab: null }); return; } const seen = store.get('level') || store.get('cutaway');
      if (q.office && q.level === seen && data.byId.has(q.office)) A.office(q.office, { wait: WAIT }); else if (q.level !== store.get('level')) A.floor(q.level, { wait: WAIT }); else if (store.get('office') && q.level === seen) A.back(); else if (!ui.get('start') || (phone() && ui.get('tab') !== 'floors')) ui.set(open());
    },

    enter(id, i = 0, stay = false) {
      const o = data.byId.get(id); if (!o) return; if (!store.get('level') && !ui.get('home')) ui.set({ home: cam.pose() });
      ui.set({ viewIndex: i, end: null, big: false, ...(stay ? {} : { start: false, tab: null }) }); cam.enter(o, i); app.say(`${officeName(o)}. ${t('mode.looking', { dir: app.dir(o.views[i]?.bearing ?? 0) })}`);
    },
    /** the opposite side: another view of the same office, or the neighbour across the corridor */
    other() {
      const o = data.byId.get(store.get('office')); if (!o) return null; const now = o.views[ui.get('viewIndex')]?.bearing ?? cam.bearing(), pick = [];
      for (const q of data.byLevel[o.level]) for (const v of q.views) { const d = apart(v.bearing, now); if (d > 60) pick.push([(q === o ? 0 : 1000) - d + (q.poly && o.poly ? Math.hypot(q.poly[0][0] - o.poly[0][0], q.poly[0][1] - o.poly[0][1]) * .5 : 0), q, v]); }
      pick.sort((a, b) => a[0] - b[0]); return pick[0] ? { office: pick[0][1], view: pick[0][2] } : null;
    },
    flip() { if (cam.other()) return; const q = A.other(); if (q) A.enter(q.office.id, q.view.i, ui.get('start')); },
    walk(level = store.get('level')) { remember(); ui.set(away()); cam.walk(level); }, tour(id) { remember(); ui.set(away()); cam.tour(id); },
    /** lift doors in front of the visitor: which floor? */
    ride(level) { ui.set({ lift: null }); cam.ride(level); },
    /** out of an office: its card over the open floor. Out of a walk: back to where it began. A stopped tour leaves the visitor where he is */
    leave({ quiet = false } = {}) {
      const was = store.get('mode'), level = store.get('level'), o = data.byId.get(store.get('office')), b = ui.get('before'); ui.set({ lift: null, before: null }); if (was === 'tour') { cam.stopTour(); return; } cam.leave(); if (quiet) return;
      if (was === 'office' && level) { store.set({ level, office: o?.id || null, cutaway: lid(level) }); /* navigation goes back to the floor where the visit began; he may have changed floors since */ ui.set(open()); if (o) cam.office(o); else cam.level(level); return; }
      store.set({ level: b?.level || null, office: b?.office || null, cutaway: b?.cutaway || null }); if (b?.start && b.level) ui.set(open()); const v = b?.pose || ui.get('home'); if (v) cam.go(v); else cam.shot(data.first, { keepTime: true });
    },
    shot(name, o) { if (inside()) A.leave({ quiet: true }); ui.set({ home: null, start: false, big: false, ...(phone() ? { tab: null } : {}) }); cam.shot(name, o); },
    /** the logo: everything closed, the opening picture, the hour stays */
    home() { ui.set({ shot: null, end: null }); A.shot(data.first, { keepTime: true }); },
    /** the compass: the usual picture of whatever is open */
    recentre() { const o = data.byId.get(store.get('office')), l = store.get('level'); if (inside()) return; if (o) cam.office(o); else if (l) cam.level(l); else A.home(); },

    setFit(id, patch) { const a = app.fit(id), b = { ...a, ...patch }; b.layout = data.shown(data.byId.get(id), b.layout); if (a.layout === b.layout && a.palette === b.palette) return; write({ [id]: b }); ui.merge('compare', { [id]: { a, b, side: 'b' } }); },
    compare(id, side) { const c = ui.get('compare')[id]; if (!c || c.side === side) return; write({ [id]: c[side] }); ui.merge('compare', { [id]: { ...c, side } }); },
    fitFloor(id) {
      const o = data.byId.get(id), f = app.fit(id), before = [store.get('layouts'), store.get('palettes')], l = data.byLevel[o.level]; write(Object.fromEntries(l.map(q => [q.id, f])));
      app.toast(t('office.applied', { n: l.length, floor: nameOf(data.level(o.level)) }), { label: t('undo'), run: () => store.set({ layouts: before[0], palettes: before[1] }) });
    },
    revert(id) { A.setFit(id, base(data.byId.get(id))); },

    end(name) { ui.set({ end: ui.get('end') === name ? null : name }); }, tab(name) { ui.set({ tab: ui.get('tab') === name ? null : name, snap: 'half' }); },
    /** performance test: 'one' = the quality that is set, 'all' = every quality */ bench: kind => app.bench.start(kind),
    /** opens a tool panel on either form factor */
    tool(name) { if (phone()) ui.set({ tab: ui.get('tab') === name ? null : name, snap: 'half' }); else { if (matchMedia('(max-width: 1500px)').matches) ui.set({ big: false }); A.end(name); } }, sheet(name) { ui.set({ sheet: name }); },
    hide(v = !ui.get('hidden')) { ui.set({ hidden: v }); if (v) app.toast(t(app.touch() ? 'hiddenTouch' : 'hiddenHint'), null, 2600); }, lang(l = store.get('lang') === 'he' ? 'en' : 'he') { store.set({ lang: l }); },
    escape() {
      const u = ui.get(); if (u.sheet) ui.set({ sheet: null }); else if (u.hidden) A.hide(false); else if (u.end) ui.set({ end: null }); else if (phone() && u.tab) { if (store.get('office') && u.tab === 'floors' && !inside()) A.back(); else ui.set({ tab: null }); } else if (u.big && !store.get('office')) ui.set({ big: false }); else if (inside()) A.leave(); else if (store.get('office')) A.back(); else if (store.get('level')) A.closeStart(); else return false; return true;
    },
    counts: () => { const c = new Set([...Object.keys(store.get('layouts')), ...Object.keys(store.get('palettes'))]).size; return c ? n('share.fits', c) : ''; },
  };
  return A;
}
