// Baked transfer light (CONTRACT.md section 6): lightmap atlases T0-T3 per level and layout variant, irradiance volume for furniture.
// Everything is optional: without assets/bake/manifest.json the analytic light in glsl/uber_light.glsl.js stays active.
//
// manifest.json (schema "status-bake/1"):
//   lightmaps: { "<level id, or chunk name for exteriors>": { scale: { A: [s0,s1,s2,s3], B: […] }, low: { size: 512, A: [T0,T1,T2,T3], B: […] }, high: { size: 2048, A: […], B: […] } } | "<other level>" }
//     files: .ktx2 (linear, RGBA) or .bin (raw RGBA8, rows from v = 0 up); value = (texel / 255)² · scale; B optional (falls back to A)
//     tint: { A: [[r,g,b], [r,g,b]], B: … } colour of the daylight (T0, T1, T2) after glass and room surfaces, luminance 1; T3.a (linear, no scale) mixes the two; missing = white. T3.rgb already holds colour and strength of the lamp rows
//     blocks of 4 x 4 texels at 2048 belong to one chart: mip levels below 512 px would mix strangers and are left out
//   volume: { file: "volume.bin", levels: ["L00", …], origin: [x, y], step: 1.5, size: [nx, ny], heights: [0.6, 1.8] evenly spaced, scale: [15 numbers], tint: [[r,g,b] per level] for the daylight channels }
//     bytes: for level, height, y, x: 15 channels (T0 +x +y -x -y, zenith, sun keys 0-6, lamp r g b) x 4 bytes [c0, c1x, c1y, c1z] (B axes)
//     irradiance per unit of the channel towards n = c0 + c1·n with c0 = (b0 / 255)² · scale[channel], c1 = c0 · (b / 127.5 - 1) · 1.5
import * as THREE from 'three';
import { G } from './globals.js';
const half = THREE.DataUtils.toHalfFloat;

export async function createBake(ctx, U) {
  const { assets, renderer } = ctx, gl = renderer.getContext(), utils = new THREE.WebGLUtils(gl, renderer.extensions), base = 'assets/bake/', man = await assets.jsonOpt(base + 'manifest.json'), out = { manifest: man, bytes: 0, low: [], high: null, setHigh: () => {}, update() {}, volume: null, holder: () => null };
  if (!man) return out; const maps = man.lightmaps || {}, resolve = id => (typeof maps[id] === 'string' ? maps[maps[id]] : maps[id]), src = id => (typeof maps[id] === 'string' ? maps[id] : id), ids = [...ctx.levels.levels.map(l => l.id)]; for (const k of Object.keys(maps)) if (!ids.includes(k)) ids.push(k); // level ids first, then exterior chunks ('ground', 'site', 'roof')
  /** uniforms shared by all materials of one level or chunk: lm (x 1 = baked, y first layer), tex, scale, tint */
  const holders = ids.map(() => ({ lm: new THREE.Vector4(), tex: { value: null }, scale: { value: Array.from({ length: 8 }, () => new THREE.Vector4(1, 1, 1, 1)) }, tint: { value: Array.from({ length: 4 }, () => new THREE.Vector3(1, 1, 1)) } })); out.holder = id => (resolve(id) ? holders[ids.indexOf(id)] : null);

  const loadMap = async (file, size) => { if (file.endsWith('.bin')) { const b = await assets.bin(base + file); return { format: THREE.RGBAFormat, mips: [{ width: size, height: size, data: new Uint8Array(b) }] }; } const t = await assets.ktx2.loadAsync(assets.url(base + file)); return { format: t.format, mips: t.mipmaps?.length ? t.mipmaps : [t.image] }; };
  function arrayTexture(size, layers, first) { // immutable array sized like the first map
    const raw = first.format === THREE.RGBAFormat, levels = Math.min(Math.max(1, Math.floor(Math.log2(size / 512)) + 1), raw ? 99 : first.mips.length), t = gl.createTexture(), T = gl.TEXTURE_2D_ARRAY, S = renderer.state, f = raw ? gl.RGBA8 : utils.convert(first.format, THREE.NoColorSpace); S.activeTexture(gl.TEXTURE0); S.bindTexture(T, t); gl.texStorage3D(T, levels, f, size, size, layers);
    gl.texParameteri(T, gl.TEXTURE_MIN_FILTER, levels > 1 ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR); gl.texParameteri(T, gl.TEXTURE_MAG_FILTER, gl.LINEAR); gl.texParameteri(T, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(T, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    const ext = new THREE.ExternalTexture(t); ext.isDataArrayTexture = true; out.bytes += size * size * layers * (raw ? 4 : 1) * (levels > 1 ? 1.33 : 1);
    return { ext, tex: t, size, format: first.format, f, raw, put(layer, m) { if (m.format !== first.format) throw new Error('lightmap formats differ'); S.activeTexture(gl.TEXTURE0); S.bindTexture(T, t); for (const [k, v] of [[gl.UNPACK_FLIP_Y_WEBGL, false], [gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false], [gl.UNPACK_ALIGNMENT, 4]]) S.pixelStorei(k, v); const n = raw ? 1 : Math.min(levels, m.mips.length); for (let i = 0; i < n; i++) { const w = Math.max(1, size >> i); if (raw) gl.texSubImage3D(T, i, 0, 0, layer, w, w, 1, gl.RGBA, gl.UNSIGNED_BYTE, m.mips[i].data); else gl.compressedTexSubImage3D(T, i, 0, 0, layer, w, w, 1, f, m.mips[i].data); } }, finish() { if (raw) { S.activeTexture(gl.TEXTURE0); S.bindTexture(T, t); gl.generateMipmap(T); } }, dispose() { gl.deleteTexture(t); } };
  }
  const setScale = (h, d) => { for (let v = 0; v < 2; v++) { const c = d.tint?.[v ? 'B' : 'A'] || d.tint?.A || [[1, 1, 1], [1, 1, 1]]; h.tint.value[v * 2].fromArray(c[0]); h.tint.value[v * 2 + 1].fromArray(c[1]); const s = d.scale?.[v ? 'B' : 'A'] || d.scale?.A || [1, 1, 1, 1]; for (let k = 0; k < 4; k++) Array.isArray(s[k]) ? h.scale.value[v * 4 + k].fromArray(s[k]) : h.scale.value[v * 4 + k].setScalar(s[k]); } };
  const load8 = async (d, res, target, first) => { const q = d[res]; for (let v = 0; v < 2; v++) { const files = q[v ? 'B' : 'A'] || q.A; const ms = await Promise.all(files.map(f => loadMap(f, q.size))); if (!target.a) target.a = arrayTexture(q.size, target.layers, ms[0]); ms.forEach((m, k) => target.a.put(first + v * 4 + k, m)); } };

  // ---------- low resolution, all levels in one array
  const uniq = [...new Set(ids.filter(id => resolve(id)?.low).map(src))], low = { a: null, layers: uniq.length * 8 };
  if (uniq.length) assets.track('bake:low', async () => { for (const [i, id] of uniq.entries()) try { await load8(maps[id], 'low', low, i * 8); } catch (e) { ctx.report?.('bake ' + id, e); } low.a?.finish(); ids.forEach((id, l) => { const i = uniq.indexOf(src(id)); if (i < 0 || !low.a) return; const h = holders[l]; setScale(h, resolve(id)); h.tex.value = low.a.ext; h.lm.set(1, i * 8, 0, 0); h.low = [low.a.ext, i * 8]; out.low.push(id); }); ctx.pipeline?.history?.soften?.(); });
  // ---------- high resolution for the level the camera is in
  let want = null; out.setHigh = async l => {
    const id = l >= 0 ? ids[l] : null; if (want === id) return; want = id; const old = out.high; if (old) { const h = holders[old.level]; if (h.low) { h.tex.value = h.low[0]; h.lm.set(1, h.low[1], 0, 0); } else h.lm.x = 0; old.a.dispose(); out.high = null; }
    if (!id || !resolve(id)?.high || resolve(id).high.size > (ctx.quality.lmHi || 2048)) return; const t = { a: null, layers: 8 }; await load8(resolve(id), 'high', t, 0).catch(e => ctx.report?.('bake ' + id, e)); if (!t.a) return; if (want !== id) { t.a.dispose(); return; } t.a.finish(); const h = holders[l]; setScale(h, resolve(id)); h.tex.value = t.a.ext; h.lm.set(1, 0, 0, 0); out.high = { level: l, a: t.a };
  };
  // ---------- irradiance volume: transfer probes are combined with the current light on the CPU, RGBA16F 3D textures on the GPU: c0 + c1.xyz of daylight for r, g, b, and the lamps
  if (man.volume) assets.track('bake:volume', async () => {
    const v = man.volume, bytes = new Uint8Array(await assets.bin(base + v.file)), [nx, ny] = v.size, nh = v.heights.length, nl = v.levels.length, n = nx * ny * nh, CH = 15, tex = [0, 1, 2, 3].map(() => { const t = new THREE.Data3DTexture(new Uint16Array(n * nl * 4), nx, ny, nh * nl); t.format = THREE.RGBAFormat; t.type = THREE.HalfFloatType; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t; });
    U.uVol.value = tex; U.uVolXf.value.set(v.origin[0], v.origin[1], 1 / (v.step * nx), 1 / (v.step * ny)); U.uVolH.value.set(v.heights[0], nh > 1 ? 1 / (v.heights[1] - v.heights[0]) : 0, nh, nl * nh); ctx.levels.levels.forEach((l, i) => { U.uVolLevel.value[i] = v.levels.indexOf(src(l.id)) >= 0 ? v.levels.indexOf(src(l.id)) : v.levels.indexOf(l.id); });
    const w = new Float32Array(CH * 3), sig = { k: '' }; let cursor = nl;
    for (let p = 0; p < n * nl; p++) { let up = 0, sum = 0; for (let c = 0; c < 3; c++) { const b = (p * CH + 12 + c) * 4, q = (bytes[b] / 255) ** 2 * v.scale[12 + c]; tex[3].image.data[p * 4 + c] = half(q); up += q * 1.5 * (bytes[b + 3] / 127.5 - 1); sum += q; } tex[3].image.data[p * 4 + 3] = half(sum > 0 ? up / sum : 0); } // lamps stay separate: the office dimmer scales them in the vertex shader
    out.volume = { textures: tex, step() { // after the light changed: as many levels per frame as fit into 3 ms
      const g = G, a = g.uSkyLow.value, z = g.uSkyZen.value, s = g.uSunE.value, K = g.uSunKeys.value, k = `${z.x.toExponential(3)}|${s.x.toFixed(3)}|${s.z.toFixed(3)}|${K.join()}|${a[0].x.toExponential(3)}`; if (k !== sig.k) { sig.k = k; cursor = 0; for (let c = 0; c < 3; c++) { const q = ['x', 'y', 'z'][c]; for (let i = 0; i < 4; i++) w[i * 3 + c] = a[i][q]; w[12 + c] = z[q]; for (let i = 0; i < 7; i++) w[15 + i * 3 + c] = K[i] * s[q]; } }
      if (cursor >= nl) return; for (const t0 = performance.now(); cursor < nl && performance.now() - t0 < 3;) { const l = cursor++, o0 = l * n, tint = v.tint?.[l] || [1, 1, 1]; for (let p = 0; p < n; p++) for (let c = 0; c < 3; c++) { let c0 = 0, x = 0, y = 0, zz = 0; for (let h = 0; h < 12; h++) { const e = w[h * 3 + c] * tint[c]; if (e === 0) continue; const b = ((o0 + p) * CH + h) * 4, q = (bytes[b] / 255) ** 2 * v.scale[h] * e, r = q * 1.5; c0 += q; x += r * (bytes[b + 1] / 127.5 - 1); y += r * (bytes[b + 2] / 127.5 - 1); zz += r * (bytes[b + 3] / 127.5 - 1); } const d = tex[c].image.data, o = (o0 + p) * 4; d[o] = half(c0); d[o + 1] = half(x); d[o + 2] = half(zz); d[o + 3] = half(-y); } } // B axes -> world axes
      if (cursor === nl) { for (let c = 0; c < 3; c++) tex[c].needsUpdate = true; ctx.pipeline?.history?.soften?.(); } } };
    U.uVolOn.value = 1;
  }).catch(e => ctx.report?.('bake volume', e));
  out.update = () => out.volume?.step(); return out;
}
