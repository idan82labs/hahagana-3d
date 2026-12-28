// Where the daylight of a room comes from: the windows around the camera, and the spots on floor, walls and furniture that the sun reaches through them. The final gather (rtfx.js) aims at the windows and connects to the spots like to lamps,
// instead of waiting until a ray gets there by chance. Light from elsewhere is found as before; nothing is lost and nothing counts twice (glsl/rtfx_gather.glsl.js, GUIDE). Rays: the Rust engine on the processor (rt.pick, rt.occluded).
import * as THREE from 'three'; import { houseOf } from '../core/house.js';

const WIN = 8, SPOT = 64, PIECE = 2.8, LOOK = { medium: 8, high: 16, ultra: 24 }; // windows and sun spots the shader knows, longest piece of a curtain wall that is judged as one (m), spots a pixel looks at in a frame

export function createGuide(ctx) {
  const V4 = n => ({ value: Array.from({ length: n }, () => new THREE.Vector4()) }), light = () => ctx.materials?.light, ray = new THREE.Ray(), eye = new THREE.Vector3(), look = new THREE.Vector3(), sunWas = new THREE.Vector3(), v = new THREE.Vector3();
  const uniforms = { /** both ends in the plan, world x z x z, outside on the right */ uWinA: V4(WIN), /** lower and upper edge (world), weight, m² of the sun's beam it lets in */ uWinB: V4(WIN), /** points in the sun: place (world), colour of the surface as three bytes */ uSpot: V4(SPOT), /** normal, cosine to the sun */ uSpotN: V4(SPOT), /** x windows, y spots, z how many of those a pixel looks at stand for one m² across the sun, w how many that are */ uGuide: { value: new THREE.Vector4() } };
  let pieces = [], level = -1, floor = NaN, cursor = 0, rounds = 0, list = [], beam = 0, ring = [], at = 0, turn = 0;
  const free = (from, to) => { ray.origin.copy(from); ray.direction.subVectors(to, from); const d = ray.direction.length(); ray.direction.divideScalar(d); return !ctx.rt.occluded(ray, d); };

  /** the glazing of a storey in pieces: curtain walls every few metres, windows one by one */
  function cut(l) {
    const F = light()?.plans?.[l]?.facade || [], top = Math.min(houseOf(ctx).levels[l]?.clear ?? 2.95, 6.2); pieces = [];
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
  /** diffuse colour of what a ray has hit (linear) as three bytes; null for leaves, light shines through them */
  function colourOf(h) { const t = ctx.materials?.table?.texture.image, o = h.row * (t?.width || 0) * 4; if (!t || !h.albedo || t.data[o + 17] & 40) return null; const k = 242 * (1 - (t.data[o + 4] || 0)), byte = i => Math.round(Math.min(255, Math.max(0, h.albedo[i] * k))); return byte(0) + 256 * byte(1) + 65536 * byte(2); }
  /** follows the sun beam number `turn` through a window: where does it end. The numbers of a sequence that fills windows evenly, so 64 beams do the work of some hundred random ones */
  function shine() {
    const k = turn++, u = a => (.5 + k * a) % 1; let x = u(.8191725134) * beam; const q = list.find(w => w.sun > 0 && (x -= w.sun) < 0) || list.find(w => w.sun > 0), S = ctx.G.uSunDir.value, e = q.p(q.s0 + (q.s1 - q.s0) * u(.6710436067)); ray.direction.copy(S).negate(); ray.origin.set(e[0], floor + q.y0 + (q.y1 - q.y0) * u(.5497004779), e[1]).addScaledVector(q.n, -.12);
    let h; for (let i = 0; i < 5; i++) { h = ctx.rt.pick(ray, 60); if (!h || !/^glass/.test(h.material || '')) break; ray.origin.copy(h.point).addScaledVector(S, -.02); } if (!h || !h.inside) return null; // pick() stops at panes
    const c = h.normal.dot(S), n = c < 0 ? h.normal.negate() : h.normal, colour = Math.abs(c) > .03 ? colourOf(h) : null; if (colour === null) return null; ray.direction.copy(S); ray.origin.copy(h.point).addScaledVector(n, .012); return ctx.rt.occluded(ray, 250) ? null : { p: h.point, n, c: Math.abs(c), colour }; // all the way back: mullions, trees, the house opposite
  }
  /** once per frame. l = storey (-1: none), y = its floor (world), all = no work left for later frames, sunny = look for spots in the sun */
  function update(l, y, all, sunny = true) {
    const g = uniforms.uGuide.value; if (l < 0 || !ctx.rt?.occluded || !light()?.plans?.[l]) { g.set(0, 0, 0, 0); level = -1; return; } if (l !== level || Math.abs(y - floor) > .02) { level = l; floor = y; cut(l); cursor = rounds = 0; list = []; ring = []; } if (!pieces.length) { g.set(0, 0, 0, 0); return; }
    const cam = ctx.camera; cam.getWorldPosition(eye); cam.getWorldDirection(look); const from = [eye.clone()]; ray.origin.copy(eye); for (const k of [-.45, 0, .45]) { ray.direction.copy(look).applyAxisAngle(THREE.Object3D.DEFAULT_UP, k).setY(look.y * .3 - .05).normalize(); const h = ctx.rt.pick(ray, 14), d = (h?.distance ?? 14) * .7; ray.origin.copy(eye); from.push(eye.clone().addScaledVector(ray.direction, d)); } for (const o of from) o.y = Math.min(Math.max(o.y, floor + .4), floor + 2);
    for (let i = all || !rounds ? pieces.length : 6; i > 0; i--) { judge(pieces[cursor], from); if (++cursor >= pieces.length) { cursor = 0; rounds++; } } choose();
    const S = ctx.G.uSunDir.value; if (S.distanceToSquared(sunWas) > 1e-6) { sunWas.copy(S); ring = []; } if (beam <= 0 || !sunny) ring = []; else for (let i = ring.length < SPOT ? SPOT : 6; i > 0; i--) { ring[at] = shine(); at = (at + 1) % SPOT; }
    let n = 0; for (const h of ring) if (h) { uniforms.uSpot.value[n].set(h.p.x, h.p.y, h.p.z, h.colour); uniforms.uSpotN.value[n++].set(h.n.x, h.n.y, h.n.z, h.c); }
    const many = Math.min(n, LOOK[ctx.quality.name] ?? 16); g.set(list.length, n, n ? many * SPOT / (n * beam) : 0, many);
  }
  return { uniforms, update, /** look for everything again, the room has changed */ reset() { level = -1; }, get windows() { return list; }, get spots() { return ring.filter(Boolean); }, get pieces() { return pieces; } };
}
