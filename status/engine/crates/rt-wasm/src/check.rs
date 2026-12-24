//! Reference for the checks (feature `check`, not shipped): the same triangles in rt-core's own hierarchy, floating point, nothing snapped or packed.
use rt_core::bvh::{Blas, BlasCfg, Hit, Opaque, Prep, T, V};
use rt_core::math::*;
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
#[derive(Default)]
pub struct RtReference {
    p: Vec<Vec3>,
    tri: Vec<[u32; 3]>,
    blas: Option<Blas>,
}
#[wasm_bindgen]
impl RtReference {
    #[wasm_bindgen(constructor)]
    pub fn new() -> RtReference {
        RtReference::default()
    }
    /// Triangles are numbered in the order they arrive; `matrix`: 16 numbers or empty
    pub fn add(&mut self, p: &[f32], tri: &[u32], matrix: &[f32]) -> u32 {
        let m = if matrix.len() == 16 { Affine3A::from_cols_array(&[0, 1, 2, 4, 5, 6, 8, 9, 10, 12, 13, 14].map(|i| matrix[i])) } else { Affine3A::IDENTITY };
        let (first, k) = (self.tri.len() as u32, self.p.len() as u32);
        self.p.extend(p.chunks_exact(3).map(|p| m.transform_point3(vec3(p[0], p[1], p[2]))));
        self.tri.extend(tri.chunks_exact(3).map(|t| [t[0] + k, t[1] + k, t[2] + k]));
        first
    }
    /// Unit normal of a triangle
    pub fn normal(&self, i: u32) -> Vec<f32> {
        let t = self.tri[i as usize].map(|v| self.p[v as usize]);
        (t[1] - t[0]).cross(t[2] - t[0]).normalize_or(Vec3::Y).to_array().to_vec()
    }
    pub fn build(&mut self) {
        self.blas = Some(Blas::build(self.tri.len(), |i| self.tri[i as usize].map(|v| self.p[v as usize]), |_| 0, BlasCfg::default()));
    }
    /// 7 numbers per ray (origin, direction, tmax) -> distance, triangle (-1 = none); both sides count
    pub fn trace_many(&self, rays: &[f32]) -> Vec<f32> {
        let b = self.blas.as_ref().expect("build first");
        rays.chunks_exact(7).flat_map(|r| {
            let mut h = Hit::new(r[6]);
            b.closest::<V, T>(&Prep::new(vec3(r[0], r[1], r[2]), vec3(r[3], r[4], r[5]), 0.0), b.tree.root, 0, &mut h, &mut Opaque);
            [h.t, if h.is_hit() { h.prim as f32 } else { -1.0 }]
        }).collect()
    }
}
