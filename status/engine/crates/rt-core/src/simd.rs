//! Thin SIMD wrappers: 4 lanes on SSE and WASM simd128, 8 lanes on AVX (two 4-lane halves elsewhere), plain arrays as a last resort.
//!
//! `max_acc` / `min_acc` return the accumulator when the other operand is NaN; the slab test relies on it.

pub trait Lanes: Copy {
    const N: usize;
    unsafe fn load(p: *const f32) -> Self;
    /// lanes given as unsigned bytes, converted to float
    unsafe fn load_u8(p: *const u8) -> Self;
    fn splat(x: f32) -> Self;
    fn add(self, o: Self) -> Self;
    fn sub(self, o: Self) -> Self;
    fn mul(self, o: Self) -> Self;
    fn div(self, o: Self) -> Self;
    /// a * b + c; fused where the hardware has it. Never use it for the edge functions of the watertight test.
    fn mul_add(self, b: Self, c: Self) -> Self;
    fn max_acc(self, acc: Self) -> Self;
    fn min_acc(self, acc: Self) -> Self;
    fn and(self, o: Self) -> Self;
    fn or(self, o: Self) -> Self;
    fn le(self, o: Self) -> Self;
    fn lt(self, o: Self) -> Self;
    fn eq(self, o: Self) -> Self;
    fn bits(self) -> u32;
    unsafe fn store(self, p: *mut f32);
    fn sqrt(self) -> Self;
    /// lanes of `a` where the mask is set, else `b`
    fn select(mask: Self, a: Self, b: Self) -> Self;
}

#[cfg(all(target_arch = "x86_64", target_feature = "sse4.1"))]
mod v4 {
    use core::arch::x86_64::*;
    #[derive(Clone, Copy)]
    #[repr(transparent)]
    pub struct F32x4(pub __m128);
    #[allow(clippy::missing_transmute_annotations)]
    impl super::Lanes for F32x4 {
        const N: usize = 4;
        #[inline(always)]
        unsafe fn load(p: *const f32) -> Self {
            F32x4(_mm_loadu_ps(p))
        }
        #[inline(always)]
        unsafe fn load_u8(p: *const u8) -> Self {
            F32x4(_mm_cvtepi32_ps(_mm_cvtepu8_epi32(_mm_cvtsi32_si128((p as *const i32).read_unaligned()))))
        }
        #[inline(always)]
        fn splat(x: f32) -> Self {
            unsafe { F32x4(_mm_set1_ps(x)) }
        }
        #[inline(always)]
        fn add(self, o: Self) -> Self {
            unsafe { F32x4(_mm_add_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn sub(self, o: Self) -> Self {
            unsafe { F32x4(_mm_sub_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn mul(self, o: Self) -> Self {
            unsafe { F32x4(_mm_mul_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn div(self, o: Self) -> Self {
            unsafe { F32x4(_mm_div_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn mul_add(self, b: Self, c: Self) -> Self {
            #[cfg(target_feature = "fma")]
            unsafe {
                F32x4(_mm_fmadd_ps(self.0, b.0, c.0))
            }
            #[cfg(not(target_feature = "fma"))]
            unsafe {
                F32x4(_mm_add_ps(_mm_mul_ps(self.0, b.0), c.0))
            }
        }
        #[inline(always)]
        fn max_acc(self, acc: Self) -> Self {
            unsafe { F32x4(_mm_max_ps(self.0, acc.0)) }
        }
        #[inline(always)]
        fn min_acc(self, acc: Self) -> Self {
            unsafe { F32x4(_mm_min_ps(self.0, acc.0)) }
        }
        #[inline(always)]
        fn and(self, o: Self) -> Self {
            unsafe { F32x4(_mm_and_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn or(self, o: Self) -> Self {
            unsafe { F32x4(_mm_or_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn le(self, o: Self) -> Self {
            unsafe { F32x4(_mm_cmple_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn lt(self, o: Self) -> Self {
            unsafe { F32x4(_mm_cmplt_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn eq(self, o: Self) -> Self {
            unsafe { F32x4(_mm_cmpeq_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn bits(self) -> u32 {
            unsafe { _mm_movemask_ps(self.0) as u32 }
        }
        #[inline(always)]
        unsafe fn store(self, p: *mut f32) {
            _mm_storeu_ps(p, self.0)
        }
        #[inline(always)]
        fn sqrt(self) -> Self {
            unsafe { F32x4(_mm_sqrt_ps(self.0)) }
        }
        #[inline(always)]
        fn select(m: Self, a: Self, b: Self) -> Self {
            unsafe { F32x4(_mm_blendv_ps(b.0, a.0, m.0)) }
        }
    }
}

#[cfg(all(target_arch = "wasm32", target_feature = "simd128"))]
mod v4 {
    use core::arch::wasm32::*;
    #[derive(Clone, Copy)]
    #[repr(transparent)]
    pub struct F32x4(pub v128);
    impl super::Lanes for F32x4 {
        const N: usize = 4;
        #[inline(always)]
        unsafe fn load(p: *const f32) -> Self {
            F32x4(v128_load(p as *const v128))
        }
        #[inline(always)]
        unsafe fn load_u8(p: *const u8) -> Self {
            let x = v128_load32_zero(p as *const u32);
            F32x4(f32x4_convert_i32x4(i32x4_extend_low_i16x8(i16x8_extend_low_u8x16(x))))
        }
        #[inline(always)]
        fn splat(x: f32) -> Self {
            F32x4(f32x4_splat(x))
        }
        #[inline(always)]
        fn add(self, o: Self) -> Self {
            F32x4(f32x4_add(self.0, o.0))
        }
        #[inline(always)]
        fn sub(self, o: Self) -> Self {
            F32x4(f32x4_sub(self.0, o.0))
        }
        #[inline(always)]
        fn mul(self, o: Self) -> Self {
            F32x4(f32x4_mul(self.0, o.0))
        }
        #[inline(always)]
        fn div(self, o: Self) -> Self {
            F32x4(f32x4_div(self.0, o.0))
        }
        #[inline(always)]
        fn mul_add(self, b: Self, c: Self) -> Self {
            F32x4(f32x4_add(f32x4_mul(self.0, b.0), c.0))
        }
        #[inline(always)]
        fn max_acc(self, acc: Self) -> Self {
            F32x4(f32x4_pmax(acc.0, self.0)) // acc < self ? self : acc
        }
        #[inline(always)]
        fn min_acc(self, acc: Self) -> Self {
            F32x4(f32x4_pmin(acc.0, self.0))
        }
        #[inline(always)]
        fn and(self, o: Self) -> Self {
            F32x4(v128_and(self.0, o.0))
        }
        #[inline(always)]
        fn or(self, o: Self) -> Self {
            F32x4(v128_or(self.0, o.0))
        }
        #[inline(always)]
        fn le(self, o: Self) -> Self {
            F32x4(f32x4_le(self.0, o.0))
        }
        #[inline(always)]
        fn lt(self, o: Self) -> Self {
            F32x4(f32x4_lt(self.0, o.0))
        }
        #[inline(always)]
        fn eq(self, o: Self) -> Self {
            F32x4(f32x4_eq(self.0, o.0))
        }
        #[inline(always)]
        fn bits(self) -> u32 {
            i32x4_bitmask(self.0) as u32
        }
        #[inline(always)]
        unsafe fn store(self, p: *mut f32) {
            v128_store(p as *mut v128, self.0)
        }
        #[inline(always)]
        fn sqrt(self) -> Self {
            F32x4(f32x4_sqrt(self.0))
        }
        #[inline(always)]
        fn select(m: Self, a: Self, b: Self) -> Self {
            F32x4(v128_bitselect(a.0, b.0, m.0))
        }
    }
}

#[cfg(not(any(all(target_arch = "x86_64", target_feature = "sse4.1"), all(target_arch = "wasm32", target_feature = "simd128"))))]
mod v4 {
    #[derive(Clone, Copy)]
    #[repr(C, align(16))]
    pub struct F32x4(pub [f32; 4]);
    #[inline(always)]
    fn zip(a: [f32; 4], b: [f32; 4], f: impl Fn(f32, f32) -> f32) -> F32x4 {
        F32x4([f(a[0], b[0]), f(a[1], b[1]), f(a[2], b[2]), f(a[3], b[3])])
    }
    #[inline(always)]
    fn m(b: bool) -> f32 {
        f32::from_bits(if b { u32::MAX } else { 0 })
    }
    impl super::Lanes for F32x4 {
        const N: usize = 4;
        #[inline(always)]
        unsafe fn load(p: *const f32) -> Self {
            F32x4((p as *const [f32; 4]).read_unaligned())
        }
        #[inline(always)]
        unsafe fn load_u8(p: *const u8) -> Self {
            F32x4((p as *const [u8; 4]).read_unaligned().map(|x| x as f32))
        }
        #[inline(always)]
        fn splat(x: f32) -> Self {
            F32x4([x; 4])
        }
        #[inline(always)]
        fn add(self, o: Self) -> Self {
            zip(self.0, o.0, |a, b| a + b)
        }
        #[inline(always)]
        fn sub(self, o: Self) -> Self {
            zip(self.0, o.0, |a, b| a - b)
        }
        #[inline(always)]
        fn mul(self, o: Self) -> Self {
            zip(self.0, o.0, |a, b| a * b)
        }
        #[inline(always)]
        fn div(self, o: Self) -> Self {
            zip(self.0, o.0, |a, b| a / b)
        }
        #[inline(always)]
        fn mul_add(self, b: Self, c: Self) -> Self {
            self.mul(b).add(c)
        }
        #[inline(always)]
        fn max_acc(self, acc: Self) -> Self {
            zip(self.0, acc.0, |a, b| if a > b { a } else { b })
        }
        #[inline(always)]
        fn min_acc(self, acc: Self) -> Self {
            zip(self.0, acc.0, |a, b| if a < b { a } else { b })
        }
        #[inline(always)]
        fn and(self, o: Self) -> Self {
            zip(self.0, o.0, |a, b| f32::from_bits(a.to_bits() & b.to_bits()))
        }
        #[inline(always)]
        fn or(self, o: Self) -> Self {
            zip(self.0, o.0, |a, b| f32::from_bits(a.to_bits() | b.to_bits()))
        }
        #[inline(always)]
        fn le(self, o: Self) -> Self {
            zip(self.0, o.0, |a, b| m(a <= b))
        }
        #[inline(always)]
        fn lt(self, o: Self) -> Self {
            zip(self.0, o.0, |a, b| m(a < b))
        }
        #[inline(always)]
        fn eq(self, o: Self) -> Self {
            zip(self.0, o.0, |a, b| m(a == b))
        }
        #[inline(always)]
        fn bits(self) -> u32 {
            (0..4).fold(0, |r, i| r | (self.0[i].to_bits() >> 31) << i)
        }
        #[inline(always)]
        unsafe fn store(self, p: *mut f32) {
            (p as *mut [f32; 4]).write_unaligned(self.0)
        }
        #[inline(always)]
        fn sqrt(self) -> Self {
            F32x4(self.0.map(f32::sqrt))
        }
        #[inline(always)]
        fn select(m: Self, a: Self, b: Self) -> Self {
            F32x4(std::array::from_fn(|i| if m.0[i].to_bits() >> 31 != 0 { a.0[i] } else { b.0[i] }))
        }
    }
}
pub use v4::F32x4;

#[cfg(all(target_arch = "x86_64", target_feature = "avx2", target_feature = "fma"))]
mod v8 {
    use core::arch::x86_64::*;
    #[derive(Clone, Copy)]
    #[repr(transparent)]
    pub struct F32x8(pub __m256);
    impl super::Lanes for F32x8 {
        const N: usize = 8;
        #[inline(always)]
        unsafe fn load(p: *const f32) -> Self {
            F32x8(_mm256_loadu_ps(p))
        }
        #[inline(always)]
        unsafe fn load_u8(p: *const u8) -> Self {
            F32x8(_mm256_cvtepi32_ps(_mm256_cvtepu8_epi32(_mm_loadl_epi64(p as *const __m128i))))
        }
        #[inline(always)]
        fn splat(x: f32) -> Self {
            unsafe { F32x8(_mm256_set1_ps(x)) }
        }
        #[inline(always)]
        fn add(self, o: Self) -> Self {
            unsafe { F32x8(_mm256_add_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn sub(self, o: Self) -> Self {
            unsafe { F32x8(_mm256_sub_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn mul(self, o: Self) -> Self {
            unsafe { F32x8(_mm256_mul_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn div(self, o: Self) -> Self {
            unsafe { F32x8(_mm256_div_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn mul_add(self, b: Self, c: Self) -> Self {
            unsafe { F32x8(_mm256_fmadd_ps(self.0, b.0, c.0)) }
        }
        #[inline(always)]
        fn max_acc(self, acc: Self) -> Self {
            unsafe { F32x8(_mm256_max_ps(self.0, acc.0)) }
        }
        #[inline(always)]
        fn min_acc(self, acc: Self) -> Self {
            unsafe { F32x8(_mm256_min_ps(self.0, acc.0)) }
        }
        #[inline(always)]
        fn and(self, o: Self) -> Self {
            unsafe { F32x8(_mm256_and_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn or(self, o: Self) -> Self {
            unsafe { F32x8(_mm256_or_ps(self.0, o.0)) }
        }
        #[inline(always)]
        fn le(self, o: Self) -> Self {
            unsafe { F32x8(_mm256_cmp_ps::<_CMP_LE_OQ>(self.0, o.0)) }
        }
        #[inline(always)]
        fn lt(self, o: Self) -> Self {
            unsafe { F32x8(_mm256_cmp_ps::<_CMP_LT_OQ>(self.0, o.0)) }
        }
        #[inline(always)]
        fn eq(self, o: Self) -> Self {
            unsafe { F32x8(_mm256_cmp_ps::<_CMP_EQ_OQ>(self.0, o.0)) }
        }
        #[inline(always)]
        fn bits(self) -> u32 {
            unsafe { _mm256_movemask_ps(self.0) as u32 }
        }
        #[inline(always)]
        unsafe fn store(self, p: *mut f32) {
            _mm256_storeu_ps(p, self.0)
        }
        #[inline(always)]
        fn sqrt(self) -> Self {
            unsafe { F32x8(_mm256_sqrt_ps(self.0)) }
        }
        #[inline(always)]
        fn select(m: Self, a: Self, b: Self) -> Self {
            unsafe { F32x8(_mm256_blendv_ps(b.0, a.0, m.0)) }
        }
    }
}

#[cfg(not(all(target_arch = "x86_64", target_feature = "avx2", target_feature = "fma")))]
mod v8 {
    use super::{F32x4, Lanes};
    #[derive(Clone, Copy)]
    pub struct F32x8(pub F32x4, pub F32x4);
    impl Lanes for F32x8 {
        const N: usize = 8;
        #[inline(always)]
        unsafe fn load(p: *const f32) -> Self {
            F32x8(F32x4::load(p), F32x4::load(p.add(4)))
        }
        #[inline(always)]
        unsafe fn load_u8(p: *const u8) -> Self {
            F32x8(F32x4::load_u8(p), F32x4::load_u8(p.add(4)))
        }
        #[inline(always)]
        fn splat(x: f32) -> Self {
            F32x8(F32x4::splat(x), F32x4::splat(x))
        }
        #[inline(always)]
        fn add(self, o: Self) -> Self {
            F32x8(self.0.add(o.0), self.1.add(o.1))
        }
        #[inline(always)]
        fn sub(self, o: Self) -> Self {
            F32x8(self.0.sub(o.0), self.1.sub(o.1))
        }
        #[inline(always)]
        fn mul(self, o: Self) -> Self {
            F32x8(self.0.mul(o.0), self.1.mul(o.1))
        }
        #[inline(always)]
        fn div(self, o: Self) -> Self {
            F32x8(self.0.div(o.0), self.1.div(o.1))
        }
        #[inline(always)]
        fn mul_add(self, b: Self, c: Self) -> Self {
            F32x8(self.0.mul_add(b.0, c.0), self.1.mul_add(b.1, c.1))
        }
        #[inline(always)]
        fn max_acc(self, a: Self) -> Self {
            F32x8(self.0.max_acc(a.0), self.1.max_acc(a.1))
        }
        #[inline(always)]
        fn min_acc(self, a: Self) -> Self {
            F32x8(self.0.min_acc(a.0), self.1.min_acc(a.1))
        }
        #[inline(always)]
        fn and(self, o: Self) -> Self {
            F32x8(self.0.and(o.0), self.1.and(o.1))
        }
        #[inline(always)]
        fn or(self, o: Self) -> Self {
            F32x8(self.0.or(o.0), self.1.or(o.1))
        }
        #[inline(always)]
        fn le(self, o: Self) -> Self {
            F32x8(self.0.le(o.0), self.1.le(o.1))
        }
        #[inline(always)]
        fn lt(self, o: Self) -> Self {
            F32x8(self.0.lt(o.0), self.1.lt(o.1))
        }
        #[inline(always)]
        fn eq(self, o: Self) -> Self {
            F32x8(self.0.eq(o.0), self.1.eq(o.1))
        }
        #[inline(always)]
        fn bits(self) -> u32 {
            self.0.bits() | self.1.bits() << 4
        }
        #[inline(always)]
        unsafe fn store(self, p: *mut f32) {
            self.0.store(p);
            self.1.store(p.add(4));
        }
        #[inline(always)]
        fn sqrt(self) -> Self {
            F32x8(self.0.sqrt(), self.1.sqrt())
        }
        #[inline(always)]
        fn select(m: Self, a: Self, b: Self) -> Self {
            F32x8(F32x4::select(m.0, a.0, b.0), F32x4::select(m.1, a.1, b.1))
        }
    }
}
pub use v8::F32x8;

#[cfg(test)]
mod tests {
    use super::*;
    fn check<V: Lanes>() {
        let a: Vec<f32> = (0..V::N).map(|i| i as f32 - 1.5).collect();
        let b: Vec<f32> = (0..V::N).map(|i| if i % 2 == 0 { 0.25 } else { -3.0 }).collect();
        let nan = vec![f32::NAN; V::N];
        unsafe {
            let (x, y, z) = (V::load(a.as_ptr()), V::load(b.as_ptr()), V::load(nan.as_ptr()));
            let get = |v: V| {
                let mut o = vec![0f32; V::N];
                v.store(o.as_mut_ptr());
                o
            };
            for i in 0..V::N {
                assert_eq!(get(x.add(y))[i], a[i] + b[i]);
                assert_eq!(get(x.sub(y))[i], a[i] - b[i]);
                assert_eq!(get(x.mul(y))[i], a[i] * b[i]);
                assert_eq!(get(x.div(y))[i], a[i] / b[i]);
                assert_eq!(get(x.max_acc(y))[i], a[i].max(b[i]));
                assert_eq!(get(x.min_acc(y))[i], a[i].min(b[i]));
                assert_eq!(get(z.max_acc(y))[i], b[i], "NaN must lose");
                assert_eq!(get(z.min_acc(y))[i], b[i], "NaN must lose");
                assert_eq!(x.le(y).bits() >> i & 1 == 1, a[i] <= b[i]);
                assert_eq!(x.lt(y).bits() >> i & 1 == 1, a[i] < b[i]);
                assert_eq!(x.eq(x).bits() >> i & 1, 1);
                assert_eq!(z.eq(z).bits() >> i & 1, 0);
                assert_eq!(get(V::select(x.lt(y), x, y))[i], a[i].min(b[i]));
                assert_eq!(get(x.mul(x).sqrt())[i], a[i].abs());
            }
            let bytes: Vec<u8> = (0..V::N as u8).map(|i| 255 - i * 30).collect();
            assert_eq!(get(V::load_u8(bytes.as_ptr())), bytes.iter().map(|&x| x as f32).collect::<Vec<_>>());
        }
    }
    #[test]
    fn lanes4() {
        check::<F32x4>()
    }
    #[test]
    fn lanes8() {
        check::<F32x8>()
    }
}
