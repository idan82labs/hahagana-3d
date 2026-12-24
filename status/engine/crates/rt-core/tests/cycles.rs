//! The same two scenes in Blender Cycles and in this engine: mean radiance of 48 image regions each. Both renderers use several independent seeds, so the
//! noise of every mean is known: a region may differ by 1 % plus four standard errors, the whole image by 0.5 %.
//! Reference data (scenes included): `status/pipeline/bake/cycles_reference.py` -> `tests/data/cycles_reference.json`
use rt_core::bvh::Ray;
use rt_core::integrator::{Options, Radiance, World};
use rt_core::light::Lights;
use rt_core::material::*;
use rt_core::math::*;
use rt_core::sampler::Sampler;
use rt_core::scene::*;
use rt_core::sky::*;
use rt_core::testscene::Soup;
use serde_json::Value;

fn v3(v: &Value) -> Vec3 {
    Vec3::from_array(std::array::from_fn(|i| v[i].as_f64().unwrap() as f32))
}
fn f(v: &Value) -> f32 {
    v.as_f64().unwrap() as f32
}

fn build(scene: &Value, mats: &Value) -> Scene {
    let mut b = SceneBuilder::new(MaterialTable::default());
    let mut mesh = Mesh::default();
    for g in scene["geo"].as_array().unwrap() {
        let name = g["mat"].as_str().unwrap();
        let d = &mats[name];
        let mat = b.materials.get(name).unwrap_or_else(|| {
            let color = if d["color"].is_null() { Vec3::ZERO } else { v3(&d["color"]) };
            // no roughness = Lambert
            let mut m = Material::plain(name, color, d["rough"].as_f64().map_or(0.5, |r| r as f32));
            m.metal = d["metal"].as_f64().unwrap_or(0.0) as f32;
            m.spec = d["spec"].as_f64().unwrap_or(0.0) as f32;
            if !d["emit"].is_null() {
                m.emit = v3(&d["emit"]);
            }
            b.materials.add(m)
        });
        if let Some(q) = g["quad"].as_array() {
            mesh.quad(mat, std::array::from_fn(|i| b_to_world(v3(&q[i]))));
        } else if let Some(q) = g["box"].as_array() {
            let (c, s, (sn, cs)) = (v3(&q[0]), v3(&q[1]), f(&q[2]).to_radians().sin_cos());
            let p = |i: usize| {
                let (x, y) = ([-0.5, 0.5, 0.5, -0.5][i & 3] * s.x, [-0.5, -0.5, 0.5, 0.5][i & 3] * s.y);
                b_to_world(vec3(c.x + x * cs - y * sn, c.y + x * sn + y * cs, c.z + if i > 3 { s.z } else { 0.0 }))
            };
            for i in [[3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]] {
                mesh.quad(mat, i.map(p));
            }
        } else {
            let q = &g["sphere"];
            let (c, r) = (b_to_world(v3(&q[0])), f(&q[1]));
            let mut s = Soup::default();
            s.sphere(c, r, 64);
            let k = mesh.verts.len() as u32;
            mesh.verts.extend(s.p.iter().map(|&p| Vertex::new(p, (p - c) / r, Vec2::ZERO)));
            mesh.tris.extend(s.i.iter().map(|t| t.map(|i| i + k)));
            mesh.mat.resize(mesh.tris.len(), mat);
        }
    }
    let id = b.add_mesh(mesh);
    b.add_instance(id, Affine3A::IDENTITY);
    b.build(BuildOptions::default())
}

/// Independent runs per region; their spread is our noise. RT_SEEDS=n uses more, RT_TABLE=1 lists every region (with `-- --nocapture`).
fn seeds() -> usize {
    std::env::var("RT_SEEDS").ok().and_then(|s| s.parse().ok()).unwrap_or(64)
}

fn compare(name: &str, spp: u32) {
    let (seeds, table) = (seeds(), std::env::var_os("RT_TABLE").is_some());
    let data: Value = serde_json::from_str(include_str!("data/cycles_reference.json")).unwrap();
    let sc = &data["scenes"][name];
    let scene = build(sc, &data["materials"]);
    let sun = &sc["sun"];
    let suns = if sun.is_null() { vec![] } else { vec![Sun::with_radius(b_to_world(v3(&sun["dir"])).normalize(), v3(&sun["e"]), f(&sun["angle"]) * 0.5)] };
    let env = Env::new(&Uniform(v3(&sc["env"])), suns, EnvOptions { height: 64, below_horizon: 1.0, compensate: true });
    let lights = Lights::new(&scene);
    let world = World { scene: &scene, lights: &lights, env: &env };
    let o = Options { max_bounces: 64, rr_start: 8, regularize: false, ..Default::default() };
    let (eye, look, t) = (b_to_world(v3(&sc["cam"][0])), b_to_world(v3(&sc["cam"][1])), (f(&sc["cam"][2]).to_radians() * 0.5).tan());
    let fw = (look - eye).normalize();
    let r = fw.cross(Vec3::Y).normalize();
    let up = r.cross(fw);
    let [w, h, g]: [usize; 3] = std::array::from_fn(|i| data["size"][i].as_u64().unwrap() as usize);
    let n = (w / g) * (h / g);
    let runs = rt_core::par::map(n * seeds, |j| {
        let (i, seed) = (j / seeds, (j % seeds) as u32);
        let (x, y) = ((i % (w / g) * g) as f32, (i / (w / g) * g) as f32);
        let mut sum = Vec3::ZERO;
        for k in 0..spp {
            // the camera of Cycles has a box filter one pixel wide: region mean = uniform points in the region
            let mut q = Sampler::sequence(i as u32, k, 21 + seed);
            let p = vec2(x, y) + q.next_2d() * g as f32;
            let d = fw + r * ((2.0 * p.x / w as f32 - 1.0) * t * w as f32 / h as f32) + up * ((1.0 - 2.0 * p.y / h as f32) * t);
            let mut v = Radiance::default();
            world.trace(Ray::new(eye, d.normalize()), 1e-3, &mut q, &o, &mut v);
            sum += v.sum;
        }
        sum / spp as f32
    });
    let list = |k: &str| -> Vec<Vec3> { sc[k].as_array().unwrap().iter().map(v3).collect() };
    let (want, noise) = (list("regions"), list("error"));
    assert_eq!((want.len(), noise.len()), (n, n));
    let mean = want.iter().sum::<Vec3>() / n as f32;
    let (mut ours, mut rms, mut expected, mut worst, mut bad) = (Vec3::ZERO, 0f32, 0f32, (0f32, 0usize), vec![]);
    for (i, s) in runs.chunks(seeds).enumerate() {
        let m = s.iter().sum::<Vec3>() / seeds as f32;
        let var = s.iter().map(|x| (*x - m) * (*x - m)).sum::<Vec3>() / (seeds * (seeds - 1)) as f32;
        ours += m / n as f32;
        // dark regions are judged against a twentieth of the image mean
        let scale = want[i].max(mean * 0.05);
        let d = (m - want[i]) / scale;
        let sigma = (var + noise[i] * noise[i]).map(f32::sqrt) / scale;
        rms += d.length_squared() / (3 * n) as f32;
        expected += sigma.length_squared() / (3 * n) as f32;
        if table {
            println!("{i:4} ({:2}, {:2})  {:7.2} %  noise ours {:5.2} % reference {:5.2} %   light {:.4}", i % (w / g), i / (w / g), d.y * 100.0, (var.map(f32::sqrt) / scale).y * 100.0, (noise[i] / scale).y * 100.0, want[i].y);
        }
        if d.abs().max_element() > worst.0 {
            worst = (d.abs().max_element(), i);
        }
        if (d.abs() - sigma * 4.0).max_element() > 0.01 {
            bad.push(format!("region {i}: {:.2} % ± {:.2} %", d * 100.0, sigma * 100.0));
        }
    }
    let total = ((ours - mean) / mean).abs().max_element();
    println!(
        "{name}: image mean differs by {:.2} %, regions by {:.2} % rms ({:.2} % expected from the noise of both), most by {:.2} % (region {})",
        total * 100.0, rms.sqrt() * 100.0, expected.sqrt() * 100.0, worst.0 * 100.0, worst.1
    );
    assert!(bad.is_empty(), "{name}: {bad:#?}");
    assert!(total < 0.005 && rms < expected + sq(0.008), "{name}: mean {total}, rms {}", rms.sqrt());
}

#[test]
fn cornell_box_equals_cycles() {
    compare("cornell", 1024);
}

#[test]
fn sun_and_sky_scene_equals_cycles() {
    compare("outside", 1024);
}
