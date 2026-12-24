//! Many-light sampling: a bounding volume hierarchy over all emissive triangles with bounds on power, position and orientation
//! (Conty Estévez & Kulla 2018; bounds as in PBRT-v4), collapsed to N-wide nodes whose children are weighed with one SIMD evaluation.
//! Nearby triangles are sampled by solid angle (Peters 2021), distant ones by area.
use crate::material::beam_gain;
use crate::math::*;
use crate::scene::Scene;
use crate::simd::Lanes;
use std::f32::consts::{PI, TAU};

#[cfg(target_feature = "avx2")]
type V = crate::simd::F32x8;
#[cfg(not(target_feature = "avx2"))]
type V = crate::simd::F32x4;
/// children of a node of the light tree
pub const N: usize = V::N;
pub const BITS: u32 = N.trailing_zeros();

/// Emissive triangle in world space
#[derive(Clone, Copy, Debug)]
pub struct Light {
    pub p: Vec3,
    pub e1: Vec3,
    pub e2: Vec3,
    /// unit normal; light leaves on this side (both sides if `two_sided`)
    pub n: Vec3,
    pub area: f32,
    /// dimmed radiance, kilonits; in direction `d` it is `radiance_to(d)`
    pub radiance: Vec3,
    /// see `Material::beam`
    pub beam: f32,
    pub two_sided: bool,
    pub channel: u8,
    pub office: u16,
}
impl Light {
    pub fn flux(&self) -> f32 {
        luminance(self.radiance) * self.area * PI * if self.two_sided { 2.0 } else { 1.0 }
    }
    /// radiance that arrives along `dir` (unit, towards the lamp)
    #[inline(always)]
    pub fn radiance_to(&self, dir: Vec3) -> Vec3 {
        if self.beam == 1.0 { self.radiance } else { self.radiance * beam_gain(self.beam, self.n.dot(dir).abs()) }
    }
    /// far away: area sampling is as good and cheaper
    #[inline(always)]
    fn is_small(&self, p: Vec3) -> bool {
        let c = self.p + (self.e1 + self.e2) * (1.0 / 3.0) - p;
        self.e1.length_squared().max(self.e2.length_squared()).max((self.e1 - self.e2).length_squared()) < 0.04 * c.length_squared()
    }
    /// solid angle density of `sample` for a point of the triangle in direction `dir` (unit) at distance `dist`
    #[inline]
    pub fn pdf(&self, p: Vec3, dir: Vec3, dist: f32) -> f32 {
        if self.is_small(p) {
            let c = self.n.dot(dir).abs();
            if c > 1e-6 { dist * dist / (c * self.area) } else { 0.0 }
        } else {
            let s = SphTri::new(self, p).solid_angle;
            if s > 1e-7 { 1.0 / s } else { 0.0 }
        }
    }
    /// (direction, distance, solid angle pdf)
    #[inline]
    pub fn sample(&self, p: Vec3, u: Vec2) -> Option<(Vec3, f32, f32)> {
        if self.is_small(p) {
            // uniform barycentrics without a square root (Heitz 2019): keeps the points stratified
            let (mut b1, mut b2) = (u.x, u.y);
            if b2 > b1 {
                b1 *= 0.5;
                b2 -= b1;
            } else {
                b2 *= 0.5;
                b1 -= b2;
            }
            let d = self.p + self.e1 * b1 + self.e2 * b2 - p;
            let d2 = d.length_squared();
            let dist = d2.sqrt();
            let dir = d / dist;
            let c = -self.n.dot(dir);
            if (c < 1e-6 && !self.two_sided) || c.abs() < 1e-6 || d2 == 0.0 {
                return None;
            }
            Some((dir, dist, d2 / (c.abs() * self.area)))
        } else {
            let h = self.n.dot(self.p - p); // distance to the plane, negative on the emitting side
            if (h > -1e-6 && !self.two_sided) || h == 0.0 {
                return None;
            }
            let s = SphTri::new(self, p);
            if s.solid_angle.is_nan() || s.solid_angle < 1e-7 {
                return None;
            }
            let dir = s.sample(u);
            let c = self.n.dot(dir);
            let dist = h / c;
            (dist > 0.0 && dist.is_finite()).then_some((dir, dist, 1.0 / s.solid_angle))
        }
    }
}

/// Spherical triangle, sampled uniformly by solid angle. After C. Peters, "BRDF Importance Sampling for Polygonal Lights" (2021), section on solid angle sampling.
struct SphTri {
    v: [Vec3; 3],
    g: [f32; 3],
    solid_angle: f32,
}
impl SphTri {
    #[inline(always)]
    fn new(l: &Light, p: Vec3) -> SphTri {
        let q = l.p - p;
        let v = [q.normalize(), (q + l.e1).normalize(), (q + l.e2).normalize()];
        // |det| from edge vectors: no cancellation for small or thin triangles
        let g0 = v[0].dot((v[1] - v[0]).cross(v[2] - v[0])).abs();
        let g1 = v[0].dot(v[2]) + v[1].dot(v[2]);
        let g2 = 1.0 + v[0].dot(v[1]);
        SphTri { v, g: [g0, g1, g2], solid_angle: 2.0 * fast_atan2(g0, g1 + g2) }
    }
    #[inline(always)]
    fn sample(&self, u: Vec2) -> Vec3 {
        let [v0, v1, v2] = self.v;
        let (s, c) = sincos_tau(u.x * self.solid_angle * (0.5 / TAU));
        // third vertex of the sub-triangle v0, v1, w that has the fraction u.x of the area
        let o = v0 * (self.g[0] * c - self.g[1] * s) + v2 * (self.g[2] * s);
        let w = o * (2.0 * v0.dot(o) / o.length_squared().max(1e-30)) - v0;
        let s2 = v1.dot(w);
        let s = lerp(1.0, s2, u.y);
        let den = 1.0 - s2 * s2;
        let t = if den > 1e-7 { ((1.0 - s * s) / den).max(0.0).sqrt() } else { u.y };
        (v1 * (s - t * s2) + w * t).normalize_or(v1)
    }
}

// ------------------------------------------------------------------------------------------------- bounds
#[derive(Clone, Copy, Debug)]
struct Bounds {
    b: Aabb,
    phi: f32,
    /// cone of normals
    axis: Vec3,
    cos_o: f32,
}
impl Bounds {
    const EMPTY: Bounds = Bounds { b: Aabb::EMPTY, phi: 0.0, axis: Vec3::ZERO, cos_o: 1.0 };
    fn of(l: &Light) -> Bounds {
        let mut b = Aabb::EMPTY;
        [l.p, l.p + l.e1, l.p + l.e2].into_iter().for_each(|q| b.grow(q));
        Bounds { b, phi: l.flux(), axis: l.n, cos_o: if l.two_sided { -1.0 } else { 1.0 } }
    }
    fn union(self, o: Bounds) -> Bounds {
        if self.phi == 0.0 {
            return o;
        }
        if o.phi == 0.0 {
            return self;
        }
        let (axis, cos_o) = cone_union((self.axis, self.cos_o), (o.axis, o.cos_o));
        Bounds { b: self.b.union(o.b), phi: self.phi + o.phi, axis, cos_o }
    }
    /// surface area orientation heuristic
    fn cost(&self, axis: usize) -> f32 {
        if self.phi == 0.0 {
            return 0.0;
        }
        let e = self.b.extent();
        let kr = max3(e) / e[axis].max(1e-6);
        let o = self.cos_o.clamp(-1.0, 1.0).acos();
        let w = (o + PI / 2.0).min(PI);
        let s = (1.0 - self.cos_o * self.cos_o).max(0.0).sqrt();
        let m = TAU * (1.0 - self.cos_o) + PI / 2.0 * (2.0 * w * s - (o - 2.0 * w).cos() - 2.0 * o * s + self.cos_o);
        self.phi * m * kr.min(1e4) * (self.b.area() + 1e-6 * sq(max3(e)) + 1e-12)
    }
}
fn cone_union(a: (Vec3, f32), b: (Vec3, f32)) -> (Vec3, f32) {
    if a.1 <= -1.0 || b.1 <= -1.0 {
        return (Vec3::Y, -1.0);
    }
    let (ta, tb) = (a.1.min(1.0).acos(), b.1.min(1.0).acos());
    let td = a.0.dot(b.0).clamp(-1.0, 1.0).acos();
    if (td + tb).min(PI) <= ta {
        return a;
    }
    if (td + ta).min(PI) <= tb {
        return b;
    }
    let to = 0.5 * (ta + td + tb);
    if to >= PI {
        return (Vec3::Y, -1.0);
    }
    let r = a.0.cross(b.0);
    if r.length_squared() < 1e-12 {
        return (Vec3::Y, -1.0);
    }
    // turn a's axis towards b's
    let q = glam::Quat::from_axis_angle(r.normalize(), to - ta);
    ((q * a.0).normalize(), (to + 1e-3).min(PI).cos())
}

// ------------------------------------------------------------------------------------------------- tree
#[derive(Clone, Copy)]
#[repr(C, align(32))]
pub struct Node {
    pub c: [[f32; N]; 3],
    /// squared radius of the bounding sphere
    pub r2: [f32; N],
    /// cone of the directions they shine to
    pub axis: [[f32; N]; 3],
    pub cos_o: [f32; N],
    pub sin_o: [f32; N],
    pub phi: [f32; N],
    /// node, or `LEAF` | index in `Lights::list`; `NONE` = empty
    pub child: [u32; N],
}
pub const LEAF: u32 = 1 << 31;
pub const NONE: u32 = u32::MAX;

#[inline(always)]
fn cos_sub(sa: V, ca: V, sb: V, cb: V) -> V {
    // cos(max(0, a - b))
    V::select(cb.lt(ca), V::splat(1.0), ca.mul_add(cb, sa.mul(sb)))
}
impl Node {
    /// Estimated contribution of every child at `p`: an upper bound of flux * cos / d². `n` = 0: receiver without orientation.
    #[inline(always)]
    fn importance(&self, p: Vec3, n: Vec3) -> ([f32; N], f32) {
        unsafe {
            let (zero, one) = (V::splat(0.0), V::splat(1.0));
            let ld = |a: &[f32; N]| V::load(a.as_ptr());
            let (dx, dy, dz) = (ld(&self.c[0]).sub(V::splat(p.x)), ld(&self.c[1]).sub(V::splat(p.y)), ld(&self.c[2]).sub(V::splat(p.z)));
            let d2 = dx.mul_add(dx, dy.mul_add(dy, dz.mul(dz))).max_acc(V::splat(1e-12));
            let id = one.div(d2.sqrt());
            let r2 = ld(&self.r2);
            let inside = d2.le(r2);
            let sb2 = r2.mul(id).mul(id).min_acc(one);
            let (sb, cb) = (sb2.sqrt(), one.sub(sb2).sqrt());
            let sin = |c: V| one.sub(c.mul(c)).max_acc(zero).sqrt();
            // emitter side: angle between the axis and the direction to p, minus cone, minus extent
            let cw = zero.sub(dx.mul_add(ld(&self.axis[0]), dy.mul_add(ld(&self.axis[1]), dz.mul(ld(&self.axis[2])))).mul(id));
            let cx = cos_sub(sin(cw), cw, ld(&self.sin_o), ld(&self.cos_o));
            let ce = V::select(inside, one, cos_sub(sin(cx), cx, sb, cb));
            // receiver side
            let ci = dx.mul_add(V::splat(n.x), dy.mul_add(V::splat(n.y), dz.mul(V::splat(n.z)))).mul(id);
            let cr = V::select(inside, one, cos_sub(sin(ci), ci, sb, cb));
            let cr = if n == Vec3::ZERO { one } else { cr };
            let far = d2.max_acc(r2.mul(V::splat(0.25)));
            let i = ld(&self.phi).mul(ce.max_acc(zero)).mul(cr.max_acc(zero)).div(far);
            let mut o = [0f32; N];
            i.store(o.as_mut_ptr());
            let s = o.iter().sum();
            (o, s)
        }
    }
}

pub struct LightSample {
    pub light: u32,
    pub dir: Vec3,
    pub dist: f32,
    pub radiance: Vec3,
    /// solid angle density including the probability of choosing this triangle
    pub pdf: f32,
}
/// Importances of the root's children, see `Lights::root`
pub struct Root {
    imp: [f32; N],
    /// upper bound of the unoccluded irradiance (kilolux) of all lamps, roughly
    pub irradiance: f32,
}

/// All lamps of a scene. Rebuild after changing `Scene::lamps`, `office_dim` or instance transforms.
#[derive(Default)]
pub struct Lights {
    pub list: Vec<Light>,
    pub nodes: Vec<Node>,
    /// child index per level, `BITS` bits each
    pub trail: Vec<u64>,
    /// instance -> first entry in `slot`, prim -> light + 1
    pub first: Vec<u32>,
    pub slot: Vec<u32>,
    pub flux: f32,
}

impl Lights {
    pub fn new(s: &Scene) -> Lights {
        let mut l = Lights { first: vec![NONE; s.insts.len()], ..Default::default() };
        let emissive: Vec<bool> = s.meshes.iter().map(|m| m.mat.iter().any(|&k| s.materials.list[(k & !crate::scene::CLOSED) as usize].is_emissive())).collect();
        for (i, inst) in s.insts.iter().enumerate() {
            if !emissive[inst.mesh as usize] {
                continue;
            }
            let mesh = &s.meshes[inst.mesh as usize];
            l.first[i] = l.slot.len() as u32;
            for (k, t) in mesh.tris.iter().enumerate() {
                let mat = mesh.mat[k] & !crate::scene::CLOSED;
                let m = &s.materials.list[mat as usize];
                let mut id = 0;
                if m.is_emissive() {
                    let office = if inst.office != 0 { inst.office } else { (mesh.verts[t[0] as usize].ext & ((1 << crate::scene::OFFICE_BITS) - 1)) as u16 };
                    let q = mesh.tri(k as u32).map(|p| inst.xf.transform_point3(p));
                    let (mut e1, mut e2) = (q[1] - q[0], q[2] - q[0]);
                    if inst.xf.matrix3.determinant() < 0.0 {
                        std::mem::swap(&mut e1, &mut e2);
                    }
                    let c = e1.cross(e2);
                    let radiance = s.emission(mat, office, true);
                    if c.length_squared() > 1e-20 && luminance(radiance) > 0.0 {
                        l.list.push(Light { p: q[0], e1, e2, n: c.normalize(), area: 0.5 * c.length(), radiance, beam: m.beam, two_sided: m.flags & crate::material::flag::TWO_SIDED != 0, channel: m.channel, office });
                        id = l.list.len() as u32;
                    }
                }
                l.slot.push(id);
            }
        }
        l.build();
        l
    }
    pub fn from_list(list: Vec<Light>) -> Lights {
        let mut l = Lights { list, ..Default::default() };
        l.build();
        l
    }
    pub fn is_empty(&self) -> bool {
        self.list.is_empty()
    }
    pub fn bytes(&self) -> usize {
        self.nodes.len() * size_of::<Node>() + self.list.len() * (size_of::<Light>() + 8) + self.slot.len() * 4
    }

    fn build(&mut self) {
        self.flux = self.list.iter().map(|l| l.flux()).sum();
        self.trail = vec![0; self.list.len()];
        if self.list.is_empty() {
            return;
        }
        struct Bin {
            b: Bounds,
            /// index of the first child (second = +1) or LEAF | light
            c: u32,
        }
        let mut items: Vec<(Bounds, Vec3, u32)> = self.list.iter().enumerate().map(|(i, l)| { let b = Bounds::of(l); (b, b.b.center(), i as u32) }).collect();
        let n_items = items.len();
        let mut tree: Vec<Bin> = vec![Bin { b: Bounds::EMPTY, c: 0 }];
        let mut todo = vec![(0usize, 0usize, n_items)];
        while let Some((at, a, b)) = todo.pop() {
            let it = &mut items[a..b];
            let all = it.iter().fold(Bounds::EMPTY, |s, x| s.union(x.0));
            tree[at].b = all;
            if it.len() == 1 {
                tree[at].c = LEAF | it[0].2;
                continue;
            }
            const K: usize = 12;
            let mut cb = Aabb::EMPTY;
            it.iter().for_each(|x| cb.grow(x.1));
            let mut best = (f32::INFINITY, 0, 0);
            for ax in 0..3 {
                let e = cb.extent()[ax];
                if e <= 0.0 {
                    continue;
                }
                let mut bins = [Bounds::EMPTY; K];
                for x in it.iter() {
                    let k = (((x.1[ax] - cb.lo[ax]) / e * K as f32) as usize).min(K - 1);
                    bins[k] = bins[k].union(x.0);
                }
                let mut right = [0f32; K];
                let mut acc = Bounds::EMPTY;
                for k in (1..K).rev() {
                    acc = acc.union(bins[k]);
                    right[k] = acc.cost(ax);
                }
                acc = Bounds::EMPTY;
                for k in 1..K {
                    acc = acc.union(bins[k - 1]);
                    let c = acc.cost(ax) + right[k];
                    if acc.phi > 0.0 && right[k] > 0.0 && c < best.0 {
                        best = (c, ax, k);
                    }
                }
            }
            let mut mid = 0;
            if best.0.is_finite() {
                let (ax, k, e) = (best.1, best.2, cb.extent()[best.1]);
                for i in 0..it.len() {
                    if (((it[i].1[ax] - cb.lo[ax]) / e * K as f32) as usize).min(K - 1) < k {
                        it.swap(i, mid);
                        mid += 1;
                    }
                }
            }
            if mid == 0 || mid == it.len() {
                mid = it.len() / 2; // coincident lights
            }
            let c = tree.len();
            tree[at].c = c as u32;
            tree.push(Bin { b: Bounds::EMPTY, c: 0 });
            tree.push(Bin { b: Bounds::EMPTY, c: 0 });
            todo.push((c, a, a + mid));
            todo.push((c + 1, a + mid, b));
        }
        // collapse: open the most powerful inner child until the node is full
        let mut jobs = vec![(0u32, 0usize, 0u64, 0u32)]; // binary node, wide node, trail, level
        self.nodes.push(Node::empty());
        while let Some((bin, at, trail, level)) = jobs.pop() {
            let mut kids: Vec<u32> = if tree[bin as usize].c & LEAF != 0 { vec![bin] } else { vec![tree[bin as usize].c, tree[bin as usize].c + 1] };
            while kids.len() < N {
                let Some(k) = (0..kids.len()).filter(|&k| tree[kids[k] as usize].c & LEAF == 0).max_by(|&a, &b| tree[kids[a] as usize].b.phi.total_cmp(&tree[kids[b] as usize].b.phi)) else { break };
                let c = tree[kids[k] as usize].c;
                kids[k] = c;
                kids.push(c + 1);
            }
            for (k, &b) in kids.iter().enumerate() {
                let t = &tree[b as usize];
                let tr = trail | (k as u64) << (BITS * level);
                let child = if t.c & LEAF != 0 {
                    self.trail[(t.c & !LEAF) as usize] = tr;
                    t.c
                } else {
                    assert!(BITS * (level + 1) < 60, "light tree too deep");
                    self.nodes.push(Node::empty());
                    let w = self.nodes.len() - 1;
                    jobs.push((b, w, tr, level + 1));
                    w as u32
                };
                let nd = &mut self.nodes[at];
                let c = t.b.b.center();
                for a in 0..3 {
                    nd.c[a][k] = c[a];
                    nd.axis[a][k] = t.b.axis[a];
                }
                nd.r2[k] = 0.25 * t.b.b.extent().length_squared();
                nd.cos_o[k] = t.b.cos_o;
                nd.sin_o[k] = (1.0 - sq(t.b.cos_o)).max(0.0).sqrt();
                nd.phi[k] = t.b.phi;
                nd.child[k] = child;
            }
        }
    }

    /// First step of `sample`: weighs the root's children. Lets the caller compare the lamps with sun and sky before choosing.
    #[inline]
    pub fn root(&self, p: Vec3, n: Vec3) -> Root {
        match self.nodes.first() {
            Some(r) => {
                let (imp, s) = r.importance(p, n);
                Root { imp, irradiance: s / PI }
            }
            None => Root { imp: [0.0; N], irradiance: 0.0 },
        }
    }
    /// Choose a lamp for a receiver at `p` with normal `n` (zero vector: light from both sides) and a point on it
    #[inline]
    pub fn sample(&self, p: Vec3, n: Vec3, root: &Root, uc: f32, u: Vec2) -> Option<LightSample> {
        let (mut imp, mut sum) = (root.imp, root.irradiance * PI);
        let (mut node, mut pmf, mut uc) = (0usize, 1f32, uc);
        let id = loop {
            if sum.is_nan() || sum <= 0.0 {
                return None;
            }
            let mut x = uc * sum;
            let mut k = usize::MAX;
            for (i, &v) in imp.iter().enumerate() {
                if v > 0.0 {
                    k = i;
                    if x < v {
                        break;
                    }
                    x -= v;
                }
            }
            if k == usize::MAX {
                return None;
            }
            uc = (x / imp[k]).clamp(0.0, ONE_MINUS_EPS);
            pmf *= imp[k] / sum;
            let c = self.nodes[node].child[k];
            if c & LEAF != 0 {
                break c & !LEAF;
            }
            node = c as usize;
            (imp, sum) = self.nodes[node].importance(p, n);
        };
        let l = &self.list[id as usize];
        let (dir, dist, pdf) = l.sample(p, u)?;
        Some(LightSample { light: id, dir, dist, radiance: l.radiance_to(dir), pdf: pdf * pmf })
    }
    /// Probability of choosing light `id` at (p, n)
    pub fn pmf(&self, p: Vec3, n: Vec3, id: u32) -> f32 {
        let mut t = self.trail[id as usize];
        let (mut node, mut pmf) = (0usize, 1f32);
        loop {
            let (imp, sum) = self.nodes[node].importance(p, n);
            let k = (t & (N as u64 - 1)) as usize;
            if imp[k] <= 0.0 || sum <= 0.0 {
                return 0.0;
            }
            pmf *= imp[k] / sum;
            let c = self.nodes[node].child[k];
            if c & LEAF != 0 {
                return pmf;
            }
            node = c as usize;
            t >>= BITS;
        }
    }
    /// Light index of a triangle, if it is a lamp that is on
    #[inline]
    pub fn of_hit(&self, inst: u32, prim: u32) -> Option<u32> {
        let f = *self.first.get(inst as usize)?;
        if f == NONE { None } else { self.slot[(f + prim) as usize].checked_sub(1) }
    }
    /// Density with which `sample` at (p, n) would have produced this hit
    #[inline]
    pub fn pdf(&self, p: Vec3, n: Vec3, id: u32, dir: Vec3, dist: f32) -> f32 {
        let q = self.list[id as usize].pdf(p, dir, dist);
        if q > 0.0 { q * self.pmf(p, n, id) } else { 0.0 }
    }
}
impl Node {
    fn empty() -> Node {
        Node { c: [[0.0; N]; 3], r2: [0.0; N], axis: [[0.0; N]; 3], cos_o: [1.0; N], sin_o: [0.0; N], phi: [0.0; N], child: [NONE; N] }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::sampler::Sampler;
    use crate::testscene::Rng;
    fn light(p: [Vec3; 3], l: f32, two_sided: bool) -> Light {
        let (e1, e2) = (p[1] - p[0], p[2] - p[0]);
        let c = e1.cross(e2);
        Light { p: p[0], e1, e2, n: c.normalize(), area: 0.5 * c.length(), radiance: Vec3::splat(l), beam: 1.0, two_sided, channel: 0, office: 0 }
    }
    #[test]
    fn solid_angle_sampling_is_uniform_and_inside() {
        let mut r = Rng::new(21);
        for k in 0..300 {
            // from fat to very thin triangles (LED strips), near and far
            let s = [1.0, 0.02, 3.0][k % 3];
            let a = r.v3() * 2.0 - Vec3::ONE;
            let e1 = (r.v3() - Vec3::splat(0.5)) * s;
            let e2 = if k % 2 == 0 { (r.v3() - Vec3::splat(0.5)) * s } else { e1 * r.f() + (r.v3() - Vec3::splat(0.5)) * 0.03 };
            let l = light([a, a + e1, a + e2], 1.0, true);
            let p = a + uniform_sphere(r.v2()) * r.range(0.15, 2.0);
            if l.is_small(p) || l.area < 1e-5 || l.n.dot(l.p - p).abs() < 0.02 {
                continue;
            }
            // integral of a smooth function over the light, by solid angle and by area
            let g = |d: Vec3| 1.5 + d.x + 0.5 * d.y * d.z;
            let (mut i1, mut i2) = (0f64, 0f64);
            let n = 1 << 14;
            for j in 0..n {
                let mut q = Sampler::sequence(k as u32, j, 5);
                let u = q.next_2d();
                let (d, t, pdf) = l.sample(p, u).unwrap();
                // distance outside the triangle's edges, metres (f64: the triangles are thin)
                let f = |v: Vec3| [v.x as f64, v.y as f64, v.z as f64];
                let (e1, e2, o) = (f(l.e1), f(l.e2), f(p + d * t - l.p));
                let dot = |a: [f64; 3], b: [f64; 3]| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
                let (d11, d12, d22, h1, h2) = (dot(e1, e1), dot(e1, e2), dot(e2, e2), dot(o, e1), dot(o, e2));
                let det = d11 * d22 - d12 * d12;
                let (b1, b2) = ((h1 * d22 - h2 * d12) / det, (h2 * d11 - h1 * d12) / det);
                let width = det.sqrt() / d11.max(d22).sqrt(); // height over the longest edge
                let out = (-b1).max(-b2).max(b1 + b2 - 1.0) * width;
                assert!(out < 1e-4, "{k}: {b1} {b2} {out}");
                assert!((l.pdf(p, d, t) / pdf - 1.0).abs() < 1e-3);
                i1 += (g(d) / pdf) as f64 / n as f64;
                let (u1, u2) = if u.x + u.y > 1.0 { (1.0 - u.x, 1.0 - u.y) } else { (u.x, u.y) };
                let v = l.p + l.e1 * u1 + l.e2 * u2 - p;
                let d = v.normalize();
                i2 += (g(d) * l.n.dot(d).abs() / v.length_squared() * l.area) as f64 / n as f64;
            }
            assert!((i1 / i2 - 1.0).abs() < 0.02, "{k}: {i1} {i2}");
        }
    }
    #[test]
    fn tree_probabilities_match_samples_and_importance_finds_the_right_lamps() {
        let mut r = Rng::new(77);
        let mut v = vec![];
        for i in 0..3000 {
            // ceiling panels on several floors plus strips in all directions
            let c = vec3(r.range(-30.0, 30.0), (i % 6) as f32 * 4.0 + 2.9, r.range(-15.0, 15.0));
            let (a, b) = if i % 3 == 0 { (r.v3() - Vec3::splat(0.5), (r.v3() - Vec3::splat(0.5)) * 0.1) } else { (vec3(0.6, 0.0, 0.0), vec3(0.0, 0.0, 0.6)) };
            v.push(light([c, c + a, c + b], r.range(0.5, 5.0), i % 50 == 0));
        }
        let l = Lights::from_list(v);
        for k in 0..60 {
            let p = vec3(r.range(-30.0, 30.0), r.range(0.0, 24.0), r.range(-15.0, 15.0));
            let n = if k % 4 == 0 { Vec3::ZERO } else { uniform_sphere(r.v2()) };
            // the pmf sums to one, less the cases in which a node looks promising but none of its children is
            let sum: f32 = (0..l.list.len() as u32).map(|i| l.pmf(p, n, i)).sum();
            assert!(sum < 1.0005, "{sum}");
            // the estimate of the irradiance is unbiased: compare with the sum over all lamps
            let f = |d: Vec3, l: &Light, dist: f32| if n == Vec3::ZERO { 1.0 } else { n.dot(d).max(0.0) } * if l.n.dot(d) < 0.0 || l.two_sided { l.radiance.x } else { 0.0 } * if dist > 0.0 { 1.0 } else { 0.0 };
            let mut exact = 0f64;
            for q in &l.list {
                for j in 0..64 {
                    if let Some((d, t, pdf)) = q.sample(p, Sampler::sequence(1, j, 3).next_2d()) {
                        exact += (f(d, q, t) / pdf) as f64 / 64.0;
                    }
                }
            }
            let (mut e, mut e2) = (0f64, 0f64);
            let m = 1 << 14;
            for j in 0..m {
                let mut s = Sampler::sequence(9, j, k);
                let root = l.root(p, n);
                if let Some(q) = l.sample(p, n, &root, s.next_1d(), s.next_2d()) {
                    let x = (f(q.dir, &l.list[q.light as usize], q.dist) / q.pdf) as f64;
                    assert!((l.pdf(p, n, q.light, q.dir, q.dist) / q.pdf - 1.0).abs() < 2e-3);
                    e += x / m as f64;
                    e2 += x * x / m as f64;
                }
            }
            let sigma = ((e2 - e * e).max(0.0) / m as f64).sqrt();
            assert!((e - exact).abs() < 4.0 * sigma + 0.01 * exact, "{k}: {e} {exact} +- {sigma}");
            // one sample is a good estimate wherever the lamps matter
            assert!(exact < 0.2 || (e2 / (e * e)).sqrt() < 3.5, "importance is poor: relative rms {} at E = {exact}", (e2 / (e * e)).sqrt());
        }
    }
}
