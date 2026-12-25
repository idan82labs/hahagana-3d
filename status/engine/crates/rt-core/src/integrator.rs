//! Unidirectional path tracer with next event estimation and multiple importance sampling.
//!
//! One path walker serves three users: images (`Radiance`), the light baker (own `Visitor`s that sort light by source) and the browser (small tiles, no threads).
//! * Every vertex draws one candidate from each light strategy (sun, sky, lamps), weighted against BSDF sampling. The first vertices trace a shadow ray
//!   for each, later ones only for one candidate, chosen in proportion to its unshadowed contribution.
//! * Glass is a thin sheet: shadow rays pass through and are tinted, paths either reflect or pass straight on. Passing does not end a "BSDF sample", so sky,
//!   sun and lamps behind glass are found by both strategies.
//! * The first panes a camera ray meets are split into both branches: no noise from choosing between reflection and transmission.
use crate::bsdf::{Bsdf, Params};
use crate::bvh::Ray;
use crate::light::Lights;
use crate::material::beam_gain;
use crate::math::*;
use crate::sampler::Sampler;
use crate::scene::{Scene, Surface};
use crate::sky::Env;
use std::f32::consts::PI;

#[derive(Clone, Copy, Debug)]
pub struct Options {
    /// surface interactions after the first one (0 = direct light only)
    pub max_bounces: u32,
    /// Russian roulette starts after this many bounces
    pub rr_start: u32,
    /// number of panes seen by the camera (directly or in mirrors) whose reflected and transmitted light are both followed
    pub split_glass: u32,
    /// Surfaces with one shadow ray each for sun, sky and lamps; later ones send one in total, mostly towards the strongest. Use a large number where the
    /// sources are kept apart (light baking): the sum does not need it, the share of the weaker ones does.
    pub full_nee: u32,
    /// upper limit for one light contribution after a bounce, kilonits (0 = off): removes fireflies at the price of a little energy
    pub clamp: f32,
    /// rough surfaces for paths that already scattered diffusely: removes most caustic noise
    pub regularize: bool,
    /// Sunlight mirrored by façade glass onto diffuse surfaces, found by explicit connection (`Scene::mirrors`). With `true` and no mirrors in the scene such
    /// light is left out.
    pub sun_caustics: bool,
    /// Surfaces that send all their shadow rays (`full_nee`) look at every sun of the environment instead of one of them
    pub each_sun: bool,
    /// `World::irradiance` looks for the sun from the receiver itself (off for maps that only hold bounced sunlight)
    pub direct_sun: bool,
    /// The same for the lamps (off if the caller computes their direct light itself; it must then also ignore lamp light with `bounces` = 0)
    pub direct_lamps: bool,
}
impl Default for Options {
    fn default() -> Self {
        Options { max_bounces: 8, rr_start: 3, split_glass: 3, full_nee: 1, clamp: 0.0, regularize: true, sun_caustics: true, each_sun: false, direct_sun: true, direct_lamps: true }
    }
}

/// Where light came from
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Source {
    /// direction towards the sky
    Sky(Vec3),
    /// index into `Env::suns`
    Sun(u32),
    Lamp { channel: u8, office: u16 },
}
/// First surface that is not glass or a mirror, for denoising and picking
#[derive(Clone, Copy, Debug)]
pub struct FirstHit {
    /// share of the pixel (product of glass reflectances / transmittances on the way)
    pub weight: Vec3,
    /// reflectance; `LAMP` for things that shine
    pub albedo: Vec3,
    pub normal: Vec3,
    /// path length from the camera, metres; INFINITY = sky
    pub distance: f32,
    pub p: Vec3,
    pub inst: u32,
    pub prim: u32,
}
/// Guide value of lamps, above any reflectance: the denoiser then never mixes a lamp with the white ceiling around it
pub const LAMP: Vec3 = Vec3::splat(4.0);
/// A surface that scatters light, before light sampling there
#[derive(Clone, Copy)]
pub struct Contact<'a> {
    pub surface: &'a Surface,
    /// arriving on the outside
    pub front: bool,
    /// radiance leaving towards the path x `weight` = contribution to the result
    pub weight: Vec3,
    /// share of evenly distributed light that is reflected towards the path
    pub albedo: Vec3,
    /// scatterings between this surface and the camera or receiver, this one included: light straight from its source gets this number
    pub bounces: u32,
}
/// What a visitor has added itself, so that the path tracer must leave it out
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Known {
    Nothing,
    /// light straight from the sun(s), mirrored sunlight included
    Sun,
    /// all light: the path ends here
    Everything,
}
/// Receives what a path finds
pub trait Visitor {
    /// `value` = radiance x path throughput (x weights). `bounces` = how often the light was scattered or mirrored between its source and the camera (or the
    /// receiver of `World::irradiance`); 0 = straight from the source, possibly through glass.
    fn light(&mut self, src: Source, bounces: u32, value: Vec3);
    /// Wants to hear by `lit` how the light of the sky came here? Costs nothing when false
    #[inline(always)]
    fn sorts(&self) -> bool {
        false
    }
    /// Called before light from the sky if `sorts`: how much of it was scattered by a matt surface on its way, per colour. The rest is a mirror image
    #[inline(always)]
    fn lit(&mut self, _: Vec3) {}
    /// How much of a sky that a pane mirrors counts as light (0 = as the eye sees it)
    #[inline(always)]
    fn pane(&self) -> f32 {
        0.0
    }
    #[inline(always)]
    fn first(&mut self, _: &FirstHit) {}
    /// Lets the light baker add what it already knows about a surface
    #[inline(always)]
    fn surface(&mut self, _: &Contact) -> Known {
        Known::Nothing
    }
}
/// Sums everything up
#[derive(Clone, Copy, Debug, Default)]
pub struct Radiance {
    pub sum: Vec3,
    pub albedo: Vec3,
    pub normal: Vec3,
    pub distance: f32,
    seen: bool,
}
impl Visitor for Radiance {
    #[inline(always)]
    fn light(&mut self, _: Source, _: u32, v: Vec3) {
        self.sum += v;
    }
    #[inline(always)]
    fn first(&mut self, f: &FirstHit) {
        let w = luminance(f.weight);
        self.albedo += f.weight * f.albedo;
        self.normal += f.normal * w;
        if !self.seen || w > 0.5 {
            self.distance = f.distance;
            self.seen = true;
        }
    }
}

struct Receiver<'a, V>(&'a mut V);
impl<V: Visitor> Visitor for Receiver<'_, V> {
    #[inline(always)]
    fn light(&mut self, src: Source, bounces: u32, value: Vec3) {
        self.0.light(src, bounces - 1, value * PI);
    }
    #[inline(always)]
    fn sorts(&self) -> bool {
        self.0.sorts()
    }
    #[inline(always)]
    fn lit(&mut self, share: Vec3) {
        self.0.lit(share);
    }
    #[inline(always)]
    fn pane(&self) -> f32 {
        self.0.pane()
    }
    #[inline(always)]
    fn surface(&mut self, c: &Contact) -> Known {
        self.0.surface(&Contact { weight: c.weight * PI, bounces: c.bounces - 1, ..*c })
    }
}

/// Everything a ray can meet. Cheap to copy; share it between threads.
#[derive(Clone, Copy)]
pub struct World<'a> {
    pub scene: &'a Scene,
    pub lights: &'a Lights,
    pub env: &'a Env,
}

/// Path state between two surfaces
#[derive(Clone, Copy)]
struct Path {
    ray: Ray,
    beta: Vec3,
    /// density of the last scattering direction; INFINITY = mirror or camera: light found next cannot come from light sampling
    pdf: f32,
    /// last scattering vertex, for the lamps' density
    from: Vec3,
    from_n: Vec3,
    /// distance since `from` (panes in between do not reset it)
    dist: f32,
    bounces: u32,
    /// only glass and mirrors so far
    specular: bool,
    /// no surface other than glass so far
    primary: bool,
    /// footprint width and its growth per metre
    width: f32,
    spread: f32,
    /// panes passed or mirrors since the start
    events: u32,
    /// reflections at façade glass since the last diffuse vertex; sunlight on such paths is found by `mirrored_sun`
    mirrored: bool,
    /// panes for which both branches may still be followed
    splits: u32,
    /// path length from the camera
    total: f32,
    /// share of what is found next that has been scattered by a matt surface
    lit: Vec3,
}

#[inline(always)]
fn mis(a: f32, b: f32) -> f32 {
    // power heuristic, safe for very large densities
    if a == f32::INFINITY {
        return 1.0;
    }
    let r = b / a;
    1.0 / (1.0 + r * r)
}

impl World<'_> {
    /// Light arriving along a ray. `spread` = growth of the pixel footprint per metre (texture filtering)
    pub fn trace(&self, ray: Ray, spread: f32, s: &mut Sampler, o: &Options, v: &mut impl Visitor) {
        self.walk(Path { ray, beta: Vec3::ONE, pdf: f32::INFINITY, from: ray.org, from_n: Vec3::ZERO, dist: 0.0, bounces: 0, specular: true, primary: true, width: 0.0, spread, events: 0, mirrored: false, splits: o.split_glass, total: 0.0, lit: Vec3::ZERO }, s, o, v);
    }
    /// One sample of the irradiance (kilolux) on a surface element at `p` with unit normal `n`: the contributions' mean is E, light directly from the
    /// sun, sky or a lamp has `bounces` = 0. `err` = distance by which rays start above the surface.
    pub fn irradiance(&self, p: Vec3, n: Vec3, err: f32, s: &mut Sampler, o: &Options, v: &mut impl Visitor) {
        if o.direct_lamps || o.direct_sun || self.env.sampled {
            let path = Path { ray: Ray::new(p, n), beta: Vec3::ONE, pdf: 0.0, from: p, from_n: n, dist: 0.0, bounces: 0, specular: true, primary: false, width: 0.0, spread: 0.5, events: 0, mirrored: false, splits: 0, total: 0.0, lit: Vec3::ONE };
            self.next_event(&Bsdf::lambert(Vec3::ONE, n, n, n), p, p, err, &path, o.direct_sun, s, o, &mut Receiver(&mut *v));
        }
        let u = s.next_2d();
        self.irradiance_towards(p, n, err, u, 1.0, s, o, v);
    }
    /// The part of `irradiance` that arrives from one direction, chosen by the caller: `u` on the unit square is mapped to the hemisphere evenly in projected solid
    /// angle, `weight` = how much less often than evenly this `u` is chosen
    #[allow(clippy::too_many_arguments)]
    pub fn irradiance_towards(&self, p: Vec3, n: Vec3, err: f32, u: Vec2, weight: f32, s: &mut Sampler, o: &Options, v: &mut impl Visitor) {
        // a white surface in front of a camera, whose radiance is E / π and whose own scattering does not count
        let Some((d, w, pdf)) = Bsdf::lambert(Vec3::ONE, n, n, n).sample(u, 0.5) else { return };
        let path = Path { ray: Ray::new(offset_origin(p, n, err), d), beta: w * weight, pdf: pdf / weight, from: p, from_n: n, dist: 0.0, bounces: 1, specular: false, primary: false, width: 0.0, spread: 0.5, events: 0, mirrored: false, splits: 0, total: 0.0, lit: Vec3::ONE };
        self.walk(path, s, o, &mut Receiver(v));
    }

    fn walk(&self, start: Path, s: &mut Sampler, o: &Options, v: &mut impl Visitor) {
        // branches waiting to be followed (split panes)
        let mut stack = [start; 8];
        let mut n = 1usize;
        while n > 0 {
            n -= 1;
            let mut p = stack[n];
            while let Some(q) = self.step(&mut p, s, o, v) {
                if let Some(q) = q {
                    if n < stack.len() {
                        stack[n] = q;
                        n += 1;
                    }
                }
            }
        }
    }

    /// Advance to the next surface. `None`: the path ended; `Some(Some(_))`: a second branch was split off.
    #[inline]
    fn step(&self, p: &mut Path, s: &mut Sampler, o: &Options, v: &mut impl Visitor) -> Option<Option<Path>> {
        let sc = self.scene;
        let hit = sc.closest(&p.ray);
        if !hit.is_hit() {
            self.escape(p, o, v);
            return None;
        }
        p.dist += hit.t;
        p.total += hit.t;
        p.width += p.spread * hit.t;
        let sf = sc.surface(&hit);
        let d = p.ray.dir;
        let front = sf.ng.dot(d) < 0.0;
        let ng = if front { sf.ng } else { -sf.ng };
        let m = &sc.materials.list[sf.mat as usize];

        if let Some(g) = &m.glass {
            if g.is_opaque() && !front {
                // back of a spandrel panel: painted sheet metal
                return self.shade(p, &sf, ng, front, &Params { base: Vec3::splat(0.5), ..Default::default() }, ng, None, s, o, v).then_some(None);
            }
            if sf.closed && !front {
                // far side of a modelled pane: its near side already did everything
                p.ray = Ray::new(offset_origin(sf.p, -ng, sf.err), d);
                p.events += 1;
                return (p.events < 64).then_some(None);
            }
            return self.pane(p, &sf, ng, front, g, s, o, v);
        }

        if m.is_emissive() {
            self.emitter(p, &sf, front, hit.t, o, v);
        }
        let n = if front { sf.ns } else { -sf.ns };
        let (mut q, ns) = sc.params(&sf, n, p.width);
        if m.is_emissive() && max3(q.base) < 0.02 {
            // a black lamp reflects nothing worth following
            if p.primary {
                v.first(&FirstHit { weight: p.beta, albedo: LAMP, normal: n, distance: p.total, p: sf.p, inst: sf.inst, prim: sf.prim });
            }
            return None;
        }
        if o.regularize && !p.specular {
            q.rough = q.rough.max(0.25);
            q.coat_rough = q.coat_rough.max(0.25);
        }
        self.shade(p, &sf, ng, front, &q, ns, None, s, o, v).then_some(None)
    }

    /// Light from outside the scene
    #[inline]
    fn escape(&self, p: &Path, o: &Options, v: &mut impl Visitor) {
        let d = p.ray.dir;
        let l = self.env.radiance(d);
        if l != Vec3::ZERO {
            let w = if p.pdf == f32::INFINITY { 1.0 } else { mis(p.pdf, self.env.pdf(d)) };
            v.lit(if p.mirrored { p.lit.max(Vec3::splat(v.pane())) } else { p.lit });
            v.light(Source::Sky(d), p.bounces + p.mirrored as u32, self.limit(p.beta * l * w, p, o));
        }
        for (i, sun) in self.env.suns.iter().enumerate() {
            if sun.contains(d) && !(p.mirrored && o.sun_caustics && !p.specular) {
                let w = if p.pdf == f32::INFINITY { 1.0 } else { mis(p.pdf, sun.pdf()) };
                v.light(Source::Sun(i as u32), p.bounces + p.mirrored as u32, self.limit(p.beta * sun.radiance * w, p, o));
            }
        }
        if p.primary {
            v.first(&FirstHit { weight: p.beta, albedo: Vec3::ONE, normal: Vec3::ZERO, distance: f32::INFINITY, p: Vec3::ZERO, inst: u32::MAX, prim: 0 });
        }
    }
    #[inline]
    fn emitter(&self, p: &Path, sf: &Surface, front: bool, _t: f32, o: &Options, v: &mut impl Visitor) {
        let l = self.scene.emission(sf.mat, sf.office, front);
        if l == Vec3::ZERO {
            return;
        }
        let m = &self.scene.materials.list[sf.mat as usize];
        let mut w = beam_gain(m.beam, sf.ng.dot(p.ray.dir).abs());
        if p.pdf != f32::INFINITY {
            if let Some(id) = self.lights.of_hit(sf.inst, sf.prim) {
                w *= mis(p.pdf, self.lights.pdf(p.from, p.from_n, id, p.ray.dir, p.dist));
            }
        }
        v.light(Source::Lamp { channel: m.channel, office: sf.office }, p.bounces + p.mirrored as u32, self.limit(p.beta * l * w, p, o));
    }
    #[inline(always)]
    fn limit(&self, c: Vec3, p: &Path, o: &Options) -> Vec3 {
        if !c.is_finite() {
            return Vec3::ZERO;
        }
        if o.clamp > 0.0 && !p.specular {
            let m = max3(c);
            if m > o.clamp {
                return c * (o.clamp / m);
            }
        }
        c
    }

    /// Thin glass: reflect and / or pass
    #[inline]
    #[allow(clippy::too_many_arguments)]
    fn pane(&self, p: &mut Path, sf: &Surface, ng: Vec3, front: bool, g: &crate::glass::Glass, s: &mut Sampler, o: &Options, v: &mut impl Visitor) -> Option<Option<Path>> {
        let d = p.ray.dir;
        p.events += 1;
        if p.events > 64 {
            return None;
        }
        // every pane is a slightly different mirror
        let (mut g, mut n) = (*g, if front { sf.ns } else { -sf.ns });
        let mut mirror = n;
        if let Some(pane) = &sf.pane {
            let side = if front { 1.0 } else { -1.0 };
            let [outer, inner] = g.normals(sf.ng, sf.uv, pane).map(|n| n * side);
            g = g.of(pane);
            (n, mirror) = (outer, outer);
            // the second image comes from the inner sheet, behind the glass and coating of the first
            if g.ghost > 0.0 && s.next_1d() < g.ghost * g.rt(-n.dot(d), front).1.y / g.t.y {
                mirror = inner;
            }
        }
        if -n.dot(d) < 1e-3 {
            n = ng;
        }
        let (mut r, mut t) = g.rt(-n.dot(d), front);
        // frosted markings: a spot blurs what is behind it and glows itself
        let spot = g.mark != 0 && sf.pane.as_ref().is_some_and(|q| { let m = g.marking(sf.uv, q); m > 0.0 && s.next_1d() < m });
        let (mirrored, ahead, around, cone) = crate::glass::FROST;
        if spot {
            (r, t) = (r * mirrored, t * (ahead + around));
        }
        let mut dir_r = reflect(-d, mirror);
        if dir_r.dot(ng) < 1e-4 {
            dir_r = reflect(-d, ng);
        }
        let reflected = |p: &Path, w: Vec3| Path {
            ray: Ray::new(offset_origin(sf.p, ng, sf.err), dir_r),
            beta: p.beta * w,
            pdf: f32::INFINITY,
            from: sf.p,
            dist: 0.0,
            mirrored: true,
            ..*p
        };
        let opaque = g.is_opaque();
        // light that gets through; false: the path ends here
        let through = |p: &mut Path, s: &mut Sampler, v: &mut _| -> bool {
            let mut w = d;
            if spot {
                if s.next_1d() * (ahead + around) < around {
                    return self.shade(p, sf, ng, front, &Params { base: Vec3::ONE, spec: 0.0, rough: 1.0, trans: 0.5, ..Default::default() }, n, None, s, o, v);
                }
                // The way straight on counts for light samples as well (`Scene::transmittance`), so the density of the ray stays what it was
                let (u, f) = (s.next_2d(), Frame::new(d));
                let (sin, cos) = (u.y * std::f32::consts::TAU).sin_cos();
                w = (d + (f.t * cos + f.b * sin) * (cone * u.x.sqrt())).normalize();
                if w.dot(ng) > -1e-3 {
                    w = d;
                }
            }
            p.ray = Ray::new(offset_origin(sf.p, -ng, sf.err), w);
            true
        };
        if p.specular && p.splits > 0 && max3(p.beta * r) > 0.004 {
            // follow both
            p.splits -= 1;
            let q = reflected(p, r);
            if opaque {
                p.beta *= t;
                self.shade(p, sf, ng, front, &Params { base: g.backing, spec: 0.0, rough: 0.6, ..Default::default() }, n, Some(g), s, o, v).then_some(Some(q)).or_else(|| { *p = q; Some(None) })
            } else {
                p.beta *= t;
                through(p, s, v).then_some(Some(q)).or_else(|| { *p = q; Some(None) })
            }
        } else {
            let (wr, wt) = (luminance(p.beta * r), luminance(p.beta * t) * if opaque { luminance(g.backing).max(0.05) } else { 1.0 });
            if wr + wt <= 0.0 {
                return None;
            }
            let q = (wr / (wr + wt)).clamp(0.02, 0.98);
            if s.next_1d() < q {
                *p = reflected(p, r / q);
                Some(None)
            } else {
                p.beta *= t / (1.0 - q);
                if opaque {
                    self.shade(p, sf, ng, front, &Params { base: g.backing, spec: 0.0, rough: 0.6, ..Default::default() }, n, Some(g), s, o, v).then_some(None)
                } else {
                    through(p, s, v).then_some(None)
                }
            }
        }
    }

    /// Direct light and next direction at an opaque surface. Returns false if the path ends here.
    #[inline]
    #[allow(clippy::too_many_arguments)]
    fn shade(&self, p: &mut Path, sf: &Surface, ng: Vec3, front: bool, q: &Params, ns: Vec3, cover: Option<crate::glass::Glass>, s: &mut Sampler, o: &Options, v: &mut impl Visitor) -> bool {
        let wo = -p.ray.dir;
        // shading normals must not look away from the viewer
        let c = ns.dot(wo);
        let ns = if c < 0.02 { (ns + wo * (0.02 - c)).normalize_or(ng) } else { ns };
        let mut b = Bsdf::new(q, ns, ng, wo);
        b.cover = cover;
        if p.primary {
            v.first(&FirstHit { weight: p.beta, albedo: if self.scene.emission(sf.mat, sf.office, front) != Vec3::ZERO { LAMP } else { (b.diffuse_albedo() + b.specular_albedo()).min(Vec3::ONE) }, normal: ns, distance: p.total, p: sf.p, inst: sf.inst, prim: sf.prim });
        }
        if p.bounces > o.max_bounces {
            return false; // the previous surface was the last one; this ray only looked for the light sources behind it
        }
        let known = v.surface(&Contact { surface: sf, front, weight: p.beta, albedo: (b.diffuse_albedo() + b.specular_albedo()).min(Vec3::ONE), bounces: p.bounces + 1 });
        if known == Known::Everything {
            return false;
        }
        let shadow_p = if front { sf.shadow_p } else { sf.p };
        self.next_event(&b, sf.p, shadow_p, sf.err, p, known == Known::Nothing, s, o, v);
        let (u, uc) = (s.next_2d(), s.next_1d());
        let Some((d, w, pdf)) = b.sample(u, uc) else { return false };
        p.beta *= w;
        if v.sorts() {
            p.lit = matt_share(&b, d, w * pdf, p.lit);
        }
        if p.bounces >= o.rr_start {
            let k = max3(p.beta).clamp(0.05, 0.97);
            if s.next_1d() >= k {
                return false;
            }
            p.beta /= k;
        }
        let side = if d.dot(ng) < 0.0 { -1.0 } else { 1.0 };
        p.ray = Ray::new(offset_origin(sf.p, ng * side, sf.err), d);
        p.pdf = pdf;
        p.from = sf.p;
        p.from_n = if b.is_translucent() { Vec3::ZERO } else { ns };
        p.dist = 0.0;
        p.bounces += 1;
        p.mirrored = false;
        p.primary = false;
        // a smooth metal keeps the camera's sharp view, anything rougher widens the footprint
        p.specular &= pdf > 3000.0;
        p.spread = p.spread.max((0.12 / pdf.sqrt()).min(0.35));
        true
    }

    /// Light sampling at a vertex: one candidate per strategy, then shadow rays
    #[inline]
    #[allow(clippy::too_many_arguments)]
    fn next_event(&self, b: &Bsdf, p: Vec3, shadow_p: Vec3, err: f32, path: &Path, sunlight: bool, s: &mut Sampler, o: &Options, v: &mut impl Visitor) {
        const NONE: Candidate = Candidate { src: Source::Sun(0), dir: Vec3::ZERO, dist: 0.0, c: Vec3::ZERO, mirror: None, lit: Vec3::ZERO };
        let n = if b.is_translucent() { Vec3::ZERO } else { b.normal() };
        let ng = b.geometric_normal();
        let all = path.bounces < o.full_nee;
        let mut cand = [NONE; 4];
        // --- sun(s)
        let suns = &self.env.suns;
        if sunlight && !suns.is_empty() {
            let u = s.next_2d();
            let k = suns.len();
            let each = o.each_sun && all;
            let (picks, pick) = if k == 1 || each { (0..k, 1.0) } else { let i = ((s.next_1d() * k as f32) as usize).min(k - 1); (i..i + 1, k as f32) };
            for i in picks {
                let sun = &suns[i];
                if sun.dir.dot(ng) > -0.01 || b.is_translucent() {
                    let d = sun.sample(u);
                    let (f, pb) = b.eval(d);
                    if f != Vec3::ZERO {
                        let x = Candidate { src: Source::Sun(i as u32), dir: d, dist: f32::INFINITY, c: f * sun.radiance * (mis(sun.pdf(), pb) * sun.solid_angle() * pick), mirror: None, lit: Vec3::ZERO };
                        if each {
                            self.shoot(&x, 1.0, p, shadow_p, ng, err, path, o, v);
                        } else {
                            cand[0] = x;
                        }
                    }
                }
                // Sunlight that arrives by one reflection at façade glass: the bright patches in front of a glass building and on the houses opposite. All
                // panes of a façade share a normal, so the mirrored sun is a direction: look there, and if there is glass, whether it sees the sun.
                // (`escape` leaves this light out for paths that find it by chance.)
                let m = &self.scene.mirrors;
                if o.sun_caustics && !m.is_empty() {
                    let j = if m.len() == 1 { 0 } else { ((s.next_1d() * m.len() as f32) as usize).min(m.len() - 1) };
                    for (j, f) in m.iter().enumerate().filter(|(q, _)| all || *q == j) {
                        let ds = sun.sample(u);
                        let c = ds.dot(f.normal);
                        let d = -reflect(ds, f.normal); // where the receiver sees the mirrored sun
                        if c < 0.01 || (d.dot(ng) <= 0.0 && !b.is_translucent()) {
                            continue; // the sun is behind this façade, or the façade behind the receiver
                        }
                        let (e, _) = b.eval(d);
                        if e == Vec3::ZERO {
                            continue;
                        }
                        let w = sun.solid_angle() * pick * if all { 1.0 } else { m.len() as f32 };
                        let x = Candidate { src: Source::Sun(i as u32), dir: d, dist: f32::INFINITY, c: e * sun.radiance * f.glass.rt(c, true).0 * w, mirror: Some((j as u32, ds)), lit: Vec3::ZERO };
                        if all {
                            self.shoot(&x, 1.0, p, shadow_p, ng, err, path, o, v);
                        } else {
                            cand[3] = x;
                        }
                    }
                }
            }
        }
        // --- sky
        if self.env.mean > 0.0 && self.env.sampled {
            let (d, pl) = self.env.sample(s.next_2d());
            let (f, pb) = b.eval(d);
            if f != Vec3::ZERO && pl > 0.0 {
                let lit = if v.sorts() { matt_share(b, d, f, path.lit) } else { Vec3::ZERO };
                cand[1] = Candidate { src: Source::Sky(d), dir: d, dist: f32::INFINITY, c: f * self.env.radiance(d) * (mis(pl, pb) / pl), mirror: None, lit };
            }
        }
        // --- lamps
        if !self.lights.is_empty() && (o.direct_lamps || path.bounces > 0) {
            let (u, uc) = (s.next_2d(), s.next_1d());
            let root = self.lights.root(p, n);
            if let Some(l) = self.lights.sample(p, n, &root, uc, u) {
                let (f, pb) = b.eval(l.dir);
                if f != Vec3::ZERO {
                    let q = &self.lights.list[l.light as usize];
                    cand[2] = Candidate { src: Source::Lamp { channel: q.channel, office: q.office }, dir: l.dir, dist: l.dist, c: f * l.radiance * (mis(l.pdf, pb) / l.pdf), mirror: None, lit: Vec3::ZERO };
                }
            }
        }
        if all {
            for c in cand[..3].iter().filter(|c| c.c != Vec3::ZERO) {
                self.shoot(c, 1.0, p, shadow_p, ng, err, path, o, v);
            }
            return;
        }
        let w = cand.map(|c| if c.c.is_finite() { luminance(path.beta * c.c) } else { 0.0 });
        let sum: f32 = w.iter().sum();
        if sum <= 0.0 {
            return;
        }
        let mut x = s.next_1d() * sum;
        let mut k = 0;
        for (i, &q) in w.iter().enumerate() {
            if q > 0.0 {
                k = i;
                if x < q {
                    break;
                }
                x -= q;
            }
        }
        self.shoot(&cand[k], sum / w[k], p, shadow_p, ng, err, path, o, v);
    }

    /// Shadow ray(s) for one light candidate, scaled by `k`
    #[inline]
    #[allow(clippy::too_many_arguments)]
    fn shoot(&self, c: &Candidate, k: f32, p: Vec3, shadow_p: Vec3, ng: Vec3, err: f32, path: &Path, o: &Options, v: &mut impl Visitor) {
        let side = if c.dir.dot(ng) < 0.0 { -1.0 } else { 1.0 };
        let org = offset_origin(if side > 0.0 { shadow_p } else { p }, ng * side, err);
        if let Some((j, ds)) = c.mirror {
            let f = &self.scene.mirrors[j as usize];
            let Some((tint, q, qn, qerr)) = self.scene.find_mirror(&Ray::new(org, c.dir), f) else { return };
            let tr = self.scene.transmittance(&Ray::new(offset_origin(q, qn, qerr), ds));
            if tr != Vec3::ZERO {
                v.light(c.src, path.bounces + 2, self.limit(path.beta * c.c * tint * tr * k, path, o));
            }
            return;
        }
        let ray = if c.dist.is_finite() {
            // aim at the chosen point of the lamp from the offset origin and stop just short of it
            let to = p + c.dir * c.dist - org;
            let l = to.length();
            Ray::segment(org, to / l, l * 0.9999 - 2.0 * err)
        } else {
            Ray::new(org, c.dir)
        };
        let tr = self.scene.transmittance(&ray);
        if tr != Vec3::ZERO {
            v.lit(c.lit);
            v.light(c.src, path.bounces + 1, self.limit(path.beta * c.c * tr * k, path, o));
        }
    }
}

/// Light sample waiting for its shadow ray
#[derive(Clone, Copy)]
struct Candidate {
    src: Source,
    dir: Vec3,
    dist: f32,
    /// unshadowed contribution
    c: Vec3,
    /// façade of `Scene::mirrors` in which the sun is seen, and the direction from there to the sun
    mirror: Option<(u32, Vec3)>,
    lit: Vec3,
}
/// How much of the light from `d` has been scattered by a matt surface once it leaves this one, if `lit` of what is mirrored was before: `f` = value of the whole surface
fn matt_share(b: &Bsdf, d: Vec3, f: Vec3, lit: Vec3) -> Vec3 {
    let part = Vec3::select(f.cmpgt(Vec3::ZERO), b.diffuse_part(d) / f.max(Vec3::splat(1e-20)), Vec3::ZERO).clamp(Vec3::ZERO, Vec3::ONE);
    part + (Vec3::ONE - part) * lit.max(Vec3::splat(b.dull()))
}
