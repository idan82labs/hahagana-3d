//! N-wide nodes, SoA triangle packs and the traversal kernels. Generic over the node width `N` and the pack width `W`; the crate picks 8/8 on AVX2 and 4/4 on WASM.
use super::build::{BuildCfg, Bvh2, PrimRef};
use crate::math::{Aabb, Vec3};
use crate::simd::Lanes;
use std::mem::MaybeUninit;

/// Reference to a child: inner node index, or `LEAF | (count - 1) << 27 | first`
pub const LEAF: u32 = 1 << 31;
/// Unused child slot / empty hierarchy
pub const EMPTY: u32 = u32::MAX;
const FIRST_MASK: u32 = (1 << 27) - 1;
/// Largest number of packs (or instance references) behind one leaf reference
pub const MAX_LEAF: u32 = 15;
/// Triangle ids carry this bit when a hit must be confirmed by the `Filter` (alpha-tested foliage, glass)
pub const NON_OPAQUE: u32 = 1 << 31;
const STACK: usize = 512;

/// Structure-of-arrays boxes of up to N children: `b[2 * axis]` = minima, `b[2 * axis + 1]` = maxima. 112 bytes (N = 4) / 224 bytes (N = 8).
#[derive(Clone, Copy, Debug)]
#[repr(C, align(32))]
pub struct WideNode<const N: usize> {
    pub b: [[f32; N]; 6],
    pub child: [u32; N],
}
impl<const N: usize> WideNode<N> {
    const EMPTY: Self = {
        let mut b = [[f32::INFINITY; N]; 6];
        b[1] = [f32::NEG_INFINITY; N];
        b[3] = [f32::NEG_INFINITY; N];
        b[5] = [f32::NEG_INFINITY; N];
        WideNode { b, child: [EMPTY; N] }
    };
}

/// W triangles, `v[vertex][axis][lane]`. Unused lanes hold NaN (they fail every comparison).
#[derive(Clone, Copy, Debug)]
#[repr(C, align(32))]
pub struct TriPack<const W: usize> {
    pub v: [[[f32; W]; 3]; 3],
    pub id: [u32; W],
}

#[inline(always)]
pub fn leaf_range(r: u32) -> std::ops::Range<usize> {
    let f = (r & FIRST_MASK) as usize;
    f..f + ((r >> 27) & 15) as usize + 1
}

/// Hierarchy without its leaves' payload
#[derive(Clone, Debug)]
pub struct Wide<const N: usize> {
    pub nodes: Vec<WideNode<N>>,
    pub root: u32,
    pub bounds: Aabb,
}
impl<const N: usize> Default for Wide<N> {
    fn default() -> Self {
        Wide { nodes: vec![], root: EMPTY, bounds: Aabb::EMPTY }
    }
}
impl<const N: usize> Wide<N> {
    /// Collapse a binary tree: each wide node repeatedly opens its child with the largest surface area. `leaf(prims) -> (first, count)` stores the payload.
    pub fn collapse(b: &Bvh2, mut leaf: impl FnMut(&[u32]) -> (u32, u32)) -> Self {
        if b.nodes.is_empty() {
            return Self::default();
        }
        let mut w = Wide { nodes: Vec::with_capacity(b.nodes.len() / N + 1), root: EMPTY, bounds: b.bounds() };
        w.root = w.emit(b, 0, &mut leaf, 1);
        w.nodes.shrink_to_fit();
        w
    }
    fn emit(&mut self, b: &Bvh2, at: u32, leaf: &mut impl FnMut(&[u32]) -> (u32, u32), depth: usize) -> u32 {
        let n = &b.nodes[at as usize];
        if n.is_leaf() {
            let (first, count) = leaf(&b.prims[n.first as usize..(n.first + n.count) as usize]);
            assert!(first + count <= FIRST_MASK && (1..=MAX_LEAF).contains(&count));
            return LEAF | (count - 1) << 27 | first;
        }
        assert!(depth * (N - 1) < STACK, "hierarchy too deep");
        let mut kids = [0u32; N];
        (kids[0], kids[1]) = (n.first, n.first + 1);
        let mut len = 2;
        while len < N {
            let mut best = (0.0, usize::MAX);
            for (i, &k) in kids[..len].iter().enumerate() {
                let c = &b.nodes[k as usize];
                let a = c.aabb().area();
                if !c.is_leaf() && (best.1 == usize::MAX || a > best.0) {
                    best = (a, i);
                }
            }
            if best.1 == usize::MAX {
                break;
            }
            let f = b.nodes[kids[best.1] as usize].first;
            kids[best.1] = f;
            kids[len] = f + 1;
            len += 1;
        }
        // big children first: the likely path stays close in memory
        kids[..len].sort_by(|x, y| b.nodes[*y as usize].aabb().area().total_cmp(&b.nodes[*x as usize].aabb().area()));
        let me = self.nodes.len();
        self.nodes.push(WideNode::EMPTY);
        for (i, &k) in kids[..len].iter().enumerate() {
            let bb = b.nodes[k as usize].aabb();
            let r = self.emit(b, k, leaf, depth + 1);
            let w = &mut self.nodes[me];
            for a in 0..3 {
                w.b[2 * a][i] = bb.lo[a];
                w.b[2 * a + 1][i] = bb.hi[a];
            }
            w.child[i] = r;
        }
        me as u32
    }
}

/// Ray constants shared by the box and the triangle test
#[derive(Clone, Copy)]
pub struct Prep {
    pub org: Vec3,
    pub tmin: f32,
    inv: Vec3,
    near: [usize; 3],
    k: [usize; 3],
    s: Vec3,
}
impl Prep {
    #[inline(always)]
    pub fn new(org: Vec3, dir: Vec3, tmin: f32) -> Self {
        let tiny = |d: f32| if d.abs() < 1e-18 { 1e-18f32.copysign(d) } else { d };
        let inv = Vec3::new(1.0 / tiny(dir.x), 1.0 / tiny(dir.y), 1.0 / tiny(dir.z));
        let near = [(inv.x < 0.0) as usize, 2 + (inv.y < 0.0) as usize, 4 + (inv.z < 0.0) as usize];
        // shear so that the ray becomes the +z axis (Woop, Benthin & Wald 2013); kx/ky swap keeps the winding
        let a = dir.abs();
        let kz = if a.x > a.y { if a.x > a.z { 0 } else { 2 } } else if a.y > a.z { 1 } else { 2 };
        let (kx, ky) = ([1, 2, 0][kz], [2, 0, 1][kz]);
        let (kx, ky) = if dir[kz] < 0.0 { (ky, kx) } else { (kx, ky) };
        let sz = 1.0 / dir[kz];
        Prep { org, tmin, inv, near, k: [kx, ky, kz], s: Vec3::new(dir[kx] * sz, dir[ky] * sz, sz) }
    }
}

/// Decides about hits on primitives flagged `NON_OPAQUE`
pub trait Filter {
    /// `true`: the hit counts. `u`, `v` = barycentric weights of the 2nd and 3rd vertex.
    fn accept(&mut self, inst: u32, prim: u32, t: f32, u: f32, v: f32) -> bool;
}
/// Treats every primitive as opaque
pub struct Opaque;
impl Filter for Opaque {
    #[inline(always)]
    fn accept(&mut self, _: u32, _: u32, _: f32, _: f32, _: f32) -> bool {
        true
    }
}

/// Closest hit so far. `t` doubles as the current end of the ray.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Hit {
    pub t: f32,
    /// barycentric weights of the 2nd and 3rd vertex
    pub u: f32,
    pub v: f32,
    pub prim: u32,
    pub inst: u32,
}
impl Hit {
    pub const NONE: u32 = u32::MAX;
    #[inline(always)]
    pub fn new(tmax: f32) -> Self {
        Hit { t: tmax, u: 0.0, v: 0.0, prim: Self::NONE, inst: Self::NONE }
    }
    #[inline(always)]
    pub fn is_hit(&self) -> bool {
        self.prim != Self::NONE
    }
}

/// Stack traversal. `leaf(reference, tmax)` shortens `tmax` or returns true to stop. Children are visited front to back.
///
/// The slab test is conservative (Ize 2013: far distances grown by a few ulp), so rays never slip between neighbouring boxes.
#[inline(always)]
pub(crate) unsafe fn walk<V: Lanes, const N: usize>(nodes: &[WideNode<N>], root: u32, r: &Prep, tmax: &mut f32, mut leaf: impl FnMut(u32, &mut f32) -> bool) -> bool {
    const { assert!(V::N == N, "SIMD width does not match the node width") };
    if root == EMPTY {
        return false;
    }
    let (ox, oy, oz) = (V::splat(r.org.x), V::splat(r.org.y), V::splat(r.org.z));
    let (ix, iy, iz) = (V::splat(r.inv.x), V::splat(r.inv.y), V::splat(r.inv.z));
    let grow = 1.000_000_5f32; // 4 ulp: subtraction + multiplication on both sides
    let (gx, gy, gz) = (V::splat(r.inv.x * grow), V::splat(r.inv.y * grow), V::splat(r.inv.z * grow));
    let t0 = V::splat(r.tmin);
    let mut t1 = V::splat(*tmax);
    let mut stack: [MaybeUninit<u64>; STACK] = [MaybeUninit::uninit(); STACK]; // (distance bits, reference): integer order = distance order
    let mut sp = 0usize;
    let mut cur = root;
    let base = nodes.as_ptr();
    let [nx, ny, nz] = r.near;
    loop {
        while cur & LEAF == 0 {
            let n = &*base.add(cur as usize);
            let p = n.b.as_ptr() as *const f32;
            let lx = V::load(p.add(nx * N)).sub(ox).mul(ix);
            let ly = V::load(p.add(ny * N)).sub(oy).mul(iy);
            let lz = V::load(p.add(nz * N)).sub(oz).mul(iz);
            let hx = V::load(p.add((nx ^ 1) * N)).sub(ox).mul(gx);
            let hy = V::load(p.add((ny ^ 1) * N)).sub(oy).mul(gy);
            let hz = V::load(p.add((nz ^ 1) * N)).sub(oz).mul(gz);
            let near = lx.max_acc(ly.max_acc(lz.max_acc(t0)));
            let far = hx.min_acc(hy.min_acc(hz.min_acc(t1)));
            let mut m = near.le(far).bits();
            if m == 0 {
                cur = EMPTY;
                break;
            }
            let i = m.trailing_zeros() as usize;
            m &= m - 1;
            if m == 0 {
                cur = *n.child.get_unchecked(i);
                continue;
            }
            let mut d = [MaybeUninit::<f32>::uninit(); N];
            near.store(d.as_mut_ptr() as *mut f32);
            let key = |i: usize| ((d.get_unchecked(i).assume_init().to_bits() as u64) << 32) | *n.child.get_unchecked(i) as u64;
            let a = key(i);
            let b = key(m.trailing_zeros() as usize);
            m &= m - 1;
            if m == 0 {
                let (near, far) = if a < b { (a, b) } else { (b, a) };
                stack.get_unchecked_mut(sp).write(far);
                sp += 1;
                cur = near as u32;
                continue;
            }
            // 3 or more: insertion sort on the stack, nearest on top
            let start = sp;
            let mut push = |k: u64, sp: &mut usize| {
                let mut j = *sp;
                while j > start && stack.get_unchecked(j - 1).assume_init() < k {
                    let x = *stack.get_unchecked(j - 1);
                    *stack.get_unchecked_mut(j) = x;
                    j -= 1;
                }
                stack.get_unchecked_mut(j).write(k);
                *sp += 1;
            };
            push(a, &mut sp);
            push(b, &mut sp);
            while m != 0 {
                push(key(m.trailing_zeros() as usize), &mut sp);
                m &= m - 1;
            }
            sp -= 1;
            cur = stack.get_unchecked(sp).assume_init() as u32;
        }
        if cur != EMPTY {
            if leaf(cur, tmax) {
                return true;
            }
            t1 = V::splat(*tmax);
        }
        let limit = tmax.to_bits();
        loop {
            if sp == 0 {
                return false;
            }
            sp -= 1;
            let e = stack.get_unchecked(sp).assume_init();
            if (e >> 32) as u32 <= limit {
                cur = e as u32;
                break;
            }
        }
    }
}

/// Watertight test of one pack. `f(lane, t, u, v)` is called for hits with `tmin < t < tmax` and returns true to stop.
#[inline(always)]
unsafe fn test_pack<T: Lanes, const W: usize>(p: &TriPack<W>, r: &Prep, tmax: f32, mut f: impl FnMut(usize, f32, f32, f32) -> bool) -> bool {
    const { assert!(T::N == W, "SIMD width does not match the pack width") };
    let [kx, ky, kz] = r.k;
    let (ox, oy, oz) = (T::splat(r.org[kx]), T::splat(r.org[ky]), T::splat(r.org[kz]));
    let (sx, sy) = (T::splat(-r.s.x), T::splat(-r.s.y));
    let q = p.v.as_ptr() as *const f32;
    let at = |v: usize, k: usize| T::load(q.add((v * 3 + k) * W));
    let (az, bz, cz) = (at(0, kz).sub(oz), at(1, kz).sub(oz), at(2, kz).sub(oz));
    // per-vertex shear: any rounding is the same for all triangles that share the vertex, so fused operations are fine here ...
    let (ax, ay) = (az.mul_add(sx, at(0, kx).sub(ox)), az.mul_add(sy, at(0, ky).sub(oy)));
    let (bx, by) = (bz.mul_add(sx, at(1, kx).sub(ox)), bz.mul_add(sy, at(1, ky).sub(oy)));
    let (cx, cy) = (cz.mul_add(sx, at(2, kx).sub(ox)), cz.mul_add(sy, at(2, ky).sub(oy)));
    // ... but the edge functions must be exactly antisymmetric: no FMA
    let mut u = cx.mul(by).sub(cy.mul(bx));
    let mut v = ax.mul(cy).sub(ay.mul(cx));
    let mut w = bx.mul(ay).sub(by.mul(ax));
    let zero = T::splat(0.0);
    let on_edge = u.eq(zero).or(v.eq(zero)).or(w.eq(zero)).bits();
    if on_edge != 0 {
        (u, v, w) = exact_edges::<T, W>(on_edge, [ax, ay, bx, by, cx, cy], [u, v, w]);
    }
    let pos = zero.le(u).and(zero.le(v)).and(zero.le(w));
    let neg = u.le(zero).and(v.le(zero)).and(w.le(zero));
    let inside = pos.or(neg);
    if inside.bits() == 0 {
        return false;
    }
    let det = u.add(v).add(w);
    let inv = T::splat(1.0).div(det); // det == 0 (edge-on) gives inf / NaN and fails the range test
    let t = u.mul(az).add(v.mul(bz)).add(w.mul(cz)).mul(T::splat(r.s.z)).mul(inv);
    let mut m = inside.and(T::splat(r.tmin).lt(t)).and(t.lt(T::splat(tmax))).bits();
    if m == 0 {
        return false;
    }
    let (mut ta, mut ua, mut va) = ([0f32; W], [0f32; W], [0f32; W]);
    t.store(ta.as_mut_ptr());
    v.mul(inv).store(ua.as_mut_ptr());
    w.mul(inv).store(va.as_mut_ptr());
    while m != 0 {
        let i = m.trailing_zeros() as usize;
        m &= m - 1;
        if f(i, *ta.get_unchecked(i), *ua.get_unchecked(i), *va.get_unchecked(i)) {
            return true;
        }
    }
    false
}

/// Double precision fallback for lanes where the ray passes exactly through an edge or vertex
#[cold]
#[inline(never)]
unsafe fn exact_edges<T: Lanes, const W: usize>(lanes: u32, p: [T; 6], e: [T; 3]) -> (T, T, T) {
    let mut q = [[0f32; W]; 6];
    let mut o = [[0f32; W]; 3];
    for i in 0..6 {
        p[i].store(q[i].as_mut_ptr());
    }
    for i in 0..3 {
        e[i].store(o[i].as_mut_ptr());
    }
    for i in 0..W {
        if lanes >> i & 1 == 1 {
            let [ax, ay, bx, by, cx, cy] = [q[0][i] as f64, q[1][i] as f64, q[2][i] as f64, q[3][i] as f64, q[4][i] as f64, q[5][i] as f64];
            o[0][i] = (cx * by - cy * bx) as f32;
            o[1][i] = (ax * cy - ay * cx) as f32;
            o[2][i] = (bx * ay - by * ax) as f32;
        }
    }
    (T::load(o[0].as_ptr()), T::load(o[1].as_ptr()), T::load(o[2].as_ptr()))
}

/// Bottom level: triangles of one mesh in object space
#[derive(Clone, Debug)]
pub struct Blas<const N: usize, const W: usize> {
    pub tree: Wide<N>,
    pub packs: Vec<TriPack<W>>,
}

/// How to build a BLAS
#[derive(Clone, Copy, Debug)]
pub struct BlasCfg {
    /// extra references for clipping large and slanted triangles, as a fraction of the triangle count (0 = off)
    pub split: f32,
    pub node_cost: f32,
}
impl Default for BlasCfg {
    fn default() -> Self {
        BlasCfg { split: 0.0, node_cost: 1.0 }
    }
}

impl<const N: usize, const W: usize> Blas<N, W> {
    /// `tri(i)` = vertices of triangle i; `flags(i)` = 0 or `NON_OPAQUE`. Degenerate and non-finite triangles are dropped.
    pub fn build(count: usize, tri: impl Fn(u32) -> [Vec3; 3], flags: impl Fn(u32) -> u32, cfg: BlasCfg) -> Self {
        assert!(count < NON_OPAQUE as usize);
        let mut refs = Vec::with_capacity(count + (count as f32 * cfg.split) as usize);
        for i in 0..count as u32 {
            let [a, b, c] = tri(i);
            let bb = Aabb::new(a.min(b).min(c), a.max(b).max(c));
            if bb.lo.is_finite() && bb.hi.is_finite() && !(a == b || b == c || c == a) {
                refs.push(PrimRef::new(bb, i));
            }
        }
        // a split primitive can be visited twice: harmless for opaque hits, wrong for filters that accumulate transmittance
        super::build::presplit(&mut refs, &tri, |i| flags(i) & NON_OPAQUE == 0, cfg.split);
        let b2 = Bvh2::build(&mut refs, BuildCfg { leaf_max: W as u32, lanes: W as u32, node_cost: cfg.node_cost });
        drop(refs);
        Self::from_bvh2(&b2, tri, flags)
    }
    pub fn from_bvh2(b2: &Bvh2, tri: impl Fn(u32) -> [Vec3; 3], flags: impl Fn(u32) -> u32) -> Self {
        let mut packs: Vec<TriPack<W>> = Vec::with_capacity(b2.prims.len() * 5 / (4 * W) + 1);
        let tree = Wide::collapse(b2, |ids| {
            let first = packs.len();
            for c in ids.chunks(W) {
                let mut p = TriPack { v: [[[f32::NAN; W]; 3]; 3], id: [0; W] };
                for (l, &id) in c.iter().enumerate() {
                    let t = tri(id);
                    for (v, q) in t.iter().enumerate() {
                        for a in 0..3 {
                            p.v[v][a][l] = q[a];
                        }
                    }
                    p.id[l] = id | flags(id);
                }
                packs.push(p);
            }
            (first as u32, (packs.len() - first) as u32)
        });
        packs.shrink_to_fit();
        Blas { tree, packs }
    }
    pub fn bytes(&self) -> usize {
        std::mem::size_of_val(&self.tree.nodes[..]) + std::mem::size_of_val(&self.packs[..])
    }

    /// Closest hit in object space; updates `hit` (whose `t` limits the search).
    #[inline(always)]
    pub fn closest<V: Lanes, T: Lanes>(&self, r: &Prep, root: u32, inst: u32, hit: &mut Hit, f: &mut impl Filter) {
        let mut tmax = hit.t;
        let packs = self.packs.as_ptr();
        unsafe {
            walk::<V, N>(&self.tree.nodes, root, r, &mut tmax, |leaf, tmax| {
                for i in leaf_range(leaf) {
                    let p = &*packs.add(i);
                    test_pack::<T, W>(p, r, *tmax, |l, t, u, v| {
                        let id = *p.id.get_unchecked(l);
                        if t < *tmax && (id & NON_OPAQUE == 0 || f.accept(inst, id & !NON_OPAQUE, t, u, v)) {
                            *hit = Hit { t, u, v, prim: id & !NON_OPAQUE, inst };
                            *tmax = t;
                        }
                        false
                    });
                }
                false
            });
        }
    }
    /// Any accepted hit before `tmax`?
    #[inline(always)]
    pub fn any<V: Lanes, T: Lanes>(&self, r: &Prep, root: u32, inst: u32, tmax: f32, f: &mut impl Filter) -> bool {
        let packs = self.packs.as_ptr();
        unsafe {
            walk::<V, N>(&self.tree.nodes, root, r, &mut { tmax }, |leaf, tmax| {
                for i in leaf_range(leaf) {
                    let p = &*packs.add(i);
                    if test_pack::<T, W>(p, r, *tmax, |l, t, u, v| {
                        let id = *p.id.get_unchecked(l);
                        id & NON_OPAQUE == 0 || f.accept(inst, id & !NON_OPAQUE, t, u, v)
                    }) {
                        return true;
                    }
                }
                false
            })
        }
    }
}
