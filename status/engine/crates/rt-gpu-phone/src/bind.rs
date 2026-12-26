//! JavaScript side of the crate, used by src/gpu/phone/build.js inside a worker. Arrays are in world axes (three.js: metres, y up).
use crate::geometry::{Geometry, Record, Tri};
use crate::tables::{Dimmers, Pictures, Tables, PARTS};
use crate::wide::Node8;
use rt_core::glass::{Glass, Pane};
use rt_core::material::{Material, MaterialTable};
use rt_core::math::*;
use rt_core::scene::{Instance, Mesh, SceneBuilder, Vertex, OFFICE_BITS};
use rt_core::sky::{Env, EnvOptions};
use std::collections::HashMap;
use std::f32::consts::{FRAC_PI_2, PI, TAU};
use wasm_bindgen::prelude::*;

type Res<T> = Result<T, JsError>;
fn err(e: impl std::fmt::Display) -> JsError {
    JsError::new(&e.to_string())
}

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

/// Takes a scene mesh by mesh and hands out the buffers of the graphics card, those of the geometry in pieces as they are finished
#[wasm_bindgen]
pub struct Builder {
    g: Geometry,
    /// number of the material of every row
    rows: Vec<u16>,
    pictures: HashMap<String, Pictures>,
    t: Tables,
    most: usize,
    eye: Vec3,
    lamps: usize,
}

#[wasm_bindgen]
impl Builder {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Builder {
        Builder { g: Geometry::new(SceneBuilder::default(), 1.5), rows: vec![], pictures: HashMap::new(), t: Tables::default(), most: usize::MAX, eye: Vec3::ZERO, lamps: 0 }
    }
    /// Further rows of materials, always before the first mesh that uses them. `materials`: text in the form of data/materials.json, `names`: one per line, in the order of the rows. The number of a material is that of its row
    pub fn add_rows(&mut self, materials: &str, names: &str) -> Res<()> {
        let mut new: HashMap<String, Material> = MaterialTable::from_json(materials).map_err(err)?.list.into_iter().map(|m| (m.name.clone(), m)).collect();
        for n in names.lines() {
            let i = self.g.table().add(new.remove(n).unwrap_or_else(|| Material::plain(n, Vec3::splat(0.48), 0.7)));
            self.rows.push(i);
        }
        Ok(())
    }
    /// Turns a row into glass, before the first mesh that uses it. `v`: reflectance outside, reflectance room side, transmittance, colour of an opaque panel behind it (three numbers each), ghost, coated (0 | 1), tilt, bow, wave,
    /// frosted marking (0 none, 1 dots, 2 lines, 3 band; may be missing)
    pub fn set_glass(&mut self, row: usize, v: &[f32]) -> Res<()> {
        let k = *self.rows.get(row).ok_or_else(|| err("no such row"))? as usize;
        if v.len() < 17 {
            return Err(err("17 numbers expected"));
        }
        let c = |i: usize| vec3(v[i], v[i + 1], v[i + 2]);
        self.g.table().list[k].glass = Some(Glass { r_front: c(0), r_back: c(3), t: c(6), backing: c(9), ghost: v[12], coated: v[13] > 0.5, tilt: v[14], bow: v[15], wave: v[16], mark: v.get(17).map_or(0, |m| *m as u8) });
        Ok(())
    }
    /// Where the page has put the pictures of a texture set (see `Pictures`), any time before `make`
    pub fn set_pictures(&mut self, set: &str, albedo: u32, normal: u32, arh: u32, luminance: f32, rough: f32, mask: u32) {
        self.pictures.insert(set.into(), Pictures { albedo, normal, arh, luminance, rough, mask });
    }
    /// Before the first mesh. `most` lamp triangles are sampled, those that matter most as seen from `eye`; longer ones than `edge` metres are divided
    pub fn set_limits(&mut self, most: usize, eye: &[f32], edge: f32) {
        (self.most, self.eye, self.g.edge) = (most, vec3(eye[0], eye[1], eye[2]), edge);
    }
    /// `verts`: 8 words per vertex as in `rt_core::scene::Vertex` (position, octahedral normal, uv, tint, office | (1 + pane) << 12); `tris`: 3 indices each, `mats`: row per
    /// triangle, `panes`: width, height, random number, kind; `copies`: 14 numbers each: columns of the 3 x 4 matrix, variant (car colour), office (0 = as in the vertices)
    pub fn add_mesh(&mut self, verts: Vec<u32>, tris: Vec<u32>, mats: &[u16], panes: &[f32], copies: &[f32]) -> Res<()> {
        const W: usize = size_of::<Vertex>() / 4;
        if verts.len() % W != 0 || tris.len() != mats.len() * 3 {
            return Err(err("array lengths do not fit"));
        }
        let mut m = Mesh { verts: bytemuck::allocation::try_cast_vec(verts).unwrap_or_else(|(_, v)| bytemuck::allocation::pod_collect_to_vec(&v)), tris: bytemuck::allocation::try_cast_vec(tris).unwrap_or_else(|(_, v)| bytemuck::allocation::pod_collect_to_vec(&v)), ..Default::default() };
        let n = m.verts.len() as u32;
        if m.tris.iter().flatten().any(|&i| i >= n) {
            return Err(err("vertex index out of range"));
        }
        m.mat = mats.iter().map(|&r| self.rows.get(r as usize).copied()).collect::<Option<Vec<u16>>>().ok_or_else(|| err("no such material row"))?;
        m.panes = panes.chunks_exact(4).map(|p| Pane { w: p[0], h: p[1], rnd: p[2], kind: p[3] as u8 }).collect();
        let k = m.panes.len() as u32;
        if m.verts.iter().any(|v: &Vertex| v.ext >> OFFICE_BITS > k) {
            return Err(err("pane index out of range"));
        }
        let list: Vec<Instance> = copies.chunks_exact(14).map(|i| {
            let xf = Affine3A::from_cols(vec3(i[0], i[1], i[2]).into(), vec3(i[3], i[4], i[5]).into(), vec3(i[6], i[7], i[8]).into(), vec3(i[9], i[10], i[11]).into());
            Instance { mesh: 0, xf, variant: i[12] as u8, office: i[13] as u16 }
        }).collect();
        self.g.add(m, &list);
        Ok(())
    }
    /// Everything is there: builds the last piece, the upper hierarchy and the tables. `offices`: number of offices with a dimmer, `app`: lamps shine as the real-time renderer draws them
    pub fn make(&mut self, offices: usize, app: bool) {
        self.g.upper();
        let list = self.g.materials().to_vec();
        self.t = Tables::new(&list, &mut self.g, offices, app, &|m| m.set.as_ref().and_then(|n| self.pictures.get(n)).copied().unwrap_or_default());
    }
    /// Dimmers 0..1 of the eight lamp channels and of every office, colour of the lamps of every office (three numbers each, equal luminance, may be empty). Returns the light output of all lamps.
    /// Afterwards the parts of the tables may have other places, see `layout`
    pub fn set_lamps(&mut self, channels: &[f32], offices: &[f32], tint: &[f32]) -> Res<f32> {
        let g = &self.g;
        let channels: [f32; 8] = channels.try_into().map_err(|_| err("eight channels expected"))?;
        // dimmed monitors turn to a warmer white
        let screens = if self.t.app { vec3(1.32, 0.93, 0.6).lerp(Vec3::ONE, (channels[6] * 1.34 - 0.34).clamp(0.0, 1.0)) } else { Vec3::ONE };
        let (n, flux) = self.t.set_lamps(g, g.materials(), &Dimmers { channels, offices, tint, screens, most: self.most, eye: self.eye });
        self.lamps = n;
        Ok(flux)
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

    /// Bytes of the finished pieces that wait to be taken
    pub fn pending(&self) -> usize {
        size_of_val(&self.g.nodes[..]) + size_of_val(&self.g.tris[..]) + size_of_val(&self.g.records[..])
    }
    /// Address and size in bytes of a buffer in this module's memory, first byte of its place on the graphics card: 0 nodes, 1 triangles, 2 records (what is finished and has not been taken yet), 3 tables
    pub fn buffer(&self, i: u32) -> Vec<u32> {
        fn of<T>(v: &[T], first: u32) -> Vec<u32> {
            vec![v.as_ptr() as usize as u32, size_of_val(v) as u32, first * size_of::<T>() as u32]
        }
        let g = &self.g;
        match i { 0 => of::<Node8>(&g.nodes, g.taken[0]), 1 => of::<Tri>(&g.tris, g.taken[1]), 2 => of::<Record>(&g.records, g.taken[2]), _ => of(&self.t.data, 0) }
    }
    /// The finished pieces have been taken: gives their memory back
    pub fn take(&mut self) {
        self.g.take();
    }
    /// First vec4 and size of the parts of the table, then root of the upper hierarchy and depth of the stack
    pub fn layout(&self) -> Vec<u32> {
        let mut o = Vec::with_capacity(2 * PARTS + 2);
        o.extend(self.t.at);
        o.extend(self.t.room);
        o.extend([self.g.root, self.g.depth]);
        o
    }
    /// triangles, triangles with copies, nodes, depth, lamps, mirroring façades, 8-byte words of triangles and corners, pieces, then the bounds (6 numbers)
    pub fn stats(&self) -> Vec<f64> {
        let g = &self.g;
        let b = g.bounds;
        vec![g.taken[2] as f64 + g.records.len() as f64, g.total() as f64, g.taken[0] as f64 + g.nodes.len() as f64, g.depth as f64, self.lamps as f64, g.mirrors.len() as f64, g.taken[1] as f64 + g.tris.len() as f64, g.pieces() as f64, b.lo.x as f64, b.lo.y as f64, b.lo.z as f64, b.hi.x as f64, b.hi.y as f64, b.hi.z as f64]
    }
}
