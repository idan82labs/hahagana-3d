// Architectural glass as a thin sheet (engine/crates/rt-core/src/glass.rs, src/render/glsl/glass_optics.glsl.js)
export const glass = /* wgsl */ `
struct Glass { r_front: vec3f, ghost: f32, r_back: vec3f, tilt: f32, t: vec3f, bow: f32, backing: vec3f, wave: f32, coated: bool, mark: u32 }
fn glass_of(k: u32) -> Glass {
  let i = S.at_glass + 5u * (k - 1u); let a = tf(i); let b = tf(i + 1u); let c = tf(i + 2u); let d = tf(i + 3u); let e = tf(i + 4u);
  return Glass(a.xyz, a.w, b.xyz, b.w, c.xyz, c.w, d.xyz, d.w, e.x > 0.5, u32(e.y));
}
const FROST_MIRROR = 0.4; const FROST_AHEAD = 0.55; const FROST_AROUND = 0.38; const FROST_CONE = 0.0787;

/// unpolarised reflectance of an interface and the cosine inside the denser medium
fn fresnel(cosine: f32, ior: f32) -> vec2f {
  let c = clamp(cosine, 0.0, 1.0); let ct = sqrt(max(1.0 - (1.0 - c * c) / (ior * ior), 0.0));
  let rs = (c - ior * ct) / (c + ior * ct); let rp = (ior * c - ct) / (ior * c + ct);
  return vec2f(0.5 * (rs * rs + rp * rp), ct);
}
struct RT { r: vec3f, t: vec3f }
fn glass_rt(g: Glass, cosine: f32, front: bool) -> RT {
  const F0 = ((1.52 - 1.0) / (1.52 + 1.0)) * ((1.52 - 1.0) / (1.52 + 1.0));
  let f = fresnel(cosine, 1.52); let s0 = clamp((f.x - F0) / (1.0 - F0), 0.0, 1.0);
  let m = select(0.6, 1.4, g.ghost > 0.0 && !g.coated); let s = (1.0 + m) * s0 / (1.0 + m * s0);
  let r0 = select(g.r_back, g.r_front, front); let r = r0 + (1.0 - r0) * s;
  let k = 1.0 / f.y - 1.0; let a = g.t / (1.0 - g.r_front); let y = k * log(max(a, vec3f(1e-20)));
  let p = select(vec3f(0.0), a * (1.0 + y * (1.0 + y * (0.5 + y * (1.0 / 6.0)))), a > vec3f(0.0));
  return RT(r, min((1.0 - g.r_front) * (1.0 - s) * p, 1.0 - r));
}
/// pane: size in metres, random number, kind; a different number -1..1 for every k
fn pane_rnd(pane: vec4f, k: f32) -> f32 { return fract(pane.z * k + 0.137 * k) * 2.0 - 1.0; }
fn glass_shade(g: Glass, pane: vec4f) -> vec3f {
  if (!g.coated) { return g.r_front; }
  return g.r_front * (1.0 + 0.05 * pane_rnd(pane, 17.3) + vec3f(-0.015, 0.0, 0.015) * pane_rnd(pane, 71.9));
}
/// slopes of the outer (xy) and the inner sheet (zw): mounting, bulge, waves of the furnace
fn glass_slopes(g: Glass, uv: vec2f, pane: vec4f) -> vec4f {
  let s = pane.xy; let short = min(s.x, s.y);
  if (short <= 0.0) { return vec4f(0.0); }
  let p = uv * s;
  let tilt = vec2f(pane_rnd(pane, 57.31) + pane_rnd(pane, 31.07), pane_rnd(pane, 91.73) + pane_rnd(pane, 43.91)) * (1.2247 * g.tilt);
  let twist = 0.25 * g.tilt * pane_rnd(pane, 13.7);
  var z = vec2f(0.0);
  if (g.bow != 0.0) {
    let stiff = sq(sq(short)); let bow = g.bow * (0.75 + 0.6 * pane_rnd(pane, 23.17)) * select(1.0, -0.7, pane_rnd(pane, 67.3) > 0.84) * stiff / (stiff + 0.13);
    let tall = s.y >= s.x; let k = select(s.yx, s, tall); let q = select(p.yx, p, tall);
    let u = clamp(q.x / k.x, 0.0, 1.0); let w = PI / k.x; let t = clamp(vec2f(q.y, k.y - q.y), vec2f(0.0), vec2f(9.0)) * w; let e = exp(-t);
    z = vec2f(3.2 / k.x * (1.0 + u * u * (4.0 * u - 6.0)) * max(1.0 - (1.0 + 0.5 * t.x) * e.x - (1.0 + 0.5 * t.y) * e.y, 0.0), 1.6 * u * (1.0 + u * u * (u - 2.0)) * w * ((1.0 + t.x) * e.x - (1.0 + t.y) * e.y)) * bow;
    if (!tall) { z = z.yx; }
  }
  let c = tilt + (uv.yx * 2.0 - 1.0) * twist;
  let wave = select(0.0, g.wave * (0.65 + 0.35 * pane_rnd(pane, 11.9)) * sin(p.y * 2.0 * PI / (0.31 * (1.0 + 0.12 * pane_rnd(pane, 83.1))) + PI * pane_rnd(pane, 37.7)), g.wave > 0.0);
  return vec4f(c + z + vec2f(0.0, wave), c - z * 0.8);
}
/// share of the light at uv that meets a frosted spot
fn glass_marking(g: Glass, uv: vec2f, pane: vec4f) -> f32 {
  if (g.mark == 0u || pane.w != 4.0 || pane.x <= 0.0) { return 0.0; }
  let x = uv.x * pane.x; let y = uv.y * pane.y;
  if (g.mark == 1u) { let q = vec2f((fract(x / 0.08) - 0.5) * 0.08, min(abs(y - 1.02), abs(y - 1.52))); return select(0.0, 1.0, dot(q, q) < 0.015 * 0.015); }
  if (g.mark == 2u) { return select(0.0, 1.0, (y > 1.0 && y < 1.012) || (y > 1.04 && y < 1.052) || (y > 1.5 && y < 1.512)); }
  return smoothstep(0.35, 0.62, y) * (1.0 - smoothstep(1.72, 2.0, y));
}
`;
