//! Luminaires as lights. Every connected glowing patch of a mesh becomes one entry: rectangle, disc, sphere or tube. `Floor::place` puts them into a floor and asks its
//! hierarchy which of them a square of 2 m really sees; `Floor::table` writes what a shader needs to choose from them (rtLight… in src/rt/trace.glsl.js).
use crate::cells::Cell;
use crate::trace::{Stats, World};
use rt_core::math::*;
use std::collections::HashMap;
use std::f32::consts::PI;

pub const RECT: u8 = 0;
pub const DISC: u8 = 1;
pub const SPHERE: u8 = 2;
pub const TUBE: u8 = 3;
/// kilocandela: what gives less than 3 lux at 1 m is left to the rays that hit it
const FAINT: f32 = 0.003;
/// longest piece of a light line, metres
const PIECE: f32 = 1.6;

/// What a glowing material sends out: knits, group of lamps, exponent of its beam (1 = the same brightness from all sides; rt_core::Material::beam)
#[derive(Clone, Copy, Debug)]
pub struct Glow {
    pub rgb: Vec3,
    pub channel: u8,
    pub beam: f32,
}
#[derive(Clone, Copy, Debug)]
pub struct Light {
    pub at: Vec3,
    /// where it shines
    pub n: Vec3,
    /// direction of the first half axis; tube: along it
    pub u: Vec3,
    /// half axes (m); sphere: radius twice; tube: half length, radius
    pub h: Vec2,
    pub rgb: Vec3,
    pub beam: f32,
    /// glowing strip on both long sides: its area as a share of the front
    pub side: f32,
    pub shape: u8,
    pub channel: u8,
    pub office: u16,
    /// lamp on a desk or a screen, not one of the ceiling: up to 8 knits and no beam (uber_light.glsl.js)
    pub low: bool,
    /// m: so far in front of it lies its glass in the hierarchy, whose things are simpler than those that are drawn; shadow rays end before that
    pub lid: f32,
}

/// Radiance of a lamp with a beam at the cosine `c` of the angle to its axis, compared with an even one of the same flux
fn gain(beam: f32, c: f32) -> f32 {
    if beam <= 1.0 { 1.0 } else { 0.5 * (beam + 1.0) * c.max(0.0).powf(beam - 1.0) }
}
/// Edge of a polygon on the unit sphere: cross product x angle / (2 pi sin angle), fitted (Hill and Heitz, Real-Time Polygonal-Light Shading)
fn edge(a: Vec3, b: Vec3) -> Vec3 {
    let x = a.dot(b);
    let y = x.abs();
    let v = (0.854_398_5 + (0.496_515_5 + 0.014_520_6 * y) * y) / (3.417_594 + (4.161_672_4 + y) * y);
    a.cross(b) * if x > 0.0 { v } else { 0.5 / (1.0 - x * x).max(1e-7).sqrt() - v }
}
/// Cosine at the receiver for a light that covers the share `f` of the hemisphere around a direction with the cosine `c`: soft where the horizon cuts it
fn wrap(c: f32, f: f32) -> f32 {
    let s = f.min(1.0).sqrt();
    if c < s { (s + c).max(0.0).powi(2) / (4.0 * s).max(1e-6) } else { c }
}
impl Light {
    /// area seen from the front (tube: from the side)
    pub fn area(&self) -> f32 {
        self.h.x * self.h.y * if self.shape == RECT || self.shape == TUBE { 4.0 } else { PI }
    }
    /// luminous intensity on the axis, kilocandela
    pub fn power(&self) -> f32 {
        luminance(self.rgb) * self.area() * gain(self.beam, 1.0)
    }
    /// Illuminance (kilolux) at `p` with normal `n` if nothing is in between. An even rectangle is exact, every other shape counts as the rectangle that looks the same from there
    pub fn guess(&self, p: Vec3, n: Vec3) -> Vec3 {
        let c = self.at - p;
        let d2 = c.length_squared().max(1e-8);
        let l = c / d2.sqrt();
        let front = if self.shape >= SPHERE { 1.0 } else { -l.dot(self.n) };
        if front <= 0.0 {
            return Vec3::ZERO;
        }
        if self.shape == SPHERE {
            let f = (self.h.x * self.h.x / d2).min(1.0);
            return self.rgb * (PI * f * wrap(l.dot(n), f));
        }
        // a tube turns its side to everybody
        let v = if self.shape == TUBE { self.u.cross(l).normalize_or(self.n) } else { self.n.cross(self.u) };
        let e = if d2 > 25.0 * self.h.length_squared() {
            let front = if self.shape == TUBE { self.u.cross(l).length() } else { front };
            self.area() * front * l.dot(n).max(0.0) / d2
        } else {
            let k = if self.shape == DISC { 0.886_227 } else { 1.0 };
            let (a, b) = (self.u * (self.h.x * k), v * (self.h.y * k));
            let q = [c - a - b, c + a - b, c + a + b, c - a + b].map(|q| q.normalize_or(l));
            let s = edge(q[0], q[1]) + edge(q[1], q[2]) + edge(q[2], q[3]) + edge(q[3], q[0]);
            let f = s.length().max(1e-9);
            let s = if s.dot(l) < 0.0 { -s } else { s };
            PI * f * wrap(s.dot(n) / f, f)
        };
        let side = if self.side > 0.0 { self.area() * self.side * l.dot(v).abs() * l.dot(n).max(0.0) / (d2 * (d2 + self.h.x * self.h.x)).sqrt() } else { 0.0 };
        self.rgb * ((e + side) * gain(self.beam, front))
    }
    /// the same light somewhere else
    pub fn moved(&self, m: &Affine3A) -> Light {
        let (a, b) = (m.transform_vector3(self.u * self.h.x), m.transform_vector3(self.n.cross(self.u) * self.h.y));
        let (hu, hv) = (a.length(), b.length());
        let u = a / hu.max(1e-9);
        let round = self.shape == SPHERE;
        Light { at: m.transform_point3(self.at), u, n: u.cross(b).normalize_or(self.n), h: if round { Vec2::splat((hu * hv).sqrt()) } else { vec2(hu, hv) }, ..*self }
    }
}

// ------------------------------------------------------------------------------------------------- from triangles to lights
struct Tri {
    p: [Vec3; 3],
    n: Vec3,
    a: f32,
    row: u16,
    office: u16,
    /// corners: in the mesh, and welded
    v: [u32; 3],
    w: [u32; 3],
}
/// Rectangle around points in a plane
struct Fit {
    at: Vec3,
    u: Vec3,
    h: Vec2,
}
impl Fit {
    fn area(&self) -> f32 {
        4.0 * self.h.x * self.h.y
    }
}
/// Smallest one with a side along one of the triangles' edges; `at` is as far out along `n` as the outermost point
fn fit(t: &[&Tri], n: Vec3) -> Fit {
    let (e1, e2) = onb(n);
    let q: Vec<Vec2> = t.iter().flat_map(|t| t.p).map(|p| vec2(p.dot(e1), p.dot(e2))).collect();
    let mut tried = [false; 90];
    let mut best = (f32::MAX, Vec2::X, Vec2::ZERO, Vec2::ZERO);
    for c in q.chunks_exact(3) {
        for i in 0..3 {
            let d = (c[(i + 1) % 3] - c[i]).normalize_or(Vec2::X);
            let k = (d.y.atan2(d.x).to_degrees().rem_euclid(90.0) as usize).min(89);
            if std::mem::replace(&mut tried[k], true) {
                continue;
            }
            let turn = |p: &Vec2| vec2(p.dot(d), d.perp_dot(*p));
            let (lo, hi) = q.iter().map(turn).fold((Vec2::MAX, Vec2::MIN), |(lo, hi), p| (lo.min(p), hi.max(p)));
            let s = (hi - lo).element_product();
            if s < best.0 {
                best = (s, d, lo, hi);
            }
        }
    }
    let (_, d, lo, hi) = best;
    let (u, v) = (e1 * d.x + e2 * d.y, e2 * d.x - e1 * d.y);
    let (c, h) = ((lo + hi) * 0.5, (hi - lo) * 0.5);
    let out = t.iter().flat_map(|t| t.p).map(|p| p.dot(n)).fold(f32::MIN, f32::max);
    let at = u * c.x + v * c.y + n * out;
    if h.x >= h.y { Fit { at, u, h } } else { Fit { at, u: v, h: vec2(h.y, h.x) } }
}
fn sum(t: &[&Tri]) -> (f32, Vec3, Vec3) {
    let a: f32 = t.iter().map(|t| t.a).sum();
    let f = t.iter().map(|t| t.n * t.a).sum();
    (a, f, t.iter().map(|t| (t.p[0] + t.p[1] + t.p[2]) * (t.a / 3.0)).sum::<Vec3>() / a.max(1e-12))
}
/// Direction in which the points spread most, or least
fn spread(t: &[&Tri], c: Vec3, least: bool) -> Vec3 {
    let mut m = Mat3::ZERO;
    for t in t {
        for p in t.p {
            let q = p - c;
            m += Mat3::from_cols(q * q.x, q * q.y, q * q.z) * t.a;
        }
    }
    if least {
        m = Mat3::from_diagonal(Vec3::splat(m.x_axis.x + m.y_axis.y + m.z_axis.z)) - m;
    }
    let mut v = [m.x_axis, m.y_axis, m.z_axis].into_iter().max_by(|a, b| a.length_squared().total_cmp(&b.length_squared())).unwrap().normalize_or(Vec3::X);
    for _ in 0..32 {
        v = (m * v).normalize_or(v);
    }
    v
}
/// A band around a hole: smallest and largest distance of its corners from the middle
fn ring(t: &[&Tri], c: Vec3, n: Vec3) -> Option<f32> {
    let r = |p: Vec3| (p - c).reject_from(n).length();
    let (lo, hi) = t.iter().flat_map(|t| t.p).map(r).fold((f32::MAX, 0f32), |(a, b), r| (a.min(r), b.max(r)));
    (t.len() >= 16 && lo > 0.7 * hi).then_some(hi)
}

/// Lights of one patch, with the area that shines
fn shapes(t: &[&Tri], g: &Glow, office: u16) -> Vec<Light> {
    let (a, f, c) = sum(t);
    let light = |shape, at, n, u, h: Vec2, area: f32| {
        let l = Light { at, n, u, h, rgb: Vec3::ONE, beam: g.beam, side: 0.0, shape, channel: g.channel, office, low: g.beam <= 1.0 && g.rgb.max_element() <= 8.0, lid: 0.0 };
        Light { rgb: g.rgb * (area / l.area().max(1e-9)), ..l }
    };
    if f.length() > 0.35 * a {
        // open: a plane, a lens, or a shade that one looks into; only its opening counts. A lens with a beam loses nothing (as in rt-bake/src/shine.rs)
        let n = f.normalize();
        let shining = |t: &[&Tri]| { let (a, f, _) = sum(t); if g.beam > 1.0 { a } else { f.length() } };
        let whole = |t: &[&Tri]| { let r = fit(t, n); let s = shining(t); (s / r.area().max(1e-9), r, s) };
        let one = |t: &[&Tri]| {
            let (full, r, s) = whole(t);
            let round = full < 0.88 && t.len() > 5;
            light(if round { DISC } else { RECT }, r.at, n, r.u, r.h, s)
        };
        let (full, r, s) = whole(t);
        if full > 0.68 || a < 1e-3 {
            return vec![one(t)];
        }
        if let Some(rad) = ring(t, c, n) {
            if rad < 0.6 {
                return vec![light(DISC, r.at, n, r.u, Vec2::splat(rad), s)];
            }
            return arcs(t, c, n, rad).into_iter().map(|(t, u, h)| { let s = shining(&t); let (_, _, m) = sum(&t); light(RECT, m, n, u, vec2(h, s / (4.0 * h)), s) }).collect();
        }
        // strips that meet at corners: grow from the largest triangle as long as the piece stays a rectangle
        let (mut left, mut out) = (t.to_vec(), vec![]);
        left.sort_by(|a, b| b.a.total_cmp(&a.a));
        while !left.is_empty() && out.len() < 64 {
            let mut piece = vec![left.remove(0)];
            loop {
                let mut best = (if piece.len() == 1 { 0.6 } else { 0.8 }, usize::MAX);
                for (i, q) in left.iter().enumerate() {
                    if !piece.iter().any(|p| p.w.iter().filter(|w| q.w.contains(w)).count() > 1) {
                        continue;
                    }
                    piece.push(q);
                    let full = whole(&piece).0;
                    piece.pop();
                    if full > best.0 {
                        best = (full, i);
                    }
                }
                if best.1 == usize::MAX {
                    break;
                }
                piece.push(left.remove(best.1));
            }
            out.push(one(&piece));
        }
        return out;
    }
    if t.iter().map(|t| (t.p[0] - c).dot(t.n) * t.a).sum::<f32>() < 0.0 {
        return vec![]; // inside of a shade that is open at both ends
    }
    let flat = spread(t, c, true);
    if let Some(rad) = ring(t, c, flat).filter(|_| t.iter().flat_map(|t| t.p).all(|p| (p - c).dot(flat).abs() < 0.3 * (p - c).length())) {
        return arcs(t, c, flat, rad).into_iter().map(|(t, u, h)| { let (a, _, m) = sum(&t); let r = a / (4.0 * PI * h); light(TUBE, m, flat, u, vec2(h, r), 4.0 * h * r) }).collect();
    }
    let u = spread(t, c, false);
    let far = t.iter().flat_map(|t| t.p).fold((0f32, 0f32), |m, p| { let q = p - c; (m.0.max(q.dot(u).abs()), m.1.max(q.reject_from(u).length())) });
    if far.0 < 1.7 * far.1 {
        let r = (a / (4.0 * PI)).sqrt();
        return vec![light(SPHERE, c, -Vec3::Y, Vec3::X, Vec2::splat(r), PI * r * r)];
    }
    let r = a / (4.0 * PI * far.0);
    vec![light(TUBE, c, u.any_orthonormal_vector(), u, vec2(far.0, r), 4.0 * far.0 * r)]
}
/// Pieces of a ring: triangles, direction, half length
fn arcs<'a>(t: &[&'a Tri], c: Vec3, n: Vec3, rad: f32) -> Vec<(Vec<&'a Tri>, Vec3, f32)> {
    let k = ((2.0 * PI * rad / 1.0).ceil() as usize).clamp(6, 16);
    let (e1, e2) = onb(n);
    let mut out: Vec<Vec<&Tri>> = vec![vec![]; k];
    for &t in t {
        let q = (t.p[0] + t.p[1] + t.p[2]) / 3.0 - c;
        out[((q.dot(e2).atan2(q.dot(e1)) / (2.0 * PI) + 1.0).fract() * k as f32) as usize % k].push(t);
    }
    out.into_iter().enumerate().filter(|(_, t)| !t.is_empty()).map(|(i, t)| { let (s, co) = ((i as f32 + 0.5) / k as f32 * 2.0 * PI).sin_cos(); (t, e2 * co - e1 * s, rad * (PI / k as f32).sin()) }).collect()
}

/// Lights of a mesh. `mat`, `office`: per vertex, or empty (then `material` holds for all). Second result: per vertex 1 = its glow is in the list
pub fn find(p: &[f32], tri: &[u32], mat: &[u16], office: &[u16], material: u16, glow: &dyn Fn(u16) -> Option<Glow>) -> (Vec<Light>, Vec<u8>) {
    let mut mark = vec![0u8; p.len() / 3];
    let mut weld: HashMap<[i32; 3], u32> = HashMap::new();
    let mut t: Vec<Tri> = vec![];
    for v in tri.chunks_exact(3) {
        let row = mat.get(v[0] as usize).copied().unwrap_or(material);
        if glow(row).is_none() {
            continue;
        }
        let q = [v[0], v[1], v[2]].map(|i| Vec3::from_slice(&p[i as usize * 3..]));
        let c = (q[1] - q[0]).cross(q[2] - q[0]);
        if c.length() < 1e-9 {
            continue;
        }
        let w = q.map(|q| { let n = weld.len() as u32; *weld.entry(q.to_array().map(|x| (x * 2000.0).round() as i32)).or_insert(n) });
        t.push(Tri { p: q, n: c.normalize(), a: 0.5 * c.length(), row, office: office.get(v[0] as usize).copied().unwrap_or(0) & 32767, v: [v[0], v[1], v[2]], w });
    }
    // connected over edges with less than 50 degrees between the faces: a tube with eight sides is one surface, a box is not
    let mut root: Vec<usize> = (0..t.len()).collect();
    fn top(r: &mut [usize], mut i: usize) -> usize {
        while r[i] != i {
            r[i] = r[r[i]];
            i = r[i];
        }
        i
    }
    let mut edges: HashMap<(u32, u32), Vec<usize>> = HashMap::new();
    for i in 0..t.len() {
        for k in 0..3 {
            let (a, b) = (t[i].w[k], t[i].w[(k + 1) % 3]);
            let e = edges.entry((a.min(b), a.max(b))).or_default();
            for &j in e.iter() {
                if t[j].row == t[i].row && t[j].office == t[i].office && t[j].n.dot(t[i].n) > 0.643 {
                    let (a, b) = (top(&mut root, i), top(&mut root, j));
                    root[a] = b;
                }
            }
            e.push(i);
        }
    }
    let mut patches: Vec<(usize, Vec<usize>)> = vec![];
    let mut at: HashMap<usize, usize> = HashMap::new();
    for i in 0..t.len() {
        let r = top(&mut root, i);
        let k = *at.entry(r).or_insert_with(|| { patches.push((r, vec![])); patches.len() - 1 });
        patches[k].1.push(i);
    }
    // (light, its triangles)
    let mut found: Vec<(Light, Vec<usize>)> = vec![];
    for (_, list) in patches {
        let refs: Vec<&Tri> = list.iter().map(|&i| &t[i]).collect();
        let s = shapes(&refs, &glow(refs[0].row).unwrap(), refs[0].office);
        let n = s.len();
        for (k, l) in s.into_iter().enumerate() {
            found.push((l, if k + 1 == n { list.clone() } else { vec![] }));
        }
    }
    found.sort_by(|a, b| b.0.power().total_cmp(&a.0.power()));
    sides(&mut found, &t);
    merge(&mut found, &t);
    let mut out = vec![];
    for (l, tris) in found {
        if l.power() < FAINT {
            continue;
        }
        for i in tris {
            t[i].v.iter().for_each(|&v| mark[v as usize] = 1);
        }
        // light lines become several
        let k = if l.shape == RECT || l.shape == TUBE { (2.0 * l.h.x / PIECE - 0.125).ceil().clamp(1.0, 32.0) } else { 1.0 };
        out.extend((0..k as usize).map(|i| Light { at: l.at + l.u * (l.h.x * ((2 * i + 1) as f32 / k - 1.0)), h: vec2(l.h.x / k, l.h.y), ..l }));
    }
    (out, mark)
}
/// Narrow strips around the front of a luminaire belong to it: those along its sides as `side`, the ones at its ends are too small to matter
fn sides(found: &mut Vec<(Light, Vec<usize>)>, t: &[Tri]) {
    let row = |f: &(Light, Vec<usize>)| f.1.first().map(|&i| t[i].row);
    let mut i = 0;
    while i < found.len() {
        let m = found[i].0;
        if m.shape != RECT || found[i].1.is_empty() {
            i += 1;
            continue;
        }
        let v = m.n.cross(m.u);
        let mut j = i + 1;
        while j < found.len() {
            let s = &found[j].0;
            let d = s.at - m.at;
            if s.shape == RECT && row(&found[i]) == row(&found[j]) && s.office == m.office && s.n.dot(m.n).abs() < 0.3 && s.h.y < 0.06 && s.power() < 0.4 * m.power()
                && d.dot(m.n).abs() < s.h.y + 0.02 && d.dot(m.u).abs() < m.h.x + 0.02 && d.dot(v).abs() < m.h.y + 0.02 {
                let long = s.n.dot(v).abs() > 0.8;
                let share = s.power() / m.power();
                let (_, tris) = found.remove(j);
                found[i].1.extend(tris);
                if long {
                    found[i].0.side = found[i].0.side.max(share);
                }
            } else {
                j += 1;
            }
        }
        i += 1;
    }
}
/// Coplanar patches close to each other are one light: the picture on a screen, letters of a sign, the lenses of an operating lamp
fn merge(found: &mut Vec<(Light, Vec<usize>)>, t: &[Tri]) {
    let flat = |l: &Light| l.shape <= DISC && 2.0 * l.h.x < PIECE;
    let mut out: Vec<(Light, Vec<usize>)> = vec![];
    let mut used = vec![false; found.len()];
    for i in 0..found.len() {
        if used[i] {
            continue;
        }
        used[i] = true;
        let first = found[i].0;
        let mut set = vec![i];
        if flat(&first) && !found[i].1.is_empty() {
            let mut k = 0;
            while k < set.len() {
                let a = found[set[k]].0;
                let v = a.n.cross(a.u);
                for j in 0..found.len() {
                    let b = &found[j].0;
                    if used[j] || !flat(b) || b.channel != a.channel || b.office != a.office || b.beam != a.beam || b.n.dot(first.n) < 0.995 || (b.at - first.at).dot(first.n).abs() > 0.012 {
                        continue;
                    }
                    let (d, bv) = (b.at - a.at, b.n.cross(b.u));
                    let reach = |x: Vec3| b.h.x * b.u.dot(x).abs() + b.h.y * bv.dot(x).abs();
                    let gap = (d.dot(a.u).abs() - a.h.x - reach(a.u)).max(d.dot(v).abs() - a.h.y - reach(v));
                    if gap < 0.02f32.max(0.03f32.min(b.h.x)) + if a.beam > 1.0 || a.h.x < 0.03 { 0.03 } else { 0.0 } {
                        used[j] = true;
                        set.push(j);
                    }
                }
                k += 1;
            }
        }
        if set.len() == 1 {
            out.push(std::mem::replace(&mut found[i], (first, vec![])));
            continue;
        }
        let tris: Vec<usize> = set.iter().flat_map(|&j| found[j].1.clone()).collect();
        let refs: Vec<&Tri> = tris.iter().map(|&i| &t[i]).collect();
        let r = fit(&refs, first.n);
        let (flux, area) = set.iter().map(|&j| &found[j].0).fold((Vec3::ZERO, 0.0), |s, l| (s.0 + l.rgb * l.area(), s.1 + l.area()));
        if area < 0.12 * r.area() || 2.0 * r.h.x > 2.0 * PIECE {
            out.extend(set.iter().map(|&j| std::mem::replace(&mut found[j], (first, vec![]))));
        } else {
            // where layers lie on top of each other the lower one does not shine
            out.push((Light { at: r.at, u: r.u, h: r.h, shape: RECT, rgb: flux / r.area().max(area), side: 0.0, ..first }, tris));
        }
    }
    *found = out;
}

// ------------------------------------------------------------------------------------------------- the lights of a floor
/// lights a square knows by number, and those among them that the short list holds
pub const NEAR: usize = 16;
const SHORT: usize = 8;

#[derive(Default)]
pub struct Floor {
    pub lights: Vec<Light>,
    nx: usize,
    /// per square its office, 255 = outside of the building
    here: Vec<u8>,
    /// per square and light: share of the square's points that see it, 0 .. 255
    seen: Vec<u8>,
    /// per square and light, for 1 knit: how much it matters there, and what it gives to the ground in the middle
    lit: Vec<[f32; 2]>,
}
/// Places in a square of 2 m from which one looks at the lamps
const LOOK: [Vec3; 5] = [vec3(0.0, 1.25, 0.0), vec3(0.6, 1.2, 0.45), vec3(-0.45, 1.2, 0.6), vec3(-0.6, 1.2, -0.45), vec3(0.45, 1.2, -0.6)];
/// lights per square that are looked at with rays, and what is assumed of the others
const TRIED: usize = 48;
const REST: u8 = 10;

impl Floor {
    fn middle(&self, s: usize) -> Vec3 {
        vec3((s % self.nx) as f32 * 2.0 + 1.0, 0.0, -((s / self.nx) as f32 * 2.0 + 1.0))
    }
    /// `lights` stand where they shine, heights above the floor as in the hierarchy `room`
    pub fn place(lights: Vec<Light>, nx: usize, here: &[u8], room: Option<&World>) -> Floor {
        let free = |o: Vec3, to: Vec3| {
            let d = to - o;
            let l = d.length();
            room.is_none_or(|w| l < 1e-3 || !w.trace(o, d / l, l * 0.999, true, &mut Stats::default()).is_hit())
        };
        // the last pane of a lamp within 6 cm that faces the same way
        let lid = |l: &Light| {
            let (mut t, mut last) = (0.0, 0.0);
            while let Some(w) = room.filter(|_| l.shape < SPHERE && t < 0.06) {
                let h = w.trace(l.at + l.n * t, l.n, 0.06 - t, false, &mut Stats::default());
                if !h.is_hit() {
                    break;
                }
                t += h.t;
                if w.lamp(&h) && w.triangle(&h).1.dot(l.n) > 0.7 {
                    last = t;
                }
                t += 5e-4;
            }
            last
        };
        // surfaces that glow inside of a housing: whoever starts 2 cm in front of them does not get out
        let open = |l: &Light| {
            l.shape >= SPHERE || {
                let (t, b) = (l.u, l.n.cross(l.u));
                (0..12).any(|i| {
                    let a = i as f32 * 2.4;
                    let (s, z) = (((i as f32 + 0.5) / 12.0).sqrt() * 0.95, 1.0 - (i as f32 + 0.5) / 12.0);
                    let d = (t * a.cos() + b * a.sin()) * s + l.n * z.sqrt();
                    let o = l.at + t * (l.h.x * 0.8 * (a * 1.7).sin()) + b * (l.h.y * 0.8 * (a * 2.3).cos()) + l.n * (l.lid + 0.02);
                    free(o, o + d * 0.25)
                })
            }
        };
        let lights: Vec<Light> = lights.into_iter().map(|l| Light { lid: lid(&l), ..l }).filter(open).collect();
        let m = lights.len();
        let mut f = Floor { nx, here: here.to_vec(), seen: vec![REST; here.len() * m], lit: vec![[0.0; 2]; here.len() * m], lights };
        let mut order: Vec<(f32, usize)> = vec![];
        for s in (0..here.len()).filter(|&s| here[s] != 255) {
            let c = f.middle(s);
            order.clear();
            for i in 0..m {
                let l = Light { rgb: Vec3::ONE, ..f.lights[i] };
                let k = LOOK[..3].iter().map(|p| { let q = c + *p; l.guess(q, (l.at - q).normalize_or(Vec3::Y)).y }).sum::<f32>() / 3.0; // towards whatever faces it
                f.lit[s * m + i] = [k, l.guess(c, Vec3::Y).y];
                if k > 0.0 {
                    order.push((k * luminance(f.lights[i].rgb), i));
                }
            }
            if order.len() > TRIED {
                order.select_nth_unstable_by(TRIED, |a, b| b.0.total_cmp(&a.0));
                order.truncate(TRIED);
            }
            for &(_, i) in &order {
                let l = &f.lights[i];
                let n = LOOK.iter().enumerate().filter(|(k, p)| free(c + **p, l.point(0.25 + 0.125 * *k as f32, 0.2 + 0.15 * *k as f32))).count();
                f.seen[s * m + i] = (n * 51) as u8;
            }
        }
        f
    }
    /// Cells for the texture, first halves and then second halves of 8 words. Squares: the 8 strongest lights (number + 1, 16 bits each), what all but these give together (per group of
    /// lamps, colour, height) | 8 more lights. Then the lights: see `words` | how to draw one of them, by what it gives to all squares that do not have it in their lists. `dim`: per
    /// office r g b of its lamps and their dimmer, for the group `office`; below .2 the ceiling lamps are off and those on the desks fully on
    pub fn table(&self, dim: &[f32], office: u8) -> (Vec<Cell>, Vec<Cell>) {
        let (m, ns) = (self.lights.len(), self.here.len());
        let (mut a, mut b) = (vec![[0u32; 8]; ns + m], vec![[0u32; 8]; ns + m]);
        if m == 0 {
            return (vec![], vec![]);
        }
        let now: Vec<Light> = self.lights.iter().map(|l| { let q = l.office as usize * 4; let k = if l.channel == office && l.office > 0 && q + 4 <= dim.len() { let d = dim[q + 3]; Vec3::from_slice(&dim[q..]) * if d > 0.0 && d < 0.2 { if l.low { 1.0 } else { 0.0 } } else { d } } else { Vec3::ONE }; Light { rgb: l.rgb * k, ..*l } }).collect();
        let bright: Vec<f32> = now.iter().map(|l| luminance(l.rgb)).collect();
        let (mut e, mut far): (Vec<(f32, usize)>, Vec<f32>) = (vec![], vec![0.0; m]);
        for s in (0..ns).filter(|&s| self.here[s] != 255) {
            let (seen, lit) = (&self.seen[s * m..][..m], &self.lit[s * m..][..m]);
            e.clear();
            e.extend((0..m).map(|i| (lit[i][0] * bright[i] * (seen[i] as f32 / 255.0).max(0.01), i)).filter(|e| e.0 > 0.0));
            if e.len() > NEAR {
                e.select_nth_unstable_by(NEAR, |a, b| b.0.total_cmp(&a.0));
                e[NEAR..].iter().for_each(|&(v, i)| far[i] += v);
            }
            let k = e.len().min(NEAR);
            e[..k].sort_unstable_by(|a, b| b.0.total_cmp(&a.0));
            for (k, &(_, i)) in e.iter().take(NEAR).enumerate() {
                let w = if k < SHORT { &mut a[s][k >> 1] } else { &mut b[s][(k - SHORT) >> 1] };
                *w |= (i as u32 + 1) << ((k & 1) * 16);
            }
            let (mut group, mut rgb, mut up, mut all) = ([0f32; 3], Vec3::ZERO, 0f32, 0f32);
            for &(_, i) in e.iter().skip(SHORT) {
                let l = &now[i];
                let g = l.rgb * (lit[i][1] * seen[i] as f32 / 255.0);
                let y = luminance(g);
                group[match l.channel { 5 => 2, 1 => 1, _ => 0 }] += y;
                (rgb, up, all) = (rgb + g, up + l.at.y * y, all + y);
            }
            let k = 1.0 / all.max(1e-9);
            a[s][4..].copy_from_slice(&[two(group[0], group[1]), two(group[2], 0.0), two(rgb.x * k, rgb.y * k), two(rgb.z * k, up * k)]);
        }
        let draw = alias(&far);
        for (i, l) in now.iter().enumerate() {
            a[ns + i] = l.words();
            b[ns + i][..3].copy_from_slice(&draw[i]);
        }
        (a, b)
    }
}
/// Walker's table: per entry the threshold and the other one (16 bits each), then the probability of both
fn alias(w: &[f32]) -> Vec<[u32; 3]> {
    let (n, sum) = (w.len(), w.iter().sum::<f32>());
    let p: Vec<f32> = w.iter().map(|w| if sum > 0.0 { w / sum } else { 1.0 / n as f32 }).collect();
    let mut q: Vec<f32> = p.iter().map(|p| p * n as f32).collect();
    let mut to: Vec<usize> = (0..n).collect();
    let (mut low, mut high): (Vec<usize>, Vec<usize>) = (0..n).partition(|&i| q[i] < 1.0);
    let mut keep = vec![1f32; n];
    while let (Some(&l), Some(&h)) = (low.last(), high.last()) {
        low.pop();
        (keep[l], to[l]) = (q[l], h);
        q[h] -= 1.0 - q[l];
        if q[h] < 1.0 {
            high.pop();
            low.push(h);
        }
    }
    (0..n).map(|i| [(keep[i] * 65535.0 + 0.5) as u32 | (to[i] as u32) << 16, p[i].to_bits(), p[to[i]].to_bits()]).collect()
}

/// half float; below 6e-5 = 0
fn half(v: f32) -> u32 {
    let x = v.to_bits().wrapping_add(0x1000);
    let e = (x >> 23 & 255) as i32 - 112;
    (x >> 16 & 0x8000) | if e <= 0 { 0 } else if e > 30 { 0x7bff } else { (e as u32) << 10 | (x >> 13 & 0x3ff) }
}
fn two(a: f32, b: f32) -> u32 {
    half(a) | half(b) << 16
}
/// Direction in 2 x 16 bits: the octahedron folded into a square
fn octa(n: Vec3) -> u32 {
    let q = n / (n.x.abs() + n.y.abs() + n.z.abs());
    let sign = |x: f32| if x < 0.0 { -1.0 } else { 1.0 };
    let q = if q.z < 0.0 { vec2((1.0 - q.y.abs()) * sign(q.x), (1.0 - q.x.abs()) * sign(q.y)) } else { vec2(q.x, q.y) };
    let b = |x: f32| ((x * 0.5 + 0.5) * 65535.0 + 0.5) as u32;
    b(q.x) | b(q.y) << 16
}
fn unocta(w: u32) -> Vec3 {
    let q = vec2((w & 65535) as f32, (w >> 16) as f32) / 32767.5 - 1.0;
    let z = 1.0 - q.x.abs() - q.y.abs();
    let t = (-z).max(0.0);
    vec3(q.x - t.copysign(q.x), q.y - t.copysign(q.y), z).normalize()
}
impl Light {
    /// x y z | n | angle of u around n (12 bits), side (4 bits), half axis u | half axis v, beam | r, g | b, shape (2 bits), group (3 bits), lid (6 bits, mm) from bit 16 on
    pub fn words(&self) -> [u32; 8] {
        let n = octa(self.n);
        let (e1, e2) = onb(unocta(n));
        let a = (self.u.dot(e2).atan2(self.u.dot(e1)) / (2.0 * PI)).rem_euclid(1.0);
        let turn = (a * 4096.0 + 0.5) as u32 & 4095 | ((self.side * 30.0 + 0.5) as u32).min(15) << 12;
        [self.at.x.to_bits(), self.at.y.to_bits(), self.at.z.to_bits(), n, turn | half(self.h.x) << 16, two(self.h.y, self.beam), two(self.rgb.x, self.rgb.y), half(self.rgb.z) | (self.shape as u32 | (self.channel as u32 & 7) << 2 | ((self.lid * 1000.0).ceil() as u32).min(63) << 5) << 16]
    }
    /// a place on it, just outside of its housing; u, v in 0 .. 1
    pub fn point(&self, u: f32, v: f32) -> Vec3 {
        let b = self.n.cross(self.u);
        let (s, c) = (v * 2.0 * PI).sin_cos();
        let out = self.n * (self.lid + 0.015);
        match self.shape {
            RECT => self.at + self.u * (self.h.x * (2.0 * u - 1.0)) + b * (self.h.y * (2.0 * v - 1.0)) + out,
            DISC => self.at + (self.u * (self.h.x * c) + b * (self.h.y * s)) * u.sqrt() + out,
            SPHERE => { let z = 1.0 - 2.0 * u; let r = (1.0 - z * z).max(0.0).sqrt(); self.at + (self.u * (r * c) + b * (r * s) + self.n * z) * self.h.x }
            _ => self.at + self.u * (self.h.x * (2.0 * u - 1.0)) + (self.n * c + b * s) * self.h.y,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const WARM: Glow = Glow { rgb: vec3(10.0, 8.0, 6.0), channel: 0, beam: 1.0 };
    #[derive(Default)]
    struct Soup {
        p: Vec<f32>,
        i: Vec<u32>,
        m: Vec<u16>,
    }
    impl Soup {
        fn tri(&mut self, q: [Vec3; 3], row: u16) {
            for v in q {
                self.i.push(self.m.len() as u32);
                self.p.extend(v.to_array());
                self.m.push(row);
            }
        }
        /// counter-clockwise seen from where it shines
        fn quad(&mut self, q: [Vec3; 4], row: u16) {
            self.tri([q[0], q[1], q[2]], row);
            self.tri([q[0], q[2], q[3]], row);
        }
        /// surface of revolution about y: profile (radius, height) from top to bottom
        fn lathe(&mut self, at: Vec3, profile: &[(f32, f32)], n: usize, row: u16) {
            let p = |k: usize, (r, y): (f32, f32)| { let a = k as f32 / n as f32 * 2.0 * PI; at + vec3(r * a.cos(), y, r * a.sin()) };
            for w in profile.windows(2) {
                for k in 0..n {
                    let (a, b, c, d) = (p(k, w[0]), p(k + 1, w[0]), p(k + 1, w[1]), p(k, w[1]));
                    if w[0].0 > 0.0 {
                        self.tri([a, b, c], row);
                    }
                    if w[1].0 > 0.0 {
                        self.tri([a, c, d], row);
                    }
                }
            }
        }
        fn find(&self, g: impl Fn(u16) -> Option<Glow>) -> (Vec<Light>, Vec<u8>) {
            super::find(&self.p, &self.i, &self.m, &[], 0, &g)
        }
        /// triangles exactly (Lambert), nothing in between; good for points that see all of them above the horizon
        fn exact(&self, g: impl Fn(u16) -> Option<Glow>, x: Vec3, n: Vec3) -> Vec3 {
            self.i.chunks_exact(3).map(|t| {
                let q = [t[0], t[1], t[2]].map(|i| Vec3::from_slice(&self.p[i as usize * 3..]) - x);
                let Some(g) = g(self.m[t[0] as usize]) else { return Vec3::ZERO };
                let m = (q[1] - q[0]).cross(q[2] - q[0]);
                if m.dot(q[0]) >= 0.0 {
                    return Vec3::ZERO;
                }
                let u = q.map(|v| v.normalize());
                let e: f32 = (0..3).map(|i| { let (a, b) = (u[i], u[(i + 1) % 3]); let c = a.cross(b); c.normalize_or_zero().dot(n) * c.length().atan2(a.dot(b)) }).sum();
                let c = (q[0] + q[1] + q[2]).normalize();
                g.rgb * (0.5 * e.abs() * gain(g.beam, -c.dot(m.normalize())))
            }).sum()
        }
    }
    /// worst and mean ratio of the lights to the triangles over places below
    fn compare(s: &Soup, g: impl Fn(u16) -> Option<Glow> + Copy, l: &[Light], at: Vec3, near: f32) -> (f32, f32, f32) {
        let (mut lo, mut hi, mut a, mut b) = (f32::MAX, 0f32, 0.0, 0.0);
        for i in 0..200 {
            let u = |k: u32| ((i as f32 + 0.5) * [0.618_034, 0.754_878, 0.569_84][k as usize]).fract();
            let x = at + vec3(u(0) * 6.0 - 3.0, -near - u(2) * 2.0, u(1) * 6.0 - 3.0);
            let e = s.exact(g, x, Vec3::Y);
            let f: Vec3 = l.iter().map(|l| l.guess(x, Vec3::Y)).sum();
            let r = f.y / e.y;
            (lo, hi, a, b) = (lo.min(r), hi.max(r), a + f.y, b + e.y);
        }
        (lo, hi, a / b)
    }
    #[test]
    fn panel_and_strip() {
        let mut s = Soup::default();
        let q = |x: f32, z: f32| vec3(x, 3.0, z);
        s.quad([q(-0.3, -0.3), q(0.3, -0.3), q(0.3, 0.3), q(-0.3, 0.3)], 0);
        s.quad([q(4.0, -2.0), q(4.05, -2.0), q(4.05, 2.0), q(4.0, 2.0)], 0);
        let g = |_| Some(WARM);
        let (l, mark) = s.find(g);
        assert!(mark.iter().all(|m| *m == 1));
        assert_eq!(l.iter().filter(|l| l.h.y > 0.2).count(), 1);
        assert_eq!(l.iter().filter(|l| l.h.y < 0.1).count(), 3, "{l:?}");
        assert!(l.iter().all(|l| l.shape == RECT && l.n.y < -0.999));
        let (lo, hi, mean) = compare(&s, g, &l, vec3(2.0, 3.0, 0.0), 0.5);
        // flat angles, half a metre below: the horizon cuts the lamps
        assert!(lo > 0.96 && hi < 1.03 && (mean - 1.0).abs() < 0.004, "{lo} {hi} {mean}");
    }
    #[test]
    fn housing_strips_become_sides() {
        let mut s = Soup::default();
        let p = |x: f32, y: f32, z: f32| vec3(x * 0.75, 3.0 + y * 0.01, z * 0.03);
        s.quad([p(-1.0, 0.0, -1.0), p(1.0, 0.0, -1.0), p(1.0, 0.0, 1.0), p(-1.0, 0.0, 1.0)], 0);
        s.quad([p(-1.0, 0.0, 1.0), p(1.0, 0.0, 1.0), p(1.0, 1.0, 1.0), p(-1.0, 1.0, 1.0)], 0);
        s.quad([p(1.0, 0.0, -1.0), p(-1.0, 0.0, -1.0), p(-1.0, 1.0, -1.0), p(1.0, 1.0, -1.0)], 0);
        let (l, mark) = s.find(|_| Some(WARM));
        assert!(l.len() == 1 && mark.iter().all(|m| *m == 1), "{l:?}");
        assert!((l[0].side - 1.0 / 6.0).abs() < 0.01, "{}", l[0].side);
        for x in [vec3(0.2, 2.5, 1.5), vec3(0.0, 2.8, 3.0), vec3(1.0, 1.0, -2.0)] {
            let n = vec3(0.0, 0.3, -x.z).normalize();
            let r = l[0].guess(x, n).y / s.exact(|_| Some(WARM), x, n).y;
            assert!((r - 1.0).abs() < 0.12, "{x}: {r}");
        }
    }
    #[test]
    fn round_lamps() {
        let g = |_| Some(WARM);
        // globe
        let mut s = Soup::default();
        let ball: Vec<_> = (0..=24).map(|k| { let a = k as f32 / 24.0 * PI; (if k == 0 || k == 24 { 0.0 } else { 0.2 * a.sin() }, 0.2 * a.cos()) }).collect();
        s.lathe(vec3(0.0, 3.0, 0.0), &ball, 48, 0);
        let (l, _) = s.find(g);
        assert!(l.len() == 1 && l[0].shape == SPHERE && (l[0].h.x - 0.2).abs() < 0.003, "{l:?}");
        let (lo, hi, mean) = compare(&s, g, &l, vec3(0.0, 3.0, 0.0), 0.5);
        assert!(lo > 0.96 && hi < 1.04 && (mean - 1.0).abs() < 0.012, "{lo} {hi} {mean}");
        // disc and narrow ring that look down
        // (a ring counts as an even disc, that is 15 % too much on its axis 1 m below)
        for (inner, r, off) in [(0.0, 0.05, 0.03), (0.44, 0.47, 0.16)] {
            let mut s = Soup::default();
            s.lathe(vec3(0.0, 3.0, 0.0), &[(r, 0.0), (inner, 0.0)], 48, 0);
            let (l, _) = s.find(g);
            assert!(l.len() == 1 && l[0].shape == DISC, "{l:?}");
            let (lo, hi, mean) = compare(&s, g, &l, vec3(0.0, 3.0, 0.0), 1.0);
            assert!(lo > 1.0 - off && hi < 1.0 + off && (mean - 1.0).abs() < 0.01, "{inner}: {lo} {hi} {mean}");
        }
        // shade seen from below: what counts is its opening
        let mut s = Soup::default();
        let dome: Vec<_> = (0..=10).rev().map(|k| { let a = k as f32 / 10.0 * PI / 2.0; (if k == 0 { 0.0 } else { 0.2 * a.sin() }, 0.12 * a.cos()) }).collect();
        s.lathe(vec3(0.0, 3.0, 0.0), &dome, 32, 0);
        let (l, _) = s.find(g);
        assert!(l.len() == 1 && l[0].shape == DISC && l[0].n.y < -0.99 && (l[0].h.x - 0.2).abs() < 0.004 && (l[0].rgb.y / WARM.rgb.y - 1.0).abs() < 0.03, "{l:?}");
        // large ring that shines to all sides
        let mut s = Soup::default();
        let tube: Vec<_> = (0..=8).map(|k| { let a = -(k as f32) / 8.0 * 2.0 * PI; (1.16 + 0.02 * a.cos(), 0.02 * a.sin()) }).collect();
        s.lathe(vec3(0.0, 5.0, 0.0), &tube, 64, 0);
        let (l, _) = s.find(g);
        assert!(l.len() == 8 && l.iter().all(|l| l.shape == TUBE), "{l:?}");
        let (lo, hi, mean) = compare(&s, g, &l, vec3(0.0, 5.0, 0.0), 1.0);
        assert!(lo > 0.85 && hi < 1.15 && (mean - 1.0).abs() < 0.06, "{lo} {hi} {mean}");
    }
    #[test]
    fn beams_keep_their_flux_and_axis() {
        let g = |_| Some(Glow { beam: 13.8, ..WARM });
        let mut s = Soup::default();
        s.lathe(Vec3::ZERO, &[(0.021, 0.0), (0.012, -0.001), (0.0, -0.0015)], 24, 0);
        let tilt = Affine3A::from_rotation_x(0.6);
        let (l, _) = s.find(g);
        assert!(l.len() == 1 && l[0].shape == DISC);
        let m = l[0].moved(&tilt);
        let axis = tilt.transform_vector3(-Vec3::Y);
        assert!(m.n.dot(axis) > 0.9999 && m.n.cross(m.u).dot(axis).abs() < 1e-3);
        let e = m.guess(axis * 3.0, -axis);
        let want = WARM.rgb.y * PI * 0.021 * 0.021 * 7.4 / 9.0;
        assert!((e.y / want - 1.0).abs() < 0.02, "{} {want}", e.y);
        assert!(m.guess(tilt.transform_vector3(vec3(3.0, -1.0, 0.0)), Vec3::Y).y < 0.01 * e.y);
    }
    #[test]
    fn coves_and_screens() {
        // strip of 3 cm around an opening of 6 x 2.4 m
        let mut s = Soup::default();
        let o = [vec2(-3.0, -1.2), vec2(3.0, -1.2), vec2(3.0, 1.2), vec2(-3.0, 1.2)];
        for i in 0..4 {
            let (a, b) = (o[i], o[(i + 1) % 4]);
            let k = |p: Vec2| p - p.signum() * 0.03;
            let q = |p: Vec2| vec3(p.x, 3.0, p.y);
            s.quad([q(a), q(b), q(k(b)), q(k(a))], 0);
        }
        let g = |_| Some(WARM);
        let (l, _) = s.find(g);
        assert!(l.len() == 2 * 4 + 2 * 2 && l.iter().all(|l| l.shape == RECT && l.h.y < 0.02), "{l:?}");
        let (lo, hi, mean) = compare(&s, g, &l, vec3(0.0, 3.0, 0.0), 0.8);
        assert!(lo > 0.95 && hi < 1.05 && (mean - 1.0).abs() < 0.01, "{lo} {hi} {mean}");
        // a picture on a screen: dark ground with bright fields on it
        let mut s = Soup::default();
        let r = |s: &mut Soup, x: f32, y: f32, w: f32, h: f32, z: f32, row| s.quad([vec3(x, y, z), vec3(x + w, y, z), vec3(x + w, y + h, z), vec3(x, y + h, z)], row);
        r(&mut s, 0.0, 0.0, 0.5, 0.3, 0.0, 1);
        for i in 0..20 {
            r(&mut s, 0.02 + 0.11 * (i % 4) as f32, 0.02 + 0.055 * (i / 4) as f32, 0.1, 0.04, 0.001, 2);
        }
        let g = |row| Some(Glow { rgb: Vec3::splat(if row == 1 { 0.05 } else { 0.3 }), channel: 6, beam: 1.0 });
        let (l, _) = s.find(g);
        assert!(l.len() == 1 && l[0].n.z > 0.999 && (l[0].h - vec2(0.25, 0.15)).length() < 1e-3, "{l:?}");
        assert!(l[0].rgb.x > 0.1 && l[0].rgb.x < 0.2, "{}", l[0].rgb.x);
    }
    #[test]
    fn words_hold_the_light() {
        for (n, u) in [(-Vec3::Y, Vec3::X), (Vec3::Y, Vec3::Z), (vec3(0.3, -0.8, 0.52).normalize(), Vec3::X), (Vec3::NEG_Z, vec3(1.0, 1.0, 0.0))] {
            let u = (u - n * u.dot(n)).normalize();
            let l = Light { at: vec3(1.0, 2.0, -3.0), n, u, h: vec2(0.7, 0.03), rgb: vec3(10.0, 8.0, 5.0), beam: 13.75, side: 0.1, shape: 1, channel: 5, office: 3, low: false, lid: 0.023 };
            let w = l.words();
            let m = unocta(w[3]);
            let (e1, e2) = onb(m);
            let (s, c) = ((w[4] & 4095) as f32 / 4096.0 * 2.0 * PI).sin_cos();
            assert!(m.dot(n) > 0.999_999 && (e1 * c + e2 * s).dot(u) > 0.99999, "{n} {u}");
            assert_eq!((w[7] >> 16 & 3, w[7] >> 18 & 7, w[4] >> 12 & 15), (1, 5, 3));
        }
    }
    #[test]
    fn drawing_follows_the_weights() {
        let w = [3.0, 0.0, 1.0, 0.5, 7.5];
        let t = alias(&w);
        let mut p = [0f32; 5];
        for (i, e) in t.iter().enumerate() {
            let k = (e[0] & 65535) as f32 / 65535.0;
            p[i] += k / 5.0;
            p[(e[0] >> 16) as usize] += (1.0 - k) / 5.0;
            assert!((f32::from_bits(e[1]) - w[i] / 12.0).abs() < 1e-6 && (f32::from_bits(e[2]) - w[(e[0] >> 16) as usize] / 12.0).abs() < 1e-6);
        }
        assert!((0..5).all(|i| (p[i] - w[i] / 12.0).abs() < 1e-4), "{p:?}");
    }
    #[test]
    fn hidden_faces_are_left_out() {
        // strip in a housing that is open below: its front counts, the glowing face that looks up into the housing does not; the same face without a housing does
        let mut mesh = crate::build::Mesh::default();
        let q = |x: f32, y: f32, z: f32| [x * 0.75 + 4.0, 2.6 + y * 0.06, z * 0.03 - 4.0];
        let p: Vec<f32> = [q(-1.0, 1.0, -1.0), q(1.0, 1.0, -1.0), q(1.0, 1.0, 1.0), q(-1.0, 1.0, 1.0), q(-1.0, 0.0, -1.0), q(1.0, 0.0, -1.0), q(1.0, 0.0, 1.0), q(-1.0, 0.0, 1.0)].concat();
        // faces outwards: top, sides, ends
        mesh.add(crate::build::Part { p: &p, tri: &[0, 3, 2, 0, 2, 1, 4, 0, 1, 4, 1, 5, 6, 2, 3, 6, 3, 7, 7, 3, 0, 7, 0, 4, 5, 1, 2, 5, 2, 6], uv: &[], tint: &[], mat: &[], office: &[], material: 0 }, &Affine3A::IDENTITY);
        let b = crate::build::build(&mesh, &[0u8; 1024], None, &Default::default());
        let w = World { cells: &b.sheet.cells, grid: b.grid.unwrap(), roots: [b.root, 0], holes: false, both: true, wide: false };
        let face = |y: f32, up: f32| Light { at: vec3(4.0, y, -4.0), n: Vec3::Y * up, u: Vec3::X, h: vec2(0.7, 0.025), rgb: Vec3::ONE, beam: 1.0, side: 0.0, shape: RECT, channel: 0, office: 1, low: false, lid: 0.0 };
        let list = |w| Floor::place(vec![face(2.6, -1.0), face(2.61, 1.0)], 4, &[0; 16], w).lights;
        assert!(list(Some(&w)).len() == 1 && list(Some(&w))[0].n.y < 0.0 && list(None).len() == 2);
    }
    #[test]
    fn coarser_housings_do_not_cover_the_lens() {
        // a spot as the hierarchy has it: closed box, its glass 23 mm in front of the lens that is drawn and lights the room
        let mut mesh = crate::build::Mesh::default();
        let q = |x: f32, y: f32, z: f32| [x * 0.03 + 4.0, 2.6 - 0.023 + y * 0.1, z * 0.03 - 4.0];
        let p: Vec<f32> = [q(-1.0, 1.0, -1.0), q(1.0, 1.0, -1.0), q(1.0, 1.0, 1.0), q(-1.0, 1.0, 1.0), q(-1.0, 0.0, -1.0), q(1.0, 0.0, -1.0), q(1.0, 0.0, 1.0), q(-1.0, 0.0, 1.0)].concat();
        let part = |tri: &'static [u32], material| crate::build::Part { p: &p, tri, uv: &[], tint: &[], mat: &[], office: &[], material };
        mesh.add(part(&[0, 3, 2, 0, 2, 1, 4, 0, 1, 4, 1, 5, 6, 2, 3, 6, 3, 7, 7, 3, 0, 7, 0, 4, 5, 1, 2, 5, 2, 6], 0), &Affine3A::IDENTITY);
        mesh.add(part(&[4, 5, 6, 4, 6, 7], 1), &Affine3A::IDENTITY);
        mesh.add(part(&[4, 6, 5, 4, 7, 6], 0), &Affine3A::IDENTITY); // black from inside
        let mut flags = [0u8; 1024];
        flags[1] = (crate::cells::meta::LAMP >> 9) as u8;
        let b = crate::build::build(&mesh, &flags, None, &Default::default());
        let w = World { cells: &b.sheet.cells, grid: b.grid.unwrap(), roots: [b.root, 0], holes: false, both: true, wide: false };
        let spot = Light { at: vec3(4.0, 2.6, -4.0), n: -Vec3::Y, u: Vec3::X, h: vec2(0.02, 0.02), rgb: Vec3::splat(100.0), beam: 13.8, side: 0.0, shape: DISC, channel: 0, office: 1, low: false, lid: 0.0 };
        let f = Floor::place(vec![spot], 4, &[0; 16], Some(&w));
        assert!(f.lights.len() == 1 && (f.lights[0].lid - 0.023).abs() < 0.001, "{:?}", f.lights);
        assert!(f.seen[4 + 2] == 255, "{:?}", f.seen);
    }
    #[test]
    fn squares_know_what_they_see() {
        // two rooms with a lamp each, a wall between them at x = 4
        let mut mesh = crate::build::Mesh::default();
        let p = [4.0f32, 0.0, 0.0, 4.0, 3.0, 0.0, 4.0, 3.0, -8.0, 4.0, 0.0, -8.0];
        mesh.add(crate::build::Part { p: &p, tri: &[0, 1, 2, 0, 2, 3, 0, 2, 1, 0, 3, 2], uv: &[], tint: &[], mat: &[], office: &[], material: 0 }, &Affine3A::IDENTITY);
        let b = crate::build::build(&mesh, &[0u8; 1024], None, &Default::default());
        let w = World { cells: &b.sheet.cells, grid: b.grid.unwrap(), roots: [b.root, 0], holes: false, both: true, wide: false };
        let lamp = |x: f32, k: f32| Light { at: vec3(x, 2.9, -3.0), n: -Vec3::Y, u: Vec3::X, h: vec2(0.3, 0.3), rgb: Vec3::splat(k), beam: 1.0, side: 0.0, shape: RECT, channel: 0, office: 1, low: false, lid: 0.0 };
        let f = Floor::place(vec![lamp(3.4, 1.0), lamp(4.6, 50.0)], 4, &[0; 16], Some(&w));
        let (a, b) = f.table(&[], 0);
        let of = |x: usize, z: usize| a[z * 4 + x][0];
        assert_eq!(of(0, 1), 1 | 2 << 16, "the bright lamp behind the wall comes second");
        assert_eq!(of(3, 1), 2 | 1 << 16);
        assert_eq!((a.len(), b.len()), (18, 18));
        assert!((0..2).all(|i| f32::from_bits(b[16 + i][1]) == 0.5), "every square has both of them");
        // dimmer of office 1: half; desk lamps only
        let dim = |d: f32| f.table(&[1.0, 1.0, 1.0, 1.0, 1.0, 0.5, 1.0, d], 0).0;
        assert_eq!((dim(0.5)[16][6], dim(0.1)[16][6], dim(0.1)[1 * 4][0]), (two(0.5, 0.25), 0, 0));
    }
}
