//! Small math toolbox: vectors come from `glam`, everything else (bases, warps, colour, frames, fast transcendentals) is here.
pub use glam::{vec2, vec3, Affine3A, Mat3, Mat3A, Vec2, Vec3, Vec3A};
use std::f32::consts::{FRAC_PI_4, PI, TAU};

/// Largest float below 1: random numbers are always in `[0, ONE_MINUS_EPS]`.
pub const ONE_MINUS_EPS: f32 = 0.999_999_94;

// ------------------------------------------------------------------------------------------------- frames
/// Building frame B (x along the façade, y plan-up, z up) -> three.js / glTF world (Y up). CONTRACT.md section 1.
#[inline(always)]
pub fn b_to_world(p: Vec3) -> Vec3 {
    vec3(p.x, p.z, -p.y)
}
/// three.js world (Y up) -> building frame B (z up)
#[inline(always)]
pub fn world_to_b(p: Vec3) -> Vec3 {
    vec3(p.x, -p.z, p.y)
}
/// Placement of an object in B: position, plan rotation (degrees CCW about z, front = +y at 0) and uniform scale, as a world transform.
pub fn placement(p_b: Vec3, rot_deg: f32, scale: f32) -> Affine3A {
    Affine3A::from_translation(b_to_world(p_b)) * Affine3A::from_rotation_y(rot_deg.to_radians()) * Affine3A::from_scale(Vec3::splat(scale))
}

// ------------------------------------------------------------------------------------------------- vectors
/// Orthonormal basis around a unit vector (Duff et al. 2017, branchless and continuous except at -z).
#[inline(always)]
pub fn onb(n: Vec3) -> (Vec3, Vec3) {
    let s = 1f32.copysign(n.z);
    let a = -1.0 / (s + n.z);
    let b = n.x * n.y * a;
    (vec3(1.0 + s * n.x * n.x * a, s * b, -s * n.x), vec3(b, s + n.y * n.y * a, -n.y))
}
/// Local frame with `n` = z.
#[derive(Clone, Copy, Debug)]
pub struct Frame {
    pub t: Vec3,
    pub b: Vec3,
    pub n: Vec3,
}
impl Frame {
    #[inline(always)]
    pub fn new(n: Vec3) -> Self {
        let (t, b) = onb(n);
        Frame { t, b, n }
    }
    #[inline(always)]
    pub fn to_local(&self, v: Vec3) -> Vec3 {
        vec3(v.dot(self.t), v.dot(self.b), v.dot(self.n))
    }
    #[inline(always)]
    pub fn to_world(&self, v: Vec3) -> Vec3 {
        self.t * v.x + self.b * v.y + self.n * v.z
    }
}
#[inline(always)]
pub fn reflect(wo: Vec3, n: Vec3) -> Vec3 {
    n * (2.0 * wo.dot(n)) - wo
}
#[inline(always)]
pub fn max3(v: Vec3) -> f32 {
    v.x.max(v.y).max(v.z)
}
#[inline(always)]
pub fn lerp(a: f32, b: f32, t: f32) -> f32 {
    a + (b - a) * t
}
#[inline(always)]
pub fn sq(x: f32) -> f32 {
    x * x
}
pub fn smoothstep(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

/// Octahedral unit vector in 2 x 16 bit snorm (angular error < 0.004 deg).
#[inline]
pub fn oct_encode(n: Vec3) -> u32 {
    let s = n.x.abs() + n.y.abs() + n.z.abs();
    if !(s > 0.0) {
        return 0;
    }
    let (mut x, mut y) = (n.x / s, n.y / s);
    if n.z < 0.0 {
        let (a, b) = ((1.0 - y.abs()) * 1f32.copysign(x), (1.0 - x.abs()) * 1f32.copysign(y));
        (x, y) = (a, b);
    }
    let q = |v: f32| ((v.clamp(-1.0, 1.0) * 32767.0).round() as i32 as u32) & 0xffff;
    q(x) | (q(y) << 16)
}
#[inline(always)]
pub fn oct_decode(e: u32) -> Vec3 {
    let (x, y) = (e as i16 as f32 * (1.0 / 32767.0), (e >> 16) as i16 as f32 * (1.0 / 32767.0));
    let z = 1.0 - x.abs() - y.abs();
    let t = (-z).max(0.0);
    vec3(x - t.copysign(x), y - t.copysign(y), z).normalize()
}

// ------------------------------------------------------------------------------------------------- boxes
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Aabb {
    pub lo: Vec3,
    pub hi: Vec3,
}
impl Default for Aabb {
    fn default() -> Self {
        Self::EMPTY
    }
}
impl Aabb {
    pub const EMPTY: Aabb = Aabb { lo: Vec3::INFINITY, hi: Vec3::NEG_INFINITY };
    #[inline(always)]
    pub fn new(lo: Vec3, hi: Vec3) -> Self {
        Aabb { lo, hi }
    }
    #[inline(always)]
    pub fn grow(&mut self, p: Vec3) {
        self.lo = self.lo.min(p);
        self.hi = self.hi.max(p);
    }
    #[inline(always)]
    pub fn union(self, o: Aabb) -> Aabb {
        Aabb { lo: self.lo.min(o.lo), hi: self.hi.max(o.hi) }
    }
    pub fn is_empty(&self) -> bool {
        !(self.lo.x <= self.hi.x && self.lo.y <= self.hi.y && self.lo.z <= self.hi.z)
    }
    #[inline(always)]
    pub fn extent(&self) -> Vec3 {
        self.hi - self.lo
    }
    #[inline(always)]
    pub fn center(&self) -> Vec3 {
        (self.lo + self.hi) * 0.5
    }
    /// half surface area (0 for an empty box)
    #[inline(always)]
    pub fn area(&self) -> f32 {
        let e = self.extent().max(Vec3::ZERO);
        e.x * e.y + e.y * e.z + e.z * e.x
    }
    pub fn corner(&self, i: usize) -> Vec3 {
        vec3(if i & 1 == 0 { self.lo.x } else { self.hi.x }, if i & 2 == 0 { self.lo.y } else { self.hi.y }, if i & 4 == 0 { self.lo.z } else { self.hi.z })
    }
    pub fn transformed(&self, m: &Affine3A) -> Aabb {
        let mut b = Aabb::EMPTY;
        if self.is_empty() {
            return b;
        }
        for i in 0..8 {
            b.grow(m.transform_point3(self.corner(i)));
        }
        b
    }
}

// ------------------------------------------------------------------------------------------------- colour
#[inline(always)]
pub fn luminance(c: Vec3) -> f32 {
    c.dot(vec3(0.2126, 0.7152, 0.0722))
}
pub fn srgb_to_linear(x: f32) -> f32 {
    if x <= 0.04045 {
        x / 12.92
    } else {
        ((x + 0.055) / 1.055).powf(2.4)
    }
}
pub fn linear_to_srgb(x: f32) -> f32 {
    if x <= 0.003_130_8 {
        x * 12.92
    } else {
        1.055 * x.powf(1.0 / 2.4) - 0.055
    }
}
/// `"#rrggbb"` -> linear RGB
pub fn hex_to_linear(s: &str) -> Option<Vec3> {
    let h = s.trim().trim_start_matches('#');
    let h = if h.len() == 3 { h.chars().flat_map(|c| [c, c]).collect::<String>() } else { h.to_string() };
    if h.len() < 6 || !h.is_ascii() {
        return None;
    }
    let c = |i: usize| u8::from_str_radix(&h[i..i + 2], 16).ok().map(|v| srgb_to_linear(v as f32 / 255.0));
    Some(vec3(c(0)?, c(2)?, c(4)?))
}

// ------------------------------------------------------------------------------------------------- fast transcendentals (identical on every target)
/// (sin, cos) of `TAU * u`, u in [0, 1]; max. error 1.2e-7. Used by every warp, so it must be cheap in WASM too (libm calls are not).
#[inline(always)]
pub fn sincos_tau(u: f32) -> (f32, f32) {
    let x = u * 4.0;
    let q = (x + 0.5).floor();
    let r = (x - q) * (TAU / 4.0); // [-pi/4, pi/4]
    let r2 = r * r;
    let s = r * (1.0 + r2 * (-1.666_666_7e-1 + r2 * (8.333_329e-3 + r2 * (-1.983_920_3e-4 + r2 * 2.717_349_4e-6))));
    let c = 1.0 + r2 * (-0.5 + r2 * (4.166_666_7e-2 + r2 * (-1.388_888e-3 + r2 * (2.479_892_9e-5 - r2 * 2.717_341_6e-7))));
    match (q as i32) & 3 {
        0 => (s, c),
        1 => (c, -s),
        2 => (-s, -c),
        _ => (-c, s),
    }
}
/// atan2 with a max. error of about 5e-7 rad
#[inline(always)]
pub fn fast_atan2(y: f32, x: f32) -> f32 {
    let (ax, ay) = (x.abs(), y.abs());
    let (mn, mx) = (ax.min(ay), ax.max(ay));
    if mx == 0.0 {
        return 0.0;
    }
    let a = mn / mx;
    // minimax polynomial of atan on [0, 1]
    let s = a * a;
    let mut r = 2.458_071e-3f32;
    for c in [-1.440_727_5e-2, 3.979_200_6e-2, -7.235_91e-2, 1.049_953_9e-1, -1.416_142_3e-1, 1.998_594_1e-1, -3.333_26e-1, 9.999_999e-1] {
        r = r * s + c;
    }
    r *= a;
    if ay > ax {
        r = 2.0 * FRAC_PI_4 - r;
    }
    if x < 0.0 {
        r = PI - r;
    }
    r.copysign(y)
}

// ------------------------------------------------------------------------------------------------- warps
/// Concentric map [0,1]^2 -> unit disc (Shirley & Chiu)
#[inline(always)]
pub fn square_to_disc(u: Vec2) -> Vec2 {
    let a = 2.0 * u.x - 1.0;
    let b = 2.0 * u.y - 1.0;
    if a == 0.0 && b == 0.0 {
        return Vec2::ZERO;
    }
    // angle as a fraction of a full turn
    let (r, phi) = if a.abs() > b.abs() { (a, 0.125 * (b / a)) } else { (b, 0.25 - 0.125 * (a / b)) };
    let (s, c) = sincos_tau(if phi < 0.0 { phi + 1.0 } else { phi });
    vec2(r * c, r * s)
}
/// Cosine-weighted hemisphere around +z; pdf = z / pi
#[inline(always)]
pub fn cosine_hemisphere(u: Vec2) -> Vec3 {
    let d = square_to_disc(u);
    vec3(d.x, d.y, (1.0 - d.length_squared()).max(0.0).sqrt())
}
/// Uniform direction in a cone around +z; pdf = 1 / (2 pi (1 - cos_max))
#[inline(always)]
pub fn uniform_cone(u: Vec2, one_minus_cos_max: f32) -> Vec3 {
    let h = u.x * one_minus_cos_max; // 1 - cos, kept separate: precise for the 0.27 deg solar disc
    let s = (h * (2.0 - h)).max(0.0).sqrt();
    let (sn, cs) = sincos_tau(u.y);
    vec3(s * cs, s * sn, 1.0 - h)
}
/// Uniform sphere; pdf = 1 / 4 pi
#[inline(always)]
pub fn uniform_sphere(u: Vec2) -> Vec3 {
    let z = 1.0 - 2.0 * u.x;
    let r = (1.0 - z * z).max(0.0).sqrt();
    let (s, c) = sincos_tau(u.y);
    vec3(r * c, r * s, z)
}

/// Move a ray origin off its surface: `err` = absolute position uncertainty (see `Surface::err`), `n` = geometric normal on the side the ray leaves.
#[inline(always)]
pub fn offset_origin(p: Vec3, n: Vec3, err: f32) -> Vec3 {
    p + n * err
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn transcendentals() {
        for i in 0..=100_000 {
            let u = i as f32 / 100_000.0;
            let (s, c) = sincos_tau(u);
            let a = u as f64 * std::f64::consts::TAU;
            assert!((s as f64 - a.sin()).abs() < 6e-7 && (c as f64 - a.cos()).abs() < 6e-7, "{u}: {s} {c}");
            let t = fast_atan2(a.sin() as f32, a.cos() as f32) as f64;
            let e = (t - a.sin().atan2(a.cos())).abs();
            assert!(e < 4e-6 || (e - std::f64::consts::TAU).abs() < 4e-6, "{u}: {t}");
        }
    }
    #[test]
    fn octahedral_roundtrip() {
        for i in 0..20_000u32 {
            let n = uniform_sphere(vec2((i as f32 + 0.5) / 20_000.0, (i as f32 * 0.618_034).fract()));
            assert!(oct_decode(oct_encode(n)).dot(n) > 0.999_999_5);
        }
        for n in [Vec3::X, Vec3::Y, Vec3::Z, Vec3::NEG_X, Vec3::NEG_Y, Vec3::NEG_Z] {
            assert!((oct_decode(oct_encode(n)) - n).length() < 1e-6);
        }
    }
    #[test]
    fn frames() {
        // a front (+y at rot 0) turned 90 deg CCW looks along -x in B
        let m = placement(vec3(5.0, 6.0, 7.0), 90.0, 2.0);
        let q = world_to_b(m.transform_point3(b_to_world(vec3(0.0, 1.0, 0.0))));
        assert!((q - vec3(3.0, 6.0, 7.0)).length() < 1e-5, "{q}");
        let (t, b) = onb(vec3(0.0, 0.0, -1.0));
        assert!(t.cross(b).dot(vec3(0.0, 0.0, -1.0)) > 0.999);
    }
}
