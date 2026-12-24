//! Perspective camera with a pixel filter and optional depth of field
use crate::bvh::Ray;
use crate::math::*;

#[derive(Clone, Copy, Debug)]
pub struct Camera {
    pub pos: Vec3,
    /// right, up, forward
    pub axes: [Vec3; 3],
    pub width: u32,
    pub height: u32,
    /// half extents of the image plane at distance 1
    tan: Vec2,
    /// lens radius in metres and distance of the focal plane (0 = pinhole)
    pub aperture: f32,
    pub focus: f32,
    /// vertical / horizontal shift of the image plane in units of its half extent (architectural "shift lens")
    pub shift: Vec2,
}
impl Camera {
    /// `fov` = vertical field of view in degrees, as in three.js and shots.json
    pub fn look_at(pos: Vec3, target: Vec3, fov: f32, width: u32, height: u32) -> Camera {
        let f = (target - pos).normalize_or(Vec3::NEG_Z);
        let r = f.cross(if f.y.abs() > 0.9999 { Vec3::NEG_Z } else { Vec3::Y }).normalize();
        let t = (fov.to_radians() * 0.5).tan();
        Camera { pos, axes: [r, r.cross(f), f], width, height, tan: vec2(t * width as f32 / height as f32, t), aperture: 0.0, focus: 1.0, shift: Vec2::ZERO }
    }
    /// Shift lens: `pp` = where the view axis meets the picture, as a fraction from its top left corner (centre = 0.5, 0.5)
    pub fn with_principal_point(self, pp: Vec2) -> Camera {
        Camera { shift: vec2(1.0 - 2.0 * pp.x, 2.0 * pp.y - 1.0), ..self }
    }
    /// Turned clockwise around the view axis
    pub fn rolled(self, degrees: f32) -> Camera {
        let (s, c) = degrees.to_radians().sin_cos();
        let [r, u, f] = self.axes;
        Camera { axes: [r * c - u * s, r * s + u * c, f], ..self }
    }
    /// same view at another resolution
    pub fn resized(self, width: u32, height: u32) -> Camera {
        Camera { width, height, ..self }
    }
    /// growth of a pixel's footprint per metre
    pub fn spread(&self) -> f32 {
        2.0 * self.tan.y / self.height as f32
    }
    /// Ray through pixel (x, y) (row 0 = top). `u`: position inside the pixel filter, `lens`: position on the lens
    #[inline]
    pub fn ray(&self, x: u32, y: u32, u: Vec2, lens: Vec2) -> Ray {
        let px = vec2(x as f32 + 0.5 + tent(u.x), y as f32 + 0.5 + tent(u.y));
        let s = vec2(2.0 * px.x / self.width as f32 - 1.0, 1.0 - 2.0 * px.y / self.height as f32) + self.shift;
        let d = self.axes[2] + self.axes[0] * (s.x * self.tan.x) + self.axes[1] * (s.y * self.tan.y);
        if self.aperture > 0.0 {
            let l = square_to_disc(lens) * self.aperture;
            let o = self.axes[0] * l.x + self.axes[1] * l.y;
            return Ray::new(self.pos + o, (d * self.focus - o).normalize());
        }
        Ray::new(self.pos, d.normalize())
    }
}
/// importance samples a smooth filter 1.6 pixels wide (between box and Gaussian): crisp, but without stair steps
#[inline(always)]
fn tent(u: f32) -> f32 {
    let x = 2.0 * u;
    0.8 * if x < 1.0 { x.sqrt() - 1.0 } else { 1.0 - (2.0 - x).sqrt() }
}

#[cfg(test)]
mod tests {
    use super::*;
    /// Picture position of a direction by the formulas of src/nav/rig.js (building frame, roll clockwise)
    #[test]
    fn shift_and_roll_agree_with_the_app() {
        let (eye, look) = (vec3(-32.059, -45.646, 1.026), vec3(7.794, -0.794, 4.0));
        let (fov, roll, pp, w, h) = (59.1f32, 7f32, vec2(0.49682, 0.8348), 1265u32, 784u32);
        let d = look - eye;
        let (az, el, q) = (d.y.atan2(d.x), d.z.atan2(d.x.hypot(d.y)), roll.to_radians());
        let (r0, u0) = (vec3(az.sin(), -az.cos(), 0.0), vec3(-az.cos() * el.sin(), -az.sin() * el.sin(), el.cos()));
        let (f, r, u) = (vec3(az.cos() * el.cos(), az.sin() * el.cos(), el.sin()), r0 * q.cos() - u0 * q.sin(), r0 * q.sin() + u0 * q.cos());
        let k = h as f32 / 2.0 / (fov.to_radians() / 2.0).tan();
        let cam = Camera::look_at(b_to_world(eye), b_to_world(look), fov, w, h).with_principal_point(pp).rolled(roll);
        for (i, j) in [(0, 0), (w - 1, h - 1), (100, 700), (632, 392)] {
            let d = world_to_b(cam.ray(i, j, vec2(0.5, 0.5), Vec2::ZERO).dir);
            let p = pp * vec2(w as f32, h as f32) + vec2(d.dot(r), -d.dot(u)) * (k / d.dot(f));
            assert!((p - vec2(i as f32 + 0.5, j as f32 + 0.5)).length() < 0.02, "pixel {i}, {j} -> {p}");
        }
    }
}
