// Auxiliary maps of the uber shader in ONE RGBA8 array (texture units are scarce: 16 per fragment shader), 768 x 512, repeating, with mips:
//   layer 0     tileable macro noise (mat_textures.js)
//   layer 1     emission of the facade, perimeter x height (mat_light.js)
//   layers 2-4  furniture heights per level (0-11), four levels per layer (value * 2.55 m above the floor, 0 = nothing)
//   layers 8-10 the same levels: share of the light from above that the furniture hides from the floor (shadeStamp)
//   layer 11    where the light of the baked probes comes from: tiles of nx x ny texels, c1 / c0 of daylight and of the lamps (mat_bake.js)
//   layer 12    where the light of the lamps outside comes from (mat_light.js): horizontal parts per unit of the light on level ground, street lamps rg, shop fronts ba, 512 x 512 texels; beside it, x 512-640, y 0-128, rg: the share of the sky that the building hides from surfaces facing x and z. Only the finest level; computers only
//   layer 6     fine mineral structure for close-ups (gritNoise in mat_textures.js), .48 x .32 m
//   layer 7     soft undulation of floors, sheet metal and lacquer (waveNoise in mat_textures.js)
//   layer 5 r, g  heights and hidden light for everything that stands outside: vehicles, shrubs, benches, trees (above their own ground); b = distance to the next wall inside, seven plans (wallMap() in mat_light.js); a = the blue-noise tile of the pipeline (64 x 64, repeated)
// The height maps darken the floor under desks, chairs and cars and keep lamps from being mirrored "through" them. They are painted on the CPU from
// small top-view stamps of the assets (instancer.js), one level per frame, a moment after the last change. Rust does it on another thread (`far` below, engine/crates/status-core/src/maps.rs); the
// JavaScript here gives the same bytes and is for browsers without WebAssembly (test: src/core/test/maps.mjs).
// Phones with little room (core/quality.js, snug): painted as everywhere, but every layer goes to the graphics card in half the size (7 instead of 36 MB); there a layer 13 takes the tiles that layer 11 has no room for.
import * as THREE from 'three';
import { G } from './globals.js';
import { macroNoise, macroTexture, gritNoise, waveNoise } from './mat_textures.js';
import { helper } from '../core/native.js';
import { direct, lean, snug } from '../core/quality.js';
import { free } from '../core/unpack.js'; import { PIECE, flow } from '../core/brake.js'; import { houseOf } from '../core/house.js';

export const MW = 768, MH = 512, MAX_H = 2.55; /** texels of a layer on the graphics card (MAP in glsl/uber_wear.glsl.js) */ export const GW = snug ? MW / 2 : MW, GH = snug ? MH / 2 : MH; const SITE = 12, LAYERS = snug ? 14 : 13, AWAY = 12 /* layer of the lamps outside */;

export function createMaps(ctx, U) {
  const { renderer } = ctx, gl = renderer.getContext(), T = gl.TEXTURE_2D_ARRAY, ext = new THREE.ExternalTexture(null), heights = [], pending = new Map(), rects = []; let tex = null; ext.isDataArrayTexture = true;
  /** the piece of the plan (metres) that the maps of the storeys show, and the one outside: 10 and 42 cm per texel, more for a house that is longer than 75 m */
  const house = houseOf(ctx), f = house.fit({ x: -3, y: -4, cell: .1, w: MW, h: MH }), mm = v => Math.round(v * 1e3) / 1e3, IN = { x: f.x, y: f.y, w: mm(f.cell * MW), h: mm(f.cell * MH) }, OUT = { x: house.extent.c[0] - 160, y: house.extent.c[1] - 158, w: 320, h: 320 };
  U.uMapArr = { value: ext }; U.uFurnXf = { value: new THREE.Vector4(1 / IN.w, -1 / IN.h, -IN.x / IN.w, -IN.y / IN.h) }; U.uSiteXf = { value: new THREE.Vector4(1 / OUT.w, -1 / OUT.h, -OUT.x / OUT.w, -OUT.y / OUT.h) }; U.uFurnOn = { value: new Float32Array(13) }; // levels 0-11, 12 = outside; u from X, v from y_B = -Z
  const layerOf = l => (l === SITE ? 5 : 2 + (l >> 2)), chan = l => (l === SITE ? 0 : l & 3), bind = () => {
    const S = renderer.state; S.activeTexture(gl.TEXTURE0); if (!tex) { tex = gl.createTexture(); S.bindTexture(T, tex); gl.texStorage3D(T, Math.floor(Math.log2(GW)) + 1, gl.RGBA8, GW, GH, LAYERS); gl.texParameteri(T, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(T, gl.TEXTURE_MAG_FILTER, gl.LINEAR); gl.texParameteri(T, gl.TEXTURE_WRAP_S, gl.REPEAT); gl.texParameteri(T, gl.TEXTURE_WRAP_T, gl.REPEAT); ext.sourceTexture = tex; } else S.bindTexture(T, tex);
    S.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); S.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); S.pixelStorei(gl.UNPACK_ALIGNMENT, 4); };
  /** floor light hidden by the furniture of one level (or SITE): put(x, y, rot, scale, half width, half depth, shade, walls near by [ax, ay, bx, by, ...]) for every thing, then end(); may be spread over several frames, one level at a time */
  let open_ = null;
  function shade(level) {
    const L = level === SITE ? 5 : 8 + (level >> 2), c = level === SITE ? 1 : level & 3, a = heights[L] ??= new Uint8Array(MW * MH * 4), F = level === SITE ? OUT : IN, sx = MW / F.w, sy = MH / F.h; (open_ ??= new Float32Array(MW * MH)).fill(1);
    const put = (x, y, rot, sc, hw, hd, S, W) => {
      const cs = Math.cos(rot), sn = Math.sin(rot), R = S.M * sc, w = hw + R, d = hd + R, ex = Math.abs(cs) * w + Math.abs(sn) * d, ey = Math.abs(sn) * w + Math.abs(cs) * d, x0 = Math.max(0, Math.floor((x - ex - F.x) * sx)), x1 = Math.min(MW - 1, Math.floor((x + ex - F.x) * sx)), y0 = Math.max(0, Math.floor((y - ey - F.y) * sy)), y1 = Math.min(MH - 1, Math.floor((y + ey - F.y) * sy)), K = S.K, X = S.hx + S.M, Y = S.hz + S.M, ku = K / (2 * X), kv = K / (2 * Y);
      for (let j = y0; j <= y1; j++) for (let i = x0; i <= x1; i++) {
        const px = (i + .5) / sx + F.x, py = (j + .5) / sy + F.y, dx = px - x, dy = py - y, u = dx * cs + dy * sn, v = dy * cs - dx * sn, au = Math.abs(u), av = Math.abs(v); if (au >= w || av >= d) continue;
        const uu = (au <= hw ? au * S.hx / hw : S.hx + (au - hw) / sc) * Math.sign(u), vv = (av <= hd ? av * S.hz / hd : S.hz + (av - hd) / sc) * Math.sign(v), gu = Math.min(K - 1.001, Math.max(0, (uu + X) * ku - .5)), gv = Math.min(K - 1.001, Math.max(0, (vv + Y) * kv - .5)), iu = gu | 0, iv = gv | 0, fu = gu - iu, fv = gv - iv, o = iv * K + iu, q = S.data;
        const s = (q[o] * (1 - fu) + q[o + 1] * fu) * (1 - fv) + (q[o + K] * (1 - fu) + q[o + K + 1] * fu) * fv; if (s < 1) continue; let wall = false;
        for (let k = 0; k < W.length && !wall; k += 4) { const ax = W[k], ay = W[k + 1], bx = W[k + 2] - ax, by = W[k + 3] - ay, p = (x - ax) * by - (y - ay) * bx, r = (px - ax) * by - (py - ay) * bx; if (p * r >= 0) continue; const e = dx * (ay - y) - dy * (ax - x), f = dx * (ay + by - y) - dy * (ax + bx - x); wall = e * f < 0; } // seen from the middle of the thing the point lies behind a wall
        if (!wall) open_[j * MW + i] *= 1 - s / 255; } };
    return { put, end() { for (let i = 0, o = c; i < open_.length; i++, o += 4) a[o] = Math.round((1 - open_[i]) * 255); pending.set(L, a); } };
  }
  /** the same in Rust, null without it. model(): a model seen from above; paint(): both maps of one level; done(): what has changed comes back. Answers come in order, nothing older covers something newer */
  let rust = null, round = 0; const tall = new Uint8Array(13), fail = e => ctx.report?.('maps', e), far = {
    model: m => rust.call('model', m).catch(fail),
    paint(level, things, walls) { rust.call('paint', { level, things, walls }, [things.buffer, walls.buffer]).then(({ out }) => { tall[level] = +out; }, fail); },
    done() { const go = () => rust.call('layers').then(({ out }) => { for (const [l, px] of out) { if (l === 5) solid(px); if (!lean) heights[l] = px; pending.set(l, px); } U.uFurnOn.value.set(tall); }).catch(fail); return ctx.assets.track ? ctx.assets.track(`maps#${round++}`, go) : go(); }, // counts as loading
  };
  /** walls of the storeys (one byte per texel) in the free channel of layer 5; they come once, the layer is sent again then */
  let wall = null; const solid = px => { if (wall) for (let k = 0, o = 2; k < wall.length; k++, o += 4) px[o] = wall[k]; }, walls = px => { wall = px; tile = undefined; };
  /** tables that never change */
  const ready = helper(ctx).then(async h => {
    const N = 256; let t = null; if (h) try { await h.call('place', { maps: [IN, OUT].map(r => [r.x, r.y, r.w, r.h]) }); t = (await h.call('noise', { w: MW, h: MH, n: N })).out; rust = h; } catch (e) { fail(e); } const [a, b, c, d] = t || [macroNoise(MW, MH), gritNoise(MW, MH), waveNoise(MW, MH), macroNoise(N, N)]; set(0, a); set(6, b); set(7, c); (U.uMacroTex ??= {}).value = macroTexture(N, d);
  });
  /** replace a whole layer (RGBA8, MW x MH) at the next update */
  const set = (layer, px) => { const old = pending.get(layer); if (old && old !== px) spent(old); pending.set(layer, px); };
  /** phones: a picture that is on the graphics card gives its memory back now, not at some later clean-up (1.5 MB each, dozens while models arrive). What is painted here stays */ const spent = px => { if (lean && !heights.includes(px) && px.byteLength === px.buffer.byteLength) free(px.buffer); };
  /** paint the furniture of one level (0-10, or SITE); paint(put) calls put(x, y, rot, half width, half depth, stamp, N, scale, base height) */
  function furniture(level, paint) {
    const L = layerOf(level), c = chan(level), a = heights[L] ??= new Uint8Array(MW * MH * 4), F = level === SITE ? OUT : IN, sx = MW / F.w, sy = MH / F.h; let any = false; for (let i = c; i < a.length; i += 4) a[i] = 0;
    paint((x, y, rot, hw, hd, stamp, N, k, base) => { // rot counter-clockwise in plan; stamp cell (u right, v = local -Z, i.e. +y of the plan at rot 0)
      const cs = Math.cos(rot), sn = Math.sin(rot), ex = Math.abs(cs) * hw + Math.abs(sn) * hd, ey = Math.abs(sn) * hw + Math.abs(cs) * hd, x0 = Math.max(0, Math.floor((x - ex - F.x) * sx)), x1 = Math.min(MW - 1, Math.floor((x + ex - F.x) * sx)), y0 = Math.max(0, Math.floor((y - ey - F.y) * sy)), y1 = Math.min(MH - 1, Math.floor((y + ey - F.y) * sy));
      for (let j = y0; j <= y1; j++) for (let i = x0; i <= x1; i++) { const dx = (i + .5) / sx + F.x - x, dy = (j + .5) / sy + F.y - y, u = ((dx * cs + dy * sn) / hw + 1) * .5 * N, v = ((dy * cs - dx * sn) / hd + 1) * .5 * N; if (u < 0 || v < 0 || u >= N || v >= N) continue; const s = stamp[(v | 0) * N + (u | 0)]; if (s <= 0) continue;
        const h = Math.min(255, Math.round((base + s * k) * 100)), o = (j * MW + i) * 4 + c; if (h > a[o]) { a[o] = h; any = true; } } });
    U.uFurnOn.value[level] = any ? 1 : 0; pending.set(L, a);
  }
  let tile; // noise tile in layer 5 a, as soon as the pipeline has made it
  function noise() { const n = G.uBlueNoise?.value?.image, d = n?.width === 64 ? n.data : null; if (d === tile) return; tile = d; if (rust) { rust.call('tile', { px: d ? Uint8Array.from(d) : Uint8Array.from({ length: 4096 }, (_, k) => ((k & 63) * 97 + (k >> 6) * 57 + ((k & 63) * (k >> 6) >> 3) * 31) & 255) }); far.done(); return; } const a = heights[5] ??= new Uint8Array(MW * MH * 4); for (let j = 0, o = 3; j < MH; j++) for (let i = 0; i < MW; i++, o += 4) a[o] = d ? d[(j & 63) * 64 + (i & 63)] : (i * 97 + j * 57 + (i * j >> 3) * 31) & 255; solid(a); pending.set(5, a); }
  /** half the size, for phones with little room; the noise tile in the free channel of layer 5 keeps its texels */
  const halved = (l, px, y = 0, n = GH) => { const out = new Uint8Array(GW * n * 4), row = MW * 4; for (let j = y, o = 0; j < y + n; j++) for (let i = 0; i < GW; i++, o += 4) { const a = (2 * j * MW + 2 * i) * 4; for (let c = 0; c < 4; c++) out[o + c] = (px[a + c] + px[a + c + 4] + px[a + c + row] + px[a + c + row + 4] + 2) >> 2; if (l === 5) out[o + 3] = px[(j * MW + i) * 4 + 3]; } return out; };
  /** a rectangle of a layer that is only read at level 0: no mips are made. What stands in layer 12 comes in full size (mat_light.js), so phones with little room halve it as well: a picture by its areas, a grid of points (odd width) by every second one */
  const put = (layer, x, y, w, h, px) => {
    if (snug && layer === AWAY) { const odd = w & 1, W = (w + odd) / 2, H = (h + odd) / 2, row = w * 4, out = new Uint8Array(W * H * 4); for (let j = 0, o = 0; j < H; j++) for (let i = 0; i < W; i++) for (let c = 0, a = (2 * j * w + 2 * i) * 4; c < 4; c++, a++, o++) out[o] = odd ? px[a] : (px[a] + px[a + 4] + px[a + row] + px[a + row + 4] + 2) >> 2; [x, y, w, h, px] = [x / 2, y / 2, W, H, out]; }
    rects.push([layer, x, y, w, h, px]);
  };
  /** phones, while the model is on show: a layer is 1.6 MB. It goes over in pieces, as many per picture as core/brake.js lets through; for that moment a storey has the shade of its furniture half from before, half from now */
  let busy = false; async function trickle() {
    let t = performance.now(); while (pending.size) {
      const [l, px] = pending.entries().next().value, step = Math.floor(PIECE / GW / 4); pending.delete(l);
      for (let y = 0; y < GH; y += step) {
        const n = Math.min(step, GH - y); let w = flow.room(n * GW * 4); if (!w && performance.now() - t > 2.5) w = flow.turn(); if (w) { await w; t = performance.now(); }
        const d = snug ? halved(l, px, y, n) : px.subarray(y * GW * 4, (y + n) * GW * 4); bind(); gl.texSubImage3D(T, 0, 0, y, l, GW, n, 1, gl.RGBA, gl.UNSIGNED_BYTE, d); } if (pending.get(l) !== px) spent(px); }
    bind(); gl.generateMipmap(T); ctx.pipeline?.history?.soften?.();
  }
  function update() { noise(); if (rects.length) { bind(); for (const [l, x, y, w, h, px] of rects) gl.texSubImage3D(T, 0, x, y, l, w, h, 1, gl.RGBA, gl.UNSIGNED_BYTE, px), spent(px); rects.length = 0; } if (!pending.size) return; if (direct && tex && flow.left !== Infinity) { if (!busy) { busy = true; trickle().finally(() => { busy = false; }); } return; } const t0 = tex ? performance.now() : Infinity; /* the first time everything */ bind();
    for (const [l, px] of pending) { gl.texSubImage3D(T, 0, 0, 0, l, GW, GH, 1, gl.RGBA, gl.UNSIGNED_BYTE, snug ? halved(l, px) : px); spent(px); pending.delete(l); if (!ctx.deterministic && performance.now() - t0 > 2) break; } if (pending.size) return; /* the rest in the next frames */
    gl.generateMipmap(T); ctx.pipeline?.history?.soften?.(); }
  return { set, put, walls, furniture, shade, update, SITE, ready, get far() { return rust && far; }, /** pixels of a layer painted here, for tests */ peek: l => heights[l], get bytes() { return Math.round(GW * GH * 4 * LAYERS * 4 / 3); } };
}

/** Parasols, floor lamps and small trees stand on a pole, wall units and pictures on nothing: the ground below them stays open. Returns the height above which their parts do not count for the stamp (Infinity: stands on its full plan) */
export function canopyFrom(parts, top, hx, hz) {
  if (top < 1.2) return Infinity; const H = top < 1.9 ? .9 : 1.4; let x0 = 1e9, x1 = -1e9, z0 = 1e9, z1 = -1e9; // extent of the cut at this height
  for (const [P, I] of parts) for (let t = 0; t < I.length; t++) { const a = I[t] * 3, b = I[t % 3 === 2 ? t - 2 : t + 1] * 3, ya = P[a + 1] - H, yb = P[b + 1] - H; if (ya * yb > 0 || ya === yb) continue; const s = ya / (ya - yb), x = P[a] + (P[b] - P[a]) * s, z = P[a + 2] + (P[b + 2] - P[a + 2]) * s; x0 = Math.min(x0, x); x1 = Math.max(x1, x); z0 = Math.min(z0, z); z1 = Math.max(z1, z); }
  return x1 < x0 || (x1 - x0 < 1.2 * hx && z1 - z0 < 1.2 * hz) ? H : Infinity;
}

/** top view of a mesh: N x N maximum heights over [-hx, hx] x [-hz, hz]; parts: [positions (xyz), index]; triangles that lie completely above `cap` are left out */
export function topStamp(parts, hx, hz, N = 32, cap = Infinity) {
  const s = new Float32Array(N * N), fx = N / (2 * hx), fz = N / (2 * hz), put = (i, j, h) => { if (i >= 0 && j >= 0 && i < N && j < N && h > s[j * N + i]) s[j * N + i] = h; };
  for (const [P, I] of parts) for (let t = 0; t < I.length; t += 3) {
    const a = I[t] * 3, b = I[t + 1] * 3, c = I[t + 2] * 3, ax = (P[a] + hx) * fx, ay = (hz - P[a + 2]) * fz, bx = (P[b] + hx) * fx, by = (hz - P[b + 2]) * fz, cx = (P[c] + hx) * fx, cy = (hz - P[c + 2]) * fz, ha = P[a + 1], hb = P[b + 1], hc = P[c + 1]; if (Math.min(ha, hb, hc) > cap) continue; // row index grows with -Z = +y of the plan
    put(ax | 0, ay | 0, ha); put(bx | 0, by | 0, hb); put(cx | 0, cy | 0, hc); const d = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay); if (Math.abs(d) < 1e-3) continue;
    for (let j = Math.max(0, Math.floor(Math.min(ay, by, cy))), j1 = Math.min(N - 1, Math.floor(Math.max(ay, by, cy))); j <= j1; j++) for (let i = Math.max(0, Math.floor(Math.min(ax, bx, cx))), i1 = Math.min(N - 1, Math.floor(Math.max(ax, bx, cx))); i <= i1; i++) { const x = i + .5, y = j + .5, u = ((x - ax) * (cy - ay) - (cx - ax) * (y - ay)) / d, v = ((bx - ax) * (y - ay) - (x - ax) * (by - ay)) / d; if (u >= -.02 && v >= -.02 && u + v <= 1.02) put(i, j, ha + (hb - ha) * u + (hc - ha) * v); }
  }
  return s;
}

/** top and underside of a mesh over N x N cells of its plan: [tops, undersides (1e9: nothing there)]; upright faces count with their whole height. Rows grow with -Z = +y of the plan */
export function columns(parts, hx, hz, N = 28) {
  const top = new Float32Array(N * N), low = new Float32Array(N * N).fill(1e9), fx = N / (2 * hx), fz = N / (2 * hz), put = (x, y, h) => { if (x < -.01 || y < -.01 || x > N + .01 || y > N + .01) return; const k = Math.min(N - 1, Math.max(0, y | 0)) * N + Math.min(N - 1, Math.max(0, x | 0)); if (h > top[k]) top[k] = h; if (h < low[k]) low[k] = h; };
  const edge = (ax, ay, ha, bx, by, hb) => { const n = Math.ceil(Math.max(Math.abs(bx - ax), Math.abs(by - ay)) * 1.3) || 1; for (let i = 0; i <= n; i++) { const t = i / n; put(ax + (bx - ax) * t, ay + (by - ay) * t, ha + (hb - ha) * t); } };
  for (const [P, I] of parts) for (let t = 0; t < I.length; t += 3) {
    const a = I[t] * 3, b = I[t + 1] * 3, c = I[t + 2] * 3, ax = (P[a] + hx) * fx, ay = (hz - P[a + 2]) * fz, bx = (P[b] + hx) * fx, by = (hz - P[b + 2]) * fz, cx = (P[c] + hx) * fx, cy = (hz - P[c + 2]) * fz, ha = P[a + 1], hb = P[b + 1], hc = P[c + 1];
    edge(ax, ay, ha, bx, by, hb); edge(bx, by, hb, cx, cy, hc); edge(cx, cy, hc, ax, ay, ha); const d = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay); if (Math.abs(d) < .5) continue;
    for (let j = Math.max(0, Math.floor(Math.min(ay, by, cy))), j1 = Math.min(N - 1, Math.floor(Math.max(ay, by, cy))); j <= j1; j++) for (let i = Math.max(0, Math.floor(Math.min(ax, bx, cx))), i1 = Math.min(N - 1, Math.floor(Math.max(ax, bx, cx))); i <= i1; i++) { const x = i + .5, y = j + .5, u = ((x - ax) * (cy - ay) - (cx - ax) * (y - ay)) / d, v = ((bx - ax) * (y - ay) - (x - ax) * (by - ay)) / d; if (u >= 0 && v >= 0 && u + v <= 1) put(x, y, ha + (hb - ha) * u + (hc - ha) * v); }
  }
  return [top, low];
}
const POP = Uint8Array.from({ length: 65536 }, (_, i) => { let n = 0; for (; i; i &= i - 1) n++; return n; });
/** Share (0-255) of the light of an even ceiling or sky that a thing keeps from the floor below and around it: K x K points over its plan + M metres on every side. For each point 16 directions are followed over the
 *  columns of the thing; a column from b to t at distance r covers the light between the heights b^2 / (b^2 + r^2) and t^2 / (t^2 + r^2) (steps of 1/32 of the cosine-weighted sky, so nothing counts twice) */
export function shadeStamp([top, low], hx, hz, M, density = 1, K = 32) {
  const N = Math.sqrt(top.length), out = new Uint8Array(K * K), X = hx + M, Z = hz + M, cx = 2 * hx / N, cz = 2 * hz / N, st = Math.max(Math.min(cx, cz), Math.max(hx, hz) / 24), A = 16, bit = q => (q >= 32 ? -1 : (1 << q) - 1);
  for (let j = 0; j < K; j++) for (let i = 0; i < K; i++) {
    const x = ((i + .5) / K * 2 - 1) * X, y = ((j + .5) / K * 2 - 1) * Z, away = Math.hypot(Math.max(Math.abs(x) - hx, 0), Math.max(Math.abs(y) - hz, 0)) / M; if (away >= 1) continue; let sum = 0;
    for (let a = 0; a < A; a++) { // part of the ray that runs over the plan
      const an = (a + .5) * 2 * Math.PI / A, dx = Math.cos(an), dy = Math.sin(an), tx1 = (-hx - x) / dx, tx2 = (hx - x) / dx, ty1 = (-hz - y) / dy, ty2 = (hz - y) / dy, r0 = Math.max(0, Math.min(tx1, tx2), Math.min(ty1, ty2)), r1 = Math.min(Math.max(tx1, tx2), Math.max(ty1, ty2)); if (r1 <= r0) continue;
      let m = 0; for (let r = r0 + st * .5; r < r1 + st * .5; r += st) { const u = Math.min(N - 1, Math.max(0, (x + dx * r + hx) / cx | 0)), v = Math.min(N - 1, Math.max(0, (y + dy * r + hz) / cz | 0)), k = v * N + u, t = top[k]; if (t <= .02) continue;
        const b = Math.max(low[k], 0), ri = Math.max(r - st * .5, 0), ro = r + st * .5, q1 = Math.round(32 * t * t / (t * t + ri * ri)), q0 = Math.round(32 * b * b / (b * b + ro * ro)); if (q1 > q0) m |= bit(q1) & ~bit(q0); if (m === -1) break; }
      sum += POP[m & 65535] + POP[m >>> 16]; }
    let s = sum / (A * 32); const u = (x + hx) / cx | 0, v = (y + hz) / cz | 0; if (away === 0 && low[Math.min(v, N - 1) * N + Math.min(u, N - 1)] < .04) s = Math.min(s, .5); // stands on the floor: nobody sees the dark below it, and it must not leak out from there
    const w = Math.min(1, Math.max(0, (1 - away) / .5)); out[j * K + i] = Math.round(s * w * w * (3 - 2 * w) * 255 * density);
  }
  return { data: out, K, M, hx, hz };
}
