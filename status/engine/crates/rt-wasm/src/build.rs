//! Triangles -> bottom-level hierarchy in cells.
//!
//! 1. Corners are snapped to the grid, triangles that share an edge are joined to pairs: one cell, one fetch, two triangles.
//! 2. Slanted pairs that fill their box badly (walls of the neighbours are not parallel to our axes) are listed several times with smaller boxes.
//! 3. Binary SAH tree by rt-core, improved by moving subtrees to better places.
//! 4. Optimal collapse to four children per node (dynamic programming over the binary tree), written out with siblings side by side.
use crate::cells::*;
use rt_core::bvh::{BuildCfg, Bvh2, PrimRef};
use rt_core::math::*;
use std::collections::BinaryHeap;

const NONE: u32 = u32::MAX;
/// In place of source triangles: a node; first and second cell of a wide one
pub const INNER: [u32; 2] = [NONE; 2];
pub const WIDE: [[u32; 2]; 2] = [[NONE, 0], [NONE, 1]];

/// Triangle soup with everything that shading needs, collected from any number of parts
#[derive(Clone, Default)]
pub struct Mesh {
    pub p: Vec<Vec3>,
    pub uv: Vec<Vec2>,
    /// RGBA8: tint, ambient occlusion
    pub tint: Vec<u32>,
    pub mat: Vec<u16>,
    pub office: Vec<u16>,
    pub tri: Vec<[u32; 3]>,
}
/// One part of a mesh: attributes per vertex; empty = white, no uv, no office, `material` for everything
#[derive(Clone, Copy, Default)]
pub struct Part<'a> {
    pub p: &'a [f32],
    pub tri: &'a [u32],
    pub uv: &'a [f32],
    pub tint: &'a [u8],
    pub mat: &'a [u16],
    pub office: &'a [u16],
    pub material: u16,
}
impl Mesh {
    pub fn add(&mut self, a: Part, m: &Affine3A) {
        let (n, first) = (a.p.len() / 3, self.p.len() as u32);
        self.p.extend(a.p.chunks_exact(3).map(|p| m.transform_point3(vec3(p[0], p[1], p[2]))));
        self.uv.extend((0..n).map(|i| if a.uv.len() >= 2 * n { vec2(a.uv[2 * i], a.uv[2 * i + 1]) } else { Vec2::ZERO }));
        self.tint.extend((0..n).map(|i| if a.tint.len() >= 4 * n { u32::from_le_bytes([a.tint[4 * i], a.tint[4 * i + 1], a.tint[4 * i + 2], a.tint[4 * i + 3]]) } else { NONE }));
        self.mat.extend((0..n).map(|i| *a.mat.get(i).unwrap_or(&a.material)));
        self.office.extend((0..n).map(|i| *a.office.get(i).unwrap_or(&0)));
        let flip = m.matrix3.determinant() < 0.0;
        self.tri.extend(a.tri.chunks_exact(3).filter(|t| t.iter().all(|&v| (v as usize) < n)).map(|t| if flip { [t[0], t[2], t[1]] } else { [t[0], t[1], t[2]] }.map(|v| v + first)));
    }
    pub fn bounds(&self) -> Aabb {
        let mut b = Aabb::EMPTY;
        self.tri.iter().flatten().for_each(|&v| b.grow(self.p[v as usize]));
        b
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Settings {
    /// additional boxes for badly filled ones, as a fraction of the number of pairs
    pub split: f32,
    /// passes of the tree optimiser
    pub passes: u32,
    /// costs of visiting a node relative to a pair
    pub node_cost: f32,
    /// nodes of two cells (cells.rs)
    pub wide: bool,
}
impl Default for Settings {
    fn default() -> Self {
        Settings { split: 0.3, passes: 0, node_cost: 1.0, wide: false }
    }
}

/// Finished hierarchy, cell numbers relative to its own start
#[derive(Clone, Debug, Default)]
pub struct Blas {
    pub sheet: Sheet,
    pub root: u32,
    pub grid: Option<Grid>,
    /// metres
    pub bounds: Aabb,
    pub triangles: u32,
}
/// Cells, their shading words and for pairs the numbers of the two source triangles (INNER, WIDE = cells of nodes)
#[derive(Clone, Debug, Default)]
pub struct Sheet {
    pub cells: Vec<Cell>,
    pub attr: Vec<Cell>,
    pub src: Vec<[u32; 2]>,
    /// largest number of stack entries a ray can need
    pub stack: u32,
}

/// Corners a b c e = triangles (a b c) and (a c e)
struct Pair {
    v: [[u32; 3]; 4],
    /// source vertices
    at: [u32; 4],
    tri: [u32; 2],
    meta: u32,
}
impl Pair {
    /// corners in box units
    fn corners(&self) -> [Vec3; 4] {
        self.v.map(|c| Vec3::from(c.map(|x| x as f32 / Grid::SUB)))
    }
}

/// Rows with this flag leave no trace (clear glass that reflections look through)
pub const SKIP: u8 = 128;
/// `flags`: per material row the bits of `cells::meta`, shifted down by 9, and SKIP. Bit 15 of a material number: LIGHTMAP
fn pairs(m: &Mesh, g: &Grid, flags: &[u8]) -> Vec<Pair> {
    let q: Vec<[u32; 3]> = m.p.iter().map(|&p| g.corner(p)).collect();
    let room = g.bounds();
    let has_area = |t: &[u32; 3]| {
        let [a, b, c] = t.map(|v| q[v as usize].map(|x| x as i64));
        let (e, f) = ([b[0] - a[0], b[1] - a[1], b[2] - a[2]], [c[0] - a[0], c[1] - a[1], c[2] - a[2]]);
        e[1] * f[2] != e[2] * f[1] || e[2] * f[0] != e[0] * f[2] || e[0] * f[1] != e[1] * f[0]
    };
    let inside = |t: &[u32; 3]| {
        let p = t.map(|v| m.p[v as usize]);
        (0..3).all(|a| p.iter().any(|p| p[a] > room.lo[a]) && p.iter().any(|p| p[a] < room.hi[a]))
    };
    let row = |t: usize| m.mat[m.tri[t][0] as usize] as u32;
    let flag = |t: usize| *flags.get((row(t) & (meta::MATERIALS - 1)) as usize).unwrap_or(&0);
    let used: Vec<bool> = m.tri.iter().enumerate().map(|(i, t)| flag(i) & SKIP == 0 && inside(t) && has_area(t)).collect();
    // directed edges by end points; the partner of an edge runs the other way
    let ends = |e: u32| {
        let t = &m.tri[e as usize / 3];
        (t[e as usize % 3], t[(e as usize + 1) % 3])
    };
    let mask = (m.tri.len() * 4).next_power_of_two() - 1;
    let slot = |a: u32, b: u32| {
        let h = |v: u32| { let v = q[v as usize]; (v[0] as u64 | (v[1] as u64) << 20 | (v[2] as u64) << 40).wrapping_mul(0x9E37_79B9_7F4A_7C15) };
        ((h(a) ^ h(b).rotate_left(29)).wrapping_mul(0xD6E8_FEB8_6659_FD93) >> 32) as usize & mask
    };
    let (mut head, mut next) = (vec![NONE; mask + 1], vec![NONE; m.tri.len() * 3]);
    for t in (0..m.tri.len()).filter(|&t| used[t]) {
        for e in 3 * t..3 * t + 3 {
            let (a, b) = ends(e as u32);
            let s = slot(a, b);
            (next[e], head[s]) = (head[s], e as u32);
        }
    }
    let meta = |t: usize| meta::pack(row(t)) | (flag(t) as u32 & 63) << 9 | (row(t) >> 15) * (meta::LIGHTMAP | meta::UNIT_UV);
    let alike = |a: u32, b: u32, kind: u32| {
        let (a, b) = (a as usize, b as usize);
        let far = if kind & meta::LIGHTMAP != 0 { 1e-4 } else if kind & meta::UNIT_UV != 0 { 0.01 } else { 0.04 };
        let near = m.tint[a].to_le_bytes().iter().zip(m.tint[b].to_le_bytes()).all(|(x, y)| x.abs_diff(y) <= 12);
        a == b || near && (m.uv[a] - m.uv[b]).abs().max_element() < far && m.office[a] == m.office[b]
    };
    let area = |t: &[u32]| {
        let mut b = Aabb::EMPTY;
        t.iter().for_each(|&v| b.grow(Vec3::from(q[v as usize].map(|x| x as f32))));
        b.area()
    };
    let mut mate = vec![(NONE, 0u32); m.tri.len()]; // edge of this triangle, edge of the partner
    // first the obvious halves of a quad, then whatever still saves a box
    for limit in [0.65, 0.98] {
        for t in (0..m.tri.len()).filter(|&t| used[t]) {
            if mate[t].0 != NONE {
                continue;
            }
            let mut best = (limit, NONE, NONE);
            for e in 3 * t as u32..3 * t as u32 + 3 {
                let (a, b) = ends(e);
                let mut o = head[slot(b, a)];
                while o != NONE {
                    let (u, (c, d)) = (o as usize / 3, ends(o));
                    if u != t && mate[u].0 == NONE && q[c as usize] == q[b as usize] && q[d as usize] == q[a as usize] && meta(u) == meta(t) && alike(c, b, meta(t)) && alike(d, a, meta(t)) {
                        let far = m.tri[u][(o as usize + 2) % 3];
                        let [x, y, z] = m.tri[t];
                        let gain = area(&[x, y, z, far]) / (area(&m.tri[t]) + area(&m.tri[u])).max(1e-20);
                        if gain < best.0 {
                            best = (gain, e, o);
                        }
                    }
                    o = next[o as usize];
                }
            }
            if best.1 != NONE {
                mate[t] = (best.1, best.2);
                mate[best.2 as usize / 3] = (best.2, best.1);
            }
        }
    }
    let mut out = Vec::with_capacity(m.tri.len() / 2 + 16);
    for t in (0..m.tri.len()).filter(|&t| used[t]) {
        let ([x, y, z], (e, o)) = (m.tri[t], mate[t]);
        let (at, other) = if e == NONE {
            ([x, y, z, z], NONE)
        } else if o / 3 < t as u32 {
            continue; // written with its partner
        } else {
            let k = e as usize % 3;
            ([m.tri[t][(k + 1) % 3], m.tri[t][(k + 2) % 3], m.tri[t][k], m.tri[o as usize / 3][(o as usize + 2) % 3]], o / 3)
        };
        out.push(Pair { v: at.map(|v| q[v as usize]), at, tri: [t as u32, other], meta: meta(t) });
    }
    out
}

/// Boxes of the pairs in whole grid units; `extra` more of them where cutting a pair in two saves most
fn boxes(pairs: &[Pair], extra: f32) -> Vec<PrimRef> {
    const EDGES: [(usize, usize); 5] = [(0, 1), (1, 2), (2, 0), (2, 3), (3, 0)];
    let mut parts: Vec<(Aabb, f32, u32)> = Vec::with_capacity(pairs.len() + (pairs.len() as f32 * extra) as usize);
    let mut heap = BinaryHeap::new();
    let waste = |b: &Aabb, ideal: f32| (b.area() - ideal).max(0.0).to_bits(); // bits of positive floats are ordered like the numbers
    for (i, p) in pairs.iter().enumerate() {
        let v = p.corners();
        let mut b = Aabb::EMPTY;
        v.iter().for_each(|&v| b.grow(v));
        // area of the box if the surface were cut into infinitely small pieces
        let shadow = |a: usize, b: usize, c: usize| { let n = (v[b] - v[a]).cross(v[c] - v[a]).abs(); (n.x + n.y + n.z) * 0.5 };
        let ideal = shadow(0, 1, 2) + shadow(0, 2, 3);
        heap.push((waste(&b, ideal), i));
        parts.push((b, ideal, i as u32));
    }
    let budget = parts.capacity();
    while parts.len() < budget {
        let Some((w, i)) = heap.pop() else { break };
        let (b, ideal, pair) = parts[i];
        if f32::from_bits(w) < 0.1 * ideal + 16.0 {
            continue;
        }
        let e = b.extent();
        let ax = if e.x >= e.y && e.x >= e.z { 0 } else if e.y >= e.z { 1 } else { 2 };
        let at = 0.5 * (b.lo[ax] + b.hi[ax]);
        let v = pairs[pair as usize].corners();
        let (mut l, mut r) = (Aabb::EMPTY, Aabb::EMPTY);
        for p in v {
            if p[ax] <= at { l.grow(p) } else { r.grow(p) }
        }
        for (s, t) in EDGES.map(|(s, t)| (v[s], v[t])) {
            if (s[ax] <= at) != (t[ax] <= at) {
                let mut x = s + (t - s) * ((at - s[ax]) / (t[ax] - s[ax]));
                x[ax] = at;
                l.grow(x);
                r.grow(x);
            }
        }
        for (k, x) in [l, r].into_iter().enumerate() {
            let x = Aabb::new(x.lo.max(b.lo), x.hi.min(b.hi));
            if x.is_empty() {
                continue;
            }
            let part = (x, 0.5 * ideal, pair);
            let at = if k == 0 { parts[i] = part; i } else { parts.push(part); parts.len() - 1 };
            heap.push((waste(&x, part.1), at));
        }
    }
    // room for the rounding of rays and of the cuts above
    const PAD: f32 = 0.125;
    parts.iter().map(|(b, _, i)| PrimRef::new(Aabb::new((b.lo - PAD).floor().max(Vec3::ZERO), (b.hi + PAD).ceil().min(Vec3::splat(Grid::UNITS))), *i)).collect()
}

/// What becomes of a node of the binary tree
#[derive(Clone, Copy, Default)]
struct Plan {
    /// lowest cost as at most 1, 2, 3 subtrees
    cost: [f32; 3],
    /// how to get 2, 3, 4 subtrees: how many of them come from the left child; 0 = one less is better
    left: [u8; 3],
    leaf: bool,
    n: u32,
}
fn plan(t: &Bvh2, leaf_max: u32, node_cost: f32) -> Vec<Plan> {
    let mut p = vec![Plan::default(); t.nodes.len()];
    // children are stored behind their parent
    for i in (0..t.nodes.len()).rev() {
        let n = &t.nodes[i];
        let area = n.aabb().area();
        p[i] = if n.is_leaf() {
            Plan { cost: [area * n.count as f32; 3], left: [0; 3], leaf: true, n: n.count }
        } else {
            let (l, r) = (p[n.first as usize], p[n.first as usize + 1]);
            let best = |k: usize| (1..k).map(|j| (l.cost[j - 1] + r.cost[k - j - 1], j as u8)).fold((f32::INFINITY, 1), |a, b| if b.0 < a.0 { b } else { a });
            let (four, n) = (best(4), l.n + r.n);
            let as_leaf = if n <= leaf_max { area * n as f32 } else { f32::INFINITY };
            let one = (four.0 + area * node_cost).min(as_leaf);
            let two = best(2);
            let two = if two.0 < one { two } else { (one, 0) };
            let three = best(3);
            let three = if three.0 < two.0 { three } else { (two.0, 0) };
            Plan { cost: [one, two.0, three.0], left: [two.1, three.1, four.1], leaf: as_leaf <= one, n }
        };
    }
    p
}
fn subtrees(t: &Bvh2, p: &[Plan], i: u32, mut k: usize, out: &mut Vec<u32>) {
    while k > 1 && p[i as usize].left[k - 2] == 0 {
        k -= 1;
    }
    if k == 1 {
        return out.push(i);
    }
    let (l, c) = (p[i as usize].left[k - 2] as usize, t.nodes[i as usize].first);
    subtrees(t, p, c, l, out);
    subtrees(t, p, c + 1, k - l, out);
}
fn members(t: &Bvh2, i: u32, out: &mut Vec<u32>) {
    let n = &t.nodes[i as usize];
    if n.is_leaf() {
        out.extend(&t.prims[n.first as usize..(n.first + n.count) as usize]);
    } else {
        members(t, n.first, out);
        members(t, n.first + 1, out);
    }
}
/// Four-wide tree over the boxes of `refs` (whole numbers in grid units), first cell = `base`. `write` appends the content of one leaf to the sheet and returns
/// the kind of reference that leads there. Returns the reference to the root.
pub fn emit(refs: &mut [PrimRef], base: u32, leaf_max: u32, cfg: &Settings, out: &mut Sheet, mut write: impl FnMut(&[u32], &mut Sheet) -> u32) -> u32 {
    if refs.is_empty() {
        return 0;
    }
    let mut t = Bvh2::build(refs, BuildCfg { leaf_max: 1, lanes: 1, node_cost: 0.0 });
    crate::optimize::reinsert(&mut t, cfg.passes);
    let p = plan(&t, leaf_max, cfg.node_cost);
    let start = out.cells.len();
    let whole = |v: [f32; 3]| v.map(|x| x as u32);
    let (mut kids, mut prims) = (vec![], vec![]);
    if p[0].leaf {
        members(&t, 0, &mut prims);
        return reference(write(&prims, out), base);
    }
    let size = 1 + cfg.wide as usize; // cells of a node
    let room = |out: &mut Sheet| for w in if cfg.wide { &WIDE[..] } else { &[INNER] } {
        out.push([0; 8], [0; 8], *w);
    };
    let mut todo = vec![(0u32, start)];
    room(out);
    let mut order = vec![]; // inner nodes: cell, number of children, their cells
    while let Some((i, cell)) = todo.pop() {
        kids.clear();
        let (l, c) = (p[i as usize].left[2] as usize, t.nodes[i as usize].first);
        subtrees(&t, &p, c, l, &mut kids);
        subtrees(&t, &p, c + 1, 4 - l, &mut kids);
        kids.sort_by_key(|&k| p[k as usize].leaf); // inner nodes first: all of the same size
        let block = out.cells.len();
        let mut enc: Vec<Child> = Vec::with_capacity(4);
        for &k in &kids {
            if !p[k as usize].leaf {
                room(out);
            }
        }
        for (j, &k) in kids.iter().enumerate() {
            let b = Box16 { lo: whole(t.nodes[k as usize].lo), hi: whole(t.nodes[k as usize].hi) };
            if p[k as usize].leaf {
                prims.clear();
                members(&t, k, &mut prims);
                prims.sort_unstable();
                prims.dedup(); // both halves of a cut pair can end up here
                let at = out.cells.len();
                enc.push((write(&prims, out), (at - block) as u32, b));
            } else {
                todo.push((k, block + j * size));
                enc.push((NODE, (j * size) as u32, b));
            }
        }
        let first = base + (block - start) as u32;
        if cfg.wide {
            out.cells[cell..cell + 2].copy_from_slice(&encode_wide(first, &enc));
        } else {
            out.cells[cell] = encode_node(first, &enc);
        }
        order.push((cell, kids.len() as u32, block, kids.iter().filter(|&&k| !p[k as usize].leaf).count()));
    }
    let mut need = vec![0u32; out.cells.len() - start];
    for &(cell, n, block, inner) in order.iter().rev() {
        need[cell - start] = n - 1 + (0..inner).map(|j| need[block + j * size - start]).max().unwrap_or(0);
    }
    out.stack = out.stack.max(need[0]);
    reference(NODE, base)
}
impl Sheet {
    pub fn push(&mut self, cell: Cell, attr: Cell, src: [u32; 2]) {
        self.cells.push(cell);
        self.attr.push(attr);
        self.src.push(src);
    }
}

/// `grid`: a given one (the world's, for static geometry; what lies outside is dropped) or the one that fits the mesh
pub fn build(m: &Mesh, flags: &[u8], grid: Option<Grid>, cfg: &Settings) -> Blas {
    let bounds = m.bounds();
    if bounds.is_empty() {
        return Blas::default();
    }
    let g = grid.unwrap_or_else(|| Grid::fit(bounds));
    let list = pairs(m, &g, flags);
    let mut refs = boxes(&list, cfg.split);
    let mut sheet = Sheet::default();
    let root = emit(&mut refs, 0, LEAF_MAX, cfg, &mut sheet, |ids, out| {
        for &i in ids {
            let p = &list[i as usize];
            let at = p.at.map(|v| v as usize);
            let attr = encode_attr(at.map(|v| m.tint[v]), at.map(|v| m.uv[v]), m.office[at[0]] as u32, p.meta & meta::UNIT_UV != 0);
            out.push(encode_pair(&p.v, p.meta), attr, p.tri);
        }
        ids.len() as u32
    });
    let b = Aabb::new(bounds.lo.max(g.bounds().lo), bounds.hi.min(g.bounds().hi));
    Blas { sheet, root, grid: Some(g), bounds: b, triangles: list.iter().map(|p| 1 + (p.tri[1] != NONE) as u32).sum() }
}
