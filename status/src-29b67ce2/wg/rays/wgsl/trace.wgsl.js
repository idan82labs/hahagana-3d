// Nearest hit in the hierarchies that the Rust engine builds (engine/crates/rt-wasm: cells.rs has the bits, trace.rs the same walk on the processor, src/rt/trace.glsl.js the one in WebGL).
// A cell is 32 bytes: a node with four boxes, two triangles or an instance. Everything of a cell lies side by side, so a step costs one read of a cache line.
//   walk({ name, stack, loop: 'if' | 'flat' | 'while' | 'both' | 'all', turns, shared, sort, bare, fixed, half, count, weights, sign })  -> text of `fn name(ro: vec3f, rd: vec3f, tmax: f32, skip: f32) -> Found`; needs `cells` and `F` (Frame: grid, walk); LEAVES has the holes in crowns.
//     half: nodes with half floats. 'cells': the scene has them, two cells each (`wide` in the engine); 'nodes': bench.js has made them from the others, in a buffer of that name · weights: fills Found.wt, otherwise 0 (the light finds them anew) · sign: triangles of the material F.sign are not there for the first `skip` m
//   groundWay(ro, rd, tmax) -> way to the ground (height field, src/rt/ground.js) or -1; needs `height`, `lin`

export const CELLS = /* wgsl */`
const NONE = 0xffffffffu; const GROUND = 0xfffffffeu; const FAR = 1e5;
/// t: way (m) · prim: cell * 2 + triangle, NONE, GROUND · inst: cell of the instance or 0 · wt: weights of corners 2 and 3 · pane: where the ray left the building through a pane, seen from inside
struct Found { t: f32, prim: u32, inst: u32, wt: vec2f, pane: f32 }
/// a ray in the grid of one hierarchy: inv for boxes; u, v across and w along (in t) for triangles
struct Local { o: vec3f, inv: vec3f, u: vec3f, v: vec3f, w: vec3f }
fn local(o: vec3f, d: vec3f) -> Local {
  let l = length(d); let n = d / l; let s = select(1.0, -1.0, n.z < 0.0); let a = -1.0 / (s + n.z); let b = n.x * n.y * a; let e = select(vec3f(1e-7 * l), vec3f(-1e-7 * l), d < vec3f(0.0));
  return Local(o, 1.0 / select(d, e, abs(d) < abs(e)), vec3f(1.0 + s * n.x * n.x * a, s * b, -s * n.x), vec3f(b, s + n.y * n.y * a, -n.y), n / l);
}
/// the same ray with less to keep while it walks: the axes across it are made anew at every leaf, its direction comes from w
struct Bare { o: vec3f, inv: vec3f, w: vec3f }
struct Across { u: vec3f, v: vec3f }
fn bare(o: vec3f, d: vec3f) -> Bare { let l = length(d); let e = select(vec3f(1e-7 * l), vec3f(-1e-7 * l), d < vec3f(0.0)); return Bare(o, 1.0 / select(d, e, abs(d) < abs(e)), d / (l * l)); }
fn across(w: vec3f) -> Across { let n = normalize(w); let s = select(1.0, -1.0, n.z < 0.0); let a = -1.0 / (s + n.z); let b = n.x * n.y * a; return Across(vec3f(1.0 + s * n.x * n.x * a, s * b, -s * n.x), vec3f(b, s + n.y * n.y * a, -n.y)); }
/// distance in 9 bits, rounded down: 16 octaves from 1/64 m to 1 km. On top of a stack entry it makes sorting and culling plain integer work
fn coarse(t: f32) -> u32 { return min((bitcast<u32>(max(t, 0.015625)) - 0x3c800000u) >> 18u, 511u); }
fn coarse4(t: vec4f) -> vec4u { return min((bitcast<vec4u>(max(t, vec4f(0.015625))) - vec4u(0x3c800000u)) >> vec4u(18u), vec4u(511u)); }
/// planes of four boxes from half floats
fn four(v: vec2u) -> vec4f { return vec4f(unpack2x16float(v.x), unpack2x16float(v.y)); }
fn min3(v: vec3f) -> f32 { return min(v.x, min(v.y, v.z)); }
fn max3(v: vec3f) -> f32 { return max(v.x, max(v.y, v.z)); }
fn pcg3(q: vec3u) -> vec3u { var v = q * 1664525u + 1013904223u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; v ^= v >> vec3u(16u); v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; return v; }
`;

/** leaves: a lattice that is bent, so that it has no straight edge, in cells as large as a leaf (m), farther away larger ones */
export const LEAVES = /* wgsl */`
fn leafAt(q: vec3f) -> vec3f { return q + 0.021 + 0.021 * sin(q.yzx * vec3f(61.0, 53.0, 67.0) + q.zxy * 37.0); }
fn leafSize(s: f32) -> f32 { return select(select(0.14, 0.07, s < 60.0), 0.035, s < 20.0); }
/// holes in the coarse crowns, fixed to the plant. g: place in the grid, k: units per metre, s: way of the ray (m)
fn hole(g: vec3f, k: f32, s: f32) -> bool { let q = leafAt(g / k); let big = pcg3(vec3u(q / 0.42)).x >> 24u; let leaf = pcg3(vec3u(q / leafSize(s)) + 77u).x >> 24u; return leaf < 50u + (big >> 1u); }
`;

export const GROUND_WAY = /* wgsl */`
fn heightAt(q: vec2f) -> f32 { return textureSampleLevel(height, lin, q * F.groundXf.xy + F.groundXf.zw, 0.0).r; }
fn groundWay(ro: vec3f, rd: vec3f, tmax: f32) -> f32 {
  if (F.groundPar.w < 0.5) { // the picture is still being made: a plain at the level of the street, as far as the picture will reach. Without it a ray that goes down finds the horizon of the sky, at dusk an orange sea
    let s = (-0.9 - ro.y) / min(rd.y, -1e-4); let q = abs((ro.xz + rd.xz * s) * F.groundXf.xy + F.groundXf.zw - 0.5); return select(s, -1.0, rd.y > -1e-4 || ro.y < -0.9 || s > tmax || max(q.x, q.y) > 0.5); }
  let y = (vec2f(F.groundPar.y + 0.1, F.groundPar.x - 0.1) - ro.y) / select(rd.y, -1e-5, abs(rd.y) < 1e-5); var a = max(min(y.x, y.y), 0.0); var b = min(max(y.x, y.y), tmax); if (a >= b) { return -1.0; }
  let inv = 1.0 / select(rd.xz, vec2f(1e-9), rd.xz == vec2f(0.0)); let l = (-F.groundXf.zw / F.groundXf.xy - ro.xz) * inv; let h = ((1.0 - F.groundXf.zw) / F.groundXf.xy - ro.xz) * inv; let n = min(l, h); let f = max(l, h);
  a = max(a, max(n.x, n.y)); b = min(b, min(f.x, f.y)); if (a >= b) { return -1.0; }
  // even steps between the highest and the lowest point, then the crossing by two secant steps
  let dt = (b - a) / 7.0; var s = a; var over = ro.y + rd.y * s - heightAt(ro.xz + rd.xz * s); if (over < 0.0) { return select(-1.0, a, a > 0.0); } var last = over;
  for (var i = 0; i < 7; i++) {
    s += dt; last = over; over = ro.y + rd.y * s - heightAt(ro.xz + rd.xz * s);
    if (over < 0.0) { var s0 = s - dt; var s1 = s; for (var k = 0; k < 2; k++) { s = mix(s0, s1, last / max(last - over, 1e-6)); let e = ro.y + rd.y * s - heightAt(ro.xz + rd.xz * s); if (e < 0.0) { s1 = s; over = e; } else { s0 = s; last = e; } } return mix(s0, s1, last / max(last - over, 1e-6)); }
  }
  return -1.0;
}
`;

/** entries of four children in order, NONE last: the nearest is the next step, the others wait on the stack. sort false: the others as they come */
const SORTED = sort => /* wgsl */`e = vec4u(min(e.xz, e.yw), max(e.xz, e.yw)); ${sort ? 'e = vec4u(min(e.xz, e.yw), max(e.xz, e.yw)); let mid = vec2u(min(e.y, e.z), max(e.y, e.z));' : 'e = vec4u(min(e.x, e.y), max(e.x, e.y), e.zw); let mid = e.yz;'}
      if (e.w != NONE && sp < STACK) { STORE(e.w); sp++; }
      if (mid.y != NONE && sp < STACK) { STORE(mid.y); sp++; }
      if (mid.x != NONE && sp < STACK) { STORE(mid.x); sp++; }
      at = select(0u, e.x, e.x != NONE);`;
const NODE = sort => /* wgsl */`
      let back = r.inv < vec3f(0.0); let lo = vec3u(A.x, A.z, B.x); let hi = vec3u(A.y, A.w, B.y);
      let org = vec3f((lo >> vec3u(24u)) | ((hi >> vec3u(24u)) << vec3u(8u))); let k = vec3f(vec3u(1u) << (vec3u(B.w >> 20u, B.w >> 24u, B.w >> 28u) & vec3u(15u))) * r.inv; let b = (org - r.o) * r.inv;
      let n = select(lo, hi, back); let f = select(hi, lo, back); const S = vec4u(0u, 6u, 12u, 18u);
      let tn = max(max(vec4f((vec4u(n.x) >> S) & vec4u(63u)) * k.x + b.x, vec4f((vec4u(n.y) >> S) & vec4u(63u)) * k.y + b.y), max(vec4f((vec4u(n.z) >> S) & vec4u(63u)) * k.z + b.z, vec4f(0.0)));
      let tf = min(min(vec4f((vec4u(f.x) >> S) & vec4u(63u)) * k.x + b.x, vec4f((vec4u(f.y) >> S) & vec4u(63u)) * k.y + b.y), min(vec4f((vec4u(f.z) >> S) & vec4u(63u)) * k.z + b.z, vec4f(best)));
      let m = (vec4u(B.z) >> vec4u(0u, 8u, 16u, 24u)) & vec4u(255u);
      var e = select((coarse4(tn) << vec4u(23u)) | ((m >> vec4u(5u)) << vec4u(20u)) | (vec4u(B.w & 0xfffffu) + (m & vec4u(31u))), vec4u(NONE), tn > tf);
      ${SORTED(sort)}`;

/** A node of 64 bytes: the planes as half floats around an origin, near and far ones side by side, so that nothing has to be taken apart: on Apple's cards shifts and conversions cost four times as much as a multiplication, and a half float none.
 *  x y z: planes of four boxes at the lower ends, then at the upper ones · w: origin (3 half floats); two words with kind (bits 20 to 22, 25 to 27) and offset (0 to 4, 5 to 9) of two children each, and the 20 bits of the place where the children begin in between (10 to 19) */
const WIDE = (sort, cell) => /* wgsl */`
      let X = ${cell(0)}; let Y = ${cell(1)}; let Z = ${cell(2)}; let W = ${cell(3)};
      let back = r.inv < vec3f(0.0); let b = (vec3f(unpack2x16float(W.x), unpack2x16float(W.y).x) - r.o) * r.inv; let k = r.inv;
      let tn = max(max(four(select(X.xy, X.zw, back.x)) * k.x + b.x, four(select(Y.xy, Y.zw, back.y)) * k.y + b.y), max(four(select(Z.xy, Z.zw, back.z)) * k.z + b.z, vec4f(0.0)));
      let tf = min(min(four(select(X.zw, X.xy, back.x)) * k.x + b.x, four(select(Y.zw, Y.xy, back.y)) * k.y + b.y), min(four(select(Z.zw, Z.xy, back.z)) * k.z + b.z, vec4f(best)));
      let first = ((W.z >> 10u) & 1023u) | (W.w & 0xffc00u); let m = vec4u(W.z, W.z >> 5u, W.w, W.w >> 5u) & vec4u(0x70001fu);
      var e = select((((bitcast<vec4u>(max(tn, vec4f(0.015625))) - vec4u(0x3c800000u)) << vec4u(5u)) & vec4u(0xff800000u)) | (m + first), vec4u(NONE), tn > tf); // coarse() without its upper end: no ray goes that far
      ${SORTED(sort)}`;

// two triangles a b c, a c e: signed areas as seen along the ray
const PAIR = ({ bare, sign, weights }) => /* wgsl */`${bare ? '\n      let q_ = across(r.w); let u_ = q_.u; let v_ = q_.v;' : '\n      let u_ = r.u; let v_ = r.v;'}
      let X = vec4f(A & vec4u(0xfffffu)) * 0.0625 - r.o.x; let Y = vec4f(B & vec4u(0xfffffu)) * 0.0625 - r.o.y; let Z = vec4f((A >> vec4u(20u)) | ((B >> vec4u(8u)) & vec4u(0xff000u))) * 0.0625 - r.o.z;
      let U_ = X * u_.x + Y * u_.y + Z * u_.z; let V_ = X * v_.x + Y * v_.y + Z * v_.z; let W_ = X * r.w.x + Y * r.w.y + Z * r.w.z;
      let E = V_ * U_.yzwx - U_ * V_.yzwx; let ca = V_.z * U_.x - U_.z * V_.x; // ab bc ce ea
      let p = vec3f(E.y, ca, E.x); let q = vec3f(E.zw, -ca); let raw = vec2f(p.x + p.y + p.z, q.x + q.y + q.z); let fl = B.z >> 28u; // flags: 2 two-sided, 4 leaves, 8 glass
      let sg = select(vec2f(1.0), select(vec2f(1.0), vec2f(-1.0), raw < vec2f(0.0)), (fl & 2u) != 0u); let low = vec2f(min3(p * sg.x), min3(q * sg.y)); let t = vec2f(dot(p, W_.xyz), dot(q, W_.xzw)) / raw; let det = raw * sg;
      let ok = (det > vec2f(0.0)) & (low >= -1e-6 * det) & (t > vec2f(0.0)) & (t < vec2f(best));
      if ((fl & 8u) != 0u) { // panes are met from outside only; from inside the ray goes on, and the light behind them gets their tint
        if (raw.x < 0.0 && t.x > 0.0 && max3(p) <= 0.0) { pane = min(pane, t.x); }
        if (raw.y < 0.0 && t.y > 0.0 && max3(q) <= 0.0) { pane = min(pane, t.y); } }
      if (ok.x || ok.y) {
        let two = ok.y && !(ok.x && t.x <= t.y); let s = select(t.x, t.y, two);
        ${sign ? 'let k_ = B >> vec4u(28u); let m_ = k_.x | (k_.y << 4u) | (k_.z << 8u) | (k_.w << 12u); ' : ''}if (((fl & 4u) == 0u || !hole(r.o + ${bare ? 'r.w * (s / dot(r.w, r.w))' : 'd * s'}, 1.0 / length(r.w), s))${sign ? ' && !(s < skip && ((m_ & 511u) | ((m_ >> 15u) << 9u)) == F.sign)' : ''}) { best = s; prim = (at & 0xfffffu) * 2u + select(0u, 1u, two); inst = now;${weights ? ' wt = select(p.yz * sg.x / det.x, q.yz * sg.y / det.y, two);' : ''} }
      }`;

const ENTER = bare => /* wgsl */`
      let a = bitcast<vec4f>(A); let y = bitcast<vec2f>(B.xy);
      ${bare ? 'let ' : ''}o = vec3f(a.x * ro.x + a.y * ro.z + a.z, y.x * ro.y + y.y, a.x * ro.z - a.y * ro.x + a.w); ${bare ? 'let ' : ''}d = vec3f(a.x * rd.x + a.y * rd.z, y.x * rd.y, a.x * rd.z - a.y * rd.x);
      now = at & 0xfffffu; level = sp; at = B.z; r = ${bare ? 'bare' : 'local'}(o, d);`;

const WORLD = bare => (bare ? 'r = bare((ro - G.xyz) * G.w, rd * G.w);' : 'o = (ro - G.xyz) * G.w; d = rd * G.w; r = local(o, d);');
/** the next entry that does not lie behind the hit; below "level" the entries belong to the world again */
const POP = bare => /* wgsl */`
      loop { if (sp == level) { level = OUT; now = 0u; ${WORLD(bare)} } if (sp == 0u) { break; } sp--; let e = LOAD; if ((e >> 23u) <= coarse(best)) { at = e; break; } }`;
/** the same without a loop: one entry, and at = 0 if it lies behind the hit. Ends the walk when nothing is left */
const NEXT = bare => /* wgsl */`if (at == 0u) { if (sp == level) { level = OUT; now = 0u; ${WORLD(bare)} } if (sp == 0u) { break; } sp--; let e = LOAD; at = select(0u, e, (e >> 23u) <= coarse(best)); }`;
/** where a ray begins. fixed: the world that stands comes first, then what is placed in it and moves */
const START = fixed => { const [a, b] = fixed ? ['F.walk.x', 'F.walk.y'] : ['F.walk.y', 'F.walk.x']; return `at = ${a}; if (at == 0u) { at = ${b}; } else if (${b} != 0u) { STORE(${b}); sp = 1u; }`; };

/** stack entries: the index is masked where the size is a power of two, then the compilers leave out their own check. shared: the stack lies in the memory of the group (needs `lane`, the number of the ray in it), otherwise every ray has its own */
function own(text, stack, shared) { const i = Number.isInteger(Math.log2(stack)) ? `(sp & ${stack - 1}u)` : 'sp', at = shared ? `stacks[lane * ${stack}u + ${i}]` : `stack[${i}]`; return text.replace(/STORE\((.*?)\);/g, `${at} = $1;`).replace(/LOAD/g, at).replace(/STACK/g, `${stack}u`); }
const CELL = 'let c = 2u * (at & 0xfffffu); let A = cells[c]; let B = cells[c + 1u];';
/** a node with its reading; in `nodes` every cell has 64 bytes */
const node = o => (o.half ? WIDE(o.sort, k => `${o.half === 'nodes' ? 'nodes[4u' : 'cells[2u'} * (at & 0xfffffu)${k ? ` + ${k}u` : ''}]`) : `${CELL}${NODE(o.sort)}`) + ` i++; ${o.tick('x')}`, enter = o => `${ENTER(o.bare)} i++; ${o.tick('z')}`, pair = o => `${PAIR(o)} i++; ${o.tick('y')}`;
/** 'while': all rays go down until each of them has triangles in front of it (or is done), then the triangles of the whole leaf */
const phases = o => /* wgsl */`
    while (((at >> 20u) & 7u) > 5u && i < F.walk.z) {
      if (((at >> 20u) & 7u) == 7u) { ${node(o)} } else { ${CELL} ${enter(o)} }
      if (at == 0u) { ${POP(o.bare)} }
    }
    while (((at >> 20u) & 7u) - 1u < 5u) {
      ${CELL} ${pair(o)}
      if (((at >> 20u) & 7u) == 1u) { at = 0u; ${POP(o.bare)} break; } at -= 0xfffffu;
    }`;
/** 'if': every ray does one step of its own kind per turn */
const step = o => /* wgsl */`
    let kind = (at >> 20u) & 7u; if (kind == 7u) { ${node(o)} } else { ${CELL} if (kind == 6u) { ${enter(o)} } else { ${pair(o)} at = select(0u, at - 0xfffffu, kind > 1u); } }`;
const single = o => `${step(o)}
    if (at == 0u) { ${POP(o.bare)} }`;
/** 'flat': no loop inside the loop, a turn takes one entry from the stack at most */
const flat = o => /* wgsl */`
    ${NEXT(o.bare)}
    if (at != 0u) { ${step(o)} }`;
/** a node, and if there are triangles behind it, these in the same turn */
const two = o => /* wgsl */`
    if (((at >> 20u) & 7u) == 7u) { ${node(o)} }
    let kind = (at >> 20u) & 7u; if (kind != 0u && kind != 7u) { ${CELL} if (kind == 6u) { ${enter(o)} } else { ${pair(o)} at = select(0u, at - 0xfffffu, kind > 1u); } }`;
/** 'both' looks for the next entry in a loop, 'all' takes one per turn: an entry, a node, triangles */
const both = o => `${two(o)}
    if (at == 0u) { ${POP(o.bare)} }`, all = o => `
    ${NEXT(o.bare)}${two(o)}`;
const TURN = { while: phases, if: single, both, flat, all }, OPEN = { flat: true, all: true };
/** turns: how often the text of a turn is written into the loop. WebKit counts the turns of every loop in slow memory */
const often = (text, turns) => (turns > 1 ? `{${text}\n    }${` if (at != 0u) {${text}\n    }`.repeat(turns - 1)}` : text);
export function walk({ name = 'walk', stack = 32, loop = 'if', count = false, shared = 0, sort = true, bare = false, fixed = false, turns = 1, sign = false, half = false, weights = false } = {}) {
  const o = { sort, bare, sign, half, weights, tick: k => (count ? `counts.${k}++;` : '') };
  return own(/* wgsl */`${shared ? `var<workgroup> stacks: array<u32, ${stack * shared}>;` : ''}
fn ${name}(ro: vec3f, rd: vec3f, tmax: f32, skip: f32${shared ? ', lane: u32' : ''}${count ? ', tally: ptr<function, vec4u>' : ''}) -> Found {
  ${shared ? '' : `var stack: array<u32, ${stack}>;`} var sp = 0u; let G = F.grid; const OUT = 0xffffu; ${count ? 'var counts = vec4u(0u);' : ''}
  var best = tmax; var prim = NONE; var inst = 0u;${weights ? ' var wt = vec2f(0.0);' : ''} var pane = FAR; var at = 0u; ${START(fixed)}
  var now = 0u; var level = OUT; ${bare ? 'var r = bare((ro - G.xyz) * G.w, rd * G.w);' : 'var o = (ro - G.xyz) * G.w; var d = rd * G.w; var r = local(o, d);'} var i = 0u;
  while (${OPEN[loop] ? '' : 'at != 0u && '}i < F.walk.z) {${often(TURN[loop](o), OPEN[loop] ? 1 : turns)}
  }
  ${count ? '*tally = counts;' : ''}
  return Found(best, prim, inst, ${weights ? 'wt' : 'vec2f(0.0)'}, pane);
}`, stack, shared);
}
/** The same walk in a loop over all rays: whoever is done takes the next ray of the list while the others of its group go on. Text of a whole entry point; begin: `ro`, `rd`, tmax (and skip) from the number `ray`, end: what to do with the hit, total: how many rays there are */
export function persistent({ stack = 32, sort = true, wg = 64, turn = 'if', bare = false, fixed = false, sign = false, half = false, begin, end, total }) {
  return own(/* wgsl */`
@compute @workgroup_size(${wg}) fn main() {
  var stack: array<u32, ${stack}>; var sp = 0u; let G = F.grid; const OUT = 0xffffu; var skip = 0.0; var ro: vec3f; var rd: vec3f; var g = -1.0; let total = ${total};
  var best = 0.0; var prim = NONE; var inst = 0u; const wt = vec2f(0.0); var pane = FAR; var at = 0u; var now = 0u; var level = OUT; ${bare ? 'var r: Bare;' : 'var o: vec3f; var d: vec3f; var r: Local;'} var i = 0u; var ray = NONE; var place = 0u;
  loop {
    if (at == 0u || i >= F.walk.z) {
      if (ray != NONE) { ${end} } ray = atomicAdd(&next, 1u); if (ray >= total) { break; }
      ${begin} prim = NONE; inst = 0u; pane = FAR; at = 0u; sp = 0u; now = 0u; level = OUT; i = 0u; ${WORLD(bare)} ${START(fixed)}
    }${TURN[turn]({ sort, bare, sign, half, weights: false, tick: () => '' })}
  }
}`, stack, 0);
}
