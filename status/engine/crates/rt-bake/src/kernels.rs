//! Development benchmark: node width / pack width / build parameters on one merged mesh.
use rt_core::bvh::wide::{Blas, BlasCfg, Hit, Opaque, Prep};
use rt_core::math::*;
use rt_core::simd::{F32x4, F32x8, Lanes};
use rt_core::testscene::*;
use std::time::Instant;

fn rays(s: &Blas<8, 4>) -> (Vec<(Vec3, Vec3)>, Vec<(Vec3, Vec3)>, Vec<(Vec3, Vec3)>) {
    let (w, h) = (1024, 576);
    let (eye, look) = (b_to_world(vec3(-46.0, -58.0, 6.0)), b_to_world(vec3(24.0, 6.0, 14.0)));
    let f = (look - eye).normalize();
    let r = f.cross(Vec3::Y).normalize();
    let u = r.cross(f);
    let k = (25f32).to_radians().tan();
    let mut p = vec![];
    for ty in 0..h / 8 {
        for tx in 0..w / 8 {
            for i in 0..64 {
                let (x, y) = (tx * 8 + i % 8, ty * 8 + i / 8);
                p.push((eye, (f + r * k * ((2 * x) as f32 / h as f32 - w as f32 / h as f32) + u * k * (1.0 - 2.0 * y as f32 / h as f32)).normalize()));
            }
        }
    }
    let sun = vec3(-0.45, 0.75, 0.55).normalize();
    let (mut sh, mut inc) = (vec![], vec![]);
    let mut rng = Rng::new(3);
    let mut hits = 0;
    // two bounces deep: interior surfaces too
    let mut cur: Vec<(Vec3, Vec3)> = p.clone();
    for bounce in 0..3 {
        let mut next = vec![];
        for &(o, d) in &cur {
            let mut hit = Hit::new(f32::INFINITY);
            let pr = Prep::new(o, d, 0.0);
            s.closest::<F32x8, F32x4>(&pr, s.tree.root, 0, &mut hit, &mut Opaque);
            if hit.is_hit() {
                hits += 1;
                let n = SOUP.with(|t| { let t = t.borrow().tri(hit.prim); (t[1] - t[0]).cross(t[2] - t[0]).normalize() });
                let n = if n.dot(d) > 0.0 { -n } else { n };
                let q = o + d * hit.t + n * 1e-3;
                if bounce < 2 { sh.push((q, sun)); }
                next.push((q, Frame::new(n).to_world(cosine_hemisphere(rng.v2()))));
            }
        }
        if bounce > 0 || true { inc.extend_from_slice(&next); }
        cur = next;
    }
    let _ = hits;
    // shuffle incoherent rays a little: neighbours in memory should not be neighbours in space
    for i in (1..inc.len()).rev() {
        let j = rng.u32() as usize % (i + 1);
        inc.swap(i, j);
    }
    inc.truncate(1_000_000);
    (p, sh, inc)
}
thread_local! { static SOUP: std::cell::RefCell<Soup> = Default::default(); }

fn run<V: Lanes, T: Lanes, const N: usize, const W: usize>(name: &str, s: &Soup, cfg: BlasCfg, r: &(Vec<(Vec3, Vec3)>, Vec<(Vec3, Vec3)>, Vec<(Vec3, Vec3)>)) {
    let t = Instant::now();
    let b = Blas::<N, W>::build(s.i.len(), |i| s.tri(i), |_| 0, cfg);
    let bt = t.elapsed().as_secs_f32();
    let mut out = String::new();
    for (k, set) in [&r.0, &r.1, &r.2].iter().enumerate() {
        let mut best = 0f64;
        let mut check = 0f64;
        for _ in 0..3 {
            let t = Instant::now();
            check = 0.0;
            for &(o, d) in set.iter() {
                let pr = Prep::new(o, d, 0.0);
                if k == 1 {
                    check += b.any::<V, T>(&pr, b.tree.root, 0, f32::INFINITY, &mut Opaque) as u32 as f64;
                } else {
                    let mut hit = Hit::new(f32::INFINITY);
                    b.closest::<V, T>(&pr, b.tree.root, 0, &mut hit, &mut Opaque);
                    if hit.is_hit() { check += hit.t as f64 }
                }
            }
            best = best.max(set.len() as f64 / t.elapsed().as_secs_f64() / 1e6);
        }
        out += &format!(" {:6.2} ({:.1})", best, check);
    }
    println!("{name:28} build {bt:5.2}s {:6.1} MB  nodes {:7} packs {:7} | Mrays/s primary, shadow, incoherent: {out}", b.bytes() as f32 / 1e6, b.tree.nodes.len(), b.packs.len());
}

pub fn main() {
    let mut s = shell(11);
    let (c, t) = (chair(), tree(6000, 1));
    for (is_tree, m) in props(11, 60, 40) {
        s.append(if is_tree { &t } else { &c }, &m);
    }
    println!("{} triangles", s.i.len());
    SOUP.with(|x| *x.borrow_mut() = s.clone());
    let b = Blas::<8, 4>::build(s.i.len(), |i| s.tri(i), |_| 0, BlasCfg::default());
    let r = rays(&b);
    println!("rays: {} {} {}", r.0.len(), r.1.len(), r.2.len());
    if let Ok(d) = std::env::var("DUMP") {
        let w = |n: &str, v: Vec<u8>| std::fs::write(format!("{d}/{n}.bin"), v).unwrap();
        w("tris", (0..s.i.len() as u32).flat_map(|i| s.tri(i)).flat_map(|p| p.to_array()).flat_map(|x| x.to_le_bytes()).collect());
        for (n, v) in [("primary", &r.0), ("shadow", &r.1), ("incoherent", &r.2)] {
            w(n, v.iter().flat_map(|(o, d)| [o.x, o.y, o.z, d.x, d.y, d.z]).flat_map(|x| x.to_le_bytes()).collect());
        }
        return;
    }
    for split in [0.0, 0.3] {
        let c = BlasCfg { split, ..Default::default() };
        run::<F32x4, F32x4, 4, 4>(&format!("BVH4 tri4 split {split}"), &s, c, &r);
        run::<F32x8, F32x4, 8, 4>(&format!("BVH8 tri4 split {split}"), &s, c, &r);
        run::<F32x8, F32x8, 8, 8>(&format!("BVH8 tri8 split {split}"), &s, c, &r);
    }
}
