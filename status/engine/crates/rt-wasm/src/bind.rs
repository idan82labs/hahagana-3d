//! JavaScript interface of the real-time part, used by src/rt/worker.js (`RtBuilder`) and src/rt/index.js (`RtScene`). World space is three.js: metres, Y up.
use crate::build::{build, Mesh, Part, Settings};
use crate::cells::*;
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
    pub fn build(&mut self, grid: &[f32], split: f32, passes: u32) -> Vec<u32> {
        let mesh = std::mem::take(&mut self.mesh);
        let g = (grid.len() == 4).then(|| Grid::cube(vec3(grid[0], grid[1], grid[2]), grid[3]));
        let b = build(&mesh, &self.flags, g, &Settings { split, passes, ..Default::default() });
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
        vec![h.t, n.x, n.y, n.z, if item == NONE { -1.0 } else { item as f32 }, self.s.src[c][(h.prim & 1) as usize] as f32, attr_office(&self.s.attr[c]) as f32, (m & meta::MATERIAL) as f32]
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
