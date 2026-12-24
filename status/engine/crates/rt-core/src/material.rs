//! Material table: `data/materials.json` (CONTRACT 3.5) -> `Material`, addressed by name (= glTF material name).
use crate::glass::Glass;
use crate::math::*;
use crate::texture::{TextureLoader, TextureSet};
use serde_json::Value;
use std::collections::HashMap;

pub const CHANNELS: [&str; 8] = ["office", "common", "facade", "sign", "street", "retail", "screen", "vehicle"];

/// Dimmer (0..1) of every lamp channel, same order as `LAMP_CHANNEL` in src/render/globals.js
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Lamps(pub [f32; 8]);
impl Default for Lamps {
    fn default() -> Self {
        Lamps([1.0; 8])
    }
}
impl Lamps {
    pub fn index(name: &str) -> Option<usize> {
        CHANNELS.iter().position(|c| *c == name)
    }
    /// What is switched on for a given sun elevation (degrees): interior and shop lighting always, exterior lighting from dusk to dawn
    pub fn auto(sun_elevation: f32) -> Lamps {
        let night = 1.0 - smoothstep(1.0, 4.0, sun_elevation);
        let mut l = [1.0; 8];
        for c in [2, 3, 4, 7] {
            l[c] = night;
        }
        Lamps(l)
    }
}

pub mod flag {
    pub const TWO_SIDED: u32 = 1;
    pub const FOLIAGE: u32 = 2;
    pub const TRIPLANAR: u32 = 4;
    pub const STOCHASTIC: u32 = 8;
    pub const WET: u32 = 16;
    /// colour comes from the instance variant
    pub const CAR_PAINT: u32 = 32;
    /// directional pattern: never turned by the hex tiling
    pub const GRAIN: u32 = 64;
}

#[derive(Clone, Debug)]
pub struct Material {
    pub name: String,
    /// linear tint; multiplies the texture
    pub color: Vec3,
    /// linear mean albedo including the tint, used when no texture is loaded
    pub avg: Vec3,
    pub rough: f32,
    pub rough_tex: f32,
    pub metal: f32,
    pub spec: f32,
    pub normal: f32,
    pub coat: f32,
    pub coat_rough: f32,
    pub sheen: f32,
    /// emitted radiance at 100 %, kilonits
    pub emit: Vec3,
    /// how much a lamp gathers its light around its normal: the intensity follows cos^beam of the angle, 1 = shines evenly to all sides. The flux stays the same
    pub beam: f32,
    pub channel: u8,
    pub flags: u32,
    pub alpha_test: f32,
    pub translucency: f32,
    pub glass: Option<Glass>,
    /// texture set or atlas id
    pub set: Option<String>,
    /// metres per repeat; 0 = uv is already 0..1 (atlas)
    pub tile: f32,
    /// only used with `Scene::look`: strength of large stains in colour and roughness, share of the rain that stays on the surface
    pub macro_color: f32,
    pub macro_rough: f32,
    pub puddle: f32,
    /// index into `MaterialTable::sets`
    pub tex: Option<u32>,
}
impl Material {
    pub fn plain(name: &str, color: Vec3, rough: f32) -> Material {
        Material { name: name.into(), color, avg: color, rough, rough_tex: 1.0, metal: 0.0, spec: 0.5, normal: 1.0, coat: 0.0, coat_rough: 0.05, sheen: 0.0, emit: Vec3::ZERO, beam: 1.0, channel: 1, flags: 0, alpha_test: 0.0, translucency: 0.0, glass: Glass::from_id(name), set: None, tile: 1.0, macro_color: 0.16, macro_rough: 0.16, puddle: 0.3, tex: None }
    }
    pub fn emitter(name: &str, radiance: Vec3) -> Material {
        Material { emit: radiance, ..Material::plain(name, Vec3::ZERO, 1.0) }
    }
    pub fn is_emissive(&self) -> bool {
        self.emit != Vec3::ZERO
    }
    fn parse(name: &str, d: &Value) -> Material {
        let f = |k: &str, x: f32| d[k].as_f64().map_or(x, |v| v as f32);
        let hex = |v: &Value| v.as_str().and_then(hex_to_linear);
        let color = hex(&d["color"]).unwrap_or(Vec3::splat(0.5));
        let atlas = d["atlas"].as_str();
        let set = atlas.or(d["set"].as_str());
        let mut m = Material {
            avg: match d["avg"].as_array() {
                Some(a) if a.len() >= 3 && set.is_some() => vec3(a[0].as_f64().unwrap_or(0.5) as f32, a[1].as_f64().unwrap_or(0.5) as f32, a[2].as_f64().unwrap_or(0.5) as f32),
                _ => color,
            },
            rough: f("rough", 0.7),
            rough_tex: f("roughTex", 1.0),
            metal: f("metal", 0.0),
            spec: f("spec", 0.5),
            normal: f("normal", 1.0),
            coat: f("coat", 0.0),
            coat_rough: f("coatRough", 0.05),
            sheen: f("sheen", 0.0),
            translucency: f("translucency", 0.0),
            alpha_test: f("alphaTest", 0.0),
            tile: if atlas.is_some() { 0.0 } else { f("tile", 1.0) },
            set: set.map(Into::into),
            ..Material::plain(name, color, 0.7)
        };
        for k in d["flags"].as_array().into_iter().flatten().filter_map(|v| v.as_str()) {
            m.flags |= match k {
                "two_sided" => flag::TWO_SIDED,
                "foliage" => flag::FOLIAGE | flag::TWO_SIDED,
                "triplanar" => flag::TRIPLANAR,
                "stochastic" => flag::STOCHASTIC,
                "wet" => flag::WET,
                _ => 0,
            };
        }
        // the rest as in materials.js
        let key = format!("{name} {}", d["set"].as_str().unwrap_or(""));
        let has = |s: &str, words: &str| words.split('|').any(|w| s.contains(w));
        if d["grain"].as_bool().unwrap_or_else(|| has(&key, "wood|oak|walnut|ipe|slat|veneer|brushed|steel|corrugated|deck")) {
            m.flags |= flag::GRAIN;
        }
        if has(&key, "asphalt|paver|road_paint|curb|granite_steps|deck_porcelain|roof_membrane|roof_bitumen|roof_sheet|soil|gravel") {
            m.flags |= flag::WET;
        }
        m.macro_color = f("macro", if d["emit"].is_object() {
            0.0
        } else if m.flags & flag::STOCHASTIC != 0 {
            0.55
        } else if has(name, "laminate|plastic|glass|chrome|mirror|paint_|panel|alu_|metal_|ceramic|screen|sign|led|lamp|car_|leather") {
            0.05
        } else if d["rough"].as_f64().unwrap_or(0.7) > 0.7 {
            0.35
        } else if m.flags & flag::GRAIN != 0 {
            0.22
        } else {
            0.16
        });
        m.macro_rough = f("macroRough", m.macro_color);
        m.puddle = f("puddle", if has(&key, "asphalt|road_paint|soil|gravel") { 1.0 } else { 0.3 });
        if m.flags & flag::FOLIAGE != 0 && d.get("translucency").is_none() {
            m.translucency = 0.35;
        }
        if d["slot"].as_str() == Some("paint") || name == "car_paint" {
            m.flags |= flag::CAR_PAINT;
        }
        if let Some(e) = d["emit"].as_object() {
            // same product as materials.js: linear colour x kilonits
            let c = e.get("color").and_then(hex).unwrap_or(Vec3::ONE);
            m.emit = c * e.get("knits").and_then(|v| v.as_f64()).unwrap_or(0.0) as f32;
            // full angle at which half of the intensity is left, degrees
            if let Some(a) = e.get("beam").and_then(|v| v.as_f64()).filter(|a| (1.0..120.0).contains(a)) {
                m.beam = beam_of(a);
            }
            m.channel = e.get("channel").and_then(|v| v.as_str()).and_then(Lamps::index).unwrap_or(1) as u8;
        }
        m
    }
}

/// `Material::beam` for the full angle (degrees) at which half of the intensity is left
pub fn beam_of(degrees: f64) -> f32 {
    (0.5f64.ln() / (degrees / 2.0).to_radians().cos().ln()) as f32
}

/// Radiance of a lamp with `beam` at the cosine `c` of the angle to its normal, compared with one that shines evenly and has the same flux
#[inline]
pub fn beam_gain(beam: f32, c: f32) -> f32 {
    if beam == 1.0 { 1.0 } else { 0.5 * (beam + 1.0) * c.max(0.0).powf(beam - 1.0) }
}

/// Body colours of `car_paint` by instance variant: (colour, metalness); same values as uber_surface.glsl.js
pub const CAR_PAINT: [(Vec3, f32); 8] = [
    (Vec3::new(0.80, 0.81, 0.80), 0.0),
    (Vec3::new(0.0055, 0.006, 0.007), 0.0),
    (Vec3::new(0.055, 0.062, 0.07), 0.55),
    (Vec3::new(0.42, 0.44, 0.46), 0.55),
    (Vec3::new(0.013, 0.042, 0.12), 0.55),
    (Vec3::new(0.26, 0.012, 0.014), 0.0),
    (Vec3::new(0.46, 0.40, 0.31), 0.55),
    (Vec3::new(0.012, 0.05, 0.032), 0.55),
];

#[derive(Clone, Default)]
pub struct MaterialTable {
    pub list: Vec<Material>,
    index: HashMap<String, u16>,
    pub sets: Vec<TextureSet>,
    /// names that were asked for but are not defined
    pub missing: Vec<String>,
}
impl MaterialTable {
    /// Parse the text of `materials.json`
    pub fn from_json(text: &str) -> Result<MaterialTable, String> {
        let v: Value = serde_json::from_str(text).map_err(|e| format!("materials: {e}"))?;
        let mut t = MaterialTable::default();
        for (k, d) in v.as_object().ok_or("materials: not an object")? {
            if !k.starts_with('_') && d.is_object() {
                t.add(Material::parse(k, d));
            }
        }
        Ok(t)
    }
    /// Adds or replaces
    pub fn add(&mut self, m: Material) -> u16 {
        if let Some(&i) = self.index.get(&m.name) {
            self.list[i as usize] = m;
            return i;
        }
        let i = self.list.len() as u16;
        self.index.insert(m.name.clone(), i);
        self.list.push(m);
        i
    }
    pub fn get(&self, name: &str) -> Option<u16> {
        self.index.get(name).copied()
    }
    /// Index of a material; unknown names get a neutral stand-in with `fallback` as colour and are reported in `missing`
    pub fn resolve(&mut self, name: &str, fallback: Option<Vec3>) -> u16 {
        if let Some(i) = self.get(name) {
            return i;
        }
        // Blender appends .001 to duplicates
        if let Some((stem, n)) = name.rsplit_once('.') {
            if n.len() == 3 && n.bytes().all(|b| b.is_ascii_digit()) {
                if let Some(i) = self.get(stem) {
                    return i;
                }
            }
        }
        if Glass::from_id(name).is_none() {
            self.missing.push(name.into());
        }
        self.add(Material::plain(name, fallback.unwrap_or(Vec3::splat(0.48)), 0.7))
    }
    /// Load the texture sets of all materials for which `used` is true
    pub fn load_textures(&mut self, loader: &dyn TextureLoader, used: impl Fn(usize) -> bool) {
        let mut by_name: HashMap<String, Option<u32>> = HashMap::new();
        for i in 0..self.list.len() {
            let Some(set) = self.list[i].set.clone().filter(|_| used(i)) else { continue };
            let sets = &mut self.sets;
            self.list[i].tex = *by_name.entry(set).or_insert_with_key(|k| {
                let s = TextureSet::load(k, loader);
                (!s.is_empty()).then(|| {
                    sets.push(s);
                    sets.len() as u32 - 1
                })
            });
        }
    }
}
