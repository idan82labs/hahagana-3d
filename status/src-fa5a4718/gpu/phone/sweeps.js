// The order of the work: sweeps over the picture from top to bottom, each with more paths per pixel than the last, one on the heels of the other. The film holds only a window of rows; this says how far
// paths may begin, which strip is finished, and what may be forgotten. Rows are counted through all sweeps ("endless": sweep x turn + row).
/** counts: paths per pixel of each sweep; tracer: { width, height, rows, turn, bands }, film: { strip, border } */
export function createSweeps({ width, height, rows, turn, bands: ring }, { strip, border }, counts) {
  const tiles = Math.ceil(width / 8), strips = Math.ceil(height / strip), sums = []; counts.reduce((s, n, i) => (sums[i] = s + n), 0);
  /** pixels of band b (eight rows) */ const size = b => width * Math.min(8, Math.max(0, height - (b * 8) % turn));
  let low = 0, next = 0; const total = counts.length * turn / 8; // first row that is still needed, number of the next strip
  return { sums, get done() { return next >= counts.length * strips; }, get sweep() { return Math.min(Math.floor(next / strips), counts.length - 1); }, /** 0..1 of all paths */ get share() { const j = Math.floor(next / strips); return j >= counts.length ? 1 : (sums[j] - counts[j] + counts[j] * (next % strips) / strips) / sums[sums.length - 1]; },
    /** parameters of the tracer: pixels that may begin, paths per pixel and first path of the sweeps under way */
    params() { const j = Math.floor(low / turn), of = i => (i < counts.length ? [counts[i], sums[i] - counts[i]] : [1, 0]), even = j & 1 ? j + 1 : j, odd = j & 1 ? j : j + 1; return { until: Math.min(Math.floor((low + rows) / 8), total) * tiles * 64, sweeps: [...of(even), ...of(odd)] }; },
    /** counters of the bands -> next strip that is finished, or null: { sweep, strip, lift, weight: paths per pixel of this sweep } */
    ready(count) {
      if (next >= counts.length * strips) return null; const j = Math.floor(next / strips), i = next % strips, from = Math.floor(low / 8), to = Math.floor((j * turn + Math.min((i + 1) * strip + border, height) - 1) / 8);
      for (let b = from; b <= to; b++) { let all = size(b); for (let k = b - ring; k >= 0; k -= ring) all += size(k); if (((count[b % ring] - all) | 0) < 0) return null; } return { sweep: j, strip: i, lift: j * turn % rows, paths: counts[j], sum: sums[j] };
    },
    /** that strip has been taken from the film */
    taken() { next++; const j = Math.floor(next / strips), i = next % strips; low = j * turn + Math.max(0, Math.floor((i * strip - border) / 8) * 8); } };
}
/** one sweep of spp paths per pixel, without looking at the time; the window of the film must hold the whole picture (tests, measurements) */
export async function whole({ device, T, scene, spp, most = 1e9, each = 4, tick }) {
  if (T.rows < T.turn) throw new Error('the film is too small for a whole picture'); T.options({ until: T.turn / 8 * Math.ceil(T.width / 8) * 64, sweeps: [spp, 0, spp, 0] }); scene.flush(); let rounds = 0, p; do { const e = device.createCommandEncoder(); T.encode(e, each); device.queue.submit([e.finish()]); rounds += each; p = await T.progress(); if (tick && tick(p, rounds) === false) break; } while (p.done < T.width * T.height * spp && rounds < most); return { rounds, progress: p };
}
/** the picture of that sweep, smoothed, as rgb numbers (top row first) */
export async function picture({ device, T, F, options = {} }) {
  const { width: w, height: h } = T, t = device.createTexture({ size: [w, h], format: 'rgba16float', usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC }), view = t.createView(); for (let i = 0; i < F.strips; i++) { const e = device.createCommandEncoder(); F.encode(e, i, 0, view, 1, options); device.queue.submit([e.finish()]); } const a = await floats({ device, texture: t, width: w, height: h }); t.destroy(); return a;
}
const half = Float32Array.from({ length: 65536 }, (_, h) => { const e = h >> 10 & 31, m = h & 1023; return (h & 32768 ? -1 : 1) * (e === 31 ? (m ? NaN : Infinity) : e ? 2 ** (e - 15) * (1 + m / 1024) : 2 ** -14 * m / 1024); });
/** a texture of half floats -> rgb numbers */
export async function floats({ device, texture, width: w, height: h }) { const row = Math.ceil(w * 8 / 256) * 256, b = device.createBuffer({ size: row * h, usage: GPUBufferUsage.MAP_READ | GPUBufferUsage.COPY_DST }), e = device.createCommandEncoder(); e.copyTextureToBuffer({ texture }, { buffer: b, bytesPerRow: row }, [w, h]); device.queue.submit([e.finish()]); await b.mapAsync(GPUMapMode.READ); const u = new Uint16Array(b.getMappedRange()), a = new Float32Array(w * h * 3); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) for (let k = 0; k < 3; k++) a[(y * w + x) * 3 + k] = half[u[y * row / 2 + x * 4 + k]]; b.destroy(); return a; }
