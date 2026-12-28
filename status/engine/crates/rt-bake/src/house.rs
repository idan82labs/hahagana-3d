//! What is different from house to house. Storeys: `data/levels.json` (`role`, `facade`, `slab`; files without roles are read as before: first storey = ground floor, last = roof).
//! The rest: `bake.json` in the project folder (STATUS_DIR), written by pipeline/bake/light.py. Every key is optional, what is missing is as in STATUS:
//!
//! ```jsonc
//! { "grid": {"origin": [-0.5, -0.5], "step": 1, "size": [78, 41]},      // points of the light volume over the plan
//!   "heights": {"*": [0.4, 1.5, 2.6], "L00": [0.4, 2.9, 5.4]},          // their heights above the floor, evenly spaced; * = every other storey
//!   "place": {"lat": 32.7682, "lon": 35.0507, "tz": 3, "date": [2026, 4, 21], "bearing": 152.3},
//!   "keys": [6.6667, 8, 10, 12.6667, 15, 17, 18.6667],                  // local times of the sun keys
//!   "site": ["ground", "plaza"],                                        // assets/geo/site_<name>.glb around the house
//!   "front": ["plaza_trees"],                                           // data/instances/<name>.json: what stands in front of the two lower storeys
//!   "land": -6 }                                                        // height of the plain beyond the site
//! ```
use crate::project::{json, nums, status_dir, strings};
use rt_core::sky::solar::{self, Site};
use serde_json::Value;
use std::sync::OnceLock;

/// Heights of the probes above the finished floor, evenly spaced
const HEIGHTS: [f32; 3] = [0.4, 1.5, 2.6];
/// The ground floor of STATUS is 6 m high: ducts, beams and pendants hang above what would do for an office
const TALL: [f32; 3] = [0.4, 2.9, 5.4];
/// local times of the sun keys, as in src/render/sky.js
const SUN_KEYS: [f64; 7] = [6.0 + 40.0 / 60.0, 8.0, 10.0, 12.0 + 40.0 / 60.0, 15.0, 17.0, 18.0 + 40.0 / 60.0];

#[derive(Clone, Debug)]
pub struct Storey {
    pub id: String,
    /// storey whose plan and models this one uses
    pub plan: String,
    pub ffl: f32,
    pub role: String,
    /// the role is written in the file, not guessed from the position
    told: bool,
    /// name of the façade: assets/geo/bld_facade_<name>.glb
    pub facade: Option<String>,
}
pub struct House {
    pub storeys: Vec<Storey>,
    /// thickness of the slabs
    pub slab: f64,
    /// B coordinates of the first probe, spacing, number along x and y: covers the whole building
    pub grid: ([f32; 2], f32, [usize; 2]),
    pub keys: [f64; 7],
    /// heights of the probes on most storeys
    pub usual: [f32; 3],
    special: Vec<(String, [f32; 3])>,
    pub site: Vec<String>,
    pub front: Vec<String>,
    pub land: f32,
    /// what differs from STATUS, for the key of raw samples: other settings need other samples
    pub mark: String,
}
fn three(v: &Value) -> Option<[f32; 3]> {
    nums(v).try_into().ok()
}
impl House {
    fn new(levels: &Value, own: &Value) -> House {
        let list = levels["levels"].as_array().cloned().unwrap_or_default();
        let storeys = list.iter().enumerate().map(|(i, l)| {
            let s = |k: &str| l[k].as_str().map(String::from);
            let (first, last) = (i == 0, i + 1 == list.len());
            let role = s("role").unwrap_or_else(|| if first { "ground" } else if last { "roof" } else { "office" }.into());
            // without a name the front of the first floor is one of its own and all others are alike
            let facade = if l["facade"].is_null() && l.get("facade").is_none() { (!first && !last).then(|| if i == 1 { "L01" } else { "typ" }.into()) } else { s("facade") };
            Storey { id: s("id").unwrap_or_default(), plan: s("plan").or(s("id")).unwrap_or_default(), ffl: l["ffl"].as_f64().unwrap_or(0.0) as f32, told: l["role"].is_string(), role, facade }
        }).collect();
        let g = &own["grid"];
        let grid = match (nums(&g["origin"])[..].try_into(), nums(&g["size"])[..].try_into()) {
            (Ok(o), Ok(n)) => { let n: [f32; 2] = n; (o, g["step"].as_f64().unwrap_or(1.0) as f32, n.map(|v| v as usize)) }
            _ => ([-0.5, -0.5], 1.0, [78, 41]),
        };
        let special = own["heights"].as_object().map_or(vec![("L00".into(), TALL)], |o| o.iter().filter(|(k, _)| *k != "*").filter_map(|(k, v)| Some((k.clone(), three(v)?))).collect());
        let list = |k: &str, d: &[&str]| if own[k].is_array() { strings(&own[k]) } else { d.iter().map(|s| s.to_string()).collect() };
        let keys: Vec<f64> = own["keys"].as_array().into_iter().flatten().filter_map(|v| v.as_f64()).collect();
        let mark = ["grid", "place", "keys", "land"].iter().filter(|k| !own[**k].is_null()).map(|k| format!(", {k} {}", own[*k])).collect::<String>().replace(['"', '\n'], "");
        House {
            storeys,
            slab: levels["slab"].as_f64().unwrap_or(0.35),
            grid,
            keys: keys.try_into().unwrap_or(SUN_KEYS),
            usual: three(&own["heights"]["*"]).unwrap_or(HEIGHTS),
            special,
            site: list("site", &["ground", "plaza", "near_civic", "near_yard", "mid"]),
            front: list("front", &["plaza_trees", "plaza_furniture"]),
            land: own["land"].as_f64().unwrap_or(-6.0) as f32,
            mark,
        }
    }
    pub fn heights(&self, level: &str) -> [f32; 3] {
        self.special.iter().find(|s| s.0 == level).map_or(self.usual, |s| s.1)
    }
    /// An hour of the day of STATUS → the hour at the same part of the day here: samples through a day are written for that one. Before the first and after the last sun key as far from them as there
    pub fn hour(&self, h: f64) -> f64 {
        let (a, b, c, d) = (SUN_KEYS[0], SUN_KEYS[6], self.keys[0], self.keys[6]);
        if self.keys == SUN_KEYS { h } else if h > b { d + h - b } else if h < a { c + h - a } else { c + (h - a) / (b - a) * (d - c) }
    }
    pub fn role(&self, level: &str) -> &str {
        self.storeys.iter().find(|s| s.id == level).map_or("", |s| &s.role)
    }
    /// Models and lists of a storey start at its floor, only those of the roof are placed at their real height (CONTRACT section 4). Told by the role; files without roles leave it to
    /// the heights that occur (false here)
    pub fn from_floor(&self, ffl: f32) -> bool {
        self.storeys.iter().any(|s| s.told && s.role != "roof" && s.ffl == ffl)
    }
}
/// The house of this run. The first call reads its files and sets the place for the sun
pub fn house() -> &'static House {
    static HOUSE: OnceLock<House> = OnceLock::new();
    HOUSE.get_or_init(|| {
        let own = json(&status_dir().join("bake.json")).unwrap_or(Value::Null);
        let p = &own["place"];
        if p.is_object() {
            let (s, f) = (solar::SITE, |k: &str, d: f64| p[k].as_f64().unwrap_or(d));
            let date = match nums(&p["date"])[..] { [y, m, d] => (y as i32, m as u32, d as u32), _ => s.date };
            solar::set_site(Site { lat: f("lat", s.lat), lon: f("lon", s.lon), tz: f("tz", s.tz), date, bearing_x: f("bearing", s.bearing_x) });
        }
        House::new(&json(&status_dir().join("data/levels.json")).unwrap_or(Value::Null), &own)
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn without_settings_everything_is_as_in_status() {
        let l = |id: &str, plan: &str, ffl: f64| json!({ "id": id, "plan": plan, "ffl": ffl });
        let old = json!({ "slab": 0.35, "levels": [l("L00", "L00", 0.0), l("L01", "L01", 6.9), l("L02", "L02", 10.7), l("L07", "L06", 29.7), l("L11", "L11", 44.9)] });
        let h = House::new(&old, &Value::Null);
        assert_eq!(h.storeys.iter().map(|s| s.facade.as_deref().unwrap_or("-")).collect::<Vec<_>>(), ["-", "L01", "typ", "typ", "-"]);
        assert_eq!(h.storeys.iter().map(|s| &s.role[..]).collect::<Vec<_>>(), ["ground", "office", "office", "office", "roof"]);
        assert_eq!((h.heights("L00"), h.heights("L04"), h.grid, h.keys, h.mark.as_str()), (TALL, HEIGHTS, ([-0.5, -0.5], 1.0, [78, 41]), SUN_KEYS, ""));
        assert!(!h.from_floor(6.9));
        assert_eq!([7.0, 12.65, 18.3, 21.0].map(|t| h.hour(t)), [7.0, 12.65, 18.3, 21.0]);
        // the lids of the stairwells (bake.rs) lie where they always did
        assert_eq!(((h.slab + 0.02) as f32, (h.slab - 0.01) as f32), (0.37, 0.34));
    }
    #[test]
    fn another_house() {
        let l = |id: &str, role: &str, ffl: f64, f: Value| json!({ "id": id, "ffl": ffl, "role": role, "facade": f });
        let v = json!({ "slab": 0.25, "levels": [l("U1", "basement", -3.0, Value::Null), l("E", "ground", 0.0, json!("ground")), l("1", "office", 3.2, json!("typ")), l("D", "roof", 6.6, Value::Null)] });
        let h = House::new(&v, &json!({ "grid": { "origin": [-2.5, 0.5], "size": [30, 20] }, "heights": { "*": [0.4, 1.4, 2.4], "E": [0.4, 2.0, 3.6] }, "keys": [7, 8, 10, 12, 14, 15, 16], "site": [] }));
        assert_eq!((h.role("U1"), h.role("E"), h.storeys[2].facade.as_deref(), h.storeys[3].facade.as_deref()), ("basement", "ground", Some("typ"), None));
        assert!(h.from_floor(3.2) && !h.from_floor(6.6));
        assert_eq!((h.grid, h.heights("1"), h.heights("E"), h.keys[6], h.site.len()), (([-2.5, 0.5], 1.0, [30, 20]), [0.4, 1.4, 2.4], [0.4, 2.0, 3.6], 16.0, 0));
        assert!(h.hour(SUN_KEYS[0]) == 7.0 && (h.hour(SUN_KEYS[6]) - 16.0).abs() < 1e-9 && (h.hour(21.0) - 18.333).abs() < 1e-3);
        assert!(h.mark.contains("keys [7,8,10,12,14,15,16]"));
    }
}
