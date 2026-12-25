//! Compact file for the light volume. The bytes that go in and come out: for every storey, height, row and point `channels` x [c0, c1x, c1y, c1z], as described in
//! src/render/mat_bake.js. c0 is kept exactly. The directions c1 / c0 are rounded to steps of `STEP` (at most 2.4 % of c0), they hold as much noise as that.
//! Every number is guessed from the neighbours to the left, behind and below, the difference goes through the arithmetic coder with the unrest around it as context.
use crate::range::{Coder, Prob, Reader, Writer};

const MAGIC: u32 = 0x3156_4d4c; // "LMV1"
const STEP: i32 = 4;
const CLASS: usize = 16;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Shape {
    pub nx: usize,
    pub ny: usize,
    pub heights: usize,
    pub levels: usize,
    pub channels: usize,
}
impl Shape {
    pub fn bytes(&self) -> usize {
        self.nx * self.ny * self.heights * self.levels * self.channels * 4
    }
}
/// The light of the lamps comes from the same side in red, green and blue: the directions of red and blue are stored as differences to green, which goes first
fn order(channels: usize) -> Vec<(usize, Option<usize>)> {
    if channels == 15 { [(13, None), (12, Some(13)), (14, Some(13))].into_iter().chain((0..12).map(|c| (c, None))).collect() } else { (0..channels).map(|c| (c, None)).collect() }
}

struct Model {
    zero: [[Prob; CLASS]; 2],
    more: [[[Prob; 14]; CLASS]; 2],
}
/// One storey: q[channel][component][point] is read by the writer and filled by the reader
fn storey<C: Coder>(c: &mut C, m: &mut Model, class: &[u8; 256], s: &Shape, q: &mut [[Vec<i16>; 4]]) {
    let (nx, n) = (s.nx, s.nx * s.ny * s.heights);
    let floor = nx * s.ny;
    let mut before: [Vec<u8>; 4] = std::array::from_fn(|_| vec![0; n]); // size of the differences in the channel before, and in the component before
    for (ch, green) in order(s.channels) {
        let mut last = vec![0u8; n];
        for k in 0..4 {
            let base = green.filter(|_| k > 0).map(|g| q[g][k].clone());
            let (light, rest) = q[ch].split_at_mut(1);
            let (light, d) = if k == 0 { (None, &mut light[0]) } else { (Some(&light[0]), &mut rest[k - 1]) };
            let mut now = vec![0i32; n]; // what is stored: 0 where there is no light
            for i in 0..n {
                let (x, y, high) = (i % nx, i / nx % s.ny, i >= floor);
                let at = |ok: bool, back: usize| if ok { now[i - back] } else { 0 };
                let (w, b, bw, be) = (at(x > 0, 1), at(y > 0, nx), at(x > 0 && y > 0, nx + 1), at(y > 0 && x + 1 < nx, nx.wrapping_sub(1)));
                if light.is_some_and(|l| l[i] == 0) {
                    d[i] = 0;
                    continue;
                }
                let bend = (w + b - bw).clamp(w.min(b), w.max(b));
                let mut unrest = (w - bw).abs() + (b - bw).abs() + (b - be).abs();
                let guess;
                if high {
                    let u = now[i - floor];
                    unrest += (u - bend).abs();
                    guess = if k == 0 {
                        // the same step up as at the neighbours
                        let (uw, ub) = (at(x > 0, floor + 1), at(y > 0, floor + nx));
                        (4 * bend + 4 * u + (w - uw) + (b - ub) + 4).div_euclid(8)
                    } else {
                        (2 * (w + b + u) + 3).div_euclid(6)
                    };
                } else {
                    unrest += unrest / 2;
                    guess = if k == 0 { bend } else { (w + b + 1).div_euclid(2) };
                }
                unrest += before[k][i] as i32 + last[i] as i32;
                let (t, u) = ((k > 0) as usize, class[unrest.min(255) as usize] as usize);
                let of = base.as_ref().map_or(0, |g| g[i] as i32);
                let mut e = d[i] as i32 - of - guess;
                if c.bit(&mut m.zero[t][u], (e != 0) as u32) == 0 {
                    e = 0;
                } else {
                    let a = 1 + c.number(&mut m.more[t][u], e.unsigned_abs().wrapping_sub(1)) as i32;
                    e = if c.raw((e < 0) as u32) == 1 { -a } else { a };
                }
                now[i] = guess + e;
                d[i] = (now[i] + of) as i16;
                let a = e.unsigned_abs().min(255) as u8;
                before[k][i] = a;
                last[i] = if k > 0 { a } else { 0 };
            }
        }
    }
}
fn walk<C: Coder>(c: &mut C, s: &Shape, px: &mut [u8], write: bool) {
    let class: [u8; 256] = std::array::from_fn(|f| ((f as f32 + 1.0).log2() * 2.2).round().min(CLASS as f32 - 1.0) as u8);
    let mut m = Model { zero: [[Prob::NEW; CLASS]; 2], more: [[[Prob::NEW; 14]; CLASS]; 2] };
    let n = s.nx * s.ny * s.heights;
    let mut q: Vec<[Vec<i16>; 4]> = (0..s.channels).map(|_| std::array::from_fn(|_| vec![0; n])).collect();
    for level in px.chunks_exact_mut(n * s.channels * 4) {
        if write {
            for (i, p) in level.chunks_exact(4).enumerate() {
                let q = &mut q[i % s.channels];
                (0..4).for_each(|k| q[k][i / s.channels] = if k == 0 { p[0] as i16 } else { ((2 * p[k] as i32 - 255 + STEP).div_euclid(2 * STEP)) as i16 });
            }
        }
        storey(c, &mut m, &class, s, &mut q);
        if !write {
            for (i, p) in level.chunks_exact_mut(4).enumerate() {
                let q = &q[i % s.channels];
                (0..4).for_each(|k| p[k] = if k == 0 { q[0][i / s.channels] as u8 } else { (128 + STEP * q[k][i / s.channels] as i32).clamp(0, 255) as u8 });
            }
        }
    }
}

pub fn encode(s: &Shape, bytes: &[u8]) -> Vec<u8> {
    assert_eq!(bytes.len(), s.bytes());
    let mut w = Writer::default();
    walk(&mut w, s, &mut bytes.to_vec(), true);
    let mut out = MAGIC.to_le_bytes().to_vec();
    [s.nx, s.ny, s.heights, s.levels, s.channels].iter().for_each(|v| out.extend((*v as u16).to_le_bytes()));
    out.extend(w.finish());
    out
}
/// None if this is no light volume
pub fn decode(file: &[u8]) -> Option<(Shape, Vec<u8>)> {
    if file.get(..4)? != MAGIC.to_le_bytes() {
        return None;
    }
    let v: Vec<usize> = file.get(4..14)?.chunks_exact(2).map(|b| u16::from_le_bytes([b[0], b[1]]) as usize).collect();
    let s = Shape { nx: v[0], ny: v[1], heights: v[2], levels: v[3], channels: v[4] };
    if v.contains(&0) || v.iter().try_fold(4usize, |a, b| a.checked_mul(*b)).is_none_or(|n| n > 1 << 28) {
        return None;
    }
    let mut px = vec![0; s.bytes()];
    walk(&mut Reader::new(&file[14..]), &s, &mut px, false);
    Some((s, px))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn sample(s: &Shape) -> Vec<u8> {
        let mut x = 99u32;
        (0..s.bytes())
            .map(|i| {
                x ^= x << 13;
                x ^= x >> 17;
                x ^= x << 5;
                let (k, c, p) = (i % 4, i / 4 % s.channels, i / 4 / s.channels);
                let (a, b) = (p % s.nx, p / s.nx % s.ny);
                if k == 0 { if a < 3 { 0 } else { (90.0 + 80.0 * ((a + c) as f32 * 0.2).sin() + b as f32) as u8 } } else { (127.0 + 90.0 * ((a + 2 * b + k) as f32 * 0.1).cos() + (x % 9) as f32) as u8 }
            })
            .collect()
    }
    #[test]
    fn a_volume_comes_back() {
        for channels in [15, 4] {
            let s = Shape { nx: 23, ny: 11, heights: 3, levels: 2, channels };
            let v = sample(&s);
            let f = encode(&s, &v);
            let (t, o) = decode(&f).unwrap();
            assert_eq!(s, t);
            for (i, (a, b)) in v.iter().zip(&o).enumerate() {
                let light = v[i / 4 * 4];
                if i % 4 == 0 { assert_eq!(a, b) } else if light > 0 { assert!(a.abs_diff(*b) <= 3, "{i}: {a} {b}") } else { assert_eq!(*b, 128) }
            }
            assert!(f.len() < v.len() / 2, "{} of {}", f.len(), v.len());
            // a second round changes nothing
            assert_eq!(decode(&encode(&s, &o)).unwrap().1, o);
        }
    }
    #[test]
    fn rubbish_is_refused() {
        assert!(decode(b"").is_none() && decode(b"LMV1").is_none() && decode(b"LMC1abcdefghijkl").is_none() && decode(&[0x4c, 0x4d, 0x56, 0x31, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 1]).is_none());
        let s = Shape { nx: 9, ny: 5, heights: 2, levels: 1, channels: 15 };
        let f = encode(&s, &sample(&s));
        decode(&f[..f.len() / 2]).unwrap(); // cut short: other numbers, but no crash
    }
}
