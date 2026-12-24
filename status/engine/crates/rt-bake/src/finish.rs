//! `rt-bake finish`: from the raw samples of `rt-bake bake` to the files the app reads: noise filter, seams, filling, two resolutions, 8 bit.
//! `rt-bake pack`: joins the storeys: irradiance volume and manifest.json (format: head of src/render/mat_bake.js).
use crate::args::Args;
use crate::atlas::{self, Atlas};
use crate::bake::{self, Bands, AO, CHANNELS, COVER, DAY, GRID, HEIGHTS, LAMP, SUN};
use crate::lightmap::{self, Filter, Halves};
use crate::project::*;
use rt_core::math::*;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::time::Instant;

/// Channels that are filtered together: they share their edges
const GROUPS: [(usize, usize); 4] = [(0, SUN), (SUN, LAMP), (LAMP, AO), (DAY, CHANNELS)];

fn write(p: &Path, b: &[u8]) -> Result<(), String> {
    std::fs::write(p, b).map_err(|e| format!("{}: {e}", p.display()))
}
/// Largest value that is not a stray sample
fn top(px: &[f32], ok: &[bool]) -> f32 {
    let mut v: Vec<f32> = px.iter().zip(ok).filter(|(_, k)| **k).map(|(v, _)| *v).collect();
    if v.is_empty() {
        return 1e-6;
    }
    let k = ((v.len() as f32 * 0.9998) as usize).min(v.len() - 1);
    let (_, x, _) = v.select_nth_unstable_by(k, f32::total_cmp);
    (*x * 1.02).max(1e-6)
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
    let mut t: Vec<f32> = list.iter().map(|(c, _)| (*c - mean).dot(dir)).collect();
    t.sort_unstable_by(f32::total_cmp);
    let at = |q: f32| mean + dir * t[((t.len() - 1) as f32 * q) as usize];
    let norm = |c: Vec3| { let c = c.max(Vec3::splat(0.02)); (c / luminance(c)).to_array() };
    Tints { ends: [norm(at(0.01)), norm(at(0.99))] }
}

pub fn finish(args: &Args) -> Result<(), String> {
    bake::threads(args)?;
    let level = args.text("level").ok_or("--level L04")?;
    let variant = args.text("variant").unwrap_or("B");
    let size: usize = args.or("size", 1024)?;
    let work = PathBuf::from(args.text("work").ok_or("--work folder of rt-bake bake")?);
    let out = PathBuf::from(args.text("out").ok_or("--out folder for the files")?);
    std::fs::create_dir_all(&out).map_err(|e| format!("{}: {e}", out.display()))?;
    let a = Atlas::load(&args.text("atlas").map_or_else(atlas::default_dir, PathBuf::from), level)?;
    let k = (a.size / size.max(1)).trailing_zeros();
    let bands = Bands { path: work.join(format!("{level}{variant}.{size}.bands")), size };
    if bands.done() < bands.total() {
        return Err(format!("{}: {} of {} bands", bands.path.display(), bands.done(), bands.total()));
    }
    let t = Instant::now();
    let cover = bands.plane(COVER)?;
    let known: Vec<bool> = cover.iter().map(|c| *c > 0.0).collect();
    let id = lightmap::chart_ids(&a, k);
    let with_data: Vec<u32> = id.iter().zip(&known).map(|(i, k)| if *k { *i } else { 0 }).collect();
    let normal: Vec<Vec3> = (0..size * size).map(|i| (0..1usize << (2 * k)).find_map(|q| a.face_at((i % size << k) + (q & ((1 << k) - 1)), (i / size << k) + (q >> k))).map_or(Vec3::ZERO, |f| f.n)).collect();
    let low = a.size >> 2;
    let low = low.min(512);
    let kl = (size / low).trailing_zeros();
    let id_low = lightmap::chart_ids(&a, k + kl);
    let seams = |k: u32| -> Vec<atlas::Seam> { let f = 1.0 / (1 << k) as f32; a.seams.iter().map(|s| atlas::Seam { charts: s.charts, a: s.a.map(|p| p * f), b: s.b.map(|p| p * f) }).collect() };
    let mut texel = [vec![vec![0u8; size * size * 4]; 4], vec![vec![0u8; low * low * 4]; 4]];
    let mut scale = [[1f32; 4]; 4];
    let mut tint = [[1f32; 3]; 2];
    for (from, to) in GROUPS {
        let mut px: Vec<Vec<f32>> = if args.flag("raw") {
            (from..to).map(|c| Ok(bands.plane(c)?.iter().zip(bands.plane(CHANNELS + c)?).map(|(a, b)| 0.5 * (a + b)).collect())).collect::<Result<_, String>>()?
        } else {
            let h = Halves { size, a: (from..to).map(|c| bands.plane(c)).collect::<Result<_, _>>()?, b: (from..to).map(|c| bands.plane(CHANNELS + c)).collect::<Result<_, _>>()? };
            lightmap::denoise(&h, &with_data, &normal, &Filter::default())
        };
        let (mut small, small_known) = lightmap::shrink(&px, &cover, size, kl);
        lightmap::fill(&mut px, &known, &id, size);
        lightmap::fill(&mut small, &small_known, &id_low, low);
        lightmap::stitch(&mut px, &known, &id, &seams(k), size);
        lightmap::stitch(&mut small, &small_known, &id_low, &seams(k + kl), low);
        if from == DAY {
            // the colour of the daylight lies between two extremes (sky seen through the glass, light from the floor): the fourth channel of the lamp map mixes them
            let mix = tints(&px, &cover);
            tint = mix.ends;
            for (r, (map, n)) in [(&px, size), (&small, low)].into_iter().enumerate() {
                let t: Vec<f32> = (0..n * n).map(|i| mix.at(vec3(map[0][i], map[1][i], map[2][i]))).collect();
                lightmap::encode(&t.iter().map(|t| t * t).collect::<Vec<_>>(), 1.0, n, &mut texel[r][3], 3, 1.0);
            }
            continue;
        }
        for (i, (p, q)) in px.iter().zip(&small).enumerate() {
            let c = from + i;
            let (map, ch) = (c / 4, c % 4);
            let s = top(p, &known);
            scale[map][ch] = s;
            lightmap::encode(p, s, size, &mut texel[0][map], ch, 1.0);
            lightmap::encode(q, s, low, &mut texel[1][map], ch, 1.0);
        }
        eprintln!("  channels {from} to {}: {:.1} s", to - 1, t.elapsed().as_secs_f32());
    }
    let mut files = [vec![], vec![]];
    for (r, (res, n)) in [("high", size), ("low", low)].into_iter().enumerate() {
        for (m, px) in texel[r].iter().enumerate() {
            let name = format!("{level}{variant}_{res}_t{m}");
            if args.flag("png") {
                image::save_buffer(out.join(format!("{name}.png")), px, n as u32, n as u32, image::ColorType::Rgba8).map_err(|e| e.to_string())?;
            }
            write(&out.join(format!("{name}.bin")), px)?;
            files[r].push(format!("{name}.bin"));
        }
    }
    let note = json!({ "level": level, "variant": variant, "scale": scale, "tint": tint, "high": { "size": size, "files": files[0] }, "low": { "size": low, "files": files[1] } });
    write(&work.join(format!("{level}{variant}.json")), serde_json::to_string_pretty(&note).unwrap().as_bytes())
}

/// Joins everything found in the work folder
pub fn pack(args: &Args) -> Result<(), String> {
    let work = PathBuf::from(args.text("work").ok_or("--work folder of rt-bake bake")?);
    let out = PathBuf::from(args.text("out").ok_or("--out folder for the files")?);
    let levels = json(&status_dir().join("data/levels.json"))?;
    let list: Vec<(String, String)> = levels["levels"].as_array().ok_or("data/levels.json: no levels")?.iter().map(|l| (l["id"].as_str().unwrap_or("").into(), l["plan"].as_str().unwrap_or("").into())).collect();
    let mut maps = serde_json::Map::new();
    let mut probes: Vec<(String, Vec<f32>)> = vec![];
    for (id, plan) in &list {
        if id != plan {
            if maps.contains_key(plan) {
                maps.insert(id.clone(), json!(plan));
            }
            continue;
        }
        let note = |v: &str| json(&work.join(format!("{id}{v}.json"))).ok();
        let (a, b) = (note("A"), note("B"));
        let Some(first) = a.as_ref().or(b.as_ref()) else { continue };
        let mut e = json!({ "scale": { "A": first["scale"] }, "tint": { "A": first["tint"] }, "low": { "size": first["low"]["size"], "A": first["low"]["files"] }, "high": { "size": first["high"]["size"], "A": first["high"]["files"] } });
        if let (Some(_), Some(b)) = (&a, &b) {
            e["scale"]["B"] = b["scale"].clone();
            e["tint"]["B"] = b["tint"].clone();
            e["low"]["B"] = b["low"]["files"].clone();
            e["high"]["B"] = b["high"]["files"].clone();
        }
        maps.insert(id.clone(), e);
        for v in ["A", "B"] {
            if let Ok(b) = std::fs::read(work.join(format!("{id}{v}.probes"))) {
                probes.push((id.clone(), b.chunks_exact(4).map(|q| f32::from_le_bytes(q.try_into().unwrap())).collect()));
                break;
            }
        }
    }
    let mut man = json!({ "schema": "status-bake/1", "lightmaps": maps });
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
        write(&out.join("volume.bin"), &bytes)?;
        man["volume"] = json!({ "file": "volume.bin", "levels": probes.iter().map(|p| p.0.clone()).collect::<Vec<_>>(), "origin": GRID.0, "step": GRID.1, "size": GRID.2, "heights": HEIGHTS, "scale": scale });
    }
    write(&out.join("manifest.json"), serde_json::to_string(&man).unwrap().as_bytes())?;
    let v: &Value = &man["lightmaps"];
    println!("{}: {} storeys", out.join("manifest.json").display(), v.as_object().map_or(0, |m| m.len()));
    Ok(())
}
