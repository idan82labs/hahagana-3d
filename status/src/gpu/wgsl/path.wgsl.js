// The path tracer proper (engine/crates/rt-core/src/integrator.rs), cut into passes over a pool of paths: `shade` (surface, light samples, next direction),
// `mirrors` (sunlight by way of a façade), `shadows` (what arrives of the light samples), `extend` (next surface). A slot whose path is over starts the next one at once.
//
// Path (8 vec4 per slot, then 2 per branch that waits; arrays one after the other):
//   0 origin, width | spread   1 direction, distance since the last scattering   2 hit: t, triangle, instance   3 throughput, density of the direction
//   4 flags, pixel, sample | dimension << 16, normal at the last scattering   5 light over the diffuse lobe of the first surface, path length
//   6 over its rough reflection, share of the diffuse lobe   7 mirrored and directly seen light, share of the sky behind everything
// Light sample (3 vec4): origin, length   direction, share (27 bits) | kind << 27 | mirror-like << 30 | limited << 31   light, next sample of the same path
// Film (7 vec4 per pixel): sums of 5 + samples, 6 + square, 7 + square, albedo of the diffuse lobe + distance, of the reflection + roughness, normal + weight, sky + samples that hit
export const state = /* wgsl */ `
struct Control { pass_: atomic<u32>, next: atomic<u32>, base: atomic<u32>, extra: atomic<u32>, done: atomic<u32>, rays: atomic<u32>, shadow_rays: atomic<u32>, waiting: atomic<u32>, lock: array<atomic<u32>> }
@group(1) @binding(0) var<storage, read_write> path: array<vec4u>;
@group(1) @binding(1) var<storage, read_write> ctl: Control;
@group(1) @binding(2) var<storage, read_write> queue: array<vec4u>;
@group(1) @binding(3) var<storage, read_write> film: array<vec4f>;
const IDLE = 0u; const RAY = 1u; const WAIT = 2u; const FULL = 3u; // state of a slot: nothing, a ray under way, only light samples under way, film busy
const K_NONE = 0u; const K_SHADOW = 1u; const K_MIRROR = 2u; const K_DONE = 3u; // kinds of light samples
fn queue_size() -> u32 { return S.slots + 2u * S.extra; }
/// place of the i-th light sample of this pass (i >= slots: further ones), NONE = no such sample
fn queue_at(i: u32) -> u32 {
  if (i < S.slots) { return i; }
  if (i - S.slots >= min(atomicLoad(&ctl.extra), S.extra)) { return NONE; }
  return i + (atomicLoad(&ctl.pass_) & 1u) * S.extra;
}
`;

export const kernels = /* wgsl */ `
var<private> p_org: vec3f; var<private> p_dir: vec3f; var<private> p_beta: vec3f; var<private> p_pdf: f32; var<private> p_width: f32; var<private> p_spread: f32; var<private> p_dist: f32; var<private> p_total: f32;
var<private> p_state: u32; var<private> p_bounces: u32; var<private> p_events: u32; var<private> p_splits: u32; var<private> p_pending: u32; var<private> p_pixel: u32; var<private> p_sample: u32;
var<private> p_specular: bool; var<private> p_primary: bool; var<private> p_mirrored: bool; var<private> p_delta: bool; var<private> p_sharp: bool; var<private> p_queued: bool;
var<private> p_from_n: vec3f; var<private> p_share: vec3f; var<private> acc_d: vec3f; var<private> acc_s: vec3f; var<private> acc_m: vec3f; var<private> acc_sky: vec3f;
var<private> slot: u32;

fn flag(b: bool, bit: u32) -> u32 { return select(0u, 1u << bit, b); }
fn load_path() {
  let N = S.slots; let a = path[slot]; let b = path[slot + N]; let c = path[slot + 3u * N]; let f = path[slot + 4u * N]; let d = path[slot + 5u * N]; let e = path[slot + 6u * N]; let g = path[slot + 7u * N];
  p_org = bitcast<vec3f>(a.xyz); let w = unpack2x16float(a.w); p_width = w.x; p_spread = w.y; p_dir = bitcast<vec3f>(b.xyz); p_dist = bitcast<f32>(b.w); p_beta = bitcast<vec3f>(c.xyz); p_pdf = bitcast<f32>(c.w);
  p_state = f.x & 3u; p_specular = (f.x & 4u) != 0u; p_primary = (f.x & 8u) != 0u; p_mirrored = (f.x & 16u) != 0u; p_delta = (f.x & 32u) != 0u; p_sharp = (f.x & 64u) != 0u; p_queued = (f.x & 128u) != 0u;
  p_splits = (f.x >> 8u) & 3u; p_pending = (f.x >> 10u) & 3u; p_events = (f.x >> 12u) & 127u; p_bounces = (f.x >> 19u) & 31u; p_from_n = select(oct_decode(f.w), vec3f(0.0), (f.x & 0x80000000u) != 0u);
  p_pixel = f.y; p_sample = f.z & 0xffffu; acc_d = bitcast<vec3f>(d.xyz); p_total = bitcast<f32>(d.w); acc_s = bitcast<vec3f>(e.xyz); p_share = unpack10(e.w); acc_m = bitcast<vec3f>(g.xyz); acc_sky = unpack10(g.w);
  rnd_pixel(vec2u(p_pixel % S.width, p_pixel / S.width), p_sample, S.log2_spp, S.seed, f.z >> 16u);
}
fn store_path() {
  let N = S.slots; let both = all(p_from_n == vec3f(0.0));
  path[slot] = vec4u(bitcast<vec3u>(p_org), pack2x16float(vec2f(p_width, p_spread))); path[slot + N] = vec4u(bitcast<vec3u>(p_dir), bitcast<u32>(p_dist)); path[slot + 3u * N] = vec4u(bitcast<vec3u>(p_beta), bitcast<u32>(p_pdf));
  let flags = p_state | flag(p_specular, 2u) | flag(p_primary, 3u) | flag(p_mirrored, 4u) | flag(p_delta, 5u) | flag(p_sharp, 6u) | flag(p_queued, 7u) | (p_splits << 8u) | (p_pending << 10u) | (min(p_events, 127u) << 12u) | (p_bounces << 19u) | flag(both, 31u);
  path[slot + 4u * N] = vec4u(flags, p_pixel, p_sample | (rnd_dim << 16u), oct_encode(select(p_from_n, vec3f(0.0, 0.0, 1.0), both)));
  path[slot + 5u * N] = vec4u(bitcast<vec3u>(acc_d), bitcast<u32>(p_total)); path[slot + 6u * N] = vec4u(bitcast<vec3u>(acc_s), pack10(p_share)); path[slot + 7u * N] = vec4u(bitcast<vec3u>(acc_m), pack10(acc_sky));
}
/// a second branch that is followed later: the mirror image of a pane
fn push_branch(org: vec3f, dir: vec3f, beta: vec3f, splits: u32) {
  let at = slot + (8u + 2u * p_pending) * S.slots;
  path[at] = vec4u(bitcast<vec3u>(org), pack2x16float(vec2f(p_width, p_spread)));
  path[at + S.slots] = vec4u(oct_encode(dir), bitcast<u32>(p_total), bitcast<u32>(max3(beta)), pack10(beta / max3(beta)));
  path[slot + (14u + p_pending) * S.slots] = vec4u(bitcast<vec3u>(dir), flag(p_specular, 2u) | flag(p_primary, 3u) | flag(p_sharp, 6u) | (splits << 8u) | (p_events << 12u) | (p_bounces << 19u));
  p_pending++;
}
fn pop_branch() {
  p_pending--; let at = slot + (8u + 2u * p_pending) * S.slots; let a = path[at]; let b = path[at + S.slots]; let c = path[slot + (14u + p_pending) * S.slots];
  p_org = bitcast<vec3f>(a.xyz); let w = unpack2x16float(a.w); p_width = w.x; p_spread = w.y; p_dir = bitcast<vec3f>(c.xyz); p_total = bitcast<f32>(b.y); p_beta = unpack10(b.w) * bitcast<f32>(b.z);
  p_specular = (c.w & 4u) != 0u; p_primary = (c.w & 8u) != 0u; p_sharp = (c.w & 64u) != 0u; p_splits = (c.w >> 8u) & 3u; p_events = (c.w >> 12u) & 127u; p_bounces = (c.w >> 19u) & 31u;
  p_delta = true; p_mirrored = true; p_dist = 0.0; p_pdf = 0.0; p_state = RAY; // a branch splits off before the first scattering: p_share is still 0
  if (p_primary) { p_share = vec3f(0.0); }
}

fn sound(c: vec3f) -> vec3f { return select(vec3f(0.0), c, abs(c) < vec3f(1e30)); }
fn limit(c: vec3f, on: bool) -> vec3f { let m = max3(c); if (on && S.limit > 0.0 && m > S.limit) { return c * (S.limit / m); } return c; }
/// light found by the path; share = part of it that left the first surface by its diffuse lobe
fn add_light(c: vec3f, share: vec3f, sharp: bool) { let d = c * share; acc_d += d; if (sharp) { acc_m += c - d; } else { acc_s += c - d; } }

// ---------------------------------------------------------------- light samples
var<private> q_n: u32; var<private> q_next: u32; var<private> q0: vec4u; var<private> q1: vec4u; var<private> q2: vec3f;
fn enqueue(org: vec3f, len: f32, dir: vec3f, c: vec3f, share: vec3f, kind: u32) {
  let e0 = vec4u(bitcast<vec3u>(org), bitcast<u32>(len)); let e1 = vec4u(bitcast<vec3u>(dir), pack9(share) | (kind << 27u) | flag(p_sharp, 30u) | flag(!p_specular, 31u)); q_n++;
  if (q_n == 1u) { q0 = e0; q1 = e1; q2 = c; return; }
  let j = atomicAdd(&ctl.extra, 1u);
  if (j < S.extra) {
    let at = S.slots + (atomicLoad(&ctl.pass_) & 1u) * S.extra + j; let Q = queue_size();
    queue[at] = e0; queue[at + Q] = e1; queue[at + 2u * Q] = vec4u(bitcast<vec3u>(c), q_next); q_next = at; return;
  }
  // no room: one of the two stands for both
  let a = max(lum(q2), 0.0); let b = max(lum(c), 0.0);
  if (next_1d() * (a + b) < b) { q0 = e0; q1 = e1; q2 = c * ((a + b) / b); } else { q2 *= (a + b) / max(a, 1e-30); }
}
fn queue_close() {
  p_queued = q_n > 0u;
  if (p_queued) { let Q = queue_size(); queue[slot] = q0; queue[slot + Q] = q1; queue[slot + 2u * Q] = vec4u(bitcast<vec3u>(q2), q_next); }
}
fn gather() {
  if (!p_queued) { return; }
  let Q = queue_size(); var at = slot;
  for (var i = 0u; i < 16u && at != NONE; i++) {
    let info = queue[at + Q].w; let e = queue[at + 2u * Q];
    if (((info >> 27u) & 3u) == K_DONE) { add_light(limit(sound(bitcast<vec3f>(e.xyz)), (info >> 31u) != 0u), unpack9(info), (info & 0x40000000u) != 0u); }
    at = e.w;
  }
  p_queued = false;
}

// ---------------------------------------------------------------- guides of the denoiser: first surface that is neither glass nor mirror
const LAMP = 4.0; // albedo of things that shine
fn first_hit(diffuse: vec3f, specular: vec3f, n: vec3f, rough: f32) {
  let P = S.width * S.height; let w = lum(p_beta); let i = p_pixel;
  film[i + 3u * P] += vec4f(p_beta * diffuse, p_total * w); film[i + 4u * P] += vec4f(p_beta * specular, rough * w); film[i + 5u * P] += vec4f(n * w, w); film[i + 6u * P].w += 1.0;
}

// ---------------------------------------------------------------- events
fn escape() {
  let d = p_dir; let direct = p_bounces == 0u && !p_mirrored;
  if (direct && (S.flags & KEEP_SKY) != 0u) { acc_sky += p_beta; return; }
  var c = sky_at(d);
  if (!p_delta) { c *= mis(p_pdf, env_pdf(d)); }
  add_light(limit(sound(p_beta * c), !p_specular), p_share, p_sharp);
  if (sun_hit(d) && !(p_mirrored && (S.flags & CAUSTICS) != 0u && !p_specular)) {
    var w = 1.0; if (!p_delta) { w = mis(p_pdf, sun_pdf()); }
    add_light(limit(sound(p_beta * S.sun_radiance * w), !p_specular), p_share, p_sharp);
  }
}
fn emitter(s: Surf, m: Row, front: bool) {
  let l = emission(m, s.office, front);
  if (max3(l) <= 0.0) { return; }
  var w = beam_gain(m.beam, abs(dot(s.ng, p_dir)));
  if (!p_delta && s.lamp != 0u) { let start = s.p - p_dir * p_dist; w *= mis(p_pdf, lamp_pdf(lamp_of(s.lamp - 1u), start, p_dir, p_dist) * lamp_pmf(start, p_from_n, s.lamp - 1u)); }
  add_light(limit(sound(p_beta * l * w), !p_specular), p_share, p_sharp);
}

/// sends one candidate off: org0 = point on the surface, dist = FAR for light from outside
fn send(c: vec3f, share: vec3f, dir: vec3f, dist: f32, s: Surf, ng: vec3f, shadow_p: vec3f, kind: u32) {
  let up = dot(dir, ng) >= 0.0; let org = select(s.p, shadow_p, up) + ng * select(-s.err, s.err, up);
  if (dist < FAR) { // aim at the chosen point of the lamp from the lifted origin and stop just short of it
    let to = s.p + dir * dist - org; let l = length(to); enqueue(org, l * 0.9999 - 2.0 * s.err, to / l, c, share, kind); return;
  }
  enqueue(org, dist, dir, c, share, kind);
}
struct Candidate { c: vec3f, share: vec3f, dir: vec3f, dist: f32, kind: u32 }
fn part_of(e: Eval) -> vec3f { return select(vec3f(0.0), e.fd / max(e.f, vec3f(1e-30)), e.f > vec3f(0.0)); }
fn next_event(b: Bsdf, s: Surf, shadow_p: vec3f) {
  let leaf = b.p.w > 0.0; let n = select(b.fr.n, vec3f(0.0), leaf); let ng = b.ng; let all_ = p_bounces < S.full_nee; let first = p_primary;
  var cand: array<Candidate, 4>; for (var i = 0u; i < 4u; i++) { cand[i].c = vec3f(0.0); }
  if (S.sun_on != 0u) {
    let u = next_2d(); let angle = TAU * S.sun_omc;
    if (dot(S.sun_dir, ng) > -0.01 || leaf) {
      let d = sun_sample(u); let e = bsdf_eval(b, d);
      cand[0] = Candidate(e.f * S.sun_radiance * (mis(sun_pdf(), e.pdf) * angle), part_of(e), d, FAR, K_SHADOW);
    }
    // the sun mirrored by a façade: all panes of a façade share a normal, so the mirrored sun is a direction
    if ((S.flags & CAUSTICS) != 0u && S.mirrors > 0u) {
      var pick = 0u; if (S.mirrors > 1u) { pick = min(u32(next_1d() * f32(S.mirrors)), S.mirrors - 1u); }
      for (var j = 0u; j < S.mirrors; j++) {
        if (!all_ && j != pick) { continue; }
        let f = table[S.at_mirrors + j]; let fn_ = bitcast<vec3f>(f.xyz); let ds = sun_sample(u); let c = dot(ds, fn_); let d = -mirror(ds, fn_);
        if (c < 0.01 || (dot(d, ng) <= 0.0 && !leaf)) { continue; }
        let e = bsdf_eval(b, d);
        if (max3(e.f) <= 0.0) { continue; }
        let x = Candidate(e.f * S.sun_radiance * glass_rt(glass_of(f.w + 1u), c, true).r * (angle * select(f32(S.mirrors), 1.0, all_)), part_of(e), d, f32(j), K_MIRROR);
        if (all_) { send_mirror(x, s, ng, shadow_p, 1.0, first); } else { cand[3] = x; }
      }
    }
  }
  if (S.sky_on != 0u) {
    let q = env_sample(next_2d()); let e = bsdf_eval(b, q.dir);
    if (max3(e.f) > 0.0 && q.pdf > 0.0) { cand[1] = Candidate(e.f * sky_at(q.dir) * (mis(q.pdf, e.pdf) / q.pdf), part_of(e), q.dir, FAR, K_SHADOW); }
  }
  if (S.lights > 0u) {
    let u = next_2d(); let uc = next_1d(); let l = lamp_sample(s.p, n, uc, u);
    if (l.ok) { let e = bsdf_eval(b, l.dir); if (max3(e.f) > 0.0) { cand[2] = Candidate(e.f * l.radiance * (mis(l.pdf, e.pdf) / l.pdf), part_of(e), l.dir, l.dist, K_SHADOW); } }
  }
  if (all_) {
    for (var i = 0u; i < 3u; i++) { let c = sound(p_beta * cand[i].c); if (max3(c) > 0.0) { send(c, select(p_share, cand[i].share, first), cand[i].dir, cand[i].dist, s, ng, shadow_p, K_SHADOW); } }
    return;
  }
  var w: vec4f; for (var i = 0u; i < 4u; i++) { w[i] = max(lum(sound(p_beta * cand[i].c)), 0.0); }
  let sum = w.x + w.y + w.z + w.w;
  if (!(sum > 0.0)) { return; }
  var x = next_1d() * sum; var k = 0u;
  for (var i = 0u; i < 4u; i++) { if (w[i] > 0.0) { k = i; if (x < w[i]) { break; } x -= w[i]; } }
  if (cand[k].kind == K_MIRROR) { send_mirror(cand[k], s, ng, shadow_p, sum / w[k], first); return; }
  send(p_beta * cand[k].c * (sum / w[k]), select(p_share, cand[k].share, first), cand[k].dir, cand[k].dist, s, ng, shadow_p, K_SHADOW);
}
fn send_mirror(x: Candidate, s: Surf, ng: vec3f, shadow_p: vec3f, k: f32, first: bool) {
  let up = dot(x.dir, ng) >= 0.0; enqueue(select(s.p, shadow_p, up) + ng * select(-s.err, s.err, up), x.dist, x.dir, sound(p_beta * x.c * k), select(p_share, x.share, first), K_MIRROR);
}

/// Light samples and next direction at an opaque surface; false: the path ends here
fn scatter(s: Surf, ng: vec3f, front: bool, q: Look, ns0: vec3f, cover: u32, shines: bool) -> bool {
  let wo = -p_dir; let c = dot(ns0, wo); var ns = ns0;
  if (c < 0.02) { ns = unit(ns0 + wo * (0.02 - c), ng); } // shading normals must not look away from the viewer
  var b = bsdf_new(q, ns, ng, wo); b.cover = cover;
  if (p_primary) {
    if (shines) { first_hit(vec3f(0.0), vec3f(LAMP), ns, 0.0); } else { first_hit(min(b.diff + b.trans, vec3f(1.0)), min(b.spec_albedo, vec3f(1.0)), ns, max(q.rough, 0.045)); }
    p_sharp = (b.p.x > 0.0 && b.coat_alpha < 0.04) || (b.p.y > 0.0 && b.alpha < 0.04);
  }
  if (p_bounces > S.bounces) { return false; } // this ray only looked for light sources
  next_event(b, s, select(s.p, s.shadow_p, front));
  let u = next_2d(); let uc = next_1d(); let x = bsdf_sample(b, u, uc);
  if (!x.ok) { return false; }
  if (p_primary) { p_share = select(vec3f(0.0), x.wd / max(x.w, vec3f(1e-30)), x.w > vec3f(0.0)); }
  p_beta *= x.w;
  if (p_bounces >= S.roulette) { let k = clamp(max3(p_beta), 0.05, 0.97); if (next_1d() >= k) { return false; } p_beta /= k; }
  p_org = s.p + ng * select(s.err, -s.err, dot(x.dir, ng) < 0.0); p_dir = x.dir; p_pdf = x.pdf; p_delta = false; p_from_n = select(ns, vec3f(0.0), b.p.w > 0.0); p_dist = 0.0; p_bounces++;
  p_mirrored = false; p_primary = false; p_specular = p_specular && x.pdf > 3000.0; p_spread = max(p_spread, min(0.12 / sqrt(x.pdf), 0.35));
  return true;
}

/// Thin glass: mirror and / or pass; false: this branch ends
fn pane(s: Surf, m: Row, ng: vec3f, front: bool) -> bool {
  let d = p_dir; p_events++;
  if (p_events > 64u) { return false; }
  var g = glass_of(m.glass); var n = select(-s.ns, s.ns, front); var m_n = n; var spot = false;
  if (s.pane != 0u) { // every pane is a slightly different mirror
    let q = tf(S.at_panes + s.pane - 1u); let side = select(-1.0, 1.0, front); let z = glass_slopes(g, s.uv, q);
    let e = normalize(cross(select(vec3f(0.0, 1.0, 0.0), vec3f(0.0, 0.0, -1.0), abs(s.ng.y) > 0.99), s.ng)); let f = cross(s.ng, e);
    n = normalize(s.ng - e * z.x - f * z.y) * side; m_n = n; g.r_front = glass_shade(g, q);
    if (g.ghost > 0.0) { if (next_1d() < g.ghost * glass_rt(g, -dot(n, d), front).t.y / g.t.y) { m_n = normalize(s.ng - e * z.z - f * z.w) * side; } } // second image, from the inner sheet
    if (g.mark != 0u) { let k = glass_marking(g, s.uv, q); if (k > 0.0) { spot = next_1d() < k; } }
  }
  if (-dot(n, d) < 1e-3) { n = ng; }
  var o = glass_rt(g, -dot(n, d), front);
  if (spot) { o.r *= FROST_MIRROR; o.t *= FROST_AHEAD + FROST_AROUND; }
  var r = mirror(-d, m_n); if (dot(r, ng) < 1e-4) { r = mirror(-d, ng); }
  let solid = max3(g.backing) > 0.0; let org = s.p + ng * s.err;
  if (p_specular && p_splits > 0u && p_pending < 3u && max3(p_beta * o.r) > 0.004) { p_splits--; push_branch(org, r, p_beta * o.r, p_splits); p_beta *= o.t; } // follow both
  else {
    let wr = lum(p_beta * o.r); let wt = lum(p_beta * o.t) * select(1.0, max(lum(g.backing), 0.05), solid);
    if (wr + wt <= 0.0) { return false; }
    let q = clamp(wr / (wr + wt), 0.02, 0.98);
    if (next_1d() < q) { p_beta *= o.r / q; p_org = org; p_dir = r; p_delta = true; p_dist = 0.0; p_mirrored = true; return true; }
    p_beta *= o.t / (1.0 - q);
  }
  if (solid) { return scatter(s, ng, front, Look(g.backing, 0.6, 0.0, 0.0, 0.0, 0.05, 0.0, 0.0), n, m.glass, false); }
  var w = d;
  if (spot) { // frosted: scatters evenly to both sides, or goes on within a narrow cone
    if (next_1d() * (FROST_AHEAD + FROST_AROUND) < FROST_AROUND) { return scatter(s, ng, front, Look(vec3f(1.0), 1.0, 0.0, 0.0, 0.0, 0.05, 0.0, 0.5), n, 0u, false); }
    let u = next_2d(); let f = frame(d); let sc = sincos_tau(u.y); w = normalize(d + (f.t * sc.y + f.b * sc.x) * (FROST_CONE * sqrt(u.x))); if (dot(w, ng) > -1e-3) { w = d; }
  }
  p_org = s.p - ng * s.err; p_dir = w; return true;
}

/// Next surface of the path; false: this branch is over
fn advance() -> bool {
  let h = path[slot + 2u * S.slots];
  if (h.y == NONE) { escape(); return false; }
  let t = bitcast<f32>(h.x); p_dist += t; p_total += t; p_width += p_spread * t;
  let s = surface_at(h.y, h.z, p_org, p_dir); let front = dot(s.ng, p_dir) < 0.0; let ng = select(-s.ng, s.ng, front); let m = row(s.mat);
  if (m.glass != 0u) {
    let solid = max3(bitcast<vec3f>(table[S.at_glass + 5u * (m.glass - 1u) + 3u].xyz)) > 0.0;
    if (solid && !front) { return scatter(s, ng, front, Look(vec3f(0.5), 0.7, 0.0, 0.5, 0.0, 0.05, 0.0, 0.0), ng, 0u, false); } // back of a spandrel panel: painted sheet metal
    if (s.closed && !front) { p_org = s.p - ng * s.err; p_events++; return p_events < 64u; } // far side of a modelled pane: its near side already did everything
    return pane(s, m, ng, front);
  }
  let shines = max3(m.emit) > 0.0;
  if (shines) { emitter(s, m, front); }
  var x = look_at(s, m, select(-s.ns, s.ns, front), p_width);
  if (shines && max3(x.look.base) < 0.02) { if (p_primary) { first_hit(vec3f(0.0), vec3f(LAMP), x.ns, 0.0); } return false; } // a black lamp reflects nothing worth following
  if ((S.flags & REGULARIZE) != 0u && !p_specular) { x.look.rough = max(x.look.rough, 0.25); x.look.coat_rough = max(x.look.coat_rough, 0.25); }
  return scatter(s, ng, front, x.look, x.ns, 0u, shines && max3(emission(m, s.office, front)) > 0.0);
}

// ---------------------------------------------------------------- begin and end of a path
/// importance samples a smooth filter 1.6 pixels wide
fn tent(u: f32) -> f32 { let x = 2.0 * u; return 0.8 * select(1.0 - sqrt(max(2.0 - x, 0.0)), sqrt(x) - 1.0, x < 1.0); }
fn odd_bits(a: u32) -> u32 { var x = a & 0x55u; x = (x | (x >> 1u)) & 0x33u; return (x | (x >> 2u)) & 0x0fu; }
fn begin_path() -> bool {
  let all_ = S.tiles * ((S.height + 7u) / 8u) * 64u;
  for (var tries = 0u; tries < 16u; tries++) {
    let k = atomicAdd(&ctl.next, 1u); let s = atomicLoad(&ctl.base) + k / all_;
    if (s >= S.spp) { break; }
    let j = k % all_; let tile = j >> 6u; let x = (tile % S.tiles) * 8u + odd_bits(j & 63u); let y = (tile / S.tiles) * 8u + odd_bits((j & 63u) >> 1u);
    if (x >= S.width || y >= S.height) { continue; }
    p_pixel = y * S.width + x; p_sample = s; rnd_pixel(vec2u(x, y), s, S.log2_spp, S.seed, 0u);
    let u = next_2d(); let q = vec2f(f32(x) + 0.5 + tent(u.x), f32(y) + 0.5 + tent(u.y)); let v = vec2f(2.0 * q.x / f32(S.width) - 1.0, 1.0 - 2.0 * q.y / f32(S.height)) + S.shift;
    let d = S.cam_z + S.cam_x * v.x + S.cam_y * v.y; p_org = S.cam_pos; p_dir = normalize(d);
    if (S.aperture > 0.0) { let l = to_disc(next_2d()) * S.aperture; let o = normalize(S.cam_x) * l.x + normalize(S.cam_y) * l.y; p_org += o; p_dir = normalize(d * S.focus - o); }
    p_beta = vec3f(1.0); p_pdf = 0.0; p_delta = true; p_from_n = vec3f(0.0); p_dist = 0.0; p_total = 0.0; p_width = 0.0; p_spread = S.cone; p_bounces = 0u; p_events = 0u; p_splits = S.splits; p_pending = 0u;
    p_specular = true; p_primary = true; p_mirrored = false; p_sharp = true; p_queued = false; p_share = vec3f(0.0); acc_d = vec3f(0.0); acc_s = vec3f(0.0); acc_m = vec3f(0.0); acc_sky = vec3f(0.0); p_state = RAY;
    return true;
  }
  p_state = IDLE; return false;
}
fn finish() {
  let now = atomicLoad(&ctl.pass_);
  if (atomicExchange(&ctl.lock[p_pixel], now) == now) { p_state = FULL; return; } // another path of this pixel is being added in this very pass
  let P = S.width * S.height; let i = p_pixel;
  film[i] += vec4f(acc_d, 1.0); film[i + P] += vec4f(acc_s, sq(lum(acc_d))); film[i + 2u * P] += vec4f(acc_m, sq(lum(acc_s))); film[i + 6u * P] += vec4f(acc_sky, 0.0);
  atomicAdd(&ctl.done, 1u);
  _ = begin_path();
}

@compute @workgroup_size(64) fn shade(@builtin(global_invocation_id) id: vec3u) {
  slot = id.x; if (slot >= S.slots) { return; }
  load_path(); q_n = 0u; q_next = NONE;
  if (p_state == IDLE) { if (!begin_path()) { return; } store_path(); return; }
  gather();
  var live = false;
  if (p_state == RAY) { live = advance(); queue_close(); }
  if (!live) { if (p_pending > 0u) { pop_branch(); } else if (p_queued) { p_state = WAIT; } else { finish(); } }
  store_path();
}
`;

/// bookkeeping before every pass
export const begin = /* wgsl */ `
@compute @workgroup_size(1) fn begin() {
  atomicAdd(&ctl.pass_, 1u); atomicStore(&ctl.extra, 0u);
  let all_ = S.tiles * ((S.height + 7u) / 8u) * 64u; let n = atomicLoad(&ctl.next); let b = atomicLoad(&ctl.base) + n / all_;
  if (b >= S.spp) { atomicStore(&ctl.base, S.spp); atomicStore(&ctl.next, 0u); } else { atomicStore(&ctl.base, b); atomicStore(&ctl.next, n % all_); }
}
`;

export const extend = /* wgsl */ `
@compute @workgroup_size(64) fn extend(@builtin(global_invocation_id) id: vec3u) {
  let i = id.x;
  if (i >= S.slots || (path[i + 4u * S.slots].x & 3u) != RAY) { return; }
  let h = closest(bitcast<vec3f>(path[i].xyz), bitcast<vec3f>(path[i + S.slots].xyz), FAR);
  path[i + 2u * S.slots] = vec4u(bitcast<u32>(h.t), h.tri, h.inst, 0u);
}
`;

export const shadows = /* wgsl */ `
@compute @workgroup_size(64) fn shadows(@builtin(global_invocation_id) id: vec3u) {
  let at = queue_at(id.x); if (at == NONE || id.x >= S.slots + S.extra) { return; }
  let Q = queue_size(); let e1 = queue[at + Q];
  if (((e1.w >> 27u) & 3u) != K_SHADOW) { return; }
  let e0 = queue[at]; let tr = transmittance(bitcast<vec3f>(e0.xyz), bitcast<vec3f>(e1.xyz), bitcast<f32>(e0.w));
  let e2 = queue[at + 2u * Q]; queue[at + 2u * Q] = vec4u(bitcast<vec3u>(bitcast<vec3f>(e2.xyz) * tr), e2.w);
  queue[at + Q].w = (e1.w & ~(3u << 27u)) | (select(K_NONE, K_DONE, max3(tr) > 0.0) << 27u);
}
`;

/// Sunlight by way of a façade: is the first thing in this direction a pane of it? Then the sample goes on from there towards the sun.
export const mirrors = /* wgsl */ `
@compute @workgroup_size(64) fn mirrors(@builtin(global_invocation_id) id: vec3u) {
  let at = queue_at(id.x); if (at == NONE || id.x >= S.slots + S.extra) { return; }
  let Q = queue_size(); let e1 = queue[at + Q];
  if (((e1.w >> 27u) & 3u) != K_MIRROR) { return; }
  let e0 = queue[at]; let o = bitcast<vec3f>(e0.xyz); let d = bitcast<vec3f>(e1.xyz); let f = table[S.at_mirrors + u32(bitcast<f32>(e0.w))]; let n = bitcast<vec3f>(f.xyz);
  let h = closest(o, d, FAR); let rest = e1.w & ~(3u << 27u); queue[at + Q].w = rest;
  if (h.tri == NONE) { return; }
  let s = surface_at(h.tri, h.inst, o, d); let k = table[S.at_rows + 8u * s.mat + 6u].y;
  if (k == 0u || dot(s.ng, n) <= 0.99996) { return; }
  let g = glass_of(f.w + 1u); var tint = vec3f(1.0); if (any(glass_of(k).r_front != g.r_front)) { return; }
  if (s.pane != 0u) { var q = g; q.r_front = glass_shade(g, tf(S.at_panes + s.pane - 1u)); tint = glass_rt(q, -dot(d, n), true).r / glass_rt(g, -dot(d, n), true).r; }
  let e2 = queue[at + 2u * Q]; queue[at + 2u * Q] = vec4u(bitcast<vec3u>(bitcast<vec3f>(e2.xyz) * tint), e2.w);
  queue[at] = vec4u(bitcast<vec3u>(s.p + s.ng * s.err), bitcast<u32>(FAR)); queue[at + Q] = vec4u(bitcast<vec3u>(d - n * (2.0 * dot(d, n))), rest | (K_SHADOW << 27u));
}
`;
