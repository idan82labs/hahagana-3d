//! Native side of the engine: project files, images on disk, reference renders. The light baker builds on `project::Project`.
pub mod args;
pub mod atlas;
pub mod bake;
pub mod finish;
pub mod guide;
pub mod house;
pub mod lightmap;
pub mod bench;
pub mod images;
pub mod kernels;
pub mod probes;
pub mod project;
pub mod render;
pub mod rooms;
pub mod shine;
pub mod test;
pub mod view;
