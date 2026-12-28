//! `rt-bake view`: a storey lit by the finished files, computed the way the app does it (diffuse light only): shows seams, blotches and steps within seconds.
//! `--sheet` shows every room of the storey by day and at night. With `--truth N` the light of the same picture is also path traced with N samples per pixel, and the two are compared.
use crate::args::Args;
use crate::atlas;
use crate::bake::{self, lobes, Stage, LAMPS};
use crate::house::house;
use crate::images::*;
use crate::project::*;
use rt_core::bsdf::Bsdf;
use rt_core::bvh::Ray;
use rt_core::camera::Camera;
use rt_core::integrator::{Options, Source, Visitor, World};
use rt_core::material::Lamps;
use rt_core::math::*;
use rt_core::par;
use rt_core::sampler::Sampler;
use rt_core::sky::{solar, Env, EnvOptions};
use rt_core::tonemap;
use serde_json::Value;
use std::path::{Path, PathBuf};

fn numbers<const N: usize>(v: &Value, other: f32) -> [f32; N] {
    std::array::from_fn(|i| if v.is_number() { v } else { &v[i] }.as_f64().map_or(other, |x| x as f32))
}
fn tint(v: &Value) -> [Vec3; 2] {
    [0, 1].map(|i| Vec3::from(numbers::<3>(&v[i], 1.0)))
}

/// Maps of one storey as in manifest.json
pub struct Baked {
    size: usize,
    px: Vec<Vec<u8>>,
    scale: [[f32; 4]; 4],
    pub(crate) tint: [Vec3; 2],
}
impl Baked {
    pub fn load(dir: &Path, level: &str, variant: &str, res: &str) -> Result<Baked, String> {
        let m = json(&dir.join("manifest.json"))?;
        let mut e = &m["lightmaps"][level];
        if let Some(s) = e.as_str() {
            e = &m["lightmaps"][s];
        }
        let v = if e["scale"][variant].is_array() { variant } else { "A" };
        let files = &e["lm"][v];
        let mut parts = files.as_array().ok_or(format!("manifest.json: no maps of {level}"))?.iter().map(|f| { let p = dir.join(f.as_str().unwrap_or("")); std::fs::read(&p).map_err(|e| format!("{}: {e}", p.display())) }).collect::<Result<Vec<_>, _>>()?;
        if res == "low" {
            parts.truncate(1);
        }
        let d = lm_codec::decode(&parts.iter().map(|p| &p[..]).collect::<Vec<_>>()).filter(|d| d.channels == 16).ok_or(format!("{files}: not readable"))?;
        let size = d.size;
        let px = d.rgba().chunks_exact(size * size * 4).map(|c| c.to_vec()).collect();
        Ok(Baked { size, px, scale: std::array::from_fn(|i| numbers(&e["scale"][v][i], 1.0)), tint: tint(&e["tint"][v]) })
    }
    pub fn size(&self) -> usize {
        self.size
    }
    /// The same as `read` for one texel
    pub fn texel(&self, x: usize, y: usize) -> [f32; 16] {
        std::array::from_fn(|c| { let v = self.px[c / 4][(y * self.size + x) * 4 + c % 4] as f32 / 255.0; if c == 15 { v } else { v * v * self.scale[c / 4][c % 4] } })
    }
    /// 15 channels and the place between the two colours of the daylight
    pub fn read(&self, uv: Vec2) -> [f32; 16] {
        let n = self.size;
        let p = (uv * n as f32 - 0.5).clamp(Vec2::ZERO, Vec2::splat(n as f32 - 1.001));
        let (x, y) = (p.x as usize, p.y as usize);
        let (fx, fy) = (p.x - x as f32, p.y - y as f32);
        std::array::from_fn(|c| {
            let at = |x: usize, y: usize| self.px[c / 4][(y * n + x) * 4 + c % 4] as f32 / 255.0;
            let v = lerp(lerp(at(x, y), at(x + 1, y), fx), lerp(at(x, y + 1), at(x + 1, y + 1), fx), fy);
            if c == 15 { v } else { v * v * self.scale[c / 4][c % 4] }
        })
    }
}
/// Irradiance volume of one storey
pub struct Volume {
    px: Vec<u8>,
    org: [f32; 2],
    step: f32,
    size: [usize; 2],
    heights: Vec<f32>,
    scale: [f32; 15],
    pub(crate) tint: Vec3,
    ffl: f32,
}
impl Volume {
    pub fn load(dir: &Path, level: &str) -> Result<Volume, String> {
        let v = &json(&dir.join("manifest.json"))?["volume"];
        let list: Vec<&str> = v["levels"].as_array().into_iter().flatten().filter_map(|l| l.as_str()).collect();
        let i = list.iter().position(|l| *l == level).ok_or(format!("manifest.json: no volume of {level}"))?;
        let mut b = std::fs::read(dir.join(v["file"].as_str().unwrap_or(""))).map_err(|e| e.to_string())?;
        if v["packed"] == true {
            b = lm_codec::volume::decode(&b).ok_or("the light volume cannot be read")?.1;
        }
        let size = numbers::<2>(&v["size"], 0.0).map(|v| v as usize);
        let heights: Vec<f32> = v["heightsOf"][level].as_array().or(v["heights"].as_array()).into_iter().flatten().map(|h| h.as_f64().unwrap_or(0.0) as f32).collect();
        let n = size[0] * size[1] * heights.len() * 60;
        Ok(Volume { px: b.get(i * n..(i + 1) * n).ok_or("the light volume is too short")?.to_vec(), org: numbers(&v["origin"], 0.0), step: numbers::<1>(&v["step"], 1.0)[0], size, heights, scale: numbers(&v["scale"], 1.0), tint: Vec3::from(numbers::<3>(&v["tint"][i], 1.0)), ffl: atlas::storey(level)?.1 })
    }
    /// Point and normal in the world frame
    pub fn read(&self, p: Vec3, n: Vec3) -> [f32; 15] {
        let (p, n) = (world_to_b(p), world_to_b(n));
        let at = |v: f32, n: usize| { let v = v.clamp(0.0, n as f32 - 1.0); let i = (v as usize).min(n - 2); (i, v - i as f32) };
        let (x, fx) = at((p.x - self.org[0]) / self.step, self.size[0]);
        let (y, fy) = at((p.y - self.org[1]) / self.step, self.size[1]);
        let (z, h) = (p.z - self.ffl, &self.heights);
        let k = (0..h.len() - 1).rev().find(|&k| z >= h[k]).unwrap_or(0);
        let fz = ((z - h[k]) / (h[k + 1] - h[k])).clamp(0.0, 1.0);
        let mut out = [0f32; 15];
        for i in 0..8 {
            let w = [1.0 - fx, fx][i & 1] * [1.0 - fy, fy][i >> 1 & 1] * [1.0 - fz, fz][i >> 2];
            let o = (((k + (i >> 2)) * self.size[1] + y + (i >> 1 & 1)) * self.size[0] + x + (i & 1)) * 60;
            for (c, out) in out.iter_mut().enumerate() {
                let q = &self.px[o + c * 4..][..4];
                let d = |i: usize| (q[i] as f32 / 127.5 - 1.0) * 1.5;
                *out += w * sq(q[0] as f32 / 255.0) * self.scale[c] * (1.0 + d(1) * n.x + d(2) * n.y + d(3) * n.z).max(0.0);
            }
        }
        out
    }
}

/// What turns the channels into light at one moment, as src/render/sky.js does it
pub struct Moment {
    pub low: [Vec3; 4],
    pub zenith: Vec3,
    /// per sun key
    pub sun: [Vec3; 7],
    pub env: Env,
}
impl Moment {
    pub fn new(hours: f64) -> Moment {
        house(); // sets the place
        let env = Env::at_time(hours, EnvOptions::default());
        // mean radiance of the four lobes and of the upper part of the sky
        let (mut low, mut zenith) = ([(Vec3::ZERO, 0f32); 4], (Vec3::ZERO, 0f32));
        const N: usize = 256;
        for i in 0..N * N {
            // even in solid angle
            let (y, f) = (((i / N) as f32 + 0.5) / N as f32, ((i % N) as f32 + 0.5) / N as f32 * std::f32::consts::TAU);
            let r = (1.0 - y * y).sqrt();
            let d = vec3(r * f.cos(), y, r * f.sin());
            let l = env.radiance(d);
            if y > bake::LOW {
                zenith = (zenith.0 + l, zenith.1 + 1.0);
            } else {
                low.iter_mut().zip(lobes(d)).for_each(|(s, w)| *s = (s.0 + l * w, s.1 + w));
            }
        }
        let e = env.suns.iter().map(|s| s.illuminance).sum::<Vec3>();
        let k = &house().keys;
        let i = (0..6).rev().find(|&i| hours >= k[i]).unwrap_or(0);
        let f = ((hours - k[i]) / (k[i + 1] - k[i])).clamp(0.0, 1.0) as f32;
        let sun = std::array::from_fn(|j| e * if j == i { 1.0 - f } else if j == i + 1 { f } else { 0.0 });
        Moment { low: low.map(|s| s.0 / s.1), zenith: zenith.0 / zenith.1, sun, env }
    }
    pub fn day(&self, c: &[f32]) -> Vec3 {
        (0..4).map(|i| self.low[i] * c[i]).sum::<Vec3>() + self.zenith * c[4] + (0..7).map(|i| self.sun[i] * c[5 + i]).sum::<Vec3>()
    }
}

struct Sum(Vec3);
impl Visitor for Sum {
    fn light(&mut self, _: Source, _: u32, v: Vec3) {
        self.0 += v;
    }
}

/// First surface behind any glass: what is seen of it, its position, normal, colour, the light it gives off itself, its place in the map
pub(crate) struct Seen {
    pub through: Vec3,
    pub p: Vec3,
    pub sp: Vec3,
    pub n: Vec3,
    pub err: f32,
    pub albedo: Vec3,
    pub own: Vec3,
    pub uv: Option<Vec2>,
    pub office: bool,
}
/// A storey at one moment, lit by the finished files
pub(crate) struct Lit<'a> {
    pub st: &'a Stage,
    pub maps: &'a Baked,
    pub vol: Option<&'a Volume>,
    pub m: Moment,
    /// office, common, retail
    pub lamps: [f32; 3],
    /// everything has the same colour
    pub white: bool,
}
impl Lit<'_> {
    pub(crate) fn find(&self, mut r: Ray, spread: f32) -> Result<Seen, Vec3> {
        let st = self.st;
        let (mut tr, mut dist) = (Vec3::ONE, 0.0);
        for _ in 0..8 {
            let hit = st.scene.closest(&r);
            if !hit.is_hit() {
                break;
            }
            dist += hit.t;
            let f = st.scene.surface(&hit);
            let c = -f.ng.dot(r.dir);
            if let Some(g) = &st.scene.material(hit.inst, hit.prim).glass {
                if !(f.closed && c < 0.0) {
                    tr *= g.rt(c.abs(), c > 0.0).1;
                }
                r = Ray::new(offset_origin(f.p, r.dir, f.err), r.dir);
                continue;
            }
            let flip = |v: Vec3| if c > 0.0 { v } else { -v };
            let (q, _) = st.scene.params(&f, flip(f.ns), spread * dist);
            let b = Bsdf::new(&q, flip(f.ns), flip(f.ng), -r.dir);
            return Ok(Seen { through: tr, p: f.p, sp: f.shadow_p, n: flip(f.ns), err: f.err, albedo: if self.white { Vec3::splat(0.6) } else { b.diffuse_albedo() }, own: st.scene.emission(f.mat, f.office, c > 0.0), uv: st.scene.lightmap_uv(hit.inst, hit.prim, f.bary).filter(|_| c > 0.0), office: f.office > 0 });
        }
        Err(tr * self.m.env.radiance(r.dir))
    }
    /// The channels of the light on it and the tone of its daylight
    pub(crate) fn light(&self, f: &Seen) -> ([f32; 16], Vec3) {
        match (f.uv, self.vol) {
            (Some(uv), _) => { let c = self.maps.read(uv); (c, self.maps.tint[0].lerp(self.maps.tint[1], c[15])) }
            (None, Some(v)) => { let c = v.read(f.p + f.n * 0.1, f.n); (std::array::from_fn(|i| if i < 15 { c[i] } else { 0.0 }), v.tint) }
            _ => ([0.0; 16], Vec3::ONE),
        }
    }
    pub fn shade(&self, f: &Seen, sm: &mut Sampler) -> Vec3 {
        let (c, t) = self.light(f);
        let mut e = self.m.day(&c) * t + vec3(c[12], c[13], c[14]) * if f.office { self.lamps[0] } else { self.lamps[1] };
        for sun in &self.m.env.suns {
            let d = sun.sample(sm.next_2d());
            let c = d.dot(f.n);
            if c > 0.0 {
                e += sun.illuminance * self.st.scene.transmittance(&Ray::new(offset_origin(f.sp, f.n, f.err + 1e-4), d)) * c;
            }
        }
        f.through * (f.own + f.albedo * e * std::f32::consts::FRAC_1_PI)
    }
    fn picture(&self, cam: &Camera, aa: u32) -> Vec<Vec3> {
        let (w, h) = (cam.width as usize, cam.height as usize);
        par::map(w * h, |i| {
            (0..aa).map(|k| {
                let mut sm = Sampler::pixel((i % w) as u32, (i / w) as u32, k, aa.next_power_of_two().trailing_zeros(), 3);
                self.find(cam.ray((i % w) as u32, (i / w) as u32, sm.next_2d(), Vec2::ZERO), cam.spread()).map_or_else(|sky| sky, |f| self.shade(&f, &mut sm))
            }).sum::<Vec3>() / aa as f32
        })
    }
}

/// A camera in every room: from one corner towards the one that is farthest away; where a plant, a column or an open door stands right before it, the next best pair of corners
fn cameras(level: &str, st: &Stage) -> Result<Vec<(String, Shot)>, String> {
    let ffl = atlas::storey(level)?.1;
    let v = json(&status_dir().join(format!("data/plan/{level}.json")))?;
    let mut out = vec![];
    for r in v["rooms"].as_array().into_iter().flatten() {
        let q: Vec<Vec2> = r["poly"].as_array().into_iter().flatten().map(|p| Vec2::from(numbers::<2>(p, 0.0))).collect();
        let area = 0.5 * (0..q.len()).map(|i| q[i].perp_dot(q[(i + 1) % q.len()])).sum::<f32>().abs();
        if q.len() < 3 || area < 7.0 || matches!(r["kind"].as_str(), Some("shaft" | "utility")) {
            continue;
        }
        let inside = |p: Vec2| (0..q.len()).filter(|&i| { let (a, b) = (q[i], q[(i + 1) % q.len()]); (a.y > p.y) != (b.y > p.y) && p.x < a.x + (p.y - a.y) / (b.y - a.y) * (b.x - a.x) }).count() % 2 == 1;
        // corners moved inwards
        let corner = |i: usize| -> Option<Vec2> { let n = q.len(); let (a, b) = ((q[i] - q[(i + n - 1) % n]).normalize_or_zero(), (q[(i + 1) % n] - q[i]).normalize_or_zero()); [1.0, -1.0].iter().map(|s| q[i] + (a.perp() + b.perp()) * 0.45 * *s).find(|p| inside(*p)) };
        let mut pairs = vec![];
        for i in 0..q.len() {
            for j in 0..q.len() {
                if let (Some(a), Some(b)) = (corner(i), corner(j)) {
                    // far away, but not only down a narrow strip
                    let l = (b - a).length();
                    if l > 1.5 && (0..=24).all(|k| inside(a.lerp(b, k as f32 / 24.0))) {
                        pairs.push((l, a, b));
                    }
                }
            }
        }
        pairs.sort_by(|p, q| q.0.total_cmp(&p.0));
        let edge = |p: Vec2| (0..q.len()).map(|i| { let (a, b) = (q[i], q[(i + 1) % q.len()]); p.distance(a.lerp(b, ((p - a).dot(b - a) / (b - a).length_squared().max(1e-9)).clamp(0.0, 1.0))) }).fold(f32::MAX, f32::min);
        // share of the picture that something within 0.9 m takes, other than the walls
        let near = |s: &Shot| {
            let c = s.camera(16, 9);
            let hit = |i: u32| { let r = c.ray(i % 16, i / 16, vec2(0.5, 0.5), Vec2::ZERO); let h = st.scene.closest(&r); h.is_hit() && h.t < 0.9 && edge(world_to_b(r.org + r.dir * h.t).truncate()) > 0.12 };
            (0..144).filter(|&i| hit(i)).count() as f32 / 144.0
        };
        let far = pairs.first().map_or(0.0, |p| p.0);
        let shots = pairs.iter().filter(|p| p.0 > 0.5 * far).take(40).map(|p| Shot::new(p.1.extend(ffl + 1.65), p.2.extend(ffl + 1.1), 78.0));
        if let Some((_, s)) = shots.map(|s| ((near(&s) - 0.1).max(0.0), s)).min_by(|p, q| p.0.total_cmp(&q.0)) {
            out.push((r["id"].as_str().unwrap_or("?").to_string(), s));
        }
    }
    Ok(out)
}

pub fn view(args: &Args) -> Result<(), String> {
    bake::threads(args)?;
    let (a, variant, _) = bake::load(args)?;
    let dir = PathBuf::from(args.text("bake").ok_or("--bake folder with manifest.json")?);
    let maps = Baked::load(&dir, &a.level, &variant, args.text("res").unwrap_or("high"))?;
    let vol = Volume::load(&dir, &a.level).ok();
    let mut st = Stage::new(&a, &variant, args.text("geo").map(Path::new), !args.flag("empty"))?;
    let dimmers = |hours: f64| match args.text("lamps") {
        Some("on") => [1.0; 3],
        Some("off") => [0.0; 3],
        _ => { let l = Lamps::auto(solar::sun(hours, solar::site()).elevation.to_degrees() as f32); LAMPS.map(|n| l.0[Lamps::index(n.0).unwrap()]) }
    };
    let set = |st: &mut Stage, lamps: [f32; 3]| LAMPS.iter().zip(lamps).for_each(|(n, v)| st.scene.lamps.0[Lamps::index(n.0).unwrap()] = v);
    let out = PathBuf::from(args.text("o").unwrap_or("view.png"));
    let white = args.flag("light");
    let aa: u32 = args.or("aa", 4)?;
    if args.flag("sheet") {
        // every room, once by day and once with lamps only
        let list = cameras(&a.level, &st)?;
        let (w, h) = (args.or("w", 640)?, args.or("w", 640)? * 9 / 16);
        let across = args.or("across", 3usize)?;
        let mut sheet = vec![0u8; across * w * list.len().div_ceil(across) * h * 3];
        for (hours, name) in [(args.or("time", house().hour(10.5))?, "day"), (house().hour(21.0), "night")] {
            let lamps = if name == "day" { [0.34, 0.75, 0.55] } else { [1.0; 3] };
            set(&mut st, lamps);
            let l = Lit { st: &st, maps: &maps, vol: vol.as_ref(), m: Moment::new(hours), lamps, white };
            for (i, (room, s)) in list.iter().enumerate() {
                let px = l.picture(&s.camera(w, h), aa);
                let q = tonemap::to_srgb8(&px, tonemap::auto_exposure(&px, 0.18, 0.0), true);
                (0..h).for_each(|y| { let o = ((i / across * h + y) * across * w + i % across * w) * 3; sheet[o..o + w * 3].copy_from_slice(&q[y * w * 3..(y + 1) * w * 3]); });
                if name == "day" {
                    println!("{},{}: {room}, --cam {:.2},{:.2},{:.2} --look {:.2},{:.2},{:.2} --fov {}", i / across, i % across, s.eye.x, s.eye.y, s.eye.z, s.look.x, s.look.y, s.look.z, s.fov);
                }
            }
            write_png(&out.with_file_name(format!("{}_{name}.png", out.file_stem().and_then(|s| s.to_str()).unwrap_or("sheet"))), across * w, list.len().div_ceil(across) * h, &sheet)?;
        }
        return Ok(());
    }
    let hours: f64 = args.or("time", house().hour(10.5))?;
    let lamps = dimmers(hours);
    set(&mut st, lamps);
    let mut s = Shot::new(args.vec3("cam")?.ok_or("--cam x,y,z")?, args.vec3("look")?.ok_or("--look x,y,z")?, args.or("fov", 60.0)?);
    s.time = Some(hours);
    let w: usize = args.or("w", 960)?;
    let h: usize = args.or("h", w * 9 / 16)?;
    let truth: u32 = args.or("truth", 0)?;
    let l = Lit { st: &st, maps: &maps, vol: vol.as_ref(), m: Moment::new(hours), lamps, white };
    let world = World { scene: &st.scene, lights: &st.lights, env: &l.m.env };
    let cam = s.camera(w, h);
    let px = l.picture(&cam, aa);
    // what is at a point of the picture
    for q in args.all("pick") {
        let v: Vec<f32> = q.split(',').filter_map(|v| v.parse().ok()).collect();
        if let ([x, y], Ok(f)) = (&v[..], l.find(cam.ray(v[0] as u32, v[1] as u32, vec2(0.5, 0.5), Vec2::ZERO), 0.0)) {
            println!("{x},{y}: B {:?}, normal {:?}, light {:?}", world_to_b(f.p), world_to_b(f.n), f.uv.map(|uv| maps.read(uv)));
            if let Some(uv) = f.uv {
                let c = a.face_at((uv.x * a.size as f32) as usize, (uv.y * a.size as f32) as usize).map(|f| &a.charts[f.chart as usize]);
                println!("  texel {:.1} {:.1} of {}, {c:?}", uv.x * maps.size as f32, uv.y * maps.size as f32, maps.size);
            }
        }
    }
    let exposure = match args.get::<f32>("exposure")? {
        Some(e) => e,
        None => tonemap::auto_exposure(&px, 0.18, args.or("ev", 0.0)?),
    };
    write_png(&out, w, h, &tonemap::to_srgb8(&px, exposure, true))?;
    println!("{}: {hours:.2} h, lamps {lamps:?}, exposure {exposure:.4}", out.display());
    if truth == 0 {
        return Ok(());
    }
    // the same first surfaces, their light traced from scratch, at a quarter of the width
    let (tw, th) = (w / 4, h / 4);
    let cam = s.camera(tw, th);
    let o = Options { max_bounces: 16, rr_start: 4, split_glass: 0, clamp: 0.0, ..Default::default() };
    let rows: Vec<(Vec3, Vec3)> = par::map(tw * th, |i| {
        let (x, y) = ((i % tw) as u32, (i / tw) as u32);
        let mut sm = Sampler::pixel(x, y, 0, 0, 3);
        match l.find(cam.ray(x, y, vec2(0.5, 0.5), Vec2::ZERO), cam.spread()) {
            Err(sky) => (sky, sky),
            Ok(f) => {
                let mut v = Sum(Vec3::ZERO);
                for k in 0..truth {
                    let mut s = Sampler::pixel(x, y, k, truth.next_power_of_two().trailing_zeros(), 21);
                    world.irradiance(f.p, f.n, f.err + 1e-4, &mut s, &o, &mut v);
                }
                let map = (0..16).map(|_| l.shade(&f, &mut sm)).sum::<Vec3>() / 16.0;
                (map, f.through * (f.own + f.albedo * v.0 * (std::f32::consts::FRAC_1_PI / truth as f32)))
            }
        }
    });
    let side = |s: &str| out.with_file_name(format!("{}_{s}.png", out.file_stem().and_then(|s| s.to_str()).unwrap_or("view")));
    write_png(&side("truth"), tw, th, &tonemap::to_srgb8(&rows.iter().map(|r| r.1).collect::<Vec<_>>(), exposure, true))?;
    write_png(&side("small"), tw, th, &tonemap::to_srgb8(&rows.iter().map(|r| r.0).collect::<Vec<_>>(), exposure, true))?;
    let (nx, ny) = (8, 6);
    println!("light of the maps / traced light, in {nx} x {ny} parts of the picture (all: {:.3})", rows.iter().map(|r| luminance(r.0) as f64).sum::<f64>() / rows.iter().map(|r| luminance(r.1) as f64).sum::<f64>());
    for j in 0..ny {
        let line: Vec<String> = (0..nx)
            .map(|i| {
                let (mut a, mut b) = (0f64, 0f64);
                for y in j * th / ny..(j + 1) * th / ny {
                    for x in i * tw / nx..(i + 1) * tw / nx {
                        let r = &rows[y * tw + x];
                        (a, b) = (a + luminance(r.0) as f64, b + luminance(r.1) as f64);
                    }
                }
                format!("{:.2}", a / b.max(1e-9))
            })
            .collect();
        println!("  {}", line.join("  "));
    }
    Ok(())
}
