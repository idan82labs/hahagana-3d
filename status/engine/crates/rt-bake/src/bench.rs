//! `rt-bake bench`: ray and path throughput, on a real scene or (without `--scene`) on the 1.6 M triangle standard scene that rt-wasm/bench.mjs uses as well.
//! Single-threaded numbers use the thread's CPU time, so they hold on a busy machine.
use crate::args::Args;
use crate::render;
use rt_core::bvh::Ray;
use rt_core::camera::Camera;
use rt_core::integrator::{Options, Radiance, World};
use rt_core::light::Lights;
use rt_core::math::*;
use rt_core::sampler::Sampler;
use rt_core::sky::{Env, EnvOptions, Sun, Uniform};
use rt_core::testscene::{benchmark, ray_sets, RaySets, SUN};
use std::time::Instant;

/// seconds this thread has been running on a CPU (Linux), else wall clock
fn cpu() -> f64 {
    thread_local!(static T0: Instant = Instant::now());
    std::fs::read_to_string("/proc/thread-self/schedstat").ok().and_then(|s| s.split(' ').next().and_then(|n| n.parse::<f64>().ok())).map_or_else(|| T0.with(|t| t.elapsed().as_secs_f64()), |n| n * 1e-9)
}
/// millions per CPU second, best of a few repetitions
pub(crate) fn rate(n: usize, mut f: impl FnMut()) -> f64 {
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
    let (w, h) = (512u32, 288u32);
    let t = Instant::now();
    let (scene, lights, env, cam) = if a.text("scene").is_none() && a.text("glb").is_none() {
        let (s, c) = benchmark(w, h);
        let l = Lights::new(&s);
        (s, l, Env::new(&Uniform(Vec3::ONE), vec![Sun::new(SUN, Vec3::splat(50.0))], EnvOptions::default()), c)
    } else {
        let mut p = render::load(a)?;
        let (s, l) = render::build(&mut p);
        let c = p.camera.ok_or("the scene needs a camera")?;
        let c = Camera::look_at(b_to_world(a.vec3("cam")?.unwrap_or(c.eye)), b_to_world(a.vec3("look")?.unwrap_or(c.look)), a.or("fov", c.fov)?, w, h);
        (s, l, p.env(EnvOptions::default())?, c)
    };
    let world = World { scene: &scene, lights: &lights, env: &env };
    let (unique, total, entries, bytes) = scene.stats();
    println!("{unique} triangles, {total} with instances, {entries} TLAS entries, BVH {} MB, loaded and built in {:.2} s, {} lamps", bytes / 1_000_000, t.elapsed().as_secs_f32(), lights.list.len());
    let RaySets { primary, shadow, incoherent } = ray_sets(&scene, &cam, env.suns.first().map_or(SUN, |s| s.dir));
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
        // All cores. Wall clock suffers from other programs on the machine, throughput per CPU second does not.
        use rayon::prelude::*;
        let k = rayon::current_num_threads();
        let load = std::fs::read_to_string("/proc/loadavg").unwrap_or_default();
        println!("{k} threads (load average {}):  wall clock | per CPU second", load.split(' ').next().unwrap_or("?"));
        let show = |name: &str, n: usize, f: &(dyn Fn() + Sync)| {
            let (t, c) = (Instant::now(), process_cpu());
            f();
            println!("  {name:<20} {:8.3} | {:.3} M/s", n as f64 / t.elapsed().as_secs_f64() / 1e6, n as f64 / (process_cpu() - c).max(1e-3) / 1e6);
        };
        for (name, set) in [("primary", &primary), ("incoherent", &incoherent)] {
            show(name, set.len() * 8, &|| (0..8).for_each(|_| { std::hint::black_box(set.par_chunks(2048).map(|c| c.iter().filter(|r| scene.closest(r).is_hit()).count()).sum::<usize>()); }));
        }
        show("sun shadow", shadow.len() * 8, &|| (0..8).for_each(|_| { std::hint::black_box(shadow.par_chunks(2048).map(|c| c.iter().filter(|r| scene.transmittance(r) == Vec3::ZERO).count()).sum::<usize>()); }));
        show("full paths", n * 4 * k, &|| (0..4 * k as u32).into_par_iter().for_each(|s| { std::hint::black_box(paths(s)); }));
    }
    Ok(())
}
/// CPU seconds used by all threads of this program (Linux)
pub(crate) fn process_cpu() -> f64 {
    let s = std::fs::read_to_string("/proc/self/stat").unwrap_or_default();
    let f: Vec<&str> = s.rsplit(')').next().unwrap_or("").split_whitespace().collect();
    [11, 12].iter().filter_map(|&i| f.get(i)?.parse::<f64>().ok()).sum::<f64>() / 100.0
}
