// Route search on one storey: A* over a lattice. The clearances are kept between searches (typed arrays, nothing allocated per step), so that the
// second click on a floor costs a few milliseconds; `warm()` fills them ahead of time in small slices.
import { bbox, pip } from './math.js';
const WIDE = .6, NO = -1; // from .6 m of spare room on, a place is as good as any other
let S = null; const scratch = n => { if (!S || S.n < n) S = { n, g: new Float32Array(n), from: new Int32Array(n), mark: new Int32Array(n), run: 0, f: [], q: [] }; return S; };

export class Lattice {
  constructor(L, cell, fly, box) {
    this.L = L; this.cell = cell; this.fly = fly; [this.x0, this.y0] = box; this.W = Math.ceil((box[2] - box[0]) / cell) + 1; this.H = Math.ceil((box[3] - box[1]) / cell) + 1; const n = this.n = this.W * this.H; this.box = box; this.rev = L.obs.rev; this.next = 0;
    this.r = new Float32Array(n).fill(NaN); this.zone = new Int16Array(n).fill(-2); this.z = L.open && L.ground ? new Float32Array(n).fill(NaN) : null;
    this.shun = L.rooms.filter(r => /^(mamad|wc|stairs|utility|shaft)/.test(r.kind)).map(r => ({ b: bbox(r.poly), P: r.poly })); // shelters, WCs, stairs and service rooms are no thoroughfare
  }
  room(k) { let v = this.r[k]; if (v !== v) { const i = k % this.W; v = this.r[k] = this.L.room(this.x0 + i * this.cell, this.y0 + (k - i) / this.W * this.cell, WIDE, this.fly); } return v; }
  _zone(k) { const i = k % this.W, x = this.x0 + i * this.cell, y = this.y0 + (k - i) / this.W * this.cell; let z = -1; for (let s = 0; s < this.shun.length; s++) { const { b, P } = this.shun[s]; if (x > b[0] && y > b[1] && x < b[2] && y < b[3] && pip(P, x, y)) { z = s; break; } } return (this.zone[k] = z); }
  _height(k) { const i = k % this.W; return (this.z[k] = this.L.floorZ(this.x0 + i * this.cell, this.y0 + (k - i) / this.W * this.cell, 0)); }
  has(p) { const b = this.box; return p[0] > b[0] && p[1] > b[1] && p[0] < b[2] && p[1] < b[3]; }
  /** compute clearances for about `ms` milliseconds → true when all are known */
  warm(ms) { const t = performance.now(); while (this.next < this.n) { for (let e = Math.min(this.n, this.next + 64); this.next < e; this.next++) if (this.room(this.next) >= 0) this._zone(this.next); if (performance.now() - t > ms) return false; } return true; }

  /** → [[x,y],…] from A to B, null (there is no way) or undefined (gave up after maxNodes) */
  find(A, B, greed = 1, maxNodes = 150000) {
    const { W, H, x0, y0, cell, L, fly, z } = this, { g, from, mark, f, q } = scratch(this.n), run = (S.run += 2), shut = run + 1, skip = this.shun.map(s => pip(s.P, ...A) || pip(s.P, ...B)); let size = 0;
    const push = (c, k) => { let i = size++; while (i) { const p = (i - 1) >> 1; if (f[p] <= c) break; f[i] = f[p]; q[i] = q[p]; i = p; } f[i] = c; q[i] = k; };
    const pop = () => { const top = q[0], c = f[--size], k = q[size]; let i = 0; for (;;) { let n = 2 * i + 1; if (n >= size) break; if (n + 1 < size && f[n + 1] < f[n]) n++; if (f[n] >= c) break; f[i] = f[n]; q[i] = q[n]; i = n; } f[i] = c; q[i] = k; return top; };
    const X = k => x0 + (k % W) * cell, Y = k => y0 + ((k / W) | 0) * cell, far = k => Math.hypot(X(k) - B[0], Y(k) - B[1]), i0 = Math.floor((A[0] - x0) / cell), j0 = Math.floor((A[1] - y0) / cell);
    for (const R of [0, 1]) { for (let i = Math.max(0, i0 - R); i <= Math.min(W - 1, i0 + 1 + R); i++) for (let j = Math.max(0, j0 - R); j <= Math.min(H - 1, j0 + 1 + R); j++) { const k = i + j * W; if (mark[k] >= run || this.room(k) < 0 || L.blocked(A[0], A[1], X(k), Y(k), null, fly)) continue; mark[k] = run; g[k] = Math.hypot(X(k) - A[0], Y(k) - A[1]); from[k] = NO; push(g[k] + greed * far(k), k); } if (size) break; }
    const near = 2.02 * cell * cell, D = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]], lift = cell * 1.1 + .08; // outdoors: no way over retaining walls
    for (let n = 0; size; n++) {
      if (n > maxNodes) return undefined; const k = pop(); if (mark[k] === shut) continue; mark[k] = shut; const i = k % W, j = (k / W) | 0, x = x0 + i * cell, y = y0 + j * cell, bx = x - B[0], by = y - B[1];
      if (bx * bx + by * by <= near && !L.blocked(x, y, B[0], B[1], null, fly)) { const P = [B]; for (let c = k; c !== NO; c = from[c]) P.push([X(c), Y(c)]); P.push(A); return P.reverse(); }
      for (let d = 0; d < 8; d++) {
        const a = i + D[d][0], b = j + D[d][1]; if (a < 0 || b < 0 || a >= W || b >= H) continue; const m = a + b * W; if (mark[m] === shut) continue; const r = this.room(m); if (r < 0 || (d > 3 && (this.room(a + j * W) < 0 || this.room(i + b * W) < 0))) continue;
        if (z) { const u = z[m] === z[m] ? z[m] : this._height(m), v = z[k] === z[k] ? z[k] : this._height(k); if (Math.abs(u - v) > lift) continue; }
        const s = this.zone[m] === -2 ? this._zone(m) : this.zone[m], t = 1 - Math.min(r, WIDE) / WIDE, c = g[k] + (d > 3 ? 1.41421 : 1) * cell * (1 + 2.2 * t * t + (s >= 0 && !skip[s] ? 5 : 0)); if (mark[m] !== run || c < g[m]) { mark[m] = run; g[m] = c; from[m] = k; push(c + greed * far(m), m); }
      }
    }
    return null;
  }
}
