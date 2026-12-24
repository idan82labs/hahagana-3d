// Baked transfer light (CONTRACT.md section 6): lightmap atlases T0-T3 per level and layout variant, irradiance volume for furniture.
// Everything is optional: without assets/bake/manifest.json the analytic light in glsl/uber_light.glsl.js stays active, and so does it for every level, variant or model without a fitting map.
//
// manifest.json (schema "status-bake/1"):
//   lightmaps: { "<level id, or chunk name for exteriors>": { lm: { size: 1024, low: 512, A: [files], B: [files] }, scale: { A: [s0,s1,s2,s3], B: [...] }, tint, single, geo } | "<other level>" }
//     lm: compact maps, unpacked by bake_codec.js; value = (texel / 255)^2 * scale. A = furnished as planned, B = bare floor (offices without layout and "open"); a missing variant gets the analytic light, single: true = one map for both
//     tint: { A: [[r,g,b], [r,g,b]], B: ... } colour of the daylight (T0, T1, T2) after glass and room surfaces, luminance 1; T3.a (linear, no scale) mixes the two; missing = white. T3.rgb already holds colour and strength of the lamp rows
//     furnished: true: map A was baked with the furniture of the plan, so the shade below desks and cabinets is in it
//     geo: { file: id } the atlas each map was made for, see fits(). blocks of 4 x 4 texels at 2048 belong to one chart: mip levels below 512 px would mix strangers and are left out
//   volume: { file: "volume.bin", levels: ["L00", ...], origin: [x, y], step: 1.5, size: [nx, ny], heights: [0.6, 1.8] evenly spaced, scale: [15 numbers], tint: [[r,g,b] per level] for the daylight channels, tints: "volume_tint.bin" }
//     tints: the same per probe, 4 bytes each in the order of the probes: r, g, b * 80 (luminance 1), 0. Deep in a storey the light has gone over wood and warm floors, one colour per level would make things there blue
//     bytes: for level, height, y, x: 15 channels (T0 +x +y -x -y, zenith, sun keys 0-6, lamp r g b) x 4 bytes [c0, c1x, c1y, c1z] (B axes)
//     irradiance per unit of the channel towards n = c0 + c1.n with c0 = (b0 / 255)^2 * scale[channel], c1 = c0 * (b / 127.5 - 1) * 1.5
import * as THREE from 'three';
import { G } from './globals.js';
import { createBakeLoader } from './bake_codec.js';
const half = THREE.DataUtils.toHalfFloat;

export async function createBake(ctx, U) {
  const { assets, renderer } = ctx, gl = renderer.getContext(), T = gl.TEXTURE_2D_ARRAY, base = 'assets/bake/', man = await assets.jsonOpt(base + 'manifest.json'), out = { manifest: man, bytes: 0, low: [], high: null, setHigh: () => {}, update() {}, volume: null, holder: () => null, fits: () => false };
  if (!man) return out; const maps = man.lightmaps || {}, src = id => (typeof maps[id] === 'string' ? maps[id] : id), entry = id => maps[src(id)], ids = [...ctx.levels.levels.map(l => l.id)]; for (const k of Object.keys(maps)) if (!ids.includes(k)) ids.push(k); // level ids first, then exterior chunks ('ground', 'site', 'roof')
  /** uniforms shared by all materials of one level or chunk: lm (x variants that have a map: 1 A, 2 B, 3 both; y first layer; z layers from A to B; w 1: A holds the furniture), tex, scale, tint */
  const holders = ids.map(() => ({ lm: new THREE.Vector4(), tex: { value: null }, scale: { value: Array.from({ length: 8 }, () => new THREE.Vector4(1, 1, 1, 1)) }, tint: { value: Array.from({ length: 4 }, () => new THREE.Vector3(1, 1, 1)) } })); out.holder = id => (entry(id) ? holders[ids.indexOf(id)] : null);
  /** was the map of level `id` made for this model? layouts = asset.extras.lightmap.id of its GLB, { level: id of the atlas }. A model with another atlas spoils map A of the whole storey (its walls threw other shadows); map B, the bare floor, stays good for the others. A model that names no atlas was built again and not unwrapped yet: only that one goes without its map */
  const told = new Set(), spoiled = new Set(); out.fits = (id, layouts, name = '') => { const e = entry(id), want = Object.values(e?.geo || {}); if (!e) return false; const have = layouts?.[id] ?? layouts?.[src(id)]; if (!want.length || want.includes(have)) return true; if (have && !e.single && !spoiled.has(src(id))) { spoiled.add(src(id)); ids.forEach((q, l) => { if (src(q) === src(id)) { const m = holders[l].lm; m.x = m.x === 3 ? 2 : m.x & 2; } }); } const k = `${id} ${have}`; if (!told.has(k)) { told.add(k); console.warn(`light maps ${id}: ${name || 'a model'} ${have ? `has another atlas (${have})` : 'does not name its atlas'}, it gets the analytic light`); } return false; };

  const codec = ctx.bakeCodec || createBakeLoader(assets, man, base), variants = e => ['A', 'B'].filter(v => e.lm[v]?.length);
  function arrayTexture(size, layers) {
    const levels = Math.max(1, Math.floor(Math.log2(size / 512)) + 1), tex = gl.createTexture(), S = renderer.state, bind = () => { S.activeTexture(gl.TEXTURE0); S.bindTexture(T, tex); }; bind(); gl.texStorage3D(T, levels, gl.RGBA8, size, size, layers);
    gl.texParameteri(T, gl.TEXTURE_MIN_FILTER, levels > 1 ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR); gl.texParameteri(T, gl.TEXTURE_MAG_FILTER, gl.LINEAR); gl.texParameteri(T, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(T, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    const ext = new THREE.ExternalTexture(tex), bytes = size * size * layers * 4 * (levels > 1 ? 1.33 : 1); ext.isDataArrayTexture = true; out.bytes += bytes;
    return { ext, size, finish() { if (levels > 1) { bind(); gl.generateMipmap(T); } }, dispose() { gl.deleteTexture(tex); out.bytes -= bytes; },
      put(layer, data) { bind(); for (const [k, v] of [[gl.UNPACK_FLIP_Y_WEBGL, false], [gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false], [gl.UNPACK_ALIGNMENT, 4]]) S.pixelStorei(k, v); gl.texSubImage3D(T, 0, 0, 0, layer, size, size, 1, gl.RGBA, gl.UNSIGNED_BYTE, data); } };
  }
  /** unpacks the variants of one level one after the other into layers first, first + 4 */
  async function fill(id, a, first, alive = () => true) { for (const [n, v] of variants(entry(id)).entries()) { const m = await codec.loadMap(src(id), v, a.size); if (!alive()) return false; if (m.width !== a.size) throw new Error(`light map of ${m.width} px, expected ${a.size}`); m.layers.forEach((q, k) => a.put(first + n * 4 + k, q)); } return true; }
  function show(h, id, a, first) {
    const e = entry(id), V = variants(e); for (let v = 0; v < 2; v++) { const k = 'AB'[v], c = e.tint?.[k] || e.tint?.[V[0]] || [[1, 1, 1], [1, 1, 1]], s = e.scale?.[k] || e.scale?.[V[0]] || [1, 1, 1, 1]; c.forEach((q, i) => h.tint.value[v * 2 + i].fromArray(q)); for (let i = 0; i < 4; i++) Array.isArray(s[i]) ? h.scale.value[v * 4 + i].fromArray(s[i]) : h.scale.value[v * 4 + i].setScalar(s[i]); }
    h.tex.value = a.ext; h.lm.set(e.single ? 3 : (V.includes('A') && !spoiled.has(src(id)) ? 1 : 0) + (V.includes('B') ? 2 : 0), first, V.length > 1 ? 4 : 0, e.furnished ? 1 : 0); ctx.pipeline?.history?.soften?.();
  }

  // ---------- low resolution: one array per size for all levels, a level is lit by its map as soon as that is there
  const uniq = [...new Set(ids.filter(id => entry(id)?.lm).map(src))], bySize = new Map(); for (const id of uniq) { const q = bySize.get(maps[id].lm.low) || bySize.set(maps[id].lm.low, []).get(maps[id].lm.low); q.push(id); }
  if (uniq.length) assets.track('bake:low', async () => { for (const [size, list] of bySize) { const a = arrayTexture(size, list.reduce((s, id) => s + variants(maps[id]).length * 4, 0)); let at = 0; for (const id of list) { const first = at; at += variants(maps[id]).length * 4; try { await fill(id, a, first); a.finish(); ids.forEach((q, l) => { if (src(q) !== id) return; const h = holders[l]; h.low = [a, first]; if (out.high?.level !== l) show(h, q, a, first); out.low.push(q); }); } catch (e) { ctx.report?.('light maps ' + id, e); } } } });
  // ---------- high resolution for the level the camera is in
  let want = null, turn = 0; const back = l => { const h = holders[l]; h.low ? show(h, ids[l], ...h.low) : h.lm.set(0, 0, 0, 0); };
  out.setHigh = async l => {
    const id = l >= 0 ? ids[l] : null; if (want === id) return; want = id; const mine = ++turn, old = out.high; if (old && id && src(ids[old.level]) === src(id)) { back(old.level); old.level = l; show(holders[l], id, old.a, 0); return; } if (old) { out.high = null; back(old.level); old.a.dispose(); }
    const q = id && entry(id)?.lm; if (!q || q.size <= q.low) return; let size = q.size; while (size > (ctx.quality.lmHi || 2048)) size /= 2; if (size <= q.low) return;
    const a = arrayTexture(size, variants(entry(id)).length * 4), ok = await fill(id, a, 0, () => turn === mine).catch(e => { ctx.report?.('light maps ' + id, e); return false; }); if (!ok || turn !== mine) { a.dispose(); return; } a.finish(); show(holders[l], id, a, 0); out.high = { level: l, a };
  };
  // ---------- irradiance volume: transfer probes are combined with the current light on the CPU, RGBA16F 3D textures on the GPU: c0 + c1.xyz of daylight for r, g, b, and the lamps
  if (man.volume) assets.track('bake:volume', async () => {
    const v = man.volume, [raw, col] = await Promise.all([assets.bin(base + v.file), v.tints ? assets.bin(base + v.tints).catch(e => { ctx.report?.('bake volume tints', e); return null; }) : null]), bytes = new Uint8Array(raw), tints = col && col.byteLength * 15 === raw.byteLength ? new Uint8Array(col) : null, [nx, ny] = v.size, nh = v.heights.length, nl = v.levels.length, n = nx * ny * nh, CH = 15, tex = [0, 1, 2, 3].map(() => { const t = new THREE.Data3DTexture(new Uint16Array(n * nl * 4), nx, ny, nh * nl); t.format = THREE.RGBAFormat; t.type = THREE.HalfFloatType; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t; });
    U.uVol.value = tex; U.uVolXf.value.set(v.origin[0], v.origin[1], 1 / (v.step * nx), 1 / (v.step * ny)); U.uVolH.value.set(v.heights[0], nh > 1 ? 1 / (v.heights[1] - v.heights[0]) : 0, nh, nl * nh); ctx.levels.levels.forEach((l, i) => { U.uVolLevel.value[i] = v.levels.indexOf(src(l.id)) >= 0 ? v.levels.indexOf(src(l.id)) : v.levels.indexOf(l.id); });
    const w = new Float32Array(CH * 3), sig = { k: '' }; let cursor = nl;
    for (let p = 0; p < n * nl; p++) { let up = 0, sum = 0; for (let c = 0; c < 3; c++) { const b = (p * CH + 12 + c) * 4, q = (bytes[b] / 255) ** 2 * v.scale[12 + c]; tex[3].image.data[p * 4 + c] = half(q); up += q * 1.5 * (bytes[b + 3] / 127.5 - 1); sum += q; } tex[3].image.data[p * 4 + 3] = half(sum > 0 ? up / sum : 0); } // lamps stay separate: the office dimmer scales them in the vertex shader
    out.volume = { textures: tex, step() { // after the light changed: as many levels per frame as fit into 3 ms. A round is finished with the light it began with, then the next one starts: under a running clock it would never get to its end otherwise
      if (cursor >= nl) { const a = G.uSkyLow.value, z = G.uSkyZen.value, s = G.uSunE.value, K = G.uSunKeys.value, k = `${z.x.toExponential(3)}|${s.x.toFixed(3)}|${s.z.toFixed(3)}|${K.join()}|${a[0].x.toExponential(3)}`; if (k === sig.k) return; sig.k = k; cursor = 0; for (let c = 0; c < 3; c++) { const q = ['x', 'y', 'z'][c]; for (let i = 0; i < 4; i++) w[i * 3 + c] = a[i][q]; w[12 + c] = z[q]; for (let i = 0; i < 7; i++) w[15 + i * 3 + c] = K[i] * s[q]; } }
      const whole = ctx.deterministic || U.uVolOn.value < .5; // pictures with a fixed number of frames; the first round (until then the rooms are worked out from their windows)
      for (const t0 = performance.now(); cursor < nl && (whole || performance.now() - t0 < 3);) { const l = cursor++, o0 = l * n, one = v.tint?.[l] || [1, 1, 1]; for (let p = 0; p < n; p++) for (let c = 0; c < 3; c++) { let c0 = 0, x = 0, y = 0, zz = 0; const tint = tints ? tints[(o0 + p) * 4 + c] / 80 : one[c]; for (let h = 0; h < 12; h++) { const e = w[h * 3 + c] * tint; if (e === 0) continue; const b = ((o0 + p) * CH + h) * 4, q = (bytes[b] / 255) ** 2 * v.scale[h] * e, r = q * 1.5; c0 += q; x += r * (bytes[b + 1] / 127.5 - 1); y += r * (bytes[b + 2] / 127.5 - 1); zz += r * (bytes[b + 3] / 127.5 - 1); } const d = tex[c].image.data, o = (o0 + p) * 4; d[o] = half(c0); d[o + 1] = half(x); d[o + 2] = half(zz); d[o + 3] = half(-y); } } // B axes -> world axes
      if (cursor === nl) { U.uVolOn.value = 1; for (let c = 0; c < 3; c++) tex[c].needsUpdate = true; ctx.pipeline?.history?.soften?.(); } } };
  }).catch(e => ctx.report?.('bake volume', e));
  out.update = () => out.volume?.step(); return out;
}
