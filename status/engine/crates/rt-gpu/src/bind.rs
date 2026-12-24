//! JavaScript side of the crate, used by src/gpu/scene.js inside a worker. Arrays are in world axes (three.js: metres, y up).
use crate::geometry::{Geometry, Kinds};
use crate::tables::{Lamps, Pictures, Tables, PARTS};
use rt_core::glass::{Glass, Pane};
use rt_core::light::Lights;
use rt_core::material::{Lamps as Dimmers, MaterialTable};
use rt_core::math::*;
use rt_core::scene::{BuildOptions, Instance, Mesh, SceneBuilder, Vertex, OFFICE_BITS};
use rt_core::sky::{Env, EnvOptions};
use std::collections::HashMap;
use std::f32::consts::{FRAC_PI_2, PI, TAU};
use wasm_bindgen::prelude::*;

type Res<T> = Result<T, JsError>;
fn err(e: impl std::fmt::Display) -> JsError {
    JsError::new(&e.to_string())
}

/// `albedo` of a set whose triangles cannot be seen
const HIDDEN: u32 = u32::MAX;

/// Everything far away in one picture (RGB9E5, row 0 straight down, half of the rows within `BAND` of the horizon, column 0 at +x going round over +z)
struct Far<'a> {
    w: usize,
    h: usize,
    px: &'a [u32],
    scale: f32,
}
const BAND: f32 = 12.0 * PI / 180.0;
impl Far<'_> {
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
    /// mean over a square of `size` radians, never quite black: directions without light would never be sampled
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

/// Collects a scene, then hands out the buffers of the graphics card
#[wasm_bindgen]
pub struct Builder {
    b: SceneBuilder,
    rows: Vec<u16>,
    pictures: HashMap<String, Pictures>,
    g: Geometry,
    t: Tables,
    lamps: Option<Lamps>,
    count: [f64; 6],
}

#[wasm_bindgen]
impl Builder {
    /// `materials`: text of data/materials.json or a table of the same form
    #[wasm_bindgen(constructor)]
    pub fn new(materials: &str) -> Res<Builder> {
        Ok(Builder { b: SceneBuilder::new(MaterialTable::from_json(materials).map_err(err)?), rows: vec![], pictures: HashMap::new(), g: Geometry::default(), t: Tables::default(), lamps: None, count: [0.0; 6] })
    }
    /// Names of the material rows used by `add_mesh`, one per line
    pub fn set_rows(&mut self, names: &str) {
        self.rows = names.lines().map(|n| self.b.materials.resolve(n, None)).collect();
    }
    /// Turns a row into glass. `v`: reflectance outside, reflectance room side, transmittance, colour of an opaque panel behind it (three numbers each), ghost, coated (0 | 1), tilt, bow, wave,
    /// frosted marking (0 none, 1 dots, 2 lines, 3 band; may be missing)
    pub fn set_glass(&mut self, row: usize, v: &[f32]) -> Res<()> {
        let k = *self.rows.get(row).ok_or_else(|| err("no such row"))? as usize;
        if v.len() < 17 {
            return Err(err("17 numbers expected"));
        }
        let c = |i: usize| vec3(v[i], v[i + 1], v[i + 2]);
        self.b.materials.list[k].glass = Some(Glass { r_front: c(0), r_back: c(3), t: c(6), backing: c(9), ghost: v[12], coated: v[13] > 0.5, tilt: v[14], bow: v[15], wave: v[16], mark: v.get(17).map_or(0, |m| *m as u8) });
        Ok(())
    }
    /// Where the page has put the pictures of a texture set (see `Pictures`); `albedo` = 0xffffffff: nothing with this set can be seen, but its lamps shine
    pub fn set_pictures(&mut self, set: &str, albedo: u32, normal: u32, arh: u32, luminance: f32, rough: f32) {
        self.pictures.insert(set.into(), Pictures { albedo, normal, arh, luminance, rough });
    }
    /// `verts`: 8 words per vertex as in `rt_core::scene::Vertex` (position, octahedral normal, uv, tint, office | (1 + pane) << 12); `tris`: 3 indices each, `mats`: row per
    /// triangle, `panes`: width, height, random number, kind; `uv1`: light map coordinates or empty
    pub fn add_mesh(&mut self, verts: &[u32], tris: &[u32], mats: &[u16], panes: &[f32], uv1: &[f32]) -> Res<u32> {
        const W: usize = size_of::<Vertex>() / 4;
        if verts.len() % W != 0 || tris.len() != mats.len() * 3 || !uv1.is_empty() && uv1.len() / 2 != verts.len() / W {
            return Err(err("array lengths do not fit"));
        }
        let mut m = Mesh { verts: vec![Vertex::default(); verts.len() / W], ..Default::default() };
        bytemuck::cast_slice_mut::<Vertex, u32>(&mut m.verts).copy_from_slice(verts);
        let n = m.verts.len() as u32;
        m.tris = tris.chunks_exact(3).map(|t| [t[0], t[1], t[2]]).collect();
        if m.tris.iter().flatten().any(|&i| i >= n) {
            return Err(err("vertex index out of range"));
        }
        m.mat = mats.iter().map(|&r| self.rows.get(r as usize).copied()).collect::<Option<Vec<u16>>>().ok_or_else(|| err("no such material row"))?;
        m.panes = panes.chunks_exact(4).map(|p| Pane { w: p[0], h: p[1], rnd: p[2], kind: p[3] as u8 }).collect();
        m.uv1 = uv1.chunks_exact(2).map(|p| [p[0], p[1]]).collect();
        let k = m.panes.len() as u32;
        if m.verts.iter().any(|v| v.ext >> OFFICE_BITS > k) {
            return Err(err("pane index out of range"));
        }
        Ok(self.b.add_mesh(m))
    }
    /// 14 numbers per copy: columns of the 3 x 4 matrix, variant (car colour), office (0 = as in the vertices)
    pub fn add_instances(&mut self, mesh: u32, items: &[f32]) {
        for i in items.chunks_exact(14) {
            let xf = Affine3A::from_cols(vec3(i[0], i[1], i[2]).into(), vec3(i[3], i[4], i[5]).into(), vec3(i[6], i[7], i[8]).into(), vec3(i[9], i[10], i[11]).into());
            self.b.push(Instance { mesh, xf, variant: i[12] as u8, office: i[13] as u16 });
        }
    }
    /// Builds hierarchies and tables. `offices`: number of offices with a dimmer, `app`: lamps shine as the real-time renderer draws them
    pub fn make(&mut self, offices: usize, app: bool) {
        let s = std::mem::take(&mut self.b).build(BuildOptions { accel: false, ..Default::default() });
        let l = &s.materials.list;
        let picture = |i: usize| l[i].set.as_ref().and_then(|n| self.pictures.get(n)).copied().unwrap_or_default();
        let cut = |i: usize| l[i].alpha_test < 0.0 || l[i].alpha_test > 0.0 && picture(i).albedo != 0;
        let kinds = Kinds { hidden: &|i| picture(i).albedo == HIDDEN, cut: &cut, see_through: &|i| l[i].glass.is_some_and(|g| !g.is_opaque()), lamp: &|i| l[i].is_emissive() };
        self.g = Geometry::new(&s, &kinds);
        let lamps = Lamps::new(&s);
        self.count = [self.g.prims.len() as f64, s.insts.iter().map(|i| s.meshes[i.mesh as usize].tris.len()).sum::<usize>() as f64, self.g.nodes.len() as f64, self.g.depth as f64, lamps.total as f64, s.mirrors.len() as f64];
        self.t = Tables::new(&s, &mut self.g, &lamps, offices, app, &|m| m.set.as_ref().and_then(|n| self.pictures.get(n)).copied().unwrap_or_default());
        self.lamps = Some(lamps);
    }
    /// Dimmers 0..1 of the eight lamp channels and of every office, colour of the lamps of every office (three numbers each, equal luminance, may be empty). Returns the light output of all lamps
    pub fn set_lamps(&mut self, channels: &[f32], offices: &[f32], tints: &[f32]) -> Res<f32> {
        let s = &mut self.lamps.as_mut().ok_or_else(|| err("call make first"))?.scene;
        s.lamps = Dimmers(channels.try_into().map_err(|_| err("eight channels expected"))?);
        s.office_dim = offices.to_vec();
        let l = Lights::new(s);
        // dimmed monitors turn to a warmer white
        let screens = if self.t.app { vec3(1.32, 0.93, 0.6).lerp(Vec3::ONE, (channels[6] * 1.34 - 0.34).clamp(0.0, 1.0)) } else { Vec3::ONE };
        self.t.set_lamps(&l, offices, tints, screens);
        Ok(l.flux)
    }
    /// Sampling tables of the sky picture (see `Far`). Returns its mean luminance
    pub fn set_sky(&mut self, w: usize, h: usize, px: &[u32], scale: f32) -> Res<f32> {
        if px.len() != w * h || w < 2 || h < 2 {
            return Err(err("wrong number of pixels"));
        }
        const ROWS: usize = 256;
        let far = Far { w, h, px, scale };
        let e = Env::new(&|d: Vec3| far.mean(d, PI / ROWS as f32), vec![], EnvOptions { height: ROWS, below_horizon: 0.3, compensate: true });
        self.t.set_env(&e);
        Ok(e.mean)
    }

    /// Address and size in bytes of a buffer in this module's memory: 0 nodes, 1 triangles, 2 records, 3 tables
    pub fn buffer(&self, i: u32) -> Vec<u32> {
        fn of<T>(v: &[T]) -> Vec<u32> {
            vec![v.as_ptr() as usize as u32, size_of_val(v) as u32]
        }
        match i { 0 => of(&self.g.nodes), 1 => of(&self.g.tris), 2 => of(&self.g.prims), _ => of(&self.t.data) }
    }
    /// Gives the memory of a buffer back once it is on the graphics card (the tables are kept for later changes)
    pub fn drop_buffer(&mut self, i: u32) {
        match i { 0 => self.g.nodes = vec![], 1 => self.g.tris = vec![], 2 => self.g.prims = vec![], _ => {} }
    }
    /// First vec4 and size of the parts of the table, then root of the upper hierarchy and depth of the stack
    pub fn layout(&self) -> Vec<u32> {
        let mut o = Vec::with_capacity(2 * PARTS + 2);
        o.extend(self.t.at);
        o.extend(self.t.room);
        o.extend([self.g.root, self.g.depth]);
        o
    }
    /// triangles, triangles with copies, nodes, depth, lamps, mirroring façades, then the bounds (6 numbers)
    pub fn stats(&self) -> Vec<f64> {
        let b = self.g.bounds;
        self.count.iter().copied().chain([b.lo.x, b.lo.y, b.lo.z, b.hi.x, b.hi.y, b.hi.z].map(|x| x as f64)).collect()
    }
}
