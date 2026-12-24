//! Auto exposure and the AgX tone curve of three.js (`AgXToneMapping`), so that offline images and the browser look alike.
use crate::math::*;

/// three.js AgX, input: exposed linear sRGB, output: linear sRGB 0..1 (before the sRGB transfer function)
pub fn agx(c: Vec3) -> Vec3 {
    let to_rec2020 = Mat3::from_cols(vec3(0.6274, 0.0691, 0.0164), vec3(0.3293, 0.9195, 0.0880), vec3(0.0433, 0.0113, 0.8956));
    let to_srgb = Mat3::from_cols(vec3(1.6605, -0.1246, -0.0182), vec3(-0.5876, 1.1329, -0.1006), vec3(-0.0728, -0.0083, 1.1187));
    let inset = Mat3::from_cols(vec3(0.856_627_15, 0.137_318_97, 0.111_898_21), vec3(0.095_121_24, 0.761_242, 0.076_799_42), vec3(0.048_251_606, 0.101_439_04, 0.811_302_4));
    let outset = Mat3::from_cols(vec3(1.127_100_6, -0.141_329_76, -0.141_329_76), vec3(-0.110_606_64, 1.157_823_7, -0.110_606_64), vec3(-0.016_493_939, -0.016_493_939, 1.251_936_4));
    const MIN: f32 = -12.473_93;
    const MAX: f32 = 4.026_069;
    let v = inset * (to_rec2020 * c);
    let v = v.max(Vec3::splat(1e-10)).map_(|x| ((x.log2() - MIN) / (MAX - MIN)).clamp(0.0, 1.0));
    let v = v.map_(|x| {
        let x2 = x * x;
        let x4 = x2 * x2;
        15.5 * x4 * x2 - 40.14 * x4 * x + 31.96 * x4 - 6.868 * x2 * x + 0.4298 * x2 + 0.1191 * x - 0.00232
    });
    let v = (outset * v).max(Vec3::ZERO).map_(|x| x.powf(2.2));
    (to_srgb * v).clamp(Vec3::ZERO, Vec3::ONE)
}
trait MapVec {
    fn map_(self, f: impl Fn(f32) -> f32) -> Self;
}
impl MapVec for Vec3 {
    #[inline(always)]
    fn map_(self, f: impl Fn(f32) -> f32) -> Vec3 {
        vec3(f(self.x), f(self.y), f(self.z))
    }
}
/// Multiplier that brings the image's typical brightness to `key`; log-average without the darkest and brightest 5 %. `ev` = bias in stops.
pub fn auto_exposure(px: &[Vec3], key: f32, ev: f32) -> f32 {
    let mut l: Vec<f32> = px.iter().map(|&c| luminance(c)).filter(|l| l.is_finite() && *l > 0.0).map(f32::log2).collect();
    if l.is_empty() {
        return 1.0;
    }
    l.sort_unstable_by(f32::total_cmp);
    let cut = l.len() / 20;
    let m = &l[cut..l.len() - cut];
    (key.log2() - m.iter().map(|&x| x as f64).sum::<f64>() as f32 / m.len() as f32 + ev).exp2()
}
/// Display-ready sRGB bytes
pub fn to_srgb8(px: &[Vec3], exposure: f32, curve: bool) -> Vec<u8> {
    let mut o = vec![0u8; px.len() * 3];
    crate::par::rows(&mut o, 3 * 256, |r, row| {
        for (i, b) in row.chunks_mut(3).enumerate() {
            let c = px[r * 256 + i] * exposure;
            let c = if curve { agx(c) } else { c.clamp(Vec3::ZERO, Vec3::ONE) };
            for k in 0..3 {
                b[k] = (linear_to_srgb(c[k]) * 255.0 + 0.5) as u8;
            }
        }
    });
    o
}
