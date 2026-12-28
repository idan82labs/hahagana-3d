// The path tracer's own thread: graphics card, scene, samples, pictures. The page only sends scenes and cameras and shows the tiles that come back.
//   open({ budget, cells, power, soft: a software device will do }) -> { info, timestamps, room } | null        scene(...) uploads what builder.js has built        light(...) other hour or dimmers
//   start({ key, view, options }) begins a picture (options.slice: ms per slice, less than usual while the page draws every frame) and forgets the last one, stop() ends it          tiles arrive as { op: 'tile', key, spp, i, of, x, y, w, h, bytes, row }
//   unasked: lost (graphics card gone), broken (fault here), slow (options.brake: ms for one pass; { why }), trouble (message of the driver)
// Works in slices of a few milliseconds, one at a time, so that the page always gets the graphics card in between.
import { openDevice, ledger } from './device.js'; import { createScene } from './scene.js'; import { compile, createTracer, createMemory } from './tracer.js'; import { compileFilm, createFilm } from './film.js'; import { createOutput } from './output.js'; import { bench } from './bench.js'; import { serve } from './threads.js';
const BRIGHT = 80; // brightness (1 = white) up to which a single path counts while there are few of them. Sunlit floors that a path meets by chance reach 40: cut at 10, the lobby loses a fifth of its light
const SLICE = 8, TILE = 512, FIRST = 800, MOST = 120000, LATE = 400, LONG = 25000, MB = 1048576, /* ms: one slice, until the first picture, for one view in total; too slow: a slice, a picture of 32 paths per pixel */ SLOTS = [16384, 262144], post = (m, t) => self.postMessage(m, t), clamp = (x, a, b) => Math.min(b, Math.max(a, x));
let D = null, mem = null, kernels = null, filmPipes = null, out = null, scene = null, budget = 600 * MB, M = null, T = null, F = null, run = null, work = Promise.resolve(), pool = 65536, pace = 0; // M: memory of light, T: tracer, F: film, pool: paths in flight, pace: ms that one path needs for one round
const drop = () => { F?.dispose(); T?.dispose(); F = T = null; };
/** what a picture of n pixels needs besides the scene: sums, paths, light samples, denoiser */
const need = (n, slots) => n * 64 + slots * (256 + 96) + 34 * MB, distance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

async function prepare(w, h) {
  const n = w * h, free = budget - scene.bytes - M.buffer.size; let slots = clamp(pool, ...SLOTS); while (slots > SLOTS[0] && need(n, slots) > free) slots >>= 1; slots = Math.min(slots, Math.max(4096, 2 ** Math.ceil(Math.log2(n))));
  if (T && T.width === w && T.height === h && T.slots === slots) return; drop(); D.device.pushErrorScope('out-of-memory');
  T = createTracer({ device: D.device, mem, kernels, scene, width: w, height: h, slots, timestamps: D.timestamps, memory: M }); F = createFilm({ device: D.device, mem, pipes: filmPipes, tracer: T, uniform: scene.uniform, size: TILE });
  const e = await D.device.popErrorScope(); if (e) { drop(); throw new Error('out of memory: ' + e.message); }
}
/** all tiles of the picture as it stands */
async function picture(r, spp, last) {
  for (let i = 0; i < F.tiles.length && run === r; i++) { const [x, y, w, h] = F.tiles[i], e = D.device.createCommandEncoder(); F.encode(e, i, out.view, r.options.smooth || {}); const { transfer, ...q } = await out.take(e, w * 2, h * 2); if (run !== r) return; post({ op: 'tile', key: r.key, spp, i, of: F.tiles.length, x, y, w, h, last, ...q }, transfer); }
}
/** one view, until it is finished or something else begins */
async function trace(r) {
  const { view: v, options: o } = r, n = v.w * v.h, eye = v.world.slice(12, 15), exposure = o.exposure || 1; await prepare(v.w, v.h); if (run !== r) return;
  const flags = 1 | 2 | (o.split ? 4 : 0); T.view(v.world, v.proj, v).options({ bounces: 8, roulette: 1, splits: 3, full_nee: 1, flags: flags | 128, log2_spp: Math.ceil(Math.log2(o.spp)), seed: 1, spp: 2, limit: BRIGHT / exposure, tries: 1, gain: 2 ** Math.round(Math.log2(exposure)), learn: 0, after: 1, pull: 1, ...o.pull });
  if (M.cells && (M.stale || distance(M.mid, eye) > 10 || Math.abs(Math.log2(M.exposure / exposure)) > 5)) { T.forget({ mid: eye, unit: 10 / exposure / 8192 }); Object.assign(M, { stale: false, mid: eye, exposure, visits: 0 }); } T.reset();
  let rounds = 1, seen = 0, done = 0, knew = 0, goal = 0, told = performance.now(); const t0 = performance.now(), S = { rounds: 0, gpu: 0, first: 0, learned: 0, best: 1e9, late: 0 }, enough = M.cells * 4;
  while (run === r) {
    const alone = M.cells > 0 && M.visits < enough && S.learned < 400; if (!goal && !alone && pace) T.options({ spp: goal = Math.min(o.spp, o.first || clamp(2 ** Math.floor(Math.log2(FIRST / (2.5 * pace * n))), 4, 16)) }); /* a path takes 2.5 rounds on average */ T.options({ learn: !M.cells ? 0 : alone ? 256 : 40, least: clamp(M.age / 16, 4, 32) }); scene.flush(); // the memory of light learns alone first, but not for long
    const q = await T.slice(rounds), ms = q.ms / rounds; pace = pace ? pace * .8 + .2 * ms / T.slots : ms / T.slots; if (run !== r) return; S.rounds += rounds; S.gpu += q.ms; if (alone) S.learned += q.ms;
    if (S.rounds > 8) { S.best = Math.min(S.best, ms); if (q.ms > LATE) S.late++; } // the first rounds have little to do, or shaders are still being translated
    if (o.brake && S.rounds > 24) { // a slow card: fewer paths at once, and if that does not help the real-time picture stays
      const clean = 80 * n * S.best / T.slots, why = S.best > o.brake ? `${S.best.toFixed(0)} ms for one pass` : clean > LONG ? `${(clean / 1000).toFixed(0)} s for a clean picture` : S.late > 3 ? 'the graphics card is busy' : '';
      if (why && S.best > o.brake && T.slots > SLOTS[0]) { pool = Math.max(SLOTS[0], T.slots >> 2); pace = 0; return trace(r); } if (why) { run = null; post({ op: 'slow', why }); return; }
    }
    rounds = Math.min(clamp(Math.floor((o.slice || SLICE) / Math.max(ms, .02)), 1, 64), rounds * 2); M.visits += (q.learned - knew) >>> 0; knew = q.learned; done += (q.done - seen) >>> 0; seen = q.done; if (performance.now() - told > 2000) { told = performance.now(); post({ op: 'state', key: r.key, share: goal ? Math.min(done / (n * goal), 1) : 0, ms: told - t0, round: ms, slots: T.slots, bytes: mem.bytes, visits: M.visits, ...S }); } if (!goal || done < n * goal) continue;
    const spp = goal, last = spp >= o.spp || S.gpu * 2 > (o.most || MOST); await picture(r, spp, last); S.first ||= performance.now() - t0; if (run !== r) return; post({ op: 'state', key: r.key, spp, ms: performance.now() - t0, round: ms, slots: T.slots, bytes: mem.bytes, visits: M.visits, lost: q.lost, ...S }); if (last) break;
    T.resume(spp).options({ spp: goal = Math.min(o.spp, spp * 2), limit: (BRIGHT + 2 * spp) / exposure, after: spp < 32 ? 1 : 2, flags: spp < 8 ? flags | 128 : flags }); /* later on the memory of light only stands for what comes after the second surface */
  }
  if (run === r) { const ms = S.gpu / S.rounds; run = null; pool = clamp(ms < 2 ? pool * 2 : ms > 6 ? pool / 2 : pool, ...SLOTS); } // the next view gets a pool that suits this card
}
/** speed of this card on the scene that is there: rays, passes, and how long pictures of this size take */
async function measure({ view: v, exposure = 1 }) {
  await prepare(v.w, v.h); T.view(v.world, v.proj, v).options({ bounces: 8, roulette: 1, splits: 3, full_nee: 1, flags: 7, log2_spp: 10, seed: 1, limit: BRIGHT / exposure, tries: 1, gain: 1 }); const L = D.device.limits, speed = await bench({ device: D.device, T, timestamps: D.timestamps }); M.stale = true;
  return { adapter: D.info, limits: { buffer: L.maxBufferSize, binding: L.maxStorageBufferBindingSize, storageBuffers: L.maxStorageBuffersPerShaderStage }, features: D.features, scene: scene.stats, bytes: mem.bytes, picture: [v.w, v.h], ...speed };
}
/** ends what is being traced; the slice under way is waited for. false: something newer has been asked for meanwhile */
let turn = 0; const quiet = async () => { const mine = ++turn; run = null; await work.catch(() => {}); return mine === turn; };
const memory = cells => { M?.dispose(); M = Object.assign(createMemory({ device: D.device, mem, cells, locks: 1 << 20 }), { stale: true, mid: [0, 0, 0], exposure: 1, visits: 0 }); };

serve({
  async open({ budget: b, cells = 1 << 20, power, min, soft = true }) {
    budget = b || budget; D = await openDevice({ power, min }); if (!D) return null; if (D.info.soft && !soft) { const { info, device } = D; D = null; device.destroy(); return { info }; } mem = ledger(D.device); D.lost.then(i => post({ op: 'lost', reason: i.message || i.reason })); let told = 0; D.device.addEventListener('uncapturederror', e => { if (told++ < 3) post({ op: 'trouble', reason: e.error.message.slice(0, 600) }); });
    const t = performance.now(); [kernels, filmPipes] = await Promise.all([compile(D.device), compileFilm(D.device)]); memory(cells); out = createOutput(D.device, mem, TILE * 2); return { info: D.info, timestamps: D.timestamps, room: D.room, features: D.features, compiled: performance.now() - t };
  },
  async scene({ layout, stats, buffers, ...pack }) {
    await quiet(); drop(); scene?.dispose(); scene = null; M.stale = true; const before = mem.bytes; D.device.pushErrorScope('out-of-memory');
    const s = await createScene({ device: D.device, mem, layout: kernels.layouts[0], breathe: () => D.device.queue.onSubmittedWorkDone() }, { layout, stats, buffer: i => new Uint8Array(buffers[i]), drop(i) { buffers[i] = null; } }, pack), e = await D.device.popErrorScope(); if (e) { s.dispose(); throw new Error('out of memory: ' + e.message); } s.bytes = mem.bytes - before; scene = s; return { bytes: s.bytes, fixed: M.buffer.size + need(0, 65536), stats: s.stats };
  },
  async light(o) { await quiet(); await scene.light(o); M.stale = true; },
  async start({ key, view, options }) { if (!await quiet()) return; if (!scene) throw new Error('no scene'); const r = run = { key, view, options }; work = trace(r).catch(e => { if (run === r) run = null; post({ op: 'broken', reason: String(e?.stack || e) }); }); },
  async benchmark(o) { await quiet(); if (!scene) throw new Error('no scene'); return measure(o); }, async stop() { await quiet(); }, async free() { await quiet(); drop(); scene?.dispose(); scene = null; }, state: async () => ({ bytes: mem.bytes, pool, visits: M.visits, busy: !!run, ...(T && await T.progress()) }),
});
