//! Light from outside: any `Sky` (function of direction) or lat-long HDR image, tabulated and importance sampled, plus a separate sun disc.
mod atmo_data;
mod atmosphere;
pub mod solar;
pub use atmosphere::{Atmosphere, AtmosphereTable};

use crate::math::*;
use std::f32::consts::{PI, TAU};

/// Radiance (kilonits) arriving from `dir` (unit vector, y up), sun disc not included
pub trait Sky: Sync {
    fn radiance(&self, dir: Vec3) -> Vec3;
}
pub struct Uniform(pub Vec3);
impl Sky for Uniform {
    fn radiance(&self, _: Vec3) -> Vec3 {
        self.0
    }
}
impl<F: Fn(Vec3) -> Vec3 + Sync> Sky for F {
    fn radiance(&self, d: Vec3) -> Vec3 {
        self(d)
    }
}

/// Sun disc of constant radiance
#[derive(Clone, Copy, Debug)]
pub struct Sun {
    pub dir: Vec3,
    /// on a plane facing the sun, kilolux
    pub illuminance: Vec3,
    pub radiance: Vec3,
    one_minus_cos: f32,
    frame: Frame,
}
impl Sun {
    pub const RADIUS: f32 = 0.00465;
    pub fn new(dir: Vec3, illuminance: Vec3) -> Sun {
        Sun::with_radius(dir, illuminance, Sun::RADIUS)
    }
    /// `radius` in radians; larger discs give softer shadows (haze)
    pub fn with_radius(dir: Vec3, illuminance: Vec3, radius: f32) -> Sun {
        let dir = dir.normalize();
        let omc = 2.0 * sq((radius * 0.5).sin());
        // E = L * pi sin² r for a disc of constant radiance seen face-on
        Sun { dir, illuminance, radiance: illuminance / (PI * sq(radius.sin())), one_minus_cos: omc, frame: Frame::new(dir) }
    }
    #[inline]
    pub fn sample(&self, u: Vec2) -> Vec3 {
        self.frame.to_world(uniform_cone(u, self.one_minus_cos)).normalize()
    }
    pub fn pdf(&self) -> f32 {
        1.0 / (TAU * self.one_minus_cos)
    }
    /// is `d` inside the disc? (difference vector instead of the cosine: precise for tiny angles)
    #[inline]
    pub fn contains(&self, d: Vec3) -> bool {
        (d - self.dir).length_squared() <= 2.0 * self.one_minus_cos * 1.000_1
    }
    /// solid angle weighted direction pdf is constant; this is the solid angle
    pub fn solid_angle(&self) -> f32 {
        TAU * self.one_minus_cos
    }
}

/// How the environment is tabulated and sampled
#[derive(Clone, Copy, Debug)]
pub struct EnvOptions {
    /// rows of the lat-long table (width = 2 x height)
    pub height: usize,
    /// probability mass of directions below the horizon, relative to their brightness: with terrain in the scene they rarely lead outside
    pub below_horizon: f32,
    /// Subtract the mean from the sampling density (MIS compensation, Karlík et al. 2019). Lower noise when light sampling is combined with BSDF
    /// sampling, as the integrator does; must be off if `sample` is used on its own.
    pub compensate: bool,
}
impl Default for EnvOptions {
    fn default() -> Self {
        EnvOptions { height: 512, below_horizon: 0.15, compensate: true }
    }
}

/// Tabulated environment. Column 0 of the table looks along -x and goes around over +z … (`dir = (-cos φ, ·, -sin φ)`, φ = 2π u), row 0 = zenith.
pub struct Env {
    pub w: usize,
    pub h: usize,
    pub px: Vec<Vec3A>,
    /// importance grid: marginal and conditional CDFs, density relative to uniform per cell
    pub iw: usize,
    pub ih: usize,
    pub marginal: Vec<f32>,
    pub conditional: Vec<f32>,
    /// usually one; the light baker traces several sun positions in one pass
    pub suns: Vec<Sun>,
    /// mean luminance over the sphere / over the upper half
    pub mean: f32,
    pub mean_up: f32,
    /// Send light samples towards the sky (default). Off for baking with a uniform sky: there the sampling of the surface is just as good and saves a ray.
    pub sampled: bool,
}
impl Env {
    pub fn new(sky: &dyn Sky, suns: Vec<Sun>, o: EnvOptions) -> Env {
        let h = o.height.max(8) & !1;
        let w = 2 * h;
        let mut px = vec![Vec3A::ZERO; w * h];
        crate::par::rows(&mut px, w, |y, row| {
            let (st, ct) = (PI * (y as f32 + 0.5) / h as f32).sin_cos();
            for (x, p) in row.iter_mut().enumerate() {
                let (s, c) = (TAU * (x as f32 + 0.5) / w as f32).sin_cos();
                *p = sky.radiance(vec3(-c * st, ct, -s * st)).max(Vec3::ZERO).into();
            }
        });
        Env::from_table(w, h, px, suns, o)
    }
    /// Lat-long image: top row = zenith, `rotation` (radians) turns it counter-clockwise seen from above
    pub fn from_latlong(w: usize, h: usize, rgb: &[Vec3], rotation: f32, scale: f32, suns: Vec<Sun>, o: EnvOptions) -> Env {
        assert!(w * h == rgb.len() && w > 1 && h > 1);
        let sh = ((-rotation / TAU).rem_euclid(1.0) * w as f32).round() as usize;
        let px = (0..w * h).map(|i| (rgb[i / w * w + (i % w + sh) % w] * scale).max(Vec3::ZERO).into()).collect();
        Env::from_table(w, h, px, suns, o)
    }
    fn from_table(w: usize, h: usize, px: Vec<Vec3A>, suns: Vec<Sun>, o: EnvOptions) -> Env {
        // importance: brightest-preserving average over blocks
        let (iw, ih) = (w.min(256), h.min(128));
        let mut f = vec![0f64; iw * ih];
        let (mut sum, mut sum_up, mut area_up) = (0f64, 0f64, 0f64);
        for y in 0..h {
            let st = ((PI * (y as f32 + 0.5) / h as f32).sin()) as f64;
            for x in 0..w {
                let l = luminance(px[y * w + x].into()) as f64 * st;
                f[(y * ih / h) * iw + x * iw / w] += l;
                sum += l;
                if 2 * y < h {
                    sum_up += l;
                    area_up += st;
                }
            }
        }
        let area = (0..h).map(|y| (PI * (y as f32 + 0.5) / h as f32).sin() as f64).sum::<f64>() * w as f64;
        let cells = (w * h) as f64 / (iw * ih) as f64;
        let mean = sum / area;
        for y in 0..ih {
            let st = ((PI * (y as f32 + 0.5) / ih as f32).sin()) as f64 * cells;
            let k = if 2 * y >= ih { o.below_horizon as f64 } else { 1.0 };
            for x in 0..iw {
                let v = &mut f[y * iw + x];
                if o.compensate {
                    *v = (*v - 0.8 * mean * st).max(0.0) + 0.02 * mean * st;
                }
                *v *= k;
            }
        }
        let total: f64 = f.iter().sum();
        if total <= 0.0 {
            // black sky: sample uniformly
            for (i, v) in f.iter_mut().enumerate() {
                *v = (PI * ((i / iw) as f32 + 0.5) / ih as f32).sin() as f64;
            }
        }
        let total: f64 = f.iter().sum();
        let (mut marginal, mut conditional) = (vec![0f32], Vec::with_capacity(ih * (iw + 1)));
        let mut acc = 0.0;
        for r in f.chunks(iw) {
            let s: f64 = r.iter().sum();
            acc += s / total;
            marginal.push(acc as f32);
            conditional.push(0.0);
            let mut a = 0.0;
            for (x, v) in r.iter().enumerate() {
                a += if s > 0.0 { v / s } else { 1.0 / iw as f64 };
                conditional.push(if x + 1 == iw { 1.0 } else { a as f32 });
            }
        }
        *marginal.last_mut().unwrap() = 1.0;
        Env { w, h, px, iw, ih, marginal, conditional, suns, mean: mean as f32, mean_up: (sum_up / area_up.max(1e-9)) as f32, sampled: true }
    }
    /// Clear sky of CONTRACT section 6 for a sun bearing / elevation in degrees
    pub fn clear(azimuth: f64, elevation: f64, o: EnvOptions) -> Env {
        let dir = solar::dir_world(azimuth, elevation, &solar::SITE);
        let e = Atmosphere::sun_illuminance(elevation);
        Env::new(&Atmosphere::new(dir).tabulated(), if max3(e) > 1e-7 { vec![Sun::new(dir, e)] } else { vec![] }, o)
    }
    /// Clear sky at a local clock time (21 April, Tirat Carmel)
    pub fn at_time(hours: f64, o: EnvOptions) -> Env {
        let p = solar::sun(hours, &solar::SITE);
        Env::clear(p.azimuth, p.elevation, o)
    }

    #[inline(always)]
    fn uv(d: Vec3) -> Vec2 {
        let u = fast_atan2(-d.z, -d.x) * (1.0 / TAU);
        // acos through atan2: precise at the poles
        let v = fast_atan2((d.x * d.x + d.z * d.z).sqrt(), d.y) * (1.0 / PI);
        vec2(if u < 0.0 { u + 1.0 } else { u }.min(ONE_MINUS_EPS), v.clamp(0.0, ONE_MINUS_EPS))
    }
    /// Sky radiance without the sun, bilinear
    #[inline]
    pub fn radiance(&self, d: Vec3) -> Vec3 {
        let uv = Env::uv(d);
        let (x, y) = (uv.x * self.w as f32 - 0.5, (uv.y * self.h as f32 - 0.5).clamp(0.0, self.h as f32 - 1.001));
        let (xf, yf) = (x.floor(), y.floor());
        let (fx, fy) = (x - xf, y - yf);
        let x0 = if xf < 0.0 { self.w - 1 } else { xf as usize };
        let x1 = if x0 + 1 == self.w { 0 } else { x0 + 1 };
        let y0 = yf as usize * self.w;
        // no blending across the horizon
        let y1 = if 2 * (yf as usize + 1) == self.h { if fy < 0.5 { y0 } else { y0 + self.w } } else { y0 + self.w };
        let y0 = if 2 * (yf as usize + 1) == self.h && fy >= 0.5 { y1 } else { y0 };
        let p = &self.px;
        ((p[y0 + x0] * (1.0 - fx) + p[y0 + x1] * fx) * (1.0 - fy) + (p[y1 + x0] * (1.0 - fx) + p[y1 + x1] * fx) * fy).into()
    }
    /// solid angle density of `sample`
    #[inline]
    pub fn pdf(&self, d: Vec3) -> f32 {
        if !self.sampled {
            return 0.0;
        }
        let uv = Env::uv(d);
        let (x, y) = ((uv.x * self.iw as f32) as usize, (uv.y * self.ih as f32) as usize);
        self.cell_pdf(x, y, (d.x * d.x + d.z * d.z).sqrt())
    }
    #[inline(always)]
    fn cell_pdf(&self, x: usize, y: usize, sin: f32) -> f32 {
        let c = &self.conditional[y * (self.iw + 1)..];
        (self.marginal[y + 1] - self.marginal[y]) * (c[x + 1] - c[x]) * (self.iw * self.ih) as f32 / (2.0 * PI * PI * sin.max(1e-6))
    }
    /// Direction with density `pdf`: (direction, pdf)
    #[inline]
    pub fn sample(&self, u: Vec2) -> (Vec3, f32) {
        let find = |cdf: &[f32], u: f32| -> (usize, f32) {
            let i = cdf.partition_point(|&c| c <= u).clamp(1, cdf.len() - 1) - 1;
            let w = cdf[i + 1] - cdf[i];
            (i, if w > 0.0 { ((u - cdf[i]) / w).clamp(0.0, ONE_MINUS_EPS) } else { 0.5 })
        };
        let (y, fy) = find(&self.marginal, u.y);
        let (x, fx) = find(&self.conditional[y * (self.iw + 1)..(y + 1) * (self.iw + 1)], u.x);
        let (st, ct) = sincos_tau(0.5 * (y as f32 + fy) / self.ih as f32);
        let (s, c) = sincos_tau((x as f32 + fx) / self.iw as f32);
        (vec3(-c * st, ct, -s * st), self.cell_pdf(x, y, st))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::testscene::Rng;
    fn reference() -> serde_json::Value {
        serde_json::from_str(include_str!("../../tests/data/sky_reference.json")).unwrap()
    }
    fn nums(v: &serde_json::Value) -> Vec<f64> {
        v.as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect()
    }
    /// The browser sky and this port must be the same function
    #[test]
    fn atmosphere_equals_the_renderers_model() {
        let r = reference();
        let dir = |az: f64, el: f64| vec3((az.to_radians().cos() * el.to_radians().cos()) as f32, el.to_radians().sin() as f32, (az.to_radians().sin() * el.to_radians().cos()) as f32);
        for q in r["sky"].as_array().unwrap() {
            let q = nums(q);
            let a = Atmosphere { sun_dir: dir(0.0, q[0]), night: Vec3::ZERO };
            let c = a.radiance(dir(q[1], q[2]));
            for (x, y) in c.to_array().iter().zip(&q[3..]) {
                assert!((*x as f64 - y).abs() < 0.004 * y + 1e-7, "sun {} view {} {}: {c} instead of {:?}", q[0], q[1], q[2], &q[3..]);
            }
        }
        for q in r["sun"].as_array().unwrap() {
            let q = nums(q);
            let e = Atmosphere::sun_illuminance(q[0]);
            for (x, y) in e.to_array().iter().zip(&q[1..]) {
                assert!((*x as f64 - y).abs() < 0.002 * y + 1e-4, "{e} {q:?}");
            }
        }
        for q in r["position"].as_array().unwrap() {
            let q = nums(q);
            let p = solar::sun(q[0], &solar::SITE);
            assert!((p.azimuth - q[1]).abs() < 1e-4 && (p.elevation - q[2]).abs() < 1e-4, "{p:?} {q:?}");
        }
    }
    #[test]
    fn small_table_equals_the_full_model() {
        let mut r = Rng::new(8);
        for el in [65.0, 30.0, 8.0, 1.0, -3.0, -8.0] {
            let a = Atmosphere::new(solar::dir_world(200.0, el, &solar::SITE));
            let t = a.tabulated();
            let (mut worst, mut sum) = (0f32, 0f32);
            let n = 1500;
            for i in 0..n {
                let mut d = uniform_sphere(r.v2());
                if i % 3 == 0 {
                    d = (a.sun_dir + d * r.f() * 0.2).normalize(); // aureole
                } else if i % 3 == 1 {
                    d = vec3(d.x, d.y * 0.06, d.z).normalize(); // horizon
                }
                let (x, y) = (a.radiance(d), t.radiance(d));
                let e = (luminance(y) / luminance(x) - 1.0).abs();
                sum += e / n as f32;
                worst = worst.max(e);
            }
            assert!(sum < 0.006 && worst < 0.06, "sun at {el}: mean error {sum}, worst {worst}");
        }
    }
    #[test]
    fn directions_follow_the_building_frame() {
        // CONTRACT 1: +x of the building frame has compass bearing 152.3°
        assert!((solar::dir_world(152.3, 0.0, &solar::SITE) - Vec3::X).length() < 1e-5);
        assert!((solar::dir_world(62.3, 0.0, &solar::SITE) - b_to_world(Vec3::Y)).length() < 1e-5);
    }
    #[test]
    fn sampling_density_is_normalised_and_matches_samples() {
        let sky = |d: Vec3| Vec3::splat(0.2 + d.y.max(0.0) + 40.0 * d.dot(vec3(0.6, 0.5, -0.62).normalize()).max(0.0).powi(200));
        for compensate in [false, true] {
            let e = Env::new(&sky, vec![], EnvOptions { height: 128, compensate, below_horizon: 0.5 });
            let mut r = Rng::new(3);
            let (mut one, mut int, mut reference, mut worst) = (0f64, Vec3::ZERO, Vec3::ZERO, 0f32);
            let n = 1 << 18;
            for i in 0..n {
                let d = uniform_sphere(crate::sampler::Sampler::sequence(0, i, 1).next_2d());
                one += (e.pdf(d) * 4.0 * PI) as f64 / n as f64;
                reference += e.radiance(d) * (d.x + 1.5) * (4.0 * PI / n as f32);
                let (d, p) = e.sample(r.v2());
                assert!((d.length() - 1.0).abs() < 1e-4 && p > 0.0);
                worst = worst.max((e.pdf(d) / p - 1.0).abs().min((e.pdf(d) - p).abs()));
                int += e.radiance(d) * (d.x + 1.5) / (p * n as f32);
            }
            assert!((one - 1.0).abs() < 0.02, "{one}");
            assert!((int.x / reference.x - 1.0).abs() < 0.02, "{int} {reference}");
        }
    }
    #[test]
    fn sun_disc() {
        let s = Sun::new(vec3(0.3, 0.5, -0.2), vec3(100.0, 95.0, 85.0));
        let mut r = Rng::new(9);
        for _ in 0..10_000 {
            assert!(s.contains(s.sample(r.v2())));
        }
        assert!((s.radiance.x / s.pdf() / 100.0 - 1.0).abs() < 1e-3);
        assert!(!s.contains((s.dir + s.frame.t * 0.0048).normalize()) && s.contains((s.dir + s.frame.t * 0.0045).normalize()));
    }
}
