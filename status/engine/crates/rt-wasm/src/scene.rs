//! The scene as it stands in the texture: hierarchies placed in an array of cells, instances, and the top level that is written anew whenever something moves.
use crate::build::{emit, Settings, Sheet, INNER, WIDE};
use crate::cells::*;
use crate::trace::{Hit, Stats, World, NONE};
use rt_core::bvh::PrimRef;
use rt_core::math::*;

/// The top level is written to one of three places in turn, so that a frame still in flight keeps the one it uses
const TURNS: usize = 3;

struct Loaded {
    first: u32,
    count: u32,
    root: u32,
    grid: Grid,
    /// children of the root in metres: tighter than one box once the thing is turned
    parts: Vec<Aabb>,
    stack: u32,
}
#[derive(Clone)]
struct Item {
    blas: u32,
    place: Place,
    on: bool,
    /// for shading: words of the instance's second cell
    words: [u32; 8],
    bounds: Aabb,
}

pub struct Scene {
    pub cells: Vec<Cell>,
    pub attr: Vec<Cell>,
    pub src: Vec<[u32; 2]>,
    pub grid: Grid,
    /// unused stretches: first cell, count
    free: Vec<(u32, u32)>,
    blas: Vec<Option<Loaded>>,
    items: Vec<Option<Item>>,
    fixed: u32,
    top: [(u32, u32); TURNS],
    turn: usize,
    pub roots: [u32; 2],
    /// what the last `commit` wrote: first cell, count
    pub fresh: (u32, u32),
    /// longest stack that any ray can need
    pub stack: u32,
    pub ground: Ground,
    /// nodes of two cells (cells.rs): to be set before anything is placed, all hierarchies have to be built like this
    pub wide: bool,
}

/// Heights on a regular grid, world axes
#[derive(Clone, Default)]
pub struct Ground {
    pub x0: f32,
    pub z0: f32,
    pub step: f32,
    pub nx: usize,
    pub nz: usize,
    pub y: Vec<f32>,
}
impl Ground {
    /// Bilinear; None outside
    pub fn height(&self, x: f32, z: f32) -> Option<f32> {
        let (u, v) = ((x - self.x0) / self.step, (z - self.z0) / self.step);
        if self.y.is_empty() || !(u >= 0.0 && v >= 0.0 && u <= (self.nx - 1) as f32 && v <= (self.nz - 1) as f32) {
            return None;
        }
        let (i, j) = ((u as usize).min(self.nx - 2), (v as usize).min(self.nz - 2));
        let at = |i: usize, j: usize| self.y[j * self.nx + i];
        Some(lerp(lerp(at(i, j), at(i + 1, j), u - i as f32), lerp(at(i, j + 1), at(i + 1, j + 1), u - i as f32), v - j as f32))
    }
    /// First point where the ray goes below the surface; steps of at most half a grid cell
    pub fn trace(&self, o: Vec3, d: Vec3, tmax: f32) -> Option<f32> {
        let over = |t: f32| { let p = o + d * t; self.height(p.x, p.z).map(|h| p.y - h) };
        let step = 0.5 * self.step / d.x.hypot(d.z).max(0.05);
        let (mut t, mut last) = (0.0, over(0.0));
        while t < tmax {
            let next = (t + step).min(tmax);
            let now = over(next);
            if let (Some(a), Some(b)) = (last, now) {
                if a >= 0.0 && b < 0.0 {
                    return Some(t + (next - t) * a / (a - b));
                }
            }
            (t, last) = (next, now);
        }
        None
    }
}

impl Scene {
    pub fn new(grid: Grid, rows: usize) -> Scene {
        let n = rows * CELLS_PER_ROW;
        assert!(n <= 1 << CELL_BITS);
        /// Twice the room is reserved, but not touched: `grow` then has nothing to move
        fn roomy<T: Clone>(v: T, n: usize) -> Vec<T> {
            let mut a = Vec::with_capacity((2 * n).min(1 << CELL_BITS));
            a.resize(n, v);
            a
        }
        Scene {
            cells: roomy([0; 8], n), attr: roomy([0; 8], n), src: roomy([NONE; 2], n), grid, free: vec![(1, n as u32 - 1)], // cell 0 is never used: 0 = nothing
            blas: vec![], items: vec![], fixed: NONE, top: [(0, 0); TURNS], turn: 0, roots: [0; 2], fresh: (0, 0), stack: 0, ground: Ground::default(), wide: false,
        }
    }
    /// Keep the first row for the tables that the page writes there (materials, offices)
    pub fn reserve_table(&mut self) {
        if self.free == [(1, self.cells.len() as u32 - 1)] {
            self.free = vec![(CELLS_PER_ROW as u32, (self.cells.len() - CELLS_PER_ROW) as u32)];
        }
    }
    pub fn rows(&self) -> usize {
        self.cells.len() / CELLS_PER_ROW
    }
    /// More room; the texture has to be created anew
    pub fn grow(&mut self, rows: usize) {
        let (old, new) = (self.cells.len(), (rows * CELLS_PER_ROW).min(1 << CELL_BITS));
        if new > old {
            self.cells.resize(new, [0; 8]);
            self.attr.resize(new, [0; 8]);
            self.src.resize(new, [NONE; 2]);
            self.give(old as u32, (new - old) as u32);
        }
    }
    /// Best fit: the smallest stretch that is long enough
    fn take(&mut self, count: u32) -> Option<u32> {
        let (i, _) = self.free.iter().enumerate().filter(|(_, f)| f.1 >= count).min_by_key(|(_, f)| f.1)?;
        let f = &mut self.free[i];
        let first = f.0;
        *f = (f.0 + count, f.1 - count);
        if f.1 == 0 {
            self.free.remove(i);
        }
        Some(first)
    }
    fn give(&mut self, first: u32, count: u32) {
        if count == 0 {
            return;
        }
        self.free.push((first, count));
        self.free.sort_unstable();
        let mut out: Vec<(u32, u32)> = Vec::with_capacity(self.free.len());
        for f in self.free.drain(..) {
            match out.last_mut() {
                Some(l) if l.0 + l.1 == f.0 => l.1 += f.1,
                _ => out.push(f),
            }
        }
        self.free = out;
    }
    pub fn free_cells(&self) -> u32 {
        self.free.iter().map(|f| f.1).sum()
    }
    /// Reserve room for a hierarchy; its cells follow through `fill`. None = does not fit.
    pub fn place(&mut self, count: u32, root: u32, grid: Grid, stack: u32) -> Option<u32> {
        let first = self.take(count)?;
        let l = Loaded { first, count, root: if root == 0 { 0 } else { root + first }, grid, parts: vec![], stack };
        let id = self.blas.iter().position(|b| b.is_none()).unwrap_or_else(|| { self.blas.push(None); self.blas.len() - 1 });
        self.blas[id] = Some(l);
        Some(id as u32)
    }
    /// Cells `from ..` of a hierarchy; references become absolute here
    pub fn fill(&mut self, id: u32, from: usize, cells: &[Cell], attr: &[Cell], src: &[[u32; 2]]) {
        let Some(l) = &self.blas[id as usize] else { return };
        let at = l.first as usize + from;
        let n = cells.len().min(l.count as usize - from);
        self.attr[at..at + n].copy_from_slice(&attr[..n]);
        self.src[at..at + n].copy_from_slice(&src[..n]);
        for i in 0..n {
            let mut c = cells[i];
            if src[i] == INNER {
                c[7] += l.first;
            } else if src[i] == WIDE[1] {
                move_wide(&mut c, l.first);
            }
            self.cells[at + i] = c;
        }
    }
    /// First cell and number of cells
    pub fn range(&self, id: u32) -> (u32, u32) {
        self.blas.get(id as usize).and_then(|b| b.as_ref()).map_or((0, 0), |b| (b.first, b.count))
    }
    pub fn drop_blas(&mut self, id: u32) {
        if let Some(b) = self.blas.get_mut(id as usize).and_then(|b| b.take()) {
            self.give(b.first, b.count);
            if self.fixed == id {
                self.fixed = NONE;
            }
            self.items.iter_mut().for_each(|i| if i.as_ref().is_some_and(|i| i.blas == id) { *i = None });
        }
    }
    /// The hierarchy of everything that never moves, built in the world grid
    pub fn set_fixed(&mut self, id: u32) {
        self.fixed = id;
    }
    fn parts(&mut self, id: u32) {
        let Some(l) = &self.blas[id as usize] else { return };
        if !l.parts.is_empty() || l.root == 0 {
            return;
        }
        let g = l.grid;
        let metres = |b: &Box16| Aabb::new(g.org + Vec3::from(b.lo.map(|v| v as f32)) / g.s, g.org + Vec3::from(b.hi.map(|v| v as f32)) / g.s);
        let parts = if l.root >> CELL_BITS == NODE {
            kids(&self.cells, l.root & CELL_MASK, self.wide).iter().map(|(_, b)| metres(b)).collect()
        } else {
            let mut b = Aabb::EMPTY;
            for c in l.root & CELL_MASK..(l.root & CELL_MASK) + (l.root >> CELL_BITS) {
                decode_pair(&self.cells[c as usize]).0.iter().for_each(|&v| b.grow(g.point(v)));
            }
            vec![b]
        };
        self.blas[id as usize].as_mut().unwrap().parts = parts;
    }
    pub fn add_item(&mut self, blas: u32, place: Place, words: [u32; 8]) -> u32 {
        let i = self.items.iter().position(|i| i.is_none()).unwrap_or_else(|| { self.items.push(None); self.items.len() - 1 });
        self.items[i] = Some(Item { blas, place, on: true, words, bounds: Aabb::EMPTY });
        i as u32
    }
    pub fn drop_item(&mut self, i: u32) {
        if let Some(x) = self.items.get_mut(i as usize) {
            *x = None;
        }
    }
    pub fn move_item(&mut self, i: u32, place: Place) {
        if let Some(Some(x)) = self.items.get_mut(i as usize) {
            if x.place != place {
                (x.place, x.bounds) = (place, Aabb::EMPTY);
            }
        }
    }
    pub fn show_item(&mut self, i: u32, on: bool) {
        if let Some(Some(x)) = self.items.get_mut(i as usize) {
            x.on = on;
        }
    }
    pub fn set_words(&mut self, i: u32, words: [u32; 8]) {
        if let Some(Some(x)) = self.items.get_mut(i as usize) {
            x.words = words;
        }
    }
    /// Write the top level for the current placements. False = no room (grow and try again).
    pub fn commit(&mut self) -> bool {
        for i in 0..self.items.len() {
            let Some(x) = &self.items[i] else { continue };
            if x.on && x.bounds.is_empty() && self.blas[x.blas as usize].is_some() {
                let (id, m) = (x.blas, x.place.matrix());
                self.parts(id);
                let b = self.blas[id as usize].as_ref().unwrap().parts.iter().fold(Aabb::EMPTY, |a, b| a.union(b.transformed(&m)));
                self.items[i].as_mut().unwrap().bounds = b;
            }
        }
        let (g, room) = (self.grid, self.grid.bounds());
        let mut refs: Vec<PrimRef> = vec![];
        for (i, x) in self.items.iter().enumerate() {
            let Some(x) = x else { continue };
            let b = &x.bounds;
            if x.on && !b.is_empty() && self.blas[x.blas as usize].as_ref().is_some_and(|b| b.root != 0) && b.lo.cmpge(room.lo).all() && b.hi.cmple(room.hi).all() {
                refs.push(PrimRef::new(Aabb::new(((b.lo - g.org) * g.s - 0.5).floor().max(Vec3::ZERO), ((b.hi - g.org) * g.s + 0.5).ceil().min(Vec3::splat(Grid::UNITS))), i as u32));
            }
        }
        let n = refs.len() as u32;
        self.turn = (self.turn + 1) % TURNS;
        // n instances have at most n - 1 nodes above them
        let most = if self.wide { 3 * n + 2 } else { 2 * n + 1 };
        if self.top[self.turn].1 < most {
            let old = self.top[self.turn];
            self.give(old.0, old.1);
            self.top[self.turn] = (0, 0);
            let want = most.next_multiple_of(CELLS_PER_ROW as u32 / 4);
            let Some(first) = self.take(want) else { return false };
            self.top[self.turn] = (first, want);
        }
        let first = self.top[self.turn].0;
        let mut out = Sheet::default();
        let deepest = refs.iter().filter_map(|r| self.blas[self.items[r.id as usize].as_ref()?.blas as usize].as_ref()).map(|b| b.stack).max().unwrap_or(0);
        let (items, blas) = (&self.items, &self.blas);
        let root = emit(&mut refs, first, 1, &Settings { split: 0.0, passes: 0, node_cost: 1.0, wide: self.wide }, &mut out, |ids, out| {
            for &i in ids {
                let x = items[i as usize].as_ref().unwrap();
                let b = blas[x.blas as usize].as_ref().unwrap();
                out.push(x.place.encode(&b.grid, b.root, i), x.words, [i, NONE]);
            }
            INSTANCE
        });
        let (at, k) = (first as usize, out.cells.len());
        self.cells[at..at + k].copy_from_slice(&out.cells);
        self.attr[at..at + k].copy_from_slice(&out.attr);
        self.src[at..at + k].copy_from_slice(&out.src);
        self.fresh = (first, k as u32);
        let fixed = self.blas.get(self.fixed as usize).and_then(|b| b.as_ref());
        self.roots = [fixed.map_or(0, |b| b.root), root];
        self.stack = fixed.map_or(0, |b| b.stack).max(out.stack + deepest) + 1;
        true
    }
    pub fn world(&self) -> World<'_> {
        World { cells: &self.cells, grid: self.grid, roots: self.roots, holes: false, both: false, wide: self.wide }
    }
    /// Nearest thing including the ground: hit, number of the instance (NONE = static geometry), true = ground
    pub fn closest(&self, o: Vec3, d: Vec3, tmax: f32, s: &mut Stats) -> (Hit, u32, bool) {
        let ground = self.ground.trace(o, d, tmax);
        let h = self.world().trace(o, d, ground.unwrap_or(tmax), false, s);
        let inst = if h.is_hit() && h.inst != NONE { self.cells[h.inst as usize][7] } else { NONE };
        (h, inst, !h.is_hit() && ground.is_some())
    }
}
