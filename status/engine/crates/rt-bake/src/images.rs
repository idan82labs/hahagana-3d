//! Image files: PNG / WebP / JPEG textures in, PNG and PFM out, Radiance HDR in
use rt_core::math::*;
use rt_core::texture::{Image, Map, TextureLoader};
use std::io::Write;
use std::path::{Path, PathBuf};

pub fn read_rgba8(p: &Path) -> Result<Image, String> {
    let i = image::ImageReader::open(p).map_err(|e| format!("{}: {e}", p.display()))?.with_guessed_format().map_err(|e| e.to_string())?.decode().map_err(|e| format!("{}: {e}", p.display()))?.to_rgba8();
    Ok(Image { w: i.width() as usize, h: i.height() as usize, px: i.pixels().map(|p| p.0).collect() })
}
/// Finds texture sets as `<dir>/<set>/<map>.{png,webp,jpg}` or `<dir>/<set>_<map>.…` in a list of folders. KTX2 files are not decoded.
pub struct Folders(pub Vec<PathBuf>);
impl TextureLoader for Folders {
    fn load(&self, set: &str, map: Map) -> Option<Vec<Image>> {
        for d in &self.0 {
            for ext in ["png", "webp", "jpg"] {
                for p in [d.join(set).join(format!("{}.{ext}", map.file_stem())), d.join(format!("{set}_{}.{ext}", map.file_stem()))] {
                    if p.is_file() {
                        match read_rgba8(&p) {
                            Ok(i) => return Some(vec![i]),
                            Err(e) => eprintln!("texture skipped: {e}"),
                        }
                    }
                }
            }
        }
        None
    }
}
pub fn write_png(p: &Path, w: usize, h: usize, rgb: &[u8]) -> Result<(), String> {
    if let Some(d) = p.parent() {
        std::fs::create_dir_all(d).map_err(|e| format!("{}: {e}", d.display()))?;
    }
    image::save_buffer(p, rgb, w as u32, h as u32, image::ColorType::Rgb8).map_err(|e| format!("{}: {e}", p.display()))
}
/// Portable float map: linear RGB, bottom row first
pub fn write_pfm(p: &Path, w: usize, h: usize, px: &[Vec3]) -> Result<(), String> {
    let mut o = format!("PF\n{w} {h}\n-1.0\n").into_bytes();
    for y in (0..h).rev() {
        for c in &px[y * w..(y + 1) * w] {
            c.to_array().iter().for_each(|v| o.extend(v.to_le_bytes()));
        }
    }
    std::fs::File::create(p).and_then(|mut f| f.write_all(&o)).map_err(|e| format!("{}: {e}", p.display()))
}
/// Radiance RGBE (`.hdr`), new-style run length encoding or flat
pub fn read_hdr(p: &Path) -> Result<(usize, usize, Vec<Vec3>), String> {
    let b = std::fs::read(p).map_err(|e| format!("{}: {e}", p.display()))?;
    let bad = || format!("{}: not a readable Radiance HDR file", p.display());
    let head = b.windows(2).position(|w| w == b"\n\n").ok_or_else(bad)?;
    if !b.starts_with(b"#?") {
        return Err(bad());
    }
    let line = b[head + 2..].iter().position(|&c| c == b'\n').ok_or_else(bad)? + head + 2;
    let res = std::str::from_utf8(&b[head + 2..line]).map_err(|_| bad())?;
    let t: Vec<&str> = res.split_whitespace().collect();
    if t.len() != 4 || t[0] != "-Y" || t[2] != "+X" {
        return Err(bad());
    }
    let (h, w): (usize, usize) = (t[1].parse().map_err(|_| bad())?, t[3].parse().map_err(|_| bad())?);
    if w == 0 || h == 0 || w > 32768 || h > 16384 {
        return Err(bad());
    }
    let mut at = line + 1;
    let mut px = Vec::with_capacity(w * h);
    let mut row = vec![[0u8; 4]; w];
    for _ in 0..h {
        let q = b.get(at..at + 4).ok_or_else(bad)?;
        if q[0] == 2 && q[1] == 2 && ((q[2] as usize) << 8 | q[3] as usize) == w {
            at += 4;
            for c in 0..4 {
                let mut x = 0;
                while x < w {
                    let n = *b.get(at).ok_or_else(bad)? as usize;
                    at += 1;
                    let (n, run) = if n > 128 { (n - 128, true) } else { (n, false) };
                    for i in 0..n {
                        let v = *b.get(at + if run { 0 } else { i }).ok_or_else(bad)?;
                        row.get_mut(x + i).ok_or_else(bad)?[c] = v;
                    }
                    at += if run { 1 } else { n };
                    x += n;
                }
            }
        } else {
            for r in row.iter_mut() {
                *r = b.get(at..at + 4).ok_or_else(bad)?.try_into().unwrap();
                at += 4;
            }
        }
        px.extend(row.iter().map(|r| if r[3] == 0 { Vec3::ZERO } else { vec3(r[0] as f32, r[1] as f32, r[2] as f32) * 2f32.powi(r[3] as i32 - 136) }));
    }
    Ok((w, h, px))
}
