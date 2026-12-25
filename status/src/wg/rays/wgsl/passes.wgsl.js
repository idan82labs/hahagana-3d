// The passes of a frame: collect (which pixels mirror) -> trace (only the hierarchy) -> shade (only light). Split because the walk wants few registers and the light many.
//   mirror  picture of the main pass, full size: xy mirrored direction (mirrorCode), z roughness + 2 * kind, a weight (0: no ray)
//   list    one u32 per ray: pixel of the small picture x | y << 12, which of its four big pixels << 24. Tile after tile, so that the rays of a group run side by side
//   hits    way (float), cell * 2 + triangle (NONE, GROUND), cell of the instance | 1 << 31 if the ray has left the building through a pane, weights of the corners 2 x 16 bits
//   guide   per small pixel, 0 = no ray: direction 2 x 8 bits, distance of the surface 10 bits (77 steps per doubling), roughness 4 bits, which big pixel 2 bits: for the blur and the resolve pass
//   image   per small pixel: radiance (kilonits), way of the ray (m)
import { CELLS, LEAVES, GROUND_WAY, walk, persistent } from './trace.wgsl.js'; import { FRAME_WGSL, TEXTURES } from './frame.wgsl.js'; import { LIGHT, SURFACE } from './shade.wgsl.js';

/** a direction as 2 x 16 bits in the bit patterns of two half floats: as numbers they would have steps of half a milliradian, which is a big pixel. 61440 steps: all patterns but the tiny numbers, which some cards round to 0. mirrorOut() in resolve.glsl.js writes them */
export const DIRECTION = /* wgsl */`
fn fromOct(e: vec2f) -> vec3f { let z = 1.0 - abs(e.x) - abs(e.y); let t = max(-z, 0.0); return normalize(vec3f(e + select(vec2f(t), vec2f(-t), e >= vec2f(0.0)), z)); }
fn toOct(n: vec3f) -> vec2f { let e = n.xy / (abs(n.x) + abs(n.y) + abs(n.z)); return select((1.0 - abs(e.yx)) * select(vec2f(-1.0), vec2f(1.0), e >= vec2f(0.0)), e, n.z >= 0.0); }
fn codeOf(v: vec2f) -> vec2f { let b = pack2x16float(v); let i = vec2u(b & 0xffffu, b >> 16u); return (vec2f((i & vec2u(0x7fffu)) - 1024u + (i >> vec2u(15u)) * 30720u) + 0.5) / 30720.0 - 1.0; }
`;
const G = '@group(0) @binding', NAMES = { uniform: '<uniform> F: Frame', cells: '<storage, read> cells: array<vec4u>', attr: '<storage, read> attr: array<vec4u>', hitsOut: '<storage, read_write> hits: array<vec4u>', hits: '<storage, read> hits: array<vec4u>', listOut: '<storage, read_write> list: array<u32>', list: '<storage, read> list: array<u32>', argsOut: '<storage, read_write> args: Args', args: '<storage, read> args: vec4u', rays: '<storage, read> rays: array<vec4f>', next: '<storage, read_write> next: atomic<u32>', result: '<storage, read_write> result: array<vec4f>',
  lin: ' lin: sampler', rep: ' rep: sampler', wide: ' wide: sampler', near: ' near: sampler', cmp: ' cmp: sampler_comparison', height: ' height: texture_2d<f32>', mirror: ' mirror: texture_2d<f32>', depth: ' depth: texture_depth_2d', guideOut: ' guide: texture_storage_2d<r32uint, write>', image: ' image: texture_storage_2d<rgba16float, write>', ...Object.fromEntries(TEXTURES.map(([n, t]) => [n, ` ${n}: ${t}`])) };
/** declarations in the order of the list; the list itself, without the ending that only tells how a buffer is used, is what index.js binds */
const declare = names => names.map((n, i) => `${G}(${i}) var${NAMES[n]};\n`).join(''), plain = names => names.map(n => n.replace(/Out$/, ''));
/** where the rays come from: 'mirror' the picture of the main pass, 'list' a buffer of two vec4f per ray (tests) */
const RAYS = {
  list: { names: ['rays'], code: /* wgsl */`
struct Ray { o: vec3f, d: vec3f, rough: f32 }
fn rayOf(i: u32) -> Ray { let a = rays[2u * i]; return Ray(a.xyz, rays[2u * i + 1u].xyz, a.w); }
fn rayCount() -> u32 { return arrayLength(&rays) / 2u; }
` },
  mirror: { names: ['list', 'args', 'mirror', 'depth'], code: `${DIRECTION}${/* wgsl */`
struct Ray { o: vec3f, d: vec3f, rough: f32 }
fn rayOf(i: u32) -> Ray { // the depth buffer knows a surface to a fraction of a pixel, the hierarchy to less than a millimetre: a ray starts a little above it, along the normal, which lies in the middle between eye and mirror image
  let e = list[i]; let p = min(2u * vec2u(e & 0xfffu, (e >> 12u) & 0xfffu) + vec2u((e >> 24u) & 1u, (e >> 25u) & 1u), F.size.xy - 1u); let m = textureLoad(mirror, p, 0); let z = textureLoad(depth, p, 0);
  let q = F.inv * vec4f((vec2f(p) + 0.5) / vec2f(F.size.xy) * 2.0 - 1.0, z * F.depth.x + F.depth.y, 1.0); let at = q.xyz / q.w; let v = F.cam - at; let l = length(v); let d = fromOct(codeOf(m.xy)); let n = v / l + d;
  return Ray(at + n * ((0.003 + 0.4 * F.angle * l) / max(length(n), 1e-3)), d, fract(m.z * 0.5) * 2.0);
}
fn rayCount() -> u32 { return args.w; }
`}` },
};
/** { code, bindings: names in the order of their numbers } */
const kernel = (names, code) => ({ bindings: plain(names), code: `${CELLS}${FRAME_WGSL}${declare(names)}${code}` });

export const collectKernel = () => kernel(['uniform', 'mirror', 'depth', 'listOut', 'argsOut', 'guideOut', 'near'], /* wgsl */`${DIRECTION}
struct Args { groups: atomic<u32>, y: u32, z: u32, rays: atomic<u32> }
var<workgroup> some: array<atomic<u32>, 2>; var<workgroup> first: u32;
@compute @workgroup_size(8, 8) fn main(@builtin(workgroup_id) tile: vec3u, @builtin(local_invocation_id) cell: vec3u, @builtin(local_invocation_index) lane: u32) {
  let h = tile.xy * 8u + cell.xy; var item = NONE; var mark = 0u;
  if (all(h < F.size.zw)) {
    let a = textureGather(3, mirror, near, vec2f(2u * h + 1u) / vec2f(F.size.xy)).wzxy; let most = max(max(a.x, a.y), max(a.z, a.w)); // the four big pixels: each in its turn, but if it mirrors little the one that mirrors most, so that nothing thin is lost
    if (most > 0.0) {
      var k = (0x9cu >> ((F.walk.w & 3u) * 2u)) & 3u; if (a[k] < 0.5 * most) { k = select(select(select(3u, 2u, a.z == most), 1u, a.y == most), 0u, a.x == most); } let p = min(2u * h + vec2u(k & 1u, k >> 1u), F.size.xy - 1u);
      let m = textureLoad(mirror, p, 0); let far = 1.0 / max(textureLoad(depth, p, 0) * F.depth.z + F.depth.w, 1e-6); let e = vec2u(clamp(codeOf(m.xy) * 127.5 + 128.0, vec2f(0.0), vec2f(255.0)));
      item = h.x | (h.y << 12u) | (k << 24u); mark = e.x | (e.y << 8u) | (u32(clamp(log2(far * 10.0) * 77.0, 0.0, 1022.0) + 1.0) << 16u) | (u32(clamp(fract(m.z * 0.5) * 30.0, 0.0, 15.0)) << 26u) | (k << 30u); atomicOr(&some[lane >> 5u], 1u << (lane & 31u)); }
    textureStore(guide, h, vec4u(mark, 0u, 0u, 0u));
  }
  workgroupBarrier();
  if (lane == 0u) { let n = countOneBits(atomicLoad(&some[0])) + countOneBits(atomicLoad(&some[1])); if (n > 0u) { let k = atomicAdd(&args.rays, n); first = k; atomicMax(&args.groups, (k + n + 63u) / 64u); } }
  workgroupBarrier();
  if (item != NONE) { let below = countOneBits(atomicLoad(&some[lane >> 5u]) & ((1u << (lane & 31u)) - 1u)); let k = first + below + select(0u, countOneBits(atomicLoad(&some[0])), lane > 31u); if (k < arrayLength(&list)) { list[k] = item; } }
}`);

/** loop: 'persist' = rays are taken one by one from the counter `next` (as many groups as the card can hold are started), otherwise every group does its part of the list */
export function traceKernel({ source = 'mirror', wg = 64, ...how } = {}) {
  const s = RAYS[source], shared = how.shared ? wg : 0, store = i => `hits[${i}] = vec4u(bitcast<u32>(select(f.t, FAR, f.prim == NONE)), f.prim, f.inst | select(0u, 0x80000000u, f.pane < f.t), pack2x16unorm(f.wt));`;
  if (how.loop === 'persist') return kernel(['uniform', 'cells', 'hitsOut', 'height', 'lin', ...s.names, 'next'], `${LEAVES}${s.code}${GROUND_WAY}${persistent({ ...how, wg, begin: 'let q = rayOf(ray); ro = q.o; rd = q.d; g = groundWay(ro, rd, 900.0); best = select(900.0, g, g >= 0.0);', end: `var f = Found(best, prim, inst, wt, pane); if (f.prim == NONE && g >= 0.0) { f.prim = GROUND; } ${store('ray')}` })}`);
  return kernel(['uniform', 'cells', 'hitsOut', 'height', 'lin', ...s.names], `${LEAVES}${s.code}${GROUND_WAY}${walk({ ...how, shared })}
@compute @workgroup_size(${wg}) fn main(@builtin(workgroup_id) group: vec3u, @builtin(local_invocation_index) lane: u32) {
  let i = group.x * ${wg}u + lane; if (i >= min(rayCount(), arrayLength(&hits))) { return; } let r = rayOf(i); let g = groundWay(r.o, r.d, 900.0);
  var f = walk(r.o, r.d, select(900.0, g, g >= 0.0), 0.0${shared ? ', lane' : ''}); if (f.prim == NONE && g >= 0.0) { f.prim = GROUND; }
  ${store('i')}
}`);
}
export function shadeKernel({ source = 'mirror', wg = 64 } = {}) {
  const s = RAYS[source], list = source === 'list'; return kernel(['uniform', 'cells', 'attr', 'hits', list ? 'result' : 'image', 'lin', 'rep', 'wide', 'cmp', ...TEXTURES.map(t => t[0]), ...s.names], `${LEAVES}${s.code}${LIGHT}${SURFACE}
@compute @workgroup_size(${wg}) fn main(@builtin(workgroup_id) group: vec3u, @builtin(local_invocation_index) lane: u32) {
  let i = group.x * ${wg}u + lane; if (i >= min(rayCount(), arrayLength(&hits))) { return; } let r = rayOf(i); let q = hits[i]; let f = Found(bitcast<f32>(q.x), q.y, q.z & 0xfffffu, unpack2x16unorm(q.w), 0.0); var L: vec3f;
  if (f.prim == NONE) { L = skyHD(r.d); } else { L = shade(surface(f, r.o, r.d), r.o, r.d); } if ((q.z >> 31u) != 0u) { L *= paneTint(r.o.y); }
  ${list ? 'result[i] = vec4f(L, f.t);' : 'let e = list[i]; textureStore(image, vec2u(e & 0xfffu, (e >> 12u) & 0xfffu), vec4f(min(L, vec3f(60000.0)), min(f.t, 60000.0)));'}
}`);
}
