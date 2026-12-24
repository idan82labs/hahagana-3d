//! Browser bindings of rt-core: scene from GLB bytes, picking, progressive tiles. One thread per instance and no shared memory, so it also works without
//! cross-origin isolation: every worker owns a `Tracer`, renders its own tiles or samples and posts the sums; the page adds them up.
//!
//! Positions and directions are in the building frame B (CONTRACT section 1) unless a function says "world" (three.js axes).
use rt_core::bvh::Ray;
use rt_core::camera::Camera;
use rt_core::denoise::{denoise_film, Settings};
use rt_core::film::Film;
use rt_core::glb;
use rt_core::integrator::{Options, World};
use rt_core::light::Lights;
use rt_core::material::{Lamps, MaterialTable};
use rt_core::math::*;
use rt_core::scene::{BuildOptions, Instance, Scene, SceneBuilder};
use rt_core::sky::{solar, Env, EnvOptions};
use rt_core::testscene::{self, RaySets};
use rt_core::texture::{Image, Map, TextureLoader};
use rt_core::tonemap;
use std::collections::HashMap;
use wasm_bindgen::prelude::*;

type Res<T> = Result<T, JsError>;
fn err(e: impl std::fmt::Display) -> JsError {
    JsError::new(&e.to_string())
}
fn v3(a: &[f32]) -> Res<Vec3> {
    if a.len() < 3 { Err(err("expected x, y, z")) } else { Ok(vec3(a[0], a[1], a[2])) }
}

/// Decoded texture maps handed over by the page
#[derive(Default)]
struct Handed(HashMap<(String, &'static str), Vec<Image>>);
impl TextureLoader for Handed {
    fn load(&self, set: &str, map: Map) -> Option<Vec<Image>> {
        self.0.get(&(set.to_string(), map.file_stem())).cloned()
    }
}

#[wasm_bindgen]
pub struct Tracer {
    builder: SceneBuilder,
    textures: Handed,
    scene: Option<Scene>,
    lights: Lights,
    env: Env,
    cam: Camera,
    film: Film,
    options: Options,
}

#[wasm_bindgen]
impl Tracer {
    /// `materials`: text of data/materials.json
    #[wasm_bindgen(constructor)]
    pub fn new(materials: &str) -> Res<Tracer> {
        Ok(Tracer {
            builder: SceneBuilder::new(MaterialTable::from_json(materials).map_err(err)?),
            textures: Handed::default(),
            scene: None,
            lights: Lights::from_list(vec![]),
            env: Env::at_time(12.65, EnvOptions { height: 256, ..Default::default() }),
            cam: Camera::look_at(Vec3::ZERO, Vec3::NEG_Z, 50.0, 1, 1),
            film: Film::new(1, 1),
            options: Options::default(),
        })
    }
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
    /// RGBA8 pixels of one map (`albedo`, `normal`, `arh`) of a texture set, before `build`. Sets that are not handed over use their average colour.
    pub fn add_texture(&mut self, set: &str, map: &str, w: usize, h: usize, rgba: &[u8]) -> Res<()> {
        let map = [Map::Albedo, Map::Normal, Map::Arh].into_iter().find(|m| m.file_stem() == map).ok_or_else(|| err("unknown map"))?;
        if rgba.len() != w * h * 4 {
            return Err(err("wrong number of pixels"));
        }
        self.textures.0.insert((set.into(), map.file_stem()), vec![Image { w, h, px: rgba.chunks_exact(4).map(|c| [c[0], c[1], c[2], c[3]]).collect() }]);
        Ok(())
    }
    /// Hierarchies, light tree and sky for a local clock time in hours. Consumes everything added so far.
    pub fn build(&mut self, hours: f64) {
        let mut b = std::mem::take(&mut self.builder);
        let used = b.used_materials();
        b.materials.load_textures(&std::mem::take(&mut self.textures), |i| used[i]);
        self.scene = Some(b.build(BuildOptions::default()));
        self.set_time(hours);
    }
    /// Moves the sun, switches the lamps accordingly and clears the image
    pub fn set_time(&mut self, hours: f64) {
        self.env = Env::at_time(hours, EnvOptions { height: 256, ..Default::default() });
        if let Some(s) = &mut self.scene {
            s.lamps = Lamps::auto(solar::sun(hours, &solar::SITE).elevation as f32);
            self.lights = Lights::new(s);
        }
        self.film.clear();
    }
    /// `fov`: vertical, degrees. Clears the image.
    pub fn set_camera(&mut self, eye: &[f32], look: &[f32], fov: f32, width: u32, height: u32) -> Res<()> {
        self.cam = Camera::look_at(b_to_world(v3(eye)?), b_to_world(v3(look)?), fov, width.max(1), height.max(1));
        self.film = Film::new(self.cam.width as usize, self.cam.height as usize);
        Ok(())
    }
    /// `clamp`: firefly limit in kilonits, 0 = off
    pub fn set_quality(&mut self, bounces: u32, clamp: f32) {
        self.options = Options { max_bounces: bounces, clamp, ..Default::default() };
    }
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
    /// Replace the film by sums added up elsewhere, e.g. for `image`
    pub fn set_sums(&mut self, sums: &[f32]) -> Res<()> {
        if sums.len() != self.film.px.len() * 16 {
            return Err(err("wrong number of values"));
        }
        bytemuck::cast_slice_mut(&mut self.film.px).copy_from_slice(sums);
        Ok(())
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
    /// First surface along a ray: distance, normal x, y, z, position x, y, z, instance, triangle; empty if there is none. `dir` must have length 1.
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
    /// unique triangles, triangles with instances, bytes of the hierarchies, lamps
    pub fn stats(&self) -> Vec<f64> {
        let (a, b, _, c) = self.scene.as_ref().map_or((0, 0, 0, 0), |s| s.stats());
        vec![a as f64, b as f64, c as f64, self.lights.list.len() as f64]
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
