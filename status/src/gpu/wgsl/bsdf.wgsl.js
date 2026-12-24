// Surface model: rough diffuse, GGX with multiple scattering, clear coat, cloth sheen, translucent leaves (engine/crates/rt-core/src/bsdf.rs, src/render/glsl/brdf.glsl.js)
export const bsdf = /* wgsl */ `
const MIN_ROUGH = 0.045;
struct Look { base: vec3f, rough: f32, metal: f32, spec: f32, coat: f32, coat_rough: f32, sheen: f32, trans: f32 }
struct Bsdf { fr: Frame, ng: vec3f, wo: vec3f, diff: vec3f, trans: vec3f, sigma: f32, f0: vec3f, f90: f32, metal: f32, alpha: f32, spec_scale: vec3f, coat: f32, coat_alpha: f32, sheen: vec3f, sheen_a: f32, spec_albedo: vec3f, p: vec4f, cover: u32 }

/// h in the local frame; sin² from x and y: exact for mirror-like surfaces as well
fn d_ggx(h: vec3f, a2: f32) -> f32 { let d = h.x * h.x + h.y * h.y + h.z * h.z * a2; return a2 / (PI * d * d); }
fn v_smith(nov: f32, nol: f32, a2: f32) -> f32 { return 0.5 / max(nol * sqrt(nov * nov * (1.0 - a2) + a2) + nov * sqrt(nol * nol * (1.0 - a2) + a2), 1e-9); }
fn pow5(x: f32) -> f32 { let y = x * x; return y * y * x; }
/// angular part of the reflectance: exact Fresnel for IOR 1.5, Schlick for metals
fn angular(voh: f32, metal: f32) -> f32 {
  let c = clamp(voh, 0.0, 1.0); var d = 0.0;
  if (metal < 1.0) { d = (fresnel(c, 1.5).x - 0.04) * (1.0 / 0.96); }
  return mix(d, pow5(1.0 - c), metal);
}
fn vndf_k(wo: vec3f, a: f32) -> f32 { let s = 1.0 + length(wo.xy); let a2 = a * a; let s2 = s * s; return (1.0 - a2) * s2 / (s2 + a2 * wo.z * wo.z); }
/// half vector (bounded sampling of the visible normals)
fn sample_ggx(wo: vec3f, a: f32, u: vec2f) -> vec3f {
  let v = normalize(vec3f(wo.xy * a, wo.z)); let b = vndf_k(wo, a) * v.z; let z = (1.0 - u.y) * (1.0 + b) - b;
  let sc = sincos_tau(u.x); let h = vec3f(sqrt(max(1.0 - z * z, 0.0)) * sc.yx, z) + v;
  return normalize(vec3f(h.xy * a, max(h.z, 0.0)));
}
fn pdf_ggx(wo: vec3f, d: f32, a: f32) -> f32 { let t = sqrt(a * a * dot(wo.xy, wo.xy) + wo.z * wo.z); return d / (2.0 * (vndf_k(wo, a) * wo.z + t)); }
fn sheen_dv(noh: f32, nov: f32, nol: f32, a: f32) -> f32 {
  let ia = 1.0 / a; let s = sqrt(max(1.0 - noh * noh, 1e-7));
  return (2.0 + ia) * pow(s, ia) / TAU / max(4.0 * (nol + nov - nol * nov), 1e-3);
}
/// directional albedos: microfacets (all, dielectric, metal), sheen; row 0..1
fn lobe(cosine: f32, y01: f32) -> vec4f {
  let x = clamp(sqrt(clamp(cosine, 0.0, 1.0)) * 31.02 - 0.02, 0.0, 30.999); let y = clamp(y01 * 31.0, 0.0, 30.999);
  let i = S.at_lobes + u32(y) * 32u + u32(x);
  return mix(mix(tf(i), tf(i + 1u), fract(x)), mix(tf(i + 32u), tf(i + 33u), fract(x)), fract(y));
}
/// (scale, bias): albedo = f0 * scale + f90 * bias
fn ggx_albedo(cosine: f32, rough: f32, metal: f32) -> vec2f { let t = lobe(cosine, (rough - MIN_ROUGH * 0.5) / (1.0 - MIN_ROUGH * 0.5)); let b = mix(t.y, t.z, metal); return vec2f(t.x - b, b); }

fn bsdf_new(m: Look, ns: vec3f, ng: vec3f, wo: vec3f) -> Bsdf {
  var b: Bsdf; b.fr = frame(ns); b.ng = ng; b.cover = 0u;
  let l = to_local(b.fr, wo); let nov = max(l.z, 1e-4); b.wo = normalize(vec3f(l.xy, nov));
  let rough = clamp(m.rough, MIN_ROUGH, 1.0); b.alpha = rough * rough; b.metal = clamp(m.metal, 0.0, 1.0);
  b.f0 = vec3f(0.08 * m.spec) * (1.0 - m.metal) + m.base * m.metal; b.f90 = min(50.0 * max3(b.f0), 1.0);
  let ab = ggx_albedo(nov, rough, b.metal); let comp = 1.0 + b.f0 * (1.0 / max(ab.x + ab.y, 0.05) - 1.0);
  let es = min((b.f0 * ab.x + b.f90 * ab.y) * comp, vec3f(1.0));
  // layers, top down: coat, sheen, specular, diffuse. Each hands down what it does not reflect
  let coat_rough = clamp(m.coat_rough, MIN_ROUGH, 1.0); b.coat = m.coat; b.coat_alpha = coat_rough * coat_rough; var ec = 0.0;
  if (m.coat > 0.0) { let c = ggx_albedo(nov, coat_rough, 0.0); ec = m.coat * (0.04 * c.x + c.y); }
  b.sheen_a = max(rough, 0.3); var esh = 0.0;
  if (m.sheen > 0.0) { esh = min(m.sheen * lobe(nov, (b.sheen_a - 0.3) / 0.7).w, 1.0); }
  let below = (1.0 - ec) * (1.0 - esh); let d = m.base * ((1.0 - m.metal) * (1.0 - max3(es)) * below);
  b.diff = d * (1.0 - m.trans); b.trans = d * m.trans;
  b.sheen = mix(vec3f(1.0), m.base / max(max3(m.base), 0.02), 0.55) * (m.sheen * (1.0 - ec));
  var p = vec4f(ec, lum(es) * below, lum(b.diff) + esh * (1.0 - ec), lum(b.trans)); let sum = p.x + p.y + p.z + p.w;
  if (sum > 0.0) { p /= sum; p = select(p, max(p, vec4f(0.05)), p > vec4f(0.0)); p /= p.x + p.y + p.z + p.w; } // small but peaked lobes need samples as well
  b.p = p; b.sigma = select(smoothstep(0.55, 0.95, rough) * 0.8, 0.0, m.metal > 0.5); b.spec_scale = comp * below; b.spec_albedo = es * below + ec;
  return b;
}
/// Oren–Nayar after Fujii with the energy lost between the facets put back
fn diffuse_eon(nov: f32, nol: f32, lov: f32, s: f32) -> f32 {
  if (s <= 0.0) { return INV_PI; }
  let k = lov - nol * nov; let t = select(1.0, max(nol, nov), k > 0.0); let a = 1.0 / (1.0 + 0.287793 * s); let x = 1.0 - vec2f(nov, nol);
  let e = a * (1.0 + s * x * (0.05710853 + x * (0.49188187 + x * (-0.33218144 + x * 0.071442995)))); let avg = a * (1.0 + 0.072488 * s);
  return (a * (1.0 + s * k / max(t, 1e-4)) + (1.0 - e.x) * (1.0 - e.y) / (1.0 - avg)) * INV_PI;
}
/// f x |cos|, its diffuse part, density of choosing this direction
struct Eval { f: vec3f, fd: vec3f, pdf: f32 }
fn bsdf_eval(b: Bsdf, wi_w: vec3f) -> Eval {
  let wi = to_local(b.fr, wi_w); let side = dot(wi_w, b.ng);
  if (wi.z <= 0.0 || side <= 0.0) {
    if (wi.z < 0.0 && side < 0.0 && b.p.w > 0.0) { let c = -wi.z * INV_PI; return Eval(b.trans * c, b.trans * c, b.p.w * c); }
    return Eval(vec3f(0.0), vec3f(0.0), 0.0);
  }
  let nol = wi.z; let nov = b.wo.z; let h = unit(b.wo + wi, vec3f(0.0)); let voh = dot(b.wo, h);
  var fd = vec3f(0.0); var fs = vec3f(0.0); var pdf = 0.0;
  if (b.p.z > 0.0) { fd = b.diff * diffuse_eon(nov, nol, dot(b.wo, wi), b.sigma); pdf = b.p.z * nol * INV_PI; }
  if (max3(b.sheen) > 0.0) { fd += b.sheen * sheen_dv(h.z, nov, nol, b.sheen_a); }
  if (b.p.y > 0.0) {
    let a2 = b.alpha * b.alpha; let d = d_ggx(h, a2);
    fs = (b.f0 + (b.f90 - b.f0) * angular(voh, b.metal)) * b.spec_scale * (d * v_smith(nov, nol, a2)); pdf += b.p.y * pdf_ggx(b.wo, d, b.alpha);
  }
  if (b.p.x > 0.0) {
    let a2 = b.coat_alpha * b.coat_alpha; let d = d_ggx(h, a2);
    fs += b.coat * fresnel(voh, 1.5).x * d * v_smith(nov, nol, a2); pdf += b.p.x * pdf_ggx(b.wo, d, b.coat_alpha);
  }
  if (b.cover != 0u) { let t = glass_rt(glass_of(b.cover), nol, true).t; fd *= t; fs *= t; }
  return Eval((fd + fs) * nol, fd * nol, pdf);
}
struct Bounce { ok: bool, dir: vec3f, w: vec3f, wd: vec3f, pdf: f32 }
fn bsdf_sample(b: Bsdf, u: vec2f, uc: f32) -> Bounce {
  var c = uc; var pick = 4u;
  for (var i = 0u; i < 4u; i++) { if (b.p[i] > 0.0) { pick = i; if (c < b.p[i]) { break; } c -= b.p[i]; } }
  var wi: vec3f; let none = Bounce(false, vec3f(0.0), vec3f(0.0), vec3f(0.0), 0.0);
  if (pick < 2u) { wi = mirror(b.wo, sample_ggx(b.wo, select(b.alpha, b.coat_alpha, pick == 0u), u)); if (wi.z <= 0.0) { return none; } }
  else if (pick < 4u) { wi = cosine_hemisphere(u); if (pick == 3u) { wi = -wi; } }
  else { return none; }
  let w = normalize(to_world(b.fr, wi)); let e = bsdf_eval(b, w);
  if (!(e.pdf > 1e-12 && max3(e.f) > 0.0)) { return none; }
  return Bounce(true, w, e.f / e.pdf, e.fd / e.pdf, e.pdf);
}
`;
