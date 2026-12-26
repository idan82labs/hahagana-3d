//! Bit layout of the scene as the GLSL tracer (src/rt/trace.glsl.js) reads it. This file and the unpacking code over there are the only places that know it.
//!
//! The scene is an array of cells, 8 words = 2 RGBA32UI texels each, 1024 cells per texture row. A second array of the same shape, in the lower half of the
//! texture, holds 8 more words per cell that only shading needs. Whatever a ray visits - inner node, two triangles, instance - is one cell: 2 fetches.
//! A reference is `kind << 20 | cell`.
//!
//! Node: 4 child boxes with 6 bits per plane, relative to a 16 bit origin with a power-of-two step per axis; per child kind and offset from a common base.
//! Wide node, for phones (WebGPU): the same in two cells, planes as half floats around an origin of three half floats. Twice the memory, but on their cards taking bits
//!   apart costs more than anything else in the test of the boxes, and tighter boxes save every sixth step. Which kind a scene has is one switch for all of it.
//! Pair: 4 corners a b c e with 20 bits per coordinate = triangles (a b c) and (a c e), material row, flags. One corner twice = a single triangle.
//! Instance: world -> grid of its hierarchy as yaw rotation, scale and offset (8 numbers), and the reference where to enter.
use rt_core::math::*;

pub type Cell = [u32; 8];
pub const CELLS_PER_ROW: usize = 1024;
pub const CELL_BITS: u32 = 20;
pub const CELL_MASK: u32 = (1 << CELL_BITS) - 1;
/// Kinds of a reference: 0 = nothing, 1..=LEAF_MAX = that many pairs in consecutive cells
pub const LEAF_MAX: u32 = 5;
pub const INSTANCE: u32 = 6;
pub const NODE: u32 = 7;
#[inline(always)]
pub fn reference(kind: u32, cell: u32) -> u32 {
    kind << CELL_BITS | cell
}

/// 16 bits next to the corners of a pair
pub mod meta {
    /// rows of the material table; the number is in bits 0..=8 and 15
    pub const MATERIALS: u32 = 1024;
    pub fn pack(row: u32) -> u32 {
        row & 511 | (row >> 9 & 1) << 15
    }
    pub fn row(meta: u32) -> u32 {
        meta & 511 | (meta >> 15 & 1) << 9
    }
    pub const TWO_SIDED: u32 = 1 << 9;
    pub const FOLIAGE: u32 = 1 << 10;
    /// does not stop shadow rays
    pub const GLASS: u32 = 1 << 11;
    /// uv is stored in 1/8192 (atlas coordinates) instead of 1/64 (metres)
    pub const UNIT_UV: u32 = 1 << 12;
    /// uv is the place in the lightmap atlas (with UNIT_UV): triangles of different charts must not share corners
    pub const LIGHTMAP: u32 = 1 << 13;
    /// light source: does not stop shadow rays either, so that they can aim at the middle of a lamp
    pub const LAMP: u32 = 1 << 14;
}

/// Integer grid of one hierarchy: boxes use whole units (16 bit), corners sixteenths (20 bit). Uniform, so angles survive.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Grid {
    pub org: Vec3,
    /// units per metre
    pub s: f32,
}
impl Grid {
    pub const UNITS: f32 = 65535.0;
    pub const SUB: f32 = 16.0;
    pub fn fit(b: Aabb) -> Grid {
        const ROOM: f32 = 8.0;
        let s = (Grid::UNITS - 2.0 * ROOM) / max3(b.extent()).max(1e-3);
        Grid { org: b.lo - Vec3::splat(ROOM / s), s }
    }
    /// Cube around `center`
    pub fn cube(center: Vec3, half: f32) -> Grid {
        Grid { org: center - Vec3::splat(half), s: Grid::UNITS / (2.0 * half) }
    }
    pub fn bounds(&self) -> Aabb {
        Aabb::new(self.org, self.org + Vec3::splat(Grid::UNITS / self.s))
    }
    /// Nearest corner position; outside of the grid = clamped
    #[inline]
    pub fn corner(&self, p: Vec3) -> [u32; 3] {
        ((p - self.org) * (self.s * Grid::SUB)).to_array().map(|v| (v + 0.5).clamp(0.0, 1_048_575.0) as u32)
    }
    pub fn point(&self, q: [u32; 3]) -> Vec3 {
        self.org + Vec3::from(q.map(|v| v as f32)) / (self.s * Grid::SUB)
    }
}

/// Box in grid units
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Box16 {
    pub lo: [u32; 3],
    pub hi: [u32; 3],
}
/// (reference relative to the base cell: kind, offset), box
pub type Child = (u32, u32, Box16);

pub fn encode_node(base: u32, kids: &[Child]) -> Cell {
    debug_assert!(kids.len() <= 4 && base <= CELL_MASK);
    let mut c = [0u32; 8];
    let lo: [u32; 3] = std::array::from_fn(|a| kids.iter().map(|k| k.2.lo[a]).min().unwrap_or(0));
    let mut e = [0u32; 3];
    for a in 0..3 {
        let top = kids.iter().map(|k| k.2.hi[a]).max().unwrap_or(0);
        while (top - lo[a]).div_ceil(1 << e[a]) > 63 {
            e[a] += 1;
        }
        let (mut l, mut h) = (0u32, 0u32);
        for i in 0..4 {
            // absent children get an inverted box: no ray can hit it, so nobody has to look at the kind
            let (ql, qh) = kids.get(i).map_or((63, 0), |k| ((k.2.lo[a] - lo[a]) >> e[a], (k.2.hi[a] - lo[a]).div_ceil(1 << e[a])));
            l |= ql << (6 * i);
            h |= qh << (6 * i);
        }
        c[2 * a] = l | (lo[a] & 255) << 24;
        c[2 * a + 1] = h | (lo[a] >> 8) << 24;
    }
    for (i, k) in kids.iter().enumerate() {
        debug_assert!(k.0 < 8 && k.1 < 32);
        c[6] |= (k.0 << 5 | k.1) << (8 * i);
    }
    c[7] = base | e[0] << 20 | e[1] << 24 | e[2] << 28;
    c
}
/// Children of a node: (reference, box); the inverse of `encode_node`, boxes as wide as a ray sees them
pub fn decode_node(c: &Cell) -> impl Iterator<Item = (u32, Box16)> + '_ {
    let base = c[7] & CELL_MASK;
    (0..4).filter_map(move |i| {
        let m = c[6] >> (8 * i) & 255;
        (m >> 5 != 0).then(|| {
            let f = |a: usize, h: usize| (c[2 * a] >> 24 | (c[2 * a + 1] >> 24) << 8) + ((c[2 * a + h] >> (6 * i) & 63) << (c[7] >> (20 + 4 * a) & 15));
            (reference(m >> 5, base + (m & 31)), Box16 { lo: [f(0, 0), f(1, 0), f(2, 0)], hi: [f(0, 1), f(1, 1), f(2, 1)] })
        })
    })
}

/// Largest half float (bits) that is not above a whole number, or the smallest one that is not below
fn half(v: u32, up: bool) -> u32 {
    if v == 0 {
        return 0;
    }
    let e = 31 - v.leading_zeros();
    let m = if e <= 10 { v << (10 - e) } else { (v + if up { (1 << (e - 10)) - 1 } else { 0 }) >> (e - 10) };
    ((e + 15) << 10) + m - 1024
}
/// The whole number that a half float from `half` stands for
fn whole(h: u32) -> u32 {
    if h == 0 {
        return 0;
    }
    let (e, m) = ((h >> 10) - 15, (h & 1023) + 1024);
    if e <= 10 { m >> (10 - e) } else { m << (e - 10) }
}
/// Lower planes of the four boxes along x, then the upper ones; y and z likewise; origin; two words with kind (bits 20..=22, 25..=27) and offset (0..=4, 5..=9) of two
/// children each, with the lower and the upper half of the base cell in between (10..=19)
pub fn encode_wide(base: u32, kids: &[Child]) -> [Cell; 2] {
    debug_assert!(kids.len() <= 4 && base <= CELL_MASK);
    let mut c = [0u32; 16];
    for a in 0..3 {
        let org = half(kids.iter().map(|k| k.2.lo[a]).min().unwrap_or(0), false);
        c[12 + a / 2] |= org << (16 * (a & 1));
        for i in 0..4 {
            // absent children: the largest number below, the smallest above
            let (l, h) = kids.get(i).map_or((0x7bff, 0xfbff), |k| (half(k.2.lo[a] - whole(org), false), half(k.2.hi[a] - whole(org), true)));
            c[4 * a + i / 2] |= l << (16 * (i & 1));
            c[4 * a + 2 + i / 2] |= h << (16 * (i & 1));
        }
    }
    for (i, k) in kids.iter().enumerate() {
        debug_assert!(k.0 < 8 && k.1 < 32);
        c[14 + i / 2] |= (k.0 << CELL_BITS | k.1) << (5 * (i & 1));
    }
    let (a, b) = c.split_at(8);
    let mut out = [a.try_into().unwrap(), b.try_into().unwrap()];
    move_wide(&mut out[1], base);
    out
}
/// Second cell of a wide node: the children lie `by` cells further on
pub fn move_wide(c: &mut Cell, by: u32) {
    let base = wide_base(c) + by;
    c[6] = c[6] & !(1023 << 10) | (base & 1023) << 10;
    c[7] = c[7] & !(1023 << 10) | base & 1023 << 10;
}
pub fn wide_base(c: &Cell) -> u32 {
    c[6] >> 10 & 1023 | c[7] & 1023 << 10
}
/// Children of a wide node, as `decode_node`
pub fn decode_wide(c: [&Cell; 2]) -> impl Iterator<Item = (u32, Box16)> + '_ {
    let base = wide_base(c[1]);
    (0..4).filter_map(move |i| {
        let m = c[1][6 + i / 2] >> (5 * (i & 1)) & 0x70_001f;
        let word = |k: usize| c[k / 8][k % 8] >> (16 * (i & 1)) & 0xffff;
        (m >> CELL_BITS != 0).then(|| {
            let f = |a: usize, h: usize| whole(c[1][4 + a / 2] >> (16 * (a & 1)) & 0xffff) + whole(word(4 * a + 2 * h + i / 2));
            (base + m, Box16 { lo: [f(0, 0), f(1, 0), f(2, 0)], hi: [f(0, 1), f(1, 1), f(2, 1)] })
        })
    })
}
/// Children of the node at `cell`, whichever kind the scene has
pub fn kids(cells: &[Cell], cell: u32, wide: bool) -> Vec<(u32, Box16)> {
    let i = cell as usize;
    if wide { decode_wide([&cells[i], &cells[i + 1]]).collect() } else { decode_node(&cells[i]).collect() }
}

/// Coordinates are ordered x of all corners, then y, then z: the first 8 sit in the low 20 bits of the 8 words, the last 4 are shared out over the high bits
pub fn encode_pair(v: &[[u32; 3]; 4], meta: u32) -> Cell {
    let mut c = [0u32; 8];
    for i in 0..4 {
        c[i] = v[i][0] | (v[i][2] & 0xfff) << 20;
        c[4 + i] = v[i][1] | (v[i][2] >> 12) << 20 | (meta >> (4 * i) & 15) << 28;
    }
    c
}
pub fn decode_pair(c: &Cell) -> ([[u32; 3]; 4], u32) {
    let v = std::array::from_fn(|i| [c[i] & CELL_MASK, c[4 + i] & CELL_MASK, c[i] >> 20 | (c[4 + i] >> 20 & 255) << 12]);
    (v, (0..4).map(|i| (c[4 + i] >> 28) << (4 * i)).sum())
}

/// Shading data of a pair: tint and occlusion of the 4 corners as RGBA8, then uv (2 x 14 bit) with 4 bits of the office number each
pub fn encode_attr(tint: [u32; 4], uv: [Vec2; 4], office: u32, unit_uv: bool) -> Cell {
    let q = |v: f32| ((if unit_uv { (v + 0.5) * 8192.0 } else { v * 64.0 + 8192.0 }) + 0.5).clamp(0.0, 16383.0) as u32;
    let mut c = [0u32; 8];
    for i in 0..4 {
        c[i] = tint[i];
        c[4 + i] = q(uv[i].x) | q(uv[i].y) << 14 | (office >> (4 * i) & 15) << 28;
    }
    c
}
pub fn attr_office(c: &Cell) -> u32 {
    (0..4).map(|i| (c[4 + i] >> 28) << (4 * i)).sum()
}

/// Placement of a hierarchy: position, rotation about the vertical (degrees, as `placement` in rt-core) and scale
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Place {
    pub at: Vec3,
    pub yaw: f32,
    pub scale: f32,
}
impl Place {
    pub fn matrix(&self) -> Affine3A {
        Affine3A::from_translation(self.at) * Affine3A::from_rotation_y(self.yaw.to_radians()) * Affine3A::from_scale(Vec3::splat(self.scale))
    }
    /// World -> grid: x' = a x + b z + tx, y' = c y + ty, z' = a z - b x + tz
    pub fn encode(&self, g: &Grid, enter: u32, tag: u32) -> Cell {
        let (sin, cos) = self.yaw.to_radians().sin_cos();
        let k = g.s / self.scale;
        let (a, b) = (cos * k, -sin * k);
        let t = |v: f32, org: f32| (v - org * g.s).to_bits();
        [
            a.to_bits(), b.to_bits(), t(-(a * self.at.x + b * self.at.z), g.org.x), t(-(a * self.at.z - b * self.at.x), g.org.z),
            k.to_bits(), t(-k * self.at.y, g.org.y), enter, tag,
        ]
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use rt_core::testscene::Rng;
    #[test]
    fn nodes_and_pairs_survive_encoding() {
        let mut r = Rng::new(3);
        for _ in 0..20_000 {
            let size = 1 + r.u32() % 40_000;
            let at: [u32; 3] = std::array::from_fn(|_| r.u32() % (65_535 - size));
            let n = 1 + r.u32() as usize % 4;
            let kids: Vec<Child> = (0..n)
                .map(|i| {
                    let lo: [u32; 3] = std::array::from_fn(|a| at[a] + r.u32() % size);
                    let hi = std::array::from_fn(|a| (lo[a] + r.u32() % size).min(65_535));
                    (1 + r.u32() % 7, i as u32 * 5, Box16 { lo, hi })
                })
                .collect();
            let c = encode_node(77_777, &kids);
            let d: Vec<_> = decode_node(&c).collect();
            assert_eq!(d.len(), n);
            for (k, (rf, b)) in kids.iter().zip(&d) {
                assert_eq!(*rf, reference(k.0, 77_777 + k.1));
                for a in 0..3 {
                    let step = 1 << (c[7] >> (20 + 4 * a) & 15);
                    assert!(b.lo[a] <= k.2.lo[a] && b.hi[a] >= k.2.hi[a] && k.2.lo[a] - b.lo[a] < step && b.hi[a] - k.2.hi[a] < step);
                }
            }
            let mut w = encode_wide(70_000, &kids);
            move_wide(&mut w[1], 7_777);
            let d: Vec<_> = decode_wide([&w[0], &w[1]]).collect();
            assert_eq!(d.len(), n);
            for (k, (rf, b)) in kids.iter().zip(&d) {
                assert_eq!(*rf, reference(k.0, 77_777 + k.1));
                for a in 0..3 {
                    let low = kids.iter().map(|k| k.2.lo[a]).min().unwrap();
                    let off = |v: u32| 1 + (v - low + 32) / 1024;
                    assert!(b.lo[a] <= k.2.lo[a] && b.hi[a] >= k.2.hi[a] && k.2.lo[a] - b.lo[a] <= off(k.2.lo[a]) && b.hi[a] - k.2.hi[a] <= off(k.2.hi[a]));
                }
            }
            let v: [[u32; 3]; 4] = std::array::from_fn(|_| std::array::from_fn(|_| r.u32() & CELL_MASK));
            let m = r.u32() & 0xffff;
            assert_eq!(decode_pair(&encode_pair(&v, m)), (v, m));
            let o = r.u32() & 0xffff;
            assert_eq!(attr_office(&encode_attr([0; 4], [Vec2::ZERO; 4], o, false)), o);
        }
    }
    #[test]
    fn instances_match_the_placement_matrix() {
        let mut r = Rng::new(5);
        for _ in 0..200 {
            let p = Place { at: (r.v3() - 0.5) * 200.0, yaw: r.range(-360.0, 360.0), scale: r.range(0.3, 3.0) };
            let g = Grid::fit(Aabb::new(r.v3() - 1.0, r.v3() + 2.0));
            let c = p.encode(&g, 1, 2);
            let f = |i: usize| f32::from_bits(c[i]);
            let q = r.v3() * 2.0 - 0.5;
            let w = p.matrix().transform_point3(q);
            let x = vec3(f(0) * w.x + f(1) * w.z + f(2), f(4) * w.y + f(5), f(0) * w.z - f(1) * w.x + f(3));
            assert!((g.org + x / g.s - q).length() < 1e-4 * (1.0 + 60.0 / p.scale), "{q} {}", g.org + x / g.s);
        }
    }
}
