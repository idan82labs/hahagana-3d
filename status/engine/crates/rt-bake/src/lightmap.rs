//! What happens to a light map between the ray tracer and the texture file: noise filter, filling of hidden and unused texels, reduction, 8 bit.
//! All steps respect the charts of the atlas: texels of different charts never mix.
use crate::atlas::{Atlas, Seam};
use rt_core::math::*;
use rt_core::par;
use std::collections::HashMap;

/// Channels of one map, each in two independent halves of the samples
pub struct Halves {
    pub size: usize,
    pub a: Vec<Vec<f32>>,
    pub b: Vec<Vec<f32>>,
}

/// Chart number + 1 per texel at `size >> k`, 0 = unused
pub fn chart_ids(a: &Atlas, k: u32) -> Vec<u32> {
    let n = a.size >> k;
    par::map(n * n, |i| a.chart_of_block(i % n, i / n, k).map_or(0, |c| c + 1))
}

/// Strength of the noise filter
#[derive(Clone, Copy, Debug)]
pub struct Filter {
    pub radius: usize,
    pub patch: usize,
    /// tolerated difference in standard deviations of the noise
    pub k: f32,
    /// the most that one texel can add to the distance of two patches (weights end at 8 on average over the patch). Without a limit a single hot sample makes all
    /// patches around it unlike any other, and a disc of raw noise stays there. A line of texels, as an edge of a shadow, still tells patches apart
    pub most: f32,
    /// light that grows or fades steadily counts as equal: a plane is fitted through the texels that resemble each other instead of their mean
    pub plane: bool,
    /// differences of this share of the light count as noise
    pub soft: f32,
}
impl Default for Filter {
    fn default() -> Self {
        Filter { radius: 7, patch: 3, k: 0.8, most: 40.0, plane: false, soft: 0.0 }
    }
}

/// Non-local means on a light map. `id` = chart number of texels with data, 0 elsewhere. The channels share their weights: light that changes in one of them is
/// an edge for all. The halves filter each other, so noise does not vote for itself; a second round takes its weights from the result of the first.
pub fn denoise(m: &Halves, id: &[u32], normal: &[Vec3], f: &Filter) -> Vec<Vec<f32>> {
    let (n, ch) = (m.size, m.a.len());
    let mean = |a: &[Vec<f32>], b: &[Vec<f32>]| -> Vec<Vec<f32>> { a.iter().zip(b).map(|(a, b)| a.iter().zip(b).map(|(a, b)| 0.5 * (a + b)).collect()).collect() };
    let var: Vec<Vec<f32>> = (0..ch).map(|c| spread(&m.a[c], &m.b[c], id, n, 2)).collect(); // variance of one half
    let one = pass(&m.a, &m.b, None, &var, id, normal, n, f);
    let two = pass(&m.b, &m.a, None, &var, id, normal, n, f);
    let slope = mean(&one.slope, &two.slope);
    let (one, two) = (one.px, two.px);
    let rest: Vec<Vec<f32>> = (0..ch).map(|c| spread(&one[c], &two[c], id, n, 3).iter().zip(&var[c]).map(|(r, v)| 0.5 * r.min(*v) + 0.02 * v).collect()).collect();
    pass(&mean(&m.a, &m.b), &mean(&one, &two), f.plane.then_some(&slope[..]), &rest, id, normal, n, f).px
}
/// `denoise` over several resolutions: what changes slowly comes from the map at half the resolution, where every texel has four times the samples, only the detail from
/// the finer one. `radius`: one per resolution, the finest first. Every halving must keep the charts apart.
pub fn clean(m: Halves, id: &[u32], normal: &[Vec3], radius: &[usize], f: &Filter) -> Vec<Vec<f32>> {
    let n = m.size;
    let mut fine = denoise(&m, id, normal, &Filter { radius: radius[0], ..*f });
    if radius.len() < 2 {
        return fine;
    }
    let half = n / 2;
    let four = |i: usize| { let (x, y) = (i % half * 2, i / half * 2); [y * n + x, y * n + x + 1, (y + 1) * n + x, (y + 1) * n + x + 1] };
    let first = |i: usize| four(i).into_iter().find(|&j| id[j] != 0);
    let small = |p: &Vec<f32>| -> Vec<f32> { par::map(half * half, |i| { let (s, k) = four(i).into_iter().filter(|&j| id[j] != 0).fold((0.0, 0.0), |s, j| (s.0 + p[j], s.1 + 1.0)); if k > 0.0 { s / k } else { 0.0 } }) };
    let id2: Vec<u32> = (0..half * half).map(|i| first(i).map_or(0, |j| id[j])).collect();
    let normal2: Vec<Vec3> = (0..half * half).map(|i| first(i).map_or(Vec3::ZERO, |j| normal[j])).collect();
    let halves = Halves { size: half, a: m.a.iter().map(small).collect(), b: m.b.iter().map(small).collect() };
    drop(m);
    // little noise is left on the coarser maps, and neighbours always differ a bit in daylight: whole patches would find nothing that resembles them, and what is
    // left of the noise would stay as clouds a hand or two wide
    let slow = clean(halves, &id2, &normal2, &radius[1..], &Filter { patch: 1, plane: true, soft: 0.06, ..*f });
    for (p, slow) in fine.iter_mut().zip(slow) {
        let miss: Vec<f32> = small(p).iter().zip(&slow).map(|(a, b)| b - a).collect();
        p.iter_mut().zip(double(&miss, &id2, id, n)).for_each(|(p, m)| *p = (*p + m).max(0.0));
    }
    fine
}
/// A map of half the size on `n` x `n` texels: between the four nearest values of the same chart, 0 if there are none
pub fn double(v: &[f32], small: &[u32], id: &[u32], n: usize) -> Vec<f32> {
    let half = (n / 2) as isize;
    par::map(n * n, |i| {
        if id[i] == 0 {
            return 0.0;
        }
        let (x, y) = ((i % n) as isize, (i / n) as isize);
        let (x0, y0) = ((x - 1).div_euclid(2), (y - 1).div_euclid(2));
        let (mut s, mut w) = (0.0, 0.0);
        for (qx, qy) in [(x0, y0), (x0 + 1, y0), (x0, y0 + 1), (x0 + 1, y0 + 1)] {
            if qx >= 0 && qy >= 0 && qx < half && qy < half {
                let j = (qy * half + qx) as usize;
                if small[j] == id[i] {
                    let near = |a: isize, b: isize| if a == b.div_euclid(2) { 0.75 } else { 0.25 };
                    let k = near(qx, x) * near(qy, y);
                    s += v[j] * k;
                    w += k;
                }
            }
        }
        if w > 0.0 { s / w } else { 0.0 }
    })
}
/// Chart numbers at half the resolution. Every halving must keep the charts apart.
fn halve(id: &[u32], n: usize) -> Vec<u32> {
    let half = n / 2;
    par::map(half * half, |i| { let j = i / half * 2 * n + i % half * 2; [j, j + 1, j + n, j + n + 1].into_iter().map(|j| id[j]).find(|c| *c != 0).unwrap_or(0) })
}
/// What `sparse` took out of a map, in blocks of texels
pub struct Rest {
    groups: Vec<std::ops::Range<usize>>,
    /// per channel: light to give back for every unit of the weight that a texel has
    share: Vec<Vec<f32>>,
    /// per group: part of the weight that does not depend on the texel
    floor: Vec<Vec<f32>>,
}
/// Takes single hot samples out: far brighter than their surroundings and only in one of the halves, a ray that found something small and bright by chance (a lamp
/// mirrored in a door handle). They are up to 7 % of the texels and carry up to 8 % of the lamplight; the noise filter would make pale spots of them. `Rest::back`
/// spreads their light over a metre or two, in proportion to the light that is there. `groups`: channels of one colour. Blocks of `2^k` texels
pub fn sparse(m: &mut Halves, id: &[u32], groups: &[std::ops::Range<usize>], k: u32) -> Rest {
    const REACH: usize = 4;
    let n = m.size;
    let (mut ids, mut size) = (id.to_vec(), n);
    for _ in 0..k {
        (ids, size) = (halve(&ids, size), size / 2);
    }
    let mut out = Rest { groups: groups.to_vec(), share: vec![vec![]; m.a.len()], floor: vec![] };
    for g in groups {
        let sum = |h: &[Vec<f32>]| -> Vec<f32> { par::map(n * n, |i| g.clone().map(|c| h[c][i]).sum()) };
        let (a, b) = (sum(&m.a), sum(&m.b));
        let keep: Vec<(f32, f32)> = par::map(n * n, |i| {
            if id[i] == 0 {
                return (1.0, 1.0);
            }
            let (x, y) = (i % n, i / n);
            let area = |r: usize| (y.saturating_sub(r)..=(y + r).min(n - 1)).flat_map(move |y| (x.saturating_sub(r)..=(x + r).min(n - 1)).map(move |x| y * n + x)).filter(|&j| id[j] == id[i]);
            let (lo, hi) = (a[i].min(b[i]), a[i].max(b[i]));
            // most texels are no brighter than those beside them
            if x > 0 && y > 0 && x + 1 < n && y + 1 < n {
                let mut s = [i - 1, i + 1, i - n, i + n].map(|j| if id[j] == id[i] { a[j].min(b[j]) } else { f32::MIN });
                s.sort_unstable_by(f32::total_cmp);
                if hi <= 1.5 * s[1] {
                    return (1.0, 1.0);
                }
            }
            // medians of 5 x 5 texels: of each half, and of their difference
            let (mut v, mut q) = ([[0f32; 25]; 3], 0);
            for j in area(2) {
                (v[0][q], v[1][q], v[2][q]) = (a[j], b[j], (a[j] - b[j]).abs());
                q += 1;
            }
            let [p, r, d] = v.map(|mut v| *v[..q].select_nth_unstable_by(q / 2, f32::total_cmp).1);
            let (mid, noise) = (0.5 * (p + r).max(0.0), d / 0.954);
            let top = 1.5 * mid + 4.0 * noise;
            // light that is really there shows in both halves, and in a texel beside this one too
            let real = if lo > top { area(1).any(|j| j != i && a[j].min(b[j]) > top) } else { hi <= 1.25 * lo + 4.0 * noise };
            if q < 6 || hi <= top || real {
                return (1.0, 1.0);
            }
            let f = |v: f32| if v > top { mid / v } else { 1.0 };
            (f(a[i]), f(b[i]))
        });
        // per block: what is taken from every channel, what stays, number of texels
        let block = |v: &(dyn Fn(usize) -> f32 + Sync)| -> Vec<f32> { par::map(size * size, |q| { let j = (q / size * n + q % size) << k; (0..1usize << (2 * k)).map(|t| j + (t >> k) * n + (t & ((1 << k) - 1))).filter(|&i| id[i] != 0).map(v).sum() }) };
        let wide = |v: Vec<f32>, w: Vec<f32>| -> Vec<(f32, f32)> { let v: Vec<(f32, f32)> = v.into_iter().zip(w).collect(); window(&window(&v, &ids, size, REACH), &ids, size, REACH) };
        let left = |i: usize| 0.5 * (a[i] * keep[i].0 + b[i] * keep[i].1);
        let around = wide(block(&|i| left(i).max(0.0)), block(&|_| 1.0));
        let all = wide(block(&|i| 0.5 * (a[i] + b[i]).max(0.0)), block(&|_| 1.0));
        let floor: Vec<f32> = all.iter().map(|s| if s.1 > 0.0 { 0.05 * s.0 / s.1 } else { 0.0 }).collect();
        for c in g.clone() {
            let gone = wide(block(&|i| 0.5 * (m.a[c][i] * (1.0 - keep[i].0) + m.b[c][i] * (1.0 - keep[i].1))), vec![0.0; size * size]);
            out.share[c] = (0..size * size).map(|q| { let w = around[q].0 + around[q].1 * floor[q]; if w > 0.0 { (gone[q].0 / w).max(0.0) } else { 0.0 } }).collect();
        }
        out.floor.push(floor);
        for c in g.clone() {
            m.a[c].iter_mut().zip(&keep).for_each(|(v, f)| *v *= f.0);
            m.b[c].iter_mut().zip(&keep).for_each(|(v, f)| *v *= f.1);
        }
    }
    out
}
impl Rest {
    /// Adds the light to the filtered map
    pub fn back(&self, px: &mut [Vec<f32>], id: &[u32], n: usize) {
        let mut ids = vec![id.to_vec()];
        while (n >> (ids.len() - 1)).pow(2) > self.floor[0].len() {
            ids.push(halve(&ids[ids.len() - 1], n >> (ids.len() - 1)));
        }
        let up = |v: &Vec<f32>| (1..ids.len()).rev().fold(v.clone(), |v, l| double(&v, &ids[l], &ids[l - 1], n >> (l - 1)));
        for (g, floor) in self.groups.iter().zip(&self.floor) {
            let floor = up(floor);
            let weight: Vec<f32> = par::map(n * n, |i| if id[i] == 0 { 0.0 } else { g.clone().map(|c| px[c][i]).sum::<f32>().max(0.0) + floor[i] });
            for c in g.clone() {
                px[c].iter_mut().zip(up(&self.share[c])).zip(&weight).for_each(|((p, s), w)| *p += s * w);
            }
        }
    }
}
/// For raw samples from before the lamps were cleared of faces inside their housing: patches of up to six texels that are more than three times as bright as
/// everything around them, in both halves. Returns the number of texels
pub fn spots(m: &mut Halves, id: &[u32], g: std::ops::Range<usize>) -> usize {
    const R: isize = 6;
    let n = m.size as isize;
    let v: Vec<f32> = par::map(id.len(), |i| g.clone().map(|c| 0.5 * (m.a[c][i] + m.b[c][i])).sum());
    let mean = v.iter().zip(id).filter(|(_, i)| **i != 0).map(|(v, _)| *v as f64).sum::<f64>() / id.iter().filter(|i| **i != 0).count().max(1) as f64;
    let keep: Vec<f32> = par::map(id.len(), |i| {
        if id[i] == 0 || v[i] < 0.5 * mean as f32 {
            return 1.0;
        }
        let (x, y) = (i as isize % n, i as isize / n);
        let around = [(1, 0), (0, 1), (1, 1), (1, -1)].iter().map(|&(dx, dy)| {
            let (mut l, mut k) = ([0f32; 2 * R as usize + 1], 0);
            for j in (-R..=R).map(|t| (x + t * dx, y + t * dy)).filter(|q| q.0 >= 0 && q.1 >= 0 && q.0 < n && q.1 < n).map(|q| (q.1 * n + q.0) as usize).filter(|&j| id[j] == id[i]) {
                l[k] = v[j];
                k += 1;
            }
            *l[..k].select_nth_unstable_by((k - 1) / 2, f32::total_cmp).1
        }).fold(0.0, f32::max);
        if v[i] > 3.0 * around { around / v[i] } else { 1.0 }
    });
    for c in g {
        m.a[c].iter_mut().zip(&keep).for_each(|(v, f)| *v *= f);
        m.b[c].iter_mut().zip(&keep).for_each(|(v, f)| *v *= f);
    }
    keep.iter().filter(|f| **f < 1.0).count()
}
/// Sums over (2 r + 1)² texels of the same chart
fn window(v: &[(f32, f32)], id: &[u32], n: usize, r: usize) -> Vec<(f32, f32)> {
    // separable box; charts are told apart in both passes
    let line = |src: &[(f32, f32)], step: usize, i: usize, x: usize| -> (f32, f32) {
        let mut s = (0.0, 0.0);
        for k in x.saturating_sub(r)..=(x + r).min(n - 1) {
            let j = i + k * step - x * step;
            if id[j] == id[i] {
                s.0 += src[j].0;
                s.1 += src[j].1;
            }
        }
        s
    };
    let one: Vec<(f32, f32)> = par::map(n * n, |i| if id[i] == 0 { (0.0, 0.0) } else { line(v, 1, i, i % n) });
    par::map(n * n, |i| if id[i] == 0 { (0.0, 0.0) } else { line(&one, n, i, i / n) })
}
/// Variance of a and b, from their difference, averaged over (2 r + 1)² texels of the chart
fn spread(a: &[f32], b: &[f32], id: &[u32], n: usize, r: usize) -> Vec<f32> {
    let one: Vec<(f32, f32)> = par::map(n * n, |i| if id[i] == 0 { (0.0, 0.0) } else { (0.5 * sq(a[i] - b[i]), 1.0) });
    window(&one, id, n, r).into_iter().map(|s| if s.1 > 0.0 { s.0 / s.1 } else { 0.0 }).collect()
}
/// Weighted means of `data`, weights from patches of `guide` with variance `var`
struct Fit {
    px: Vec<Vec<f32>>,
    /// with `plane`: per channel how much the light grows from texel to texel, to the right and upwards
    slope: Vec<Vec<f32>>,
}
/// `slope`: of the guide, from a pass before
#[allow(clippy::too_many_arguments)]
fn pass(data: &[Vec<f32>], guide: &[Vec<f32>], slope: Option<&[Vec<f32>]>, var: &[Vec<f32>], id: &[u32], normal: &[Vec3], n: usize, f: &Filter) -> Fit {
    let ch = data.len();
    // sums per texel: light of every channel, weight; for planes also light x offset, and the moments of the offsets
    let sums = if f.plane { 3 * ch + 6 } else { ch + 1 };
    let (r, pr) = (f.radius as isize, f.patch as isize);
    // brightness of the map, to keep the comparison finite where a channel has no noise at all
    let floor: Vec<f32> = guide.iter().map(|g| { let (s, k) = g.iter().zip(id).filter(|(_, i)| **i != 0).fold((0f64, 0f64), |a, (g, _)| (a.0 + *g as f64, a.1 + 1.0)); (sq((s / k.max(1.0)) as f32 * 0.004) + 1e-18) as f32 }).collect();
    const BAND: usize = 32;
    let bands = par::map(n.div_ceil(BAND), |band| {
        let (y0, y1) = ((band * BAND) as isize, ((band + 1) * BAND).min(n) as isize);
        let rows = (y1 - y0) as usize;
        let mut acc = vec![0f32; rows * n * sums];
        if id[y0 as usize * n..y1 as usize * n].iter().all(|&i| i == 0) {
            return acc;
        }
        let h = rows + 2 * pr as usize;
        let (mut d, mut c) = (vec![0f32; n * h], vec![0f32; n * h]); // sum of the distances, number of texels
        let (mut col, mut cnt, mut w) = (vec![0f32; n], vec![0f32; n], vec![0f32; n]);
        for dy in -r..=r {
            for dx in -r..=r {
                let (x0, x1) = (0.max(-dx) as usize, (n as isize - dx).clamp(0, n as isize) as usize);
                d.fill(0.0);
                c.fill(0.0);
                for j in 0..h {
                    let y = y0 - pr + j as isize;
                    if y < 0 || y >= n as isize || y + dy < 0 || y + dy >= n as isize {
                        continue;
                    }
                    let (p, q) = (y as usize * n, ((y + dy) * n as isize + dx) as usize);
                    let same = &mut c[j * n..(j + 1) * n];
                    for x in x0..x1 {
                        same[x] = (id[p + x] != 0 && id[p + x] == id[(q as isize + x as isize) as usize]) as u32 as f32;
                    }
                    let row = &mut d[j * n..(j + 1) * n];
                    for k in 0..ch {
                        let (g, v, fl) = (&guide[k], &var[k], floor[k]);
                        let (ga, va) = (&g[p + x0..p + x1], &v[p + x0..p + x1]);
                        let o = (q as isize + x0 as isize) as usize;
                        let (gb, vb) = (&g[o..o + x1 - x0], &v[o..o + x1 - x0]);
                        let (scale, soft) = (1.0 / (f.k * f.k), f.soft * f.soft);
                        if let Some(s) = slope {
                            let (sx, sy, dx, dy) = (&s[2 * k][p + x0..p + x1], &s[2 * k + 1][p + x0..p + x1], dx as f32, dy as f32);
                            for (i, e) in row[x0..x1].iter_mut().enumerate() {
                                let (a, b) = (va[i], vb[i]);
                                *e += ((sq(ga[i] + sx[i] * dx + sy[i] * dy - gb[i]) - (a + b.min(a))) * scale / (a + b + fl + soft * sq(ga[i]))).min(f.most);
                            }
                            continue;
                        }
                        for (i, e) in row[x0..x1].iter_mut().enumerate() {
                            let (a, b) = (va[i], vb[i]);
                            *e += ((sq(ga[i] - gb[i]) - (a + b.min(a))) * scale / (a + b + fl + soft * sq(ga[i]))).min(f.most);
                        }
                    }
                    for x in x0..x1 {
                        row[x] *= same[x];
                    }
                }
                for y in 0..rows {
                    let oy = y0 + y as isize + dy;
                    if oy < 0 || oy >= n as isize {
                        continue;
                    }
                    col[x0..x1].fill(0.0);
                    cnt[x0..x1].fill(0.0);
                    for k in 0..=2 * pr as usize {
                        let (a, b) = (&d[(y + k) * n..(y + k + 1) * n], &c[(y + k) * n..(y + k + 1) * n]);
                        for x in x0..x1 {
                            col[x] += a[x];
                            cnt[x] += b[x];
                        }
                    }
                    let own = &c[(y + pr as usize) * n..(y + pr as usize + 1) * n];
                    let p = (y0 as usize + y) * n;
                    let q = oy * n as isize + dx;
                    let (mut s, mut m) = (0f32, 0f32);
                    let pr = pr as usize;
                    for x in x0..(x0 + pr).min(x1) {
                        s += col[x];
                        m += cnt[x];
                    }
                    for x in x0..x1 {
                        if x + pr < x1 {
                            s += col[x + pr];
                            m += cnt[x + pr];
                        }
                        if x > x0 + pr {
                            s -= col[x - pr - 1];
                            m -= cnt[x - pr - 1];
                        }
                        w[x] = 0.0;
                        if own[x] > 0.0 {
                            let j = (q + x as isize) as usize;
                            // mean distance over the texels and channels that count; curved charts: only similar normals
                            let e = (s / (m.max(1.0) * ch as f32)).max(0.0).max((normal[p + x] - normal[j]).length_squared() * 16.0);
                            let e = (1.0 - e * 0.125).max(0.0);
                            let e = e * e;
                            let e = e * e;
                            w[x] = e * e;
                        }
                    }
                    let line = &mut acc[y * n * sums..(y + 1) * n * sums];
                    for k in 0..ch {
                        let o = (q + x0 as isize) as usize;
                        let src = &data[k][o..o + x1 - x0];
                        let dst = &mut line[k * n + x0..k * n + x1];
                        for ((a, b), w) in dst.iter_mut().zip(src).zip(&w[x0..x1]) {
                            *a += b * w;
                        }
                    }
                    for (a, w) in line[ch * n + x0..ch * n + x1].iter_mut().zip(&w[x0..x1]) {
                        *a += w;
                    }
                    if f.plane {
                        let (dx, dy) = (dx as f32, dy as f32);
                        for (m, k) in [dx, dy, dx * dx, dx * dy, dy * dy].into_iter().enumerate() {
                            let o = (ch + 1 + m) * n;
                            line[o + x0..o + x1].iter_mut().zip(&w[x0..x1]).for_each(|(a, w)| *a += k * w);
                        }
                        for k in 0..ch {
                            let o = (q + x0 as isize) as usize;
                            let src = &data[k][o..o + x1 - x0];
                            let (ax, ay) = line[(ch + 6 + 2 * k) * n..(ch + 8 + 2 * k) * n].split_at_mut(n);
                            for (((ax, ay), b), w) in ax[x0..x1].iter_mut().zip(&mut ay[x0..x1]).zip(src).zip(&w[x0..x1]) {
                                *ax += b * w * dx;
                                *ay += b * w * dy;
                            }
                        }
                    }
                }
            }
        }
        acc
    });
    let mut px: Vec<Vec<f32>> = data.to_vec();
    let mut slope = if f.plane { vec![vec![0f32; n * n]; 2 * ch] } else { vec![] };
    for (band, acc) in bands.iter().enumerate() {
        for y in 0..acc.len() / (n * sums) {
            let (line, row) = (&acc[y * n * sums..(y + 1) * n * sums], (band * BAND + y) * n);
            for x in 0..n {
                let at = |k: usize| line[k * n + x];
                let w = at(ch);
                if w <= 0.0 {
                    continue;
                }
                if !f.plane {
                    (0..ch).for_each(|k| px[k][row + x] = at(k) / w);
                    continue;
                }
                let [mx, my, xx, xy, yy] = [1, 2, 3, 4, 5].map(|k| at(ch + k) / w);
                // a little less slope than the texels say, so that a narrow line of them does not tilt the plane
                let (xx, xy, yy) = (xx - mx * mx + 1.0, xy - mx * my, yy - my * my + 1.0);
                let det = 1.0 / (xx * yy - xy * xy);
                for k in 0..ch {
                    let v = at(k) / w;
                    let (bx, by) = (at(ch + 6 + 2 * k) / w - mx * v, at(ch + 7 + 2 * k) / w - my * v);
                    let (gx, gy) = ((yy * bx - xy * by) * det, (xx * by - xy * bx) * det);
                    (slope[2 * k][row + x], slope[2 * k + 1][row + x]) = (gx, gy);
                    px[k][row + x] = v - gx * mx - gy * my;
                }
            }
        }
    }
    Fit { px, slope }
}

/// Rings of unknown texels next to the known ones that hold the light of their own side only
const KEPT: usize = 2;
/// Gives every texel of a chart a value: outwards from the known ones, then smoothed. `known` = texel has data.
pub fn fill(px: &mut [Vec<f32>], known: &[bool], id: &[u32], n: usize) {
    const AROUND: [(isize, isize, f32); 8] = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0), (-1, -1, 0.7), (1, -1, 0.7), (-1, 1, 0.7), (1, 1, 0.7)];
    let near = |i: usize| {
        let (x, y) = ((i % n) as isize, (i / n) as isize);
        AROUND.iter().filter_map(move |&(dx, dy, w)| {
            let (qx, qy) = (x + dx, y + dy);
            (qx >= 0 && qy >= 0 && qx < n as isize && qy < n as isize).then(|| ((qy * n as isize + qx) as usize, w))
        })
    };
    // rings around the known texels
    let mut ring = vec![u32::MAX; n * n];
    known.iter().zip(&mut ring).filter(|(k, _)| **k).for_each(|(_, r)| *r = 0);
    let mut front: Vec<usize> = (0..n * n).filter(|&i| ring[i] == 0 && near(i).any(|(j, _)| ring[j] != 0 && id[j] == id[i])).collect();
    let mut order: Vec<Vec<usize>> = vec![];
    let mut k = 0;
    while !front.is_empty() {
        k += 1;
        let mut next = vec![];
        for &i in &front {
            for (j, _) in near(i) {
                if ring[j] == u32::MAX && id[j] == id[i] {
                    ring[j] = k;
                    next.push(j);
                }
            }
        }
        order.push(next.clone());
        front = next;
    }
    for p in px.iter_mut() {
        for (k, list) in order.iter().enumerate() {
            let new = par::map(list.len(), |q| {
                let i = list[q];
                let (mut s, mut w) = (0.0, 0.0);
                for (j, f) in near(i) {
                    if id[j] == id[i] && ring[j] <= k as u32 {
                        s += p[j] * f;
                        w += f;
                    }
                }
                s / w
            });
            list.iter().zip(new).for_each(|(&i, v)| p[i] = v);
        }
        // The fronts meet with a crease: relax. The rings next to the known texels keep their values: pictures are read across that border and the smaller versions of the map
        // take means over it, so the light from the other side of a thin wall or a stair flight would show as a bright seam
        let inner: Vec<usize> = order.iter().skip(KEPT).flatten().copied().collect();
        for _ in 0..if inner.is_empty() { 0 } else { 12 } {
            let new = par::map(inner.len(), |q| {
                let i = inner[q];
                let (mut s, mut w) = (0.0, 0.0);
                for (j, f) in near(i) {
                    if id[j] == id[i] {
                        s += p[j] * f;
                        w += f;
                    }
                }
                s / w
            });
            inner.iter().zip(new).for_each(|(&i, v)| p[i] = v);
        }
    }
}

/// Makes the light equal on both sides of the seams, as the shader reads it: bilinear mean of the stored square roots. Least squares: the two sides of every point
/// of a seam agree, the texels change as little as possible; the correction then fades out over the next rows. `seams`: end points in texels of this map.
pub fn stitch(px: &mut [Vec<f32>], covered: &[bool], id: &[u32], seams: &[Seam], n: usize) {
    let mut index: HashMap<u32, u32> = HashMap::new();
    let mut texels: Vec<u32> = vec![];
    let mut rows: Vec<([u32; 8], [f32; 8])> = vec![];
    for s in seams {
        let m = ((s.a[1] - s.a[0]).length().max((s.b[1] - s.b[0]).length()) * 2.0).ceil().max(1.0) as usize;
        for q in 0..=m {
            let t = q as f32 / m as f32;
            let mut row = ([0u32; 8], [0f32; 8]);
            for (side, e) in [s.a, s.b].iter().enumerate() {
                let p = (e[0].lerp(e[1], t) - 0.5).clamp(Vec2::ZERO, Vec2::splat(n as f32 - 1.001));
                let (x, y) = (p.x as usize, p.y as usize);
                let (fx, fy) = (p.x - x as f32, p.y - y as f32);
                for (j, (dx, dy, w)) in [(0, 0, (1.0 - fx) * (1.0 - fy)), (1, 0, fx * (1.0 - fy)), (0, 1, (1.0 - fx) * fy), (1, 1, fx * fy)].into_iter().enumerate() {
                    let i = ((y + dy) * n + x + dx) as u32;
                    let k = *index.entry(i).or_insert_with(|| {
                        texels.push(i);
                        texels.len() as u32 - 1
                    });
                    row.0[side * 4 + j] = k;
                    row.1[side * 4 + j] = if side == 0 { w } else { -w };
                }
            }
            rows.push(row);
        }
    }
    if rows.is_empty() {
        return;
    }
    // texels that show nothing may move freely
    let keep: Vec<f32> = texels.iter().map(|&i| if covered[i as usize] { 0.15 } else { 0.01 }).collect();
    let mut diag = keep.clone();
    rows.iter().for_each(|(i, w)| (0..8).for_each(|k| diag[i[k] as usize] += w[k] * w[k]));
    let apply = |x: &[f32]| -> Vec<f32> {
        let mut o: Vec<f32> = x.iter().zip(&keep).map(|(x, k)| x * k).collect();
        for (i, w) in &rows {
            let r: f32 = (0..8).map(|k| x[i[k] as usize] * w[k]).sum();
            (0..8).for_each(|k| o[i[k] as usize] += w[k] * r);
        }
        o
    };
    // rows next to the seams, by distance
    let mut ring: HashMap<u32, u32> = texels.iter().map(|&i| (i, 0)).collect();
    let mut order: Vec<Vec<u32>> = vec![texels.clone()];
    let near = |i: u32| [i.wrapping_sub(1), i + 1, i.wrapping_sub(n as u32), i + n as u32].into_iter().filter(move |&j| (j as usize) < n * n && id[j as usize] == id[i as usize]);
    for k in 1..=5u32 {
        let next: Vec<u32> = order[k as usize - 1].iter().flat_map(|&i| near(i)).filter(|j| ring.insert(*j, k).map(|old| ring.insert(*j, old)).is_none()).collect();
        order.push(next);
    }
    let dot = |a: &[f32], b: &[f32]| a.iter().zip(b).map(|(a, b)| (a * b) as f64).sum::<f64>();
    let new = par::map(px.len(), |c| {
        let x0: Vec<f32> = texels.iter().map(|&i| px[c][i as usize].max(0.0).sqrt()).collect();
        // right side: minus the present differences
        let mut r = vec![0f32; x0.len()];
        for (i, w) in &rows {
            let e: f32 = (0..8).map(|k| x0[i[k] as usize] * w[k]).sum();
            (0..8).for_each(|k| r[i[k] as usize] -= w[k] * e);
        }
        let mut d = vec![0f32; x0.len()];
        let mut z: Vec<f32> = r.iter().zip(&diag).map(|(r, d)| r / d).collect();
        let mut p = z.clone();
        let mut rz = dot(&r, &z);
        let stop = rz * 1e-8;
        for _ in 0..200 {
            if rz <= stop || rz <= 0.0 {
                break;
            }
            let q = apply(&p);
            let a = (rz / dot(&p, &q)) as f32;
            d.iter_mut().zip(&p).for_each(|(d, p)| *d += a * p);
            r.iter_mut().zip(&q).for_each(|(r, q)| *r -= a * q);
            z.iter_mut().zip(&r).zip(&diag).for_each(|((z, r), d)| *z = r / d);
            let next = dot(&r, &z);
            let b = (next / rz) as f32;
            p.iter_mut().zip(&z).for_each(|(p, z)| *p = z + b * *p);
            rz = next;
        }
        let mut shift: HashMap<u32, f32> = texels.iter().copied().zip(d).collect();
        for (k, list) in order.iter().enumerate().skip(1) {
            let v: Vec<f32> = list
                .iter()
                .map(|&i| {
                    let (s, w) = near(i).filter(|j| ring.get(j).is_some_and(|r| (*r as usize) < k)).fold((0.0, 0.0), |a, j| (a.0 + shift.get(&j).copied().unwrap_or(0.0), a.1 + 1.0));
                    s / f32::max(w, 1.0) * (1.0 - k as f32 / 6.0) / (1.0 - (k as f32 - 1.0) / 6.0)
                })
                .collect();
            shift.extend(list.iter().copied().zip(v));
        }
        shift
    });
    for (p, shift) in px.iter_mut().zip(new) {
        for (i, d) in shift {
            p[i as usize] = sq((p[i as usize].max(0.0).sqrt() + d).max(0.0));
        }
    }
}

/// Reduction by 2^k: mean over the texels with data, weighted by how much of them is covered
pub fn shrink(px: &[Vec<f32>], weight: &[f32], n: usize, k: u32) -> (Vec<Vec<f32>>, Vec<bool>) {
    let (m, s) = (n >> k, 1usize << k);
    let sum = |f: &dyn Fn(usize) -> f32, i: usize| -> f32 { (0..s * s).map(|q| f(((i / m) * s + q / s) * n + (i % m) * s + q % s)).sum() };
    let w: Vec<f32> = (0..m * m).map(|i| sum(&|j| weight[j], i)).collect();
    (px.iter().map(|p| (0..m * m).map(|i| if w[i] > 0.0 { sum(&|j| p[j] * weight[j], i) / w[i] } else { 0.0 }).collect()).collect(), w.iter().map(|w| *w > 0.0).collect())
}

/// 0 … 1 to 8 bit. A fixed ordered pattern hides the steps in smooth gradients.
pub fn encode(px: &[f32], n: usize, out: &mut [u8], ch: usize, dither: f32) {
    for (i, v) in px.iter().enumerate() {
        let (x, y) = (i % n, i / n);
        // interleaved gradient noise: neighbouring texels differ as much as possible, so bilinear filtering averages it out
        let g = (52.982_918 * ((0.067_110_56 * x as f32 + 0.005_837_15 * y as f32 + 0.1 * ch as f32).fract())).fract() - 0.5;
        out[i * 4 + ch] = (v * 255.0 + 0.5 + g * dither).clamp(0.0, 255.0) as u8;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use rt_core::testscene::Rng;
    /// two charts side by side, a gap between them, a shadow edge inside the left one
    #[test]
    fn filter_keeps_edges_and_charts_apart() {
        let n = 96;
        let id: Vec<u32> = (0..n * n).map(|i| match i % n { 0..=46 => 1, 47..=49 => 0, _ => 2 }).collect();
        let truth = |i: usize| -> f32 { let (x, y) = (i % n, i / n); if x < 47 { if y > 50 { 0.2 } else { 1.0 + 0.004 * x as f32 } } else { 6.0 } };
        let mut r = Rng::new(3);
        let mut noisy = || vec![(0..n * n).map(|i| if id[i] == 0 { 777.0 } else { truth(i) * (1.0 + 0.4 * (r.f() + r.f() + r.f() + r.f() - 2.0)) }).collect::<Vec<f32>>(); 1];
        let m = Halves { size: n, a: noisy(), b: noisy() };
        let o = denoise(&m, &id, &vec![Vec3::Y; n * n], &Filter::default());
        let rms = |f: &dyn Fn(usize) -> f32| { let e: Vec<f32> = (0..n * n).filter(|&i| id[i] != 0).map(|i| sq(f(i) / truth(i) - 1.0)).collect(); (e.iter().sum::<f32>() / e.len() as f32).sqrt() };
        let (before, after) = (rms(&|i| 0.5 * (m.a[0][i] + m.b[0][i])), rms(&|i| o[0][i]));
        assert!(after < 0.25 * before, "{before} -> {after}");
        for x in [5, 20, 44, 46] {
            assert!((o[0][48 * n + x] / truth(48 * n + x) - 1.0).abs() < 0.12 && (o[0][53 * n + x] / 0.2 - 1.0).abs() < 0.12, "edge at {x}: {} {}", o[0][48 * n + x], o[0][53 * n + x]);
            assert!((o[0][20 * n + 50] / 6.0 - 1.0).abs() < 0.1);
        }
    }
    /// A bright point that both halves found, in a channel that is otherwise calm: without the limit no patch that holds it resembles any other, and the noise of all
    /// channels stays in a disc around it. With the limit it goes away like everywhere else, and a shadow line one texel wide stays
    #[test]
    fn hot_samples_keep_no_noise_around_them() {
        let n = 96;
        let id = vec![1; n * n];
        let hot = [(20, 20), (70, 30), (30, 70), (75, 75)];
        let truth = |i: usize| if i % n == 50 { 0.3 } else { 1.0 };
        let mut r = Rng::new(11);
        let mut noisy = |amount: f32| (0..n * n).map(|i| truth(i) * (1.0 + amount * (r.f() + r.f() + r.f() + r.f() - 2.0))).collect::<Vec<f32>>();
        let mut m = Halves { size: n, a: vec![noisy(0.4), noisy(0.1)], b: vec![noisy(0.4), noisy(0.1)] };
        hot.iter().for_each(|&(x, y)| (m.a[1][y * n + x], m.b[1][y * n + x]) = (12.0, 10.0));
        let rough = |f: &Filter| -> (f32, Vec<f32>) {
            let o = denoise(&m, &id, &vec![Vec3::Y; n * n], f).swap_remove(0);
            let one = |x: usize, y: usize| { let i = y * n + x; (o[i] - 0.25 * (o[i - 1] + o[i + 1] + o[i - n] + o[i + n])).abs() };
            let ring: Vec<f32> = hot.iter().flat_map(|&(x, y)| (0..49).map(move |k| (x + k % 7 - 3, y + k / 7 - 3))).map(|(x, y)| one(x, y)).collect();
            (ring.iter().sum::<f32>() / ring.len() as f32, o)
        };
        let ((with, o), (without, _)) = (rough(&Filter::default()), rough(&Filter { most: f32::MAX, ..Filter::default() }));
        assert!(with < 0.03 && without > 3.0 * with, "{with} with the limit, {without} without");
        assert!((10..90).all(|y| o[y * n + 50] < 0.5 && o[y * n + 52] > 0.8));
    }
    /// texels without light among neighbours a little below zero, as the estimate of the lamps gives them: nothing may become infinite, a bright dot goes away
    #[test]
    fn single_dots_are_cut_and_zeros_stay() {
        let n = 32;
        let id = vec![1; n * n];
        let mut a = vec![-1e-4f32; n * n];
        (a[5 * n + 5], a[9 * n + 9], a[12 * n + 3]) = (0.0, 50.0, -3e-5);
        let mut m = Halves { size: n, a: vec![a.clone(), a], b: vec![vec![-1e-4; n * n], vec![0.0; n * n]] };
        let rest = sparse(&mut m, &id, &[0..1, 1..2], 1);
        assert!(m.a.iter().chain(&m.b).flatten().all(|v| v.is_finite() && v.abs() < 1e-3), "{:?}", m.a[0].iter().fold(0f32, |a, b| a.max(b.abs())));
        let mut px = m.a.clone();
        rest.back(&mut px, &id, n);
        let sum = px[1].iter().sum::<f32>();
        assert!(px.iter().flatten().all(|v| v.is_finite() && *v < 1.0) && (15.0..35.0).contains(&sum), "{sum}"); // spread, and not lost
    }
    /// every thirtieth texel of a half holds a hot sample: no spots, and their light comes back where there is light
    #[test]
    fn hot_samples_leave_no_spots() {
        let n = 256;
        let id: Vec<u32> = (0..n * n).map(|i| match i % n { 0..=119 => 1, 120..=127 => 0, _ => 2 }).collect();
        let truth = |i: usize| -> f32 { if (60..80).contains(&(i % n)) { 0.1 } else { 1.0 + 0.3 * ((i / n) as f32 * 0.03).sin() } };
        let mut r = Rng::new(5);
        let mut noisy = || vec![(0..n * n).map(|i| if id[i] == 0 { 777.0 } else { truth(i) * (1.0 + 0.03 * (r.f() + r.f() - 1.0) + if r.f() < 0.033 { 2.0 + 4.0 * r.f() } else { 0.0 }) }).collect::<Vec<f32>>(); 1];
        let mut m = Halves { size: n, a: noisy(), b: noisy() };
        let rest = sparse(&mut m, &id, &[0..1], 2);
        let mut px = clean(m, &id, &vec![Vec3::Y; n * n], &[4, 5, 7], &Filter::default());
        rest.back(&mut px, &id, n);
        let look = |x: std::ops::Range<usize>| {
            let e: Vec<f32> = (0..n * n).filter(|&i| id[i] != 0 && x.contains(&(i % n))).map(|i| px[0][i] / truth(i)).collect();
            let mean = e.iter().sum::<f32>() / e.len() as f32;
            (mean, (e.iter().map(|v| sq(v / mean - 1.0)).sum::<f32>() / e.len() as f32).sqrt())
        };
        let (light, dark) = (look(100..n), look(66..74));
        assert!((light.0 / 1.132 - 1.0).abs() < 0.03 && light.1 < 0.03 && (dark.0 / 1.18 - 1.0).abs() < 0.12, "{light:?} {dark:?}");
    }
    /// a wall with a soft gradient and a narrow shadow: several resolutions leave less noise and keep the shadow
    #[test]
    fn several_resolutions_are_calmer() {
        let n = 256;
        let id: Vec<u32> = (0..n * n).map(|i| match i % n { 0..=115 => 1, 116..=119 => 0, _ => 2 }).collect();
        let truth = |i: usize| -> f32 { let (x, y) = (i % n, i / n); if x > 60 && x < 65 { 0.25 } else { 1.0 + 0.4 * ((y as f32) * 0.02).sin() } };
        let mut r = Rng::new(9);
        let mut noisy = || vec![(0..n * n).map(|i| if id[i] == 0 { 777.0 } else { truth(i) * (0.4 - 1.2 * r.f().max(1e-6).ln() * 0.5) }).collect::<Vec<f32>>(); 1];
        let mut m = Halves { size: n, a: noisy(), b: noisy() };
        let up = vec![Vec3::Y; n * n];
        let old = denoise(&m, &id, &up, &Filter::default());
        let rest = sparse(&mut m, &id, &[0..1], 2);
        let mut new = clean(m, &id, &up, &[4, 5, 7], &Filter::default());
        rest.back(&mut new, &id, n);
        // the light over a field of 8 x 8 texels, away from the shadow: what one sees as clouds
        let clouds = |p: &[f32]| { let e: Vec<f32> = (0..32 * 32).filter(|q| !(6..=9).contains(&(q % 32)) && q % 32 != 14).map(|q| { let (mut a, mut b) = (0.0, 0.0); (0..64).for_each(|j| { let i = (q / 32 * 8 + j / 8) * n + q % 32 * 8 + j % 8; (a, b) = (a + p[i], b + truth(i)); }); sq(a / b - 1.0) }).collect(); (e.iter().sum::<f32>() / e.len() as f32).sqrt() };
        assert!(clouds(&new[0]) < 0.85 * clouds(&old[0]), "{} -> {}", clouds(&old[0]), clouds(&new[0]));
        let mean = |p: &[f32], x: usize| (0..n).map(|y| p[y * n + x]).sum::<f32>() / n as f32;
        assert!(mean(&new[0], 62) < 0.45 && mean(&new[0], 57) > 0.85, "{} {}", mean(&new[0], 62), mean(&new[0], 57));
    }
    #[test]
    fn single_bright_texels_go() {
        let n = 32;
        let id = vec![1u32; n * n];
        let mut m = Halves { size: n, a: vec![vec![1.0; n * n]], b: vec![vec![1.0; n * n]] };
        for (i, v) in [(300, 9.0), (301, 8.0)] {
            (m.a[0][i], m.b[0][i]) = (v, v); // a real small light shows in both halves
        }
        m.a[0][500] = 40.0;
        sparse(&mut m, &id, &[0..1], 1);
        assert!((m.a[0][500] - 1.0).abs() < 1e-5 && m.a[0][300] == 9.0 && m.a[0][10] == 1.0);
        assert!(spots(&mut m, &id, 0..1) == 2 && (m.a[0][300] - 1.0).abs() < 1e-5 && (m.b[0][301] - 1.0).abs() < 1e-5);
    }
    #[test]
    fn filling_stays_inside_the_chart() {
        let n = 32;
        let id: Vec<u32> = (0..n * n).map(|i| if i % n < 16 { 1 } else { 2 }).collect();
        let known: Vec<bool> = (0..n * n).map(|i| matches!(i % n, 3 | 28)).collect();
        let mut p = vec![(0..n * n).map(|i| match i % n { 3 => 2.0, 28 => 7.0, _ => 99.0 }).collect::<Vec<f32>>()];
        fill(&mut p, &known, &id, n);
        assert!((0..n * n).all(|i| (p[0][i] - if i % n < 16 { 2.0 } else { 7.0 }).abs() < 1e-4));
    }
    /// a floor in two rooms with a wall on it, 2 to 5 texels wide: a dark room must not get a bright edge from the other one, neither in the map nor in its smaller versions
    #[test]
    fn light_stays_on_its_side_of_a_wall() {
        let n = 32;
        for wide in 2..=5 {
            let (from, to) = (14, 14 + wide);
            let known: Vec<bool> = (0..n * n).map(|i| !(from..to).contains(&(i % n))).collect();
            let mut p = vec![(0..n * n).map(|i| if i % n < from { 1.0 } else { 5.0 }).collect::<Vec<f32>>()];
            fill(&mut p, &known, &vec![1; n * n], n);
            let row = &p[0][n * 16..n * 17];
            assert!((row[from] - 1.0).abs() < 1e-4 && (row[to - 1] - 5.0).abs() < 1e-4, "{wide}: {:?}", &row[from - 1..=to]);
        }
    }
    /// two charts whose light differs by a step along their common edge, one of them turned by 90 degrees and at another scale
    #[test]
    fn seams_disappear() {
        let n = 64;
        let id: Vec<u32> = (0..n * n).map(|i| match (i % n, i / n) { (4..=27, 4..=59) => 1, (34..=59, 4..=30) => 2, _ => 0 }).collect();
        let mut p = vec![(0..n * n).map(|i| match id[i] { 1 => 1.0 + 0.01 * (i / n) as f32, 2 => 1.5, _ => 0.0 }).collect::<Vec<f32>>()];
        // right edge of chart 1 = lower edge of chart 2
        let s = Seam { charts: [0, 1], a: [vec2(26.0, 6.0), vec2(26.0, 58.0)], b: [vec2(36.0, 6.0), vec2(58.0, 6.0)] };
        let covered: Vec<bool> = (0..n * n).map(|i| id[i] != 0 && !(id[i] == 1 && i % n > 25) && !(id[i] == 2 && i / n < 6)).collect();
        let read = |p: &[f32], q: Vec2| { let q = q - 0.5; let (x, y) = (q.x as usize, q.y as usize); let f = q - vec2(x as f32, y as f32); let v = |i: usize, j: usize| p[j * n + i].sqrt(); let (a, b) = (v(x, y) * (1.0 - f.x) + v(x + 1, y) * f.x, v(x, y + 1) * (1.0 - f.x) + v(x + 1, y + 1) * f.x); sq(a * (1.0 - f.y) + b * f.y) };
        let gap = |p: &[f32]| (0..=100).map(|i| { let t = i as f32 / 100.0; (read(p, s.a[0].lerp(s.a[1], t)) - read(p, s.b[0].lerp(s.b[1], t))).abs() }).fold(0.0, f32::max);
        let before = p[0].clone();
        assert!(gap(&p[0]) > 0.4);
        stitch(&mut p, &covered, &id, &[s], n);
        assert!(gap(&p[0]) < 0.02, "{}", gap(&p[0]));
        // far away nothing changes, near the seam the step is spread
        assert!((p[0][30 * n + 10] - before[30 * n + 10]).abs() < 1e-6 && (p[0][25 * n + 45] - before[25 * n + 45]).abs() < 1e-6);
        assert!((0..n * n).filter(|&i| covered[i] && i % n < 28).all(|i| i % n == 4 || (p[0][i] - p[0][i - 1]).abs() < 0.09));
    }
    #[test]
    fn eight_bits_return_the_value() {
        let n = 64;
        for v in [0.0707f32, 0.5, 1.0] {
            let mut o = vec![0u8; n * n * 4];
            encode(&vec![v; n * n], n, &mut o, 1, 1.0);
            let mean = (0..n * n).map(|i| o[i * 4 + 1] as f32 / 255.0).sum::<f32>() / (n * n) as f32;
            assert!((mean / v - 1.0).abs() < 0.01, "{v} -> {mean}");
        }
    }
}
