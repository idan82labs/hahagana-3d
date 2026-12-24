//! Light that reaches a surface straight from the lamps. The irradiance of an evenly bright triangle has an exact formula (Lambert 1760); rays only find out what
//! stands in between. Where nothing does, the result has no noise at all.
use crate::bake::{Stage, LIFT};
use rt_core::bvh::Ray;
use rt_core::light::Light;
use rt_core::material::beam_gain;
use rt_core::math::*;
use rt_core::par;
use rt_core::sampler::Sampler;
use rt_core::scene::Scene;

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
    /// flat and shining to one side, or with a beam: sum of luminance x area x normal, otherwise zero
    flow: Vec3,
    /// see rt_core::Material::beam; the axis is that of `flow`
    beam: f32,
    /// mean colour, luminance 1
    colour: Vec3,
    /// squared distance from which it counts as a point
    far2: f32,
    /// for the others, without `flow`: intensity in all directions (luminance x area x cosine), octahedral map of `ROUND` x `ROUND` nodes; empty if there are few triangles
    round: Vec<f32>,
    /// running sum of luminance x area over its triangles
    parts: Vec<f32>,
}
const ROUND: usize = 33;
/// Unit vector to the square 0 … 1
#[inline]
fn octahedral(d: Vec3) -> Vec2 {
    let q = d / (d.x.abs() + d.y.abs() + d.z.abs()).max(1e-20);
    let p = if q.y >= 0.0 { vec2(q.x, q.z) } else { vec2((1.0 - q.z.abs()) * 1f32.copysign(q.x), (1.0 - q.x.abs()) * 1f32.copysign(q.z)) };
    p * 0.5 + 0.5
}
fn direction(p: Vec2) -> Vec3 {
    let p = p * 2.0 - 1.0;
    let y = 1.0 - p.x.abs() - p.y.abs();
    let t = (-y).max(0.0);
    vec3(p.x - t * 1f32.copysign(p.x), y, p.y - t * 1f32.copysign(p.y)).normalize()
}
impl Lamp {
    /// intensity towards `d`
    #[inline]
    fn towards(&self, d: Vec3) -> f32 {
        let p = octahedral(d) * (ROUND - 1) as f32;
        let (x, y) = ((p.x as usize).min(ROUND - 2), (p.y as usize).min(ROUND - 2));
        let (fx, fy) = (p.x - x as f32, p.y - y as f32);
        let at = |x: usize, y: usize| self.round[y * ROUND + x];
        lerp(lerp(at(x, y), at(x + 1, y), fx), lerp(at(x, y + 1), at(x + 1, y + 1), fx), fy)
    }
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
impl Near {
    /// for the next start of the program
    pub fn write(&self, out: &mut Vec<u8>) {
        out.extend((self.seen.len() as u32).to_le_bytes());
        out.extend((self.rest.len() as u32).to_le_bytes());
        for (i, share, doubt) in &self.seen {
            out.extend(i.to_le_bytes());
            [share.x, share.y, share.z, *doubt].iter().for_each(|v| out.extend(v.to_le_bytes()));
        }
        self.rest.iter().for_each(|i| out.extend(i.to_le_bytes()));
    }
    /// Takes one entry from the front of `b`; `lamps` = how many there are
    pub fn read(b: &mut &[u8], lamps: usize) -> Option<Near> {
        let mut next = || -> Option<u32> { let (a, rest) = b.split_at_checked(4)?; *b = rest; Some(u32::from_le_bytes(a.try_into().ok()?)) };
        let (seen, rest) = (next()? as usize, next()? as usize);
        if seen > lamps || rest > lamps {
            return None;
        }
        let mut n = Near::default();
        for _ in 0..seen {
            let i = next()?;
            let v = [next()?, next()?, next()?, next()?].map(f32::from_bits);
            n.seen.push((i, vec3(v[0], v[1], v[2]), v[3]));
        }
        n.rest = (0..rest).map(|_| next()).collect::<Option<_>>()?;
        (n.seen.iter().all(|s| (s.0 as usize) < lamps) && n.rest.iter().all(|&i| (i as usize) < lamps)).then_some(n)
    }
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
/// Point of a triangle closest to `x` (Ericson, Real-Time Collision Detection, 5.1.5)
fn closest(p: &[Vec3; 3], x: Vec3) -> Vec3 {
    let (ab, ac, ax) = (p[1] - p[0], p[2] - p[0], x - p[0]);
    let (d1, d2) = (ab.dot(ax), ac.dot(ax));
    if d1 <= 0.0 && d2 <= 0.0 {
        return p[0];
    }
    let bx = x - p[1];
    let (d3, d4) = (ab.dot(bx), ac.dot(bx));
    if d3 >= 0.0 && d4 <= d3 {
        return p[1];
    }
    let vc = d1 * d4 - d3 * d2;
    if vc <= 0.0 && d1 >= 0.0 && d3 <= 0.0 {
        return p[0] + ab * (d1 / (d1 - d3).max(1e-20));
    }
    let cx = x - p[2];
    let (d5, d6) = (ab.dot(cx), ac.dot(cx));
    if d6 >= 0.0 && d5 <= d6 {
        return p[2];
    }
    let vb = d5 * d2 - d1 * d6;
    if vb <= 0.0 && d2 >= 0.0 && d6 <= 0.0 {
        return p[0] + ac * (d2 / (d2 - d6).max(1e-20));
    }
    let va = d3 * d6 - d5 * d4;
    if va <= 0.0 && d4 - d3 >= 0.0 && d5 - d6 >= 0.0 {
        return p[1] + (p[2] - p[1]) * ((d4 - d3) / (d4 - d3 + d5 - d6).max(1e-20));
    }
    let k = 1.0 / (va + vb + vc);
    p[0] + ab * (vb * k) + ac * (vc * k)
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

/// The faces of `list` that shine into the open. Lenses are often closed bodies: the back lies on the housing and lights nothing, but it would take part of the samples,
/// and at half a millimetre from the housing it is easily seen through it
pub fn open(s: &Scene, list: &[Light]) -> Vec<Light> {
    let free = par::map(list.len(), |i| {
        let l = &list[i];
        l.two_sided || [(1.0 / 3.0, 1.0 / 3.0), (0.1, 0.1), (0.8, 0.1), (0.1, 0.8)].iter().any(|&(a, b)| !s.occluded(&Ray::segment(l.p + l.e1 * a + l.e2 * b + l.n * 5e-5, l.n, 2e-3)))
    });
    list.iter().zip(free).filter(|l| l.1).map(|l| l.0.clone()).collect()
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
            let fits = |c: &Lamp| c.group == g && c.beam == l.beam && (lo - c.hi).max(c.lo - hi).max_element() < 0.06 && (hi.max(c.hi) - lo.min(c.lo)).max_element() < 2.5;
            match found.iter_mut().rev().take(6).find(|c| fits(&c.0)) {
                Some((c, tris)) => {
                    (c.lo, c.hi, c.power) = (c.lo.min(lo), c.hi.max(hi), c.power + power);
                    tris.push(t);
                }
                None => found.push((Lamp { tris: 0..0, lo, hi, power, group: g, beam: l.beam, flow: Vec3::ZERO, colour: Vec3::ONE, far2: 0.0, round: vec![], parts: vec![] }, vec![t])),
            }
        }
        let mut out = Lamps::default();
        for (mut c, tris) in found {
            c.tris = out.tris.len()..out.tris.len() + tris.len();
            c.far2 = 25.0 * (c.hi - c.lo).length_squared();
            if c.beam != 1.0 || tris.iter().all(|t| !t.both && t.n.dot(tris[0].n) > 0.999) {
                c.flow = tris.iter().map(|t| t.n * (luminance(t.l) * t.area)).sum();
                // the light of a lens that is not quite flat is not lost
                c.flow *= if c.beam == 1.0 { 1.0 } else { c.power / c.flow.length().max(1e-12) };
            }
            let sum = tris.iter().map(|t| t.l * t.area).sum::<Vec3>();
            c.colour = sum / luminance(sum).max(1e-12);
            if c.flow == Vec3::ZERO && tris.len() > 4 {
                c.round = (0..ROUND * ROUND).map(|i| {
                    let d = direction(vec2((i % ROUND) as f32, (i / ROUND) as f32) / (ROUND - 1) as f32);
                    tris.iter().map(|t| luminance(t.l) * t.area * if t.both { t.n.dot(d).abs() } else { t.n.dot(d).max(0.0) }).sum()
                }).collect();
            }
            let mut sum = 0.0;
            c.parts = tris.iter().map(|t| { sum += luminance(t.l) * t.area; sum }).collect();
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
    /// Unhindered light of a lamp at (x, n)
    #[inline]
    fn full(&self, c: &Lamp, x: Vec3, n: Vec3) -> Vec3 {
        let d = (c.lo + c.hi) * 0.5 - x;
        let d2 = d.length_squared();
        if d2 > c.far2 {
            let a = d.dot(n);
            // close to the horizon the exact formula cuts the lamp
            if a * a > 0.02 * d2 || a < 0.0 {
                if a <= 0.0 {
                    return Vec3::ZERO;
                }
                if c.flow != Vec3::ZERO {
                    let b = -d.dot(c.flow);
                    return if b > 0.0 { c.colour * (a * b / (d2 * d2) * beam_gain(c.beam, b / (c.power * d2.sqrt()))) } else { Vec3::ZERO };
                }
                if !c.round.is_empty() {
                    let l = d2.sqrt();
                    return c.colour * (c.towards(d / -l) * a / (l * d2));
                }
            }
        }
        self.tris[c.tris.clone()].iter().map(|t| t.l * t.form(x, n)).sum::<Vec3>() * self.gain(c, (c.lo + c.hi) * 0.5, x)
    }
    /// effect of the beam between the point `y` of a lamp and `x`
    #[inline]
    fn gain(&self, c: &Lamp, y: Vec3, x: Vec3) -> f32 {
        if c.beam == 1.0 { 1.0 } else { beam_gain(c.beam, (x - y).normalize_or_zero().dot(c.flow) / c.power) }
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
        if c.parts.len() > 4 && ((c.lo + c.hi) * 0.5 - x).length_squared() > c.far2 {
            // from far away every part that is turned this way counts by its size
            let mut u = u;
            for _ in 0..8 {
                let v = u * c.parts[c.parts.len() - 1];
                let t = &self.tris[c.tris.start + c.parts.partition_point(|e| *e <= v).min(c.parts.len() - 1)];
                let y = t.point(s.next_2d());
                let cos = t.n.dot((x - y).normalize_or_zero());
                if (y - x).dot(n) > 0.0 && s.next_1d() < if t.both { cos.abs() } else { cos } {
                    return self.through(st, x, n, y);
                }
                u = s.next_1d();
            }
        }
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
        st.scene.transmittance(&Ray::segment(org, d / l, l * 0.9998 - 1e-4))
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
    /// `full`, but closer to the lamp than `soft` it stays as bright as at that distance: the bright rim around a lamp is narrower than what the map can show
    #[inline]
    fn full_soft(&self, c: &Lamp, x: Vec3, n: Vec3, soft: f32) -> Vec3 {
        if (c.lo - x).max(x - c.hi).max(Vec3::ZERO).length_squared() >= soft * soft {
            return self.full(c, x, n);
        }
        let y = self.tris[c.tris.clone()].iter().map(|t| closest(&t.p, x)).min_by(|a, b| a.distance_squared(x).total_cmp(&b.distance_squared(x))).unwrap_or(x);
        let d = x.distance(y);
        if d >= soft {
            return self.full(c, x, n);
        }
        self.full(c, if d > 1e-4 { y + (x - y) * (soft / d) } else { x - n * soft }, n)
    }
    /// Irradiance (kilolux) at `x`. The mean share of every lamp in sight is known; up to `rays` rays find out where this point differs from it.
    /// The result has the right mean, single values can be a little negative. `soft`: see `full_soft`, metres
    #[allow(clippy::too_many_arguments)]
    pub fn light(&self, st: &Stage, near: &Near, x: Vec3, n: Vec3, soft: f32, rays: u32, s: &mut Sampler, w: &mut Scratch) -> Lit {
        let mut out = [Vec3::ZERO; 3];
        let (mut total, mut all) = (0.0, 0.0);
        w.list.clear();
        for &(i, share, doubt) in &near.seen {
            let c = &self.lamps[i as usize];
            let e = self.full_soft(c, x, n, soft);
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
            let e = self.full_soft(pick, x, n, soft);
            if e != Vec3::ZERO {
                let u = s.next_1d();
                let tr = self.look(st, pick, &mut w.each, x, n, u, s);
                // a lamp that touches the surface would be far brighter than its weight
                out[pick.group] += e * tr * (total / weight(pick)).min(4.0 * total / luminance(e));
            }
        }
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use rt_core::light::Light;
    use std::f32::consts::PI;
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
    fn lamps_around_a_patch_come_back() {
        let list = [Near { seen: vec![(3, vec3(0.1, 0.2, 0.3), 1.0), (0, Vec3::ONE, 0.15)], rest: vec![1, 2] }, Near::default()];
        let mut b = vec![];
        list.iter().for_each(|n| n.write(&mut b));
        let mut r = &b[..];
        let back = [Near::read(&mut r, 4).unwrap(), Near::read(&mut r, 4).unwrap()];
        assert!(r.is_empty() && back[0].seen == list[0].seen && back[0].rest == list[0].rest && back[1].seen.is_empty());
        assert!(Near::read(&mut &b[..], 3).is_none() && Near::read(&mut &b[..20], 4).is_none());
    }
    #[test]
    fn closest_point_of_a_triangle() {
        let p = [vec3(0.0, 0.0, 0.0), vec3(1.0, 0.2, 0.0), vec3(0.3, 0.9, 0.4)];
        let mut s = Sampler::sequence(3, 0, 1);
        for _ in 0..200 {
            let x = vec3(s.next_1d(), s.next_1d(), s.next_1d()) * 4.0 - 1.5;
            let best = (0..=60).flat_map(|i| (0..=60 - i).map(move |j| (i as f32 / 60.0, j as f32 / 60.0))).map(|(a, b)| (p[0] + (p[1] - p[0]) * a + (p[2] - p[0]) * b).distance(x)).fold(f32::MAX, f32::min);
            let d = closest(&p, x).distance(x);
            assert!(d <= best + 1e-5 && d > best - 0.02, "{d} {best}");
        }
    }
    #[test]
    fn beams_keep_their_flux() {
        // round lens of 6 cm, 3 m above a floor: whatever the beam, the same light arrives below; on the axis it is (n + 1) / 2 times that of an even lamp
        let lens = |beam: f32| {
            let at = |i: usize| vec3((i as f32 * PI / 8.0).cos() * 0.03, 3.0, (i as f32 * PI / 8.0).sin() * 0.03);
            let list: Vec<_> = (0..16).map(|i| {
                let (p, a, b) = (vec3(0.0, 3.0, 0.0), at(i), at(i + 1));
                let n = (a - p).cross(b - p);
                Light { p, e1: a - p, e2: b - p, n: n.normalize(), area: n.length() * 0.5, radiance: Vec3::ONE, beam, two_sided: false, channel: 0, office: 0 }
            }).collect();
            assert!(list[0].n.y < -0.99);
            Lamps::new(&list, &[Some(0), None, None, None, None, None, None, None], &[Vec3::ONE; 3])
        };
        for beam in [1.0, 3.5, 14.0] {
            let l = lens(beam);
            assert_eq!(l.len(), 1);
            let e = |r: f32| l.full(&l.lamps[0], vec3(r, 0.0, 0.0), Vec3::Y).x;
            let sum: f32 = (0..4000).map(|i| { let r = (i as f32 + 0.5) * 0.01; e(r) * 2.0 * PI * r * 0.01 }).sum();
            let flux = PI * l.lamps[0].power;
            assert!((sum / flux - 1.0).abs() < 0.03, "beam {beam}: {sum} {flux}");
            assert!((e(0.0) / (flux * (beam + 1.0) / (2.0 * PI) / 9.0) - 1.0).abs() < 0.01, "beam {beam}: {}", e(0.0));
        }
    }
    #[test]
    fn round_lamps_from_far_match_their_triangles() {
        // a diffuser: tube of 1.2 m x 6 cm with 12 sides, open ends
        let at = |i: usize, x: f32| vec3(x, 3.0 + (i as f32 * PI / 6.0).cos() * 0.03, (i as f32 * PI / 6.0).sin() * 0.03);
        let list: Vec<_> = (0..12).flat_map(|i| [[at(i, 0.0), at(i + 1, 0.0), at(i + 1, 1.2)], [at(i, 0.0), at(i + 1, 1.2), at(i, 1.2)]]).map(|p| {
            let m = (p[1] - p[0]).cross(p[2] - p[0]);
            let out = m.normalize() * 1f32.copysign(m.dot((p[0] + p[1] + p[2]) / 3.0 - vec3(0.6, 3.0, 0.0)));
            Light { p: p[0], e1: p[1] - p[0], e2: p[2] - p[0], n: out, area: m.length() * 0.5, radiance: vec3(1.0, 0.8, 0.5), beam: 1.0, two_sided: false, channel: 0, office: 0 }
        }).collect();
        let l = Lamps::new(&list, &[Some(0), None, None, None, None, None, None, None], &[Vec3::ONE; 3]);
        assert!(l.len() == 1 && l.lamps[0].flow == Vec3::ZERO && !l.lamps[0].round.is_empty());
        for x in [vec3(0.6, 0.0, 6.5), vec3(8.0, 0.0, 2.0), vec3(-3.0, 1.0, -7.0), vec3(12.0, 2.0, 0.5), vec3(9.0, 7.0, 3.0)] {
            let n = (vec3(0.6, 3.0, 0.0) - x + vec3(0.8, 1.5, -1.0)).normalize();
            let exact = l.tris.iter().map(|t| t.l * t.form(x, n)).sum::<Vec3>();
            let e = l.full(&l.lamps[0], x, n);
            // from the side it is brightest; almost along its axis little light is left and the table may be off by a small part of the brightest
            let side = 0.06 * 1.2 / x.distance_squared(vec3(0.6, 3.0, 0.0));
            assert!((e.x - exact.x).abs() < 0.04 * exact.x + 0.02 * side && (e.y / e.x - 0.8).abs() < 1e-3, "{x}: {e} {exact}");
        }
        let mut s = Sampler::sequence(5, 0, 1);
        for _ in 0..200 {
            let d = (vec3(s.next_1d(), s.next_1d(), s.next_1d()) * 2.0 - 1.0).normalize();
            assert!(direction(octahedral(d)).distance(d) < 1e-4, "{d}");
        }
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
