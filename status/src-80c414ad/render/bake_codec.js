// Light maps in the compact format of engine/crates/lm-codec (.lm): loading, and unpacking with assets/bake/lm_codec.wasm (made by pipeline/bake/build_decoder.sh).
// This file is both sides: the page imports createBakeLoader, the worker runs the block at the end. Where workers are not allowed the page unpacks by itself.
let SELF = ''; try { SELF = new URL('./bake_codec.js', import.meta.url); } catch { /* a worker made from this text (sandboxed frames may not load worker files) has no place of its own and needs none */ }

/** parts of one map → { size, channels, data: RGBA8 images one after the other }. Every map gets a new instance, its memory goes away with it */
export async function unpack(module, parts) {
  const { exports: w } = await WebAssembly.instantiate(module), at = parts.map(p => w.room(p.byteLength)), list = w.room(parts.length * 8), out = w.room(8);
  parts.forEach((p, i) => new Uint8Array(w.memory.buffer).set(new Uint8Array(p), at[i])); new Uint32Array(w.memory.buffer, list, parts.length * 2).set(parts.flatMap((p, i) => [at[i], p.byteLength]));
  const size = w.unpack(list, parts.length, out); if (!size) throw new Error('not a light map'); const [px, channels] = new Uint32Array(w.memory.buffer, out, 2); return { size, channels, data: w.memory.buffer.slice(px, px + size * size * channels) };
}
/** light volume (volume.lm) → the bytes that mat_bake.js describes */
export async function unpackVolume(module, file) {
  const { exports: w } = await WebAssembly.instantiate(module), at = w.room(file.byteLength), out = w.room(4); new Uint8Array(w.memory.buffer).set(new Uint8Array(file), at);
  const n = w.volume(at, file.byteLength, out); if (!n) throw new Error('not a light volume'); const [px] = new Uint32Array(w.memory.buffer, out, 1); return w.memory.buffer.slice(px, px + n);
}

const spawn = (url, module) => new Promise((ok, no) => {
  let w; try { w = new Worker(url, { type: 'module', name: 'bake' }); } catch (e) { return no(e); }
  let left = 8, t = setTimeout(function tick() { if (--left) t = setTimeout(tick, 2000); else fail(new Error('worker does not answer')); }, 2000); const fail = e => { clearTimeout(t); w.terminate(); no(e); }; /* steps: a page that was held up is not to take an answer that waits for a missing one */ w.onerror = e => fail(new Error(e.message || 'worker failed')); w.onmessage = () => { clearTimeout(t); ok(w); }; w.postMessage({ module });
});

/** man: manifest.json. A level has { lm: { size, low, A: [file of the small map, the next doubling, …], B } }
 *  loadMap(level, variant, size) → { width, height, layers: T0 … T3 as RGBA8, rows from v = 0 up }; `size` = lm.low, twice that, … or lm.size
 *  loadVolume(man.volume) → ArrayBuffer, whether the file is packed (volume_packed.bin) or not (volume.bin) */
export function createBakeLoader(assets, man, base = 'assets/bake/') {
  let ready = null, worker = null, seq = 0; const open = new Map();
  const start = async () => {
    const module = await WebAssembly.compile(await assets.bin(base + 'lm_codec.242eaab8.wasm'));
    for (const url of [async () => SELF, async () => URL.createObjectURL(await fetch(SELF).then(r => r.blob()).then(b => new Blob([b], { type: 'text/javascript' })))]) if (!worker) try { worker = await spawn(await url(), module); } catch { /* next */ }
    if (worker) { worker.onmessage = ({ data: m }) => { const p = open.get(m.id); open.delete(m.id); if (p) m.error ? p[1](new Error(m.error)) : p[0](m); }; worker.onerror = e => { for (const p of open.values()) p[1](new Error(e.message || 'worker failed')); open.clear(); }; }
    return module;
  };
  const ask = m => new Promise((ok, no) => { open.set(++seq, [ok, no]); worker.postMessage({ id: seq, ...m }); });
  return {
    async loadMap(level, variant, size) {
      const d = man.lightmaps[level].lm, files = (d[variant] || d.A).slice(0, 1 + Math.round(Math.log2(size / d.low))), [module, ...parts] = await Promise.all([ready ??= start(), ...files.map(f => assets.bin(base + f))]);
      const r = worker ? await ask({ parts }) : await unpack(module, parts), n = r.size * r.size * 4;
      return { width: r.size, height: r.size, layers: Array.from({ length: r.channels / 4 }, (_, i) => new Uint8Array(r.data, i * n, n)) };
    },
    async loadVolume(v) {
      const raw = assets.bin(base + v.file); if (!v.packed) return raw;
      const [module, file] = await Promise.all([ready ??= start(), raw]); return worker ? (await ask({ volume: file })).data : unpackVolume(module, file);
    },
    dispose() { worker?.terminate(); worker = ready = null; },
  };
}

if (typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope) {
  let module; self.onmessage = async ({ data: m }) => {
    if (m.module) { module = m.module; self.postMessage({ id: 0 }); return; }
    try { const r = m.volume ? { data: await unpackVolume(module, m.volume) } : await unpack(module, m.parts); self.postMessage({ id: m.id, ...r }, [r.data]); } catch (e) { self.postMessage({ id: m.id, error: String(e?.message || e) }); }
  };
}
