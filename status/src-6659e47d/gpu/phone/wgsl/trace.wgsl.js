// Rays against the two-level hierarchy of 8-wide compressed nodes (Ylitie, Karras & Laine 2017). Nodes hold their children in the slot that lies in the child's
// direction, so the ray's octant gives the order of visits. rt-gpu/src/walk.rs is the same on the processor.
// Triangles: edge functions of the corners as seen from the ray's origin. Neighbours compute the same numbers for their common edge, so rays do not slip through. Below an instance everything is in steps
// of its piece's grid; t stays in metres, because the direction is scaled along.
const walk = ({ name, any }) => /* wgsl */ `
fn ${name}(org: vec3f, dir: vec3f, limit: f32) -> ${any ? 'vec3f' : 'Hit'} {
  var stack: array<vec2u, STACK>; var sp = 0u; var base = 0u; var inst = NONE; var entry = 0u;
  var o = org; var d = dir; var inv = safe_inv(d); var oct = octant(d);
  var ng = vec2u(S.root, 0x80000000u); // (first child, hit inner nodes << 24 | which slots are inner nodes) or (first triangle, hit triangles)
  ${any ? 'var tr = vec3f(1.0); let far = limit;' : 'var far = limit; var best = Hit(limit, NONE, NONE);'}
  for (var guard = 0u; guard < 4096u; guard++) {
    var tg = vec2u(0u);
    if (ng.y > 0x00ffffffu) {
      let bit = firstLeadingBit(ng.y); ng.y &= ~(1u << bit);
      if (ng.y > 0x00ffffffu && sp < STACK) { stack[sp] = ng; sp++; }
      let slot = (bit - 24u) ^ oct; let at = 5u * (ng.x + countOneBits(ng.y & ((1u << slot) - 1u) & 255u));
      let n0 = nodes[at]; let n1 = nodes[at + 1u]; let n2 = nodes[at + 2u]; let n3 = nodes[at + 3u]; let n4 = nodes[at + 4u];
      let step = bitcast<vec3f>((vec3u(n0.w, n0.w >> 8u, n0.w >> 16u) & vec3u(255u)) << vec3u(23u)) * inv;
      let start = (bitcast<vec3f>(n0.xyz) - o) * inv;
      let hits = four(n1.z, vec3u(n2.x, n2.z, n3.x), vec3u(n3.z, n4.x, n4.z), step, start, oct, far) | four(n1.w, vec3u(n2.y, n2.w, n3.y), vec3u(n3.w, n4.y, n4.w), step, start, oct, far);
      ng = vec2u(n1.x, (hits & 0xff000000u) | (n0.w >> 24u)); tg = vec2u(n1.y, hits & 0x00ffffffu);
    } else { tg = ng; ng = vec2u(0u); }
    if (tg.y != 0u && inst == NONE) { // upper hierarchy: enter an instance
      let i = firstLeadingBit(tg.y); tg.y &= ~(1u << i);
      if (ng.y > 0x00ffffffu && sp < STACK) { stack[sp] = ng; sp++; }
      if (tg.y != 0u && sp < STACK) { stack[sp] = tg; sp++; }
      entry = S.at_entries + 4u * (tg.x + i); let e0 = tf(entry); let e1 = tf(entry + 1u); let e2 = tf(entry + 2u); let e3 = table[entry + 3u];
      o = vec3f(dot(e0.xyz, org) + e0.w, dot(e1.xyz, org) + e1.w, dot(e2.xyz, org) + e2.w); d = vec3f(dot(e0.xyz, dir), dot(e1.xyz, dir), dot(e2.xyz, dir));
      inv = safe_inv(d); oct = octant(d); inst = e3.z; base = sp; ng = e3.xy;
      continue;
    }
    while (tg.y != 0u) {
      let i = firstLeadingBit(tg.y); tg.y &= ~(1u << i); let e = tris[tg.x + i]; let first = tg.x - 1u;
      let a = grid(first - (e.x & 127u)) - o; let b = grid(first - ((e.x >> 7u) & 127u)) - o; let c = grid(first - ((e.x >> 14u) & 127u)) - o;
      let u = dot(cross(c, b), d); let v = dot(cross(a, c), d); let w = dot(cross(b, a), d);
      if (min(u, min(v, w)) < 0.0 && max(u, max(v, w)) > 0.0) { continue; }
      let n = cross(b - a, c - a); let q = dot(n, d);
      if (q == 0.0) { continue; }
      let t = dot(n, a) / q;
      if (!(t > 0.0 && t < far)) { continue; }
      ${any ? `if ((e.x & FILTER) == 0u) { return vec3f(0.0); }
      let sum = u + v + w; let at = select(vec2f(0.0), vec2f(v, w) / sum, sum != 0.0);
      if ((e.x & CUT) != 0u) { if (opaque_at(e.y & 0xffffffu, mat_of(e), at)) { return vec3f(0.0); } continue; }
      tr *= pane_between(e, n, entry, dir, at);
      if (max3(tr) < 1e-5) { return vec3f(0.0); }`
    : `if ((e.x & CUT) != 0u) { let sum = u + v + w; if (!opaque_at(e.y & 0xffffffu, mat_of(e), select(vec2f(0.0), vec2f(v, w) / sum, sum != 0.0))) { continue; } }
      far = t; best = Hit(t, ((tg.x + i) << 5u) | i, inst);`}
    }
    if (ng.y <= 0x00ffffffu) {
      if (inst != NONE && sp == base) { inst = NONE; o = org; d = dir; inv = safe_inv(d); oct = octant(d); }
      if (sp == 0u) { break; }
      sp--; ng = stack[sp];
    }
  }
  return ${any ? 'tr' : 'best'};
}`;

export const trace = ({ stack = 32, closest = true, shadow = true } = {}) => /* wgsl */ `
const STACK = ${stack}u;
/// t, triangle (its place << 5 | number within its block), instance (NONE = nothing)
struct Hit { t: f32, tri: u32, inst: u32 }
fn safe_inv(d: vec3f) -> vec3f { return 1.0 / select(d, select(vec3f(-1e-12), vec3f(1e-12), d >= vec3f(0.0)), abs(d) < vec3f(1e-12)); }
fn octant(d: vec3f) -> u32 { return dot(select(vec3u(0u), vec3u(1u, 2u, 4u), d >= vec3f(0.0)), vec3u(1u)); }
fn bytes(w: u32) -> vec4f { return vec4f((vec4u(w) >> vec4u(0u, 8u, 16u, 24u)) & vec4u(255u)); }
/// four children: which bits of the hit mask the ray sets
fn four(kinds: u32, lo: vec3u, hi: vec3u, step: vec3f, org: vec3f, oct: u32, far: f32) -> u32 {
  let near3 = select(hi, lo, step >= vec3f(0.0)); let far3 = select(lo, hi, step >= vec3f(0.0));
  let t0 = max(max(bytes(near3.x) * step.x + org.x, bytes(near3.y) * step.y + org.y), max(bytes(near3.z) * step.z + org.z, vec4f(0.0)));
  let t1 = min(min(bytes(far3.x) * step.x + org.x, bytes(far3.y) * step.y + org.y), min(bytes(far3.z) * step.z + org.z, vec4f(far)));
  let m = (vec4u(kinds) >> vec4u(0u, 8u, 16u, 24u)) & vec4u(255u);
  let at = select(m, m ^ vec4u(oct), (m & vec4u(24u)) == vec4u(24u)) & vec4u(31u);
  let r = select(vec4u(0u), (m >> vec4u(5u)) << at, t0 <= t1 * 1.000001);
  return r.x | r.y | r.z | r.w;
}
/// cut-out pictures (leaves, grids): which texels are solid stands behind the nodes, one bit each, 16 x 8 of them together (masks.js)
fn opaque_at(r: u32, mat: u32, at: vec2f) -> bool {
  let i = S.at_rows + 8u * mat; let test = bitcast<f32>(table[i + 4u].w);
  if (test < 0.0) { // no picture: about half of the cells of a grid on the card are holes
    let h = (r * 0x9E3779B1u) ^ (u32(max(at.x, 0.0) * 6.0) * 0x466f45du) ^ (u32(max(at.y, 0.0) * 6.0) * 0x127409fu);
    return ((h * 0x85EBCA6Bu) >> 31u) == 0u;
  }
  let k = table[i + 7u].w; if (k == 0u) { return true; }
  let q = uvs_of(r); let n = 16u << (k >> 28u); let t = min(vec2u(fract(q.o + q.a * at.x + q.b * at.y) * f32(n)), vec2u(n - 1u)); let b = ((t.y & 7u) << 4u) | (t.x & 15u);
  return ((nodes[S.at_masks + (k & 0xfffffffu) + (t.y >> 3u) * (n >> 4u) + (t.x >> 4u)][b >> 5u] >> (b & 31u)) & 1u) != 0u;
}
${shadow ? `/// what a pane lets through; n = normal of its triangle in object space
fn pane_between(e: vec2u, n: vec3f, entry: u32, dir: vec3f, at: vec2f) -> vec3f {
  let k = normalize(n); let m = normalize(tf(entry).xyz * k.x + tf(entry + 1u).xyz * k.y + tf(entry + 2u).xyz * k.z); let c = -dot(m, dir);
  if ((e.x & BOX) != 0u && c < 0.0) { return vec3f(1.0); } // leaving a glass box: already accounted for on entry
  let g = glass_of(table[S.at_rows + 8u * mat_of(e) + 6u].y); var t = glass_rt(g, abs(c), c > 0.0).t;
  if (g.mark != 0u) {
    let j = find_pane(e.y & 0xffffffu);
    if (j != 0u) { let q = uvs_of(e.y & 0xffffffu); t *= 1.0 - (1.0 - FROST_AHEAD) * glass_marking(g, q.o + q.a * at.x + q.b * at.y, tf(S.at_panes + j - 1u)); }
  }
  return t;
}` : ''}
${closest ? walk({ name: 'closest', any: false }) : ''}
${shadow ? walk({ name: 'transmittance', any: true }) : ''}
`;
