//! The traversal of the shaders on the processor, for tests: same order, same arithmetic (`src/gpu/phone/wgsl/trace.wgsl.js`)
use crate::geometry::Geometry;
use rt_core::bvh::Ray;
use rt_core::math::*;
use rt_core::scene::{Instance, Scene, SceneBuilder};
use rt_core::testscene;

#[derive(Default, Clone, Copy, Debug)]
pub struct Work {
    pub nodes: u32,
    pub tris: u32,
    pub insts: u32,
    pub stack: u32,
}
#[derive(Clone, Copy, Debug)]
pub struct Found {
    pub t: f32,
    pub tri: u32,
    #[allow(dead_code)]
    pub inst: u32,
}
const NONE: u32 = u32::MAX;

fn boxes(g: &Geometry, i: u32, o: Vec3, d: Vec3, tmax: f32) -> ([u32; 2], u32) {
    let n = &g.nodes[i as usize];
    let inv = |x: f32| 1.0 / if x.abs() < 1e-12 { 1e-12f32.copysign(x) } else { x };
    let id = vec3(inv(d.x), inv(d.y), inv(d.z));
    let step = vec3(f32::from_bits((n.e[0] as u32) << 23), f32::from_bits((n.e[1] as u32) << 23), f32::from_bits((n.e[2] as u32) << 23)) * id;
    let org = (Vec3::from(n.p) - o) * id;
    let oct = (d.x >= 0.0) as u32 | ((d.y >= 0.0) as u32) << 1 | ((d.z >= 0.0) as u32) << 2;
    let mut hits = 0;
    for s in 0..8 {
        let (mut near, mut far) = (0f32, tmax);
        for a in 0..3 {
            let (l, h) = (n.lo[a][s] as f32 * step[a] + org[a], n.hi[a][s] as f32 * step[a] + org[a]);
            near = near.max(l.min(h));
            far = far.min(l.max(h));
        }
        if near <= far && n.meta[s] != 0 {
            let m = n.meta[s] as u32;
            let inner = m & 24 == 24;
            hits |= (m >> 5) << if inner { (m ^ oct) & 31 } else { m & 31 };
        }
    }
    ([n.child, hits & 0xff00_0000 | n.inner as u32], hits & 0x00ff_ffff)
}
/// corner k of the triangle in place i of the block at `base`
fn corner(g: &Geometry, base: u32, i: u32, k: usize) -> Vec3 {
    let j = g.tris[(base + i) as usize][0] >> (7 * k) & 127;
    let [x, y] = g.tris[(base - 1 - j) as usize];
    vec3((x & 0x1f_ffff) as f32, (x >> 21 | (y & 0x3ff) << 11) as f32, (y >> 10 & 0x1f_ffff) as f32)
}
fn hit(g: &Geometry, base: u32, i: u32, o: Vec3, d: Vec3, tmax: f32) -> Option<f32> {
    let (a, b, c) = (corner(g, base, i, 0) - o, corner(g, base, i, 1) - o, corner(g, base, i, 2) - o);
    let (u, v, w) = (c.cross(b).dot(d), a.cross(c).dot(d), b.cross(a).dot(d));
    if u.min(v).min(w) < 0.0 && u.max(v).max(w) > 0.0 {
        return None;
    }
    let n = (b - a).cross(c - a);
    let k = n.dot(d);
    if k == 0.0 {
        return None;
    }
    let x = n.dot(a) / k;
    (x > 0.0 && x < tmax).then_some(x)
}
pub fn closest(g: &Geometry, r: &Ray, w: &mut Work) -> Option<Found> {
    let mut best = Found { t: r.tmax, tri: NONE, inst: NONE };
    let (mut o, mut d) = (r.org, r.dir);
    let mut stack: Vec<[u32; 2]> = vec![];
    let mut base = 0;
    let mut inst = NONE;
    let mut ng = [g.root, 1 << 31];
    loop {
        let mut tg = [0u32; 2];
        if ng[1] > 0x00ff_ffff {
            let bit = 31 - ng[1].leading_zeros();
            ng[1] &= !(1 << bit);
            if ng[1] > 0x00ff_ffff {
                stack.push(ng);
            }
            let oct = (d.x >= 0.0) as u32 | ((d.y >= 0.0) as u32) << 1 | ((d.z >= 0.0) as u32) << 2;
            let slot = (bit - 24) ^ oct;
            let child = ng[0] + (ng[1] & 255 & ((1 << slot) - 1)).count_ones();
            w.nodes += 1;
            let (a, b) = boxes(g, child, o, d, best.t);
            let prim = g.nodes[child as usize].prim;
            (ng, tg) = (a, [prim, b]);
        } else {
            (tg, ng) = (ng, tg);
        }
        if tg[1] != 0 && inst == NONE {
            let i = 31 - tg[1].leading_zeros();
            tg[1] &= !(1 << i);
            if ng[1] > 0x00ff_ffff {
                stack.push(ng);
            }
            if tg[1] != 0 {
                stack.push(tg);
            }
            let e = &g.entries[(tg[0] + i) as usize];
            let m = |v: Vec3, k: f32| vec3(e[0] * v.x + e[1] * v.y + e[2] * v.z + e[3] * k, e[4] * v.x + e[5] * v.y + e[6] * v.z + e[7] * k, e[8] * v.x + e[9] * v.y + e[10] * v.z + e[11] * k);
            (o, d) = (m(r.org, 1.0), m(r.dir, 0.0));
            inst = e[14].to_bits();
            base = stack.len();
            ng = [e[12].to_bits(), e[13].to_bits()];
            w.insts += 1;
            w.stack = w.stack.max(stack.len() as u32);
            continue;
        }
        while tg[1] != 0 {
            let i = 31 - tg[1].leading_zeros();
            tg[1] &= !(1 << i);
            w.tris += 1;
            if let Some(t) = hit(g, tg[0], i, o, d, best.t) {
                best = Found { t, tri: tg[0] + i, inst };
            }
        }
        w.stack = w.stack.max(stack.len() as u32);
        if ng[1] <= 0x00ff_ffff {
            if inst != NONE && stack.len() == base {
                inst = NONE;
                (o, d) = (r.org, r.dir);
            }
            match stack.pop() {
                Some(x) => ng = x,
                None => break,
            }
        }
    }
    (best.tri != NONE).then_some(best)
}
fn geometry(s: Scene) -> Geometry {
    let mut g = Geometry::new(SceneBuilder::new(s.materials), 0.0);
    for (k, m) in s.meshes.into_iter().enumerate() {
        let copies: Vec<Instance> = s.insts.iter().filter(|i| i.mesh == k as u32).copied().collect();
        g.add(m, &copies);
    }
    g.upper();
    g
}

#[test]
fn same_hits_as_the_engine() {
    let (scene, cam) = testscene::benchmark(256, 144);
    let rays = testscene::ray_sets(&scene, &cam, testscene::SUN);
    let g = geometry(testscene::benchmark(256, 144).0);
    let n = g.records.len() as f64;
    let step = g.insts.iter().map(|i| i[27]).fold(0.0, f32::max);
    println!("grid of {step} m, {} triangles in {} pieces, {} instances, {} entries, depth {}; bytes per triangle: nodes {:.1}, corners and references {:.1}, records 32", g.records.len(), g.pieces(), g.copies.len(), g.entries.len(), g.depth, g.nodes.len() as f64 * 80.0 / n, g.tris.len() as f64 * 8.0 / n);
    for (name, set) in [("primary", &rays.primary), ("incoherent", &rays.incoherent)] {
        let (mut w, mut bad, mut n, mut deepest) = (Work::default(), 0, 0u32, 0);
        for r in set.iter().step_by(3) {
            // the rays start where the engine sees a surface; here it is half a step of the grid away
            let r = &Ray::segment(r.org + r.dir * 1e-3, r.dir, r.tmax);
            let a = scene.closest(r);
            let mut one = Work::default();
            let b = closest(&g, r, &mut one);
            deepest = deepest.max(one.stack);
            (w.nodes, w.tris, w.insts) = (w.nodes + one.nodes, w.tris + one.tris, w.insts + one.insts);
            n += 1;
            let same = match b {
                None => !a.is_hit(),
                Some(b) => {
                    let record = g.tris[b.tri as usize][1] & 0xff_ffff;
                    a.is_hit() && (b.t - a.t).abs() < 1e-4 * a.t + 8.0 * step && record < g.records.len() as u32
                }
            };
            bad += !same as u32;
        }
        println!("{name}: {n} rays, {bad} differ, per ray {:.1} nodes, {:.1} triangles, {:.2} instances, stack {deepest}", w.nodes as f32 / n as f32, w.tris as f32 / n as f32, w.insts as f32 / n as f32);
        // corners lie on a grid here: rays that graze an edge may go by
        assert!((bad as f32) < 5e-4 * n as f32, "{bad} of {n}");
        assert!(deepest <= g.depth);
    }
}
