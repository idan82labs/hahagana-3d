//! JavaScript interface of the real-time part, used by src/rt/worker.js (`RtBuilder`) and src/rt/index.js (`RtScene`). World space is three.js: metres, Y up.
use crate::build::{build, Mesh, Part, Settings};
use crate::cells::*;
use crate::lights::{find, Floor, Glow, Light};
use crate::scene::{Ground, Scene};
use crate::trace::{Stats, World, NONE};
use rt_core::math::*;
use wasm_bindgen::prelude::*;

/// Words in front of the cells of a finished hierarchy: cells, root, stack, triangles, grid (x y z s), bounds (lo, hi), 2 spare
const HEADER: usize = 16;

#[wasm_bindgen]
pub struct RtBuilder {
    mesh: Mesh,
    flags: Vec<u8>,
}
#[wasm_bindgen]
impl RtBuilder {
    /// Per material row: 1 two-sided, 2 foliage, 4 glass, 8 uv is 0..1, 32 lamp (shadow rays pass through 4 and 32), 128 leave out
    #[wasm_bindgen(constructor)]
    pub fn new(flags: &[u8]) -> RtBuilder {
        RtBuilder { mesh: Mesh::default(), flags: flags.to_vec() }
    }
    /// Attributes per vertex, empty = absent. `matrix`: 16 numbers as in three.js, or empty. `material`: row if `mat` is empty. Rows + 32768: `uv` is the
    /// place in the lightmap. Returns the number of the first triangle.
    #[allow(clippy::too_many_arguments)]
    pub fn add(&mut self, p: &[f32], tri: &[u32], mat: &[u16], uv: &[f32], tint: &[u8], office: &[u16], matrix: &[f32], material: u16) -> u32 {
        let m = if matrix.len() == 16 { Affine3A::from_cols_array(&[0, 1, 2, 4, 5, 6, 8, 9, 10, 12, 13, 14].map(|i| matrix[i])) } else { Affine3A::IDENTITY };
        let first = self.mesh.tri.len() as u32;
        self.mesh.add(Part { p, tri, uv, tint, mat, office, material }, &m);
        first
    }
    /// Hierarchy of everything added so far, which is forgotten afterwards. `grid`: centre and half size of the world grid (static geometry) or empty.
    /// wide: nodes of two cells, for a scene with `set_wide`
    pub fn build(&mut self, grid: &[f32], split: f32, passes: u32, wide: bool) -> Vec<u32> {
        let mesh = std::mem::take(&mut self.mesh);
        let g = (grid.len() == 4).then(|| Grid::cube(vec3(grid[0], grid[1], grid[2]), grid[3]));
        let b = build(&mesh, &self.flags, g, &Settings { split, passes, wide, node_cost: if wide { 2.0 } else { 1.0 } });
        let n = b.sheet.cells.len();
        let mut out = Vec::with_capacity(HEADER + 18 * n);
        out.extend([n as u32, b.root, b.sheet.stack, b.triangles]);
        let g = b.grid.unwrap_or(Grid { org: Vec3::ZERO, s: 1.0 });
        out.extend([g.org.x, g.org.y, g.org.z, g.s, b.bounds.lo.x, b.bounds.lo.y, b.bounds.lo.z, b.bounds.hi.x, b.bounds.hi.y, b.bounds.hi.z, 0.0, 0.0].map(f32::to_bits));
        out.extend(b.sheet.cells.iter().flatten());
        out.extend(b.sheet.attr.iter().flatten());
        out.extend(b.sheet.src.iter().flatten());
        out
    }
}

/// A coarser copy of a mesh (slim.rs). Result: vertices, triangles, then per vertex the one of the mesh whose attributes it has, places (bits of x y z), corners of the triangles
#[wasm_bindgen]
pub fn slim(p: &[f32], tri: &[u32], uv: &[f32], error: f32, tiny: f32) -> Vec<u32> {
    let s = crate::slim::slim(p, tri, uv, error, tiny);
    let mut out = Vec::with_capacity(2 + s.src.len() * 4 + s.tri.len());
    out.extend([s.src.len() as u32, s.tri.len() as u32 / 3]);
    out.extend(&s.src);
    out.extend(s.p.iter().map(|v| v.to_bits()));
    out.extend(&s.tri);
    out
}

/// Luminaires of a floor as lights (lights.rs)
#[wasm_bindgen]
pub struct RtLights {
    glow: Vec<Option<Glow>>,
    things: Vec<Vec<Light>>,
    floor: Floor,
}
#[wasm_bindgen]
impl RtLights {
    /// Per glowing material: row, knits r g b, group of lamps, exponent of the beam (1 = even)
    #[wasm_bindgen(constructor)]
    pub fn new(rows: &[f32]) -> RtLights {
        let mut l = RtLights { glow: vec![], things: vec![], floor: Floor::default() };
        l.materials(rows);
        l
    }
    /// the table again, after materials were added
    pub fn materials(&mut self, rows: &[f32]) {
        for r in rows.chunks_exact(6) {
            let i = r[0] as usize;
            self.glow.resize(self.glow.len().max(i + 1), None);
            self.glow[i] = Some(Glow { rgb: vec3(r[1], r[2], r[3]), channel: r[4] as u8, beam: r[5] });
        }
    }
    pub fn forget(&mut self, id: usize) {
        if let Some(t) = self.things.get_mut(id) {
            t.clear();
        }
    }
    /// Adds the lights of a mesh to thing `id`. `mat`, `office`: per vertex or empty (`material` for all). Result: per vertex 1 = its glow is in the list; empty = no light
    pub fn thing(&mut self, id: usize, p: &[f32], tri: &[u32], mat: &[u16], office: &[u16], material: u16) -> Vec<u8> {
        self.things.resize(self.things.len().max(id + 1), vec![]);
        let (l, mark) = find(p, tri, mat, office, material, &|r| self.glow.get(r as usize).copied().flatten());
        if l.is_empty() {
            return vec![];
        }
        self.things[id].extend(l);
        mark
    }
    /// `copies`: 9 numbers each = thing, x, y above the floor, z, yaw (rad), scale x y z, office (below 0: as in the mesh, and -1 - k = k more). `here`: office per square of 2 m,
    /// `nx` in a row, 255 = outside. `room`: result of RtBuilder.build for the floor, or empty
    pub fn place(&mut self, copies: &[f32], here: &[u8], nx: usize, room: &[u32], wide: bool) {
        let mut all = vec![];
        for c in copies.chunks_exact(9) {
            let Some(list) = self.things.get(c[0] as usize) else { continue };
            let m = Affine3A::from_translation(vec3(c[1], c[2], c[3])) * Affine3A::from_rotation_y(c[4]) * Affine3A::from_scale(vec3(c[5], c[6], c[7]));
            all.extend(list.iter().map(|l| Light { office: if c[8] >= 0.0 { c[8] as u16 } else if l.office > 0 { l.office + (-1.0 - c[8]) as u16 } else { 0 }, ..l.moved(&m) }));
        }
        let f = |i: usize| f32::from_bits(room[i]);
        let world = (room.len() > HEADER).then(|| World { cells: bytemuck::cast_slice(&room[HEADER..HEADER + 8 * room[0] as usize]), grid: Grid { org: vec3(f(4), f(5), f(6)), s: f(7) }, roots: [room[1], 0], holes: false, both: true, wide });
        self.floor = Floor::place(all, nx.max(1), here, world.as_ref());
    }
    /// Cells for the texture with the header of a hierarchy; `dim`: r g b and dimmer per office for lamps of the group `office`. Word 14 = number of lights
    pub fn table(&self, dim: &[f32], office: u8) -> Vec<u32> {
        let (a, b) = self.floor.table(dim, office);
        let mut out = vec![0u32; HEADER];
        (out[0], out[7], out[14]) = (a.len() as u32, 1f32.to_bits(), self.floor.lights.len() as u32);
        out.extend(a.iter().chain(&b).flatten());
        out.resize(HEADER + 18 * a.len(), 0);
        out
    }
    /// 19 numbers per light of the floor, for checks: place, axis, direction, half axes, radiance, beam, side, shape, group, office
    pub fn list(&self) -> Vec<f32> {
        self.floor.lights.iter().flat_map(|l| [l.at.x, l.at.y, l.at.z, l.n.x, l.n.y, l.n.z, l.u.x, l.u.y, l.u.z, l.h.x, l.h.y, l.rgb.x, l.rgb.y, l.rgb.z, l.beam, l.side, l.shape as f32, l.channel as f32, l.office as f32]).collect()
    }
    /// Illuminance of light `i` at a point without anything in between, for checks
    #[allow(clippy::too_many_arguments)]
    pub fn guess(&self, i: usize, x: f32, y: f32, z: f32, nx: f32, ny: f32, nz: f32) -> Vec<f32> {
        self.floor.lights.get(i).map_or(vec![], |l| l.guess(vec3(x, y, z), vec3(nx, ny, nz)).to_array().to_vec())
    }
}

#[wasm_bindgen]
pub struct RtScene {
    s: Scene,
}
fn words(w: &[u32]) -> [u32; 8] {
    std::array::from_fn(|i| *w.get(i).unwrap_or(&0))
}
#[wasm_bindgen]
impl RtScene {
    /// Centre and half size of the world grid; `rows` of 1024 cells
    #[wasm_bindgen(constructor)]
    pub fn new(x: f32, y: f32, z: f32, half: f32, rows: usize) -> RtScene {
        RtScene { s: Scene::new(Grid::cube(vec3(x, y, z), half), rows) }
    }
    /// Nodes of two cells (cells.rs); call it before anything is placed
    pub fn set_wide(&mut self, on: bool) {
        self.s.wide = on
    }
    /// Keep the first row free for tables of the page; call it before anything is placed
    pub fn reserve_table(&mut self) {
        self.s.reserve_table()
    }
    /// Origin and units per metre, for the uniform
    pub fn grid(&self) -> Vec<f32> {
        vec![self.s.grid.org.x, self.s.grid.org.y, self.s.grid.org.z, self.s.grid.s]
    }
    pub fn rows(&self) -> usize {
        self.s.rows()
    }
    pub fn grow(&mut self, rows: usize) {
        self.s.grow(rows)
    }
    pub fn free_cells(&self) -> u32 {
        self.s.free_cells()
    }
    pub fn stack(&self) -> u32 {
        self.s.stack
    }
    /// Addresses of the two halves of the texture in the memory of the module, for uploads without copies
    pub fn cells_ptr(&self) -> *const u32 {
        self.s.cells.as_ptr() as *const u32
    }
    pub fn attr_ptr(&self) -> *const u32 {
        self.s.attr.as_ptr() as *const u32
    }
    /// Reserve room for a hierarchy by its header; -1 = does not fit
    pub fn place(&mut self, header: &[u32]) -> i32 {
        let f = |i: usize| f32::from_bits(header[i]);
        self.s.place(header[0].max(1), header[1], Grid { org: vec3(f(4), f(5), f(6)), s: f(7) }, header[2]).map_or(-1, |i| i as i32)
    }
    /// Cells `from ..` with their second words and source triangles
    pub fn fill(&mut self, id: u32, from: usize, cells: &[u32], attr: &[u32], src: &[u32]) {
        self.s.fill(id, from, bytemuck::cast_slice(cells), bytemuck::cast_slice(attr), bytemuck::cast_slice(src))
    }
    pub fn first(&self, id: u32) -> u32 {
        self.s.range(id).0
    }
    pub fn count(&self, id: u32) -> u32 {
        self.s.range(id).1
    }
    pub fn drop_blas(&mut self, id: u32) {
        self.s.drop_blas(id)
    }
    /// The hierarchy of everything static (NONE = u32::MAX)
    pub fn set_fixed(&mut self, id: u32) {
        self.s.set_fixed(id)
    }
    /// `yaw` in degrees about the vertical. `data`: up to 8 words for shading
    #[allow(clippy::too_many_arguments)]
    pub fn add_item(&mut self, blas: u32, x: f32, y: f32, z: f32, yaw: f32, scale: f32, data: &[u32]) -> u32 {
        self.s.add_item(blas, Place { at: vec3(x, y, z), yaw, scale }, words(data))
    }
    /// 6 numbers per item: item, x, y, z, yaw, scale
    pub fn move_items(&mut self, list: &[f32]) {
        for l in list.chunks_exact(6) {
            self.s.move_item(l[0] as u32, Place { at: vec3(l[1], l[2], l[3]), yaw: l[4], scale: l[5] });
        }
    }
    pub fn show_item(&mut self, i: u32, on: bool) {
        self.s.show_item(i, on)
    }
    pub fn set_words(&mut self, i: u32, data: &[u32]) {
        self.s.set_words(i, words(data))
    }
    pub fn drop_item(&mut self, i: u32) {
        self.s.drop_item(i)
    }
    /// New top level for the current placements; false = no room for it
    pub fn commit(&mut self) -> bool {
        self.s.commit()
    }
    /// Where a ray starts: k = 0 static hierarchy, 1 top level
    pub fn root(&self, k: usize) -> u32 {
        self.s.roots[k & 1]
    }
    /// Cells that `commit` wrote: first, count
    pub fn fresh(&self) -> Vec<u32> {
        vec![self.s.fresh.0, self.s.fresh.1]
    }
    pub fn set_ground(&mut self, x0: f32, z0: f32, step: f32, nx: usize, nz: usize, y: &[f32]) {
        if y.len() == nx * nz && nx > 1 && nz > 1 {
            self.s.ground = Ground { x0, z0, step, nx, nz, y: y.to_vec() };
        }
    }
    /// NaN outside of the height field
    pub fn height(&self, x: f32, z: f32) -> f32 {
        self.s.ground.height(x, z).unwrap_or(f32::NAN)
    }
    /// Nearest surface along a ray (unit direction): t, normal, item (-1 static, -2 ground), source triangle, office word, material row. Empty = nothing.
    #[allow(clippy::too_many_arguments)]
    pub fn pick(&self, ox: f32, oy: f32, oz: f32, dx: f32, dy: f32, dz: f32, tmax: f32) -> Vec<f32> {
        let (o, d) = (vec3(ox, oy, oz), vec3(dx, dy, dz));
        let (h, item, ground) = self.s.closest(o, d, tmax, &mut Stats::default());
        if ground {
            let t = self.s.ground.trace(o, d, tmax).unwrap_or(tmax);
            return vec![t, 0.0, 1.0, 0.0, -2.0, -1.0, 0.0, 0.0];
        }
        if !h.is_hit() {
            return vec![];
        }
        let (n, c) = (self.s.world().triangle(&h).1, (h.prim >> 1) as usize);
        let m = decode_pair(&self.s.cells[c]).1;
        vec![h.t, n.x, n.y, n.z, if item == NONE { -1.0 } else { item as f32 }, self.s.src[c][(h.prim & 1) as usize] as f32, attr_office(&self.s.attr[c]) as f32, meta::row(m) as f32]
    }
    /// Is something other than glass or a lamp in the way?
    #[allow(clippy::too_many_arguments)]
    pub fn occluded(&self, ox: f32, oy: f32, oz: f32, dx: f32, dy: f32, dz: f32, tmax: f32) -> bool {
        let (o, d) = (vec3(ox, oy, oz), vec3(dx, dy, dz));
        self.s.world().trace(o, d, tmax, true, &mut Stats::default()).is_hit() || self.s.ground.trace(o, d, tmax).is_some()
    }
    /// How far a sphere can move along the unit vector d: distance, direction from the contact to its centre (0 0 0 = free all the way)
    #[allow(clippy::too_many_arguments)]
    pub fn sweep(&self, ox: f32, oy: f32, oz: f32, dx: f32, dy: f32, dz: f32, tmax: f32, radius: f32) -> Vec<f32> {
        let (o, d) = (vec3(ox, oy, oz), vec3(dx, dy, dz));
        let (mut t, mut n) = self.s.world().sweep(o, d, tmax, radius);
        if let Some(g) = self.s.ground.trace(o - Vec3::Y * radius, d, t) {
            (t, n) = (g, Vec3::Y);
        }
        vec![t, n.x, n.y, n.z]
    }
    /// Number of the source triangle of a hit (pair cell * 2 + triangle) within its hierarchy
    pub fn source(&self, prim: u32) -> u32 {
        self.s.src[(prim >> 1) as usize][(prim & 1) as usize]
    }
    /// Item that an instance cell of the current top level belongs to
    pub fn item_of(&self, cell: u32) -> u32 {
        self.s.cells[cell as usize][7]
    }
    /// For checks: rays as origin, direction, tmax; per ray t, pair cell * 2 + triangle, instance cell (both -1 = none), nodes, pairs, instances, stack
    pub fn trace_many(&self, rays: &[f32], any: bool) -> Vec<f32> {
        let w = World { holes: true, ..self.s.world() };
        let n = |v: u32| if v == NONE { -1.0 } else { v as f32 };
        rays.chunks_exact(7).flat_map(|r| {
            let mut s = Stats::default();
            let h = w.trace(vec3(r[0], r[1], r[2]), vec3(r[3], r[4], r[5]), r[6], any, &mut s);
            [h.t, n(h.prim), n(h.inst), s.nodes as f32, s.pairs as f32, s.instances as f32, s.stack as f32]
        }).collect()
    }
}
