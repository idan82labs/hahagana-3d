//! Path tracer against closed-form results
use rt_core::bvh::Ray;
use rt_core::camera::Camera;
use rt_core::film::Film;
use rt_core::glass::{Glass, Pane};
use rt_core::integrator::*;
use rt_core::light::Lights;
use rt_core::material::*;
use rt_core::math::*;
use rt_core::sampler::Sampler;
use rt_core::scene::*;
use rt_core::sky::*;
use rt_core::testscene::Soup;
use std::f32::consts::PI;

const O: EnvOptions = EnvOptions { height: 64, below_horizon: 1.0, compensate: true };
fn dark() -> Env {
    Env::new(&Uniform(Vec3::ZERO), vec![], O)
}
/// contributions by source, direct and indirect
#[derive(Default, Debug)]
struct Split {
    sky: [Vec3; 2],
    sun: [Vec3; 2],
    lamp: [Vec3; 2],
}
impl Visitor for Split {
    fn light(&mut self, s: Source, b: u32, v: Vec3) {
        let k = (b > 0) as usize;
        match s {
            Source::Sky(_) => self.sky[k] += v,
            Source::Sun(_) => self.sun[k] += v,
            Source::Lamp { .. } => self.lamp[k] += v,
        }
    }
}
fn irradiance(s: &Scene, env: &Env, p: Vec3, n: Vec3, spp: u32, o: &Options) -> Split {
    let l = Lights::new(s);
    let w = World { scene: s, lights: &l, env };
    let mut v = Split::default();
    for i in 0..spp {
        w.irradiance(p, n, 1e-4, &mut Sampler::sequence(4, i, 1), o, &mut v);
    }
    let k = 1.0 / spp as f32;
    v.sky = v.sky.map(|x| x * k);
    v.sun = v.sun.map(|x| x * k);
    v.lamp = v.lamp.map(|x| x * k);
    v
}
fn close(a: f32, b: f32, tol: f32, what: &str) {
    assert!((a - b).abs() <= tol * b.abs().max(1e-6), "{what}: {a} instead of {b}");
}
/// horizontal rectangle [x0, x1] x [z0, z1] at height y, facing up or down
fn slab(m: &mut Mesh, mat: u16, x: [f32; 2], z: [f32; 2], y: f32, up: bool) {
    let q = [vec3(x[0], y, z[1]), vec3(x[1], y, z[1]), vec3(x[1], y, z[0]), vec3(x[0], y, z[0])];
    m.quad(mat, if up { q } else { [q[0], q[3], q[2], q[1]] });
}
fn scene(build: impl FnOnce(&mut MaterialTable) -> Mesh) -> Scene {
    let mut b = SceneBuilder::new(MaterialTable::default());
    let m = build(&mut b.materials);
    let id = b.add_mesh(m);
    b.add_instance(id, Affine3A::IDENTITY);
    b.build(BuildOptions::default())
}

#[test]
fn open_plane_under_a_uniform_sky_receives_pi() {
    let s = scene(|t| {
        let mut m = Mesh::default();
        slab(&mut m, t.add(Material::plain("ground", Vec3::splat(0.5), 1.0)), [-50.0, 50.0], [-50.0, 50.0], 0.0, true);
        m
    });
    let env = Env::new(&Uniform(Vec3::ONE), vec![], O);
    let e = irradiance(&s, &env, vec3(0.3, 0.0, 0.2), Vec3::Y, 4096, &Options::default());
    close(e.sky[0].x, PI, 0.002, "sky irradiance");
    close(e.sky[1].x, 0.0, 1.0, "nothing to bounce off");
    // the same light through a clear pane: T(θ) averaged over the hemisphere
    let g = Glass::from_id("glass_facade").unwrap();
    let n = 2000;
    let t: f32 = (0..n).map(|i| { let mu = (i as f32 + 0.5) / n as f32; 2.0 * mu * g.rt(mu, true).1.y }).sum::<f32>() / n as f32;
    let s = scene(|k| {
        let mut m = Mesh::default();
        slab(&mut m, k.add(Material::plain("glass_facade", Vec3::ONE, 0.1)), [-2000.0, 2000.0], [-2000.0, 2000.0], 1.0, true);
        m
    });
    let e = irradiance(&s, &env, Vec3::ZERO, Vec3::Y, 16384, &Options::default());
    close(e.sky[0].y, PI * t, 0.01, "sky through façade glass");
    // nothing below the receiver: the bright lower half of the world is mirrored by the pane's room side
    let r: f32 = (0..n).map(|i| { let mu = (i as f32 + 0.5) / n as f32; 2.0 * mu * g.rt(mu, false).0.y }).sum::<f32>() / n as f32;
    close(e.sky[1].y, PI * r, 0.03, "light mirrored by the pane");
}

#[test]
fn rectangular_lamp_matches_the_closed_form() {
    // differential element below one corner of a parallel rectangle
    let corner = |a: f32, b: f32| {
        let (x, y) = ((1.0 + a * a).sqrt(), (1.0 + b * b).sqrt());
        (a / x * (b / x).atan() + b / y * (a / y).atan()) / (2.0 * PI)
    };
    for (w, l, h) in [(0.6, 1.2, 2.5), (8.0, 0.04, 0.3), (3.0, 2.0, 0.15), (0.1, 0.1, 6.0)] {
        let s = scene(|t| {
            let mut m = Mesh::default();
            slab(&mut m, t.add(Material::emitter("led", vec3(4.0, 3.0, 2.0))), [-w / 2.0, w / 2.0], [-l / 2.0, l / 2.0], h, false);
            m
        });
        let f = 4.0 * corner(w / 2.0 / h, l / 2.0 / h);
        let e = irradiance(&s, &dark(), Vec3::ZERO, Vec3::Y, 16384, &Options::default());
        close(e.lamp[0].x, 4.0 * PI * f, 0.006, &format!("lamp {w} x {l} at {h}"));
        close(e.lamp[0].z, 2.0 * PI * f, 0.006, "blue channel");
        // the lamp shines only on its front side
        let e = irradiance(&s, &dark(), vec3(0.0, 2.0 * h, 0.0), Vec3::NEG_Y, 256, &Options::default());
        assert_eq!(e.lamp[0], Vec3::ZERO);
    }
}

#[test]
fn closed_furnace_reaches_the_geometric_series() {
    // every wall emits 1 and reflects 0.6: radiance 1 / (1 - 0.6) everywhere, also on the furniture
    let s = scene(|t| {
        let mut m = Material::plain("wall", Vec3::splat(0.6), 1.0);
        m.emit = Vec3::ONE;
        m.spec = 0.0;
        let id = t.add(m);
        let mut b = Soup::default();
        b.boxy(vec3(-2.0, 0.0, -3.0), vec3(2.0, 3.0, 3.0));
        for q in &mut b.i {
            q.swap(1, 2); // seen from inside
        }
        b.boxy(vec3(-0.5, 0.2, -0.4), vec3(0.6, 1.0, 0.7));
        Mesh::soup(id, &b)
    });
    let l = Lights::new(&s);
    let env = dark();
    let w = World { scene: &s, lights: &l, env: &env };
    let radiance = |max_bounces: u32, full_nee: u32| {
        let o = Options { max_bounces, full_nee, regularize: false, ..Default::default() };
        let mut r = Radiance::default();
        let n = 1 << 14;
        for i in 0..n {
            let mut q = Sampler::sequence(1, i, 9);
            let d = uniform_sphere(q.next_2d());
            w.trace(Ray::new(vec3(0.0, 1.8, 0.0), d), 0.0, &mut q, &o, &mut r);
        }
        r.sum.x / n as f32
    };
    for full in [1, 100] {
        close(radiance(200, full), 2.5, 0.01, "furnace radiance");
    }
    // few bounces give the first terms of the series: nothing is lost at the last surface
    let mut series = 1.0;
    for m in 0..4 {
        series += 0.6f32.powi(m + 1);
        close(radiance(m as u32, 1), series, 0.01, &format!("furnace with at most {m} bounces"));
    }
}

#[test]
fn direct_and_scattered_light_are_told_apart() {
    // receiver above an endless plane of reflectance 0.5: light from above arrives directly, light from below was scattered exactly once
    let s = scene(|t| {
        let mut m = Mesh::default();
        slab(&mut m, t.add(Material { spec: 0.0, ..Material::plain("ground", Vec3::splat(0.5), 1.0) }), [-3000.0, 3000.0], [-3000.0, 3000.0], 0.0, true);
        m
    });
    let el = 40f32.to_radians();
    let env = Env::new(&Uniform(Vec3::ONE), vec![Sun::new(vec3(0.3, el.tan() * 1.09f32.sqrt(), 1.0).normalize(), Vec3::splat(90.0))], O);
    let (sun, sky) = (90.0 * el.sin(), PI);
    for max_bounces in [0, 1, 8] {
        // one shadow ray in total would mostly go to the sun: right sum, but a noisy share of the sky
        let o = Options { max_bounces, full_nee: 9, ..Default::default() };
        let e = irradiance(&s, &env, Vec3::Y, Vec3::Y, 4096, &o);
        close(e.sun[0].x, sun, 0.002, "direct sun");
        close(e.sky[0].x, sky, 0.002, "direct sky");
        assert_eq!((e.sun[1], e.sky[1]), (Vec3::ZERO, Vec3::ZERO), "nothing above scatters light");
        let e = irradiance(&s, &env, Vec3::Y, Vec3::NEG_Y, 16384, &o);
        let k = if max_bounces == 0 { 0.0 } else { 0.5 };
        close(e.sun[1].x, k * sun, 0.005, "sunlight from the ground");
        close(e.sky[1].x, k * sky, 0.005, "sky light from the ground");
        assert!(e.sun[0].x < 1e-3 && e.sky[0].x < 1e-3, "no direct light from below: {e:?}");
    }
}

#[test]
fn nothing_is_visible_in_a_white_world() {
    // lossless materials under a uniform sky of radiance 1 disappear: every ray returns 1
    let mut b = SceneBuilder::new(MaterialTable::default());
    let mut mats = vec![];
    let mut add = |n: &str, f: &dyn Fn(&mut Material)| {
        let mut m = Material::plain(n, Vec3::ONE, 0.5);
        f(&mut m);
        mats.push(b.materials.add(m));
    };
    add("diffuse", &|m| m.spec = 0.0);
    add("plastic", &|m| m.rough = 0.2);
    add("metal", &|m| (m.metal, m.rough) = (1.0, 0.3));
    add("chrome", &|m| (m.metal, m.rough) = (1.0, 0.0));
    let lossless = Glass { r_front: Vec3::splat(0.3), r_back: Vec3::splat(0.3), t: Vec3::splat(0.7), backing: Vec3::ZERO, ghost: 0.3, coated: false, tilt: 0.001, bow: 0.001, wave: 0.001, mark: 0 };
    add("glass_x", &|m| m.glass = Some(lossless));
    for (i, &id) in mats.iter().enumerate() {
        let mut s = Soup::default();
        s.sphere(Vec3::ZERO, 0.9, 24);
        let mut m = Mesh::soup(id, &s);
        if i < 4 {
            // smooth normals
            for v in &mut m.verts {
                v.normal = oct_encode(Vec3::from(v.pos).normalize());
            }
        } else {
            m = Mesh::default();
            m.quad(id, [vec3(-0.9, -0.9, 0.0), vec3(0.9, -0.9, 0.0), vec3(0.9, 0.9, 0.0), vec3(-0.9, 0.9, 0.0)]);
            m.panes.push(Pane { w: 1.8, h: 1.8, rnd: 0.31 * 0.0 + 0.5, kind: 0 });
        }
        let mesh = b.add_mesh(m);
        b.add_instance(mesh, Affine3A::from_translation(vec3(2.0 * i as f32 - 4.0, 0.0, 0.0)));
    }
    let s = b.build(BuildOptions::default());
    let env = Env::new(&Uniform(Vec3::ONE), vec![], O);
    let l = Lights::new(&s);
    let w = World { scene: &s, lights: &l, env: &env };
    let cam = Camera::look_at(vec3(0.5, 1.0, 9.0), Vec3::ZERO, 24.0, 100, 40);
    for o in [Options { max_bounces: 64, rr_start: 20, regularize: false, ..Default::default() }, Options { max_bounces: 64, rr_start: 20, split_glass: 0, full_nee: 0, regularize: false, ..Default::default() }] {
        let mut f = Film::new(100, 40);
        f.render(&w, &cam, &o, 0..256, 8, 0);
        let c = f.color();
        for (k, name) in ["diffuse", "plastic", "metal", "chrome", "glass"].iter().enumerate() {
            // mean over the object's square
            let (mut sum, mut n) = (0.0, 0.0);
            for y in 10..30 {
                for x in k * 20 + 3..k * 20 + 17 {
                    sum += c[y * 100 + x].x;
                    n += 1.0;
                }
            }
            close(sum / n, 1.0, 0.012, name);
        }
    }
}

#[test]
fn sun_direct_and_mirrored_by_a_facade() {
    // glass wall in the plane z = 0 looking to +z, dark ground in front of it, sun at 40 degrees
    let g = Glass::from_id("glass_facade").unwrap();
    let s = scene(|t| {
        let gl = t.add(Material::plain("glass_facade", Vec3::ONE, 0.0));
        let gr = t.add(Material { spec: 0.0, ..Material::plain("ground", Vec3::ZERO, 1.0) });
        let mut m = Mesh::default();
        m.quad(gl, [vec3(-20.0, 0.0, 0.0), vec3(20.0, 0.0, 0.0), vec3(20.0, 30.0, 0.0), vec3(-20.0, 30.0, 0.0)]);
        slab(&mut m, gr, [-40.0, 40.0], [-40.0, 40.0], 0.0, true);
        m
    });
    assert_eq!(s.mirrors.len(), 1);
    assert!((s.mirrors[0].normal - Vec3::Z).length() < 1e-5);
    // placed as a mirrored instance it still looks outwards
    let mut b = SceneBuilder::new(MaterialTable::default());
    let gl = b.materials.add(Material::plain("glass_facade", Vec3::ONE, 0.0));
    let mut m = Mesh::default();
    m.quad(gl, [vec3(-20.0, 0.0, 0.0), vec3(20.0, 0.0, 0.0), vec3(20.0, 30.0, 0.0), vec3(-20.0, 30.0, 0.0)]);
    let id = b.add_mesh(m);
    b.add_instance(id, Affine3A::from_scale(vec3(-1.0, 1.0, 1.0)));
    let q = b.build(BuildOptions { merge: false, ..Default::default() });
    assert!((q.mirrors[0].normal - Vec3::Z).length() < 1e-5, "{:?}", q.mirrors);
    let (az, el) = (0.35f32, 40f32.to_radians());
    let dir = vec3(az.sin() * el.cos(), el.sin(), az.cos() * el.cos());
    let e0 = 90.0;
    let env = Env::new(&Uniform(Vec3::ZERO), vec![Sun::new(dir, Vec3::splat(e0))], O);
    let e = irradiance(&s, &env, vec3(0.0, 0.0, 5.0), Vec3::Y, 2048, &Options::default());
    close(e.sun[0].y, e0 * el.sin(), 0.002, "direct sun");
    close(e.sun[1].y, e0 * el.sin() * g.rt(dir.z, true).0.y, 0.01, "sun from the glass");
    // inside, behind the glass: direct sunlight times transmittance, nothing mirrored
    let e = irradiance(&s, &env, vec3(0.0, 0.0, -3.0), Vec3::Y, 2048, &Options::default());
    close(e.sun[0].y, e0 * el.sin() * g.rt(dir.z, true).1.y, 0.002, "sun through the glass");
    close(e.sun[1].y, 0.0, 1.0, "no mirrored sun inside");
    // too far away for the mirror image: 30 m of glass reach 30 / tan(40°) * cos = 33.6 m
    let e = irradiance(&s, &env, vec3(0.0, 0.0, 36.0), Vec3::Y, 512, &Options::default());
    close(e.sun[1].y, 0.0, 1.0, "beyond the light patch");
}

#[test]
fn light_strategies_agree() {
    // one shadow ray in total or one per strategy, with or without splitting: same picture
    let s = scene(|t| {
        let w = t.add(Material::plain("white", Vec3::splat(0.7), 0.4));
        let l = t.add(Material::emitter("lamp", vec3(30.0, 25.0, 20.0)));
        let g = t.add(Material::plain("glass_partition", Vec3::ONE, 0.0));
        let mut m = Mesh::default();
        slab(&mut m, w, [-3.0, 3.0], [-3.0, 3.0], 0.0, true);
        slab(&mut m, w, [-3.0, 3.0], [-3.0, 0.5], 2.6, false);
        slab(&mut m, l, [-0.3, 0.3], [-1.0, -0.4], 2.5, false);
        m.quad(g, [vec3(-3.0, 0.0, 0.5), vec3(3.0, 0.0, 0.5), vec3(3.0, 2.6, 0.5), vec3(-3.0, 2.6, 0.5)]);
        m.append(&Mesh::soup(w, &{ let mut b = Soup::default(); b.boxy(vec3(-1.0, 0.0, -1.5), vec3(0.0, 1.0, -0.6)); b }), &Affine3A::IDENTITY, 0);
        m
    });
    let env = Env::new(&(|d: Vec3| Vec3::splat(1.0 + d.y.max(0.0))), vec![Sun::new(vec3(0.2, 0.7, 0.6), Vec3::splat(20.0))], O);
    let p = vec3(0.8, 0.0, -0.8);
    let mut last: Option<f32> = None;
    for o in [Options { full_nee: 99, ..Default::default() }, Options { full_nee: 0, ..Default::default() }, Options { full_nee: 0, rr_start: 0, ..Default::default() }] {
        let e = irradiance(&s, &env, p, Vec3::Y, 1 << 16, &o);
        let sum = (e.sky[0] + e.sky[1] + e.sun[0] + e.sun[1] + e.lamp[0] + e.lamp[1]).y;
        if let Some(l) = last {
            close(sum, l, 0.01, "total irradiance");
        }
        last = Some(sum);
    }
}

#[test]
fn frosted_glass_passes_and_scatters_what_it_should() {
    // a wide pane above the point, frosted all over: every corner lies at the height of the band
    let build = |pane: bool, lamp: bool| scene(|t| {
        let mut m = Mesh::default();
        if lamp {
            slab(&mut m, t.add(Material::emitter("lamp", Vec3::splat(5.0))), [-0.5, 0.5], [-0.5, 0.5], 3.0, false);
        }
        if pane {
            let first = m.verts.len();
            slab(&mut m, t.add(Material::plain("glass_partition_band", Vec3::ONE, 0.0)), [-400.0, 400.0], [-400.0, 400.0], 1.5, true);
            m.verts[first..].iter_mut().for_each(|v| (v.uv, v.ext) = ([0.5, 1.0], 1 << OFFICE_BITS));
            m.panes.push(Pane { w: 1.0, h: 1.2, rnd: 0.0, kind: 4 });
        }
        m
    });
    let g = Glass { tilt: 0.0, wave: 0.0, ..Glass::from_id("glass_partition_band").unwrap() };
    assert_eq!(g.marking(vec2(0.5, 1.0), &Pane { w: 1.0, h: 1.2, rnd: 0.0, kind: 4 }), 1.0);
    // the same light from everywhere: 40 % of the mirror image and 93 % of what gets through are left
    let env = Env::new(&Uniform(Vec3::ONE), vec![], O);
    let e = irradiance(&build(true, false), &env, Vec3::ZERO, Vec3::Y, 1 << 16, &Options::default());
    let n = 4000;
    let want: f32 = (0..n).map(|i| { let c = ((i as f32 + 0.5) / n as f32).sqrt(); let (r, t) = g.rt(c, false); (0.4 * r.y + 0.93 * t.y) * PI / n as f32 }).sum();
    close((e.sky[0] + e.sky[1]).y, want, 0.01, "uniform light through frosted glass");
    // a lamp: 55 % come more or less straight, found by light samples and by chance together
    let (free, frosted) = (irradiance(&build(false, true), &dark(), Vec3::ZERO, Vec3::Y, 1 << 16, &Options::default()), irradiance(&build(true, true), &dark(), Vec3::ZERO, Vec3::Y, 1 << 16, &Options::default()));
    close(frosted.lamp[0].y, free.lamp[0].y * g.rt(0.99, false).1.y * 0.55, 0.015, "lamp behind frosted glass");
    assert!(frosted.lamp[1].y > 0.05 * free.lamp[0].y, "scattered: {}", frosted.lamp[1].y);
}

#[test]
fn a_scene_without_trees_keeps_everything_else() {
    let make = |accel| {
        let mut b = SceneBuilder::new(MaterialTable::default());
        let l = b.materials.add(Material::emitter("lamp", Vec3::ONE));
        let mut m = Mesh::default();
        slab(&mut m, l, [-1.0, 4.0], [-1.0, 1.0], 0.5, false);
        let id = b.add_mesh(m);
        b.add_instance(id, Affine3A::from_translation(vec3(2.0, 0.0, 0.0)));
        b.add_instance(id, Affine3A::from_rotation_y(1.0));
        b.build(BuildOptions { accel, merge: false, ..Default::default() })
    };
    let (a, b) = (make(true), make(false));
    let down = Ray::new(vec3(0.0, 2.0, 0.0), Vec3::NEG_Y);
    assert!(a.closest(&down).is_hit() && !b.closest(&down).is_hit() && b.transmittance(&down) == Vec3::ONE);
    assert!((a.bounds.lo - b.bounds.lo).length() + (a.bounds.hi - b.bounds.hi).length() < 1e-4, "{:?} {:?}", a.bounds, b.bounds);
    assert_eq!(Lights::new(&a).list.len(), Lights::new(&b).list.len());
}

#[test]
fn renders_are_deterministic_and_independent_of_tiles() {
    let s = scene(|t| {
        let w = t.add(Material::plain("white", Vec3::splat(0.7), 0.4));
        let mut m = Mesh::default();
        slab(&mut m, w, [-3.0, 3.0], [-3.0, 3.0], 0.0, true);
        m.append(&Mesh::soup(w, &rt_core::testscene::chair()), &Affine3A::IDENTITY, 0);
        m
    });
    let env = Env::at_time(16.0, O);
    let l = Lights::new(&s);
    let w = World { scene: &s, lights: &l, env: &env };
    let cam = Camera::look_at(vec3(1.5, 1.4, 1.8), vec3(0.0, 0.4, 0.0), 40.0, 64, 48);
    let o = Options::default();
    let mut a = Film::new(64, 48);
    a.render(&w, &cam, &o, 0..8, 3, 5);
    let mut b = Film::new(64, 48);
    for i in 0..8 {
        for (x, y) in [(32, 0), (0, 0), (32, 24), (0, 24)] {
            b.render_rect(&w, &cam, &o, x..x + 32, y..y + 24, i..i + 1, 3, 5);
        }
    }
    assert!(bytemuck::cast_slice::<_, u8>(&a.px) == bytemuck::cast_slice::<_, u8>(&b.px));
    assert!(a.color().iter().all(|c| c.is_finite() && c.min_element() >= 0.0));
}
