//! `rt-bake render` and `rt-bake info`
use crate::args::Args;
use crate::bench::process_cpu;
use crate::images::*;
use crate::project::*;
use rt_core::denoise::{denoise_film, Settings};
use rt_core::film::Film;
use rt_core::integrator::{Options, World};
use rt_core::light::Lights;
use rt_core::material::Lamps;
use rt_core::math::*;
use rt_core::scene::{BuildOptions, Scene};
use rt_core::sky::EnvOptions;
use rt_core::tonemap;
use std::path::{Path, PathBuf};
use std::time::Instant;

pub const HELP: &str = "rt-bake render --scene scene.json | --building [--levels L05,L06] [--interiors: with partitions and furniture] | --glb model.glb [--glb …]   [--ground material]
  camera (building frame B):  --cam x,y,z --look x,y,z --fov 50 (vertical)  |  --shot name (data/shots.json)  --aperture 0 --focus metres
  light:    --time 19.3  --lamps auto|on|off|office=.5,street=0  --sky clear|none|uniform|file.hdr  --sun 1 (share of the clear-sky sun added to an HDR sky)
  quality:  --spp 128  --budget seconds  --bounces 8  --split 3 (panes followed on both sides)  --clamp 0 (kilonits, default: automatic, none with --pfm)  --exact (unbiased: no clamp, no regularisation)
  image:    --w 1280  --h 720 (default: proportions of the shot, else 16:9)  --out x.png  --ev 0  --exposure N  --raw (no denoiser)  --strength .7  --pfm (also linear kilonits, noisy and _clean)  --aov (also guide images)
  other:    --tex folder (PNG texture sets, repeatable)  --geo folder (its files replace those of the same name in assets/geo)  --include 'L05/*' --exclude '*/ceiling'  --lod LOD0  --variant 0  --threads 4  --seed 0
rt-bake info  --scene scene.json      triangles, instances, materials, lamps, memory
rt-bake bench [--scene scene.json]    Mrays/s and Mpaths/s from the scene's camera, or on a built-in 1.6 M triangle scene  [--mt: also all cores]";

pub fn load(a: &Args) -> Result<Project, String> {
    let mut p = match a.text("scene") {
        Some(s) => Project::load(Path::new(s))?,
        None => Project::new(status_dir(), "data/materials.json")?,
    };
    p.use_drafts(a.text("geo").map(Path::new))?;
    let s = |k: &str| a.all(k).iter().map(|x| x.to_string()).collect::<Vec<_>>();
    let cwd = std::env::current_dir().map_err(|e| e.to_string())?;
    for g in a.all("glb") {
        let path = if cwd.join(g).is_file() { cwd.join(g) } else { status_dir().join(g) };
        p.add_glb(path.to_str().ok_or("path is not UTF-8")?, a.text("lod").unwrap_or("LOD0"), &s("include"), &s("exclude"), &[(Affine3A::IDENTITY, a.or("variant", 0)?, 0)])?;
    }
    if a.flag("building") {
        let levels: Vec<&str> = a.text("levels").map_or(vec![], |l| l.split(',').collect());
        p.add_building(&serde_json::json!({ "levels": levels, "interiors": a.flag("interiors") }))?;
    }
    if let Some(m) = a.text("ground") {
        p.add_ground(m, 0.0, 400.0);
    }
    p.textures.extend(a.all("tex").iter().map(PathBuf::from));
    if let Some(n) = a.text("shot") {
        p.camera = Some(shot(n)?);
        p.time = p.camera.unwrap().time.unwrap_or(p.time);
    }
    p.time = a.or("time", p.time)?;
    match a.text("sky") {
        None => {}
        Some("clear") => p.sky = SkyDesc::Clear,
        Some("none") => p.sky = SkyDesc::None,
        Some("uniform") => p.sky = SkyDesc::Uniform(Vec3::ONE),
        Some(f) => p.sky = SkyDesc::Hdr { path: f.into(), rot: 0.0, scale: 1.0, sun: a.or("sun", 0.0)? },
    }
    match a.text("lamps") {
        None => {}
        Some("auto") => p.lamps = None,
        Some(s @ ("on" | "off")) => p.lamps = parse_lamps(&serde_json::Value::from(s)),
        Some(s) => {
            let mut l = p.lamp_state();
            for kv in s.split(',') {
                let (k, v) = kv.split_once('=').ok_or(format!("--lamps: '{kv}'"))?;
                l.0[Lamps::index(k).ok_or(format!("--lamps: unknown channel '{k}'"))?] = v.parse().map_err(|_| format!("--lamps: '{kv}'"))?;
            }
            p.lamps = Some(l);
        }
    }
    Ok(p)
}
fn threads(a: &Args) -> Result<(), String> {
    if let Some(n) = a.get::<usize>("threads")? {
        rayon::ThreadPoolBuilder::new().num_threads(n).build_global().map_err(|e| e.to_string())?;
    }
    Ok(())
}
pub fn build(p: &mut Project) -> (Scene, Lights) {
    p.load_textures();
    let lamps = p.lamp_state();
    let mut scene = std::mem::take(&mut p.builder).build(BuildOptions::default());
    scene.lamps = lamps;
    let lights = Lights::new(&scene);
    for w in &p.warnings {
        eprintln!("warning: {w}");
    }
    if !scene.materials.missing.is_empty() {
        eprintln!("warning: materials not in the table (neutral grey): {}", scene.materials.missing.join(", "));
    }
    (scene, lights)
}

pub fn render(a: &Args) -> Result<(), String> {
    threads(a)?;
    let t = Instant::now();
    let mut p = load(a)?;
    let t_load = t.elapsed().as_secs_f32();
    let t = Instant::now();
    let (scene, lights) = build(&mut p);
    let t_build = t.elapsed().as_secs_f32();
    let env = p.env(EnvOptions::default())?;
    let world = World { scene: &scene, lights: &lights, env: &env };

    // default view: the whole model from the front right
    let b = scene.bounds;
    let auto = || {
        let (c, r) = (world_to_b(b.center()), b.extent().length() * 0.5);
        Shot::new(c + vec3(0.55, -0.75, 0.42).normalize() * r.min(60.0) * 2.4, c, 40.0)
    };
    let mut c = p.camera.unwrap_or_else(auto);
    c.eye = a.vec3("cam")?.unwrap_or(c.eye);
    c.look = a.vec3("look")?.unwrap_or(c.look);
    c.fov = a.or("fov", c.fov)?;
    let w = a.or("w", 1280usize)?;
    let h = a.or("h", (w as f32 * c.size.y / c.size.x).round().max(1.0) as usize)?;
    let mut cam = c.camera(w, h);
    cam.aperture = a.or("aperture", 0.0)?;
    cam.focus = a.or("focus", (c.look - c.eye).length())?;

    let spp: u32 = a.or("spp", 128)?;
    let log2 = spp.max(1).next_power_of_two().trailing_zeros();
    let seed = a.or("seed", 0)?;
    let mut o = Options { max_bounces: a.or("bounces", 8)?, split_glass: a.or("split", Options::default().split_glass)?, ..Default::default() };
    // a quick look at the scene sets exposure and the firefly limit
    let ev: f32 = a.or("ev", 0.0)?;
    let (pw, ph) = ((w / 8).max(1), (h / 8).max(1));
    let mut pre = Film::new(pw, ph);
    let small = cam.resized(pw as u32, ph as u32);
    pre.render(&world, &small, &o, 0..8, 3, seed ^ 0x55);
    let exposure = match a.get::<f32>("exposure")? {
        Some(e) => e,
        None => tonemap::auto_exposure(&pre.color(), 0.18, ev),
    };
    if a.flag("exact") {
        (o.regularize, o.clamp) = (false, 0.0);
    } else {
        // the limit takes light away where small bright lamps are seen in a mirror or a hidden strip lights a room: not in pictures that others are measured by
        o.clamp = a.or("clamp", if a.flag("pfm") { 0.0 } else { 12.0 / exposure })?;
    }
    let budget: f32 = a.or("budget", f32::INFINITY)?;
    let mut film = Film::new(w, h);
    let (t, cpu) = (Instant::now(), process_cpu());
    let mut done = 0;
    while done < spp {
        let n = (done.max(2)).min(spp - done).min(32);
        film.render(&world, &cam, &o, done..done + n, log2, seed);
        done += n;
        let e = t.elapsed().as_secs_f32();
        if done < spp && e * (done + n) as f32 / done as f32 > budget {
            eprintln!("stopped at {done} of {spp} samples per pixel: time budget");
            break;
        }
    }
    let (t_render, cpu) = (t.elapsed().as_secs_f32(), (process_cpu() - cpu).max(0.01));
    let paths = (w * h * done as usize) as f64 / 1e6;
    let l = film.layers();
    let t = Instant::now();
    let color = if a.flag("raw") { l.color.clone() } else { denoise_film(&film, &cam, &Settings { k: a.or("strength", Settings::default().k)?, ..Default::default() }) };
    let t_denoise = t.elapsed().as_secs_f32();
    let out = PathBuf::from(a.text("out").unwrap_or("render.png"));
    write_png(&out, w, h, &tonemap::to_srgb8(&color, exposure, true))?;
    let side = |s: &str| out.with_file_name(format!("{}_{s}.png", out.file_stem().and_then(|s| s.to_str()).unwrap_or("render")));
    if a.flag("pfm") {
        write_pfm(&out.with_extension("pfm"), w, h, &l.color)?;
        if !a.flag("raw") {
            write_pfm(&out.with_file_name(format!("{}_clean.pfm", out.file_stem().and_then(|s| s.to_str()).unwrap_or("render"))), w, h, &color)?;
        }
    }
    if a.flag("aov") {
        write_png(&side("noisy"), w, h, &tonemap::to_srgb8(&l.color, exposure, true))?;
        write_png(&side("albedo"), w, h, &tonemap::to_srgb8(&l.albedo, 1.0, false))?;
        write_png(&side("normal"), w, h, &l.normal.iter().flat_map(|n| (*n * 127.5 + Vec3::splat(127.5)).to_array().map(|v| v as u8)).collect::<Vec<_>>())?;
    }
    let (unique, total, _, bytes) = scene.stats();
    println!(
        "{}: {w}x{h}, {done} spp in {t_render:.1} s ({:.2} Mpaths/s, {:.2} per CPU second), denoise {t_denoise:.1} s, load {t_load:.1} s, build {t_build:.1} s | {unique} triangles ({total} with instances, {} MB BVH), {} lamps | time {:.2} h, sun {:.1} deg, exposure {exposure:.4}, noise {:.3}",
        out.display(), paths / t_render as f64, paths / cpu, bytes / 1_000_000, lights.list.len(), p.time, p.sun_elevation(), film.noise()
    );
    Ok(())
}

pub fn info(a: &Args) -> Result<(), String> {
    let mut p = load(a)?;
    let t = Instant::now();
    let (s, l) = build(&mut p);
    let (unique, total, entries, bytes) = s.stats();
    let b = s.bounds;
    println!("triangles   {unique} unique, {total} with instances; {} meshes, {} instances, {entries} TLAS entries", s.meshes.len(), s.insts.len());
    println!("memory      BVH {} MB, vertices {} MB, textures {} MB; built in {:.2} s", bytes / 1_000_000, s.meshes.iter().map(|m| m.verts.len() * 32).sum::<usize>() / 1_000_000, s.materials.sets.iter().flat_map(|t| [&t.albedo, &t.normal, &t.arh]).flatten().map(|t| t.bytes()).sum::<usize>() / 1_000_000, t.elapsed().as_secs_f32());
    let (lo, hi) = (world_to_b(b.lo), world_to_b(b.hi));
    println!("bounds (B)  x {:.2}..{:.2}  y {:.2}..{:.2}  z {:.2}..{:.2}", lo.x, hi.x, hi.y, lo.y, lo.z, hi.z);
    println!("lamps       {} emissive triangles, {:.0} klm; {} mirroring façades", l.list.len(), l.flux, s.mirrors.len());
    let mut area = vec![(0f64, 0usize); s.materials.list.len()];
    for i in &s.insts {
        let m = &s.meshes[i.mesh as usize];
        for (k, &t) in m.mat.iter().enumerate() {
            let q = m.tri(k as u32).map(|p| i.xf.transform_point3(p));
            let e = &mut area[(t & !rt_core::scene::CLOSED) as usize];
            e.0 += 0.5 * (q[1] - q[0]).cross(q[2] - q[0]).length() as f64;
            e.1 += 1;
        }
    }
    let mut order: Vec<usize> = (0..area.len()).filter(|&i| area[i].1 > 0).collect();
    order.sort_by(|&a, &b| area[b].0.total_cmp(&area[a].0));
    println!("materials   (area m², triangles)");
    for i in order {
        let m = &s.materials.list[i];
        println!("  {:<24} {:>10.1} {:>9}{}{}", m.name, area[i].0, area[i].1, if m.is_emissive() { "  lamp" } else { "" }, if m.tex.is_some() { "  textured" } else { "" });
    }
    Ok(())
}
