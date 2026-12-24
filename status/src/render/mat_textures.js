// Texture arrays of the material system: albedo (sRGB), normal, arh. One layer per texture set, filled while the app runs.
// KTX2 -> BC7 / ASTC / ETC2 / BC1 (whatever the GPU has) -> compressedTexSubImage3D into an immutable GL array, without keeping CPU copies.
// Missing sets keep layer -1 in the material table (flat colour); a set whose format differs is transcoded again to the format of the array.
import * as THREE from 'three';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { G } from './globals.js';

const KINDS = ['albedo', 'normal', 'arh'], UNI = { albedo: 'uAlbedoArr', normal: 'uNormalArr', arh: 'uArhArr' };

export function createTextureArrays(ctx, sets, onReady) {
  const only = ctx.params?.get('texsets')?.split(','); if (only) sets = new Set([...sets].filter(s => only.includes(s))); // ?texsets=a,b: small arrays for tests on machines without much memory
  const { renderer, assets } = ctx, gl = renderer.getContext(), utils = new THREE.WebGLUtils(gl, renderer.extensions), aniso = renderer.extensions.get('EXT_texture_filter_anisotropic');
  const order = [...sets].sort(), layer = new Map(order.map((s, i) => [s, i])), arrays = {}, state = new Map(), stats = { bytes: 0, sets: 0, missing: [], layers: order.length }; let forced = null, active = 0; const queue = [];
  let lost = false; const wanted = new Set();
  for (const k of KINDS) { const t = new THREE.ExternalTexture(null); t.isDataArrayTexture = true; t.name = 'arr:' + k; arrays[k] = { tex: t, gl: null, format: 0, size: 0, levels: 0, block: 4 }; G[UNI[k]].value = t; }

  const blockBytes = f => ([THREE.RGB_ETC2_Format, THREE.RGB_ETC1_Format, THREE.RGBA_S3TC_DXT1_Format, THREE.RGB_S3TC_DXT1_Format].includes(f) ? 8 : 16);
  const internal = (f, srgb) => (f === THREE.RGBAFormat ? (srgb ? gl.SRGB8_ALPHA8 : gl.RGBA8) : utils.convert(f, srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace));
  function allocate(a, k, format, size) {
    a.format = format; a.size = size; a.levels = Math.floor(Math.log2(size)) + 1; a.gl = gl.createTexture(); const T = gl.TEXTURE_2D_ARRAY, S = renderer.state;
    S.activeTexture(gl.TEXTURE0); S.bindTexture(T, a.gl); gl.texStorage3D(T, a.levels, internal(format, k === 'albedo'), size, size, Math.max(1, order.length));
    gl.texParameteri(T, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(T, gl.TEXTURE_MAG_FILTER, gl.LINEAR); gl.texParameteri(T, gl.TEXTURE_WRAP_S, gl.REPEAT); gl.texParameteri(T, gl.TEXTURE_WRAP_T, gl.REPEAT);
    const q = ctx.quality.name; if (aniso) gl.texParameterf(T, aniso.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(renderer.capabilities.getMaxAnisotropy(), q === 'low' ? 2 : q === 'medium' ? 4 : k === 'arh' ? 4 : 8));
    a.tex.sourceTexture = a.gl; let b = 0; for (let l = 0; l < a.levels; l++) { const s = Math.max(1, size >> l); b += format === THREE.RGBAFormat ? s * s * 4 : Math.ceil(s / 4) ** 2 * blockBytes(format); } stats.bytes += b * order.length;
  }
  /** loader restricted to one target format (only created when a file does not match its array) */
  function forcedLoader(format) {
    if (!forced) forced = new Map(); if (forced.has(format)) return forced.get(format);
    const l = (assets.packedLoader || (x => x))(new KTX2Loader()).setTranscoderPath(assets.ktx2.transcoderPath); l.workerConfig = { astcSupported: format === THREE.RGBA_ASTC_4x4_Format, astcHDRSupported: false, etc1Supported: false, etc2Supported: format === THREE.RGB_ETC2_Format || format === THREE.RGBA_ETC2_EAC_Format, dxtSupported: format === THREE.RGBA_S3TC_DXT1_Format || format === THREE.RGBA_S3TC_DXT5_Format, bptcSupported: format === THREE.RGBA_BPTC_Format, pvrtcSupported: false };
    forced.set(format, l); return l;
  }
  async function loadOne(set, k) {
    const url = assets.url(`assets/tex/${set}/${k}.ktx2`), a = arrays[k]; let t = await assets.ktx2.loadAsync(url); if (lost) return false;
    const max = Math.min(ctx.quality.texSize || 1024, t.format === THREE.RGBAFormat || (k !== 'albedo' && ctx.quality.name === 'medium') ? 512 : 4096); // medium tier: only the colour keeps 1024 px, which halves the memory
    if (!a.gl) { const m = t.mipmaps.find(m => m.width <= max) || t.mipmaps[t.mipmaps.length - 1]; allocate(a, k, t.format, m.width); }
    if (t.format !== a.format) { t.dispose(); t = await forcedLoader(a.format).loadAsync(url); if (t.format !== a.format) { console.warn(`textures: ${set}/${k} cannot be stored in the shared array (format ${t.format} instead of ${a.format})`); return false; } }
    const first = t.mipmaps.findIndex(m => m.width === a.size); if (first < 0 || t.mipmaps[0].width !== t.mipmaps[0].height) { console.warn(`textures: ${set}/${k} is ${t.mipmaps[0].width}x${t.mipmaps[0].height}, expected square >= ${a.size}`); return false; }
    const S = renderer.state, T = gl.TEXTURE_2D_ARRAY, l = layer.get(set), f = internal(a.format, k === 'albedo'); S.activeTexture(gl.TEXTURE0); S.bindTexture(T, a.gl);
    renderer.state.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); renderer.state.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); renderer.state.pixelStorei(gl.UNPACK_ALIGNMENT, 4);
    for (let i = 0; i < a.levels; i++) {
      const m = t.mipmaps[Math.min(first + i, t.mipmaps.length - 1)], s = Math.max(1, a.size >> i); if (m.width !== s) break; // incomplete chain: the last levels stay black, never reached in practice
      if (a.format === THREE.RGBAFormat) gl.texSubImage3D(T, i, 0, 0, l, s, s, 1, gl.RGBA, gl.UNSIGNED_BYTE, m.data); else gl.compressedTexSubImage3D(T, i, 0, 0, l, s, s, 1, f, m.data);
    }
    t.mipmaps.length = 0; t.dispose(); return true;
  }
  async function load(set) { // all three maps, or none: a half-textured surface looks worse than a flat one (arh alone may be absent)
    const r = await Promise.all(KINDS.map(k => loadOne(set, k).catch(e => { if (!/404|not found/i.test(String(e?.message || e?.response?.status || e))) console.warn(`textures: ${set}/${k}`, e?.message || e); return false; })));
    if (r[0] && r[1] && r[2]) { state.set(set, 'ready'); stats.sets++; onReady(set, layer.get(set)); } else { state.set(set, 'missing'); stats.missing.push(set); }
  }
  function pump() { while (active < 4 && queue.length) { const s = queue.shift(); active++; assets.track('texset:' + s, () => load(s)).catch(e => console.warn('textures', s, e)).finally(() => { active--; pump(); }); } }
  /** ask for a set (idempotent); front = visible now */
  function request(set, front = false) { if (!layer.has(set)) return; wanted.add(set); if (state.has(set)) { if (front && state.get(set) === 'queued') { const i = queue.indexOf(set); if (i > 0) { queue.splice(i, 1); queue.unshift(set); } } return; } state.set(set, 'queued'); front ? queue.unshift(set) : queue.push(set); pump(); }
  ctx.canvas?.addEventListener('webglcontextrestored', () => { stats.bytes = 0; stats.sets = 0; for (const k of KINDS) arrays[k].gl = null; state.clear(); queue.length = 0; for (const s of wanted) request(s); });
  return { request, layer, arrays, stats, isReady: s => state.get(s) === 'ready', ready: () => [...state].filter(([, v]) => v === 'ready').map(([k]) => k) };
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
/** the same noise as a plain 2D texture (uMacroTex), for shaders outside the family, e.g. glass */
export function macroTexture(N = 256) { const t = new THREE.DataTexture(macroNoise(N, N, N), N, N); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.generateMipmaps = true; t.needsUpdate = true; return t; }
