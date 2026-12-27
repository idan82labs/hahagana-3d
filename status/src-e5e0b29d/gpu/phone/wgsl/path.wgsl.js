// The path tracer proper (engine/crates/rt-core/src/integrator.rs), cut into passes over a pool of paths. One round:
//   `extend` finds the next surface of every ray and puts the slot into the list of those who have to deal with it:
//   `events` nothing, a pane, a lamp, a path that is over (the next one begins at once)   `seen` surfaces the eye sees, directly or in mirrors: textures and relief   `unseen` all others: mean colours; here most paths
//   end, because the memory of light knows the rest   `aim` directions to sun, sky and a lamp for those that are left   `onward` light samples and next direction   then `mirrors` (sunlight by way of a façade) and `shadows` (what arrives of the light samples)
// So every kernel is small, holds few numbers at a time and has only slots that need it.
//
// A slot owns a pixel: it follows all paths of this sweep over the picture one after the other, keeps their means and writes the film once. The film is a ring of S.rows rows: the picture is
// finished from top to bottom, strip by strip (film.js), and the next sweep follows on the heels of the last. So the memory does not depend on the height of the picture, and no pixel is ever shared.
//
// Slot (arrays of vec4 one after the other):
//   0 origin, width | spread   1 direction (octahedron), distance since the last scattering, hit: t, triangle   2 throughput (9 9 9 5), density of the direction, hit: instance, flags (from bit 26 on:
//   how much of the path is light for a surface, in 31sts)   3 pixel, sample | dimension << 16, normal at the last scattering, path length up to the first surface, then share of its diffuse lobe
//   4 pixel this slot owns (number in the endless picture of all sweeps), finished paths, mean of mirrored and directly seen light   5 light of this path (9 9 9 5): over the diffuse lobe of the first surface, over
//   its rough reflection, mirrored; patch of a path that learns   6 means times S.gain (half floats): light over the diffuse lobe, squared luminance; the same over the rough reflection   7, 8 sums: guides (first_hit)
//   from 9 on branches that wait, two each; paths that learn: patches that wait, two numbers each   from RECORD on the surface on its way from `seen` or `unseen` to `onward` (put_record)   from LIGHT on (aim) direction to the sun, to the sky, density of that, number for choosing   direction
//   to a lamp, distance, density, its light   light of the sky: as light and as the eye sees it, façade that mirrors the sun
// Light sample (2 vec4): origin, length   direction, share (27 bits) | kind << 27 | mirror-like << 30 | limited << 31, light (9 9 9 5), next sample of the same path
// Film (4 vec4 per pixel):
//   0 sum of all light, number of samples
//   1 half floats, means times S.gain: light over the diffuse lobe, squared luminance; the same over the rough reflection
//   2 half floats, means: albedo of the diffuse lobe, of the reflection, samples that hit something, roughness   3 share of the sky behind everything, normal, distance, weight
export const BRANCHES = 2, RECORD = 9 + 2 * BRANCHES, LIGHT = RECORD + 5, PATH = LIGHT + 3, FILM = 4, SAMPLE = 2, BANDS = 64, LISTS = 3; // BANDS: counters of finished pixels, one for eight rows; LISTS: of slots, behind those of the light samples
export const COUNTERS = ['pass', 'next', 'until', 'extra', 'samples', 'walls', 'done', 'learned', 'lost', 'rays', 'shadows', 'events', 'seen', 'unseen', 'front', 'back']; // names of the first words of Control
export const state = /* wgsl */ `
struct Control { pass_: atomic<u32>, next: atomic<u32>, until: atomic<u32>, extra: atomic<u32>, samples: atomic<u32>, walls: atomic<u32>, done: atomic<u32>, learned: atomic<u32>, lost: atomic<u32>, rays: atomic<u32>, shadows: atomic<u32>,
  events: atomic<u32>, seen: atomic<u32>, unseen: atomic<u32>, front: atomic<u32>, back: atomic<u32>, bands: array<atomic<u32>, ${BANDS}>, word: array<atomic<u32>> } // samples, walls: light samples of this pass, those by way of a façade; events ... back: lengths of the lists of slots; word: all lists, then the memory of light (cache.wgsl.js)
@group(1) @binding(0) var<storage, read_write> path: array<vec4u>;
@group(1) @binding(1) var<storage, read_write> ctl: Control;
@group(1) @binding(2) var<storage, read_write> queue: array<vec4u>;
@group(1) @binding(3) var<storage, read_write> film: array<vec4u>;
const IDLE = 0u; const RAY = 1u; const WAIT = 2u; const SPOT = 3u; // state of a slot: nothing, a ray under way, only light samples under way, a ray whose pane or lamp has been dealt with: now the surface there
const K_NONE = 0u; const K_SHADOW = 1u; const K_MIRROR = 2u; const K_DONE = 3u; // kinds of light samples
fn queue_size() -> u32 { return S.slots + 2u * S.extra; }
fn listed(i: u32, wall: bool) -> u32 { return atomicLoad(&ctl.word[S.at_list + select(0u, S.slots + S.extra, wall) + i]); }
/// lists of slots: 0 events, 1 surfaces: seen ones from the front, unseen ones from the back, 2 the same for \`onward\`
fn place_of(list: u32, i: u32) -> u32 { return S.at_list + 2u * (S.slots + S.extra) + list * S.slots + i; }
fn put_event(i: u32) { atomicStore(&ctl.word[place_of(0u, atomicAdd(&ctl.events, 1u))], i); }
fn put_surface(i: u32, eye: bool) { if (eye) { atomicStore(&ctl.word[place_of(1u, atomicAdd(&ctl.seen, 1u))], i); } else { atomicStore(&ctl.word[place_of(1u, S.slots - 1u - atomicAdd(&ctl.unseen, 1u))], i); } }
fn rounded4(v: vec4f, r: u32) -> vec2u {
  let q = (bitcast<vec4u>(clamp(v, vec4f(-65000.0), vec4f(65000.0))) + ((vec4u(r) >> vec4u(0u, 6u, 12u, 18u)) & vec4u(8191u))) & vec4u(0xffffe000u); return to_half4(bitcast<vec4f>(q));
}
`;

/** fine: surfaces the eye does not see get their textures as well (to compare, and for computers) */
export const kernels = ({ fine = false } = {}) => /* wgsl */ `
var<private> p_org: vec3f; var<private> p_dir: vec3f; var<private> p_beta: vec3f; var<private> p_pdf: f32; var<private> p_width: f32; var<private> p_spread: f32; var<private> p_dist: f32; var<private> p_total: f32;
var<private> p_state: u32; var<private> p_bounces: u32; var<private> p_events: u32; var<private> p_splits: u32; var<private> p_pending: u32; var<private> p_pixel: u32; var<private> p_sample: u32;
const MIRROR = 0.0081; // smoother than this (roughness .09) the denoiser leaves a reflection as it is
var<private> p_specular: bool; var<private> p_primary: bool; var<private> p_mirrored: bool; var<private> p_delta: bool; var<private> p_sharp: bool; var<private> p_queued: bool;
var<private> p_lit: f32; // 0: the eye still looks along mirrors, 1: the light of a surface that scatters it
var<private> p_learn: bool; var<private> p_cell: u32; // a path that feeds the memory of light: its patch at the last surface; p_splits: patches before it, up to six
var<private> p_from_n: vec3f; var<private> p_share: vec3f; var<private> acc_d: vec3f; var<private> acc_s: vec3f; var<private> acc_m: vec3f;
var<private> p_own: u32; var<private> p_n: u32; var<private> p_mean: vec4f; var<private> p_hit: bool; var<private> h_t: f32; var<private> h_tri: u32; var<private> h_inst: u32;
var<private> slot: u32;

fn path_seed() -> u32 { return select(S.seed, S.seed ^ 0xA5F1523Du, p_learn); }
fn flag(b: bool, bit: u32) -> u32 { return select(0u, 1u << bit, b); }
/// rows 0 to 3: all that \`onward\` needs. It adds no light, and what waits in registers for nothing is written to memory in the end
fn load_ray() {
  let N = S.slots; let a = path[slot]; let b = path[slot + N]; let c = path[slot + 2u * N]; let d = path[slot + 3u * N]; let f = c.w;
  p_org = bitcast<vec3f>(a.xyz); let w = unpack2x16float(a.w); p_width = w.x; p_spread = w.y; p_dir = oct_decode(b.x); p_dist = bitcast<f32>(b.y); h_t = bitcast<f32>(b.z); h_tri = b.w; p_beta = unpack9e5(c.x); p_pdf = bitcast<f32>(c.y); h_inst = c.z;
  p_state = f & 3u; p_specular = (f & 4u) != 0u; p_primary = (f & 8u) != 0u; p_mirrored = (f & 16u) != 0u; p_delta = (f & 32u) != 0u; p_sharp = (f & 64u) != 0u; p_queued = (f & 128u) != 0u;
  p_splits = ((f >> 8u) & 3u) | ((f >> 23u) & 4u); p_pending = (f >> 10u) & 3u; p_events = (f >> 12u) & 63u; p_hit = (f & 0x40000u) != 0u; p_bounces = (f >> 19u) & 31u; p_from_n = select(oct_decode(d.z), vec3f(0.0), (f & 0x80000000u) != 0u); p_lit = f32((f >> 26u) & 31u) / 31.0;
  p_learn = (f & 0x1000000u) != 0u; p_pixel = d.x; p_sample = d.y & 0xffffu; ends(d.w);
  rnd_pixel(vec2u(p_pixel % S.width, p_pixel / S.width), p_sample, S.log2_spp, path_seed(), d.y >> 16u);
}
fn load_path() { load_ray(); let e = path[slot + 4u * S.slots]; let g = path[slot + 5u * S.slots]; acc_d = unpack9e5(g.x); acc_s = unpack9e5(g.y); acc_m = unpack9e5(g.z); p_cell = g.w; p_own = e.x; p_n = e.y; p_mean = half4(e.zw); }
/// one number for two: until the first surface the length of the path, then the share of its diffuse lobe
fn ends(w: u32) { p_total = 0.0; p_share = vec3f(0.0); if (p_primary) { p_total = bitcast<f32>(w); } else { p_share = unpack10(w); } }
fn end_word() -> u32 { return select(pack10(p_share), bitcast<u32>(p_total), p_primary); }
fn flags_of() -> u32 { return flag(p_specular, 2u) | flag(p_primary, 3u) | flag(p_sharp, 6u) | (min(p_events, 63u) << 12u) | (p_bounces << 19u) | (u32(p_lit * 31.0 + 0.5) << 26u); }
fn store_ray() {
  let N = S.slots; let both = all(p_from_n == vec3f(0.0));
  let flags = flags_of() | p_state | flag(p_mirrored, 4u) | flag(p_delta, 5u) | flag(p_queued, 7u) | ((p_splits & 3u) << 8u) | ((p_splits & 4u) << 23u) | (p_pending << 10u) | flag(p_hit, 18u) | flag(p_learn, 24u) | flag(both, 31u);
  path[slot] = vec4u(bitcast<vec3u>(p_org), pack2x16float(vec2f(p_width, p_spread))); path[slot + N] = vec4u(oct_encode(p_dir), bitcast<u32>(p_dist), bitcast<u32>(h_t), h_tri); path[slot + 2u * N] = vec4u(pack9e5(p_beta), bitcast<u32>(p_pdf), h_inst, flags);
  path[slot + 3u * N] = vec4u(p_pixel, p_sample | (rnd_dim << 16u), oct_encode(select(p_from_n, vec3f(0.0, 0.0, 1.0), both)), end_word());
}
fn store_path() { store_ray(); path[slot + 4u * S.slots] = vec4u(p_own, p_n, to_half4(p_mean)); path[slot + 5u * S.slots] = vec4u(pack9e5(acc_d), pack9e5(acc_s), pack9e5(acc_m), p_cell); }
const BRANCHES = ${BRANCHES}u;
/// a second branch that is followed later: the mirror image of a pane
fn push_branch(org: vec3f, dir: vec3f, beta: vec3f, splits: u32) {
  let at = slot + (9u + 2u * p_pending) * S.slots; p_pending++;
  path[at] = vec4u(bitcast<vec3u>(org), pack2x16float(vec2f(p_width, p_spread))); path[at + S.slots] = vec4u(oct_encode(dir), end_word(), pack9e5(beta), flags_of() | (splits << 8u));
}
fn pop_branch() {
  p_pending--; let at = slot + (9u + 2u * p_pending) * S.slots; let a = path[at]; let b = path[at + S.slots]; let f = b.w;
  p_org = bitcast<vec3f>(a.xyz); let w = unpack2x16float(a.w); p_width = w.x; p_spread = w.y; p_dir = oct_decode(b.x); p_beta = unpack9e5(b.z);
  p_specular = (f & 4u) != 0u; p_primary = (f & 8u) != 0u; p_sharp = (f & 64u) != 0u; p_splits = (f >> 8u) & 3u; p_events = (f >> 12u) & 63u; p_bounces = (f >> 19u) & 31u; p_lit = f32((f >> 26u) & 31u) / 31.0;
  p_delta = true; p_mirrored = true; p_dist = 0.0; p_pdf = 0.0; p_state = RAY; ends(b.y);
}

/// eight running means in half floats. Rounded up or down by chance, so that small changes are not lost after many samples
fn means(old: vec4u, a: vec4f, b: vec4f, k: f32, r: u32) -> vec4u { let x = half4(old.xy); let y = half4(old.zw); return vec4u(rounded4(x + (a - x) * k, r), rounded4(y + (b - y) * k, r * 0x9E3779B9u)); }
fn sound(c: vec3f) -> vec3f { // no number: nothing
  return select(vec3f(0.0), c, abs(c) < vec3f(1e30)); }
fn limit(c: vec3f, on: bool) -> vec3f { let m = max3(c); if (on && S.limit > 0.0 && m > S.limit) { return c * (S.limit / m); } return c; }
fn tame() -> bool { return !p_specular && !p_learn; }
const TRUST = 8.0; // visits from which on a patch is taken for known by paths that learn
fn count(at: u32) { atomicAdd(&ctl.word[at + 4u], 1u); atomicAdd(&ctl.learned, 1u); }
/// a patch that waits: its number, share of the light here that arrives there
fn waiting(i: u32) -> vec2u { let w = path[slot + (9u + (i >> 1u)) * S.slots]; return select(w.zw, w.xy, (i & 1u) == 0u); }
fn wait(i: u32, v: vec2u) { let at = slot + (9u + (i >> 1u)) * S.slots; let w = path[at]; path[at] = select(vec4u(w.xy, v), vec4u(v, w.zw), (i & 1u) == 0u); }
/// for the patch at the last surface and up to six before it
fn teach(c: vec3f) { for (var i = 0u; i <= p_splits; i++) { var at = p_cell; var l = c; if (i > 0u) { let w = waiting(i - 1u); at = w.x; l *= unpack9e5(w.y); } learn(at, l); } }
/// light found by the path; share = part of it that left the first surface by its diffuse lobe
fn add_light(c: vec3f, share: vec3f, sharp: bool) { if (p_learn) { teach(c); return; } let d = c * share; acc_d += d; if (sharp) { acc_m += c - d; } else { acc_s += c - d; } }

// ---------------------------------------------------------------- light samples
var<private> q_n: u32; var<private> q_next: u32; // light samples of this visit; the first one has the place of the slot itself
fn enlist(at: u32, info: u32) {
  let k = (info >> 27u) & 3u; atomicStore(&ctl.word[S.at_list + atomicAdd(&ctl.samples, 1u)], at);
  if (k == K_MIRROR) { atomicStore(&ctl.word[S.at_list + S.slots + S.extra + atomicAdd(&ctl.walls, 1u)], at); }
}
/// info: share, kind and mark of the sample (see above)
fn enqueue(org: vec3f, len: f32, dir: vec3f, c: vec3f, info: u32) {
  let e0 = vec4u(bitcast<vec3u>(org), bitcast<u32>(len)); let e1 = vec2u(oct_encode(dir), info | flag(!p_specular, 31u)); let Q = queue_size(); q_n++;
  if (q_n == 1u) { queue[slot] = e0; queue[slot + Q] = vec4u(e1, pack9e5(c), NONE); return; }
  let j = atomicAdd(&ctl.extra, 1u);
  if (j < S.extra) {
    let at = S.slots + (atomicLoad(&ctl.pass_) & 1u) * S.extra + j;
    queue[at] = e0; queue[at + Q] = vec4u(e1, pack9e5(c), q_next); q_next = at; enlist(at, e1.y); return;
  }
  // no room: one of the two stands for both
  let was = unpack9e5(queue[slot + Q].z); let a = lum(was); let b = max(lum(c), 0.0);
  if (next_1d() * (a + b) < b) { queue[slot] = e0; queue[slot + Q] = vec4u(e1, pack9e5(c * ((a + b) / b)), NONE); } else { queue[slot + Q].z = pack9e5(was * ((a + b) / max(a, 1e-30))); }
}
fn queue_close() {
  p_queued = q_n > 0u;
  if (p_queued) { let at = slot + queue_size(); queue[at].w = q_next; enlist(slot, queue[at].y); }
}
fn gather() {
  if (!p_queued) { return; }
  let Q = queue_size(); var at = slot;
  for (var i = 0u; i < 16u && at != NONE; i++) {
    let e = queue[at + Q]; let info = e.y;
    if (((info >> 27u) & 3u) == K_DONE) { add_light(limit(sound(unpack9e5(e.z)), (info >> 31u) != 0u && !p_learn), unpack9(info), (info & 0x40000000u) != 0u); }
    at = e.w;
  }
  p_queued = false;
}

// ---------------------------------------------------------------- guides of the denoiser: first surface that is neither glass nor mirror
const LAMP = 8.0; // added to the roughness of things that shine: a mark for the denoiser
fn first_hit(diffuse: vec3f, specular: vec3f, n: vec3f, rough: f32) {
  let w = lum(p_beta); let at = slot + 7u * S.slots; let a = path[at]; let b = path[at + S.slots];
  let a0 = half4(a.xy) + vec4f(p_beta * diffuse, p_beta.x * specular.x); let a1 = half4(a.zw) + vec4f(p_beta.yz * specular.yz, select(1.0, 0.0, p_hit), rough * w); let b0 = half4(b.xy) + vec4f(vec3f(0.0), n.x * w); let b1 = half4(b.zw) + vec4f(n.yz * w, p_total * w, w);
  path[at] = vec4u(to_half4(a0), to_half4(a1)); path[at + S.slots] = vec4u(to_half4(b0), to_half4(b1)); p_hit = true;
}

// ---------------------------------------------------------------- a room with a view: what the eye sees outside has the exposure of a picture taken outside (render/exposure.js)
fn pocket(k: u32, p: vec2f) -> bool {
  var a = 0.0; var b = 1.0;
  for (var i = k; i < k + 3u; i++) { let v = S.notch[i]; let q = dot(v.xy, p) - v.z; if (v.w <= 0.0 && q <= 0.0) { return false; } if (v.w < 0.0) { a = max(a, v.w / (v.w - q)); } else if (q < 0.0) { b = min(b, v.w / (v.w - q)); } }
  return a < b;
}
fn here(p: vec3f) -> bool { for (var i = 0u; i < 8u; i++) { if (dot(S.hull[i].xy, p.xz) > S.hull[i].z) { return false; } } return !pocket(0u, p.xz) && !pocket(3u, p.xz); }
/// the first thing behind the glass: outside? What a pane or a mirror throws back keeps the exposure of the room
fn hold_back(p: vec3f) { if (p_primary && !p_mirrored && S.pull < 1.0) { if (!here(p)) { p_beta *= S.pull; } } }

// ---------------------------------------------------------------- events
fn escape() {
  let d = p_dir; let direct = p_bounces == 0u && !p_mirrored; if (p_primary && !p_mirrored) { p_beta *= S.pull; }
  if (direct && (S.flags & KEEP_SKY) != 0u) { let at = slot + 8u * S.slots; let b = path[at]; path[at] = vec4u(to_half4(half4(b.xy) + vec4f(p_beta, 0.0)), b.zw); return; }
  var c = sky_at(d, select(p_lit, max(p_lit, S.pane), p_mirrored));
  if (!p_delta) { c *= mis(p_pdf, env_pdf(d)); }
  add_light(limit(sound(p_beta * c), tame()), p_share, p_sharp);
  if (sun_hit(d) && !(p_mirrored && (S.flags & CAUSTICS) != 0u && !p_specular)) {
    var w = 1.0; if (!p_delta) { w = mis(p_pdf, sun_pdf()); }
    add_light(limit(sound(p_beta * S.sun_radiance * w), tame()), p_share, p_sharp);
  }
}
/// how the eye sees a lamp of a room: opal glass, a globe whose rim is warmer, a dish lit by the ring at its rim, a beam (uber_light.glsl.js, "emission"). As a source of light it stays the even one of the same flux
fn lamp_face(s: Surf, m: Row, l: vec3f, c: f32) -> vec3f {
  let own = select(0.0, mt(s.mat, 6u).z, mt(s.mat, 3u).x < -0.5); let x = max(c, 0.02); let opal = 0.51 + 0.85 * x * sqrt(x); var k = opal; var warm = 0.0;
  if (own < 0.0) { var q = clamp(s.uv.y / -own, 0.0, 1.0); q *= q; k = 0.147 + 0.235 * q + 4.41 * q * q * q * q * q; warm = 1.0 - q; }
  else if (own > 0.0) { let n = max(own, 1.0); if (n < 1.2) { warm = 0.4 - x * x; } else { k = 0.47 * (n + 1.0) * pow(x, n - 1.0) + 0.06 * opal; } }
  if (warm == 0.0) { return l * k; } let e = max(m.emit, vec3f(1e-6)); let t = pow(e / max3(e), vec3f(warm)); return l * t * (k * lum(e) / lum(e * t));
}
fn emitter(s: Surf, m: Row, front: bool) -> bool {
  let l = emission(m, s.office, front);
  if (max3(l) <= 0.0) { return false; }
  if (p_delta && m.beam < 0.0) { add_light(limit(sound(p_beta * lamp_face(s, m, l, abs(dot(s.ng, p_dir)))), tame()), p_share, p_sharp); return true; }
  var w = beam_gain(m.beam, abs(dot(s.ng, p_dir)));
  if (!p_delta && s.lamp != 0u) { let start = s.p - p_dir * p_dist; w *= mis(p_pdf, lamp_pdf(lamp_of(s.lamp - 1u), start, p_dir, p_dist) * lamp_pmf(start, p_from_n, s.lamp - 1u) ); }
  add_light(limit(sound(p_beta * l * w), tame()), p_share, p_sharp); return true;
}

// ---------------------------------------------------------------- what the ray has found: a surface to scatter at
const END = 0u; const GO = 1u; const SCATTER = 2u; // the branch is over; it goes on with p_org, p_dir; it goes on at the surface described here
/// The clear coat. Few surfaces have one, so its numbers do not wait in registers: they are read from the record where they are needed (row 1: direction the path came from)
struct Coat { f: Frame, wo: vec3f, alpha: f32, ior: f32, much: f32 }
fn coat_of(b: Bsdf) -> Coat {
  let N = S.slots; let at = slot + REC * N; let r = path[at + 2u * N]; let rough = clamp(unpack2x16float(r.x).y, MIN_ROUGH, 1.0); var c = Coat(b.fr, b.wo, rough * rough, 1.5, unpack4x8unorm(r.y).z);
  if (b.more) { let e = path[at + 4u * N].xy; c.ior = unpack2x16float(e.x).y; c.much *= unpack4x8unorm(e.y).y; c.f = frame(oct_decode(path[at + 3u * N].y)); let w = to_local(c.f, -oct_decode(path[slot + N].x)); c.wo = normalize(vec3f(w.xy, max(w.z, 1e-4))); }
  return c;
}
/// Light from one direction reaches between the grains of a relief or it does not: no even dimming as for the light of a whole room (sun, uber_light.glsl.js). Factors for the diffuse part, for the mirror image; share of the grains it reaches
struct Grain { d: vec3f, s: f32, k: f32 }
fn grain_of(b: Bsdf, c: f32) -> Grain {
  if (!b.more) { return Grain(vec3f(1.0), 1.0, 1.0); }
  let at = slot + (REC + 3u) * S.slots; let w = unpack4x8unorm(path[at + S.slots].y); if (w.z >= 1.0) { return Grain(vec3f(1.0), 1.0, 1.0); }
  return Grain(w.y / max(unpack10(path[at].w), vec3f(0.01)), w.y / max(w.x, 0.01), clamp(c + 2.0 * w.z * w.z - 1.0, 0.0, 1.0));
}
var<private> j_s: Surf; var<private> j_ng: vec3f; var<private> j_ns: vec3f; var<private> j_look: Look; var<private> j_cover: u32; var<private> j_shines: bool; var<private> j_front: bool; var<private> j_leaf: bool; var<private> j_more: bool;
fn plain(base: vec3f, rough: f32, spec: f32, trans: f32, n: vec3f, cover: u32) { j_look = look_of(base, rough, 0.0, spec, 0.0, 0.05, 0.0, trans); j_ns = n; j_cover = cover; j_shines = false; }

/// Thin glass: mirror and / or pass
fn pane(m: Row) -> u32 {
  let s = j_s; let ng = j_ng; let front = j_front; let d = p_dir; p_events++;
  if (p_events > 60u) { return END; }
  var g = glass_of(m.glass); var n = select(-s.ns, s.ns, front); var inner = n; var k = 0.0;
  if (s.pane != 0u) { // every pane is a slightly different mirror
    let q = tf(S.at_panes + s.pane - 1u); let side = select(-1.0, 1.0, front); let z = glass_slopes(g, s.uv, q);
    let e = normalize(cross(select(vec3f(0.0, 1.0, 0.0), vec3f(0.0, 0.0, -1.0), abs(s.ng.y) > 0.99), s.ng)); let f = cross(s.ng, e);
    n = normalize(s.ng - e * z.x - f * z.y) * side; inner = normalize(s.ng - e * z.z - f * z.w) * side; g.r_front = glass_shade(g, q); k = glass_marking(g, s.uv, q);
  }
  var m_n = n; if (-dot(n, d) < 1e-3) { n = ng; }
  var o = glass_rt(g, -dot(n, d), front);
  if (s.pane != 0u && g.ghost > 0.0) { if (next_1d() < g.ghost * o.t.y / g.t.y) { m_n = inner; } } // second image, from the inner sheet
  var spot = false; if (k > 0.0) { spot = next_1d() < k; }
  if (spot) { o.r *= FROST_MIRROR; o.t *= FROST_AHEAD + FROST_AROUND; }
  var r = mirror(-d, m_n); if (dot(r, ng) < 1e-4) { r = mirror(-d, ng); }
  let solid = max3(g.backing) > 0.0; let org = s.p + ng * s.err;
  if (p_specular && p_splits > 0u && p_pending < BRANCHES && max3(p_beta * o.r) > 0.004) { p_splits--; push_branch(org, r, p_beta * o.r, p_splits); p_beta *= o.t; } // follow both
  else {
    let wr = lum(p_beta * o.r); let wt = lum(p_beta * o.t) * select(1.0, max(lum(g.backing), 0.05), solid);
    if (wr + wt <= 0.0) { return END; }
    let q = clamp(wr / (wr + wt), 0.02, 0.98);
    if (next_1d() < q) { p_beta *= o.r / q; p_org = org; p_dir = r; p_delta = true; p_dist = 0.0; p_mirrored = true; return GO; }
    p_beta *= o.t / (1.0 - q);
  }
  if (solid) { hold_back(s.p); return SCATTER; }
  var w = d;
  if (spot) { // frosted: scatters evenly to both sides, or goes on within a narrow cone
    if (next_1d() * (FROST_AHEAD + FROST_AROUND) < FROST_AROUND) { return SCATTER; }
    let u = next_2d(); let f = frame(d); let sc = sincos_tau(u.y); w = normalize(d + (f.t * sc.y + f.b * sc.x) * (FROST_CONE * sqrt(u.x))); if (dot(w, ng) > -1e-3) { w = d; }
  }
  p_org = s.p - ng * s.err; p_dir = w; return GO;
}

fn appearance(s: Surf, m: Row, n: vec3f, width: f32) -> Shaded { var own = S.at_app == 0u; if (!own) { own = mt(s.mat, 2u).y <= 0.5; } var r: Shaded; if (own) { r = look_at(s, m, n, width); } else { r = app_look(s, m, n, -p_dir, width); } return r; }
/// the surface at the end of the ray: j_s, its side j_front, geometric normal j_ng on that side; returns its material
fn touch() -> Row { along(); return ground(); }
fn along() { p_dist += h_t; p_total += h_t; p_width += p_spread * h_t; h_t = 0.0; }
fn ground() -> Row {
  let s = surface_at(h_tri, h_inst, p_org, p_dir); j_front = dot(s.ng, p_dir) < 0.0; j_ng = select(-s.ng, s.ng, j_front); j_s = s; j_cover = 0u; j_shines = false; return row(s.mat);
}
fn outward() -> vec3f { return select(-j_s.ns, j_s.ns, j_front); }
/// \`events\`: nothing, glass or a lamp. SCATTER: what stands there is a surface as well, for \`seen\` or \`unseen\`
fn meet() -> u32 {
  if (h_tri == NONE) { escape(); return END; }
  let m = touch(); let s = j_s;
  if (m.glass != 0u) {
    if (!j_front && max3(bitcast<vec3f>(table[S.at_glass + 5u * (m.glass - 1u) + 3u].xyz)) > 0.0) { hold_back(s.p); return SCATTER; }
    if (s.closed && !j_front) { p_org = s.p - j_ng * s.err; p_events++; return select(END, GO, p_events < 60u); } // far side of a modelled pane: its near side already did everything
    return pane(m);
  }
  hold_back(s.p); _ = emitter(s, m, j_front);
  if (max3(m.avg * s.tint) < 0.02) { if (p_primary) { first_hit(vec3f(0.0), vec3f(0.0), outward(), LAMP); } return END; } // a black lamp reflects nothing worth following
  return SCATTER;
}
/// what remains of glass that has passed \`events\`: paint on the back of a spandrel panel, its sheet metal seen from behind, a frosted spot
fn paint(m: Row) {
  let g = glass_of(m.glass);
  if (max3(g.backing) <= 0.0) { plain(vec3f(1.0), 1.0, 0.0, 0.5, outward(), 0u); } else if (j_front) { plain(g.backing, 0.6, 0.0, 0.0, outward(), m.glass); } else { plain(vec3f(0.5), 0.7, 0.5, 0.0, j_ng, 0u); }
}

// ---------------------------------------------------------------- the surface on its way from one kernel to the next
/// colours from 0 to 1, finer steps in the dark
fn pack11(c: vec3f) -> u32 { let q = vec3u(sqrt(clamp(c, vec3f(0.0), vec3f(1.0))) * vec3f(2047.0, 2047.0, 1023.0) + 0.5); return q.x | (q.y << 11u) | (q.z << 22u); }
fn unpack11(e: u32) -> vec3f { let c = vec3f(f32(e & 2047u), f32((e >> 11u) & 2047u), f32(e >> 22u)) / vec3f(2047.0, 2047.0, 1023.0); return c * c; }
const REC = ${RECORD}u; const LIT = ${LIGHT}u;
/// 0 point, its error   1 geometric normal, shading normal, base colour, cover | 28 shines | 29 front | 30 the last two rows are there | 31 lets light through   2 roughness of the surface and of its coat, metal, specular, coat, sheen, start of
/// shadow rays - point, share that goes through   3 direction of brushing, normal of the coat, light let through, what the relief leaves of diffuse light   4 anisotropy, refraction of the coat, what is left of mirror image and coat, micro
fn put_record() {
  let N = S.slots; let at = slot + REC * N; let q = j_look; let ns = facing(); let lift = j_s.shadow_p - j_s.p; let coat_n = any(q.nc != vec3f(0.0)); let all_ = coat_n || any(q.glow != vec3f(0.0)) || q.ior != 1.5;
  path[at] = vec4u(bitcast<vec3u>(j_s.p), bitcast<u32>(j_s.err)); path[at + N] = vec4u(oct_encode(j_ng), oct_encode(ns), pack11(q.base), j_cover | flag(j_shines, 28u) | flag(j_front, 29u) | flag(all_, 30u) | flag(q.trans > 0.0 || any(q.glow > vec3f(0.0)), 31u));
  path[at + 2u * N] = vec4u(pack2x16float(vec2f(q.rough, q.coat_rough)), pack4x8unorm(vec4f(q.metal, q.spec, q.coat, q.sheen)), pack2x16float(lift.xy), pack2x16float(vec2f(lift.z, q.trans)));
  if (all_) { path[at + 3u * N] = vec4u(oct_encode(select(frame(ns).t, q.tan, any(q.tan != vec3f(0.0)))), oct_encode(select(ns, q.nc, coat_n)), pack9e5(q.glow), pack10(q.dim)); path[at + 4u * N] = vec4u(pack2x16float(vec2f(q.aniso, q.ior)), pack4x8unorm(vec4f(q.dim_s, q.dim_c, q.micro, 0.0)), 0u, 0u); }
}
fn get_record() {
  let N = S.slots; let at = slot + REC * N; let a = path[at]; let b = path[at + N]; let c = path[at + 2u * N]; let l = unpack2x16float(c.w); let r = unpack2x16float(c.x); let k = unpack4x8unorm(c.y);
  j_s.p = bitcast<vec3f>(a.xyz); j_s.err = bitcast<f32>(a.w); j_s.shadow_p = j_s.p + vec3f(unpack2x16float(c.z), l.x); j_ng = oct_decode(b.x); j_ns = oct_decode(b.y); j_cover = b.w & 0xfffffffu; j_shines = (b.w & 0x10000000u) != 0u; j_front = (b.w & 0x20000000u) != 0u; j_leaf = (b.w & 0x80000000u) != 0u; j_more = (b.w & 0x40000000u) != 0u;
  j_look = look_of(unpack11(b.z), r.x, k.x, k.y, k.z, r.y, k.w, l.y);
  if (j_more) { let d = path[at + 3u * N]; let e = path[at + 4u * N]; let v = unpack2x16float(e.x); let w = unpack4x8unorm(e.y); j_look.tan = oct_decode(d.x); j_look.nc = oct_decode(d.y); j_look.glow = unpack9e5(d.z); j_look.dim = unpack10(d.w); j_look.aniso = v.x; j_look.ior = v.y; j_look.dim_s = w.x; j_look.dim_c = w.y; j_look.micro = w.z; }
}

/// \`aim\`: where light may come from, chosen before the surface itself is looked at: a point of the sun, of the sky, of a lamp. Random numbers in the order of rt-core
@compute @workgroup_size(64) fn aim(@builtin(global_invocation_id) id: vec3u) {
  let front = atomicLoad(&ctl.front); if (id.x >= front + atomicLoad(&ctl.back)) { return; } slot = atomicLoad(&ctl.word[place_of(2u, select(S.slots - 1u + front - id.x, id.x, id.x < front))]);
  let N = S.slots; let f = path[slot + 2u * N].w; let d = path[slot + 3u * N].xy; p_learn = (f & 0x1000000u) != 0u; rnd_pixel(vec2u(d.x % S.width, d.x / S.width), d.y & 0xffffu, S.log2_spp, path_seed(), d.y >> 16u);
  var sun = 0u; var sky = vec2u(0u); var look = vec2u(0u); var lamp = vec4u(0u); var wall = 0u; var x = 0u;
  if (S.sun_on != 0u) { sun = oct_encode(sun_sample(next_2d())); if (S.mirrors > 1u && (S.flags & CAUSTICS) != 0u) { wall = min(u32(next_1d() * f32(S.mirrors)), S.mirrors - 1u); } }
  if (S.sky_on != 0u) { let q = env_sample(next_2d()); if (q.pdf > 0.0) { sky = vec2u(oct_encode(q.dir), bitcast<u32>(q.pdf)); look = vec2u(pack9e5(sky_at(q.dir, 1.0)), pack9e5(sky_at(q.dir, 0.0))); } }
  if (S.lights > 0u) {
    let u = next_2d(); let c = next_1d(); let at = slot + REC * N; let q = path[at + N]; let l = lamp_sample(bitcast<vec3f>(path[at].xyz), select(oct_decode(q.y), vec3f(0.0), (q.w & 0x80000000u) != 0u), c, u);
    if (l.ok) { lamp = vec4u(oct_encode(l.dir), bitcast<u32>(l.dist), bitcast<u32>(l.pdf), pack9e5(l.radiance)); }
  }
  if (((f >> 19u) & 31u) >= S.full_nee) { x = bitcast<u32>(next_1d()); }
  let at = slot + LIT * N; path[at] = vec4u(sun, sky, x); path[at + N] = lamp; path[at + 2u * N] = vec4u(look, wall, 0u); path[slot + 3u * N].y = (d.y & 0xffffu) | (rnd_dim << 16u);
}

/// Light samples and next direction at an opaque surface. The steps sun, sky, lamp, façades that mirror the sun, next direction share one evaluation of the surface.
/// The first surfaces (full_nee) send a ray for every kind of light, later ones a single ray in total, mostly for the strongest.
fn scatter() -> u32 {
  let p = j_s.p; let err = j_s.err; let ng = j_ng; let first = p_primary; let b = bsdf_new(j_look, j_ns, ng, -p_dir, j_cover, j_more);
  if (first) {
    first_hit(min(b.diff + b.trans, vec3f(1.0)), min(b.spec_albedo, vec3f(1.0)), j_ns, max(select(j_look.rough, min(j_look.rough, j_look.coat_rough), b.p.x > 0.05), 0.045) + select(0.0, LAMP, j_shines));
    p_sharp = (b.p.x > 0.0 && b.coat_alpha < MIRROR) || (b.p.y > 0.0 && b.alpha < MIRROR);
  }
  let dull = max(p_lit, smoothstep(0.25, 0.6, sqrt(select(b.alpha, min(b.alpha, b.coat_alpha), b.p.x > 0.05)))); // is a reflection here an image, or only light?
  p_org = vec3f(0.0); p_dir = vec3f(0.0); p_from_n = vec3f(0.0); p_pdf = 0.0; p_dist = 0.0; h_t = 0.0; h_tri = NONE; h_inst = 0u; // over and done with
  let each = p_bounces < S.full_nee; let walls = select(0u, S.mirrors, S.sun_on != 0u && (S.flags & CAUSTICS) != 0u); let last = 3u + select(min(walls, 1u), walls, each);
  let at = slot + LIT * S.slots; let a = path[at]; var x = bitcast<f32>(a.w); var sum = 0.0; var go = END;
  var k_c = vec3f(0.0); var k_w = 1.0; var k_dir = 0u; var k_len = 0.0; var k_share = 0u; var k_wall = false; // the candidate that is kept
  for (var i = 0u; i <= last; i++) {
    var dir = vec3f(0.0); var c = vec3f(0.0); var pl = 0.0; var len = FAR; let next = i == last;
    if (next) { let u = next_2d(); dir = bsdf_dir(b, u, next_1d()); }
    else if (i == 0u) { if (S.sun_on != 0u && (j_leaf || dot(S.sun_dir, ng) > -0.01)) { dir = oct_decode(a.x); pl = sun_pdf(); c = S.sun_radiance / pl; } }
    else if (i == 1u) { pl = bitcast<f32>(a.z); if (pl > 0.0) { dir = oct_decode(a.y); c = vec3f(1.0 / pl); } }
    else if (i == 2u) { let l = path[at + S.slots]; pl = bitcast<f32>(l.z); if (pl > 0.0) { dir = oct_decode(l.x); len = bitcast<f32>(l.y); c = unpack9e5(l.w) / pl; } }
    else { // all panes of a façade share a normal, so the mirrored sun is a direction. One ray for all façades together: most of them stand behind something, and a ray for each left no room for the sun itself
      let j = select(path[at + 2u * S.slots].z, i - 3u, each); let f = table[S.at_mirrors + j]; let fn_ = bitcast<vec3f>(f.xyz); let to_sun = oct_decode(a.x); let cs = dot(to_sun, fn_); let d = -mirror(to_sun, fn_);
      if (cs >= 0.01 && (j_leaf || dot(d, ng) > 0.0)) { dir = d; len = f32(j); c = S.sun_radiance * glass_rt(glass_of(f.w + 1u), cs, true).r * (select(f32(walls), 1.0, each) / sun_pdf()); }
    }
    if (any(dir != vec3f(0.0))) {
      var e = bsdf_eval(b, dir, i == 0u);
      if (i == 1u) { let l = path[at + 2u * S.slots].xy; let even = unpack9e5(l.x); let g = max(e.f - e.fd, vec3f(0.0)) * mix(unpack9e5(l.y), even, dull); e.fd *= even; e.f = e.fd + g; } // a smooth surface shows the sky as the eye sees it
      let part = select(vec3f(0.0), e.fd / max(e.f, vec3f(1e-30)), e.f > vec3f(0.0));
      if (next) {
        if (e.pdf > 1e-12 && max3(e.f) > 0.0) {
          if (first) { p_share = part; }
          p_lit = mix(dull, 1.0, clamp(lum(p_beta * e.fd) / max(lum(p_beta * e.f), 1e-30), 0.0, 1.0));
          p_beta *= e.f / e.pdf; go = GO;
          if (p_bounces >= S.roulette) { let k = clamp(max3(p_beta), 0.05, 0.97); if (next_1d() >= k) { go = END; } p_beta /= k; }
          p_org = p + ng * select(err, -err, dot(dir, ng) < 0.0); p_dir = dir; p_pdf = e.pdf; p_delta = false; p_from_n = select(b.fr.n, vec3f(0.0), j_leaf); p_bounces++;
          p_mirrored = false; p_primary = false; p_specular = p_specular && e.pdf > 3000.0; p_spread = max(p_spread, min(0.12 / sqrt(e.pdf), 0.35));
        }
        break;
      }
      c = sound(p_beta * e.f * c * select(1.0, mis(pl, e.pdf), pl > 0.0)); let w = max(lum(c), 0.0);
      if (w > 0.0) { // keep one of all candidates so far, each as often as it is bright
        sum += w; let k = w / sum;
        if (x < k) { x = x / k; k_c = c; k_w = w; k_dir = oct_encode(dir); k_len = len; k_wall = i > 2u; k_share = pack9(select(p_share, part, first)); } else { x = (x - k) / (1.0 - k); }
      }
    }
    if (((each && i < 3u) || i + 1u == last) && sum > 0.0) {
      var to = oct_decode(k_dir); let up = dot(to, ng) >= 0.0; let l = path[slot + (REC + 2u) * S.slots].zw; let org = p + select(vec3f(0.0), vec3f(unpack2x16float(l.x), unpack2x16float(l.y).x), up && j_front) + ng * select(-err, err, up);
      if (!k_wall && k_len < FAR) { let t = p + to * k_len - org; let l = length(t); to = t / l; k_len = l * 0.9999 - 2.0 * err; } // aim at the chosen point of the lamp from the lifted origin and stop just short of it
      let sun = first && i == 0u; // the sun itself is no noise: its edges are never smoothed
      enqueue(org, k_len, to, k_c * (sum / k_w), select(k_share, 0u, sun) | (select(K_SHADOW, K_MIRROR, k_wall) << 27u) | flag(p_sharp || sun, 30u)); sum = 0.0;
    }
  }
  return go;
}
/// Is the light of this surface known? Then the path of a picture ends here. Sharp reflections and close corners need more than patches: they go on. kept: the look of the surface waits in its record
fn known(kept: bool) -> bool {
  let show = (S.flags & SHOW) != 0u; let image = p_specular && (S.flags & EARLY) != 0u; // in the first pictures what mirrors show is lit by the memory as well: soft shadows there for a moment instead of grain
  if (S.cell_mask == 0u || p_learn || ((p_primary || (p_specular && !image) || p_bounces < S.after) && !show)) { return false; }
  let p = j_s.p; let edge = cell_edge(p); if (p_width < 0.5 * edge && !show && !image) { return false; }
  let u = next_2d(); let f = frame(j_ng); let q = p + (f.t * (u.x - 0.5) + f.b * (u.y - 0.5)) * edge; // chance blurs the borders of the patches
  var e = recall(q, j_ng, edge); if (e.w < S.least) { e = recall(p, j_ng, edge); if (e.w < S.least) { return false; } }
  if (kept) { get_record(); } let b = shares_at(j_look, facing(), -p_dir); if (image && lum(b.spec) > lum(b.diff)) { return false; } var c = (b.diff + b.spec) * e.xyz;
  if (max3(b.trans) > 0.0) { let o = recall(q, -j_ng, edge); if (o.w < S.least) { return false; } c += b.trans * o.xyz; }
  add_light(limit(sound(p_beta * c), true), p_share, p_sharp); return true;
}
/// everything these visits had to say has been added
fn visited() { if (p_cell != NONE) { count(p_cell); p_cell = NONE; } for (var i = 0u; i < p_splits; i++) { count(waiting(i).x); } p_splits = 0u; }
/// A path that learns: this surface shines on the one before, then its own patch is the next to receive light. As long as a surface is not known well the path itself brings its light to all patches before it.
/// It ends by chance, as often as the surface is dark, and those that go on stand for the others: so nothing is missing in any patch, not even in the first visits. false: over
fn visit() -> bool {
  let edge = cell_edge(j_s.p);
  if (p_cell != NONE || p_splits > 0u) {
    let b = shares_at(j_look, facing(), -p_dir); let e = recall(j_s.p, j_ng, edge); var t = p_beta * (b.diff + b.spec); if (max3(b.trans) > 0.0) { teach(sound(p_beta * b.trans * recall(j_s.p, -j_ng, edge).xyz)); }
    if (e.w >= TRUST) { teach(sound(t * e.xyz)); visited(); if (p_bounces >= S.chain) { return false; } }
    else {
      if (p_bounces >= 28u) { return false; }
      if (p_splits == 6u) { return true; } // no room for another patch: from here on an ordinary path, whose light is for those that wait
      let k = clamp(max3(t), 0.05, 1.0); if (k < 1.0 && next_1d() >= k) { return false; } t /= k;
      for (var i = 0u; i < p_splits; i++) { let w = waiting(i); wait(i, vec2u(w.x, pack9e5(unpack9e5(w.y) * t))); }
      if (p_cell != NONE) { wait(p_splits, vec2u(p_cell, pack9e5(t))); p_splits++; p_cell = NONE; }
    }
  }
  p_cell = cell_claim(j_s.p, j_ng, edge); if (p_cell == NONE) { atomicAdd(&ctl.lost, 1u); }
  j_look = look_of(vec3f(1.0), 0.5, 0.0, 0.0, 0.0, 0.05, 0.0, 0.0); p_beta = vec3f(1.0); p_share = vec3f(1.0); return true;
}
/// shading normals must not look away from the viewer
fn facing() -> vec3f { let c = dot(j_ns, -p_dir); return select(j_ns, unit(j_ns - p_dir * (0.02 - c), j_ng), c < 0.02); }

// ---------------------------------------------------------------- begin and end of a path
/// importance samples a smooth filter 1.6 pixels wide
fn tent(u: f32) -> f32 { let x = 2.0 * u; return 0.8 * select(1.0 - sqrt(max(2.0 - x, 0.0)), sqrt(x) - 1.0, x < 1.0); }
fn odd_bits(a: u32) -> u32 { var x = a & 0x55u; x = (x | (x >> 1u)) & 0x33u; return (x | (x >> 2u)) & 0x0fu; }
fn start(x: u32, y: u32) {
  let u = next_2d(); let q = vec2f(f32(x) + 0.5 + tent(u.x), f32(y) + 0.5 + tent(u.y)); let v = vec2f(2.0 * q.x / f32(S.width) - 1.0, 1.0 - 2.0 * q.y / f32(S.height)) + S.shift;
  let d = S.cam_z + S.cam_x * v.x + S.cam_y * v.y; p_org = S.cam_pos; p_dir = normalize(d);
  if (S.aperture > 0.0) { let l = to_disc(next_2d()) * S.aperture; let o = normalize(S.cam_x) * l.x + normalize(S.cam_y) * l.y; p_org += o; p_dir = normalize(d * S.focus - o); }
  p_beta = vec3f(1.0); p_pdf = 0.0; p_delta = true; p_from_n = vec3f(0.0); p_dist = 0.0; p_total = 0.0; p_width = 0.0; p_spread = S.cone; p_bounces = 0u; p_events = 0u; p_splits = S.splits; p_pending = 0u; p_lit = 0.0;
  p_hit = false; p_specular = true; p_primary = true; p_mirrored = false; p_sharp = true; p_queued = false; p_share = vec3f(0.0); acc_d = vec3f(0.0); acc_s = vec3f(0.0); acc_m = vec3f(0.0); p_cell = NONE; p_state = RAY;
  if (p_learn) { p_specular = false; p_primary = false; p_sharp = false; p_splits = 0u; p_bounces = 1u; }
}
/// a pixel for this slot: 8 x 8 tiles from left to right, eight rows at a time
fn claim() -> bool {
  for (var tries = 0u; tries < 16u; tries++) {
    let k = atomicAdd(&ctl.next, 1u); if (k >= S.until) { break; }
    let tile = k >> 6u; let x = (tile % S.tiles) * 8u + odd_bits(k & 63u); let y = (tile / S.tiles) * 8u + odd_bits((k & 63u) >> 1u);
    if (x >= S.width || y % S.turn >= S.height) { continue; }
    p_own = y * S.width + x; p_n = 0u; p_mean = vec4f(0.0); path[slot + 6u * S.slots] = vec4u(0u); path[slot + 7u * S.slots] = vec4u(0u); path[slot + 8u * S.slots] = vec4u(0u); return true;
  }
  p_own = NONE; return false;
}
/// paths per pixel and number of the first one in the sweep that a pixel belongs to
fn sweep_of(own: u32) -> vec2u { return select(S.sweeps.zw, S.sweeps.xy, ((own / S.width / S.turn) & 1u) == 0u); }
var<private> p_new = false; // this slot begins another path. That happens in one place at the end of a kernel, so that the compiler gets the code for it once: Metal needs a second for 5000 operations
fn begin_path() {
  var x = 0u; var y = 0u; p_learn = false;
  if (S.learn > 0u) { // some paths learn: any point of the picture
    let h = hash2(slot, atomicLoad(&ctl.pass_)); if ((h & 255u) < S.learn) { p_learn = true; let r = hash(h ^ 0x6a09e667u); x = (h >> 8u) % S.width; y = (r >> 16u) % S.height; p_sample = r & 0xffffu; }
  }
  if (!p_learn) {
    if (p_own == NONE) { if (!claim()) { p_state = IDLE; return; } }
    x = p_own % S.width; y = (p_own / S.width) % S.turn; p_sample = sweep_of(p_own).y + p_n;
  }
  p_pixel = y * S.width + x; rnd_pixel(vec2u(x, y), p_sample, S.log2_spp, path_seed(), 0u); start(x, y);
}
fn finish() {
  p_new = true; if (p_learn) { visited(); return; }
  p_n++; let k = 1.0 / f32(p_n); let r = hash2(p_own, p_sample ^ 0x5bd1e995u); let d = acc_d * S.gain; let s = acc_s * S.gain; let at = slot + 6u * S.slots;
  let m = means(path[at], vec4f(d, sq(lum(d))), vec4f(s, sq(lum(s))), k, r); p_mean = half4(rounded4(p_mean + (vec4f(acc_m * S.gain, 0.0) - p_mean) * k, r >> 5u)); atomicAdd(&ctl.done, 1u);
  if (p_n >= sweep_of(p_own).x) { // all paths of this pixel are over
    let row = p_own / S.width; let i = (row % S.rows) * S.width + p_own % S.width; let P = S.width * S.rows; let n = f32(p_n); let a = path[slot + 7u * S.slots]; let b = path[slot + 8u * S.slots];
    film[i] = bitcast<vec4u>(vec4f((half4(m.xy).xyz + half4(m.zw).xyz + p_mean.xyz) * (n / S.gain), n)); film[i + P] = m;
    film[i + 2u * P] = vec4u(to_half4(half4(a.xy) * k), to_half4(half4(a.zw) * k)); film[i + 3u * P] = vec4u(to_half4(half4(b.xy) * k), to_half4(half4(b.zw) * k));
    atomicAdd(&ctl.bands[(row >> 3u) % ${BANDS}u], 1u); p_own = NONE;
  } else { path[at] = m; }
}

/// on to \`onward\`, or this branch of the path is over
fn hand_on(eye: bool) { if (eye) { atomicStore(&ctl.word[place_of(2u, atomicAdd(&ctl.front, 1u))], slot); } else { atomicStore(&ctl.word[place_of(2u, S.slots - 1u - atomicAdd(&ctl.back, 1u))], slot); } }
fn spent() -> bool { return p_bounces > S.bounces && !p_learn; } // this ray only looked for light sources

@compute @workgroup_size(64) fn events(@builtin(global_invocation_id) id: vec3u) {
  if (id.x >= atomicLoad(&ctl.events)) { return; } slot = atomicLoad(&ctl.word[place_of(0u, id.x)]); load_path();
  if (p_state == IDLE) { p_new = true; if (p_own == 0u) { p_own = NONE; } } // a slot that has never begun is empty
  else {
    gather(); var what = END; if (p_state == RAY) { what = meet(); }
    if (what == SCATTER) { p_state = SPOT; put_surface(slot, p_specular); } else if (what == END) { if (p_pending > 0u) { pop_branch(); } else { finish(); } }
  }
  if (p_new) { begin_path(); } store_path();
}
@compute @workgroup_size(64) fn seen(@builtin(global_invocation_id) id: vec3u) {
  if (id.x >= atomicLoad(&ctl.seen)) { return; } slot = atomicLoad(&ctl.word[place_of(1u, id.x)]);
  { // first the surface alone: what is known of the path stays in memory meanwhile
    let N = S.slots; let a = path[slot]; let b = path[slot + N]; let w = unpack2x16float(a.w); p_org = bitcast<vec3f>(a.xyz); p_dir = oct_decode(b.x); h_tri = b.w; h_inst = path[slot + 2u * N].z; let m = ground();
    if (m.glass != 0u) { paint(m); } else { let x = appearance(j_s, m, outward(), w.x + w.y * bitcast<f32>(b.z)); j_look = x.look; j_ns = x.ns; if (max3(m.emit) > 0.0) { j_shines = max3(emission(m, j_s.office, j_front)) > 0.0; } }
    put_record();
  }
  load_path(); p_learn = false; /* those paths never come here */ along(); gather(); if (p_state != SPOT) { hold_back(j_s.p); } p_state = RAY; var over = false; let only = (S.flags >> 8u) & 7u;
  if (only != 0u) { get_record(); var c = j_look.base; if (only == 2u) { c = j_ns * 0.5 + 0.5; } else if (only == 3u) { c = vec3f(j_look.rough); } else if (only == 4u) { c = vec3f(f32(j_s.mat)); } add_light(c, vec3f(0.0), true); over = true; }
  else { over = known(true) || spent(); }
  if (!over) { hand_on(true); } else if (p_pending > 0u) { pop_branch(); } else { p_state = WAIT; }
  store_path();
}
@compute @workgroup_size(64) fn unseen(@builtin(global_invocation_id) id: vec3u) {
  if (id.x >= atomicLoad(&ctl.unseen)) { return; } slot = atomicLoad(&ctl.word[place_of(1u, S.slots - 1u - id.x)]); load_path(); gather(); p_state = RAY;
  let m = touch(); if (m.glass != 0u) { paint(m); } else { ${fine ? 'let x = appearance(j_s, m, outward(), p_width); j_look = x.look; j_ns = x.ns;' : 'j_ns = outward(); j_look = mean_look(j_s, m, j_ns);'} }
  if ((S.flags & REGULARIZE) != 0u) { j_look.rough = max(j_look.rough, 0.25); j_look.coat_rough = max(j_look.coat_rough, 0.25); }
  if (known(false) || (p_learn && !visit()) || spent()) { if (p_pending > 0u) { pop_branch(); } else { finish(); } } else { put_record(); hand_on(false); }
  if (p_new) { begin_path(); } store_path();
}
@compute @workgroup_size(64) fn onward(@builtin(global_invocation_id) id: vec3u) {
  let f = atomicLoad(&ctl.front); if (id.x >= f + atomicLoad(&ctl.back)) { return; } slot = atomicLoad(&ctl.word[place_of(2u, select(S.slots - 1u + f - id.x, id.x, id.x < f))]);
  load_ray(); get_record(); q_n = 0u; q_next = NONE; let go = scatter(); queue_close();
  if (go != GO) { if (p_pending > 0u) { pop_branch(); } else { p_state = WAIT; } }
  store_ray();
}
`;

/// Bookkeeping before every round. Numbers of pixels that were asked for but not yet to be had are given out again: `until` is the limit that held in the round before
export const begin = /* wgsl */ `
@compute @workgroup_size(1) fn begin() {
  atomicAdd(&ctl.pass_, 1u); atomicStore(&ctl.extra, 0u); atomicStore(&ctl.samples, 0u); atomicStore(&ctl.walls, 0u); atomicStore(&ctl.events, 0u); atomicStore(&ctl.seen, 0u); atomicStore(&ctl.unseen, 0u); atomicStore(&ctl.front, 0u); atomicStore(&ctl.back, 0u);
  atomicStore(&ctl.next, min(atomicLoad(&ctl.next), atomicLoad(&ctl.until))); atomicStore(&ctl.until, S.until);
}
`;

// how many groups of 64 the lists need: arguments of the indirect dispatches. Runs whenever a list has been made
export const INDIRECT = { mirrors: 0, shadows: 16, events: 32, seen: 48, unseen: 64, aim: 80, onward: 80 };
export const plan = /* wgsl */ `
@group(0) @binding(0) var<storage, read_write> counters: array<u32>;
@group(0) @binding(1) var<storage, read_write> groups: array<u32>; // for each kernel x, y, z, unused
fn need(at: u32, n: u32) { groups[at] = (n + 63u) / 64u; groups[at + 1u] = 1u; groups[at + 2u] = 1u; }
@compute @workgroup_size(1) fn plan() { need(0u, counters[5]); need(4u, counters[4]); need(8u, counters[11]); need(12u, counters[12]); need(16u, counters[13]); need(20u, counters[14] + counters[15]); counters[10] += counters[4]; }
`;

/// Next surface, and whose work it is
export const extend = /* wgsl */ `
@compute @workgroup_size(64) fn extend(@builtin(global_invocation_id) id: vec3u) {
  let i = id.x; let N = S.slots; if (i >= N) { return; } let c = path[i + 2u * N]; var plain = false;
  if ((c.w & 3u) == RAY) {
    let b = path[i + N]; let h = closest(bitcast<vec3f>(path[i].xyz), oct_decode(b.x), FAR); path[i + N] = vec4u(b.xy, bitcast<u32>(h.t), h.tri); path[i + 2u * N] = vec4u(c.xy, h.inst, c.w);
    if (h.tri != NONE) { let r = S.at_rows + 8u * mat_of(tris[h.tri >> 5u]); plain = table[r + 6u].y == 0u && all(table[r + 2u].xyz == vec3u(0u)); }
  }
  if (plain) { put_surface(i, (c.w & 4u) != 0u); } else { put_event(i); }
}
`;

export const shadows = /* wgsl */ `
@compute @workgroup_size(64) fn shadows(@builtin(global_invocation_id) id: vec3u) {
  if (id.x >= atomicLoad(&ctl.samples)) { return; } let at = listed(id.x, false); let Q = queue_size(); let e1 = queue[at + Q]; if (((e1.y >> 27u) & 3u) != K_SHADOW) { return; }
  let e0 = queue[at]; let tr = transmittance(bitcast<vec3f>(e0.xyz), oct_decode(e1.x), bitcast<f32>(e0.w));
  queue[at + Q] = vec4u(e1.x, (e1.y & ~(3u << 27u)) | (select(K_NONE, K_DONE, max3(tr) > 0.0) << 27u), pack9e5(unpack9e5(e1.z) * tr), e1.w);
}
`;

/// Sunlight by way of a façade: is the first thing in this direction a pane of it? Then the sample goes on from there towards the sun.
export const mirrors = /* wgsl */ `
@compute @workgroup_size(64) fn mirrors(@builtin(global_invocation_id) id: vec3u) {
  if (id.x >= atomicLoad(&ctl.walls)) { return; } let at = listed(id.x, true); let Q = queue_size(); let e1 = queue[at + Q];
  if (((e1.y >> 27u) & 3u) != K_MIRROR) { return; }
  let e0 = queue[at]; let o = bitcast<vec3f>(e0.xyz); let d = oct_decode(e1.x); let f = table[S.at_mirrors + u32(bitcast<f32>(e0.w))]; let n = bitcast<vec3f>(f.xyz);
  let h = closest(o, d, FAR); let rest = e1.y & ~(3u << 27u); queue[at + Q] = vec4u(e1.x, rest, e1.zw);
  if (h.tri == NONE) { return; }
  let s = surface_at(h.tri, h.inst, o, d); let k = table[S.at_rows + 8u * s.mat + 6u].y;
  if (k == 0u || dot(s.ng, n) <= 0.99996) { return; }
  let g = glass_of(f.w + 1u); var tint = vec3f(1.0); if (any(glass_of(k).r_front != g.r_front)) { return; }
  if (s.pane != 0u) { var q = g; q.r_front = glass_shade(g, tf(S.at_panes + s.pane - 1u)); tint = glass_rt(q, -dot(d, n), true).r / glass_rt(g, -dot(d, n), true).r; }
  queue[at] = vec4u(bitcast<vec3u>(s.p + s.ng * s.err), bitcast<u32>(FAR)); queue[at + Q] = vec4u(oct_encode(d - n * (2.0 * dot(d, n))), rest | (K_SHADOW << 27u), pack9e5(unpack9e5(e1.z) * tint), e1.w);
}
`;
