//! What is drawn of the instances (src/render/instancer.js): frustum, size on the screen, hidden floors, level of detail with its cross-fade, and the draw lists of the
//! multi-draw calls. The decisions are those of the JavaScript over there, in the same precision (test: src/core/test/instances.mjs). What makes it fast: blocks of up to 64
//! neighbours that are looked at together, then four at a time in single precision, and one by one in double precision only where four at a time come close to a limit.
use crate::four::{f4, u4, F4};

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

/// instances to be drawn with the number of their bucket (asset * 8 + number of the bit), twice where two levels of detail overlap
#[derive(Default)]
struct Run {
    n: usize,
    id: Vec<u32>,
    key: Vec<u32>,
}
impl Run {
    #[inline(always)]
    fn push(&mut self, i: usize, asset: u16, mut mask: u32) {
        while mask != 0 {
            (self.id[self.n], self.key[self.n]) = (i as u32, asset as u32 * 8 + mask.trailing_zeros());
            self.n += 1;
            mask &= mask - 1;
        }
    }
    fn all(&self) -> impl Iterator<Item = (u32, u32)> + '_ {
        self.id[..self.n].iter().copied().zip(self.key[..self.n].iter().copied())
    }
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
    seen: [Run; 2],
    lods: Vec<u8>,
    limit: Vec<f32>,
    /// what `ends` was made from
    known: Vec<f32>,
    /// distances (m) up to which the first three levels of detail are drawn, per instance; none = infinity
    ends: [Vec<f32>; 3],
    size: Vec<f32>,
    bucket: Vec<u32>,
    offset: Vec<u32>,
    /// casters of the last cascade
    shades: Run,
    slab: Vec<Vec<u8>>,
    /// corner of the slabs in the plan, cells per metre
    grid: [f64; 3],
    /// positions of the ground floor and of the highest storey with rooms; height above a floor at which its windows end
    ground: i32,
    last: i32,
    pane: f64,
    lists: [Lists; 2],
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
            self.col = std::array::from_fn(|_| vec![0.0; cap + 4]); // four at a time may read beyond the last one
            self.ends = std::array::from_fn(|_| vec![0.0; cap + 4]);
            let run = || Run { n: 0, id: vec![0; cap * 4], key: vec![0; cap * 4] };
            (self.seen, self.shades) = ([run(), run()], run());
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
        self.known.clear();
        self.blocks.clear();
        let kind = |i: usize| (self.level[i], self.flags[i] & (CAST | INSIDE | MOVES | PLANT));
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
                // sought at the middle of its height, its distance counts from the foot: the block holds both
                let mid = self.col[1][i] + (self.col[7][i] + self.col[8][i]) * 0.5;
                (lo[1], hi[1]) = (lo[1].min(mid), hi[1].max(mid));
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
    /// lies this place on the slab of the floor with all four corners of its cell?
    fn on_slab(&self, l: usize, x: f64, z: f64) -> bool {
        let [x0, y0, k] = self.grid;
        let (i, j) = (((x - x0) * k).floor(), ((-z - y0) * k).floor());
        i >= 0.0 && j >= 0.0 && i < SX as f64 && j < SY as f64 && self.slab.get(l).is_some_and(|s| s.len() == SX * SY && s[j as usize * SX + i as usize] == 1)
    }
    /// `only_moving`: the camera stands still, the others keep their masks. Returns the number of visible ones among those looked at
    pub fn view(&mut self, v: &View, only_moving: bool) -> usize {
        self.limits();
        let end = if only_moving { self.moving } else { self.n };
        let (mut seen, mut vis) = (std::mem::take(&mut self.seen), 0);
        self.mask[0][..end].fill(0);
        seen[0].n = 0;
        if !only_moving {
            seen[1].n = 0;
        }
        let open = v.open as u32;
        let mut f = fast(v, true);
        let (reach, wide, near, far, once) = (f4(f.end), f4(f.wide), f4(1.0 - v.band as f32), f4(1.0 + v.band as f32), f4(v.once as f32));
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
            let glass = k > 1.0 && l != self.ground && open >> l & 1 == 0;
            let slabs = !glass && v.slabs != 0.0 && (0..=self.last).contains(&l) && open >> l & 1 != 0;
            let (leaves, moves, low) = (b.flags & PLANT != 0, b.flags & MOVES != 0, (v.eye[1] < y) as u32 as f32);
            let thin = leaves && v.foliage < 1.0;
            for i in (b.from as usize..b.to as usize).step_by(4) {
                let get = |a: &[f32]| unsafe { F4::read(a[i..i + 4].as_ptr()) };
                let (x, y0, z, r) = (get(&self.col[0]), get(&self.col[1]) + f4(y as f32), get(&self.col[2]), get(&self.col[3]));
                let (dx, dy, dz) = (x - f4(f.eye[0]), y0 - f4(f.eye[1]), z - f4(f.eye[2]));
                // the sphere sits at the middle of the height (signs and pictures have their foot on the floor below them)
                let (top, bot) = (get(&self.col[7]), get(&self.col[8]));
                let up = (top + bot) * f4(0.5);
                let ym = y0 + up;
                let flat = dx * dx + dz * dz;
                let d = (flat + dy * dy).sqrt();
                let dk = d * f4(f.k);
                // everything that has to be positive, in metres; what is closer to zero than `eps` is decided in double precision
                let mut free = (r * reach - dk).min(dx * f4(f.forward[0]) + (dy + up) * f4(f.forward[1]) + dz * f4(f.forward[2]) + r * f4(1.5));
                let m = r * f4(1.25) + d * wide;
                for p in &f.planes {
                    free = free.min(x * f4(p[0]) + ym * f4(p[1]) + z * f4(p[2]) + f4(p[3]) + m);
                }
                if glass {
                    // where its sight line meets the facade at the earliest
                    let (rh, top, bot) = (get(&self.col[6]), y0 + top, y0 + bot);
                    let e = (get(&self.col[5]) - rh).max(f4(0.0)) / (flat.sqrt() + rh);
                    free = free.min(if low > 0.0 { top - (top - f4(f.eye[1])) * e - f4(y as f32 + 0.05) } else { f4(y as f32 + self.pane as f32) - bot - (f4(f.eye[1]) - bot) * e });
                }
                let eps = f4(0.01) + dk * f4(1e-5);
                let some = free.ge(f4(0.0) - eps).bits() & ((1 << (b.to as usize - i).min(4)) - 1);
                if some == 0 {
                    continue;
                }
                let ends = [get(&self.ends[0]), get(&self.ends[1]), get(&self.ends[2])];
                let mut close = if leaves || moves { f4(f32::INFINITY) } else { (d - once).abs() };
                let [a, b2, c] = ends.map(|e| { let (lo, hi) = (dk - e * near, dk - e * far); close = close.min(lo.abs()).min(hi.abs()); (lo.ge(f4(0.0)), hi.lt(f4(0.0))) });
                let mask = a.1 & u4(1) | a.0 & b2.1 & u4(2) | b2.0 & c.1 & u4(4) | c.0 & u4(8);
                // leaves keep the prepass up to LOD2: without it every layer of the crown would be shaded; moving things need its flag
                let near_mask = mask & u4(3) | (mask & u4(12)).shl(4);
                let mask = if moves { mask } else if leaves { near_mask } else { d.lt(once).pick(near_mask, mask.shl(4)) }.lanes();
                let sure = free.min(close).ge(eps).bits();
                let mut bits = some;
                while bits != 0 {
                    let (j, q) = (bits.trailing_zeros() as usize, i + bits.trailing_zeros() as usize);
                    bits &= bits - 1;
                    let m = if sure >> j & 1 != 0 {
                        if thin && self.thinned(v, q) || slabs && self.hidden(v, q, l, y) {
                            continue;
                        }
                        mask[j]
                    } else if let Some(m) = self.one(v, q, l, y, k, glass, slabs) {
                        m
                    } else {
                        continue;
                    };
                    self.mask[0][q] = m as u8;
                    vis += 1;
                    seen[!moves as usize].push(q, self.asset[q], m);
                }
            }
        }
        self.seen = seen;
        self.fill(false, true);
        vis
    }
    /// Columns with the ends of the levels of detail, again if the limits or the instances have changed
    fn limits(&mut self) {
        let n = self.lods.len();
        if self.known.len() == n * 5 && self.known[..n * 4] == self.limit[..n * 4] && self.known[n * 4..].iter().zip(&self.lods).all(|(a, &b)| *a == b as f32) {
            return;
        }
        self.known.clear();
        self.known.extend_from_slice(&self.limit[..n * 4]);
        self.known.extend(self.lods.iter().map(|&l| l as f32));
        for i in 0..self.n {
            let (a, s) = (self.asset[i] as usize, self.col[4][i]);
            for j in 0..3 {
                self.ends[j][i] = if j + 1 < self.lods[a] as usize { self.limit[a * 4 + j] * s } else { f32::INFINITY };
            }
        }
    }
    /// small plants that poorer tiers leave out
    #[inline(always)]
    fn thinned(&self, v: &View, i: usize) -> bool {
        self.flags[i] & PLANT != 0 && self.col[3][i] < 1.2 && self.data[i * 12 + 7] as f64 > v.foliage
    }
    /// open floor (exploded view, cutaway): hidden by its own slab from below, by the slab of the next floor from above. The sight lines to the nearest and the most exposed point decide
    fn hidden(&self, v: &View, i: usize, l: i32, floor: f64) -> bool {
        let next = if l < self.last && v.level_on[l as usize + 1] != 0.0 { v.level_y[l as usize + 1] } else { 1e9 };
        let ([ex, ey, ez], up) = (v.eye, v.eye[1] < floor);
        if !up && ey <= next {
            return false;
        }
        let c = |a: usize| self.col[a][i] as f64;
        let (x, y0, z) = (c(0) - ex, c(1) + floor, c(2) - ez);
        let (rh, top, bot) = (c(6), y0 + c(7), y0 + c(8));
        let dh = (x * x + z * z).sqrt() + 1e-6;
        let (q, h, s) = ((rh / dh).min(1.0), if up { floor } else { next }, if up { l } else { l + 1 } as usize);
        let (t, u) = ((1.0 - q) * (h - ey) / (if up { top } else { bot } - ey), if up { 1.0 } else { 1.0 + q } * (h - ey) / (if up { bot } else { top } - ey));
        [t, u].iter().all(|w| self.on_slab(s, ex + (x - z * q) * w, ez + (z + x * q) * w) && self.on_slab(s, ex + (x + z * q) * w, ez + (z - x * q) * w))
    }
    /// The same for one instance in double precision, as JavaScript does it
    #[inline(never)]
    #[allow(clippy::too_many_arguments)]
    fn one(&self, v: &View, i: usize, l: i32, floor: f64, k: f64, glass: bool, slabs: bool) -> Option<u32> {
        let c = |a: usize| self.col[a][i] as f64;
        let (flags, r) = (self.flags[i], c(3));
        if v.foliage < 1.0 && self.thinned(v, i) {
            return None;
        }
        let [ex, ey, ez] = v.eye;
        let (x, y0) = (c(0) - ex, c(1) + floor);
        let (y, z) = (y0 - ey, c(2) - ez);
        let d = (x * x + y * y + z * z).sqrt();
        let up = (c(7) + c(8)) * 0.5;
        if d * k / r > v.end || x * v.forward[0] + (y + up) * v.forward[1] + z * v.forward[2] < -r * 1.5 {
            return None;
        }
        let m = r * 1.25 + d * (0.03 + v.spin);
        if v.planes.chunks_exact(4).any(|p| p[0] * c(0) + p[1] * (y0 + up) + p[2] * c(2) + p[3] < -m) {
            return None;
        }
        if glass {
            let (rh, top, bot) = (c(6), y0 + c(7), y0 + c(8));
            let e = (c(5) - rh).max(0.0) / ((x * x + z * z).sqrt() + rh);
            if if ey < floor { top - (top - ey) * e < floor + 0.05 } else { bot + (ey - bot) * e > floor + self.pane } {
                return None;
            }
        } else if slabs && self.hidden(v, i, l, floor) {
            return None;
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
            mask = if d > v.once && flags & PLANT == 0 { mask << 4 } else { mask & 3 | (mask & 12) << 4 };
        }
        Some(mask)
    }
    /// Casters of one cascade
    pub fn cascade(&mut self, v: &View) {
        let f = fast(v, false);
        self.mask[1][..self.n].fill(0);
        let mut own = std::mem::take(&mut self.shades);
        own.n = 0;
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
                let get = |a: &[f32]| unsafe { F4::read(a[i..i + 4].as_ptr()) };
                let (x, y0, z, r) = (get(&self.col[0]), get(&self.col[1]) + f4(y as f32), get(&self.col[2]), get(&self.col[3]));
                let ym = y0 + (get(&self.col[7]) + get(&self.col[8])) * f4(0.5);
                let (m, mut free) = (r * f4(1.25), f4(f32::INFINITY));
                for p in &f.planes {
                    free = free.min(x * f4(p[0]) + ym * f4(p[1]) + z * f4(p[2]) + f4(p[3]) + m);
                }
                let mut bits = free.ge(f4(-0.01)).bits() & ((1 << (b.to as usize - i).min(4)) - 1);
                let sure = free.ge(f4(0.01)).bits();
                while bits != 0 {
                    let (j, q) = (bits.trailing_zeros() as usize, i + bits.trailing_zeros() as usize);
                    bits &= bits - 1;
                    let c = |a: usize| self.col[a][q] as f64;
                    let r = c(3);
                    if r < small || self.thinned(v, q) || sure >> j & 1 == 0 && v.planes.chunks_exact(4).any(|p| p[0] * c(0) + p[1] * (c(1) + y + (c(7) + c(8)) * 0.5) + p[2] * c(2) + p[3] < -r * 1.25) {
                        continue;
                    }
                    let big = r / v.texel;
                    let m = 1 << (self.lods[self.asset[q] as usize] as u32 - 1).min(if big > 220.0 { 0 } else if big > 60.0 { 1 } else { 2 });
                    self.mask[1][q] = m as u8;
                    own.push(q, self.asset[q], m);
                }
            }
        }
        self.shades = own;
        self.fill(true, false);
    }
    /// Ids sorted by asset and level of detail, and one entry per range of the index buffer that has any. `fade`: distances of the cross-fade for the shader
    fn fill(&mut self, shadow: bool, fade: bool) {
        let runs = if shadow { std::slice::from_ref(&self.shades) } else { &self.seen[..] };
        let l = &mut self.lists[shadow as usize];
        self.bucket.fill(0);
        runs.iter().for_each(|r| r.key[..r.n].iter().for_each(|&k| self.bucket[k as usize] += 1));
        let mut total = 0;
        for (o, n) in self.offset.iter_mut().zip(&self.bucket) {
            *o = total;
            total += n;
        }
        let rows = (total as usize).div_ceil(LW);
        if l.ids.len() < rows * LW {
            l.ids.resize(rows * LW * 3 / 2 / LW * LW + LW, 0);
        }
        for (i, k) in runs.iter().flat_map(Run::all) {
            let o = &mut self.offset[k as usize];
            l.ids[*o as usize] = i;
            *o += 1;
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
                let (near, far) = if fade { (if e.lod > 0 { self.limit[a * 4 + e.lod as usize - 1] } else { 0.0 }, self.limit[a * 4 + if e.lod + 1 == self.lods[a] as u32 { 3 } else { e.lod as usize }]) } else { (0.0, 0.0) };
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
    // compared in chunks of four, which the compiler turns into SIMD
    let same = |r: usize, s: &[T]| !fresh && now[r * w..(r + 1) * w].chunks_exact(16).zip(s[r * w..(r + 1) * w].chunks_exact(16)).all(|(a, b)| a.iter().zip(b).fold(true, |ok, (a, b)| ok & (a == b)));
    let from = (0..rows).find(|&r| !same(r, sent)).unwrap_or(rows);
    let to = (from..rows).rev().find(|&r| !same(r, sent)).map_or(from, |r| r + 1);
    sent[from * w..to * w].copy_from_slice(&now[from * w..to * w]);
    (from, to)
}

// ---- for JavaScript: an address of the object and addresses of its arrays
#[no_mangle]
pub extern "C" fn inst_new() -> *mut Instances {
    Box::into_raw(Box::new(Instances { slab: vec![vec![]; 12], grid: [-3.0, -4.0, 2.5], last: 10, pane: 3.0, ..Default::default() }))
}
/// # Safety
/// All functions here: `s` comes from `inst_new`, other addresses from `room` or from this file
#[no_mangle]
pub unsafe extern "C" fn inst_reserve(s: *mut Instances, cap: usize, assets: usize) {
    (*s).reserve(cap);
    (*s).assets(assets);
}
/// what `grid`, `ground`, `last` and `pane` say about the house
#[no_mangle]
pub unsafe extern "C" fn inst_place(s: *mut Instances, x: f64, y: f64, per_metre: f64, ground: i32, last: i32, pane: f64) {
    let s = &mut *s;
    (s.grid, s.ground, s.last, s.pane) = ([x, y, per_metre], ground, last, pane);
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
