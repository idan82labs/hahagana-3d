//! 8-wide hierarchy with quantised boxes, 80 bytes per node (Ylitie, Karras & Laine 2017). A binary tree is collapsed by dynamic programming: of all ways to form
//! wide nodes and leaves of up to `leaf_max` primitives out of its sub-trees the one with the smallest expected cost is taken. Children are stored in the slot
//! that lies in their direction, so a ray visits them roughly front to back without sorting.
use rt_core::bvh::Bvh2;
use rt_core::math::{vec3, Aabb, Vec3};

/// Same bytes as the shader reads: five vec4u
#[derive(Clone, Copy, Debug, Default, bytemuck::Pod, bytemuck::Zeroable)]
#[repr(C)]
pub struct Node8 {
    /// lower corner of all children
    pub p: [f32; 3],
    /// size of one quantisation step per axis as the exponent bits of a float (2^(e - 127))
    pub e: [u8; 3],
    /// which slots hold inner nodes
    pub inner: u8,
    /// index of the first inner child, of the first primitive (geometry.rs)
    pub child: u32,
    pub prim: u32,
    /// 0 = empty; inner node: 0b001 << 5 | 24 + slot; leaf: number of primitives in unary << 5 | offset of the first one
    pub meta: [u8; 8],
    pub lo: [[u8; 8]; 3],
    pub hi: [[u8; 8]; 3],
}
const _: () = assert!(size_of::<Node8>() == 80);

#[derive(Clone, Copy, Debug)]
pub struct Cfg {
    /// 1..=3
    pub leaf_max: u32,
    /// cost of one primitive relative to one node visit
    pub prim_cost: f32,
}

#[derive(Clone, Debug, Default)]
pub struct Wide8 {
    pub nodes: Vec<Node8>,
    /// primitive ids in the order of the leaves
    pub prims: Vec<u32>,
    pub bounds: Aabb,
    /// levels of nodes
    pub depth: u32,
}

const LEAF: u8 = 255;
const SAME: u8 = 254;

struct Plan<'a> {
    b: &'a Bvh2,
    /// cheapest way to represent a sub-tree by at most 1..=7 roots
    cost: Vec<[f32; 7]>,
    how: Vec<[u8; 7]>,
    /// primitives below: first, count
    span: Vec<[u32; 2]>,
}
impl<'a> Plan<'a> {
    fn new(b: &'a Bvh2, cfg: Cfg) -> Plan<'a> {
        let n = b.nodes.len();
        let mut p = Plan { b, cost: vec![[0.0; 7]; n], how: vec![[SAME; 7]; n], span: vec![[0; 2]; n] };
        for i in (0..n).rev() {
            // children always come after their parent
            let q = &b.nodes[i];
            let area = q.aabb().area();
            if q.is_leaf() {
                debug_assert!(q.count <= cfg.leaf_max);
                p.cost[i] = [area * q.count as f32 * cfg.prim_cost; 7];
                p.how[i][0] = LEAF;
                p.span[i] = [q.first, q.count];
                continue;
            }
            let (l, r) = (q.first as usize, q.first as usize + 1);
            let count = p.span[l][1] + p.span[r][1];
            p.span[i] = [p.span[l][0].min(p.span[r][0]), count];
            let (cl, cr) = (p.cost[l], p.cost[r]);
            // cheapest split of `slots` between both sides
            let share = |slots: usize| {
                let (mut best, mut at) = (f32::INFINITY, 0);
                for k in 1..slots {
                    if k <= 7 && slots - k <= 7 {
                        let c = cl[k - 1] + cr[slots - k - 1];
                        if c < best {
                            (best, at) = (c, k as u8);
                        }
                    }
                }
                (best, at)
            };
            let (c, k) = share(8);
            let inner = c + area;
            let leaf = if count <= cfg.leaf_max { area * count as f32 * cfg.prim_cost } else { f32::INFINITY };
            (p.cost[i][0], p.how[i][0]) = if leaf <= inner { (leaf, LEAF) } else { (inner, k) };
            for s in 2..=7 {
                let (c, k) = share(s);
                let last = p.cost[i][s - 2];
                (p.cost[i][s - 1], p.how[i][s - 1]) = if c < last { (c, k) } else { (last, SAME) };
            }
        }
        p
    }
    /// the children a wide node gets when node `i` is opened with `slots` places
    fn open(&self, i: usize, slots: usize, out: &mut Vec<u32>) {
        let k = if slots == 8 { self.how[i][0] } else { self.how[i][slots - 1] } as usize;
        let c = self.b.nodes[i].first as usize;
        self.place(c, k, out);
        self.place(c + 1, slots - k, out);
    }
    fn place(&self, i: usize, mut slots: usize, out: &mut Vec<u32>) {
        while slots > 1 && self.how[i][slots - 1] == SAME {
            slots -= 1;
        }
        if slots == 1 { out.push(i as u32) } else { self.open(i, slots, out) }
    }
    fn is_leaf(&self, i: u32) -> bool {
        self.how[i as usize][0] == LEAF
    }
}

/// Grows a box by the rounding errors of the box test in single precision
fn pad(b: Aabb) -> Aabb {
    let e = Vec3::splat((b.lo.abs().max(b.hi.abs())).max_element() * 5e-7 + 1e-7);
    Aabb::new(b.lo - e, b.hi + e)
}

/// The 8 boxes of a node, `None` = empty slot
fn quantise(boxes: &[Option<Aabb>; 8]) -> Node8 {
    let mut all = Aabb::EMPTY;
    boxes.iter().flatten().for_each(|b| all = all.union(*b));
    let mut n = Node8 { p: all.lo.into(), ..Default::default() };
    for a in 0..3 {
        let ext = (all.hi[a] as f64 - all.lo[a] as f64).max(1e-30);
        let mut e = (ext / 255.0).log2().ceil() as i32;
        while 2f64.powi(e) * 255.0 < ext {
            e += 1;
        }
        let e = e.max(-126);
        n.e[a] = (e + 127) as u8;
        let s = 2f64.powi(e);
        for (k, b) in boxes.iter().enumerate() {
            if let Some(b) = b {
                let q = |x: f32| (x as f64 - all.lo[a] as f64) / s;
                n.lo[a][k] = q(b.lo[a]).floor().clamp(0.0, 255.0) as u8;
                n.hi[a][k] = q(b.hi[a]).ceil().clamp(0.0, 255.0) as u8;
            }
        }
    }
    n
}
/// direction of a slot: bit a set = on the positive side of axis a
fn side(slot: usize) -> Vec3 {
    let s = |b: usize| if slot >> b & 1 == 1 { 1.0 } else { -1.0 };
    vec3(s(0), s(1), s(2))
}

impl Wide8 {
    pub fn collapse(b: &Bvh2, cfg: Cfg) -> Wide8 {
        assert!((1..=3).contains(&cfg.leaf_max));
        let mut w = Wide8 { bounds: b.bounds(), ..Default::default() };
        if b.nodes.is_empty() {
            return w;
        }
        let plan = Plan::new(b, cfg);
        w.nodes.reserve(b.nodes.len() / 5 + 1);
        w.prims.reserve(b.prims.len());
        w.nodes.push(Node8::default());
        // binary node, its wide node, level
        let mut todo = vec![(0u32, 0u32, 1u32)];
        let mut kids = Vec::with_capacity(8);
        while let Some((i, at, level)) = todo.pop() {
            w.depth = w.depth.max(level);
            kids.clear();
            if plan.is_leaf(i) { kids.push(i) } else { plan.open(i as usize, 8, &mut kids) }
            // best free slot for each child: the pair with the largest component in the slot's direction first
            let centre = b.nodes[i as usize].aabb().center();
            let mut gain = [[0f32; 8]; 8];
            for (k, &c) in kids.iter().enumerate() {
                let d = b.nodes[c as usize].aabb().center() - centre;
                for (s, g) in gain[k].iter_mut().enumerate() {
                    *g = d.dot(side(s));
                }
            }
            let mut slot = [u32::MAX; 8];
            let mut open = (1u32 << kids.len()) - 1;
            while open != 0 {
                let mut best = (f32::NEG_INFINITY, 0, 0);
                for k in (0..kids.len()).filter(|k| open >> k & 1 == 1) {
                    for s in (0..8).filter(|&s| slot[s] == u32::MAX) {
                        if gain[k][s] > best.0 {
                            best = (gain[k][s], k, s);
                        }
                    }
                }
                if best.0 == f32::NEG_INFINITY {
                    // not comparable (infinite boxes): any free slot
                    let k = open.trailing_zeros() as usize;
                    best = (0.0, k, (0..8).find(|&s| slot[s] == u32::MAX).unwrap());
                }
                slot[best.2] = kids[best.1];
                open &= !(1 << best.1);
            }
            let boxes = std::array::from_fn(|s| (slot[s] != u32::MAX).then(|| pad(b.nodes[slot[s] as usize].aabb())));
            let mut n = quantise(&boxes);
            (n.child, n.prim) = (w.nodes.len() as u32, w.prims.len() as u32);
            for (s, &c) in slot.iter().enumerate() {
                if c == u32::MAX {
                    continue;
                }
                if plan.is_leaf(c) {
                    let [first, count] = plan.span[c as usize];
                    n.meta[s] = (((1u32 << count) - 1) << 5 | (w.prims.len() as u32 - n.prim)) as u8;
                    w.prims.extend_from_slice(&b.prims[first as usize..(first + count) as usize]);
                } else {
                    n.inner |= 1 << s;
                    n.meta[s] = (1 << 5 | (24 + s)) as u8;
                    todo.push((c, w.nodes.len() as u32, level + 1));
                    w.nodes.push(Node8::default());
                }
            }
            w.nodes[at as usize] = n;
        }
        w.nodes.shrink_to_fit();
        w
    }
}
impl Node8 {
    /// box of a child (a little larger than what is inside)
    pub fn child_box(&self, s: usize) -> Aabb {
        let f = |q: &[[u8; 8]; 3], a: usize| self.p[a] + q[a][s] as f32 * f32::from_bits((self.e[a] as u32) << 23);
        Aabb::new(vec3(f(&self.lo, 0), f(&self.lo, 1), f(&self.lo, 2)), vec3(f(&self.hi, 0), f(&self.hi, 1), f(&self.hi, 2)))
    }
    /// What the traversal has on its stack when it is about to enter this child: (index, bits). Bits above 23: inner nodes, below: primitives
    pub fn child_group(&self, s: usize) -> Option<[u32; 2]> {
        let m = self.meta[s] as u32;
        if m == 0 {
            None
        } else if self.inner >> s & 1 == 1 {
            Some(node_group(self.child + (self.inner as u32 & ((1 << s) - 1)).count_ones()))
        } else {
            Some([self.prim, (m >> 5) << (m & 31)])
        }
    }
    /// number of primitives in its leaves
    pub fn leaf_size(&self) -> u32 {
        (0..8).filter(|&s| self.meta[s] != 0 && self.inner >> s & 1 == 0).map(|s| (self.meta[s] & 31) as u32 + (self.meta[s] >> 5).count_ones()).max().unwrap_or(0)
    }
    /// box around all children
    pub fn bounds(&self) -> Aabb {
        (0..8).filter(|&s| self.meta[s] != 0).fold(Aabb::EMPTY, |a, s| a.union(self.child_box(s)))
    }
}
/// a single node waiting to be visited
pub fn node_group(i: u32) -> [u32; 2] {
    [i, 1 << 31]
}
