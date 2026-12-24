//! Ray tracing engine for STATUS Business House: exact offline renders, light baking and the browser's ray-traced reflections share this crate.
//!
//! World space = three.js: +y up, metres, building frame B mapped by (x, z, -y). Light: radiance in kilonits, illuminance in kilolux.
//! No files, no threads (unless the `parallel` feature is on), no external ray tracing code; compiles for wasm32 with simd128.
//!
//! ```no_run
//! use rt_core::{camera::Camera, film::Film, integrator::*, light::Lights, material::MaterialTable, math::*, scene::*, sky::*};
//! let mut b = SceneBuilder::new(MaterialTable::from_json("{}").unwrap());
//! let grey = b.materials.resolve("concrete", None);
//! let mut m = Mesh::default();
//! m.quad(grey, [vec3(-5., 0., 5.), vec3(5., 0., 5.), vec3(5., 0., -5.), vec3(-5., 0., -5.)]);
//! let id = b.add_mesh(m);
//! b.add_instance(id, Affine3A::IDENTITY);
//! let scene = b.build(BuildOptions::default());
//! let (lights, env) = (Lights::new(&scene), Env::at_time(17.5, EnvOptions::default()));
//! let world = World { scene: &scene, lights: &lights, env: &env };
//! let cam = Camera::look_at(vec3(6., 3., 6.), Vec3::ZERO, 45., 320, 180);
//! let mut film = Film::new(320, 180);
//! film.render(&world, &cam, &Options::default(), 0..64, 6, 0);
//! let rgb = tonemap::to_srgb8(&film.color(), tonemap::auto_exposure(&film.color(), 0.18, 0.0), true);
//! # use rt_core::tonemap;
//! ```
pub mod bsdf;
pub mod bvh;
pub mod camera;
pub mod denoise;
pub mod film;
pub mod glass;
pub mod glb;
pub mod integrator;
pub mod light;
pub mod material;
pub mod math;
pub mod par;
pub mod sampler;
pub mod scene;
pub mod simd;
pub mod sky;
pub mod testscene;
pub mod texture;
pub mod tonemap;
