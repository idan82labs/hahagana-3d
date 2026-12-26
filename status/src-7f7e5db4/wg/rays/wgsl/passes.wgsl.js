// The passes of a frame: collect (which pixels mirror) -> trace (only the hierarchy) -> shade (only light) -> soft, blur (rough surfaces) -> settle (average over time). Trace and shade are two because the walk wants few registers and the light many.
//   mirror  from the main pass, full size, two words per pixel, 0 0 = mirrors nothing (../README.md). x: octahedron of the mirrored direction 2 x 13 bits, root of the weight 6 bits. y: way along the axis of view (float without its last 8 bits), roughness 5 bits, kind 3 bits
//   list    one word per ray: small pixel x | y << 12, which of its big pixels << 24, bit 26 if it begins in a room. Tile after tile, so that the rays of a group run side by side
//   px      two words per small pixel. First the hit: cell * 2 + triangle (NONE, GROUND) and cell of the instance (for the ground: the way), bit 31 if the ray has left the building through a pane. Then the light: rgb9e5 and way (half float) with the bits OWN, TRACED …
//   image   rgb = mirrored radiance (kilonits), a = way along the axis of view of the surface it belongs to, in the middle of the small pixel, 0 = nothing here; its last three bits count the frames in the average
import { CELLS, LEAVES, GROUND_WAY, walk, persistent } from './trace.wgsl.js'; import { FRAME_WGSL, TEXTURES } from './frame.wgsl.js'; import { LIGHT, SURFACE } from './shade.wgsl.js'; import { GLASS_LINE } from '../../../render/glsl/uber_light.glsl.js';

const G = '@group(0) @binding', NAMES = { uniform: '<uniform> F: Frame', cells: '<storage, read> cells: array<vec4u>', nodes: '<storage, read> nodes: array<vec4u>', attr: '<storage, read> attr: array<vec4u>', px: '<storage, read_write> px: array<vec2u>', pxIn: '<storage, read> px: array<vec2u>', listOut: '<storage, read_write> list: array<u32>', list: '<storage, read> list: array<u32>', tilesOut: '<storage, read_write> tiles: array<u32>', tiles: '<storage, read> tiles: array<u32>', argsOut: '<storage, read_write> args: Args', args: '<storage, read> args: array<vec4u>',
  rays: '<storage, read> rays: array<vec4f>', hitsOut: '<storage, read_write> hits: array<vec4u>', hits: '<storage, read> hits: array<vec4u>', next: '<storage, read_write> next: atomic<u32>', result: '<storage, read_write> result: array<vec4f>',
  lin: ' lin: sampler', near: ' near: sampler', rep: ' rep: sampler', wide: ' wide: sampler', cmp: ' cmp: sampler_comparison', height: ' height: texture_2d<f32>', mirror: ' mirror: texture_2d<u32>', mirrorOut: ' mirror: texture_storage_2d<rg32uint, write>', image: ' image: texture_storage_2d<rgba16float, write>', last: ' last: texture_2d<f32>', soft: ' soft: texture_2d<f32>', softOne: ' softOne: texture_2d<f32>', ...Object.fromEntries([0, 1, 2, 3, 4, 5, 6].map(k => ['soft' + k, ` soft${k}: texture_storage_2d<rgba16float, write>`])), ...Object.fromEntries(TEXTURES.map(([n, t]) => [n, ` ${n}: ${t}`])) };
/** declarations in the order of the list; the list itself, without the ending that only tells how a buffer is used, is what index.js binds */
const declare = names => names.map((n, i) => `${G}(${i}) var${NAMES[n]};\n`).join(''), plain = names => names.map(n => n.replace(/(Out|In)$/, ''));
/** { code, bindings: names in the order of their numbers, kinds: what they are, for the layout } */
export const kernel = (names, code, small = null) => ({ bindings: plain(names), kinds: names.map(n => NAMES[n]), code: `${small === null ? '' : HALF(small)}${CELLS}${FRAME_WGSL}${declare(names)}${code}` });
/** Half floats where the card has them (`small`): for radiance in units of the exposure, weights and colours. Places, directions and ways never */
const HALF = on => (on ? 'enable f16;\nalias half = f16; alias half3 = vec3<f16>; alias half4 = vec4<f16>;\n' : 'alias half = f32; alias half3 = vec3f; alias half4 = vec4f;\n') + /* wgsl */`
fn top(c: half3) -> half { return max(c.x, max(c.y, c.z)); }
fn press(c: half3) -> half3 { return c / (1.0 + top(c)); }
fn unpress(c: half3) -> half3 { return c / max(1.0 - top(c), 0.002); }
fn luma(c: half3) -> half { return dot(c, half3(0.2126, 0.7152, 0.0722)); }
/// radiance (kilonits) times the exposure: 1 is about white, whatever the hour. The disc of the sun is cut at 4000, so that 16 of them can be added up
fn exposed(c: vec3f) -> half3 { return half3(min(c * F.gain, vec3f(4000.0))); }
`;


/** places, directions, the words of `mirror` and `px` */
export const PLACE = /* wgsl */`
const OWN = 0x40000u; const TRACED = 0x80000u; const DRIVES = 0x100000u; const ROUGH = 0x200000u; const HOLE = 0xffffffffu; const INNER = 0x4000000u;
fn fromOct(e: vec2f) -> vec3f { let z = 1.0 - abs(e.x) - abs(e.y); let t = max(-z, 0.0); return normalize(vec3f(e + select(vec2f(t), vec2f(-t), e >= vec2f(0.0)), z)); }
/// big pixel k (0 to 3) of a small one
fn big(s: vec2u, k: u32) -> vec2u { return min(s * F.walk.w + vec2u(k & 1u, k >> 1u), F.size.xy - 1u); }
fn placeOf(p: vec2u) -> vec2f { return (vec2f(p) + 0.5) / vec2f(F.size.xy) * 2.0 - 1.0; }
/// middle of a small pixel, or any place in the small picture
fn middle(s: vec2f) -> vec2f { return s * f32(F.walk.w) / vec2f(F.size.xy) * 2.0 - 1.0; }
/// way through a place of the main pass, 1 m along the axis of view
fn eye(q: vec2f) -> vec3f { return F.eye + F.eyeX * q.x + F.eyeY * q.y; }
fn wayOf(m: vec2u) -> f32 { return bitcast<f32>(m.y & 0xffffff00u); }
fn stepOf(m: vec2u) -> u32 { return (m.y >> 3u) & 31u; }
fn roughOf(m: vec2u) -> f32 { let r = stepOf(m); return select(0.03 * exp2(f32(r) / 6.0 - 0.1666667), 0.0, r == 0u); }
fn directionOf(m: vec2u) -> vec3f { return fromOct(vec2f(vec2u(m.x, m.x >> 13u) & vec2u(8191u)) * (2.0 / 8191.0) - 1.0); }
fn toRgb9(c: vec3f) -> u32 { let v = clamp(c, vec3f(0.0), vec3f(60000.0)); let e = max(i32(bitcast<u32>(max3(v)) >> 23u) - 127, -16); let m = min(vec3u(v * bitcast<f32>(u32(135 - e) << 23u) + 0.5), vec3u(511u)); return m.x | (m.y << 9u) | (m.z << 18u) | (u32(e + 16) << 27u); }
fn fromRgb9(p: u32) -> vec3f { return vec3f((vec3u(p) >> vec3u(0u, 9u, 18u)) & vec3u(511u)) * bitcast<f32>(((p >> 27u) + 103u) << 23u); }
fn number(s: vec2u) -> u32 { return s.y * F.size.z + s.x; }
/// the order in which four take turns
fn turnOf(n: u32) -> u32 { return (0x9cu >> ((n & 3u) * 2u)) & 3u; }
/// how many of the small pixels get a ray, 0 all, 1 half, 2 a quarter: a rough surface is blurred anyway, a weak one hardly seen
fn shareOf(m: vec2u) -> u32 { let w = m.x >> 26u; if (stepOf(m) > 5u || w < 12u) { return 2u; } return select(F.turn.y, max(F.turn.y, 1u), w < 18u); }
/// how many frames an average holds, as a code from 0 (something that moves) to 7: the last three bits of the way in the image
fn codeOf(a: f32) -> u32 { return pack2x16float(vec2f(a, 0.0)) & 7u; }
/// the one of four that has its ray in the frame turn, for pixels with even numbers
fn chosen(share: u32, turn: u32) -> vec2u { let t = turnOf(turn); return select(select(vec2u(t & 1u, t >> 1u), vec2u(turn & 1u, 0u), share == 1u), vec2u(0u), share == 0u); }
/// word of the tile t: of this frame, or with back = 1 of the last one
fn tileAt(t: vec2u, back: u32) -> u32 { return ((F.turn.x + back) & 1u) * F.tiles + t.y * ((F.size.z + 7u) >> 3u) + t.x; }
/// while they sleep four blocks of 2 x 2 tiles take turns: which frame of four belongs to the small pixel s
fn shift(s: vec2u) -> u32 { return ((s.x >> 4u) & 1u) | ((s.y >> 3u) & 2u); }
`;
/** Rooms. A wall that is not in the hierarchy (yet) must not show as sky: rays begin inside only where the storey is complete, and one that has left the building brings something back only if it went through a pane */
const ROOMS = /* wgsl */`
fn floorOf(y: f32) -> i32 { var l = 0; for (var i = 1; i < 12; i++) { if (y > F.level[i].x - 0.1) { l = i; } } return l; }
fn rimPoint(i: u32) -> vec2f { let r = F.rim[i >> 1u]; return select(r.xy, r.zw, (i & 1u) == 1u); }
/// how far behind the outline of its storey a point lies (m, negative: outside)
fn depthIn(p: vec3f) -> f32 {
  let l = floorOf(p.y); if (l > 10) { return -1e9; } let r = F.rimAt[l >> 2u][l & 3]; let first = r & 0xffffu; let n = r >> 16u; if (n == 0u) { return -1e9; } let q = vec2f(p.x, -p.z); var a = rimPoint(first + n - 1u); var side = -1.0; var d = 1e9;
  for (var i = 0u; i < n; i++) { let b = rimPoint(first + i); let e = b - a; let w = q - a; let o = w - e * clamp(dot(w, e) / max(dot(e, e), 1e-9), 0.0, 1.0); d = min(d, dot(o, o)); if ((a.y > q.y) != (b.y > q.y) && q.x < e.x * w.y / e.y + a.x) { side = -side; } a = b; } return side * sqrt(d);
}
/// the storey in whose rooms the big pixel p with the words m lies, -1: outside. As in the main pass: 10 cm in front of the surface, behind the glass line
fn homeOf(m: vec2u, p: vec2u) -> i32 {
  let kind = m.y & 7u; if (kind == 2u) { return -1; } let e = eye(placeOf(p)); let x = F.cam + e * wayOf(m) + 0.1 * normalize(directionOf(m) - normalize(e)); if (kind != 3u && depthIn(x) < ${GLASS_LINE}) { return -1; } return min(floorOf(x.y), 10);
}
`;
/** where the rays come from: 'mirror' the picture of the main pass, 'list' a buffer of two vec4f per ray (tests, bench.js) */
const RAYS = {
  list: { names: ['rays'], code: /* wgsl */`
struct Ray { o: vec3f, d: vec3f, n: vec3f, rough: f32, glass: bool, place: u32, k: u32, inner: bool }
fn rayOf(i: u32) -> Ray { let a = rays[2u * i]; return Ray(a.xyz, rays[2u * i + 1u].xyz, vec3f(0.0), a.w, false, i, 0u, false); }
fn rayCount() -> u32 { return arrayLength(&rays) / 2u; }
` },
  mirror: { names: ['list', 'args', 'mirror'], code: `${PLACE}${/* wgsl */`
struct Ray { o: vec3f, d: vec3f, n: vec3f, rough: f32, glass: bool, place: u32, k: u32, inner: bool }
fn rayOf(i: u32) -> Ray { // the main pass and the hierarchy do not agree about a surface to the last millimetre: a ray starts a little above it, along the normal, which lies in the middle between eye and mirror image
  let e = list[i]; let s = vec2u(e & 0xfffu, (e >> 12u) & 0xfffu); let k = (e >> 24u) & 3u; let p = big(s, k); let m = textureLoad(mirror, p, 0).xy; let z = wayOf(m); let u = eye(placeOf(p)); let l = length(u); let d = directionOf(m); let n = normalize(d - u / l);
  return Ray(F.cam + u * z + n * (0.003 + 0.4 * F.angle * l * z), d, n, roughOf(m), ((m.y & 7u) >> 1u) == 1u, number(s), k, (e & INNER) != 0u);
}
fn rayCount() -> u32 { return args[0].w; }
`}` },
};
/** Calls come in rows of 1024 groups. Not `indirect` with the exact number: on a Mac every such call takes .13 to .22 ms in Chrome, even if there is nothing to do, while a group that returns at once costs next to nothing */
export const ROW = 1024;
const NTH = `(group.x + group.y * ${ROW}u)`;
/** What is known about the tiles of 8 x 8 small pixels: a word for each, for this frame and for the last. MIRRORS, ROUGH_: something in it, WAS: something rough in the frame before, two bits: frames without anything (up to 2). AWAKE: something in it moves or its average is not complete.
 *  Where the view rests and nothing is awake in a block of 2 x 2 tiles nor beside it, the block SLEEPS: only every fourth frame has work for it (WORK), then all of its smooth pixels get their ray at once. In the others it costs a look at this word and a copy. Fewer pixels everywhere would save much less: in a group where a few have something to do all wait for these. Blocks, because one group of the soft pass covers one */
const TILES = 'const MIRRORS = 1u; const ROUGH_ = 2u; const WAS = 4u; const AWAKE = 32u; const WORK = 64u; const SLEEPS = 128u;\n';

/** args: the number of rays stands in the fourth word */
const ARGS = 'struct Args { a: vec3u, rays: atomic<u32> }\n';
export const collectKernel = () => kernel(['uniform', 'mirror', 'near', 'px', 'listOut', 'tilesOut', 'argsOut', 'last', 'image'], /* wgsl */`${PLACE}${ROOMS}${ARGS}${TILES}
var<workgroup> some: array<atomic<u32>, 2>; var<workgroup> seen: atomic<u32>; var<workgroup> around: atomic<u32>; var<workgroup> odd: atomic<u32>; var<workgroup> first: u32;
@compute @workgroup_size(8, 8) fn main(@builtin(workgroup_id) tile: vec3u, @builtin(local_invocation_id) cell: vec3u, @builtin(local_invocation_index) lane: u32) {
  let s = tile.xy * 8u + cell.xy; let here = all(s < F.size.zw); var item = NONE; var state = 0u; let before = tiles[tileAt(tile.xy, 1u)]; var sleeps = false;
  if (F.turn.z != 0u && F.most == 7u) { // the view rests and so does the light: is anything awake in this block of 2 x 2 tiles or in the twelve around it?
    if (lane < 16u) { let t = vec2i(tile.xy & vec2u(0xfffffffeu)) + vec2i(vec2u(lane & 3u, lane >> 2u)) - 1; if (all(t >= vec2i(0)) && all(vec2u(t) * 8u < F.size.zw)) { atomicOr(&around, tiles[tileAt(vec2u(t), 1u)]); } }
    workgroupBarrier(); sleeps = (atomicLoad(&around) & AWAKE) == 0u; }
  let work = !sleeps || shift(s) == (F.turn.x & 3u); let turn = select(F.turn.x, F.turn.x >> 2u, sleeps);
  if (here && work) {
    // of the big pixels the one that mirrors most says what surface it is; the others take turns if they belong to it, so that the average has all four. One look at the four weights is enough where nothing mirrors
    var four = vec4u(0u); if (F.walk.w == 1u) { four.x = textureLoad(mirror, s, 0).x; } else { four = textureGather(0, mirror, near, vec2f(s * 2u + 1u) / vec2f(F.size.xy)).wzxy; }
    let w = four >> vec4u(26u); let most = max(max(w.x, w.y), max(w.z, w.w)); if (most > 0u) {
      let top_ = select(select(select(3u, 2u, w.z == most), 1u, w.y == most), 0u, w.x == most); let b = textureLoad(mirror, big(s, top_), 0).xy; let home = homeOf(b, big(s, top_)); if (home == -1 || home == F.ready) {
        // a look now and then is enough where the view rests and the average is complete (what moves has the code 0), and where the mirror image is so faint that it hardly shows: a pane by day, seen from the room
        let rough = stepOf(b) > 0u; var share = shareOf(b); var slow = share; var idle = false; let a = textureLoad(last, s, 0); let full = F.turn.w != 0u && a.a > 0.0 && codeOf(a.a) == 7u; if (a.a > 0.0 && F.turn.w != 0u && F.most == 7u && !rough) {
          let faint = max3(a.rgb) * F.gain * f32(most * most) < 7.9; // / 63^2: .002 of white
          if (sleeps) { let few = full && F.turn.z > 64u; share = select(0u, 2u, few); slow = select(0u, 2u, few || faint); idle = !few && faint && (turn & 3u) != 0u; } else { let done = F.turn.z != 0u && full; if (done || faint) { share = 2u; slow = 2u; } if (done && faint) { slow = 4u; idle = (turn & 12u) != 0u; } } }
        var k = 0u; if (F.walk.w == 2u) { k = turnOf(turn >> slow); if (k != top_) { let c = vec2u(four[k], textureLoad(mirror, big(s, k), 0).y); if (2u * w[k] < most || ((c.y ^ b.y) & 7u) != 0u || abs(wayOf(c) - wayOf(b)) > 0.05 * wayOf(b)) { k = top_; } } }
        state = OWN | (k << 16u) | select(0u, ROUGH, rough); atomicOr(&seen, select(MIRRORS, MIRRORS | ROUGH_, rough)); let c = chosen(share, turn);
        let points = select(8u, select(1u, 0u, (full || (F.turn.y > 1u && F.turn.w != 0u && a.a > 0.0)) && abs(a.a - wayOf(b)) < 0.12 * wayOf(b)), (px[number(s)].y & DRIVES) == 0u); if (points > 0u) { atomicAdd(&odd, points); }
        if (!idle && (share == 0u || (share == 1u && ((s.x + s.y + turn) & 1u) == 0u) || (share == 2u && all((s & vec2u(1u)) == c)))) { item = s.x | (s.y << 12u) | (k << 24u) | select(0u, INNER, home >= 0); atomicOr(&some[lane >> 5u], 1u << (lane & 31u)); }
      } }
  }
  workgroupBarrier();
  // where nothing mirrors no other pass comes: after two frames both pictures are empty there and nothing has to be written any more
  let what = atomicLoad(&seen); let none = (before >> 3u) & 3u; if (here && work) { if (what != 0u || none == 0u) { px[number(s)] = vec2u(HOLE, state); } if (what == 0u && none < 2u) { textureStore(image, s, vec4f(0.0)); } }
  if (lane == 0u) {
    if (work) { // 16 points: a quarter of the pixels; at the edges of things some have always just begun, because the grid of the main pass moves a little from frame to frame
      let awake = atomicLoad(&odd) >= 16u || ((what ^ before) & MIRRORS) != 0u || (what == 0u && none == 0u); tiles[tileAt(tile.xy, 0u)] = what | ((before & ROUGH_) << 1u) | select(min(none + 1u, 2u) << 3u, 0u, what != 0u) | WORK | select(0u, SLEEPS, sleeps) | select(0u, AWAKE, awake);
      let n = countOneBits(atomicLoad(&some[0])) + countOneBits(atomicLoad(&some[1])); if (n > 0u) { first = atomicAdd(&args.rays, n); }
    } else { tiles[tileAt(tile.xy, 0u)] = (before & 31u) | SLEEPS; }
  }
  workgroupBarrier();
  if (item != NONE) { let i = first + countOneBits(atomicLoad(&some[lane >> 5u]) & ((1u << (lane & 31u)) - 1u)) + select(0u, countOneBits(atomicLoad(&some[0])), lane > 31u); if (i < arrayLength(&list)) { list[i] = item; } }
}`);

const STORE = { // what a hit leaves for the light
  list: i => `hits[${i}] = vec4u(bitcast<u32>(select(f.t, FAR, f.prim == NONE)), f.prim, f.inst | select(0u, 0x80000000u, f.pane < f.t), 0u);`,
  mirror: (i, place = 'r.place') => `px[${place}] = vec2u(f.prim, select(f.inst, bitcast<u32>(f.t), f.prim == GROUND) | select(0u, 0x80000000u, f.pane < f.t));` };
/** the lit back of the big sign 25 cm in front of the panes: its mirror image would stand beside every letter */
const SKIP = r => `select(0.0, 0.6 / max(dot(${r}.d, ${r}.n), 0.001), ${r}.glass)`;
/** loop: 'persist' = rays are taken one by one from the counter `next` (as many groups as the card can hold are started), otherwise every group does its part of the list */
export function traceKernel({ source = 'mirror', wg = 64, ...how } = {}) {
  const s = RAYS[source], list = source === 'list', shared = how.shared ? wg : 0, out = list ? 'hitsOut' : 'px', store = STORE[source];
  if (how.loop === 'persist') return kernel(['uniform', 'cells', out, 'height', 'lin', ...s.names, 'next', ...(how.half === 'nodes' ? ['nodes'] : [])], `${LEAVES}${s.code}${GROUND_WAY}${persistent({ ...how, wg, total: list ? 'min(rayCount(), arrayLength(&hits))' : 'rayCount()', begin: `let q = rayOf(ray); ro = q.o; rd = q.d; place = q.place; g = groundWay(ro, rd, 900.0); best = select(900.0, g, g >= 0.0);${list ? '' : ` skip = ${SKIP('q')};`}`, sign: !list, end: `var f = Found(best, prim, inst, wt, pane); if (f.prim == NONE && g >= 0.0) { f.prim = GROUND; } ${store('ray', 'place')}` })}`);
  return kernel(['uniform', 'cells', out, 'height', 'lin', ...s.names, ...(how.half === 'nodes' ? ['nodes'] : [])], `${LEAVES}${s.code}${GROUND_WAY}${walk({ ...how, shared, sign: !list })}
@compute @workgroup_size(${wg}) fn main(@builtin(workgroup_id) group: vec3u, @builtin(local_invocation_index) lane: u32) {
  let i = ${NTH} * ${wg}u + lane; if (i >= ${list ? 'min(rayCount(), arrayLength(&hits))' : 'rayCount()'}) { return; } let r = rayOf(i); let far = ${list ? '900.0' : 'F.far'}; let g = groundWay(r.o, r.d, far); var f = walk(r.o, r.d, select(far, g, g >= 0.0), ${list ? '0.0' : SKIP('r')}${shared ? ', lane' : ''});
  if (f.prim == NONE && g >= 0.0) { f.prim = GROUND; } ${store('i')}
}`);
}
export function shadeKernel({ source = 'mirror', wg = 64 } = {}) {
  const s = RAYS[source], list = source === 'list'; return kernel(['uniform', 'cells', 'attr', ...(list ? ['hits', 'result'] : ['px']), 'lin', 'rep', 'wide', 'cmp', ...TEXTURES.map(t => t[0]), ...s.names], `${LEAVES}${s.code}${list ? '' : ROOMS}${LIGHT}${SURFACE}
@compute @workgroup_size(${wg}) fn main(@builtin(workgroup_id) group: vec3u, @builtin(local_invocation_index) lane: u32) {
  let i = ${NTH} * ${wg}u + lane; if (i >= ${list ? 'min(rayCount(), arrayLength(&hits))' : 'rayCount()'}) { return; } let r = rayOf(i); let q = ${list ? 'hits[i].yz' : 'px[r.place]'}; var L: vec3f; ${list ? 'var way = 60000.0;' : 'let word = (r.k << 16u) | OWN | select(0u, ROUGH, r.rough > 0.0); let place = r.place; var way = 0x7b53u; var drives = 0u;'} let tint = select(0u, select(1u, 2u, shopAt(r.o.y)), (q.y >> 31u) != 0u); // drives: moves right now (src/rt/index.js), the average may not keep it
  ${list ? '' : 'var lost = r.inner && (q.y >> 31u) == 0u && (r.d.y <= 0.0 || F.level[min(floorOf(r.o.y), 10)].y < 0.5); // looked into from above there is no ceiling\n  if (lost && q.x < GROUND) { lost = depthIn(r.o + r.d * again(q.x, q.y, r.o, r.d).t) < -0.6; } if (lost) { px[place] = vec2u(HOLE, word); return; }'}
  if (q.x == NONE) { L = ${list ? 'skyHD(r.d)' : 'miss(r.d, r.glass)'}; } else {
    let f = again(q.x, ${list ? 'select(q.y, hits[i].x | (q.y & 0x80000000u), q.x == GROUND)' : 'q.y'}, r.o, r.d); let h = surface(f, r.o, r.d); ${list ? 'way = min(f.t, 60000.0);' : 'way = pack2x16float(vec2f(clamp(f.t, 0.01, 60000.0), 0.0)); if (q.x != GROUND && f.inst != 0u && (attr[2u * f.inst].z & 65536u) != 0u) { drives = DRIVES; }'} L = shade(h, r.o, r.d); }
  if (tint != 0u) { L *= paneTint(tint == 2u); }
  ${list ? 'result[i] = vec4f(L, way);' : 'px[place] = vec2u(toRgb9(L), way | word | drives | TRACED);'}
}`);
}

/** Rough surfaces, first half: the traced pixels that belong to them in half, a quarter … of the size. rgb is multiplied with the coverage a, so that the filter of the card may be used across edges. coarse: the levels from 4 on, out of level 3 */
export const softKernel = ({ coarse = false, small = false } = {}) => { const o = coarse ? 4 : 0; return kernel(coarse ? ['uniform', 'softOne', 'soft4', 'soft5', 'soft6'] : ['uniform', 'tiles', 'pxIn', 'soft0', 'soft1', 'soft2', 'soft3'], /* wgsl */`${coarse ? '' : PLACE + TILES}
var<workgroup> v: array<half4, 64>;
@compute @workgroup_size(${coarse ? '4, 4' : '8, 8'}) fn main(@builtin(workgroup_id) group: vec3u, @builtin(local_invocation_id) cell: vec3u) {
  let t = group.xy * ${coarse ? 4 : 8}u + cell.xy; let lane = cell.y * 8u + cell.x; var c = half4(0.0); ${coarse ? '' : 'var any_ = 0u; for (var j = 0u; j < 4u; j++) { let k = 2u * group.xy + vec2u(j & 1u, j >> 1u); if (all(k * 8u < F.size.zw)) { any_ |= tiles[tileAt(k, 0u)]; } } if ((any_ & (ROUGH_ | WAS)) == 0u || (any_ & WORK) == 0u) { return; }'}
  for (var j = 0u; j < 4u; j++) { let s = 2u * t + vec2u(j & 1u, j >> 1u); ${coarse ? 'c += half4(textureLoad(softOne, s, 0));' : 'if (all(s < F.size.zw)) { let q = px[number(s)]; if ((q.y & (TRACED | ROUGH)) == (TRACED | ROUGH)) { c += half4(exposed(fromRgb9(q.x)), 1.0); } }'} }
  c *= ${coarse ? '0.25' : '1.0 / max(c.a, 1.0)'}; v[lane] = c; textureStore(soft${o}, t, vec4f(c)); workgroupBarrier();
  if (((cell.x | cell.y) & 1u) == 0u) { let a = 0.25 * (v[lane] + v[lane + 1u] + v[lane + 8u] + v[lane + 9u]); textureStore(soft${o + 1}, t / 2u, vec4f(a)); v[lane] = a; } workgroupBarrier();
  if (((cell.x | cell.y) & 3u) == 0u) { let a = 0.25 * (v[lane] + v[lane + 2u] + v[lane + 16u] + v[lane + 18u]); textureStore(soft${o + 2}, t / 4u, vec4f(a)); v[lane] = a; }${coarse ? '' : ` workgroupBarrier();
  if (lane == 0u) { textureStore(soft3, t / 8u, vec4f(0.25 * (v[0] + v[4] + v[32] + v[36]))); }`}
}`, small); };

/** where the 16 looks of the blur lie: x along, y across the plane that eye and normal lie in, in units of the width of the lobe, spread as GGX spreads light, so that all weigh the same; z: how much of the picture each of them stands for (log2) */
const TAPS = (() => {
  const N = 16, F = t => .5 + (t / (1 + t * t) + Math.atan(t)) / Math.PI, inverse = u => { let a = -50, b = 50; for (let i = 0; i < 60; i++) { const m = (a + b) / 2; if (F(m) < u) a = m; else b = m; } return (a + b) / 2; }, f = v => { const s = String(+v.toFixed(5)); return s.includes('.') ? s : s + '.0'; };
  return Array.from({ length: N }, (_, i) => { const u = (2 * i + 1) / N - 1, x = u / Math.sqrt(1 - u * u), r = [8, 4, 2, 1].reduce((s, b, k) => s + (i & b ? 1 << k : 0), 0), y = Math.sqrt(1 + x * x) * inverse((r + .5) / N); return `vec3f(${f(x)}, ${f(y)}, ${f(Math.log2((1 + x * x + y * y) * Math.sqrt(Math.PI / N)))})`; });
})();
/** second half: the mirror image of a rough surface is gathered as wide as its lobe is there, which grows with the way of the ray, and longer than wide where the eye looks along the surface: the streaks under lamps on a polished floor. No chance in it, so nothing has to calm down */
export const blurKernel = ({ small = false } = {}) => kernel(['uniform', 'mirror', 'px', 'tiles', 'soft', 'lin'], /* wgsl */`${PLACE}${TILES}
const TAPS = array<vec3f, 16>(${TAPS.join(', ')});
@compute @workgroup_size(8, 8) fn main(@builtin(workgroup_id) group: vec3u, @builtin(local_invocation_id) cell: vec3u) {
  let word = tiles[tileAt(group.xy, 0u)]; if ((word & (ROUGH_ | WORK)) != (ROUGH_ | WORK)) { return; } let s = group.xy * 8u + cell.xy; if (any(s >= F.size.zw)) { return; } let q = px[number(s)]; if ((q.y & ROUGH) == 0u) { return; }
  let p = big(s, (q.y >> 16u) & 3u); let m = textureLoad(mirror, p, 0).xy; let z = wayOf(m); let e = eye(placeOf(p)); let l = length(e); let v = e / l; let n = normalize(directionOf(m) - v); let rough = roughOf(m);
  // how far away the mirror image is: mean of what the rays around have found, so that the blur grows softly. Who sleeps has the rays of his last turn
  let share = shareOf(m); var sum = vec2f(0.0);
  for (var j = 0u; j < 5u; j++) { var c = vec2u(vec2i(s & vec2u(0xfffffffeu)) + select(vec2i(vec2u(j & 1u, j >> 1u)) * 8 - 4, vec2i(0), j == 4u)); c += chosen(share, select(F.turn.x, (F.turn.x - ((F.turn.x - shift(c)) & 3u)) >> 2u, (word & SLEEPS) != 0u)); if (any(c >= F.size.zw)) { continue; } let k = px[number(c)].y; if ((k & (TRACED | ROUGH)) == (TRACED | ROUGH)) { let way = unpack2x16float(k & 0xffffu).x; sum += vec2f(way / (way + l * z), 1.0) * select(1.0, 2.0, j == 4u); } }
  if (sum.y == 0.0) { return; } let r = 2.0 * rough * rough * sum.x / sum.y; let nv = -dot(n, v);
  // the two axes of the lobe in small pixels
  var a = n + nv * v; let la = length(a); if (la > 1e-3) { a /= la; } else { a = normalize(cross(v, vec3f(0.31, 0.2, 0.93))); } let b = cross(v, a); let u = placeOf(p) - F.jit; let scale = 0.5 * vec2f(F.size.xy) / f32(F.walk.w) * l * r;
  let A = vec2f(dot(F.rowX, a) - u.x * dot(F.rowW, a), dot(F.rowY, a) - u.y * dot(F.rowW, a)) * scale; let B = vec2f(dot(F.rowX, b) - u.x * dot(F.rowW, b), dot(F.rowY, b) - u.y * dot(F.rowW, b)) * scale * max(nv, 0.05); let size = sqrt(length(A) * length(B));
  let own = vec2f(s) + 0.5; let whole = 2.0 * vec2f(F.soft); let lod = log2(max(size, 1e-3)) - 1.0; let plane = dot(n, e) * z; var L = half4(0.0);
  for (var j = 0; j < 16; j++) { let k = TAPS[j]; let c = own + A * k.x + B * k.y; if (any(c < vec2f(0.0)) || any(c >= vec2f(F.size.zw))) { continue; }
    let g = min(vec2u(c * f32(F.walk.w)), F.size.xy - 1u); let h = textureLoad(mirror, g, 0).xy; let far = plane / min(dot(n, eye(placeOf(g))), -1e-5); if ((h.x >> 26u) == 0u || stepOf(h) == 0u || abs(wayOf(h) - far) > 0.03 * far) { continue; } // only what lies in the same plane
    L += half4(textureSampleLevel(soft, lin, c / whole, clamp(lod + k.z, 0.0, 6.0))); }
  if (L.a < 0.5) { if ((q.y & TRACED) == 0u) { let c = textureSampleLevel(soft, lin, own / whole, 0.0); if (c.a > 0.1) { px[number(s)].x = toRgb9(c.rgb * (F.dim / c.a)); } } return; }
  var c = vec3f(L.rgb / L.a) * F.dim; if ((q.y & TRACED) != 0u) { c = mix(fromRgb9(q.x), c, smoothstep(0.4, 1.5, size)); } // where it is narrower than a pixel the ray itself is the picture
  px[number(s)].x = toRgb9(c);
}`, small);

/** The average over time. A mirror image moves as if the things stood behind the mirror: the last picture is read where the point behind it was seen then, and only if the same surface was there. At rest nothing moves and all frames count the same up to a limit; while the camera moves, the old value has to
 *  lie among what the rays around have found now. Pixels without a ray in this frame live from it, or from their neighbours */
export const settleKernel = ({ small = false } = {}) => kernel(['uniform', 'mirror', 'pxIn', 'tiles', 'last', 'lin', 'image'], /* wgsl */`${PLACE}${TILES}
/// frames that an average holds, by its code; 0: something that moves
fn frames(code: u32) -> half { return half((0xc8643211u >> (4u * code)) & 15u); }
@compute @workgroup_size(8, 8) fn main(@builtin(workgroup_id) group: vec3u, @builtin(local_invocation_id) cell: vec3u) {
  let word = tiles[tileAt(group.xy, 0u)]; if ((word & MIRRORS) == 0u) { return; } let s = group.xy * 8u + cell.xy; if (any(s >= F.size.zw)) { return; } if ((word & WORK) == 0u) { textureStore(image, s, textureLoad(last, s, 0)); return; } let q = px[number(s)]; if ((q.y & OWN) == 0u) { textureStore(image, s, vec4f(0.0)); return; }
  let p = big(s, (q.y >> 16u) & 3u); let m = textureLoad(mirror, p, 0).xy; let z = wayOf(m); let e = eye(placeOf(p)); let n = normalize(directionOf(m) - normalize(e)); let now = q.x != HOLE; var c = select(half3(0.0), exposed(fromRgb9(q.x)), now); var way = unpack2x16float(q.y & 0xffffu).x; var drives = (q.y & DRIVES) != 0u;
  let u = eye(middle(vec2f(s) + 0.5) + F.jit); let zc = clamp(dot(n, e) * z / min(dot(n, u), -1e-4), 0.9 * z, 1.1 * z); // the surface in the middle of the small pixel
  // the rays around, of the same surface
  var lo = half3(9.0); var hi = half3(-1.0); var m1 = half3(0.0); var m2 = half3(0.0); var W = half(0.0); var ways = vec2f(0.0);
  var h = half3(0.0); var old = false; var code = 0u; if (F.turn.w != 0u && F.turn.z != 0u) { let a = textureLoad(last, s, 0); if (a.a > 0.0 && abs(a.a - zc) < 0.03 * zc) { h = exposed(a.rgb); old = true; code = codeOf(a.a); } }
  if (F.turn.z == 0u || ((q.y & TRACED) == 0u && !(old && (word & SLEEPS) != 0u))) { for (var j = 0u; j < 9u; j++) { let g = vec2i(s) + vec2i(vec2u(j % 3u, j / 3u)) - 1; if (any(g < vec2i(0)) || any(vec2u(g) >= F.size.zw)) { continue; } let k = px[number(vec2u(g))]; if (k.x == HOLE || ((k.y ^ q.y) & ROUGH) != 0u) { continue; }
    let v = press(exposed(fromRgb9(k.x))); lo = min(lo, v); hi = max(hi, v); m1 += v; m2 += v * v; W += 1.0; if ((k.y & TRACED) != 0u) { ways += vec2f(1.0 / unpack2x16float(k.y & 0xffffu).x, 1.0); drives = drives || (k.y & DRIVES) != 0u; } } }
  if ((q.y & TRACED) == 0u) { way = select(0.0, ways.y / max(ways.x, 1e-6), ways.y > 0.0); }
  // where was it?
  if (F.turn.w != 0u && F.turn.z == 0u) {
      let X = F.cam + u * zc; let Y = X + normalize(u) * way; let plane = dot(n, X - F.wasCam); let scale = vec2f(F.size.xy) / f32(F.walk.w);
      for (var j = 0; j < 2 && !old; j++) { // for bent mirrors the image is not where a plane would have it: then as if it were painted on the surface
        let w = F.was * vec4f(select(Y, X, j == 1), 1.0); if (w.w <= 0.05) { continue; } let b = (w.xy / w.w * 0.5 + 0.5) * scale - 0.5; let i = floor(b); let f = b - i; if (any(i < vec2f(-1.0)) || any(i >= vec2f(F.size.zw))) { continue; } var best = 0.0; var c4 = vec3f(0.0); var sum = 0.0;
        for (var k = 0u; k < 4u; k++) { let o = vec2f(vec2u(k & 1u, k >> 1u)); let r = i + o; if (any(r < vec2f(0.0)) || any(r >= vec2f(F.size.zw))) { continue; } let a = textureLoad(last, vec2u(r), 0); let g = middle(r + 0.5); let far = plane / min(dot(n, F.wasEye + F.wasX * g.x + F.wasY * g.y), -1e-4);
          let x = mix(1.0 - f, f, o); let y = x.x * x.y * select(0.0, 1.0, a.a > 0.0 && abs(a.a - far) < 0.03 * far); c4 += a.rgb * y; sum += y; if (y > best) { best = y; code = codeOf(a.a); } }
        if (sum > 0.99) { // all four fit: a sharper look (Catmull-Rom in five), or every frame of a movement would blur it a little more
          let w0 = f * (-0.5 + f * (1.0 - 0.5 * f)); let w1 = 1.0 + f * f * (-2.5 + 1.5 * f); let w2 = f * (0.5 + f * (2.0 - 1.5 * f)); let w3 = f * f * (-0.5 + 0.5 * f); let w12 = w1 + w2; let d = vec2f(textureDimensions(last)); let p0 = (i - 0.5) / d; let p12 = (i + 0.5 + w2 / w12) / d; let p3 = (i + 2.5) / d;
          let r = textureSampleLevel(last, lin, vec2f(p12.x, p0.y), 0.0).rgb * (w12.x * w0.y) + textureSampleLevel(last, lin, vec2f(p0.x, p12.y), 0.0).rgb * (w0.x * w12.y) + textureSampleLevel(last, lin, p12, 0.0).rgb * (w12.x * w12.y) + textureSampleLevel(last, lin, vec2f(p3.x, p12.y), 0.0).rgb * (w3.x * w12.y) + textureSampleLevel(last, lin, vec2f(p12.x, p3.y), 0.0).rgb * (w12.x * w3.y);
          h = exposed(max(r / (w12.x * w0.y + w0.x * w12.y + w12.x * w12.y + w3.x * w12.y + w12.x * w3.y), vec3f(0.0))); old = true; } else if (sum > 0.1) { h = exposed(c4 / sum); old = true; } }
      if (old && W > 2.0) { let mean = m1 / W; let sd = sqrt(max(m2 / W - mean * mean, half3(0.0))) * 1.5; let v = press(h); let k = clamp(v, max(lo, mean - sd), min(hi, mean + sd)); if (any(k != v)) { h = unpress(k); } }
  }
  if (!now) { if (old) { c = h; } else if (W > 0.0) { c = unpress(m1 / W); code = 0u; } else { textureStore(image, s, vec4f(0.0)); return; } }
  else if (old && (code > 0u || drives)) { let a = 1.0 / (1.0 + luma(c)); let b = select(min(frames(code), frames(F.most)), 1.0, drives) / (1.0 + luma(h)); c = (c * a + h * b) / (a + b); code = min(code + 1u, F.most); } else { code = 1u; } // what has just moved away leaves nothing behind
  if (drives) { code = 0u; } textureStore(image, s, vec4f(min(vec3f(c) * F.dim, vec3f(60000.0)), unpack2x16float((pack2x16float(vec2f(min(zc, 60000.0), 0.0)) & 0xfff8u) | code).x));
}`, small);
