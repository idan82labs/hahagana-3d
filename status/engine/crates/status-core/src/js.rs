//! Numbers as JavaScript makes them, so that ported functions give the same bytes as before.

/// `Math.round`
#[inline(always)]
pub fn round(x: f64) -> f64 {
    (x + 0.5).floor()
}
/// what a `Uint8ClampedArray` stores: halves go to the even neighbour
#[inline(always)]
pub fn clamped(x: f64) -> u8 {
    x.clamp(0.0, 255.0).round_ties_even() as u8
}
/// `Math.hypot` of V8: related to the greatest value, summed with a compensation (the last bit of the result can differ from a plain square root)
#[inline(always)]
pub fn hypot(v: &[f64]) -> f64 {
    let max = v.iter().fold(0f64, |m, x| m.max(x.abs()));
    if max == 0.0 {
        return 0.0;
    }
    let (mut sum, mut lost) = (0f64, 0f64);
    for x in v {
        let q = x.abs() / max;
        let add = q * q - lost;
        let next = sum + add;
        lost = (next - sum) - add;
        sum = next;
    }
    sum.sqrt() * max
}
/// the generator that the tables of the material system are drawn from
pub struct Lcg(pub u32);
impl Lcg {
    #[inline(always)]
    pub fn next(&mut self) -> f64 {
        self.0 = self.0.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        self.0 as f64 / 4_294_967_296.0
    }
}
