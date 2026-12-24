//! CDF 9/7 wavelet by lifting that never looks across the border of a chart: neighbours with another number are replaced by the mirror image, as at the edge of
//! a picture. Unused texels (number 0) must hold 0.

const LIFT: [f32; 4] = [-1.586_134_3, -0.052_980_12, 0.882_911_1, 0.443_506_85];
const LOW: f32 = 1.149_604_4;
const HIGH: f32 = 0.869_864_45;

/// Weights of the two neighbours of `i` in a line of chart numbers
#[inline(always)]
fn weights(left: bool, right: bool) -> (f32, f32) {
    let (l, r) = (left as u32 as f32, right as u32 as f32);
    (l * (2.0 - r), r * (2.0 - l))
}

/// d[i] += k · (neighbours) for all i of one parity along a line
fn step_line(d: &mut [f32], id: &[u16], parity: usize, k: f32) {
    let n = d.len();
    for i in (parity..n).step_by(2) {
        let (l, r) = (i > 0 && id[i - 1] == id[i], i + 1 < n && id[i + 1] == id[i]);
        let (a, b) = weights(l, r);
        let (x, y) = (if i > 0 { d[i - 1] } else { 0.0 }, if i + 1 < n { d[i + 1] } else { 0.0 });
        d[i] += k * (a * x + b * y);
    }
}
/// The same for a whole row whose neighbours are the rows above and below
fn step_rows(d: &mut [f32], id: &[u16], n: usize, parity: usize, k: f32) {
    for y in (parity..n).step_by(2) {
        let (above, rest) = d.split_at_mut(y * n);
        let (row, below) = rest.split_at_mut(n);
        let me = &id[y * n..(y + 1) * n];
        match (y > 0, y + 1 < n) {
            (true, true) => {
                let (up, down) = (&above[(y - 1) * n..], &below[..n]);
                let (iu, id_) = (&id[(y - 1) * n..y * n], &id[(y + 1) * n..(y + 2) * n]);
                for x in 0..n {
                    let (a, b) = weights(iu[x] == me[x], id_[x] == me[x]);
                    row[x] += k * (a * up[x] + b * down[x]);
                }
            }
            (true, false) => {
                let (up, iu) = (&above[(y - 1) * n..], &id[(y - 1) * n..y * n]);
                for x in 0..n {
                    row[x] += k * weights(iu[x] == me[x], false).0 * up[x];
                }
            }
            (false, true) => {
                let (down, id_) = (&below[..n], &id[(y + 1) * n..(y + 2) * n]);
                for x in 0..n {
                    row[x] += k * weights(false, id_[x] == me[x]).1 * down[x];
                }
            }
            _ => {}
        }
    }
}
fn scale(d: &mut [f32], n: usize, even: f32, odd: f32) {
    // both directions
    for y in 0..n {
        let f = if y & 1 == 0 { even } else { odd };
        d[y * n..(y + 1) * n].chunks_exact_mut(2).for_each(|c| {
            c[0] *= f * even;
            c[1] *= f * odd;
        });
    }
}

/// One level, in place: afterwards low x low lies at even x, even y
pub fn forward(d: &mut [f32], id: &[u16], n: usize) {
    for (i, k) in LIFT.into_iter().enumerate() {
        d.chunks_exact_mut(n).zip(id.chunks_exact(n)).for_each(|(d, id)| step_line(d, id, 1 - i % 2, k));
    }
    for (i, k) in LIFT.into_iter().enumerate() {
        step_rows(d, id, n, 1 - i % 2, k);
    }
    scale(d, n, LOW, HIGH);
}
pub fn inverse(d: &mut [f32], id: &[u16], n: usize) {
    scale(d, n, 1.0 / LOW, 1.0 / HIGH);
    for (i, k) in LIFT.into_iter().enumerate().rev() {
        step_rows(d, id, n, 1 - i % 2, -k);
    }
    for (i, k) in LIFT.into_iter().enumerate().rev() {
        d.chunks_exact_mut(n).zip(id.chunks_exact(n)).for_each(|(d, id)| step_line(d, id, 1 - i % 2, -k));
    }
}
/// Values `s` texels further to the right and down, inside the charts
pub fn shift(d: &mut [f32], id: &[u16], n: usize, s: f32) {
    for (d, id) in d.chunks_exact_mut(n).zip(id.chunks_exact(n)) {
        for x in 0..n - 1 {
            if id[x] == id[x + 1] {
                d[x] += s * (d[x + 1] - d[x]);
            }
        }
    }
    for i in 0..n * (n - 1) {
        if id[i] == id[i + n] {
            d[i] += s * (d[i + n] - d[i]);
        }
    }
}
/// Every second texel in both directions, starting at (x, y)
pub fn pick<T: Copy>(d: &[T], n: usize, x: usize, y: usize) -> Vec<T> {
    let m = n / 2;
    (0..m * m).map(|i| d[(i / m * 2 + y) * n + i % m * 2 + x]).collect()
}
pub fn put(d: &mut [f32], n: usize, x: usize, y: usize, s: &[f32]) {
    let m = n / 2;
    for (row, line) in s.chunks_exact(m).enumerate() {
        let to = &mut d[(row * 2 + y) * n..(row * 2 + y + 1) * n];
        line.iter().enumerate().for_each(|(i, v)| to[i * 2 + x] = *v);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn charts(n: usize) -> Vec<u16> {
        // blocks of 4 x 4 belong to one chart; some are empty, some charts are not convex
        (0..n * n).map(|i| { let (x, y) = (i % n / 4, i / n / 4); if (x + 2 * y) % 11 == 0 { 0 } else { (1 + x / 5 + 7 * (y / 3)) as u16 } }).collect()
    }
    #[test]
    fn inverse_undoes_forward() {
        for n in [4usize, 16, 64] {
            let id = charts(n);
            let v: Vec<f32> = (0..n * n).map(|i| if id[i] == 0 { 0.0 } else { ((i * 7919) % 101) as f32 / 50.0 - 1.0 }).collect();
            let mut d = v.clone();
            forward(&mut d, &id, n);
            assert!((0..n * n).all(|i| id[i] != 0 || d[i] == 0.0));
            inverse(&mut d, &id, n);
            assert!(d.iter().zip(&v).all(|(a, b)| (a - b).abs() < 1e-4));
        }
    }
    #[test]
    fn constant_charts_leave_nothing_in_the_high_bands() {
        let n = 64;
        let id = charts(n);
        let mut d: Vec<f32> = id.iter().map(|&i| i as f32 * 0.37).collect();
        forward(&mut d, &id, n);
        for i in 0..n * n {
            let want = if i % n % 2 == 0 && i / n % 2 == 0 { id[i] as f32 * 0.74 } else { 0.0 };
            assert!((d[i] - want).abs() < 2e-4 * id[i] as f32 + 1e-6, "{i}: {} {want}", d[i]);
        }
        // energy stays about the same
        let v: Vec<f32> = (0..n * n).map(|i| if id[i] == 0 { 0.0 } else { ((i * 7919) % 101) as f32 / 50.0 - 1.0 }).collect();
        let mut w = v.clone();
        forward(&mut w, &id, n);
        let e = |v: &[f32]| v.iter().map(|x| x * x).sum::<f32>();
        assert!((e(&w) / e(&v) - 1.0).abs() < 0.2, "{}", e(&w) / e(&v));
    }
}
