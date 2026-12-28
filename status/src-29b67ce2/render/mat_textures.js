// Texture arrays of the material system: albedo (sRGB), normal, arh. One layer per texture set, filled while the app runs.
// KTX2 -> BC7 / ASTC / ETC2 / BC1 (whatever the GPU has) -> compressedTexSubImage3D into an immutable GL array, without keeping CPU copies.
// Colour and arh are ETC1S files: BC1 or ETC2 (4 bits per texel) hold them as well as BC7 would (measured: error 2.3 instead of 1.9 of 255 for oak, 4.6 and 4.6 for carpet), so all three maps can have
// 1024 px on medium too: 2.8 MB per set. Only a GPU without either of them pays 4.2 MB and gets arh in 512 px on medium.
// Every set is there from the first picture on with 128 px (assets/tex_lo) and gets its full files afterwards, nearest first. Sets without any file keep layer -1 in the material table (flat colour);
// a file whose format differs is transcoded again to the format of the array.
// A release keeps the level of 1024 px in a file of its own, <map>.hi.ktx2; <map>.ktx2 then begins with 512 px (tools/release.mjs). Phones take 1024 px for the colours, which carry what one reads as sharpness, and 512 px
// for the slopes and arh: 108 instead of 246 MB for all sets.
import * as THREE from 'three';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { G } from './globals.js';
import { direct, lean } from '../core/quality.js'; import { free } from '../core/unpack.js'; import { PIECE, flow, idle, rested, stillness } from '../core/brake.js';

const KINDS = ['albedo', 'normal', 'arh'], UNI = { albedo: 'uAlbedoArr', normal: 'uNormalArr', arh: 'uArhArr' };

/** share of a layer number that says "only the levels from 128 px down are there" (arrived() in uber_wear.glsl.js), and from 512 px down; time of the change to the full set in ms */
const PART = .1875, HALF = PART / 3, FADE = 300;

/**
 * sets: names of all sets of the material table. Two stages: assets/tex_lo (pipeline/textures/small.py) holds the levels from 128 px down of all sets in three files, they are there before the first picture; the full files
 * of assets/tex follow after it, or as soon as the line is quiet, those first that the picture lacks most.
 *   onLayer(sets, layerOf)  the layer number of these sets has changed: a whole number, or a fraction above it while the full set is missing or just coming in
 *   rank()                  Map set -> { need, seen }: small `need` first; seen = in view, its change is faded
 */
export function createTextureArrays(ctx, sets, { onLayer, rank = () => new Map() }) {
  const only = ctx.params?.get('texsets')?.split(','); if (only) sets = new Set([...sets].filter(s => only.includes(s))); // ?texsets=a,b: small arrays for tests on machines without much memory
  const { renderer, assets } = ctx, gl = renderer.getContext(), utils = new THREE.WebGLUtils(gl, renderer.extensions), aniso = renderer.extensions.get('EXT_texture_filter_anisotropic');
  const order = [...sets].sort(), layer = new Map(order.map((s, i) => [s, i])), arrays = {}, state = new Map(), stats = { bytes: 0, sets: 0, small: 0, missing: [], layers: order.length }; let forced = null, active = 0; const queue = [];
  const wanted = new Set(), small = new Set(), fades = new Map(), half = new Set() /* complete at 512 px: finer than anybody can see where they are used */, failed = []; let life = 0 /* goes up when the context was lost: what is under way then is thrown away */, open = false /* stage 2 */, hold = ctx.params?.get('tex') === 'small' /* ?tex=small: stay with stage 1, until full() */, took = 0, rounds = 0;
  for (const k of KINDS) { const t = new THREE.ExternalTexture(null); t.isDataArrayTexture = true; t.name = 'arr:' + k; arrays[k] = { tex: t, gl: null, format: 0, size: 0, levels: 0, block: 4 }; G[UNI[k]].value = t; }

  const packs = typeof document !== 'undefined' && !!document.documentElement.dataset.packs; // a release; the working tree has whole files only
  const late = direct && packs && !ctx.deterministic /* phones: what a file has beyond 512 px comes later, see finer() */, done512 = new Set() /* they have nothing beyond */; let busy = false, looked = 0;
  const cfg = assets.ktx2.workerConfig || {}, bc1 = !!cfg.dxtSupported && !cfg.etc2Supported && !cfg.etc1Supported && renderer.extensions.has('WEBGL_compressed_texture_s3tc_srgb') && ctx.params?.get('bc1') !== '0'; // where the loader itself would take BC7
  const blockBytes = f => ([THREE.RGB_ETC2_Format, THREE.RGB_ETC1_Format, THREE.RGBA_S3TC_DXT1_Format, THREE.RGB_S3TC_DXT1_Format].includes(f) ? 8 : 16);
  const internal = (f, srgb) => (f === THREE.RGBAFormat ? (srgb ? gl.SRGB8_ALPHA8 : gl.RGBA8) : utils.convert(f, srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace));
  /** most texels a side that this tier spends on a map */
  const limit = (k, format) => Math.min(ctx.quality.texSize || 1024, format === THREE.RGBAFormat || (lean && k !== 'albedo') || (k === 'arh' && blockBytes(format) > 8 && ctx.quality.name === 'medium') ? 512 : 4096);
  function allocate(a, k, format, size) {
    a.format = format; a.size = size; a.levels = Math.floor(Math.log2(size)) + 1; a.gl = gl.createTexture(); const T = gl.TEXTURE_2D_ARRAY, S = renderer.state;
    S.activeTexture(gl.TEXTURE0); S.bindTexture(T, a.gl); gl.texStorage3D(T, a.levels, internal(format, k === 'albedo'), size, size, Math.max(1, order.length));
    gl.texParameteri(T, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(T, gl.TEXTURE_MAG_FILTER, gl.LINEAR); gl.texParameteri(T, gl.TEXTURE_WRAP_S, gl.REPEAT); gl.texParameteri(T, gl.TEXTURE_WRAP_T, gl.REPEAT);
    const q = ctx.quality.name; if (aniso) gl.texParameterf(T, aniso.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(renderer.capabilities.getMaxAnisotropy(), q === 'low' ? 2 : k === 'arh' ? 4 : 8));
    a.tex.sourceTexture = a.gl; let b = 0; for (let l = 0; l < a.levels; l++) { const s = Math.max(1, size >> l); b += format === THREE.RGBAFormat ? s * s * 4 : Math.ceil(s / 4) ** 2 * blockBytes(format); } stats.bytes += b * order.length;
  }
  /** loader restricted to one target format: BC1 where the common loader would take BC7, or the format of the array when a file does not match it */
  function forcedLoader(format) {
    if (!forced) forced = new Map(); if (forced.has(format)) return forced.get(format);
    const l = (assets.packedLoader || (x => x))(new KTX2Loader()).setTranscoderPath(assets.ktx2.transcoderPath); l.setWorkerLimit?.(lean ? 1 : 2); l.workerConfig = { astcSupported: format === THREE.RGBA_ASTC_4x4_Format, astcHDRSupported: false, etc1Supported: false, etc2Supported: format === THREE.RGB_ETC2_Format || format === THREE.RGBA_ETC2_EAC_Format, dxtSupported: format === THREE.RGBA_S3TC_DXT1_Format || format === THREE.RGBA_S3TC_DXT5_Format, bptcSupported: format === THREE.RGBA_BPTC_Format, pvrtcSupported: false };
    forced.set(format, l); assets.loaders?.push(l); return l;
  }
  const fetchMap = async (k, path) => { // in the format of its array
    const url = assets.url(path), a = arrays[k], t = await (bc1 && k !== 'normal' ? forcedLoader(THREE.RGBA_S3TC_DXT1_Format) : assets.ktx2).loadAsync(url); if (!a.gl || t.format === a.format) return t;
    t.dispose(); const u = await forcedLoader(a.format).loadAsync(url); if (u.format !== a.format) throw new Error(`cannot be stored in the shared array (format ${u.format} instead of ${a.format})`); return u;
  };
  /** a file whose levels are all on the graphics card: its memory goes back at once */
  const done = t => { for (const m of t.mipmaps) if (m.data && m.data.byteLength === m.data.buffer.byteLength) free(m.data.buffer); t.mipmaps.length = 0; t.dispose(); };
  /** copies images first .. first + n - 1 of a file with `of` images a level into the layers from l on; levels above the size of the array are left out */
  function upload(k, t, l, first = 0, n = 1, of = 1) {
    const a = arrays[k], S = renderer.state, T = gl.TEXTURE_2D_ARRAY, f = internal(a.format, k === 'albedo'); S.activeTexture(gl.TEXTURE0); S.bindTexture(T, a.gl);
    S.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); S.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); S.pixelStorei(gl.UNPACK_ALIGNMENT, 4);
    for (const m of t.mipmaps) { const i = Math.round(Math.log2(a.size / m.width)), b = m.data.length / of, d = of > 1 ? m.data.subarray(first * b, (first + n) * b) : m.data; if (i < 0 || i >= a.levels) continue;
      if (a.format === THREE.RGBAFormat) gl.texSubImage3D(T, i, 0, 0, l, m.width, m.width, n, gl.RGBA, gl.UNSIGNED_BYTE, d); else gl.compressedTexSubImage3D(T, i, 0, 0, l, m.width, m.width, n, f, d); }
  }
  /** phones, while the model is on show: one image, in pieces of whole rows of blocks, as many per picture as core/brake.js lets through (a colour map of 1024 px is half a megabyte or a whole one). The set is not in use yet (load). false: the context was lost */
  async function trickle(k, t, l, mine, gentle = false /* nothing of it while the view moves */) {
    const a = arrays[k], S = renderer.state, T = gl.TEXTURE_2D_ARRAY, f = internal(a.format, k === 'albedo'), raw = a.format === THREE.RGBAFormat;
    for (const m of t.mipmaps) {
      const i = Math.round(Math.log2(a.size / m.width)), rows = raw ? m.width : Math.ceil(m.width / 4), line = m.data.length / rows, step = Math.max(1, Math.floor(PIECE / line)); if (i < 0 || i >= a.levels) continue;
      for (let y = 0; y < rows; y += step) {
        if (gentle && !(await rested(ctx, () => mine === life))) return false; const n = Math.min(step, rows - y), w = flow.room(n * line), d = m.data.subarray(y * line, (y + n) * line); if (w) await w; if (mine !== life) return false; S.activeTexture(gl.TEXTURE0); S.bindTexture(T, a.gl);
        S.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); S.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); S.pixelStorei(gl.UNPACK_ALIGNMENT, 4); if (raw) gl.texSubImage3D(T, i, 0, y, l, m.width, n, 1, gl.RGBA, gl.UNSIGNED_BYTE, d); else gl.compressedTexSubImage3D(T, i, 0, y * 4, l, m.width, Math.min(n * 4, m.width - y * 4), 1, f, d);
      } }
    return true;
  }

  // ---------------------------------------------------------------- stage 1: all sets in three files
  async function loadSmall() {
    const mine = life, info = await assets.jsonOpt('assets/tex_lo/sets.json'), all = info?.sets || [], list = order.filter(s => all.includes(s)); if (!list.length) return;
    const files = await Promise.all(KINDS.map(k => fetchMap(k, `assets/tex_lo/${k}.ktx2`))); if (mine !== life) return;
    KINDS.forEach((k, q) => { const a = arrays[k], t = files[q]; if (!a.gl) allocate(a, k, t.format, Math.min(1024, limit(k, t.format))); if (t.format !== a.format) throw new Error(`${k}: format ${t.format} instead of ${a.format}`); });
    for (let i = 0; i < list.length;) { // neighbours go together
      const l = layer.get(list[i]), at = all.indexOf(list[i]); let n = 1; while (i + n < list.length && layer.get(list[i + n]) === l + n && all[at + n] === list[i + n]) n++;
      if (list.slice(i, i + n).some(s => state.get(s) === 'ready')) n = 1; if (state.get(list[i]) !== 'ready') KINDS.forEach((k, q) => upload(k, files[q], l, at, n, all.length)); i += n; }
    for (const t of files) done(t); const fresh = list.filter(s => state.get(s) !== 'ready'); for (const s of fresh) small.add(s); stats.small = small.size; onLayer(fresh, at); ctx.pipeline?.history?.soften?.();
  }

  // ---------------------------------------------------------------- stage 2: the full files, one set after the other
  async function loadOne(set, k) {
    const mine = life, a = arrays[k], path = `assets/tex/${set}/${k}`, [t, hi] = await Promise.all([fetchMap(k, path + '.ktx2'), packs && !late && (a.gl ? a.size : limit(k, 0)) > 512 ? fetchMap(k, path + '.hi.ktx2').catch(e => { if (e?.status === 404) return null; throw e; }) : null]), M = t.mipmaps; if (mine !== life) return false;
    if (hi) { M.unshift(...hi.mipmaps.filter(m => m.width > M[0].width)); hi.dispose(); }
    if (!a.gl) { const max = limit(k, t.format); allocate(a, k, t.format, Math.min(1024, max)); }
    const w = M[0].width, short = w * 2 === a.size && w === 512; if (t.format !== a.format || w !== M[0].height || !(short || M.some(m => m.width === a.size))) throw new Error(`is ${w} x ${M[0].height}, expected a square of at least ${a.size}`);
    if (direct) { if (!(await trickle(k, t, layer.get(set), mine))) return false; } else upload(k, t, layer.get(set)); if (short) half.add(set); done(t); return true;
  }
  async function load(set) { // the new set counts when all three maps are in: a half-textured surface looks worse than a flat or a soft one
    const mine = life; let why = null; const r = await Promise.all(KINDS.map(k => loadOne(set, k).catch(e => { why ??= `${k}: ${e?.message || e}`; return false; }))); if (mine !== life) return;
    if (r.every(Boolean)) { const soft = small.has(set) && !ctx.deterministic && rank().get(set)?.seen; state.set(set, 'ready'); stats.sets++; if (soft) fades.set(set, [performance.now(), 1]); onLayer([set], at); if (soft || !small.has(set)) ctx.pipeline?.history?.soften?.(); }
    else { state.set(set, small.has(set) ? 'failed' : 'missing'); (small.has(set) ? failed : stats.missing).push(set); if (!small.has(set) && !/404|not found/i.test(why || '')) console.warn(`textures: ${set}/${why}`); }
  }
  /** Phones, once per picture: where the view that rests shows more than 512 px of a colour map, the part beyond them is fetched, one map at a time, the one that is seen from nearest first. need (materials.js): .25 = one of 512 px on one of the screen; a full picture
   *  looks a little finer than its pixels (quick.js) */
  const NEAR = .33; function finer() {
    if (!late || busy || !half.size || (arrays.albedo.size || 0) <= 512) return; const now = performance.now(); if (now - looked < 300 || !idle(ctx)) return; looked = now; const R = rank(); let s = null, need = NEAR; for (const q of half) if (!done512.has(q) && state.get(q) === 'ready') { const n = R.get(q)?.need ?? 9; if (n < need) { need = n; s = q; } } if (!s) return;
    busy = true; const mine = life, path = `assets/tex/${s}/albedo.hi.ktx2`; (async () => {
      if (!(await assets.holds(path))) { done512.add(s); return; } const t = await fetchMap('albedo', path); t.mipmaps = t.mipmaps.filter(m => m.width > 512); if (mine !== life || !t.mipmaps.length || !(await trickle('albedo', t, layer.get(s), mine, true))) { done512.add(s); return; }
      done(t); half.delete(s); stats.fine = (stats.fine || 0) + 1; fades.set(s, [performance.now() - FADE * (1 - HALF / PART), HALF / PART]); onLayer([s], at);
    })().catch(e => { done512.add(s); console.warn(`textures: ${path}: ${e?.message || e}`); }).finally(() => { busy = false; });
  }
  /** the queued set that the picture lacks most; without that knowledge the first one */
  function next() {
    if (queue.length < 2) return queue.shift(); const R = rank(); let best = 0, need = Infinity; queue.forEach((s, i) => { const n = R.get(s)?.need ?? 1e6; if (n < need) { need = n; best = i; } }); return queue.splice(best, 1)[0];
  }
  let whole = null; assets.track('texsets', () => new Promise(f => { whole = f; })); // "still loading" for everybody who asks assets.pending, also between two sets
  function pump() {
    if (!open) return; while (queue.length && active < (took > 1500 ? 2 : 4)) { // on a slow line the first sets are complete sooner when fewer share it
      const s = next(), t = performance.now(); active++; state.set(s, 'loading'); assets.track(`texset:${s}#${life}.${rounds}`, () => load(s)).catch(e => console.warn('textures', s, e)).finally(() => { active--; took = took ? took * .6 + (performance.now() - t) * .4 : performance.now() - t; pump(); }); }
    if (active || queue.length) return; whole?.(); whole = null;
    if (failed.length && rounds < 3) { const again = failed.splice(0); setTimeout(() => { rounds++; for (const s of again) if (state.get(s) === 'failed') { state.set(s, 'queued'); queue.push(s); } pump(); }, 4000 * 4 ** rounds); }
    else if (failed.length) { console.warn(`textures: ${failed.length} sets stay at 128 px, their files cannot be read: ${failed.join(' ')}`); failed.length = 0; }
  }
  /** ask for a set (idempotent); front = visible now */
  function request(set, front = false) { if (!layer.has(set)) return; wanted.add(set); if (state.has(set)) { if (front && state.get(set) === 'queued') { const i = queue.indexOf(set); if (i > 0) { queue.splice(i, 1); queue.unshift(set); } } return; } state.set(set, 'queued'); front ? queue.unshift(set) : queue.push(set); pump(); }
  /** layer number for the shader, -1: nothing there yet */
  const at = s => (state.get(s) === 'ready' ? layer.get(s) + Math.max(PART * (fades.get(s)?.[1] ?? 0), half.has(s) ? HALF : 0) : small.has(s) ? layer.get(s) + PART : -1);
  /** once per frame. Of all that is updated for a picture this comes first (main.js): here begins what may go over with it */ const still = stillness();
  function step() { if (direct) flow.next(ctx.motion?.rest ?? still(ctx.camera), !!ctx.pipeline?.pair?.quick); finer(); if (!fades.size) return; const now = performance.now(), list = [...fades.keys()]; for (const [s, f] of fades) if ((f[1] = 1 - (now - f[0]) / FADE) <= 0) { fades.delete(s); ctx.pipeline?.history?.soften?.(); } onLayer(list, at); }

  const go = () => { if (hold) { whole?.(); whole = null; } else if (!open) { open = true; pump(); } };
  function begin() { // the full files wait for the first picture, or (fast line, shaders still compiling) until the models have asked for their sets and nothing else has been loading for a second; pictures with a fixed number of frames need them anyway
    let quiet = 0;
    return assets.track('tex_lo#' + life, loadSmall).catch(e => console.warn('textures: assets/tex_lo cannot be used:', e?.message || e)).then(() => {
      if (!small.size || hold || ctx.deterministic || !ctx.events) return go(); ctx.events.addEventListener('ready', go, { once: true }); const t0 = performance.now(), look = () => { if (open || hold) return; quiet = queue.length < 8 || assets.waiting?.some(k => k !== 'texsets') ? 0 : quiet + 1; if (quiet > 9 || performance.now() - t0 > 60000) go(); else setTimeout(look, 100); }; look(); });
  }
  const first = begin();
  ctx.canvas?.addEventListener('webglcontextrestored', () => { life++; stats.bytes = stats.sets = 0; for (const k of KINDS) arrays[k].gl = null; state.clear(); small.clear(); half.clear(); done512.clear(); fades.clear(); queue.length = failed.length = 0; onLayer(order, () => -1); begin().then(() => { for (const s of wanted) request(s); }); });
  return { request, layer, arrays, stats, step, at, /** ends ?tex=small */ full: () => { hold = false; go(); }, /** the small versions are in (or there are none) */ first, /** all levels of the set are there */ isReady: s => state.get(s) === 'ready', /** number of its finest level in the arrays: 1 for files that end at 512 px */ finest: s => +half.has(s), ready: () => [...state].filter(([, v]) => v === 'ready').map(([k]) => k) };
}

/** RGBA8 tileable noise (N x N, resampled to W x H): r broad fbm, g finer fbm, b puddle field (warped fbm, flat-topped), a cell noise */
const noiseOf = new Map();
export function macroNoise(W, H, N = 256) {
  if (!noiseOf.has(N)) noiseOf.set(N, baseNoise(N)); const px = noiseOf.get(N);
  const out = new Uint8Array(W * H * 4); for (let j = 0, o = 0; j < H; j++) { const v = (j + .5) / H * N - .5 + N, y0 = Math.floor(v), b = v - y0, r0 = (y0 % N) * N, r1 = ((y0 + 1) % N) * N; for (let i = 0; i < W; i++) { const u = (i + .5) / W * N - .5 + N, x0 = Math.floor(u), a = u - x0, c0 = x0 % N, c1 = (x0 + 1) % N; for (let c = 0; c < 4; c++) out[o++] = Math.round((px[(r0 + c0) * 4 + c] * (1 - a) + px[(r0 + c1) * 4 + c] * a) * (1 - b) + (px[(r1 + c0) * 4 + c] * (1 - a) + px[(r1 + c1) * 4 + c] * a) * b); } }
  return out;
}
function baseNoise(N) {
  let seed = 90210; const rnd = () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296);
  const lattice = p => { const g = new Float32Array(p * p * 2); for (let i = 0; i < p * p; i++) { const a = rnd() * Math.PI * 2; g[i * 2] = Math.cos(a); g[i * 2 + 1] = Math.sin(a); } return g; };
  const perlin = (g, p, x, y) => { x *= p; y *= p; const x0 = Math.floor(x), y0 = Math.floor(y), fx = x - x0, fy = y - y0, q = t => t * t * t * (t * (t * 6 - 15) + 10), u = q(fx), v = q(fy), d = (ix, iy) => { const k = ((((iy % p) + p) % p) * p + (((ix % p) + p) % p)) * 2; return g[k] * (x - ix) + g[k + 1] * (y - iy); }; const a = d(x0, y0), b = d(x0 + 1, y0), c = d(x0, y0 + 1), e = d(x0 + 1, y0 + 1); return (a + (b - a) * u) * (1 - v) + (c + (e - c) * u) * v; };
  const octs = (list) => { const L = list.map(([p, w]) => [lattice(p), p, w]); return (x, y) => { let s = 0; for (const [g, p, w] of L) s += perlin(g, p, x, y) * w; return s; }; };
  const A = octs([[3, 1], [6, .55], [12, .32], [24, .2], [48, .12]]), B = octs([[8, 1], [16, .6], [32, .4], [64, .28]]), W1 = octs([[4, 1], [8, .5]]), W2 = octs([[4, 1], [8, .5]]), P = octs([[4, 1], [9, .55], [18, .22]]);
  const f = [new Float32Array(N * N), new Float32Array(N * N), new Float32Array(N * N), new Float32Array(N * N)], pts = []; for (let i = 0; i < 24 * 24; i++) pts.push([(i % 24 + rnd()) / 24, (Math.floor(i / 24) + rnd()) / 24, rnd()]);
  for (let j = 0, k = 0; j < N; j++) for (let i = 0; i < N; i++, k++) {
    const x = i / N, y = j / N; f[0][k] = A(x, y); f[1][k] = B(x, y); f[2][k] = P(x + W1(x, y) * .05, y + W2(x, y) * .05);
    const cx = Math.floor(x * 24), cy = Math.floor(y * 24); let m = 9, v = 0; for (let b = -1; b <= 1; b++) for (let a = -1; a <= 1; a++) { const p = pts[((cy + b + 24) % 24) * 24 + (cx + a + 24) % 24]; let dx = p[0] - x, dy = p[1] - y; dx -= Math.round(dx); dy -= Math.round(dy); const d = dx * dx + dy * dy; if (d < m) { m = d; v = p[2]; } } f[3][k] = v;
  }
  const px = new Uint8Array(N * N * 4); for (let c = 0; c < 4; c++) { const s = Float32Array.from(f[c]).sort(), rank = v => { let a = 0, b = s.length - 1; while (a < b) { const m = (a + b) >> 1; if (s[m] < v) a = m + 1; else b = m; } return a / (s.length - 1); }; for (let k = 0; k < N * N; k++) px[k * 4 + c] = Math.round(255 * (c === 3 ? f[3][k] : c === 2 ? rank(f[2][k]) : .5 + (rank(f[c][k]) - .5) * .9)); }
  return px;
}
/** fine mineral structure for close-ups of stone, concrete and plaster (layer 6 of the maps, .48 x .32 m): r tone of the grain (.5 = mean), g b slopes, a gloss of the grain (.5 = mean, 1 = open pit) */
export function gritNoise(W, H, cell = 3) {
  let seed = 271828; const rnd = () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296), nx = Math.floor(W / cell), ny = Math.floor(H / cell), sx = nx / W, sy = ny / H, S = nx + 2, X = new Float32Array(S * (ny + 2)), Y = new Float32Array(X.length), R = new Float32Array(X.length), Q = new Int8Array(X.length * 4), F = new Int8Array(W * H * 4), b7 = v => Math.round(v * 127);
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { const q = rnd(), o = (j + 1) * S + i + 1; X[o] = i + rnd(); Y[o] = j + rnd(); R[o] = rnd() * .3; Q[o * 4] = b7(q < .12 ? -.7 - rnd() * .3 : q < .28 ? .4 + rnd() * .6 : (rnd() - .5) * .6); for (let c = 1; c < 4; c++) Q[o * 4 + c] = b7(rnd() - .5); } // position, size, tone (dark mica, bright quartz, the rest), tilt, gloss
  const wrap = (o, p, dx, dy) => { X[o] = X[p] + dx; Y[o] = Y[p] + dy; R[o] = R[p]; for (let c = 0; c < 4; c++) Q[o * 4 + c] = Q[p * 4 + c]; }; for (let j = 1; j <= ny; j++) { wrap(j * S, j * S + nx, -nx, 0); wrap(j * S + nx + 1, j * S + 1, nx, 0); } for (let i = 0; i < S; i++) { wrap(i, ny * S + i, 0, -ny); wrap((ny + 1) * S + i, S + i, 0, ny); }
  for (let j = 0, o = 0; j < H; j++) { const y = (j + .5) * sy, r0 = (y | 0) * S; for (let i = 0; i < W; i++, o += 4) { const x = (i + .5) * sx, c0 = r0 + (x | 0); let m = 1e9, at = 0;
    for (let r = c0, e = c0 + 3 * S; r < e; r += S) for (let k = r; k < r + 3; k++) { const dx = X[k] - x, dy = Y[k] - y, d = dx * dx + dy * dy - R[k]; if (d < m) { m = d; at = k; } } at *= 4; F[o] = Q[at]; F[o + 1] = Q[at + 1]; F[o + 2] = Q[at + 2]; F[o + 3] = Q[at + 3]; } } // nearest grain
  for (let k = 0; k < 70; k++) { const r = .9 + rnd() * rnd() * 2.6, px = rnd() * W, py = rnd() * H; for (let j = Math.floor(py - r); j <= py + r; j++) for (let i = Math.floor(px - r); i <= px + r; i++) { const dx = (i + .5 - px) / r, dy = (j + .5 - py) / r; if (dx * dx + dy * dy > 1) continue; const o = (((j + H) % H) * W + (i + W) % W) * 4; F[o] = -127; F[o + 1] = b7(-dx); F[o + 2] = b7(-dy); F[o + 3] = 127; } } // open pits
  let mean = 0; for (let o = 0; o < F.length; o += 4) mean += F[o]; mean = 127.5 - mean / (W * H); const out = new Uint8ClampedArray(F.length); for (let o = 0; o < F.length; o++) out[o] = F[o] + (o & 3 ? 127.5 : mean); return new Uint8Array(out.buffer);
}
/**
 * soft undulation (layer 7 of the maps, r g; b a are free): slopes of a smooth random surface, / 7 around .5, so that (texel - .5) * 7 has an rms of 1; wavelengths T / 3 .. T / 32 when read with
 * uv = metres * vec2(2/3, 1) / T. Floors and sheet metal bend the mirror image of a lamp by tenths of a degree
 */
export function waveNoise(W, H) {
  let seed = 141421; const rnd = () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296), w = W >> 1, h = H >> 1, A = new Float32Array(w * h), B = new Float32Array(w * h), lo = 3, hi = 32, n = 32; // half size: the shortest wave is 8 texels long
  for (let q = 0; q < n; q++) {
    const f = lo * (hi / lo) ** ((q + rnd()) / n), a = rnd() * Math.PI, i = Math.round(Math.cos(a) * f * 1.5), j = Math.round(Math.sin(a) * f), l = Math.hypot(i / 1.5, j) || 1, ph = rnd() * 6.2832, amp = Math.min(1, (hi * .6 / l) ** 1.5), gx = i / 1.5 / l * amp, gy = j / l * amp, cx = new Float32Array(w), sx = new Float32Array(w);
    for (let x = 0; x < w; x++) { const t = 6.283185 * i * (x + .5) / w; cx[x] = Math.cos(t); sx[x] = Math.sin(t); }
    for (let y = 0, o = 0; y < h; y++) { const t = 6.283185 * j * (y + .5) / h + ph, cy = Math.cos(t), sy = Math.sin(t); for (let x = 0; x < w; x++, o++) { const v = cx[x] * cy - sx[x] * sy; A[o] += v * gx; B[o] += v * gy; } } }
  let e = 0; for (let o = 0; o < w * h; o++) e += A[o] ** 2 + B[o] ** 2; const k = 255 / 7 / Math.sqrt(e / (w * h) / 2), out = new Uint8ClampedArray(W * H * 4).fill(127);
  for (let y = 0, o = 0; y < H; y++) { const v = y / 2 - .25 + h, y0 = Math.floor(v), b = v - y0, r0 = (y0 % h) * w, r1 = ((y0 + 1) % h) * w; for (let x = 0; x < W; x++, o += 4) { const u = x / 2 - .25 + w, x0 = Math.floor(u), a = u - x0, c0 = x0 % w, c1 = (x0 + 1) % w, p = (1 - a) * (1 - b), q = a * (1 - b), r = (1 - a) * b, t = a * b;
    out[o] = 127.5 + k * (A[r0 + c0] * p + A[r0 + c1] * q + A[r1 + c0] * r + A[r1 + c1] * t); out[o + 1] = 127.5 + k * (B[r0 + c0] * p + B[r0 + c1] * q + B[r1 + c0] * r + B[r1 + c1] * t); } }
  return new Uint8Array(out.buffer);
}
/** the same noise as a plain 2D texture (uMacroTex), for shaders outside the family, e.g. glass */
export function macroTexture(N = 256, px = macroNoise(N, N, N)) { const t = new THREE.DataTexture(px, N, N); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.generateMipmaps = true; t.needsUpdate = true; return t; }
