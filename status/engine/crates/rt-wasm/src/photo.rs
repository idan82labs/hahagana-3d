//! Browser bindings of rt-core: scene from plain arrays or GLB bytes, sky picture, lamps, tiles, denoiser. One thread per instance and no shared memory, so it
//! also works without cross-origin isolation: every worker owns a `Tracer`, renders tiles and posts the sums; the page adds them up (src/rt/photo.js).
//!
//! Arrays from the page are in world axes (three.js: metres, y up); functions that say so take the building frame B (CONTRACT section 1).
use rt_core::bvh::Ray;
use rt_core::camera::Camera;
use rt_core::denoise::{denoise, denoise_film, Guides, Settings};
use rt_core::film::Film;
use rt_core::glass::{Glass, Pane};
use rt_core::glb;
use rt_core::integrator::{FirstHit, Options, Source, Visitor, World};
use rt_core::light::Lights;
use rt_core::material::{Lamps, MaterialTable};
use rt_core::math::*;
use rt_core::sampler::Sampler;
use rt_core::scene::{BuildOptions, Instance, Look, Mesh, Scene, SceneBuilder, Vertex};
use rt_core::sky::{solar, Env, EnvOptions, Sun};
use rt_core::testscene::{self, RaySets};
use rt_core::texture::{Image, Map, Texture, TextureLoader};
use rt_core::tonemap;
use std::cell::RefCell;
use std::collections::HashMap;
use std::f32::consts::{FRAC_PI_2, PI, TAU};
use wasm_bindgen::prelude::*;

type Res<T> = Result<T, JsError>;
fn err(e: impl std::fmt::Display) -> JsError {
    JsError::new(&e.to_string())
}
fn v3(a: &[f32]) -> Res<Vec3> {
    if a.len() < 3 { Err(err("expected x, y, z")) } else { Ok(vec3(a[0], a[1], a[2])) }
}

/// Decoded texture maps handed over by the page. Every map is given away once: the material table keeps the only copy.
#[derive(Default)]
struct Handed(RefCell<HashMap<(String, &'static str), Vec<Image>>>);
impl TextureLoader for Handed {
    fn load(&self, set: &str, map: Map) -> Option<Vec<Image>> {
        self.0.borrow_mut().remove(&(set.to_string(), map.file_stem()))
    }
}

/// Everything far away in one picture: sky, clouds, skyline. RGB9E5; row 0 looks straight down, half of the rows lie within `BAND` of the horizon;
/// column 0 starts at +x and goes round over +z.
struct Far {
    w: usize,
    h: usize,
    px: Vec<u32>,
    scale: f32,
}
const BAND: f32 = 12.0 * PI / 180.0;
impl Far {
    #[inline]
    fn texel(&self, i: usize) -> Vec3 {
        let p = self.px[i];
        vec3((p & 511) as f32, (p >> 9 & 511) as f32, (p >> 18 & 511) as f32) * f32::from_bits(((p >> 27) + 103) << 23)
    }
    /// azimuth and elevation, bilinear
    #[inline]
    fn look(&self, az: f32, el: f32) -> Vec3 {
        let a = el.abs();
        let t = if a < BAND { 0.5 * a / BAND } else { 0.5 + 0.5 * (a - BAND) / (FRAC_PI_2 - BAND) };
        let y = ((0.5 + 0.5 * t.copysign(el)) * self.h as f32 - 0.5).clamp(0.0, self.h as f32 - 1.001);
        let x = (az / TAU).rem_euclid(1.0) * self.w as f32 - 0.5;
        let (xf, yf) = (x.floor(), y.floor());
        let (fx, fy) = (x - xf, y - yf);
        let x0 = if xf < 0.0 { self.w - 1 } else { (xf as usize).min(self.w - 1) };
        let x1 = if x0 + 1 == self.w { 0 } else { x0 + 1 };
        let r = yf as usize * self.w;
        ((self.texel(r + x0) * (1.0 - fx) + self.texel(r + x1) * fx) * (1.0 - fy) + (self.texel(r + self.w + x0) * (1.0 - fx) + self.texel(r + self.w + x1) * fx) * fy) * self.scale
    }
    #[inline]
    fn at(&self, d: Vec3) -> Vec3 {
        self.look(fast_atan2(d.z, d.x), fast_atan2(d.y, (d.x * d.x + d.z * d.z).sqrt()))
    }
    /// mean over a square of `size` radians, never quite black: the integrator skips directions without light
    fn mean(&self, d: Vec3, size: f32) -> Vec3 {
        const N: [usize; 2] = [4, 12];
        let (az, el) = (fast_atan2(d.z, d.x), fast_atan2(d.y, (d.x * d.x + d.z * d.z).sqrt()));
        let mut s = Vec3::ZERO;
        for j in 0..N[1] {
            for i in 0..N[0] {
                let f = |k: usize, n: usize| ((k as f32 + 0.5) / n as f32 - 0.5) * size;
                s += self.look(az + f(i, N[0]), (el + f(j, N[1])).clamp(-FRAC_PI_2, FRAC_PI_2));
            }
        }
        (s / (N[0] * N[1]) as f32).max(Vec3::splat(1e-7))
    }
}

/// Values per pixel of `tile` and `finish`, sums over the samples:
/// 0-2 radiance · 3 number of samples · 4-6 odd samples only · 7 squared luminance · 8-10 albedo · 11-13 normal · 14 distance · 15 samples that hit something ·
/// 16-18 share of what lies behind the scene (sky seen directly or through glass; not part of the radiance)
const LANES: usize = 19;

/// One camera path
struct Shot<'a> {
    env: &'a Env,
    far: Option<&'a Far>,
    /// the sky as a source of light, if it differs from the visible one; share of the light found next that goes by it
    lamp: Option<&'a Far>,
    lit: Vec3,
    /// how much of it panes mirror: all by day, nothing after sunset
    pane: f32,
    /// keep the directly visible sky apart
    split: bool,
    sum: Vec3,
    back: Vec3,
    albedo: Vec3,
    normal: Vec3,
    dist: f32,
    best: f32,
    direct: bool,
}
impl Visitor for Shot<'_> {
    #[inline(always)]
    fn sorts(&self) -> bool {
        self.lamp.is_some()
    }
    #[inline(always)]
    fn pane(&self) -> f32 {
        self.pane
    }
    #[inline(always)]
    fn lit(&mut self, share: Vec3) {
        self.lit = share;
    }
    #[inline(always)]
    fn light(&mut self, src: Source, bounces: u32, v: Vec3) {
        match src {
            Source::Sky(d) => {
                let direct = bounces == 0 && self.split;
                if let Some(f) = self.far {
                    // the integrator works with a coarse table of the sky; put the sharp picture in its place
                    let share = v / self.env.radiance(d).max(Vec3::splat(1e-12));
                    if direct { self.back += share } else { self.sum += share * match self.lamp { Some(l) => f.at(d) * (Vec3::ONE - self.lit) + l.at(d) * self.lit, None => f.at(d) } }
                } else if direct {
                    self.back += v / self.env.radiance(d).max(Vec3::splat(1e-12));
                } else {
                    self.sum += v;
                }
                self.direct = direct;
            }
            Source::Sun(_) if bounces == 0 && self.split => {}
            _ => self.sum += v,
        }
    }
    #[inline(always)]
    fn first(&mut self, f: &FirstHit) {
        let w = luminance(f.weight);
        if !f.distance.is_finite() {
            if !std::mem::take(&mut self.direct) {
                self.albedo += f.weight; // sky in a mirror
            }
            return;
        }
        self.albedo += f.weight * f.albedo;
        self.normal += f.normal * w;
        if w > self.best {
            (self.best, self.dist) = (w, f.distance);
        }
    }
}

#[wasm_bindgen]
pub struct Tracer {
    builder: SceneBuilder,
    textures: Handed,
    scene: Option<Scene>,
    lights: Lights,
    env: Env,
    far: Option<Far>,
    lamp: Option<Far>,
    pane: f32,
    cam: Camera,
    film: Film,
    options: Options,
    /// material row of the page -> material
    rows: Vec<u16>,
    split: bool,
}

#[wasm_bindgen]
impl Tracer {
    /// `materials`: text of data/materials.json or a table of the same form
    #[wasm_bindgen(constructor)]
    pub fn new(materials: &str) -> Res<Tracer> {
        Ok(Tracer {
            builder: SceneBuilder::new(MaterialTable::from_json(materials).map_err(err)?),
            textures: Handed::default(),
            scene: None,
            lights: Lights::from_list(vec![]),
            env: Env::at_time(12.65, EnvOptions { height: 64, ..Default::default() }),
            far: None,
            lamp: None,
            pane: 0.0,
            cam: Camera::look_at(Vec3::ZERO, Vec3::NEG_Z, 50.0, 1, 1),
            film: Film::new(1, 1),
            options: Options::default(),
            rows: vec![],
            split: false,
        })
    }

    // ----------------------------------------------------------------------------------------- scene from the page's arrays
    /// Names of the material rows used by `add_mesh`, one per line
    pub fn set_rows(&mut self, names: &str) {
        self.rows = names.lines().map(|n| self.builder.materials.resolve(n, None)).collect();
    }
    /// Turns a row into glass. `v`: reflectance outside, reflectance room side, transmittance, colour of an opaque panel behind it (three numbers each), ghost, coated (0 | 1), tilt, bow, wave,
    /// frosted marking (0 none, 1 dots, 2 lines, 3 band; may be missing)
    pub fn set_glass(&mut self, row: usize, v: &[f32]) -> Res<()> {
        let k = *self.rows.get(row).ok_or_else(|| err("no such row"))? as usize;
        if v.len() < 17 {
            return Err(err("17 numbers expected"));
        }
        let c = |i: usize| vec3(v[i], v[i + 1], v[i + 2]);
        self.builder.materials.list[k].glass = Some(Glass { r_front: c(0), r_back: c(3), t: c(6), backing: c(9), ghost: v[12], coated: v[13] > 0.5, tilt: v[14], bow: v[15], wave: v[16], mark: v.get(17).map_or(0, |m| *m as u8) });
        Ok(())
    }
    /// `verts`: 8 words per vertex as in `rt_core::scene::Vertex` (position, octahedral normal, uv, tint, office | (1 + pane) << 12); `tris`: 3 indices each, `mats`: row per
    /// triangle, `panes`: width, height, random number, kind
    pub fn add_mesh(&mut self, verts: &[u32], tris: &[u32], mats: &[u16], panes: &[f32]) -> Res<u32> {
        const W: usize = size_of::<Vertex>() / 4;
        if verts.len() % W != 0 || tris.len() != mats.len() * 3 {
            return Err(err("array lengths do not fit"));
        }
        let mut m = Mesh { name: String::new(), verts: vec![Vertex::default(); verts.len() / W], ..Default::default() };
        bytemuck::cast_slice_mut::<Vertex, u32>(&mut m.verts).copy_from_slice(verts);
        let n = m.verts.len() as u32;
        m.tris = tris.chunks_exact(3).map(|t| [t[0], t[1], t[2]]).collect();
        if m.tris.iter().flatten().any(|&i| i >= n) {
            return Err(err("vertex index out of range"));
        }
        m.mat = mats.iter().map(|&r| self.rows.get(r as usize).copied()).collect::<Option<Vec<u16>>>().ok_or_else(|| err("no such material row"))?;
        m.panes = panes.chunks_exact(4).map(|p| Pane { w: p[0], h: p[1], rnd: p[2], kind: p[3] as u8 }).collect();
        let k = m.panes.len() as u32;
        if m.verts.iter().any(|v| v.ext >> rt_core::scene::OFFICE_BITS > k) {
            return Err(err("pane index out of range"));
        }
        Ok(self.builder.add_mesh(m))
    }
    /// 14 numbers per copy: columns of the 3 x 4 matrix, variant (car colour), office (0 = as in the vertices)
    pub fn add_instances(&mut self, mesh: u32, items: &[f32]) {
        for i in items.chunks_exact(14) {
            let xf = Affine3A::from_cols(vec3(i[0], i[1], i[2]).into(), vec3(i[3], i[4], i[5]).into(), vec3(i[6], i[7], i[8]).into(), vec3(i[9], i[10], i[11]).into());
            self.builder.push(Instance { mesh, xf, variant: i[12] as u8, office: i[13] as u16 });
        }
    }
    /// Builds the hierarchies. Cut-out textures must be there already, the others may follow with `add_texture` and `textures_done`.
    /// `merge`: things that stand in the scene once become one mesh; that takes about twice the memory while it is built
    pub fn make(&mut self, merge: bool) {
        let mut b = std::mem::take(&mut self.builder);
        let used = b.used_materials();
        let cut: Vec<bool> = b.materials.list.iter().zip(&used).map(|(m, &u)| u && m.alpha_test > 0.0).collect();
        b.materials.load_textures(&self.textures, |i| cut[i]);
        self.scene = Some(b.build(BuildOptions { merge, ..Default::default() }));
    }
    /// Hands the textures that arrived since `make` to the materials
    pub fn textures_done(&mut self) {
        if let Some(s) = &mut self.scene {
            let open: Vec<bool> = s.materials.list.iter().map(|m| m.tex.is_none()).collect();
            s.materials.load_textures(&self.textures, |i| open[i]);
        }
        self.textures = Handed::default();
    }
    /// The additions of the app's shader (`Look`): `noise` = macroNoise(n, n) of src/render/mat_textures.js, `wet` 0..1; plants take their tint from the instance's variant
    pub fn set_look(&mut self, n: usize, noise: &[u8], wet: f32) -> Res<()> {
        let px: Vec<[u8; 4]> = noise.chunks_exact(4).map(|c| [c[0], c[1], c[2], c[3]]).collect();
        let noise = Texture::new(vec![Image { w: n, h: n, px }], Map::Arh).ok_or_else(|| err("wrong number of pixels"))?;
        if let Some(s) = &mut self.scene {
            s.look = Some(Look { noise, wet });
        }
        Ok(())
    }
    /// The sky as surfaces are lit by it (same layout, any size), after `set_sky`; pane: how much of it panes mirror instead of the visible one (0..1)
    pub fn set_lamp_sky(&mut self, w: usize, h: usize, px: &[u32], scale: f32, pane: f32) -> Res<()> {
        if px.len() != w * h || w < 2 || h < 2 {
            return Err(err("wrong number of pixels"));
        }
        self.lamp = Some(Far { w, h, px: px.to_vec(), scale });
        self.pane = pane;
        Ok(())
    }
    /// Sky, clouds and skyline as one picture (see `Far`), its scale, and the sun: direction towards it and illuminance in kilolux (0 = none)
    pub fn set_sky(&mut self, w: usize, h: usize, px: &[u32], scale: f32, sun_dir: &[f32], sun_e: &[f32]) -> Res<()> {
        if px.len() != w * h || w < 2 || h < 2 {
            return Err(err("wrong number of pixels"));
        }
        let far = Far { w, h, px: px.to_vec(), scale };
        let e = v3(sun_e)?;
        let suns = if max3(e) > 1e-7 { vec![Sun::new(v3(sun_dir)?, e)] } else { vec![] };
        const ROWS: usize = 256;
        self.env = Env::new(&|d: Vec3| far.mean(d, PI / ROWS as f32), suns, EnvOptions { height: ROWS, below_horizon: 0.3, compensate: true });
        self.far = Some(far);
        self.lamp = None;
        Ok(())
    }
    /// Dimmers 0..1 of the eight lamp channels and of every office
    pub fn set_lamps(&mut self, channels: &[f32], offices: &[f32]) -> Res<()> {
        let s = self.scene.as_mut().ok_or_else(|| err("call make first"))?;
        s.lamps = Lamps(channels.try_into().map_err(|_| err("eight channels expected"))?);
        s.office_dim = offices.to_vec();
        self.lights = Lights::new(s);
        Ok(())
    }
    /// Camera of three.js: `matrixWorld` and `projectionMatrix` (a shifted lens is part of it). `aperture`: lens radius in metres, 0 = everything sharp; `focus`: distance of
    /// the sharp plane along the view axis. `split`: directly visible sky goes to the lanes 16-18 instead of the radiance
    #[allow(clippy::too_many_arguments)]
    pub fn set_view(&mut self, world: &[f32], proj: &[f32], width: u32, height: u32, aperture: f32, focus: f32, split: bool) -> Res<()> {
        if world.len() != 16 || proj.len() != 16 || proj[5] <= 0.0 {
            return Err(err("two 4 x 4 matrices expected"));
        }
        let c = |i: usize| vec3(world[i * 4], world[i * 4 + 1], world[i * 4 + 2]);
        let mut cam = Camera::look_at(c(3), c(3) + Vec3::NEG_Z, 2.0 * (1.0 / proj[5]).atan().to_degrees(), width.max(1), height.max(1));
        cam.axes = [c(0).normalize(), c(1).normalize(), -c(2).normalize()];
        cam.shift = vec2(proj[8], proj[9]);
        (cam.aperture, cam.focus) = (aperture, focus.max(0.01));
        self.cam = cam;
        self.split = split;
        Ok(())
    }
    /// The samples `first..first + count` of a rectangle, `LANES` sums per pixel. `div`: 1 = full resolution, 4 = a quarter in each direction
    #[allow(clippy::too_many_arguments)]
    pub fn tile(&self, x0: u32, y0: u32, x1: u32, y1: u32, div: u32, first: u32, count: u32, log2_spp: u32) -> Res<Vec<f32>> {
        let scene = self.scene.as_ref().ok_or_else(|| err("call make first"))?;
        let (world, cam) = (World { scene, lights: &self.lights, env: &self.env }, self.small(div));
        let spread = cam.spread();
        let mut out = vec![0f32; ((x1 - x0) * (y1 - y0)) as usize * LANES];
        let mut px = out.chunks_exact_mut(LANES);
        for y in y0..y1 {
            for x in x0..x1 {
                let p = px.next().unwrap();
                for i in first..first + count {
                    let mut q = Sampler::pixel(x, y, i, log2_spp, div);
                    let (u, l) = (q.next_2d(), if cam.aperture > 0.0 { q.next_2d() } else { Vec2::ZERO });
                    let mut r = Shot { env: &self.env, far: self.far.as_ref(), lamp: self.lamp.as_ref(), lit: Vec3::ZERO, pane: self.pane, split: self.split, sum: Vec3::ZERO, back: Vec3::ZERO, albedo: Vec3::ZERO, normal: Vec3::ZERO, dist: 0.0, best: -1.0, direct: false };
                    world.trace(cam.ray(x, y, u, l), spread, &mut q, &self.options, &mut r);
                    let mut add = |k: usize, v: Vec3| {
                        p[k] += v.x;
                        p[k + 1] += v.y;
                        p[k + 2] += v.z;
                    };
                    add(0, r.sum);
                    if i & 1 == 1 {
                        add(4, r.sum);
                    }
                    add(8, r.albedo);
                    add(11, r.normal);
                    add(16, r.back);
                    p[3] += 1.0;
                    p[7] += sq(luminance(r.sum));
                    if r.best >= 0.0 {
                        p[14] += r.dist;
                        p[15] += 1.0;
                    }
                }
            }
        }
        Ok(out)
    }
    fn small(&self, div: u32) -> Camera {
        let d = div.max(1);
        self.cam.resized(self.cam.width.div_ceil(d), self.cam.height.div_ceil(d))
    }
    /// Averages of a block of sums whose upper left pixel is (x, y): 8 values per pixel of the inner rectangle `crop` (x0, y0, x1, y1 inside the block) = radiance,
    /// distance of the first surface (0 = none), share of the background (three colours), share of the samples that hit something. `radius` > 0: radiance denoised
    /// with this search radius; the block should then be 10 to 20 pixels larger than the crop
    #[allow(clippy::too_many_arguments)]
    pub fn finish(&self, x: u32, y: u32, w: usize, h: usize, div: u32, film: &[f32], crop: &[u32], radius: usize, passes: u32) -> Res<Vec<f32>> {
        if film.len() != w * h * LANES || crop.len() != 4 || crop[2] as usize > w || crop[3] as usize > h {
            return Err(err("array lengths do not fit"));
        }
        let px = |i: usize| &film[i * LANES..(i + 1) * LANES];
        let v = |p: &[f32], k: usize| vec3(p[k], p[k + 1], p[k + 2]);
        let color: Vec<Vec3> = if radius == 0 {
            (0..w * h).map(|i| { let p = px(i); v(p, 0) / p[3].max(1.0) }).collect()
        } else {
            let cam = self.small(div);
            let n = w * h;
            let (mut halves, mut var, mut base) = ([vec![Vec3::ZERO; n], vec![Vec3::ZERO; n]], vec![0f32; n], vec![Vec3::ZERO; n]);
            let (mut albedo, mut normal, mut pos, mut tol) = (vec![Vec3::ZERO; n], vec![Vec3::ZERO; n], vec![Vec3::ZERO; n], vec![0f32; n]);
            for i in 0..n {
                let p = px(i);
                let k = p[3].max(1.0);
                albedo[i] = v(p, 8) / k;
                normal[i] = v(p, 11) / k;
                base[i] = albedo[i].max(Vec3::splat(0.02));
                let (sum, half) = (v(p, 0), v(p, 4));
                let odd = (k * 0.5).floor();
                let (a, b) = (half / odd.max(1.0), (sum - half) / (k - odd).max(1.0));
                halves[0][i] = if odd > 0.0 { a / base[i] } else { b / base[i] };
                halves[1][i] = b / base[i];
                // the halves see the gain from stratification, the sample variance is less noisy itself: take the middle (rt_core::film)
                let m = luminance(sum) / k;
                let within = (p[7] / k - m * m).max(0.0) / k;
                let between = 0.25 * sq(luminance(a) - luminance(b));
                var[i] = if k < 2.0 { m * m } else { 0.5 * within + 0.5 * between.min(within) } / sq(luminance(base[i]));
                let d = if p[15] > 0.0 { p[14] / p[15] } else { f32::INFINITY };
                pos[i] = cam.pos + cam.ray(x + (i % w) as u32, y + (i / w) as u32, vec2(0.5, 0.5), vec2(0.5, 0.5)).dir * d;
                tol[i] = (d * cam.spread() * 3.0).max(0.002);
            }
            let g = Guides { albedo: Some(&albedo), normal: Some(&normal), position: Some((&pos, &tol)), valid: None };
            let mut o = denoise(w, h, [&halves[0], &halves[1]], &var, &g, &Settings { radius, passes, ..Default::default() });
            o.iter_mut().zip(&base).for_each(|(c, b)| *c *= *b);
            o
        };
        let mut out = Vec::with_capacity((crop[2] - crop[0]) as usize * (crop[3] - crop[1]) as usize * 8);
        for j in crop[1] as usize..crop[3] as usize {
            for i in crop[0] as usize..crop[2] as usize {
                let (p, c) = (px(j * w + i), color[j * w + i]);
                let n = p[3].max(1.0);
                out.extend([c.x, c.y, c.z, if p[15] > 0.0 { p[14] / p[15] } else { 0.0 }, p[16] / n, p[17] / n, p[18] / n, p[15] / n]);
            }
        }
        Ok(out)
    }

    // ----------------------------------------------------------------------------------------- scene from files
    /// Uncompressed GLB (CONTRACT section 4). `items`: x, y, z, rot, scale, variant per instance, as in CONTRACT 3.6; empty = once, at the origin.
    pub fn add_glb(&mut self, data: &[u8], name: &str, lod: &str, items: &[f32]) -> Res<()> {
        let nodes = glb::parse(data, &mut self.builder.materials, |n, t| glb::wanted(lod, n, t)).map_err(err)?;
        let ids = glb::add_to(&mut self.builder, nodes, name);
        let once = [0.0, 0.0, 0.0, 0.0, 1.0, 0.0];
        for i in if items.is_empty() { &once } else { items }.chunks_exact(6) {
            for &mesh in &ids {
                self.builder.push(Instance { mesh, xf: placement(vec3(i[0], i[1], i[2]), i[3], i[4]), variant: i[5] as u8, office: 0 });
            }
        }
        Ok(())
    }
    /// RGBA8 pixels of one map (`albedo`, `normal`, `arh`) of a texture set or atlas. Sets that are not handed over use their average colour.
    pub fn add_texture(&mut self, set: &str, map: &str, w: usize, h: usize, rgba: &[u8]) -> Res<()> {
        let map = [Map::Albedo, Map::Normal, Map::Arh].into_iter().find(|m| m.file_stem() == map).ok_or_else(|| err("unknown map"))?;
        if rgba.len() != w * h * 4 {
            return Err(err("wrong number of pixels"));
        }
        self.textures.0.borrow_mut().insert((set.into(), map.file_stem()), vec![Image { w, h, px: rgba.chunks_exact(4).map(|c| [c[0], c[1], c[2], c[3]]).collect() }]);
        Ok(())
    }
    /// Hierarchies, light tree and sky for a local clock time in hours. Consumes everything added so far.
    pub fn build(&mut self, hours: f64) {
        self.make(true);
        self.textures_done();
        self.set_time(hours);
    }
    /// Moves the sun, switches the lamps accordingly and clears the image
    pub fn set_time(&mut self, hours: f64) {
        self.env = Env::at_time(hours, EnvOptions { height: 256, ..Default::default() });
        self.far = None;
        if let Some(s) = &mut self.scene {
            s.lamps = Lamps::auto(solar::sun(hours, &solar::SITE).elevation as f32);
            self.lights = Lights::new(s);
        }
        self.film.clear();
    }
    /// Building frame; `fov`: vertical, degrees. Clears the image.
    pub fn set_camera(&mut self, eye: &[f32], look: &[f32], fov: f32, width: u32, height: u32) -> Res<()> {
        self.cam = Camera::look_at(b_to_world(v3(eye)?), b_to_world(v3(look)?), fov, width.max(1), height.max(1));
        self.film = Film::new(self.cam.width as usize, self.cam.height as usize);
        Ok(())
    }
    /// `clamp`: limit in kilonits for light that arrives after a bounce (fireflies), 0 = off; what the camera sees directly is never limited.
    /// `roulette`: bounces after which dark paths may end early (0 = as usual)
    pub fn set_quality(&mut self, bounces: u32, clamp: f32, roulette: u32) {
        self.options = Options { max_bounces: bounces, clamp, rr_start: if roulette > 0 { roulette } else { Options::default().rr_start }, ..Default::default() };
    }

    // ----------------------------------------------------------------------------------------- whole image in this instance
    /// Add the samples `first..first + count` to a rectangle. `log2_spp`: planned total, for the distribution of the sample points.
    #[allow(clippy::too_many_arguments)]
    pub fn render(&mut self, x0: u32, y0: u32, x1: u32, y1: u32, first: u32, count: u32, log2_spp: u32) -> Res<()> {
        let scene = self.scene.as_ref().ok_or_else(|| err("call build first"))?;
        let w = World { scene, lights: &self.lights, env: &self.env };
        self.film.render_rect(&w, &self.cam, &self.options, x0..x1, y0..y1, first..first + count, log2_spp, 0);
        Ok(())
    }
    /// Raw sums, 16 floats per pixel (`rt_core::film::Pixel`: rgb + count first). Sums of several workers can simply be added.
    pub fn sums(&self) -> Vec<f32> {
        bytemuck::cast_slice(&self.film.px).to_vec()
    }
    /// Exposure that puts the image's key value to middle grey
    pub fn exposure(&self) -> f32 {
        tonemap::auto_exposure(&self.film.color(), 0.18, 0.0)
    }
    /// Tone-mapped RGBA8 for a canvas
    pub fn image(&self, exposure: f32, denoise: bool) -> Vec<u8> {
        let c = if denoise { denoise_film(&self.film, &self.cam, &Settings::default()) } else { self.film.color() };
        tonemap::to_srgb8(&c, exposure, true).chunks_exact(3).flat_map(|p| [p[0], p[1], p[2], 255]).collect()
    }
    /// First surface along a ray (building frame): distance, normal x, y, z, position x, y, z, instance, triangle; empty if there is none. `dir` must have length 1.
    pub fn cast(&self, org: &[f32], dir: &[f32], max: f32) -> Res<Vec<f32>> {
        let s = self.scene.as_ref().ok_or_else(|| err("call build first"))?;
        let h = s.closest(&Ray::segment(b_to_world(v3(org)?), b_to_world(v3(dir)?), max));
        if !h.is_hit() {
            return Ok(vec![]);
        }
        let q = s.surface(&h);
        let (n, p) = (world_to_b(q.ng), world_to_b(q.p));
        Ok(vec![h.t, n.x, n.y, n.z, p.x, p.y, p.z, h.inst as f32, h.prim as f32])
    }
    /// unique triangles, triangles with instances, bytes of the hierarchies, lamps, bytes of the textures
    pub fn stats(&self) -> Vec<f64> {
        let (a, b, _, c) = self.scene.as_ref().map_or((0, 0, 0, 0), |s| s.stats());
        let t: usize = self.scene.iter().flat_map(|s| &s.materials.sets).flat_map(|t| [&t.albedo, &t.normal, &t.arh]).flatten().map(|t| t.bytes()).sum();
        vec![a as f64, b as f64, c as f64, self.lights.list.len() as f64, t as f64]
    }
}
/// Same scene and rays as `rt-bake bench`
#[wasm_bindgen]
pub struct Bench {
    scene: Scene,
    rays: RaySets,
}
#[wasm_bindgen]
impl Bench {
    #[wasm_bindgen(constructor)]
    #[allow(clippy::new_without_default)]
    pub fn new() -> Bench {
        let (scene, cam) = testscene::benchmark(512, 288);
        let rays = testscene::ray_sets(&scene, &cam, testscene::SUN);
        Bench { scene, rays }
    }
    pub fn triangles(&self) -> usize {
        self.scene.stats().0
    }
    /// 0 = primary, 1 = incoherent, 2 = shadow
    pub fn count(&self, set: u32) -> usize {
        [&self.rays.primary, &self.rays.incoherent, &self.rays.shadow][set as usize % 3].len()
    }
    /// Trace a whole set; returns the number of rays that hit something
    pub fn run(&self, set: u32) -> usize {
        match set {
            0 => self.rays.primary.iter().filter(|r| self.scene.closest(r).is_hit()).count(),
            1 => self.rays.incoherent.iter().filter(|r| self.scene.closest(r).is_hit()).count(),
            _ => self.rays.shadow.iter().filter(|r| self.scene.transmittance(r) == Vec3::ZERO).count(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn rgb9e5(c: Vec3) -> u32 {
        let e = (max3(c).max(1e-9).log2().floor() as i32 + 1).clamp(-15, 16);
        let s = 2f32.powi(e - 9);
        let q = |v: f32| ((v / s).round() as u32).min(511);
        q(c.x) | q(c.y) << 9 | q(c.z) << 18 | ((e + 15) as u32) << 27
    }
    /// A box on a plane under a sky with a sharp skyline: the picture must not depend on how the sky is tabulated, and the background must sit where the sky is seen
    #[test]
    fn far_picture_and_background_share() {
        let (w, h) = (1024usize, 512usize);
        let sky = |az: f32, el: f32| if el < 0.05 + 0.03 * (az * 40.0).sin().signum() { vec3(0.4, 0.3, 0.2) } else { vec3(1.0, 1.5, 2.5) };
        let px: Vec<u32> = (0..w * h)
            .map(|i| {
                let (x, t) = ((i % w) as f32 + 0.5, (i / w) as f32 + 0.5);
                let t = 2.0 * t / h as f32 - 1.0;
                let a = t.abs();
                let el = (if a < 0.5 { 2.0 * a * BAND } else { BAND + (a - 0.5) * 2.0 * (FRAC_PI_2 - BAND) }).copysign(t);
                rgb9e5(sky(x / w as f32 * TAU, el))
            })
            .collect();
        let mut t = Tracer::new(r##"{"grey": {"color": "#bcbcbc", "rough": 0.9}, "pane": {"color": "#ffffff"}}"##).ok().unwrap();
        t.set_rows("grey\npane");
        t.set_glass(1, &[0.08, 0.08, 0.08, 0.08, 0.08, 0.08, 0.5, 0.6, 0.7, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]).ok().unwrap();
        let mut m = Mesh::default();
        m.quad(0, [vec3(-20.0, 0.0, 20.0), vec3(20.0, 0.0, 20.0), vec3(20.0, 0.0, -20.0), vec3(-20.0, 0.0, -20.0)]);
        m.quad(1, [vec3(-3.0, 0.0, -2.0), vec3(3.0, 0.0, -2.0), vec3(3.0, 6.0, -2.0), vec3(-3.0, 6.0, -2.0)]);
        let tris: Vec<u32> = m.tris.iter().flatten().copied().collect();
        let k = t.add_mesh(bytemuck::cast_slice(&m.verts), &tris, &m.mat, &[]).ok().unwrap();
        t.add_instances(k, &[1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0]);
        t.make(false);
        t.textures_done();
        t.set_sky(w, h, &px, 1.0, &[0.0, 1.0, 0.0], &[0.0; 3]).ok().unwrap();
        t.set_lamps(&[1.0; 8], &[]).ok().unwrap();
        // the look-up reproduces the picture
        for (az, el) in [(0.1f32, 0.3f32), (3.0, 0.02), (-2.0, 1.2), (5.0, 0.1)] {
            let d = vec3(el.cos() * az.cos(), el.sin(), el.cos() * az.sin());
            let (a, b) = (t.far.as_ref().unwrap().at(d), sky(az.rem_euclid(TAU), el));
            assert!((a - b).length() < 0.02, "{az} {el}: {a} {b}");
        }
        // camera at 1.6 m looking along -z, horizon in the middle
        let (iw, ih) = (32u32, 32u32);
        let world = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.6, 10.0, 1.0];
        let mut proj = [0f32; 16];
        (proj[0], proj[5]) = (1.0, 1.0);
        let run = |t: &mut Tracer, split: bool, spp: u32| {
            t.set_view(&world, &proj, iw, ih, 0.0, 1.0, split).ok().unwrap();
            let f = t.tile(0, 0, iw, ih, 1, 0, spp, 6).ok().unwrap();
            let o = t.finish(0, 0, iw as usize, ih as usize, 1, &f, &[0, 0, iw, ih], 0, 1).ok().unwrap();
            (f, o)
        };
        let (_, o) = run(&mut t, true, 64);
        let at = |x: u32, y: u32| &o[((y * iw + x) * 8) as usize..][..8];
        // open sky above, tinted through the pane, nothing on the ground
        assert!((at(1, 2)[4] - 1.0).abs() < 1e-3 && at(1, 2)[0] == 0.0 && at(1, 2)[7] == 0.0, "{:?}", at(1, 2));
        let p = at(16, 12);
        assert!((p[4] / 0.5 - 1.0).abs() < 0.03 && (p[6] / 0.7 - 1.0).abs() < 0.03 && p[0] > 0.0, "{p:?}");
        let g = at(16, 30);
        assert!(g[4] == 0.0 && g[7] == 1.0 && (g[3] - 1.6 / (14.5f32 / 16.0).atan().sin()).abs() < 0.05, "{g:?}");
        // irradiance of the upper half sphere: brightness of the ground = albedo * E / pi, E from the picture itself
        let (mut e, mut n) = (Vec3::ZERO, 0.0);
        for i in 0..200_000u32 {
            let d = cosine_hemisphere(Sampler::sequence(1, i, 3).next_2d());
            e += t.far.as_ref().unwrap().at(vec3(d.x, d.z, d.y));
            n += 1.0;
        }
        let albedo = srgb_to_linear(188.0 / 255.0);
        let far_ground = at(2, 31);
        let want = e / n * albedo;
        assert!((far_ground[2] / want.z - 1.0).abs() < 0.06, "{far_ground:?} {want}");
        // one picture without the split = scene + share * sky
        let (_, whole) = run(&mut t, false, 256);
        let c = whole[((2 * iw + 1) * 8) as usize + 2];
        assert!((c / 2.5 - 1.0).abs() < 0.02, "{c}");
        // denoising keeps the mean
        let (f, o) = run(&mut t, true, 16);
        let d = t.finish(0, 0, iw as usize, ih as usize, 1, &f, &[4, 20, 28, 32], 5, 2).ok().unwrap();
        let (mut a, mut b) = (0.0, 0.0);
        for y in 20..32 {
            for x in 4..28 {
                a += o[((y * iw + x) * 8) as usize + 1];
                b += d[(((y - 20) * 24 + x - 4) * 8) as usize + 1];
            }
        }
        assert!((a / b - 1.0).abs() < 0.03, "{a} {b}");
    }
}
