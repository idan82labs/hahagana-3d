//! `rt-bake kernels`: development benchmark of node width, pack width and pre-splitting on the standard scene. The winner is set in rt-core/src/bvh/mod.rs.
use crate::bench::rate;
use rt_core::bvh::wide::{Blas, BlasCfg, Hit, Opaque, Prep};
use rt_core::bvh::Ray;
use rt_core::simd::{F32x4, F32x8, Lanes};
use rt_core::testscene::*;
use std::hint::black_box;
use std::time::Instant;

fn run<V: Lanes, T: Lanes, const N: usize, const W: usize>(s: &Soup, split: f32, r: &RaySets) {
    let t = Instant::now();
    let b = Blas::<N, W>::build(s.i.len(), |i| s.tri(i), |_| 0, BlasCfg { split, ..Default::default() });
    let secs = t.elapsed().as_secs_f32();
    let closest = |set: &[Ray]| {
        rate(set.len(), || {
            for r in set {
                let mut h = Hit::new(f32::INFINITY);
                b.closest::<V, T>(&Prep::new(r.org, r.dir, 0.0), b.tree.root, 0, &mut h, &mut Opaque);
                black_box(h.t);
            }
        })
    };
    let any = |set: &[Ray]| rate(set.len(), || { black_box(set.iter().filter(|r| b.any::<V, T>(&Prep::new(r.org, r.dir, 0.0), b.tree.root, 0, f32::INFINITY, &mut Opaque)).count()); });
    println!("BVH{N} packs of {W}, split {split}:  primary {:.2}  incoherent {:.2}  shadow {:.2} Mrays/s   ({} nodes, {} packs, {:.0} MB, {secs:.1} s)", closest(&r.primary), closest(&r.incoherent), any(&r.shadow), b.tree.nodes.len(), b.packs.len(), b.bytes() as f32 / 1e6);
}

pub fn main() {
    let s = block();
    let (scene, cam) = benchmark(512, 288);
    let r = ray_sets(&scene, &cam, SUN);
    println!("{} triangles, single thread", s.i.len());
    for split in [0.0, 0.3] {
        run::<F32x4, F32x4, 4, 4>(&s, split, &r);
        run::<F32x8, F32x4, 8, 4>(&s, split, &r);
        run::<F32x8, F32x8, 8, 8>(&s, split, &r);
    }
}
