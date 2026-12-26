// From the scene on the graphics card to the finished picture: one view at a time, in slices of a few milliseconds, sweep after sweep over the picture. The same for the thread on a computer (worker.js) and for the page itself on a phone.
//   use(scene)   start(view, options) -> run { texture, … }   await slice(ms) sends off work for about so many milliseconds; two such slices are under way at a time, so the card never waits   -> run or null (stopped)   stop()
// The picture is a texture of half floats in kilonits (a: share of what lies behind everything). Every sweep over it has more paths than the last; a strip of it is smoothed as soon as its rows are finished and sinks in with
// the weight of its paths. So the film needs only a window of rows, and nothing waits for anything.
import { createTracer, createMemory } from './tracer.js'; import { createFilm } from './film.js'; import { createSweeps } from './sweeps.js'; import { reach } from './wgsl/denoise.wgsl.js';
const BRIGHT = 80; // brightness (1 = white) up to which a single path counts while there are few of them. Sunlit floors that a path meets by chance reach 40: cut at 10, the lobby loses a fifth of its light
const ALONE = 400, UNDER_WAY = 2, KEEP_SKY = 4, EARLY = 128, clamp = (x, a, b) => Math.min(b, Math.max(a, x)), distance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]); // ALONE: ms during which the memory of light learns before the first picture
/** weight of a sweep: the smoothed picture of twice as many paths is more than twice as good, because it is less smoothed */
const weight = n => n ** 1.5;
/** cells: patches of the memory of light, rows: window of the film, strip: rows that are finished together, steps: of the smoothing, up: pictures with the bottom row first */
export function createEngine({ device, mem, kernels, pipes, cells = 1 << 18, slots = 65536, rows = 256, strip = 64, steps = 4, up = false }) {
  const M = Object.assign(createMemory({ device, mem, cells, slots }), { stale: true, mid: [0, 0, 0], exposure: 1, visits: 0 }), ring = [], sent = []; let scene = null, T = null, F = null, R = null, target = null, pace = 0, stripMs = 5 /* a guess that keeps the first slices short */, ended = 0; rows = Math.max(rows, Math.ceil((strip + 2 * reach(steps) + 8) / 64) * 64); // a smaller window would wait for itself: a strip needs the rows around it
  const drop = () => { F?.dispose(); T?.dispose(); mem.drop(target); F = T = target = null; };
  function prepare(w, h) {
    if (T && T.width === w && T.height === h) return; drop(); const TU = GPUTextureUsage; T = createTracer({ device, mem, kernels, scene, width: w, height: h, slots, rows, memory: M }); F = createFilm({ device, mem, pipes, tracer: T, uniform: scene.uniform, strip, steps });
    target = mem.texture({ label: 'picture', size: [w, h], format: 'rgba16float', usage: TU.RENDER_ATTACHMENT | TU.TEXTURE_BINDING | TU.COPY_SRC }, w * h * 8);
  }
  const self = { memory: M, get run() { return R; }, get tracer() { return T; }, get film() { return F; }, get texture() { return target; },
    use(s) { self.stop(); drop(); scene = s; M.stale = true; }, /** lamps or sun are others now */ relit() { M.stale = true; },
    /** view: { world, proj, w, h, aperture, focus }; counts: paths per pixel of every sweep, pull: view outside held back (path.wgsl.js), split: the sky behind everything stays as it is drawn */
    start(view, { counts = [2, 4, 8, 16, 32], exposure = 1, pull, split = false, smooth = {}, target: other } = {}) {
      prepare(view.w, view.h); const total = counts.reduce((a, b) => a + b, 0), eye = Array.from(view.world).slice(12, 15); T.view(view.world, view.proj, view).options({ bounces: 8, roulette: 1, splits: 2, full_nee: 1, log2_spp: Math.ceil(Math.log2(total)), seed: 1, tries: 1, gain: 2 ** Math.round(Math.log2(exposure)), pull: 1, ...pull });
      if (M.cells && (M.stale || distance(M.mid, eye) > 10 || Math.abs(Math.log2(M.exposure / exposure)) > 5)) { T.forget({ mid: eye, unit: 10 / exposure / 8192 }); Object.assign(M, { stale: false, mid: eye, exposure, visits: 0 }); } T.reset();
      return R = { view, counts, exposure, split, smooth, sweeps: createSweeps(T, F, counts), texture: other || target, picture: (other || target).createView(), t: performance.now(), learned: 0, knew: 0, rounds: 0, slices: 0, gpu: 0, ms: 0, longest: 0, /** the five slowest slices: ms, number, rounds, strips */ slow: [], paths: 0, strips: 0, /** sweeps that are in the picture as a whole */ ready: 0, done: false, last: null };
    },
    /** one step after the other: everything is there for pictures of this size, and every kernel has been used once, so that no slice has to wait for a compiler */
    *warm(w, h) { prepare(w, h); yield 'memory'; yield* T.warm(); const e = device.createCommandEncoder({ label: 'first use' }); F.encode(e, 0, 0, target.createView(), 0, { up }); device.queue.submit([e.finish()]); yield 'smoothing'; },
    /** slices that are under way */ get busy() { return sent.length; },
    /** encodes and sends work for about so many milliseconds: strips of the picture that are finished, then rounds. Returns at once; the promise is fulfilled when the card has done it */
    send(ms = 12, most = 64) {
      const r = R; if (!r || r.done) return null; const W = r.sweeps, enc = device.createCommandEncoder(), b = ring.pop() || mem.buffer(T.counterBytes, GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST, 'counters'); let strips = 0;
      for (let q; r.last && (!strips || (strips + 1) * stripMs < ms * .7) && (q = W.ready(r.last.bands));) { const all = r.counts.slice(0, q.sweep + 1).reduce((s, n) => s + weight(n), 0); const e = device.createCommandEncoder({ label: 'strip' }); F.encode(e, q.strip, q.lift, r.picture, weight(q.paths) / all, { up, ...r.smooth }); device.queue.submit([e.finish()]); W.taken(); strips++; r.strips++; if (q.strip === F.strips - 1) { r.ready = q.sweep + 1; r.first ||= performance.now() - r.t; } }
      const alone = M.cells > 0 && M.visits < M.cells * 4 && r.learned < ALONE, j = W.sweep, before = W.sums[j] - r.counts[j], e = r.exposure, left = ms - strips * stripMs, n = W.done ? 0 : clamp(Math.floor(left / Math.max(pace, .02)), 1, Math.min(most, r.slices < 4 ? 1 : 64)); // the memory of light learns alone first, but not for long
      if (n) { T.options({ ...W.params(), learn: !M.cells ? 0 : alone ? 256 : 40, least: clamp(M.age / 16, 4, 32), limit: (BRIGHT + (before ? 2 * before : 0)) / e, after: before < 32 ? 1 : 2, flags: 1 | 2 | (r.split ? KEEP_SKY : 0) | (before < 8 ? EARLY : 0) }); scene.flush(); T.encode(enc, n); } // later on the memory of light only stands for what comes after the second surface
      enc.copyBufferToBuffer(M.buffer, 0, b, 0, T.counterBytes); device.queue.submit([enc.finish()]); const at = r.slices; r.rounds += n; r.slices++; r.done = W.done; const from = performance.now(), S = T, p = b.mapAsync(GPUMapMode.READ).then(() => {
        const c = S.counters(new Uint32Array(b.getMappedRange().slice(0))), now = performance.now(), took = now - Math.max(from, ended); b.unmap(); ring.push(b); sent.splice(sent.indexOf(p), 1); ended = now; if (R !== r) return null; // time of this slice: since the one before it was done
        if (n && !strips) pace = pace ? pace * .8 + .2 * took / n : took / n; else if (strips) stripMs = clamp(stripMs * .8 + .2 * (took - n * pace) / strips, .05, ms); r.gpu += took; r.longest = Math.max(r.longest, took); if (r.slow.length < 5 || took > r.slow[4][0]) r.slow = [...r.slow, [+took.toFixed(1), at, n, strips]].sort((a, b) => b[0] - a[0]).slice(0, 5); r.ms = pace; if (alone) r.learned += took; M.visits += (c.learned - r.knew) >>> 0; r.knew = c.learned; r.paths = c.done; r.last = c; return r;
      }).catch(() => null); sent.push(p); return p;
    },
    /** sends a slice as soon as fewer than two are under way -> the run, null: stopped or finished */
    async slice(ms, most) { while (sent.length >= UNDER_WAY) await sent[0]; const r = R; if (!r || r.done) return null; self.send(ms, most); return r; },
    /** waits for everything that has been sent */ async rest() { while (sent.length) await sent[0]; return R; },
    stop() { R = null; }, dispose() { self.stop(); drop(); M.dispose(); ring.forEach(b => mem.drop(b)); } };
  return self;
}
