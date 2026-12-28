//! `rt-bake seen`: a look around from every room. Shows what no number of the light tells and a visitor notices at once: before anything is computed, walls that are there only from
//! behind (a hole, the app draws no backs) and walls whose place in the light map counts as buried (black); with the finished maps (`--bake DIR`) also walls that stayed dark for any other reason.
use crate::{args::Args, atlas::{self, Atlas}, bake::{self, Stage}, view::Baked};
use rt_core::{bvh::Ray, material::flag, math::*, par, scene::Scene};
use serde_json::{json, Value};
use std::collections::BTreeMap;

/// One plane with something wrong: share of the looks from its room that end there, the part of it that was met (frame B, metres) and its size in m2
#[derive(Debug)]
pub struct Fault {
    pub what: &'static str,
    pub material: String,
    pub room: String,
    pub share: f32,
    pub area: f32,
    pub lo: Vec3,
    pub hi: Vec3,
}

/// Dark: less than this part of what half of the looks from the same room meet, of all light or of the light of the lamps
const DARK: f32 = 0.02;
const KINDS: [&str; 3] = ["hole", "black", "dark"];

/// `before`: the cover of the atlas before `hide_buried`; `light`: (all light, light of the lamps) at a place of the finished map. Returns the number of looks, how many of them met a
/// hole, a black and a dark place, and the faults, largest first
pub fn around(a: &Atlas, before: &[u16], s: &Scene, eyes: &[(String, Vec3)], looks: u32, light: Option<&(dyn Fn(Vec2) -> [f32; 2] + Sync)>) -> (usize, [usize; 3], Vec<Fault>) {
    type Key<'k> = (&'static str, &'k str, u16, [i32; 4]);
    let mut each = par::map(eyes.len(), |e| {
        let (room, eye) = &eyes[e];
        let (mut n, mut inside, mut near, mut found, mut lit) = (0, 0, f32::MAX, vec![], vec![]);
        for i in 0..looks {
            let (y, (sp, cp)) = (1.0 - (2 * i + 1) as f32 / looks as f32, (i as f32 * 2.399_963 + e as f32).sin_cos());
            let r = (1.0 - y * y).sqrt();
            let d = vec3(r * cp, y, r * sp);
            let h = s.closest(&Ray::new(*eye, d));
            if !h.is_hit() {
                continue;
            }
            near = near.min(h.t);
            let (m, g) = (s.material(h.inst, h.prim), s.surface(&h));
            if m.glass.is_some() || m.flags & (flag::TWO_SIDED | flag::FOLIAGE) != 0 {
                continue;
            }
            n += 1;
            let back = g.ng.dot(d) > 0.0;
            inside += back as u32;
            let p = *eye + d * h.t;
            let q = |v: f32| (v * 20.0).round() as i32;
            let key = |what| (what, &room[..], g.mat, [q(g.ng.x), q(g.ng.y), q(g.ng.z), (g.ng.dot(p) * 5.0).round() as i32]);
            if back {
                // furniture and fittings have no place in the map
                if !s.meshes[s.insts[h.inst as usize].mesh as usize].uv1.is_empty() { found.push((key("hole"), p)) }
                continue;
            }
            let Some(uv) = s.lightmap_uv(h.inst, h.prim, g.bary) else { continue };
            let k = (uv.y * a.size as f32) as usize * a.size + (uv.x * a.size as f32) as usize;
            if before[k] == 0 { continue }
            if a.cover[k] == 0 { found.push((key("black"), p)) } else if let Some(l) = light { lit.push((key("dark"), p, l(uv))) }
        }
        // an eye in a cupboard, a machine or a landing sees little but backs, or something right beside it: that is no fault. A wall that is missing fills less than half of the view
        if inside * 5 > n * 2 || near < 0.1 { (0, vec![], vec![]) } else { (n as usize, found, lit) }
    });
    let mut of: BTreeMap<&str, usize> = BTreeMap::new();
    let mut usual: BTreeMap<&str, [Vec<f32>; 2]> = BTreeMap::new();
    for (e, (room, _)) in each.iter().zip(eyes) {
        *of.entry(room).or_default() += e.0;
        let u = usual.entry(room).or_default();
        for l in &e.2 { u[0].push(l.2[0]); u[1].push(l.2[1]) }
    }
    let usual: BTreeMap<&str, [f32; 2]> = usual.into_iter().map(|(r, u)| (r, u.map(|mut v| { v.sort_by(f32::total_cmp); v.get(v.len() / 2).map_or(0.0, |m| m * DARK) }))).collect();
    for e in &mut each {
        let dark = e.2.iter().filter(|(k, _, l)| (0..2).any(|i| l[i] < usual[k.1][i])).map(|(k, p, _)| (*k, *p));
        e.1.extend(dark);
    }
    let mut planes: BTreeMap<Key, (usize, Vec3, Vec3)> = BTreeMap::new();
    for (k, p) in each.iter().flat_map(|e| &e.1) {
        let e = planes.entry(*k).or_insert((0, Vec3::MAX, Vec3::MIN));
        let p = world_to_b(*p);
        *e = (e.0 + 1, e.1.min(p), e.2.max(p));
    }
    let size = |d: Vec3| (d.x.hypot(d.y) * d.z).max(d.x * d.y);
    let mut out: Vec<Fault> = planes.into_iter().map(|((what, room, mat, _), (k, lo, hi))| Fault { what, material: s.materials.list[mat as usize].name.clone(), room: room.into(), share: k as f32 / of[room].max(1) as f32, area: size(hi - lo), lo, hi }).collect();
    out.sort_by(|a, b| b.share.total_cmp(&a.share));
    (of.values().sum(), KINDS.map(|k| each.iter().flat_map(|e| &e.1).filter(|f| f.0.0 == k).count()), out)
}

/// `--level L01 --variant A --eyes FILE` ({room: [[x, y], …]}, frame B, 1.5 m above the floor) `--o FILE [--bake DIR]`
pub fn seen(args: &Args) -> Result<(), String> {
    let (mut a, variant, _) = bake::load(args)?;
    let st = Stage::new(&a, &variant, None, true)?;
    let before = a.cover.clone();
    bake::hide_buried(&mut a, &st.scene);
    let z = atlas::storey(&a.level)?.1 + 1.5;
    let file = args.text("eyes").ok_or("--eyes FILE")?;
    let rooms: Value = serde_json::from_slice(&std::fs::read(file).map_err(|e| format!("{file}: {e}"))?).map_err(|e| format!("{file}: {e}"))?;
    let at = |p: &Value| Some(b_to_world(vec3(p[0].as_f64()? as f32, p[1].as_f64()? as f32, z)));
    let eyes: Vec<(String, Vec3)> = rooms.as_object().into_iter().flatten().flat_map(|(r, l)| l.as_array().into_iter().flatten().filter_map(|p| Some((r.clone(), at(p)?)))).collect();
    let maps = args.text("bake").map(|d| Baked::load(std::path::Path::new(d), &a.level, &variant, "")).transpose()?;
    let read = |uv: Vec2| { let c = maps.as_ref().map_or([0.0; 16], |m| m.read(uv)); [c[..15].iter().sum(), c[12] + c[13] + c[14]] };
    let (n, wrong, all) = around(&a, &before, &st.scene, &eyes, args.or("looks", 1000)?, if maps.is_some() { Some(&read) } else { None });
    let r = |v: f32| (v as f64 * 100.0).round() / 100.0;
    let list: Vec<Value> = all.iter().filter(|f| f.share > 1e-3).map(|f| json!({ "what": f.what, "material": f.material, "room": f.room, "share": (f.share as f64 * 1e4).round() / 1e4, "area": r(f.area), "x": [r(f.lo.x), r(f.hi.x)], "y": [r(f.lo.y), r(f.hi.y)], "z": [r(f.lo.z - z + 1.5), r(f.hi.z - z + 1.5)] })).collect();
    let [hole, black, dark] = wrong.map(|k| k as f64 / n.max(1) as f64);
    println!("{}: {n} looks from {} places in {} rooms, {:.2} % of them end at a hole, {:.2} % at a buried and {:.2} % at a dark place", a.level, eyes.len(), rooms.as_object().map_or(0, |o| o.len()), hole * 100.0, black * 100.0, dark * 100.0);
    let out = json!({ "level": a.level, "places": eyes.len(), "looks": n, "hole": hole, "black": black, "dark": dark, "list": list });
    match args.text("o") {
        Some(f) => std::fs::write(f, out.to_string()).map_err(|e| format!("{f}: {e}")),
        None => { println!("{out}"); Ok(()) }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use rt_core::{material::{Material, MaterialTable}, scene::{BuildOptions, Mesh, SceneBuilder}};
    /// a room of 4 x 4 x 3 m: as it should be; with a wall that shows its back; with a floor taken for buried; with a floor that got no light
    #[test]
    fn holes_and_black_walls() {
        const N: usize = 64;
        let look = |turned: bool, buried: bool, dark: bool| {
            let mut b = SceneBuilder::new(MaterialTable::default());
            let grey = b.materials.add(Material::plain("grey", Vec3::splat(0.5), 0.5));
            let c = |x: f32, y: f32, z: f32| vec3(x * 4.0, y * 3.0, z * 4.0);
            let mut sides = [
                [c(0., 0., 1.), c(1., 0., 1.), c(1., 0., 0.), c(0., 0., 0.)], [c(0., 1., 0.), c(1., 1., 0.), c(1., 1., 1.), c(0., 1., 1.)],
                [c(0., 0., 0.), c(1., 0., 0.), c(1., 1., 0.), c(0., 1., 0.)], [c(1., 0., 1.), c(0., 0., 1.), c(0., 1., 1.), c(1., 1., 1.)],
                [c(0., 0., 1.), c(0., 0., 0.), c(0., 1., 0.), c(0., 1., 1.)], [c(1., 0., 0.), c(1., 0., 1.), c(1., 1., 1.), c(1., 1., 0.)],
            ];
            if turned { sides[5].reverse() }
            for (i, q) in sides.into_iter().enumerate() {
                let mut m = Mesh::default();
                m.quad(grey, q);
                let (x, y) = ((i % 3) as f32 * 20.0 / N as f32, (i / 3) as f32 * 20.0 / N as f32);
                m.uv1 = [[0.0, 0.0], [16.0, 0.0], [16.0, 16.0], [0.0, 16.0]].map(|q| [x + q[0] / N as f32, y + q[1] / N as f32]).to_vec();
                let k = b.add_mesh(m);
                b.add_instance(k, Affine3A::IDENTITY);
            }
            let s = b.build(BuildOptions::default());
            let floor = |i: usize| i % N < 16 && i / N < 16;
            let a = Atlas { level: "L01".into(), size: N, charts: vec![], faces: vec![], seams: vec![], joints: vec![], files: vec![], stairs: vec![], lift: vec![], face: vec![1; N * N], cover: (0..N * N).map(|i| if buried && floor(i) { 0 } else { u16::MAX }).collect() };
            around(&a, &[u16::MAX; N * N], &s, &[("room".into(), vec3(1.0, 1.5, 1.0)), ("room".into(), vec3(2.0, 1.5, 2.0))], 2000, Some(&move |uv: Vec2| [if dark && uv.x * (N as f32) < 16.0 && uv.y * (N as f32) < 16.0 { 0.1 } else { 9.0 }, 3.0]))
        };
        assert!(look(false, false, false).2.is_empty(), "{:?}", look(false, false, false).2);
        let (n, k, f) = look(true, false, false);
        assert!(n == 4000 && f.len() == 1 && f[0].what == "hole" && (f[0].share - k[0] as f32 / n as f32).abs() < 1e-6 && (0.05..0.2).contains(&f[0].share) && f[0].lo.x > 3.99 && (10.0..12.01).contains(&f[0].area), "{n} {k:?} {f:?}");
        let (_, _, f) = look(false, true, false);
        assert!(f.len() == 1 && f[0].what == "black" && f[0].hi.z < 0.01 && f[0].room == "room", "{f:?}");
        let (_, _, f) = look(false, false, true);
        assert!(f.len() == 1 && f[0].what == "dark" && f[0].hi.z < 0.01, "{f:?}");
    }
}
