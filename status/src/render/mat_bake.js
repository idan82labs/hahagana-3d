// Baked transfer light (CONTRACT.md section 6): lightmap atlases T0-T3 per level and layout variant, irradiance volume for furniture.
// Phones (ctx.quality.lean): one variant of each map, and only for the first and the last storey, the ground, and the storey that is visited (setHigh); the others are lit by the probes.
// Everything is optional: without assets/bake/manifest.json the analytic light in glsl/uber_light.glsl.js stays active, and so does it for every level, variant or model without a fitting map.
//
// manifest.json (schema "status-bake/1"):
//   lightmaps: { "<level id, or chunk name for exteriors>": { lm: { size: 1024, low: 512, A: [files], B: [files] }, scale: { A: [s0,s1,s2,s3], B: [...] }, tint, single, geo } | "<other level>" }
//     lm: compact maps, unpacked by bake_codec.js; value = (texel / 255)^2 * scale. A = furnished as `layout` says ("plan" when missing), B = the other one; without B its offices take walls, floor and ceiling from A too. single: true = a storey without offices
//     size: the largest version in the files, low: the one all storeys start with. The storey on show climbs in steps of two up to quality.lmHi
//     tint: { A: [[r,g,b], [r,g,b]], B: ... } colour of the daylight (T0, T1, T2) after glass and room surfaces, luminance 1; T3.a (linear, no scale) mixes the two; missing = white. T3.rgb already holds colour and strength of the lamp rows
//     furnished: true: map A was baked with the furniture of the plan, so the shade below desks and cabinets is in it
//     geo: { file: id } the atlas each map was made for, see fits(). blocks of 4 x 4 texels at 2048 belong to one chart: mip levels below 512 px would mix strangers and are left out
//   volume: { file: "volume.bin", levels: ["L00", ...], origin: [x, y], step: 1.5, size: [nx, ny], heights: [0.6, 1.8] evenly spaced, heightsOf: { "L00": [0.4, 2.9, 5.4] } the same number of others for a tall storey, scale: [15 numbers], tint: [[r,g,b] per level] for the daylight channels, tints: "volume_tint.bin" }
//     tints: the same per probe, 4 bytes each in the order of the probes: r, g, b * 80 (luminance 1), 0. Deep in a storey the light has gone over wood and warm floors, one colour per level would make things there blue
//     bytes: for level, height, y, x: 15 channels (T0 +x +y -x -y, zenith, sun keys 0-6, lamp r g b) x 4 bytes [c0, c1x, c1y, c1z] (B axes)
//     irradiance per unit of the channel towards n = c0 + c1.n with c0 = (b0 / 255)^2 * scale[channel], c1 = c0 * (b / 127.5 - 1) * 1.5
//     the maps know how much light arrives, the probes where it comes from: c1 / c0 of daylight and of the lamps goes into layer 11 of the auxiliary maps, relief() in glsl/uber_light.glsl.js turns the light of the maps towards the bumps of a surface with it
import * as THREE from 'three';
import { G } from './globals.js';
import { createBakeLoader } from './bake_codec.js';
import { GW, GH } from './mat_maps.js';
import { snug as small } from '../core/quality.js';
const half = THREE.DataUtils.toHalfFloat, mid = (a, b) => ((a & b) + (((a ^ b) >>> 1) & 0x7f7f7f7f)) | 0; // mean of two RGBA8 colours, all four channels at once
/** an RGBA8 picture of w x w at twice the size, bilinear, an eighth of it per turn of the event loop */
export async function twice(px, w, pause = () => null) {
  const s = new Int32Array(px.buffer, px.byteOffset, w * w), W = w * 2, out = new Int32Array(W * W), near = new Int32Array(W), far = new Int32Array(W);
  const row = (y, to) => { const o = Math.min(Math.max(y, 0), w - 1) * w; for (let x = 0; x < w; x++) { const c = s[o + x]; to[2 * x] = mid(mid(c, s[o + (x ? x - 1 : 0)]), c); to[2 * x + 1] = mid(mid(c, s[o + (x < w - 1 ? x + 1 : x)]), c); } };
  for (let y = 0, o = 0; y < w; y++) { if (y && !(y % (w >> 3))) await pause(); row(y, near); for (let d = -1; d < 2; d += 2) { row(y + d, far); for (let x = 0; x < W; x++, o++) out[o] = mid(mid(near[x], far[x]), near[x]); } }
  return new Uint8Array(out.buffer);
}

export async function createBake(ctx, U, aux) {
  const { assets, renderer } = ctx, gl = renderer.getContext(), T = gl.TEXTURE_2D_ARRAY, base = 'assets/bake/', man = await assets.jsonOpt(base + 'manifest.json'), out = { manifest: man, bytes: 0, low: [], high: null, setHigh: () => {}, update() {}, volume: null, holder: () => null, fits: () => false, /** layout of the offices in map A of a level, 'plan' or 'open' */ layout: () => 'plan' };
  if (!man) return out; const maps = man.lightmaps || {}, src = id => (typeof maps[id] === 'string' ? maps[id] : id), entry = id => maps[src(id)], ids = [...ctx.levels.levels.map(l => l.id)]; for (const k of Object.keys(maps)) if (!ids.includes(k)) ids.push(k); // level ids first, then exterior chunks ('ground', 'site', 'roof')
  /** uniforms shared by all materials of one level or chunk: lm (x variants that have a map: 1 A, 2 B, 3 both; y first layer; z layers from A to B; w 1: A holds the furniture), tex, scale, tint */
  const holders = ids.map(() => ({ lm: new THREE.Vector4(), tex: { value: null }, scale: { value: Array.from({ length: 8 }, () => new THREE.Vector4(1, 1, 1, 1)) }, tint: { value: Array.from({ length: 4 }, () => new THREE.Vector3(1, 1, 1)) } })); out.holder = id => (entry(id) ? holders[ids.indexOf(id)] : null);
  /** was the map of level `id` made for this model? layouts = asset.extras.lightmap.id of its GLB, { level: id of the atlas }. A model with another atlas spoils map A of the whole storey (its walls threw other shadows); map B, the bare floor, stays good for the others. A model that names no atlas was built again and not unwrapped yet: only that one goes without its map */
  const told = new Set(), spoiled = new Set(); out.layout = id => entry(id)?.layout || 'plan'; out.fits = (id, layouts, name = '') => { const e = entry(id), want = Object.values(e?.geo || {}); if (!e) return false; const have = layouts?.[id] ?? layouts?.[src(id)]; if (!want.length || want.includes(have)) return true; if (have && !e.single && !spoiled.has(src(id))) { spoiled.add(src(id)); ids.forEach((q, l) => { if (src(q) === src(id) && holders[l].lm.x) holders[l].lm.x = bits(e, id); }); } const k = `${id} ${have}`; if (!told.has(k)) { told.add(k); console.warn(`light maps ${id}: ${name || 'a model'} ${have ? `has another atlas (${have})` : 'does not name its atlas'}, it gets the analytic light`); } return false; };

  const codec = ctx.bakeCodec || createBakeLoader(assets, man, base), lean = !!ctx.quality?.lean, last = ctx.levels.levels.length - 1, /** phones: its map stays */ kept = id => { const l = ids.indexOf(id); return !lean || l === 0 || l >= last; }, variants = e => ['A', 'B'].filter(v => e.lm[v]?.length).slice(0, lean ? 1 : 2), pause = () => (ctx.deterministic ? null : new Promise(f => setTimeout(f)));
  /** which of the two layouts have a map (uLm.x) */
  function bits(e, id) { if (e.single) return 3; const V = variants(e), a = V.includes('A') && !spoiled.has(src(id)); return V.includes('B') ? (a ? 3 : 2) : a ? 3 : 0; }
  function arrayTexture(size, layers) {
    const levels = Math.max(1, Math.floor(Math.log2(size / 512)) + 1), tex = gl.createTexture(), S = renderer.state, bind = () => { S.activeTexture(gl.TEXTURE0); S.bindTexture(T, tex); }; bind(); gl.texStorage3D(T, levels, gl.RGBA8, size, size, layers);
    gl.texParameteri(T, gl.TEXTURE_MIN_FILTER, levels > 1 ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR); gl.texParameteri(T, gl.TEXTURE_MAG_FILTER, gl.LINEAR); gl.texParameteri(T, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(T, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    const ext = new THREE.ExternalTexture(tex), bytes = size * size * layers * 4 * (levels > 1 ? 1.33 : 1); ext.isDataArrayTexture = true; out.bytes += bytes;
    return { ext, size, finish() { if (levels > 1) { bind(); gl.generateMipmap(T); } }, dispose() { gl.deleteTexture(tex); out.bytes -= bytes; },
      /** at most 4 MB per turn of the event loop */
      async put(layer, data) { const rows = Math.min(size, Math.max(1, 2 ** 20 / size)); for (let y = 0; y < size; y += rows) { if (y || layer) await pause(); bind(); for (const [k, v] of [[gl.UNPACK_FLIP_Y_WEBGL, false], [gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false], [gl.UNPACK_ALIGNMENT, 4]]) S.pixelStorei(k, v); gl.texSubImage3D(T, 0, 0, y, layer, size, rows, 1, gl.RGBA, gl.UNSIGNED_BYTE, data.subarray(y * size * 4, (y + rows) * size * 4)); } } };
  }
  /** unpacks the variants of one level one after the other into layers first, first + 4 */
  async function fill(id, a, first, alive = () => true) { for (const [n, v] of variants(entry(id)).entries()) { const m = await codec.loadMap(src(id), v, a.size); if (!alive()) return false; if (m.width > a.size) throw new Error(`light map of ${m.width} px, expected ${a.size}`); for (let [k, q] of m.layers.entries()) { for (let w = m.width; w < a.size; w *= 2) { q = await twice(q, w, pause); if (!alive()) return false; } /* map B may be coarser than A */ await a.put(first + n * 4 + k, q); if (!alive()) return false; } } return true; }
  function show(h, id, a, first) {
    const e = entry(id), V = variants(e); for (let v = 0; v < 2; v++) { const k = lean ? V[0] : 'AB'[v], c = e.tint?.[k] || e.tint?.[V[0]] || [[1, 1, 1], [1, 1, 1]], s = e.scale?.[k] || e.scale?.[V[0]] || [1, 1, 1, 1]; c.forEach((q, i) => h.tint.value[v * 2 + i].fromArray(q)); for (let i = 0; i < 4; i++) Array.isArray(s[i]) ? h.scale.value[v * 4 + i].fromArray(s[i]) : h.scale.value[v * 4 + i].setScalar(s[i]); }
    h.tex.value = a.ext; h.lm.set(bits(e, id), first, V.length > 1 ? 4 : 0, e.furnished ? 1 : 0); ctx.pipeline?.history?.soften?.();
  }

  // ---------- low resolution: one array per size for all levels, a level is lit by its map as soon as that is there
  const uniq = [...new Set(ids.filter(id => entry(id)?.lm && kept(id)).map(src))], bySize = new Map(); for (const id of uniq) { const q = bySize.get(maps[id].lm.low) || bySize.set(maps[id].lm.low, []).get(maps[id].lm.low); q.push(id); }
  if (uniq.length) assets.track('bake:low', async () => { for (const [size, list] of bySize) { const a = arrayTexture(size, list.reduce((s, id) => s + variants(maps[id]).length * 4, 0)); let at = 0; for (const id of list) { const first = at; at += variants(maps[id]).length * 4; try { await fill(id, a, first); a.finish(); ids.forEach((q, l) => { if (src(q) !== id) return; const h = holders[l]; h.low = [a, first]; if (out.high?.level !== l) show(h, q, a, first); out.low.push(q); }); } catch (e) { ctx.report?.('light maps ' + id, e); } } } });
  // ---------- high resolution for the level the camera is in
  let want = -1, turn = 0; const back = l => { const h = holders[l]; if (h.low) show(h, ids[l], ...h.low); else { h.lm.set(0, 0, 0, 0); h.tex.value = null; } };
  out.setHigh = async l => {
    const id = l >= 0 ? ids[l] : null, max = ctx.quality.lmHi || 2048, key = l >= 0 ? l * 8192 + max : -1; if (want === key) return; want = key; const mine = ++turn, old = out.high; let from = 0;
    if (old && id && src(ids[old.level]) === src(id)) { if (old.level !== l) { back(old.level); old.level = l; show(holders[l], id, old.a, 0); } if (old.a.size <= max) from = old.a.size; } else if (old) { out.high = null; back(old.level); old.a.dispose(); }
    const q = id && entry(id)?.lm, steps = []; if (!q) return; const all = kept(id) || kept(src(id)); /* false: there is no small one yet */ for (let s = Math.max(Math.min(q.size, max), all ? 0 : q.low); s > Math.max(all ? q.low : q.low / 2, from); s /= 2) steps.unshift(s); if (ctx.deterministic) steps.splice(0, steps.length - 1);
    for (const size of steps) { const a = arrayTexture(size, variants(entry(id)).length * 4), ok = await fill(id, a, 0, () => turn === mine).catch(e => { ctx.report?.('light maps ' + id, e); return false; }); if (!ok || turn !== mine) { a.dispose(); return; } a.finish(); show(holders[l], id, a, 0); out.high?.a.dispose(); out.high = { level: l, a }; }
  };
  // ---------- irradiance volume: transfer probes are combined with the current light on the CPU, RGBA16F 3D textures on the GPU: c0 + c1.xyz of daylight for r, g, b, and the lamps
  if (man.volume) assets.track('bake:volume', async () => {
    const v = man.volume, [raw, col] = await Promise.all([codec.loadVolume ? codec.loadVolume(v) : assets.bin(base + v.file), v.tints ? assets.bin(base + v.tints).catch(e => { ctx.report?.('bake volume tints', e); return null; }) : null]), bytes = new Uint8Array(raw), tints = col && col.byteLength * 15 === raw.byteLength ? new Uint8Array(col) : null, [nx, ny] = v.size, nh = v.heights.length, nl = v.levels.length, n = nx * ny * nh, CH = 15, make = (type, T) => { const t = new THREE.Data3DTexture(new T(n * nl * 4), nx, ny, nh * nl); t.format = THREE.RGBAFormat; t.type = type; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t; }, tex = [0, 1, 2, 3].map(() => make(THREE.HalfFloatType, Uint16Array)), lampWay = make(THREE.UnsignedByteType, Uint8Array); // the ray tracer reads the four parts too (src/rt/volume.js)
    U.uVol.value = tex; U.uVolDir.value = lampWay; U.uVolXf.value.set(v.origin[0], v.origin[1], 1 / (v.step * nx), 1 / (v.step * ny)); U.uVolH.value.set(v.heights[0], nh > 1 ? 1 / (v.heights[1] - v.heights[0]) : 0, nh, nl * nh); ctx.levels.levels.forEach((l, i) => { const k = v.levels.indexOf(src(l.id)) >= 0 ? src(l.id) : l.id, z = v.heightsOf?.[k] || v.heights; U.uVolLevel.value[i] = v.levels.indexOf(k); U.uVolZ.value[i].set(z[0], nh > 1 ? 1 / (z[1] - z[0]) : 0); });
    // tiles of layer 11 (phones with little room: and 13): first daylight, then lamps, each storey by storey and height by height
    const per = Math.floor(GW / nx), rows = Math.floor(GH / ny), dirs = per * rows * (small ? 2 : 1) >= 2 * nl * nh, ratio = r => Math.max(0, Math.min(255, Math.round((r / 3.2 + .5) * 255))), LUM = [.2126, .7152, .0722];
    const tile = (t, px, at) => aux?.put(11 + 2 * Math.floor(t / (per * rows)), (t % per) * nx, (Math.floor(t / per) % rows) * ny, nx, ny, px.slice(at * 4, (at + nx * ny) * 4));
    U.uDirXf.value.set(v.origin[0], v.origin[1], 1 / v.step, 0); U.uDirTl.value.set(nx, ny, per, 0);
    const w = new Float32Array(CH * 3), sig = { k: '' }; let cursor = nl;
    const lampDir = lampWay.image.data, dayDir = new Uint8Array(n * nl * 4); lampDir.fill(128); dayDir.fill(128);
    for (let p = 0; p < n * nl; p++) { let x = 0, y = 0, z = 0, sum = 0; for (let c = 0; c < 3; c++) { const b = (p * CH + 12 + c) * 4, q = (bytes[b] / 255) ** 2 * v.scale[12 + c], r = q * LUM[c] * 1.5; tex[3].image.data[p * 4 + c] = half(q); x += r * (bytes[b + 1] / 127.5 - 1); y += r * (bytes[b + 2] / 127.5 - 1); z += r * (bytes[b + 3] / 127.5 - 1); sum += q * LUM[c]; } tex[3].image.data[p * 4 + 3] = half(sum > 0 ? z / sum : 0); if (sum > 0) { lampDir[p * 4] = ratio(x / sum); lampDir[p * 4 + 1] = ratio(z / sum); lampDir[p * 4 + 2] = ratio(-y / sum); } } // lamps stay separate: the office dimmer scales them in the vertex shader
    if (dirs) { for (let t = 0; t < nl * nh; t++) tile(nl * nh + t, lampDir, t * nx * ny); U.uDirTl.value.w = 1; }
    out.volume = { textures: tex, step() { // after the light changed: as many levels per frame as fit into 3 ms. A round is finished with the light it began with, then the next one starts: under a running clock it would never get to its end otherwise
      if (cursor >= nl) { const a = G.uSkyLow.value, z = G.uSkyZen.value, s = G.uSunE.value, K = G.uSunKeys.value, k = `${z.x.toExponential(3)}|${s.x.toFixed(3)}|${s.z.toFixed(3)}|${K.join()}|${a[0].x.toExponential(3)}`; if (k === sig.k) return; sig.k = k; cursor = 0; for (let c = 0; c < 3; c++) { const q = ['x', 'y', 'z'][c]; for (let i = 0; i < 4; i++) w[i * 3 + c] = a[i][q]; w[12 + c] = z[q]; for (let i = 0; i < 7; i++) w[15 + i * 3 + c] = K[i] * s[q]; } }
      const whole = ctx.deterministic || U.uVolOn.value < .5; // pictures with a fixed number of frames; the first round (until then the rooms are worked out from their windows)
      for (const t0 = performance.now(); cursor < nl && (whole || performance.now() - t0 < 3);) { const l = cursor++, o0 = l * n, one = v.tint?.[l] || [1, 1, 1]; for (let p = 0; p < n; p++) { let L0 = 0, Lx = 0, Ly = 0, Lz = 0; for (let c = 0; c < 3; c++) { let c0 = 0, x = 0, y = 0, zz = 0; const tint = tints ? tints[(o0 + p) * 4 + c] / 80 : one[c]; for (let h = 0; h < 12; h++) { const e = w[h * 3 + c] * tint; if (e === 0) continue; const b = ((o0 + p) * CH + h) * 4, q = (bytes[b] / 255) ** 2 * v.scale[h] * e, r = q * 1.5; c0 += q; x += r * (bytes[b + 1] / 127.5 - 1); y += r * (bytes[b + 2] / 127.5 - 1); zz += r * (bytes[b + 3] / 127.5 - 1); } const d = tex[c].image.data, o = (o0 + p) * 4; d[o] = half(c0); d[o + 1] = half(x); d[o + 2] = half(zz); d[o + 3] = half(-y); L0 += LUM[c] * c0; Lx += LUM[c] * x; Ly += LUM[c] * zz; Lz -= LUM[c] * y; } if (L0 > 0) { const o = (o0 + p) * 4; dayDir[o] = ratio(Lx / L0); dayDir[o + 1] = ratio(Ly / L0); dayDir[o + 2] = ratio(Lz / L0); } } if (dirs) for (let h = 0; h < nh; h++) tile(l * nh + h, dayDir, (l * nh + h) * nx * ny); } // B axes -> world axes
      if (cursor === nl) { U.uVolOn.value = 1; for (let c = 0; c < 3; c++) tex[c].needsUpdate = true; ctx.pipeline?.history?.soften?.(); } } };
  }).catch(e => ctx.report?.('bake volume', e));
  out.update = () => out.volume?.step(); return out;
}
