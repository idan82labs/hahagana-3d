//! `scene.json`: which GLBs, instances, materials and what kind of light. All positions are in the building frame B (CONTRACT section 1).
//!
//! ```jsonc
//! { "root": "../..",                        // folder all paths start from, relative to this file; default: the `status` folder
//!   "materials": "data/materials.json",     // default
//!   "textures": ["/path/with/png/sets"],    // <dir>/<set>/{albedo,normal,arh}.{png,webp}; without: average colours
//!   "glbs": ["assets/geo/site.glb", { "path": "assets/geo/bld_L05.glb", "at": [0, 0, 22.1], "rot": 0, "scale": 1, "variant": 0, "office": 0,
//!              "lod": "LOD0", "include": ["L05/*"], "exclude": ["*/ceiling"] }],
//!   "building": true,                       // the whole house from data/levels.json, or { "levels": ["L00", "L05"], "fittings": false, "interiors": true }
//!   "instances": ["data/instances/site_trees.json", { "asset": "assets/furniture/chair_task.glb", "items": [[x, y, z, rot, scale, variant]] }],
//!                                           // items may also be { "id": "chair_task", "p": [x, y], "z": 0, "rot": 0, "s": 1, "v": 0, "wd": [w, d], "office": 0 }
//!   "sky": { "type": "clear" } | { "type": "uniform", "color": [1, 1, 1] } | { "type": "hdr", "path": "x.hdr", "rot": 0, "scale": 1, "sun": 1 } | { "type": "none" },
//!                                           // hdr: lat-long picture without sun disc (src/render/sky/export.mjs); sun = share of the clear-sky sun to add
//!   "time": 19.3, "lamps": "auto" | "off" | { "office": 1, "street": 0 },
//!   "ground": "asphalt",                    // optional: big plane at z = 0
//!   "camera": { "eye": [x, y, z], "look": [x, y, z], "fov": 50, "pp": [0.5, 0.5], "roll": 0, "size": [16, 9] } }   // as in data/shots.json
//! ```
use crate::house::house;
use crate::images::{read_hdr, Folders};
use rt_core::camera::Camera;
use rt_core::glb::{self, RtTag};
use rt_core::material::{Lamps, MaterialTable};
use rt_core::math::*;
use rt_core::scene::{Instance, Mesh, SceneBuilder};
use rt_core::sky::{solar, Env, EnvOptions, Sun, Uniform};
use serde_json::{json, Value};
use std::collections::HashMap;
use std::f32::consts::PI;
use std::path::{Path, PathBuf};

/// Folder `status/` of this checkout, or a frozen copy of it (STATUS_DIR)
pub fn status_dir() -> PathBuf {
    std::env::var_os("STATUS_DIR").map_or_else(|| Path::new(env!("CARGO_MANIFEST_DIR")).ancestors().nth(3).unwrap().to_path_buf(), PathBuf::from)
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
    /// lat-long picture; `sun`: share of the clear-sky sun at `Project::time` that is added to it
    Hdr { path: PathBuf, rot: f32, scale: f32, sun: f32 },
    None,
}
#[derive(Clone, Copy, Debug)]
pub struct Shot {
    /// building frame
    pub eye: Vec3,
    pub look: Vec3,
    /// vertical, degrees
    pub fov: f32,
    pub time: Option<f64>,
    /// principal point as a fraction of the picture from its top left corner
    pub pp: Vec2,
    /// degrees, clockwise
    pub roll: f32,
    /// proportions of the picture
    pub size: Vec2,
}
impl Shot {
    pub fn new(eye: Vec3, look: Vec3, fov: f32) -> Shot {
        Shot { eye, look, fov, time: None, pp: vec2(0.5, 0.5), roll: 0.0, size: vec2(16.0, 9.0) }
    }
    pub fn camera(&self, w: usize, h: usize) -> Camera {
        Camera::look_at(b_to_world(self.eye), b_to_world(self.look), self.fov, w as u32, h as u32).with_principal_point(self.pp).rolled(self.roll)
    }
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
    /// copies of assets with another width and depth: first mesh, growth of both half extents in 0.1 mm
    stretched: HashMap<(u32, i32, i32), Vec<u32>>,
    /// data/furniture.json
    catalogue: Value,
    /// office -> layout it opens with (data/offices.json)
    layouts: HashMap<String, String>,
    pub warnings: Vec<String>,
    /// keep the lightmap coordinates of the files loaded next; the light baker wants only those of one storey
    pub lightmaps: bool,
    /// folder whose files replace those of the same name in assets/geo (drafts)
    pub geo: Option<PathBuf>,
}

fn read(p: &Path) -> Result<String, String> {
    std::fs::read_to_string(p).map_err(|e| format!("{}: {e}", p.display()))
}
pub(crate) fn json(p: &Path) -> Result<Value, String> {
    serde_json::from_str(&read(p)?).map_err(|e| format!("{}: {e}", p.display()))
}
pub fn nums(v: &Value) -> Vec<f32> {
    v.as_array().map_or(vec![], |a| a.iter().map(|x| x.as_f64().unwrap_or(0.0) as f32).collect())
}
fn v3(v: &Value) -> Option<Vec3> {
    let n = nums(v);
    (n.len() >= 3).then(|| vec3(n[0], n[1], n[2]))
}
pub(crate) fn strings(v: &Value) -> Vec<String> {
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
        let catalogue = json(&root.join("data/furniture.json")).unwrap_or(Value::Null);
        let layouts = json(&root.join("data/offices.json")).ok().and_then(|o| Some(o.as_array()?.iter().filter_map(|o| Some((o["id"].as_str()?.into(), o["layout_default"].as_str()?.into()))).collect())).unwrap_or_default();
        Ok(Project { builder: SceneBuilder::new(table), root, sky: SkyDesc::Clear, time: 12.65, lamps: None, camera: None, textures: vec![], assets: HashMap::new(), stretched: HashMap::new(), catalogue, layouts, warnings: vec![], lightmaps: false, geo: None })
    }
    /// The layout an office opens with
    pub fn layout(&self, office: &str) -> &str {
        self.layouts.get(office).map_or("plan", |l| l)
    }
    /// The layout light map A of a storey belongs to
    pub fn layout_of_level(&self, level: &str) -> &str {
        self.layouts.iter().filter(|(id, _)| id.starts_with(&format!("{level}-"))).map(|(_, l)| l.as_str()).min().unwrap_or("plan")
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
        if v["building"].is_object() || v["building"] == true {
            p.add_building(&v["building"])?;
        }
        for i in v["instances"].as_array().into_iter().flatten() {
            match i.as_str() {
                Some(f) => {
                    let q = json(&p.root.join(f))?;
                    p.add_instances(&q, 0.0)?;
                }
                None => p.add_instances(i, 0.0)?,
            }
        }
        if let Some(m) = v["ground"].as_str() {
            p.add_ground(m, 0.0, 400.0);
        }
        let s = &v["sky"];
        p.sky = match s["type"].as_str().unwrap_or("clear") {
            "clear" | "atmosphere" => SkyDesc::Clear,
            "uniform" => SkyDesc::Uniform(v3(&s["color"]).unwrap_or(Vec3::ONE)),
            "hdr" => SkyDesc::Hdr { path: p.root.join(s["path"].as_str().ok_or("sky: hdr without path")?), rot: s["rot"].as_f64().unwrap_or(0.0) as f32, scale: s["scale"].as_f64().unwrap_or(1.0) as f32, sun: s["sun"].as_f64().unwrap_or(0.0) as f32 },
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
        let file = self.file(path);
        let key = (file.clone(), format!("{lod}|{include:?}|{exclude:?}|{}", self.lightmaps));
        if let Some(m) = self.assets.get(&key) {
            return Ok(m.clone());
        }
        let data = std::fs::read(&file).map_err(|e| format!("{}: {e}", file.display()))?;
        let want = |lod: &str, name: &str, tag: RtTag| glb::wanted(lod, name, tag) && (include.is_empty() || include.iter().any(|g| glob(g, name))) && !exclude.iter().any(|g| glob(g, name));
        let mut nodes = glb::parse(&data, &mut self.builder.materials, |n, t| want(lod, n, t)).map_err(|e| format!("{}: {e}", file.display()))?;
        if nodes.is_empty() && lod != "LOD0" {
            nodes = glb::parse(&data, &mut self.builder.materials, |n, t| want("LOD0", n, t)).map_err(|e| format!("{}: {e}", file.display()))?;
        }
        if nodes.is_empty() && exclude.is_empty() {
            self.warnings.push(format!("{path}: no geometry selected"));
        }
        if !self.lightmaps {
            nodes.iter_mut().for_each(|n| n.mesh.uv1.clear());
        }
        let ids = glb::add_to(&mut self.builder, nodes, file.file_stem().and_then(|s| s.to_str()).unwrap_or(""));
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
    /// CONTRACT 3.6, items as arrays or objects (see the top of this file). `z0`: height of the floor their positions refer to
    /// `v["bare"]`: without furniture, that is everything loose that stands lower than this height
    pub fn add_instances(&mut self, v: &Value, z0: f32) -> Result<(), String> {
        let lod = v["lod"].as_str().unwrap_or("LOD0");
        let bare = v["bare"].as_f64().unwrap_or(f64::MIN) as f32;
        for i in v["items"].as_array().into_iter().flatten() {
            let id = i["id"].as_str().or(v["asset"].as_str()).ok_or("instances: item without id or asset")?;
            // x, y, z, rotation, scale, variant
            let mut q = [0.0, 0.0, 0.0, 0.0, 1.0, 0.0];
            if i.is_array() {
                q.iter_mut().zip(nums(i)).for_each(|(a, b)| *a = b);
            } else {
                q.iter_mut().zip(nums(&i["p"])).for_each(|(a, b)| *a = b);
                for (k, n) in [(2, "z"), (3, "rot"), (4, "s"), (5, "v")] {
                    q[k] = i[n].as_f64().map_or(q[k], |x| x as f32);
                }
            }
            let cat = self.catalogue[id].clone();
            let fixed = ["door", "elevator", "wc_", "partition", "lamp", "chandelier"].iter().any(|w| id.contains(w)) || cat["bbox"][1][2].as_f64().unwrap_or(0.0) < 0.0;
            if q[2] < bare && !fixed && !id.starts_with("assets/geo/") {
                continue;
            }
            let path = if id.contains(['/', '.']) { id.to_string() } else { cat["glb"].as_str().map_or_else(|| format!("assets/furniture/{id}.glb"), Into::into) };
            if !self.exists(&path) {
                continue;
            }
            let mut ids = self.asset(&path, lod, &[], &[])?;
            if let [w, d] = nums(&i["wd"])[..] {
                let s = self.stretch(&ids, vec2(w, d) / q[4], &cat);
                q[4] *= s.1;
                ids = s.0;
            }
            let xf = placement(vec3(q[0], q[1], q[2] + z0), q[3], q[4]);
            for mesh in ids {
                self.builder.push(Instance { mesh, xf, variant: q[5] as u8, office: i["office"].as_u64().unwrap_or(0) as u16 });
            }
        }
        Ok(())
    }
    /// Another width and depth for a piece of furniture, by the rules of src/render/instancer.js: models marked `stretch` keep their legs and edges, the
    /// middle grows; others are scaled as a whole. Returns the meshes and the scale.
    fn stretch(&mut self, ids: &[u32], size: Vec2, cat: &Value) -> (Vec<u32>, f32) {
        let h = ids.iter().map(|&i| self.builder.mesh(i).bounds()).fold(Vec2::ZERO, |a, b| a.max(vec2(b.lo.x.abs().max(b.hi.x.abs()), b.lo.z.abs().max(b.hi.z.abs()))));
        if ids.is_empty() || h.min_element() <= 0.0 {
            return (ids.to_vec(), 1.0);
        }
        let Some(mode) = cat["stretch"].as_str() else {
            let r = size / (h * 2.0);
            return (ids.to_vec(), if (r.x - 1.0).abs() > 0.06 { (r.x * r.y).max(0.4).sqrt() } else { 1.0 });
        };
        let grow = (size * 0.5 - h) * vec2(1.0, (mode == "wd") as u8 as f32);
        let grow = grow.map(|g| if g.abs() < 0.004 { 0.0 } else { g });
        if grow == Vec2::ZERO {
            return (ids.to_vec(), 1.0);
        }
        let key = (ids[0], (grow.x * 1e4).round() as i32, (grow.y * 1e4).round() as i32);
        if let Some(m) = self.stretched.get(&key) {
            return (m.clone(), 1.0);
        }
        let border = cat["border"].as_f64().map_or((0.3 * h.min_element()).min(0.14), |b| b as f32);
        let axis = |x: f32, h: f32, d: f32| {
            let (a, i) = (x.abs(), (h - border).max(0.3 * h));
            x.signum() * if a > i { a + d } else { a * (i + d) / i }
        };
        let new: Vec<u32> = ids
            .iter()
            .map(|&i| {
                let mut m = self.builder.mesh(i).clone();
                for v in &mut m.verts {
                    (v.pos[0], v.pos[2]) = (axis(v.pos[0], h.x, grow.x), axis(v.pos[2], h.y, grow.y));
                }
                self.builder.add_mesh(m)
            })
            .collect();
        self.stretched.insert(key, new.clone());
        (new, 1.0)
    }
    pub fn use_drafts(&mut self, geo: Option<&Path>) -> Result<(), String> {
        self.geo = geo.map(|g| g.canonicalize().map_err(|e| format!("{}: {e}", g.display()))).transpose()?;
        Ok(())
    }
    pub fn file(&self, path: &str) -> PathBuf {
        let draft = self.geo.as_ref().filter(|_| path.starts_with("assets/geo/")).map(|g| g.join(&path["assets/geo/".len()..])).filter(|f| f.is_file());
        draft.unwrap_or_else(|| self.root.join(path))
    }
    /// Is the file there? If not, say so once.
    fn exists(&mut self, path: &str) -> bool {
        let there = self.file(path).is_file();
        let w = format!("{path}: no such file, skipped");
        if !there && !self.warnings.contains(&w) {
            self.warnings.push(w);
        }
        there
    }
    /// Furniture and doors of all offices of a storey in the layout they are first shown with (CONTRACT 3.3, placed as in src/world/interiors.js); that of the ground
    /// floor and the roof is in their instance lists. Returns what has been placed, as text: the same text = the same furniture
    pub fn add_furniture(&mut self, plan: &str, ffl: f32, lod: &str) -> Result<String, String> {
        let file = format!("data/layouts/{plan}.json");
        let mut all = String::new();
        if !self.exists(&file) {
            return Ok(all);
        }
        let layouts = json(&self.root.join(file))?;
        let office = |id: &str| id.strip_prefix(plan).and_then(|r| r.strip_prefix('-')).is_some_and(|r| r.parse::<u32>().is_ok());
        for (id, room) in layouts.as_object().into_iter().flatten().filter(|r| office(r.0)) {
            let l = &room[self.layout(id)];
            if !l.is_object() {
                continue;
            }
            let mut items: Vec<Value> = [&l["items"], &l["extras"]].into_iter().filter_map(|v| v.as_array()).flatten().cloned().collect();
            if !items.iter().any(|i| i["id"].as_str().is_some_and(|i| i.contains("door"))) {
                items.extend(l["doors"].as_array().into_iter().flatten().filter_map(|d| self.door(d, &l["walls"])));
            }
            let list = json!({ "lod": lod, "items": items });
            self.add_instances(&list, ffl)?;
            all += &list.to_string();
        }
        Ok(all)
    }
    /// Door of a layout as a piece from the catalogue: the size that fits best, hinge and side as drawn (doorItems in src/world/lib/fitout.js)
    fn door(&self, d: &Value, walls: &Value) -> Option<Value> {
        let kind = d["kind"].as_str().unwrap_or("single");
        let base = match kind {
            "single" | "wc" => "door_office",
            "glass" | "sliding" => "door_glass",
            "double" => "door_double",
            "shelter" => "door_shelter",
            _ => return None,
        };
        let p = |v: &Value| if let [x, y] = nums(v)[..] { Some(vec2(x, y)) } else { None };
        let c = p(&d["c"])?;
        let wall = walls.as_array().into_iter().flatten().find(|w| w["id"] == d["wall"]);
        let along = wall.and_then(|w| Some(p(&w["b"])? - p(&w["a"])?)).unwrap_or(Vec2::X);
        let mut rot = along.y.atan2(along.x);
        // the leaf opens towards +y of the model
        if p(&d["open_to"]).is_some_and(|o| (o - c).dot(vec2(-rot.sin(), rot.cos())) < 0.0) {
            rot += PI;
        }
        let (w, t) = (d["w"].as_f64().unwrap_or(0.9), wall.and_then(|w| w["t"].as_f64()).unwrap_or(0.1));
        let miss = |s: &Value| (s[2].as_f64().unwrap_or(9.0) - t).abs() * 8.0 + (s[0].as_f64().unwrap_or(9.0) - w).abs();
        let mut id = self.catalogue[base]["sizes"].as_array().into_iter().flatten().min_by(|a, b| miss(a).total_cmp(&miss(b))).and_then(|s| s[3].as_str()).unwrap_or(base).to_string();
        if base != "door_double" && p(&d["hinge"]).is_some_and(|h| (h - c).dot(vec2(rot.cos(), rot.sin())) > 0.0) && self.catalogue[&format!("{id}_r")].is_object() {
            id += "_r";
        }
        Some(json!({ "id": id, "p": d["c"], "rot": rot.to_degrees(), "wd": [w, t] }))
    }
    /// The house as the app assembles it (src/world/building.js): envelope, façade modules, floor shells and fittings. `v`: `true` or
    /// `{ "levels": [ids], "fittings": bool, "interiors": bool }`, interiors = partitions and furniture. Files that do not exist yet are reported and skipped.
    pub fn add_building(&mut self, v: &Value) -> Result<(), String> {
        let levels = json(&self.root.join("data/levels.json"))?;
        let list = levels["levels"].as_array().ok_or("data/levels.json: no levels")?;
        let only = strings(&v["levels"]);
        let fittings = v["fittings"].as_bool().unwrap_or(true);
        if self.file("assets/geo/bld_exterior.glb").is_file() {
            self.add_storey("assets/geo/bld_exterior.glb", 0.0)?;
        }
        for (i, l) in list.iter().enumerate() {
            let (id, plan, ffl) = (l["id"].as_str().unwrap_or(""), l["plan"].as_str().unwrap_or(""), l["ffl"].as_f64().unwrap_or(0.0) as f32);
            if !only.is_empty() && !only.iter().any(|o| o == id) {
                continue;
            }
            if let Some(f) = &house().storeys[i].facade {
                self.add_storey(&format!("assets/geo/bld_facade_{f}.glb"), ffl)?;
            }
            self.add_storey(&format!("assets/geo/bld_{plan}.glb"), ffl)?;
            if v["interiors"].as_bool() == Some(true) {
                if self.file(&format!("assets/geo/fitout_{plan}.glb")).is_file() {
                    let other: Vec<(&String, &String)> = self.layouts.iter().filter(|(id, l)| id.starts_with(&format!("{plan}-")) && *l != "plan").collect();
                    let (yes, no): (Vec<String>, Vec<String>) = (other.iter().flat_map(|(id, l)| [format!("{id}/{l}"), format!("{id}/{l}/*")]).chain(["*/plan".into(), "*/plan/*".into()]).collect(), other.iter().flat_map(|(id, _)| [format!("{id}/plan"), format!("{id}/plan/*")]).collect());
                    self.add_storey_parts(&format!("assets/geo/fitout_{plan}.glb"), ffl, &yes, &no)?;
                }
                self.add_furniture(plan, ffl, "LOD0")?;
            }
            let file = format!("data/instances/bld_{id}.json");
            if fittings && self.exists(&file) {
                let q = json(&self.root.join(file))?;
                let low = q["items"].as_array().into_iter().flatten().map(|i| i["z"].as_f64().unwrap_or(0.0) as f32).fold(f32::MAX, f32::min);
                self.add_instances(&q, if ffl > 3.0 && low > 0.7 * ffl && !house().from_floor(ffl) { 0.0 } else { ffl })?;
            }
        }
        if fittings && self.exists("data/instances/bld_exterior.json") {
            let q = json(&self.root.join("data/instances/bld_exterior.json"))?;
            self.add_instances(&q, 0.0)?;
        }
        Ok(())
    }
    /// Geometry of one floor; files whose parts end above the floor's height are absolute already
    pub fn add_storey(&mut self, path: &str, ffl: f32) -> Result<(), String> {
        self.add_storey_parts(path, ffl, &[], &[])
    }
    pub fn add_storey_parts(&mut self, path: &str, ffl: f32, include: &[String], exclude: &[String]) -> Result<(), String> {
        if !self.exists(path) {
            return Ok(());
        }
        let ids = self.asset(path, "LOD0", include, exclude)?;
        let top = ids.iter().map(|&i| self.builder.mesh(i).bounds().hi.y).fold(f32::MIN, f32::max);
        let xf = placement(vec3(0.0, 0.0, if ffl > 3.0 && top > ffl && !house().from_floor(ffl) { 0.0 } else { ffl }), 0.0, 1.0);
        for mesh in ids {
            self.builder.add_instance(mesh, xf);
        }
        Ok(())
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
        solar::sun(self.time, solar::site()).elevation
    }
    pub fn env(&self, o: EnvOptions) -> Result<Env, String> {
        Ok(match &self.sky {
            SkyDesc::Clear => Env::at_time(self.time, o),
            SkyDesc::Uniform(c) => Env::new(&Uniform(*c), vec![], o),
            SkyDesc::None => Env::new(&Uniform(Vec3::ZERO), vec![], o),
            SkyDesc::Hdr { path, rot, scale, sun } => {
                let (w, h, px) = read_hdr(path)?;
                let mut suns = if *sun > 0.0 { Env::at_time(self.time, EnvOptions { height: 16, ..o }).suns } else { vec![] };
                suns.iter_mut().for_each(|s| *s = Sun::new(s.dir, s.illuminance * *sun));
                Env::from_latlong(w, h, &px, rot.to_radians(), *scale, suns, o)
            }
        })
    }
    /// Lamp dimmers for the current time (or the fixed ones from the scene file)
    pub fn lamp_state(&self) -> Lamps {
        self.lamps.unwrap_or_else(|| if matches!(self.sky, SkyDesc::Clear) { Lamps::auto(self.sun_elevation() as f32) } else { Lamps::default() })
    }
}
pub fn parse_shot(v: &Value) -> Option<Shot> {
    let mut s = Shot::new(v3(&v["eye"])?, v3(&v["look"])?, v["fov"].as_f64().unwrap_or(50.0) as f32);
    s.time = v["time"].as_f64();
    s.roll = v["roll"].as_f64().unwrap_or(0.0) as f32;
    if let [x, y] = nums(&v["pp"])[..] {
        s.pp = vec2(x, y);
    }
    if let [w, h] = nums(&v["size"])[..] {
        s.size = vec2(w, h);
    }
    Some(s)
}
/// Named camera from data/shots.json
pub fn shot(name: &str) -> Result<Shot, String> {
    parse_shot(&json(&status_dir().join("data/shots.json"))?[name]).ok_or(format!("no shot '{name}' in data/shots.json"))
}

#[cfg(test)]
mod tests {
    use super::*;
    /// as src/render/instancer.js and uber_vertex.glsl.js: the outer 12 cm keep their shape, the middle grows
    #[test]
    fn furniture_is_stretched_like_in_the_app() {
        let mut p = Project { builder: SceneBuilder::default(), root: PathBuf::new(), sky: SkyDesc::None, time: 12.0, lamps: None, camera: None, textures: vec![], assets: HashMap::new(), stretched: HashMap::new(), layouts: HashMap::new(), catalogue: Value::Null, warnings: vec![], lightmaps: false, geo: None };
        let mut m = Mesh::default();
        m.quad(0, [vec3(-0.8, 0.0, 0.4), vec3(0.75, 0.0, 0.34), vec3(0.8, 0.0, -0.4), vec3(-0.34, 0.0, -0.1)]);
        let id = p.builder.add_mesh(m);
        let x = |p: &Project, i: u32| p.builder.mesh(i).verts.iter().map(|v| (v.pos[0], v.pos[2])).collect::<Vec<_>>();
        let near = |a: &[(f32, f32)], b: &[(f32, f32)]| assert!(a.iter().zip(b).all(|(a, b)| (a.0 - b.0).abs() < 1e-5 && (a.1 - b.1).abs() < 1e-5), "{a:?} {b:?}");
        // 1.6 x 0.8 -> 2.0 x 1.0
        let (ids, s) = p.stretch(&[id], vec2(2.0, 1.0), &serde_json::json!({ "stretch": "wd", "border": 0.12 }));
        assert_eq!(s, 1.0);
        near(&x(&p, ids[0]), &[(-1.0, 0.5), (0.95, 0.44), (1.0, -0.5), (-0.34 * 0.88 / 0.68, -0.1 * 0.38 / 0.28)]);
        // width only; the same request returns the same mesh
        let (w, _) = p.stretch(&[id], vec2(2.0, 1.0), &serde_json::json!({ "stretch": "w", "border": 0.12 }));
        near(&x(&p, w[0]), &[(-1.0, 0.4), (0.95, 0.34), (1.0, -0.4), (-0.34 * 0.88 / 0.68, -0.1)]);
        assert_eq!(p.stretch(&[id], vec2(2.0, 1.0), &serde_json::json!({ "stretch": "w", "border": 0.12 })).0, w);
        // not made for stretching: scaled as a whole
        let (same, s) = p.stretch(&[id], vec2(2.0, 1.0), &Value::Null);
        assert_eq!(same, [id]);
        assert!((s - 1.25).abs() < 1e-5);
    }
    #[test]
    fn globs() {
        for (p, s, r) in [("L05/*", "L05/walls", true), ("*/ceiling", "L05/ceiling", true), ("*/ceiling", "L05/ceilings", false), ("L0*/w*", "L05/walls", true), ("L05", "L05/walls", false), ("*", "", true)] {
            assert_eq!(super::glob(p, s), r, "{p} {s}");
        }
    }
}
