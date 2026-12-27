//! `rt-bake rooms`: what is painted on the light models of the upper storeys that phones show behind the glass (pipeline/rooms/rooms.py makes the list of planes and packs the result).
//! Every texel of a plane looks straight through the furnished storey and takes the light of the first surface it meets: walls, floors and ceilings from the finished light maps, furniture traced on the spot.
//! In: `--planes list.json`, frame B, heights above the floor of the storey: `[{ "o": corner, "u": edge, "v": edge, "n": [across, up], "from": metres in front of the plane, "to": metres behind it, "cut": true }]`.
//! `cut`: what is missed stays empty, and only surfaces between `from` and `to` count. Out: `--o file`, per texel 7 x f32: light for a sky of 1 kilonit, light of the lamps at full power, share that was hit.
use crate::args::Args;
use crate::bake::{self, Stage, LAMPS};
use crate::project::*;
use crate::view::{Baked, Lit, Moment, Seen, Volume};
use rt_core::bsdf::Bsdf;
use rt_core::bvh::Ray;
use rt_core::integrator::{Contact, Known, Options, Source, Visitor, World};
use rt_core::material::{flag, Lamps};
use rt_core::math::*;
use rt_core::par;
use rt_core::sampler::Sampler;
use rt_core::sky::Env;
use std::f32::consts::FRAC_1_PI;
use std::path::{Path, PathBuf};

/// Illuminance of the sun on a clear day for a sky of 1 kilonit, spread over the hours of the light maps
const SUN: f32 = 20.0 / 7.0;

/// Sums over the rays of a texel: finished light (day, lamps); for furniture the light that arrives, the reflectance, place and normal
#[derive(Clone, Copy, Default)]
struct Texel {
    known: [Vec3; 2],
    hits: f32,
    e: [Vec3; 2],
    traced: f32,
    albedo: Vec3,
    p: Vec3,
    normal: Vec3,
}
struct Plane {
    o: Vec3,
    u: Vec3,
    v: Vec3,
    n: [usize; 2],
    from: f32,
    to: f32,
    cut: bool,
}
/// Light that arrives at a piece of furniture, split into day and lamps. What a ray finds is known: its light is in the finished light map or in the volume, so no path is longer than one step
struct Split<'a> {
    day: &'a Lit<'a>,
    e: [Vec3; 2],
}
impl Visitor for Split<'_> {
    fn light(&mut self, s: Source, _: u32, v: Vec3) {
        match s {
            Source::Sky(_) => self.e[0] += v,
            Source::Sun(_) => {} // it moves
            Source::Lamp { channel, .. } => if self.day.st.group[channel as usize & 7].is_some() { self.e[1] += v },
        }
    }
    fn surface(&mut self, c: &Contact) -> Known {
        let (f, l) = (c.surface, self.day);
        let (k, t) = match l.st.scene.lightmap_uv(f.inst, f.prim, f.bary).filter(|_| c.front) {
            Some(uv) => { let k = l.maps.read(uv); (k, l.maps.tint[0].lerp(l.maps.tint[1], k[15])) }
            None => { let (v, n) = (l.vol.unwrap(), if c.front { f.ng } else { -f.ng }); let k = v.read(f.p + n * 0.1, n); (std::array::from_fn(|i| if i < 15 { k[i] } else { 0.0 }), v.tint) }
        };
        let w = c.weight * c.albedo * FRAC_1_PI;
        self.e[0] += w * l.m.day(&k) * t;
        self.e[1] += w * vec3(k[12], k[13], k[14]);
        Known::Everything
    }
}
/// First surface that faces the ray, behind any glass
fn look(st: &Stage, p: Vec3, d: Vec3, mut left: f32, spread: f32) -> Result<Seen, Vec3> {
    let (mut r, mut tr) = (Ray::new(p, d), Vec3::ONE);
    for _ in 0..24 {
        let hit = st.scene.closest(&r);
        if !hit.is_hit() || hit.t > left {
            return Err(tr);
        }
        left -= hit.t;
        let f = st.scene.surface(&hit);
        let m = st.scene.material(hit.inst, hit.prim);
        let c = -f.ng.dot(d);
        if let Some(g) = &m.glass {
            if !(f.closed && c < 0.0) {
                tr *= g.rt(c.abs(), c > 0.0).1;
            }
        } else if c > 0.0 || m.flags & (flag::TWO_SIDED | flag::FOLIAGE) != 0 {
            let flip = |v: Vec3| if c > 0.0 { v } else { -v };
            let (q, _) = st.scene.params(&f, flip(f.ns), spread);
            let b = Bsdf::new(&q, flip(f.ns), flip(f.ng), -d);
            return Ok(Seen { through: tr, p: f.p, sp: f.shadow_p, n: flip(f.ns), err: f.err, albedo: b.diffuse_albedo() + b.specular_albedo() * 0.6, own: st.scene.emission(f.mat, f.office, c > 0.0), uv: st.scene.lightmap_uv(hit.inst, hit.prim, f.bary).filter(|_| c > 0.0), office: f.office > 0 });
        }
        // the inside of a cupboard, the back of a leaf of a door
        r = Ray::new(offset_origin(f.p, d, f.err), d);
    }
    Err(Vec3::ZERO)
}

pub fn rooms(args: &Args) -> Result<(), String> {
    bake::threads(args)?;
    let (a, variant, _) = bake::load(args)?;
    let dir = PathBuf::from(args.text("bake").ok_or("--bake folder with manifest.json")?);
    let maps = Baked::load(&dir, &a.level, &variant, "high")?;
    let vol = Volume::load(&dir, &a.level)?;
    let mut st = Stage::new(&a, &variant, args.text("geo").map(Path::new), true)?;
    LAMPS.iter().for_each(|n| st.scene.lamps.0[Lamps::index(n.0).unwrap()] = 1.0);
    let ffl = crate::atlas::storey(&a.level)?.1;
    let list = json(Path::new(args.text("planes").ok_or("--planes list.json")?))?;
    let v3 = |v: &serde_json::Value| { let n = nums(v); vec3(n[0], n[1], n[2]) };
    let planes: Vec<Plane> = list.as_array().ok_or("--planes: no list")?.iter().map(|p| Plane { o: v3(&p["o"]) + vec3(0.0, 0.0, ffl), u: v3(&p["u"]), v: v3(&p["v"]), n: { let n = nums(&p["n"]); [n[0] as usize, n[1] as usize] }, from: p["from"].as_f64().unwrap_or(0.05) as f32, to: p["to"].as_f64().unwrap_or(0.3) as f32, cut: p["cut"] == true }).collect();
    let (aa, spp): (u32, u32) = (args.or("aa", 4)?, args.or("spp", 48)?);
    let none = || Env::new(&(|_: Vec3| Vec3::ZERO), vec![], rt_core::sky::EnvOptions { height: 16, ..Default::default() });
    let day = Lit { st: &st, maps: &maps, vol: Some(&vol), m: Moment { low: [Vec3::ONE; 4], zenith: Vec3::ONE, sun: [Vec3::splat(SUN); 7], env: none() }, lamps: [0.0; 3], white: false };
    let night = Lit { st: &st, maps: &maps, vol: Some(&vol), m: Moment { low: [Vec3::ZERO; 4], zenith: Vec3::ZERO, sun: [Vec3::ZERO; 7], env: none() }, lamps: [1.0; 3], white: false };
    let world = World { scene: &st.scene, lights: &st.lights, env: &st.env };
    let o = Options { max_bounces: 2, direct_lamps: true, ..bake::options(2) };
    let out = PathBuf::from(args.text("o").unwrap_or("rooms.bin"));
    let mut file = std::io::BufWriter::new(std::fs::File::create(&out).map_err(|e| e.to_string())?);
    let start = std::time::Instant::now();
    let (mut texels, mut traced) = (0usize, 0usize);
    for (k, p) in planes.iter().enumerate() {
        let n = p.u.cross(p.v).normalize();
        let (pu, pv, d) = (b_to_world(p.u) - b_to_world(Vec3::ZERO), b_to_world(p.v) - b_to_world(Vec3::ZERO), (b_to_world(-n) - b_to_world(Vec3::ZERO)).normalize());
        let org = b_to_world(p.o + n * p.from);
        let size = p.u.length() / p.n[0] as f32;
        let mut px: Vec<Texel> = par::map(p.n[0] * p.n[1], |i| {
            let (x, y) = (i % p.n[0], i / p.n[0]);
            let mut out = Texel::default();
            for s in 0..aa {
                let mut sm = Sampler::pixel(x as u32, y as u32, s, aa.next_power_of_two().trailing_zeros(), k as u32 + 11);
                let j = sm.next_2d();
                let q = org + pu * ((x as f32 + j.x) / p.n[0] as f32) + pv * ((y as f32 + j.y) / p.n[1] as f32);
                match look(&st, q, d, if p.cut { p.from + p.to } else { 60.0 }, size) {
                    Ok(f) if f.uv.is_some() || spp == 0 => {
                        out.known[0] += day.shade(&f, &mut sm);
                        out.known[1] += night.shade(&f, &mut sm);
                    }
                    Ok(f) => {
                        let mut e = Split { day: &day, e: [Vec3::ZERO; 2] };
                        let n = (spp / aa).max(1);
                        for t in 0..n {
                            world.irradiance(f.p, f.n, f.err + 1e-4, &mut Sampler::pixel(x as u32, y as u32, s * n + t, spp.next_power_of_two().trailing_zeros(), k as u32 + 101), &o, &mut e);
                        }
                        out.e.iter_mut().zip(e.e).for_each(|(a, b)| *a += b / n as f32);
                        (out.traced, out.p, out.normal) = (out.traced + 1.0, out.p + f.p, out.normal + f.n);
                        out.albedo += f.through * f.albedo * FRAC_1_PI;
                        out.known[1] += f.through * f.own;
                    }
                    // out of a window on the other side of the house: the sky there
                    Err(tr) if !p.cut => out.known[0] += tr,
                    Err(_) => continue,
                }
                out.hits += 1.0;
            }
            out
        });
        // the light of neighbouring places on the same side of the same thing belongs together: mean over 7 x 7 texels
        let (w, h) = (p.n[0] as i32, p.n[1] as i32);
        let even: Vec<[Vec3; 2]> = par::map(px.len(), |i| {
            let t = &px[i];
            if t.traced == 0.0 {
                return [Vec3::ZERO; 2];
            }
            let (at, n) = (t.p / t.traced, t.normal.normalize_or_zero());
            let (mut sum, mut all) = ([Vec3::ZERO; 2], 0.0);
            for (dx, dy) in (0..49).map(|k| (k % 7 - 3, k / 7 - 3)) {
                let (x, y) = (i as i32 % w + dx, i as i32 / w + dy);
                if x < 0 || y < 0 || x >= w || y >= h {
                    continue;
                }
                let q = &px[(y * w + x) as usize];
                if q.traced > 0.0 {
                    let g = (-(q.p / q.traced - at).length_squared() / 0.03).exp() * n.dot(q.normal.normalize_or_zero()).max(0.0).powi(6) + if dx == 0 && dy == 0 { 0.05 } else { 0.0 };
                    sum.iter_mut().zip(q.e).for_each(|(a, b)| *a += b * g);
                    all += g * q.traced;
                }
            }
            sum.map(|s| s / all.max(1e-6))
        });
        px.iter_mut().zip(even).for_each(|(p, e)| p.known.iter_mut().zip(e).for_each(|(k, e)| *k += e * p.albedo));
        texels += px.len();
        traced += px.iter().filter(|p| p.traced > 0.0).count();
        let px: Vec<([f32; 7], ())> = px.iter().map(|p| { let w = 1.0 / p.hits.max(1.0); let (a, b) = (p.known[0] * w, p.known[1] * w); ([a.x, a.y, a.z, b.x, b.y, b.z, p.hits / aa as f32], ()) }).collect();
        for p in &px {
            std::io::Write::write_all(&mut file, bytemuck::cast_slice(&p.0)).map_err(|e| e.to_string())?;
        }
    }
    println!("{}: {} planes, {:.2} million texels, {:.2} of them with traced light, {:.0} s", a.level, planes.len(), texels as f32 / 1e6, traced as f32 / 1e6, start.elapsed().as_secs_f32());
    st.warnings.iter().take(3).for_each(|w| println!("  {w}"));
    Ok(())
}
