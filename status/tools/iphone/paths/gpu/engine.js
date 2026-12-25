// From the scene on the graphics card to the finished picture: one view at a time, in slices of a few milliseconds, sweep after sweep over the picture. The same for the thread on a computer (worker.js) and for the page itself on a phone.
//   use(scene)   start(view, options) -> run { texture, … }   await slice(ms) sends one slice off and waits for it -> run or null (stopped)   stop()
// The picture is a texture of half floats in kilonits (a: share of what lies behind everything). Every sweep over it has more paths than the last; a strip of it is smoothed as soon as its rows are finished and sinks in with
// the weight of its paths. So the film needs only a window of rows, and nothing waits for anything.
import { createTracer, createMemory } from './tracer.js'; import { createFilm } from './film.js'; import { createSweeps } from './sweeps.js';
const BRIGHT = 80; // brightness (1 = white) up to which a single path counts while there are few of them. Sunlit floors that a path meets by chance reach 40: cut at 10, the lobby loses a fifth of its light
const ALONE = 400, KEEP_SKY = 4, EARLY = 128, clamp = (x, a, b) => Math.min(b, Math.max(a, x)), distance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]); // ALONE: ms during which the memory of light learns before the first picture
/** weight of a sweep: the smoothed picture of twice as many paths is more than twice as good, because it is less smoothed */
const weight = n => n ** 1.5;
/** cells: patches of the memory of light, rows: window of the film, strip: rows that are finished together, steps: of the smoothing, up: pictures with the bottom row first */
export function createEngine({ device, mem, kernels, pipes, cells = 1 << 18, slots = 65536, rows = 256, strip = 64, steps = 4, up = false }) {
  const M = Object.assign(createMemory({ device, mem, cells, slots }), { stale: true, mid: [0, 0, 0], exposure: 1, visits: 0 }), ring = []; let scene = null, T = null, F = null, R = null, target = null, pace = 0;
  const drop = () => { F?.dispose(); T?.dispose(); mem.drop(target); F = T = target = null; };
  function prepare(w, h) {
    if (T && T.width === w && T.height === h) return; drop(); const TU = GPUTextureUsage; T = createTracer({ device, mem, kernels, scene, width: w, height: h, slots, rows, memory: M }); F = createFilm({ device, mem, pipes, tracer: T, uniform: scene.uniform, strip, steps });
    target = mem.texture({ label: 'picture', size: [w, h], format: 'rgba16float', usage: TU.RENDER_ATTACHMENT | TU.TEXTURE_BINDING | TU.COPY_SRC }, w * h * 8);
  }
  /** counters of the last slice; the buffers go round */
  async function ask(enc) { const b = ring.pop() || mem.buffer(T.counterBytes, GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST, 'counters'); enc.copyBufferToBuffer(M.buffer, 0, b, 0, T.counterBytes); device.queue.submit([enc.finish()]); await b.mapAsync(GPUMapMode.READ); const c = T.counters(new Uint32Array(b.getMappedRange().slice(0))); b.unmap(); ring.push(b); return c; }
  const self = { memory: M, get run() { return R; }, get tracer() { return T; }, get film() { return F; }, get texture() { return target; },
    use(s) { self.stop(); drop(); scene = s; M.stale = true; }, /** lamps or sun are others now */ relit() { M.stale = true; },
    /** view: { world, proj, w, h, aperture, focus }; counts: paths per pixel of every sweep, pull: view outside held back (path.wgsl.js), split: the sky behind everything stays as it is drawn */
    start(view, { counts = [2, 4, 8, 16, 32], exposure = 1, pull, split = false, smooth = {}, target: other } = {}) {
      prepare(view.w, view.h); const total = counts.reduce((a, b) => a + b, 0), eye = Array.from(view.world).slice(12, 15); T.view(view.world, view.proj, view).options({ bounces: 8, roulette: 1, splits: 2, full_nee: 1, log2_spp: Math.ceil(Math.log2(total)), seed: 1, tries: 1, gain: 2 ** Math.round(Math.log2(exposure)), pull: 1, ...pull });
      if (M.cells && (M.stale || distance(M.mid, eye) > 10 || Math.abs(Math.log2(M.exposure / exposure)) > 5)) { T.forget({ mid: eye, unit: 10 / exposure / 8192 }); Object.assign(M, { stale: false, mid: eye, exposure, visits: 0 }); } T.reset();
      return R = { view, counts, exposure, split, smooth, sweeps: createSweeps(T, F, counts), texture: other || target, picture: (other || target).createView(), t: performance.now(), learned: 0, knew: 0, rounds: 0, slices: 0, gpu: 0, ms: 0, paths: 0, strips: 0, /** sweeps that are in the picture as a whole */ ready: 0, done: false, last: null };
    },
    /** one slice of about so many milliseconds */
    async slice(ms = 5, most = 64) {
      const r = R; if (!r || r.done) return null; const alone = M.cells > 0 && M.visits < M.cells * 4 && r.learned < ALONE, W = r.sweeps, j = W.sweep, before = W.sums[j] - r.counts[j], e = r.exposure; // the memory of light learns alone first, but not for long
      T.options({ ...W.params(), learn: !M.cells ? 0 : alone ? 256 : 40, least: clamp(M.age / 16, 4, 32), limit: (BRIGHT + (before ? 2 * before : 0)) / e, after: before < 32 ? 1 : 2, flags: 1 | 2 | (r.split ? KEEP_SKY : 0) | (before < 8 ? EARLY : 0) }); scene.flush(); // later on the memory of light only stands for what comes after the second surface
      const n = clamp(Math.floor(ms / Math.max(pace, .02)), 1, Math.min(most, r.slices < 4 ? 1 : 64)), enc = device.createCommandEncoder(), t = performance.now(); T.encode(enc, n); const c = await ask(enc), took = performance.now() - t; if (R !== r) return null;
      pace = pace ? pace * .8 + .2 * took / n : took / n; r.rounds += n; r.slices++; r.gpu += took; r.ms = took / n; if (alone) r.learned += took; M.visits += (c.learned - r.knew) >>> 0; r.knew = c.learned; r.paths = c.done; r.last = c;
      for (let q; (q = W.ready(c.bands)) && !alone;) { const enc = device.createCommandEncoder(), all = r.counts.slice(0, q.sweep + 1).reduce((s, n) => s + weight(n), 0); F.encode(enc, q.strip, q.lift, r.picture, weight(q.paths) / all, { up, ...r.smooth }); device.queue.submit([enc.finish()]); W.taken(); r.strips++; if (q.strip === F.strips - 1) { r.ready = q.sweep + 1; r.first ||= performance.now() - r.t; } }
      r.done = W.done; return r;
    },
    stop() { R = null; }, dispose() { self.stop(); drop(); M.dispose(); ring.forEach(b => mem.drop(b)); } };
  return self;
}
