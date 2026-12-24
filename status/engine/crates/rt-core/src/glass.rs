//! Architectural glass as a thin sheet: one polygon stands for the whole build-up (surfaces, coating, cavity), light passes undeflected.
//! The real-time shaders use the same formulas and numbers (`src/render/glsl/glass_optics.glsl.js`): change both or neither.
//!
//! Reflectance  `R(θ) = R0 + (1 - R0) * S(θ)`, `S = (1 + m) s / (1 + m s)`, `s = (F(θ) - F(0)) / (1 - F(0))`, F = unpolarised Fresnel reflectance of n = 1.52.
//! m = 0.6 or 1.4: at steep angles the other faces of the unit add their share; within 0.03 of a calculation face by face up to 85 degrees
//! Transmittance `T(θ) = (1 - Rf(θ)) * a^(1 / cos θt)`, `a = T0 / (1 - Rf0)`, Rf = R of the outside (absorption grows with the path length inside the glass)
//!
//! `R0` differs between the coated outside and the room side. At normal incidence exactly `R0` and `T0` come out; R + T <= 1 at every angle.
use crate::math::*;
use std::f32::consts::PI;

pub const IOR: f32 = 1.52;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Glass {
    /// normal-incidence reflectance seen from the front (outside) and from the back (room side)
    pub r_front: Vec3,
    pub r_back: Vec3,
    /// normal-incidence transmittance; for an opaque panel that of the glass in front of it
    pub t: Vec3,
    /// colour of an opaque panel right behind the glass (spandrel shadow box); zero = see-through
    pub backing: Vec3,
    /// share of the reflectance that comes from the inner sheet: a second, displaced image, because both sheets bulge in opposite directions
    pub ghost: f32,
    /// coated glass: no two panes come from the same batch, see `of`
    pub coated: bool,
    /// mounting angle: standard deviation, rad (the largest is 2.4 times that)
    pub tilt: f32,
    /// deflection of a long pane in its middle, metres, positive = outwards; not 0 also marks façade glass (see `Scene::mirrors`)
    pub bow: f32,
    /// roller waves of tempered glass: slope, rad
    pub wave: f32,
    /// frosted marking on partitions: 0 none, 1 two rows of dots, 2 three thin lines, 3 a wide band; see `marking`
    pub mark: u8,
}
/// What a frosted spot does: part of the mirror image that is left, share of the transmitted light that goes on within a narrow cone, share that is scattered in all
/// directions, radius of the cone at a distance of 1 (4.5 degrees)
pub const FROST: (f32, f32, f32, f32) = (0.4, 0.55, 0.38, 0.0787);

impl Glass {
    /// Material ids of CONTRACT 3.5. `None`: not a glass id.
    pub fn from_id(id: &str) -> Option<Glass> {
        let clear = Glass { r_front: Vec3::splat(0.08), r_back: Vec3::splat(0.08), t: vec3(0.88, 0.895, 0.885), backing: Vec3::ZERO, ghost: 0.0, coated: false, tilt: 0.0005, bow: 0.0, wave: 0.0003, mark: 0 };
        let facade = Glass { r_front: vec3(0.245, 0.285, 0.345), r_back: vec3(0.15, 0.14, 0.13), t: vec3(0.415, 0.43, 0.405), backing: Vec3::ZERO, ghost: 0.08, coated: true, tilt: 0.0021, bow: -0.0014, wave: 0.0007, mark: 0 };
        Some(match id {
            // solar-control insulating glass: outside reflectance 0.28 (bluish), transmittance 0.43 (neutral to greenish, lit rooms stay warm)
            "glass_facade" => facade,
            // same coated pane in front of a dark blue shadow box
            "glass_spandrel" => Glass { r_front: vec3(0.19, 0.235, 0.32), backing: vec3(0.030, 0.052, 0.085), ..facade },
            // low-iron insulating glass
            "glass_retail" => Glass { r_front: vec3(0.145, 0.147, 0.149), r_back: vec3(0.145, 0.147, 0.149), t: vec3(0.80, 0.815, 0.80), ghost: 0.46, tilt: 0.001, bow: -0.0009, wave: 0.0, ..clear },
            // laminated 10.10, slightly green
            "glass_balustrade" => Glass { t: vec3(0.83, 0.88, 0.855), tilt: 0.0014, wave: 0.0005, ..clear },
            "glass_door" => Glass { tilt: 0.0007, wave: 0.0005, ..clear },
            "glass_car" => Glass { t: vec3(0.27, 0.31, 0.32), tilt: 0.0, wave: 0.0, ..clear },
            _ if id.starts_with("glass") => Glass { mark: ["_dots", "_lines", "_band"].iter().position(|m| id.ends_with(m)).map_or(0, |i| i as u8 + 1), ..clear },
            _ => return None,
        })
    }
    /// m of the curve over the angle: clear insulating units, everything else
    #[inline(always)]
    fn steep(&self) -> f32 {
        if self.ghost > 0.0 && !self.coated { 1.4 } else { 0.6 }
    }
    pub fn is_opaque(&self) -> bool {
        self.backing != Vec3::ZERO
    }
    /// The glass of one pane: slight differences in brightness and hue between coated panes
    #[inline]
    pub fn of(&self, pane: &Pane) -> Glass {
        if !self.coated {
            return *self;
        }
        Glass { r_front: self.r_front * (Vec3::splat(1.0 + 0.05 * pane.random(17.3)) + vec3(-0.015, 0.0, 0.015) * pane.random(71.9)), ..*self }
    }
    /// (reflectance, transmittance) for `cos` = |cos θ| of the incident ray; `front` = arriving on the outside face
    #[inline]
    pub fn rt(&self, cos: f32, front: bool) -> (Vec3, Vec3) {
        const F0: f32 = ((IOR - 1.0) / (IOR + 1.0)) * ((IOR - 1.0) / (IOR + 1.0));
        let (f, cos_t) = fresnel(cos, IOR);
        let s = ((f - F0) / (1.0 - F0)).clamp(0.0, 1.0);
        let m = self.steep();
        let s = (1.0 + m) * s / (1.0 + m * s);
        let r0 = if front { self.r_front } else { self.r_back };
        let r = r0 + (Vec3::ONE - r0) * s;
        // transmittance does not depend on the side (reciprocity)
        let k = 1.0 / cos_t - 1.0; // 0 at normal incidence, 0.33 at grazing
        let a = self.t / (Vec3::ONE - self.r_front);
        let p = |x: f32| if x > 0.0 { let y = k * x.ln(); x * (1.0 + y * (1.0 + y * (0.5 + y * (1.0 / 6.0)))) } else { 0.0 }; // x^(1+k), exact to 1e-3 here
        let t = (Vec3::ONE - self.r_front) * (1.0 - s) * vec3(p(a.x), p(a.y), p(a.z));
        (r, t.min(Vec3::ONE - r))
    }
    /// Share of the light at `uv` (v runs up) that meets a frosted spot instead of clear glass, 0..1
    #[inline]
    pub fn marking(&self, uv: Vec2, pane: &Pane) -> f32 {
        if self.mark == 0 || pane.kind != 4 || pane.w <= 0.0 {
            return 0.0;
        }
        let (x, y) = (uv.x * pane.w, uv.y * pane.h);
        let smooth = |a: f32, b: f32| { let t = ((y - a) / (b - a)).clamp(0.0, 1.0); t * t * (3.0 - 2.0 * t) };
        let inside = |b: bool| if b { 1.0 } else { 0.0 };
        match self.mark {
            1 => inside(vec2(((x / 0.08).rem_euclid(1.0) - 0.5) * 0.08, (y - 1.02).abs().min((y - 1.52).abs())).length_squared() < 0.015 * 0.015),
            2 => inside([(1.0, 1.012), (1.04, 1.052), (1.5, 1.512)].iter().any(|r| y > r.0 && y < r.1)),
            _ => smooth(0.35, 0.62) * (1.0 - smooth(1.72, 2.0)),
        }
    }
    /// Panes are never flat. Normals of the outer and the inner sheet at `uv` (v runs up), both on the outside of the pane; `ng` = geometric normal (outwards).
    pub fn normals(&self, ng: Vec3, uv: Vec2, pane: &Pane) -> [Vec3; 2] {
        let u = (if ng.y.abs() > 0.99 { Vec3::NEG_Z } else { Vec3::Y }).cross(ng).normalize();
        let v = ng.cross(u);
        self.slopes(uv, pane).map(|s| (ng - u * s.x - v * s.y).normalize())
    }
    /// Slopes of both sheets, height positive outwards: tilt from mounting, bulge of the sealed unit, waves of the tempering furnace
    fn slopes(&self, uv: Vec2, pane: &Pane) -> [Vec2; 2] {
        let s = vec2(pane.w, pane.h);
        if s.min_element() <= 0.0 {
            return [Vec2::ZERO; 2];
        }
        let r = |k: f32| pane.random(k);
        let p = uv * s;
        let tilt = vec2(r(57.31) + r(31.07), r(91.73) + r(43.91)) * (1.2247 * self.tilt);
        let twist = 0.25 * self.tilt * r(13.7);
        let mut z = Vec2::ZERO;
        if self.bow != 0.0 {
            let stiff = s.min_element().powi(4); // small panes hardly bend
            let bow = self.bow * (0.75 + 0.6 * r(23.17)) * if r(67.3) > 0.84 { -0.7 } else { 1.0 } * stiff / (stiff + 0.13);
            // a plate held along its edges: quartic across the short side, boundary layer towards the two short edges
            let tall = s.y >= s.x;
            let (k, q) = if tall { (s, p) } else { (vec2(s.y, s.x), vec2(p.y, p.x)) };
            let u = (q.x / k.x).clamp(0.0, 1.0);
            let w = PI / k.x;
            let t = (vec2(q.y, k.y - q.y).clamp(Vec2::ZERO, Vec2::splat(9.0))) * w;
            let e = (-t).exp();
            z = vec2(
                3.2 / k.x * (1.0 + u * u * (4.0 * u - 6.0)) * (1.0 - (1.0 + 0.5 * t.x) * e.x - (1.0 + 0.5 * t.y) * e.y).max(0.0),
                1.6 * u * (1.0 + u * u * (u - 2.0)) * w * ((1.0 + t.x) * e.x - (1.0 + t.y) * e.y),
            ) * bow;
            if !tall {
                z = vec2(z.y, z.x);
            }
        }
        let c = tilt + (vec2(uv.y, uv.x) * 2.0 - Vec2::ONE) * twist;
        let wave = if self.wave > 0.0 { self.wave * (0.65 + 0.35 * r(11.9)) * (p.y * 2.0 * PI / (0.31 * (1.0 + 0.12 * r(83.1))) + PI * r(37.7)).sin() } else { 0.0 };
        [c + z + vec2(0.0, wave), c - z * 0.8]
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
    /// -1..1, a different one for every `k`
    #[inline(always)]
    fn random(&self, k: f32) -> f32 {
        let x = self.rnd * k + 0.137 * k;
        (x - x.floor()) * 2.0 - 1.0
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
    const ALL: [&str; 7] = ["glass_facade", "glass_spandrel", "glass_retail", "glass_balustrade", "glass_partition", "glass_door", "glass_car"];
    #[test]
    fn optics_are_plausible_at_every_angle() {
        let g = Glass::from_id("glass_facade").unwrap();
        let (r, t) = g.rt(1.0, true);
        assert!((r - g.r_front).abs().max_element() < 1e-4 && (t - g.t).abs().max_element() < 1e-4, "{r} {t}");
        assert!((luminance(r) - 0.28).abs() < 0.005 && r.z > r.x, "bluish mirror: {r}");
        assert!((luminance(t) - 0.427).abs() < 0.005 && t.y > t.x && t.x > t.z, "neutral to greenish view: {t}");
        // angular behaviour of real units: about 0.86 of the transmittance left at 60 deg, everything reflected at grazing incidence
        let q = luminance(g.rt(0.5, true).1) / luminance(t);
        assert!((0.80..0.92).contains(&q), "{q}");
        assert!(luminance(g.rt(0.02, true).0) > 0.85);
        for id in ALL {
            let g = Glass::from_id(id).unwrap();
            assert_eq!(g.is_opaque(), id == "glass_spandrel");
            for k in 0..20 {
                let g = g.of(&Pane { w: 1.0, h: 2.0, rnd: k as f32 / 20.0, kind: 0 });
                let mut last = 0.0;
                for i in (0..=100).rev() {
                    let c = i as f32 / 100.0;
                    let ((r, t), (rb, tb)) = (g.rt(c, true), g.rt(c, false));
                    assert!((r + t).max(rb + tb).max_element() <= 1.0 + 1e-6 && t.min_element() >= 0.0, "{id} creates light at {c}");
                    assert!((t - tb).abs().max_element() < 1e-6, "{id}: different transmittance from both sides at {c}");
                    assert!(r.y >= last - 1e-6);
                    last = r.y;
                }
            }
        }
    }
    /// reference values: the GLSL text of src/render/glsl/glass_optics.glsl.js, evaluated separately
    #[test]
    fn same_panes_as_in_the_shaders() {
        #[allow(clippy::type_complexity)]
        let slopes: [(&str, [f32; 2], f32, [f32; 2], [f32; 4]); 5] = [
            ("glass_facade", [1.355, 2.95], 0.3137, [0.2, 0.1], [-1.1260e-03, 4.7219e-04, -1.5464e-04, 1.3110e-03]),
            ("glass_facade", [1.355, 2.95], 0.85, [0.71, 0.93], [1.7146e-03, 1.5339e-04, 8.0323e-04, -1.6948e-03]),
            ("glass_facade", [2.4, 1.1], 0.05, [0.9, 0.35], [3.4435e-03, -3.8130e-03, 2.0900e-03, -2.9900e-03]),
            ("glass_retail", [3.1, 3.9], 0.62, [0.12, 0.5], [-2.1933e-05, -7.3602e-04, -4.0721e-04, -7.3602e-04]),
            ("glass_balustrade", [1.5, 1.1], 0.77, [0.4, 0.8], [5.1981e-04, -2.0044e-04, 5.1981e-04, 9.7757e-05]),
        ];
        for (id, [w, h], rnd, uv, want) in slopes {
            let [a, b] = Glass::from_id(id).unwrap().slopes(uv.into(), &Pane { w, h, rnd, kind: 0 });
            for (x, y) in [a.x, a.y, b.x, b.y].iter().zip(want) {
                assert!((x - y).abs() < 2e-6, "{id} {rnd}: {a} {b} instead of {want:?}");
            }
        }
        for (cos, facade, room, retail, sheet) in [(1.0, [0.2850, 0.4300], 0.1400, [0.1470, 0.8150], [0.0800, 0.8950]), (0.7, [0.2982, 0.3945], 0.1559, [0.1705, 0.7878], [0.0970, 0.8752]), (0.4, [0.3905, 0.3222], 0.2669, [0.3229, 0.6395], [0.2158, 0.7576]), (0.15, [0.6662, 0.1709], 0.5985, [0.6856, 0.2961], [0.5705, 0.4142])] {
            let [f, s, p] = ["glass_facade", "glass_retail", "glass_partition"].map(|id| Glass::from_id(id).unwrap());
            let got = [f.rt(cos, true).0.y, f.rt(cos, true).1.y, f.rt(cos, false).0.y, s.rt(cos, true).0.y, s.rt(cos, true).1.y, p.rt(cos, true).0.y, p.rt(cos, true).1.y];
            for (x, y) in got.iter().zip([facade[0], facade[1], room, retail[0], retail[1], sheet[0], sheet[1]]) {
                assert!((x - y).abs() < 6e-4, "cos {cos}: {got:?}");
            }
        }
    }
    #[test]
    fn panes_lean_by_their_tolerance_and_bulge_consistently() {
        let g = Glass::from_id("glass_facade").unwrap();
        let (mut sum, mut worst, n) = (0.0, 0f32, 4000);
        for i in 0..n {
            let p = Pane { w: 1.355, h: 2.95, rnd: (i as f32 + 0.5) / n as f32, kind: 0 };
            // in the middle of the pane bulge and twist vanish
            let [_, inner] = g.slopes(vec2(0.5, 0.5), &p);
            sum += inner.x * inner.x;
            worst = worst.max(inner.length());
            let m = g.normals(Vec3::Z, vec2((i as f32 * 0.37).fract(), (i as f32 * 0.71).fract()), &p);
            assert!(m.iter().all(|m| m.z > 0.9998 && (m.length() - 1.0).abs() < 1e-5));
        }
        let dev = (sum / n as f32).sqrt();
        assert!((dev / g.tilt - 1.0).abs() < 0.05 && worst < 2.45 * g.tilt * 1.4143, "standard deviation {dev}, largest {worst}");
        // the slopes belong to one surface: the way does not matter (curl-free), without waves and twist. Nearly square panes: only away from the ends, where
        // the formula is cut off at zero (an error of 3e-4 rad)
        let g = Glass { tilt: 0.0, wave: 0.0, bow: -0.002, ..g };
        for (w, h) in [(1.355, 2.95), (3.0, 1.2), (1.5, 1.5)] {
            let p = Pane { w, h, rnd: 0.4, kind: 0 };
            let walk = |a: Vec2, b: Vec2| (0..400).map(|i| { let q = a + (b - a) * ((i as f32 + 0.5) / 400.0); g.slopes(q, &p)[0].dot((b - a) * vec2(w, h)) / 400.0 }).sum::<f32>();
            let (a, b) = (vec2(0.1, 0.12), vec2(0.6, 0.7));
            let (x, y) = (walk(a, vec2(b.x, a.y)) + walk(vec2(b.x, a.y), b), walk(a, vec2(a.x, b.y)) + walk(vec2(a.x, b.y), b));
            assert!((x - y).abs() < 1e-6 && x.abs() > 1e-4, "{w} x {h}: {x} {y}");
        }
    }
}
