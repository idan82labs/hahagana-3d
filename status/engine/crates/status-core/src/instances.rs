//! What is drawn of the instances (src/render/instancer.js): frustum, size on the screen, hidden floors, level of detail with its cross-fade, and the draw lists of the
//! multi-draw calls. The decisions are those of the JavaScript over there, in the same order and precision (test: src/core/test/instances.mjs). What makes it fast: blocks of
//! up to 64 neighbours that are looked at together, then four at a time in single precision with a margin, and the exact test only for what is left.

const LW: usize = 1024; // ids per row of the list texture
const BLOCK: usize = 64;
const CAST: u8 = 1;
const INSIDE: u8 = 2;
const PLANT: u8 = 4;
const MOVES: u8 = 8;
pub const SX: usize = 192;
pub const SY: usize = 128;

/// One view as JavaScript sees it; `args` in instancer.js has the same order
#[repr(C)]
pub struct View {
    /// left, right, bottom, top: unit normals pointing inwards, and distance
    planes: [f64; 16],
    eye: [f64; 3],
    forward: [f64; 3],
    /// end of everything, in radii
    end: f64,
    foliage: f64,
    spin: f64,
    /// floor the camera is on, -1 = outside
    here: f64,
    /// bit per floor that is laid open
    open: f64,
    slabs: f64,
    band: f64,
    once: f64,
    /// radius below which casters of the cascade are left out: outside, inside; size of a texel
    small: [f64; 2],
    texel: f64,
    level_y: [f64; 13],
    level_on: [f64; 13],
    /// how much coarser a floor is drawn
    coarser: [f64; 13],
}

#[derive(Clone, Copy)]
struct Block {
    from: u32,
    to: u32,
    level: i8,
    flags: u8,
    mid: [f32; 3],
    half: [f32; 3],
    r: f32,
}
#[derive(Clone, Copy)]
struct Entry {
    bucket: u32,
    start: u32,
    count: u32,
    lod: u32,
}
/// one mesh with its multi-draw call: entries that can occur in it, where its numbers start in `calls`
#[derive(Default)]
struct Set {
    entries: Vec<Entry>,
    first: usize,
    far: bool,
}
#[derive(Default)]
struct Lists {
    sets: Vec<Set>,
    ids: Vec<u32>,
    table: Vec<f32>,
    /// starts, counts, instances of all sets one behind the other
    calls: [Vec<i32>; 3],
    /// per set: number of calls, first row of `table`
    used: Vec<u32>,
    /// what the graphics card has
    sent: (Vec<u32>, Vec<f32>),
    /// ids, draws, triangles, triangles without prepass, first and end of the rows that changed: ids, table
    out: [f64; 8],
}

#[derive(Default)]
pub struct Instances {
    cap: usize,
    n: usize,
    moving: usize,
    /// x, y above its floor, z, radius, scale, way to the glass line, radius in plan, top, bottom
    col: [Vec<f32>; 9],
    /// 12 numbers per instance as the shader reads them; [7] = random number
    data: Vec<f32>,
    asset: Vec<u16>,
    level: Vec<i8>,
    flags: Vec<u8>,
    /// levels of detail to draw: bits 0-3 with prepass, 4-7 without; of the view, of the cascade
    mask: [Vec<u8>; 2],
    blocks: Vec<Block>,
    /// visible ones: moving, resting
    seen: [Vec<u32>; 2],
    lods: Vec<u8>,
    limit: Vec<f32>,
    size: Vec<f32>,
    bucket: Vec<u32>,
    offset: Vec<u32>,
    slab: Vec<Vec<u8>>,
    lists: [Lists; 2],
}

/// bit k is set if instance i + k may be visible
#[cfg(target_arch = "wasm32")]
#[inline(always)]
#[allow(clippy::too_many_arguments)]
unsafe fn four(c: &[Vec<f32>; 9], i: usize, v: &Fast, y0: f32, planes: usize) -> u32 {
    use core::arch::wasm32::*;
    let get = |k: usize| v128_load(c[k].as_ptr().add(i) as *const v128);
    let s = f32x4_splat;
    let mad = |a, b, c| f32x4_add(f32x4_mul(a, b), c);
    let (x, y, z, r) = (get(0), f32x4_add(get(1), s(y0)), get(2), get(3));
    let mut ok = i32x4_splat(-1);
    let mut m = f32x4_mul(r, s(1.25));
    if v.view {
        let (dx, dy, dz) = (f32x4_sub(x, s(v.eye[0])), f32x4_sub(y, s(v.eye[1])), f32x4_sub(z, s(v.eye[2])));
        let d = f32x4_sqrt(mad(dx, dx, mad(dy, dy, f32x4_mul(dz, dz))));
        ok = v128_and(f32x4_le(f32x4_mul(d, s(v.k)), mad(r, s(v.end), s(0.01))), f32x4_ge(mad(dx, s(v.forward[0]), mad(dy, s(v.forward[1]), f32x4_mul(dz, s(v.forward[2])))), f32x4_sub(f32x4_mul(r, s(-1.5)), s(0.01))));
        m = mad(d, s(v.wide), m);
    }
    m = f32x4_neg(f32x4_add(m, s(0.01)));
    for p in &v.planes[..planes] {
        ok = v128_and(ok, f32x4_ge(mad(x, s(p[0]), mad(y, s(p[1]), mad(z, s(p[2]), s(p[3])))), m));
    }
    i32x4_bitmask(ok) as u32
}
#[cfg(not(target_arch = "wasm32"))]
#[inline(always)]
unsafe fn four(c: &[Vec<f32>; 9], i: usize, v: &Fast, y0: f32, planes: usize) -> u32 {
    (0..4).filter(|&k| i + k < c[0].len()).map(|k| {
        let j = i + k;
        let (x, y, z, r) = (c[0][j], c[1][j] + y0, c[2][j], c[3][j]);
        let (mut ok, mut m) = (true, r * 1.25 + 0.01);
        if v.view {
            let q = [x - v.eye[0], y - v.eye[1], z - v.eye[2]];
            let d = (q[0] * q[0] + q[1] * q[1] + q[2] * q[2]).sqrt();
            ok = d * v.k <= r * v.end + 0.01 && q[0] * v.forward[0] + q[1] * v.forward[1] + q[2] * v.forward[2] >= -1.5 * r - 0.01;
            m += d * v.wide;
        }
        ((ok && v.planes[..planes].iter().all(|p| p[0] * x + p[1] * y + p[2] * z + p[3] >= -m)) as u32) << k
    }).sum()
}
/// the view in single precision, for one floor
struct Fast {
    view: bool,
    planes: [[f32; 4]; 4],
    eye: [f32; 3],
    forward: [f32; 3],
    end: f32,
    k: f32,
    wide: f32,
}

impl Instances {
    pub fn reserve(&mut self, cap: usize) {
        let cap = cap.next_multiple_of(LW);
        if cap > self.cap {
            self.cap = cap;
            self.col = std::array::from_fn(|_| vec![0.0; cap + 4]); // `four` may read beyond the last one
            self.data = vec![0.0; cap * 12];
            (self.asset, self.level, self.flags) = (vec![0; cap], vec![0; cap], vec![0; cap]);
            self.mask = std::array::from_fn(|_| vec![0; cap]);
        }
    }
    pub fn assets(&mut self, n: usize) {
        self.lods.resize(n, 0);
        self.limit.resize(n * 4, 0.0);
        self.size.resize(n * 3, 0.0);
        self.bucket.resize(n * 8, 0);
        self.offset.resize(n * 8, 0);
    }
    /// `entries`: set, bucket (asset * 8 + number of the bit), start, count, level of detail; in the order in which they are drawn. `far`: sets that are drawn without a prepass
    pub fn plan(&mut self, shadow: bool, far: &[u32], entries: &[u32]) {
        let l = &mut self.lists[shadow as usize];
        l.sets = far.iter().map(|&f| Set { far: f != 0, ..Default::default() }).collect();
        for e in entries.chunks_exact(5) {
            l.sets[e[0] as usize].entries.push(Entry { bucket: e[1], start: e[2], count: e[3], lod: e[4] });
        }
        let mut first = 0;
        for s in &mut l.sets {
            s.first = first;
            first += s.entries.len();
        }
        l.calls = std::array::from_fn(|_| vec![0; first.max(1)]);
        l.used = vec![0; 2 * far.len().max(1)];
        l.table.resize((first * 8).next_multiple_of(LW * 4).max(LW * 4), 0.0);
        l.out[4..].copy_from_slice(&[0.0; 4]);
        l.sent = Default::default();
    }
    /// The columns were written anew: `n` instances, the first `moving` of them move
    pub fn settle(&mut self, n: usize, moving: usize) {
        (self.n, self.moving) = (n, moving);
        self.blocks.clear();
        let kind = |i: usize| (self.level[i], self.flags[i] & (CAST | INSIDE | MOVES));
        let mut from = 0;
        while from < n {
            let k = kind(from);
            let mut to = from + 1;
            while to < n && to - from < BLOCK && kind(to) == k {
                to += 1;
            }
            let (mut lo, mut hi, mut r) = ([f32::INFINITY; 3], [f32::NEG_INFINITY; 3], 0f32);
            for i in from..to {
                for a in 0..3 {
                    (lo[a], hi[a]) = (lo[a].min(self.col[a][i]), hi[a].max(self.col[a][i]));
                }
                r = r.max(self.col[3][i]);
            }
            let b = Block { from: from as u32, to: to as u32, level: k.0, flags: k.1, mid: std::array::from_fn(|a| (lo[a] + hi[a]) * 0.5), half: std::array::from_fn(|a| (hi[a] - lo[a]) * 0.5), r };
            self.blocks.push(b);
            from = to;
        }
    }
    /// Can anything of the block be visible?
    fn block(b: &Block, v: &Fast, y0: f32) -> bool {
        if b.flags & MOVES != 0 {
            return true;
        }
        let m = [b.mid[0], b.mid[1] + y0, b.mid[2]];
        let mut wide = b.r * 1.25 + 0.05;
        if v.view {
            let (mut near, mut far) = (0f32, 0f32);
            for a in 0..3 {
                let d = (m[a] - v.eye[a]).abs();
                near += (d - b.half[a]).max(0.0).powi(2);
                far += (d + b.half[a]).powi(2);
            }
            if near.sqrt() * v.k > b.r * v.end + 0.05 {
                return false;
            }
            let ahead: f32 = (0..3).map(|a| (m[a] - v.eye[a]) * v.forward[a] + b.half[a] * v.forward[a].abs()).sum();
            if ahead < -1.5 * b.r - 0.05 {
                return false;
            }
            wide += far.sqrt() * v.wide;
        }
        v.planes.iter().all(|p| (0..3).map(|a| p[a] * m[a] + p[a].abs() * b.half[a]).sum::<f32>() + p[3] >= -wide)
    }
    /// lies this place on the slab of the floor with all four corners of its .4 m square?
    fn on_slab(&self, l: usize, x: f64, z: f64) -> bool {
        let (i, j) = (((x + 3.0) * 2.5).floor(), ((4.0 - z) * 2.5).floor());
        i >= 0.0 && j >= 0.0 && i < SX as f64 && j < SY as f64 && self.slab.get(l).is_some_and(|s| s.len() == SX * SY && s[j as usize * SX + i as usize] == 1)
    }
    /// `only_moving`: the camera stands still, the others keep their masks. Returns the number of visible ones among those looked at
    pub fn view(&mut self, v: &View, only_moving: bool) -> usize {
        let end = if only_moving { self.moving } else { self.n };
        let (mut seen, mut vis) = (std::mem::take(&mut self.seen), 0);
        seen[0].clear();
        self.mask[0][..end].fill(0);
        if !only_moving {
            seen[1].clear();
        }
        let open = v.open as u32;
        let mut f = fast(v, true);
        for bi in 0..self.blocks.len() {
            let b = self.blocks[bi];
            if b.from as usize >= end {
                break;
            }
            let (l, inside) = (b.level as i32, b.flags & INSIDE != 0);
            if l >= 0 && v.level_on[l as usize] == 0.0 || v.here >= 0.0 && l != v.here as i32 && inside {
                continue;
            }
            let (y, k) = if l >= 0 { (v.level_y[l as usize], if inside { v.coarser[l as usize] } else { 1.0 }) } else { (0.0, 1.0) };
            f.k = k as f32;
            if !Self::block(&b, &f, y as f32) {
                continue;
            }
            let glass = k > 1.0 && l > 0 && open >> l & 1 == 0;
            let slabs = !glass && v.slabs != 0.0 && (0..11).contains(&l) && open >> l & 1 != 0;
            let mut i = b.from as usize;
            while i < b.to as usize {
                let mut bits = unsafe { four(&self.col, i, &f, y as f32, 4) };
                bits &= (1u32 << (b.to as usize - i).min(4)) - 1;
                while bits != 0 {
                    let q = i + bits.trailing_zeros() as usize;
                    bits &= bits - 1;
                    if let Some(m) = self.one(v, q, l, y, k, glass, slabs) {
                        self.mask[0][q] = m;
                        vis += 1;
                        if m != 0 {
                            seen[(q >= self.moving) as usize].push(q as u32);
                        }
                    }
                }
                i += 4;
            }
        }
        self.seen = seen;
        self.fill(false, Some(v));
        vis
    }
    #[inline(always)]
    #[allow(clippy::too_many_arguments)]
    fn one(&self, v: &View, i: usize, l: i32, floor: f64, k: f64, glass: bool, slabs: bool) -> Option<u8> {
        let c = |a: usize| self.col[a][i] as f64;
        let (flags, r) = (self.flags[i], c(3));
        if v.foliage < 1.0 && flags & PLANT != 0 && r < 1.2 && self.data[i * 12 + 7] as f64 > v.foliage {
            return None;
        }
        let [ex, ey, ez] = v.eye;
        let (x, y0) = (c(0) - ex, c(1) + floor);
        let (y, z) = (y0 - ey, c(2) - ez);
        let d = (x * x + y * y + z * z).sqrt();
        if d * k / r > v.end || x * v.forward[0] + y * v.forward[1] + z * v.forward[2] < -r * 1.5 {
            return None;
        }
        let m = r * 1.25 + d * (0.03 + v.spin);
        if v.planes.chunks_exact(4).any(|p| p[0] * c(0) + p[1] * y0 + p[2] * c(2) + p[3] < -m) {
            return None;
        }
        let (rh, top, bot) = (c(6), y0 + c(7), y0 + c(8));
        if glass {
            // where its sight line meets the facade at the earliest
            let e = (c(5) - rh).max(0.0) / ((x * x + z * z).sqrt() + rh);
            if if ey < floor { top - (top - ey) * e < floor + 0.05 } else { bot + (ey - bot) * e > floor + 3.0 } {
                return None;
            }
        } else if slabs {
            // hidden by its own slab from below, by the slab of the next floor from above
            let next = if l < 10 && v.level_on[l as usize + 1] != 0.0 { v.level_y[l as usize + 1] } else { 1e9 };
            let up = ey < floor;
            if up || ey > next {
                let dh = (x * x + z * z).sqrt() + 1e-6;
                let (q, h, s) = ((rh / dh).min(1.0), if up { floor } else { next }, if up { l } else { l + 1 } as usize);
                let (t, u) = ((1.0 - q) * (h - ey) / (if up { top } else { bot } - ey), if up { 1.0 } else { 1.0 + q } * (h - ey) / (if up { bot } else { top } - ey));
                if [t, u].iter().all(|w| self.on_slab(s, ex + (x - z * q) * w, ez + (z + x * q) * w) && self.on_slab(s, ex + (x + z * q) * w, ez + (z - x * q) * w)) {
                    return None;
                }
            }
        }
        let a = self.asset[i] as usize;
        let (n, lim, ds) = (self.lods[a] as usize, |j: usize| self.limit[a * 4 + j] as f64, d * k / c(4));
        let mut mask = (n == 1 || ds < lim(0) * (1.0 + v.band)) as u32;
        for j in 1..n {
            if ds > lim(j - 1) * (1.0 - v.band) && (j == n - 1 || ds < lim(j) * (1.0 + v.band)) {
                mask |= 1 << j;
            }
        }
        if flags & MOVES == 0 {
            // leaves keep the prepass up to LOD2: without it every layer of the crown would be shaded; moving things need its flag
            mask = if d > v.once && flags & PLANT == 0 { mask << 4 } else { mask & 3 | (mask & 12) << 4 };
        }
        Some(mask as u8)
    }
    /// Casters of one cascade
    pub fn cascade(&mut self, v: &View) {
        let f = fast(v, false);
        self.mask[1][..self.n].fill(0);
        let mut list = vec![];
        for b in &self.blocks {
            let (l, small) = (b.level as i32, v.small[(b.flags & INSIDE != 0) as usize]);
            if b.flags & CAST == 0 || l >= 0 && v.level_on[l as usize] == 0.0 || (b.r as f64) < small {
                continue;
            }
            let y = if l >= 0 { v.level_y[l as usize] } else { 0.0 };
            if !Self::block(b, &f, y as f32) {
                continue;
            }
            for i in (b.from as usize..b.to as usize).step_by(4) {
                let mut bits = unsafe { four(&self.col, i, &f, y as f32, 4) } & ((1u32 << (b.to as usize - i).min(4)) - 1);
                while bits != 0 {
                    let q = i + bits.trailing_zeros() as usize;
                    bits &= bits - 1;
                    let c = |a: usize| self.col[a][q] as f64;
                    let (r, y0) = (c(3), c(1) + y);
                    if self.flags[q] & PLANT != 0 && r < 1.2 && self.data[q * 12 + 7] as f64 > v.foliage || r < small || v.planes.chunks_exact(4).any(|p| p[0] * c(0) + p[1] * y0 + p[2] * c(2) + p[3] < -r * 1.25) {
                        continue;
                    }
                    let big = r / v.texel;
                    self.mask[1][q] = 1 << (self.lods[self.asset[q] as usize] as u32 - 1).min(if big > 220.0 { 0 } else if big > 60.0 { 1 } else { 2 });
                    list.push(q as u32);
                }
            }
        }
        let own = std::mem::replace(&mut self.seen, [list, vec![]]);
        self.fill(true, None);
        self.seen = own;
    }
    /// Ids sorted by asset and level of detail, and one entry per range of the index buffer that has any
    fn fill(&mut self, shadow: bool, v: Option<&View>) {
        let (mask, l) = (&self.mask[shadow as usize], &mut self.lists[shadow as usize]);
        self.bucket.fill(0);
        let bits = |i: u32| { let (m, a) = (mask[i as usize], self.asset[i as usize] as usize * 8); (0..8).filter(move |b| m >> b & 1 != 0).map(move |b| a + b) };
        self.seen.iter().flatten().for_each(|&i| bits(i).for_each(|b| self.bucket[b] += 1));
        let mut total = 0;
        for (o, n) in self.offset.iter_mut().zip(&self.bucket) {
            *o = total;
            total += n;
        }
        let rows = (total as usize).div_ceil(LW);
        if l.ids.len() < rows * LW {
            l.ids.resize(rows * LW * 3 / 2 / LW * LW + LW, 0);
        }
        for &i in self.seen.iter().flatten() {
            for b in bits(i) {
                l.ids[self.offset[b] as usize] = i;
                self.offset[b] += 1;
            }
        }
        let (mut d, mut tris, mut once) = (0, 0.0, 0.0);
        for (k, s) in l.sets.iter().enumerate() {
            let base = d;
            for e in &s.entries {
                let (b, a) = (e.bucket as usize, e.bucket as usize / 8);
                let n = self.bucket[b];
                if n == 0 {
                    continue;
                }
                let at = s.first + d - base;
                (l.calls[0][at], l.calls[1][at], l.calls[2][at]) = (e.start as i32, e.count as i32, n as i32);
                let t = e.count as f64 / 3.0 * n as f64;
                tris += t;
                if s.far {
                    once += t;
                }
                let (near, far) = if v.is_some() { (if e.lod > 0 { self.limit[a * 4 + e.lod as usize - 1] } else { 0.0 }, self.limit[a * 4 + if e.lod + 1 == self.lods[a] as u32 { 3 } else { e.lod as usize }]) } else { (0.0, 0.0) };
                l.table[d * 8..d * 8 + 8].copy_from_slice(&[(self.offset[b] - n) as f32, near, far, e.lod as f32, self.size[a * 3], self.size[a * 3 + 1], self.size[a * 3 + 2], 0.0]);
                d += 1;
            }
            (l.used[2 * k], l.used[2 * k + 1]) = ((d - base) as u32, base as u32);
        }
        let a = changed(&l.ids, &mut l.sent.0, rows, LW);
        let b = changed(&l.table, &mut l.sent.1, (d * 2).div_ceil(LW), LW * 4);
        l.out = [total as f64, d as f64, tris, once, a.0 as f64, a.1 as f64, b.0 as f64, b.1 as f64];
    }
}
fn fast(v: &View, view: bool) -> Fast {
    let f = |a: [f64; 3]| a.map(|x| x as f32);
    Fast { view, planes: std::array::from_fn(|k| std::array::from_fn(|i| v.planes[k * 4 + i] as f32)), eye: f(v.eye), forward: f(v.forward), end: v.end as f32, k: 1.0, wide: (0.03 + v.spin) as f32 }
}
/// First and end of the rows that differ from what was sent before; remembers the new ones
fn changed<T: Copy + Default + PartialEq>(now: &[T], sent: &mut Vec<T>, rows: usize, w: usize) -> (usize, usize) {
    let fresh = sent.len() < now.len();
    if fresh {
        sent.resize(now.len(), T::default());
    }
    let same = |r: usize, s: &[T]| !fresh && now[r * w..(r + 1) * w] == s[r * w..(r + 1) * w];
    let from = (0..rows).find(|&r| !same(r, sent)).unwrap_or(rows);
    let to = (from..rows).rev().find(|&r| !same(r, sent)).map_or(from, |r| r + 1);
    sent[from * w..to * w].copy_from_slice(&now[from * w..to * w]);
    (from, to)
}

// ---- for JavaScript: an address of the object and addresses of its arrays
#[no_mangle]
pub extern "C" fn inst_new() -> *mut Instances {
    Box::into_raw(Box::new(Instances { slab: vec![vec![]; 12], ..Default::default() }))
}
/// # Safety
/// All functions here: `s` comes from `inst_new`, other addresses from `room` or from this file
#[no_mangle]
pub unsafe extern "C" fn inst_reserve(s: *mut Instances, cap: usize, assets: usize) {
    (*s).reserve(cap);
    (*s).assets(assets);
}
/// k: 0-8 columns, 9 data, 10 asset, 11 level, 12 flags, 13 14 masks, 15 lods, 16 limits, 17 sizes; + 32 (view) or 64 (cascade): 0-2 calls, 3 used, 4 ids, 5 table, 6 out; 96 + l slab
#[no_mangle]
pub unsafe extern "C" fn inst_at(s: *mut Instances, k: usize) -> *const u8 {
    let s = &mut *s;
    match k {
        0..=8 => s.col[k].as_ptr() as _,
        9 => s.data.as_ptr() as _,
        10 => s.asset.as_ptr() as _,
        11 => s.level.as_ptr() as _,
        12 => s.flags.as_ptr(),
        13 | 14 => s.mask[k - 13].as_ptr(),
        15 => s.lods.as_ptr(),
        16 => s.limit.as_ptr() as _,
        17 => s.size.as_ptr() as _,
        32..=95 => {
            let l = &s.lists[k / 32 - 1];
            match k % 32 {
                c @ 0..=2 => l.calls[c].as_ptr() as _,
                3 => l.used.as_ptr() as _,
                4 => l.ids.as_ptr() as _,
                5 => l.table.as_ptr() as _,
                _ => l.out.as_ptr() as _,
            }
        }
        _ => {
            s.slab[k - 96].resize(SX * SY, 0);
            s.slab[k - 96].as_ptr()
        }
    }
}
/// room behind an array of `inst_at`, in elements
#[no_mangle]
pub unsafe extern "C" fn inst_len(s: *const Instances, k: usize) -> usize {
    let s = &*s;
    match k {
        32..=95 => {
            let l = &s.lists[k / 32 - 1];
            match k % 32 {
                c @ 0..=2 => l.calls[c].len(),
                3 => l.used.len(),
                4 => l.ids.len(),
                _ => l.table.len(),
            }
        }
        _ => s.cap,
    }
}
#[no_mangle]
pub unsafe extern "C" fn inst_plan(s: *mut Instances, shadow: u32, sets: *const u32, n_sets: usize, entries: *const u32, n: usize) {
    (*s).plan(shadow != 0, std::slice::from_raw_parts(sets, n_sets), std::slice::from_raw_parts(entries, n * 5))
}
#[no_mangle]
pub unsafe extern "C" fn inst_settle(s: *mut Instances, n: usize, moving: usize) {
    (*s).settle(n, moving)
}
#[no_mangle]
pub unsafe extern "C" fn inst_view(s: *mut Instances, v: *const View, only_moving: u32) -> usize {
    (*s).view(&*v, only_moving != 0)
}
#[no_mangle]
pub unsafe extern "C" fn inst_cascade(s: *mut Instances, v: *const View) {
    (*s).cascade(&*v)
}
