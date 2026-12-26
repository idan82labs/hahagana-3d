// Surface model: rough diffuse, GGX with multiple scattering, clear coat, cloth sheen, translucent leaves (engine/crates/rt-core/src/bsdf.rs, src/render/glsl/brdf.glsl.js)
export const bsdf = /* wgsl */ `
const MIN_ROUGH = 0.045;
struct Look { base: vec3f, rough: f32, metal: f32, spec: f32, coat: f32, coat_rough: f32, sheen: f32, trans: f32,
  aniso: f32, tan: vec3f, nc: vec3f, ior: f32, glow: vec3f, dim: vec3f, dim_s: f32, dim_c: f32, micro: f32 } // brushed along tan; normal (0: the same) and refraction of the coat; light let through on top of what is reflected; what is left of diffuse light, mirror image and coat between the grains; share of the sky that a point between them sees
fn look_of(base: vec3f, rough: f32, metal: f32, spec: f32, coat: f32, coat_rough: f32, sheen: f32, trans: f32) -> Look { return Look(base, rough, metal, spec, coat, coat_rough, sheen, trans, 0.0, vec3f(0.0), vec3f(0.0), 1.5, vec3f(0.0), vec3f(1.0), 1.0, 1.0, 1.0); }
struct Bsdf { fr: Frame, ng: vec3f, wo: vec3f, diff: vec3f, trans: vec3f, sigma: f32, f0: vec3f, f90: f32, metal: f32, alpha: f32, ax: vec2f, spec_scale: vec3f, coat: f32, coat_alpha: f32, ior: f32, fc: Frame, wc: vec3f, sheen: vec3f, sheen_a: f32, spec_albedo: vec3f, p: vec4f, cover: u32, sun: vec4f, micro: f32 }

/// h in the local frame; sin² from x and y: exact for mirror-like surfaces as well
fn d_ggx(h: vec3f, a: vec2f) -> f32 { let a2 = a.x * a.y; let d = h.x * h.x * (a.y / a.x) + h.y * h.y * (a.x / a.y) + h.z * h.z * a2; return a2 / (PI * d * d); }
fn v_smith(o: vec3f, i: vec3f, a: vec2f) -> f32 { return 0.5 / max(i.z * length(vec3f(o.xy * a, o.z)) + o.z * length(vec3f(i.xy * a, i.z)), 1e-9); }
fn pow5(x: f32) -> f32 { let y = x * x; return y * y * x; }
/// angular part of the reflectance: exact Fresnel for IOR 1.5, Schlick for metals
fn angular(voh: f32, metal: f32) -> f32 {
  let c = clamp(voh, 0.0, 1.0); var d = 0.0;
  if (metal < 1.0) { d = (fresnel(c, 1.5).x - 0.04) * (1.0 / 0.96); }
  return mix(d, pow5(1.0 - c), metal);
}
fn vndf_k(wo: vec3f, a: f32) -> f32 { let s = 1.0 + length(wo.xy); let a2 = a * a; let s2 = s * s; return (1.0 - a2) * s2 / (s2 + a2 * wo.z * wo.z); }
/// half vector (bounded sampling of the visible normals)
fn sample_ggx(wo: vec3f, a: vec2f, u: vec2f) -> vec3f {
  let v = normalize(vec3f(wo.xy * a, wo.z)); let b = vndf_k(wo, min(a.x, a.y)) * v.z; let z = (1.0 - u.y) * (1.0 + b) - b;
  let sc = sincos_tau(u.x); let h = vec3f(sqrt(max(1.0 - z * z, 0.0)) * sc.yx, z) + v;
  return normalize(vec3f(h.xy * a, max(h.z, 0.0)));
}
fn pdf_ggx(wo: vec3f, d: f32, a: vec2f) -> f32 { let t = length(vec3f(wo.xy * a, wo.z)); return d / (2.0 * (vndf_k(wo, min(a.x, a.y)) * wo.z + t)); }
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

/// what each layer gives back of even light from all sides. Top down: coat, sheen, specular, diffuse; each hands down what it does not reflect. nov, cn: cosines of the view to the surface and to its coat
struct Shares { f0: vec3f, f90: f32, comp: vec3f, ec: f32, es: vec3f, esh: f32, diff: vec3f, below: f32, trans: vec3f, spec: vec3f }
fn shares(m: Look, nov: f32, cn: f32) -> Shares {
  var r: Shares; let rough = clamp(m.rough, MIN_ROUGH, 1.0); let metal = clamp(m.metal, 0.0, 1.0); r.f0 = vec3f(0.08 * m.spec) * (1.0 - metal) + m.base * metal; r.f90 = min(50.0 * max3(r.f0), 1.0);
  let ab = ggx_albedo(nov, rough, metal); r.comp = 1.0 + r.f0 * (1.0 / max(ab.x + ab.y, 0.05) - 1.0); r.es = min((r.f0 * ab.x + r.f90 * ab.y) * r.comp, vec3f(1.0));
  if (m.coat > 0.0) { let c = ggx_albedo(cn, clamp(m.coat_rough, MIN_ROUGH, 1.0), 0.0); let f = sq((m.ior - 1.0) / (m.ior + 1.0)); r.ec = m.coat * (f * c.x + c.y * ((1.0 - f) * (1.0 / 0.96))); }
  if (m.sheen > 0.0) { r.esh = min(m.sheen * lobe(nov, (max(rough, 0.3) - 0.3) / 0.7).w, 1.0); }
  r.below = (1.0 - r.ec) * (1.0 - r.esh); let d = m.base * ((1.0 - m.metal) * (1.0 - max3(r.es)) * r.below); r.diff = d * (1.0 - m.trans) * m.dim; r.trans = d * m.trans + m.glow * r.below; r.spec = r.es * (r.below * m.dim_s) + r.ec * m.dim_c; return r;
}
fn shares_at(m: Look, ns: vec3f, wo: vec3f) -> Shares { let nov = max(dot(ns, wo), 1e-4); return shares(m, nov, select(nov, max(dot(m.nc, wo), 1e-4), any(m.nc != vec3f(0.0)))); }

fn bsdf_new(m: Look, ns: vec3f, ng: vec3f, wo: vec3f) -> Bsdf {
  var b: Bsdf; b.fr = frame(ns); b.ng = ng; b.cover = 0u; if (m.aniso != 0.0) { let t = unit(m.tan - ns * dot(m.tan, ns), b.fr.t); b.fr = Frame(t, cross(ns, t), ns); }
  let l = to_local(b.fr, wo); let nov = max(l.z, 1e-4); b.wo = normalize(vec3f(l.xy, nov));
  let rough = clamp(m.rough, MIN_ROUGH, 1.0); b.alpha = rough * rough; b.ax = max(b.alpha * vec2f(1.0 + m.aniso, 1.0 - m.aniso), vec2f(0.002)); b.metal = clamp(m.metal, 0.0, 1.0);
  let coat_rough = clamp(m.coat_rough, MIN_ROUGH, 1.0); b.coat = m.coat * m.dim_c; b.coat_alpha = coat_rough * coat_rough; b.ior = m.ior; b.fc = b.fr; b.wc = b.wo; var cn = nov;
  if (m.coat > 0.0 && any(m.nc != vec3f(0.0))) { b.fc = frame(m.nc); let w = to_local(b.fc, wo); cn = max(w.z, 1e-4); b.wc = normalize(vec3f(w.xy, cn)); }
  let s = shares(m, nov, cn); b.f0 = s.f0; b.f90 = s.f90; b.diff = s.diff; b.trans = s.trans; b.sheen_a = max(rough, 0.3);
  let fuzz = sqrt(max(m.base, vec3f(0.0))); b.sheen = fuzz * m.dim * (m.sheen * (1.0 - s.ec)); // what one fibre throws back: light in a cloth meets many of them, which squares it (uber_light.glsl.js)
  var p = vec4f(s.ec * m.dim_c, lum(s.es) * s.below * m.dim_s, lum(b.diff) + s.esh * (1.0 - s.ec) * lum(fuzz), lum(b.trans)); let sum = p.x + p.y + p.z + p.w;
  if (sum > 0.0) { p /= sum; p = select(p, max(p, vec4f(0.05)), p > vec4f(0.0)); p /= p.x + p.y + p.z + p.w; } // small but peaked lobes need samples as well
  b.p = p; b.sigma = select(smoothstep(0.55, 0.95, rough) * 0.8, 0.0, m.metal > 0.5); b.spec_scale = s.comp * (s.below * m.dim_s); b.spec_albedo = s.spec; b.micro = m.micro; b.sun = vec4f(m.dim_c / max(m.dim, vec3f(0.01)), m.dim_c / max(m.dim_s, 0.01));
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
  var fd = vec3f(0.0); var fs = vec3f(0.0); var pdf = 0.0; var top = 0.0;
  if (b.p.z > 0.0) { fd = b.diff * diffuse_eon(nov, nol, dot(b.wo, wi), b.sigma); pdf = b.p.z * nol * INV_PI; }
  if (max3(b.sheen) > 0.0) { fd += b.sheen * sheen_dv(h.z, nov, nol, b.sheen_a); }
  if (b.p.y > 0.0) {
    let d = d_ggx(h, b.ax);
    fs = (b.f0 + (b.f90 - b.f0) * angular(voh, b.metal)) * b.spec_scale * (d * v_smith(b.wo, wi, b.ax)); pdf += b.p.y * pdf_ggx(b.wo, d, b.ax);
  }
  if (b.p.x > 0.0) {
    let w = to_local(b.fc, wi_w); let a = vec2f(b.coat_alpha);
    if (w.z > 0.0) { let g = unit(b.wc + w, vec3f(0.0)); let d = d_ggx(g, a); top = b.coat * fresnel(dot(b.wc, g), b.ior).x * d * v_smith(b.wc, w, a) * w.z; pdf += b.p.x * pdf_ggx(b.wc, d, a); }
  }
  if (b.cover != 0u) { let t = glass_rt(glass_of(b.cover), nol, true).t; fd *= t; fs *= t; }
  return Eval((fd + fs) * nol + top, fd * nol, pdf);
}
/// light from one direction reaches between the grains or it does not: no even dimming as for the light of a whole room (sun, uber_light.glsl.js)
fn bsdf_sun(b: Bsdf, wi: vec3f) -> Eval {
  if (b.micro >= 1.0) { return bsdf_eval(b, wi); } var q = b; q.diff *= b.sun.xyz; q.sheen *= b.sun.xyz; q.spec_scale *= b.sun.w; let e = bsdf_eval(q, wi); let k = clamp(dot(b.fr.n, wi) + 2.0 * b.micro * b.micro - 1.0, 0.0, 1.0);
  if (dot(wi, b.fr.n) <= 0.0) { return e; } return Eval(e.f * k, e.fd * k, e.pdf);
}
/// a direction for the way on; zero = none
fn bsdf_dir(b: Bsdf, u: vec2f, uc: f32) -> vec3f {
  var c = uc; var pick = 4u; var wi: vec3f;
  for (var i = 0u; i < 4u; i++) { if (b.p[i] > 0.0) { pick = i; if (c < b.p[i]) { break; } c -= b.p[i]; } }
  if (pick == 0u) { wi = mirror(b.wc, sample_ggx(b.wc, vec2f(b.coat_alpha), u)); if (wi.z <= 0.0) { return vec3f(0.0); } return normalize(to_world(b.fc, wi)); }
  if (pick == 1u) { wi = mirror(b.wo, sample_ggx(b.wo, b.ax, u)); if (wi.z <= 0.0) { return vec3f(0.0); } }
  else if (pick < 4u) { wi = cosine_hemisphere(u); if (pick == 3u) { wi = -wi; } }
  else { return vec3f(0.0); }
  return normalize(to_world(b.fr, wi));
}
`;
