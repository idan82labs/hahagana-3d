//! Lightmap atlas of one storey as written by `pipeline/bake/unwrap.py` (schema status-atlas/1): which surface every texel lies on.
use crate::project::{json, status_dir, strings};
use rt_core::math::*;
use serde_json::Value;
use std::path::{Path, PathBuf};

/// Flat piece of surface: atlas point (s, t) in texels lies at `o + u s + v t`
#[derive(Clone, Copy, Debug)]
pub struct Face {
    pub chart: u32,
    pub o: Vec3,
    pub u: Vec3,
    pub v: Vec3,
    pub n: Vec3,
}
#[derive(Clone, Debug)]
pub struct Chart {
    pub kind: String,
    pub room: String,
    /// x0, y0, x1, y1 in texels, half open
    pub rect: [usize; 4],
    /// the chart belongs to a file that only exists in this layout variant
    pub variant: Option<String>,
}
/// The same line on two surfaces that continue smoothly: end points in texels
#[derive(Clone, Copy, Debug)]
pub struct Seam {
    pub charts: [u32; 2],
    pub a: [Vec2; 2],
    pub b: [Vec2; 2],
}
pub struct AtlasFile {
    pub path: String,
    /// height of the file's zero
    pub at: f32,
    pub nodes: Vec<String>,
    pub variant: Option<String>,
    /// fingerprint of the layout, also written into the GLB (`layout_id`): both must be the same for the maps to fit
    pub id: Option<String>,
}
pub struct Atlas {
    pub level: String,
    pub size: usize,
    pub faces: Vec<Face>,
    pub charts: Vec<Chart>,
    pub seams: Vec<Seam>,
    /// the same for shell and partitions that meet in one plane: only where both exist
    pub joints: Vec<Seam>,
    pub files: Vec<AtlasFile>,
    /// face number + 1 per texel, 0 = unused; row 0 = v 0
    pub face: Vec<u16>,
    /// 4 x 4 sub-cells (bit x + 4 y) that lie on visible surface
    pub cover: Vec<u16>,
    /// rooms that are stairwells although their name does not end in `-stairs`
    pub stairs: Vec<String>,
    /// how far the surface of a texel lies in front of the plane of its face, metres (`bake::settle`); empty = not measured
    pub lift: Vec<f32>,
}

/// Id of the light map layout a GLB was given for this storey: asset.extras.lightmap.id.L04
pub fn layout_id(glb: &Path, level: &str) -> Option<String> {
    use std::io::Read;
    let mut f = std::fs::File::open(glb).ok()?;
    let mut head = [0u8; 20];
    f.read_exact(&mut head).ok()?;
    let mut text = vec![0u8; u32::from_le_bytes(head[12..16].try_into().unwrap()) as usize];
    f.read_exact(&mut text).ok()?;
    serde_json::from_slice::<Value>(&text).ok()?["asset"]["extras"]["lightmap"]["id"][level].as_str().map(Into::into)
}
fn grey16(p: &Path, size: usize) -> Result<Vec<u16>, String> {
    let i = image::open(p).map_err(|e| format!("{}: {e}", p.display()))?.into_luma16();
    if (i.width() as usize, i.height() as usize) != (size, size) {
        return Err(format!("{}: {} x {} instead of {size} x {size}", p.display(), i.width(), i.height()));
    }
    Ok(i.into_raw())
}
impl Atlas {
    /// `dir` holds `<level>.atlas.json`, `.face.png` and `.cover.png`; heights become absolute
    pub fn load(dir: &Path, level: &str) -> Result<Atlas, String> {
        let v = json(&dir.join(format!("{level}.atlas.json")))?;
        let size = v["size"].as_u64().ok_or("atlas: no size")? as usize;
        let ffl = storey(level)?.1;
        let num = |x: &Value| x.as_f64().unwrap_or(0.0) as f32;
        let files: Vec<AtlasFile> = v["files"].as_array().into_iter().flatten().map(|f| AtlasFile { path: f["glb"].as_str().unwrap_or("").into(), at: f["at"].as_f64().map_or(ffl, |v| v as f32), nodes: f["nodes"].as_array().into_iter().flatten().filter_map(|n| n.as_str()).map(Into::into).collect(), variant: f["variant"].as_str().map(Into::into), id: f["id"].as_str().map(Into::into) }).collect();
        let ups: Vec<Vec3> = v["charts"].as_array().into_iter().flatten().map(|c| Vec3::Y * c["file"].as_u64().and_then(|k| files.get(k as usize)).map_or(ffl, |f| f.at)).collect();
        let faces: Vec<Face> = v["faces"]
            .as_array()
            .into_iter()
            .flatten()
            .map(|f| {
                let q = |i: usize| vec3(num(&f[i]), num(&f[i + 1]), num(&f[i + 2]));
                let chart = f[0].as_u64().unwrap_or(0) as u32;
                Face { chart, o: q(1) + ups.get(chart as usize).copied().unwrap_or(Vec3::ZERO), u: q(4), v: q(7), n: q(10).normalize_or(Vec3::Y) }
            })
            .collect();
        let charts: Vec<Chart> = v["charts"]
            .as_array()
            .into_iter()
            .flatten()
            .map(|c| Chart { kind: c["kind"].as_str().unwrap_or("").into(), room: c["room"].as_str().unwrap_or("-").into(), rect: std::array::from_fn(|i| (c["box"][i].as_u64().unwrap_or(0) as usize).min(size)), variant: c["file"].as_u64().and_then(|k| files.get(k as usize)).and_then(|f| f.variant.clone()) })
            .collect();
        let lines = |name: &str| v[name].as_array().into_iter().flatten().map(|s| { let p = |i: usize| vec2(num(&s[i]), num(&s[i + 1])); Seam { charts: [0, 1].map(|i| s[i].as_u64().unwrap_or(0) as u32), a: [p(2), p(4)], b: [p(6), p(8)] } }).collect();
        let (seams, joints) = (lines("seams"), lines("joints"));
        let (face, cover) = (grey16(&dir.join(format!("{level}.face.png")), size)?, grey16(&dir.join(format!("{level}.cover.png")), size)?);
        let bad = face.iter().any(|&f| f as usize > faces.len()) || faces.iter().any(|f| f.chart as usize >= charts.len());
        if bad || !size.is_power_of_two() {
            return Err(format!("{}: numbers do not fit together", dir.display()));
        }
        Ok(Atlas { level: level.into(), size, faces, charts, seams, joints, files, face, cover, stairs: strings(&v["stairs"]), lift: vec![] })
    }
    /// A room that goes on above and below
    pub fn is_stairs(&self, room: &str) -> bool {
        room.ends_with("-stairs") || self.stairs.iter().any(|s| s == room)
    }
    #[inline(always)]
    pub fn face_at(&self, x: usize, y: usize) -> Option<&Face> {
        (self.face[y * self.size + x] as usize).checked_sub(1).map(|f| &self.faces[f])
    }
    /// Which face owns a texel, for `Owner::holds`
    pub fn owner(&self) -> Owner {
        Owner { size: self.size, face: self.face.clone(), faces: self.faces.clone() }
    }
    pub fn lift(&self, x: usize, y: usize) -> f32 {
        self.lift.get(y * self.size + x).copied().unwrap_or(0.0)
    }
    /// Chart of a block of `1 << k` texels (blocks of up to 4 x 4 texels never hold two charts)
    pub fn chart_of_block(&self, x: usize, y: usize, k: u32) -> Option<u32> {
        let n = 1usize << k;
        (0..n * n).find_map(|i| self.face_at((x << k) + i % n, (y << k) + i / n)).map(|f| f.chart)
    }
    /// Covered sub-cells of a block
    pub fn cells(&self, x: usize, y: usize, k: u32) -> u32 {
        let n = 1usize << k;
        (0..n).map(|j| self.cover[((y << k) + j) * self.size + (x << k)..][..n].iter().map(|c| c.count_ones()).sum::<u32>()).sum()
    }
    /// Edge of a block of 2^k texels, metres
    pub fn edge(&self, x: usize, y: usize, k: u32) -> f32 {
        let n = 1usize << k;
        (0..n * n).find_map(|j| self.face_at((x << k) + j % n, (y << k) + j / n)).map_or(0.0, |f| f.u.length() * n as f32)
    }
    /// Point on the visible surface of a block, evenly distributed over its covered sub-cells: position and normal
    pub fn point(&self, x: usize, y: usize, k: u32, cells: u32, u: Vec2) -> (Vec3, Vec3) {
        let n = 1usize << k;
        let f = u.x * cells as f32;
        let mut i = (f as u32).min(cells - 1);
        let jitter = vec2((f - i as f32).clamp(0.0, 0.999), u.y);
        for j in 0..n * n {
            let (tx, ty) = ((x << k) + j % n, (y << k) + j / n);
            let mut m = self.cover[ty * self.size + tx] as u32;
            let c = m.count_ones();
            if i >= c {
                i -= c;
                continue;
            }
            for _ in 0..i {
                m &= m - 1;
            }
            let b = m.trailing_zeros();
            let q = vec2(tx as f32, ty as f32) + (vec2((b & 3) as f32, (b >> 2) as f32) + jitter) * 0.25;
            let f = self.face_at(tx, ty).expect("covered texel without a face");
            return (f.o + f.u * q.x + f.v * q.y + f.n * self.lift(tx, ty), f.n);
        }
        unreachable!("fewer covered cells than announced")
    }
}

/// The faces of an atlas and whose texel is whose
pub struct Owner {
    size: usize,
    face: Vec<u16>,
    faces: Vec<Face>,
}
impl Owner {
    /// Does the texel at `uv` lie on the surface at `p` with the normal `n`? Of a large face only what somebody can see has texels. Its coordinates go on all the same and end up on
    /// those of other surfaces: the lid above the ceiling of a closed room had the light of a sunny office floor, and shone through the joint along the walls.
    /// Narrow faces beside a chart (bevels, the top of a skirting) lawfully use its texels: they lie up to 0.08 m away and may face another way, but not the opposite one
    pub fn holds(&self, uv: Vec2, p: Vec3, n: Vec3) -> bool {
        let t = uv * self.size as f32;
        let at = |v: f32| (v as usize).min(self.size - 1);
        (self.face[at(t.y) * self.size + at(t.x)] as usize).checked_sub(1).is_some_and(|f| {
            let f = &self.faces[f];
            (f.o + f.u * t.x + f.v * t.y).distance_squared(p) < 0.2 * 0.2 && f.n.dot(n) > -0.5
        })
    }
}

/// Index and height of a storey in data/levels.json
pub fn storey(id: &str) -> Result<(usize, f32), String> {
    let v = json(&status_dir().join("data/levels.json"))?;
    let list = v["levels"].as_array().ok_or("data/levels.json: no levels")?;
    list.iter().position(|l| l["id"] == id).map(|i| (i, list[i]["ffl"].as_f64().unwrap_or(0.0) as f32)).ok_or(format!("no level '{id}' in data/levels.json"))
}
pub fn default_dir() -> PathBuf {
    status_dir().join("pipeline/bake/atlas")
}
