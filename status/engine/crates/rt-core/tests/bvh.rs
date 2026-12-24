//! BVH correctness: every kernel against brute force, on friendly and on nasty input.
use rt_core::bvh::wide::{Blas, BlasCfg, Filter, Hit, Opaque, Prep};
use rt_core::bvh::{InstRef, Ray, Tlas, NON_OPAQUE};
use rt_core::math::*;
use rt_core::simd::{F32x4, F32x8, Lanes};
use rt_core::testscene::*;

/// Reference intersection in double precision (same definition: two-sided, edges included). Returns (t, margin to the nearest edge relative to det).
fn exact(t: [Vec3; 3], o: Vec3, d: Vec3) -> Option<(f64, f64)> {
    let f = |v: Vec3| [v.x as f64, v.y as f64, v.z as f64];
    let sub = |a: [f64; 3], b: [f64; 3]| [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
    let cross = |a: [f64; 3], b: [f64; 3]| [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    let dot = |a: [f64; 3], b: [f64; 3]| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    let (o, d) = (f(o), f(d));
    let [a, b, c] = t.map(|v| sub(f(v), o));
    let (u, v, w) = (dot(d, cross(c, b)), dot(d, cross(a, c)), dot(d, cross(b, a)));
    let det = u + v + w;
    if det == 0.0 {
        return None;
    }
    let (u, v, w) = (u / det, v / det, w / det);
    let m = u.min(v).min(w);
    if m < -1e-6 {
        return None;
    }
    let p = [0, 1, 2].map(|i| u * a[i] + v * b[i] + w * c[i]);
    Some((dot(p, d) / dot(d, d), m))
}

fn compare<V: Lanes, T: Lanes, const N: usize, const W: usize>(s: &Soup, rays: &[(Vec3, Vec3)], cfg: BlasCfg, what: &str) {
    let b = Blas::<N, W>::build(s.i.len(), |i| s.tri(i), |_| 0, cfg);
    let scale = s.p.iter().fold(1e-3f32, |a, p| a.max(p.abs().max_element())) as f64;
    for &(o, d) in rays {
        let pr = Prep::new(o, d, 0.0);
        let mut hit = Hit::new(f32::INFINITY);
        b.closest::<V, T>(&pr, b.tree.root, 0, &mut hit, &mut Opaque);
        // every triangle, brute force: nearest hit that is certain (well inside), nearest that is possible (within rounding of an edge)
        let (mut sure, mut maybe) = (f64::INFINITY, f64::INFINITY);
        for i in 0..s.i.len() as u32 {
            if let Some((t, m)) = exact(s.tri(i), o, d) {
                let eps = 2e-6 * (scale + t.abs());
                if t > eps && m > 1e-5 {
                    sure = sure.min(t);
                }
                if t > -eps {
                    maybe = maybe.min(t);
                }
            }
        }
        let eps = 1e-5 * (scale + if sure.is_finite() { sure } else { 0.0 });
        let t = if hit.is_hit() { hit.t as f64 } else { f64::INFINITY };
        assert!(t <= sure + eps, "{what} N{N} W{W}: missed a hit: got {t}, exact {sure} (o {o:?} d {d:?})");
        assert!(t >= maybe - eps, "{what} N{N} W{W}: phantom hit: got {t}, exact {maybe} (o {o:?} d {d:?})");
        if hit.is_hit() {
            let [p0, p1, p2] = s.tri(hit.prim);
            let p = p0 * (1.0 - hit.u - hit.v) + p1 * hit.u + p2 * hit.v;
            assert!((p - (o + d * hit.t)).length() as f64 <= 2e-5 * (scale + t), "{what}: barycentrics disagree with t");
        }
        // any-hit agrees with closest-hit; a segment that ends before the hit is free
        assert_eq!(b.any::<V, T>(&pr, b.tree.root, 0, f32::INFINITY, &mut Opaque), hit.is_hit());
        if hit.is_hit() {
            let e = (1e-5 * (scale + t)) as f32;
            assert!(!b.any::<V, T>(&pr, b.tree.root, 0, hit.t - e, &mut Opaque));
            assert!(b.any::<V, T>(&pr, b.tree.root, 0, hit.t + e, &mut Opaque));
        }
    }
}
fn all_kernels(s: &Soup, rays: &[(Vec3, Vec3)], what: &str) {
    for split in [0.0, 0.5] {
        let c = BlasCfg { split, ..Default::default() };
        compare::<F32x4, F32x4, 4, 4>(s, rays, c, what);
        compare::<F32x8, F32x4, 8, 4>(s, rays, c, what);
        compare::<F32x8, F32x8, 8, 8>(s, rays, c, what);
    }
}
fn random_rays(r: &mut Rng, n: usize, lo: Vec3, hi: Vec3) -> Vec<(Vec3, Vec3)> {
    (0..n).map(|_| (lo + (hi - lo) * r.v3(), uniform_sphere(r.v2()))).collect()
}

#[test]
fn random_soup_matches_brute_force() {
    let mut r = Rng::new(1);
    for (n, size) in [(1, 1.0), (3, 1.0), (17, 0.5), (400, 0.2), (3000, 0.05)] {
        let mut s = Soup::default();
        for _ in 0..n {
            let c = r.v3() * 2.0 - 1.0;
            let k = s.p.len() as u32;
            for _ in 0..3 {
                s.p.push(c + (r.v3() - 0.5) * size);
            }
            s.i.push([k, k + 1, k + 2]);
        }
        let rays = random_rays(&mut r, 1500, Vec3::splat(-1.5), Vec3::splat(1.5));
        all_kernels(&s, &rays, "soup");
    }
}

#[test]
fn degenerate_scenes_match_brute_force() {
    let mut r = Rng::new(2);
    // identical triangles, zero-area triangles, needles, NaN vertices, a plane made of coincident quads, huge next to tiny
    let mut s = Soup::default();
    let k = |s: &mut Soup, t: [Vec3; 3]| {
        let i = s.p.len() as u32;
        s.p.extend(t);
        s.i.push([i, i + 1, i + 2]);
    };
    for _ in 0..200 {
        k(&mut s, [vec3(0.0, 0.0, 0.0), vec3(1.0, 0.0, 0.0), vec3(0.0, 1.0, 0.0)]); // all centroids equal
    }
    for i in 0..60 {
        let a = r.v3();
        k(&mut s, [a, a, a]);
        k(&mut s, [a, a + Vec3::X, a + Vec3::X * 2.0]); // zero area, but distinct vertices
        k(&mut s, [a, a + vec3(0.0, 5.0, 1e-5), a + vec3(1e-5, 5.0, 0.0)]); // needle
        k(&mut s, [a * 1e-4, a * 1e-4 + Vec3::X * 1e-5, a * 1e-4 + Vec3::Y * 1e-5]);
        if i % 10 == 0 {
            k(&mut s, [vec3(-1e4, -1e4, -2.0), vec3(1e4, -1e4, -2.0), vec3(0.0, 1e4, -2.0)]);
        }
    }
    let rays = random_rays(&mut r, 1500, Vec3::splat(-1.0), Vec3::splat(2.0));
    all_kernels(&s, &rays, "degenerate");
    // non-finite input is dropped, not fatal
    let mut bad = s.clone();
    k(&mut bad, [Vec3::NAN, Vec3::ZERO, Vec3::X]);
    k(&mut bad, [Vec3::INFINITY, Vec3::ZERO, Vec3::X]);
    let b = Blas::<8, 4>::build(bad.i.len(), |i| bad.tri(i), |_| 0, BlasCfg::default());
    assert!(b.tree.bounds.hi.is_finite() && b.tree.bounds.lo.is_finite());
    // empty mesh
    let e = Blas::<8, 4>::build(0, |_| [Vec3::ZERO; 3], |_| 0, BlasCfg::default());
    let mut hit = Hit::new(f32::INFINITY);
    e.closest::<F32x8, F32x4>(&Prep::new(Vec3::ZERO, Vec3::X, 0.0), e.tree.root, 0, &mut hit, &mut Opaque);
    assert!(!hit.is_hit());
}

#[test]
fn axis_aligned_architecture_matches_brute_force() {
    let mut s = Soup::default();
    let shell = shell(1);
    s.append(&shell, &Affine3A::IDENTITY);
    s.append(&chair(), &placement(vec3(10.0, 5.0, 0.0), 30.0, 1.0));
    let mut r = Rng::new(3);
    let mut rays = random_rays(&mut r, 250, vec3(0.0, 0.1, -27.0), vec3(71.0, 3.6, 0.0));
    // axis-parallel rays, origins exactly on wall planes, edges and vertices
    for i in 0..250 {
        let v = s.p[r.u32() as usize % shell.p.len()];
        let d = [Vec3::X, Vec3::Y, Vec3::Z, Vec3::NEG_X, Vec3::NEG_Y, Vec3::NEG_Z][i % 6];
        rays.push((v - d * 3.0 + if i % 2 == 0 { Vec3::ZERO } else { r.v3() * 0.01 }, d));
    }
    for split in [0.0, 0.5] {
        let c = BlasCfg { split, ..Default::default() };
        compare::<F32x8, F32x4, 8, 4>(&s, &rays, c, "shell");
        compare::<F32x4, F32x4, 4, 4>(&s, &rays, c, "shell");
    }
}

/// Rays that start inside a closed mesh must hit it, even when aimed exactly at shared vertices and edge midpoints, far away from the origin.
#[test]
fn watertight() {
    for off in [Vec3::ZERO, vec3(120.0, 48.0, -900.0)] {
        let mut s = Soup::default();
        s.sphere(off, 1.0, 24);
        let b8 = Blas::<8, 4>::build(s.i.len(), |i| s.tri(i), |_| 0, BlasCfg::default());
        let b4 = Blas::<4, 4>::build(s.i.len(), |i| s.tri(i), |_| 0, BlasCfg::default());
        let mut r = Rng::new(4);
        let mut n = 0;
        for k in 0..200_000usize {
            let o = off + uniform_sphere(r.v2()) * 0.5 * r.f();
            let t = s.tri(r.u32() % s.i.len() as u32);
            let target = match k % 3 {
                0 => t[0],
                1 => (t[0] + t[1]) * 0.5,
                _ => t[0] + (t[2] - t[0]) * r.f(),
            };
            let d = if k % 2 == 0 { target - o } else { (target - o).normalize() };
            let pr = Prep::new(o, d, 0.0);
            let mut h = Hit::new(f32::INFINITY);
            b8.closest::<F32x8, F32x4>(&pr, b8.tree.root, 0, &mut h, &mut Opaque);
            let mut g = Hit::new(f32::INFINITY);
            b4.closest::<F32x4, F32x4>(&pr, b4.tree.root, 0, &mut g, &mut Opaque);
            assert!(h.is_hit() && g.is_hit(), "leak at {o} -> {target}");
            n += 1;
        }
        assert_eq!(n, 200_000);
    }
}

/// Counts visits of non-opaque triangles
struct Count(Vec<(u32, u32)>);
impl Filter for Count {
    fn accept(&mut self, inst: u32, prim: u32, _: f32, _: f32, _: f32) -> bool {
        self.0.push((inst, prim));
        false
    }
}

#[test]
fn instances_match_flattened_geometry() {
    let (c, t, sh) = (chair(), tree(300, 5), shell(2));
    type B = rt_core::bvh::Blas;
    let mk = |s: &Soup| B::build(s.i.len(), |i| s.tri(i), |_| 0, BlasCfg::default());
    let blas = vec![mk(&sh), mk(&c), mk(&t)];
    let mut r = Rng::new(5);
    let mut xf = vec![Affine3A::IDENTITY];
    let mut inst = vec![InstRef { inv: Affine3A::IDENTITY, blas: 0, identity: true }];
    let mut flat = sh.clone();
    for (is_tree, m) in props(2, 30, 12) {
        // also mirrored, sheared and strongly scaled instances
        let m = match r.u32() % 4 {
            0 => m * Affine3A::from_scale(vec3(-1.0, 1.0, 1.0)),
            1 => m * Affine3A::from_scale(vec3(3.0, 0.5, 1.0)) * Affine3A::from_rotation_x(0.4),
            _ => m,
        };
        xf.push(m);
        inst.push(InstRef { inv: m.inverse(), blas: 1 + is_tree as u32, identity: false });
        flat.append(if is_tree { &t } else { &c }, &m);
    }
    let tlas = Tlas::build(&inst, &xf, &blas);
    let one = mk(&flat);
    let mut hits = 0;
    for (o, d) in random_rays(&mut r, 20_000, vec3(-10.0, 0.5, -30.0), vec3(80.0, 12.0, 60.0)) {
        let a = tlas.closest(&inst, &blas, &Ray::new(o, d), &mut Opaque);
        let mut b = Hit::new(f32::INFINITY);
        one.closest::<F32x8, F32x4>(&Prep::new(o, d, 0.0), one.tree.root, 0, &mut b, &mut Opaque);
        if (a.t - b.t).abs() > 2e-4 * (1.0 + b.t) && a.is_hit() | b.is_hit() {
            // allowed only when one of them grazes an edge
            let e = exact(flat.tri(if b.is_hit() { b.prim } else { 0 }), o, d).map_or(1.0, |x| x.1);
            assert!(e < 1e-3, "{a:?} vs {b:?}");
        }
        hits += a.is_hit() as u32;
        assert_eq!(tlas.any(&inst, &blas, &Ray::new(o, d), &mut Opaque), a.is_hit());
    }
    assert!(hits > 5000);
}

#[test]
fn filters_see_each_transparent_triangle_once() {
    // 40 parallel panes, also with splitting enabled: transmittance accumulation must not count a pane twice
    let mut s = Soup::default();
    for i in 0..40 {
        let z = -(i as f32) * 0.1;
        s.quad(vec3(-5.0, -5.0, z), vec3(5.0, -5.0, z), vec3(5.0, 5.0, z), vec3(-5.0, 5.0, z));
    }
    type B = rt_core::bvh::Blas;
    let blas = vec![B::build(s.i.len(), |i| s.tri(i), |_| NON_OPAQUE, BlasCfg { split: 1.0, ..Default::default() })];
    let inst = vec![InstRef { inv: Affine3A::IDENTITY, blas: 0, identity: true }];
    let tlas = Tlas::build(&inst, &[Affine3A::IDENTITY], &blas);
    let mut r = Rng::new(6);
    for _ in 0..500 {
        let (o, e) = (vec3(r.range(-4.0, 4.0), r.range(-4.0, 4.0), 1.0), vec3(r.range(-4.0, 4.0), r.range(-4.0, 4.0), -5.0));
        let mut f = Count(vec![]);
        assert!(!tlas.any(&inst, &blas, &Ray::segment(o, e - o, 1.0), &mut f));
        let quads: std::collections::BTreeSet<u32> = f.0.iter().map(|x| x.1 / 2).collect();
        assert_eq!((f.0.len(), quads.len()), (40, 40));
    }
}
