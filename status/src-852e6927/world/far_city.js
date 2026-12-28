// Houses of the far view: footprints (far.bin.gz) -> walls with bay / storey coordinates, flat, hipped and gabled roofs, roof-top clutter.
import * as THREE from 'three';
import { free } from '../core/unpack.js';

const BAY = [3.2, 3.3, 3.6, 3.4, 3.0, 6, 3.6, 4, 3.4, 3.4, 6]; // metres per window axis, by style
const rnd = s => { let a = (s * 2654435761) >>> 0; return () => ((a = (Math.imul(a ^ (a >>> 15), 2246822519) + 0x9e3779b9) >>> 0) / 4294967296); };

class Mesh { // growing arrays: position (three.js axes), normal + storeys, colour, style data, wall coordinates. Typed ones: as lists of numbers the city left 76 MB behind in the first seconds, which closed the page on phones
  constructor() { this.nv = this.ni = 0; this.p = new Float32Array(12288); this.n = new Int8Array(16384); this.c = new Uint8Array(16384); this.s = new Uint8Array(16384); this.u = new Float32Array(8192); this.i = new Uint32Array(6144); }
  /** more room: v corners, i indices */
  room(v, i) { const more = (k, n) => { const a = this[k], b = this[k] = new a.constructor(n); b.set(a); free(a.buffer); }; if (v > this.n.length / 4) { v = Math.ceil(v * 1.6); more('p', v * 3); more('n', v * 4); more('c', v * 4); more('s', v * 4); more('u', v * 2); } if (i > this.i.length) more('i', Math.ceil(i * 1.6)); }
  /** quad or triangle, corners counter-clockwise seen from outside, [x, y, z] in the building frame */
  face(P, uv, col, st, top = 0) {
    const a = P[0], b = P[1], c = P[2], ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2], vx = c[0] - a[0], vy = c[1] - a[1], vz = c[2] - a[2]; let x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx; const l = Math.hypot(x, y, z) || 1; x /= l; y /= l; z /= l;
    if (this.hide && Math.hypot(a[0] - this.at[0], a[1] - this.at[1]) > 1750 /* beyond the shadows of the open country */ && x * (this.at[0] - a[0]) + y * (this.at[1] - a[1]) + z * (20 - a[2]) < -this.hide) return;
    const k = this.nv, m = P.length; this.nv += m; if (this.nv * 4 > this.n.length || this.ni + m * 3 > this.i.length) this.room(this.nv, this.ni + m * 3); const { p, n, c: C, s, u, i } = this;
    for (let j = 0; j < m; j++) { const o = (k + j) * 4, q = (k + j) * 3, w = (k + j) * 2; p[q] = P[j][0]; p[q + 1] = P[j][2]; p[q + 2] = -P[j][1]; n[o] = x * 127; n[o + 1] = z * 127; n[o + 2] = -y * 127; n[o + 3] = top; C[o] = col[0]; C[o + 1] = col[1]; C[o + 2] = col[2]; C[o + 3] = 255; s[o] = st[0]; s[o + 1] = st[1]; s[o + 2] = st[2]; s[o + 3] = st[3]; if (uv) { u[w] = uv[j][0]; u[w + 1] = uv[j][1]; } }
    for (let j = 2; j < m; j++) { i[this.ni++] = k; i[this.ni++] = k + j - 1; i[this.ni++] = k + j; }
  }
  box(cx, cy, z0, z1, ax, ay, hx, hy, col, st) { // a = unit direction of the long side, h = half sizes
    const C = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([i, j]) => [cx + ax * hx * i - ay * hy * j, cy + ay * hx * i + ax * hy * j]); for (let j = 0; j < 4; j++) { const p = C[j], q = C[(j + 1) % 4]; this.face([[...p, z0], [...q, z0], [...q, z1], [...p, z1]], null, col, st); }
    this.face(C.map(p => [...p, z1]), null, col, st);
  }
  geometry() {
    const g = new THREE.BufferGeometry(), v = this.nv, cut = (k, n) => { const a = this[k], b = a.slice(0, n); free(a.buffer); this[k] = null; return b; }; g.setAttribute('position', new THREE.BufferAttribute(cut('p', v * 3), 3)); g.setAttribute('aN', new THREE.BufferAttribute(cut('n', v * 4), 4, true)); g.setAttribute('aC', new THREE.BufferAttribute(cut('c', v * 4), 4, true)); g.setAttribute('aS', new THREE.BufferAttribute(cut('s', v * 4), 4, true)); g.setAttribute('aUV', new THREE.BufferAttribute(cut('u', v * 2), 2));
    g.setIndex(new THREE.BufferAttribute(cut('i', this.ni), 1)); g.computeBoundingSphere(); return g;
  }
}

/** D = arrays of far.bin.gz; at = the building; south = direction of the south in the plan (degrees); sectors = number of angular parts; hide > 0: no surfaces that nobody within so many metres of the building can see, because they face away; returns geometries */
export function cityGeometry(D, { at = [0, 0], south = 0, sectors = 6, detail = 1500, hide = 0 } = {}) {
  const P = D.city_p, S = D.city_s, R = D.city_r, C = D.city_c, N = S.length - 1, RS = R.length / N, out = Array.from({ length: sectors }, () => Object.assign(new Mesh(), { hide, at }));
  for (let i = 0; i < N; i++) {
    const a = S[i], n = S[i + 1] - a; if (n < 3) continue; const [zg, zf, zt, style, roof, seed, dist, sth, crown, crownH] = R.subarray(i * RS, i * RS + RS), wall = C.subarray(i * 6, i * 6 + 3), rc = C.subarray(i * 6 + 3, i * 6 + 6), q = []; let cx = 0, cy = 0, area = 0;
    for (let j = 0; j < n; j++) { const x = P[(a + j) * 2], y = P[(a + j) * 2 + 1]; q.push([x, y]); cx += x / n; cy += y / n; } for (let j = 0; j < n; j++) { const u = q[j], v = q[(j + 1) % n]; area += u[0] * v[1] - v[0] * u[1]; } area = Math.abs(area) / 2;
    const m = out[Math.floor(((Math.atan2(cy - at[1], cx - at[0]) + 2 * Math.PI) % (2 * Math.PI)) / (2 * Math.PI) * sectors) % sectors], near = dist < detail, flat = roof === 0, par = flat && near ? .9 : 0, H = zt - zf, st = Math.max(1, Math.round((H - (flat ? .8 : 0)) / sth)), f = (H - (flat ? .8 : 0)) / st, bay = BAY[style], r = rnd(i + 7);
    let best = 0, ax = 1, ay = 0; // direction of the longest wall
    for (let j = 0; j < n; j++) {
      const u = q[j], v = q[(j + 1) % n], dx = v[0] - u[0], dy = v[1] - u[1], L = Math.hypot(dx, dy); if (L < .05) continue; if (L > best) { best = L; ax = dx / L; ay = dy / L; }
      const b = L < 1.4 ? 0 : Math.max(1, Math.round(L / bay)), v0 = (zg - zf) / f, v1 = H / f, k = [style, seed, (j * 37 + i * 11) & 255, b ? 0 : 1]; m.face([[...u, zg], [...v, zg], [...v, zt], [...u, zt]], [[0, v0], [b, v0], [b, v1], [0, v1]], wall, k, Math.min(127, st));
      if (par) m.face([[...v, zt - par], [...u, zt - par], [...u, zt], [...v, zt]], null, wall, [style, seed, 0, 1]);
    }
    // oriented extent
    let u0 = 1e9, u1 = -1e9, w0 = 1e9, w1 = -1e9; for (const p of q) { const u = (p[0] - cx) * ax + (p[1] - cy) * ay, w = -(p[0] - cx) * ay + (p[1] - cy) * ax; u0 = Math.min(u0, u); u1 = Math.max(u1, u); w0 = Math.min(w0, w); w1 = Math.max(w1, w); }
    let lx = ax, ly = ay, hu = (u1 - u0) / 2, hw = (w1 - w0) / 2, mx = cx + ax * (u0 + u1) / 2 - ay * (w0 + w1) / 2, my = cy + ay * (u0 + u1) / 2 + ax * (w0 + w1) / 2; if (hw > hu) { [hu, hw] = [hw, hu]; [lx, ly] = [-ly, lx]; }
    const RK = [style, seed, 0, 2];
    if (flat || roof === 3 || roof === 4) {
      const T = n === 4 ? [[0, 1, 2], [0, 2, 3]] : THREE.ShapeUtils.triangulateShape(q.map(p => new THREE.Vector2(p[0], p[1])), []); for (const t of T) { let [p0, p1, p2] = t.map(k => [...q[k], zt - par]); if ((p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0]) < 0) [p1, p2] = [p2, p1]; m.face([p0, p1, p2], [p0, p1, p2].map(p => [(p[0] - mx) * lx + (p[1] - my) * ly + 200, -(p[0] - mx) * ly + (p[1] - my) * lx + 200]), rc, RK); }
    } else { // roof surfaces from every wall to the ridge; exact for rectangles, plausible for corners
      const e = roof === 1 ? Math.max(.05, hu - hw) : hu, h = Math.min(4.2, hw * (roof === 1 ? .46 : .30)), ridge = p => { const u = Math.max(-e, Math.min(e, (p[0] - mx) * lx + (p[1] - my) * ly)); return [mx + lx * u, my + ly * u, zt + h]; }, o = .35;
      for (let j = 0; j < n; j++) { const g = p => { const dx = p[0] - mx, dy = p[1] - my, l = Math.hypot(dx, dy) || 1; return [p[0] + dx / l * o, p[1] + dy / l * o, zt - .12]; }, u = g(q[j]), v = g(q[(j + 1) % n]), ru = ridge(q[j]), rv = ridge(q[(j + 1) % n]); if (Math.hypot(ru[0] - rv[0], ru[1] - rv[1]) < .2) m.face([u, v, ru], null, rc, RK); else m.face([u, v, rv, ru], null, rc, RK); }
    }
    if (crown > 0) { // roof-top storey; on the two white towers an open pavilion with a flat pyramid
      const k = Math.sqrt(crown), a = hu * k, b = hw * k, z0 = zt - (near ? .9 : 0); if (crown > .55) { for (const [i, j] of [[-1, -1], [1, -1], [1, 1], [-1, 1], [0, -1], [0, 1], [-1, 0], [1, 0]]) m.box(mx + lx * a * i - ly * b * j, my + ly * a * i + lx * b * j, z0, zt + crownH * .62, lx, ly, .35, .35, wall, [style, seed, 0, 1]); m.box(mx, my, z0, zt + crownH * .55, lx, ly, a * .45, b * .45, wall, [style, seed, 0, 1]);
        const E = 1.12, C = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([i, j]) => [mx + lx * a * E * i - ly * b * E * j, my + ly * a * E * i + lx * b * E * j]), W = [232, 228, 218]; for (let j = 0; j < 4; j++) { const p = C[j], q = C[(j + 1) % 4]; m.face([[...p, zt + crownH * .6], [...q, zt + crownH * .6], [...q, zt + crownH * .68], [...p, zt + crownH * .68]], null, W, [style, seed, 0, 1]); m.face([[...p, zt + crownH * .68], [...q, zt + crownH * .68], [mx, my, zt + crownH]], null, W, [style, seed, 0, 1]); } }
      else m.box(mx, my, z0, zt + crownH, lx, ly, a, b, wall, [style, seed, 0, 1]);
    }
    if (!near || !flat) { if (flat && dist < 4000 && area > 220 && H > 8) m.box(mx, my, zt, zt + 2.6, lx, ly, 2.2, 2.6, wall, [style, seed, 0, 1]); continue; }
    // --- roof tops: stair head, solar water heaters in rows, cooling units on halls
    const z = zt - par, plain = [style, seed, 0, 1], white = [228, 228, 224];
    if (style === 0 || style === 1 || style === 8 || style === 9 || style === 3 || style === 2) {
      if (area > 150) { const k = Math.max(1, Math.round(hu / 14)); for (let j = 0; j < k; j++) { const u = ((j + .5) / k * 2 - 1) * hu * .8; m.box(mx + lx * u, my + ly * u, z, z + 2.9, lx, ly, 2.1, 2.7, wall, plain); } }
      const want = Math.min(26, Math.round(area / 36 * (style === 1 || style === 8 ? .35 : 1))), rows = hw > 4.5 ? 2 : 1, step = Math.max(2.3, hu * 2 * rows / Math.max(1, want)); let sx = .35, sy = .94; if (sx * -ly + sy * lx < 0) { sx = -sx; sy = -sy; } // panels look south
      const S_ = [Math.cos(south * Math.PI / 180), Math.sin(south * Math.PI / 180)];
      for (let j = 0, k = 0; k < want && j < 60; j++) { const u = -hu * .9 + (j + .3 + .4 * r()) * step / rows, w = rows === 2 ? (j & 1 ? .48 : -.48) * hw : (r() - .5) * hw; if (u > hu * .92) break; k++; const x = mx + lx * u - ly * w, y = my + ly * u + lx * w; if (area < hu * hw * 4 * .8 && !inside(x, y, q)) continue; const t = [-S_[1], S_[0]];
        m.box(x - S_[0] * .7, y - S_[1] * .7, z + 1.0, z + 1.58, t[0], t[1], .75, .28, white, plain); const c = 1.0, o = .75; m.face([[x + S_[0] * o - t[0] * c, y + S_[1] * o - t[1] * c, z + .25], [x + S_[0] * o + t[0] * c, y + S_[1] * o + t[1] * c, z + .25], [x - S_[0] * o * .6 + t[0] * c, y - S_[1] * o * .6 + t[1] * c, z + 1.15], [x - S_[0] * o * .6 - t[0] * c, y - S_[1] * o * .6 - t[1] * c, z + 1.15]], null, [40, 46, 70], [style, seed, 0, 3]); }
    } else if (area > 260) for (let j = 0; j < Math.min(9, area / 260); j++) { const u = (r() * 2 - 1) * hu * .8, w = (r() * 2 - 1) * hw * .7, x = mx + lx * u - ly * w, y = my + ly * u + lx * w; if (inside(x, y, q)) m.box(x, y, z, z + 1 + r() * 1.2, lx, ly, .8 + r(), .7 + r() * .8, [190, 192, 192], plain); }
  }
  return out.filter(m => m.ni).map(m => m.geometry());
}
const inside = (x, y, q) => { let c = false; for (let i = 0, j = q.length - 1; i < q.length; j = i++) if ((q[i][1] > y) !== (q[j][1] > y) && x < (q[j][0] - q[i][0]) * (y - q[i][1]) / (q[j][1] - q[i][1]) + q[i][0]) c = !c; return c; };
