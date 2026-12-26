// People: small, calm figures that give the building its scale. The list and the figures are written by pipeline/people (place.py, build.py).
//   ctx.people = { ready, sets, count, update }     store key `people` (true | false, default true)
// data/instances/people.json: items like in every other list { id, p, z, rot, s, v, t }, and where they belong:
//   zone     site | ground | roof | balcony | office: the order of loading
//   level    the storey whose opening, hiding and lifting they share, z counts from its floor; without it z is absolute
//   office   id in offices.json (its lamps), layout: the furniture they sit on. They go as soon as the visitor chooses another layout and come back with it
// The instancer dissolves a figure when the camera comes closer than about 1.1 m. Nothing is loaded while they are switched off; the light version for phones goes without them (main.js).
const NEAR = 1.95; // m from the foot point to the eye: 1.1 m beside a figure at an eye height of 1.6 m
const ORDER = ['site', 'ground', 'roof', 'balcony', 'office'], TIER = { low: 0, medium: 1, high: 2, ultra: 3 };

/** items of the list -> sets that appear and go together, in the order of loading */
export function setsOf(items) {
  const sets = new Map();
  for (const it of items || []) {
    const s = { zone: it.zone || 'site', level: it.level || null, office: it.office || null, layout: it.layout || null, t: it.t || 0 }, k = Object.values(s).join('|');
    if (!sets.has(k)) sets.set(k, { ...s, items: [], handle: null }); sets.get(k).items.push(it);
  }
  const at = s => { const i = ORDER.indexOf(s.zone); return i < 0 ? ORDER.length : i; };
  return [...sets.values()].sort((a, b) => a.t - b.t || at(a) - at(b));
}
/** does this set stand there now? layoutOf(office id): the layout on show, null while the office is empty */
export const stands = (s, { on, tier, layoutOf }) => on !== false && tier >= s.t && (!s.layout || layoutOf(s.office) === s.layout);

export async function create(ctx) {
  const { assets, store, instancer, events } = ctx, list = await assets.jsonOpt('data/instances/people.json'), sets = setsOf(list?.items); if (!sets.length) return null;
  const queue = ctx.building?.queue, number = new Map((ctx.offices || []).map(o => [o.id, o.index])), tierNow = () => TIER[ctx.quality.name] ?? 2; let tier = tierNow();
  const now = () => ({ on: store.get('people'), tier, layoutOf: id => ctx.interiors?.layoutOf(id) ?? null });
  const put = s => { s.handle ||= instancer.add({ asset: null, items: s.items, level: s.level, office: number.get(s.office) || 0, cast: list.cast !== false, inside: s.zone === 'roof' || s.zone === 'balcony' ? false : undefined, near: NEAR }); return s.handle; };
  /** whoever is wanted for the first time is loaded, one set after the other behind everything else */
  function refresh() {
    const w = now(), fresh = []; sets.forEach((s, i) => {
      const v = stands(s, w); if (s.handle) s.handle.setVisible(v); else if (v && !s.waiting) { s.waiting = true; const run = () => { s.waiting = false; if (stands(s, now())) put(s); }; fresh.push((queue ? queue.add(run, { name: `people ${s.zone}`, prio: 9 + i * .001 }) : Promise.resolve().then(run)).then(() => s.handle?.ready)); }
    });
    return Promise.all(fresh);
  }
  const again = () => { refresh().catch(e => ctx.report('people', e)); };
  const ready = refresh().then(() => ctx.interiors?.complete).then(refresh); // those in the offices wait for their chairs
  assets.track('world:people', () => ready.catch(e => ctx.report('people', e)));
  store.on('people', again); events.addEventListener('layout-changed', again);
  return {
    ready, sets, get count() { return sets.reduce((n, s) => n + (s.handle?.visible ? s.items.length : 0), 0); },
    update() { const t = tierNow(); if (t !== tier) { tier = t; again(); } },
  };
}
