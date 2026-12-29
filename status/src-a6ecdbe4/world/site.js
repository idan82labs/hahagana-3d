// Surroundings within about 320 m of the building: ground, plaza, neighbours, everything that stands on them, and the traffic (site_traffic.js). What lies further out is far.js.
// Which files there are and in what order they come says data/site/manifest.json, { models: [{ file, order, ground, shadow, cells, lo }], lists: [{ file, order }], traffic, far }:
//   ground: the loading screen waits for it; shadow: casts sun shadows; cells: drawn in squares; lo: there is a coarse file (<name>_lo) for the low and medium tier
// Every file is optional: what does not exist (yet) is skipped. Essentials first, small things last. Frame: B, heights absolute (plaza = 0).
// Lists: an item may say from which quality on it is shown (`t`: 0 low = always, 1 medium, 2 high, 3 ultra); phones do not load what starts at high. site_trees, site_street, site_parked and site_scrub are written by pipeline/site/dress.py.
import { nodesOf, bundle, byCell, drawOnce } from './lib/parts.js';
import { slim, useCard } from './lib/lean.js';
import { BEYOND, GROUND, lend, mark, rough, spend } from './lib/afar.js'; import { direct } from '../core/quality.js';

const CELL = 60; // m: what stands in the same square is drawn and culled together
/** without a manifest: only the ground */ const PLAIN = { models: [{ file: 'site_ground', order: 0, ground: true, cells: true }], lists: [] };
const SMALL = /(ac|boiler_\d|dish|tank|spot|uplight|groundcover_\w|lawn_tuft_\w|fescue\w*|hoop|box|manhole\w*|drain\w*|stone_a)$/, TUFT = /grass_dry_\w\.glb$/; // throw no shadow of their own; thin grass further out neither
const TIER = { low: 0, medium: 1, high: 2, ultra: 3 };

export async function create(ctx) {
  const { assets, materials, instancer, scene, pipeline } = ctx, queue = ctx.building?.queue, parts = new Map(), handles = new Map(), missing = [], late = [], lean = !!ctx.quality?.lean, plan = await assets.jsonOpt('data/site/manifest.json', null) || PLAIN; let tier = TIER[ctx.quality.name] ?? 2, traffic = null, ground = false; if (lean) useCard(ctx);
  const work = (name, prio, run) => (queue ? queue.add(run, { name, prio: prio ? 6 + prio : .5 /* the ground: right after the envelope of the house, before its rooms */ }) : Promise.resolve().then(() => { const it = run(); if (it?.next) for (; !it.next().done;); }));

  async function model({ file: name, order: prio = 1, shadow: cast = false, cells = false, lo = false }) {
    let g; for (const file of lo && /^(low|medium)$/.test(ctx.quality.name) ? [`${name}_lo`, name] : [name]) if (!g) try { g = await assets.glb(`assets/geo/${file}.glb`, { near: () => prio / 8 }); g.scene.userData.file = file; } catch (e) { if (e.status === 404) missing.push(file); else ctx.report(file, e); }
    if (!g) return; await mark(g.scene, `${g.scene.userData.file || name}.glb`, assets);
    await work(name, prio, function* () { // one draw call each
      const list = [], nodes = nodesOf(g.scene); for (const n of cells ? byCell(nodes, CELL) : nodes) { if (lean && !ctx.wg && n.rt === 'proxy') continue; const r = materials.prepare(bundle(n.name, n.prims, { rt: n.rt }), { cast: cast && !n.rt }); r.meshes.forEach(drawOnce); if (lean) for (const m of [...r.meshes, ...r.glass]) { if (direct && BEYOND && r.meshes.includes(m)) { const was = m.geometry; m.geometry = yield* rough(was, prio >= 3 /* what stands beyond the plot and the streets */ ? BEYOND : GROUND); spend(was); } const q = direct && r.meshes.includes(m) && lend(m, ctx.camera); slim(m.geometry); for (const g of q || []) slim(g); } scene.add(r.object); list.push(r); pipeline?.collect?.(); yield; } parts.set(name, list); g.done?.();
    });
  }
  async function list({ file: name, order: prio = 3 }) {
    const j = await assets.jsonOpt(`data/instances/${name}.json`); if (!j?.items?.length) { if (!j) missing.push(name); return; }
    const sets = new Map(); for (const q of j.items) { const it = Array.isArray(q) ? { id: j.asset, p: [q[0], q[1]], z: q[2] || 0, rot: q[3] || 0, s: q[4] || 1, v: q[5] || 0 } : { ...q, id: q.id || j.asset }; if (!it.id) continue; const k = (it.t || 0) * 2 + (SMALL.test(it.id.replace(/\.glb$/, '')) || it.t && TUFT.test(it.id) ? 1 : 0); if (!sets.has(k)) sets.set(k, []); sets.get(k).push(it); }
    for (const [k, items] of [...sets].sort((a, b) => a[0] - b[0])) if (!lean || k < 4) await work(name, prio, () => { const t = k >> 1, h = instancer.add({ asset: null, items, cast: !(k & 1), visible: tier >= t }); if (t) late.push([h, t]); if (!handles.has(name)) handles.set(name, []); handles.get(name).push(h); });
  }
  /** cars and working signals; their lenses light up together with the signal posts of site_street */
  async function street() {
    const { createTraffic } = await import('./site_traffic.js'); let t; await work('traffic', 3.35, () => { t = createTraffic(ctx, plan.traffic); }); t = await t; if (!t) return; traffic = t;
    const h = handles.get('site_street')?.[0]; if (h?.ready && !ctx.deterministic) { t.lit = false; Promise.race([h.ready, new Promise(r => setTimeout(r, 20000))]).then(() => { t.lit = true; }); }
  }
  if (direct && plan.traffic) import('./site_traffic.js').then(m => { scene.add(...m.ahead(ctx)); pipeline?.collect?.(); }).catch(e => ctx.report('traffic', e));
  const sorted = (l, k) => (Array.isArray(l) ? l.filter(q => q?.file) : PLAIN[k]).slice().sort((a, b) => (a.order ?? 3) - (b.order ?? 3)), models = sorted(plan.models, 'models'), first = models.find(m => m.ground) || models[0]; if (!first) ground = true;
  const lists = new Map(sorted(plan.lists, 'lists').map(q => [q.file, list(q)])), cars = plan.traffic && Promise.resolve(lists.get('site_street')).then(street).catch(e => ctx.report('traffic', e));
  const all = Promise.all([...models.map(m => model(m).finally(() => { if (m === first) ground = true; })), ...lists.values(), cars]).then(() => { pipeline?.invalidateShadows?.(); ctx.emit('site'); });
  assets.track('world:site', () => all.catch(e => ctx.report('site', e)));
  return {
    ready: all, parts, handles, missing, get traffic() { return traffic; }, /** the ground stands, or its file failed: the loading screen waits for it (main.js) */ get ground() { return ground; },
    update(dt) { const q = TIER[ctx.quality.name] ?? 2; if (q !== tier) { tier = q; for (const [h, t] of late) h.setVisible(tier >= t); }
      if (traffic) try { traffic.update(dt); } catch (e) { ctx.report('traffic', e); traffic.stop(); traffic = null; } }, // without traffic everything else goes on
  };
}
