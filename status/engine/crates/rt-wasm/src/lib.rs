//! Browser side of the ray tracer. Real-time part: hierarchies in the layout of the GPU tracer (`cells`, `build`), the scene that lives in the texture (`scene`)
//! and queries for picking and collision (`trace`). With the feature `photo` also the path tracer for still images.
pub mod bind;
pub mod build;
pub mod cells;
#[cfg(feature = "check")]
pub mod check;
pub mod lights;
pub mod optimize;
#[cfg(feature = "photo")]
pub mod photo;
pub mod scene;
pub mod slim;
pub mod trace;
