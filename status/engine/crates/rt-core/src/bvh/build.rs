//! Binned-SAH builder. Produces a binary tree over arbitrary boxes (triangles for a BLAS, instances for the TLAS); `wide.rs` collapses it to 4/8-wide nodes.
use crate::math::{vec3, Aabb, Vec3};
use crate::simd::{F32x4, Lanes};

/// Input of the builder: a box and the id of what is inside.
#[derive(Clone, Copy, Debug, Default, bytemuck::Pod, bytemuck::Zeroable)]
#[repr(C, align(16))]
pub struct PrimRef {
    pub lo: [f32; 3],
    pub id: u32,
    pub hi: [f32; 3],
    pub tag: u32,
}
impl PrimRef {
    pub fn new(b: Aabb, id: u32) -> Self {
        PrimRef { lo: b.lo.into(), id, hi: b.hi.into(), tag: 0 }
    }
    pub fn aabb(&self) -> Aabb {
        Aabb::new(self.lo.into(), self.hi.into())
    }
}

/// 32-byte binary node. `count == 0`: inner node, children are `first` and `first + 1`. Otherwise a leaf over `prims[first .. first + count]`.
#[derive(Clone, Copy, Debug, Default, bytemuck::Pod, bytemuck::Zeroable)]
#[repr(C)]
pub struct Node2 {
    pub lo: [f32; 3],
    pub first: u32,
    pub hi: [f32; 3],
    pub count: u32,
}
impl Node2 {
    pub fn aabb(&self) -> Aabb {
        Aabb::new(self.lo.into(), self.hi.into())
    }
    pub fn is_leaf(&self) -> bool {
        self.count > 0
    }
}

/// Binary BVH; `nodes[0]` is the root. This is also the starting point of the GPU layout.
#[derive(Clone, Debug, Default)]
pub struct Bvh2 {
    pub nodes: Vec<Node2>,
    /// primitive ids in leaf order (an id can appear more than once if the caller split primitives)
    pub prims: Vec<u32>,
}

#[derive(Clone, Copy, Debug)]
pub struct BuildCfg {
    /// largest leaf the builder may create
    pub leaf_max: u32,
    /// primitives tested together by one SIMD intersection; the SAH counts packs, not primitives
    pub lanes: u32,
    /// cost of one box-test step relative to one pack intersection
    pub node_cost: f32,
}
impl Default for BuildCfg {
    fn default() -> Self {
        BuildCfg { leaf_max: 8, lanes: 4, node_cost: 1.0 }
    }
}

const BINS: usize = 16;
#[cfg(feature = "parallel")]
const PAR_SPLIT: usize = 8 * 1024; // hand sub-trees above this size to rayon
#[cfg(feature = "parallel")]
const PAR_BIN: usize = 256 * 1024; // bin in parallel above this size
const MAX_SAH_DEPTH: u32 = 48; // below that only median splits, which bounds the depth for every input

#[derive(Clone, Copy)]
struct Box4 {
    lo: F32x4,
    hi: F32x4,
}
impl Box4 {
    #[inline(always)]
    fn empty() -> Self {
        Box4 { lo: F32x4::splat(f32::INFINITY), hi: F32x4::splat(f32::NEG_INFINITY) }
    }
    #[inline(always)]
    fn grow(&mut self, lo: F32x4, hi: F32x4) {
        self.lo = lo.min_acc(self.lo);
        self.hi = hi.max_acc(self.hi);
    }
    #[inline(always)]
    fn union(self, o: Box4) -> Box4 {
        Box4 { lo: o.lo.min_acc(self.lo), hi: o.hi.max_acc(self.hi) }
    }
    #[inline(always)]
    fn get(&self) -> Aabb {
        let (mut l, mut h) = ([0f32; 4], [0f32; 4]);
        unsafe {
            self.lo.store(l.as_mut_ptr());
            self.hi.store(h.as_mut_ptr());
        }
        Aabb::new(vec3(l[0], l[1], l[2]), vec3(h[0], h[1], h[2]))
    }
}
#[inline(always)]
fn load(r: &PrimRef) -> (F32x4, F32x4) {
    // the 4th lane holds the id: masked to zero, otherwise small ids would be denormals (slow) or NaN
    const M: [u32; 4] = [!0, !0, !0, 0];
    unsafe {
        let m = F32x4::load(M.as_ptr() as *const f32);
        (F32x4::load(r.lo.as_ptr()).and(m), F32x4::load(r.hi.as_ptr()).and(m))
    }
}

#[derive(Clone)]
struct Bins {
    b: [[Box4; BINS]; 3],
    n: [[u32; BINS]; 3],
}
impl Bins {
    fn new() -> Self {
        Bins { b: [[Box4::empty(); BINS]; 3], n: [[0; BINS]; 3] }
    }
    fn fill(&mut self, refs: &[PrimRef], cmin: F32x4, scale: F32x4) {
        for r in refs {
            let (lo, hi) = load(r);
            let mut q = [0f32; 4];
            unsafe { lo.add(hi).sub(cmin).mul(scale).store(q.as_mut_ptr()) };
            for a in 0..3 {
                let i = bin_of(q[a]);
                self.b[a][i].grow(lo, hi);
                self.n[a][i] += 1;
            }
        }
    }
    #[cfg(feature = "parallel")]
    fn merge(mut self, o: Bins) -> Bins {
        for a in 0..3 {
            for i in 0..BINS {
                self.b[a][i] = self.b[a][i].union(o.b[a][i]);
                self.n[a][i] += o.n[a][i];
            }
        }
        self
    }
}
#[inline(always)]
fn bin_of(q: f32) -> usize {
    (q as i32).clamp(0, BINS as i32 - 1) as usize // `as` saturates, NaN -> 0
}

struct Split {
    axis: usize,
    bin: usize,
    cost: f32,
    left: Aabb,
    right: Aabb,
}

struct Ctx {
    cfg: BuildCfg,
}

impl Ctx {
    fn packs(&self, n: u32) -> f32 {
        n.div_ceil(self.cfg.lanes) as f32
    }
    fn find_split(&self, refs: &[PrimRef], cb: Aabb) -> Option<(Split, [f32; 3], [f32; 3])> {
        let ext = cb.extent();
        // scale 0 on flat axes: everything lands in bin 0 and the axis yields no split
        let sc = |e: f32| if e > 0.0 && (BINS as f32 / e).is_finite() { BINS as f32 * 0.999_99 / e } else { 0.0 };
        let (cmin, scale) = ([cb.lo.x, cb.lo.y, cb.lo.z], [sc(ext.x), sc(ext.y), sc(ext.z)]);
        if scale == [0.0; 3] {
            return None;
        }
        let (vm, vs) = unsafe { (F32x4::load([cmin[0], cmin[1], cmin[2], 0.0].as_ptr()), F32x4::load([scale[0], scale[1], scale[2], 0.0].as_ptr())) };
        let bins = self.bin(refs, vm, vs);
        let mut best: Option<Split> = None;
        for a in 0..3 {
            if scale[a] == 0.0 {
                continue;
            }
            let (b, n) = (&bins.b[a], &bins.n[a]);
            let mut right_cost = [f32::INFINITY; BINS];
            let mut acc = Box4::empty();
            let mut cnt = 0;
            for i in (1..BINS).rev() {
                acc = acc.union(b[i]);
                cnt += n[i];
                right_cost[i] = if cnt > 0 { acc.get().area() * self.packs(cnt) } else { f32::INFINITY };
            }
            let mut acc = Box4::empty();
            let mut cnt = 0;
            for i in 0..BINS - 1 {
                acc = acc.union(b[i]);
                cnt += n[i];
                if cnt == 0 {
                    continue;
                }
                let c = acc.get().area() * self.packs(cnt) + right_cost[i + 1];
                if c < best.as_ref().map_or(f32::INFINITY, |s| s.cost) {
                    best = Some(Split { axis: a, bin: i, cost: c, left: Aabb::EMPTY, right: Aabb::EMPTY });
                }
            }
        }
        let mut s = best?;
        let fold = |r: std::ops::Range<usize>| r.fold(Box4::empty(), |x, i| x.union(bins.b[s.axis][i])).get();
        (s.left, s.right) = (fold(0..s.bin + 1), fold(s.bin + 1..BINS));
        Some((s, cmin, scale))
    }
    fn bin(&self, refs: &[PrimRef], cmin: F32x4, scale: F32x4) -> Bins {
        #[cfg(feature = "parallel")]
        if refs.len() >= PAR_BIN {
            use rayon::prelude::*;
            return refs
                .par_chunks(PAR_BIN / 8)
                .map(|c| {
                    let mut b = Bins::new();
                    b.fill(c, cmin, scale);
                    b
                })
                .reduce(Bins::new, Bins::merge);
        }
        let mut b = Bins::new();
        b.fill(refs, cmin, scale);
        b
    }

    /// `gb` / `cb`: bounds of the geometry and of the doubled centroids (lo + hi) of `refs`. `pool` holds room for all descendants of `node`.
    #[allow(clippy::too_many_arguments)]
    fn build(&self, refs: &mut [PrimRef], first: u32, gb: Aabb, cb: Aabb, node: &mut Node2, pool: &mut [Node2], pool_at: u32, depth: u32) {
        let n = refs.len() as u32;
        (node.lo, node.hi) = (gb.lo.into(), gb.hi.into());
        let leaf = |node: &mut Node2| (node.first, node.count) = (first, n);
        if n <= 1 {
            return leaf(node);
        }
        let split = if depth < MAX_SAH_DEPTH { self.find_split(refs, cb) } else { None };
        if n <= self.cfg.leaf_max {
            let area = gb.area();
            let split_cost = split.as_ref().map_or(f32::INFINITY, |s| s.0.cost + self.cfg.node_cost * area);
            if self.packs(n) * area <= split_cost {
                return leaf(node);
            }
        }
        let (mid, l, r) = match split {
            Some((s, cmin, scale)) => {
                let (mid, lc, rc) = partition(refs, s.axis, s.bin, cmin[s.axis], scale[s.axis]);
                (mid, (s.left, lc), (s.right, rc))
            }
            None => {
                let mid = refs.len() / 2;
                (mid, bounds(&refs[..mid]), bounds(&refs[mid..]))
            }
        };
        debug_assert!(mid > 0 && mid < refs.len());
        (node.first, node.count) = (pool_at, 0);
        let (pair, rest) = pool.split_at_mut(2);
        let (nl, nr) = pair.split_at_mut(1);
        let (rl, rr) = refs.split_at_mut(mid);
        let lsize = 2 * (rl.len() - 1);
        let (pl, pr) = rest.split_at_mut(lsize);
        let (al, ar) = (pool_at + 2, pool_at + 2 + lsize as u32);
        let mid = first + mid as u32;
        #[cfg(feature = "parallel")]
        if n as usize > PAR_SPLIT {
            rayon::join(|| self.build(rl, first, l.0, l.1, &mut nl[0], pl, al, depth + 1), || self.build(rr, mid, r.0, r.1, &mut nr[0], pr, ar, depth + 1));
            return;
        }
        self.build(rl, first, l.0, l.1, &mut nl[0], pl, al, depth + 1);
        self.build(rr, mid, r.0, r.1, &mut nr[0], pr, ar, depth + 1);
    }
}

/// bounds of the boxes and of their doubled centroids
fn bounds(refs: &[PrimRef]) -> (Aabb, Aabb) {
    let (mut g, mut c) = (Box4::empty(), Box4::empty());
    for r in refs {
        let (lo, hi) = load(r);
        g.grow(lo, hi);
        let m = lo.add(hi);
        c.grow(m, m);
    }
    (g.get(), c.get())
}

/// In-place partition by bin; returns the split point and the doubled-centroid bounds of both halves.
fn partition(refs: &mut [PrimRef], axis: usize, bin: usize, cmin: f32, scale: f32) -> (usize, Aabb, Aabb) {
    let is_left = |r: &PrimRef| bin_of((r.lo[axis] + r.hi[axis] - cmin) * scale) <= bin; // same arithmetic as the binning pass
    let (mut i, mut j) = (0usize, refs.len());
    let (mut lb, mut rb) = (Box4::empty(), Box4::empty());
    let grow = |b: &mut Box4, r: &PrimRef| {
        let (lo, hi) = load(r);
        let c = lo.add(hi);
        b.grow(c, c)
    };
    loop {
        while i < j && is_left(&refs[i]) {
            grow(&mut lb, &refs[i]);
            i += 1;
        }
        while i < j && !is_left(&refs[j - 1]) {
            grow(&mut rb, &refs[j - 1]);
            j -= 1;
        }
        if i >= j {
            break;
        }
        refs.swap(i, j - 1);
    }
    (i, lb.get(), rb.get())
}

impl Bvh2 {
    /// Build over boxes. Order of `refs` is destroyed. Boxes with non-finite coordinates must have been removed by the caller.
    pub fn build(refs: &mut [PrimRef], cfg: BuildCfg) -> Bvh2 {
        if refs.is_empty() {
            return Bvh2::default();
        }
        assert!(refs.len() < (1 << 30), "too many primitives");
        let (gb, cb) = bounds(refs);
        let mut root = Node2::default();
        let mut pool: Vec<Node2> = bytemuck::zeroed_vec(2 * refs.len()); // untouched pages stay unmapped
        let ctx = Ctx { cfg };
        let m = 2 * (refs.len() - 1);
        ctx.build(refs, 0, gb, cb, &mut root, &mut pool[..m], 0, 0);
        // compact: depth-first, siblings adjacent
        let mut nodes = Vec::with_capacity(refs.len());
        nodes.push(root);
        let mut todo = vec![0usize];
        while let Some(i) = todo.pop() {
            if nodes[i].count == 0 {
                let (c, at) = (nodes[i].first as usize, nodes.len());
                nodes.push(pool[c]);
                nodes.push(pool[c + 1]);
                nodes[i].first = at as u32;
                todo.push(at + 1);
                todo.push(at);
            }
        }
        nodes.shrink_to_fit();
        Bvh2 { nodes, prims: refs.iter().map(|r| r.id).collect() }
    }
    pub fn bounds(&self) -> Aabb {
        self.nodes.first().map_or(Aabb::EMPTY, |n| n.aabb())
    }
    /// expected cost of a random ray (surface area heuristic), for tuning
    pub fn sah_cost(&self, cfg: &BuildCfg) -> f32 {
        let a = self.bounds().area().max(1e-30);
        self.nodes.iter().map(|n| n.aabb().area() / a * if n.is_leaf() { n.count.div_ceil(cfg.lanes) as f32 } else { cfg.node_cost }).sum()
    }
}

/// Early split clipping (after Karras & Aila 2013): long, thin or simply huge triangles – typical for floor slabs and façades – get several
/// smaller boxes. `extra` = budget as a fraction of the triangle count. Triangles for which `may_split` is false keep a single reference.
pub fn presplit(refs: &mut Vec<PrimRef>, tri: impl Fn(u32) -> [Vec3; 3], may_split: impl Fn(u32) -> bool, extra: f32) {
    if refs.is_empty() || extra <= 0.0 {
        return;
    }
    let scene = bounds(refs).0;
    let ext = scene.extent().max(Vec3::splat(1e-20));
    let size = max_c(ext);
    // priority: how much box area could be saved, weighted by how high up in the tree the first spatial median cuts the box
    let prio = |r: &PrimRef| -> f32 {
        if !may_split(r.id) {
            return 0.0;
        }
        let [a, b, c] = tri(r.id);
        let ideal = { let n = (b - a).cross(c - a).abs(); (n.x + n.y + n.z) * 0.5 }; // projected areas: box area of an infinitely refined triangle
        let waste = (r.aabb().area() - ideal).max(0.0);
        if waste <= 0.0 { 0.0 } else { (waste * 4f32.powi(-(level(r, scene.lo, size) as i32))).cbrt() }
    };
    let p: Vec<f32> = refs.iter().map(prio).collect();
    let total: f64 = p.iter().map(|&x| x as f64).sum();
    if !(total > 0.0) {
        return;
    }
    let budget = refs.len() as f64 * extra as f64;
    // scale so that the rounded-down split counts use up the budget
    let used = |s: f64| p.iter().map(|&x| (x as f64 * s).min(63.0).floor()).sum::<f64>();
    let (mut lo, mut hi) = (0.0, budget / total * 64.0);
    for _ in 0..24 {
        let m = 0.5 * (lo + hi);
        if used(m) > budget { hi = m } else { lo = m }
    }
    let n0 = refs.len();
    let mut stack: Vec<(PrimRef, u32)> = Vec::new();
    for i in 0..n0 {
        let n = (p[i] as f64 * lo).min(63.0).floor() as u32;
        if n == 0 {
            continue;
        }
        stack.push((refs[i], n));
        let mut first = true;
        let t = tri(refs[i].id);
        while let Some((r, n)) = stack.pop() {
            let done = if n == 0 { true } else {
                let (ax, at) = split_plane(&r, scene.lo, size);
                let (a, b) = clip(&t, &r, ax, at);
                if a.is_empty() || b.is_empty() || !(a.area() + b.area() < 1.98 * r.aabb().area()) { true } else {
                    let (wa, wb) = (max_c(a.extent()), max_c(b.extent()));
                    let na = (((n - 1) as f32 * wa / (wa + wb).max(1e-30)) + 0.5).floor().min((n - 1) as f32) as u32;
                    stack.push((PrimRef { id: r.id, tag: r.tag, ..PrimRef::new(a, 0) }, na));
                    stack.push((PrimRef { id: r.id, tag: r.tag, ..PrimRef::new(b, 0) }, n - 1 - na));
                    false
                }
            };
            if done {
                if first { refs[i] = r; first = false } else { refs.push(r) }
            }
        }
    }
}
fn max_c(v: Vec3) -> f32 {
    v.x.max(v.y).max(v.z)
}
/// coarsest level of the scene-wide octree whose cell boundary crosses the box, and the crossing plane
fn cell_split(lo: f32, hi: f32, org: f32, size: f32) -> (u32, f32) {
    let (a, b) = (((lo - org) / size).clamp(0.0, 1.0) * 1_048_575.0, ((hi - org) / size).clamp(0.0, 1.0) * 1_048_575.0);
    let (a, b) = (a as u32, b as u32);
    if a == b {
        return (32, 0.5 * (lo + hi));
    }
    let bit = 31 - (a ^ b).leading_zeros(); // highest differing bit of a 20-bit grid
    let cut = (b >> bit) << bit;
    (19 - bit, org + cut as f32 / 1_048_575.0 * size)
}
fn level(r: &PrimRef, org: Vec3, size: f32) -> u32 {
    (0..3).map(|a| cell_split(r.lo[a], r.hi[a], org[a], size).0).min().unwrap()
}
fn split_plane(r: &PrimRef, org: Vec3, size: f32) -> (usize, f32) {
    // split the longest axis, at the coarsest grid line that crosses it (so neighbours split at the same planes)
    let e = Vec3::from(r.hi) - Vec3::from(r.lo);
    let ax = if e.x >= e.y && e.x >= e.z { 0 } else if e.y >= e.z { 1 } else { 2 };
    let at = cell_split(r.lo[ax], r.hi[ax], org[ax], size).1;
    let (l, h) = (r.lo[ax], r.hi[ax]);
    // very unbalanced cuts gain nothing: fall back to the middle
    (ax, if at > l + 0.05 * (h - l) && at < h - 0.05 * (h - l) { at } else { 0.5 * (l + h) })
}
/// boxes of the two parts of a triangle cut by an axis plane, intersected with the reference box
fn clip(t: &[Vec3; 3], r: &PrimRef, ax: usize, at: f32) -> (Aabb, Aabb) {
    let (mut a, mut b) = (Aabb::EMPTY, Aabb::EMPTY);
    for i in 0..3 {
        let (p, q) = (t[i], t[(i + 1) % 3]);
        if p[ax] <= at { a.grow(p) }
        if p[ax] >= at { b.grow(p) }
        if (p[ax] < at) != (q[ax] < at) {
            let k = ((at - p[ax]) as f64 / (q[ax] - p[ax]) as f64).clamp(0.0, 1.0);
            let l = |a: usize| (p[a] as f64 + (q[a] as f64 - p[a] as f64) * k) as f32;
            let mut x = vec3(l(0), l(1), l(2));
            x[ax] = at;
            // the cut point is rounded: pad by a few ulp so no part of the triangle is lost
            let e = (p.abs().max(q.abs())) * 2.4e-7;
            a.grow(x - e); a.grow(x + e); b.grow(x - e); b.grow(x + e);
        }
    }
    a.hi[ax] = a.hi[ax].min(at);
    b.lo[ax] = b.lo[ax].max(at);
    let rb = r.aabb();
    let isect = |x: Aabb| Aabb::new(x.lo.max(rb.lo), x.hi.min(rb.hi));
    (isect(a), isect(b))
}
