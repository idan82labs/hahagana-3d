//! `rt-bake finish`: from the raw samples of `rt-bake bake` to the files the app reads: noise filter, seams, filling, two resolutions, 8 bit.
//! `rt-bake pack`: joins the storeys: irradiance volume and manifest.json (format: head of src/render/mat_bake.js).
use crate::args::Args;
use crate::atlas::{self, Atlas};
use crate::bench::process_cpu;
use crate::bake::{self, Bands, AO, CHANNELS, COVER, DAY, LAMP, PROBE, SUN};
use crate::house::house;
use crate::lightmap::{self, Filter, Halves};
use crate::project::*;
use crate::view::{Baked, Moment};
use rt_core::math::*;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::time::Instant;

/// Channels that are filtered together: they share their edges
const GROUPS: [(usize, usize); 6] = [(0, SUN), (SUN, LAMP), (LAMP, LAMP + 3), (LAMP + 3, LAMP + 6), (LAMP + 6, AO), (DAY, CHANNELS)];

fn write(p: &Path, b: &[u8]) -> Result<(), String> {
    std::fs::write(p, b).map_err(|e| format!("{}: {e}", p.display()))
}
/// Largest value worth storing. The few surfaces next to a lamp or right behind the glass can be many times brighter than the rooms; they are cut off at a level that
/// looks blown out anyway, so that the 8 bits serve the rooms.
fn top(px: &[f32], ok: &[bool]) -> f32 {
    let mut v: Vec<f32> = px.iter().zip(ok).filter(|(_, k)| **k).map(|(v, _)| *v).collect();
    if v.is_empty() {
        return 1e-6;
    }
    let mut at = |q: f32| { let k = ((v.len() as f32 * q) as usize).min(v.len() - 1); *v.select_nth_unstable_by(k, f32::total_cmp).1 };
    let (high, usual) = (at(0.9995), at(0.9));
    (high.min(6.0 * usual) * 1.02).max(1e-6)
}

/// Colours of luminance 1 on a line
struct Tints {
    ends: [[f32; 3]; 2],
}
impl Tints {
    /// 0..1 between the two ends, for the colour closest to that of `c`
    fn at(&self, c: Vec3) -> f32 {
        let (l, a, b) = (luminance(c), Vec3::from(self.ends[0]), Vec3::from(self.ends[1]));
        let d = b - a;
        if l > 1e-9 && d.length_squared() > 1e-9 { ((c / l - a).dot(d) / d.length_squared()).clamp(0.0, 1.0) } else { 0.5 }
    }
}
/// Line through the colours of the map: mean and main direction of their spread
fn tints(px: &[Vec<f32>], cover: &[f32]) -> Tints {
    let list: Vec<(Vec3, f32)> = (0..cover.len()).filter(|&i| cover[i] > 0.0).filter_map(|i| { let c = vec3(px[0][i], px[1][i], px[2][i]); let l = luminance(c); (l > 1e-4).then(|| (c / l, cover[i] * l.sqrt())) }).collect();
    let sum: f64 = list.iter().map(|x| x.1 as f64).sum();
    if sum <= 0.0 {
        return Tints { ends: [[1.0; 3]; 2] };
    }
    let total = |f: &dyn Fn(Vec3, f32) -> Vec3| -> Vec3 { let t = list.iter().fold([0f64; 3], |mut a, (c, w)| { let v = f(*c, *w); (0..3).for_each(|k| a[k] += v[k] as f64); a }); Vec3::from(t.map(|v| (v / sum) as f32)) };
    let mean = total(&|c, w| c * w);
    let mut dir = vec3(1.0, 0.0, -1.0);
    for _ in 0..30 {
        let q = total(&|c, w| (c - mean) * ((c - mean).dot(dir) * w));
        if q.length_squared() < 1e-20 {
            break;
        }
        dir = q.normalize();
    }
    if dir.x < dir.z {
        dir = -dir; // from cool to warm
    }
    // ends of the line: 1 % and 99 % of the light
    let mut t: Vec<(f32, f32)> = list.iter().map(|(c, w)| ((*c - mean).dot(dir), *w)).collect();
    t.sort_unstable_by(|a, b| a.0.total_cmp(&b.0));
    let at = |q: f64| { let mut s = 0.0; mean + dir * t.iter().find(|x| { s += x.1 as f64; s >= q * sum }).map_or(0.0, |x| x.0) };
    let norm = |c: Vec3| { let c = c.max(Vec3::splat(0.02)); (c / luminance(c)).to_array() };
    Tints { ends: [norm(at(0.01)), norm(at(0.99))] }
}

/// One group of channels without its noise
fn calm(mut h: Halves, from: usize, id: &[u32], normal: &[Vec3], k: u32, spots: bool, f: &Filter) -> Vec<Vec<f32>> {
    let (size, n) = (h.size, h.a.len());
    let colour = from >= LAMP;
    let rest = lightmap::sparse(&mut h, id, &if colour { vec![0..n] } else { (0..n).map(|c| c..c + 1).collect::<Vec<_>>() }, 2u32.saturating_sub(k));
    if spots && (LAMP..AO).contains(&from) {
        eprintln!("  {} texels with light that leaked out of lamps", lightmap::spots(&mut h, id, 0..n));
    }
    let mut px = if h.a.iter().all(|p| p.iter().all(|v| *v == 0.0)) { h.a } else { lightmap::clean(h, id, normal, &[4, 5, 7][k.min(2) as usize..], f) };
    rest.back(&mut px, id, size);
    px
}
/// The noise filter on a square part of a map, for trials: --region x,y,size (multiples of 16) --channels 5,12 [--most 40] [--k .8] [--patch 3] --o file, float32 [channel, row, column]
pub fn trial(args: &Args) -> Result<(), String> {
    bake::threads(args)?;
    let (a, variant, k) = bake::load(args)?;
    let size = a.size >> k;
    let list = |name: &str| -> Result<Vec<usize>, String> { args.text(name).ok_or(format!("--{name}"))?.split(',').map(|v| v.parse().map_err(|_| format!("--{name}: {v}"))).collect() };
    let (at, ch) = (list("region")?, list("channels")?);
    let (x, y, n) = (at[0], at[1], at[2]);
    let bands = Bands { path: PathBuf::from(args.text("work").ok_or("--work")?).join(format!("{}{variant}.{size}.bands", a.level)), size };
    let cut = |c: usize| -> Result<Vec<f32>, String> { let p = bands.plane(c)?; Ok((0..n * n).map(|i| p[(y + i / n) * size + x + i % n]).collect()) };
    let (cover, id) = (cut(COVER)?, lightmap::chart_ids(&a, k));
    let id: Vec<u32> = (0..n * n).map(|i| if cover[i] > 0.0 { id[(y + i / n) * size + x + i % n] } else { 0 }).collect();
    let normal: Vec<Vec3> = (0..n * n).map(|i| (0..1usize << (2 * k)).find_map(|q| a.face_at(((x + i % n) << k) + (q & ((1 << k) - 1)), ((y + i / n) << k) + (q >> k))).map_or(Vec3::ZERO, |f| f.n)).collect();
    let half = |h: usize| (ch[0]..ch[1]).map(|c| cut(h * CHANNELS + c)).collect::<Result<Vec<_>, _>>();
    let d = Filter::default();
    let num = |name: &str, d: f32| args.text(name).and_then(|v| v.parse().ok()).unwrap_or(d);
    let px = calm(Halves { size: n, a: half(0)?, b: half(1)? }, ch[0], &id, &normal, k, false, &Filter { most: num("most", d.most), k: num("k", d.k), patch: num("patch", d.patch as f32) as usize, ..d });
    write(Path::new(args.text("o").ok_or("--o")?), bytemuck::cast_slice(&px.concat()))
}

/// Filtered maps: one plane of half floats per channel (without the occlusion) and the coverage. Texels without samples are filled when they are read (`finish`)
struct Maps {
    path: PathBuf,
    size: usize,
}
impl Maps {
    fn plane(&self, c: usize) -> Result<Vec<f32>, String> {
        let e = |e: std::io::Error| format!("{}: {e}", self.path.display());
        let n = self.size * self.size;
        let mut f = std::fs::File::open(&self.path).map_err(e)?;
        let mut h = vec![0u16; n];
        f.seek(SeekFrom::Start((c * n * 2) as u64)).and_then(|_| f.read_exact(bytemuck::cast_slice_mut(&mut h))).map_err(e)?;
        Ok(h.into_iter().map(bake::from_half).collect())
    }
    /// The slow part: noise filter over the raw samples
    fn make(&self, a: &Atlas, k: u32, bands: &Bands, spots: bool) -> Result<(), String> {
        let (size, t) = (self.size, Instant::now());
        let cover = bands.plane(COVER)?;
        let known: Vec<bool> = cover.iter().map(|c| *c > 0.0).collect();
        let id = lightmap::chart_ids(a, k);
        let with_data: Vec<u32> = id.iter().zip(&known).map(|(i, k)| if *k { *i } else { 0 }).collect();
        let normal: Vec<Vec3> = (0..size * size).map(|i| (0..1usize << (2 * k)).find_map(|q| a.face_at((i % size << k) + (q & ((1 << k) - 1)), (i / size << k) + (q >> k))).map_or(Vec3::ZERO, |f| f.n)).collect();
        let tmp = self.path.with_extension("part");
        let e = |e: std::io::Error| format!("{}: {e}", tmp.display());
        let mut f = std::io::BufWriter::new(std::fs::File::create(&tmp).map_err(e)?);
        let mut put = |p: &[f32]| f.write_all(bytemuck::cast_slice(&p.iter().map(|v| bake::to_half(*v)).collect::<Vec<u16>>())).map_err(|e| e.to_string());
        for (from, to) in GROUPS {
            let half = |h: usize| (from..to).map(|c| bands.plane(h * CHANNELS + c)).collect::<Result<Vec<_>, _>>();
            let h = Halves { size, a: half(0)?, b: half(1)? };
            calm(h, from, &with_data, &normal, k, spots, &Filter::default()).iter().try_for_each(|p| put(p))?;
            eprintln!("  channels {from} to {} filtered: {:.1} s", to - 1, t.elapsed().as_secs_f32());
        }
        put(&cover)?;
        f.flush().map_err(e)?;
        std::fs::rename(&tmp, &self.path).map_err(e)
    }
}

/// Height of the wall between the joint of two storeys and the floor of the upper one
fn slab() -> f32 {
    house().slab as f32
}
/// Texel on the wall of a stairwell: axis and direction it looks to, place of the wall and along it, metres above the joint, light of the lamps
struct Wall {
    side: (usize, bool),
    plane: f32,
    along: f32,
    up: f32,
    light: f32,
    texel: usize,
}
/// `lift`: from the heights of the atlas to metres above the joint. `light`: None for texels without samples
fn walls(a: &Atlas, k: u32, lift: f32, light: impl Fn(usize, usize) -> Option<f32>) -> Vec<Wall> {
    let n = a.size >> k;
    let one = |i: usize| {
        let (x, y) = (i % n, i / n);
        a.chart_of_block(x, y, k).filter(|c| a.is_stairs(&a.charts[*c as usize].room))?;
        let light = light(x, y)?;
        let (u, v, f) = (0..1usize << (2 * k)).find_map(|q| { let (u, v) = ((x << k) + (q & ((1 << k) - 1)), (y << k) + (q >> k)); Some((u, v, a.face_at(u, v)?)) })?;
        let p = f.o + f.u * (u as f32 + 0.5) + f.v * (v as f32 + 0.5);
        let axis = if f.n.x.abs() > 0.7 { 0 } else { 2 };
        (f.n.y.abs() < 0.3).then(|| Wall { side: (axis, f.n[axis] > 0.0), plane: p[axis], along: p[2 - axis], up: p.y + lift, light, texel: i })
    };
    (0..n * n).filter_map(one).collect()
}
/// Light right at the joint, by wall (5 cm) and place along it (20 cm): led on from two strips of 20 cm, `s` = 1 above the joint, -1 below
fn edge(w: &[Wall], s: f32) -> BTreeMap<((usize, bool), i32, i32), f32> {
    let mut m: BTreeMap<_, [(f32, f32); 2]> = BTreeMap::new();
    for w in w.iter().filter(|w| s * w.up > 0.04 && s * w.up < 0.44) {
        let e = &mut m.entry((w.side, (w.plane * 20.0).round() as i32, (w.along * 5.0).round() as i32)).or_default()[(s * w.up > 0.24) as usize];
        *e = (e.0 + w.light, e.1 + 1.0);
    }
    m.into_iter().filter(|(_, e)| e[0].1 > 0.0 && e[1].1 > 0.0).map(|(k, e)| { let [a, b] = e.map(|e| e.0 / e.1); (k, (1.7 * a - 0.7 * b).max(0.3 * a)) }).collect()
}
/// Factor for the light of the lamps on the wall inside the slab, so that it meets the light of the storey below at the joint and is its own at the floor
fn meet(own: &[Wall], below: &[Wall]) -> Vec<(usize, f32)> {
    let above = edge(own, 1.0);
    let ratio: Vec<_> = edge(below, -1.0).into_iter().filter_map(|(k, b)| { let a = *above.get(&k)?; (a > 0.005 && b > 0.0025).then(|| (k.0, k.1 as f32 / 20.0, k.2 as f32 / 5.0, (b / a).ln())) }).collect();
    let mut all: Vec<f32> = ratio.iter().map(|r| r.3).collect();
    all.sort_by(f32::total_cmp);
    let Some(&middle) = all.get(all.len() / 2) else { return vec![] };
    let one = |w: &Wall| {
        let near = ratio.iter().filter(|r| r.0 == w.side && (r.1 - w.plane).abs() < 0.4);
        let (sum, n) = near.fold((0.0, 0.0), |s, r| { let e = (-((r.2 - w.along) / 0.3).powi(2)).exp() + 1e-9; (s.0 + e * r.3, s.1 + e) });
        let t = (w.up / slab()).clamp(0.0, 1.0);
        (w.texel, ((1.0 - t * t * (3.0 - 2.0 * t)) * if n > 0.0 { sum / n } else { middle }).exp())
    };
    own.iter().filter(|w| w.up > -0.05 && w.up < slab()).map(one).collect()
}
/// The app shows floors 7 to 10 with the map of floor 6. The storey above them (the roof house) has other lamps in its stairwells than floor 7, so the light would jump at the joint.
/// `px`: light of the lamps of this storey, three colours, `known`: texels with samples. Returns the factor at the joint (median)
fn join_stairs(a: &Atlas, k: u32, px: &mut [Vec<f32>], known: &[bool], args: &Args) -> Result<Option<f32>, String> {
    let (me, ffl) = atlas::storey(&a.level)?;
    let levels = json(&status_dir().join("data/levels.json"))?;
    let below = &levels["levels"][me.wrapping_sub(1)];
    let (Some(id), Some(plan)) = (below["id"].as_str(), below["plan"].as_str()) else { return Ok(None) };
    if id == plan {
        return Ok(None);
    }
    let dir = |name: &str, d: PathBuf| args.text(name).map_or(d, PathBuf::from);
    let maps = Baked::load(&dir("against", status_dir().join("assets/bake")), plan, "A", "high")?;
    let b = Atlas::load(&dir("against-atlas", atlas::default_dir()), plan)?;
    let joint = ffl - slab();
    let lift = atlas::storey(id)?.1 - atlas::storey(plan)?.1 - joint;
    let n = a.size >> k;
    let own = walls(a, k, -joint, |x, y| { let i = y * n + x; known[i].then(|| luminance(vec3(px[0][i], px[1][i], px[2][i]))) });
    let kb = (b.size / maps.size()).trailing_zeros();
    let below = walls(&b, kb, lift, |x, y| { let t = maps.texel(x, y); (b.cells(x, y, kb) > 0).then(|| luminance(vec3(t[LAMP], t[LAMP + 1], t[LAMP + 2]))) });
    let new = meet(&own, &below);
    let mut at_joint: Vec<f32> = own.iter().filter(|w| w.up > -0.05 && w.up < slab()).zip(&new).filter(|(w, _)| w.up.abs() < 0.05).map(|(_, f)| f.1).collect();
    at_joint.sort_by(f32::total_cmp);
    px.iter_mut().for_each(|p| new.iter().for_each(|(i, f)| p[*i] *= f));
    Ok(at_joint.get(at_joint.len() / 2).copied())
}

/// `--tidy` deletes the raw samples afterwards. A second run (other lamps in data/materials.json) starts from the filtered maps and takes seconds.
pub fn finish(args: &Args) -> Result<(), String> {
    bake::threads(args)?;
    let (a, variant, k) = bake::load(args)?;
    let (level, size) = (a.level.as_str(), a.size >> k);
    let work = PathBuf::from(args.text("work").ok_or("--work folder of rt-bake bake")?);
    let out = PathBuf::from(args.text("out").ok_or("--out folder for the files")?);
    std::fs::create_dir_all(&out).map_err(|e| format!("{}: {e}", out.display()))?;
    let bands = Bands { path: work.join(format!("{level}{variant}.{size}.bands")), size };
    let maps = Maps { path: work.join(format!("{level}{variant}.{size}.maps")), size };
    let time = |p: &Path| std::fs::metadata(p).and_then(|m| m.modified()).ok();
    if bands.path.is_file() && time(&maps.path) < time(&bands.path) {
        if bands.done() < bands.total() {
            return Err(format!("{}: {} of {} bands", bands.path.display(), bands.done(), bands.total()));
        }
        maps.make(&a, k, &bands, args.flag("spots"))?;
    }
    if args.flag("filter") {
        return Ok(());
    }
    if args.flag("tidy") {
        let _ = std::fs::remove_file(&bands.path);
    }
    let id = lightmap::chart_ids(&a, k);
    let low = (a.size >> 2).min(512);
    let kl = (size / low).trailing_zeros();
    let id_low = lightmap::chart_ids(&a, k + kl);
    let seams = |k: u32| -> Vec<atlas::Seam> { let f = 1.0 / (1 << k) as f32; a.seams.iter().chain(if variant == "A" { &a.joints[..] } else { &[] }).map(|s| atlas::Seam { charts: s.charts, a: s.a.map(|p| p * f), b: s.b.map(|p| p * f) }).collect() };
    let cover = maps.plane(PROBE)?;
    let known: Vec<bool> = cover.iter().map(|c| *c > 0.0).collect();
    // daylight, then the lamps with the colours they have now
    let mut px: Vec<Vec<f32>> = (0..LAMP).map(|c| maps.plane(c)).collect::<Result<_, _>>()?;
    let mut project = Project::new(status_dir(), args.text("materials").unwrap_or("data/materials.json"))?;
    let lamp = bake::main_lamps(&mut project.builder.materials);
    for c in 0..3 {
        let mut sum = vec![0f32; size * size];
        for (g, l) in lamp.iter().enumerate() {
            maps.plane(LAMP + 3 * g + c)?.iter().zip(&mut sum).for_each(|(p, s)| *s += p * l[c]);
        }
        px.push(sum);
    }
    match join_stairs(&a, k, &mut px[LAMP..LAMP + 3], &known, args) {
        Ok(Some(f)) => println!("{level}{variant}: light of the lamps on the stairs led over to that of the storey below ({f:.2} times at the joint)"),
        Ok(None) => {}
        Err(e) => eprintln!("{level}{variant}: the light on the stairs may jump at the joint with the storey below, its map cannot be read: {e}"),
    }
    let mut day: Vec<Vec<f32>> = (0..3).map(|c| maps.plane(AO + c)).collect::<Result<_, _>>()?;
    lightmap::fill(&mut px, &known, &id, size);
    lightmap::fill(&mut day, &known, &id, size);
    let mix = tints(&day, &cover);
    let (mut small, small_known) = lightmap::shrink(&px, &cover, size, kl);
    let (mut small_day, _) = lightmap::shrink(&day, &cover, size, kl);
    lightmap::fill(&mut small, &small_known, &id_low, low);
    lightmap::fill(&mut small_day, &small_known, &id_low, low);
    lightmap::stitch(&mut px, &known, &id, &seams(k), size);
    lightmap::stitch(&mut small, &small_known, &id_low, &seams(k + kl), low);
    // what the textures hold, 0 … 1. The colour of the daylight lies between two extremes (sky seen through the glass, light from the floor): the fourth channel of
    // the lamp map mixes them
    let mut scale: [f32; 16] = std::array::from_fn(|c| if c < 15 { top(&px[c], &known) } else { 1.0 });
    // --scale NOTE: never below the limits of these earlier maps. Where only a part is new (--rooms), everything else then stays as it was
    if let Some(f) = args.text("scale") {
        json(Path::new(f))?["scale"].as_array().into_iter().flatten().flat_map(|r| r.as_array()).flatten().zip(&mut scale).for_each(|(v, s)| *s = s.max(v.as_f64().unwrap_or(0.0) as f32));
    }
    let stored = |px: &[Vec<f32>], day: &[Vec<f32>], n: usize| -> Vec<Vec<f32>> { (0..16).map(|c| (0..n * n).map(|i| if c < 15 { (px[c][i].max(0.0) / scale[c]).sqrt() } else { mix.at(vec3(day[0][i], day[1][i], day[2][i])) }).collect()).collect() };
    let planes = stored(&px, &day, size);
    if args.flag("float") {
        (0..16).try_for_each(|c| write(&work.join(format!("{level}{variant}.{size}.c{c:02}.f32")), bytemuck::cast_slice(&planes[c])))?;
    }
    let rows: Vec<&[f32]> = scale.chunks(4).collect();
    let furnished = std::fs::read_to_string(bands.path.with_extension("key")).is_ok_and(|k| k.contains(bake::FURNISHED));
    let mut note = json!({ "level": level, "variant": variant, "scale": rows, "tint": mix.ends, "single": a.files.iter().all(|f| f.variant.is_none()), "furnished": furnished, "geo": a.files.iter().filter(|f| f.variant.as_deref().is_none_or(|v| v == variant)).filter_map(|f| Some((f.path.clone(), json!(f.id.as_ref()?)))).collect::<serde_json::Map<_, _>>() });
    if variant == "A" && project.layout_of_level(level) != "plan" {
        note["layout"] = json!(project.layout_of_level(level));
    }
    if args.flag("raw") || args.flag("png") {
        for (res, n, planes) in [("high", size, &planes), ("low", low, &stored(&small, &small_day, low))] {
            let mut files = vec![];
            for m in 0..4 {
                let mut b = vec![0u8; n * n * 4];
                (0..4).for_each(|c| lightmap::encode(&planes[m * 4 + c], n, &mut b, c, 1.0));
                let name = format!("{level}{variant}_{res}_t{m}");
                if args.flag("png") {
                    image::save_buffer(out.join(format!("{name}.png")), &b, n as u32, n as u32, image::ColorType::Rgba8).map_err(|e| e.to_string())?;
                }
                write(&out.join(format!("{name}.bin")), &b)?;
                files.push(format!("{name}.bin"));
            }
            note[res] = json!({ "size": n, "files": files });
        }
    }
    let t = Instant::now();
    // both variants of a storey lie in one texture: a smaller map gets the size of the larger one, the additional part of the file is close to empty
    let (mut planes, mut k) = (planes, k);
    while (a.size >> k) < args.or("as", size)?.min(a.size) {
        let (from, to) = (lightmap::chart_ids(&a, k), lightmap::chart_ids(&a, k - 1));
        planes.iter_mut().for_each(|p| *p = lightmap::double(p, &from, &to, a.size >> (k - 1)));
        k -= 1;
    }
    let parts = compact(&a, k, planes, &scale, &mix.ends, args.or("step", STEP)?);
    let files: Vec<String> = (0..parts.len()).map(|i| format!("{level}{variant}_{i}.lm")).collect();
    files.iter().zip(&parts).try_for_each(|(f, b)| write(&out.join(f), b))?;
    println!("{level}{variant}: {:?} kB, encoded in {:.1} s", parts.iter().map(|p| p.len() / 1024).collect::<Vec<_>>(), t.elapsed().as_secs_f32());
    note["lm"] = json!({ "size": a.size >> k, "low": low, "files": files });
    note["baked"] = json!(size);
    note["heights"] = json!(house().heights(level));
    // the light in the air belongs to these maps: a later bake that is still running must not take it away from `pack`
    if let Ok(b) = std::fs::read(work.join(format!("{level}{variant}.probes"))) {
        write(&work.join(format!("{level}{variant}.air")), &b)?;
    }
    write(&work.join(format!("{level}{variant}.json")), serde_json::to_string_pretty(&note).unwrap().as_bytes())
}

/// Colour of the daylight per probe: byte = part of luminance 1 times this
const TINT: f32 = 80.0;
/// Step of the compact files: errors stay below what one can see
const STEP: f32 = 0.02;
/// Charts of the blocks of the small map, and the planes with sensible values in all texels of these blocks
fn blocks(a: &Atlas, k: u32, mut planes: Vec<Vec<f32>>) -> lm_codec::Map {
    let (size, base) = (a.size >> k, (a.size >> 2).min(512));
    let charts = lightmap::chart_ids(a, (a.size / base).trailing_zeros());
    let f = size / base;
    let id: Vec<u32> = (0..size * size).map(|i| charts[i / size / f * base + i % size / f]).collect();
    let known: Vec<bool> = lightmap::chart_ids(a, k).iter().map(|i| *i != 0).collect();
    lightmap::fill(&mut planes, &known, &id, size);
    lm_codec::Map { size, charts: charts.iter().map(|v| *v as u16).collect(), base, planes }
}
fn compact(a: &Atlas, k: u32, planes: Vec<Vec<f32>>, scale: &[f32; 16], tint: &[[f32; 3]; 2], step: f32) -> Vec<Vec<u8>> {
    let map = blocks(a, k, planes);
    let known: Vec<bool> = lightmap::chart_ids(a, k).iter().map(|i| *i != 0).collect();
    let w = weights(&map.planes, scale, tint, &known);
    lm_codec::encode(&map, &lm_codec::Settings { step, weight: &w })
}

/// How much an error of each stored channel (0 … 1, light = value² · scale) changes the picture: root mean square, over the day and all texels, of the relative
/// change of the light
fn weights(px: &[Vec<f32>], scale: &[f32; 16], tint: &[[f32; 3]; 2], known: &[bool]) -> Vec<f32> {
    let texels: Vec<usize> = (0..known.len()).filter(|&i| known[i]).step_by(37).collect();
    let mut sum = [0f64; 16];
    let hours = [7.0, 8.5, 10.5, 12.65, 14.0, 15.5, 17.0, 18.3, 21.0];
    for h in hours {
        let m = Moment::new(house().hour(h));
        let night = h > 20.0;
        let source: [f32; 16] = std::array::from_fn(|c| match c {
            0..=3 => luminance(m.low[c]),
            4 => luminance(m.zenith),
            5..=11 => luminance(m.sun[c - 5]),
            // an error of the colour counts as well
            12..=14 => if night { [0.45, 0.75, 0.3][c - 12] } else { 0.0 },
            _ => 0.0,
        } * scale[c]);
        let light = |i: usize| -> f32 { if night { luminance(vec3(px[12][i], px[13][i], px[14][i]).powf(2.0) * vec3(scale[12], scale[13], scale[14])) } else { (0..12).map(|c| px[c][i] * px[c][i] * source[c]).sum() } };
        let mean = texels.iter().map(|&i| light(i) as f64).sum::<f64>() / texels.len().max(1) as f64;
        for &i in &texels {
            let e = light(i) + 0.1 * mean as f32;
            (0..15).for_each(|c| sum[c] += sq(2.0 * px[c][i] * source[c] / e.max(1e-12)) as f64);
        }
    }
    let mut w: Vec<f32> = sum.iter().map(|s| (s / (texels.len().max(1) * hours.len()) as f64).sqrt() as f32).collect();
    let spread = (Vec3::from(tint[1]) - Vec3::from(tint[0])).abs();
    w[15] = 0.45 * spread.x + 0.75 * spread.y + 0.3 * spread.z;
    let top = w.iter().fold(0f32, |a, b| a.max(*b));
    w.iter().map(|w| w.max(0.02 * top)).collect()
}

/// `rt-bake squeeze`: size and error of the compact files for several steps, from the planes `finish --float` left in the work folder
pub fn squeeze(args: &Args) -> Result<(), String> {
    let (a, variant, k) = bake::load(args)?;
    let size = a.size >> k;
    let work = PathBuf::from(args.text("work").ok_or("--work folder of rt-bake bake")?);
    let px: Vec<Vec<f32>> = (0..16).map(|c| { let p = work.join(format!("{}{variant}.{size}.c{c:02}.f32", a.level)); std::fs::read(&p).map(|b| b.chunks_exact(4).map(|v| f32::from_le_bytes(v.try_into().unwrap())).collect()).map_err(|e| format!("{}: {e}", p.display())) }).collect::<Result<_, _>>()?;
    let note = json(&work.join(format!("{}{variant}.json", a.level)))?;
    let f = |v: &Value| v.as_f64().unwrap_or(1.0) as f32;
    let scale: [f32; 16] = std::array::from_fn(|c| f(&note["scale"][c / 4][c % 4]));
    let tint: [[f32; 3]; 2] = std::array::from_fn(|i| std::array::from_fn(|c| f(&note["tint"][i][c])));
    let id = lightmap::chart_ids(&a, k);
    let known: Vec<bool> = id.iter().map(|i| *i != 0).collect();
    let map = blocks(&a, k, px);
    let w = weights(&map.planes, &scale, &tint, &known);
    println!("weights {w:.2?}");
    let moments = [8.0, 10.5, 12.65, 17.0].map(|h| Moment::new(house().hour(h)));
    let light = |p: &[f32]| -> [f32; 5] { let e: [f32; 16] = std::array::from_fn(|c| p[c] * p[c] * scale[c]); std::array::from_fn(|m| if m < 4 { luminance(moments[m].day(&e)) } else { luminance(vec3(e[12], e[13], e[14])) }) };
    let steps: Vec<f32> = args.text("step").unwrap_or("0.02,0.04,0.08").split(',').filter_map(|s| s.parse().ok()).collect();
    for step in steps {
        let (t, c) = (Instant::now(), process_cpu());
        let parts = lm_codec::encode(&map, &lm_codec::Settings { step, weight: &w });
        let (t1, c1) = (t.elapsed().as_secs_f32(), process_cpu() - c);
        let (t, c) = (Instant::now(), process_cpu());
        let d = lm_codec::decode(&parts.iter().map(|p| &p[..]).collect::<Vec<_>>()).ok_or("cannot be decoded")?;
        let back = d.planes();
        let (t2, c2) = (t.elapsed().as_secs_f32(), process_cpu() - c);
        println!("step {step}: parts {:?} kB, encoded in {t1:.1} s ({c1:.1} s CPU), decoded in {t2:.1} s ({c2:.2} s CPU)", parts.iter().map(|p| p.len() / 1024).collect::<Vec<_>>());
        let mut e: [Vec<f32>; 5] = Default::default();
        let mean = { let mut s = [0f64; 5]; let mut n = 0; (0..size * size).filter(|&i| known[i]).step_by(11).for_each(|i| { light(&std::array::from_fn::<f32, 16, _>(|c| map.planes[c][i])).iter().zip(&mut s).for_each(|(v, s)| *s += *v as f64); n += 1; }); s.map(|s| (s / n as f64) as f32) };
        for i in (0..size * size).filter(|&i| known[i]).step_by(11) {
            let (x, y) = (light(&std::array::from_fn::<f32, 16, _>(|c| map.planes[c][i])), light(&std::array::from_fn::<f32, 16, _>(|c| back[c][i])));
            (0..5).for_each(|m| if x[m] > 0.05 * mean[m] { e[m].push((y[m] / x[m] - 1.0).abs()) });
        }
        for (m, name) in ["8:00", "10:30", "12:39", "17:00", "lamps"].iter().enumerate() {
            let v = &mut e[m];
            v.sort_by(f32::total_cmp);
            let n = v.len().max(1);
            println!("  {name:6} root mean square {:.2} %, 99 % below {:.2} %, 99.9 % below {:.2} %", 100.0 * (v.iter().map(|e| e * e).sum::<f32>() / n as f32).sqrt(), 100.0 * v[n * 99 / 100], 100.0 * v[n * 999 / 1000]);
        }
    }
    Ok(())
}

/// Joins everything found in the work folder
pub fn pack(args: &Args) -> Result<(), String> {
    let work = PathBuf::from(args.text("work").ok_or("--work folder of rt-bake bake")?);
    let out = PathBuf::from(args.text("out").ok_or("--out folder for the files")?);
    let levels = json(&status_dir().join("data/levels.json"))?;
    let list: Vec<(String, String)> = levels["levels"].as_array().ok_or("data/levels.json: no levels")?.iter().map(|l| (l["id"].as_str().unwrap_or("").into(), l["plan"].as_str().unwrap_or("").into())).collect();
    let mut project = Project::new(status_dir(), "data/materials.json")?;
    project.use_drafts(args.text("geo").map(Path::new))?;
    let mut maps = serde_json::Map::new();
    let mut probes: Vec<(String, Vec<f32>)> = vec![];
    let mut heights = serde_json::Map::new();
    for (id, plan) in &list {
        if id != plan {
            if maps.contains_key(plan) {
                maps.insert(id.clone(), json!(plan));
            }
            continue;
        }
        // the maps of each variant under its letter; a storey without partitions of its own has only one, called A
        let mut e = json!({ "geo": {}, "scale": {}, "tint": {} });
        let mut air = None;
        for v in ["A", "B"] {
            let Ok(n) = json(&work.join(format!("{id}{v}.json"))) else { continue };
            // maps for another layout than that of the present models are of no use. A model without id has been written again since and may get the same one
            if let Some((f, _)) = n["geo"].as_object().into_iter().flatten().find(|(f, i)| atlas::layout_id(&project.file(f), id).is_some_and(|now| Some(now.as_str()) != i.as_str())) {
                println!("{id}{v}: left out, {f} has changed");
                continue;
            }
            if n["furnished"] == true {
                e["furnished"] = json!(true);
            }
            if n["layout"].is_string() {
                e["layout"] = n["layout"].clone();
            }
            if air.is_none() {
                air = std::fs::read(work.join(format!("{id}{v}.air"))).or_else(|_| std::fs::read(work.join(format!("{id}{v}.probes")))).ok();
                if air.is_some() && n["heights"].is_array() && n["heights"] != json!(house().usual) {
                    heights.insert(id.clone(), n["heights"].clone());
                }
            }
            let single = n["single"] == true;
            let v = if single { "A" } else { v };
            if single {
                e["single"] = json!(true);
            }
            e["scale"][v] = n["scale"].clone();
            e["tint"][v] = n["tint"].clone();
            n["geo"].as_object().into_iter().flatten().for_each(|(f, id)| e["geo"][f] = id.clone());
            for r in ["lm", "low", "high"] {
                if n[r].is_object() {
                    if e[r].is_null() {
                        e[r] = json!({ "size": n[r]["size"] });
                    }
                    e[r][v] = n[r]["files"].clone();
                }
            }
            if n["lm"].is_object() {
                e["lm"]["low"] = n["lm"]["low"].clone();
            }
        }
        if e["scale"] == json!({}) {
            continue;
        }
        maps.insert(id.clone(), e);
        if let Some(b) = air {
            probes.push((id.clone(), b.chunks_exact(4).map(|q| f32::from_le_bytes(q.try_into().unwrap())).collect()));
        }
    }
    let mut man = json!({ "schema": "status-bake/1", "lightmaps": maps });
    // lamps with their present colours; the mean colour of the daylight per storey
    let lamp = bake::main_lamps(&mut project.builder.materials);
    let (mut tint, mut tints) = (vec![], vec![]);
    for (_, p) in &mut probes {
        let mut day = Vec3::ZERO;
        let mut q = Vec::with_capacity(p.len() / PROBE * 15);
        for e in p.chunks_exact(PROBE * 4) {
            q.extend_from_slice(&e[..LAMP * 4]);
            q.extend((0..12).map(|i| (0..3).map(|g| e[(LAMP + 3 * g) * 4 + i] * lamp[g][i / 4]).sum::<f32>()));
            let here = vec3(e[AO * 4], e[AO * 4 + 4], e[AO * 4 + 8]);
            day += here;
            tints.push(here);
        }
        *p = q;
        let mean = day / luminance(day).max(1e-9);
        tint.push(mean.to_array());
        // points without daylight must not darken their neighbours
        let from = tints.len() - p.len() / 60;
        tints[from..].iter_mut().for_each(|t| *t = if luminance(*t) > 1e-7 { *t / luminance(*t) } else { mean });
    }
    if !probes.is_empty() {
        let scale: Vec<f32> = (0..15).map(|c| probes.iter().flat_map(|(_, p)| p.iter().skip(c * 4).step_by(60)).fold(1e-6f32, |a, b| a.max(*b))).collect();
        let mut bytes = Vec::with_capacity(probes.len() * probes[0].1.len());
        for (_, p) in &probes {
            for q in p.chunks_exact(60) {
                for (c, s) in q.chunks_exact(4).zip(&scale) {
                    // c0 rounded up a little rather than to zero: c1 is stored relative to it
                    let b0 = ((c[0].max(0.0) / s).sqrt() * 255.0).round().clamp(0.0, 255.0);
                    let c0 = sq(b0 / 255.0) * s;
                    bytes.push(b0 as u8);
                    bytes.extend(c[1..].iter().map(|v| if c0 > 0.0 { ((v / (c0 * 1.5)).clamp(-1.0, 1.0) * 127.5 + 127.5).round() as u8 } else { 128 }));
                }
            }
        }
        // the readers know both forms, `packed` tells them which one it is
        let packed = args.flag("packed");
        let (file, other) = if packed { ("volume_packed.bin", "volume.bin") } else { ("volume.bin", "volume_packed.bin") };
        if packed {
            let shape = lm_codec::volume::Shape { nx: house().grid.2[0], ny: house().grid.2[1], heights: house().usual.len(), levels: probes.len(), channels: 15 };
            write(&out.join(file), &lm_codec::volume::encode(&shape, &bytes))?;
        } else {
            write(&out.join(file), &bytes)?;
        }
        let _ = std::fs::remove_file(out.join(other));
        write(&out.join("volume_tint.bin"), &tints.iter().flat_map(|t| [t.x, t.y, t.z, 0.0].map(|v| (v * TINT).round().clamp(0.0, 255.0) as u8)).collect::<Vec<_>>())?;
        man["volume"] = json!({ "heightsOf": heights, "file": file, "packed": packed, "tints": "volume_tint.bin", "levels": probes.iter().map(|p| p.0.clone()).collect::<Vec<_>>(), "origin": house().grid.0, "step": house().grid.1, "size": house().grid.2, "heights": house().usual, "scale": scale, "tint": tint });
    }
    write(&out.join("manifest.json"), serde_json::to_string(&man).unwrap().as_bytes())?;
    let v: &Value = &man["lightmaps"];
    println!("{}: {}", out.join("manifest.json").display(), v.as_object().into_iter().flatten().map(|(k, e)| if e.is_string() { k.clone() } else { format!("{k} ({})", e["scale"].as_object().map_or(String::new(), |s| s.keys().cloned().collect::<Vec<_>>().join("+"))) }).collect::<Vec<_>>().join(" "));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{edge, meet, slab, Wall};

    #[test]
    fn stairs_meet() {
        // a wall 2 m wide: 100 lux at the joint seen from below, 50 lux from above, both changing slowly with the height
        let wall = |from: i32, to: i32, light: f32| -> Vec<Wall> {
            let one = |j: i32, i: i32| { let up = (j as f32 + 0.5) * 0.05; Wall { side: (0, true), plane: 3.0, along: i as f32 * 0.05, up, light: light * (1.0 + 0.2 * up), texel: ((j - from) * 40 + i) as usize } };
            (from..to).flat_map(|j| (0..40).map(move |i| one(j, i))).collect()
        };
        let (own, below) = (wall(-1, 20, 0.05), wall(-20, 0, 0.1));
        assert!(edge(&below, -1.0).values().all(|v| (v - 0.1).abs() < 0.002));
        let f = meet(&own, &below);
        assert_eq!(f.len(), 8 * 40);
        for (w, (_, f)) in own.iter().zip(&f) {
            let t = (w.up / slab()).clamp(0.0, 1.0);
            let want = 2f32.powf(1.0 - t * t * (3.0 - 2.0 * t));
            assert!((f / want - 1.0).abs() < 0.03, "{} m: {f} instead of {want}", w.up);
        }
        assert!(meet(&own, &[]).is_empty());
    }
}
