// The samples of a photo: shares them between the workers, adds up what comes back, gives noisy parts more, asks for denoised blocks to show.
//   createPool(n)          workers with the path tracer (photo_worker.js), falls back to workers made from source text and finally to this thread
//   createFilm(options)    one picture: feed(worker), stop() (finish with what is there), cancel(), done (promise), progress
// Knows neither three.js nor the page; test/photo.mjs runs it in node.
const WORKER = new URL('./photo_worker.js', import.meta.url), PARTS = [new URL('../../assets/rt-a1c738ce/rt_photo.js', import.meta.url)], WASM = new URL('../../assets/rt-a1c738ce/rt_photo_bg.wasm', import.meta.url); // written out: tools/release.mjs looks for these
export const LANES = 19;

function spawn(url) {
  return new Promise((ok, no) => {
    let w; try { w = new Worker(url, { type: 'module', name: 'photo' }); } catch (e) { return no(e); }
    const t = setTimeout(() => fail(new Error('worker does not answer')), 20000), fail = e => { clearTimeout(t); w.terminate(); no(e); };
    w.onerror = e => fail(new Error(e.message || 'worker failed')); w.onmessage = () => { clearTimeout(t); ok(w); }; w.postMessage({ op: 'hello' });
  });
}
let blobUrl = null; async function fromText() {
  const text = f => fetch(f).then(r => { if (!r.ok) throw new Error(r.status + ' ' + f); return r.text(); }), blob = s => URL.createObjectURL(new Blob([s], { type: 'text/javascript' }));
  blobUrl ??= Promise.all([WORKER, ...PARTS].map(text)).then(([main, ...parts]) => blob(parts.reduce((s, p, i) => s.replace(new RegExp(`(['"])[^'"]*/${PARTS[i].pathname.split('/').pop().replace('.', '\\.')}\\1`), `'${blob(p)}'`), main))).catch(e => { blobUrl = null; throw e; }); return spawn(await blobUrl);
}
let compiled = null; const code = () => (compiled ??= fetch(WASM).then(r => { if (!r.ok) throw new Error(`${r.status} ${WASM.pathname}`); return r.arrayBuffer(); }).then(b => WebAssembly.compile(b)).catch(e => { compiled = null; throw e; }));

/** only: 'worker' | 'blob' | 'main' for checks */
export async function createPool(n, { only } = {}) {
  const module = await code(), makes = { worker: () => spawn(WORKER), blob: fromText }; let first = null, mode = 'main'; for (const k of ['worker', 'blob']) if (!only || only === k) try { first = await makes[k](); mode = k; break; } catch { /* next */ }
  if (!first) { const { OPS } = await import('./photo_worker.js'); let chain = Promise.resolve(); await OPS.init({ module }); return { mode, workers: [{ open: 0, call: (op, data = {}) => (chain = chain.catch(() => {}).then(async () => { await new Promise(r => setTimeout(r)); return OPS[op](data); })), dispose() { OPS.free(); } }] }; }
  const wrap = w => { const open = new Map(); let seq = 0; const self = { open: 0, dead: false, call: (op, data = {}, transfer = []) => new Promise((ok, no) => { if (self.dead) return no(new Error('worker is gone')); open.set(++seq, [ok, no]); w.postMessage({ op, id: seq, ...data }, transfer); }), dispose() { self.dead = true; w.terminate(); for (const p of open.values()) p[1](new Error('worker is gone')); open.clear(); } };
    w.onmessage = ({ data: m }) => { const p = open.get(m.id); if (!p) return; open.delete(m.id); if (m.error) p[1](new Error(m.error)); else p[0](m.out); }; w.onerror = e => { self.reason = e.message || 'worker failed'; self.dispose(); }; return self; };
  const rest = await Promise.allSettled(Array.from({ length: n - 1 }, () => makes[mode]())), workers = [first, ...rest.flatMap(r => (r.status === 'fulfilled' ? [r.value] : []))].map(wrap); await Promise.all(workers.map(w => w.call('init', { module }))); return { mode, workers };
}

/**
 * w, h: size; spp: samples per pixel on average; exposure: factor to the display (errors count as they are seen); div, start: resolution divisor and samples of the first picture
 * low(data, w, h), block(x, y, w, h, data): 8 numbers per pixel (Tracer.finish) to show
 */
export function createFilm({ w, h, spp, exposure = 1, div = 4, start = 4, tile = 64, block = 128, margin = 16, low, show, log = () => {} }) {
  const film = new Float32Array(w * h * LANES), lw = Math.ceil(w / div), lh = Math.ceil(h / div); let lowFilm = new Float32Array(lw * lh * LANES);
  const middle = (a, W, H, S) => a.sort((p, q) => Math.hypot((p.x + S / 2 - W / 2) / W, (p.y + S / 2 - H / 2) / H) - Math.hypot((q.x + S / 2 - W / 2) / W, (q.y + S / 2 - H / 2) / H)), grid = (W, H, S) => { const a = []; for (let y = 0; y < H; y += S) for (let x = 0; x < W; x += S) a.push({ x, y, w: Math.min(S, W - x), h: Math.min(S, H - y), n: 0, asked: 0, goal: 0 }); return middle(a, W, H, S); };
  const tiles = grid(w, h, tile), lowTiles = grid(lw, lh, tile), blocks = grid(w, h, block), steps = [4, 16, 64, 256, 1024, 4096].filter(n => n < spp * .8).concat(spp), log2 = Math.ceil(Math.log2(Math.max(spp, 4)) + 2);
  const CHEAP = { radius: 5, passes: 1 }, FULL = { radius: 7, passes: 2 }, cost = { low: 3, cheap: 3, full: 11 }, pixels = w * h, total = pixels * (spp + cost.full + cost.cheap * (steps.length - 1)) + lw * lh * (start + cost.low); let spent = 0;
  const queue = []; let phase = 0, waiting = 0, ended = false, stopping = false, samples = 0, step = -1, shown = 0; const workers = new Set(); let ok, no; const done = new Promise((a, b) => { ok = a; no = b; });
  const add = (to, W, t, x, data) => { for (let j = 0; j < t.h; j++) { let d = ((x.y + j) * W + x.x) * LANES, s = j * t.w * LANES; for (const e = s + t.w * LANES; s < e;) to[d++] += data[s++]; } };
  const cut = (from, W, H, b, m) => { const x = Math.max(b.x - m, 0), y = Math.max(b.y - m, 0), bw = Math.min(b.x + b.w + m, W) - x, bh = Math.min(b.y + b.h + m, H) - y, out = new Float32Array(bw * bh * LANES); for (let j = 0; j < bh; j++) out.set(from.subarray(((y + j) * W + x) * LANES, ((y + j) * W + x + bw) * LANES), j * bw * LANES); return { x, y, w: bw, h: bh, film: out, crop: [b.x - x, b.y - y, b.x - x + b.w, b.y - y + b.h] }; };

  /** relative variance of one sample in a tile, as the display shows it */
  function noise(t) {
    const eps = .03 / exposure, burnt = 3 / exposure; let sum = 0; for (let j = 0; j < t.h; j++) for (let i = 0, k = ((t.y + j) * w + t.x) * LANES; i < t.w; i++, k += LANES) { const n = film[k + 3]; if (n < 2) continue; const L = (.2126 * film[k] + .7152 * film[k + 1] + .0722 * film[k + 2]) / n, v = Math.max(film[k + 7] / n - L * L, 0) * n / (n - 1), d = L + eps; sum += Math.min(v / (d * d), 25) / (1 + (L / burnt) ** 2); } return sum / (t.w * t.h) + 1e-4;
  }
  /** goals of the next round: the same number of samples in total, shared out by noise */
  function plan(N) {
    if (N <= 16 || stopping) { for (const t of tiles) t.goal = Math.max(N, t.n); return; } const v = tiles.map(t => noise(t) ** .75); let k = 1; const goal = (t, i) => Math.min(N * 4, Math.max(t.n, N / 4, k * v[i])), budget = N * pixels; let lo = 0, hi = 1; const sum = () => tiles.reduce((s, t, i) => s + goal(t, i) * t.w * t.h, 0);
    for (k = hi; sum() < budget && hi < 1e12; k = hi) hi *= 2; for (let r = 0; r < 40; r++) { k = (lo + hi) / 2; if (sum() > budget) hi = k; else lo = k; } tiles.forEach((t, i) => { t.goal = Math.round(goal(t, i)); });
  }
  function sampleTasks(N) { plan(N); const list = []; let top = 0; for (const t of tiles) top = Math.max(top, t.goal - t.n); const size = Math.max(1, Math.min(16, Math.round(top / 4))); for (let a = 0; a < top; a += size) for (const t of tiles) { const n = Math.min(size, t.goal - t.n - a); if (n > 0) list.push({ kind: 'tile', t, count: n }); } return list; }
  const finishTasks = o => blocks.map(b => ({ kind: 'finish', b, o }));

  function advance() { // called when nothing of the current phase is left
    if (ended) return; phase++;
    if (phase === 1) { queue.push(...lowTiles.map(t => ({ kind: 'low', t, count: start }))); log('low'); }
    else if (phase === 2) queue.push(...lowTiles.map(b => ({ kind: 'lowfinish', b })));
    else { if (phase === 3) { low?.(lowOut, lw, lh); lowFilm = lowOut = null; shown = 1; self.first = true; } const k = phase - 3, last = stopping ? (self.last ??= k) : steps.length * 2 - 1; // sampling and showing take turns
      if (stopping && self.closing) { ended = true; self.progress.f = 1; ok(self); return; }
      if (stopping) { self.closing = true; queue.push(...finishTasks(FULL)); }
      else if (k > last) { ended = true; self.progress.f = 1; ok(self); return; }
      else if (k % 2 === 0) { step = k / 2; queue.push(...sampleTasks(steps[step])); log(`to ${steps[step]} spp`); }
      else queue.push(...finishTasks(step === steps.length - 1 ? FULL : CHEAP)); }
    for (const q of workers) feed(q);
  }
  let lowOut = new Float32Array(lw * lh * 8);
  const put = (to, W, b, data) => { for (let j = 0; j < b.h; j++) to.set(data.subarray(j * b.w * 8, (j + 1) * b.w * 8), ((b.y + j) * W + b.x) * 8); };
  async function run(q, k) {
    let out; if (k.kind === 'tile' || k.kind === 'low') { const t = k.t, d = k.kind === 'low' ? div : 1; if (k.first === undefined) { k.first = t.asked; t.asked += k.count; } out = await q.call('tile', { x0: t.x, y0: t.y, x1: t.x + t.w, y1: t.y + t.h, div: d, first: k.first, count: k.count, log2: d > 1 ? 2 : log2 }); if (ended) return;
      add(d > 1 ? lowFilm : film, d > 1 ? lw : w, t, t, out); t.n += k.count; spent += t.w * t.h * k.count; if (d === 1) samples += t.w * t.h * k.count; }
    else { const isLow = k.kind === 'lowfinish', c = cut(isLow ? lowFilm : film, isLow ? lw : w, isLow ? lh : h, k.b, margin), o = isLow ? { radius: 5, passes: 1 } : k.o; out = await q.call('finish', { x: c.x, y: c.y, w: c.w, h: c.h, div: isLow ? div : 1, film: c.film, crop: c.crop, ...o }, [c.film.buffer]); if (ended) return;
      if (isLow) { put(lowOut, lw, k.b, out); spent += k.b.w * k.b.h * cost.low; } else { show(k.b.x, k.b.y, k.b.w, k.b.h, out); spent += k.b.w * k.b.h * (o === FULL ? cost.full : cost.cheap); } }
  }
  function feed(q) {
    if (!workers.has(q)) { workers.add(q); if (!phase) { advance(); return; } }
    while (!ended && !q.dead && q.open < 2 && queue.length) {
      const k = queue.shift(); q.open++; waiting++; run(q, k).catch(e => { if (ended) return; workers.delete(q); self.lost = String(e?.message || e); q.dispose?.(); queue.unshift(k); if (![...workers].some(x => !x.dead)) { ended = true; no(e); } }).finally(() => { q.open--; waiting--; if (ended) return;
        const p = self.progress; p.spp = Math.round(samples / pixels); if (self.first) p.f = Math.min(.999, Math.max(p.f, stopping ? 0 : spent / total)); if (!queue.length && !waiting) advance(); else for (const x of workers) feed(x); });
    }
  }
  const self = { film, tiles, steps, progress: { spp: 0, target: spp, f: 0 }, first: false, done, feed,
    /** no more samples: what is there gets its final denoising; nothing to show yet = cancel */ stop() { if (ended || stopping) return; if (!self.first) { self.cancel(); return; } stopping = true; queue.length = 0; if (!waiting) advance(); },
    cancel() { if (ended) return; ended = true; queue.length = 0; ok(null); }, get ended() { return ended; }, get stopping() { return stopping; } }; return self;
}
