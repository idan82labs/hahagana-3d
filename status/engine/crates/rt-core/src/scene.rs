//! Scene: meshes, instances, materials and the two-level BVH over them.
use crate::bsdf::Params;
use crate::bvh::{wide::BlasCfg, Blas, Filter, Hit, InstRef, Ray, Tlas, NON_OPAQUE};
use crate::glass::{Glass, Pane};
use crate::material::{flag, Lamps, Material, MaterialTable, CAR_PAINT};
use crate::math::*;

/// `_OFFICE` index bits inside `Vertex::ext`; the rest is 1 + index into `Mesh::panes`
pub const OFFICE_BITS: u32 = 12;
/// `Mesh::uv1` of vertices without a place in the lightmap (same mark as in the shaders: u >= 0.9999)
pub const NO_CHART: [f32; 2] = [1.0; 2];
/// Bit of `Mesh::mat`: the triangle belongs to a closed glass box (two faces per pane), not to a single sheet
pub const CLOSED: u16 = 1 << 15;

#[derive(Clone, Copy, Debug, Default, bytemuck::Pod, bytemuck::Zeroable)]
#[repr(C)]
pub struct Vertex {
    pub pos: [f32; 3],
    /// octahedral, 2 x snorm16 (`math::oct_encode`)
    pub normal: u32,
    pub uv: [f32; 2],
    /// linear tint, a = baked occlusion (ignored by the path tracer)
    pub color: [u8; 4],
    pub ext: u32,
}
impl Vertex {
    pub fn new(p: Vec3, n: Vec3, uv: Vec2) -> Vertex {
        Vertex { pos: p.into(), normal: oct_encode(n), uv: uv.into(), color: [255; 4], ext: 0 }
    }
}

/// Triangles in object space (three.js orientation, metres)
#[derive(Clone, Debug, Default)]
pub struct Mesh {
    pub name: String,
    pub verts: Vec<Vertex>,
    pub tris: Vec<[u32; 3]>,
    /// material index per triangle (bit 15: `CLOSED`)
    pub mat: Vec<u16>,
    pub panes: Vec<Pane>,
    /// lightmap coordinates, empty if the file has none; not needed for tracing
    pub uv1: Vec<[f32; 2]>,
}
impl Mesh {
    #[inline(always)]
    pub fn tri(&self, i: u32) -> [Vec3; 3] {
        self.tris[i as usize].map(|v| Vec3::from(self.verts[v as usize].pos))
    }
    pub fn bounds(&self) -> Aabb {
        let mut b = Aabb::EMPTY;
        self.verts.iter().for_each(|v| b.grow(v.pos.into()));
        b
    }
    /// Quad a, b, c, d (counter-clockwise from the front) with uv in metres; handy for tests and hand-made scenes
    pub fn quad(&mut self, mat: u16, p: [Vec3; 4]) {
        let k = self.verts.len() as u32;
        let n = (p[1] - p[0]).cross(p[2] - p[0]).normalize();
        let (w, h) = ((p[1] - p[0]).length(), (p[3] - p[0]).length());
        for (q, uv) in p.iter().zip([vec2(0.0, 0.0), vec2(w, 0.0), vec2(w, h), vec2(0.0, h)]) {
            self.verts.push(Vertex::new(*q, n, uv));
        }
        self.tris.extend([[k, k + 1, k + 2], [k, k + 2, k + 3]]);
        self.mat.extend([mat; 2]);
    }
    /// Flat-shaded copy of a triangle soup
    pub fn soup(mat: u16, s: &crate::testscene::Soup) -> Mesh {
        let mut m = Mesh::default();
        for i in 0..s.i.len() as u32 {
            let t = s.tri(i);
            let n = (t[1] - t[0]).cross(t[2] - t[0]).normalize_or(Vec3::Y);
            let k = m.verts.len() as u32;
            m.verts.extend(t.map(|p| Vertex::new(p, n, vec2(p.x, p.y))));
            m.tris.push([k, k + 1, k + 2]);
            m.mat.push(mat);
        }
        m
    }
    /// Append a transformed copy (positions, normals; mirrored transforms keep outward winding)
    pub fn append(&mut self, o: &Mesh, m: &Affine3A, office: u16) {
        let (kv, kp) = (self.verts.len() as u32, self.panes.len() as u32);
        let id = *m == Affine3A::IDENTITY;
        let nm = Mat3::from(m.matrix3).inverse().transpose();
        self.verts.extend(o.verts.iter().map(|v| {
            let mut v = *v;
            if !id {
                v.pos = m.transform_point3(v.pos.into()).into();
                v.normal = oct_encode((nm * oct_decode(v.normal)).normalize_or(Vec3::Y));
            }
            if v.ext >> OFFICE_BITS != 0 {
                v.ext += kp << OFFICE_BITS;
            }
            if office != 0 {
                v.ext = v.ext >> OFFICE_BITS << OFFICE_BITS | office as u32;
            }
            v
        }));
        let flip = m.matrix3.determinant() < 0.0;
        self.tris.extend(o.tris.iter().map(|t| if flip { [t[0] + kv, t[2] + kv, t[1] + kv] } else { t.map(|i| i + kv) }));
        self.mat.extend_from_slice(&o.mat);
        self.panes.extend_from_slice(&o.panes);
        if !o.uv1.is_empty() || !self.uv1.is_empty() {
            self.uv1.resize(kv as usize, NO_CHART);
            self.uv1.extend_from_slice(&o.uv1);
            self.uv1.resize(self.verts.len(), NO_CHART);
        }
    }
    fn split_emitters(&mut self, mats: &MaterialTable, max: f32) {
        let mut i = 0;
        while max > 0.0 && i < self.tris.len() {
            let t = self.tris[i];
            if !mats.list[(self.mat[i] & !CLOSED) as usize].is_emissive() {
                i += 1;
                continue;
            }
            let p = self.tri(i as u32);
            let e: [f32; 3] = std::array::from_fn(|k| p[k].distance_squared(p[(k + 1) % 3]));
            let k = (0..3).max_by(|&a, &b| e[a].total_cmp(&e[b])).unwrap();
            if e[k].is_nan() || e[k] <= max * max || self.tris.len() > 50_000_000 {
                i += 1;
                continue;
            }
            // a -- m -- b, opposite corner c
            let (a, b, c) = (t[k], t[(k + 1) % 3], t[(k + 2) % 3]);
            let (va, vb) = (self.verts[a as usize], self.verts[b as usize]);
            let mix = |x: f32, y: f32| 0.5 * (x + y);
            let m = self.verts.len() as u32;
            self.verts.push(Vertex {
                pos: std::array::from_fn(|j| mix(va.pos[j], vb.pos[j])),
                normal: oct_encode((oct_decode(va.normal) + oct_decode(vb.normal)).normalize_or(Vec3::Y)),
                uv: std::array::from_fn(|j| mix(va.uv[j], vb.uv[j])),
                color: std::array::from_fn(|j| ((va.color[j] as u16 + vb.color[j] as u16) / 2) as u8),
                ext: va.ext,
            });
            if !self.uv1.is_empty() {
                let (x, y) = (self.uv1[a as usize], self.uv1[b as usize]);
                self.uv1.push([mix(x[0], y[0]), mix(x[1], y[1])]);
            }
            self.tris[i] = [a, m, c];
            self.tris.push([m, b, c]);
            self.mat.push(self.mat[i]);
        }
    }
    /// Mark glass triangles that belong to closed boxes: connected pieces (by position) in which every edge has a neighbour.
    fn find_glass_boxes(&mut self, mats: &MaterialTable) {
        use std::collections::HashMap;
        let glass: Vec<u32> = (0..self.tris.len() as u32).filter(|&i| mats.list[(self.mat[i as usize] & !CLOSED) as usize].glass.is_some()).collect();
        if glass.is_empty() {
            return;
        }
        let mut ids: HashMap<[u32; 3], u32> = HashMap::new();
        let mut weld = |v: u32| {
            let p = self.verts[v as usize].pos.map(|x| ((x * 1e4).round() + 0.0).to_bits()); // 0.1 mm
            let n = ids.len() as u32;
            *ids.entry(p).or_insert(n)
        };
        let t: Vec<[u32; 3]> = glass.iter().map(|&i| self.tris[i as usize].map(&mut weld)).collect();
        let mut root: Vec<u32> = (0..ids.len() as u32).collect();
        fn find(r: &mut [u32], mut a: u32) -> u32 {
            while r[a as usize] != a {
                r[a as usize] = r[r[a as usize] as usize];
                a = r[a as usize];
            }
            a
        }
        let mut edges: HashMap<(u32, u32), u32> = HashMap::new();
        for q in &t {
            for k in 0..3 {
                let (a, b) = (q[k], q[(k + 1) % 3]);
                let (ra, rb) = (find(&mut root, a), find(&mut root, b));
                root[ra as usize] = rb;
                *edges.entry((a.min(b), a.max(b))).or_default() += 1;
            }
        }
        let mut open = vec![false; root.len()];
        for ((a, _), n) in edges {
            if n < 2 {
                open[find(&mut root, a) as usize] = true;
            }
        }
        for (&i, q) in glass.iter().zip(&t) {
            if !open[find(&mut root, q[0]) as usize] {
                self.mat[i as usize] |= CLOSED;
            }
        }
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Instance {
    pub mesh: u32,
    /// object -> world
    pub xf: Affine3A,
    /// CONTRACT 3.6 variant (car colours …)
    pub variant: u8,
    /// overrides the `_OFFICE` attribute if not 0
    pub office: u16,
}

/// Where the geometry of a hit came from (a mesh used once is merged with others into one big static mesh)
#[derive(Clone, Debug)]
pub struct Part {
    pub name: String,
    /// instance of the final scene that holds the part, and its triangles there
    pub inst: u32,
    pub first_tri: u32,
    pub tris: u32,
    /// instance number as returned by `SceneBuilder::add_instance`
    pub source: u32,
}

#[derive(Clone, Copy, Debug)]
pub struct BuildOptions {
    /// merge meshes that are placed once (or are tiny) into a single world-space BLAS: fewer overlapping boxes, faster rays
    pub merge: bool,
    pub blas: BlasCfg,
    /// emissive triangles with longer edges are bisected, so that the light tree can tell the near end of an LED strip from the far one (metres, 0 = off)
    pub emitter_edge: f32,
}
impl Default for BuildOptions {
    fn default() -> Self {
        BuildOptions { merge: true, blas: BlasCfg::default(), emitter_edge: 1.5 }
    }
}

#[derive(Default)]
pub struct SceneBuilder {
    pub materials: MaterialTable,
    meshes: Vec<Mesh>,
    insts: Vec<Instance>,
}
impl SceneBuilder {
    pub fn new(materials: MaterialTable) -> Self {
        SceneBuilder { materials, ..Default::default() }
    }
    pub fn add_mesh(&mut self, m: Mesh) -> u32 {
        self.meshes.push(m);
        self.meshes.len() as u32 - 1
    }
    pub fn mesh(&self, i: u32) -> &Mesh {
        &self.meshes[i as usize]
    }
    pub fn add_instance(&mut self, mesh: u32, xf: Affine3A) -> u32 {
        self.push(Instance { mesh, xf, variant: 0, office: 0 })
    }
    pub fn push(&mut self, i: Instance) -> u32 {
        assert!((i.mesh as usize) < self.meshes.len());
        self.insts.push(i);
        self.insts.len() as u32 - 1
    }
    pub fn uses_material(&self, i: usize) -> bool {
        self.meshes.iter().any(|m| m.mat.iter().any(|&x| (x & !CLOSED) as usize == i))
    }
    /// Which materials occur in the geometry
    pub fn used_materials(&self) -> Vec<bool> {
        let mut u = vec![false; self.materials.list.len()];
        self.meshes.iter().flat_map(|m| &m.mat).for_each(|&x| u[(x & !CLOSED) as usize] = true);
        u
    }
    pub fn build(self, opt: BuildOptions) -> Scene {
        let SceneBuilder { materials, mut meshes, insts } = self;
        for m in &mut meshes {
            m.find_glass_boxes(&materials);
            m.split_emitters(&materials, opt.emitter_edge);
        }
        let mut uses = vec![0u32; meshes.len()];
        insts.iter().for_each(|i| uses[i.mesh as usize] += 1);
        let paint: Vec<bool> = meshes.iter().map(|m| m.mat.iter().any(|&x| materials.list[(x & !CLOSED) as usize].flags & flag::CAR_PAINT != 0)).collect();
        let merged = |i: &Instance| {
            let k = i.mesh as usize;
            opt.merge && !paint[k] && (uses[k] == 1 || uses[k] as usize * meshes[k].tris.len() <= 4096)
        };
        let mut s = Mesh { name: "static".into(), ..Default::default() };
        let (mut out, mut parts) = (vec![], vec![]);
        for (n, i) in insts.iter().enumerate() {
            let m = &meshes[i.mesh as usize];
            if !merged(i) || m.tris.is_empty() {
                continue;
            }
            parts.push(Part { name: m.name.clone(), inst: 0, first_tri: s.tris.len() as u32, tris: m.tris.len() as u32, source: n as u32 });
            s.append(m, &i.xf, i.office);
        }
        let keep: Vec<Instance> = insts.iter().filter(|i| !merged(i)).copied().collect();
        let mut remap = vec![u32::MAX; meshes.len()];
        let mut list = vec![];
        if !s.tris.is_empty() {
            list.push(s);
            out.push(Instance { mesh: 0, xf: Affine3A::IDENTITY, variant: 0, office: 0 });
        }
        for i in &keep {
            let k = i.mesh as usize;
            if remap[k] == u32::MAX {
                remap[k] = list.len() as u32;
                list.push(std::mem::take(&mut meshes[k]));
            }
        }
        for (n, i) in insts.iter().enumerate() {
            if remap[i.mesh as usize] != u32::MAX {
                let mesh = remap[i.mesh as usize];
                parts.push(Part { name: list[mesh as usize].name.clone(), inst: out.len() as u32, first_tri: 0, tris: list[mesh as usize].tris.len() as u32, source: n as u32 });
                out.push(Instance { mesh, ..*i });
            }
        }
        drop(meshes);
        parts.sort_by_key(|p| (p.inst, p.first_tri));
        let blas: Vec<Blas> = list.iter().map(|m| Blas::build(m.tris.len(), |i| m.tri(i), |i| tri_flags(m, &materials, i), opt.blas)).collect();
        let mut scene = Scene { materials, meshes: list, insts: out, parts, blas, refs: vec![], tlas: Tlas::default(), lamps: Lamps::default(), office_dim: vec![], bounds: Aabb::EMPTY, mirrors: vec![] };
        scene.rebuild_tlas();
        scene.find_facades();
        scene
    }
}
fn tri_flags(m: &Mesh, t: &MaterialTable, i: u32) -> u32 {
    let x = &t.list[(m.mat[i as usize] & !CLOSED) as usize];
    let see_through = x.glass.is_some_and(|g| !g.is_opaque());
    let cutout = x.alpha_test > 0.0 && x.tex.is_some_and(|k| t.sets[k as usize].albedo.is_some());
    if see_through || cutout { NON_OPAQUE } else { 0 }
}

pub struct Scene {
    pub materials: MaterialTable,
    pub meshes: Vec<Mesh>,
    /// change transforms or variants and call `rebuild_tlas`
    pub insts: Vec<Instance>,
    pub parts: Vec<Part>,
    pub blas: Vec<Blas>,
    refs: Vec<InstRef>,
    tlas: Tlas,
    /// lamp channel dimmers; after a change rebuild the light tree (`light::Lights::new`)
    pub lamps: Lamps,
    /// extra dimmer per office index for the channel `office` (missing = 1)
    pub office_dim: Vec<f32>,
    pub bounds: Aabb,
    /// large flat glass façades: planar mirrors for sunlight
    pub mirrors: Vec<Facade>,
}
#[derive(Clone, Copy, Debug)]
pub struct Facade {
    /// outward
    pub normal: Vec3,
    pub area: f32,
    pub glass: Glass,
}

/// Interpolated geometry at a hit. Normals point to the outside of the surface, not to the viewer.
#[derive(Clone, Copy, Debug)]
pub struct Surface {
    pub p: Vec3,
    /// bound of the position error: offset ray origins by this much along the geometric normal
    pub err: f32,
    pub ng: Vec3,
    pub ns: Vec3,
    pub uv: Vec2,
    pub dpdu: Vec3,
    pub dpdv: Vec3,
    /// uv units per metre
    pub uv_density: f32,
    pub tint: Vec3,
    pub mat: u16,
    pub closed: bool,
    pub office: u16,
    pub variant: u8,
    pub pane: Option<Pane>,
    pub inst: u32,
    pub prim: u32,
    /// weights of the triangle's second and third corner
    pub bary: Vec2,
    /// Start of shadow rays: lifted onto the smooth surface implied by the vertex normals (Hanika 2021), avoids the stepped terminator on coarse meshes
    pub shadow_p: Vec3,
}

impl Scene {
    pub fn rebuild_tlas(&mut self) {
        self.refs = self.insts.iter().map(|i| InstRef { inv: i.xf.inverse(), blas: i.mesh, identity: i.xf == Affine3A::IDENTITY }).collect();
        let xf: Vec<Affine3A> = self.insts.iter().map(|i| i.xf).collect();
        self.tlas = Tlas::build(&self.refs, &xf, &self.blas);
        self.bounds = self.tlas.bounds();
    }
    /// Cluster the outward normals of façade glass
    fn find_facades(&mut self) {
        let mut c: Vec<Facade> = vec![]; // `normal` = area-weighted sum
        for i in &self.insts {
            let m = &self.meshes[i.mesh as usize];
            let side = if i.xf.matrix3.determinant() < 0.0 { -0.5 } else { 0.5 }; // mirroring turns the winding around
            for (k, &mat) in m.mat.iter().enumerate() {
                let Some(glass) = self.materials.list[(mat & !CLOSED) as usize].glass.filter(|g| g.bow != 0.0) else { continue };
                let t = m.tri(k as u32).map(|p| i.xf.transform_point3(p));
                let n = (t[1] - t[0]).cross(t[2] - t[0]) * side;
                let a = n.length();
                if a < 0.05 {
                    continue;
                }
                if let Some(q) = c.iter_mut().find(|q| q.glass.r_front == glass.r_front && q.normal.normalize().dot(n) > 0.99996 * a) {
                    q.normal += n;
                    q.area += a;
                } else if c.len() < 256 {
                    c.push(Facade { normal: n, area: a, glass });
                }
            }
        }
        let total: f32 = c.iter().map(|q| q.area).sum();
        c.retain(|q| q.area > 0.03 * total && q.area > 20.0);
        c.sort_by(|a, b| b.area.total_cmp(&a.area));
        c.truncate(8);
        c.iter_mut().for_each(|q| q.normal = q.normal.normalize());
        self.mirrors = c;
    }
    /// Is the first thing on the ray a pane of this façade? Returns the pane's reflectance relative to the average pane, the point on it, its normal and the
    /// position error.
    pub fn find_mirror(&self, r: &Ray, f: &Facade) -> Option<(Vec3, Vec3, Vec3, f32)> {
        let h = self.closest(r);
        if !h.is_hit() || self.material(h.inst, h.prim).glass.as_ref()?.r_front != f.glass.r_front {
            return None;
        }
        let s = self.surface(&h);
        let c = -r.dir.dot(f.normal);
        (s.ng.dot(f.normal) > 0.99996).then(|| (s.pane.map_or(Vec3::ONE, |p| f.glass.of(&p).rt(c, true).0 / f.glass.rt(c, true).0), s.p, s.ng, s.err))
    }
    /// (unique triangles, triangles including instances, TLAS entries, BVH bytes)
    pub fn stats(&self) -> (usize, usize, usize, usize) {
        (self.meshes.iter().map(|m| m.tris.len()).sum(), self.insts.iter().map(|i| self.meshes[i.mesh as usize].tris.len()).sum(), self.tlas.entry_count(), self.blas.iter().map(|b| b.bytes()).sum())
    }
    pub fn part_of(&self, inst: u32, prim: u32) -> Option<&Part> {
        let i = self.parts.partition_point(|p| (p.inst, p.first_tri) <= (inst, prim));
        self.parts.get(i.wrapping_sub(1)).filter(|p| p.inst == inst && prim < p.first_tri + p.tris)
    }
    #[inline(always)]
    pub fn material(&self, inst: u32, prim: u32) -> &Material {
        let m = &self.meshes[self.insts[inst as usize].mesh as usize];
        &self.materials.list[(m.mat[prim as usize] & !CLOSED) as usize]
    }

    // --------------------------------------------------------------------------------------------- rays
    /// Closest visible surface: glass counts, cut-out texels of foliage do not. The direction may have any length; `Hit::t` is in units of it.
    #[inline]
    pub fn closest(&self, r: &Ray) -> Hit {
        self.tlas.closest(&self.refs, &self.blas, r, &mut CutOut(self))
    }
    /// Is anything opaque on the segment? Glass does not block.
    #[inline]
    pub fn occluded(&self, r: &Ray) -> bool {
        self.tlas.any(&self.refs, &self.blas, r, &mut Solid(self))
    }
    /// Fraction of light that travels along the segment: 0 behind opaque surfaces, tinted by the glass in between. `r.dir` must be a unit vector.
    #[inline]
    pub fn transmittance(&self, r: &Ray) -> Vec3 {
        let mut f = Through { s: self, dir: r.dir, tr: Vec3::ONE };
        if self.tlas.any(&self.refs, &self.blas, r, &mut f) { Vec3::ZERO } else { f.tr }
    }
    /// Custom any-hit query (see `bvh::Filter`)
    pub fn visit(&self, r: &Ray, f: &mut impl Filter) -> bool {
        self.tlas.any(&self.refs, &self.blas, r, f)
    }

    fn alpha_pass(&self, inst: u32, prim: u32, m: &Material, u: f32, v: f32) -> bool {
        let Some(t) = m.tex.and_then(|k| self.materials.sets[k as usize].albedo.as_ref()) else { return true };
        let mesh = &self.meshes[self.insts[inst as usize].mesh as usize];
        let q = mesh.tris[prim as usize].map(|i| Vec2::from(mesh.verts[i as usize].uv));
        t.alpha(q[0] * (1.0 - u - v) + q[1] * u + q[2] * v) >= m.alpha_test
    }

    /// Geometry of a hit
    /// Lightmap coordinates of a hit; `None` on surfaces without a chart
    #[inline]
    pub fn lightmap_uv(&self, inst: u32, prim: u32, bary: Vec2) -> Option<Vec2> {
        let m = &self.meshes[self.insts[inst as usize].mesh as usize];
        if m.uv1.is_empty() {
            return None;
        }
        let [a, b, c] = m.tris[prim as usize].map(|k| Vec2::from(m.uv1[k as usize]));
        (a.x < 0.9999 && b.x < 0.9999 && c.x < 0.9999).then(|| a + (b - a) * bary.x + (c - a) * bary.y)
    }
    #[inline]
    pub fn surface(&self, h: &Hit) -> Surface {
        self.surface_at(h.inst, h.prim, h.u, h.v)
    }
    pub fn surface_at(&self, inst: u32, prim: u32, u: f32, v: f32) -> Surface {
        let i = &self.insts[inst as usize];
        let mesh = &self.meshes[i.mesh as usize];
        let t = mesh.tris[prim as usize];
        let q = t.map(|k| &mesh.verts[k as usize]);
        let w = 1.0 - u - v;
        let [a, b, c] = q.map(|k| Vec3::from(k.pos));
        let (e1, e2) = (b - a, c - a);
        // interpolate relative to the first vertex: exact for flat, axis-aligned polygons
        let po = a + e1 * u + e2 * v;
        let n = e1.cross(e2);
        let ns = q.map(|k| oct_decode(k.normal));
        let mut no = ns[0] * w + ns[1] * u + ns[2] * v;
        // terminator fix in object space
        let mut lift = Vec3::ZERO;
        if (ns[0].dot(ns[1]) < 0.9999) | (ns[0].dot(ns[2]) < 0.9999) {
            let sgn = if n.dot(no) < 0.0 { -1.0 } else { 1.0 };
            let f = |v: Vec3, m: Vec3| { let m = m * sgn; let d = (po - v).dot(m); m * d.min(0.0) };
            lift = -(f(a, ns[0]) * w + f(b, ns[1]) * u + f(c, ns[2]) * v);
        }
        let (u0, u1, u2) = (Vec2::from(q[0].uv), Vec2::from(q[1].uv), Vec2::from(q[2].uv));
        let (d1, d2) = (u1 - u0, u2 - u0);
        let det = d1.x * d2.y - d2.x * d1.y;
        let (mut du, mut dv) = (Vec3::ZERO, Vec3::ZERO);
        if det.abs() > 1e-20 {
            du = (e1 * d2.y - e2 * d1.y) / det;
            dv = (e2 * d1.x - e1 * d2.x) / det;
        }
        let (mut p, mut ng, mut err) = (po, n, a.abs().max_element().max(b.abs().max_element()).max(c.abs().max_element()));
        if i.xf != Affine3A::IDENTITY {
            let inv = &self.refs[inst as usize].inv.matrix3;
            let nm = |x: Vec3| { let x = Vec3A::from(x); vec3(x.dot(inv.x_axis), x.dot(inv.y_axis), x.dot(inv.z_axis)) };
            p = i.xf.transform_point3(po);
            (ng, no, lift) = (nm(n), nm(no), i.xf.transform_vector3(lift));
            (du, dv) = (i.xf.transform_vector3(du), i.xf.transform_vector3(dv));
            let s = i.xf.matrix3.x_axis.length().max(i.xf.matrix3.y_axis.length()).max(i.xf.matrix3.z_axis.length());
            err = (err * s).max(i.xf.translation.abs().max_element());
        }
        let ng = ng.normalize_or(Vec3::Y);
        let mut ns = no.normalize_or(ng);
        if ns.dot(ng) < 0.0 {
            ns = -ns; // authored normals disagree with the winding: trust the winding
        }
        let area = du.cross(dv).length();
        let col = q[0].color.iter().zip(&q[1].color).zip(&q[2].color).take(3).map(|((&a, &b), &c)| (a as f32 * w + b as f32 * u + c as f32 * v) * (1.0 / 255.0));
        let mut tint = [1f32; 3];
        tint.iter_mut().zip(col).for_each(|(t, c)| *t = c);
        let ext = q[0].ext;
        let raw = mesh.mat[prim as usize];
        Surface {
            p,
            err: err.max(p.abs().max_element()) * 1.2e-6 + 1e-6, // ten ulp: vertex, interpolation and transformation rounding on both sides
            ng,
            ns,
            uv: u0 * w + u1 * u + u2 * v,
            dpdu: du,
            dpdv: dv,
            uv_density: if area > 0.0 { 1.0 / area.sqrt() } else { 1.0 },
            tint: tint.into(),
            mat: raw & !CLOSED,
            closed: raw & CLOSED != 0,
            office: if i.office != 0 { i.office } else { (ext & ((1 << OFFICE_BITS) - 1)) as u16 },
            variant: i.variant,
            pane: (ext >> OFFICE_BITS).checked_sub(1).and_then(|k| mesh.panes.get(k as usize).copied()),
            inst,
            prim,
            bary: vec2(u, v),
            shadow_p: p + lift,
        }
    }

    // --------------------------------------------------------------------------------------------- materials
    /// Emitted radiance (front side only, unless the material is two-sided)
    #[inline]
    pub fn emission(&self, mat: u16, office: u16, front: bool) -> Vec3 {
        let m = &self.materials.list[mat as usize];
        if m.emit == Vec3::ZERO || !(front || m.flags & flag::TWO_SIDED != 0) {
            return Vec3::ZERO;
        }
        let mut k = self.lamps.0[m.channel as usize & 7];
        if m.channel == 0 {
            k *= self.office_dim.get(office as usize).copied().unwrap_or(1.0);
        }
        m.emit * k
    }
    /// Textures, tints and normal map at a surface point. `n` = shading normal on the viewer's side, `width` = footprint of the ray in metres.
    pub fn params(&self, s: &Surface, n: Vec3, width: f32) -> (Params, Vec3) {
        let m = &self.materials.list[s.mat as usize];
        let mut q = Params { base: m.avg * s.tint, rough: m.rough, metal: m.metal, spec: m.spec, coat: m.coat, coat_rough: m.coat_rough, sheen: m.sheen, trans: m.translucency };
        if m.flags & flag::CAR_PAINT != 0 {
            (q.base, q.metal) = CAR_PAINT[s.variant as usize & 7];
        }
        if let Some(g) = &m.glass {
            q.base = g.backing;
        }
        let mut ns = n;
        if let Some(set) = m.tex.map(|k| &self.materials.sets[k as usize]) {
            let atlas = m.tile <= 0.0;
            let (uv, du, dv, density) = if m.flags & flag::TRIPLANAR != 0 {
                // project along the dominant axis, metres
                let a = s.ng.abs();
                if a.y >= a.x && a.y >= a.z { (vec2(s.p.x, -s.p.z), Vec3::X, Vec3::NEG_Z, 1.0) } else if a.x >= a.z { (vec2(s.p.z, s.p.y), Vec3::Z, Vec3::Y, 1.0) } else { (vec2(s.p.x, s.p.y), Vec3::X, Vec3::Y, 1.0) }
            } else {
                (s.uv, s.dpdu, s.dpdv, s.uv_density)
            };
            // tiling sets: v runs up in the image; atlases use the glTF convention (v runs down)
            let k = if atlas { 1.0 } else { 1.0 / m.tile };
            let (st, foot) = (if atlas { uv } else { vec2(uv.x * k, -uv.y * k) }, width * density * k);
            if let Some(t) = &set.albedo {
                let c = t.sample(st, foot);
                q.base = vec3(c[0], c[1], c[2]) * m.color * s.tint;
            }
            if let Some(t) = &set.arh {
                let c = t.sample(st, foot);
                q.rough = (m.rough * lerp(1.0, 2.0 * c[1], m.rough_tex)).clamp(0.0, 1.0);
                if atlas {
                    q.trans *= c[2];
                }
            }
            if let (Some(t), true) = (&set.normal, m.normal != 0.0) {
                let c = t.sample(st, foot);
                let (x, y, z) = (2.0 * c[0] - 1.0, 2.0 * c[1] - 1.0, 2.0 * c[2] - 1.0);
                let k = m.normal / z.max(0.12);
                let (tu, tv) = (du.normalize_or_zero(), if atlas { -dv } else { dv }.normalize_or_zero());
                ns = (n + (tu * x + tv * y) * k).normalize_or(n);
            }
        }
        (q, ns)
    }
}

/// closest-hit filter: only cut-outs matter
struct CutOut<'a>(&'a Scene);
impl Filter for CutOut<'_> {
    #[inline]
    fn accept(&mut self, inst: u32, prim: u32, _: f32, u: f32, v: f32) -> bool {
        let m = self.0.material(inst, prim);
        m.alpha_test <= 0.0 || self.0.alpha_pass(inst, prim, m, u, v)
    }
}
/// blockers only: glass is ignored
struct Solid<'a>(&'a Scene);
impl Filter for Solid<'_> {
    #[inline]
    fn accept(&mut self, inst: u32, prim: u32, _: f32, u: f32, v: f32) -> bool {
        let m = self.0.material(inst, prim);
        m.glass.is_none() && self.0.alpha_pass(inst, prim, m, u, v)
    }
}
/// shadow rays: collects the transmittance of all panes on the way
struct Through<'a> {
    s: &'a Scene,
    dir: Vec3,
    tr: Vec3,
}
impl Filter for Through<'_> {
    #[inline]
    fn accept(&mut self, inst: u32, prim: u32, _: f32, u: f32, v: f32) -> bool {
        let m = self.s.material(inst, prim);
        let Some(g) = &m.glass else { return self.s.alpha_pass(inst, prim, m, u, v) };
        let i = &self.s.insts[inst as usize];
        let mesh = &self.s.meshes[i.mesh as usize];
        let t = mesh.tri(prim);
        let n = (t[1] - t[0]).cross(t[2] - t[0]);
        let inv = &self.s.refs[inst as usize].inv.matrix3;
        let n = Vec3A::from(n);
        let n = vec3(n.dot(inv.x_axis), n.dot(inv.y_axis), n.dot(inv.z_axis)).normalize_or(Vec3::Y);
        let c = -n.dot(self.dir);
        if mesh.mat[prim as usize] & CLOSED != 0 && c < 0.0 {
            return false; // leaving a glass box: already accounted for on entry
        }
        self.tr *= g.rt(c.abs(), c > 0.0).1;
        max3(self.tr) < 1e-5
    }
}
