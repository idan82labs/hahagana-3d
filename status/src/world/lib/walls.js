// Partitions drawn from the wall lists of the layouts (data/layouts/<plan>.json) as long as fitout_<plan>.glb does not exist: walls with door openings and skirting,
// glazed walls with frame, panes and a transom above the door. The result looks like the scene of that file: meshes named `<office>/<layout>/<material>`, level-local.
import * as THREE from 'three';

const SOLID = 'plaster_white', SKIRT = 'skirting', FRAME = 'alu_dark', GLASS = 'glass_partition', FIELD = 1.25; // widest pane
class Sheet { // all faces of one material
  constructor() { this.p = []; this.n = []; this.uv = []; this.pane = []; this.i = []; }
  /** corners counter-clockwise seen from outside, plan coordinates [x, y, z] */
  quad(c, n, uv, pane) { const k = this.p.length / 3; c.forEach((q, j) => { this.p.push(q[0], q[2], -q[1]); this.n.push(n[0], n[2], -n[1]); this.uv.push(...uv[j]); if (pane) this.pane.push(...pane); }); this.i.push(k, k + 1, k + 2, k, k + 2, k + 3); }
  mesh(name, material) { const g = new THREE.BufferGeometry(), f = (a, s) => new THREE.Float32BufferAttribute(a, s); g.setAttribute('position', f(this.p, 3)); g.setAttribute('normal', f(this.n, 3)); g.setAttribute('uv', f(this.uv, 2)); if (this.pane.length) g.setAttribute('_pane', f(this.pane, 4)); g.setIndex(this.i); const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ name: material })); m.name = m.userData.name = name; return m; }
}
/** stretches [s0, s1] of a wall of length L between the openings [{ s0, s1 }] */
export function between(L, holes) { const out = []; let s = 0; for (const h of [...holes].sort((a, b) => a.s0 - b.s0)) { if (h.s0 > s + .01) out.push([s, h.s0]); s = Math.max(s, h.s1); } if (s < L - .01) out.push([s, L]); return out; }
/** door openings along a wall: a door names its wall */
export function openings(w, doors) { const L = Math.hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]), u = [(w.b[0] - w.a[0]) / L, (w.b[1] - w.a[1]) / L]; return (doors || []).filter(d => d.wall === w.id && d.c).map(d => { const s = (d.c[0] - w.a[0]) * u[0] + (d.c[1] - w.a[1]) * u[1], h = (d.w || .9) / 2; return { s0: Math.max(0, s - h), s1: Math.min(L, s + h), h: d.h || 2.1 }; }).filter(o => o.s1 > o.s0 + .05); }

function wall(w, doors, height, sheet) {
  const L = Math.hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]); if (!(L > .02)) return; const u = [(w.b[0] - w.a[0]) / L, (w.b[1] - w.a[1]) / L], n = [-u[1], u[0]], t = (w.t || .1) / 2, H = w.h || height, holes = openings(w, doors);
  const P = (s, d, z) => [w.a[0] + u[0] * s + n[0] * d, w.a[1] + u[1] * s + n[1] * d, z], N = [n[0], n[1], 0], M = [-n[0], -n[1], 0], U = [u[0], u[1], 0], V = [-u[0], -u[1], 0];
  const box = (m, s0, s1, d0, d1, z0, z1, skip = '') => { const q = sheet(m), R = (a, b, c, d) => [[a, c], [b, c], [b, d], [a, d]];
    q.quad([P(s1, d1, z0), P(s0, d1, z0), P(s0, d1, z1), P(s1, d1, z1)], N, R(-s1, -s0, z0, z1)); q.quad([P(s0, d0, z0), P(s1, d0, z0), P(s1, d0, z1), P(s0, d0, z1)], M, R(s0, s1, z0, z1));
    if (!skip.includes('t')) q.quad([P(s0, d0, z1), P(s1, d0, z1), P(s1, d1, z1), P(s0, d1, z1)], [0, 0, 1], R(s0, s1, d0, d1)); if (z0 > .01) q.quad([P(s0, d1, z0), P(s1, d1, z0), P(s1, d0, z0), P(s0, d0, z0)], [0, 0, -1], R(s0, s1, d0, d1));
    if (!skip.includes('e')) { q.quad([P(s1, d0, z0), P(s1, d1, z0), P(s1, d1, z1), P(s1, d0, z1)], U, R(d0, d1, z0, z1)); q.quad([P(s0, d1, z0), P(s0, d0, z0), P(s0, d0, z1), P(s0, d1, z1)], V, R(-d1, -d0, z0, z1)); } };
  if (w.kind !== 'partition_glass') {
    for (const [a, b] of between(L, holes)) { box(SOLID, a, b, -t, t, 0, H); for (const s of [-1, 1]) box(SKIRT, a, b, Math.min(s * t, s * (t + .012)), Math.max(s * t, s * (t + .012)), 0, .08); }
    for (const o of holes) if (o.h < H - .02) box(SOLID, o.s0, o.s1, -t, t, o.h, H, 'e'); return;
  }
  const f = Math.min(t, .03), field = (a, b, z0, z1) => { // frame and panes of one stretch
    const sill = z0 < .01 ? .06 : .035, k = Math.max(1, Math.ceil((b - a) / FIELD)); box(FRAME, a, b, -f, f, z0, z0 + sill); box(FRAME, a, b, -f, f, z1 - .04, z1); const lo = z0 + sill, hi = z1 - .04; if (hi < lo + .05) return;
    for (let i = 0; i <= k; i++) { const c = a + (b - a) * i / k, h = i && i < k ? .0125 : .02, s = i ? (i < k ? c : b - .02) : a + .02; box(FRAME, s - h, s + h, -f, f, lo, hi, 't'); }
    for (let i = 0; i < k; i++) { const s0 = a + (b - a) * i / k + (i ? .0125 : .04), s1 = a + (b - a) * (i + 1) / k - (i < k - 1 ? .0125 : .04); if (s1 < s0 + .03) continue; const r = Math.abs(Math.sin((w.a[0] + s0) * 12.9898 + (w.a[1] + z0) * 78.233) * 43758.5453) % 1; sheet(GLASS).quad([P(s0, 0, lo), P(s1, 0, lo), P(s1, 0, hi), P(s0, 0, hi)], M, [[0, 0], [1, 0], [1, 1], [0, 1]], [s1 - s0, hi - lo, r, 4]); }
  };
  for (const [a, b] of between(L, holes)) field(a, b, 0, H); for (const o of holes) if (o.h < H - .12) field(o.s0, o.s1, o.h, H);
}
/** { scene, count, names }: all offices and layouts of a plan, without those that skip(office, layout) names */
export function wallScene(file, height = 2.95, skip = () => false) {
  const scene = new THREE.Group(), names = []; let count = 0;
  for (const [office, all] of Object.entries(file || {})) for (const [layout, l] of Object.entries(all || {})) {
    if (!Array.isArray(l?.walls) || !l.walls.length || skip(office, layout)) continue; names.push(`${office}/${layout}`); const S = new Map(), sheet = m => S.get(m) || S.set(m, new Sheet()).get(m); for (const w of l.walls) if (w.a && w.b) { wall(w, l.doors, height, sheet); count++; }
    for (const [m, s] of S) scene.add(s.mesh(`${office}/${layout}/${m}`, m));
  }
  return { scene, count, names };
}
