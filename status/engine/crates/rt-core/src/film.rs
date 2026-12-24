//! Progressive image: sums of radiance and guide features; any rectangle and any range of samples can be rendered at any time.
use crate::camera::Camera;
use crate::integrator::{Options, Radiance, World};
use crate::math::*;
use crate::sampler::Sampler;
use std::ops::Range;

#[derive(Clone, Copy, Debug, Default, bytemuck::Pod, bytemuck::Zeroable)]
#[repr(C)]
pub struct Pixel {
    /// sum of all samples
    pub sum: [f32; 3],
    pub n: f32,
    /// sum of the odd samples: comparing both halves gives the noise level
    pub half: [f32; 3],
    /// sum of squared luminances
    pub sq: f32,
    pub albedo: [f32; 3],
    /// path length to the first surface behind glass (sum over samples that hit something), and their number
    pub distance: f32,
    pub normal: [f32; 3],
    pub hits: f32,
}

#[derive(Clone, Default)]
pub struct Film {
    pub w: usize,
    pub h: usize,
    pub px: Vec<Pixel>,
}

/// Averages of a film
#[derive(Clone, Default)]
pub struct Layers {
    pub w: usize,
    pub h: usize,
    pub color: Vec<Vec3>,
    /// variance of the pixel's mean luminance
    pub variance: Vec<f32>,
    pub albedo: Vec<Vec3>,
    pub normal: Vec<Vec3>,
    pub distance: Vec<f32>,
}

impl Film {
    pub fn new(w: usize, h: usize) -> Film {
        Film { w, h, px: vec![Pixel::default(); w * h] }
    }
    pub fn clear(&mut self) {
        self.px.fill(Pixel::default());
    }
    /// Add the samples `s` (numbers, not a count) to all pixels, in parallel if the crate's `parallel` feature is on. `log2_spp`: planned total, for the
    /// distribution of the sample points only.
    pub fn render(&mut self, world: &World, cam: &Camera, o: &Options, s: Range<u32>, log2_spp: u32, seed: u32) {
        assert!((cam.width as usize, cam.height as usize) == (self.w, self.h));
        let w = self.w;
        crate::par::rows(&mut self.px, w, |y, row| {
            for (x, px) in row.iter_mut().enumerate() {
                sample_pixel(px, world, cam, o, x as u32, y as u32, s.clone(), log2_spp, seed);
            }
        });
    }
    /// One rectangle, single-threaded (progressive tiles in the browser)
    #[allow(clippy::too_many_arguments)]
    pub fn render_rect(&mut self, world: &World, cam: &Camera, o: &Options, xs: Range<u32>, ys: Range<u32>, s: Range<u32>, log2_spp: u32, seed: u32) {
        for y in ys.start..ys.end.min(self.h as u32) {
            for x in xs.start..xs.end.min(self.w as u32) {
                sample_pixel(&mut self.px[y as usize * self.w + x as usize], world, cam, o, x, y, s.clone(), log2_spp, seed);
            }
        }
    }
    pub fn color(&self) -> Vec<Vec3> {
        self.px.iter().map(|p| Vec3::from(p.sum) / p.n.max(1.0)).collect()
    }
    pub fn layers(&self) -> Layers {
        let px = &self.px;
        Layers {
            w: self.w,
            h: self.h,
            color: self.color(),
            variance: px
                .iter()
                .map(|p| {
                    let n = p.n.max(1.0);
                    let m = luminance(Vec3::from(p.sum)) / n;
                    let within = (p.sq / n - m * m).max(0.0) / n;
                    // difference of the halves sees the gain from stratification, the sample variance is less noisy: geometric middle
                    let odd = (n * 0.5).floor().max(1.0);
                    let a = luminance(Vec3::from(p.half)) / odd;
                    let b = luminance(Vec3::from(p.sum) - Vec3::from(p.half)) / (n - odd).max(1.0);
                    let halves = 0.25 * (a - b) * (a - b);
                    if n < 2.0 { m * m } else { 0.5 * within + 0.5 * halves.min(within) }
                })
                .collect(),
            albedo: px.iter().map(|p| Vec3::from(p.albedo) / p.n.max(1.0)).collect(),
            normal: px.iter().map(|p| Vec3::from(p.normal) / p.n.max(1.0)).collect(),
            distance: px.iter().map(|p| if p.hits > 0.0 { p.distance / p.hits } else { f32::INFINITY }).collect(),
        }
    }
    /// Root mean square relative noise of the image, robust against black pixels
    pub fn noise(&self) -> f32 {
        let l = self.layers();
        let mean = l.color.iter().map(|&c| luminance(c)).sum::<f32>() / l.color.len() as f32;
        (l.color.iter().zip(&l.variance).map(|(&c, v)| v / sq(luminance(c) + 0.1 * mean)).sum::<f32>() / l.color.len() as f32).sqrt()
    }
}

#[allow(clippy::too_many_arguments)]
fn sample_pixel(px: &mut Pixel, world: &World, cam: &Camera, o: &Options, x: u32, y: u32, s: Range<u32>, log2_spp: u32, seed: u32) {
    for i in s {
        let mut q = Sampler::pixel(x, y, i, log2_spp, seed);
        let (u, l) = (q.next_2d(), if cam.aperture > 0.0 { q.next_2d() } else { Vec2::ZERO });
        let mut r = Radiance::default();
        world.trace(cam.ray(x, y, u, l), cam.spread(), &mut q, o, &mut r);
        let c = r.sum;
        let add = |a: &mut [f32; 3], v: Vec3| (0..3).for_each(|k| a[k] += v[k]);
        add(&mut px.sum, c);
        if i & 1 == 1 {
            add(&mut px.half, c);
        }
        px.sq += sq(luminance(c));
        px.n += 1.0;
        add(&mut px.albedo, r.albedo);
        add(&mut px.normal, r.normal);
        if r.distance.is_finite() {
            px.distance += r.distance;
            px.hits += 1.0;
        }
    }
}
