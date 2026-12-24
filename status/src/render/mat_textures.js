// Texture arrays of the material system: albedo (sRGB), normal, arh. One layer per texture set, filled while the app runs.
// KTX2 -> BC7 / ASTC / ETC2 / BC1 (whatever the GPU has) -> compressedTexSubImage3D into an immutable GL array, without keeping CPU copies.
// Colour and arh are ETC1S files: BC1 or ETC2 (4 bits per texel) hold them as well as BC7 would (measured: error 2.3 instead of 1.9 of 255 for oak, 4.6 and 4.6 for carpet), so all three maps can have
// 1024 px on medium too: 2.8 MB per set. Only a GPU without either of them pays 4.2 MB and gets arh in 512 px on medium.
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

  const cfg = assets.ktx2.workerConfig || {}, bc1 = !!cfg.dxtSupported && !cfg.etc2Supported && !cfg.etc1Supported && renderer.extensions.has('WEBGL_compressed_texture_s3tc_srgb') && ctx.params?.get('bc1') !== '0'; // where the loader itself would take BC7
  const blockBytes = f => ([THREE.RGB_ETC2_Format, THREE.RGB_ETC1_Format, THREE.RGBA_S3TC_DXT1_Format, THREE.RGB_S3TC_DXT1_Format].includes(f) ? 8 : 16);
  const internal = (f, srgb) => (f === THREE.RGBAFormat ? (srgb ? gl.SRGB8_ALPHA8 : gl.RGBA8) : utils.convert(f, srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace));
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
    const l = (assets.packedLoader || (x => x))(new KTX2Loader()).setTranscoderPath(assets.ktx2.transcoderPath); l.setWorkerLimit?.(2); l.workerConfig = { astcSupported: format === THREE.RGBA_ASTC_4x4_Format, astcHDRSupported: false, etc1Supported: false, etc2Supported: format === THREE.RGB_ETC2_Format || format === THREE.RGBA_ETC2_EAC_Format, dxtSupported: format === THREE.RGBA_S3TC_DXT1_Format || format === THREE.RGBA_S3TC_DXT5_Format, bptcSupported: format === THREE.RGBA_BPTC_Format, pvrtcSupported: false };
    forced.set(format, l); return l;
  }
  async function loadOne(set, k) {
    const url = assets.url(`assets/tex/${set}/${k}.ktx2`), a = arrays[k]; let t = await (bc1 && k !== 'normal' ? forcedLoader(THREE.RGBA_S3TC_DXT1_Format) : assets.ktx2).loadAsync(url); if (lost) return false;
    const max = Math.min(ctx.quality.texSize || 1024, t.format === THREE.RGBAFormat || (k === 'arh' && blockBytes(t.format) > 8 && ctx.quality.name === 'medium') ? 512 : 4096);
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
    if (r[0] && r[1] && r[2]) { state.set(set, 'ready'); stats.sets++; onReady(set, layer.get(set)); ctx.pipeline?.history?.soften?.(); } else { state.set(set, 'missing'); stats.missing.push(set); }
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
export function macroTexture(N = 256) { const t = new THREE.DataTexture(macroNoise(N, N, N), N, N); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.generateMipmaps = true; t.needsUpdate = true; return t; }
