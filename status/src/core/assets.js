// Asset loading: JSON, GLB (meshopt), KTX2, binary; cached, with progress, retry and a pending counter used by the READY logic.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
export function createAssets(renderer, base = new URL('../../', import.meta.url).href) {
  const cache = new Map(), subs = new Set(); let total = 0, done = 0;
  const basis = () => { try { return import.meta.resolve('three/addons/libs/basis/'); } catch { return new URL('../vendor/three/examples/jsm/libs/basis/', base).href; } }; // wherever the import map says three.js is
  /** makes a KTX2 loader read through the packs of a release */
  const packedLoader = l => { const load = l.load.bind(l); l.load = (u, ok, progress, no) => (index && u.startsWith(base) ? raw(u.slice(base.length)).then(r => r.arrayBuffer()).then(b => l.parse(b, ok, no)).catch(no) : load(u, ok, progress, no)); return l; };
  const ktx2 = packedLoader(new KTX2Loader()).setTranscoderPath(basis()).detectSupport(renderer);
  const gltf = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).setKTX2Loader(ktx2);
  const url = p => new URL(p, base).href;
  // Release builds (tools/release.mjs) gather small files in a few gzip packs; <html data-packs="…"> names their index. During development every file is fetched by itself.
  const packs = new Map(), index = typeof document !== 'undefined' && document.documentElement.dataset.packs ? fetch(url(document.documentElement.dataset.packs)).then(r => r.json()) : null;
  async function packed(p) {
    const I = await index, e = I.files[p]; if (!e) { if (I.loose.includes(p)) return null; throw Object.assign(new Error(`404 ${p}`), { status: 404 }); }
    const [n, at, len] = e; let k = packs.get(n); if (!k) { k = { left: I.packs[n].count, data: fetched(I.packs[n].file).then(r => (I.packs[n].raw ? r : new Response(r.body.pipeThrough(new DecompressionStream('gzip')))).arrayBuffer()) }; packs.set(n, k); k.data.then(() => setTimeout(() => packs.delete(n), 30000), () => packs.delete(n)); }
    const b = await k.data; if (--k.left <= 0) packs.delete(n); return new Response(b.slice(at, at + len)); // every file read once, or 30 s later: let the pack go
  }
  const raw = async p => (index && await packed(p)) || fetched(p);
  async function fetched(p, tries = 3) { for (let i = 1; ; i++) { try { const r = await fetch(url(p)); if (!r.ok) throw Object.assign(new Error(`${r.status} ${p}`), { status: r.status }); return r; } catch (e) { if (i >= tries || e.status === 404) throw e; await new Promise(f => setTimeout(f, 400 * i)); } } }
  function track(key, make) {
    if (cache.has(key)) return cache.get(key);
    total++; const p = make().finally(() => { done++; subs.forEach(f => f(done, total)); }); cache.set(key, p); p.catch(() => cache.delete(key)); return p;
  }
  return {
    url, ktx2, packedLoader, get pending() { return total - done; }, get progress() { return total ? done / total : 0; }, onProgress(f) { subs.add(f); return () => subs.delete(f); },
    json: p => track(p, () => raw(p).then(r => r.json())),
    /** optional JSON: resolves to `fallback` when the file does not exist */
    jsonOpt: (p, fallback = null) => track(p, () => raw(p).then(r => r.json()).catch(e => { if (e.status !== 404) console.warn('jsonOpt', p, e.message); return fallback; })),
    bin: p => track(p, () => raw(p).then(r => r.arrayBuffer())),
    glb: p => track(p, () => raw(p).then(r => r.arrayBuffer()).then(b => gltf.parseAsync(b, url(p).replace(/[^/]*$/, '')))),
    tex: (p, { srgb = false, repeat = true, aniso = 8 } = {}) => track(p, async () => {
      const t = p.endsWith('.ktx2') ? await ktx2.loadAsync(url(p)) : await new THREE.TextureLoader().loadAsync(url(p));
      t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = aniso; t.needsUpdate = true; return t;
    }),
    /** register any other async work (wasm compile, atlas build …) in the loading counter */
    track,
  };
}
