//! `rt-bake bench`: ray and path throughput on a real scene. Single-threaded numbers use the thread's CPU time, so they hold on a busy machine.
use crate::args::Args;
use crate::render;
use rt_core::bvh::Ray;
use rt_core::camera::Camera;
use rt_core::integrator::{Options, Radiance, World};
use rt_core::math::*;
use rt_core::sampler::Sampler;
use rt_core::sky::EnvOptions;
use std::time::Instant;

/// seconds this thread has been running on a CPU (Linux), else wall clock
fn cpu() -> f64 {
    thread_local!(static T0: Instant = Instant::now());
    std::fs::read_to_string("/proc/thread-self/schedstat").ok().and_then(|s| s.split(' ').next().and_then(|n| n.parse::<f64>().ok())).map_or_else(|| T0.with(|t| t.elapsed().as_secs_f64()), |n| n * 1e-9)
}
fn rate(n: usize, mut f: impl FnMut()) -> f64 {
    let mut best = 0f64;
    let mut spent = 0.0;
    for _ in 0..8 {
        let t = cpu();
        f();
        let d = (cpu() - t).max(1e-9);
        best = best.max(n as f64 / d / 1e6);
        spent += d;
        if spent > 2.0 {
            break;
        }
    }
    best
}

pub fn bench(a: &Args) -> Result<(), String> {
    let mut p = render::load(a)?;
    let t = Instant::now();
    let (scene, lights) = render::build(&mut p);
    let build = t.elapsed().as_secs_f32();
    let env = p.env(EnvOptions::default())?;
    let world = World { scene: &scene, lights: &lights, env: &env };
    let c = p.camera.ok_or("the scene needs a camera")?;
    let (w, h) = (512u32, 288u32);
    let cam = Camera::look_at(b_to_world(a.vec3("cam")?.unwrap_or(c.eye)), b_to_world(a.vec3("look")?.unwrap_or(c.look)), a.or("fov", c.fov)?, w, h);
    let (unique, total, entries, bytes) = scene.stats();
    println!("{unique} triangles, {total} with instances, {entries} TLAS entries, BVH {} MB, built in {build:.2} s, {} lamps", bytes / 1_000_000, lights.list.len());

    // ray sets
    let primary: Vec<Ray> = (0..w * h).map(|i| { let (t, k) = (i / 64, i % 64); let (tx, ty) = (t % (w / 8), t / (w / 8)); cam.ray(tx * 8 + k % 8, ty * 8 + k / 8, vec2(0.5, 0.5), Vec2::ZERO) }).collect();
    let sun = env.suns.first().map_or(vec3(-0.45, 0.75, 0.55).normalize(), |s| s.dir);
    let (mut shadow, mut incoherent) = (vec![], vec![]);
    for (i, r) in primary.iter().enumerate() {
        let mut r = *r;
        let mut q = Sampler::sequence(i as u32, 0, 3);
        for _ in 0..4 {
            let hit = scene.closest(&r);
            if !hit.is_hit() {
                break;
            }
            let s = scene.surface(&hit);
            let n = if s.ng.dot(r.dir) > 0.0 { -s.ng } else { s.ng };
            let glass = scene.materials.list[s.mat as usize].glass.is_some();
            let n = if glass && q.next_1d() < 0.6 { -n } else { n };
            let o = offset_origin(s.p, n, s.err);
            shadow.push(Ray::new(o, sun));
            r = Ray::new(o, Frame::new(n).to_world(cosine_hemisphere(q.next_2d())));
            incoherent.push(r);
        }
    }
    // break up the order, rays of neighbouring pixels should not follow each other
    let mut k = 1u32;
    for i in (1..incoherent.len()).rev() {
        k = rt_core::sampler::hash(k);
        incoherent.swap(i, k as usize % (i + 1));
    }
    let closest = |set: &[Ray]| {
        let mut x = 0f32;
        let r = rate(set.len(), || x = set.iter().map(|r| scene.closest(r)).filter(|h| h.is_hit()).map(|h| h.t).sum());
        std::hint::black_box(x);
        r
    };
    println!("single thread, Mrays/s:  primary {:.2}   incoherent closest {:.2}   sun shadow {:.2}   incoherent occlusion {:.2}", closest(&primary), closest(&incoherent), rate(shadow.len(), || { std::hint::black_box(shadow.iter().filter(|r| scene.transmittance(r) == Vec3::ZERO).count()); }), rate(incoherent.len(), || { std::hint::black_box(incoherent.iter().filter(|r| scene.occluded(r)).count()); }));
    let surf: Vec<_> = primary.iter().map(|r| scene.closest(r)).filter(|h| h.is_hit()).collect();
    println!("hit attributes {:.1} M/s", rate(surf.len(), || { std::hint::black_box(surf.iter().map(|h| scene.surface(h).p.x).sum::<f32>()); }));
    if !lights.is_empty() {
        let n = surf.len();
        let q: Vec<_> = surf.iter().map(|h| scene.surface(h)).collect();
        println!("light tree sample {:.1} M/s", rate(n, || { std::hint::black_box(q.iter().enumerate().filter(|(i, s)| { let mut r = Sampler::sequence(*i as u32, 0, 9); let root = lights.root(s.p, s.ns); lights.sample(s.p, s.ns, &root, r.next_1d(), r.next_2d()).is_some() }).count()); }));
    }
    println!("sky sample {:.1} M/s", rate(200_000, || { std::hint::black_box((0..200_000).map(|i| env.sample(Sampler::sequence(i, 0, 9).next_2d()).1).sum::<f32>()); }));
    let o = Options::default();
    let n = (w * h) as usize;
    let paths = |s0: u32| {
        let mut sum = Vec3::ZERO;
        for y in 0..h {
            for x in 0..w {
                let mut q = Sampler::pixel(x, y, s0, 4, 0);
                let mut v = Radiance::default();
                world.trace(cam.ray(x, y, q.next_2d(), Vec2::ZERO), cam.spread(), &mut q, &o, &mut v);
                sum += v.sum;
            }
        }
        sum
    };
    let one = rate(n, || { std::hint::black_box(paths(0)); });
    println!("full paths, single thread: {one:.3} Mpaths/s");
    if a.flag("mt") {
        // all cores, wall clock: only meaningful on an idle machine
        let t = Instant::now();
        let k = rayon::current_num_threads();
        use rayon::prelude::*;
        (0..4 * k as u32).into_par_iter().for_each(|s| { std::hint::black_box(paths(s)); });
        println!("full paths, {k} threads: {:.3} Mpaths/s", (n * 4 * k) as f64 / t.elapsed().as_secs_f64() / 1e6);
    }
    Ok(())
}
