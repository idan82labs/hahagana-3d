// Asset loading: JSON, GLB (meshopt), KTX2, binary; cached, with progress, retry and a pending counter used by the READY logic.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { join } from './join.js'; import { coarse, direct, lean } from './quality.js'; import { free } from './unpack.js'; import { createGate } from './gate.js'; import { PIECE, flow } from './brake.js';
const WAY = 2e7, SHOTS = 8e6; // phones: bytes of models and of pictures that are under way at the same time (gate.js)
export function createAssets(renderer, base = new URL('../../', import.meta.url).href) {
  const cache = new Map(), subs = new Set(), open = new Set(); let total = 0, done = 0;
  const basis = () => { try { return import.meta.resolve('three/addons/libs/basis/'); } catch { return new URL('../vendor/three/examples/jsm/libs/basis/', base).href; } }; // wherever the import map says three.js is
  /** makes a KTX2 loader read through the packs of a release */
  const packedLoader = l => { const load = l.load.bind(l); l.load = (u, ok, progress, no) => (index && u.startsWith(base) ? raw(u.slice(base.length)).then(r => r.arrayBuffer()).then(b => l.parse(b, ok, no)).catch(no) : load(u, ok, progress, no)); return l; };
  const ktx2 = packedLoader(new KTX2Loader()).setTranscoderPath(basis()).detectSupport(renderer);
  /** loaders of textures. On phones there is one worker each, and when nothing has been loading for ten seconds they end: every worker of the transcoder has a memory of its own that never shrinks. The next picture starts a new one */ const loaders = [ktx2];
  /** phones: one picture after the other, and a transcoder that has made so many bytes ends at once: it had 44 MB and gave nothing back while the rest was loading. The next picture starts a new one (a few hundredths of a second, not on this thread) */
  const brief = (p, most = 12e6) => { const post = p.postMessage.bind(p); let line = Promise.resolve(), n = 0; p.postMessage = (msg, given) => { const q = line.then(async () => { const r = await post(msg, given); for (const f of r.data?.data?.faces || []) for (const m of f.mipmaps) n += m.data.byteLength; if (n > most) { p.dispose(); n = 0; } return r; }); line = q.catch(() => {}); return q; }; };
  if (lean) { brief(ktx2.workerPool); ktx2.setWorkerLimit(1); let quiet = 0; subs.add((n, all) => { clearTimeout(quiet); if (n === all) quiet = setTimeout(() => { for (const { workerPool: p } of loaders) if (p.workers.length && !p.workerStatus && !p.queue.length) p.dispose(); const mine = worker; mine?.then(w => { if (!w || worker !== mine || jobs.size) return; w.terminate(); worker = null; before = got; }); /* the reader of the packs with all it holds: the next file starts another one */ }, 10000); }); }
  const gltf = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).setKTX2Loader(ktx2);
  const url = p => new URL(p, base).href;
  // Release builds (tools/release.mjs) gather the data in JSON packs; <html data-packs="…"> names their index. A worker takes the files out of them (unpack.js). During development every file is fetched by itself.
  const index = typeof document !== 'undefined' && document.documentElement.dataset.packs ? fetched(document.documentElement.dataset.packs).then(r => r.json()) : null, jobs = new Map(), FIRST = direct ? 1.2 /* and what stands behind the panes: world/rooms.js */ : 1, rank = k => (lean && /\/far(-\d+)?\./.test(k.file) ? 1.5 : k.prio) /* phones do not load everything: the distance comes right after the building */; let worker = null, last = 0, urgent = 0, got = [], before = [] /* bytes that readers have counted which are gone */, whole = null; index?.then(I => { whole = I.packs.map(k => [k.prio, k.bytes]); }, () => {});
  const sum = (list, first) => list.reduce((s, [prio, n]) => s + (first && prio > FIRST ? 0 : n || 0), 0);
  async function start() {
    const own = new URL('./unpack.js', import.meta.url).href;
    for (const src of [async () => own, async () => URL.createObjectURL(new Blob([await fetch(own).then(r => r.text())], { type: 'text/javascript' }))]) try {
      const w = new Worker(await src(), { type: 'module' }); await new Promise((ok, no) => { w.onmessage = ok; w.onerror = no; setTimeout(no, 20000); w.postMessage({ id: 0, lean }); });
      w.onmessage = ({ data: d }) => { if (d.got) { got = d.got.map((n, i) => n + (before[i] || 0)); return; } const j = jobs.get(d.id); jobs.delete(d.id); if (d.error) j?.no(Object.assign(new Error(d.error), { status: d.status })); else j?.ok(d.b); }; w.onerror = null; if (near) w.postMessage({ focus: near.source }); return w;
    } catch { /* the next way */ }
    return null;
  }
  async function packed(p) {
    const I = await index, e = I.files[p]; if (!e) { if (I.loose.includes(p)) return null; throw Object.assign(new Error(`404 ${p}`), { status: 404 }); }
    const [n, at, len, kind] = e, k = I.packs[n], q = { url: url(k.file), count: k.count, prio: rank(k), bytes: k.bytes, at, len, kind }; let w, mine; do w = await (mine = worker ??= start()); while (worker !== mine); /* it was ended while we waited: the next one */
    const now = k.prio <= FIRST; urgent += now; let b; try { b = w ? await new Promise((ok, no) => { jobs.set(++last, { ok, no }); w.postMessage({ ...q, id: last }); }) : await (await import('./unpack.js')).read(q); } finally { urgent -= now; }
    return { arrayBuffer: async () => b, json: async () => { const t = new TextDecoder().decode(b); free(b); return JSON.parse(t); } };
  }
  // what the first picture needs is on the line before the modules ask for it, one after the other; everything else waits behind it
  index?.then(async I => { const list = I.packs.filter(k => k.prio <= FIRST && !(lean && /\/layouts\./.test(k.file)) /* phones: with the storey */).sort((a, b) => a.prio - b.prio).map(k => ({ url: url(k.file), count: k.count, prio: k.prio, bytes: k.bytes })), w = await (worker ??= start()); if (w) w.postMessage({ ahead: list }); else (await import('./unpack.js')).ahead(list); }).catch(() => {});
  const raw = async p => (index && await packed(p)) || fetched(p);
  /** six attempts within twelve seconds: phones lose their connection for moments */ async function fetched(p, tries = 6) { for (let i = 1; ; i++) { try { const r = await fetch(url(p)); if (!r.ok) throw Object.assign(new Error(`${r.status} ${p}`), { status: r.status }); return r; } catch (e) { if (i >= tries || e.status === 404) throw e; await new Promise(f => setTimeout(f, 200 * 2 ** i)); } } }
  /** keep = false: the result stays only until everybody who asked for it now has it (phones: files would otherwise be in memory twice, here and on the graphics card) */
  function track(key, make, keep = true) {
    if (cache.has(key)) return cache.get(key);
    total++; open.add(key); const p = make().finally(() => { done++; open.delete(key); subs.forEach(f => f(done, total)); }); cache.set(key, p); p.then(() => { if (!keep) setTimeout(() => { if (cache.get(key) === p) cache.delete(key); }, 4000); }, () => cache.delete(key)); return p;
  }
  /** a level of a picture that nobody reads any more */ const drop = m => { if (m.data?.byteLength === m.data?.buffer?.byteLength) free(m.data?.buffer); };
  const model = p => raw(p).then(r => r.arrayBuffer()).then(b => gltf.parseAsync(b, url(p).replace(/[^/]*$/, '')).finally(() => free(b))).then(g => { if (lean) free(g.parser.extensions?.KHR_binary_glTF?.body); g.parser = null; return g; }); // the loader works on a copy of the file; the parser would keep every buffer of it for ever
  // ---------------------------------------------------------------- phones: one after the other
  const gate = lean ? createGate(WAY) : null, shots = lean ? createGate(SHOTS) : null, takers = new WeakMap() /* file -> { n: how many have asked for it and are not done, still: their questions } */; let near = null;
  /** what a model needs until it is on the graphics card, from the table of contents at the start of a GLB: its arrays, and what is made of them (merged). The large files of the building and the site go over piece by piece */
  function needs(b, merged) {
    try { const j = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 20, new DataView(b).getUint32(12, true)))), A = j.accessors || []; let n = b.byteLength; for (const v of j.bufferViews || []) { const e = v.extensions?.EXT_meshopt_compression || v.extensions?.KHR_meshopt_compression; n += e ? e.count * e.byteStride : v.byteLength; }
      if (merged) for (const m of j.meshes || []) for (const p of m.primitives) { const nv = A[p.attributes.POSITION]?.count || 0; n += nv * 36 + (A[p.indices]?.count ?? nv) * 2; } return n; } catch { return b.byteLength * 6; }
  }
  function boxOf(b) {
    const j = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 20, new DataView(b).getUint32(12, true)))), box = new THREE.Box3(), one = new THREE.Box3(), full = { 5120: 127, 5121: 255, 5122: 32767, 5123: 65535 }; // whole numbers that stand for -1 … 1
    const walk = (i, m) => { const n = j.nodes[i], w = n.matrix ? new THREE.Matrix4().fromArray(n.matrix) : new THREE.Matrix4().compose(new THREE.Vector3(...n.translation || [0, 0, 0]), new THREE.Quaternion(...n.rotation || [0, 0, 0, 1]), new THREE.Vector3(...n.scale || [1, 1, 1])); w.premultiply(m);
      for (const p of j.meshes?.[n.mesh]?.primitives || []) { const a = j.accessors[p.attributes.POSITION], k = a.normalized ? 1 / full[a.componentType] : 1; one.min.fromArray(a.min).multiplyScalar(k); one.max.fromArray(a.max).multiplyScalar(k); box.union(one.applyMatrix4(w)); } for (const c of n.children || []) walk(c, w); };
    for (const i of j.scenes[j.scene || 0].nodes) walk(i, new THREE.Matrix4()); return { min: box.min.toArray(), max: box.max.toArray() };
  }
  /** place in the line: the class of the pack (what belongs to the visitor's storey comes first), within it whatever the module says: 0 near … 1 far */
  const order = (k, f) => () => (near?.test(k?.file) ? 1 : k ? rank(k) : 2) + Math.min(.49, Math.max(0, (f?.() ?? 0) * .49));
  /**
   * A model. It leaves its pack when there is room for it. whole = false: without the finest level where that has a file of its own (see split). near(): 0 … 1, how soon it is wanted.
   * Whoever has read it calls done() of the result, once: when all who asked are through, the arrays go back and the next one may come. done(true): somebody keeps some of its arrays. Without done() it all goes some seconds later.
   * wanted(): asked when its turn has come; no = it is left out (the error says `skipped`). spent(bytes): the arrays of the file were read, so many bytes made of them are still on their way
   */
  function lent(p, { whole = true, near: soon, wanted = null } = {}) {
    const key = whole ? p : `${p}#`; let q = cache.get(key); if (!q) {
      const who = { n: 0, still: [] }, drop = () => { if (cache.get(key) === q) cache.delete(key); }; q = track(key, async () => {
        const I = index && await index, hi = p.replace(/\.glb$/, '.hi.glb'), list = whole && !coarse(p) && I?.files[hi] ? [p, hi] : [p], k = I?.packs[I.files[p]?.[0]], now = k?.prio <= FIRST, bufs = new Set(); if (I && !k && !I.loose.includes(p)) throw Object.assign(new Error(`404 ${p}`), { status: 404 }); urgent += now; let all = null, kept = false, t = null;
        try {
          t = await gate.enter(list.reduce((s, n) => s + Math.max(65536, (I?.files[n]?.[2] ?? 2e5) * (whole ? 5 : 8)), 0), order(k, soon), I?.files[p]?.[0], !whole /* the instancer puts it on the graphics card with a picture */); let size = 0; if (who.still.every(f => f && !f())) throw Object.assign(new Error(`${p} is not wanted any more`), { skipped: true });
          for (const n of list) { const b = await (await raw(n)).arrayBuffer(); size += needs(b, !whole); await t.settle(size); const g = await parsed(b, n); if (all) join(all.scene, g.scene); else all = g; }
        } catch (e) { t?.done(); throw e; } finally { urgent -= now; }
        all.scene.traverse(o => { if (o.isMesh) for (const a of [...Object.values(o.geometry.attributes), o.geometry.index]) if (a) bufs.add((a.data || a).array.buffer); });
        all.done = (keep = false) => { kept ||= keep; if (--who.n > 0) return; drop(); if (!kept) for (const b of bufs) free(b); bufs.clear(); t.done(); }; all.spent = n => { if (who.n > 1 || kept) return; drop(); for (const b of bufs) free(b); bufs.clear(); t.resize(n); }; t.given(); return all;
      }, false); takers.set(q, who);
    }
    const who = takers.get(q); who.n++; who.still.push(wanted); return q;
  }
  const parsed = (b, p) => gltf.parseAsync(b, url(p).replace(/[^/]*$/, '')).finally(() => free(b)).then(g => { free(g.parser.extensions?.KHR_binary_glTF?.body); g.parser = null; return g; });
  /** phones, while the model is on show: three.js only makes room for the picture, its levels go over in pieces, as many per frame as brake.js lets through. Nobody has the texture before it is complete */
  async function piecemeal(x) {
    const gl = renderer.getContext(), S = renderer.state, give = x.onUpdate, raw = x.format === THREE.RGBAFormat, many = x.isCompressedArrayTexture, T = many ? gl.TEXTURE_2D_ARRAY : gl.TEXTURE_2D, depth = many ? x.image.depth : 1, f = raw ? gl.RGBA : new THREE.WebGLUtils(gl, renderer.extensions).convert(x.format, x.colorSpace);
    x.onUpdate = null; x.source.dataReady = false; renderer.initTexture(x); x.source.dataReady = true; const tex = renderer.properties.get(x).__webglTexture;
    for (const [i, m] of x.mipmaps.entries()) {
      const rows = raw ? m.height : Math.ceil(m.height / 4), layer = m.data.byteLength / depth, line = layer / rows, deep = Math.max(1, Math.min(depth, Math.floor(PIECE / layer))) /* small levels: several images at once */, step = Math.min(rows, Math.max(1, Math.floor(PIECE / line)));
      for (let l = 0; l < depth; l += deep) for (let y = 0; y < rows; y += step) {
        const n = Math.min(step, rows - y), k = Math.min(deep, depth - l), at = m.data.byteOffset + l * layer + y * line, d = new Uint8Array(m.data.buffer, at, k > 1 ? k * layer : n * line), h = raw ? n : Math.min(n * 4, m.height - y * 4), w = flow.room(d.length); if (w) await w; if (gl.isContextLost()) { give?.(x); return; }
        S.activeTexture(gl.TEXTURE0); S.bindTexture(T, tex); S.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); S.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); S.pixelStorei(gl.UNPACK_ALIGNMENT, 4); const top = raw ? y : y * 4;
        if (many) raw ? gl.texSubImage3D(T, i, 0, top, l, m.width, h, k, f, gl.UNSIGNED_BYTE, d) : gl.compressedTexSubImage3D(T, i, 0, top, l, m.width, h, k, f, d); else raw ? gl.texSubImage2D(T, i, 0, top, m.width, h, f, gl.UNSIGNED_BYTE, d) : gl.compressedTexSubImage2D(T, i, 0, top, m.width, h, f, d);
      } }
    give?.(x);
  }
  /** a picture goes straight to the graphics card, its levels do not wait in memory for the first frame */
  async function sent(p, load) {
    const I = index && await index, e = I?.files[p], t = await shots.enter((e?.[2] ?? 1e6) * 3, order(I?.packs[e?.[0]]), e?.[0]); try { const x = await load(); if (x.isCompressedTexture) { t.resize(x.mipmaps.reduce((s, m) => s + m.data.byteLength, 0)); if (direct && flow.left !== Infinity) await piecemeal(x); else renderer.initTexture(x); } return x; } finally { t.done(); }
  }
  return {
    url, ktx2, loaders, packedLoader, get pending() { return total - done; }, /** names of what is still under way */ get waiting() { return [...open]; }, get progress() { return total ? done / total : 0; }, onProgress(f) { subs.add(f); return () => subs.delete(f); },
    /** pattern for the names of packs: these come before everything that still waits (release only) */
    focus(pattern) { near = pattern ? new RegExp(pattern) : null; if (index) Promise.resolve(worker ??= start()).then(async w => (w ? w.postMessage({ focus: pattern }) : (await import('./unpack.js')).focus(pattern))).catch(() => {}); },
    /** what the first picture needs (building, ground, basic light) is still under way: number of files */ get urgent() { return urgent; },
    /** bytes of a release: first: of what the first picture needs, all: of everything → [arrived, whole] */ bytes(first = false) { return [sum(got.map((n, i) => [i, n]), first), whole ? sum(whole, first) : 0]; },
    json: p => track(p, () => raw(p).then(r => r.json())),
    /** optional JSON: resolves to `fallback` when the file does not exist */
    jsonOpt: (p, fallback = null) => track(p, () => raw(p).then(r => r.json()).catch(e => { if (e.status !== 404) console.warn('jsonOpt', p, e.message); return fallback; })),
    bin: p => track(p, () => raw(p).then(r => r.arrayBuffer()), !lean),
    /** { min, max } of a model with all its levels, from the table of contents of its file: nothing is unpacked */ box: p => track(`${p}?box`, () => raw(p).then(r => r.arrayBuffer()).then(b => { const r = boxOf(b); free(b); return r; }), !lean),
    /** is there such a file in the release? (the working tree has no list: null) */ holds: async p => (index ? !!(await index).files[p] : null),
    /** phones: the file that holds the finest level of a model alone, null = it is in the file itself */ split: async p => { const hi = p.replace(/\.glb$/, '.hi.glb'); return index && (await index).files[hi] ? hi : null; }, /** phones: gate.js */ gate,
    glb: lean ? lent : p => track(p, async () => { const hi = p.replace(/\.glb$/, '.hi.glb'), [g, h] = await Promise.all([model(p), !coarse(p) && index && (await index).files[hi] ? model(hi) : null]); if (h) join(g.scene, h.scene); return g; }, !lean),
    /** max: most texels a side. Phones get half of what is larger than 2048 (colour) or 1024 (the rest). A release keeps the largest level of big pictures in X.hi.ktx2, which phones never load */
    tex: (p, { srgb = false, repeat = true, aniso = 8, max = !lean ? Infinity : srgb ? 2048 : 1024 } = {}) => { const load = async () => {
      const pic = p.endsWith('.ktx2'), hi = p.replace(/\.ktx2$/, '.hi.ktx2'), [t, h] = await Promise.all([pic ? ktx2.loadAsync(url(p)) : new THREE.TextureLoader().loadAsync(url(p)), pic && !lean && index && (await index).files[hi] ? ktx2.loadAsync(url(hi)) : null]);
      if (h) { if (h.format !== t.format) throw new Error(`${hi}: another format than the rest`); t.mipmaps.unshift(...h.mipmaps); t.image = { ...t.image, width: h.image.width, height: h.image.height }; }
      if (t.isCompressedTexture) { const M = t.mipmaps; while (M.length > 1 && Math.max(M[0].width, M[0].height) > max) drop(M.shift()); t.image = { ...t.image, width: M[0].width, height: M[0].height }; if (lean) t.onUpdate = () => { for (const m of M) { drop(m); m.data = null; } t.onUpdate = null; }; }
      t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace; if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = aniso; t.needsUpdate = true; return t;
    }; return track(p, gate ? () => sent(p, load) : load, !lean); },
    /** whoever used a model up says so: the next one who asks for it gets a new copy */ forget: p => cache.delete(p),
    /** register any other async work (wasm compile, atlas build …) in the loading counter */
    track,
  };
}
