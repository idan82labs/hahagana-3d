//! Triangles, hierarchies and instances of a scene in the layout of the shaders (`src/gpu/wgsl/scene.wgsl.js`).
use crate::wide::{node_group, Cfg, Node8, Wide8};
use rt_core::bvh::build::presplit;
use rt_core::bvh::{BuildCfg, Bvh2, PrimRef};
use rt_core::math::*;
use rt_core::scene::{Mesh, Scene, CLOSED, OFFICE_BITS};

/// Bits above the primitive index in the first corner's fourth word
pub const PRIM_BITS: u32 = 24;
/// a hit must be looked at: cut-out or see-through glass
pub const FILTER: u32 = 1 << 31;
pub const GLASS: u32 = 1 << 30;
pub const CUT: u32 = 1 << 29;

/// Extra references for clipping long triangles, as a fraction of the triangle count
const SPLIT: f32 = 0.25;
const LEAF: BuildCfg = BuildCfg { leaf_max: 3, lanes: 1, node_cost: 0.6 };
const PLAN: Cfg = Cfg { leaf_max: 3, prim_cost: 0.35 };

/// Triangle of a leaf: three corners; in the free words primitive | flags, material | closed, number of the lamp inside its mesh (0 = none)
pub type Tri = [u32; 12];
/// What a hit needs besides the corners: normals, material, office, uv, colours, pane, light map uv
pub type Prim = [u32; 16];

#[derive(Default)]
pub struct Geometry {
    pub nodes: Vec<Node8>,
    pub tris: Vec<Tri>,
    pub prims: Vec<Prim>,
    /// four vec4 per entry of the upper hierarchy: world -> object (rows), start (index, bits), instance
    pub entries: Vec<[f32; 16]>,
    /// seven vec4 per instance: world -> object, object -> world (rows), flags | office | first lamp | scale
    pub insts: Vec<[f32; 28]>,
    pub panes: Vec<[f32; 4]>,
    /// first node of the upper hierarchy
    pub root: u32,
    /// deepest stack a ray can need
    pub depth: u32,
    pub bounds: Aabb,
}

fn rows(m: &Affine3A) -> [f32; 12] {
    let (x, y, z, t) = (m.matrix3.x_axis, m.matrix3.y_axis, m.matrix3.z_axis, m.translation);
    [x.x, y.x, z.x, t.x, x.y, y.y, z.y, t.y, x.z, y.z, z.z, t.z]
}
fn unorm(uv: [f32; 2]) -> u32 {
    let q = |x: f32| (x.clamp(0.0, 1.0) * 65535.0).round() as u32;
    q(uv[0]) | q(uv[1]) << 16
}
/// Mark of corners without a place in the light map
const NO_CHART: u32 = u32::MAX;

/// `cut(material)`: opacity decides about hits, `see_through(material)`: glass without a panel behind it, `lamp(material)`, `hidden(material)`: no ray ever meets it (lamps
/// of a cut-away ceiling go on shining)
pub struct Kinds<'a> {
    pub hidden: &'a dyn Fn(usize) -> bool,
    pub cut: &'a dyn Fn(usize) -> bool,
    pub see_through: &'a dyn Fn(usize) -> bool,
    pub lamp: &'a dyn Fn(usize) -> bool,
}

impl Geometry {
    pub fn new(s: &Scene, k: &Kinds) -> Geometry {
        let mut g = Geometry::default();
        let total: usize = s.meshes.iter().map(|m| m.tris.len()).sum();
        assert!(total < 1 << PRIM_BITS, "too many triangles");
        g.prims.reserve_exact(total);
        g.tris.reserve(total + (total as f32 * SPLIT) as usize);
        let mut low = vec![];
        for m in &s.meshes {
            low.push(g.mesh(m, k));
        }
        g.tris.shrink_to_fit();
        g.upper(s, &low);
        g
    }

    /// Appends one mesh; returns its root node, bounds and depth
    fn mesh(&mut self, m: &Mesh, k: &Kinds) -> Option<(u32, Aabb, u32)> {
        let first = self.prims.len() as u32;
        let pane0 = self.panes.len() as u32;
        self.panes.extend(m.panes.iter().map(|p| [p.w, p.h, p.rnd, p.kind as f32]));
        let mat = |i: u32| (m.mat[i as usize] & !CLOSED) as usize;
        for (i, t) in m.tris.iter().enumerate() {
            let q = t.map(|v| &m.verts[v as usize]);
            let ext = q[0].ext;
            // 0 = no pane; 24 bits, eight in the free byte of each colour
            let pane = match ext >> OFFICE_BITS { 0 => 0, p => p + pane0 };
            assert!(pane < 1 << 24, "too many panes");
            let col = |c: usize| { let c4 = q[c].color; c4[0] as u32 | (c4[1] as u32) << 8 | (c4[2] as u32) << 16 | (pane >> (8 * c) & 255) << 24 };
            let mut lm = t.map(|v| m.uv1.get(v as usize).map_or(NO_CHART, |&uv| if uv[0] >= 0.9999 { NO_CHART } else { unorm(uv) }));
            if lm.contains(&NO_CHART) {
                lm = [NO_CHART; 3];
            }
            let uv = |c: usize, a: usize| q[c].uv[a].to_bits();
            self.prims.push([q[0].normal, q[1].normal, q[2].normal, m.mat[i] as u32 | (ext & ((1 << OFFICE_BITS) - 1)) << 16, uv(0, 0), uv(0, 1), uv(1, 0), uv(1, 1), uv(2, 0), uv(2, 1), col(0), col(1), col(2), lm[0], lm[1], lm[2]]);
        }
        let filtered = |i: u32| (k.cut)(mat(i)) || (k.see_through)(mat(i));
        let mut refs = Vec::with_capacity(m.tris.len() + (m.tris.len() as f32 * SPLIT) as usize);
        for i in (0..m.tris.len() as u32).filter(|&i| !(k.hidden)(mat(i))) {
            let [a, b, c] = m.tri(i);
            let bb = Aabb::new(a.min(b).min(c), a.max(b).max(c));
            if bb.lo.is_finite() && bb.hi.is_finite() && !(a == b || b == c || c == a) {
                refs.push(PrimRef::new(bb, i));
            }
        }
        if refs.is_empty() {
            return None;
        }
        // glass must not be met twice: its transmittance would count double
        presplit(&mut refs, |i| m.tri(i), |i| !filtered(i), SPLIT);
        let b2 = Bvh2::build(&mut refs, LEAF);
        drop(refs);
        let w = Wide8::collapse(&b2, PLAN);
        drop(b2);
        let lamps: Vec<u32> = {
            let mut n = 0;
            m.mat.iter().map(|&x| if (k.lamp)((x & !CLOSED) as usize) { n += 1; n } else { 0 }).collect()
        };
        let t0 = self.tris.len() as u32;
        for &i in &w.prims {
            let c = m.tri(i);
            let x = mat(i);
            let (cut, glass) = ((k.cut)(x), (k.see_through)(x));
            let flags = if cut { FILTER | CUT } else if glass { FILTER | GLASS } else { 0 };
            let f = |v: Vec3| v.to_array().map(f32::to_bits);
            let [a, b, c] = c.map(f);
            self.tris.push([a[0], a[1], a[2], (first + i) | flags, b[0], b[1], b[2], m.mat[i as usize] as u32, c[0], c[1], c[2], lamps[i as usize]]);
        }
        Some((self.append(w.nodes, t0), w.bounds, w.depth))
    }
    fn append(&mut self, nodes: Vec<Node8>, prim0: u32) -> u32 {
        let at = self.nodes.len() as u32;
        self.nodes.extend(nodes.into_iter().map(|n| Node8 { child: n.child + at, prim: n.prim + prim0, ..n }));
        at
    }

    /// Upper hierarchy. Large instances are entered at several inner nodes, so that overlapping big meshes do not all have to be started at their roots.
    fn upper(&mut self, s: &Scene, low: &[Option<(u32, Aabb, u32)>]) {
        struct Entry {
            b: Aabb,
            inst: u32,
            group: [u32; 2],
        }
        let mut open: Vec<Entry> = vec![];
        let mut slots = 0u32;
        let mut deepest = 0;
        let emitters: Vec<u32> = s.meshes.iter().map(|m| m.mat.iter().filter(|&&x| s.materials.list[(x & !CLOSED) as usize].is_emissive()).count() as u32).collect();
        for (i, inst) in s.insts.iter().enumerate() {
            let mesh = inst.mesh as usize;
            let inv = inst.xf.inverse();
            let axes = inst.xf.matrix3;
            let scale = axes.x_axis.length().max(axes.y_axis.length()).max(axes.z_axis.length());
            let flags = (inst.xf == Affine3A::IDENTITY) as u32 | ((axes.determinant() < 0.0) as u32) << 1;
            let (a, b) = (rows(&inv), rows(&inst.xf));
            let mut r = [0f32; 28];
            r[..12].copy_from_slice(&a);
            r[12..24].copy_from_slice(&b);
            r[24] = f32::from_bits(flags);
            r[25] = f32::from_bits(inst.office as u32 | (inst.variant as u32) << 16);
            r[26] = f32::from_bits(slots);
            r[27] = scale;
            self.insts.push(r);
            slots += emitters[mesh];
            if let Some((root, bounds, depth)) = low[mesh] {
                deepest = deepest.max(depth);
                open.push(Entry { b: bounds.transformed(&inst.xf), inst: i as u32, group: node_group(root) });
            }
        }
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
            let node = self.nodes[group[0] as usize];
            let xf = &s.insts[inst as usize].xf;
            let mut first = true;
            for c in 0..8 {
                let Some(group) = node.child_group(c) else { continue };
                let e = Entry { b: node.child_box(c).transformed(xf), inst, group };
                let area = e.b.area().to_bits();
                let at = if first { open[i] = e; i } else { open.push(e); open.len() - 1 };
                first = false;
                heap.push((area, at));
            }
        }
        if open.is_empty() {
            self.root = self.append(vec![Node8::default()], 0);
            return;
        }
        let mut refs: Vec<PrimRef> = open.iter().enumerate().map(|(i, e)| PrimRef::new(e.b, i as u32)).collect();
        let b2 = Bvh2::build(&mut refs, BuildCfg { leaf_max: 1, lanes: 1, node_cost: 0.5 });
        // entering an instance costs about as much as two nodes
        let w = Wide8::collapse(&b2, Cfg { leaf_max: 1, prim_cost: 2.0 });
        self.depth = w.depth + deepest;
        self.root = self.append(w.nodes, 0);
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
}
