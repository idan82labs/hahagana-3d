//! `rt-bake bake`: transfer light maps of one storey (channels: CONTRACT section 6). Three steps:
//! 1. direct sunlight of all sun keys on every texel (only a source for the next steps, the app draws it itself with shadow maps);
//! 2. a coarse map (a quarter of the resolution) with all bounces, by path tracing;
//! 3. the final map: every texel looks around once; what it sees is lit by the maps of steps 1 and 2. Only surfaces without a place in the atlas (furniture,
//!    the world outside) are traced further.
//! Step 3 works in bands of 32 rows and appends them to a file, so an interrupted or time-limited run continues where it stopped.
use crate::args::Args;
use crate::atlas::{self, Atlas};
use crate::bench::process_cpu;
use crate::guide::{Guide, Guides, Learn, KINDS};
use crate::house::house;
use crate::lightmap;
use crate::project::*;
use crate::shine::{self, Near};
use crate::view::{Baked, Moment};
use rt_core::bvh::Ray;
use rt_core::integrator::{Contact, Known, Options, Source, Visitor, World};
use rt_core::light::Lights;
use rt_core::material::{flag, Lamps, Material, MaterialTable};
use rt_core::math::*;
use rt_core::par;
use rt_core::sampler::Sampler;
use rt_core::scene::{BuildOptions, Mesh, Scene, SceneBuilder, Surface};
use rt_core::sky::{solar, Env, EnvOptions, Sun};
use std::collections::{BTreeMap, HashMap};
use std::f32::consts::PI;
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::time::Instant;

/// 0-3 low sky by azimuth (B: +x +y -x -y), 4 zenith, 5-11 sun keys (bounced light only), 12-20 lamps: r g b of office, common and shop lamps, each as if its
/// main lamp were white with one kilonit, 21 ambient occlusion, 22-24 r g b of all daylight channels together, of which only the colour is used
pub const CHANNELS: usize = 25;
pub const ZENITH: usize = 4;
pub const SUN: usize = 5;
pub const LAMP: usize = 12;
pub const AO: usize = 21;
pub const DAY: usize = 22;
/// main lamp of each group: its row in data/materials.json can change without a new bake
pub const LAMPS: [(&str, &str); 3] = [("office", "lamp_office"), ("common", "lamp_common"), ("retail", "lamp_retail")];
/// weights of the channels in the colour of the daylight: kilonits of a clear sky, kilolux of the sun (spread over the keys)
const SKY_PART: f32 = 5.0;
const SUN_PART: f32 = 25.0;
/// plane of the band file with the covered share of every texel
pub const COVER: usize = 2 * CHANNELS;
/// sine of the elevation where "low sky" ends (35 degrees)
pub const LOW: f32 = 0.573_576_4;
/// rays start this far above a surface, metres
pub const LIFT: f32 = 5e-4;
pub const BAND: usize = 32;
/// mark in the key file of raw samples
pub const FURNISHED: &str = " with furniture";
/// raised when the results of older versions are no longer worth keeping
const VERSION: u32 = 8;

/// Everything the light needs: one storey with its neighbours, the envelope and the ground
pub struct Stage {
    pub scene: Scene,
    pub lights: Lights,
    /// the same lamps, for their direct light
    pub lamps: shine::Lamps,
    pub env: Env,
    /// colour of sunlight behind the façade glass, luminance 1
    pub sun_tint: Vec3,
    /// lamp channel -> group, and what the light of the group is divided by
    pub group: [Option<usize>; 8],
    pub white: [Vec3; 3],
    /// with the furniture of the layout the offices open with
    pub furnished: bool,
    /// an office opens with another layout than that of the map: its partitions stand in the scene, but have no place in the map
    pub other: bool,
    /// fingerprints of the storey and of everything around it: geometry, colours, lamps relative to the main lamps
    pub print: [u64; 2],
    pub warnings: Vec<String>,
}
/// Fast 64 bit fingerprint
fn hash(mut h: u64, b: &[u8]) -> u64 {
    for c in b.chunks(8) {
        let mut w = [0u8; 8];
        w[..c.len()].copy_from_slice(c);
        h = (h ^ u64::from_le_bytes(w)).wrapping_mul(0x9E37_79B9_7F4A_7C15).rotate_left(29);
    }
    h ^ h >> 31
}
fn fingerprints(s: &Scene, white: &[Vec3; 3], group: &[Option<usize>; 8]) -> [u64; 2] {
    let mat: Vec<u64> = s.materials.list.iter().map(|m| {
        let emit = m.emit * group[m.channel as usize & 7].map_or(Vec3::ZERO, |g| white[g]);
        let v: Vec<i32> = [m.avg, emit, m.glass.as_ref().map_or(Vec3::ZERO, |g| g.t)].iter().flat_map(|v| v.to_array()).chain([m.rough, m.metal, m.translucency, m.alpha_test]).map(|v| (v * 1000.0).round() as i32).collect();
        hash(m.flags as u64 | ((m.beam * 100.0) as u64 - 100) << 32, bytemuck::cast_slice(&v))
    }).collect();
    let mesh: Vec<u64> = par::map(s.meshes.len(), |i| {
        let m = &s.meshes[i];
        let mut h = m.verts.iter().fold(1, |h, v| hash(hash(h, bytemuck::cast_slice(&v.pos)), &v.color));
        h = hash(hash(h, bytemuck::cast_slice(&m.tris)), bytemuck::cast_slice(&m.uv1));
        m.mat.iter().fold(h, |h, &k| hash(h, &mat[(k & !rt_core::scene::CLOSED) as usize].to_le_bytes()))
    });
    let mut out = [7u64; 2];
    for i in &s.insts {
        let o = &mut out[s.meshes[i.mesh as usize].uv1.is_empty() as usize];
        *o = hash(hash(*o, &mesh[i.mesh as usize].to_le_bytes()), bytemuck::cast_slice(&i.xf.to_cols_array()));
    }
    out
}
impl Stage {
    /// `geo`: folder with drafts, see `Project`. `furniture`: also that of the offices, where the storey is not bare: it shades floors and walls, but takes its own light
    /// from the volume
    pub fn new(atlas: &Atlas, variant: &str, geo: Option<&Path>, furniture: bool) -> Result<Stage, String> {
        let home = house();
        let list: Vec<(&str, &str, f32)> = home.storeys.iter().map(|l| (&l.id[..], &l.plan[..], l.ffl)).collect();
        let me = list.iter().position(|l| l.0 == atlas.level).ok_or("unknown level")?;
        let mut p = Project::new(status_dir(), "data/materials.json")?;
        p.use_drafts(geo)?;
        // the storey itself: all files with a place in the atlas
        p.lightmaps = true;
        let mut other = false;
        for f in &atlas.files {
            if f.variant.as_deref().is_none_or(|v| v == variant) {
                let path = p.file(&f.path);
                if !path.is_file() {
                    return Err(format!("{}: the atlas needs this file", f.path));
                }
                if f.id.is_some() && atlas::layout_id(&path, &atlas.level) != f.id {
                    return Err(format!("{}: changed since the atlas was made, run pipeline/bake/unwrap.py {}", path.display(), atlas.level));
                }
                // L04-07/plan/glass -> L04-07/open/glass
                let moved = |n: &String| {
                    let (id, rest) = n.split_once('/').filter(|_| f.variant.is_some())?;
                    let (l, part) = rest.split_at(rest.find('/').unwrap_or(rest.len()));
                    (l != p.layout(id)).then(|| format!("{id}/{}{part}", p.layout(id)))
                };
                let (same, new): (Vec<String>, Vec<String>) = (f.nodes.iter().filter(|n| moved(n).is_none()).cloned().collect(), f.nodes.iter().filter_map(moved).collect());
                // an empty list means all parts to `add_storey_parts`: where no office opens with partitions, those of all layouts would stand in the rooms at once
                if !same.is_empty() {
                    p.add_storey_parts(&f.path, list[me].2, &same, &[])?;
                }
                if !new.is_empty() {
                    (p.lightmaps, other) = (false, true);
                    p.add_storey_parts(&f.path, list[me].2, &new, &[])?;
                    p.lightmaps = true;
                }
            }
        }
        p.lightmaps = false;
        // storeys without a second variant are never bare, their furniture is among the instances
        let single = atlas.files.iter().all(|f| f.variant.is_none());
        let placed = if furniture && variant == "A" { p.add_furniture(list[me].1, list[me].2, "LOD1")? } else { String::new() };
        // everything else. A file of the atlas can hold nodes of several storeys or serve several storeys
        let mine = |path: &str| atlas.files.iter().filter(|f| f.path == path).flat_map(|f| f.nodes.clone()).collect::<Vec<_>>();
        let ext = "assets/geo/bld_exterior.glb";
        if p.file(ext).is_file() {
            p.add_storey_parts(ext, 0.0, &[], &mine(ext))?;
        }
        for (i, (_, plan, ffl)) in list.iter().enumerate() {
            if let Some(f) = &home.storeys[i].facade {
                let f = format!("assets/geo/bld_facade_{f}.glb");
                p.add_storey_parts(&f, *ffl, &[], &if i == me { mine(&f) } else { vec![] })?;
            }
            if i.abs_diff(me) <= 1 {
                let f = format!("assets/geo/bld_{plan}.glb");
                // what the atlas leaves out of its own file (parts too small for the map) still belongs to the scene
                p.add_storey_parts(&f, *ffl, &[], &if i == me { mine(&f) } else { vec!["*/lights".into()] })?;
            }
        }
        // a stairwell goes on above and below: the lamps of the next storeys shine into it, their doors and partitions keep the daylight out, and where the scene ends it is closed. Open, it
        // would let the sky in
        let wells = boxes(atlas, |r| atlas.is_stairs(r));
        let next = || [me.wrapping_sub(1), me + 1].into_iter().filter(|i| *i < list.len());
        if !wells.is_empty() {
            // on some storeys a partition is the wall of the landing
            for i in next() {
                let layout = p.layout_of_level(list[i].0).to_string();
                p.add_storey_parts(&format!("assets/geo/fitout_{}.glb", list[i].1), list[i].2, &[format!("*/{layout}")], &[])?;
            }
        }
        for w in wells {
            for i in next() {
                let file = status_dir().join(format!("data/instances/bld_{}.json", list[i].0));
                if !file.is_file() {
                    continue;
                }
                let mut q = json(&file)?;
                if let Some(v) = q["items"].as_array_mut() {
                    v.retain(|i| {
                        let p = nums(&i["p"]);
                        i["id"].as_str().is_some_and(|s| s.starts_with("lamp") || s.starts_with("door")) && p.len() > 1 && p[0] > w[0] - 1.2 && p[1] > w[1] - 1.2 && p[0] < w[2] + 1.2 && p[1] < w[3] + 1.2
                    });
                }
                p.add_instances(&q, list[i].2)?;
            }
            let mut lid = |z: f32, down: bool| {
                let id = p.builder.materials.resolve("concrete_light", None);
                let mut m = Mesh { name: "end of the stairwell".into(), ..Default::default() };
                let c = |x: f32, y: f32| b_to_world(vec3(x, y, z));
                // wider than the stairwell: on the next storey it can have a larger landing
                let mut q = [c(w[0] - 1.5, w[1] - 1.5), c(w[2] + 1.5, w[1] - 1.5), c(w[2] + 1.5, w[3] + 1.5), c(w[0] - 1.5, w[3] + 1.5)];
                if down {
                    q.reverse();
                }
                m.quad(id, q);
                let i = p.builder.add_mesh(m);
                p.builder.add_instance(i, Affine3A::IDENTITY);
            };
            if me + 2 < list.len() {
                lid(list[me + 2].2 - (home.slab + 0.02) as f32, true);
            }
            if me > 1 {
                lid(list[me - 1].2 - (home.slab - 0.01) as f32, false);
            }
        }
        let file = status_dir().join(format!("data/instances/bld_{}.json", atlas.level));
        if file.is_file() {
            let mut q = json(&file)?;
            let low = q["items"].as_array().into_iter().flatten().map(|i| i["z"].as_f64().unwrap_or(0.0) as f32).fold(f32::MAX, f32::min);
            let ffl = if list[me].2 > 3.0 && low > 0.7 * list[me].2 && !home.from_floor(list[me].2) { 0.0 } else { list[me].2 }; // heights above the site or above the floor
            if !furniture && single {
                q["bare"] = (0.3 + list[me].2 - ffl).into();
            }
            p.add_instances(&q, ffl)?;
        }
        for f in &home.site {
            p.add_storey(&format!("assets/geo/site_{f}.glb"), 0.0)?;
        }
        // trees, tables and parasols of the plaza stand in front of the two lower storeys
        for f in home.front.iter().filter(|_| me <= 1) {
            let mut q = json(&status_dir().join(format!("data/instances/{f}.json")))?;
            q["lod"] = "LOD1".into();
            p.add_instances(&q, 0.0)?;
        }
        // the land beyond the modelled site
        p.add_ground("asphalt", home.land, 3000.0);
        let white = main_lamps(&mut p.builder.materials).map(|e| Vec3::ONE / e.max(Vec3::splat(1e-6)));
        let mut group = [None; 8];
        LAMPS.iter().enumerate().for_each(|(i, l)| group[Lamps::index(l.0).unwrap()] = Some(i));
        // the pictures of leaves are only at hand in compressed form
        p.builder.materials.list.iter_mut().filter(|m| m.alpha_test > 0.0 && m.tex.is_none()).for_each(|m| m.alpha_test = -m.alpha_test);
        balcony_lamps(&mut p.builder);
        let mut scene = std::mem::take(&mut p.builder).build(BuildOptions::default());
        // signs, streets and cars have their own light in the app. The lamps of roof, balconies and façade burn together with those of the common areas (by day the app
        // switches them off, but then their light would be lost in the daylight anyway)
        group[Lamps::index("facade").unwrap()] = group[Lamps::index("common").unwrap()];
        scene.lamps = Lamps(group.map(|g| g.is_some() as u8 as f32));
        scene.mirrors.clear(); // sunlight mirrored by façades is sharp and moves: left to the app
        let lights = Lights::new(&scene);
        // sky of radiance 1, suns of 1 kilolux
        let suns = home.keys.iter().map(|&t| { let s = solar::sun(t, solar::site()); Sun::new(solar::dir_world(s.azimuth, s.elevation, solar::site()), Vec3::ONE) }).collect();
        let mut env = Env::new(&(|d: Vec3| if d.y > 0.0 { Vec3::ONE } else { Vec3::ZERO }), suns, EnvOptions { height: 64, ..Default::default() });
        env.sampled = false;
        let g = rt_core::glass::Glass::from_id("glass_facade").unwrap().t;
        let mut print = fingerprints(&scene, &white, &group);
        print[0] = hash(print[0], placed.as_bytes());
        let shine = shine::Lamps::new(&shine::open(&scene, &lights.list), &group, &white);
        Ok(Stage { scene, lights, lamps: shine, env, sun_tint: g / luminance(g), group, white, furnished: furniture && (single || !placed.is_empty()), other, print, warnings: p.warnings })
    }
    pub fn world(&self) -> World<'_> {
        World { scene: &self.scene, lights: &self.lights, env: &self.env }
    }
}

/// Where the rooms with these names lie: x0, y0, x1, y1 (frame B)
fn boxes(a: &Atlas, name: impl Fn(&str) -> bool) -> Vec<[f32; 4]> {
    let mut out: BTreeMap<&str, [f32; 4]> = BTreeMap::new();
    for i in (0..a.face.len()).filter(|i| a.face[*i] != 0) {
        let f = &a.faces[a.face[i] as usize - 1];
        let room = a.charts[f.chart as usize].room.as_str();
        if name(room) {
            let p = world_to_b(f.o + f.u * (i % a.size) as f32 + f.v * (i / a.size) as f32);
            let b = out.entry(room).or_insert([f32::MAX, f32::MAX, f32::MIN, f32::MIN]);
            *b = [b[0].min(p.x), b[1].min(p.y), b[2].max(p.x), b[3].max(p.y)];
        }
    }
    out.into_values().collect()
}

/// Radiance of the main lamps, kilonits
pub fn main_lamps(t: &mut MaterialTable) -> [Vec3; 3] {
    LAMPS.map(|(_, name)| {
        let i = t.resolve(name, None);
        t.list[i as usize].emit
    })
}

/// The downlights in the soffits of balconies and terraces are drawn as discs that only look bright (15 lm). Their light is that of a real one: the row spot_warm
/// (740 lm for a disc of 10 cm) with a beam of 75 degrees
fn balcony_lamps(b: &mut SceneBuilder) {
    let (disc, real) = (b.materials.resolve("led_warm", None), b.materials.resolve("spot_warm", None));
    let lamp = Material { name: "downlight of a balcony".into(), beam: rt_core::material::beam_of(75.0), ..b.materials.list[real as usize].clone() };
    let id = b.materials.list.len() as u16;
    b.materials.list.push(lamp);
    for m in b.meshes_mut().iter_mut().filter(|m| m.name.ends_with("/lights")) {
        m.mat.iter_mut().filter(|k| **k & !rt_core::scene::CLOSED == disc).for_each(|k| *k = id | *k & rt_core::scene::CLOSED);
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

/// Sets the texels onto the surfaces of the scene. In the atlas walls that run up to 0.4 degrees apart share one direction, that of the largest: the ends of a slanted wall whose
/// corners were read to the millimetre then lie a little before or behind their plane, and light gathered from behind a wall is black. A texel moves only to the place that has
/// its own light map coordinates.
fn settle(a: &mut Atlas, s: &Scene) {
    const REACH: f32 = 5e-3;
    let n = a.size;
    a.lift = par::map(n * n, |i| {
        let (x, y, cover) = (i % n, i / n, a.cover[i]);
        let (Some(f), Some(b)) = (a.face_at(x, y), [5, 6, 9, 10].into_iter().chain(0..16).find(|b| cover >> b & 1 != 0)) else { return 0.0 };
        let q = vec2(x as f32 + ((b & 3) as f32 + 0.5) * 0.25, y as f32 + ((b >> 2) as f32 + 0.5) * 0.25);
        let h = s.closest(&Ray::segment(f.o + f.u * q.x + f.v * q.y + f.n * REACH, -f.n, 2.0 * REACH));
        let own = h.is_hit() && s.lightmap_uv(h.inst, h.prim, vec2(h.u, h.v)).is_some_and(|uv| (uv * n as f32 - q).abs().max_element() < 1.0) && s.surface(&h).ng.dot(f.n) > 0.999;
        if own { REACH - h.t } else { 0.0 }
    });
}
/// Takes texels out of `cover` that lie inside or directly behind something the atlas does not know (doors, fittings). Returns the number of cells (sixteenths of a texel).
pub fn hide_buried(a: &mut Atlas, s: &Scene) -> usize {
    settle(a, s);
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
            let buried = |bit: u32| {
                let st = vec2(x as f32 + ((bit & 3) as f32 + 0.5) * 0.25, y as f32 + ((bit >> 2) as f32 + 0.5) * 0.25);
                let p = f.o + f.u * st.x + f.v * st.y + f.n * (a.lift(x, y) + LIFT);
                let (back, dist) = probe(p, f.n);
                dist < 0.006 || back && [t + b, -t, t - b].iter().filter(|e| probe(p, (f.n + **e * 0.8).normalize()).0).count() >= 2
            };
            for q in [0u32, 2, 8, 10] {
                let m = *c & (0b110011 << q) as u16;
                // two cells of a quarter that lie across from each other; where they differ, each of the four for itself
                let (Some(a), Some(b)) = ([0, 5, 1, 4].map(|i| q + i).into_iter().find(|i| m >> i & 1 != 0), [5, 0, 4, 1].map(|i| q + i).into_iter().find(|i| m >> i & 1 != 0)) else { continue };
                let (ga, gb) = (buried(a), if a == b { false } else { buried(b) });
                let gone = if a == b && ga || ga && gb { m } else if ga || gb { [0, 1, 4, 5].map(|i| q + i).into_iter().filter(|&i| m >> i & 1 != 0 && if i == a { ga } else if i == b { gb } else { buried(i) }).fold(0, |s, i| s | 1 << i) } else { 0 };
                *c &= !gone;
                hidden += gone.count_ones() as usize;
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
    let mut m = Map::new(a.size >> k, house().keys.len());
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

/// Light on everything without a place in the atlas: the world outside, and doors, window posts or luminaires inside. Kept in cells of 0.25 m in the storey that grow
/// with the distance. Seen from the surfaces of the storey it hardly changes within a cell; following every path through all its bounces under seven suns would
/// take most of the time.
pub struct Outside {
    lo: Vec3,
    hi: Vec3,
    cells: HashMap<u64, u32>,
    /// a few points of every cell
    points: Vec<Vec<(u32, Vec3, Vec3)>>,
    /// how often `collect` saw it
    seen: Vec<u32>,
    e: Vec<[f32; CHANNELS]>,
    owner: Option<std::sync::Arc<atlas::Owner>>,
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
        Ok(Outside { lo: lo.max(b.lo) - 0.5, hi: hi.min(b.hi) + 0.5, cells: HashMap::new(), points: vec![], seen: vec![], e: vec![], owner: Some(a.owner().into()) })
    }
    /// Place of a point in the maps, if it has one of its own
    #[inline]
    fn place(&self, s: &Scene, f: &Surface) -> Option<Vec2> {
        s.lightmap_uv(f.inst, f.prim, f.bary).filter(|uv| self.owner.as_ref().map_or(true, |o| o.holds(*uv, f.p, f.ng)))
    }
    /// Cell of a point
    fn key(&self, p: Vec3, n: Vec3) -> u64 {
        let d = (self.lo - p).max(p - self.hi).max_element();
        let k = if d < 0.0 { 0.0 } else { 1.0 + (d / 6.0).max(1.0).log2().ceil().min(6.0) }; // 0.25 m, then 0.5 m up to 6 m away, 1, 2 … 32 m
        let q = (p / (0.25 * k.exp2()) + n * 0.05).floor();
        let axis = n.abs().max_position();
        let side = (axis as u64) << 1 | (n[axis] < 0.0) as u64;
        let c = |v: f32| (v as i64 & 0xffff) as u64;
        c(q.x) | c(q.y) << 16 | c(q.z) << 32 | (k as u64) << 48 | side << 52
    }
    #[inline]
    fn fetch(&self, p: Vec3, n: Vec3) -> Option<&[f32; CHANNELS]> {
        self.cells.get(&self.key(p, n)).map(|&i| &self.e[i as usize])
    }
    /// Looks around everywhere and notes what is seen
    fn collect(&mut self, a: &Atlas, st: &Stage) {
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
                        // not the inside of a body (from texels that lie partly in it), and not a face in a gap: next to the lens of a lamp such a point is a
                        // thousand times brighter than the rest of its cell
                        let back = f.ng.dot(r.dir) > 0.0;
                        let m = if back { -f.ng } else { f.ng };
                        let shell = st.scene.material(h.inst, h.prim).flags & (flag::TWO_SIDED | flag::FOLIAGE) != 0;
                        if self.place(&st.scene, &f).is_none() && (shell || !back) && !st.scene.occluded(&Ray::segment(offset_origin(f.p, m, f.err), m, 0.004)) {
                            out.push((self.key(f.p, m), (y * n + x) as u32 * 16 + i, f.p, m));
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
        self.points = groups.iter().map(|g| points[g.clone()].iter().take(POINTS).map(|p| (p.1, p.2, p.3)).collect()).collect();
        self.cells = groups.iter().enumerate().map(|(i, g)| (points[g.start].0, i as u32)).collect();
        self.seen = groups.iter().map(|g| g.len() as u32).collect();
    }
    /// Computes the light of all cells; with `cache` the paths end at the surfaces of the storey. `spp` samples for a cell that is seen a few times; those that light
    /// many texels get up to eight times as many
    fn light(&mut self, st: &Stage, sun: &Map, cache: Option<&Map>, spp: u32) {
        let (w, o) = (st.world(), Options { direct_sun: true, direct_lamps: true, ..options(10) });
        let none = Outside { lo: self.lo, hi: self.hi, cells: HashMap::new(), points: vec![], seen: vec![], e: vec![], owner: self.owner.clone() };
        self.e = par::map(self.points.len(), |g| {
            let list = &self.points[g];
            let spp = (spp * self.seen[g] / 4).clamp(spp / 2, spp * 8);
            let mut v = Gather::new(st, sun, cache, &none);
            (v.direct_sun, v.direct_lamps) = (true, true);
            for i in 0..spp {
                let q = &list[i as usize % list.len()];
                let mut s = Sampler::sequence(q.0, i, 9);
                v.start(q.1, 1.0);
                w.irradiance(q.1, q.2, 1e-3, &mut s, &o, &mut v);
                v.end();
            }
            v.sum.map(|e| e / spp as f32)
        });
    }
}

/// Sorts the light of one path into channels
pub struct Gather<'a> {
    pub st: &'a Stage,
    pub sun: &'a Map,
    /// known light of the storey's surfaces: the path ends there
    pub cache: Option<&'a Map>,
    pub outside: &'a Outside,
    /// count sunlight, lamp light that arrives without a bounce
    pub direct_sun: bool,
    pub direct_lamps: bool,
    /// for the occlusion channel: where the receiver is, weight of the sample, nothing hit yet
    pub from: Vec3,
    pub weight: f32,
    pub open: bool,
    pub sum: [f32; CHANNELS],
    scratch: shine::Scratch,
}
impl<'a> Gather<'a> {
    pub fn new(st: &'a Stage, sun: &'a Map, cache: Option<&'a Map>, outside: &'a Outside) -> Self {
        Gather { st, sun, cache, outside, direct_sun: false, direct_lamps: false, from: Vec3::ZERO, weight: 1.0, open: true, sum: [0.0; CHANNELS], scratch: Default::default() }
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
        for (s, e) in self.sum[LAMP..AO].chunks_exact_mut(3).zip(e[LAMP..AO].chunks_exact(3)) {
            (s[0], s[1], s[2]) = (s[0] + w.x * e[0], s[1] + w.y * e[1], s[2] + w.z * e[2]);
        }
    }
    #[inline(always)]
    fn day(&mut self, v: Vec3) {
        self.sum[DAY..DAY + 3].iter_mut().zip(v.to_array()).for_each(|(s, v)| *s += v);
    }
    /// before a sample from `p`
    pub fn start(&mut self, p: Vec3, weight: f32) {
        (self.from, self.weight, self.open) = (p, weight, true);
    }
    /// after it
    pub fn end(&mut self) {
        if self.open {
            self.sum[AO] += self.weight;
        }
    }
    /// For the guides: light by kind, in proportions of a sunny day
    fn kinds(&self) -> [f32; KINDS] {
        std::array::from_fn(|i| match i {
            0..=4 => self.sum[i] * SKY_PART,
            5..=11 => self.sum[i] * SUN_PART,
            _ => self.sum[LAMP..AO].iter().sum(),
        })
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
                if bounces > 0 || self.direct_sun {
                    self.sum[SUN + k as usize] += luminance(v);
                    self.day(v * SUN_PART);
                }
            }
            Source::Lamp { channel, .. } => {
                if let Some(g) = self.st.group[channel as usize].filter(|_| bounces > 0 || self.direct_lamps) {
                    self.sum[LAMP + 3 * g..][..3].iter_mut().zip((v * self.st.white[g]).to_array()).for_each(|(s, v)| *s += v);
                }
            }
        }
    }
    #[inline]
    fn surface(&mut self, c: &Contact) -> Known {
        let sf = c.surface;
        if self.open {
            // occlusion by things within 2.5 m, fading out
            self.open = false;
            self.sum[AO] += self.weight * (sf.p.distance(self.from) / 2.5).min(1.0);
        }
        let w = c.weight * c.albedo * (1.0 / PI);
        let Some(uv) = self.outside.place(&self.st.scene, sf).filter(|_| c.front) else {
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
    Options { max_bounces: bounces, rr_start: 3, split_glass: 0, full_nee: 99, clamp: 0.0, regularize: true, sun_caustics: true, each_sun: true, direct_sun: false, direct_lamps: false }
}

/// Side of the tiles that share a list of lamps, in texels of the atlas: about 1.3 m
const PATCH: usize = 32;
/// Fingerprint of a storey with its layout in the map, before `hide_buried`
fn own_print(a: &Atlas, st: &Stage) -> u64 {
    hash(hash(hash(st.print[0], bytemuck::cast_slice(&a.face)), bytemuck::cast_slice(&a.cover)), format!("{:?}", a.faces).as_bytes())
}
/// The lamps that matter for every tile of the atlas, for every chart in it: neighbours in the atlas may lie in different rooms
pub struct Sight(Vec<Vec<(u32, Near)>>);
impl Sight {
    /// as the last start has left them in `file`, or new ones; `own`: see `own_print`
    fn load(file: Option<&Path>, own: u64, a: &Atlas, st: &Stage) -> Sight {
        let key = format!("version {VERSION}, lamps of storey {own:016x}");
        if let Some(s) = file.and_then(|f| std::fs::read(f).ok()).and_then(|b| Sight::read(&b, &key, st)) {
            return s;
        }
        let s = Sight::new(a, st);
        // only saves time: no error if it cannot be written
        file.map(|f| std::fs::write(f, s.bytes(&key)));
        s
    }
    fn new(a: &Atlas, st: &Stage) -> Sight {
        let (across, side, k) = (a.size / PATCH, PATCH / 4, 2);
        Sight(par::map(across * across, |t| {
            let (x0, y0) = (t % across * side, t / across * side);
            let mut charts: Vec<(u32, Vec<(usize, usize, u32)>)> = vec![];
            for (x, y) in (0..side * side).map(|i| (x0 + i % side, y0 + i / side)) {
                let (cells, Some(chart)) = (a.cells(x, y, k), a.chart_of_block(x, y, k)) else { continue };
                if cells > 0 {
                    match charts.iter_mut().find(|c| c.0 == chart) {
                        Some(c) => c.1.push((x, y, cells)),
                        None => charts.push((chart, vec![(x, y, cells)])),
                    }
                }
            }
            charts.into_iter().map(|(chart, used)| {
                // golden ratio: any number of the first points is spread over the part
                let points: Vec<(Vec3, Vec3)> = (0..48).map(|i| {
                    let mut s = Sampler::sequence((t as u32).wrapping_add(chart.wrapping_mul(7717)), i, 57);
                    let (x, y, cells) = used[((i as f32 * 0.618_034 + 0.5).fract() * used.len() as f32) as usize % used.len()];
                    a.point(x, y, k, cells, s.next_2d())
                }).collect();
                (chart, st.lamps.near(st, &points, t as u32))
            }).collect()
        }))
    }
    #[inline]
    fn get(&self, tile: usize, chart: u32) -> Option<&Near> {
        let t = &self.0[tile];
        t.iter().find(|n| n.0 == chart).or(t.first()).map(|n| &n.1)
    }
    /// for the next start of the program; `base`: see `bake`
    fn bytes(&self, base: &str) -> Vec<u8> {
        let mut b = format!("{base:<120}\n").into_bytes();
        for t in &self.0 {
            b.extend((t.len() as u32).to_le_bytes());
            t.iter().for_each(|(chart, n)| { b.extend(chart.to_le_bytes()); n.write(&mut b); });
        }
        b
    }
    fn read(b: &[u8], base: &str, st: &Stage) -> Option<Sight> {
        let mut b = b.strip_prefix(format!("{base:<120}\n").as_bytes())?;
        let word = |b: &mut &[u8]| -> Option<u32> { let (w, rest) = b.split_at_checked(4)?; *b = rest; Some(u32::from_le_bytes(w.try_into().ok()?)) };
        let mut out = vec![];
        while !b.is_empty() {
            let n = word(&mut b)?;
            out.push((0..n).map(|_| Some((word(&mut b)?, Near::read(&mut b, st.lamps.len())?))).collect::<Option<Vec<_>>>()?);
        }
        (!out.is_empty()).then_some(Sight(out))
    }
}

/// Light straight from the lamps on one block of texels, in two halves. `soft`: see shine::Lamps::light, in texels. The smallest texels get one point per half: four of
/// them stand for one of the next size
#[allow(clippy::too_many_arguments)]
fn lamp_light(a: &Atlas, st: &Stage, x: usize, y: usize, k: u32, cells: u32, seed: u32, soft: f32, near: &Near, scratch: &mut shine::Scratch) -> [[f32; AO - LAMP]; 2] {
    let points = if k == 0 { 1 } else { 2u32 };
    let soft = soft * a.edge(x, y, k);
    std::array::from_fn(|half| {
        let mut out = [0f32; AO - LAMP];
        for i in 0..points {
            let mut s = Sampler::pixel(x as u32, y as u32, i, points.trailing_zeros(), seed + 7 + half as u32);
            let (p, n) = a.point(x, y, k, cells, s.next_2d());
            let e = st.lamps.light(st, near, p, n, soft, 6, &mut s, scratch);
            out.iter_mut().zip(e.iter().flat_map(|e| e.to_array())).for_each(|(o, e)| *o += e / points as f32);
        }
        out
    })
}
/// `spp` samples of one block of texels, in two halves. `near`: the lamps around, for their direct light; without it only the light of `o` counts. `guide`: where to
/// look, `learn`: what was found
#[allow(clippy::too_many_arguments)]
fn gather(a: &Atlas, st: &Stage, x: usize, y: usize, k: u32, spp: u32, seed: u32, o: &Options, near: Option<&Near>, guide: Option<&Guide>, mut learn: Option<&mut Learn>, g: &mut Gather) -> Option<[[f32; CHANNELS]; 2]> {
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
            if o.direct_sun || o.direct_lamps {
                g.start(p, 1.0);
                w.irradiance(p, n, LIFT, &mut s, o, g);
            } else {
                let before = if learn.is_some() { g.kinds() } else { [0.0; KINDS] };
                let u = s.next_2d();
                let (u, weight) = guide.map_or((u, 1.0), |g| g.warp(u));
                g.start(p, weight);
                w.irradiance_towards(p, n, LIFT, u, weight, &mut s, o, g);
                if let Some(l) = &mut learn {
                    let now = g.kinds();
                    l.note(u, weight, &std::array::from_fn(|i| now[i] - before[i]));
                }
            }
            g.end();
        }
        *out = g.sum.map(|v| v / (spp / 2) as f32);
    }
    if let Some(near) = near {
        let e = lamp_light(a, st, x, y, k, cells, seed, 1.25, near, &mut g.scratch);
        out.iter_mut().zip(e).for_each(|(o, e)| o[LAMP..AO].iter_mut().zip(e).for_each(|(o, e)| *o += e));
    }
    Some(out)
}

/// All light of the storey at a quarter of the resolution. A few complete light paths per texel give a first estimate; in two more passes every texel looks around
/// once and takes what it sees from the estimate before. An error of the estimate shrinks by the reflectance of the room (about half) in every pass, and its
/// noise disappears because every texel sees hundreds of others.
pub fn coarse(a: &Atlas, st: &Stage, sun: &Map, near: &Sight, outside: &mut Outside, spp: u32) -> (Map, Guides) {
    let k = 2;
    let n = a.size >> k;
    let id = lightmap::chart_ids(a, k);
    let normal: Vec<Vec3> = par::map(n * n, |i| (0..16).find_map(|q| a.face_at((i % n << k) + (q & 3), (i / n << k) + (q >> k))).map_or(Vec3::ZERO, |f| f.n));
    let mut old: Option<Map> = None;
    let mut guides = Guides::default();
    const TILE: usize = PATCH / 4;
    let tiles = (n / TILE) * (n / TILE);
    let texels = |i: usize| (0..TILE * TILE).map(move |q| (i % (n / TILE) * TILE + q % TILE, i / (n / TILE) * TILE + q / TILE));
    let lap = |name: &str, t: Instant, c: f64| eprintln!("    {name}: {:.1} s, {:.1} s of CPU time", t.elapsed().as_secs_f32(), process_cpu() - c);
    let (t, c) = (Instant::now(), process_cpu());
    // the light straight from the lamps is the same in all passes
    let lamps: Vec<Vec<[[f32; AO - LAMP]; 2]>> = par::map(tiles, |i| { let mut s = shine::Scratch::default(); texels(i).filter_map(|(x, y)| Some(a.cells(x, y, k)).filter(|c| *c > 0).map(|c| a.chart_of_block(x, y, k).and_then(|chart| near.get(i, chart)).map_or([[0.0; AO - LAMP]; 2], |near| lamp_light(a, st, x, y, k, c, 100, 0.0, near, &mut s)))).collect() });
    lap("light straight from the lamps", t, c);
    let (t, c) = (Instant::now(), process_cpu());
    outside.light(st, sun, None, 8);
    lap("cells", t, c);
    for (pass, spp, bounces) in [(0, (spp / 8).max(4), 10), (1, spp / 2, 6), (2, spp, 6)] {
        if pass == 2 {
            let (t, c) = (Instant::now(), process_cpu());
            outside.light(st, sun, old.as_ref(), 16);
            lap("cells", t, c);
        }
        let (t, c) = (Instant::now(), process_cpu());
        let (o, outside) = (options(bounces), &*outside);
        let mut learnt = vec![];
        let rows: Vec<Vec<(usize, [[f32; CHANNELS]; 2])>> = par::map(tiles, |i| {
            let mut g = Gather::new(st, sun, old.as_ref(), outside);
            let mut learn: Vec<(u32, Learn)> = vec![];
            let lit: Vec<(usize, [[f32; CHANNELS]; 2])> = texels(i).filter_map(|(x, y)| {
                let chart = a.chart_of_block(x, y, k)?;
                let j = learn.iter().position(|l| l.0 == chart).unwrap_or_else(|| { learn.push((chart, Learn::default())); learn.len() - 1 });
                gather(a, st, x, y, k, spp.next_multiple_of(2), 100 + 10 * pass, &o, None, guides.get(i, chart), Some(&mut learn[j].1), &mut g).map(|e| (y * n + x, e))
            }).collect();
            let lit = lit.into_iter().zip(&lamps[i]).map(|((q, mut e), l)| { e.iter_mut().zip(l).for_each(|(e, l)| e[LAMP..AO].iter_mut().zip(l).for_each(|(e, l)| *e += l)); (q, e) }).collect::<Vec<_>>();
            (lit, learn.into_iter().filter_map(|(c, l)| Some((c, l.guide()?))).collect::<Vec<_>>())
        }).into_iter().map(|(lit, g)| { learnt.push(g); lit }).collect();
        guides = Guides(learnt);
        lap("all surfaces", t, c);
        let mut h = lightmap::Halves { size: n, a: vec![vec![0.0; n * n]; CHANNELS], b: vec![vec![0.0; n * n]; CHANNELS] };
        let mut known = vec![false; n * n];
        for (i, e) in rows.into_iter().flatten() {
            known[i] = true;
            for c in 0..CHANNELS {
                (h.a[c][i], h.b[c][i]) = (e[0][c], e[1][c]);
            }
        }
        let with_data: Vec<u32> = id.iter().zip(&known).map(|(i, k)| if *k { *i } else { 0 }).collect();
        let rest = lightmap::sparse(&mut h, &with_data, &(0..LAMP).map(|c| c..c + 1).chain([LAMP..LAMP + 3, LAMP + 3..LAMP + 6, LAMP + 6..AO, DAY..CHANNELS]).collect::<Vec<_>>(), 2u32.saturating_sub(k));
        let f = lightmap::Filter { radius: 4, patch: 1, ..Default::default() };
        let mut px: Vec<Vec<f32>> = vec![];
        for g in [0..SUN, SUN..LAMP, LAMP..LAMP + 3, LAMP + 3..LAMP + 6, LAMP + 6..AO, AO..DAY, DAY..CHANNELS] {
            px.extend(lightmap::denoise(&lightmap::Halves { size: n, a: h.a[g.clone()].to_vec(), b: h.b[g].to_vec() }, &with_data, &normal, &f));
        }
        rest.back(&mut px, &with_data, n);
        lightmap::fill(&mut px, &known, &id, n);
        let mut m = Map::new(n, CHANNELS);
        for i in (0..n * n).filter(|&i| id[i] != 0) {
            (0..CHANNELS).for_each(|c| m.px[i * CHANNELS + c] = px[c][i]);
            m.ok[i] = true;
        }
        old = Some(m);
    }
    (old.unwrap(), guides)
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

/// Atlas of a storey for one layout variant, and the number of halvings to `--size`
pub fn load(args: &Args) -> Result<(Atlas, String, u32), String> {
    let level = args.text("level").ok_or("--level L04")?;
    let variant = args.text("variant").unwrap_or("B");
    let mut a = Atlas::load(&args.text("atlas").map_or_else(atlas::default_dir, PathBuf::from), level)?;
    let size: usize = args.or("size", a.size)?;
    let k = (a.size / size.max(1)).max(1).trailing_zeros();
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
    Ok((a, variant.into(), k))
}

pub const HELP: &str = "Baked light, one storey at a time (pipeline/bake/bake_all.sh does all of it). Common options: --level L04  --variant A|B (with partitions and furniture | bare, default)
  STATUS_DIR=folder in the environment: a copy of status/ to work with
  --size 1024 (default: size of the atlas)  --atlas DIR (default pipeline/bake/atlas)  --geo DIR (drafts, as above)  --threads 4  --empty (no furniture)
rt-bake bake    --work DIR  light maps and irradiance volume, raw samples. Exit code 3 = time is up, the same command continues; does nothing if nothing has changed
                --spp 64  --cache-spp 128 (coarse map with all bounces)  --probes 256  --budget 840 (seconds)  --loose (ignore changes outside the storey)  --fresh
                --ask (computes nothing: exit code 4 = has to start from the beginning)  --rooms a,b (only the texels of these rooms)  --volume FILE (then: of this finished volume only the points in them)
rt-bake finish  --work DIR --out DIR  noise filter, seams, compact files .lm   --step .02 (larger = smaller files)  --raw, --png (8 bit maps too)  --float (planes for squeeze)  --tidy (delete raw samples)
                --materials FILE  table with the lamps, if not data/materials.json  --filter (only the noise filter)  --scale NOTE (limits not below those of earlier maps)
                --against DIR  --against-atlas DIR  maps in the app and their atlas: the storey above floor 10 takes the light at the joint of its stairs from them
rt-bake pack    --work DIR --out DIR  joins all finished storeys: volume.bin and manifest.json. Runs again in a second after a lamp row of data/materials.json has changed (finish too)
rt-bake check   --bake DIR  finished maps against light traced from scratch, by channel, room and time of day   --texels 24 (per room)  --spp 1024  --rooms a,b  --list (worst texels)
                other layouts: a copy of status/ (STATUS_DIR) whose data/offices.json opens the office with them; places that are not there are left out  --map B (map of the other variant)
rt-bake test    plausible? Coarse map with few samples (two minutes) against the maps the app has: light and contrast of the lamps and of the day, by surface (--all: by room)
                --against DIR (finished files to compare with)  --against-atlas DIR (their atlas)  --files DIR (test these finished files instead of a coarse map)  --cache-spp 8
rt-bake view    --bake DIR --cam x,y,z --look x,y,z --fov 60 --time 10.5  picture lit by the finished files only   --lamps on|off  --light (no colours)  --res low  --truth 64 (compare with traced light)
                --pick x,y (what is there)  --w 960  --o view.png   |   --sheet (every room by day and at night)
rt-bake around  --work DIR --points in.json --out out.json  light on six sides at single points of a finished bake   --time 10.5,17  --spp 4096
rt-bake squeeze --work DIR --step .02,.04,.08  size and error of the compact files, after finish --float";

/// Exit code 3 = time is up, run again to continue
pub fn bake(args: &Args) -> Result<(), String> {
    threads(args)?;
    let (mut a, variant, k) = load(args)?;
    let (level, size) = (a.level.clone(), a.size >> k);
    let (level, variant) = (level.as_str(), variant.as_str());
    let spp: u32 = args.or::<u32>("spp", 64)?.next_multiple_of(2);
    let dir = PathBuf::from(args.text("work").ok_or("--work folder for intermediate files")?);
    std::fs::create_dir_all(&dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    let budget: f32 = args.or("budget", 840.0)?;
    // --rooms: only the texels of these rooms, all others stay empty (a trial, or a part that is put into finished maps)
    let rooms: Vec<&str> = args.text("rooms").map_or(vec![], |r| r.split(',').collect());
    if !rooms.is_empty() {
        for i in 0..a.face.len() {
            if a.face[i] != 0 && !rooms.contains(&a.charts[a.faces[a.face[i] as usize - 1].chart as usize].room.as_str()) {
                (a.face[i], a.cover[i]) = (0, 0);
            }
        }
    }
    let start = Instant::now();
    let lap = |name: &str, t: Instant, c: f64| eprintln!("  {name}: {:.1} s, {:.1} s of CPU time", t.elapsed().as_secs_f32(), process_cpu() - c);
    let (t, c) = (Instant::now(), process_cpu());
    let geo = args.text("geo").map(Path::new);
    let st = Stage::new(&a, variant, geo, !args.flag("empty"))?;
    st.warnings.iter().for_each(|w| eprintln!("  warning: {w}"));
    lap("scene", t, c);
    // the same input again: nothing to do, or the rest of an interrupted run. `--loose`: also if only things outside the storey have changed
    let bands = Bands { path: dir.join(format!("{level}{variant}.{size}.bands")), size };
    let probes = dir.join(format!("{level}{variant}.probes"));
    let (cache_spp, probe_spp): (u32, u32) = (args.or("cache-spp", 128)?, args.or("probes", 256)?);
    let own = own_print(&a, &st);
    let base = format!("version {VERSION}, coarse {cache_spp}, storey {own:016x}{}", if st.furnished { FURNISHED } else { "" });
    let high = if house().heights(level) == house().usual { String::new() } else { format!(" at {:?} m", house().heights(level)) } + &house().mark;
    let part = if rooms.is_empty() { String::new() } else { format!(", only {}", rooms.join(" ")) };
    let (key, rest) = (format!("{base}, {size} px, {spp} samples, {probe_spp} per probe{high}{part}"), format!(", around {:016x}", st.print[1]));
    let note = dir.join(format!("{level}{variant}.{size}.key"));
    let old = std::fs::read_to_string(&note).unwrap_or_default();
    let same = !args.flag("fresh") && if args.flag("loose") { old.starts_with(&key) } else { old == key.clone() + &rest };
    if same && probes.is_file() && (bands.done() == bands.total() || dir.join(format!("{level}{variant}.{size}.maps")).is_file()) {
        println!("{level}{variant}: up to date");
        return Ok(());
    }
    if args.flag("ask") {
        println!("{level}{variant}: {}", if same { "to be continued" } else { "to be computed" });
        std::process::exit(if same { 0 } else { 4 });
    }
    if !same {
        [&bands.path, &probes, &dir.join(format!("{level}{variant}.cache"))].iter().for_each(|p| { let _ = std::fs::remove_file(p); });
        std::fs::write(&note, key + &rest).map_err(|e| e.to_string())?;
    }
    let (t, c) = (Instant::now(), process_cpu());
    let used = a.cover.iter().filter(|&&c| c != 0).count();
    let hidden = hide_buried(&mut a, &st.scene);
    eprintln!("  {used} of {} texels are used, {hidden} sixteenths of a texel are hidden", a.size * a.size);
    lap("hidden texels", t, c);

    let (t, c) = (Instant::now(), process_cpu());
    let sun = direct_sun(&a, &st, 8);
    lap("direct sun", t, c);
    let (t, c) = (Instant::now(), process_cpu());
    let mut outside = Outside::new(&a, &st)?;
    outside.collect(&a, &st);
    eprintln!("  {} cells for everything without a place in the map; {} lamps", outside.points.len(), st.lamps.len());
    let near = Sight::load(Some(&dir.join(format!("{level}{variant}.near"))), own, &a, &st);
    lap("lamps in sight", t, c);
    let (t, c) = (Instant::now(), process_cpu());
    let file = dir.join(format!("{level}{variant}.cache"));
    let (cache, guides) = match stored(&file, &base, a.size >> 2, &mut outside) {
        Some(m) => m,
        None => {
            let (m, g) = coarse(&a, &st, &sun, &near, &mut outside, cache_spp);
            outside.light(&st, &sun, Some(&m), 24);
            numbers_only("coarse map", m.px.iter().chain(outside.e.iter().flatten()))?;
            store(&file, &base, &m, &outside, &g)?;
            (m, g)
        }
    };
    lap("coarse map", t, c);

    let (t, c) = (Instant::now(), process_cpu());
    let gather_cpu = c;
    let from = bands.done();
    // cut off a half-written band
    let mut f = std::fs::OpenOptions::new().create(true).truncate(false).write(true).open(&bands.path).map_err(|e| e.to_string())?;
    f.set_len((from * bands.band_len()) as u64).and_then(|_| f.seek(SeekFrom::End(0))).map_err(|e| e.to_string())?;
    let o = options(6);
    let mut texels = 0usize;
    // --band: only this one, into a file of its own, to look at the effect of a change
    let only: Option<usize> = args.text("band").map(|b| b.parse().map_err(|_| "--band number".to_string())).transpose()?;
    for b in only.map_or(from..bands.total(), |b| b..b + 1) {
        let tile = PATCH >> k;
        let across = size / tile;
        let tiles = par::map(across * (BAND / tile), |i| {
            let (x0, y0) = (i % across * tile, b * BAND + i / across * tile);
            let patch = b * BAND / tile * across + i;
            let mut g = Gather::new(&st, &sun, Some(&cache), &outside);
            let mut out = vec![];
            for y in y0..y0 + tile {
                for x in x0..x0 + tile {
                    let Some(chart) = a.chart_of_block(x, y, k) else { continue };
                    if let Some(e) = gather(&a, &st, x, y, k, spp, 0, &o, near.get(patch, chart), guides.get(patch, chart), None, &mut g) {
                        out.push((y - b * BAND, x, e, a.cells(x, y, k)));
                    }
                }
            }
            out
        });
        numbers_only("map", tiles.iter().flatten().flat_map(|t| t.2.iter().flatten()))?;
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
        if only.is_some() {
            lap("band", t, c);
            return std::fs::write(dir.join(format!("{level}{variant}.{size}.band{b}")), bytemuck::cast_slice(&buf)).map_err(|e| e.to_string());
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
    if !rooms.is_empty() {
        println!("{level}{variant}: {size} px, {texels} texels x {spp} samples in {}", rooms.join(", "));
    }
    // --volume: the volume of the whole storey, of which only the points in these rooms are computed again
    let whole = args.text("volume").map(|f| std::fs::read(f).map_err(|e| format!("{f}: {e}"))).transpose()?;
    let whole: Option<Vec<f32>> = whole.map(|b| b.chunks_exact(4).map(|q| f32::from_le_bytes(q.try_into().unwrap())).collect());
    if !rooms.is_empty() && whole.is_none() {
        return Ok(());
    }
    let part = whole.as_deref().map(|w| (w, boxes(&a, |r| rooms.contains(&r))));
    let (t, c) = (Instant::now(), process_cpu());
    // no furniture around the points of the volume: a point below a table would darken its top
    let empty = if st.furnished { Some(Stage::new(&a, variant, geo, false)?) } else { None };
    let v = volume(&a, empty.as_ref().unwrap_or(&st), &sun, &cache, &outside, probe_spp, part)?;
    numbers_only("light volume", v.iter())?;
    std::fs::write(&probes, bytemuck::cast_slice::<f32, u8>(&v)).map_err(|e| e.to_string())?;
    lap("probes", t, c);
    let n = texels as f64 * spp as f64 / 1e6;
    println!("{level}{variant}: {size} px, {texels} texels x {spp} samples, {:.2} million per second of CPU time", n / (process_cpu() - gather_cpu).max(0.01));
    Ok(())
}

/// The coarse map of a storey with few samples, and the present light of the lamps: for `rt-bake test`
pub fn coarse_only(a: &mut Atlas, variant: &str, args: &Args) -> Result<(Map, [Vec3; 3]), String> {
    let st = Stage::new(a, variant, args.text("geo").map(Path::new), !args.flag("empty"))?;
    let own = own_print(a, &st);
    hide_buried(a, &st.scene);
    let sun = direct_sun(a, &st, 2);
    let mut outside = Outside::new(a, &st)?;
    outside.collect(a, &st);
    // with --work the long run that follows finds the list of lamps there
    let near = Sight::load(args.text("work").map(|w| Path::new(w).join(format!("{}{variant}.near", a.level))).as_deref(), own, a, &st);
    let m = coarse(a, &st, &sun, &near, &mut outside, args.or("cache-spp", 8)?).0;
    Ok((m, main_lamps(&mut Project::new(status_dir(), "data/materials.json")?.builder.materials)))
}
/// A value that is not a number would spread through the whole storey and look like light in the finished files
fn numbers_only<'a>(what: &str, mut v: impl Iterator<Item = &'a f32>) -> Result<(), String> {
    if v.all(|v| v.is_finite()) { Ok(()) } else { Err(format!("{what}: values that are not numbers, stopped")) }
}

/// The coarse map and the light of the cells outside, kept for the next start
fn store(path: &Path, key: &str, m: &Map, outside: &Outside, guides: &Guides) -> Result<(), String> {
    let mut b = format!("{key:<120}\n").into_bytes();
    b.extend(m.ok.iter().map(|&v| v as u8));
    b.extend_from_slice(bytemuck::cast_slice(&m.px));
    b.extend_from_slice(bytemuck::cast_slice(&outside.e));
    b.extend(guides.bytes());
    let part = path.with_extension("part");
    std::fs::write(&part, b).and_then(|_| std::fs::rename(&part, path)).map_err(|e| format!("{}: {e}", path.display()))
}
fn stored(path: &Path, key: &str, size: usize, outside: &mut Outside) -> Option<(Map, Guides)> {
    let b = std::fs::read(path).ok()?;
    let (n, cells) = (size * size, outside.points.len());
    let b = b.strip_prefix(format!("{key:<120}\n").as_bytes())?;
    let (b, guides) = b.split_at_checked(n + (n + cells) * CHANNELS * 4)?;
    let guides = Guides::read(guides)?;
    let mut v = b[n..].chunks_exact(4).map(|q| f32::from_le_bytes(q.try_into().unwrap()));
    let px = v.by_ref().take(n * CHANNELS).collect();
    outside.e = (0..cells).map(|_| std::array::from_fn(|_| v.next().unwrap_or(0.0))).collect();
    Some((Map { size, ch: CHANNELS, px, ok: b[..n].iter().map(|&v| v != 0).collect() }, guides))
}

/// Irradiance on the six sides of a small cube at `p`: +x -x +y -y +z -z of the world
fn six(st: &Stage, sun: &Map, cache: &Map, outside: &Outside, p: Vec3, i: usize, spp: u32) -> [[f32; CHANNELS]; 6] {
    let (w, o) = (st.world(), options(6));
    let side = |k: usize| { let mut d = Vec3::ZERO; d[k / 2] = if k % 2 == 0 { 1.0 } else { -1.0 }; d };
    let near = st.lamps.near(st, &(0..48).map(|i| (p, side(i % 6))).collect::<Vec<_>>(), i as u32);
    let looks = (spp / 64).max(4);
    std::array::from_fn(|k| {
        let d = side(k);
        let mut g = Gather::new(st, sun, Some(cache), outside);
        for q in 0..spp {
            let mut s = Sampler::sequence((i * 6 + k) as u32, q, 77);
            g.start(p, 1.0);
            w.irradiance(p, d, 0.0, &mut s, &o, &mut g);
            g.end();
        }
        let mut e = g.sum.map(|v| v / spp as f32);
        for q in 0..looks {
            let mut s = Sampler::sequence((i * 6 + k) as u32, q, 78);
            let l = st.lamps.light(st, &near, p, d, 0.4, 16, &mut s, &mut g.scratch);
            e[LAMP..AO].iter_mut().zip(l.iter().flat_map(|e| e.to_array())).for_each(|(o, e)| *o += e / looks as f32);
        }
        e
    })
}

/// `rt-bake around`: light at single points in the air, on six sides, with the scene and the coarse map of a finished bake. To check what the app makes of the volume
pub fn around(args: &Args) -> Result<(), String> {
    threads(args)?;
    let (mut a, variant, _) = load(args)?;
    let dir = PathBuf::from(args.text("work").ok_or("--work folder of rt-bake bake")?);
    let (points, out) = (args.text("points").ok_or("--points file with [[x, y, height above the floor], ...]")?, args.text("out").ok_or("--out file.json")?);
    let points: Vec<[f32; 3]> = std::fs::read(points).map_err(|e| e.to_string()).and_then(|b| serde_json::from_slice(&b).map_err(|e| e.to_string())).map_err(|e| format!("{points}: {e}"))?;
    let geo = args.text("geo").map(Path::new);
    let st = Stage::new(&a, &variant, geo, !args.flag("empty"))?;
    hide_buried(&mut a, &st.scene);
    let sun = direct_sun(&a, &st, 8);
    let mut outside = Outside::new(&a, &st)?;
    outside.collect(&a, &st);
    let file = dir.join(format!("{}{variant}.cache", a.level));
    let key = std::fs::read(&file).map_err(|e| format!("{}: {e}", file.display()))?.iter().take(120).map(|b| *b as char).collect::<String>();
    let cache = match stored(&file, key.trim_end(), a.size >> 2, &mut outside) {
        Some((m, _)) => m,
        None => {
            eprintln!("  the coarse map belongs to other models, making a new one");
            let m = coarse(&a, &st, &sun, &Sight::new(&a, &st), &mut outside, args.or("cache-spp", 48)?).0;
            outside.light(&st, &sun, Some(&m), 24);
            m
        }
    };
    let empty = if st.furnished { Some(Stage::new(&a, &variant, geo, false)?) } else { None };
    let (st, ffl, spp) = (empty.as_ref().unwrap_or(&st), atlas::storey(&a.level)?.1, args.or("spp", 4096)?);
    let lamp = main_lamps(&mut Project::new(status_dir(), "data/materials.json")?.builder.materials);
    let hours: Vec<f64> = args.text("time").unwrap_or("10.5").split(',').map(|t| t.trim().parse().map_err(|_| format!("--time {t}: not a number"))).collect::<Result<_, _>>()?;
    let sides = par::map(points.len(), |i| {
        let [x, y, h] = points[i];
        let e = six(st, &sun, &cache, &outside, vec3(x, ffl + h, -y), i, spp);
        // +x -x +y -y +z -z of the building
        [0, 1, 5, 4, 2, 3].map(|k| e[k])
    });
    let table = |hours: f64| {
        let m = Moment::new(hours);
        let list: Vec<_> = sides.iter().zip(&points).map(|(e, p)| {
            let lamps = e.map(|e| std::array::from_fn::<f32, 3, _>(|c| (0..3).map(|g| e[LAMP + 3 * g + c] * lamp[g][c]).sum()));
            let day = e.map(|e| { let t = vec3(e[DAY], e[DAY + 1], e[DAY + 2]); (m.day(&e) * t / luminance(t).max(1e-9)).to_array() });
            let tint = e.map(|e| { let t = vec3(e[DAY], e[DAY + 1], e[DAY + 2]); (t / luminance(t).max(1e-9)).to_array() });
            serde_json::json!({ "p": p, "day": day, "lamps": lamps, "tint": tint, "ch": e.map(|e| e[..LAMP].to_vec()) })
        }).collect();
        // what the channels were multiplied with, kilonits and kilolux, linear rgb
        let sources = serde_json::json!({ "low": m.low.map(|v| v.to_array()), "zenith": m.zenith.to_array(), "sun_keys": m.sun.map(|v| v.to_array()), "lamps": lamp.map(|v| v.to_array()) });
        serde_json::json!({ "time": hours, "sources": sources, "points": list })
    };
    let about = "irradiance in kilolux on the directions +x -x +y -y +z -z of the building; p = x, y, height above the floor; day = daylight at the time given, lamps = all lamps at 100 %, linear rgb; ch = channels low sky +x +y -x -y, zenith, sun keys 0 to 6 per unit of their source";
    let mut o = serde_json::json!({ "about": about, "level": a.level });
    for h in hours { o[format!("t{h}")] = table(h); }
    std::fs::write(out, serde_json::to_vec(&o).unwrap()).map_err(|e| format!("{out}: {e}"))?;
    println!("{} points", points.len());
    Ok(())
}

/// Channels of a probe: those of the maps without the occlusion
pub const PROBE: usize = CHANNELS - 1;
/// Light in the air of the storey, for furniture and everything else without a place in the maps. Per probe `PROBE` channels x [c0, c1x, c1y, c1z] (B axes); not
/// scaled. Probes inside walls or outside the building take the mean of their neighbours.
///
/// `part`: a finished volume and the places (frame B) whose points are computed again
pub fn volume(a: &Atlas, st: &Stage, sun: &Map, cache: &Map, outside: &Outside, spp: u32, part: Option<(&[f32], Vec<[f32; 4]>)>) -> Result<Vec<f32>, String> {
    const L: usize = PROBE * 4;
    let ffl = atlas::storey(&a.level)?.1;
    let (org, step, [nx, ny]) = house().grid;
    let heights = house().heights(&a.level);
    let n = nx * ny * heights.len();
    if part.as_ref().is_some_and(|p| p.0.len() != n * L) {
        return Err("the finished volume has another size".into());
    }
    let within = |b: &[[f32; 4]], p: Vec3| { let q = world_to_b(p); b.iter().any(|b| q.x > b[0] && q.y > b[1] && q.x < b[2] && q.y < b[3]) };
    // stairs go on above and below
    let wells = boxes(a, |r| a.is_stairs(r));
    let at = |i: usize| -> Vec3 {
        let (x, y, h) = (i % nx, i / nx % ny, i / (nx * ny));
        vec3(org[0] + x as f32 * step, ffl + heights[h], -(org[1] + y as f32 * step))
    };
    let s = &st.scene;
    // inside = above a floor and below a ceiling of this storey, not in something solid, and not in a box too small for the grid (lift cars, cupboards): their
    // light would shine through the walls
    let box_like = |p: Vec3| -> bool {
        let free = |d: Vec3| { let h = s.closest(&Ray::new(p, d)); if h.is_hit() { h.t } else { f32::INFINITY } };
        [vec3(1.0, 0.0, 0.0), vec3(0.0, 0.0, 1.0), vec3(0.707, 0.0, 0.707), vec3(0.707, 0.0, -0.707)].iter().all(|d| free(*d) + free(-*d) < 2.6)
    };
    let inside = |p: Vec3| -> bool {
        let own = |d: Vec3| {
            let h = s.closest(&Ray::new(p, d));
            h.is_hit() && h.t < 6.5 && { let sf = s.surface(&h); sf.ng.dot(d) < 0.0 && s.lightmap_uv(h.inst, h.prim, sf.bary).is_some() }
        };
        let solid = |d: Vec3| { let h = s.closest(&Ray::new(p, d)); h.is_hit() && h.t < 1.5 && { let m = s.material(h.inst, h.prim); s.surface(&h).ng.dot(d) > 0.0 && m.glass.is_none() && m.flags & (flag::TWO_SIDED | flag::FOLIAGE) == 0 } };
        let around = [vec3(1.0, 0.1, 0.0), vec3(-1.0, 0.1, 0.0), vec3(0.0, 0.1, 1.0), vec3(0.0, 0.1, -1.0)];
        // a second try a little to the side: the first may meet a lamp or a pipe
        [Vec3::ZERO, vec3(0.17, 0.0, 0.11)].iter().any(|o| { let q = |d: Vec3| { let h = s.closest(&Ray::new(p + *o, d)); h.is_hit() && h.t < 6.5 && s.lightmap_uv(h.inst, h.prim, s.surface(&h).bary).is_some() }; within(&wells, p) || own(Vec3::NEG_Y) && q(Vec3::Y) }) && around.iter().filter(|d| solid(d.normalize())).count() < 2 && !box_like(p)
    };
    // On a roof the places under the open sky count too: what stands on its terrace takes the light of the lamps from here, and as the mean of the neighbours it
    // would be that of the stair houses
    let roof = house().role(&a.level) == "roof";
    let open = |p: Vec3| roof && !s.closest(&Ray::new(p, Vec3::Y)).is_hit() && { let h = s.closest(&Ray::new(p, Vec3::NEG_Y)); h.is_hit() && h.t < 6.5 };
    let probes: Vec<Option<Vec<f32>>> = par::map(n, |i| {
        let p = at(i);
        if !inside(p) && !open(p) {
            return None;
        }
        if let Some((whole, places)) = &part {
            if !within(places, p) {
                return Some(whole[i * L..(i + 1) * L].to_vec());
            }
        }
        let e = six(st, sun, cache, outside, p, i, spp);
        // constant and linear part of the irradiance as a function of the direction; world axes (x, y up, z) -> B (x, -z, y)
        Some((0..CHANNELS).filter(|&c| c != AO).flat_map(|c| { let (sum, ax) = ((0..6).map(|k| e[k][c]).sum::<f32>() / 6.0, |k: usize| 0.5 * (e[2 * k][c] - e[2 * k + 1][c])); [sum, ax(0), -ax(2), ax(1)] }).collect())
    });
    let known = probes.iter().filter(|p| p.is_some()).count();
    eprintln!("  {known} of {n} probes are inside{}", if roof { " or under the open sky" } else { "" });
    if known == 0 {
        return Err("no probe inside the storey".into());
    }
    let mut out = vec![0f32; n * L];
    let mut ok: Vec<bool> = probes.iter().map(|p| p.is_some()).collect();
    probes.iter().enumerate().filter_map(|(i, p)| p.as_ref().map(|p| (i, p))).for_each(|(i, p)| out[i * L..(i + 1) * L].copy_from_slice(p));
    // outwards from the known probes; neighbours at the same height first, they are in the same room more often
    while ok.iter().any(|k| !k) {
        let new: Vec<(usize, Vec<f32>)> = (0..n)
            .filter(|&i| !ok[i])
            .filter_map(|i| {
                let (x, y, h) = ((i % nx) as isize, (i / nx % ny) as isize, (i / (nx * ny)) as isize);
                let (mut s, mut w) = (vec![0f32; L], 0f32);
                for dh in -1..=1isize {
                    for dy in -1..=1isize {
                        for dx in -1..=1isize {
                            let (qx, qy, qh) = (x + dx, y + dy, h + dh);
                            if qx < 0 || qy < 0 || qh < 0 || qx >= nx as isize || qy >= ny as isize || qh >= heights.len() as isize {
                                continue;
                            }
                            let j = (qh as usize * ny + qy as usize) * nx + qx as usize;
                            if ok[j] {
                                let f = [1.0, 0.5, 0.35][(dx.abs() + dy.abs()).max(1) as usize - 1] * if dh == 0 { 1.0 } else { 0.4 };
                                s.iter_mut().zip(&out[j * L..]).for_each(|(a, b)| *a += b * f);
                                w += f;
                            }
                        }
                    }
                }
                (w > 0.0).then(|| (i, s.iter().map(|v| v / w).collect()))
            })
            .collect();
        for (i, v) in new {
            out[i * L..(i + 1) * L].copy_from_slice(&v);
            ok[i] = true;
        }
    }
    Ok(out)
}

/// `rt-bake check`: random texels of every room, traced without any stored light and with many samples, against the finished files
pub fn check(args: &Args) -> Result<(), String> {
    threads(args)?;
    let (mut a, variant, k) = load(args)?;
    let size = a.size >> k;
    // --map B: the map of the other variant against the light in this one
    let maps = Baked::load(Path::new(args.text("bake").ok_or("--bake folder with manifest.json")?), &a.level, args.text("map").unwrap_or(&variant), "high")?;
    let st = Stage::new(&a, &variant, args.text("geo").map(Path::new), !args.flag("empty"))?;
    hide_buried(&mut a, &st.scene);
    let nothing = Map { size: 1, ch: 7, px: vec![0.0; 7], ok: vec![false] };
    let outside = Outside { lo: Vec3::ZERO, hi: Vec3::ZERO, cells: HashMap::new(), points: vec![], seen: vec![], e: vec![], owner: None };
    let (each, spp): (usize, u32) = (args.or("texels", 24)?, args.or("spp", 1024)?);
    let mut rooms: BTreeMap<String, Vec<usize>> = BTreeMap::new();
    // with another layout some surfaces of the map are not there
    let there = |x: usize, y: usize| -> bool {
        let Some((q, f)) = (0..1usize << (2 * k)).find_map(|q| a.face_at((x << k) + (q & ((1 << k) - 1)), (y << k) + (q >> k)).map(|f| (q, f))) else { return false };
        let p = f.o + f.u * (((x << k) + (q & ((1 << k) - 1))) as f32 + 0.5) + f.v * (((y << k) + (q >> k)) as f32 + 0.5);
        let h = st.scene.closest(&Ray::new(p + f.n * 0.03, -f.n));
        h.is_hit() && h.t < 0.05 && st.scene.lightmap_uv(h.inst, h.prim, st.scene.surface(&h).bary).is_some()
    };
    for i in 0..size * size {
        if a.cells(i % size, i / size, k) >= 8 << (2 * k) && (!st.other || there(i % size, i / size)) {
            rooms.entry(a.charts[a.chart_of_block(i % size, i / size, k).unwrap() as usize].room.clone()).or_default().push(i);
        }
    }
    let only: Vec<&str> = args.text("rooms").map_or(vec![], |r| r.split(',').collect());
    let list: Vec<(String, usize)> = rooms.iter().filter(|r| if only.is_empty() { r.1.len() > 400 } else { only.contains(&r.0.as_str()) }).flat_map(|(r, t)| (0..each).map(move |q| (r.clone(), t[(((q as f64 + 0.5) * 0.618_033_988_749).fract() * t.len() as f64) as usize]))).collect();
    // --grid CHART,STEP --o FILE: every STEP-th texel of one chart instead, as float32 [columns, rows, then per texel lux of the reference and of the map at the three moments]
    let mut grid = None;
    let list = match args.text("grid").and_then(|g| g.split_once(',')).and_then(|(c, s)| Some((c.parse::<usize>().ok()?, s.parse::<usize>().ok()?))) {
        Some((c, step)) => {
            let q = a.charts.get(c).ok_or("--grid: no such chart")?;
            let [x0, y0, x1, y1] = q.rect.map(|v| v >> k);
            let (nx, ny) = ((x1 - x0) / step, (y1 - y0) / step);
            grid = Some((nx, ny));
            (0..nx * ny).map(|i| (q.room.clone(), (y0 + i / nx * step + step / 2) * size + x0 + i % nx * step + step / 2)).collect()
        }
        None => list,
    };
    let o = Options { max_bounces: 16, direct_lamps: true, ..options(16) };
    let lamp = main_lamps(&mut Project::new(status_dir(), "data/materials.json")?.builder.materials);
    struct Row {
        room: String,
        texel: usize,
        want: [f32; 15],
        noise: [f32; 15],
        is: [f32; 16],
    }
    let rows: Vec<Row> = par::map(list.len(), |q| {
        let (room, i) = &list[q];
        let mut g = Gather::new(&st, &nothing, None, &outside);
        g.direct_lamps = true;
        let e = gather(&a, &st, i % size, i / size, k, spp, 4242, &o, None, None, None, &mut g).unwrap_or([[f32::NAN; CHANNELS]; 2]);
        let e = e.map(|e| std::array::from_fn::<f32, 15, _>(|c| if c < LAMP { e[c] } else { (0..3).map(|g| e[c + 3 * g] * lamp[g][c - LAMP]).sum() }));
        Row { room: room.clone(), texel: *i, want: std::array::from_fn(|c| 0.5 * (e[0][c] + e[1][c])), noise: std::array::from_fn(|c| 0.5 * (e[0][c] - e[1][c])), is: maps.read(vec2((i % size) as f32 + 0.5, (i / size) as f32 + 0.5) / size as f32) }
    });
    let name = ["sky +x", "sky +y", "sky -x", "sky -y", "zenith", "sun 6:40", "sun 8:00", "sun 10:00", "sun 12:40", "sun 15:00", "sun 17:00", "sun 18:40", "lamp r", "lamp g", "lamp b"];
    println!("{}{variant}: {} texels, {spp} samples each: sum of the map / sum of the reference, mean deviation of a texel (that of the reference itself)", a.level, rows.len());
    for c in 0..15 {
        let (mut m, mut r, mut d, mut n) = (0f64, 0f64, 0f64, 0f64);
        for q in &rows {
            (m, r) = (m + q.is[c] as f64, r + q.want[c] as f64);
            (d, n) = (d + (q.is[c] - q.want[c]).abs() as f64, n + q.noise[c].abs() as f64);
        }
        println!("  {:10} {:.3}   {:4.1} % ({:.1} %)", name[c], m / r.max(1e-12), 100.0 * d / r.max(1e-12), 100.0 * n / r.max(1e-12));
    }
    // the light of three moments per room
    let moments = [(10.5, 0.0), (17.0, 0.0), (21.0, 1.0)].map(|(h, on)| (Moment::new(house().hour(h)), on));
    if let Some((nx, ny)) = grid {
        let lux = |c: &[f32]| moments.each_ref().map(|m| 1000.0 * (luminance(m.0.day(c)) + m.1 * luminance(vec3(c[12], c[13], c[14]))));
        let mut v = vec![nx as f32, ny as f32];
        rows.iter().for_each(|r| v.extend(lux(&r.want).into_iter().chain(lux(&r.is))));
        let f = args.text("o").ok_or("--o FILE")?;
        return std::fs::write(f, bytemuck::cast_slice(&v)).map_err(|e| format!("{f}: {e}"));
    }
    println!("map / reference by room at 10:30, 17:00 (daylight only), 21:00 with lamps: ratio of the mean illuminance (typical texel); mean illuminance of the reference in lux");
    let light = |c: &[f32], m: &(Moment, f32)| 1000.0 * (luminance(m.0.day(c)) + m.1 * luminance(vec3(c[12], c[13], c[14])));
    // what is darker than this looks black
    const DARK: f32 = 5.0;
    let line = |name: &str, q: &[&Row]| {
        let v = moments.each_ref().map(|m| {
            let (x, y) = q.iter().fold((0.0, 0.0), |s, r| (s.0 + light(&r.is, m), s.1 + light(&r.want, m)));
            let t = q.iter().map(|r| ((light(&r.is, m) + DARK) / (light(&r.want, m) + DARK)).ln()).sum::<f32>() / q.len() as f32;
            (if y > DARK * q.len() as f32 { format!("{:5.2} ({:4.2})", x / y, t.exp()) } else { " ".repeat(12) }, y / q.len() as f32)
        });
        println!("  {name:16} {} {} {}   {:6.0} {:6.0} {:6.0}", v[0].0, v[1].0, v[2].0, v[0].1, v[1].1, v[2].1);
    };
    rows.chunks(each).for_each(|q| line(&q[0].room, &q.iter().collect::<Vec<_>>()));
    let mut kinds: BTreeMap<&str, Vec<&Row>> = BTreeMap::new();
    rows.iter().for_each(|r| kinds.entry(&a.charts[a.chart_of_block(r.texel % size, r.texel / size, k).unwrap() as usize].kind).or_default().push(r));
    kinds.iter().for_each(|(k, q)| line(&format!("all: {k}"), q));
    if args.flag("list") {
        let mut worst: Vec<(f32, &Row, usize)> = rows.iter().flat_map(|r| (0..3).map(move |m| (m, r))).map(|(m, r)| (((light(&r.is, &moments[m]) + DARK) / (light(&r.want, &moments[m]) + DARK)).ln(), r, m)).collect();
        worst.sort_by(|a, b| b.0.abs().total_cmp(&a.0.abs()));
        for (d, r, m) in worst.iter().take(25) {
            let (x, y) = (r.texel % size, r.texel / size);
            let f = (0..1usize << (2 * k)).find_map(|q| a.face_at((x << k) + (q & ((1 << k) - 1)), (y << k) + (q >> k)));
            println!("  texel {x} {y} ({}, {}): {:.2} x at {} ({:.0} lx), B {:.2?}", r.room, a.charts[a.chart_of_block(x, y, k).unwrap() as usize].kind, d.exp(), ["10:30", "17:00", "21:00"][*m], light(&r.want, &moments[*m]), f.map(|f| world_to_b(f.o + f.u * (x << k) as f32 + f.v * (y << k) as f32).to_array()));
        }
    }
    Ok(())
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
    /// a wall of 6 m that runs a hair beside the plane the atlas has for it: none of it is taken for buried, what a board covers still is
    #[test]
    fn slanted_walls_are_not_buried() {
        const N: usize = 64;
        let away = |x: f32| (x - 3.0) * 3e-4;
        let mut b = SceneBuilder::new(MaterialTable::default());
        let grey = b.materials.add(Material::plain("grey", Vec3::splat(0.5), 0.5));
        let (mut wall, mut soup) = (Mesh::default(), rt_core::testscene::Soup::default());
        let corners = [(0.0, 0.0), (6.0, 0.0), (6.0, 3.0), (0.0, 3.0)];
        wall.quad(grey, corners.map(|(x, y)| vec3(x, y, away(x))));
        wall.uv1 = corners.map(|(x, y)| [x * 10.0 / N as f32, y * 10.0 / N as f32]).to_vec();
        soup.boxy(vec3(2.0, 1.0, 0.002), vec3(3.0, 2.0, 0.05));
        for m in [wall, Mesh::soup(grey, &soup)] {
            let k = b.add_mesh(m);
            b.add_instance(k, Affine3A::IDENTITY);
        }
        let on = |i: usize| i % N < 60 && i / N < 30;
        let mut a = Atlas {
            level: "L01".into(), size: N, charts: vec![], seams: vec![], joints: vec![], files: vec![], stairs: vec![], lift: vec![],
            faces: vec![atlas::Face { chart: 0, o: Vec3::ZERO, u: Vec3::X * 0.1, v: Vec3::Y * 0.1, n: Vec3::Z }],
            face: (0..N * N).map(|i| on(i) as u16).collect(),
            cover: (0..N * N).map(|i| if on(i) { u16::MAX } else { 0 }).collect(),
        };
        assert_eq!(hide_buried(&mut a, &b.build(BuildOptions::default())), 10 * 10 * 16);
        for x in [0, 5, 31, 58, 59] {
            let (p, n) = a.point(x, 25, 0, 16, vec2(0.4, 0.5));
            assert!((p.z - away(p.x)).abs() < 5e-5 && n == Vec3::Z, "{x}: {p} instead of {}", away(p.x));
        }
    }
    #[test]
    fn a_texel_is_only_for_its_own_surface() {
        // a floor of 0.8 x 0.8 m; the last column has no surface
        let a = Atlas {
            level: "L01".into(), size: 8, charts: vec![], seams: vec![], joints: vec![], files: vec![], stairs: vec![], lift: vec![],
            faces: vec![atlas::Face { chart: 0, o: Vec3::ZERO, u: Vec3::X * 0.1, v: Vec3::Z * 0.1, n: Vec3::Y }],
            face: (0..64).map(|i| (i % 8 < 7) as u16).collect(),
            cover: vec![u16::MAX; 64],
        };
        let (own, uv, p) = (a.owner(), vec2(0.5, 0.25), vec3(0.4, 0.0, 0.2));
        assert!(own.holds(uv, p, Vec3::Y));
        assert!(own.holds(uv, p + vec3(0.0, 0.08, 0.0), Vec3::X), "a narrow face beside it");
        assert!(!own.holds(uv, p + vec3(0.0, 2.97, 0.0), Vec3::Y), "far away");
        assert!(!own.holds(uv, p, -Vec3::Y), "looks the other way");
        assert!(!own.holds(vec2(0.95, 0.25), vec3(0.76, 0.0, 0.2), Vec3::Y), "a texel of nobody");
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
