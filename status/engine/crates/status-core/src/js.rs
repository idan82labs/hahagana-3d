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
/// the generator that the tables of the material system are drawn from
pub struct Lcg(pub u32);
impl Lcg {
    #[inline(always)]
    pub fn next(&mut self) -> f64 {
        self.0 = self.0.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        self.0 as f64 / 4_294_967_296.0
    }
}
