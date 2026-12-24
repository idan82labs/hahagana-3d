//! `scene.json`: which GLBs, instances, materials and what kind of light. All positions are in the building frame B (CONTRACT section 1).
//!
//! ```jsonc
//! { "root": "../..",                        // folder all paths start from, relative to this file; default: the `status` folder
//!   "materials": "data/materials.json",     // default
//!   "textures": ["/path/with/png/sets"],    // <dir>/<set>/{albedo,normal,arh}.{png,webp}; without: average colours
//!   "glbs": ["assets/geo/site.glb", { "path": "assets/geo/bld_L05.glb", "at": [0, 0, 22.1], "rot": 0, "scale": 1, "variant": 0, "office": 0,
//!              "lod": "LOD0", "include": ["L05/*"], "exclude": ["*/ceiling"] }],
//!   "instances": ["data/instances/site_trees.json", { "asset": "assets/furniture/chair_task.glb", "items": [[x, y, z, rot, scale, variant]] }],
//!   "sky": { "type": "clear" } | { "type": "uniform", "color": [1, 1, 1] } | { "type": "hdr", "path": "x.hdr", "rot": 0, "scale": 1 } | { "type": "none" },
//!   "time": 19.3, "lamps": "auto" | "off" | { "office": 1, "street": 0 },
//!   "ground": "asphalt",                    // optional: big plane at z = 0
//!   "camera": { "eye": [x, y, z], "look": [x, y, z], "fov": 50 } }
//! ```
use crate::images::{read_hdr, Folders};
use rt_core::glb::{self, RtTag};
use rt_core::material::{Lamps, MaterialTable};
use rt_core::math::*;
use rt_core::scene::{Instance, Mesh, SceneBuilder};
use rt_core::sky::{solar, Env, EnvOptions, Uniform};
use serde_json::Value;
use std::collections::HashMap;
use std::path::{Path, PathBuf};

/// Folder `status/` of this checkout
pub fn status_dir() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).ancestors().nth(3).unwrap().to_path_buf()
}
/// `*` matches any run of characters
pub fn glob(pattern: &str, s: &str) -> bool {
    match pattern.split_once('*') {
        None => pattern == s,
        Some((head, tail)) => s.strip_prefix(head).is_some_and(|r| tail.is_empty() || (0..=r.len()).any(|i| r.is_char_boundary(i) && glob(tail, &r[i..]))),
    }
}

#[derive(Clone, Debug)]
pub enum SkyDesc {
    Clear,
    Uniform(Vec3),
    Hdr { path: PathBuf, rot: f32, scale: f32 },
    None,
}
#[derive(Clone, Copy, Debug)]
pub struct Shot {
    /// building frame
    pub eye: Vec3,
    pub look: Vec3,
    pub fov: f32,
    pub time: Option<f64>,
}

pub struct Project {
    pub builder: SceneBuilder,
    pub root: PathBuf,
    pub sky: SkyDesc,
    /// local clock time in hours
    pub time: f64,
    /// None = by sun elevation
    pub lamps: Option<Lamps>,
    pub camera: Option<Shot>,
    pub textures: Vec<PathBuf>,
    /// asset file -> meshes added to the builder
    assets: HashMap<(PathBuf, String), Vec<u32>>,
    pub warnings: Vec<String>,
}

fn read(p: &Path) -> Result<String, String> {
    std::fs::read_to_string(p).map_err(|e| format!("{}: {e}", p.display()))
}
fn json(p: &Path) -> Result<Value, String> {
    serde_json::from_str(&read(p)?).map_err(|e| format!("{}: {e}", p.display()))
}
fn nums(v: &Value) -> Vec<f32> {
    v.as_array().map_or(vec![], |a| a.iter().map(|x| x.as_f64().unwrap_or(0.0) as f32).collect())
}
fn v3(v: &Value) -> Option<Vec3> {
    let n = nums(v);
    (n.len() >= 3).then(|| vec3(n[0], n[1], n[2]))
}
fn strings(v: &Value) -> Vec<String> {
    match v {
        Value::String(s) => vec![s.clone()],
        Value::Array(a) => a.iter().filter_map(|x| x.as_str()).map(Into::into).collect(),
        _ => vec![],
    }
}
pub fn parse_lamps(v: &Value) -> Option<Lamps> {
    match v {
        Value::String(s) if s == "off" => Some(Lamps([0.0; 8])),
        Value::String(s) if s == "on" => Some(Lamps::default()),
        Value::Object(o) => {
            let mut l = Lamps::default();
            for (k, x) in o {
                if let (Some(i), Some(x)) = (Lamps::index(k), x.as_f64()) {
                    l.0[i] = x as f32;
                }
            }
            Some(l)
        }
        _ => None,
    }
}

impl Project {
    pub fn new(root: PathBuf, materials: &str) -> Result<Project, String> {
        let table = MaterialTable::from_json(&read(&root.join(materials))?)?;
        Ok(Project { builder: SceneBuilder::new(table), root, sky: SkyDesc::Clear, time: 12.65, lamps: None, camera: None, textures: vec![], assets: HashMap::new(), warnings: vec![] })
    }
    pub fn load(file: &Path) -> Result<Project, String> {
        let v = json(file)?;
        let dir = file.parent().unwrap_or(Path::new("."));
        let root = v["root"].as_str().map_or_else(status_dir, |r| dir.join(r));
        let mut p = Project::new(root, v["materials"].as_str().unwrap_or("data/materials.json"))?;
        p.textures = strings(&v["textures"]).iter().map(|t| p.root.join(t)).collect();
        for g in v["glbs"].as_array().into_iter().flatten() {
            let path = g.as_str().or(g["path"].as_str()).ok_or("glbs: entry without path")?;
            let f = |k: &str, d: f32| g[k].as_f64().map_or(d, |x| x as f32);
            let (inc, exc) = (strings(&g["include"]), strings(&g["exclude"]));
            let lod = g["lod"].as_str().unwrap_or("LOD0").to_string();
            let xf = placement(v3(&g["at"]).unwrap_or(Vec3::ZERO), f("rot", 0.0), f("scale", 1.0));
            p.add_glb(path, &lod, &inc, &exc, &[(xf, f("variant", 0.0) as u8, f("office", 0.0) as u16)])?;
        }
        for i in v["instances"].as_array().into_iter().flatten() {
            match i.as_str() {
                Some(f) => {
                    let q = json(&p.root.join(f))?;
                    p.add_instances(&q)?;
                }
                None => p.add_instances(i)?,
            }
        }
        if let Some(m) = v["ground"].as_str() {
            p.add_ground(m, 0.0, 400.0);
        }
        let s = &v["sky"];
        p.sky = match s["type"].as_str().unwrap_or("clear") {
            "clear" | "atmosphere" => SkyDesc::Clear,
            "uniform" => SkyDesc::Uniform(v3(&s["color"]).unwrap_or(Vec3::ONE)),
            "hdr" => SkyDesc::Hdr { path: p.root.join(s["path"].as_str().ok_or("sky: hdr without path")?), rot: s["rot"].as_f64().unwrap_or(0.0) as f32, scale: s["scale"].as_f64().unwrap_or(1.0) as f32 },
            "none" => SkyDesc::None,
            t => return Err(format!("sky: unknown type '{t}'")),
        };
        p.time = v["time"].as_f64().unwrap_or(p.time);
        p.lamps = parse_lamps(&v["lamps"]);
        p.camera = parse_shot(&v["camera"]);
        Ok(p)
    }
    /// Meshes of a GLB (one per selected node), loaded once per file and LOD
    fn asset(&mut self, path: &str, lod: &str, include: &[String], exclude: &[String]) -> Result<Vec<u32>, String> {
        let file = if Path::new(path).is_absolute() { PathBuf::from(path) } else { self.root.join(path) };
        let key = (file.clone(), format!("{lod}|{include:?}|{exclude:?}"));
        if let Some(m) = self.assets.get(&key) {
            return Ok(m.clone());
        }
        let data = std::fs::read(&file).map_err(|e| format!("{}: {e}", file.display()))?;
        let want = |lod: &str, name: &str, tag: RtTag| {
            tag != RtTag::Proxy && (!name.starts_with("LOD") || name == lod || name.starts_with(&format!("{lod}/"))) && (include.is_empty() || include.iter().any(|g| glob(g, name))) && !exclude.iter().any(|g| glob(g, name))
        };
        let mut nodes = glb::parse(&data, &mut self.builder.materials, |n, t| want(lod, n, t)).map_err(|e| format!("{}: {e}", file.display()))?;
        if nodes.is_empty() && lod != "LOD0" {
            nodes = glb::parse(&data, &mut self.builder.materials, |n, t| want("LOD0", n, t)).map_err(|e| format!("{}: {e}", file.display()))?;
        }
        if nodes.is_empty() {
            self.warnings.push(format!("{path}: no geometry selected"));
        }
        let stem = file.file_stem().and_then(|s| s.to_str()).unwrap_or("").to_string();
        // one mesh per asset file keeps furniture instances cheap; architecture keeps its parts for picking and baking
        let parts = nodes.iter().any(|n| n.name.contains('/'));
        let ids: Vec<u32> = if parts {
            nodes.into_iter().map(|n| self.builder.add_mesh(Mesh { name: n.name, ..n.mesh })).collect()
        } else {
            let mut all = Mesh { name: stem, ..Default::default() };
            nodes.iter().for_each(|n| all.append(&n.mesh, &Affine3A::IDENTITY, 0));
            if all.tris.is_empty() { vec![] } else { vec![self.builder.add_mesh(all)] }
        };
        self.assets.insert(key, ids.clone());
        Ok(ids)
    }
    /// `items`: placement (see `math::placement`), variant, office index
    pub fn add_glb(&mut self, path: &str, lod: &str, include: &[String], exclude: &[String], items: &[(Affine3A, u8, u16)]) -> Result<(), String> {
        let ids = self.asset(path, lod, include, exclude)?;
        for &(xf, variant, office) in items {
            for &mesh in &ids {
                self.builder.push(Instance { mesh, xf, variant, office });
            }
        }
        Ok(())
    }
    /// CONTRACT 3.6
    pub fn add_instances(&mut self, v: &Value) -> Result<(), String> {
        let path = v["asset"].as_str().ok_or("instances: entry without asset")?;
        let items: Vec<_> = v["items"]
            .as_array()
            .into_iter()
            .flatten()
            .map(|i| {
                let n = nums(i);
                let g = |k: usize, d: f32| n.get(k).copied().unwrap_or(d);
                (placement(vec3(g(0, 0.0), g(1, 0.0), g(2, 0.0)), g(3, 0.0), g(4, 1.0)), g(5, 0.0) as u8, 0u16)
            })
            .collect();
        self.add_glb(path, v["lod"].as_str().unwrap_or("LOD0"), &[], &[], &items)
    }
    pub fn add_ground(&mut self, material: &str, z: f32, half: f32) {
        let id = self.builder.materials.resolve(material, None);
        let mut m = Mesh { name: "ground plane".into(), ..Default::default() };
        // small tiles near the origin keep the uv precise
        for (a, b) in [(-half, -half), (0.0, -half), (-half, 0.0), (0.0, 0.0)] {
            let c = |x: f32, y: f32| b_to_world(vec3(a + x, b + y, z));
            m.quad(id, [c(0.0, 0.0), c(half, 0.0), c(half, half), c(0.0, half)]);
        }
        let i = self.builder.add_mesh(m);
        self.builder.add_instance(i, Affine3A::IDENTITY);
    }
    /// Load the textures of all materials in use from `self.textures`
    pub fn load_textures(&mut self) {
        if !self.textures.is_empty() {
            let used = self.builder.used_materials();
            let l = Folders(self.textures.clone());
            self.builder.materials.load_textures(&l, |i| used[i]);
        }
    }
    pub fn sun_elevation(&self) -> f64 {
        solar::sun(self.time, &solar::SITE).elevation
    }
    pub fn env(&self, o: EnvOptions) -> Result<Env, String> {
        Ok(match &self.sky {
            SkyDesc::Clear => Env::at_time(self.time, o),
            SkyDesc::Uniform(c) => Env::new(&Uniform(*c), vec![], o),
            SkyDesc::None => Env::new(&Uniform(Vec3::ZERO), vec![], o),
            SkyDesc::Hdr { path, rot, scale } => {
                let (w, h, px) = read_hdr(path)?;
                Env::from_latlong(w, h, &px, rot.to_radians(), *scale, vec![], o)
            }
        })
    }
    /// Lamp dimmers for the current time (or the fixed ones from the scene file)
    pub fn lamp_state(&self) -> Lamps {
        self.lamps.unwrap_or_else(|| if matches!(self.sky, SkyDesc::Clear) { Lamps::auto(self.sun_elevation() as f32) } else { Lamps::default() })
    }
}
pub fn parse_shot(v: &Value) -> Option<Shot> {
    Some(Shot { eye: v3(&v["eye"])?, look: v3(&v["look"])?, fov: v["fov"].as_f64().unwrap_or(50.0) as f32, time: v["time"].as_f64() })
}
/// Named camera from data/shots.json
pub fn shot(name: &str) -> Result<Shot, String> {
    parse_shot(&json(&status_dir().join("data/shots.json"))?[name]).ok_or(format!("no shot '{name}' in data/shots.json"))
}

#[cfg(test)]
mod tests {
    #[test]
    fn globs() {
        for (p, s, r) in [("L05/*", "L05/walls", true), ("*/ceiling", "L05/ceiling", true), ("*/ceiling", "L05/ceilings", false), ("L0*/w*", "L05/walls", true), ("L05", "L05/walls", false), ("*", "", true)] {
            assert_eq!(super::glob(p, s), r, "{p} {s}");
        }
    }
}
