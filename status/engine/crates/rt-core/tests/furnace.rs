//! White furnace: a surface under uniform light of radiance 1 must never send back more than 1, and exactly its albedo where that is known.
use rt_core::bsdf::*;
use rt_core::math::*;
use rt_core::sampler::Sampler;
use rt_core::testscene::Rng;
use std::f32::consts::PI;

/// Hemispherical reflectance for the viewing direction `wo(cos, n)`: (by the material's own importance sampling, by integrating `eval`, integral of the pdf).
/// The integrals run over angles around the mirror direction, dense near it: narrow lobes are resolved without help of the code under test.
fn albedo(b: &Bsdf, cos: f32, n: u32) -> (Vec3, Vec3, f32) {
    let around = Frame::new(reflect(wo(cos, b.normal()), b.normal()));
    let (mut s, mut e, mut p) = (Vec3::ZERO, Vec3::ZERO, 0.0f64);
    for i in 0..n {
        let mut q = Sampler::sequence(1, i, 7);
        if let Some((_, w, _)) = b.sample(q.next_2d(), q.next_1d()) {
            s += w;
        }
        let u = q.next_2d();
        let (theta, phi) = (PI * u.x * u.x * u.x, 2.0 * PI * u.y);
        let k = theta.sin() * 3.0 * PI * u.x * u.x * 2.0 * PI;
        let (f, pdf) = b.eval(around.to_world(vec3(theta.sin() * phi.cos(), theta.sin() * phi.sin(), theta.cos())));
        e += f * k;
        p += (pdf * k) as f64;
    }
    (s / n as f32, e / n as f32, (p / n as f64) as f32)
}
fn wo(cos: f32, n: Vec3) -> Vec3 {
    Frame::new(n).to_world(vec3((1.0 - cos * cos).sqrt() * 0.6, (1.0 - cos * cos).sqrt() * 0.8, cos))
}
const COS: [f32; 6] = [0.05, 0.15, 0.3, 0.55, 0.8, 1.0];

#[test]
fn white_metal_reflects_everything() {
    let n = vec3(0.3, 0.8, -0.5).normalize();
    for rough in [0.045, 0.1, 0.2, 0.35, 0.5, 0.75, 1.0] {
        for c in COS {
            let b = Bsdf::new(&Params { base: Vec3::ONE, metal: 1.0, rough, ..Default::default() }, n, n, wo(c, n));
            let (s, e, _) = albedo(&b, c, 16384);
            assert!((s.x - 1.0).abs() < 0.012 && (e.x - 1.0).abs() < 0.02, "rough {rough} cos {c}: {s} {e}");
        }
    }
}

#[test]
fn diffuse_reflects_exactly_its_albedo() {
    let n = Vec3::Y;
    for rough in [0.3, 0.7, 0.8, 1.0] {
        for c in COS {
            for a in [1.0, 0.5] {
                let b = Bsdf::new(&Params { base: Vec3::splat(a), spec: 0.0, rough, ..Default::default() }, n, n, wo(c, n));
                let (s, e, _) = albedo(&b, c, 16384);
                assert!((s.x - a).abs() < 0.006 && (e.x - a).abs() < 0.01, "rough {rough} cos {c} albedo {a}: {s} {e}");
            }
        }
    }
}

#[test]
fn white_dielectric_loses_nothing() {
    // diffuse white below a specular layer: what the layer does not reflect must reach the diffuse part, so the total is 1
    let n = Vec3::Z;
    for rough in [0.045, 0.3, 0.6, 1.0] {
        for c in COS {
            let b = Bsdf::new(&Params { base: Vec3::ONE, rough, ..Default::default() }, n, n, wo(c, n));
            let (s, e, _) = albedo(&b, c, 16384);
            assert!((s.x - 1.0).abs() < 0.012 && (e.x - 1.0).abs() < 0.02, "rough {rough} cos {c}: {s} {e}");
        }
    }
}

#[test]
fn no_material_creates_energy_and_pdfs_are_consistent() {
    let (mut r, mut worst) = (Rng::new(11), 0f32);
    for i in 0..300 {
        let m = Params {
            base: if i % 3 == 0 { Vec3::ONE } else { r.v3() },
            rough: r.range(0.15, 1.0),
            metal: [0.0, 1.0, r.f()][i % 3],
            spec: r.f(),
            coat: if i % 2 == 0 { r.f() } else { 0.0 },
            coat_rough: r.range(0.15, 0.5),
            sheen: if i % 5 == 0 { r.f() } else { 0.0 },
            trans: if i % 4 == 0 { r.f() } else { 0.0 },
        };
        let n = uniform_sphere(r.v2());
        let c = r.range(0.05, 1.0);
        let b = Bsdf::new(&m, n, n, wo(c, n));
        let (s, e, p) = albedo(&b, c, 65536);
        worst = worst.max((s - e).abs().max_element());
        assert!(s.max_element() < 1.012, "{m:?} cos {c}: {s}");
        // independent estimates of the same integral agree
        assert!((s - e).abs().max_element() < 0.005, "{m:?} cos {c}: sampled {s}, evaluated {e}");
        // the density integrates to one (minus the little that would go below the surface)
        assert!(p < 1.01 && p > 0.90, "{m:?} cos {c}: pdf integral {p}");
    }
    println!("sampled and integrated reflectance differ by at most {worst}");
}

#[test]
fn reciprocity_of_single_lobes() {
    let mut r = Rng::new(5);
    let n = Vec3::Y;
    for _ in 0..2000 {
        let (a, b) = (Frame::new(n).to_world(cosine_hemisphere(r.v2())), Frame::new(n).to_world(cosine_hemisphere(r.v2())));
        if a.y < 0.05 || b.y < 0.05 {
            continue;
        }
        // rough diffuse without specular layer: f(a, b) = f(b, a)
        let m = Params { base: Vec3::ONE, spec: 0.0, rough: 0.9, ..Default::default() };
        let f = Bsdf::new(&m, n, n, a).eval(b).0.x / b.y;
        let g = Bsdf::new(&m, n, n, b).eval(a).0.x / a.y;
        assert!((f - g).abs() < 1e-3 * f.max(g), "{f} {g}");
    }
}

#[test]
fn directional_albedo_table_matches_brute_force() {
    for rough in [0.05, 0.13, 0.27, 0.44, 0.61, 0.87, 1.0] {
        for c in [0.03, 0.11, 0.2, 0.37, 0.66, 0.93] {
            // F0 = 1 without compensation = scale + bias; F0 = 0, F90 = 1 = bias
            let (a, b) = ggx_albedo(c, rough, 1.0);
            assert!(a >= 0.0 && b >= 0.0 && a + b <= 1.001);
            let n = Vec3::Z;
            // white metal has compensation 1 / (a + b): if the table is right the furnace result is 1
            let s = albedo(&Bsdf::new(&Params { base: Vec3::ONE, metal: 1.0, rough, ..Default::default() }, n, n, wo(c, n)), c, 32768).0.x;
            assert!((s - 1.0).abs() < 0.015, "rough {rough} cos {c}: {s}");
        }
    }
}
