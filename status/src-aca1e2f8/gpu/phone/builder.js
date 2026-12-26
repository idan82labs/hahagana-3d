// Thread for the heavy work on the processor: what the app shows becomes the scene of the path tracer (rt/photo_pack.js), mesh by mesh, and every mesh at once a part of the hierarchy (build.js, engine/crates/rt-gpu). Nothing is collected:
// vertex data is asked from the page when its turn comes (`mesh`, `range`), what is finished goes back in pieces (`piece`), where the pictures of the materials are is asked at the end (`sets`).
// Keeps the last scene, so that another hour or other dimmers cost little; on phones the page ends the thread instead, because its memory never gets smaller.
import init, * as lib from '../../../assets/rt-a1c738ce/phone/rt_gpu.js'; import { createBuild } from './build.js'; import { pack } from './photo_pack.js'; import { decode } from './photo_read.js'; import { serve, ask } from './threads.js';
let wasm = null, last = null, turn = 0; const MOST = 2; // pieces that may be on their way
const tables = b => { const { data, layout, lamps } = b.tables(), d = data.slice(); return { data: d, layout, lamps, transfer: [d.buffer] }; };
serve({
  async init({ module }) { wasm = await init({ module_or_path: module }); },
  /** source: plainSource() of rt/photo_scene.js, view and options: of pack(), limits: of createBuild(), ahead: how many meshes are asked for at the same time -> { head, stats }. The lights are still missing then */
  async make({ source, view, options, limits, ahead = 1 }) {
    const mine = ++turn, stale = () => { if (mine !== turn) throw new Error('no longer wanted'); }, times = { read: 0, start: performance.now() }, open = new Set(), cuts = {} /* materials with holes */; last?.free(); last = null;
    const S = { ...source, ahead, mesh: (i, start, count) => ask('mesh', { i, start, count }).then(decode), range: r => ask('range', r).then(decode) }, send = async (i, at, bytes) => { const b = bytes.slice(), p = ask('piece', { i, at, bytes: b }, [b.buffer]); open.add(p); p.then(() => open.delete(p), () => {}); if (open.size > MOST) await Promise.race(open); };
    const b = createBuild({ lib, memory: wasm.memory }, { eye: view.world.slice(12, 15), limits, offices: S.offices.length / 2, app: !!options.app && !!S.table }, send);
    try {
      const g = pack(S, view, { ...options, stream: true }); let r = g.next(), v; while (!r.done) { const q = r.value; v = undefined; if (q?.then) { const t = performance.now(); v = await q; times.read += performance.now() - t; stale(); } else if (q?.rows) { b.rows(q.rows); for (const [k, m] of Object.entries(JSON.parse(q.rows.materials))) if (m.alphaTest > 0) cuts[k] = { set: m.set, atlas: m.atlas, alphaTest: m.alphaTest }; } else if (q?.mesh) { await b.mesh(q.mesh); stale(); } r = g.next(v); }
      const { head } = r.value; b.sets(await ask('sets', { sets: head.sets, materials: JSON.stringify(cuts) })); stale(); await b.end(); await Promise.all(open); stale(); last = b; return { head, stats: { ...b.stats, waited: Math.round(times.read), all: Math.round(performance.now() - times.start), memory: wasm.memory.buffer.byteLength } };
    } catch (e) { b.free(); throw e; }
  },
  /** sky, dimmers and colours of the lamps; without a sky that of the last time stays -> tables for scene.js */
  async light(q) { await last.light(q); return tables(last); },
  async free() { turn++; last?.free(); last = null; },
});
