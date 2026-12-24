//! `rt-bake test`: is the light of a new bake plausible? Compares it room by room with the maps the app has now, from other samples, another layout of the atlas and maybe
//! slightly other models: a fault shows as light that is several times too strong or too weak, or as even as fog where there were pools under the lamps.
//! `--except E1,E2`: rooms whose lamps were changed on purpose, shown but left out of the total. Without `--files` it takes a coarse map (a quarter of the resolution, few samples), computed on the spot in about two minutes, otherwise finished files.
use crate::args::Args;
use crate::atlas::{self, Atlas};
use crate::bake::{self, CHANNELS, DAY, LAMP};
use crate::lightmap;
use crate::view::{Baked, Moment};
use rt_core::math::*;
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

/// Per room and kind of surface: number of texels, and for lamps and daylight mean and standard deviation
type Rooms = BTreeMap<(String, String), (f32, [[f32; 2]; 2])>;

/// `light`: lamps and daylight (lux) of a texel at a resolution of `a.size >> k`; `except`: rooms that do not count in the total
fn rooms(a: &Atlas, k: u32, except: &[&str], light: impl Fn(usize) -> Option<[f32; 2]>) -> Rooms {
    let mut sum: BTreeMap<(String, String), (f64, [[f64; 2]; 2])> = BTreeMap::new();
    for (i, id) in lightmap::chart_ids(a, k).into_iter().enumerate().filter(|(_, id)| *id != 0) {
        let c = &a.charts[id as usize - 1];
        let (Some(e), "floor" | "wall" | "ceiling") = (light(i), c.kind.as_str()) else { continue };
        for room in [c.room.as_str(), ""].into_iter().take(if except.contains(&c.room.as_str()) { 1 } else { 2 }) {
            let s = sum.entry((room.into(), c.kind.clone())).or_default();
            s.0 += 1.0;
            s.1.iter_mut().zip(e).for_each(|(s, e)| { s[0] += e as f64; s[1] += (e * e) as f64; });
        }
    }
    sum.into_iter().map(|(k, (n, s))| (k, (n as f32, s.map(|s| { let m = s[0] / n; [m as f32, (s[1] / n - m * m).max(0.0).sqrt() as f32] })))).collect()
}

/// Lamps at full power and daylight at 10:30, lux
fn finished(dir: &Path, a: &Atlas, variant: &str, except: &[&str]) -> Result<Rooms, String> {
    let m = Baked::load(dir, &a.level, variant, "low")?;
    let k = (a.size / m.size()).trailing_zeros();
    let (now, n) = (Moment::new(10.5), m.size());
    Ok(rooms(a, k, except, |i| { let e = m.texel(i % n, i / n); Some([luminance(vec3(e[12], e[13], e[14])) * 1e3, luminance(now.day(&e)) * 1e3]) }))
}

pub fn test(args: &Args) -> Result<(), String> {
    bake::threads(args)?;
    let (mut a, variant, _) = bake::load(args)?;
    // rooms whose lamps were changed on purpose: shown, but left out of the total
    let except: Vec<&str> = args.text("except").map_or(vec![], |r| r.split(',').collect());
    let new = if let Some(dir) = args.text("files") {
        finished(Path::new(dir), &a, &variant, &except)?
    } else {
        let (m, lamp) = bake::coarse_only(&mut a, &variant, args)?;
        let now = Moment::new(10.5);
        rooms(&a, (a.size / m.size).trailing_zeros(), &except, |i| {
            let e = &m.px[i * CHANNELS..(i + 1) * CHANNELS];
            m.ok[i].then(|| [(0..3).map(|g| luminance(Vec3::from_slice(&e[LAMP + 3 * g..]) * lamp[g])).sum::<f32>() * 1e3, luminance(now.day(&e[..DAY])) * 1e3])
        })
    };
    let bad: Vec<String> = new.iter().filter(|(_, v)| !v.1.iter().flatten().all(|v| v.is_finite())).map(|(k, _)| format!("{} {}", k.0, k.1)).collect();
    if !bad.is_empty() {
        return Err(format!("{}{variant}: values that are not numbers in {}", a.level, bad.join(", ")));
    }
    // what the app shows now, with the atlas that belongs to it
    let old = args.text("against").map(|dir| {
        let a = Atlas::load(&args.text("against-atlas").map_or_else(atlas::default_dir, PathBuf::from), &a.level)?;
        finished(Path::new(dir), &a, &variant, &except)
    });
    let old = match old {
        Some(Ok(r)) => r,
        Some(Err(e)) => { println!("{}{variant}: nothing to compare with ({e})", a.level); Rooms::new() }
        None => Rooms::new(),
    };
    println!("{}{variant}, lux          lamps: mean (deviation / mean)            day 10:30: mean (deviation / mean)\nroom       surface    before          new           ratio      before          new           ratio", a.level);
    let f = |v: Option<[f32; 2]>| v.map_or(format!("{:>14}", "-"), |v| format!("{:6.0} ({:5.2})", v[0], v[1] / v[0].max(1e-6)));
    let mut doubt = vec![];
    for (key, v) in &new {
        let o = old.get(key);
        let ratio = |i: usize| o.map(|o| v.1[i][0] / o.1[i][0].max(1e-6));
        let mark = |i: usize| ratio(i).map_or("     -".into(), |r| format!("{r:6.2}"));
        if key.0.is_empty() || args.flag("all") || except.contains(&key.0.as_str()) {
            println!("{:10} {:8} {} {} {}   {} {} {}", if key.0.is_empty() { "all" } else { &key.0 }, key.1, f(o.map(|o| o.1[0])), f(Some(v.1[0])), mark(0), f(o.map(|o| o.1[1])), f(Some(v.1[1])), mark(1));
        }
        if let (true, Some(o)) = (key.0.is_empty(), o) {
            for (i, name) in ["lamps", "daylight"].iter().enumerate() {
                let (r, s) = (v.1[i][0] / o.1[i][0].max(1e-6), (v.1[i][1] / v.1[i][0].max(1e-6)) / (o.1[i][1] / o.1[i][0].max(1e-6)).max(1e-6));
                if !(0.6..1.7).contains(&r) || !(0.5..2.0).contains(&s) {
                    doubt.push(format!("{} of the {name}: {r:.2} times the light, {s:.2} times the contrast", key.1));
                }
            }
        }
    }
    // rooms with lamps whose light is almost the same everywhere on a surface
    let flat = new.iter().filter(|(k, v)| !k.0.is_empty() && v.0 > 60.0 && v.1[0][0] > 5.0 && v.1[0][1] < 0.02 * v.1[0][0]).count();
    if flat > new.len() / 4 {
        doubt.push(format!("lamp light without any variation in {flat} of {} surfaces", new.len()));
    }
    if !except.is_empty() {
        println!("not in the total, because their lamps were changed on purpose: {}", except.join(", "));
    }
    if doubt.is_empty() {
        println!("{}{variant}: plausible", a.level);
        return Ok(());
    }
    Err(format!("{}{variant}: not plausible: {}", a.level, doubt.join("; ")))
}
