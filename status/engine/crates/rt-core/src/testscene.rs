//! Procedural geometry and ray sets for tests and benchmarks (no files needed, identical on every target).
use crate::bvh::Ray;
use crate::camera::Camera;
use crate::material::{Material, MaterialTable};
use crate::math::*;
use crate::sampler::{hash, Sampler};
use crate::scene::{BuildOptions, Mesh, Scene, SceneBuilder};

/// Small deterministic generator (PCG32) for test data; image sampling uses `sampler`.
#[derive(Clone)]
pub struct Rng(pub u64);
impl Rng {
    pub fn new(seed: u64) -> Self {
        Rng(seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1)
    }
    pub fn u32(&mut self) -> u32 {
        let s = self.0;
        self.0 = s.wrapping_mul(6_364_136_223_846_793_005).wrapping_add(1_442_695_040_888_963_407);
        ((((s >> 18) ^ s) >> 27) as u32).rotate_right((s >> 59) as u32)
    }
    pub fn f(&mut self) -> f32 {
        ((self.u32() >> 8) as f32 * (1.0 / 16_777_216.0)).min(ONE_MINUS_EPS)
    }
    pub fn range(&mut self, a: f32, b: f32) -> f32 {
        a + (b - a) * self.f()
    }
    pub fn v2(&mut self) -> Vec2 {
        vec2(self.f(), self.f())
    }
    pub fn v3(&mut self) -> Vec3 {
        vec3(self.f(), self.f(), self.f())
    }
}

/// Bare triangle soup with shared vertices
#[derive(Clone, Default)]
pub struct Soup {
    pub p: Vec<Vec3>,
    pub i: Vec<[u32; 3]>,
}
impl Soup {
    pub fn tri(&self, i: u32) -> [Vec3; 3] {
        self.i[i as usize].map(|v| self.p[v as usize])
    }
    /// a, b, c, d counter-clockwise seen from the front
    pub fn quad(&mut self, a: Vec3, b: Vec3, c: Vec3, d: Vec3) {
        let k = self.p.len() as u32;
        self.p.extend([a, b, c, d]);
        self.i.extend([[k, k + 1, k + 2], [k, k + 2, k + 3]]);
    }
    pub fn boxy(&mut self, lo: Vec3, hi: Vec3) {
        let b = Aabb::new(lo, hi);
        let c = |i| b.corner(i);
        self.quad(c(0), c(4), c(6), c(2));
        self.quad(c(1), c(3), c(7), c(5));
        self.quad(c(0), c(1), c(5), c(4));
        self.quad(c(2), c(6), c(7), c(3));
        self.quad(c(0), c(2), c(3), c(1));
        self.quad(c(4), c(5), c(7), c(6));
    }
    pub fn sphere(&mut self, c: Vec3, r: f32, seg: u32) {
        let (nu, nv, k) = (seg * 2, seg, self.p.len() as u32);
        self.p.push(c + vec3(0.0, r, 0.0));
        for j in 1..nv {
            let (st, ct) = sincos_tau(j as f32 / nv as f32 * 0.5);
            for i in 0..nu {
                let (sp, cp) = sincos_tau(i as f32 / nu as f32);
                self.p.push(c + vec3(st * cp, ct, -st * sp) * r);
            }
        }
        self.p.push(c - vec3(0.0, r, 0.0));
        let last = self.p.len() as u32 - 1;
        let at = |j: u32, i: u32| k + 1 + (j - 1) * nu + i % nu;
        for i in 0..nu {
            self.i.push([k, at(1, i), at(1, i + 1)]);
            self.i.push([last, at(nv - 1, i + 1), at(nv - 1, i)]);
            for j in 1..nv - 1 {
                self.i.push([at(j, i), at(j + 1, i), at(j + 1, i + 1)]);
                self.i.push([at(j, i), at(j + 1, i + 1), at(j, i + 1)]);
            }
        }
    }
    pub fn append(&mut self, o: &Soup, m: &Affine3A) {
        let k = self.p.len() as u32;
        self.p.extend(o.p.iter().map(|&p| m.transform_point3(p)));
        self.i.extend(o.i.iter().map(|t| t.map(|v| v + k)));
    }
}

/// A chair-like object: slender tubes, thin panels and a finely tessellated cushion (about 1600 triangles)
pub fn chair() -> Soup {
    let mut s = Soup::default();
    for (x, z) in [(-0.22, -0.22), (0.22, -0.22), (0.22, 0.22), (-0.22, 0.22)] {
        s.boxy(vec3(x - 0.012, 0.0, z - 0.012), vec3(x + 0.012, 0.44, z + 0.012));
    }
    let k = s.p.len();
    s.sphere(Vec3::ZERO, 1.0, 20);
    for p in &mut s.p[k..] {
        *p = vec3(p.x * 0.25, 0.46 + p.y * 0.04, p.z * 0.25);
    }
    for i in 0..9 {
        let x = -0.2 + i as f32 * 0.05;
        s.boxy(vec3(x - 0.006, 0.45, 0.2), vec3(x + 0.006, 0.9, 0.215));
    }
    s.boxy(vec3(-0.24, 0.9, 0.19), vec3(0.24, 0.96, 0.225));
    s
}
/// A tree crown: `n` randomly oriented leaf cards around a trunk
pub fn tree(n: u32, seed: u64) -> Soup {
    let mut s = Soup::default();
    let mut r = Rng::new(seed);
    s.boxy(vec3(-0.12, 0.0, -0.12), vec3(0.12, 2.4, 0.12));
    for _ in 0..n {
        let d = uniform_sphere(r.v2());
        let c = vec3(0.0, 3.6, 0.0) + d * vec3(1.6, 1.4, 1.6) * r.f().cbrt();
        let f = Frame::new(uniform_sphere(r.v2()));
        let (a, b) = (f.t * 0.05, f.b * 0.09);
        s.quad(c - a - b, c + a - b, c + a + b, c - a + b);
    }
    s
}
/// The static shell of an office block: slabs, façade mullions, partitions, columns, one ground plane. World space (Y up).
pub fn shell(floors: u32) -> Soup {
    let mut s = Soup::default();
    s.quad(vec3(-150.0, 0.0, 150.0), vec3(150.0, 0.0, 150.0), vec3(150.0, 0.0, -150.0), vec3(-150.0, 0.0, -150.0));
    for f in 0..floors {
        let y = f as f32 * 4.0;
        s.boxy(vec3(0.0, y - 0.35, -27.0), vec3(71.0, y, 0.0));
        for i in 0..53 {
            let x = i as f32 * 1.355;
            s.boxy(vec3(x - 0.03, y, -0.08), vec3(x + 0.03, y + 3.65, 0.0));
            s.boxy(vec3(x - 0.03, y, -27.0), vec3(x + 0.03, y + 3.65, -26.92));
        }
        for i in 0..12 {
            let x = 5.0 + i as f32 * 5.4;
            s.boxy(vec3(x - 0.05, y, -11.0), vec3(x + 0.05, y + 2.95, -0.1));
            s.boxy(vec3(x - 0.05, y, -26.9), vec3(x + 0.05, y + 2.95, -14.0));
            s.boxy(vec3(x + 0.05, y, -11.05), vec3(x + 4.3, y + 2.95, -10.95));
            s.boxy(vec3(x + 0.05, y, -14.05), vec3(x + 4.3, y + 2.95, -13.95));
            s.boxy(vec3(x + 2.0, y, -12.6), vec3(x + 2.5, y + 3.65, -12.1));
        }
    }
    s
}
/// Positions of chairs and trees around / inside `shell`: (is_tree, placement)
pub fn props(floors: u32, per_floor: u32, trees: u32) -> Vec<(bool, Affine3A)> {
    let mut r = Rng::new(7);
    let mut v = vec![];
    for f in 0..floors {
        for _ in 0..per_floor {
            v.push((false, placement(vec3(r.range(1.0, 70.0), r.range(1.0, 26.0), f as f32 * 4.0), r.range(0.0, 360.0), 1.0)));
        }
    }
    for _ in 0..trees {
        v.push((true, placement(vec3(r.range(-60.0, 130.0), r.range(-60.0, -8.0), 0.0), r.range(0.0, 360.0), r.range(0.8, 1.5))));
    }
    v
}

/// 11-storey office shell with 660 chairs and 40 trees as one mesh: 1.6 M unique triangles
pub fn block() -> Soup {
    let mut s = shell(11);
    let (c, t) = (chair(), tree(6000, 1));
    for (is_tree, m) in props(11, 60, 40) {
        s.append(if is_tree { &t } else { &c }, &m);
    }
    s
}
/// `block` as a scene, and a camera that sees it from the street
pub fn benchmark(width: u32, height: u32) -> (Scene, Camera) {
    let mut b = SceneBuilder::new(MaterialTable::default());
    let mat = b.materials.add(Material::plain("grey", Vec3::splat(0.5), 0.5));
    let id = b.add_mesh(Mesh::soup(mat, &block()));
    b.add_instance(id, Affine3A::IDENTITY);
    (b.build(BuildOptions::default()), Camera::look_at(b_to_world(vec3(-46.0, -58.0, 6.0)), b_to_world(vec3(24.0, 6.0, 14.0)), 50.0, width, height))
}
/// Sun direction used by the benchmarks
pub const SUN: Vec3 = Vec3::new(-0.4348, 0.7246, 0.5314);

pub struct RaySets {
    /// camera rays in 8 x 8 tiles
    pub primary: Vec<Ray>,
    /// from the surfaces met by the other two sets towards the sun
    pub shadow: Vec<Ray>,
    /// diffuse bounces, up to four per camera ray, in random order
    pub incoherent: Vec<Ray>,
}
/// The rays a path tracer shoots in this view. Paths follow glass to the other side most of the time, so that rooms behind a façade are included.
pub fn ray_sets(scene: &Scene, cam: &Camera, sun: Vec3) -> RaySets {
    let (w, h) = (cam.width / 8, cam.height / 8);
    let primary: Vec<Ray> = (0..w * h * 64).map(|i| { let (t, k) = (i / 64, i % 64); cam.ray(t % w * 8 + k % 8, t / w * 8 + k / 8, vec2(0.5, 0.5), Vec2::ZERO) }).collect();
    let (mut shadow, mut incoherent) = (vec![], vec![]);
    for (i, r) in primary.iter().enumerate() {
        let mut r = *r;
        let mut q = Sampler::sequence(i as u32, 0, 3);
        for _ in 0..4 {
            let hit = scene.closest(&r);
            if !hit.is_hit() {
                break;
            }
            let s = scene.surface(&hit);
            let n = if s.ng.dot(r.dir) > 0.0 { -s.ng } else { s.ng };
            let n = if scene.materials.list[s.mat as usize].glass.is_some() && q.next_1d() < 0.6 { -n } else { n };
            let o = offset_origin(s.p, n, s.err);
            shadow.push(Ray::new(o, sun));
            r = Ray::new(o, Frame::new(n).to_world(cosine_hemisphere(q.next_2d())));
            incoherent.push(r);
        }
    }
    // neighbours in memory should not be neighbours in space
    let mut k = 1u32;
    for i in (1..incoherent.len()).rev() {
        k = hash(k);
        incoherent.swap(i, k as usize % (i + 1));
    }
    RaySets { primary, shadow, incoherent }
}
