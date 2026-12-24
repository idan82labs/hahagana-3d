// Where the daylight of a room comes from: the windows around the camera, and the spots on floor, walls and furniture that the sun reaches through them. The final gather (rtfx.js) sends most of its rays there instead of waiting until
// one gets there by chance. Light from elsewhere is found as before; nothing is lost and nothing counts twice, whatever this file says (glsl/rtfx_gather.glsl.js, GUIDE). Rays: the Rust engine on the processor (rt.pick, rt.occluded).
import * as THREE from 'three';

const SPOTS = false; // discs around points in the sun: right on average, but not worth their price yet
const WIN = 8, SPOT = 24, RING = 72, PIECE = 2.8, WIDE = [.15, 2.5, 2.2]; // windows and sun spots the shader knows, tries that stand for the spots, longest piece of a curtain wall that is judged as one (m); radius of a disc: least, most (m), share of the way to its neighbour

export function createGuide(ctx) {
  const V4 = n => ({ value: Array.from({ length: n }, () => new THREE.Vector4()) }), light = () => ctx.materials?.light, ray = new THREE.Ray(), eye = new THREE.Vector3(), look = new THREE.Vector3(), sunWas = new THREE.Vector3(), v = new THREE.Vector3();
  const uniforms = { /** both ends in the plan, world x z x z, outside on the right */ uWinA: V4(WIN), /** lower and upper edge (world), weight, m² of the sun's beam it lets in */ uWinB: V4(WIN), /** discs around points in the sun: middle (world), radius */ uSpot: V4(SPOT), /** normal, m² across the sun that the disc stands for */ uSpotN: V4(SPOT), /** x windows, y discs */ uGuide: { value: new THREE.Vector4() } };
  let pieces = [], level = -1, floor = NaN, cursor = 0, rounds = 0, list = [], beam = 0, ring = [], at = 0, seed = 1; const rnd = () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296);
  const free = (from, to) => { ray.origin.copy(from); ray.direction.subVectors(to, from); const d = ray.direction.length(); ray.direction.divideScalar(d); return !ctx.rt.occluded(ray, d); };

  /** the glazing of a storey in pieces: curtain walls every few metres, windows one by one */
  function cut(l) {
    const F = light()?.plans?.[l]?.facade || [], L = ctx.levels.levels[l], top = L.h > 5 ? Math.min(L.h - .75, 6.2) : ctx.levels.ceiling || 2.95; pieces = [];
    for (const f of F) {
      if (f.screen) continue; const len = Math.hypot(f.b[0] - f.a[0], f.b[1] - f.a[1]), d = [(f.b[0] - f.a[0]) / len, (f.b[1] - f.a[1]) / len], p = s => [f.a[0] + d[0] * s, -(f.a[1] + d[1] * s)], n = Math.max(1, Math.round(len / PIECE));
      const parts = f.windows?.length ? f.windows.map(w => [w.s0, w.s1, Math.max(0, w.sill), Math.min(w.head, top)]) : Array.from({ length: n }, (_, i) => [len * i / n, len * (i + 1) / n, .05, Math.min(f.top ?? top, top)]);
      parts.forEach(([s0, s1, y0, y1], i) => pieces.push({ f, i, s0, s1, y0, y1, p, n: new THREE.Vector3(d[1], 0, d[0]), A: (s1 - s0) * (y1 - y0), score: 0 }));
    }
  }
  /** how much of the sky a piece shows to some places around the camera: area as seen from there, if nothing stands in between */
  function judge(q, from) {
    let sum = 0; for (const o of from) { let k = 0; const c = q.p((q.s0 + q.s1) / 2); v.set(c[0], floor + (q.y0 + q.y1) / 2, c[1]).sub(o); const d = v.length(), cos = v.dot(q.n) / d; if (cos < .03 || d > 45) continue;
      for (let j = 0; j < 3; j++) { const e = q.p(q.s0 + (q.s1 - q.s0) * (.2 + .3 * j)); v.set(e[0], floor + q.y0 + (q.y1 - q.y0) * (.75 - .2 * j), e[1]).addScaledVector(q.n, -.4); if (free(o, v)) k++; } sum += k / 3 * q.A * cos / (d * d + 1); }
    q.score += (sum / from.length - q.score) * (rounds > 1 ? .5 : 1);
  }
  /** neighbours that count alike become one window; the best eight remain */
  function choose() {
    const best = Math.max(...pieces.map(q => q.score), 0), runs = []; for (const q of pieces) { if (q.score < best * .02 || q.score < 1e-4) continue; const r = runs.at(-1); if (r && !q.f.windows?.length && r.f === q.f && r.last === q.i - 1 && r.s1 - r.s0 < 9 && q.score < 3 * r.top && r.top < 3 * q.score) { r.s1 = q.s1; r.last = q.i; r.score += q.score; r.top = Math.max(r.top, q.score); r.A += q.A; } else runs.push({ ...q, last: q.i, top: q.score }); }
    list = runs.sort((a, b) => b.score - a.score).slice(0, WIN); beam = 0; const S = ctx.G.uSunDir.value, up = ctx.G.uSunE.value.y > 1e-3 && S.y > .015; for (const q of list) { q.sun = up ? Math.max(0, S.dot(q.n)) * q.A : 0; if (q.sun < .02 * q.A) q.sun = 0; beam += q.sun; }
    list.forEach((q, i) => { const a = q.p(q.s0), b = q.p(q.s1); uniforms.uWinA.value[i].set(a[0], a[1], b[0], b[1]); uniforms.uWinB.value[i].set(floor + q.y0, floor + q.y1, q.score / Math.max(q.A, .01), q.sun); });
  }
  /** follows a beam through a random point of a window: where does it end (panes count as hits for pick()) */
  function shine() {
    let x = rnd() * beam, q = list.find(w => (x -= w.sun) < 0) || list.find(w => w.sun > 0); const S = ctx.G.uSunDir.value, e = q.p(q.s0 + (q.s1 - q.s0) * rnd()), W = new THREE.Vector3(e[0], floor + q.y0 + (q.y1 - q.y0) * rnd(), e[1]); ray.direction.copy(S); ray.origin.copy(W).addScaledVector(q.n, .3); if (ctx.rt.occluded(ray, 250)) return null;
    ray.direction.copy(S).negate(); ray.origin.copy(W).addScaledVector(q.n, -.12); let h; for (let i = 0; i < 5; i++) { h = ctx.rt.pick(ray, 60); if (!h || !/^glass/.test(h.material || '')) break; ray.origin.copy(h.point).addScaledVector(S, -.02); } if (!h || !h.inside) return null; const c = h.normal.dot(S); return Math.abs(c) < .03 ? null : { p: h.point, n: c < 0 ? h.normal.negate() : h.normal, c: Math.abs(c) };
  }
  /** once per frame. l = storey (-1: none), y = its floor (world), all = no work left for later frames */
  function update(l, y, all) {
    const g = uniforms.uGuide.value; if (l < 0 || !ctx.rt?.occluded || !light()?.plans?.[l]) { g.set(0, 0, 0, 0); level = -1; return; } if (l !== level || Math.abs(y - floor) > .02) { level = l; floor = y; cut(l); cursor = rounds = 0; list = []; ring = []; } if (!pieces.length) { g.set(0, 0, 0, 0); return; }
    const cam = ctx.camera; cam.getWorldPosition(eye); cam.getWorldDirection(look); const from = [eye.clone()]; ray.origin.copy(eye); for (const k of [-.45, 0, .45]) { ray.direction.copy(look).applyAxisAngle(THREE.Object3D.DEFAULT_UP, k).setY(look.y * .3 - .05).normalize(); const h = ctx.rt.pick(ray, 14), d = (h?.distance ?? 14) * .7; ray.origin.copy(eye); from.push(eye.clone().addScaledVector(ray.direction, d)); } for (const o of from) o.y = Math.min(Math.max(o.y, floor + .4), floor + 2);
    for (let i = all || !rounds ? pieces.length : 6; i > 0; i--) { judge(pieces[cursor], from); if (++cursor >= pieces.length) { cursor = 0; rounds++; } } choose();
    const S = ctx.G.uSunDir.value; if (S.distanceToSquared(sunWas) > 1e-6) { sunWas.copy(S); ring = []; } if (beam <= 0 || !SPOTS) ring = []; else for (let i = ring.length < RING ? RING : 6; i > 0; i--) { ring[at] = shine(); at = (at + 1) % RING; }
    const hits = ring.filter(Boolean), n = Math.min(SPOT, hits.length), first = hits.length ? Math.floor(rnd() * hits.length) : 0, part = n ? beam * hits.length / RING / n : 0; // m² of the beam that one of them stands for
    for (let i = 0; i < n; i++) { // as wide as the way to the second nearest other point on the same surface: in a narrow stripe small, on a sunny floor so large that nothing is left between them
      const h = hits[(first + i) % hits.length]; let a = 9, b = 9; for (const o of hits) if (o !== h && o.n.dot(h.n) > .95 && Math.abs(v.subVectors(o.p, h.p).dot(h.n)) < .06) { const d = v.length(); if (d < a) { b = a; a = d; } else if (d < b) b = d; }
      const r = Math.min(WIDE[1], Math.max(WIDE[0], b * WIDE[2])); uniforms.uSpot.value[i].set(h.p.x, h.p.y, h.p.z, r); uniforms.uSpotN.value[i].set(h.n.x, h.n.y, h.n.z, Math.min(part, Math.PI * r * r * h.c)); }
    g.set(list.length, n, 0, 0);
  }
  return { uniforms, update, get windows() { return list; }, get spots() { return ring.filter(Boolean); }, get pieces() { return pieces; } };
}
