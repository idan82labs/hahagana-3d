//! The traversal of the shaders on the processor, for tests: same order, same arithmetic (`src/gpu/wgsl/trace.wgsl.js`)
use crate::geometry::{Geometry, Kinds};
use rt_core::bvh::Ray;
use rt_core::math::*;
use rt_core::scene::Scene;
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
fn corner(t: &[u32; 12], k: usize) -> Vec3 {
    vec3(f32::from_bits(t[k * 4]), f32::from_bits(t[k * 4 + 1]), f32::from_bits(t[k * 4 + 2]))
}
fn hit(g: &Geometry, i: u32, o: Vec3, d: Vec3, tmax: f32) -> Option<f32> {
    let t = &g.tris[i as usize];
    let (a, b, c) = (corner(t, 0) - o, corner(t, 1) - o, corner(t, 2) - o);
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
            if let Some(t) = hit(g, tg[0] + i, o, d, best.t) {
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
fn geometry(s: &Scene) -> Geometry {
    let l = &s.materials.list;
    Geometry::new(s, &Kinds { hidden: &|_| false, cut: &|_| false, see_through: &|i| l[i].glass.is_some_and(|g| !g.is_opaque()), lamp: &|i| l[i].is_emissive() })
}

#[test]
fn same_hits_as_the_engine() {
    let (scene, cam) = testscene::benchmark(256, 144);
    let g = geometry(&scene);
    let rays = testscene::ray_sets(&scene, &cam, testscene::SUN);
    println!("{} triangles, {} in leaves, {} nodes ({:.1} bytes per triangle), depth {}, {} entries for {} instances", g.prims.len(), g.tris.len(), g.nodes.len(), (g.nodes.len() * 80) as f64 / g.prims.len() as f64, g.depth, g.entries.len(), scene.insts.len());
    for (name, set) in [("primary", &rays.primary), ("incoherent", &rays.incoherent)] {
        let (mut w, mut bad, mut n, mut deepest) = (Work::default(), 0, 0u32, 0);
        for r in set.iter().step_by(3) {
            let a = scene.closest(r);
            let mut one = Work::default();
            let b = closest(&g, r, &mut one);
            deepest = deepest.max(one.stack);
            (w.nodes, w.tris, w.insts) = (w.nodes + one.nodes, w.tris + one.tris, w.insts + one.insts);
            n += 1;
            let same = match b {
                None => !a.is_hit(),
                Some(b) => {
                    let prim = g.tris[b.tri as usize][3] & 0xff_ffff;
                    a.is_hit() && (b.t - a.t).abs() < 1e-4 * a.t + 1e-4 && prim < g.prims.len() as u32
                }
            };
            bad += !same as u32;
        }
        println!("{name}: {n} rays, {bad} differ, per ray {:.1} nodes, {:.1} triangles, {:.2} instances, stack {deepest}", w.nodes as f32 / n as f32, w.tris as f32 / n as f32, w.insts as f32 / n as f32);
        assert!((bad as f32) < 2e-5 * n as f32 + 1.0, "{bad} of {n}");
        assert!(deepest <= g.depth);
    }
}
