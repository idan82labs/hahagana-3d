// Light maps on phones: the bytes of bake_codec.js, but never a whole map at once. There a map of 1024 px takes 72 MB in the decoder and 17 as a result, and both stay until some later clean-up. Here the decoder
// (assets/bake/lm_strips.wasm, engine/crates/lm-codec/src/strips.rs) keeps half a map in each of two passes, and one buffer of 2 MB goes back and forth between worker and page until all rows are on the graphics card.
// One map after the other, each with a worker of its own that ends with it. Computers do not load this file. Like bake_codec.js it is both sides: the worker runs the block at the end.
// It imports nothing, so that a worker can also be made from its text: pages in a sandboxed frame may not load worker files.
let SELF = ''; try { SELF = new URL('./bake_strips.js', import.meta.url); } catch { /* the worker made from text has no place of its own and needs none */ }
const BYTES = 2 ** 21;

/** the worker: { module, parts, size } → the first strip, { px: the buffer of the last one } → the next. Answers { y, rows, px }: rows of all images from row y on, one image after the other */
export function serve(post) {
  let w, list, out, n, count, half, y = 0;
  return async m => {
    try {
      if (m.module) {
        w = (await WebAssembly.instantiate(m.module)).exports; count = m.parts.length; n = m.size; half = n > 512 ? n / 2 : n; const at = m.parts.map(p => w.room(p.byteLength)); list = w.room(count * 8); out = w.room(4);
        m.parts.forEach((p, i) => new Uint8Array(w.memory.buffer).set(new Uint8Array(p), at[i])); new Uint32Array(w.memory.buffer, list, count * 2).set(m.parts.flatMap((p, i) => [at[i], p.byteLength]));
      }
      if (y % half === 0 && w.open(list, count, y, y + half, out) !== n) throw new Error('not a light map of this size');
      const channels = new Uint32Array(w.memory.buffer, out, 1)[0], rows = Math.min(n, Math.max(1, BYTES / (n * channels))), from = w.strip(rows), size = rows * n * channels, px = m.px?.byteLength === size ? m.px : new ArrayBuffer(size);
      new Uint8Array(px).set(new Uint8Array(w.memory.buffer, from, size)); post({ y, rows, px }, [px]); y += rows;
    } catch (e) { post({ error: String(e?.message || e) }); }
  };
}

/** 30 seconds for an answer, counted in steps of two: a page that was put away, or held up by a long piece of work, finds its timer over before it gets to the answer that has been there for long */
const ask = (w, m, give = []) => new Promise((ok, no) => {
  let left = 15, t = setTimeout(function tick() { if (--left) t = setTimeout(tick, 2000); else no(new Error('worker does not answer')); }, 2000); const end = (f, v) => { clearTimeout(t); f(v); }; w.onmessage = ({ data: r }) => (r.error ? end(no, new Error(r.error)) : end(ok, r)); w.onerror = e => end(no, new Error(e.message || 'worker failed')); w.postMessage(m, give);
});

let ways = [async () => SELF, async () => URL.createObjectURL(new Blob([await fetch(SELF).then(r => r.text())], { type: 'text/javascript' }))];
/** a new worker with its first answer to m */
async function hire(m) { let e; for (const way of ways) { let w = null; try { w = new Worker(await way(), { type: 'module', name: 'bake' }); const r = await ask(w, m); ways = [way]; return [w, r]; } catch (q) { w?.terminate(); e = q; } } throw e; }

/** createBakeLoader: the one of bake_codec.js, for the light volume and wherever strips are not possible */
export function createStripLoader(createBakeLoader, assets, man, base = 'assets/bake/') {
  let code = null, line = Promise.resolve(); const once = async f => { const c = createBakeLoader(assets, man, base); try { return await f(c); } finally { c.dispose(); } };
  async function run(level, variant, size, put, alive) {
    const d = man.lightmaps[level].lm, files = (d[variant] || d.A).slice(0, 1 + Math.round(Math.log2(size / d.low))); if (d.low * 2 ** (files.length - 1) !== size) return null; if (!alive()) return false; let w = null;
    try {
      const [module, ...parts] = await Promise.all([code ??= assets.bin(base + 'lm_strips.0db4afa0.wasm').then(b => WebAssembly.compile(b)), ...files.map(f => assets.bin(base + f))]); if (!alive()) return false;
      for (let r = null; !r || r.y + r.rows < size;) { if (r) r = await ask(w, { px: r.px }, [r.px]); else [w, r] = await hire({ module, parts, size }); if (!alive()) return false; await put(r.y, r.rows, new Uint8Array(r.px)); if (!alive()) return false; }
      return true;
    } catch (e) { code = null; console.warn(`light map ${level} in strips: ${e?.message || e}`); return null; } finally { w?.terminate(); }
  }
  return {
    /** brings a map to put(y, rows, px): rows of all its images from row y on, one image after the other; px is good until put() is done. → true, false: alive() said no, null: not possible, take loadMap() */
    strips(level, variant, size, put, alive = () => true) { const q = line.then(() => run(level, variant, size, put, alive)); line = q.catch(() => {}); return q; },
    loadMap: (...a) => once(c => c.loadMap(...a)), loadVolume: v => once(c => c.loadVolume(v)), dispose() {},
  };
}

if (typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope) { const next = serve((m, give) => self.postMessage(m, give)); self.onmessage = e => next(e.data); }
