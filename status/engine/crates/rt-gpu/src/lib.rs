//! Processor side of the WebGPU path tracer (src/gpu): turns meshes, instances, materials, lamps and the sky into the buffers its shaders read.
//! The scene itself (merging, glass boxes, lamps, light tree, sky tables) comes from rt-core, so both tracers work with the same numbers.
pub mod edges;
pub mod geometry;
pub mod wide;
#[cfg(target_arch = "wasm32")]
mod bind;
#[cfg(test)]
mod walk;
#[cfg(target_arch = "wasm32")]
mod tables;
