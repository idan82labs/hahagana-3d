//! Processor side of the WebGPU path tracer for phones (src/gpu/phone): turns meshes, instances, materials, lamps and the sky into the buffers its shaders read.
//! Glass boxes, division of long lamps, light tree and sky tables come from rt-core, so both tracers work with the same numbers.
pub mod geometry;
pub mod wide;
#[cfg(target_arch = "wasm32")]
mod bind;
#[cfg(target_arch = "wasm32")]
mod tables;
#[cfg(test)]
mod walk;
