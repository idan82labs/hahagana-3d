//! Light that reaches a surface straight from the lamps. The irradiance of an evenly bright triangle has an exact formula (Lambert 1760); rays only find out what
//! stands in between. Where nothing does, the result has no noise at all.
use crate::bake::{Stage, LIFT};
use rt_core::bvh::Ray;
use rt_core::math::*;
use rt_core::sampler::Sampler;

/// Radiance per group of lamps (bake::LAMPS), each as if its main lamp were white with one kilonit
pub type Lit = [Vec3; 3];

struct Tri {
    p: [Vec3; 3],
    n: Vec3,
    area: f32,
    both: bool,
    /// colour and radiance
    l: Vec3,
}
/// Lamp: neighbouring triangles of the same group
struct Lamp {
    tris: std::ops::Range<usize>,
    lo: Vec3,
    hi: Vec3,
    /// sum of luminance x area
    power: f32,
    group: usize,
    /// flat and shining to one side: sum of luminance x area x normal, otherwise zero
    flow: Vec3,
    /// mean colour, luminance 1
    colour: Vec3,
    /// squared distance from which it counts as a point
    far2: f32,
}
#[derive(Default)]
pub struct Lamps {
    tris: Vec<Tri>,
    lamps: Vec<Lamp>,
}
/// Lamps that matter for the points of one neighbourhood
#[derive(Default)]
pub struct Near {
    /// lamps some point sees, with the share of their light that arrives on average, and how much one has to doubt it
    seen: Vec<(u32, Vec3, f32)>,
    /// the others: may still shine through a gap
    rest: Vec<u32>,
}
/// Memory that is used again and again
#[derive(Default)]
pub struct Scratch {
    each: Vec<f32>,
    list: Vec<(Vec3, f32)>,
}

/// Irradiance per radiance at the origin of `p`, normal `n`; the part of the triangle below the horizon does not count
#[inline]
fn form(p: [Vec3; 3], n: Vec3) -> f32 {
    let h = p.map(|v| v.dot(n));
    let mut q = [Vec3::ZERO; 4];
    let mut m = 0;
    for i in 0..3 {
        let j = (i + 1) % 3;
        if h[i] > 0.0 {
            q[m] = p[i];
            m += 1;
        }
        if (h[i] > 0.0) != (h[j] > 0.0) {
            q[m] = p[i].lerp(p[j], h[i] / (h[i] - h[j]));
            m += 1;
        }
    }
    if m < 3 {
        return 0.0;
    }
    let mut sum = 0.0;
    let mut a = q[m - 1].normalize_or(n);
    for v in &q[..m] {
        let b = v.normalize_or(n);
        let c = a.cross(b);
        let s = c.length();
        if s > 1e-9 {
            sum += c.dot(n) * (s.atan2(a.dot(b)) / s);
        }
        a = b;
    }
    0.5 * sum.abs()
}
impl Tri {
    /// irradiance per radiance at `x` with normal `n`
    #[inline]
    fn form(&self, x: Vec3, n: Vec3) -> f32 {
        let q = self.p.map(|p| p - x);
        let h = self.n.dot(q[0]); // negative on the shining side
        if h > -1e-6 && !(self.both && h > 1e-6) {
            return 0.0;
        }
        let c = (q[0] + q[1] + q[2]) * (1.0 / 3.0);
        let d2 = c.length_squared();
        if (q[1] - q[0]).length_squared().max((q[2] - q[0]).length_squared()) < 0.03 * d2 {
            // small and far: like a point
            return (n.dot(c).max(0.0) * h.abs() * self.area) / (d2 * d2);
        }
        form(q, n)
    }
    #[inline]
    fn point(&self, u: Vec2) -> Vec3 {
        let (mut a, mut b) = (u.x, u.y);
        if a + b > 1.0 {
            (a, b) = (1.0 - a, 1.0 - b);
        }
        self.p[0] + (self.p[1] - self.p[0]) * a + (self.p[2] - self.p[0]) * b
    }
}

impl Lamps {
    /// `group` and `white`: see bake::Stage
    pub fn new(list: &[rt_core::light::Light], group: &[Option<usize>; 8], white: &[Vec3; 3]) -> Lamps {
        let mut found: Vec<(Lamp, Vec<Tri>)> = vec![];
        for l in list {
            let Some(g) = group[l.channel as usize & 7] else { continue };
            let t = Tri { p: [l.p, l.p + l.e1, l.p + l.e2], n: l.n, area: l.area, both: l.two_sided, l: l.radiance * white[g] };
            let (lo, hi) = (t.p[0].min(t.p[1]).min(t.p[2]), t.p[0].max(t.p[1]).max(t.p[2]));
            let power = luminance(t.l) * t.area * if t.both { 2.0 } else { 1.0 };
            // the triangles of a lamp follow each other in the list
            let fits = |c: &Lamp| c.group == g && (lo - c.hi).max(c.lo - hi).max_element() < 0.06 && (hi.max(c.hi) - lo.min(c.lo)).max_element() < 2.5;
            match found.iter_mut().rev().take(6).find(|c| fits(&c.0)) {
                Some((c, tris)) => {
                    (c.lo, c.hi, c.power) = (c.lo.min(lo), c.hi.max(hi), c.power + power);
                    tris.push(t);
                }
                None => found.push((Lamp { tris: 0..0, lo, hi, power, group: g, flow: Vec3::ZERO, colour: Vec3::ONE, far2: 0.0 }, vec![t])),
            }
        }
        let mut out = Lamps::default();
        for (mut c, tris) in found {
            c.tris = out.tris.len()..out.tris.len() + tris.len();
            c.far2 = 25.0 * (c.hi - c.lo).length_squared();
            if tris.iter().all(|t| !t.both && t.n.dot(tris[0].n) > 0.999) {
                c.flow = tris.iter().map(|t| t.n * (luminance(t.l) * t.area)).sum();
            }
            let sum = tris.iter().map(|t| t.l * t.area).sum::<Vec3>();
            c.colour = sum / luminance(sum).max(1e-12);
            out.tris.extend(tris);
            out.lamps.push(c);
        }
        out
    }
    pub fn len(&self) -> usize {
        self.lamps.len()
    }
    pub fn is_empty(&self) -> bool {
        self.lamps.is_empty()
    }
    /// point on a lamp, triangles chosen by brightness and size
    fn aim(&self, c: &Lamp, u: f32, v: Vec2) -> (&Tri, Vec3) {
        let mut x = u * c.power;
        let mut t = &self.tris[c.tris.start];
        for q in &self.tris[c.tris.clone()] {
            t = q;
            x -= luminance(q.l) * q.area * if q.both { 2.0 } else { 1.0 };
            if x < 0.0 {
                break;
            }
        }
        (t, t.point(v))
    }
    /// Unhindered light of a lamp at (x, n)
    #[inline]
    fn full(&self, c: &Lamp, x: Vec3, n: Vec3) -> Vec3 {
        if c.flow != Vec3::ZERO {
            let d = (c.lo + c.hi) * 0.5 - x;
            let d2 = d.length_squared();
            if d2 > c.far2 {
                let (a, b) = (d.dot(n), -d.dot(c.flow));
                // close to the horizon the exact formula cuts the lamp
                if a * a > 0.02 * d2 || a < 0.0 {
                    return if a > 0.0 && b > 0.0 { c.colour * (a * b / (d2 * d2)) } else { Vec3::ZERO };
                }
            }
        }
        self.tris[c.tris.clone()].iter().map(|t| t.l * t.form(x, n)).sum()
    }
    /// running sum over the triangles of a lamp
    fn parts(&self, c: &Lamp, x: Vec3, n: Vec3, each: &mut Vec<f32>) {
        let mut sum = 0.0;
        each.clear();
        each.extend(self.tris[c.tris.clone()].iter().map(|t| { sum += luminance(t.l) * t.form(x, n); sum }));
    }
    /// Share of the lamp's light that arrives: a ray to a point of the part that shines on (x, n)
    #[inline]
    fn look(&self, st: &Stage, c: &Lamp, each: &mut Vec<f32>, x: Vec3, n: Vec3, u: f32, s: &mut Sampler) -> Vec3 {
        self.parts(c, x, n, each);
        let v = u * each[each.len() - 1];
        let t = &self.tris[c.tris.start + each.iter().position(|e| *e > v).unwrap_or(each.len() - 1)];
        let mut y = t.point(s.next_2d());
        for _ in 0..4 {
            if (y - x).dot(n) > 0.0 {
                break;
            }
            y = t.point(s.next_2d()); // below the horizon
        }
        self.through(st, x, n, y)
    }
    /// light that gets from `y` on a lamp to `x`
    #[inline]
    fn through(&self, st: &Stage, x: Vec3, n: Vec3, y: Vec3) -> Vec3 {
        let org = offset_origin(x, n, LIFT);
        let d = y - org;
        let l = d.length();
        if l < 1e-4 {
            return Vec3::ONE;
        }
        st.scene.transmittance(&Ray::segment(org, d / l, l * 0.9998 - 1e-3))
    }
    /// Looks at every lamp from some of the `points`; the first ones should already be spread well
    pub fn near(&self, st: &Stage, points: &[(Vec3, Vec3)], seed: u32) -> Near {
        let (mut out, mut each, mut bright) = (Near::default(), vec![], 0f32);
        for (i, c) in self.lamps.iter().enumerate() {
            let (mut sum, mut got, mut tried, mut low) = (0f32, Vec3::ZERO, 0, 1f32);
            for (k, &(x, n)) in points.iter().enumerate() {
                // the whole lamp is behind the surface, or too far away to notice
                let top = vec3(if n.x > 0.0 { c.hi.x } else { c.lo.x }, if n.y > 0.0 { c.hi.y } else { c.lo.y }, if n.z > 0.0 { c.hi.z } else { c.lo.z });
                if (top - x).dot(n) <= 0.0 || c.power < 1e-6 * (c.lo - x).max(x - c.hi).max(Vec3::ZERO).length_squared() {
                    continue;
                }
                let e = luminance(self.full(c, x, n));
                if e <= 0.0 {
                    continue;
                }
                let mut s = Sampler::sequence(seed.wrapping_add(i as u32 * 7919), k as u32, 41);
                let u = s.next_1d();
                let tr = self.look(st, c, &mut each, x, n, u, &mut s);
                (sum, got, tried, low) = (sum + e, got + tr * e, tried + 1, low.min(tr.y));
                // four looks do for faint ones, sixteen for the others
                if tried == 16 || tried >= 4 && sum < 0.02 * bright * tried as f32 {
                    break;
                }
            }
            if sum > 0.0 && got != Vec3::ZERO {
                bright += sum / tried as f32;
                let mean = got / sum;
                out.seen.push((i as u32, mean, if low > 0.75 { 0.15 } else { 1.0 }));
            } else if sum > 0.0 {
                out.rest.push(i as u32);
            }
        }
        out
    }
    /// Irradiance (kilolux) at `x`. The mean share of every lamp in sight is known; up to `rays` rays find out where this point differs from it.
    /// The result has the right mean, single values can be a little negative
    pub fn light(&self, st: &Stage, near: &Near, x: Vec3, n: Vec3, rays: u32, s: &mut Sampler, w: &mut Scratch) -> Lit {
        let mut out = [Vec3::ZERO; 3];
        let (mut total, mut all) = (0.0, 0.0);
        w.list.clear();
        for &(i, share, doubt) in &near.seen {
            let c = &self.lamps[i as usize];
            let e = self.full(c, x, n);
            out[c.group] += e * share;
            let l = luminance(e);
            total += l * doubt;
            all += l;
            w.list.push((e, total));
        }
        if total > 0.0 {
            // where all lamps are in full view there is little to find out
            let rays = ((rays as f32 * total / all).ceil() as u32).clamp(1, rays);
            let (step, u) = (total / rays as f32, s.next_1d());
            let (mut j, mut before) = (0, 0.0);
            for k in 0..rays {
                let v = (k as f32 + u) * step;
                while w.list[j].1 <= v && j + 1 < w.list.len() {
                    before = w.list[j].1;
                    j += 1;
                }
                let (i, share, _) = near.seen[j];
                let (c, (e, upto)) = (&self.lamps[i as usize], w.list[j]);
                if e == Vec3::ZERO {
                    continue;
                }
                let u = s.next_1d();
                let tr = self.look(st, c, &mut w.each, x, n, u, s);
                out[c.group] += e * (tr - share) * (step / (upto - before));
            }
        }
        // one look at the lamps that nobody nearby sees
        let weight = |c: &Lamp| c.power / ((c.lo - x).max(x - c.hi).max(Vec3::ZERO).length_squared() + 0.05);
        let total: f32 = near.rest.iter().map(|&c| weight(&self.lamps[c as usize])).sum();
        if total > 0.0 {
            let mut u = s.next_1d() * total;
            let mut pick = &self.lamps[near.rest[0] as usize];
            for &c in &near.rest {
                pick = &self.lamps[c as usize];
                u -= weight(pick);
                if u < 0.0 {
                    break;
                }
            }
            let u = s.next_1d();
            let (t, y) = self.aim(pick, u, s.next_2d());
            let d = y - x;
            let (cx, cy, d2) = (d.dot(n), -d.dot(t.n), d.length_squared());
            if cx > 0.0 && (cy > 0.0 || t.both) {
                let tr = self.through(st, x, n, y);
                if tr != Vec3::ZERO {
                    // density of the point: chance of the lamp x luminance / power
                    out[pick.group] += t.l / luminance(t.l) * tr * (cx * cy.abs() / (d2 * d2).max(1e-6) * pick.power * total / weight(pick) * if t.both { 0.5 } else { 1.0 });
                }
            }
        }
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn irradiance_of_a_square_overhead() {
        // square lamp of 2 m at 1 m height above the point, seen from its centre: E / L = 4 · 2 A/√(1+A²) atan(B/√(1+A²)) / 2 with A = B = 1
        let (a, b, c, d) = (vec3(-1.0, 1.0, -1.0), vec3(1.0, 1.0, -1.0), vec3(1.0, 1.0, 1.0), vec3(-1.0, 1.0, 1.0));
        let e = form([a, b, c], Vec3::Y) + form([a, c, d], Vec3::Y);
        let k = 1.0f32 / 2.0f32.sqrt();
        let want = 4.0 * 0.5 * (2.0 * k * k.atan());
        assert!((e - want).abs() < 1e-5, "{e} {want}");
        // a wall that rises to the horizon and below: only the upper half counts
        let half = form([vec3(1.0, -1.0, -1.0), vec3(1.0, -1.0, 1.0), vec3(1.0, 1.0, 1.0)], Vec3::Y) + form([vec3(1.0, -1.0, -1.0), vec3(1.0, 1.0, 1.0), vec3(1.0, 1.0, -1.0)], Vec3::Y);
        let upper = form([vec3(1.0, 0.0, -1.0), vec3(1.0, 0.0, 1.0), vec3(1.0, 1.0, 1.0)], Vec3::Y) + form([vec3(1.0, 0.0, -1.0), vec3(1.0, 1.0, 1.0), vec3(1.0, 1.0, -1.0)], Vec3::Y);
        assert!((half - upper).abs() < 1e-5 && upper > 0.1, "{half} {upper}");
    }
    #[test]
    fn small_triangles_match_the_exact_formula() {
        let t = Tri { p: [vec3(0.0, 2.5, 0.0), vec3(0.2, 2.5, 0.0), vec3(0.0, 2.5, 0.2)], n: Vec3::NEG_Y, area: 0.02, both: false, l: Vec3::ONE };
        for x in [vec3(0.0, 0.0, 0.0), vec3(3.0, 0.5, 1.0), vec3(-1.0, 1.0, 0.4)] {
            let n = vec3(0.2, 1.0, -0.1).normalize();
            let (a, b) = (t.form(x, n), form(t.p.map(|p| p - x), n));
            assert!((a / b - 1.0).abs() < 0.02, "{a} {b}");
        }
        assert_eq!(t.form(vec3(0.0, 3.0, 0.0), Vec3::NEG_Y), 0.0);
    }
}
