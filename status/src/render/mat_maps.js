// Auxiliary maps of the uber shader in ONE RGBA8 array (texture units are scarce: 16 per fragment shader), 768 x 512, repeating, with mips:
//   layer 0     tileable macro noise (mat_textures.js)
//   layer 1     emission of the facade, perimeter x height (mat_light.js)
//   layers 2-4  furniture heights per level, four levels per layer (value * 2.55 m above the floor, 0 = nothing)
//   layer 6     fine mineral structure for close-ups (gritNoise in mat_textures.js), .48 x .32 m
//   layer 7     soft undulation of floors, sheet metal and lacquer (waveNoise in mat_textures.js)
//   layer 5 r   the same for everything that stands outside: vehicles, shrubs, benches (height above its own ground); a = the blue-noise tile of the pipeline (64 x 64, repeated)
// The height maps darken the floor under desks, chairs and cars and keep lamps from being mirrored "through" them. They are painted on the CPU from
// small top-view stamps of the assets (instancer.js), one level per frame, a moment after the last change.
import * as THREE from 'three';
import { G } from './globals.js';

export const MW = 768, MH = 512, MAX_H = 2.55; const SITE = 11, LAYERS = 8, IN = { x: -3, y: -4, w: 76.8, h: 51.2 }, OUT = { x: -125, y: -145, w: 320, h: 320 }; // B frame, metres

export function createMaps(ctx, U) {
  const { renderer } = ctx, gl = renderer.getContext(), T = gl.TEXTURE_2D_ARRAY, ext = new THREE.ExternalTexture(null), heights = [], pending = new Map(); let tex = null, mips = false; ext.isDataArrayTexture = true;
  U.uMapArr = { value: ext }; U.uFurnXf = { value: new THREE.Vector4(1 / IN.w, -1 / IN.h, -IN.x / IN.w, -IN.y / IN.h) }; U.uSiteXf = { value: new THREE.Vector4(1 / OUT.w, -1 / OUT.h, -OUT.x / OUT.w, -OUT.y / OUT.h) }; U.uFurnOn = { value: new Float32Array(12) }; // u from X, v from y_B = -Z
  const layerOf = l => (l === SITE ? 5 : 2 + (l >> 2)), chan = l => (l === SITE ? 0 : l & 3), bind = () => {
    const S = renderer.state; S.activeTexture(gl.TEXTURE0); if (!tex) { tex = gl.createTexture(); S.bindTexture(T, tex); gl.texStorage3D(T, Math.floor(Math.log2(MW)) + 1, gl.RGBA8, MW, MH, LAYERS); gl.texParameteri(T, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(T, gl.TEXTURE_MAG_FILTER, gl.LINEAR); gl.texParameteri(T, gl.TEXTURE_WRAP_S, gl.REPEAT); gl.texParameteri(T, gl.TEXTURE_WRAP_T, gl.REPEAT); ext.sourceTexture = tex; } else S.bindTexture(T, tex);
    S.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); S.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); S.pixelStorei(gl.UNPACK_ALIGNMENT, 4); };
  /** replace a whole layer (RGBA8, MW x MH) at the next update */
  const set = (layer, px) => { pending.set(layer, px); };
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
  function noise() { const n = G.uBlueNoise?.value?.image, d = n?.width === 64 ? n.data : null; if (d === tile) return; tile = d; const a = heights[5] ??= new Uint8Array(MW * MH * 4); for (let j = 0, o = 3; j < MH; j++) for (let i = 0; i < MW; i++, o += 4) a[o] = d ? d[(j & 63) * 64 + (i & 63)] : (i * 97 + j * 57 + (i * j >> 3) * 31) & 255; pending.set(5, a); }
  function update() { noise(); if (!pending.size) return; bind(); for (const [l, px] of pending) gl.texSubImage3D(T, 0, 0, 0, l, MW, MH, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); pending.clear(); gl.generateMipmap(T); mips = true; ctx.pipeline?.history?.soften?.(); }
  return { set, furniture, update, SITE, get bytes() { return Math.round(MW * MH * 4 * LAYERS * 4 / 3); } };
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
