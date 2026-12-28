// Light from the sky and from lamps (engine/crates/rt-core/src/{sky/mod,light}.rs)
export const light = /* wgsl */ `
// ---------------------------------------------------------------- everything far away: a picture, half of its rows within 12 degrees of the horizon. The eye looks at the sky through a graduated filter
// (render/sky.js SKY_LIGHT), surfaces are lit without it: a second, smaller picture
const BAND = 0.20943951;
fn sky_look(d: vec3f, first: f32, rows: f32) -> vec3f {
  let az = fast_atan2(d.z, d.x); let el = fast_atan2(d.y, length(d.xz)); let a = abs(el);
  let t = select(0.5 + 0.5 * (a - BAND) / (PI / 2.0 - BAND), 0.5 * a / BAND, a < BAND);
  let y = first + clamp((0.5 + 0.5 * t * sgn(el)) * rows, 0.5, rows - 0.5);
  return textureSampleLevel(sky_map, sky_smp, vec2f(fract(az / TAU), y / (S.sky_rows.x + S.sky_rows.y)), 0.0).rgb * S.sky_scale;
}
/// lit: 0 seen directly or in a mirror, 1 light for a surface, between them for reflections that are partly both
fn sky_at(d: vec3f, lit: f32) -> vec3f {
  let two = S.sky_rows.y > 0.0; var c = vec3f(0.0);
  if (lit < 1.0 || !two) { c = sky_look(d, 0.0, S.sky_rows.x); if (!two || lit <= 0.0) { return c; } }
  return mix(c, sky_look(d, S.sky_rows.x, S.sky_rows.y), lit);
}
const ENV_W = 256u; const ENV_H = 128u;
fn cdf(at: u32, i: u32) -> f32 { return table_float(S.at_env + at, i); }
fn env_cell(x: u32, y: u32, s: f32) -> f32 {
  let r = y * (ENV_W + 1u) + x;
  return (cdf(0u, y + 1u) - cdf(0u, y)) * (cdf(33u, r + 1u) - cdf(33u, r)) * f32(ENV_W * ENV_H) / (2.0 * PI * PI * max(s, 1e-6));
}
fn env_pdf(d: vec3f) -> f32 {
  if (S.sky_on == 0u) { return 0.0; }
  let s = length(d.xz); let u = fast_atan2(-d.z, -d.x) / TAU; let v = fast_atan2(s, d.y) / PI;
  return env_cell(u32(min(select(u, u + 1.0, u < 0.0), ONE_MINUS_EPS) * f32(ENV_W)), u32(clamp(v, 0.0, ONE_MINUS_EPS) * f32(ENV_H)), s);
}
/// cell and position inside: last entry <= u of n + 1 ascending numbers
fn env_find(at: u32, first: u32, n: u32, u: f32) -> vec2f {
  var lo = 0u; var hi = n; // cdf[lo] <= u < cdf[hi]
  while (hi - lo > 1u) { let m = (lo + hi) >> 1u; if (cdf(at, first + m) <= u) { lo = m; } else { hi = m; } }
  let a = cdf(at, first + lo); let w = cdf(at, first + lo + 1u) - a;
  return vec2f(f32(lo), select(0.5, clamp((u - a) / max(w, 1e-20), 0.0, ONE_MINUS_EPS), w > 0.0));
}
struct DirPdf { dir: vec3f, pdf: f32 }
fn env_sample(u: vec2f) -> DirPdf {
  let y = env_find(0u, 0u, ENV_H, u.y); let x = env_find(33u, u32(y.x) * (ENV_W + 1u), ENV_W, u.x);
  let t = sincos_tau(0.5 * (y.x + y.y) / f32(ENV_H)); let p = sincos_tau((x.x + x.y) / f32(ENV_W));
  return DirPdf(vec3f(-p.y * t.x, t.y, -p.x * t.x), env_cell(u32(x.x), u32(y.x), t.x));
}
// sun: disc of even radiance
fn sun_pdf() -> f32 { return 1.0 / (TAU * S.sun_omc); }
fn sun_sample(u: vec2f) -> vec3f {
  let h = u.x * S.sun_omc; let s = sqrt(max(h * (2.0 - h), 0.0)); let sc = sincos_tau(u.y);
  return normalize(to_world(frame(S.sun_dir), vec3f(s * sc.yx, 1.0 - h)));
}
fn sun_hit(d: vec3f) -> bool { let e = d - S.sun_dir; return S.sun_on != 0u && dot(e, e) <= 2.0 * S.sun_omc * 1.0001; }

// ---------------------------------------------------------------- lamps: tree over all shining triangles, four children per node
struct Lamp { p: vec3f, area: f32, e1: vec3f, beam: f32, e2: vec3f, both: bool, n: vec3f, radiance: vec3f }
fn lamp_of(id: u32) -> Lamp {
  let i = S.at_lights + 6u * id; let a = tf(i); let b = tf(i + 1u); let c = tf(i + 2u);
  return Lamp(a.xyz, a.w, b.xyz, b.w, c.xyz, c.w > 0.5, tf(i + 3u).xyz, tf(i + 4u).xyz);
}
fn cos_sub(sa: vec4f, ca: vec4f, sb: vec4f, cb: vec4f) -> vec4f { return select(ca * cb + sa * sb, vec4f(1.0), cb < ca); }
/// expected contribution of the four children at p; n = 0: light from both sides
fn importance(node: u32, p: vec3f, n: vec3f) -> vec4f {
  let i = S.at_lnodes + 11u * node; let dx = tf(i) - p.x; let dy = tf(i + 1u) - p.y; let dz = tf(i + 2u) - p.z; let r2 = tf(i + 3u);
  let d2 = max(dx * dx + dy * dy + dz * dz, vec4f(1e-12)); let id = 1.0 / sqrt(d2); let inside = d2 <= r2;
  let sb2 = min(r2 * id * id, vec4f(1.0)); let sb = sqrt(sb2); let cb = sqrt(1.0 - sb2);
  let cw = -(dx * tf(i + 4u) + dy * tf(i + 5u) + dz * tf(i + 6u)) * id;
  let cx = cos_sub(sqrt(max(1.0 - cw * cw, vec4f(0.0))), cw, tf(i + 8u), tf(i + 7u));
  let ce = select(cos_sub(sqrt(max(1.0 - cx * cx, vec4f(0.0))), cx, sb, cb), vec4f(1.0), inside);
  let ci = (dx * n.x + dy * n.y + dz * n.z) * id;
  var cr = select(cos_sub(sqrt(max(1.0 - ci * ci, vec4f(0.0))), ci, sb, cb), vec4f(1.0), inside);
  if (all(n == vec3f(0.0))) { cr = vec4f(1.0); }
  return tf(i + 9u) * max(ce, vec4f(0.0)) * max(cr, vec4f(0.0)) / max(d2, r2 * 0.25);
}
fn lamp_small(l: Lamp, p: vec3f) -> bool { // far away: sampling the area is as good and cheaper
  let c = l.p + (l.e1 + l.e2) * (1.0 / 3.0) - p; let e = l.e1 - l.e2;
  return max(dot(l.e1, l.e1), max(dot(l.e2, l.e2), dot(e, e))) < 0.04 * dot(c, c);
}
/// spherical triangle (Peters 2021)
struct Tri3 { a: vec3f, b: vec3f, c: vec3f, g: vec3f, angle: f32 }
fn tri3(l: Lamp, p: vec3f) -> Tri3 {
  let q = l.p - p; let a = normalize(q); let b = normalize(q + l.e1); let c = normalize(q + l.e2);
  let g = vec3f(abs(dot(a, cross(b - a, c - a))), dot(a, c) + dot(b, c), 1.0 + dot(a, b));
  return Tri3(a, b, c, g, 2.0 * fast_atan2(g.x, g.y + g.z));
}
fn tri3_sample(t: Tri3, u: vec2f) -> vec3f {
  let sc = sincos_tau(u.x * t.angle * (0.5 / TAU)); let o = t.a * (t.g.x * sc.y - t.g.y * sc.x) + t.c * (t.g.z * sc.x);
  let w = o * (2.0 * dot(t.a, o) / max(dot(o, o), 1e-30)) - t.a; let s2 = dot(t.b, w); let s = mix(1.0, s2, u.y); let den = 1.0 - s2 * s2;
  let k = select(u.y, sqrt(max((1.0 - s * s) / max(den, 1e-7), 0.0)), den > 1e-7);
  return unit(t.b * (s - k * s2) + w * k, t.b);
}
/// density with which lamp id sends a sample from p along dir (distance dist), without the choice of the lamp
fn lamp_pdf(l: Lamp, p: vec3f, dir: vec3f, dist: f32) -> f32 {
  if (lamp_small(l, p)) { let c = abs(dot(l.n, dir)); return select(0.0, dist * dist / max(c * l.area, 1e-30), c > 1e-6); }
  let s = tri3(l, p).angle; return select(0.0, 1.0 / max(s, 1e-7), s > 1e-7);
}
struct LampSample { ok: bool, dir: vec3f, dist: f32, radiance: vec3f, pdf: f32 }
fn lamp_sample(p: vec3f, n: vec3f, uc0: f32, u: vec2f) -> LampSample {
  let none = LampSample(false, vec3f(0.0), 0.0, vec3f(0.0), 0.0);
  var uc = uc0; var node = 0u; var pmf = 1.0; var id = NONE;
  for (var guard = 0u; guard < 32u; guard++) {
    let imp = importance(node, p, n); let sum = imp.x + imp.y + imp.z + imp.w;
    if (!(sum > 0.0)) { return none; }
    var x = uc * sum; var k = 4u;
    for (var i = 0u; i < 4u; i++) { let v = imp[i]; if (v > 0.0) { k = i; if (x < v) { break; } x -= v; } }
    if (k == 4u) { return none; }
    uc = clamp(x / imp[k], 0.0, ONE_MINUS_EPS); pmf *= imp[k] / sum;
    let c = table[S.at_lnodes + 11u * node + 10u][k];
    if ((c & 0x80000000u) != 0u) { id = c & 0x7fffffffu; break; }
    node = c;
  }
  if (id == NONE) { return none; }
  let l = lamp_of(id); var dir: vec3f; var dist: f32; var pdf: f32;
  if (lamp_small(l, p)) {
    var b = u; if (b.y > b.x) { b.x *= 0.5; b.y -= b.x; } else { b.y *= 0.5; b.x -= b.y; }
    let d = l.p + l.e1 * b.x + l.e2 * b.y - p; let d2 = dot(d, d);
    if (d2 == 0.0) { return none; }
    dist = sqrt(d2); dir = d / dist; let c = -dot(l.n, dir);
    if ((c < 1e-6 && !l.both) || abs(c) < 1e-6) { return none; }
    pdf = d2 / (abs(c) * l.area);
  } else {
    let h = dot(l.n, l.p - p);
    if ((h > -1e-6 && !l.both) || h == 0.0) { return none; }
    let s = tri3(l, p);
    if (!(s.angle >= 1e-7)) { return none; }
    dir = tri3_sample(s, u); let c = dot(l.n, dir);
    if (c == 0.0) { return none; }
    dist = h / c; pdf = 1.0 / s.angle;
    if (!(dist > 0.0 && dist < FAR)) { return none; }
  }
  return LampSample(true, dir, dist, l.radiance * beam_gain(l.beam, abs(dot(l.n, dir))), pdf * pmf);
}
/// probability of choosing lamp id at (p, n)
fn lamp_pmf(p: vec3f, n: vec3f, id: u32) -> f32 {
  let tr = table[S.at_lights + 6u * id + 5u]; var bits = tr.x; var node = 0u; var pmf = 1.0;
  for (var level = 0u; level < 32u; level++) {
    if (level == 16u) { bits = tr.y; }
    let imp = importance(node, p, n); let sum = imp.x + imp.y + imp.z + imp.w; let k = bits & 3u; bits = bits >> 2u;
    if (!(imp[k] > 0.0 && sum > 0.0)) { return 0.0; }
    pmf *= imp[k] / sum; let c = table[S.at_lnodes + 11u * node + 10u][k];
    if ((c & 0x80000000u) != 0u) { return pmf; }
    node = c;
  }
  return 0.0;
}
`;
