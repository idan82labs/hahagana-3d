//! Four numbers at once: SIMD in WebAssembly, plain arrays elsewhere, so that tests run without a browser.
use std::ops::{Add, BitAnd, BitOr, Div, Mul, Sub};

#[cfg(target_arch = "wasm32")]
mod imp {
    use core::arch::wasm32::*;
    pub type Raw = v128;
    pub use core::arch::wasm32::{f32x4_abs as abs, f32x4_add as add, f32x4_div as div, f32x4_ge as ge, f32x4_lt as lt, f32x4_mul as mul, f32x4_pmax as max, f32x4_pmin as min, f32x4_splat as splat, f32x4_sqrt as sqrt, f32x4_sub as sub, i32x4_bitmask as mask, u32x4_shl as shl, u32x4_splat as word, v128_and as and, v128_bitselect as select, v128_or as or};
    #[inline(always)]
    pub unsafe fn read(p: *const f32) -> Raw {
        v128_load(p as *const v128)
    }
    #[inline(always)]
    pub fn lanes(a: Raw) -> [u32; 4] {
        [u32x4_extract_lane::<0>(a), u32x4_extract_lane::<1>(a), u32x4_extract_lane::<2>(a), u32x4_extract_lane::<3>(a)]
    }
}
#[cfg(not(target_arch = "wasm32"))]
mod imp {
    pub type Raw = [u32; 4];
    use std::array::from_fn as each;
    fn two(a: Raw, b: Raw, f: impl Fn(f32, f32) -> f32) -> Raw {
        each(|i| f(f32::from_bits(a[i]), f32::from_bits(b[i])).to_bits())
    }
    fn test(a: Raw, b: Raw, f: impl Fn(&f32, &f32) -> bool) -> Raw {
        each(|i| if f(&f32::from_bits(a[i]), &f32::from_bits(b[i])) { !0 } else { 0 })
    }
    pub fn add(a: Raw, b: Raw) -> Raw { two(a, b, |a, b| a + b) }
    pub fn sub(a: Raw, b: Raw) -> Raw { two(a, b, |a, b| a - b) }
    pub fn mul(a: Raw, b: Raw) -> Raw { two(a, b, |a, b| a * b) }
    pub fn div(a: Raw, b: Raw) -> Raw { two(a, b, |a, b| a / b) }
    pub fn min(a: Raw, b: Raw) -> Raw { two(a, b, |a, b| if b < a { b } else { a }) }
    pub fn max(a: Raw, b: Raw) -> Raw { two(a, b, |a, b| if a < b { b } else { a }) }
    pub fn sqrt(a: Raw) -> Raw { two(a, a, |a, _| a.sqrt()) }
    pub fn abs(a: Raw) -> Raw { two(a, a, |a, _| a.abs()) }
    pub fn ge(a: Raw, b: Raw) -> Raw { test(a, b, f32::ge) }
    pub fn lt(a: Raw, b: Raw) -> Raw { test(a, b, f32::lt) }
    pub fn splat(x: f32) -> Raw { [x.to_bits(); 4] }
    pub fn word(x: u32) -> Raw { [x; 4] }
    pub fn and(a: Raw, b: Raw) -> Raw { each(|i| a[i] & b[i]) }
    pub fn or(a: Raw, b: Raw) -> Raw { each(|i| a[i] | b[i]) }
    pub fn select(a: Raw, b: Raw, m: Raw) -> Raw { each(|i| a[i] & m[i] | b[i] & !m[i]) }
    pub fn shl(a: Raw, n: u32) -> Raw { each(|i| a[i] << n) }
    pub fn mask(a: Raw) -> u8 { (0..4).map(|i| ((a[i] >> 31) as u8) << i).sum() }
    pub unsafe fn read(p: *const f32) -> Raw { each(|i| (*p.add(i)).to_bits()) }
    pub fn lanes(a: Raw) -> [u32; 4] { a }
}

/// four times f32
#[derive(Clone, Copy)]
pub struct F4(imp::Raw);
/// four times u32, or the answers of a comparison (all bits set = yes)
#[derive(Clone, Copy)]
pub struct U4(imp::Raw);

#[inline(always)]
pub fn f4(x: f32) -> F4 {
    F4(imp::splat(x))
}
#[inline(always)]
pub fn u4(x: u32) -> U4 {
    U4(imp::word(x))
}
macro_rules! op {
    ($t:ident, $trait:ident, $f:ident, $g:ident) => {
        impl $trait for $t {
            type Output = $t;
            #[inline(always)]
            fn $f(self, o: $t) -> $t {
                $t(imp::$g(self.0, o.0))
            }
        }
    };
}
op!(F4, Add, add, add);
op!(F4, Sub, sub, sub);
op!(F4, Mul, mul, mul);
op!(F4, Div, div, div);
op!(U4, BitAnd, bitand, and);
op!(U4, BitOr, bitor, or);
impl F4 {
    /// # Safety
    /// there are four numbers at `p`
    #[inline(always)]
    pub unsafe fn read(p: *const f32) -> F4 {
        F4(imp::read(p))
    }
    #[inline(always)]
    pub fn min(self, o: F4) -> F4 {
        F4(imp::min(self.0, o.0))
    }
    #[inline(always)]
    pub fn max(self, o: F4) -> F4 {
        F4(imp::max(self.0, o.0))
    }
    #[inline(always)]
    pub fn abs(self) -> F4 {
        F4(imp::abs(self.0))
    }
    #[inline(always)]
    pub fn sqrt(self) -> F4 {
        F4(imp::sqrt(self.0))
    }
    #[inline(always)]
    pub fn ge(self, o: F4) -> U4 {
        U4(imp::ge(self.0, o.0))
    }
    #[inline(always)]
    pub fn lt(self, o: F4) -> U4 {
        U4(imp::lt(self.0, o.0))
    }
}
impl U4 {
    #[inline(always)]
    pub fn shl(self, n: u32) -> U4 {
        U4(imp::shl(self.0, n))
    }
    /// where `self` says yes from a, else from b
    #[inline(always)]
    pub fn pick(self, a: U4, b: U4) -> U4 {
        U4(imp::select(a.0, b.0, self.0))
    }
    /// one bit per answer
    #[inline(always)]
    pub fn bits(self) -> u32 {
        imp::mask(self.0) as u32
    }
    #[inline(always)]
    pub fn lanes(self) -> [u32; 4] {
        imp::lanes(self.0)
    }
}
