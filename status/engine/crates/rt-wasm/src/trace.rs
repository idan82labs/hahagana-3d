//! The traversal of src/rt/trace.glsl.js, step by step the same, over the same cells: answers picking and collision, and is the reference for the GPU.
use crate::cells::*;
use rt_core::math::*;

pub const NONE: u32 = u32::MAX;
/// entries of the GPU's stack; what does not fit is dropped
pub const STACK: usize = 28;

#[derive(Clone, Copy, Debug, Default)]
pub struct Stats {
    pub nodes: u32,
    pub pairs: u32,
    pub instances: u32,
    pub stack: u32,
}
impl Stats {
    /// cells read = half the texture fetches
    pub fn cells(&self) -> u32 {
        self.nodes + self.pairs + self.instances
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Hit {
    pub t: f32,
    /// pair cell * 2 + number of the triangle, NONE = nothing
    pub prim: u32,
    /// cell of the instance record, NONE = static geometry
    pub inst: u32,
    /// weights of the 2nd and 3rd corner
    pub v: f32,
    pub w: f32,
}
impl Hit {
    pub fn is_hit(&self) -> bool {
        self.prim != NONE
    }
}

/// A ray in the grid of one hierarchy: what the box test needs, and axes across (u, v) and along (w, in t) the ray for the triangle test
#[derive(Clone, Copy)]
struct Local {
    o: Vec3,
    d: Vec3,
    inv: Vec3,
    u: Vec3,
    v: Vec3,
    w: Vec3,
}
impl Local {
    fn new(o: Vec3, d: Vec3) -> Local {
        let l = d.length();
        let n = d / l;
        let (u, v) = onb(n);
        let safe = |x: f32| if x.abs() < 1e-7 * l { (1e-7 * l).copysign(x) } else { x };
        Local { o, d, inv: vec3(1.0 / safe(d.x), 1.0 / safe(d.y), 1.0 / safe(d.z)), u, v, w: n / l }
    }
}

/// Distance in 9 bits, rounded down: 16 octaves from 1/64 m to 1 km in 32 steps each
#[inline(always)]
fn coarse(t: f32) -> u32 {
    ((t.max(0.015625).to_bits() - 0x3c80_0000) >> 18).min(511)
}

/// Integer hash, the same as pcg3 in render/glsl/common.glsl.js
fn pcg3(v: [u32; 3]) -> [u32; 3] {
    let mut v = v.map(|x| x.wrapping_mul(1_664_525).wrapping_add(1_013_904_223));
    let mix = |v: &mut [u32; 3]| {
        v[0] = v[0].wrapping_add(v[1].wrapping_mul(v[2]));
        v[1] = v[1].wrapping_add(v[2].wrapping_mul(v[0]));
        v[2] = v[2].wrapping_add(v[0].wrapping_mul(v[1]));
    };
    mix(&mut v);
    v = v.map(|x| x ^ x >> 16);
    mix(&mut v);
    v
}
/// Is there a hole between the leaves here? Place in the grid, units per metre, way of the ray in metres; `rtHole` in the shader
fn hole(g: Vec3, k: f32, way: f32) -> bool {
    let p = (g / k).to_array();
    let bent = |i: usize, w: f32| p[i] + 0.021 + 0.021 * (p[(i + 1) % 3] * w + p[(i + 2) % 3] * 37.0).sin();
    let q = [bent(0, 61.0), bent(1, 53.0), bent(2, 67.0)];
    let cell = |size: f32, add: u32| pcg3(q.map(|v| ((v / size) as u32).wrapping_add(add)))[0] >> 24;
    let leaf = if way < 20.0 { 0.035 } else if way < 60.0 { 0.07 } else { 0.14 };
    cell(leaf, 77) < 50 + (cell(0.42, 0) >> 1)
}

pub struct World<'a> {
    pub cells: &'a [Cell],
    pub grid: Grid,
    /// where a ray starts: static hierarchy, top level (0 = absent)
    pub roots: [u32; 2],
    /// foliage has holes, as in the picture (picking treats leaves as closed)
    pub holes: bool,
    /// surfaces count from behind, too
    pub both: bool,
    /// nodes of two cells
    pub wide: bool,
}

/// Triangles of a pair: (t, number of the triangle, weights of the 2nd and 3rd corner)
#[inline(always)]
fn pair_hit(c: &Cell, r: &Local, two_sided: bool, best: f32) -> Option<(f32, u32, f32, f32)> {
    let (v, _) = decode_pair(c);
    let p = v.map(|q| {
        let q = Vec3::from(q.map(|x| x as f32)) * (1.0 / Grid::SUB) - r.o;
        vec3(q.dot(r.u), q.dot(r.v), q.dot(r.w))
    });
    let e = |i: usize, j: usize| p[i].y * p[j].x - p[i].x * p[j].y;
    let (ab, bc, ca, ce, ea) = (e(0, 1), e(1, 2), e(2, 0), e(2, 3), e(3, 0));
    let mut out: Option<(f32, u32, f32, f32)> = None;
    for (k, (a, b, c, i, j)) in [(bc, ca, ab, 1, 2), (ce, ea, -ca, 2, 3)].into_iter().enumerate() {
        let mut det = a + b + c;
        let mut low = a.min(b).min(c);
        if two_sided && det < 0.0 {
            (det, low) = (-det, -a.max(b).max(c));
        }
        if det > 0.0 && low >= -1e-6 * det {
            let t = (a * p[0].z + b * p[i].z + c * p[j].z) / (a + b + c);
            if t > 0.0 && t < out.map_or(best, |o| o.0) {
                out = Some((t, k as u32, b / (a + b + c), c / (a + b + c)));
            }
        }
    }
    out
}

impl World<'_> {
    /// World ray in the static grid
    fn outside(&self, o: Vec3, d: Vec3) -> Local {
        Local::new((o - self.grid.org) * self.grid.s, d * self.grid.s)
    }
    /// Nearest hit before `tmax`; with `any` the first one found, looking through glass and lamps
    pub fn trace(&self, o: Vec3, d: Vec3, tmax: f32, any: bool, s: &mut Stats) -> Hit {
        let mut hit = Hit { t: tmax, prim: NONE, inst: NONE, v: 0.0, w: 0.0 };
        let mut stack = [0u32; STACK];
        let mut sp = 0;
        for r in self.roots {
            if r != 0 {
                stack[sp] = r;
                sp += 1;
            }
        }
        let mut r = self.outside(o, d);
        let (mut inst, mut level) = (NONE, usize::MAX);
        'next: loop {
            // take the nearest entry that is not behind the hit; below `level` the entries belong to the world again
            let mut at = loop {
                if sp == level {
                    r = self.outside(o, d);
                    (inst, level) = (NONE, usize::MAX);
                }
                if sp == 0 {
                    return hit;
                }
                sp -= 1;
                if stack[sp] >> 23 <= coarse(hit.t) {
                    break stack[sp];
                }
            };
            loop {
                let (kind, cell) = (at >> CELL_BITS & 7, at & CELL_MASK);
                let c = &self.cells[cell as usize];
                if kind == NODE {
                    s.nodes += 1;
                    let mut e = if self.wide { self.wide_boxes(cell as usize, &r, hit.t) } else { self.boxes(c, &r, hit.t) };
                    // sorting network: the entry with the smallest distance to the front
                    for (i, j) in [(0, 1), (2, 3), (0, 2), (1, 3), (1, 2)] {
                        if e[j] < e[i] {
                            e.swap(i, j);
                        }
                    }
                    for i in (1..4).rev() {
                        if e[i] != NONE && sp < STACK {
                            stack[sp] = e[i];
                            sp += 1;
                        }
                    }
                    s.stack = s.stack.max(sp as u32);
                    if e[0] == NONE {
                        continue 'next;
                    }
                    at = e[0];
                } else if kind == INSTANCE {
                    s.instances += 1;
                    let f = |i: usize| f32::from_bits(c[i]);
                    let (a, b, y) = (f(0), f(1), f(4));
                    r = Local::new(vec3(a * o.x + b * o.z + f(2), y * o.y + f(5), a * o.z - b * o.x + f(3)), vec3(a * d.x + b * d.z, y * d.y, a * d.z - b * d.x));
                    (inst, level, at) = (cell, sp, c[6]);
                } else {
                    s.pairs += 1;
                    let m = decode_pair(c).1;
                    if !(any && m & (meta::GLASS | meta::LAMP) != 0) {
                        if let Some((t, k, v, w)) = pair_hit(c, &r, self.both || m & meta::TWO_SIDED != 0, hit.t) {
                            if !(self.holes && m & meta::FOLIAGE != 0 && hole(r.o + r.d * t, r.d.length(), t)) {
                                hit = Hit { t, prim: cell * 2 + k, inst, v, w };
                                if any {
                                    return hit;
                                }
                            }
                        }
                    }
                    if kind == 1 {
                        continue 'next;
                    }
                    at = at - (1 << CELL_BITS) + 1; // the other pairs of the leaf
                }
            }
        }
    }
    /// Stack entries of the children that the ray meets before `best`, NONE for the others
    #[inline(always)]
    fn boxes(&self, c: &Cell, r: &Local, best: f32) -> [u32; 4] {
        let org = |a: usize| (c[2 * a] >> 24 | (c[2 * a + 1] >> 24) << 8) as f32;
        let k = [0, 1, 2].map(|a| {
            let step = (1u32 << (c[7] >> (20 + 4 * a) & 15)) as f32;
            let back = (r.inv[a] < 0.0) as usize;
            (step * r.inv[a], (org(a) - r.o[a]) * r.inv[a], c[2 * a + back], c[2 * a + 1 - back])
        });
        std::array::from_fn(|i| {
            let near = |a: usize| (k[a].2 >> (6 * i) & 63) as f32 * k[a].0 + k[a].1;
            let far = |a: usize| (k[a].3 >> (6 * i) & 63) as f32 * k[a].0 + k[a].1;
            let tn = near(0).max(near(1)).max(near(2)).max(0.0);
            let tf = far(0).min(far(1)).min(far(2)).min(best);
            if tn > tf {
                return NONE;
            }
            let m = c[6] >> (8 * i) & 255;
            coarse(tn) << 23 | (m >> 5) << CELL_BITS | ((c[7] & CELL_MASK) + (m & 31))
        })
    }
    /// The same for a wide node: planes as they are, one multiplication each
    #[inline(always)]
    fn wide_boxes(&self, cell: usize, r: &Local, best: f32) -> [u32; 4] {
        let c = [&self.cells[cell], &self.cells[cell + 1]];
        let mut out = [NONE; 4];
        for (i, (rf, b)) in decode_wide(c).enumerate() {
            let (l, h) = ((Vec3::from(b.lo.map(|x| x as f32)) - r.o) * r.inv, (Vec3::from(b.hi.map(|x| x as f32)) - r.o) * r.inv);
            let (tn, tf) = (l.min(h).max_element().max(0.0), l.max(h).min_element().min(best));
            if tn <= tf {
                out[i] = coarse(tn) << 23 | rf;
            }
        }
        out
    }
    /// Corners of a pair in metres, world space
    fn corners(&self, cell: u32, inst: u32) -> [Vec3; 4] {
        let p = decode_pair(&self.cells[cell as usize]).0.map(|q| Vec3::from(q.map(|x| x as f32)) * (1.0 / Grid::SUB));
        if inst == NONE {
            return p.map(|p| self.grid.org + p / self.grid.s);
        }
        let f = |i: usize| f32::from_bits(self.cells[inst as usize][i]);
        let (a, b, k) = (f(0), f(1), f(0) * f(0) + f(1) * f(1));
        p.map(|p| {
            let (x, z) = (p.x - f(2), p.z - f(3));
            vec3((a * x - b * z) / k, (p.y - f(5)) / f(4), (b * x + a * z) / k)
        })
    }
    /// Is it the glowing part of a lamp?
    pub fn lamp(&self, h: &Hit) -> bool {
        decode_pair(&self.cells[(h.prim >> 1) as usize]).1 & meta::LAMP != 0
    }
    /// Corners of the hit triangle in metres and the normal of its front, in world space
    pub fn triangle(&self, h: &Hit) -> ([Vec3; 3], Vec3) {
        let c = self.corners(h.prim >> 1, h.inst);
        let p = if h.prim & 1 == 0 { [c[0], c[1], c[2]] } else { [c[0], c[2], c[3]] };
        (p, (p[1] - p[0]).cross(p[2] - p[0]).normalize_or_zero())
    }
    /// A sphere of radius `r` moves from `o` along the unit vector `d`: distance until it touches something (at most `tmax`), and the direction from the
    /// contact to its centre there (zero = free). Glass counts, foliage does not. Whatever it already overlaps only stops it from going deeper.
    pub fn sweep(&self, o: Vec3, d: Vec3, tmax: f32, r: f32) -> (f32, Vec3) {
        let mut best = (tmax, Vec3::ZERO);
        let mut todo: Vec<(u32, u32)> = self.roots.iter().filter(|&&x| x != 0).map(|&x| (x, NONE)).collect();
        while let Some((at, inst)) = todo.pop() {
            let (kind, cell) = (at >> CELL_BITS & 7, at & CELL_MASK);
            let c = &self.cells[cell as usize];
            match kind {
                INSTANCE => todo.push((c[6], cell)),
                NODE => {
                    // the segment in the grid of this hierarchy, boxes grown by the radius
                    let (p, v, k) = if inst == NONE {
                        ((o - self.grid.org) * self.grid.s, d * self.grid.s, self.grid.s)
                    } else {
                        let f = |i: usize| f32::from_bits(self.cells[inst as usize][i]);
                        (vec3(f(0) * o.x + f(1) * o.z + f(2), f(4) * o.y + f(5), f(0) * o.z - f(1) * o.x + f(3)), vec3(f(0) * d.x + f(1) * d.z, f(4) * d.y, f(0) * d.z - f(1) * d.x), f(4))
                    };
                    let inv = Vec3::ONE / v.map(|x| if x.abs() < 1e-7 * k { 1e-7 * k } else { x });
                    for (e, b) in kids(self.cells, cell, self.wide) {
                        let (l, h) = ((Vec3::from(b.lo.map(|x| x as f32)) - r * k - p) * inv, (Vec3::from(b.hi.map(|x| x as f32)) + r * k - p) * inv);
                        if l.min(h).max_element().max(0.0) <= l.max(h).min_element().min(best.0) {
                            todo.push((e, inst));
                        }
                    }
                }
                _ => {
                    for cell in cell..cell + kind {
                        if decode_pair(&self.cells[cell as usize]).1 & meta::FOLIAGE == 0 {
                            let q = self.corners(cell, inst);
                            for t in [[q[0], q[1], q[2]], [q[0], q[2], q[3]]] {
                                touch(&t, o, d, r, &mut best);
                            }
                        }
                    }
                }
            }
        }
        best
    }
}
/// First contact of a moving sphere with a triangle, both sides
fn touch(t: &[Vec3; 3], o: Vec3, d: Vec3, r: f32, best: &mut (f32, Vec3)) {
    let n = (t[1] - t[0]).cross(t[2] - t[0]);
    if n.length_squared() < 1e-12 {
        return;
    }
    let n = n.normalize();
    let h = n.dot(o - t[0]);
    let (n, h) = if h < 0.0 { (-n, -h) } else { (n, h) };
    let mut hit = |s: f32, contact: Vec3| {
        let to = o + d * s - contact;
        if s < best.0 && to.dot(d) < 0.0 {
            *best = (s.max(0.0), to.normalize_or_zero());
        }
    };
    let near = d.dot(n);
    if near < 0.0 {
        let s = ((h - r) / -near).max(0.0);
        let p = o + d * s;
        let p = p - n * n.dot(p - t[0]);
        if (0..3).all(|i| { let (a, b) = (t[i], t[(i + 1) % 3]); (b - a).cross(p - a).dot((t[1] - t[0]).cross(t[2] - t[0])) >= 0.0 }) {
            return hit(s, p);
        }
    }
    for i in 0..3 {
        // edge as a cylinder, corner as a sphere: smallest s with |o + d s - (a + e u)| = r
        let (a, e) = (t[i], t[(i + 1) % 3] - t[i]);
        let (m, ee) = (o - a, e.length_squared());
        let (md, me, de) = (m.dot(d), m.dot(e), d.dot(e));
        let (qa, qb, qc) = (1.0 - de * de / ee, md - me * de / ee, m.length_squared() - me * me / ee - r * r);
        if qa > 1e-6 && qb * qb >= qa * qc {
            let s = ((-qb - (qb * qb - qa * qc).sqrt()) / qa).max(0.0);
            let u = (me + s * de) / ee;
            if (0.0..=1.0).contains(&u) && (qc <= 0.0 || -qb > 0.0) {
                hit(s, a + e * u);
            }
        }
        let c = m.length_squared() - r * r;
        if md < 0.0 && md * md >= c {
            hit((-md - (md * md - c).sqrt()).max(0.0), a);
        }
    }
}
