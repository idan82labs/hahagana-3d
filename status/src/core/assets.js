// Asset loading: JSON, GLB (meshopt), KTX2, binary; cached, with progress, retry and a pending counter used by the READY logic.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
export function createAssets(renderer, base = new URL('../../', import.meta.url).href) {
  const cache = new Map(), subs = new Set(); let total = 0, done = 0;
  const ktx2 = new KTX2Loader().setTranscoderPath(new URL('../vendor/three/examples/jsm/libs/basis/', base).href).detectSupport(renderer);
  const gltf = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).setKTX2Loader(ktx2);
  const url = p => new URL(p, base).href;
  async function raw(p, tries = 3) { for (let i = 1; ; i++) { try { const r = await fetch(url(p)); if (!r.ok) throw Object.assign(new Error(`${r.status} ${p}`), { status: r.status }); return r; } catch (e) { if (i >= tries || e.status === 404) throw e; await new Promise(f => setTimeout(f, 400 * i)); } } }
  function track(key, make) {
    if (cache.has(key)) return cache.get(key);
    total++; const p = make().finally(() => { done++; subs.forEach(f => f(done, total)); }); cache.set(key, p); p.catch(() => cache.delete(key)); return p;
  }
  return {
    url, ktx2, get pending() { return total - done; }, get progress() { return total ? done / total : 0; }, onProgress(f) { subs.add(f); return () => subs.delete(f); },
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
