//! `rt-bake bake`: transfer light maps of one storey (channels: CONTRACT section 6). Three steps:
//! 1. direct sunlight of all sun keys on every texel (only a source for the next steps, the app draws it itself with shadow maps);
//! 2. a coarse map (a quarter of the resolution) with all bounces, by path tracing;
//! 3. the final map: every texel looks around once; what it sees is lit by the maps of steps 1 and 2. Only surfaces without a place in the atlas (furniture,
//!    the world outside) are traced further.
//! Step 3 works in bands of 32 rows and appends them to a file, so an interrupted or time-limited run continues where it stopped.
use crate::args::Args;
use crate::atlas::{self, Atlas};
use crate::bench::process_cpu;
use crate::project::*;
use rt_core::bvh::Ray;
use rt_core::integrator::{Contact, Known, Options, Source, Visitor, World};
use rt_core::light::Lights;
use rt_core::material::{flag, Lamps};
use rt_core::math::*;
use rt_core::par;
use rt_core::sampler::Sampler;
use rt_core::scene::{BuildOptions, Scene};
use rt_core::sky::{solar, Env, EnvOptions, Sun};
use std::collections::HashMap;
use std::f32::consts::PI;
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::time::Instant;

/// 0-3 low sky by azimuth (B: +x +y -x -y), 4 zenith, 5-11 sun keys (bounced light only), 12-14 lamps r g b, 15 ambient occlusion, 16-18 r g b of all
/// daylight channels together, of which only the colour is used
pub const CHANNELS: usize = 19;
pub const ZENITH: usize = 4;
pub const SUN: usize = 5;
pub const LAMP: usize = 12;
pub const AO: usize = 15;
pub const DAY: usize = 16;
/// weights of the channels in the colour of the daylight: kilonits of a clear sky, kilolux of the sun (spread over the keys)
const SKY_PART: f32 = 5.0;
const SUN_PART: f32 = 25.0;
/// plane of the band file with the covered share of every texel
pub const COVER: usize = 2 * CHANNELS;
/// local times of the sun keys, as in src/render/sky.js
pub const SUN_KEYS: [f64; 7] = [6.0 + 40.0 / 60.0, 8.0, 10.0, 12.0 + 40.0 / 60.0, 15.0, 17.0, 18.0 + 40.0 / 60.0];
/// sine of the elevation where "low sky" ends (35 degrees)
const LOW: f32 = 0.573_576_4;
/// rays start this far above a surface, metres
const LIFT: f32 = 5e-4;
pub const BAND: usize = 32;

/// Everything the light needs: one storey with its neighbours, the envelope and the ground
pub struct Stage {
    pub scene: Scene,
    pub lights: Lights,
    pub env: Env,
    /// colour of sunlight behind the façade glass, luminance 1
    pub sun_tint: Vec3,
    pub warnings: Vec<String>,
}
impl Stage {
    /// `geo`: folder whose files replace those of the same name in assets/geo (drafts)
    pub fn new(atlas: &Atlas, variant: &str, geo: Option<&Path>) -> Result<Stage, String> {
        let levels = json(&status_dir().join("data/levels.json"))?;
        let list: Vec<(String, String, f32)> = levels["levels"].as_array().ok_or("data/levels.json: no levels")?.iter().map(|l| (l["id"].as_str().unwrap_or("").into(), l["plan"].as_str().unwrap_or("").into(), l["ffl"].as_f64().unwrap_or(0.0) as f32)).collect();
        let me = list.iter().position(|l| l.0 == atlas.level).ok_or("unknown level")?;
        let mut p = Project::new(status_dir(), "data/materials.json")?;
        let find = |path: &str| -> String { geo.map(|g| g.join(Path::new(path).file_name().unwrap_or_default())).filter(|q| q.is_file()).map_or(path.to_string(), |q| q.display().to_string()) };
        // the storey itself: all files with a place in the atlas
        p.lightmaps = true;
        for f in &atlas.files {
            if f.variant.as_deref().is_none_or(|v| v == variant) {
                p.add_storey_parts(&find(&f.path), list[me].2, &f.nodes, &[])?;
            }
        }
        p.lightmaps = false;
        // everything else. A file of the atlas can hold nodes of several storeys or serve several storeys
        let mine = |path: &str| atlas.files.iter().filter(|f| f.path == path).flat_map(|f| f.nodes.clone()).collect::<Vec<_>>();
        let ext = "assets/geo/bld_exterior.glb";
        p.add_storey_parts(ext, 0.0, &[], &mine(ext))?;
        for (i, (_, plan, ffl)) in list.iter().enumerate() {
            let last = i + 1 == list.len();
            if i > 0 && !last {
                let f = if i == 1 { "assets/geo/bld_facade_L01.glb" } else { "assets/geo/bld_facade_typ.glb" };
                p.add_storey_parts(f, *ffl, &[], &if i == me { mine(f) } else { vec![] })?;
            }
            if i.abs_diff(me) <= 1 {
                let f = format!("assets/geo/bld_{plan}.glb");
                // what the atlas leaves out of its own file (parts too small for the map) still belongs to the scene
                p.add_storey_parts(&find(&f), *ffl, &[], &if i == me { mine(&f) } else { vec!["*/lights".into()] })?;
            }
        }
        let file = status_dir().join(format!("data/instances/bld_{}.json", atlas.level));
        if file.is_file() {
            let q = json(&file)?;
            let low = q["items"].as_array().into_iter().flatten().map(|i| i["z"].as_f64().unwrap_or(0.0) as f32).fold(f32::MAX, f32::min);
            p.add_instances(&q, if list[me].2 > 3.0 && low > 0.7 * list[me].2 { 0.0 } else { list[me].2 })?;
        }
        for f in ["assets/geo/site_ground.glb", "assets/geo/site_plaza.glb"] {
            p.add_storey(f, 0.0)?;
        }
        // the land beyond the modelled site
        p.add_ground("asphalt", -6.0, 3000.0);
        let mut scene = std::mem::take(&mut p.builder).build(BuildOptions::default());
        // interior lighting only: façade, signs, streets and cars have their own light in the app
        let mut lamps = [0.0; 8];
        for c in ["office", "common", "retail"] {
            lamps[Lamps::index(c).unwrap()] = 1.0;
        }
        scene.lamps = Lamps(lamps);
        scene.mirrors.clear(); // sunlight mirrored by façades is sharp and moves: left to the app
        let lights = Lights::new(&scene);
        // sky of radiance 1, suns of 1 kilolux
        let suns = SUN_KEYS.iter().map(|&t| { let s = solar::sun(t, &solar::SITE); Sun::new(solar::dir_world(s.azimuth, s.elevation, &solar::SITE), Vec3::ONE) }).collect();
        let mut env = Env::new(&(|d: Vec3| if d.y > 0.0 { Vec3::ONE } else { Vec3::ZERO }), suns, EnvOptions { height: 64, ..Default::default() });
        env.sampled = false;
        let g = rt_core::glass::Glass::from_id("glass_facade").unwrap().t;
        Ok(Stage { scene, lights, env, sun_tint: g / luminance(g), warnings: p.warnings })
    }
    pub fn world(&self) -> World<'_> {
        World { scene: &self.scene, lights: &self.lights, env: &self.env }
    }
}

/// Values per texel at a resolution of `atlas.size >> k`
pub struct Map {
    pub size: usize,
    pub ch: usize,
    pub px: Vec<f32>,
    pub ok: Vec<bool>,
}
impl Map {
    fn new(size: usize, ch: usize) -> Map {
        Map { size, ch, px: vec![0.0; size * size * ch], ok: vec![false; size * size] }
    }
    #[inline(always)]
    pub fn fetch(&self, uv: Vec2) -> Option<&[f32]> {
        let (x, y) = ((uv.x * self.size as f32) as usize, (uv.y * self.size as f32) as usize);
        let i = y.min(self.size - 1) * self.size + x.min(self.size - 1);
        self.ok[i].then(|| &self.px[i * self.ch..(i + 1) * self.ch])
    }
    /// Texels without data take the mean of their neighbours on the same chart, `rounds` times
    pub fn fill(&mut self, a: &Atlas, rounds: usize) {
        let k = (a.size / self.size).trailing_zeros();
        let (n, ch) = (self.size, self.ch);
        let chart: Vec<u32> = par::map(n * n, |i| a.chart_of_block(i % n, i / n, k).map_or(0, |c| c + 1));
        for _ in 0..rounds {
            let todo: Vec<(usize, Vec<f32>)> = par::map(n, |y| {
                let mut out = vec![];
                for x in 0..n {
                    let i = y * n + x;
                    if self.ok[i] || chart[i] == 0 {
                        continue;
                    }
                    let (mut s, mut w) = (vec![0.0; ch], 0.0);
                    for (dx, dy) in [(-1i32, 0i32), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1)] {
                        let (qx, qy) = (x as i32 + dx, y as i32 + dy);
                        if qx < 0 || qy < 0 || qx >= n as i32 || qy >= n as i32 {
                            continue;
                        }
                        let j = qy as usize * n + qx as usize;
                        if self.ok[j] && chart[j] == chart[i] {
                            let f = if dx == 0 || dy == 0 { 1.0 } else { 0.5 };
                            s.iter_mut().zip(&self.px[j * ch..]).for_each(|(a, b)| *a += b * f);
                            w += f;
                        }
                    }
                    if w > 0.0 {
                        s.iter_mut().for_each(|v| *v /= w);
                        out.push((i, s));
                    }
                }
                out
            })
            .into_iter()
            .flatten()
            .collect();
            if todo.is_empty() {
                break;
            }
            for (i, v) in todo {
                self.px[i * ch..(i + 1) * ch].copy_from_slice(&v);
                self.ok[i] = true;
            }
        }
    }
}

/// Takes texels out of `cover` that lie inside or directly behind something the atlas does not know (doors, fittings). Returns the number of quarters.
pub fn hide_buried(a: &mut Atlas, s: &Scene) -> usize {
    let n = a.size;
    let probe = |p: Vec3, d: Vec3| -> (bool, f32) {
        let h = s.closest(&Ray::new(p, d));
        if !h.is_hit() {
            return (false, f32::MAX);
        }
        let m = s.material(h.inst, h.prim);
        let back = s.surface(&h).ng.dot(d) > 0.0 && m.glass.is_none() && m.flags & (flag::TWO_SIDED | flag::FOLIAGE) == 0;
        (back, h.t)
    };
    let rows: Vec<(Vec<u16>, usize)> = par::map(n, |y| {
        let mut row = a.cover[y * n..(y + 1) * n].to_vec();
        let mut hidden = 0;
        for (x, c) in row.iter_mut().enumerate() {
            let Some(f) = a.face_at(x, y).filter(|_| *c != 0) else { continue };
            let (t, b) = onb(f.n);
            for q in [0u32, 2, 8, 10] {
                let m = *c & (0b110011 << q) as u16;
                if m == 0 {
                    continue;
                }
                let bit = m.trailing_zeros();
                let st = vec2(x as f32 + ((bit & 3) as f32 + 0.5) * 0.25, y as f32 + ((bit >> 2) as f32 + 0.5) * 0.25);
                let p = f.o + f.u * st.x + f.v * st.y + f.n * LIFT;
                let (back, dist) = probe(p, f.n);
                let gone = dist < 0.006 || back && [t + b, -t, t - b].iter().filter(|e| probe(p, (f.n + **e * 0.8).normalize()).0).count() >= 2;
                if gone {
                    *c &= !m;
                    hidden += 1;
                }
            }
        }
        (row, hidden)
    });
    let mut sum = 0;
    for (y, (row, k)) in rows.into_iter().enumerate() {
        a.cover[y * n..(y + 1) * n].copy_from_slice(&row);
        sum += k;
    }
    sum
}

/// Illuminance by the sun of every key (perpendicular illuminance 1), at half resolution
pub fn direct_sun(a: &Atlas, st: &Stage, spp: u32) -> Map {
    let k = 1;
    let mut m = Map::new(a.size >> k, SUN_KEYS.len());
    let (n, ch) = (m.size, m.ch);
    let rows: Vec<Vec<(usize, [f32; 7])>> = par::map(n, |y| {
        let mut out = vec![];
        for x in 0..n {
            let cells = a.cells(x, y, k);
            if cells == 0 {
                continue;
            }
            let mut e = [0f32; 7];
            for i in 0..spp {
                let mut s = Sampler::pixel(x as u32, y as u32, i, spp.next_power_of_two().trailing_zeros(), 11);
                let (p, nn) = a.point(x, y, k, cells, s.next_2d());
                let u = s.next_2d();
                for (e, sun) in e.iter_mut().zip(&st.env.suns) {
                    let d = sun.sample(u);
                    let c = d.dot(nn);
                    if c > 0.0 {
                        *e += c * luminance(st.scene.transmittance(&Ray::new(offset_origin(p, nn, LIFT), d))) / spp as f32;
                    }
                }
            }
            out.push((y * n + x, e));
        }
        out
    });
    for (i, e) in rows.into_iter().flatten() {
        m.px[i * ch..(i + 1) * ch].copy_from_slice(&e);
        m.ok[i] = true;
    }
    m.fill(a, 2);
    m
}

/// Light on the world outside, in cells that grow with the distance from the storey. Seen from the rooms it hardly changes within a cell, and following every
/// path outside through all its bounces under seven suns would take most of the time.
pub struct Outside {
    lo: Vec3,
    hi: Vec3,
    cells: HashMap<u64, u32>,
    e: Vec<[f32; CHANNELS]>,
}
impl Outside {
    fn new(a: &Atlas, st: &Stage) -> Result<Outside, String> {
        let ffl = atlas::storey(&a.level)?.1;
        let (mut lo, mut hi) = (Vec3::MAX, Vec3::MIN);
        for y in (0..a.size).step_by(16) {
            for x in (0..a.size).step_by(16) {
                if let Some(f) = a.face_at(x, y) {
                    let p = f.o + f.u * x as f32 + f.v * y as f32;
                    (lo, hi) = (lo.min(p), hi.max(p));
                }
            }
        }
        let b = st.scene.bounds;
        lo.y = lo.y.max(ffl - 0.6);
        Ok(Outside { lo: lo.max(b.lo) - 0.5, hi: hi.min(b.hi) + 0.5, cells: HashMap::new(), e: vec![] })
    }
    /// Cell of a point; `None` near the storey
    fn key(&self, p: Vec3, n: Vec3) -> Option<u64> {
        let d = (self.lo - p).max(p - self.hi).max_element();
        if d < 0.5 {
            return None;
        }
        let k = (d / 6.0).max(1.0).log2().ceil().min(6.0); // 0.5 m up to 6 m away, then 1, 2 … 32 m
        let q = (p / (0.5 * k.exp2())).floor();
        let axis = n.abs().max_position();
        let side = (axis as u64) << 1 | (n[axis] < 0.0) as u64;
        let c = |v: f32| (v as i64 & 0xffff) as u64;
        Some(c(q.x) | c(q.y) << 16 | c(q.z) << 32 | (k as u64) << 48 | side << 52)
    }
    #[inline]
    fn fetch(&self, p: Vec3, n: Vec3) -> Option<&[f32; CHANNELS]> {
        self.key(p, n).and_then(|k| self.cells.get(&k)).map(|&i| &self.e[i as usize])
    }
    /// Looks out of all windows, notes what is seen and computes the light there
    fn collect(&mut self, a: &Atlas, st: &Stage, sun: &Map, spp: u32) {
        const POINTS: usize = 6;
        let k = 3;
        let n = a.size >> k;
        let seen: Vec<Vec<(u64, u32, Vec3, Vec3)>> = par::map(n, |y| {
            let mut out = vec![];
            for x in 0..n {
                let cells = a.cells(x, y, k);
                if cells == 0 {
                    continue;
                }
                for i in 0..16u32 {
                    let mut s = Sampler::pixel(x as u32, y as u32, i, 4, 5);
                    let (p, nn) = a.point(x, y, k, cells, s.next_2d());
                    let (t, b) = onb(nn);
                    let q = cosine_hemisphere(s.next_2d());
                    let mut r = Ray::new(offset_origin(p, nn, LIFT), t * q.x + b * q.y + nn * q.z);
                    for _ in 0..6 {
                        let h = st.scene.closest(&r);
                        if !h.is_hit() {
                            break;
                        }
                        let f = st.scene.surface(&h);
                        if st.scene.material(h.inst, h.prim).glass.is_some() {
                            r = Ray::new(offset_origin(f.p, r.dir, f.err), r.dir);
                            continue;
                        }
                        let m = if f.ng.dot(r.dir) < 0.0 { f.ng } else { -f.ng };
                        if let Some(c) = self.key(f.p, m) {
                            out.push((c, (y * n + x) as u32 * 16 + i, f.p, m));
                        }
                        break;
                    }
                }
            }
            out
        });
        // a few points per cell, the same ones in every run
        let mut points: Vec<(u64, u32, Vec3, Vec3)> = seen.into_iter().flatten().collect();
        points.sort_unstable_by_key(|p| (p.0, p.1.wrapping_mul(0x9E37_79B1)));
        let mut groups: Vec<std::ops::Range<usize>> = vec![];
        for i in 0..points.len() {
            match groups.last_mut() {
                Some(g) if points[g.start].0 == points[i].0 => g.end = i + 1,
                _ => groups.push(i..i + 1),
            }
        }
        let (w, o) = (st.world(), Options { direct_sun: true, ..options(4) });
        let none = Outside { lo: self.lo, hi: self.hi, cells: HashMap::new(), e: vec![] };
        self.e = par::map(groups.len(), |g| {
            let list = &points[groups[g].clone()];
            let list = &list[..list.len().min(POINTS)];
            let mut v = Gather::new(st, sun, None, &none);
            v.direct = true;
            for i in 0..spp {
                let q = &list[i as usize % list.len()];
                let mut s = Sampler::sequence(q.1, i, 9);
                v.start(q.2);
                w.irradiance(q.2, q.3, 1e-3, &mut s, &o, &mut v);
                v.end();
            }
            v.sum.map(|e| e / spp as f32)
        });
        self.cells = groups.iter().enumerate().map(|(i, g)| (points[g.start].0, i as u32)).collect();
    }
}

/// Sorts the light of one path into channels
pub struct Gather<'a> {
    pub st: &'a Stage,
    pub sun: &'a Map,
    /// known light of the storey's surfaces: the path ends there
    pub cache: Option<&'a Map>,
    pub outside: &'a Outside,
    /// count sunlight that arrives without a bounce
    pub direct: bool,
    /// where the receiver is, for the occlusion channel; reset for every sample
    pub from: Vec3,
    pub open: bool,
    pub sum: [f32; CHANNELS],
}
impl<'a> Gather<'a> {
    pub fn new(st: &'a Stage, sun: &'a Map, cache: Option<&'a Map>, outside: &'a Outside) -> Self {
        Gather { st, sun, cache, outside, direct: false, from: Vec3::ZERO, open: true, sum: [0.0; CHANNELS] }
    }
    /// Light of a surface whose irradiance `e` is known
    #[inline]
    fn add(&mut self, w: Vec3, e: &[f32]) {
        let day = vec3(e[DAY], e[DAY + 1], e[DAY + 2]);
        let l = luminance(day);
        if l > 0.0 {
            let c = w * day / l;
            let l = luminance(c);
            self.sum[..LAMP].iter_mut().zip(e).for_each(|(s, e)| *s += l * e);
            self.day(w * day);
        }
        self.sum[LAMP..LAMP + 3].iter_mut().zip(&e[LAMP..]).zip(w.to_array()).for_each(|((s, e), w)| *s += w * e);
    }
    #[inline(always)]
    fn day(&mut self, v: Vec3) {
        self.sum[DAY..DAY + 3].iter_mut().zip(v.to_array()).for_each(|(s, v)| *s += v);
    }
    /// before a sample from `p`
    pub fn start(&mut self, p: Vec3) {
        (self.from, self.open) = (p, true);
    }
    /// after it
    pub fn end(&mut self) {
        if self.open {
            self.sum[AO] += 1.0;
        }
    }
}
/// Shares of the four azimuth lobes: cos² towards B +x, +y, -x, -y
#[inline(always)]
pub fn lobes(d: Vec3) -> [f32; 4] {
    let l = (d.x * d.x + d.z * d.z).max(1e-12);
    let q = |v: f32| if v > 0.0 { v * v / l } else { 0.0 };
    [q(d.x), q(-d.z), q(-d.x), q(d.z)]
}
impl Visitor for Gather<'_> {
    #[inline]
    fn light(&mut self, src: Source, bounces: u32, v: Vec3) {
        match src {
            Source::Sky(d) => {
                let l = luminance(v);
                if d.y > LOW {
                    self.sum[ZENITH] += l;
                } else {
                    self.sum.iter_mut().zip(lobes(d)).for_each(|(s, w)| *s += l * w);
                }
                self.day(v * SKY_PART);
            }
            Source::Sun(k) => {
                if bounces > 0 || self.direct {
                    self.sum[SUN + k as usize] += luminance(v);
                    self.day(v * SUN_PART);
                }
            }
            Source::Lamp { .. } => self.sum[LAMP..LAMP + 3].iter_mut().zip(v.to_array()).for_each(|(s, v)| *s += v),
        }
    }
    #[inline]
    fn surface(&mut self, c: &Contact) -> Known {
        let sf = c.surface;
        if self.open {
            // occlusion by things within 2.5 m, fading out
            self.open = false;
            self.sum[AO] += (sf.p.distance(self.from) / 2.5).min(1.0);
        }
        let w = c.weight * c.albedo * (1.0 / PI);
        let Some(uv) = self.st.scene.lightmap_uv(sf.inst, sf.prim, sf.bary).filter(|_| c.front) else {
            let Some(e) = self.outside.fetch(sf.p, if c.front { sf.ng } else { -sf.ng }) else { return Known::Nothing };
            self.add(w, e);
            return Known::Everything;
        };
        let Some(sun) = self.sun.fetch(uv) else { return Known::Nothing };
        let c = w * self.st.sun_tint;
        let l = luminance(c);
        self.sum[SUN..SUN + 7].iter_mut().zip(sun).for_each(|(s, e)| *s += l * e);
        self.day(c * (SUN_PART * sun.iter().sum::<f32>()));
        match self.cache.and_then(|m| m.fetch(uv)) {
            Some(e) => {
                self.add(w, e);
                Known::Everything
            }
            None => Known::Sun,
        }
    }
}

pub fn options(bounces: u32) -> Options {
    Options { max_bounces: bounces, rr_start: 3, split_glass: 0, full_nee: 99, clamp: 0.0, regularize: true, sun_caustics: true, each_sun: true, direct_sun: false }
}

/// `spp` samples of one block of texels, in two halves
fn gather(a: &Atlas, st: &Stage, x: usize, y: usize, k: u32, spp: u32, seed: u32, o: &Options, g: &mut Gather) -> Option<[[f32; CHANNELS]; 2]> {
    let cells = a.cells(x, y, k);
    if cells == 0 {
        return None;
    }
    let w = st.world();
    let mut out = [[0f32; CHANNELS]; 2];
    for (half, out) in out.iter_mut().enumerate() {
        g.sum = [0.0; CHANNELS];
        for i in 0..spp / 2 {
            let mut s = Sampler::pixel(x as u32, y as u32, i, (spp / 2).next_power_of_two().trailing_zeros(), seed + half as u32);
            let (p, n) = a.point(x, y, k, cells, s.next_2d());
            g.start(p);
            w.irradiance(p, n, LIFT, &mut s, o, g);
            g.end();
        }
        *out = g.sum.map(|v| v / (spp / 2) as f32);
    }
    Some(out)
}

/// All light of the storey at a quarter of the resolution, by path tracing
pub fn coarse(a: &Atlas, st: &Stage, sun: &Map, outside: &Outside, spp: u32) -> Map {
    let k = 2;
    let mut m = Map::new(a.size >> k, CHANNELS);
    let (n, o) = (m.size, options(8));
    let rows: Vec<Vec<(usize, [[f32; CHANNELS]; 2])>> = par::map(n, |y| {
        let mut g = Gather::new(st, sun, None, outside);
        (0..n).filter_map(|x| gather(a, st, x, y, k, spp, 100, &o, &mut g).map(|e| (y * n + x, e))).collect()
    });
    for (i, e) in rows.into_iter().flatten() {
        for c in 0..CHANNELS {
            m.px[i * CHANNELS + c] = 0.5 * (e[0][c] + e[1][c]);
        }
        m.ok[i] = true;
    }
    m.fill(a, 4);
    m
}

/// Half floats of values >= 0
pub fn to_half(v: f32) -> u16 {
    let b = v.clamp(0.0, 65504.0).to_bits();
    let e = (b >> 23) as i32 - 112;
    if e <= 0 { (v.max(0.0) * 16_777_216.0).round() as u16 } else { (((e as u32) << 10 | (b >> 13 & 0x3ff)) + (b >> 12 & 1)) as u16 }
}
pub fn from_half(h: u16) -> f32 {
    let (e, m) = ((h >> 10) as u32, (h & 0x3ff) as u32);
    if e == 0 { m as f32 / 16_777_216.0 } else { f32::from_bits((e + 112) << 23 | m << 13) }
}

/// File with the finished bands of step 3: per band (2 halves x channels + covered share of the texel) x 32 rows, half floats
pub struct Bands {
    pub path: PathBuf,
    pub size: usize,
}
impl Bands {
    fn band_len(&self) -> usize {
        (2 * CHANNELS + 1) * BAND * self.size * 2
    }
    pub fn done(&self) -> usize {
        std::fs::metadata(&self.path).map_or(0, |m| m.len() as usize / self.band_len())
    }
    pub fn total(&self) -> usize {
        self.size / BAND
    }
    /// Channel `ch` of the first half, `CHANNELS + ch` of the second, `COVER`; row by row
    pub fn plane(&self, plane: usize) -> Result<Vec<f32>, String> {
        let e = |e: std::io::Error| format!("{}: {e}", self.path.display());
        let mut f = std::fs::File::open(&self.path).map_err(e)?;
        let mut out = vec![0f32; self.size * self.size];
        let len = BAND * self.size;
        for (b, rows) in out.chunks_mut(len).enumerate() {
            let mut h = vec![0u16; len];
            f.seek(SeekFrom::Start((b * self.band_len() + plane * len * 2) as u64)).map_err(e)?;
            f.read_exact(bytemuck::cast_slice_mut(&mut h)).map_err(e)?;
            rows.iter_mut().zip(h).for_each(|(v, h)| *v = from_half(h));
        }
        Ok(out)
    }
}

pub fn threads(a: &Args) -> Result<(), String> {
    if let Some(n) = a.get::<usize>("threads")? {
        rayon::ThreadPoolBuilder::new().num_threads(n).build_global().map_err(|e| e.to_string())?;
    }
    Ok(())
}

/// Exit code 3 = time is up, run again to continue
pub fn bake(args: &Args) -> Result<(), String> {
    threads(args)?;
    let level = args.text("level").ok_or("--level L04")?;
    let variant = args.text("variant").unwrap_or("B");
    let size: usize = args.or("size", 1024)?;
    let spp: u32 = args.or::<u32>("spp", 64)?.next_multiple_of(2);
    let dir = PathBuf::from(args.text("work").ok_or("--work folder for intermediate files")?);
    std::fs::create_dir_all(&dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    let budget: f32 = args.or("budget", 840.0)?;
    let start = Instant::now();
    let lap = |name: &str, t: Instant, c: f64| eprintln!("  {name}: {:.1} s, {:.1} s of CPU time", t.elapsed().as_secs_f32(), process_cpu() - c);

    let mut a = Atlas::load(&args.text("atlas").map_or_else(atlas::default_dir, PathBuf::from), level)?;
    let k = (a.size / size.max(1)).trailing_zeros();
    if a.size >> k != size || k > 2 {
        return Err(format!("--size {size}: the atlas has {}", a.size));
    }
    // charts of files that do not exist in this variant stay empty
    let gone: Vec<bool> = a.charts.iter().map(|c| c.variant.as_deref().is_some_and(|v| v != variant)).collect();
    for i in 0..a.face.len() {
        if a.face[i] != 0 && gone[a.faces[a.face[i] as usize - 1].chart as usize] {
            (a.face[i], a.cover[i]) = (0, 0);
        }
    }
    let (t, c) = (Instant::now(), process_cpu());
    let st = Stage::new(&a, variant, args.text("geo").map(Path::new))?;
    st.warnings.iter().for_each(|w| eprintln!("  warning: {w}"));
    lap("scene", t, c);
    let (t, c) = (Instant::now(), process_cpu());
    let used = a.cover.iter().filter(|&&c| c != 0).count();
    let hidden = hide_buried(&mut a, &st.scene);
    eprintln!("  {used} of {} texels are used, {hidden} quarters of a texel are hidden", a.size * a.size);
    lap("hidden texels", t, c);

    let bands = Bands { path: dir.join(format!("{level}{variant}.{size}.bands")), size };
    let key = format!("{size} {spp} {}", args.text("key").unwrap_or(""));
    let note = dir.join(format!("{level}{variant}.{size}.key"));
    if std::fs::read_to_string(&note).ok().as_deref() != Some(&key) || args.flag("fresh") {
        let _ = std::fs::remove_file(&bands.path);
        std::fs::write(&note, &key).map_err(|e| e.to_string())?;
    }
    let (t, c) = (Instant::now(), process_cpu());
    let sun = direct_sun(&a, &st, 8);
    lap("direct sun", t, c);
    let (t, c) = (Instant::now(), process_cpu());
    let mut outside = Outside::new(&a, &st)?;
    outside.collect(&a, &st, &sun, 96);
    eprintln!("  {} cells outside", outside.e.len());
    lap("light outside", t, c);
    let (t, c) = (Instant::now(), process_cpu());
    let cache = load_or(&dir.join(format!("{level}{variant}.cache")), &format!("{key} {}", args.or("cache-spp", 128)?), a.size >> 2, || coarse(&a, &st, &sun, &outside, args.or("cache-spp", 128).unwrap_or(128)))?;
    lap("coarse map", t, c);

    let (t, c) = (Instant::now(), process_cpu());
    let gather_cpu = c;
    let from = bands.done();
    // cut off a half-written band
    let mut f = std::fs::OpenOptions::new().create(true).truncate(false).write(true).open(&bands.path).map_err(|e| e.to_string())?;
    f.set_len((from * bands.band_len()) as u64).and_then(|_| f.seek(SeekFrom::End(0))).map_err(|e| e.to_string())?;
    let o = options(6);
    let mut texels = 0usize;
    for b in from..bands.total() {
        const TILE: usize = 32;
        let tiles = par::map(size / TILE, |i| {
            let mut g = Gather::new(&st, &sun, Some(&cache), &outside);
            let mut out = vec![];
            for y in b * BAND..(b + 1) * BAND {
                for x in i * TILE..(i + 1) * TILE {
                    if let Some(e) = gather(&a, &st, x, y, k, spp, 0, &o, &mut g) {
                        out.push((y - b * BAND, x, e, a.cells(x, y, k)));
                    }
                }
            }
            out
        });
        let mut buf = vec![0u16; bands.band_len() / 2];
        let len = BAND * size;
        for (y, x, e, cells) in tiles.into_iter().flatten() {
            texels += 1;
            buf[COVER * len + y * size + x] = to_half(cells as f32 / (16 << (2 * k)) as f32);
            for h in 0..2 {
                for c in 0..CHANNELS {
                    buf[(h * CHANNELS + c) * len + y * size + x] = to_half(e[h][c]);
                }
            }
        }
        f.write_all(bytemuck::cast_slice(&buf)).map_err(|e| e.to_string())?;
        let left = bands.total() - b - 1;
        if left > 0 && start.elapsed().as_secs_f32() > budget {
            lap("final map, so far", t, c);
            println!("{level}{variant}: {} of {} bands", b + 1, bands.total());
            std::process::exit(3);
        }
    }
    lap("final map", t, c);
    if args.or("probes", 256)? > 0 {
        let (t, c) = (Instant::now(), process_cpu());
        let v = volume(&a, &st, &sun, &cache, &outside, args.or("probes", 256)?)?;
        std::fs::write(dir.join(format!("{level}{variant}.probes")), bytemuck::cast_slice::<f32, u8>(&v)).map_err(|e| e.to_string())?;
        lap("probes", t, c);
    }
    let n = texels as f64 * spp as f64 / 1e6;
    println!("{level}{variant}: {size} px, {texels} texels x {spp} samples, {:.2} million per second of CPU time", n / (process_cpu() - gather_cpu).max(0.01));
    Ok(())
}

/// Reads a map from disk if it was made with the same `key`, else makes and stores it
fn load_or(path: &Path, key: &str, size: usize, make: impl FnOnce() -> Map) -> Result<Map, String> {
    let head = format!("{key:<120}\n");
    if let Ok(b) = std::fs::read(path) {
        let n = size * size;
        if b.starts_with(head.as_bytes()) && b.len() == head.len() + n + n * CHANNELS * 4 {
            let b = &b[head.len()..];
            return Ok(Map { size, ch: CHANNELS, ok: b[..n].iter().map(|&v| v != 0).collect(), px: b[n..].chunks_exact(4).map(|q| f32::from_le_bytes(q.try_into().unwrap())).collect() });
        }
    }
    let m = make();
    let mut b = head.into_bytes();
    b.extend(m.ok.iter().map(|&v| v as u8));
    b.extend_from_slice(bytemuck::cast_slice(&m.px));
    std::fs::write(path, b).map_err(|e| format!("{}: {e}", path.display()))?;
    Ok(m)
}

/// Heights of the probes above the finished floor
pub const HEIGHTS: [f32; 3] = [0.4, 1.5, 2.6];
/// B coordinates of the first probe, spacing, number along x and y: covers the whole building
pub const GRID: ([f32; 2], f32, [usize; 2]) = ([-0.5, -0.5], 1.0, [78, 41]);

/// Light in the air of the storey, for furniture and everything else without a place in the maps. Per probe 15 channels x [c0, c1x, c1y, c1z] (B axes); not
/// scaled. Probes inside walls or outside the building take the mean of their neighbours.
pub fn volume(a: &Atlas, st: &Stage, sun: &Map, cache: &Map, outside: &Outside, spp: u32) -> Result<Vec<f32>, String> {
    let ffl = atlas::storey(&a.level)?.1;
    let (org, step, [nx, ny]) = GRID;
    let n = nx * ny * HEIGHTS.len();
    let at = |i: usize| -> Vec3 {
        let (x, y, h) = (i % nx, i / nx % ny, i / (nx * ny));
        vec3(org[0] + x as f32 * step, ffl + HEIGHTS[h], -(org[1] + y as f32 * step))
    };
    let s = &st.scene;
    // inside = above a floor and below a ceiling of this storey, and not in something solid
    let inside = |p: Vec3| -> bool {
        let own = |d: Vec3| {
            let h = s.closest(&Ray::new(p, d));
            h.is_hit() && h.t < 6.5 && { let sf = s.surface(&h); sf.ng.dot(d) < 0.0 && s.lightmap_uv(h.inst, h.prim, sf.bary).is_some() }
        };
        let solid = |d: Vec3| { let h = s.closest(&Ray::new(p, d)); h.is_hit() && h.t < 1.5 && { let m = s.material(h.inst, h.prim); s.surface(&h).ng.dot(d) > 0.0 && m.glass.is_none() && m.flags & (flag::TWO_SIDED | flag::FOLIAGE) == 0 } };
        let around = [vec3(1.0, 0.1, 0.0), vec3(-1.0, 0.1, 0.0), vec3(0.0, 0.1, 1.0), vec3(0.0, 0.1, -1.0)];
        // a second try a little to the side: the first may meet a lamp or a pipe
        [Vec3::ZERO, vec3(0.17, 0.0, 0.11)].iter().any(|o| { let q = |d: Vec3| { let h = s.closest(&Ray::new(p + *o, d)); h.is_hit() && h.t < 6.5 && s.lightmap_uv(h.inst, h.prim, s.surface(&h).bary).is_some() }; own(Vec3::NEG_Y) && q(Vec3::Y) }) && around.iter().filter(|d| solid(d.normalize())).count() < 2
    };
    let (w, o) = (st.world(), options(6));
    let probes: Vec<Option<Vec<f32>>> = par::map(n, |i| {
        let p = at(i);
        if !inside(p) {
            return None;
        }
        // irradiance on the six sides of a small cube
        let e: [[f32; CHANNELS]; 6] = std::array::from_fn(|k| {
            let mut d = Vec3::ZERO;
            d[k / 2] = if k % 2 == 0 { 1.0 } else { -1.0 };
            let mut g = Gather::new(st, sun, Some(cache), outside);
            for q in 0..spp {
                let mut s = Sampler::sequence((i * 6 + k) as u32, q, 77);
                g.start(p);
                w.irradiance(p, d, 0.0, &mut s, &o, &mut g);
                g.end();
            }
            g.sum.map(|v| v / spp as f32)
        });
        // constant and linear part of the irradiance as a function of the direction; world axes (x, y up, z) -> B (x, -z, y)
        Some((0..15).flat_map(|c| { let (sum, ax) = ((0..6).map(|k| e[k][c]).sum::<f32>() / 6.0, |k: usize| 0.5 * (e[2 * k][c] - e[2 * k + 1][c])); [sum, ax(0), -ax(2), ax(1)] }).collect())
    });
    let known = probes.iter().filter(|p| p.is_some()).count();
    eprintln!("  {known} of {n} probes are inside");
    if known == 0 {
        return Err("no probe inside the storey".into());
    }
    let mut out = vec![0f32; n * 60];
    let mut ok: Vec<bool> = probes.iter().map(|p| p.is_some()).collect();
    probes.iter().enumerate().filter_map(|(i, p)| p.as_ref().map(|p| (i, p))).for_each(|(i, p)| out[i * 60..(i + 1) * 60].copy_from_slice(p));
    // outwards from the known probes; neighbours at the same height first, they are in the same room more often
    while ok.iter().any(|k| !k) {
        let new: Vec<(usize, Vec<f32>)> = (0..n)
            .filter(|&i| !ok[i])
            .filter_map(|i| {
                let (x, y, h) = ((i % nx) as isize, (i / nx % ny) as isize, (i / (nx * ny)) as isize);
                let (mut s, mut w) = (vec![0f32; 60], 0f32);
                for dh in -1..=1isize {
                    for dy in -1..=1isize {
                        for dx in -1..=1isize {
                            let (qx, qy, qh) = (x + dx, y + dy, h + dh);
                            if qx < 0 || qy < 0 || qh < 0 || qx >= nx as isize || qy >= ny as isize || qh >= HEIGHTS.len() as isize {
                                continue;
                            }
                            let j = (qh as usize * ny + qy as usize) * nx + qx as usize;
                            if ok[j] {
                                let f = [1.0, 0.5, 0.35][(dx.abs() + dy.abs()).max(1) as usize - 1] * if dh == 0 { 1.0 } else { 0.4 };
                                s.iter_mut().zip(&out[j * 60..]).for_each(|(a, b)| *a += b * f);
                                w += f;
                            }
                        }
                    }
                }
                (w > 0.0).then(|| (i, s.iter().map(|v| v / w).collect()))
            })
            .collect();
        for (i, v) in new {
            out[i * 60..(i + 1) * 60].copy_from_slice(&v);
            ok[i] = true;
        }
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn half_floats() {
        for i in 0..4000 {
            let v = (i as f32 * 0.006 - 17.0).exp2() * 1.01;
            let r = from_half(to_half(v));
            assert!((r - v).abs() <= (v * 0.0005).max(3.1e-8), "{v} -> {r}");
        }
        assert_eq!((from_half(to_half(0.0)), from_half(to_half(-1.0)), from_half(to_half(1.0)), from_half(to_half(0.5))), (0.0, 0.0, 1.0, 0.5));
    }
    #[test]
    fn lobes_share_the_light() {
        for i in 0..100 {
            let (s, c) = (i as f32 * 0.0628).sin_cos();
            let l = lobes(vec3(c, 0.4, s));
            assert!((l.iter().sum::<f32>() - 1.0).abs() < 1e-5 && l.iter().all(|v| *v >= 0.0));
        }
        assert_eq!(lobes(vec3(0.0, 0.0, -1.0)), [0.0, 1.0, 0.0, 0.0]); // B +y is -z
    }
}
