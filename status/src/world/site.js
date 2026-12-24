// Surroundings within about 320 m of the building: ground, plaza, neighbours and everything that stands on them. What lies further out is far.js.
// Every file is optional: what does not exist (yet) is skipped. Essentials first, small things last. Frame: B, heights absolute (plaza = 0).
import { nodesOf, bundle, byCell, drawOnce } from './lib/parts.js';

const CELL = 60; // m: what stands in the same square is drawn and culled together
const MODELS = [ // file, order, casts sun shadows, drawn in squares, coarse file (<name>_lo) for the low and medium tier
  ['site_ground', 0, false, true, true], ['site_plaza', 1, true], ['site_near_civic', 3, true, true], ['site_near_yard', 3.1, true, true], ['site_mid', 4, true, true]];
const LISTS = [ // data/instances/<name>.json, order
  ['plaza_plants', 2], ['plaza_furniture', 2.1], ['plaza_lights', 2.2], ['plaza_trees', 2.3], ['site_trees', 3.2], ['site_street', 3.3], ['site_yard', 3.4], ['site_civic', 3.5], ['site_parked', 3.6], ['site_scrub', 4.1], ['site_mid', 4.2]];
const SMALL = /(ac|boiler_\d|railing\w*|dish|tank|spot|uplight|groundcover_\w|lawn_tuft_\w|fescue\w*|hoop|box)$/; // throw no shadow of their own

export async function create(ctx) {
  const { assets, materials, instancer, scene, pipeline } = ctx, queue = ctx.building?.queue, parts = new Map(), handles = new Map(), missing = [];
  const work = (name, prio, run) => (queue ? queue.add(run, { name, prio: 6 + prio }) : Promise.resolve().then(() => { const it = run(); if (it?.next) for (; !it.next().done;); }));

  async function model([name, prio, cast, cells, lo]) {
    let g; for (const file of lo && /^(low|medium)$/.test(ctx.quality.name) ? [`${name}_lo`, name] : [name]) if (!g) try { g = await assets.glb(`assets/geo/${file}.glb`); } catch (e) { if (e.status === 404) missing.push(file); else ctx.report(file, e); }
    if (!g) return;
    await work(name, prio, function* () { // one draw call each
      const list = [], nodes = nodesOf(g.scene); for (const n of cells ? byCell(nodes, CELL) : nodes) { const r = materials.prepare(bundle(n.name, n.prims, { rt: n.rt }), { cast: cast && !n.rt }); r.meshes.forEach(drawOnce); scene.add(r.object); list.push(r); pipeline?.collect?.(); yield; } parts.set(name, list);
    });
  }
  async function list([name, prio]) {
    const j = await assets.jsonOpt(`data/instances/${name}.json`); if (!j?.items?.length) { if (!j) missing.push(name); return; }
    const sets = [[], []]; for (const q of j.items) { const it = Array.isArray(q) ? { id: j.asset, p: [q[0], q[1]], z: q[2] || 0, rot: q[3] || 0, s: q[4] || 1, v: q[5] || 0 } : { ...q, id: q.id || j.asset }; if (it.id) sets[SMALL.test(it.id.replace(/\.glb$/, '')) ? 1 : 0].push(it); }
    for (const [i, items] of sets.entries()) if (items.length) await work(name, prio, () => { const h = instancer.add({ asset: null, items, cast: !i }); if (!handles.has(name)) handles.set(name, []); handles.get(name).push(h); });
  }
  const all = Promise.all([...MODELS.map(model), ...LISTS.map(list)]).then(() => { pipeline?.invalidateShadows?.(); ctx.emit('site'); });
  assets.track('world:site', () => all.catch(e => ctx.report('site', e)));
  return { ready: all, parts, handles, missing };
}
