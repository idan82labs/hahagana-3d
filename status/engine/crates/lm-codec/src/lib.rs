//! Compact files for light maps.
//!
//! A light map is an atlas of many small pieces ("charts") that have nothing to do with each other, with 16 channels that have a lot to do with each other. General
//! picture formats see neither: they spend most of their bits on the borders of the charts and store every channel as if it were alone. Here
//!  1. the mean of every chart is taken out,
//!  2. the channels are turned into uncorrelated ones (Karhunen-Loève transform of the fine detail, weighted with what a channel contributes to the picture),
//!  3. wavelets are applied that never cross the border of a chart (`wave`),
//!  4. the rounded coefficients go through an adaptive arithmetic coder (`range`) that knows the neighbours, the coarser band and the channels before.
//!
//! The file comes in parts: part 0 is the map at `base` pixels, every further part doubles the resolution. A small map for the first picture and the full one share
//! their bytes. All charts must consist of whole texels of the base size ("blocks"), and all texels of a block must hold sensible values.
//! The decoder rounds to 8 bit with a triangular dither, so that magnified maps show no steps.

pub mod range;
pub mod volume;
pub mod wave;
#[cfg(any(feature = "strips", test))]
pub mod strips;
#[cfg(target_arch = "wasm32")]
mod web;

use range::{Coder, Prob, Reader, Writer};

const MAGIC: u32 = 0x3143_4d4c; // "LMC1"
const TILE: usize = 8;
/// step of the chart means: errors there show as edges between charts of the same wall
const MEAN: f32 = 0.1;

#[derive(Clone, Default)]
pub struct Map {
    /// width = height, power of two
    pub size: usize,
    /// chart of every block (`base` x `base`), 0 = unused
    pub charts: Vec<u16>,
    pub base: usize,
    /// values 0 … 1, one plane per channel
    pub planes: Vec<Vec<f32>>,
}

pub struct Settings<'a> {
    /// width of a quantization step for a channel of weight 1
    pub step: f32,
    /// how much an error of each channel matters
    pub weight: &'a [f32],
}

struct Model {
    tile: [Prob; 9],
    zero: [[Prob; 6]; 7],
    more: [[Prob; 12]; 5],
}
impl Model {
    fn new() -> Model {
        Model { tile: [Prob::NEW; 9], zero: [[Prob::NEW; 6]; 7], more: [[Prob::NEW; 12]; 5] }
    }
}
const NEAR: [u8; 24] = [0, 1, 1, 2, 2, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 5, 5, 6, 6, 6, 6, 6, 6];
const FAR: [u8; 16] = [0, 1, 1, 2, 2, 3, 3, 3, 4, 4, 4, 4, 4, 4, 4, 5];

/// One band of one channel. `q` is read by the writer and filled by the reader; `act` keeps how much the channels before had here
#[allow(clippy::too_many_arguments)]
fn band<C: Coder>(c: &mut C, m: &mut Model, id: &[u16], n: usize, q: &mut [i16], parent: Option<&[i16]>, act: &mut [u8], lines: &mut Vec<u16>) {
    let t = n.div_ceil(TILE);
    let mut live = vec![0u8; t * t];
    for i in 0..t * t {
        let (tx, ty) = (i % t, i / t);
        let (mut used, mut any, mut before) = (false, false, 0u32);
        for y in ty * TILE..((ty + 1) * TILE).min(n) {
            let r = y * n + tx * TILE..y * n + ((tx + 1) * TILE).min(n);
            used |= id[r.clone()].iter().any(|&i| i != 0);
            any |= q[r.clone()].iter().any(|&q| q != 0);
            before += act[r].iter().map(|&a| a as u32).sum::<u32>();
        }
        if used {
            let near = if tx > 0 { live[i - 1] } else { 0 } + if ty > 0 { live[i - t] } else { 0 };
            let k = near as usize * 3 + if before == 0 { 0 } else if before < 24 { 1 } else { 2 };
            live[i] = c.bit(&mut m.tile[k], any as u32) as u8;
        }
    }
    lines.clear();
    lines.resize(2 * (n + 2), 0);
    let (mut up, mut now) = lines.split_at_mut(n + 2);
    for y in 0..n {
        now.fill(0);
        for tx in 0..t {
            if live[y / TILE * t + tx] == 0 {
                continue;
            }
            for x in tx * TILE..((tx + 1) * TILE).min(n) {
                let i = y * n + x;
                if id[i] == 0 {
                    continue;
                }
                let near = 2 * (now[x] as u32 + up[x + 1] as u32) + up[x] as u32 + up[x + 2] as u32;
                let far = act[i] as u32 + parent.map_or(0, |p| 3 * p[y / 2 * (n / 2) + x / 2].unsigned_abs() as u32);
                let k = NEAR[near.min(23) as usize] as usize;
                let mut v = q[i] as i32;
                if c.bit(&mut m.zero[k][FAR[far.min(15) as usize] as usize], (v != 0) as u32) == 0 {
                    v = 0;
                } else {
                    let a = 1 + c.number(&mut m.more[if near < 24 { k / 2 } else { 4 }], v.unsigned_abs().wrapping_sub(1)) as i32;
                    v = if c.raw((v < 0) as u32) == 1 { -a } else { a };
                }
                q[i] = v as i16;
                let a = v.unsigned_abs();
                now[x + 1] = a.min(4000) as u16;
                act[i] = (act[i] >> 1) + a.min(60) as u8 * 2;
            }
        }
        std::mem::swap(&mut up, &mut now);
    }
}

/// Charts of the four quarters of one level: low x low, then the detail bands
struct Level {
    n: usize,
    id: Vec<u16>,
    parts: [Vec<u16>; 4],
}
fn levels(charts: &[u16], base: usize, size: usize) -> Vec<Level> {
    let f = size / base;
    let mut id: Vec<u16> = if f == 1 { charts.to_vec() } else { (0..size * size).map(|i| charts[i / size / f * base + i % size / f]).collect() };
    let (mut n, mut out) = (size, vec![]);
    while n > 32 {
        let parts = [(0, 0), (1, 0), (0, 1), (1, 1)].map(|(x, y)| wave::pick(&id, n, x, y));
        let next = parts[0].clone();
        out.push(Level { n, id, parts });
        (id, n) = (next, n / 2);
    }
    out
}

/// Position in the file and models of one part
struct Part<C> {
    coder: C,
    low: Model,
    detail: [Model; 2],
}
impl<C: Coder> Part<C> {
    fn new(coder: C) -> Part<C> {
        Part { coder, low: Model::new(), detail: [Model::new(), Model::new()] }
    }
}
/// Memory of what the channels before had: for the lowest band and for the three detail bands of every level
struct Activity(Vec<[Vec<u8>; 4]>);

/// All bands of one channel, from coarse to fine
fn channel<C: Coder>(parts: &mut [Part<C>], base: usize, lv: &[Level], q: &mut [[Vec<i16>; 4]], act: &mut Activity, lines: &mut Vec<u16>) {
    let last = lv.len() - 1;
    let p = &mut parts[0];
    band(&mut p.coder, &mut p.low, &lv[last].parts[0], lv[last].n / 2, &mut q[last][0], None, &mut act.0[last][0], lines);
    for l in (0..lv.len()).rev() {
        let i = (lv[l].n / base).max(1).trailing_zeros() as usize;
        if i >= parts.len() {
            break;
        }
        let p = &mut parts[i];
        for b in 1..4 {
            let (fine, coarse) = q.split_at_mut(l + 1);
            band(&mut p.coder, &mut p.detail[b / 3], &lv[l].parts[b], lv[l].n / 2, &mut fine[l][b], coarse.first().map(|c| &c[b][..]), &mut act.0[l][b], lines);
        }
    }
}

/// The charts: like the left neighbour, like the upper one, or a new one
fn chart_map<C: Coder>(c: &mut C, id: &mut [u16], n: usize) {
    let mut p = [[Prob::NEW; 16]; 2];
    let mut fresh = [Prob::NEW; 4];
    let mut top = 0u16;
    for i in 0..n * n {
        let (x, y) = (i % n, i / n);
        let l = if x > 0 { id[i - 1] } else { 0 };
        let u = if y > 0 { id[i - n] } else { 0 };
        let ul = if x > 0 && y > 0 { id[i - n - 1] } else { 0 };
        let ur = if x + 1 < n && y > 0 { id[i - n + 1] } else { 0 };
        let k = (l == ul) as usize | ((u == ul) as usize) << 1 | ((u == ur) as usize) << 2 | ((l == u) as usize) << 3;
        if c.bit(&mut p[0][k], (id[i] != l) as u32) == 0 {
            id[i] = l;
        } else if l != u && c.bit(&mut p[1][k], (id[i] != u) as u32) == 0 {
            id[i] = u;
        } else {
            // 0 = unused, 1 = the next number, otherwise how far back
            let v = if id[i] == 0 { 0 } else { (top + 2).wrapping_sub(id[i]) as u32 };
            let v = c.number(&mut fresh, v) as u16;
            id[i] = if v == 0 { 0 } else { (top + 2).wrapping_sub(v) };
            top = top.max(id[i]);
        }
    }
}

/// Step of the bands of level `i` (0 = finest) of a map with `n` pixels. Errors in coarse bands show as blotches: they get finer steps (they cost little)
fn band_step(i: usize, n: usize) -> f32 {
    [1.0, 0.8, 0.6, 0.5, 0.42, 0.36, 0.32, 0.3][(i + (2048 / n).trailing_zeros() as usize).min(7)]
}

/// Sorted eigenvectors (rows) of a symmetric matrix, Jacobi rotations
fn eigen(m: &[f64], n: usize) -> Vec<Vec<f64>> {
    let mut a = m.to_vec();
    let mut v: Vec<f64> = (0..n * n).map(|i| (i % n == i / n) as u32 as f64).collect();
    for _ in 0..60 {
        let off: f64 = (0..n * n).filter(|i| i % n != i / n).map(|i| a[i] * a[i]).sum();
        if off < 1e-24 {
            break;
        }
        for p in 0..n {
            for q in p + 1..n {
                if a[p * n + q].abs() < 1e-300 {
                    continue;
                }
                let th = (a[q * n + q] - a[p * n + p]) / (2.0 * a[p * n + q]);
                let t = th.signum() / (th.abs() + (th * th + 1.0).sqrt());
                let (c, s) = (1.0 / (t * t + 1.0).sqrt(), t / (t * t + 1.0).sqrt());
                for k in 0..n {
                    let (x, y) = (a[k * n + p], a[k * n + q]);
                    (a[k * n + p], a[k * n + q]) = (c * x - s * y, s * x + c * y);
                }
                for k in 0..n {
                    let (x, y) = (a[p * n + k], a[q * n + k]);
                    (a[p * n + k], a[q * n + k]) = (c * x - s * y, s * x + c * y);
                    let (x, y) = (v[p * n + k], v[q * n + k]);
                    (v[p * n + k], v[q * n + k]) = (c * x - s * y, s * x + c * y);
                }
            }
        }
    }
    let mut order: Vec<usize> = (0..n).collect();
    order.sort_by(|x, y| a[y * n + y].total_cmp(&a[x * n + x]));
    order.into_iter().map(|i| v[i * n..(i + 1) * n].to_vec()).collect()
}

struct Head {
    size: usize,
    base: usize,
    charts: usize,
    /// kept channels
    kept: usize,
    channels: usize,
    step: f32,
    /// channels x kept
    matrix: Vec<f32>,
}
impl Head {
    fn write(&self) -> Vec<u8> {
        let mut b = vec![];
        [MAGIC, self.size as u32, self.base as u32, self.charts as u32, self.kept as u32, self.channels as u32].iter().for_each(|v| b.extend(v.to_le_bytes()));
        b.extend(self.step.to_le_bytes());
        self.matrix.iter().for_each(|v| b.extend(v.to_le_bytes()));
        b
    }
    fn read(b: &[u8]) -> Option<(Head, &[u8])> {
        let u = |i: usize| b.get(i * 4..i * 4 + 4).map(|v| u32::from_le_bytes(v.try_into().unwrap()));
        let v: [u32; 6] = [u(0)?, u(1)?, u(2)?, u(3)?, u(4)?, u(5)?];
        let (size, base, kept, channels) = (v[1] as usize, v[2] as usize, v[4] as usize, v[5] as usize);
        if v[0] != MAGIC || !size.is_power_of_two() || !base.is_power_of_two() || base < 64 || size < base || size > 8192 || kept > channels || channels > 64 || v[3] > 65535 {
            return None;
        }
        let end = 28 + 4 * kept * channels;
        let matrix = b.get(28..end)?.chunks_exact(4).map(|v| f32::from_le_bytes(v.try_into().unwrap())).collect();
        Some((Head { size, base, charts: v[3] as usize, kept, channels, step: f32::from_bits(u(6)?), matrix }, &b[end..]))
    }
}

fn quantize(v: f32, step: f32) -> i16 {
    let a = (v.abs() / step + 0.36).floor().min(32000.0) as i16;
    if v < 0.0 { -a } else { a }
}
fn restore(q: i16, step: f32) -> f32 {
    let a = q.unsigned_abs() as f32;
    if q == 0 { 0.0 } else { (a - 0.06 / a) * step * (q as f32).signum() }
}

/// Parts of the file: the map at `base` pixels, then every doubling
pub fn encode(map: &Map, s: &Settings) -> Vec<Vec<u8>> {
    let (n, nc, base) = (map.size, map.planes.len(), map.base);
    let mut ids = map.charts.clone();
    let count = renumber(&mut ids);
    let lv = levels(&ids, base, n);
    let texel = &lv[0].id;
    // mean of every chart
    let mut size = vec![0f64; count + 1];
    texel.iter().for_each(|&i| size[i as usize] += 1.0);
    let mut mean = vec![vec![0f32; count + 1]; nc];
    let mut d: Vec<Vec<f32>> = map.planes.iter().zip(s.weight).map(|(p, w)| (0..n * n).map(|i| if texel[i] == 0 { 0.0 } else { p[i] * w }).collect()).collect();
    for c in 0..nc {
        let mut m = vec![0f64; count + 1];
        d[c].iter().zip(texel).for_each(|(v, &i)| m[i as usize] += *v as f64);
        (1..=count).for_each(|i| mean[c][i] = (m[i] / size[i].max(1.0)) as f32);
        d[c].iter_mut().zip(texel).for_each(|(v, &i)| *v -= mean[c][i as usize]);
    }
    // uncorrelated channels: from the detail of the three finest levels
    let mut detail: Vec<Vec<f32>> = d.clone();
    let mut cov = vec![0f64; nc * nc];
    for l in lv.iter().take(3) {
        detail.iter_mut().for_each(|p| wave::forward(p, &l.id, l.n));
        for a in 0..nc {
            for b in a..nc {
                let e: f64 = (0..l.n * l.n).filter(|i| i % l.n % 2 + i / l.n % 2 > 0).map(|i| (detail[a][i] * detail[b][i]) as f64).sum();
                cov[a * nc + b] += e;
                cov[b * nc + a] = cov[a * nc + b];
            }
        }
        detail = detail.iter().map(|p| wave::pick(p, l.n, 0, 0)).collect();
    }
    drop(detail);
    let axes = eigen(&cov, nc);
    let turned: Vec<Vec<f32>> = axes.iter().map(|a| (0..n * n).map(|i| (0..nc).map(|c| a[c] as f32 * d[c][i]).sum()).collect()).collect();
    drop(d);
    // bands
    let mut q: Vec<Vec<[Vec<i16>; 4]>> = turned.into_iter().map(|mut p| {
        lv.iter().enumerate().map(|(i, l)| {
            wave::forward(&mut p, &l.id, l.n);
            let step = s.step * band_step(i, n);
            let b = [(0, 0), (1, 0), (0, 1), (1, 1)].map(|(x, y)| wave::pick(&p, l.n, x, y));
            let r = [0, 1, 2, 3].map(|k| if k > 0 || i + 1 == lv.len() { b[k].iter().map(|v| quantize(*v, step)).collect() } else { vec![] });
            p = b.into_iter().next().unwrap();
            r
        }).collect()
    }).collect();
    let mean_step = s.step * MEAN;
    let means: Vec<Vec<i32>> = axes.iter().map(|a| (0..=count).map(|i| ((0..nc).map(|c| a[c] as f32 * mean[c][i]).sum::<f32>() / mean_step).round() as i32).collect()).collect();
    let kept = (0..nc).rev().find(|&k| means[k].iter().any(|v| *v != 0) || q[k].iter().flatten().flatten().any(|v| *v != 0)).map_or(0, |k| k + 1);
    let matrix = (0..nc * kept).map(|i| axes[i % kept][i / kept] as f32 / s.weight[i / kept]).collect();
    let head = Head { size: n, base, charts: count, kept, channels: nc, step: s.step, matrix };
    // write
    let mut parts: Vec<Part<Writer>> = (0..=(n / base).trailing_zeros()).map(|_| Part::new(Writer::default())).collect();
    chart_map(&mut parts[0].coder, &mut ids, base);
    let mut act = Activity(lv.iter().map(|l| [0; 4].map(|_: u8| vec![0u8; l.n * l.n / 4])).collect());
    let mut lines = vec![];
    for k in 0..kept {
        let mut m = means[k].clone();
        chart_means(&mut parts[0].coder, &mut m);
        channel(&mut parts, base, &lv, &mut q[k], &mut act, &mut lines);
    }
    let mut out: Vec<Vec<u8>> = parts.into_iter().map(|p| p.coder.finish()).collect();
    out[0].splice(0..0, head.write());
    out
}
fn chart_means<C: Coder>(c: &mut C, m: &mut [i32]) {
    let mut p = [[Prob::NEW; 24]; 3];
    let (mut last, mut size) = (0, 0u32);
    for v in m.iter_mut().skip(1) {
        let d = c.signed(&mut p[if size < 3 { 0 } else if size < 12 { 1 } else { 2 }], v.wrapping_sub(last));
        size = (size + d.unsigned_abs()) / 2;
        last = last.wrapping_add(d);
        *v = last;
    }
}
/// Numbers in the order of appearance
fn renumber(id: &mut [u16]) -> usize {
    let mut new = std::collections::HashMap::from([(0u16, 0u16)]);
    for v in id {
        let k = new.len() as u16;
        *v = *new.entry(*v).or_insert(k);
    }
    new.len() - 1
}

/// What the file holds, at the resolution of the last part that is given: planes of turned channels, not yet mixed
pub struct Decoded {
    pub size: usize,
    pub channels: usize,
    head: Head,
    /// chart of every texel
    id: Vec<u16>,
    means: Vec<Vec<i32>>,
    /// fixed point, unit `UNIT` steps
    planes: Vec<Vec<i16>>,
}
const UNIT: f32 = 1.0 / 32.0;
/// start of the random numbers of the dither
const SEED: u32 = 0x9e37_79b9;

pub fn decode(parts: &[&[u8]]) -> Option<Decoded> {
    decode_some(parts, |plane, _| plane)
}
/// Keeps only what `cut` leaves of every plane; it gets the plane and its width
fn decode_some(parts: &[&[u8]], cut: impl Fn(&[f32], usize) -> &[f32]) -> Option<Decoded> {
    let (head, first) = Head::read(parts.first()?)?;
    let doublings = (parts.len() - 1).min((head.size / head.base).trailing_zeros() as usize);
    let n = head.base << doublings;
    let mut coders: Vec<Part<Reader>> = (0..=doublings).map(|i| Part::new(Reader::new(if i == 0 { first } else { parts[i] }))).collect();
    let mut charts = vec![0u16; head.base * head.base];
    chart_map(&mut coders[0].coder, &mut charts, head.base);
    if charts.iter().any(|&i| i as usize > head.charts) {
        return None;
    }
    let mut lv = levels(&charts, head.base, n);
    let mut act = Activity(lv.iter().map(|l| [0; 4].map(|_: u8| vec![0u8; l.n * l.n / 4])).collect());
    let (mut means, mut planes, mut lines) = (vec![], vec![], vec![]);
    let mut q: Vec<[Vec<i16>; 4]> = lv.iter().enumerate().map(|(i, l)| [0, 1, 2, 3].map(|k| vec![0i16; if k > 0 || i + 1 == lv.len() { l.n * l.n / 4 } else { 0 }])).collect();
    for _ in 0..head.kept {
        let mut m = vec![0i32; head.charts + 1];
        chart_means(&mut coders[0].coder, &mut m);
        means.push(m);
        q.iter_mut().flatten().for_each(|b| b.fill(0));
        channel(&mut coders, head.base, &lv, &mut q, &mut act, &mut lines);
        // coarse to fine; a missing part halves the values: every level multiplies them with 2
        let mut low: Vec<f32> = vec![];
        for (i, l) in lv.iter().enumerate().rev() {
            let step = band_step(i, n);
            let mut p = vec![0f32; l.n * l.n];
            if i + 1 == lv.len() {
                low = q[i][0].iter().map(|v| restore(*v, step)).collect();
            }
            wave::put(&mut p, l.n, 0, 0, &low);
            for (k, (x, y)) in [(1, 0), (0, 1), (1, 1)].into_iter().enumerate() {
                let b: Vec<f32> = q[i][k + 1].iter().map(|v| restore(*v, step)).collect();
                wave::put(&mut p, l.n, x, y, &b);
            }
            wave::inverse(&mut p, &l.id, l.n);
            low = p;
        }
        if head.size > n {
            // samples of the coarse band lie on every second texel, not between two of them
            wave::shift(&mut low, &lv[0].id, n, 0.5 - 0.5 * n as f32 / head.size as f32);
        }
        let f = 1.0 / UNIT / (head.size / n) as f32;
        planes.push(cut(&low, n).iter().map(|v| (v * f).round().clamp(-32767.0, 32767.0) as i16).collect());
    }
    let id = std::mem::take(&mut lv[0].id);
    Some(Decoded { size: n, channels: head.channels, head, id, means, planes })
}

impl Decoded {
    /// Calls `f(channel, texel, value)` for all used texels
    pub fn values(&self, mut f: impl FnMut(usize, usize, f32)) {
        let k = self.head.kept;
        let mut v = [0f32; 64];
        for i in 0..self.size * self.size {
            if self.id[i] == 0 {
                continue;
            }
            for (j, p) in self.planes.iter().enumerate() {
                v[j] = (p[i] as f32 * UNIT + self.means[j][self.id[i] as usize] as f32 * MEAN) * self.head.step;
            }
            for (c, row) in self.head.matrix.chunks_exact(k.max(1)).enumerate() {
                f(c, i, row.iter().zip(&v).map(|(a, b)| a * b).sum());
            }
        }
    }
    pub fn planes(&self) -> Vec<Vec<f32>> {
        let mut out = vec![vec![0f32; self.size * self.size]; self.channels];
        self.values(|c, i, v| out[c][i] = v);
        out
    }
    /// RGBA images one after the other, dithered to 8 bit
    pub fn rgba(&self) -> Vec<u8> {
        let n = self.size * self.size;
        let mut out = vec![0u8; n * self.channels];
        let mut r = SEED;
        self.values(|c, i, v| {
            r ^= r << 13;
            r ^= r >> 17;
            r ^= r << 5;
            let t = ((r & 0xffff) as f32 + (r >> 16) as f32) / 65536.0 - 1.0;
            out[(c / 4 * n + i) * 4 + c % 4] = (v * 255.0 + 0.5 + 0.5 * t).clamp(0.0, 255.0) as u8;
        });
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    /// Rooms with smooth light, two sources in 8 channels, some noise
    fn sample(size: usize) -> Map {
        let base = 128;
        let charts: Vec<u16> = (0..base * base).map(|i| { let (x, y) = (i % base, i / base); if x % 21 == 20 || y % 13 == 12 { 0 } else { (1 + x / 21 + 7 * (y / 13)) as u16 } }).collect();
        let f = size / base;
        let mut r = 1u32;
        let planes = (0..8).map(|c| (0..size * size).map(|i| {
            r = r.wrapping_mul(1664525).wrapping_add(1013904223);
            let id = charts[i / size / f * base + i % size / f] as f32;
            let (x, y) = ((i % size) as f32 / size as f32 * 6.0, (i / size) as f32 / size as f32 * 9.0);
            let (a, b) = ((x.fract() * 2.0).exp() / 9.0, 0.5 + 0.4 * (y + id).sin());
            let w = c as f32 / 7.0;
            0.1 + 0.8 * (a * w + b * (1.0 - w)) + ((r >> 16) as f32 / 65536.0 - 0.5) * 0.004
        }).collect()).collect();
        Map { size, charts, base, planes }
    }
    fn rms(a: &[Vec<f32>], b: &[Vec<f32>], used: impl Fn(usize) -> bool) -> f32 {
        let (mut e, mut n) = (0f64, 0f64);
        for (a, b) in a.iter().zip(b) {
            (0..a.len()).filter(|&i| used(i)).for_each(|i| { e += ((a[i] - b[i]) as f64).powi(2); n += 1.0; });
        }
        (e / n).sqrt() as f32
    }
    #[test]
    fn small_files_and_small_errors() {
        let m = sample(512);
        let w = vec![1.0; 8];
        let f = 4;
        let used = |i: usize| m.charts[i / 512 / f * 128 + i % 512 / f] != 0;
        let mut last = usize::MAX;
        for (step, error, bits) in [(0.004, 0.0009, 1.1), (0.016, 0.003, 0.2), (0.05, 0.009, 0.06)] {
            let parts = encode(&m, &Settings { step, weight: &w });
            assert_eq!(parts.len(), 3);
            let bytes: usize = parts.iter().map(|p| p.len()).sum();
            let d = decode(&parts.iter().map(|p| &p[..]).collect::<Vec<_>>()).unwrap();
            assert_eq!((d.size, d.channels), (512, 8));
            let e = rms(&m.planes, &d.planes(), used);
            let rate = bytes as f32 * 8.0 / (512.0 * 512.0 * 8.0);
            println!("step {step}: {bytes} bytes, {rate:.3} bits per value, error {e:.5}");
            assert!(e < error && rate < bits && bytes < last);
            last = bytes;
        }
    }
    #[test]
    fn the_first_parts_are_the_smaller_maps() {
        let m = sample(512);
        let w = vec![1.0; 8];
        let parts = encode(&m, &Settings { step: 0.01, weight: &w });
        for k in 1..3 {
            let d = decode(&parts[..k].iter().map(|p| &p[..]).collect::<Vec<_>>()).unwrap();
            let (n, f) = (d.size, 512 / d.size);
            assert_eq!(n, 64 << k);
            let want: Vec<Vec<f32>> = m.planes.iter().map(|p| (0..n * n).map(|i| (0..f * f).map(|q| p[(i / n * f + q / f) * 512 + i % n * f + q % f]).sum::<f32>() / (f * f) as f32).collect()).collect();
            let e = rms(&want, &d.planes(), |i| m.charts[i / n * 128 / n * 128 + i % n * 128 / n] != 0);
            println!("{n}: {e}");
            assert!(e < 0.012);
        }
    }
    #[test]
    fn dithered_bytes_have_the_right_mean() {
        let mut m = sample(128);
        m.planes.iter_mut().enumerate().for_each(|(c, p)| p.fill(0.1 + 0.1003 * c as f32));
        let parts = encode(&m, &Settings { step: 0.01, weight: &[1.0; 8] });
        let d = decode(&[&parts[0]]).unwrap();
        let b = d.rgba();
        assert_eq!(b.len(), 128 * 128 * 8);
        for c in 0..8 {
            let v: Vec<f64> = (0..128 * 128).filter(|&i| m.charts[i] != 0).map(|i| b[(c / 4 * 128 * 128 + i) * 4 + c % 4] as f64 / 255.0).collect();
            let e = v.iter().sum::<f64>() / v.len() as f64;
            assert!((e - 0.1 - 0.1003 * c as f64).abs() < 0.0012, "{c}: {e}");
        }
    }
    #[test]
    fn strips_are_the_same_bytes() {
        let m = sample(512);
        let parts = encode(&m, &Settings { step: 0.01, weight: &[1.0; 8] });
        for (k, passes, rows) in [(1, 1, 128), (2, 2, 32), (3, 1, 100), (3, 2, 128), (3, 4, 7)] {
            let list: Vec<&[u8]> = parts[..k].iter().map(|p| &p[..]).collect();
            let want = decode(&list).unwrap().rgba();
            let n = 64 << k;
            let (mut got, mut strip, mut r) = (vec![0u8; want.len()], vec![], strips::Strips::seed());
            for pass in 0..passes {
                let (from, to) = (n / passes * pass, n / passes * (pass + 1));
                let mut s = strips::Strips::open(&list, from, to, r).unwrap();
                assert_eq!((s.size(), s.channels()), (n, 8));
                let mut y = from;
                while y < to {
                    s.next(rows, &mut strip);
                    let h = strip.len() / (n * 8);
                    for i in 0..2 {
                        let at = (i * n + y) * n * 4;
                        got[at..at + h * n * 4].copy_from_slice(&strip[i * h * n * 4..(i + 1) * h * n * 4]);
                    }
                    y += h;
                }
                r = s.random();
            }
            assert!(got == want, "{n} px, {passes} passes, {rows} rows");
        }
    }
    #[test]
    fn broken_files_are_refused_or_harmless() {
        let m = sample(128);
        let parts = encode(&m, &Settings { step: 0.02, weight: &[1.0; 8] });
        assert!(decode(&[&parts[0][..20]]).is_none() && decode(&[&[0; 100]]).is_none());
        let mut p = parts[0].clone();
        let n = p.len();
        (400..n).step_by(97).for_each(|i| p[i] ^= 0x5a);
        if let Some(d) = decode(&[&p]) {
            d.rgba();
        }
        decode(&[&parts[0][..n / 2]]).map(|d| d.rgba());
    }
}
