//! Opaque surface model: Lambert / rough diffuse + GGX (height-correlated Smith, VNDF sampling, multiple-scattering compensation), clear coat, cloth sheen, leaf translucency.
//! Same lobes and parameters as `src/render/glsl/brdf.glsl.js`, except for exact Fresnel reflectance of dielectrics; layers are stacked by directional albedo, so nothing ever reflects more than it receives.
use crate::glass::{fresnel, Glass};
use crate::math::*;
use std::f32::consts::{FRAC_1_PI, PI, TAU};
use std::sync::OnceLock;

/// Smallest perceptual roughness (identical to MIN_ROUGH in GLSL)
pub const MIN_ROUGH: f32 = 0.045;

// ------------------------------------------------------------------------------------------------- GGX
/// `h` in the local frame. Written with sin² taken from x and y: exact also for mirror-like surfaces, where 1 - cos² would cancel.
#[inline(always)]
fn d_ggx(h: Vec3, a2: f32) -> f32 {
    let d = h.x * h.x + h.y * h.y + h.z * h.z * a2;
    a2 / (PI * d * d)
}
/// G2 / (4 NoL NoV), height-correlated Smith
#[inline(always)]
fn v_smith(nov: f32, nol: f32, a2: f32) -> f32 {
    0.5 / (nol * (nov * nov * (1.0 - a2) + a2).sqrt() + nov * (nol * nol * (1.0 - a2) + a2).sqrt()).max(1e-9)
}
#[inline(always)]
fn pow5(x: f32) -> f32 {
    let y = x * x;
    y * y * x
}
/// Angular part S of the reflectance F = F0 + (F90 - F0) S. Dielectrics: exact Fresnel for IOR 1.5, because Schlick's polynomial is 16-23 % too dark between
/// 45 and 60 degrees, where one looks at floors and furniture. Metals: Schlick (= the F82 model with a white edge).
#[inline(always)]
fn angular(voh: f32, metal: f32) -> f32 {
    let c = voh.clamp(0.0, 1.0);
    let d = if metal < 1.0 { (fresnel(c, 1.5).0 - 0.04) * (1.0 / 0.96) } else { 0.0 };
    if metal > 0.0 { lerp(d, pow5(1.0 - c), metal) } else { d }
}
#[inline(always)]
fn f90(f0: Vec3) -> f32 {
    (50.0 * max3(f0)).min(1.0)
}
/// Bounded VNDF sampling (Dupuy & Benyoub 2023, Eto & Tokuyoshi 2023): half vector for `wo` in the local frame; hardly ever reflects below the surface
#[inline(always)]
fn sample_ggx(wo: Vec3, a: f32, u: Vec2) -> Vec3 {
    let v = vec3(wo.x * a, wo.y * a, wo.z).normalize();
    let k = vndf_k(wo, a);
    let b = k * v.z;
    let z = (1.0 - u.y) * (1.0 + b) - b;
    let s = (1.0 - z * z).max(0.0).sqrt();
    let (sn, cs) = sincos_tau(u.x);
    let h = vec3(s * cs, s * sn, z) + v;
    vec3(h.x * a, h.y * a, h.z.max(0.0)).normalize()
}
#[inline(always)]
fn vndf_k(wo: Vec3, a: f32) -> f32 {
    let s = 1.0 + (wo.x * wo.x + wo.y * wo.y).sqrt();
    let (a2, s2) = (a * a, s * s);
    (1.0 - a2) * s2 / (s2 + a2 * wo.z * wo.z)
}
/// solid angle density of the reflected direction
#[inline(always)]
fn pdf_ggx(wo: Vec3, d: f32, a: f32) -> f32 {
    let t = (a * a * (wo.x * wo.x + wo.y * wo.y) + wo.z * wo.z).sqrt();
    d / (2.0 * (vndf_k(wo, a) * wo.z + t))
}

// ------------------------------------------------------------------------------------------------- sheen
/// Charlie distribution (Estevez & Kulla 2017) x Neubelt visibility
#[inline(always)]
fn sheen_dv(noh: f32, nov: f32, nol: f32, a: f32) -> f32 {
    let ia = 1.0 / a;
    let s = (1.0 - noh * noh).max(1e-7).sqrt();
    (2.0 + ia) * s.powf(ia) / TAU / (4.0 * (nol + nov - nol * nov)).max(1e-3)
}

// ------------------------------------------------------------------------------------------------- directional albedo tables
const NM: usize = 32; // cos θ, sqrt-spaced
const NR: usize = 32; // roughness
struct Tables {
    /// single scattering albedo of a perfect mirror, and the parts of it weighted with `angular` of a dielectric and of a metal
    ggx: Vec<[f32; 3]>,
    sheen: Vec<f32>,
}
fn tables() -> &'static Tables {
    static T: OnceLock<Tables> = OnceLock::new();
    T.get_or_init(|| {
        let mu = |i: usize| sq((i as f32 + 0.02) / (NM as f32 - 0.98)).clamp(1e-4, 1.0);
        let n = 20;
        let mut ggx = Vec::with_capacity(NM * NR);
        for j in 0..NR {
            let r = lerp(MIN_ROUGH * 0.5, 1.0, j as f32 / (NR - 1) as f32);
            let a = r * r;
            for i in 0..NM {
                let c = mu(i);
                let wo = vec3((1.0 - c * c).max(0.0).sqrt(), 0.0, c);
                let mut t = [0f64; 3];
                for k in 0..n * n {
                    let h = sample_ggx(wo, a, vec2(((k / n) as f32 + 0.5) / n as f32, ((k % n) as f32 + 0.5) / n as f32));
                    let wi = reflect(wo, h);
                    if wi.z > 0.0 {
                        let d = d_ggx(h, a * a);
                        let w = (d * v_smith(c, wi.z, a * a) * wi.z / pdf_ggx(wo, d, a)) as f64;
                        t[0] += w;
                        t[1] += w * angular(wo.dot(h), 0.0) as f64;
                        t[2] += w * angular(wo.dot(h), 1.0) as f64;
                    }
                }
                ggx.push(t.map(|x| (x / (n * n) as f64) as f32));
            }
        }
        let mut sheen = Vec::with_capacity(NM * NR);
        for j in 0..NR {
            let a = lerp(0.3, 1.0, j as f32 / (NR - 1) as f32);
            for i in 0..NM {
                let c = mu(i);
                let wo = vec3((1.0 - c * c).max(0.0).sqrt(), 0.0, c);
                let m = 24;
                let mut s = 0f64;
                for k in 0..m * m {
                    let (z, phi) = (((k / m) as f32 + 0.5) / m as f32, ((k % m) as f32 + 0.5) / m as f32);
                    let r = (1.0 - z * z).sqrt();
                    let (sn, cs) = sincos_tau(phi);
                    let wi = vec3(r * cs, r * sn, z);
                    s += (sheen_dv((wo + wi).normalize().z, c, z, a) * z) as f64;
                }
                sheen.push((s / (m * m) as f64) as f32 * TAU);
            }
        }
        Tables { ggx, sheen }
    })
}
#[inline(always)]
fn table_uv(cos: f32, row: f32) -> (usize, usize, f32, f32) {
    let x = (cos.clamp(0.0, 1.0).sqrt() * (NM as f32 - 0.98) - 0.02).clamp(0.0, NM as f32 - 1.001);
    let y = (row * (NR - 1) as f32).clamp(0.0, NR as f32 - 1.001);
    (x as usize, y as usize, x.fract(), y.fract())
}
/// (scale, bias): specular albedo = F0 * scale + F90 * bias
pub fn ggx_albedo(cos: f32, rough: f32, metal: f32) -> (f32, f32) {
    let t = &tables().ggx;
    let (i, j, fx, fy) = table_uv(cos, (rough - MIN_ROUGH * 0.5) / (1.0 - MIN_ROUGH * 0.5));
    let g = |k: usize| lerp(lerp(t[j * NM + i][k], t[j * NM + i + 1][k], fx), lerp(t[(j + 1) * NM + i][k], t[(j + 1) * NM + i + 1][k], fx), fy);
    let b = if metal <= 0.0 { g(1) } else if metal >= 1.0 { g(2) } else { lerp(g(1), g(2), metal) };
    (g(0) - b, b)
}
pub fn sheen_albedo(cos: f32, a: f32) -> f32 {
    let t = &tables().sheen;
    let (i, j, fx, fy) = table_uv(cos, (a - 0.3) / 0.7);
    lerp(lerp(t[j * NM + i], t[j * NM + i + 1], fx), lerp(t[(j + 1) * NM + i], t[(j + 1) * NM + i + 1], fx), fy)
}

// ------------------------------------------------------------------------------------------------- parameters
/// Evaluated material at a point (textures applied)
#[derive(Clone, Copy, Debug)]
pub struct Params {
    pub base: Vec3,
    pub rough: f32,
    pub metal: f32,
    /// dielectric F0 = 0.08 * spec
    pub spec: f32,
    pub coat: f32,
    pub coat_rough: f32,
    pub sheen: f32,
    /// 0..1: share of the diffuse light that leaves on the other side (leaves)
    pub trans: f32,
}
impl Default for Params {
    fn default() -> Self {
        Params { base: Vec3::splat(0.5), rough: 0.7, metal: 0.0, spec: 0.5, coat: 0.0, coat_rough: 0.05, sheen: 0.0, trans: 0.0 }
    }
}

/// Material prepared for one outgoing direction. All vectors handed in and out are in world space.
#[derive(Clone, Copy, Debug)]
pub struct Bsdf {
    fr: Frame,
    /// geometric normal on the side of `wo`
    ng: Vec3,
    wo: Vec3,
    diff: Vec3,
    trans: Vec3,
    /// rough diffuse (Fujii) strength
    sigma: f32,
    f0: Vec3,
    f90: f32,
    metal: f32,
    alpha: f32,
    /// multiple scattering compensation and everything that lies on top of the specular lobe
    spec_scale: Vec3,
    coat: f32,
    coat_alpha: f32,
    sheen: Vec3,
    sheen_a: f32,
    spec_albedo: Vec3,
    /// lobe selection probabilities: coat, specular, diffuse (incl. sheen), translucent
    p: [f32; 4],
    /// sheet of glass in front (spandrel): attenuates the light on its way in; the way out is up to the caller
    pub cover: Option<Glass>,
}

impl Bsdf {
    /// `ns`, `ng`: shading and geometric normal, both on the side of `wo` (unit, pointing away from the surface)
    pub fn new(m: &Params, ns: Vec3, ng: Vec3, wo: Vec3) -> Bsdf {
        let fr = Frame::new(ns);
        let l = fr.to_local(wo);
        let nov = l.z.max(1e-4);
        let rough = m.rough.clamp(MIN_ROUGH, 1.0);
        let f0 = Vec3::splat(0.08 * m.spec) * (1.0 - m.metal) + m.base * m.metal;
        let f9 = f90(f0);
        let metal = m.metal.clamp(0.0, 1.0);
        let (a, b) = ggx_albedo(nov, rough, metal);
        let comp = Vec3::ONE + f0 * (1.0 / (a + b).max(0.05) - 1.0);
        let es = ((f0 * a + Vec3::splat(f9 * b)) * comp).min(Vec3::ONE);
        // layers, top down: coat, sheen, specular, diffuse. Each hands down what it does not reflect.
        let coat_rough = m.coat_rough.clamp(MIN_ROUGH, 1.0);
        let ec = if m.coat > 0.0 {
            let (a, b) = ggx_albedo(nov, coat_rough, 0.0);
            m.coat * (0.04 * a + b)
        } else {
            0.0
        };
        let sheen_a = rough.max(0.3);
        let sheen_col = m.base.max(Vec3::ZERO).map(f32::sqrt); // what one fibre of the fuzz throws back: light in a cloth meets many of them, which squares it
        let esh = if m.sheen > 0.0 { (m.sheen * sheen_albedo(nov, sheen_a)).min(1.0) } else { 0.0 };
        let below = (1.0 - ec) * (1.0 - esh);
        let d = m.base * ((1.0 - m.metal) * (1.0 - max3(es)) * below);
        let (diff, trans) = (d * (1.0 - m.trans), d * m.trans);
        let sheen = sheen_col * (m.sheen * (1.0 - ec));
        let mut p = [ec, luminance(es) * below, luminance(diff) + esh * (1.0 - ec) * luminance(sheen_col), luminance(trans)];
        let sum: f32 = p.iter().sum::<f32>();
        if sum > 0.0 {
            p.iter_mut().for_each(|x| *x /= sum);
            // never starve a lobe that matters: small but peaked lobes need samples as well
            for x in p.iter_mut() {
                if *x > 0.0 {
                    *x = x.max(0.05);
                }
            }
            let s: f32 = p.iter().sum();
            p.iter_mut().for_each(|x| *x /= s);
        }
        let sigma = if m.metal > 0.5 { 0.0 } else { smoothstep(0.55, 0.95, rough) * 0.8 };
        Bsdf { fr, ng, wo: vec3(l.x, l.y, nov).normalize(), diff, trans, sigma, f0, f90: f9, metal, alpha: rough * rough, spec_scale: comp * below, coat: m.coat, coat_alpha: coat_rough * coat_rough, sheen, sheen_a, spec_albedo: es * below + Vec3::splat(ec), p, cover: None }
    }
    /// purely diffuse surface (baking, tests)
    pub fn lambert(albedo: Vec3, ns: Vec3, ng: Vec3, wo: Vec3) -> Bsdf {
        let fr = Frame::new(ns);
        let l = fr.to_local(wo);
        Bsdf { fr, ng, wo: vec3(l.x, l.y, l.z.max(1e-4)).normalize(), diff: albedo, trans: Vec3::ZERO, sigma: 0.0, f0: Vec3::ZERO, f90: 0.0, metal: 0.0, alpha: 1.0, spec_scale: Vec3::ZERO, coat: 0.0, coat_alpha: 1.0, sheen: Vec3::ZERO, sheen_a: 1.0, spec_albedo: Vec3::ZERO, p: [0.0, 0.0, 1.0, 0.0], cover: None }
    }
    pub fn normal(&self) -> Vec3 {
        self.fr.n
    }
    pub fn geometric_normal(&self) -> Vec3 {
        self.ng
    }
    /// diffuse reflectance, for denoiser demodulation
    pub fn diffuse_albedo(&self) -> Vec3 {
        self.diff + self.trans
    }
    /// directional reflectance of the specular layers
    pub fn specular_albedo(&self) -> Vec3 {
        self.spec_albedo
    }
    /// true if light from behind the surface matters
    pub fn is_translucent(&self) -> bool {
        self.p[3] > 0.0
    }
    /// widest roughness of the lobes that carry most of the energy, for path regularisation and ray cones
    pub fn is_glossy(&self) -> bool {
        (self.p[0] > 0.0 && self.coat_alpha < 0.1) || (self.p[1] > 0.1 && self.alpha < 0.1)
    }

    /// f(wo, wi) * |cos(wi)| and the solid angle pdf of `sample` choosing `wi`
    #[inline]
    pub fn eval(&self, wi_w: Vec3) -> (Vec3, f32) {
        let wi = self.fr.to_local(wi_w);
        let side = wi_w.dot(self.ng);
        if wi.z <= 0.0 || side <= 0.0 {
            if wi.z < 0.0 && side < 0.0 && self.p[3] > 0.0 {
                let c = -wi.z * FRAC_1_PI;
                return (self.trans * c, self.p[3] * c);
            }
            return (Vec3::ZERO, 0.0);
        }
        let (nol, nov) = (wi.z, self.wo.z);
        let h = (self.wo + wi).normalize_or_zero();
        let voh = self.wo.dot(h);
        let mut f = Vec3::ZERO;
        let mut pdf = 0.0;
        if self.p[2] > 0.0 {
            f += self.diff * diffuse(nov, nol, self.wo.dot(wi), self.sigma);
            pdf += self.p[2] * nol * FRAC_1_PI;
        }
        if self.sheen != Vec3::ZERO {
            f += self.sheen * sheen_dv(h.z, nov, nol, self.sheen_a);
        }
        if self.p[1] > 0.0 {
            let a2 = self.alpha * self.alpha;
            let d = d_ggx(h, a2);
            f += (self.f0 + (Vec3::splat(self.f90) - self.f0) * angular(voh, self.metal)) * self.spec_scale * (d * v_smith(nov, nol, a2));
            pdf += self.p[1] * pdf_ggx(self.wo, d, self.alpha);
        }
        if self.p[0] > 0.0 {
            let a2 = self.coat_alpha * self.coat_alpha;
            let d = d_ggx(h, a2);
            f += Vec3::splat(self.coat * fresnel(voh, 1.5).0 * d * v_smith(nov, nol, a2));
            pdf += self.p[0] * pdf_ggx(self.wo, d, self.coat_alpha);
        }
        if let Some(g) = &self.cover {
            f *= g.rt(nol, true).1;
        }
        (f * nol, pdf)
    }

    /// Is a reflection here an image (0), or only light (1)?
    pub fn dull(&self) -> f32 {
        let x = ((if self.p[0] > 0.05 { self.alpha.min(self.coat_alpha) } else { self.alpha }.sqrt() - 0.25) / 0.35).clamp(0.0, 1.0);
        x * x * (3.0 - 2.0 * x)
    }
    /// The part of `eval` that scatters like a matt surface: base, fabric, light through a leaf
    pub fn diffuse_part(&self, wi_w: Vec3) -> Vec3 {
        let wi = self.fr.to_local(wi_w);
        let side = wi_w.dot(self.ng);
        if wi.z <= 0.0 || side <= 0.0 {
            return if wi.z < 0.0 && side < 0.0 && self.p[3] > 0.0 { self.trans * (-wi.z * FRAC_1_PI) } else { Vec3::ZERO };
        }
        let mut f = Vec3::ZERO;
        if self.p[2] > 0.0 {
            f += self.diff * diffuse(self.wo.z, wi.z, self.wo.dot(wi), self.sigma);
        }
        if self.sheen != Vec3::ZERO {
            f += self.sheen * sheen_dv((self.wo + wi).normalize_or_zero().z, self.wo.z, wi.z, self.sheen_a);
        }
        if let Some(g) = &self.cover {
            f *= g.rt(wi.z, true).1;
        }
        f * wi.z
    }

    /// Importance sample a direction. Returns (wi, f * cos / pdf, pdf). `u`: direction, `uc`: lobe choice.
    #[inline]
    pub fn sample(&self, u: Vec2, uc: f32) -> Option<(Vec3, Vec3, f32)> {
        let mut c = uc;
        let mut lobe = 4;
        for (i, &p) in self.p.iter().enumerate() {
            if p > 0.0 {
                lobe = i; // the last lobe with p > 0 catches rounding
                if c < p {
                    break;
                }
                c -= p;
            }
        }
        let wi = match lobe {
            0 | 1 => reflect(self.wo, sample_ggx(self.wo, if lobe == 0 { self.coat_alpha } else { self.alpha }, u)),
            2 => cosine_hemisphere(u),
            3 => -cosine_hemisphere(u),
            _ => return None,
        };
        if lobe < 2 && wi.z <= 0.0 {
            return None; // reflected into the surface: lost, not to be mistaken for light passing through a leaf
        }
        let w = self.fr.to_world(wi).normalize();
        let (f, pdf) = self.eval(w);
        if pdf > 1e-12 && f != Vec3::ZERO {
            Some((w, f / pdf, pdf))
        } else {
            None
        }
    }
}

/// Diffuse lobe including 1 / pi. sigma = 0: Lambert; else Fujii's Oren–Nayar with the energy lost between the facets put back (EON, Portsmouth et al. 2024),
/// normalised so that the hemispherical reflectance equals the albedo for every direction.
#[inline(always)]
fn diffuse(nov: f32, nol: f32, lov: f32, s: f32) -> f32 {
    if s <= 0.0 {
        return FRAC_1_PI;
    }
    let k = lov - nol * nov;
    let t = if k > 0.0 { nol.max(nov) } else { 1.0 };
    let a = 1.0 / (1.0 + 0.287_793 * s);
    let e = |mu: f32| {
        let x = 1.0 - mu;
        a * (1.0 + s * x * (0.057_108_53 + x * (0.491_881_87 + x * (-0.332_181_44 + x * 0.071_442_995))))
    };
    let avg = a * (1.0 + 0.072_488 * s);
    (a * (1.0 + s * k / t.max(1e-4)) + (1.0 - e(nov)) * (1.0 - e(nol)) / (1.0 - avg)) * FRAC_1_PI
}
