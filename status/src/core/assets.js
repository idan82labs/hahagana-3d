// Asset loading: JSON, GLB (meshopt), KTX2, binary; cached, with progress, retry and a pending counter used by the READY logic.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { join } from './join.js'; import { coarse, lean } from './quality.js'; import { free } from './unpack.js';
export function createAssets(renderer, base = new URL('../../', import.meta.url).href) {
  const cache = new Map(), subs = new Set(), open = new Set(); let total = 0, done = 0;
  const basis = () => { try { return import.meta.resolve('three/addons/libs/basis/'); } catch { return new URL('../vendor/three/examples/jsm/libs/basis/', base).href; } }; // wherever the import map says three.js is
  /** makes a KTX2 loader read through the packs of a release */
  const packedLoader = l => { const load = l.load.bind(l); l.load = (u, ok, progress, no) => (index && u.startsWith(base) ? raw(u.slice(base.length)).then(r => r.arrayBuffer()).then(b => l.parse(b, ok, no)).catch(no) : load(u, ok, progress, no)); return l; };
  const ktx2 = packedLoader(new KTX2Loader()).setTranscoderPath(basis()).detectSupport(renderer);
  /** loaders of textures. On phones there is one worker each, and when nothing has been loading for ten seconds they end: every worker of the transcoder has a memory of its own that never shrinks. The next picture starts a new one */ const loaders = [ktx2];
  if (lean) { ktx2.setWorkerLimit(1); let quiet = 0; subs.add((n, all) => { clearTimeout(quiet); if (n === all) quiet = setTimeout(() => { for (const { workerPool: p } of loaders) if (p.workers.length && !p.workerStatus && !p.queue.length) p.dispose(); worker?.then?.(w => w?.postMessage({ rest: 1 })); }, 10000); }); }
  const gltf = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).setKTX2Loader(ktx2);
  const url = p => new URL(p, base).href;
  // Release builds (tools/release.mjs) gather the data in JSON packs; <html data-packs="…"> names their index. A worker takes the files out of them (unpack.js). During development every file is fetched by itself.
  const index = typeof document !== 'undefined' && document.documentElement.dataset.packs ? fetch(url(document.documentElement.dataset.packs)).then(r => r.json()) : null, jobs = new Map(), FIRST = 1, rank = k => (lean && /\/far(-\d+)?\./.test(k.file) ? 1.5 : k.prio) /* phones do not load everything: the distance comes right after the building */; let worker = null, last = 0, urgent = 0, got = [], whole = null; index?.then(I => { whole = I.packs.map(k => [k.prio, k.bytes]); }, () => {});
  const sum = (list, first) => list.reduce((s, [prio, n]) => s + (first && prio > FIRST ? 0 : n || 0), 0);
  async function start() {
    const own = new URL('./unpack.js', import.meta.url).href;
    for (const src of [async () => own, async () => URL.createObjectURL(new Blob([await fetch(own).then(r => r.text())], { type: 'text/javascript' }))]) try {
      const w = new Worker(await src(), { type: 'module' }); await new Promise((ok, no) => { w.onmessage = ok; w.onerror = no; setTimeout(no, 20000); w.postMessage({ id: 0, lean }); });
      w.onmessage = ({ data: d }) => { if (d.got) { got = d.got; return; } const j = jobs.get(d.id); jobs.delete(d.id); if (d.error) j?.no(Object.assign(new Error(d.error), { status: d.status })); else j?.ok(d.b); }; w.onerror = null; return w;
    } catch { /* the next way */ }
    return null;
  }
  async function packed(p) {
    const I = await index, e = I.files[p]; if (!e) { if (I.loose.includes(p)) return null; throw Object.assign(new Error(`404 ${p}`), { status: 404 }); }
    const [n, at, len, kind] = e, k = I.packs[n], q = { url: url(k.file), count: k.count, prio: rank(k), at, len, kind }, w = await (worker ??= start());
    const now = k.prio <= FIRST; urgent += now; let b; try { b = w ? await new Promise((ok, no) => { jobs.set(++last, { ok, no }); w.postMessage({ ...q, id: last }); }) : await (await import('./unpack.js')).read(q); } finally { urgent -= now; }
    return { arrayBuffer: async () => b, json: async () => { const t = new TextDecoder().decode(b); free(b); return JSON.parse(t); } };
  }
  // what the first picture needs is on the line before the modules ask for it, one after the other; everything else waits behind it
  index?.then(async I => { const list = I.packs.filter(k => k.prio <= FIRST).sort((a, b) => a.prio - b.prio).map(k => ({ url: url(k.file), count: k.count, prio: k.prio })), w = await (worker ??= start()); if (w) w.postMessage({ ahead: list }); else (await import('./unpack.js')).ahead(list); }).catch(() => {});
  const raw = async p => (index && await packed(p)) || fetched(p);
  async function fetched(p, tries = 3) { for (let i = 1; ; i++) { try { const r = await fetch(url(p)); if (!r.ok) throw Object.assign(new Error(`${r.status} ${p}`), { status: r.status }); return r; } catch (e) { if (i >= tries || e.status === 404) throw e; await new Promise(f => setTimeout(f, 400 * i)); } } }
  /** keep = false: the result stays only until everybody who asked for it now has it (phones: files would otherwise be in memory twice, here and on the graphics card) */
  function track(key, make, keep = true) {
    if (cache.has(key)) return cache.get(key);
    total++; open.add(key); const p = make().finally(() => { done++; open.delete(key); subs.forEach(f => f(done, total)); }); cache.set(key, p); p.then(() => { if (!keep) setTimeout(() => { if (cache.get(key) === p) cache.delete(key); }, 4000); }, () => cache.delete(key)); return p;
  }
  /** a level of a picture that nobody reads any more */ const drop = m => { if (m.data?.byteLength === m.data?.buffer?.byteLength) free(m.data?.buffer); };
  const model = p => raw(p).then(r => r.arrayBuffer()).then(b => gltf.parseAsync(b, url(p).replace(/[^/]*$/, '')).finally(() => free(b))).then(g => { if (lean) free(g.parser.extensions?.KHR_binary_glTF?.body); g.parser = null; return g; }); // the loader works on a copy of the file; the parser would keep every buffer of it for ever
  return {
    url, ktx2, loaders, packedLoader, get pending() { return total - done; }, /** names of what is still under way */ get waiting() { return [...open]; }, get progress() { return total ? done / total : 0; }, onProgress(f) { subs.add(f); return () => subs.delete(f); },
    /** pattern for the names of packs: these come before everything that still waits (release only) */
    focus(pattern) { if (index) Promise.resolve(worker ??= start()).then(async w => (w ? w.postMessage({ focus: pattern }) : (await import('./unpack.js')).focus(pattern))).catch(() => {}); },
    /** what the first picture needs (building, ground, basic light) is still under way: number of files */ get urgent() { return urgent; },
    /** bytes of a release: first: of what the first picture needs, all: of everything → [arrived, whole] */ bytes(first = false) { return [sum(got.map((n, i) => [i, n]), first), whole ? sum(whole, first) : 0]; },
    json: p => track(p, () => raw(p).then(r => r.json())),
    /** optional JSON: resolves to `fallback` when the file does not exist */
    jsonOpt: (p, fallback = null) => track(p, () => raw(p).then(r => r.json()).catch(e => { if (e.status !== 404) console.warn('jsonOpt', p, e.message); return fallback; })),
    bin: p => track(p, () => raw(p).then(r => r.arrayBuffer()), !lean),
    glb: p => track(p, async () => { const hi = p.replace(/\.glb$/, '.hi.glb'), [g, h] = await Promise.all([model(p), !coarse(p) && index && (await index).files[hi] ? model(hi) : null]); if (h) join(g.scene, h.scene); return g; }, !lean),
    /** max: most texels a side. Phones get half of what is larger than 2048 (colour) or 1024 (the rest). A release keeps the largest level of big pictures in X.hi.ktx2, which phones never load */
    tex: (p, { srgb = false, repeat = true, aniso = 8, max = !lean ? Infinity : srgb ? 2048 : 1024 } = {}) => track(p, async () => {
      const pic = p.endsWith('.ktx2'), hi = p.replace(/\.ktx2$/, '.hi.ktx2'), [t, h] = await Promise.all([pic ? ktx2.loadAsync(url(p)) : new THREE.TextureLoader().loadAsync(url(p)), pic && !lean && index && (await index).files[hi] ? ktx2.loadAsync(url(hi)) : null]);
      if (h) { if (h.format !== t.format) throw new Error(`${hi}: another format than the rest`); t.mipmaps.unshift(...h.mipmaps); t.image = { ...t.image, width: h.image.width, height: h.image.height }; }
      if (t.isCompressedTexture) { const M = t.mipmaps; while (M.length > 1 && Math.max(M[0].width, M[0].height) > max) drop(M.shift()); t.image = { ...t.image, width: M[0].width, height: M[0].height }; if (lean) t.onUpdate = () => { for (const m of M) { drop(m); m.data = null; } t.onUpdate = null; }; }
      t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = aniso; t.needsUpdate = true; return t;
    }, !lean),
    /** whoever used a model up says so: the next one who asks for it gets a new copy */ forget: p => cache.delete(p),
    /** register any other async work (wasm compile, atlas build …) in the loading counter */
    track,
  };
}
