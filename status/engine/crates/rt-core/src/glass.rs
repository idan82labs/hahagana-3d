//! Architectural glass as a thin sheet: one polygon stands for the whole build-up (both surfaces, coating, cavity), light passes undeflected.
//!
//! Reflectance  `R(θ) = R0 + (1 - R0) * S(θ)`, `S = (F(θ) - F(0)) / (1 - F(0))`, F = unpolarised Fresnel reflectance of n = 1.52
//! Transmittance `T(θ) = (1 - R(θ)) * a^(1 / cos θt)`, `a = T0 / (1 - R0)` (absorption grows with the path length inside the glass)
//!
//! `R0` differs between the coated outside and the room side. At normal incidence exactly `R0` and `T0` come out; R + T <= 1 at every angle.
//! The GLSL glass can use the same two lines.
use crate::math::*;

pub const IOR: f32 = 1.52;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Glass {
    /// normal-incidence reflectance seen from the front (outside) and from the back (room side)
    pub r_front: Vec3,
    pub r_back: Vec3,
    /// normal-incidence transmittance (0 for opaque build-ups)
    pub t: Vec3,
    /// colour of an opaque panel right behind the glass (spandrel shadow box); zero = see-through
    pub backing: Vec3,
    /// installation tolerance: standard deviation of the pane's tilt, rad
    pub tilt: f32,
    /// pillowing of the insulating unit: centre deflection in metres; > 0 also marks façade glass (see `Scene::mirrors`)
    pub bow: f32,
    /// roller waves of tempered glass: slope amplitude
    pub wave: f32,
}

impl Glass {
    /// Material ids of CONTRACT 3.5. `None`: not a glass id.
    pub fn from_id(id: &str) -> Option<Glass> {
        let clear = Glass { r_front: Vec3::splat(0.08), r_back: Vec3::splat(0.08), t: vec3(0.88, 0.895, 0.885), backing: Vec3::ZERO, tilt: 0.0004, bow: 0.0, wave: 0.0003 };
        let facade = Glass { r_front: vec3(0.245, 0.285, 0.345), r_back: vec3(0.15, 0.14, 0.13), t: vec3(0.375, 0.43, 0.45), backing: Vec3::ZERO, tilt: 0.0015, bow: 0.0011, wave: 0.0007 };
        Some(match id {
            // solar-control insulating glass: outside reflectance 0.28 (bluish), transmittance 0.42 (neutral blue)
            "glass_facade" => facade,
            // same coated pane in front of a dark blue shadow box
            "glass_spandrel" => Glass { t: Vec3::ZERO, backing: vec3(0.030, 0.052, 0.085), ..facade },
            // low-iron insulating glass
            "glass_retail" => Glass { r_front: Vec3::splat(0.13), r_back: Vec3::splat(0.13), t: vec3(0.79, 0.80, 0.79), tilt: 0.0008, bow: 0.0006, ..clear },
            // laminated 10.10, slightly green
            "glass_balustrade" => Glass { t: vec3(0.83, 0.88, 0.855), ..clear },
            "glass_partition" | "glass_door" => clear,
            "glass_car" => Glass { t: vec3(0.27, 0.31, 0.32), tilt: 0.0, wave: 0.0, ..clear },
            _ if id.starts_with("glass") => clear,
            _ => return None,
        })
    }
    pub fn is_opaque(&self) -> bool {
        self.t == Vec3::ZERO
    }
    /// (reflectance, transmittance) for `cos` = |cos θ| of the incident ray; `front` = arriving on the outside face.
    /// Opaque build-ups return the transmittance of the glass in front of the backing.
    #[inline]
    pub fn rt(&self, cos: f32, front: bool) -> (Vec3, Vec3) {
        const F0: f32 = ((IOR - 1.0) / (IOR + 1.0)) * ((IOR - 1.0) / (IOR + 1.0));
        let (f, cos_t) = fresnel(cos, IOR);
        let s = ((f - F0) / (1.0 - F0)).clamp(0.0, 1.0);
        let r0 = if front { self.r_front } else { self.r_back };
        let r = r0 + (Vec3::ONE - r0) * s;
        if self.is_opaque() {
            return (r, (Vec3::ONE - r) * 0.65);
        }
        let k = 1.0 / cos_t - 1.0; // 0 at normal incidence, 0.33 at grazing
        // transmittance does not depend on the side (reciprocity): use the front reflectance for its angular part
        let rf = if front { r } else { self.r_front + (Vec3::ONE - self.r_front) * s };
        let a = self.t / (Vec3::ONE - self.r_front);
        let p = |x: f32| if x > 0.0 { x * (1.0 + k * x.ln() * (1.0 + 0.5 * k * x.ln())) } else { 0.0 }; // x^(1+k), series is exact to 1e-3 here
        let t = (Vec3::ONE - rf) * vec3(p(a.x), p(a.y), p(a.z)).max(Vec3::ZERO);
        (r, t.min(Vec3::ONE - r))
    }
    /// Shading normal of a pane: every pane leans a little differently, insulating units pillow, tempered glass has roller waves.
    /// `n` = geometric normal, `tu`/`tv` = unit directions of increasing pane uv.
    pub fn normal(&self, n: Vec3, tu: Vec3, tv: Vec3, uv: Vec2, pane: &Pane) -> Vec3 {
        let r = |k: f32| (pane.rnd * k + 0.137 * k).fract() * 2.0 - 1.0;
        let (w, h) = (pane.w.max(0.1), pane.h.max(0.1));
        let (u, v) = (uv.x.clamp(0.0, 1.0), uv.y.clamp(0.0, 1.0));
        let mut s = vec2(r(57.31), r(91.73)) * self.tilt * 1.7;
        let b = self.bow * (0.7 + 0.6 * r(23.17)); // deflection w(u,v) = 16 b u(1-u) v(1-v)
        s += vec2(16.0 * b * (1.0 - 2.0 * u) * v * (1.0 - v) / w, 16.0 * b * (1.0 - 2.0 * v) * u * (1.0 - u) / h);
        s.y += self.wave * sincos_tau((v * h / 0.31 + r(37.7)).fract().abs()).0;
        (n - tu * s.x - tv * s.y).normalize()
    }
}

/// `_PANE` attribute: size in metres, random number per pane, kind (0 vision, 1 spandrel, 2 retail, 3 balustrade, 4 partition, 5 door)
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Pane {
    pub w: f32,
    pub h: f32,
    pub rnd: f32,
    pub kind: u8,
}
impl Pane {
    /// slight brightness / hue differences between panes of the same type
    pub fn tint(&self) -> Vec3 {
        let r = |k: f32| (self.rnd * k + 0.31).fract() - 0.5;
        Vec3::splat(1.0 + 0.10 * r(17.3)) + vec3(-0.03, 0.0, 0.03) * r(71.9)
    }
}

/// Exact unpolarised Fresnel reflectance of a dielectric interface and the cosine inside the denser medium
#[inline(always)]
pub fn fresnel(cos: f32, ior: f32) -> (f32, f32) {
    let c = cos.clamp(0.0, 1.0);
    let ct = (1.0 - (1.0 - c * c) / (ior * ior)).max(0.0).sqrt();
    let rs = (c - ior * ct) / (c + ior * ct);
    let rp = (ior * c - ct) / (ior * c + ct);
    (0.5 * (rs * rs + rp * rp), ct)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn facade_glass_matches_its_data_sheet() {
        let g = Glass::from_id("glass_facade").unwrap();
        let (r, t) = g.rt(1.0, true);
        assert!((luminance(r) - 0.28).abs() < 0.005 && r.z > r.x, "{r}");
        assert!((luminance(t) - 0.42).abs() < 0.005 && t.z > t.x, "{t}");
        assert!((luminance(g.rt(1.0, false).0) - 0.14).abs() < 0.005);
        // angular behaviour of real units: about 0.86 of the transmittance left at 60 deg, everything reflected at grazing incidence
        let q = luminance(g.rt(0.5, true).1) / luminance(t);
        assert!((0.80..0.92).contains(&q), "{q}");
        assert!(luminance(g.rt(0.02, true).0) > 0.85);
        for id in ["glass_facade", "glass_spandrel", "glass_retail", "glass_balustrade", "glass_partition", "glass_door", "glass_car"] {
            let g = Glass::from_id(id).unwrap();
            let mut last = 0.0;
            for i in (0..=100).rev() {
                for front in [true, false] {
                    let (r, t) = g.rt(i as f32 / 100.0, front);
                    assert!((r + t).max_element() <= 1.0 + 1e-6 && t.min_element() >= 0.0, "{id}");
                }
                let r = g.rt(i as f32 / 100.0, true).0.y;
                assert!(r >= last - 1e-6);
                last = r;
            }
        }
    }
    #[test]
    fn pane_normals_vary_but_stay_small() {
        let g = Glass::from_id("glass_facade").unwrap();
        let mut worst = 1f32;
        for i in 0..1000 {
            let p = Pane { w: 1.355, h: 3.4, rnd: i as f32 / 1000.0, kind: 0 };
            let n = g.normal(Vec3::Z, Vec3::X, Vec3::Y, vec2((i as f32 * 0.37).fract(), (i as f32 * 0.71).fract()), &p);
            worst = worst.min(n.z);
        }
        assert!(worst.acos() < 0.012 && worst.acos() > 0.001, "{}", worst.acos());
    }
}
