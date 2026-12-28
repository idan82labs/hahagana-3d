//! `rt-bake probes`: what a place in a room sees in every direction, lit by the finished light maps. Phones take the walls, columns, furniture and doors in the mirror
//! images of polished floors and tables from these pictures (src/render/probes.js); windows and ceiling lamps they compute themselves.
//!
//! Every probe is an octahedral picture (up in the middle): colour = daylight + lamps, the share of the daylight in it, and how far away everything is. The smaller levels
//! are filtered with the lobe of a rough surface, one roughness per level. Daylight is scaled to the brightness and tone of the lamps, and per probe twelve numbers per
//! colour tell how bright it is for each part of the sky and each place of the sun: the viewer makes one factor of them. Direct sun is left out: it wanders.
//!
//! One file per storey: `SHEET` x `SHEET` pixels with four RGBA pictures in the format of the light maps (`lm_codec`), so that phones need no further decoder. It holds
//! layers of `SIDE` pixels with all their levels; a table beside it says where the probes stand and where their pictures lie. Offices get one probe for every room of
//! their usual layout (the one that the light maps were made with).
use crate::args::Args;
use crate::atlas;
use crate::bake::{self, Stage, LAMPS};
use crate::house::house;
use crate::images::*;
use crate::project::*;
use crate::view::{Baked, Lit, Moment, Volume};
use rt_core::bvh::Ray;
use rt_core::material::Lamps;
use rt_core::math::*;
use rt_core::par;
use serde_json::{json, Value};
use std::f32::consts::{FRAC_1_PI, PI};
use std::path::{Path, PathBuf};

/// pixels of a layer on the graphics card, and its levels
const SIDE: usize = 256;
const LEVELS: usize = 7;
/// pixels of the four pictures of a file
const SHEET: usize = 512;
/// nothing is farther away
const FAR: f32 = 45.0;
/// distances are stored as a share of the way to the box of the room, this much at most: along a wall they hardly change, so that eight bits are enough for straight edges
const REACH: f32 = 1.25;
/// roughness that the largest level of a picture of 128 pixels shows; doubles its square with every level
const SHARP: f32 = 0.148;

struct Room {
    id: String,
    office: Option<String>,
    kind: String,
    poly: Vec<Vec2>,
    area: f32,
    /// pixels of its pictures, how many
    size: usize,
    count: usize,
}
impl Room {
    fn inside(&self, p: Vec2) -> bool {
        let q = &self.poly;
        (0..q.len()).filter(|&i| { let (a, b) = (q[i], q[(i + 1) % q.len()]); (a.y > p.y) != (b.y > p.y) && p.x < a.x + (p.y - a.y) / (b.y - a.y) * (b.x - a.x) }).count() % 2 == 1
    }
    /// distance to the walls
    fn edge(&self, p: Vec2) -> f32 {
        let q = &self.poly;
        (0..q.len()).map(|i| { let (a, e) = (q[i], q[(i + 1) % q.len()] - q[i]); (p - a - e * ((p - a).dot(e) / e.length_squared().max(1e-9)).clamp(0.0, 1.0)).length() }).fold(1e9, f32::min)
    }
    fn bounds(&self) -> (Vec2, Vec2) {
        self.poly.iter().fold((Vec2::splat(1e9), Vec2::splat(-1e9)), |(a, b), p| (a.min(*p), b.max(*p)))
    }
    /// `count` places that share the room evenly
    fn spots(&self) -> Vec<Vec2> {
        if self.count == 0 {
            return vec![];
        }
        let (lo, hi) = self.bounds();
        let step = 0.3;
        let grid = |keep: f32| -> Vec<Vec2> { (0..=((hi.y - lo.y) / step) as usize).flat_map(|j| (0..=((hi.x - lo.x) / step) as usize).map(move |i| lo + vec2(i as f32, j as f32) * step)).filter(|p| self.inside(*p) && self.edge(*p) > keep).collect() };
        let all = [0.6, 0.3, 0.05].iter().map(|k| grid(*k)).find(|g| g.len() > 3).unwrap_or(vec![(lo + hi) * 0.5]);
        let mean = all.iter().sum::<Vec2>() / all.len() as f32;
        let near = |c: Vec2| *all.iter().min_by(|a, b| a.distance(c).total_cmp(&b.distance(c))).unwrap();
        let mut c = vec![near(mean)];
        while c.len() < self.count {
            let far = |p: &Vec2| c.iter().map(|q| q.distance(*p)).fold(1e9, f32::min);
            let p = *all.iter().max_by(|a, b| far(a).total_cmp(&far(b))).unwrap();
            c.push(p);
        }
        for _ in 0..40 {
            let mut s = vec![(Vec2::ZERO, 0f32); c.len()];
            for p in &all {
                let i = (0..c.len()).min_by(|a, b| c[*a].distance(*p).total_cmp(&c[*b].distance(*p))).unwrap();
                s[i] = (s[i].0 + *p, s[i].1 + 1.0);
            }
            c.iter_mut().zip(&s).filter(|q| q.1 .1 > 0.0).for_each(|(c, s)| *c = s.0 / s.1);
        }
        c.into_iter().map(near).collect()
    }
}

/// The rooms of a storey that get pictures, and how many: one each, then where they stand widest apart
fn rooms(level: &str, most: usize) -> Result<Vec<Room>, String> {
    let v = json_file(&status_dir().join(format!("data/plan/{level}.json")))?;
    let offices = json_file(&status_dir().join("data/offices.json"))?;
    let list = offices.as_array().or(offices["offices"].as_array()).cloned().unwrap_or_default();
    let poly = |v: &Value| -> Vec<Vec2> { v.as_array().into_iter().flatten().map(|p| { let q = nums(p); vec2(q[0], q[1]) }).collect() };
    let area = |q: &[Vec2]| 0.5 * (0..q.len()).map(|i| q[i].perp_dot(q[(i + 1) % q.len()])).sum::<f32>().abs();
    let mut out = vec![];
    // the entrance hall gets large pictures: the room of that name, else the largest lobby of the ground floor
    let ground = house().role(level) == "ground";
    let halls = v["rooms"].as_array().into_iter().flatten().filter(|r| ground && r["kind"] == "lobby");
    let main = halls.max_by(|a, b| (a["id"] == "lobby").cmp(&(b["id"] == "lobby")).then(area(&poly(&a["poly"])).total_cmp(&area(&poly(&b["poly"]))))).and_then(|r| r["id"].as_str());
    for r in v["rooms"].as_array().into_iter().flatten() {
        let (id, kind, q) = (r["id"].as_str().unwrap_or("?"), r["kind"].as_str().unwrap_or(""), poly(&r["poly"]));
        let a = area(&q);
        let seen = matches!(kind, "lobby" | "corridor" | "retail" | "meeting" | "management");
        if q.len() < 3 || a < 4.0 || kind.starts_with("balcony") || kind == "shaft" {
            continue;
        }
        let big = main == Some(id);
        out.push(Room { id: id.into(), office: None, kind: kind.into(), poly: q, area: a, size: if big { SIDE } else if kind == "corridor" && ground && a > 10.0 { 128 } else { 64 }, count: if !seen { 0 } else if big { 6 } else { 1 } });
    }
    // the viewer finds a room by its box: rooms without pictures only matter where they stand in the box of another one
    let boxes: Vec<(Vec2, Vec2)> = out.iter().filter(|r| r.count > 0 && r.office.is_none()).map(|r| r.bounds()).collect();
    out.retain(|r| { let (a, b) = r.bounds(); let c = (a + b) * 0.5; r.count > 0 || boxes.iter().any(|q| c.cmpgt(q.0).all() && c.cmplt(q.1).all()) });
    let layouts = json_file(&status_dir().join(format!("data/layouts/{level}.json"))).unwrap_or_default();
    for o in list.iter().filter(|o| o["level"] == level) {
        let (id, no) = (o["id"].as_str().unwrap_or("?"), o["no"].as_str().map_or(o["no"].to_string(), |s| s.into()));
        let of = &layouts[id];
        let usual = of.get(o["layout_default"].as_str().unwrap_or("plan")).unwrap_or(&of["plan"]);
        let mut zones: Vec<Vec<Vec2>> = usual["zones"].as_array().into_iter().flatten().map(|z| poly(&z["poly"])).filter(|q| q.len() > 2 && area(q) >= 5.0).collect();
        if zones.is_empty() {
            zones.push(poly(&o["poly"]));
        }
        for q in zones {
            out.push(Room { id: id.into(), office: Some(no.clone()), kind: "office".into(), area: area(&q), poly: q, size: 64, count: 1 });
        }
    }
    // too many: the smallest go without
    while out.iter().map(|r| r.count).sum::<usize>() > most {
        let i = (0..out.len()).filter(|&i| out[i].office.is_some()).min_by(|&a, &b| out[a].area.total_cmp(&out[b].area)).unwrap();
        out.remove(i);
    }
    while out.iter().map(|r| r.count).sum::<usize>() < most {
        // long and narrow: more of them
        let share = |r: &Room| r.area / r.count as f32 * if r.kind == "corridor" { 2.5 } else if r.kind == "retail" { 0.7 } else { 1.0 };
        let Some(r) = out.iter_mut().filter(|r| r.size < SIDE && r.count > 0 && r.count < 12).max_by(|a, b| share(a).total_cmp(&share(b))) else { break };
        if share(r) < 60.0 {
            break;
        }
        r.count += 1;
    }
    Ok(out)
}
fn json_file(p: &Path) -> Result<Value, String> {
    serde_json::from_str(&std::fs::read_to_string(p).map_err(|e| format!("{}: {e}", p.display()))?).map_err(|e| format!("{}: {e}", p.display()))
}

/// World direction of a point of the octahedral picture (0 … 1) and what one unit of its area measures on the sphere
fn direction(u: f32, v: f32) -> (Vec3, f32) {
    let (mut x, mut z) = (u * 2.0 - 1.0, v * 2.0 - 1.0);
    let y = 1.0 - x.abs() - z.abs();
    if y < 0.0 {
        (x, z) = ((1.0 - z.abs()) * 1f32.copysign(x), (1.0 - x.abs()) * 1f32.copysign(z));
    }
    let p = vec3(x, y, z);
    let l = p.length();
    (p / l, 4.0 / (l * l * l))
}
fn directions(n: usize) -> Vec<(Vec3, f32)> {
    (0..n * n).map(|i| { let (d, w) = direction(((i % n) as f32 + 0.5) / n as f32, ((i / n) as f32 + 0.5) / n as f32); (d, w / (n * n) as f32) }).collect()
}
/// The same with the outermost pixels right on the border. There the picture is folded: both halves of a side show the same directions, and so they meet without a step
fn folded(n: usize) -> Vec<Vec3> {
    let at = |i: usize| if i == 0 { 0.0 } else if i == n - 1 { 1.0 } else { (i as f32 + 0.5) / n as f32 };
    (0..n * n).map(|i| direction(at(i % n), at(i / n)).0).collect()
}

/// Mean light in one direction
#[derive(Clone, Copy, Default)]
struct Px {
    day: Vec3,
    lamp: Vec3,
    /// share of the pixel that looks out of a window
    out: f32,
    /// way to what is seen as a share of the way to the box of the room
    far: f32,
}
fn halve<T: Copy, R>(d: &[T], n: usize, f: impl Fn([T; 4]) -> R) -> Vec<R> {
    (0..n * n / 4).map(|i| { let (x, y) = (i % (n / 2) * 2, i / (n / 2) * 2); f([d[y * n + x], d[y * n + x + 1], d[(y + 1) * n + x], d[(y + 1) * n + x + 1]]) }).collect()
}

/// How far away the pane is through which a ray leaves the building
fn pane(l: &Lit, mut r: Ray, inside: &(dyn Fn(Vec3) -> bool + Sync)) -> f32 {
    let mut d = 0.0;
    for _ in 0..8 {
        let hit = l.st.scene.closest(&r);
        if !hit.is_hit() || l.st.scene.material(hit.inst, hit.prim).glass.is_none() {
            break;
        }
        let f = l.st.scene.surface(&hit);
        d += hit.t;
        if !inside(f.p + r.dir * 0.4) {
            return d.min(FAR);
        }
        r = Ray::new(offset_origin(f.p, r.dir, f.err), r.dir);
    }
    FAR
}

/// All directions from `at` (world), n x n pixels of k x k rays; per channel of the daylight the mean light of what stands inside. Windows are as far away as their panes, and black
/// unless `view`: the viewer knows how the world outside looks in every direction, from here it would be seen from the wrong place
#[allow(clippy::too_many_arguments)]
fn capture(l: &Lit, at: Vec3, ffl: f32, n: usize, k: usize, inside: &(dyn Fn(Vec3) -> bool + Sync), walls: (Vec3, Vec3), view: bool) -> (Vec<Px>, [Vec3; 12]) {
    let share = |d: Vec3, t: f32| { let w = ((walls.0 - at) / d).max((walls.1 - at) / d); (t / w.min_element().max(0.05)).min(REACH) };
    let rows = par::map(n, |y| {
        let mut sum = [Vec3::ZERO; 12];
        let row: Vec<Px> = (0..n).map(|x| {
            let mut q = Px::default();
            for s in 0..k * k {
                let (d, w) = direction((x as f32 + ((s % k) as f32 + 0.5) / k as f32) / n as f32, (y as f32 + ((s / k) as f32 + 0.5) / k as f32) / n as f32);
                match l.find(Ray::new(at, d), 1.6 * PI / 180.0) {
                    Err(sky) => { q.day += if view { sky } else { Vec3::ZERO }; q.out += 1.0; q.far += share(d, pane(l, Ray::new(at, d), inside)); }
                    Ok(f) if !view && !inside(f.p) => { q.out += 1.0; q.far += share(d, pane(l, Ray::new(at, d), inside).min((f.p - at).length())); }
                    Ok(f) => {
                        let (c, t) = l.light(&f);
                        let a = f.through * f.albedo * FRAC_1_PI;
                        q.day += a * t * l.m.day(&c);
                        // lamps under the ceiling come from the map of the lamps of the storey; lines of light at the foot of a desk are too thin for these pictures
                        q.lamp += a * vec3(c[12], c[13], c[14]) + if (0.4..1.7).contains(&(f.p.y - ffl)) { f.through * f.own } else { Vec3::ZERO };
                        (0..12).for_each(|i| sum[i] += a * t * c[i] * (w / (n * n * k * k) as f32 / (4.0 * PI)));
                        let way = (f.p - at).length();
                        q.far += share(d, if inside(f.p) { way } else { pane(l, Ray::new(at, d), inside).min(way) });
                    }
                }
            }
            let m = 1.0 / (k * k) as f32;
            Px { day: q.day * m, lamp: q.lamp * m, out: q.out * m, far: q.far * m }
        }).collect();
        (row, sum)
    });
    let sum = std::array::from_fn(|i| rows.iter().map(|r| r.1[i]).sum());
    (rows.into_iter().flat_map(|r| r.0).collect(), sum)
}

/// Every level as a surface of its roughness sees it (GGX, looked at along the normal); from the level before, which has twice the pixels
fn filtered(raw: &[Px], n: usize) -> Vec<Vec<Px>> {
    let mut out = vec![raw.to_vec()];
    let (mut src, mut m) = (raw.to_vec(), n);
    while m > 4 {
        let l = out.len();
        let a = (SHARP * SHARP * 128.0 / n as f32 * (1 << l) as f32).min(1.0);
        let a2 = a * a;
        let cut = (2.0 * (1.0 - 60.0 * a2) / (1.0 - a2).max(1e-3) - 1.0).max(0.0);
        let (from, to) = (directions(m), folded(m / 2));
        out.push(par::map(to.len(), |i| {
            let (mut s, mut w) = (Px::default(), 0.0);
            for ((d, o), p) in from.iter().zip(&src) {
                let c = d.dot(to[i]);
                if c > cut {
                    let k = (0.5 + 0.5 * c) * (a2 - 1.0) + 1.0;
                    let g = c * o / (k * k);
                    s = Px { day: s.day + p.day * g, lamp: s.lamp + p.lamp * g, out: s.out + p.out * g, far: s.far + p.far * g };
                    w += g;
                }
            }
            let k = 1.0 / w;
            Px { day: s.day * k, lamp: s.lamp * k, out: s.out * k, far: s.far * k }
        }));
        src = halve(&src, m, |q| Px { day: q.iter().map(|p| p.day).sum::<Vec3>() * 0.25, lamp: q.iter().map(|p| p.lamp).sum::<Vec3>() * 0.25, out: q.iter().map(|p| p.out).sum::<f32>() * 0.25, far: q.iter().map(|p| p.far).sum::<f32>() * 0.25 });
        m /= 2;
    }
    out
}

/// Layers of `SIDE` pixels with all levels, four bytes' worth (0 … 1) per pixel
struct Layers(Vec<Vec<Vec<[f32; 4]>>>);
impl Layers {
    fn put(&mut self, layer: usize, level: usize, x: usize, y: usize, n: usize, f: impl Fn(usize, &mut [f32; 4])) {
        while self.0.len() <= layer {
            self.0.push((0..LEVELS).map(|l| vec![[0.0; 4]; (SIDE >> l).pow(2)]).collect());
        }
        let w = SIDE >> level;
        let (x, y) = (x >> level, y >> level);
        (0..n * n).for_each(|i| f(i, &mut self.0[layer][level][(y + i / n) * w + x + i % n]));
    }
}
/// The next square of n pixels; they are asked for from the largest to the smallest
fn place(cell: &mut usize, n: usize) -> (usize, usize, usize) {
    let c = *cell;
    *cell += (n / 16).pow(2);
    let odd = |v: usize| (0..4).map(|i| (v >> (2 * i) & 1) << i).sum::<usize>();
    let in_ = c % (SIDE / 16).pow(2);
    (c / (SIDE / 16).pow(2), odd(in_) * 16, odd(in_ >> 1) * 16)
}
/// Where a level of a layer lies in the file: picture, x, y
fn home(layer: usize, level: usize, layers: usize) -> (usize, usize, usize) {
    let (b, x, y) = if level == 0 { (layer, 0, 0) } else { let s = SIDE >> level; (layers + layer / 3, SIDE - 2 * s + (layer % 3 % 2) * s, SIDE - 2 * s + (layer % 3 / 2) * s) };
    (b % 4, b / 4 % 2 * SIDE + x, b / 4 / 2 * SIDE + y)
}

pub fn probes(args: &Args) -> Result<(), String> {
    bake::threads(args)?;
    let (a, variant, _) = bake::load(args)?;
    let dir = PathBuf::from(args.text("bake").ok_or("--bake folder with manifest.json")?);
    let out = PathBuf::from(args.text("o").ok_or("--o folder for the pictures and their tables")?);
    let ffl = atlas::storey(&a.level)?.1;
    let maps = Baked::load(&dir, &a.level, &variant, "high")?;
    let vol = Volume::load(&dir, &a.level).ok();
    let mut st = Stage::new(&a, &variant, None, true)?;
    st.scene.lamps = Lamps([0.0; 8]);
    LAMPS.iter().for_each(|n| st.scene.lamps.0[Lamps::index(n.0).unwrap()] = 1.0);
    // daylight of a whole day
    let hours = [8.0, 10.5, 12.65, 15.0, 17.0].map(|h| Moment::new(house().hour(h)));
    let mut m = Moment::new(house().hour(12.65));
    let mean = |f: &dyn Fn(&Moment) -> Vec3| hours.iter().map(f).sum::<Vec3>() / hours.len() as f32;
    m.low = std::array::from_fn(|i| mean(&|h| h.low[i]));
    m.zenith = mean(&|h| h.zenith);
    m.sun = std::array::from_fn(|i| mean(&|h| h.sun[i]));
    let weigh: [f32; 12] = std::array::from_fn(|i| luminance(match i { 0..4 => m.low[i], 4 => m.zenith, _ => m.sun[i - 5] }));
    let l = Lit { st: &st, maps: &maps, vol: vol.as_ref(), m, lamps: [1.0; 3], white: false };

    let outline: Vec<Vec2> = json_file(&status_dir().join(format!("data/plan/{}.json", a.level)))?["outline"].as_array().into_iter().flatten().map(|p| { let q = nums(p); vec2(q[0], q[1]) }).collect();
    let shell = Room { id: String::new(), office: None, kind: String::new(), area: 0.0, poly: outline, size: 0, count: 0 };
    let inside = |p: Vec3| { let q = vec2(p.x, -p.z); shell.inside(q) || shell.edge(q) < 0.15 };
    let rooms = rooms(&a.level, args.or("most", if house().role(&a.level) == "ground" { 28usize } else { 104 })?)?;
    // where the light can spread: not inside of a cupboard
    let free = |p: Vec3| (0..96).map(|i| { let y = 1.0 - (i as f32 + 0.5) / 48.0; let (s, c) = (i as f32 * 2.399_963).sin_cos(); let r = (1.0 - y * y).sqrt(); let h = st.scene.closest(&Ray::new(p, vec3(r * c, y, r * s))); if h.is_hit() { h.t } else { FAR } }).fold(FAR, f32::min);
    struct Probe {
        room: usize,
        at: Vec2,
        up: f32,
        size: usize,
        levels: Vec<Vec<Px>>,
        /// largest value, light of the daylight channels
        top: f32,
        day: [Vec3; 12],
        home: [usize; 3],
        far: [usize; 4],
    }
    let mut list: Vec<Probe> = vec![];
    // the highest ceiling over a place: not the lamp that hangs there
    let roof = |c: Vec2, up: f32| (0..9).map(|k| { let q = c + vec2((k % 3) as f32 - 1.0, (k / 3) as f32 - 1.0) * 0.45; let h = st.scene.closest(&Ray::new(b_to_world(q.extend(ffl + up)), Vec3::Y)); if h.is_hit() { up + h.t } else { 0.0 } }).fold(0.0, f32::max);
    let mut high = vec![];
    for (i, r) in rooms.iter().enumerate() {
        let up = if r.size == SIDE { 1.5 } else { 1.35 };
        let places: Vec<Vec2> = r.spots().into_iter().map(|c| (0..13 * 13).map(|k| c + vec2((k % 13) as f32 - 6.0, (k / 13) as f32 - 6.0) * 0.25).filter(|p| r.inside(*p)).max_by(|a, b| { let s = |p: Vec2| free(b_to_world(p.extend(ffl + up))).min(1.0) - 0.2 * p.distance(c); s(*a).total_cmp(&s(*b)) }).unwrap_or(c)).collect();
        high.push(places.iter().map(|p| roof(*p, up)).fold(2.4, f32::max));
        let (lo, hi) = r.bounds();
        let walls = (vec3(lo.x, ffl, -hi.y), vec3(hi.x, ffl + high[i], -lo.y));
        for at in places {
            let w = b_to_world(at.extend(ffl + up));
            let (mut px, mut day) = capture(&l, w, ffl, r.size, if r.size == SIDE { 3 } else { 4 }, &inside, walls, r.kind == "office");
            // means of what stands in the room
            let (mut d, mut e, mut s) = (Vec3::ZERO, Vec3::ZERO, 0.0);
            for (p, (_, o)) in px.iter().zip(directions(r.size)) {
                if p.out == 0.0 {
                    (d, e, s) = (d + p.day * o, e + p.lamp.min(Vec3::splat(2.0)) * o, s + o);
                }
            }
            (d, e) = (d / s.max(1e-6), e / s.max(1e-6));
            let goal = Vec3::from([0, 1, 2].map(|c| if e.max_element() > 1e-3 { e[c].max(0.02 * e.max_element()) } else { 0.05 }));
            let k = goal / d.max(Vec3::splat(1e-6));
            let day_ = luminance(d);
            let sum = day.iter().zip(l.m.low.iter().chain([&l.m.zenith]).chain(&l.m.sun)).map(|(c, m)| *c * *m).sum::<Vec3>() * 4.0 * PI / s.max(1e-6);
            if day_ > 1e-4 && !(0.7..1.4).contains(&(luminance(sum) / day_)) {
                return Err(format!("{}: the channels of the daylight give {:.4} instead of {day_:.4}", r.id, luminance(sum)));
            }
            px.iter_mut().for_each(|p| p.day *= k);
            day.iter_mut().for_each(|c| *c *= 4.0 * PI / s.max(1e-6) / goal);
            // the windows of offices are all in the table of the rooms
            if r.kind == "office" {
                px.iter_mut().filter(|p| p.out > 0.0).for_each(|p| p.day = p.day.min(goal));
            }
            let levels = filtered(&px, r.size);
            let bright = |p: &Px| (p.day + p.lamp).max_element();
            let mean = luminance(goal) * 2.0;
            let top = px.iter().map(bright).fold(0.0, f32::max).clamp(4.0 * mean, 24.0 * mean);
            println!("{} {}: {:.2} {:.2}, free {:.2} m, {} px, daylight {day_:.4}, lamps {:.4}, largest {top:.3} of {:.3}, outside {:.1} %", r.id, list.len(), at.x, at.y, free(w), r.size, luminance(e), px.iter().map(bright).fold(0.0, f32::max), px.iter().map(|p| p.out).sum::<f32>() * 100.0 / px.len() as f32);
            list.push(Probe { room: i, at, up, size: r.size, levels, top, day, home: [0; 3], far: [0; 4] });
        }
    }
    // pictures from the largest to the smallest, distances with half the pixels, up to four probes in one square
    let mut squares: Vec<(usize, bool, Vec<usize>)> = vec![];
    for n in [SIDE, 128, 64] {
        let ids: Vec<usize> = (0..list.len()).filter(|&i| list[i].size == n).collect();
        ids.iter().for_each(|&i| squares.push((n, false, vec![i])));
        // rooms beside the offices: distance and windows
        let (plain, open): (Vec<usize>, Vec<usize>) = ids.iter().partition(|&&i| rooms[list[i].room].office.is_some());
        plain.chunks(4).chain(open.chunks(2)).for_each(|c| squares.push((n / 2, true, c.to_vec())));
    }
    squares.sort_by_key(|s| std::cmp::Reverse(s.0));
    let (mut cell, mut layers) = (0, Layers(vec![]));
    let mut owner: Vec<(usize, usize, usize, usize)> = vec![];
    for (n, far, ids) in &squares {
        let (layer, x, y) = place(&mut cell, *n);
        owner.push((layer, x, y, *n));
        for (c, &i) in ids.iter().enumerate() {
            let p = &mut list[i];
            if *far {
                let open = rooms[p.room].office.is_none();
                let c = if open { 2 * c } else { c };
                p.far = [layer, x, y, c];
                let mut out: Vec<f32> = vec![];
                let (mut d, mut m, mut level) = (halve(&p.levels[0], p.size, |q| q.iter().map(|p| p.far).sum::<f32>() * 0.25), *n, 0);
                loop {
                    layers.put(layer, level, x, y, m, |i, v| v[c] = (d[i] / REACH).min(1.0));
                    // the share of windows, as rough as the colours of the same size
                    if open {
                        let q = p.levels.get(level + 1);
                        out = q.map_or_else(|| halve(&out, m * 2, |q| q.iter().sum::<f32>() * 0.25), |q| q.iter().map(|p| p.out).collect());
                        layers.put(layer, level, x, y, m, |i, v| v[c + 1] = out[i]);
                    }
                    if m == 1 || level + 1 == LEVELS { break; }
                    d = halve(&d, m, |q| q.iter().sum::<f32>() * 0.25);
                    (m, level) = (m / 2, level + 1);
                }
            } else {
                p.home = [layer, x, y];
                let mut last = p.levels.last().unwrap().clone();
                let mut m = *n;
                for level in 0..LEVELS {
                    if level >= p.levels.len() {
                        last = halve(&last, m * 2, |q| Px { day: q.iter().map(|p| p.day).sum::<Vec3>() * 0.25, lamp: q.iter().map(|p| p.lamp).sum::<Vec3>() * 0.25, out: 0.0, far: 0.0 });
                    }
                    let q = p.levels.get(level).unwrap_or(&last);
                    layers.put(layer, level, x, y, m, |i, v| { let s = q[i].day + q[i].lamp; let c = (s / p.top).clamp(Vec3::ZERO, Vec3::ONE); *v = [c.x.sqrt(), c.y.sqrt(), c.z.sqrt(), (luminance(q[i].day) / luminance(s).max(1e-9)).clamp(0.0, 1.0)]; });
                    if m == 1 { break; }
                    m /= 2;
                }
            }
        }
    }
    // the file
    let n = layers.0.len();
    if n + n.div_ceil(3) > 16 {
        return Err(format!("{n} layers do not fit into one file"));
    }
    let mut planes = vec![vec![0f32; SHEET * SHEET]; 16];
    let mut id = vec![[0u16; 4]; SHEET * SHEET];
    for (i, layer) in layers.0.iter().enumerate() {
        for (level, px) in layer.iter().enumerate() {
            let (image, x, y) = home(i, level, n);
            let w = SIDE >> level;
            for (j, v) in px.iter().enumerate() {
                let o = (y + j / w) * SHEET + x + j % w;
                (0..4).for_each(|c| planes[image * 4 + c][o] = v[c]);
                let (tx, ty) = (j % w << level, j / w << level);
                id[o][image] = 1 + owner.iter().position(|q| q.0 == i && tx >= q.1 && ty >= q.2 && tx < q.1 + q.3 && ty < q.2 + q.3).map_or(0, |k| (k * LEVELS + level.min(4) + 1) as u16);
            }
        }
    }
    let mut names = std::collections::HashMap::new();
    let charts: Vec<u16> = id.iter().map(|k| if *k == [0; 4] { 0 } else { let next = names.len() as u16 + 1; *names.entry(*k).or_insert(next) }).collect();
    let map = lm_codec::Map { size: SHEET, charts, base: SHEET, planes };
    let weight = [1.0, 1.0, 1.0, 0.7].repeat(4);
    let parts = lm_codec::encode(&map, &lm_codec::Settings { step: args.or("step", 0.03)?, weight: &weight });
    let back = lm_codec::decode(&[&parts[0]]).ok_or("cannot be decoded")?;
    let error = back.planes().iter().zip(&map.planes).map(|(a, b)| a.iter().zip(b).map(|(a, b)| ((a - b) as f64).powi(2)).sum::<f64>()).sum::<f64>() / (16 * SHEET * SHEET) as f64;
    std::fs::create_dir_all(&out).map_err(|e| e.to_string())?;
    let file = format!("{}.lm", a.level);
    std::fs::write(out.join(&file), &parts[0]).map_err(|e| e.to_string())?;
    // where everything is
    let round = |v: f32| -> f64 { if v == 0.0 { 0.0 } else { let k = 10f64.powi(3 - (v.abs() as f64).log10().floor() as i32); (v as f64 * k).round() / k } };
    // the channels differ in brightness and hardly in tone
    let tone = |d: &[Vec3; 12]| { let s = d.iter().zip(weigh).map(|(v, w)| *v * w).sum::<Vec3>(); s / luminance(s).max(1e-9) };
    let v = json!({
        "side": SIDE, "levels": LEVELS, "sheet": SHEET, "reach": REACH, "sharp": SHARP, "file": file, "layers": n,
        "rooms": rooms.iter().enumerate().map(|(i, r)| { let (lo, hi) = r.bounds(); let own: Vec<&Probe> = list.iter().filter(|p| p.room == i).collect(); json!({ "id": r.id, "office": r.office, "box": ([lo.x, lo.y, hi.x, hi.y].map(round)), "area": round(r.area), "h": round(high[i]), "probes": [list.iter().position(|p| p.room == i).unwrap_or(0), own.len()] }) }).collect::<Vec<_>>(),
        "probes": list.iter().map(|p| json!({ "at": ([p.at.x, p.at.y, p.up].map(round)), "size": p.size, "top": round(p.top), "px": p.home, "far": p.far, "open": rooms[p.room].office.is_none(), "day": p.day.iter().map(|v| round(luminance(*v))).collect::<Vec<_>>(), "tone": (tone(&p.day).to_array().map(round)) })).collect::<Vec<_>>(),
    });
    std::fs::write(out.join(format!("{}.json", a.level)), serde_json::to_string(&v).unwrap()).map_err(|e| e.to_string())?;
    // how much room the storeys need on the graphics card
    let index = out.join("probes.json");
    let mut all = json_file(&index).unwrap_or(json!({}));
    all[&a.level] = json!(n);
    std::fs::write(&index, serde_json::to_string(&all).unwrap()).map_err(|e| e.to_string())?;
    println!("{}: {} probes, {n} layers, {} bytes, error {:.4}", a.level, list.len(), parts[0].len(), error.sqrt());
    if args.flag("png") {
        let show = back.planes();
        for i in 0..4 {
            let q: Vec<u8> = (0..SHEET * SHEET).flat_map(|o| [0, 1, 2].map(|c| (show[i * 4 + c][o].clamp(0.0, 1.0) * 255.0) as u8)).collect();
            write_png(&out.join(format!("{}_{i}.png", a.level)), SHEET, SHEET, &q)?;
        }
    }
    Ok(())
}
