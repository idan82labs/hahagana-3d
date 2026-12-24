//! Owen-scrambled Sobol' points whose error is also well distributed over the image.
//!
//! All pixels share one (0,2)-sequence per dimension pair: a pixel owns the block `[morton(x, y) << log2(spp), +spp)`, and the index is shuffled with a
//! nested uniform permutation that differs per dimension (Ahmed & Wonka 2020, with the hash-based Owen scrambling of Burley 2020). So every pixel sees
//! a (0,2)-net, and neighbouring pixels – and any power-of-two prefix of the samples – complement each other: noise looks blue, not white.
use crate::math::{vec2, Vec2, ONE_MINUS_EPS};

#[inline(always)]
pub fn hash(mut x: u32) -> u32 {
    // Ellis' "prospector" integer mix
    x = (x ^ (x >> 16)).wrapping_mul(0x21f0_aaad);
    x = (x ^ (x >> 15)).wrapping_mul(0xd35a_2d97);
    x ^ (x >> 15)
}
#[inline(always)]
pub fn hash2(a: u32, b: u32) -> u32 {
    hash(a ^ hash(b).rotate_left(13).wrapping_add(0x9E37_79B9))
}
/// Laine–Karras style permutation of a bit-reversed number = Owen scrambling (constants by N. Vegdahl)
#[inline(always)]
fn owen(mut x: u32, seed: u32) -> u32 {
    x ^= x.wrapping_mul(0x3d20_adea);
    x = x.wrapping_add(seed);
    x = x.wrapping_mul((seed >> 16) | 1);
    x ^= x.wrapping_mul(0x0552_6c56);
    x ^ x.wrapping_mul(0x53a2_2864)
}
/// second Sobol' dimension before bit reversal: multiplication with the Pascal matrix mod 2, done as a superset transform
#[inline(always)]
fn pascal(mut i: u32) -> u32 {
    i ^= (i >> 1) & 0x5555_5555;
    i ^= (i >> 2) & 0x3333_3333;
    i ^= (i >> 4) & 0x0f0f_0f0f;
    i ^= (i >> 8) & 0x00ff_00ff;
    i ^ (i >> 16)
}
#[inline(always)]
fn to_f32(x: u32) -> f32 {
    (x as f32 * (1.0 / 4_294_967_296.0)).min(ONE_MINUS_EPS)
}
#[inline(always)]
fn spread(mut x: u32) -> u32 {
    x &= 0xffff;
    x = (x | x << 8) & 0x00ff_00ff;
    x = (x | x << 4) & 0x0f0f_0f0f;
    x = (x | x << 2) & 0x3333_3333;
    (x | x << 1) & 0x5555_5555
}
#[inline(always)]
pub fn morton(x: u32, y: u32) -> u32 {
    spread(x) | spread(y) << 1
}

/// One sample path's random numbers. Cheap to copy; `next_*` walks through the dimensions.
#[derive(Clone, Copy, Debug)]
pub struct Sampler {
    index: u32,
    seed: u32,
    dim: u32,
}
impl Sampler {
    /// Sample `s` of pixel (x, y). `log2_spp`: size of the per-pixel block; samples beyond it are allowed and start a new, independent set.
    #[inline]
    pub fn pixel(x: u32, y: u32, s: u32, log2_spp: u32, seed: u32) -> Self {
        let l = log2_spp.min(16);
        let k = (32 - l) / 2; // bits per image axis that fit next to the sample index
        let tile = (x >> k) | (y >> k) << 16;
        let set = s >> l;
        let m = (1u32 << k) - 1;
        Sampler { index: morton(x & m, y & m) << l | (s & ((1 << l) - 1)), seed: hash2(hash2(seed, tile), set), dim: 0 }
    }
    /// Sample `s` of an independent sequence `id` (probes, texels without neighbours, tests)
    #[inline]
    pub fn sequence(id: u32, s: u32, seed: u32) -> Self {
        Sampler { index: s, seed: hash2(seed, id), dim: 0 }
    }
    #[inline(always)]
    pub fn next_2d(&mut self) -> Vec2 {
        let h = hash2(self.seed, self.dim);
        self.dim += 1;
        let i = owen(self.index.reverse_bits(), h).reverse_bits(); // shuffle
        // dimension 0 of Sobol' is the bit reversal of i, and scrambling works on reversed bits: the two reversals cancel
        let x = owen(i, h.wrapping_mul(0x9E37_79B9) ^ 0x51ab_5a3d).reverse_bits();
        let y = owen(pascal(i), h.wrapping_mul(0xC2B2_AE35) ^ 0x7f4a_7c15).reverse_bits();
        vec2(to_f32(x), to_f32(y))
    }
    #[inline(always)]
    pub fn next_1d(&mut self) -> f32 {
        let h = hash2(self.seed, self.dim);
        self.dim += 1;
        let i = owen(self.index.reverse_bits(), h).reverse_bits();
        to_f32(owen(i, h.wrapping_mul(0x9E37_79B9) ^ 0x51ab_5a3d).reverse_bits())
    }
    /// Skip to a fixed dimension (keeps paths of different length stratified against each other)
    #[inline(always)]
    pub fn set_dim(&mut self, d: u32) {
        self.dim = d;
    }
}

/// Reuse one uniform number for a decision with probability `p`: returns the outcome and a fresh uniform number
#[inline(always)]
pub fn reuse(u: f32, p: f32) -> (bool, f32) {
    if u < p {
        (true, (u / p).min(ONE_MINUS_EPS))
    } else {
        (false, ((u - p) / (1.0 - p).max(1e-20)).min(ONE_MINUS_EPS))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    /// every elementary interval of a (0, m, 2)-net holds exactly one point
    fn is_net(p: &[Vec2]) -> bool {
        let m = p.len().trailing_zeros();
        (0..=m).all(|a| {
            let (nx, ny) = (1usize << a, 1usize << (m - a));
            let mut seen = vec![false; p.len()];
            p.iter().all(|q| !std::mem::replace(&mut seen[(q.x * nx as f32) as usize + nx * (q.y * ny as f32) as usize], true))
        })
    }
    #[test]
    fn pixels_are_nets_in_every_dimension() {
        for (x, y) in [(0, 0), (5, 9), (1279, 719), (4000, 3000)] {
            for dim in [0, 1, 7, 40] {
                for (l, n) in [(6, 64), (6, 16), (8, 256), (8, 4)] {
                    let p: Vec<Vec2> = (0..n).map(|s| { let mut q = Sampler::pixel(x, y, s, l, 3); q.set_dim(dim); q.next_2d() }).collect();
                    assert!(is_net(&p), "pixel {x},{y} dim {dim} spp {n}/{}", 1 << l);
                }
            }
        }
    }
    #[test]
    fn neighbours_complement_each_other() {
        // 8x8 pixels with one sample each are a net as well, and integrate a smooth function far better than independent points
        let p: Vec<Vec2> = (0..64).map(|i| Sampler::pixel(16 + i % 8, 24 + i / 8, 0, 0, 1).next_2d()).collect();
        assert!(is_net(&p));
    }
    #[test]
    fn dimensions_are_uncorrelated() {
        let n = 4096;
        let mut c = 0.0;
        for s in 0..n {
            let mut q = Sampler::pixel(3, 4, s, 12, 0);
            let (a, b) = (q.next_2d(), q.next_2d());
            c += (a.x - 0.5) * (b.x - 0.5) + (a.y - 0.5) * (b.y - 0.5);
        }
        assert!((c / n as f32).abs() < 0.004, "{c}");
    }
}
