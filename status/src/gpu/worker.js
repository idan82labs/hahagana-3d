// The path tracer's own thread: graphics card, scene, samples, pictures. The page only sends scenes and cameras and shows the tiles that come back.
//   open({ budget, power }) -> { info, timestamps, room } | null        scene(...) uploads what builder.js has built        light(...) other hour or dimmers
//   start({ view, options }) begins a picture and forgets the last one, stop() ends it          tiles arrive as { op: 'tile', key, spp, i, of, x, y, w, h, bitmap | bytes, row }
// Works in slices of a few milliseconds, one at a time, so that the page always gets the graphics card in between.
import { openDevice, ledger } from './device.js'; import { createScene } from './scene.js'; import { compile, createTracer } from './tracer.js'; import { compileFilm, createFilm } from './film.js'; import { createOutput } from './output.js'; import { serve } from './threads.js';
const SLICE = 8, TILE = 512, MB = 1048576, post = (m, t) => self.postMessage(m, t), clamp = (x, a, b) => Math.min(b, Math.max(a, x));
let D = null, mem = null, kernels = null, filmPipes = null, out = null, scene = null, budget = 600 * MB, T = null, F = null, run = null, work = Promise.resolve(), pool = 65536, ms = 0; // pool: paths in flight, ms: per round of the pool
const drop = () => { F?.dispose(); T?.dispose(); F = T = null; };
/** what a picture of n pixels needs besides the scene: sums, paths, light samples */
const need = (n, slots) => n * 68 + slots * (256 + 96) + 40 * MB;

/** makes room and compiles nothing: everything is there already */
async function prepare(w, h) {
  const n = w * h, free = budget - scene.bytes; let slots = clamp(pool, 16384, 262144); while (slots > 16384 && need(n, slots) > free) slots >>= 1; slots = Math.min(slots, Math.max(4096, 2 ** Math.ceil(Math.log2(n))));
  if (T && T.width === w && T.height === h && T.slots === slots && T.scene === scene) return; drop(); D.device.pushErrorScope('out-of-memory');
  T = createTracer({ device: D.device, mem, kernels, scene, width: w, height: h, slots, timestamps: D.timestamps }); T.scene = scene; F = createFilm({ device: D.device, mem, pipes: filmPipes, tracer: T, uniform: scene.uniform, size: TILE });
  const e = await D.device.popErrorScope(); if (e) { drop(); throw new Error('out of memory: ' + e.message); }
}
/** all tiles of the picture as it stands */
async function picture(r, spp, last) {
  for (let i = 0; i < F.tiles.length && run === r; i++) { const [x, y, w, h] = F.tiles[i], e = D.device.createCommandEncoder(); F.encode(e, i, out.view(), r.options.smooth || {}); const { transfer, ...q } = await out.take(e, w * 2, h * 2); if (run !== r) { q.bitmap?.close(); return; } post({ op: 'tile', key: r.key, spp, i, of: F.tiles.length, x, y, w, h, last, ...q }, transfer); }
}
/** one view, until it is finished or something else begins */
async function trace(r) {
  const { view: v, options: o } = r, n = v.w * v.h, exposure = o.exposure || 1, goals = (o.goals || [8, 16, 32, 64, 128, 256, 512]).filter(g => g < o.spp).concat(o.spp); await prepare(v.w, v.h); if (run !== r) return;
  T.view(v.world, v.proj, v).options({ bounces: 8, roulette: 1, splits: 3, full_nee: 1, flags: 1 | 2 | (o.split ? 4 : 0), log2_spp: Math.ceil(Math.log2(o.spp)), seed: 1, spp: goals[0], limit: 10 / exposure, tries: 1, gain: 2 ** Math.round(Math.log2(exposure)) }).reset();
  let rounds = 1, seen = 0, done = 0, k = 0; const t0 = performance.now(), S = { rounds: 0, gpu: 0, first: 0 };
  while (run === r) {
    const q = await T.slice(rounds); if (run !== r) return; S.rounds += rounds; S.gpu += q.ms; ms = q.ms / rounds; const want = clamp(Math.floor(SLICE / Math.max(ms, .02)), 1, 64); rounds = Math.min(want, rounds * 2);
    done += (q.done - seen) >>> 0; seen = q.done; if (done < n * goals[k]) continue;
    const spp = goals[k++], last = k === goals.length; await picture(r, spp, last); S.first ||= performance.now() - t0; if (run !== r) return; post({ op: 'state', key: r.key, spp, ms: performance.now() - t0, round: ms, slots: T.slots, bytes: mem.bytes, ...S }); if (last) break;
    T.options({ spp: goals[k], limit: (10 + 2 * spp) / exposure }); scene.flush();
  }
  if (run === r) { run = null; pool = ms < 1.5 ? pool * 2 : ms > 6 ? pool / 2 : pool; pool = clamp(pool, 16384, 262144); } // the next view gets a pool that suits this card
}
/** ends what is being traced; the slice under way is waited for */
let turn = 0; const quiet = async () => { const mine = ++turn; run = null; await work.catch(() => {}); return mine === turn; }; // false: something newer has been asked for meanwhile

serve({
  async open({ budget: b, power }) {
    budget = b || budget; D = await openDevice({ power }); if (!D) return null; mem = ledger(D.device); D.lost.then(i => post({ op: 'lost', reason: i.message || i.reason })); let told = 0; D.device.addEventListener('uncapturederror', e => { if (told++ < 3) post({ op: 'trouble', reason: e.error.message.slice(0, 600) }); });
    const t = performance.now(); [kernels, filmPipes] = await Promise.all([compile(D.device), compileFilm(D.device)]); out = createOutput(D.device, mem, TILE * 2); return { info: D.info, timestamps: D.timestamps, room: D.room, features: D.features, compiled: performance.now() - t };
  },
  probe: () => out.probe(), output({ mode }) { out.mode = mode; },
  async scene({ layout, stats, buffers, ...pack }) {
    await quiet(); drop(); scene?.dispose(); scene = null; const before = mem.bytes; D.device.pushErrorScope('out-of-memory');
    const s = await createScene({ device: D.device, mem, layout: kernels.layouts[0], breathe: () => D.device.queue.onSubmittedWorkDone() }, { layout, stats, buffer: i => new Uint8Array(buffers[i]), drop(i) { buffers[i] = null; } }, pack), e = await D.device.popErrorScope(); if (e) { s.dispose(); throw new Error('out of memory: ' + e.message); } s.bytes = mem.bytes - before; scene = s; return { bytes: s.bytes, stats: s.stats };
  },
  async light(o) { await quiet(); await scene.light(o); },
  async start({ key, view, options }) { if (!await quiet()) return; if (!scene) throw new Error('no scene'); const r = run = { key, view, options }; work = trace(r).catch(e => { if (run === r) run = null; post({ op: 'lost', reason: String(e?.stack || e) }); }); },
  async stop() { await quiet(); }, async free() { await quiet(); drop(); scene?.dispose(); scene = null; }, state: () => ({ bytes: mem.bytes, pool, ms }),
});
