//! Triangles, hierarchies and instances of a scene in the layout of the shaders (`src/gpu/phone/wgsl/scene.wgsl.js`), made piece by piece: what is finished can go to the graphics card
//! at once and leave the memory of the page.
//!
//! Every piece has a grid of its own, 2^21 steps along its longest side, and its rays are followed in units of that grid (the matrices of the instances contain it): a corner is
//! 8 bytes, and equal corners stay equal. The triangles of a node lie together: `Node8::prim` is the place of the first one, their corners (each only once) lie in front of it.
use crate::wide::{node_group, Cfg, Node8, Wide8};
use rt_core::bvh::build::presplit;
use rt_core::bvh::{BuildCfg, Bvh2, PrimRef};
use rt_core::glass::Glass;
use rt_core::material::{flag, Material, MaterialTable};
use rt_core::math::*;
use rt_core::scene::{BuildOptions, Instance, Mesh, Scene, SceneBuilder, CLOSED, OFFICE_BITS};
use std::rc::Rc;

/// Triangle of a leaf, 8 bytes. First word: three corners (7 bits each, counted backwards from `Node8::prim` - 1), flags, upper bits of the material; second: record, lower bits of the material
pub type Tri = [u32; 2];
/// a hit must be looked at: cut-out or see-through glass
pub const FILTER: u32 = 1 << 21;
pub const CUT: u32 = 1 << 22;
/// belongs to a closed glass box, see `rt_core::scene::CLOSED`
pub const BOX: u32 = 1 << 23;
pub const LAMP: u32 = 1 << 28;
pub const RECORD_BITS: u32 = 24;
/// What a hit needs besides the corners, 32 bytes: three normals (2 x 13 bits, octahedral) with the office (12 bits), exponent of the uv edges (5) and `FLAT` in their upper bits; tint or pane; uv of the
/// first corner; the two uv edges from there. The second normal of a lamp is its number inside its mesh
pub type Record = [u32; 8];
/// all three normals are those of the plane
pub const FLAT: u32 = 1 << 31;

/// Extra references for clipping long triangles, as a fraction of the triangle count
const SPLIT: f32 = 0.25;
const LEAF: BuildCfg = BuildCfg { leaf_max: 3, lanes: 1, node_cost: 0.6 };
const PLAN: Cfg = Cfg { leaf_max: 3, prim_cost: 0.35 };
/// last place of a grid
const TOP: f64 = 2097150.0;
/// triangles of small and single meshes that share one hierarchy
const GROUP: usize = 65536;
/// a mesh with more copies than one gets a hierarchy of its own unless it has no more triangles than this
const TINY: usize = 12;
/// surface (m²) from which on a node is kept for the upper hierarchy, which enters large pieces at inner nodes
const LARGE: f32 = 4.0;

/// What kinds of surfaces there are, by material
#[derive(Clone, Copy, Default, Debug)]
pub struct Kind {
    /// no ray ever meets it (lamps of a cut-away ceiling go on shining)
    pub hidden: bool,
    /// opacity decides about hits
    pub cut: bool,
    /// glass without a panel behind it
    pub clear: bool,
    pub glass: bool,
    pub lamp: bool,
}

impl Kind {
    /// The texture set "hidden" is for what cannot be seen but shines
    pub fn of(m: &Material) -> Kind {
        Kind { hidden: m.set.as_deref() == Some("hidden"), cut: m.alpha_test != 0.0, clear: m.glass.is_some_and(|g| !g.is_opaque()), glass: m.glass.is_some(), lamp: m.is_emissive() }
    }
}

/// Lamp triangle in the axes of its mesh, metres
#[derive(Clone, Copy, Debug)]
pub struct LampTri {
    pub p: [Vec3; 3],
    pub mat: u16,
    pub office: u16,
}
/// Glass of one direction that belongs to a façade
#[derive(Clone, Copy, Debug)]
pub struct Wall {
    /// sum of the normals times the area
    pub normal: Vec3,
    pub area: f32,
    pub glass: Glass,
}
impl Wall {
    fn add(list: &mut Vec<Wall>, w: Wall) {
        let a = w.normal.length();
        if let Some(q) = list.iter_mut().find(|q| q.glass.r_front == w.glass.r_front && q.normal.normalize().dot(w.normal) > 0.99996 * a) {
            q.normal += w.normal;
            q.area += w.area;
        } else if list.len() < 256 {
            list.push(w);
        }
    }
}

/// A finished piece: what the upper hierarchy and the lamps need of it
struct Low {
    root: u32,
    /// in its grid; empty = nothing a ray could meet
    bounds: Aabb,
    depth: u32,
    lo: Vec3,
    step: f32,
    tris: u32,
    /// its part of `Geometry::lamps`
    lamps: [u32; 2],
    walls: Vec<Wall>,
}

pub struct Geometry {
    /// finished and not taken yet
    pub nodes: Vec<Node8>,
    pub tris: Vec<Tri>,
    pub records: Vec<Record>,
    /// how much has been taken before: nodes, triangles, records
    pub taken: [u32; 3],
    /// four vec4 per entry of the upper hierarchy: world -> grid (rows), start (index, bits), instance
    pub entries: Vec<[f32; 16]>,
    /// seven vec4 per instance: world -> grid, grid -> world (rows), flags | office | first lamp | scale
    pub insts: Vec<[f32; 28]>,
    pub panes: Vec<[f32; 4]>,
    pub lamps: Vec<LampTri>,
    /// first node of the upper hierarchy
    pub root: u32,
    /// deepest stack a ray can need
    pub depth: u32,
    pub bounds: Aabb,
    pub copies: Vec<Instance>,
    /// longest edge of a lamp's triangles, metres (rt-core/src/scene.rs, `emitter_edge`)
    pub edge: f32,
    /// large glass façades: mirrors for the sun
    pub mirrors: Vec<Wall>,
    kinds: Rc<Vec<Kind>>,
    low: Vec<Low>,
    large: std::collections::HashMap<u32, Node8>,
    group: SceneBuilder,
    waiting: usize,
}
impl Default for Geometry {
    fn default() -> Self {
        Geometry { nodes: vec![], tris: vec![], records: vec![], taken: [0; 3], entries: vec![], insts: vec![], panes: vec![], lamps: vec![], root: 0, depth: 0, bounds: Aabb::EMPTY, copies: vec![], edge: 1.5, mirrors: vec![], kinds: Rc::default(), low: vec![], large: Default::default(), group: SceneBuilder::default(), waiting: 0 }
    }
}

fn rows(m: &glam::DAffine3) -> [f32; 12] {
    let (x, y, z, t) = (m.matrix3.x_axis, m.matrix3.y_axis, m.matrix3.z_axis, m.translation);
    [x.x, y.x, z.x, t.x, x.y, y.y, z.y, t.y, x.z, y.z, z.z, t.z].map(|v| v as f32)
}
fn wide_affine(m: &Affine3A) -> glam::DAffine3 {
    let c = |v: Vec3A| glam::DVec3::new(v.x as f64, v.y as f64, v.z as f64);
    glam::DAffine3 { matrix3: glam::DMat3::from_cols(c(m.matrix3.x_axis), c(m.matrix3.y_axis), c(m.matrix3.z_axis)), translation: c(m.translation) }
}

fn corner_bytes(p: Vec3) -> Tri {
    let q = p.to_array().map(|v| v as u32);
    [q[0] | q[1] << 21, q[1] >> 11 | q[2] << 10]
}
/// octahedral normal of 2 x 16 bits -> 2 x 13 bits
fn normal26(e: u32) -> u32 {
    let q = |v: i16| ((v as f32 * (4095.0 / 32767.0)).round() as i32 & 0x1fff) as u32;
    q(e as i16) | q((e >> 16) as i16) << 13
}
/// One colour for the whole triangle exactly; otherwise one hue (5 : 6 : 5 bits, square roots) and three brightnesses
fn tint32(c: [[u8; 4]; 3]) -> u32 {
    let v = c.map(|c| vec3(c[0] as f32, c[1] as f32, c[2] as f32) / 255.0);
    if v[0] == v[1] && v[1] == v[2] {
        return c[0][0] as u32 | (c[0][1] as u32) << 8 | (c[0][2] as u32) << 16;
    }
    // the hue of all three together, as bright as the brightest
    let sum = v[0] + v[1] + v[2];
    let top = (0..3).map(|k| v[k].dot(sum) / sum.dot(sum)).fold(0.0, f32::max);
    let b = (sum * top).clamp(Vec3::ZERO, Vec3::ONE);
    let q = [(b.x.sqrt() * 31.0).round() as u32, (b.y.sqrt() * 63.0).round() as u32, (b.z.sqrt() * 31.0).round() as u32];
    let back = vec3(sq(q[0] as f32 / 31.0), sq(q[1] as f32 / 63.0), sq(q[2] as f32 / 31.0));
    let k = v.map(|c| (c.dot(back) / back.dot(back).max(1e-9) * 31.0).round().clamp(0.0, 31.0) as u32);
    1 << 31 | q[0] | q[1] << 5 | q[2] << 11 | k[0] << 16 | k[1] << 21 | k[2] << 26
}

impl Geometry {
    /// `builder`: holds the materials; others may follow at any time
    pub fn new(builder: SceneBuilder, edge: f32) -> Geometry {
        Geometry { group: builder, edge, ..Default::default() }
    }
    pub fn materials(&self) -> &[Material] {
        &self.group.materials.list
    }
    pub fn table(&mut self) -> &mut MaterialTable {
        &mut self.group.materials
    }
    /// One mesh with all its copies. Small and single ones wait until there are enough for a common hierarchy
    pub fn add(&mut self, m: Mesh, copies: &[Instance]) {
        let paint = m.mat.iter().any(|&x| self.materials()[(x & !CLOSED) as usize].flags & flag::CAR_PAINT != 0);
        let n = m.tris.len() * copies.len();
        if n == 0 {
            return;
        }
        let (known, list) = (self.kinds.len(), &self.group.materials.list);
        if list.len() > known {
            assert!(list.len() <= 4096, "too many materials");
            Rc::make_mut(&mut self.kinds).extend(list[known..].iter().map(Kind::of));
        }
        if !paint && (copies.len() == 1 || m.tris.len() <= TINY && n <= 4096) {
            let k = self.group.add_mesh(m);
            copies.iter().for_each(|i| { self.group.push(Instance { mesh: k, ..*i }); });
            self.waiting += n;
            if self.waiting >= GROUP {
                self.close();
            }
            return;
        }
        // the group waits, the materials do not
        let mut b = SceneBuilder::new(std::mem::take(&mut self.group.materials));
        let k = b.add_mesh(m);
        copies.iter().for_each(|i| { b.push(Instance { mesh: k, ..*i }); });
        self.group.materials = self.finish(b, false);
    }
    /// Builds what has been waiting
    pub fn close(&mut self) {
        if self.waiting > 0 {
            self.waiting = 0;
            let b = std::mem::take(&mut self.group);
            self.group.materials = self.finish(b, true);
        }
    }
    fn finish(&mut self, b: SceneBuilder, merge: bool) -> MaterialTable {
        let Scene { materials, meshes, insts, .. } = b.build(BuildOptions { merge, accel: false, emitter_edge: self.edge, ..Default::default() });
        let first = self.low.len() as u32;
        for m in meshes {
            self.mesh(m, &materials.list);
        }
        self.copies.extend(insts.iter().map(|i| Instance { mesh: i.mesh + first, ..*i }));
        materials
    }

    /// Appends one piece
    fn mesh(&mut self, mut m: Mesh, list: &[Material]) {
        let kinds = self.kinds.clone();
        let kind = |m: &Mesh, i: u32| kinds[(m.mat[i as usize] & !CLOSED) as usize];
        let count = m.tris.len() as u32;
        let first = self.lamps.len() as u32;
        let mut walls = vec![];
        let mut numbers = vec![]; // of the lamps, empty if there are none
        for i in 0..count {
            let k = kind(&m, i);
            if k.lamp {
                if numbers.is_empty() {
                    numbers = vec![0u32; count as usize];
                }
                numbers[i as usize] = self.lamps.len() as u32 - first + 1;
                self.lamps.push(LampTri { p: m.tri(i), mat: m.mat[i as usize] & !CLOSED, office: (m.verts[m.tris[i as usize][0] as usize].ext & ((1 << OFFICE_BITS) - 1)) as u16 });
            }
            if let Some(glass) = list[(m.mat[i as usize] & !CLOSED) as usize].glass.filter(|g| g.bow != 0.0) {
                let [a, b, c] = m.tri(i);
                let n = (b - a).cross(c - a) * 0.5;
                if n.length() >= 0.05 {
                    Wall::add(&mut walls, Wall { normal: n, area: n.length(), glass });
                }
            }
        }
        // onto the grid
        let b = m.bounds();
        let ext = (b.extent().max_element() as f64).max(1e-3);
        let step = 2f64.powi((ext / TOP).log2().ceil() as i32);
        let lo = b.lo.to_array().map(|v| (v as f64 / step).floor() * step);
        m.verts.iter_mut().for_each(|v| v.pos = std::array::from_fn(|a| ((v.pos[a] as f64 - lo[a]) / step).round().clamp(0.0, TOP + 1.0) as f32));
        let mut low = Low { root: 0, bounds: Aabb::EMPTY, depth: 0, lo: Vec3::from(lo.map(|v| v as f32)), step: step as f32, tris: count, lamps: [first, self.lamps.len() as u32], walls };
        let mut refs = Vec::with_capacity(m.tris.len() + (m.tris.len() as f32 * SPLIT) as usize);
        for i in (0..count).filter(|&i| !kind(&m, i).hidden) {
            let [a, b, c] = m.tri(i);
            if a.is_finite() && b.is_finite() && c.is_finite() && !(a == b || b == c || c == a) {
                refs.push(PrimRef::new(Aabb::new(a.min(b).min(c), a.max(b).max(c)), i));
            }
        }
        if refs.is_empty() {
            self.low.push(low);
            return;
        }
        // glass must not be met twice: its transmittance would count double
        presplit(&mut refs, |i| m.tri(i), |i| { let k = kind(&m, i); !(k.cut || k.clear) }, SPLIT);
        let b2 = Bvh2::build(&mut refs, LEAF);
        drop(refs);
        let mut w = Wide8::collapse(&b2, PLAN);
        drop(b2);
        let pane0 = self.panes.len() as u32;
        self.panes.extend(m.panes.iter().map(|p| [p.w, p.h, p.rnd, p.kind as f32]));
        assert!(self.panes.len() < 1 << 24, "too many panes");
        // triangles of every node with their corners, records in the order in which they are first needed
        let (nodes0, tris0, records0) = (self.taken[0] + self.nodes.len() as u32, self.taken[1], self.taken[2]);
        let mut record = vec![u32::MAX; count as usize];
        let (mut corners, mut leaf): (Vec<Vec3>, Vec<Tri>) = (vec![], vec![]);
        for n in &mut w.nodes {
            n.child += nodes0;
            let size = n.leaf_size();
            if size == 0 {
                n.prim = 0;
                continue;
            }
            corners.clear();
            leaf.clear();
            for &i in &w.prims[n.prim as usize..(n.prim + size) as usize] {
                let at = m.tri(i).map(|p| corners.iter().position(|q| *q == p).unwrap_or_else(|| { corners.push(p); corners.len() - 1 }) as u32);
                let (k, mat) = (kind(&m, i), m.mat[i as usize]);
                let r = &mut record[i as usize];
                if *r == u32::MAX {
                    *r = records0 + self.records.len() as u32;
                    self.records.push(describe(&m, i, k, pane0, numbers.get(i as usize).copied().unwrap_or(0)));
                }
                let (id, flags) = ((mat & !CLOSED) as u32, if k.cut { FILTER | CUT } else if k.clear { FILTER } else { 0 } | if mat & CLOSED != 0 { BOX } else { 0 } | if k.lamp { LAMP } else { 0 });
                leaf.push([at[0] | at[1] << 7 | at[2] << 14 | flags | (id >> 8) << 24, *r | (id & 255) << RECORD_BITS]);
            }
            assert!(corners.len() <= 128);
            self.tris.extend(corners.iter().rev().map(|p| corner_bytes(*p)));
            n.prim = tris0 + self.tris.len() as u32;
            self.tris.extend_from_slice(&leaf);
        }
        assert!(records0 as usize + self.records.len() < 1 << RECORD_BITS && (tris0 as usize + self.tris.len()) < 1 << 27, "too many triangles");
        (low.root, low.bounds, low.depth) = (nodes0, w.bounds, w.depth);
        let area = LARGE / sq(low.step);
        for (i, n) in w.nodes.iter().enumerate() {
            if n.bounds().area() >= area {
                self.large.insert(nodes0 + i as u32, *n);
            }
        }
        self.nodes.append(&mut w.nodes);
        self.low.push(low);
    }

    /// Upper hierarchy over everything there is. Large pieces are entered at several inner nodes, so that overlapping ones do not all have to be started at their roots.
    pub fn upper(&mut self) {
        self.close();
        struct Entry {
            b: Aabb,
            inst: u32,
            group: [u32; 2],
        }
        let mut open: Vec<Entry> = vec![];
        let mut slots = 0u32;
        let mut deepest = 0;
        let mut out = vec![];
        let mut walls = vec![];
        for (i, inst) in self.copies.iter().enumerate() {
            let low = &self.low[inst.mesh as usize];
            let axes = inst.xf.matrix3;
            let m = wide_affine(&inst.xf) * glam::DAffine3::from_scale_rotation_translation(glam::DVec3::splat(low.step as f64), glam::DQuat::IDENTITY, glam::DVec3::new(low.lo.x as f64, low.lo.y as f64, low.lo.z as f64));
            let scale = axes.x_axis.length().max(axes.y_axis.length()).max(axes.z_axis.length()) * low.step;
            let mirrored = axes.determinant() < 0.0;
            let mut r = [0f32; 28];
            r[..12].copy_from_slice(&rows(&m.inverse()));
            r[12..24].copy_from_slice(&rows(&m));
            r[24] = f32::from_bits((mirrored as u32) << 1);
            r[25] = f32::from_bits(inst.office as u32 | (inst.variant as u32) << 16);
            r[26] = f32::from_bits(slots);
            r[27] = scale;
            self.insts.push(r);
            slots += low.lamps[1] - low.lamps[0];
            for w in &low.walls {
                let n = Mat3::from(axes).inverse().transpose() * w.normal;
                Wall::add(&mut walls, Wall { normal: n.normalize_or_zero() * w.area * if mirrored { -1.0 } else { 1.0 }, ..*w });
            }
            if !low.bounds.is_empty() {
                deepest = deepest.max(low.depth);
                let grid = Affine3A { matrix3: axes * low.step, translation: Vec3A::from(inst.xf.transform_point3(low.lo)) };
                open.push(Entry { b: low.bounds.transformed(&grid), inst: i as u32, group: node_group(low.root) });
                out.push(grid);
            } else {
                out.push(Affine3A::IDENTITY);
            }
        }
        let total: f32 = walls.iter().map(|q| q.area).sum();
        walls.retain(|q| q.area > 0.03 * total && q.area > 20.0);
        walls.sort_by(|a, b| b.area.total_cmp(&a.area));
        walls.truncate(8);
        walls.iter_mut().for_each(|q| q.normal = q.normal.normalize());
        self.mirrors = walls;
        let all = open.iter().fold(Aabb::EMPTY, |a, e| a.union(e.b));
        self.bounds = all;
        let budget = (open.len() * 2).max(open.len() + 512);
        let limit = all.area() * 1e-3;
        let mut heap: std::collections::BinaryHeap<(u32, usize)> = open.iter().enumerate().map(|(i, e)| (e.b.area().to_bits(), i)).collect();
        while open.len() + 8 <= budget {
            let Some((a, i)) = heap.pop() else { break };
            if f32::from_bits(a) <= limit {
                break;
            }
            let (inst, group) = (open[i].inst, open[i].group);
            if group[1] < 1 << 24 {
                continue; // triangles cannot be opened
            }
            let Some(node) = self.large.get(&group[0]).copied() else { continue };
            let mut first = true;
            for c in 0..8 {
                let Some(group) = node.child_group(c) else { continue };
                let e = Entry { b: node.child_box(c).transformed(&out[inst as usize]), inst, group };
                let area = e.b.area().to_bits();
                let at = if first { open[i] = e; i } else { open.push(e); open.len() - 1 };
                first = false;
                heap.push((area, at));
            }
        }
        self.large = Default::default();
        self.root = self.taken[0] + self.nodes.len() as u32;
        if open.is_empty() {
            self.nodes.push(Node8::default());
            return;
        }
        let mut refs: Vec<PrimRef> = open.iter().enumerate().map(|(i, e)| PrimRef::new(e.b, i as u32)).collect();
        let b2 = Bvh2::build(&mut refs, BuildCfg { leaf_max: 1, lanes: 1, node_cost: 0.5 });
        // entering an instance costs about as much as two nodes
        let w = Wide8::collapse(&b2, Cfg { leaf_max: 1, prim_cost: 2.0 });
        self.depth = w.depth + deepest;
        self.nodes.extend(w.nodes.iter().map(|n| Node8 { child: n.child + self.root, ..*n }));
        self.entries = w.prims.iter().map(|&i| {
            let e = &open[i as usize];
            let mut r = [0f32; 16];
            r[..12].copy_from_slice(&self.insts[e.inst as usize][..12]);
            r[12] = f32::from_bits(e.group[0]);
            r[13] = f32::from_bits(e.group[1]);
            r[14] = f32::from_bits(e.inst);
            r
        }).collect();
    }
    /// Lamp triangles of an instance and how it stands
    pub fn lamps_of(&self, i: usize) -> (&[LampTri], &Instance) {
        let c = &self.copies[i];
        let [a, b] = self.low[c.mesh as usize].lamps;
        (&self.lamps[a as usize..b as usize], c)
    }
    pub fn pieces(&self) -> usize {
        self.low.len()
    }
    /// all triangles, every copy counted
    pub fn total(&self) -> usize {
        self.copies.iter().map(|c| self.low[c.mesh as usize].tris as usize).sum()
    }
    /// What is finished has reached the graphics card
    pub fn take(&mut self) {
        self.taken = [self.taken[0] + self.nodes.len() as u32, self.taken[1] + self.tris.len() as u32, self.taken[2] + self.records.len() as u32];
        (self.nodes, self.tris, self.records) = Default::default();
    }
}

/// The record of a triangle; corners already on the grid
fn describe(m: &Mesh, i: u32, k: Kind, pane0: u32, lamp: u32) -> Record {
    let q = m.tris[i as usize].map(|v| &m.verts[v as usize]);
    let [a, b, c] = m.tri(i);
    let g = (b - a).cross(c - a).normalize_or_zero();
    let flat = q.iter().all(|v| oct_decode(v.normal).cross(g).length_squared() < 1e-6);
    let mut n = q.map(|v| normal26(v.normal));
    if k.lamp {
        n[1] = lamp;
        n[2] = n[0];
    }
    let ext = q[0].ext;
    let office = ext & ((1 << OFFICE_BITS) - 1);
    let last = if k.glass { match ext >> OFFICE_BITS { 0 => 0, p => p + pane0 } } else { tint32(q.map(|v| v.color)) };
    let d = [q[1].uv[0] - q[0].uv[0], q[1].uv[1] - q[0].uv[1], q[2].uv[0] - q[0].uv[0], q[2].uv[1] - q[0].uv[1]];
    let big = d.iter().fold(0f32, |x, v| x.max(v.abs()));
    // edges = whole numbers times 2^(e - 24)
    let e = ((big / 32767.0).max(1e-20).log2().ceil() as i32 + 24).clamp(0, 31);
    let s = 2f32.powi(24 - e);
    let i16_ = |v: f32| ((v * s).round().clamp(-32767.0, 32767.0) as i32 & 0xffff) as u32;
    [n[0] | (office & 63) << 26, n[1] | (office >> 6) << 26, n[2] | (e as u32) << 26 | if flat { FLAT } else { 0 }, last, q[0].uv[0].to_bits(), q[0].uv[1].to_bits(), i16_(d[0]) | i16_(d[1]) << 16, i16_(d[2]) | i16_(d[3]) << 16]
}
